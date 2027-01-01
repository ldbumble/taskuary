// THE FILES ONE TURN MADE ARE ONE ARTIFACT (the owner, 2026-11-24: "it put in 9 files as cards? it should combine them" ... "like the bulk
// action card, same idea"): a turn that wrote nine facility workbooks drew nine stacked frames. Now: one frame, its count as the label, the bulk
// card's rows (Artifact Items) one per file, and one preview - of the first, then of the row he picks. A single file is drawn as it was.
import test from "node:test";
import assert from "node:assert/strict";
import { fileKind, filesLabel, sizeWords } from "../src/taskOutputs.js";

const wb = (i) => ({ id: `output:Site ${i}.xlsx`, path: `Site ${i}.xlsx`, name: `Site ${i}.xlsx`, kind: "output", preview: "sheet", size: 20480 + i,
  url: `/api/task-outputs/7/Site%20${i}.xlsx`, after: "comment-4" });
const NINE = Array.from({ length: 9 }, (_, i) => wb(i + 1));

test("a group's label is a plain count by kind, from one wording function", () => {
  assert.equal(filesLabel(NINE), "9 workbooks");
  assert.equal(filesLabel([wb(1), { name: "summary.pdf" }, { name: "chart.png" }]), "3 files");
  assert.equal(filesLabel([{ name: "a.pdf" }, { name: "b.pdf" }]), "2 PDFs");
  assert.equal(fileKind({ name: "notes.zip" }), "file");
  assert.equal(fileKind({ name: "board-deck.pptx" }), "document", "a deck previews as its slides' words (outputs.document), never a bare file");
  assert.deepEqual([sizeWords(512), sizeWords(20480), sizeWords(3 * 1048576), sizeWords(undefined)], ["512 B", "20 KB", "3.0 MB", ""]);
});

// ...the real components, server-rendered, no network
const AXIOS = { name: "axios", setup(b) { b.onResolve({ filter: /^axios$/ }, () => ({ path: "axios", namespace: "stub" }));
  b.onLoad({ filter: /.*/, namespace: "stub" }, () => ({ loader: "js", contents: "const a = { get: async () => ({ data: {} }), post: async () => ({ data: {} }), head: async () => ({}), interceptors: { request: { use() {} }, response: { use() {} } }, defaults: { headers: { common: {} } } }; export default { ...a, create: () => a };" })); } };
const bundle = async (contents, plugins = [AXIOS]) => {
  const hold = setInterval(() => {}, 1000);
  try {
    const { build } = await import("esbuild");
    const out = await build({ stdin: { resolveDir: new URL("..", import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, "$1"), loader: "jsx", contents },
      bundle: true, write: false, format: "esm", jsx: "automatic", platform: "node", logLevel: "silent", plugins, define: { "process.env.NODE_ENV": '"production"' },
      loader: { ".css": "empty", ".png": "empty", ".svg": "empty", ".jpg": "empty", ".woff2": "empty", ".json": "json" } });
    const { writeFileSync } = await import("node:fs"), { join } = await import("node:path"), { pathToFileURL } = await import("node:url");
    const f = join((await import("../browser/tempdirs.mjs")).ownTemp("tq-files-"), "page.mjs"); writeFileSync(f, out.outputFiles[0].text);
    return import(pathToFileURL(f).href);
  } finally { clearInterval(hold); }
};
let P_; const P = { then: (a, b) => (P_ ||= bundle(`import React from "react"; import { renderToStaticMarkup } from "react-dom/server.browser";
  import TurnFiles from "./src/TurnFiles.jsx"; export const draw = (files) => renderToStaticMarkup(<TurnFiles files={files} />);`)).then(a, b) };
const count = (html, re) => (html.match(re) || []).length;

test("nine files one turn made are one artifact: its label, nine rows, one preview", async () => {
  globalThis.localStorage ||= { getItem: () => null };
  const html = (await P).draw(NINE);
  assert.equal(count(html, /class="[^"]*tq-turn-frame/g), 1, "one frame, not nine");
  assert.match(html, /data-tq-file-group="9"/);
  assert.match(html, /data-tq-artifact-label="">9 workbooks</);
  assert.equal(count(html, /data-tq-bulk-row=/g), 9, "the bulk card's rows, one per file");
  assert.equal(count(html, /data-tq-download=""/g), 9, "a Download on each row");
  assert.match(html, /data-tq-download-all=""/);
  assert.equal(count(html, /data-tq-picked=""/g), 1);
  assert.match(html, /data-tq-turn-file="Site 1.xlsx"/, "the first is shown until he picks another");
  assert.match(html, />workbook · 20 KB</);
});

