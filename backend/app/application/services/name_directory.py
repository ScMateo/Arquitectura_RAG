"""Resolución determinista de nombres parciales (sin LLM).

Cuando la consulta no contiene un nombre completo indexado, compara sus
palabras con los nombres canónicos del CSV de metadatos:

- una única coincidencia → se usa como filtro de autor para la búsqueda;
- varias coincidencias → se devuelve una lista de candidatos con su CvLAC para
  que el usuario elija, sin gastar generación.

El índice de nombres se construye una vez al arrancar; el coste por consulta es
lineal en el número de investigadores, no en el de fragmentos.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

from ...core.constants import QUERY_STOPWORDS
from ...domain.interfaces.metadata_provider import IMetadataProvider
from ...domain.value_objects.query_analysis import QueryAnalysis
from ...domain.value_objects.query_type import QueryType
from ...domain.value_objects.researcher_metadata import ResearcherMetadata
from ..dto.chat import SourceDTO
from .affiliation_directory import AffiliationDirectory

MAX_CANDIDATES = 5
_MIN_TOKEN_LENGTH = 3
_TOKEN_RE = re.compile(r"[a-z0-9]+")

# Palabras de la consulta que nunca forman parte de un nombre propio.
_IGNORED = QUERY_STOPWORDS | frozenset(
    {
        "quien",
        "quienes",
        "investigador",
        "investigadores",
        "publica",
        "publicado",
        "publicaciones",
        "articulo",
        "articulos",
        "proyecto",
        "proyectos",
        "formacion",
        "hoja",
        "vida",
        "perfil",
        "trabaja",
        "trabajan",
        "trabajado",
        "informacion",
        "datos",
        "cvlac",
        "grupo",
        "departamento",
    }
)


def _fold(text: str) -> str:
    normalized = unicodedata.normalize("NFD", text)
    return "".join(
        char for char in normalized if unicodedata.category(char) != "Mn"
    ).lower()


def _tokens(text: str) -> tuple[str, ...]:
    return tuple(
        token
        for token in _TOKEN_RE.findall(_fold(text))
        if len(token) >= _MIN_TOKEN_LENGTH and token not in _IGNORED
    )


@dataclass(frozen=True)
class NameResolution:
    """Resultado de resolver un nombre parcial contra los metadatos.

    Attributes:
        analysis: Análisis actualizado cuando la coincidencia es única.
        candidates: Coincidencias ordenadas por relevancia.
    """

    analysis: QueryAnalysis
    candidates: tuple[ResearcherMetadata, ...]
    total: int = 1

    @property
    def is_ambiguous(self) -> bool:
        """True si hay más de un investigador con la misma coincidencia."""
        return len(self.candidates) > 1


class NameDirectory:
    """Resuelve nombres parciales con los nombres canónicos del corpus."""

    def __init__(self, provider: IMetadataProvider | None) -> None:
        self._provider = provider
        self._entries: (
            list[tuple[tuple[str, ...], frozenset[str], ResearcherMetadata]] | None
        ) = None

    def resolve(self, query: str, analysis: QueryAnalysis) -> NameResolution | None:
        """Busca investigadores cuyo nombre comparta palabras con la consulta.

        Args:
            query: Consulta original.
            analysis: Análisis determinista; si ya detectó un nombre completo,
                no se hace nada.

        Returns:
            Una resolución con uno o varios candidatos, o ``None`` si no hay
            coincidencias razonables.
        """
        if self._provider is None or analysis.researcher_names:
            return None
        query_tokens = set(_tokens(query))
        if len(query_tokens) < 2:
            return None

        matches: list[tuple[int, float, ResearcherMetadata]] = []
        for tokens, token_set, researcher in self._entries or self._load():
            if tokens[0] not in query_tokens:
                continue
            overlap = query_tokens & token_set
            if len(overlap) < 2:
                continue
            coverage = len(overlap) / len(tokens)
            if coverage < 0.4:
                continue
            matches.append((len(overlap), coverage, researcher))

        if not matches:
            return None
        matches.sort(key=lambda item: (item[0], item[1]), reverse=True)
        best_count = matches[0][0]
        best = [item for item in matches if item[0] == best_count]

        # Si hay un único investigador con la mejor coincidencia, se usa como
        # filtro; si empatan varios, se pide al usuario que elija.
        candidates = tuple(item[2] for item in best[:MAX_CANDIDATES])
        resolved = analysis
        if len(candidates) == 1:
            resolved = QueryAnalysis(
                query_type=QueryType.SPECIFIC,
                researcher_names=(candidates[0].name,),
                sections=analysis.sections,
                is_negative=analysis.is_negative,
                topics=analysis.topics,
                affiliations=analysis.affiliations,
            )
        return NameResolution(
            analysis=resolved,
            candidates=candidates,
            total=len(best),
        )

    def build_disambiguation(
        self,
        query: str,
        resolution: NameResolution,
    ) -> tuple[str, list[SourceDTO]]:
        """Redacta la lista de candidatos con enlace a cada hoja de vida."""
        candidates = resolution.candidates
        total = resolution.total
        names = ", ".join(
            " ".join(candidate.name.split()) or candidate.researcher_id
            for candidate in candidates
        )
        answer = (
            f"Encontré {total} investigadores que coinciden con «{query.strip()}»: "
            f"{names}."
        )
        if total > len(candidates):
            answer += f" Afina la búsqueda para ver los {total - len(candidates)} restantes."
        answer += " Indica el nombre completo para consultar una hoja concreta."
        return answer, [
            AffiliationDirectory.source_for(candidate) for candidate in candidates
        ]

    def _load(
        self,
    ) -> list[tuple[tuple[str, ...], frozenset[str], ResearcherMetadata]]:
        if self._entries is None:
            entries: list[
                tuple[tuple[str, ...], frozenset[str], ResearcherMetadata]
            ] = []
            for researcher in (
                self._provider.list_researchers() if self._provider else []
            ):
                tokens = _tokens(researcher.name)
                if len(tokens) >= 2:
                    entries.append((tokens, frozenset(tokens), researcher))
            self._entries = entries
        return self._entries
