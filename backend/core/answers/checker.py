"""Decides in plain code which parts of an answer may be shown.

Gemini is told not to make things up, but that is only a request. These rules are not:

1. Every claim needs a citation of lines that Gemini was really given.
2. Every name in `backticks` must appear in the code that Gemini was given.

This can't tell whether the cited lines really prove a claim. How often they do is
measured in the evaluation.
"""

import re
from collections.abc import Iterable
from typing import Protocol

from core.answers.models import Citation, Claim, DraftAnswer, DraftCitation
from core.chunking import Chunk

NAME_IN_TEXT = re.compile(r"`([^`]+)`")


class Draft(Protocol):
    """Anything Gemini wrote that has a text and citations."""

    text: str
    citations: list[DraftCitation]


def check_claims(draft: DraftAnswer, passages: list[Chunk]) -> list[Claim]:
    """Return the claims that pass."""
    known_words = words_in(passages)
    checked = [check_claim(claim, passages, known_words) for claim in draft.claims]
    return [claim for claim in checked if claim]


def check_claim(
    draft: Draft, passages: list[Chunk], known_words: set[str]
) -> Claim | None:
    """Return the claim if it passes. Citations that don't pass are removed."""
    text = draft.text.strip()
    citations = []
    for draft_citation in draft.citations:
        citation = _check_citation(draft_citation, passages)
        if citation and citation not in citations:
            citations.append(citation)
    if text and citations and names_exist(text, known_words):
        return Claim(text=text, citations=citations)
    return None


def words_in(passages: Iterable[Chunk], others: Iterable[str] = ()) -> set[str]:
    """Every word that a claim may use as a name. `others` can be paths, for example."""
    return _words(" ".join([*(f"{p.path} {p.text}" for p in passages), *others]))


def _check_citation(citation: DraftCitation, passages: list[Chunk]) -> Citation | None:
    if not 1 <= citation.passage <= len(passages):
        return None
    passage = passages[citation.passage - 1]
    is_inside = (
        passage.start_line <= citation.start_line <= citation.end_line <= passage.end_line
    )
    if not is_inside:
        return None
    return Citation(
        path=passage.path, start_line=citation.start_line, end_line=citation.end_line
    )


def names_exist(text: str, known_words: set[str]) -> bool:
    """Compare word by word, so that `Limiter.add()` is fine if both parts exist."""
    return all(_words(name) <= known_words for name in NAME_IN_TEXT.findall(text))


def _words(text: str) -> set[str]:
    return set(re.findall(r"\w+", text.lower()))
