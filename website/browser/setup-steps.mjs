// SETUP, EVERY STEP IN EVERY STATE, PHOTOGRAPHED AND MEASURED (not a test: nothing here runs in CI). node browser/setup-steps.mjs <out folder> [--video] [--only=<shot>]
// The owner, 2026-12-30: "the size of the buttons on outlook email use your own app/use taskuary app are not the same size ... Card stays on top in half
// sized box while detail is below". The real page on a fresh home; what an AI, Microsoft or a mailbox would answer is given here, so nothing signs in anywhere.
import path from "node:path";
import { mkdir, writeFile } from "node:fs/promises";
import { startHarness } from "./harness.mjs";
import { record } from "./recorder.mjs";

const OUT = path.resolve(process.argv[2] || "setup-out"), VIDEO = process.argv.includes("--video"), ONLY = process.argv.find((a) => a.startsWith("--only="))?.slice(7);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
await mkdir(OUT, { recursive: true });
const h = await startHarness({ fresh: true }), said = [], sizes = {};
const RAIL = [["ai", "Your AI"], ["mail", "Your main source"], ["about", "Is this you?"], ["wall", "Agent sandbox"]];
// ...the rail's own second line (firstrun.rail)
const SUB = (key, j, i) => (j < i ? { ai: "Claude", mail: "connected", about: "saved" }[key] || "set up" : "");
const AT = { ai: "ai", email: "mail", reading: "about", done: "done" };
// a first run as firstrun.state tells it, moved to a step: what is before it done, what is after it waiting
const at = (base, step, more = {}) => {
  const on = AT[step], i = on === "done" ? 9 : RAIL.findIndex(([k]) => k === on), wall = step === "done" ? { walled: true, press: "", line: "set up" } : { walled: false, press: "Set up", line: "not set up yet" };
  return { ...base, step, checking: false, fix: null, ai_error: "", mail_error: "", dismissed: false, first_time: true, about_done: step === "done", ready: step === "done", wall,
    brain: step === "ai" ? { ready: false, name: "", pick: "" } : { ready: true, name: "Claude", pick: "cli:claude" }, ais: base.ais.map((a) => ({ ...a, runs: true, installed: a.name === "claude", install: a.name })),
    rail: RAIL.map(([key, label], j) => ({ key, label, done: j < i, open: j <= i, need: "", sub: SUB(key, j, i) })), frontier: on === "done" ? "other" : on,
    sources: i > 1 ? [{ id: "alex@northwind.example", address: "alex@northwind.example" }] : [], ...more };
};
const ABOUT = { name: "Alex Doyle", role: "Finance systems lead", org: "Northwind", signature: "Alex Doyle\nNorthwind", systems: ["Payworth"], offered: ["Payworth", "Spendly", "Trainly"],
  reading: { state: "ready", why: "" }, drafts: { job: { state: "ready", text: "- Runs the finance systems at Northwind\n- Approves vendor invoices with Erin Blake" }, style: { state: "ready", text: "- Short, plain sentences" },
    soul: { state: "ready", text: "- Answers first, then the reason" }, workstreams: { state: "ready", text: JSON.stringify([{ slug: "close", name: "Month-end close", about: "Closing the books with Gail Moreno" }]) } } };
let base = null, state = null, conns = (x) => x, answer = {}, gets = {}, about = ABOUT;
const FIX = { claude: { name: "claude", title: "Claude", setup: "claude" } };
const REFUSED = "That key was refused - check it and paste it again.";

