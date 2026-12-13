import type { ChatRequest, ChatResponse, StreamEvent } from "../../../types/chat";

const BASE_URL = (import.meta.env.VITE_API_BASE_URL ?? "").replace(/\/+$/, "");

/** Error raised when the chat service cannot complete a request. */
export class ChatApiError extends Error {
  readonly status?: number;

  constructor(message: string, status?: number) {
    super(message);
    this.name = "ChatApiError";
    this.status = status;
  }
}

async function post(
  path: string,
  request: ChatRequest,
  signal?: AbortSignal,
): Promise<Response> {
  let response: Response;
  try {
    response = await fetch(`${BASE_URL}${path}`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Accept: "text/event-stream",
      },
      body: JSON.stringify(request),
      signal,
    });
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") {
      throw error;
    }
    throw new ChatApiError("No fue posible contactar el servicio de consulta.");
  }

  if (!response.ok) {
    let detail = `El servicio respondió con estado ${response.status}.`;
    try {
      const body = (await response.json()) as { detail?: unknown };
      if (typeof body.detail === "string" && body.detail.trim()) {
        detail = body.detail;
      }
    } catch {
      // Non-JSON error (for example an nginx page): keep the status message.
    }
    throw new ChatApiError(detail, response.status);
  }
  return response;
}

/**
 * Sends a question and waits for the complete JSON answer.
 *
 * Args:
 *   request: Message and session identifier.
 *   signal: Optional abort signal.
 *
 * Returns:
 *   The backend ChatResponse payload.
 */
export async function sendChat(
  request: ChatRequest,
  signal?: AbortSignal,
): Promise<ChatResponse> {
  const response = await post("/api/chat", request, signal);
  return (await response.json()) as ChatResponse;
}

function parseBlock(block: string, onEvent: (event: StreamEvent) => void): void {
  const payload = block
    .split("\n")
    .filter((line) => line.startsWith("data:"))
    .map((line) => line.slice(5).trimStart())
    .join("\n");

  if (!payload || payload === "[DONE]") {
    return;
  }

  try {
    const event = JSON.parse(payload) as StreamEvent;
    if (event && typeof event.type === "string") {
      onEvent(event);
    }
  } catch {
    // A malformed frame is ignored so one bad event cannot kill the stream.
  }
}

/**
 * Streams an answer over Server-Sent Events.
 *
 * Frames are buffered until a blank line arrives because a network chunk may
 * split a JSON payload in half.
 *
 * Args:
 *   request: Message and session identifier.
 *   onEvent: Callback invoked for every parsed SSE event.
 *   signal: Optional abort signal.
 */
export async function streamChat(
  request: ChatRequest,
  onEvent: (event: StreamEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  const response = await post("/api/chat/stream", request, signal);
  if (!response.body) {
    throw new ChatApiError("El servicio no devolvió un flujo de respuesta.");
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  const consume = (flush: boolean) => {
    buffer = buffer.replace(/\r\n/g, "\n");
    const blocks = buffer.split("\n\n");
    buffer = flush ? "" : (blocks.pop() ?? "");
    for (const block of blocks) {
      parseBlock(block, onEvent);
    }
  };

  try {
    while (true) {
      const { value, done } = await reader.read();
      if (done) {
        break;
      }
      buffer += decoder.decode(value, { stream: true });
      consume(false);
    }
    buffer += decoder.decode();
    consume(true);
  } finally {
    reader.releaseLock();
  }
}
