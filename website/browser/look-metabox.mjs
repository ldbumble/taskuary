import { mkdir, writeFile } from "node:fs/promises"; import path from "node:path";
process.env.TASKUARY_FIXTURE_GALLERY = "1";
const { startHarness } = await import("./harness.mjs");
const OUT = path.resolve(process.argv[2]), W = +process.argv[3], theme = process.argv[4], log = [], sleep = (ms) => new Promise((r) => setTimeout(r, ms));
await mkdir(OUT, { recursive: true }); const h = await startHarness({ fresh: true });
const api = (p, body) => fetch(`${h.fixtureApi}${p}`, { method: body ? "POST" : "GET", headers: { "Content-Type": "application/json", "X-Taskuary-Token": h.token }, body: body && JSON.stringify(body) }).then((r) => r.json());
const fx = (p, b) => api(`/api/fixture/gallery/${p}`, b);
const tool = (t, name, args) => fetch(`${h.fixtureApi}/api/mcp?task=${t.taskId}`, { method: "POST", headers: { "Content-Type": "application/json", ...t.headers }, body: JSON.stringify({ jsonrpc: "2.0", id: 1, method: "tools/call", params: { name, arguments: args } }) }).then((x) => x.json());
try {
  for (const [title, q, choices] of [["Renew the expense tool", "Which plan should I renew? I would take Basic, the approval flow is the same."], ["Signage order", "Which size should the signs be?"], ["Offsite agenda", "Who should lead the first session?"]]) {
    const t = await fx("task", { title, prompt: title }); await tool(t, "ask_owner", { question: q, ...(choices ? { choices } : {}) }); await fx("end", { taskId: t.taskId, text: "It is ready for you.", trace: [] }); await sleep(1100); }
  const page = await h.newPage(); page.on("pageerror", (e) => log.push(`pageerror ${e.message}`));
  await page.setViewport({ width: W, height: W < 600 ? 844 : 900, deviceScaleFactor: 2 }); await page.emulateMediaFeatures([{ name: "prefers-color-scheme", value: theme }]);
  await page.goto(h.ui, { waitUntil: "domcontentloaded" }); await page.waitForSelector("[data-tq-view-switch]", { timeout: 60000 }); await sleep(1500);
  await page.evaluate(() => [...document.querySelectorAll("button,[role=tab],a")].find((e) => /^MetaChat$/i.test((e.getAttribute("aria-label") || e.textContent).trim()))?.click()); await sleep(3500);
  const look = () => page.evaluate(() => { const v = document.querySelector("[data-tq-meta-history]"), b = [...document.querySelectorAll(".tq-aui-composer")].find((e) => e.offsetHeight), last = [...v.children].at(-1); return { room: v.clientHeight, top: Math.round(v.scrollTop), lastAt: Math.round(last.getBoundingClientRect().top), box: b.offsetHeight, bottom: Math.round(b.getBoundingClientRect().bottom), to: document.querySelector("[data-tq-meta-to]")?.innerText.replace(/\s+/g, " "), work: Math.round(document.querySelector(".tq-mt-work")?.getBoundingClientRect().height || 0) }; });
  const shot = async (n) => { log.push(`${n} ${JSON.stringify(await look())}`); await page.screenshot({ path: path.join(OUT, `mb-${n}-${W}-${theme}.png`), captureBeyondViewport: false }); };
  const put = async (w) => { await page.evaluate((v) => { const e = [...document.querySelectorAll("textarea.tq-aui-input")].find((x) => x.offsetHeight); e.focus(); Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, "value").set.call(e, v); e.dispatchEvent(new Event("input", { bubbles: true })); e.scrollTop = e.scrollHeight; }, w); await sleep(400); };
  const five = "Take Basic, with these in mind:\n- keep the approval flow\n- twelve seats, not fifteen\n- start on the 1st\nAnd send me the receipt.", long = Array.from({ length: 30 }, (_, i) => `${i + 1}. a line of the notes I pasted`).join("\n");
  const run = async (who) => { await put(""); await shot(`${who}-empty`); await put("Take Basic"); await shot(`${who}-one`); await put("Take Basic\nand tell me"); await shot(`${who}-two`); await put(five); await shot(`${who}-five`); await put(long); await shot(`${who}-long`); await put(""); await shot(`${who}-back`); };
  await run("plain");
  log.push(`pressed ${await page.evaluate(() => { const b = [...document.querySelectorAll("[data-tq-meta-show]")][0]; b?.click(); return b?.textContent; })}`); await sleep(2500);
  await run("answer");
  for (const [title, ago, steps] of [["Compare three phone plans", 74, [{ name: "WebFetch", args: { url: "https://plans.vendor.example/business" } }]], ["Reconcile the card feed", 611, [{ name: "Read", args: { file_path: "exports/november.csv" } }]]]) { const t = await fx("task", { title, ask: title }); await fx("work", { taskId: t.taskId, ago, steps }); } await sleep(5000);
  await run("work");
  await page.evaluate(() => document.querySelector(".tq-mt-head")?.click()); await sleep(900); await put(five); await shot("open-five");
} catch (e) { log.push(`FAILED ${e.stack}`); }
await writeFile(path.join(OUT, `log-mb-${W}-${theme}.txt`), log.join("\n") + "\n"); console.log(log.join("\n")); await h.close(); process.exit(0);
