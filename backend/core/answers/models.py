"""What Gemini returns, and what the visitor gets after it has been checked."""

from typing import Literal

from pydantic import BaseModel

# --- From Gemini. Not trusted until checker.py has looked at it. ---
# These notes are comments and not docstrings, because docstrings would be sent along.


class DraftCitation(BaseModel):
    passage: int
    start_line: int
    end_line: int


class DraftClaim(BaseModel):
    text: str
    citations: list[DraftCitation]


class DraftAnswer(BaseModel):
    found: bool
    claims: list[DraftClaim]


class NewSearch(BaseModel):
    search_text: str


# --- For the visitor ---


class Citation(BaseModel):
    path: str
    start_line: int
    end_line: int


class Claim(BaseModel):
    """One statement, with the code that it is based on."""

    text: str
    citations: list[Citation]


class Answer(BaseModel):
    """`not_verified` means there was an answer, but none of it passed the checks."""

    status: Literal["answered", "not_found", "not_verified"]
    claims: list[Claim] = []
    searched: list[Citation] = []  # The closest code, best first