// ONE DOWNLOAD FOR EVERY FILE (the owner, 2026-12-01: "I love the ui on the export button ... We should do something like this on our
// export/download buttons"): its own kind first, then only the kinds the server writes well from it (officefiles.export) - none in the demo
test("the Download menu offers a file's own kind, then only what the server can write from it", async () => {
  const { exportsOf } = await bundle(`export { exportsOf } from "./src/fileSave.js";`);
  const kinds = (f) => exportsOf({ url: `/api/task-outputs/7/${f.name}`, ...f }).map((r) => `${r.word}${r.to ? `>${r.to}` : ""}`);
  assert.deepEqual(kinds({ name: "notes.md" }), ["Markdown", "Word>docx", "PDF>pdf"]);
  assert.deepEqual(kinds({ name: "plain.txt" }), ["Text", "Markdown>md", "Word>docx", "PDF>pdf"]);
  assert.deepEqual(kinds({ name: "review.docx" }), ["Word", "Markdown>md", "PDF>pdf"]);
  assert.deepEqual(kinds({ name: "Result", content_type: "text/markdown" }), ["Markdown", "Word>docx", "PDF>pdf"], "a session's written result");
  assert.deepEqual(kinds({ name: "rates.csv" }), ["CSV", "Excel>xlsx"]);
  for (const [n, w] of [["Site 1.xlsx", "Excel"], ["chart.png", "PNG"], ["summary.pdf", "PDF"], ["page.html", "Web page"], ["notes.zip", "Zip"]])
    assert.deepEqual(kinds({ name: n }), [w], `${n} is only itself`);
  assert.deepEqual(kinds({ name: "notes.md", url: "data:text/markdown;base64,IyBh" }), ["Markdown"], "the static demo has no server to write one");
  assert.deepEqual(kinds({ name: "notes.md", missing: true }), ["Markdown"]);
  const html = (await P).draw([{ ...wb(1), path: "notes.md", name: "notes.md", preview: "text", url: "/api/task-outputs/7/notes.md" }]);
  assert.match(html, /aria-haspopup="menu"[^>]*data-tq-download=""/, "a file with other kinds opens the menu");
  assert.doesNotMatch((await P).draw([wb(1)]), /aria-haspopup/, "one that is only itself saves at the press, no menu of one");
});

// ...one `show` call's files are what one TurnFiles draws, at that call's step (GeneralWorkspace StepFiles): one artifact - the next call its own
test("one show call's files are one artifact", async () => {
  const f = (name) => ({ ...wb(1), id: `output:${name}`, path: name, name });
  const html = (await P).draw([f("chart.png"), f("numbers.xlsx"), f("notes.xlsx")]);
  assert.equal(count(html, /class="[^"]*tq-turn-frame/g), 1, "one frame for the call");
  assert.match(html, /data-tq-file-group="3"/);
  assert.match(html, /data-tq-turn-file="chart.png"/);
});

test("one file is drawn as before: its own frame, its name row, its preview, no list", async () => {
  const html = (await P).draw([wb(1)]);
  assert.equal(count(html, /class="[^"]*tq-turn-frame/g), 1);
  assert.match(html, /data-tq-turn-file="Site 1.xlsx"/);
  assert.match(html, /class="tq-published-name"/);
  assert.doesNotMatch(html, /data-tq-file-group|data-tq-bulk-row|data-tq-download-all/);
});

