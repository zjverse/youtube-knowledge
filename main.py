from __future__ import annotations

import argparse
import json
import os
import re
import sqlite3
import subprocess
import sys
import textwrap
import time
import urllib.request
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from dotenv import load_dotenv
from yt_dlp import YoutubeDL


ROOT_DIR = Path(__file__).resolve().parent
DATA_DIR = ROOT_DIR / "data"
DB_PATH = DATA_DIR / "videos.db"
OUTPUT_DIR = ROOT_DIR / "output"
VIDEOS_DIR = OUTPUT_DIR / "videos"
TRANSCRIPTS_DIR = OUTPUT_DIR / "raw" / "transcripts"
DESCRIPTIONS_DIR = OUTPUT_DIR / "raw" / "descriptions"
AUDIO_DIR = OUTPUT_DIR / "raw" / "audio"

DEFAULT_INPUT = ROOT_DIR / "input_urls.txt"
DEFAULT_MODEL = "gpt-4o-mini"
TRANSCRIPT_LANG_PRIORITY = ("zh", "zh-Hans", "zh-CN", "en")
NO_TRANSCRIPT_TEXT = "无字幕"
DEFAULT_SAVED_SOURCES = (":ytwatchlater", ":ytfav")
WARNED_MISSING_COOKIE_FILE = False
FUNASR_MODEL_INSTANCE: Any | None = None
SPECIAL_INPUT_SOURCES = {
    "yt:watchlater": ":ytwatchlater",
    "yt:later": ":ytwatchlater",
    "yt:liked": ":ytfav",
    "yt:favorites": ":ytfav",
    "yt:fav": ":ytfav",
    "yt:history": ":ythistory",
    "yt:subscriptions": ":ytsubs",
    "yt:subs": ":ytsubs",
    "yt:playlists": "https://www.youtube.com/feed/playlists",
}

SYSTEM_PROMPT = """你是一个准确、完整的中文视频内容解析助手。

目标不是写短摘要，而是把 YouTube 视频中的完整信息整理成一份可保存、可执行、可搜索的 Markdown 笔记。请尽量还原视频讲到的全部关键内容，并对字幕识别错误、口语重复、顺序混乱的地方进行 AI 优化。

硬性要求：

1. 不要编造视频中没有的信息
2. 可以修正明显的语音识别错误、错别字、口头禅和重复表达，但不能改变原意
3. 如果某个地方无法确定，要写“视频中未明确说明”或“此处可能需要人工核对”
4. 不要输出完整原始字幕/转写稿，只输出摘要和原始文件路径
5. 不要使用表格，不要使用大量 emoji
6. 如果字幕为空，要明确写“该视频无可用字幕，本笔记主要基于视频简介整理”
7. 教程类要完整拆成方法、准备工作、步骤、关键注意事项
8. 观点类要完整拆成背景、观点、依据、反例或限制、结论
9. 只输出从“## 内容总览”开始的正文，不要输出一级标题和视频元信息
10. 最后必须有“## 最终总结”
11. 不要在结尾向用户提问

固定输出格式：

## 内容总览

用 3 到 6 句话说明视频讲了什么、解决什么问题、给出了哪些主要方案或结论。

## 完整内容解析

按视频内容完整展开。

如果是教程类：

### 方法一：方法名称

适用场景：
- 说明这种方法适合什么情况

准备工作：
- 账号、工具、网络、设备、材料、前置条件

详细步骤：
1. 按照视频顺序写完整步骤
2. 每一步写清楚点击哪里、填写什么、选择什么、为什么这么做

关键细节：
- 视频中特别强调的细节、风控点、限制、绕坑点

如果视频有多个方法，继续输出“### 方法二：...”“### 方法三：...”。如果只有一个方法，只写一个方法，但要足够完整。

如果是观点类：

### 背景
### 核心观点
### 依据与例子
### 限制与反例
### 结论

## AI 优化与校正

- 列出你对字幕识别错误、口语化表达、逻辑顺序做过哪些整理
- 如果没有明显需要校正的地方，写“未发现明显需要校正的内容”
- 不要新增视频外事实

## 重要注意事项

- 汇总所有必须注意的风险、限制、前提条件、账号安全或操作安全问题

## 参考链接

- 保留视频简介和内容中有价值的链接

## 搜索关键词

- 8 到 15 个关键词，方便以后检索

## 原始材料

- 字幕/转写文件：
- 简介文件：
- 字幕/转写状态：
- 字幕/转写摘要：

## 最终总结

用一段话总结这个视频最有价值的信息、适合谁看、照做时最需要注意什么。
"""


@dataclass
class VideoRecord:
    video_id: str
    url: str
    title: str
    channel: str
    upload_date: str
    description: str
    description_links: list[str]
    transcript: str
    transcript_source: str
    transcript_path: Path
    description_path: Path
    markdown_path: Path


def log(message: str) -> None:
    print(f"[{datetime.now().strftime('%H:%M:%S')}] {message}", flush=True)


def ensure_directories() -> None:
    for path in (DATA_DIR, VIDEOS_DIR, TRANSCRIPTS_DIR, DESCRIPTIONS_DIR, AUDIO_DIR):
        path.mkdir(parents=True, exist_ok=True)


