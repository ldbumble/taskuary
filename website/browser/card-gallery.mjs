// THE CARD GALLERY (not a test: nothing here runs in CI). node browser/card-gallery.mjs <out folder>      ONLY=pdf,bulk narrows it
// The owner, 2026-11-25: "make sure cards are showing up correct - from json-render charts, to pdf / markdown / PowerPoint / Excel / images /
// videos (or multiples of these), and then email sending / GitHub PRs / any card that has an action on it ... bulk ones, steps through multiple
// requests, brings up browsers when needed, cards for approval". One task per shape in a disposable home, each raised the way an agent raises
// it - Taskuary's own tools over /api/mcp, files made in its folder (fixture_gallery.py) - then opened on the real task page in Chrome and shot
// wide, narrow and dark, and the presses a card has pressed (a tick, Open, Send, a press that fails, Connect, Download all). The shots are for
// looking at: README.txt beside them says what each shape was answered, which buttons stood, and what the page said that it should not.
// SIZE=1: EVERY CARD KEEPS ITS BOX (the owner, 2026-12-03: "All cards never change size from when they're rendered ever regardless of what you
// press, move on etc.") - each shape seeded afresh for each way a card is settled (his press, a second press, his no, his line past it, a
// press that fails, a restart then his press), every painted frame read: each card's height from its first draw, and where the chat stood.
// SIZE.txt is the table: kind x settle -> each card's heights seen, frames in which the last card's foot stood below the view, moves up.
// RECORD=1 (or REC=1) with SIZE=1: each settle filmed too (recorder.mjs) under <out>/rec/<kind>-<settle>.
import { inTheme } from "./harness.mjs";
import { execFileSync } from "node:child_process";
import { existsSync } from "node:fs";
import { mkdir, readFile, writeFile } from "node:fs/promises";
import path from "node:path";

const CHROME = "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
process.env.TASKUARY_FIXTURE_GALLERY = "1";
if (process.platform === "win32") { process.env.TASKUARY_BROWSER_PLAIN_ENV ||= "1"; if (existsSync(CHROME)) process.env.TASKUARY_BROWSER_EXECUTABLE ||= CHROME; }
const { startHarness } = await import("./harness.mjs");
const { gaps, gapWords } = await import("./gaps.mjs");
const { record } = await import("./recorder.mjs");
const { pixels } = await import("./pixels.mjs");

const OUT = path.resolve(process.argv[2] || "card-gallery-out"), ONLY = (process.env.ONLY || "").split(",").filter(Boolean);
const VIEWS = process.env.VIEWS ? process.env.VIEWS.split(",").map((v) => { const [w, theme = "light"] = v.split(":"); return [Number(w), theme, `${w}-${theme}`]; })
  : [[1440, "light", "wide"], [430, "light", "narrow"], [1440, "dark", "dark"]];
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
// ...git's own launcher where there is one (Git for Windows' cmd\git.exe): the bare program beside it cannot push without the rest of its PATH
const GITS = execFileSync(process.platform === "win32" ? "where" : "which", process.platform === "win32" ? ["git"] : ["-a", "git"], { encoding: "utf8" }).trim().split(/\r?\n/);
const GIT = GITS.find((g) => /[\\/]cmd[\\/]git\.exe$/i.test(g)) || GITS[0];
const h = await startHarness({ fresh: true, bin: path.dirname(GIT) }), said = [];
const api = (p, body, method = body ? "POST" : "GET") => fetch(`${h.fixtureApi}${p}`, { method, headers: { "Content-Type": "application/json", "X-Taskuary-Token": h.token },
  body: body && JSON.stringify(body) }).then(async (r) => { const t = await r.text(); try { return JSON.parse(t); } catch { return t; } });
// ...a stand-in that could not be made is said (NOT SEEDED), never worked on as if it were there
const fx = async (p, body) => { const r = await api(`/api/fixture/gallery/${p}`, body); if (typeof r === "string" || r?.detail) throw new Error(`fixture ${p}: ${JSON.stringify(r).slice(0, 200)}`); return r; };
// one tool call of the task's agent, over the route its CLI's MCP client posts to: what it was answered
const agent = async (t, name, args = {}) => {
  const r = await fetch(`${h.fixtureApi}/api/mcp?task=${t.taskId}`, { method: "POST", headers: { "Content-Type": "application/json", ...t.headers },
    body: JSON.stringify({ jsonrpc: "2.0", id: 1, method: "tools/call", params: { name, arguments: args } }) }).then((x) => x.json());
  const res = r.result || {}, text = res.content?.[0]?.text || JSON.stringify(r.error || r);
  t.said.push(`    ${name}${res.isError ? " REFUSED" : ""}: ${text.replace(/\s+/g, " ").slice(0, 260)}`);
  t.trace.push({ name, args, result: text, err: !!res.isError });
  let json = null; try { json = JSON.parse(text); } catch { /* words */ }
  return { text, err: !!res.isError, json };
};
// ...and its agent takes a moment over his line before it raises anything, as any agent does: the chat orders a card and a line by the second
const task = async (title, ask, more = {}) => { const t = { ...(await fx("task", { title, ask, ...more })), said: [], trace: [] }; await sleep(1100); return t; };
const files = async (t, ...names) => (await fx("files", { taskId: t.taskId, names })).paths;
const end = (t, text) => fx("end", { taskId: t.taskId, text, trace: t.trace });
const LETTERS = ["erin", "gail", "paula"].map((who) => ({ to: `${who}@northwind.example`, subject: "The ledger portal is live Monday",
  text: `Hello ${who[0].toUpperCase()}${who.slice(1)},\n\nYour invoices move to the ledger portal on Monday - nothing to do on your side.\n\nAlex` }));
const PRS = [
  { number: 41, title: "Counts match the view", propose: "merge", found: "Counts now follow the view. 7 checks passed.", said: [{ who: "Ray Colton", text: "Works for me on the Removed view too." }],
    act: { how: "merge", why: "Makes the counts match the list you are looking at. Safe: it only reads, and touches no data. It helps, because the wrong count is what people reported. I ran its tests and tried both views. I recommend merging it." } },
  { number: 42, title: "Export runs in the background", propose: "merge", found: "Moves the export off the page. 12 checks passed.", said: [{ who: "Gail Moreno", text: "Will this keep the old file name?" }],
    act: { how: "merge", why: "Large exports no longer freeze the page. Safe: same data, same permissions. It moves the reporting work forward. I exported 40,000 rows and compared both files, and the name is unchanged. I recommend merging it." } },
  { number: 43, title: "New date library", propose: "close", found: "Swaps the date library. Nothing uses what it adds.", said: [{ who: "review-bot", text: "package.json:18 - The new library is no longer maintained." }],
    act: { how: "close", text: "Thanks for this. We are staying with the current library, which is still maintained.", why: "Replaces the date library and changes nothing you would see. Risky: the new one is no longer maintained. It does not help the project. I recommend closing it." } }];
const prs = async (n) => { await fx("world", { connect: ["github"], github: true }); const its = PRS.slice(0, n);
  const { taskId } = await api("/api/fixture/review-rows", { title: n > 1 ? "Pull requests on northwind/portal" : "Counts match the view", own: true, source: "batch:github:northwind/portal", rows: [],
    ask: "See if these should go in.", answer: "I read each one.", items: its.map(({ act, ...x }) => ({ repo: "northwind/portal", ...x })) });
  const t = { ...(await fx("agent", { taskId })), said: [], trace: [] }, acts = its.map((x) => ({ number: x.number, ...x.act }));
  await agent(t, "propose", { kind: "git", ...(n > 1 ? { items: acts } : acts[0]) }); return t; };
const POST = "We compared three expense tools for a 40-person team. What mattered most was the approval flow, not the price.";
const VIEW = { title: "Payworth seats", state: { seats: 40 }, root: "g", elements: {
  g: { type: "grid", props: { cols: 1 }, children: ["k", "s", "row"] },
  k: { type: "stats", props: { items: [{ label: "Per month", format: "currency", value: { $expr: "seats * 12" } }, { label: "Per year", format: "currency", value: { $expr: "seats * 12 * 12" } },
    { label: "Cheapest paid", value: 200, format: "currency", note: "Payworth Basic", trend: { dir: "up", text: "+$340 to Pro" } }] } },
  s: { type: "slider", props: { label: "Seats", value: { $bindState: "/seats" }, min: 5, max: 200, step: 5 } },
  row: { type: "grid", props: { cols: 2 }, children: ["c", "t"] },
  c: { type: "chart", props: { kind: "bar", title: "Per month", format: "currency", points: [{ label: "Spendly Free", value: 0 }, { label: "Payworth Basic", value: 200, highlight: true }, { label: "Payworth Pro", value: 540 }] } },
  t: { type: "table", props: { title: "What each plan costs", columns: ["Plan", { label: "Per month", format: "currency" }, { label: "Per person", format: "currency" }],
    rows: [["Spendly Free", 0, 0], ["Payworth Basic", 200, 5], ["Payworth Pro", 540, 13.5]] } } } };
const CHARTS = { title: "Invoices this quarter", root: "g", elements: { g: { type: "grid", props: { cols: 2 }, children: ["l", "p"] },
  l: { type: "chart", props: { kind: "line", title: "Open invoices by week", points: [12, 15, 9, 14, 7, 5].map((v, i) => ({ label: `W${i + 1}`, value: v })) } },
  p: { type: "chart", props: { kind: "pie", title: "By vendor", points: [{ label: "Payworth", value: 6 }, { label: "Trainly", value: 3 }, { label: "Spendly", value: 2 }] } } } };

