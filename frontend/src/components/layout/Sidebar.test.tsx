import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import type { Conversation, Source } from "../../types/chat";
import { Sidebar } from "./Sidebar";

const conversation: Conversation = {
  sessionId: "session-a",
  title: "Investigación sobre el agua",
  updatedAt: new Date().toISOString(),
  messages: [],
};

const source: Source = {
  author: "Ana Pérez",
  section: "Artículos",
  url: "https://example.com/ana",
  excerpt: "Texto",
};

function renderSidebar(overrides: Partial<Parameters<typeof Sidebar>[0]> = {}) {
  const props = {
    recent: [conversation],
    activeSessionId: "session-a",
    onNewConversation: vi.fn(),
    onSelectConversation: vi.fn(),
    citedSources: [source],
    corpusLabel: "Corpus de prueba",
    ...overrides,
  };
  render(<Sidebar {...props} />);
  return props;
}

describe("Sidebar", () => {
  it("lists recent conversations and marks the active one", () => {
    renderSidebar();
    const item = screen.getByRole("button", { name: /Investigación sobre el agua/ });
    expect(item).toHaveAttribute("aria-current", "true");
  });

  it("restores a conversation when clicked", async () => {
    const user = userEvent.setup();
    const props = renderSidebar();

    await user.click(screen.getByRole("button", { name: /Investigación sobre el agua/ }));

    expect(props.onSelectConversation).toHaveBeenCalledWith("session-a");
  });

  it("starts a new conversation", async () => {
    const user = userEvent.setup();
    const props = renderSidebar();

    await user.click(screen.getByRole("button", { name: "Nueva consulta" }));

    expect(props.onNewConversation).toHaveBeenCalledTimes(1);
  });

  it("links each cited CV to its original profile", () => {
    renderSidebar();
    const link = screen.getByRole("link", { name: /Ana Pérez/ });
    expect(link).toHaveAttribute("href", source.url);
    expect(link).toHaveAttribute("target", "_blank");
    expect(link).toHaveAttribute("rel", "noopener noreferrer");
  });

  it("explains the empty states", () => {
    renderSidebar({ recent: [], citedSources: [] });
    expect(screen.getByText(/Aún no hay consultas guardadas/)).toBeInTheDocument();
    expect(screen.getByText(/Las hojas de vida citadas/)).toBeInTheDocument();
    expect(screen.queryByRole("link")).toBeNull();
  });
});
