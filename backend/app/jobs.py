"""Indexes repos in the background, so that no request has to wait for minutes.

Jobs are only kept in memory. After a restart they are gone, but the finished part of
the work is saved, so starting the same repo again goes on from there.
"""

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from app.errors import describe
from app.models import ErrorResponse, RepoState
from core.indexing import Progress, Report
from core.ingest.github import RepoName
from core.storage import StoredRepo

# Finished jobs are remembered for their error, and for the new name of renamed repos.
MAX_FINISHED_JOBS = 100

# The two parts of the work. Preparing takes seconds, embedding takes minutes.
Prepare = Callable[[RepoName, bool, Report], Awaitable[StoredRepo]]
Embed = Callable[[StoredRepo, Report], Awaitable[None]]


@dataclass
class Job:
    repo: RepoName
    is_update: bool = False  # An older version is ready and stays usable
    state: RepoState = RepoState.QUEUED
    chunks_done: int = 0
    chunks_total: int = 0
    error: ErrorResponse | None = None

    @property
    def is_active(self) -> bool:
        return self.state not in (RepoState.READY, RepoState.FAILED)

    def update(self, progress: Progress) -> None:
        self.repo = progress.repo
        self.state = RepoState(progress.step.value)
        self.chunks_done = progress.chunks_done
        self.chunks_total = progress.chunks_total


class IndexingJobs:
    def __init__(self, prepare: Prepare, embed: Embed):
        self._prepare = prepare
        self._embed = embed
        self._jobs: dict[str, Job] = {}  # By the name the visitor used, oldest first
        self._tasks: set[asyncio.Task] = set()
        # One download at a time, because it needs much memory. It doesn't wait for repos
        # that are being embedded, so a wrong name or a too large repo is reported soon.
        self._download_turn = asyncio.Lock()
        # One repo at a time: all of them share the same Gemini quota, so doing several
        # at once would only make each of them slower. Waiting jobs keep their order.
        self._embed_turn = asyncio.Lock()

    def start(self, repo: RepoName, is_update: bool = False) -> Job:
        """Start indexing a repo, or return the job that is already doing it."""
        job = self.find(repo)
        if job and job.is_active:
            return job

        job = Job(repo, is_update)
        self._forget_old_jobs()
        # Removed first, so that a new attempt goes to the end of the queue.
        self._jobs.pop(_key(repo), None)
        self._jobs[_key(repo)] = job

        task = asyncio.create_task(self._run(job))
        self._tasks.add(task)  # Python may drop a task that nothing refers to
        task.add_done_callback(self._tasks.discard)
        return job

    def find(self, repo: RepoName) -> Job | None:
        """Find a job by the name the visitor used, or by the repo's new name."""
        for name, job in reversed(self._jobs.items()):
            if _key(repo) in (name, _key(job.repo)):
                return job
        return None

    def count_ahead(self, job: Job) -> int:
        """How many repos are indexed before this one gets its turn."""
        if job.state is not RepoState.QUEUED:
            return 0
        active = [other for other in self._jobs.values() if other.is_active]
        return next(n for n, other in enumerate(active) if other is job)

    async def stop(self) -> None:
        """Stop all work when the server shuts down."""
        tasks = list(self._tasks)
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)

    async def _run(self, job: Job) -> None:
        try:
            async with self._download_turn:
                saved = await self._prepare(job.repo, job.is_update, job.update)
            job.repo = saved.repo
            job.state = RepoState.QUEUED
            async with self._embed_turn:
                await self._embed(saved, job.update)
            job.state = RepoState.READY
        except Exception as error:
            _, job.error = describe(error)
            job.state = RepoState.FAILED

    def _forget_old_jobs(self) -> None:
        finished = [key for key, job in self._jobs.items() if not job.is_active]
        for key in finished[:-MAX_FINISHED_JOBS]:
            del self._jobs[key]


def _key(repo: RepoName) -> str:
    return str(repo).lower()
