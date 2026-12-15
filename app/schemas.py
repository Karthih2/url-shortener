import ipaddress
import os
from datetime import datetime, timezone
from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_validator

RESERVED_CUSTOM_URLS = frozenset({
    "api",
    "health",
    "docs",
    "redoc",
    "openapi",
    "admin",
    "static",
    "assets",
})


class URLCreate(BaseModel):
    original_url: HttpUrl
    expiration_date: datetime | None = None
    custom_url: str | None = Field(
        default=None,
        min_length=3,
        max_length=10,
        pattern=r"^[a-zA-Z0-9_-]+$"
    )

    @field_validator("original_url")
    @classmethod
    def validate_safe_target_url(cls, value: HttpUrl) -> HttpUrl:
        host = (value.host or "").rstrip(".").lower()
        if not host:
            raise ValueError("URL must include a valid host")

        if host == "localhost" or host.endswith((".localhost", ".local", ".internal")):
            raise ValueError("Local or internal URLs are not allowed")

        stripped_host = host.strip("[]")
        try:
            ip = ipaddress.ip_address(stripped_host)
        except ValueError:
            ip = None

        if ip is not None and (
            ip.is_private
            or ip.is_loopback
            or ip.is_link_local
            or ip.is_multicast
            or ip.is_reserved
            or ip.is_unspecified
        ):
            raise ValueError("Private or non-routable IP addresses are not allowed")

        app_hosts = {
            h.strip().lower()
            for h in os.getenv("APP_HOST", "").split(",")
            if h.strip()
        }
        if host in app_hosts:
            raise ValueError("Cannot shorten a URL pointing to this service")

        return value

    @field_validator("expiration_date")
    @classmethod
    def normalize_expiration_utc(cls, value: datetime | None) -> datetime | None:
        if value is not None and value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value

    @field_validator("custom_url")
    @classmethod
    def validate_reserved_custom_url(cls, value: str | None) -> str | None:
        if value is not None and value.lower() in RESERVED_CUSTOM_URLS:
            raise ValueError("This custom URL is reserved")
        return value

class URLResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    original_url: HttpUrl
    short_url: str
    created_at: datetime
    expiration_date: datetime | None = None
    custom_url: str | None = None


class AnalyticsResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    short_url: str
    click_count: int
    last_accessed: datetime | None = None
    geo_location: str | None = None

# Response schema for listing all URLs with click counts
class URLListResponse(URLResponse):
    click_count: int