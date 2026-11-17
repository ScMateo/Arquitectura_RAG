"""Indexer: orchestrates ingestion, embedding and indexing."""

from ...domain.interfaces.embedding_provider import IEmbeddingProvider
from ...domain.interfaces.ingestor import IIngestor
from ...domain.interfaces.vector_store import IVectorStore

# Batch size for the embed/store loop. It bounds memory on large corpora and
# keeps each Qdrant upsert well under its request-size limit.
_DEFAULT_BATCH_SIZE = 256


class Indexer:
    """Carga la información: ingesta, generación de embeddings e indexación."""

    def __init__(
        self,
        ingestor: IIngestor,
        embedding_provider: IEmbeddingProvider,
        vector_store: IVectorStore,
    ) -> None:
        self._ingestor = ingestor
        self._embedding_provider = embedding_provider
        self._vector_store = vector_store

    def index(self, csv_path: str, batch_size: int = _DEFAULT_BATCH_SIZE) -> None:
        """Procesa un CSV y lo indexa por lotes en la base vectorial.

        Embedding and storage are interleaved so memory stays bounded and each
        batch is persisted as soon as it is ready. The deterministic point id
        makes a re-run idempotent (RT-1, RT-2).

        Args:
            csv_path: Ruta del archivo CSV conforme al contrato de datos.
            batch_size: Cantidad de fragmentos por lote de embedding y upsert.

        Raises:
            ValueError: Si ``batch_size`` no es positivo.
        """
        if batch_size < 1:
            raise ValueError(f"batch_size must be positive: {batch_size!r}")
        chunks = list(self._ingestor.ingest(csv_path))
        for start in range(0, len(chunks), batch_size):
            batch = chunks[start : start + batch_size]
            vectors = self._embedding_provider.embed_documents(
                [chunk.content for chunk in batch]
            )
            self._vector_store.add(batch, vectors)
