"""Metadata provider port (IMetadataProvider).

Implemented by CsvMetadataRepository. Supplies the affiliation metadata joined
by ``cod_rh`` (department, research group) and the canonical researcher name.
Keeping this behind a port lets the application resolve names and affiliations
without knowing that the source is a CSV.
"""

from typing import Protocol

from ..value_objects.researcher_metadata import ResearcherMetadata


class IMetadataProvider(Protocol):
    """Puerto de acceso a los metadatos de afiliación por investigador."""

    def get(self, researcher_id: str) -> ResearcherMetadata | None:
        """Devuelve los metadatos de un investigador.

        Args:
            researcher_id: Identificador estable (``cod_rh``).

        Returns:
            Metadatos del investigador, o None si no está registrado.
        """
        ...

    def list_researchers(self) -> list[ResearcherMetadata]:
        """Lista todos los investigadores con metadatos conocidos.

        Alimenta el índice de nombres del analizador determinista, evitando el
        scroll completo de la colección vectorial.

        Returns:
            Metadatos de todos los investigadores, en orden estable.
        """
        ...

    def list_affiliations(self) -> list[str]:
        """Lista los departamentos y grupos de investigación conocidos.

        Alimenta la detección determinista de afiliaciones en la consulta. Se
        calcula al cargar el CSV, no consultando el índice vectorial.

        Returns:
            Nombres distintos de departamentos y grupos, en orden estable.
        """
        ...

    def list_by_affiliation(self, affiliation: str) -> list[ResearcherMetadata]:
        """Lista los investigadores adscritos a un departamento o grupo.

        Args:
            affiliation: Nombre tal como aparece en ``list_affiliations``.

        Returns:
            Metadatos de los investigadores de esa afiliación, ordenados por
            nombre. Vacío si la afiliación no existe.
        """
        ...
