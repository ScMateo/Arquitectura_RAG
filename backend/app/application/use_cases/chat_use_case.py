"""Chat use case: orchestrates retrieval, generation and conversation (HU-04/05/07/10)."""

import logging
import re
from collections.abc import Iterator
from dataclasses import replace

from ...core.constants import (
    AFFILIATION_THEME_MAX_MEMBERS,
    DEFAULT_CONTEXT_CHUNKS,
    GENERAL_RETRIEVAL_LIMIT,
    GENERATION_CONTEXT_CHUNKS,
    INSUFFICIENT_ANSWER,
    MAX_AFFILIATION_THEME_LISTED,
    MAX_THEME_LISTED,
    PRODUCTIVE_SECTIONS,
    QUERY_SYNONYMS,
)
from ...core.exceptions import LLMQuotaError, LLMUnavailableError
from ...domain.entities.chunk import Chunk
from ...domain.entities.message import Message
from ...domain.interfaces.conversation_store import IConversationStore
from ...domain.interfaces.evidence_index import IEvidenceIndex
from ...domain.value_objects.evidence_listing import EvidenceListing
from ...domain.value_objects.message_role import MessageRole
from ...domain.value_objects.query_analysis import QueryAnalysis
from ...domain.value_objects.section import Section
from ...domain.value_objects.token_usage import TokenUsage
from ...infrastructure.analysis.deterministic_analyzer import fold_text
from ..dto.chat import ChatRequest, ChatResponse, ChatStreamEvent, SourceDTO
from ..services.affiliation_directory import AffiliationDirectory
from ..services.answer_support import (
    align_citations,
    build_count_answer,
    enforce_verified_counts,
    has_citations,
    insufficient_answer,
    is_count_question,
    is_link_question,
    is_pure_count_question,
    is_summary_question,
    normalize_citations,
    summary_facts,
    verified_facts,
)
from ..services.generation_service import GenerationService
from ..services.name_directory import NameDirectory
from ..services.record_counter import RecordCounter
from ..services.retrieval_service import RetrievalService
from ..services.theme_terms import best_theme_phrase, display_phrase

_THEME_STOPWORDS = frozenset(
    {
        "grupo",
        "grupos",
        "departamento",
        "departamentos",
        "integrantes",
        "miembros",
        "personas",
        "trabajado",
        "trabajando",
        "han",
        "pertenecen",
        "adscritos",
        "vinculados",
        "registrados",
        "indexados",
        "corpus",
    }
)
_RESEARCHER_LIST_RE = re.compile(
    r"\b(investigador(?:es)?|qui[eé]nes|qui[eé]n|autores?|personas)\b",
    re.IGNORECASE,
)
# "publicado/publicación" también cubre libros y capítulos: la sección solo se
# filtra cuando la consulta pide "artículo(s)" de forma explícita.
_EXPLICIT_ARTICLES_RE = re.compile(r"\bart[ií]culos?\b", re.IGNORECASE)

logger = logging.getLogger(__name__)


