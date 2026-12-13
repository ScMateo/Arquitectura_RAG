"""Directorio determinista de afiliaciones (HU-05 sin LLM).

Resuelve preguntas del tipo "¿quiénes pertenecen al grupo X?" leyendo el CSV
de metadatos, no el índice vectorial. El coste depende del número de
investigadores (una vez cargados), no del número de fragmentos indexados, así
que se mantiene barato al escalar el corpus completo.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Sequence

from ...core.constants import QUERY_STOPWORDS
from ...domain.interfaces.metadata_provider import IMetadataProvider
from ...domain.value_objects.cvlac_url import CvLACUrl
from ...domain.value_objects.query_analysis import QueryAnalysis
from ...domain.value_objects.researcher_metadata import ResearcherMetadata
from ..dto.chat import SourceDTO

# Preguntas de pertenencia explícita ("¿quiénes integran el grupo X?").
_MEMBER_RE = re.compile(
    r"\b(pertenec\w*|integran\w*|integrantes?|miembros?|adscrit\w*|vinculad\w*)\b"
)
# Preguntas por personas ("¿qué investigadores...?").
_WHO_RE = re.compile(r"\b(qui[eé]n(es)?|investigador(es|a)?)\b")

# Palabras que acompañan a una consulta de pertenencia y no indican un tema.
_AFFILIATION_STOPWORDS = QUERY_STOPWORDS | frozenset(
    {
        "grupo",
        "grupos",
        "departamento",
        "departamentos",
        "pertenecen",
        "pertenece",
        "integrantes",
        "integran",
        "miembros",
        "adscritos",
        "vinculados",
        "trabajan",
        "trabaja",
        "investigacion",
        "investigaciones",
        "registrados",
        "indexados",
        "corpus",
        "trabajado",
        "trabajando",
        "realizado",
        "desarrollado",
    }
)

# Tope de nombres y fuentes devueltos en una respuesta de listado.
MAX_LISTED = 30
_WORD_RE = re.compile(r"[a-z0-9]+")


def _fold(text: str) -> str:
    normalized = unicodedata.normalize("NFD", text)
    return "".join(
        char for char in normalized if unicodedata.category(char) != "Mn"
    ).lower()


class AffiliationDirectory:
    """Resuelve integrantes de un departamento o grupo desde los metadatos."""

    def __init__(self, provider: IMetadataProvider | None) -> None:
        self._provider = provider
        self._by_name: dict[str, ResearcherMetadata] | None = None

    def sources_for_names(self, names: Sequence[str]) -> list[SourceDTO]:
        """Devuelve una fuente CvLAC por investigador, sin buscar fragmentos.

        Se usa en respuestas de conteo determinista: la cifra sale de la hoja
        completa, así que enlazar su CvLAC es más honesto que listar fragmentos
        no citados. Aprovecha un índice de nombres construido una sola vez.
        """
        if self._provider is None or not names:
            return []
        lookup = self._name_lookup()
        sources: list[SourceDTO] = []
        seen: set[str] = set()
        for name in names:
            key = " ".join(_fold(name).split())
            researcher = lookup.get(key)
            if researcher is None or researcher.researcher_id in seen:
                continue
            seen.add(researcher.researcher_id)
            sources.append(self.source_for(researcher))
        return sources

    def _name_lookup(self) -> dict[str, ResearcherMetadata]:
        if self._by_name is None:
            self._by_name = {
                " ".join(_fold(researcher.name).split()): researcher
                for researcher in (self._provider.list_researchers() if self._provider else [])
                if researcher.name
            }
        return self._by_name

    def build_listing(
        self,
        query: str,
        analysis: QueryAnalysis,
    ) -> tuple[str, list[SourceDTO]] | None:
        """Construye una respuesta de listado si la consulta lo pide.

        Args:
            query: Consulta original del usuario.
            analysis: Análisis con las afiliaciones detectadas.

        Returns:
            ``(respuesta, fuentes)`` o ``None`` si no es una consulta de
            pertenencia o no hay metadatos para resolverla.
        """
        if self._provider is None or not analysis.affiliations:
            return None
        if not self._is_listing(query, analysis):
            return None
        researchers = self._researchers(analysis.affiliations)
        if not researchers:
            return None
        return self._render(analysis.affiliations, researchers)

    def _is_listing(self, query: str, analysis: QueryAnalysis) -> bool:
        folded = _fold(query)
        if analysis.sections:
            return False
        remainder = folded
        for affiliation in analysis.affiliations:
            remainder = remainder.replace(_fold(affiliation), " ")
        words = {word for word in _WORD_RE.findall(remainder) if len(word) >= 4}
        thematic = words.difference(_AFFILIATION_STOPWORDS)
        # Un listado puro solo habla de pertenencia. Si además pide un tema
        # ("integrantes que han trabajado en educación"), debe pasar por
        # recuperación y aplicar la condición temática.
        if _MEMBER_RE.search(folded):
            return not thematic
        if not _WHO_RE.search(folded):
            return False
        return not thematic

    def _researchers(
        self, affiliations: Sequence[str]
    ) -> list[ResearcherMetadata]:
        if self._provider is None:
            return []
        found: dict[str, ResearcherMetadata] = {}
        for affiliation in affiliations:
            for researcher in self._provider.list_by_affiliation(affiliation):
                found.setdefault(researcher.researcher_id, researcher)
        return sorted(
            found.values(),
            key=lambda item: (item.name.casefold(), item.researcher_id),
        )

    def researchers_for_affiliations(
        self, affiliations: Sequence[str]
    ) -> list[ResearcherMetadata]:
        """Expone los integrantes para filtros temáticos deterministas."""
        return self._researchers(affiliations)

    @staticmethod
    def _render(
        affiliations: Sequence[str],
        researchers: Sequence[ResearcherMetadata],
    ) -> tuple[str, list[SourceDTO]]:
        total = len(researchers)
        listed = list(researchers)[:MAX_LISTED]
        if len(affiliations) == 1:
            scope = f"La afiliación «{affiliations[0]}» reúne"
        else:
            joined = "» y «".join(affiliations)
            scope = f"Las afiliaciones «{joined}» reúnen"
        names = ", ".join(
            " ".join(researcher.name.split()) or researcher.researcher_id
            for researcher in listed
        )
        answer = f"{scope} {total} investigador{'es' if total != 1 else ''}: {names}."
        if total > len(listed):
            answer += f" Hay {total - len(listed)} más en el corpus."
        sources = [
            AffiliationDirectory.source_for(researcher) for researcher in listed
        ]
        return answer, sources

    @staticmethod
    def source_for(researcher: ResearcherMetadata) -> SourceDTO:
        parts: list[str] = []
        if researcher.departamentos:
            parts.append("Departamento: " + ", ".join(researcher.departamentos))
        if researcher.grupos:
            parts.append("Grupo: " + ", ".join(researcher.grupos))
        return SourceDTO(
            author=" ".join(researcher.name.split()) or researcher.researcher_id,
            section="identificacion",
            url=CvLACUrl.for_researcher(researcher.researcher_id).value,
            excerpt=" · ".join(parts),
            researcher_id=researcher.researcher_id,
            departamentos=list(researcher.departamentos),
            grupos=list(researcher.grupos),
        )
