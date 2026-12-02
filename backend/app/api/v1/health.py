"""Health check endpoint verifying backend and SQLite WAL status."""

from datetime import datetime, timezone
from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session
from sqlalchemy import text
from backend.app.api.deps import get_db
from backend.app.schemas.health import HealthResponse, DatabaseHealth
from backend.app.core.config import settings
from backend.app.core.logging import logger

router = APIRouter(tags=["Health"])


@router.get("/health", response_model=HealthResponse, status_code=status.HTTP_200_OK)
def health_check(db: Session = Depends(get_db)) -> HealthResponse:
    """
    Performs full health verification:
    - Tests active SQLite connectivity via PRAGMA queries
    - Validates PRAGMA journal_mode is WAL
    - Verifies PRAGMA busy_timeout is at least 5000 ms
    - Reports environment-configured model identifiers (does not invoke external APIs or load local weights)
    """
    db_status = "connected"
    journal_mode = "unknown"
    busy_timeout = 0

    try:
        # Check SQLite WAL mode
        res_journal = db.execute(text("PRAGMA journal_mode;")).scalar()
        if res_journal:
            journal_mode = str(res_journal).upper()

        # Check busy_timeout
        res_timeout = db.execute(text("PRAGMA busy_timeout;")).scalar()
        if res_timeout is not None:
            busy_timeout = int(res_timeout)

    except Exception as e:
        logger.error(f"Healthcheck database query failed: {str(e)}", exc_info=True)
        db_status = "unavailable"

    # Determine overall status based on database reachability and configuration
    if db_status != "connected":
        overall_status = "unhealthy"
    elif journal_mode == "WAL" and busy_timeout >= 5000:
        overall_status = "healthy"
    else:
        overall_status = "degraded"

    return HealthResponse(
        status=overall_status,
        app_name="CareerIQ API",
        version="1.0.0",
        environment=settings.CAREERIQ_ENV,
        database=DatabaseHealth(
            status=db_status,
            engine="sqlite",
            journal_mode=journal_mode,
            is_wal=journal_mode == "WAL",
            busy_timeout_ms=busy_timeout,
        ),
        models_configured={
            "default_model": settings.GEMINI_DEFAULT_MODEL,
            "reasoning_model": settings.GEMINI_REASONING_MODEL,
            "thinking_level": settings.GEMINI_THINKING_LEVEL,
            "embedding_model": settings.EMBEDDING_MODEL_NAME,
        },
        timestamp=datetime.now(timezone.utc),
    )
