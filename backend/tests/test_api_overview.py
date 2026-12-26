import asyncio

import pytest
from fastapi.testclient import TestClient

from app import main
from app.main import app
from core import indexing
from core.ingest.github import RepoName
from core.storage import Storage
from tests.fakes import FakeEmbedder, FakeGitHub

URL = "/api/repos/new/name/overview"


@pytest.fixture
def storage(tmp_path, monkeypatch):
    storage = Storage.local(tmp_path / "test.db")
    github = FakeGitHub()
    github.files = {"api/main.py": "app = FastAPI()\n", "README.md": "```sh\nrun\n```"}
    monkeypatch.setattr(indexing, "download_repo", github.download_repo)
    monkeypatch.setattr(main, "open_storage", lambda _: storage)
    monkeypatch.setattr(main, "create_embedder", lambda _: FakeEmbedder())
    return storage


def test_an_overview_is_there_before_the_repo_is_ready(storage):
    # Only downloaded. Nothing is embedded yet, so questions aren't possible.
    asyncio.run(
        indexing.prepare_repo(
            RepoName("new", "name"), storage, FakeEmbedder(), lambda _: None
        )
    )
    with TestClient(app) as client:
        response = client.get(URL)

    assert response.status_code == 200
    body = response.json()
    assert body["commit"] == "a" * 40
    assert body["languages"] == [{"name": "Python", "lines": 1, "percent": 100.0}]
    assert body["entry_points"] == [
        {
            "what": "Creates the FastAPI app",
            "source": {"path": "api/main.py", "start_line": 1, "end_line": 1},
        }
    ]
    assert body["commands"][0]["text"] == "run"


def test_an_overview_is_only_made_once(storage, monkeypatch):
    reads = []
    read_files = storage.read_files
    monkeypatch.setattr(storage, "read_files", lambda id: reads.append(id) or read_files(id))
    asyncio.run(
        indexing.index_repo(
            RepoName("new", "name"), storage, FakeEmbedder(), lambda _: None
        )
    )
    with TestClient(app) as client:
        assert client.get(URL).json() == client.get(URL).json()

    assert len(reads) == 1


def test_an_unknown_repo_is_explained(storage):
    with TestClient(app) as client:
        response = client.get("/api/repos/no/repo/overview")

    assert (response.status_code, response.json()["code"]) == (404, "repo_not_indexed")
