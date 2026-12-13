"""Compute Cohen's kappa between A1 and A2 acceptance qrels.

Usage:
    python scripts/compute_agreement.py
    python scripts/compute_agreement.py --a1 ... --a2 ... --output-json ...

Only rows labeled by both annotators are used. Missing labels are reported as
pending; they are never imputed.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import defaultdict
from dataclasses import asdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "backend") not in sys.path:
    sys.path.insert(0, str(ROOT / "backend"))

from app.application.services.agreement import cohen_kappa

DEFAULT_A1 = ROOT / "data/eval/annotation/qrels_A1.csv"
DEFAULT_A2 = ROOT / "data/eval/annotation/A2/qrels_A2.csv"
DEFAULT_CASES = ROOT / "data/eval/cases_acceptance.v1.jsonl"
DEFAULT_JSON = ROOT / "data/eval/annotation/agreement.json"
DEFAULT_DISAGREEMENTS = ROOT / "data/eval/annotation/disagreements.csv"


def normalize_label(value: str) -> str | None:
    """Map common CSV spellings to ``1``/``0``; blank stays pending."""
    cleaned = (value or "").strip().lower()
    if not cleaned:
        return None
    if cleaned in {"1", "si", "sí", "true", "yes"}:
        return "1"
    if cleaned in {"0", "no", "false"}:
        return "0"
    raise ValueError(f"Etiqueta no válida: {value!r}")


def read_qrels(path: Path) -> dict[tuple[str, str], dict[str, str]]:
    rows: dict[tuple[str, str], dict[str, str]] = {}
    if not path.is_file():
        raise FileNotFoundError(path)
    with path.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            case_id = (row.get("case_id") or "").strip()
            cod = (row.get("cod_rh") or "").strip()
            if case_id and cod:
                rows[(case_id, cod)] = row
    return rows


def read_case_types(path: Path) -> dict[str, str]:
    if not path.is_file():
        return {}
    types: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        item = json.loads(line)
        types[str(item["id"])] = str(item["tipo"])
    return types


def main() -> int:
    parser = argparse.ArgumentParser(description="Calcula κ entre qrels A1 y A2.")
    parser.add_argument("--a1", type=Path, default=DEFAULT_A1)
    parser.add_argument("--a2", type=Path, default=DEFAULT_A2)
    parser.add_argument("--cases", type=Path, default=DEFAULT_CASES)
    parser.add_argument("--output-json", type=Path, default=DEFAULT_JSON)
    parser.add_argument(
        "--output-disagreements", type=Path, default=DEFAULT_DISAGREEMENTS
    )
    args = parser.parse_args()

    a1 = read_qrels(args.a1)
    a2 = read_qrels(args.a2)
    case_types = read_case_types(args.cases)
    keys = sorted(set(a1) & set(a2))

    pairs: list[tuple[str, str]] = []
    by_case: dict[str, list[tuple[str, str]]] = defaultdict(list)
    by_type: dict[str, list[tuple[str, str]]] = defaultdict(list)
    disagreements: list[dict[str, str]] = []
    pending = 0
    for key in keys:
        left = normalize_label(a1[key].get("relevante", ""))
        right = normalize_label(a2[key].get("relevante", ""))
        if left is None or right is None:
            pending += 1
            continue
        case_id, _ = key
        pairs.append((left, right))
        by_case[case_id].append((left, right))
        by_type[case_types.get(case_id, "desconocido")].append((left, right))
        if left != right:
            disagreements.append(
                {
                    "case_id": case_id,
                    "autor": a1[key].get("autor", ""),
                    "cod_rh": key[1],
                    "A1": left,
                    "A2": right,
                }
            )

    global_result = cohen_kappa(pairs)
    output = {
        "a1": str(args.a1.relative_to(ROOT)),
        "a2": str(args.a2.relative_to(ROOT)),
        "overlap_rows": len(keys),
        "labeled_pairs": len(pairs),
        "pending_pairs": pending,
        "global": asdict(global_result),
        "by_case": {
            case_id: asdict(cohen_kappa(items))
            for case_id, items in sorted(by_case.items())
        },
        "by_type": {
            kind: asdict(cohen_kappa(items))
            for kind, items in sorted(by_type.items())
        },
    }
    args.output_json.parent.mkdir(parents=True, exist_ok=True)
    args.output_json.write_text(
        json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    args.output_disagreements.parent.mkdir(parents=True, exist_ok=True)
    with args.output_disagreements.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=["case_id", "autor", "cod_rh", "A1", "A2"],
            lineterminator="\n",
        )
        writer.writeheader()
        writer.writerows(disagreements)

    print(json.dumps(output["global"], ensure_ascii=False, indent=2))
    print(
        f"pares={len(pairs)} pendientes={pending} "
        f"desacuerdos={len(disagreements)} -> {args.output_json}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
