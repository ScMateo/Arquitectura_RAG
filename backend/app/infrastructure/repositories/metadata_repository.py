"""CSV metadata repository (implements IMetadataProvider).

Reads the complementary metadata CSV (``departamento``, ``grupo_investigacion``,
``nombre_persona``, ``enlace_cvlac``) and aggregates it by ``cod_rh``. A single
researcher can appear in several rows (one per affiliation), so departments and
groups are deduplicated into tuples and the canonical name is kept.
"""

import csv
import re

from ...core.affiliations import group_aliases
from ...domain.value_objects.researcher_metadata import ResearcherMetadata

_COD_RH = re.compile(r"cod_rh=(\d+)")


class CsvMetadataRepository:
    """Carga los metadatos de afiliación desde el CSV complementario."""

    def __init__(self, csv_path: str) -> None:
        self._researchers = self._load(csv_path)
        # Índice inverso afiliación → cod_rh, construido una sola vez. Resolver
        # "integrantes del grupo X" es O(1) y no depende del LLM ni del índice
        # vectorial, lo que se mantiene barato con el corpus completo.
        members: dict[str, set[str]] = {}
        for researcher_id, metadata in self._researchers.items():
            for affiliation in (*metadata.departamentos, *metadata.grupos):
                members.setdefault(affiliation, set()).add(researcher_id)
        # Alias de grupos (GAIA, CICOSVIDA, ...). Se derivan del propio nombre
        # en los metadatos, así que un grupo nuevo con acrónimo funciona sin
        # cambios de código. No se sobrescribe una afiliación canónica.
        canonical = set(members)
        alias_members: dict[str, set[str]] = {}
        for group in canonical:
            for alias in group_aliases(group):
                if alias not in canonical:
                    alias_members.setdefault(alias, set()).update(members[group])
        for alias, researcher_ids in alias_members.items():
            members.setdefault(alias, set()).update(researcher_ids)
        self._members = members
        self._affiliations = sorted(members)

    def get(self, researcher_id: str) -> ResearcherMetadata | None:
        """Devuelve los metadatos de un investigador por ``cod_rh``."""
        return self._researchers.get(researcher_id)

    def list_researchers(self) -> list[ResearcherMetadata]:
        """Lista los investigadores con metadatos, en orden de ``cod_rh``."""
        return [self._researchers[key] for key in sorted(self._researchers)]

    def list_affiliations(self) -> list[str]:
        """Lista departamentos y grupos distintos, en orden alfabético."""
        return list(self._affiliations)

    def list_by_affiliation(self, affiliation: str) -> list[ResearcherMetadata]:
        """Devuelve los investigadores de una afiliación, ordenados por nombre."""
        researcher_ids = self._members.get(affiliation, set())
        researchers = [self._researchers[key] for key in researcher_ids]
        return sorted(
            researchers,
            key=lambda item: (item.name.casefold(), item.researcher_id),
        )

    @staticmethod
    def _load(csv_path: str) -> dict[str, ResearcherMetadata]:
        names: dict[str, str] = {}
        departamentos: dict[str, set[str]] = {}
        grupos: dict[str, set[str]] = {}

        with open(csv_path, encoding="utf-8-sig", newline="") as handle:
            for row in csv.DictReader(handle):
                match = _COD_RH.search(row.get("enlace_cvlac") or "")
                if not match:
                    continue
                researcher_id = match.group(1)
                names.setdefault(researcher_id, "")
                name = (row.get("nombre_persona") or "").strip()
                if name and not names[researcher_id]:
                    names[researcher_id] = name
                department = (row.get("departamento") or "").strip()
                if department:
                    departamentos.setdefault(researcher_id, set()).add(department)
                group = (row.get("grupo_investigacion") or "").strip()
                if group:
                    grupos.setdefault(researcher_id, set()).add(group)

        return {
            researcher_id: ResearcherMetadata(
                researcher_id=researcher_id,
                name=names.get(researcher_id, ""),
                departamentos=tuple(sorted(departamentos.get(researcher_id, set()))),
                grupos=tuple(sorted(grupos.get(researcher_id, set()))),
            )
            for researcher_id in names
        }
