"""Remembers open issues and plans for a while, to spare the limits of GitHub and Gemini.

Only in memory: issues change often, and a new plan costs little.
"""

import asyncio
import time

from app.cache import RepoCache
from app.errors import IssueNotFound
from core.contribute.issues import find_issues
from core.contribute.models import FullIssue, Plan
from core.contribute.plan import plan_contribution
from core.ingest.github import RepoName
from core.providers.base import ChatModel, Embedder
from core.search import ChunkIndex
from core.storage import StoredRepo

ISSUES_VALID_SECONDS = 3600
MAX_REPOS = 100
MAX_PLANS = 300

# A plan is about one version of the code and of the issue.
PlanKey = tuple[int, int, str]


class Contributions:
    def __init__(
        self,
        indexes: RepoCache[ChunkIndex],
        embedder: Embedder,
        chat: ChatModel,
        github_token: str = "",
        clock=time.monotonic,
    ):
        self._indexes = indexes
        self._embedder = embedder
        self._chat = chat
        self._github_token = github_token
        self._clock = clock
        self._issues: dict[RepoName, tuple[float, list[FullIssue]]] = {}  # Oldest first
        self._plans: dict[PlanKey, Plan | None] = {}  # Oldest first
        self._lock = asyncio.Lock()

    async def issues(self, repo: RepoName) -> list[FullIssue]:
        # The lock stops visitors who come at the same time from asking GitHub twice.
        async with self._lock:
            loaded_at, issues = self._issues.get(repo, (None, []))
            if loaded_at is None or self._clock() - loaded_at > ISSUES_VALID_SECONDS:
                issues = await find_issues(repo, self._github_token)
                self._issues.pop(repo, None)
                self._issues[repo] = (self._clock(), issues)
                _forget_oldest(self._issues, MAX_REPOS)
            return issues

    async def has_plan(self, saved: StoredRepo, number: int) -> bool:
        return _key(saved, await self._find(saved, number)) in self._plans

    async def plan(self, saved: StoredRepo, number: int) -> Plan | None:
        """Only for issues from the list, so nobody can send us a text of their own."""
        issue = await self._find(saved, number)
        key = _key(saved, issue)
        if key not in self._plans:
            index = await self._indexes.get(saved)
            self._plans[key] = await plan_contribution(
                issue, index, self._embedder, self._chat
            )
            _forget_oldest(self._plans, MAX_PLANS)
        return self._plans[key]

    async def _find(self, saved: StoredRepo, number: int) -> FullIssue:
        for issue in await self.issues(saved.repo):
            if issue.number == number:
                return issue
        raise IssueNotFound()


def _key(saved: StoredRepo, issue: FullIssue) -> PlanKey:
    return saved.id, issue.number, issue.updated_at.isoformat()


def _forget_oldest(items: dict, size: int) -> None:
    while len(items) > size:
        del items[next(iter(items))]
