from sqlalchemy import Column, ForeignKey, Integer, String, DateTime
from datetime import datetime, timezone
from app.database import Base

class URL(Base):
    __tablename__ = "urls"

    id = Column(Integer, primary_key=True, index=True)
    original_url = Column(String, nullable=False)
    short_url = Column(String, unique=True, index=True, nullable=False)
    created_at = Column(
        DateTime(timezone=True), 
        default=lambda: datetime.now(timezone.utc),
        nullable=False
    )
    expiration_date = Column(DateTime(timezone=True), nullable=True)
    custom_url = Column(String, unique=True, index=True, nullable=True)
    owner_token_hash = Column(String(64), index=True, nullable=True)

class Analytics(Base):
    __tablename__ = "analytics"

    id = Column(Integer, primary_key=True, index=True)
    short_url = Column(String, ForeignKey("urls.short_url", ondelete="CASCADE"), unique=True, nullable=False)
    click_count = Column(Integer, nullable=False, default=0)
    last_accessed = Column(DateTime(timezone=True), nullable=True)
    geo_location = Column(String(100), nullable=True)
    