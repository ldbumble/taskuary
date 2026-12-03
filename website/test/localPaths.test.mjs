// A path on his computer named in an agent's words is a link to it (localPaths.js): an agent wrote "Saved and verified both scripts in
// Downloads\x" as plain text and the owner wanted to click it. The words' paths are found in every form, the server says which are there,
// and only those are links.
import test from "node:test";
import assert from "node:assert/strict";
import { isPath, linkPaths, lookup, forget, pathOf, pathsIn } from "../src/localPaths.js";

test("a home folder written as Downloads\\x, its closing stop left out, is a path", () => {
  assert.deepEqual(pathsIn("Saved and verified both scripts in Downloads\\night-scripts."), ["Downloads\\night-scripts"]);
});

test("both systems' forms, ~, quoted with spaces and in backticks", () => {
  const text = 'Wrote C:\\Users\\alex\\Documents\\plan.docx, then /home/alex/notes/today.md; see ~/Desktop/x.txt and "C:\\Users\\alex\\My Files\\a b.txt".';
  assert.deepEqual(pathsIn(text), ["C:\\Users\\alex\\Documents\\plan.docx", "/home/alex/notes/today.md", "~/Desktop/x.txt", "C:\\Users\\alex\\My Files\\a b.txt"]);
  assert.ok(isPath("Downloads/night-scripts/backup.ps1") && isPath("C:/Users/alex") && isPath("/Users/alex/Desktop"));
  // ...a code span is the code span's to draw (md.jsx Code), whole
  assert.deepEqual(pathsIn("Ran `Downloads\\x\\run.ps1` there."), []);
});

test("a web address, a fraction and words are no path", () => {
  assert.deepEqual(pathsIn("See https://example.com/a/b and 3/4 of the and/or rows, //share"), []);
  assert.ok(!isPath("hello world") && !isPath("//server/share") && !isPath("/"));
});

test("each path becomes a link whose words are the path exactly as written", () => {
  const out = linkPaths("Saved in Downloads\\night_scripts. Done.");
  assert.equal(out, "Saved in [Downloads\\\\night\\_scripts](<tq-path:Downloads%5Cnight_scripts>). Done.");
  assert.equal(pathOf("tq-path:Downloads%5Cnight_scripts"), "Downloads\\night_scripts");
  assert.equal(pathOf("https://example.com"), null);
  // ...a link already written is left alone, and so is a code span
  assert.equal(linkPaths("[the plan](<C:/x/plan.docx>) and `~/a.txt`"), "[the plan](<C:/x/plan.docx>) and `~/a.txt`");
  assert.equal(linkPaths('in "C:\\My Files\\a.txt".'), 'in "[C:\\\\My Files\\\\a.txt](<tq-path:C%3A%5CMy%20Files%5Ca.txt>)".');
});

test("the paths a chat draws at once are asked in one request, and a path not there is nothing", async () => {
  forget();
  const asked = [];
  const post = (url, body) => { asked.push([url, body.paths]); return Promise.resolve({ data: { found: { "Downloads\\a": { path: "/h/Downloads/a", name: "a", folder: true } } } }); };
  const [a, b] = await Promise.all([lookup(post, 7, "Downloads\\a"), lookup(post, 7, "Downloads\\gone")]);
  assert.deepEqual(asked, [["/api/tasks/7/local-path", ["Downloads\\a", "Downloads\\gone"]]]);
  assert.equal(a.name, "a"); assert.equal(b, null);
  await lookup(post, 7, "Downloads\\a");
  assert.equal(asked.length, 1);                      // ...and never asked twice
});
