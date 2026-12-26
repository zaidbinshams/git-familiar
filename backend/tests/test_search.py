import numpy as np
import pytest

from core.chunking import Chunk
from core.search import MAX_TEST_CHUNKS, ChunkIndex
from core.storage import StoredChunk


def make_index(*vectors: list[float], paths: list[str] | None = None) -> ChunkIndex:
    return ChunkIndex(
        [
            (
                StoredChunk(number, Chunk(path, "Python", number, number, "")),
                np.array(vector, dtype="float32").tobytes(),
            )
            for number, (vector, path) in enumerate(
                zip(vectors, paths or ["a.py"] * len(vectors), strict=True)
            )
        ]
    )


def test_returns_the_closest_chunks_first():
    index = make_index([0, 1], [1, 0], [1, 1])

    results = index.search("?", np.array([[1, 0.1]], dtype="float32"), count=2)

    assert [result.stored.id for result in results] == [1, 2]
    assert results[0].score > results[1].score


def test_only_the_direction_of_a_vector_counts():
    question = np.array([[5, 0]], dtype="float32")

    [result] = make_index([100, 0]).search("?", question, count=1)

    assert result.score == pytest.approx(1)
    assert question.tolist() == [[5, 0]]  # The caller's data is left alone


def test_a_small_repo_returns_fewer_results():
    index = make_index([1, 0], [0, 1])

    assert len(index.search("?", np.array([[1, 0]], dtype="float32"), count=10)) == 2


def test_tests_and_changelogs_leave_room_for_code():
    paths = ["tests/a.py", "CHANGES.md", "a_test.go", "tests/b.py", "a.go", "README.md"]
    vectors = [[1, number / 10] for number in range(len(paths))]  # Closest first
    index = make_index(*vectors, paths=paths)

    results = index.search("?", np.array([[1, 0]], dtype="float32"), count=5)

    found = [result.stored.chunk.path for result in results]
    assert found == [*paths[:MAX_TEST_CHUNKS], "a.go", "README.md"]


def test_some_places_go_to_chunks_with_the_same_words():
    paths = [f"{number}.py" for number in range(20)]
    paths[15] = "double_slash.py"  # Far away in meaning
    index = make_index(*[[1, number / 10] for number in range(20)], paths=paths)

    question = "What about a double slash?"
    results = index.search(question, np.array([[1, 0]], dtype="float32"), count=10)

    found = [result.stored.id for result in results]
    assert found == [0, 1, 2, 3, 4, 5, 6, 15, 7, 8]
