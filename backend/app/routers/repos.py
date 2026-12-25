"""Index a repo and follow its progress."""

import asyncio
from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response

from app.errors import RepoNotIndexed
from app.jobs import IndexingJobs, Job
from app.models import (
    ErrorResponse,
    IndexRequest,
    RepoState,
    RepoStatus,
    SavedRepoDetails,
)
from core.ingest.github import RepoName, parse_repo_url
from core.providers.base import Embedder
from core.storage import Storage, StoredRepo

router = APIRouter(prefix="/api/repos", tags=["repos"])


# Created once, when the server starts (see main.py).
def get_storage(request: Request) -> Storage:
    return request.app.state.storage


def get_embedder(request: Request) -> Embedder:
    return request.app.state.embedder


def get_jobs(request: Request) -> IndexingJobs:
    return request.app.state.jobs


StorageDep = Annotated[Storage, Depends(get_storage)]
EmbedderDep = Annotated[Embedder, Depends(get_embedder)]
JobsDep = Annotated[IndexingJobs, Depends(get_jobs)]


@router.post(
    "",
    summary="Index a repo",
    responses={
        202: {"model": RepoStatus, "description": "Indexing has started"},
        400: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
    },
)
async def start_indexing(
    body: IndexRequest,
    response: Response,
    storage: StorageDep,
    embedder: EmbedderDep,
    jobs: JobsDep,
) -> RepoStatus:
    """Returns at once. Indexing takes minutes, so ask for the status until it is ready.

    Safe to call again: a finished repo is reused, a running one isn't started twice,
    and an interrupted one goes on where it stopped.
    """
    repo = parse_repo_url(body.url)
    saved = await _find_saved(repo, storage, embedder)
    if saved and saved.is_ready:
        return _saved_status(saved)
    response.status_code = 202
    return _job_status(jobs.start(repo), jobs)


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
    if job and job.is_active:
        return _job_status(job, jobs)

    # A finished job knows the new name of a renamed repo.
    saved = await _find_saved(job.repo if job else repo, storage, embedder)
    if saved and saved.is_ready:
        return _saved_status(saved)
    if job and job.error:
        return _job_status(job, jobs)
    if saved:
        return _saved_status(saved)
    raise RepoNotIndexed()


async def _find_saved(
    repo: RepoName, storage: Storage, embedder: Embedder
) -> StoredRepo | None:
    """Leaves out repos that were indexed with another model, which can't be searched."""
    saved = await asyncio.to_thread(storage.find_repo, repo)
    return saved if saved and saved.embedding_model == embedder.model else None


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


def _saved_status(saved: StoredRepo) -> RepoStatus:
    return RepoStatus(
        owner=saved.repo.owner,
        name=saved.repo.name,
        state=RepoState.READY if saved.is_ready else RepoState.INTERRUPTED,
        chunks_done=saved.embedded_count,
        chunks_total=saved.chunk_count,
        details=SavedRepoDetails(
            commit=saved.commit,
            downloaded_at=saved.created_at,
            file_count=saved.file_count,
            skipped=saved.skipped,
        ),
    )
