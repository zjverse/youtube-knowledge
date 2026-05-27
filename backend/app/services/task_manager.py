import asyncio
from app.database import async_session
from app.models import Video
from sqlalchemy import select


class TaskManager:
    _tasks: dict[int, asyncio.Task] = {}

    def register(self, task_id: int, asyncio_task: asyncio.Task):
        self._tasks[task_id] = asyncio_task

    async def cancel(self, task_id: int):
        running_task = self._tasks.get(task_id)
        if running_task and not running_task.done():
            running_task.cancel()
        async with async_session() as db:
            result = await db.execute(select(Video).where(Video.id == task_id))
            task = result.scalar_one_or_none()
            if task and task.status == "processing":
                task.status = "cancelled"
                task.progress = 0
                task.progress_stage = "任务已停止"
                task.estimated_remaining_seconds = 0
                await db.commit()
        if task_id in self._tasks:
            del self._tasks[task_id]

    def is_running(self, task_id: int) -> bool:
        return task_id in self._tasks and not self._tasks[task_id].done()


task_manager = TaskManager()
