import { Avatar } from "../ui/Avatar";
import { Button } from "../ui/Button";
import { BookIcon, ExternalLinkIcon, PlusIcon } from "../ui/Icons";
import type { Conversation, Source } from "../../types/chat";
import { formatRelativeTime, truncate, uniqueSources } from "../../utils/format";
import styles from "./Sidebar.module.css";

export type SidebarProps = {
  recent: Conversation[];
  activeSessionId: string | null;
  onNewConversation: () => void;
  onSelectConversation: (sessionId: string) => void;
  citedSources: Source[];
  corpusLabel: string;
  open?: boolean;
  onNavigate?: () => void;
};

/**
 * Navigation panel with conversation history and CVs cited in the session.
 *
 * Args:
 *   recent: Locally stored conversations, newest first.
 *   activeSessionId: Session highlighted in the list.
 *   onNewConversation: Starts a clean session.
 *   onSelectConversation: Restores a stored conversation.
 *   citedSources: Sources accumulated in the active conversation.
 *   corpusLabel: Short description of the indexed corpus.
 *   open: Whether the mobile drawer is expanded.
 *   onNavigate: Called after an action to close the mobile drawer.
 */
export function Sidebar({
  recent,
  activeSessionId,
  onNewConversation,
  onSelectConversation,
  citedSources,
  corpusLabel,
  open = false,
  onNavigate,
}: SidebarProps) {
  const cvs = uniqueSources(citedSources).filter((source) => source.url);

  function handleNew() {
    onNewConversation();
    onNavigate?.();
  }

  function handleSelect(sessionId: string) {
    onSelectConversation(sessionId);
    onNavigate?.();
  }

  return (
    <aside
      className={`${styles.sidebar} ${open ? styles.open : ""}`}
      aria-label="Navegación principal"
    >
      <div className={styles.brand}>
        <span className={styles.brandMark} aria-hidden="true">
          <BookIcon size={17} />
        </span>
        <span>
          <span className={styles.brandName}>CVLAC</span>
          <span className={styles.brandCaption}>Consulta académica</span>
        </span>
      </div>

      <Button icon={<PlusIcon size={15} />} onClick={handleNew} block>
        Nueva consulta
      </Button>

      <div className={styles.scrollArea}>
        <section className={styles.section} aria-labelledby="recent-heading">
          <div className={styles.sectionHead}>
            <h2 className={styles.sectionTitle} id="recent-heading">
              Consultas recientes
            </h2>
            <span className={styles.sectionCount}>{recent.length}</span>
          </div>
          {recent.length === 0 ? (
            <p className={styles.emptyHint}>Aún no hay consultas guardadas en este navegador.</p>
          ) : (
            <ul className={styles.list}>
              {recent.map((conversation) => {
                const active = conversation.sessionId === activeSessionId;
                return (
                  <li key={conversation.sessionId}>
                    <button
                      type="button"
                      className={`${styles.item} ${active ? styles.itemActive : ""}`}
                      onClick={() => handleSelect(conversation.sessionId)}
                      aria-current={active ? "true" : undefined}
                    >
                      <span className={styles.itemTitle}>{truncate(conversation.title, 70)}</span>
                      <span className={styles.itemMeta}>
                        {formatRelativeTime(conversation.updatedAt)}
                      </span>
                    </button>
                  </li>
                );
              })}
            </ul>
          )}
        </section>

        <section className={styles.section} aria-labelledby="cvs-heading">
          <div className={styles.sectionHead}>
            <h2 className={styles.sectionTitle} id="cvs-heading">
              Hojas de vida
            </h2>
            <span className={styles.sectionCount}>{cvs.length}</span>
          </div>
          {cvs.length === 0 ? (
            <p className={styles.emptyHint}>
              Las hojas de vida citadas en la conversación aparecerán aquí con su enlace.
            </p>
          ) : (
            <ul className={styles.list}>
              {cvs.map((source) => (
                <li key={source.url}>
                  <a
                    className={styles.cvItem}
                    href={source.url}
                    target="_blank"
                    rel="noopener noreferrer"
                    title={`Abrir hoja de vida de ${source.author}`}
                  >
                    <Avatar name={source.author} />
                    <span className={styles.cvName}>{source.author}</span>
                    <ExternalLinkIcon size={13} className={styles.cvIcon} />
                  </a>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>

      <div className={styles.footer}>
        <span className={styles.corpusTag}>{corpusLabel}</span>
        <p className={styles.footerNote}>
          Solo información documentada. Si un dato no consta, se indicará.
        </p>
      </div>
    </aside>
  );
}
