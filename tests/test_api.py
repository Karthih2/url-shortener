
import pytest

from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from sqlalchemy.exc import IntegrityError

from app.main import app
from app.database import Base, get_db
from app.models import URL, Analytics
from app.security import rate_limiter
from app.services import generate_unique_short_code, save_url

TEST_ADMIN_KEY = "test-admin-secret-key"
ADMIN_HEADERS = {"X-API-Key": TEST_ADMIN_KEY}
OWNER_A_HEADERS = {"X-Owner-Token": "person-a-owner-token-123456"}
OWNER_B_HEADERS = {"X-Owner-Token": "person-b-owner-token-654321"}


# Create an isolated in-memory SQLite database
test_engine = create_engine(
    "sqlite://",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool
)

TestingSessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=test_engine
)


# Create a database session for direct test operations
@pytest.fixture
def db_session():
    Base.metadata.create_all(bind=test_engine)

    db = TestingSessionLocal()

    try:
        yield db
    finally:
        db.close()
        Base.metadata.drop_all(bind=test_engine)


# Provide a separate database session for API requests
def override_get_db():
    db = TestingSessionLocal()

    try:
        yield db
    finally:
        db.close()


# Create an API test client
@pytest.fixture
def client(db_session, monkeypatch):
    monkeypatch.setenv("ADMIN_API_KEY", TEST_ADMIN_KEY)
    rate_limiter.reset()
    app.dependency_overrides[get_db] = override_get_db

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()
    rate_limiter.reset()


# 1. Health Check
def test_health_check(client):
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "healthy"


# 2. API Root
def test_api_root(client):
    response = client.get("/api")

    assert response.status_code == 200


# 3. Invalid URL
def test_invalid_url(client):
    response = client.post(
        "/api/shorten",
        json={"original_url": "not-a-valid-url"}
    )

    assert response.status_code == 422


# 4. Create URL
def test_create_url(client):
    response = client.post(
        "/api/shorten",
        json={"original_url": "https://www.wikipedia.org"}
    )

    assert response.status_code == 201

    data = response.json()

    assert data["original_url"] == "https://www.wikipedia.org/"
    assert len(data["short_url"]) == 10


# 5. Duplicate Original URL
def test_duplicate_original_url(client):
    payload = {
        "original_url": "https://www.python.org/"
    }

    first_response = client.post("/api/shorten", json=payload)
    second_response = client.post("/api/shorten", json=payload)

    assert first_response.status_code == 201
    assert second_response.status_code == 201

    first_data = first_response.json()
    second_data = second_response.json()

    assert first_data["id"] == second_data["id"]
    assert first_data["short_url"] == second_data["short_url"]


# 6. Create Custom URL
def test_create_custom_url(client):
    payload = {
        "original_url": "https://fastapi.tiangolo.com/",
        "custom_url": "fastapi"
    }

    response = client.post("/api/shorten", json=payload)

    assert response.status_code == 201

    data = response.json()

    assert data["original_url"] == "https://fastapi.tiangolo.com/"
    assert data["short_url"] == "fastapi"
    assert data["custom_url"] == "fastapi"


# 7. Duplicate Custom URL
def test_duplicate_custom_url(client):
    first_payload = {
        "original_url": "https://fastapi.tiangolo.com/",
        "custom_url": "fastapi"
    }

    second_payload = {
        "original_url": "https://www.python.org/",
        "custom_url": "fastapi"
    }

    first_response = client.post("/api/shorten", json=first_payload)
    second_response = client.post("/api/shorten", json=second_payload)

    assert first_response.status_code == 201
    assert second_response.status_code == 409

    assert second_response.json()["detail"] == "Custom URL is already taken"


# 8. Retrieve Existing URL
def test_get_url_details(client):
    payload = {
        "original_url": "https://www.wikipedia.org/"
    }

    create_response = client.post("/api/shorten", json=payload, headers=OWNER_A_HEADERS)

    assert create_response.status_code == 201

    short_code = create_response.json()["short_url"]

    response = client.get(f"/api/urls/{short_code}", headers=OWNER_A_HEADERS)

    assert response.status_code == 200

    data = response.json()

    assert data["original_url"] == "https://www.wikipedia.org/"
    assert data["short_url"] == short_code


