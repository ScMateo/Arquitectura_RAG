import { afterEach, describe, expect, it, vi } from "vitest";
import type { StreamEvent } from "../../../types/chat";
import { ChatApiError, sendChat, streamChat } from "./chatApi";

function streamOf(chunks: string[]): ReadableStream<Uint8Array> {
  const encoder = new TextEncoder();
  return new ReadableStream({
    start(controller) {
      chunks.forEach((chunk) => controller.enqueue(encoder.encode(chunk)));
      controller.close();
    },
  });
}

function mockFetch(response: Response) {
  const fetchMock = vi.fn().mockResolvedValue(response);
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("streamChat", () => {
  it("parses token, sources and done events", async () => {
    mockFetch(
      new Response(
        streamOf([
          'data: {"type":"token","content":"Hola"}\n\n',
          'data: {"type":"token","content":" mundo"}\n\n',
          'data: {"type":"sources","sources":[]}\n\n',
          'data: {"type":"done","usage":{"prompt_tokens":3,"completion_tokens":2}}\n\n',
        ]),
        { status: 200 },
      ),
    );

    const events: StreamEvent[] = [];
    await streamChat({ message: "pregunta", session_id: "s1" }, (event) => events.push(event));

    expect(events.map((event) => event.type)).toEqual(["token", "token", "sources", "done"]);
    expect(events[0]).toEqual({ type: "token", content: "Hola" });
    expect(events[3]).toEqual({
      type: "done",
      usage: { prompt_tokens: 3, completion_tokens: 2 },
    });
  });

  it("buffers events split across network chunks", async () => {
    mockFetch(
      new Response(
        streamOf(['data: {"type":"to', 'ken","content":"Hola"}\n\n', "data: [DONE]\n\n"]),
        { status: 200 },
      ),
    );

    const events: StreamEvent[] = [];
    await streamChat({ message: "pregunta" }, (event) => events.push(event));

    expect(events).toEqual([{ type: "token", content: "Hola" }]);
  });

  it("accepts CRLF frames and ignores malformed payloads", async () => {
    mockFetch(
      new Response(
        streamOf([
          "data: not-json\r\n\r\n",
          'data: {"type":"token","content":"ok"}\r\n\r\n',
        ]),
        { status: 200 },
      ),
    );

    const events: StreamEvent[] = [];
    await streamChat({ message: "pregunta" }, (event) => events.push(event));

    expect(events).toEqual([{ type: "token", content: "ok" }]);
  });

  it("sends the JSON contract and SSE accept header", async () => {
    const fetchMock = mockFetch(new Response(streamOf([]), { status: 200 }));
    await streamChat({ message: "pregunta", session_id: "s1" }, () => undefined);

    expect(fetchMock).toHaveBeenCalledWith(
      "/api/chat/stream",
      expect.objectContaining({
        method: "POST",
        body: JSON.stringify({ message: "pregunta", session_id: "s1" }),
        headers: expect.objectContaining({ Accept: "text/event-stream" }),
      }),
    );
  });

  it("throws when the response has no body", async () => {
    mockFetch(new Response(null, { status: 200 }));
    await expect(streamChat({ message: "pregunta" }, () => undefined)).rejects.toBeInstanceOf(
      ChatApiError,
    );
  });
});

describe("sendChat", () => {
  it("returns the parsed JSON answer", async () => {
    mockFetch(
      new Response(
        JSON.stringify({
          answer: "Respuesta",
          sources: [],
          usage: { prompt_tokens: 1, completion_tokens: 2 },
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      ),
    );

    const response = await sendChat({ message: "pregunta", session_id: "s1" });
    expect(response.answer).toBe("Respuesta");
    expect(response.usage?.completion_tokens).toBe(2);
  });

  it("surfaces the HTTP status", async () => {
    mockFetch(new Response("fallo", { status: 503 }));
    await expect(sendChat({ message: "pregunta" })).rejects.toMatchObject({
      name: "ChatApiError",
      status: 503,
    });
  });

  it("uses the backend detail for error responses", async () => {
    mockFetch(
      new Response(
        JSON.stringify({
          detail: "Se agotó el límite diario del proveedor del modelo.",
        }),
        { status: 429, headers: { "Content-Type": "application/json" } },
      ),
    );

    await expect(sendChat({ message: "pregunta" })).rejects.toMatchObject({
      name: "ChatApiError",
      status: 429,
      message: "Se agotó el límite diario del proveedor del modelo.",
    });
  });

  it("wraps network failures", async () => {
    const fetchMock = vi.fn().mockRejectedValue(new TypeError("network"));
    vi.stubGlobal("fetch", fetchMock);

    await expect(sendChat({ message: "pregunta" })).rejects.toBeInstanceOf(ChatApiError);
  });
});
