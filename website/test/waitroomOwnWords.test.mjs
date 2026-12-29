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
    let uploads = 0, cleared = 0, failures = 0;
    const posts = [];
    const noop = () => {};
    const hooks = { useRef: current => ({ current }), useState: value => [value, noop] };
    const deps = {
      React: hooks, text: many ? "first\nsecond" : "first", imgs: [], taskId: 7, many, wait: { state: "working" },
      uploadImgs: async () => { uploads++; return ""; },
      api: { post: async (url, body) => {
        posts.push({ url, body });
        if (posts.length === 1) throw new Error("refused");
        return { data: { queued: many ? 2 : 1, state: "held" } };
      } },
      failed: () => failures++, setText: () => cleared++, setMany: noop, dropImgs: noop,
      setFail: noop, setFlash: noop, setTimeout: noop, load: noop, onQueued: noop,
    };
    const queue = Function(...Object.keys(deps), section + "\nreturn queue;")(...Object.values(deps));
    if (many) {
      deps.imgs.push({ file: { type: "image/png" } });
      await queue();
      assert.deepEqual([uploads, posts.length, failures, cleared], [0, 0, 1, 0]);
      assert.equal(deps.imgs.length, 1);
      deps.imgs.pop(); // remove the image and retry the same list
      failures = 0;
    }
    await Promise.all([queue(), queue()]);
    assert.deepEqual([uploads, posts.length, failures, cleared], [1, 1, 1, 0]);
    await queue();
    assert.deepEqual([uploads, posts.length, failures, cleared], [2, 2, 1, 1]);
    assert.deepEqual(posts[1], posts[0]);
  }
});
