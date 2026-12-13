"""In-memory conversation store (implements IConversationStore).

Keeps session-scoped context with a bounded window (HU-07) and a bounded number
of sessions. The session cap prevents an authenticated or anonymous client from
growing the process memory without limit by sending new session identifiers.
"""

import threading
from collections import OrderedDict

from ...domain.entities.conversation import Conversation
from ...domain.entities.message import Message


class InMemoryConversationStore:
    """Almacena las conversaciones por sesión en memoria.

    Attributes:
        max_history: Mensajes conservados por sesión.
        max_sessions: Sesiones simultáneas; al superarlo se descarta la menos
            usada recientemente.
    """

    def __init__(self, max_history: int = 10, max_sessions: int = 500) -> None:
        if max_sessions < 1:
            raise ValueError(f"max_sessions must be positive: {max_sessions!r}")
        self._conversations: OrderedDict[str, Conversation] = OrderedDict()
        self._max_history = max_history
        self._max_sessions = max_sessions
        self._lock = threading.RLock()

    def get(self, session_id: str) -> Conversation:
        with self._lock:
            conversation = self._conversations.get(session_id)
            if conversation is None:
                if len(self._conversations) >= self._max_sessions:
                    self._conversations.popitem(last=False)
                conversation = Conversation(session_id=session_id)
                self._conversations[session_id] = conversation
            else:
                self._conversations.move_to_end(session_id)
            return conversation

    def add_message(self, session_id: str, message: Message) -> None:
        with self._lock:
            conversation = self.get(session_id)
            conversation.messages.append(message)
            if len(conversation.messages) > self._max_history:
                conversation.messages = conversation.messages[-self._max_history :]

    def clear(self, session_id: str) -> None:
        with self._lock:
            self._conversations.pop(session_id, None)
