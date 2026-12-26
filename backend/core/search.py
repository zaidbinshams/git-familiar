"""Finds the chunks of a repo that fit a question, by meaning and by words."""

from dataclasses import dataclass

import faiss
import numpy as np

from core.ingest.selection import Kind, kind_of
from core.keywords import KeywordIndex
from core.storage import StoredChunk

# Tests repeat the words of a question more often than the code that they test. Without
# this limit they can fill nearly all places.
MAX_TEST_CHUNKS = 3

# How many of the chunks are chosen by their words. The others are chosen by meaning.
KEYWORD_SHARE = 0.3


@dataclass(frozen=True)
class SearchResult:
    stored: StoredChunk
    score: float  # At most 1. Higher means closer in meaning, also if found by words.


class ChunkIndex:
    """The chunks of one repo, kept in memory. 1,000 chunks need about 8 MB."""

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
        self._keywords = KeywordIndex([stored.chunk for stored in self._chunks])

    @property
    def paths(self) -> list[str]:
        """Every file of the repo, once."""
        return list(dict.fromkeys(stored.chunk.path for stored in self._chunks))

    def search(
        self, question: str, question_vector: np.ndarray, count: int
    ) -> list[SearchResult]:
        """Return the chunks closest in meaning, best first, then those that share the
        most words. Only a few come from tests or changelogs."""
        question_vector = question_vector.copy()
        faiss.normalize_L2(question_vector)
        scores, positions = self._index.search(question_vector, len(self._chunks))
        score_of = dict(zip(positions[0].tolist(), scores[0].tolist(), strict=True))
        by_meaning = list(score_of)  # Best first, like the positions

        chosen: list[int] = []
        self._choose(by_meaning, chosen, count - int(count * KEYWORD_SHARE))
        self._choose(self._keywords.search(question), chosen, count)
        self._choose(by_meaning, chosen, count)  # If too few chunks share a word
        return [SearchResult(self._chunks[p], score_of[p]) for p in chosen]

    def _choose(self, candidates: list[int], chosen: list[int], count: int) -> None:
        """Add candidates to `chosen`, in order, until it has `count`."""
        tests = sum(self._is_test(position) for position in chosen)
        for position in candidates:
            if len(chosen) == count:
                return
            if position in chosen:
                continue
            if self._is_test(position):
                if tests == MAX_TEST_CHUNKS:
                    continue
                tests += 1
            chosen.append(position)

    def _is_test(self, position: int) -> bool:
        path = self._chunks[position].chunk.path
        return kind_of(path) in (Kind.TEST, Kind.CHANGELOG)
