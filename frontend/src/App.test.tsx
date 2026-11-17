import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { Source } from "./types/chat";
import App from "./App";
import { sendChat, streamChat } from "./features/chat/services/chatApi";
import { STORAGE_KEY } from "./utils/constants";

vi.mock("./features/chat/services/chatApi", async (importOriginal) => {
  const actual = await importOriginal<typeof import("./features/chat/services/chatApi")>();
  return { ...actual, streamChat: vi.fn(), sendChat: vi.fn() };
});

const source: Source = {
  author: "Ana Pérez",
  section: "Artículos",
  url: "https://example.com/ana",
  excerpt: "Estudio sobre calidad del agua.",
};

beforeEach(() => {
  window.localStorage.clear();
  vi.mocked(streamChat).mockReset();
  vi.mocked(sendChat).mockReset();
});

describe("App", () => {
  it("answers a question and shows the cited CVs", async () => {
    vi.mocked(streamChat).mockImplementation(async (_request, onEvent) => {
      onEvent({ type: "token", content: "**Respuesta simulada**" });
      onEvent({ type: "sources", sources: [source] });
      onEvent({ type: "done", usage: { prompt_tokens: 5, completion_tokens: 3 } });
    });

    const user = userEvent.setup();
    render(<App />);

    await user.type(screen.getByLabelText("Escribe una consulta"), "¿Quién investiga el agua?");
    await user.click(screen.getByRole("button", { name: "Enviar consulta" }));

    expect(await screen.findByText("Respuesta simulada")).toBeInTheDocument();
    expect(screen.getAllByText("Ana Pérez").length).toBeGreaterThan(0);
    expect(screen.getByRole("link", { name: /Ver hoja de vida/ })).toHaveAttribute(
      "href",
      source.url,
    );
    expect(window.localStorage.getItem(STORAGE_KEY)).toContain("¿Quién investiga el agua?");
  });

  it("starts a clean session with the new consultation action", async () => {
    vi.mocked(streamChat).mockImplementation(async (_request, onEvent) => {
      onEvent({ type: "token", content: "Respuesta simulada" });
      onEvent({ type: "done", usage: null });
    });

    const user = userEvent.setup();
    render(<App />);

    await user.type(screen.getByLabelText("Escribe una consulta"), "Primera pregunta");
    await user.click(screen.getByRole("button", { name: "Enviar consulta" }));
    expect(await screen.findByText("Respuesta simulada")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Nueva consulta" }));

    expect(screen.queryByText("Respuesta simulada")).toBeNull();
    expect(screen.getByText("Pregunta sobre las hojas de vida")).toBeInTheDocument();
  });

  it("shows an insufficient answer without listing sources", async () => {
    vi.mocked(streamChat).mockImplementation(async (_request, onEvent) => {
      onEvent({
        type: "token",
        content: "No hay información suficiente en las hojas de vida para responder.",
      });
      onEvent({ type: "sources", sources: [source] });
      onEvent({ type: "done", usage: null });
    });

    const user = userEvent.setup();
    render(<App />);

    await user.type(screen.getByLabelText("Escribe una consulta"), "¿Cuál es la capital de Francia?");
    await user.click(screen.getByRole("button", { name: "Enviar consulta" }));

    expect(
      await screen.findByText("No hay información suficiente en las hojas de vida para responder."),
    ).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /Ver hoja de vida/ })).toBeNull();
    expect(screen.getByText(/Aún no hay fuentes/)).toBeInTheDocument();
    expect(screen.getByText(/Las hojas de vida citadas/)).toBeInTheDocument();
  });

  it("shows an accessible error when both request paths fail", async () => {
    const { ChatApiError } = await import("./features/chat/services/chatApi");
    vi.mocked(streamChat).mockRejectedValue(new ChatApiError("stream caído"));
    vi.mocked(sendChat).mockRejectedValue(new ChatApiError("servicio caído"));

    const user = userEvent.setup();
    render(<App />);

    await user.type(screen.getByLabelText("Escribe una consulta"), "Pregunta fallida");
    await user.click(screen.getByRole("button", { name: "Enviar consulta" }));

    expect(await screen.findByText("servicio caído")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Reintentar/ })).toBeInTheDocument();
  });
});
