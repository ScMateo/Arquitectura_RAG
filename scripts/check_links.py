"""Verifica que los enlaces CvLAC del corpus respondan y conserven su ``cod_rh``.

Uso:
    python scripts/check_links.py
    python scripts/check_links.py --csv data/processed/real_sample_1000.csv --limit 100
    python scripts/check_links.py --output data/processed/links.json

El código de salida es 1 si algún enlace falla, para poder usarlo en CI.
"""

from __future__ import annotations

import argparse
import csv
import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import httpx

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CSV = ROOT / "data/processed/real_sample_1000.csv"
DEFAULT_OUTPUT = ROOT / "data/processed/links.json"


@dataclass(frozen=True)
class LinkResult:
    """Resultado de comprobar un enlace."""

    url: str
    researcher: str
    cod_rh: str
    status: int | None
    final_url: str
    cod_rh_matches: bool
    error: str

    @property
    def ok(self) -> bool:
        return self.status == 200 and self.cod_rh_matches and not self.error


def _cod_rh(url: str) -> str:
    values = parse_qs(urlparse(url).query).get("cod_rh", [])
    return values[0] if values else ""


def check_one(url: str, researcher: str, timeout: float) -> LinkResult:
    expected = _cod_rh(url)
    try:
        response = httpx.get(url, timeout=timeout, follow_redirects=True)
        final = str(response.url)
        return LinkResult(
            url=url,
            researcher=researcher,
            cod_rh=expected,
            status=response.status_code,
            final_url=final,
            cod_rh_matches=bool(expected) and _cod_rh(final) == expected,
            error="",
        )
    except httpx.HTTPError as error:
        return LinkResult(
            url=url,
            researcher=researcher,
            cod_rh=expected,
            status=None,
            final_url="",
            cod_rh_matches=False,
            error=f"{type(error).__name__}: {error}",
        )


def read_rows(csv_path: Path, limit: int | None) -> list[tuple[str, str]]:
    csv.field_size_limit(10**9)
    rows: list[tuple[str, str]] = []
    with csv_path.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle, delimiter="|")
        for row in reader:
            url = (row.get("url_cvlac") or "").strip()
            if not url:
                continue
            rows.append((url, (row.get("nombre") or row.get("name") or "").strip()))
            if limit is not None and len(rows) >= limit:
                break
    return rows


def main() -> int:
    parser = argparse.ArgumentParser(description="Comprueba enlaces CvLAC.")
    parser.add_argument("--csv", type=Path, default=DEFAULT_CSV)
    parser.add_argument("--limit", type=int, default=0, help="0 = todos")
    parser.add_argument("--timeout", type=float, default=20.0)
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()

    if not args.csv.is_file():
        parser.error(f"No existe el CSV: {args.csv}")
    rows = read_rows(args.csv, args.limit or None)
    if not rows:
        parser.error("El CSV no contiene enlaces url_cvlac.")
    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
        results = list(
            pool.map(lambda row: check_one(row[0], row[1], args.timeout), rows)
        )

    failures = [result for result in results if not result.ok]
    summary = {
        "total": len(results),
        "ok": len(results) - len(failures),
        "failed": len(failures),
        "failures": [asdict(result) for result in failures],
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(
        f"Enlaces: {summary['ok']}/{summary['total']} válidos; "
        f"{summary['failed']} fallos. Resultado: {args.output}"
    )
    return 0 if not failures else 1


if __name__ == "__main__":
    raise SystemExit(main())
