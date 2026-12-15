import { BrandLogo } from "@/components/BrandLogo";
import { logoForPage } from "@/lib/logos";
import Image from "next/image";
import Link from "next/link";
import { notFound } from "next/navigation";
import { ChevronRight, Terminal } from "lucide-react";
import { allPages, loadPage, pageUrl, SITE } from "@/lib/content";
import { FunctionRun } from "@/components/FunctionRun";
import { ViewerModes } from "@/components/ViewerModes";
import { Overview } from "@/components/Overview";
import { extractToc, renderMarkdown } from "@/lib/markdown";
import { Toc } from "@/components/Toc";
import { PageActions } from "@/components/PageActions";
import { DocEnhancer } from "@/components/DocEnhancer";

const overviewLabels: Record<string, string> = {
  "choose-how-to-control-a-browser": "Control a browser",
  "embed-browsers-in-your-app": "Embed in app",
};

type Props = { params: Promise<{ slug?: string[] }> };

export function generateStaticParams() {
  return allPages().map((p) => ({ slug: p.path ? p.path.split("/") : [] }));
}

export async function generateMetadata({ params }: Props) {
  const { slug } = await params;
  const page = loadPage((slug ?? []).join("/"));
  if (!page) return {};
  return {
    title: page.path === "" ? { absolute: page.fm.title } : page.fm.title,
    description: page.fm.description,
    alternates: { canonical: SITE.origin + pageUrl(page.path), types: { "text/markdown": `${SITE.origin}${pageUrl(page.path)}.md` } },
  };
}

export default async function DocPage({ params }: Props) {
  const { slug } = await params;
  const path = (slug ?? []).join("/");
  const page = loadPage(path);
  if (!page) notFound();
  const { html, toc } = path ? await renderMarkdown(page.body, path === "reference/api" || path.startsWith("reference/api/")) : { html: "", toc: extractToc(page.body) };
  const introEnd = path === "functions" ? html.indexOf("<h2") : -1;
  const related = (page.fm.related ?? []).map((r) => loadPage(r)).filter((r) => r !== null);
  const isRest = path.startsWith("reference/api/");
  const section = isRest ? "REST APIs" : page.group?.title ?? (page.tab.id === "docs" ? null : page.tab.label);
  const crumbs = [section, page.path ? (section === page.fm.title ? page.title : page.fm.title) : null].filter(Boolean);
  const navItems = path ? toc : toc.map(item => ({ ...item, text: overviewLabels[item.id] ?? item.text }));
  const allToc = related.length ? [...navItems, { depth: 2 as const, text: "Next steps", id: "next-steps" }] : navItems;

  return (
    <div className="page">
      <article data-guide={path} className={isRest ? "article rest-page" : path ? "article" : "article docs-home"}>
        {path === "" && (
          <Image
            className="overview-art"
            src="/hibiscus.webp"
            alt=""
            width={4500}
            height={1500}
            sizes="(max-width: 752px) calc(100vw - 32px), 720px"
            quality={90}
            priority
          />
        )}
        {crumbs.length > 0 && (
          <div className="crumbs">
            {crumbs.map((c, i) => (
              <span key={i}>
                {i > 0 && <ChevronRight size={12} aria-hidden />}
                {c}
              </span>
            ))}
          </div>
        )}
        <h1>
          {path === "cli" ? <Terminal size="0.84em" aria-hidden /> : <BrandLogo file={logoForPage(path)} />}
          {page.fm.title}
        </h1>
        <PageActions mdUrl={`${pageUrl(path)}.md`} agentPrompt={SITE.agentPrompt} />
        {path === "embed/modes" && <ViewerModes />}
        {introEnd > 0 && (
          <>
            <div className="prose" dangerouslySetInnerHTML={{ __html: html.slice(0, introEnd) }} />
            <FunctionRun />
          </>
        )}
        {path ? <div className="prose" dangerouslySetInnerHTML={{ __html: introEnd > 0 ? html.slice(introEnd) : html }} />
          : <Overview body={page.body} toc={toc} />}
        {related.length > 0 && (
          <section className="next-steps">
            <h2 id="next-steps">Next steps</h2>
            <ul>
              {related.map((r) => (
                <li key={r.path}>
                  <Link href={pageUrl(r.path)}><BrandLogo file={logoForPage(r.path)} />{r.fm.title}</Link>
                  <span>{r.fm.description}</span>
                </li>
              ))}
            </ul>
          </section>
        )}
        <footer className="page-foot">
          {page.fm.reviewed && <span>Reviewed {page.fm.reviewed}</span>}
          <a href={`${pageUrl(path)}.md`}>Markdown</a>
          <a href="/docs/sitemap.md">Sitemap</a>
          <a href="/llms.txt">llms.txt</a>
        </footer>
      </article>
      {!isRest && <Toc items={allToc} />}
      {path && <DocEnhancer key={path} />}
    </div>
  );
}
