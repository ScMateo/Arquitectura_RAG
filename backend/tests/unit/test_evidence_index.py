"""Pruebas del índice de evidencia SQLite/FTS5."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

import pytest
from app.domain.entities.chunk import Chunk
from app.domain.value_objects.cvlac_url import CvLACUrl
from app.domain.value_objects.section import Section
from app.infrastructure.search import (
    SqliteEvidenceIndex,
    SqliteEvidenceIndexBuilder,
    fts_query,
)


def make_chunk(
    content: str,
    author: str = "Ana",
    section: Section = Section.ARTICULOS,
    researcher_id: str = "0001",
    departamentos: Sequence[str] = ("ANTIOQUIA",),
    grupos: Sequence[str] = ("GAIA",),
) -> Chunk:
    return Chunk(
        content=content,
        author=author,
        section=section,
        url=CvLACUrl.for_researcher(researcher_id),
        researcher_id=researcher_id,
        departamentos=tuple(departamentos),
        grupos=tuple(grupos),
    )


@pytest.fixture()
def index(tmp_path: Path) -> SqliteEvidenceIndex:
    builder = SqliteEvidenceIndexBuilder(tmp_path / "evidence.sqlite")
    builder.add_chunks(
        [
            make_chunk(
                "Artículo sobre salud pública y determinantes sociales",
                author="Ana",
                researcher_id="0001",
            ),
            make_chunk(
                "Proyecto de salud pública en municipios",
                author="Ana",
                section=Section.PROYECTOS,
                researcher_id="0001",
            ),
            make_chunk(
                "Curso de salud pública",
                author="Luis",
                section=Section.FORMACION_COMPLEMENTARIA,
                researcher_id="0002",
                departamentos=("META",),
                grupos=("OTRO",),
            ),
            make_chunk(
                "Artículo sobre cáncer de mama",
                author="Marta",
                researcher_id="0003",
                departamentos=("META",),
                grupos=("OTRO",),
            ),
        ]
    )
    builder.finish()
    builder.close()
    evidence = SqliteEvidenceIndex(tmp_path / "evidence.sqlite")
    yield evidence
    evidence.close()


def test_search_matches_phrase_without_accents(index: SqliteEvidenceIndex) -> None:
    listing = index.search_phrases(("salud publica",), (), (), 10)

    authors = {chunk.author for chunk in listing.chunks}
    assert authors == {"Ana", "Luis"}
    assert listing.total == 2


def test_search_ranks_productive_sections_first(index: SqliteEvidenceIndex) -> None:
    listing = index.search_phrases(("salud publica",), (), (), 10)

    assert listing.chunks[0].author == "Ana"
    assert listing.chunks[0].section in (Section.ARTICULOS, Section.PROYECTOS)
    assert listing.chunks[0].score == 2.0  # dos fragmentos con la frase
    assert listing.chunks[-1].author == "Luis"


def test_search_filters_by_section(index: SqliteEvidenceIndex) -> None:
    listing = index.search_phrases(
        ("salud publica",), (Section.FORMACION_COMPLEMENTARIA,), (), 10
    )

    assert [chunk.author for chunk in listing.chunks] == ["Luis"]


def test_search_filters_by_affiliation(index: SqliteEvidenceIndex) -> None:
    listing = index.search_phrases(("salud publica",), (), ("META",), 10)

    assert [chunk.author for chunk in listing.chunks] == ["Luis"]


def test_search_filters_by_group_alias(tmp_path: Path) -> None:
    builder = SqliteEvidenceIndexBuilder(tmp_path / "alias.sqlite")
    builder.add_chunks(
        [
            make_chunk(
                "Proyecto sobre inteligencia artificial",
                author="Ana",
                grupos=("Grupo de Investigacion en Gestion y Modelacion Ambiental (GAIA)",),
            )
        ]
    )
    builder.finish()
    builder.close()
    evidence = SqliteEvidenceIndex(tmp_path / "alias.sqlite")

    listing = evidence.search_phrases(
        ("inteligencia artificial",), (), ("GAIA",), 10
    )
    evidence.close()

    assert [chunk.author for chunk in listing.chunks] == ["Ana"]


def test_search_reports_total_when_listing_is_capped(index: SqliteEvidenceIndex) -> None:
    listing = index.search_phrases(("salud publica",), (), (), 1)

    assert len(listing.chunks) == 1
    assert listing.total == 2


def test_search_returns_empty_for_unknown_phrase(index: SqliteEvidenceIndex) -> None:
    listing = index.search_phrases(("computacion cuantica",), (), (), 10)

    assert listing.chunks == ()
    assert listing.total == 0


def test_builder_is_idempotent(tmp_path: Path) -> None:
    builder = SqliteEvidenceIndexBuilder(tmp_path / "idempotent.sqlite")
    chunk = make_chunk("Artículo sobre biodiversidad")
    builder.add_chunks([chunk])
    builder.add_chunks([chunk])
    stats = builder.finish()
    builder.close()

    assert stats["chunks"] == 1


def test_builder_reset_rebuilds_cleanly(tmp_path: Path) -> None:
    builder = SqliteEvidenceIndexBuilder(tmp_path / "reset.sqlite")
    builder.add_chunks([make_chunk("Artículo sobre biodiversidad")])
    builder.finish()
    builder.reset()
    builder.add_chunks([make_chunk("Artículo sobre cáncer", author="Luis", researcher_id="0009")])
    stats = builder.finish()
    builder.close()

    assert stats["chunks"] == 1


def test_reader_sees_a_rebuilt_index_without_restart(tmp_path: Path) -> None:
    path = tmp_path / "reload.sqlite"
    builder = SqliteEvidenceIndexBuilder(path)
    builder.add_chunks([make_chunk("Artículo sobre biodiversidad", author="Ana")])
    builder.finish()
    builder.close()

    reader = SqliteEvidenceIndex(path)
    assert [chunk.author for chunk in reader.search_phrases(("biodiversidad",), (), (), 5).chunks] == ["Ana"]

    rebuilt = SqliteEvidenceIndexBuilder(path)
    rebuilt.reset()
    rebuilt.add_chunks(
        [make_chunk("Artículo sobre biodiversidad", author="Luis", researcher_id="0009")]
    )
    rebuilt.finish()
    rebuilt.close()

    listing = reader.search_phrases(("biodiversidad",), (), (), 5)
    reader.close()

    assert [chunk.author for chunk in listing.chunks] == ["Luis"]


def test_fts_query_builds_quoted_phrases() -> None:
    assert fts_query(["salud pública", "public health"]) == (
        '"salud publica" OR "public health"'
    )
    assert fts_query(["", " "]) is None


def test_missing_index_raises(tmp_path: Path) -> None:
    from app.infrastructure.search import EvidenceIndexError

    with pytest.raises(EvidenceIndexError):
        SqliteEvidenceIndex(tmp_path / "no-existe.sqlite")