# 9. Retrieve Unknown URL
def test_get_unknown_url(client):
    response = client.get("/api/urls/unknown123", headers=OWNER_A_HEADERS)

    assert response.status_code == 404
    assert response.json()["detail"] == "Short URL not found"


# 10. Redirect Existing URL
def test_redirect_url(client):
    payload = {
        "original_url": "https://www.wikipedia.org/"
    }

    create_response = client.post("/api/shorten", json=payload)

    assert create_response.status_code == 201

    short_code = create_response.json()["short_url"]

    response = client.get(
        f"/{short_code}",
        follow_redirects=False
    )

    assert response.status_code == 302
    assert response.headers["location"] == "https://www.wikipedia.org/"


# 11. Redirect Unknown URL
def test_redirect_unknown_url(client):
    response = client.get("/unknown123")

    assert response.status_code == 404
    assert response.json()["detail"] == "Short URL not found"


# 12. Delete Existing URL
def test_delete_url(client):
    payload = {
        "original_url": "https://www.wikipedia.org/"
    }

    create_response = client.post("/api/shorten", json=payload)

    assert create_response.status_code == 201

    short_code = create_response.json()["short_url"]

    response = client.delete(f"/api/urls/{short_code}", headers=ADMIN_HEADERS)

    assert response.status_code == 200
    assert response.json()["short_code"] == short_code


# 13. Retrieve Deleted URL
def test_get_deleted_url(client):
    payload = {
        "original_url": "https://www.wikipedia.org/"
    }

    create_response = client.post("/api/shorten", json=payload)

    assert create_response.status_code == 201

    short_code = create_response.json()["short_url"]

    delete_response = client.delete(f"/api/urls/{short_code}", headers=ADMIN_HEADERS)

    assert delete_response.status_code == 200

    response = client.get(f"/api/urls/{short_code}", headers=ADMIN_HEADERS)

    assert response.status_code == 404


# 14. Redirect Expired URL
def test_expired_url(client, db_session):
    expired_url = URL(
        original_url="https://example.com/expired",
        short_url="expired001",
        expiration_date=datetime.now(timezone.utc) - timedelta(days=1)
    )

    db_session.add(expired_url)
    db_session.commit()

    response = client.get(
        "/expired001",
        follow_redirects=False
    )

    assert response.status_code == 410
    assert response.json()["detail"] == "This short URL has expired"


# 15. Delete Unknown URL
def test_delete_unknown_url(client):
    response = client.delete("/api/urls/unknown123", headers=ADMIN_HEADERS)

    assert response.status_code == 404
    assert response.json()["detail"] == "Short URL not found"


# 16. Invalid Custom URL
def test_invalid_custom_url(client):
    payload = {
        "original_url": "https://www.python.org/",
        "custom_url": "ab"
    }

    response = client.post("/api/shorten", json=payload)

    assert response.status_code == 422


# 17. Future Expiration URL
def test_future_expiration_url(client):
    future_date = datetime.now(timezone.utc) + timedelta(days=1)

    payload = {
        "original_url": "https://example.com/future",
        "expiration_date": future_date.isoformat()
    }

    create_response = client.post("/api/shorten", json=payload)

    assert create_response.status_code == 201

    short_code = create_response.json()["short_url"]

    response = client.get(
        f"/{short_code}",
        follow_redirects=False
    )

    assert response.status_code == 302
    assert response.headers["location"] == "https://example.com/future"


