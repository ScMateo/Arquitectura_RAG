import type { Source } from "../../../types/chat";
import { Badge } from "../../../components/ui/Badge";
import { InfoIcon } from "../../../components/ui/Icons";
import { SourceCard } from "./SourceCard";
import styles from "./SourcesPanel.module.css";

export type SourcesPanelProps = {
  sources: Source[];
};

/**
 * Right-hand panel listing the excerpts that support the current answer.
 *
 * Args:
 *   sources: Sources returned by the backend for the active answer.
 */
export function SourcesPanel({ sources }: SourcesPanelProps) {
  return (
    <aside className={styles.panel} aria-label="Fuentes de la respuesta">
      <div className={styles.head}>
        <h2 className={styles.title}>Fuentes</h2>
        <Badge tone="mint">{sources.length}</Badge>
      </div>
      <p className={styles.intro}>
        Fragmentos de las hojas de vida usados para responder. Cada enlace abre el perfil original.
      </p>
      {sources.length === 0 ? (
        <p className={styles.empty}>
          Aún no hay fuentes. Haz una consulta para ver las hojas de vida citadas.
        </p>
      ) : (
        <ul className={styles.list}>
          {sources.map((source, index) => (
            <li key={`${source.url}-${index}`}>
              <SourceCard source={source} index={index + 1} />
            </li>
          ))}
        </ul>
      )}
      <p className={styles.disclaimer}>
        <InfoIcon size={13} />
        <span>Los enlaces abren la hoja de vida en el repositorio CvLAC.</span>
      </p>
    </aside>
  );
}
