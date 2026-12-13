"""Unit tests for core normalization and acronym extraction (HU-09)."""

from app.core.normalization import (
    extract_abbreviations,
    extract_parenthetical_acronyms,
    extract_prefix_acronyms,
    extract_uppercase_tokens,
    fold_text,
    normalize_key,
)


def test_fold_text_removes_accents_and_case() -> None:
    assert fold_text("Gómez  Núñez") == "gomez  nunez"


def test_normalize_key_removes_punctuation_and_extra_spaces() -> None:
    assert normalize_key("  Universidad   Nacional, de Colombia. ") == (
        "universidad nacional de colombia"
    )


def test_parenthetical_acronym_keeps_preceding_context() -> None:
    candidates = extract_parenthetical_acronyms(
        "Grupo de Investigación en Gestión y Modelación Ambiental (GAIA)"
    )

    assert len(candidates) == 1
    assert candidates[0].acronym == "GAIA"
    assert candidates[0].kind == "parenthetical"
    assert "Grupo de Investigación" in candidates[0].context


def test_parenthetical_lowercase_text_is_not_an_acronym() -> None:
    assert extract_parenthetical_acronyms("Grupo (en construcción)") == []


def test_prefix_acronym_keeps_following_context() -> None:
    candidates = extract_prefix_acronyms(
        "CICOSVIDA: Ciencias de la salud y vida"
    )

    assert len(candidates) == 1
    assert candidates[0].acronym == "CICOSVIDA"
    assert candidates[0].kind == "prefix"
    assert "Ciencias de la salud" in candidates[0].context


def test_uppercase_tokens_exclude_generic_stopwords() -> None:
    assert extract_uppercase_tokens("UNAL DE COLOMBIA y UIS") == [
        "UNAL",
        "COLOMBIA",
        "UIS",
    ]


def test_abbreviations_keep_the_period() -> None:
    assert extract_abbreviations("Univ. Nac. de Colombia, s.f.") == [
        "Univ.",
        "Nac.",
        "s.f.",
    ]
