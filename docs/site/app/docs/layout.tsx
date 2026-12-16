import { NAV, SITE, allPages, loadPage, type NavGroup } from "@/lib/content";
import { Shell } from "@/components/Shell";
import spec from "../../../../openapi/openapi.json";

const operations: Record<string, Record<string, { deprecated?: boolean; operationId?: string }>> = spec.paths;

export default function DocsLayout({ children }: { children: React.ReactNode }) {
  // Keep the Markdown pages canonical. Each endpoint row links to its own heading.
  const categories = new Map<string, NavGroup>();
  const deprecated: NavGroup = { id: "rest-deprecated", title: "Deprecated", icon: "", items: [] };
  const index = allPages().flatMap((p) => {
    const page = loadPage(p.path)!;
    const entry = {
      path: p.path,
      title: page.fm.title,
      description: page.fm.description,
      section: p.group ? `${p.tab.label} › ${p.group.title}` : p.tab.label,
    };
    if (p.path === "reference/mcp-tools") {
      const tools = [...page.body.matchAll(/^\| \[`(\w+)`\]\(#(\w+)\) \| (?:Read|Write) \| (.+?) \|$/gm)];
      return [entry, ...tools.map(([, title, anchor, description]) => ({
        path: `${p.path}#${anchor}`, title, description, section: "MCP tools",
      }))];
    }
    if (!p.path.startsWith("reference/api/")) return [entry];
    const rows = [...page.body.matchAll(/^\| (GET|POST|DELETE|PUT|PATCH) \| `([^`]+)` \| \[(.+?)\]\(#([^)]+)\)/gm)];
    if (!rows.length) throw new Error(`Missing endpoint index in ${p.path}`);
    const category: NavGroup = { id: p.path, title: p.title, icon: "", items: [] };
    categories.set(p.path, category);
    const endpoints = rows.map(([, method, route, title, anchor]) => {
      const group = operations[route]?.[method.toLowerCase()]?.deprecated ? deprecated : category;
      group.items.push({ path: p.path, title, anchor, method });
      return {
        path: `${p.path}#${anchor}`, title, description: `${method} ${route}`, section: `REST APIs › ${group.title}`,
      };
    });
    return [{ ...entry, section: category.items.length ? "REST APIs" : "REST APIs › Deprecated" }, ...endpoints];
  });
  const tabs = NAV.tabs.map(tab => ({
    ...tab,
    sections: tab.sections.map(section => section.label === "REST APIs" ? {
      ...section,
      groups: [...categories.values(), deprecated].filter(group => group.items.length),
    } : section),
  }));
  return (
    <Shell tabs={tabs} index={index} consoleUrl={SITE.console}>
      {children}
    </Shell>
  );
}
