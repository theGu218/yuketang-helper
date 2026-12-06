"""桌面版入口（PyInstaller 打包用）：启动本地服务并自动打开浏览器。"""
import os
import socket
import threading
import webbrowser

import uvicorn

from backend.server import app


def _free_port() -> int:
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def main():
    port = int(os.environ.get("YKT_PORT") or 0) or _free_port()
    url = f"http://127.0.0.1:{port}"
    print("雨课堂课件助手已启动：", url)
    print("浏览器将自动打开；关闭本窗口即可退出程序。")
    threading.Timer(1.5, lambda: webbrowser.open(url)).start()
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")


if __name__ == "__main__":
    main()
