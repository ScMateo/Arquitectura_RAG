"""Unit tests for the answer support helpers (citations, facts, refusals)."""

from app.application.services.answer_support import (
    align_citations,
    cited_chunks,
    enforce_verified_counts,
    insufficient_answer,
    is_pure_count_question,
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


def test_align_citations_renumbers_markers_to_the_kept_sources() -> None:
    chunks = [
        make_chunk(content="uno"),
        make_chunk(content="dos"),
        make_chunk(content="tres"),
    ]

    answer, sources = align_citations("El segundo [2] y el tercero [3].", chunks)

    assert answer == "El segundo [1] y el tercero [2]."
    assert sources == [chunks[1], chunks[2]]


def test_align_citations_keeps_repeated_markers_consistent() -> None:
    chunks = [make_chunk(content="uno"), make_chunk(content="dos")]

    answer, sources = align_citations("[2] primero, [2] otra vez.", chunks)

    assert answer == "[1] primero, [1] otra vez."
    assert sources == [chunks[1]]


def test_align_citations_leaves_the_answer_when_no_citation_is_valid() -> None:
    chunks = [make_chunk(content="uno")]

    answer, sources = align_citations("Sin citas [9].", chunks)

    assert answer == "Sin citas [9]."
    assert sources == chunks


FACTS = "- Elena Stashenko: 314 registros en la sección articulos"


def test_enforce_verified_counts_keeps_an_answer_with_the_official_total() -> None:
    answer = "Elena Stashenko ha publicado 314 artículos [1]."

    assert enforce_verified_counts(answer, FACTS) == answer


def test_enforce_verified_counts_replaces_a_partial_count() -> None:
    answer = "Elena Stashenko ha publicado 31 artículos [1]."

    assert enforce_verified_counts(answer, FACTS) == (
        "Según la hoja de vida completa, Elena Stashenko tiene 314 artículos "
        "registrados."
    )


def test_enforce_verified_counts_handles_comparisons() -> None:
    facts = (
        "- Elena Stashenko: 314 registros en la sección articulos\n"
        "- Olena Klimenko: 126 registros en la sección articulos"
    )

    assert enforce_verified_counts("Elena tiene más.", facts) == (
        "Según las hojas de vida completas: Elena Stashenko tiene 314 artículos "
        "registrados; Olena Klimenko tiene 126 artículos registrados."
    )


def test_enforce_verified_counts_ignores_answers_without_facts() -> None:
    assert enforce_verified_counts("Respuesta libre", "") == "Respuesta libre"


def test_enforce_verified_counts_does_not_accept_a_substring() -> None:
    facts = "- Elena Stashenko: 31 registros en la sección articulos"

    assert enforce_verified_counts("Elena tiene 314 artículos.", facts) == (
        "Según la hoja de vida completa, Elena Stashenko tiene 31 artículos "
        "registrados."
    )


def test_enforce_verified_counts_does_not_accept_one_inside_eleven() -> None:
    facts = "- Elena Stashenko: 1 registro en la sección articulos"

    assert enforce_verified_counts("Elena tiene 11 artículos.", facts) == (
        "Según la hoja de vida completa, Elena Stashenko tiene 1 artículo "
        "registrado."
    )


def test_enforce_verified_counts_handles_summary_facts() -> None:
    facts = "- Elena Stashenko: 314 artículos, 5 proyectos, 2 libros"

    assert enforce_verified_counts("Elena tiene 31 artículos y 1 proyecto.", facts) == (
        "Según la hoja de vida completa, Elena Stashenko tiene 314 artículos; "
        "5 proyectos; 2 libros."
    )


def test_enforce_verified_counts_handles_singular_summary_labels() -> None:
    facts = "- Elena Stashenko: 1 artículo, 1 proyecto"

    assert enforce_verified_counts("Elena tiene 2 artículos.", facts) == (
        "Según la hoja de vida completa, Elena Stashenko tiene 1 artículo; "
        "1 proyecto."
    )


def test_pure_count_accepts_que_cantidad() -> None:
    assert is_pure_count_question("¿Qué cantidad de artículos tiene Elena?")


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


def test_verified_facts_compares_counts_for_comparison_questions() -> None:
    store = FakeVectorStore()
    store.added_chunks = [
        make_chunk(
            content="Producción bibliográfica - Artículo uno",
            author="Ana",
            section=Section.ARTICULOS,
        ),
        make_chunk(
            content="Producción bibliográfica - Artículo dos",
            author="Luis",
            section=Section.ARTICULOS,
        ),
    ]
    analysis = QueryAnalysis(
        query_type=QueryType.SPECIFIC,
        researcher_names=("Ana", "Luis"),
        sections=(Section.ARTICULOS,),
    )

    facts = verified_facts(
        "Compara los artículos de Ana y Luis", analysis, RecordCounter(store)
    )

    assert facts == (
        "- Ana: 1 registro en la sección articulos\n"
        "- Luis: 1 registro en la sección articulos"
    )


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


def test_count_question_recognizes_comparison_phrasings() -> None:
    from app.application.services.answer_support import is_count_question

    assert is_count_question("¿Quién ha realizado más proyectos, Ana o Luis?")
    assert is_count_question("¿Quién ha publicado más libros, Ana o Luis?")
    assert is_count_question("¿Cuántos artículos tiene Ana?")
    assert not is_count_question("¿Qué artículos tiene Ana?")


def test_build_count_answer_adds_winner_and_singular_grammar() -> None:
    from app.application.services.answer_support import build_count_answer

    facts = (
        "- Ana: 1 registro en la sección proyectos\n"
        "- Luis: 2 registros en la sección proyectos"
    )

    answer = build_count_answer(facts, citation_count=2)

    assert answer == (
        "Según las hojas de vida completas: Ana tiene 1 proyecto registrado [1]; "
        "Luis tiene 2 proyectos registrados [2]. Por tanto, Luis tiene más [2]."
    )


def test_summary_facts_includes_official_totals() -> None:
    from app.application.services.answer_support import summary_facts

    store = FakeVectorStore()
    store.added_chunks = [
        make_chunk(
            content="Producción bibliográfica - Artículo uno",
            author="Ana",
            section=Section.ARTICULOS,
        ),
        make_chunk(
            content="Tipo de proyecto: uno",
            author="Ana",
            section=Section.PROYECTOS,
        ),
    ]
    analysis = QueryAnalysis(
        query_type=QueryType.SPECIFIC,
        researcher_names=("Ana",),
    )

    facts = summary_facts(analysis, RecordCounter(store))

    assert facts == "- Ana: 1 artículo, 1 proyecto"
