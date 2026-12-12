// A CARD RAISED BESIDE THE BROWSER PANE, AND THE PANE FOLLOWING THE AGENT'S USE OF THE BROWSER, WATCHED ON THE REAL PAGE (not a test: nothing here
// runs in CI). node browser/card-width-pane-rec.mjs <out>. The owner's live app, 2026-12-11: an agent read a site in its browser, raised a "Change
// routine" card beside the pane, and the card stayed at ~40% of the chat once the pane was gone; the pane itself stood beside the chat ever after.
// The rule agreed that day (browserSplit.paneFolds): it opens on a page act, never folds mid-turn, folds after his line only where the new turn
// starts with something else, reopens once if that turn browses later; his Hide holds through its turn. Here, with invented people, a step at a
// time; every painted frame samples the card's width against the chat's, the card's top, and the pane's layout - a card under half the chat, a
// card wider than it, a jump, or a pane that closes and opens again in one turn is a finding. The whole recorded (recorder.mjs).
import path from "node:path";
import { mkdir, writeFile } from "node:fs/promises";
import { startHarness } from "./harness.mjs";
import { record } from "./recorder.mjs";

const OUT = process.argv[2] || path.resolve("card-width-pane-rec-out");
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const h = await startHarness({ fresh: true });
const api = (p, body) => fetch(`${h.fixtureApi}${p}`, { method: body ? "POST" : "GET", headers: { "Content-Type": "application/json", "X-Taskuary-Token": h.token },
  body: body && JSON.stringify(body) }).then((r) => r.json());
