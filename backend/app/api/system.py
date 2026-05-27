from fastapi import APIRouter
from sqlalchemy import select, func

from app.database import async_session
from app.models import Video
from app.schemas import SystemStatus

router = APIRouter()


@router.get("/", response_model=SystemStatus)
async def get_system_status():
    async with async_session() as db:
        total = (await db.execute(select(func.count(Video.id)))).scalar() or 0
        processing = (
            await db.execute(
                select(func.count(Video.id)).where(Video.status.in_(["processing", "pending"]))
            )
        ).scalar() or 0

    return SystemStatus(
        status="running",
        database="connected",
        total_tasks=total,
        processing_tasks=processing,
    )
