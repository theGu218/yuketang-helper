"""共享 httpx 客户端 + cookie 持久化 + 登录态检测。"""
import json
import httpx
from . import config


class YktClient:
    def __init__(self, host: str = config.HOST):
        self.host = host.rstrip("/")
        self._client = httpx.AsyncClient(
            headers={"User-Agent": config.UA, "Referer": config.REFERER},
            timeout=30.0,
            follow_redirects=True,
            trust_env=False,
        )
        self.load_cookies()

    # ---- cookie 持久化 ----
    def load_cookies(self):
        if not config.SESSION_FILE.exists():
            return
        try:
            payload = json.loads(config.SESSION_FILE.read_text(encoding="utf-8"))
            for c in payload.get("cookies", []):
                if c.get("name") and c.get("value") is not None:
                    self._client.cookies.set(
                        c["name"], c["value"],
                        domain=c.get("domain") or ".yuketang.cn",
                        path=c.get("path") or "/",
                    )
        except Exception:
            pass

    def save_cookies(self):
        cookies = []
        for c in self._client.cookies.jar:
            cookies.append({
                "name": c.name, "value": c.value,
                "domain": c.domain, "path": c.path,
            })
        config.SESSION_FILE.write_text(
            json.dumps({"format": "cookiejar", "cookies": cookies}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def clear_cookies(self):
        self._client.cookies.clear()
        if config.SESSION_FILE.exists():
            config.SESSION_FILE.unlink()

    def get_cookie(self, name: str):
        return self._client.cookies.get(name)

    # ---- 请求封装 ----
    async def get_json(self, path: str, params=None):
        url = path if path.startswith("http") else self.host + path
        r = await self._client.get(url, params=params)
        r.raise_for_status()
        return r.json()

    async def post_json(self, path: str, payload: dict):
        url = path if path.startswith("http") else self.host + path
        r = await self._client.post(url, json=payload)
        r.raise_for_status()
        return r

    async def get_bytes(self, url: str):
        r = await self._client.get(url)
        r.raise_for_status()
        return r.content

    async def is_logged_in(self) -> bool:
        try:
            data = await self.get_json("/v2/api/web/courses/list", {"identity": 2})
        except Exception:
            return False
        lst = (data or {}).get("data", {}).get("list")
        return isinstance(lst, list)

    async def close(self):
        await self._client.aclose()
