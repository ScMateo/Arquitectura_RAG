"""Generation service: composes the prompt and invokes the LLM.

El servicio no guarda estado de la última llamada. Cada ``generate`` devuelve
un ``GenerationResult`` con su texto, sus fragmentos y su consumo; cada
``generate_stream`` devuelve un flujo que expone el mismo resultado al
terminar. Así dos peticiones concurrentes no pueden intercambiar contexto ni
métricas.
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field

from ...core.constants import INSUFFICIENT_ANSWER
from ...domain.entities.chunk import Chunk
from ...domain.entities.message import Message
from ...domain.interfaces.llm_provider import ILLMProvider
from ...domain.value_objects.llm_response import LLMStream
from ...domain.value_objects.token_usage import TokenUsage

# Rough token estimate for the context budget. Spanish prose averages ~4
# chars/token, but CvLAC text mixes prose with identifiers, years and acronyms
# that tokenize denser. Un divisor menor (3) reduce el prompt, pero cambia el
# número de fragmentos incluidos y exige revalidar las respuestas generativas;
# se mantiene 4 hasta poder repetir esa validación con cupo disponible.
_CHARS_PER_TOKEN = 4

_SYSTEM_INSTRUCTION = (
    "Eres un analista académico que responde preguntas sobre hojas de vida "
    "CvLAC. Responde usando exclusivamente el contexto proporcionado y no uses "
    "conocimiento externo; no inventes datos, años ni títulos que no aparezcan "
    "en el contexto. Si el contexto contiene información relacionada con la "
    "pregunta, responde de forma concreta: indica el investigador, la sección "
    "y el dato del fragmento que responde a la pregunta, y cita el fragmento "
    "que sustenta cada afirmación con su "
    "número entre corchetes (por ejemplo [1] o [3]); no uses otros formatos de "
    "cita. Si el prompt incluye DATOS VERIFICADOS, úsalos como cifra oficial "
    "para totales y comparaciones, responde con esa cifra exacta y no la "
    "recalcules ni la sustituyas por un conteo de los fragmentos; esas cifras "
    "no se citan con corchetes, solo se citan los "
    "fragmentos del CONTEXTO. No atribuyas un tema a un investigador si el "
    "fragmento no contiene el término o un sinónimo directo; no infieras temas "
    "por asociación. Si la pregunta pide un resumen o trayectoria, incluye todas "
    "las cifras de DATOS VERIFICADOS. Si pide investigadores que cumplan una "
    "condición, enumera a todos los que aparezcan en el contexto y la cumplan; "
    "no omitas ninguno. No inventes títulos ni uses textos como «Otro libro "
    "publicado»; si el fragmento no trae el título, omítelo. Si el contexto está vacío o no guarda relación "
    f"con la pregunta, responde exactamente con esta frase y nada más: «{INSUFFICIENT_ANSWER}»"
)


@dataclass(frozen=True)
class GenerationResult:
    """Resultado completo de una generación.

    Attributes:
        text: Texto generado.
        used_context: Fragmentos que realmente entraron en el prompt.
        usage: Tokens consumidos por esta llamada.
    """

    text: str
    used_context: tuple[Chunk, ...] = ()
    usage: TokenUsage = field(default_factory=TokenUsage)


class GenerationStream:
    """Flujo incremental con su resultado asociado.

    Se consume como cualquier iterable de textos. Cuando termina, ``result``
    devuelve el texto completo, los fragmentos usados y el consumo de tokens de
    *esa* llamada.
    """

    def __init__(
        self,
        llm_stream: LLMStream,
        used_context: Sequence[Chunk],
    ) -> None:
        self._llm_stream = llm_stream
        self._used_context = tuple(used_context)
        self._finished = False

    def __iter__(self) -> Iterator[str]:
        yield from self._llm_stream
        self._finished = True

    @property
    def result(self) -> GenerationResult:
        if not self._finished:
            raise RuntimeError(
                "El flujo de generación debe consumirse completo antes de leer su resultado."
            )
        return GenerationResult(
            text=self._llm_stream.text,
            used_context=self._used_context,
            usage=self._llm_stream.usage,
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
        facts: str = "",
        scope: str = "",
    ) -> GenerationResult:
        """Genera una respuesta completa y devuelve su resultado por llamada."""
        prompt, included = self._build_prompt(query, context, history, facts, scope)
        response = self._llm_provider.generate(prompt)
        return GenerationResult(
            text=response.text,
            used_context=tuple(included),
            usage=response.usage,
        )

    def generate_stream(
        self,
        query: str,
        context: list[Chunk],
        history: list[Message],
        facts: str = "",
        scope: str = "",
    ) -> GenerationStream:
        """Genera una respuesta incremental con su resultado por llamada."""
        prompt, included = self._build_prompt(query, context, history, facts, scope)
        return GenerationStream(
            llm_stream=self._llm_provider.stream(prompt),
            used_context=included,
        )

    def _build_prompt(
        self,
        query: str,
        context: list[Chunk],
        history: list[Message],
        facts: str = "",
        scope: str = "",
    ) -> tuple[str, list[Chunk]]:
        context_text, included = self._format_context(context)
        history_text = "\n".join(
            f"{message.role.value}: {message.content}" for message in history
        )
        facts_block = (
            "DATOS VERIFICADOS (cifras oficiales sobre la hoja de vida completa; "
            f"no son fragmentos citables):\n{facts}\n\n"
            if facts
            else ""
        )
        scope_block = (
            "ALCANCE (los fragmentos pertenecen a esta afiliación; úsalo para "
            f"interpretar la pregunta):\n{scope}\n\n"
            if scope
            else ""
        )
        prompt = (
            f"{self._system_instruction}\n\n"
            f"{scope_block}"
            f"CONTEXTO:\n{context_text}\n\n"
            f"HISTORIAL:\n{history_text}\n\n"
            f"PREGUNTA: {query}\n"
            # Los hechos van al final, junto a la pregunta: con contextos largos
            # el modelo ignora con más facilidad un bloque colocado al principio.
            f"{facts_block}"
            "Respuesta:"
        )
        return prompt, included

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
