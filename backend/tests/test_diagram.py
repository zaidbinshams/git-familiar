import asyncio
import time

import pytest

from core.diagram.links import find_links, main_definition, uses
from core.diagram.models import DraftDiagram
from core.diagram.write import check_diagram, draw_diagram
from core.guide.select import choose_passages, code_by_importance
from core.ingest.selection import SourceFile
from core.providers.base import ProviderBusy
from tests.fakes import FakeChat


def make_files(files: dict[str, str]) -> list[SourceFile]:
    return [SourceFile(path, text, len(text)) for path, text in files.items()]


def links(files: dict[str, str]) -> list[tuple[str, int, str]]:
    return [(link.start, link.line, link.end) for link in find_links(make_files(files))]


# --- Which files use each other ---


@pytest.mark.parametrize(
    ("files", "expected"),
    [
        (
            {"a.py": "from b import fetch_all\n\nfetch_all()", "b.py": "def fetch_all(): ..."},
            ("a.py", 3, "b.py"),
        ),
        (
            {"a.py": "from b import (\n    Cart,\n)\ncart: Cart", "b.py": "class Cart: ..."},
            ("a.py", 4, "b.py"),
        ),
        (
            {"a.ts": "import { loadCart } from './b'\nloadCart()", "b.ts": "export async function loadCart() {}"},
            ("a.ts", 2, "b.ts"),
        ),
        (
            {"a.tsx": "import Cart from './Cart'\nreturn <Cart />", "Cart.tsx": "export default function Cart() {}"},
            ("a.tsx", 2, "Cart.tsx"),
        ),
        (
            {"a.js": "const v = require('./lib/view')\nnew View()", "lib/view.js": "function View() {}"},
            ("a.js", 2, "lib/view.js"),
        ),
        (
            {"a.js": "var setKind = require('./b').setKind\nsetKind(1)", "b.js": "exports.setKind = function () {}"},
            ("a.js", 2, "b.js"),
        ),
        (
            {"a.go": "func x() {\n\tr.setMatch(q)\n}", "b.go": "func (r *Regexp) setMatch(q int) {}"},
            ("a.go", 2, "b.go"),
        ),
        (
            {"A.java": "class A {\n private final OwnerStore owners;", "B.java": "public interface OwnerStore {}"},
            ("A.java", 2, "B.java"),
        ),
        (  # Across languages, by the address of a web route
            {"web/api.ts": "\nfetch('/api/carts')", "api/main.py": '@app.get("/api/carts")\ndef x(): ...'},
            ("web/api.ts", 2, "api/main.py"),
        ),
    ],
)  # fmt: skip
def test_finds_a_link_with_its_line(files, expected):
    assert links(files) == [expected]


@pytest.mark.parametrize(
    "files",
    [
        # Only imported
        {"a.py": "from b import fetch_all", "b.py": "def fetch_all(): ..."},
        # Not imported, so it means something else
        {"a.js": "x.slice()", "b.js": "var slice = 1"},
        {"a.py": "fetch_all()", "b.py": "def fetch_all(): ..."},
        # Two files define it
        {"a.go": "loadAll()", "b.go": "func loadAll() {}", "c.go": "func loadAll() {}"},
        # Belongs to another project
        {"a.go": 'import "net/http"\nhttp.HandlerFunc(x)', "b.go": "func HandlerFunc() {}"},
        {"a.js": "var mime = require('mime-types')\nvar u = require('./utils')\nmime.contentType()", "utils.js": "function contentType() {}"},
        # Prose and texts
        {"a.go": "// calls loadAll()\n/*\nloadAll()\n*/", "b.go": "func loadAll() {}"},
        {"a.py": 'from b import Cart\nx = "Cart"', "b.py": "class Cart: ..."},
        {"a.py": "import b\nit()", "b.py": '"""A\nclass that does it"""'},
        # A method that every dictionary has
        {"a.py": "import b\noptions.setdefault(1, 2)", "b.py": "class Globals:\n    def setdefault(self): ..."},
        # A field with the same name, and a word that is too common
        {"a.go": "type X struct {\n  showAll bool\n}", "b.go": "func showAll() {}"},
        {"a.go": "x.load()", "b.go": "func load() {}"},
        # Another language
        {"a.rb": "Cart.new", "b.go": "type Cart struct {}"},
    ],
)  # fmt: skip
def test_no_link_without_a_real_use(files):
    assert links(files) == []


