import { test } from "node:test";
import assert from "node:assert/strict";
import { indexPage, search } from "../lib/search.ts";

const url = "https://docs.notte.cc/docs/recordings";
const index = indexPage({
  title: "Recordings", url,
  body: "See the session replay.\n\n## Session replay\n\nDownload the video.\n\n```sh\n## example\n```\n\n## Session replay\n\nUse replay_id.",
});

test("search ranks headings, keeps examples intact and links repeated headings", () => {
  assert.equal(search(index, "SESSION replay")[0].url, url + "#session-replay");
  assert.match(search(index, "download")[0].excerpt, /## example/);
  assert.equal(search(index, "replay_id")[0].url, url + "#session-replay-1");
  assert.deepEqual(search(index, "nonexistent"), []);
  assert.deepEqual(search(index, "?!"), []);
});

test("excerpts include a late match without returning the full page", () => {
  const long = indexPage({ title: "API", url, body: "text ".repeat(1000) + "needle" });
  const [result] = search(long, "needle");
  assert.ok(result.excerpt.length <= 1500);
  assert.match(result.excerpt, /needle/);
});

test("question words cannot outweigh the topic or match an unrelated guide", () => {
  const guides = indexPage({ title: "Functions", url, body: "## How do I use a session?\n\nTroubleshooting\n\n## Use it as a webhook\n\nPOST to a function." });
  assert.equal(search(guides, "How do I use a webhook?")[0].url, url + "#use-it-as-a-webhook");
  assert.deepEqual(search(guides, "What is the meaning of zzzqqq?"), []);
});

test("nested headings reserve IDs without splitting the surrounding section", () => {
  const persona = indexPage({ title: "Persona", url,
    body: "## Related types\n\n> ### Related types\n\n## Related types\n\nDeletePersonaResponse",
  });
  assert.equal(persona.length, 2);
  assert.equal(search(persona, "Persona DeletePersonaResponse")[0].url, url + "#related-types-2");
});

test("method calls retain filler words and rank exact method names first", () => {
  const sessions = indexPage({ title: "Sessions", url,
    body: "## Use a session\n\nSession setup\n\n## use\n\nSession.use()",
  });
  for (const query of ["use()", "Session.use()"]) {
    assert.equal(search(sessions, query)[0].url, url + "#use");
  }
});
