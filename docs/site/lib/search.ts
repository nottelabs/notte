import GithubSlugger from "github-slugger";
import { toString } from "mdast-util-to-string";
import remarkParse from "remark-parse";
import { unified } from "unified";

type Page = { title: string; url: string; body: string };
const parser = unified().use(remarkParse);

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
  for (const node of parser.parse(body).children) {
    if (node.type !== "heading") continue;
    const heading = toString(node);
    const anchor = slugger.slug(heading);
    if (node.depth <= 3 && node.position) {
      sections.push({ title: title + " › " + heading, url: url + "#" + anchor, start: node.position.start.offset! });
    }
  }
  return sections.map((section, i) => {
    const text = body.slice(section.start, sections[i + 1]?.start).trim();
    return { title: section.title, url: section.url, text, heading: words(section.title), body: words(text) };
  }).filter(section => section.text);
}

export function search(index: ReturnType<typeof indexPage>, query: string) {
  const terms = [...words(query).keys()].filter(term => !filler.has(term)).slice(0, 12);
  if (!terms.length) return [];
  const matches = index.map(section => {
    let score = 0;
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
