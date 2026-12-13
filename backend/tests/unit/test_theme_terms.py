"""Pruebas de la extracción determinista de frases temáticas."""

from __future__ import annotations

import pytest
from app.application.services.theme_terms import (
    best_theme_phrase,
    display_phrase,
    theme_phrases,
)


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("¿Qué investigadores trabajan en salud pública?", ("salud publica",)),
        ("¿Quiénes han publicado artículos sobre salud pública?", ("salud publica",)),
        ("¿Qué proyectos han hecho sobre cambio climático?", ("cambio climatico",)),
        ("¿Qué investigadores trabajan en ingeniería de minas?", ("ingenieria de minas",)),
        ("¿Quiénes investigan cáncer de mama?", ("cancer de mama",)),
    ],
)
def test_theme_phrases_strips_question_framing(
    query: str, expected: tuple[str, ...]
) -> None:
    assert theme_phrases(query)[:1] == expected


def test_theme_phrases_drops_affiliations_but_keeps_topic() -> None:
    assert theme_phrases(
        "¿Qué investigadores de Boyacá han trabajado en educación?", ["BOYACA"]
    ) == ("educacion",)
    assert theme_phrases(
        "¿Qué integrantes del grupo Ciencias de la Salud Humboldt han trabajado en educación?",
        ["Ciencias de la Salud Humboldt"],
    ) == ("educacion",)


def test_theme_phrases_keeps_topic_word_that_looks_like_affiliation() -> None:
    # "minas" puede ser el nombre de un grupo, pero aquí forma parte del tema.
    assert theme_phrases(
        "¿Qué investigadores trabajan en ingeniería de minas?", ["MINAS"]
    ) == ("ingenieria de minas",)


def test_theme_phrases_ignores_generic_qualifiers() -> None:
    assert theme_phrases("¿Qué artículos recientes hay sobre cáncer?")[0] == "cancer"


def test_theme_phrases_returns_empty_for_pure_framing() -> None:
    assert theme_phrases("hola, ¿qué puedes hacer?") == ()
    assert theme_phrases("¿quiénes son los investigadores?") == ()


def test_best_theme_phrase_returns_single_candidate() -> None:
    assert best_theme_phrase("¿Qué investigadores trabajan en salud pública?") == (
        "salud publica",
    )


def test_display_phrase_preserves_accents() -> None:
    assert display_phrase("¿Qué pasa con la salud pública?", "salud publica") == (
        "salud pública"
    )
    assert display_phrase("texto sin la frase", "salud publica") == "salud publica"
