"""Dependency injection (composition root).

Wires the adapters, services and use cases into singletons.
"""

import json
import logging
import sqlite3
from functools import lru_cache
from pathlib import Path

from app.application.services.affiliation_directory import AffiliationDirectory
from app.application.services.generation_service import GenerationService
from app.application.services.name_directory import NameDirectory
from app.application.services.record_counter import RecordCounter
from app.application.services.retrieval_service import RetrievalService
from app.application.use_cases.chat_use_case import ChatUseCase
from app.core.config import get_settings
from app.domain.interfaces.evidence_index import IEvidenceIndex
from app.domain.interfaces.llm_provider import ILLMProvider
from app.domain.interfaces.metadata_provider import IMetadataProvider
from app.domain.interfaces.query_analyzer import IQueryAnalyzer
from app.infrastructure.analysis import DeterministicQueryAnalyzer
from app.infrastructure.conversation import InMemoryConversationStore
from app.infrastructure.embeddings import Bm25SparseEncoder, HuggingFaceAdapter
from app.infrastructure.ingestion import (
    AcronymNormalizer,
    Cleaner,
    CsvIngestor,
    Indexer,
    LogicalUnitChunker,
)
from app.infrastructure.llm import build_llm_provider
from app.infrastructure.repositories.metadata_repository import CsvMetadataRepository
from app.infrastructure.reranking import WeightedReranker
from app.infrastructure.search import (
    EvidenceIndexError,
    SqliteEvidenceIndex,
    SqliteEvidenceIndexBuilder,
)
from app.infrastructure.vectorstore import QdrantAdapter

logger = logging.getLogger(__name__)


@lru_cache
def _get_embedding_provider() -> HuggingFaceAdapter:
    settings = get_settings()
    return HuggingFaceAdapter(
        model_name=settings.embedding_model_name,
        device=settings.embedding_device,
        batch_size=settings.embedding_batch_size,
        num_threads=settings.embedding_num_threads or None,
    )


@lru_cache
def _get_sparse_encoder() -> Bm25SparseEncoder:
    # Léxico para la búsqueda híbrida (RT-2): BM25 sparse servido por Qdrant.
    return Bm25SparseEncoder()


@lru_cache
def _get_vector_store() -> QdrantAdapter:
    settings = get_settings()
    return QdrantAdapter(
        url=settings.qdrant_url,
        collection_name=settings.qdrant_collection,
        sparse_encoder=_get_sparse_encoder(),
    )


@lru_cache
def _get_llm_provider() -> ILLMProvider:
    return build_llm_provider(get_settings())


@lru_cache
def _get_metadata_provider() -> IMetadataProvider | None:
    # Metadatos de afiliación (departamento/grupo) unidos por cod_rh. Es
    # opcional: sin el CSV, el índice funciona sin enriquecimiento.
    settings = get_settings()
    if not settings.metadata_csv_path:
        return None
    # The CSV is optional (and gitignored): a missing file must not prevent the
    # API from starting, it only disables affiliation enrichment.
    if not Path(settings.metadata_csv_path).is_file():
        return None
    return CsvMetadataRepository(settings.metadata_csv_path)


def _declared_evidence_path() -> Path | None:
    """Ruta configurada del índice de evidencia (exista o no)."""
    settings = get_settings()
    if settings.evidence_index_path:
        return Path(settings.evidence_index_path)
    return Path("data/processed") / f"evidence_{settings.qdrant_collection}.sqlite"


@lru_cache
def _get_evidence_index() -> IEvidenceIndex | None:
    """Índice léxico de evidencia (opcional).

    Se resuelve, en orden: ``EVIDENCE_INDEX_PATH`` y
    ``data/processed/evidence_<colección>.sqlite``. Si el archivo no existe o
    no es compatible, el sistema sigue funcionando con la búsqueda vectorial.
    """
    candidate = _declared_evidence_path()
    if candidate is None or not candidate.is_file():
        return None
    try:
        return SqliteEvidenceIndex(candidate)
    except EvidenceIndexError as error:
        logger.warning("Índice de evidencia no usable (%s): %s", candidate, error)
        return None


