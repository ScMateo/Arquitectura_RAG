"""Unit tests for RetrievalService (orchestration with mocked ports)."""

from app.application.services.retrieval_service import RetrievalService
from app.domain.value_objects.query_analysis import QueryAnalysis
from app.domain.value_objects.query_type import QueryType
from app.domain.value_objects.section import Section
from app.infrastructure.reranking.weighted_reranker import WeightedReranker

from tests.helpers import (
    FakeEmbeddingProvider,
    FakeQueryAnalyzer,
    FakeVectorStore,
    make_chunk,
)


class _SpyNormalizer:
    def __init__(self) -> None:
        self.seen: list[str] = []

    def normalize(self, text: str) -> str:
        self.seen.append(text)
        return text.upper()


def _build_service(
    normalizer: _SpyNormalizer,
    analyzer: FakeQueryAnalyzer,
    store: FakeVectorStore,
    top_k_retrieval: int = 20,
    top_k_final: int = 15,
) -> RetrievalService:
    return RetrievalService(
        normalizer=normalizer,
        analyzer=analyzer,
        embedding_provider=FakeEmbeddingProvider(),
        vector_store=store,
        reranker=WeightedReranker(),
        top_k_retrieval=top_k_retrieval,
        top_k_final=top_k_final,
    )


def test_retrieve_normalizes_and_searches_without_author_for_general() -> None:
    normalizer = _SpyNormalizer()
    analyzer = FakeQueryAnalyzer(analysis=QueryAnalysis(query_type=QueryType.GENERAL))
    store = FakeVectorStore(results=[make_chunk(content="c1")])
    service = _build_service(normalizer, analyzer, store)

    result = service.retrieve("consulta")

    assert normalizer.seen == ["consulta"]
    assert store.last_search is not None
    assert store.last_search["query_text"] == "CONSULTA"
    assert store.last_search["authors"] is None
    assert len(result) == 1


def test_retrieve_applies_author_filter_for_specific_query() -> None:
    normalizer = _SpyNormalizer()
    analyzer = FakeQueryAnalyzer(
        analysis=QueryAnalysis(query_type=QueryType.SPECIFIC, researcher_names=("Juan Perez",))
    )
    store = FakeVectorStore(results=[make_chunk()])
    service = _build_service(normalizer, analyzer, store)

    service.retrieve("formacion de juan perez")

    assert store.last_search is not None
    assert store.last_search["authors"] == ("Juan Perez",)


def test_retrieve_accepts_a_precomputed_analysis() -> None:
    normalizer = _SpyNormalizer()
    analyzer = FakeQueryAnalyzer(
        analysis=QueryAnalysis(query_type=QueryType.GENERAL)
    )
    store = FakeVectorStore(results=[make_chunk()])
    service = _build_service(normalizer, analyzer, store)
    resolved = QueryAnalysis(
        query_type=QueryType.SPECIFIC,
        researcher_names=("Carlos Andres Alvarez Ocampo",),
    )

    service.retrieve("carlos alvarez", resolved)

    assert store.last_search is not None
    assert store.last_search["authors"] == ("Carlos Andres Alvarez Ocampo",)
    assert analyzer.seen == []


def test_retrieve_passes_detected_affiliations_to_the_store() -> None:
    normalizer = _SpyNormalizer()
    analyzer = FakeQueryAnalyzer(
        analysis=QueryAnalysis(
            query_type=QueryType.GENERAL,
            affiliations=("ANTIOQUIA", "Biología vegetal"),
        )
    )
    store = FakeVectorStore(results=[make_chunk()])
    service = _build_service(normalizer, analyzer, store)

    service.retrieve("proyectos en antioquia del grupo biologia vegetal")

    assert store.last_search is not None
    assert store.last_search["affiliations"] == ("ANTIOQUIA", "Biología vegetal")


def test_retrieve_prioritizes_requested_section_for_specific_query() -> None:
    normalizer = _SpyNormalizer()
    analyzer = FakeQueryAnalyzer(
        analysis=QueryAnalysis(query_type=QueryType.SPECIFIC, researcher_names=("Juan Perez",))
    )
    store = FakeVectorStore(
        results=[
            make_chunk(section=Section.ARTICULOS, score=0.10),
            make_chunk(section=Section.REDES_SOCIALES, score=0.99),
        ]
    )
    service = _build_service(normalizer, analyzer, store)

    result = service.retrieve("redes sociales de juan perez")

    assert result[0].section is Section.REDES_SOCIALES


def test_retrieve_filters_by_single_section_for_specific_query() -> None:
    normalizer = _SpyNormalizer()
    analyzer = FakeQueryAnalyzer(
        analysis=QueryAnalysis(
            query_type=QueryType.SPECIFIC,
            researcher_names=("Juan Perez",),
            sections=(Section.PROYECTOS,),
        )
    )
    store = FakeVectorStore(results=[make_chunk()])
    service = _build_service(normalizer, analyzer, store)

    service.retrieve("proyectos de juan perez")

    assert store.last_search is not None
    assert store.last_search["section"] is Section.PROYECTOS


def test_retrieve_filters_articles_when_query_is_explicit() -> None:
    normalizer = _SpyNormalizer()
    analyzer = FakeQueryAnalyzer(
        analysis=QueryAnalysis(
            query_type=QueryType.SPECIFIC,
            researcher_names=("Juan Perez",),
            sections=(Section.ARTICULOS,),
        )
    )
    store = FakeVectorStore(results=[make_chunk()])
    service = _build_service(normalizer, analyzer, store)

    service.retrieve("¿cuantos articulos tiene juan perez?")

    assert store.last_search is not None
    assert store.last_search["section"] is Section.ARTICULOS


