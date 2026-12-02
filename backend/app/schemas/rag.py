"""Pydantic schemas for RAG document ingestion, management, and grounded querying."""

from __future__ import annotations

from datetime import datetime
from typing import List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

RAGActionType = Literal[
    "qa",
    "summarize",
    "explain",
    "important_points",
    "study_notes",
    "practice_questions",
    "key_info",
]


class RAGDocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    collection_id: Optional[int] = None
    title: str
    file_name: str
    file_hash: str
    status: str
    error_message: Optional[str] = None
    total_chunks: int
    created_at: datetime


class RAGChunkOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    document_id: int
    chunk_index: int
    content: str
    page_number: Optional[int] = None
    section_name: Optional[str] = None
    chroma_id: str


class RAGDocumentDeletionOut(BaseModel):
    document_id: int
    file_name: str
    status: str
    vectors_cleaned: bool
    file_cleaned: bool
    db_cleaned: bool


class ChatHistoryTurn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(..., min_length=1, max_length=4000)


class RAGQueryRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=4000, description="Question or prompt over indexed documents")
    action: RAGActionType = Field(default="qa", description="AI document action mode")
    top_k: Optional[int] = Field(default=None, ge=1, le=20, description="Maximum number of chunks to retrieve")
    document_ids: Optional[List[int]] = Field(
        default=None,
        description="Optional list of user-owned document IDs to restrict retrieval",
    )
    history: Optional[List[ChatHistoryTurn]] = Field(
        default=None,
        max_length=10,
        description="Recent conversation turns for follow-up question context",
    )


class RAGCitationOut(BaseModel):
    source_number: int
    document_id: int
    document_title: str
    file_name: str
    page_number: Optional[int] = None
    section_name: Optional[str] = None
    chunk_index: int
    similarity_score: float
    snippet: str


class RAGQueryResponse(BaseModel):
    model_config = ConfigDict(protected_namespaces=())

    query: str
    answer: str
    citations: List[RAGCitationOut]
    insufficient_context: bool
    model_used: str
