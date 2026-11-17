import { useEffect, useRef, type FormEvent, type KeyboardEvent, type RefObject } from "react";
import { BookIcon, SendIcon, StopIcon } from "../../../components/ui/Icons";
import styles from "./ChatInput.module.css";

export type ChatInputProps = {
  value: string;
  onChange: (value: string) => void;
  onSubmit: () => void;
  onStop: () => void;
  busy: boolean;
  corpusLabel: string;
  inputRef?: RefObject<HTMLTextAreaElement | null>;
};

/**
 * Auto-growing composer. Enter sends, Shift+Enter inserts a line break.
 *
 * Args:
 *   value: Controlled text.
 *   onChange: Updates the controlled text.
 *   onSubmit: Sends the current question.
 *   onStop: Aborts an in-flight answer.
 *   busy: Whether an answer is streaming.
 *   corpusLabel: Short description of the indexed corpus.
 *   inputRef: Optional external ref for focus management.
 */
export function ChatInput({
  value,
  onChange,
  onSubmit,
  onStop,
  busy,
  corpusLabel,
  inputRef,
}: ChatInputProps) {
  const localRef = useRef<HTMLTextAreaElement>(null);
  const ref = inputRef ?? localRef;

  useEffect(() => {
    const element = ref.current;
    if (!element) {
      return;
    }
    element.style.height = "auto";
    element.style.height = `${Math.min(element.scrollHeight, 180)}px`;
  }, [value, ref]);

  function handleKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      if (!busy) {
        onSubmit();
      }
    }
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!busy) {
      onSubmit();
    }
  }

  return (
    <div className={styles.wrap}>
      <form className={styles.form} onSubmit={handleSubmit}>
        <label className="sr-only" htmlFor="chat-question">
          Escribe una consulta
        </label>
        <textarea
          id="chat-question"
          ref={ref}
          className={styles.textarea}
          value={value}
          onChange={(event) => onChange(event.target.value)}
          onKeyDown={handleKeyDown}
          placeholder="Pregunta sobre investigadores, proyectos, publicaciones…"
          rows={1}
          autoComplete="off"
        />
        <div className={styles.bottom}>
          <span className={styles.label}>
            <BookIcon size={12} /> {corpusLabel}
          </span>
          {busy ? (
            <button
              type="button"
              className={`${styles.action} ${styles.stop}`}
              onClick={onStop}
              aria-label="Detener generación"
              title="Detener generación"
            >
              <StopIcon size={15} />
            </button>
          ) : (
            <button
              type="submit"
              className={styles.action}
              disabled={value.trim().length === 0}
              aria-label="Enviar consulta"
              title="Enviar consulta"
            >
              <SendIcon size={16} />
            </button>
          )}
        </div>
      </form>
      <div className={styles.foot}>
        <span className={styles.footHint}>Enter para enviar · Shift+Enter para nueva línea</span>
        <span>Respuestas basadas solo en el corpus indexado</span>
      </div>
    </div>
  );
}
