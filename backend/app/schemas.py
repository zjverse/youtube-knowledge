from pydantic import BaseModel
from typing import Optional


class VideoTask(BaseModel):
    id: int
    video_id: str
    url: Optional[str] = None
    title: Optional[str] = None
    channel: Optional[str] = None
    upload_date: Optional[str] = None
    description: Optional[str] = None
    description_links: Optional[str] = None
    transcript_path: Optional[str] = None
    transcript_text: Optional[str] = None
    markdown_path: Optional[str] = None
    markdown_content: Optional[str] = None
    status: str
    progress: int = 0
    progress_stage: Optional[str] = ""
    estimated_remaining_seconds: int = 0
    elapsed_seconds: int = 0
    error_message: Optional[str] = None
    input_source: Optional[str] = None
    created_at: str
    updated_at: str
    started_at: Optional[str] = None
    completed_at: Optional[str] = None

    class Config:
        from_attributes = True


class SubmitRequest(BaseModel):
    urls: list[str]
    no_ai: bool = False
    force: bool = False
    auth_sources: list[str] = []


class ContentUpdate(BaseModel):
    markdown_content: Optional[str] = None


class SettingsConfig(BaseModel):
    OPENAI_API_KEY: str = ""
    OPENAI_BASE_URL: str = ""
    OPENAI_MODEL: str = "gpt-4o-mini"
    YTDLP_COOKIES_FILE: str = ""
    YTDLP_COOKIES_FROM_BROWSER: str = ""
    ENABLE_AUDIO_TRANSCRIPTION: str = "true"
    TRANSCRIPTION_PROVIDER: str = "siliconflow"
    SILICONFLOW_API_KEY: str = ""
    DASHSCOPE_API_KEY: str = ""
    ENABLE_GIT_PUSH: str = "false"
    GIT_COMMIT_MESSAGE: str = "add youtube notes"


class SystemStatus(BaseModel):
    status: str
    database: str
    total_tasks: int
    processing_tasks: int
