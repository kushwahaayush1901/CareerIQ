"""End-to-end integration tests for Phase 2 RAG FastAPI endpoints, ownership, deletion retry, and startup."""

from __future__ import annotations

import hashlib
import io
from pathlib import Path
from unittest.mock import MagicMock, patch

import docx
import pymupdf
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import URL, create_engine, event
from sqlalchemy.orm import Session, sessionmaker

import backend.app.models  # noqa: F401
from backend.app.api.deps import get_current_user, get_db
from backend.app.api.v1.rag import get_rag_service
from backend.app.db.base import Base
from backend.app.main import app
from backend.app.models.rag_doc import RAGChunk, RAGDocument
from backend.app.models.user import User
from backend.app.services.rag.llm import GeminiRAGClient
from backend.app.services.rag.service import RAGService
from backend.app.services.rag.vector_store import ChromaVectorStore


class _DeterministicTestEmbedder:
    """Fast deterministic CPU-style embedder for isolated endpoint integration tests."""

    def embed_texts(self, texts: list[str], batch_size: int = 32) -> list[list[float]]:
        vectors: list[list[float]] = []
        for text in texts:
            lower = text.lower()
            # Deterministic semantic buckets for test queries
            v = [
                1.0 if ("python" in lower or "fastapi" in lower or "backend" in lower) else 0.0,
                1.0 if ("kubernetes" in lower or "docker" in lower) else 0.0,
                1.0 if ("interview" in lower or "star" in lower) else 0.0,
                1.0 if "nitrogen" in lower else 0.0,
            ] + [0.0] * 12
            if sum(v) == 0.0:
                v[4] = 1.0
            norm = sum(x * x for x in v) ** 0.5
            vectors.append([x / norm for x in v])
        return vectors

    def embed_query(self, query: str) -> list[float]:
        return self.embed_texts([query])[0]


def _make_pdf(text: str) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), text)
    data = doc.tobytes()
    doc.close()
    return data


def _make_docx(heading: str, body: str) -> bytes:
    document = docx.Document()
    document.add_heading(heading, level=1)
    document.add_paragraph(body)
    buf = io.BytesIO()
    document.save(buf)
    return buf.getvalue()


@pytest.fixture()
def rag_env(tmp_path: Path):
    """Creates an isolated SQLite DB, upload root, ChromaDB store, and two tenant users."""
    db_file = tmp_path / "test_rag.db"
    db_url = URL.create(drivername="sqlite", database=str(db_file))
    test_engine = create_engine(db_url, connect_args={"check_same_thread": False})

    @event.listens_for(test_engine, "connect")
    def _pragmas(dbapi_conn, _rec):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA journal_mode=WAL;")
        cur.execute("PRAGMA busy_timeout=5000;")
        cur.execute("PRAGMA foreign_keys=ON;")
        cur.close()

    Base.metadata.create_all(bind=test_engine)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)

    with TestingSessionLocal() as seed_db:
        user_a = User(email="alice@careeriq.local", full_name="Alice Candidate")
        user_b = User(email="bob@careeriq.local", full_name="Bob Candidate")
        seed_db.add_all([user_a, user_b])
        seed_db.commit()
        seed_db.refresh(user_a)
        seed_db.refresh(user_b)
        user_a_id = user_a.id
        user_b_id = user_b.id

    active_user_id = {"value": user_a_id}

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    def override_get_current_user(db: Session = pytest.importorskip("fastapi").Depends(override_get_db)):
        return db.query(User).filter(User.id == active_user_id["value"]).first()

    # Build fresh FastAPI dependency overrides
    from fastapi import Depends

    def _get_current_user_dep(db: Session = Depends(override_get_db)) -> User:
        user = db.query(User).filter(User.id == active_user_id["value"]).first()
        assert user is not None
        return user

    vector_store = ChromaVectorStore(persist_dir=tmp_path / "chroma", collection_name="rag_api_test")
    llm_client = GeminiRAGClient(api_key="test-key-for-mock", model_name="gemini-3.8-flash", thinking_level="LOW")
    rag_service = RAGService(
        embedding_service=_DeterministicTestEmbedder(),  # type: ignore[arg-type]
        vector_store=vector_store,
        llm_client=llm_client,
        upload_root=tmp_path / "uploads",
    )

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_user] = _get_current_user_dep
    app.dependency_overrides[get_rag_service] = lambda: rag_service

    try:
        with TestClient(app) as client:
            yield {
                "client": client,
                "session_maker": TestingSessionLocal,
                "user_a_id": user_a_id,
                "user_b_id": user_b_id,
                "active_user_id": active_user_id,
                "rag_service": rag_service,
                "vector_store": vector_store,
                "upload_root": tmp_path / "uploads",
            }
    finally:
        app.dependency_overrides.clear()
        test_engine.dispose()


