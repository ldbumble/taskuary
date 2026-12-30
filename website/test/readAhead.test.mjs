import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import test from "node:test";
import assert from "node:assert/strict";
import axios from "axios";
import { seqOf } from "../src/liveSeq.js";
import { EARLY, HOLD, earlyBody, earlyIn, earlyOver, earlyUsed, heardAhead, letGo, readAhead, takeAhead, takeEarly } from "../src/readAhead.js";

const src = (f) => readFileSync(fileURLToPath(new URL(`../src/${f}`, import.meta.url)), "utf8");
const reader = () => { const calls = []; return { calls, read: async (u) => { calls.push(u); return { data: `${u} ${calls.length}` }; } }; };

// EVERY PAGE STOOD ON A SPINNER WHILE ITS LISTS CAME (the owner, 2026-12-25: "get the loading to be instant")
test("a read asked ahead is asked once, and given once: whoever asks after that reads the server", async () => {
  const { calls, read } = reader();
  readAhead(["/api/a", "/api/b"], read); readAhead(["/api/a"], read);
  assert.deepEqual(calls, ["/api/a", "/api/b"], "one read of each, however often the pointer passes");
  assert.equal((await takeAhead("/api/a")).data, "/api/a 1");
  assert.equal(takeAhead("/api/a"), null, "a reload after the first is its own read");
  assert.equal(takeAhead("/api/c"), null, "...as is one nobody asked ahead");
  letGo(); assert.equal(takeAhead("/api/b"), null, "a write lets every one of them go");
});

test("an answer is held a few seconds and no longer, and one getting old is asked again at the press", (t) => {
  t.mock.timers.enable({ apis: ["Date"] });
  const { calls, read } = reader();
  readAhead(["/api/a"], read); t.mock.timers.tick(HOLD * 0.6); readAhead(["/api/a"], read);
  assert.equal(calls.length, 2);
  t.mock.timers.tick(HOLD); assert.equal(takeAhead("/api/a"), null, "too old to be what stands now");
});

test("a read ahead that failed is no answer", async () => {
  readAhead(["/api/a"], () => Promise.reject(new Error("down")));
  await new Promise((r) => setTimeout(r));
  assert.equal(takeAhead("/api/a"), null);
});

test("the first screen's reads, begun by index.html, are taken in once and wait out a slow bundle", async () => {
  const w = { __tqEarly: { "/api/x": Promise.resolve({ data: "x" }) } }, seen = [];
  takeEarly(w, Date.now() - HOLD * 2, (p) => seen.push(p));
  assert.ok(!("__tqEarly" in w)); assert.equal(seen.length, 1, "each is counted among the page's reads");
  assert.equal((await takeAhead("/api/x")).data, "x");
  await earlyUsed;                                   // ...told as the last of them is asked for: the first screen can be shown (main.jsx)
  takeEarly({ __tqEarly: { "/api/x": Promise.resolve({}) } }, Date.now(), () => {});
  readAhead(["/api/y"], async () => ({ data: "y" })); await earlyIn(); earlyOver();
  assert.equal(takeAhead("/api/x"), null, "one the first screen had no use for is no later page's"); assert.ok(takeAhead("/api/y"));
  takeEarly({ __tqEarly: { "/api/x": Promise.resolve({}) } }, Date.now() - EARLY - 1, () => {});
  assert.equal(takeAhead("/api/x"), null);
});

// ...the page's own first read finds it, through all axios does to an answer
test("the app's axios gives the answer already here, asks again for one that failed, and a write lets them go", async () => {
  const sent = [], api = axios.create();
  api.interceptors.request.use((c) => heardAhead(c, axios));
  api.defaults.adapter = async (c) => { sent.push(`${c.method} ${c.url}`); return { data: '{"n":"server"}', status: 200, headers: {}, config: c }; };
  const early = (data) => ({ data, status: 200, statusText: "OK", headers: { "x-taskuary-seq": "7" }, config: {}, request: null });
  takeEarly({ __tqEarly: { "/api/one?fyi=50": Promise.resolve(early('{"n":1}')), "/api/two": Promise.reject(new Error("503")), "/api/three": Promise.resolve(early("3")) } }, Date.now(), () => {});
  const one = await api.get("/api/one", { params: { fyi: 50, since: undefined } });
  assert.deepEqual([one.data, seqOf(one)], [{ n: 1 }, 7], "parsed, with its stamp, as any answer is");
  assert.deepEqual(sent, []);
  assert.deepEqual((await api.get("/api/two")).data, { n: "server" });
  await api.post("/api/write", {});
  assert.deepEqual((await api.get("/api/three")).data, { n: "server" }, "read before the write: never shown after it");
  assert.deepEqual(sent, ["get /api/two", "post /api/write", "get /api/three"]);
});

// a list in words the page does not ask in would be read twice and never found
test("each page's reads are the ones its view opens on, and index.html's the first screen's", async () => {
  const list = /export const PAGE_READS = (\{[\s\S]*?\n\});/.exec(src("pageAhead.js"))[1], PAGE_READS = new Function(`return ${list}`)();
  const views = { new: "NewSheet.jsx", reports: "ReportsView.jsx", connections: "ConnectorsView.jsx", hub: "HubView.jsx", about: "AboutYou.jsx", board: "BoardView.jsx", settings: "SettingsView.jsx", "settings-card": "SettingsView.jsx" };
  assert.deepEqual(Object.keys(PAGE_READS).sort(), Object.keys(views).sort());
  for (const [page, urls] of Object.entries(PAGE_READS)) for (const u of urls)
    assert.ok(src(views[page]).includes(`api.get("${u.split("?")[0]}"`), `${page}: ${u}`);
  assert.match(src("HubView.jsx"), /topic: [^,]+, q: [^,]+,\s*kind: [^,]+, sort: "new", status: [^,]+, limit: grouped \? 200 : undefined/, "the Hub's own order, which its address is built in");
  const html = readFileSync(fileURLToPath(new URL("../index.html", import.meta.url)), "utf8");
  const urls = JSON.parse(/for \(const url of (\[[^\]]+\])\)/.exec(html)[1]);
  assert.ok(urls[0] === "/api/funnel/pile?fyi=50" && src("funnelPile.js").includes("FYI_PAGE = 50"));
  const all = ["AssistantView.jsx", "firstRunState.js", "calendarToday.js", "capabilities.js", "ui.jsx", "FeedView.jsx", "SetupWizard.jsx", "ProfileButton.jsx"].map(src).join("\n");
  for (const u of urls) assert.ok([u, u.split("?")[0]].some((x) => all.includes(`api.get("${x}"`)), u);
});

test("the first screen waits for the rail and the chat, not for a slower read beside them", async () => {
  let rail, told = false;
  takeEarly({ __tqEarly: { "/api/funnel/pile?fyi=50": new Promise((r) => { rail = r; }), "/api/concierge": Promise.resolve({}), "/api/agents": new Promise(() => {}) } }, Date.now(), () => {});
  const waiting = earlyBody().then(() => { told = true; });
  await new Promise((r) => setTimeout(r, 5));
  assert.equal(told, false, "shown without the rail, it stood empty and then filled");
  rail({}); await waiting; letGo();
});

test("a read index.html asked for that fails is quiet until the page asks for it again", () => {
  const html = readFileSync(new URL("../index.html", import.meta.url), "utf8");
  assert.match(html, /quiet = \(p\) => \{ p\.catch\(\(\) => \{\}\); return p; \}/); assert.match(html, /__tqEarly\[url\] = quiet\(fetch\(/);
});
