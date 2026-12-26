"""Finds the chunks that share the most telling words with a question.

Search by meaning can overlook a chunk that has the very words of the question, such as
`new_roasts_per_hour` for "how many new roasts per hour?". This is the usual formula for
search by words, called BM25: rare words count more than common ones, a word that is
repeated counts a bit more, and long chunks get no advantage from their length.
"""

import math
import re
from collections import Counter, defaultdict

import numpy as np

from core.chunking import Chunk

# The usual values. How much repeating a word helps, and how much the length matters.
REPETITION = 1.2
LENGTH = 0.75


class KeywordIndex:
    def __init__(self, chunks: list[Chunk]):
        counts = [Counter(_words(f"{chunk.path} {chunk.text}")) for chunk in chunks]
        lengths = [count.total() for count in counts]
        average = sum(lengths) / len(lengths) or 1

        found = defaultdict(list)  # Word -> the chunks that have it, and how often
        for position, count in enumerate(counts):
            for word, times in count.items():
                found[word].append((position, times))

        # Word -> positions of chunks, and what the word adds to the score of each
        self._scores: dict[str, tuple[np.ndarray, np.ndarray]] = {}
        for word, places in found.items():
            rarity = math.log(1 + (len(chunks) - len(places) + 0.5) / (len(places) + 0.5))
            scores = []
            for position, times in places:
                length = 1 - LENGTH + LENGTH * lengths[position] / average
                scores.append(
                    rarity * times * (REPETITION + 1) / (times + REPETITION * length)
                )
            positions = [position for position, _ in places]
            self._scores[word] = (
                np.array(positions, dtype="int32"),
                np.array(scores, dtype="float32"),
            )
        self._size = len(chunks)

    def search(self, text: str) -> list[int]:
        """Return the positions of all chunks that share a word, best first."""
        totals = np.zeros(self._size, dtype="float32")
        for word in set(_words(text)):
            if word in self._scores:
                positions, scores = self._scores[word]
                totals[positions] += scores
        order = np.argsort(-totals, kind="stable")
        return [int(position) for position in order if totals[position] > 0]


def _words(text: str) -> list[str]:
    """Split names too: `maxAge` and `max_age` both become "max" and "age"."""
    text = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", text)
    words = re.findall(r"[^\W_]+", text.lower())
    # So that "roasts" also finds "roast". Good enough without knowing the language.
    return [word[:-1] if len(word) > 3 and word.endswith("s") else word for word in words]
