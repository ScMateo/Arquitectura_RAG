import type { RefObject } from "react";
import type { ChatMessage } from "../../../types/chat";
import { EXAMPLE_QUESTIONS } from "../../../utils/constants";
import { EmptyState } from "../../../components/ui/EmptyState";
import { SparkIcon } from "../../../components/ui/Icons";
import { ChatTurn } from "./ChatTurn";
import styles from "./ChatWindow.module.css";

type Turn = {
  question: ChatMessage;
  answer?: ChatMessage;
};

function groupTurns(messages: ChatMessage[]): Turn[] {
  const turns: Turn[] = [];
  messages.forEach((message, index) => {
    if (message.role !== "user") {
      return;
    }
    const next = messages[index + 1];
    turns.push({
      question: message,
      answer: next?.role === "assistant" ? next : undefined,
    });
  });
  return turns;
}

export type ChatWindowProps = {
  messages: ChatMessage[];
  scrollRef: RefObject<HTMLDivElement | null>;
  onExample: (question: string) => void;
  onCopy: (text: string) => void;
  onRetry?: () => void;
};

/**
 * Scrollable conversation area with an empty state for new sessions.
 *
 * Args:
 *   messages: Flat list of user and assistant messages.
 *   scrollRef: Container observed by the auto-scroll logic.
 *   onExample: Sends one of the suggested questions.
 *   onCopy: Copies an answer to the clipboard.
 *   onRetry: Retries the last answer after a failure.
 */
export function ChatWindow({
  messages,
  scrollRef,
  onExample,
  onCopy,
  onRetry,
}: ChatWindowProps) {
  const turns = groupTurns(messages);

  return (
    <div className={styles.window}>
      <div
        className={styles.scroll}
        ref={scrollRef}
        role="region"
        aria-label="Conversación"
        tabIndex={0}
      >
        {turns.length === 0 ? (
          <div className={styles.emptyWrap}>
            <EmptyState
              icon={<SparkIcon size={17} />}
              title="Pregunta sobre las hojas de vida"
              description="Las respuestas se construyen únicamente con la información registrada en el corpus CvLAC. Cada afirmación se acompaña de sus fuentes."
            >
              <div className={styles.examples}>
                {EXAMPLE_QUESTIONS.map((question) => (
                  <button
                    key={question}
                    type="button"
                    className={styles.example}
                    onClick={() => onExample(question)}
                  >
                    {question}
                  </button>
                ))}
              </div>
            </EmptyState>
          </div>
        ) : (
          turns.map((turn) => (
            <ChatTurn
              key={turn.question.id}
              question={turn.question}
              answer={turn.answer}
              onCopy={onCopy}
              onRetry={onRetry}
            />
          ))
        )}
      </div>
    </div>
  );
}
