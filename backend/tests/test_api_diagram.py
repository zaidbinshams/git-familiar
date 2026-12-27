import asyncio

import pytest
from fastapi.testclient import TestClient

from app import main
from app.config import settings
from app.main import app
from core import indexing
from core.ingest.github import RepoName
from core.providers.base import ProviderBusy
from core.storage import Storage
from tests.fakes import FakeChat, FakeEmbedder, FakeGitHub
from tests.test_diagram import FILES, draft

URL = "/api/repos/new/name/diagram"


@pytest.fixture
def github(monkeypatch) -> FakeGitHub:
    github = FakeGitHub()
    github.files = {file.path: file.text for file in FILES}
    monkeypatch.setattr(indexing, "download_repo", github.download_repo)
    return github


@pytest.fixture
def use_chat(tmp_path, monkeypatch, github):
    storage = Storage.local(tmp_path / "test.db")
    monkeypatch.setattr(main, "open_storage", lambda _: storage)
    monkeypatch.setattr(main, "create_embedder", lambda _: FakeEmbedder())
    repo = RepoName("new", "name")

    def use(*answers) -> FakeChat:
        asyncio.run(indexing.prepare_repo(repo, storage, FakeEmbedder(), lambda _: None))
        chat = FakeChat(*answers)
        monkeypatch.setattr(main, "create_chat", lambda _: chat)
        return chat

    return use


def test_a_diagram_is_drawn_once_and_kept_after_a_restart(use_chat):
    chat = use_chat(draft())
    with TestClient(app) as client:
        before = client.get(URL).json()
        drawn = client.post(URL)
    with TestClient(app) as client:
        assert client.get(URL).json() == client.post(URL).json() == drawn.json()

    assert before == {"commit": "a" * 40, "is_drawn": False, "diagram": None}
    assert drawn.status_code == 200
    assert len(drawn.json()["diagram"]["boxes"]) == 3
    assert len(chat.requests) == 1


def test_a_diagram_with_old_rules_is_drawn_again(use_chat, monkeypatch):
    use_chat(draft(), draft())
    with TestClient(app) as client:
        client.post(URL)
    monkeypatch.setattr(main, "RULES", 99)
    with TestClient(app) as client:
        assert client.get(URL).json()["is_drawn"] is False
        assert client.post(URL).json()["is_drawn"] is True


def test_a_repo_that_is_too_small_is_remembered_too(use_chat, github):
    github.files = {"a.py": "a = 1"}
    use_chat()
    with TestClient(app) as client:
        drawn = client.post(URL).json()
        assert drawn == client.get(URL).json()

    assert (drawn["is_drawn"], drawn["diagram"]) == (True, None)


def test_a_failed_drawing_does_not_count_for_the_limit(use_chat, monkeypatch):
    monkeypatch.setattr(settings, "diagrams_per_hour", 1)
    use_chat(ProviderBusy("busy"), draft())
    with TestClient(app) as client:
        assert [client.post(URL).status_code for _ in range(2)] == [503, 200]


def test_an_unknown_repo_is_explained(use_chat):
    use_chat()
    with TestClient(app) as client:
        response = client.get("/api/repos/no/repo/diagram")

    assert (response.status_code, response.json()["code"]) == (404, "repo_not_indexed")
