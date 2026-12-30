"""Shared API response schemas."""

from typing import Any

from pydantic import BaseModel

class HealthResponse(BaseModel):

    status: str = "ok"

    service: str

    environment: str

    stripe_api_version: str

    bakong_base_url: str

class ErrorResponse(BaseModel):

    error: str

    message: str

    details: dict[str, Any] | list[Any] | None = None
