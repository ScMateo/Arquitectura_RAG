"""LLM provider port (ILLMProvider).

Implemented by GeminiAdapter and GroqAdapter. Covers query analysis and
generation, including streaming. Both generation methods return the usage of
that specific call so concurrent requests never share accounting state.
"""

from typing import Protocol

from ..value_objects.llm_response import LLMResponse, LLMStream
from ..value_objects.query_analysis import QueryAnalysis


class ILLMProvider(Protocol):
    """Puerto de acceso al modelo de lenguaje."""

    def analyze_query(self, query: str) -> QueryAnalysis:
        """Analiza una consulta mediante salida estructurada (HU-04/05).

        Args:
            query: Consulta en lenguaje natural.

        Returns:
            Análisis con el tipo de consulta y, si aplica, el investigador.
        """
        ...

    def generate(self, prompt: str) -> LLMResponse:
        """Genera una respuesta completa a partir de un prompt.

        Args:
            prompt: Prompt con instrucción, contexto e historial.

        Returns:
            Texto generado y consumo de tokens de esta llamada.
        """
        ...

    def stream(self, prompt: str) -> LLMStream:
        """Genera una respuesta de manera incremental.

        Args:
            prompt: Prompt con instrucción, contexto e historial.

        Returns:
            Flujo iterable de porciones de texto; su atributo ``usage`` queda
            disponible al consumirlo por completo.
        """
        ...
