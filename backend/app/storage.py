"""Chooses the database from the settings."""

import socket

from app.config import Settings
from core.storage import Storage

TURSO_TIMEOUT_SECONDS = 30


def open_storage(settings: Settings) -> Storage:
    if settings.turso_database_url:
        # The Turso driver has no time limit of its own, so one lost answer could block
        # indexing forever. It uses Python's default for connections, which we set here.
        # Our other clients set their own limits.
        socket.setdefaulttimeout(TURSO_TIMEOUT_SECONDS)
        token = settings.turso_auth_token.get_secret_value()
        return Storage.turso(settings.turso_database_url, token)
    return Storage.local(settings.local_database)
