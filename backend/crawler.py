"""解析课程链接 -> 调课件接口 -> 按页码/封面去重 -> 并发下载原图。"""
import asyncio
import hashlib
import re
import time

from . import config
from .client import YktClient

LESSON_RE = re.compile(r"student-lesson-report/(\d+)/(\d+)/(\d+)")


def parse_lesson_url(url: str):
    """从 student-lesson-report 链接解析 (classroom_id, lesson_id, user_id)。也接受纯 lesson_id。"""
    url = (url or "").strip()
    m = LESSON_RE.search(url)
    if m:
        return {"classroom_id": m.group(1), "lesson_id": m.group(2), "user_id": m.group(3)}
    if url.isdigit() and len(url) >= 10:
        return {"classroom_id": None, "lesson_id": url, "user_id": None}
    raise ValueError("无法解析链接，请粘贴形如 .../student-lesson-report/<classroom>/<lesson>/<user> 的地址")


async def fetch_lesson(client: YktClient, lesson_id: str):
    """返回 (lesson_title, slides)。slides 为按接口顺序的列表，每项含 cover/page/pres_title。"""
    summary = await client.get_json("/api/v3/lesson-summary/student", {"lesson_id": lesson_id})
    if summary.get("code") != 0:
        raise RuntimeError(f"课件接口返回错误：{summary.get('message') or summary}")
    data = summary.get("data", {})
    lesson_title = (data.get("lesson") or {}).get("title") or f"lesson_{lesson_id}"
    presentations = data.get("presentations") or []
    slides = []
    for pres in presentations:
        pid = pres.get("id")
        ptitle = pres.get("title") or ""
        detail = await client.get_json(
            "/api/v3/lesson-summary/student/presentation",
            {"presentation_id": pid, "lesson_id": lesson_id},
        )
        if detail.get("code") != 0:
            raise RuntimeError(f"课件详情接口错误：{detail.get('message') or detail}")
        for i, s in enumerate(detail.get("data", {}).get("slides") or [], start=1):
            cover = s.get("cover") or s.get("image") or s.get("url")
            page = s.get("pageindex") or s.get("index") or s.get("page") or i
            slides.append({
                "cover": cover, "page": page, "pres_id": pid,
                "pres_title": ptitle, "raw": s,
            })
    return lesson_title, slides


def dedup_slides(slides):
    """按页码/封面去重，保留首次出现与原始顺序。返回 (unique, removed_count)。"""
    seen = set()
    unique = []
    for s in slides:
        key = s.get("cover") or f"{s.get('pres_id')}:{s.get('page')}"
        if key in seen:
            continue
        seen.add(key)
        unique.append(s)
    return unique, len(slides) - len(unique)


async def download_slides(client: YktClient, slides, progress=None):
    """并发下载原图，带限速/重试/缓存。返回 (images_bytes_list, failed_count)。"""
    sem = asyncio.Semaphore(config.DOWNLOAD_CONCURRENCY)
    results = [None] * len(slides)
    done = 0
    lock = asyncio.Lock()
    last = [0.0]

    async def one(idx, s):
        nonlocal done
        cover = s.get("cover")
        if not cover:
            results[idx] = None
        else:
            cache = config.CACHE_DIR / (hashlib.sha1(cover.encode()).hexdigest() + ".img")
            async with sem:
                # 全局限速
                wait = config.DOWNLOAD_INTERVAL - (time.time() - last[0])
                if wait > 0:
                    await asyncio.sleep(wait)
                last[0] = time.time()
                content = None
                if cache.exists():
                    content = cache.read_bytes()
                else:
                    for attempt in range(3):
                        try:
                            content = await client.get_bytes(cover)
                            cache.write_bytes(content)
                            break
                        except Exception:
                            if attempt == 2:
                                content = None
                            else:
                                await asyncio.sleep(1.0 + attempt)
                results[idx] = content
        async with lock:
            done += 1
            if progress:
                await progress(done, len(slides))

    await asyncio.gather(*(one(i, s) for i, s in enumerate(slides)))
    images = [r for r in results if r]
    failed = sum(1 for r in results if not r)
    return images, failed
