import asyncio
from fastapi import APIRouter, HTTPException
from pathlib import Path
from sqlalchemy import select

from app.database import async_session
from app.models import Video
from app.schemas import VideoTask, SubmitRequest, ContentUpdate
from app.services.task_manager import task_manager
from app.services.pipeline import process_video_task
from app.config import get_env

router = APIRouter()


@router.post("/submit")
async def submit_tasks(req: SubmitRequest):
    """Submit URLs for processing. Creates task records and starts background processing."""
    if not req.urls:
        raise HTTPException(status_code=400, detail="请至少提供一个 URL")

    model = get_env("OPENAI_MODEL", "gpt-4o-mini")
    created_ids = []

    for url in req.urls:
        url = url.strip()
        if not url:
            continue

        # Create a pending task record
        from datetime import datetime
        now = datetime.now().replace(microsecond=0).isoformat()

        async with async_session() as db:
            # Extract video_id hint from URL
            import re
            from urllib.parse import urlparse
            video_id = None
            parsed = urlparse(url)
            if parsed.netloc.endswith("youtu.be"):
                video_id = parsed.path.strip("/")
            else:
                match = re.search(r"(?:v=|/shorts/|/embed/)([A-Za-z0-9_-]{6,})", url)
                if match:
                    video_id = match.group(1)

            if not video_id:
                import time
                video_id = f"pending_{int(time.time())}"

            # Check if already exists
            existing = await db.execute(select(Video).where(Video.video_id == video_id))
            existing_video = existing.scalar_one_or_none()

            if existing_video:
                if not req.force and existing_video.status == "done":
                    created_ids.append(existing_video.id)
                    continue
                # Update existing record
                existing_video.url = url
                existing_video.status = "pending"
                existing_video.progress = 0
                existing_video.progress_stage = "等待处理"
                existing_video.error_message = None
                existing_video.updated_at = now
                await db.commit()
                task_id = existing_video.id
            else:
                video = Video(
                    video_id=video_id,
                    url=url,
                    status="pending",
                    progress=0,
                    progress_stage="等待处理",
                    input_source="manual" if not req.auth_sources else ",".join(req.auth_sources),
                    created_at=now,
                    updated_at=now,
                )
                db.add(video)
                await db.commit()
                await db.refresh(video)
                task_id = video.id

            created_ids.append(task_id)

            # Start background processing
            asyncio_task = asyncio.create_task(
                process_video_task(task_id, url, req.no_ai, model, req.force)
            )
            task_manager.register(task_id, asyncio_task)

    return {"message": f"已提交 {len(created_ids)} 个任务", "task_ids": created_ids}


@router.get("/list")
async def list_tasks():
    """Get all tasks, newest first."""
    async with async_session() as db:
        result = await db.execute(select(Video).order_by(Video.created_at.desc()))
        tasks = result.scalars().all()
    return [VideoTask.model_validate(t) for t in tasks]


@router.get("/{task_id}")
async def get_task(task_id: int):
    """Get single task detail."""
    async with async_session() as db:
        result = await db.execute(select(Video).where(Video.id == task_id))
        task = result.scalar_one_or_none()
    if not task:
        raise HTTPException(status_code=404, detail="任务不存在")
    return VideoTask.model_validate(task)


@router.post("/{task_id}/stop")
async def stop_task(task_id: int):
    """Stop a running task."""
    if not task_manager.is_running(task_id):
        raise HTTPException(status_code=400, detail="任务未在运行")
    await task_manager.cancel(task_id)
    return {"message": "任务已停止"}


@router.post("/{task_id}/regenerate")
async def regenerate_task(task_id: int):
    """Regenerate AI analysis for a completed task."""
    async with async_session() as db:
        result = await db.execute(select(Video).where(Video.id == task_id))
        task = result.scalar_one_or_none()
    if not task:
        raise HTTPException(status_code=404, detail="任务不存在")

    if task_manager.is_running(task_id):
        raise HTTPException(status_code=400, detail="任务正在运行中")

    model = get_env("OPENAI_MODEL", "gpt-4o-mini")

    # Reset status and start processing
    async with async_session() as db:
        result = await db.execute(select(Video).where(Video.id == task_id))
        task = result.scalar_one_or_none()
        if task:
            task.status = "pending"
            task.progress = 0
            task.progress_stage = "等待重新处理"
            task.error_message = None
            await db.commit()

    asyncio_task = asyncio.create_task(
        process_video_task(task_id, task.url, False, model, True)
    )
    task_manager.register(task_id, asyncio_task)
    return {"message": "已启动重新生成"}


@router.patch("/{task_id}/content")
async def update_content(task_id: int, body: ContentUpdate):
    """Update markdown content (online editing)."""
    async with async_session() as db:
        result = await db.execute(select(Video).where(Video.id == task_id))
        task = result.scalar_one_or_none()
    if not task:
        raise HTTPException(status_code=404, detail="任务不存在")

    if body.markdown_content is not None:
        async with async_session() as db:
            result = await db.execute(select(Video).where(Video.id == task_id))
            task = result.scalar_one_or_none()
            if task:
                task.markdown_content = body.markdown_content
                from datetime import datetime
                task.updated_at = datetime.now().replace(microsecond=0).isoformat()

                # Also write to disk if markdown_path exists
                if task.markdown_path:
                    from app.config import BASE_DIR
                    file_path = BASE_DIR / task.markdown_path
                    file_path.parent.mkdir(parents=True, exist_ok=True)
                    file_path.write_text(body.markdown_content, encoding="utf-8")

                await db.commit()

    return {"message": "内容已更新"}


@router.delete("/{task_id}")
async def delete_task(task_id: int):
    """Delete a task."""
    if task_manager.is_running(task_id):
        raise HTTPException(status_code=400, detail="任务正在运行中，请先停止任务")

    async with async_session() as db:
        result = await db.execute(select(Video).where(Video.id == task_id))
        task = result.scalar_one_or_none()
        if not task:
            raise HTTPException(status_code=404, detail="任务不存在")
        await db.delete(task)
        await db.commit()

    return {"message": "任务已删除"}


@router.get("/{task_id}/markdown")
async def get_markdown(task_id: int):
    """Get markdown content."""
    async with async_session() as db:
        result = await db.execute(select(Video).where(Video.id == task_id))
        task = result.scalar_one_or_none()
    if not task:
        raise HTTPException(status_code=404, detail="任务不存在")

    # Try DB cache first
    if task.markdown_content:
        return {"content": task.markdown_content}

    # Fallback to file
    if task.markdown_path:
        from app.config import BASE_DIR
        file_path = BASE_DIR / task.markdown_path
        if file_path.exists():
            content = file_path.read_text(encoding="utf-8")
            return {"content": content}

    return {"content": ""}


@router.get("/{task_id}/transcript")
async def get_transcript(task_id: int):
    """Get transcript text."""
    async with async_session() as db:
        result = await db.execute(select(Video).where(Video.id == task_id))
        task = result.scalar_one_or_none()
    if not task:
        raise HTTPException(status_code=404, detail="任务不存在")

    # Try DB cache first
    if task.transcript_text:
        return {"content": task.transcript_text}

    # Fallback to file
    if task.transcript_path:
        from app.config import BASE_DIR
        file_path = BASE_DIR / task.transcript_path
        if file_path.exists():
            content = file_path.read_text(encoding="utf-8")
            return {"content": content}

    return {"content": ""}
