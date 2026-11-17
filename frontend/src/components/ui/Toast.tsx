import styles from "./Toast.module.css";

export type ToastProps = {
  message: string | null;
  tone?: "info" | "error";
};

/**
 * Non-blocking notice anchored to the bottom of the viewport.
 *
 * Args:
 *   message: Text to show. When null the toast stays hidden.
 *   tone: "info" for neutral notices, "error" for failures.
 */
export function Toast({ message, tone = "info" }: ToastProps) {
  const visible = Boolean(message);
  const classes = [styles.toast, visible ? styles.visible : "", tone === "error" ? styles.error : ""]
    .filter(Boolean)
    .join(" ");

  return (
    <div className={classes} role="status" aria-live="polite">
      {message}
    </div>
  );
}
