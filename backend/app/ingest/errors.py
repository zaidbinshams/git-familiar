"""What can go wrong while fetching a repo. The messages are shown to the visitor."""


class IngestError(Exception):
    """The repo could not be fetched."""


class InvalidRepoUrl(IngestError):
    """The input is not a link to a GitHub repo."""


class RepoNotFound(IngestError):
    """There is no such public repo, or it is empty."""


class RepoTooLarge(IngestError):
    """The repo is over one of the limits in limits.py."""


class NothingToRead(IngestError):
    """Every file in the repo was skipped."""


class GitHubUnavailable(IngestError):
    """GitHub could not be reached or gave an unexpected answer."""
