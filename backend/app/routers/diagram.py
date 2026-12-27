"""Get a diagram of a repo's architecture, or have it drawn."""

from fastapi import APIRouter

from app.access import VisitorDep
from app.deps import (
    DiagramLimiterDep,
    DiagramsDep,
    EmbedderDep,
    StorageDep,
    find_downloaded,
)
from app.models import ErrorResponse, RepoDiagram
from app.written import find_or_write

router = APIRouter(prefix="/api/repos", tags=["diagram"])


@router.get(
    "/{owner}/{name}/diagram",
    summary="Get the diagram of a repo, if there is one",
    responses={code: {"model": ErrorResponse} for code in (404, 503)},
)
async def get_diagram(
    owner: str,
    name: str,
    storage: StorageDep,
    embedder: EmbedderDep,
    diagrams: DiagramsDep,
) -> RepoDiagram:
    saved = await find_downloaded(owner, name, storage, embedder)
    found = await diagrams.find(saved)
    return RepoDiagram(
        commit=saved.commit,
        is_drawn=found is not None,
        diagram=found.value if found else None,
    )


@router.post(
    "/{owner}/{name}/diagram",
    summary="Draw the architecture of a repo",
    responses={code: {"model": ErrorResponse} for code in (404, 429, 502, 503)},
)
async def draw(
    owner: str,
    name: str,
    storage: StorageDep,
    embedder: EmbedderDep,
    diagrams: DiagramsDep,
    limiter: DiagramLimiterDep,
    visitor: VisitorDep,
) -> RepoDiagram:
    """The main parts of a repo, and which of them use each other.

    AI groups the files and names the arrows. Every arrow is backed by a line in which one
    part uses the other. Takes up to a minute, and happens once per version of a repo.
    """
    saved = await find_downloaded(owner, name, storage, embedder)
    diagram = await find_or_write(diagrams, saved, limiter, visitor)
    return RepoDiagram(commit=saved.commit, is_drawn=True, diagram=diagram)
