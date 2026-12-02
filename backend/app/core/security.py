"""Security and validation helpers for CareerIQ."""

from pathlib import Path
from typing import BinaryIO
import puremagic
from backend.app.core.exceptions import SecurityValidationException
from backend.app.core.config import settings

ALLOWED_MIME_TYPES = {
    "application/pdf": [".pdf"],
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": [".docx"],
}


def validate_file_security(file_bytes: bytes, filename: str) -> str:
    """
    Validates file extension and inspects magic bytes.
    Returns the verified MIME type or raises SecurityValidationException.
    """
    if len(file_bytes) > settings.MAX_UPLOAD_SIZE_BYTES:
        raise SecurityValidationException(
            f"File size ({len(file_bytes)} bytes) exceeds maximum limit of {settings.MAX_UPLOAD_SIZE_BYTES} bytes (10MB)."
        )

    file_ext = Path(filename).suffix.lower()
    if file_ext not in [".pdf", ".docx"]:
        raise SecurityValidationException(
            f"Unsupported file extension '{file_ext}'. Only .pdf and .docx are permitted."
        )

    try:
        matches = puremagic.magic_string(file_bytes)
        if not matches:
            raise SecurityValidationException("Unable to verify file signature (corrupt or unknown binary header).")

        matched_mime = matches[0].mime_type
    except Exception as e:
        raise SecurityValidationException(f"Magic byte inspection failed: {str(e)}")

    if file_ext == ".pdf":
        # Check PDF header explicitly: %PDF-
        if not file_bytes.startswith(b"%PDF-"):
            raise SecurityValidationException("File claims to be PDF but lacks valid %PDF- magic signature.")
        return "application/pdf"

    if file_ext == ".docx":
        # Check zip header PK\x03\x04
        if not file_bytes.startswith(b"PK\x03\x04"):
            raise SecurityValidationException("File claims to be DOCX but lacks valid PK zip signature.")
        return "application/vnd.openxmlformats-officedocument.wordprocessingml.document"

    raise SecurityValidationException(f"MIME type '{matched_mime}' does not match allowed types.")
