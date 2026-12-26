"""Write a guide to a saved repo, and show it. Run from backend/:

    .venv/bin/python -m scripts.write_guide owner/name

Read the repo first, with index_repo. This uses the real Gemini API: one request, or two
if the first guide is not good enough. The guide is not saved.
"""

import asyncio
import logging
import sys

from app.config import settings
from app.providers import create_chat, create_embedder
from app.storage import open_storage
from core.guide.write import GuideNotVerified, write_guide
from core.ingest.errors import IngestError
from core.ingest.github import parse_repo_url
from core.providers.base import ProviderError
from core.storage import StorageError


async def main(url: str) -> None:
    storage = open_storage(settings)
    saved = storage.find_repo(parse_repo_url(url), create_embedder(settings).model)
    if saved is None:
        sys.exit("Read this repo first, with scripts.index_repo.")

    files = storage.read_files(saved.id)
    guide = await write_guide(str(saved.repo), files, create_chat(settings))

    for title, items in guide:
        print(f"\n## {title.replace('_', ' ')}")
        for item in items:
            path = getattr(item, "path", None)
            print(f"\n{path + ': ' if path else ''}{item.text}")
            for source in item.citations:
                print(f"    {source.path}:{source.start_line}-{source.end_line}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    logging.basicConfig(format="%(message)s")
    logging.getLogger("core").setLevel(logging.INFO)
    try:
        asyncio.run(main(sys.argv[1]))
    except (GuideNotVerified, IngestError, ProviderError, StorageError) as error:
        sys.exit(f"{type(error).__name__}: {error}")
