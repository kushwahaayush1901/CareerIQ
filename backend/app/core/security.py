"""Security and streaming upload validation helpers for CareerIQ."""

from __future__ import annotations

import codecs
from dataclasses import dataclass
import gc
import hashlib
import io
from pathlib import Path
import re
import tempfile
from typing import Any, BinaryIO, Optional
import uuid
import zipfile
import zlib

import puremagic
import pymupdf

from backend.app.core.config import settings
from backend.app.core.exceptions import SecurityValidationException
from backend.app.core.logging import logger

STREAM_CHUNK_SIZE: int = 64 * 1024  # 64 KB bounded streaming chunks
MAX_DOCX_UNCOMPRESSED_BYTES: int = 100 * 1024 * 1024  # 100 MB safety cap against zip bombs

ALLOWED_MIME_TYPES: dict[str, list[str]] = {
    "application/pdf": [".pdf"],
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": [".docx"],
    "text/plain": [".txt"],
}

EXTENSION_TO_MIME: dict[str, str] = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".txt": "text/plain",
}

REQUIRED_DOCX_ENTRIES: frozenset[str] = frozenset(
    {"[Content_Types].xml", "word/document.xml"}
)

# Reject ASCII control characters in TXT except \t (0x09), \n (0x0A), and \r (0x0D)
_BINARY_CONTROL_BYTES_RE = re.compile(rb"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_PDF_SIGNATURE_PREFIX = b"%PDF-"
_ZIP_LOCAL_HEADER_PREFIX = b"PK\x03\x04"


@dataclass
class ValidatedUpload:
    """Metadata and temporary staging location for a validated upload."""

    original_filename: str
    storage_filename: str
    extension: str
    mime_type: str
    file_hash: str
    file_size_bytes: int
    temp_path: Optional[Path]

    def cleanup(self) -> None:
        """Removes the staged temporary file if it still exists."""
        if self.temp_path is not None:
            try:
                self.temp_path.unlink(missing_ok=True)
            except OSError:
                logger.warning("Failed to remove temporary validation file during cleanup.")
            self.temp_path = None


def sanitize_and_validate_filename(filename: Optional[str]) -> tuple[str, str]:
    """
    Validates an untrusted client filename against path traversal and unsupported extensions.
    Returns (sanitized_basename, normalized_extension).
    """
    if not isinstance(filename, str):
        raise SecurityValidationException("Filename must be a non-empty string.")

    cleaned = filename.strip()
    if not cleaned:
        raise SecurityValidationException("Filename cannot be empty.")

    if "\x00" in cleaned or any(ord(ch) < 32 for ch in cleaned):
        raise SecurityValidationException("Filename contains illegal control characters.")

    if "/" in cleaned or "\\" in cleaned or ":" in cleaned:
        raise SecurityValidationException(
            "Invalid filename: path separators and drive qualifiers are not permitted."
        )

    parsed = Path(cleaned)
    if ".." in parsed.parts or parsed.name != cleaned:
        raise SecurityValidationException(
            "Invalid filename: path traversal sequences are not permitted."
        )

    if not parsed.stem or parsed.stem in {".", ".."}:
        raise SecurityValidationException("Filename must include a valid base name.")

    ext = parsed.suffix.lower()
    if ext not in EXTENSION_TO_MIME:
        raise SecurityValidationException(
            f"Unsupported file extension '{ext}'. Only .pdf, .docx, and .txt are permitted."
        )

    return cleaned, ext


def generate_safe_storage_filename(extension: str) -> str:
    """Generates a random UUID-based storage filename decoupled from untrusted user input."""
    normalized_ext = extension.strip().lower()
    if normalized_ext not in EXTENSION_TO_MIME:
        raise SecurityValidationException(
            f"Unsupported file extension '{extension}'. Only .pdf, .docx, and .txt are permitted."
        )
    return f"{uuid.uuid4().hex}{normalized_ext}"


class _StreamingUploadValidator:
    """Incremental chunked stream validator backed by a temporary staging file."""

    def __init__(self, filename: Optional[str], temp_dir: Optional[Path] = None) -> None:
        self.original_filename, self.extension = sanitize_and_validate_filename(filename)
        self.mime_type = EXTENSION_TO_MIME[self.extension]
        self.storage_filename = generate_safe_storage_filename(self.extension)
        self.max_size_bytes = settings.MAX_UPLOAD_SIZE_BYTES

        self._hasher = hashlib.sha256()
        self._total_bytes = 0
        self._header_buffer = bytearray()
        self._txt_decoder = (
            codecs.getincrementaldecoder("utf-8")(errors="strict")
            if self.extension == ".txt"
            else None
        )

        staging_dir: Optional[str] = None
        if temp_dir is not None:
            resolved_temp_dir = Path(temp_dir).resolve()
            resolved_temp_dir.mkdir(parents=True, exist_ok=True)
            staging_dir = str(resolved_temp_dir)

        tmp = tempfile.NamedTemporaryFile(
            mode="wb",
            delete=False,
            dir=staging_dir,
            prefix="careeriq_stage_",
            suffix=self.extension,
        )
        self._tmp_file: Optional[BinaryIO] = tmp
        self.temp_path: Optional[Path] = Path(tmp.name)

    def feed_chunk(self, chunk: bytes) -> None:
        """Validates and stages a single bounded chunk without buffering the full upload."""
        if not isinstance(chunk, (bytes, bytearray)):
            raise SecurityValidationException("Malformed upload stream: expected binary bytes.")

        if not chunk:
            return

        chunk_bytes = bytes(chunk)
        self._total_bytes += len(chunk_bytes)
        if self._total_bytes > self.max_size_bytes:
            raise SecurityValidationException(
                f"File size exceeds maximum allowed limit of {self.max_size_bytes} bytes."
            )

        if len(self._header_buffer) < 1024:
            remaining = 1024 - len(self._header_buffer)
            self._header_buffer.extend(chunk_bytes[:remaining])

        if self._txt_decoder is not None:
            self._validate_txt_chunk(chunk_bytes)

        self._hasher.update(chunk_bytes)
        if self._tmp_file is None:
            raise SecurityValidationException("Temporary staging stream is closed.")
        self._tmp_file.write(chunk_bytes)

    def _validate_txt_chunk(self, chunk: bytes) -> None:
        if b"\x00" in chunk or _BINARY_CONTROL_BYTES_RE.search(chunk):
            raise SecurityValidationException(
                "Invalid TXT file: binary content or null bytes are not permitted."
            )
        try:
            assert self._txt_decoder is not None
            self._txt_decoder.decode(chunk, final=False)
        except UnicodeDecodeError:
            raise SecurityValidationException(
                "Invalid TXT file: content must be valid UTF-8 encoded text."
            )

    def _close_temp_file(self) -> None:
        if self._tmp_file is not None:
            try:
                self._tmp_file.close()
            except OSError:
                pass
            self._tmp_file = None

    def abort_and_cleanup(self) -> None:
        """Closes and removes any temporary staging file on failure."""
        self._close_temp_file()
        if self.temp_path is not None:
            try:
                self.temp_path.unlink(missing_ok=True)
            except PermissionError:
                # Release any C-extension/traceback-held handle on Windows before retrying unlink
                gc.collect()
                try:
                    self.temp_path.unlink(missing_ok=True)
                except OSError:
                    logger.warning("Unable to delete temporary staging file after validation failure.")
            except OSError:
                logger.warning("Unable to delete temporary staging file after validation failure.")
            self.temp_path = None

    def finalize(self) -> ValidatedUpload:
        """Closes the staged file, performs deep signature checks, and returns upload metadata."""
        self._close_temp_file()

        if self._total_bytes == 0:
            raise SecurityValidationException("Uploaded file is empty.")

        header = bytes(self._header_buffer)
        if self.extension == ".pdf":
            self._validate_pdf(header)
        elif self.extension == ".docx":
            self._validate_docx(header)
        elif self.extension == ".txt":
            self._validate_txt_final(header)

        return ValidatedUpload(
            original_filename=self.original_filename,
            storage_filename=self.storage_filename,
            extension=self.extension,
            mime_type=self.mime_type,
            file_hash=self._hasher.hexdigest(),
            file_size_bytes=self._total_bytes,
            temp_path=self.temp_path,
        )

    def _validate_pdf(self, header: bytes) -> None:
        if not header.lstrip().startswith(_PDF_SIGNATURE_PREFIX):
            raise SecurityValidationException(
                "Invalid PDF file: missing required %PDF- file signature."
            )

        if self.temp_path is None:
            raise SecurityValidationException("Staged PDF file is unavailable for validation.")

        pdf_error_detail: Optional[str] = None
        try:
            with pymupdf.open(str(self.temp_path), filetype="pdf") as doc:
                if not doc.is_pdf or doc.page_count < 1:
                    pdf_error_detail = (
                        "Invalid PDF file: document structure could not be verified."
                    )
        except Exception:
            logger.warning("PyMuPDF validation rejected malformed or spoofed PDF upload.")
            pdf_error_detail = "Invalid or corrupted PDF file."

        # Raise outside the except block so PyMuPDF exception traceback frames do not retain file handles on Windows
        if pdf_error_detail is not None:
            raise SecurityValidationException(pdf_error_detail)

    def _validate_docx(self, header: bytes) -> None:
        if not header.startswith(_ZIP_LOCAL_HEADER_PREFIX):
            raise SecurityValidationException(
                "Invalid DOCX file: missing valid ZIP/OOXML signature."
            )

        if self.temp_path is None:
            raise SecurityValidationException("Staged DOCX file is unavailable for validation.")

        docx_error_detail: Optional[str] = None
        try:
            with zipfile.ZipFile(self.temp_path, "r") as archive:
                member_names = set(archive.namelist())
                if not REQUIRED_DOCX_ENTRIES.issubset(member_names):
                    docx_error_detail = (
                        "Invalid DOCX file: archive does not contain required OOXML entries."
                    )
                else:
                    total_uncompressed = sum(info.file_size for info in archive.infolist())
                    if total_uncompressed > MAX_DOCX_UNCOMPRESSED_BYTES:
                        docx_error_detail = (
                            "Invalid DOCX file: uncompressed archive size exceeds safe limit."
                        )
                    elif archive.testzip() is not None:
                        docx_error_detail = (
                            "Corrupted DOCX file: archive integrity check failed."
                        )
        except (zipfile.BadZipFile, zipfile.LargeZipFile, zlib.error, EOFError, OSError, RuntimeError):
            logger.warning("ZIP integrity validation rejected malformed or corrupted DOCX upload.")
            docx_error_detail = "Invalid or corrupted DOCX archive."

        if docx_error_detail is not None:
            raise SecurityValidationException(docx_error_detail)

    def _validate_txt_final(self, header: bytes) -> None:
        try:
            assert self._txt_decoder is not None
            self._txt_decoder.decode(b"", final=True)
        except UnicodeDecodeError:
            raise SecurityValidationException(
                "Invalid TXT file: incomplete or invalid UTF-8 byte sequence."
            )

        if header.lstrip().startswith(_PDF_SIGNATURE_PREFIX):
            raise SecurityValidationException(
                "Invalid TXT file: file signature matches PDF rather than plain text."
            )

        try:
            matches = puremagic.magic_string(header)
        except Exception:
            matches = []

        if matches:
            detected_mime = matches[0].mime_type or ""
            if not detected_mime.startswith("text/"):
                raise SecurityValidationException(
                    "Invalid TXT file: detected binary or non-text file signature."
                )


def validate_file_stream(
    stream: BinaryIO,
    filename: Optional[str],
    temp_dir: Optional[Path] = None,
) -> ValidatedUpload:
    """
    Streams a synchronous binary upload in 64 KB chunks, enforces size limit during read,
    calculates SHA-256 incrementally, validates actual file structure, and returns ValidatedUpload.
    Cleans up temporary staging files automatically if validation fails.
    """
    if stream is None or not callable(getattr(stream, "read", None)):
        raise SecurityValidationException("Invalid upload stream.")

    validator = _StreamingUploadValidator(filename=filename, temp_dir=temp_dir)
    try:
        while True:
            chunk = stream.read(STREAM_CHUNK_SIZE)
            if chunk is None:
                raise SecurityValidationException("Malformed upload stream: received None chunk.")
            if not chunk:
                break
            validator.feed_chunk(chunk)

        return validator.finalize()
    except SecurityValidationException:
        validator.abort_and_cleanup()
        raise
    except OSError:
        validator.abort_and_cleanup()
        logger.warning("I/O failure while streaming upload for validation.")
        raise SecurityValidationException("Failed to process upload stream.")
    except Exception:
        validator.abort_and_cleanup()
        logger.warning("Unexpected error while validating upload stream.")
        raise SecurityValidationException("Malformed or unreadable upload stream.")


async def validate_upload_file(
    upload_file: Any,
    temp_dir: Optional[Path] = None,
) -> ValidatedUpload:
    """
    Streams an async FastAPI UploadFile (or compatible async .read(n) object) in 64 KB chunks,
    enforces size limit during read, calculates SHA-256 incrementally, and validates structure.
    Cleans up temporary staging files automatically if validation fails.
    """
    if upload_file is None or not callable(getattr(upload_file, "read", None)):
        raise SecurityValidationException("Invalid upload file.")

    filename = getattr(upload_file, "filename", None)
    validator = _StreamingUploadValidator(filename=filename, temp_dir=temp_dir)
    try:
        while True:
            chunk = await upload_file.read(STREAM_CHUNK_SIZE)
            if chunk is None:
                raise SecurityValidationException("Malformed upload stream: received None chunk.")
            if not chunk:
                break
            validator.feed_chunk(chunk)

        return validator.finalize()
    except SecurityValidationException:
        validator.abort_and_cleanup()
        raise
    except OSError:
        validator.abort_and_cleanup()
        logger.warning("I/O failure while streaming async upload for validation.")
        raise SecurityValidationException("Failed to process upload stream.")
    except Exception:
        validator.abort_and_cleanup()
        logger.warning("Unexpected error while validating async upload stream.")
        raise SecurityValidationException("Malformed or unreadable upload stream.")


def validate_file_security(file_bytes: bytes, filename: str) -> str:
    """
    Legacy in-memory compatibility helper delegating to streaming validation.
    Returns the verified MIME type or raises SecurityValidationException.
    """
    if not isinstance(file_bytes, (bytes, bytearray)):
        raise SecurityValidationException("Malformed file payload: expected bytes.")

    result = validate_file_stream(io.BytesIO(bytes(file_bytes)), filename=filename)
    try:
        return result.mime_type
    finally:
        result.cleanup()
