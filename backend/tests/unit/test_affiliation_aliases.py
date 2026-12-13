"""Pruebas de la derivación de acrónimos de grupos de investigación."""

from app.core.affiliations import group_aliases


def test_parenthetical_alias_is_detected() -> None:
    assert group_aliases(
        "Grupo de Investigacion en Gestion y Modelacion Ambiental (GAIA)"
    ) == {"GAIA"}


def test_prefix_alias_is_detected() -> None:
    assert group_aliases("CICOSVIDA: Ciencias del Comportamiento") == {"CICOSVIDA"}


def test_group_without_alias_returns_empty() -> None:
    assert group_aliases("Grupo de Investigación en Educación") == set()


def test_aliases_are_deduplicated() -> None:
    assert group_aliases("Grupo (GAIA) y GAIA (GAIA)") == {"GAIA"}
