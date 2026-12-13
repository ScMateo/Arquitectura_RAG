"""Evaluación de recuperación sobre el conjunto de aceptación B (sin LLM).

Uso:
    python scripts/evaluate_acceptance.py \
        --cases data/eval/cases_acceptance.draft.jsonl \
        --collection cvlac_acceptance \
        --metadata data/eval/acceptance/acceptance_all_metadata.csv \
        --output data/eval/runs/retrieval_acceptance.csv

No crea, borra ni reindexa colecciones. Solo lee Qdrant y calcula métricas de
recuperación por caso. La relevancia se define por autor/`cod_rh` y, cuando el
caso lo indica, por sección.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from collections import defaultdict
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "backend") not in sys.path:
    sys.path.insert(0, str(ROOT / "backend"))

from app.application.services.retrieval_service import RetrievalService
from app.core.config import get_settings
from app.infrastructure.analysis import DeterministicQueryAnalyzer
from app.infrastructure.embeddings import Bm25SparseEncoder, HuggingFaceAdapter
from app.infrastructure.ingestion import AcronymNormalizer
from app.infrastructure.repositories.metadata_repository import (
    CsvMetadataRepository,
)
from app.infrastructure.reranking import WeightedReranker
from app.infrastructure.vectorstore import QdrantAdapter
from evaluation.metrics import (
    mrr_at_k,
    ndcg_at_k,
    percentile,
    precision_at_k,
)

DEFAULT_OUTPUT = ROOT / "data/eval/runs/retrieval_acceptance.csv"
DEFAULT_SUMMARY = ROOT / "data/eval/runs/retrieval_acceptance_summary.json"
RETRIEVAL_TYPES = {"puntual", "general", "relacional", "comparativa"}


def load_cases(path: Path, limit: int) -> list[dict]:
    cases = []
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            cases.append(json.loads(line))
            if limit and len(cases) >= limit:
                break
    return cases


def normalize_cod(value: object) -> str:
    return str(value or "").strip()


def main() -> int:
    parser = argparse.ArgumentParser(description="Recuperación sobre aceptación B.")
    parser.add_argument("--cases", type=Path, required=True)
    parser.add_argument("--collection", default="cvlac_acceptance")
    parser.add_argument("--metadata", type=Path, default=None)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--summary", type=Path, default=DEFAULT_SUMMARY)
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument(
        "--use-candidates",
        action="store_true",
        help=(
            "Usa la lista de candidatos léxicos como relevancia. Es un "
            "diagnóstico previo a la anotación; no es una métrica de aceptación."
        ),
    )
    args = parser.parse_args()

    if not args.cases.is_file():
        parser.error(f"No existe el archivo de casos: {args.cases}")
    cases = load_cases(args.cases, args.limit)
    if not cases:
        parser.error("El archivo de casos está vacío.")

    settings = get_settings()
    vector_store = QdrantAdapter(
        url=settings.qdrant_url,
        collection_name=args.collection,
        sparse_encoder=Bm25SparseEncoder(),
    )
    metadata = None
    if args.metadata and args.metadata.is_file():
        metadata = CsvMetadataRepository(str(args.metadata))
        names = [item.name for item in metadata.list_researchers() if item.name]
        affiliations = metadata.list_affiliations()
    else:
        names = vector_store.list_authors()
        affiliations = []

    retrieval = RetrievalService(
        normalizer=AcronymNormalizer(),
        analyzer=DeterministicQueryAnalyzer(names, affiliations),
        embedding_provider=HuggingFaceAdapter(
            settings.embedding_model_name,
            settings.embedding_device,
            batch_size=settings.embedding_batch_size,
            num_threads=settings.embedding_num_threads or None,
        ),
        vector_store=vector_store,
        reranker=WeightedReranker(),
        top_k_retrieval=settings.top_k_retrieval,
        top_k_final=settings.top_k_final,
    )

    rows: list[dict] = []
    by_type: dict[str, list[dict]] = defaultdict(list)
    skipped: list[str] = []
    for case in cases:
        case_id = str(case.get("id", ""))
        tipo = str(case.get("tipo", ""))
        query = str(case.get("consulta") or case.get("query") or "")
        target_cods = {
            normalize_cod(value) for value in case.get("cod_rh", []) if normalize_cod(value)
        }
        target_authors = {
            str(value).strip().lower()
            for value in case.get("autores_relevantes", [])
            if str(value).strip()
        }
        if not target_authors and not target_cods and args.use_candidates:
            candidates = case.get("candidatos", [])
            target_authors = {
                str(item.get("nombre", "")).strip().lower()
                for item in candidates
                if str(item.get("nombre", "")).strip()
            }
            target_cods = {
                normalize_cod(item.get("cod_rh"))
                for item in candidates
                if normalize_cod(item.get("cod_rh"))
            }
        if not target_authors and not target_cods and tipo != "negativa":
            # Caso general/relacional pendiente de qrels: no se inventa una
            # relevancia con la lista de candidatos salvo --use-candidates.
            skipped.append(case_id)
            continue
        sections = {
            str(value).strip() for value in case.get("secciones_esperadas", []) if value
        }
        started = time.perf_counter()
        chunks = retrieval.retrieve(query)
        elapsed_ms = (time.perf_counter() - started) * 1000

        retrieved_authors: list[str] = []
        retrieved_cods: list[str] = []
        relevance: list[bool] = []
        for chunk in chunks:
            author_key = chunk.author.strip().lower()
            cod = normalize_cod(chunk.researcher_id)
            retrieved_authors.append(author_key)
            retrieved_cods.append(cod)
            by_author = author_key in target_authors or (
                bool(target_cods) and cod in target_cods
            )
            by_section = not sections or chunk.section.value in sections
            relevance.append(bool(by_author and by_section))

        unique_authors = list(dict.fromkeys(retrieved_authors))
        top_authors = unique_authors[:10]
        target_count = max(len(target_authors) or len(target_cods), 1)
        top_author_cods = {
            author: {
                cod
                for cod, name in zip(retrieved_cods, retrieved_authors)
                if name == author
            }
            for author in top_authors
        }
        author_hits = len(
            {
                author
                for author in top_authors
                if author in target_authors
                or (target_cods and top_author_cods[author] & target_cods)
            }
        )
        is_negative = tipo == "negativa"
        metrics = {
            "precision_5": 0.0 if is_negative else precision_at_k(relevance, 5),
            "recall_10": 0.0 if is_negative else author_hits / target_count,
            "mrr_10": 0.0 if is_negative else mrr_at_k(relevance, 10),
            "ndcg_10": 0.0 if is_negative else ndcg_at_k(relevance, 10, target_count),
            "author_recall_10": 0.0 if is_negative else author_hits / target_count,
            "author_precision_10": 0.0
            if is_negative or not top_authors
            else author_hits / len(top_authors),
        }
        row = {
            "case_id": case_id,
            "tipo": tipo,
            "consulta": query,
            "latency_ms": round(elapsed_ms, 3),
            "chunks": len(chunks),
            "target_authors": target_count,
            "author_hits": author_hits,
            "qrels_estado": case.get("qrels_estado", "no_aplica"),
            "retrieved_authors": ";".join(unique_authors[:10]),
            "retrieved_cods": ";".join(retrieved_cods[:10]),
            **{key: round(value, 4) for key, value in metrics.items()},
        }
        rows.append(row)
        by_type[tipo].append(row)

    if not rows:
        print("No hay casos evaluables; faltan qrels o candidatos.")
        return 1
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

    metric_keys = [
        "precision_5",
        "recall_10",
        "mrr_10",
        "ndcg_10",
        "author_recall_10",
        "author_precision_10",
    ]
    retrieval_rows = [row for row in rows if row["tipo"] in RETRIEVAL_TYPES]
    overall_rows = retrieval_rows or rows
    summary = {
        "cases": len(rows),
        "skipped_without_qrels": len(skipped),
        "skipped_ids": skipped[:20],
        "qrels": "candidatos_lexicos" if args.use_candidates else "anotados",
        "collection": args.collection,
        "latency_ms": {
            "p50": round(percentile([row["latency_ms"] for row in rows], 0.50), 3),
            "p95": round(percentile([row["latency_ms"] for row in rows], 0.95), 3),
            "max": round(max(row["latency_ms"] for row in rows), 3),
        },
        "overall": {
            key: round(mean(row[key] for row in overall_rows), 4)
            for key in metric_keys
        },
        "by_type": {
            tipo: {
                "cases": len(items),
                **{
                    key: round(mean(item[key] for item in items), 4)
                    for key in metric_keys
                },
            }
            for tipo, items in sorted(by_type.items())
        },
    }
    args.summary.parent.mkdir(parents=True, exist_ok=True)
    args.summary.write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
