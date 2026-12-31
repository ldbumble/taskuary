// A path on his computer named in an agent's words is a link to it (localPaths.js): an agent wrote "Saved and verified both scripts in
// Downloads\x" as plain text and the owner wanted to click it. The words' paths are found in every form, the server says which are there,
// and only those are links.
import test from "node:test";
import assert from "node:assert/strict";
import { besideIt, bracketed, isPath, linkedPath, lookup, forget, pathOf, pathsIn } from "../src/localPaths.js";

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

test("a path link's address carries the path exactly as written", () => {
  assert.equal(pathOf("tq-path:Downloads%5Cnight_scripts"), "Downloads\\night_scripts");
  assert.equal(pathOf("https://example.com"), null);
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

// THE AGENT'S WORDS ARE DRAWN AS IT WROTE THEM (the owner, 2026-12-10: "You can add links ... but never change the agent output"): through the
// real Md, server-rendered - its paths, links, address and repeated sentences read exactly as written, links added around them, and a path in a
// code block is the code block's, byte for byte (rewritten in the source, a fence drew `[C:\\...](<tq-path:...>)`). Invented people.
const AXIOS = { name: "axios", setup(b) { b.onResolve({ filter: /^axios$/ }, () => ({ path: "axios", namespace: "stub" }));
  b.onLoad({ filter: /.*/, namespace: "stub" }, () => ({ loader: "js", contents: "const a = { get: async () => ({ data: {} }), post: async () => ({ data: {} }), interceptors: { request: { use() {} }, response: { use() {} } }, defaults: { headers: { common: {} } } }; export default { ...a, create: () => a };" })); } };
const page = async () => {
  const hold = setInterval(() => {}, 1000);
  try {
    const { build } = await import("esbuild");
    const out = await build({ stdin: { resolveDir: new URL("..", import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, "$1"), loader: "jsx", contents: `
      import React from "react"; import { renderToStaticMarkup } from "react-dom/server.browser"; import { LocalFiles, Md } from "./src/md.jsx";
      export const mdIn = (text, tid) => renderToStaticMarkup(<LocalFiles.Provider value={{ tid }}><Md text={text} onTask={() => {}} /></LocalFiles.Provider>);` },
      bundle: true, write: false, format: "esm", jsx: "automatic", platform: "node", logLevel: "silent", plugins: [AXIOS], define: { "process.env.NODE_ENV": '"production"' },
      loader: { ".css": "empty", ".png": "empty", ".svg": "empty", ".jpg": "empty", ".woff2": "empty", ".json": "json" } });
    const { writeFileSync } = await import("node:fs"), { join } = await import("node:path"), { pathToFileURL } = await import("node:url");
    const f = join((await import("../browser/tempdirs.mjs")).ownTemp("tq-md-"), "page.mjs"); writeFileSync(f, out.outputFiles[0].text);
    return import(pathToFileURL(f).href);
  } finally { clearInterval(hold); }
};

test("a task's chat draws the agent's words as written, links added, a code block byte for byte", async () => {
  const { mdIn } = await page();
  const nix = "/home/alex/.taskuary/scratch/outputs/TQ-0001/Costs.xlsx";
  const fence = "& 'C:\\Users\\alex\\scratch\\outputs\\TQ-0001\\run_once.ps1'\n    \ncat /home/alex/notes.md   # [x](y) TQ-0002";
  const said = [`The brief is at C:\\work\\plan.md and the sheet at ${nix}.`, "Everything else is under /home/alex/notes.md, see TQ-0002.",
    "Read https://payworth.example/pricing?plan=team#tiers and [the plan](https://vendor.example/plan).", "```powershell\n" + fence + "\n```",
    "Payworth is cheaper. Payworth is cheaper."].join("\n\n");
  const html = mdIn(said, 1);
  const unhtml = (h) => h.replace(/<br\/?>/g, "\n").replace(/<[^>]+>/g, "").replace(/&#x27;/g, "'").replace(/&quot;/g, '"').replace(/&amp;/g, "&").replace(/&lt;/g, "<").replace(/&gt;/g, ">");
  const code = /<pre[^>]*><code[^>]*>([\s\S]*?)<\/code><\/pre>/.exec(html);
  assert.equal(unhtml(code[1]), `${fence}\n`, "the fence's text, byte for byte");
  const prose = unhtml(html.replace(code[0], ""));
  for (const p of said.split("\n\n").filter((p) => !p.startsWith("```"))) assert.ok(prose.includes(p.replace(/\[the plan\]\((.*?)\)/, "the plan")), p);
  assert.match(html, /<a href="\/api\/task-outputs\/1\/Costs\.xlsx[^>]*><code[^>]*>\/home\/alex\/\.taskuary\/scratch\/outputs\/TQ-0001\/Costs\.xlsx<\/code><\/a>/, "the task's file is a link, its path whole");
  assert.match(html, /<a href="#task=2"[^>]*>TQ-0002<\/a>/, "a task it names is a link, its ref as written");
  assert.match(html, /href="https:\/\/payworth\.example\/pricing\?plan=team#tiers"/);
});

test("a link the agent wrote to a file on this computer keeps its link, and the app's own and the web's stay theirs", async () => {
  assert.equal(linkedPath("C:%5CUsers%5Calex%5CDownloads%5Cthe%20form.pdf"), "C:\\Users\\alex\\Downloads\\the form.pdf");
  assert.equal(linkedPath("file:///C:/Users/alex/Downloads/form.pdf"), "C:/Users/alex/Downloads/form.pdf");
  assert.equal(linkedPath("file:///Users/alex/form.pdf"), "/Users/alex/form.pdf");
  assert.equal(linkedPath("Downloads/form.pdf"), "Downloads/form.pdf");
  for (const u of ["/reports", "/api/task-outputs/7/a.pdf", "#task=7", "https://northwind.example/Users/a", "javascript:alert(1)", "mailto:a@b.example", ""]) assert.equal(linkedPath(u), null, u);
});

test("whichever way the agent writes a file's link, it is a link - and what is in code is left as written", async () => {
  assert.equal(linkedPath("C:/Users/alex/app.py:12"), "C:/Users/alex/app.py"); assert.equal(linkedPath("C:/Users/alex/app.py#L12-L20"), "C:/Users/alex/app.py");
  assert.equal(bracketed("[form](C:\\Users\\alex\\the form (1).pdf)."), "[form](<C:/Users/alex/the form (1).pdf>).");
  assert.equal(bracketed("[env](C:\\Users\\alex\\.config\\a.txt)"), "[env](<C:/Users/alex/.config/a.txt>)");
  for (const s of ["`[x](C:\\Users\\a b.pdf)`", "```\n[x](C:\\a b.pdf)\n```", "[site](https://vendor.example/a_(b))", '[site](https://vendor.example "a title")', "[x](not a file)", "[x](C:/Users/alex/a.pdf)"])
    assert.equal(bracketed(s), s);
  assert.equal(besideIt("./charts/may%20plan.png"), "charts/may plan.png");
  for (const u of ["#task=7", "../config.toml", "https://vendor.example/a.pdf", "/reports", "mailto:a@b.example", "words"]) assert.equal(besideIt(u), null, u);
  const { mdIn } = await page();
  for (const to of ["report.pdf", "./report.pdf", "http://127.0.0.1:7787/outputs/TQ-0001/report.pdf", "/outputs/TQ-0001/report.pdf"])
    assert.match(mdIn(`[the report](${to})`, 1), /<a href="\/api\/task-outputs\/1\/report\.pdf[^>]*>the report<\/a>/, to);
});