# 18. Past Expiration URL
def test_past_expiration_url(client):
    past_date = datetime.now(timezone.utc) - timedelta(days=1)

    payload = {
        "original_url": "https://example.com/past",
        "expiration_date": past_date.isoformat()
    }

    create_response = client.post("/api/shorten", json=payload)

    assert create_response.status_code == 201

    short_code = create_response.json()["short_url"]

    response = client.get(
        f"/{short_code}",
        follow_redirects=False
    )

    assert response.status_code == 410
    assert response.json()["detail"] == "This short URL has expired"


# 19. Short Code Collision
def test_short_code_collision(client, monkeypatch):
    db = TestingSessionLocal()

    try:
        existing_url = URL(
            original_url="https://example.com/existing",
            short_url="duplicate01"
        )

        db.add(existing_url)
        db.commit()
    finally:
        db.close()

    generated_codes = iter(["duplicate01", "unique0001"])

    monkeypatch.setattr(
        "app.services.generate_short_code",
        lambda original_url, attempt: next(generated_codes)
    )

    db = TestingSessionLocal()

    try:
        result = generate_unique_short_code(
            db,
            "https://example.com/new"
        )

        assert result == "unique0001"
    finally:
        db.close()


# 20. Database Rollback on Duplicate Short Code
def test_database_rollback(db_session):
    first_url = URL(
        original_url="https://example.com/first",
        short_url="duplicate02"
    )

    db_session.add(first_url)
    db_session.commit()

    with pytest.raises(IntegrityError):
        save_url(
            db_session,
            "https://example.com/second",
            "duplicate02"
        )

    result = db_session.query(URL).filter(
        URL.short_url == "duplicate02"
    ).first()

    assert result is not None
    assert result.original_url == "https://example.com/first"


# 21. Analytics Click Tracking
def test_analytics_tracking(client):
    # Create a URL
    create_response = client.post(
        "/api/shorten",
        json={"original_url": "https://www.python.org/"},
        headers=OWNER_A_HEADERS,
    )

    assert create_response.status_code == 201

    short_code = create_response.json()["short_url"]

    # Check initial analytics
    initial_response = client.get(
        f"/api/urls/{short_code}/analytics",
        headers=OWNER_A_HEADERS,
    )

    assert initial_response.status_code == 200
    assert initial_response.json()["click_count"] == 0

    # Open the short URL
    redirect_response = client.get(
        f"/{short_code}",
        follow_redirects=False
    )

    assert redirect_response.status_code == 302

    # Check updated analytics
    updated_response = client.get(
        f"/api/urls/{short_code}/analytics",
        headers=OWNER_A_HEADERS,
    )

    assert updated_response.status_code == 200
    assert updated_response.json()["click_count"] == 1
    assert updated_response.json()["last_accessed"] is not None



# 22. Analytics Deleted With URL
def test_delete_url_analytics(client):
    create_response = client.post(
        "/api/shorten",
        json={"original_url": "https://example.com/delete"}
    )

    assert create_response.status_code == 201

    short_code = create_response.json()["short_url"]

    delete_response = client.delete(
        f"/api/urls/{short_code}",
        headers=ADMIN_HEADERS,
    )

    assert delete_response.status_code == 200

    # Verify analytics deletion using a fresh database session
    db = TestingSessionLocal()

    try:
        analytics = db.query(Analytics).filter(
            Analytics.short_url == short_code
        ).first()

        url_record = db.query(URL).filter(
            URL.short_url == short_code
        ).first()

        assert analytics is None
        assert url_record is None

    finally:
        db.close()


# 23. Admin Endpoints Require Authentication
def test_admin_endpoints_require_auth(client, monkeypatch):
    # Missing API key -> 401
    assert client.get("/api/urls").status_code == 401
    assert client.delete("/api/urls/somecode").status_code == 401

    # Invalid API key -> 403 on admin list, 401/403 on delete
    bad_headers = {"X-API-Key": "wrong-key"}
    assert client.get("/api/urls", headers=bad_headers).status_code == 403
    assert client.delete("/api/urls/somecode", headers=bad_headers).status_code in (401, 403)

    # Unconfigured ADMIN_API_KEY -> 503 fail-closed
    monkeypatch.delenv("ADMIN_API_KEY", raising=False)
    assert client.get("/api/urls", headers=ADMIN_HEADERS).status_code == 503


