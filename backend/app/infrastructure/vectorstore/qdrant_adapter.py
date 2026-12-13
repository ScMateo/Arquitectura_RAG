"""Qdrant adapter (implements IVectorStore).

Supports dense search and hybrid search (dense + lexical) with native metadata
filtering (HU-04, HU-05, RT-2, RT-3). When a sparse encoder is provided, the
collection keeps a named dense vector and a named sparse vector, and queries are
resolved through reciprocal rank fusion (RRF) computed server-side. Without a
sparse encoder it falls back to dense-only search.
"""

import logging
import uuid
from collections.abc import Sequence
from typing import Any

from qdrant_client import QdrantClient, models

from ...domain.entities.chunk import Chunk
from ...domain.interfaces.sparse_encoder import ISparseEncoder
from ...domain.value_objects.cvlac_url import CvLACUrl
from ...domain.value_objects.section import Section

logger = logging.getLogger(__name__)

_DENSE = "dense"
_SPARSE = "sparse"

# Keyword payload indexes keep native filters fast at corpus scale (HU-04,
# HU-05). List fields use the same schema and are matched with MatchAny.
_PAYLOAD_INDEXES = ("author", "section", "researcher_id", "departamentos", "grupos")

# Qdrant rejects JSON payloads above 32 MB. Real chunks average ~19 KB with the
# metadata payload, so 128 points stay around 2.5 MB per request.
_UPSERT_BATCH_SIZE = 128


