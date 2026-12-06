# Rain Classroom Courseware Helper 📚

> Fetch the slide images of a single lesson from Rain Classroom (yuketang.cn), deduplicate by page number, and export to **PDF** (default) or **image-based PPTX** for review.

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
![Python](https://img.shields.io/badge/Python-3.10%2B-green)

English · [简体中文](README.md)

![screenshot](docs/screenshot.png)

## Features
- **WeChat QR login** implemented in pure Python; the QR is shown in the web page and the session is cached locally.
- **Paste a lesson URL** (`student-lesson-report`) to fetch all courseware pages of that lesson.
- **Dedup by page number**: a page shown twice by the teacher is kept once, in page order.
- **Original images**: concurrent downloads with rate limiting, retries and local cache.
- **PDF / PPTX export**, one-click download in the browser.
- **No frontend build step**: vanilla HTML/CSS/JS, no Node required.

> Note: Rain Classroom serves slides as per-page images; there is no original `.pptx` on the server. This tool re-assembles the images, so text is **not editable** (a platform limitation).

## Quick start
Requires **Python 3.10+** (verified on 3.14).

```bash
git clone https://github.com/<your-name>/yuketang-helper.git
cd yuketang-helper
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python run.py
```

Open http://127.0.0.1:8765, scan the QR with WeChat, paste a lesson URL like
`https://www.yuketang.cn/v2/web/student-lesson-report/<classroom>/<lesson>/<user>`,
choose a format and click **Start**. Download when finished.

## Configuration
| Env | Default | Description |
|---|---|---|
| `YKT_HOST` | `https://www.yuketang.cn` | Platform instance |
| `YKT_WS` | `wss://www.yuketang.cn/wsapp` | Login WebSocket URL |
| `YKT_PORT` | `8765` | Local server port |

## How it works
1. Login via WebSocket QR -> `/pc/web_login` -> `sessionid`.
2. `/api/v3/lesson-summary/student` -> presentations -> per-page `cover` image URLs.
3. Dedup by cover/page, keep order.
4. Export with `fpdf2` (PDF) and `python-pptx` (PPTX).

## Disclaimer
For **personal study** of courses you are enrolled in and authorized to view. Respect platform rules and your teacher's wishes; do **not** redistribute or use commercially. Built-in rate limiting — please don't raise concurrency to stress the servers.

## License
[MIT](LICENSE)
