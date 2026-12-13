"""Extracción determinista de frases temáticas de una consulta.

Convierte "¿Quiénes han publicado artículos sobre salud pública?" en la frase
``salud publica``, descartando el marco de la pregunta (investigadores, han,
publicado), los disparadores de sección (artículos) y las afiliaciones
(Boyacá, CUIDAR). Esa frase alimenta el índice de evidencia y permite listados
exhaustivos sin LLM.

No codifica temas: cualquier palabra que no sea marco, sección o afiliación se
conserva como parte del tema, así que el sistema funciona igual con temas que
no aparecen en ninguna lista.
"""

from __future__ import annotations

import re
from collections.abc import Collection, Iterable

from ...core.constants import QUERY_STOPWORDS, SECTION_KEYWORDS
from ...infrastructure.analysis.deterministic_analyzer import fold_text

# Palabras que formulan la pregunta, no el tema.
_FRAMING_WORDS = frozenset(
    {
        "quien",
        "quienes",
        "cual",
        "cuales",
        "autores",
        "autor",
        "personas",
        "expertos",
        "especialistas",
        "integrantes",
        "miembros",
        "grupo",
        "grupos",
        "departamento",
        "departamentos",
        "corpus",
        "indexados",
        "registrados",
        "vinculados",
        "adscritos",
        "pertenecen",
        "han",
        "ha",
        "sido",
        "esta",
        "estan",
        "hay",
        "existe",
        "existen",
        "alguien",
        "alguno",
        "alguna",
        "algun",
        "algo",
        "nadie",
        "persona",
        "gente",
        "sabe",
        "saben",
        "conoces",
        "conocen",
        "podria",
        "puede",
        "pueden",
        "puedes",
        "dime",
        "dame",
        "muestra",
        "muestrame",
        "lista",
        "listar",
        "informacion",
        "datos",
        "detalles",
        "resultados",
        "hola",
        "buenas",
        "buenos",
        "dias",
        "tardes",
        "noches",
        "gracias",
        "favor",
        "hacer",
        "son",
        "ser",
        "eres",
        "estas",
    }
)

# Calificativos genéricos: describen la consulta, no el tema.
_GENERIC_QUALIFIERS = frozenset(
    {
        "reciente",
        "recientes",
        "nuevo",
        "nueva",
        "nuevos",
        "nuevas",
        "actual",
        "actuales",
        "ultimo",
        "ultima",
        "ultimos",
        "ultimas",
        "principal",
        "principales",
        "importante",
        "importantes",
        "diferente",
        "diferentes",
        "diverso",
        "diversos",
        "diversas",
        "vario",
        "varios",
        "varias",
        "mucho",
        "muchos",
        "pocos",
        "mejor",
        "mejores",
        "mayor",
        "menor",
        "existentes",
        "relacionado",
        "relacionada",
        "relacionadas",
        "relacionados",
        "existe",
    }
)

# Verbos y sustantivos genéricos de producción académica: nunca son el tema.
# "publica" no se incluye: forma parte de "salud pública", "política pública",
# "escuela pública", etc., y eliminarla rompería esos temas.
_GENERIC_WORDS = frozenset(
    {
        "publicado",
        "publicada",
        "publicados",
        "publicadas",
        "publicar",
        "publicacion",
        "publicaciones",
        "realizado",
        "realizada",
        "realizados",
        "realizadas",
        "trabajado",
        "trabajada",
        "trabajan",
        "trabaja",
        "trabajar",
        "investigado",
        "investiga",
        "investigan",
        "investigacion",
        "investigaciones",
        "dedicado",
        "dedicada",
        "adelantado",
        "adelantada",
        "desarrollado",
        "desarrollada",
        "participado",
        "participa",
        "relacionado",
        "relacionada",
        "linea",
        "lineas",
        "tema",
        "temas",
    }
)

# Tokens de una letra o dos solo cuentan si son siglas en mayúscula (IA, VIH).
_MIN_TOPICAL_LENGTH = 3

# Conectores que pueden unir dos palabras de un mismo tema ("ingeniería de
# minas"). No incluye "y"/"o": son separadores de temas, no parte del tema.
_CONNECTORS = frozenset(
    {
        "de",
        "del",
        "en",
        "la",
        "el",
        "los",
        "las",
        "un",
        "una",
        "con",
        "para",
        "por",
        "al",
        "a",
        "the",
        "of",
        "and",
    }
)

_TOKEN_RE = re.compile(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ0-9]+")


