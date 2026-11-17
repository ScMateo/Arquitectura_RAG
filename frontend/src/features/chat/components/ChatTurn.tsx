import type { ChatMessage } from "../../../types/chat";
import { formatRelativeTime } from "../../../utils/format";
import { AnswerPanel } from "./AnswerPanel";
import styles from "./ChatTurn.module.css";

export type ChatTurnProps = {
  question: ChatMessage;
  answer?: ChatMessage;
  onCopy: (text: string) => void;
  onRetry?: () => void;
};

/**
 * One user question paired with its assistant answer.
 *
 * Args:
 *   question: User message that opened the turn.
 *   answer: Assistant message, when the stream has started.
 *   onCopy: Copies an answer to the clipboard.
 */
export function ChatTurn({ question, answer, onCopy, onRetry }: ChatTurnProps) {
  return (
    <article className={styles.turn}>
      <div className={styles.kicker}>
        <span>Consulta</span>
        <time className={styles.time} dateTime={question.createdAt}>
          {formatRelativeTime(question.createdAt)}
        </time>
      </div>
      <div className={styles.questionMeta}>
        <span>Tú</span>
      </div>
      <div className={styles.question}>{question.content}</div>
      {answer ? <AnswerPanel message={answer} onCopy={onCopy} onRetry={onRetry} /> : null}
    </article>
  );
}
