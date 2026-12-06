# 雨课堂课件助手 📚

> 把雨课堂（yuketang.cn）一节课的课件幻灯片自动抓取、按页码去重，导出为 **PDF**（默认）或 **图片版 PPTX**，方便课后复习。

[![Release](https://img.shields.io/github/v/release/theGu218/yuketang-helper)](https://github.com/theGu218/yuketang-helper/releases)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
![Python](https://img.shields.io/badge/Python-3.10%2B-green)
![Platform](https://img.shields.io/badge/platform-Windows%20%7C%20macOS%20%7C%20Linux-lightgrey)

[English](README.en.md) · 简体中文

![界面截图](docs/screenshot.png)

## ⬇️ 免安装下载（Windows）
不想装 Python？直接下载打包好的 exe，双击即用：
**[yuketang-helper.exe](https://github.com/theGu218/yuketang-helper/releases/latest/download/yuketang-helper.exe)**（约 32MB）
双击 → 自动打开浏览器 → 扫码 → 粘贴课程链接 → 下载 PDF/PPTX。

## ✨ 功能
- **微信扫码登录**：纯 Python 实现，二维码直接显示在网页里；登录态本地保存，无需每次扫码。
- **粘贴链接即抓**：支持 `student-lesson-report` 课程链接，自动抓取该节课全部课件页。
- **多链接 + 任务队列**：一次贴多个链接，2~3 个任务并行（FIFO + 全局限速）；可**合并去重**为一个 PDF（适合同一 PPT 跨多节课），或**分别导出**。
- **按页码去重**：老师重复放映的同一页只保留一张，按页序输出。
- **原图下载**：并发 + 限速 + 重试 + 本地缓存，抓的是高清原图而非缩略图。
- **双格式导出**：PDF（默认，推荐）/ PPTX（图片版），网页一键下载。
- **零前端构建**：原生 HTML/CSS/JS，无需 Node、无需打包。

> ⚠️ 雨课堂网页端的"PPT"本质是一页一张图片，平台不提供原始 `.pptx`。本工具抓取每页原图后重新拼装，**文字为图片、不可编辑**（平台限制，无法还原原版可编辑 PPT）。

## 🚀 快速开始
需要 **Python 3.10+**（已在 3.14 验证）。

```bash
git clone https://github.com/theGu218/yuketang-helper.git
cd yuketang-helper

python -m venv .venv
# Windows
.venv\Scripts\activate
# macOS / Linux
source .venv/bin/activate

pip install -r requirements.txt
python run.py
```

浏览器会自动打开 http://127.0.0.1:8765 ：
1. 首次用**微信扫码**登录；
2. 粘贴课程链接，形如 `https://www.yuketang.cn/v2/web/student-lesson-report/<classroom>/<lesson>/<user>`；
3. 选择导出格式（默认 PDF），点 **开始爬取**；
4. 进度走完后点 **下载**。

## 🔧 配置
| 环境变量 | 默认 | 说明 |
|---|---|---|
| `YKT_HOST` | `https://www.yuketang.cn` | 平台实例（长江/荷塘等可覆盖） |
| `YKT_WS` | `wss://www.yuketang.cn/wsapp` | 扫码登录 WebSocket 地址 |
| `YKT_PORT` | `8765` | 本地服务端口 |

```bash
# 例：长江雨课堂（接口/登录可能略有差异，未逐一验证）
set YKT_HOST=https://changjiang.yuketang.cn      # Windows
export YKT_HOST=https://changjiang.yuketang.cn   # macOS/Linux
```

## 📦 打包成 exe（Windows，双击即用）
```powershell
.\.venv\Scripts\activate
pip install pyinstaller
.\build_exe.ps1        # 产物：dist\yuketang-helper.exe（约 32MB）
```
双击 `yuketang-helper.exe` → 自动打开浏览器 → 扫码 → 贴链接 → 下载，**无需安装 Python**。
- 登录态 / 缓存 / 成品保存在 **exe 同级的 `storage/`** 目录。
- 个别杀毒软件可能对 PyInstaller 单文件 exe 误报，添加信任即可（源码公开可查）。
- 重新构建：`python -m PyInstaller yuketang-helper.spec`。

## 🧩 工作原理
1. **登录**：WebSocket `wss://www.yuketang.cn/wsapp` 取二维码 → 扫码 → `/pc/web_login` 换取 `sessionid`。
2. **课件**：`/api/v3/lesson-summary/student?lesson_id=...` 取课件列表 → `.../presentation` 取每页 `cover` 原图 URL。
3. **去重**：按封面 URL / 页码保留首次出现，维持页序。
4. **导出**：`fpdf2` 生成 PDF（图片原样嵌入），`python-pptx` 生成图片版 PPTX。

## 📁 项目结构
```
backend/    FastAPI 后端
  config.py   平台地址 / 路径 / 请求头
  client.py   httpx 客户端 + cookie 持久化
  auth.py     扫码登录（WebSocket）
  crawler.py  链接解析 / 课件接口 / 去重 / 下载
  export.py   PDF / PPTX 导出
  server.py   接口 + 任务进度 + 托管前端
frontend/   原生 HTML/CSS/JS 单页（无构建）
storage/    登录态 / 原图缓存 / 成品 / 调试快照（运行时生成，不入库）
run.py      启动入口
```

## 🩺 常见问题
- **二维码不出现 / 登录失败**：二维码约 60s 过期会自动刷新；若持续失败，检查网络或 `YKT_WS`。
- **爬取报"登录态失效"**：点"退出登录"重新扫码。
- **爬取报错 / 没有课件**：不同平台实例接口可能不同；`storage/debug/<task>.json` 保存了接口快照，可据此排查或提 Issue。
- **端口被占用**：`set YKT_PORT=8899` 后重启。

## ⚠️ 使用须知
- 仅抓取**你自己已加入、有权查看**的课程，供**个人学习复习**使用。
- 请遵守平台规则与教师意愿，**不要外传或商用**抓取内容。
- 已内置限速，请勿调高并发对服务器造成压力。

## 🗺️ 后续计划
详见 [docs/ROADMAP.md](docs/ROADMAP.md)。近期：多任务 ✅ → 小白桌面 exe（双击开浏览器）→ 可选 OCR 可搜索 PDF。

## 📄 License
[MIT](LICENSE)
