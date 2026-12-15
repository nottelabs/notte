import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { globSync, readFileSync } from "node:fs";
import { test } from "node:test";
import ts from "typescript";
import { unified } from "unified";
import remarkParse from "remark-parse";
import { toString } from "mdast-util-to-string";

const parser = unified().use(remarkParse);

function* examples(markdown: string) {
  let heading = "";
  for (const node of parser.parse(markdown).children) {
    if (node.type === "heading") heading = toString(node);
    if (node.type === "code") yield { heading, lang: node.lang, meta: node.meta, code: node.value };
  }
}

test("the Playwright quickstart publishes the live-tested SDK pair", () => {
  const guide = readFileSync("content/docs/get-started/code.md", "utf8");
  const blocks = [...examples(guide)].filter(block =>
    block.heading === "Open a page with Playwright" && block.lang !== "bash"
  );
  assert.deepEqual(blocks.map(block => block.lang), ["python", "typescript"]);
  for (const [i, ext] of ["py", "ts"].entries()) {
    const meta = ext === "py" ? "tab=Python file=first_program.py" : "tab=TypeScript file=first-program.mts";
    assert.equal(blocks[i].meta, meta);
    const source = readFileSync("../src/testers/quickstart/cdp_session." + ext, "utf8");
    assert.equal(blocks[i].code, source.trim(), "Update the " + ext + " quickstart to match its tester");
  }
});

test("Python, JavaScript and TypeScript examples parse without running contributor code", () => {
  const python = [];
  for (const file of globSync("content/docs/**/*.md")) {
    const markdown = readFileSync(file, "utf8");
    for (const { lang, heading, code } of examples(markdown)) {
      if (lang === "python") {
        // Sphinx also uses Python fences for bare method signatures.
        if (file.includes("/reference/python") && /^\w+\((?:\w+: [^\n]*\)|[^\n]*\) -> [^\n]+)$/.test(code.trim())) continue;
        python.push({ file, code });
      } else if (lang && ["typescript", "ts", "tsx", "javascript", "js"].includes(lang)) {
        // TypeDoc includes standalone types and signatures alongside examples.
        if (file.includes("/reference/typescript") && (
          (/^Returns\b/.test(heading) && code === "void") || code.startsWith(heading + "?: ") ||
          /^(?:new |static )?[\w.\[\]]+(?:<.*>)?\(.*\): .*;/m.test(code)
        )) continue;
        const result = ts.transpileModule(code, {
          fileName: "example." + ({ typescript: "ts", javascript: "js" }[lang] ?? lang),
          reportDiagnostics: true,
          compilerOptions: { target: ts.ScriptTarget.ESNext, allowJs: true },
        });
        for (const diagnostic of result.diagnostics ?? []) {
          assert.fail(file + ": " + ts.flattenDiagnosticMessageText(diagnostic.messageText, "\n") + "\n" + code);
        }
      }
    }
  }
  execFileSync("python3", ["-c", `
import ast, json, sys
for example in json.load(sys.stdin):
    ast.parse(example["code"], filename="<" + example["file"] + ">")
`], { input: JSON.stringify(python) });
});
