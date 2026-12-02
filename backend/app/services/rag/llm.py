"""Gemini API client wrapper for grounded RAG answer generation and document actions."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from google import genai
from google.genai import errors as genai_errors
from google.genai import types

from backend.app.core.config import settings
from backend.app.core.exceptions import CareerIQException
from backend.app.core.logging import logger

_PLACEHOLDER_KEYS = {"", "your_google_gemini_api_key_here", "changeme"}
_TRANSIENT_STATUS_CODES = {429, 503}
_FALLBACK_FLASH_MODEL = "gemini-3.1-flash-lite"

ACTION_INSTRUCTIONS: dict[str, str] = {
    "qa": (
        "Answer the user's question accurately and concisely using only the retrieved sources."
    ),
    "summarize": (
        "Provide a clear, structured summary of the document content covering its main purpose, "
        "key sections, and major conclusions using only the retrieved sources."
    ),
    "explain": (
        "Identify and explain the core or difficult concepts present in the retrieved sources "
        "in clear, step-by-step plain language with grounded examples from the text."
    ),
    "important_points": (
        "Extract the most important takeaways and critical points as concise bullet points "
        "grounded strictly in the retrieved sources."
    ),
    "study_notes": (
        "Generate well-organized study notes with clear headings, key definitions, principles, "
        "and bulleted details derived strictly from the retrieved sources."
    ),
    "practice_questions": (
        "Generate thoughtful practice questions based strictly on the retrieved sources, followed "
        "by concise grounded answers and [Source N] references for each answer."
    ),
    "key_info": (
        "Extract key structured information from the retrieved sources (important terms, facts, "
        "requirements, metrics, dates, entities, or action items) grouped clearly."
    ),
}


@dataclass(frozen=True)
class GroundedContextItem:
    """Single retrieved context block passed to Gemini with source numbering."""

    source_number: int
    document_id: int
    document_title: str
    file_name: str
    page_number: Optional[int]
    section_name: Optional[str]
    chunk_index: int
    content: str
    similarity_score: float


class GeminiRAGClient:
    """Generates grounded answers using the official google-genai SDK."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        model_name: Optional[str] = None,
        thinking_level: Optional[str] = None,
    ) -> None:
        self._api_key = (api_key if api_key is not None else settings.GEMINI_API_KEY).strip()
        self.model_name = model_name or settings.GEMINI_DEFAULT_MODEL
        self.thinking_level = (thinking_level or settings.GEMINI_THINKING_LEVEL).strip().upper()
        self.last_model_used: str = self.model_name

    def _ensure_configured(self) -> None:
        if self._api_key in _PLACEHOLDER_KEYS:
            raise CareerIQException(
                "Gemini API key is not configured. Set GEMINI_API_KEY in .env to enable AI answers.",
                status_code=503,
            )

    @staticmethod
    def _build_prompt(
        query: str,
        contexts: list[GroundedContextItem],
        action: str = "qa",
        history: Optional[list[tuple[str, str]]] = None,
    ) -> str:
        context_blocks: list[str] = []
        for item in contexts:
            location_parts = [f"Document: {item.document_title} ({item.file_name})"]
            if item.page_number is not None:
                location_parts.append(f"Page: {item.page_number}")
            if item.section_name:
                location_parts.append(f"Section: {item.section_name}")
            location_parts.append(f"Chunk: {item.chunk_index}")
            header = " | ".join(location_parts)
            context_blocks.append(f"[Source {item.source_number}] ({header})\n{item.content}")

        joined_context = "\n\n---\n\n".join(context_blocks)
        action_directive = ACTION_INSTRUCTIONS.get(action, ACTION_INSTRUCTIONS["qa"])

        history_section = ""
        if history:
            recent_turns = history[-6:]
            formatted_turns = "\n".join(
                f"{'User' if role == 'user' else 'Assistant'}: {content}"
                for role, content in recent_turns
            )
            history_section = f"\nRECENT CONVERSATION CONTEXT:\n{formatted_turns}\n"

        return (
            "You are CareerIQ's AI Document Intelligence assistant.\n"
            f"TASK INSTRUCTION: {action_directive}\n"
            "GROUNDING RULES:\n"
            "1. Use ONLY facts present in the RETRIEVED SOURCES below.\n"
            "2. Cite supporting facts inline using [Source N] matching the source numbers below.\n"
            "3. Never fabricate facts, numbers, dates, or external knowledge.\n"
            "4. If the retrieved sources do not contain enough information, state clearly that "
            "the uploaded document does not contain sufficient information.\n\n"
            f"RETRIEVED SOURCES:\n{joined_context}\n"
            f"{history_section}\n"
            f"USER REQUEST:\n{query}\n\n"
            "GROUNDED RESPONSE:"
        )

    def generate_grounded_answer(
        self,
        query: str,
        contexts: list[GroundedContextItem],
        action: str = "qa",
        history: Optional[list[tuple[str, str]]] = None,
    ) -> str:
        """Calls Gemini API to synthesize a citation-grounded response with 503/429 fallback."""
        self._ensure_configured()
        prompt = self._build_prompt(
            query=query,
            contexts=contexts,
            action=action,
            history=history,
        )

        candidate_models = list(
            dict.fromkeys(
                [
                    self.model_name,
                    settings.GEMINI_REASONING_MODEL,
                    _FALLBACK_FLASH_MODEL,
                ]
            )
        )

        try:
            client = genai.Client(api_key=self._api_key)
            config = types.GenerateContentConfig(
                temperature=0.2,
                thinking_config=types.ThinkingConfig(thinking_level=self.thinking_level),
            )

            last_transient_error: Optional[genai_errors.APIError] = None
            for idx, target_model in enumerate(candidate_models):
                try:
                    response = client.models.generate_content(
                        model=target_model,
                        contents=prompt,
                        config=config,
                    )
                    answer_text = (getattr(response, "text", None) or "").strip()
                    if not answer_text:
                        raise CareerIQException(
                            "Gemini API returned an empty response.",
                            status_code=502,
                        )
                    self.last_model_used = target_model
                    return answer_text
                except genai_errors.APIError as api_exc:
                    code = getattr(api_exc, "code", None)
                    if code in _TRANSIENT_STATUS_CODES and idx < len(candidate_models) - 1:
                        logger.warning(
                            f"Gemini model '{target_model}' returned HTTP {code}; retrying with fallback model."
                        )
                        last_transient_error = api_exc
                        continue
                    last_transient_error = api_exc
                    raise

            assert last_transient_error is not None
            raise last_transient_error
        except CareerIQException:
            raise
        except genai_errors.APIError as api_exc:
            code = getattr(api_exc, "code", None)
            logger.error(f"Gemini API generation failed (APIError code={code}).")
            if code == 503:
                detail = "Gemini API is temporarily overloaded (HTTP 503). Please try again shortly."
            elif code == 429:
                detail = "Gemini API rate limit reached (HTTP 429). Please try again shortly."
            elif code in {401, 403}:
                detail = "Gemini API authentication failed. Verify GEMINI_API_KEY configuration."
            else:
                detail = "AI answer generation failed while contacting Gemini API."
            raise CareerIQException(detail, status_code=502) from api_exc
        except Exception as exc:
            # Log exception type only; never log API keys or request credentials
            logger.error(f"Gemini API generation failed ({type(exc).__name__}).")
            raise CareerIQException(
                "AI answer generation failed while contacting Gemini API.",
                status_code=502,
            ) from exc
