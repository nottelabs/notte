import { NextRequest, NextResponse } from "next/server";

import legacy from "./content/redirects.json";
import { CONSENT_COOKIE, needsConsent, posthogProxyTarget } from "./lib/posthog";

const redirects = new Map<string, string>(Object.entries(legacy));

const prefixes = [...redirects].filter(([key]) => key.endsWith("/:slug*"))
  .map(([key, target]) => ({ prefix: key.slice(0, -7), target }));

function prefersMarkdown(accept: string) {
  const types = new Map<string, number>();
  for (const entry of accept.toLowerCase().split(",")) {
    const [type, ...params] = entry.split(";").map(part => part.trim());
    const q = Number(params.find(param => param.startsWith("q="))?.slice(2) ?? 1);
    if (q >= 0 && q <= 1) types.set(type, q);
  }
  return (types.get("text/markdown") ?? 0) > (types.get("text/html") ?? 0);
}

export function proxy(req: NextRequest) {
  // PostHog analytics, forwarded without this site's cookies (lib/posthog.ts).
  const posthog = posthogProxyTarget(req.url, req.headers);
  if (posthog) return NextResponse.rewrite(posthog.url, { request: { headers: posthog.headers } });

  const { pathname, search } = req.nextUrl;
  if (pathname === "/docs/sitemap.md" || pathname === "/docs/llms-full.txt" ||
      (pathname.startsWith("/docs/llms-full/") && pathname !== "/docs/llms-full/data-anything.txt")) return NextResponse.next();
  const wantsMd = pathname.endsWith(".md");
  const accept = req.headers.get("accept") ?? "";
  const negotiated = !wantsMd && prefersMarkdown(accept);
  const key = wantsMd ? pathname.slice(0, -3) : pathname;
  const target = redirects.get(key) ?? prefixes.find(({ prefix }) => key === prefix || key.startsWith(prefix + "/"))?.target;
  if (target) {
    const url = new URL(target, req.url);
    if (target.startsWith("/docs")) {
      if (wantsMd || negotiated) url.pathname += ".md";
      url.search = search;
    }
    return NextResponse.redirect(url);
  }
  if (!pathname.startsWith("/docs")) return NextResponse.next();


  if (["/docs/data/anything", "/docs/data/anything.md", "/docs/llms-full/data-anything.txt"].includes(pathname)) {
    return NextResponse.redirect("https://anything.notte.cc/docs");
  }

  if (pathname === "/docs/get-started/about-notte" || pathname === "/docs/get-started/about-notte.md") {
    return NextResponse.redirect(new URL((pathname.endsWith(".md") ? "/docs.md" : "/docs") + search, req.url), 308);
  }

  if (pathname === "/docs/reference/typescript/client" || pathname === "/docs/reference/typescript/client.md") {
    const suffix = pathname.endsWith(".md") ? ".md" : "";
    return NextResponse.redirect(new URL(`/docs/reference/typescript${suffix}${search}`, req.url), 308);
  }

  if (pathname === "/docs/observability/embed" || pathname === "/docs/observability/embed.md") {
    return NextResponse.redirect(new URL(`/docs/embed${pathname.endsWith(".md") ? ".md" : ""}${search}`, req.url), 308);
  }

  const legacyAgent = pathname.match(/^\/docs\/integrations\/claude-code-ai-agents(\.md)?$/);
  if (legacyAgent) {
    return NextResponse.redirect(new URL(`/docs/integrations/claude-code${legacyAgent[1] ?? ""}${search}`, req.url), 308);
  }

  if (!wantsMd && !negotiated) {
    // Read by components/Analytics.tsx: the docs have no cookie banner, so
    // only visitors whose country needs none are tracked.
    const response = NextResponse.next();
    const consent = needsConsent(req.headers.get("x-vercel-ip-country")) ? "true" : "false";
    if (req.cookies.get(CONSENT_COOKIE)?.value !== consent) {
      response.cookies.set(CONSENT_COOKIE, consent, { path: "/", secure: true, sameSite: "lax" });
    }
    return response;
  }

  const page = (wantsMd ? pathname.slice(0, -3) : pathname).replace(/^\/docs\/?/, "");
  const url = req.nextUrl.clone();
  url.pathname = `/md/${page}`;
  url.search = search;
  return NextResponse.rewrite(url);
}

export const config = { matcher: ["/((?!_next/|api/|logos/|favicons/|md/).*)"] };
