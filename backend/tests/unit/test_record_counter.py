"""Unit tests for deterministic record counting over complete sections."""

from app.application.services.record_counter import RecordCounter
from app.domain.value_objects.section import Section

from tests.helpers import FakeVectorStore, make_chunk

_ARTICLE = "Producción bibliográfica - Artículo"
_PROJECT = "Tipo de proyecto: Investigación y desarrollo"


def _store() -> FakeVectorStore:
    store = FakeVectorStore()
    store.added_chunks = [
        make_chunk(
            content=f"{_ARTICLE} uno", author="Ana", section=Section.ARTICULOS
        ),
        make_chunk(
            content=f"{_ARTICLE} dos {_ARTICLE} tres",
            author="Ana",
            section=Section.ARTICULOS,
        ),
        make_chunk(
            content=f"{_ARTICLE} cuatro", author="Luis", section=Section.ARTICULOS
        ),
        make_chunk(
            content=f"{_PROJECT} uno", author="Ana", section=Section.PROYECTOS
        ),
    ]
    return store


def test_count_matches_record_markers_per_author_and_section() -> None:
    counter = RecordCounter(_store())

    assert counter.count("Ana", Section.ARTICULOS) == 3
    assert counter.count("Luis", Section.ARTICULOS) == 1
    assert counter.count("Ana", Section.PROYECTOS) == 1


def test_count_returns_zero_when_the_section_is_empty() -> None:
    counter = RecordCounter(_store())

    assert counter.count("Ana", Section.LIBROS) == 0


def test_count_returns_none_for_sections_without_validated_marker() -> None:
    counter = RecordCounter(_store())

    assert counter.count("Ana", Section.FORMACION_ACADEMICA) is None


def test_count_many_skips_non_countable_sections() -> None:
    counter = RecordCounter(_store())

    counts = counter.count_many(("Ana", "Luis"), Section.FORMACION_ACADEMICA)

    assert counts == {}


def test_has_cv_detects_indexed_researchers_only() -> None:
    counter = RecordCounter(_store())

    assert counter.has_cv("Ana") is True
    assert counter.has_cv("Nadie") is False
