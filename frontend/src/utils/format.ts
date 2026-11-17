import type { ChatMessage, Source } from "../types/chat";
import { INSUFFICIENT_ANSWER } from "./constants";

const timeFormatter = new Intl.DateTimeFormat("es-CO", {
  hour: "2-digit",
  minute: "2-digit",
});

const shortDateFormatter = new Intl.DateTimeFormat("es-CO", {
  day: "numeric",
  month: "short",
});

export function createId(): string {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return crypto.randomUUID();
  }
  return `id-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
}

export function formatRelativeTime(iso: string, now = new Date()): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) {
    return "";
  }
  const startOfToday = new Date(now.getFullYear(), now.getMonth(), now.getDate());
  const startOfDate = new Date(date.getFullYear(), date.getMonth(), date.getDate());
  const dayDiff = Math.round(
    (startOfToday.getTime() - startOfDate.getTime()) / (24 * 60 * 60 * 1000),
  );
  const time = timeFormatter.format(date);
  if (dayDiff === 0) {
    return `Hoy · ${time}`;
  }
  if (dayDiff === 1) {
    return `Ayer · ${time}`;
  }
  return `${shortDateFormatter.format(date)} · ${time}`;
}

export function pluralize(count: number, singular: string, plural: string): string {
  return `${count} ${count === 1 ? singular : plural}`;
}

export function uniqueSources(sources: Source[]): Source[] {
  const seen = new Set<string>();
  const result: Source[] = [];
  for (const source of sources) {
    const key = source.url || `${source.author}|${source.section}|${source.excerpt}`;
    if (seen.has(key)) {
      continue;
    }
    seen.add(key);
    result.push(source);
  }
  return result;
}

export function isInsufficientAnswer(answer: string): boolean {
  return answer.trim() === INSUFFICIENT_ANSWER;
}

/**
 * Tells whether an assistant message reports insufficient information.
 *
 * The backend sends a structured `sufficient` flag (HU-04-5). Older stored
 * conversations predate that flag, so the exact answer text is still used as a
 * fallback.
 *
 * Args:
 *   message: Assistant message to inspect.
 */
export function isInsufficientMessage(message: ChatMessage): boolean {
  if (message.status !== "complete") {
    return false;
  }
  if (typeof message.sufficient === "boolean") {
    return !message.sufficient;
  }
  return isInsufficientAnswer(message.content);
}

/**
 * Returns the sources that actually support a message.
 *
 * An insufficient answer is not grounded in the corpus, so any retrieved
 * excerpt must not be presented as a citation.
 *
 * Args:
 *   message: Message whose citations are needed.
 */
export function citedSources(message: ChatMessage): Source[] {
  if (isInsufficientMessage(message)) {
    return [];
  }
  return message.sources;
}

export function truncate(text: string, max: number): string {
  if (text.length <= max) {
    return text;
  }
  return `${text.slice(0, max - 1).trimEnd()}…`;
}

export function initials(name: string): string {
  const parts = name
    .trim()
    .split(/\s+/)
    .filter((part) => part.length > 0);
  if (parts.length === 0) {
    return "?";
  }
  if (parts.length === 1) {
    return parts[0].slice(0, 2).toUpperCase();
  }
  return `${parts[0][0]}${parts[parts.length - 1][0]}`.toUpperCase();
}
