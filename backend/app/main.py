"""FastAPI entry point: creates the app and everything it needs."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from app.access import require_proxy_secret
from app.config import settings
from app.contributions import Contributions
from app.errors import add_error_handlers
from app.cache import RepoCache
from app.jobs import IndexingJobs
from app.providers import create_chat, create_embedder
from app.rate_limit import RateLimiter
from app.routers import contribute, diagram, files, guide, overview, questions, repos
from app.storage import open_storage
from app.written import Written
from core.answers.loop import Answerer
from core.diagram.models import RULES, Diagram
from core.diagram.write import draw_diagram
from core.guide.models import Guide
from core.guide.write import write_guide
from core.indexing import embed_repo, prepare_repo
from core.overview.build import build_overview
from core.search import ChunkIndex
from core.settings import Limits


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Runs when the server starts, and after the `yield` when it stops."""
    storage = open_storage(settings)
    # Shared by everyone, because it keeps track of Gemini's limits.
    embedder = create_embedder(settings)
    limits = Limits(max_chunks_per_day=settings.max_chunks_per_day)
    jobs = IndexingJobs(
        prepare=lambda repo, is_update, report: prepare_repo(
            repo, storage, embedder, report, is_update, limits
        ),
        embed=lambda saved, report: embed_repo(saved, storage, embedder, report, limits),
    )
    app.state.storage = storage
    app.state.embedder = embedder
    app.state.jobs = jobs
    # One index needs about 8 MB at most, and an overview far less.
    app.state.indexes = RepoCache(storage.load_vectors, ChunkIndex, size=10)
    app.state.overviews = RepoCache(storage.read_files, build_overview, size=50)
    chat = create_chat(settings)
    app.state.answerer = Answerer(embedder, chat)
    app.state.guides = Written[Guide](
        Guide, storage, storage.read_guide, storage.save_guide, write_guide, chat
    )
    app.state.diagrams = Written[Diagram | None](
        Diagram | None,
        storage,
        storage.read_diagram,
        storage.save_diagram,
        draw_diagram,
        chat,
        is_current=lambda diagram: diagram is None or diagram.rules == RULES,
    )
    app.state.contributions = Contributions(
        app.state.indexes, embedder, chat, settings.github_token.get_secret_value()
    )
    app.state.repo_limiter = RateLimiter(settings.new_repos_per_hour, "new repos")
    app.state.guide_limiter = RateLimiter(settings.guides_per_hour, "new guides")
    app.state.diagram_limiter = RateLimiter(settings.diagrams_per_hour, "new diagrams")
    app.state.question_limiter = RateLimiter(settings.questions_per_hour, "questions")
    yield
    await jobs.stop()


app = FastAPI(
    title="Git Familiar API",
    description="Onboarding maps and cited answers for public GitHub repos.",
    version="0.1.0",
    lifespan=lifespan,
)

require_proxy_secret(app)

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
app.include_router(overview.router)
app.include_router(guide.router)
app.include_router(diagram.router)
app.include_router(contribute.router)


class Health(BaseModel):
    status: Literal["ok"] = "ok"


@app.get("/api/health", summary="Check that the API is running")
def health() -> Health:
    return Health()
