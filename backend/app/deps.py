"""What the routes share. Everything is created once, when the server starts."""

import asyncio
from typing import Annotated

from fastapi import Depends, Request

from app.indexes import IndexCache
from app.jobs import IndexingJobs
from core.answers.loop import Answerer
from core.ingest.github import RepoName
from core.providers.base import Embedder
from core.storage import Storage, StoredRepo


def get_storage(request: Request) -> Storage:
    return request.app.state.storage


def get_embedder(request: Request) -> Embedder:
    return request.app.state.embedder


def get_jobs(request: Request) -> IndexingJobs:
    return request.app.state.jobs


def get_indexes(request: Request) -> IndexCache:
    return request.app.state.indexes


def get_answerer(request: Request) -> Answerer:
    return request.app.state.answerer


StorageDep = Annotated[Storage, Depends(get_storage)]
EmbedderDep = Annotated[Embedder, Depends(get_embedder)]
JobsDep = Annotated[IndexingJobs, Depends(get_jobs)]
IndexesDep = Annotated[IndexCache, Depends(get_indexes)]
AnswererDep = Annotated[Answerer, Depends(get_answerer)]


async def find_saved(
    repo: RepoName, storage: Storage, embedder: Embedder
) -> StoredRepo | None:
    """Leaves out repos that were indexed with another model, which can't be searched."""
    saved = await asyncio.to_thread(storage.find_repo, repo)
    return saved if saved and saved.embedding_model == embedder.model else None
