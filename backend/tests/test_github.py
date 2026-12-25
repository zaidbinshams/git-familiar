import asyncio

import httpx2
import pytest

from core.ingest.errors import (
    GitHubUnavailable,
    InvalidRepoUrl,
    RepoNotFound,
    RepoTooLarge,
)
from core.ingest.github import Download, RepoName, download_repo, parse_repo_url
from core.settings import Limits

COMMIT = "a" * 40


@pytest.mark.parametrize(
    "text",
    [
        "https://github.com/octocat/hello.world",
        "http://www.github.com/octocat/hello.world/",
        "github.com/octocat/hello.world",
        "GitHub.com/octocat/hello.world",
        "https://github.com/octocat/hello.world.git",
        "https://github.com/octocat/hello.world/tree/main/src?tab=readme#top",
        "git@github.com:octocat/hello.world.git",
        "  octocat/hello.world  ",
    ],
)
def test_accepts_the_usual_ways_to_write_a_repo(text):
    assert parse_repo_url(text) == RepoName("octocat", "hello.world")


@pytest.mark.parametrize(
    "text",
    [
        "",
        "octocat",
        "https://github.com/octocat",
        "https://gitlab.com/octocat/hello",
        "https://github.com.evil.example/octocat/hello",
        "https://github.com@evil.example/octocat/hello",
        "octocat/..",
        "octocat/he llo",
        "-octocat/hello",
        "https://[broken/octocat/hello",
    ],
)
def test_rejects_anything_else(text):
    with pytest.raises(InvalidRepoUrl):
        parse_repo_url(text)


def download(answer, limits: Limits = Limits()) -> Download:
    """Run download_repo with a function that answers instead of GitHub."""
    transport = httpx2.MockTransport(answer)
    return asyncio.run(download_repo(RepoName("Old", "Name"), limits, transport))


def redirect_then(content: bytes):
    """Like GitHub: send the visitor to the archive of one exact commit."""

    def answer(request: httpx2.Request) -> httpx2.Response:
        if request.url.host == "github.com":
            assert request.url.path == "/Old/Name/archive/HEAD.tar.gz"
            target = f"https://codeload.github.com/new/name/tar.gz/{COMMIT}"
            return httpx2.Response(302, headers={"Location": target})
        return httpx2.Response(200, content=content)

    return answer


def test_download_returns_official_name_and_commit():
    result = download(redirect_then(b"archive"))

    assert result.repo == RepoName("new", "name")
    assert result.commit == COMMIT
    assert result.archive == b"archive"


def test_download_stops_at_the_size_limit():
    limits = Limits(max_download_bytes=10)

    assert download(redirect_then(b"x" * 10), limits).archive == b"x" * 10
    with pytest.raises(RepoTooLarge):
        download(redirect_then(b"x" * 11), limits)


@pytest.mark.parametrize(
    ("status", "error"),
    [(404, RepoNotFound), (429, GitHubUnavailable), (500, GitHubUnavailable)],
)
def test_github_errors_are_explained(status, error):
    with pytest.raises(error):
        download(lambda _: httpx2.Response(status))


def test_unexpected_address_is_an_error():
    with pytest.raises(GitHubUnavailable):
        download(lambda _: httpx2.Response(200, content=b"a login page"))


def test_lost_connection_is_explained():
    def fail(request):
        raise httpx2.ConnectError("no internet", request=request)

    with pytest.raises(GitHubUnavailable):
        download(fail)