# 24. Admin List Pagination
def test_admin_list_urls_pagination(client):
    client.post("/api/shorten", json={"original_url": "https://example.com/1"})
    client.post("/api/shorten", json={"original_url": "https://example.com/2"})
    client.post("/api/shorten", json={"original_url": "https://example.com/3"})

    response = client.get("/api/urls?limit=2&offset=1", headers=ADMIN_HEADERS)
    assert response.status_code == 200
    data = response.json()
    assert len(data) == 2
    assert data[0]["original_url"] == "https://example.com/2"
    assert data[1]["original_url"] == "https://example.com/1"


# 25. Reserved Custom URL Rejected
@pytest.mark.parametrize("reserved", ["api", "health", "docs", "redoc", "API"])
def test_reserved_custom_url_rejected(client, reserved):
    response = client.post(
        "/api/shorten",
        json={"original_url": "https://example.com/", "custom_url": reserved},
    )
    assert response.status_code == 422


# 26. Private / Localhost / Link-Local URLs Rejected
@pytest.mark.parametrize(
    "blocked_url",
    [
        "http://localhost:8000/test",
        "http://127.0.0.1/admin",
        "http://169.254.169.254/latest/meta-data/",
        "http://10.0.0.1/",
        "http://192.168.1.1/",
        "http://[::1]/",
    ],
)
def test_private_and_localhost_urls_rejected(client, blocked_url):
    response = client.post("/api/shorten", json={"original_url": blocked_url})
    assert response.status_code == 422


