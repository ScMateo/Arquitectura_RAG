import { useCallback, useEffect, useRef, useState } from "react";
import type { ChatMessage, Conversation, Source, TokenUsage } from "../../../types/chat";
import { citedSources, createId, truncate } from "../../../utils/format";
import { ChatApiError, sendChat, streamChat } from "../services/chatApi";

export type ChatNotice = (message: string, tone?: "info" | "error") => void;

export type UseChatOptions = {
  initialConversation: Conversation | null;
  onPersist: (conversation: Conversation) => void;
  onNotice: ChatNotice;
};

export type UseChatResult = {
  sessionId: string;
  messages: ChatMessage[];
  sources: Source[];
  busy: boolean;
  draft: string;
  setDraft: (value: string) => void;
  send: (text?: string) => Promise<void>;
  stop: () => void;
  retry: () => Promise<void>;
  reset: () => void;
};

function isAbort(error: unknown): boolean {
  return error instanceof DOMException && error.name === "AbortError";
}

function messageFrom(error: unknown): string {
  if (error instanceof ChatApiError) {
    if (error.status === 429 && /estado 429/.test(error.message)) {
      return "Se alcanzó el límite de consultas del proveedor. Espera un momento e inténtalo de nuevo.";
    }
    return error.message;
  }
  return "No fue posible obtener la respuesta. Inténtalo de nuevo.";
}

/**
 * Owns the streaming conversation state for one session.
 *
 * Falls back to the JSON endpoint only when the stream fails before emitting
 * any token, which avoids duplicating a partially rendered answer.
 *
 * Args:
 *   initialConversation: Stored conversation to restore, if any.
 *   onPersist: Stores a snapshot after each meaningful change.
 *   onNotice: Surfaces non-blocking errors to the shell.
 */
