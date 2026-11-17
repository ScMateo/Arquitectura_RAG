import { act, renderHook } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { streamChat } from "../services/chatApi";
import { useChat } from "./useChat";

vi.mock("../services/chatApi", async () => {
  const actual = await vi.importActual<typeof import("../services/chatApi")>(
    "../services/chatApi",
  );
  return { ...actual, streamChat: vi.fn(), sendChat: vi.fn() };
});

describe("useChat streaming volume", () => {
  it("keeps every token when the stream emits many chunks in one tick", async () => {
    const words = Array.from({ length: 265 }, (_, index) => `w${index} `);
    vi.mocked(streamChat).mockImplementation(async (_request, onEvent) => {
      for (const word of words) {
        onEvent({ type: "token", content: word });
      }
      onEvent({ type: "done", usage: null });
    });

    const { result } = renderHook(() =>
      useChat({ initialConversation: null, onPersist: vi.fn(), onNotice: vi.fn() }),
    );

    await act(async () => {
      await result.current.send("Pregunta");
    });

    expect(result.current.messages[1].content).toBe(words.join(""));
  });
});
