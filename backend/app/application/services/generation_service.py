"""Generation service: composes the prompt and invokes the LLM."""

from collections.abc import Iterator

from ...core.constants import INSUFFICIENT_ANSWER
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
    "conocimiento externo; no inventes datos, años ni títulos que no aparezcan "
    "en el contexto. Si el contexto contiene información relacionada con la "
    "pregunta, responde de forma concreta, indica el investigador y la sección "
    "de donde proviene y cita el fragmento que sustenta cada afirmación con su "
    "número entre corchetes (por ejemplo [1] o [3]); no uses otros formatos de "
    "cita. Si el prompt incluye DATOS VERIFICADOS, úsalos como cifra oficial "
    "para totales y comparaciones y no los recalcules a partir de los "
    "fragmentos; esas cifras no se citan con corchetes, solo se citan los "
    "fragmentos del CONTEXTO. Si el contexto está vacío o no guarda relación "
    f"con la pregunta, responde exactamente con esta frase y nada más: «{INSUFFICIENT_ANSWER}»"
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
        self._last_context: list[Chunk] = []

    def generate(
        self,
        query: str,
        context: list[Chunk],
        history: list[Message],
        facts: str = "",
    ) -> str:
        prompt = self._build_prompt(query, context, history, facts)
        return self._llm_provider.generate(prompt)

    def generate_stream(
        self,
        query: str,
        context: list[Chunk],
        history: list[Message],
        facts: str = "",
    ) -> Iterator[str]:
        """Genera la respuesta de forma incremental (streaming)."""
        prompt = self._build_prompt(query, context, history, facts)
        yield from self._llm_provider.stream(prompt)

    def usage(self) -> TokenUsage:
        """Consumo de tokens de la última respuesta generada."""
        return self._llm_provider.usage()

    def used_context(self) -> list[Chunk]:
        """Fragmentos que realmente entraron en el último prompt.

        El presupuesto de tokens puede descartar fragmentos recuperados; solo
        los incluidos sustentan la respuesta y, por tanto, las citas ``[n]``.
        """
        return list(self._last_context)

    def _build_prompt(
        self,
        query: str,
        context: list[Chunk],
        history: list[Message],
        facts: str = "",
    ) -> str:
        context_text, included = self._format_context(context)
        self._last_context = included
        history_text = "\n".join(
            f"{message.role.value}: {message.content}" for message in history
        )
        facts_block = (
            "DATOS VERIFICADOS (cifras oficiales sobre la hoja de vida completa; "
            f"no son fragmentos citables):\n{facts}\n\n"
            if facts
            else ""
        )
        return (
            f"{self._system_instruction}\n\n"
            f"{facts_block}"
            f"CONTEXTO:\n{context_text}\n\n"
            f"HISTORIAL:\n{history_text}\n\n"
            f"PREGUNTA: {query}\n"
            "Respuesta:"
        )

    def _format_context(self, context: list[Chunk]) -> tuple[str, list[Chunk]]:
        """Formatea el contexto respetando el presupuesto de tokens.

        Los fragmentos llegan en orden de relevancia; se incluyen mientras quepan
        en ``max_context_tokens``. El primero se incluye siempre para no enviar
        un contexto vacío cuando un único fragmento supera el presupuesto.

        Returns:
            El texto del contexto y los fragmentos efectivamente incluidos, en
            el mismo orden con el que se numeran en el prompt.
        """
        blocks: list[str] = []
        included: list[Chunk] = []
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
            included.append(chunk)
            used += cost
        return "\n".join(blocks), included
