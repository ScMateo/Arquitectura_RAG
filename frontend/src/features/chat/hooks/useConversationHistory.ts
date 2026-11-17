import { useCallback, useEffect, useMemo, useState } from "react";
import type { Conversation } from "../../../types/chat";
import { MAX_RECENT_CONVERSATIONS, STORAGE_KEY } from "../../../utils/constants";

function isConversation(value: unknown): value is Conversation {
  if (!value || typeof value !== "object") {
    return false;
  }
  const candidate = value as Partial<Conversation>;
  return (
    typeof candidate.sessionId === "string" &&
    typeof candidate.title === "string" &&
    typeof candidate.updatedAt === "string" &&
    Array.isArray(candidate.messages)
  );
}

function loadConversations(): Conversation[] {
  if (typeof window === "undefined") {
    return [];
  }
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    if (!raw) {
      return [];
    }
    const parsed = JSON.parse(raw) as unknown;
    if (!Array.isArray(parsed)) {
      return [];
    }
    return parsed.filter(isConversation).slice(0, MAX_RECENT_CONVERSATIONS);
  } catch {
    return [];
  }
}

export type ConversationHistory = {
  conversations: Conversation[];
  activeId: string | null;
  active: Conversation | null;
  upsert: (conversation: Conversation) => void;
  select: (sessionId: string) => void;
  startNew: () => void;
};

/**
 * Persists the last conversations in localStorage and tracks the active one.
 *
 * The backend keeps its own in-memory history per session_id, so restoring a
 * stored conversation only replays the local transcript.
 */
export function useConversationHistory(): ConversationHistory {
  const [conversations, setConversations] = useState<Conversation[]>(loadConversations);
  const [activeId, setActiveId] = useState<string | null>(null);

  useEffect(() => {
    try {
      window.localStorage.setItem(STORAGE_KEY, JSON.stringify(conversations));
    } catch {
      // Storage can be full or disabled; the app still works in memory.
    }
  }, [conversations]);

  const upsert = useCallback((conversation: Conversation) => {
    setConversations((previous) => {
      const rest = previous.filter((item) => item.sessionId !== conversation.sessionId);
      return [conversation, ...rest].slice(0, MAX_RECENT_CONVERSATIONS);
    });
    setActiveId(conversation.sessionId);
  }, []);

  const select = useCallback((sessionId: string) => {
    setActiveId(sessionId);
  }, []);

  const startNew = useCallback(() => {
    setActiveId(null);
  }, []);

  const active = useMemo(
    () => conversations.find((item) => item.sessionId === activeId) ?? null,
    [conversations, activeId],
  );

  return { conversations, activeId, active, upsert, select, startNew };
}
