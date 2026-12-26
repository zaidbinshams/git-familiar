"""Settings of the core package.

Whoever uses the core creates these and passes them in: the web app today, perhaps a
command line tool later. The core never reads environment variables or .env files.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Limits:
    """How much work a repo may cause.

    The defaults keep one repo within Render's free memory and Gemini's free quota.
    """

    # The compressed download. It is held in memory while it is unpacked.
    max_download_bytes: int = 25_000_000
    download_timeout_seconds: float = 60

    # Everything in the archive, junk included. Unpacking takes processor time even
    # for files we skip, and a small download can unpack to something enormous.
    max_unpacked_bytes: int = 200_000_000
    max_archive_entries: int = 20_000

    # Only the files we keep. The text limit decides how long embedding takes:
    # Gemini's free tier handles 1 MB in roughly 11 minutes. In a larger repo, docs
    # and tests are left out to make room for the code (see ingest/selection.py).
    max_text_bytes: int = 1_000_000
    max_files: int = 1_500

    # How much text may be in memory before the files that don't fit are left out.
    max_held_bytes: int = 10_000_000

    # A larger file is skipped, and the rest of the repo is still used. Files this
    # long are usually generated.
    max_file_bytes: int = 200_000

    # Chunks to embed per day, for all repos together. None means no limit. Questions use
    # the same daily quota, so a public website should keep a part of it free for them.
    max_chunks_per_day: int | None = None


@dataclass(frozen=True)
class ChunkSize:
    """How large the pieces are that a file is split into.

    Large chunks save quota, because Gemini counts every chunk as one request. In a test
    with 14 questions about one repo, they also found the right code more often than
    chunks of half this size.
    """

    max_lines: int = 120

    # Also protects against very long lines. About 1,700 tokens. The embedding model
    # reads at most 8,192.
    max_characters: int = 6_000

    # Neighbouring chunks share a few lines, so code at a cut keeps some context.
    overlap_lines: int = 5