class ChatUseCase:
    """Orquesta la recuperación y la generación con citación de fuentes."""

    def __init__(
        self,
        retrieval_service: RetrievalService,
        generation_service: GenerationService,
        conversation_store: IConversationStore,
        record_counter: RecordCounter | None = None,
        affiliation_directory: AffiliationDirectory | None = None,
        name_directory: NameDirectory | None = None,
        evidence_index: IEvidenceIndex | None = None,
    ) -> None:
        self._retrieval_service = retrieval_service
        self._generation_service = generation_service
        self._conversation_store = conversation_store
        self._record_counter = record_counter
        self._affiliation_directory = affiliation_directory
        self._name_directory = name_directory
        self._evidence_index = evidence_index

    def execute(self, request: ChatRequest) -> ChatResponse:
        session_id = request.session_id or "default"
        history = self._conversation_store.get(session_id).messages

        analysis = self._retrieval_service.analyze(request.message)
        analysis, inherited_count = self._analysis_with_history(analysis, history)
        listing = (
            self._affiliation_directory.build_listing(request.message, analysis)
            if self._affiliation_directory is not None
            else None
        )
        if listing is not None:
            answer, sources = listing
            self._conversation_store.add_message(
                session_id, Message(role=MessageRole.USER, content=request.message)
            )
            self._conversation_store.add_message(
                session_id, Message(role=MessageRole.ASSISTANT, content=answer)
            )
            return ChatResponse(
                answer=answer,
                sources=sources,
                usage=TokenUsage(),
                sufficient=True,
            )

        analysis, disambiguation = self._resolve_partial_name(
            request.message, analysis
        )
        if disambiguation is not None:
            answer, sources = disambiguation
            self._conversation_store.add_message(
                session_id, Message(role=MessageRole.USER, content=request.message)
            )
            self._conversation_store.add_message(
                session_id, Message(role=MessageRole.ASSISTANT, content=answer)
            )
            return ChatResponse(
                answer=answer,
                sources=sources,
                usage=TokenUsage(),
                sufficient=True,
            )

        link_response = self._link_response(request.message, analysis)
        if link_response is not None:
            answer, sources = link_response
            self._conversation_store.add_message(
                session_id, Message(role=MessageRole.USER, content=request.message)
            )
            self._conversation_store.add_message(
                session_id, Message(role=MessageRole.ASSISTANT, content=answer)
            )
            return ChatResponse(
                answer=answer, sources=sources, usage=TokenUsage(), sufficient=True
            )

        count_response = self._count_response(
            request.message, analysis, inherited_count
        )
        if count_response is not None:
            answer, sources = count_response
            self._conversation_store.add_message(
                session_id, Message(role=MessageRole.USER, content=request.message)
            )
            self._conversation_store.add_message(
                session_id, Message(role=MessageRole.ASSISTANT, content=answer)
            )
            return ChatResponse(
                answer=answer, sources=sources, usage=TokenUsage(), sufficient=True
            )

        evidence_response = self._evidence_response(request.message, analysis)
        if evidence_response is not None:
            answer, sources = evidence_response
            self._conversation_store.add_message(
                session_id, Message(role=MessageRole.USER, content=request.message)
            )
            self._conversation_store.add_message(
                session_id, Message(role=MessageRole.ASSISTANT, content=answer)
            )
            return ChatResponse(
                answer=answer,
                sources=sources,
                usage=TokenUsage(),
                sufficient=answer != INSUFFICIENT_ANSWER,
            )

        theme_words = self._affiliation_theme_words(request.message, analysis)
        general_theme_words = self._general_theme_words(request.message, analysis)
        retrieval_limit = (
            GENERAL_RETRIEVAL_LIMIT
            if general_theme_words
            else AFFILIATION_THEME_MAX_MEMBERS
            if theme_words
            else None
        )
        chunks = self._retrieval_service.retrieve(
            request.message,
            analysis,
            limit=retrieval_limit,
        )
        short_circuit = self._should_short_circuit(
            request.message, analysis, chunks
        )
        metadata_sources: list[SourceDTO] = []
        if short_circuit:
            answer = (
                self._affiliation_insufficient(analysis, request.message)
                if not chunks and analysis.affiliations
                else insufficient_answer(
                    analysis,
                    self._retrieval_service.filtered_section(
                        analysis, request.message
                    ),
                    self._record_counter,
                )
            )
            usage = TokenUsage()
            sufficient = False
        else:
            if theme_words:
                themed = self._affiliation_theme_response(
                    request.message,
                    analysis,
                    self._theme_chunks(analysis, theme_words, chunks),
                    theme_words,
                )
                if themed is not None:
                    answer, sources = themed
                    self._conversation_store.add_message(
                        session_id,
                        Message(role=MessageRole.USER, content=request.message),
                    )
                    self._conversation_store.add_message(
                        session_id,
                        Message(role=MessageRole.ASSISTANT, content=answer),
                    )
                    return ChatResponse(
                        answer=answer,
                        sources=sources,
                        usage=TokenUsage(),
                        sufficient=True,
                    )
            elif general_theme_words:
                general = self._general_theme_response(
                    request.message, analysis, chunks, general_theme_words
                )
                if general is not None:
                    answer, sources = general
                    self._conversation_store.add_message(
                        session_id,
                        Message(role=MessageRole.USER, content=request.message),
                    )
                    self._conversation_store.add_message(
                        session_id,
                        Message(role=MessageRole.ASSISTANT, content=answer),
                    )
                    return ChatResponse(
                        answer=answer,
                        sources=sources,
                        usage=TokenUsage(),
                        sufficient=True,
                    )
            if retrieval_limit is not None:
                chunks = chunks[:DEFAULT_CONTEXT_CHUNKS]
            else:
                chunks = chunks[:GENERATION_CONTEXT_CHUNKS]
            facts = verified_facts(request.message, analysis, self._record_counter)
            if is_summary_question(request.message):
                facts = summary_facts(analysis, self._record_counter) or facts
            generation = self._generation_service.generate(
                request.message,
                chunks,
                history,
                facts,
                self._affiliation_scope(analysis),
            )
            answer = normalize_citations(generation.text)
            answer = enforce_verified_counts(answer, facts)
            answer, used_chunks = align_citations(
                answer, list(generation.used_context)
            )
            usage = generation.usage
            sufficient = not self._is_refusal(answer)
            if not sufficient:
                answer = INSUFFICIENT_ANSWER
            metadata_sources = self._count_sources(answer, facts, analysis)

        self._conversation_store.add_message(
            session_id, Message(role=MessageRole.USER, content=request.message)
        )
        self._conversation_store.add_message(
            session_id, Message(role=MessageRole.ASSISTANT, content=answer)
        )

        return ChatResponse(
            answer=answer,
            sources=(
                []
                if not sufficient
                else metadata_sources
                or [self._to_source_dto(chunk) for chunk in used_chunks]
            ),
            usage=usage,
            sufficient=sufficient,
        )

    def execute_stream(self, request: ChatRequest) -> Iterator[ChatStreamEvent]:
        """Ejecuta el chat emitiendo la respuesta de forma incremental (streaming).

        Yields:
            Eventos `token` con cada porción, y al final `sources` y `done`.
        """
        session_id = request.session_id or "default"
        history = self._conversation_store.get(session_id).messages

        analysis = self._retrieval_service.analyze(request.message)
        analysis, inherited_count = self._analysis_with_history(analysis, history)
        listing = (
            self._affiliation_directory.build_listing(request.message, analysis)
            if self._affiliation_directory is not None
            else None
        )
        if listing is not None:
            answer, sources = listing
            self._conversation_store.add_message(
                session_id, Message(role=MessageRole.USER, content=request.message)
            )
            self._conversation_store.add_message(
                session_id, Message(role=MessageRole.ASSISTANT, content=answer)
            )
            yield ChatStreamEvent(type="token", content=answer)
            yield ChatStreamEvent(type="sources", sources=sources)
            yield ChatStreamEvent(
                type="done", content=answer, usage=TokenUsage(), sufficient=True
            )
            return

        analysis, disambiguation = self._resolve_partial_name(
            request.message, analysis
        )
        if disambiguation is not None:
            answer, sources = disambiguation
            self._conversation_store.add_message(
                session_id, Message(role=MessageRole.USER, content=request.message)
            )
            self._conversation_store.add_message(
                session_id, Message(role=MessageRole.ASSISTANT, content=answer)
            )
            yield ChatStreamEvent(type="token", content=answer)
            yield ChatStreamEvent(type="sources", sources=sources)
            yield ChatStreamEvent(
                type="done", content=answer, usage=TokenUsage(), sufficient=True
            )
            return

        link_response = self._link_response(request.message, analysis)
        if link_response is not None:
            answer, sources = link_response
            self._conversation_store.add_message(
                session_id, Message(role=MessageRole.USER, content=request.message)
            )
            self._conversation_store.add_message(
                session_id, Message(role=MessageRole.ASSISTANT, content=answer)
            )
            yield ChatStreamEvent(type="token", content=answer)
            yield ChatStreamEvent(type="sources", sources=sources)
            yield ChatStreamEvent(
                type="done", content=answer, usage=TokenUsage(), sufficient=True
            )
            return

        count_response = self._count_response(
            request.message, analysis, inherited_count
        )
        if count_response is not None:
            answer, sources = count_response
            self._conversation_store.add_message(
                session_id, Message(role=MessageRole.USER, content=request.message)
            )
            self._conversation_store.add_message(
                session_id, Message(role=MessageRole.ASSISTANT, content=answer)
            )
            yield ChatStreamEvent(type="token", content=answer)
            yield ChatStreamEvent(type="sources", sources=sources)
            yield ChatStreamEvent(
                type="done", content=answer, usage=TokenUsage(), sufficient=True
            )
            return

        evidence_response = self._evidence_response(request.message, analysis)
        if evidence_response is not None:
            answer, sources = evidence_response
            self._conversation_store.add_message(
                session_id, Message(role=MessageRole.USER, content=request.message)
            )
            self._conversation_store.add_message(
                session_id, Message(role=MessageRole.ASSISTANT, content=answer)
            )
            sufficient = answer != INSUFFICIENT_ANSWER
            yield ChatStreamEvent(type="token", content=answer)
            yield ChatStreamEvent(type="sources", sources=sources)
            yield ChatStreamEvent(
                type="done",
                content=answer,
                usage=TokenUsage(),
                sufficient=sufficient,
            )
            return

        theme_words = self._affiliation_theme_words(request.message, analysis)
        general_theme_words = self._general_theme_words(request.message, analysis)
        retrieval_limit = (
            GENERAL_RETRIEVAL_LIMIT
            if general_theme_words
            else AFFILIATION_THEME_MAX_MEMBERS
            if theme_words
            else None
        )
        chunks = self._retrieval_service.retrieve(
            request.message,
            analysis,
            limit=retrieval_limit,
        )

        short_circuit = self._should_short_circuit(
            request.message, analysis, chunks
        )
        if short_circuit:
            answer = (
                self._affiliation_insufficient(analysis, request.message)
                if not chunks and analysis.affiliations
                else insufficient_answer(
                    analysis,
                    self._retrieval_service.filtered_section(
                        analysis, request.message
                    ),
                    self._record_counter,
                )
            )
            self._conversation_store.add_message(
                session_id, Message(role=MessageRole.USER, content=request.message)
            )
            self._conversation_store.add_message(
                session_id, Message(role=MessageRole.ASSISTANT, content=answer)
            )
            yield ChatStreamEvent(type="token", content=answer)
            yield ChatStreamEvent(type="sources", sources=[])
            yield ChatStreamEvent(
                type="done", content=answer, usage=TokenUsage(), sufficient=False
            )
            return

        if theme_words:
            themed = self._affiliation_theme_response(
                request.message,
                analysis,
                self._theme_chunks(analysis, theme_words, chunks),
                theme_words,
            )
            if themed is not None:
                answer, sources = themed
                self._conversation_store.add_message(
                    session_id,
                    Message(role=MessageRole.USER, content=request.message),
                )
                self._conversation_store.add_message(
                    session_id,
                    Message(role=MessageRole.ASSISTANT, content=answer),
                )
                yield ChatStreamEvent(type="token", content=answer)
                yield ChatStreamEvent(type="sources", sources=sources)
                yield ChatStreamEvent(
                    type="done", content=answer, usage=TokenUsage(), sufficient=True
                )
                return
        elif general_theme_words:
            general = self._general_theme_response(
                request.message, analysis, chunks, general_theme_words
            )
            if general is not None:
                answer, sources = general
                self._conversation_store.add_message(
                    session_id,
                    Message(role=MessageRole.USER, content=request.message),
                )
                self._conversation_store.add_message(
                    session_id,
                    Message(role=MessageRole.ASSISTANT, content=answer),
                )
                yield ChatStreamEvent(type="token", content=answer)
                yield ChatStreamEvent(type="sources", sources=sources)
                yield ChatStreamEvent(
                    type="done", content=answer, usage=TokenUsage(), sufficient=True
                )
                return
        if retrieval_limit is not None:
            chunks = chunks[:DEFAULT_CONTEXT_CHUNKS]
        else:
            chunks = chunks[:GENERATION_CONTEXT_CHUNKS]

        facts = verified_facts(request.message, analysis, self._record_counter)
        if is_summary_question(request.message):
            facts = summary_facts(analysis, self._record_counter) or facts
        try:
            generation = self._generation_service.generate_stream(
                request.message,
                chunks,
                history,
                facts,
                self._affiliation_scope(analysis),
            )
            for delta in generation:
                yield ChatStreamEvent(type="token", content=delta)
            result = generation.result
        except (LLMQuotaError, LLMUnavailableError) as error:
            yield self._stream_error_event(error)
            return
        except Exception:  # el stream ya empezó; hay que cerrarlo con un evento
            logger.exception("Fallo inesperado durante la generación en streaming")
            yield ChatStreamEvent(
                type="done",
                content=(
                    "No se pudo completar la respuesta. Inténtalo de nuevo en "
                    "unos segundos."
                ),
                usage=TokenUsage(),
                sufficient=False,
            )
            return

        answer = normalize_citations(result.text)
        answer = enforce_verified_counts(answer, facts)
        answer, used_chunks = align_citations(answer, list(result.used_context))
        sufficient = not self._is_refusal(answer)
        if not sufficient:
            answer = INSUFFICIENT_ANSWER
        metadata_sources = (
            self._count_sources(answer, facts, analysis) if sufficient else []
        )
        sources = (
            metadata_sources
            or [self._to_source_dto(chunk) for chunk in used_chunks]
            if sufficient
            else []
        )
        self._conversation_store.add_message(
            session_id, Message(role=MessageRole.USER, content=request.message)
        )
        self._conversation_store.add_message(
            session_id, Message(role=MessageRole.ASSISTANT, content=answer)
        )

        yield ChatStreamEvent(type="sources", sources=sources)
        yield ChatStreamEvent(
            type="done",
            content=answer,
            usage=result.usage,
            sufficient=sufficient,
        )

    @staticmethod
    def _stream_error_event(error: Exception) -> ChatStreamEvent:
        """Convierte un fallo del proveedor en un evento ``done`` de error.

        El stream ya envió cabeceras, así que no se puede devolver un 429/503;
        se cierra con ``sufficient=False`` para que el frontend no muestre una
        respuesta parcial como si fuera válida.
        """
        if isinstance(error, LLMQuotaError):
            message = (
                "Se agotó el límite diario del proveedor del modelo. Podrás "
                "volver a consultar cuando la cuota se renueve."
                if error.daily_limit
                else "El proveedor del modelo alcanzó su límite de cuota. "
                "Espera un momento y vuelve a intentarlo."
            )
        else:
            message = (
                "El proveedor del modelo no está disponible en este momento. "
                "Inténtalo de nuevo en unos segundos."
            )
        return ChatStreamEvent(
            type="done",
            content=message,
            usage=TokenUsage(),
            sufficient=False,
        )

    def _analysis_with_history(
        self,
        analysis: QueryAnalysis,
        history: list[Message],
    ) -> tuple[QueryAnalysis, bool]:
        """Hereda la sección y la intención de conteo de un seguimiento.

        Si la consulta actual solo aporta un nombre ("¿Y Olena?") y la anterior
        era un conteo sobre una sección, se reutiliza esa sección. Así el
        seguimiento no depende de que el modelo recuerde la pregunta anterior.
        """
        if analysis.sections or not analysis.researcher_names:
            return analysis, False
        for message in reversed(history):
            if message.role is not MessageRole.USER:
                continue
            previous = self._retrieval_service.analyze(message.content)
            if len(previous.sections) == 1 and is_count_question(message.content):
                return replace(analysis, sections=previous.sections), True
            break
        return analysis, False

    def _link_response(
        self,
        query: str,
        analysis: QueryAnalysis,
    ) -> tuple[str, list[SourceDTO]] | None:
        """Responde un enlace CvLAC desde los metadatos, sin llamar al LLM."""
        if (
            self._affiliation_directory is None
            or not is_link_question(query)
            or not analysis.researcher_names
        ):
            return None
        sources = self._affiliation_directory.sources_for_names(
            analysis.researcher_names
        )
        if not sources:
            return None
        if len(sources) == 1:
            source = sources[0]
            return (
                f"La hoja de vida de {source.author} está en: {source.url}",
                sources,
            )
        lines = "\n".join(f"- {source.author}: {source.url}" for source in sources)
        return f"Las hojas de vida están en:\n{lines}", sources

    def _count_response(
        self,
        query: str,
        analysis: QueryAnalysis,
        inherited_count: bool,
    ) -> tuple[str, list[SourceDTO]] | None:
        """Responde un conteo o comparación sin generar tokens."""
        if self._record_counter is None:
            return None
        if is_link_question(query) or is_summary_question(query):
            return None
        if not (inherited_count or is_pure_count_question(query)):
            return None
        facts = verified_facts(
            query,
            analysis,
            self._record_counter,
            force_count=inherited_count,
        )
        if not facts:
            return None
        sources = (
            self._affiliation_directory.sources_for_names(analysis.researcher_names)
            if self._affiliation_directory is not None
            else []
        )
        rows = sum(1 for line in facts.splitlines() if line.startswith("- "))
        citation_count = len(sources) if len(sources) == rows else 0
        answer = build_count_answer(facts, citation_count)
        if not answer:
            return None
        return answer, sources

    def _evidence_response(
        self,
        query: str,
        analysis: QueryAnalysis,
    ) -> tuple[str, list[SourceDTO]] | None:
        """Listado temático determinista sobre todo el corpus (índice FTS).

        A diferencia del listado vectorial, aquí no se pierde ningún autor: la
        frase se busca en todos los fragmentos indexados y el coste depende de
        las coincidencias, no del tamaño del corpus. Se usa para
        "¿qué investigadores trabajan en X?" y para "integrantes de Y que
        trabajaron en X". No consume tokens.

        Args:
            query: Consulta original.
            analysis: Análisis determinista de la consulta.

        Returns:
            Respuesta y fuentes, o ``None`` si la consulta no es un listado
            temático o el índice no tiene evidencia.
        """
        if self._evidence_index is None:
            return None
        if (
            analysis.researcher_names
            or analysis.is_negative
            or analysis.is_multi_topic
        ):
            return None

        base_phrases = best_theme_phrase(query, analysis.affiliations)
        if not base_phrases:
            return None
        sections = tuple(analysis.sections) if len(analysis.sections) == 1 else ()
        if (
            sections
            and sections[0] is Section.ARTICULOS
            and not _EXPLICIT_ARTICLES_RE.search(query)
        ):
            sections = ()

        if analysis.affiliations:
            listing = self._search_evidence(
                base_phrases,
                sections,
                analysis.affiliations,
                MAX_AFFILIATION_THEME_LISTED,
            )
            scope = "En " + " y ".join(analysis.affiliations)
            include_excerpt = True
        elif _RESEARCHER_LIST_RE.search(query):
            listing = self._search_evidence(
                base_phrases, sections, (), MAX_THEME_LISTED
            )
            if not listing.chunks:
                # El índice es exhaustivo: si la frase y sus sinónimos no
                # aparecen en ninguna hoja, la respuesta correcta es el rechazo
                # canónico. Se evita una generación de ~4.000 tokens para
                # negativas ("computación cuántica").
                listing = self._search_evidence(
                    self._with_synonyms(base_phrases),
                    sections,
                    (),
                    MAX_THEME_LISTED,
                )
            if not listing.chunks:
                return INSUFFICIENT_ANSWER, []
            scope = "En el corpus"
            include_excerpt = False
        else:
            return None

        if not listing.chunks:
            return None
        return self._render_evidence_listing(
            query, base_phrases, scope, listing, include_excerpt
        )

    @staticmethod
    def _with_synonyms(phrases: tuple[str, ...]) -> tuple[str, ...]:
        """Añade los sinónimos configurados para ampliar la búsqueda exacta."""
        expanded: list[str] = list(phrases)
        for phrase in phrases:
            for key, values in QUERY_SYNONYMS.items():
                if key == phrase:
                    expanded.extend(fold_text(value) for value in values)
        return tuple(dict.fromkeys(expanded))

    def _search_evidence(
        self,
        phrases: tuple[str, ...],
        sections: tuple[Section, ...],
        affiliations: tuple[str, ...],
        limit: int,
    ) -> EvidenceListing:
        """Busca la evidencia en secciones productivas y cae a todas si no hay."""
        index = self._evidence_index
        if index is None:
            return EvidenceListing()
        if sections:
            return index.search_phrases(phrases, sections, affiliations, limit)
        productive = tuple(Section(value) for value in PRODUCTIVE_SECTIONS)
        listing = index.search_phrases(phrases, productive, affiliations, limit)
        if listing.chunks:
            return listing
        return index.search_phrases(phrases, (), affiliations, limit)

    def _render_evidence_listing(
        self,
        query: str,
        phrases: tuple[str, ...],
        scope: str,
        listing: EvidenceListing,
        include_excerpt: bool,
    ) -> tuple[str, list[SourceDTO]]:
        """Redacta el listado a partir de la evidencia encontrada."""
        selected = list(listing.chunks)
        sources = [self._to_source_dto(chunk) for chunk in selected]
        label = display_phrase(query, phrases[0]) if phrases else ""
        folded_phrases = [fold_text(phrase) for phrase in phrases if phrase]
        lines: list[str] = []
        for position, (chunk, source) in enumerate(zip(selected, sources), start=1):
            if not include_excerpt:
                lines.append(f"- {source.author} ({chunk.section.value}) [{position}]")
                continue
            flat = " ".join(chunk.content.split())
            folded = fold_text(flat)
            found = [folded.find(phrase) for phrase in folded_phrases if phrase in folded]
            start = max(0, min(found) - 80) if found else 0
            excerpt = flat[start : start + 260]
            lines.append(
                f"- {source.author} ({chunk.section.value}): {excerpt} [{position}]"
            )
        answer = (
            f"{scope}, los investigadores con evidencia de {label} son:\n"
            + "\n".join(lines)
        )
        if listing.total > len(selected):
            answer += (
                f"\n\nSe listan los {len(selected)} investigadores con mayor "
                f"evidencia de un total de {listing.total}."
            )
        return answer, sources

    def _affiliation_theme_words(
        self,
        query: str,
        analysis: QueryAnalysis,
    ) -> set[str]:
        """Términos temáticos de una consulta afiliación + tema."""
        if (
            not analysis.affiliations
            or analysis.sections
            or analysis.researcher_names
        ):
            return set()
        words = self._retrieval_service.content_words(query)
        affiliation_words = {
            fold_text(word)
            for affiliation in analysis.affiliations
            for word in affiliation.split()
            if len(word) >= 4
        }
        return {
            word
            for word in words
            if word not in affiliation_words and word not in _THEME_STOPWORDS
        }

    def _theme_chunks(
        self,
        analysis: QueryAnalysis,
        theme_words: set[str],
        fallback: list[Chunk],
    ) -> list[Chunk]:
        """Fragmentos de todos los integrantes con evidencia del tema.

        Para afiliaciones pequeñas (hasta 50 integrantes) se consulta la hoja
        completa de cada integrante; así no se depende de que el top-k global
        incluya a todos. Para afiliaciones grandes se usa la recuperación
        normal para no recorrer cientos de hojas.
        """
        if not theme_words or self._affiliation_directory is None:
            return fallback
        researchers = self._affiliation_directory.researchers_for_affiliations(
            analysis.affiliations
        )
        if not researchers or len(researchers) > AFFILIATION_THEME_MAX_MEMBERS:
            return fallback
        selected = self._retrieval_service.chunks_for_authors_with_terms(
            [researcher.name for researcher in researchers],
            theme_words,
        )
        return selected or fallback

    def _general_theme_words(
        self,
        query: str,
        analysis: QueryAnalysis,
    ) -> set[str]:
        """Términos temáticos de una consulta general sobre investigadores."""
        if (
            analysis.researcher_names
            or analysis.sections
            or analysis.affiliations
            or analysis.is_negative
            or not _RESEARCHER_LIST_RE.search(query)
        ):
            return set()
        words = self._retrieval_service.content_words(query)
        return {word for word in words if word not in _THEME_STOPWORDS}

    @staticmethod
    def _theme_phrases(query: str, theme_words: set[str]) -> set[str]:
        """Frase temática y sinónimos configurados para la búsqueda."""
        tokens = [
            fold_text(token)
            for token in re.findall(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]+", query)
        ]
        phrase = " ".join(dict.fromkeys(token for token in tokens if token in theme_words))
        phrases = {phrase} if phrase else set()
        for key, synonyms in QUERY_SYNONYMS.items():
            if key == phrase:
                phrases.update(fold_text(synonym) for synonym in synonyms)
        return {item for item in phrases if item}

    @staticmethod
    def _select_theme_chunks(
        chunks: list[Chunk],
        phrases: set[str],
    ) -> list[Chunk]:
        selected: list[Chunk] = []
        seen: set[str] = set()
        for chunk in chunks:
            content = fold_text(chunk.content)
            if not any(phrase in content for phrase in phrases):
                continue
            author = fold_text(chunk.author)
            if author in seen:
                continue
            seen.add(author)
            selected.append(chunk)
        return selected

    def _render_theme_listing(
        self,
        query: str,
        scope: str,
        theme_words: set[str],
        selected: list[Chunk],
        limit: int,
        include_excerpt: bool = True,
    ) -> tuple[str, list[SourceDTO]]:
        selected = selected[:limit]
        sources = [self._to_source_dto(chunk) for chunk in selected]
        display_words = [
            word
            for word in re.findall(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]+", query)
            if fold_text(word) in theme_words
        ]
        theme_label = " ".join(dict.fromkeys(display_words)) or ", ".join(
            sorted(theme_words)
        )
        lines = []
        for position, (chunk, source) in enumerate(zip(selected, sources), start=1):
            if not include_excerpt:
                lines.append(
                    f"- {source.author} ({chunk.section.value}) [{position}]"
                )
                continue
            flat = " ".join(chunk.content.split())
            folded = fold_text(flat)
            positions = [folded.find(word) for word in theme_words if word in folded]
            start = max(0, min(positions) - 80) if positions else 0
            excerpt = flat[start : start + 260]
            lines.append(
                f"- {source.author} ({chunk.section.value}): {excerpt} [{position}]"
            )
        answer = (
            f"{scope}, los investigadores con evidencia de {theme_label} "
            f"son:\n" + "\n".join(lines)
        )
        return answer, sources

    def _affiliation_theme_response(
        self,
        query: str,
        analysis: QueryAnalysis,
        chunks: list[Chunk],
        theme_words: set[str],
    ) -> tuple[str, list[SourceDTO]] | None:
        """Lista determinista de integrantes con evidencia del tema.

        Se usa para consultas del tipo "integrantes del grupo X que han
        trabajado en Y". Evita que el LLM omita integrantes que sí aparecen en
        los fragmentos recuperados y no consume tokens.
        """
        if not theme_words:
            return None
        selected: list[Chunk] = []
        seen: set[str] = set()
        for chunk in chunks:
            content = fold_text(chunk.content)
            if not all(word in content for word in theme_words):
                continue
            author = fold_text(chunk.author)
            if author in seen:
                continue
            seen.add(author)
            selected.append(chunk)
        if not selected:
            return None
        scope = "En " + " y ".join(analysis.affiliations)
        return self._render_theme_listing(
            query,
            scope,
            theme_words,
            selected,
            MAX_AFFILIATION_THEME_LISTED,
            include_excerpt=True,
        )

    def _general_theme_response(
        self,
        query: str,
        analysis: QueryAnalysis,
        chunks: list[Chunk],
        theme_words: set[str],
    ) -> tuple[str, list[SourceDTO]] | None:
        """Lista determinista de investigadores para una consulta temática."""
        if not theme_words:
            return None
        phrases = self._theme_phrases(query, theme_words)
        selected = self._select_theme_chunks(chunks, phrases)
        if not selected:
            return None
        return self._render_theme_listing(
            query,
            "En el corpus",
            theme_words,
            selected,
            MAX_THEME_LISTED,
            include_excerpt=False,
        )

    def _resolve_partial_name(
        self,
        query: str,
        analysis: QueryAnalysis,
    ) -> tuple[QueryAnalysis, tuple[str, list[SourceDTO]] | None]:
        """Resuelve nombres parciales antes de recuperar.

        Returns:
            El análisis (posiblemente con el autor resuelto) y, si hay varias
            coincidencias, la respuesta de desambiguación lista para devolver.
        """
        if self._name_directory is None:
            return analysis, None
        resolution = self._name_directory.resolve(query, analysis)
        if resolution is None:
            return analysis, None
        if resolution.is_ambiguous:
            return analysis, self._name_directory.build_disambiguation(
                query, resolution
            )
        return resolution.analysis, None

    def _should_short_circuit(
        self,
        query: str,
        analysis: QueryAnalysis,
        chunks: list[Chunk],
    ) -> bool:
        """Decide si se responde sin generar (HU-04-5).

        Rules:

        1. No retrieved evidence: always insufficient.
        2. Retrieved evidence with no lexical overlap with the question: an
           out-of-domain general question (e.g. "¿capital de Francia?"). It is
           rejected without spending generation tokens. Short or greeting
           questions have no distinctive terms and keep the normal path.
        3. A specific researcher question keeps generating even without lexical
           overlap: the author filter is the evidence, and the name rarely
           appears inside the researcher's own excerpts. Negative specific
           questions are still rejected to avoid inventing data.
        """
        if not chunks:
            return True
        if self._retrieval_service.covers_query(query, chunks):
            return False
        if not self._retrieval_service.has_distinctive_terms(query):
            return False
        return analysis.is_negative or not analysis.researcher_names

    @staticmethod
    def _is_refusal(answer: str) -> bool:
        """Detecta si el modelo declaró que el contexto no permite responder.

        El prompt exige la frase canónica cuando no hay relación entre contexto
        y pregunta. Se compara sin acentos ni puntuación para tolerar pequeñas
        variaciones del proveedor, y solo se acepta como rechazo si no añade
        contenido sustantivo (HU-04-5).
        """
        folded = " ".join(fold_text(answer).split()).strip(" .")
        canonical = " ".join(fold_text(INSUFFICIENT_ANSWER).split()).strip(" .")
        return folded == canonical or (
            folded.startswith(canonical) and len(folded) <= len(canonical) + 40
        )

    @staticmethod
    def _affiliation_scope(analysis: QueryAnalysis) -> str:
        """Texto de alcance para consultas filtradas por afiliación."""
        if not analysis.affiliations:
            return ""
        return "Afiliación: " + ", ".join(analysis.affiliations)

    @staticmethod
    def _affiliation_insufficient(analysis: QueryAnalysis, query: str = "") -> str:
        """Rechazo específico cuando una afiliación no tiene fragmentos."""
        scope = ", ".join(analysis.affiliations)
        phrases = best_theme_phrase(query, analysis.affiliations)
        if phrases:
            return (
                f"No se encontró evidencia de {display_phrase(query, phrases[0])} "
                f"en las hojas de vida de los integrantes de {scope}."
            )
        if analysis.sections:
            section = analysis.sections[0].value
            return (
                f"No se encontraron registros de la sección {section} para los "
                f"integrantes de {scope} en el corpus indexado."
            )
        return (
            f"No se encontraron registros indexados para los integrantes de "
            f"{scope}."
        )

    def _count_sources(
        self,
        answer: str,
        facts: str,
        analysis: QueryAnalysis,
    ) -> list[SourceDTO]:
        """Fuentes CvLAC para respuestas de conteo sin fragmentos citados.

        El total sale de la hoja completa, no del contexto; enlazar el CvLAC
        del investigador evita presentar fragmentos no citados como respaldo.
        """
        if not facts or has_citations(answer) or self._affiliation_directory is None:
            return []
        return self._affiliation_directory.sources_for_names(
            analysis.researcher_names
        )

    @staticmethod
    def _to_source_dto(chunk: Chunk) -> SourceDTO:
        return SourceDTO(
            # Some CvLAC names carry doubled spaces; normalize for display.
            author=" ".join(chunk.author.split()),
            section=chunk.section.value,
            url=chunk.url.value,
            excerpt=chunk.content,
            researcher_id=chunk.researcher_id,
            departamentos=list(chunk.departamentos),
            grupos=list(chunk.grupos),
        )
