"""FastAPI 本地服务：登录、爬取任务、进度、下载，并托管前端页面。"""
import asyncio
import json
import uuid
from contextlib import asynccontextmanager
from urllib.parse import quote

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, Response, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import config
from .client import YktClient
from .auth import LoginManager
from .crawler import parse_lesson_url, fetch_lesson, dedup_slides, download_slides
from .export import make_pdf, make_pptx, safe_filename

client: YktClient = None
login: LoginManager = None
tasks: dict = {}


@asynccontextmanager
async def lifespan(app: FastAPI):
    global client, login
    client = YktClient()
    login = LoginManager(client)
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
    login.state = "idle"
    login.message = ""
    login.qr_png = None
    return {"ok": True}


class CrawlReq(BaseModel):
    url: str
    formats: list[str] = ["pdf"]


@app.post("/api/crawl")
async def crawl(req: CrawlReq):
    if not await client.is_logged_in():
        raise HTTPException(401, "尚未登录，请先扫码登录")
    try:
        ids = parse_lesson_url(req.url)
    except ValueError as e:
        raise HTTPException(400, str(e))
    formats = [f for f in req.formats if f in ("pdf", "pptx")] or ["pdf"]
    task_id = uuid.uuid4().hex[:12]
    tasks[task_id] = {
        "state": "running", "stage": "准备", "message": "开始…",
        "total": 0, "done": 0, "removed": 0, "failed": 0,
        "results": [], "error": None, "lesson_title": "",
    }
    asyncio.create_task(_run_crawl(task_id, ids["lesson_id"], formats))
    return {"task_id": task_id}


async def _run_crawl(task_id: str, lesson_id: str, formats):
    t = tasks[task_id]
    try:
        t["stage"] = "获取课件列表"
        t["message"] = "正在获取课件列表…"
        title, slides = await fetch_lesson(client, lesson_id)
        unique, removed = dedup_slides(slides)
        t["lesson_title"] = title
        t["removed"] = removed
        t["total"] = len(unique)
        # 调试快照，便于排查接口字段
        try:
            (config.DEBUG_DIR / f"{task_id}.json").write_text(
                json.dumps({"lesson_id": lesson_id, "title": title,
                            "slides": [s["raw"] for s in unique]}, ensure_ascii=False, indent=2),
                encoding="utf-8")
        except Exception:
            pass
        if not unique:
            raise RuntimeError("该课程没有可下载的课件页")

        t["stage"] = "下载原图"

        async def prog(done, total):
            t["done"] = done
            t["message"] = f"下载原图 {done}/{total}"

        images, failed = await download_slides(client, unique, prog)
        t["failed"] = failed
        if not images:
            raise RuntimeError("没有成功下载到任何图片（可能登录态失效或课件受限）")

        t["stage"] = "生成文件"
        t["message"] = "正在生成文件…"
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
        t["state"] = "done"
        t["stage"] = "完成"
        msg = f"完成：{len(images)} 页"
        if removed:
            msg += f"，去重 {removed} 页"
        if failed:
            msg += f"，{failed} 页下载失败已跳过"
        t["message"] = msg
    except Exception as e:
        t["state"] = "error"
        t["error"] = str(e)
        t["message"] = str(e)


def _result(task_id, p, fmt):
    return {"name": p.name, "format": fmt, "size": p.stat().st_size,
            "url": f"/download/{task_id}/{quote(p.name)}"}


@app.get("/api/task/{task_id}")
async def task_status(task_id: str):
    t = tasks.get(task_id)
    if not t:
        raise HTTPException(404, "任务不存在")
    return t


@app.get("/download/{task_id}/{name}")
async def download(task_id: str, name: str):
    p = config.OUTPUT_DIR / task_id / name
    if not p.exists():
        raise HTTPException(404, "文件不存在")
    return FileResponse(str(p), filename=name)
