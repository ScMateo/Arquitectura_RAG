"""Unit tests for the HTTP layer (endpoint contract with an overridden use case)."""

from collections.abc import Iterator
from types import SimpleNamespace

import pytest
from app.api import dependencies
from app.application.dto.chat import ChatResponse, ChatStreamEvent, SourceDTO
from fastapi.testclient import TestClient


class _FakeUseCase:
    def execute(self, request) -> ChatResponse:
        return ChatResponse(
            answer=f"eco: {request.message}",
            sources=[
                SourceDTO(
                    author="Autor Uno",
                    section="articulos",
                    url="https://example.org/cv/1",
                    excerpt="extracto",
                )
            ],
        )

    def execute_stream(self, request) -> Iterator[ChatStreamEvent]:
        yield ChatStreamEvent(type="token", content=f"eco: {request.message}")
        yield ChatStreamEvent(
            type="sources",
            sources=[
                SourceDTO(
                    author="Autor Uno",
                    section="articulos",
                    url="https://example.org/cv/1",
                    excerpt="extracto",
                )
            ],
        )
        yield ChatStreamEvent(type="done")


@pytest.fixture
def client() -> Iterator[TestClient]:
    from app.api.dependencies import get_chat_use_case
    from app.main import app

    app.dependency_overrides[get_chat_use_case] = lambda: _FakeUseCase()
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def test_health_returns_ok(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_chat_returns_answer_and_sources(client: TestClient) -> None:
    response = client.post("/api/chat", json={"message": "hola", "session_id": "s1"})
    assert response.status_code == 200
    body = response.json()
    assert body["answer"] == "eco: hola"
    assert body["sources"][0]["author"] == "Autor Uno"
    assert set(body["sources"][0]) == {
        "author",
        "section",
        "url",
        "excerpt",
        "researcher_id",
        "departamentos",
        "grupos",
    }


def test_chat_requires_message_field(client: TestClient) -> None:
    response = client.post("/api/chat", json={})
    assert response.status_code == 422


def test_chat_rejects_an_empty_message(client: TestClient) -> None:
    response = client.post("/api/chat", json={"message": "   "})
    assert response.status_code == 422


def test_chat_rejects_a_message_over_the_limit(client: TestClient) -> None:
    response = client.post("/api/chat", json={"message": "x" * 2001})
    assert response.status_code == 422


def test_chat_rejects_a_session_id_with_unsafe_characters(client: TestClient) -> None:
    response = client.post(
        "/api/chat", json={"message": "hola", "session_id": "abc<script>"}
    )
    assert response.status_code == 422


def test_metadata_provider_is_none_when_csv_is_missing(
    monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    dependencies._get_metadata_provider.cache_clear()
    monkeypatch.setattr(
        dependencies,
        "get_settings",
        lambda: SimpleNamespace(metadata_csv_path=str(tmp_path / "missing.csv")),
    )

    try:
        assert dependencies._get_metadata_provider() is None
    finally:
        dependencies._get_metadata_provider.cache_clear()


def test_acronym_aliases_load_from_json(
    monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    path = tmp_path / "aliases.json"
    path.write_text(
        '{"aliases": {"UNAL": "Universidad Nacional de Colombia", "": "x"}}',
        encoding="utf-8",
    )
    dependencies._get_acronym_aliases.cache_clear()
    monkeypatch.setattr(
        dependencies,
        "get_settings",
        lambda: SimpleNamespace(acronym_aliases_path=str(path)),
    )

    try:
        assert dependencies._get_acronym_aliases() == {
            "UNAL": "Universidad Nacional de Colombia"
        }
    finally:
        dependencies._get_acronym_aliases.cache_clear()


def test_chat_stream_emits_sse_events(client: TestClient) -> None:
    response = client.post("/api/chat/stream", json={"message": "hola"})

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    body = response.text
    assert body.count("data:") == 3
    assert '"type":"token"' in body
    assert '"type":"sources"' in body
    assert '"type":"done"' in body


def test_chat_maps_quota_error_to_429() -> None:
    from app.api.dependencies import get_chat_use_case
    from app.core.exceptions import LLMQuotaError
    from app.main import app

    class _QuotaUseCase:
        def execute(self, request) -> ChatResponse:
            raise LLMQuotaError("tokens per minute exceeded", retry_after=12)

    app.dependency_overrides[get_chat_use_case] = lambda: _QuotaUseCase()
    try:
        with TestClient(app) as test_client:
            response = test_client.post("/api/chat", json={"message": "hola"})
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 429
    assert response.headers["retry-after"] == "12"
    assert "cuota" in response.json()["detail"]


def test_chat_reports_the_daily_quota_explicitly() -> None:
    from app.api.dependencies import get_chat_use_case
    from app.core.exceptions import LLMQuotaError
    from app.main import app

    class _DailyQuotaUseCase:
        def execute(self, request) -> ChatResponse:
            raise LLMQuotaError(
                "tokens per day exceeded", retry_after=3600, daily_limit=True
            )

    app.dependency_overrides[get_chat_use_case] = lambda: _DailyQuotaUseCase()
    try:
        with TestClient(app) as test_client:
            response = test_client.post("/api/chat", json={"message": "hola"})
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 429
    assert "límite diario" in response.json()["detail"]


def test_chat_maps_unavailable_error_to_503() -> None:
    from app.api.dependencies import get_chat_use_case
    from app.core.exceptions import LLMUnavailableError
    from app.main import app

    class _UnavailableUseCase:
        def execute(self, request) -> ChatResponse:
            raise LLMUnavailableError("provider down")

    app.dependency_overrides[get_chat_use_case] = lambda: _UnavailableUseCase()
    try:
        with TestClient(app) as test_client:
            response = test_client.post("/api/chat", json={"message": "hola"})
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 503
    assert "no está disponible" in response.json()["detail"]
