import type { ReactNode } from "react";
import styles from "./AppShell.module.css";

export type AppShellProps = {
  sidebar: ReactNode;
  topbar: ReactNode;
  children: ReactNode;
  sidebarOpen?: boolean;
  onCloseSidebar?: () => void;
};

/**
 * Three-zone application frame: sidebar, top bar and content area.
 *
 * Args:
 *   sidebar: Navigation and history panel.
 *   topbar: Contextual header for the workspace.
 *   children: Workspace content (conversation and sources).
 *   sidebarOpen: Whether the mobile sidebar drawer is visible.
 *   onCloseSidebar: Invoked when the mobile overlay is clicked.
 */
export function AppShell({
  sidebar,
  topbar,
  children,
  sidebarOpen = false,
  onCloseSidebar,
}: AppShellProps) {
  return (
    <div className={styles.shell}>
      {sidebar}
      {sidebarOpen ? (
        <button
          type="button"
          className={styles.overlay}
          aria-label="Cerrar navegación"
          onClick={onCloseSidebar}
        />
      ) : null}
      <div className={styles.workspace}>
        {topbar}
        {children}
      </div>
    </div>
  );
}
