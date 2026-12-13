"""Retrieval service: orchestrates the retrieval flow (REQUISITOS_RECUPERACION.md)."""

import re
from collections.abc import Sequence

from ...core.constants import QUERY_STOPWORDS, QUERY_SYNONYMS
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
from .theme_terms import theme_phrases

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

    def retrieve(
        self,
        query: str,
        analysis: QueryAnalysis | None = None,
        limit: int | None = None,
    ) -> list[Chunk]:
        normalized = self._normalizer.normalize(query)
        analysis = analysis or self._analyzer.analyze(normalized)
        final_k = max(1, limit or self._top_k_final)
        search_text = self._expand_query(normalized)
        query_vector = self._embedding_provider.embed_query(search_text)

        authors = (
            tuple(analysis.researcher_names)
            if analysis.query_type == QueryType.SPECIFIC
            else ()
        )

        if analysis.is_multi_topic and not authors:
            return self._search_multi_topic(
                analysis.topics,
                self._content_words(normalized),
                analysis.affiliations,
                final_k,
            )

        section = self.filtered_section(analysis, normalized)
        search_k = (
            self._top_k_retrieval
            if authors
            else max(self._top_k_retrieval, 50, final_k)
        )
        chunks = self._vector_store.search(
            query_text=search_text,
            query_vector=query_vector,
            authors=authors or None,
            section=section,
            top_k=search_k,
            affiliations=analysis.affiliations or None,
        )
        # Solo en consultas a un investigador concreto la sección solicitada es
        # un criterio fiable de ordenación; en consultas generales se mantiene la
        # prioridad fija de sección.
        reranked = self._reranker.rerank(chunks, normalized if authors else None)
        if not authors:
            reranked = self._diversify_by_author(
                reranked,
                final_k,
                self._content_words(normalized),
            )
        return reranked[:final_k]

    def analyze(self, query: str) -> QueryAnalysis:
        """Analiza la consulta sin recuperar (útil para decidir cortocircuitos)."""
        return self._analyzer.analyze(self._normalizer.normalize(query))

    def content_words(self, query: str) -> set[str]:
        """Términos de contenido de la consulta, sin stopwords."""
        return self._content_words(self._normalizer.normalize(query))

    def chunks_for_authors_with_terms(
        self,
        authors: Sequence[str],
        terms: set[str],
    ) -> list[Chunk]:
        """Primer fragmento de cada autor que contiene todos los términos.

        Se usa para listados deterministas de afiliación + tema. El coste es
        proporcional al número de integrantes de la afiliación, no al corpus
        completo; el llamador debe limitar el número de integrantes.
        """
        if not terms:
            return []
        author_index = {
            fold_text(name): name for name in self._vector_store.list_authors()
        }
        selected: list[Chunk] = []
        for author in authors:
            actual = author_index.get(fold_text(author), author)
            for chunk in self._vector_store.list_by_author(actual):
                content = fold_text(chunk.content)
                if all(term in content for term in terms):
                    selected.append(chunk)
                    break
        return selected

    def filtered_section(self, analysis: QueryAnalysis, query: str) -> Section | None:
        """Devuelve la sección aplicada como filtro nativo, si corresponde.

        Se filtra cuando la consulta pide una única sección inequívoca y apunta
        a un investigador concreto o a una afiliación (departamento/grupo): el
        filtro reduce candidatos y tokens sin arriesgar el recuerdo en
        consultas amplias (HU-04, RT-3). ``articulos`` se excluye salvo que la
        consulta pida "artículo(s)" explícitamente, porque
        "publicación/publicado" también cubre libros y capítulos.

        Args:
            analysis: Análisis determinista de la consulta.
            query: Consulta normalizada.

        Returns:
            Sección a filtrar, o ``None`` si la búsqueda debe ser abierta.
        """
        if len(analysis.sections) != 1:
            return None
        # Una consulta general sin afiliación mantiene la búsqueda abierta; con
        # una afiliación detectada, el filtro de sección es seguro y mejora la
        # precisión ("proyectos del grupo X").
        if not analysis.researcher_names and not analysis.affiliations:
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
        """Indica si algún fragmento cubre el tema de la consulta.

        Se usa para el cortocircuito de preguntas negativas: si la consulta
        niega algo y ningún fragmento menciona su tema, se responde sin gastar
        generación. La comprobación es en dos pasos:

        1. La frase temática completa ("computación cuántica", "capital de
           Francia") debe aparecer en algún fragmento. Es la señal fuerte.
        2. Si la frase no aparece literalmente, se exige que un mismo fragmento
           cubra al menos dos términos de contenido (o uno, si la consulta solo
           tiene uno). Así una coincidencia incidental —"computación" suelto—
           no activa una generación inútil de ~4.000 tokens.

        Si la consulta no tiene términos de contenido, devuelve True para no
        producir falsos negativos.
        """
        phrases = theme_phrases(query)
        if phrases:
            phrase = phrases[0]
            if any(phrase in fold_text(chunk.content) for chunk in chunks):
                return True
        words = self._content_words(self._normalizer.normalize(query))
        if not words:
            return True
        required = min(2, len(words))
        return any(self._coverage(chunk, words) >= required for chunk in chunks)

    def _expand_query(self, query: str) -> str:
        """Añade sinónimos de temas para la búsqueda, sin tocar el prompt."""
        folded = fold_text(query)
        additions: list[str] = []
        for theme, synonyms in QUERY_SYNONYMS.items():
            if re.search(rf"\b{re.escape(theme)}\b", folded):
                additions.extend(synonyms)
        if not additions:
            return query
        return f"{query} {' '.join(dict.fromkeys(additions))}"

    @staticmethod
    def _diversify_by_author(
        chunks: list[Chunk],
        limit: int,
        content_words: set[str],
    ) -> list[Chunk]:
        """Prioriza fragmentos de autores distintos en consultas generales.

        Sin esto, un autor con muchos fragmentos puede ocupar todo el top-k y
        ocultar a otros investigadores relevantes. No añade tokens: reordena la
        misma lista de candidatos. Un autor solo entra en la primera pasada si
        su fragmento comparte algún término con la consulta; así no se añaden
        autores por el simple hecho de tener muchos fragmentos.
        """
        first: list[Chunk] = []
        rest: list[Chunk] = []
        seen: set[str] = set()
        for chunk in chunks:
            author = fold_text(chunk.author)
            relevant = not content_words or RetrievalService._coverage(
                chunk, content_words
            )
            if author not in seen and relevant:
                seen.add(author)
                first.append(chunk)
            else:
                rest.append(chunk)
        return (first + rest)[:limit]

    def _search_multi_topic(
        self,
        topics: tuple[str, ...],
        content_words: set[str],
        affiliations: tuple[str, ...] = (),
        limit: int | None = None,
    ) -> list[Chunk]:
        """Recupera por cada tema y prioriza fragmentos que cubren varios temas.

        En consultas relacionales ("X y además Y") une los candidatos de cada
        tema y ordena por *cobertura*: los fragmentos que mencionan más términos
        de contenido de la consulta (p. ej. "aprendizaje automático" y "salud
        pública") van primero. El contexto final sigue acotado a ``top_k_final``,
        por lo que el costo de tokens no crece.
        """
        seen: dict[tuple[str, str, str], Chunk] = {}
        for topic in topics:
            topic_query = self._expand_query(topic)
            topic_vector = self._embedding_provider.embed_query(topic_query)
            for chunk in self._vector_store.search(
                query_text=topic_query,
                query_vector=topic_vector,
                top_k=max(self._top_k_retrieval, 50),
                affiliations=affiliations or None,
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
        return chunks[: (limit or self._top_k_final)]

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
