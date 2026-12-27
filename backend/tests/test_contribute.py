import asyncio

import httpx2
import pytest

from core.chunking import Chunk
from core.contribute.issues import MAX_ISSUES, find_issues
from core.contribute.models import DraftPlan, FullIssue
from core.contribute.plan import check_plan
from core.ingest.errors import GitHubUnavailable, RepoNotFound
from core.ingest.github import RepoName

REPO = RepoName("me", "shop")


def item(number: int, *labels: str, **changes) -> dict:
    """An issue as GitHub sends it."""
    return {
        "number": number,
        "title": f"Issue {number}",
        "labels": [{"name": label} for label in labels],
        "comments": 2,
        "created_at": "2026-01-01T10:00:00Z",
        "updated_at": "2026-02-01T10:00:00Z",
        "body": "It breaks.",
    } | changes


def find(answer, token: str = "") -> list[FullIssue]:
    return asyncio.run(find_issues(REPO, token, httpx2.MockTransport(answer)))


def github(for_beginners: list[dict], others: list[dict], requests: list | None = None):
    def answer(request: httpx2.Request) -> httpx2.Response:
        if requests is not None:
            requests.append(request)
        has_labels = "label:" in request.url.params["q"]
        items = for_beginners if has_labels else others
        return httpx2.Response(200, json={"items": items})

    return answer


def test_issues_for_beginners_come_first_and_only_once():
    beginner = item(2, "Good First Issue")

    issues = find(github([beginner], [item(1), beginner, item(3, "bug")]))

    assert [issue.number for issue in issues] == [2, 1, 3]
    assert [issue.is_for_beginners for issue in issues] == [True, False, False]


def test_one_request_is_enough_if_there_are_many_for_beginners():
    requests = []
    many = [item(number, "help wanted") for number in range(MAX_ISSUES)]

    assert len(find(github(many, [], requests))) == MAX_ISSUES

    [request] = requests
    query = request.url.params["q"]
    for part in ("repo:me/shop", "is:issue", "is:open", "is:public", "no:assignee"):
        assert part in query
    assert "Authorization" not in request.headers


def test_a_token_is_used_if_there_is_one():
    requests = []

    find(github([], [], requests), token="secret")

    assert {r.headers["Authorization"] for r in requests} == {"Bearer secret"}


def test_long_and_empty_texts_are_fine():
    issues = find(github([], [item(1, body=None), item(2, body="x" * 99_999)]))

    assert issues[0].body == ""
    assert len(issues[1].body) == 4_000


@pytest.mark.parametrize(
    ("status", "body", "error"),
    [
        (403, {}, GitHubUnavailable),
        (429, {}, GitHubUnavailable),
        (401, {}, GitHubUnavailable),
        (500, {}, GitHubUnavailable),
        (422, {}, RepoNotFound),
        (200, {}, GitHubUnavailable),
        (200, {"items": [{"number": 1}]}, GitHubUnavailable),
        (200, [], GitHubUnavailable),
    ],
)
def test_problems_with_github_are_explained(status, body, error):
    with pytest.raises(error):
        find(lambda _: httpx2.Response(status, json=body))


def test_an_unreachable_github_is_explained():
    def fail(_):
        raise httpx2.ConnectError("no internet")

    with pytest.raises(GitHubUnavailable):
        find(fail)


# --- Which parts of a plan may be shown ---

PASSAGES = [
    Chunk("cart.py", "Python", 1, 2, "def add():\n    pass"),
    Chunk("tests/test_cart.py", "Python", 1, 1, "def test_add(): ..."),
]
[ISSUE] = find(github([], [item(1, title="`remove` is missing")]))


def cite(passage: int, line: int = 1) -> list[dict]:
    return [{"passage": passage, "start_line": line, "end_line": line}]


def check(**changes):
    draft = {
        "kind": "change",
        "goal": "Add `remove` to the cart.",
        "files": [{"path": "cart.py", "text": "Has `add`.", "citations": cite(1)}],
        "steps": [{"text": "Extend `test_add`.", "citations": cite(2)}],
    }
    return check_plan(DraftPlan.model_validate(draft | changes), ISSUE, PASSAGES)


def test_a_good_plan_may_name_what_only_the_issue_mentions():
    plan = check()

    assert plan.goal == "Add `remove` to the cart."
    assert [file.path for file in plan.files] == ["cart.py"]
    assert plan.steps[0].citations[0].path == "tests/test_cart.py"


@pytest.mark.parametrize("kind", ["question", "unrelated"])
def test_only_a_change_gets_a_plan(kind):
    assert check(kind=kind) is None


@pytest.mark.parametrize(
    "file",
    [
        {"path": "made_up.py", "text": "x", "citations": cite(1)},
        {"path": "cart.py", "text": "x", "citations": cite(2)},
        {"path": "cart.py", "text": "x", "citations": cite(1, 99)},
        {"path": "cart.py", "text": "Has `checkout`.", "citations": cite(1)},
    ],
)
def test_no_plan_without_a_real_file(file):
    assert check(files=[file]) is None


def test_made_up_steps_and_goals_are_left_out():
    plan = check(goal="Use `redis`.", steps=[{"text": "Run it.", "citations": []}])

    assert (plan.goal, plan.steps) == ("`remove` is missing", [])
