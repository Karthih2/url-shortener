
from datetime import datetime, timezone, timedelta

from app.database import SessionLocal
from app.services import save_url
from app.services import get_url_by_short_code

db = SessionLocal()

try:
    # Test 1: URL without expiration
    no_expiry = save_url(
        db,
        "https://example.com/no-expiry",
        "noexpiry01"
    )

    # Test 2: URL with future expiration
    future_expiry = save_url(
        db,
        "https://example.com/future",
        "future001",
        expiration_date=datetime.now(timezone.utc) + timedelta(days=1)
    )

    # Test 3: URL with past expiration
    past_expiry = save_url(
        db,
        "https://example.com/past",
        "expired001",
        expiration_date=datetime.now(timezone.utc) - timedelta(days=1)
    )

    for code in ["noexpiry01", "future001", "expired001"]:
        record = get_url_by_short_code(db, code)

        print("\nShort code:", record.short_url)
        print("Expiration:", record.expiration_date)

finally:
    db.close()
