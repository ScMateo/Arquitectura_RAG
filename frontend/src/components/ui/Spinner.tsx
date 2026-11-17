import styles from "./Spinner.module.css";

export type SpinnerProps = {
  label?: string;
  size?: number;
};

/**
 * Small indeterminate loading indicator with an accessible label.
 *
 * Args:
 *   label: Text announced while loading. Defaults to "Cargando".
 *   size: Pixel size. Defaults to 16.
 */
export function Spinner({ label = "Cargando", size = 16 }: SpinnerProps) {
  return (
    <span className={styles.spinner} style={{ width: size, height: size }} role="status">
      <span className="sr-only">{label}</span>
    </span>
  );
}
