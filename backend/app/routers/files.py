"""Show a file of a repo, so that visitors can check what an answer cites."""

import asyncio

from fastapi import APIRouter, Query

from app.deps import EmbedderDep, StorageDep, find_saved
from app.errors import FileNotRead, RepoNotIndexed
from app.models import ErrorResponse, FileResponse
from core.ingest.github import parse_repo_url
from core.languages import language_of

router = APIRouter(prefix="/api/repos", tags=["files"])


@router.get(
    "/{owner}/{name}/file",
    summary="Get a file, as it was when the repo was indexed",
    responses={code: {"model": ErrorResponse} for code in (404, 503)},
)
async def get_file(
    owner: str,
    name: str,
    storage: StorageDep,
    embedder: EmbedderDep,
    path: str = Query(max_length=1000, examples=["src/main.py"]),
) -> FileResponse:
    saved = await find_saved(parse_repo_url(f"{owner}/{name}"), storage, embedder)
    if saved is None:
        raise RepoNotIndexed()
    # This looks the path up in the database. It never touches the server's own files.
    text = await asyncio.to_thread(storage.read_file, saved.id, path)
    if text is None:
        raise FileNotRead()
    return FileResponse(path=path, language=language_of(path), text=text)
