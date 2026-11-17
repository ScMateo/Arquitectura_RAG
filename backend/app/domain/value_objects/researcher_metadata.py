"""Researcher metadata value object (department/group affiliation).

Captures the complementary metadata that lives outside the CvLAC batch CSV and
is joined by ``cod_rh``: the canonical name and the multi-valued affiliations.
A researcher can belong to more than one department or research group, so both
attributes are tuples.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class ResearcherMetadata:
    """Metadatos de afiliación de un investigador.

    Attributes:
        researcher_id: Identificador estable de Minciencias (``cod_rh``).
        name: Nombre canónico del investigador.
        departamentos: Departamentos de afiliación (multi-valor).
        grupos: Grupos de investigación de afiliación (multi-valor).
    """

    researcher_id: str
    name: str
    departamentos: tuple[str, ...] = ()
    grupos: tuple[str, ...] = ()
