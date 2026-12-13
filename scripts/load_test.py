"""Prueba de carga reproducible contra /api/chat.

Uso:
    python scripts/load_test.py
    python scripts/load_test.py --users 5 --requests 25 --mode deterministic
    python scripts/load_test.py --users 5 --requests 10 --mode generative

El modo determinista no consume cuota. El generativo usa consultas puntuales y
debe espaciarse si el proveedor limita tokens por minuto.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import time
from pathlib import Path
from typing import Any

import httpx

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = ROOT / "data/processed/load_test.json"

DETERMINISTIC_QUERIES = [
    "¿Cuántos libros ha publicado Olga Lucia Bejarano Bejarano?",
    "¿Qué investigadores trabajan en salud pública?",
    "¿Qué investigadores de Boyacá han trabajado en educación?",
    "¿Quiénes integran el grupo GAIA?",
    "Dame el enlace de la hoja de vida de Elena Stashenko.",
    "¿Qué investigadores trabajan en computación cuántica?",
]

GENERATIVE_QUERIES = [
    "¿Cuál es la formación académica de Elena Stashenko?",
    "¿Cuál es la formación académica de Olena Klimenko Klimenko?",
]


def percentile(values: list[float], ratio: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    index = min(round(ratio * (len(ordered) - 1)), len(ordered) - 1)
    return ordered[index]


async def one_request(
    client: httpx.AsyncClient,
    semaphore: asyncio.Semaphore,
    url: str,
    query: str,
    index: int,
    timeout: float,
) -> dict[str, Any]:
    async with semaphore:
        started = time.perf_counter()
        try:
            response = await client.post(
                url,
                json={"message": query, "session_id": f"load-{index}"},
                timeout=timeout,
            )
            elapsed = time.perf_counter() - started
            data = response.json() if response.headers.get("content-type", "").startswith("application/json") else {}
            usage = data.get("usage") or {}
            return {
                "status": response.status_code,
                "elapsed": elapsed,
                "tokens": (usage.get("prompt_tokens") or 0)
                + (usage.get("completion_tokens") or 0),
                "sufficient": data.get("sufficient"),
                "error": "",
            }
        except Exception as error:  # noqa: BLE001 - la carga debe seguir
            return {
                "status": None,
                "elapsed": time.perf_counter() - started,
                "tokens": 0,
                "sufficient": None,
                "error": f"{type(error).__name__}: {error}",
            }


async def run(args: argparse.Namespace) -> dict[str, Any]:
    queries = (
        DETERMINISTIC_QUERIES if args.mode == "deterministic" else GENERATIVE_QUERIES
    )
    semaphore = asyncio.Semaphore(max(1, args.users))
    limits = httpx.Limits(max_connections=max(1, args.users))
    async with httpx.AsyncClient(limits=limits) as client:
        tasks = [
            one_request(
                client,
                semaphore,
                args.url,
                queries[index % len(queries)],
                index,
                args.timeout,
            )
            for index in range(args.requests)
        ]
        started = time.perf_counter()
        results = await asyncio.gather(*tasks)
        wall = time.perf_counter() - started

    latencies = [item["elapsed"] for item in results if not item["error"]]
    errors = [item for item in results if item["error"] or item["status"] != 200]
    return {
        "mode": args.mode,
        "users": args.users,
        "requests": args.requests,
        "wall_seconds": round(wall, 3),
        "throughput_rps": round(len(results) / wall, 3) if wall else 0.0,
        "ok": len(results) - len(errors),
        "errors": len(errors),
        "error_rate": round(len(errors) / len(results), 4) if results else 0.0,
        "p50": round(percentile(latencies, 0.50), 3),
        "p95": round(percentile(latencies, 0.95), 3),
        "max": round(max(latencies), 3) if latencies else 0.0,
        "tokens": sum(item["tokens"] for item in results),
        "failures": errors[:20],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Prueba de carga del chat.")
    parser.add_argument("--url", default="http://localhost:8081/api/chat")
    parser.add_argument("--users", type=int, default=5)
    parser.add_argument("--requests", type=int, default=20)
    parser.add_argument(
        "--mode", choices=["deterministic", "generative"], default="deterministic"
    )
    parser.add_argument("--timeout", type=float, default=180.0)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()

    summary = asyncio.run(run(args))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(
        f"{summary['mode']}: {summary['ok']}/{summary['requests']} OK, "
        f"P95 {summary['p95']} s, errores {summary['errors']}. "
        f"Resultado: {args.output}"
    )
    return 0 if summary["errors"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