def test_startup_health_does_not_load_embedding_model():
    from backend.app.services.rag import embeddings as emb_mod

    with patch("backend.app.services.rag.embeddings.SentenceTransformer") as mock_st:
        with TestClient(app) as client:
            res = client.get("/api/v1/health")
            assert res.status_code == 200
            assert res.json()["status"] == "healthy"
        mock_st.assert_not_called()
    assert emb_mod._embedding_service is None


def test_rag_upload_list_get_chunks_duplicate_and_ownership(rag_env):
    client: TestClient = rag_env["client"]
    user_a_id = rag_env["user_a_id"]
    user_b_id = rag_env["user_b_id"]
    active_user_id = rag_env["active_user_id"]

    pdf_bytes = _make_pdf("Python FastAPI microservices and SQLAlchemy 2.0 WAL mode.")
    docx_bytes = _make_docx("Behavioral Prep", "Use the STAR interview method for leadership stories.")
    txt_bytes = b"Docker and Kubernetes container orchestration cheat sheet."

    # 1. Upload PDF, DOCX, TXT for User A
    res_pdf = client.post(
        "/api/v1/rag/documents/upload",
        files={"file": ("backend_notes.pdf", pdf_bytes, "application/pdf")},
        data={"title": "Backend Notes"},
    )
    assert res_pdf.status_code == 201
    pdf_doc = res_pdf.json()["data"]
    assert pdf_doc["title"] == "Backend Notes"
    assert pdf_doc["file_name"] == "backend_notes.pdf"
    assert pdf_doc["file_hash"] == hashlib.sha256(pdf_bytes).hexdigest()
    assert pdf_doc["status"] == "ACTIVE"
    assert pdf_doc["total_chunks"] >= 1
    assert "file_path" not in pdf_doc

    res_docx = client.post(
        "/api/v1/rag/documents/upload",
        files={"file": ("interview.docx", docx_bytes, "application/octet-stream")},
    )
    assert res_docx.status_code == 201

    res_txt = client.post(
        "/api/v1/rag/documents/upload",
        files={"file": ("devops.txt", txt_bytes, "text/plain")},
    )
    assert res_txt.status_code == 201

    # 2. Duplicate SHA-256 rejected for User A (409 Conflict)
    dup_res = client.post(
        "/api/v1/rag/documents/upload",
        files={"file": ("backend_copy.pdf", pdf_bytes, "application/pdf")},
    )
    assert dup_res.status_code == 409

    # 3. List, Get, Chunks endpoints for User A
    list_res = client.get("/api/v1/rag/documents")
    assert list_res.status_code == 200
    assert len(list_res.json()["data"]) == 3

    doc_id = pdf_doc["id"]
    get_res = client.get(f"/api/v1/rag/documents/{doc_id}")
    assert get_res.status_code == 200
    assert get_res.json()["data"]["id"] == doc_id

    chunks_res = client.get(f"/api/v1/rag/documents/{doc_id}/chunks")
    assert chunks_res.status_code == 200
    chunks = chunks_res.json()["data"]
    assert len(chunks) >= 1
    assert chunks[0]["document_id"] == doc_id
    assert chunks[0]["page_number"] == 1
    assert chunks[0]["chunk_index"] == 0

    # 4. Switch to User B -> User A's docs are invisible (404 on get/chunks/delete/query), same PDF allowed
    active_user_id["value"] = user_b_id
    assert client.get("/api/v1/rag/documents").json()["data"] == []
    assert client.get(f"/api/v1/rag/documents/{doc_id}").status_code == 404
    assert client.get(f"/api/v1/rag/documents/{doc_id}/chunks").status_code == 404
    assert client.delete(f"/api/v1/rag/documents/{doc_id}").status_code == 404
    assert (
        client.post(
            "/api/v1/rag/query",
            json={"query": "Python FastAPI", "document_ids": [doc_id]},
        ).status_code
        == 404
    )

    # User B can upload the exact same PDF without hitting User A's duplicate check
    res_b = client.post(
        "/api/v1/rag/documents/upload",
        files={"file": ("alice_copy.pdf", pdf_bytes, "application/pdf")},
    )
    assert res_b.status_code == 201
    assert res_b.json()["data"]["id"] != doc_id

    # Restore User A
    active_user_id["value"] = user_a_id


