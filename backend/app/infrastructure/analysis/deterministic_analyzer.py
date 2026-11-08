"""Deterministic query analyzer (implements IQueryAnalyzer).

Replaces the LLM-based query classification with rule-based detection, so each
question no longer spends tokens on intent detection (METODOS_OPTIMIZACION.md):
researcher names are matched against a known index, the requested CvLAC
sections are inferred from keywords, and negation markers are detected by
simple rules. The result is a QueryAnalysis with the same contract the
LLM-based analyzer produced.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Sequence

from ...core.constants import SECTION_KEYWORDS
from ...domain.value_objects.query_analysis import QueryAnalysis
from ...domain.value_objects.query_type import QueryType
from ...domain.value_objects.section import Section

_NEGATION_MARKERS = (
    "no hay",
    "no existe",
    "no se encuentra",
    "no registra",
    "ningun",
    "ningún",
    "ninguna",
    "nadie",
    "sin informacion",
    "sin información",
)

# Conjunciones que separan temas en una consulta relacional.
_MULTI_TOPIC_SPLIT_RE = re.compile(r"\b(?:y|ademas|además|tambien|también)\b")


def fold_text(text: str) -> str:
    """Lowercase and strip accents so "Gómez" matches "gomez"."""
    normalized = unicodedata.normalize("NFD", text)
    without_accents = "".join(
        char for char in normalized if unicodedata.category(char) != "Mn"
    )
    return without_accents.lower()


class DeterministicQueryAnalyzer:
    """Clasifica consultas por reglas, sin consumir cuota del LLM."""

    def __init__(self, researcher_names: Sequence[str] | None = None) -> None:
        # Longest names first so more specific matches win.
        self._names = sorted(researcher_names or (), key=len, reverse=True)
        self._folded_names = [fold_text(name) for name in self._names]

    def analyze(self, query: str) -> QueryAnalysis:
        folded_query = fold_text(query)
        names = self._match_names(folded_query)
        sections = self._match_sections(folded_query)
        return QueryAnalysis(
            query_type=QueryType.SPECIFIC if names else QueryType.GENERAL,
            researcher_names=tuple(names),
            sections=tuple(sections),
            is_negative=self._is_negative(folded_query),
            topics=tuple(self._split_topics(folded_query)),
        )

    def _match_names(self, folded_query: str) -> list[str]:
        """Return known names mentioned in the query.

        Two levels, from most to least specific, to avoid over-matching shared
        names/surnames:

        1. Exact: every token of the name appears in the query (the full name,
           as used by the evaluation corpus). Unambiguous.
        2. Partial (only if no exact match): the first token and the *last*
           surname both appear. Catches "nombre + apellido" without matching
           names that only share a first name or a middle name.
        """
        query_words = set(re.findall(r"[a-záéíóúüñ0-9]+", folded_query))

        def _tokens(folded: str) -> list[str]:
            return re.findall(r"[a-záéíóúüñ0-9]+", folded)

        exact = [
            name
            for name, folded in zip(self._names, self._folded_names)
            if (tokens := _tokens(folded)) and all(token in query_words for token in tokens)
        ]
        if exact:
            return exact

        return [
            name
            for name, folded in zip(self._names, self._folded_names)
            if (tokens := _tokens(folded))
            and len(tokens) >= 2
            and tokens[0] in query_words
            and tokens[-1] in query_words
        ]

    @staticmethod
    def _match_sections(folded_query: str) -> list[Section]:
        found: list[Section] = []
        for section, keywords in SECTION_KEYWORDS:
            if any(
                re.search(
                    rf"\b{re.escape(fold_text(word))}(es|s)?\b", folded_query
                )
                for word in keywords
            ):
                found.append(Section(section))
        return found

    @staticmethod
    def _is_negative(folded_query: str) -> bool:
        return any(marker in folded_query for marker in _NEGATION_MARKERS)

    @staticmethod
    def _split_topics(folded_query: str) -> list[str]:
        """Divide la consulta en frases temáticas por conjunciones.

        Devuelve los temas separados (mínimo 3 caracteres) solo cuando hay más
        de uno; si la consulta no combina temas, devuelve una lista vacía.
        """
        parts = _MULTI_TOPIC_SPLIT_RE.split(folded_query)
        parts = [part.strip() for part in parts if len(part.strip()) >= 3]
        if len(parts) < 2:
            return []
        return parts
