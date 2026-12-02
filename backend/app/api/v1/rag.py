"""FastAPI endpoints for RAG document upload, management, deletion, and grounded querying."""

from __future__ import annotations

from typing import List, Optional

from fastapi import APIRouter, Depends, File, Form, UploadFile, status
from fastapi.concurrency import run_in_threadpool
from sqlalchemy.orm import Session

from backend.app.api.deps import get_current_user, get_db
from backend.app.core.security import validate_upload_file
from backend.app.models.user import User
from backend.app.schemas.common import APIResponse
from backend.app.schemas.rag import (
    RAGCitationOut,
    RAGChunkOut,
    RAGDocumentDeletionOut,
    RAGDocumentOut,
    RAGQueryRequest,
    RAGQueryResponse,
)
from backend.app.services.rag.service import RAGService

router = APIRouter(prefix="/rag", tags=["RAG"])

_rag_service = RAGService()


def get_rag_service() -> RAGService:
    """Dependency provider returning the RAGService orchestrator."""
    return _rag_service


@router.post(
    "/documents/upload",
    response_model=APIResponse[RAGDocumentOut],
    status_code=status.HTTP_201_CREATED,
)
async def upload_rag_document(
    file: UploadFile = File(...),
    title: Optional[str] = Form(default=None),
    collection_id: Optional[int] = Form(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    rag_service: RAGService = Depends(get_rag_service),
) -> APIResponse[RAGDocumentOut]:
    """Streams, validates, extracts, chunks, embeds, and indexes a PDF/DOCX/TXT document."""
    validated = await validate_upload_file(file)
    doc = await run_in_threadpool(
        rag_service.ingest_document,
        db=db,
        user=current_user,
        upload=validated,
        title=title,
        collection_id=collection_id,
    )
    return APIResponse[RAGDocumentOut](
        success=True,
        message=f"Document '{doc.file_name}' uploaded and indexed ({doc.total_chunks} chunks).",
        data=RAGDocumentOut.model_validate(doc),
    )


@router.get(
    "/documents",
    response_model=APIResponse[List[RAGDocumentOut]],
    status_code=status.HTTP_200_OK,
)
def list_rag_documents(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    rag_service: RAGService = Depends(get_rag_service),
) -> APIResponse[List[RAGDocumentOut]]:
    """Lists all RAG documents owned by the authenticated user."""
    docs = rag_service.list_documents(db=db, user=current_user)
    return APIResponse[List[RAGDocumentOut]](
        success=True,
        message=f"Retrieved {len(docs)} document(s).",
        data=[RAGDocumentOut.model_validate(doc) for doc in docs],
    )


@router.get(
    "/documents/{document_id}",
    response_model=APIResponse[RAGDocumentOut],
    status_code=status.HTTP_200_OK,
)
def get_rag_document(
    document_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    rag_service: RAGService = Depends(get_rag_service),
) -> APIResponse[RAGDocumentOut]:
    """Retrieves metadata for a single user-owned RAG document."""
    doc = rag_service.get_document(db=db, user=current_user, document_id=document_id)
    return APIResponse[RAGDocumentOut](
        success=True,
        message="Document retrieved successfully.",
        data=RAGDocumentOut.model_validate(doc),
    )


@router.get(
    "/documents/{document_id}/chunks",
    response_model=APIResponse[List[RAGChunkOut]],
    status_code=status.HTTP_200_OK,
)
def get_rag_document_chunks(
    document_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    rag_service: RAGService = Depends(get_rag_service),
) -> APIResponse[List[RAGChunkOut]]:
    """Lists ordered chunks and provenance metadata for a user-owned document."""
    chunks = rag_service.get_document_chunks(db=db, user=current_user, document_id=document_id)
    return APIResponse[List[RAGChunkOut]](
        success=True,
        message=f"Retrieved {len(chunks)} chunk(s).",
        data=[RAGChunkOut.model_validate(chunk) for chunk in chunks],
    )


@router.delete(
    "/documents/{document_id}",
    response_model=APIResponse[RAGDocumentDeletionOut],
    status_code=status.HTTP_200_OK,
)
def delete_rag_document(
    document_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    rag_service: RAGService = Depends(get_rag_service),
) -> APIResponse[RAGDocumentDeletionOut]:
    """Deletes a user-owned document across ChromaDB, local disk, and SQLite."""
    outcome = rag_service.delete_document(
        db=db,
        user=current_user,
        document_id=document_id,
        is_retry=False,
    )
    return APIResponse[RAGDocumentDeletionOut](
        success=True,
        message=f"Document '{outcome.file_name}' deleted cleanly.",
        data=RAGDocumentDeletionOut(
            document_id=outcome.document_id,
            file_name=outcome.file_name,
            status=outcome.status,
            vectors_cleaned=outcome.vectors_cleaned,
            file_cleaned=outcome.file_cleaned,
            db_cleaned=outcome.db_cleaned,
        ),
    )


@router.post(
    "/documents/{document_id}/retry-delete",
    response_model=APIResponse[RAGDocumentDeletionOut],
    status_code=status.HTTP_200_OK,
)
def retry_delete_rag_document(
    document_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    rag_service: RAGService = Depends(get_rag_service),
) -> APIResponse[RAGDocumentDeletionOut]:
    """Retries deletion for a document stuck in PENDING_DELETION or DELETION_FAILED."""
    outcome = rag_service.delete_document(
        db=db,
        user=current_user,
        document_id=document_id,
        is_retry=True,
    )
    return APIResponse[RAGDocumentDeletionOut](
        success=True,
        message=f"Deletion retry succeeded for '{outcome.file_name}'.",
        data=RAGDocumentDeletionOut(
            document_id=outcome.document_id,
            file_name=outcome.file_name,
            status=outcome.status,
            vectors_cleaned=outcome.vectors_cleaned,
            file_cleaned=outcome.file_cleaned,
            db_cleaned=outcome.db_cleaned,
        ),
    )


@router.post(
    "/query",
    response_model=APIResponse[RAGQueryResponse],
    status_code=status.HTTP_200_OK,
)
def query_rag_documents(
    payload: RAGQueryRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    rag_service: RAGService = Depends(get_rag_service),
) -> APIResponse[RAGQueryResponse]:
    """Runs semantic retrieval over user-owned documents and returns a Gemini-grounded answer."""
    history_turns = (
        [(turn.role, turn.content) for turn in payload.history]
        if payload.history
        else None
    )
    result = rag_service.query_documents(
        db=db,
        user=current_user,
        query=payload.query,
        top_k=payload.top_k,
        document_ids=payload.document_ids,
        action=payload.action,
        history=history_turns,
    )
    return APIResponse[RAGQueryResponse](
        success=True,
        message="Query processed successfully.",
        data=RAGQueryResponse(
            query=result.query,
            answer=result.answer,
            citations=[
                RAGCitationOut(
                    source_number=c.source_number,
                    document_id=c.document_id,
                    document_title=c.document_title,
                    file_name=c.file_name,
                    page_number=c.page_number,
                    section_name=c.section_name,
                    chunk_index=c.chunk_index,
                    similarity_score=c.similarity_score,
                    snippet=c.snippet,
                )
                for c in result.citations
            ],
            insufficient_context=result.insufficient_context,
            model_used=result.model_used,
        ),
    )
