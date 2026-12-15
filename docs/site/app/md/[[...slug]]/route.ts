import { pageMarkdown, normalizeLang } from "@/lib/export";

export async function GET(req: Request, { params }: { params: Promise<{ slug?: string[] }> }) {
  const { slug } = await params;
  const lang = normalizeLang(new URL(req.url).searchParams.get("lang"));
  const md = pageMarkdown((slug ?? []).join("/"), lang);
  if (!md) return new Response("Not found\n", { status: 404, headers: { "content-type": "text/plain" } });
  return new Response(md, { headers: { "content-type": "text/markdown; charset=utf-8", vary: "accept" } });
}
