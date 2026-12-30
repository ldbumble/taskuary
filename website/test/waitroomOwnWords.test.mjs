// A waiting note the Assistant passed on is shown in the owner's own words (the owner, 2026-11-04): the row keeps the Assistant's version
// beside them (waitroom.SEP, "\x1f"), and the queue drew the two run together.
import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";

const src = fs.readFileSync(new URL("../src/ui.jsx", import.meta.url), "utf8");

test("the queue shows the owner's words, never the Assistant's version kept beside them", () => {
  const m = src.match(/export const ownWords = (\(note\) => [^;]+);/);
  assert.ok(m, "ownWords is defined");
  const ownWords = eval(m[1]);
  assert.equal(ownWords("Also put Northwind Payroll on the list, please.\x1fAlso add Northwind Payroll to vendors-2026.txt."), "Also put Northwind Payroll on the list, please.");
  assert.equal(ownWords("use the main branch"), "use the main branch");
  assert.match(src, /title=\{ownWords\(w\.Note\)\}/);
  assert.match(src, />\{ownWords\(w\.Note\)\}<\/Typography>/);
});

test("TellAgent submits once during upload and permits retry after refusal", async () => {
  const section = src.slice(src.indexOf("  const lines =", src.indexOf("export const TellAgent")), src.indexOf("  const pending = wait.data"));
  for (const many of [false, true]) {
    let cleared = 0, failures = 0;
    const posts = [];
    const noop = () => {};
    const hooks = { useRef: current => ({ current }), useState: value => [value, noop] };
    const deps = {
      React: hooks, text: many ? "first\nsecond" : "first", pics: { imgs: [], paths: ["/kept/agenda.docx"], busy: false, clear: noop }, taskId: 7, many, wait: { state: "working" },
      api: { post: async (url, body) => {
        posts.push({ url, body });
        if (posts.length === 1) throw new Error("refused");
        return { data: { queued: many ? 2 : 1, state: "held" } };
      } },
      useSendWhenUp: (p, send) => ({ go: send, waiting: false }), failed: () => failures++, setText: () => cleared++, setMany: noop,
      setFail: noop, setFlash: noop, setTimeout: noop, load: noop, onQueued: noop,
    };
    const queue = Function(...Object.keys(deps), section + "\nreturn queue;")(...Object.values(deps));
    if (many) {
      deps.pics.imgs.push({ path: "/kept/agenda.docx" });
      await queue();
      assert.deepEqual([posts.length, failures, cleared], [0, 1, 0]);
      assert.equal(deps.pics.imgs.length, 1);
      deps.pics.imgs.pop(); // remove the file and retry the same list
      failures = 0;
    }
    await Promise.all([queue(), queue()]);
    assert.deepEqual([posts.length, failures, cleared], [1, 1, 0]);
    await queue();
    assert.deepEqual([posts.length, failures, cleared], [2, 1, 1]);
    if (!many) assert.deepEqual(posts[1].body, { text: "first", files: ["/kept/agenda.docx"] });          // ...a document goes with the words, as a file
    assert.deepEqual(posts[1], posts[0]);
  }
});

test("every box takes a document, by the one attach road", () => {
  const files = fs.readdirSync(new URL("../src/", import.meta.url)).filter((n) => /\.jsx?$/.test(n)).map((n) => [n, fs.readFileSync(new URL(`../src/${n}`, import.meta.url), "utf8")]);
  assert.deepEqual(files.filter(([, s]) => /(function|const) usePromptImages\b/.test(s)).map(([n]) => n), ["promptImages.jsx"]);
  assert.doesNotMatch(files.find(([n]) => n === "promptImages.jsx")[1], /accept=/);
});
