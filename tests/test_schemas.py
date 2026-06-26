import pytest
from pydantic import ValidationError

from app.schemas import ShortenRequest


def test_alias_optional():
    req = ShortenRequest(url="https://example.com")
    assert req.alias is None


def test_valid_alias():
    req = ShortenRequest(url="https://example.com", alias="myLink123")
    assert req.alias == "myLink123"


def test_rejects_non_alphanumeric_alias():
    with pytest.raises(ValidationError):
        ShortenRequest(url="https://example.com", alias="my/link")


def test_rejects_too_long_alias():
    with pytest.raises(ValidationError):
        ShortenRequest(url="https://example.com", alias="a" * 33)
