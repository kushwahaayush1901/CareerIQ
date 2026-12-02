"""Job Description model."""

from datetime import datetime
from typing import Optional, List, Dict, Any
from sqlalchemy import String, Integer, Text, JSON, DateTime
from sqlalchemy.orm import Mapped, mapped_column, relationship
from backend.app.db.base import Base, utc_now


class JobDescription(Base):
    __tablename__ = "job_descriptions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    company_name: Mapped[str] = mapped_column(String(200), index=True, nullable=False)
    job_title: Mapped[str] = mapped_column(String(200), index=True, nullable=False)
    department: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    raw_text: Mapped[str] = mapped_column(Text, nullable=False)
    extracted_skills: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSON, nullable=True)
    min_experience_years: Mapped[Optional[float]] = mapped_column(Integer, nullable=True, default=0)
    eligibility_criteria: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)

    # Relationships
    matches: Mapped[List["ResumeJobMatch"]] = relationship("ResumeJobMatch", back_populates="job", cascade="all, delete-orphan")
