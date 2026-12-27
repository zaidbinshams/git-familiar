"""Show open issues of a repo, or plan a first contribution to one of them.

Run from backend/:

    .venv/bin/python -m scripts.plan_issue owner/name
    .venv/bin/python -m scripts.plan_issue owner/name 123

The first only asks GitHub. The second needs the repo to be indexed, with index_repo, and
uses the real Gemini API.
"""

import asyncio
import sys

from app.config import settings
from app.providers import create_chat, create_embedder
from app.storage import open_storage
from core.contribute.issues import find_issues
from core.contribute.plan import plan_contribution
from core.ingest.errors import IngestError
from core.ingest.github import parse_repo_url
from core.providers.base import ProviderError
from core.search import ChunkIndex
from core.storage import StorageError


async def main(url: str, number: int | None) -> None:
    repo = parse_repo_url(url)
    issues = await find_issues(repo, settings.github_token.get_secret_value())
    if number is None:
        for issue in issues:
            note = " (for beginners)" if issue.is_for_beginners else ""
            print(f"#{issue.number}{note} {issue.title}")
        return

    issue = next((issue for issue in issues if issue.number == number), None)
    if issue is None:
        sys.exit("This issue is not in the list.")
    storage = open_storage(settings)
    embedder = create_embedder(settings)
    saved = storage.find_repo(repo, embedder.model)
    if not (saved and saved.is_ready):
        sys.exit("Index this repo first, with scripts.index_repo.")

    index = ChunkIndex(storage.load_vectors(saved.id))
    plan = await plan_contribution(issue, index, embedder, create_chat(settings))
    if plan is None:
        sys.exit("This is a question, or it can't be tied to the code.")
    print(plan.goal)
    for item in plan.files + plan.steps:
        path = getattr(item, "path", None)
        print(f"\n{path + ': ' if path else 'Step: '}{item.text}")
        for source in item.citations:
            print(f"    {source.path}:{source.start_line}-{source.end_line}")


if __name__ == "__main__":
    if len(sys.argv) not in (2, 3):
        sys.exit(__doc__)
    try:
        asyncio.run(main(sys.argv[1], int(sys.argv[2]) if len(sys.argv) == 3 else None))
    except (IngestError, ProviderError, StorageError) as error:
        sys.exit(f"{type(error).__name__}: {error}")
