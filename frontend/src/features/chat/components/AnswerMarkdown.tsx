import ReactMarkdown, { type Components } from "react-markdown";
import rehypeSanitize from "rehype-sanitize";
import remarkGfm from "remark-gfm";
import styles from "./AnswerMarkdown.module.css";

const components: Components = {
  a: ({ href, children }) => (
    <a href={href} target="_blank" rel="noopener noreferrer">
      {children}
    </a>
  ),
  table: ({ children }) => (
    <div className={styles.tableWrap} role="region" aria-label="Tabla de resultados" tabIndex={0}>
      <table>{children}</table>
    </div>
  ),
};

export type AnswerMarkdownProps = {
  content: string;
};

/**
 * Renders the LLM answer as sanitized GitHub-flavored Markdown.
 *
 * Raw HTML from the model is stripped by rehype-sanitize; links always open
 * in a new tab without access to the opener.
 *
 * Args:
 *   content: Markdown text produced by the backend.
 */
export function AnswerMarkdown({ content }: AnswerMarkdownProps) {
  return (
    <div className={styles.prose}>
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        rehypePlugins={[rehypeSanitize]}
        components={components}
      >
        {content}
      </ReactMarkdown>
    </div>
  );
}
