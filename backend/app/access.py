"""Decides who may use the API, and tells visitors apart."""

import secrets
from typing import Annotated

from fastapi import Depends, FastAPI, Request, Response
from fastapi.responses import JSONResponse

from app.config import settings
from app.models import ErrorResponse


def require_proxy_secret(app: FastAPI) -> None:
    """Turn away requests that did not come through our own website.

    The health check stays open for Render, and so do the API docs. Without a secret in
    the settings, as while developing, everything is open.
    """

    @app.middleware("http")
    async def check(request: Request, call_next) -> Response:
        expected = settings.proxy_secret.get_secret_value()
        path = request.url.path
        is_protected = path.startswith("/api/") and path != "/api/health"
        if expected and is_protected:
            given = request.headers.get("x-proxy-secret", "")
            # Takes equally long for any wrong value, so timing gives nothing away.
            if not secrets.compare_digest(given.encode(), expected.encode()):
                body = ErrorResponse(code="forbidden", message="Please use the website.")
                return JSONResponse(body.model_dump(), 403)
        return await call_next(request)


def get_visitor(request: Request) -> str:
    """The visitor's IP address.

    Once deployed, every request comes from Cloudflare, which passes on the real address.
    That header is only trusted together with the secret. Otherwise anyone could write
    any address in it.
    """
    if settings.proxy_secret.get_secret_value():
        return request.headers.get("x-visitor-ip", "unknown")
    return request.client.host if request.client else "unknown"


VisitorDep = Annotated[str, Depends(get_visitor)]
