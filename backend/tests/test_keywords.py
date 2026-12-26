from core.chunking import Chunk
from core.keywords import KeywordIndex


def search(question: str, *texts: str) -> list[int]:
    chunks = [Chunk("a", "Python", 1, 1, text) for text in texts]
    return KeywordIndex(chunks).search(question)


def test_finds_the_parts_of_names():
    texts = ("maxAge = 5", "MAX_AGE = 5", "minimum = 5")

    assert search("max age", *texts) == [0, 1]


def test_plural_finds_singular():
    assert search("roasts", "a roast", "a toast") == [0]


def test_rare_words_count_more_than_common_ones():
    texts = ("the path", "the path", "the path", "the slash")

    assert search("path slash", *texts)[0] == 3


def test_a_long_chunk_has_no_advantage():
    assert search("limit", "limit " + "other " * 200, "limit here") == [1, 0]


def test_no_shared_word_finds_nothing():
    assert search("\u691c\u7d22 zebra", "a = 1", "") == []


def test_words_in_other_alphabets_work():
    assert search("\u043f\u043e\u0438\u0441\u043a", "a = 1", "# \u041f\u043e\u0438\u0441\u043a") == [1]
