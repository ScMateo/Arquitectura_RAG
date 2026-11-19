"""Retrieval service: orchestrates the retrieval flow (REQUISITOS_RECUPERACION.md)."""

import re

from ...core.constants import QUERY_STOPWORDS
from ...domain.entities.chunk import Chunk
from ...domain.interfaces.embedding_provider import IEmbeddingProvider
from ...domain.interfaces.normalizer import INormalizer
from ...domain.interfaces.query_analyzer import IQueryAnalyzer
from ...domain.interfaces.reranker import IReranker
from ...domain.interfaces.vector_store import IVectorStore
from ...domain.value_objects.query_analysis import QueryAnalysis
from ...domain.value_objects.query_type import QueryType
from ...domain.value_objects.section import Section
from ...infrastructure.analysis.deterministic_analyzer import fold_text

# Minimum length of a content word that can signal an out-of-domain question.
# Short greetings ("hola") must not trigger the rejection heuristic, while
# topical words ("capital", "astrofísica") do.
_MIN_DISTINCTIVE_LENGTH = 5

# Sections whose keyword mapping is specific enough to filter the search. The
# "articulos" section is excluded by default because the keywords
# "publicación/publicado" also cover libros and capítulos: filtering would drop
# valid evidence. It is allowed when the query says "artículo(s)" explicitly.
_NON_FILTERABLE_SECTIONS = frozenset({Section.ARTICULOS})
_ARTICLES_RE = re.compile(r"\bart[ií]culos?\b", re.IGNORECASE)


class RetrievalService:
    """Encadena normalización, análisis, embedding, búsqueda y re-ranking."""

    def __init__(
        self,
        normalizer: INormalizer,
        analyzer: IQueryAnalyzer,
        embedding_provider: IEmbeddingProvider,
        vector_store: IVectorStore,
        reranker: IReranker,
        top_k_retrieval: int = 20,
        top_k_final: int = 15,
    ) -> None:
        self._normalizer = normalizer
        self._analyzer = analyzer
        self._embedding_provider = embedding_provider
        self._vector_store = vector_store
        self._reranker = reranker
        self._top_k_retrieval = top_k_retrieval
        self._top_k_final = top_k_final

    def retrieve(self, query: str) -> list[Chunk]:
        normalized = self._normalizer.normalize(query)
        analysis = self._analyzer.analyze(normalized)
        query_vector = self._embedding_provider.embed_query(normalized)

        authors = (
            tuple(analysis.researcher_names)
            if analysis.query_type == QueryType.SPECIFIC
            else ()
        )

        if analysis.is_multi_topic and not authors:
            return self._search_multi_topic(analysis.topics, self._content_words(normalized))

        section = self.filtered_section(analysis, normalized)
        chunks = self._vector_store.search(
            query_text=normalized,
            query_vector=query_vector,
            authors=authors or None,
            section=section,
            top_k=self._top_k_retrieval,
        )
        # Solo en consultas a un investigador concreto la sección solicitada es
        # un criterio fiable de ordenación; en consultas generales se mantiene la
        # prioridad fija de sección.
        reranked = self._reranker.rerank(chunks, normalized if authors else None)
        return reranked[: self._top_k_final]

    def analyze(self, query: str) -> QueryAnalysis:
        """Analiza la consulta sin recuperar (útil para decidir cortocircuitos)."""
        return self._analyzer.analyze(self._normalizer.normalize(query))

    def filtered_section(self, analysis: QueryAnalysis, query: str) -> Section | None:
        """Devuelve la sección aplicada como filtro nativo, si corresponde.

        Solo se filtra en consultas a un investigador concreto con una única
        sección inequívoca: el filtro nativo reduce candidatos y tokens sin
        arriesgar el recuerdo en consultas amplias (HU-04, RT-3). ``articulos``
        se excluye salvo que la consulta pida "artículo(s)" explícitamente,
        porque "publicación/publicado" también cubre libros y capítulos.

        Args:
            analysis: Análisis determinista de la consulta.
            query: Consulta normalizada.

        Returns:
            Sección a filtrar, o ``None`` si la búsqueda debe ser abierta.
        """
        if not analysis.researcher_names or len(analysis.sections) != 1:
            return None
        section = analysis.sections[0]
        if section in _NON_FILTERABLE_SECTIONS and not _ARTICLES_RE.search(query):
            return None
        return section

    def has_distinctive_terms(self, query: str) -> bool:
        """Indica si la consulta tiene algún término temático distintivo.

        Se usa para no rechazar saludos o consultas muy cortas por falta de
        coincidencia léxica. Solo las palabras de contenido suficientemente
        largas cuentan como señal de tema.
        """
        words = self._content_words(self._normalizer.normalize(query))
        return any(len(word) >= _MIN_DISTINCTIVE_LENGTH for word in words)

    def covers_query(self, query: str, chunks: list[Chunk]) -> bool:
        """Indica si algún fragmento recuperado comparte términos con la consulta.

        Se usa para el cortocircuito de preguntas negativas: si la consulta niega
        algo y ningún fragmento menciona sus términos de contenido, se responde
        sin gastar generación. Si la consulta no tiene términos de contenido,
        devuelve True para no producir falsos negativos.
        """
        words = self._content_words(self._normalizer.normalize(query))
        if not words:
            return True
        return any(self._coverage(chunk, words) > 0 for chunk in chunks)

    def _search_multi_topic(self, topics: tuple[str, ...], content_words: set[str]) -> list[Chunk]:
        """Recupera por cada tema y prioriza fragmentos que cubren varios temas.

        En consultas relacionales ("X y además Y") une los candidatos de cada
        tema y ordena por *cobertura*: los fragmentos que mencionan más términos
        de contenido de la consulta (p. ej. "aprendizaje automático" y "salud
        pública") van primero. El contexto final sigue acotado a ``top_k_final``,
        por lo que el costo de tokens no crece.
        """
        seen: dict[tuple[str, str, str], Chunk] = {}
        for topic in topics:
            topic_vector = self._embedding_provider.embed_query(topic)
            for chunk in self._vector_store.search(
                query_text=topic,
                query_vector=topic_vector,
                top_k=self._top_k_retrieval,
            ):
                key = (chunk.author, chunk.section.value, chunk.content)
                if key not in seen:
                    seen[key] = chunk
        chunks = list(seen.values())
        chunks.sort(
            key=lambda chunk: (
                self._coverage(chunk, content_words),
                chunk.score if chunk.score is not None else 0.0,
            ),
            reverse=True,
        )
        return chunks[: self._top_k_final]

    @staticmethod
    def _content_words(query: str) -> set[str]:
        """Extrae los términos de contenido (sin stopwords) de una consulta."""
        folded = fold_text(query)
        words = re.findall(r"[a-záéíóúüñ0-9]+", folded)
        return {word for word in words if len(word) >= 4 and word not in QUERY_STOPWORDS}

    @staticmethod
    def _coverage(chunk: Chunk, content_words: set[str]) -> int:
        """Número de términos de contenido de la consulta presentes en el fragmento."""
        folded = fold_text(chunk.content)
        return sum(1 for word in content_words if word in folded)
