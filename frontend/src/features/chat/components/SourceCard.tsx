import type { Source } from "../../../types/chat";
import { ExternalLinkIcon } from "../../../components/ui/Icons";
import styles from "./SourceCard.module.css";

export type SourceCardProps = {
  source: Source;
  index: number;
};

/**
 * Citation card mapped from the backend SourceDTO.
 *
 * Args:
 *   source: Author, section, affiliations, excerpt and CV URL.
 *   index: 1-based position inside the sources panel.
 */
export function SourceCard({ source, index }: SourceCardProps) {
  const departamentos = source.departamentos ?? [];
  const grupos = source.grupos ?? [];
  return (
    <article className={styles.card}>
      <div className={styles.head}>
        <span className={styles.number} aria-hidden="true">
          {index}
        </span>
        <span className={styles.author}>{source.author}</span>
      </div>
      {source.section ? <p className={styles.section}>{source.section}</p> : null}
      {departamentos.length > 0 ? (
        <p className={styles.affiliation}>
          <span className={styles.affiliationLabel}>Departamento</span>
          {departamentos.join(" · ")}
        </p>
      ) : null}
      {grupos.length > 0 ? (
        <p className={styles.affiliation}>
          <span className={styles.affiliationLabel}>Grupo</span>
          {grupos.join(" · ")}
        </p>
      ) : null}
      {source.excerpt ? <p className={styles.excerpt}>{source.excerpt}</p> : null}
      {source.url ? (
        <a
          className={styles.link}
          href={source.url}
          target="_blank"
          rel="noopener noreferrer"
          title={`Abrir hoja de vida de ${source.author}`}
        >
          Ver hoja de vida <ExternalLinkIcon size={12} />
        </a>
      ) : null}
    </article>
  );
}
