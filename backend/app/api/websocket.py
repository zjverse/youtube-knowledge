import asyncio
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from sqlalchemy import select

from app.database import async_session
from app.models import Video

router = APIRouter()

active_connections: list[WebSocket] = []


async def broadcast_progress():
    """Background task that periodically broadcasts task progress via WebSocket."""
    while True:
        await asyncio.sleep(1)
        if not active_connections:
            continue
        try:
            async with async_session() as db:
                result = await db.execute(
                    select(Video).where(Video.status.in_(["processing", "pending"]))
                )
                tasks = result.scalars().all()
                for task in tasks:
                    data = {
                        "type": "task_update",
                        "task_id": task.id,
                        "status": task.status,
                        "progress": task.progress,
                        "progress_stage": task.progress_stage,
                        "estimated_remaining_seconds": task.estimated_remaining_seconds,
                        "elapsed_seconds": task.elapsed_seconds,
                    }
                    for ws in list(active_connections):
                        try:
                            await ws.send_json(data)
                        except Exception:
                            if ws in active_connections:
                                active_connections.remove(ws)
        except Exception:
            pass


@router.websocket("/ws/tasks")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    active_connections.append(websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        if websocket in active_connections:
            active_connections.remove(websocket)
