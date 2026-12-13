"""CLI: index a CvLAC CSV (data contract) into the vector store.

Usage:
    cd Arquitectura_RAG
    PYTHONPATH=backend python scripts/index.py data/sample/investigadores.csv

For the full corpus, add a checkpoint so an interrupted run can resume:
    PYTHONPATH=backend python scripts/index.py \
        "Nueva informacion/database/investigadores_lote.csv" \
        --checkpoint data/processed/cvlac_full.checkpoint.json
"""

import argparse
import logging
import sys
import time
from pathlib import Path

from qdrant_client import QdrantClient

from app.api.dependencies import get_indexer
from app.core.config import get_settings


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Indexa un CSV CvLAC conforme al contrato de datos (REGLAS_DATOS_CSV.md)."
    )
    parser.add_argument("csv_path", help="Ruta del archivo CSV a indexar.")
    parser.add_argument(
        "--batch",
        type=int,
        default=256,
        help="Fragmentos por lote de embedding y upsert (default: 256).",
    )
    parser.add_argument(
        "--checkpoint",
        help=(
            "Archivo JSON de progreso. Si existe, la indexación se reanuda "
            "desde la última fila completada."
        ),
    )
    parser.add_argument(
        "--restart",
        action="store_true",
        help="Ignora un checkpoint previo y empieza desde la primera fila.",
    )
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    if args.checkpoint and args.restart:
        Path(args.checkpoint).unlink(missing_ok=True)

    settings = get_settings()
    indexer = get_indexer()

    print(f"Indexando: {args.csv_path} (lote={args.batch})")
    if args.checkpoint:
        print(f"Checkpoint: {args.checkpoint}")
    start = time.perf_counter()
    indexed = indexer.index(
        args.csv_path,
        batch_size=args.batch,
        checkpoint_path=args.checkpoint,
    )
    elapsed = time.perf_counter() - start

    client = QdrantClient(url=settings.qdrant_url)
    info = client.get_collection(settings.qdrant_collection)

    print(f"OK   coleccion : {settings.qdrant_collection}")
    print(f"OK   puntos    : {info.points_count}")
    print(f"OK   nuevos    : {indexed}")
    print(f"OK   tiempo    : {elapsed:.2f}s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
