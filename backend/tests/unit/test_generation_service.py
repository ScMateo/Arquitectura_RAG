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

    assert result.text == "ok"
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

    result = service.generate("q", chunks, [])

    used = result.used_context
    assert used
    assert used == tuple(chunks[: len(used)])
    assert len(used) < len(chunks)


def test_generate_without_budget_includes_every_chunk() -> None:
    llm = FakeLLMProvider()
    service = GenerationService(llm)
    chunks = [make_chunk(content=f"CHUNK_{index}") for index in range(4)]

    service.generate("q", chunks, [])

    prompt = llm.prompts[0]
    assert all(f"CHUNK_{index}" in prompt for index in range(4))


def test_generate_includes_affiliation_scope() -> None:
    llm = FakeLLMProvider(answer="ok")
    service = GenerationService(llm)

    service.generate(
        "proyectos del grupo",
        [make_chunk(content="PROYECTO_UNO")],
        [],
        scope="Afiliación: CUIDAR",
    )

    prompt = llm.prompts[0]
    assert "ALCANCE" in prompt
    assert "Afiliación: CUIDAR" in prompt


def test_generate_stream_yields_provider_output_with_same_prompt() -> None:
    llm = FakeLLMProvider(answer="ok")
    service = GenerationService(llm)

    stream = service.generate_stream(
        "¿quien?", [make_chunk(content="CONTEXTO_UNO")], []
    )
    deltas = list(stream)

    assert deltas == ["ok"]
    assert stream.result.text == "ok"
    assert "CONTEXTO_UNO" in llm.prompts[-1]


def test_concurrent_generations_keep_their_own_context() -> None:
    """Dos peticiones simultáneas no pueden intercambiar su contexto usado."""
    import threading

    from app.application.services.generation_service import GenerationService
    from app.domain.value_objects.llm_response import LLMResponse

    class _BlockingLLM:
        def __init__(self) -> None:
            self.barrier = threading.Barrier(2)
            self.release = threading.Event()

        def generate(self, prompt: str) -> LLMResponse:
            self.barrier.wait(timeout=10)
            self.release.wait(timeout=10)
            return LLMResponse(text="ok")

    llm = _BlockingLLM()
    service = GenerationService(llm)  # type: ignore[arg-type]
    seen: dict[str, str] = {}

    def run(author: str) -> None:
        result = service.generate("q", [make_chunk(author=author)], [])
        seen[author] = result.used_context[0].author

    threads = [
        threading.Thread(target=run, args=(author,)) for author in ("ALFA", "BETA")
    ]
    for thread in threads:
        thread.start()
    llm.release.set()
    for thread in threads:
        thread.join(timeout=10)

    assert seen == {"ALFA": "ALFA", "BETA": "BETA"}