def connect_db() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS videos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            video_id TEXT NOT NULL UNIQUE,
            url TEXT,
            title TEXT,
            channel TEXT,
            upload_date TEXT,
            description TEXT,
            description_links TEXT,
            transcript_path TEXT,
            markdown_path TEXT,
            status TEXT NOT NULL DEFAULT 'pending',
            error_message TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
        """
    )
    conn.commit()
    return conn


def now_iso() -> str:
    return datetime.now().replace(microsecond=0).isoformat()


def read_input_urls(path: Path) -> list[str]:
    if not path.exists():
        raise FileNotFoundError(f"输入文件不存在：{path}")
    urls: list[str] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if stripped and not stripped.startswith("#"):
            urls.append(stripped)
    return urls


def ydl_opts(**extra: Any) -> dict[str, Any]:
    opts: dict[str, Any] = {
        "quiet": True,
        "no_warnings": True,
        "skip_download": True,
        "ignoreerrors": False,
        "extractor_args": {"youtube": {"skip": ["dash", "hls"]}},
    }
    opts.update(cookie_options())
    opts.update(extra)
    return opts


def cookie_options() -> dict[str, Any]:
    global WARNED_MISSING_COOKIE_FILE

    opts: dict[str, Any] = {}
    cookie_file = os.getenv("YTDLP_COOKIES_FILE", "").strip()
    cookies_from_browser = os.getenv("YTDLP_COOKIES_FROM_BROWSER", "").strip()

    if cookie_file:
        path = Path(cookie_file)
        if not path.is_absolute():
            path = ROOT_DIR / path
        if path.exists():
            opts["cookiefile"] = str(path)
        elif not WARNED_MISSING_COOKIE_FILE:
            log(f"Cookie 文件不存在，暂不使用登录态：{path}")
            WARNED_MISSING_COOKIE_FILE = True
    elif cookies_from_browser:
        opts["cookiesfrombrowser"] = parse_cookies_from_browser(cookies_from_browser)

    return opts


def has_auth_cookies() -> bool:
    return bool(cookie_options())


def parse_cookies_from_browser(value: str) -> tuple[str, str | None, str | None, str | None]:
    match = re.fullmatch(
        r"(?P<name>[^+:]+)(?:\s*\+\s*(?P<keyring>[^:]+))?(?:\s*:\s*(?!:)(?P<profile>.+?))?(?:\s*::\s*(?P<container>.+))?",
        value,
    )
    if not match:
        raise ValueError(f"YTDLP_COOKIES_FROM_BROWSER 格式不正确：{value}")
    browser_name, keyring, profile, container = match.group("name", "keyring", "profile", "container")
    return (browser_name.lower(), profile, keyring.upper() if keyring else None, container)


def normalize_input_source(value: str) -> str:
    return SPECIAL_INPUT_SOURCES.get(value.strip().lower(), value.strip())


def parse_source_list(value: str | None) -> list[str]:
    if not value:
        return []
    sources: list[str] = []
    for item in re.split(r"[,\n]", value):
        item = item.strip()
        if item:
            sources.append(normalize_input_source(item))
    return sources


def build_sources(input_urls: list[str], include_all_saved: bool, auth_sources: str | None) -> list[str]:
    sources = [normalize_input_source(url) for url in input_urls]
    if include_all_saved or parse_bool_env("YOUTUBE_IMPORT_SAVED", False):
        configured_sources = parse_source_list(auth_sources or os.getenv("YOUTUBE_AUTH_SOURCES"))
        sources.extend(configured_sources or list(DEFAULT_SAVED_SOURCES))

    seen: set[str] = set()
    unique_sources: list[str] = []
    for source in sources:
        if source not in seen:
            seen.add(source)
            unique_sources.append(source)
    return unique_sources


def extract_video_targets(input_urls: list[str]) -> list[dict[str, str]]:
    targets: list[dict[str, str]] = []
    seen_ids: set[str] = set()

    for input_url in input_urls:
        log(f"解析输入：{input_url}")
        with YoutubeDL(ydl_opts(extract_flat="in_playlist")) as ydl:
            info = ydl.extract_info(input_url, download=False)

        entries = info.get("entries") if isinstance(info, dict) else None
        if entries:
            for entry in entries:
                if not entry:
                    continue
                video_id = entry.get("id") or entry.get("url")
                if not video_id or video_id in seen_ids:
                    continue
                seen_ids.add(video_id)
                webpage_url = entry.get("webpage_url") or entry.get("url") or f"https://www.youtube.com/watch?v={video_id}"
                if not webpage_url.startswith("http"):
                    webpage_url = f"https://www.youtube.com/watch?v={video_id}"
                targets.append({"video_id": video_id, "url": webpage_url})
        else:
            video_id = info.get("id") if isinstance(info, dict) else None
            if not video_id:
                video_id = guess_video_id(input_url)
            if video_id and video_id not in seen_ids:
                seen_ids.add(video_id)
                targets.append({"video_id": video_id, "url": input_url})

    return targets


def guess_video_id(url: str) -> str | None:
    parsed = urlparse(url)
    if parsed.netloc.endswith("youtu.be"):
        return parsed.path.strip("/") or None
    match = re.search(r"(?:v=|/shorts/|/embed/)([A-Za-z0-9_-]{6,})", url)
    return match.group(1) if match else None


def should_process(conn: sqlite3.Connection, video_id: str, retry_failed: bool, force: bool) -> bool:
    row = conn.execute("SELECT status FROM videos WHERE video_id = ?", (video_id,)).fetchone()
    if row is None:
        return True
    status = row["status"]
    if force:
        return True
    if status == "done" and not force:
        log(f"跳过已完成视频：{video_id}")
        return False
    if status == "failed" and not retry_failed:
        log(f"跳过失败记录：{video_id}（使用 --retry-failed 可重试）")
        return False
    return True


def upsert_status(
    conn: sqlite3.Connection,
    video_id: str,
    url: str,
    status: str,
    error_message: str | None = None,
) -> None:
    timestamp = now_iso()
    conn.execute(
        """
        INSERT INTO videos (video_id, url, status, error_message, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?)
        ON CONFLICT(video_id) DO UPDATE SET
            url = excluded.url,
            status = excluded.status,
            error_message = excluded.error_message,
            updated_at = excluded.updated_at
        """,
        (video_id, url, status, error_message, timestamp, timestamp),
    )
    conn.commit()


def update_video_done(conn: sqlite3.Connection, record: VideoRecord) -> None:
    conn.execute(
        """
        UPDATE videos SET
            url = ?,
            title = ?,
            channel = ?,
            upload_date = ?,
            description = ?,
            description_links = ?,
            transcript_path = ?,
            markdown_path = ?,
            status = 'done',
            error_message = NULL,
            updated_at = ?
        WHERE video_id = ?
        """,
        (
            record.url,
            record.title,
            record.channel,
            record.upload_date,
            record.description,
            json.dumps(record.description_links, ensure_ascii=False),
            str(record.transcript_path.relative_to(ROOT_DIR)),
            str(record.markdown_path.relative_to(ROOT_DIR)),
            now_iso(),
            record.video_id,
        ),
    )
    conn.commit()


def fetch_video_record(url: str) -> VideoRecord:
    with YoutubeDL(ydl_opts(writesubtitles=True, writeautomaticsub=True, subtitleslangs=list(TRANSCRIPT_LANG_PRIORITY))) as ydl:
        info = ydl.extract_info(url, download=False)

    video_id = require_text(info.get("id"), "video_id")
    title = clean_text(info.get("title") or video_id)
    channel = clean_text(info.get("channel") or info.get("uploader") or "Unknown Channel")
    upload_date = format_upload_date(info.get("upload_date") or "")
    description = info.get("description") or ""
    description_links = extract_links(description)
    transcript_path = TRANSCRIPTS_DIR / f"{video_id}.txt"
    description_path = DESCRIPTIONS_DIR / f"{video_id}.txt"

    transcript = fetch_best_transcript(info)
    transcript_source = "youtube_subtitle" if transcript != NO_TRANSCRIPT_TEXT else "none"
    if transcript == NO_TRANSCRIPT_TEXT and parse_bool_env("ENABLE_AUDIO_TRANSCRIPTION", True):
        cached_transcript = read_cached_transcript(transcript_path)
        if cached_transcript:
            log(f"复用已缓存音频转写：{video_id}")
            transcript = cached_transcript
            transcript_source = "audio_transcription:cached"
        else:
            transcript = transcribe_audio_fallback(info, video_id)
            if transcript != NO_TRANSCRIPT_TEXT:
                provider = os.getenv("TRANSCRIPTION_PROVIDER", "siliconflow").strip().lower()
                transcript_source = f"audio_transcription:{provider}"

    transcript_path.write_text(transcript, encoding="utf-8")
    description_path.write_text(description, encoding="utf-8")

    markdown_path = build_markdown_path(channel, title, video_id)

    return VideoRecord(
        video_id=video_id,
        url=info.get("webpage_url") or url,
        title=title,
        channel=channel,
        upload_date=upload_date,
        description=description,
        description_links=description_links,
        transcript=transcript,
        transcript_source=transcript_source,
        transcript_path=transcript_path,
        description_path=description_path,
        markdown_path=markdown_path,
    )


def read_cached_transcript(transcript_path: Path) -> str:
    if not transcript_path.exists():
        return ""
    transcript = transcript_path.read_text(encoding="utf-8").strip()
    if not transcript or transcript == NO_TRANSCRIPT_TEXT:
        return ""
    return transcript


def require_text(value: Any, field_name: str) -> str:
    if value is None or str(value).strip() == "":
        raise ValueError(f"缺少必要字段：{field_name}")
    return str(value)


def clean_text(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip()


def format_upload_date(value: str) -> str:
    if re.fullmatch(r"\d{8}", value):
        return f"{value[:4]}-{value[4:6]}-{value[6:]}"
    return value


def extract_links(text: str) -> list[str]:
    candidates = re.findall(r"https?://[^\s<>)\"']+", text)
    cleaned: list[str] = []
    seen: set[str] = set()
    for link in candidates:
        link = link.rstrip(".,;:!?，。；：！？")
        if link not in seen:
            seen.add(link)
            cleaned.append(link)
    return cleaned


def fetch_best_transcript(info: dict[str, Any]) -> str:
    subtitle_sources = [info.get("subtitles") or {}, info.get("automatic_captions") or {}]
    for language in TRANSCRIPT_LANG_PRIORITY:
        for subtitles in subtitle_sources:
            entries = subtitles.get(language)
            if not entries:
                continue
            subtitle_entry = choose_subtitle_entry(entries)
            if not subtitle_entry:
                continue
            try:
                raw = download_text(subtitle_entry["url"])
                transcript = subtitle_to_text(raw, subtitle_entry.get("ext", ""))
                if transcript.strip():
                    return transcript.strip()
            except Exception as exc:
                log(f"字幕下载失败，尝试下一个字幕：{language} ({exc})")
    return NO_TRANSCRIPT_TEXT


def transcribe_audio_fallback(info: dict[str, Any], video_id: str) -> str:
    provider = os.getenv("TRANSCRIPTION_PROVIDER", "siliconflow").strip().lower()
    log(f"未找到字幕，开始音频转写：{video_id} ({provider})")
    try:
        if provider in {"siliconflow", "silicon", "sf"}:
            audio_path = download_audio_for_transcription(info.get("webpage_url") or info.get("original_url") or info.get("url"), video_id)
            transcript = transcribe_audio_siliconflow(audio_path)
            audio_path.unlink(missing_ok=True)
        elif provider in {"modelscope", "funasr", "paraformer"}:
            audio_path = download_audio_for_transcription(info.get("webpage_url") or info.get("original_url") or info.get("url"), video_id)
            transcript = transcribe_audio_file_modelscope(audio_path)
        elif provider in {"dashscope", "dashscope_qwen", "qwen"}:
            audio_url = select_public_audio_url(info)
            transcript = transcribe_audio_url_dashscope_qwen(audio_url)
        else:
            raise RuntimeError(f"不支持的转写服务：{provider}")
        if transcript.strip():
            log(f"音频转写完成：{video_id}")
            return transcript.strip()
        log(f"音频转写为空：{video_id}")
    except Exception as exc:
        log(f"音频转写失败，继续按无字幕处理：{video_id} ({type(exc).__name__}: {exc})")
    return NO_TRANSCRIPT_TEXT


def transcribe_audio_siliconflow(audio_path: Path) -> str:
    import requests

    api_key = os.getenv("SILICONFLOW_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("未设置 SILICONFLOW_API_KEY，无法调用 SiliconFlow ASR。")

    model = os.getenv("SILICONFLOW_ASR_MODEL", "FunAudioLLM/SenseVoiceSmall")
    url = "https://api.siliconflow.cn/v1/audio/transcriptions"
    headers = {"Authorization": f"Bearer {api_key}"}

    with open(audio_path, "rb") as audio_file:
        files = {
            "file": (audio_path.name, audio_file, "audio/mpeg"),
            "model": (None, model),
        }
        response = requests.post(url, headers=headers, files=files, timeout=300)

    if response.status_code != 200:
        raise RuntimeError(f"SiliconFlow ASR 失败：HTTP {response.status_code} {response.text}")

    result = response.json()
    text = result.get("text", "")
    if not text.strip():
        raise RuntimeError(f"SiliconFlow ASR 返回空文本：{result}")
    return text


def download_audio_for_transcription(url: str | None, video_id: str) -> Path:
    if not url:
        raise RuntimeError("缺少视频 URL，无法下载音频")

    source_suffixes = {".mp3", ".m4a", ".webm", ".opus", ".aac", ".wav"}
    existing = sorted(
        path
        for path in AUDIO_DIR.glob(f"{video_id}.*")
        if path.suffix in source_suffixes and ".16k" not in path.name and path.suffix != ".part"
    )
    if existing:
        return existing[0]

    outtmpl = str(AUDIO_DIR / f"{video_id}.%(ext)s")
    with YoutubeDL(
        ydl_opts(
            skip_download=False,
            format="bestaudio/best",
            outtmpl=outtmpl,
            noplaylist=True,
            postprocessors=[
                {
                    "key": "FFmpegExtractAudio",
                    "preferredcodec": "mp3",
                    "preferredquality": "64",
                }
            ],
        )
    ) as ydl:
        ydl.extract_info(url, download=True)

    audio_path = AUDIO_DIR / f"{video_id}.mp3"
    if audio_path.exists():
        return audio_path
    candidates = sorted(
        path
        for path in AUDIO_DIR.glob(f"{video_id}.*")
        if path.suffix in source_suffixes and ".16k" not in path.name and path.suffix != ".part"
    )
    if candidates:
        return candidates[0]
    raise FileNotFoundError(f"音频下载后未找到文件：{video_id}")


def transcribe_audio_file_modelscope(audio_path: Path) -> str:
    global FUNASR_MODEL_INSTANCE

    try:
        from funasr import AutoModel
    except ImportError as exc:
        raise RuntimeError("缺少 funasr/modelscope，请重新构建 Docker 镜像或运行 pip install -r requirements.txt。") from exc

    wav_path = ensure_wav_16k(audio_path)
    if FUNASR_MODEL_INSTANCE is None:
        model_name = os.getenv("FUNASR_MODEL", "paraformer-zh")
        vad_model = os.getenv("FUNASR_VAD_MODEL", "fsmn-vad") or None
        punc_model = os.getenv("FUNASR_PUNC_MODEL", "ct-punc") or None
        device = os.getenv("FUNASR_DEVICE", "cpu")
        kwargs: dict[str, Any] = {
            "model": model_name,
            "vad_model": vad_model,
            "punc_model": punc_model,
            "device": device,
        }
        if os.getenv("FUNASR_MODEL_HUB", "ms"):
            kwargs["model_hub"] = os.getenv("FUNASR_MODEL_HUB", "ms")
        kwargs = {key: value for key, value in kwargs.items() if value is not None}
        try:
            FUNASR_MODEL_INSTANCE = AutoModel(**kwargs)
        except TypeError:
            kwargs.pop("model_hub", None)
            FUNASR_MODEL_INSTANCE = AutoModel(**kwargs)

    batch_size_s = int(os.getenv("FUNASR_BATCH_SIZE_S", "300"))
    hotword = os.getenv("FUNASR_HOTWORD", "").strip() or None
    result = FUNASR_MODEL_INSTANCE.generate(
        input=str(wav_path),
        batch_size_s=batch_size_s,
        hotword=hotword,
    )
    return extract_funasr_text(result)


def extract_funasr_text(result: Any) -> str:
    texts: list[str] = []

    def visit(value: Any) -> None:
        if isinstance(value, dict):
            text = value.get("text")
            if isinstance(text, str):
                cleaned = clean_caption_line(text)
                if cleaned:
                    texts.append(cleaned)
            for child in value.values():
                visit(child)
        elif isinstance(value, list):
            for item in value:
                visit(item)

    visit(result)
    return dedupe_neighbor_lines(texts)


def ensure_wav_16k(audio_path: Path) -> Path:
    wav_path = audio_path.with_suffix(".16k.wav")
    if wav_path.exists():
        return wav_path
    command = [
        "ffmpeg",
        "-y",
        "-i",
        str(audio_path),
        "-ac",
        "1",
        "-ar",
        "16000",
        "-vn",
        str(wav_path),
    ]
    result = subprocess.run(command, cwd=ROOT_DIR, text=True, capture_output=True)
    if result.returncode != 0:
        raise RuntimeError(f"ffmpeg 转换音频失败：{(result.stderr or result.stdout).strip()}")
    return wav_path


def select_public_audio_url(info: dict[str, Any]) -> str:
    direct_url = info.get("url")
    if isinstance(direct_url, str) and direct_url.startswith("http"):
        return direct_url

    formats = info.get("formats") or []
    candidates: list[dict[str, Any]] = []
    for fmt in formats:
        url = fmt.get("url")
        if not isinstance(url, str) or not url.startswith("http"):
            continue
        if fmt.get("acodec") == "none":
            continue
        candidates.append(fmt)

    if not candidates:
        raise RuntimeError("未找到可供云端访问的音频 URL")

    def score(fmt: dict[str, Any]) -> tuple[int, float, int]:
        audio_only = 1 if fmt.get("vcodec") == "none" else 0
        abr = float(fmt.get("abr") or fmt.get("tbr") or 0)
        filesize = int(fmt.get("filesize") or fmt.get("filesize_approx") or 0)
        return (audio_only, abr, filesize)

    best = max(candidates, key=score)
    return best["url"]


def transcribe_audio_url_dashscope_qwen(audio_url: str) -> str:
    import requests

    api_key = os.getenv("DASHSCOPE_API_KEY") or os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise RuntimeError("未设置 DASHSCOPE_API_KEY 或 OPENAI_API_KEY，无法调用云端语音识别。")

    base_url = os.getenv("DASHSCOPE_API_BASE", "https://dashscope.aliyuncs.com/api/v1").rstrip("/")
    submit_url = f"{base_url}/services/audio/asr/transcription"
    query_url_base = f"{base_url}/tasks/"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "X-DashScope-Async": "enable",
    }
    payload = {
        "model": os.getenv("DASHSCOPE_ASR_MODEL", "qwen3-asr-flash-filetrans"),
        "input": {"file_url": audio_url},
        "parameters": {
            "channel_id": [0],
            "enable_itn": False,
            "enable_words": False,
        },
    }
    language = os.getenv("DASHSCOPE_ASR_LANGUAGE", "").strip()
    if language:
        payload["parameters"]["language"] = language

    submit = requests.post(submit_url, headers=headers, json=payload, timeout=60)
    if submit.status_code != 200:
        raise RuntimeError(f"DashScope ASR 提交失败：HTTP {submit.status_code} {submit.text}")
    task_id = (submit.json().get("output") or {}).get("task_id")
    if not task_id:
        raise RuntimeError(f"DashScope ASR 提交返回异常：{submit.text}")

    timeout_seconds = int(os.getenv("DASHSCOPE_ASR_TIMEOUT_SECONDS", "1800"))
    deadline = time.time() + timeout_seconds
    last_payload: dict[str, Any] = {}
    while time.time() < deadline:
        time.sleep(3)
        query = requests.get(f"{query_url_base}{task_id}", headers=headers, timeout=60)
        if query.status_code != 200:
            raise RuntimeError(f"DashScope ASR 查询失败：HTTP {query.status_code} {query.text}")
        last_payload = query.json()
        output = last_payload.get("output") or {}
        status = str(output.get("task_status") or "").upper()
        if status == "SUCCEEDED":
            transcription_url = ((output.get("result") or {}).get("transcription_url"))
            if not transcription_url:
                raise RuntimeError(f"DashScope ASR 成功但缺少 transcription_url：{last_payload}")
            result = requests.get(transcription_url, timeout=120)
            result.raise_for_status()
            return extract_transcription_text(result.json())
        if status in {"FAILED", "UNKNOWN"}:
            raise RuntimeError(f"DashScope ASR 任务失败：{last_payload}")

    raise TimeoutError(f"DashScope ASR 超时：{last_payload}")


def extract_transcription_text(payload: Any) -> str:
    texts: list[str] = []

    def visit(value: Any) -> None:
        if isinstance(value, dict):
            text = value.get("text")
            if isinstance(text, str):
                cleaned = clean_caption_line(text)
                if cleaned:
                    texts.append(cleaned)
            for child in value.values():
                visit(child)
        elif isinstance(value, list):
            for item in value:
                visit(item)

    visit(payload)
    return dedupe_neighbor_lines(texts)


def choose_subtitle_entry(entries: list[dict[str, Any]]) -> dict[str, Any] | None:
    ext_priority = ("vtt", "srv3", "ttml", "json3")
    for ext in ext_priority:
        for entry in entries:
            if entry.get("url") and entry.get("ext") == ext:
                return entry
    for entry in entries:
        if entry.get("url"):
            return entry
    return None


def download_text(url: str) -> str:
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(request, timeout=30) as response:
        charset = response.headers.get_content_charset() or "utf-8"
        return response.read().decode(charset, errors="replace")


def subtitle_to_text(raw: str, ext: str) -> str:
    if ext == "json3" or raw.lstrip().startswith("{"):
        return json3_to_text(raw)
    return caption_markup_to_text(raw)


def json3_to_text(raw: str) -> str:
    data = json.loads(raw)
    lines: list[str] = []
    for event in data.get("events", []):
        segments = event.get("segs") or []
        text = "".join(segment.get("utf8", "") for segment in segments)
        text = clean_caption_line(text)
        if text:
            lines.append(text)
    return dedupe_neighbor_lines(lines)


def caption_markup_to_text(raw: str) -> str:
    lines: list[str] = []
    for line in raw.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.upper().startswith("WEBVTT"):
            continue
        if stripped.startswith(("NOTE", "Kind:", "Language:")):
            continue
        if "-->" in stripped:
            continue
        if re.fullmatch(r"\d+", stripped):
            continue
        stripped = re.sub(r"<[^>]+>", "", stripped)
        stripped = clean_caption_line(stripped)
        if stripped:
            lines.append(stripped)
    return dedupe_neighbor_lines(lines)


def clean_caption_line(line: str) -> str:
    line = line.replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">")
    line = line.replace("\u200b", "").replace("\ufeff", "")
    return re.sub(r"\s+", " ", line).strip()


def dedupe_neighbor_lines(lines: list[str]) -> str:
    result: list[str] = []
    previous = ""
    for line in lines:
        if line != previous:
            result.append(line)
        previous = line
    return "\n".join(result)


def build_markdown_path(channel: str, title: str, video_id: str) -> Path:
    channel_dir = VIDEOS_DIR / safe_filename(channel)
    channel_dir.mkdir(parents=True, exist_ok=True)
    return channel_dir / f"{safe_filename(title)}-{safe_filename(video_id)}.md"


def safe_filename(value: str, max_length: int = 120) -> str:
    value = value.strip().strip(".")
    value = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", value)
    value = re.sub(r"\s+", " ", value)
    value = value[:max_length].strip().strip(".")
    reserved = {
        "CON",
        "PRN",
        "AUX",
        "NUL",
        *(f"COM{i}" for i in range(1, 10)),
        *(f"LPT{i}" for i in range(1, 10)),
    }
    if not value or value.upper() in reserved:
        return "untitled"
    return value


def generate_markdown(record: VideoRecord, no_ai: bool, model: str) -> str:
    if no_ai:
        return build_fallback_markdown(record, "未调用 AI：本文件由 --no-ai 模式生成。")

    if not os.getenv("OPENAI_API_KEY"):
        raise RuntimeError("未设置 OPENAI_API_KEY。可配置 .env，或使用 --no-ai 跳过 AI 整理。")

    try:
        from openai import OpenAI
    except ImportError as exc:
        raise RuntimeError("OpenAI SDK 导入失败，请先运行 pip install -r requirements.txt。") from exc

    client = OpenAI(base_url=os.getenv("OPENAI_BASE_URL") or None)
    try:
        response = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": build_ai_user_content(record)},
            ],
            temperature=0.2,
        )
    except Exception as exc:
        if not is_data_inspection_error(exc):
            raise
        log("AI 输出触发内容检查，改用中性风险提示版本重试。")
        response = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": build_ai_user_content(record, safer=True)},
            ],
            temperature=0.1,
        )
    content = response.choices[0].message.content or ""
    if not content.strip():
        raise RuntimeError("OpenAI 返回空内容")
    return ensure_markdown_metadata(record, content.strip())


def is_data_inspection_error(exc: Exception) -> bool:
    text = str(exc)
    return "data_inspection_failed" in text or "DataInspectionFailed" in text


def build_ai_user_content(record: VideoRecord, safer: bool = False) -> str:
    links = "\n".join(f"- {link}" for link in record.description_links) or "无"
    transcript = "" if record.transcript == NO_TRANSCRIPT_TEXT else record.transcript
    transcript_status = transcript_status_label(record)
    safety_note = ""
    if safer:
        safety_note = """
        额外要求：
        - 如果视频提到第三方账号购买、优惠口令、支付方式或账号交易，只做中性概述和风险提示。
        - 不要写成推广文案，不要鼓励购买，不要展开付款引导；优先建议使用官方注册/改区路径。
        - 可以保留“视频提到某平台/某口令/某价格”这类事实，但要明确这是视频内容而非推荐。
        """
    return textwrap.dedent(
        f"""
        请按固定格式输出 Markdown 笔记正文。
        重点是“完整内容解析”，不是短摘要。
        请尽量覆盖视频中的所有重要步骤、方法、限制、注意事项和链接。
        对字幕中的明显错别字、语音识别错误、口头禅和重复句进行整理优化，但不要新增视频外事实。
        不要输出一级标题，不要重复视频元信息，不要输出完整原始字幕。
        {safety_note}

        视频标题：{record.title}
        原视频：{record.url}
        频道：{record.channel}
        发布时间：{record.upload_date or "未知"}
        处理时间：{now_iso()}
        字幕/转写状态：{transcript_status}
        字幕/转写文件：{record.transcript_path.relative_to(ROOT_DIR)}
        简介文件：{record.description_path.relative_to(ROOT_DIR)}

        参考链接：
        {links}

        视频简介：
        {record.description or "无"}

        字幕/转写文本：
        {transcript or "该视频无可用字幕"}
        """
    ).strip()


def ensure_markdown_metadata(record: VideoRecord, content: str) -> str:
    body = strip_generated_header(content)
    markdown = build_markdown_header(record) + "\n\n" + body
    if "## 原始材料" not in markdown:
        transcript_status = transcript_status_label(record)
        transcript_summary = (
            "该视频无可用字幕，本笔记主要基于视频简介整理。"
            if record.transcript == NO_TRANSCRIPT_TEXT
            else summarize_transcript_for_note(record.transcript)
        )
        markdown = markdown.rstrip() + textwrap.dedent(
            f"""

            ## 原始材料

            - 字幕/转写文件：{record.transcript_path.relative_to(ROOT_DIR)}
            - 简介文件：{record.description_path.relative_to(ROOT_DIR)}
            - 字幕/转写状态：{transcript_status}
            - 字幕/转写摘要：{transcript_summary}
            """
        )
    return markdown.rstrip() + "\n"


def strip_generated_header(content: str) -> str:
    lines = content.strip().splitlines()
    while lines and (
        lines[0].startswith("# ")
        or lines[0].startswith("原视频：")
        or lines[0].startswith("频道：")
        or lines[0].startswith("发布时间：")
        or lines[0].startswith("处理时间：")
    ):
        lines.pop(0)
        while lines and not lines[0].strip():
            lines.pop(0)
    return "\n".join(lines).strip()


def summarize_transcript_for_note(transcript: str, max_chars: int = 800) -> str:
    text = re.sub(r"\s+", " ", transcript).strip()
    if len(text) <= max_chars:
        return text
    return text[:max_chars].rstrip() + "..."


def transcript_status_label(record: VideoRecord) -> str:
    if record.transcript == NO_TRANSCRIPT_TEXT:
        return "无可用字幕/转写"
    if record.transcript_source.startswith("audio_transcription"):
        provider = record.transcript_source.split(":", 1)[1] if ":" in record.transcript_source else "modelscope"
        provider_label = {
            "cached": "缓存的 ModelScope/FunASR",
            "modelscope": "ModelScope/FunASR",
            "funasr": "ModelScope/FunASR",
            "paraformer": "ModelScope/FunASR",
            "siliconflow": "SiliconFlow/SenseVoice",
            "silicon": "SiliconFlow/SenseVoice",
            "sf": "SiliconFlow/SenseVoice",
            "dashscope": "DashScope",
            "dashscope_qwen": "DashScope/Qwen",
            "qwen": "DashScope/Qwen",
        }.get(provider, provider)
        return f"无 YouTube 字幕，已使用 {provider_label} 音频转写"
    return "YouTube 字幕/自动字幕"


def build_fallback_markdown(record: VideoRecord, note: str) -> str:
    links = "\n".join(f"- {link}" for link in record.description_links) or "无"
    transcript_status = transcript_status_label(record)
    transcript_summary = (
        "该视频无可用字幕，本笔记主要基于视频简介整理。"
        if record.transcript == NO_TRANSCRIPT_TEXT
        else summarize_transcript_for_note(record.transcript)
    )
    return f"""{build_markdown_header(record)}

