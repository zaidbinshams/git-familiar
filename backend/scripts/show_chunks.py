"""Show how the files of a repo are split into chunks. Run from backend/:

    .venv/bin/python -m scripts.show_chunks https://github.com/owner/name
    .venv/bin/python -m scripts.show_chunks https://github.com/owner/name src/main.py

The first lists every chunk. The second prints the text of one file's chunks.
"""

import asyncio
import sys

from core.chunking import split_file
from core.ingest.archive import read_archive
from core.ingest.errors import IngestError
from core.ingest.github import download_repo, parse_repo_url
from core.settings import ChunkSize, Limits


async def main(url: str, only_path: str | None) -> None:
    limits = Limits()
    download = await download_repo(parse_repo_url(url), limits)
    files = await asyncio.to_thread(read_archive, download.archive, limits)

    chosen = [file for file in files.kept if only_path in (None, file.path)]
    if not chosen:
        sys.exit(f"{only_path} is not among the kept files.")
    chunks = [chunk for file in chosen for chunk in split_file(file, ChunkSize())]

    for chunk in chunks:
        print(f"{chunk.path}:{chunk.start_line}-{chunk.end_line}  ({chunk.language})")
        if only_path:
            print(chunk.text, end="\n\n" + "-" * 80 + "\n")

    characters = sum(len(chunk.text) for chunk in chunks)
    print(f"\n{len(chunks)} chunks from {len(chosen)} files")
    print(f"{characters // len(chunks):,} characters per chunk on average")


if __name__ == "__main__":
    if len(sys.argv) not in (2, 3):
        sys.exit(__doc__)
    try:
        asyncio.run(main(sys.argv[1], sys.argv[2] if len(sys.argv) == 3 else None))
    except IngestError as error:
        sys.exit(f"{type(error).__name__}: {error}")
