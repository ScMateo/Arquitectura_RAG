import type { ChatMessage } from "../../../types/chat";
import { citedSources, isInsufficientAnswer, pluralize, uniqueSources } from "../../../utils/format";
import { Badge } from "../../../components/ui/Badge";
import { CopyIcon, InfoIcon, RefreshIcon, SparkIcon } from "../../../components/ui/Icons";
import { Spinner } from "../../../components/ui/Spinner";
import { AnswerMarkdown } from "./AnswerMarkdown";
import styles from "./AnswerPanel.module.css";

export type AnswerPanelProps = {
  message: ChatMessage;
  onCopy: (text: string) => void;
  onRetry?: () => void;
};

/**
 * Assistant answer with Markdown body, status hint and citation summary.
 *
 * Args:
 *   message: Assistant message to render.
 *   onCopy: Copies the raw answer text to the clipboard.
 */
export function AnswerPanel({ message, onCopy, onRetry }: AnswerPanelProps) {
  const sources = citedSources(message);
  const cvs = uniqueSources(sources).filter((source) => source.url);
  const insufficient = message.status === "complete" && isInsufficientAnswer(message.content);
  const hasBody = message.content.trim().length > 0;

  return (
    <article className={styles.panel} aria-busy={message.status === "streaming"}>
      <div className={styles.head}>
        <span className={styles.mark} aria-hidden="true">
          <SparkIcon size={14} />
        </span>
        <span className={styles.author}>Respuesta</span>
        {message.status === "streaming" ? (
          <Badge tone="mint">
            <Spinner size={11} label="Generando respuesta" /> Generando
          </Badge>
        ) : null}
        {message.status === "stopped" ? <Badge tone="gold">Detenida</Badge> : null}
        {message.status === "error" ? <Badge tone="danger">Error</Badge> : null}
        <span className={styles.context}>
          {message.status === "error"
            ? "No fue posible completar la consulta"
            : pluralize(cvs.length, "hoja de vida citada", "hojas de vida citadas")}
        </span>
      </div>

      {insufficient ? (
        <div className={styles.insufficient}>
          <InfoIcon size={16} />
          <span>{message.content}</span>
        </div>
      ) : hasBody ? (
        <AnswerMarkdown content={message.content} />
      ) : message.status === "streaming" ? (
        <p className={styles.insufficient}>
          <InfoIcon size={16} />
          <span>Analizando las hojas de vida del corpus…</span>
        </p>
      ) : null}

      {hasBody || message.status === "error" ? (
        <footer className={styles.footer}>
          <div className={styles.meta}>
            <span>{pluralize(sources.length, "referencia", "referencias")}</span>
            <span>{pluralize(cvs.length, "hoja de vida", "hojas de vida")}</span>
          </div>
          {message.status === "error" && onRetry ? (
            <button type="button" className={styles.copy} onClick={onRetry}>
              <RefreshIcon size={13} /> Reintentar
            </button>
          ) : hasBody && !insufficient ? (
            <button
              type="button"
              className={styles.copy}
              onClick={() => onCopy(message.content)}
              disabled={message.status === "streaming"}
            >
              <CopyIcon size={13} /> Copiar
            </button>
          ) : null}
        </footer>
      ) : null}
    </article>
  );
}
