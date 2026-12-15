import { SITE, LoadedPage, loadPage, pageUrl, allPages, fullTextGroups, NAV } from "./content";
import { parseMeta } from "./markdown";

const LANGS: Record<string, string[]> = {
  python: ["python"],
  typescript: ["typescript", "javascript", "node"],
  curl: ["curl"],
};

export function normalizeLang(lang: string | null): string | null {
  if (!lang) return null;
  const l = lang.toLowerCase();
  if (l === "ts" || l === "js" || l === "node" || l === "javascript") return "typescript";
  if (l === "py") return "python";
  if (l === "bash" || l === "http") return "curl";
  return LANGS[l] ? l : null;
}

type Seg = { kind: "text"; lines: string[] } | { kind: "code"; fence: string; info: string; tab?: string; note?: string; lines: string[] };

function segments(body: string): Seg[] {
  const segs: Seg[] = [];
  const lines = body.split("\n");
  let i = 0;
  let text: string[] = [];
  const pushText = () => {
    if (text.length) segs.push({ kind: "text", lines: text });
    text = [];
  };
  while (i < lines.length) {
    const m = /^(\s*)(`{3,}|~{3,})(.*)$/.exec(lines[i]);
    if (m) {
      pushText();
      const fence = m[2];
      const info = m[3].trim();
      const [lang, ...rest] = info.split(/\s+/);
      const meta = parseMeta(rest.join(" "));
      const code: string[] = [];
      i++;
      while (i < lines.length && !new RegExp(`^\\s*${fence[0]}{${fence.length},}\\s*$`).test(lines[i])) code.push(lines[i++]);
      i++;
      const cleanInfo = [lang, meta.file ? `file=${meta.file}` : ""].filter(Boolean).join(" ");
      segs.push({ kind: "code", fence, info: cleanInfo, tab: meta.tab, note: meta.note, lines: code });
      continue;
    }
    text.push(lines[i++]);
  }
  pushText();
  return segs;
}

/** The page body as agent-facing Markdown: tabs become labelled blocks, `?lang=` keeps one language. */
export function exportBody(body: string, lang: string | null): string {
  // The overview pairs each setup tab with a labelled instruction below it.
  if (lang && body.includes("## Start in one step")) {
    body = body.replace(/^- \*\*(Python|TypeScript)\*\* .+$/gm, (line, label) =>
      normalizeLang(label) === lang ? line : ""
    );
  }
  const segs = segments(body);
  const out: string[] = [];
  for (let k = 0; k < segs.length; k++) {
    const s = segs[k];
    if (s.kind === "text") {
      // drop blank-only separators between two tabbed blocks of the same group
      const prev = segs[k - 1];
      const next = segs[k + 1];
      const blank = s.lines.every((l) => !l.trim());
      if (blank && prev?.kind === "code" && prev.tab && next?.kind === "code" && next.tab) {
        out.push("");
        continue;
      }
      out.push(s.lines.join("\n").replace(/\]\((\/docs[^)#\s]*)(#[^)\s]*)?\)/g, (_m, p, h = "") => `](${SITE.origin}${p}${h})`));
      continue;
    }
    if (s.tab) {
      const tabLang = normalizeLang(s.tab);
      if (lang && tabLang && tabLang !== lang) continue;
      if (!lang || !tabLang) out.push(`**${s.tab}**\n`);
    }
    if (s.note) out.push(s.note + "\n");
    out.push(`${s.fence}${s.info}\n${s.lines.join("\n")}\n${s.fence}`);
  }
  return out.join("\n").replace(/\n{3,}/g, "\n\n").trim() + "\n";
}

export function frontmatterFor(page: LoadedPage): string {
  const url = `${SITE.origin}${pageUrl(page.path)}`;
  const y = (v: string) => (/[:#\-]|^\s|\s$/.test(v) ? JSON.stringify(v) : v);
  const list = (ps?: string[]) =>
    ps && ps.length ? "\n" + ps.map((p) => `  - ${SITE.origin}${pageUrl(p)}.md`).join("\n") : " []";
  return [
    "---",
    `site: notte`,
    `collection: ${page.tab.id}`,
    `canonical_url: ${url}`,
    `markdown_url: ${url}.md`,
    `title: ${y(page.fm.title)}`,
    `description: ${y(page.fm.description)}`,
    `type: ${page.fm.type ?? "guide"}`,
    page.fm.reviewed ? `reviewed: ${page.fm.reviewed}` : null,
    `prerequisites:${list(page.fm.readFirst)}`,
    `related:${list(page.fm.related)}`,
    `agent_setup: https://notte.cc/skill.md`,
    `docs_index: ${SITE.origin}/docs/sitemap.md`,
    "---",
  ]
    .filter((l) => l !== null)
    .join("\n");
}

