"""Unit tests verifying backend/app/db/session.py configuration."""

import threading
import pytest
from sqlalchemy import text
from sqlalchemy.orm import sessionmaker, Session
from backend.app.core.config import settings
from backend.app.db.session import engine, SessionLocal, get_db


def test_database_directory_exists():
    assert settings.resolved_database_path.parent.exists()
    assert settings.resolved_database_path.parent.is_dir()


def test_engine_url_and_parameters():
    assert engine.url.drivername == "sqlite"
    assert engine.url.database == str(settings.resolved_database_path)

    # Verify check_same_thread=False by using a raw dbapi connection across threads
    raw_conn = engine.raw_connection()
    thread_result = []

    def run_in_thread(conn):
        try:
            cursor = conn.cursor()
            cursor.execute("SELECT 1;")
            val = cursor.fetchone()[0]
            cursor.close()
            thread_result.append(val)
        except Exception as e:
            thread_result.append(e)

    t = threading.Thread(target=run_in_thread, args=(raw_conn,))
    t.start()
    t.join()
    raw_conn.close()

    assert thread_result == [1], f"Cross-thread check failed: {thread_result}"


def test_sqlite_pragmas():
    with engine.connect() as conn:
        journal_mode = conn.execute(text("PRAGMA journal_mode;")).scalar()
        assert str(journal_mode).upper() == "WAL"

        synchronous = conn.execute(text("PRAGMA synchronous;")).scalar()
        # In SQLite: 0=OFF, 1=NORMAL, 2=FULL, 3=EXTRA
        assert synchronous == 1

        busy_timeout = conn.execute(text("PRAGMA busy_timeout;")).scalar()
        assert busy_timeout == 5000

        foreign_keys = conn.execute(text("PRAGMA foreign_keys;")).scalar()
        assert foreign_keys == 1


def test_session_local_factory():
    assert isinstance(SessionLocal, sessionmaker)
    session = SessionLocal()
    assert isinstance(session, Session)
    assert session.is_active
    session.close()


def test_get_db_generator_lifecycle():
    generator = get_db()
    session = next(generator)
    assert isinstance(session, Session)
    assert session.is_active

    # Closing generator should trigger the finally: block
    with pytest.raises(StopIteration):
        next(generator)
