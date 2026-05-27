# YouTube Knowledge MVP 项目需求文档

## 项目名称

`youtube-knowledge-mvp`

## 一、项目目标

开发一个 Python MVP 脚本项目。

**核心目标：**
将一批 YouTube 视频链接自动转换为本地 Markdown 知识笔记，并自动提交到 GitHub 私有仓库进行备份。

**核心链路：**

```
YouTube 链接
↓
抓取字幕 / 简介 / 外链 / 元数据
↓
调用 AI 整理内容
↓
生成 Markdown
↓
本地保存
↓
GitHub 自动备份
```

## 二、技术栈要求

1. 使用 Python 3.11+
2. 使用 `yt-dlp` 抓取 YouTube 视频信息、字幕、简介、标题、频道名、发布时间等
3. 使用 SQLite 做去重和任务状态记录
4. 使用 OpenAI API（兼容接口）整理内容，支持自定义 `OPENAI_BASE_URL` 和 `OPENAI_MODEL`
5. OpenAI API Key 从环境变量 `OPENAI_API_KEY` 读取
6. 使用 Git 命令行自动提交和推送
7. 使用 `.env` 管理配置
8. 项目支持 macOS / Windows
9. 支持 Docker 容器化运行（Dockerfile + docker-compose.yml）
10. 无字幕时默认使用 DashScope 云端 ASR 转写（不占本地资源），可选切换为 ModelScope/FunASR 本地转写
11. 支持浏览器 Cookie 登录，读取私有收藏、稍后观看等登录后可见内容

## 三、输入方式

项目根目录提供：

```
input_urls.txt
```

**文件格式：**

```
每行一个 YouTube 视频链接或播放列表链接
```

**脚本运行后：**

1. 自动读取 `input_urls.txt`
2. 如果是播放列表，自动展开里面的视频
3. 如果是单个视频，直接处理
4. 已经处理过的视频自动跳过
5. 新视频才继续处理

## 四、项目目录结构

```
youtube-knowledge-mvp/
  main.py
  requirements.txt
  Dockerfile
  docker-compose.yml
  .env.example
  .gitignore
  README.md
  input_urls.txt

  cookies/
    youtube.txt

  data/
    videos.db

  output/
    videos/
    raw/
      transcripts/
      descriptions/
      audio/
```

## 五、数据库设计

**数据库：** SQLite
**表名：** `videos`

| 字段 | 类型 |
|------|------|
| id | |
| video_id | |
| url | |
| title | |
| channel | |
| upload_date | |
| description | |
| description_links | |
| transcript_path | |
| markdown_path | |
| status | |
| error_message | |
| created_at | |
| updated_at | |

**status 支持：**

- `pending`
- `processing`
- `done`
- `failed`

## 六、抓取要求

每个视频需要抓取：

1. video_id
2. title
3. url
4. channel
5. upload_date
6. description
7. description 中的所有链接
8. transcript 字幕内容

**字幕优先级：**

```
1. zh
2. zh-Hans
3. zh-CN
4. en
```

**如果没有字幕：**

```
记录 "无字幕"
但仍然保存简介并生成 Markdown
```

## 七、AI 整理要求

需要把：

```
字幕 + 视频简介 + 外链
```

发送给 OpenAI API。

**默认模型：**

```
gpt-4o-mini
```

**输出格式：**

```markdown
# 视频标题

原视频：
频道：
发布时间：
处理时间：

## 内容总览

用 3 到 6 句话说明视频讲了什么、解决什么问题、给出了哪些主要方案或结论。

## 完整内容解析

按视频内容完整展开。教程类按方法/步骤整理，观点类按背景/观点/依据/结论整理。

## AI 优化与校正

列出对字幕识别错误、口语化表达、逻辑顺序做过哪些整理。

## 重要注意事项

汇总风险、限制、前提条件、账号安全或操作安全问题。

## 参考链接

保留视频简介和内容中有价值的链接。

## 搜索关键词

8 到 15 个关键词，方便以后检索。

## 原始材料

字幕/转写文件路径、简介文件路径、字幕状态和摘要。

## 最终总结

总结视频最有价值的信息、适合谁看、照做时最需要注意什么。
```

## 八、AI Prompt（需要写进代码中）

```
你是一个准确、完整的中文视频内容解析助手。

目标不是写短摘要，而是把 YouTube 视频中的完整信息整理成一份可保存、可执行、可搜索的 Markdown 笔记。请尽量还原视频讲到的全部关键内容，并对字幕识别错误、口语重复、顺序混乱的地方进行 AI 优化。

硬性要求：

1. 不要编造视频中没有的信息
2. 可以修正明显的语音识别错误、错别字、口头禅和重复表达，但不能改变原意
3. 如果某个地方无法确定，要写"视频中未明确说明"或"此处可能需要人工核对"
4. 不要输出完整原始字幕/转写稿，只输出摘要和原始文件路径
5. 不要使用表格，不要使用大量 emoji
6. 如果字幕为空，要明确写"该视频无可用字幕，本笔记主要基于视频简介整理"
7. 教程类要完整拆成方法、准备工作、步骤、关键注意事项
8. 观点类要完整拆成背景、观点、依据、反例或限制、结论
9. 只输出从"## 内容总览"开始的正文，不要输出一级标题和视频元信息
10. 最后必须有"## 最终总结"
11. 不要在结尾向用户提问
```

## 九、文件保存规则

每个视频生成一个 Markdown 文件。

**路径格式：**

```
output/videos/频道名/视频标题-video_id.md
```

**同时保存原始数据：**

```
output/raw/transcripts/video_id.txt
output/raw/descriptions/video_id.txt
output/raw/audio/video_id.mp3（音频转写时保存）
```

