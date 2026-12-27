"""Finds open issues that someone new could work on.

Uses GitHub's search, because one request can ask for several labels. It also has a limit
of its own, which starts again every minute: 10 requests without a token, 30 with one.
"""

import logging

import httpx2

from core.contribute.models import FullIssue
from core.ingest.errors import GitHubUnavailable, RepoNotFound
from core.ingest.github import RepoName

logger = logging.getLogger(__name__)

SEARCH_URL = "https://api.github.com/search/issues"
TIMEOUT_SECONDS = 15

MAX_ISSUES = 6
MAX_BODY_LENGTH = 4_000

BEGINNER_LABELS = (
    "good first issue", "good-first-issue", "help wanted", "help-wanted",
    "first-timers-only", "beginner friendly", "up for grabs", "contributions welcome",
)  # fmt: skip


async def find_issues(
    repo: RepoName,
    token: str = "",
    transport: httpx2.AsyncBaseTransport | None = None,
) -> list[FullIssue]:
    """Return a few open issues that nobody is assigned to, those for beginners first.

    Tests pass their own `transport`, which answers instead of GitHub.
    """
    headers = {"Accept": "application/vnd.github+json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    labels = ",".join(f'"{label}"' for label in BEGINNER_LABELS)
    # The token must never show anything that isn't public anyway.
    query = f"repo:{repo} is:issue is:open is:public no:assignee"
    try:
        async with httpx2.AsyncClient(
            headers=headers, timeout=TIMEOUT_SECONDS, transport=transport
        ) as client:
            issues = await _search(client, f"{query} label:{labels}", repo)
            if len(issues) < MAX_ISSUES:
                issues += await _search(client, query, repo)
    except httpx2.HTTPError as error:
        raise GitHubUnavailable(
            "GitHub could not be reached. Try again in a minute."
        ) from error

    by_number = {issue.number: issue for issue in issues}
    return list(by_number.values())[:MAX_ISSUES]


async def _search(
    client: httpx2.AsyncClient, query: str, repo: RepoName
) -> list[FullIssue]:
    params = {"q": query, "sort": "updated", "per_page": MAX_ISSUES}
    response = await client.get(SEARCH_URL, params=params)
    if response.status_code == 422:
        raise RepoNotFound(f"GitHub finds no public repo at github.com/{repo} any more.")
    if response.status_code in (403, 429):
        raise GitHubUnavailable(
            "GitHub only allows a few searches a minute. Try again in a minute."
        )
    if response.status_code != 200:
        logger.error("GitHub's search answered with status %s", response.status_code)
        raise GitHubUnavailable("GitHub gave an unexpected answer. Try again later.")
    try:
        return [_read_issue(item) for item in response.json()["items"]]
    except (KeyError, TypeError, ValueError) as error:
        raise GitHubUnavailable("GitHub gave an unexpected answer.") from error


def _read_issue(item: dict) -> FullIssue:
    labels = [label["name"] for label in item["labels"]]
    return FullIssue(
        number=item["number"],
        title=item["title"],
        labels=labels,
        comment_count=item["comments"],
        created_at=item["created_at"],
        updated_at=item["updated_at"],
        is_for_beginners=any(label.lower() in BEGINNER_LABELS for label in labels),
        body=(item["body"] or "")[:MAX_BODY_LENGTH],
    )
