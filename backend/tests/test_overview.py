import time

import pytest

from core.ingest.selection import SourceFile
from core.overview.build import build_overview
from core.overview.models import Overview


def overview(files: dict[str, str]) -> Overview:
    return build_overview(
        [SourceFile(path, text, len(text)) for path, text in sorted(files.items())]
    )


def places(items) -> dict[str, tuple[str, int]]:
    """What an item says -> its file and first line."""
    label = {"Technology": "name", "EntryPoint": "what", "Command": "title"}
    return {
        getattr(item, label[type(item).__name__]): (
            item.source.path,
            item.source.start_line,
        )
        for item in items
    }


# --- Languages and folders ---


def test_languages_count_code_and_not_settings_or_docs():
    result = overview(
        {"a.py": "a = 1\n\nb = 2\nc = 3\n", "b.js": "x\n", "c.json": "{}\n", "d.md": "# d\n"}
    )

    assert [(x.name, x.lines, x.percent) for x in result.languages] == [
        ("Python", 3, 75.0),
        ("JavaScript", 1, 25.0),
    ]


def test_a_repo_without_code_has_an_empty_overview():
    result = overview({"notes.md": "# Notes\n"})

    assert result == Overview(
        languages=[], technologies=[], entry_points=[], commands=[], scripts=[],
        folders=[], package_files=[],
    )  # fmt: skip


def test_folders_have_two_levels_and_skip_empty_ones():
    result = overview(
        {
            "src/shop/cart.py": "a\n",
            "src/shop/pay/card.py": "a\n",
            "src/shop/pay/deep/x.py": "a\n",
            "docs/a.md": "a\n",
            "main.py": "a\n",
        }
    )

    docs, shop = result.folders
    assert (docs.path, docs.purpose, docs.language) == ("docs", "documentation", None)
    assert (shop.path, shop.file_count, shop.language) == ("src/shop", 3, "Python")
    [pay] = shop.folders
    assert (pay.path, pay.file_count, pay.folders) == ("src/shop/pay", 2, [])


# --- Package files ---


def test_npm():
    package = """{
  "name": "shop",
  "keywords": ["express"],
  "devDependencies": {"vitest": "1"},
  "dependencies": {
    "react": "19",
    "left-pad": "1"
  }
}"""
    result = overview({"web/package.json": package})

    assert places(result.technologies) == {
        "React": ("web/package.json", 6),
        "Vitest": ("web/package.json", 4),
    }
    assert [t.only_for_development for t in result.technologies] == [False, True]
    [file] = result.package_files
    assert (file.kind, file.name, file.dependency_count) == ("npm", "shop", 3)


@pytest.mark.parametrize(
    ("path", "text", "name", "line"),
    [
        ("pyproject.toml", '[project]\nname="a"\ndependencies = [\n "Flask[async]>=3",\n]', "Flask", 4),
        ("pyproject.toml", '[tool.poetry]\n[tool.poetry.dependencies]\ndjango = "5"', "Django", 3),
        ("pyproject.toml", '[dependency-groups]\ndev = ["pytest"]', "pytest", 2),
        ("requirements.txt", "# web\n-r x.txt\nfastapi==1 # api", "FastAPI", 3),
        ("requirements/dev.txt", "google_genai", "Google Gen AI", 1),
        ("setup.py", 'setup(\n  name="a",\n  install_requires=["click"])', "Click", 3),
        ("go.mod", "module x\nrequire (\n\tgithub.com/labstack/echo/v4 v4.1.0\n)", "Echo", 3),
        ("go.mod", "module x\n\nrequire github.com/spf13/cobra v1.0.0", "Cobra", 3),
        ("Cargo.toml", '[dependencies]\ntokio = { version = "1" }', "Tokio", 2),
        ("Cargo.toml", "[dependencies.serde]\nversion = '1'", "Serde", 1),
        ("Gemfile", "source 'x'\ngem 'rails', '~> 8'", "Ruby on Rails", 2),
        ("composer.json", '{"require": {"php": "8",\n"laravel/framework": "12"}}', "Laravel", 2),
        ("pom.xml", "<a>\n<artifactId>spring-boot-starter-web</artifactId>", "Spring Boot", 2),
        ("build.gradle.kts", 'plugins {\n id("org.springframework.boot") }', "Spring Boot", 2),
        ("App.csproj", '<Project Sdk="Microsoft.NET.Sdk.Web">', "ASP.NET Core", 1),
        ("pubspec.yaml", "dependencies:\n  flutter:\n    sdk: flutter", "Flutter", 2),
        ("mix.exs", 'defp deps do\n {:phoenix, "~> 1"}', "Phoenix", 2),
        ("Dockerfile", "FROM x", "Docker", 1),
        (".github/workflows/ci.yml", "on: push", "GitHub Actions", 1),
    ],
)  # fmt: skip
def test_recognizes_technologies_with_their_line(path, text, name, line):
    assert places(overview({path: text}).technologies) == {name: (path, line)}


