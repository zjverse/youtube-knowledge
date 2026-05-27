from __future__ import annotations

import os
import queue
import sqlite3
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv
from yt_dlp import YoutubeDL

import main

load_dotenv(main.ROOT_DIR / ".env")

log_queue: queue.Queue[str] = queue.Queue()
stop_event = threading.Event()
processing_thread: threading.Thread | None = None

PREDEFINED_SOURCES = {
    "yt:watchlater": "稍后观看",
    "yt:liked": "喜欢的视频",
    "yt:history": "观看历史",
    "yt:subscriptions": "订阅 Feed",
}


def queue_log(message: str) -> None:
    log_queue.put(f"[{datetime.now().strftime('%H:%M:%S')}] {message}")


def monkey_patch_log() -> None:
    original_log = main.log

    def patched_log(message: str) -> None:
        original_log(message)
        queue_log(message)

    main.log = patched_log


def fetch_sources_info() -> dict:
    """Fetch available sources and their video counts."""
    result = {"predefined": {}, "playlists": [], "error": None}

    if not main.has_auth_cookies():
        result["error"] = "未配置 Cookie。请在 .env 中配置 YTDLP_COOKIES_FILE 或 YTDLP_COOKIES_FROM_BROWSER。"
        return result

    opts = main.ydl_opts(extract_flat="in_playlist")

    for source_key, label in PREDEFINED_SOURCES.items():
        yt_url = main.SPECIAL_INPUT_SOURCES.get(source_key, source_key)
        try:
            with YoutubeDL(opts) as ydl:
                info = ydl.extract_info(yt_url, download=False)
            entries = info.get("entries", []) if isinstance(info, dict) else []
            count = len([e for e in entries if e]) if entries else 0
            result["predefined"][source_key] = {"label": label, "count": count}
            queue_log(f"获取来源 {label}：{count} 个视频")
        except Exception as exc:
            result["predefined"][source_key] = {"label": label, "count": 0, "error": str(exc)}

    try:
        playlists_url = "https://www.youtube.com/feed/playlists"
        with YoutubeDL(opts) as ydl:
            info = ydl.extract_info(playlists_url, download=False)
        entries = info.get("entries", []) if isinstance(info, dict) else []
        for entry in entries:
            if not entry:
                continue
            title = entry.get("title", "Unknown")
            url = entry.get("webpage_url") or entry.get("url") or ""
            playlist_id = entry.get("id", "")
            if playlist_id and not url:
                url = f"https://www.youtube.com/playlist?list={playlist_id}"
            result["playlists"].append({"title": title, "url": url, "id": playlist_id})
        queue_log(f"获取播放列表：{len(result['playlists'])} 个")
    except Exception as exc:
        queue_log(f"获取播放列表失败：{exc}")

    return result


def build_sources_markdown(info: dict) -> str:
    """Build markdown summary of fetched sources."""
    if info.get("error"):
        return f"**{info['error']}**"

    lines = []
    for key, data in info.get("predefined", {}).items():
        count = data.get("count", 0)
        label = data.get("label", key)
        error = data.get("error")
        if error:
            lines.append(f"{label} — 获取失败")
        else:
            lines.append(f"{label}（{count}）")

    playlists = info.get("playlists", [])
    if playlists:
        lines.append("")
        for pl in playlists:
            lines.append(f"· {pl['title']}")

    return "\n\n".join(lines) if lines else ""


def get_source_checkboxes(info: dict) -> dict:
    """Return checkbox values for predefined sources (all checked by default)."""
    return {key: True for key in info.get("predefined", {})}


def get_playlist_checkboxes(info: dict) -> dict:
    """Return checkbox values for playlists (all unchecked by default)."""
    return {pl["id"]: False for pl in info.get("playlists", [])}


def load_completed_notes() -> list[dict]:
    """Scan output/videos/ for completed markdown files."""
    notes = []
    videos_dir = main.VIDEOS_DIR
    if not videos_dir.exists():
        return notes

    for channel_dir in sorted(videos_dir.iterdir()):
        if not channel_dir.is_dir():
            continue
        channel = channel_dir.name
        for md_file in sorted(channel_dir.glob("*.md"), key=lambda f: f.stat().st_mtime, reverse=True):
            title = md_file.stem
            video_id = ""
            parts = title.rsplit("-", 1)
            if len(parts) == 2 and len(parts[1]) == 11:
                title = parts[0]
                video_id = parts[1]
            notes.append({
                "title": title,
                "channel": channel,
                "video_id": video_id,
                "path": str(md_file),
                "mtime": datetime.fromtimestamp(md_file.stat().st_mtime).strftime("%Y-%m-%d %H:%M"),
            })

    notes.sort(key=lambda n: n["mtime"], reverse=True)
    return notes


