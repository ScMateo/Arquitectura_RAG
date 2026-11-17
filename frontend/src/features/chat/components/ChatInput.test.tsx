import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { ChatInput } from "./ChatInput";

function renderInput(overrides: Partial<Parameters<typeof ChatInput>[0]> = {}) {
  const props = {
    value: "",
    onChange: vi.fn(),
    onSubmit: vi.fn(),
    onStop: vi.fn(),
    busy: false,
    corpusLabel: "Corpus de prueba",
    ...overrides,
  };
  render(<ChatInput {...props} />);
  return props;
}

describe("ChatInput", () => {
  it("sends the question with Enter", async () => {
    const user = userEvent.setup();
    const props = renderInput({ value: "¿Quién investiga el agua?" });

    await user.click(screen.getByLabelText("Escribe una consulta"));
    await user.keyboard("{Enter}");

    expect(props.onSubmit).toHaveBeenCalledTimes(1);
  });

  it("inserts a line break with Shift+Enter", async () => {
    const user = userEvent.setup();
    const props = renderInput({ value: "Primera línea" });

    await user.click(screen.getByLabelText("Escribe una consulta"));
    await user.keyboard("{Shift>}{Enter}{/Shift}");

    expect(props.onSubmit).not.toHaveBeenCalled();
    expect(props.onChange).toHaveBeenCalled();
  });

  it("disables sending an empty question", () => {
    renderInput();
    expect(screen.getByRole("button", { name: "Enviar consulta" })).toBeDisabled();
  });

  it("shows the stop action while an answer is streaming", () => {
    renderInput({ busy: true, value: "Pregunta" });
    expect(screen.getByRole("button", { name: "Detener generación" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Enviar consulta" })).toBeNull();
  });
});
