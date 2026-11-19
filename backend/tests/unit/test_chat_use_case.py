"""Unit tests for ChatUseCase (orchestration + conversation memory, HU-07/10)."""

from app.application.dto.chat import ChatRequest
from app.application.services.generation_service import GenerationService
from app.application.services.retrieval_service import RetrievalService
from app.application.use_cases.chat_use_case import ChatUseCase
from app.domain.value_objects.message_role import MessageRole
from app.domain.value_objects.query_analysis import QueryAnalysis
from app.domain.value_objects.query_type import QueryType
from app.domain.value_objects.section import Section
from app.infrastructure.conversation.in_memory_conversation_store import (
    InMemoryConversationStore,
)
from app.infrastructure.reranking.weighted_reranker import WeightedReranker
from tests.helpers import (
    FakeEmbeddingProvider,
    FakeLLMProvider,
    FakeQueryAnalyzer,
    FakeVectorStore,
    make_chunk,
)


class _NoopNormalizer:
    def normalize(self, text: str) -> str:
        return text


def _build_use_case(
    llm: FakeLLMProvider | None = None,
    store: InMemoryConversationStore | None = None,
) -> tuple[ChatUseCase, InMemoryConversationStore, FakeLLMProvider]:
    llm = llm or FakeLLMProvider(answer="respuesta")
    store = store or InMemoryConversationStore()
    # The excerpt shares a term with every query below, so the out-of-domain
    # rejection does not apply and the orchestration path is exercised.
    vector_store = FakeVectorStore(
        results=[make_chunk(content="hola pregunta turno", section=Section.ARTICULOS)]
    )
    analyzer = FakeQueryAnalyzer(analysis=QueryAnalysis(query_type=QueryType.GENERAL))
    retrieval = RetrievalService(
        normalizer=_NoopNormalizer(),
        analyzer=analyzer,
        embedding_provider=FakeEmbeddingProvider(),
        vector_store=vector_store,
        reranker=WeightedReranker(),
    )
    generation = GenerationService(llm)
    return ChatUseCase(retrieval, generation, store), store, llm


def test_short_circuit_names_the_researcher_when_there_are_no_chunks() -> None:
    retrieval = RetrievalService(
        normalizer=_NoopNormalizer(),
        analyzer=FakeQueryAnalyzer(
            analysis=QueryAnalysis(
                query_type=QueryType.SPECIFIC,
                researcher_names=("Ana Perez",),
                sections=(Section.PROYECTOS,),
            )
        ),
        embedding_provider=FakeEmbeddingProvider(),
        vector_store=FakeVectorStore(results=[]),
        reranker=WeightedReranker(),
    )
    use_case = ChatUseCase(retrieval, GenerationService(FakeLLMProvider()), InMemoryConversationStore())

    response = use_case.execute(ChatRequest(message="¿Qué proyectos tiene Ana Perez?"))

    assert "No se encontraron registros de Ana Perez" in response.answer
    assert response.sufficient is False
    assert response.sources == []


def test_short_circuit_reports_the_empty_section_when_the_cv_is_indexed() -> None:
    from app.application.services.record_counter import RecordCounter

    vector_store = FakeVectorStore(results=[])
    vector_store.added_chunks = [
        make_chunk(content="Perfil", author="Ana Perez", section=Section.IDENTIFICACION)
    ]
    retrieval = RetrievalService(
        normalizer=_NoopNormalizer(),
        analyzer=FakeQueryAnalyzer(
            analysis=QueryAnalysis(
                query_type=QueryType.SPECIFIC,
                researcher_names=("Ana Perez",),
                sections=(Section.PROYECTOS,),
            )
        ),
        embedding_provider=FakeEmbeddingProvider(),
        vector_store=vector_store,
        reranker=WeightedReranker(),
    )
    use_case = ChatUseCase(
        retrieval,
        GenerationService(FakeLLMProvider()),
        InMemoryConversationStore(),
        RecordCounter(vector_store),
    )

    response = use_case.execute(ChatRequest(message="¿Qué proyectos tiene Ana Perez?"))

    assert response.answer == (
        "No se encontraron registros de Ana Perez en la sección proyectos "
        "de su hoja de vida indexada."
    )
    assert response.sufficient is False


