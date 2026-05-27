"""Pipeline service: wraps main.py sync functions as async background tasks."""
import asyncio
import sqlite3
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

from sqlalchemy import select
from app.database import async_session
from app.models import Video
from app.config import BASE_DIR

# Import main.py functions
import main as yt

executor = ThreadPoolExecutor(max_workers=2)


def now_iso() -> str:
    return datetime.now().replace(microsecond=0).isoformat()


async def mark_interrupted_tasks():
    """Mark processing tasks as failed after service restart."""
    async with async_session() as db:
        result = await db.execute(select(Video).where(Video.status.in_(["processing", "pending"])))
        tasks = result.scalars().all()
        for task in tasks:
            task.status = "failed"
            task.progress_stage = "服务重启，任务已中断，请重新处理"
            task.estimated_remaining_seconds = 0
            if not task.error_message:
                task.error_message = "服务重启导致任务中断"
        if tasks:
            await db.commit()


def _update_progress(conn: sqlite3.Connection, video_id: str, progress: int, stage: str,
                     elapsed: int = 0, remaining: int = 0):
    """Sync helper to update progress in DB (used by pipeline thread)."""
    conn.execute(
        """UPDATE videos SET progress=?, progress_stage=?, elapsed_seconds=?,
           estimated_remaining_seconds=?, updated_at=?
           WHERE video_id=?""",
        (progress, stage, elapsed, remaining, now_iso(), video_id),
    )
    conn.commit()


def _update_done(conn: sqlite3.Connection, video_id: str, title: str, channel: str,
                 upload_date: str, description: str, description_links: str,
                 transcript_path: str, markdown_path: str, markdown_content: str,
                 transcript_text: str):
    """Sync helper to mark video as done with all metadata."""
    timestamp = now_iso()
    conn.execute(
        """UPDATE videos SET
           title=?, channel=?, upload_date=?, description=?, description_links=?,
           transcript_path=?, markdown_path=?, markdown_content=?, transcript_text=?,
           status='done', progress=100, progress_stage='处理完成',
           error_message=NULL, updated_at=?, completed_at=?
           WHERE video_id=?""",
        (title, channel, upload_date, description, description_links,
         transcript_path, markdown_path, markdown_content, transcript_text,
         timestamp, timestamp, video_id),
    )
    conn.commit()


def _update_failed(conn: sqlite3.Connection, video_id: str, error: str):
    """Sync helper to mark video as failed."""
    conn.execute(
        """UPDATE videos SET status='failed', progress_stage=?, error_message=?,
           progress=0, estimated_remaining_seconds=0, updated_at=?
           WHERE video_id=?""",
        (f"处理失败: {error}", error, now_iso(), video_id),
    )
    conn.commit()


def _process_single_video(url: str, no_ai: bool, model: str, force: bool, video_id_hint: str | None = None):
    """Process a single video synchronously (runs in executor). Returns (video_id, success, error)."""
    conn = yt.connect_db()
    try:
        # Determine video_id from URL
        from main import guess_video_id
        video_id = video_id_hint or guess_video_id(url)
        if not video_id:
            # Need to extract info first to get video_id
            video_id = f"pending_{int(time.time())}"

        # Check if should process
        if not force:
            row = conn.execute("SELECT status FROM videos WHERE video_id = ?", (video_id,)).fetchone()
            if row and row["status"] == "done":
                return video_id, True, "已完成，跳过"

        start_time = time.time()

        # Ensure directories exist
        yt.ensure_directories()

        # Step 1: Processing
        _update_progress(conn, video_id, 5, "准备中", elapsed=0, remaining=0)
        conn.execute(
            """INSERT INTO videos (video_id, url, status, created_at, updated_at)
               VALUES (?, ?, 'processing', ?, ?)
               ON CONFLICT(video_id) DO UPDATE SET
               url=excluded.url, status='processing', progress=5, progress_stage='准备中',
               error_message=NULL, updated_at=excluded.updated_at, started_at=?""",
            (video_id, url, now_iso(), now_iso(), now_iso()),
        )
        conn.commit()

        # Step 2: Fetch video info + transcript (5% → 40%)
        _update_progress(conn, video_id, 10, "获取视频信息...", elapsed=int(time.time() - start_time))
        record = yt.fetch_video_record(url)

        # Update with real video_id if we had a placeholder
        if video_id != record.video_id:
            conn.execute("UPDATE videos SET video_id=? WHERE video_id=?", (record.video_id, video_id))
            conn.commit()
            video_id = record.video_id

        elapsed = int(time.time() - start_time)
        _update_progress(conn, video_id, 40, f"获取完成：{record.title}", elapsed=elapsed)

        # Step 3: AI markdown generation (40% → 90%)
        _update_progress(conn, video_id, 45, "AI 分析中...", elapsed=elapsed)
        markdown = yt.generate_markdown(record, no_ai=no_ai, model=model)

        elapsed = int(time.time() - start_time)
        _update_progress(conn, video_id, 90, "AI 分析完成", elapsed=elapsed)

        # Step 4: Save files (90% → 95%)
        _update_progress(conn, video_id, 92, "保存文件...", elapsed=elapsed)
        yt.save_markdown(record, markdown)

        # Step 5: Done
        import json
        elapsed = int(time.time() - start_time)
        _update_done(
            conn, video_id,
            title=record.title,
            channel=record.channel,
            upload_date=record.upload_date,
            description=record.description,
            description_links=json.dumps(record.description_links, ensure_ascii=False),
            transcript_path=str(record.transcript_path.relative_to(yt.ROOT_DIR)),
            markdown_path=str(record.markdown_path.relative_to(yt.ROOT_DIR)),
            markdown_content=markdown,
            transcript_text=record.transcript,
        )
        return video_id, True, None

    except asyncio.CancelledError:
        _update_failed(conn, video_id, "任务已取消")
        return video_id, False, "cancelled"
    except Exception as e:
        error_msg = f"{type(e).__name__}: {e}"
        try:
            _update_failed(conn, video_id, error_msg)
        except Exception:
            pass
        return video_id, False, error_msg
    finally:
        conn.close()


async def process_video_task(task_id: int, url: str, no_ai: bool, model: str, force: bool):
    """Async wrapper: runs sync processing in executor."""
    loop = asyncio.get_event_loop()
    try:
        _vid, success, error = await loop.run_in_executor(
            executor, _process_single_video, url, no_ai, model, force, None
        )
        if not success and error != "cancelled":
            pass  # Error already written to DB by _process_single_video
    except asyncio.CancelledError:
        async with async_session() as db:
            result = await db.execute(select(Video).where(Video.id == task_id))
            task = result.scalar_one_or_none()
            if task:
                task.status = "cancelled"
                task.progress_stage = "任务已取消"
                await db.commit()
    except Exception as e:
        async with async_session() as db:
            result = await db.execute(select(Video).where(Video.id == task_id))
            task = result.scalar_one_or_none()
            if task:
                task.status = "failed"
                task.error_message = str(e)
                task.progress_stage = f"处理失败: {e}"
                await db.commit()
