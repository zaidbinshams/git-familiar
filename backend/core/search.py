"""Finds the chunks of a repo that are closest in meaning to a question."""

from dataclasses import dataclass

import faiss
import numpy as np

from core.storage import StoredChunk


@dataclass(frozen=True)
class SearchResult:
    stored: StoredChunk
    score: float  # At most 1. Higher means closer in meaning.


class ChunkIndex:
    """The chunks of one repo, kept in memory. 1,000 chunks need about 5 MB."""

    def __init__(self, rows: list[tuple[StoredChunk, bytes]]):
        """Takes the result of Storage.load_vectors, which must not be empty."""
        self._chunks = [stored for stored, _ in rows]
        vectors = np.frombuffer(b"".join(vector for _, vector in rows), dtype="float32")
        vectors = vectors.reshape(len(rows), -1).copy()

        # After normalizing, every vector has length 1. The inner product ("IP") of two
        # vectors is then their cosine similarity. "Flat" compares with every chunk,
        # which is exact, and fast enough for one repo.
        faiss.normalize_L2(vectors)
        self._index = faiss.IndexFlatIP(vectors.shape[1])
        self._index.add(vectors)

    @property
    def paths(self) -> list[str]:
        """Every file of the repo, once."""
        return list(dict.fromkeys(stored.chunk.path for stored in self._chunks))

    def search(self, question_vector: np.ndarray, count: int) -> list[SearchResult]:
        """Return the closest chunks, best first."""
        question_vector = question_vector.copy()
        faiss.normalize_L2(question_vector)
        count = min(count, len(self._chunks))
        scores, positions = self._index.search(question_vector, count)
        return [
            SearchResult(self._chunks[position], float(score))
            for position, score in zip(positions[0], scores[0], strict=True)
        ]
