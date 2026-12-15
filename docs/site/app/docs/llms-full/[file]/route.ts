import { groupFullText, normalizeLang } from "@/lib/export";
export async function GET(req: Request, { params }: { params: Promise<{ file: string }> }) {
  const { file } = await params;
  const lang = normalizeLang(new URL(req.url).searchParams.get("lang"));
  const txt = groupFullText(file.replace(/\.txt$/, ""), lang);
  if (!txt) return new Response("Not found\n", { status: 404 });
  return new Response(txt, { headers: { "content-type": "text/plain; charset=utf-8" } });
}
