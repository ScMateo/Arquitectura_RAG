"""Unit tests for the deterministic affiliation directory (HU-05, no LLM)."""

from app.application.services.affiliation_directory import (
    MAX_LISTED,
    AffiliationDirectory,
)
from app.domain.value_objects.query_analysis import QueryAnalysis
from app.domain.value_objects.query_type import QueryType
from app.domain.value_objects.researcher_metadata import ResearcherMetadata


class _StubProvider:
    def __init__(self) -> None:
        self._researchers = [
            ResearcherMetadata(
                researcher_id="0001",
                name="Ana Gómez",
                departamentos=("ANTIOQUIA",),
                grupos=("Biología vegetal",),
            ),
            ResearcherMetadata(
                researcher_id="0002",
                name="Luis Pérez",
                departamentos=("ANTIOQUIA",),
                grupos=("Biología vegetal", "Grupo B"),
            ),
        ]

    def get(self, researcher_id: str) -> ResearcherMetadata | None:
        return next(
            (
                researcher
                for researcher in self._researchers
                if researcher.researcher_id == researcher_id
            ),
            None,
        )

    def list_researchers(self) -> list[ResearcherMetadata]:
        return list(self._researchers)

    def list_affiliations(self) -> list[str]:
        return ["ANTIOQUIA", "Biología vegetal", "Grupo B"]

    def list_by_affiliation(self, affiliation: str) -> list[ResearcherMetadata]:
        return [
            researcher
            for researcher in self._researchers
            if affiliation in (*researcher.departamentos, *researcher.grupos)
        ]


def _analysis(affiliation: str = "Biología vegetal") -> QueryAnalysis:
    return QueryAnalysis(
        query_type=QueryType.GENERAL,
        affiliations=(affiliation,),
    )


def test_lists_members_of_a_group() -> None:
    directory = AffiliationDirectory(_StubProvider())

    result = directory.build_listing(
        "¿Qué investigadores pertenecen al grupo Biología vegetal?",
        _analysis(),
    )

    assert result is not None
    answer, sources = result
    assert "2 investigadores" in answer
    assert "Ana Gómez" in answer and "Luis Pérez" in answer
    assert len(sources) == 2
    assert sources[0].url.endswith("cod_rh=0001")
    assert sources[0].section == "identificacion"


def test_does_not_list_when_the_query_has_a_topic() -> None:
    directory = AffiliationDirectory(_StubProvider())

    result = directory.build_listing(
        "¿Qué investigadores han trabajado en biodiversidad en Antioquia?",
        _analysis("ANTIOQUIA"),
    )

    assert result is None


def test_thematic_membership_query_is_not_a_pure_listing() -> None:
    directory = AffiliationDirectory(_StubProvider())

    result = directory.build_listing(
        "¿Qué integrantes del grupo Biología vegetal han trabajado en educación?",
        _analysis(),
    )

    assert result is None


def test_returns_none_without_affiliation_metadata() -> None:
    directory = AffiliationDirectory(None)

    result = directory.build_listing(
        "¿Qué investigadores pertenecen al grupo Biología vegetal?",
        _analysis(),
    )

    assert result is None


def test_sources_for_names_returns_cv_links_without_chunks() -> None:
    directory = AffiliationDirectory(_StubProvider())

    sources = directory.sources_for_names(["ANA GÓMEZ", "Nombre Desconocido"])

    assert len(sources) == 1
    assert sources[0].author == "Ana Gómez"
    assert sources[0].url.endswith("cod_rh=0001")
    assert sources[0].section == "identificacion"


def test_caps_the_number_of_names_and_sources() -> None:
    class _ManyProvider(_StubProvider):
        def list_by_affiliation(self, affiliation: str):
            return [
                ResearcherMetadata(
                    researcher_id=f"{index:04d}",
                    name=f"Persona {index}",
                    departamentos=("ANTIOQUIA",),
                    grupos=("Biología vegetal",),
                )
                for index in range(MAX_LISTED + 5)
            ]

    directory = AffiliationDirectory(_ManyProvider())

    result = directory.build_listing(
        "¿Quiénes integran el grupo Biología vegetal?",
        _analysis(),
    )

    assert result is not None
    answer, sources = result
    assert f"{MAX_LISTED + 5} investigadores" in answer
    assert "Hay 5 más" in answer
    assert len(sources) == MAX_LISTED
