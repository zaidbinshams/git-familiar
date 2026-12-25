"""Decides in plain code which parts of an answer may be shown.

Gemini is told not to make things up, but that is only a request. These rules are not:

1. Every claim needs a citation of lines that Gemini was really given.
2. Every name in `backticks` must appear in the code that Gemini was given.

This can't tell whether the cited lines really prove a claim. How often they do is
measured in the evaluation.
"""

import re

from core.answers.models import Citation, Claim, DraftAnswer, DraftCitation
from core.chunking import Chunk

NAME_IN_TEXT = re.compile(r"`([^`]+)`")


def check_claims(draft: DraftAnswer, passages: list[Chunk]) -> list[Claim]:
    """Return the claims that pass. Citations that don't pass are removed."""
    known_words = _words(" ".join(f"{p.path} {p.text}" for p in passages))
    claims = []

    for claim in draft.claims:
        text = claim.text.strip()
        citations = []
        for draft_citation in claim.citations:
            citation = _check_citation(draft_citation, passages)
            if citation and citation not in citations:
                citations.append(citation)
        if text and citations and _names_exist(text, known_words):
            claims.append(Claim(text=text, citations=citations))

    return claims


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


def _names_exist(text: str, known_words: set[str]) -> bool:
    """Compare word by word, so that `Limiter.add()` is fine if both parts exist."""
    return all(_words(name) <= known_words for name in NAME_IN_TEXT.findall(text))


def _words(text: str) -> set[str]:
    return set(re.findall(r"\w+", text.lower()))
