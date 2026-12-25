// THE CHAT'S SIDES AND WIDTHS, AND NOTHING SELECTED AT STARTUP - LOCKED (the owner, 2026-12-05: "lock these no regression please"; "inputs are
// right side, outputs left side"). Hashed in tests/contract/LOCK: change only with his written OK.
//  1 every line of his - typed, a routine's or a report's prompt, the item a task started from, his answer - is one right-side bubble, one width
//  2 every card and artifact but a dashboard is the card's width, "a drop wider than half" the chat, never wider than the chat
//  3 nothing is selected on the rail at startup; if anything takes the rail's one stop, it is the first row
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
import { BUBBLE, CARD, CSS_VARS, bubblePx, cardPx, keptWidth } from "../src/chatLayout.js";
import { tabStop } from "../src/funnelPile.js";
import { tableOf } from "../src/tableState.js";

const SRC = new URL("../src/", import.meta.url);
const CSS = readdirSync(SRC, { recursive: true }).filter((f) => String(f).endsWith(".css")).map((f) => [String(f), readFileSync(new URL(String(f).replace(/\\/g, "/"), SRC), "utf-8")]);
// every rule of every stylesheet: [file, selector, { property: value }] - comments out, @media blocks opened
const RULES = CSS.flatMap(([f, text]) => [...text.replace(/\/\*[\s\S]*?\*\//g, "").replace(/@[^{]+\{([^{}]*\{[^{}]*\})*[^{}]*\}/g, (m) => m.slice(m.indexOf("{") + 1, -1))
  .matchAll(/([^{}]+)\{([^{}]*)\}/g)].map(([, sel, body]) => [f, sel.trim(), Object.fromEntries(body.split(";").map((d) => d.split(":")).filter((d) => d.length > 1)
    .map(([k, ...v]) => [k.trim(), v.join(":").trim()]))]));
const ROOT = Object.assign({}, ...RULES.filter(([f, sel]) => f === "appTheme.css" && sel === ":root").map(([, , d]) => d));

test("the stylesheet's two widths are the ones this lock holds", () => {
  for (const [k, v] of Object.entries(CSS_VARS)) assert.equal(ROOT[k], v, `appTheme.css :root ${k}`);
});

test("a card is a drop wider than half the chat, never wider than it, and the chat's whole width on a phone", () => {
  for (const chat of [700, 900, 1100, 1600]) {
    const w = cardPx(chat);
    assert.ok(w > chat / 2 && w <= chat * 0.75, `${chat}px chat: card ${w}px`);
  }
  for (const chat of [460, 531, 620]) assert.ok(cardPx(chat) > chat / 2 && cardPx(chat) <= chat, `a narrow ${chat}px chat: room for a card's words`);
  for (const chat of [320, 400]) assert.equal(cardPx(chat), chat, `a ${chat}px phone: the card is the chat`);
  assert.ok(CARD.share > 0.5 && CARD.share < 0.75 && BUBBLE.share < 1);
  assert.ok(bubblePx(900) < 900);
});

test("a kept width never lifts its cap: nothing drawn in the chat runs past it", () => {
  assert.deepEqual(keptWidth(0), {});
  const k = keptWidth(1267);
  assert.equal(k.width, 1267); assert.ok(!("maxWidth" in k), "a kept width under its own max-width, never `none`");
});

test("every frame is the card's width at most; only a dashboard takes the chat's", () => {
  const frames = RULES.filter(([, sel, d]) => /tq-turn-frame/.test(sel) && ("max-width" in d || "width" in d || "min-width" in d));
  for (const [f, sel, d] of frames) {
    const dash = /tq-turn-wide|tq-dash-canvas|tq-dash(?!\.tq-view)/.test(sel.split(",").find((s) => /tq-turn-frame/.test(s)) || "");
    if (dash) continue;
    if ("max-width" in d) assert.match(d["max-width"], /^(var\(--tq-turn-item\)|100%|none)$/, `${f} ${sel}`);
    if ("width" in d) assert.ok(!/fit-content|max-content|\d{3,}px/.test(d.width), `${f} ${sel} width ${d.width}`);
    assert.ok(!/fit-w/.test(JSON.stringify(d)), `${f} ${sel}: a frame never widens to what is in it`);
  }
  const main = RULES.find(([f, sel]) => f === "appTheme.css" && sel === ".tq-turn-frame.tq-turn-frame");
  assert.equal(main?.[2]["max-width"], "var(--tq-turn-item)");
  const box = RULES.find(([, sel, d]) => /^\[data-tq-fit\]\[data-tq-fit\]$/.test(sel) && d["overflow-x"] === "auto")?.[2];
  assert.ok(box, "a table wider than its card scrolls in its own box");
  assert.ok(box["scrollbar-width"] && box["scrollbar-width"] !== "none", "...its scrollbar drawn, never an overlay that hides it");
  const tbl = RULES.find(([, sel]) => /^\[data-tq-fit\]\[data-tq-fit\] table$/.test(sel))?.[2];
  assert.equal(tbl?.["max-width"], "none", "a table is never squeezed to its box: its cells would run out of it, cut mid-word");
});

test("his line is a right-side bubble at the bubble's width wherever it is drawn - one rule, no surface of its own", () => {
  const b = RULES.find(([, sel]) => sel === ".tq-aui-user .tq-aui-user-bubble")?.[2];
  assert.deepEqual([b?.["justify-self"], b?.["max-width"]], ["end", "var(--tq-bubble-w)"]);
  const others = RULES.filter(([, sel, d]) => /tq-aui-user-bubble/.test(sel) && sel !== ".tq-aui-user .tq-aui-user-bubble" && ("max-width" in d || "justify-self" in d || "width" in d));
  assert.deepEqual(others.map(([f, sel]) => `${f} ${sel}`), [], "no other rule moves or widens his bubble");
  assert.ok(RULES.some(([, sel, d]) => sel === ".tq-aui-message.tq-aui-user" && d["justify-items"] === "end"));
});

// ...and drawn: each kind of his line through the one component (GeneralWorkspace ConvLine, by PressedLine) - the right-side bubble, its kept
// width never lifting its cap
const AXIOS = { name: "axios", setup(b) { b.onResolve({ filter: /^axios$/ }, () => ({ path: "axios", namespace: "stub" }));
  b.onLoad({ filter: /.*/, namespace: "stub" }, () => ({ loader: "js", contents: "const a = { get: async () => ({ data: {} }), post: async () => ({ data: {} }), put: async () => ({ data: {} }), interceptors: { request: { use() {} }, response: { use() {} } }, defaults: { headers: { common: {} } } }; a.create = () => a; export default a;" })); } };
test("typed, automated, item-started and answered lines all draw as his one bubble", async () => {
  const hold = setInterval(() => {}, 1000);
  try {
    const { build } = await import("esbuild");
    const out = await build({ stdin: { resolveDir: new URL("..", import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, "$1"), loader: "jsx", contents: `
      import React from "react"; import { renderToStaticMarkup } from "react-dom/server.browser"; import { PressedLine, SkillLine } from "./src/GeneralWorkspace.jsx";
      export const line = (x) => renderToStaticMarkup(<PressedLine line={x} />); export const note = (x) => renderToStaticMarkup(<SkillLine x={x} tid={7} />);` },
      bundle: true, write: false, format: "esm", jsx: "automatic", platform: "node", logLevel: "silent", plugins: [AXIOS], define: { "process.env.NODE_ENV": '"production"' },
      loader: { ".css": "empty", ".png": "empty", ".svg": "empty", ".jpg": "empty", ".woff2": "empty", ".json": "json" } });
    const { writeFileSync } = await import("node:fs"), { join } = await import("node:path"), { pathToFileURL } = await import("node:url");
    const f = join((await import("../browser/tempdirs.mjs")).ownTemp("tq-lines-"), "lines.mjs"); writeFileSync(f, out.outputFiles[0].text);
    const P = await import(pathToFileURL(f).href), at = new Date("2026-12-05T09:00:00");
    const LINES = { typed: { id: "l1", text: "Ask Ray for a bus quote.", at }, automated: { id: "l2", auto: "Automated · End of day checkup · daily", text: "Read today's mail and list what is open.", at },
      started: { id: "l3", text: "Reply to Erin about the plans.", came: "Vendor plans", at }, answer: { id: "l4", text: "Thursday at 2pm.", at } };
    for (const [kind, x] of Object.entries(LINES)) {
      const html = P.line(x);
      assert.match(html, /class="tq-aui-message tq-aui-user"/, `${kind}: his side`);
      assert.match(html, /class="tq-aui-user-bubble"/, `${kind}: his bubble`);
      assert.doesNotMatch(html.match(/class="tq-aui-user-bubble"[^>]*/)[0], /max-width/, `${kind}: no width of its own over the rule's`);
    }
    // ...and a part its agent moved to a task of its own: one quiet line with Undo, nothing to open, and no Undo once it is undone
    const moved = { id: "n1", split: 12, text: "Moved 1 message to TQ-0012, \"Parking permits\"", at };
    assert.match(P.note(moved), /Moved 1 message to TQ-0012.*>Undo</s); assert.doesNotMatch(P.note(moved), /See it|See the change/);
    assert.doesNotMatch(P.note({ ...moved, undone: true }), />Undo</);
  } finally { clearInterval(hold); }
});

test("nothing is selected at startup; if anything holds the rail's one stop, it is the first row", () => {
  const t = tableOf({});
  assert.deepEqual([t.key, t.speaks], [null, false], "an empty table: nothing ringed, nothing speaks for a row");
  assert.equal(tabStop(["task:3", "task:5", "task:9"]), "task:3");
  assert.equal(tabStop(["task:3", "task:5"], null, "task:gone"), "task:3", "a row no longer on the rail never takes it");
  assert.equal(tabStop(["task:3", "task:5"], null, "task:5"), "task:5", "the row he put on the table");
  assert.equal(tabStop([]), null);
});
