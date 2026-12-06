"""全局配置：平台地址、路径、请求头。兼容源码运行与 PyInstaller 打包。"""
import os
import sys
from pathlib import Path

HOST = os.environ.get("YKT_HOST", "https://www.yuketang.cn").rstrip("/")
WS_URL = os.environ.get("YKT_WS", "wss://www.yuketang.cn/wsapp")

# 打包后：只读资源在 _MEIPASS，可写数据放在 exe 同级目录
if getattr(sys, "frozen", False):
    RES_DIR = Path(sys._MEIPASS)
    DATA_DIR = Path(sys.executable).resolve().parent
else:
    RES_DIR = Path(__file__).resolve().parent.parent
    DATA_DIR = RES_DIR

BASE_DIR = RES_DIR
FRONTEND_DIR = RES_DIR / "frontend"
STORAGE_DIR = DATA_DIR / "storage"
SESSION_FILE = STORAGE_DIR / "session.json"
CACHE_DIR = STORAGE_DIR / "cache"
OUTPUT_DIR = STORAGE_DIR / "output"
DEBUG_DIR = STORAGE_DIR / "debug"

for _d in (STORAGE_DIR, CACHE_DIR, OUTPUT_DIR, DEBUG_DIR):
    _d.mkdir(parents=True, exist_ok=True)

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
UA_MOBILE = ("Mozilla/5.0 (Linux; Android 6.0; Nexus 5 Build/MRA58N) "
             "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/94.0.4606.71 Mobile Safari/537.36")
REFERER = HOST + "/v2/web/index"

DOWNLOAD_CONCURRENCY = 4
DOWNLOAD_INTERVAL = 0.15
