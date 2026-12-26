"""The shape of an overview. Everything in it is found by plain code, without any AI."""

from pydantic import BaseModel, Field

from core.answers.models import Citation


class Language(BaseModel):
    name: str
    lines: int = Field(description="Without blank lines, settings and docs")
    percent: float


class Technology(BaseModel):
    name: str
    what: str = Field(examples=["web framework"])
    only_for_development: bool = Field(description="Such as a tool for tests")
    source: Citation


class PackageFile(BaseModel):
    """A file that names the project and what it depends on, such as package.json."""

    kind: str = Field(examples=["npm"])
    name: str | None
    dependency_count: int
    source: Citation


class EntryPoint(BaseModel):
    what: str = Field(examples=["Command `flask`"])
    source: Citation


class Command(BaseModel):
    title: str = Field(description="A heading of the README, or `npm run dev`")
    text: str
    source: Citation


class Folder(BaseModel):
    path: str
    file_count: int = Field(description="Files that were read, also in its subfolders")
    language: str | None = Field(description="What most of its code is written in")
    purpose: str | None = Field(description="Only for well-known names, such as docs")
    folders: list["Folder"] = []


class Overview(BaseModel):
    languages: list[Language]  # Most used first
    technologies: list[Technology]
    entry_points: list[EntryPoint]  # Most telling first
    commands: list[Command]  # From the README and the guide for contributors
    scripts: list[Command]  # From package.json and Makefiles
    folders: list[Folder]
    package_files: list[PackageFile]
