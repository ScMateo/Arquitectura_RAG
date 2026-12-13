"""Audit acceptance v1 cases against the B collection.

Deterministic cases run without the LLM. Generative cases require --allow-llm
so the audit never spends quota by accident.

Usage:
    python scripts/audit_acceptance.py
    python scripts/audit_acceptance.py --only B-K01,B-A01,B-X01
    python scripts/audit_acceptance.py --allow-llm --only B-P01,B-P02,B-S01
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
import time
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "backend") not in sys.path:
    sys.path.insert(0, str(ROOT / "backend"))

from app.api.dependencies import get_chat_use_case
from app.application.dto.chat import ChatRequest
from app.core.constants import INSUFFICIENT_ANSWER

CASES = ROOT / "data/eval/cases_acceptance.v1.jsonl"
DEFAULT_CSV = ROOT / "data/eval/runs/acceptance_audit.csv"
DEFAULT_JSON = ROOT / "data/eval/runs/acceptance_audit.json"
NUMBER = re.compile(r"\d+")
CITATION = re.compile(r"\[(\d{1,2})\]")


def fold(text: str) -> str:
    decomposed = unicodedata.normalize("NFD", text or "")
    return " ".join(
        "".join(
            char for char in decomposed if unicodedata.category(char) != "Mn"
        ).lower().split()
    )


def load_cases(path: Path) -> list[dict]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def expected_numbers(case: dict) -> list[str]:
    return NUMBER.findall(" ".join(case.get("hechos_clave", [])))


def check_multi_turn(case: dict, first, second, elapsed_ms: float) -> dict:
    facts = case.get("hechos_clave", [])
    first_number = NUMBER.findall(facts[0])[0] if facts else ""
    second_number = NUMBER.findall(facts[1])[0] if len(facts) > 1 else ""
    answers = [first.answer or "", second.answer or ""]
    checks = [
        ("primer turno", first_number in answers[0]),
        ("segundo turno", second_number in answers[1]),
        ("suficiente", first.sufficient is True and second.sufficient is True),
        (
            "urls con cod_rh",
            all(
                "cod_rh=" in source.url
                for response in (first, second)
                for source in (response.sources or [])
            ),
        ),
    ]
    usage = [
        (response.usage.prompt_tokens or 0) + (response.usage.completion_tokens or 0)
        for response in (first, second)
        if response.usage
    ]
    return {
        "case_id": case["id"],
        "tipo": "multi-turno",
        "consulta": case["consulta"],
        "ok": all(passed for _, passed in checks),
        "checks": "; ".join(f"{name}={'si' if passed else 'no'}" for name, passed in checks),
        "tokens": sum(usage),
        "prompt_tokens": sum(
            response.usage.prompt_tokens or 0
            for response in (first, second)
            if response.usage
        ),
        "completion_tokens": sum(
            response.usage.completion_tokens or 0
            for response in (first, second)
            if response.usage
        ),
        "latency_ms": round(elapsed_ms, 3),
        "sources": len(first.sources or []) + len(second.sources or []),
        "sufficient": first.sufficient and second.sufficient,
        "answer": " || ".join(answers)[:600].replace("\n", " "),
        "notes": "dos turnos en la misma sesión",
    }


def check_case(case: dict, response, elapsed_ms: float) -> dict:
    tipo = case["tipo"]
    answer = response.answer or ""
    folded = fold(answer)
    sources = response.sources or []
    usage = response.usage
    tokens = (usage.prompt_tokens or 0) + (usage.completion_tokens or 0) if usage else 0
    checks: list[tuple[str, bool]] = []
    notes: list[str] = []

    if tipo == "negativa":
        checks.append(("rechazo", response.sufficient is False))
        checks.append(("frase canonica", answer.strip() == INSUFFICIENT_ANSWER))
    elif tipo == "fuente":
        expected = fold(" ".join(case.get("fuentes_esperadas", [])))
        checks.append(("url", all(part in fold(answer) for part in expected.split())))
        checks.append(("cod_rh", any("cod_rh=" in source.url for source in sources)))
    elif tipo in {"conteo", "comparativa", "resumen"}:
        numbers = expected_numbers(case)
        checks.append(("cifras", all(number in answer for number in numbers)))
        checks.append(("suficiente", response.sufficient is True))
    elif tipo == "afiliacion":
        numbers = expected_numbers(case)
        checks.append(("conteo integrantes", all(number in answer for number in numbers)))
        checks.append(("suficiente", response.sufficient is True))
    elif tipo == "acronimo":
        names = [name for name in case.get("autores_relevantes", []) if name]
        checks.append(("al menos un integrante", any(fold(name) in folded for name in names)))
        checks.append(("suficiente", response.sufficient is True))
    elif tipo == "desambiguacion":
        names = [name for name in case.get("autores_relevantes", []) if name]
        checks.append(("candidatos", sum(fold(name) in folded for name in names) >= 2))
        checks.append(("suficiente", response.sufficient is True))
    elif tipo in {"general", "relacional"}:
        names = [item.get("nombre", "") for item in case.get("candidatos", [])]
        checks.append(("al menos un candidato", any(fold(name) in folded for name in names)))
        checks.append(("fuentes", len(sources) > 0))
        notes.append("qrels pendientes; se usa la lista de candidatos")
    elif tipo == "puntual":
        checks.append(("respuesta no vacia", bool(answer.strip())))
        checks.append(("suficiente", response.sufficient is True))
        notes.append("revisión manual de hechos")
    elif tipo == "multi-turno":
        numbers = expected_numbers(case)
        checks.append(("cifras", all(number in answer for number in numbers)))
        checks.append(("suficiente", response.sufficient is True))
    else:
        checks.append(("sin regla", False))

    cited = {int(number) for number in CITATION.findall(answer)}
    checks.append(("citas en rango", all(1 <= number <= len(sources) for number in cited)))
    checks.append(("urls con cod_rh", all("cod_rh=" in source.url for source in sources)))

    return {
        "case_id": case["id"],
        "tipo": tipo,
        "consulta": case["consulta"],
        "ok": all(passed for _, passed in checks),
        "checks": "; ".join(f"{name}={'si' if passed else 'no'}" for name, passed in checks),
        "tokens": tokens,
        "prompt_tokens": usage.prompt_tokens if usage else 0,
        "completion_tokens": usage.completion_tokens if usage else 0,
        "latency_ms": round(elapsed_ms, 3),
        "sources": len(sources),
        "sufficient": response.sufficient,
        "answer": answer[:600].replace("\n", " "),
        "notes": "; ".join(notes),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Audita los 60 casos de aceptación.")
    parser.add_argument("--cases", type=Path, default=CASES)
    parser.add_argument("--only", default="", help="IDs separados por coma.")
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--allow-llm", action="store_true")
    parser.add_argument("--output-csv", type=Path, default=DEFAULT_CSV)
    parser.add_argument("--output-json", type=Path, default=DEFAULT_JSON)
    args = parser.parse_args()

    cases = load_cases(args.cases)
    if args.only:
        wanted = {item.strip() for item in args.only.split(",") if item.strip()}
        cases = [case for case in cases if case["id"] in wanted]
    if args.limit:
        cases = cases[: args.limit]

    use_case = get_chat_use_case()
    rows: list[dict] = []
    for case in cases:
        if case["tipo"] in {"puntual", "resumen"} and not args.allow_llm:
            rows.append(
                {
                    "case_id": case["id"],
                    "tipo": case["tipo"],
                    "consulta": case["consulta"],
                    "ok": None,
                    "checks": "omitido: requiere --allow-llm",
                    "tokens": 0,
                    "prompt_tokens": 0,
                    "completion_tokens": 0,
                    "latency_ms": 0.0,
                    "sources": 0,
                    "sufficient": None,
                    "answer": "",
                    "notes": "",
                }
            )
            continue
        started = time.perf_counter()
        try:
            session_id = f"audit-{case['id']}"
            first = use_case.execute(
                ChatRequest(message=case["consulta"], session_id=session_id)
            )
            if case["tipo"] == "multi-turno":
                turns = case.get("turnos", [])
                second = use_case.execute(
                    ChatRequest(
                        message=turns[0]["consulta"] if turns else case["consulta"],
                        session_id=session_id,
                    )
                )
                rows.append(
                    check_multi_turn(
                        case,
                        first,
                        second,
                        (time.perf_counter() - started) * 1000,
                    )
                )
            else:
                rows.append(
                    check_case(case, first, (time.perf_counter() - started) * 1000)
                )
        except Exception as error:  # noqa: BLE001 - the audit continues
            rows.append(
                {
                    "case_id": case["id"],
                    "tipo": case["tipo"],
                    "consulta": case["consulta"],
                    "ok": False,
                    "checks": f"error: {type(error).__name__}",
                    "tokens": 0,
                    "prompt_tokens": 0,
                    "completion_tokens": 0,
                    "latency_ms": round((time.perf_counter() - started) * 1000, 3),
                    "sources": 0,
                    "sufficient": None,
                    "answer": str(error)[:300],
                    "notes": "",
                }
            )

    args.output_csv.parent.mkdir(parents=True, exist_ok=True)
    with args.output_csv.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    summary = {
        "cases": len(rows),
        "passed": sum(1 for row in rows if row["ok"] is True),
        "failed": sum(1 for row in rows if row["ok"] is False),
        "skipped": sum(1 for row in rows if row["ok"] is None),
        "zero_token": sum(1 for row in rows if row["tokens"] == 0),
        "tokens": sum(row["tokens"] for row in rows),
        "latency_ms": {
            "mean": round(sum(row["latency_ms"] for row in rows) / len(rows), 3)
            if rows
            else 0,
            "max": round(max(row["latency_ms"] for row in rows), 3) if rows else 0,
        },
        "rows": rows,
    }
    args.output_json.write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps({key: value for key, value in summary.items() if key != "rows"}, ensure_ascii=False, indent=2))
    for row in rows:
        if row["ok"] is False:
            print("FALLA", row["case_id"], row["checks"], row["answer"][:180])
    return 0 if summary["failed"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
