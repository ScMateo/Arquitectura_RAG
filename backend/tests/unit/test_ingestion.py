"""Unit tests for the ingestion pipeline (cleaner, chunker, normalizer, ingestor, indexer)."""

import csv
from collections.abc import Sequence

import pytest
from app.domain.entities.chunk import Chunk
from app.domain.value_objects.researcher_metadata import ResearcherMetadata
from app.domain.value_objects.section import Section
from app.infrastructure.ingestion.chunker import LogicalUnitChunker
from app.infrastructure.ingestion.cleaner import Cleaner
from app.infrastructure.ingestion.indexer import Indexer
from app.infrastructure.ingestion.ingestor import CsvIngestor
from app.infrastructure.ingestion.normalizer import AcronymNormalizer

from tests.helpers import FakeEmbeddingProvider, FakeVectorStore, make_chunk


def _write_csv(path, header: Sequence[str], rows: Sequence[Sequence[str]]) -> None:
    with open(path, "w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file, delimiter="|", quoting=csv.QUOTE_ALL)
        writer.writerow(header)
        writer.writerows(rows)


def _build_ingestor() -> CsvIngestor:
    return CsvIngestor(Cleaner(), AcronymNormalizer(), LogicalUnitChunker())


# --- Cleaner ---


def test_cleaner_unescapes_entities_and_strips_control_chars() -> None:
    assert Cleaner().clean('Hola &amp; mundo\n"x"\t') == "Hola & mundo x"


def test_cleaner_collapses_whitespace() -> None:
    assert Cleaner().clean("a   b\n\nc") == "a b c"


# --- Chunker ---


def test_chunker_combines_small_sentences() -> None:
    result = LogicalUnitChunker(max_chunk_size=1000).chunk(Section.ARTICULOS, "Uno. Dos. Tres.")
    assert result == ["Uno. Dos. Tres."]


def test_chunker_splits_when_exceeding_max_size() -> None:
    result = LogicalUnitChunker(max_chunk_size=10).chunk(
        Section.ARTICULOS, "aaaaaa. bbbbbb. cccccc."
    )
    assert len(result) == 3
    assert all(len(chunk) <= 10 for chunk in result)


# --- Normalizer (HU-09) ---


def test_normalizer_applies_mapping_case_insensitive() -> None:
    normalizer = AcronymNormalizer({"UNAL": "Universidad Nacional de Colombia"})
    assert normalizer.normalize("trabaja en UNAL desde 2020") == (
        "trabaja en Universidad Nacional de Colombia desde 2020"
    )


def test_normalizer_without_mapping_is_noop() -> None:
    text = "texto sin acronimos"
    assert AcronymNormalizer().normalize(text) == text


def test_normalizer_respects_word_boundaries() -> None:
    normalizer = AcronymNormalizer({"IA": "Inteligencia Artificial"})
    assert normalizer.normalize("media") == "media"


# --- CsvIngestor ---


def test_csv_ingestor_produces_chunks_with_metadata(tmp_path) -> None:
    path = tmp_path / "investigadores.csv"
    _write_csv(
        path,
        ["identificacion", "articulos", "url_cvlac"],
        [
            [
                "Nombre Juan Perez Nacionalidad Colombiana Sexo Masculino",
                "Uno. Dos.",
                "https://example.org/cv/1",
            ]
        ],
    )

    chunks = _build_ingestor().ingest(str(path))

    assert {chunk.section for chunk in chunks} == {
        Section.IDENTIFICACION,
        Section.ARTICULOS,
    }
    article = next(chunk for chunk in chunks if chunk.section is Section.ARTICULOS)
    assert article.author == "Juan Perez"
    assert article.url.value == "https://example.org/cv/1"
    assert article.content == "Uno. Dos."


def test_csv_ingestor_handles_missing_trailing_fields(tmp_path) -> None:
    path = tmp_path / "trailing.csv"
    _write_csv(
        path,
        ["identificacion", "articulos", "url_cvlac", "software"],
        [
            [
                "Nombre Ana Gomez Nacionalidad Colombiana Sexo Femenino",
                "Solo.",
                "https://example.org/cv/2",
            ]
        ],
    )

    chunks = _build_ingestor().ingest(str(path))

    assert Section.SOFTWARE not in {chunk.section for chunk in chunks}
    assert any(chunk.section is Section.ARTICULOS for chunk in chunks)


# --- Indexer ---


class _StubIngestor:
    def ingest(self, csv_path: str) -> Sequence[Chunk]:
        return [make_chunk(content="a"), make_chunk(content="bb")]

    def ingest_rows(self, csv_path: str):
        yield "0001", [make_chunk(content="a")]
        yield "0002", [make_chunk(content="bb")]


class _ManyIngestor:
    def ingest(self, csv_path: str) -> Sequence[Chunk]:
        return [make_chunk(content=f"c{index}") for index in range(5)]

    def ingest_rows(self, csv_path: str):
        for index in range(5):
            yield f"{index:04d}", [make_chunk(content=f"c{index}")]


def test_indexer_embeds_and_stores() -> None:
    embeddings = FakeEmbeddingProvider()
    vector_store = FakeVectorStore()
    indexer = Indexer(_StubIngestor(), embeddings, vector_store)

    indexer.index("cualquier.csv")

    assert len(vector_store.added_chunks) == 2
    assert len(vector_store.added_vectors) == 2
    assert embeddings.document_calls == [["a", "bb"]]


def test_indexer_embeds_in_batches() -> None:
    embeddings = FakeEmbeddingProvider()
    vector_store = FakeVectorStore()
    indexer = Indexer(_ManyIngestor(), embeddings, vector_store)

    indexer.index("cualquier.csv", batch_size=2)

    assert len(vector_store.added_chunks) == 5
    assert [len(call) for call in embeddings.document_calls] == [2, 2, 1]


def test_indexer_resumes_from_checkpoint(tmp_path) -> None:
    checkpoint = tmp_path / "index.checkpoint.json"
    checkpoint.write_text('{"rows": 3, "points": 3}', encoding="utf-8")
    embeddings = FakeEmbeddingProvider()
    vector_store = FakeVectorStore()
    indexer = Indexer(_ManyIngestor(), embeddings, vector_store)

    indexed = indexer.index(
        "cualquier.csv", batch_size=2, checkpoint_path=str(checkpoint)
    )

    assert indexed == 2
    assert [chunk.content for chunk in vector_store.added_chunks] == ["c3", "c4"]
    assert '"rows": 5' in checkpoint.read_text(encoding="utf-8")


def test_indexer_writes_checkpoint_when_finishing(tmp_path) -> None:
    checkpoint = tmp_path / "index.checkpoint.json"
    vector_store = FakeVectorStore()
    indexer = Indexer(_ManyIngestor(), FakeEmbeddingProvider(), vector_store)

    indexer.index("cualquier.csv", batch_size=2, checkpoint_path=str(checkpoint))

    assert len(vector_store.added_chunks) == 5
    assert '"rows": 5' in checkpoint.read_text(encoding="utf-8")


def test_indexer_rejects_non_positive_batch_size() -> None:
    indexer = Indexer(_StubIngestor(), FakeEmbeddingProvider(), FakeVectorStore())

    with pytest.raises(ValueError):
        indexer.index("cualquier.csv", batch_size=0)


# --- Metadata enrichment (cod_rh join) ---


class _StubMetadataProvider:
    def __init__(self, entries: dict[str, ResearcherMetadata]) -> None:
        self._entries = entries

    def get(self, researcher_id: str) -> ResearcherMetadata | None:
        return self._entries.get(researcher_id)

    def list_researchers(self) -> list[ResearcherMetadata]:
        return list(self._entries.values())


def _cv_url(cod_rh: str) -> str:
    return (
        "https://scienti.minciencias.gov.co/cvlac/visualizador/"
        f"generarCurriculoCv.do?cod_rh={cod_rh}"
    )


def test_csv_ingestor_uses_metadata_name_and_affiliations(tmp_path) -> None:
    path = tmp_path / "investigadores.csv"
    _write_csv(
        path,
        ["identificacion", "articulos", "url_cvlac"],
        [["Nombre JUAN PEREZ Nacionalidad Colombiana", "Uno.", _cv_url("0001")]],
    )
    provider = _StubMetadataProvider(
        {
            "0001": ResearcherMetadata(
                researcher_id="0001",
                name="Juan Pérez",
                departamentos=("META",),
                grupos=("Grupo X",),
            )
        }
    )
    ingestor = CsvIngestor(Cleaner(), AcronymNormalizer(), LogicalUnitChunker(), provider)

    chunks = ingestor.ingest(str(path))

    article = next(chunk for chunk in chunks if chunk.section is Section.ARTICULOS)
    assert article.author == "Juan Pérez"
    assert article.researcher_id == "0001"
    assert article.departamentos == ("META",)
    assert article.grupos == ("Grupo X",)


def test_csv_ingestor_handles_fields_above_csv_default_limit(tmp_path) -> None:
    path = tmp_path / "large.csv"
    _write_csv(
        path,
        ["identificacion", "articulos", "url_cvlac"],
        [
            [
                "Nombre Luis Grande Nacionalidad Colombiana",
                "Articulo. " * 20000,
                _cv_url("0003"),
            ]
        ],
    )

    chunks = CsvIngestor(Cleaner(), AcronymNormalizer(), LogicalUnitChunker()).ingest(
        str(path)
    )

    assert any(chunk.section is Section.ARTICULOS for chunk in chunks)


def test_csv_ingestor_extracts_researcher_id_without_metadata(tmp_path) -> None:
    path = tmp_path / "investigadores.csv"
    _write_csv(
        path,
        ["identificacion", "articulos", "url_cvlac"],
        [["Nombre Ana Gomez Nacionalidad Colombiana", "Dos.", _cv_url("0002")]],
    )

    chunks = CsvIngestor(Cleaner(), AcronymNormalizer(), LogicalUnitChunker()).ingest(
        str(path)
    )

    article = next(chunk for chunk in chunks if chunk.section is Section.ARTICULOS)
    assert article.researcher_id == "0002"
    assert article.departamentos == ()
    assert article.grupos == ()
