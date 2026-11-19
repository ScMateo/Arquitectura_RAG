"""Unit tests for GenerationService (prompt composition)."""

from app.application.services.generation_service import GenerationService
from app.domain.entities.message import Message
from app.domain.value_objects.message_role import MessageRole
from tests.helpers import FakeLLMProvider, make_chunk


def test_generate_includes_context_history_and_question() -> None:
    llm = FakeLLMProvider(answer="ok")
    service = GenerationService(llm)
    history = [Message(role=MessageRole.USER, content="hola")]

    result = service.generate("¿quien?", [make_chunk(content="CONTEXTO_UNO")], history)

    assert result == "ok"
    prompt = llm.prompts[0]
    assert "CONTEXTO_UNO" in prompt
    assert "PREGUNTA: ¿quien?" in prompt
    assert "user: hola" in prompt


def test_generate_without_context_still_builds_prompt() -> None:
    llm = FakeLLMProvider()
    GenerationService(llm).generate("q", [], [])
    assert "PREGUNTA: q" in llm.prompts[0]
    assert "CONTEXTO:\n\n" in llm.prompts[0]


def test_generate_respects_context_token_budget() -> None:
    llm = FakeLLMProvider()
    service = GenerationService(llm, max_context_tokens=60)
    chunks = [make_chunk(content=f"CHUNK_{index} " + "x" * 200) for index in range(4)]

    service.generate("q", chunks, [])

    prompt = llm.prompts[0]
    assert "CHUNK_0" in prompt
    assert "CHUNK_3" not in prompt


def test_used_context_returns_only_the_chunks_sent_to_the_model() -> None:
    llm = FakeLLMProvider()
    service = GenerationService(llm, max_context_tokens=60)
    chunks = [make_chunk(content=f"CHUNK_{index} " + "x" * 200) for index in range(4)]

    service.generate("q", chunks, [])

    used = service.used_context()
    assert used
    assert used == chunks[: len(used)]
    assert len(used) < len(chunks)


def test_generate_without_budget_includes_every_chunk() -> None:
    llm = FakeLLMProvider()
    service = GenerationService(llm)
    chunks = [make_chunk(content=f"CHUNK_{index}") for index in range(4)]

    service.generate("q", chunks, [])

    prompt = llm.prompts[0]
    assert all(f"CHUNK_{index}" in prompt for index in range(4))


def test_generate_stream_yields_provider_output_with_same_prompt() -> None:
    llm = FakeLLMProvider(answer="ok")
    service = GenerationService(llm)

    deltas = list(service.generate_stream("¿quien?", [make_chunk(content="CONTEXTO_UNO")], []))

    assert deltas == ["ok"]
    assert "CONTEXTO_UNO" in llm.prompts[-1]
