from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker
from app.config import DATABASE_URL

engine = create_async_engine(DATABASE_URL, echo=False)
async_session = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


async def get_db():
    async with async_session() as session:
        yield session


async def init_db():
    """Initialize database and migrate existing table."""
    from app.models import Base
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    await migrate_videos_table()


async def migrate_videos_table():
    """Add new columns to existing videos table via ALTER TABLE."""
    import aiosqlite
    from app.config import BASE_DIR

    db_path = BASE_DIR / "data" / "videos.db"
    if not db_path.exists():
        return

    new_columns = [
        ("progress", "INTEGER DEFAULT 0"),
        ("progress_stage", "TEXT DEFAULT ''"),
        ("estimated_remaining_seconds", "INTEGER DEFAULT 0"),
        ("elapsed_seconds", "INTEGER DEFAULT 0"),
        ("started_at", "TEXT"),
        ("completed_at", "TEXT"),
        ("markdown_content", "TEXT"),
        ("transcript_text", "TEXT"),
        ("input_source", "TEXT"),
    ]

    async with aiosqlite.connect(str(db_path)) as db:
        # Enable WAL mode for concurrent read/write
        await db.execute("PRAGMA journal_mode=WAL")

        # Get existing columns
        cursor = await db.execute("PRAGMA table_info(videos)")
        existing = {row[1] for row in await cursor.fetchall()}

        for col_name, col_type in new_columns:
            if col_name not in existing:
                try:
                    await db.execute(f"ALTER TABLE videos ADD COLUMN {col_name} {col_type}")
                except Exception:
                    pass  # Column might already exist

        await db.commit()
