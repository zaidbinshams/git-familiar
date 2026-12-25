"""Chooses the database from the settings."""

from app.config import Settings
from core.storage import Storage


def open_storage(settings: Settings) -> Storage:
    if settings.turso_database_url:
        token = settings.turso_auth_token.get_secret_value()
        return Storage.turso(settings.turso_database_url, token)
    return Storage.local(settings.local_database)
