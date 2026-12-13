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
    r"\bcu[aá]nt[oa]s?\b|\bn[uú]mero de\b"
    r"|\bqui[eé]n (?:tiene|ha|hab[ií]a|registra|posee|publicado|realizado|desarrollado) (?:m[aá]s|menos)\b"
    r"|\b(?:m[aá]s|menos)\s+(?:art[ií]culos?|proyectos?|libros?|publicaciones?)\b"
    r"|\bcompara(?:r|ci[oó]n)?\b|\bcantidad de\b",
    re.IGNORECASE,
)
# Un conteo "puro" no pide además una lista, un resumen o un enlace. En esos
# casos se puede responder sin LLM y con cero tokens.
_NON_COUNT_INTENT_RE = re.compile(
    r"\b(cu[aá]les|lista|enumera|resume|resumen|enlace|url|link|muestra)\b",
    re.IGNORECASE,
)
_SUMMARY_QUESTION_RE = re.compile(
    r"\b(resume|resumen|trayectoria|perfil)\b", re.IGNORECASE
)
_LINK_QUESTION_RE = re.compile(
    r"\b(enlace|url|link)\b"
    r"|dame\s+la\s+hoja\s+de\s+vida"
    r"|cu[aá]l\s+es\s+la\s+hoja\s+de\s+vida",
    re.IGNORECASE,
)
_CITATION_RE = re.compile(r"[\[【]\s*(\d{1,2})(?:\s*†[^\]】]*)?\s*[\]】]")
_FULLWIDTH_CITATION_RE = re.compile(r"【\s*(\d{1,2})(?:\s*†[^】]*)?\s*】")


def is_count_question(query: str) -> bool:
    """Indica si la consulta pide un total o una comparación de cifras."""
    return bool(_COUNT_QUESTION_RE.search(query))


def is_pure_count_question(query: str) -> bool:
    """Indica si la consulta solo pide cifras, sin lista, resumen ni enlace."""
    return is_count_question(query) and not _NON_COUNT_INTENT_RE.search(query)


def is_summary_question(query: str) -> bool:
    """Indica si la consulta pide un resumen o una trayectoria."""
    return bool(_SUMMARY_QUESTION_RE.search(query))


def is_link_question(query: str) -> bool:
    """Indica si la consulta pide el enlace o la URL de una hoja de vida."""
    return bool(_LINK_QUESTION_RE.search(query))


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
    force_count: bool = False,
) -> str:
    """Compone los conteos deterministas para preguntas de total o comparación.

    Args:
        query: Consulta original del usuario.
        analysis: Análisis determinista con nombres y secciones detectados.
        counter: Contador de registros; ``None`` desactiva la función.
        force_count: Fuerza el conteo aunque la consulta no repita el verbo
            ("¿Y Olena?"). Se usa en seguimientos multi-turno.

    Returns:
        Bloque de hechos verificados, o cadena vacía si la consulta no pide un
        conteo o la sección no es contable.
    """
    if counter is None or not (force_count or _COUNT_QUESTION_RE.search(query)):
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


_FACT_LINE_RE = re.compile(
    r"^- (?P<author>.+): (?P<total>\d+) registros? en la sección "
    r"(?P<section>[a-z_]+)$",
    re.MULTILINE,
)
# Los resúmenes usan una línea legible por autor ("- Ana: 314 artículos,
# 5 proyectos") en lugar del formato canónico de conteo. Se parsean aparte para
# que la comprobación de cifras también cubra los resúmenes.
_SUMMARY_LINE_RE = re.compile(r"^- (?P<author>.+): (?P<counts>.+)$", re.MULTILINE)
_SUMMARY_COUNT_RE = re.compile(
    r"(?P<total>\d+)\s+(?P<label>artículos?|proyectos?|libros?)"
)
_SUMMARY_SECTIONS = {
    "artículo": "articulos",
    "artículos": "articulos",
    "proyecto": "proyectos",
    "proyectos": "proyectos",
    "libro": "libros",
    "libros": "libros",
}


def _number_present(answer: str, total: int) -> bool:
    """Indica si ``total`` aparece como número completo, no como subcadena.

    Sin los límites, el total 31 se daría por presente en "314" o "131", y el
    total 1 en "11", dejando pasar un conteo incorrecto.
    """
    return re.search(rf"(?<!\d){total}(?!\d)", answer) is not None


def _summary_rows(facts: str) -> list[tuple[str, int, str]]:
    """Extrae las cifras de un bloque de resumen legible."""
    rows: list[tuple[str, int, str]] = []
    for line in _SUMMARY_LINE_RE.finditer(facts):
        author = line.group("author")
        for match in _SUMMARY_COUNT_RE.finditer(line.group("counts")):
            rows.append(
                (
                    author,
                    int(match.group("total")),
                    _SUMMARY_SECTIONS[match.group("label")],
                )
            )
    return rows

_SECTION_LABELS = {
    "articulos": "artículos",
    "proyectos": "proyectos",
    "libros": "libros",
}

_SECTION_SINGULAR = {
    "articulos": "artículo",
    "proyectos": "proyecto",
    "libros": "libro",
}


