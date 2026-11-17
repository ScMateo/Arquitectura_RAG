"""CSV metadata repository (implements IMetadataProvider).

Reads the complementary metadata CSV (``departamento``, ``grupo_investigacion``,
``nombre_persona``, ``enlace_cvlac``) and aggregates it by ``cod_rh``. A single
researcher can appear in several rows (one per affiliation), so departments and
groups are deduplicated into tuples and the canonical name is kept.
"""

import csv
import re

from ...domain.value_objects.researcher_metadata import ResearcherMetadata

_COD_RH = re.compile(r"cod_rh=(\d+)")


class CsvMetadataRepository:
    """Carga los metadatos de afiliación desde el CSV complementario."""

    def __init__(self, csv_path: str) -> None:
        self._researchers = self._load(csv_path)

    def get(self, researcher_id: str) -> ResearcherMetadata | None:
        """Devuelve los metadatos de un investigador por ``cod_rh``."""
        return self._researchers.get(researcher_id)

    def list_researchers(self) -> list[ResearcherMetadata]:
        """Lista los investigadores con metadatos, en orden de ``cod_rh``."""
        return [self._researchers[key] for key in sorted(self._researchers)]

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
