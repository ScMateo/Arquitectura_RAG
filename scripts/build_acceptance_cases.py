"""Genera un borrador de los 60 casos de aceptación sobre el conjunto B.

Uso:
    python scripts/build_acceptance_cases.py
    python scripts/build_acceptance_cases.py --output data/eval/cases_acceptance.draft.jsonl

El borrador usa solo el CSV y los metadatos de B; no consulta el sistema. Las
listas de autores de los casos generales/relacionales son candidatos léxicos y
deben revisarse con búsqueda densa/híbrida y anotación humana. Los campos que
requieren revisión quedan marcados con ``estado: borrador``.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from app.core.affiliations import group_aliases

OUT = ROOT / "data/eval/acceptance"
DEFAULT_OUTPUT = ROOT / "data/eval/cases_acceptance.draft.jsonl"
DEFAULT_ANNOTATION = ROOT / "data/eval/annotation"

CONTENT_COLUMNS = (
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
_COD = re.compile(r"cod_rh=(\d+)")
_ART = re.compile(r"Producci[oó]n bibliogr[aá]fica\s*-\s*Art[ií]culo", re.IGNORECASE)
_BOOK = re.compile(r"Producci[oó]n bibliogr[aá]fica\s*-\s*Libro", re.IGNORECASE)
_PROJ = re.compile(r"Tipo de proyecto:", re.IGNORECASE)
_ACRONYM = re.compile(r"\(([A-ZÁÉÍÓÚÑ]{2,10})\)")
csv.field_size_limit(10**9)


def fold(text: str) -> str:
    """Minúsculas, sin acentos y con espacios simples."""
    decomposed = unicodedata.normalize("NFD", text or "")
    return " ".join(
        "".join(
            char for char in decomposed if unicodedata.category(char) != "Mn"
        ).lower().split()
    )


@dataclass
class Profile:
    cod_rh: str
    name: str
    departments: list[str]
    groups: list[str]
    url: str
    sections: dict[str, str]
    chars: int
    filled: int
    counts: dict[str, int] = field(default_factory=dict)

    @property
    def text(self) -> str:
        return fold("\n".join(self.sections.values()))

    @property
    def difficulty(self) -> str:
        if self.filled <= 3:
            return "dificil"
        if self.filled <= 8:
            return "media"
        return "facil"


def read_profiles(csv_path: Path, metadata_path: Path) -> list[Profile]:
    meta: dict[str, dict[str, set[str]]] = defaultdict(
        lambda: {"names": set(), "departamentos": set(), "grupos": set()}
    )
    with metadata_path.open(encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            match = _COD.search(row.get("enlace_cvlac") or "")
            if not match:
                continue
            cod = match.group(1)
            meta[cod]["names"].add((row.get("nombre_persona") or "").strip())
            meta[cod]["departamentos"].add((row.get("departamento") or "").strip())
            meta[cod]["grupos"].add((row.get("grupo_investigacion") or "").strip())

    profiles: list[Profile] = []
    with csv_path.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle, delimiter="|"):
            match = _COD.search(row.get("url_cvlac") or "")
            if not match:
                continue
            cod = match.group(1)
            sections = {column: (row.get(column) or "") for column in CONTENT_COLUMNS}
            profiles.append(
                Profile(
                    cod_rh=cod,
                    name=min(meta[cod]["names"]) if meta[cod]["names"] else "",
                    departments=sorted(item for item in meta[cod]["departamentos"] if item),
                    groups=sorted(item for item in meta[cod]["grupos"] if item),
                    url=(row.get("url_cvlac") or "").strip(),
                    sections=sections,
                    chars=sum(len(value) for value in sections.values()),
                    filled=sum(1 for value in sections.values() if value.strip()),
                    counts={
                        "articulos": len(_ART.findall(sections["articulos"])),
                        "proyectos": len(_PROJ.findall(sections["proyectos"])),
                        "libros": len(_BOOK.findall(sections["libros"])),
                    },
                )
            )
    return [profile for profile in profiles if profile.name]


def excerpt(text: str, limit: int = 320) -> str:
    flat = " ".join(text.split())
    return flat[:limit]


def affiliation_phrase(kind: str, label: str) -> str:
    """Frase natural sin duplicar 'grupo' cuando el nombre ya lo incluye."""
    clean = label.strip()
    if kind == "grupo":
        return clean if clean.lower().startswith("grupo") else f"grupo {clean}"
    return f"departamento {clean}"


def case(
    case_id: str,
    tipo: str,
    consulta: str,
    profile: Profile | None,
    *,
    difficulty: str | None = None,
    facts: list[str] | None = None,
    reference: str = "",
    sections: list[str] | None = None,
    authors: list[str] | None = None,
    cods: list[str] | None = None,
    urls: list[str] | None = None,
    motivo: str | None = None,
    turnos: list[dict[str, str]] | None = None,
    candidates: list[tuple[str, str]] | None = None,
) -> dict:
    return {
        "id": case_id,
        "tipo": tipo,
        "consulta": consulta,
        "dificultad": difficulty or (profile.difficulty if profile else "media"),
        "split": "aceptacion",
        "autores_objetivo": [profile.name] if profile else [],
        "cod_rh": cods or ([profile.cod_rh] if profile else []),
        "secciones_esperadas": sections or [],
        "autores_relevantes": authors or ([profile.name] if profile else []),
        "candidatos": [
            {"nombre": name, "cod_rh": cod} for name, cod in (candidates or [])
        ],
        "hechos_clave": facts or [],
        "respuesta_referencia": reference,
        "fuentes_esperadas": urls or ([profile.url] if profile else []),
        "motivo_negativa": motivo,
        "turnos": turnos or [],
        "anotadores": [],
        "kappa": None,
        "version_corpus": "acceptance_b_v1",
        "version_qrels": "qrels_v1_borrador",
        "estado": "borrador",
        "qrels_estado": "pendiente" if candidates else "no_aplica",
    }


def pick_unique(
    profiles: list[Profile], used: set[str], predicate, number: int
) -> list[Profile]:
    selected = []
    for profile in sorted(profiles, key=lambda item: item.chars, reverse=True):
        if profile.cod_rh in used or not predicate(profile):
            continue
        selected.append(profile)
        used.add(profile.cod_rh)
        if len(selected) >= number:
            break
    return selected


def main() -> int:
    parser = argparse.ArgumentParser(description="Borrador de los 60 casos de B.")
    parser.add_argument("--csv", type=Path, default=OUT / "acceptance_all.csv")
    parser.add_argument("--metadata", type=Path, default=OUT / "acceptance_all_metadata.csv")
    parser.add_argument("--manifest", type=Path, default=OUT / "acceptance_manifest.json")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--annotation-dir", type=Path, default=DEFAULT_ANNOTATION)
    parser.add_argument(
        "--force-annotations",
        action="store_true",
        help="Sobrescribe qrels/casos_revision aunque ya tengan anotaciones.",
    )
    args = parser.parse_args()

    def has_annotations(path: Path) -> bool:
        if not path.is_file():
            return False
        with path.open(encoding="utf-8", newline="") as handle:
            rows = list(csv.DictReader(handle))
        if "relevante" in (rows[0] if rows else {}):
            return any((row.get("relevante") or "").strip() for row in rows)
        if "estado" in (rows[0] if rows else {}):
            return any(
                (row.get("estado") or "").strip().lower()
                not in {"", "pendiente", "borrador"}
                or (row.get("comentario") or "").strip()
                for row in rows
            )
        return bool(rows)

    protected = [
        args.annotation_dir / "qrels_A1.csv",
        args.annotation_dir / "casos_revision.csv",
    ]
    has_existing_annotations = any(has_annotations(path) for path in protected)
    if has_existing_annotations and not args.force_annotations:
        raise SystemExit(
            "Hay anotaciones en qrels_A1.csv o casos_revision.csv; "
            "usa --force-annotations solo si vas a reiniciar A1."
        )

    profiles = read_profiles(args.csv, args.metadata)
    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    base_cods = {entry["cod_rh"] for entry in manifest["base"]}
    base = [profile for profile in profiles if profile.cod_rh in base_cods]
    by_cod = {profile.cod_rh: profile for profile in profiles}
    used: set[str] = set()
    cases: list[dict] = []

    # Puntuales: 8 con sección y 2 perfiles pobres para probar el rechazo.
    templates = [
        ("formacion_academica", "¿Cuál es la formación académica de {name}?"),
        ("proyectos", "¿Qué proyectos de investigación ha realizado {name}?"),
        ("experiencia_profesional", "¿Cuál es la experiencia profesional de {name}?"),
        ("formacion_complementaria", "¿Qué formación complementaria tiene {name}?"),
        ("articulos", "¿Qué artículos ha publicado {name}?"),
        ("libros", "¿Qué libros ha publicado {name}?"),
        ("capitulos_libro", "¿Qué capítulos de libro ha publicado {name}?"),
        ("trabajos_dirigidos", "¿Qué trabajos dirigidos ha realizado {name}?"),
        ("evento_cientifico", "¿En qué eventos científicos ha participado {name}?"),
        ("redes_conocimiento", "¿A qué redes de conocimiento pertenece {name}?"),
    ]
    for index, (section, template) in enumerate(templates, start=1):
        candidates = [
            profile
            for profile in base
            if profile.cod_rh not in used and profile.sections[section].strip()
        ]
        if candidates:
            profile = max(candidates, key=lambda item: item.chars)
            reference = excerpt(profile.sections[section])
            facts = [excerpt(profile.sections[section], 120)]
        else:
            poor = [
                profile
                for profile in base
                if profile.cod_rh not in used and not profile.sections[section].strip()
            ]
            if not poor:
                continue
            profile = min(poor, key=lambda item: item.chars)
            reference = (
                f"No se encontraron registros de {profile.name} en la sección "
                f"{section} de su hoja de vida indexada."
            )
            facts = []
        used.add(profile.cod_rh)
        cases.append(
            case(
                f"B-P{index:02d}",
                "puntual",
                template.format(name=profile.name),
                profile,
                facts=facts,
                reference=reference,
                sections=[section],
            )
        )

    # Conteos.
    count_specs = [
        ("articulos", "¿Cuántos artículos ha publicado {name}?"),
        ("proyectos", "¿Cuántos proyectos ha realizado {name}?"),
        ("libros", "¿Cuántos libros ha publicado {name}?"),
        ("articulos", "¿Cuántos artículos registra {name} en su hoja de vida?"),
    ]
    for index, (section, template) in enumerate(count_specs, start=1):
        candidates = [
            profile
            for profile in base
            if profile.cod_rh not in used and profile.counts[section] > 0
        ]
        if not candidates:
            continue
        profile = max(candidates, key=lambda item: item.counts[section])
        used.add(profile.cod_rh)
        total = profile.counts[section]
        label = {"articulos": "artículos", "proyectos": "proyectos", "libros": "libros"}[section]
        cases.append(
            case(
                f"B-K{index:02d}",
                "conteo",
                template.format(name=profile.name),
                profile,
                difficulty="facil",
                facts=[f"{total} {label}"],
                reference=f"{profile.name} tiene {total} {label} registrados.",
                sections=[section],
            )
        )

    # Comparativas.
    comp_index = 0
    for section in ("articulos", "proyectos", "libros"):
        pool = [
            profile
            for profile in base
            if profile.counts[section] > 0 and profile.cod_rh not in used
        ]
        pool.sort(key=lambda item: item.counts[section], reverse=True)
        for left, right in zip(pool[0::2], pool[1::2]):
            if comp_index >= 6:
                break
            comp_index += 1
            winner = left if left.counts[section] >= right.counts[section] else right
            label = {"articulos": "artículos", "proyectos": "proyectos", "libros": "libros"}[section]
            cases.append(
                case(
                    f"B-C{comp_index:02d}",
                    "comparativa",
                    f"¿Quién tiene más {label} publicados, {left.name} o {right.name}?",
                    None,
                    difficulty="media",
                    facts=[
                        f"{left.name}: {left.counts[section]} {label}",
                        f"{right.name}: {right.counts[section]} {label}",
                        f"Ganador: {winner.name}",
                    ],
                    reference=(
                        f"{left.name} tiene {left.counts[section]} {label}; "
                        f"{right.name} tiene {right.counts[section]}. "
                        f"Tiene más {winner.name}."
                    ),
                    sections=[section],
                    authors=[left.name, right.name],
                    cods=[left.cod_rh, right.cod_rh],
                    urls=[left.url, right.url],
                )
            )
            used.update({left.cod_rh, right.cod_rh})

    # Afiliaciones: dos grupos y dos departamentos con varios integrantes en B.
    # Las afiliaciones se calculan sobre el conjunto indexado (219), no solo
    # sobre la base de 200: la app consulta todos los puntos de cvlac_acceptance.
    group_members: dict[str, list[Profile]] = defaultdict(list)
    department_members: dict[str, list[Profile]] = defaultdict(list)
    for profile in profiles:
        for group in profile.groups:
            group_members[group].append(profile)
        for department in profile.departments:
            department_members[department].append(profile)
    affiliation_specs: list[tuple[str, str, list[Profile]]] = []
    for group, members in sorted(
        group_members.items(), key=lambda item: len(item[1]), reverse=True
    ):
        if len(members) >= 3:
            affiliation_specs.append(("grupo", group, members))
        if len(affiliation_specs) >= 2:
            break
    for department, members in sorted(
        department_members.items(), key=lambda item: len(item[1]), reverse=True
    ):
        if len(members) >= 8:
            affiliation_specs.append(("departamento", department, members))
        if len(affiliation_specs) >= 6:
            break
    for index, (kind, label, members) in enumerate(affiliation_specs[:4], start=1):
        pairs = sorted({(profile.name, profile.cod_rh) for profile in members})
        names = [name for name, _ in pairs]
        cases.append(
            case(
                f"B-A{index:02d}",
                "afiliacion",
                f"¿Quiénes integran el {affiliation_phrase(kind, label)}?",
                None,
                difficulty="facil",
                facts=[f"{len(names)} integrantes"],
                reference=(
                    f"El {affiliation_phrase(kind, label)} reúne "
                    f"{len(names)} investigadores: " + ", ".join(names) + "."
                ),
                authors=names,
                cods=[cod for _, cod in pairs],
                urls=sorted({profile.url for profile in members if profile.url}),
            )
        )

    # Fuente/enlace.
    sources = pick_unique(
        base, used, lambda profile: bool(profile.url), 2
    )
    for index, profile in enumerate(sources, start=1):
        cases.append(
            case(
                f"B-F{index:02d}",
                "fuente",
                f"Dame el enlace de la hoja de vida de {profile.name}.",
                profile,
                difficulty="facil",
                facts=[profile.url, f"cod_rh={profile.cod_rh}"],
                reference=f"La hoja de vida de {profile.name} está en: {profile.url}",
                urls=[profile.url],
            )
        )

    # Desambiguación: claves parciales con 2–4 candidatos.
    ambiguous_path = OUT / "ambiguous_names.csv"
    ambiguous_rows = []
    if ambiguous_path.is_file():
        with ambiguous_path.open(encoding="utf-8", newline="") as handle:
            for row in csv.DictReader(handle):
                cods = [cod for cod in row["cod_rhs"].split(";") if cod in by_cod]
                if 2 <= len(cods) <= 4 and len(row["clave_parcial"].split()) >= 2:
                    ambiguous_rows.append((row["clave_parcial"], cods))
    ambiguous_rows.sort(key=lambda item: (len(item[1]), item[0]))
    for index, (key, cods) in enumerate(ambiguous_rows[:4], start=1):
        candidates = [by_cod[cod] for cod in cods]
        names = [profile.name for profile in candidates]
        cases.append(
            case(
                f"B-D{index:02d}",
                "desambiguacion",
                f"¿Quién es {key.title()}?",
                None,
                difficulty="dificil",
                facts=[f"{len(names)} candidatos: " + "; ".join(names)],
                reference="Hay varios candidatos: " + "; ".join(
                    f"{profile.name} ({profile.url})" for profile in candidates
                ),
                authors=names,
                cods=cods,
                urls=[profile.url for profile in candidates],
            )
        )

    # Negativas: 2 fuera de dominio + 4 sin cobertura verificada en B.
    # Términos con cero apariciones verificadas en los 17.029 registros.
    # Se dejan primero para que el borrador use negativas realmente ausentes.
    verified_absent = {
        "computacion neuromorfica",
        "fotonica de silicio",
        "derecho espacial",
        "energia de fusion",
    }
    negative_specs = [
        ("¿Cuál es la capital de Francia?", "fuera_de_dominio"),
        ("¿Cuál es la receta de la paella valenciana?", "fuera_de_dominio"),
        ("¿Qué investigadores trabajan en computación neuromórfica?", "sin_cobertura"),
        ("¿Qué investigadores trabajan en fotónica de silicio?", "sin_cobertura"),
        ("¿Qué investigadores trabajan en derecho espacial?", "sin_cobertura"),
        ("¿Qué investigadores trabajan en energía de fusión?", "sin_cobertura"),
        ("¿Qué investigadores trabajan en computación cuántica?", "sin_cobertura"),
        ("¿Qué investigadores trabajan en astrofísica?", "sin_cobertura"),
        ("¿Qué investigadores trabajan en derecho penal?", "sin_cobertura"),
        ("¿Qué investigadores trabajan en gastronomía molecular?", "sin_cobertura"),
        ("¿Qué investigadores trabajan en medicina veterinaria?", "sin_cobertura"),
        ("¿Qué investigadores trabajan en teología?", "sin_cobertura"),
        ("¿Qué investigadores trabajan en ingeniería de minas?", "sin_cobertura"),
        ("¿Qué investigadores trabajan en danza contemporánea?", "sin_cobertura"),
        ("¿Qué investigadores trabajan en arqueología?", "sin_cobertura"),
        ("¿Qué investigadores trabajan en física de partículas?", "sin_cobertura"),
        ("¿Qué investigadores trabajan en novela gráfica?", "sin_cobertura"),
        ("¿Qué investigadores trabajan en derecho marítimo?", "sin_cobertura"),
    ]
    negatives = []
    corpus_text = fold("\n".join(profile.text for profile in profiles))
    for query, motivo in negative_specs:
        if motivo == "sin_cobertura":
            term = query.split("en ", 1)[-1].rstrip("?").strip()
            if fold(term) in corpus_text:
                continue
        negatives.append((query, motivo))
        if len(negatives) >= 6:
            break
    for index, (query, motivo) in enumerate(negatives, start=1):
        cases.append(
            case(
                f"B-N{index:02d}",
                "negativa",
                query,
                None,
                difficulty="media",
                facts=[],
                reference="No hay información suficiente en las hojas de vida para responder.",
                motivo=motivo,
            )
        )
        if motivo == "fuera_de_dominio":
            cases[-1]["verificacion_negativa"] = "no_aplica"
        else:
            term = fold(query.split("en ", 1)[-1].rstrip("?").strip())
            cases[-1]["verificacion_negativa"] = (
                "verificada_corpus_completo"
                if term in verified_absent
                else "pendiente_corpus_completo"
            )

    # Generales: temas acotados (4–12 autores) para que Author Recall@10 sea
    # una métrica exigente pero alcanzable. Los temas muy amplios se evitan.
    themes = [
        "biodiversidad",
        "cambio climático",
        "biotecnología",
        "cáncer",
        "inteligencia artificial",
        "salud mental",
        "sostenibilidad",
        "agricultura",
        "derechos humanos",
        "educación ambiental",
        "seguridad alimentaria",
        "recursos hídricos",
        "energías renovables",
        "salud pública",
        "desarrollo rural",
        "patrimonio cultural",
        "inclusión social",
        "violencia de género",
        "niñez",
        "juventud",
        "discapacidad",
        "migración",
        "conflicto armado",
        "memoria histórica",
        "justicia",
        "gobernanza",
        "participación ciudadana",
        "economía solidaria",
        "emprendimiento",
        "turismo",
        "arte",
        "música",
        "literatura",
    ]
    theme_authors: dict[str, list[Profile]] = {}
    for theme in themes:
        key = fold(theme)
        authors = [profile for profile in base if key in profile.text]
        if len(authors) >= 3:
            theme_authors[theme] = authors
    preferred = [
        item for item in theme_authors.items() if 4 <= len(item[1]) <= 12
    ]
    medium = [
        item for item in theme_authors.items() if 13 <= len(item[1]) <= 25
    ]
    selected_themes = sorted(preferred, key=lambda item: len(item[1]), reverse=True)[:8]
    if len(selected_themes) < 8:
        selected_themes.extend(
            sorted(medium, key=lambda item: len(item[1]), reverse=True)[
                : 8 - len(selected_themes)
            ]
        )
    if len(selected_themes) < 8:
        broad = sorted(theme_authors.items(), key=lambda item: len(item[1]), reverse=True)
        selected_themes.extend(
            item for item in broad if item not in selected_themes
        )
        selected_themes = selected_themes[:8]
    for index, (theme, authors) in enumerate(selected_themes, start=1):
        key = fold(theme)
        ranked = sorted(
            authors, key=lambda profile: profile.text.count(key), reverse=True
        )[:40]
        pairs = sorted({(profile.name, profile.cod_rh) for profile in ranked})
        cases.append(
            case(
                f"B-G{index:02d}",
                "general",
                f"¿Qué investigadores trabajan en {theme}?",
                None,
                difficulty="media",
                facts=[],
                reference="Pendiente de anotación: lista de autores relevantes.",
                authors=[],
                cods=[],
                urls=sorted({profile.url for profile in ranked if profile.url}),
                candidates=pairs,
            )
        )

    # Relacionales: departamento/grupo + tema, con al menos 2 autores en el cruce.
    relational: list[dict] = []
    for kind, label, members in affiliation_specs:
        member_cods = {profile.cod_rh for profile in members}
        affiliation_count = 0
        for theme, authors in theme_authors.items():
            if affiliation_count >= 2:
                break
            intersection = [
                profile
                for profile in authors
                if profile.cod_rh in member_cods
            ]
            if len(intersection) < 2:
                continue
            relates = (
                f"¿Qué investigadores del {affiliation_phrase(kind, label)} "
                f"han trabajado en {theme}?"
            )
            pairs = sorted(
                {(profile.name, profile.cod_rh) for profile in intersection}
            )
            relational.append(
                case(
                    f"B-R{len(relational) + 1:02d}",
                    "relacional",
                    relates,
                    None,
                    difficulty="media",
                    facts=[],
                    reference="Pendiente de anotación: intersección de afiliación y tema.",
                    authors=[],
                    cods=[],
                    urls=sorted(
                        {profile.url for profile in intersection if profile.url}
                    ),
                    candidates=pairs,
                )
            )
            affiliation_count += 1
            if len(relational) >= 6:
                break
        if len(relational) >= 6:
            break
    cases.extend(relational)

    # Multi-turno: cuatro pares de conteos.
    multi_pool = [
        profile
        for profile in base
        if profile.counts["articulos"] > 0 and profile.cod_rh not in used
    ]
    multi_pool.sort(key=lambda item: item.counts["articulos"], reverse=True)
    multi_pairs: list[tuple[Profile, Profile]] = []
    used_multi: set[str] = set()
    for first in multi_pool:
        if first.cod_rh in used_multi:
            continue
        second = next(
            (
                item
                for item in multi_pool
                if item.cod_rh not in used_multi
                and item.cod_rh != first.cod_rh
                and item.counts["articulos"] != first.counts["articulos"]
            ),
            None,
        )
        if second is None:
            continue
        multi_pairs.append((first, second))
        used_multi.update({first.cod_rh, second.cod_rh})
        if len(multi_pairs) >= 4:
            break
    for index, (first, second) in enumerate(multi_pairs, start=1):
        cases.append(
            case(
                f"B-M{index:02d}",
                "multi-turno",
                f"¿Cuántos artículos tiene {first.name}?",
                first,
                difficulty="media",
                facts=[
                    f"{first.name}: {first.counts['articulos']} artículos",
                    f"{second.name}: {second.counts['articulos']} artículos",
                ],
                reference=(
                    f"Primer turno: {first.counts['articulos']} artículos. "
                    f"Segundo turno: {second.counts['articulos']} artículos."
                ),
                sections=["articulos"],
                authors=[first.name, second.name],
                cods=[first.cod_rh, second.cod_rh],
                urls=[first.url, second.url],
                turnos=[
                    {
                        "consulta": f"¿Y {second.name}?",
                        "respuesta_esperada": f"{second.counts['articulos']} artículos.",
                    }
                ],
            )
        )

    # Resúmenes: tres perfiles ricos.
    summary_profiles = [
        profile
        for profile in sorted(base, key=lambda item: item.chars, reverse=True)
        if profile.cod_rh not in used
    ][:3]
    for index, profile in enumerate(summary_profiles, start=1):
        facts = [
            f"{profile.counts['articulos']} artículos",
            f"{profile.counts['proyectos']} proyectos",
            f"{profile.counts['libros']} libros",
        ]
        cases.append(
            case(
                f"B-S{index:02d}",
                "resumen",
                f"Resume la trayectoria de {profile.name}.",
                profile,
                difficulty="dificil",
                facts=facts,
                reference="Debe incluir: " + ", ".join(facts) + ".",
            )
        )

    # Acrónimos: alias derivados del nombre del grupo. Se aceptan grupos con
    # pocos integrantes porque el caso mide la resolución del acrónimo, no el
    # tamaño del listado.
    aliased: list[tuple[str, str, list[Profile]]] = []
    fallback: list[tuple[str, str, list[Profile]]] = []
    for group, members in group_members.items():
        if not members:
            continue
        aliases = sorted(group_aliases(group))
        if aliases:
            for alias in aliases:
                aliased.append((alias, group, members))
        elif len(group) <= 25 and " " not in group:
            fallback.append((group, group, members))
    # Priorizar acrónimos reales; si faltan, usar grupos de nombre corto.
    acronyms = sorted(aliased, key=lambda item: len(item[2]), reverse=True)
    acronyms.extend(
        sorted(fallback, key=lambda item: len(item[2]), reverse=True)
    )
    unique_acronyms: list[tuple[str, str, list[Profile]]] = []
    seen_aliases: set[str] = set()
    for item in acronyms:
        if item[0].lower() in seen_aliases:
            continue
        seen_aliases.add(item[0].lower())
        unique_acronyms.append(item)
    acronyms = unique_acronyms
    for index, (acronym, group, members) in enumerate(acronyms[:3], start=1):
        pairs = sorted({(profile.name, profile.cod_rh) for profile in members})
        names = [name for name, _ in pairs]
        cases.append(
            case(
                f"B-X{index:02d}",
                "acronimo",
                f"¿Quiénes integran el grupo {acronym}?",
                None,
                difficulty="media",
                facts=[group, f"{len(names)} integrantes"],
                reference=f"El grupo {group} reúne {len(names)} investigadores.",
                authors=names,
                cods=[cod for _, cod in pairs],
                urls=sorted({profile.url for profile in members if profile.url}),
            )
        )

    expected = {
        "puntual": 10,
        "general": 8,
        "relacional": 6,
        "comparativa": 6,
        "negativa": 6,
        "conteo": 4,
        "afiliacion": 4,
        "desambiguacion": 4,
        "multi-turno": 4,
        "resumen": 3,
        "acronimo": 3,
        "fuente": 2,
    }
    counts = Counter(case["tipo"] for case in cases)
    print("casos por tipo:", dict(counts), "total:", len(cases))
    missing = {kind: expected[kind] - counts.get(kind, 0) for kind in expected if counts.get(kind, 0) < expected[kind]}
    if missing:
        print("faltan casos (revisar el borrador):", missing)

    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", encoding="utf-8", newline="\n") as handle:
        for item in cases:
            handle.write(json.dumps(item, ensure_ascii=False) + "\n")

    args.annotation_dir.mkdir(parents=True, exist_ok=True)
    qrels_fields = [
        "case_id",
        "autor",
        "cod_rh",
        "relevante",
        "seccion_evidencia",
        "hecho_clave",
        "comentario",
    ]
    with (args.annotation_dir / "qrels_A1.csv").open(
        "w", encoding="utf-8", newline=""
    ) as handle:
        writer = csv.DictWriter(handle, fieldnames=qrels_fields, lineterminator="\n")
        writer.writeheader()
        for item in cases:
            if item["tipo"] not in {"general", "relacional"}:
                continue
            for candidate in item.get("candidatos", []):
                writer.writerow(
                    {
                        "case_id": item["id"],
                        "autor": candidate["nombre"],
                        "cod_rh": candidate["cod_rh"],
                        "relevante": "",
                        "seccion_evidencia": "",
                        "hecho_clave": "",
                        "comentario": "",
                    }
                )
    with (args.annotation_dir / "casos_revision.csv").open(
        "w", encoding="utf-8", newline=""
    ) as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=["case_id", "tipo", "consulta", "estado", "revisor", "comentario"],
            lineterminator="\n",
        )
        writer.writeheader()
        for item in cases:
            writer.writerow(
                {
                    "case_id": item["id"],
                    "tipo": item["tipo"],
                    "consulta": item["consulta"],
                    "estado": "borrador",
                    "revisor": "",
                    "comentario": "",
                }
            )

    print("borrador:", args.output)
    print("anotación:", args.annotation_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
