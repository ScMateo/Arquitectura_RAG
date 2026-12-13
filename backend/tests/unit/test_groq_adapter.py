"""Unit tests for GroqAdapter (no network calls, fake client)."""

from types import SimpleNamespace

import pytest
from app.core.exceptions import LLMQuotaError, LLMUnavailableError
from app.domain.value_objects.query_type import QueryType
from app.infrastructure.llm.groq_adapter import GroqAdapter


class _Completions:
    """Doble del recurso chat.completions.create."""

    def __init__(self, responses: list[object]) -> None:
        self._responses = iter(responses)
        self.calls: list[dict[str, object]] = []

    def create(self, **kwargs: object) -> object:
        self.calls.append(kwargs)
        return next(self._responses)


class _Client:
    def __init__(self, completions: _Completions) -> None:
        self.chat = SimpleNamespace(completions=completions)


def _response(content: str | None) -> object:
    message = SimpleNamespace(content=content)
    return SimpleNamespace(choices=[SimpleNamespace(message=message)])


class _ProviderError(Exception):
    """Error con el atributo ``status_code`` que expone el SDK de Groq."""

    def __init__(self, status_code: int) -> None:
        super().__init__(f"status {status_code}")
        self.status_code = status_code


def _chunk(content: str | None) -> object:
    delta = SimpleNamespace(content=content)
    return SimpleNamespace(choices=[SimpleNamespace(delta=delta)])


def _adapter(completions: _Completions) -> GroqAdapter:
    return GroqAdapter(api_key="test", client=_Client(completions))


def test_analyze_query_parses_multiple_researchers() -> None:
    completions = _Completions(
        [_response('{"type": "specific", "researcher_names": ["Ana", "Luis"]}')]
    )
    adapter = _adapter(completions)

    analysis = adapter.analyze_query("quien tiene mas articulos, Ana o Luis")

    assert analysis.query_type is QueryType.SPECIFIC
    assert analysis.researcher_names == ("Ana", "Luis")
    assert completions.calls[0]["response_format"] == {"type": "json_object"}


def test_analyze_query_returns_general_without_names() -> None:
    completions = _Completions([_response('{"type": "general"}')])

    analysis = _adapter(completions).analyze_query("investigadores en IA")

    assert analysis.query_type is QueryType.GENERAL
    assert analysis.researcher_names == ()


def test_analyze_query_raises_on_empty_content() -> None:
    adapter = _adapter(_Completions([_response(None)]))

    with pytest.raises(ValueError, match="análisis estructurado"):
        adapter.analyze_query("q")


def test_generate_returns_content() -> None:
    completions = _Completions([_response("respuesta")])
    adapter = _adapter(completions)

    assert adapter.generate("prompt").text == "respuesta"
    assert completions.calls[0]["model"] == "openai/gpt-oss-120b"
    assert completions.calls[0]["max_tokens"] == 2200
    assert completions.calls[0]["reasoning_effort"] == "low"


def test_generate_omits_reasoning_effort_for_non_reasoning_models() -> None:
    completions = _Completions([_response("respuesta")])
    adapter = GroqAdapter(
        api_key="test", model="llama-3.3-70b-versatile", client=_Client(completions)
    )

    adapter.generate("prompt")

    assert "reasoning_effort" not in completions.calls[0]


def test_generate_uses_configured_output_limit() -> None:
    completions = _Completions([_response("respuesta")])
    adapter = GroqAdapter(
        api_key="test", client=_Client(completions), max_output_tokens=700
    )

    adapter.generate("prompt")

    assert completions.calls[0]["max_tokens"] == 700


def test_generate_raises_on_empty_content() -> None:
    adapter = _adapter(_Completions([_response(None)]))

    with pytest.raises(RuntimeError, match="no devolvió respuesta"):
        adapter.generate("prompt")


def test_stream_concatenates_deltas_and_skips_empty() -> None:
    completions = _Completions([iter([_chunk("Hola"), _chunk(None), _chunk(" mundo")])])
    adapter = _adapter(completions)

    stream = adapter.stream("prompt")
    assert "".join(stream) == "Hola mundo"
    assert completions.calls[0]["stream"] is True


def test_generate_records_token_usage() -> None:
    message = SimpleNamespace(content="ok")
    usage = SimpleNamespace(prompt_tokens=10, completion_tokens=5)
    response = SimpleNamespace(choices=[SimpleNamespace(message=message)], usage=usage)
    adapter = _adapter(_Completions([response]))

    response = adapter.generate("prompt")
    assert response.text == "ok"
    assert response.usage.prompt_tokens == 10
    assert response.usage.completion_tokens == 5


def test_stream_records_token_usage_from_final_chunk() -> None:
    usage = SimpleNamespace(prompt_tokens=7, completion_tokens=3)
    final_chunk = SimpleNamespace(choices=[], usage=usage)
    adapter = _adapter(_Completions([iter([_chunk("Hola"), final_chunk])]))

    stream = adapter.stream("prompt")
    assert "".join(stream) == "Hola"
    assert stream.usage.prompt_tokens == 7
    assert stream.usage.completion_tokens == 3


