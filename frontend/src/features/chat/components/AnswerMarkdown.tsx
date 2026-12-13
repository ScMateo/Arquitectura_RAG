import ReactMarkdown, { type Components, type Options } from "react-markdown";
import rehypeSanitize from "rehype-sanitize";
import remarkGfm from "remark-gfm";
import type { Source } from "../../../types/chat";
import { normalizeCitations } from "../../../utils/format";
import styles from "./AnswerMarkdown.module.css";
import { remarkCitations } from "./remarkCitations";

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
  sources?: Source[];
};

/**
 * Renders the LLM answer as sanitized GitHub-flavored Markdown.
 *
 * Raw HTML from the model is stripped by rehype-sanitize; links always open
 * in a new tab without access to the opener. When sources are provided, the
 * `[n]` markers the model writes become links to the cited CV (HU-10).
 *
 * Args:
 *   content: Markdown text produced by the backend.
 *   sources: Sources in the same order as the numbered context.
 */
export function AnswerMarkdown({ content, sources = [] }: AnswerMarkdownProps) {
  // Keep the position: marker n maps to sources[n - 1] even if a URL is empty.
  const urls = sources.map((source) => source.url);
  const normalizedContent = normalizeCitations(content);
  const remarkPlugins: Options["remarkPlugins"] =
    urls.length > 0 ? [remarkGfm, [remarkCitations, urls]] : [remarkGfm];

  return (
    <div className={styles.prose}>
      <ReactMarkdown
        remarkPlugins={remarkPlugins}
        rehypePlugins={[rehypeSanitize]}
        components={components}
      >
        {normalizedContent}
      </ReactMarkdown>
    </div>
  );
}