def test_go_leaves_out_what_the_dependencies_need():
    text = "module x\nrequire (\n\tgithub.com/spf13/cobra v1.0.0 // indirect\n)"

    assert overview({"go.mod": text}).technologies == []


def test_what_one_package_needs_for_real_is_not_called_a_development_tool():
    result = overview(
        {
            "package.json": '{"devDependencies": {"react": "19"}}',
            "web/package.json": '{"dependencies": {"react": "19"}}',
        }
    )

    [react] = result.technologies
    assert (react.only_for_development, react.source.path) == (False, "web/package.json")


def test_a_project_is_not_built_with_itself():
    text = '[project]\nname = "Flask"\n[dependency-groups]\ntests = ["flask[async]"]'

    assert overview({"pyproject.toml": text}).technologies == []


def test_examples_and_tests_say_nothing_about_the_project():
    side = '{"name": "x", "bin": "x.js", "dependencies": {"react": "19"}}'
    files = {"a.py": "a = 1", "examples/x/package.json": side, "tests/package.json": side}

    result = overview(files | {"examples/x/x.js": "x", "tests/x.js": "x"})

    assert (result.technologies, result.entry_points, result.package_files) == ([], [], [])


@pytest.mark.parametrize(
    ("path", "text"),
    [
        ("package.json", "{"),
        ("package.json", "[" * 100_000),
        ("package.json", '["not", "a", "package"]'),
        ("package.json", '{"dependencies": ["react"], "scripts": 1, "bin": 2, "main": 3}'),
        ("package.json", '{"name": {}, "scripts": {"a": null}, "bin": {"a": null}}'),
        ("pyproject.toml", "[project"),
        ("pyproject.toml", 'project = 1\ntool = "x"'),
        ("pyproject.toml", '[project]\nname = 1\ndependencies = [1]\nscripts = {a = 1}'),
        ("Cargo.toml", "dependencies = 1\nworkspace = 1\npackage = 1"),
        ("setup.py", "def broken(:"),
        ("composer.json", '{"require": 1}'),
    ],
)  # fmt: skip
def test_broken_package_files_do_no_harm(path, text):
    result = overview({path: text})

    assert (result.technologies, result.entry_points, result.scripts) == ([], [], [])


# --- Where it starts ---


@pytest.mark.parametrize(
    ("files", "what", "place"),
    [
        (
            {"pyproject.toml": '[project]\nname="a"\nscripts = {shop = "shop.cli:main"}',
             "src/shop/cli.py": "import x\n\ndef main():\n"},
            "Command `shop`", ("src/shop/cli.py", 3),
        ),
        (
            {"package.json": '{"name": "@me/shop", "bin": "./cli.js"}', "cli.js": "x"},
            "Command `shop`", ("cli.js", 1),
        ),
        (
            {"p/package.json": '{"name": "shop", "main": "lib"}', "p/lib/index.js": "x"},
            "What you get when you import `shop`", ("p/lib/index.js", 1),
        ),
        (
            {"package.json": '{"name": "shop"}', "index.js": "x"},
            "What you get when you import `shop`", ("index.js", 1),
        ),
        (
            {"package.json": '{"dependencies": {"next": "16"}}', "app/(x)/page.tsx": "x",
             "app/[id]/page.tsx": "x"},
            "Home page of the website", ("app/(x)/page.tsx", 1),
        ),
        (
            {"web/index.html": '<script type="module" src="/src/main.tsx"></script>',
             "web/src/main.tsx": "x"},
            "Starts the website", ("web/src/main.tsx", 1),
        ),
        ({"api/main.py": "import x\napp = FastAPI(\n"}, "Creates the FastAPI app", ("api/main.py", 2)),
        ({"run.py": "x\nif __name__ == '__main__':\n"}, "Python script", ("run.py", 2)),
        ({"shop/__main__.py": "x\n"}, "Runs with `python -m shop`", ("shop/__main__.py", 1)),
        ({"cmd/shop/main.go": "package main\n\nfunc main() {"}, "Program `shop`", ("cmd/shop/main.go", 3)),
        ({"main.go": "package main\nfunc main() {"}, "Program", ("main.go", 2)),
        (
            {"Cargo.toml": '[package]\nname="shop"', "src/main.rs": "x\nfn main() {",
             "build.rs": "fn main() {"},
            "Program `shop`", ("src/main.rs", 2),
        ),
        (
            {"src/main/java/org/samples/App.java": "x\n  public static void main(String[] a) {"},
            "Program", ("src/main/java/org/samples/App.java", 2),
        ),
        ({"kilo.c": "\nint main(int argc)"}, "Program", ("kilo.c", 2)),
        ({"server.js": "x\napp.listen(80)"}, "Starts a web server", ("server.js", 2)),
        ({"public/index.php": "<?php"}, "Answers every web request", ("public/index.php", 1)),
    ],
)  # fmt: skip
def test_finds_where_a_program_starts(files, what, place):
    assert places(overview(files).entry_points) == {what: place}


