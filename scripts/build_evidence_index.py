"""Construye el índice léxico de evidencia (SQLite FTS5) desde Qdrant.

Uso:
    python scripts/build_evidence_index.py --collection cvlac_real_1000

El índice vive en ``data/processed/evidence_<coleccion>.sqlite`` (o en
``--output``) y lo usa el backend para los listados temáticos deterministas.
No re-embebe nada: solo copia los payloads ya indexados en Qdrant.

Se puede reconstruir en cualquier momento; es idempotente y se puede ejecutar
mientras el backend está en marcha (el archivo se reemplaza al final).
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "backend") not in sys.path:
    sys.path.insert(0, str(ROOT / "backend"))

from app.core.config import get_settings
from app.domain.entities.chunk import Chunk
from app.domain.value_objects.cvlac_url import CvLACUrl
from app.domain.value_objects.section import Section
from app.infrastructure.search import (
    SqliteEvidenceIndexBuilder,
)
from qdrant_client import QdrantClient

_BATCH = 1024


def _parse_args() -> argparse.Namespace:
    settings = get_settings()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--collection",
        default=settings.qdrant_collection,
        help="Colección de Qdrant (por defecto, QDRANT_COLLECTION).",
    )
    parser.add_argument(
        "--qdrant-url",
        default=settings.qdrant_url,
        help="URL de Qdrant (por defecto, QDRANT_URL).",
    )
    parser.add_argument(
        "--output",
        default=None,
        help="Ruta del índice (por defecto data/processed/evidence_<coleccion>.sqlite).",
    )
    parser.add_argument(
        "--rebuild",
        action="store_true",
        help="Vacía el índice antes de reconstruirlo (recomendado tras reindexar).",
    )
    return parser.parse_args()


def _chunk_from_payload(point) -> Chunk | None:
    payload = point.payload or {}
    content = payload.get("content")
    author = payload.get("author")
    section = payload.get("section")
    url = payload.get("url")
    if not content or not author or not section or not url:
        return None
    try:
        section_value = Section(section)
        cvlac_url = CvLACUrl(url)
    except ValueError:
        return None
    return Chunk(
        content=content,
        author=author,
        section=section_value,
        url=cvlac_url,
        researcher_id=payload.get("researcher_id") or "",
        departamentos=tuple(payload.get("departamentos") or ()),
        grupos=tuple(payload.get("grupos") or ()),
    )


def main() -> int:
    args = _parse_args()
    output = Path(args.output) if args.output else (
        ROOT / "data" / "processed" / f"evidence_{args.collection}.sqlite"
    )
    client = QdrantClient(url=args.qdrant_url)
    if not client.collection_exists(args.collection):
        print(f"No existe la colección {args.collection!r} en {args.qdrant_url}")
        return 1

    builder = SqliteEvidenceIndexBuilder(output)
    try:
        if args.rebuild:
            builder.reset()
        builder.set_meta("collection", args.collection)

        offset = None
        seen = 0
        started = time.perf_counter()
        while True:
            points, offset = client.scroll(
                collection_name=args.collection,
                with_payload=True,
                with_vectors=False,
                limit=_BATCH,
                offset=offset,
            )
            chunks = [chunk for point in points if (chunk := _chunk_from_payload(point))]
            builder.add_chunks(chunks)
            seen += len(points)
            elapsed = time.perf_counter() - started
            print(f"  {seen} puntos leídos ({elapsed:.1f}s)", flush=True)
            if offset is None:
                break
        stats = builder.finish()
    finally:
        builder.close()

    elapsed = time.perf_counter() - started
    print(
        f"Índice listo: {stats['chunks']} fragmentos, {stats['authors']} autores "
        f"en {elapsed:.1f}s -> {output}"
    )
    size_mb = output.stat().st_size / (1024 * 1024)
    print(f"Tamaño del archivo: {size_mb:.1f} MB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