export function pageMarkdown(p: string, lang: string | null, withFrontmatter = true): string | null {
  const page = loadPage(p);
  if (!page) return null;
  const parts = [];
  if (withFrontmatter) parts.push(frontmatterFor(page), "");
  parts.push(`# ${page.fm.title}`, "", exportBody(page.body, lang).trim());
  if (page.fm.related?.length) {
    parts.push("", "## Next steps", "");
    for (const r of page.fm.related) {
      const rp = loadPage(r);
      if (rp) parts.push(`- [${rp.fm.title}](${SITE.origin}${pageUrl(r)}.md): ${rp.fm.description}`);
    }
  }
  return parts.join("\n") + "\n";
}

function sizeKb(s: string) {
  return Math.max(1, Math.round(Buffer.byteLength(s) / 1024));
}

export function groupFullText(id: string, lang: string | null): string | null {
  const g = fullTextGroups().find((x) => x.id === id);
  if (!g) return null;
  const docs = g.pages.map((p) => pageMarkdown(p, lang, false)).filter(Boolean);
  return [`# ${g.title}`, "", `Source: ${SITE.origin}/docs/sitemap.md`, "", ...docs.map((d) => `---\n\n${d}`)].join("\n");
}

export function fullText(lang: string | null): string {
  return allPages()
    .map((p) => pageMarkdown(p.path, lang, false))
    .filter(Boolean)
    .join("\n---\n\n");
}

export function sitemapMarkdown(): string {
  const lines = [
    "# Notte docs sitemap",
    "",
    "Every page of the Notte docs, by section and group, with a one-sentence summary and the pages to read first. Each link is the page's Markdown version.",
    "",
  ];
  const line = (p: string) => {
    const page = loadPage(p)!;
    const rf = page.fm.readFirst?.length
      ? " Read first: " + page.fm.readFirst.map((r) => `[${loadPage(r)?.fm.title ?? r}](${SITE.origin}${pageUrl(r)}.md)`).join(", ") + "."
      : "";
    return `- [${page.fm.title}](${SITE.origin}${pageUrl(p)}.md): ${page.fm.description}${rf}`;
  };
  for (const tab of NAV.tabs)
    for (const s of tab.sections) {
      const label = s.label ? `${tab.label}: ${s.label}` : tab.label;
      const ext = (s.links ?? []).map((l) => `- [${l.title}](${l.url}) (external)`);
      if (s.items?.length || ext.length) lines.push(`## ${label}`, "", ...(s.items ?? []).map((i) => line(i.path)), ...ext, "");
      for (const g of s.groups ?? []) {
        lines.push(`## ${label}: ${g.title}`, "", ...g.items.map((i) => line(i.path)), "");
        const ft = groupFullText(g.id, null) ?? "";
        lines.push(`Full text: [${g.id}.txt](${SITE.origin}/docs/llms-full/${g.id}.txt), ${sizeKb(ft)} KB.`, "");
      }
    }
  return lines.join("\n");
}

export function llmsTxt(): string {
  const o = SITE.origin;
  const groups = fullTextGroups()
    .map((g) => {
      const t = groupFullText(g.id, null) ?? "";
      return `  - [${g.title}](${o}/docs/llms-full/${g.id}.txt): ${g.pages.length} pages, ${sizeKb(t)} KB`;
    })
    .join("\n");
  return `# Notte

> Notte gives AI agents and automation scripts real cloud browsers: sessions with stealth, proxies and CAPTCHA solving, saved logins, live view and recordings, and serverless Functions that turn a browser automation into an API endpoint.

## When to use Notte

- An agent needs a real browser to read pages, click, type, fill forms and sign in, where an HTTP client gets blocked or sees an empty page.
- You run Playwright or Puppeteer and want the browsers in the cloud, with proxies, CAPTCHA solving, recordings and live view.
- A task must stay signed in from one run to the next, with profiles, vaults or personas.
- You want to deploy a browser automation as an API endpoint that runs on a schedule.

## How agents should use Notte

- Research in Markdown. Start from the [docs sitemap](${o}/docs/sitemap.md), and fetch the one page that the task needs. Add \`.md\` to a docs address, or send \`Accept: text/markdown\`. Add \`?lang=python\`, \`typescript\` or \`curl\` to keep one language's code.
- An agent that runs shell commands sets up with the Notte skill: ${SITE.agentPrompt}
- Stop each session when the task ends, because an open session uses browser time.
- Keep the API key in \`NOTTE_API_KEY\`, and never print it or write it into a file.

## Quick reference

- Install: \`pip install notte-sdk\` (Python 3.11+) or \`npm install notte-sdk\` (Node.js 20+)
- Auth header: \`Authorization: Bearer <your-key>\`
- Auth env var: \`NOTTE_API_KEY\`
- API base URL: \`https://api.notte.cc\`

## Start here

- [Set up your agent](${o}/docs/get-started/agent-setup.md)
- [Write Notte code](${o}/docs/get-started/code.md)
- [Troubleshooting](${o}/docs/troubleshooting.md)
- [API conventions](${o}/docs/reference/api.md)

## Documentation

- [Docs sitemap](${o}/docs/sitemap.md): Every docs page with a one-sentence summary and the pages to read first.
- The full text of each sidebar group, in one file that fits in one fetch. Add \`?lang=\` to keep one language.
${groups}
- [docs/llms-full.txt](${o}/docs/llms-full.txt): Every docs page in one file.
`;
}
