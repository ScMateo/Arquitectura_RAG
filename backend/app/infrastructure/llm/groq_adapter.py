"""Groq adapter (implements ILLMProvider).

Uses the official Groq SDK over its OpenAI-compatible chat completions API.
Structured output is requested in JSON mode and validated with Pydantic, so the
adapter works with any Groq-hosted model (gpt-oss, qwen, ...). Retries with
exponential backoff are applied to transient errors, mirroring the Gemini
adapter (METODOS_OPTIMIZACION.md).
"""

from __future__ import annotations

import logging
import re
import threading
import time
from collections.abc import Callable, Iterator, Sequence
from typing import Any, Literal, TypeVar

from groq import Groq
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

logger = logging.getLogger(__name__)

_T = TypeVar("_T")

# Espera mínima ante un 429 por cupo cuando el proveedor no envía
# ``Retry-After``: la ventana por minuto tarda hasta 60 s en renovarse.
_QUOTA_FALLBACK_WAIT = 12.0

# Bloqueo de una clave cuando se agota su cupo diario. Groq suele indicar en el
# mensaje cuándo se libera ("try again in 5m34.8s"); si no, se reintenta a los
# 15 minutos. Es un tope, no una espera activa: mientras tanto se usa otra clave.
_DEFAULT_DAILY_BLOCK = 900.0
_MAX_DAILY_BLOCK = 3600.0
_RETRY_HINT = re.compile(r"try again in (?:(\d+)m)?([\d.]+)s")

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
        fallback_api_keys: Sequence[str] = (),
        clock: Callable[[], float] | None = None,
        key_strategy: str = "failover",
    ) -> None:
        if client is not None:
            # Hook de pruebas: un único cliente ya construido.
            self._clients = [client]
        else:
            keys = [api_key, *(key for key in fallback_api_keys if key and key != api_key)]
            self._clients = [
                Groq(api_key=key, timeout=timeout_ms / 1000, max_retries=0)
                for key in keys
            ]
        self._active = 0
        self._client = self._clients[0]
        # "failover" (por defecto): usa la principal hasta agotarla.
        # "balance": reparte las peticiones entre las claves disponibles, lo
        # que suma sus límites por minuto a costa de repartir el cupo diario.
        self._key_strategy = key_strategy if key_strategy in {"failover", "balance"} else "failover"
        self._rotation = 0
        # Cada clave se bloquea al agotar su cupo diario y se reintenta cuando
        # vence el bloqueo; así una segunda clave mantiene el servicio activo.
        self._blocked_until = [0.0] * len(self._clients)
        self._clock = clock or time.monotonic
        self._lock = threading.Lock()
        self._model = model
        self._analysis_temperature = analysis_temperature
        self._generation_temperature = generation_temperature
        self._max_output_tokens = max_output_tokens
        self._reasoning_effort = reasoning_effort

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

        def request_analysis(client: Any) -> str:
            response = client.chat.completions.create(
                model=self._model,
                messages=[{"role": "user", "content": prompt}],
                response_format={"type": "json_object"},
                temperature=self._analysis_temperature,
            )
            content = response.choices[0].message.content
            if not content:
                raise ValueError("El modelo no devolvió un análisis estructurado.")
            return content

        raw = self._retry_with_client(request_analysis)
        result = _QueryAnalysisSchema.model_validate_json(raw)
        return QueryAnalysis(
            query_type=QueryType(result.type),
            researcher_names=tuple(result.researcher_names),
        )

    def generate(self, prompt: str) -> LLMResponse:
        usage = TokenUsage()

        def request_generation(client: Any) -> str:
            nonlocal usage
            response = client.chat.completions.create(
                model=self._model,
                messages=[{"role": "user", "content": prompt}],
                temperature=self._generation_temperature,
                **self._generation_kwargs(),
            )
            recorded = self._usage_from(getattr(response, "usage", None))
            if recorded is not None:
                usage = recorded
            content = response.choices[0].message.content
            if not content:
                raise RuntimeError("El modelo no devolvió respuesta.")
            return content

        return LLMResponse(
            text=self._retry_with_client(request_generation), usage=usage
        )

    def stream(self, prompt: str) -> LLMStream:
        def deltas(handle: LLMStream) -> Iterator[str]:
            usage = TokenUsage()
            response = self._retry_with_client(
                lambda client: self._open_stream(prompt, client)
            )
            for chunk in response:
                recorded = self._usage_from(getattr(chunk, "usage", None))
                if recorded is not None:
                    usage = recorded
                if not chunk.choices:
                    continue
                delta = chunk.choices[0].delta.content
                if delta:
                    yield delta
            handle.usage = usage

        return stream_from_factory(deltas)

    @staticmethod
    def _usage_from(usage: Any) -> TokenUsage | None:
        """Convierte el objeto `usage` de Groq en un ``TokenUsage``."""
        if usage is None:
            return None
        return TokenUsage(
            prompt_tokens=int(getattr(usage, "prompt_tokens", 0) or 0),
            completion_tokens=int(getattr(usage, "completion_tokens", 0) or 0),
        )

    def _open_stream(self, prompt: str, client: Any) -> Any:
        return client.chat.completions.create(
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
        """Variante para operaciones sin cliente (pruebas y compatibilidad)."""
        return self._retry_with_client(
            lambda _client: operation(),
            max_attempts=max_attempts,
            base_wait=base_wait,
            sleep=sleep,
        )

    def _retry_with_client(
        self,
        operation: Callable[[Any], _T],
        max_attempts: int = 4,
        base_wait: float = 2.0,
        sleep: Callable[[float], None] = time.sleep,
    ) -> _T:
        """Ejecuta una operación con reintentos y relevo de claves.

        El cliente se captura en una variable local antes de la llamada. Así
        otra petición concurrente no puede cambiar la clave que esta operación
        está usando, y el bloqueo por cupo se atribuye a la clave correcta.

        Si el proveedor informa ``Retry-After``, se respeta ese valor en lugar
        del retroceso exponencial (útil para los límites por minuto de Groq).
        Si una clave agota su cupo diario, se marca como bloqueada y la
        operación se reintenta con la siguiente clave sin consumir intentos.
        """
        attempts = 0
        wait = base_wait
        while attempts < max_attempts:
            attempts += 1
            active, client = self._refresh_active_key()
            try:
                return operation(client)
            except Exception as exc:
                daily = self._is_daily_quota(exc)
                if daily and self._rotate_after_daily_quota(active, exc):
                    attempts -= 1
                    continue
                if daily or not self._is_retryable(exc) or attempts >= max_attempts:
                    translated = self._translate_error(exc)
                    if translated is exc:
                        raise
                    raise translated from exc
                delay = self._retry_after(exc)
                if delay is None:
                    if self._is_quota(exc) and wait:
                        # Un 429 sin Retry-After suele ser el cupo por minuto:
                        # la ventana tarda hasta 60 s en renovarse. Se espera un
                        # valor fijo (no exponencial) para no bloquear la
                        # petición más de la cuenta.
                        delay = _QUOTA_FALLBACK_WAIT
                    else:
                        delay = wait
                        wait *= 2
                sleep(delay)
        raise RuntimeError("No se obtuvo respuesta del modelo.")

    def _refresh_active_key(self) -> tuple[int, Any]:
        """Selecciona una clave disponible y devuelve su índice y su cliente.

        En ``failover`` se prefiere siempre la primera (la principal) y solo se
        usa la alternativa cuando aquella está bloqueada. En ``balance`` se
        alternan las disponibles para sumar sus límites por minuto.
        """
        now = self._clock()
        with self._lock:
            available = [
                index
                for index, until in enumerate(self._blocked_until)
                if until <= now
            ]
            if not available:
                return self._active, self._clients[self._active]
            if self._key_strategy == "balance" and len(available) > 1:
                self._rotation = (self._rotation + 1) % len(available)
                index = available[self._rotation]
            else:
                index = available[0]
            self._active = index
            self._client = self._clients[index]
            return index, self._clients[index]

    def _rotate_after_daily_quota(self, index: int, exc: Exception) -> bool:
        """Bloquea la clave agotada y activa otra disponible.

        Args:
            index: Clave que produjo el error (no necesariamente la activa si
                otra petición ya rotó).
            exc: Error del proveedor, para leer cuándo se libera el cupo.

        Returns:
            True si hay otra clave disponible para reintentar la operación.
        """
        now = self._clock()
        block = self._block_seconds(exc)
        with self._lock:
            if self._blocked_until[index] <= now:
                self._blocked_until[index] = now + block
            for offset in range(1, len(self._clients) + 1):
                candidate = (index + offset) % len(self._clients)
                if self._blocked_until[candidate] <= now:
                    self._active = candidate
                    self._client = self._clients[candidate]
                    logger.warning(
                        "Cupo diario agotado en la clave %d/%d; se usa la clave %d",
                        index + 1,
                        len(self._clients),
                        candidate + 1,
                    )
                    return True
        return False

    @staticmethod
    def _block_seconds(exc: Exception) -> float:
        """Tiempo de bloqueo de una clave, según la pista del proveedor."""
        match = _RETRY_HINT.search(str(exc).lower())
        if match:
            minutes = float(match.group(1) or 0)
            seconds = float(match.group(2))
            return max(60.0, min(minutes * 60 + seconds, _MAX_DAILY_BLOCK))
        return _DEFAULT_DAILY_BLOCK

    def _earliest_recovery(self) -> float | None:
        """Segundos hasta que se libere la primera clave bloqueada."""
        now = self._clock()
        pending = [until - now for until in self._blocked_until if until > now]
        return min(pending) if pending else None

    def _translate_error(self, exc: Exception) -> Exception:
        """Convierte errores del SDK en errores de dominio con estado HTTP.

        Groq responde 413 cuando la petición supera el límite de tokens por
        minuto (no solo cuando el cuerpo es demasiado grande); se trata igual
        que un 429 para que la API devuelva una cuota agotada y no un 500.
        """
        status = getattr(exc, "status_code", None)
        if status in {413, 429}:
            daily = GroqAdapter._is_daily_quota(exc)
            retry_after = GroqAdapter._retry_after(exc)
            if daily and retry_after is None:
                retry_after = self._earliest_recovery()
            return LLMQuotaError(
                str(exc),
                retry_after=retry_after,
                daily_limit=daily,
            )
        if isinstance(status, int) and 500 <= status < 600:
            return LLMUnavailableError(str(exc))
        return exc

    @staticmethod
    def _is_daily_quota(exc: Exception) -> bool:
        """Detecta el límite diario para no reintentar en vano.

        Groq informa el cupo diario como ``tokens per day (TPD)``; un 429 por
        minuto sí conviene reintentarlo, pero el diario solo se renueva al día
        siguiente.
        """
        message = str(exc).lower()
        return any(
            token in message
            for token in ("per day", "daily", "tokens per day", "(tpd)")
        )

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

    @staticmethod
    def _is_quota(exc: Exception) -> bool:
        """Indica si el error es de cupo (429/413), no de red o servidor."""
        return getattr(exc, "status_code", None) in {413, 429}