def notes_to_markdown(notes: list[dict]) -> str:
    """Render notes list as markdown."""
    if not notes:
        return ""

    lines = [f"**已完成（{len(notes)}）**", ""]
    for note in notes[:50]:
        lines.append(f"**{note['title']}** — {note['channel']} — {note['mtime']}")
    if len(notes) > 50:
        lines.append(f"…共 {len(notes)} 条")
    return "\n\n".join(lines)


def view_note(path: str) -> tuple[str, str]:
    """Read a markdown file and return (content, filepath_for_download)."""
    p = Path(path)
    if not p.exists():
        return "文件不存在。", ""
    content = p.read_text(encoding="utf-8")
    return content, path


def start_processing(
    predefined_checks: dict,
    playlist_checks: dict,
    sources_info: dict,
    no_ai: bool,
):
    """Start processing selected sources in background thread."""
    global processing_thread

    if processing_thread and processing_thread.is_alive():
        yield "任务运行中", notes_to_markdown(load_completed_notes()), ""
        return

    selected = []
    for key, checked in predefined_checks.items():
        if checked:
            selected.append(key)

    playlists = sources_info.get("playlists", [])
    for pl in playlists:
        pl_id = pl["id"]
        if playlist_checks.get(pl_id, False):
            selected.append(pl["url"])

    if not selected:
        yield "未选择来源", notes_to_markdown(load_completed_notes()), ""
        return

    stop_event.clear()
    drain_log_queue()
    processing_thread = threading.Thread(
        target=_process_worker,
        args=(selected, no_ai),
        daemon=True,
    )
    processing_thread.start()

    yield from stream_progress()


def _process_worker(sources: list[str], no_ai: bool):
    """Worker thread that processes videos."""
    monkey_patch_log()
    main.ensure_directories()
    conn = main.connect_db()

    try:
        queue_log(f"开始解析来源：{len(sources)} 个")
        normalized = [main.normalize_input_source(s) for s in sources]
        targets = main.extract_video_targets(normalized)

        if not targets:
            queue_log("没有解析到可处理的视频。")
            return

        if stop_event.is_set():
            queue_log("用户取消处理。")
            return

        queue_log(f"共解析到 {len(targets)} 个视频，开始处理。")
        model = os.getenv("OPENAI_MODEL", main.DEFAULT_MODEL)
        processed = 0
        total = len(targets)

        for i, target in enumerate(targets):
            if stop_event.is_set():
                queue_log(f"用户取消处理（已完成 {processed}/{total}）。")
                break

            queue_log(f"进度：{i + 1}/{total}")
            try:
                ok = main.process_target(
                    conn, target, no_ai=no_ai, model=model,
                    retry_failed=False, force=False,
                )
                processed += int(bool(ok))
            except Exception as exc:
                queue_log(f"处理异常：{target.get('video_id', '?')} - {exc}")

        queue_log(f"处理完成：共处理 {processed} 个视频。")

        if not stop_event.is_set() and main.parse_bool_env("ENABLE_GIT_PUSH", False):
            main.git_backup(True)

    except Exception as exc:
        queue_log(f"处理线程异常：{exc}")
    finally:
        conn.close()
        queue_log("PROCESSING_DONE")


def drain_log_queue():
    """Clear all pending logs from the queue."""
    while True:
        try:
            log_queue.get_nowait()
        except queue.Empty:
            break


def stream_progress():
    """Generator that yields (log_text, notes_markdown, status) for Gradio."""
    logs = []
    done = False

    while not done:
        batch = []
        try:
            while len(batch) < 50:
                msg = log_queue.get(timeout=0.5)
                batch.append(msg)
                if msg == "PROCESSING_DONE":
                    done = True
                    break
        except queue.Empty:
            if not (processing_thread and processing_thread.is_alive()):
                done = True

        logs.extend(batch)
        log_text = "\n".join(logs[-500:])
        notes_md = notes_to_markdown(load_completed_notes())
        status = "处理中" if not done else "完成"
        yield status, log_text, notes_md

        if done:
            break
        time.sleep(0.1)