def test_execute_injects_verified_counts_for_counting_questions() -> None:
    from app.application.services.record_counter import RecordCounter

    vector_store = FakeVectorStore(
        results=[
            make_chunk(
                content="artículos de Elena Stashenko",
                author="Elena Stashenko",
            )
        ]
    )
    vector_store.added_chunks = [
        make_chunk(
            content="Producción bibliográfica - Artículo uno",
            author="Elena Stashenko",
        ),
        make_chunk(
            content="Producción bibliográfica - Artículo dos",
            author="Elena Stashenko",
        ),
    ]
    analyzer = FakeQueryAnalyzer(
        analysis=QueryAnalysis(
            query_type=QueryType.SPECIFIC,
            researcher_names=("Elena Stashenko",),
            sections=(Section.ARTICULOS,),
        )
    )
    retrieval = RetrievalService(
        normalizer=_NoopNormalizer(),
        analyzer=analyzer,
        embedding_provider=FakeEmbeddingProvider(),
        vector_store=vector_store,
        reranker=WeightedReranker(),
    )
    llm = FakeLLMProvider(answer="Elena Stashenko tiene 2 artículos [1].")
    use_case = ChatUseCase(
        retrieval,
        GenerationService(llm),
        InMemoryConversationStore(),
        RecordCounter(vector_store),
    )

    response = use_case.execute(
        ChatRequest(message="¿Cuántos artículos tiene Elena Stashenko?")
    )

    assert "DATOS VERIFICADOS" in llm.prompts[0]
    assert "Elena Stashenko: 2 registros en la sección articulos" in llm.prompts[0]
    assert response.sufficient is True


def test_execute_keeps_only_cited_sources() -> None:
    vector_store = FakeVectorStore(
        results=[
            make_chunk(content="dato uno sobre hola"),
            make_chunk(content="dato dos sobre hola"),
        ]
    )
    retrieval = RetrievalService(
        normalizer=_NoopNormalizer(),
        analyzer=FakeQueryAnalyzer(
            analysis=QueryAnalysis(query_type=QueryType.GENERAL)
        ),
        embedding_provider=FakeEmbeddingProvider(),
        vector_store=vector_store,
        reranker=WeightedReranker(),
    )
    llm = FakeLLMProvider(answer="La respuesta es el segundo dato [2].")
    use_case = ChatUseCase(retrieval, GenerationService(llm), InMemoryConversationStore())

    response = use_case.execute(ChatRequest(message="hola"))

    assert len(response.sources) == 1
    assert "dos" in response.sources[0].excerpt


def test_execute_returns_answer_and_sources() -> None:
    use_case, _, _ = _build_use_case()
    response = use_case.execute(ChatRequest(message="hola"))
    assert response.answer == "respuesta"
    assert len(response.sources) == 1
    assert response.sources[0].author == "Autor Uno"
    assert response.sources[0].url.startswith("https://")
    assert response.sufficient is True


def test_execute_records_user_and_assistant_messages() -> None:
    use_case, store, _ = _build_use_case()
    use_case.execute(ChatRequest(message="pregunta uno", session_id="abc"))

    messages = store.get("abc").messages
    assert [message.role for message in messages] == [
        MessageRole.USER,
        MessageRole.ASSISTANT,
    ]
    assert messages[0].content == "pregunta uno"
    assert messages[1].content == "respuesta"


def test_execute_uses_default_session_when_absent() -> None:
    use_case, store, _ = _build_use_case()
    use_case.execute(ChatRequest(message="x"))
    assert store.get("default").messages


def test_second_turn_includes_previous_history_in_prompt() -> None:
    use_case, _, llm = _build_use_case()
    use_case.execute(ChatRequest(message="primer turno", session_id="s"))
    use_case.execute(ChatRequest(message="segundo turno", session_id="s"))
    assert "primer turno" in llm.prompts[-1]


def test_execute_stream_emits_tokens_sources_and_done() -> None:
    use_case, store, _ = _build_use_case()

    events = list(use_case.execute_stream(ChatRequest(message="hola", session_id="s")))

    assert [event.type for event in events] == ["token", "sources", "done"]
    assert events[0].content == "respuesta"
    assert events[1].sources is not None
    assert events[1].sources[0].author == "Autor Uno"
    assert events[-1].sufficient is True
    assert [message.role for message in store.get("s").messages] == [
        MessageRole.USER,
        MessageRole.ASSISTANT,
    ]


