"""Main FastAPI application entry point."""

from contextlib import asynccontextmanager
from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from backend.app.core.config import settings
from backend.app.core.logging import logger
from backend.app.core.exceptions import CareerIQException
from backend.app.db.session import engine
from backend.app.api.router import api_v1_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Application Lifespan Events:
    - Startup: Ensures storage directories exist and verifies database connectivity.
      Schema migrations are managed strictly through Alembic.
    - Shutdown: Disposes of the SQLAlchemy connection pool cleanly.
    """
    logger.info("Initializing CareerIQ backend application...")
    settings.ensure_directories()
    logger.info(f"Target SQLite path: {settings.resolved_database_path}")
    logger.info(f"Upload directory: {settings.resolved_upload_dir}")
    logger.info(f"ChromaDB directory: {settings.resolved_chromadb_dir}")

    # Verify database connectivity with a lightweight check (Alembic is the single schema authority)
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1;"))
        logger.info("Database connectivity check verified successfully.")
    except Exception as e:
        logger.critical(f"Database connectivity check failed on startup: {str(e)}")
        raise RuntimeError(f"Database connectivity check failed on startup: {str(e)}") from e

    try:
        yield
    finally:
        try:
            logger.info("Disposing SQLAlchemy database engine...")
            engine.dispose()
            logger.info("Database engine disposed cleanly.")
        except Exception as e:
            logger.error(f"Error while disposing database engine: {str(e)}")


app = FastAPI(
    title="CareerIQ API",
    description="AI-Powered Placement Preparation & Career Intelligence Platform API",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

# CORS Middleware configuration - strict origins without wildcard fallback
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(CareerIQException)
async def domain_exception_handler(request: Request, exc: CareerIQException):
    return JSONResponse(
        status_code=exc.status_code,
        content={"success": False, "error": exc.detail},
    )


@app.exception_handler(Exception)
async def general_exception_handler(request: Request, exc: Exception):
    # Log request method and path only (omits query strings to protect sensitive query parameters)
    logger.exception(f"Unhandled exception on {request.method} {request.url.path}: {str(exc)}")
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={
            "success": False,
            "error": "An internal server error occurred. Please consult backend logs.",
        },
    )


# Register API Routers
app.include_router(api_v1_router, prefix="/api/v1")


@app.get("/", tags=["Root"])
def root():
    return {
        "message": "Welcome to CareerIQ Platform API",
        "docs": "/docs",
        "health": "/api/v1/health",
        "version": "1.0.0",
    }