def stop_processing():
    """Signal the processing thread to stop."""
    stop_event.set()
    queue_log("正在停止处理...")
    return "已发送停止信号"


def refresh_ui():
    """Refresh sources and completed notes."""
    info = fetch_sources_info()
    sources_md = build_sources_markdown(info)
    notes_md = notes_to_markdown(load_completed_notes())
    return info, sources_md, notes_md


def create_app():
    import gradio as gr

    with gr.Blocks(
        title="YouTube Knowledge",
        theme=gr.themes.Default(
            primary_hue="slate",
            neutral_hue="slate",
            font=[gr.themes.GoogleFont("Inter"), "system-ui", "sans-serif"],
        ),
        css="""
        .gradio-container { max-width: 1200px !important; }
        footer { display: none !important; }
        .contain { background: transparent; }
        """,
    ) as app:
        gr.Markdown("## YouTube Knowledge")

        sources_info_state = gr.State({})

        with gr.Row():
            with gr.Column(scale=1):
                sources_md = gr.Markdown("")

                predefined_checks = gr.CheckboxGroup(
                    label="来源",
                    choices=list(PREDEFINED_SOURCES.keys()),
                    value=[],
                )
                playlist_checks = gr.CheckboxGroup(
                    label="播放列表",
                    choices=[],
                    value=[],
                )

                no_ai_check = gr.Checkbox(label="跳过 AI", value=False)

                with gr.Row():
                    refresh_btn = gr.Button("刷新", variant="secondary", size="sm")
                    start_btn = gr.Button("处理", variant="primary", size="sm")
                    stop_btn = gr.Button("停止", variant="stop", size="sm")

            with gr.Column(scale=1):
                status_text = gr.Textbox(label="状态", interactive=False, lines=1, max_lines=1)
                log_output = gr.Textbox(
                    label="日志",
                    lines=15,
                    max_lines=30,
                    interactive=False,
                    autoscroll=True,
                )

        notes_md = gr.Markdown("")

        with gr.Row():
            with gr.Column(scale=3):
                note_selector = gr.Dropdown(label="笔记", choices=[], interactive=True)
            with gr.Column(scale=1):
                download_btn = gr.Button("下载 .md", size="sm")

        note_viewer = gr.Markdown("")

        def on_refresh():
            info, sources_markdown, notes_markdown = refresh_ui()
            predefined_choices = list(info.get("predefined", {}).keys())
            predefined_values = list(info.get("predefined", {}).keys())
            playlist_choices = [(pl["title"], pl["id"]) for pl in info.get("playlists", [])]
            return (
                info,
                sources_markdown,
                notes_markdown,
                gr.CheckboxGroup(choices=predefined_choices, value=predefined_values),
                gr.CheckboxGroup(choices=playlist_choices, value=[]),
                gr.Dropdown(choices=[n["path"] for n in load_completed_notes()], value=None),
            )

        def on_start(predefined_vals, playlist_vals, info, no_ai):
            predefined_dict = {k: True for k in predefined_vals}
            all_predefined = list(PREDEFINED_SOURCES.keys())
            for k in all_predefined:
                if k not in predefined_dict:
                    predefined_dict[k] = False

            playlist_dict = {}
            for pl in info.get("playlists", []):
                playlist_dict[pl["id"]] = pl["id"] in playlist_vals

            yield from start_processing(predefined_dict, playlist_dict, info, no_ai)

        def on_stop():
            return stop_processing()

        def on_note_select(path):
            if not path:
                return ""
            content, _ = view_note(path)
            return content

        def on_download(path):
            if not path:
                return None
            return path

        refresh_btn.click(
            on_refresh,
            outputs=[sources_info_state, sources_md, notes_md, predefined_checks, playlist_checks, note_selector],
        )

        start_btn.click(
            on_start,
            inputs=[predefined_checks, playlist_checks, sources_info_state, no_ai_check],
            outputs=[status_text, log_output, notes_md],
        )

        stop_btn.click(on_stop, outputs=[status_text])

        note_selector.change(on_note_select, inputs=[note_selector], outputs=[note_viewer])
        download_btn.click(on_download, inputs=[note_selector], outputs=[gr.File(label="下载")])

    return app


if __name__ == "__main__":
    app = create_app()
    app.launch(server_name="0.0.0.0", server_port=4010)
