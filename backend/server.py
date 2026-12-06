"""FastAPI 本地服务：登录、多任务队列爬取、进度、下载，并托管前端。"""
import asyncio
import json
import uuid
from contextlib import asynccontextmanager
from urllib.parse import quote

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import config
from .client import YktClient
from .auth import LoginManager
from . import crawler
from .crawler import parse_lesson_url, fetch_lesson, dedup_slides, download_slides, RateLimiter
from .export import make_pdf, make_pptx, safe_filename

client: YktClient = None
login: LoginManager = None
tasks: dict = {}
batches: dict = {}
TASK_SEM: asyncio.Semaphore = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global client, login, TASK_SEM
    client = YktClient()
    login = LoginManager(client)
    TASK_SEM = asyncio.Semaphore(3)                 # 同时处理的任务数
    crawler.GLOBAL_LIMITER = RateLimiter(6, 0.12)   # 全局下载并发 + 最小间隔
    yield
    await login.stop()
    await client.close()


app = FastAPI(title="雨课堂课件助手", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=str(config.FRONTEND_DIR)), name="static")


@app.get("/")
async def index():
    return FileResponse(str(config.FRONTEND_DIR / "index.html"))


@app.get("/api/state")
async def state():
    return {"logged_in": await client.is_logged_in(), "host": config.HOST}


@app.post("/api/login/start")
async def login_start():
    await login.start()
    return login.status()


@app.get("/api/login/status")
async def login_status():
    return login.status()


@app.get("/api/login/qrcode")
async def login_qrcode():
    if not login.qr_png:
        raise HTTPException(404, "二维码尚未生成")
    return Response(content=login.qr_png, media_type="image/png",
                    headers={"Cache-Control": "no-store, max-age=0"})


@app.post("/api/login/stop")
async def login_stop():
    await login.stop()
    return login.status()


@app.post("/api/login/logout")
async def login_logout():
    await login.stop()
    client.clear_cookies()
    login.state = "idle"; login.message = ""; login.qr_png = None
    return {"ok": True}


class CrawlReq(BaseModel):
    url: str | None = None
    urls: list[str] = []
    mode: str = "separate"        # separate | merge
    formats: list[str] = ["pdf"]


def _new_task():
    tid = uuid.uuid4().hex[:12]
    tasks[tid] = {"state": "queued", "stage": "排队中", "message": "等待工人空闲…",
                  "total": 0, "done": 0, "removed": 0, "failed": 0,
                  "results": [], "error": None, "lesson_title": ""}
    return tid


@app.post("/api/crawl")
async def crawl(req: CrawlReq):
    if not await client.is_logged_in():
        raise HTTPException(401, "尚未登录，请先扫码登录")
    raw = req.urls or ([req.url] if req.url else [])
    raw = [u.strip() for u in raw if u and u.strip()]
    if not raw:
        raise HTTPException(400, "请至少粘贴一个课程链接")
    lesson_ids = []
    for u in raw:
        try:
            lesson_ids.append(parse_lesson_url(u)["lesson_id"])
        except ValueError as e:
            raise HTTPException(400, f"{e}（链接：{u[:60]}…）")
    formats = [f for f in req.formats if f in ("pdf", "pptx")] or ["pdf"]
    mode = "merge" if req.mode == "merge" else "separate"
    batch_id = uuid.uuid4().hex[:12]
    task_ids = []
    if mode == "merge":
        tid = _new_task()
        task_ids.append(tid)
        asyncio.create_task(_run_merge(tid, lesson_ids, formats))
    else:
        for lid in lesson_ids:
            tid = _new_task()
            task_ids.append(tid)
            asyncio.create_task(_run_crawl(tid, lid, formats))
    batches[batch_id] = {"mode": mode, "task_ids": task_ids}
    return {"batch_id": batch_id, "task_ids": task_ids, "mode": mode}


def _dump_debug(task_id, lesson_id, title, unique):
    try:
        (config.DEBUG_DIR / f"{task_id}.json").write_text(
            json.dumps({"lesson_id": lesson_id, "title": title,
                        "slides": [s["raw"] for s in unique]}, ensure_ascii=False, indent=2),
            encoding="utf-8")
    except Exception:
        pass


