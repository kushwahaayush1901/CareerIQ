"""SQLAlchemy 2.0 Synchronous Session & SQLite Engine with WAL configuration."""

from collections.abc import Generator
from pathlib import Path
from sqlalchemy import URL, create_engine, event
from sqlalchemy.orm import Session, sessionmaker
from backend.app.core.config import settings
from backend.app.core.logging import logger

# 1. Ensure the parent directory exists before creating the engine
db_path = settings.resolved_database_path
db_path.parent.mkdir(parents=True, exist_ok=True)

# 2. Use SQLAlchemy's URL.create() to construct the SQLite database URL safely (Windows-compatible)
database_url = URL.create(
    drivername="sqlite",
    database=str(db_path),
)

# 3. Create synchronous engine with SQLite connection arguments
engine = create_engine(
    database_url,
    connect_args={"check_same_thread": False},
    echo=False,
)


@event.listens_for(engine, "connect")
def set_sqlite_pragma(dbapi_connection, connection_record):
    """
    Configures SQLite PRAGMA options for optimal performance and concurrency on Windows:
    - journal_mode=WAL: Allows readers to read while a writer is writing.
    - synchronous=NORMAL: Safe durability with less disk I/O.
    - busy_timeout=5000: SQLite waits up to 5000ms if a table is locked before raising OperationalError.
    - foreign_keys=ON: Enforces relational integrity across tables.
    """
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA journal_mode=WAL;")
    cursor.execute("PRAGMA synchronous=NORMAL;")
    cursor.execute("PRAGMA busy_timeout=5000;")
    cursor.execute("PRAGMA foreign_keys=ON;")
    cursor.close()
    logger.debug("SQLite connection initialized with WAL mode and busy_timeout=5000ms.")


# 4. Standard session factory bound to engine (not a scoped_session proxy)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_db() -> Generator[Session, None, None]:
    """
    FastAPI dependency providing a database session per request.
    Guarantees the session is cleanly closed in a finally block after the request lifecycle ends.
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
