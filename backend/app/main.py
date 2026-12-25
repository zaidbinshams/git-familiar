"""FastAPI entry point: creates the app and everything it needs."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from app.config import settings
from app.errors import add_error_handlers
from app.indexes import IndexCache
from app.jobs import IndexingJobs
from app.providers import create_chat, create_embedder
from app.routers import files, questions, repos
from app.storage import open_storage
from core.answers.loop import Answerer
from core.indexing import index_repo


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Runs when the server starts, and after the `yield` when it stops."""
    storage = open_storage(settings)
    # Shared by everyone, because it keeps track of Gemini's limits.
    embedder = create_embedder(settings)
    jobs = IndexingJobs(
        lambda repo, report: index_repo(repo, storage, embedder, report)
    )
    app.state.storage = storage
    app.state.embedder = embedder
    app.state.jobs = jobs
    app.state.indexes = IndexCache(storage)
    app.state.answerer = Answerer(embedder, create_chat(settings))
    yield
    await jobs.stop()


app = FastAPI(
    title="Git Familiar API",
    description="Onboarding maps and cited answers for public GitHub repos.",
    version="0.1.0",
    lifespan=lifespan,
)

# Browsers block calls between different origins unless the API allows them.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)

add_error_handlers(app)
app.include_router(repos.router)
app.include_router(questions.router)
app.include_router(files.router)


class Health(BaseModel):
    status: Literal["ok"] = "ok"


@app.get("/api/health", summary="Check that the API is running")
def health() -> Health:
    return Health()
