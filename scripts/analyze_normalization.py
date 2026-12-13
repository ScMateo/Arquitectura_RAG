"""Analyze CvLAC naming patterns and acronym conventions on the full corpus.

The analysis is streaming: it reads one CV at a time and keeps bounded counters.
It does not decide entity identity; it produces evidence and candidate patterns
for the normalization strategy (HU-09).

Usage:
    python scripts/analyze_normalization.py
    python scripts/analyze_normalization.py --limit 1000
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "backend") not in sys.path:
    sys.path.insert(0, str(ROOT / "backend"))

from app.core.affiliations import group_aliases
from app.core.normalization import (
    AcronymCandidate,
    extract_abbreviations,
    extract_parenthetical_acronyms,
    extract_prefix_acronyms,
    extract_uppercase_tokens,
    normalize_key,
)

LOTE = ROOT / "Nueva informacion/database/investigadores_lote.csv"
METADATA = ROOT / "Nueva informacion/database/investigadores.csv"
DEFAULT_JSON = ROOT / "data/processed/normalization_inventory.json"
DEFAULT_CSV = ROOT / "data/processed/normalization_inventory.csv"
COD_RH = re.compile(r"cod_rh=(\d+)")
PROJECT_NAME = re.compile(
    r"(?i)nombre del proyecto\s*:\s*([^\n]{3,220})"
)
# CvLAC usually registers projects as a block: "Tipo de proyecto: <type> <title>
# Inicio: ... Fin: ...". The label "Nombre del proyecto" is not reliable.
PROJECT_BLOCK = re.compile(
    r"(?i)tipo de proyecto\s*:\s*([^\n]{3,300}?)"
    r"(?=\s+(?:inicio|fin|duraci[oó]n|resumen)\b|$)"
)
PROJECT_TYPE_PREFIXES = (
    "Extensión y responsabilidad social CTI",
    "Investigación y desarrollo",
    "Formación académica",
    "Desarrollo tecnológico",
    "Prestación de servicios",
    "Innovación",
    "Otro",
)
INSTITUTION_HEAD = re.compile(
    r"(?i)\b(universidad|instituto|centro|corporaci[oó]n|fundaci[oó]n|"
    r"colegio|hospital|cl[ií]nica|empresa|ministerio|gobernaci[oó]n|"
    r"alcald[ií]a|sena|colciencias|ideam|dane|unal|udea|uis|uptc)"
    r"\b[^.;\n]{0,120}"
)
INSTITUTION_STOP = re.compile(
    r"(?i)\s+(?:tipo de vinculaci[oó]n|participantes|nombre(?:\s+de\s+la\s+"
    r"instituci[oó]n)?|rol en|instituciones asociadas|inicio|fin|duraci[oó]n|"
    r"resumen|productos?(?:\s+asociados)?|eventos?|autor|capacitaci[oó]n|"
    r"proyectos?|publicaciones|asesor[ií]as|trabajos?)\b"
)
ROMAN_NUMERALS = {
    "I",
    "II",
    "III",
    "IV",
    "V",
    "VI",
    "VII",
    "VIII",
    "IX",
    "X",
    "XI",
    "XII",
    "XIII",
    "XIV",
    "XV",
    "XVI",
    "XVII",
    "XVIII",
    "XIX",
    "XX",
}
TAXON_SUFFIXES = ("ACEAE", "IDAE", "ALES", "INEAE", "OIDEAE")


def is_taxon(token: str) -> bool:
    """Taxonomic names in parentheses are not institutional acronyms."""
    return token.upper().endswith(TAXON_SUFFIXES)


IGNORED_ACRONYMS = frozenset(
    {
        *ROMAN_NUMERALS,
        "ORCID",
        "DOI",
        "ISSN",
        "ISBN",
        "PDF",
        "HTML",
        "HTTP",
        "HTTPS",
        "URL",
        "MDPI",
        "IEEE",
        "ACM",
        "SPRINGER",
        "ELSEVIER",
        "SCOPUS",
        "WOS",
        "IJ",
        "IS",
        "COLOMBIA",
    }
)
CONTENT_COLUMNS = (
    "identificacion",
    "formacion_academica",
    "experiencia_profesional",
    "articulos",
    "proyectos",
    "identificadores_autor",
    "software",
    "productos_tecnologicos",
    "formacion_complementaria",
    "trabajos_dirigidos",
    "evento_cientifico",
    "libros",
    "capitulos_libro",
    "procesos_tecnicas",
    "asesorias",
    "redes_conocimiento",
    "patentes",
    "insumos_politica",
    "desarrollos_web",
    "manuales_guias",
    "redes_sociales",
    "par_evaluador",
)
csv.field_size_limit(10**9)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def read_metadata(path: Path) -> dict[str, dict[str, set[str]]]:
    metadata: dict[str, dict[str, set[str]]] = defaultdict(
        lambda: {"names": set(), "groups": set()}
    )
    with path.open(encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            match = COD_RH.search(row.get("enlace_cvlac") or "")
            if not match:
                continue
            cod = match.group(1)
            name = (row.get("nombre_persona") or "").strip()
            group = (row.get("grupo_investigacion") or "").strip()
            if name:
                metadata[cod]["names"].add(name)
            if group:
                metadata[cod]["groups"].add(group)
    return metadata


def bump_example(
    examples: dict[str, tuple[str, str]],
    key: str,
    cod_rh: str,
    text: str,
) -> None:
    if key not in examples:
        examples[key] = (cod_rh, " ".join(text.split())[:180])


def top_rows(counter: Counter[str], limit: int) -> list[dict[str, object]]:
    return [
        {"key": key, "count": count}
        for key, count in counter.most_common(limit)
    ]


def clean_institution(raw: str) -> str:
    """Cut the participant/role tails that CvLAC appends to institutions."""
    cleaned = " ".join(raw.split()).strip(" ,;.-")
    if cleaned.lower().endswith(" v"):
        cleaned = cleaned[:-2].strip(" ,;.-")
    cleaned = INSTITUTION_STOP.split(cleaned)[0].strip(" ,;.-")
    return cleaned


def split_project(block: str) -> tuple[str, str]:
    """Return (type, title candidate) from a CvLAC project block."""
    cleaned = " ".join(block.split()).strip(" :,-")
    lowered = cleaned.lower()
    for prefix in PROJECT_TYPE_PREFIXES:
        if lowered.startswith(prefix.lower()):
            return prefix, cleaned[len(prefix) :].strip(" :,-")
    return "Sin tipo explícito", cleaned


def short_expansion(candidate: AcronymCandidate) -> str:
    """Keep the words adjacent to the acronym, not the whole surrounding text.

    A parenthetical acronym is expanded by the preceding phrase; a prefix
    acronym by the phrase that follows. Comparing only that window avoids
    flagging the same expansion as ambiguous just because the paragraph differs.
    """
    tokens = normalize_key(candidate.context).split()
    if not tokens:
        return ""
    window = tokens[-8:] if candidate.kind == "parenthetical" else tokens[:8]
    return " ".join(window)


def main() -> int:
    parser = argparse.ArgumentParser(description="Analiza patrones de normalización.")
    parser.add_argument("--lote", type=Path, default=LOTE)
    parser.add_argument("--metadata", type=Path, default=METADATA)
    parser.add_argument("--output-json", type=Path, default=DEFAULT_JSON)
    parser.add_argument("--output-csv", type=Path, default=DEFAULT_CSV)
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--top", type=int, default=30)
    args = parser.parse_args()

    metadata = read_metadata(args.metadata)
    name_forms: dict[str, Counter[str]] = defaultdict(Counter)
    name_cods: dict[str, set[str]] = defaultdict(set)
    partial_cods: dict[str, set[str]] = defaultdict(set)
    group_forms: dict[str, Counter[str]] = defaultdict(Counter)
    group_cods: dict[str, set[str]] = defaultdict(set)
    alias_groups: dict[str, set[str]] = defaultdict(set)
    institution_counts: Counter[str] = Counter()
    institution_forms: dict[str, Counter[str]] = defaultdict(Counter)
    institution_examples: dict[str, tuple[str, str]] = {}
    project_counts: Counter[str] = Counter()
    project_forms: dict[str, Counter[str]] = defaultdict(Counter)
    project_types: Counter[str] = Counter()
    project_label_mentions = 0
    project_block_mentions = 0
    project_examples: dict[str, tuple[str, str]] = {}
    acronym_counts: Counter[str] = Counter()
    acronym_kinds: Counter[str] = Counter()
    taxon_counts: Counter[str] = Counter()
    acronym_contexts: dict[str, set[str]] = defaultdict(set)
    acronym_examples: dict[str, tuple[str, str]] = {}
    upper_tokens: Counter[str] = Counter()
    abbreviation_counts: Counter[str] = Counter()
    rows = 0

    # Researcher and group variants come from the canonical metadata, not from
    # free text, so they are exhaustive for every cod_rh.
    for cod, entry in metadata.items():
        for raw_name in entry["names"]:
            normalized = normalize_key(raw_name)
            if not normalized:
                continue
            name_forms[normalized][raw_name] += 1
            name_cods[normalized].add(cod)
            tokens = normalized.split()
            if len(tokens) >= 2:
                partial_cods[" ".join(tokens[:2])].add(cod)
            if len(tokens) >= 3:
                partial_cods[" ".join(tokens[:3])].add(cod)
        for raw_group in entry["groups"]:
            normalized = normalize_key(raw_group)
            if not normalized:
                continue
            group_forms[normalized][raw_group] += 1
            group_cods[normalized].add(cod)
            for alias in group_aliases(raw_group):
                alias_groups[alias].add(raw_group)

    with args.lote.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle, delimiter="|")
        for row in reader:
            match = COD_RH.search(row.get("url_cvlac") or "")
            cod = match.group(1) if match else ""
            text = "\n".join(row.get(column) or "" for column in CONTENT_COLUMNS)
            rows += 1

            for mention in INSTITUTION_HEAD.finditer(text):
                raw = clean_institution(mention.group(0))
                key = normalize_key(raw)
                if len(key.split()) < 2:
                    continue
                institution_counts[key] += 1
                institution_forms[key][raw] += 1
                bump_example(institution_examples, key, cod, raw)

            for project in PROJECT_NAME.finditer(text):
                raw = " ".join(project.group(1).split()).rstrip(" ,")
                key = normalize_key(raw)
                if len(key.split()) < 2:
                    continue
                project_label_mentions += 1
                project_counts[key] += 1
                project_forms[key][raw] += 1
                bump_example(project_examples, key, cod, raw)

            for project in PROJECT_BLOCK.finditer(text):
                project_type, title = split_project(project.group(1))
                key = normalize_key(title)
                if len(key.split()) < 2:
                    continue
                project_block_mentions += 1
                project_types[project_type] += 1
                project_counts[key] += 1
                project_forms[key][title] += 1
                bump_example(project_examples, key, cod, title)

            for candidate in [
                *extract_parenthetical_acronyms(text),
                *extract_prefix_acronyms(text),
            ]:
                acronym = candidate.acronym
                if acronym.upper() in IGNORED_ACRONYMS:
                    continue
                if is_taxon(acronym):
                    taxon_counts[acronym] += 1
                    continue
                acronym_counts[acronym] += 1
                acronym_kinds[candidate.kind] += 1
                context = short_expansion(candidate)
                if context and len(acronym_contexts[acronym]) < 12:
                    acronym_contexts[acronym].add(context)
                bump_example(acronym_examples, acronym, cod, candidate.context)

            for token in extract_uppercase_tokens(text):
                if token in IGNORED_ACRONYMS or is_taxon(token):
                    continue
                upper_tokens[token] += 1
            for abbreviation in extract_abbreviations(text):
                abbreviation_counts[abbreviation] += 1

            if args.limit and rows >= args.limit:
                break

    exact_homonyms = {
        key: sorted(cods) for key, cods in name_cods.items() if len(cods) > 1
    }
    partial_ambiguous = {
        key: sorted(cods) for key, cods in partial_cods.items() if len(cods) > 1
    }
    name_variants = {
        key: dict(forms)
        for key, forms in name_forms.items()
        if len(forms) > 1
    }
    group_variants = {
        key: dict(forms)
        for key, forms in group_forms.items()
        if len(forms) > 1
    }
    group_parenthetical = sum(
        len(extract_parenthetical_acronyms(raw))
        for forms in group_forms.values()
        for raw in forms
    )
    group_prefix = sum(
        len(extract_prefix_acronyms(raw))
        for forms in group_forms.values()
        for raw in forms
    )
    institution_variants = {
        key: dict(forms)
        for key, forms in institution_forms.items()
        if len(forms) > 1
    }
    project_variants = {
        key: dict(forms)
        for key, forms in project_forms.items()
        if len(forms) > 1
    }
    ambiguous_acronyms = {
        acronym: sorted(contexts)
        for acronym, contexts in acronym_contexts.items()
        if len(contexts) > 1
    }

    summary = {
        "corpus": {
            "source": str(args.lote.relative_to(ROOT)),
            "sha256": sha256(args.lote),
            "rows_analyzed": rows,
            "metadata_cod_rh": len(metadata),
        },
        "researchers": {
            "normalized_names": len(name_forms),
            "named_cod_rh": len(name_cods),
            "variant_keys": len(name_variants),
            "top_variants": [
                {"key": key, "forms": forms}
                for key, forms in sorted(
                    name_variants.items(), key=lambda item: len(item[1]), reverse=True
                )[: args.top]
            ],
            "exact_homonyms": len(exact_homonyms),
            "exact_homonym_examples": [
                {"key": key, "cod_rh": cods}
                for key, cods in sorted(exact_homonyms.items())[: args.top]
            ],
            "partial_ambiguous": len(partial_ambiguous),
            "partial_ambiguous_examples": [
                {"key": key, "cod_rh": cods}
                for key, cods in sorted(partial_ambiguous.items())[: args.top]
            ],
        },
        "groups": {
            "normalized_groups": len(group_forms),
            "parenthetical_acronyms": group_parenthetical,
            "prefix_acronyms": group_prefix,
            "variant_keys": len(group_variants),
            "top_variants": [
                {"key": key, "forms": forms}
                for key, forms in sorted(
                    group_variants.items(), key=lambda item: len(item[1]), reverse=True
                )[: args.top]
            ],
            "aliases": len(alias_groups),
            "ambiguous_aliases": [
                {"alias": alias, "groups": sorted(groups)}
                for alias, groups in sorted(alias_groups.items())
                if len(groups) > 1
            ][: args.top],
        },
        "institutions": {
            "mentions": sum(institution_counts.values()),
            "distinct": len(institution_counts),
            "variant_keys": len(institution_variants),
            "top_variants": [
                {"key": key, "forms": forms}
                for key, forms in sorted(
                    institution_variants.items(),
                    key=lambda item: len(item[1]),
                    reverse=True,
                )[: args.top]
            ],
            "top": [
                {
                    **row,
                    "example_cod_rh": institution_examples.get(row["key"], ("", ""))[0],
                    "example": institution_examples.get(row["key"], ("", ""))[1],
                }
                for row in top_rows(institution_counts, args.top)
            ],
        },
        "projects": {
            "mentions": sum(project_counts.values()),
            "distinct": len(project_counts),
            "label_mentions": project_label_mentions,
            "block_mentions": project_block_mentions,
            "types": dict(project_types.most_common()),
            "variant_keys": len(project_variants),
            "top_variants": [
                {"key": key, "forms": forms}
                for key, forms in sorted(
                    project_variants.items(),
                    key=lambda item: len(item[1]),
                    reverse=True,
                )[: args.top]
            ],
            "top": [
                {
                    **row,
                    "example_cod_rh": project_examples.get(row["key"], ("", ""))[0],
                    "example": project_examples.get(row["key"], ("", ""))[1],
                }
                for row in top_rows(project_counts, args.top)
            ],
        },
        "acronyms": {
            "candidates": sum(acronym_counts.values()),
            "parenthetical": acronym_kinds.get("parenthetical", 0),
            "prefix": acronym_kinds.get("prefix", 0),
            "uppercase_token_mentions": sum(upper_tokens.values()),
            "ambiguous_candidates": len(ambiguous_acronyms),
            "top": [
                {
                    **row,
                    "example_cod_rh": acronym_examples.get(row["key"], ("", ""))[0],
                    "example": acronym_examples.get(row["key"], ("", ""))[1],
                }
                for row in top_rows(acronym_counts, args.top)
            ],
            "ambiguous_examples": [
                {"acronym": acronym, "contexts": contexts[:4]}
                for acronym, contexts in list(ambiguous_acronyms.items())[: args.top]
            ],
            "top_uppercase_tokens": top_rows(upper_tokens, args.top),
        },
        "taxa": {
            "mentions": sum(taxon_counts.values()),
            "top": top_rows(taxon_counts, args.top),
        },
        "abbreviations": {
            "mentions": sum(abbreviation_counts.values()),
            "top": top_rows(abbreviation_counts, args.top),
        },
    }

    args.output_json.parent.mkdir(parents=True, exist_ok=True)
    args.output_json.write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    csv_rows: list[dict[str, object]] = []
    for category, counter, examples in (
        ("name_variant", Counter({key: len(value) for key, value in name_variants.items()}), None),
        ("group_variant", Counter({key: len(value) for key, value in group_variants.items()}), None),
        ("institution", institution_counts, institution_examples),
        ("project", project_counts, project_examples),
        ("acronym", acronym_counts, acronym_examples),
        ("abbreviation", abbreviation_counts, None),
    ):
        for key, count in counter.most_common(300):
            example = examples.get(key, ("", "")) if examples else ("", "")
            csv_rows.append(
                {
                    "category": category,
                    "key": key,
                    "count": count,
                    "example_cod_rh": example[0],
                    "example": example[1],
                }
            )
    with args.output_csv.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=["category", "key", "count", "example_cod_rh", "example"],
            lineterminator="\n",
        )
        writer.writeheader()
        writer.writerows(csv_rows)

    print(json.dumps(summary["corpus"], ensure_ascii=False, indent=2))
    print(
        "investigadores:",
        summary["researchers"]["normalized_names"],
        "nombres;",
        summary["researchers"]["variant_keys"],
        "claves con variantes;",
        summary["researchers"]["exact_homonyms"],
        "homónimos exactos;",
        summary["researchers"]["partial_ambiguous"],
        "claves parciales ambiguas",
    )
    print(
        "grupos:",
        summary["groups"]["normalized_groups"],
        "grupos;",
        summary["groups"]["aliases"],
        "alias;",
        len(summary["groups"]["ambiguous_aliases"]),
        "alias ambiguos",
    )
    print(
        "instituciones:",
        summary["institutions"]["mentions"],
        "menciones;",
        summary["institutions"]["distinct"],
        "distintas",
    )
    print(
        "proyectos:",
        summary["projects"]["mentions"],
        "menciones;",
        summary["projects"]["distinct"],
        "distintos",
    )
    print(
        "acrónimos:",
        summary["acronyms"]["candidates"],
        "candidatos;",
        summary["acronyms"]["ambiguous_candidates"],
        "ambiguos",
    )
    print("salidas:", args.output_json, "y", args.output_csv)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
