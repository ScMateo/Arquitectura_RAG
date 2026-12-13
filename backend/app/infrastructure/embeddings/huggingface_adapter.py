"""HuggingFace embeddings adapter (implements IEmbeddingProvider).

Uses sentence-transformers with the e5 family. Applies the `query:` and
`passage:` prefixes required for optimal performance (ESTRATEGIA_SEGMENTACION_EMBEDDINGS.md).

El tamaño de lote y el número de hilos se pueden ajustar porque, en CPU,
influyen directamente en el rendimiento de la ingesta: medido en este equipo,
batch 8 con 8 hilos rinde ~2,8 fragmentos/s frente a ~1,8 con los valores por
defecto de la librería.
"""

from collections.abc import Sequence

from sentence_transformers import SentenceTransformer


class HuggingFaceAdapter:
    """Genera embeddings con sentence-transformers en el dispositivo indicado."""

    _QUERY_PREFIX = "query: "
    _PASSAGE_PREFIX = "passage: "

    def __init__(
        self,
        model_name: str,
        device: str = "cpu",
        batch_size: int | None = None,
        num_threads: int | None = None,
    ) -> None:
        if num_threads and device == "cpu":
            import torch

            torch.set_num_threads(num_threads)
        self._model = SentenceTransformer(model_name, device=device)
        self._batch_size = batch_size

    def _encode(self, texts: Sequence[str]) -> list[list[float]]:
        if self._batch_size:
            vectors = self._model.encode(
                list(texts),
                batch_size=self._batch_size,
                normalize_embeddings=True,
            )
        else:
            vectors = self._model.encode(list(texts), normalize_embeddings=True)
        return [vector.tolist() for vector in vectors]

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        return self._encode([self._PASSAGE_PREFIX + text for text in texts])

    def embed_query(self, text: str) -> list[float]:
        return self._encode([self._QUERY_PREFIX + text])[0]
