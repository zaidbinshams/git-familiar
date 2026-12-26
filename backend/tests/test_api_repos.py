import sqlite3
import time
from contextlib import closing

import pytest
from fastapi.testclient import TestClient

from app import main
from app.config import settings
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


def make_old(tmp_path) -> None:
    """Pretend that the saved repos were downloaded long ago."""
    with closing(sqlite3.connect(tmp_path / "t.db")) as db:
        db.execute("UPDATE repos SET created_at = '2020-01-01T00:00:00+00:00'")
        db.commit()


def ask_for_update(client: TestClient) -> dict:
    return client.post("/api/repos", json={"url": "new/name", "update": True}).json()


def wait_until_updated(client: TestClient) -> dict:
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        body = client.get("/api/repos/new/name").json()
        assert body["state"] == "ready"  # Usable all the time
        if not body["is_updating"]:
            return body
        time.sleep(0.01)
    raise AssertionError("The update did not finish.")


def test_a_repo_can_be_updated_once_it_is_a_day_old(start_server, github, tmp_path):
    with start_server(FakeEmbedder()) as client:
        send(client)
        assert not wait_until_finished(client)["details"]["can_update"]
        github.commit = "b" * 40

        assert not ask_for_update(client)["is_updating"]  # Too early
        assert github.downloads == 1

        make_old(tmp_path)
        assert client.get("/api/repos/new/name").json()["details"]["can_update"]
        assert not send(client).json()["is_updating"]  # Only when asked for
        assert ask_for_update(client)["is_updating"]
        body = wait_until_updated(client)

    assert (body["details"]["commit"], body["error"]) == ("b" * 40, None)
    assert not body["details"]["can_update"]


def test_a_failed_update_keeps_the_old_version(start_server, github, tmp_path):
    embedder = FakeEmbedder()
    with start_server(embedder) as client:
        send(client)
        wait_until_finished(client)
        make_old(tmp_path)
        github.files, github.commit = {"new.py": "value = 1"}, "b" * 40
        embedder.fail_at_call = embedder.calls + 1

        ask_for_update(client)
        body = wait_until_updated(client)

    assert body["details"]["commit"] == "a" * 40
    assert body["error"]["code"] == "ai_busy"


def test_new_repos_are_limited_but_ready_ones_are_free(start_server, monkeypatch):
    monkeypatch.setattr(settings, "new_repos_per_hour", 1)
    with start_server(FakeEmbedder()) as client:
        send(client)
        wait_until_finished(client)

        assert send(client).status_code == 200
        response = send(client, "another/repo")

    assert (response.status_code, response.json()["code"]) == (429, "too_many_requests")
    assert "Try again in 60 minutes" in response.json()["message"]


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


def test_a_broken_database_is_explained(start_server, monkeypatch, caplog):
    def fail(*_):
        raise StorageError("Not available.") from ValueError("token expired")

    monkeypatch.setattr(Storage, "find_repo", fail)
    with start_server(FakeEmbedder()) as client:
        response = send(client)

    assert (response.status_code, response.json()["code"]) == (503, "storage_unavailable")
    assert "token expired" not in response.text
    assert "token expired" in caplog.text