export function useChat({
  initialConversation,
  onPersist,
  onNotice,
}: UseChatOptions): UseChatResult {
  const [sessionId, setSessionId] = useState(
    () => initialConversation?.sessionId ?? createId(),
  );
  const [messages, setMessages] = useState<ChatMessage[]>(
    () => initialConversation?.messages ?? [],
  );
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);

  const sessionIdRef = useRef(sessionId);
  const messagesRef = useRef(messages);
  const abortRef = useRef<AbortController | null>(null);
  const busyRef = useRef(false);
  const lastQuestionRef = useRef<string | null>(null);

  useEffect(() => {
    sessionIdRef.current = sessionId;
  }, [sessionId]);

  // `messagesRef` is the single source of truth while streaming: it is written
  // together with every `setMessages` call. Mirroring state into it from an
  // effect would roll it back to an older commit and drop streamed tokens.

  useEffect(() => {
    if (!initialConversation || initialConversation.sessionId === sessionIdRef.current) {
      return;
    }
    abortRef.current?.abort();
    abortRef.current = null;
    busyRef.current = false;
    setBusy(false);
    sessionIdRef.current = initialConversation.sessionId;
    setSessionId(initialConversation.sessionId);
    messagesRef.current = initialConversation.messages;
    setMessages(initialConversation.messages);
    setDraft("");
  }, [initialConversation]);

  const applyAssistant = useCallback(
    (id: string, updater: (message: ChatMessage) => ChatMessage) => {
      const next = messagesRef.current.map((message) =>
        message.id === id ? updater(message) : message,
      );
      messagesRef.current = next;
      setMessages(next);
    },
    [],
  );

  const persist = useCallback(
    (sid: string, msgs: ChatMessage[]) => {
      const firstQuestion = msgs.find((message) => message.role === "user");
      onPersist({
        sessionId: sid,
        title: firstQuestion ? truncate(firstQuestion.content, 90) : "Nueva consulta",
        updatedAt: new Date().toISOString(),
        messages: msgs,
      });
    },
    [onPersist],
  );

  const execute = useCallback(
    async (question: string, sid: string, assistantId: string) => {
      const controller = new AbortController();
      abortRef.current = controller;
      busyRef.current = true;
      setBusy(true);
      lastQuestionRef.current = question;
      const startedAt = Date.now();
      let received = 0;

      try {
        await streamChat(
          { message: question, session_id: sid },
          (event) => {
            if (event.type === "token" && event.content) {
              const chunk = event.content;
              received += chunk.length;
              applyAssistant(assistantId, (message) => ({
                ...message,
                content: message.content + chunk,
              }));
            } else if (event.type === "sources") {
              const sources = event.sources ?? [];
              applyAssistant(assistantId, (message) => ({ ...message, sources }));
            } else if (event.type === "done") {
              const usage: TokenUsage | null = event.usage ?? null;
              const sufficient = event.sufficient ?? undefined;
              applyAssistant(assistantId, (message) => ({
                ...message,
                // The backend aligns citations once the full answer is known;
                // replace the streamed text so `[n]` maps to `sources[n - 1]`.
                content: event.content ?? message.content,
                status: "complete",
                usage,
                sufficient,
                latencyMs: Date.now() - startedAt,
              }));
            }
          },
          controller.signal,
        );
        applyAssistant(assistantId, (message) =>
          message.status === "streaming" ? { ...message, status: "complete" } : message,
        );
      } catch (error) {
        if (isAbort(error)) {
          applyAssistant(assistantId, (message) => ({ ...message, status: "stopped" }));
        } else if (received === 0) {
          try {
            const response = await sendChat(
              { message: question, session_id: sid },
              controller.signal,
            );
            applyAssistant(assistantId, (message) => ({
              ...message,
              content: response.answer,
              sources: response.sources,
              usage: response.usage ?? null,
              sufficient: response.sufficient,
              latencyMs: Date.now() - startedAt,
              status: "complete",
            }));
          } catch (fallbackError) {
            if (isAbort(fallbackError)) {
              applyAssistant(assistantId, (message) => ({ ...message, status: "stopped" }));
            } else {
              applyAssistant(assistantId, (message) => ({ ...message, status: "error" }));
              onNotice(messageFrom(fallbackError), "error");
            }
          }
        } else {
          applyAssistant(assistantId, (message) => ({ ...message, status: "error" }));
          onNotice("La respuesta se interrumpió. Puedes intentarlo de nuevo.", "error");
        }
      } finally {
        if (abortRef.current === controller) {
          abortRef.current = null;
        }
        busyRef.current = false;
        setBusy(false);
        persist(sid, messagesRef.current);
      }
    },
    [applyAssistant, onNotice, persist],
  );

  const send = useCallback(
    async (text?: string) => {
      const question = (text ?? draft).trim();
      if (!question || busyRef.current) {
        return;
      }
      const sid = sessionIdRef.current || createId();
      if (!sessionIdRef.current) {
        sessionIdRef.current = sid;
        setSessionId(sid);
      }
      const now = new Date().toISOString();
      const userMessage: ChatMessage = {
        id: createId(),
        role: "user",
        content: question,
        sources: [],
        status: "complete",
        createdAt: now,
      };
      const assistantMessage: ChatMessage = {
        id: createId(),
        role: "assistant",
        content: "",
        sources: [],
        status: "streaming",
        createdAt: now,
      };
      const next = [...messagesRef.current, userMessage, assistantMessage];
      messagesRef.current = next;
      setMessages(next);
      setDraft("");
      persist(sid, next);
      await execute(question, sid, assistantMessage.id);
    },
    [draft, execute, persist],
  );

  const stop = useCallback(() => {
    abortRef.current?.abort();
  }, []);

  const retry = useCallback(async () => {
    const question = lastQuestionRef.current;
    const lastAssistant = [...messagesRef.current]
      .reverse()
      .find((message) => message.role === "assistant");
    if (!question || !lastAssistant || busyRef.current) {
      return;
    }
    applyAssistant(lastAssistant.id, (message) => ({
      ...message,
      content: "",
      sources: [],
      usage: null,
      sufficient: undefined,
      latencyMs: undefined,
      status: "streaming",
    }));
    await execute(question, sessionIdRef.current, lastAssistant.id);
  }, [applyAssistant, execute]);

  const reset = useCallback(() => {
    abortRef.current?.abort();
    abortRef.current = null;
    busyRef.current = false;
    const sid = createId();
    sessionIdRef.current = sid;
    setSessionId(sid);
    messagesRef.current = [];
    setMessages([]);
    setDraft("");
    setBusy(false);
    lastQuestionRef.current = null;
  }, []);

  const latestAssistant = [...messages].reverse().find((message) => message.role === "assistant");

  return {
    sessionId,
    messages,
    sources: latestAssistant ? citedSources(latestAssistant) : [],
    busy,
    draft,
    setDraft,
    send,
    stop,
    retry,
    reset,
  };
}
