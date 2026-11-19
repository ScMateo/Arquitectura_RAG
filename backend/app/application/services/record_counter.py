"""Deterministic record counting over complete CvLAC sections.

The prompt carries a bounded context, so totals such as "how many articles does
this researcher have" cannot be derived from the fragments shown. This service
counts the records of the whole indexed CV using the separator that each section
emits during ingestion. Marker counts were validated against the source CSV
(they match the raw section field exactly).
"""

from __future__ import annotations

import re
from collections.abc import Sequence

from ...domain.interfaces.vector_store import IVectorStore
from ...domain.value_objects.section import Section

_RECORD_PATTERNS: dict[Section, re.Pattern[str]] = {
    Section.ARTICULOS: re.compile(
        r"Producci[oó]n bibliogr[aá]fica\s*-\s*Art[ií]culo", re.IGNORECASE
    ),
    Section.LIBROS: re.compile(
        r"Producci[oó]n bibliogr[aá]fica\s*-\s*Libro", re.IGNORECASE
    ),
    Section.PROYECTOS: re.compile(r"Tipo de proyecto:", re.IGNORECASE),
}


class RecordCounter:
    """Cuenta registros de una sección sobre la hoja de vida completa."""

    def __init__(self, vector_store: IVectorStore) -> None:
        self._vector_store = vector_store

    def count(self, author: str, section: Section) -> int | None:
        """Cuenta los registros de una sección para un investigador.

        Args:
            author: Nombre del investigador tal como aparece indexado.
            section: Sección CvLAC que se quiere contar.

        Returns:
            Número de registros, o ``None`` si la sección no tiene un separador
            de registro validado.
        """
        pattern = _RECORD_PATTERNS.get(section)
        if pattern is None:
            return None
        chunks = self._vector_store.list_by_author(author, section)
        return sum(len(pattern.findall(chunk.content)) for chunk in chunks)

    def count_many(
        self,
        authors: Sequence[str],
        section: Section,
    ) -> dict[str, int]:
        """Cuenta la misma sección para varios investigadores.

        Args:
            authors: Nombres detectados en la consulta.
            section: Sección CvLAC solicitada.

        Returns:
            Conteos por investigador; se omiten los que no son contables.
        """
        counts: dict[str, int] = {}
        for author in authors:
            total = self.count(author, section)
            if total is not None:
                counts[author] = total
        return counts

    def has_cv(self, author: str) -> bool:
        """Indica si el investigador tiene al menos un fragmento indexado.

        Permite distinguir "no está en el corpus" de "su hoja no tiene la
        sección solicitada" al redactar un rechazo.

        Args:
            author: Nombre del investigador tal como aparece indexado.

        Returns:
            ``True`` si la hoja de vida está indexada.
        """
        return bool(self._vector_store.list_by_author(author, limit=1))
