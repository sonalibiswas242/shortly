"""Request/response models. FastAPI uses these for validation + docs."""

from typing import Optional

from pydantic import BaseModel, HttpUrl, field_validator


class ShortenRequest(BaseModel):
    url: HttpUrl
    alias: Optional[str] = None

    @field_validator("alias")
    @classmethod
    def validate_alias(cls, v):
        if v is None:
            return v
        if not v.isalnum() or len(v) > 32:
            raise ValueError("alias must be alphanumeric and at most 32 characters")
        return v


class ShortenResponse(BaseModel):
    code: str
    short_url: str
    long_url: str


class StatsResponse(BaseModel):
    code: str
    long_url: str
    clicks: int
    created_at: str
