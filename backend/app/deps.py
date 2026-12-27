"""What the routes share. Everything is created once, when the server starts."""

import asyncio
from typing import Annotated

from fastapi import Depends, Request

from app.cache import RepoCache
from app.contributions import Contributions
from app.errors import RepoNotIndexed
from app.written import Written
from app.jobs import IndexingJobs
from app.rate_limit import RateLimiter
from core.answers.loop import Answerer
from core.diagram.models import Diagram
from core.guide.models import Guide
from core.ingest.github import RepoName, parse_repo_url
from core.overview.models import Overview
from core.providers.base import Embedder
from core.search import ChunkIndex
from core.storage import Storage, StoredRepo


def get_storage(request: Request) -> Storage:
    return request.app.state.storage


def get_embedder(request: Request) -> Embedder:
    return request.app.state.embedder


def get_jobs(request: Request) -> IndexingJobs:
    return request.app.state.jobs


def get_indexes(request: Request) -> RepoCache[ChunkIndex]:
    return request.app.state.indexes


def get_overviews(request: Request) -> RepoCache[Overview]:
    return request.app.state.overviews


def get_answerer(request: Request) -> Answerer:
    return request.app.state.answerer


def get_guides(request: Request) -> Written[Guide]:
    return request.app.state.guides


def get_diagrams(request: Request) -> Written[Diagram | None]:
    return request.app.state.diagrams


def get_contributions(request: Request) -> Contributions:
    return request.app.state.contributions


def get_guide_limiter(request: Request) -> RateLimiter:
    return request.app.state.guide_limiter


def get_diagram_limiter(request: Request) -> RateLimiter:
    return request.app.state.diagram_limiter


def get_repo_limiter(request: Request) -> RateLimiter:
    return request.app.state.repo_limiter


def get_question_limiter(request: Request) -> RateLimiter:
    return request.app.state.question_limiter


StorageDep = Annotated[Storage, Depends(get_storage)]
EmbedderDep = Annotated[Embedder, Depends(get_embedder)]
JobsDep = Annotated[IndexingJobs, Depends(get_jobs)]
IndexesDep = Annotated[RepoCache[ChunkIndex], Depends(get_indexes)]
OverviewsDep = Annotated[RepoCache[Overview], Depends(get_overviews)]
GuidesDep = Annotated[Written[Guide], Depends(get_guides)]
DiagramsDep = Annotated[Written[Diagram | None], Depends(get_diagrams)]
DiagramLimiterDep = Annotated[RateLimiter, Depends(get_diagram_limiter)]
ContributionsDep = Annotated[Contributions, Depends(get_contributions)]
GuideLimiterDep = Annotated[RateLimiter, Depends(get_guide_limiter)]
AnswererDep = Annotated[Answerer, Depends(get_answerer)]
RepoLimiterDep = Annotated[RateLimiter, Depends(get_repo_limiter)]
QuestionLimiterDep = Annotated[RateLimiter, Depends(get_question_limiter)]


async def find_saved(
    repo: RepoName, storage: Storage, embedder: Embedder
) -> StoredRepo | None:
    return await asyncio.to_thread(storage.find_repo, repo, embedder.model)


async def find_downloaded(
    owner: str, name: str, storage: Storage, embedder: Embedder
) -> StoredRepo:
    """The repo may still be read. Its files are there."""
    saved = await find_saved(parse_repo_url(f"{owner}/{name}"), storage, embedder)
    if saved is None:
        raise RepoNotIndexed()
    return saved
