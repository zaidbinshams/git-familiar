"""What the core needs from an AI provider.

Gemini is the only one for now. A local model could be added by writing another class
with the same methods; nothing else would have to change.
"""

from typing import Protocol

import numpy as np
from pydantic import BaseModel

from core.chunking import Chunk


class ProviderError(Exception):
    """The AI service could not do its work. The message is shown to the visitor."""


class ProviderBusy(ProviderError):
    """A limit was reached that clears within minutes, or the service has problems."""


class DailyQuotaReached(ProviderError):
    """Nothing more is possible today."""


class Embedder(Protocol):
    """Turns text into vectors: lists of numbers that are close for similar meanings."""

    # Saved with every index, because vectors of different models can't be compared.
    model: str

    # The most chunks to pass to embed_chunks at once.
    batch_size: int

    async def embed_chunks(self, chunks: list[Chunk]) -> np.ndarray:
        """Return one row per chunk, as float32. May wait to stay within limits."""
        ...

    async def embed_question(self, question: str) -> np.ndarray:
        """Return a single row, as float32. Doesn't wait long: someone is watching."""
        ...


class ChatModel(Protocol):
    """Writes text in a fixed structure."""

    async def generate[T: BaseModel](
        self, instructions: str, content: str, schema: type[T]
    ) -> T:
        """Follow the instructions for the content. The answer has the given structure,
        but what it says is not checked."""
        ...
