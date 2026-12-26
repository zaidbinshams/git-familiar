"""Makes a repo searchable: download, split into chunks, save, and embed."""

import asyncio
from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum

from core.chunking import Chunk, split_file
from core.ingest.archive import read_archive
from core.ingest.collector import RepoFiles
from core.ingest.errors import RepoNotFound
from core.ingest.github import RepoName, download_repo
from core.providers.base import DailyQuotaReached, Embedder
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


# Called whenever there is progress.
Report = Callable[[Progress], None]


async def index_repo(
    repo: RepoName,
    storage: Storage,
    embedder: Embedder,
    report: Report,
    limits: Limits = Limits(),
    chunk_size: ChunkSize = ChunkSize(),
) -> None:
    """Index a repo, unless that is done already.

    If this stops halfway, calling it again goes on where it stopped.
    """
    saved = await prepare_repo(
        repo, storage, embedder, report, limits=limits, chunk_size=chunk_size
    )
    await embed_repo(saved, storage, embedder, report, limits)


async def prepare_repo(
    repo: RepoName,
    storage: Storage,
    embedder: Embedder,
    report: Report,
    is_update: bool = False,
    limits: Limits = Limits(),
    chunk_size: ChunkSize = ChunkSize(),
) -> StoredRepo:
    """The quick part: download and save a repo, unless that is done already.

    With `is_update`, a finished repo is downloaded again to look for new code.
    """
    newest = await asyncio.to_thread(storage.find_newest, repo, embedder.model)
    if newest and not (is_update and newest.is_ready):
        return newest

    report(Progress(Step.DOWNLOADING, repo))
    try:
        download = await download_repo(repo, limits)
    except RepoNotFound:
        # It was deleted or made private, so we shouldn't show its code any longer.
        await asyncio.to_thread(storage.delete_repo, repo)
        raise

    # Often there is no new code. Or the visitor used an old name of a repo that we know
    # by its new name.
    known = await asyncio.to_thread(storage.find_newest, download.repo, embedder.model)
    if known and known.commit == download.commit:
        await asyncio.to_thread(storage.mark_downloaded, known.id)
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


async def embed_repo(
    saved: StoredRepo,
    storage: Storage,
    embedder: Embedder,
    report: Report,
    limits: Limits = Limits(),
) -> None:
    """The slow part: embed every chunk that has no vector, and save after each batch."""
    done = saved.embedded_count
    report(Progress(Step.EMBEDDING, saved.repo, done, saved.chunk_count))
    while chunks := await asyncio.to_thread(
        storage.chunks_without_vector, saved.id, embedder.batch_size
    ):
        await _check_daily_budget(storage, limits)
        vectors = await embedder.embed_chunks([stored.chunk for stored in chunks])
        rows = {
            stored.id: vector.tobytes()
            for stored, vector in zip(chunks, vectors, strict=True)
        }
        await asyncio.to_thread(storage.save_vectors, rows)
        done += len(rows)
        report(Progress(Step.EMBEDDING, saved.repo, done, saved.chunk_count))
    await asyncio.to_thread(storage.delete_older_versions, saved)


async def _check_daily_budget(storage: Storage, limits: Limits) -> None:
    if limits.max_chunks_per_day is None:
        return
    if await asyncio.to_thread(storage.count_embedded_today) >= limits.max_chunks_per_day:
        raise DailyQuotaReached(
            "Today's free AI quota for reading repos is used up. Finished parts are kept,"
            " so you can carry on tomorrow."
        )
