"""Lazy, thread-safe CPU embedding service using SentenceTransformers."""

from __future__ import annotations

import threading
from typing import Optional

from sentence_transformers import SentenceTransformer

from backend.app.core.config import settings
from backend.app.core.logging import logger


class EmbeddingService:
    """Manages lazy loading and batch CPU encoding for SentenceTransformer models."""

    def __init__(
        self,
        model_name: Optional[str] = None,
        device: Optional[str] = None,
    ) -> None:
        self.model_name = model_name or settings.EMBEDDING_MODEL_NAME
        self.device = device or settings.EMBEDDING_DEVICE
        self._model: Optional[SentenceTransformer] = None
        self._lock = threading.Lock()

    def _get_model(self) -> SentenceTransformer:
        if self._model is None:
            with self._lock:
                if self._model is None:
                    logger.info(
                        f"Loading SentenceTransformer model '{self.model_name}' on device '{self.device}'..."
                    )
                    self._model = SentenceTransformer(self.model_name, device=self.device)
                    logger.info("SentenceTransformer embedding model loaded successfully.")
        return self._model

    def embed_texts(self, texts: list[str], batch_size: int = 32) -> list[list[float]]:
        """Generates normalized embedding vectors for a batch of texts on CPU."""
        if not texts:
            return []
        model = self._get_model()
        vectors = model.encode(
            texts,
            batch_size=batch_size,
            convert_to_numpy=True,
            normalize_embeddings=True,
            show_progress_bar=False,
        )
        return vectors.tolist()

    def embed_query(self, query: str) -> list[float]:
        """Generates a normalized embedding vector for a single search query."""
        result = self.embed_texts([query], batch_size=1)
        return result[0]


_embedding_service: Optional[EmbeddingService] = None
_service_lock = threading.Lock()


def get_embedding_service() -> EmbeddingService:
    """Returns the global lazy-initialized EmbeddingService singleton."""
    global _embedding_service
    if _embedding_service is None:
        with _service_lock:
            if _embedding_service is None:
                _embedding_service = EmbeddingService()
    return _embedding_service
