"""Once a proxy secret is set, only our own website may use the API."""

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app import main
from app.config import settings
from app.main import app
from core.storage import Storage
from tests.fakes import FakeEmbedder

# A wrong link, so an accepted request ends with 400 before anything happens.
WRONG_LINK = {"url": "not a link"}


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "open_storage", lambda _: Storage.local(tmp_path / "t.db"))
    monkeypatch.setattr(main, "create_embedder", lambda _: FakeEmbedder())
    with TestClient(app) as client:
        yield client


@pytest.fixture
def with_secret(monkeypatch):
    monkeypatch.setattr(settings, "proxy_secret", SecretStr("right"))


def test_open_while_developing(client, monkeypatch):
    monkeypatch.setattr(settings, "proxy_secret", SecretStr(""))

    assert client.post("/api/repos", json=WRONG_LINK).status_code == 400


@pytest.mark.parametrize("headers", [{}, {"X-Proxy-Secret": "wrong"}])
@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("POST", "/api/repos"),
        ("GET", "/api/repos/new/name"),
        ("GET", "/api/repos/new/name/file?path=a.py"),
        ("POST", "/api/repos/new/name/questions"),
    ],
)
def test_rejects_requests_without_the_secret(client, with_secret, method, path, headers):
    response = client.request(method, path, headers=headers)

    assert (response.status_code, response.json()["code"]) == (403, "forbidden")


def test_accepts_the_right_secret(client, with_secret):
    headers = {"X-Proxy-Secret": "right"}

    assert client.post("/api/repos", json=WRONG_LINK, headers=headers).status_code == 400


def test_health_check_and_docs_stay_open(client, with_secret):
    assert client.get("/api/health").status_code == 200
    assert client.get("/docs").status_code == 200


def statuses_for_two_visitors(client) -> list[int]:
    """Start a repo as one visitor, and another repo as a second one."""
    return [
        client.post(
            "/api/repos",
            json={"url": f"octocat/repo-{number}"},
            headers={"X-Proxy-Secret": "right", "X-Visitor-IP": f"1.1.1.{number}"},
        ).status_code
        for number in (1, 2)
    ]


@pytest.fixture
def one_repo_per_hour(tmp_path, monkeypatch):
    async def prepare(*_):
        raise ValueError("not part of this test")

    monkeypatch.setattr(main, "prepare_repo", prepare)
    monkeypatch.setattr(settings, "new_repos_per_hour", 1)


def test_visitors_are_told_apart_by_the_address_from_the_proxy(
    one_repo_per_hour, with_secret, client
):
    assert statuses_for_two_visitors(client) == [202, 202]


def test_without_a_secret_a_made_up_address_does_not_help(
    one_repo_per_hour, client, monkeypatch
):
    monkeypatch.setattr(settings, "proxy_secret", SecretStr(""))

    assert statuses_for_two_visitors(client) == [202, 429]