def _build_custom(analysis: QueryAnalysis, chunks: list) -> tuple[ChatUseCase, FakeLLMProvider]:
    llm = FakeLLMProvider(answer="respuesta")
    retrieval = RetrievalService(
        normalizer=_NoopNormalizer(),
        analyzer=FakeQueryAnalyzer(analysis=analysis),
        embedding_provider=FakeEmbeddingProvider(),
        vector_store=FakeVectorStore(results=chunks),
        reranker=WeightedReranker(),
    )
    return ChatUseCase(retrieval, GenerationService(llm), InMemoryConversationStore()), llm


def test_execute_short_circuits_general_out_of_domain_without_negation() -> None:
    from app.core.constants import INSUFFICIENT_ANSWER

    use_case, llm = _build_custom(
        QueryAnalysis(query_type=QueryType.GENERAL),
        [make_chunk(content="Producción sobre educación rural")],
    )

    response = use_case.execute(ChatRequest(message="¿Cuál es la capital de Francia?"))

    assert response.answer == INSUFFICIENT_ANSWER
    assert response.sufficient is False
    assert response.sources == []
    assert llm.prompts == []


def test_execute_stream_short_circuits_general_out_of_domain() -> None:
    from app.core.constants import INSUFFICIENT_ANSWER

    use_case, llm = _build_custom(
        QueryAnalysis(query_type=QueryType.GENERAL),
        [make_chunk(content="Producción sobre educación rural")],
    )

    events = list(
        use_case.execute_stream(
            ChatRequest(message="¿Cuál es la capital de Francia?", session_id="s")
        )
    )

    assert events[0].content == INSUFFICIENT_ANSWER
    assert events[1].sources == []
    assert events[-1].sufficient is False
    assert llm.prompts == []


def test_execute_generates_for_general_query_with_coverage() -> None:
    use_case, llm = _build_custom(
        QueryAnalysis(query_type=QueryType.GENERAL),
        [make_chunk(content="Proyecto sobre educacion rural")],
    )

    response = use_case.execute(ChatRequest(message="¿Quién investiga sobre educación?"))

    assert response.answer == "respuesta"
    assert llm.prompts


def test_execute_generates_for_specific_query_without_lexical_coverage() -> None:
    use_case, llm = _build_custom(
        QueryAnalysis(
            query_type=QueryType.SPECIFIC,
            researcher_names=("Ana Gomez",),
        ),
        [make_chunk(content="Proyecto sobre educacion rural")],
    )

    response = use_case.execute(ChatRequest(message="¿Qué proyectos tiene Ana Gomez?"))

    assert response.answer == "respuesta"
    assert llm.prompts


def test_execute_marks_insufficient_when_model_refuses() -> None:
    from app.core.constants import INSUFFICIENT_ANSWER

    llm = FakeLLMProvider(answer=INSUFFICIENT_ANSWER)
    retrieval = RetrievalService(
        normalizer=_NoopNormalizer(),
        analyzer=FakeQueryAnalyzer(analysis=QueryAnalysis(query_type=QueryType.GENERAL)),
        embedding_provider=FakeEmbeddingProvider(),
        vector_store=FakeVectorStore(results=[make_chunk(content="educación rural")]),
        reranker=WeightedReranker(),
    )
    use_case = ChatUseCase(retrieval, GenerationService(llm), InMemoryConversationStore())

    response = use_case.execute(ChatRequest(message="¿Quién investiga sobre educación?"))

    assert response.answer == INSUFFICIENT_ANSWER
    assert response.sufficient is False
    assert response.sources == []


def test_execute_stream_marks_insufficient_when_model_refuses() -> None:
    from app.core.constants import INSUFFICIENT_ANSWER

    llm = FakeLLMProvider(answer=INSUFFICIENT_ANSWER)
    retrieval = RetrievalService(
        normalizer=_NoopNormalizer(),
        analyzer=FakeQueryAnalyzer(analysis=QueryAnalysis(query_type=QueryType.GENERAL)),
        embedding_provider=FakeEmbeddingProvider(),
        vector_store=FakeVectorStore(results=[make_chunk(content="educación rural")]),
        reranker=WeightedReranker(),
    )
    use_case = ChatUseCase(retrieval, GenerationService(llm), InMemoryConversationStore())

    events = list(
        use_case.execute_stream(
            ChatRequest(message="¿Quién investiga sobre educación?", session_id="s")
        )
    )

    assert events[-1].sufficient is False
    assert events[-2].sources == []


