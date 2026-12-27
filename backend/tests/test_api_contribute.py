import asyncio

import pytest
from fastapi.testclient import TestClient

from app import contributions, main
from app.config import settings
from app.main import app
from core import indexing
from core.contribute.models import DraftPlan, FullIssue
from core.ingest.errors import GitHubUnavailable
from core.ingest.github import RepoName
from core.providers.base import ProviderBusy
from core.storage import Storage
from tests.fakes import FakeChat, FakeEmbedder, FakeGitHub

ISSUES = "/api/repos/new/name/issues"
PLAN = f"{ISSUES}/7/plan"
REPO = RepoName("new", "name")

ISSUE = FullIssue(
    number=7,
    title="Wrong value",
    labels=["bug"],
    comment_count=1,
    created_at="2026-01-01T10:00:00Z",
    updated_at="2026-01-02T10:00:00Z",
    is_for_beginners=False,
    body="Only for Gemini.",
)
CITED = {"citations": [{"passage": 1, "start_line": 1, "end_line": 1}]}


def draft(kind: str = "change") -> DraftPlan:
    files = [{"path": f"{n}.py", "text": "The value.", **CITED} for n in range(5)]
    return DraftPlan(kind=kind, goal="Fix it.", files=files, steps=[])


@pytest.fixture
def github(monkeypatch):
    """What GitHub's search returns, one after another, and how often it was asked."""

    class Search:
        answers = [[ISSUE]]
        calls = 0

        async def __call__(self, repo, token):
            self.calls += 1
            answer = self.answers[min(self.calls, len(self.answers)) - 1]
            if isinstance(answer, Exception):
                raise answer
            return answer

    search = Search()
    monkeypatch.setattr(contributions, "find_issues", search)
    return search


@pytest.fixture
def storage(tmp_path, monkeypatch, github) -> Storage:
    storage = Storage.local(tmp_path / "test.db")
    monkeypatch.setattr(main, "open_storage", lambda _: storage)
    monkeypatch.setattr(main, "create_embedder", lambda _: FakeEmbedder())
    monkeypatch.setattr(indexing, "download_repo", FakeGitHub().download_repo)
    asyncio.run(indexing.index_repo(REPO, storage, FakeEmbedder(), lambda _: None))
    return storage


def use_chat(monkeypatch, *answers) -> FakeChat:
    chat = FakeChat(*answers)
    monkeypatch.setattr(main, "create_chat", lambda _: chat)
    return chat


def test_issues_are_remembered_and_come_without_their_text(storage, monkeypatch, github):
    use_chat(monkeypatch)
    with TestClient(app) as client:
        first, second = client.get(ISSUES), client.get(ISSUES)

    assert first.json() == second.json()
    [issue] = first.json()["issues"]
    assert (issue["number"], issue["title"]) == (7, "Wrong value")
    assert "body" not in issue
    assert github.calls == 1


def test_a_problem_with_github_is_not_remembered(storage, monkeypatch, github):
    use_chat(monkeypatch)
    github.answers = [GitHubUnavailable("Try again."), []]
    with TestClient(app) as client:
        first, second = client.get(ISSUES), client.get(ISSUES)

    assert (first.status_code, first.json()["code"]) == (502, "github_unavailable")
    assert second.json() == {"issues": []}


def test_a_plan_is_made_once(storage, monkeypatch):
    chat = use_chat(monkeypatch, draft())
    monkeypatch.setattr(settings, "questions_per_hour", 1)
    with TestClient(app) as client:
        first, second = client.post(PLAN), client.post(PLAN)

    assert first.status_code == 200
    assert first.json() == second.json()  # The second one doesn't count for the limit
    assert first.json()["commit"] == "a" * 40
    [file] = first.json()["plan"]["files"]
    assert file["citations"][0]["path"] == file["path"]
    assert len(chat.requests) == 1
    assert "Only for Gemini." in chat.requests[0]


def test_a_question_has_no_plan(storage, monkeypatch):
    use_chat(monkeypatch, draft("question"))
    with TestClient(app) as client:
        assert client.post(PLAN).json() == {"commit": "a" * 40, "plan": None}


def test_plans_count_as_questions_unless_they_fail(storage, monkeypatch, github):
    github.answers = [[ISSUE, ISSUE.model_copy(update={"number": 8})]]
    use_chat(monkeypatch, ProviderBusy("busy"), draft())
    monkeypatch.setattr(settings, "questions_per_hour", 1)
    with TestClient(app) as client:
        responses = [client.post(PLAN), client.post(PLAN), client.post(f"{ISSUES}/8/plan")]

    assert [response.status_code for response in responses] == [503, 200, 429]


def test_only_issues_from_the_list_can_be_planned(storage, monkeypatch):
    use_chat(monkeypatch)
    with TestClient(app) as client:
        response = client.post(f"{ISSUES}/99/plan")
        unknown = client.get("/api/repos/no/repo/issues")

    assert (response.status_code, response.json()["code"]) == (404, "issue_not_found")
    assert unknown.json()["code"] == "repo_not_indexed"


def test_a_plan_needs_a_repo_that_is_ready(tmp_path, monkeypatch, github):
    storage = Storage.local(tmp_path / "test.db")
    monkeypatch.setattr(main, "open_storage", lambda _: storage)
    monkeypatch.setattr(main, "create_embedder", lambda _: FakeEmbedder())
    monkeypatch.setattr(indexing, "download_repo", FakeGitHub().download_repo)
    asyncio.run(indexing.prepare_repo(REPO, storage, FakeEmbedder(), lambda _: None))
    use_chat(monkeypatch)

    with TestClient(app) as client:
        assert client.get(ISSUES).status_code == 200
        assert client.post(PLAN).json()["code"] == "repo_not_ready"
