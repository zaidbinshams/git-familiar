import asyncio
from datetime import UTC, datetime

from app import jobs as jobs_module
from app.jobs import IndexingJobs
from app.models import RepoState
from core.indexing import Progress, Step
from core.ingest.errors import RepoNotFound, RepoTooLarge
from core.ingest.github import RepoName
from core.storage import StoredRepo

A, B, C = (RepoName("owner", name) for name in "abc")


def saved(repo: RepoName) -> StoredRepo:
    return StoredRepo(1, repo, "abc", "fake", datetime.now(UTC), {}, 1, 9, 0)


async def prepare(repo, is_update, report) -> StoredRepo:
    """Stands in for prepare_repo."""
    return saved(repo)


class ManualWork:
    """Stands in for embed_repo. Each repo is finished when the test says so."""

    def __init__(self):
        self.started: list[str] = []
        self.may_finish = {name: asyncio.Event() for name in "abc"}

    async def __call__(self, saved, report) -> None:
        repo = saved.repo
        self.started.append(repo.name)
        report(Progress(Step.EMBEDDING, repo, 1, 9))
        await self.may_finish[repo.name].wait()


async def let_others_run() -> None:
    for _ in range(10):
        await asyncio.sleep(0)


def test_repos_are_indexed_one_after_another():
    async def scenario():
        work = ManualWork()
        jobs = IndexingJobs(prepare, work)
        a, b, c = jobs.start(A), jobs.start(B), jobs.start(C)
        await let_others_run()
        assert work.started == ["a"]
        assert (a.state, a.chunks_done, a.chunks_total) == (RepoState.EMBEDDING, 1, 9)
        assert b.state is c.state is RepoState.QUEUED
        assert [jobs.count_ahead(job) for job in (a, b, c)] == [0, 1, 2]

        work.may_finish["a"].set()
        await let_others_run()
        assert work.started == ["a", "b"]
        assert a.state is RepoState.READY
        assert [jobs.count_ahead(job) for job in (b, c)] == [0, 1]
        await jobs.stop()

    asyncio.run(scenario())


def test_the_same_repo_is_not_started_twice():
    async def scenario():
        work = ManualWork()
        jobs = IndexingJobs(prepare, work)
        assert jobs.start(A) is jobs.start(RepoName("OWNER", "A"))
        await let_others_run()
        assert work.started == ["a"]
        await jobs.stop()

    asyncio.run(scenario())


def test_a_problem_does_not_stop_the_next_repo():
    async def scenario():
        async def work(saved, report):
            if saved.repo == A:
                raise RepoTooLarge("Too large.")
            if saved.repo == B:
                raise ValueError("a secret detail")

        jobs = IndexingJobs(prepare, work)
        a, b, c = jobs.start(A), jobs.start(B), jobs.start(C)
        await let_others_run()

        assert a.state is b.state is RepoState.FAILED
        assert (a.error.code, a.error.message) == ("repo_too_large", "Too large.")
        assert b.error.code == "internal_error"
        assert "secret" not in b.error.message
        assert c.state is RepoState.READY
        assert jobs.start(A) is not a  # A failed repo can be tried again

    asyncio.run(scenario())


def test_only_the_newest_finished_jobs_are_remembered(monkeypatch):
    monkeypatch.setattr(jobs_module, "MAX_FINISHED_JOBS", 2)

    async def scenario():
        async def work(saved, report):
            pass

        jobs = IndexingJobs(prepare, work)
        for repo in (A, B, C):
            jobs.start(repo)
            await let_others_run()
        jobs.start(RepoName("owner", "d"))

        assert jobs.find(A) is None
        assert jobs.find(B) and jobs.find(C)

    asyncio.run(scenario())


def test_a_renamed_repo_is_found_by_both_names():
    async def scenario():
        work = ManualWork()

        async def renamed_to_b(repo, is_update, report):
            return saved(B)

        jobs = IndexingJobs(renamed_to_b, work)
        job = jobs.start(A)
        await let_others_run()

        assert job.repo == B
        assert jobs.find(A) is jobs.find(B) is job
        assert jobs.start(B) is job  # Not started a second time
        await jobs.stop()

    asyncio.run(scenario())


def test_a_wrong_name_does_not_wait_for_long_work():
    async def scenario():
        async def prepare_or_fail(repo, is_update, report):
            if repo == B:
                raise RepoNotFound("There is no public repo.")
            return saved(repo)

        work = ManualWork()
        jobs = IndexingJobs(prepare_or_fail, work)
        a, b, c = jobs.start(A), jobs.start(B), jobs.start(C)
        await let_others_run()

        assert a.state is RepoState.EMBEDDING
        assert (b.state, b.error.code) == (RepoState.FAILED, "repo_not_found")
        assert (c.state, jobs.count_ahead(c)) == (RepoState.QUEUED, 1)
        await jobs.stop()

    asyncio.run(scenario())
