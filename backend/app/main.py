"""FastAPI entry point: creates the app and defines its routes."""

from typing import Literal

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from app.config import settings

app = FastAPI(
    title="Git Familiar API",
    description="Onboarding maps and cited answers for public GitHub repos.",
    version="0.1.0",
)

# Browsers block calls between different origins unless the API allows them.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)


class Health(BaseModel):
    status: Literal["ok"] = "ok"


@app.get("/api/health", summary="Check that the API is running")
def health() -> Health:
    return Health()
