"""Persistent ChromaDB vector store with strict user_id tenant isolation."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import threading
from typing import Any, Optional

import chromadb
from chromadb.config import Settings as ChromaSettings

from backend.app.core.config import settings
from backend.app.services.rag.chunking import DocumentChunkData

DEFAULT_COLLECTION_NAME = "careeriq_rag_chunks"


@dataclass(frozen=True)
class VectorSearchResult:
    """Single vector similarity match returned from ChromaDB."""

    chroma_id: str
    document_id: int
    user_id: int
    chunk_index: int
    page_number: Optional[int]
    section_name: Optional[str]
    content: str
    similarity_score: float


class ChromaVectorStore:
    """User-isolated persistent ChromaDB repository for RAG chunks."""

    def __init__(
        self,
        persist_dir: Optional[Path] = None,
        collection_name: str = DEFAULT_COLLECTION_NAME,
    ) -> None:
        self._persist_dir = Path(persist_dir) if persist_dir is not None else settings.resolved_chromadb_dir
        self._collection_name = collection_name
        self._client: Optional[chromadb.ClientAPI] = None
        self._collection: Optional[chromadb.Collection] = None
        self._lock = threading.Lock()

    def _get_collection(self) -> chromadb.Collection:
        if self._collection is None:
            with self._lock:
                if self._collection is None:
                    self._persist_dir.mkdir(parents=True, exist_ok=True)
                    self._client = chromadb.PersistentClient(
                        path=str(self._persist_dir),
                        settings=ChromaSettings(anonymized_telemetry=False),
                    )
                    self._collection = self._client.get_or_create_collection(
                        name=self._collection_name,
                        metadata={"hnsw:space": "cosine"},
                    )
        return self._collection

    def upsert_chunks(
        self,
        user_id: int,
        document_id: int,
        chunks: list[DocumentChunkData],
        embeddings: list[list[float]],
        document_title: str,
        file_name: str,
    ) -> None:
        """Inserts or updates chunk vectors and scalar metadata scoped to user_id."""
        if not chunks:
            return
        if len(chunks) != len(embeddings):
            raise ValueError("Chunks count and embeddings count must match.")

        collection = self._get_collection()
        ids: list[str] = []
        documents: list[str] = []
        metadatas: list[dict[str, Any]] = []

        for chunk in chunks:
            if chunk.user_id != user_id or chunk.document_id != document_id:
                raise ValueError("Chunk ownership metadata mismatch during vector upsert.")
            meta: dict[str, Any] = {
                "user_id": int(user_id),
                "document_id": int(document_id),
                "chunk_index": int(chunk.chunk_index),
                "document_title": document_title[:255],
                "file_name": file_name[:255],
            }
            if chunk.page_number is not None:
                meta["page_number"] = int(chunk.page_number)
            if chunk.section_name:
                meta["section_name"] = chunk.section_name[:255]

            ids.append(chunk.chroma_id)
            documents.append(chunk.content)
            metadatas.append(meta)

        collection.upsert(
            ids=ids,
            embeddings=embeddings,
            documents=documents,
            metadatas=metadatas,
        )

    def similarity_search(
        self,
        user_id: int,
        query_embedding: list[float],
        top_k: Optional[int] = None,
        document_ids: Optional[list[int]] = None,
    ) -> list[VectorSearchResult]:
        """Queries ChromaDB strictly filtered by user_id (and optional document_ids)."""
        collection = self._get_collection()
        total_count = collection.count()
        if total_count == 0:
            return []

        requested_k = top_k if top_k is not None else settings.RAG_TOP_K_RETRIEVAL
        if requested_k <= 0:
            return []

        where_filter: dict[str, Any]
        if document_ids:
            unique_doc_ids = [int(doc_id) for doc_id in dict.fromkeys(document_ids)]
            if len(unique_doc_ids) == 1:
                where_filter = {
                    "$and": [
                        {"user_id": int(user_id)},
                        {"document_id": unique_doc_ids[0]},
                    ]
                }
            else:
                where_filter = {
                    "$and": [
                        {"user_id": int(user_id)},
                        {"document_id": {"$in": unique_doc_ids}},
                    ]
                }
        else:
            where_filter = {"user_id": int(user_id)}

        # Count matching records for this tenant scope so n_results never exceeds matching items
        matching = collection.get(where=where_filter, include=[])
        matching_count = len(matching.get("ids") or [])
        if matching_count == 0:
            return []

        n_results = min(requested_k, matching_count)
        raw = collection.query(
            query_embeddings=[query_embedding],
            n_results=n_results,
            where=where_filter,
            include=["documents", "metadatas", "distances"],
        )

        ids_list = (raw.get("ids") or [[]])[0]
        docs_list = (raw.get("documents") or [[]])[0]
        metas_list = (raw.get("metadatas") or [[]])[0]
        dists_list = (raw.get("distances") or [[]])[0]

        results: list[VectorSearchResult] = []
        for chroma_id, doc_text, meta, dist in zip(ids_list, docs_list, metas_list, dists_list):
            if meta is None or int(meta.get("user_id", -1)) != int(user_id):
                continue
            similarity = max(0.0, min(1.0, 1.0 - float(dist)))
            results.append(
                VectorSearchResult(
                    chroma_id=str(chroma_id),
                    document_id=int(meta["document_id"]),
                    user_id=int(meta["user_id"]),
                    chunk_index=int(meta["chunk_index"]),
                    page_number=int(meta["page_number"]) if "page_number" in meta else None,
                    section_name=str(meta["section_name"]) if "section_name" in meta else None,
                    content=str(doc_text or ""),
                    similarity_score=round(similarity, 4),
                )
            )
        return results

    def delete_document_vectors(
        self,
        user_id: int,
        document_id: int,
        chroma_ids: Optional[list[str]] = None,
    ) -> None:
        """Deletes all vectors belonging to (user_id, document_id) idempotently."""
        collection = self._get_collection()
        collection.delete(
            where={
                "$and": [
                    {"user_id": int(user_id)},
                    {"document_id": int(document_id)},
                ]
            }
        )
        if chroma_ids:
            # Also verify no stale entries remain for explicit chroma_ids scoped to user_id
            existing = collection.get(
                ids=chroma_ids,
                where={"user_id": int(user_id)},
                include=[],
            )
            remaining_ids = existing.get("ids") or []
            if remaining_ids:
                collection.delete(ids=remaining_ids)


_vector_store: Optional[ChromaVectorStore] = None
_store_lock = threading.Lock()


def get_vector_store() -> ChromaVectorStore:
    """Returns the global lazy-initialized ChromaVectorStore singleton."""
    global _vector_store
    if _vector_store is None:
        with _store_lock:
            if _vector_store is None:
                _vector_store = ChromaVectorStore()
    return _vector_store
