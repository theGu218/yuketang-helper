"""全局配置：平台地址、路径、请求头。可用环境变量 YKT_HOST 切换平台实例。"""
import os
from pathlib import Path

# 平台实例：默认雨课堂 www；长江/荷塘等可用 YKT_HOST 覆盖
HOST = os.environ.get("YKT_HOST", "https://www.yuketang.cn").rstrip("/")
WS_URL = os.environ.get("YKT_WS", "wss://www.yuketang.cn/wsapp")

BASE_DIR = Path(__file__).resolve().parent.parent
STORAGE_DIR = BASE_DIR / "storage"
SESSION_FILE = STORAGE_DIR / "session.json"
CACHE_DIR = STORAGE_DIR / "cache"
OUTPUT_DIR = STORAGE_DIR / "output"
DEBUG_DIR = STORAGE_DIR / "debug"
FRONTEND_DIR = BASE_DIR / "frontend"

for _d in (STORAGE_DIR, CACHE_DIR, OUTPUT_DIR, DEBUG_DIR):
    _d.mkdir(parents=True, exist_ok=True)

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
UA_MOBILE = ("Mozilla/5.0 (Linux; Android 6.0; Nexus 5 Build/MRA58N) "
             "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/94.0.4606.71 Mobile Safari/537.36")
REFERER = HOST + "/v2/web/index"

# 下载并发与限速（对服务器友好）
DOWNLOAD_CONCURRENCY = 4
DOWNLOAD_INTERVAL = 0.15  # 每个请求前的最小间隔（秒）
