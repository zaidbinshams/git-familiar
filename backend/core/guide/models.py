"""What Gemini returns for a guide, and what the visitor gets after it has been checked."""

from pydantic import BaseModel, Field

from core.answers.models import Citation, Claim, DraftCitation, DraftClaim

# --- From Gemini. Not trusted until write.py has checked it. ---
# These notes are comments and not docstrings, because docstrings would be sent along.


class DraftPart(BaseModel):
    path: str
    text: str
    citations: list[DraftCitation]


class DraftGuide(BaseModel):
    summary: list[DraftClaim]
    architecture: list[DraftClaim]
    key_parts: list[DraftPart]
    reading_order: list[DraftPart]


# --- For the visitor ---


class Part(BaseModel):
    """A file or folder, and what there is to know about it."""

    path: str
    text: str
    citations: list[Citation]


class Guide(BaseModel):
    summary: list[Claim] = Field(description="What the project does")
    architecture: list[Claim] = Field(description="How it fits together")
    key_parts: list[Part] = Field(description="Files and folders")
    reading_order: list[Part] = Field(description="Files, the first one to read first")
