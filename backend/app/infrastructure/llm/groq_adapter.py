"""Groq adapter (implements ILLMProvider).

Uses the official Groq SDK over its OpenAI-compatible chat completions API.
Structured output is requested in JSON mode and validated with Pydantic, so the
adapter works with any Groq-hosted model (gpt-oss, qwen, ...). Retries with
exponential backoff are applied to transient errors, mirroring the Gemini
adapter (METODOS_OPTIMIZACION.md).
"""

from __future__ import annotations

import time
from collections.abc import Callable, Iterator
from typing import Any, Literal, TypeVar

from groq import Groq
from pydantic import BaseModel, Field

from ...core.exceptions import LLMQuotaError, LLMUnavailableError
from ...domain.value_objects.query_analysis import QueryAnalysis
from ...domain.value_objects.query_type import QueryType
from ...domain.value_objects.token_usage import TokenUsage

_T = TypeVar("_T")

_ANALYSIS_PROMPT = """Analiza la siguiente consulta sobre hojas de vida CvLAC.
Determina el tipo: "specific" si menciona a uno o más investigadores por su
nombre, o "general" si es una consulta temática.
Responde EXCLUSIVAMENTE un objeto JSON con estas claves:
- "type": "specific" o "general".
- "researcher_names": lista con los nombres de todos los investigadores
  mencionados (lista vacía si el tipo es "general").

Consulta: {query}"""


class _QueryAnalysisSchema(BaseModel):
    """Esquema de salida estructurada para el análisis de consultas."""

    type: Literal["specific", "general"]
    researcher_names: list[str] = Field(default_factory=list)


class GroqAdapter:
    """Accede a un modelo servido por Groq para analizar y generar respuestas."""

    def __init__(
        self,
        api_key: str,
        model: str = "openai/gpt-oss-120b",
        timeout_ms: int = 60000,
        analysis_temperature: float = 0.0,
        generation_temperature: float = 0.5,
        max_output_tokens: int = 2200,
        reasoning_effort: str = "low",
        client: Any | None = None,
    ) -> None:
        self._client = client if client is not None else Groq(
            api_key=api_key,
            timeout=timeout_ms / 1000,
            max_retries=0,
        )
        self._model = model
        self._analysis_temperature = analysis_temperature
        self._generation_temperature = generation_temperature
        self._max_output_tokens = max_output_tokens
        self._reasoning_effort = reasoning_effort
        self._last_usage = TokenUsage()

    def _generation_kwargs(self) -> dict[str, Any]:
        """Argumentos de generación; el esfuerzo de razonamiento solo aplica a gpt-oss.

        ``gpt-oss`` es un modelo de razonamiento: sin acotarlo, los tokens
        ocultos consumen el presupuesto de salida y truncan la respuesta.
        """
        kwargs: dict[str, Any] = {"max_tokens": self._max_output_tokens}
        if "gpt-oss" in self._model:
            kwargs["reasoning_effort"] = self._reasoning_effort
        return kwargs

    def analyze_query(self, query: str) -> QueryAnalysis:
        prompt = _ANALYSIS_PROMPT.format(query=query)

        def request_analysis() -> str:
            response = self._client.chat.completions.create(
                model=self._model,
                messages=[{"role": "user", "content": prompt}],
                response_format={"type": "json_object"},
                temperature=self._analysis_temperature,
            )
            content = response.choices[0].message.content
            if not content:
                raise ValueError("El modelo no devolvió un análisis estructurado.")
            return content

        raw = self._retry(request_analysis)
        result = _QueryAnalysisSchema.model_validate_json(raw)
        return QueryAnalysis(
            query_type=QueryType(result.type),
            researcher_names=tuple(result.researcher_names),
        )

    def generate(self, prompt: str) -> str:
        def request_generation() -> str:
            response = self._client.chat.completions.create(
                model=self._model,
                messages=[{"role": "user", "content": prompt}],
                temperature=self._generation_temperature,
                **self._generation_kwargs(),
            )
            self._record_usage(getattr(response, "usage", None))
            content = response.choices[0].message.content
            if not content:
                raise RuntimeError("El modelo no devolvió respuesta.")
            return content

        return self._retry(request_generation)

    def stream(self, prompt: str) -> Iterator[str]:
        response = self._retry(lambda: self._open_stream(prompt))
        for chunk in response:
            self._record_usage(getattr(chunk, "usage", None))
            if not chunk.choices:
                continue
            delta = chunk.choices[0].delta.content
            if delta:
                yield delta

    def usage(self) -> TokenUsage:
        """Consumo de tokens de la última llamada de generación."""
        return self._last_usage

    def _record_usage(self, usage: Any) -> None:
        """Actualiza el contador de tokens a partir del objeto `usage` de Groq."""
        if usage is None:
            return
        self._last_usage = TokenUsage(
            prompt_tokens=int(getattr(usage, "prompt_tokens", 0) or 0),
            completion_tokens=int(getattr(usage, "completion_tokens", 0) or 0),
        )

    def _open_stream(self, prompt: str) -> Any:
        return self._client.chat.completions.create(
            model=self._model,
            messages=[{"role": "user", "content": prompt}],
            temperature=self._generation_temperature,
            stream=True,
            extra_body={"stream_options": {"include_usage": True}},
            **self._generation_kwargs(),
        )

    def _retry(
        self,
        operation: Callable[[], _T],
        max_attempts: int = 4,
        base_wait: float = 2.0,
        sleep: Callable[[float], None] = time.sleep,
    ) -> _T:
        """Ejecuta una operación con reintentos ante errores transitorios.

        Si el proveedor informa ``Retry-After``, se respeta ese valor en lugar
        del retroceso exponencial (útil para los límites por minuto de Groq).
        """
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
                delay = self._retry_after(exc)
                if delay is None:
                    delay = wait
                    wait *= 2
                sleep(delay)
        raise RuntimeError("No se obtuvo respuesta del modelo.")

    @staticmethod
    def _translate_error(exc: Exception) -> Exception:
        """Convierte errores del SDK en errores de dominio con estado HTTP.

        Groq responde 413 cuando la petición supera el límite de tokens por
        minuto (no solo cuando el cuerpo es demasiado grande); se trata igual
        que un 429 para que la API devuelva una cuota agotada y no un 500.
        """
        status = getattr(exc, "status_code", None)
        if status in {413, 429}:
            return LLMQuotaError(str(exc), retry_after=GroqAdapter._retry_after(exc))
        if isinstance(status, int) and 500 <= status < 600:
            return LLMUnavailableError(str(exc))
        return exc

    @staticmethod
    def _retry_after(exc: Exception) -> float | None:
        """Lee el header ``Retry-After`` de la respuesta del proveedor."""
        response = getattr(exc, "response", None)
        headers = getattr(response, "headers", None)
        if headers is None:
            return None
        raw = headers.get("retry-after")
        if raw is None:
            return None
        try:
            return max(float(raw), 0.0)
        except (TypeError, ValueError):
            return None

    @staticmethod
    def _is_retryable(exc: Exception) -> bool:
        status = getattr(exc, "status_code", None)
        if status in {408, 409, 429, 500, 502, 503, 504}:
            return True
        message = str(exc).lower()
        transient = (
            "429",
            "500",
            "502",
            "503",
            "504",
            "rate limit",
            "unavailable",
            "timeout",
            "timed out",
            "deadline",
            "connection error",
        )
        return any(token in message for token in transient)
