"""Ingestor port (IIngestor).

Implemented by CsvIngestor. Reads, cleans, normalizes and chunks the data
to produce the fragments to index.
"""

from collections.abc import Iterator, Sequence
from typing import Protocol

from ..entities.chunk import Chunk


class IIngestor(Protocol):
    """Puerto de ingesta de datos CvLAC desde archivos CSV."""

    def ingest(self, csv_path: str) -> Sequence[Chunk]:
        """Procesa un CSV conforme al contrato y produce fragmentos.

        Args:
            csv_path: Ruta del archivo CSV.

        Returns:
            Fragmentos listos para indexar.
        """
        ...

    def ingest_rows(self, csv_path: str) -> Iterator[tuple[str, Sequence[Chunk]]]:
        """Procesa el CSV fila a fila, sin cargar todo el corpus en memoria.

        Args:
            csv_path: Ruta del archivo CSV.

        Yields:
            ``(cod_rh, fragmentos)`` por cada fila. El identificador permite
            reanudar una indexación interrumpida sin repetir filas completas.
        """
        ...
