
from app.models import URL, Analytics
from app.utils import generate_short_code
from sqlalchemy.orm import Session
from sqlalchemy import or_
from app.schemas import URLCreate
from sqlalchemy.exc import IntegrityError
from datetime import datetime, timezone


def check_short_code_exists(db, short_code):
    # Query the URL model
    existing_url = db.query(URL).filter(
        URL.short_url == short_code  # Filter using short_url
    ).first() # Get the first matching record

    # Return True if found, otherwise False
    return existing_url is not None


def generate_unique_short_code(db, original_url):
    max_attempts = 5
    for attempt in range(max_attempts):
        # Generate candidate using original_url and attempt
        candidate_short_code = generate_short_code(original_url, attempt)

        # Check whether candidate exists using db
        if check_short_code_exists(db, candidate_short_code):
            continue
        else:
            return candidate_short_code

    raise ValueError("Unable to generate a unique short code...")


def is_url_expired(url_record: URL) -> bool:
    expiration = url_record.expiration_date
    if expiration is None:
        return False
    if expiration.tzinfo is None:
        expiration = expiration.replace(tzinfo=timezone.utc)
    return expiration <= datetime.now(timezone.utc)


def get_url_by_original(db: Session, original_url: str, owner_token_hash: str | None = None):
    query = db.query(URL).filter(URL.original_url == original_url)
    if owner_token_hash is not None:
        query = query.filter(URL.owner_token_hash == owner_token_hash)
    else:
        query = query.filter(URL.owner_token_hash.is_(None))
    for url in query.all():
        if not is_url_expired(url):
            return url
    return None


def check_custom_url_exists(db: Session, custom_url: str) -> bool:
    existing_url = db.query(URL).filter(
        or_(
            URL.short_url == custom_url,
            URL.custom_url == custom_url
        )
    ).first()

    return existing_url is not None


def save_url(db: Session, original_url: str, short_code: str,
             expiration_date=None, custom_url=None, owner_token_hash: str | None = None):

    new_url = URL(
        original_url=original_url,
        short_url=short_code,
        expiration_date=expiration_date,
        custom_url=custom_url,
        owner_token_hash=owner_token_hash,
    )

    try:
        # Save the URL first
        db.add(new_url)
        db.flush()

        # Create its analytics record
        new_analytics = Analytics(
            short_url=short_code,
            click_count=0,
            last_accessed=None,
            geo_location=None
        )

        db.add(new_analytics)

        # Save both records in one transaction
        db.commit()
        db.refresh(new_url)

    except IntegrityError:
        db.rollback()
        raise

    except Exception:
        db.rollback()
        raise

    return new_url


def shorten_url(db: Session, url_data: URLCreate, owner_token_hash: str | None = None):
    original_url = str(url_data.original_url)
    # Check for an existing URL belonging to the same owner
    existing_url = get_url_by_original(db, original_url, owner_token_hash=owner_token_hash)

    if existing_url and not url_data.custom_url and url_data.expiration_date is None:
        return existing_url

    if url_data.custom_url:
        if check_custom_url_exists(db, url_data.custom_url):
            raise ValueError("Custom URL is already taken")

        short_code = url_data.custom_url

    else:
        short_code = generate_unique_short_code(db, original_url)

    new_url = save_url(
        db=db,
        original_url=original_url,
        short_code=short_code,
        expiration_date=url_data.expiration_date,
        custom_url=url_data.custom_url,
        owner_token_hash=owner_token_hash,
    )

    return new_url


def get_url_by_short_code(db: Session, short_code: str):
    existing_short_url = db.query(URL).filter(
        URL.short_url == short_code
    ).first()

    return existing_short_url
    # Query the URL table using short_code
    # Return the matching record


def list_urls_with_clicks(db: Session, limit: int = 50, offset: int = 0) -> list[dict]:
    rows = (
        db.query(URL, Analytics.click_count)
        .outerjoin(Analytics, URL.short_url == Analytics.short_url)
        .order_by(URL.id.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )

    return [
        {
            "id": url.id,
            "original_url": url.original_url,
            "short_url": url.short_url,
            "created_at": url.created_at,
            "expiration_date": url.expiration_date,
            "custom_url": url.custom_url,
            "click_count": click_count or 0,
        }
        for url, click_count in rows
    ]


def track_url_click(db: Session, short_code: str):
    now = datetime.now(timezone.utc)
    try:
        updated = (
            db.query(Analytics)
            .filter(Analytics.short_url == short_code)
            .update(
                {
                    Analytics.click_count: Analytics.click_count + 1,
                    Analytics.last_accessed: now,
                },
                synchronize_session=False,
            )
        )
        if not updated:
            return None

        db.commit()
    except Exception:
        db.rollback()
        raise

    return True


# try:
#     urls = db.query(URL).all()

#     for url in urls:
#         print(url.short_url, url.original_url)
#     # result = check_short_code_exists(db, "2bi6j2XRjj")
#     # print(result)
# # finally:
# #     db.close()
