"""Unit tests for deterministic partial-name resolution (no LLM)."""

from app.application.services.name_directory import NameDirectory
from app.domain.value_objects.query_analysis import QueryAnalysis
from app.domain.value_objects.query_type import QueryType
from app.domain.value_objects.researcher_metadata import ResearcherMetadata


class _StubProvider:
    def __init__(self) -> None:
        self._researchers = [
            ResearcherMetadata(
                researcher_id="0001",
                name="Carlos Andres Alvarez Ocampo",
                departamentos=("ANTIOQUIA",),
                grupos=("Fotónica",),
            ),
            ResearcherMetadata(
                researcher_id="0002",
                name="Carlos Fernando Cardona Colmenares",
                departamentos=("CALDAS",),
                grupos=("Grupo B",),
            ),
            ResearcherMetadata(
                researcher_id="0003",
                name="Ana Maria Lopez",
                departamentos=("META",),
                grupos=("Grupo C",),
            ),
            ResearcherMetadata(
                researcher_id="0004",
                name="Ana Maria Perez",
                departamentos=("META",),
                grupos=("Grupo C",),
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
        return []

    def list_by_affiliation(self, affiliation: str) -> list[ResearcherMetadata]:
        return []


def _general() -> QueryAnalysis:
    return QueryAnalysis(query_type=QueryType.GENERAL)


def test_resolves_a_unique_partial_name() -> None:
    directory = NameDirectory(_StubProvider())

    resolution = directory.resolve("¿Qué ha publicado Carlos Alvarez?", _general())

    assert resolution is not None
    assert resolution.is_ambiguous is False
    assert resolution.analysis.researcher_names == ("Carlos Andres Alvarez Ocampo",)
    assert resolution.analysis.query_type is QueryType.SPECIFIC


def test_lists_candidates_when_several_names_match() -> None:
    directory = NameDirectory(_StubProvider())

    resolution = directory.resolve("¿Quién es Ana Maria?", _general())

    assert resolution is not None
    assert resolution.is_ambiguous is True
    assert resolution.total == 2
    assert {candidate.name for candidate in resolution.candidates} == {
        "Ana Maria Lopez",
        "Ana Maria Perez",
    }


def test_disambiguation_includes_cv_links() -> None:
    directory = NameDirectory(_StubProvider())
    resolution = directory.resolve("¿Quién es Ana Maria?", _general())

    assert resolution is not None
    answer, sources = directory.build_disambiguation(
        "¿Quién es Ana Maria?", resolution
    )

    assert "2 investigadores" in answer
    assert "Ana Maria Lopez" in answer
    assert len(sources) == 2
    assert all(source.url.startswith("https://") for source in sources)


def test_does_nothing_when_a_full_name_was_already_detected() -> None:
    directory = NameDirectory(_StubProvider())
    analysis = QueryAnalysis(
        query_type=QueryType.SPECIFIC,
        researcher_names=("Carlos Andres Alvarez Ocampo",),
    )

    assert directory.resolve("Carlos Andres Alvarez Ocampo", analysis) is None


def test_does_nothing_for_a_general_topic_query() -> None:
    directory = NameDirectory(_StubProvider())

    assert directory.resolve("¿Quiénes trabajan en biodiversidad?", _general()) is None


def test_does_nothing_without_metadata() -> None:
    directory = NameDirectory(None)

    assert directory.resolve("¿Quién es Carlos Alvarez?", _general()) is None
