import numpy as np
import pytest

from core.chunking import Chunk
from core.search import ChunkIndex
from core.storage import StoredChunk


def make_index(*vectors: list[float]) -> ChunkIndex:
    return ChunkIndex(
        [
            (
                StoredChunk(number, Chunk("a.py", "Python", number, number, "")),
                np.array(vector, dtype="float32").tobytes(),
            )
            for number, vector in enumerate(vectors)
        ]
    )


def test_returns_the_closest_chunks_first():
    index = make_index([0, 1], [1, 0], [1, 1])

    results = index.search(np.array([[1, 0.1]], dtype="float32"), count=2)

    assert [result.stored.id for result in results] == [1, 2]
    assert results[0].score > results[1].score


def test_only_the_direction_of_a_vector_counts():
    question = np.array([[5, 0]], dtype="float32")

    [result] = make_index([100, 0]).search(question, count=1)

    assert result.score == pytest.approx(1)
    assert question.tolist() == [[5, 0]]  # The caller's data is left alone


def test_a_small_repo_returns_fewer_results():
    index = make_index([1, 0], [0, 1])

    assert len(index.search(np.array([[1, 0]], dtype="float32"), count=10)) == 2
