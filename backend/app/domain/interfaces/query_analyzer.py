"""Query analyzer port (IQueryAnalyzer).

Decouples query classification from the LLM so it can be implemented by a
deterministic, token-free analyzer (the default) or by an LLM-backed one as a
fallback for ambiguous queries (METODOS_OPTIMIZACION.md).
"""

from typing import Protocol

from ..value_objects.query_analysis import QueryAnalysis


class IQueryAnalyzer(Protocol):
    """Puerto de análisis de consulta (intención, entidades, secciones)."""

    def analyze(self, query: str) -> QueryAnalysis:
        """Analiza una consulta ya normalizada.

        Args:
            query: Consulta normalizada.

        Returns:
            Análisis con tipo, investigadores mencionados, secciones y negación.
        """
        ...
