import asyncio
import threading
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from app import main
from app.config import settings
from app.main import app
from core import indexing
from core.guide.models import DraftGuide
from core.ingest.github import RepoName
from core.providers.base import ProviderBusy
from core.storage import Storage
from tests.fakes import FakeChat, FakeEmbedder, FakeGitHub

URL = "/api/repos/new/name/guide"
REPO = RepoName("new", "name")

CITED = {"citations": [{"passage": 1, "start_line": 1, "end_line": 1}]}
GOOD = DraftGuide.model_validate(
    {
        "summary": [{"text": "It sets values.", **CITED}],
        "architecture": [{"text": "There is one step.", **CITED}],
        "key_parts": [{"path": "0.py", "text": "The value.", **CITED}],
        "reading_order": [{"path": "0.py", "text": "Read it.", **CITED}],
    }
)
MADE_UP = DraftGuide(summary=[], architecture=[], key_parts=[], reading_order=[])


@pytest.fixture
def github(monkeypatch) -> FakeGitHub:
    github = FakeGitHub(file_count=1)
    monkeypatch.setattr(indexing, "download_repo", github.download_repo)
    return github


@pytest.fixture
def storage(tmp_path, monkeypatch, github) -> Storage:
    storage = Storage.local(tmp_path / "test.db")
    monkeypatch.setattr(main, "open_storage", lambda _: storage)
    monkeypatch.setattr(main, "create_embedder", lambda _: FakeEmbedder())
    # Only downloaded. A guide doesn't need the repo to be ready for questions.
    asyncio.run(indexing.prepare_repo(REPO, storage, FakeEmbedder(), lambda _: None))
    return storage


def use_chat(monkeypatch, *answers) -> FakeChat:
    chat = FakeChat(*answers)
    monkeypatch.setattr(main, "create_chat", lambda _: chat)
    return chat


def test_a_guide_is_written_once_and_kept_after_a_restart(storage, monkeypatch):
    chat = use_chat(monkeypatch, GOOD)
    with TestClient(app) as client:
        assert client.get(URL).json() == {"commit": "a" * 40, "guide": None}
        written = client.post(URL)
    with TestClient(app) as client:
        assert client.get(URL).json() == client.post(URL).json() == written.json()

    assert written.status_code == 200
    assert written.json()["guide"]["reading_order"] == [
        {
            "path": "0.py",
            "text": "Read it.",
            "citations": [{"path": "0.py", "start_line": 1, "end_line": 1}],
        }
    ]
    assert len(chat.requests) == 1


def test_visitors_who_ask_at_the_same_time_share_one_guide(storage, monkeypatch):
    is_writing = threading.Event()

    class SlowChat:
        requests = 0

        async def generate(self, *_):
            self.requests += 1
            is_writing.set()
            await asyncio.sleep(0.3)
            return GOOD

    chat = SlowChat()
    monkeypatch.setattr(main, "create_chat", lambda _: chat)
    monkeypatch.setattr(settings, "guides_per_hour", 1)
    with TestClient(app) as client, ThreadPoolExecutor() as pool:
        first = pool.submit(client.post, URL)
        assert is_writing.wait(5)
        second = client.post(URL)

    assert first.result().status_code == second.status_code == 200
    assert chat.requests == 1


def test_new_guides_are_limited_but_failed_ones_do_not_count(storage, monkeypatch):
    monkeypatch.setattr(settings, "guides_per_hour", 1)
    use_chat(monkeypatch, ProviderBusy("busy"), MADE_UP, MADE_UP, GOOD)
    with TestClient(app) as client:
        responses = [client.post(URL) for _ in range(4)]
        storage.save_guide(storage.find_newest(REPO, "fake").id, "")
        limited = client.post(URL)

    assert [response.status_code for response in responses] == [503, 502, 200, 200]
    assert responses[1].json()["code"] == "guide_not_verified"
    assert limited.status_code == 429


def test_a_new_version_starts_without_a_guide(storage, monkeypatch, github):
    old = storage.find_newest(REPO, "fake")
    storage.save_guide(old.id, GOOD.model_dump_json())
    asyncio.run(indexing.embed_repo(old, storage, FakeEmbedder(), lambda _: None))
    github.commit = "b" * 40

    async def update():
        new = await indexing.prepare_repo(
            REPO, storage, FakeEmbedder(), lambda _: None, is_update=True
        )
        await indexing.embed_repo(new, storage, FakeEmbedder(), lambda _: None)

    asyncio.run(update())
    storage.save_guide(old.id, "{}")  # Finished too late: this version is gone

    assert storage.read_guide(old.id) is None
    assert storage.read_guide(storage.find_newest(REPO, "fake").id) is None


def test_an_unknown_repo_is_explained(storage, monkeypatch):
    use_chat(monkeypatch)
    with TestClient(app) as client:
        for response in (client.get("/api/repos/no/repo/guide"), client.post("/api/repos/no/repo/guide")):
            assert response.json()["code"] == "repo_not_indexed"
