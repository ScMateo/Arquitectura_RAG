"""Pruebas de los listados temáticos deterministas (ChatUseCase + evidencia)."""

from __future__ import annotations

from app.application.dto.chat import ChatRequest
from app.application.services.generation_service import GenerationService
from app.application.services.retrieval_service import RetrievalService
from app.application.use_cases.chat_use_case import ChatUseCase
from app.core.constants import INSUFFICIENT_ANSWER
from app.domain.value_objects.evidence_listing import EvidenceListing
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


class _FakeEvidenceIndex:
    def __init__(self, listing: EvidenceListing) -> None:
        self.listing = listing
        self.calls: list[tuple[tuple[str, ...], tuple[Section, ...], tuple[str, ...], int]] = []

    def search_phrases(
        self,
        phrases: tuple[str, ...],
        sections: tuple[Section, ...] = (),
        affiliations: tuple[str, ...] = (),
        limit: int = 60,
    ) -> EvidenceListing:
        self.calls.append((tuple(phrases), tuple(sections), tuple(affiliations), limit))
        return self.listing

    def close(self) -> None:
        return None


def _build(
    index: _FakeEvidenceIndex,
    llm: FakeLLMProvider,
    analysis: QueryAnalysis,
    chunks: list | None = None,
):
    retrieval = RetrievalService(
        normalizer=_NoopNormalizer(),
        analyzer=FakeQueryAnalyzer(analysis=analysis),
        embedding_provider=FakeEmbeddingProvider(),
        vector_store=FakeVectorStore(results=chunks or []),
        reranker=WeightedReranker(),
    )
    use_case = ChatUseCase(
        retrieval,
        GenerationService(llm),
        InMemoryConversationStore(),
        evidence_index=index,  # type: ignore[arg-type]
    )
    return use_case


def test_general_theme_listing_uses_evidence_index_without_llm() -> None:
    listing = EvidenceListing(
        chunks=(
            make_chunk(content="Proyecto sobre salud pública", author="Ana", section=Section.PROYECTOS),
            make_chunk(content="Artículo sobre salud pública", author="Luis"),
        ),
        total=2,
    )
    index = _FakeEvidenceIndex(listing)
    llm = FakeLLMProvider(answer="no debería usarse")
    use_case = _build(index, llm, QueryAnalysis(query_type=QueryType.GENERAL))

    response = use_case.execute(
        ChatRequest(message="¿Qué investigadores trabajan en salud pública?")
    )

    assert llm.prompts == []
    assert "Ana" in response.answer and "Luis" in response.answer
    assert len(response.sources) == 2
    assert response.usage.prompt_tokens == 0
    assert index.calls[0][0] == ("salud publica",)


def test_theme_listing_mentions_truncated_total() -> None:
    listing = EvidenceListing(
        chunks=(make_chunk(content="Artículo sobre cáncer", author="Ana"),),
        total=75,
    )
    use_case = _build(
        _FakeEvidenceIndex(listing),
        FakeLLMProvider(answer="no debería usarse"),
        QueryAnalysis(query_type=QueryType.GENERAL),
    )

    response = use_case.execute(
        ChatRequest(message="¿Qué investigadores trabajan en cáncer?")
    )

    assert "75" in response.answer


def test_unknown_theme_is_rejected_without_llm() -> None:
    index = _FakeEvidenceIndex(EvidenceListing())
    llm = FakeLLMProvider(answer="no debería usarse")
    use_case = _build(index, llm, QueryAnalysis(query_type=QueryType.GENERAL))

    response = use_case.execute(
        ChatRequest(message="¿Qué investigadores trabajan en computación cuántica?")
    )

    assert llm.prompts == []
    assert response.answer == INSUFFICIENT_ANSWER
    assert response.sufficient is False
    assert response.sources == []
    assert response.usage.prompt_tokens == 0


def test_affiliation_theme_listing_filters_by_affiliation() -> None:
    listing = EvidenceListing(
        chunks=(
            make_chunk(
                content="Proyecto sobre educación rural",
                author="Ana",
                section=Section.PROYECTOS,
            ),
        ),
        total=1,
    )
    index = _FakeEvidenceIndex(listing)
    llm = FakeLLMProvider(answer="no debería usarse")
    use_case = _build(
        index,
        llm,
        QueryAnalysis(query_type=QueryType.GENERAL, affiliations=("BOYACA",)),
    )

    response = use_case.execute(
        ChatRequest(
            message="¿Qué investigadores de Boyacá han trabajado en educación?"
        )
    )

    assert llm.prompts == []
    assert "BOYACA" in response.answer
    assert index.calls[0][2] == ("BOYACA",)


def test_count_question_is_not_hijacked_by_theme_listing() -> None:
    listing = EvidenceListing(
        chunks=(make_chunk(content="Artículo sobre cáncer", author="Ana"),),
        total=1,
    )
    index = _FakeEvidenceIndex(listing)
    llm = FakeLLMProvider(answer="respuesta")
    use_case = _build(
        index,
        llm,
        QueryAnalysis(query_type=QueryType.SPECIFIC, researcher_names=("Ana",)),
        chunks=[make_chunk(content="Art?culo sobre c?ncer de Ana")],
    )

    response = use_case.execute(
        ChatRequest(message="¿Cuántos artículos ha publicado Ana?")
    )

    # Con nombre de investigador no se usa el listado temático.
    assert index.calls == []
    assert response.answer == "respuesta"