def test_files_outside_the_repo_are_never_named():
    text = '{"name": "x", "main": "../../etc/passwd", "bin": "https://evil.example/x.js"}'

    assert overview({"package.json": text, "a.js": "x"}).entry_points == []


def test_what_package_files_name_comes_first_and_scripts_last():
    result = overview(
        {
            "a.py": "if __name__ == '__main__':",
            "deep/inside/api.py": "app = Flask(__name__)",
            "package.json": '{"name": "x", "main": "z/z.js"}',
            "z/z.js": "x",
        }
    )

    assert [entry.source.path for entry in result.entry_points] == [
        "z/z.js",
        "deep/inside/api.py",
        "a.py",
    ]


# --- How to run it ---


def test_commands_come_from_the_readme_with_their_heading():
    readme = """# Shop

```python
import shop
```

## [Install](https://example.com) `it`

```bash
cd shop
npm install
```

## Donate

```sh
echo thanks
```
"""
    [command] = overview({"README.md": readme}).commands

    assert (command.title, command.text) == ("Install it", "cd shop\nnpm install")
    assert (command.source.start_line, command.source.end_line) == (10, 11)


def test_output_is_left_out_when_commands_have_a_prompt():
    readme = "# Run\n```\n$ shop start\n * Running on port 80\n$ shop stop\n```\n"

    [command] = overview({"README.md": readme}).commands

    assert command.text == "shop start\nshop stop"


def test_all_commands_are_shown_if_no_heading_is_about_running():
    [command] = overview({"README": "```sh\nshop\n```"}).commands

    assert (command.title, command.text) == ("README", "shop")


def test_restructured_text():
    readme = """Shop
====

Install
~~~~~~~

.. code-block:: console

    $ pip install shop

After it.
"""
    [command] = overview({"README.rst": readme}).commands

    assert (command.title, command.text) == ("Install", "pip install shop")
    assert (command.source.start_line, command.source.end_line) == (9, 9)


@pytest.mark.parametrize(
    ("path", "text"),
    [
        ("README.md", "# Run\n```bash"),
        ("README.md", "# Run\n```bash\n\n```"),
        ("README.md", "# Run\n```\n$ \n```"),
        ("README.rst", "Run\n===\n.. code-block:: bash"),
    ],
)
def test_empty_blocks_are_left_out(path, text):
    assert [c for c in overview({path: text}).commands if not c.text] == []


def test_scripts_of_npm_and_make():
    package = '{"name": "dev",\n"scripts": {\n"dev": "vite",\n"test": "vitest"}}'
    makefile = "X := 1\n.PHONY: all\nall: build\n\nbuild: a.o\n\t@echo hi\n\tcc a.c\na.o:\n\tcc\n"

    result = overview({"web/package.json": package, "Makefile": makefile})

    assert places(result.scripts) == {
        "npm run dev": ("web/package.json", 3),
        "npm run test": ("web/package.json", 4),
        "make all": ("Makefile", 3),
        "make build": ("Makefile", 5),
    }
    assert result.scripts[-1].text == "echo hi\ncc a.c"
    assert result.scripts[-1].source.end_line == 7


@pytest.mark.parametrize(
    "text",
    ["\n" * 200_000, " " * 200_000, "# " + " #" * 100_000, "<script " * 25_000, "a " * 100_000]
    + ['id' + " " * 200_000, "[" * 200_000, "```\n" * 50_000, "'a:" * 60_000],
    ids=range(9),
)  # fmt: skip
def test_no_file_can_keep_the_server_busy(text):
    names = ["README.md", "README.rst", "Makefile", "a.py", "a.java", "a.cs", "a.go", "a.html"]
    packages = ["pyproject.toml", "go.mod", "Cargo.toml", "build.gradle", "pom.xml", "setup.py"]

    started = time.process_time()
    overview({name: text for name in names + packages})

    assert time.process_time() - started < 2
