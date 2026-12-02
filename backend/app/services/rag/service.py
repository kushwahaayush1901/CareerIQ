"""End-to-end RAG ingestion, retryable deletion, and grounded query service."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import shutil
from typing import Optional

from sqlalchemy.orm import Session

from backend.app.core.config import settings
from backend.app.core.exceptions import (
    CareerIQException,
    DeletionException,
    ResourceNotFoundException,
)
from backend.app.core.logging import logger
from backend.app.core.security import ValidatedUpload
from backend.app.models.rag_doc import RAGChunk, RAGCollection, RAGDocument
from backend.app.models.user import User
from backend.app.services.rag.chunking import chunk_segments
from backend.app.services.rag.embeddings import EmbeddingService, get_embedding_service
from backend.app.services.rag.extractors import extract_document_segments
from backend.app.services.rag.llm import GeminiRAGClient, GroundedContextItem
from backend.app.services.rag.vector_store import ChromaVectorStore, get_vector_store

MIN_RELEVANT_SIMILARITY = 0.15
DOCUMENT_SYNTHESIS_ACTIONS = frozenset(
    {
        "summarize",
        "explain",
        "important_points",
        "study_notes",
        "practice_questions",
        "key_info",
    }
)


@dataclass(frozen=True)
class CitationItem:
    """Verified citation returned to API callers."""

    source_number: int
    document_id: int
    document_title: str
    file_name: str
    page_number: Optional[int]
    section_name: Optional[str]
    chunk_index: int
    similarity_score: float
    snippet: str


@dataclass(frozen=True)
class QueryExecutionResult:
    """Result returned from semantic retrieval and grounded generation."""

    query: str
    answer: str
    citations: list[CitationItem]
    insufficient_context: bool
    model_used: str


@dataclass(frozen=True)
class DeletionResult:
    """Outcome of a document deletion or retry-delete operation."""

    document_id: int
    file_name: str
    status: str
    vectors_cleaned: bool
    file_cleaned: bool
    db_cleaned: bool


class RAGService:
    """Coordinates document ingestion, deletion lifecycle, retrieval, and Gemini generation."""

    def __init__(
        self,
        embedding_service: Optional[EmbeddingService] = None,
        vector_store: Optional[ChromaVectorStore] = None,
        llm_client: Optional[GeminiRAGClient] = None,
        upload_root: Optional[Path] = None,
    ) -> None:
        self._embedding_service = embedding_service
        self._vector_store = vector_store
        self._llm_client = llm_client
        self._upload_root = Path(upload_root) if upload_root is not None else settings.resolved_upload_dir

    @property
    def embedding_service(self) -> EmbeddingService:
        return self._embedding_service if self._embedding_service is not None else get_embedding_service()

    @property
    def vector_store(self) -> ChromaVectorStore:
        return self._vector_store if self._vector_store is not None else get_vector_store()

    @property
    def llm_client(self) -> GeminiRAGClient:
        return self._llm_client if self._llm_client is not None else GeminiRAGClient()

    def ingest_document(
        self,
        db: Session,
        user: User,
        upload: ValidatedUpload,
        title: Optional[str] = None,
        collection_id: Optional[int] = None,
    ) -> RAGDocument:
        """
        Executes complete ingestion pipeline:
        duplicate check -> storage -> extraction -> chunking -> embeddings -> ChromaDB -> SQLite.
        """
        permanent_path: Optional[Path] = None
        allocated_doc_id: Optional[int] = None
        vectors_upserted = False

        try:
            # 1. Per-user SHA-256 duplicate detection (active or pending docs block re-upload)
            existing = (
                db.query(RAGDocument)
                .filter(
                    RAGDocument.user_id == user.id,
                    RAGDocument.file_hash == upload.file_hash,
                    RAGDocument.status != "DELETED",
                )
                .first()
            )
            if existing is not None:
                raise CareerIQException(
                    f"Duplicate document detected: '{existing.file_name}' with identical SHA-256 hash is already indexed (ID {existing.id}).",
                    status_code=409,
                )

            # 2. Optional collection check
            if collection_id is not None:
                collection = db.query(RAGCollection).filter(RAGCollection.id == collection_id).first()
                if collection is None:
                    raise ResourceNotFoundException("RAGCollection", collection_id)

            if upload.temp_path is None or not upload.temp_path.exists():
                raise CareerIQException("Staged upload file is missing before ingestion.", status_code=500)

            # 3. Extract text before moving permanently so unextractable files fail fast
            segments = extract_document_segments(upload.temp_path, upload.extension)

            # 4. Move staged file into user-scoped upload directory using UUID storage filename
            user_dir = (self._upload_root / f"user_{user.id}").resolve()
            user_dir.mkdir(parents=True, exist_ok=True)
            permanent_path = user_dir / upload.storage_filename
            shutil.move(str(upload.temp_path), str(permanent_path))
            upload.temp_path = None

            clean_title = (title.strip() if title and title.strip() else Path(upload.original_filename).stem)[:255]
            if not clean_title:
                clean_title = upload.original_filename[:255]

            # 5. Flush parent RAGDocument inside uncommitted SQLite transaction to allocate ID
            doc = RAGDocument(
                user_id=user.id,
                collection_id=collection_id,
                title=clean_title,
                file_name=upload.original_filename[:255],
                file_path=str(permanent_path),
                file_hash=upload.file_hash,
                status="ACTIVE",
                total_chunks=0,
            )
            db.add(doc)
            db.flush()
            allocated_doc_id = doc.id

            # 6. Chunk with provenance metadata and generate batch CPU embeddings
            chunks = chunk_segments(
                segments=segments,
                document_id=doc.id,
                user_id=user.id,
            )
            if not chunks:
                raise CareerIQException("Document produced zero indexable text chunks.", status_code=422)

            embeddings = self.embedding_service.embed_texts([chunk.content for chunk in chunks])

            # 7. Upsert into ChromaDB
            self.vector_store.upsert_chunks(
                user_id=user.id,
                document_id=doc.id,
                chunks=chunks,
                embeddings=embeddings,
                document_title=doc.title,
                file_name=doc.file_name,
            )
            vectors_upserted = True

            # 8. Persist RAGChunk rows and finalize SQLite commit
            db_chunks = [
                RAGChunk(
                    document_id=doc.id,
                    user_id=user.id,
                    chunk_index=c.chunk_index,
                    content=c.content,
                    page_number=c.page_number,
                    section_name=c.section_name,
                    chroma_id=c.chroma_id,
                )
                for c in chunks
            ]
            db.add_all(db_chunks)
            doc.total_chunks = len(db_chunks)
            db.commit()
            db.refresh(doc)
            return doc

        except Exception:
            db.rollback()
            if vectors_upserted and allocated_doc_id is not None:
                try:
                    self.vector_store.delete_document_vectors(user_id=user.id, document_id=allocated_doc_id)
                except Exception:
                    logger.error(f"Compensation failed while rolling back ChromaDB vectors for doc {allocated_doc_id}.")
            if permanent_path is not None and permanent_path.exists():
                try:
                    permanent_path.unlink(missing_ok=True)
                except OSError:
                    logger.warning("Compensation failed while removing uploaded file after ingestion error.")
            upload.cleanup()
            raise

    def list_documents(self, db: Session, user: User) -> list[RAGDocument]:
        """Lists all documents owned by user ordered newest first."""
        return (
            db.query(RAGDocument)
            .filter(RAGDocument.user_id == user.id)
            .order_by(RAGDocument.created_at.desc(), RAGDocument.id.desc())
            .all()
        )

    def get_document(self, db: Session, user: User, document_id: int) -> RAGDocument:
        """Retrieves a document enforcing user_id ownership."""
        doc = (
            db.query(RAGDocument)
            .filter(RAGDocument.id == document_id, RAGDocument.user_id == user.id)
            .first()
        )
        if doc is None:
            raise ResourceNotFoundException("RAGDocument", document_id)
        return doc

    def get_document_chunks(self, db: Session, user: User, document_id: int) -> list[RAGChunk]:
        """Lists ordered chunks for a user-owned document."""
        doc = self.get_document(db=db, user=user, document_id=document_id)
        return (
            db.query(RAGChunk)
            .filter(RAGChunk.document_id == doc.id, RAGChunk.user_id == user.id)
            .order_by(RAGChunk.chunk_index.asc())
            .all()
        )

    def delete_document(
        self,
        db: Session,
        user: User,
        document_id: int,
        is_retry: bool = False,
    ) -> DeletionResult:
        """
        Idempotent, retryable deletion across ChromaDB, local filesystem, and SQLite.
        Preserves SQLite cleanup metadata while PENDING_DELETION / DELETION_FAILED.
        """
        doc = self.get_document(db=db, user=user, document_id=document_id)

        if is_retry and doc.status not in {"PENDING_DELETION", "DELETION_FAILED"}:
            raise CareerIQException(
                f"Document {document_id} is '{doc.status}' and does not require deletion retry.",
                status_code=400,
            )

        file_name = doc.file_name
        file_path = Path(doc.file_path)
        chunk_rows = (
            db.query(RAGChunk)
            .filter(RAGChunk.document_id == doc.id, RAGChunk.user_id == user.id)
            .all()
        )
        chroma_ids = [row.chroma_id for row in chunk_rows]

        # Step 1: Mark PENDING_DELETION so cleanup identifiers remain durable across failures
        doc.status = "PENDING_DELETION"
        doc.error_message = None
        db.commit()

        # Step 2: Clean up external ChromaDB vectors
        try:
            self.vector_store.delete_document_vectors(
                user_id=user.id,
                document_id=doc.id,
                chroma_ids=chroma_ids,
            )
        except Exception as exc:
            doc.status = "DELETION_FAILED"
            doc.error_message = f"Vector store cleanup failed ({type(exc).__name__})."
            db.commit()
            logger.error(f"ChromaDB cleanup failed for doc_id={doc.id}, user_id={user.id}: {type(exc).__name__}")
            raise DeletionException(
                f"Document deletion failed during vector cleanup and is marked DELETION_FAILED for retry."
            ) from exc

        # Step 3: Clean up physical file on disk
        try:
            if file_path.exists():
                file_path.unlink(missing_ok=True)
        except OSError as exc:
            doc.status = "DELETION_FAILED"
            doc.error_message = f"File cleanup failed ({type(exc).__name__})."
            db.commit()
            logger.error(f"Disk file cleanup failed for doc_id={doc.id}, user_id={user.id}: {type(exc).__name__}")
            raise DeletionException(
                "Document deletion failed during file cleanup and is marked DELETION_FAILED for retry."
            ) from exc

        # Step 4: Clean up SQLite chunks and document record only after external cleanup succeeds
        db.query(RAGChunk).filter(RAGChunk.document_id == doc.id, RAGChunk.user_id == user.id).delete()
        db.delete(doc)
        db.commit()

        return DeletionResult(
            document_id=document_id,
            file_name=file_name,
            status="DELETED",
            vectors_cleaned=True,
            file_cleaned=True,
            db_cleaned=True,
        )

    def query_documents(
        self,
        db: Session,
        user: User,
        query: str,
        top_k: Optional[int] = None,
        document_ids: Optional[list[int]] = None,
        action: str = "qa",
        history: Optional[list[tuple[str, str]]] = None,
    ) -> QueryExecutionResult:
        """
        Executes user-scoped semantic retrieval and Gemini grounded generation.
        Supports Q&A as well as document-level actions (summarize, notes, practice questions, etc.)
        through the same RAG retrieval and citation pipeline.
        """
        cleaned_query = query.strip()
        if not cleaned_query:
            raise CareerIQException("Query cannot be empty.", status_code=400)

        # Verify ownership if caller scopes query to specific document_ids
        if document_ids:
            unique_ids = list(dict.fromkeys(document_ids))
            owned_docs = (
                db.query(RAGDocument)
                .filter(
                    RAGDocument.user_id == user.id,
                    RAGDocument.id.in_(unique_ids),
                    RAGDocument.status == "ACTIVE",
                )
                .all()
            )
            owned_id_set = {d.id for d in owned_docs}
            missing = [doc_id for doc_id in unique_ids if doc_id not in owned_id_set]
            if missing:
                raise ResourceNotFoundException("RAGDocument", missing[0])
        else:
            has_active = (
                db.query(RAGDocument.id)
                .filter(RAGDocument.user_id == user.id, RAGDocument.status == "ACTIVE")
                .first()
            )
            if has_active is None:
                return QueryExecutionResult(
                    query=cleaned_query,
                    answer="No active documents are indexed for your account yet. Please upload a PDF, DOCX, or TXT document first.",
                    citations=[],
                    insufficient_context=True,
                    model_used=self.llm_client.model_name,
                )

        is_synthesis_action = action in DOCUMENT_SYNTHESIS_ACTIONS
        default_k = min(8, settings.RAG_TOP_K_RETRIEVAL) if is_synthesis_action else settings.RAG_TOP_K_RERANK
        effective_k = top_k if top_k is not None else default_k

        query_embedding = self.embedding_service.embed_query(cleaned_query)

        vector_hits = self.vector_store.similarity_search(
            user_id=user.id,
            query_embedding=query_embedding,
            top_k=effective_k,
            document_ids=document_ids,
        )

        # For strict Q&A, filter out unrelated chunks; for synthesis actions, retain retrieved chunks
        # and backfill sequential chunks from the document if semantic matches are sparse.
        if is_synthesis_action:
            relevant_hits = vector_hits
        else:
            relevant_hits = [hit for hit in vector_hits if hit.similarity_score >= MIN_RELEVANT_SIMILARITY]

        ordered_pairs: list[tuple[RAGChunk, RAGDocument, float]] = []
        seen_chroma_ids: set[str] = set()

        if relevant_hits:
            chroma_id_order = [hit.chroma_id for hit in relevant_hits]
            rows = (
                db.query(RAGChunk, RAGDocument)
                .join(RAGDocument, RAGChunk.document_id == RAGDocument.id)
                .filter(
                    RAGChunk.chroma_id.in_(chroma_id_order),
                    RAGChunk.user_id == user.id,
                    RAGDocument.user_id == user.id,
                    RAGDocument.status == "ACTIVE",
                )
                .all()
            )
            row_by_chroma = {chunk.chroma_id: (chunk, doc) for chunk, doc in rows}
            for hit in relevant_hits:
                pair = row_by_chroma.get(hit.chroma_id)
                if pair is not None and hit.chroma_id not in seen_chroma_ids:
                    seen_chroma_ids.add(hit.chroma_id)
                    ordered_pairs.append((pair[0], pair[1], hit.similarity_score))

        # Backfill representative document chunks in reading order for broad document actions
        # (e.g., Summarize, Study Notes) when generic prompt wording has few vector hits.
        if is_synthesis_action and len(ordered_pairs) < effective_k:
            doc_query = (
                db.query(RAGChunk, RAGDocument)
                .join(RAGDocument, RAGChunk.document_id == RAGDocument.id)
                .filter(
                    RAGChunk.user_id == user.id,
                    RAGDocument.user_id == user.id,
                    RAGDocument.status == "ACTIVE",
                )
            )
            if document_ids:
                doc_query = doc_query.filter(RAGDocument.id.in_(list(dict.fromkeys(document_ids))))
            fallback_rows = (
                doc_query.order_by(RAGDocument.id.desc(), RAGChunk.chunk_index.asc())
                .limit(effective_k)
                .all()
            )
            for chunk_row, doc_row in fallback_rows:
                if len(ordered_pairs) >= effective_k:
                    break
                if chunk_row.chroma_id not in seen_chroma_ids:
                    seen_chroma_ids.add(chunk_row.chroma_id)
                    ordered_pairs.append((chunk_row, doc_row, 1.0))

        if not ordered_pairs:
            return QueryExecutionResult(
                query=cleaned_query,
                answer="I could not find relevant information in your uploaded documents to answer that question.",
                citations=[],
                insufficient_context=True,
                model_used=self.llm_client.model_name,
            )

        contexts: list[GroundedContextItem] = []
        citations: list[CitationItem] = []
        for source_num, (chunk_row, doc_row, score) in enumerate(ordered_pairs, start=1):
            contexts.append(
                GroundedContextItem(
                    source_number=source_num,
                    document_id=doc_row.id,
                    document_title=doc_row.title,
                    file_name=doc_row.file_name,
                    page_number=chunk_row.page_number,
                    section_name=chunk_row.section_name,
                    chunk_index=chunk_row.chunk_index,
                    content=chunk_row.content,
                    similarity_score=score,
                )
            )
            snippet = chunk_row.content[:240] + ("..." if len(chunk_row.content) > 240 else "")
            citations.append(
                CitationItem(
                    source_number=source_num,
                    document_id=doc_row.id,
                    document_title=doc_row.title,
                    file_name=doc_row.file_name,
                    page_number=chunk_row.page_number,
                    section_name=chunk_row.section_name,
                    chunk_index=chunk_row.chunk_index,
                    similarity_score=score,
                    snippet=snippet,
                )
            )

        answer = self.llm_client.generate_grounded_answer(
            query=cleaned_query,
            contexts=contexts,
            action=action,
            history=history,
        )
        return QueryExecutionResult(
            query=cleaned_query,
            answer=answer,
            citations=citations,
            insufficient_context=False,
            model_used=self.llm_client.last_model_used,
        )
