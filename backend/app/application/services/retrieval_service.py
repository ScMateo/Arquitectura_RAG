"""Retrieval service: orchestrates the retrieval flow (REQUISITOS_RECUPERACION.md)."""

from ...domain.entities.chunk import Chunk
from ...domain.interfaces.embedding_provider import IEmbeddingProvider
from ...domain.interfaces.normalizer import INormalizer
from ...domain.interfaces.query_analyzer import IQueryAnalyzer
from ...domain.interfaces.reranker import IReranker
from ...domain.interfaces.vector_store import IVectorStore
from ...domain.value_objects.query_analysis import QueryAnalysis
from ...domain.value_objects.query_type import QueryType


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

        chunks = self._vector_store.search(
            query_text=normalized,
            query_vector=query_vector,
            authors=authors or None,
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
