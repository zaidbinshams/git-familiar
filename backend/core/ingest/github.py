"""Finds a public repo from its link and downloads it as one compressed archive.

No GitHub token is used here, so a private repo can never be downloaded by accident.
"""

import asyncio
import re
from dataclasses import dataclass
from urllib.parse import urlsplit

import httpx2

from core.ingest.errors import (
    GitHubUnavailable,
    InvalidRepoUrl,
    RepoNotFound,
    RepoTooLarge,
)
from core.settings import Limits

OWNER_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,38}")
NAME_PATTERN = re.compile(r"[A-Za-z0-9._-]{1,100}")
SSH_PREFIX = "git@github.com:"

# Where GitHub sends us in the end: /owner/name/tar.gz/commit
ARCHIVE_PATH = re.compile(r"/([^/]+)/([^/]+)/tar\.gz/([0-9a-f]{40,64})")


@dataclass(frozen=True)
class RepoName:
    owner: str
    name: str

    def __str__(self) -> str:
        return f"{self.owner}/{self.name}"


@dataclass(frozen=True)
class Download:
    repo: RepoName  # As GitHub spells it, also after the repo was renamed
    commit: str
    archive: bytes


def parse_repo_url(text: str) -> RepoName:
    """Accept a github.com link, `owner/name` or an SSH address.

    Links to a file, folder or branch work too, but only the repo is used.
    """
    text = text.strip()
    if text.startswith(SSH_PREFIX):
        path = text.removeprefix(SSH_PREFIX)
    elif "://" in text or text.lower().startswith(("github.com/", "www.github.com/")):
        path = _path_of_link(text)
    else:
        path = text

    parts = path.strip("/").split("/")
    owner = parts[0]
    name = parts[1].removesuffix(".git") if len(parts) > 1 else ""
    if (
        not OWNER_PATTERN.fullmatch(owner)
        or not NAME_PATTERN.fullmatch(name)
        or name in (".", "..")
    ):
        raise _invalid_url()
    return RepoName(owner, name)


def _path_of_link(text: str) -> str:
    try:
        url = urlsplit(text if "://" in text else f"https://{text}")
        host = url.hostname
    except ValueError:
        raise _invalid_url() from None
    if host not in ("github.com", "www.github.com"):
        raise _invalid_url()
    return url.path


def _invalid_url() -> InvalidRepoUrl:
    return InvalidRepoUrl(
        "Enter a link to a GitHub repo, such as https://github.com/owner/name."
    )


async def download_repo(
    repo: RepoName,
    limits: Limits,
    transport: httpx2.AsyncBaseTransport | None = None,
) -> Download:
    """Download the newest commit of the default branch.

    Tests pass their own `transport`, which answers instead of GitHub.
    """
    # HEAD means the newest commit of the default branch, whatever its name is.
    url = f"https://github.com/{repo}/archive/HEAD.tar.gz"
    try:
        async with (
            asyncio.timeout(limits.download_timeout_seconds),
            # No limit per step: GitHub can be silent for a while before it sends a
            # large repo. The limit above covers everything together.
            httpx2.AsyncClient(
                follow_redirects=True, timeout=None, transport=transport
            ) as client,
            client.stream("GET", url) as response,
        ):
            _check_status(response.status_code, repo)
            found = ARCHIVE_PATH.fullmatch(response.url.path)
            if not found:
                raise GitHubUnavailable("GitHub gave an unexpected answer.")
            owner, name, commit = found.groups()
            archive = await _read_with_limit(response, limits.max_download_bytes)
    except (httpx2.HTTPError, TimeoutError) as error:
        raise GitHubUnavailable(
            "Downloading from GitHub failed or took too long. Try again in a minute."
        ) from error
    return Download(RepoName(owner, name), commit, archive)


def _check_status(status: int, repo: RepoName) -> None:
    if status == 404:
        raise RepoNotFound(
            f"There is no public repo at github.com/{repo}, or it is empty."
        )
    if status == 429:
        raise GitHubUnavailable("GitHub is limiting downloads. Try again later.")
    if status != 200:
        raise GitHubUnavailable(f"GitHub answered with status {status}.")


async def _read_with_limit(response: httpx2.Response, max_bytes: int) -> bytes:
    """Stop as soon as the limit is passed. GitHub doesn't say the size up front."""
    data = bytearray()
    async for part in response.aiter_bytes():
        data += part
        if len(data) > max_bytes:
            raise RepoTooLarge(
                "This repo is too large: its download is over"
                f" {max_bytes // 1_000_000} MB."
            )
    return bytes(data)
