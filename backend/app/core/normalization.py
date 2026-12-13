"""Normalization helpers for names, groups and acronyms (HU-09).

The functions are pure and corpus-agnostic: they extract candidates and build
stable keys, but they never decide that two entities are the same. Identity for
researchers remains ``cod_rh``; alias approval stays evidence-based.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

# Acronym between parentheses, e.g. "Grupo ... (GAIA)".
_PAREN_ACRONYM = re.compile(
    r"\(([A-Za-zÁÉÍÓÚÜÑ0-9][A-Za-zÁÉÍÓÚÜÑ0-9._-]{1,30})\)"
)
# Acronym before a colon, e.g. "CICOSVIDA: Ciencias ...".
_PREFIX_ACRONYM = re.compile(
    r"^([A-ZÁÉÍÓÚÜÑ][A-ZÁÉÍÓÚÜÑ0-9_-]{2,20})\s*:\s*(.{0,160})",
    re.MULTILINE,
)
# Uppercase token, e.g. "UNAL"; mixed-case acronyms are captured only when they
# appear in parentheses or as a prefix, which keeps precision high.
_UPPER_TOKEN = re.compile(r"\b([A-ZÁÉÍÓÚÜÑ][A-ZÁÉÍÓÚÜÑ0-9]{1,11})\b")
_ABBREVIATION = re.compile(
    r"\b((?:[A-Za-zÁÉÍÓÚÜÑ]{1,6}\.){1,3})"
)

# Spanish function words and generic tokens that are not acronyms.
_STOPWORDS = frozenset(
    {
        "DE",
        "DEL",
        "LA",
        "LAS",
        "EL",
        "LOS",
        "Y",
        "O",
        "EN",
        "POR",
        "PARA",
        "CON",
        "SIN",
        "UNA",
        "UN",
        "UNOS",
        "UNAS",
        "AL",
        "A",
        "NO",
        "SI",
        "SE",
        "SU",
        "SUS",
        "QUE",
        "COMO",
        "MAS",
        "MÁS",
        "ENTRE",
        "SOBRE",
        "DESDE",
        "HASTA",
        "S.A.",
        "S.A.S.",
        "LTDA",
        "PDF",
        "HTML",
        "HTTP",
        "HTTPS",
        "WWW",
    }
)


@dataclass(frozen=True)
class AcronymCandidate:
    """An acronym found in text with its local context."""

    acronym: str
    context: str
    kind: str


def fold_text(text: str) -> str:
    """Lowercase and strip accents so "Gómez" matches "gomez"."""
    normalized = unicodedata.normalize("NFD", text or "")
    without_accents = "".join(
        char for char in normalized if unicodedata.category(char) != "Mn"
    )
    return without_accents.lower()


def normalize_key(text: str) -> str:
    """Build a stable comparison key: folded, punctuation-free, single spaces."""
    folded = fold_text(text)
    return " ".join(re.sub(r"[^a-z0-9]+", " ", folded).split())


def _is_candidate(acronym: str) -> bool:
    cleaned = acronym.strip()
    letters = [char for char in cleaned if char.isalpha()]
    if len(cleaned) < 2 or len(cleaned) > 20 or not letters:
        return False
    return sum(char.isupper() for char in letters) >= 2


def extract_parenthetical_acronyms(text: str) -> list[AcronymCandidate]:
    """Extract acronyms written between parentheses with their preceding context."""
    candidates: list[AcronymCandidate] = []
    for match in _PAREN_ACRONYM.finditer(text or ""):
        acronym = match.group(1).strip()
        if not _is_candidate(acronym):
            continue
        context = " ".join((text[max(0, match.start() - 160) : match.start()]).split())
        candidates.append(AcronymCandidate(acronym, context, "parenthetical"))
    return candidates


def extract_prefix_acronyms(text: str) -> list[AcronymCandidate]:
    """Extract acronyms followed by a colon and their following context."""
    candidates: list[AcronymCandidate] = []
    for match in _PREFIX_ACRONYM.finditer(text or ""):
        acronym = match.group(1).strip()
        if not _is_candidate(acronym):
            continue
        context = " ".join(match.group(2).split())
        candidates.append(AcronymCandidate(acronym, context, "prefix"))
    return candidates


def extract_uppercase_tokens(text: str) -> list[str]:
    """Extract all-caps tokens such as ``UNAL``, excluding generic stopwords."""
    tokens: list[str] = []
    for match in _UPPER_TOKEN.finditer(text or ""):
        token = match.group(1)
        if token in _STOPWORDS or not any(char.isalpha() for char in token):
            continue
        tokens.append(token)
    return tokens


def extract_abbreviations(text: str) -> list[str]:
    """Extract short dotted forms, e.g. ``Univ.``, ``N.A.`` or ``s.f.``."""
    return [match.group(1) for match in _ABBREVIATION.finditer(text or "")]


def extract_acronym_candidates(text: str) -> list[AcronymCandidate]:
    """Return reliable acronym candidates: parenthetical and prefix forms."""
    return [
        *extract_parenthetical_acronyms(text),
        *extract_prefix_acronyms(text),
    ]
