"""Download a repo and show which files are kept. Run from backend/:

    .venv/bin/python -m scripts.fetch_repo https://github.com/owner/name
"""

import asyncio
import sys
from collections import Counter

from core.ingest.archive import read_archive
from core.ingest.errors import IngestError
from core.ingest.filters import SkipReason
from core.ingest.github import download_repo, parse_repo_url
from core.settings import Limits


async def main(url: str) -> None:
    limits = Limits()
    download = await download_repo(parse_repo_url(url), limits)
    files = await asyncio.to_thread(read_archive, download.archive, limits)

    for file in files.kept:
        print(f"{len(file.text):>8,}  {file.path}")

    characters = sum(len(file.text) for file in files.kept)
    print(f"\n{download.repo} at commit {download.commit[:7]}")
    print(f"Download: {len(download.archive):,} bytes")
    print(f"Kept:     {len(files.kept)} files, {characters:,} characters")
    print(f"Skipped:  {len(files.skipped)} files")
    for reason, count in Counter(files.skipped.values()).most_common():
        print(f"{count:>8}  {reason}")
    for path, reason in files.skipped.items():
        if reason is SkipReason.TOO_LARGE:
            print(f"          too large: {path}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    try:
        asyncio.run(main(sys.argv[1]))
    except IngestError as error:
        sys.exit(f"{type(error).__name__}: {error}")
