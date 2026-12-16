import GithubSlugger from "github-slugger";
import { toString } from "mdast-util-to-string";
import remarkParse from "remark-parse";
import remarkGfm from "remark-gfm";
import { visit } from "unist-util-visit";
import { unified } from "unified";

type Page = { title: string; url: string; body: string };
const parser = unified().use(remarkParse).use(remarkGfm);

const filler = new Set("a an and are can do does for how i in is it meaning of on the to what where with my use using".split(" "));

function words(text: string) {
  const positions = new Map<string, number>();
  for (const match of text.toLowerCase().matchAll(/[\p{L}\p{N}_]+/gu)) {
    const word = match[0];
    if (!positions.has(word)) positions.set(word, match.index);
  }
  return positions;
}

// Use the same heading IDs as the page renderer. Headings inside examples are code.
export function indexPage({ title, url, body }: Page) {
  const slugger = new GithubSlugger();
  const sections = [{ title, url, start: 0 }];
  visit(parser.parse(body), "heading", (node, _, parent) => {
    const heading = toString(node);
    const anchor = slugger.slug(heading);
    if (parent?.type === "root" && node.depth <= 3 && node.position) {
      sections.push({ title: title + " › " + heading, url: url + "#" + anchor, start: node.position.start.offset! });
    }
  });
  return sections.map((section, i) => {
    const text = body.slice(section.start, sections[i + 1]?.start).trim();
    return { title: section.title, url: section.url, text, heading: words(section.title), body: words(text) };
  }).filter(section => section.text);
}

export function search(index: ReturnType<typeof indexPage>, query: string) {
  const method = query.toLowerCase().match(/([\p{L}\p{N}_]+)\s*\(\s*\)/u)?.[1];
  const terms = [...words(query).keys()].filter(term => term === method || !filler.has(term)).slice(0, 12);
  if (!terms.length) return [];
  const matches = index.map(section => {
    let score = method && section.title.toLowerCase().endsWith(" › " + method) ? 4 : 0;
    let matched = 0;
    let first = Infinity;
    for (const term of terms) {
      const at = section.body.get(term) ?? -1;
      if (at < 0 && !section.heading.has(term)) continue;
      matched++;
      if (at >= 0) first = Math.min(first, at);
      if (section.heading.has(term)) score += 3;
      else if (at >= 0) score++;
    }
    return { section, score, matched, first };
  });
  const best = matches.reduce((max, m) => Math.max(max, m.matched), 0);
  return matches.filter(m => m.matched > 0 && m.matched === best).sort((a, b) => b.score - a.score)
    .slice(0, 5).map(({ section, first }) => {
      const start = Number.isFinite(first) ? Math.max(0, first - 240) : 0;
      return { title: section.title, url: section.url, excerpt: section.text.slice(start, start + 1500) };
    });
}
