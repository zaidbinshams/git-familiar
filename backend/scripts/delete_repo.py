"""Remove everything that is saved about a repo. Run from backend/:

    .venv/bin/python -m scripts.delete_repo owner/name

Uses Turso if it is set in .env, otherwise the local file.
"""

import sys

from app.config import settings
from app.storage import open_storage
from core.ingest.errors import IngestError
from core.ingest.github import parse_repo_url
from core.storage import StorageError


def main(url: str) -> None:
    repo = parse_repo_url(url)
    place = "Turso" if settings.turso_database_url else str(settings.local_database)
    if input(f"Delete {repo} from {place}? This can't be undone. [y/N] ") != "y":
        sys.exit("Nothing was deleted.")
    open_storage(settings).delete_repo(repo)
    print("Deleted.")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    try:
        main(sys.argv[1])
    except (IngestError, StorageError) as error:
        sys.exit(f"{type(error).__name__}: {error}")
