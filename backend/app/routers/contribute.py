"""Help with a first contribution: open issues, and where to begin with one of them."""

from fastapi import APIRouter

from app.access import VisitorDep
from app.deps import (
    ContributionsDep,
    EmbedderDep,
    QuestionLimiterDep,
    StorageDep,
    find_saved,
)
from app.errors import RepoNotIndexed, RepoNotReady
from app.models import ErrorResponse, IssuePlan, RepoIssues
from core.contribute.models import Issue
from core.ingest.github import parse_repo_url

router = APIRouter(prefix="/api/repos", tags=["contribute"])


@router.get(
    "/{owner}/{name}/issues",
    summary="Find open issues for a first contribution",
    responses={code: {"model": ErrorResponse} for code in (404, 502, 503)},
)
async def get_issues(
    owner: str,
    name: str,
    storage: StorageDep,
    embedder: EmbedderDep,
    contributions: ContributionsDep,
) -> RepoIssues:
    """A few issues that nobody is assigned to, those for beginners first."""
    saved = await find_saved(parse_repo_url(f"{owner}/{name}"), storage, embedder)
    if saved is None:
        raise RepoNotIndexed()
    issues = await contributions.issues(saved.repo)
    return RepoIssues(issues=[Issue(**issue.model_dump()) for issue in issues])


@router.post(
    "/{owner}/{name}/issues/{number}/plan",
    summary="Suggest where to begin with an issue",
    responses={code: {"model": ErrorResponse} for code in (404, 409, 429, 502, 503)},
)
async def plan_issue(
    owner: str,
    name: str,
    number: int,
    storage: StorageDep,
    embedder: EmbedderDep,
    contributions: ContributionsDep,
    limiter: QuestionLimiterDep,
    visitor: VisitorDep,
) -> IssuePlan:
    """Files to read and first steps, each with the lines they are about.

    This is a suggestion by AI that nobody from the project has checked. `plan` is empty
    if the issue is a question, or if the code has nothing to do with it. A new plan counts
    as a question for the limit per visitor.
    """
    saved = await find_saved(parse_repo_url(f"{owner}/{name}"), storage, embedder)
    if saved is None:
        raise RepoNotIndexed()
    if not saved.is_ready:
        raise RepoNotReady()

    is_new = not await contributions.has_plan(saved, number)
    if is_new:
        limiter.add(visitor)
    try:
        plan = await contributions.plan(saved, number)
    except Exception:
        if is_new:
            limiter.undo(visitor)
        raise
    return IssuePlan(commit=saved.commit, plan=plan)