@lru_cache
def _get_acronym_aliases() -> dict[str, str]:
    """Carga alias institucionales de alta confianza para consultas (HU-09).

    El diccionario se aplica al normalizar la pregunta, no al indexar: el texto
    original de la hoja de vida se conserva para citas y trazabilidad. Si el
    archivo falta o es inválido, las consultas siguen funcionando sin expansión.
    """
    settings = get_settings()
    path = Path(
        settings.acronym_aliases_path or "data/processed/acronym_aliases.json"
    )
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        logger.warning("Diccionario de alias ilegible (%s): %s", path, error)
        return {}
    aliases = data.get("aliases", data) if isinstance(data, dict) else {}
    if not isinstance(aliases, dict):
        return {}
    return {
        str(alias): str(canonical)
        for alias, canonical in aliases.items()
        if str(alias).strip() and str(canonical).strip()
    }


@lru_cache
def _get_query_analyzer() -> IQueryAnalyzer:
    # Analizador determinista: clasifica por reglas (nombres + secciones +
    # negación) sin gastar tokens del LLM. Con metadatos, los nombres salen del
    # CSV (barato) en lugar del scroll completo de la colección vectorial.
    provider = _get_metadata_provider()
    if provider is not None:
        names = [
            metadata.name
            for metadata in provider.list_researchers()
            if metadata.name
        ]
        affiliations = provider.list_affiliations()
    else:
        names = _get_vector_store().list_authors()
        affiliations = []
    return DeterministicQueryAnalyzer(names, affiliations)


@lru_cache
def get_chat_use_case() -> ChatUseCase:
    settings = get_settings()
    normalizer = AcronymNormalizer(_get_acronym_aliases())
    reranker = WeightedReranker()
    conversation_store = InMemoryConversationStore(
        max_history=settings.max_history,
        max_sessions=settings.max_conversation_sessions,
    )

    retrieval_service = RetrievalService(
        normalizer=normalizer,
        analyzer=_get_query_analyzer(),
        embedding_provider=_get_embedding_provider(),
        vector_store=_get_vector_store(),
        reranker=reranker,
        top_k_retrieval=settings.top_k_retrieval,
        top_k_final=settings.top_k_final,
    )
    generation_service = GenerationService(
        llm_provider=_get_llm_provider(),
        max_context_tokens=settings.max_context_tokens,
    )

    return ChatUseCase(
        retrieval_service=retrieval_service,
        generation_service=generation_service,
        conversation_store=conversation_store,
        record_counter=RecordCounter(_get_vector_store()),
        affiliation_directory=AffiliationDirectory(_get_metadata_provider()),
        name_directory=NameDirectory(_get_metadata_provider()),
        evidence_index=_get_evidence_index(),
    )


@lru_cache
def get_indexer() -> Indexer:
    settings = get_settings()
    cleaner = Cleaner()
    normalizer = AcronymNormalizer()
    chunker = LogicalUnitChunker(max_chunk_size=settings.chunk_size)
    ingestor = CsvIngestor(cleaner, normalizer, chunker, _get_metadata_provider())
    evidence_path = _declared_evidence_path()
    evidence_writer = None
    if evidence_path is not None:
        try:
            evidence_writer = SqliteEvidenceIndexBuilder(evidence_path)
        except (sqlite3.Error, OSError) as error:
            # En Docker el directorio de datos suele montarse como solo lectura.
            # La ingesta sigue funcionando en Qdrant; solo se omite la
            # actualización incremental del índice léxico.
            logger.warning(
                "Índice de evidencia sin escritura (%s): %s", evidence_path, error
            )
    return Indexer(
        ingestor=ingestor,
        embedding_provider=_get_embedding_provider(),
        vector_store=_get_vector_store(),
        evidence_index=evidence_writer,
    )
