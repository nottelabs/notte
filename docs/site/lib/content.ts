import fs from "node:fs";
import path from "node:path";
import matter from "gray-matter";
import navJson from "@/content/nav.json";

export const SITE = {
  name: "Notte",
  origin: process.env.SITE_ORIGIN ?? (process.env.VERCEL_ENV === "preview" && process.env.VERCEL_URL
    ? `https://${process.env.VERCEL_URL}`
    : process.env.NODE_ENV === "development" ? "http://localhost:3210" : "https://docs.notte.cc"),
  console: "https://console.notte.cc",
  github: "https://github.com/nottelabs/notte",
  agentPrompt: "Read https://notte.cc/skill.md and follow its setup instructions.",
};

export type NavItem = { title: string; path: string; icon?: string; alias?: boolean; hideInSidebar?: boolean; anchor?: string; method?: string };
export type NavGroup = { id: string; title: string; icon: string; items: NavItem[] };
export type NavLink = { title: string; url: string; icon?: string };
export type NavSection = { label: string | null; items?: NavItem[]; groups?: NavGroup[]; links?: NavLink[] };
export type NavTab = { id: string; label: string; href: string; sections: NavSection[] };

export const NAV = navJson as { tabs: NavTab[] };

export type Frontmatter = {
  title: string;
  description: string;
  type?: string;
  reviewed?: string;
  readFirst?: string[];
  related?: string[];
};

export type PageEntry = {
  path: string;
  title: string;
  tab: NavTab;
  group?: NavGroup;
};

const CONTENT_DIR = path.join(process.cwd(), "content", "docs");

/** Every page in nav order, with its tab and group. */
export function allPages(): PageEntry[] {
  const out: PageEntry[] = [];
  for (const tab of NAV.tabs) {
    for (const section of tab.sections) {
      for (const item of section.items ?? []) if (!item.alias) out.push({ path: item.path, title: item.title, tab });
      for (const group of section.groups ?? [])
        for (const item of group.items) if (!item.alias) out.push({ path: item.path, title: item.title, tab, group });
    }
  }
  // Shared guides keep their first placement for search, static routes and breadcrumbs.
  const seen = new Set<string>();
  return out.filter(({ path }) => {
    if (seen.has(path)) return false;
    seen.add(path);
    return true;
  });
}

export function findPage(p: string): PageEntry | undefined {
  return allPages().find((e) => e.path === p);
}

function fileFor(p: string): string | null {
  const candidates = p === "" ? ["index.md"] : [`${p}.md`, `${p}/index.md`];
  for (const c of candidates) {
    const full = path.join(CONTENT_DIR, c);
    if (fs.existsSync(full)) return full;
  }
  return null;
}

export type LoadedPage = PageEntry & { fm: Frontmatter; body: string; exists: boolean };

export function loadPage(p: string): LoadedPage | null {
  const entry = findPage(p);
  if (!entry) return null;
  const file = fileFor(p);
  if (!file) {
    return {
      ...entry,
      exists: false,
      fm: { title: entry.title, description: "This page has not been written yet." },
      body: "> [!NOTE]\n> This page has not been written yet.\n",
    };
  }
  const { data, content } = matter(fs.readFileSync(file, "utf8"));
  if (data.reviewed instanceof Date) data.reviewed = data.reviewed.toISOString().slice(0, 10);
  return {
    ...entry,
    exists: true,
    fm: { title: entry.title, description: "", ...(data as Partial<Frontmatter>) } as Frontmatter,
    body: content.replace(/^\s*#\s+.+\n/, "").trim() + "\n",
  };
}

export function pageUrl(p: string) {
  return p === "" ? "/docs" : `/docs/${p}`;
}

/** Groups used for /docs/llms-full/<id>.txt, in nav order. */
export function fullTextGroups() {
  const groups: { id: string; title: string; tab: NavTab; pages: string[] }[] = [];
  for (const tab of NAV.tabs)
    for (const section of tab.sections) {
      for (const group of section.groups ?? [])
        groups.push({
          id: group.id,
          title: `${section.label ?? tab.label}: ${group.title}`,
          tab,
          pages: group.items.map((i) => i.path),
        });
    }
  return groups;
}
