import { Component, type ErrorInfo, type ReactNode } from "react";
import styles from "./ErrorBoundary.module.css";

export type ErrorBoundaryProps = {
  children: ReactNode;
};

type ErrorBoundaryState = {
  hasError: boolean;
};

/**
 * Catches render errors so a broken component cannot blank the whole app.
 *
 * React only supports error boundaries as class components. The fallback keeps
 * the layout usable and offers a full reload, which is enough for a local
 * single-page client.
 */
export class ErrorBoundary extends Component<ErrorBoundaryProps, ErrorBoundaryState> {
  state: ErrorBoundaryState = { hasError: false };

  static getDerivedStateFromError(): ErrorBoundaryState {
    return { hasError: true };
  }

  componentDidCatch(error: Error, info: ErrorInfo): void {
    console.error("Error de render no controlado", error, info.componentStack);
  }

  render(): ReactNode {
    if (this.state.hasError) {
      return (
        <div className={styles.fallback} role="alert">
          <h1 className={styles.title}>Algo salió mal</h1>
          <p className={styles.text}>
            La interfaz encontró un error inesperado. Recarga la página para volver a
            empezar.
          </p>
          <button
            type="button"
            className={styles.action}
            onClick={() => window.location.reload()}
          >
            Recargar
          </button>
        </div>
      );
    }
    return this.props.children;
  }
}