// ...picking a row: TurnFiles drawn through a hook stub, its own children expanded, the preview read off the tree
test("picking a row shows that file in the one preview", async () => {
  let slots = [], at = 0, draw;
  globalThis.__R = { useState: (v) => { const i = at++; if (!(i in slots)) slots[i] = v; return [slots[i], (n) => { slots[i] = n; draw(); }]; },
    jsx: (type, props) => ({ type, props: props || {} }), Fragment: "Fragment" };
  globalThis.__R.jsxs = globalThis.__R.jsx;
  const stub = { "react": "export const { useState } = globalThis.__R; export default globalThis.__R;", "react/jsx-runtime": "export const { jsx, jsxs, Fragment } = globalThis.__R;",
    "@mui/material": "export const Box = 'Box', Button = 'Button';", "./fileSave.js": "export const attUrl = (f) => f.url, useSave = () => ['', () => {}, ''];",
    "./PublishedPages.jsx": "export const CopyFile = 'CopyFile', FileDialog = 'FileDialog', Preview = 'Preview', isText = () => false;",
    "./Artifact.jsx": "export default 'Artifact'; export const Items = 'Items';", "./theme.jsx": "export const INK = '';",
    "./ExportMenu.jsx": "export default 'ExportMenu';" };
  const { default: TurnFiles } = await bundle(`export { default } from "./src/TurnFiles.jsx";`, [{ name: "stubs", setup(b) {
    b.onResolve({ filter: /.*/ }, (a) => (a.path in stub ? { path: a.path, namespace: "stub" } : undefined));
    b.onLoad({ filter: /.*/, namespace: "stub" }, (a) => ({ contents: stub[a.path], loader: "js" })); } }]);
  let tree;
  const expand = (n) => Array.isArray(n) ? n.map(expand) : n && typeof n === "object" && typeof n.type === "function" ? expand(n.type(n.props))
    : n && typeof n === "object" ? { ...n, props: { ...n.props, children: expand(n.props.children) } } : n;
  draw = () => { at = 0; tree = expand(TurnFiles({ files: NINE })); };
  const find = (n, ok, out = []) => { if (Array.isArray(n)) n.forEach((x) => find(x, ok, out)); else if (n && typeof n === "object") { if (ok(n)) out.push(n); find(n.props.children, ok, out); } return out; };
  draw();
  const items = () => find(tree, (n) => n.type === "Items")[0].props.items, shown = () => find(tree, (n) => n.type === "Preview").map((n) => n.props.page.name);
  assert.equal(find(tree, (n) => n.type === "Artifact").length, 1);
  assert.equal(items().length, 9);
  assert.deepEqual(shown(), ["Site 1.xlsx"]);
  items()[3].onPick();
  assert.deepEqual(shown(), ["Site 4.xlsx"], "one preview, now the one he picked");
  assert.deepEqual(items().map((x) => !!x.picked), NINE.map((_, i) => i === 3));
  // ...and a row with no preview of its own shows Preview's line that there is none - walk 19: pressing the pptx and xlsx rows opened nothing
  draw = () => { at = 0; tree = expand(TurnFiles({ files: MADE })); }; slots = []; draw();
  items()[0].onPick(); assert.deepEqual(shown(), ["Budget review.pptx"]);
  items()[2].onPick(); assert.deepEqual(shown(), ["Monthly spend.xlsx"]);
});
const MADE = [{ path: "Budget review.pptx", name: "Budget review.pptx", kind: "output", preview: null, url: "/api/task-outputs/5/Budget%20review.pptx" },
  { path: "Budget summary.pdf", name: "Budget summary.pdf", kind: "output", preview: "pdf", url: "/api/task-outputs/5/Budget%20summary.pdf" },
  { path: "Monthly spend.xlsx", name: "Monthly spend.xlsx", kind: "output", preview: null, url: "/api/task-outputs/5/Monthly%20spend.xlsx" }];

// ...A FOLDED TEXT FILE IS AS TALL AS ITS LINES (the owner's screenshot, round 35: a 247-line diff folded to 12 lines stood in the turn's
// fixed-height file body, a blank band between its last line and "Show all"). The lines and the press are one block that keeps its own height
// (data-tq-natural, outside the turn's fixed body) - folded and open alike - and while it loads it holds only the folded lines' room
test("a long text file folds to its first lines in a box of their height, the press right under them", async () => {
  globalThis.localStorage ||= { getItem: () => null };
  const P2 = await bundle(`import React from "react"; import { renderToStaticMarkup } from "react-dom/server.browser";
    import { Preview, TextView } from "./src/PublishedPages.jsx";
    const bare = (h) => h.replace(/<style[^>]*>[\\s\\S]*?<\\/style>/g, "");
    export const view = (body) => bare(renderToStaticMarkup(<TextView body={body} />)), wait = (p) => renderToStaticMarkup(<Preview page={p} />);`);
  const diff = ["--- a/totals.py", "+++ b/totals.py", ...Array.from({ length: 245 }, (_, i) => `${"+- "[i % 3]}line ${i}`)].join("\n");
  const html = P2.view(diff), box = html.match(/^<div class="tq-published-textview"([^>]*)>/);
  assert.ok(box, "one block holds the lines and the press");
  assert.match(box[1], /data-tq-natural=""/, "its own height, never the turn's fixed body");
  assert.match(box[1], /data-tq-text-view="folded"/);
  assert.equal(html.match(/<pre[^>]*>([\s\S]*?)<\/pre>/)[1].split("\n").length, 13, "12 lines and the mark that more follow");
  assert.match(html, /<\/pre><button[^>]*data-tq-text-fold=""[^>]*>Show all 247 lines<\/button><\/div>$/, "the press right under the lines, inside the block");
  const short = P2.view("a\nb\nc");
  const wide = P2.view(("x".repeat(17000) + "\n").repeat(12) + "last");
  assert.equal(wide.includes("data-tq-text-fold"), false, "no expand button when the preview ends within twelve lines");
  assert.ok(wide.includes("Download") && !wide.includes("last"), "explain how to read past the preview");
  const long = P2.view("row\n".repeat(50001));
  assert.ok(long.includes("Show more") && long.includes("Download") && !long.includes("Show all"));
  assert.ok(!P2.view("row\n".repeat(50000)).includes("Download"), "exactly at the limit the whole file is available");
  assert.match(short, /data-tq-text-view="open"/); assert.doesNotMatch(short, /data-tq-text-fold/, "a short one is whole, nothing to press");
  for (const p of [{ name: "run.log", preview: "text", url: "/x/run.log" }, { name: "fix.diff", content_type: "text/plain", url: "/x/fix.diff" }])
    assert.match(P2.wait(p), /data-tq-natural="" data-tq-text-wait=""/, `${p.name} waits in its folded lines' room, not the fixed body`);
  assert.doesNotMatch(P2.wait({ name: "a.csv", preview: "table", url: "/x/a.csv" }), /data-tq-text-wait/);
});