// EACH SHAPE: a task, what its agent calls, and its turn's end. `press`: what is pressed on it after it is shot - a step each, shot again
const one = (title, ask, names, text, press) => async () => { const t = await task(title, ask); await agent(t, "show", { files: await files(t, ...names) }); await end(t, text); return { ...t, press }; };
const SHAPES = {
  sql: async () => {
    const t = await task("Review a long SQL change", "Prepare a sample update.");
    const w = await fx("world", { connect: ["mssql"], lands: ["mssql"], delay: 1.5 });
    await agent(t, "propose", { kind: "act", action: "run_tool", type: "mssql", connector_id: w.connectors.mssql,
      query: ["SET XACT_ABORT ON;", ...Array.from({length: 28}, (_, i) => "-- Check sample row " + i),
        "UPDATE Example SET Reviewed = 1 WHERE Id = 1;"].join("\n"), max_rows: 5, why: "you asked to review the update" });
    await end(t, "The sample is ready for review.");
    return { ...t, press: [[/^Approve$/, "approved", 5000]] };
  },
  sqlopen: async () => {
    const t = await SHAPES.sql();
    t.press.unshift([/^Show all$/, "expanded", 600]);
    return t;
  },
  view: async () => { const t = await task("Payworth seats, worked out", "What would Payworth cost us by seats?"); await agent(t, "show", VIEW); await end(t, "Move the slider - the cost follows it."); return t; },
  // ...a call Taskuary refused keeps its row, "not run", where it stood - over the view and the card that came after it (the design judge, 2026-12-07)
  notrun: async () => { const t = await task("Who is late, and a chaser", "Show me the plans and ask Gail about the Payworth invoice.");
    await agent(t, "propose", { kind: "system" }); await agent(t, "show", VIEW);
    await agent(t, "propose", { kind: "email", to: "gail.moreno@northwind.example", subject: "Payworth invoice 1001", text: "Hi Gail,\n\nIs invoice 1001 from Payworth still open on your side?\n\nThanks,\nAlex" });
    await end(t, ""); return { ...t, press: [[/^Send/, "sent"]] }; },
  // ...a table whose column is codes (reportRows.isCode, walk 35: invoice ids drew as "1,001") beside measures that stay grouped
  ids: async () => { const t = await task("Overdue invoices", "Show me the overdue invoices.");
    await agent(t, "show", { title: "Overdue invoices", root: "t", elements: { t: { type: "table", props: { columns: ["Invoice", "Customer", { label: "Amount", format: "currency" }, "Units", "Days overdue"],
      rows: [[1001, "Payworth", 1200, 1500, 95], [1002, "Payworth", 480.5, 15000, 64], [1004, "Spendly", 2210, 300, 71]] } } } });
    await end(t, "Three invoices are more than 60 days overdue."); return t; },
  // ...one question asked is headed as one (questionsCard.asksTitle)
  onequestion: async () => { const t = await task("Friday delivery window", "Tell the customers about Friday's delivery change.");
    await agent(t, "ask_owner", { question: "What is the new delivery window on Friday?", found: "The carrier moved Friday's run. Its notice names no new window, and 14 customers have a delivery that day." }); await end(t, ""); return t; },
  // ...EVERY OTHER BLOCK A VIEW CAN HOLD, in one view (the card design pass, 2026-12-11: the gallery drew stats, a slider, charts and a table only):
  // who can make which times, a checklist, steps, a list, a note, badges, a select, buttons and words with a title
  blocks: async () => { const t = await task("Offsite plan, all on one view", "Lay out the offsite plan for me.");
    await agent(t, "show", { title: "Offsite plan", state: { room: "North" }, root: "g", elements: {
      g: { type: "grid", props: { cols: 1 }, children: ["who", "row", "n", "b", "pick", "rooms", "words"] },
      who: { type: "availability", props: { title: "Who can make which times", minutes: 60, people: [
        { name: "Erin Blake", ranges: [{ day: "Tue", from: "09:00", to: "12:00" }, { day: "Wed", from: "13:00", to: "17:00" }] },
        { name: "Gail Moreno", ranges: [{ day: "Tue", from: "10:00", to: "15:00" }] },
        { name: "Ray Colton", ranges: [{ day: "Tue", from: "10:30", to: "12:00" }, { day: "Wed", from: "09:00", to: "11:00" }] }, { name: "Paula Vance" }] } },
      row: { type: "grid", props: { cols: 2 }, children: ["c", "s"] },
      c: { type: "checklist", props: { title: "Before Friday", items: [{ text: "Book the bus", done: true }, { text: "Send the menu to the caterer" }, { text: "Print the agenda" }] } },
      s: { type: "steps", props: { title: "On the day", items: ["Bus leaves 8:30", "Talks 10:00-12:00", "Lunch at the lake"] } },
      n: { type: "note", props: { tone: "warning", title: "Paula has not replied", text: "Tuesday 10:30-12:00 suits the other three." } },
      b: { type: "grid", props: { cols: 1 }, children: ["b1", "b2", "b3"] },
      b1: { type: "badge", props: { text: "Budget $5,000", variant: "secondary" } }, b2: { type: "badge", props: { text: "40 people", variant: "outline" } },
      b3: { type: "badge", props: { text: "Bus booked", variant: "success" } },
      pick: { type: "select", props: { label: "Room", column: "Room", value: { $bindState: "/room" } } },
      rooms: { type: "table", props: { title: "Rooms", rows: [{ Room: "North", Seats: 40 }, { Room: "Lakeside", Seats: 60 }, { Room: "Library", Seats: 25 }] } },
      words: { type: "text", props: { title: "What I would do", text: "Hold **Tuesday 10:30-12:00** and ask Paula once more by Wednesday." } } } });
    await end(t, "The plan is on the view."); return t; },
  charts: async () => { const t = await task("Invoices this quarter", "Chart the open invoices."); await agent(t, "show", CHARTS); await end(t, "Open invoices are down to 5, most of them Payworth's."); return t; },
  pdf: one("Offsite budget as a PDF", "Make the offsite budget a PDF.", ["offsite-budget.pdf"], "The budget is a two-page PDF."),
  markdown: one("Expense tools write-up", "Write up the three expense tools.", ["expense-tools.md"], "The write-up is ready."),
  // ...a table far wider than any chat (the owner, 2026-12-05: it ran off the screen): it stays in its card and scrolls inside
  widemd: one("Vendor renewals write-up", "Write up every vendor renewal.", ["vendor-renewals-wide.md"], "The write-up is ready."),
  pptx: one("Launch deck", "Make a three-slide deck for the launch.", ["ledger-launch.pptx"], "The deck has three slides."),
  xlsx: one("Open invoices workbook", "Put the open invoices in a workbook.", ["open-invoices.xlsx"], "The workbook has two sheets."),
  csv: one("Open invoices as CSV", "Export the open invoices as CSV.", ["open-invoices.csv"], "Four rows exported."),
  // ...LONG FILES (round 35: a 247-line diff folded to 12 lines stood in a fixed box, a blank band over "Show all"): each shot folded, then open
  diff: one("The totals fix as a diff", "Show me the diff of the totals fix.", ["totals-fix.diff"], "The diff is 247 lines.", [[/^Show all \d+ lines$/, "open"]]),
  log: one("The import run's log", "Show me the import log.", ["import-run.log"], "The run's log, 300 lines.", [[/^Show all \d+ lines$/, "open"]]),
  text: one("Vendor notes as text", "Put the vendor notes in a text file.", ["vendor-notes.txt"], "The notes, 180 lines.", [[/^Show all \d+ lines$/, "open"]]),
  longcsv: one("Every invoice this year", "Export every invoice this year.", ["all-invoices.csv"], "240 rows exported."),
  image: one("Chart of open invoices", "Draw the open invoices as a picture.", ["open-invoices.png"], "Here is the chart."),
  images: one("Three versions of the banner", "Make three versions of the banner.", ["banner-one.png", "banner-two.png", "banner-tall.png"], "Three versions - pick one."),
  video: one("Walkthrough clip", "Record a short walkthrough.", ["portal-walkthrough.mp4"], "The clip is four seconds."),
  mix: one("Everything for the board", "Put together the board pack.", ["board-pack.pdf", "board-notes.md", "board-deck.pptx", "board-numbers.xlsx", "board-export.csv", "board-chart.png", "board-clip.mp4"],
    "The board pack: seven files.", [["pick:board-deck.pptx", "deck"], ["pick:board-numbers.xlsx", "sheet"], ["pick:board-clip.mp4", "clip"], ["pick:board-notes.md", "notes"], [/^Download all$/, "downloaded", 2500]]),
  // ...separate calls are separate artifacts: a picture and a sheet, each shown by its own call in one turn
  separate: async () => { const t = await task("A chart and its numbers", "Chart the invoices and give me the numbers."); const [a, b] = await files(t, "invoices-chart.png", "invoices.xlsx");
    await agent(t, "show", { files: [a] }); await agent(t, "show", { files: [b] }); await end(t, "The chart, and the workbook behind it."); return t; },
  email: async () => { const t = await task("Bus quote for the offsite", "Ask Ray for a bus quote and attach the budget.");
    await files(t, "offsite-budget.pdf", "open-invoices.xlsx");
    await agent(t, "propose", { kind: "email", to: "ray.colton@northwind.example", cc: ["gail.moreno@northwind.example"], subject: "Bus for the March offsite",
      text: "Hi Ray,\n\nCould you quote a bus for 40 people on March 12? The budget is attached.\n\nThanks,\nAlex", attach: ["offsite-budget.pdf", "open-invoices.xlsx"], why: "he asked for the quote" });
    await end(t, "The email to Ray is set up with the budget attached."); return { ...t, press: [[/^Send/, "sent"]] }; },
  // ...A NAME TOO LONG FOR THE STUB (the owner, 2026-12-14: a display name ran onto a second line, its last word alone): one line each, cut with
  // its whole value on hover - beside a short one that fits
  names: async () => { const t = await task("Vendor review, the long names", "Answer Gail about the vendor review, copying Erin and Paula.", { mail: "Hi Alex, could we go over the vendor plans this week? Gail",
      from_name: "Moreno-Blake, Gail D. at NORTHWIND HOLDINGS", from_email: "gail.moreno-blake@holdings.northwind.example" });
    await agent(t, "propose", { kind: "email", to: "gail.moreno-blake@holdings.northwind.example", cc: ["erin@northwind.example", "paula.vance-accounts-payable@holdings.northwind.example"],
      subject: "The vendor review", text: "Hi Gail,\n\nCould we go over the three vendor plans on Thursday?\n\nThanks,\nAlex" });
    await end(t, "The email to Gail is set up."); return { ...t, press: [[/^Send/, "sent"]] }; },
  reply: async () => { const t = await task("Erin asks for the plans", "Answer Erin.", { mail: "Hi Alex, could you send me the vendor plans before Friday? Thanks, Erin" });
    await agent(t, "propose", { kind: "reply", text: "Hi Erin,\n\nYes - the three plans are below, and I would go with Payworth Basic.\n\nAlex" });
    await end(t, "The reply to Erin is set up."); return { ...t, press: [[/^Send/, "sent"]] }; },
  // ...a form signed with his saved signature (handsign): the file on its card opens SIGNED, the bytes his Send carries (the owner, 2026-11-29)
  signform: async () => { const t = await task("Sign the offsite budget", "Sign the budget and send it back to Erin.", { mail: "Hi Alex, could you sign page 2 of the budget and send it back? Erin" });
    await fx("handsign", {}); await files(t, "offsite-budget.pdf");
    await agent(t, "sign_form", { file: "offsite-budget.pdf", sign: { page: 2, box: [300, 90, 240, 50] }, date: true });
    await agent(t, "propose", { kind: "reply", text: "Hi Erin,\n\nSigned - it is attached.\n\nAlex", attach: ["offsite-budget-signed.pdf"] });
    await end(t, "The budget is signed on page 2; the reply to Erin carries it.");
    return { ...t, press: [[(page) => page.click("[data-tq-reply-file='offsite-budget-signed.pdf']").then(() => "opened the file on the card"), "opened", 4000],
      [async (page) => { const f = await (await page.$(".MuiDialog-container iframe"))?.boundingBox(); if (!f) return "NO VIEWER";
        await page.mouse.click(f.x + f.width / 2, f.y + f.height / 2); await page.keyboard.press("End"); return "its last page, where it signs"; }, "page2", 2500]] }; },
  // ...and with no signature saved, his card asking for one (handsign.asked): its press opens Settings at Your signature, and his save there
  // settles it (the owner, 2026-11-30)
  signneeded: async () => { const t = await task("Sign the field trip slip", "Sign the slip and send it back to Erin.", { mail: "Hi Alex, could you sign the field trip slip and send it back? Erin" });
    await fx("handsign", {});
    const ink = Buffer.from(await (await fetch(`${h.fixtureApi}/api/hand-signature/image`, { headers: { "X-Taskuary-Token": h.token } })).arrayBuffer()).toString("base64");
    await api("/api/hand-signature", null, "DELETE"); await files(t, "offsite-budget.pdf");
    await agent(t, "sign_form", { file: "offsite-budget.pdf", sign: { page: 2, box: [300, 90, 240, 50] } });
    await end(t, "");
    return { ...t, press: [[/^Add your signature$/, "settings"],
      [async (page) => { const r = await fetch(`${h.fixtureApi}/api/hand-signature`, { method: "PUT", headers: { "Content-Type": "application/json", "X-Taskuary-Token": h.token },
        body: JSON.stringify({ data: ink }) }); await page.evaluate((id) => { location.hash = `task=${id}`; }, t.taskId); return `saved his signature (${r.status})`; }, "saved", 4000]] }; },
  // ...HIS SKILL, ANYWHERE IT USES ONE, OPENS (the owner, 2026-11-30): the skill it read, on its row; the skills its words name, linked; one named
  // and never opened, said so on its steps. Pressed: its steps opened, then the skill's name on its row - Reports -> Skills, that one
  skilluse: async () => {
    const SK = (n, d, b) => `---\nname: ${n}\ndescription: "${d}"\n---\n\n# ${n}\n\n${b}\n`;
    for (const [n, d, b] of [["vendor-payment-question", "Answer a vendor asking where their payment is.", "1. Find the invoice.\n2. Reply with when it is paid."],
      ["website", "How the site's pages read.", "Short lines, one idea each."]]) await api(`/api/skills/${n}`, { content: SK(n, d, b) }, "PUT");
    const t = await task("Payworth asks where its payment is", "Answer Payworth.");
    await agent(t, "skills", { skill: "vendor-payment-question" });
    await end(t, "I followed `vendor-payment-question`: the invoice is scheduled for Friday. The `website` skill says how the payment page reads.");
    return { ...t, press: [[/^\d+ steps? -/, "steps"], [(page) => page.click("[data-tq-skill-link]").then(() => "pressed the skill's name on its row"), "opened", 3000]] };
  },
  // ...one letter written two ways is ONE card with a Version pick (agenttools._many, review.Versions): the second picked, the box follows
  replyversions: async () => { const t = await task("Erin asks to move the review", "Answer Erin.", { mail: "Hi Alex, could we move the vendor review to Thursday 2pm? Erin" });
    await agent(t, "propose", { kind: "reply", versions: [{ label: "Yes", text: "Hi Erin,\n\nYes - Thursday 2pm works. I will move the invite.\n\nAlex" },
      { label: "Keep Friday", text: "Hi Erin,\n\nThursday is full for me - can we keep Friday at 10?\n\nAlex" }] });
    await end(t, "Two versions of the reply to Erin - a yes and a no; pick one."); return { ...t, press: [[(page) => page.click("[data-tq-picks] li:nth-child(2) button").then(() => "picked version 1"), "picked", 1500]] }; },
  chatreply: async () => { const t = await task("Erin asks on WhatsApp", "Answer Erin.", { mail: "Are the plans ready?", channel: "whatsapp" });
    await agent(t, "propose", { kind: "reply", text: "Yes - the plans are on their way, Erin." }); await end(t, "The reply is set up."); return { ...t, press: [[/^Send/, "sent"]] }; },
  post: async () => { const t = await task("LinkedIn post, connected", "Post about the expense tools on LinkedIn."); await files(t, "expense-tools.png");
    await agent(t, "propose", { kind: "post", network: "linkedin", text: POST, picture: "expense-tools.png", then: "tell Gail it is up" });
    await end(t, "The LinkedIn post is set up with its picture."); return { ...t, press: [[/^Post to LinkedIn$/, "posted"]] }; },
  postversions: async () => {
    const t = await task("Two drafts for LinkedIn", "Write two options for one post.");
    await agent(t, "propose", { kind: "post", network: "linkedin", versions: [
      { label: "Keep Reply all", text: "I check the recipient list before I write a reply." },
      { label: "Default to the sender", text: "Sometimes a private answer makes more sense." }] });
    await end(t, "Choose a draft to edit.");
    return { ...t, press: [[(page) => page.click("[data-tq-picks] li:nth-child(2) button").then(() => "second draft"), "picked", 1000]] };
  },
  postbrowser: async () => { const t = await task("X post, not connected", "Post about the expense tools on X."); await files(t, "expense-tools.png");
    await agent(t, "propose", { kind: "post", network: "x", text: "Three expense tools, compared for a 40-person team.", picture: "expense-tools.png" });
    await end(t, "The X post is set up."); return { ...t, press: [[/^Connect X/, "connect"]] }; },
  // ...and put up through the browser: his press hands it to the agent's browser (proposals.via_browser), and each step of HIS on the way - the
  // page handed to him (hand_over), then the site's own Post held for his Approve (browsergate) - is drawn on that same card as its next press
  postvia: async () => { const t = await task("X post through the browser", "Post about the expense tools on X.");
    await agent(t, "propose", { kind: "post", network: "x", text: "Three expense tools, compared for a 40-person team." });
    await end(t, "The X post is set up."); await fx("session", { taskId: t.taskId, url: "https://x.example/compose" });
    const step = (what, f) => [async () => { await f(); return what; }, what.split(" ")[0], 3500];
    return { ...t, press: [[/^Post via the browser$/, "handed", 3000],
      step("handover the sign-in", () => agent(t, "hand_over", { what: "sign in to X", site: "x.example" })), [/^I.m done$/, "done", 3500],
      step("held the site's Post", () => fx("browserhold", { taskId: t.taskId, what: "Press Post on x.example", site: "x.example" })), [/^Approve$/, "approved", 4000]] }; },
  // ...A RESTART BETWEEN A HELD SUBMIT AND HIS PRESS (walks 33/34: an empty white frame stood above the held card): a sign-in handed over and
  // done, the form's Submit held, then the session and its browser gone as a restart leaves them, and the page loaded again
  restarted: async () => { const t = await task("Register a supplier", "Register Payworth as a supplier on the vendor portal and let me review it first.");
    await fx("session", { taskId: t.taskId, url: "https://portal.vendor.example/login" });
    await agent(t, "hand_over", { what: "sign in to the Vendor Portal", site: "portal.vendor.example" }); await end(t, "The sign-in is yours.");
    const step = (what, f) => [async (page) => { await f(page); return what; }, what.split(" ")[0], 3500];
    return { ...t, press: [[/^I.m done$/, "done", 3500],
      step("held the form's Submit", () => fx("browserhold", { taskId: t.taskId, what: 'click the "Submit registration" button on portal.vendor.example', site: "portal.vendor.example" })),
      step("restarted and loaded again", async (page) => { await fx("down", { taskId: t.taskId }); await page.reload({ waitUntil: "domcontentloaded" }); await sleep(3000); })] }; },
  // ...ONE POST FOR THREE NETWORKS, ONE CALL (a routine's social posts, 2026-11-29): LinkedIn connected, X and Reddit not - one card, a tab each;
  // LinkedIn's press posts it, and X and Reddit stay one tab away. And the same three as three calls: each comes forward as the one before settles
  postset: async () => { const t = await task("Social posts for the idea", "Write posts about the idea for LinkedIn, X and Reddit."); await files(t, "expense-tools.png");
    await agent(t, "propose", { kind: "post", why: "Expanded LinkedIn thought piece. The picture shows the three tools side by side.", picture: "expense-tools.png",
      networks: [{ network: "linkedin", text: POST }, { network: "x", text: "Three expense tools, compared for a 40-person team." },
        { network: "reddit", subreddit: "smallbusiness", title: "Which expense tool for a 40-person team?", text: "We are choosing between three. What mattered most to you?" }] });
    await end(t, "The three posts are set up, a tab each."); return { ...t, press: [[/^Post to LinkedIn$/, "posted", 4000], ["tab:X (Twitter)", "x-tab", 1500]] }; },
  postline: async () => { const t = await task("Social posts, one by one", "Write posts about the idea for LinkedIn, X and Reddit."); await files(t, "expense-tools.png");
    await agent(t, "propose", { kind: "post", network: "linkedin", text: POST, picture: "expense-tools.png", why: "Expanded LinkedIn thought piece." });
    await agent(t, "propose", { kind: "post", network: "x", text: "Three expense tools, compared for a 40-person team.", why: "The short one." });
    await agent(t, "propose", { kind: "post", network: "reddit", subreddit: "smallbusiness", title: "Which expense tool for a 40-person team?", text: "We are choosing between three.", why: "For the subreddit." });
    await end(t, "The three posts are set up."); return { ...t, press: [[/^Post to LinkedIn$/, "posted", 4000]] }; },
  reddit: async () => { const t = await task("Reddit post", "Ask r/smallbusiness which expense tool they use.");
    await agent(t, "propose", { kind: "post", network: "reddit", subreddit: "smallbusiness", title: "Which expense tool for a 40-person team?", text: "We are choosing between three. What mattered most to you?" });
    await end(t, "The Reddit post is set up."); return t; },
  // ...a push is the agent's own `git push`, held by the shell gate where it goes to the default branch (shellgate.check): the held command card
  push: async () => { const { repo } = await fx("checkout", { git: GIT }); const t = await task("Fix the ledger rounding", `Fix the rounding bug in the ledger totals and push it on my press. My checkout is at ${repo}`);
    await fx("checkout", { git: GIT, repo });
    t.said.push(`    hold: ${JSON.stringify(await fx("hold", { taskId: t.taskId, command: "git push origin master", cwd: repo, about: "Push the rounding fix" })).slice(0, 260)}`);
    await end(t, "Fixed the rounding to cents and committed it in your checkout."); return { ...t, press: [[/^Approve|^Push/, "pushed", 5000]] }; },
  // ...a delete: the agent's own `rm -rf` of a folder of his, held for his press with the folder it aims at
  delete: async () => { const t = await task("Clear last year's exports", "Delete last year's invoice exports."); const dir = "/srv/exports-2025";              // ...a folder of his, outside the scratch places a delete runs in unasked
    t.said.push(`    hold: ${JSON.stringify(await fx("hold", { taskId: t.taskId, command: `rm -rf ${dir}`, about: "Delete last year's invoice exports" })).slice(0, 260)}`);
    await end(t, "The delete waits for your press."); return { ...t, press: [[/^Approve|^Delete/, "deleted"]] }; },
  pushdeploy: async () => { const { repo } = await fx("checkout", { git: GIT }); const t = await task("Fix and deploy the ledger", `Fix the rounding in the ledger and put it live. My checkout is at ${repo}`);
    await fx("checkout", { git: GIT, repo });
    await agent(t, "propose", { kind: "act", action: "push", cwd: repo, deploy: "production", why: "the rounding fix, live" });
    await end(t, "Fixed and committed; the push and the deploy wait on you."); return t; },
  pr: async () => { const { repo } = await fx("checkout", { git: GIT }); const t = await task("Rounding fix as a pull request", `Fix the rounding and open a PR. My checkout is at ${repo}`);
    await fx("checkout", { git: GIT, repo, branch: "fix-rounding" });
    await agent(t, "propose", { kind: "act", action: "open_pr", cwd: repo, repo: "northwind/ledger", title: "Keep cents in totals", body: "Rounds to two places.\n\n- totals.py: round(sum(a), 2)", why: "the rounding fix" });
    await end(t, "The pull request is set up."); return { ...t, press: [[/^Approve$/, "opened", 6000]] }; },
  // ...the same asked for with no checkout of his on the task: REFUSED at the raise (ci.pr_why - a card that cannot go is never shown), and
  // the agent's turn says so and asks for the one thing missing - the step line reads that it could not be set up
  prbare: async () => { const t = await task("A pull request, no checkout", "Open the PR for the rounding fix on the ledger.");
    await agent(t, "propose", { kind: "act", action: "open_pr", repo: "northwind/ledger", title: "Keep cents in totals", body: "Rounds to two places.\n\n- totals.py: round(sum(a), 2)", why: "the rounding fix" });
    await end(t, "No pull request is set up yet: I do not know which checkout holds the rounding fix. Where is it on your machine?"); return t; },
  comment: async () => { const t = await task("Close the loop on the issue", "Tell them it is fixed.", { source: "https://github.com/northwind/ledger/issues/12" });
    await agent(t, "propose", { kind: "act", action: "comment_issue", repo: "northwind/ledger", number: 12, body: "Fixed in the totals branch - the export rounds to cents now. Thanks for the report.", why: "close the loop" });
    await end(t, "The comment is set up."); return { ...t, press: [[/^Comment$/, "commented"]] }; },
  // ...pull requests asked about by their agent, each explained in its own words (the owner, 2026-12-27: "summary of if it's secure/is it helpful/ and
  // does it move the thing forward"), over what others wrote on it: one alone, and three on one card
  prone: () => prs(1), prthree: () => prs(3),
  // ...a pull request's merge (the owner, 2026-12-27: "when you hit approve it should never remove the buttons" - his approved merge left the chat)
  merge: async () => { await fx("world", { connect: ["github"], github: true }); const t = await task("Merge the rounding fix", "Merge the rounding fix once its checks pass.");
    await fx("merge", { taskId: t.taskId }); await end(t, "The merge is yours to press."); return { ...t, press: [[/^(Merge|Approve)/, "merged", 5000]] }; },
  issue: async () => { const t = await task("File the export bug", "File the export bug on the ledger.");
    await agent(t, "propose", { kind: "act", action: "run_tool", type: "github_issue", repo: "northwind/ledger", title: "Export drops the cents", labels: "bug",
      body: "## What happens\nThe CSV export rounds every total to whole dollars.\n\n## Expected\nTwo decimal places.", why: "he asked" });
    await end(t, "The issue is set up."); return { ...t, press: [[/^Connect GitHub$/, "connect"]] }; },
  jira: async () => { const t = await task("Comment on the ledger ticket", "Tell Erin on the ticket that it is deployed."); const w = await fx("world", { connect: ["jira"], lands: ["jira_comment"] });
    await agent(t, "propose", { kind: "act", action: "run_tool", type: "jira_comment", connector_id: w.connectors.jira, item: "NW-12", body: "Deployed this morning - the totals are right again.", why: "she asked" });
    await end(t, "The comment on NW-12 is set up."); return { ...t, press: [[/^Post comment$/, "commented"]] }; },
  // ...a write on his books: read against them before its card is drawn (reports.CHECKS) - the vendor and account by name, each with its id
  qbobill: async () => { const t = await task("Enter the Payworth bill", "Enter Payworth's November invoice in QuickBooks.");
    const w = await fx("world", { connect: ["quickbooks"], lands: ["quickbooks_bill"], books: { Vendor: { Payworth: 58 }, Account: { "Software subscriptions": 7 } } });
    await agent(t, "propose", { kind: "act", action: "run_tool", type: "quickbooks_bill", connector_id: w.connectors.quickbooks, vendor: "Payworth", amount: "200",
      account: "Software subscriptions", date: "2026-11-24", memo: "November - Basic plan, 40 seats", doc_number: "PW-1124", why: "the November invoice" });
    await end(t, "The Payworth bill is set up for your press."); return { ...t, press: [[/^Enter the bill$/, "approved"]] }; },
  // ...a write on one of his systems asked for through run_system: held as a card, whatever its type
  syswrite: async () => { const t = await task("Move the ticket to Done", "Move NW-12 to Done."); const w = await fx("world", { connect: ["jira"], lands: ["jira_move"] });
    await agent(t, "run_system", { type: "jira_move", connector_id: w.connectors.jira, item: "NW-12", status: "Done" });
    await end(t, "The move is set up for your press."); return { ...t, press: [[/^Approve$/, "approved"]] }; },
  // ...a form the agent filled on a page, its Submit held for his press with the values it sends (browsergate): the form review card
  form: async () => { const t = await task("Register with the caterer", "Fill in the caterer's order form."); await fx("session", { taskId: t.taskId, url: "https://order.vendor.example/form" });
    await fx("browserhold", { taskId: t.taskId, what: "Press Submit on the order form", site: "order.vendor.example", args: ["click", "@e12"],
      fields: [{ t: "text", v: "Northwind" }, { t: "text", v: "Gail Moreno" }, { t: "textarea", v: "Lunch for 40 on March 12, vegetarian options for 8." }] });
    await end(t, "The order form is filled in; its Submit waits for your press."); return { ...t, press: [[/^Approve$/, "approved"]] }; },
  // ...a meeting set up from who is free when (calwrite.from_people): the invite card with its slot grid
  meeting: async () => { const t = await task("Book the vendor review", "Find a time with Erin and Gail for the vendor review.");
    await agent(t, "set_up_meeting", { title: "Vendor review", note: "Hi Erin and Gail,\n\nCould we go over the vendor plans together?\n\nAlex", minutes: 30, people: [{ name: "erin@northwind.example", ranges: [{ day: "2026-12-08", from: "10:00", to: "12:00" }] },
      { name: "gail@northwind.example", ranges: [{ day: "2026-12-08", from: "11:00", to: "15:00" }] }] });
    await end(t, "The invite for Monday 11:00 is set up."); return { ...t, press: [[/^Send/, "sent"]] }; },
  bulk: async () => { const t = await task("Tell the three approvers", "Tell Erin, Gail and Paula the portal goes live Monday.");
    await agent(t, "propose", { kind: "email", items: LETTERS, why: "one note to each approver" }); await end(t, "Three emails, one card.");
    return { ...t, before: () => api("/api/fixture/outbox", { delay: 2.5 }), after: () => api("/api/fixture/outbox", { delay: 0.6 }),
      press: [["tick", "unticked"], [/^Hide$/, "hidden"], [/^Open$/, "opened"], [/^Send \d+ emails?/, "sending", 1500], [null, "finished", 9000]] }; },
  bulkposts: async () => { const t = await task("Six tips for LinkedIn", "Six LinkedIn tips about the portal.");
    await agent(t, "propose", { kind: "post", network: "linkedin", items: [1, 2, 3, 4, 5, 6].map((i) => ({ text: `Ledger portal tip ${i}: invoices in one place, approvals in two steps.` })) });
    await end(t, "Six posts, one card."); return { ...t, press: [[/^Post to LinkedIn - all/, "posting", 900], [null, "finished", 6000]] }; },
  line: async () => { const t = await task("Three separate emails", "Write to Erin, Gail and Paula - each their own email.");
    for (const x of LETTERS) await agent(t, "propose", { kind: "email", ...x, subject: `${x.subject} (${x.to.split("@")[0]})` });
    await end(t, "Three emails, one after another."); return { ...t, press: [[/^Send/, "first-sent", 3000], [/^Don't send$/, "second-not-sent", 3000], [/^Send/, "third-sent", 3000]] }; },
  shell: async () => { const t = await task("Publish the seat planner", "Publish the seat-planner package.");
    t.said.push(`    hold: ${JSON.stringify(await fx("hold", { taskId: t.taskId, command: "npm publish --access public", about: "Publish the seat-planner package" })).slice(0, 260)}`);
    await end(t, "The package is ready to publish; it waits on your press."); return { ...t, press: [[/^Dismiss$/, "dismissed"]] }; },
  handover: async () => { const t = await task("Pay the venue deposit", "Pay the venue deposit on the vendor's site."); await fx("session", { taskId: t.taskId, url: "https://pay.vendor.example/checkout" });
    await agent(t, "hand_over", { what: 'tick the "I am not a robot" box', site: "pay.vendor.example" }); await end(t, "The checkout is filled in; one step is yours."); return { ...t, press: [[/^I.m done/, "done"]] }; },
  // ...a sign-in its page asks for: ONE card says it, with I'm done and the way to the fill page - never a line over the card too
  signin: async () => { const t = await task("Download the October statement", "Get the October statement from the vendor portal.");
    await fx("session", { taskId: t.taskId, url: "https://portal.vendor.example/login" }); await fx("signin", { taskId: t.taskId, site: "portal.vendor.example", name: "Vendor portal" });
    await end(t, "The portal wants you signed in before I can download it."); return t; },
  // ...TWO EMAIL CARDS, HIS ANSWER BETWEEN THEM (walk 33, 2026-11-30): the second was told "waiting for his press" and drawn nowhere
  twoemails: async () => { const t = await task("Friday's delivery window", "Tell the two caterers and Erin and Gail that Friday's delivery moves to 7-9 am.");
    const said = "Hi,\n\nFriday's delivery window moves to 7-9 am, at the back door.\n\nAlex";
    await agent(t, "propose", { kind: "email", to: ["orders@vendor.example", "chef@vendor.example"], subject: "Friday delivery: 7-9 am", text: said });
    await agent(t, "ask_owner", { question: "What are Erin's and Gail's addresses?" }); await end(t, "The caterers' email is set up. One thing I need from you.");
    await sleep(1100); await fx("line", { taskId: t.taskId, text: "erin@northwind.example and gail@northwind.example" }); await sleep(1100);
    const two = await agent(t, "propose", { kind: "email", to: ["erin@northwind.example", "gail@northwind.example"], subject: "Friday delivery: 7-9 am, back door",
      text: "Hi Erin, hi Gail,\n\nThe caterers now come Friday between 7 and 9 am, at the back door - could one of you let them in?\n\nAlex" });
    t.said.push(`    second: ${two.text.replace(/\s+/g, " ")}`); await end(t, "Both emails wait for your press."); return t; },
  question: async () => { const t = await task("Which plan to renew", "Renew the expense tool.");
    await agent(t, "ask_owner", { question: "Which plan should I renew? I would take Basic - the approval flow is the same.", choices: ["Basic - $200/mo", "Pro - $540/mo", "Let it lapse"] });
    await end(t, "One thing I need from you before I renew."); return { ...t, press: [[/Basic - \$200/, "answered", 3000]] }; },     // ...his click on a choice is the press (questionsCard.picker)
  // ...A QUESTION WITH NO CHOICES IS THE QUESTION ALONE (the owner, 2026-11-29): no line, no Answer - he answers in the chat's box
  freeq: async () => { const t = await task("Who gets the vendor summary", "Send the weekly vendor summary.");
    await agent(t, "ask_owner", { question: "Who should the weekly vendor summary go to this time?" });
    await end(t, "One thing I need from you before I send it."); return t; },
  // ...and a card of several, some with choices: the picks drawn, the rest the question alone, no Send (the box answers it)
  mixedq: async () => { const t = await task("Before the vendor summary", "Write the weekly vendor summary.");
    await agent(t, "ask_owner", { questions: [{ question: "Which vendors go in it?" }, { question: "How long should it be?", choices: ["One page", "Three pages"] }] });
    await end(t, "Two things before I write it."); return t; },
  choice: async () => { const t = await task("Pick a plan in a view", "Show me the plans to pick from.");
    await agent(t, "show", { root: "c", elements: { c: { type: "choice", props: { label: "Which plan should I renew?", options: ["Basic - $200/mo", "Pro - $540/mo", "Let it lapse"] } } } });
    await end(t, "Pick one and I will renew it."); return { ...t, press: [[/^Pro/, "picked"]] }; },
  failed: async () => { const t = await task("A post Bluesky refuses", "Post it on Bluesky.");
    await fx("world", { connect: ["bluesky"], refuse: { bluesky_post: "Bluesky refused the post: the app password has expired - make a new one on its card." } });
    await agent(t, "propose", { kind: "post", network: "bluesky", text: "Three tools, compared." }); await end(t, "The post is set up."); return { ...t, press: [[/^Post to Bluesky$/, "failed", 4000]] }; },
  mailfails: async () => { const t = await task("An email the mailbox refuses", "Tell Omar the deposit is paid.");
    await agent(t, "propose", { kind: "email", to: "omar.keller@vendor.example", subject: "Deposit paid", text: "Hi Omar,\n\nThe venue deposit went out today.\n\nAlex" });
    await end(t, "The email to Omar is set up."); return { ...t, before: () => api("/api/fixture/outbox", { fail: "The mailbox refused the message: 550 mailbox unavailable." }),
      after: () => api("/api/fixture/outbox", { delay: 0.6 }), press: [[/^Send/, "failed", 4000]] }; },
  // ...AND THE NEXT CARD AFTER ONE THAT FAILED: both on his screen, the failed one with its Try again, the new one under it to press
  mailfailsthen: async () => { const t = await SHAPES.mailfails();
    return { ...t, press: [[/^Send/, "failed", 4000], [async () => { await agent(t, "propose", { kind: "email", to: "gail.moreno@northwind.example", subject: "Deposit paid", text: "Hi Gail,\n\nThe venue deposit went out today.\n\nAlex" });
      await end(t, "The email to Gail is set up."); }, "next", 4000]] }; },
  settings: async () => { const t = await task("Check mail more often", "Check my mail every 10 minutes, and sign my mail with my title.");
    await agent(t, "propose", { kind: "act", action: "settings", changes: { poll_minutes: 10, email_signature: "Alex Doyle\nNorthwind - Finance" }, why: "he asked" }); await end(t, "The two settings wait for your press.");
    return { ...t, press: [[/^Approve$/, "approved"]] }; },
  skill: async () => { const t = await task("How we renew vendors", "Write down how we renew a vendor.");
    await agent(t, "propose", { kind: "skill", name: "vendor-renewals", text: "---\nname: vendor-renewals\ndescription: Renew a vendor. Use when a vendor's renewal notice arrives.\n---\n# Vendor renewals\n\n1. Check the price against last year.\n2. Ask Erin to approve anything over $500.\n3. Renew, and file the receipt.", why: "he asked" });
    await end(t, "The skill page waits for your press."); return t; },
};

const errors = [];
try {
  await api("/api/setup/first-run/ai", { name: "claude" }); await api("/api/setup/dismiss", { dismissed: true });
  await api("/api/fixture/outbox", { delay: 0.6 });
  await fx("world", { connect: ["linkedin"], lands: ["linkedin_post"], github: true, delay: 0.4 });
  await mkdir(OUT, { recursive: true });
  const made = {}, SIZE = !!process.env.SIZE;
  for (const [k, f] of Object.entries(SIZE ? {} : SHAPES)) {
    if (ONLY.length && !ONLY.includes(k)) continue;
    try { made[k] = await f(); } catch (e) { said.push(`${k}: NOT SEEDED - ${e.message}`); }
  }
  const page = await h.newPage();
  // ...Chrome's own PDF viewer is a page of the browser's (chrome-extension:, chrome:): let through, or every PDF preview is a black box. All else stays shut
  page.off("request", page.fixtureRequestGuard);
  page.on("request", (r) => (/^chrome(-extension|-untrusted)?:/.test(r.url()) ? r.continue() : page.fixtureRequestGuard(r)));
  page.on("response", (r) => { if (r.status() >= 500) errors.push(`${r.status()} ${r.request().method()} ${new URL(r.url()).pathname}`); });
  page.on("pageerror", (e) => errors.push(`pageerror: ${e.message.slice(0, 300)}`)); page.on("console", (m) => { if (m.type() === "error") errors.push(m.text().slice(0, 300)); });
  await page.goto(h.ui, { waitUntil: "domcontentloaded" }); await sleep(3000);
  // what stands on the task's page: its buttons, and what a card should never read
  // ...and every box's empty space (gaps.mjs): a card, a file box or a view whose content stops far above its bottom is a finding
  const read = async () => { const r = await look(), g = await gaps(page), p = await pixels(page);
    return { ...r, ...(g.length ? { EMPTY_SPACE: gapWords(g) } : {}), ...(p.length ? { PIXELS: p } : {}) }; };
  const look = () => page.evaluate(() => { const pg = document.querySelector("[data-tq-task-page]"); if (!pg) return { none: true };
    const seen = (e) => e.getBoundingClientRect().width > 0, text = pg.innerText;
    const wide = [...pg.querySelectorAll(".tq-turn-frame, .tq-turn-frame *")].filter((e) => seen(e) && e.scrollWidth > e.clientWidth + 2 && !["auto", "scroll", "hidden"].includes(getComputedStyle(e).overflowX))
      .map((e) => `${e.tagName.toLowerCase()}.${String(e.className).split(" ")[0]} ${e.scrollWidth}>${e.clientWidth}`);
    return { frames: pg.querySelectorAll(".tq-turn-frame").length, cards: pg.querySelectorAll("[data-tq-review-card]").length, files: pg.querySelectorAll("[data-tq-turn-file]").length,
      buttons: [...pg.querySelectorAll(".tq-aui-viewport button")].filter(seen).map((b) => (b.innerText.trim() || b.getAttribute("aria-label") || "").replace(/\s+/g, " ") + (b.disabled ? " (off)" : "")).filter(Boolean).join(" | "),
      junk: ["could not be drawn", "{\"", "TASKUARY-", "[object Object]", "undefined", "NaN", "```", "no preview"].filter((w) => text.includes(w)), overflow: [...new Set(wide)].slice(0, 6),
      imgs: [...pg.querySelectorAll("img")].filter(seen).map((i) => `${(i.getAttribute("src") || "").split("/").slice(-1)[0].slice(0, 40)}:${i.naturalWidth ? "ok" : "BROKEN"}`).join(","),
      focus: (({ tagName: n, className: c } = document.activeElement || {}) => `${String(n || "").toLowerCase()}.${String(c || "").split(" ")[0]}`)(),
      video: [...pg.querySelectorAll("video")].map((v) => `video ${v.videoWidth}x${v.videoHeight} ready=${v.readyState}`).join(","), pageX: document.documentElement.scrollWidth > innerWidth + 2,
      // ...and a table or a page of words sized by its lines (taskOutputs.linesFit): the room its wait held against the room it took - a gap is a jump
      fit: [...pg.querySelectorAll("[data-tq-fit]")].filter(seen).map((e) => { const probe = Object.assign(document.createElement("div"), { style: `height:${e.dataset.tqFit || "0"}` });
        e.parentElement.append(probe); const held = probe.getBoundingClientRect().height; probe.remove();
        return `held ${e.dataset.tqFit ? Math.round(held) : "?"}px, took ${Math.round(e.getBoundingClientRect().height)}px`; }).join(", "),
      // ...and every link to one of his skills (skillLinks.js), with the place it opens
      skills: [...pg.querySelectorAll("a[href^='#skill=']")].filter(seen).map((a) => `${a.innerText.trim()} -> ${a.getAttribute("href")}`).join(", "),
      browse: location.hash }; });
  // WHAT HE SEES, THEN ALL OF IT: `name` as the page stands in a window 1000 tall - nothing resized or scrolled by this, so a card drawn off
  // the screen or a blank chat is in the shot - and, where the chat is longer than its window, `name-all` with the window grown to hold it
  const chat = () => page.evaluate(() => { const v = document.querySelector("[data-tq-task-page] .tq-aui-viewport"); if (!v) return null;
    const b = v.getBoundingClientRect(), on = [...v.querySelectorAll(".tq-turn-frame, [data-tq-held-steps], [data-tq-passed], .tq-aui-agent-body p")].filter((e) => e.getBoundingClientRect().height > 0);
    const seen = on.filter((e) => { const r = e.getBoundingClientRect(); return r.bottom > b.top + 4 && r.top < b.bottom - 4; }).length;
    // ...and what hides it, where something does: an ancestor faded or unseen (a blank chat over a card that is there)
    const veil = on[0] ? (() => { for (let e = on[0]; e && e !== document.body; e = e.parentElement) { const c = getComputedStyle(e);
      if (Number(c.opacity) < 0.5 || c.visibility === "hidden") return `${e.tagName.toLowerCase()}.${String(e.className).split(" ").slice(0, 2).join(".")} opacity ${c.opacity} ${c.visibility}`; } return ""; })() : "";
    return { top: Math.round(v.scrollTop), tall: v.scrollHeight, room: v.clientHeight, drawn: on.length, seen, ...(veil ? { HIDDEN_BY: veil } : {}) }; });
  const clip = async () => { const box = await page.evaluate(() => { const r = document.querySelector("[data-tq-task-page]")?.getBoundingClientRect(); return r && r.width > 50 ? { x: r.x, y: r.y, width: r.width, height: r.height } : null; });
    return box ? { clip: { x: Math.max(0, box.x - 8), y: Math.max(0, box.y - 8), width: box.width + 16, height: box.height + 16 } } : {}; };
  // ...and never with Chrome laying the page out again under the capture (captureBeyondViewport): the chat answers a window that changes size, and
  // every other shot was a chat caught mid-move - a card above the fold, a blank view - that no window of his ever showed
  const shot = async (name) => {
    const c = await chat(), w = page.viewport().width;
    await page.screenshot({ path: path.join(OUT, `${name}.png`), captureBeyondViewport: false, ...(await clip()) });
    if (!c || c.tall <= c.room + 2) return c;
    let tall = 1000;
    for (let i = 0; i < 4 && tall < 3600; i++) {
      const need = await page.evaluate(() => { const v = document.querySelector("[data-tq-task-page] .tq-aui-viewport"); return v ? v.scrollHeight - v.clientHeight : 0; });
      if (need <= 0) break;
      tall = Math.min(3600, tall + need + 60); await page.setViewport({ width: w, height: tall }); await sleep(600);
    }
    await page.evaluate(() => { const v = document.querySelector("[data-tq-task-page] .tq-aui-viewport"); if (v) v.scrollTop = 0; }); await sleep(200);
    await page.screenshot({ path: path.join(OUT, `${name}-all.png`), captureBeyondViewport: false, ...(await clip()) });
    await page.setViewport({ width: w, height: 1000 }); await sleep(500);
    return c;
  };
  // ...the task opened as he opens it: from the Assistant, at this window and theme
  const open = async (tid, w = 1440, theme = "light") => {
    await page.evaluate(() => { location.hash = ""; }); await sleep(250);
    await inTheme(page, theme); await page.setViewport({ width: w, height: 1000 }); await sleep(300);
    await page.mouse.move(0, 0);       // ...the pointer off the page: left where the last viewer's picture was, it hovered the next card in its shot
    for (const again of [false, true]) {
      if (again) { await page.goto(`${h.ui}/#task=${tid}`, { waitUntil: "domcontentloaded" }); await page.reload({ waitUntil: "domcontentloaded" }); }
      else await page.evaluate((id) => { location.hash = `task=${id}`; }, tid);
      const ok = await page.waitForFunction((id) => document.querySelector("[data-tq-task-page] .tq-aui-viewport") && location.hash.includes(`task=${id}`), { timeout: 20000 }, tid).then(() => true, () => false);
      if (ok) break;
    }
    await sleep(2600);
  };
  // one press of his: a tick box, a row of a group of files picked by its name, or the lit button whose words match
  const press = (re) => page.evaluate((src) => { const pg = document.querySelector("[data-tq-task-page]"); if (!pg) return "NO TASK PAGE";
    if (src === "tick") { const c = pg.querySelector("[data-tq-bulk-row] input[type=checkbox]"); if (!c) return "NO TICK BOX"; c.click(); return "ticked the first row's box"; }
    if (src.startsWith("tab:")) { const b = [...pg.querySelectorAll("[data-tq-line-tab]")].find((x) => x.innerText.replace(/^[✓✗] /, "").trim() === src.slice(4)); if (!b) return "NO SUCH TAB"; b.click(); return `tab ${src.slice(4)}`; }
    if (src.startsWith("pick:")) { const r = [...pg.querySelectorAll("[data-tq-pick]")].find((x) => x.innerText.trim() === src.slice(5)); if (!r) return "NO SUCH ROW"; r.click(); return `picked ${src.slice(5)}`; }
    const b = [...pg.querySelectorAll(".tq-aui-viewport button, .tq-aui-viewport [role=button], [data-tq-browser-pane] button, button")].find((x) => new RegExp(src).test(x.innerText.trim()) && !x.disabled && x.getBoundingClientRect().width > 0);
    if (!b) return "NO SUCH BUTTON"; b.click(); return `pressed ${b.innerText.trim()}`; }, typeof re === "string" ? re : re.source);
  // ...AND EVERY PICTURE A CARD DRAWS OPENS LARGER, TO ZOOM (PictureView): pressed, zoomed by + and the wheel, dragged, stepped to the next where
  // the card holds several, shut by Esc - each shot whole, the viewer standing over the window. Nothing to press, nothing said
  const zoomed = async (tid, k, w, theme) => {
    await open(tid, w, theme);
    const at = await page.evaluate(() => { const i = [...document.querySelectorAll("[data-tq-task-page] .tq-turn-frame img")].find((x) => x.getBoundingClientRect().width > 0);
      if (!i) return null; i.scrollIntoView({ block: "center" }); const r = i.getBoundingClientRect(); return { x: r.x + r.width / 2, y: r.y + r.height / 2, cursor: getComputedStyle(i).cursor }; });
    if (!at) return "";
    const state = () => page.evaluate(() => { const d = document.querySelector("[data-tq-picture-viewer]"); if (!d) return "no viewer";
      const i = d.querySelector("[data-tq-picture-big]"), r = i.getBoundingClientRect();
      return `${i.getAttribute("data-tq-picture-big")} ${d.querySelector("[data-tq-zoom-at]")?.innerText} ${d.querySelector("[data-tq-picture-at]")?.innerText || ""} img ${Math.round(r.width)}x${Math.round(r.height)} ${i.naturalWidth ? "ok" : "BROKEN"}`.trim(); });
    const snap = async (name) => { await sleep(500); await page.screenshot({ path: path.join(OUT, `${k}-${name}.png`), captureBeyondViewport: false }); return `${name}: ${await state()}`; };
    const tag = `viewer-${w}-${theme}`, out = [`card cursor ${at.cursor}`];
    await page.mouse.click(at.x, at.y); out.push(await snap(tag));
    if (w === 1440 && theme === "light") {
      await page.keyboard.press("+"); await page.keyboard.press("+"); out.push(await snap(`${tag}-plus`));
      const s = await page.evaluate(() => { const r = document.querySelector("[data-tq-picture-stage]").getBoundingClientRect(); return { x: r.x + r.width / 2, y: r.y + r.height / 2 }; });
      await page.mouse.move(s.x, s.y); await page.mouse.down(); await page.mouse.move(s.x + 160, s.y + 90, { steps: 8 }); await page.mouse.up(); out.push(await snap(`${tag}-dragged`));
      await page.keyboard.press("0"); await page.mouse.move(s.x - 200, s.y - 100); await page.mouse.wheel({ deltaY: -400 }); out.push(await snap(`${tag}-wheel`));
      if (await page.$("[data-tq-picture-next]")) { await page.click("[data-tq-picture-next]"); out.push(await snap(`${tag}-next`)); await page.keyboard.press("ArrowRight"); out.push(await snap(`${tag}-arrow`)); }
    }
    if (w === 430) { const c = await page.evaluate(() => { const r = document.querySelector("[data-tq-picture-stage]")?.getBoundingClientRect(); return r && { x: r.x + 6, y: r.bottom - 6 }; });
      if (c) await page.mouse.click(c.x, c.y); await sleep(400); out.push(`press past it: ${await state()}`); }
    else { await page.keyboard.press("Escape"); await sleep(400); out.push(`Esc: ${await state()}`); }
    return out.join(" | ");
  };
  const flush = () => writeFile(path.join(OUT, "README.txt"), said.join("\n") + "\n");
  if (SIZE) {
    // ...each card's box in every painted frame, by the node itself (a card built again under another node is another row: `gone`, `new`)
    const watch = () => page.evaluate(() => { const v = document.querySelector("[data-tq-task-page] .tq-aui-viewport"); if (!v) return false;
      v.scrollTop = v.scrollHeight; const ids = new WeakMap(); let n = 0; window.__sz = { cards: {}, frames: 0, off: 0, ups: 0, top: v.scrollTop, under: 0 };
      const tick = () => { const z = window.__sz; if (!z || z.stop) return; z.frames++;
        const cs = [...v.querySelectorAll(".tq-turn-frame")].filter((c) => !c.parentElement.closest(".tq-turn-frame"));
        for (const c of cs) { if (!ids.has(c)) ids.set(c, ++n); const k = ids.get(c), h = Math.round(c.getBoundingClientRect().height);
          const e = z.cards[k] ||= { what: (c.getAttribute("data-tq-review-kind") || [...c.attributes].map((a) => a.name).find((a) => /^data-tq-/.test(a)) || "frame").replace("data-tq-", ""), hs: [], first: z.frames, last: 0 };
          if (h && e.hs[e.hs.length - 1] !== h) e.hs.push(h); e.last = z.frames;
          // A hidden button still has its full box. Catch a blink between Post and the server acknowledgement.
          if (e.what === "post" && c.querySelector(".tq-tk-bar [data-tq-busy]")) {
            const dismiss = c.querySelector('[data-tq-act-dismiss], [data-tq-kept-press="dismiss"]');
            if (dismiss && getComputedStyle(dismiss).visibility === "hidden") e.blink = true;
          }
          // ...AND EVERY BOX INSIDE IT, where it stands in its card (the design judge, 2026-12-07: a bulk card's open rows dropped 30 px at Send, its
          // frame the same height): each slot a card is made of, by its node - x, y, width, height from the card's own corner, every change kept
          const o = c.getBoundingClientRect();
          // ...a slot by its own mark, any other box by the slot it is in and what it is - never a spinner's turning
          for (const el of c.querySelectorAll("*")) { if (el.closest("[inert], svg, [role=progressbar]") || el.tagName === "STYLE") continue;
            const nm = [...el.attributes].map((a) => a.name).find((a) => /^data-tq-/.test(a)), up = nm ? null : el.closest("[data-tq-bulk-row], [data-tq-field-row], [data-tq-press-row], [data-tq-after], [data-tq-card-head], [data-tq-to-line], [data-tq-card-body]");
            const r = el.getBoundingClientRect(); if (!r.width && !r.height) continue;
            const says = nm ? nm.replace("data-tq-", "") + (el.getAttribute(nm) ? `=${el.getAttribute(nm)}` : "") : `${[...(up || c).attributes].map((a) => a.name).find((a) => /^data-tq-/.test(a))?.replace("data-tq-", "") || "card"} ${el.tagName.toLowerCase()}"${(el.childElementCount ? "" : el.textContent || "").trim().slice(0, 18)}"`;
            if (!ids.has(el)) ids.set(el, ++n); const b = [r.x - o.x, r.y - o.y, r.width, r.height].map(Math.round).join(","), w = (z.boxes ||= {})[ids.get(el)] ||= { card: k, what: says, bs: [] };
            if (w.bs[w.bs.length - 1] !== b) w.bs.push(b); } }
        if (v.scrollTop < z.top - 1) z.ups++; z.top = v.scrollTop; { const b = cs.length && cs[cs.length - 1].getBoundingClientRect().bottom; if (b && b > v.getBoundingClientRect().bottom + 2) z.off++; }
        // ...and nothing of the agent's under a card that waits: the last waiting card's foot against the chat's last drawn thing
        requestAnimationFrame(() => setTimeout(tick, 0)); }; requestAnimationFrame(() => setTimeout(tick, 0)); return true; });
    const took = () => page.evaluate(() => { const z = window.__sz; if (!z) return null; z.stop = true; return z; });
    const line = async () => { const b = await page.$("[placeholder^=\"Message the agent\"]") || await page.$("[data-tq-task-page] [data-tq-composer] textarea"); if (!b) return "NO BOX";
      await b.click(); await page.keyboard.type("Hold it - the numbers changed."); await page.keyboard.press("Enter"); return "typed his line"; };
    const NO = /^(Dismiss|Don.t \w+.*|Not now|Reject|Skip|No)$/;
    // ...what settles a card of this shape by his yes: its own presses, as the gallery presses them
    const yes = async (t) => { const out = []; await t.before?.();
      for (const [re, name, wait = 3500] of t.press || []) { out.push(re === null ? "waited" : typeof re === "function" ? await re(page) : await press(re)); await sleep(wait);
        if (await page.evaluate(() => !window.__sz)) await watch(); }      // ...a shape whose own step loads the page again (restarted) is watched on
      await t.after?.(); return out.join(", ") || "nothing to press"; };
    const SETTLES = { press: yes, twice: async (t) => { const a = await yes(t); const last = (t.press || []).filter(([re]) => re instanceof RegExp).pop();
        const b = last ? await press(last[0]) : ""; await sleep(2500); return `${a}; again: ${b}`; },
      no: async () => { const d = await press(NO); await sleep(3500); return d; },
      line: async () => { const d = await line(); await sleep(6000); return d; },
      fails: async (t) => { await api("/api/fixture/outbox", { fail: "The mailbox refused the message: 550 mailbox unavailable." });
        await fx("world", { refuse: Object.fromEntries(["linkedin_post", "jira_comment", "jira_move", "quickbooks_bill", "bluesky_post"].map((k) => [k, "The service refused it: 503."])) }).catch(() => {});
        const d = await yes(t); await api("/api/fixture/outbox", { delay: 0.6 }); await fx("world", { lands: ["linkedin_post", "jira_comment", "jira_move", "quickbooks_bill"] }).catch(() => {}); return d; },
      restart: async (t) => { await fx("down", { taskId: t.taskId }); await page.reload({ waitUntil: "domcontentloaded" }); await sleep(3500); await watch(); await sleep(400); return `restarted; ${await yes(t)}`; } };
    const KINDS = (process.env.KINDS || "email,reply,replyversions,chatreply,post,postbrowser,postset,postline,reddit,push,comment,jira,qbobill,syswrite,settings,skill,bulk,bulkposts,line,shell,handover,signin,"
      + "question,freeq,mixedq,onequestion,twoemails,failed,mailfails,restarted,postvia,form,meeting,delete,signform,skilluse,pr,merge,issue,pdf,image,mix,view").split(",").filter((k) => SHAPES[k] && (!ONLY.length || ONLY.includes(k)));
    const table = ["kind | settle | what was done | cards: heights seen (px) | frames | off the foot | moves up | verdict | boxes inside a card that moved (x,y,w,h from its corner)"];
    for (const k of KINDS) for (const [sn, f] of Object.entries(SETTLES)) {
      if ((process.env.SETTLES || "press,twice,no,line,fails,restart").split(",").indexOf(sn) < 0) continue;
      let row = `${k} | ${sn} | `;
      // ...SIZE_W=430 / SIZE_THEME=dark: the same settles on a phone, or in the dark
      try { const t = await SHAPES[k](); await open(t.taskId, +process.env.SIZE_W || 1440, process.env.SIZE_THEME || "light");
        if (!(await watch())) throw new Error("no chat"); await sleep(500);
        await page.screenshot({ path: path.join(OUT, `${k}-${sn}-0.png`), captureBeyondViewport: false });
        // ...RECORD=1: the settle filmed as he would see it (recorder.mjs) - rec/<kind>-<settle>/, a frame per paint, to watch for a jump, a flicker or a blank beat
        const rec = (process.env.RECORD || process.env.REC) ? await record(page, path.join(OUT, "rec", `${k}-${sn}`), { fps: 15, secs: 40, mb: 60 }) : null;
        const did = await f(t); const z = await took(); await rec?.stop({ sheet: 12 }).catch(() => {});
        await page.screenshot({ path: path.join(OUT, `${k}-${sn}-1.png`), captureBeyondViewport: false });
        // ...a card taken down with another standing in its box from the next frame, at its height: the same footprint, built again
        const again = (c) => Object.values(z.cards).some((n) => n !== c && n.first >= c.last && n.first <= c.last + 3 && n.hs.length === 1 && n.hs[0] === c.hs[c.hs.length - 1]);
        const cards = Object.entries(z.cards).map(([id, c]) => `${c.what}#${id} ${c.hs.join(">")}${c.first > 3 ? " (new)" : ""}${c.last < z.frames - 2 ? (again(c) ? " (built again, same box)" : ` (GONE at frame ${c.last})`) : ""}${c.first > 3 ? ` from frame ${c.first}` : ""}`);
        const bad = Object.values(z.cards).some((c) => c.blink || c.hs.length > 1 || (c.last < z.frames - 2 && !again(c))) || z.ups || z.off;
        const inner = Object.values(z.boxes || {}).filter((b) => b.bs.length > 1).map((b) => `${z.cards[b.card]?.what}#${b.card} ${b.what} ${b.bs.join(" > ")}`);
        row += `${String(did).slice(0, 90)} | ${cards.join("; ") || "none"} | ${z.frames} | ${z.off} | ${z.ups} | ${bad ? "MOVES" : "same"} | inside: ${inner.length ? inner.join("; ") : "same"}`;
      } catch (e) { row += `NOT RUN - ${e.message.slice(0, 160)}`; }
      table.push(row); console.log(row); await writeFile(path.join(OUT, "SIZE.txt"), table.join("\n") + "\n");
    }
    said.push(...table);
  }
  for (const [k, t] of Object.entries(made)) {
    said.push(`${k}  (task ${t.taskId})`, ...t.said);
    // ...and where each of its cards stands in the store as the page is opened: a card greyed on the screen is one something settled
    const rows = (await api(`/api/tasks/${t.taskId}`)).reviews || [];
    if (rows.length) said.push(`    cards: ${rows.map((r) => `rv${r.ReviewId} ${r.Kind} ${r.Status}${r.DecideNote ? ` (${r.DecideNote})` : ""}`).join(", ")}`);
    try {
      // ...VIEWS="1400:light,1000:dark": each window and theme named instead (the pixel pass, 2026-12-14: every card at 1400 and 1000, light and dark)
      for (const [w, theme, name] of VIEWS) { await open(t.taskId, w, theme); said.push(`    ${name}: ${JSON.stringify({ chat: await shot(`${k}-${name}`), ...(await read()) })}`); }
      for (const [w, theme] of [[1440, "light"], [430, "light"], [1440, "dark"]]) { const v = await zoomed(t.taskId, k, w, theme); if (v) said.push(`    viewer ${w} ${theme}: ${v}`); }
      if (t.press?.length) await open(t.taskId, VIEWS[0][0], VIEWS[0][1]);
      await t.before?.();
      for (const [re, name, wait = 3500] of t.press || []) {
        // ...LAST=1: only the press that settles it is watched - what he did on the card before it (a tick, Hide, Open) is done first
        if (process.env.LAST && /^(sending|sent|posted)$/.test(name)) { await watch(); await sleep(400); }
        const did = re === null ? "waited" : typeof re === "function" ? await re(page) : await press(re);
        await sleep(wait); said.push(`    ${name}: ${did} -> ${JSON.stringify({ chat: await shot(`${k}-${name}`), ...(await read()) })}`);
        // ...PROBE="<js>": what the page answers to it after each press, said beside the shot (a box's width, a computed style)
        if (process.env.PROBE) said.push(`    probe: ${JSON.stringify(await page.evaluate(process.env.PROBE).catch((e) => e.message))}`);
      }
      await t.after?.();
    } catch (e) { said.push(`    NOT SHOT - ${e.message.slice(0, 300)}`); }
    await flush();
  }
  said.push(`woken: ${JSON.stringify((await fx("woken")).woken)}`, `outbox: ${await readFile(path.join(h.home, "outbox.jsonl"), "utf8").then((s) => s.trim().split("\n").length, () => 0)} sends`,
    `page errors: ${errors.length ? [...new Set(errors)].join(" || ") : "none"}`);
} finally {
  await mkdir(OUT, { recursive: true }); await writeFile(path.join(OUT, "README.txt"), said.join("\n") + "\n");
  await writeFile(path.join(OUT, "server.log"), h.log());       // ...what the server said meanwhile: a tool refused for a reason of its own
  console.log(said.join("\n"));
  await h.close();
}
