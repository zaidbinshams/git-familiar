"""Turns problems into answers that the website and the visitor understand."""

import logging

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.models import ErrorResponse
from app.rate_limit import TooManyRequests
from core.guide.write import GuideNotVerified
from core.ingest import errors as ingest
from core.providers import base as providers
from core.storage import StorageError

logger = logging.getLogger(__name__)


class RepoNotIndexed(Exception):
    def __init__(self):
        super().__init__("This repo has not been indexed yet.")


class RepoNotReady(Exception):
    def __init__(self):
        super().__init__("This repo is still being indexed. Try again in a few minutes.")


class IssueNotFound(Exception):
    def __init__(self):
        super().__init__(
            "This issue is not in the list any more. Someone may have closed it or started"
            " to work on it."
        )


class FileNotRead(Exception):
    def __init__(self):
        super().__init__("This file is not among the files that were read.")


class RepoUpdated(Exception):
    def __init__(self):
        super().__init__(
            "This repo has been updated since this answer, so the lines may have moved."
            " GitHub still has the version that the answer is about."
        )


# Error class -> HTTP status and the code the website can check. A class that is not
# listed uses the entry of its parent class.
KNOWN_ERRORS: dict[type[Exception], tuple[int, str]] = {
    RepoNotIndexed: (404, "repo_not_indexed"),
    IssueNotFound: (404, "issue_not_found"),
    FileNotRead: (404, "file_not_read"),
    RepoNotReady: (409, "repo_not_ready"),
    RepoUpdated: (409, "repo_updated"),
    TooManyRequests: (429, "too_many_requests"),
    ingest.InvalidRepoUrl: (400, "invalid_repo_url"),
    ingest.RepoNotFound: (404, "repo_not_found"),
    ingest.RepoTooLarge: (422, "repo_too_large"),
    ingest.NothingToRead: (422, "nothing_to_read"),
    ingest.IngestError: (502, "github_unavailable"),
    GuideNotVerified: (502, "guide_not_verified"),
    providers.DailyQuotaReached: (503, "ai_quota_reached"),
    providers.ProviderBusy: (503, "ai_busy"),
    providers.ProviderError: (502, "ai_unavailable"),
    StorageError: (503, "storage_unavailable"),
}


def describe(error: Exception) -> tuple[int, ErrorResponse]:
    """Return the HTTP status and the answer for an error."""
    if isinstance(error, StorageError):
        # Visitors only read that it doesn't work. The reason is for whoever runs this.
        logger.error("Database problem: %r", error.__cause__ or error)
    for error_class in type(error).__mro__:
        if error_class in KNOWN_ERRORS:
            status, code = KNOWN_ERRORS[error_class]
            return status, ErrorResponse(code=code, message=str(error))
    # Not expected, so it may contain details that are not for visitors.
    logger.error("Unexpected error", exc_info=error)
    message = "Something went wrong on our side. Try again later."
    return 500, ErrorResponse(code="internal_error", message=message)


def add_error_handlers(app: FastAPI) -> None:
    def handle(_: Request, error: Exception) -> JSONResponse:
        status, body = describe(error)
        return JSONResponse(body.model_dump(), status)

    for error_class in KNOWN_ERRORS:
        app.add_exception_handler(error_class, handle)
