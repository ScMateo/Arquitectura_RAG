"""Build a stratified sample of the real CvLAC corpus.

Reads the real batch CSV (data contract) and the metadata CSV, and writes a
representative sample of N researchers plus the metadata rows for those
researchers. The sample is stratified by department and by profile richness,
and deliberately includes the edge cases that stress the pipeline: homonyms,
multi-affiliation, prefixed ``identificacion``, uppercase names and low-activity
profiles.

Usage:
    python scripts/sample_corpus.py \
        --lote "Nueva informacion/database/investigadores_lote.csv" \
        --metadata "Nueva informacion/database/investigadores.csv" \
        --output data/processed/real_sample_100.csv \
        --metadata-output data/processed/real_sample_100_metadata.csv \
        --size 100
"""

from __future__ import annotations

import argparse
import csv
import re
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path

csv.field_size_limit(10**9)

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

_COD_RH = re.compile(r"cod_rh=(\d+)")


@dataclass
class Candidate:
    """Researcher row plus the signals used for stratification."""

    cod_rh: str
    row: dict[str, str]
    departamentos: set[str] = field(default_factory=set)
    grupos: set[str] = field(default_factory=set)
    chars: int = 0
    filled_sections: int = 0
    edge_flags: set[str] = field(default_factory=set)

    @property
    def primary_department(self) -> str:
        return min(self.departamentos) if self.departamentos else "SIN_DEPARTAMENTO"


def read_metadata(path: Path) -> dict[str, dict[str, set[str]]]:
    """Index metadata by cod_rh, keeping department/group as sets."""
    metadata: dict[str, dict[str, set[str]]] = {}
    with path.open(encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            match = _COD_RH.search(row.get("enlace_cvlac") or "")
            if not match:
                continue
            cod_rh = match.group(1)
            entry = metadata.setdefault(
                cod_rh,
                {"names": set(), "departamentos": set(), "grupos": set()},
            )
            entry["names"].add((row.get("nombre_persona") or "").strip())
            entry["departamentos"].add((row.get("departamento") or "").strip())
            entry["grupos"].add((row.get("grupo_investigacion") or "").strip())
    return metadata


def read_candidates(lote: Path, metadata: dict[str, dict[str, set[str]]]) -> list[Candidate]:
    """Read the batch CSV and attach the stratification signals."""
    candidates: list[Candidate] = []
    with lote.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle, delimiter="|"):
            match = _COD_RH.search(row.get("url_cvlac") or "")
            if not match:
                continue
            cod_rh = match.group(1)
            meta = metadata.get(cod_rh, {})
            candidate = Candidate(
                cod_rh=cod_rh,
                row=row,
                departamentos=set(meta.get("departamentos", set())),
                grupos=set(meta.get("grupos", set())),
            )
            candidate.chars = sum(len(row.get(column) or "") for column in CONTENT_COLUMNS)
            candidate.filled_sections = sum(
                1 for column in CONTENT_COLUMNS if (row.get(column) or "").strip()
            )
            candidates.append(candidate)
    return candidates


def mark_edge_cases(candidates: list[Candidate]) -> None:
    """Flag the cases that historically break the pipeline."""
    name_counts = Counter(
        name
        for candidate in candidates
        for name in _names_of(candidate)
    )
    for candidate in candidates:
        if any(name_counts[name] > 1 for name in _names_of(candidate)):
            candidate.edge_flags.add("homonimo")
        if len(candidate.departamentos) > 1 or len(candidate.grupos) > 1:
            candidate.edge_flags.add("multi_afiliacion")
        if not (candidate.row.get("identificacion") or "").strip().startswith("Nombre "):
            candidate.edge_flags.add("identificacion_prefijada")
        if _is_uppercase(candidate.row.get("identificacion") or ""):
            candidate.edge_flags.add("nombre_mayusculas")
        if candidate.filled_sections <= 3:
            candidate.edge_flags.add("perfil_pobre")


def _names_of(candidate: Candidate) -> set[str]:
    text = candidate.row.get("identificacion") or ""
    match = re.search(
        r"Nombre\s+(.+?)(?:\s+(?:Nombre en citaciones|Nacionalidad|Sexo|INICIO))",
        text,
        re.IGNORECASE,
    )
    return {match.group(1).strip().lower()} if match else set()


def _is_uppercase(text: str) -> bool:
    letters = [char for char in text if char.isalpha()]
    return bool(letters) and all(char.isupper() for char in letters)


