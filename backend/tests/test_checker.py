"""The no-fabrication rule: only claims backed by the given code may be shown."""

import pytest
from pydantic import ValidationError

from core.answers.checker import check_claims
from core.answers.models import Citation, DraftAnswer
from core.chunking import Chunk

PASSAGES = [
    Chunk("app/login.py", "Python", 10, 12, "def login(user):\n    check(user)\n    save()"),
    Chunk("app/limiter.py", "Python", 1, 2, "class RateLimiter:\n    def add(self): ..."),
]


def check(text: str, *citations: tuple[int, int, int]):
    """Check one claim. Citations are (passage, start line, end line)."""
    draft = DraftAnswer(
        found=True,
        claims=[
            {
                "text": text,
                "citations": [
                    {"passage": passage, "start_line": start, "end_line": end}
                    for passage, start, end in citations
                ],
            }
        ],
    )
    return check_claims(draft, PASSAGES)


def test_a_claim_with_a_real_citation_is_shown():
    [claim] = check(" Login checks the user. ", (1, 10, 11))

    assert claim.text == "Login checks the user."
    assert claim.citations == [
        Citation(path="app/login.py", start_line=10, end_line=11)
    ]


@pytest.mark.parametrize(
    "citation",
    [
        (0, 10, 11),  # Passages count from 1
        (3, 10, 11),  # Only two passages were given
        (-1, 1, 2),
        (1, 9, 11),  # Starts before the passage
        (1, 10, 13),  # Ends after the passage
        (1, 12, 10),  # The wrong way round
        (2, 10, 11),  # The lines of another passage
    ],
)
def test_a_claim_with_a_made_up_citation_is_dropped(citation):
    assert check("Login checks the user.", citation) == []


def test_a_claim_without_a_citation_is_dropped():
    assert check("Login checks the user.") == []


def test_only_the_made_up_citations_are_removed():
    [claim] = check("Login checks the user.", (9, 1, 2), (1, 11, 11), (1, 11, 11))

    assert claim.citations == [
        Citation(path="app/login.py", start_line=11, end_line=11)
    ]


@pytest.mark.parametrize(
    "text",
    [
        "Login calls `verify_password`.",
        "Login is in `app/auth.py`.",
        "It uses `RateLimiter.remove()`.",
        "Both `login` and `logout` are here.",
    ],
)
def test_a_claim_with_a_made_up_name_is_dropped(text):
    assert check(text, (1, 10, 12)) == []


@pytest.mark.parametrize(
    "text",
    [
        "The function `login(user)` checks the user.",
        "It uses `RateLimiter.add()`.",
        "Login is in `app/login.py`.",
    ],
)
def test_real_names_are_fine_in_any_form(text):
    assert len(check(text, (1, 10, 12))) == 1


def test_good_claims_survive_next_to_bad_ones():
    draft = DraftAnswer.model_validate_json(
        """{"found": true, "claims": [
            {"text": "Real.", "citations": [{"passage": 1, "start_line": 10, "end_line": 10}]},
            {"text": "Made up.", "citations": [{"passage": 7, "start_line": 1, "end_line": 1}]},
            {"text": " ", "citations": [{"passage": 1, "start_line": 10, "end_line": 10}]}
        ]}"""
    )

    assert [claim.text for claim in check_claims(draft, PASSAGES)] == ["Real."]


@pytest.mark.parametrize(
    "text",
    [
        "",
        "Sure! Here is the answer.",
        '{"found": true}',
        '{"found": true, "claims": [{"text": "a"}]}',
        '{"found": true, "claims": [{"text": "a", "citations": [{"passage": "x"}]}]}',
    ],
)
def test_output_in_the_wrong_structure_is_refused(text):
    with pytest.raises(ValidationError):
        DraftAnswer.model_validate_json(text)
