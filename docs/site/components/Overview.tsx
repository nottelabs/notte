import { BrandLogo } from "@/components/BrandLogo";
import { logoForPage } from "@/lib/logos";
import Link from "next/link";
import { ArrowUpRight, ChevronRight, MousePointerClick, Sparkles, Bot, Terminal,
  Download, SquareAsterisk, Video, FolderDown, History, SquareFunction, Clock,
  LockKeyhole, MousePointer2, AppWindow, PanelsTopLeft, Scaling, Wrench, CircleHelp, Mail, type LucideIcon } from "lucide-react";
import { unified } from "unified";
import remarkParse from "remark-parse";
import { toString } from "mdast-util-to-string";
import { parseMeta, renderMarkdown, type TocItem } from "@/lib/markdown";
import { Starter } from "./Starter";

const icons: Record<string, LucideIcon> = {
 "control/browser-controls": MousePointerClick,
  "control/ai-actions": Sparkles, integrations: Bot, cli: Terminal, data: Download,
  "logins/profiles": SquareAsterisk, "observability/live-view": Video, "sessions/files": FolderDown,
  "observability/recordings": History, "functions/deploy": SquareFunction, "functions/schedules": Clock,
  embed: AppWindow, "embed/modes": PanelsTopLeft, "embed/viewports": Scaling, "embed/personal-agents": Bot,
  troubleshooting: Wrench, faq: CircleHelp, "mailto:support@notte.cc": Mail,
};

// Keep the visible overview and the agent-facing Markdown on one source.
export async function Overview({ body, toc }: { body: string; toc: TocItem[] }) {
  const nodes = unified().use(remarkParse).parse(body).children;
  const intro = await renderMarkdown(body.split("\n## ")[0]);
  const notes = nodes.find((n) => n.type === "list");
  const lines = body.split("\n");
  const examples = await Promise.all(nodes.filter((n) => n.type === "code").map(async (node) => {
    const label = parseMeta(node.meta).tab;
    const note = notes?.children.find((item) => toString(item).startsWith(label));
    const line = note?.position?.start.line;
    const instructions = line && lines[line - 1].replace(/^- \*\*.*?\*\* /, "");
    const code = await renderMarkdown("```" + node.lang + "\n" + node.value + "\n```");
    return { label, code: node.value, html: code.html, note: (await renderMarkdown(instructions || "")).html };
  }));
  const groups = nodes.filter((n) => n.type === "list").slice(1);
  return (
    <div className="prose overview">
      <div className="overview-intro" dangerouslySetInnerHTML={{ __html: intro.html }} />
      <h2 id={toc[0].id}>{toc[0].text}</h2>
      <Starter examples={examples} />
      {groups.map((group, i) => {
        const heading = toc[i + 1];
        const embed = heading.id === "embed-browsers-in-your-app";
        const compact = embed || heading.id === "popular-guides";
        return (
          <section key={heading.id}>
            <h2 id={heading.id}>{heading.text}</h2>
            <div className={compact ? "overview-links compact-links" : "overview-links"}>
              {embed && (
                <div className="embed-preview" aria-hidden="true">
                  <div className="embed-window">
                    <div><LockKeyhole size={11} />notte.cc</div>
                    <span><MousePointer2 size={21} fill="currentColor" />Agent</span>
                  </div>
                </div>
              )}
              {group.children.map((item) => {
                const paragraph = item.children[0];
                if (paragraph.type !== "paragraph") return null;
                const link = paragraph.children.find((n) => n.type === "link");
                if (!link) return null;
                const title = toString(link.children[0]);
                const detail = toString(link).slice(title.length).trim();
                const logo = logoForPage(link.url);
                const Icon = icons[link.url.replace(/^\/docs\//, "")] ?? ArrowUpRight;
                return (
                  <Link href={link.url} key={link.url} aria-label={compact ? toString(link) : undefined}>
                    <span className="overview-icon">
                      {logo
                        ? <BrandLogo file={logo} />
                        : <Icon size={17} strokeWidth={1.8} aria-hidden />}
                    </span>
                    <span><strong>{title}</strong>{!compact && detail}</span>
                    <ChevronRight className="guide-arrow" size={15} aria-hidden />
                  </Link>
                );
              })}
            </div>
          </section>
        );
      })}
    </div>
  );
}
