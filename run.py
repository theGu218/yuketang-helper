"""启动入口：python run.py  ->  启动本地服务并自动打开浏览器。"""
import os
import threading
import webbrowser

import uvicorn

from backend.server import app

HOST = "127.0.0.1"
PORT = int(os.environ.get("YKT_PORT", "8765"))


def _open_browser():
    webbrowser.open(f"http://{HOST}:{PORT}")


if __name__ == "__main__":
    print(f"雨课堂课件助手已启动： http://{HOST}:{PORT}")
    print("首次使用请在页面扫码登录，然后粘贴课程链接即可爬取。按 Ctrl+C 退出。")
    threading.Timer(1.5, _open_browser).start()
    uvicorn.run(app, host=HOST, port=PORT, log_level="info")
