import { allPages, loadPage, pageUrl, SITE } from "@/lib/content";
import { indexPage, search } from "@/lib/search";

function buildIndex() {
  return allPages().flatMap(({ path }) => {
    const page = loadPage(path)!;
    return indexPage({ title: page.fm.title, url: SITE.origin + pageUrl(path), body: page.body });
  });
}

let index: ReturnType<typeof buildIndex>;

export function GET(request: Request) {
  const query = new URL(request.url).searchParams.get("q")?.trim();
  if (!query || query.length > 300) {
    return Response.json({ error: "Supply q with 1 to 300 characters." }, { status: 400 });
  }
  index ??= buildIndex();
  return Response.json({ results: search(index, query) });
}
