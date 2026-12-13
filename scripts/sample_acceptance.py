"""Genera el conjunto de aceptación B (independiente de la muestra de desarrollo).

Uso:
    python scripts/sample_acceptance.py
    python scripts/sample_acceptance.py --base-size 200 --supplement-size 20

El conjunto base excluye los ``cod_rh`` de la muestra de desarrollo A. El
suplemento añade los homónimos exactos del corpus para los casos de
desambiguación; si un miembro del par está en A se incluye como control y se
marca en el manifiesto.

Salidas (por defecto en ``data/eval/acceptance/``):
    real_sample_acceptance_200.csv          base B
    real_sample_acceptance_200_metadata.csv metadatos de la base
    acceptance_supplement.csv               suplemento de homónimos
    acceptance_supplement_metadata.csv      metadatos del suplemento
    acceptance_all.csv                      base + suplemento (para indexar)
    acceptance_all_metadata.csv             metadatos de todo el conjunto
    acceptance_manifest.json                manifiesto, hashes y banderas
    representativeness.json                 TVD y mínimos de representatividad
    ambiguous_names.csv                     nombres parciales ambiguos de B
    homonym_pairs.csv                       pares de homónimos exactos
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
import unicodedata
from collections import Counter, defaultdict
from collections.abc import Iterable
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import sample_corpus as sc

csv.field_size_limit(10**9)

DEFAULT_LOTE = ROOT / "Nueva informacion/database/investigadores_lote.csv"
DEFAULT_METADATA = ROOT / "Nueva informacion/database/investigadores.csv"
DEFAULT_DEV = ROOT / "data/processed/real_sample_1000.csv"
DEFAULT_OUTPUT = ROOT / "data/eval/acceptance"

MIN_POOR_RATIO = 0.20
MIN_MULTI_AFFILIATION = 5
MIN_AMBIGUOUS_NAMES = 10


def sha256(path: Path) -> str:
    """SHA-256 de un archivo, leído por bloques."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def cod_rhs(path: Path) -> set[str]:
    found: set[str] = set()
    with path.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle, delimiter="|"):
            match = sc._COD_RH.search(row.get("url_cvlac") or "")
            if match:
                found.add(match.group(1))
    return found


def normalize_name(name: str) -> str:
    """Minúsculas, sin acentos y con espacios simples."""
    decomposed = unicodedata.normalize("NFD", name or "")
    without_marks = "".join(
        char for char in decomposed if unicodedata.category(char) != "Mn"
    )
    return " ".join(without_marks.lower().split())


def name_keys(name: str) -> set[str]:
    """Claves parciales de 2 y 3 tokens para detectar ambigüedad."""
    tokens = normalize_name(name).split()
    keys: set[str] = set()
    if len(tokens) >= 2:
        keys.add(" ".join(tokens[:2]))
    if len(tokens) >= 3:
        keys.add(" ".join(tokens[:3]))
    return keys


def ambiguous_name_index(
    metadata: dict[str, dict[str, set[str]]], cods: Iterable[str]
) -> dict[str, set[str]]:
    """Claves parciales que apuntan a más de un ``cod_rh`` dentro del pool."""
    index: dict[str, set[str]] = defaultdict(set)
    for cod in cods:
        for name in metadata.get(cod, {}).get("names", set()):
            for key in name_keys(name):
                index[key].add(cod)
    return {key: values for key, values in index.items() if len(values) > 1}


def homonym_index(
    metadata: dict[str, dict[str, set[str]]],
) -> dict[str, set[str]]:
    """Nombre completo normalizado -> todos los ``cod_rh`` del corpus."""
    index: dict[str, set[str]] = defaultdict(set)
    for cod, entry in metadata.items():
        for name in entry.get("names", set()):
            normalized = normalize_name(name)
            if normalized:
                index[normalized].add(cod)
    return {name: values for name, values in index.items() if len(values) > 1}


