"""Unit and integration tests for RAG extraction, chunking, CPU embeddings, ChromaDB, and Gemini client."""

from __future__ import annotations

import logging
from pathlib import Path
from unittest.mock import MagicMock, patch

import docx
import pymupdf
import pytest

from backend.app.core.config import settings
from backend.app.core.exceptions import CareerIQException
from backend.app.services.rag.chunking import DocumentChunkData, chunk_segments
from backend.app.services.rag.embeddings import EmbeddingService
from backend.app.services.rag.extractors import ExtractedSegment, extract_document_segments
from backend.app.services.rag.llm import GeminiRAGClient, GroundedContextItem
from backend.app.services.rag.vector_store import ChromaVectorStore


def test_pdf_extraction_preserves_page_numbers(tmp_path: Path):
    pdf_path = tmp_path / "sample.pdf"
    doc = pymupdf.open()
    p1 = doc.new_page()
    p1.insert_text((72, 72), "Page one: Distributed Systems Notes.")
    p2 = doc.new_page()
    p2.insert_text((72, 72), "Page two: Consistent Hashing Architecture.")
    doc.save(str(pdf_path))
    doc.close()

    segments = extract_document_segments(pdf_path, ".pdf")
    assert len(segments) == 2
    assert segments[0].page_number == 1
    assert "Distributed Systems" in segments[0].text
    assert segments[1].page_number == 2
    assert "Consistent Hashing" in segments[1].text


def test_docx_extraction_preserves_headings_and_tables(tmp_path: Path):
    docx_path = tmp_path / "notes.docx"
    document = docx.Document()
    document.add_heading("Backend Skills", level=1)
    document.add_paragraph("FastAPI, SQLAlchemy 2.0, and SQLite WAL mode.")
    table = document.add_table(rows=1, cols=2)
    table.cell(0, 0).text = "Skill"
    table.cell(0, 1).text = "Level"
    document.add_heading("RAG Pipeline", level=1)
    document.add_paragraph("ChromaDB and SentenceTransformers.")
    document.save(str(docx_path))

    segments = extract_document_segments(docx_path, ".docx")
    assert len(segments) == 2
    assert segments[0].section_name == "Backend Skills"
    assert "FastAPI" in segments[0].text
    assert "Skill | Level" in segments[0].text
    assert segments[1].section_name == "RAG Pipeline"
    assert "ChromaDB" in segments[1].text


def test_txt_extraction_and_blank_document_rejected(tmp_path: Path):
    txt_path = tmp_path / "guide.txt"
    txt_path.write_text("\ufeffInterview Preparation Guide\nSTAR Method.", encoding="utf-8")

    segments = extract_document_segments(txt_path, ".txt")
    assert len(segments) == 1
    assert segments[0].text.startswith("Interview Preparation Guide")

    blank_txt = tmp_path / "blank.txt"
    blank_txt.write_text("   \n\t  ", encoding="utf-8")
    with pytest.raises(CareerIQException) as exc:
        extract_document_segments(blank_txt, ".txt")
    assert exc.value.status_code == 422


def test_chunking_uses_config_defaults_and_preserves_metadata():
    assert settings.RAG_CHUNK_SIZE == 700
    assert settings.RAG_CHUNK_OVERLAP == 150

    long_paragraph = " ".join(f"Word{i}" for i in range(300))
    segments = [
        ExtractedSegment(text=long_paragraph, page_number=3, section_name="Algorithms"),
        ExtractedSegment(text="Short second page note.", page_number=4, section_name="Concurrency"),
    ]

    chunks = chunk_segments(segments, document_id=42, user_id=7)
    assert len(chunks) >= 3
    for idx, chunk in enumerate(chunks):
        assert chunk.document_id == 42
        assert chunk.user_id == 7
        assert chunk.chunk_index == idx
        assert len(chunk.content) <= 700
        assert chunk.chroma_id == f"u7_d42_c{idx}"

    assert chunks[0].page_number == 3
    assert chunks[0].section_name == "Algorithms"
    assert chunks[-1].page_number == 4
    assert chunks[-1].section_name == "Concurrency"


def test_embedding_service_lazy_init_and_cpu_batch_generation():
    service = EmbeddingService(
        model_name="sentence-transformers/all-MiniLM-L6-v2",
        device="cpu",
    )
    # Lazy init: model is not loaded on instantiation
    assert service._model is None

    vectors = service.embed_texts(
        ["Python FastAPI backend engineering", "React TypeScript frontend"],
        batch_size=2,
    )
    assert service._model is not None
    assert str(service._model.device).startswith("cpu")
    assert len(vectors) == 2
    assert len(vectors[0]) == 384
    assert len(vectors[1]) == 384

    query_vec = service.embed_query("FastAPI SQLAlchemy")
    assert len(query_vec) == 384
    assert service.embed_texts([]) == []


