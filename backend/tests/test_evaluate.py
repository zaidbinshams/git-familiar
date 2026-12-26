import json

import pytest

from core.answers.models import Answer
from scripts.evaluate import (
    FOLDER,
    Question,
    RepoQuestions,
    Verdict,
    rank_of_expected_file,
    score,
)

QUESTION = Question(
    question="What is the limit?",
    expected="10 per hour.",
    facts=[["10", "ten"], ["hour"]],
    files=["config.py"],
)
NO_ANSWER = Question(question="How are payments made?", expected=None)


def answered(text: str, path: str = "config.py") -> Answer:
    place = {"path": path, "start_line": 1, "end_line": 2}
    claims = [{"text": text, "citations": [place]}]
    return Answer(status="answered", claims=claims, searched=[place])


@pytest.mark.parametrize(
    ("answer", "verdict"),
    [
        (answered("Ten per HOUR."), Verdict.RIGHT),
        (answered("There is a limit per hour."), Verdict.PARTLY),
        (answered("10 per hour.", "another.py"), Verdict.PARTLY),
        (answered("There is no limit."), Verdict.WRONG),
        (Answer(status="not_found"), Verdict.WRONG),
    ],
)
def test_scores_an_answer(answer, verdict):
    assert score(QUESTION, answer) is verdict


def test_only_a_refusal_is_right_without_an_answer_in_the_repo():
    assert score(NO_ANSWER, Answer(status="not_found")) is Verdict.REFUSED
    assert score(NO_ANSWER, Answer(status="not_verified")) is Verdict.REFUSED
    assert score(NO_ANSWER, answered("By card.")) is Verdict.WRONG


def test_finds_the_place_of_the_expected_file():
    assert rank_of_expected_file(QUESTION, answered("x")) == 1
    assert rank_of_expected_file(QUESTION, answered("x", "a.py")) is None


def test_every_question_can_be_scored():
    entries = json.loads((FOLDER / "questions.json").read_text())
    for entry in map(RepoQuestions.model_validate, entries):
        for question in entry.questions:
            is_complete = bool(question.facts and question.files)
            assert is_complete == (question.expected is not None), question.question
