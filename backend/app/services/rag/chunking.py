"""Configurable recursive text chunking with provenance metadata preservation."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from langchain_text_splitters import RecursiveCharacterTextSplitter

from backend.app.core.config import settings
from backend.app.services.rag.extractors import ExtractedSegment


@dataclass(frozen=True)
class DocumentChunkData:
    """Chunk payload ready for embedding, ChromaDB upsert, and SQLite persistence."""

    document_id: int
    user_id: int
    chunk_index: int
    content: str
    page_number: Optional[int]
    section_name: Optional[str]
    chroma_id: str


def chunk_segments(
    segments: list[ExtractedSegment],
    document_id: int,
    user_id: int,
    chunk_size: Optional[int] = None,
    chunk_overlap: Optional[int] = None,
) -> list[DocumentChunkData]:
    """
    Splits extracted segments using RecursiveCharacterTextSplitter while preserving
    document_id, user_id, page_number, section_name, and deterministic chunk_index.
    """
    resolved_size = chunk_size if chunk_size is not None else settings.RAG_CHUNK_SIZE
    resolved_overlap = chunk_overlap if chunk_overlap is not None else settings.RAG_CHUNK_OVERLAP

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=resolved_size,
        chunk_overlap=resolved_overlap,
        separators=["\n\n", "\n", ". ", " ", ""],
        length_function=len,
    )

    chunks: list[DocumentChunkData] = []
    chunk_index = 0

    for segment in segments:
        pieces = splitter.split_text(segment.text)
        for piece in pieces:
            cleaned = piece.strip()
            if not cleaned:
                continue
            chunks.append(
                DocumentChunkData(
                    document_id=document_id,
                    user_id=user_id,
                    chunk_index=chunk_index,
                    content=cleaned,
                    page_number=segment.page_number,
                    section_name=segment.section_name,
                    chroma_id=f"u{user_id}_d{document_id}_c{chunk_index}",
                )
            )
            chunk_index += 1

    return chunks
