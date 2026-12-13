"""Copy a Qdrant collection with vectors and payloads.

Usage:
    python scripts/copy_collection.py \
        --source cvlac_real_500 --target cvlac_real_1000 \
        --url http://localhost:6333
"""

from __future__ import annotations

import argparse

from qdrant_client import QdrantClient, models

PAYLOAD_INDEXES = ("author", "section", "researcher_id", "departamentos", "grupos")


def main() -> int:
    parser = argparse.ArgumentParser(description="Copia una colección Qdrant completa.")
    parser.add_argument("--source", required=True)
    parser.add_argument("--target", required=True)
    parser.add_argument("--url", default="http://localhost:6333")
    parser.add_argument("--batch", type=int, default=128)
    args = parser.parse_args()

    client = QdrantClient(url=args.url)
    if not client.collection_exists(args.source):
        raise SystemExit(f"No existe la colección origen: {args.source}")

    source_info = client.get_collection(args.source)
    source_count = source_info.points_count or 0
    if client.collection_exists(args.target):
        target_count = client.get_collection(args.target).points_count or 0
        if target_count >= source_count:
            print(f"{args.target} ya tiene {target_count} puntos; no se copia de nuevo.")
            return 0
        client.delete_collection(args.target)
        print(f"colección destino recreada: {args.target}")

    client.create_collection(
        collection_name=args.target,
        vectors_config=source_info.config.params.vectors,
        sparse_vectors_config=source_info.config.params.sparse_vectors,
    )
    for field in PAYLOAD_INDEXES:
        client.create_payload_index(
            collection_name=args.target,
            field_name=field,
            field_schema=models.PayloadSchemaType.KEYWORD,
        )

    offset = None
    copied = 0
    while True:
        points, offset = client.scroll(
            collection_name=args.source,
            limit=args.batch,
            offset=offset,
            with_payload=True,
            with_vectors=True,
        )
        if not points:
            break
        client.upsert(
            collection_name=args.target,
            points=[
                models.PointStruct(
                    id=point.id,
                    vector=point.vector,
                    payload=point.payload,
                )
                for point in points
            ],
        )
        copied += len(points)
        print(f"copiados {copied}/{source_count}", flush=True)
        if offset is None:
            break

    final_count = client.get_collection(args.target).points_count or 0
    print(f"origen: {source_count} puntos; destino: {final_count} puntos")
    return 0 if final_count >= source_count else 1


if __name__ == "__main__":
    raise SystemExit(main())