def stratified_selection(candidates: list[Candidate], size: int) -> list[Candidate]:
    """Pick edge cases first, then fill quotas proportional to department size."""
    by_cod_rh = {candidate.cod_rh: candidate for candidate in candidates}
    selected: dict[str, Candidate] = {}

    # One representative per edge-case type (the most productive one).
    edge_types = sorted({flag for candidate in candidates for flag in candidate.edge_flags})
    for flag in edge_types:
        pool = [candidate for candidate in candidates if flag in candidate.edge_flags]
        if pool:
            chosen = max(pool, key=lambda candidate: candidate.chars)
            selected.setdefault(chosen.cod_rh, chosen)

    # Department quotas (largest remainder), at least one per department.
    departments = defaultdict(list)
    for candidate in candidates:
        departments[candidate.primary_department].append(candidate)
    total = len(candidates)
    quotas: dict[str, int] = {}
    remainders: list[tuple[float, str]] = []
    for department, pool in departments.items():
        exact = size * len(pool) / total
        quotas[department] = max(1, int(exact))
        remainders.append((exact - int(exact), department))
    while sum(quotas.values()) > size:
        department = max(quotas, key=lambda key: quotas[key])
        quotas[department] -= 1
    remainders.sort(reverse=True)
    index = 0
    while sum(quotas.values()) < size and remainders:
        department = remainders[index % len(remainders)][1]
        quotas[department] += 1
        index += 1

    # Evenly spaced picks by richness so rich and poor profiles are represented.
    for department, quota in quotas.items():
        pool = sorted(departments[department], key=lambda candidate: candidate.chars)
        already = [candidate for candidate in pool if candidate.cod_rh in selected]
        slots = max(0, quota - len(already))
        if slots == 0:
            continue
        step = len(pool) / (slots + 1)
        for slot in range(slots):
            candidate = pool[min(len(pool) - 1, int(step * (slot + 1)))]
            selected.setdefault(candidate.cod_rh, candidate)

    # Fill any remaining slots with the richest unselected profiles.
    if len(selected) < size:
        for candidate in sorted(candidates, key=lambda item: item.chars, reverse=True):
            if candidate.cod_rh not in selected:
                selected[candidate.cod_rh] = candidate
            if len(selected) >= size:
                break

    return [by_cod_rh[cod_rh] for cod_rh in sorted(selected)][:size]


def write_sample(sample: list[Candidate], lote: Path, output: Path) -> None:
    """Write the sample CSV preserving the data contract."""
    with lote.open(encoding="utf-8", newline="") as source:
        header = next(csv.reader(source, delimiter="|"))
    with output.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, delimiter="|", quoting=csv.QUOTE_ALL, lineterminator="\n")
        writer.writerow(header)
        for candidate in sample:
            writer.writerow([candidate.row.get(column, "") for column in header])


def write_metadata(sample: list[Candidate], metadata_path: Path, output: Path) -> None:
    """Write the metadata rows of the sampled researchers."""
    wanted = {candidate.cod_rh for candidate in sample}
    with metadata_path.open(encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        fieldnames = reader.fieldnames or []
        rows = [
            row
            for row in reader
            if (match := _COD_RH.search(row.get("enlace_cvlac") or ""))
            and match.group(1) in wanted
        ]
    with output.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main() -> int:
    parser = argparse.ArgumentParser(description="Muestra estratificada del corpus real CvLAC.")
    parser.add_argument("--lote", required=True, help="CSV del lote real (23 columnas).")
    parser.add_argument("--metadata", required=True, help="CSV de metadatos por cod_rh.")
    parser.add_argument("--output", required=True, help="CSV de la muestra.")
    parser.add_argument("--metadata-output", required=True, help="CSV de metadatos de la muestra.")
    parser.add_argument("--size", type=int, default=100, help="Numero de investigadores.")
    args = parser.parse_args()

    lote = Path(args.lote)
    metadata_path = Path(args.metadata)
    metadata = read_metadata(metadata_path)
    candidates = read_candidates(lote, metadata)
    mark_edge_cases(candidates)
    sample = stratified_selection(candidates, args.size)

    output = Path(args.output)
    metadata_output = Path(args.metadata_output)
    output.parent.mkdir(parents=True, exist_ok=True)
    metadata_output.parent.mkdir(parents=True, exist_ok=True)
    write_sample(sample, lote, output)
    write_metadata(sample, metadata_path, metadata_output)

    departments = Counter(candidate.primary_department for candidate in sample)
    flags = Counter(flag for candidate in sample for flag in candidate.edge_flags)
    chars = sum(candidate.chars for candidate in sample)
    print(f"muestra: {len(sample)} investigadores -> {output}")
    print(f"metadatos: {metadata_output}")
    print(f"departamentos cubiertos: {len(departments)}")
    print(f"casos borde: {dict(flags)}")
    print(f"caracteres de contenido: {chars:,} (estimado ~{chars // 1200} fragmentos)")
    print("top departamentos:", dict(departments.most_common(6)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
