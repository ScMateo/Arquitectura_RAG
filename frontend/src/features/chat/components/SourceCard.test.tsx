import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { Source } from "../../../types/chat";
import { SourceCard } from "./SourceCard";

const source: Source = {
  author: "Ana Pérez",
  section: "Artículos",
  url: "https://example.com/ana",
  excerpt: "Estudio sobre calidad del agua.",
};

describe("SourceCard", () => {
  it("renders the author, section and excerpt", () => {
    render(<SourceCard source={source} index={2} />);
    expect(screen.getByText("Ana Pérez")).toBeInTheDocument();
    expect(screen.getByText("Artículos")).toBeInTheDocument();
    expect(screen.getByText("Estudio sobre calidad del agua.")).toBeInTheDocument();
    expect(screen.getByText("2")).toBeInTheDocument();
  });

  it("links to the CV in a new tab", () => {
    render(<SourceCard source={source} index={1} />);
    const link = screen.getByRole("link", { name: /Ver hoja de vida/ });
    expect(link).toHaveAttribute("href", source.url);
    expect(link).toHaveAttribute("target", "_blank");
    expect(link).toHaveAttribute("rel", "noopener noreferrer");
  });

  it("omits the link when the source has no url", () => {
    render(<SourceCard source={{ ...source, url: "" }} index={1} />);
    expect(screen.queryByRole("link")).toBeNull();
  });
});
