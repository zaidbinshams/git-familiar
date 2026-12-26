"""Get a guide to a repo, or have it written."""

from fastapi import APIRouter

from app.access import VisitorDep
from app.deps import (
    EmbedderDep,
    GuideLimiterDep,
    GuidesDep,
    StorageDep,
    find_saved,
)
from app.errors import RepoNotIndexed
from app.models import ErrorResponse, RepoGuide
from core.ingest.github import parse_repo_url
from core.providers.base import Embedder
from core.storage import Storage, StoredRepo

router = APIRouter(prefix="/api/repos", tags=["guide"])


@router.get(
    "/{owner}/{name}/guide",
    summary="Get the guide to a repo, if there is one",
    responses={code: {"model": ErrorResponse} for code in (404, 503)},
)
async def get_guide(
    owner: str, name: str, storage: StorageDep, embedder: EmbedderDep, guides: GuidesDep
) -> RepoGuide:
    saved = await _find(owner, name, storage, embedder)
    return RepoGuide(commit=saved.commit, guide=await guides.find(saved))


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
    saved = await _find(owner, name, storage, embedder)
    guide = await guides.find(saved)
    if guide is None and guides.is_writing(saved):
        guide = await guides.write(saved)
    if guide is None:
        limiter.add(visitor)
        try:
            guide = await guides.write(saved)
        except Exception:
            limiter.undo(visitor)
            raise
    return RepoGuide(commit=saved.commit, guide=guide)


async def _find(
    owner: str, name: str, storage: Storage, embedder: Embedder
) -> StoredRepo:
    saved = await find_saved(parse_repo_url(f"{owner}/{name}"), storage, embedder)
    if saved is None:
        raise RepoNotIndexed()
    return saved
