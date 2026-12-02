"""Application configuration loaded from environment variables and .env file."""

import re
import json
from pathlib import Path
from typing import List, Union
from pydantic import AliasChoices, Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url

# Project Root Directory: CareerIQ/
BASE_DIR = Path(__file__).resolve().parent.parent.parent.parent


def _resolve_storage_path(base_root: Path, path_str: str) -> Path:
    """
    Resolves relative or absolute storage paths safely across operating systems.
    - Absolute paths are preserved.
    - Relative paths starting with 'backend' are resolved against project root.
    - Other relative paths default to residing inside backend/.
    """
    raw = Path(path_str.strip())
    if raw.is_absolute():
        return raw.resolve()
    if raw.parts and raw.parts[0] == "backend":
        return (base_root / raw).resolve()
    return (base_root / "backend" / raw).resolve()


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Server Configuration
    CAREERIQ_ENV: str = Field(
        default="development",
        validation_alias=AliasChoices("CAREERIQ_ENV", "ENVIRONMENT"),
    )
    CAREERIQ_HOST: str = "127.0.0.1"
    CAREERIQ_PORT: int = 8000
    CAREERIQ_DEBUG: bool = True
    CAREERIQ_SERVE_FRONTEND: bool = False

    # Security
    SECRET_KEY: str = Field(
        default="default-insecure-dev-secret-key-change-in-production",
        repr=False,
    )
    CORS_ORIGINS: Union[List[str], str] = ["http://localhost:5173", "http://127.0.0.1:5173"]

    # Database & Storage
    DATABASE_URL: str = "sqlite:///./data/careeriq.db"
    UPLOAD_DIR: str = "./data/uploads"
    CHROMADB_DIR: str = "./data/chromadb"
    MAX_UPLOAD_SIZE_BYTES: int = 10 * 1024 * 1024  # 10 MB

    # AI & LLM Providers (Gemini 3.8 Architecture)
    GEMINI_API_KEY: str = Field(default="", repr=False)
    GEMINI_DEFAULT_MODEL: str = Field(
        default="gemini-3.8-flash",
        validation_alias=AliasChoices("GEMINI_DEFAULT_MODEL", "GEMINI_MODEL"),
    )
    GEMINI_REASONING_MODEL: str = "gemini-3.8-flash"
    GEMINI_THINKING_LEVEL: str = "LOW"  # MINIMAL, LOW, MEDIUM, HIGH

    # RAG & Embedding Settings
    EMBEDDING_MODEL_NAME: str = "sentence-transformers/all-MiniLM-L6-v2"
    EMBEDDING_DEVICE: str = "cpu"
    RAG_CHUNK_SIZE: int = 700
    RAG_CHUNK_OVERLAP: int = 150
    RAG_TOP_K_RETRIEVAL: int = 15
    RAG_TOP_K_RERANK: int = 5

    # Matcher Weight Configurations
    MATCH_WEIGHT_SKILLS: float = 0.40
    MATCH_WEIGHT_SEMANTIC: float = 0.35
    MATCH_WEIGHT_EXPERIENCE: float = 0.25

    # ---------------------------------------------------------
    # Field Validators
    # ---------------------------------------------------------

    @field_validator("DATABASE_URL")
    @classmethod
    def validate_database_url(cls, v: str) -> str:
        try:
            url = make_url(v)
        except Exception as e:
            raise ValueError(f"Invalid DATABASE_URL format: {e}") from e

        backend_name = url.get_backend_name()
        if backend_name != "sqlite":
            raise ValueError(
                f"Unsupported database scheme '{backend_name}'. "
                "Phase 1 only supports SQLite ('sqlite')."
            )
        if not url.database:
            raise ValueError("DATABASE_URL must specify a database path or ':memory:'.")
        return v

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def assemble_cors_origins(cls, v: Union[str, List[str]]) -> List[str]:
        raw_list: List[str] = []
        if isinstance(v, str):
            trimmed = v.strip()
            if trimmed.startswith("[") and trimmed.endswith("]"):
                try:
                    parsed = json.loads(trimmed)
                    if isinstance(parsed, list):
                        raw_list = [str(item) for item in parsed]
                except Exception:
                    inner = trimmed[1:-1]
                    raw_list = [item.strip() for item in inner.split(",") if item.strip()]
            else:
                raw_list = [item.strip() for item in trimmed.split(",") if item.strip()]
        elif isinstance(v, (list, tuple, set)):
            raw_list = [str(item) for item in v]
        else:
            raise ValueError(f"Invalid CORS_ORIGINS type: {type(v)}")

        sanitized: List[str] = []
        for origin in raw_list:
            clean = origin.strip().strip("'\"")
            if not clean:
                continue

            # Strip any markdown link format e.g. [text](https://example.com) -> https://example.com
            md_match = re.match(r"^\[.*?\]\((https?://[^)]+)\)$", clean)
            if md_match:
                clean = md_match.group(1).strip()

            # Enforce valid origin structure
            if clean != "*" and not clean.startswith(("http://", "https://")):
                raise ValueError(
                    f"Invalid CORS origin '{clean}'. Origins must start with 'http://' or 'https://', or be '*'."
                )

            # Strip trailing slash for exact browser origin matching
            clean = clean.rstrip("/")
            if clean not in sanitized:
                sanitized.append(clean)

        if not sanitized:
            raise ValueError("CORS_ORIGINS must contain at least one valid origin.")
        return sanitized

    @field_validator("RAG_CHUNK_SIZE")
    @classmethod
    def validate_chunk_size(cls, v: int) -> int:
        if v <= 0:
            raise ValueError("RAG_CHUNK_SIZE must be a positive integer greater than 0.")
        return v

    @field_validator("MAX_UPLOAD_SIZE_BYTES")
    @classmethod
    def validate_max_upload_size(cls, v: int) -> int:
        if v <= 0:
            raise ValueError("MAX_UPLOAD_SIZE_BYTES must be a positive integer greater than 0.")
        return v

    @field_validator("GEMINI_THINKING_LEVEL")
    @classmethod
    def validate_thinking_level(cls, v: str) -> str:
        valid_levels = {"MINIMAL", "LOW", "MEDIUM", "HIGH"}
        normalized = v.strip().upper()
        if normalized not in valid_levels:
            raise ValueError(
                f"Invalid GEMINI_THINKING_LEVEL '{v}'. Must be one of {sorted(valid_levels)}."
            )
        return normalized

    @field_validator("EMBEDDING_DEVICE")
    @classmethod
    def validate_embedding_device(cls, v: str) -> str:
        normalized = v.strip().lower()
        if not re.match(r"^(cpu|cuda(:\d+)?|mps)$", normalized):
            raise ValueError(
                f"Invalid EMBEDDING_DEVICE '{v}'. Must be 'cpu', 'mps', 'cuda', or 'cuda:<index>'."
            )
        return normalized

    # ---------------------------------------------------------
    # Cross-Field & Security Model Validators
    # ---------------------------------------------------------

    @model_validator(mode="after")
    def validate_configuration_integrity(self) -> "Settings":
        # 1. RAG chunk overlap vs chunk size
        if self.RAG_CHUNK_OVERLAP < 0:
            raise ValueError("RAG_CHUNK_OVERLAP must be non-negative (>= 0).")
        if self.RAG_CHUNK_OVERLAP >= self.RAG_CHUNK_SIZE:
            raise ValueError(
                f"RAG_CHUNK_OVERLAP ({self.RAG_CHUNK_OVERLAP}) must be strictly less than "
                f"RAG_CHUNK_SIZE ({self.RAG_CHUNK_SIZE})."
            )

        # 2. RAG retrieval vs rerank
        if self.RAG_TOP_K_RERANK <= 0:
            raise ValueError("RAG_TOP_K_RERANK must be greater than 0.")
        if self.RAG_TOP_K_RETRIEVAL < self.RAG_TOP_K_RERANK:
            raise ValueError(
                f"RAG_TOP_K_RETRIEVAL ({self.RAG_TOP_K_RETRIEVAL}) must be greater than or equal to "
                f"RAG_TOP_K_RERANK ({self.RAG_TOP_K_RERANK})."
            )

        # 3. Matcher weights positivity and sum to 1.0 within tolerance
        weights = [
            ("MATCH_WEIGHT_SKILLS", self.MATCH_WEIGHT_SKILLS),
            ("MATCH_WEIGHT_SEMANTIC", self.MATCH_WEIGHT_SEMANTIC),
            ("MATCH_WEIGHT_EXPERIENCE", self.MATCH_WEIGHT_EXPERIENCE),
        ]
        for name, w in weights:
            if w <= 0:
                raise ValueError(f"{name} ({w}) must be strictly positive (> 0).")

        total_weight = sum(w for _, w in weights)
        if abs(total_weight - 1.0) > 1e-4:
            raise ValueError(
                f"Matching weights must sum to 1.0 (got {total_weight:.4f}). "
                f"Configured: skills={self.MATCH_WEIGHT_SKILLS}, "
                f"semantic={self.MATCH_WEIGHT_SEMANTIC}, "
                f"experience={self.MATCH_WEIGHT_EXPERIENCE}"
            )

        # 4. Production SECRET_KEY validation
        insecure_keys = {
            "default-insecure-dev-secret-key-change-in-production",
            "change-this-to-a-secure-random-32-byte-hex-string",
            "secret",
            "",
        }
        if self.CAREERIQ_ENV.lower() == "production":
            if self.SECRET_KEY in insecure_keys or len(self.SECRET_KEY) < 32:
                raise ValueError(
                    "Insecure or short SECRET_KEY is not permitted when CAREERIQ_ENV is 'production'. "
                    "Provide a secure random key of at least 32 characters in .env."
                )

        return self

    # ---------------------------------------------------------
    # Pure Path Resolution Properties (No Filesystem Side Effects)
    # ---------------------------------------------------------

    @property
    def resolved_upload_dir(self) -> Path:
        """Returns absolute path to upload directory without mutating the filesystem."""
        return _resolve_storage_path(BASE_DIR, self.UPLOAD_DIR)

    @property
    def resolved_chromadb_dir(self) -> Path:
        """Returns absolute path to ChromaDB persistence directory without mutating the filesystem."""
        return _resolve_storage_path(BASE_DIR, self.CHROMADB_DIR)

    @property
    def resolved_database_path(self) -> Path:
        """Returns absolute path to SQLite DB file without mutating the filesystem."""
        url = make_url(self.DATABASE_URL)
        if url.get_backend_name() != "sqlite":
            raise ValueError(
                f"Unsupported database scheme '{url.get_backend_name()}'. Phase 1 only supports SQLite."
            )
        db_name = url.database
        if not db_name or db_name == ":memory:":
            return Path(":memory:")
        return _resolve_storage_path(BASE_DIR, db_name)

    def ensure_directories(self) -> None:
        """Explicitly creates necessary runtime directories if they do not exist."""
        db_path = self.resolved_database_path
        if str(db_path) != ":memory:":
            db_path.parent.mkdir(parents=True, exist_ok=True)
        self.resolved_upload_dir.mkdir(parents=True, exist_ok=True)
        self.resolved_chromadb_dir.mkdir(parents=True, exist_ok=True)


settings = Settings()
