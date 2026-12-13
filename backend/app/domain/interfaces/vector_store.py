"""Vector store port (IVectorStore).

Implemented by QdrantAdapter. Supports hybrid search and metadata filtering
(HU-04, HU-05).
"""

from collections.abc import Sequence
from typing import Protocol

from ..entities.chunk import Chunk
from ..value_objects.section import Section


class IVectorStore(Protocol):
    """Puerto de acceso a la base de datos vectorial."""

    def add(self, chunks: Sequence[Chunk], vectors: Sequence[Sequence[float]]) -> None:
        """Indexa fragmentos con sus metadatos y vectores.

        Args:
            chunks: Fragmentos a indexar.
            vectors: Vectores densos correspondientes, uno por fragmento.
        """
        ...

    def search(
        self,
        query_text: str,
        query_vector: Sequence[float],
        authors: Sequence[str] | None = None,
        section: Section | None = None,
        top_k: int = 20,
        affiliations: Sequence[str] | None = None,
    ) -> list[Chunk]:
        """Recupera los fragmentos más relevantes mediante búsqueda híbrida.

        Args:
            query_text: Texto de la consulta para la componente léxica.
            query_vector: Vector denso de la consulta.
            authors: Filtro opcional por uno o más investigadores (HU-04).
            section: Filtro opcional por sección.
            top_k: Número máximo de fragmentos a recuperar.
            affiliations: Filtro opcional por departamento o grupo de
                investigación (HU-05). Se aplica sobre el payload, sin LLM.

        Returns:
            Fragmentos ordenados por relevancia descendente.
        """
        ...

    def list_authors(self) -> list[str]:
        """Lista los nombres de investigadores indexados en el almacén.

        Alimenta al analizador determinista de consultas (matching de nombres
        sin gastar tokens). Se espera que sea barato (facetado en Qdrant).

        Returns:
            Nombres distintos de autores indexados.
        """
        ...

    def list_by_author(
        self,
        author: str,
        section: Section | None = None,
        limit: int = 5000,
    ) -> list[Chunk]:
        """Devuelve todos los fragmentos de un investigador (sin búsqueda).

        Se usa para conteos deterministas sobre la hoja de vida completa: un
        total no puede calcularse a partir del contexto truncado del prompt.

        Args:
            author: Nombre del investigador.
            section: Sección opcional a la que restringir el listado.
            limit: Número máximo de fragmentos a recuperar.

        Returns:
            Fragmentos del investigador, sin puntuación de relevancia.
        """
        ...