async def _export(t, task_id, images, formats, title):
    t["stage"] = "生成文件"; t["message"] = "正在生成文件…"
    outdir = config.OUTPUT_DIR / task_id
    outdir.mkdir(parents=True, exist_ok=True)
    base = safe_filename(title)
    results = []
    if "pdf" in formats:
        p = outdir / f"{base}.pdf"
        await asyncio.to_thread(make_pdf, images, str(p))
        results.append(_result(task_id, p, "pdf"))
    if "pptx" in formats:
        p = outdir / f"{base}.pptx"
        await asyncio.to_thread(make_pptx, images, str(p))
        results.append(_result(task_id, p, "pptx"))
    t["results"] = results


async def _run_crawl(task_id, lesson_id, formats):
    t = tasks[task_id]
    async with TASK_SEM:
        t["state"] = "running"
        try:
            t["stage"] = "获取课件列表"; t["message"] = "正在获取课件列表…"
            title, slides = await fetch_lesson(client, lesson_id)
            unique, removed = dedup_slides(slides)
            t["lesson_title"] = title; t["removed"] = removed; t["total"] = len(unique)
            _dump_debug(task_id, lesson_id, title, unique)
            if not unique:
                raise RuntimeError("该课程没有可下载的课件页")
            t["stage"] = "下载原图"

            async def prog(done, total):
                t["done"] = done; t["message"] = f"下载原图 {done}/{total}"

            images, failed = await download_slides(client, unique, prog)
            t["failed"] = failed
            if not images:
                raise RuntimeError("没有成功下载到任何图片（可能登录态失效或课件受限）")
            await _export(t, task_id, images, formats, title)
            _finish(t, len(images), removed, failed)
        except Exception as e:
            t["state"] = "error"; t["error"] = str(e); t["message"] = str(e)


async def _run_merge(task_id, lesson_ids, formats):
    t = tasks[task_id]
    async with TASK_SEM:
        t["state"] = "running"
        try:
            t["stage"] = "获取课件列表"
            all_slides = []; titles = []
            for i, lid in enumerate(lesson_ids):
                t["message"] = f"获取课件 {i + 1}/{len(lesson_ids)}…"
                title, slides = await fetch_lesson(client, lid)
                titles.append(title); all_slides.extend(slides)
            unique, removed = dedup_slides(all_slides)   # 跨课去重
            title = f"合并_{len(lesson_ids)}讲_" + (titles[0] if titles else "")
            t["lesson_title"] = title; t["removed"] = removed; t["total"] = len(unique)
            _dump_debug(task_id, ",".join(lesson_ids), title, unique)
            if not unique:
                raise RuntimeError("这些课程没有可下载的课件页")
            t["stage"] = "下载原图"

            async def prog(done, total):
                t["done"] = done; t["message"] = f"下载原图 {done}/{total}"

            images, failed = await download_slides(client, unique, prog)
            t["failed"] = failed
            if not images:
                raise RuntimeError("没有成功下载到任何图片（可能登录态失效或课件受限）")
            await _export(t, task_id, images, formats, title)
            _finish(t, len(images), removed, failed)
        except Exception as e:
            t["state"] = "error"; t["error"] = str(e); t["message"] = str(e)


def _finish(t, n, removed, failed):
    t["state"] = "done"; t["stage"] = "完成"
    msg = f"完成：{n} 页"
    if removed:
        msg += f"，去重 {removed} 页"
    if failed:
        msg += f"，{failed} 页失败已跳过"
    t["message"] = msg


def _result(task_id, p, fmt):
    return {"name": p.name, "format": fmt, "size": p.stat().st_size,
            "url": f"/download/{task_id}/{quote(p.name)}"}


@app.get("/api/task/{task_id}")
async def task_status(task_id: str):
    t = tasks.get(task_id)
    if not t:
        raise HTTPException(404, "任务不存在")
    return t


@app.get("/api/batch/{batch_id}")
async def batch_status(batch_id: str):
    b = batches.get(batch_id)
    if not b:
        raise HTTPException(404, "批次不存在")
    out = []
    for tid in b["task_ids"]:
        t = dict(tasks.get(tid, {})); t["id"] = tid
        out.append(t)
    return {"mode": b["mode"], "tasks": out}


@app.get("/download/{task_id}/{name}")
async def download(task_id: str, name: str):
    p = config.OUTPUT_DIR / task_id / name
    if not p.exists():
        raise HTTPException(404, "文件不存在")
    return FileResponse(str(p), filename=name)
