import asyncio
import json

import pytest

from core.guide import write
from core.guide.models import DraftGuide
from core.guide.select import MAX_CHARACTERS, MAX_PASSAGES, choose_passages
from core.guide.write import GuideNotVerified, write_guide
from core.ingest.selection import SourceFile
from core.providers.base import ProviderBusy
from tests.fakes import FakeChat

FILES = {
    "README.md": "# Shop\nSells things.\n",
    "app/main.py": "from app import cart\ncart.run()\n",
    "app/cart.py": "def run():\n    pass\n",
}


def make_files(files: dict[str, str]) -> list[SourceFile]:
    return [SourceFile(path, text, len(text)) for path, text in sorted(files.items())]


def paths(files: dict[str, str]) -> list[str]:
    return [f"{p.path}:{p.start_line}" for p in choose_passages(make_files(files))]


# --- Which passages Gemini gets ---


def test_the_readme_comes_first_and_tests_stay_out():
    files = FILES | {
        "docs/architecture.md": "# Parts",
        "docs/other.md": "x",
        "tests/test_cart.py": "import app",
        "examples/a.py": "import app",
        "style.css": "a {}",
        "package.json": '{"name": "shop"}',
    }

    chosen = paths(files)

    assert chosen[:3] == ["README.md:1", "docs/architecture.md:1", "package.json:1"]
    assert set(chosen[3:]) == {"app/main.py:1", "app/cart.py:1"}


def test_files_that_others_import_come_before_the_rest():
    files = {f"{name}.py": "from core import base\n" for name in "abcdef"}
    files |= {"core.py": "x = 1\n"}

    assert paths(files)[0] == "core.py:1"


def test_a_file_named_index_counts_by_its_folder():
    files = {"a.js": "import x from './shop'", "b.js": "import x from './shop'"}
    files |= {"index.js": "0", "shop/index.js": "1", "shop/other.js": "2" * 50}

    chosen = paths(files)

    assert chosen.index("shop/index.js:1") < chosen.index("shop/other.js:1")


def test_finds_the_main_work_far_down_in_a_file():
    filler = "\n\n".join(f"def helper_{n}():\n    return {n}" for n in range(3000))
    work = "\n\ndef dispatch(request):\n    return handle(request).response\n"
    files = {f"part{n}.py": filler for n in range(9)} | {"part5.py": filler + work}

    chosen = choose_passages(make_files(files))

    assert any("def dispatch(request)" in passage.text for passage in chosen)
    assert len(chosen) <= MAX_PASSAGES
    assert sum(len(passage.text) for passage in chosen) <= MAX_CHARACTERS


def test_a_repo_without_code_gives_its_readme():
    assert paths({"README.md": "# Notes"}) == ["README.md:1"]


# --- What may be shown ---


def cite(passage: int, line: int = 1) -> list[dict]:
    return [{"passage": passage, "start_line": line, "end_line": line}]


def draft(**changes) -> DraftGuide:
    """The passages are 1: README.md, 2: app/main.py or app/cart.py, 3: the other."""
    parts = {
        "summary": [{"text": "It sells things.", "citations": cite(1, 2)}],
        "architecture": [{"text": "It starts with `run`.", "citations": cite(1)}],
        "key_parts": [],
        "reading_order": [],
    }
    return DraftGuide.model_validate(parts | changes)


def passage_id(path: str) -> int:
    chosen = [passage.path for passage in choose_passages(make_files(FILES))]
    return chosen.index(path) + 1


def run(*answers) -> tuple:
    chat = FakeChat(*answers)
    guide = asyncio.run(write_guide("me/shop", make_files(FILES), chat))
    return guide, chat


def test_a_good_guide_needs_one_request():
    main = passage_id("app/main.py")
    part = {"path": "app/main.py", "text": "Starts it.", "citations": cite(main)}

    guide, chat = run(draft(key_parts=[part], reading_order=[part]))

    [summary] = guide.summary
    assert (summary.text, summary.citations[0].path) == ("It sells things.", "README.md")
    assert guide.reading_order[0].path == "app/main.py"
    [request] = chat.requests
    assert json.loads(request)["files"] == sorted(FILES)
    assert "2| Sells things." in request


@pytest.mark.parametrize(
    ("path", "cited", "is_shown"),
    [
        ("app", "app/main.py", True),
        ("app/", "app/main.py", True),
        ("app/main.py", "app/main.py", True),
        ("app/main.py", "app/cart.py", False),  # About one file, but cites another
        ("ap", "app/main.py", False),  # No such folder
        ("app/made_up.py", "app/main.py", False),
        ("../app/main.py", "app/main.py", False),
        ("", "app/main.py", False),
    ],
)
def test_a_part_must_exist_and_cite_itself(path, cited, is_shown):
    part = {"path": path, "text": "Matters.", "citations": cite(passage_id(cited))}
    answer = draft(key_parts=[part])

    guide, _ = run(answer, answer)

    assert bool(guide.key_parts) is is_shown


def test_only_files_can_be_read_and_each_of_them_once():
    main = cite(passage_id("app/main.py"))
    answer = draft(
        reading_order=[
            {"path": "app", "text": "A folder.", "citations": main},
            {"path": "app/main.py", "text": "First.", "citations": main},
            {"path": "app/main.py", "text": "Again.", "citations": main},
        ]
    )

    guide, _ = run(answer, answer)

    assert [part.text for part in guide.reading_order] == ["First."]


def test_made_up_names_are_left_out_but_files_may_be_named():
    texts = ["Uses `Redis`.", "Uses `app/cart.py`."]
    answer = draft(architecture=[{"text": t, "citations": cite(1)} for t in texts])

    guide, _ = run(answer, answer)

    assert [claim.text for claim in guide.architecture] == ["Uses `app/cart.py`."]


def test_each_part_comes_from_the_better_attempt():
    main = cite(passage_id("app/main.py"))
    part = {"path": "app/main.py", "text": "Starts it.", "citations": main}

    guide, chat = run(draft(), draft(summary=[], key_parts=[part]))

    assert len(chat.requests) == 2
    assert guide.summary and guide.key_parts


def test_a_guide_without_proof_is_never_shown():
    made_up = draft(summary=[{"text": "It is great.", "citations": cite(99)}])

    with pytest.raises(GuideNotVerified):
        run(made_up, made_up)


def test_a_slow_service_is_reported(monkeypatch):
    class SlowChat:
        async def generate(self, *_):
            await asyncio.sleep(5)

    monkeypatch.setattr(write, "TIMEOUT_SECONDS", 0.01)

    with pytest.raises(ProviderBusy):
        asyncio.run(write_guide("me/shop", make_files(FILES), SlowChat()))
