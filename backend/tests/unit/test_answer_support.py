"""Unit tests for the answer support helpers (citations, facts, refusals)."""

from app.application.services.answer_support import (
    cited_chunks,
    insufficient_answer,
    normalize_citations,
    verified_facts,
)
from app.application.services.record_counter import RecordCounter
from app.domain.value_objects.query_analysis import QueryAnalysis
from app.domain.value_objects.query_type import QueryType
from app.domain.value_objects.section import Section
from tests.helpers import FakeVectorStore, make_chunk


def test_normalize_citations_unifies_full_width_markers() -> None:
    answer = "Uno 【1】, dos 【2†L1-L4】 y tres [3]."

    assert normalize_citations(answer) == "Uno [1], dos [2] y tres [3]."


def test_cited_chunks_accepts_full_width_markers() -> None:
    chunks = [make_chunk(content="uno"), make_chunk(content="dos")]

    assert cited_chunks("solo el segundo 【2】", chunks) == [chunks[1]]


def test_cited_chunks_falls_back_to_all_when_nothing_is_cited() -> None:
    chunks = [make_chunk(content="uno"), make_chunk(content="dos")]

    assert cited_chunks("sin citas", chunks) == chunks


def test_verified_facts_counts_records_for_counting_questions() -> None:
    store = FakeVectorStore()
    store.added_chunks = [
        make_chunk(
            content="Producción bibliográfica - Artículo uno",
            author="Ana",
            section=Section.ARTICULOS,
        )
    ]
    analysis = QueryAnalysis(
        query_type=QueryType.SPECIFIC,
        researcher_names=("Ana",),
        sections=(Section.ARTICULOS,),
    )

    facts = verified_facts("¿Cuántos artículos tiene Ana?", analysis, RecordCounter(store))

    assert facts == "- Ana: 1 registro en la sección articulos"


def test_verified_facts_is_empty_for_non_counting_questions() -> None:
    analysis = QueryAnalysis(
        query_type=QueryType.SPECIFIC,
        researcher_names=("Ana",),
        sections=(Section.ARTICULOS,),
    )

    assert verified_facts("¿Qué artículos tiene Ana?", analysis, RecordCounter(FakeVectorStore())) == ""


def test_insufficient_answer_names_the_researcher() -> None:
    analysis = QueryAnalysis(
        query_type=QueryType.SPECIFIC,
        researcher_names=("Ana  Perez",),
        sections=(Section.PROYECTOS,),
    )

    message = insufficient_answer(analysis)

    assert "No se encontraron registros de Ana Perez" in message


def test_insufficient_answer_mentions_the_empty_section_of_an_indexed_cv() -> None:
    store = FakeVectorStore()
    store.added_chunks = [make_chunk(content="Perfil", author="Ana")]
    analysis = QueryAnalysis(
        query_type=QueryType.SPECIFIC,
        researcher_names=("Ana",),
        sections=(Section.PROYECTOS,),
    )

    message = insufficient_answer(analysis, Section.PROYECTOS, RecordCounter(store))

    assert message == (
        "No se encontraron registros de Ana en la sección proyectos "
        "de su hoja de vida indexada."
    )


def test_insufficient_answer_reports_a_missing_cv() -> None:
    analysis = QueryAnalysis(
        query_type=QueryType.SPECIFIC,
        researcher_names=("Ana",),
        sections=(Section.PROYECTOS,),
    )

    message = insufficient_answer(
        analysis, Section.PROYECTOS, RecordCounter(FakeVectorStore())
    )

    assert message == "No se encontró la hoja de vida de Ana en el corpus indexado."


def test_insufficient_answer_is_generic_for_thematic_questions() -> None:
    analysis = QueryAnalysis(query_type=QueryType.GENERAL)

    assert insufficient_answer(analysis).startswith("No hay información suficiente")
