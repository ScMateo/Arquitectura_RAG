"""Integration tests for QdrantAdapter against a real (ephemeral) collection.

Skips automatically if no Qdrant server is reachable at QDRANT_URL.
Uses deterministic fake vectors, so the embedding model is not required.
"""

import uuid

import pytest
from qdrant_client import QdrantClient

from app.core.config import get_settings
from app.domain.value_objects.section import Section
from app.infrastructure.embeddings import Bm25SparseEncoder
from app.infrastructure.vectorstore.qdrant_adapter import QdrantAdapter
from tests.helpers import make_chunk

pytestmark = pytest.mark.integration


@pytest.fixture
def qdrant_url() -> str:
    url = get_settings().qdrant_url
    try:
        QdrantClient(url=url).get_collections()
    except Exception as error:  # noqa: BLE001
        pytest.skip(f"Qdrant no disponible en {url}: {error}")
    return url


@pytest.fixture
def adapter(qdrant_url: str) -> QdrantAdapter:
    collection = f"test_{uuid.uuid4().hex[:8]}"
    yield QdrantAdapter(url=qdrant_url, collection_name=collection)
    QdrantClient(url=qdrant_url).delete_collection(collection)


@pytest.fixture
def hybrid_adapter(qdrant_url: str) -> QdrantAdapter:
    collection = f"test_{uuid.uuid4().hex[:8]}"
    yield QdrantAdapter(
        url=qdrant_url,
        collection_name=collection,
        sparse_encoder=Bm25SparseEncoder(),
    )
    QdrantClient(url=qdrant_url).delete_collection(collection)


def test_add_creates_keyword_payload_indexes(adapter: QdrantAdapter, qdrant_url: str) -> None:
    adapter.add([make_chunk(content="uno", author="Ana")], [[1.0, 0.0, 0.0]])

    schema = QdrantClient(url=qdrant_url).get_collection(adapter._collection).payload_schema

    assert {"author", "section", "researcher_id", "departamentos", "grupos"} <= set(schema)


def test_add_batches_upserts_to_stay_under_request_limit(
    adapter: QdrantAdapter, monkeypatch: pytest.MonkeyPatch
) -> None:
    original = adapter._client.upsert
    calls: list[int] = []

    def counting_upsert(*args, **kwargs):
        calls.append(len(kwargs["points"]))
        return original(*args, **kwargs)

    monkeypatch.setattr(adapter._client, "upsert", counting_upsert)
    count = 200
    chunks = [make_chunk(content=f"c{index}", author="Ana") for index in range(count)]

    adapter.add(chunks, [[1.0, 0.0, 0.0]] * count)

    assert sum(calls) == count
    assert len(calls) > 1


def test_add_and_search_roundtrip(adapter: QdrantAdapter) -> None:
    chunks = [
        make_chunk(content="uno", author="Ana"),
        make_chunk(content="dos", author="Luis"),
    ]
    adapter.add(chunks, [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0]])

    results = adapter.search("uno", [1.0, 0.0, 0.0], top_k=10)

    assert len(results) == 2
    assert {chunk.author for chunk in results} == {"Ana", "Luis"}
    assert results[0].score is not None


def test_author_filter_is_applied(adapter: QdrantAdapter) -> None:
    adapter.add(
        [make_chunk(content="a", author="Ana"), make_chunk(content="b", author="Luis")],
        [[1.0, 0.0, 0.0], [1.0, 0.0, 0.0]],
    )

    results = adapter.search("x", [1.0, 0.0, 0.0], authors=["Ana"], top_k=10)

    assert results
    assert all(chunk.author == "Ana" for chunk in results)


def test_reindexing_same_chunk_is_idempotent(adapter: QdrantAdapter) -> None:
    chunk = make_chunk(content="mismo contenido", author="Ana")
    adapter.add([chunk], [[1.0, 0.0, 0.0]])
    adapter.add([chunk], [[1.0, 0.0, 0.0]])

    results = adapter.search("mismo", [1.0, 0.0, 0.0], top_k=10)

    assert len(results) == 1


def test_section_filter_is_applied(adapter: QdrantAdapter) -> None:
    adapter.add(
        [
            make_chunk(content="a", author="Ana", section=Section.ARTICULOS),
            make_chunk(content="b", author="Ana", section=Section.LIBROS),
        ],
        [[1.0, 0.0, 0.0], [1.0, 0.0, 0.0]],
    )

    results = adapter.search("x", [1.0, 0.0, 0.0], section=Section.LIBROS, top_k=10)

    assert results
    assert all(chunk.section is Section.LIBROS for chunk in results)


def test_add_without_chunks_is_a_noop(adapter: QdrantAdapter) -> None:
    adapter.add([], [])


def test_hybrid_search_returns_fused_results(hybrid_adapter: QdrantAdapter) -> None:
    hybrid_adapter.add(
        [
            make_chunk(content="estudios sobre salud publica", author="Ana"),
            make_chunk(content="investigacion en energia solar", author="Luis"),
        ],
        [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0]],
    )

    results = hybrid_adapter.search("salud publica", [1.0, 0.0, 0.0], top_k=10)

    assert results
    assert results[0].author == "Ana"


def test_hybrid_search_applies_author_filter(hybrid_adapter: QdrantAdapter) -> None:
    hybrid_adapter.add(
        [
            make_chunk(content="salud publica", author="Ana"),
            make_chunk(content="salud publica", author="Luis"),
        ],
        [[1.0, 0.0, 0.0], [1.0, 0.0, 0.0]],
    )

    results = hybrid_adapter.search("salud", [1.0, 0.0, 0.0], authors=["Luis"], top_k=10)

    assert results
    assert all(chunk.author == "Luis" for chunk in results)


def test_multi_author_filter_is_applied(adapter: QdrantAdapter) -> None:
    adapter.add(
        [
            make_chunk(content="a", author="Ana"),
            make_chunk(content="b", author="Luis"),
            make_chunk(content="c", author="Sara"),
        ],
        [[1.0, 0.0, 0.0], [1.0, 0.0, 0.0], [1.0, 0.0, 0.0]],
    )

    results = adapter.search("x", [1.0, 0.0, 0.0], authors=["Ana", "Luis"], top_k=10)

    assert results
    assert {chunk.author for chunk in results} == {"Ana", "Luis"}


def test_list_by_author_returns_all_chunks_without_score(
    adapter: QdrantAdapter,
) -> None:
    adapter.add(
        [
            make_chunk(content="a1", author="Ana", section=Section.ARTICULOS),
            make_chunk(content="a2", author="Ana", section=Section.ARTICULOS),
            make_chunk(content="a3", author="Ana", section=Section.PROYECTOS),
            make_chunk(content="l1", author="Luis", section=Section.ARTICULOS),
        ],
        [[1.0, 0.0, 0.0]] * 4,
    )

    articles = adapter.list_by_author("Ana", Section.ARTICULOS)
    everything = adapter.list_by_author("Ana")

    assert len(articles) == 2
    assert len(everything) == 3
    assert all(chunk.score is None for chunk in everything)

