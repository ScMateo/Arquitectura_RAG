import { describe, expect, it } from "vitest";
import type { ChatMessage, Source } from "../types/chat";
import {
  citedSources,
  createId,
  formatLatency,
  formatRelativeTime,
  formatTokens,
  initials,
  isInsufficientAnswer,
  isInsufficientMessage,
  normalizeCitations,
  pluralize,
  truncate,
  uniqueSources,
} from "./format";

const source = (overrides: Partial<Source> = {}): Source => ({
  author: "Ana Pérez",
  section: "Artículos",
  url: "https://example.com/ana",
  excerpt: "Texto",
  ...overrides,
});

describe("formatRelativeTime", () => {
  it("labels today with the time", () => {
    const now = new Date(2026, 4, 12, 15, 0, 0);
    const today = new Date(2026, 4, 12, 9, 30, 0).toISOString();
    expect(formatRelativeTime(today, now)).toMatch(/^Hoy · /);
  });

  it("labels yesterday", () => {
    const now = new Date(2026, 4, 12, 15, 0, 0);
    const yesterday = new Date(2026, 4, 11, 9, 30, 0).toISOString();
    expect(formatRelativeTime(yesterday, now)).toMatch(/^Ayer · /);
  });

  it("returns an empty string for invalid dates", () => {
    expect(formatRelativeTime("not-a-date")).toBe("");
  });
});

describe("pluralize", () => {
  it("uses the singular for one item", () => {
    expect(pluralize(1, "fuente", "fuentes")).toBe("1 fuente");
  });

  it("uses the plural for zero and many", () => {
    expect(pluralize(0, "fuente", "fuentes")).toBe("0 fuentes");
    expect(pluralize(3, "fuente", "fuentes")).toBe("3 fuentes");
  });
});

describe("uniqueSources", () => {
  it("deduplicates by url and keeps the original order", () => {
    const result = uniqueSources([source(), source({ excerpt: "Otro" }), source({ url: "" })]);
    expect(result).toHaveLength(2);
    expect(result[0].excerpt).toBe("Texto");
    expect(result[1].url).toBe("");
  });

  it("falls back to author, section and excerpt when url is empty", () => {
    const result = uniqueSources([source({ url: "" }), source({ url: "" })]);
    expect(result).toHaveLength(1);
  });
});

describe("isInsufficientAnswer", () => {
  it("matches the backend message ignoring surrounding spaces", () => {
    expect(
      isInsufficientAnswer(
        "  No hay información suficiente en las hojas de vida para responder. ",
      ),
    ).toBe(true);
    expect(isInsufficientAnswer("Otra respuesta")).toBe(false);
  });
});

describe("normalizeCitations", () => {
  it("rewrites full-width and line-range citation markers", () => {
    expect(
      normalizeCitations("Dato uno 【1】 y dato dos 【2†L1-L4】."),
    ).toBe("Dato uno [1] y dato dos [2].");
  });

  it("leaves ascii markers untouched", () => {
    expect(normalizeCitations("Dato [3].")).toBe("Dato [3].");
  });
});

describe("isInsufficientMessage", () => {
  const message = (overrides: Partial<ChatMessage> = {}): ChatMessage => ({
    id: "m1",
    role: "assistant",
    content: "Respuesta fundamentada",
    sources: [],
    status: "complete",
    createdAt: new Date().toISOString(),
    ...overrides,
  });

  it("prefers the structured flag over the answer text", () => {
    expect(isInsufficientMessage(message({ sufficient: false }))).toBe(true);
    expect(
      isInsufficientMessage(
        message({
          sufficient: true,
          content: "No hay información suficiente en las hojas de vida para responder.",
        }),
      ),
    ).toBe(false);
  });

  it("falls back to the answer text for older stored conversations", () => {
    expect(
      isInsufficientMessage(
        message({
          content: "No hay información suficiente en las hojas de vida para responder.",
        }),
      ),
    ).toBe(true);
  });

  it("is false while the answer is still streaming", () => {
    expect(isInsufficientMessage(message({ status: "streaming", sufficient: false }))).toBe(
      false,
    );
  });
});

describe("citedSources", () => {
  const message = (overrides: Partial<ChatMessage> = {}): ChatMessage => ({
    id: "m1",
    role: "assistant",
    content: "Respuesta fundamentada",
    sources: [source()],
    status: "complete",
    createdAt: new Date().toISOString(),
    ...overrides,
  });

  it("keeps the sources of a grounded answer", () => {
    expect(citedSources(message())).toHaveLength(1);
  });

  it("drops the sources of an insufficient answer", () => {
    const insufficient = message({
      content: "No hay información suficiente en las hojas de vida para responder.",
    });
    expect(citedSources(insufficient)).toEqual([]);
  });

  it("drops the sources when the structured flag reports insufficiency", () => {
    expect(citedSources(message({ sufficient: false, content: "Texto libre" }))).toEqual([]);
  });

  it("keeps the sources while the answer is still streaming", () => {
    expect(citedSources(message({ status: "streaming" }))).toHaveLength(1);
  });
});

describe("formatTokens", () => {
  it("adds prompt and completion tokens", () => {
    expect(formatTokens({ prompt_tokens: 1200, completion_tokens: 300 })).toBe("1.500 tokens");
  });

  it("returns an empty string without usage", () => {
    expect(formatTokens(null)).toBe("");
    expect(formatTokens(undefined)).toBe("");
  });
});

describe("formatLatency", () => {
  it("renders seconds with one decimal", () => {
    expect(formatLatency(2350)).toBe("2.4 s");
  });

  it("returns an empty string for unknown or invalid values", () => {
    expect(formatLatency(undefined)).toBe("");
    expect(formatLatency(Number.NaN)).toBe("");
    expect(formatLatency(-1)).toBe("");
  });
});

describe("truncate", () => {
  it("keeps short text untouched", () => {
    expect(truncate("corto", 10)).toBe("corto");
  });

  it("cuts long text and adds an ellipsis", () => {
    const result = truncate("una frase bastante larga", 10);
    expect(result).toHaveLength(10);
    expect(result.endsWith("…")).toBe(true);
  });
});

describe("initials", () => {
  it("uses the first and last name", () => {
    expect(initials("Ana María Pérez")).toBe("AP");
  });

  it("uses two letters for a single name", () => {
    expect(initials("Ana")).toBe("AN");
  });

  it("handles an empty name", () => {
    expect(initials("   ")).toBe("?");
  });
});

describe("createId", () => {
  it("returns unique identifiers", () => {
    expect(createId()).not.toBe(createId());
  });
});
