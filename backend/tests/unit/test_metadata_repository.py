"""Unit tests for the CSV metadata repository (join by cod_rh)."""

import csv

from app.infrastructure.repositories.metadata_repository import CsvMetadataRepository

_HEADER = ["departamento", "grupo_investigacion", "nombre_persona", "enlace_cvlac"]


def _url(cod_rh: str) -> str:
    return (
        "https://scienti.minciencias.gov.co/cvlac/visualizador/"
        f"generarCurriculoCv.do?cod_rh={cod_rh}"
    )


def _write(path, rows) -> None:
    with open(path, "w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(_HEADER)
        writer.writerows(rows)


def test_get_aggregates_multi_affiliation_rows(tmp_path) -> None:
    path = tmp_path / "metadata.csv"
    _write(
        path,
        [
            ["ANTIOQUIA", "Grupo A", "Ana Gomez", _url("0001")],
            ["CUNDINAMARCA", "Grupo B", "Ana Gomez", _url("0001")],
            ["ANTIOQUIA", "Grupo A", "Ana Gomez", _url("0001")],
        ],
    )

    metadata = CsvMetadataRepository(str(path)).get("0001")

    assert metadata is not None
    assert metadata.name == "Ana Gomez"
    assert metadata.departamentos == ("ANTIOQUIA", "CUNDINAMARCA")
    assert metadata.grupos == ("Grupo A", "Grupo B")


def test_get_returns_none_for_unknown_researcher(tmp_path) -> None:
    path = tmp_path / "metadata.csv"
    _write(path, [["META", "Grupo", "Luis", _url("0002")]])

    assert CsvMetadataRepository(str(path)).get("9999") is None


def test_list_researchers_is_sorted_by_researcher_id(tmp_path) -> None:
    path = tmp_path / "metadata.csv"
    _write(
        path,
        [
            ["META", "Grupo", "B", _url("0002")],
            ["META", "Grupo", "A", _url("0001")],
        ],
    )

    researchers = CsvMetadataRepository(str(path)).list_researchers()

    assert [researcher.researcher_id for researcher in researchers] == ["0001", "0002"]


def test_rows_without_cod_rh_are_ignored(tmp_path) -> None:
    path = tmp_path / "metadata.csv"
    _write(
        path,
        [
            ["META", "Grupo", "Sin enlace", ""],
            ["META", "Grupo", "Con enlace", _url("0003")],
        ],
    )

    researchers = CsvMetadataRepository(str(path)).list_researchers()

    assert [researcher.researcher_id for researcher in researchers] == ["0003"]


def test_list_affiliations_deduplicates_departments_and_groups(tmp_path) -> None:
    path = tmp_path / "metadata.csv"
    _write(
        path,
        [
            ["ANTIOQUIA", "Grupo A", "Ana", _url("0001")],
            ["ANTIOQUIA", "Grupo B", "Luis", _url("0002")],
        ],
    )

    affiliations = CsvMetadataRepository(str(path)).list_affiliations()

    assert affiliations == ["ANTIOQUIA", "Grupo A", "Grupo B"]


def test_list_by_affiliation_returns_all_members(tmp_path) -> None:
    path = tmp_path / "metadata.csv"
    _write(
        path,
        [
            ["ANTIOQUIA", "Grupo A", "Zulema", _url("0003")],
            ["ANTIOQUIA", "Grupo B", "Ana", _url("0001")],
            ["META", "Grupo A", "Luis", _url("0002")],
        ],
    )
    repository = CsvMetadataRepository(str(path))

    members = repository.list_by_affiliation("Grupo A")

    assert [member.name for member in members] == ["Luis", "Zulema"]
    assert repository.list_by_affiliation("No existe") == []


def test_group_acronym_is_an_alias_for_the_full_name(tmp_path) -> None:
    path = tmp_path / "metadata.csv"
    _write(
        path,
        [
            [
                "ANTIOQUIA",
                "Grupo de Investigación en Gestión y Modelación Ambiental (GAIA)",
                "Ana",
                _url("0001"),
            ],
            [
                "ANTIOQUIA",
                "Grupo de Investigación en Gestión y Modelación Ambiental (GAIA)",
                "Luis",
                _url("0002"),
            ],
        ],
    )
    repository = CsvMetadataRepository(str(path))

    assert "GAIA" in repository.list_affiliations()
    members = repository.list_by_affiliation("GAIA")

    assert [member.name for member in members] == ["Ana", "Luis"]
