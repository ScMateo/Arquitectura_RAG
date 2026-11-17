"""Generation service: composes the prompt and invokes the LLM."""

from collections.abc import Iterator

from ...domain.entities.chunk import Chunk
from ...domain.entities.message import Message
from ...domain.interfaces.llm_provider import ILLMProvider
from ...domain.value_objects.token_usage import TokenUsage

# Rough token estimate for the context budget. Spanish text averages ~4 chars
# per token; a conservative divisor keeps the prompt under the real limit.
_CHARS_PER_TOKEN = 4

_SYSTEM_INSTRUCTION = (
    "Eres un analista académico que responde preguntas sobre hojas de vida "
    "CvLAC. Responde usando exclusivamente el contexto proporcionado y no uses "
    "conocimiento externo. Si el contexto contiene información relacionada con "
    "la pregunta, responde de forma concreta e indica el investigador y la "
    "sección de donde proviene. Declara que la información es insuficiente "
    "únicamente si el contexto está vacío o no guarda relación con la pregunta."
)


class GenerationService:
    """Compone el prompt y genera la respuesta a partir del contexto."""

    def __init__(
        self,
        llm_provider: ILLMProvider,
        system_instruction: str = _SYSTEM_INSTRUCTION,
        max_context_tokens: int | None = None,
    ) -> None:
        self._llm_provider = llm_provider
        self._system_instruction = system_instruction
        self._max_context_tokens = max_context_tokens

    def generate(
        self,
        query: str,
        context: list[Chunk],
        history: list[Message],
    ) -> str:
        prompt = self._build_prompt(query, context, history)
        return self._llm_provider.generate(prompt)

    def generate_stream(
        self,
        query: str,
        context: list[Chunk],
        history: list[Message],
    ) -> Iterator[str]:
        """Genera la respuesta de forma incremental (streaming)."""
        prompt = self._build_prompt(query, context, history)
        yield from self._llm_provider.stream(prompt)

    def usage(self) -> TokenUsage:
        """Consumo de tokens de la última respuesta generada."""
        return self._llm_provider.usage()

    def _build_prompt(
        self,
        query: str,
        context: list[Chunk],
        history: list[Message],
    ) -> str:
        context_text = self._format_context(context)
        history_text = "\n".join(
            f"{message.role.value}: {message.content}" for message in history
        )
        return (
            f"{self._system_instruction}\n\n"
            f"CONTEXTO:\n{context_text}\n\n"
            f"HISTORIAL:\n{history_text}\n\n"
            f"PREGUNTA: {query}\n"
            "Respuesta:"
        )

    def _format_context(self, context: list[Chunk]) -> str:
        """Formatea el contexto respetando el presupuesto de tokens.

        Los fragmentos llegan en orden de relevancia; se incluyen mientras quepan
        en ``max_context_tokens``. El primero se incluye siempre para no enviar
        un contexto vacío cuando un único fragmento supera el presupuesto.
        """
        blocks: list[str] = []
        used = 0
        for index, chunk in enumerate(context, start=1):
            block = (
                f"[{index}] (Investigador: {chunk.author} | "
                f"Sección: {chunk.section.value})\n{chunk.content}"
            )
            cost = max(1, len(block) // _CHARS_PER_TOKEN)
            if (
                self._max_context_tokens is not None
                and blocks
                and used + cost > self._max_context_tokens
            ):
                break
            blocks.append(block)
            used += cost
        return "\n".join(blocks)
