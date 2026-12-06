"""扫码登录：WebSocket 取二维码 -> 用户扫码 -> /pc/web_login 换 sessionid。纯 Python，无需浏览器。"""
import asyncio
import io
import json
import time

import qrcode
from websockets.asyncio.client import connect

from . import config
from .client import YktClient

REQUEST_LOGIN = {"op": "requestlogin", "role": "web", "version": 1.4, "type": "qrcode", "from": "web"}


class LoginManager:
    def __init__(self, client: YktClient):
        self.client = client
        self.state = "idle"        # idle | waiting | scanned | success | expired | error
        self.message = ""
        self.qr_png = None
        self.user_id = None
        self._task = None
        self._stop = asyncio.Event()

    def status(self):
        return {"state": self.state, "message": self.message}

    async def start(self):
        if self._task and not self._task.done():
            return
        self._stop.clear()
        self.state = "waiting"
        self.message = "正在获取二维码…"
        self.qr_png = None
        self._task = asyncio.create_task(self._login_loop())

    async def stop(self):
        self._stop.set()
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except (asyncio.CancelledError, Exception):
                pass
        self._task = None
        if self.state != "success":
            self.state = "idle"
            self.message = ""

    async def _set_qr_from_ticket(self, ticket: str):
        try:
            self.qr_png = await self.client.get_bytes(ticket)
        except Exception:
            self.qr_png = None

    def _qr_from_text(self, text: str):
        img = qrcode.make(text)
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        self.qr_png = buf.getvalue()

    async def _finish_login(self, user_id, auth):
        # 换取 sessionid
        await self.client.post_json("/pc/web_login", {"UserID": user_id, "Auth": auth})
        # 刷新 csrftoken 等 cookie
        try:
            await self.client.get_json("/v/course_meta/user_info")
        except Exception:
            pass
        self.client.save_cookies()
        ok = await self.client.is_logged_in()
        self.user_id = user_id
        if ok:
            self.state = "success"
            self.message = "登录成功"
        else:
            self.state = "error"
            self.message = "已换取登录态，但校验未通过，请重试"
        return ok

    async def _login_loop(self):
        tries = 0
        while not self._stop.is_set():
            tries += 1
            try:
                async with connect(
                    config.WS_URL,
                    origin=config.HOST,
                    additional_headers={"User-Agent": config.UA_MOBILE},
                    user_agent_header=config.UA_MOBILE,
                    open_timeout=20,
                ) as ws:
                    await ws.send(json.dumps(REQUEST_LOGIN))
                    deadline = time.time() + 70
                    while time.time() < deadline and not self._stop.is_set():
                        try:
                            raw = await asyncio.wait_for(ws.recv(), timeout=max(1.0, deadline - time.time()))
                        except asyncio.TimeoutError:
                            break  # 超时 -> 重新连接刷新二维码
                        try:
                            data = json.loads(raw)
                        except Exception:
                            continue
                        if not isinstance(data, dict):
                            continue
                        # 二维码消息
                        if "ticket" in data or "qrcode" in data:
                            if data.get("ticket"):
                                await self._set_qr_from_ticket(data["ticket"])
                            elif data.get("qrcode"):
                                self._qr_from_text(data["qrcode"])
                            exp = data.get("expire_seconds") or 60
                            deadline = time.time() + float(exp)
                            self.state = "waiting"
                            self.message = "请用微信扫描二维码登录"
                        # 扫码确认消息
                        if data.get("Auth") and data.get("UserID"):
                            self.state = "scanned"
                            self.message = "已扫码，正在登录…"
                            await self._finish_login(data["UserID"], data["Auth"])
                            return
                        if data.get("op") == "scaned" or data.get("subscribe_status") == "scanned":
                            self.state = "scanned"
                            self.message = "已扫码，请在手机上确认"
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                self.state = "error"
                self.message = f"登录连接异常：{exc}"
                if tries >= 5:
                    return
                await asyncio.sleep(2)
                continue
            # 一轮结束仍未成功 -> 刷新二维码
            if self._stop.is_set():
                return
            if self.state == "waiting":
                self.state = "expired"
                self.message = "二维码已过期，正在刷新…"
            await asyncio.sleep(1)
