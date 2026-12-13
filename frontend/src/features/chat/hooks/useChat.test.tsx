import { act, renderHook, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { ChatMessage, Conversation, Source } from "../../../types/chat";
import { ChatApiError, sendChat, streamChat } from "../services/chatApi";
import { useChat } from "./useChat";

vi.mock("../services/chatApi", async () => {
  const actual = await vi.importActual<typeof import("../services/chatApi")>(
    "../services/chatApi",
  );
  return { ...actual, streamChat: vi.fn(), sendChat: vi.fn() };
});

const streamChatMock = vi.mocked(streamChat);
const sendChatMock = vi.mocked(sendChat);

const source: Source = {
  author: "Ana Pérez",
  section: "Artículos",
  url: "https://example.com/ana",
  excerpt: "Texto",
};

function renderChat(initialConversation: Conversation | null = null) {
  const onPersist = vi.fn();
  const onNotice = vi.fn();
  const view = renderHook(() =>
    useChat({ initialConversation, onPersist, onNotice }),
  );
  return { ...view, onPersist, onNotice };
}

beforeEach(() => {
  streamChatMock.mockReset();
  sendChatMock.mockReset();
});

describe("useChat", () => {
  it("streams tokens and completes the answer", async () => {
    streamChatMock.mockImplementation(async (_request, onEvent) => {
      onEvent({ type: "token", content: "Hola " });
      onEvent({ type: "token", content: "mundo" });
      onEvent({ type: "sources", sources: [source] });
      onEvent({ type: "done", usage: { prompt_tokens: 4, completion_tokens: 2 } });
    });

    const { result, onPersist } = renderChat();
    await act(async () => {
      await result.current.send("Pregunta");
    });

    expect(result.current.busy).toBe(false);
    expect(result.current.messages).toHaveLength(2);
    expect(result.current.messages[1].content).toBe("Hola mundo");
    expect(result.current.messages[1].status).toBe("complete");
    expect(result.current.messages[1].usage?.completion_tokens).toBe(2);
    expect(result.current.sources).toEqual([source]);
    expect(onPersist).toHaveBeenCalled();
  });

  it("replaces the streamed text with the aligned answer from done", async () => {
    streamChatMock.mockImplementation(async (_request, onEvent) => {
      onEvent({ type: "token", content: "El segundo dato 【2】." });
      onEvent({ type: "sources", sources: [source] });
      onEvent({ type: "done", content: "El segundo dato [1].", usage: null });
    });

    const { result } = renderChat();
    await act(async () => {
      await result.current.send("Pregunta");
    });

    expect(result.current.messages[1].content).toBe("El segundo dato [1].");
  });

  it("uses the draft and clears it after sending", async () => {
    streamChatMock.mockResolvedValue(undefined);
    const { result } = renderChat();

    act(() => result.current.setDraft("  Pregunta con espacios  "));
    await act(async () => {
      await result.current.send();
    });

    expect(result.current.messages[0].content).toBe("Pregunta con espacios");
    expect(result.current.draft).toBe("");
  });

  it("falls back to the JSON endpoint when the stream fails before tokens", async () => {
    streamChatMock.mockRejectedValue(new ChatApiError("stream no disponible"));
    sendChatMock.mockResolvedValue({
      answer: "Respuesta de respaldo",
      sources: [source],
      usage: null,
      sufficient: true,
    });

    const { result } = renderChat();
    await act(async () => {
      await result.current.send("Pregunta");
    });

    expect(sendChatMock).toHaveBeenCalledTimes(1);
    expect(result.current.messages[1].content).toBe("Respuesta de respaldo");
    expect(result.current.messages[1].status).toBe("complete");
    expect(result.current.messages[1].sufficient).toBe(true);
    expect(result.current.sources).toEqual([source]);
  });

  it("marks the answer as failed and notifies when both paths fail", async () => {
    streamChatMock.mockRejectedValue(new ChatApiError("stream caído"));
    sendChatMock.mockRejectedValue(new ChatApiError("servicio caído"));

    const { result, onNotice } = renderChat();
    await act(async () => {
      await result.current.send("Pregunta");
    });

    expect(result.current.messages[1].status).toBe("error");
    expect(onNotice).toHaveBeenCalledWith("servicio caído", "error");
  });

  it("explains the provider quota error when the status is 429", async () => {
    streamChatMock.mockRejectedValue(
      new ChatApiError("El servicio respondió con estado 429.", 429),
    );
    sendChatMock.mockRejectedValue(
      new ChatApiError("El servicio respondió con estado 429.", 429),
    );

    const { result, onNotice } = renderChat();
    await act(async () => {
      await result.current.send("Pregunta");
    });

    expect(result.current.messages[1].status).toBe("error");
    expect(onNotice).toHaveBeenCalledWith(
      "Se alcanzó el límite de consultas del proveedor. Espera un momento e inténtalo de nuevo.",
      "error",
    );
  });

  it("surfaces the daily quota detail from the backend", async () => {
    const detail =
      "Se agotó el límite diario del proveedor del modelo. Podrás volver a consultar cuando la cuota se renueve.";
    streamChatMock.mockRejectedValue(new ChatApiError(detail, 429));
    sendChatMock.mockRejectedValue(new ChatApiError(detail, 429));

    const { result, onNotice } = renderChat();
    await act(async () => {
      await result.current.send("Pregunta");
    });

    expect(result.current.messages[1].status).toBe("error");
    expect(onNotice).toHaveBeenCalledWith(detail, "error");
  });

  it("does not report sources when the stream reports insufficiency", async () => {
    streamChatMock.mockImplementation(async (_request, onEvent) => {
      onEvent({ type: "token", content: "No hay información suficiente en las hojas de vida para responder." });
      onEvent({ type: "sources", sources: [source] });
      onEvent({ type: "done", usage: null, sufficient: false });
    });

    const { result } = renderChat();
    await act(async () => {
      await result.current.send("¿Cuál es la capital de Francia?");
    });

    expect(result.current.messages[1].sufficient).toBe(false);
    expect(result.current.messages[1].sources).toEqual([source]);
    expect(result.current.sources).toEqual([]);
  });

  it("marks the answer as sufficient when the stream says so", async () => {
    streamChatMock.mockImplementation(async (_request, onEvent) => {
      onEvent({ type: "token", content: "Respuesta fundamentada" });
      onEvent({ type: "sources", sources: [source] });
      onEvent({ type: "done", usage: null, sufficient: true });
    });

    const { result } = renderChat();
    await act(async () => {
      await result.current.send("¿Quién investiga sobre agua?");
    });

    expect(result.current.messages[1].sufficient).toBe(true);
    expect(result.current.sources).toEqual([source]);
  });

  it("marks a stopped answer when the user aborts", async () => {
    streamChatMock.mockImplementation(
      (_request, _onEvent, signal) =>
        new Promise<void>((_resolve, reject) => {
          signal?.addEventListener("abort", () => reject(new DOMException("Aborted", "AbortError")));
        }),
    );

    const { result } = renderChat();
    let pending: Promise<void> = Promise.resolve();
    act(() => {
      pending = result.current.send("Pregunta");
    });
    await waitFor(() => expect(result.current.busy).toBe(true));

    await act(async () => {
      result.current.stop();
      await pending;
    });

    expect(result.current.messages[1].status).toBe("stopped");
    expect(result.current.busy).toBe(false);
  });

  it("resets the session and clears messages", async () => {
    streamChatMock.mockResolvedValue(undefined);
    const { result } = renderChat();

    await act(async () => {
      await result.current.send("Pregunta");
    });
    const previousSession = result.current.sessionId;

    act(() => result.current.reset());

    expect(result.current.messages).toHaveLength(0);
    expect(result.current.sessionId).not.toBe(previousSession);
    expect(result.current.busy).toBe(false);
  });

  it("restores a stored conversation when it changes", () => {
    const storedMessage: ChatMessage = {
      id: "m1",
      role: "user",
      content: "Pregunta guardada",
      sources: [],
      status: "complete",
      createdAt: new Date().toISOString(),
    };
    const conversation: Conversation = {
      sessionId: "session-a",
      title: "Pregunta guardada",
      updatedAt: new Date().toISOString(),
      messages: [storedMessage],
    };

    const { result, rerender } = renderHook(
      ({ stored }: { stored: Conversation | null }) =>
        useChat({
          initialConversation: stored,
          onPersist: vi.fn(),
          onNotice: vi.fn(),
        }),
      { initialProps: { stored: null as Conversation | null } },
    );

    expect(result.current.messages).toHaveLength(0);

    rerender({ stored: conversation });

    expect(result.current.sessionId).toBe("session-a");
    expect(result.current.messages).toEqual([storedMessage]);
  });
});
