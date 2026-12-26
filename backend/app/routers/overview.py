"""Show what a repo is made of, without any AI."""

from fastapi import APIRouter

from app.deps import EmbedderDep, OverviewsDep, StorageDep, find_saved
from app.errors import RepoNotIndexed
from app.models import ErrorResponse, RepoOverview
from core.ingest.github import parse_repo_url

router = APIRouter(prefix="/api/repos", tags=["overview"])


@router.get(
    "/{owner}/{name}/overview",
    summary="Get an overview of a repo",
    responses={code: {"model": ErrorResponse} for code in (404, 409, 503)},
)
async def get_overview(
    owner: str,
    name: str,
    storage: StorageDep,
    embedder: EmbedderDep,
    overviews: OverviewsDep,
) -> RepoOverview:
    """Languages, frameworks, entry points, folders and how to run it.

    Available as soon as the repo is downloaded, so before it is ready for questions.
    """
    saved = await find_saved(parse_repo_url(f"{owner}/{name}"), storage, embedder)
    if saved is None:
        raise RepoNotIndexed()
    overview = await overviews.get(saved)
    return RepoOverview(commit=saved.commit, **overview.model_dump())
