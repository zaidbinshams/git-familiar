"""App settings, read from environment variables or backend/.env."""

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_FOLDER = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BACKEND_FOLDER / ".env", extra="ignore")

    allowed_origins: list[str] = ["http://localhost:5173"]


settings = Settings()
