"""Index a repo and follow its progress."""

from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Response

from app.access import VisitorDep
from app.config import settings
from app.deps import EmbedderDep, JobsDep, RepoLimiterDep, StorageDep, find_saved
from app.errors import RepoNotIndexed
from app.jobs import IndexingJobs, Job
from app.models import (
    ErrorResponse,
    IndexRequest,
    RepoState,
    RepoStatus,
    SavedRepoDetails,
)
from core.ingest.github import parse_repo_url
from core.storage import StoredRepo

router = APIRouter(prefix="/api/repos", tags=["repos"])


@router.post(
    "",
    summary="Index a repo",
    responses={
        202: {"model": RepoStatus, "description": "Indexing has started"},
        400: {"model": ErrorResponse},
        429: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
    },
)
async def start_indexing(
    body: IndexRequest,
    response: Response,
    storage: StorageDep,
    embedder: EmbedderDep,
    jobs: JobsDep,
    limiter: RepoLimiterDep,
    visitor: VisitorDep,
) -> RepoStatus:
    """Returns at once. Indexing takes minutes, so ask for the status until it is ready.

    Safe to call again: a finished repo is reused, a running one isn't started twice,
    and an interrupted one goes on where it stopped.
    """
    repo = parse_repo_url(body.url)
    saved = await find_saved(repo, storage, embedder)
    is_ready = saved is not None and saved.is_ready
    job = jobs.find(repo)
    if is_ready and not (body.update and _can_update(saved)):
        return _saved_status(saved, job)

    if not (job and job.is_active):
        limiter.add(visitor)
        job = jobs.start(repo, is_update=is_ready)
    response.status_code = 202
    return _saved_status(saved, job) if is_ready else _job_status(job, jobs)


@router.get(
    "/{owner}/{name}",
    summary="Get the status of a repo",
    responses={404: {"model": ErrorResponse}, 503: {"model": ErrorResponse}},
)
async def get_status(
    owner: str, name: str, storage: StorageDep, embedder: EmbedderDep, jobs: JobsDep
) -> RepoStatus:
    repo = parse_repo_url(f"{owner}/{name}")
    job = jobs.find(repo)
    if job and job.is_active and not job.is_update:
        return _job_status(job, jobs)

    # A finished job knows the new name of a renamed repo.
    saved = await find_saved(job.repo if job else repo, storage, embedder)
    if saved and saved.is_ready:
        return _saved_status(saved, job)
    if job and (job.is_active or job.error):
        return _job_status(job, jobs)
    if saved:
        return _saved_status(saved)
    raise RepoNotIndexed()


def _can_update(saved: StoredRepo) -> bool:
    age = datetime.now(UTC) - saved.downloaded_at
    return age >= timedelta(hours=settings.update_after_hours)


def _job_status(job: Job, jobs: IndexingJobs) -> RepoStatus:
    return RepoStatus(
        owner=job.repo.owner,
        name=job.repo.name,
        state=job.state,
        repos_ahead=jobs.count_ahead(job),
        chunks_done=job.chunks_done,
        chunks_total=job.chunks_total,
        error=job.error,
    )


def _saved_status(saved: StoredRepo, job: Job | None = None) -> RepoStatus:
    """`job` is the last work on this repo, if there was any since the server started."""
    return RepoStatus(
        owner=saved.repo.owner,
        name=saved.repo.name,
        state=RepoState.READY if saved.is_ready else RepoState.INTERRUPTED,
        chunks_done=saved.embedded_count,
        chunks_total=saved.chunk_count,
        is_updating=job is not None and job.is_active,
        error=job.error if job else None,
        details=SavedRepoDetails(
            commit=saved.commit,
            downloaded_at=saved.downloaded_at,
            file_count=saved.file_count,
            skipped=saved.skipped,
            can_update=_can_update(saved),
        ),
    )