def enforce_verified_counts(answer: str, facts: str) -> str:
    """Garantiza que la respuesta use las cifras oficiales de ``facts``.

    El modelo puede ignorar el bloque DATOS VERIFICADOS y contar solo los
    fragmentos del contexto (por ejemplo, 31 en vez de 314). Cuando falta
    alguna cifra oficial se responde con una frase determinista construida a
    partir del conteo completo, en lugar de devolver un total incorrecto.

    Args:
        answer: Respuesta generada por el modelo.
        facts: Bloque de hechos verificados (vacío si no hay conteo).

    Returns:
        La respuesta original si incluye todas las cifras, o una frase con los
        totales oficiales.
    """
    rows = [
        (match.group("author"), int(match.group("total")), match.group("section"))
        for match in _FACT_LINE_RE.finditer(facts)
    ]
    summary = False
    if not rows:
        rows = _summary_rows(facts)
        summary = bool(rows)
    if not rows:
        return answer
    if all(_number_present(answer, total) for _, total, _ in rows):
        return answer

    def _label(section: str, total: int) -> str:
        if total == 1:
            return _SECTION_SINGULAR.get(section, section)
        return _SECTION_LABELS.get(section, section)

    authors = {author for author, _, _ in rows}
    if summary and len(authors) == 1:
        author = rows[0][0]
        counts = "; ".join(
            f"{total} {_label(section, total)}" for _, total, section in rows
        )
        return f"Según la hoja de vida completa, {author} tiene {counts}."

    if len(rows) == 1:
        author, total, section = rows[0]
        verb = "registrado" if total == 1 else "registrados"
        return (
            f"Según la hoja de vida completa, {author} tiene {total} "
            f"{_label(section, total)} {verb}."
        )
    parts = "; ".join(
        f"{author} tiene {total} {_label(section, total)} "
        f"{'registrado' if total == 1 else 'registrados'}"
        for author, total, section in rows
    )
    return f"Según las hojas de vida completas: {parts}."


def build_count_answer(facts: str, citation_count: int = 0) -> str:
    """Construye una respuesta breve y verificable a partir de los hechos.

    Se usa para responder conteos y comparaciones sin llamar al LLM. Las citas
    ``[n]`` solo se añaden cuando hay una fuente por cada fila, de modo que
    ``sources[n - 1]`` siempre corresponde al investigador citado.

    Args:
        facts: Bloque de hechos con una línea por investigador.
        citation_count: Número de fuentes disponibles, en el mismo orden.

    Returns:
        Respuesta determinista, o cadena vacía si no hay hechos.
    """
    rows = [
        (match.group("author"), int(match.group("total")), match.group("section"))
        for match in _FACT_LINE_RE.finditer(facts)
    ]
    if not rows:
        return ""

    def _label(section: str) -> str:
        return _SECTION_LABELS.get(section, section)

    def _count(section: str, total: int) -> str:
        if total == 1:
            return f"1 {_SECTION_SINGULAR.get(section, section)} registrado"
        return f"{total} {_label(section)} registrados"

    def _mark(position: int) -> str:
        return f" [{position}]" if 0 < position <= citation_count else ""

    if len(rows) == 1:
        author, total, section = rows[0]
        return f"{author} tiene {_count(section, total)}{_mark(1)} según su hoja de vida."

    parts = "; ".join(
        f"{author} tiene {_count(section, total)}{_mark(position)}"
        for position, (author, total, section) in enumerate(rows, start=1)
    )
    answer = f"Según las hojas de vida completas: {parts}."
    sections = {section for _, _, section in rows}
    totals = [total for _, total, _ in rows]
    if len(sections) == 1 and len(set(totals)) == len(totals):
        winner_index = totals.index(max(totals))
        winner = rows[winner_index][0]
        answer += f" Por tanto, {winner} tiene más{_mark(winner_index + 1)}."
    return answer


def summary_facts(
    analysis: QueryAnalysis,
    counter: RecordCounter | None,
) -> str:
    """Devuelve los totales oficiales que debe incluir un resumen.

    Args:
        analysis: Análisis con un único investigador.
        counter: Contador de registros.

    Returns:
        Bloque de hechos con artículos, proyectos y libros, o cadena vacía.
    """
    if counter is None or len(analysis.researcher_names) != 1:
        return ""
    author = analysis.researcher_names[0]
    parts: list[str] = []
    for section in (Section.ARTICULOS, Section.PROYECTOS, Section.LIBROS):
        total = counter.count(author, section)
        if total:
            label = (
                _SECTION_SINGULAR[section.value]
                if total == 1
                else _SECTION_LABELS[section.value]
            )
            parts.append(f"{total} {label}")
    if not parts:
        return ""
    return f"- {author}: " + ", ".join(parts)


def has_citations(answer: str) -> bool:
    """Indica si la respuesta contiene al menos un marcador ``[n]``."""
    return bool(_CITATION_RE.search(answer))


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


def align_citations(answer: str, chunks: list[Chunk]) -> tuple[str, list[Chunk]]:
    """Renumera las citas para que sigan apuntando a su fragmento.

    Los marcadores ``[n]`` se refieren a la posición del fragmento en el
    contexto numerado. Al devolver solo los fragmentos citados, los índices se
    desplazan y el frontend, que enlaza ``[n]`` con ``sources[n - 1]``, abriría
    una hoja de vida equivocada. Aquí se renumeran los marcadores en el mismo
    orden en que se conservan los fragmentos.

    Args:
        answer: Respuesta del modelo, ya con las citas normalizadas a ``[n]``.
        chunks: Fragmentos incluidos en el prompt, en su orden original.

    Returns:
        La respuesta con citas renumeradas y la lista de fragmentos citados en
        el mismo orden. Si no hay citas válidas, se devuelve la respuesta tal
        cual con todos los fragmentos (fallback sin desplazamiento).
    """
    cited = sorted(
        {
            int(number)
            for number in _CITATION_RE.findall(answer)
            if 1 <= int(number) <= len(chunks)
        }
    )
    if not cited:
        return answer, chunks

    renumber = {old: new for new, old in enumerate(cited, start=1)}

    def _rewrite(match: re.Match[str]) -> str:
        number = int(match.group(1))
        if number in renumber:
            return f"[{renumber[number]}]"
        return match.group(0)

    aligned = _CITATION_RE.sub(_rewrite, answer)
    return aligned, [chunks[position - 1] for position in cited]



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
