import { fullText, normalizeLang } from "@/lib/export";
export function GET(req: Request) {
  const lang = normalizeLang(new URL(req.url).searchParams.get("lang"));
  return new Response(fullText(lang), { headers: { "content-type": "text/plain; charset=utf-8" } });
}
