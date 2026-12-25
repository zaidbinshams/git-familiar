"""Makes a repo searchable: download, split into chunks, save, and embed."""

import asyncio
from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum

from core.chunking import Chunk, split_file
from core.ingest.archive import read_archive
from core.ingest.collector import RepoFiles
from core.ingest.github import RepoName, download_repo
from core.providers.base import Embedder
from core.settings import ChunkSize, Limits
from core.storage import Storage, StoredRepo


class Step(StrEnum):
    DOWNLOADING = "downloading"
    EMBEDDING = "embedding"


@dataclass(frozen=True)
class Progress:
    step: Step
    repo: RepoName  # Changes after the download if the repo was renamed
    chunks_done: int = 0
    chunks_total: int = 0


async def index_repo(
    repo: RepoName,
    storage: Storage,
    embedder: Embedder,
    report: Callable[[Progress], None],
    limits: Limits = Limits(),
    chunk_size: ChunkSize = ChunkSize(),
) -> None:
    """Index a repo, unless that is done already.

    If this stops halfway, calling it again goes on where it stopped. `report` is
    called whenever there is progress.
    """
    saved = await asyncio.to_thread(storage.find_repo, repo)
    if saved is None or saved.embedding_model != embedder.model:
        report(Progress(Step.DOWNLOADING, repo))
        saved = await _download_and_save(repo, storage, embedder, limits, chunk_size)

    def report_embedded(count: int) -> None:
        report(Progress(Step.EMBEDDING, saved.repo, count, saved.chunk_count))

    report_embedded(saved.embedded_count)
    await _embed_missing_chunks(saved, storage, embedder, report_embedded)


async def _download_and_save(
    repo: RepoName,
    storage: Storage,
    embedder: Embedder,
    limits: Limits,
    chunk_size: ChunkSize,
) -> StoredRepo:
    download = await download_repo(repo, limits)

    # The visitor may have used an old name of a repo that we know by its new name.
    # Saving it again would throw away its vectors.
    known = await asyncio.to_thread(storage.find_repo, download.repo)
    if (
        known
        and known.commit == download.commit
        and known.embedding_model == embedder.model
    ):
        return known

    files, chunks = await asyncio.to_thread(
        _read_and_split, download.archive, limits, chunk_size
    )
    return await asyncio.to_thread(
        storage.save_repo, download.repo, download.commit, files, chunks, embedder.model
    )


def _read_and_split(
    archive: bytes, limits: Limits, chunk_size: ChunkSize
) -> tuple[RepoFiles, list[Chunk]]:
    files = read_archive(archive, limits)
    return files, [chunk for file in files.kept for chunk in split_file(file, chunk_size)]


async def _embed_missing_chunks(
    saved: StoredRepo,
    storage: Storage,
    embedder: Embedder,
    report_embedded: Callable[[int], None],
) -> None:
    """Embed every chunk that has no vector yet, and save after each batch."""
    done = saved.embedded_count
    while chunks := await asyncio.to_thread(
        storage.chunks_without_vector, saved.id, embedder.batch_size
    ):
        vectors = await embedder.embed_chunks([stored.chunk for stored in chunks])
        rows = {
            stored.id: vector.tobytes()
            for stored, vector in zip(chunks, vectors, strict=True)
        }
        await asyncio.to_thread(storage.save_vectors, rows)
        done += len(rows)
        report_embedded(done)