def has_ambiguous_name(
    candidate: sc.Candidate,
    metadata: dict[str, dict[str, set[str]]],
    ambiguous: dict[str, set[str]],
) -> bool:
    for name in metadata.get(candidate.cod_rh, {}).get("names", set()):
        if any(key in ambiguous for key in name_keys(name)):
            return True
    return False


def group_key(candidate: sc.Candidate) -> str:
    """Grupo primario del candidato (nombre estable) o pseudo-grupo."""
    return min(candidate.grupos) if candidate.grupos else f"SIN_GRUPO_{candidate.cod_rh}"


def group_size(candidate: sc.Candidate, members: dict[str, set[str]]) -> int:
    """Tamaño del grupo primario; 0 si no tiene grupo."""
    if not candidate.grupos:
        return 0
    return len(members[min(candidate.grupos)])


def balance_group_level(
    selected: list[sc.Candidate],
    pool: list[sc.Candidate],
    members: dict[str, set[str]],
    base_size: int,
    poor_min: int,
    multi_min: int,
    ambiguous_min: int,
    ambiguous_cods: set[str],
) -> list[sc.Candidate]:
    """Equilibra los terciles de tamaño de grupo representados en B.

    El muestreo por departamento y productividad tiende a sobrerrepresentar los
    grupos grandes (aportan más candidatos). Aquí se intercambian candidatos de
    grupos grandes por candidatos de grupos pequeños, preservando los mínimos
    de perfiles pobres, multi-afiliación y nombres ambiguos.
    """
    sizes = sorted(len(values) for values in members.values())
    if not sizes:
        return selected
    thresholds = (percentile(sizes, 1 / 3), percentile(sizes, 2 / 3))

    def tercile(candidate: sc.Candidate) -> str:
        value = group_size(candidate, members)
        if value <= thresholds[0]:
            return "bajo"
        if value <= thresholds[1]:
            return "medio"
        return "alto"

    def can_remove(candidate: sc.Candidate) -> bool:
        poor = sum(1 for item in selected if item.filled_sections <= 3)
        multi = sum(
            1
            for item in selected
            if len(item.departamentos) > 1 or len(item.grupos) > 1
        )
        ambiguous = sum(1 for item in selected if item.cod_rh in ambiguous_cods)
        if candidate.filled_sections <= 3 and poor <= poor_min:
            return False
        if (
            len(candidate.departamentos) > 1 or len(candidate.grupos) > 1
        ) and multi <= multi_min:
            return False
        return not (
            candidate.cod_rh in ambiguous_cods and ambiguous <= ambiguous_min
        )

    # Terciles del corpus completo (una entrada por grupo).
    full = Counter(
        "bajo"
        if size <= thresholds[0]
        else "medio"
        if size <= thresholds[1]
        else "alto"
        for size in sizes
    )
    total_full = sum(full.values())
    target_groups = len({group_key(candidate) for candidate in selected})
    targets = {
        key: round(target_groups * full[key] / total_full)
        for key in ("bajo", "medio", "alto")
    }

    for _ in range(base_size):
        groups: dict[str, list[sc.Candidate]] = defaultdict(list)
        for candidate in selected:
            groups[group_key(candidate)].append(candidate)
        current = Counter(tercile(members[0]) for members in groups.values())
        over = max(("bajo", "medio", "alto"), key=lambda key: current[key] - targets[key])
        under = min(("bajo", "medio", "alto"), key=lambda key: current[key] - targets[key])
        if current[over] <= targets[over] or current[under] >= targets[under]:
            break

        removable = [
            candidate
            for candidate in selected
            if tercile(candidate) == over
            and len(groups[group_key(candidate)]) == 1
            and can_remove(candidate)
        ]
        if not removable:
            removable = [
                candidate
                for candidate in selected
                if tercile(candidate) == over and can_remove(candidate)
            ]
        if not removable:
            break
        removable.sort(key=lambda candidate: candidate.chars)
        victim = removable[0]
        victim_department = victim.primary_department
        additions = [
            candidate
            for candidate in pool
            if candidate.cod_rh not in {item.cod_rh for item in selected}
            and tercile(candidate) == under
            and group_key(candidate) not in groups
        ]
        if not additions:
            break
        additions.sort(
            key=lambda candidate: (
                candidate.primary_department != victim_department,
                abs(candidate.chars - victim.chars),
            )
        )
        selected.remove(victim)
        selected.append(additions[0])

    # Ajuste fino de la mediana: los terciles pueden quedar equilibrados y la
    # mediana seguir por encima del corpus. Se intercambian grupos grandes por
    # grupos pequeños hasta que la diferencia sea ≤ 1 integrante.
    full_median = sizes[len(sizes) // 2]
    for _ in range(20):
        groups: dict[str, list[sc.Candidate]] = defaultdict(list)
        for candidate in selected:
            groups[group_key(candidate)].append(candidate)
        primary_sizes = sorted(
            len(members[key]) for key in groups if key in members
        )
        if not primary_sizes:
            break
        median = primary_sizes[len(primary_sizes) // 2]
        if median <= full_median + 1:
            break
        removable = [
            candidate
            for candidate in selected
            if candidate.grupos
            and len(members[min(candidate.grupos)]) > full_median
            and len(groups[group_key(candidate)]) == 1
            and can_remove(candidate)
        ]
        if not removable:
            break
        removable.sort(key=lambda candidate: candidate.chars)
        victim = removable[0]
        additions = [
            candidate
            for candidate in pool
            if candidate.cod_rh not in {item.cod_rh for item in selected}
            and candidate.grupos
            and len(members[min(candidate.grupos)]) <= full_median
            and group_key(candidate) not in groups
        ]
        if not additions:
            break
        additions.sort(
            key=lambda candidate: (
                candidate.primary_department != victim.primary_department,
                abs(candidate.chars - victim.chars),
            )
        )
        selected.remove(victim)
        selected.append(additions[0])

    return selected


def ensure_minimum(
    base: list[sc.Candidate],
    pool: list[sc.Candidate],
    predicate,
    minimum: int,
    protected,
) -> list[sc.Candidate]:
    """Sustituye candidatos no protegidos hasta alcanzar un mínimo."""
    selected = list(base)
    current = [candidate for candidate in selected if predicate(candidate)]
    if len(current) >= minimum:
        return selected

    additions = [candidate for candidate in pool if predicate(candidate)]
    additions.sort(key=lambda candidate: candidate.chars, reverse=True)
    needed = minimum - len(current)
    for addition in additions:
        if needed <= 0:
            break
        if any(candidate.cod_rh == addition.cod_rh for candidate in selected):
            continue
        replaceable = [
            candidate
            for candidate in reversed(selected)
            if not predicate(candidate) and not protected(candidate)
        ]
        if not replaceable:
            break
        selected.remove(replaceable[0])
        selected.append(addition)
        needed -= 1
    return selected


def distribution(values: Counter[str]) -> dict[str, float]:
    total = sum(values.values())
    return {key: value / total for key, value in values.items()} if total else {}


def tvd(left: Counter[str], right: Counter[str]) -> float:
    left_dist = distribution(left)
    right_dist = distribution(right)
    keys = set(left_dist) | set(right_dist)
    return 0.5 * sum(
        abs(left_dist.get(key, 0.0) - right_dist.get(key, 0.0)) for key in keys
    )


def tercile(value: int, thresholds: tuple[int, int]) -> str:
    if value <= thresholds[0]:
        return "bajo"
    if value <= thresholds[1]:
        return "medio"
    return "alto"


def percentile(values: list[int], ratio: float) -> int:
    ordered = sorted(values)
    index = min(round(ratio * (len(ordered) - 1)), len(ordered) - 1)
    return ordered[index]


def compact(candidate: sc.Candidate, metadata, base_cods, supplement_cods, flags):
    entry = metadata.get(candidate.cod_rh, {})
    return {
        "cod_rh": candidate.cod_rh,
        "nombre": min(entry["names"]) if entry.get("names") else "",
        "departamentos": sorted(candidate.departamentos),
        "grupos": sorted(candidate.grupos),
        "chars": candidate.chars,
        "filled_sections": candidate.filled_sections,
        "flags": sorted(flags),
        "en_base": candidate.cod_rh in base_cods,
        "en_suplemento": candidate.cod_rh in supplement_cods,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Genera el conjunto de aceptación B.")
    parser.add_argument("--lote", type=Path, default=DEFAULT_LOTE)
    parser.add_argument("--metadata", type=Path, default=DEFAULT_METADATA)
    parser.add_argument("--dev", type=Path, default=DEFAULT_DEV)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--base-size", type=int, default=200)
    parser.add_argument("--supplement-size", type=int, default=20)
    args = parser.parse_args()

    for path in (args.lote, args.metadata, args.dev):
        if not path.is_file():
            parser.error(f"No existe: {path}")

    output = args.output_dir
    output.mkdir(parents=True, exist_ok=True)

    lote_cods = cod_rhs(args.lote)
    dev_cods = cod_rhs(args.dev)
    remaining = lote_cods - dev_cods
    if len(remaining) < args.base_size:
        parser.error(f"Solo quedan {len(remaining)} candidatos para B.")

    metadata = sc.read_metadata(args.metadata)
    candidates = sc.read_candidates(args.lote, metadata)
    sc.mark_edge_cases(candidates)
    by_cod = {candidate.cod_rh: candidate for candidate in candidates}
    missing = sorted(lote_cods - by_cod.keys())
    if missing:
        parser.error(f"El lote no produjo candidatos para: {missing[:5]}")
    pool = [by_cod[cod] for cod in sorted(remaining)]
    all_candidates = [by_cod[cod] for cod in sorted(lote_cods)]

    ambiguous = ambiguous_name_index(metadata, remaining)
    ambiguous_cods = {
        cod for values in ambiguous.values() for cod in values
    }
    group_members: dict[str, set[str]] = defaultdict(set)
    for cod, entry in metadata.items():
        for group in entry.get("grupos", set()):
            if group:
                group_members[group].add(cod)

    selected = sc.stratified_selection(pool, args.base_size)
    selected = ensure_minimum(
        selected,
        pool,
        lambda candidate: candidate.filled_sections <= 3,
        int(args.base_size * MIN_POOR_RATIO),
        protected=lambda candidate: (
            candidate.filled_sections <= 3
            or len(candidate.departamentos) > 1
            or len(candidate.grupos) > 1
            or candidate.cod_rh in ambiguous_cods
        ),
    )
    selected = ensure_minimum(
        selected,
        pool,
        lambda candidate: len(candidate.departamentos) > 1
        or len(candidate.grupos) > 1,
        MIN_MULTI_AFFILIATION,
        protected=lambda candidate: (
            candidate.filled_sections <= 3 or candidate.cod_rh in ambiguous_cods
        ),
    )
    selected = ensure_minimum(
        selected,
        pool,
        lambda candidate: candidate.cod_rh in ambiguous_cods,
        MIN_AMBIGUOUS_NAMES,
        protected=lambda candidate: (
            candidate.filled_sections <= 3
            or len(candidate.departamentos) > 1
            or len(candidate.grupos) > 1
        ),
    )
    selected = balance_group_level(
        selected,
        pool,
        group_members,
        args.base_size,
        int(args.base_size * MIN_POOR_RATIO),
        MIN_MULTI_AFFILIATION,
        MIN_AMBIGUOUS_NAMES,
        ambiguous_cods,
    )
    selected = selected[: args.base_size]
    base_cods = {candidate.cod_rh for candidate in selected}

    # Suplemento: pares de homónimos exactos. Se incluyen ambos miembros del par;
    # si uno está en A se marca como control y no entra en las métricas base.
    homonyms = homonym_index(metadata)
    pair_rows: list[dict[str, object]] = []
    supplement: list[sc.Candidate] = []
    supplement_cods: set[str] = set()
    for name, cods in sorted(homonyms.items()):
        cods = {cod for cod in cods if cod in by_cod}
        if len(cods) < 2 or not any(cod in remaining for cod in cods):
            continue
        # Mantener pares completos: si no caben todos, saltar el par.
        if len(supplement_cods | cods) > args.supplement_size:
            continue
        for cod in sorted(cods):
            supplement_cods.add(cod)
            supplement.append(by_cod[cod])
            pair_rows.append(
                {
                    "nombre_normalizado": name,
                    "cod_rh": cod,
                    "en_A": cod in dev_cods,
                    "en_B": cod in remaining,
                    "en_base": cod in base_cods,
                }
            )

    supplement = sorted(
        {candidate.cod_rh: candidate for candidate in supplement}.values(),
        key=lambda candidate: candidate.cod_rh,
    )
    supplement_cods = {candidate.cod_rh for candidate in supplement}
    combined = sorted(
        {candidate.cod_rh: candidate for candidate in [*selected, *supplement]}.values(),
        key=lambda candidate: candidate.cod_rh,
    )

    base_path = output / f"real_sample_acceptance_{args.base_size}.csv"
    base_meta_path = output / f"real_sample_acceptance_{args.base_size}_metadata.csv"
    supplement_path = output / "acceptance_supplement.csv"
    supplement_meta_path = output / "acceptance_supplement_metadata.csv"
    all_path = output / "acceptance_all.csv"
    all_meta_path = output / "acceptance_all_metadata.csv"

    sc.write_sample(selected, args.lote, base_path)
    sc.write_metadata(selected, args.metadata, base_meta_path)
    sc.write_sample(supplement, args.lote, supplement_path)
    sc.write_metadata(supplement, args.metadata, supplement_meta_path)
    sc.write_sample(combined, args.lote, all_path)
    sc.write_metadata(combined, args.metadata, all_meta_path)

    # Representatividad: comparar B con el corpus completo.
    full_dept = Counter(candidate.primary_department for candidate in all_candidates)
    base_dept = Counter(candidate.primary_department for candidate in selected)
    full_chars = [candidate.chars for candidate in all_candidates]
    thresholds = (
        percentile(full_chars, 1 / 3),
        percentile(full_chars, 2 / 3),
    )
    full_terciles = Counter(tercile(candidate.chars, thresholds) for candidate in all_candidates)
    base_terciles = Counter(tercile(candidate.chars, thresholds) for candidate in selected)

    full_group_sizes = [len(members) for members in group_members.values()]
    # Un grupo por investigador (su grupo primario): evita contar dos veces a
    # quien pertenece a varios grupos y hace comparable la mediana con el corpus.
    base_groups = {
        min(candidate.grupos) for candidate in selected if candidate.grupos
    }
    base_group_sizes = [len(group_members[group]) for group in base_groups]
    median_full = sorted(full_group_sizes)[len(full_group_sizes) // 2] if full_group_sizes else 0
    median_base = sorted(base_group_sizes)[len(base_group_sizes) // 2] if base_group_sizes else 0

    poor_count = sum(1 for candidate in selected if candidate.filled_sections <= 3)
    multi_count = sum(
        1
        for candidate in selected
        if len(candidate.departamentos) > 1 or len(candidate.grupos) > 1
    )
    ambiguous_count = sum(
        1 for candidate in selected if candidate.cod_rh in ambiguous_cods
    )
    representativeness = {
        "base_size": len(selected),
        "departments_full": len(full_dept),
        "departments_base": len(base_dept),
        "tvd_department": round(tvd(full_dept, base_dept), 4),
        "tvd_productivity_terciles": round(tvd(full_terciles, base_terciles), 4),
        "median_group_size_full": median_full,
        "median_group_size_base": median_base,
        "median_group_size_difference": abs(median_full - median_base),
        "poor_profiles": poor_count,
        "poor_ratio": round(poor_count / len(selected), 4),
        "multi_affiliation": multi_count,
        "ambiguous_partial_names": ambiguous_count,
        "checks": {
            "tvd_department_le_0_10": tvd(full_dept, base_dept) <= 0.10,
            "tvd_productivity_le_0_10": tvd(full_terciles, base_terciles) <= 0.10,
            "group_median_le_1": abs(median_full - median_base) <= 1,
            "poor_ratio_ge_0_20": poor_count >= args.base_size * MIN_POOR_RATIO,
            "multi_affiliation_ge_5": multi_count >= MIN_MULTI_AFFILIATION,
            "ambiguous_names_ge_10": ambiguous_count >= MIN_AMBIGUOUS_NAMES,
        },
    }

    manifest = {
        "version": "acceptance_b_v1",
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "source": {
            "lote": str(args.lote.relative_to(ROOT)),
            "lote_sha256": sha256(args.lote),
            "lote_rows": len(lote_cods),
            "metadata": str(args.metadata.relative_to(ROOT)),
            "metadata_sha256": sha256(args.metadata),
            "dev": str(args.dev.relative_to(ROOT)),
            "dev_sha256": sha256(args.dev),
            "dev_rows": len(dev_cods),
            "candidates_after_exclusion": len(remaining),
        },
        "selection": {
            "strategy": "estratificada por departamento, productividad y casos borde",
            "base_size": len(selected),
            "supplement_size": len(supplement),
            "combined_size": len(combined),
            "supplement_policy": (
                "pares completos de homónimos exactos; los miembros de A se "
                "marcan como control y no se usan en métricas agregadas"
            ),
        },
        "outputs": {
            "base": str(base_path.relative_to(ROOT)),
            "base_sha256": sha256(base_path),
            "base_metadata": str(base_meta_path.relative_to(ROOT)),
            "base_metadata_sha256": sha256(base_meta_path),
            "supplement": str(supplement_path.relative_to(ROOT)),
            "supplement_sha256": sha256(supplement_path),
            "combined": str(all_path.relative_to(ROOT)),
            "combined_sha256": sha256(all_path),
            "combined_metadata": str(all_meta_path.relative_to(ROOT)),
            "combined_metadata_sha256": sha256(all_meta_path),
        },
        "representativeness": representativeness,
        "base": [
            compact(candidate, metadata, base_cods, supplement_cods, candidate.edge_flags)
            for candidate in selected
        ],
        "supplement": [
            compact(
                candidate,
                metadata,
                base_cods,
                supplement_cods,
                candidate.edge_flags | {"suplemento_homonimo"},
            )
            for candidate in supplement
        ],
    }

    (output / "acceptance_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (output / "representativeness.json").write_text(
        json.dumps(representativeness, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    with (output / "homonym_pairs.csv").open(
        "w", encoding="utf-8", newline=""
    ) as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=["nombre_normalizado", "cod_rh", "en_A", "en_B", "en_base"],
            lineterminator="\n",
        )
        writer.writeheader()
        writer.writerows(pair_rows)
    with (output / "ambiguous_names.csv").open(
        "w", encoding="utf-8", newline=""
    ) as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(["clave_parcial", "cod_rhs"])
        for key, values in sorted(ambiguous.items()):
            writer.writerow([key, ";".join(sorted(values))])

    print(f"Base B: {len(selected)} -> {base_path}")
    print(f"Suplemento: {len(supplement)} -> {supplement_path}")
    print(f"Combinado: {len(combined)} -> {all_path}")
    print(f"Manifiesto: {output / 'acceptance_manifest.json'}")
    print("Representatividad:")
    for key, value in representativeness.items():
        if key != "checks":
            print(f"  {key}: {value}")
    print("Checks:", representativeness["checks"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
