from sqlalchemy import Column, Integer, String, Text
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass


class Video(Base):
    __tablename__ = "videos"

    id = Column(Integer, primary_key=True, autoincrement=True)
    video_id = Column(String, nullable=False, unique=True)
    url = Column(String)
    title = Column(String)
    channel = Column(String)
    upload_date = Column(String)
    description = Column(Text)
    description_links = Column(Text)  # JSON string
    transcript_path = Column(String)
    transcript_text = Column(Text)
    markdown_path = Column(String)
    markdown_content = Column(Text)
    status = Column(String, nullable=False, default="pending")
    progress = Column(Integer, default=0)
    progress_stage = Column(String, default="")
    estimated_remaining_seconds = Column(Integer, default=0)
    elapsed_seconds = Column(Integer, default=0)
    error_message = Column(Text)
    input_source = Column(String)
    created_at = Column(String, nullable=False)
    updated_at = Column(String, nullable=False)
    started_at = Column(String)
    completed_at = Column(String)
