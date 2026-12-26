import asyncio

import numpy as np
import pytest

from core import indexing
from core.indexing import Progress, Step, embed_repo, index_repo, prepare_repo
from core.ingest.errors import RepoNotFound
from core.ingest.github import RepoName
from core.providers.base import DailyQuotaReached, ProviderBusy
from core.settings import Limits
from core.storage import Storage
from tests.fakes import FakeEmbedder, FakeGitHub

REPO = RepoName("new", "name")
OLD_NAME = RepoName("old", "name")


@pytest.fixture
def github(monkeypatch) -> FakeGitHub:
    github = FakeGitHub()
    monkeypatch.setattr(indexing, "download_repo", github.download_repo)
    return github


@pytest.fixture
def storage(tmp_path) -> Storage:
    return Storage.local(tmp_path / "test.db")


def run(storage, embedder, repo: RepoName = REPO) -> list[Progress]:
    """Index the repo and return everything that was reported."""
    reports: list[Progress] = []
    asyncio.run(index_repo(repo, storage, embedder, reports.append))
    return reports


def test_reports_each_step_and_makes_the_repo_ready(github, storage):
    reports = run(storage, FakeEmbedder())

    assert reports == [
        Progress(Step.DOWNLOADING, REPO),
        Progress(Step.EMBEDDING, REPO, 0, 5),
        Progress(Step.EMBEDDING, REPO, 2, 5),
        Progress(Step.EMBEDDING, REPO, 4, 5),
        Progress(Step.EMBEDDING, REPO, 5, 5),
    ]
    saved = storage.find_repo(REPO, "fake")
    assert saved.is_ready
    assert saved.embedding_model == "fake"


def test_every_chunk_gets_its_own_vector(github, storage):
    github.files = {"a.py": "\n".join(f"line_{n} = {n}" for n in range(1, 501))}

    run(storage, FakeEmbedder())

    rows = storage.load_vectors(storage.find_repo(REPO, "fake").id)
    assert len(rows) > 3
    for stored, vector in rows:
        assert np.frombuffer(vector, dtype="float32")[0] == stored.chunk.start_line


def test_goes_on_where_it_stopped(github, storage):
    with pytest.raises(ProviderBusy):
        run(storage, FakeEmbedder(fail_at_call=2))
    assert storage.find_repo(REPO, "fake").embedded_count == 2

    embedder = FakeEmbedder()
    reports = run(storage, embedder)

    assert github.downloads == 1  # Not downloaded again
    assert embedder.calls == 2  # Only the missing 3 chunks
    assert reports[0] == Progress(Step.EMBEDDING, REPO, 2, 5)
    assert storage.find_repo(REPO, "fake").is_ready


def test_a_finished_repo_costs_nothing(github, storage):
    run(storage, FakeEmbedder())

    embedder = FakeEmbedder()
    run(storage, embedder)

    assert (github.downloads, embedder.calls) == (1, 0)


def test_an_old_name_does_not_throw_away_finished_work(github, storage):
    run(storage, FakeEmbedder())

    embedder = FakeEmbedder()
    reports = run(storage, embedder, OLD_NAME)

    assert embedder.calls == 0
    assert reports[-1] == Progress(Step.EMBEDDING, REPO, 5, 5)


def test_another_embedding_model_starts_over(github, storage):
    run(storage, FakeEmbedder())

    embedder = FakeEmbedder()
    embedder.model = "another"
    run(storage, embedder)

    assert embedder.calls == 3
    assert storage.find_repo(REPO, "another").is_ready


def update(storage, embedder) -> None:
    async def work():
        saved = await prepare_repo(REPO, storage, embedder, print, is_update=True)
        await embed_repo(saved, storage, embedder, print)

    asyncio.run(work())


def test_an_update_only_embeds_what_changed(github, storage):
    run(storage, FakeEmbedder())
    github.files["1.py"] = "value = 100"
    github.commit = "b" * 40

    embedder = FakeEmbedder()
    update(storage, embedder)

    saved = storage.find_repo(REPO, "fake")
    assert (saved.commit, saved.is_ready) == ("b" * 40, True)
    assert embedder.calls == 1
    assert storage.count_embedded_today() == 6  # 5 at first, then the changed one


def test_an_update_without_new_code_only_changes_the_date(github, storage):
    run(storage, FakeEmbedder())
    before = storage.find_repo(REPO, "fake")

    embedder = FakeEmbedder()
    update(storage, embedder)

    after = storage.find_repo(REPO, "fake")
    assert (after.id, embedder.calls, github.downloads) == (before.id, 0, 2)
    assert after.downloaded_at > before.downloaded_at


def test_an_interrupted_update_goes_on_and_the_old_version_stays(github, storage):
    run(storage, FakeEmbedder())
    github.files = {f"{n}.py": f"new = {n}" for n in range(5)}
    github.commit = "b" * 40
    with pytest.raises(ProviderBusy):
        update(storage, FakeEmbedder(fail_at_call=2))
    assert storage.find_repo(REPO, "fake").commit == "a" * 40

    embedder = FakeEmbedder()
    update(storage, embedder)

    assert (github.downloads, embedder.calls) == (2, 2)
    assert storage.find_repo(REPO, "fake").commit == "b" * 40


def test_a_repo_that_is_no_longer_public_is_deleted(github, storage, monkeypatch):
    run(storage, FakeEmbedder())

    async def not_found(*_):
        raise RepoNotFound("There is no public repo.")

    monkeypatch.setattr(indexing, "download_repo", not_found)
    with pytest.raises(RepoNotFound):
        update(storage, FakeEmbedder())

    assert storage.find_repo(REPO, "fake") is None


def test_the_daily_budget_leaves_quota_for_questions(github, storage):
    limits = Limits(max_chunks_per_day=4)

    with pytest.raises(DailyQuotaReached, match="carry on tomorrow"):
        asyncio.run(index_repo(REPO, storage, FakeEmbedder(), print, limits))

    assert storage.find_repo(REPO, "fake").embedded_count == 4
