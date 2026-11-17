"""Chat use case: orchestrates retrieval, generation and conversation (HU-04/05/07/10)."""

from collections.abc import Iterator

from ...core.constants import INSUFFICIENT_ANSWER
from ...domain.entities.chunk import Chunk
from ...domain.entities.message import Message
from ...domain.interfaces.conversation_store import IConversationStore
from ...domain.value_objects.message_role import MessageRole
from ...domain.value_objects.query_analysis import QueryAnalysis
from ...domain.value_objects.token_usage import TokenUsage
from ..dto.chat import ChatRequest, ChatResponse, ChatStreamEvent, SourceDTO
from ..services.generation_service import GenerationService
from ..services.retrieval_service import RetrievalService


class ChatUseCase:
    """Orquesta la recuperación y la generación con citación de fuentes."""

    def __init__(
        self,
        retrieval_service: RetrievalService,
        generation_service: GenerationService,
        conversation_store: IConversationStore,
    ) -> None:
        self._retrieval_service = retrieval_service
        self._generation_service = generation_service
        self._conversation_store = conversation_store

    def execute(self, request: ChatRequest) -> ChatResponse:
        session_id = request.session_id or "default"
        history = self._conversation_store.get(session_id).messages

        analysis = self._retrieval_service.analyze(request.message)
        chunks = self._retrieval_service.retrieve(request.message)
        short_circuit = self._should_short_circuit(
            request.message, analysis, chunks
        )
        if short_circuit:
            answer = INSUFFICIENT_ANSWER
            usage = TokenUsage()
        else:
            answer = self._generation_service.generate(request.message, chunks, history)
            usage = self._generation_service.usage()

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
                if short_circuit
                else [self._to_source_dto(chunk) for chunk in chunks]
            ),
            usage=usage,
            sufficient=not short_circuit,
        )

    def execute_stream(self, request: ChatRequest) -> Iterator[ChatStreamEvent]:
        """Ejecuta el chat emitiendo la respuesta de forma incremental (streaming).

        Yields:
            Eventos `token` con cada porción, y al final `sources` y `done`.
        """
        session_id = request.session_id or "default"
        history = self._conversation_store.get(session_id).messages

        analysis = self._retrieval_service.analyze(request.message)
        chunks = self._retrieval_service.retrieve(request.message)

        short_circuit = self._should_short_circuit(
            request.message, analysis, chunks
        )
        if short_circuit:
            answer = INSUFFICIENT_ANSWER
            self._conversation_store.add_message(
                session_id, Message(role=MessageRole.USER, content=request.message)
            )
            self._conversation_store.add_message(
                session_id, Message(role=MessageRole.ASSISTANT, content=answer)
            )
            yield ChatStreamEvent(type="token", content=answer)
            yield ChatStreamEvent(type="sources", sources=[])
            yield ChatStreamEvent(type="done", usage=TokenUsage(), sufficient=False)
            return

        sources = [self._to_source_dto(chunk) for chunk in chunks]

        parts: list[str] = []
        for delta in self._generation_service.generate_stream(
            request.message, chunks, history
        ):
            parts.append(delta)
            yield ChatStreamEvent(type="token", content=delta)

        answer = "".join(parts)
        self._conversation_store.add_message(
            session_id, Message(role=MessageRole.USER, content=request.message)
        )
        self._conversation_store.add_message(
            session_id, Message(role=MessageRole.ASSISTANT, content=answer)
        )

        yield ChatStreamEvent(type="sources", sources=sources)
        yield ChatStreamEvent(
            type="done",
            usage=self._generation_service.usage(),
            sufficient=True,
        )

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
    def _to_source_dto(chunk: Chunk) -> SourceDTO:
        return SourceDTO(
            author=chunk.author,
            section=chunk.section.value,
            url=chunk.url.value,
            excerpt=chunk.content,
            researcher_id=chunk.researcher_id,
            departamentos=list(chunk.departamentos),
            grupos=list(chunk.grupos),
        )
