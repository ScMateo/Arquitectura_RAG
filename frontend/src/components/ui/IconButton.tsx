import type { ButtonHTMLAttributes, ReactNode } from "react";
import styles from "./IconButton.module.css";

export type IconButtonProps = ButtonHTMLAttributes<HTMLButtonElement> & {
  label: string;
  icon: ReactNode;
  selected?: boolean;
  size?: "sm" | "md";
};

/**
 * Icon-only control. The accessible name is required and rendered as a title.
 *
 * Args:
 *   label: Accessible name announced by screen readers.
 *   icon: SVG icon to render inside the button.
 *   selected: Marks a toggle as active.
 *   size: Visual size. Defaults to "md".
 */
export function IconButton({
  label,
  icon,
  selected = false,
  size = "md",
  className,
  type = "button",
  ...rest
}: IconButtonProps) {
  const classes = [
    styles.iconButton,
    size === "sm" ? styles.sm : "",
    selected ? styles.selected : "",
    className ?? "",
  ]
    .filter(Boolean)
    .join(" ");

  return (
    <button
      type={type}
      className={classes}
      aria-label={label}
      title={label}
      aria-pressed={selected || undefined}
      {...rest}
    >
      {icon}
    </button>
  );
}
