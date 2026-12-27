"""What Gemini returns for a diagram, and what the visitor gets after it was checked."""

from pydantic import BaseModel, Field

from core.answers.models import Citation, DraftCitation

# --- From Gemini. Not trusted until write.py has checked it. ---


class DraftBox(BaseModel):
    name: str
    paths: list[str]
    text: str
    citations: list[DraftCitation]


class DraftArrow(BaseModel):
    start: str
    end: str
    text: str
    links: list[int]
    citations: list[DraftCitation]


class DraftDiagram(BaseModel):
    boxes: list[DraftBox]
    arrows: list[DraftArrow]


# --- For the visitor ---


class Box(BaseModel):
    name: str
    paths: list[str] = Field(
        description="Files and folders. Empty for a service outside the repo"
    )
    text: str
    citations: list[Citation]


class Arrow(BaseModel):
    """`start` calls or uses `end`. Both are names of boxes."""

    start: str
    end: str
    text: str
    citations: list[Citation]


# Raise this when the rules for arrows change. Older diagrams are then drawn again.
RULES = 2


class Diagram(BaseModel):
    rules: int = Field(1, description="The version of the rules for arrows")
    boxes: list[Box]
    arrows: list[Arrow]
