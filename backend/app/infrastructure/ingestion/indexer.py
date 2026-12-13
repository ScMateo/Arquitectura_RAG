"""Indexer: orchestrates streaming ingestion, embedding and indexing."""

import json
import logging
import time
from pathlib import Path

from ...domain.entities.chunk import Chunk
from ...domain.interfaces.embedding_provider import IEmbeddingProvider
from ...domain.interfaces.evidence_index import IEvidenceIndexWriter
from ...domain.interfaces.ingestor import IIngestor
from ...domain.interfaces.vector_store import IVectorStore

# Batch size for the embed/store loop. It bounds memory on large corpora and
# keeps each Qdrant upsert well under its request-size limit.
_DEFAULT_BATCH_SIZE = 256
_LOG_INTERVAL_SECONDS = 15.0

logger = logging.getLogger(__name__)


class Indexer:
    """Carga la información: ingesta, generación de embeddings e indexación."""

    def __init__(
        self,
        ingestor: IIngestor,
        embedding_provider: IEmbeddingProvider,
        vector_store: IVectorStore,
        evidence_index: IEvidenceIndexWriter | None = None,
    ) -> None:
        self._ingestor = ingestor
        self._embedding_provider = embedding_provider
        self._vector_store = vector_store
        self._evidence_index = evidence_index

    def index(
        self,
        csv_path: str,
        batch_size: int = _DEFAULT_BATCH_SIZE,
        checkpoint_path: str | None = None,
    ) -> int:
        """Procesa un CSV y lo indexa por lotes, fila a fila.

        A diferencia de cargar todo el corpus en memoria, la ingesta y el
        upsert se intercalan: la memoria queda acotada por ``batch_size`` más
        la fila más grande. Con ``checkpoint_path`` se guarda la cantidad de
        filas procesadas tras cada lote, de modo que una ejecución interrumpida
        sobre el corpus completo se reanuda donde quedó.

        Args:
            csv_path: Ruta del archivo CSV conforme al contrato de datos.
            batch_size: Cantidad mínima de fragmentos por lote.
            checkpoint_path: Archivo JSON de progreso; si existe, se reanuda.

        Returns:
            Número de fragmentos nuevos enviados al almacén.

        Raises:
            ValueError: Si ``batch_size`` no es positivo.
        """
        if batch_size < 1:
            raise ValueError(f"batch_size must be positive: {batch_size!r}")

        start_row, previous_points = self._read_checkpoint(checkpoint_path)
        if start_row:
            logger.info(
                "Reanudando desde la fila %d (%d fragmentos previos)",
                start_row,
                previous_points,
            )

        buffer: list[Chunk] = []
        total = 0
        last_log = time.monotonic()
        started = last_log

        for row_number, (_, row_chunks) in enumerate(
            self._ingestor.ingest_rows(csv_path)
        ):
            if row_number < start_row:
                continue
            buffer.extend(row_chunks)
            if len(buffer) < batch_size:
                continue
            total += self._flush(buffer)
            buffer = []
            self._write_checkpoint(
                checkpoint_path, row_number + 1, previous_points + total
            )
            last_log = self._log_progress(total, last_log)

        if buffer:
            total += self._flush(buffer)
            self._write_checkpoint(
                checkpoint_path, row_number + 1, previous_points + total
            )
        elapsed = time.monotonic() - started
        rate = total / elapsed if elapsed > 0 else 0.0
        logger.info(
            "Indexación terminada: %d fragmentos nuevos en %.1f s (%.2f frag/s)",
            total,
            elapsed,
            rate,
        )
        return total

    def _flush(self, chunks: list[Chunk]) -> int:
        vectors = self._embedding_provider.embed_documents(
            [chunk.content for chunk in chunks]
        )
        self._vector_store.add(chunks, vectors)
        if self._evidence_index is not None:
            # Mantiene los listados temáticos al día con la misma ingesta: el
            # índice léxico se actualiza sin re-embeber ni reconstruir.
            self._evidence_index.add_chunks(chunks)
        return len(chunks)

    @staticmethod
    def _log_progress(total: int, last_log: float) -> float:
        now = time.monotonic()
        if now - last_log >= _LOG_INTERVAL_SECONDS:
            logger.info("Progreso: %d fragmentos indexados", total)
            return now
        return last_log

    @staticmethod
    def _read_checkpoint(checkpoint_path: str | None) -> tuple[int, int]:
        if not checkpoint_path:
            return 0, 0
        path = Path(checkpoint_path)
        if not path.is_file():
            return 0, 0
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            logger.warning("Checkpoint ilegible; se reinicia: %s", checkpoint_path)
            return 0, 0
        return int(data.get("rows", 0)), int(data.get("points", 0))

    @staticmethod
    def _write_checkpoint(
        checkpoint_path: str | None, rows: int, points: int
    ) -> None:
        if not checkpoint_path:
            return
        path = Path(checkpoint_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(path.suffix + ".tmp")
        temporary.write_text(
            json.dumps({"rows": rows, "points": points}), encoding="utf-8"
        )
        temporary.replace(path)
