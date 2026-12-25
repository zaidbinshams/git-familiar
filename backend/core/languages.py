"""Recognizes the language of a file from its name."""

from pathlib import PurePosixPath

OTHER = "Other"

BY_ENDING = {
    ".py": "Python", ".pyi": "Python",
    ".js": "JavaScript", ".mjs": "JavaScript", ".cjs": "JavaScript", ".jsx": "JavaScript",
    ".ts": "TypeScript", ".mts": "TypeScript", ".cts": "TypeScript", ".tsx": "TypeScript",
    ".vue": "Vue", ".svelte": "Svelte", ".astro": "Astro",
    ".html": "HTML", ".htm": "HTML", ".css": "CSS", ".scss": "CSS", ".sass": "CSS", ".less": "CSS",
    ".java": "Java", ".kt": "Kotlin", ".kts": "Kotlin", ".scala": "Scala", ".groovy": "Groovy",
    ".gradle": "Groovy", ".clj": "Clojure",
    ".c": "C", ".h": "C", ".cc": "C++", ".cpp": "C++", ".cxx": "C++", ".hpp": "C++",
    ".cs": "C#", ".fs": "F#", ".go": "Go", ".rs": "Rust", ".zig": "Zig", ".swift": "Swift",
    ".m": "Objective-C", ".dart": "Dart",
    ".rb": "Ruby", ".erb": "Ruby", ".php": "PHP", ".pl": "Perl", ".lua": "Lua", ".r": "R",
    ".jl": "Julia", ".ex": "Elixir", ".exs": "Elixir", ".erl": "Erlang", ".hs": "Haskell",
    ".ml": "OCaml",
    ".sh": "Shell", ".bash": "Shell", ".zsh": "Shell", ".ps1": "PowerShell",
    ".sql": "SQL", ".graphql": "GraphQL", ".proto": "Protocol Buffers", ".tf": "Terraform",
    ".md": "Markdown", ".mdx": "Markdown", ".rst": "reStructuredText", ".tex": "TeX",
    ".json": "JSON", ".jsonc": "JSON", ".yml": "YAML", ".yaml": "YAML", ".toml": "TOML",
    ".xml": "XML", ".ini": "INI", ".cfg": "INI",
}

BY_NAME = {
    "makefile": "Makefile", "gemfile": "Ruby", "rakefile": "Ruby", "jenkinsfile": "Groovy",
    "cmakelists.txt": "CMake", "go.mod": "Go",
}


def language_of(path: str) -> str:
    file = PurePosixPath(path.lower())
    # Also Dockerfile.dev and api.Dockerfile.
    if "dockerfile" in file.name.split("."):
        return "Dockerfile"
    return BY_NAME.get(file.name) or BY_ENDING.get(file.suffix, OTHER)