**要求：**

```
文件名自动清洗非法字符
避免 Windows / macOS 报错
```

## 十、GitHub 自动备份

如果 `.env` 中：

```
ENABLE_GIT_PUSH=true
```

则自动执行：

```bash
git add .
git commit -m "add youtube notes"
git push
```

**如果没有变化：**

```
不要报错
```

## 十一、命令行用法

**基础运行：**

```bash
python main.py
```

**支持参数：**

```bash
--input input_urls.txt
--no-ai
--no-git
--retry-failed
--force
--all-saved
--auth-sources yt:watchlater,yt:liked
--limit 5
--model gpt-4o-mini
```

**参数说明：**

| 参数 | 说明 |
|------|------|
| `--input` | 指定输入文件 |
| `--no-ai` | 跳过 AI 整理 |
| `--no-git` | 跳过 Git 提交 |
| `--retry-failed` | 重试失败的记录 |
| `--force` | 重新处理已完成的视频 |
| `--all-saved` | 读取登录账号的默认收藏来源（稍后观看、收藏/喜欢） |
| `--auth-sources` | 指定登录态来源，逗号分隔 |
| `--limit` | 最多处理多少个视频 |
| `--model` | 指定 OpenAI 模型 |

**登录态来源：**

| 来源 | 含义 |
|------|------|
| `yt:watchlater` | 稍后观看 |
| `yt:liked` | 收藏/喜欢 |
| `yt:playlists` | 账号播放列表 |
| `yt:history` | 观看历史 |
| `yt:subscriptions` | 订阅 feed |

## 十二、无字幕音频转写

当视频没有可用字幕时，默认使用 SiliconFlow 免费云端 ASR 转写，不占用本地资源。

**转写服务支持：**

| 服务 | 说明 | 默认 |
|------|------|------|
| SiliconFlow/SenseVoiceSmall | 免费云端 API，上传音频文件转写 | ✅ |
| DashScope/Qwen ASR | 云端 API，需音频可公网访问 | |
| ModelScope/FunASR | 本地开源模型，需安装 torch + funasr | |

**SiliconFlow 云端转写配置（默认，免费）：**

```env
ENABLE_AUDIO_TRANSCRIPTION=true
TRANSCRIPTION_PROVIDER=siliconflow
SILICONFLOW_API_KEY=你的 SiliconFlow API Key
```

从 https://cloud.siliconflow.cn 注册获取免费 API Key。

**DashScope 云端转写配置（备选）：**

```env
TRANSCRIPTION_PROVIDER=dashscope
DASHSCOPE_API_KEY=你的百炼 API Key
```

**本地转写配置（可选）：**

```env
TRANSCRIPTION_PROVIDER=modelscope
FUNASR_MODEL=paraformer-zh
```

**转写文本保存路径：**

```
output/raw/transcripts/video_id.txt
```

## 十三、YouTube 登录态支持

脚本不会保存 YouTube 密码，使用浏览器 Cookie 读取登录后可见内容。

**Cookie 文件方式（推荐 Docker）：**

导出 Netscape `cookies.txt` 格式，保存到：

```
cookies/youtube.txt
```

```env
YTDLP_COOKIES_FILE=cookies/youtube.txt
```

**浏览器 Cookie 方式（本机运行）：**

```env
YTDLP_COOKIES_FROM_BROWSER=chrome
```

## 十四、Docker 支持

提供 Dockerfile 和 docker-compose.yml，可直接容器化运行。

```bash
docker compose build
docker compose run --rm youtube-knowledge
docker compose run --rm youtube-knowledge python main.py --no-ai --no-git
docker compose run --rm youtube-knowledge python main.py --all-saved
```

`data/` 和 `output/` 目录通过 volume 挂载到本机。

## 十五、.env 完整配置

```env
OPENAI_API_KEY=
OPENAI_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1
OPENAI_MODEL=qwen3.6-plus
YTDLP_COOKIES_FILE=cookies/youtube.txt
YOUTUBE_IMPORT_SAVED=false
YOUTUBE_AUTH_SOURCES=yt:watchlater,yt:liked
ENABLE_AUDIO_TRANSCRIPTION=true
TRANSCRIPTION_PROVIDER=siliconflow
SILICONFLOW_API_KEY=
ENABLE_GIT_PUSH=false
GIT_COMMIT_MESSAGE=add youtube notes
```

## 十六、异常处理要求

1. 单个视频失败不能影响其他视频
2. 失败原因写入数据库 `error_message`
3. 控制台打印清晰日志
4. 支持重复运行
5. 支持断点续跑

## 十七、README.md 要求

README 中必须包含：

1. 安装方法
2. 如何配置 `.env`
3. 如何准备 `input_urls.txt`
4. 如何运行
5. 如何绑定 GitHub 仓库
6. 常见问题

## 十八、代码要求

```
1. 直接生成完整可运行代码
2. 不要只给伪代码
3. 代码要有清晰注释
4. 尽量简单
5. 不要过度工程化
```

## 十九、项目目标（长期规划）

**当前阶段：**

```
YouTube → Markdown → GitHub
```

**后期计划升级为：**

```
多平台知识采集系统
```

**未来可能接入：**

- YouTube
- 抖音
- B站
- 小红书
- 网页文章
- PDF
- GitHub Repo

**最终目标：**

```
统一个人知识库
```

**并最终形成：**

```
个人数字工作台 + AI 知识中枢
```

**实现：**

1. 所有项目统一入口
2. 所有知识统一管理
3. 所有数字资产统一整理
4. AI 可回顾历史项目、思路、做法
5. 构建长期个人知识系统
