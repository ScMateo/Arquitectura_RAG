"""Congela la versión 1 de los casos y prepara el paquete ciego de A2.

Uso:
    python scripts/prepare_a2_package.py

Salidas:
    data/eval/cases_acceptance.v1.jsonl
    data/eval/cases_acceptance.v1.manifest.json
    data/eval/annotation/A2/casos_A2.csv
    data/eval/annotation/A2/qrels_A2.csv
    data/eval/annotation/A2/casos_A2_revision.csv
    data/eval/annotation/A2/INSTRUCCIONES_A2.md
    data/eval/annotation/A2/A2_manifest.json
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import random
from collections import Counter
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CASES = ROOT / "data/eval/cases_acceptance.draft.jsonl"
OUT = ROOT / "data/eval"
A2 = OUT / "annotation/A2"
SEED = 20261213
# 30 % de 60 = 18. Se cubren las 12 negativas/comparativas y se añaden
# 3 generales + 3 relacionales para que la κ se calcule sobre qrels reales.
A2_GENERAL = 3
A2_RELATIONAL = 3


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(description="Congela v1 y prepara A2.")
    parser.add_argument(
        "--force",
        action="store_true",
        help="Sobrescribe el paquete A2 aunque ya tenga anotaciones.",
    )
    args = parser.parse_args()

    def has_annotations(path: Path) -> bool:
        if not path.is_file():
            return False
        with path.open(encoding="utf-8", newline="") as handle:
            rows = list(csv.DictReader(handle))
        if not rows:
            return False
        if "relevante" in rows[0]:
            return any((row.get("relevante") or "").strip() for row in rows)
        if "estado" in rows[0]:
            return any(
                (row.get("estado") or "").strip().lower()
                not in {"", "pendiente", "borrador"}
                or (row.get("comentario") or "").strip()
                for row in rows
            )
        return True

    protected = [
        A2 / "casos_A2.csv",
        A2 / "qrels_A2.csv",
        A2 / "casos_A2_revision.csv",
    ]
    if not args.force and any(has_annotations(path) for path in protected):
        raise SystemExit(
            "El paquete A2 ya tiene datos; usa --force solo si vas a reiniciarlo."
        )

    items = [
        json.loads(line)
        for line in CASES.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    if len(items) != 60:
        raise SystemExit(f"Se esperaban 60 casos y hay {len(items)}")

    frozen = (
        "\n".join(json.dumps(item, ensure_ascii=False) for item in items) + "\n"
    )
    v1 = OUT / "cases_acceptance.v1.jsonl"
    v1.write_text(frozen, encoding="utf-8", newline="\n")
    v1_hash = sha256_bytes(v1.read_bytes())

    required = [item for item in items if item["tipo"] in {"negativa", "comparativa"}]
    general = [item for item in items if item["tipo"] == "general"]
    relational = [item for item in items if item["tipo"] == "relacional"]
    rng = random.Random(SEED)
    selected = (
        required
        + rng.sample(general, A2_GENERAL)
        + rng.sample(relational, A2_RELATIONAL)
    )
    selected.sort(key=lambda item: item["id"])
    selected_ids = {item["id"] for item in selected}

    A2.mkdir(parents=True, exist_ok=True)
    with (A2 / "casos_A2.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=["case_id", "tipo", "consulta", "motivo", "estado", "comentario"],
            lineterminator="\n",
        )
        writer.writeheader()
        for item in selected:
            motivo = (
                "obligatoria (negativa/comparativa)"
                if item["tipo"] in {"negativa", "comparativa"}
                else "30 % para qrels"
            )
            writer.writerow(
                {
                    "case_id": item["id"],
                    "tipo": item["tipo"],
                    "consulta": item["consulta"],
                    "motivo": motivo,
                    "estado": "pendiente",
                    "comentario": "",
                }
            )

    with (A2 / "casos_A2_revision.csv").open(
        "w", encoding="utf-8", newline=""
    ) as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=["case_id", "tipo", "consulta", "estado", "comentario"],
            lineterminator="\n",
        )
        writer.writeheader()
        for item in selected:
            writer.writerow(
                {
                    "case_id": item["id"],
                    "tipo": item["tipo"],
                    "consulta": item["consulta"],
                    "estado": "pendiente",
                    "comentario": "",
                }
            )

    qrels_fields = [
        "case_id",
        "autor",
        "cod_rh",
        "relevante",
        "seccion_evidencia",
        "hecho_clave",
        "comentario",
    ]
    qrels_rows = 0
    with (A2 / "qrels_A2.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=qrels_fields, lineterminator="\n")
        writer.writeheader()
        for item in selected:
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
                qrels_rows += 1

    instructions = """# Instrucciones para A2

Eres el **segundo anotador independiente**. No debes ver `qrels_A1.csv`,
`casos_revision.csv` de A1 ni las respuestas del sistema.

## Material

- `casos_A2.csv`: los 18 casos que debes revisar.
- `casos_A2_revision.csv`: marca `ok`, `corregir` o `duda` y comenta.
- `qrels_A2.csv`: para los casos generales/relacionales, marca cada autor.
- `../../acceptance/acceptance_all.csv` y `acceptance_all_metadata.csv`: corpus B.
- `../../../../docs/GUIA_ANOTACION_ACEPTACION.md`: reglas generales.

## Qué hacer

1. Para negativas/comparativas: verifica el comportamiento esperado y anota
   `ok`/`corregir`/`duda` en `casos_A2_revision.csv`.
2. Para generales/relacionales: en `qrels_A2.csv`, marca `relevante=1` solo si
   el autor tiene evidencia real del tema en su hoja; `0` si no.
   Completa `seccion_evidencia` y `hecho_clave`.
3. No edites `casos_A2.csv`; usa `casos_A2_revision.csv` para observaciones.
4. No consultes la anotación de A1.

## Criterio

- Un autor es relevante si al menos un fragmento de su hoja responde al tema.
- No basta con que aparezca la palabra de pasada.
- En relacionales, deben cumplirse **las dos** condiciones.
- En negativas, verifica que el término no tenga cobertura en el corpus B y en
  el corpus completo cuando aplique.

## Entrega

Cuando termines, avisa a A3. No cambies los archivos de A1.
"""
    (A2 / "INSTRUCCIONES_A2.md").write_text(instructions, encoding="utf-8", newline="\n")

    manifest = {
        "version": "acceptance_b_v1",
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "cases_file": str(v1.relative_to(ROOT)),
        "cases_sha256": v1_hash,
        "cases": len(items),
        "a2_seed": SEED,
        "a2_cases": len(selected),
        "a2_by_type": dict(Counter(item["tipo"] for item in selected)),
        "a2_qrels_rows": qrels_rows,
        "a2_ids": sorted(selected_ids),
    }
    (OUT / "cases_acceptance.v1.manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (A2 / "A2_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    print(f"v1: {v1} ({len(items)} casos, sha256={v1_hash[:16]}...)")
    print(f"A2: {A2} ({len(selected)} casos, {qrels_rows} filas de qrels)")
    print("A2 por tipo:", dict(Counter(item["tipo"] for item in selected)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