def test_retrieve_does_not_filter_articles_section() -> None:
    normalizer = _SpyNormalizer()
    analyzer = FakeQueryAnalyzer(
        analysis=QueryAnalysis(
            query_type=QueryType.SPECIFIC,
            researcher_names=("Juan Perez",),
            sections=(Section.ARTICULOS,),
        )
    )
    store = FakeVectorStore(results=[make_chunk()])
    service = _build_service(normalizer, analyzer, store)

    service.retrieve("publicaciones de juan perez")

    assert store.last_search is not None
    assert store.last_search["section"] is None


def test_retrieve_does_not_filter_section_for_general_query() -> None:
    normalizer = _SpyNormalizer()
    analyzer = FakeQueryAnalyzer(
        analysis=QueryAnalysis(
            query_type=QueryType.GENERAL,
            sections=(Section.PROYECTOS,),
        )
    )
    store = FakeVectorStore(results=[make_chunk()])
    service = _build_service(normalizer, analyzer, store)

    service.retrieve("proyectos sobre salud")

    assert store.last_search is not None
    assert store.last_search["section"] is None


def test_retrieve_filters_section_for_affiliation_query() -> None:
    normalizer = _SpyNormalizer()
    analyzer = FakeQueryAnalyzer(
        analysis=QueryAnalysis(
            query_type=QueryType.GENERAL,
            sections=(Section.PROYECTOS,),
            affiliations=("Biología vegetal",),
        )
    )
    store = FakeVectorStore(results=[make_chunk()])
    service = _build_service(normalizer, analyzer, store)

    service.retrieve("proyectos del grupo biologia vegetal")

    assert store.last_search is not None
    assert store.last_search["section"] is Section.PROYECTOS


def test_has_distinctive_terms_detects_topic_words() -> None:
    normalizer = _SpyNormalizer()
    service = _build_service(normalizer, FakeQueryAnalyzer(), FakeVectorStore())

    assert service.has_distinctive_terms("¿Cuál es la capital de Francia?") is True
    assert service.has_distinctive_terms("¿Quién investiga sobre astrofísica?") is True


def test_has_distinctive_terms_ignores_greetings_and_stopwords() -> None:
    normalizer = _SpyNormalizer()
    service = _build_service(normalizer, FakeQueryAnalyzer(), FakeVectorStore())

    assert service.has_distinctive_terms("hola") is False
    assert service.has_distinctive_terms("¿qué investigadores trabajan?") is False


def test_retrieve_truncates_to_top_k_final() -> None:
    normalizer = _SpyNormalizer()
    analyzer = FakeQueryAnalyzer(analysis=QueryAnalysis(query_type=QueryType.GENERAL))
    store = FakeVectorStore(results=[make_chunk(content=f"c{i}") for i in range(30)])
    service = _build_service(normalizer, analyzer, store, top_k_retrieval=30, top_k_final=5)

    result = service.retrieve("q")

    assert len(result) == 5


def test_retrieve_applies_multi_author_filter_for_comparative_query() -> None:
    normalizer = _SpyNormalizer()
    names = ("Juan Perez", "Ana Lopez", "Luis Gomez")
    analyzer = FakeQueryAnalyzer(
        analysis=QueryAnalysis(query_type=QueryType.SPECIFIC, researcher_names=names)
    )
    store = FakeVectorStore(results=[make_chunk()])
    service = _build_service(normalizer, analyzer, store)

    service.retrieve("quien tiene mas articulos, Juan Perez, Ana Lopez o Luis Gomez")

    assert store.last_search is not None
    assert store.last_search["authors"] == names


def test_retrieve_searches_per_topic_for_multi_topic_query() -> None:
    normalizer = _SpyNormalizer()

    class _TopicStore:
        def __init__(self) -> None:
            self.queries: list[str] = []

        def search(
            self,
            query_text: str,
            query_vector: list[float],
            authors: tuple[str, ...] | None = None,
            section: Section | None = None,
            top_k: int = 20,
            affiliations: tuple[str, ...] | None = None,
        ) -> list[object]:
            self.queries.append(query_text)
            if query_text == "tema a":
                return [
                    make_chunk(content="compartido", author="Marta", section=Section.ARTICULOS),
                    make_chunk(content="solo a", author="Marta", section=Section.PROYECTOS),
                ]
            return [
                make_chunk(content="compartido", author="Marta", section=Section.ARTICULOS),
                make_chunk(content="solo b", author="Carlos", section=Section.PROYECTOS),
            ]

        def list_authors(self) -> list[str]:
            return []

    store = _TopicStore()
    analyzer = FakeQueryAnalyzer(
        analysis=QueryAnalysis(query_type=QueryType.GENERAL, topics=("tema a", "tema b"))
    )
    service = _build_service(normalizer, analyzer, store)  # type: ignore[arg-type]

    result = service.retrieve("tema a y tema b")

    assert store.queries == ["tema a", "tema b"]
    # "compartido" se recupera en ambos temas pero solo aparece una vez.
    contents = [chunk.content for chunk in result]
    assert contents.count("compartido") == 1
    assert set(contents) == {"compartido", "solo a", "solo b"}
