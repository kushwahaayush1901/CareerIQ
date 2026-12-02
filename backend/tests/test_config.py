"""Unit tests for CareerIQ application configuration and validators."""

import pytest
from pathlib import Path
from pydantic import ValidationError
from backend.app.core.config import Settings, BASE_DIR


def test_default_paths():
    s = Settings()
    expected_db = (BASE_DIR / "backend" / "data" / "careeriq.db").resolve()
    expected_uploads = (BASE_DIR / "backend" / "data" / "uploads").resolve()
    expected_chromadb = (BASE_DIR / "backend" / "data" / "chromadb").resolve()

    assert s.resolved_database_path == expected_db
    assert s.resolved_upload_dir == expected_uploads
    assert s.resolved_chromadb_dir == expected_chromadb


def test_absolute_and_relative_path_resolution():
    # Absolute path test
    custom_abs_db = "C:/tmp/test_career_iq.db"
    s_abs = Settings(DATABASE_URL=f"sqlite:///{custom_abs_db}", UPLOAD_DIR="C:/tmp/uploads", CHROMADB_DIR="C:/tmp/chromadb")
    assert s_abs.resolved_database_path == Path(custom_abs_db).resolve()
    assert s_abs.resolved_upload_dir == Path("C:/tmp/uploads").resolve()
    assert s_abs.resolved_chromadb_dir == Path("C:/tmp/chromadb").resolve()

    # Relative path without leading ./
    s_rel = Settings(UPLOAD_DIR="data/custom_uploads", CHROMADB_DIR="data/custom_chroma")
    assert s_rel.resolved_upload_dir == (BASE_DIR / "backend" / "data" / "custom_uploads").resolve()
    assert s_rel.resolved_chromadb_dir == (BASE_DIR / "backend" / "data" / "custom_chroma").resolve()

    # Relative path starting with backend/
    s_backend = Settings(UPLOAD_DIR="backend/data/uploads2", CHROMADB_DIR="backend/data/chroma2")
    assert s_backend.resolved_upload_dir == (BASE_DIR / "backend" / "data" / "uploads2").resolve()
    assert s_backend.resolved_chromadb_dir == (BASE_DIR / "backend" / "data" / "chroma2").resolve()


def test_database_url_rejection_of_unsupported_schemes():
    # PostgreSQL rejected
    with pytest.raises(ValidationError) as exc:
        Settings(DATABASE_URL="postgresql://user:pass@localhost:5432/careeriq")
    assert "Unsupported database scheme 'postgresql'" in str(exc.value)

    # MySQL rejected
    with pytest.raises(ValidationError) as exc:
        Settings(DATABASE_URL="mysql://root@localhost/careeriq")
    assert "Unsupported database scheme 'mysql'" in str(exc.value)

    # Empty sqlite url rejected
    with pytest.raises(ValidationError) as exc:
        Settings(DATABASE_URL="sqlite://")
    assert "DATABASE_URL must specify a database path" in str(exc.value)


def test_cors_origins_parsing():
    # JSON array
    s1 = Settings(CORS_ORIGINS='["http://localhost:3000", "http://localhost:5173/"]')
    assert s1.CORS_ORIGINS == ["http://localhost:3000", "http://localhost:5173"]

    # Comma-separated string
    s2 = Settings(CORS_ORIGINS="http://localhost:3000, http://127.0.0.1:5173")
    assert s2.CORS_ORIGINS == ["http://localhost:3000", "http://127.0.0.1:5173"]

    # Markdown formatted link stripped
    s3 = Settings(CORS_ORIGINS="[Vite Dev Server](http://localhost:5173)")
    assert s3.CORS_ORIGINS == ["http://localhost:5173"]

    # Invalid scheme rejected
    with pytest.raises(ValidationError):
        Settings(CORS_ORIGINS="ftp://localhost:21")


def test_security_production_secret_key():
    # Insecure key allowed in development
    s_dev = Settings(CAREERIQ_ENV="development", SECRET_KEY="default-insecure-dev-secret-key-change-in-production")
    assert s_dev.SECRET_KEY is not None

    # Insecure key rejected in production
    with pytest.raises(ValidationError) as exc:
        Settings(CAREERIQ_ENV="production", SECRET_KEY="default-insecure-dev-secret-key-change-in-production")
    assert "Insecure or short SECRET_KEY is not permitted" in str(exc.value)

    # Short key rejected in production
    with pytest.raises(ValidationError) as exc:
        Settings(CAREERIQ_ENV="production", SECRET_KEY="short-secret-key")
    assert "at least 32 characters" in str(exc.value)

    # Secure key accepted in production
    secure_key = "a" * 32
    s_prod = Settings(CAREERIQ_ENV="production", SECRET_KEY=secure_key)
    assert s_prod.SECRET_KEY == secure_key


