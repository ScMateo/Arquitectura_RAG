"""Chunk entity: the indexed unit of retrieval."""

from dataclasses import dataclass

from ..value_objects.cvlac_url import CvLACUrl
from ..value_objects.section import Section


@dataclass(frozen=True)
class Chunk:
    """Fragmento segmentado por unidad lógica e indexado en la base vectorial.

    Attributes:
        content: Texto del fragmento.
        author: Nombre del investigador de origen.
        section: Sección de la hoja de vida de la que proviene.
        url: Enlace a la hoja de vida (HU-03).
        score: Relevancia asignada durante la búsqueda; vacío en la ingesta.
        researcher_id: Identificador estable del investigador (``cod_rh``).
        departamentos: Departamentos de afiliación (multi-valor).
        grupos: Grupos de investigación de afiliación (multi-valor).
    """

    content: str
    author: str
    section: Section
    url: CvLACUrl
    score: float | None = None
    researcher_id: str = ""
    departamentos: tuple[str, ...] = ()
    grupos: tuple[str, ...] = ()