def test_is_refusal_tolerates_punctuation_and_accents() -> None:
    from app.core.constants import INSUFFICIENT_ANSWER

    assert ChatUseCase._is_refusal(INSUFFICIENT_ANSWER.upper())
    assert ChatUseCase._is_refusal(f"{INSUFFICIENT_ANSWER}.")
    assert not ChatUseCase._is_refusal(
        "No hay información suficiente en una sección, pero la hoja registra "
        "tres proyectos y dos artículos."
    )


def test_execute_short_circuits_when_no_context() -> None:
    from app.core.constants import INSUFFICIENT_ANSWER

    llm = FakeLLMProvider(answer="respuesta")
    store = InMemoryConversationStore()
    retrieval = RetrievalService(
        normalizer=_NoopNormalizer(),
        analyzer=FakeQueryAnalyzer(analysis=QueryAnalysis(query_type=QueryType.GENERAL)),
        embedding_provider=FakeEmbeddingProvider(),
        vector_store=FakeVectorStore(results=[]),
        reranker=WeightedReranker(),
    )
    use_case = ChatUseCase(retrieval, GenerationService(llm), store)

    response = use_case.execute(ChatRequest(message="hola"))

    assert response.answer == INSUFFICIENT_ANSWER
    assert response.sources == []
    assert response.sufficient is False
    assert llm.prompts == []  # no se llamó al modelo
    assert response.usage.total_tokens == 0


def test_execute_stream_short_circuits_when_no_context() -> None:
    from app.core.constants import INSUFFICIENT_ANSWER

    llm = FakeLLMProvider(answer="respuesta")
    store = InMemoryConversationStore()
    retrieval = RetrievalService(
        normalizer=_NoopNormalizer(),
        analyzer=FakeQueryAnalyzer(analysis=QueryAnalysis(query_type=QueryType.GENERAL)),
        embedding_provider=FakeEmbeddingProvider(),
        vector_store=FakeVectorStore(results=[]),
        reranker=WeightedReranker(),
    )
    use_case = ChatUseCase(retrieval, GenerationService(llm), store)

    events = list(use_case.execute_stream(ChatRequest(message="hola", session_id="s")))

    assert [event.type for event in events] == ["token", "sources", "done"]
    assert events[0].content == INSUFFICIENT_ANSWER
    assert events[1].sources == []
    assert events[-1].sufficient is False
    assert llm.prompts == []


def test_execute_short_circuits_negative_query_without_coverage() -> None:
    from app.core.constants import INSUFFICIENT_ANSWER

    llm = FakeLLMProvider(answer="respuesta")
    retrieval = RetrievalService(
        normalizer=_NoopNormalizer(),
        analyzer=FakeQueryAnalyzer(
            analysis=QueryAnalysis(query_type=QueryType.GENERAL, is_negative=True)
        ),
        embedding_provider=FakeEmbeddingProvider(),
        vector_store=FakeVectorStore(results=[make_chunk(content="texto sin relación")]),
        reranker=WeightedReranker(),
    )
    use_case = ChatUseCase(retrieval, GenerationService(llm), InMemoryConversationStore())

    response = use_case.execute(ChatRequest(message="¿hay alguien en astrofísica?"))

    assert response.answer == INSUFFICIENT_ANSWER
    assert llm.prompts == []  # no se llamó al modelo


def test_execute_generates_for_negative_query_with_coverage() -> None:
    llm = FakeLLMProvider(answer="respuesta")
    retrieval = RetrievalService(
        normalizer=_NoopNormalizer(),
        analyzer=FakeQueryAnalyzer(
            analysis=QueryAnalysis(query_type=QueryType.GENERAL, is_negative=True)
        ),
        embedding_provider=FakeEmbeddingProvider(),
        vector_store=FakeVectorStore(results=[make_chunk(content="grupo de astrofísica")]),
        reranker=WeightedReranker(),
    )
    use_case = ChatUseCase(retrieval, GenerationService(llm), InMemoryConversationStore())

    response = use_case.execute(ChatRequest(message="¿hay alguien en astrofísica?"))

    assert response.answer == "respuesta"
    assert llm.prompts  # sí se llamó al modelo
