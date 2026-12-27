"""Finds which files of a repo use each other, in plain code.

A wrong arrow misleads more than a wrong sentence, so Gemini doesn't get to invent any. It
can only pick from the links that are found here. File A uses file B if a line of A

- contains a name that is defined in B and nowhere else, such as a function or class, or
- contains the address of a web route that B answers, such as /api/repos.

This knows no programming language well. It misses links that need more understanding, for
example a method whose name is defined in several files.
"""

import re
from collections import defaultdict
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field

from core.ingest.selection import SourceFile
from core.languages import language_of

# How definitions look in most languages. Variables only count at the start of a line,
# because others are local.
DEFINITION = re.compile(
    r"^[ \t]*(?:export |default |pub |public |private |protected |static |abstract |final "
    r"|async |unsafe )*"
    r"(?:def|class|func|function|fn|type|struct|interface|enum|trait|object)\s+"
    r"(?:\([^)\n]{0,100}\)\s*)?([A-Za-z_]\w*)"
    r"|^(?:export )?(?:const|let|var|val) ([A-Za-z_]\w*)(?!\w|\s*=\s*require\()"
    # exports.x = and app.x = function, in older JavaScript
    r"|^(?:module\.)?exports\.(\w+)\s*=|^\w+\.(?:prototype\.)?(\w+)\s*=\s*function",
    re.MULTILINE,
)
# A name that is being defined is not used.
DEFINED_NAME = re.compile(r"\b(?:def|func|function|fn|class) +(?:\([^)]*\) *)?\w+")

IMPORT = re.compile(r"\s*(?:import|from|use|using|require|include|#include|package|mod)\b")
IMPORT_IN_JS = re.compile(r".*\bfrom\s+['\"]|.*\brequire\(")

# import json, import numpy as np, and "net/http" on a line of its own in Go
MODULE = re.compile(
    r"^import (?:[\w.]+ as )?(\w+)[ \t]*$|^[ \t]*(?:import )?\"(?:[\w./-]+/)?(\w+)\"[ \t]*$",
    re.MULTILINE,
)

# var mime = require('mime-types'), import mime from 'mime-types', but not from './mime'
PACKAGE_IN_JS = re.compile(
    r"^(?:const|let|var) (\w+) = require\(['\"](?!\.)|^import (\w+)\b[^'\"\n]*from ['\"](?!\.)",
    re.MULTILINE,
)

# Prose must not count: "a class that..." is no definition. Good enough without knowing
# the languages: at worst, a link is missed.
BLOCK_COMMENT = re.compile(r'"""[\s\S]*?"""|\'\'\'[\s\S]*?\'\'\'|/\*[\s\S]*?\*/')
LINE_COMMENT = re.compile(r"(?:^|\s)(?:#(?!include)|//|--\s).*")
STRING = re.compile(r"\"[^\"\n]*\"|'[^'\n]*'")

# Names only connect files that can use each other directly.
FAMILIES = {
    "TypeScript": "JavaScript", "Vue": "JavaScript", "Svelte": "JavaScript",
    "Astro": "JavaScript", "C++": "C", "Kotlin": "Java", "Scala": "Java", "Groovy": "Java",
}  # fmt: skip

# app.get("/api/x"), @router.post("/api/x"), r.HandleFunc("/x/y")
ROUTE = re.compile(
    r"\.(?:get|post|put|patch|delete|route|websocket|use|all|handle|handlefunc|path)"
    r"\(\s*[\"'`](/[\w{}:<>./-]+)",
    re.IGNORECASE,
)
ADDRESS = re.compile(r"[\"'`](?:\$\{[^}]{1,50}\})?(/\w[\w-]*/\w[\w-]*)")

MIN_NAME_LENGTH = 4
MAX_LINE_LENGTH = 300

# Even if only one file defines them, other files mean something else by these words.
COMMON = {
    "args", "body", "call", "close", "code", "copy", "create", "data", "date", "delete",
    "error", "file", "files", "find", "handler", "index", "init", "item", "items", "json",
    "length", "line", "lines", "list", "load", "main", "message", "method", "name", "next",
    "none", "number", "open", "options", "params", "path", "print", "props", "read",
    "request", "response", "result", "save", "self", "send", "start", "state", "status",
    "stop", "string", "test", "text", "this", "time", "true", "type", "update", "user",
    "value", "with", "write",
}  # fmt: skip


# Methods that every text, list or dictionary has. `options.setdefault(...)` says nothing
# about a class of the repo that has a `setdefault` too.
BUILT_IN = {
    name for kind in (str, bytes, list, dict, set, int, object) for name in dir(kind)
} | {
    "concat", "every", "filter", "flat", "flatMap", "forEach", "fromEntries", "includes",
    "indexOf", "keys", "lastIndexOf", "localeCompare", "match", "matchAll", "padEnd",
    "padStart", "push", "reduce", "repeat", "replaceAll", "search", "shift", "slice", "some",
    "splice", "startsWith", "endsWith", "substring", "toString", "trim", "unshift", "valueOf",
    "then", "catch", "finally", "apply", "bind", "hasOwnProperty",
}  # fmt: skip


@dataclass
class Link:
    """`start` uses `end`. Both are paths."""

    start: str
    end: str
    names: list[str] = field(default_factory=list)  # What it uses
    line: int = 0  # The line of `start` that shows it best
    is_call: bool = False  # Whether the line calls it, and not only names it


