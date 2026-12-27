"""Get a guide to a repo, or have it written."""

from fastapi import APIRouter

from app.access import VisitorDep
from app.deps import (
    EmbedderDep,
    GuideLimiterDep,
    GuidesDep,
    StorageDep,
    find_downloaded,
)
from app.models import ErrorResponse, RepoGuide
from app.written import find_or_write

router = APIRouter(prefix="/api/repos", tags=["guide"])


@router.get(
    "/{owner}/{name}/guide",
    summary="Get the guide to a repo, if there is one",
    responses={code: {"model": ErrorResponse} for code in (404, 503)},
)
async def get_guide(
    owner: str, name: str, storage: StorageDep, embedder: EmbedderDep, guides: GuidesDep
) -> RepoGuide:
    saved = await find_downloaded(owner, name, storage, embedder)
    found = await guides.find(saved)
    return RepoGuide(commit=saved.commit, guide=found.value if found else None)


@router.post(
    "/{owner}/{name}/guide",
    summary="Write a guide to a repo",
    responses={code: {"model": ErrorResponse} for code in (404, 429, 502, 503)},
)
async def write_guide(
    owner: str,
    name: str,
    storage: StorageDep,
    embedder: EmbedderDep,
    guides: GuidesDep,
    limiter: GuideLimiterDep,
    visitor: VisitorDep,
) -> RepoGuide:
    """What the project does, how it fits together, and what to read first.

    Every claim comes with the file and lines it is based on. Takes up to a minute. A guide
    is only written once per version of a repo, so asking again returns the same one.
    """
    saved = await find_downloaded(owner, name, storage, embedder)
    guide = await find_or_write(guides, saved, limiter, visitor)
    return RepoGuide(commit=saved.commit, guide=guide)