def test_the_best_line_is_a_call():
    files = {"a.go": "var c Cart\nc = NewCart()", "b.go": "type Cart struct{}\nfunc NewCart() {}"}

    [link] = find_links(make_files(files))

    assert (link.line, link.names) == (2, ["Cart", "NewCart"])


def test_a_cited_line_may_use_a_name_that_others_define_too():
    a, b, c = make_files(
        {"a.go": "route.Match(x)", "b.go": "func Match() {}", "c.go": "func Match() {}"}
    )

    assert find_links([a, b, c]) == []
    assert uses("route.Match(x)", a, [b])
    assert not uses("route.Other(x)", a, [b])


def test_names_that_every_python_file_has_prove_nothing():
    a, b = make_files(
        {
            "a.py": "import b\nsuper().__init__(x)",
            "b.py": "class Cart:\n    def __init__(self): ...",
        }
    )

    assert not uses("super().__init__(x)", a, [b])


def test_a_cited_address_connects_a_website_with_its_api():
    web, api = make_files(
        {"api.ts": "return `/api/carts/${id}`", "main.py": 'APIRouter(prefix="/api/carts")'}
    )

    assert uses("return `/api/carts/${id}`", web, [api])
    assert not uses("return `/api/other/${id}`", web, [api])


@pytest.mark.parametrize(
    ("text", "line"), [("import x\n\nclass A: ...", 3), ("# class A\nx = 1", 1), ("", 1)]
)
def test_the_main_definition_of_a_file(text, line):
    assert main_definition(SourceFile("a.py", text, 0)) == line


@pytest.mark.parametrize(
    "text",
    ["\n" * 200_000, '"' * 200_000, "/*" * 100_000, "import (" * 25_000, "a." * 100_000]
    + ["class " * 30_000, "`${" * 60_000, "func (" * 30_000, "Name(\n" * 30_000],
    ids=range(9),
)  # fmt: skip
def test_no_file_can_keep_the_server_busy(text):
    started = time.process_time()

    find_links(make_files({"a.go": text, "b.ts": text, "c.py": text, "d.py": "class Name: 1"}))

    assert time.process_time() - started < 3


# --- What may be shown ---

FILES = make_files(
    {
        "web.py": "import cart\ncart.Cart()\n",
        "cart.py": "from store import Store\nclass Cart:\n    Store()\n",
        "store.py": "import sqlite3\nclass Store:\n    sqlite3.connect()\n",
    }
)
# In the same order as Gemini gets them
PASSAGES = choose_passages(FILES)
LINKS = find_links(code_by_importance(FILES))
WEB, CART, STORE = (
    1 + [passage.path for passage in PASSAGES].index(file.path) for file in FILES
)


def cite(passage: int, line: int) -> list[dict]:
    return [{"passage": passage, "start_line": line, "end_line": line}]


def box(name: str, paths: list[str], citations: list[dict], text="Does it.") -> dict:
    return {"name": name, "paths": paths, "text": text, "citations": citations}


def arrow(start: str, end: str, links=(), citations=(), text="uses") -> dict:
    fields = {"start": start, "end": end, "text": text}
    return fields | {"links": list(links), "citations": list(citations)}


BOXES = [
    box("Web", ["web.py"], cite(WEB, 2)),
    box("Cart", ["cart.py"], cite(CART, 2)),
    box("Store", ["store.py"], cite(STORE, 2)),
]


def link_id(start: str) -> int:
    return next(n for n, link in enumerate(LINKS, 1) if link.start == start)


ARROWS = [
    arrow("Web", "Cart", links=[link_id("web.py")]),
    arrow("Cart", "Store", citations=cite(CART, 3)),
]


def draft(boxes=BOXES, arrows=ARROWS) -> DraftDiagram:
    return DraftDiagram.model_validate({"boxes": boxes, "arrows": arrows})