const newPage = async (width, dark) => {
  const page = await h.newPage(), errors = [];
  page.off("request", page.fixtureRequestGuard);
  page.on("pageerror", (e) => errors.push(e.message));
  if (dark) await page.evaluateOnNewDocument(() => localStorage.setItem("taskuary.theme", "dark"));
  await page.evaluateOnNewDocument(() => { window.open = () => null; });
  await page.setViewport({ width, height: 900 });
  const json = (rq, body, status = 200) => rq.respond({ status, contentType: "application/json", body: JSON.stringify(body) });
  page.on("request", async (rq) => {
    const u = new URL(rq.url());
    if (["data:", "blob:"].includes(u.protocol)) return rq.continue();
    if (u.origin !== h.ui) return rq.abort("blockedbyclient");
    const p = u.pathname, post = rq.method() === "POST";
    try {
      const a = Object.keys(answer).find((k) => p.endsWith(k));
      if (post && a) { const x = answer[a]; if (x === "wait") return undefined; await sleep(x.after || 0); if (x.then) x.then(); return json(rq, typeof x.body === "function" ? x.body() : x.body, x.status || 200); }
      const g = !post && Object.keys(gets).find((k) => p.endsWith(k)); if (g) return json(rq, gets[g]);
      if (p === "/api/setup/first-run") return json(rq, state);
      if (p.startsWith("/api/setup/first-run/about")) return json(rq, about);
      if (p === "/api/setup/first-run/task") return json(rq, { state: "none" });
      if (p === "/api/connectors" && !post) {
        const r = await fetch(`${h.fixtureApi}${p}`, { headers: { "X-Taskuary-Token": h.token } }), d = await r.json();
        return json(rq, { ...d, data: d.data.map(conns) });
      }
      return rq.continue();
    } catch (e) { said.push(`request ${p}: ${e.message}`); return rq.abort().catch(() => {}); }
  });
  page.errors = errors;
  return page;
};
const open = async (page) => { await page.goto(h.ui, { waitUntil: "domcontentloaded" }); await page.waitForSelector("[data-tq-firstrun], [data-tq-setup-done]", { timeout: 60000 }); await sleep(700); };
const pressOn = async (page, words, root = "body") => {
  const el = await page.waitForFunction((w, r) => [...document.querySelectorAll(`${r} button, ${r} [role=button], ${r} a`)].find((b) => b.innerText.trim().split("\n")[0] === w && !b.disabled), { timeout: 8000 }, words, root);
  await el.asElement().click(); await sleep(350);
};
const card = async (page, title) => {
  const el = await page.waitForFunction((t) => [...document.querySelectorAll("[data-tq-card]")].find((c) => c.querySelector("[data-tq-setup-label]")?.innerText.trim() === t), { timeout: 8000 }, title);
  await el.asElement().click(); await sleep(450);
};
// the boxes as the page lays them out: the column, every card, every button in it - and whatever runs off the side
const measure = (page) => page.evaluate(() => {
  const r = (e) => { const b = e.getBoundingClientRect(); return [b.left, b.top, b.width, b.height].map((n) => Math.round(n * 10) / 10); };
  const root = document.querySelector("[data-tq-firstrun]") || document.body, on = (e) => e.getBoundingClientRect().width > 0;
  return { column: r(root), cards: [...root.querySelectorAll("[data-tq-card], [data-tq-shelf-more]")].filter(on).map((e) => [e.dataset.tqCard || "more", ...r(e)]),
    buttons: [...root.querySelectorAll(".MuiButton-root")].filter(on).map((e) => [e.innerText.trim() || "(busy)", ...r(e), e.classList.contains("MuiButton-contained") ? "filled" : "", e.dataset.tqSetupLit ? "lit" : ""].filter((x) => x !== "")),
    nav: [...document.querySelectorAll(".tq-setup-dock .tq-ab")].filter(on).map((e) => [e.innerText.trim(), ...r(e)]),
    room: root.querySelector("[data-tq-setup-line]") && [getComputedStyle(root.querySelector("[data-tq-setup-line]")).minHeight, innerWidth], head: root.querySelector("h2") ? r(root.querySelector("h2")) : null, line: root.querySelector("[data-tq-setup-line]")?.innerText || "", sideways: document.documentElement.scrollWidth - innerWidth };
});

const outlook = (c) => (c.Type === "outlook" ? { ...c, MsAcropora: "pending" } : c);
const signedIn = (c) => (c.Type === "outlook" ? { ...outlook(c), HasSecret: true, Active: true, MsApp: "acropora", ConfigJson: JSON.stringify({ auth: "user", account: "alex@northwind.example", name: "Alex Doyle" }),
  State: { state: "connected", line: "Connected" } } : c);
