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

from ...core.constants import SECTION_KEYWORDS, SECTION_WEAK_KEYWORDS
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

# Tope de afiliaciones detectadas para no sobrerrestringir la búsqueda.
_MAX_AFFILIATIONS = 5


def fold_text(text: str) -> str:
    """Lowercase and strip accents so "Gómez" matches "gomez"."""
    normalized = unicodedata.normalize("NFD", text)
    without_accents = "".join(
        char for char in normalized if unicodedata.category(char) != "Mn"
    )
    return without_accents.lower()


class DeterministicQueryAnalyzer:
    """Clasifica consultas por reglas, sin consumir cuota del LLM."""

    def __init__(
        self,
        researcher_names: Sequence[str] | None = None,
        affiliations: Sequence[str] | None = None,
    ) -> None:
        # Longest names first so more specific matches win.
        self._names = sorted(researcher_names or (), key=len, reverse=True)
        self._folded_names = [fold_text(name) for name in self._names]
        # Afiliaciones (departamentos y grupos) tal como vienen del CSV de
        # metadatos; se comparan sin acentos y con límites de palabra.
        self._affiliations = sorted(
            (name for name in (affiliations or ()) if len(name.strip()) >= 4),
            key=len,
            reverse=True,
        )
        self._folded_affiliations = [fold_text(name) for name in self._affiliations]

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
            affiliations=tuple(self._match_affiliations(folded_query)),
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

    def _match_affiliations(self, folded_query: str) -> list[str]:
        """Devuelve las afiliaciones mencionadas en la consulta.

        Compara la frase completa (sin acentos) con límites de palabra para no
        confundir "META" con "metadatos". Las listas de departamentos y grupos
        se cargan del CSV de metadatos, así que el coste no depende del número
        de fragmentos indexados.
        """
        matches: list[str] = []
        for affiliation, folded in zip(self._affiliations, self._folded_affiliations):
            if self._contains_phrase(folded_query, folded):
                matches.append(affiliation)
                if len(matches) >= _MAX_AFFILIATIONS:
                    break
        return matches

    @staticmethod
    def _contains_phrase(folded_query: str, folded_phrase: str) -> bool:
        start = folded_query.find(folded_phrase)
        while start != -1:
            end = start + len(folded_phrase)
            left_ok = start == 0 or not folded_query[start - 1].isalnum()
            right_ok = end == len(folded_query) or not folded_query[end].isalnum()
            if left_ok and right_ok:
                return True
            start = folded_query.find(folded_phrase, start + 1)
        return False

    @staticmethod
    def _match_sections(folded_query: str) -> list[Section]:
        """Devuelve las secciones solicitadas, resolviendo ambigüedades.

        Una misma consulta puede activar varias secciones. Por ejemplo,
        "libros publicados" activa ``libros`` por "libro" y ``articulos`` por
        "publicado"; "formación complementaria" activa la sección específica y
        la académica por "formación". Se conserva la mención más específica:

        1. Si una palabra clave está contenida en otra más larga, se descarta
           la sección de la palabra corta ("libro" dentro de "capítulo de libro").
        2. Si hay al menos una palabra clave fuerte, se descartan las secciones
           que solo coincidieron por una palabra débil ("publicado", "formación").
        """
        best: dict[Section, tuple[str, bool]] = {}
        for section_name, keywords in SECTION_KEYWORDS:
            weak = SECTION_WEAK_KEYWORDS.get(section_name, frozenset())
            for word in keywords:
                folded_word = fold_text(word)
                if not re.search(
                    rf"\b{re.escape(folded_word)}(es|s)?\b", folded_query
                ):
                    continue
                strong = folded_word not in weak
                current = best.get(Section(section_name))
                if (
                    current is None
                    or len(folded_word) > len(current[0])
                    or (strong and not current[1])
                ):
                    best[Section(section_name)] = (folded_word, strong)

        matches = list(best.items())
        filtered: list[tuple[Section, str, bool]] = []
        for section, (word, strong) in matches:
            contained = any(
                other_word != word and word in other_word
                for other_section, (other_word, _) in matches
                if other_section is not section
            )
            if not contained:
                filtered.append((section, word, strong))
        if any(strong for _, _, strong in filtered):
            filtered = [item for item in filtered if item[2]]
        return [section for section, _, _ in filtered]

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