def check(**changes):
    return check_diagram(draft(**changes), LINKS, FILES, PASSAGES)


def test_an_arrow_shows_the_line_that_proves_it():
    diagram = check()

    assert [box.name for box in diagram.boxes] == ["Web", "Cart", "Store"]
    proofs = [(a.start, a.citations[0].path, a.citations[0].start_line) for a in diagram.arrows]
    assert proofs == [("Web", "web.py", 2), ("Cart", "cart.py", 3)]


@pytest.mark.parametrize(
    "wrong",
    [
        arrow("Web", "Store"),  # No proof at all
        arrow("Web", "Store", links=[link_id("web.py")]),  # A link to another box
        arrow("Web", "Store", links=[0, 99, -1]),
        arrow("Web", "Store", citations=cite(WEB, 2)),  # Uses Cart, not Store
        arrow("Web", "Store", citations=cite(CART, 3)),  # In another box
        arrow("Store", "Web", citations=cite(STORE, 3)),
        arrow("Web", "Made up", links=[link_id("web.py")]),
        arrow("Web", "Web", links=[link_id("web.py")]),
        arrow("Cart", "Web", links=[link_id("web.py")]),  # The wrong way round
    ],
)
def test_an_arrow_without_proof_is_left_out(wrong):
    assert check(arrows=[*ARROWS, wrong]).arrows == check().arrows


def test_boxes_must_exist_and_not_overlap():
    boxes = [
        *BOXES,
        box("Ghost", ["made_up.py"], cite(WEB, 1)),
        box("Again", ["cart.py"], cite(CART, 2)),
        box("Lonely", [""], cite(WEB, 1)),
        box("Names", ["web.py"], cite(WEB, 1), text="Runs `redis`."),
    ]

    assert len(check(boxes=boxes).boxes) == 3


def test_a_part_that_exists_survives_a_wrong_line():
    [web, *others] = BOXES

    boxes = check(boxes=[web | {"citations": cite(99, 1)}, *others]).boxes

    assert (boxes[0].name, boxes[0].citations[0].path) == ("Web", "web.py")


def test_a_service_outside_the_repo_must_be_named_in_the_code():
    real = box("SQLite3 database", [], cite(STORE, 3))
    fake = box("Redis", [], cite(STORE, 3))
    arrows = [*ARROWS, arrow("Store", "SQLite3 database"), arrow("Store", "Redis")]

    diagram = check(boxes=[*BOXES, real, fake], arrows=arrows)

    assert [box.name for box in diagram.boxes][3:] == ["SQLite3 database"]
    assert diagram.arrows[-1].citations[0].path == "store.py"


def test_a_box_without_arrows_is_left_out():
    assert [box.name for box in check(arrows=ARROWS[:1]).boxes] == ["Web", "Cart"]


# --- Drawing ---


def draw(*answers, files=FILES):
    chat = FakeChat(*answers)
    return asyncio.run(draw_diagram("me/shop", files, chat)), chat


def test_a_good_drawing_needs_one_request():
    diagram, chat = draw(draft())

    assert len(diagram.boxes) == 3
    [request] = chat.requests
    assert '"code": "cart.Cart()"' in request  # Gemini gets the links


def test_a_small_repo_costs_no_request():
    diagram, chat = draw(files=FILES[:1])

    assert (diagram, chat.requests) == (None, [])


def test_the_better_of_two_drawings_is_kept():
    poor = draft(arrows=ARROWS[:1])

    diagram, chat = draw(poor, draft())
    assert (len(diagram.boxes), len(chat.requests)) == (3, 2)

    diagram, _ = draw(poor, poor)
    assert diagram is None  # Two boxes explain nothing


def test_a_usable_first_drawing_survives_a_failed_second_try():
    ghost = box("Ghost", ["made_up.py"], [])

    diagram, _ = draw(draft(boxes=[*BOXES, ghost]), ProviderBusy("busy"))
    assert len(diagram.boxes) == 3

    with pytest.raises(ProviderBusy):
        draw(draft(arrows=[]), ProviderBusy("busy"))
