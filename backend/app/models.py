"""The shape of the API's requests and answers."""

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field

from core.answers.models import Answer
from core.contribute.models import Issue, Plan
from core.diagram.models import Diagram
from core.guide.models import Guide
from core.overview.models import Overview


class ErrorResponse(BaseModel):
    code: str  # For the website, such as "repo_not_found"
    message: str  # For the visitor


class RepoState(StrEnum):
    QUEUED = "queued"  # Another repo is being indexed
    DOWNLOADING = "downloading"
    EMBEDDING = "embedding"
    READY = "ready"
    INTERRUPTED = "interrupted"  # The server restarted. Send the repo again to go on.
    FAILED = "failed"  # See `error`


class IndexRequest(BaseModel):
    url: str = Field(max_length=500, examples=["https://github.com/pallets/flask"])
    update: bool = Field(
        False,
        description="Look for new code in a repo that is ready. Only does something once"
        " `can_update` is true.",
    )


class QuestionRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    question: str = Field(
        min_length=3, max_length=500, examples=["Where does login happen?"]
    )


class RepoAnswer(Answer):
    commit: str = Field(description="The version of the repo that the answer is about")


class RepoOverview(Overview):
    commit: str = Field(description="The version of the repo that the overview is about")


class RepoGuide(BaseModel):
    commit: str = Field(description="The version of the repo that the guide is about")
    guide: Guide | None = Field(description="Empty until someone asks for it")


class RepoDiagram(BaseModel):
    commit: str = Field(description="The version of the repo that the diagram is about")
    is_drawn: bool = Field(description="False until someone asks for it")
    diagram: Diagram | None = Field(
        description="Empty if `is_drawn` is false, or if the repo is too small for one"
    )


class RepoIssues(BaseModel):
    issues: list[Issue]


class IssuePlan(BaseModel):
    commit: str = Field(description="The version of the repo that the plan is about")
    plan: Plan | None = Field(
        description="Empty if the issue is a question or not about this code"
    )


class FileResponse(BaseModel):
    path: str
    language: str
    text: str = Field(description='Lines end with "\\n", and count from 1')


class SavedRepoDetails(BaseModel):
    commit: str
    downloaded_at: datetime
    file_count: int
    skipped: dict[str, int] = Field(description="Reason -> number of files")
    can_update: bool = Field(description="It is old enough to look for new code")


class RepoStatus(BaseModel):
    owner: str = Field(description="As GitHub spells it, once the repo is downloaded")
    name: str
    state: RepoState
    repos_ahead: int = Field(0, description="How many repos are indexed before this one")
    chunks_done: int = 0
    chunks_total: int = 0
    is_updating: bool = Field(
        False, description="Newer code is being read. This version stays usable meanwhile."
    )
    error: ErrorResponse | None = Field(
        None, description="If the repo is ready, the last update failed"
    )
    details: SavedRepoDetails | None = Field(
        None, description="Only when the repo is ready or interrupted"
    )
