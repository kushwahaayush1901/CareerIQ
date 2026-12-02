"""Comprehensive unit tests for streaming file upload security and format validation."""

from __future__ import annotations

import hashlib
import io
from pathlib import Path
import zipfile

import docx
import pymupdf
import pytest
from starlette.datastructures import UploadFile

from backend.app.core.config import settings
from backend.app.core.exceptions import SecurityValidationException
from backend.app.core.security import (
    STREAM_CHUNK_SIZE,
    generate_safe_storage_filename,
    sanitize_and_validate_filename,
    validate_file_security,
    validate_file_stream,
    validate_upload_file,
)


def _create_valid_pdf_bytes(text: str = "CareerIQ Placement Guide") -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), text)
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


def _create_valid_docx_bytes(text: str = "CareerIQ Candidate Resume") -> bytes:
    document = docx.Document()
    document.add_paragraph(text)
    buf = io.BytesIO()
    document.save(buf)
    return buf.getvalue()


class _SpyChunkStream:
    """Simulated large stream that records chunk sizes and total bytes read."""

    def __init__(self, total_size: int, fill_byte: bytes = b"A") -> None:
        self.total_size = total_size
        self.fill_byte = fill_byte
        self.bytes_read = 0
        self.requested_sizes: list[int] = []

    def read(self, size: int = -1) -> bytes:
        assert size is not None and size > 0, "Streaming validator must pass a bounded positive chunk size."
        self.requested_sizes.append(size)
        remaining = self.total_size - self.bytes_read
        if remaining <= 0:
            return b""
        to_read = min(size, remaining)
        self.bytes_read += to_read
        return self.fill_byte * to_read


def test_valid_pdf(tmp_path: Path):
    pdf_bytes = _create_valid_pdf_bytes()
    result = validate_file_stream(io.BytesIO(pdf_bytes), "resume.pdf", temp_dir=tmp_path)
    try:
        assert result.extension == ".pdf"
        assert result.mime_type == "application/pdf"
        assert result.original_filename == "resume.pdf"
        assert result.storage_filename.endswith(".pdf")
        assert result.storage_filename != "resume.pdf"
        assert result.file_size_bytes == len(pdf_bytes)
        assert result.file_hash == hashlib.sha256(pdf_bytes).hexdigest()
        assert result.temp_path is not None and result.temp_path.exists()
    finally:
        result.cleanup()

    assert list(tmp_path.iterdir()) == []


def test_invalid_pdf_signature_and_spoofed_structure(tmp_path: Path):
    # Text renamed to .pdf
    with pytest.raises(SecurityValidationException) as exc1:
        validate_file_stream(io.BytesIO(b"Not a real PDF file"), "fake.pdf", temp_dir=tmp_path)
    assert "%PDF-" in exc1.value.detail
    assert str(tmp_path) not in exc1.value.detail

    # Spoofed %PDF- header with invalid body
    with pytest.raises(SecurityValidationException) as exc2:
        validate_file_stream(io.BytesIO(b"%PDF-1.7\ncorrupted body content"), "spoof.pdf", temp_dir=tmp_path)
    assert str(tmp_path) not in exc2.value.detail
    assert list(tmp_path.iterdir()) == []