def find_links(files: list[SourceFile]) -> list[Link]:
    """The links between these files, those with the most names first."""
    code = {file.path: _without_comments(file.text) for file in files}
    imported = {path: _imported_words(text) for path, text in code.items()}
    family = {file.path: _family(file.path) for file in files}
    definitions = {path: _definitions(text) for path, text in code.items()}
    owner = _find_owners(code, definitions, family)

    links: dict[tuple[str, str], Link] = {}
    for path, text in code.items():
        foreign = _foreign_modules(text, code)
        for number, line, is_import in _lines_of(text):
            # What is imported and never used is no connection.
            names = [] if is_import else _names_used(line, foreign)
            keys = [(family[path], name) for name in names]
            keys += [("", address) for address in ADDRESS.findall(line)]
            for key in keys:
                end = owner.get(key, path)
                is_address = key[0] == ""
                if end == path or not (is_address or _can_see(path, end, imported[path])):
                    continue
                name = key[1]
                is_call = is_address or _is_called(name, line)
                link = links.setdefault((path, end), Link(path, end))
                if name not in link.names:
                    link.names.append(name)
                if not link.line or (is_call and not link.is_call):
                    link.line, link.is_call = number, is_call
    return sorted(links.values(), key=lambda link: len(link.names), reverse=True)


def uses(cited: str, start: SourceFile, end_files: list[SourceFile]) -> bool:
    """Do these lines of `start` contain a name that one of the other files defines, or an
    address that it contains?

    Unlike above, others may define it too. So this is only a proof together with someone
    who has read the code and says that these lines use those files.
    """
    foreign = _foreign_modules(start.text, [file.path for file in end_files])
    imported = _imported_words(_without_comments(start.text))
    addresses = ADDRESS.findall(cited)
    if any(address in file.text for address in addresses for file in end_files):
        return True
    lines = _lines_of(_without_comments(cited))
    used = {
        name
        for _, line, is_import in lines
        if not is_import
        for name in _names_used(line, foreign)
    }
    return any(
        used & _definitions(_without_comments(file.text))
        for file in end_files
        if _family(file.path) == _family(start.path)
        and _can_see(start.path, file.path, imported)
    )


def main_definition(file: SourceFile) -> int:
    """The line of the first class or function, or 1 if there is none."""
    text = _without_comments(file.text)
    match = DEFINITION.search(text)
    return text.count("\n", 0, match.end()) + 1 if match else 1


def _find_owners(
    code: dict[str, str], definitions: dict[str, set[str]], family: dict[str, str]
) -> dict[tuple[str, str], str]:
    """(Language, name) -> the only file that defines it. Addresses have no language."""
    defined_in: dict[tuple[str, str], set[str]] = defaultdict(set)
    for path, text in code.items():
        for name in definitions[path]:
            defined_in[family[path], name].add(path)
        for match in ROUTE.finditer(text):
            if address := ADDRESS.match(f'"{match[1]}'):
                defined_in["", address[1]].add(path)
    return {key: paths.pop() for key, paths in defined_in.items() if len(paths) == 1}


def _definitions(text: str) -> set[str]:
    names = {match[match.lastindex] for match in DEFINITION.finditer(text)}
    return {
        name
        for name in names
        if len(name) >= MIN_NAME_LENGTH
        and name.lower() not in COMMON
        and name not in BUILT_IN
        and not name.startswith("__")  # Python's own, such as __init__
    }


def _names_used(line: str, foreign: set[str]) -> list[str]:
    """The names in a line that can point to another file.

    Not `HandlerFunc` in `http.HandlerFunc`, which belongs to another project. And names in
    lower case only if they are called: otherwise they are mostly variables or fields.
    """
    line = STRING.sub("", DEFINED_NAME.sub("", line))
    parts = re.findall(r"(?:(\w+)\.)?(\w+)", line)
    return [
        name
        for owner, name in parts
        if owner not in foreign
        and (name.lstrip("_")[:1].isupper() or _is_called(name, line))
    ]


def _is_called(name: str, line: str) -> bool:
    return re.search(rf"(?:\b{name}\(|<{name}\b)", line) is not None


def _can_see(start: str, end: str, imported: set[str]) -> bool:
    """In these languages, a file can only use what it imports."""
    if _family(start) not in ("Python", "JavaScript"):
        return True
    parts = end.split("/")
    names = {parts[-1].split(".")[0], *parts[-2:-1]}
    return not names.isdisjoint(imported)


def _imported_words(text: str) -> set[str]:
    lines = [line for _, line, is_import in _lines_of(text) if is_import]
    return set(re.findall(r"[\w-]+", "\n".join(lines)))


def _lines_of(text: str) -> Iterator[tuple[int, str, bool]]:
    """Line number, line, and whether it is part of an import."""
    in_import = False
    for number, line in enumerate(text.split("\n"), start=1):
        if len(line) > MAX_LINE_LENGTH:
            continue
        starts_import = bool(IMPORT.match(line) or IMPORT_IN_JS.match(line))
        yield number, line, in_import or starts_import
        # A list of names in brackets can go on over several lines.
        if starts_import and _is_open(line):
            in_import = True
        elif in_import and re.search(r"[)}]", line):
            in_import = False


def _foreign_modules(text: str, paths: Iterable[str]) -> set[str]:
    """Imported modules that are not a file or folder of this repo."""
    own = {part.split(".")[0] for path in paths for part in path.split("/")}
    modules = {match[1] or match[2] for match in MODULE.finditer(text)} - own
    return modules | {match[1] or match[2] for match in PACKAGE_IN_JS.finditer(text)}


def _without_comments(text: str) -> str:
    """The lines keep their numbers."""
    text = BLOCK_COMMENT.sub(lambda match: "\n" * match[0].count("\n"), text)
    return "\n".join(LINE_COMMENT.sub("", line) for line in text.split("\n"))


def _family(path: str) -> str:
    language = language_of(path)
    return FAMILIES.get(language, language)


def _is_open(line: str) -> bool:
    return line.count("(") + line.count("{") > line.count(")") + line.count("}")
