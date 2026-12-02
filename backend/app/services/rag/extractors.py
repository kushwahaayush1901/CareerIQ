"""Document extraction utilities for PDF, DOCX, and TXT files."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

import docx
from docx.oxml.table import CT_Tbl
from docx.oxml.text.paragraph import CT_P
from docx.table import Table
from docx.text.paragraph import Paragraph
import pymupdf

from backend.app.core.exceptions import CareerIQException


@dataclass(frozen=True)
class ExtractedSegment:
    """Extracted text unit carrying provenance metadata."""

    text: str
    page_number: Optional[int] = None
    section_name: Optional[str] = None
    metadata: dict[str, Any] = field(default_factory=dict)


def _clean_text(raw: str) -> str:
    """Normalizes line endings and trims extraneous blank lines while preserving paragraphs."""
    normalized = raw.replace("\r\n", "\n").replace("\r", "\n").replace("\x00", "")
    lines = [line.rstrip() for line in normalized.split("\n")]
    return "\n".join(lines).strip()


def extract_pdf_segments(file_path: Path) -> list[ExtractedSegment]:
    """Extracts page-indexed text segments from a PDF using PyMuPDF."""
    segments: list[ExtractedSegment] = []
    with pymupdf.open(str(file_path), filetype="pdf") as doc:
        for page_index in range(doc.page_count):
            page = doc.load_page(page_index)
            page_text = _clean_text(page.get_text("text") or "")
            if page_text:
                segments.append(
                    ExtractedSegment(
                        text=page_text,
                        page_number=page_index + 1,
                        section_name=None,
                        metadata={"source_type": "pdf"},
                    )
                )
    return segments


def extract_docx_segments(file_path: Path) -> list[ExtractedSegment]:
    """Extracts section-aware text segments from a DOCX file in body order."""
    document = docx.Document(str(file_path))
    segments: list[ExtractedSegment] = []

    current_section: Optional[str] = None
    buffer: list[str] = []

    def flush_buffer() -> None:
        if buffer:
            joined = _clean_text("\n".join(buffer))
            buffer.clear()
            if joined:
                segments.append(
                    ExtractedSegment(
                        text=joined,
                        page_number=None,
                        section_name=current_section,
                        metadata={"source_type": "docx"},
                    )
                )

    for child in document.element.body.iterchildren():
        if isinstance(child, CT_P):
            para = Paragraph(child, document)
            text = _clean_text(para.text or "")
            if not text:
                continue
            style_name = (para.style.name if para.style else "") or ""
            if style_name.lower().startswith("heading"):
                flush_buffer()
                current_section = text[:255]
                buffer.append(text)
            else:
                buffer.append(text)
        elif isinstance(child, CT_Tbl):
            table = Table(child, document)
            for row in table.rows:
                row_cells = [_clean_text(cell.text or "") for cell in row.cells]
                non_empty = [cell for cell in row_cells if cell]
                if non_empty:
                    buffer.append(" | ".join(non_empty))

    flush_buffer()
    return segments


def extract_txt_segments(file_path: Path) -> list[ExtractedSegment]:
    """Extracts UTF-8 plain text segment from a TXT file."""
    raw_text = file_path.read_text(encoding="utf-8").lstrip("\ufeff")
    cleaned = _clean_text(raw_text)
    if not cleaned:
        return []
    return [
        ExtractedSegment(
            text=cleaned,
            page_number=None,
            section_name=None,
            metadata={"source_type": "txt"},
        )
    ]


def extract_document_segments(file_path: Path, extension: str) -> list[ExtractedSegment]:
    """Dispatches extraction by verified file extension and validates non-empty text."""
    ext = extension.strip().lower()
    if ext == ".pdf":
        segments = extract_pdf_segments(file_path)
    elif ext == ".docx":
        segments = extract_docx_segments(file_path)
    elif ext == ".txt":
        segments = extract_txt_segments(file_path)
    else:
        raise CareerIQException(f"Unsupported document extension for extraction: '{ext}'.")

    if not segments:
        raise CareerIQException(
            "No extractable text found in document. Scanned image-only or blank files are not supported.",
            status_code=422,
        )
    return segments