// a mailbox signed in and nothing in it: the server keeps the step on the mail. A CLI that ended without signing in: its pane says so, and the check after it fails
const HELD = "Signed in as alex@northwind.example, but Microsoft shows no email in it. Sign in with the account you send from - or sign in with this one again if it is the right one.";
const SIGN_IN = { ...FIX.claude, fix: "signin", why: "Claude is installed. Next, sign in to it once. Press Sign in to Claude - Taskuary checks it by itself when you're done." }, STOPPED = { "/api/cli/setup/s1/progress": { alive: false, ready: false, link: false, failed: false } };
const STOP = { "/api/cli/setup": { body: { sid: "s1", taskId: null } }, "/first-run/ai": { after: 600, body: () => ({ ...state, ok: false, why: "Claude is not signed in. Press Sign in, finish in your browser, then come back and check it." }) } };
const WALL_LEFT = { about_done: true, frontier: "wall", rail: RAIL.map(([key, label], j) => ({ key, label, done: j < 3, open: true, need: "", sub: j < 3 ? "saved" : "not set up yet" })) };
const SHOTS = {
  "ai-1-nothing-picked": { step: "ai" },
  "ai-2-all-shown": { step: "ai", go: async (p) => { await (await p.$("[data-tq-shelf-more]")).click(); await sleep(300); } },
  "ai-3-key-picked": { step: "ai", go: (p) => card(p, "Anthropic API") },
  "ai-4-key-checking": { step: "ai", answer: { "/first-run/key": "wait" }, go: async (p) => { await card(p, "Anthropic API"); await p.type("[data-tq-setup-scope] input[type=password]", "made-up-key"); await pressOn(p, "Connect"); } },
  "ai-5-key-failed": { step: "ai", answer: { "/first-run/key": { body: { ok: false, why: REFUSED } } }, go: async (p) => { await card(p, "Anthropic API"); await p.type("[data-tq-setup-scope] input[type=password]", "made-up-key"); await pressOn(p, "Connect"); } },
  "ai-6-tool-checking": { step: "ai", answer: { "/first-run/ai": "wait" }, go: (p) => card(p, "Claude") },
  "ai-7-tool-needs-sign-in": { step: "ai", more: { fix: SIGN_IN } },
  "ai-8-tool-not-answering": { step: "ai", more: { fix: { ...FIX.claude, fix: "limit", why: "Claude works, but your plan's allowance is used up for now. It is back at 3:00 PM. Try again later, or pick another AI." } } },
  "ai-9-tool-to-update": { step: "ai", more: { fix: { ...FIX.claude, fix: "update", install: "claude", why: "Claude is signed in, but it didn't answer the test. What it said is below - press Update Claude, or Try again.", detail: "Error: please update" } } },
  "ai-10-tool-to-install": { step: "ai", more: { fix: { name: "codex", title: "Codex", fix: "install", why: "Codex isn't on this computer yet. Press Install Codex - it takes about a minute." } } },
  "ai-11-needs-sandbox": { step: "ai", more: { fix: { ...FIX.claude, fix: "wall", why: "Claude is on this computer. One thing first: it gets its own locked-down account, so it can't reach your passwords. Press Set up - Windows asks for your permission once." } } },
  "ai-12-chatgpt-signing-in": { step: "ai", answer: { "/chatgpt/signin": { body: { flow: "f1", url: "https://sign-in.example/" } }, "/chatgpt/poll": { body: { status: "pending" } } }, go: (p) => card(p, "ChatGPT") },
  "ai-13-chatgpt-failed": { step: "ai", answer: { "/chatgpt/signin": { status: 500, body: { detail: "The sign-in page did not open." } } }, go: (p) => card(p, "ChatGPT") },
  "ai-14-passed": { step: "reading", go: async (p) => { await (await p.$('[data-tq-setup-step="ai"]')).click(); await sleep(500); } },
  "ai-15-sign-in-stopped": { step: "ai", more: { fix: SIGN_IN }, gets: STOPPED, answer: STOP, go: async (p) => { await pressOn(p, "Sign in to Claude"); await sleep(2500); } },
  "mail-1-nothing-picked": { step: "email" },
  "mail-2-outlook-picked": { step: "email", conns: outlook, go: (p) => card(p, "Outlook mail") },
  "mail-2b-outlook-own-app": { step: "email", conns: outlook, go: async (p) => { await card(p, "Outlook mail"); await pressOn(p, "Use your own app"); } },
  "mail-3-outlook-taskuarys-app": { step: "email", conns: outlook, go: async (p) => { await card(p, "Outlook mail"); await pressOn(p, "Use Taskuary’s app"); } },
  "mail-4-outlook-signing-in": { step: "email", conns: outlook, answer: { "/ms/signin": { body: { flow: "m1", mode: "browser", url: "https://sign-in.example/" } }, "/ms/poll": { body: { status: "pending" } } },
    go: async (p) => { await card(p, "Outlook mail"); await pressOn(p, "Use Taskuary’s app"); await pressOn(p, "Sign in with Microsoft"); } },
  "mail-5-outlook-with-a-code": { step: "email", conns: outlook, answer: { "/ms/signin": { body: { flow: "m1", mode: "code", user_code: "ABCD-1234", verification_uri: "https://microsoft.com/devicelogin", interval: 5 } }, "/ms/poll": { body: { status: "pending" } } },
    go: async (p) => { await card(p, "Outlook mail"); await pressOn(p, "Use Taskuary’s app"); await pressOn(p, "Sign in with a code instead"); } },
  "mail-6-outlook-company-blocks-it": { step: "email", conns: outlook, answer: { "/ms/signin": { body: { flow: "m1", mode: "browser", url: "https://sign-in.example/" } }, "/ms/poll": { body: { status: "error", admin_consent_url: "https://sign-in.example/adminconsent?client_id=made-up",
    detail: 'your company asked for an admin\'s approval ("Need admin approval") - your IT admin approves Taskuary once with the approval link below, then sign in again' } } },
    go: async (p) => { await card(p, "Outlook mail"); await pressOn(p, "Use Taskuary’s app"); await pressOn(p, "Sign in with Microsoft"); await sleep(3000); } },
  "mail-6b-outlook-refused": { step: "email", conns: outlook, answer: { "/ms/signin": { status: 409, body: { detail: "AADSTS90999: The request was refused. Trace ID: made-up" } } }, gets: { "/ms/adminlink": { url: "https://sign-in.example/adminconsent?client_id=made-up" } },
    go: async (p) => { await card(p, "Outlook mail"); await pressOn(p, "Use Taskuary’s app"); await pressOn(p, "Sign in with Microsoft"); } },
  "mail-7-outlook-signed-in": { step: "reading", conns: signedIn,
    go: async (p) => { await (await p.$('[data-tq-setup-step="mail"]')).click(); await sleep(500); await card(p, "Outlook mail"); } },
  "mail-8-imap": { step: "email", go: (p) => card(p, "Any mailbox") },
  "mail-9-imap-failed": { step: "email", answer: { "/first-run/mail": { body: { ok: false, why: "Couldn't sign in to alex@northwind.example: the server turned that password down. Check the address and the password, and the server name - your IT team can tell you the mail server and port." } } }, go: async (p) => { await card(p, "Any mailbox");
    const boxes = await p.$$("[data-tq-setup-scope] input"); await boxes[0].type("alex@northwind.example"); await boxes[1].type("made-up"); await pressOn(p, "Connect"); } },
  "mail-10-gmail": { step: "email", go: (p) => card(p, "Gmail") },
  "mail-11-chat": { step: "email", go: async (p) => { const m = await p.$("[data-tq-shelf-more]"); if (m) { await m.click(); await sleep(300); } await card(p, "Slack"); } },
  "mail-12-held-mailbox-empty": { step: "email", more: { mail_error: HELD }, conns: signedIn, go: () => sleep(400) },
  "mail-13-held-right-after-sign-in": { step: "email", conns: outlook, answer: { "/ms/signin": { body: { flow: "m1", mode: "browser", url: "https://sign-in.example/" } },
    "/ms/poll": { then: () => { state = { ...state, mail_error: HELD }; conns = signedIn; }, body: { status: "ok", name: "Alex Doyle", account: "alex@northwind.example" } } },
    go: async (p) => { await card(p, "Outlook mail"); await pressOn(p, "Use Taskuary’s app"); await pressOn(p, "Sign in with Microsoft"); await sleep(4000); } },
  "about-1-being-read": { step: "reading", about: { ...ABOUT, name: "", role: "", org: "", signature: "", systems: [], reading: { state: "running" }, drafts: {}, progress: { text: "Reading your sent emails: 40 of 120", n: 40, of: 120 } } },
  "about-1b-signature-first": { step: "reading", about: { ...ABOUT, name: "", role: "", org: "", systems: [], reading: { state: "running" }, drafts: {}, progress: { text: "Reading the emails you received: 230 of 1,272", n: 230, of: 1272 } } },
  "about-2-ready": { step: "reading" },
  "about-3-agent-in-the-signature": { step: "reading", about: { ...ABOUT, signature: `${ABOUT.signature}\nDrafted with Miso, my Taskuary AI assistant` } },
  "wall-1-to-set-up": { step: "reading", more: WALL_LEFT },
  "wall-2-said-no": { step: "reading", more: WALL_LEFT, answer: { "/setup/wall": { body: { error: "the permission Windows asked for was not given" } } }, go: (p) => pressOn(p, "Set up") },
  "wall-3-still-going": { step: "reading", more: { ...WALL_LEFT, wall: { walled: false, press: "", building: true, line: "Taskuary is still locking your folders away from your AI (3 of 9 done)" } } },
  "done-after-the-sandbox": { step: "reading", more: WALL_LEFT, answer: { "/setup/wall": { then: () => { state = at(base, "done"); }, body: { walled: true } } }, go: async (p) => { await pressOn(p, "Set up"); await sleep(2500); } },
  "done": { step: "done", go: () => sleep(5200) },
  "dev": { step: "done", go: async (p) => { await (await p.waitForSelector('[data-tq-setup-more="dev"]')).click(); await sleep(500); } },
  // the same Outlook choice on its Connections card
  "connections-outlook": { step: "ai", more: { dismissed: true, first_time: false }, conns: outlook, page: "#connector=outlook", raw: true, go: async (p) => { await pressOn(p, "Use Taskuary’s app"); } },
  "recovery": { step: "ai", raw: true, more: { ais: null } },
};

