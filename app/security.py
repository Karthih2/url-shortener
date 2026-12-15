from collections import OrderedDict, deque
import hashlib
import hmac
import ipaddress
import os
import secrets
from threading import Lock
import time

from fastapi import Depends, Header, HTTPException, Request, status
from fastapi.security import APIKeyHeader, HTTPAuthorizationCredentials, HTTPBearer


api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)
bearer_scheme = HTTPBearer(auto_error=False)


class SlidingWindowRateLimiter:
    """Thread-safe bounded in-memory per-IP sliding-window rate limiter."""

    def __init__(self, max_buckets: int = 10_000) -> None:
        self._hits: OrderedDict[tuple[str, str], deque[float]] = OrderedDict()
        self._max_buckets = max_buckets
        self._lock = Lock()

    def check(self, key: str, client_ip: str, limit: int, window_seconds: int) -> None:
        now = time.monotonic()
        cutoff = now - window_seconds
        bucket_key = (key, client_ip)

        with self._lock:
            timestamps = self._hits.get(bucket_key)
            if timestamps is None:
                if len(self._hits) >= self._max_buckets:
                    self._hits.popitem(last=False)
                timestamps = deque()
                self._hits[bucket_key] = timestamps
            else:
                self._hits.move_to_end(bucket_key)

            while timestamps and timestamps[0] <= cutoff:
                timestamps.popleft()

            if len(timestamps) >= limit:
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Too many requests. Please try again later.",
                    headers={"Retry-After": str(window_seconds)},
                )

            timestamps.append(now)

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


rate_limiter = SlidingWindowRateLimiter()


def get_client_ip(request: Request) -> str:
    if os.getenv("TRUST_PROXY_HEADERS", "false").strip().lower() == "true":
        forwarded_for = request.headers.get("X-Forwarded-For")
        if forwarded_for:
            candidate = forwarded_for.split(",")[-1].strip()
            try:
                ipaddress.ip_address(candidate)
                return candidate
            except ValueError:
                pass
    return request.client.host if request.client else "unknown"


def rate_limit(bucket: str, limit: int, window_seconds: int):
    """Dependency factory enforcing per-IP rate limits when enabled."""

    def _dependency(request: Request) -> None:
        if os.getenv("RATE_LIMIT_ENABLED", "true").lower() == "false":
            return
        rate_limiter.check(bucket, get_client_ip(request), limit, window_seconds)

    return _dependency


def require_admin_api_key(
    header_key: str | None = Depends(api_key_header),
    bearer: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> None:
    """Validate admin access via X-API-Key or Bearer token using constant-time comparison."""
    configured_key = os.getenv("ADMIN_API_KEY", "").strip()
    if not configured_key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Admin API key is not configured on the server.",
        )

    provided_key = header_key or (bearer.credentials if bearer else None)
    if not provided_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
        )

    if not secrets.compare_digest(provided_key, configured_key):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid API key.",
        )


def hash_owner_token(token: str) -> str:
    secret = os.getenv("OWNER_TOKEN_SECRET", "").strip()
    if secret:
        return hmac.new(secret.encode("utf-8"), token.encode("utf-8"), hashlib.sha256).hexdigest()
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def is_valid_admin_request(
    header_key: str | None = Depends(api_key_header),
    bearer: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> bool:
    configured_key = os.getenv("ADMIN_API_KEY", "").strip()
    provided_key = header_key or (bearer.credentials if bearer else None)
    if not provided_key:
        return False
    if not configured_key:
        return False
    if not secrets.compare_digest(provided_key, configured_key):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid API key.",
        )
    return True


def get_owner_token(x_owner_token: str | None = Header(default=None, alias="X-Owner-Token")) -> str | None:
    if x_owner_token is None:
        return None
    cleaned = x_owner_token.strip()
    if len(cleaned) < 16 or any(ch.isspace() or ord(ch) < 32 for ch in cleaned):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid X-Owner-Token: must be at least 16 non-whitespace characters.",
        )
    return cleaned


def require_owner_or_admin(
    url_owner_hash: str | None,
    owner_token: str | None,
    is_admin: bool,
) -> None:
    """Ensure only the link's creator (via X-Owner-Token) or an admin can access or delete it."""
    if is_admin:
        return

    if not owner_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Owner token required.",
        )

    if not url_owner_hash or not secrets.compare_digest(hash_owner_token(owner_token), url_owner_hash):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to access this link.",
        )
