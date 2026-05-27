# YouTube Knowledge MVP

将 YouTube 视频自动转换为本地 Markdown 知识笔记，支持 Web UI 和 CLI 两种模式运行。

```
YouTube 链接 → 抓取元数据/字幕 → ASR 转写（无字幕时） → AI 整理 → Markdown 笔记 → GitHub 备份
```

## 功能特性

- **Web UI**：React + FastAPI 前后端分离，支持提交任务、实时进度、历史浏览、笔记编辑
- **CLI 模式**：命令行批量处理，适合定时任务和 Docker 自动化
- **Gradio 界面**：轻量级 Web 界面，适合快速启动
- 自动展开播放列表，提取视频标题、频道、简介、外链、字幕
- 无字幕视频自动云端 ASR 转写（SiliconFlow 免费 / DashScope / 本地 FunASR）
- OpenAI 兼容 API 生成结构化中文 Markdown 笔记
- SQLite 去重和任务状态管理，支持断点续跑
- 可选自动提交到 GitHub 私有仓库备份
- 支持 YouTube 登录态，读取稍后观看、收藏、历史、订阅等私有来源

## 技术栈

| 层级 | 技术 |
|------|------|
| 前端 | React 19 + TypeScript + Ant Design + Vite + Zustand + React Query |
| 后端 | FastAPI + SQLAlchemy + aiosqlite + WebSocket |
| CLI | Python 3.11+ / yt-dlp / OpenAI API |
| 数据库 | SQLite |
| 容器化 | Docker + docker-compose |

## 目录结构

```
youtube-knowledge-mvp/
├── main.py                 # CLI 入口
├── app.py                  # Gradio 界面
├── start.sh                # 一键启动 Web UI（前端 + 后端）
├── requirements.txt        # CLI / Gradio 依赖
├── Dockerfile
├── docker-compose.yml
├── input_urls.txt          # CLI 模式输入文件
│
├── backend/                # FastAPI 后端
│   ├── requirements.txt
│   └── app/
│       ├── main.py         # FastAPI 应用入口
│       ├── config.py       # 配置管理
│       ├── database.py     # 数据库初始化
│       ├── schemas.py      # Pydantic 模型
│       ├── core/prompts.py # AI Prompt 模板
│       ├── models/         # SQLAlchemy ORM
│       ├── api/            # REST API + WebSocket
│       └── services/       # 任务管道 + 任务管理
│
├── frontend/               # React 前端
│   ├── package.json
│   └── src/
│       ├── App.tsx         # 路由 + 布局
│       ├── pages/          # 上传、历史、笔记详情、配置
│       ├── components/     # WebSocket 桥接等
│       ├── api/            # HTTP 请求封装
│       └── store/          # Zustand 状态管理
│
├── cookies/                # YouTube Cookie 文件（不入库）
├── data/                   # SQLite 数据库
└── output/                 # 输出目录
    ├── videos/频道名/      # Markdown 笔记
    └── raw/                # 原始字幕、简介、音频
```

## 快速开始

### 1. 安装依赖

```bash
# Python 依赖（CLI + 后端共用）
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pip install -r backend/requirements.txt

# 前端依赖
cd frontend && npm install && cd ..
```

### 2. 配置环境变量

```bash
cp .env.example .env
```

编辑 `.env`，至少配置 `OPENAI_API_KEY`（使用 AI 功能时）：

```env
# AI 模型（OpenAI 兼容接口）
OPENAI_API_KEY=your_api_key
OPENAI_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1
OPENAI_MODEL=qwen3.6-plus

# 无字幕转写（默认 SiliconFlow 免费）
ENABLE_AUDIO_TRANSCRIPTION=true
TRANSCRIPTION_PROVIDER=siliconflow
SILICONFLOW_API_KEY=

# YouTube 登录态
YTDLP_COOKIES_FILE=cookies/youtube.txt

# GitHub 自动备份
ENABLE_GIT_PUSH=false
```

完整配置项见 [.env.example](.env.example)。

### 3. 启动

**Web UI（推荐）：**

