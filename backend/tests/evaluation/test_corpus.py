"""Tests for the synthetic evaluation corpus (PLAN_VALIDACION.md §4)."""

from evaluation.corpus import THEMES, build_researchers


def test_corpus_has_fifty_researchers() -> None:
    assert len(build_researchers()) == 50


def test_corpus_has_no_theme_leak_in_journals_and_domains() -> None:
    """Un tema no debe aparecer como nombre de revista/dominio en artículos de otro tema.

    Evita que "salud pública" (nombre de revista) contamine la recuperación y el
    re-ranking por cobertura de los artículos de otros temas.
    """
    researchers = build_researchers()
    for researcher in researchers:
        for theme, text in researcher.articles:
            if theme == "salud pública":
                continue
            assert "salud pública" not in text
            assert "salud publica" not in text


def test_corpus_assignments_cover_all_themes() -> None:
    themes_seen: set[str] = set()
    for researcher in build_researchers():
        themes_seen.update(researcher.themes)
    assert themes_seen == set(THEMES)