def test_rag_query_with_mocked_gemini_and_insufficient_context(rag_env):
    client: TestClient = rag_env["client"]

    # Query before any documents uploaded returns insufficient_context=True without calling Gemini
    with patch("backend.app.services.rag.llm.genai.Client") as mock_gemini:
        empty_query = client.post("/api/v1/rag/query", json={"query": "Explain FastAPI"})
    assert empty_query.status_code == 200
    assert empty_query.json()["data"]["insufficient_context"] is True
    assert empty_query.json()["data"]["citations"] == []
    mock_gemini.assert_not_called()

    # Upload a PDF
    pdf_bytes = _make_pdf("CareerIQ uses FastAPI and Python with SQLite WAL mode.")
    upload_res = client.post(
        "/api/v1/rag/documents/upload",
        files={"file": ("arch.pdf", pdf_bytes, "application/pdf")},
        data={"title": "CareerIQ Architecture"},
    )
    assert upload_res.status_code == 201
    doc_id = upload_res.json()["data"]["id"]

    # Query with mocked Gemini response
    mock_resp = MagicMock()
    mock_resp.text = "CareerIQ uses FastAPI and Python [Source 1]."
    mock_sdk = MagicMock()
    mock_sdk.models.generate_content.return_value = mock_resp

    with patch("backend.app.services.rag.llm.genai.Client", return_value=mock_sdk):
        q_res = client.post(
            "/api/v1/rag/query",
            json={"query": "Which backend framework does CareerIQ use?", "document_ids": [doc_id]},
        )

    assert q_res.status_code == 200
    data = q_res.json()["data"]
    assert data["insufficient_context"] is False
    assert "[Source 1]" in data["answer"]
    assert data["model_used"] == "gemini-3.8-flash"
    assert len(data["citations"]) == 1
    citation = data["citations"][0]
    assert citation["source_number"] == 1
    assert citation["document_id"] == doc_id
    assert citation["document_title"] == "CareerIQ Architecture"
    assert citation["file_name"] == "arch.pdf"
    assert citation["page_number"] == 1
    assert citation["chunk_index"] == 0


def test_rag_document_deletion_failure_and_retry(rag_env):
    client: TestClient = rag_env["client"]
    session_maker = rag_env["session_maker"]
    vector_store: ChromaVectorStore = rag_env["vector_store"]
    user_a_id = rag_env["user_a_id"]

    txt_bytes = b"Kubernetes deployment and service mesh study notes."
    upload_res = client.post(
        "/api/v1/rag/documents/upload",
        files={"file": ("k8s.txt", txt_bytes, "text/plain")},
    )
    assert upload_res.status_code == 201
    doc_id = upload_res.json()["data"]["id"]

    # Simulate transient ChromaDB failure during DELETE
    with patch.object(vector_store, "delete_document_vectors", side_effect=RuntimeError("Chroma lock")):
        fail_res = client.delete(f"/api/v1/rag/documents/{doc_id}")
    assert fail_res.status_code == 500

    # Verify SQLite kept DELETION_FAILED status + chunk chroma_ids + physical file intact for retry
    with session_maker() as db:
        doc_row = db.query(RAGDocument).filter(RAGDocument.id == doc_id).first()
        chunk_rows = db.query(RAGChunk).filter(RAGChunk.document_id == doc_id).all()
        assert doc_row is not None
        assert doc_row.status == "DELETION_FAILED"
        assert "ChromaDB" in (doc_row.error_message or "") or "Vector store" in (doc_row.error_message or "")
        assert len(chunk_rows) == 1
        assert Path(doc_row.file_path).exists()
        saved_file_path = Path(doc_row.file_path)

    # Retry deletion succeeds and cleans ChromaDB, disk file, and SQLite rows
    retry_res = client.post(f"/api/v1/rag/documents/{doc_id}/retry-delete")
    assert retry_res.status_code == 200
    retry_data = retry_res.json()["data"]
    assert retry_data["status"] == "DELETED"
    assert retry_data["vectors_cleaned"] is True
    assert retry_data["file_cleaned"] is True
    assert retry_data["db_cleaned"] is True

    assert not saved_file_path.exists()
    with session_maker() as db:
        assert db.query(RAGDocument).filter(RAGDocument.id == doc_id).first() is None
        assert db.query(RAGChunk).filter(RAGChunk.document_id == doc_id).all() == []

    # Vectors in ChromaDB are gone
    assert vector_store.similarity_search(user_id=user_a_id, query_embedding=[0.1] * 16, top_k=5) == []

    # Same file can now be cleanly re-uploaded after deletion
    reupload_res = client.post(
        "/api/v1/rag/documents/upload",
        files={"file": ("k8s.txt", txt_bytes, "text/plain")},
    )
    assert reupload_res.status_code == 201


