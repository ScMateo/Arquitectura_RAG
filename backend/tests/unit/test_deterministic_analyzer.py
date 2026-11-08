"""Unit tests for DeterministicQueryAnalyzer (token-free query classification)."""

from app.domain.value_objects.query_type import QueryType
from app.domain.value_objects.section import Section
from app.infrastructure.analysis import DeterministicQueryAnalyzer


def _analyzer() -> DeterministicQueryAnalyzer:
    return DeterministicQueryAnalyzer(
        ["Laura Gómez Gómez", "Diana Martínez Gómez", "Carlos Andrés Hernández Martínez"]
    )


def test_classifies_full_name_as_specific() -> None:
    analysis = _analyzer().analyze("¿Cuál es la formación de Laura Gómez Gómez?")

    assert analysis.query_type is QueryType.SPECIFIC
    assert analysis.researcher_names == ("Laura Gómez Gómez",)


def test_classifies_first_name_and_surname_as_specific() -> None:
    analysis = _analyzer().analyze("formación de Laura Gómez")

    assert analysis.query_type is QueryType.SPECIFIC
    assert analysis.researcher_names == ("Laura Gómez Gómez",)


def test_classifies_name_with_first_name_and_last_surname() -> None:
    analysis = _analyzer().analyze("artículos de Carlos Martínez")

    assert analysis.query_type is QueryType.SPECIFIC
    assert analysis.researcher_names == ("Carlos Andrés Hernández Martínez",)


def test_does_not_overmatch_names_sharing_first_name() -> None:
    analyzer = DeterministicQueryAnalyzer(
        ["María Camila Rodríguez Gómez", "María Camila Vargas Pérez"]
    )

    analysis = analyzer.analyze("formación de María Camila Rodríguez Gómez")

    assert analysis.researcher_names == ("María Camila Rodríguez Gómez",)


def test_does_not_match_bare_shared_surname() -> None:
    analysis = _analyzer().analyze("investigadores de apellido Gómez")

    assert analysis.query_type is QueryType.GENERAL
    assert analysis.researcher_names == ()


def test_matches_accents_and_case_insensitively() -> None:
    analysis = _analyzer().analyze("ARTICULOS DE laura gomez gomez")

    assert analysis.query_type is QueryType.SPECIFIC
    assert analysis.researcher_names == ("Laura Gómez Gómez",)


def test_detects_requested_section() -> None:
    analysis = _analyzer().analyze("¿Qué artículos tiene Laura Gómez Gómez?")

    assert Section.ARTICULOS in analysis.sections


def test_detects_negation_marker() -> None:
    analysis = _analyzer().analyze("¿hay algún investigador en astrofísica?")

    assert analysis.is_negative is False

    negated = _analyzer().analyze("no hay nadie en astrofísica")
    assert negated.is_negative is True


def test_general_query_has_no_names_nor_negative() -> None:
    analysis = _analyzer().analyze("¿Quiénes trabajan en inteligencia artificial?")

    assert analysis.query_type is QueryType.GENERAL
    assert analysis.researcher_names == ()
    assert analysis.is_negative is False


def test_detects_multi_topic_relational_query() -> None:
    analysis = _analyzer().analyze(
        "¿Qué investigadores trabajan en aprendizaje automático y además "
        "tienen experiencia en salud pública?"
    )

    assert analysis.is_multi_topic is True
    assert len(analysis.topics) == 2


def test_single_topic_query_is_not_multi_topic() -> None:
    analysis = _analyzer().analyze("¿Quiénes trabajan en procesamiento de lenguaje natural?")

    assert analysis.is_multi_topic is False
    assert analysis.topics == ()
