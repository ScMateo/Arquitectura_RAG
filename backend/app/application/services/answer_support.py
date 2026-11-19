"""Answer support helpers for the chat use case.

Keeps citation selection, deterministic facts and the no-generation refusal out
of the orchestration file, so the use case stays focused on the flow.
"""

from __future__ import annotations

import re

from ...core.constants import INSUFFICIENT_ANSWER
from ...domain.entities.chunk import Chunk
from ...domain.value_objects.query_analysis import QueryAnalysis
from ...domain.value_objects.section import Section
from .record_counter import RecordCounter

# Questions that ask for a total or a comparison need a deterministic count:
# the prompt context is bounded and would yield a partial (wrong) figure.
_COUNT_QUESTION_RE = re.compile(
    r"\bcu[aá]nt[oa]s?\b|\bn[uú]mero de\b|\bqui[eé]n tiene m[aá]s\b",
    re.IGNORECASE,
)
_CITATION_RE = re.compile(r"[\[【]\s*(\d{1,2})(?:\s*†[^\]】]*)?\s*[\]】]")
_FULLWIDTH_CITATION_RE = re.compile(r"【\s*(\d{1,2})(?:\s*†[^】]*)?\s*】")


def normalize_citations(answer: str) -> str:
    """Unifica las citas a ``[n]`` para que el frontend las enlace.

    Algunos proveedores emiten corchetes de ancho completo (``【1】``) o añaden
    el rango de líneas (``【1†L1-L4】``). El frontend solo enlaza ``[n]``, así
    que se normaliza la respuesta antes de devolverla.
    """
    return _FULLWIDTH_CITATION_RE.sub(r"[\1]", answer)


def verified_facts(
    query: str,
    analysis: QueryAnalysis,
    counter: RecordCounter | None,
) -> str:
    """Compone los conteos deterministas para preguntas de total o comparación.

    Args:
        query: Consulta original del usuario.
        analysis: Análisis determinista con nombres y secciones detectados.
        counter: Contador de registros; ``None`` desactiva la función.

    Returns:
        Bloque de hechos verificados, o cadena vacía si la consulta no pide un
        conteo o la sección no es contable.
    """
    if counter is None or not _COUNT_QUESTION_RE.search(query):
        return ""
    if len(analysis.sections) != 1 or not analysis.researcher_names:
        return ""
    section = analysis.sections[0]
    counts = counter.count_many(analysis.researcher_names, section)
    if not counts:
        return ""
    return "\n".join(
        f"- {author}: {total} {'registro' if total == 1 else 'registros'} "
        f"en la sección {section.value}"
        for author, total in counts.items()
    )


def cited_chunks(answer: str, chunks: list[Chunk]) -> list[Chunk]:
    """Conserva solo los fragmentos que la respuesta citó con ``[n]``.

    Si el modelo no citó ninguno, se devuelven todos los enviados para no dejar
    la respuesta sin fuentes.
    """
    cited = {int(number) for number in _CITATION_RE.findall(answer)}
    selected = [
        chunk for position, chunk in enumerate(chunks, start=1) if position in cited
    ]
    return selected or chunks


def insufficient_answer(
    analysis: QueryAnalysis,
    section: Section | None = None,
    counter: RecordCounter | None = None,
) -> str:
    """Mensaje de rechazo sin generación (HU-04-5).

    Si la consulta nombra a un investigador concreto, la ausencia de fragmentos
    se refiere a esa consulta y no a todo el corpus. Con ``counter`` se distingue
    además entre una hoja de vida ausente y una sección vacía, para no afirmar
    que falta el investigador cuando solo falta la sección pedida.

    Args:
        analysis: Análisis determinista con nombres y secciones detectados.
        section: Sección aplicada como filtro nativo, si la hubo.
        counter: Contador con acceso a las hojas indexadas; ``None`` desactiva
            la comprobación de existencia.

    Returns:
        Mensaje de rechazo adecuado al alcance de la consulta.
    """
    if len(analysis.researcher_names) != 1:
        return INSUFFICIENT_ANSWER
    raw_name = analysis.researcher_names[0]
    name = " ".join(raw_name.split())
    if counter is not None and not counter.has_cv(raw_name):
        return f"No se encontró la hoja de vida de {name} en el corpus indexado."
    if section is not None:
        return (
            f"No se encontraron registros de {name} en la sección "
            f"{section.value} de su hoja de vida indexada."
        )
    return (
        f"No se encontraron registros de {name} para esa consulta "
        "en su hoja de vida indexada."
    )