def test_rag_document_actions_followup_and_insufficient_context(rag_env):
    client: TestClient = rag_env["client"]

    # Upload PDF, DOCX, and TXT and verify action-specific prompts + citations + insufficient context
    pdf_bytes = _make_pdf("Python FastAPI uses Pydantic schemas and SQLite WAL for persistence.")
    res_upload = client.post(
        "/api/v1/rag/documents/upload",
        files={"file": ("fastapi_guide.pdf", pdf_bytes, "application/pdf")},
        data={"title": "FastAPI Guide"},
    )
    assert res_upload.status_code == 201
    doc_id = res_upload.json()["data"]["id"]

    mock_resp = MagicMock()
    mock_resp.text = "Grounded response [Source 1]."
    mock_sdk = MagicMock()
    mock_sdk.models.generate_content.return_value = mock_resp

    actions_to_test = [
        ("summarize", "Summarize this document clearly."),
        ("explain", "Explain difficult concepts in this document."),
        ("important_points", "Extract important points."),
        ("study_notes", "Generate study notes."),
        ("practice_questions", "Generate practice questions."),
        ("key_info", "Extract key information."),
    ]

    with patch("backend.app.services.rag.llm.genai.Client", return_value=mock_sdk):
        for action_name, prompt in actions_to_test:
            res = client.post(
                "/api/v1/rag/query",
                json={"query": prompt, "action": action_name, "document_ids": [doc_id]},
            )
            assert res.status_code == 200
            payload = res.json()["data"]
            assert payload["insufficient_context"] is False
            assert len(payload["citations"]) >= 1
            assert payload["citations"][0]["document_id"] == doc_id
            assert payload["citations"][0]["page_number"] == 1

        # Follow-up conversational Q&A with history
        followup_res = client.post(
            "/api/v1/rag/query",
            json={
                "query": "Which Python persistence mode was mentioned?",
                "action": "qa",
                "document_ids": [doc_id],
                "history": [
                    {"role": "user", "content": "Summarize this document clearly."},
                    {"role": "assistant", "content": "It covers Python FastAPI [Source 1]."},
                ],
            },
        )
        assert followup_res.status_code == 200
        assert followup_res.json()["data"]["insufficient_context"] is False
        last_prompt = mock_sdk.models.generate_content.call_args.kwargs["contents"]
        assert "RECENT CONVERSATION CONTEXT" in last_prompt
        assert "It covers Python FastAPI" in last_prompt

    # Unrelated Q&A query with orthogonal similarity < MIN_RELEVANT_SIMILARITY triggers insufficient_context=True without calling Gemini
    with patch("backend.app.services.rag.llm.genai.Client") as mock_unused:
        off_topic = client.post(
            "/api/v1/rag/query",
            json={
                "query": "What is the boiling point of liquid nitrogen?",
                "action": "qa",
                "document_ids": [doc_id],
            },
        )
    assert off_topic.status_code == 200
    assert off_topic.json()["data"]["insufficient_context"] is True
    assert off_topic.json()["data"]["citations"] == []
    mock_unused.assert_not_called()
    del_res = client.delete(f"/api/v1/rag/documents/{doc_id}")
    assert del_res.status_code == 200
    assert del_res.json()["data"]["status"] == "DELETED"

    # After deleting all docs, query returns insufficient_context=True without calling Gemini
    with patch("backend.app.services.rag.llm.genai.Client") as mock_unused2:
        no_docs = client.post("/api/v1/rag/query", json={"query": "Anything?"})
    assert no_docs.status_code == 200
    assert no_docs.json()["data"]["insufficient_context"] is True
    assert no_docs.json()["data"]["citations"] == []
    mock_unused2.assert_not_called()
