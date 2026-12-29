// THE DEMO'S VIEWS ARE ONES THE REAL RENDERER DRAWS (the owner, 2026-12-05: "a fake chat with cool charts an agent would make"): every `show`
// in the recorded demo (demoFixtures.json, dumped from `taskuary --demo`) passes the page's own guard as the server's check passed it, and
// every plot compiles in Vega-Lite - so the static demo never stands a view as a folded step or a "could not be drawn". The bakery chat holds
// its eight: tiles, five plots, a flow and a table, whole in the recording (a capped answer lost its spec and drew nothing).
import assert from "node:assert/strict";
import test from "node:test";
import { readFileSync } from "node:fs";
import { compile } from "vega-lite";
import { normalise, specIn } from "../src/viewSpec.js";
import { levelOf } from "../src/lanes.js";

const fx = JSON.parse(readFileSync(new URL("../src/demoFixtures.json", import.meta.url), "utf8"));
const chats = Object.entries(fx["/api/tasks/detail"]).filter(([k]) => k.endsWith(":conversation"));
const shows = (c) => (c.items || []).flatMap((i) => i.steps || []).filter((s) => s.k === "tool" && s.name === "show");

test("every view the demo shows passes the page's guard, and every plot compiles", () => {
  const all = chats.flatMap(([, c]) => shows(c));
  assert.ok(all.length >= 8);
  for (const s of all) {
    const raw = specIn(s.output), v = raw && normalise(raw);
    assert.ok(v, `a shown view the page cannot draw: ${String(s.output).slice(0, 120)}`);
    for (const e of Object.values(v.elements).filter((e) => e.type === "plot")) assert.doesNotThrow(() => compile(e.props.spec), e.props.title);
  }
});

test("the bakery chat: three of his questions, each answered with its views drawn where its turn showed them", () => {
  const t = fx["/api/tasks"].data.find((x) => x.Title.startsWith("Bakery"));
  assert.ok(t, "the bakery task is in the recording");
  const c = fx["/api/tasks/detail"][`${t.TaskId}:conversation`];
  assert.deepEqual(c.items.map((i) => i.kind), ["line", "turn", "line", "turn", "line", "turn"]);
  const kinds = shows(c).map((s) => Object.values(normalise(specIn(s.output)).elements)[0].type);
  assert.deepEqual(kinds, ["stats", "plot", "plot", "flow", "plot", "plot", "plot", "table"]);
  // ...the flow balances: what came in is what went out, profit included
  const flow = Object.values(normalise(specIn(shows(c)[3].output)).elements)[0].props.rows;
  const sum = (f) => flow.filter(f).reduce((a, l) => a + l.value, 0);
  assert.equal(sum((l) => l.target === "Revenue"), sum((l) => l.source === "Revenue"));
});

test("the static demo opens its first task with readable history, charts and a working local approval", async () => {
  const { build } = await import("esbuild");
  const { fileURLToPath } = await import("node:url");
  const { put, settle, chatOf } = await import("../src/chatStore.js");
  const bundle = await build({ entryPoints: [fileURLToPath(new URL("../src/demoApi.js", import.meta.url))],
    bundle: true, write: false, format: "esm", define: { "import.meta.env.VITE_DEMO": '"1"' } });
  const { default: api } = await import("data:text/javascript;base64," + Buffer.from(bundle.outputFiles[0].contents).toString("base64"));
  const read = async (url) => (await api.get(url)).data;
  const tid = (await read("/api/demo")).opens.tid;
  const { items } = await read("/api/funnel/pile");
  assert.equal(tid, items[0].tid);
  const group = level => items.filter(item => levelOf(item) === level);
  const tasks = group("task");
  assert.equal(tasks.length, 5);
  for (const path of ["/api/tasks", "/api/tasks?active=1"]) {
    assert.deepEqual((await read(path)).data.map(t => t.TaskId), tasks.map(i => i.tid));
  }
  assert.equal(group("reports").length, 2);
  for (const report of group("reports")) {
    const dash = await read("/api/dashboards/" + report.source_id);
    assert.ok(dash.config.components.some(c => c.kind === "trend"));
    assert.ok(dash.config.components.some(c => c.kind === "kpis"));
  }
  assert.equal(group("ideas").length, 2);
  assert.equal(group("fyi").length, 3);
  for (const item of items.filter(i => i.mid)) {
    assert.equal((await read("/api/messages/" + item.mid)).Channel, item.channel);
  }
  const teams = tasks.find(t => t.channel === "teams");
  const thread = await read("/api/tasks/" + teams.tid + "/conversation");
  assert.equal(thread.items[0].channel, "teams");
  assert.equal(thread.items.flatMap(i => i.cards || [i]).filter(c => c.review === teams.rid).length, 1);
  const ledger = tasks.find(t => t.kind === "wrapup");
  const reconciliation = await read("/api/tasks/" + ledger.tid + "/conversation");
  const rows = normalise(specIn(shows(reconciliation)[0].output)).elements.a.props.rows;
  assert.equal(rows.reduce((sum, r) => sum + Number(r[3].replace(/[$,]/g, "")), 0), 4180);
  await Promise.all(chats.map(async ([key, recorded]) => {
    const id = Number(key.split(":")[0]);
    const { conversation } = await read(`/api/tasks/${id}/open`);
    assert.ok(put(id, conversation), key);
    assert.ok(chatOf(id).items.length >= recorded.items.length);
  }));
  const chat = chatOf(tid);
  assert.ok(shows(chat).length >= 8);
  assert.equal(normalise(specIn(shows(chat).at(-1).output)).elements.a.type, "plot");
  const card = chat.items.at(-1);
  assert.equal(card.row.Status, "pending");
  const { data } = await api.post(`/api/reviews/${card.review}/decide`, { verb: "approve" });
  assert.ok(data.demo && settle(data.row));
  assert.equal(chatOf(tid).items.at(-1).view.lit, false);
  const next = await read(`/api/tasks/${tid}/conversation`);
  assert.ok(put(tid, next));
  assert.equal(next.items.at(-1).row.Status, "sent");
});
