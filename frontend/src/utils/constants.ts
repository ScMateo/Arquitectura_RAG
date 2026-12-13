export const INSUFFICIENT_ANSWER =
  "No hay información suficiente en las hojas de vida para responder.";

// Etiqueta mostrada en la cabecera. Se puede cambiar sin recompilar el código
// definiendo VITE_CORPUS_LABEL al construir el frontend (ver .env.example).
export const CORPUS_LABEL =
  import.meta.env.VITE_CORPUS_LABEL?.trim() || "Corpus CvLAC";

export const MAX_RECENT_CONVERSATIONS = 20;

export const STORAGE_KEY = "cvlac.conversations.v1";

export const EXAMPLE_QUESTIONS = [
  "¿Qué investigadores han trabajado en educación?",
  "¿Qué proyectos se han desarrollado sobre medio ambiente?",
  "¿Quién ha investigado sobre salud pública?",
  "¿Qué artículos se han publicado sobre biodiversidad?",
];