```bash
./start.sh
```

- 前端：http://localhost:4020
- 后端 API：http://localhost:4021

**Gradio 界面：**

```bash
python app.py
```

**CLI 模式：**

```bash
python main.py
python main.py --no-ai --no-git          # 仅抓取，不调用 AI
python main.py --all-saved               # 处理登录账号的收藏来源
python main.py --retry-failed            # 重试失败任务
python main.py --force                   # 重新处理已完成视频
```

## CLI 参数

| 参数 | 说明 |
|------|------|
| `--input` | 指定输入文件（默认 `input_urls.txt`） |
| `--no-ai` | 跳过 AI 整理，生成基础 Markdown |
| `--no-git` | 跳过 Git 提交 |
| `--retry-failed` | 重试数据库中失败的视频 |
| `--force` | 重新处理已完成的视频 |
| `--all-saved` | 读取登录账号的默认收藏来源 |
| `--auth-sources` | 指定登录态来源（逗号分隔） |
| `--limit` | 最多处理 N 个视频 |
| `--model` | 指定 OpenAI 模型 |

**登录态来源：**

| 来源 | 含义 |
|------|------|
| `yt:watchlater` | 稍后观看 |
| `yt:liked` | 收藏/喜欢 |
| `yt:playlists` | 账号播放列表 |
| `yt:history` | 观看历史 |
| `yt:subscriptions` | 订阅 Feed |

## Docker 运行

```bash
cp .env.example .env
docker compose build
docker compose run --rm youtube-knowledge                                    # 默认 CLI 模式
docker compose run --rm youtube-knowledge python main.py --no-ai --no-git    # 仅抓取
docker compose run --rm youtube-knowledge python main.py --all-saved         # 处理收藏
```

`data/` 和 `output/` 通过 volume 挂载到宿主机。

## 无字幕转写

视频无可用字幕时自动触发 ASR 转写，支持三种后端：

| 服务 | 说明 | 需要安装 |
|------|------|----------|
| SiliconFlow（默认） | 免费云端 API，SenseVoiceSmall 模型 | 无 |
| DashScope | 阿里云百炼，需音频公网可访问 | 无 |
| ModelScope/FunASR | 本地开源模型，离线运行 | torch + funasr |

转写文本保存到 `output/raw/transcripts/video_id.txt`。

## YouTube 登录态

脚本不保存密码，使用浏览器 Cookie 读取登录后可见内容。

**Cookie 文件（推荐 Docker）：** 导出 Netscape `cookies.txt` 格式，保存到 `cookies/youtube.txt`。

**浏览器直读（仅本机）：** `.env` 中设置 `YTDLP_COOKIES_FROM_BROWSER=chrome`（macOS + Docker 不稳定，不推荐）。

## 输出格式

```
output/videos/频道名/视频标题-video_id.md    # Markdown 笔记
output/raw/transcripts/video_id.txt          # 原始字幕/转写
output/raw/descriptions/video_id.txt         # 视频简介
data/videos.db                               # SQLite 数据库
```

Markdown 笔记结构：内容总览 → 完整内容解析 → AI 优化与校正 → 重要注意事项 → 参考链接 → 搜索关键词 → 原始材料 → 最终总结。

## GitHub 自动备份

1. 创建 GitHub 私有仓库并关联：

```bash
git init
git remote add origin git@github.com:用户名/仓库名.git
git add . && git commit -m "init" && git push -u origin main
```

2. `.env` 中启用：

```env
ENABLE_GIT_PUSH=true
```

脚本运行完成后自动 `git add / commit / push`，无变化时跳过。

## 常见问题

**视频抓取失败：** 升级 `pip install -U yt-dlp`，检查网络、地区限制或登录态。

**没有字幕：** 自动触发 ASR 转写；若转写也失败，基于视频简介生成笔记。

**重试失败任务：** `python main.py --retry-failed`

**重复处理：** SQLite 记录 `video_id`，状态 `done` 的视频自动跳过。使用 `--force` 强制重新处理。

## License

MIT
