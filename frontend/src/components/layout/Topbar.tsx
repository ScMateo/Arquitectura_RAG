import { Badge } from "../ui/Badge";
import { ChevronRightIcon, InfoIcon, MenuIcon } from "../ui/Icons";
import { IconButton } from "../ui/IconButton";
import styles from "./Topbar.module.css";

export type TopbarProps = {
  title: string;
  corpusLabel: string;
  onOpenSidebar: () => void;
  onShowScope: () => void;
};

/**
 * Workspace header with the active question and corpus scope controls.
 *
 * Args:
 *   title: Current conversation title shown in the breadcrumb.
 *   corpusLabel: Short description of the indexed corpus.
 *   onOpenSidebar: Opens the mobile navigation drawer.
 *   onShowScope: Shows the scope notice.
 */
export function Topbar({ title, corpusLabel, onOpenSidebar, onShowScope }: TopbarProps) {
  return (
    <header className={styles.topbar}>
      <div className={styles.left}>
        <IconButton
          label="Abrir navegación"
          icon={<MenuIcon size={17} />}
          onClick={onOpenSidebar}
          className={styles.menuButton}
        />
        <nav className={styles.breadcrumb} aria-label="Ruta de navegación">
          <span>Consultas</span>
          <ChevronRightIcon size={12} aria-hidden="true" />
          <span className={styles.breadcrumbCurrent} aria-current="page">
            {title}
          </span>
        </nav>
      </div>
      <div className={styles.right}>
        <span className={styles.corpusBadge}>
          <Badge tone="neutral">{corpusLabel}</Badge>
        </span>
        <IconButton
          label="Alcance de las respuestas"
          icon={<InfoIcon size={15} />}
          onClick={onShowScope}
        />
      </div>
    </header>
  );
}