# 27. Security Headers Present
def test_security_headers_present(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["referrer-policy"] == "strict-origin-when-cross-origin"


# 28. IntegrityError Returns 409
def test_integrity_error_returns_409(client, monkeypatch):
    def raise_integrity(*args, **kwargs):
        raise IntegrityError("stmt", "params", Exception("dup"))

    monkeypatch.setattr("app.routes.create_short_url", raise_integrity)
    response = client.post("/api/shorten", json={"original_url": "https://example.com/race"})
    assert response.status_code == 409


# 29. Rate Limiting
def test_rate_limiting(client):
    for _ in range(30):
        res = client.post("/api/shorten", json={"original_url": "https://example.com/rl"})
        assert res.status_code == 201

    limited = client.post("/api/shorten", json={"original_url": "https://example.com/rl"})
    assert limited.status_code == 429
    assert "retry-after" in limited.headers


# 30. Per-User Link Isolation (Person A vs Person B)
def test_owner_isolation_and_delete(client):
    payload = {"original_url": "https://example.com/shared-target"}

    # Person A and Person B shorten the same URL -> separate isolated short codes
    res_a = client.post("/api/shorten", json=payload, headers=OWNER_A_HEADERS)
    res_b = client.post("/api/shorten", json=payload, headers=OWNER_B_HEADERS)
    assert res_a.status_code == 201
    assert res_b.status_code == 201
    code_a = res_a.json()["short_url"]
    code_b = res_b.json()["short_url"]
    assert code_a != code_b

    # Unauthenticated request cannot inspect or delete Person A's link
    assert client.get(f"/api/urls/{code_a}").status_code == 401
    assert client.get(f"/api/urls/{code_a}/analytics").status_code == 401
    assert client.delete(f"/api/urls/{code_a}").status_code == 401

    # Person B cannot inspect, view analytics, or delete Person A's link
    assert client.get(f"/api/urls/{code_a}", headers=OWNER_B_HEADERS).status_code == 403
    assert client.get(f"/api/urls/{code_a}/analytics", headers=OWNER_B_HEADERS).status_code == 403
    assert client.delete(f"/api/urls/{code_a}", headers=OWNER_B_HEADERS).status_code == 403

    # Person A can inspect, view analytics, and delete their own link
    assert client.get(f"/api/urls/{code_a}", headers=OWNER_A_HEADERS).status_code == 200
    assert client.get(f"/api/urls/{code_a}/analytics", headers=OWNER_A_HEADERS).status_code == 200
    assert client.delete(f"/api/urls/{code_a}", headers=OWNER_A_HEADERS).status_code == 200

    # Person B's link still exists and redirects
    assert client.get(f"/api/urls/{code_b}", headers=OWNER_B_HEADERS).status_code == 200
    assert client.get(f"/{code_b}", follow_redirects=False).status_code == 302


# 31. X-Forwarded-For Spoofing Cannot Bypass Rate Limiting
def test_rate_limit_ignores_untrusted_x_forwarded_for(client):
    for i in range(30):
        res = client.post(
            "/api/shorten",
            json={"original_url": "https://example.com/spoof-rl"},
            headers={"X-Forwarded-For": f"203.0.113.{i + 1}"},
        )
        assert res.status_code == 201

    limited = client.post(
        "/api/shorten",
        json={"original_url": "https://example.com/spoof-rl"},
        headers={"X-Forwarded-For": "203.0.113.250"},
    )
    assert limited.status_code == 429


# 32. Detail & Analytics Endpoints Are Rate Limited
def test_detail_endpoint_rate_limited(client):
    create_res = client.post(
        "/api/shorten",
        json={"original_url": "https://example.com/detail-rl"},
        headers=OWNER_A_HEADERS,
    )
    code = create_res.json()["short_url"]

    for _ in range(60):
        res = client.get(f"/api/urls/{code}", headers=OWNER_A_HEADERS)
        assert res.status_code == 200

    limited = client.get(f"/api/urls/{code}", headers=OWNER_A_HEADERS)
    assert limited.status_code == 429


# 33. Invalid / Undersized X-Owner-Token Rejected
def test_invalid_owner_token_rejected(client):
    res = client.post(
        "/api/shorten",
        json={"original_url": "https://example.com/bad-token"},
        headers={"X-Owner-Token": "short"},
    )
    assert res.status_code == 400


# 34. Invalid X-API-Key Returns 403 on Owner-or-Admin Routes
def test_invalid_api_key_returns_403_on_detail(client):
    res = client.get("/api/urls/somecode", headers={"X-API-Key": "wrong-key"})
    assert res.status_code == 403


# 35. Short Code Generation Is Non-Deterministic on Attempt 0
def test_short_code_generation_is_salted():
    from app.utils import generate_short_code

    codes = {generate_short_code("https://example.com/same-url", 0) for _ in range(5)}
    assert len(codes) == 5


# 36. CSP and Permissions-Policy Headers Present
def test_csp_and_permissions_headers_present(client):
    res = client.get("/health")
    assert res.status_code == 200
    assert res.headers["content-security-policy"] == "default-src 'none'; frame-ancestors 'none'"
    assert "geolocation=()" in res.headers["permissions-policy"]


# 37. Rate Limiter Bounded Eviction Prevents Memory Exhaustion
def test_rate_limiter_evicts_oldest_buckets():
    from app.security import SlidingWindowRateLimiter

    limiter = SlidingWindowRateLimiter(max_buckets=3)
    for idx in range(5):
        limiter.check("shorten", f"198.51.100.{idx}", limit=10, window_seconds=60)

    assert len(limiter._hits) == 3
    assert ("shorten", "198.51.100.0") not in limiter._hits
    assert ("shorten", "198.51.100.4") in limiter._hits


# 38. Trusted Proxy Header Parsing When Enabled
def test_trusted_proxy_headers_enabled(client, monkeypatch):
    monkeypatch.setenv("TRUST_PROXY_HEADERS", "true")

    for _ in range(30):
        res = client.post(
            "/api/shorten",
            json={"original_url": "https://example.com/proxy-a"},
            headers={"X-Forwarded-For": "198.51.100.10, 203.0.113.1"},
        )
        assert res.status_code == 201

    # Different rightmost proxy IP gets its own bucket
    res_other = client.post(
        "/api/shorten",
        json={"original_url": "https://example.com/proxy-b"},
        headers={"X-Forwarded-For": "198.51.100.10, 203.0.113.2"},
    )
    assert res_other.status_code == 201

    # Same rightmost IP is rate-limited
    limited = client.post(
        "/api/shorten",
        json={"original_url": "https://example.com/proxy-a"},
        headers={"X-Forwarded-For": "198.51.100.99, 203.0.113.1"},
    )
    assert limited.status_code == 429


# 39. HMAC Owner Token Hashing With OWNER_TOKEN_SECRET
def test_hmac_owner_token_end_to_end(client, monkeypatch):
    from app.security import hash_owner_token

    token = "hmac-owner-token-123456"
    plain_hash = hash_owner_token(token)
    monkeypatch.setenv("OWNER_TOKEN_SECRET", "super-secret-pepper-value")
    hmac_hash = hash_owner_token(token)
    assert hmac_hash != plain_hash

    headers = {"X-Owner-Token": token}
    create_res = client.post(
        "/api/shorten",
        json={"original_url": "https://example.com/hmac-test"},
        headers=headers,
    )
    assert create_res.status_code == 201
    code = create_res.json()["short_url"]

    assert client.get(f"/api/urls/{code}", headers=headers).status_code == 200
    assert client.get(f"/api/urls/{code}/analytics", headers=headers).status_code == 200
    assert client.delete(f"/api/urls/{code}", headers=headers).status_code == 200


# 40. Analytics Endpoint Is Rate Limited
def test_analytics_endpoint_rate_limited(client):
    create_res = client.post(
        "/api/shorten",
        json={"original_url": "https://example.com/analytics-rl"},
        headers=OWNER_A_HEADERS,
    )
    code = create_res.json()["short_url"]

    for _ in range(60):
        res = client.get(f"/api/urls/{code}/analytics", headers=OWNER_A_HEADERS)
        assert res.status_code == 200

    limited = client.get(f"/api/urls/{code}/analytics", headers=OWNER_A_HEADERS)
    assert limited.status_code == 429


# 41. Path Parameter Validation & Whitespace Owner Token Rejection
def test_short_code_path_validation_and_whitespace_token(client):
    assert client.get("/ab").status_code == 422
    assert client.get("/api/urls/ab", headers=OWNER_A_HEADERS).status_code == 422

    res = client.post(
        "/api/shorten",
        json={"original_url": "https://example.com/ws-token"},
        headers={"X-Owner-Token": "token with spaces 12345"},
    )
    assert res.status_code == 400


# 42. Naive Expiration Date Normalized to UTC
def test_naive_expiration_normalized_to_utc(client):
    past_naive = (datetime.now(timezone.utc) - timedelta(hours=1)).replace(tzinfo=None)
    create_res = client.post(
        "/api/shorten",
        json={
            "original_url": "https://example.com/naive-exp",
            "expiration_date": past_naive.isoformat(),
        },
    )
    assert create_res.status_code == 201
    code = create_res.json()["short_url"]
    assert client.get(f"/{code}", follow_redirects=False).status_code == 410


# 43. Expired URL Is Not Reused When Re-shortening Same Original URL
def test_expired_url_not_deduplicated_on_recreate(client):
    past = (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat()
    first = client.post(
        "/api/shorten",
        json={"original_url": "https://example.com/recreate-after-expiry", "expiration_date": past},
        headers=OWNER_A_HEADERS,
    )
    assert first.status_code == 201
    expired_code = first.json()["short_url"]
    assert client.get(f"/{expired_code}", follow_redirects=False).status_code == 410

    second = client.post(
        "/api/shorten",
        json={"original_url": "https://example.com/recreate-after-expiry"},
        headers=OWNER_A_HEADERS,
    )
    assert second.status_code == 201
    new_code = second.json()["short_url"]
    assert new_code != expired_code
    assert client.get(f"/{new_code}", follow_redirects=False).status_code == 302



