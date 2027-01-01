import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { JSDOM } from "jsdom";

// A POST THAT IS UP READS POSTED (the owner, 2027-01-01: "you said you fixed this"): X cut the link's end, the card looked for every letter of it, and a
// post its agent had open said "Not confirmed". The app's own scripts (signin.COMPOSER, sitepost.SHOWN) on pages that show a link as sites do
const py = (f) => readFileSync(new URL(`../../taskuary/${f}.py`, import.meta.url), "utf8").replace(/\r\n/g, "\n");
const raw = (src, name) => new RegExp(`^${name} = [^\\n]*?r('''|""")([\\s\\S]*?)\\1`, "m").exec(src)[2];
const [sign, post] = [py("signin"), py("sitepost")];
const SHOWN = "((words) => { " + raw(sign, "DEEP") + raw(sign, "COMPOSER") + raw(post, "_HELD") + raw(post, "SHOWN");
const URL_ = "https://northwind.example/projects/apps/reader/", SAY = "How do you teach AI to read a ledger?\n\nLook at the left edge.\n\n", WORDS = SAY + URL_;

const shown = (link, { words = WORDS, say = SAY, box = "" } = {}) => {
  const { window } = new JSDOM(`<body><article><div>${say}${link}</div><a href="/alex/status/2139003195716235485"><time>1s</time></a></article><textarea>${box}</textarea></body>`,
    { url: "https://x.example/home", runScripts: "outside-only" });
  window.Element.prototype.getBoundingClientRect = () => ({ width: 50, height: 20, left: 0, top: 0 });
  return window.eval(SHOWN)(words).link;
};
const at = "https://x.example/alex/status/2139003195716235485", a = (t) => `<a href="https://t.example/q">${t}</a>`;

test("a post is seen however its site shows its link", () => {
  for (const t of [URL_, "northwind.example/projects/apps/reader/", "northwind.example/projects/apps/", "northwind.example/projects/ap…",
    "<span>https://</span>northwind.example/projects/apps/<span>reader/</span><span>…</span>"]) assert.equal(shown(a(t)), at, t);
  assert.equal(shown(a("northwind.example/projects/ap…") + " Tell me.", { words: `${WORDS} Tell me.` }), at, "a link in the middle");
});
test("another link, other words, or words still in a box are not that post", () => {
  assert.equal(shown(a("northwind.example/projects/other/")), "");
  assert.equal(shown(a("vendor.example/projects/apps/")), "");
  assert.equal(shown(a("north…")), "");
  assert.equal(shown(""), "", "no link at all");
  assert.equal(shown(a("northwind.example/projects/apps/"), { say: SAY.replace("left", "right") }), "");
  assert.equal(shown(a(URL_), { box: WORDS }), "");
});
