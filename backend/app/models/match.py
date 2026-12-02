"""Resume-to-Job matching results and explainability model."""

from datetime import datetime
from typing import Optional, Dict, Any, List
from sqlalchemy import String, Integer, Float, Text, JSON, DateTime, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship
from backend.app.db.base import Base, utc_now


class ResumeJobMatch(Base):
    __tablename__ = "resume_job_matches"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    resume_id: Mapped[int] = mapped_column(Integer, ForeignKey("resumes.id", ondelete="CASCADE"), nullable=False, index=True)
    job_id: Mapped[int] = mapped_column(Integer, ForeignKey("job_descriptions.id", ondelete="CASCADE"), nullable=False, index=True)

    # Explainable heuristic scores (0.0 to 100.0)
    overall_score: Mapped[float] = mapped_column(Float, nullable=False)
    skill_score: Mapped[float] = mapped_column(Float, nullable=False)
    semantic_score: Mapped[float] = mapped_column(Float, nullable=False)
    experience_score: Mapped[float] = mapped_column(Float, nullable=False)

    # Detailed explainability payloads
    matched_skills: Mapped[List[Dict[str, Any]]] = mapped_column(JSON, default=list)
    missing_skills: Mapped[List[Dict[str, Any]]] = mapped_column(JSON, default=list)
    explainability_breakdown: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)
    recommendations: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)

    # Relationships
    user: Mapped["User"] = relationship("User", back_populates="matches")
    resume: Mapped["Resume"] = relationship("Resume", back_populates="matches")
    job: Mapped["JobDescription"] = relationship("JobDescription", back_populates="matches")