def test_valid_docx(tmp_path: Path):
    docx_bytes = _create_valid_docx_bytes()
    result = validate_file_stream(io.BytesIO(docx_bytes), "notes.docx", temp_dir=tmp_path)
    try:
        assert result.extension == ".docx"
        assert (
            result.mime_type
            == "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        )
        assert result.file_size_bytes == len(docx_bytes)
        assert result.file_hash == hashlib.sha256(docx_bytes).hexdigest()
        assert result.temp_path is not None and result.temp_path.exists()
    finally:
        result.cleanup()

    assert list(tmp_path.iterdir()) == []


def test_generic_zip_renamed_to_docx(tmp_path: Path):
    # Plain ZIP missing OOXML entries
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("readme.txt", "just a generic zip")

    with pytest.raises(SecurityValidationException) as exc:
        validate_file_stream(io.BytesIO(buf.getvalue()), "archive.docx", temp_dir=tmp_path)
    assert "OOXML" in exc.value.detail

    # ZIP with [Content_Types].xml only (missing word/document.xml)
    partial_buf = io.BytesIO()
    with zipfile.ZipFile(partial_buf, "w") as zf:
        zf.writestr("[Content_Types].xml", "<Types/>")

    with pytest.raises(SecurityValidationException):
        validate_file_stream(io.BytesIO(partial_buf.getvalue()), "partial.docx", temp_dir=tmp_path)

    assert list(tmp_path.iterdir()) == []


def test_corrupted_docx_archive(tmp_path: Path):
    valid_docx = _create_valid_docx_bytes("Long enough content for archive corruption testing" * 10)
    truncated_docx = valid_docx[: len(valid_docx) // 2]

    with pytest.raises(SecurityValidationException) as exc1:
        validate_file_stream(io.BytesIO(truncated_docx), "truncated.docx", temp_dir=tmp_path)
    assert str(tmp_path) not in exc1.value.detail

    # Corrupt CRC inside a zip containing required OOXML names
    corrupt_buf = io.BytesIO()
    with zipfile.ZipFile(corrupt_buf, "w") as zf:
        zf.writestr("[Content_Types].xml", "<Types/>")
        zf.writestr("word/document.xml", "<document>valid content</document>")
    raw = bytearray(corrupt_buf.getvalue())
    # Flip bytes inside stored entry payload/CRC without breaking central directory
    idx = raw.find(b"valid content")
    assert idx != -1
    raw[idx] ^= 0xFF

    with pytest.raises(SecurityValidationException) as exc2:
        validate_file_stream(io.BytesIO(bytes(raw)), "bad_crc.docx", temp_dir=tmp_path)
    assert str(tmp_path) not in exc2.value.detail
    assert list(tmp_path.iterdir()) == []


def test_valid_txt_and_multibyte_utf8_across_chunks(tmp_path: Path):
    # Place a 4-byte UTF-8 emoji straddling the 64 KB chunk boundary
    prefix = b"a" * (STREAM_CHUNK_SIZE - 2)
    emoji = "🚀".encode("utf-8")  # 4 bytes
    payload = prefix + emoji + "\nLine 2\tIndented — Café\n".encode("utf-8")

    result = validate_file_stream(io.BytesIO(payload), "guide.txt", temp_dir=tmp_path)
    try:
        assert result.extension == ".txt"
        assert result.mime_type == "text/plain"
        assert result.file_size_bytes == len(payload)
        assert result.file_hash == hashlib.sha256(payload).hexdigest()
    finally:
        result.cleanup()

    assert list(tmp_path.iterdir()) == []


def test_invalid_utf8_txt(tmp_path: Path):
    invalid_utf8 = b"Resume section\n\xff\xfe\x80\xe9"
    with pytest.raises(SecurityValidationException) as exc:
        validate_file_stream(io.BytesIO(invalid_utf8), "bad_encoding.txt", temp_dir=tmp_path)
    assert "UTF-8" in exc.value.detail
    assert list(tmp_path.iterdir()) == []


def test_binary_content_renamed_to_txt(tmp_path: Path):
    # Null bytes
    with pytest.raises(SecurityValidationException):
        validate_file_stream(io.BytesIO(b"hello\x00world"), "nullbytes.txt", temp_dir=tmp_path)

    # Control characters (e.g. ZIP / binary bytes)
    with pytest.raises(SecurityValidationException):
        validate_file_stream(io.BytesIO(b"PK\x03\x04binary"), "zip_as_txt.txt", temp_dir=tmp_path)

    # PNG binary header
    with pytest.raises(SecurityValidationException):
        validate_file_stream(io.BytesIO(b"\x89PNG\r\n\x1a\n\x00\x00"), "image.txt", temp_dir=tmp_path)

    # PDF header renamed to TXT
    with pytest.raises(SecurityValidationException):
        validate_file_stream(io.BytesIO(b"%PDF-1.4\n1 0 obj\n"), "pdf_as_txt.txt", temp_dir=tmp_path)

    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("filename", ["empty.pdf", "empty.docx", "empty.txt"])
def test_empty_file_rejected(tmp_path: Path, filename: str):
    with pytest.raises(SecurityValidationException) as exc:
        validate_file_stream(io.BytesIO(b""), filename, temp_dir=tmp_path)
    assert "empty" in exc.value.detail.lower()
    assert list(tmp_path.iterdir()) == []


def test_exact_10mb_boundary_accepted(tmp_path: Path):
    exact_size = settings.MAX_UPLOAD_SIZE_BYTES
    assert exact_size == 10 * 1024 * 1024
    stream = _SpyChunkStream(total_size=exact_size, fill_byte=b"X")

    result = validate_file_stream(stream, "exact_10mb.txt", temp_dir=tmp_path)
    try:
        assert result.file_size_bytes == exact_size
        assert stream.bytes_read == exact_size
        assert all(0 < sz <= STREAM_CHUNK_SIZE for sz in stream.requested_sizes)
    finally:
        result.cleanup()

    assert list(tmp_path.iterdir()) == []


def test_exceeding_10mb_rejected_immediately_and_not_buffered(tmp_path: Path):
    # 1 byte over 10 MB
    over_limit_stream = _SpyChunkStream(total_size=settings.MAX_UPLOAD_SIZE_BYTES + 1, fill_byte=b"X")
    with pytest.raises(SecurityValidationException) as exc:
        validate_file_stream(over_limit_stream, "over_by_one.txt", temp_dir=tmp_path)
    assert "exceeds maximum" in exc.value.detail.lower()
    assert list(tmp_path.iterdir()) == []

    # Large 20 MB stream must stop reading immediately after passing 10 MB
    large_stream = _SpyChunkStream(total_size=20 * 1024 * 1024, fill_byte=b"Y")
    with pytest.raises(SecurityValidationException):
        validate_file_stream(large_stream, "too_large.txt", temp_dir=tmp_path)

    assert large_stream.bytes_read <= settings.MAX_UPLOAD_SIZE_BYTES + STREAM_CHUNK_SIZE
    assert large_stream.bytes_read < 20 * 1024 * 1024
    assert all(0 < sz <= STREAM_CHUNK_SIZE for sz in large_stream.requested_sizes)
    assert list(tmp_path.iterdir()) == []


def test_incremental_sha256_correctness(tmp_path: Path):
    # Multi-chunk payload spanning ~4 chunks
    payload = b"".join(f"Line {i}: CareerIQ RAG document content.\n".encode("utf-8") for i in range(6000))
    assert len(payload) > 3 * STREAM_CHUNK_SIZE
    expected_hash = hashlib.sha256(payload).hexdigest()

    result = validate_file_stream(io.BytesIO(payload), "multichunk.txt", temp_dir=tmp_path)
    try:
        assert result.file_hash == expected_hash
        assert result.file_size_bytes == len(payload)
    finally:
        result.cleanup()


def test_temp_file_cleanup_on_failure_and_manual_cleanup(tmp_path: Path):
    # Failed validation leaves zero staged files
    with pytest.raises(SecurityValidationException):
        validate_file_stream(io.BytesIO(b"bad pdf"), "broken.pdf", temp_dir=tmp_path)
    assert list(tmp_path.iterdir()) == []

    # Successful validation creates a single file in temp_dir, and cleanup removes it
    result = validate_file_stream(io.BytesIO(b"Valid text"), "ok.txt", temp_dir=tmp_path)
    assert len(list(tmp_path.iterdir())) == 1
    result.cleanup()
    assert result.temp_path is None
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize(
    "malicious_name",
    [
        "../../etc/passwd.txt",
        "..\\..\\Windows\\system.pdf",
        "/etc/passwd.txt",
        "C:\\temp\\evil.docx",
        "nested/dir/resume.pdf",
        "nested\\dir\\resume.pdf",
        "../resume.pdf",
        "resume\x00.pdf",
        "...txt",
        ".pdf",
    ],
)
def test_path_traversal_attempts_blocked_and_safe_names_generated(tmp_path: Path, malicious_name: str):
    with pytest.raises(SecurityValidationException):
        sanitize_and_validate_filename(malicious_name)

    with pytest.raises(SecurityValidationException):
        validate_file_stream(io.BytesIO(b"Valid text"), malicious_name, temp_dir=tmp_path)

    assert list(tmp_path.iterdir()) == []

    safe_name = generate_safe_storage_filename(".pdf")
    assert safe_name.endswith(".pdf")
    assert len(safe_name) == 36  # 32 hex uuid + '.pdf'
    assert "/" not in safe_name and "\\" not in safe_name and ".." not in safe_name


@pytest.mark.parametrize(
    "filename",
    [
        "script.exe",
        "archive.zip",
        "page.html",
        "notes.md",
        "legacy.doc",
        "no_extension",
        "document.rtf",
    ],
)
def test_unsupported_extensions_rejected(tmp_path: Path, filename: str):
    with pytest.raises(SecurityValidationException) as exc:
        validate_file_stream(io.BytesIO(b"some bytes"), filename, temp_dir=tmp_path)
    assert "Unsupported file extension" in exc.value.detail
    assert list(tmp_path.iterdir()) == []


def test_malformed_inputs_and_legacy_helper(tmp_path: Path):
    # Invalid stream objects
    with pytest.raises(SecurityValidationException):
        validate_file_stream(None, "doc.txt", temp_dir=tmp_path)  # type: ignore[arg-type]

    class _NoRead:
        pass

    with pytest.raises(SecurityValidationException):
        validate_file_stream(_NoRead(), "doc.txt", temp_dir=tmp_path)  # type: ignore[arg-type]

    # Stream yielding str instead of bytes
    with pytest.raises(SecurityValidationException):
        validate_file_stream(io.StringIO("hello"), "doc.txt", temp_dir=tmp_path)  # type: ignore[arg-type]

    # Stream yielding None
    class _NoneStream:
        def read(self, _n: int = -1):
            return None

    with pytest.raises(SecurityValidationException):
        validate_file_stream(_NoneStream(), "doc.txt", temp_dir=tmp_path)  # type: ignore[arg-type]

    # Invalid filenames
    for bad_name in [None, "", "   ", 123]:
        with pytest.raises(SecurityValidationException):
            validate_file_stream(io.BytesIO(b"hello"), bad_name, temp_dir=tmp_path)  # type: ignore[arg-type]

    # Legacy helper validates properly and cleans up
    assert validate_file_security(_create_valid_pdf_bytes(), "legacy.pdf") == "application/pdf"
    with pytest.raises(SecurityValidationException):
        validate_file_security("not-bytes", "legacy.txt")  # type: ignore[arg-type]

    assert list(tmp_path.iterdir()) == []


@pytest.mark.anyio
async def test_async_validate_upload_file_streaming(tmp_path: Path):
    pdf_bytes = _create_valid_pdf_bytes("Async Upload Test")
    upload = UploadFile(filename="async_resume.pdf", file=io.BytesIO(pdf_bytes))

    result = await validate_upload_file(upload, temp_dir=tmp_path)
    try:
        assert result.mime_type == "application/pdf"
        assert result.file_hash == hashlib.sha256(pdf_bytes).hexdigest()
        assert result.file_size_bytes == len(pdf_bytes)
    finally:
        result.cleanup()

    # Invalid async upload cleans up temp file
    bad_upload = UploadFile(filename="bad.txt", file=io.BytesIO(b"\xff\xfe\x00"))
    with pytest.raises(SecurityValidationException):
        await validate_upload_file(bad_upload, temp_dir=tmp_path)
    assert list(tmp_path.iterdir()) == []
