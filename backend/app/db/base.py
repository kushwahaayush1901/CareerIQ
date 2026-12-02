"""Declarative base class for all SQLAlchemy ORM models."""

from datetime import datetime, timezone
from sqlalchemy.orm import DeclarativeBase


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    """Base model with common timestamp columns."""
    pass
