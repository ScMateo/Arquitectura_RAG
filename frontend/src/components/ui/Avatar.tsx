import { initials } from "../../utils/format";
import styles from "./Avatar.module.css";

export type AvatarProps = {
  name: string;
  size?: "sm" | "md";
};

/**
 * Circular initials badge used to identify a cited researcher.
 *
 * Args:
 *   name: Full name used to derive the initials.
 *   size: Visual size. Defaults to "sm".
 */
export function Avatar({ name, size = "sm" }: AvatarProps) {
  return (
    <span className={`${styles.avatar} ${styles[size]}`} aria-hidden="true">
      {initials(name)}
    </span>
  );
}
