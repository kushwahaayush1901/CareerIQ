"""Company and placement intelligence model."""

from datetime import datetime
from typing import Optional, Dict, Any, List
from sqlalchemy import String, Integer, Float, JSON, DateTime
from sqlalchemy.orm import Mapped, mapped_column
from backend.app.db.base import Base, utc_now


class CompanyIntel(Base):
    __tablename__ = "company_intel"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    company_name: Mapped[str] = mapped_column(String(200), unique=True, index=True, nullable=False)
    industry: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    hiring_rounds: Mapped[List[Dict[str, Any]]] = mapped_column(JSON, default=list)
    common_topics: Mapped[List[str]] = mapped_column(JSON, default=list)
    avg_ctc_lpa: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    eligibility_criteria: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSON, nullable=True)
    placement_history: Mapped[List[Dict[str, Any]]] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
