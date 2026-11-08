"""Token usage value object.

Captures the number of tokens consumed by the last LLM call so the system can
measure and verify the per-query token budget (METODOS_OPTIMIZACION.md).
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class TokenUsage:
    """Tokens de entrada y salida de una llamada al modelo.

    Attributes:
        prompt_tokens: Tokens del prompt (instrucción + contexto + historial).
        completion_tokens: Tokens de la respuesta generada.
    """

    prompt_tokens: int = 0
    completion_tokens: int = 0

    @property
    def total_tokens(self) -> int:
        """Suma de tokens de entrada y salida."""
        return self.prompt_tokens + self.completion_tokens