def _section_tokens() -> set[str]:
    """Tokens de palabras clave de sección que son de una sola palabra.

    Las palabras clave compuestas ("política pública", "capítulo de libro") no
    aportan tokens sueltos: si se añadieran, "pública" dejaría de ser parte de
    "salud pública". Solo se descartan los disparadores inequívocos
    ("artículo", "publicado", "libro").
    """
    tokens: set[str] = set()
    for _, keywords in SECTION_KEYWORDS:
        for keyword in keywords:
            parts = re.findall(r"[a-z0-9]+", fold_text(keyword))
            if len(parts) == 1:
                tokens.add(parts[0])
    return tokens


_NOISE_TOKENS = (
    frozenset(QUERY_STOPWORDS)
    | _FRAMING_WORDS
    | _GENERIC_WORDS
    | _GENERIC_QUALIFIERS
    | _section_tokens()
)


def _is_topical(token: str, original: str, excluded: Collection[str]) -> bool:
    if _is_excluded(token, excluded):
        return False
    if len(token) >= _MIN_TOPICAL_LENGTH:
        return True
    return original.isupper()


def _is_excluded(token: str, excluded: Collection[str]) -> bool:
    """Comprueba el token y sus variantes de plural (artículos -> artículo)."""
    if token in excluded:
        return True
    if token.endswith("es") and token[:-2] in excluded:
        return True
    return token.endswith("s") and token[:-1] in excluded


def theme_phrases(
    query: str,
    affiliations: Iterable[str] = (),
) -> tuple[str, ...]:
    """Devuelve las frases temáticas candidatas de la consulta, ordenadas.

    Los conectores ("de", "en", "la") se conservan solo cuando unen dos
    palabras temáticas, para reproducir la frase tal como aparece en el corpus
    ("ingeniería de minas"). Las afiliaciones detectadas se descartan como
    frase completa, no token a token: así "investigadores de Boyacá" pierde
    "boyacá" pero "ingeniería de minas" conserva "minas".

    Args:
        query: Consulta del usuario tal como llegó.
        affiliations: Afiliaciones detectadas (departamentos o grupos).

    Returns:
        Frases normalizadas (sin acentos, minúsculas), de más a menos
        específica. Tupla vacía si la consulta no aporta ningún tema.
    """
    original_tokens = _TOKEN_RE.findall(query)
    folded_tokens = [fold_text(token) for token in original_tokens]
    affiliation_runs = [
        " ".join(re.findall(r"[a-z0-9]+", fold_text(affiliation)))
        for affiliation in affiliations
    ]

    runs: list[list[str]] = []
    current: list[str] = []
    for position, (original, token) in enumerate(
        zip(original_tokens, folded_tokens)
    ):
        if token and not _is_excluded(token, _NOISE_TOKENS) and _is_topical(
            token, original, _NOISE_TOKENS
        ):
            current.append(token)
            continue
        is_connector = token in _CONNECTORS
        next_is_topical = (
            position + 1 < len(folded_tokens)
            and _is_topical(
                folded_tokens[position + 1],
                original_tokens[position + 1],
                _NOISE_TOKENS,
            )
            and not _is_excluded(folded_tokens[position + 1], _NOISE_TOKENS)
        )
        if is_connector and current and next_is_topical:
            current.append(token)
            continue
        if current:
            runs.append(current)
            current = []
    if current:
        runs.append(current)

    phrases: list[str] = []
    for run in runs:
        phrase = " ".join(run).strip()
        if len(phrase) < 4:
            continue
        if any(
            phrase == affiliation or phrase in affiliation
            for affiliation in affiliation_runs
        ):
            continue
        phrases.append(phrase)
    if not phrases:
        return ()
    ordered = sorted(
        dict.fromkeys(phrases),
        key=lambda item: (item.count(" ") + 1, len(item)),
        reverse=True,
    )
    return tuple(ordered)


def best_theme_phrase(
    query: str,
    affiliations: Iterable[str] = (),
) -> tuple[str, ...]:
    """Frase temática principal (la más específica) o tupla vacía."""
    candidates = theme_phrases(query, affiliations)
    return candidates[:1]


def display_phrase(query: str, phrase: str) -> str:
    """Devuelve la frase tal como la escribió el usuario (con acentos)."""
    wanted = phrase.split()
    tokens = _TOKEN_RE.findall(query)
    folded = [fold_text(token) for token in tokens]
    for start in range(len(tokens)):
        window = folded[start : start + len(wanted)]
        if window == wanted:
            return " ".join(tokens[start : start + len(wanted)])
    return phrase
