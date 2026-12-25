"""Creates the AI provider from the settings."""

from app.config import Settings
from core.providers.base import Embedder
from core.providers.gemini import GeminiEmbedder


def create_embedder(settings: Settings) -> Embedder:
    return GeminiEmbedder(settings.gemini_api_key.get_secret_value())
