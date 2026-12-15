import os
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import inspect, text
from app.routes import router
from app.database import Base, engine
from app import models

Base.metadata.create_all(bind=engine)


def ensure_schema_columns() -> None:
    """Add new columns to pre-existing tables without dropping data."""
    inspector = inspect(engine)
    if "urls" not in inspector.get_table_names():
        return
    columns = {col["name"] for col in inspector.get_columns("urls")}
    if "owner_token_hash" not in columns:
        with engine.begin() as conn:
            conn.execute(text("ALTER TABLE urls ADD COLUMN owner_token_hash VARCHAR(64)"))
            conn.execute(text("CREATE INDEX IF NOT EXISTS ix_urls_owner_token_hash ON urls (owner_token_hash)"))


ensure_schema_columns()

ENV = os.getenv("ENV", "development").strip().lower()
IS_PRODUCTION = ENV in ("production", "prod")

app = FastAPI(
    docs_url=None if IS_PRODUCTION else "/docs",
    redoc_url=None if IS_PRODUCTION else "/redoc",
    openapi_url=None if IS_PRODUCTION else "/openapi.json",
)


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"
    if IS_PRODUCTION or request.url.path not in ("/docs", "/redoc", "/openapi.json"):
        response.headers["Content-Security-Policy"] = "default-src 'none'; frame-ancestors 'none'"
    if IS_PRODUCTION:
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    return response


# Configure CORS
default_origins = "" if IS_PRODUCTION else "http://localhost:5173,http://127.0.0.1:5173"
allowed_origins = [
    origin.strip()
    for origin in os.getenv("ALLOWED_ORIGINS", default_origins).split(",")
    if origin.strip() and (not IS_PRODUCTION or origin.strip() != "*")
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization", "X-API-Key", "X-Owner-Token"],
)

app.include_router(router)