// NOTHING IS WIDER THAN A CARD BUT A SAVED DASHBOARD (the owner, 2026-12-22: "nothing should be more than 70% unless it's real dashboard"): a view an
// agent draws, whatever is in it, a page it built, a report, an idea. A page is still tall and says it opens large (a real agent's page, 2026-12-18:
// 2,000px of it scrolled in a 360px window)
test("every view, page, report and idea is a card's width, the page tall and saying it opens large", async () => {
  const D = await bundle(`import React from "react"; import { renderToStaticMarkup } from "react-dom/server.browser";
    import TurnFiles from "./src/TurnFiles.jsx"; import ViewSpec from "./src/ViewSpec.jsx"; import { normalise } from "./src/viewSpec.js";
    export const files = (fs) => renderToStaticMarkup(<TurnFiles files={fs} />); export const view = (s) => renderToStaticMarkup(<ViewSpec spec={normalise(s)} />);
    import { ideaView, reportView } from "./src/madeTask.js";
    export const report = (text) => renderToStaticMarkup(<ViewSpec spec={reportView(text, "Weekly report").spec} />);
    export const idea = (card) => renderToStaticMarkup(<ViewSpec spec={ideaView(card)} />);`);
  const frame = (html) => html.match(/class="([^"]*tq-turn-frame[^"]*)"/)[1].split(" ");
  const table = { type: "table", props: { columns: ["Vendor", "Spend"], rows: [["Payworth", 1200], ["Trainly", 300]] } };
  const grid = frame(D.view({ title: "Vendor spend", root: "g", elements: { g: { type: "grid", props: { cols: 1 }, children: ["t"] }, t: table } }));
  assert.ok(!grid.includes("tq-turn-wide"), grid.join(" "));
  assert.ok(!frame(D.view({ root: "t", elements: { t: table } })).includes("tq-turn-wide"), "one table is a card");
  // ...a report and an idea are laid out as a grid too (madeTask view) and are no dashboard: the card's 70% (the owner, 2026-12-22: "Report should
  // only be 70% wide. Only dashboards take up all the space")
  for (const html of [D.report("# Weekly report\n\n| Team | Result |\n|---|---|\n| Support | Complete |"), D.report('{"vendor":"Payworth","spend":1200}\n{"vendor":"Trainly","spend":300}'),
    D.idea({ title: "Renewals", action: { type: "note", why: "Two renewals land in one week." } })])
    assert.ok(!frame(html).some((c) => /^tq-turn-(wide|dash)$/.test(c)), frame(html).join(" "));
  const page = D.files([{ id: "output:spend.html", path: "spend.html", name: "spend.html", kind: "output", preview: "page", content_type: "text/html", size: 20480, url: "/api/task-outputs/7/spend.html" }]);
  assert.ok(frame(page).includes("tq-turn-page"), frame(page).join(" "));
  assert.match(page, /<button[^>]*class="tq-published-name"[^>]*>.*data-tq-open-large="".*Open large.*<\/button>/s, "its own name's press, said");
  for (const f of [wb(1), { ...wb(1), name: "chart.svg", path: "chart.svg", preview: "page", content_type: "image/svg+xml" }])
    assert.ok(!frame(D.files([f])).includes("tq-turn-wide"), `${f.name} keeps the card's width`);
  // ...and the stylesheets hold it: the one frame whose cap is lifted is the saved dashboard's; the page's body is taller than a file's 360px
  const { readFileSync } = await import("node:fs"), css = (f) => readFileSync(new URL(`../src/${f}`, import.meta.url), "utf8").replace(/\/\*[\s\S]*?\*\//g, "");
  const lifted = [...css("appTheme.css").matchAll(/([^{}]*tq-turn-frame[^{}]*)\{[^}]*max-width:\s*(?:100%|none)/g)].map((m) => m[1].trim())
    .filter((x) => !/\s/.test(x));                                    // ...a frame in a frame fills the card it is in
  assert.deepEqual(lifted, [".tq-turn-frame.tq-turn-wide.tq-dash-canvas"]);
  assert.match(css("generalWorkspace.css"), /\.tq-aui-agent-body > :not\(\.tq-dash-canvas, :has\(\.tq-dash-canvas\.tq-turn-wide\)\)\s*\{\s*max-width: var\(--tq-turn-item\)/);
  const tall = /\.tq-published-page\.tq-turn-page[^{]*\{\s*height:\s*min\((\d+)vh, (\d+)px\)/.exec(css("publishedPages.css"));
  assert.ok(tall && +tall[1] >= 70 && +tall[2] >= 800, "a page's body holds most of the screen");
});

// ...AND A FILE IS FETCHED ONCE IT IS NEAR THE SCREEN (his task of 2,850 rows, 2027-01-01: every file, picture and clip of it was asked for as it opened): until
// then it waits in the box it keeps, and nothing of it is asked for
test("a file's preview is read as it nears the screen, never as its chat opens, and its wait is the same box", async () => {
  const { JSDOM } = await import("jsdom"), { window } = new JSDOM("<!doctype html><body></body>", { url: "http://localhost/" }), was = {};
  const seen = [], asked = [];
  class IO { constructor(f, o) { this.f = f; this.o = o; } observe(el) { this.el = el; seen.push(this); } disconnect() { this.off = true; } }
  for (const [k, v] of Object.entries({ window, document: window.document, localStorage: window.localStorage, IntersectionObserver: IO, HTMLElement: window.HTMLElement, __ASK: (u) => { asked.push(u); return Promise.resolve({ data: "Vendor,Spend\nPayworth,1200" }); } })) { was[k] = globalThis[k]; globalThis[k] = v; }
  try {
    const { Preview, api, mount } = await bundle(`import React from "react"; import { createRoot } from "react-dom/client"; import { flushSync } from "react-dom"; import { Preview } from "./src/PublishedPages.jsx"; import api from "./src/api.js";
      export { Preview, api }; export const mount = (el, p) => { const r = createRoot(el); flushSync(() => r.render(<Preview page={p} />)); return () => r.unmount(); };`);
    api.get = (u) => globalThis.__ASK(u);
    const draw = async (p) => { const el = document.createElement("div"); document.body.append(el); const off = mount(el, p); await new Promise((r) => setTimeout(r, 20)); return { el, off }; };
    for (const p of [{ name: "spend.csv", preview: "table", lines: 2, url: "/x/spend.csv" }, { name: "run.log", preview: "text", url: "/x/run.log" }, { name: "plan.docx", preview: "document", kind: "output", url: "/x/plan.docx" }]) {
      seen.length = asked.length = 0;
      const { el, off } = await draw(p), wait = el.innerHTML;
      assert.deepEqual(asked, [], `${p.name}: nothing asked for while it is far off`); assert.equal(seen.length, 1); assert.equal(seen[0].o.scrollMargin, seen[0].o.rootMargin);
      seen[0].f([{ isIntersecting: false }]); await new Promise((r) => setTimeout(r, 20)); assert.deepEqual(asked, []); assert.equal(el.innerHTML, wait);
      seen[0].f([{ isIntersecting: true }]); await new Promise((r) => setTimeout(r, 30)); assert.deepEqual(asked, [p.url], "once, as it comes near"); assert.ok(seen[0].off);
      if (p.preview === "table") assert.equal(el.querySelector("[data-tq-box]").style.height, new window.DOMParser().parseFromString(wait, "text/html").querySelector("[data-tq-box]").style.height, "in the box it waited in");
      off(); }
  } finally { for (const k of Object.keys(was)) globalThis[k] = was[k]; }
});
