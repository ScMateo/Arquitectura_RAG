"""Gemini adapter (implements ILLMProvider).

Uses the google-genai client with a pinned model version. Includes structured
output for query analysis and retry with exponential backoff (METODOS_OPTIMIZACION.md).
"""

import time
from collections.abc import Callable, Iterator
from typing import Any, Literal

from google import genai
from google.genai import types
from pydantic import BaseModel, Field

from ...core.exceptions import LLMQuotaError, LLMUnavailableError
from ...domain.value_objects.llm_response import (
    LLMResponse,
    LLMStream,
    stream_from_factory,
)
from ...domain.value_objects.query_analysis import QueryAnalysis
from ...domain.value_objects.query_type import QueryType
from ...domain.value_objects.token_usage import TokenUsage


class _QueryAnalysisSchema(BaseModel):
    """Esquema de salida estructurada para el análisis de consultas."""

    type: Literal["specific", "general"]
    researcher_names: list[str] = Field(default_factory=list)


class GeminiAdapter:
    """Accede al modelo Gemini para analizar y generar respuestas."""

    def __init__(
        self,
        api_key: str,
        model: str = "gemini-3.8-flash",
        timeout_ms: int = 60000,
        analysis_temperature: float = 0.0,
        generation_temperature: float = 0.5,
        max_output_tokens: int = 1800,
    ) -> None:
        self._client = genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(timeout=timeout_ms),
        )
        self._model = model
        self._analysis_temperature = analysis_temperature
        self._generation_temperature = generation_temperature
        self._max_output_tokens = max_output_tokens

    def analyze_query(self, query: str) -> QueryAnalysis:
        prompt = (
            "Analiza la siguiente consulta sobre hojas de vida CvLAC.\n"
            "Determina el tipo: 'specific' si menciona a uno o más "
            "investigadores por su nombre, o 'general' si es una consulta "
            "temática.\n"
            "Si el tipo es 'specific', lista en researcher_names los nombres "
            "de todos los investigadores mencionados.\n\n"
            f"Consulta: {query}"
        )

        def request_analysis() -> str:
            response = self._client.models.generate_content(
                model=self._model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=_QueryAnalysisSchema,
                    temperature=self._analysis_temperature,
                ),
            )
            if response.text is None:
                raise ValueError("El modelo no devolvió un análisis estructurado.")
            return response.text

        raw = self._retry(request_analysis)
        result = _QueryAnalysisSchema.model_validate_json(raw)
        return QueryAnalysis(
            query_type=QueryType(result.type),
            researcher_names=tuple(result.researcher_names),
        )

    def generate(self, prompt: str) -> LLMResponse:
        usage = TokenUsage()

        def request_generation() -> str:
            nonlocal usage
            response = self._client.models.generate_content(
                model=self._model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    temperature=self._generation_temperature,
                    max_output_tokens=self._max_output_tokens,
                ),
            )
            recorded = self._usage_from(getattr(response, "usage_metadata", None))
            if recorded is not None:
                usage = recorded
            if response.text is None:
                raise RuntimeError("El modelo no devolvió respuesta.")
            return response.text

        return LLMResponse(text=self._retry(request_generation), usage=usage)

    def stream(self, prompt: str) -> LLMStream:
        def deltas(handle: LLMStream) -> Iterator[str]:
            usage = TokenUsage()
            for chunk in self._client.models.generate_content_stream(
                model=self._model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    temperature=self._generation_temperature,
                    max_output_tokens=self._max_output_tokens,
                ),
            ):
                recorded = self._usage_from(getattr(chunk, "usage_metadata", None))
                if recorded is not None:
                    usage = recorded
                if chunk.text:
                    yield chunk.text
            handle.usage = usage

        return stream_from_factory(deltas)

    @staticmethod
    def _usage_from(usage_metadata: Any) -> TokenUsage | None:
        """Convierte `usage_metadata` de Gemini en un ``TokenUsage``."""
        if usage_metadata is None:
            return None
        return TokenUsage(
            prompt_tokens=int(getattr(usage_metadata, "prompt_token_count", 0) or 0),
            completion_tokens=int(
                getattr(usage_metadata, "candidates_token_count", 0) or 0
            ),
        )

    def _retry(
        self,
        operation: Callable[[], str],
        max_attempts: int = 3,
        base_wait: float = 2.0,
    ) -> str:
        """Ejecuta una operación con reintentos ante errores transitorios."""
        wait = base_wait
        for attempt in range(max_attempts):
            try:
                return operation()
            except Exception as exc:
                if not self._is_retryable(exc) or attempt == max_attempts - 1:
                    translated = self._translate_error(exc)
                    if translated is exc:
                        raise
                    raise translated from exc
                time.sleep(wait)
                wait *= 2
        raise RuntimeError("No se obtuvo respuesta del modelo.")

    @staticmethod
    def _translate_error(exc: Exception) -> Exception:
        """Convierte errores del SDK en errores de dominio con estado HTTP."""
        code = getattr(exc, "code", None)
        message = str(exc).lower()
        if (
            code == 429
            or "429" in message
            or "resource_exhausted" in message
            or "quota" in message
        ):
            return LLMQuotaError(str(exc))
        if code == 503 or "503" in message or "unavailable" in message:
            return LLMUnavailableError(str(exc))
        return exc

    @staticmethod
    def _is_retryable(exc: Exception) -> bool:
        message = str(exc).lower()
        transient = ("503", "429", "unavailable", "timeout", "timed out", "deadline")
        return any(token in message for token in transient)
