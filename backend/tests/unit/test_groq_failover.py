"""Pruebas del relevo automático entre claves de Groq."""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from app.core.exceptions import LLMQuotaError
from app.infrastructure.llm.groq_adapter import GroqAdapter


class _Completions:
    def __init__(self, responses: list[object]) -> None:
        self._responses = iter(responses)
        self.calls: list[dict[str, object]] = []

    def create(self, **kwargs: object) -> object:
        self.calls.append(kwargs)
        response = next(self._responses)
        if isinstance(response, Exception):
            raise response
        return response


class _Client:
    def __init__(self, completions: _Completions) -> None:
        self.chat = SimpleNamespace(completions=completions)


class _DailyQuotaError(Exception):
    def __init__(self) -> None:
        super().__init__(
            "Rate limit reached on tokens per day (TPD): Limit 200000, Used 199000. "
            "Please try again in 2m30s."
        )
        self.status_code = 429


class _MinuteQuotaError(Exception):
    def __init__(self) -> None:
        super().__init__("Rate limit reached on tokens per minute (TPM): Limit 8000.")
        self.status_code = 429


def _response(content: str) -> object:
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=content))],
        usage=None,
    )


def _adapter_with_keys(
    primary: _Completions,
    secondary: _Completions,
    clock: list[float],
) -> GroqAdapter:
    adapter = GroqAdapter(api_key="test", client=_Client(primary))
    adapter._clients = [adapter._client, _Client(secondary)]
    adapter._blocked_until = [0.0, 0.0]
    adapter._clock = lambda: clock[0]
    return adapter


def test_daily_quota_switches_to_secondary_key() -> None:
    primary = _Completions([_DailyQuotaError()])
    secondary = _Completions([_response("respuesta")])
    clock = [1000.0]
    adapter = _adapter_with_keys(primary, secondary, clock)

    answer = adapter.generate("pregunta")

    assert answer.text == "respuesta"
    assert len(primary.calls) == 1
    assert len(secondary.calls) == 1
    assert adapter._active == 1


def test_after_switch_the_secondary_key_is_reused() -> None:
    primary = _Completions([_DailyQuotaError()])
    secondary = _Completions([_response("uno"), _response("dos")])
    clock = [1000.0]
    adapter = _adapter_with_keys(primary, secondary, clock)

    assert adapter.generate("pregunta").text == "uno"
    assert adapter.generate("otra").text == "dos"
    assert len(primary.calls) == 1
    assert len(secondary.calls) == 2


def test_daily_quota_returns_to_primary_after_block_expires() -> None:
    primary = _Completions([_DailyQuotaError(), _response("primaria")])
    secondary = _Completions([_response("secundaria")])
    clock = [1000.0]
    adapter = _adapter_with_keys(primary, secondary, clock)

    assert adapter.generate("uno").text == "secundaria"
    # El bloqueo se calculó desde el mensaje (2m30s = 150 s).
    clock[0] = 1000.0 + 151
    assert adapter.generate("dos").text == "primaria"
    assert len(primary.calls) == 2


def test_all_keys_exhausted_raises_daily_quota() -> None:
    primary = _Completions([_DailyQuotaError()])
    secondary = _Completions([_DailyQuotaError()])
    clock = [1000.0]
    adapter = _adapter_with_keys(primary, secondary, clock)

    with pytest.raises(LLMQuotaError) as info:
        adapter.generate("pregunta")

    assert info.value.daily_limit is True
    assert info.value.retry_after is not None
    assert 60 <= info.value.retry_after <= 240


def test_minute_quota_does_not_switch_keys() -> None:
    primary = _Completions([_MinuteQuotaError(), _response("ok")])
    secondary = _Completions([])
    clock = [1000.0]
    adapter = _adapter_with_keys(primary, secondary, clock)
    waits: list[float] = []

    answer = adapter._retry(
        lambda: adapter._client.chat.completions.create(mock=True),
        base_wait=2.0,
        sleep=waits.append,
    )

    assert answer is not None
    assert adapter._active == 0
    assert waits == [12.0]
    assert secondary.calls == []


def test_block_seconds_reads_provider_hint() -> None:
    error = _DailyQuotaError()
    assert GroqAdapter._block_seconds(error) == 150.0


def test_balance_strategy_alternates_between_keys() -> None:
    primary = _Completions([_response("uno"), _response("tres")])
    secondary = _Completions([_response("dos"), _response("cuatro")])
    adapter = _adapter_with_keys(primary, secondary, [1000.0])
    adapter._key_strategy = "balance"

    answers = [adapter.generate(f"pregunta {index}").text for index in range(4)]

    assert sorted(answers) == ["cuatro", "dos", "tres", "uno"]
    assert len(primary.calls) == 2
    assert len(secondary.calls) == 2


def test_factory_passes_secondary_key(monkeypatch) -> None:
    from app.core.config import Settings
    from app.infrastructure.llm import factory

    captured: dict[str, object] = {}

    class _FakeAdapter:
        def __init__(self, **kwargs: object) -> None:
            captured.update(kwargs)

    monkeypatch.setattr(factory, "GroqAdapter", _FakeAdapter)
    settings = Settings.model_construct(
        llm_provider="groq",
        groq_api_key=SimpleNamespace(get_secret_value=lambda: "primary"),
        groq_api_key2=SimpleNamespace(get_secret_value=lambda: "secondary"),
        groq_model="openai/gpt-oss-120b",
        llm_timeout_ms=60000,
        llm_temperature_analysis=0.0,
        llm_temperature_generation=0.5,
        max_output_tokens=2200,
    )

    factory.build_llm_provider(settings)

    assert captured["fallback_api_keys"] == ["secondary"]
