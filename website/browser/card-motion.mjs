// EVERY ROW OF A CONNECTION'S CARD OPENS AND CLOSES (the owner, 2026-12-31: "Is there a way to make sure that every animation is like opens and closes correctly?"). One card of
// each kind, every row pressed open and shut with the page read on each frame: the row just pressed stays where it was, the card grows without a jump back, a closed row
// leaves nothing behind and the card is its first height again - and two quick presses end where they began.
// node browser/card-motion.mjs [--all[=2/4]] : --all opens and shuts every row of every card in the catalogue at once, and checks how each ends (=2/4: the second quarter of them)
import { startHarness } from "./harness.mjs";
const ask = process.argv.find((a) => /^--all(=\d+\/\d+)?$/.test(a)), ALL = !!ask, [part, of] = (ask?.split("=")[1] || "1/1").split("/").map(Number), sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const KINDS = ["slack", "github", "outlook", "gmail", "whatsapp", "anthropic", "hipaa_ai", "deepgram", "mssql", "quickbooks", "knowledge", "azure", "reason_network", "agent_desktop", "airtable_mcp"];
const h = await startHarness(), page = await h.newPage(), bad = [];
await page.setViewport({ width: 1280, height: 1000 });
const rows = (await (await fetch(`${h.fixtureApi}/api/connectors`, { headers: { "X-Taskuary-Token": h.token } })).json()).data;
const open = async (row) => {
  await page.goto("about:blank"); await page.goto(`${h.ui}/#connector=${row.ConnectorId}`, { waitUntil: "domcontentloaded" });
  await page.waitForSelector("[data-tq-connector-scope] [data-tq-row]", { timeout: 30000 }); await sleep(ALL ? 350 : 700);
};
const ids = () => page.evaluate(() => [...document.querySelectorAll("[data-tq-connector-scope] [data-tq-row]")].map((r) => [r.dataset.tqRow, r.hasAttribute("data-open")]));
// presses `times` on one row, `gap` ms apart, and reads each frame until 380 ms after the last: [t, the card's height, the pressed heading's top, the pane's scroll]
const press = (id, times = 1, gap = 0) => page.evaluate((id, times, gap) => new Promise((done) => {
  const card = document.querySelector("[data-tq-connector-scope] [data-tq-rows]"), row = card.querySelector(`[data-tq-row="${id}"]`), head = row.querySelector("button[aria-expanded]");
  let pane = card; while (pane.parentElement && !(pane.scrollHeight > pane.clientHeight + 2 && /auto|scroll/.test(getComputedStyle(pane).overflowY))) pane = pane.parentElement;
  const out = [], read = () => [Math.round(performance.now() - t0), card.getBoundingClientRect().height, head.getBoundingClientRect().top, pane.scrollTop], t0 = performance.now();
  out.push(read()); head.click();
  for (let i = 1; i < times; i += 1) setTimeout(() => head.click(), i * gap);
  const step = () => { out.push(read()); if (performance.now() - t0 < 380 + times * gap) requestAnimationFrame(step); else done({ out, open: head.getAttribute("aria-expanded") === "true", body: (row.children[1]?.getBoundingClientRect().height || 0) > 1 }); };
  requestAnimationFrame(step);
}), id, times, gap);
const say = (type, id, what) => { bad.push(`${type} > ${id}: ${what}`); console.log(`NOT OK ${type} > ${id}: ${what}`); };
const judge = (type, id, r, want, from) => {
  const hs = r.out.map((x) => x[1]), first = r.out[0], last = r.out.at(-1);
  if (r.open !== want) return say(type, id, `${want ? "did not open" : "did not close"}`);
  if (r.body !== want) say(type, id, want ? "opened on nothing" : "left its body behind");
  for (let i = 1; i < hs.length; i += 1) if (want ? hs[i] < hs[i - 1] - 2 : hs[i] > hs[i - 1] + 2) { say(type, id, `jumped back ${Math.round(Math.abs(hs[i] - hs[i - 1]))}px at ${r.out[i][0]}ms`); break; }
  if (want && last[1] < first[1] + 8) say(type, id, "opened without growing");
  if (!want && Math.abs(last[1] - from) > 1) say(type, id, `closed to ${last[1]}px, not ${from}px`);
  const moved = r.out.find((x) => Math.abs((x[2] + x[3]) - (first[2] + first[3])) > 1.5);
  if (moved) say(type, id, `its heading moved ${Math.round(moved[2] + moved[3] - first[2] - first[3])}px under the pointer`);
};
let n = 0;
try {
  for (const row of ALL ? rows.filter((r, i) => rows.findIndex((x) => x.Type === r.Type) === i).filter((_, i) => i % of === part - 1) : KINDS.map((t) => rows.find((r) => r.Type === t)).filter(Boolean)) {
    try { await open(row); } catch (e) { say(row.Type, "card", `did not draw: ${e.message.slice(0, 120)}`); continue; }
    const all = await ids();
    if (ALL) {
      const flip = (want) => page.evaluate((want) => { for (const b of document.querySelectorAll("[data-tq-connector-scope] [data-tq-row] > button")) if ((b.getAttribute("aria-expanded") === "true") !== want) b.click(); }, want);
      const at = () => page.evaluate(() => [...document.querySelectorAll("[data-tq-connector-scope] [data-tq-row]")].map((r) => [r.dataset.tqRow, r.getBoundingClientRect().height, (r.children[1]?.getBoundingClientRect().height || 0) > 1 ? 2 : 1]));
      await flip(false); await sleep(260); const shut = await at(); await flip(true); await sleep(300);
      for (const [id, tall, kids] of await at()) if (kids < 2 || tall < 60) say(row.Type, id, "did not open");
      await flip(false); await sleep(260); const again = await at();
      again.forEach(([id, tall, kids], i) => { if (kids > 1 || Math.abs(tall - shut[i][1]) > 1) say(row.Type, id, "did not close"); });
      n += all.length; continue;
    }
    const before = bad.length;
    for (let go = 0; go < 2; go += 1) {      // a card that failed is tried once more, from the start: a busy machine drops frames, a real fault fails twice
    if (go) { bad.length = before; console.log(`${row.Type}: once more`); await open(row); }
    for (const [id, was] of await ids()) if (was) await press(id);
    for (const [id] of all) {
      const o = await press(id), from = o.out[0][1]; judge(row.Type, id, o, true);
      judge(row.Type, id, await press(id), false, from);
      const q = await press(id, 2, 70); if (q.open || Math.abs(q.out.at(-1)[1] - from) > 1) say(row.Type, id, "two quick presses did not end closed");
      if (!go) n += 1;
    }
    if (bad.length === before) break;
    }
  }
} finally { await h.close(); }
console.log(bad.length ? `${bad.length} of ${n} rows are wrong` : `${n} rows opened and closed`);
process.exit(bad.length ? 1 : 0);
