from pathlib import Path
from fastapi import APIRouter

from app.config import BASE_DIR, SECRET_KEYS
from app.schemas import SettingsConfig

ENV_PATH = BASE_DIR / ".env"

router = APIRouter()


# All configurable env vars
ALL_KEYS = [
    "OPENAI_API_KEY", "OPENAI_BASE_URL", "OPENAI_MODEL",
    "YTDLP_COOKIES_FILE", "YTDLP_COOKIES_FROM_BROWSER",
    "ENABLE_AUDIO_TRANSCRIPTION", "TRANSCRIPTION_PROVIDER",
    "SILICONFLOW_API_KEY", "DASHSCOPE_API_KEY",
    "ENABLE_GIT_PUSH", "GIT_COMMIT_MESSAGE",
]


def parse_env_file(path: Path) -> dict:
    result = {}
    if path.exists():
        for line in path.read_text().splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            if "=" in line:
                key, value = line.split("=", 1)
                result[key.strip()] = value.strip().strip("'\"")
    return result


def write_env_file(path: Path, data: dict):
    lines = []
    for key in ALL_KEYS:
        if key in data and data[key]:
            lines.append(f"{key}={data[key]}")
    # Preserve any extra keys not in ALL_KEYS
    for key, value in data.items():
        if key not in ALL_KEYS and value:
            lines.append(f"{key}={value}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n")


def mask_secret(value: str) -> str:
    if not value:
        return ""
    if len(value) <= 8:
        return "********"
    return f"{value[:4]}****{value[-4:]}"


def is_masked(value: str) -> bool:
    return "*" in value


@router.get("/")
def get_settings():
    data = parse_env_file(ENV_PATH)
    result = {}
    for key in ALL_KEYS:
        value = data.get(key, "")
        if key in SECRET_KEYS:
            result[key] = mask_secret(value)
        else:
            result[key] = value
    return result


@router.post("/")
def save_settings(body: SettingsConfig):
    data = parse_env_file(ENV_PATH) if ENV_PATH.exists() else {}
    body_dict = body.model_dump()
    for key, value in body_dict.items():
        if key in SECRET_KEYS and is_masked(value):
            continue  # Don't overwrite masked secrets
        data[key] = value
    write_env_file(ENV_PATH, data)
    return {"message": "配置已保存"}
