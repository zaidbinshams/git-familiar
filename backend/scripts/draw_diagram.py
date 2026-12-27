"""Draw the architecture of a saved repo, as a list. Run from backend/:

    .venv/bin/python -m scripts.draw_diagram owner/name

Read the repo first, with index_repo. This uses the real Gemini API: one request, or two if
the first drawing is not good enough. The diagram is not saved.
"""

import asyncio
import logging
import sys

from app.config import settings
from app.providers import create_chat, create_embedder
from app.storage import open_storage
from core.diagram.write import draw_diagram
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
    diagram = await draw_diagram(str(saved.repo), files, create_chat(settings))
    if diagram is None:
        sys.exit("This repo has too few connected parts for a diagram.")

    texts = {file.path: file.text.split("\n") for file in files}
    for box in diagram.boxes:
        print(f"[{box.name}] {', '.join(box.paths) or 'outside the repo'}\n    {box.text}")
    print()
    for arrow in diagram.arrows:
        proof = arrow.citations[0]
        print(f"{arrow.start} -- {arrow.text} --> {arrow.end}")
        print(f"    {proof.path}:{proof.start_line}-{proof.end_line}")
        print(f"    {texts[proof.path][proof.start_line - 1].strip()[:90]}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    logging.basicConfig(format="%(message)s")
    logging.getLogger("core").setLevel(logging.INFO)
    try:
        asyncio.run(main(sys.argv[1]))
    except (IngestError, ProviderError, StorageError) as error:
        sys.exit(f"{type(error).__name__}: {error}")
