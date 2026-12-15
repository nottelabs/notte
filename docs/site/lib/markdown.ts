import { logoProps, logoForLink } from "./logos";
import { unified } from "unified";
import remarkParse from "remark-parse";
import remarkGfm from "remark-gfm";
import remarkRehype from "remark-rehype";
import rehypeSlug from "rehype-slug";
import rehypeStringify from "rehype-stringify";
import rehypeShiki from "@shikijs/rehype";
import { visit, SKIP } from "unist-util-visit";
import GithubSlugger from "github-slugger";
import { toString } from "mdast-util-to-string";

export type TocItem = { depth: 2 | 3; text: string; id: string };

/** Parse `tab=Python file=x.py` style meta into a record. */
export function parseMeta(meta: string | null | undefined): Record<string, string> {
  const out: Record<string, string> = {};
  if (!meta) return out;
  for (const m of meta.matchAll(/(\w+)=("([^"]*)"|\S+)/g)) out[m[1]] = m[3] ?? m[2];
  return out;
}

/* eslint-disable @typescript-eslint/no-explicit-any */

/** Wrap every code block, and group adjacent `tab=` blocks into one tabbed block. */
function remarkCodeGroups() {
  return (tree: any, file: { data: Record<string, unknown> }) => {
    visit(tree, (parent: any) => {
      if (parent.type === "codeGroup" || parent.type === "codeBlock") return SKIP;
      if (!Array.isArray(parent.children)) return;
      const next: any[] = [];
      let run: any[] = [];
      const flush = () => {
        if (!run.length) return;
        // Guides keep the raw HTTP example available outside the language switcher.
        const curl = !file.data.rest && run.length > 1 && run.find(b => b.data.tab === "cURL");
        if (curl) run = run.filter(b => b !== curl);
        if (run.length > 1 || run[0].data?.tab) {
          next.push({
            type: "codeGroup",
            data: { hName: "div", hProperties: { className: ["code-group"] } },
            children: run,
          });
        } else next.push(...run);
        if (curl) {
          delete curl.data.hProperties["data-tab"];
          next.push({
            type: "curlExample",
            data: { hName: "details", hProperties: { className: ["curl-example"] } },
            children: [
              { type: "summary", data: { hName: "summary" }, children: [{ type: "text", value: "View cURL request" }] },
              curl,
            ],
          });
        }
        run = [];
      };
      for (const child of parent.children) {
        if (child.type === "code") {
          const meta = parseMeta(child.meta);
          const block = {
            type: "codeBlock",
            data: {
              tab: meta.tab,
              hName: "div",
              hProperties: {
                className: ["code-block"],
                ...(meta.tab ? { "data-tab": meta.tab } : {}),
                ...(meta.file ? { "data-file": meta.file } : {}),
                ...(meta.prompt ? { "data-prompt": meta.prompt } : {}),
              },
            },
            children: meta.note ? [
              { type: "note", data: { hName: "p", hProperties: { className: ["tab-note"] } }, children: [{ type: "text", value: meta.note }] },
              child,
            ] : [child],
          };
          if (meta.tab) run.push(block);
          else {
            flush();
            next.push(block);
          }
        } else {
          flush();
          next.push(child);
        }
      }
      flush();
      parent.children = next;
    });
  };
}

/** Pair each REST operation with its request and status tabs before rendering. */
function remarkApiExamples() {
  return (tree: any) => {
    const nodes = tree.children;
    const starts: number[] = [];
    nodes.forEach((n: any, i: number) => {
      if (n.type === "heading" && n.depth === 2 && nodes[i + 1]?.children?.[0]?.type === "inlineCode"
        && /^(GET|POST|PUT|PATCH|DELETE) \//.test(toString(nodes[i + 1]))) starts.push(i);
    });
    const wrap = (name: string, children: any[]) => ({
      type: "apiGroup", data: { hName: "div", hProperties: { className: [name] } }, children,
    });
    for (let i = starts.length - 1; i >= 0; i--) {
      const start = starts[i];
      const section = nodes.slice(start, starts[i + 1]);
      const response = section.findIndex((n: any) => n.type === "codeGroup" && /^\d{3}$/.test(n.children[0].data.tab));
      if (response < 3 || section[response - 2].type !== "codeGroup") continue;
      const [request, , statuses] = section.splice(response - 2, 3);
      statuses.data.hProperties.className.push("response-group");
      nodes.splice(start, section.length + 3, wrap("api-operation", [
        wrap("api-heading", section.slice(0, 2)),
        wrap("api-examples", [request, statuses]),
        wrap("api-fields", section.slice(2)),
      ]));
    }
  };
}

/** GitHub-style alerts: > [!NOTE] */
function remarkCallouts() {
  return (tree: any) => {
    visit(tree, "blockquote", (node: any) => {
      const first = node.children?.[0];
      const text = first?.children?.[0];
      if (first?.type !== "paragraph" || text?.type !== "text") return;
      const m = /^\[!(NOTE|TIP|WARNING|IMPORTANT|CAUTION)\]\s*/.exec(text.value);
      if (!m) return;
      const kind = m[1].toLowerCase();
      text.value = text.value.slice(m[0].length);
      if (!text.value && first.children[1]?.type === "break") first.children.splice(0, 2);
      if (!first.children.length || (first.children.length === 1 && !toString(first).trim()))
        node.children.shift();
      node.data = { hName: "div", hProperties: { className: ["callout", `callout-${kind}`] } };
    });
  };
}

/** Wrap tables for horizontal overflow; mark external links. */
function rehypeTidy() {
  return (tree: any) => {
    visit(tree, "element", (node: any, index: number | undefined, parent: any) => {
      if (node.tagName === "table" && parent && index !== undefined && parent.properties?.className?.[0] !== "table-wrap") {
        // Repeat column names when narrow screens stack comparison rows.
        const headers = node.children.find((n: any) => n.tagName === "thead")
          ?.children.find((n: any) => n.tagName === "tr")
          ?.children.filter((n: any) => n.tagName === "th").map((cell: any) => toString(cell));
        if (headers?.length >= 3) {
          const body = node.children.find((n: any) => n.tagName === "tbody");
          for (const row of body?.children ?? []) {
            row.children?.filter((n: any) => n.tagName === "td").forEach((cell: any, i: number) => {
              cell.properties.dataColumn = headers[i];
            });
          }
        }
        parent.children[index] = {
          type: "element",
          tagName: "div",
          properties: { className: ["table-wrap"] },
          children: [node],
        };
      }
      if (node.tagName === "a" && parent?.tagName === "li" && index === 0) {
        const file = logoForLink(String(node.properties.href));
        if (file && file !== "agents") {
          node.children.unshift({ type: "element", tagName: "img", properties: logoProps(file), children: [] });
        }
      }
      const METHOD = /^(GET|POST|PUT|PATCH|DELETE)$/;
      const textOf = (n: any): string => (n.type === "text" ? n.value : (n.children ?? []).map(textOf).join(""));
      // method cells in endpoint tables
      if (node.tagName === "td" && node.children?.length === 1 && METHOD.test(textOf(node).trim())) {
        const m = textOf(node).trim();
        node.children = [{ type: "element", tagName: "span", properties: { className: ["method", `method-${m.toLowerCase()}`] }, children: [{ type: "text", value: m }] }];
      }
      // a paragraph that is only `POST /path` becomes an endpoint line
      if (node.tagName === "p" && node.children?.length === 1 && node.children[0].tagName === "code") {
        const mm = /^(GET|POST|PUT|PATCH|DELETE)\s+(\S+)$/.exec(textOf(node.children[0]).trim());
        if (mm) {
          node.properties = { className: ["endpoint"] };
          node.children = [
            { type: "element", tagName: "span", properties: { className: ["method-pill", `method-${mm[1].toLowerCase()}`] }, children: [{ type: "text", value: mm[1] }] },
            { type: "element", tagName: "code", properties: {}, children: [{ type: "text", value: mm[2] }] },
          ];
        }
      }
      if (node.tagName === "a" && typeof node.properties?.href === "string" && /^https?:/.test(node.properties.href)) {
        node.properties.target = "_blank";
        node.properties.rel = "noreferrer";
      }
    });
  };
}

export function extractToc(body: string): TocItem[] {
  const tree: any = unified().use(remarkParse).use(remarkGfm).parse(body);
  const slugger = new GithubSlugger();
  const toc: TocItem[] = [];
  visit(tree, "heading", (node: any) => {
    const text = toString(node);
    const id = slugger.slug(text);
    if (node.depth === 2 || node.depth === 3) toc.push({ depth: node.depth, text, id });
  });
  return toc;
}

const processor = unified()
  .use(remarkParse)
  .use(remarkGfm)
  .use(remarkCallouts)
  .use(remarkCodeGroups)
  .use(remarkApiExamples)
  .use(remarkRehype)
  .use(rehypeSlug)
  .use(rehypeShiki, {
    themes: { light: "github-light", dark: "github-dark-dimmed" },
    defaultColor: false,
    langs: ["bash", "shell", "python", "typescript", "javascript", "tsx", "css", "json", "yaml", "toml", "text", "http", "diff"],
    defaultLanguage: "text",
    fallbackLanguage: "text",
  } as any)
  .use(rehypeTidy)
  .use(rehypeStringify);

export async function renderMarkdown(body: string, rest = false) {
  const html = String(await processor.process({ value: body, data: { rest } }));
  return { html, toc: extractToc(body) };
}
