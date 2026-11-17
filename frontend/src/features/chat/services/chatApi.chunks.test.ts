import { describe, expect, it, vi, afterEach } from "vitest";
import { streamChat } from "./chatApi";

function frame(payload: unknown): string {
  return `data: ${JSON.stringify(payload)}\n\n`;
}

function buildBody(tokens: string[]): string {
  const parts = tokens.map((content) => frame({ type: "token", content, sources: null, usage: null }));
  parts.push(frame({ type: "sources", content: null, sources: [], usage: null }));
  parts.push(frame({ type: "done", content: null, sources: null, usage: null }));
  return parts.join("");
}

function streamInChunks(text: string, size: number): ReadableStream<Uint8Array> {
  const bytes = new TextEncoder().encode(text);
  return new ReadableStream({
    start(controller) {
      for (let index = 0; index < bytes.length; index += size) {
        controller.enqueue(bytes.slice(index, index + size));
      }
      controller.close();
    },
  });
}

function mockFetch(stream: ReadableStream<Uint8Array>) {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(stream, { status: 200 })));
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("streamChat chunk boundaries", () => {
  const tokens = Array.from({ length: 60 }, (_, index) => `palabra${index} `);
  const expected = tokens.join("");

  for (const size of [1, 2, 3, 5, 7, 13, 64, 333, 1400]) {
    it(`keeps every token with ${size}-byte chunks`, async () => {
      mockFetch(streamInChunks(buildBody(tokens), size));
      let text = "";
      await streamChat({ message: "pregunta" }, (event) => {
        if (event.type === "token" && event.content) {
          text += event.content;
        }
      });
      expect(text).toBe(expected);
    });
  }

  it("keeps every token when frames use CRLF", async () => {
    const body = buildBody(tokens).replace(/\n\n/g, "\r\n\r\n");
    mockFetch(streamInChunks(body, 3));
    let text = "";
    await streamChat({ message: "pregunta" }, (event) => {
      if (event.type === "token" && event.content) {
        text += event.content;
      }
    });
    expect(text).toBe(expected);
  });
});
