"""Finds how to run a project: commands in its docs, and scripts that it defines.

They are shown as the repo wrote them. Nothing is guessed, and nothing is ever run.
"""

import re
from pathlib import PurePosixPath

from core.answers.models import Citation
from core.chunking import split_lines
from core.ingest.selection import SourceFile
from core.overview.models import Command
from core.overview.packages import MAX_LINE_LENGTH, Package, as_dict, line_of

DOCS = re.compile(r"(readme|contributing|install|installation|development)(\.\w+)?", re.I)

SHELL = {"bash", "sh", "shell", "zsh", "console", "shell-session", "terminal", "powershell"}

FENCE = re.compile(r"\s*(```+|~~~+)\s*([\w-]*)")
RST_BLOCK = re.compile(r"(\s*)\.\.\s+(?:code-block|code|sourcecode)::\s*([\w-]*)")
HEADING = re.compile(r"\s*#{1,6}\s+(.+?)\s*#*$")
UNDERLINE = re.compile(r"([=\-~^\"'*+#])\1{2,}\s*$")
PROMPT = re.compile(r"\s*\$ ")

ABOUT_RUNNING = re.compile(
    r"install|set.?up|start|\brun|usage|using|develop|build|test|contribut|local|docker"
    r"|quick|requirement|environment|launch|deploy|serv",
    re.IGNORECASE,
)

# `test: lint` or `test:`, but not `NAME := value`, `.PHONY:` or `build/app.o:`
MAKE_TARGET = re.compile(r"([A-Za-z0-9][\w-]*)\s*:(?![=:])")


def find_documented_commands(files: list[SourceFile]) -> list[Command]:
    """Shell commands in the README and the guide for contributors.

    Those under a heading about running come alone, if there are any.
    """
    commands = []
    for file in sorted(files, key=_importance):
        path = PurePosixPath(file.path)
        is_at_top = str(path.parent) in (".", ".github", "docs")
        if is_at_top and DOCS.fullmatch(path.name):
            commands.extend(_shell_blocks(file))
    about_running = [c for c in commands if ABOUT_RUNNING.search(c.title)]
    return about_running or commands


def find_scripts(files: list[SourceFile], packages: list[Package]) -> list[Command]:
    """Scripts of package.json files, and targets of Makefiles."""
    texts = {file.path: file.text for file in files}
    scripts = []
    for package in packages:
        if package.kind != "npm":
            continue
        text = texts[package.path]
        start = max(0, text.find('"scripts"'))
        for name, command in as_dict(package.data.get("scripts")).items():
            if isinstance(command, str):
                line = line_of(text, rf'"{re.escape(name)}"\s*:', start)
                scripts.append(_command(f"npm run {name}", command, package.path, line, line))
    for file in files:
        if PurePosixPath(file.path).name.lower() in ("makefile", "gnumakefile"):
            scripts.extend(_make_targets(file))
    return scripts


def _importance(file: SourceFile) -> tuple[bool, str]:
    return not PurePosixPath(file.path).name.lower().startswith("readme"), file.path


def _shell_blocks(file: SourceFile) -> list[Command]:
    lines = split_lines(file.text)
    is_rst = file.path.lower().endswith(".rst")  # Marks headings and blocks differently
    title = PurePosixPath(file.path).name
    blocks = []
    position = 0
    while position < len(lines):
        line = lines[position][:MAX_LINE_LENGTH]
        fence = None if is_rst else FENCE.match(line)
        rst = RST_BLOCK.match(line) if is_rst else None
        if fence:
            start = position + 1
            end = start
            while end < len(lines) and not lines[end].strip().startswith(fence[1]):
                end += 1
            position = end + 1
            language = fence[2]
        elif rst:
            start = position + 1
            end = start
            while end < len(lines) and (
                not lines[end].strip() or lines[end].startswith(rst[1] + " ")
            ):
                end += 1
            position = end
            language = rst[2]
        else:
            heading = None if is_rst else HEADING.match(line)
            if heading:
                title = heading[1]
            elif position and UNDERLINE.match(line) and lines[position - 1].strip():
                title = lines[position - 1].strip()
            position += 1
            continue

        text = _commands_in(lines[start:end], language.lower())
        if text:
            while not lines[start].strip():
                start += 1
            while not lines[end - 1].strip():
                end -= 1
            blocks.append(_command(_plain(title), text, file.path, start + 1, end))
    return blocks


def _commands_in(lines: list[str], language: str) -> str:
    """The commands of a block, or nothing if it holds something else."""
    if any(PROMPT.match(line) for line in lines):
        # Lines without "$" are what the command prints.
        lines = [PROMPT.sub("", line) for line in lines if PROMPT.match(line)]
    elif language not in SHELL:
        return ""
    indentation = min((len(x) - len(x.lstrip()) for x in lines if x.strip()), default=0)
    return "\n".join(line[indentation:].rstrip() for line in lines).strip("\n")


def _plain(heading: str) -> str:
    """Without links, images and marks."""
    heading = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", heading)
    heading = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", heading)
    return re.sub(r"[`*]|<[^>]*>", "", heading).strip()


def _make_targets(file: SourceFile) -> list[Command]:
    lines = split_lines(file.text)
    targets = []
    for start, line in enumerate(lines):
        match = MAKE_TARGET.match(line)
        if not match:
            continue
        end = start + 1
        while end < len(lines) and lines[end].startswith("\t"):
            end += 1
        steps = [step.strip().lstrip("@-") for step in lines[start + 1 : end]]
        # Without steps of its own, a target only starts the ones after the colon.
        text = "\n".join(filter(None, steps)) or line[match.end() :].strip()
        if text:
            targets.append(_command(f"make {match[1]}", text, file.path, start + 1, end))
    return targets


def _command(title: str, text: str, path: str, start: int, end: int) -> Command:
    source = Citation(path=path, start_line=start, end_line=end)
    return Command(title=title, text=text, source=source)
