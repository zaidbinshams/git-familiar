import asyncio

import pytest
from fastapi.testclient import TestClient

from app import main
from app.config import settings
from app.main import app
from core import indexing
from core.answers.models import DraftAnswer
from core.indexing import index_repo
from core.ingest.github import RepoName
from core.providers.base import DailyQuotaReached, ProviderBusy
from core.storage import Storage
from tests.fakes import FakeChat, FakeEmbedder, FakeGitHub

URL = "/api/repos/new/name/questions"
GOOD = DraftAnswer(
    found=True,
    claims=[
        {
            "text": "It sets a value.",
            "citations": [{"passage": 1, "start_line": 1, "end_line": 1}],
        }
    ],
)


@pytest.fixture
def storage(tmp_path, monkeypatch) -> Storage:
    storage = Storage.local(tmp_path / "test.db")
    monkeypatch.setattr(main, "open_storage", lambda _: storage)
    monkeypatch.setattr(main, "create_embedder", lambda _: FakeEmbedder())
    monkeypatch.setattr(indexing, "download_repo", FakeGitHub().download_repo)
    return storage


def index(storage: Storage, embedder: FakeEmbedder) -> None:
    repo = RepoName("new", "name")
    asyncio.run(index_repo(repo, storage, embedder, lambda _: None))


def ask(monkeypatch, *answers, question: str = "Where is the value set?"):
    monkeypatch.setattr(main, "create_chat", lambda _: FakeChat(*answers))
    with TestClient(app) as client:
        return client.post(URL, json={"question": question})


def test_answers_with_file_and_lines(storage, monkeypatch):
    index(storage, FakeEmbedder())

    response = ask(monkeypatch, GOOD)

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "answered"
    assert body["commit"] == "a" * 40
    [claim] = body["claims"]
    assert claim["text"] == "It sets a value."
    [citation] = claim["citations"]
    assert citation["path"].endswith(".py")
    assert (citation["start_line"], citation["end_line"]) == (1, 1)


def test_an_unknown_repo_can_not_be_asked(storage, monkeypatch):
    response = ask(monkeypatch, GOOD)

    assert (response.status_code, response.json()["code"]) == (404, "repo_not_indexed")


def test_an_unfinished_repo_can_not_be_asked(storage, monkeypatch):
    with pytest.raises(ProviderBusy):
        index(storage, FakeEmbedder(fail_at_call=2))

    response = ask(monkeypatch, GOOD)

    assert (response.status_code, response.json()["code"]) == (409, "repo_not_ready")


def test_a_used_up_quota_is_explained(storage, monkeypatch):
    index(storage, FakeEmbedder())

    response = ask(monkeypatch, DailyQuotaReached("Used up."))

    assert (response.status_code, response.json()["code"]) == (503, "ai_quota_reached")


@pytest.mark.parametrize("question", ["", "    a    ", "x" * 501])
def test_a_useless_question_is_refused(storage, monkeypatch, question):
    assert ask(monkeypatch, GOOD, question=question).status_code == 422


def test_questions_are_limited_but_failed_ones_do_not_count(storage, monkeypatch):
    index(storage, FakeEmbedder())
    monkeypatch.setattr(settings, "questions_per_hour", 1)
    chat = FakeChat(ProviderBusy("busy"), GOOD, GOOD)
    monkeypatch.setattr(main, "create_chat", lambda _: chat)

    with TestClient(app) as client:
        responses = [client.post(URL, json={"question": "Why?"}) for _ in range(3)]

    assert [response.status_code for response in responses] == [503, 200, 429]
    assert responses[2].json()["code"] == "too_many_requests"
    assert "questions" in responses[2].json()["message"]
