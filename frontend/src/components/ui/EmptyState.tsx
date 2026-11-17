import type { ReactNode } from "react";
import styles from "./EmptyState.module.css";

export type EmptyStateProps = {
  icon: ReactNode;
  title: string;
  description: string;
  children?: ReactNode;
};

/**
 * Neutral empty state used before the first question and for empty panels.
 *
 * Args:
 *   icon: Decorative icon rendered inside the mark.
 *   title: Short heading.
 *   description: One or two sentences of guidance.
 *   children: Optional actions or suggestions.
 */
export function EmptyState({ icon, title, description, children }: EmptyStateProps) {
  return (
    <div className={styles.empty}>
      <span className={styles.mark} aria-hidden="true">
        {icon}
      </span>
      <h2 className={styles.title}>{title}</h2>
      <p className={styles.description}>{description}</p>
      {children ? <div className={styles.body}>{children}</div> : null}
    </div>
  );
}
