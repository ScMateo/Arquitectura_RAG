"""Evidence index port (IEvidenceIndex).

El índice de evidencia resuelve búsquedas de frase sobre todo el corpus sin
depender de los embeddings ni del tamaño del top-k vectorial. Es la base de los
listados temáticos deterministas (0 tokens): "qué investigadores trabajan en
X", "quiénes han publicado sobre X", "integrantes de Y que trabajaron en X".

La implementación por defecto es SQLite FTS5 (``SqliteEvidenceIndex``):
- el coste de una consulta depende de las coincidencias, no del total de
  fragmentos, así que el comportamiento se mantiene al crecer el corpus;
- el índice se reconstruye desde los payloads de Qdrant, sin re-embeber.
"""

from collections.abc import Sequence
from typing import Protocol

from ..entities.chunk import Chunk
from ..value_objects.evidence_listing import EvidenceListing
from ..value_objects.section import Section


class IEvidenceIndexWriter(Protocol):
    """Alta incremental de fragmentos en el índice de evidencia.

    Lo implementa el constructor del índice y lo usa el ``Indexer`` para que
    una ingesta nueva quede disponible en los listados temáticos sin
    reconstruir todo el índice.
    """

    def add_chunks(self, chunks: Sequence[Chunk]) -> int:
        """Añade fragmentos (idempotente por identidad lógica)."""
        ...

    def finish(self) -> dict[str, int]:
        """Consolida y devuelve estadísticas del índice."""
        ...

    def close(self) -> None:
        """Cierra la conexión de escritura."""
        ...


class IEvidenceIndex(Protocol):
    """Puerto de búsqueda léxica exacta sobre el corpus indexado."""

    def search_phrases(
        self,
        phrases: Sequence[str],
        sections: Sequence[Section] = (),
        affiliations: Sequence[str] = (),
        limit: int = 60,
    ) -> EvidenceListing:
        """Devuelve un fragmento por autor con evidencia de alguna frase.

        Args:
            phrases: Frases temáticas (``"salud pública"``). Se combinan con
                OR; deben aparecer completas en el texto del fragmento.
            sections: Secciones permitidas. Vacío significa todas.
            affiliations: Departamentos o grupos por los que filtrar. Vacío
                significa sin filtro. Basta con que coincida uno.
            limit: Tope de autores devueltos.

        Returns:
            Un fragmento representativo por autor, ordenado por fuerza de la
            evidencia (sección productiva y número de coincidencias), y el
            total de autores que cumplen la condición.
        """
        ...

    def close(self) -> None:
        """Libera las conexiones abiertas."""
        ...
