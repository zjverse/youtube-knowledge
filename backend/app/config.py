import os
import sys
from pathlib import Path
from dotenv import load_dotenv

# Project root: youtube-knowledge-mvp/ (2 levels up from backend/app/)
BASE_DIR = Path(__file__).resolve().parent.parent.parent

# Ensure main.py is importable
sys.path.insert(0, str(BASE_DIR))

load_dotenv(BASE_DIR / ".env")


def reload_config():
    """Reload .env file after runtime changes."""
    env_path = BASE_DIR / ".env"
    if env_path.exists():
        load_dotenv(env_path, override=True)


def get_env(key: str, default: str = "") -> str:
    reload_config()
    return os.getenv(key, default)


DATABASE_URL = f"sqlite+aiosqlite:///{BASE_DIR / 'data' / 'videos.db'}"

APP_HOST = "0.0.0.0"
APP_PORT = 4021
CORS_ORIGINS = ["http://localhost:5173", "http://localhost:4020", "http://localhost:3000"]

# Secret keys that should be masked in API responses
SECRET_KEYS = {"OPENAI_API_KEY", "SILICONFLOW_API_KEY", "DASHSCOPE_API_KEY"}