class QdrantAdapter:
    """Almacena y busca fragmentos en Qdrant (denso o híbrido)."""

    def __init__(
        self,
        url: str,
        collection_name: str,
        sparse_encoder: ISparseEncoder | None = None,
    ) -> None:
        self._client = QdrantClient(url=url)
        self._collection = collection_name
        self._sparse_encoder = sparse_encoder
        self._indexes_ready = False

    def add(self, chunks: Sequence[Chunk], vectors: Sequence[Sequence[float]]) -> None:
        if not chunks:
            return

        self._ensure_collection(vector_size=len(vectors[0]))
        self._ensure_payload_indexes()

        sparse_vectors = (
            self._sparse_encoder.encode_documents([chunk.content for chunk in chunks])
            if self._sparse_encoder is not None
            else None
        )
        points = [
            models.PointStruct(
                id=self._point_id(chunk),
                vector=self._point_vector(index, vector, sparse_vectors),  # type: ignore[arg-type]
                payload=self._payload(chunk),
            )
            for index, (chunk, vector) in enumerate(zip(chunks, vectors))
        ]
        for start in range(0, len(points), _UPSERT_BATCH_SIZE):
            self._client.upsert(
                collection_name=self._collection,
                points=points[start : start + _UPSERT_BATCH_SIZE],
            )

    def search(
        self,
        query_text: str,
        query_vector: Sequence[float],
        authors: Sequence[str] | None = None,
        section: Section | None = None,
        top_k: int = 20,
        affiliations: Sequence[str] | None = None,
    ) -> list[Chunk]:
        query_filter = self._build_filter(authors, section, affiliations)
        if self._sparse_encoder is None:
            response = self._client.query_points(
                collection_name=self._collection,
                query=list(query_vector),
                query_filter=query_filter,
                limit=top_k,
            )
        else:
            response = self._client.query_points(
                collection_name=self._collection,
                prefetch=self._prefetch(query_text, query_vector, query_filter, top_k),
                query=models.FusionQuery(fusion=models.Fusion.RRF),
                limit=top_k,
            )
        return [self._to_chunk(point) for point in response.points]

    def list_authors(self) -> list[str]:
        """Devuelve los nombres de autor distintos indexados.

        Usa la API de facetas sobre el índice de payload ``author``: el coste
        lo resuelve Qdrant y no requiere recorrer millones de puntos. Si el
        servidor no soporta facetas, cae a scroll como último recurso.
        """
        if not self._client.collection_exists(self._collection):
            return []
        try:
            response = self._client.facet(
                collection_name=self._collection,
                key="author",
                limit=10000,
                exact=True,
            )
        except Exception:  # noqa: BLE001 - compatibilidad con servidores antiguos
            logger.warning("Facet no disponible; usando scroll para list_authors")
            return self._scroll_authors()
        if len(response.hits) >= 10000:
            logger.warning(
                "list_authors alcanzó el tope de facetas (10000); usa el CSV de "
                "metadatos para el corpus completo"
            )
        return sorted(
            {str(hit.value) for hit in response.hits if hit.value}
        )

    def _scroll_authors(self) -> list[str]:
        authors: set[str] = set()
        offset: Any = None
        while True:
            points, offset = self._client.scroll(
                collection_name=self._collection,
                with_payload=["author"],
                with_vectors=False,
                limit=1000,
                offset=offset,
            )
            for point in points:
                author = point.payload.get("author") if point.payload else None
                if author:
                    authors.add(author)
            if offset is None:
                break
        return sorted(authors)

    def list_by_author(
        self,
        author: str,
        section: Section | None = None,
        limit: int = 5000,
    ) -> list[Chunk]:
        """Recupera por scroll todos los fragmentos de un investigador.

        El conteo de registros (p. ej. artículos) exige la hoja completa, no el
        contexto truncado que se envía al modelo.
        """
        if not self._client.collection_exists(self._collection):
            return []
        chunks: list[Chunk] = []
        offset: Any = None
        query_filter = self._build_filter([author], section)
        while len(chunks) < limit:
            points, offset = self._client.scroll(
                collection_name=self._collection,
                scroll_filter=query_filter,
                with_payload=True,
                with_vectors=False,
                limit=min(256, limit - len(chunks)),
                offset=offset,
            )
            chunks.extend(self._to_chunk(point) for point in points)
            if offset is None:
                break
        return chunks

    def _prefetch(
        self,
        query_text: str,
        query_vector: Sequence[float],
        query_filter: models.Filter | None,
        top_k: int,
    ) -> list[models.Prefetch]:
        candidates = max(top_k, 20)
        sparse = self._sparse_encoder.encode_query(query_text)  # type: ignore[union-attr]
        return [
            models.Prefetch(
                query=list(query_vector),
                using=_DENSE,
                limit=candidates,
                filter=query_filter,
            ),
            models.Prefetch(
                query=self._sparse_vector(sparse),
                using=_SPARSE,
                limit=candidates,
                filter=query_filter,
            ),
        ]

    def _ensure_collection(self, vector_size: int) -> None:
        if self._client.collection_exists(self._collection):
            return
        if self._sparse_encoder is None:
            self._client.create_collection(
                collection_name=self._collection,
                vectors_config=models.VectorParams(
                    size=vector_size,
                    distance=models.Distance.COSINE,
                ),
            )
            return
        self._client.create_collection(
            collection_name=self._collection,
            vectors_config={
                _DENSE: models.VectorParams(
                    size=vector_size,
                    distance=models.Distance.COSINE,
                )
            },
            sparse_vectors_config={
                _SPARSE: models.SparseVectorParams(modifier=models.Modifier.IDF)
            },
        )

    def _ensure_payload_indexes(self) -> None:
        """Creates the keyword payload indexes once per adapter instance."""
        if self._indexes_ready:
            return
        for field in _PAYLOAD_INDEXES:
            self._client.create_payload_index(
                collection_name=self._collection,
                field_name=field,
                field_schema=models.PayloadSchemaType.KEYWORD,
            )
        self._indexes_ready = True

    def _build_filter(
        self,
        authors: Sequence[str] | None,
        section: Section | None,
        affiliations: Sequence[str] | None = None,
    ) -> models.Filter | None:
        conditions: list[Any] = []
        if authors:
            names = list(authors)
            match = (
                models.MatchValue(value=names[0])
                if len(names) == 1
                else models.MatchAny(any=names)
            )
            conditions.append(models.FieldCondition(key="author", match=match))
        if section:
            conditions.append(
                models.FieldCondition(key="section", match=models.MatchValue(value=section.value))
            )
        if affiliations:
            # Un investigador puede tener varias afiliaciones: basta con que
            # coincida el departamento o el grupo (OR entre ambos campos).
            names = list(affiliations)
            conditions.append(
                models.Filter(
                    should=[
                        models.FieldCondition(
                            key="departamentos", match=models.MatchAny(any=names)
                        ),
                        models.FieldCondition(
                            key="grupos", match=models.MatchAny(any=names)
                        ),
                    ]
                )
            )
        if not conditions:
            return None
        return models.Filter(must=conditions)  # type: ignore[arg-type]

    def _point_vector(
        self,
        index: int,
        dense_vector: Sequence[float],
        sparse_vectors: list[dict[int, float]] | None,
    ) -> list[float] | dict[str, list[float] | models.SparseVector]:
        if sparse_vectors is None:
            return list(dense_vector)
        return {
            _DENSE: list(dense_vector),
            _SPARSE: self._sparse_vector(sparse_vectors[index]),
        }

    @staticmethod
    def _sparse_vector(sparse: dict[int, float]) -> models.SparseVector:
        indices = list(sparse.keys())
        return models.SparseVector(indices=indices, values=[sparse[index] for index in indices])

    @staticmethod
    def _point_id(chunk: Chunk) -> str:
        # Deterministic ID so re-indexing is idempotent. The stable identity is
        # cod_rh when available: author names are ambiguous (homonyms).
        identity = chunk.researcher_id or chunk.author
        key = f"{identity}:{chunk.section.value}:{chunk.content}"
        return str(uuid.uuid5(uuid.NAMESPACE_DNS, key))

    @staticmethod
    def _payload(chunk: Chunk) -> dict:
        return {
            "content": chunk.content,
            "author": chunk.author,
            "section": chunk.section.value,
            "url": chunk.url.value,
            "researcher_id": chunk.researcher_id,
            "departamentos": list(chunk.departamentos),
            "grupos": list(chunk.grupos),
        }

    @staticmethod
    def _to_chunk(point) -> Chunk:
        payload = point.payload
        return Chunk(
            content=payload["content"],
            author=payload["author"],
            section=Section(payload["section"]),
            url=CvLACUrl(payload["url"]),
            score=getattr(point, "score", None),
            researcher_id=payload.get("researcher_id", ""),
            departamentos=tuple(payload.get("departamentos") or ()),
            grupos=tuple(payload.get("grupos") or ()),
        )
