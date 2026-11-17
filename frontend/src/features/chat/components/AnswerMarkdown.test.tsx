import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { AnswerMarkdown } from "./AnswerMarkdown";

describe("AnswerMarkdown", () => {
  it("renders bold text and headings", () => {
    render(<AnswerMarkdown content={"## Título\n\nTexto **importante**."} />);
    expect(screen.getByRole("heading", { name: "Título" })).toBeInTheDocument();
    expect(screen.getByText("importante")).toBeInTheDocument();
  });

  it("removes raw HTML and scripts", () => {
    const { container } = render(
      <AnswerMarkdown content={"Texto\n\n<script>alert('xss')</script>\n\n<b>crudo</b>"} />,
    );
    expect(container.querySelector("script")).toBeNull();
    expect(container.querySelector("b")).toBeNull();
    expect(container.innerHTML).not.toContain("<script");
  });

  it("opens links in a new tab without opener access", () => {
    render(<AnswerMarkdown content="[Hoja de vida](https://example.com/cv)" />);
    const link = screen.getByRole("link", { name: "Hoja de vida" });
    expect(link).toHaveAttribute("href", "https://example.com/cv");
    expect(link).toHaveAttribute("target", "_blank");
    expect(link).toHaveAttribute("rel", "noopener noreferrer");
  });

  it("renders GitHub-flavored tables", () => {
    render(<AnswerMarkdown content={"| Nombre | Año |\n| --- | --- |\n| Ana | 2020 |"} />);
    expect(screen.getByRole("table")).toBeInTheDocument();
    expect(screen.getByText("Ana")).toBeInTheDocument();
  });

  it("wraps wide tables in a scrollable region", () => {
    render(<AnswerMarkdown content={"| Nombre | Año |\n| --- | --- |\n| Ana | 2020 |"} />);
    const region = screen.getByRole("region", { name: "Tabla de resultados" });
    expect(region).toContainElement(screen.getByRole("table"));
    expect(region).toHaveAttribute("tabindex", "0");
  });
});
