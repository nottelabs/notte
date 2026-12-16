import { sitemapMarkdown } from "@/lib/export";
export const dynamic = "force-static";
export function GET() {
  return new Response(sitemapMarkdown(), { headers: { "content-type": "text/markdown; charset=utf-8" } });
}
