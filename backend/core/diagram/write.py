"""Draws the architecture of a repo.

    find links -> choose passages -> draw -> check -> done
    (code)        (code)             (Gemini) (code)

Gemini groups files into boxes and names the arrows. It can't invent a connection: every
arrow has to stand for a link that plain code has found.
"""

import asyncio
import logging
import re

from core.answers.checker import check_claim, names_exist, words_in
from core.answers.models import Citation
from core.chunking import Chunk
from core.diagram.links import Link, find_links, main_definition, uses
from core.diagram.models import (
    RULES,
    Arrow,
    Box,
    Diagram,
    DraftArrow,
    DraftBox,
    DraftDiagram,
)
from core.diagram.prompt import DIAGRAM_INSTRUCTIONS, diagram_request
from core.guide.select import choose_passages, code_by_importance
from core.ingest.selection import SourceFile
from core.providers.base import ChatModel, ProviderBusy, ProviderError

logger = logging.getLogger(__name__)

ATTEMPTS = 2
TIMEOUT_SECONDS = 80

# With less, the overview and the guide say more. With more, nobody can follow it.
MIN_BOXES = 3
MAX_BOXES = 8
MAX_CITATIONS = 3  # Per box and per arrow

# Say nothing about which service is meant.
SERVICE_WORDS = {"api", "database", "db", "service", "server", "cloud", "client", "the"}


async def draw_diagram(
    repo: str, files: list[SourceFile], chat: ChatModel
) -> Diagram | None:
    """Return None if too little can be shown, for example for a very small repo."""
    links = await asyncio.to_thread(lambda: find_links(code_by_importance(files)))
    if len({path for link in links for path in (link.start, link.end)}) < MIN_BOXES:
        return None  # Not worth a request

    best = Diagram(rules=RULES, boxes=[], arrows=[])
    try:
        async with asyncio.timeout(TIMEOUT_SECONDS):
            passages = await asyncio.to_thread(choose_passages, files)
            request = diagram_request(repo, links, files, passages)
            for _ in range(ATTEMPTS):
                draft = await chat.generate(DIAGRAM_INSTRUCTIONS, request, DraftDiagram)
                diagram = check_diagram(draft, links, files, passages)
                best = max(best, diagram, key=lambda d: (len(d.boxes), len(d.arrows)))
                if len(diagram.boxes) == len(draft.boxes) >= MIN_BOXES:
                    break  # Otherwise a second try is often much better
    except (TimeoutError, ProviderError) as error:
        if len(best.boxes) < MIN_BOXES:
            if isinstance(error, ProviderError):
                raise
            raise ProviderBusy("The AI service is too slow. Try again.") from error
    return best if len(best.boxes) >= MIN_BOXES else None


def check_diagram(
    draft: DraftDiagram, links: list[Link], files: list[SourceFile], passages: list[Chunk]
) -> Diagram:
    """Keep the boxes that exist and the arrows that a link or a cited line proves."""
    by_path = {file.path: file for file in files}
    known_words = words_in(passages, by_path)
    boxes: dict[str, Box] = {}
    for draft_box in draft.boxes[:MAX_BOXES]:
        box = _check_box(draft_box, by_path, known_words, passages, list(boxes.values()))
        if box:
            boxes[box.name] = box
        else:
            logger.info("Left out the box %s: %s", draft_box.name, draft_box.paths)

    arrows: dict[tuple[str, str], Arrow] = {}
    for draft_arrow in draft.arrows:
        start, end = boxes.get(draft_arrow.start.strip()), boxes.get(draft_arrow.end.strip())
        if start is None or end is None or start is end:
            continue
        if (start.name, end.name) in arrows or (end.name, start.name) in arrows:
            continue  # Two arrows between the same boxes are hard to read
        cited = check_claim(draft_arrow, passages, known_words)
        citations = cited.citations if cited else []
        arrow = _check_arrow(draft_arrow, start, end, links, citations, by_path)
        if arrow:
            arrows[start.name, end.name] = arrow
        else:
            logger.info("No proof: %s %s %s", start.name, draft_arrow.text, end.name)

    # A box without arrows only raises questions.
    connected = {name for pair in arrows for name in pair}
    return Diagram(
        rules=RULES,
        boxes=[box for box in boxes.values() if box.name in connected],
        arrows=list(arrows.values()),
    )


def _check_box(
    draft: DraftBox,
    files: dict[str, SourceFile],
    known_words: set[str],
    passages: list[Chunk],
    others: list[Box],
) -> Box | None:
    name, text = draft.name.strip(), draft.text.strip()
    if not name or not text or any(other.name == name for other in others):
        return None
    if not names_exist(text, known_words):
        return None
    claim = check_claim(draft, passages, known_words)
    cited = claim.citations if claim else []

    paths = []
    for path in dict.fromkeys(path.strip().strip("/") for path in draft.paths):
        exists = any(is_inside(file, path) for file in files)
        taken = any(
            is_inside(other, path) or is_inside(path, other)
            for other in [*paths, *(p for box in others for p in box.paths)]
        )
        if path and exists and not taken:
            paths.append(path)
    if draft.paths:
        if not paths:
            return None
        # A wrong line is no reason to leave out a part that certainly exists.
        citations = [c for c in cited if _belongs_to(c.path, paths)] or [
            _main_line(next(f for f in files.values() if _belongs_to(f.path, paths[:1])))
        ]
    else:
        citations = [c for c in cited if _names_service(name, files[c.path].text)]
    if not citations:
        return None
    return Box(name=name, paths=paths, text=text, citations=citations[:MAX_CITATIONS])


def _check_arrow(
    draft: DraftArrow,
    start: Box,
    end: Box,
    links: list[Link],
    cited: list[Citation],
    files: dict[str, SourceFile],
) -> Arrow | None:
    """Every citation of the arrow proves the connection by itself."""
    text = draft.text.strip()
    if not text or not start.paths:
        return None
    citations = [c for c in cited if _belongs_to(c.path, start.paths)]
    if end.paths:
        end_files = [file for file in files.values() if _belongs_to(file.path, end.paths)]
        citations = [
            c for c in citations if uses(_lines(c, files), files[c.path], end_files)
        ]
        chosen = [links[number - 1] for number in draft.links if 1 <= number <= len(links)]
        linked = [
            Citation(path=link.start, start_line=link.line, end_line=link.line)
            for link in chosen
            if _belongs_to(link.start, start.paths) and _belongs_to(link.end, end.paths)
        ]
    else:
        # The lines that call the service, if they are in this part.
        linked = [c for c in end.citations if _belongs_to(c.path, start.paths)]
    # The cited lines say more about what the arrow means than a link found by a program.
    citations = (citations or linked)[:MAX_CITATIONS]
    if not citations:
        return None
    return Arrow(start=start.name, end=end.name, text=text, citations=citations)


def _main_line(file: SourceFile) -> Citation:
    line = main_definition(file)
    return Citation(path=file.path, start_line=line, end_line=line)


def is_inside(path: str, folder: str) -> bool:
    return path == folder or path.startswith(f"{folder}/")


def _belongs_to(path: str, paths: list[str]) -> bool:
    return any(is_inside(path, own) for own in paths)


def _names_service(service: str, text: str) -> bool:
    """`GitHub API` is named by `api.github.com`, but not by any `api`."""
    words = set(re.findall(r"\w+", service.lower())) - SERVICE_WORDS
    return any(word in text.lower() for word in words)


def _lines(citation: Citation, files: dict[str, SourceFile]) -> str:
    lines = files[citation.path].text.split("\n")
    return "\n".join(lines[citation.start_line - 1 : citation.end_line])
