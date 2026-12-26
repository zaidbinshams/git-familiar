"""Answers questions about a repo.

    search -> write -> check -> done
       ^                 |
       +---- reword <----+   once, if no claim passed the check

Gemini writes the answer and rewords the search. Everything else is plain code. That is
one or two requests for a text per question, and at most three.
"""

import asyncio
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from core.answers.checker import check_claims
from core.answers.models import Answer, Citation, Claim, DraftAnswer, NewSearch
from core.answers.prompt import (
    ANSWER_INSTRUCTIONS,
    SEARCH_INSTRUCTIONS,
    answer_request,
    search_request,
)
from core.chunking import Chunk
from core.providers.base import ChatModel, Embedder, ProviderBusy
from core.search import ChunkIndex

PASSAGES_PER_SEARCH = 10
MAX_SEARCHES = 2
TIMEOUT_SECONDS = 80


class State(TypedDict):
    question: str
    index: ChunkIndex
    search_text: str
    searches: int
    passages: list[Chunk]  # From all searches together
    draft: DraftAnswer | None
    claims: list[Claim]


class Answerer:
    def __init__(self, embedder: Embedder, chat: ChatModel):
        self._embedder = embedder
        self._chat = chat

        graph = StateGraph(State)
        graph.add_node("search", self._search)
        graph.add_node("write", self._write)
        graph.add_node("check", self._check)
        graph.add_node("reword", self._reword)
        graph.add_edge(START, "search")
        graph.add_edge("search", "write")
        graph.add_edge("write", "check")
        graph.add_conditional_edges("check", self._what_next, ["reword", END])
        graph.add_edge("reword", "search")
        self._graph = graph.compile()

    async def answer(self, question: str, index: ChunkIndex) -> Answer:
        start = State(
            question=question,
            index=index,
            search_text=question,
            searches=0,
            passages=[],
            draft=None,
            claims=[],
        )
        try:
            async with asyncio.timeout(TIMEOUT_SECONDS):
                end = await self._graph.ainvoke(start)
        except TimeoutError as error:
            raise ProviderBusy("The AI service is too slow. Try again.") from error

        searched = [
            Citation(path=p.path, start_line=p.start_line, end_line=p.end_line)
            for p in end["passages"]
        ]
        if end["claims"]:
            status = "answered"
        elif end["draft"].found:
            status = "not_verified"
        else:
            status = "not_found"
        return Answer(status=status, claims=end["claims"], searched=searched)

    # Each step returns the parts of the state that it changes.

    async def _search(self, state: State) -> dict:
        vector = await self._embedder.embed_question(state["search_text"])
        results = state["index"].search(
            state["search_text"], vector, PASSAGES_PER_SEARCH
        )
        passages = list(state["passages"])
        for result in results:
            if result.stored.chunk not in passages:
                passages.append(result.stored.chunk)
        return {"passages": passages, "searches": state["searches"] + 1}

    async def _write(self, state: State) -> dict:
        request = answer_request(state["question"], state["passages"])
        draft = await self._chat.generate(ANSWER_INSTRUCTIONS, request, DraftAnswer)
        return {"draft": draft}

    def _check(self, state: State) -> dict:
        draft = state["draft"]
        claims = check_claims(draft, state["passages"]) if draft.found else []
        return {"claims": claims}

    def _what_next(self, state: State) -> str:
        if state["claims"] or state["searches"] == MAX_SEARCHES:
            return END
        return "reword"

    async def _reword(self, state: State) -> dict:
        request = search_request(state["question"], state["index"].paths)
        new = await self._chat.generate(SEARCH_INSTRUCTIONS, request, NewSearch)
        return {"search_text": new.search_text.strip() or state["question"]}
