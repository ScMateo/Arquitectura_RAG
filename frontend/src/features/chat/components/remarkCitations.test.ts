import { describe, expect, it } from "vitest";

import { remarkCitations } from "./remarkCitations";

type TreeNode = {
  type: string;
  value?: string;
  url?: string;
  children?: TreeNode[];
};

function treeWith(text: string): TreeNode {
  return {
    type: "root",
    children: [{ type: "paragraph", children: [{ type: "text", value: text }] }],
  };
}

function flatten(node: TreeNode): TreeNode[] {
  return [node, ...(node.children ?? []).flatMap(flatten)];
}

const URLS = ["https://cv/1", "https://cv/2"];

describe("remarkCitations", () => {
  it("links ascii citation markers to their source", () => {
    const tree = treeWith("dato uno [1] y dato dos [2]");

    remarkCitations(URLS)(tree as never);

    const links = flatten(tree).filter((node) => node.type === "link");
    expect(links.map((link) => link.url)).toEqual(URLS);
  });

  it("links full-width and line-range markers from some providers", () => {
    const tree = treeWith("primero 【1】 segundo 【2†L1-L4】");

    remarkCitations(URLS)(tree as never);

    const links = flatten(tree).filter((node) => node.type === "link");
    expect(links.map((link) => link.url)).toEqual(URLS);
    expect(links.map((link) => link.children?.[0]?.value)).toEqual([
      "【1】",
      "【2†L1-L4】",
    ]);
  });

  it("leaves markers without a matching source untouched", () => {
    const tree = treeWith("sin fuente [9]");

    remarkCitations(URLS)(tree as never);

    expect(flatten(tree).some((node) => node.type === "link")).toBe(false);
  });
});
