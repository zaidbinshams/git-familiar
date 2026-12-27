"""App settings, read from environment variables or backend/.env."""

from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_FOLDER = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BACKEND_FOLDER / ".env", extra="ignore")

    allowed_origins: list[str] = ["http://localhost:5173"]

    # When set, the API only answers requests that carry this secret, so nobody can go
    # around the region check in frontend/functions. Leave it empty while developing.
    # SecretStr prints as "**********", so secrets can't leak into logs.
    proxy_secret: SecretStr = SecretStr("")

    gemini_api_key: SecretStr = SecretStr("")
    # Tried in this order. Every model has its own free quota, and free models are
    # often busy for a moment.
    gemini_chat_models: list[str] = [
        "gemini-3.5-flash-lite",
        "gemini-3.1-flash-lite",
        "gemini-helium",
    ]

    # Optional. Raises GitHub's limit for finding issues from 10 to 30 searches a minute.
    github_token: SecretStr = SecretStr("")

    # Where indexed repos are saved: Turso if set, otherwise a local file.
    turso_database_url: str = ""
    turso_auth_token: SecretStr = SecretStr("")
    local_database: Path = BACKEND_FOLDER / "local.db"

    # Per visitor. Opening a repo or a guide that is ready doesn't count.
    new_repos_per_hour: int = 5
    guides_per_hour: int = 5
    diagrams_per_hour: int = 5
    questions_per_hour: int = 30

    # For all visitors together. Gemini's free tier allows 1,000 texts a day, and every
    # question needs one or two of them.
    max_chunks_per_day: int = 800

    # A saved repo is reused at least this long before someone can look for new code.
    update_after_hours: float = 24


settings = Settings()