def test_stream_usage_defaults_to_zero_without_metadata() -> None:
    completions = _Completions([iter([_chunk("Hola")])])
    stream = _adapter(completions).stream("prompt")

    assert "".join(stream) == "Hola"
    assert stream.usage.total_tokens == 0


def test_is_retryable_for_transient_errors() -> None:
    assert GroqAdapter._is_retryable(Exception("503 Service Unavailable"))
    assert GroqAdapter._is_retryable(Exception("429 rate limit reached"))
    assert GroqAdapter._is_retryable(Exception("Connection error."))
    assert GroqAdapter._is_retryable(Exception("Request timed out"))


def test_is_retryable_by_status_code() -> None:
    assert GroqAdapter._is_retryable(SimpleNamespace(status_code=503))  # type: ignore[arg-type]
    assert not GroqAdapter._is_retryable(SimpleNamespace(status_code=400))  # type: ignore[arg-type]


def test_is_retryable_for_permanent_errors() -> None:
    assert not GroqAdapter._is_retryable(Exception("400 Bad Request"))
    assert not GroqAdapter._is_retryable(Exception("invalid api key"))


def test_retry_recovers_from_transient_error() -> None:
    adapter = GroqAdapter(api_key="test", client=_Client(_Completions([])))
    calls = {"n": 0}

    def operation() -> str:
        calls["n"] += 1
        if calls["n"] < 2:
            raise RuntimeError("503 Service Unavailable")
        return "ok"

    assert adapter._retry(operation, base_wait=0.0) == "ok"
    assert calls["n"] == 2


def test_retry_honors_retry_after_header() -> None:
    adapter = GroqAdapter(api_key="test", client=_Client(_Completions([])))
    calls = {"n": 0}
    waits: list[float] = []

    def operation() -> str:
        calls["n"] += 1
        if calls["n"] < 2:
            error = RuntimeError("429 rate limit reached")
            error.response = SimpleNamespace(headers={"retry-after": "7"})  # type: ignore[attr-defined]
            raise error
        return "ok"

    assert adapter._retry(operation, base_wait=0.0, sleep=waits.append) == "ok"
    assert waits == [7.0]


def test_retry_waits_a_minute_window_for_quota_without_retry_after() -> None:
    adapter = GroqAdapter(api_key="test", client=_Client(_Completions([])))
    calls = {"n": 0}
    waits: list[float] = []

    def operation() -> str:
        calls["n"] += 1
        if calls["n"] < 2:
            raise _ProviderError(429)
        return "ok"

    assert adapter._retry(operation, base_wait=2.0, sleep=waits.append) == "ok"
    assert waits == [12.0]


def test_retry_after_ignores_invalid_header() -> None:
    error = RuntimeError("429")
    error.response = SimpleNamespace(headers={"retry-after": "soon"})  # type: ignore[attr-defined]

    assert GroqAdapter._retry_after(error) is None


def test_retry_raises_on_permanent_error() -> None:
    adapter = GroqAdapter(api_key="test", client=_Client(_Completions([])))

    def operation() -> str:
        raise RuntimeError("400 Bad Request")

    with pytest.raises(RuntimeError, match="400"):
        adapter._retry(operation, base_wait=0.0)


def test_retry_translates_request_too_large_into_quota_error() -> None:
    adapter = GroqAdapter(api_key="test", client=_Client(_Completions([])))

    def operation() -> str:
        raise _ProviderError(413)

    with pytest.raises(LLMQuotaError):
        adapter._retry(operation, base_wait=0.0)


def test_retry_translates_exhausted_rate_limit_into_quota_error() -> None:
    adapter = GroqAdapter(api_key="test", client=_Client(_Completions([])))

    def operation() -> str:
        raise _ProviderError(429)

    with pytest.raises(LLMQuotaError):
        adapter._retry(operation, base_wait=0.0, max_attempts=1)


def test_retry_does_not_retry_the_daily_quota() -> None:
    adapter = GroqAdapter(api_key="test", client=_Client(_Completions([])))
    calls = {"n": 0}

    def operation() -> str:
        calls["n"] += 1
        error = RuntimeError("429 rate limit reached on tokens per day (TPD)")
        error.status_code = 429  # type: ignore[attr-defined]
        raise error

    with pytest.raises(LLMQuotaError) as info:
        adapter._retry(operation, base_wait=0.0)

    assert calls["n"] == 1
    assert info.value.daily_limit is True


def test_retry_translates_server_error_into_unavailable_error() -> None:
    adapter = GroqAdapter(api_key="test", client=_Client(_Completions([])))

    def operation() -> str:
        raise _ProviderError(503)

    with pytest.raises(LLMUnavailableError):
        adapter._retry(operation, base_wait=0.0, max_attempts=1)
