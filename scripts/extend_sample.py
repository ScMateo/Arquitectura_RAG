"""Extend an existing stratified sample without losing its researchers.

Builds a new sample of ``--size`` researchers by keeping the base sample and
selecting the remaining researchers with the same stratified strategy. The
base rows are preserved so previously validated queries remain valid.

Usage:
    python scripts/extend_sample.py \
        --lote "Nueva informacion/database/investigadores_lote.csv" \
        --metadata "Nueva informacion/database/investigadores.csv" \
        --base data/processed/real_sample_500.csv \
        --output data/processed/real_sample_1000.csv \
        --metadata-output data/processed/real_sample_1000_metadata.csv \
        --new-output data/processed/real_sample_1000_new.csv \
        --size 1000
"""

from __future__ import annotations

import argparse
import csv
from collections import Counter
from pathlib import Path

import sample_corpus as sc

csv.field_size_limit(10**9)


def cod_rhs(path: Path) -> set[str]:
    """Lee los ``cod_rh`` de un CSV de muestra con separador pipe."""
    found: set[str] = set()
    with path.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle, delimiter="|"):
            match = sc._COD_RH.search(row.get("url_cvlac") or "")
            if match:
                found.add(match.group(1))
    return found


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Amplía una muestra estratificada conservando la base."
    )
    parser.add_argument("--lote", required=True, help="CSV del lote real.")
    parser.add_argument("--metadata", required=True, help="CSV de metadatos completo.")
    parser.add_argument("--base", required=True, help="CSV de la muestra base.")
    parser.add_argument("--output", required=True, help="CSV de la muestra ampliada.")
    parser.add_argument(
        "--metadata-output", required=True, help="CSV de metadatos de la muestra ampliada."
    )
    parser.add_argument(
        "--new-output", required=True, help="CSV solo con los investigadores nuevos."
    )
    parser.add_argument("--size", type=int, default=1000, help="Tamaño total objetivo.")
    args = parser.parse_args()

    lote = Path(args.lote)
    metadata_path = Path(args.metadata)
    base_path = Path(args.base)
    output = Path(args.output)
    metadata_output = Path(args.metadata_output)
    new_output = Path(args.new_output)

    base_cods = cod_rhs(base_path)
    metadata = sc.read_metadata(metadata_path)
    candidates = sc.read_candidates(lote, metadata)
    sc.mark_edge_cases(candidates)
    by_cod = {candidate.cod_rh: candidate for candidate in candidates}

    missing = sorted(base_cods.difference(by_cod))
    if missing:
        raise SystemExit(f"La base contiene cod_rh ausentes en el lote: {missing[:5]}")

    base = [by_cod[cod] for cod in sorted(base_cods)]
    remaining = [candidate for candidate in candidates if candidate.cod_rh not in base_cods]
    needed = args.size - len(base)
    if needed <= 0:
        raise SystemExit(f"La base ya tiene {len(base)} investigadores; size={args.size}")
    if len(remaining) < needed:
        raise SystemExit(
            f"No hay suficientes candidatos: quedan {len(remaining)} y se necesitan {needed}"
        )

    new = sc.stratified_selection(remaining, needed)
    combined = sorted(base + new, key=lambda candidate: candidate.cod_rh)

    output.parent.mkdir(parents=True, exist_ok=True)
    metadata_output.parent.mkdir(parents=True, exist_ok=True)
    new_output.parent.mkdir(parents=True, exist_ok=True)
    sc.write_sample(combined, lote, output)
    sc.write_metadata(combined, metadata_path, metadata_output)
    sc.write_sample(new, lote, new_output)

    departments = Counter(candidate.primary_department for candidate in combined)
    flags = Counter(flag for candidate in combined for flag in candidate.edge_flags)
    chars = sum(candidate.chars for candidate in combined)
    print(f"base conservada: {len(base)}")
    print(f"nuevos: {len(new)}")
    print(f"muestra ampliada: {len(combined)} -> {output}")
    print(f"muestra nueva para indexar: {new_output}")
    print(f"metadatos: {metadata_output}")
    print(f"departamentos cubiertos: {len(departments)}")
    print(f"casos borde: {dict(flags)}")
    print(f"caracteres de contenido: {chars:,} (estimado ~{chars // 1200} fragmentos)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
