import { useEffect, useRef, useState } from "react";
import { AppShell } from "./components/layout/AppShell";
import { Sidebar } from "./components/layout/Sidebar";
import { Topbar } from "./components/layout/Topbar";
import { Toast } from "./components/ui/Toast";
import { ChatWorkspace } from "./features/chat/components/ChatWorkspace";
import { useChat } from "./features/chat/hooks/useChat";
import { useConversationHistory } from "./features/chat/hooks/useConversationHistory";
import { CORPUS_LABEL } from "./utils/constants";
import { citedSources, truncate } from "./utils/format";

type ToastState = {
  message: string;
  tone: "info" | "error";
};

/**
 * Application root: composes layout, history and chat streaming state.
 */
export default function App() {
  const history = useConversationHistory();
  const [toast, setToast] = useState<ToastState | null>(null);
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const toastTimer = useRef<number | null>(null);
  const scrollRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const stickToBottomRef = useRef(true);

  function notify(message: string, tone: "info" | "error" = "info") {
    setToast({ message, tone });
    if (toastTimer.current !== null) {
      window.clearTimeout(toastTimer.current);
    }
    toastTimer.current = window.setTimeout(() => setToast(null), 3400);
  }

  const chat = useChat({
    initialConversation: history.active,
    onPersist: history.upsert,
    onNotice: notify,
  });

  useEffect(() => {
    return () => {
      if (toastTimer.current !== null) {
        window.clearTimeout(toastTimer.current);
      }
    };
  }, []);

  useEffect(() => {
    const element = scrollRef.current;
    if (!element) {
      return;
    }
    const handleScroll = () => {
      const distance = element.scrollHeight - element.scrollTop - element.clientHeight;
      stickToBottomRef.current = distance < 120;
    };
    element.addEventListener("scroll", handleScroll, { passive: true });
    return () => element.removeEventListener("scroll", handleScroll);
  }, []);

  useEffect(() => {
    const element = scrollRef.current;
    if (!element) {
      return;
    }
    if (chat.messages.length === 0) {
      element.scrollTop = 0;
      return;
    }
    if (!stickToBottomRef.current) {
      return;
    }
    element.scrollTop = element.scrollHeight;
  }, [chat.messages]);

  useEffect(() => {
    inputRef.current?.focus();
  }, []);

  function handleNew() {
    chat.reset();
    history.startNew();
    stickToBottomRef.current = true;
    setSidebarOpen(false);
    window.setTimeout(() => inputRef.current?.focus(), 0);
  }

  function handleSelect(sessionId: string) {
    history.select(sessionId);
    stickToBottomRef.current = true;
    setSidebarOpen(false);
  }

  async function handleCopy(text: string) {
    try {
      if (!navigator.clipboard?.writeText) {
        throw new Error("Clipboard API unavailable");
      }
      await navigator.clipboard.writeText(text);
      notify("Respuesta copiada al portapapeles.");
    } catch {
      notify("No fue posible copiar la respuesta.", "error");
    }
  }

  function handleShowScope() {
    notify(
      "Las respuestas usan únicamente las hojas de vida indexadas. Si un dato no consta, se indica explícitamente.",
    );
  }

  const lastQuestion = [...chat.messages].reverse().find((message) => message.role === "user");
  const title =
    history.active?.title ?? (lastQuestion ? truncate(lastQuestion.content, 70) : "Nueva consulta");
  const citedCvs = chat.messages.flatMap((message) => citedSources(message));

  return (
    <>
      <AppShell
        sidebarOpen={sidebarOpen}
        onCloseSidebar={() => setSidebarOpen(false)}
        sidebar={
          <Sidebar
            recent={history.conversations}
            activeSessionId={history.activeId}
            onNewConversation={handleNew}
            onSelectConversation={handleSelect}
            citedSources={citedCvs}
            corpusLabel={CORPUS_LABEL}
            open={sidebarOpen}
            onNavigate={() => setSidebarOpen(false)}
          />
        }
        topbar={
          <Topbar
            title={title}
            corpusLabel={CORPUS_LABEL}
            onOpenSidebar={() => setSidebarOpen(true)}
            onShowScope={handleShowScope}
          />
        }
      >
        <ChatWorkspace
          messages={chat.messages}
          sources={chat.sources}
          busy={chat.busy}
          draft={chat.draft}
          scrollRef={scrollRef}
          inputRef={inputRef}
          corpusLabel={CORPUS_LABEL}
          onDraftChange={chat.setDraft}
          onSubmit={() => {
            void chat.send();
          }}
          onStop={chat.stop}
          onExample={(question) => {
            void chat.send(question);
          }}
          onCopy={(text) => {
            void handleCopy(text);
          }}
          onRetry={() => {
            void chat.retry();
          }}
        />
      </AppShell>
      <p className="sr-only" role="status">
        {chat.busy ? "Generando respuesta" : ""}
      </p>
      <Toast message={toast?.message ?? null} tone={toast?.tone} />
    </>
  );
}