const said = [];
try {
  await api("/api/setup/first-run/ai", { name: "claude" }); await api("/api/setup/dismiss", { dismissed: true });
  await mkdir(OUT, { recursive: true });
  const page = await h.newPage(), errors = [];
  page.on("pageerror", (e) => errors.push(e.message)); page.on("console", (m) => { if (m.type() === "error") errors.push(m.text().slice(0, 300)); });
  await page.setViewport({ width: 1440, height: 1000 });
  const shot = (name) => page.screenshot({ path: path.join(OUT, `${name}.png`) });
  // ...every painted frame: [ms, the card's width, the chat's width, its share, the card's top in the view, the pane drawn, the layout]
  const watch = () => page.evaluate(() => { window.__look = []; const t0 = performance.now(); const tick = () => {
    const root = document.querySelector("[data-tq-task-page]"), v = root?.querySelector(".tq-aui-viewport"), c = root?.querySelector("[data-tq-review-card]");
    const cw = Math.round(c?.getBoundingClientRect().width || 0), vw = Math.round(v?.clientWidth || 0);
    window.__look.push([Math.round(performance.now() - t0), cw, vw, vw ? +(cw / vw).toFixed(3) : 0, c ? Math.round(c.getBoundingClientRect().top - (v?.getBoundingClientRect().top || 0)) : null,
      !!root?.querySelector("[data-tq-browser-view]"), root?.querySelector("[data-tq-browser-layout]")?.getAttribute("data-tq-browser-layout") || ""]);
    if (window.__look.length < 6000) requestAnimationFrame(tick); }; requestAnimationFrame(tick); });
  const sum = async (what) => {
    const look = await page.evaluate(() => window.__look || []), drawn = look.filter((x) => x[1]);
    const under = drawn.filter((x) => x[3] <= 0.5).length, over = drawn.filter((x) => x[1] > x[2]).length;
    // ...a jump: the card's top moved over 40 px in one frame while the chat's width held (a width change reflows it by design)
    const jumps = look.filter((x, i) => i && x[4] != null && look[i - 1][4] != null && x[2] === look[i - 1][2] && Math.abs(x[4] - look[i - 1][4]) > 40).map((x) => `${x[0]} ms: top ${x[4]}`);
    said.push(`${what}: ${look.length} frames; card/chat px ${[...new Set(drawn.map((x) => `${x[1]}/${x[2]}`))].join(", ")}; shares ${[...new Set(drawn.map((x) => x[3]))].join("/")}; ` +
      `frames with the card at or under half the chat: ${under}; wider than the chat: ${over}; card jumps over 40px at one width: ${jumps.length}${jumps.length ? ` (${jumps.slice(0, 4).join("; ")})` : ""}; ` +
      `pane drawn ${[...new Set(look.map((x) => x[5]))].join("/")}; layouts ${[...new Set(look.map((x) => x[6]))].join("/")}`);
    await writeFile(path.join(OUT, `${what.replace(/\W+/g, "-")}.json`), JSON.stringify(look));
  };

  const t = await api("/api/fixture/page-step", { start: "Update the morning digest routine", line: "Look at what Erin Blake posted this week and fold it into the morning digest.",
    url: "https://www.social.example/in/erin-blake/recent-activity", browse: true });
  const acts = (b) => api("/api/fixture/turn-acts", { taskId: t.taskId, ...b }), layout = () => page.evaluate(() => document.querySelector("[data-tq-task-page] [data-tq-browser-layout]")?.getAttribute("data-tq-browser-layout") || "");
  await acts({ turn: "1", acts: ["agent-browser open https://www.social.example/in/erin-blake/recent-activity", "agent-browser snapshot"] });
  said.push(`task: ${JSON.stringify(t)}`);
  await page.goto(`${h.ui}/#task=${t.taskId}`, { waitUntil: "domcontentloaded" });
  await page.waitForSelector("[data-tq-task-page] .tq-aui-viewport", { visible: true, timeout: 90000 }); await sleep(3000);
  const rec = await record(page, path.join(OUT, "video"), { secs: 90, mb: 120 });
  await watch(); await shot("0-agent-browses-pane-beside"); said.push(`the agent browses: ${await layout()}`);
  // ...the agent raises its card while the pane stands beside the chat
  await api("/api/fixture/agent-says", { taskId: t.taskId, rows: [{ Kind: "action", Reason: "the routine you asked to change",
    DraftText: { action: "repair_workflow", title: "Morning digest", why: "Erin Blake posts on Tuesdays; the digest now reads her week's posts",
      rows: [{ label: "Runs", now: "weekdays 7:30", was: "weekdays 8:00" }, { label: "Reads", now: "Erin Blake's posts, then the inbox", was: "the inbox" }] } }] });
  await page.waitForSelector("[data-tq-review-card]", { visible: true, timeout: 30000 }); await sleep(2500); await shot("1-card-raised-beside-the-pane");
  await sum("1 card raised beside the pane");
  // ...its turn ends: the pane stays - nothing folds it on its own
  await watch(); await acts({ turn: "1", state: "done" }); await sleep(4000); said.push(`the turn ended: ${await layout()}`); await sum("2 the turn ended");
  // ...his next line, and the new turn's first act is a command: folded, the card at its share of the whole chat
  await watch(); await acts({ line: "Also keep Gail Moreno's notes in it.", turn: "2", acts: ["ls -la"] }); await sleep(4000); await shot("2-new-turn-command-folded");
  said.push(`his line, the turn starts with a command: ${await layout()}`); await sum("3 a turn that starts with a command");
  // ...the same turn browses later: open again, once
  await watch(); await acts({ turn: "2", acts: ["ls -la", "agent-browser open https://www.social.example/in/gail-moreno"] }); await sleep(4000); await shot("3-browses-later-reopens");
  said.push(`it browses later that turn: ${await layout()}`); await sum("4 it browses later");
  // ...his Hide: folded to its edge; the next turn that browses opens it
  await watch(); said.push(`his Hide: ${await page.evaluate(() => { const b = [...document.querySelectorAll("button")].find((x) => /^hide the browser/i.test(x.title || x.getAttribute("aria-label") || "")); b?.click(); return !!b; })}`);
  await sleep(3000); await shot("4-he-hid-it"); said.push(`after his Hide: ${await layout()}`); await sum("5 he hid it");
  await watch(); await acts({ turn: "2", state: "done" }); await acts({ line: "Look again tomorrow.", turn: "3", acts: ["agent-browser open https://www.social.example/feed"] }); await sleep(4000);
  said.push(`a later turn browses first: ${await layout()}`); await shot("5-later-turn-browses"); await sum("6 a later turn browses first");
  // ...folded, its edge reopens it - his, it stands through a turn that starts with a command
  await watch(); await acts({ turn: "3", state: "done" }); await acts({ line: "Thanks.", turn: "4", acts: ["ls"] }); await sleep(3000); said.push(`a turn of commands: ${await layout()}`);
  said.push(`his press on the edge: ${await page.evaluate(() => { const b = document.querySelector("[data-tq-browser-edge]"); b?.click(); return !!b; })}`); await sleep(3000);
  await acts({ turn: "4", state: "done" }); await acts({ line: "One more.", turn: "5", acts: ["ls"] }); await sleep(3000);
  said.push(`he opened it, then a turn of commands: ${await layout()}`); await shot("6-his-open-stands"); await sum("7 his open stands");
  await rec.stop({ sheet: 12 });
  said.push(`page errors: ${errors.length ? errors.join(" || ") : "none"}`);
} catch (e) { said.push(`STOPPED: ${e.message}`); } finally {
  await writeFile(path.join(OUT, "README.txt"), said.join("\n") + "\n").catch(() => {});
  console.log(said.join("\n"));
  await h.close();
}
