"""Creates the AI providers from the settings."""

from app.config import Settings
from core.providers.base import ChatModel, Embedder
from core.providers.gemini import GeminiEmbedder
from core.providers.gemini_chat import GeminiChat


def create_embedder(settings: Settings) -> Embedder:
    return GeminiEmbedder(settings.gemini_api_key.get_secret_value())


def create_chat(settings: Settings) -> ChatModel:
    return GeminiChat(
        settings.gemini_api_key.get_secret_value(), settings.gemini_chat_models
    )
