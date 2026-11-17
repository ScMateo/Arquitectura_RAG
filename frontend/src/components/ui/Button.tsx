import type { ButtonHTMLAttributes, ReactNode } from "react";
import styles from "./Button.module.css";

type ButtonVariant = "primary" | "secondary" | "ghost" | "danger";
type ButtonSize = "sm" | "md";

export type ButtonProps = ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: ButtonVariant;
  size?: ButtonSize;
  block?: boolean;
  icon?: ReactNode;
};

/**
 * Accessible action button with the project's visual variants.
 *
 * Args:
 *   variant: Visual emphasis. Defaults to "primary".
 *   size: Control height. Defaults to "md".
 *   block: Stretches the button to its container width.
 *   icon: Optional leading icon.
 */
export function Button({
  variant = "primary",
  size = "md",
  block = false,
  icon,
  className,
  children,
  type = "button",
  ...rest
}: ButtonProps) {
  const classes = [styles.button, styles[variant], styles[size], block ? styles.block : ""]
    .filter(Boolean)
    .join(" ");

  return (
    <button
      type={type}
      className={className ? `${classes} ${className}` : classes}
      {...rest}
    >
      {icon}
      {children}
    </button>
  );
}