def test_chromadb_persistence_user_isolation_and_deletion(tmp_path: Path):
    chroma_dir = tmp_path / "chromadb"
    store = ChromaVectorStore(persist_dir=chroma_dir, collection_name="test_rag_col")

    u1_chunks = [
        DocumentChunkData(
            document_id=1,
            user_id=101,
            chunk_index=0,
            content="User 101 secret placement offer details at Acme Corp.",
            page_number=1,
            section_name="Offers",
            chroma_id="u101_d1_c0",
        )
    ]
    u2_chunks = [
        DocumentChunkData(
            document_id=2,
            user_id=202,
            chunk_index=0,
            content="User 202 systems design preparation notes.",
            page_number=2,
            section_name="Design",
            chroma_id="u202_d2_c0",
        )
    ]

    # Orthogonal unit-like dummy embeddings matching the two distinct dimensions
    emb_u1 = [[1.0] + [0.0] * 383]
    emb_u2 = [[0.0, 1.0] + [0.0] * 382]

    store.upsert_chunks(
        user_id=101,
        document_id=1,
        chunks=u1_chunks,
        embeddings=emb_u1,
        document_title="Acme Offer",
        file_name="acme.pdf",
    )
    store.upsert_chunks(
        user_id=202,
        document_id=2,
        chunks=u2_chunks,
        embeddings=emb_u2,
        document_title="Sys Design",
        file_name="design.txt",
    )

    # Re-open a fresh PersistentClient instance from the same path to verify disk persistence
    reloaded_store = ChromaVectorStore(persist_dir=chroma_dir, collection_name="test_rag_col")

    # User 202 querying with User 101's vector MUST NOT return User 101's chunk
    u2_results = reloaded_store.similarity_search(user_id=202, query_embedding=emb_u1[0], top_k=5)
    assert len(u2_results) == 1
    assert u2_results[0].user_id == 202
    assert u2_results[0].document_id == 2

    # User 101 querying returns only User 101's chunk with preserved metadata
    u1_results = reloaded_store.similarity_search(user_id=101, query_embedding=emb_u1[0], top_k=5)
    assert len(u1_results) == 1
    assert u1_results[0].document_id == 1
    assert u1_results[0].page_number == 1
    assert u1_results[0].section_name == "Offers"
    assert u1_results[0].chunk_index == 0

    # Delete User 101's vectors and confirm User 202's vectors remain intact
    reloaded_store.delete_document_vectors(user_id=101, document_id=1, chroma_ids=["u101_d1_c0"])
    assert reloaded_store.similarity_search(user_id=101, query_embedding=emb_u1[0], top_k=5) == []
    assert len(reloaded_store.similarity_search(user_id=202, query_embedding=emb_u2[0], top_k=5)) == 1


def test_gemini_client_mocked_grounded_answer_and_secret_safety(caplog):
    contexts = [
        GroundedContextItem(
            source_number=1,
            document_id=10,
            document_title="Placement Guide",
            file_name="guide.pdf",
            page_number=2,
            section_name=None,
            chunk_index=1,
            content="Candidate GPA cutoff is 7.5 and DSA round has 2 coding problems.",
            similarity_score=0.91,
        )
    ]

    # Missing API key fails cleanly with 503
    unconfigured = GeminiRAGClient(api_key="", model_name="gemini-3.8-flash", thinking_level="LOW")
    with pytest.raises(CareerIQException) as exc_missing:
        unconfigured.generate_grounded_answer("What is the GPA cutoff?", contexts)
    assert exc_missing.value.status_code == 503

    # Mocked successful Gemini generation
    secret_key = "AIzaSyMockedSecretKeyNeverLog12345"
    client = GeminiRAGClient(api_key=secret_key, model_name="gemini-3.8-flash", thinking_level="LOW")

    mock_response = MagicMock()
    mock_response.text = "The GPA cutoff is 7.5 [Source 1]."
    mock_sdk_instance = MagicMock()
    mock_sdk_instance.models.generate_content.return_value = mock_response

    with patch("backend.app.services.rag.llm.genai.Client", return_value=mock_sdk_instance) as mock_cls:
        answer = client.generate_grounded_answer("What is the GPA cutoff?", contexts)

    assert "[Source 1]" in answer
    mock_cls.assert_called_once_with(api_key=secret_key)
    call_kwargs = mock_sdk_instance.models.generate_content.call_args.kwargs
    assert call_kwargs["model"] == "gemini-3.8-flash"
    assert "[Source 1]" in call_kwargs["contents"]
    assert "Placement Guide" in call_kwargs["contents"]

    # Simulated Gemini API error does not expose API key in logs or exception detail
    mock_sdk_instance.models.generate_content.side_effect = RuntimeError(f"Auth failure for {secret_key}")
    with caplog.at_level(logging.ERROR):
        with patch("backend.app.services.rag.llm.genai.Client", return_value=mock_sdk_instance):
            with pytest.raises(CareerIQException) as exc_fail:
                client.generate_grounded_answer("What is the GPA cutoff?", contexts)
    assert exc_fail.value.status_code == 502
    assert secret_key not in exc_fail.value.detail
    assert all(secret_key not in rec.message for rec in caplog.records)


def test_gemini_client_transient_503_fallback():
    from google.genai import errors as genai_errors

    contexts = [
        GroundedContextItem(
            source_number=1,
            document_id=10,
            document_title="Guide",
            file_name="guide.txt",
            page_number=None,
            section_name=None,
            chunk_index=0,
            content="CareerIQ uses SQLite WAL mode.",
            similarity_score=0.95,
        )
    ]

    client = GeminiRAGClient(api_key="test-key", model_name="gemini-3.8-flash", thinking_level="LOW")
    mock_resp = MagicMock()
    mock_resp.text = "CareerIQ uses SQLite WAL mode [Source 1]."
    mock_sdk = MagicMock()
    mock_sdk.models.generate_content.side_effect = [
        genai_errors.ServerError(503, {"error": {"message": "high demand"}}, None),
        mock_resp,
    ]

    with patch("backend.app.services.rag.llm.genai.Client", return_value=mock_sdk):
        answer = client.generate_grounded_answer("What DB mode?", contexts)

    assert "[Source 1]" in answer
    assert client.last_model_used == "gemini-3.1-flash-lite"
    assert mock_sdk.models.generate_content.call_count == 2
