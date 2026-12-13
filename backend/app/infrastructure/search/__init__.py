"""Índice de evidencia léxica (búsqueda exacta de frases sin embeddings)."""

from .sqlite_evidence_index import (
    EvidenceIndexError,
    SqliteEvidenceIndex,
    SqliteEvidenceIndexBuilder,
    fts_query,
    normalize_phrase,
)

__all__ = [
    "EvidenceIndexError",
    "SqliteEvidenceIndex",
    "SqliteEvidenceIndexBuilder",
    "fts_query",
    "normalize_phrase",
]
