"""RAG Core services package."""

from backend.app.services.rag.chunking import DocumentChunkData, chunk_segments
from backend.app.services.rag.embeddings import EmbeddingService, get_embedding_service
from backend.app.services.rag.extractors import ExtractedSegment, extract_document_segments
from backend.app.services.rag.llm import GeminiRAGClient, GroundedContextItem
from backend.app.services.rag.service import (
    CitationItem,
    DeletionResult,
    QueryExecutionResult,
    RAGService,
)
from backend.app.services.rag.vector_store import (
    ChromaVectorStore,
    VectorSearchResult,
    get_vector_store,
)

__all__ = [
    "ChromaVectorStore",
    "CitationItem",
    "DeletionResult",
    "DocumentChunkData",
    "EmbeddingService",
    "ExtractedSegment",
    "GeminiRAGClient",
    "GroundedContextItem",
    "QueryExecutionResult",
    "RAGService",
    "VectorSearchResult",
    "chunk_segments",
    "extract_document_segments",
    "get_embedding_service",
    "get_vector_store",
]
