"""Show the overview of a repo. Run from backend/:

    .venv/bin/python -m scripts.show_overview pallets/flask

This only downloads the repo. It needs no Gemini key and saves nothing.
"""

import asyncio
import sys

from core.answers.models import Citation
from core.ingest.archive import read_archive
from core.ingest.errors import IngestError
from core.ingest.github import download_repo, parse_repo_url
from core.overview.build import build_overview
from core.overview.models import Folder
from core.settings import Limits


async def main(url: str) -> None:
    limits = Limits()
    download = await download_repo(parse_repo_url(url), limits)
    files = await asyncio.to_thread(read_archive, download.archive, limits)
    overview = build_overview(files.kept)

    print("Languages")
    for language in overview.languages:
        print(f"  {language.percent:5}%  {language.name}")
    print("\nBuilt with")
    for item in overview.technologies:
        note = ", only for development" if item.only_for_development else ""
        print(f"  {item.name} ({item.what}{note})  {place(item.source)}")
    print("\nWhere it starts")
    for entry in overview.entry_points:
        print(f"  {entry.what}  {place(entry.source)}")
    print("\nHow to run it")
    for command in overview.commands + overview.scripts:
        print(f"  {command.title}  {place(command.source)}")
        print("    " + command.text.replace("\n", "\n    "))
    print("\nFolders")
    show_folders(overview.folders)
    print("\nPackage files")
    for package in overview.package_files:
        name = package.name or "no name"
        count = package.dependency_count
        print(f"  {package.kind}: {name}, {count} dependencies  {place(package.source)}")


def show_folders(folders: list[Folder], indentation: str = "  ") -> None:
    for folder in folders:
        what = folder.purpose or folder.language or "no code"
        print(f"{indentation}{folder.path}/  {folder.file_count} files, {what}")
        show_folders(folder.folders, indentation + "  ")


def place(source: Citation) -> str:
    return f"[{source.path}:{source.start_line}-{source.end_line}]"


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    try:
        asyncio.run(main(sys.argv[1]))
    except IngestError as error:
        sys.exit(f"{type(error).__name__}: {error}")
