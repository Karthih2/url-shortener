
from fastapi import APIRouter, Depends, HTTPException, Path, Query
from app.schemas import URLCreate, URLResponse, AnalyticsResponse, URLListResponse
from fastapi.responses import RedirectResponse
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import URL, Analytics
from app.security import (
    get_owner_token,
    hash_owner_token,
    is_valid_admin_request,
    rate_limit,
    require_admin_api_key,
    require_owner_or_admin,
)
from app.services import (
    get_url_by_short_code,
    list_urls_with_clicks,
    shorten_url as create_short_url,
    track_url_click,
)
from datetime import datetime, timezone

# creates a router
router = APIRouter()

# API Information
@router.get("/api")
async def app_root():
    return {"message": "Url Shortener API is running!"}


# Health Check Endpoint
@router.get("/health")
async def health_check():
    return {
        "status": "healthy",
        "message": "Url Shortener API is healthy!"
    }


# API Endpoint for URL Shortening
@router.post(
    "/api/shorten",
    response_model=URLResponse,
    status_code=201,
    dependencies=[Depends(rate_limit("shorten", limit=30, window_seconds=60))],
)
def shorten_url(
    url_data: URLCreate,
    owner_token: str | None = Depends(get_owner_token),
    db: Session = Depends(get_db),
):
    owner_hash = hash_owner_token(owner_token) if owner_token else None
    try:
        url_record = create_short_url(db, url_data, owner_token_hash=owner_hash)
        return url_record
    except ValueError as e:
        raise HTTPException(
            status_code=409,
            detail=str(e)
        )
    except IntegrityError:
        raise HTTPException(
            status_code=409,
            detail="Short URL already exists"
        )


# API Endpoint to Retrieve All Shortened URLs (Admin Only)
@router.get(
    "/api/urls",
    response_model=list[URLListResponse],
    dependencies=[Depends(require_admin_api_key)],
)
def get_all_urls(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    return list_urls_with_clicks(db, limit=limit, offset=offset)


# API Endpoint to Retrieve Shortened URL Details (Owner or Admin Only)
@router.get(
    "/api/urls/{short_code}",
    response_model=URLResponse,
    dependencies=[Depends(rate_limit("detail", limit=60, window_seconds=60))],
)
def get_shortened_url(
    short_code: str = Path(..., min_length=3, max_length=32, pattern=r"^[a-zA-Z0-9_-]+$"),
    owner_token: str | None = Depends(get_owner_token),
    is_admin: bool = Depends(is_valid_admin_request),
    db: Session = Depends(get_db),
):
    if not is_admin and not owner_token:
        raise HTTPException(status_code=401, detail="Authentication required.")

    url_record = get_url_by_short_code(db, short_code)

    if not url_record:
        raise HTTPException(
            status_code=404,
            detail="Short URL not found"
        )

    require_owner_or_admin(url_record.owner_token_hash, owner_token, is_admin)
    return url_record


# API Endpoint to Retrieve URL Analytics (Owner or Admin Only)
@router.get(
    "/api/urls/{short_code}/analytics",
    response_model=AnalyticsResponse,
    dependencies=[Depends(rate_limit("analytics", limit=60, window_seconds=60))],
)
def get_url_analytics(
    short_code: str = Path(..., min_length=3, max_length=32, pattern=r"^[a-zA-Z0-9_-]+$"),
    owner_token: str | None = Depends(get_owner_token),
    is_admin: bool = Depends(is_valid_admin_request),
    db: Session = Depends(get_db),
):
    if not is_admin and not owner_token:
        raise HTTPException(status_code=401, detail="Authentication required.")

    url_record = get_url_by_short_code(db, short_code)

    if not url_record:
        raise HTTPException(
            status_code=404,
            detail="Short URL not found"
        )

    require_owner_or_admin(url_record.owner_token_hash, owner_token, is_admin)

    analytics = db.query(Analytics).filter(
        Analytics.short_url == short_code
    ).first()

    if not analytics:
        raise HTTPException(
            status_code=404,
            detail="Analytics not found for this URL"
        )

    return analytics


# API Endpoint to Delete Shortened URL (Owner or Admin Only)
@router.delete(
    "/api/urls/{short_code}",
    dependencies=[
        Depends(rate_limit("delete", limit=30, window_seconds=60)),
    ],
)
def delete_shortened_url(
    short_code: str = Path(..., min_length=3, max_length=32, pattern=r"^[a-zA-Z0-9_-]+$"),
    owner_token: str | None = Depends(get_owner_token),
    is_admin: bool = Depends(is_valid_admin_request),
    db: Session = Depends(get_db),
):
    # Find the URL record before deleting it
    if not is_admin and not owner_token:
        raise HTTPException(status_code=401, detail="Authentication required.")

    url_record = get_url_by_short_code(db, short_code)

    if not url_record:
        raise HTTPException(
            status_code=404,
            detail="Short URL not found"
        )

    require_owner_or_admin(url_record.owner_token_hash, owner_token, is_admin)

    try:
        # Find the corresponding analytics record
        analytics = db.query(Analytics).filter(
            Analytics.short_url == short_code
        ).first()

        # Delete analytics first
        if analytics:
            db.delete(analytics)

        # Delete the URL record
        db.delete(url_record)

        # Save both deletions
        db.commit()

    except Exception:
        db.rollback()
        raise

    return {
        "message": "Short URL deleted successfully",
        "short_code": short_code
    }


# API Endpoint to Redirect to Original URL
@router.get(
    "/{short_code}",
    dependencies=[Depends(rate_limit("redirect", limit=120, window_seconds=60))],
)
def redirect_to_original_url(
    short_code: str = Path(..., min_length=3, max_length=32, pattern=r"^[a-zA-Z0-9_-]+$"),
    db: Session = Depends(get_db),
):
    url_record = get_url_by_short_code(db, short_code)

    if not url_record:
        raise HTTPException(
            status_code=404,
            detail="Short URL not found"
        )

    expiration_date = url_record.expiration_date

    if expiration_date is not None:
        if expiration_date.tzinfo is None:
            expiration_date = expiration_date.replace(
                tzinfo=timezone.utc
            )

        current_time = datetime.now(timezone.utc)

        if expiration_date <= current_time:
            raise HTTPException(
                status_code=410,
                detail="This short URL has expired"
            )

    # Track the successful URL click
    track_url_click(db, short_code)

    return RedirectResponse(
        url=url_record.original_url,
        status_code=302
    )
