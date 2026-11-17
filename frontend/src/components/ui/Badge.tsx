import type { ReactNode } from "react";
import styles from "./Badge.module.css";

type BadgeTone = "neutral" | "mint" | "gold" | "danger";

export type BadgeProps = {
  children: ReactNode;
  tone?: BadgeTone;
  title?: string;
};

/**
 * Compact status label used for corpus, state and metadata hints.
 *
 * Args:
 *   tone: Color family. Defaults to "neutral".
 *   title: Optional native tooltip.
 */
export function Badge({ children, tone = "neutral", title }: BadgeProps) {
  return (
    <span className={`${styles.badge} ${styles[tone]}`} title={title}>
      {children}
    </span>
  );
}
