"""Writes a guide to a repo.

    choose passages -> write -> check -> done
                         ^        |
                         +--------+   once more, if a part is empty

Gemini only writes. Which files it sees, and what may be shown, is decided by plain code.
"""

import asyncio
import logging

from core.answers.checker import check_claim, words_in
from core.answers.models import Claim, DraftClaim
from core.chunking import Chunk
from core.guide.models import DraftGuide, DraftPart, Guide, Part
from core.guide.prompt import GUIDE_INSTRUCTIONS, guide_request
from core.guide.select import choose_passages
from core.ingest.selection import SourceFile
from core.providers.base import ChatModel, ProviderBusy

logger = logging.getLogger(__name__)

ATTEMPTS = 2
TIMEOUT_SECONDS = 80


class GuideNotVerified(Exception):
    """Gemini wrote something, but too little of it passed the checks."""


async def write_guide(repo: str, files: list[SourceFile], chat: ChatModel) -> Guide:
    try:
        async with asyncio.timeout(TIMEOUT_SECONDS):
            return await _write_guide(repo, files, chat)
    except TimeoutError as error:
        raise ProviderBusy("The AI service is too slow. Try again.") from error


async def _write_guide(repo: str, files: list[SourceFile], chat: ChatModel) -> Guide:
    paths = [file.path for file in files]
    passages = await asyncio.to_thread(choose_passages, files)
    request = guide_request(repo, paths, passages)

    best = Guide(summary=[], architecture=[], key_parts=[], reading_order=[])
    for _ in range(ATTEMPTS):
        draft = await chat.generate(GUIDE_INSTRUCTIONS, request, DraftGuide)
        best = _best_parts(best, check_guide(draft, paths, passages))
        if all(getattr(best, part) for part in Guide.model_fields):
            break

    if not best.summary or not (best.architecture or best.key_parts):
        raise GuideNotVerified(
            "The AI wrote a guide, but too little of it could be backed up with the code."
            " Try again."
        )
    return best


def check_guide(draft: DraftGuide, paths: list[str], passages: list[Chunk]) -> Guide:
    """Keep only what is backed up by the passages, with the same rules as for answers.

    Parts must also be about a file or folder that exists, and cite a line inside it.
    """
    known_words = words_in(passages, paths)

    def claims(drafts: list[DraftClaim]) -> list[Claim]:
        checked = [check_claim(claim, passages, known_words) for claim in drafts]
        return [claim for claim in checked if claim]

    def parts(drafts: list[DraftPart], can_be_folder: bool = False) -> list[Part]:
        return check_parts(drafts, paths, passages, known_words, can_be_folder)

    guide = Guide(
        summary=claims(draft.summary),
        architecture=claims(draft.architecture),
        key_parts=parts(draft.key_parts, can_be_folder=True),
        reading_order=parts(draft.reading_order),
    )
    written, kept = _count(draft), _count(guide)
    if kept < written:
        logger.info("Left out %d of %d parts of a guide", written - kept, written)
    return guide


def check_parts(
    drafts: list[DraftPart],
    paths: list[str],
    passages: list[Chunk],
    known_words: set[str],
    can_be_folder: bool = False,
) -> list[Part]:
    """Keep each file once, if it is one of `paths` and a citation is inside it."""
    kept: dict[str, Part] = {}
    for part in drafts:
        path = part.path.strip().strip("/")
        claim = check_claim(part, passages, known_words)
        if claim is None or path in kept:
            continue
        is_folder = can_be_folder and any(p.startswith(f"{path}/") for p in paths)
        citations = [
            citation
            for citation in claim.citations
            if citation.path == path
            or (is_folder and citation.path.startswith(f"{path}/"))
        ]
        if citations:
            kept[path] = Part(path=path, text=claim.text, citations=citations)
    return list(kept.values())


def _best_parts(first: Guide, second: Guide) -> Guide:
    """Take each part from the attempt in which more of it passed."""
    return Guide(
        **{
            name: max(getattr(first, name), getattr(second, name), key=len)
            for name in Guide.model_fields
        }
    )


def _count(guide: DraftGuide | Guide) -> int:
    return sum(len(getattr(guide, name)) for name in Guide.model_fields)
