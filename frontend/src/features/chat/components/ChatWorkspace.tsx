import type { RefObject } from "react";
import type { ChatMessage, Source } from "../../../types/chat";
import { ChatInput } from "./ChatInput";
import { ChatWindow } from "./ChatWindow";
import { SourcesPanel } from "./SourcesPanel";
import styles from "./ChatWorkspace.module.css";

export type ChatWorkspaceProps = {
  messages: ChatMessage[];
  sources: Source[];
  busy: boolean;
  draft: string;
  scrollRef: RefObject<HTMLDivElement | null>;
  inputRef: RefObject<HTMLTextAreaElement | null>;
  corpusLabel: string;
  onDraftChange: (value: string) => void;
  onSubmit: () => void;
  onStop: () => void;
  onExample: (question: string) => void;
  onCopy: (text: string) => void;
  onRetry: () => void;
};

/**
 * Composes the conversation column and the sources panel.
 *
 * Args:
 *   messages: Messages of the active conversation.
 *   sources: Sources of the latest answer.
 *   busy: Whether an answer is streaming.
 *   draft: Current composer text.
 *   scrollRef: Ref used for auto-scrolling the transcript.
 *   inputRef: Ref used to focus the composer.
 *   corpusLabel: Short description of the indexed corpus.
 *   onDraftChange: Updates the composer text.
 *   onSubmit: Sends the current question.
 *   onStop: Aborts the active request.
 *   onExample: Sends a suggested question.
 *   onCopy: Copies an answer to the clipboard.
 *   onRetry: Retries the last answer after a failure.
 */
export function ChatWorkspace({
  messages,
  sources,
  busy,
  draft,
  scrollRef,
  inputRef,
  corpusLabel,
  onDraftChange,
  onSubmit,
  onStop,
  onExample,
  onCopy,
  onRetry,
}: ChatWorkspaceProps) {
  return (
    <main className={styles.main}>
      <section className={styles.conversation} aria-label="Área de consulta">
        <ChatWindow
          messages={messages}
          scrollRef={scrollRef}
          onExample={onExample}
          onCopy={onCopy}
          onRetry={onRetry}
        />
        <ChatInput
          value={draft}
          onChange={onDraftChange}
          onSubmit={onSubmit}
          onStop={onStop}
          busy={busy}
          corpusLabel={corpusLabel}
          inputRef={inputRef}
        />
      </section>
      <SourcesPanel sources={sources} />
    </main>
  );
}
