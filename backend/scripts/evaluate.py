"""Ask questions with known answers about real repos, and score the answers.

Run from backend/:

    .venv/bin/python -m scripts.evaluate
    .venv/bin/python -m scripts.evaluate gorilla/mux

The questions are in evaluation/questions.json. The answers go to evaluation/results.json,
where a person should read them too: the score only looks for the expected words and files.

Repos that aren't saved yet are read first. This uses the real Gemini API: up to three
requests for text per question.
"""

import asyncio
import json
import sys
from collections import Counter
from enum import StrEnum
from pathlib import Path

from pydantic import BaseModel

from app.config import BACKEND_FOLDER, settings
from app.providers import create_chat, create_embedder
from app.storage import open_storage
from core.answers.loop import Answerer
from core.answers.models import Answer
from core.indexing import index_repo
from core.ingest.errors import IngestError
from core.ingest.github import parse_repo_url
from core.providers.base import ProviderBusy, ProviderError
from core.search import ChunkIndex
from core.storage import StorageError

FOLDER = BACKEND_FOLDER / "evaluation"
ATTEMPTS = 4
SECONDS_BETWEEN_ATTEMPTS = 20
QUESTIONS_AT_ONCE = 3  # More would reach Gemini's limit per minute


class Verdict(StrEnum):
    RIGHT = "right"
    PARTLY = "partly right"
    WRONG = "wrong"
    REFUSED = "correctly refused"


class Question(BaseModel):
    question: str
    expected: str | None  # None if the repo doesn't answer it
    facts: list[list[str]] = []  # Each one in any of its spellings
    files: list[str] = []  # At least one of them must be cited
    is_new: bool = False  # Written before a change, and not used to decide on it


class RepoQuestions(BaseModel):
    repo: str
    questions: list[Question]


class Result(BaseModel):
    question: str
    expected: str | None
    is_new: bool
    verdict: Verdict
    rank: int | None  # Place of the first expected file among the passages
    answer: Answer


class RepoResults(BaseModel):
    repo: str
    commit: str
    results: list[Result]


def score(question: Question, answer: Answer) -> Verdict:
    if question.expected is None:
        return Verdict.WRONG if answer.status == "answered" else Verdict.REFUSED

    text = " ".join(claim.text for claim in answer.claims).lower()
    found = [any(word.lower() in text for word in fact) for fact in question.facts]
    cited = {citation.path for claim in answer.claims for citation in claim.citations}
    if not any(found):
        return Verdict.WRONG
    if all(found) and cited.intersection(question.files):
        return Verdict.RIGHT
    return Verdict.PARTLY


def rank_of_expected_file(question: Question, answer: Answer) -> int | None:
    paths = [passage.path for passage in answer.searched]
    return next((n for n, path in enumerate(paths, 1) if path in question.files), None)


async def ask(
    answerer: Answerer, question: str, index: ChunkIndex, turn: asyncio.Semaphore
) -> Answer:
    """Free models are often busy for a moment, which says nothing about the answers."""
    async with turn:
        for _ in range(ATTEMPTS - 1):
            try:
                return await answerer.answer(question, index)
            except ProviderBusy:
                await asyncio.sleep(SECONDS_BETWEEN_ATTEMPTS)
        return await answerer.answer(question, index)


async def evaluate(only_repo: str | None) -> list[RepoResults]:
    storage = open_storage(settings)
    embedder = create_embedder(settings)
    answerer = Answerer(embedder, create_chat(settings))
    all_questions = json.loads((FOLDER / "questions.json").read_text())
    turn = asyncio.Semaphore(QUESTIONS_AT_ONCE)
    all_results = []

    for entry in map(RepoQuestions.model_validate, all_questions):
        if only_repo not in (None, entry.repo):
            continue
        repo = parse_repo_url(entry.repo)
        await index_repo(repo, storage, embedder, lambda _: None)
        saved = storage.find_repo(repo, embedder.model)
        index = ChunkIndex(storage.load_vectors(saved.id))
        print(f"\n{entry.repo}, {saved.chunk_count} chunks")

        answers = await asyncio.gather(
            *(ask(answerer, q.question, index, turn) for q in entry.questions)
        )
        results = []
        for question, answer in zip(entry.questions, answers, strict=True):
            result = Result(
                question=question.question,
                expected=question.expected,
                is_new=question.is_new,
                verdict=score(question, answer),
                rank=rank_of_expected_file(question, answer),
                answer=answer,
            )
            results.append(result)
            print(f"  {result.verdict:<18} rank {result.rank}  {question.question}")
        all_results.append(
            RepoResults(repo=entry.repo, commit=saved.commit, results=results)
        )
    return all_results


def save(results: list[RepoResults], file: Path) -> None:
    data = [entry.model_dump(mode="json") for entry in results]
    file.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    if len(sys.argv) > 2:
        sys.exit(__doc__)
    only_repo = sys.argv[1] if len(sys.argv) == 2 else None
    try:
        results = asyncio.run(evaluate(only_repo))
    except (IngestError, ProviderError, StorageError) as error:
        sys.exit(f"{type(error).__name__}: {error}")
    for is_new in (False, True):
        verdicts = [
            result.verdict
            for entry in results
            for result in entry.results
            if result.is_new == is_new
        ]
        counts = ", ".join(f"{n} {verdict}" for verdict, n in Counter(verdicts).items())
        print(f"\n{'New' if is_new else 'First'} questions: {counts}")
    if only_repo is None:
        save(results, FOLDER / "results.json")
