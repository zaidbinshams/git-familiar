"""Plans a first contribution: which files to read for an issue, and where to begin."""

import asyncio

from core.answers.checker import check_claim, names_exist, words_in
from core.chunking import Chunk
from core.contribute.models import DraftPlan, FullIssue, Plan
from core.contribute.prompt import PLAN_INSTRUCTIONS, plan_request
from core.guide.write import check_parts
from core.providers.base import ChatModel, Embedder, ProviderBusy
from core.search import ChunkIndex

# More than for a question, because issues describe a problem and not the code.
PASSAGES = 20
TIMEOUT_SECONDS = 80

# The beginning says what an issue is about. Long logs after it would blur the search.
SEARCHED_BODY_LENGTH = 800


async def plan_contribution(
    issue: FullIssue, index: ChunkIndex, embedder: Embedder, chat: ChatModel
) -> Plan | None:
    """Return None if the issue is a question, or can't be tied to the code."""
    text = f"{issue.title}\n{issue.body[:SEARCHED_BODY_LENGTH]}"
    try:
        async with asyncio.timeout(TIMEOUT_SECONDS):
            vector = await embedder.embed_question(text)
            results = index.search(text, vector, PASSAGES)
            passages = [result.stored.chunk for result in results]
            request = plan_request(issue, passages)
            draft = await chat.generate(PLAN_INSTRUCTIONS, request, DraftPlan)
    except TimeoutError as error:
        raise ProviderBusy("The AI service is too slow. Try again.") from error
    return check_plan(draft, issue, passages)


def check_plan(draft: DraftPlan, issue: FullIssue, passages: list[Chunk]) -> Plan | None:
    """The same rules as for answers, but names may also come from the issue."""
    known_words = words_in(passages, [issue.title, issue.body])
    paths = [passage.path for passage in passages]
    files = check_parts(draft.files, paths, passages, known_words)
    steps = [check_claim(step, passages, known_words) for step in draft.steps]
    if draft.kind != "change" or not files:
        return None

    goal = draft.goal.strip()
    return Plan(
        # The issue itself is one click away, so its title is enough if in doubt.
        goal=goal if goal and names_exist(goal, known_words) else issue.title,
        files=files,
        steps=[step for step in steps if step],
    )
