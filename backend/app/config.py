"""App settings, read from environment variables or backend/.env."""

from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_FOLDER = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BACKEND_FOLDER / ".env", extra="ignore")

    allowed_origins: list[str] = ["http://localhost:5173"]

    # SecretStr prints as "**********", so keys can't leak into logs.
    gemini_api_key: SecretStr = SecretStr("")
    # Tried in this order. Every model has its own free quota, and free models are
    # often busy for a moment.
    gemini_chat_models: list[str] = [
        "gemini-3.5-flash-lite",
        "gemini-3.1-flash-lite",
        "gemini-helium",
    ]

    # Where indexed repos are saved: Turso if set, otherwise a local file.
    turso_database_url: str = ""
    turso_auth_token: SecretStr = SecretStr("")
    local_database: Path = BACKEND_FOLDER / "local.db"


settings = Settings()
