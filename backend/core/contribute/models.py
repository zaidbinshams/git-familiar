"""Open issues, and a plan for one of them."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from core.answers.models import Claim, DraftClaim
from core.guide.models import DraftPart, Part


class Issue(BaseModel):
    number: int
    title: str
    labels: list[str]
    comment_count: int
    created_at: datetime
    is_for_beginners: bool = Field(description="It has a label such as good first issue")


class FullIssue(Issue):
    """With what is only needed to write a plan."""

    body: str
    updated_at: datetime


# --- From Gemini. Not trusted until plan.py has checked it. ---


class DraftPlan(BaseModel):
    kind: Literal["change", "question", "unrelated"]
    goal: str
    files: list[DraftPart]
    steps: list[DraftClaim]


# --- For the visitor ---


class Plan(BaseModel):
    """A suggestion, not instructions: nobody from the project has seen it."""

    goal: str = Field(description="What the issue asks for")
    files: list[Part] = Field(description="Files to read, the first one first")
    steps: list[Claim] = Field(description="Where to begin, with the code to look at")
