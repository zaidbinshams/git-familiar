import asyncio
import json

import numpy as np
import pytest

from core.answers import loop
from core.answers.loop import Answerer
from core.answers.models import DraftAnswer, NewSearch
from core.chunking import Chunk
from core.providers.base import ProviderBusy
from core.search import ChunkIndex
from core.storage import StoredChunk
from tests.fakes import FakeChat, FakeEmbedder

NOT_FOUND = DraftAnswer(found=False, claims=[])


def draft(passage: int, line: int, text: str = "It is here.") -> DraftAnswer:
    citation = {"passage": passage, "start_line": line, "end_line": line}
    return DraftAnswer(found=True, claims=[{"text": text, "citations": [citation]}])


def make_index(count: int = 30) -> ChunkIndex:
    """The fake embedder finds file 0 first, then 1, and so on. See `FakeEmbedder`."""
    return ChunkIndex(
        [
            (
                StoredChunk(n, Chunk(f"{n}.py", "Python", 5, 6, f"a = {n}\nb = {n}")),
                np.array([1, n / 10], dtype="float32").tobytes(),
            )
            for n in range(count)
        ]
    )


def ask(chat: FakeChat, embedder: FakeEmbedder | None = None, question: str = "where?"):
    answerer = Answerer(embedder or FakeEmbedder(), chat)
    return asyncio.run(answerer.answer(question, make_index()))


def test_a_good_answer_needs_one_request():
    chat = FakeChat(draft(2, 5))

    answer = ask(chat)

    assert answer.status == "answered"
    [claim] = answer.claims
    [citation] = claim.citations
    assert (citation.path, citation.start_line) == ("1.py", 5)
    assert len(chat.requests) == 1


def test_gemini_sees_the_code_with_its_line_numbers():
    chat = FakeChat(draft(1, 5))

    ask(chat, question="what is a?")

    request = json.loads(chat.requests[0])
    assert request["question"] == "what is a?"
    assert len(request["passages"]) == loop.PASSAGES_PER_SEARCH
    assert request["passages"][0] == {"id": 1, "path": "0.py", "code": "5| a = 0\n6| b = 0"}


def test_searches_again_with_other_words_when_nothing_is_found():
    chat = FakeChat(NOT_FOUND, NewSearch(search_text="login code"), draft(1, 5))
    embedder = FakeEmbedder()

    answer = ask(chat, embedder, "where?")

    assert answer.status == "answered"
    assert embedder.questions == ["where?", "login code"]
    search_request = json.loads(chat.requests[1])
    assert search_request["question"] == "where?"
    assert "0.py" in search_request["files"]
    assert json.loads(chat.requests[2])["question"] == "where?"  # Not the new words


def test_says_so_when_the_answer_is_not_there():
    chat = FakeChat(NOT_FOUND, NewSearch(search_text="x"), NOT_FOUND)

    answer = ask(chat)

    assert (answer.status, answer.claims) == ("not_found", [])
    assert answer.searched[0].path == "0.py"
    assert len(chat.requests) == 3  # Never more


def test_a_made_up_answer_is_never_shown():
    invented = draft(1, 999, "Login is handled by magic.")
    chat = FakeChat(invented, NewSearch(search_text="x"), invented)

    answer = ask(chat)

    assert (answer.status, answer.claims) == ("not_verified", [])
    assert "magic" not in answer.model_dump_json()


def test_claims_that_come_with_not_found_are_ignored():
    unsure = draft(1, 5).model_copy(update={"found": False})
    chat = FakeChat(unsure, NewSearch(search_text="x"), unsure)

    assert ask(chat).status == "not_found"


def test_an_empty_new_search_uses_the_question_again():
    embedder = FakeEmbedder()

    ask(FakeChat(NOT_FOUND, NewSearch(search_text=" "), NOT_FOUND), embedder, "where?")

    assert embedder.questions == ["where?", "where?"]


def test_the_second_search_adds_to_the_first(monkeypatch):
    monkeypatch.setattr(loop, "PASSAGES_PER_SEARCH", 2)
    embedder = FakeEmbedder()
    embedder.question_vectors = [[1, 0], [0, 1]]  # Close to the first and last files
    chat = FakeChat(NOT_FOUND, NewSearch(search_text="x"), draft(3, 5))

    answer = ask(chat, embedder)

    assert [source.path for source in answer.searched] == ["0.py", "1.py", "29.py", "28.py"]
    assert answer.claims[0].citations[0].path == "29.py"


def test_gives_up_after_a_while(monkeypatch):
    class SlowChat:
        async def generate(self, *_):
            await asyncio.sleep(10)

    monkeypatch.setattr(loop, "TIMEOUT_SECONDS", 0.05)

    with pytest.raises(ProviderBusy):
        ask(SlowChat())
