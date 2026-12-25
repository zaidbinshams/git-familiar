import time

import pytest
from fastapi.testclient import TestClient

from app import main
from app.main import app
from core import indexing
from core.providers.base import DailyQuotaReached
from core.storage import Storage, StorageError
from tests.fakes import FakeEmbedder, FakeGitHub


@pytest.fixture
def github(monkeypatch) -> FakeGitHub:
    github = FakeGitHub()
    monkeypatch.setattr(indexing, "download_repo", github.download_repo)
    return github


@pytest.fixture
def start_server(github, tmp_path, monkeypatch):
    """Returns a function that starts the app. Restarts keep the same database."""
    monkeypatch.setattr(main, "open_storage", lambda _: Storage.local(tmp_path / "t.db"))

    def start(embedder: FakeEmbedder) -> TestClient:
        monkeypatch.setattr(main, "create_embedder", lambda _: embedder)
        return TestClient(app)

    return start


def send(client: TestClient, url: str = "https://github.com/new/name"):
    return client.post("/api/repos", json={"url": url})


def wait_until_finished(client: TestClient, repo: str = "new/name") -> dict:
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        body = client.get(f"/api/repos/{repo}").json()
        if body["state"] in ("ready", "failed", "interrupted"):
            return body
        time.sleep(0.01)
    raise AssertionError("Indexing did not finish.")


def test_indexes_a_repo_in_the_background(start_server):
    with start_server(FakeEmbedder()) as client:
        response = send(client)
        assert response.status_code == 202
        assert response.json()["state"] in ("queued", "downloading")

        body = wait_until_finished(client)

    assert (body["owner"], body["name"], body["state"]) == ("new", "name", "ready")
    assert (body["chunks_done"], body["chunks_total"]) == (5, 5)
    assert body["error"] is None
    assert body["details"]["commit"] == "a" * 40
    assert body["details"]["file_count"] == 5


def test_a_finished_repo_is_reused(start_server, github):
    with start_server(FakeEmbedder()) as client:
        send(client)
        wait_until_finished(client)

        response = send(client, "NEW/Name")

    assert response.status_code == 200
    assert response.json()["state"] == "ready"
    assert github.downloads == 1


def test_an_old_name_leads_to_the_new_one(start_server):
    with start_server(FakeEmbedder()) as client:
        send(client, "old/name")
        body = wait_until_finished(client, "old/name")

    assert (body["owner"], body["name"], body["state"]) == ("new", "name", "ready")


def test_goes_on_after_a_restart(start_server, github):
    with start_server(FakeEmbedder(fail_at_call=2)) as client:
        send(client)
        body = wait_until_finished(client)
        assert (body["state"], body["error"]["code"]) == ("failed", "ai_busy")

    embedder = FakeEmbedder()
    with start_server(embedder) as client:
        body = client.get("/api/repos/new/name").json()
        assert (body["state"], body["chunks_done"]) == ("interrupted", 2)

        assert send(client).status_code == 202
        assert wait_until_finished(client)["state"] == "ready"

    assert embedder.calls == 2  # Only the missing 3 chunks
    assert github.downloads == 1


def test_a_problem_while_indexing_is_part_of_the_status(start_server):
    with start_server(FakeEmbedder()) as client:
        send(client, "no/repo")
        body = wait_until_finished(client, "no/repo")

    assert (body["state"], body["error"]["code"]) == ("failed", "repo_not_found")


def test_the_daily_quota_has_its_own_error(start_server, monkeypatch):
    async def fail(*_):
        raise DailyQuotaReached("Used up.")

    monkeypatch.setattr(FakeEmbedder, "embed_chunks", fail)
    with start_server(FakeEmbedder()) as client:
        send(client)

        assert wait_until_finished(client)["error"]["code"] == "ai_quota_reached"


def test_mistakes_are_answered_at_once(start_server, github):
    with start_server(FakeEmbedder()) as client:
        wrong_url = send(client, "https://gitlab.com/a/b")
        unknown = client.get("/api/repos/new/name")

    assert (wrong_url.status_code, wrong_url.json()["code"]) == (400, "invalid_repo_url")
    assert (unknown.status_code, unknown.json()["code"]) == (404, "repo_not_indexed")
    assert github.downloads == 0


def test_a_broken_database_is_explained(start_server, monkeypatch):
    def fail(*_):
        raise StorageError("Not available.")

    monkeypatch.setattr(Storage, "find_repo", fail)
    with start_server(FakeEmbedder()) as client:
        response = send(client)

    assert (response.status_code, response.json()["code"]) == (503, "storage_unavailable")
