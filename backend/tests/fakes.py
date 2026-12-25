"""Stand-ins for GitHub and Gemini, so that tests need no internet and no quota."""

import numpy as np

from core.chunking import Chunk
from core.ingest.errors import RepoNotFound
from core.ingest.github import Download, RepoName
from core.providers.base import ProviderBusy
from tests.builders import make_archive


class FakeEmbedder:
    """Every vector holds the line number of its chunk."""

    model = "fake"
    batch_size = 2

    def __init__(self, fail_at_call: int | None = None):
        self.calls = 0
        self.fail_at_call = fail_at_call

    async def embed_chunks(self, chunks: list[Chunk]) -> np.ndarray:
        self.calls += 1
        if self.calls == self.fail_at_call:
            raise ProviderBusy("busy")
        return np.array([[chunk.start_line, 0] for chunk in chunks], dtype="float32")

    async def embed_question(self, question: str) -> np.ndarray:
        raise NotImplementedError


class FakeGitHub:
    """Has one repo, new/name, which used to be called old/name."""

    def __init__(self, file_count: int = 5):
        self.files = {f"{n}.py": f"value = {n}" for n in range(file_count)}
        self.commit = "a" * 40
        self.downloads = 0

    async def download_repo(self, repo: RepoName, limits) -> Download:
        self.downloads += 1
        if str(repo).lower() not in ("new/name", "old/name"):
            raise RepoNotFound(f"There is no public repo at github.com/{repo}.")
        return Download(RepoName("new", "name"), self.commit, make_archive(self.files))
