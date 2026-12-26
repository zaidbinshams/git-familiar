"""Ask a question about a repo."""

from fastapi import APIRouter

from app.access import VisitorDep
from app.deps import (
    AnswererDep,
    EmbedderDep,
    IndexesDep,
    QuestionLimiterDep,
    StorageDep,
    find_saved,
)
from app.errors import RepoNotIndexed, RepoNotReady
from app.models import ErrorResponse, QuestionRequest, RepoAnswer
from core.ingest.github import parse_repo_url
from core.providers.base import ProviderError

router = APIRouter(prefix="/api/repos", tags=["questions"])


@router.post(
    "/{owner}/{name}/questions",
    summary="Ask a question about an indexed repo",
    responses={code: {"model": ErrorResponse} for code in (404, 409, 429, 503)},
)
async def ask(
    owner: str,
    name: str,
    body: QuestionRequest,
    storage: StorageDep,
    embedder: EmbedderDep,
    indexes: IndexesDep,
    answerer: AnswererDep,
    limiter: QuestionLimiterDep,
    visitor: VisitorDep,
) -> RepoAnswer:
    """Every claim comes with the file and lines it is based on.

    If the code doesn't answer the question, `status` says so and there are no claims.
    Each question stands alone: earlier ones are not remembered.
    """
    saved = await find_saved(parse_repo_url(f"{owner}/{name}"), storage, embedder)
    if saved is None:
        raise RepoNotIndexed()
    if not saved.is_ready:
        raise RepoNotReady()
    index = await indexes.get(saved)

    limiter.add(visitor)
    try:
        answer = await answerer.answer(body.question, index)
    except ProviderError:
        limiter.undo(visitor)
        raise
    return RepoAnswer(commit=saved.commit, **answer.model_dump())