def test_secrets_masked_in_repr():
    s = Settings(SECRET_KEY="super-secret-key-that-must-be-hidden", GEMINI_API_KEY="AIzaSySecretToken")
    repr_str = repr(s)
    assert "super-secret-key-that-must-be-hidden" not in repr_str
    assert "AIzaSySecretToken" not in repr_str


def test_rag_chunk_validators():
    # Non-positive chunk size rejected
    with pytest.raises(ValidationError):
        Settings(RAG_CHUNK_SIZE=0)
    with pytest.raises(ValidationError):
        Settings(RAG_CHUNK_SIZE=-100)

    # Overlap >= chunk size rejected
    with pytest.raises(ValidationError) as exc:
        Settings(RAG_CHUNK_SIZE=500, RAG_CHUNK_OVERLAP=500)
    assert "RAG_CHUNK_OVERLAP" in str(exc.value)

    with pytest.raises(ValidationError) as exc:
        Settings(RAG_CHUNK_SIZE=500, RAG_CHUNK_OVERLAP=600)
    assert "RAG_CHUNK_OVERLAP" in str(exc.value)

    # Negative overlap rejected
    with pytest.raises(ValidationError):
        Settings(RAG_CHUNK_OVERLAP=-1)


def test_rag_top_k_validators():
    # Rerank > Retrieval rejected
    with pytest.raises(ValidationError) as exc:
        Settings(RAG_TOP_K_RETRIEVAL=5, RAG_TOP_K_RERANK=10)
    assert "RAG_TOP_K_RETRIEVAL" in str(exc.value)

    # Non-positive rerank rejected
    with pytest.raises(ValidationError):
        Settings(RAG_TOP_K_RERANK=0)


def test_matching_weights_validation():
    # Valid weights (sum = 1.0)
    s = Settings(MATCH_WEIGHT_SKILLS=0.40, MATCH_WEIGHT_SEMANTIC=0.35, MATCH_WEIGHT_EXPERIENCE=0.25)
    assert abs(s.MATCH_WEIGHT_SKILLS + s.MATCH_WEIGHT_SEMANTIC + s.MATCH_WEIGHT_EXPERIENCE - 1.0) < 1e-4

    # Weights summing to != 1.0 rejected
    with pytest.raises(ValidationError) as exc:
        Settings(MATCH_WEIGHT_SKILLS=0.50, MATCH_WEIGHT_SEMANTIC=0.50, MATCH_WEIGHT_EXPERIENCE=0.50)
    assert "Matching weights must sum to 1.0" in str(exc.value)

    # Non-positive weight rejected
    with pytest.raises(ValidationError) as exc:
        Settings(MATCH_WEIGHT_SKILLS=0.0, MATCH_WEIGHT_SEMANTIC=0.50, MATCH_WEIGHT_EXPERIENCE=0.50)
    assert "must be strictly positive" in str(exc.value)


def test_thinking_level_validation():
    # Valid levels accepted (case-insensitive)
    for level in ["MINIMAL", "low", "Medium", "HIGH"]:
        s = Settings(GEMINI_THINKING_LEVEL=level)
        assert s.GEMINI_THINKING_LEVEL == level.upper()

    # Invalid level rejected
    with pytest.raises(ValidationError) as exc:
        Settings(GEMINI_THINKING_LEVEL="EXTREME")
    assert "Invalid GEMINI_THINKING_LEVEL" in str(exc.value)


def test_upload_size_validation():
    # Non-positive upload size rejected
    with pytest.raises(ValidationError):
        Settings(MAX_UPLOAD_SIZE_BYTES=0)
    with pytest.raises(ValidationError):
        Settings(MAX_UPLOAD_SIZE_BYTES=-500)


def test_embedding_device_and_rag_defaults():
    s = Settings()
    assert s.EMBEDDING_MODEL_NAME == "sentence-transformers/all-MiniLM-L6-v2"
    assert s.EMBEDDING_DEVICE == "cpu"
    assert s.RAG_CHUNK_SIZE == 700
    assert s.RAG_CHUNK_OVERLAP == 150
    assert s.MAX_UPLOAD_SIZE_BYTES == 10 * 1024 * 1024

    # Case-insensitive normalization
    assert Settings(EMBEDDING_DEVICE="CPU").EMBEDDING_DEVICE == "cpu"
    assert Settings(EMBEDDING_DEVICE="cuda:0").EMBEDDING_DEVICE == "cuda:0"

    # Invalid device rejected
    with pytest.raises(ValidationError) as exc:
        Settings(EMBEDDING_DEVICE="tpu")
    assert "Invalid EMBEDDING_DEVICE" in str(exc.value)


def test_render_environment_variable_aliases(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("GEMINI_MODEL", "gemini-3.1-flash-lite")
    monkeypatch.setenv("SECRET_KEY", "a" * 32)
    s = Settings(_env_file=None)
    assert s.CAREERIQ_ENV == "production"
    assert s.GEMINI_DEFAULT_MODEL == "gemini-3.1-flash-lite"
    assert s.CAREERIQ_SERVE_FRONTEND is False
