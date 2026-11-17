import { act, renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it } from "vitest";
import type { Conversation } from "../../../types/chat";
import { MAX_RECENT_CONVERSATIONS, STORAGE_KEY } from "../../../utils/constants";
import { useConversationHistory } from "./useConversationHistory";

function conversation(id: string, title = `Consulta ${id}`): Conversation {
  return {
    sessionId: id,
    title,
    updatedAt: new Date().toISOString(),
    messages: [],
  };
}

beforeEach(() => {
  window.localStorage.clear();
});

describe("useConversationHistory", () => {
  it("starts empty when there is no stored data", () => {
    const { result } = renderHook(() => useConversationHistory());
    expect(result.current.conversations).toEqual([]);
    expect(result.current.active).toBeNull();
  });

  it("adds a conversation, marks it active and persists it", () => {
    const { result } = renderHook(() => useConversationHistory());

    act(() => result.current.upsert(conversation("a")));

    expect(result.current.activeId).toBe("a");
    expect(result.current.active?.title).toBe("Consulta a");
    expect(window.localStorage.getItem(STORAGE_KEY)).toContain("Consulta a");
  });

  it("moves an existing conversation to the front without duplicating it", () => {
    const { result } = renderHook(() => useConversationHistory());

    act(() => {
      result.current.upsert(conversation("a"));
      result.current.upsert(conversation("b"));
      result.current.upsert(conversation("a", "Actualizada"));
    });

    expect(result.current.conversations).toHaveLength(2);
    expect(result.current.conversations[0].title).toBe("Actualizada");
  });

  it("selects a stored conversation", () => {
    const { result } = renderHook(() => useConversationHistory());

    act(() => result.current.upsert(conversation("a")));
    act(() => result.current.select("a"));

    expect(result.current.activeId).toBe("a");
    expect(result.current.active?.sessionId).toBe("a");
  });

  it("clears the active selection when starting a new conversation", () => {
    const { result } = renderHook(() => useConversationHistory());

    act(() => result.current.upsert(conversation("a")));
    act(() => result.current.startNew());

    expect(result.current.activeId).toBeNull();
    expect(result.current.conversations).toHaveLength(1);
  });

  it("restores stored conversations on mount", () => {
    window.localStorage.setItem(STORAGE_KEY, JSON.stringify([conversation("a")]));

    const { result } = renderHook(() => useConversationHistory());

    expect(result.current.conversations).toHaveLength(1);
    expect(result.current.conversations[0].sessionId).toBe("a");
  });

  it("ignores invalid stored data", () => {
    window.localStorage.setItem(STORAGE_KEY, "{no-json");

    const { result } = renderHook(() => useConversationHistory());

    expect(result.current.conversations).toEqual([]);
  });

  it("limits the stored history", () => {
    const { result } = renderHook(() => useConversationHistory());

    act(() => {
      for (let index = 0; index < MAX_RECENT_CONVERSATIONS + 3; index += 1) {
        result.current.upsert(conversation(`s${index}`));
      }
    });

    expect(result.current.conversations).toHaveLength(MAX_RECENT_CONVERSATIONS);
  });
});
