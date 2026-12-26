import asyncio

import pytest
from fastapi.testclient import TestClient

from app import main
from app.main import app
from core import indexing
from core.indexing import index_repo
from core.ingest.github import RepoName
from core.storage import Storage
from tests.fakes import FakeEmbedder, FakeGitHub

URL = "/api/repos/new/name/file"


@pytest.fixture
def client(tmp_path, monkeypatch):
    storage = Storage.local(tmp_path / "test.db")
    github = FakeGitHub()
    github.files = {"src/my file.py": "a = 1\r\nb = 2\r\n", "logo.svg": "<svg/>"}
    monkeypatch.setattr(indexing, "download_repo", github.download_repo)
    monkeypatch.setattr(main, "open_storage", lambda _: storage)
    monkeypatch.setattr(main, "create_embedder", lambda _: FakeEmbedder())
    asyncio.run(
        index_repo(RepoName("new", "name"), storage, FakeEmbedder(), lambda _: None)
    )
    with TestClient(app) as client:
        yield client


def test_returns_the_file_as_it_was_read(client):
    response = client.get(URL, params={"path": "src/my file.py"})

    assert response.status_code == 200
    assert response.json() == {
        "path": "src/my file.py",
        "language": "Python",
        "text": "a = 1\nb = 2\n",
    }


@pytest.mark.parametrize(
    "path", ["missing.py", "logo.svg", "../../app/config.py", "/etc/passwd", ""]
)
def test_other_files_are_not_available(client, path):
    response = client.get(URL, params={"path": path})

    assert (response.status_code, response.json()["code"]) == (404, "file_not_read")


def test_an_unknown_repo_is_explained(client):
    response = client.get("/api/repos/no/repo/file", params={"path": "a.py"})

    assert (response.status_code, response.json()["code"]) == (404, "repo_not_indexed")


def test_refuses_when_the_repo_was_updated_since_the_answer(client):
    params = {"path": "src/my file.py", "commit": "a" * 40}
    assert client.get(URL, params=params).status_code == 200

    response = client.get(URL, params=params | {"commit": "b" * 40})

    assert (response.status_code, response.json()["code"]) == (409, "repo_updated")