try {
  base = await fetch(`${h.fixtureApi}/api/setup/first-run`, { headers: { "X-Taskuary-Token": h.token } }).then((r) => r.json());
  if (!VIDEO) for (const [width, dark] of [[1280, false], [800, false], [480, false], [1280, true]]) {
    const page = await newPage(width, dark), tag = dark ? "dark" : width;
    for (const [name, x] of Object.entries(SHOTS)) {
      if (ONLY && !name.startsWith(ONLY)) continue;
      state = { ...at(base, x.step), ...x.more }; conns = x.conns || ((c) => c); answer = x.answer || {}; gets = x.gets || {}; about = x.about || ABOUT;
      try {
        await page.goto("about:blank"); await (x.raw ? page.goto(h.ui + (x.page || "")).then(() => sleep(2500)) : open(page)); await x.go?.(page);
        if (!x.raw || x.page) sizes[`${name} ${tag}`] = await measure(page);
      } catch (e) { said.push(`${name} ${tag}: ${e.message.split("\n")[0]}`); }
      await page.screenshot({ path: path.join(OUT, `${name}-${tag}.png`) });
    }
    if (page.errors.length) said.push(`page errors ${tag}: ${[...new Set(page.errors)].join(" | ")}`);
    await page.close();
  }
  if (VIDEO) {
    // the whole walk as he would press it: a key refused and left, an AI that passes, Outlook with each app, its sign-in, his answers, the sandbox, done
    state = at(base, "ai"); conns = outlook; about = ABOUT;
    answer = { "/first-run/key": { after: 1800, body: { ok: false, why: REFUSED } },
      "/first-run/ai": { after: 2500, then: () => { state = at(base, "email"); }, body: () => ({ ...state, ok: true }) },
      "/ms/signin": { body: { flow: "m1", mode: "browser", url: "https://sign-in.example/" } }, "/ms/poll": { after: 1500, then: () => { state = at(base, "reading"); }, body: { status: "ok", name: "Alex Doyle", account: "alex@northwind.example" } },
      "/first-run/about": { then: () => { state = { ...at(base, "reading"), ...SHOTS["wall-1-to-set-up"].more }; }, body: ABOUT }, "/about/accept": { body: {} },
      "/cli/setup/wall": { after: 1800, then: () => { state = at(base, "done"); }, body: { ok: true } } };
    const page = await newPage(1280); await open(page);
    const rec = await record(page, path.join(OUT, "video"));
    await sleep(1200); await card(page, "Anthropic API"); await sleep(900); await page.type("[data-tq-setup-scope] input[type=password]", "made-up-key", { delay: 30 }); await pressOn(page, "Connect"); await sleep(3200);
    await pressOn(page, "Pick a different AI"); await sleep(1200); await card(page, "Claude"); await sleep(4000);
    await card(page, "Outlook mail"); await sleep(1500); await pressOn(page, "Use Taskuary’s app"); await sleep(1000); await pressOn(page, "Use your own app"); await sleep(1000); await pressOn(page, "Use Taskuary’s app"); await sleep(800);
    await pressOn(page, "Sign in with Microsoft"); await sleep(5500);
    await pressOn(page, "Looks right"); await sleep(1800); await pressOn(page, "Set up"); await sleep(5500);
    await rec.stop({ sheet: 24 });
    if (page.errors.length) said.push(`page errors: ${page.errors.join(" | ")}`);
  }
} catch (e) { said.push(`FAILED: ${e.stack}`); }
finally {
  await writeFile(path.join(OUT, VIDEO ? "said-video.txt" : "said.txt"), `${said.join("\n") || "nothing went wrong"}\n`);
  if (!VIDEO) await writeFile(path.join(OUT, "sizes.json"), JSON.stringify(sizes, null, 1).replace(/\n\s{3,}/g, " "));
  console.log(said.join("\n") || "nothing went wrong"); await h.close();
}
