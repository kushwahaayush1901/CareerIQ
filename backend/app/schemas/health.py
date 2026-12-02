"""Healthcheck response schema."""

from datetime import datetime
from typing import Dict, Literal
from pydantic import BaseModel, Field


class DatabaseHealth(BaseModel):
    status: Literal["connected", "unavailable"] = Field(
        ...,
        description="Database connectivity status",
    )
    engine: str = Field(
        default="sqlite",
        description="Underlying database engine name",
    )
    journal_mode: str = Field(
        ...,
        description="Active SQLite journal mode (e.g., WAL)",
    )
    is_wal: bool = Field(
        ...,
        description="Whether SQLite WAL mode is actively enabled",
    )
    busy_timeout_ms: int = Field(
        ...,
        description="Configured SQLite busy_timeout in milliseconds",
    )


class HealthResponse(BaseModel):
    status: Literal["healthy", "degraded", "unhealthy"] = Field(
        default="healthy",
        description="Application operational status",
    )
    app_name: str = Field(
        default="CareerIQ API",
        description="Application name",
    )
    version: str = Field(
        default="1.0.0",
        description="API version",
    )
    environment: str = Field(
        ...,
        description="Running environment (development/production)",
    )
    database: DatabaseHealth = Field(
        ...,
        description="Database health metrics including SQLite WAL mode status",
    )
    models_configured: Dict[str, str] = Field(
        ...,
        description="Active AI and embedding models configured via environment",
    )
    timestamp: datetime = Field(
        ...,
        description="UTC server timestamp",
    )