## 一句话总结

{note}

## 核心内容

未进行 AI 整理，请查看下方视频简介和原始字幕。

## 详细笔记

暂无。

## 博主简介内容

{record.description or "无"}

## 参考链接

{links}

## 可执行清单

- 查看原视频
- 阅读视频简介
- 根据需要补充人工笔记

## 适合以后搜索的关键词

- {record.title}
- {record.channel}

## 原始材料

- 字幕/转写文件：{record.transcript_path.relative_to(ROOT_DIR)}
- 简介文件：{record.description_path.relative_to(ROOT_DIR)}
- 字幕/转写状态：{transcript_status}
- 字幕/转写摘要：{transcript_summary}
"""


def build_markdown_header(record: VideoRecord) -> str:
    return f"""# {record.title}

原视频：{record.url}
频道：{record.channel}
发布时间：{record.upload_date or "未知"}
处理时间：{now_iso()}"""


def save_markdown(record: VideoRecord, content: str) -> None:
    record.markdown_path.parent.mkdir(parents=True, exist_ok=True)
    record.markdown_path.write_text(content, encoding="utf-8")


def git_backup(enabled: bool) -> None:
    if not enabled:
        return
    if not (ROOT_DIR / ".git").exists():
        log("未检测到 .git 目录，跳过 Git 备份。")
        return
    if not has_git_changes():
        log("没有文件变化，跳过 Git 提交。")
        return

    run_git(["git", "add", "."])
    if not has_git_staged_changes():
        log("没有可提交变化，跳过 Git 提交。")
        return

    commit = subprocess.run(
        ["git", "commit", "-m", os.getenv("GIT_COMMIT_MESSAGE", "add youtube notes")],
        cwd=ROOT_DIR,
        text=True,
        capture_output=True,
    )
    if commit.returncode != 0:
        combined = f"{commit.stdout}\n{commit.stderr}"
        if "nothing to commit" in combined.lower():
            log("没有可提交变化，跳过 Git 提交。")
            return
        raise RuntimeError(f"git commit 失败：{combined.strip()}")

    run_git(["git", "push"])
    log("Git 备份完成。")


def has_git_changes() -> bool:
    result = run_git(["git", "status", "--porcelain"], check=False)
    return bool(result.stdout.strip())


def has_git_staged_changes() -> bool:
    result = run_git(["git", "diff", "--cached", "--quiet"], check=False)
    return result.returncode == 1


def run_git(command: list[str], check: bool = True) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(command, cwd=ROOT_DIR, text=True, capture_output=True)
    if check and result.returncode != 0:
        raise RuntimeError(f"{' '.join(command)} 失败：{(result.stderr or result.stdout).strip()}")
    return result


def parse_bool_env(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "y", "on"}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="YouTube 链接转 Markdown 知识笔记")
    parser.add_argument("--input", default=str(DEFAULT_INPUT), help="输入 URL 文件，默认 input_urls.txt")
    parser.add_argument("--no-ai", action="store_true", help="跳过 AI 整理，直接生成基础 Markdown")
    parser.add_argument("--no-git", action="store_true", help="跳过 Git 提交和推送")
    parser.add_argument("--retry-failed", action="store_true", help="重试数据库中状态为 failed 的视频")
    parser.add_argument("--force", action="store_true", help="重新处理已完成的视频")
    parser.add_argument("--all-saved", action="store_true", help="处理登录账号的默认收藏来源：稍后观看和收藏/喜欢")
    parser.add_argument("--auth-sources", help="逗号分隔的登录态来源，如 yt:watchlater,yt:liked,yt:playlists")
    parser.add_argument("--limit", type=int, help="最多处理多少个视频，适合先预览格式")
    parser.add_argument("--model", default=os.getenv("OPENAI_MODEL", DEFAULT_MODEL), help=f"OpenAI 模型，默认 {DEFAULT_MODEL}")
    return parser.parse_args()


def process_target(
    conn: sqlite3.Connection,
    target: dict[str, str],
    no_ai: bool,
    model: str,
    retry_failed: bool,
    force: bool,
) -> bool:
    video_id = target["video_id"]
    url = target["url"]
    if not should_process(conn, video_id, retry_failed, force):
        return False

    log(f"开始处理：{url}")
    upsert_status(conn, video_id, url, "processing")
    try:
        record = fetch_video_record(url)
        markdown = generate_markdown(record, no_ai=no_ai, model=model)
        save_markdown(record, markdown)
        update_video_done(conn, record)
        log(f"完成：{record.title}")
        return True
    except Exception as exc:
        error = f"{type(exc).__name__}: {exc}"
        upsert_status(conn, video_id, url, "failed", error)
        log(f"失败：{url}\n  {error}")
        return False


def main() -> int:
    load_dotenv(ROOT_DIR / ".env")
    ensure_directories()
    args = parse_args()
    input_path = Path(args.input)
    if not input_path.is_absolute():
        input_path = ROOT_DIR / input_path

    conn = connect_db()
    try:
        input_urls = read_input_urls(input_path)
        sources = build_sources(input_urls, args.all_saved, args.auth_sources)
        if not sources:
            log(f"输入文件为空：{input_path}")
            return 0

        if args.all_saved:
            log("已启用 --all-saved，将尝试读取登录账号的收藏来源。")
            if not has_auth_cookies():
                log("未检测到可用 Cookie，私有收藏可能无法读取。请配置 cookies/youtube.txt 或 YTDLP_COOKIES_FROM_BROWSER。")
        targets = extract_video_targets(sources)
        if not targets:
            log("没有解析到可处理的视频。")
            return 0
        if args.limit is not None:
            targets = targets[: max(args.limit, 0)]

        log(f"共解析到 {len(targets)} 个视频。")
        processed_count = 0
        for target in targets:
            processed = process_target(
                conn,
                target,
                no_ai=args.no_ai,
                model=args.model,
                retry_failed=args.retry_failed,
                force=args.force,
            )
            processed_count += int(processed)
            time.sleep(0.2)

        enable_git_push = parse_bool_env("ENABLE_GIT_PUSH", False) and not args.no_git
        git_backup(enable_git_push)
        log(f"运行结束，本次新处理 {processed_count} 个视频。")
        return 0
    finally:
        conn.close()


if __name__ == "__main__":
    sys.exit(main())
