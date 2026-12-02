"""FastAPI dependency injection providers."""

from collections.abc import Generator
from fastapi import Depends
from sqlalchemy.orm import Session
from backend.app.db.session import SessionLocal, get_db
from backend.app.models.user import User


def get_current_user(db: Session = Depends(get_db)) -> User:
    """
    Retrieves or auto-provisions a default local student user for Phase 1 development.
    Ensures multi-tenant user_id constraints are satisfied during early testing.
    """
    default_email = "student@careeriq.local"
    user = db.query(User).filter(User.email == default_email).first()
    if not user:
        user = User(
            email=default_email,
            full_name="Placement Candidate",
            college="Engineering Institute",
            branch="Computer Science & Engineering",
            graduation_year=2026,
            target_role="Full Stack / AI Engineer",
        )
        db.add(user)
        db.commit()
        db.refresh(user)
    return user


__all__ = ["get_db", "get_current_user"]
