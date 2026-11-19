import type { Link, Node, Root, Text } from "mdast";

/**
 * Citation markers accepted by the renderer.
 *
 * The model normally emits `[1]`, but some providers use full-width brackets
 * (`【1】`) or append a line range (`【1†L1-L4】`); both are linked the same way.
 */
const CITATION = /(?:\[|【)\s*(\d+)(?:\s*†[^\]】]*)?\s*(?:\]|】)/g;

/** Node types whose children must not be rewritten as citations. */
const SKIP = new Set([
  "code",
  "inlineCode",
  "html",
  "image",
  "imageReference",
  "link",
  "linkReference",
]);

type ParentNode = Node & { children?: Node[] };

function textNode(value: string): Text {
  return { type: "text", value };
}

function citationLink(marker: string, url: string): Link {
  return {
    type: "link",
    url,
    title: null,
    children: [textNode(marker)],
  };
}

function splitText(value: string, urls: string[]): Node[] {
  const parts: Node[] = [];
  let cursor = 0;
  for (const match of value.matchAll(CITATION)) {
    const index = Number(match[1]);
    const url = urls[index - 1];
    const start = match.index ?? 0;
    if (!url) {
      continue;
    }
    if (start > cursor) {
      parts.push(textNode(value.slice(cursor, start)));
    }
    parts.push(citationLink(match[0], url));
    cursor = start + match[0].length;
  }
  if (parts.length === 0) {
    return [textNode(value)];
  }
  if (cursor < value.length) {
    parts.push(textNode(value.slice(cursor)));
  }
  return parts;
}

function rewrite(parent: ParentNode, urls: string[]): void {
  const children = parent.children;
  if (!children) {
    return;
  }
  const next: Node[] = [];
  for (const child of children) {
    if (child.type === "text") {
      next.push(...splitText((child as Text).value, urls));
      continue;
    }
    if (!SKIP.has(child.type)) {
      rewrite(child as ParentNode, urls);
    }
    next.push(child);
  }
  parent.children = next;
}

/**
 * Remark plugin that turns `[n]` markers into links to the cited CV.
 *
 * The model sees the context numbered `[1]..[n]` and the backend returns the
 * sources in the same order, so marker `n` maps to `urls[n - 1]`. Markers
 * without a matching source are left untouched.
 *
 * Args:
 *   urls: Source URLs ordered like the context sent to the model.
 */
export function remarkCitations(urls: string[]) {
  return (tree: Node): void => {
    rewrite(tree as Root, urls);
  };
}
