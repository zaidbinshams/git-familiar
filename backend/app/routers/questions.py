"""Ask a question about a repo."""

from fastapi import APIRouter

from app.deps import AnswererDep, EmbedderDep, IndexesDep, StorageDep, find_saved
from app.errors import RepoNotIndexed, RepoNotReady
from app.models import ErrorResponse, QuestionRequest
from core.answers.models import Answer
from core.ingest.github import parse_repo_url

router = APIRouter(prefix="/api/repos", tags=["questions"])


@router.post(
    "/{owner}/{name}/questions",
    summary="Ask a question about an indexed repo",
    responses={code: {"model": ErrorResponse} for code in (404, 409, 503)},
)
async def ask(
    owner: str,
    name: str,
    body: QuestionRequest,
    storage: StorageDep,
    embedder: EmbedderDep,
    indexes: IndexesDep,
    answerer: AnswererDep,
) -> Answer:
    """Every claim comes with the file and lines it is based on.

    If the code doesn't answer the question, `status` says so and there are no claims.
    Each question stands alone: earlier ones are not remembered.
    """
    saved = await find_saved(parse_repo_url(f"{owner}/{name}"), storage, embedder)
    if saved is None:
        raise RepoNotIndexed()
    if not saved.is_ready:
        raise RepoNotReady()
    return await answerer.answer(body.question, await indexes.get(saved))
