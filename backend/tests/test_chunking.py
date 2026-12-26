import pytest

from core.chunking import Chunk, split_file, split_lines
from core.ingest.selection import SourceFile
from core.settings import ChunkSize


def split(text: str, **size: int) -> list[Chunk]:
    return split_file(SourceFile("src/a.py", text, len(text)), ChunkSize(**size))


def ranges(chunks: list[Chunk]) -> list[tuple[int, int]]:
    return [(chunk.start_line, chunk.end_line) for chunk in chunks]


def numbered(count: int) -> str:
    """Lines without any natural place to cut."""
    return "\n".join(f"line {number}" for number in range(1, count + 1))


def test_a_short_file_is_one_chunk():
    assert split("a = 1\nb = 2\n") == [Chunk("src/a.py", "Python", 1, 2, "a = 1\nb = 2")]


def test_neighbours_overlap_when_there_is_no_natural_cut():
    chunks = split(numbered(20), max_lines=10, overlap_lines=2)

    assert ranges(chunks) == [(1, 10), (9, 18), (17, 20)]
    assert chunks[1].text.startswith("line 9\n")
    assert chunks[1].text.endswith("\nline 18")


def test_prefers_to_cut_before_a_new_function():
    text = (
        "def first():\n    a = 1\n\n    return a\n\n"  # Lines 1 to 5
        "def second():\n    b = 2\n\n    return b\n"  # Lines 6 to 9
    )

    chunks = split(text, max_lines=8, overlap_lines=0)

    assert ranges(chunks) == [(1, 4), (6, 9)]
    assert chunks[1].text.startswith("def second():")


def test_cuts_at_a_method_when_no_function_starts():
    text = "class A:\n    x = 1\n    y = 2\n\n    def f(self):\n        pass\n        pass\n"

    assert ranges(split(text, max_lines=6, overlap_lines=0)) == [(1, 3), (5, 7)]


def test_a_new_method_is_better_than_a_later_paragraph_inside_it():
    text = (
        "class A:\n    x = 1\n    y = 2\n    z = 3\n\n"  # Lines 1 to 5
        "    def f(self):\n        a = 1\n\n        b = 2\n        c = 3\n"
    )

    assert ranges(split(text, max_lines=9, overlap_lines=0)) == [(1, 4), (6, 10)]


def test_blank_lines_at_the_ends_are_left_out():
    assert ranges(split("\n\na = 1\n\n\n")) == [(3, 3)]


def test_a_long_blank_part_makes_no_chunk():
    chunks = split("a = 1" + "\n" * 50 + "b = 2", max_lines=10)

    assert [chunk.text for chunk in chunks] == ["a = 1", "b = 2"]
    assert ranges(chunks) == [(1, 1), (51, 51)]


def test_long_lines_make_shorter_chunks():
    chunks = split("\n".join(["x" * 40] * 6), max_characters=100, overlap_lines=5)

    assert ranges(chunks) == [(1, 2), (3, 4), (5, 6)]


def test_a_huge_line_is_split_but_keeps_its_line_number():
    chunks = split("a = 1\n" + "x" * 250 + "\nb = 2", max_characters=100)

    assert ranges(chunks) == [(1, 1), (2, 2), (2, 2), (2, 2), (3, 3)]
    assert "".join(chunk.text for chunk in chunks[1:4]) == "x" * 250


def test_no_chunk_only_repeats_the_one_before():
    text = numbered(20) + "\n" + "x" * 95 + "\n" + "y" * 250 + "\n" + numbered(20)

    chunks = split(text, max_lines=10, overlap_lines=4, max_characters=100)

    normal = [chunk for chunk in chunks if "y" not in chunk.text]
    ends = [chunk.end_line for chunk in normal]
    assert ends == sorted(set(ends))


def test_rare_characters_do_not_shift_line_numbers():
    # Python's splitlines() would count four lines here.
    assert split_lines("a\x0cb\u2028c\nd\n") == ["a\x0cb\u2028c", "d"]


@pytest.mark.parametrize("max_lines", [1, 2, 3, 7, 60])
@pytest.mark.parametrize("overlap_lines", [0, 5, 100])
@pytest.mark.parametrize("max_characters", [10, 50, 3000])
def test_nothing_is_lost_and_every_line_number_is_right(
    max_lines, overlap_lines, max_characters
):
    text = "import a\n\n\nclass B:\n    x = 1\n\n    def c(self):\n        pass\n\n\n" * 9
    lines = split_lines(text)

    chunks = split(
        text,
        max_lines=max_lines,
        overlap_lines=overlap_lines,
        max_characters=max_characters,
    )

    covered = set()
    for chunk in chunks:
        assert len(chunk.text) <= max_characters
        assert chunk.end_line - chunk.start_line < max_lines
        cited = "\n".join(lines[chunk.start_line - 1 : chunk.end_line])
        # Only a piece of a huge line is shorter than the lines it points to.
        assert chunk.text == cited or (
            chunk.start_line == chunk.end_line and chunk.text in cited
        )
        covered.update(range(chunk.start_line, chunk.end_line + 1))
    with_text = {number for number, line in enumerate(lines, start=1) if line.strip()}
    assert with_text <= covered


def test_only_the_top_of_a_license_is_searched():
    text = "\n".join(f"line {n}" for n in range(1, 700))

    [chunk] = split_file(SourceFile("LICENSE", text, len(text)), ChunkSize())

    assert chunk.start_line == 1
    assert len(split_file(SourceFile("a.py", text, len(text)), ChunkSize())) > 5
