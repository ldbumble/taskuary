// WHAT METACHAT SHOWS OF ITS ONE READ (GET /api/metachat, taskuary/metachat.py), kept apart from its drawing (MetaChatView.jsx): his agents and
// what each is at, what its history holds and where, what became of words he passed on, and which card of a task's chat a decision is.
import { plural } from "./timeWords.js";
import { tsMs } from "./dates.js";
import { stillOwed } from "./chatStream.js";
import { ICONS } from "./replayKinds.js";
import { label } from "./buttons.js";
import { jsonRows, reportSummary } from "./reportRows.js";
import { stepOf, stepsIn } from "./swarmLanes.js";

// ...one brought up and passed by unpressed is a line of the history - its edits are kept by its review (heldEdits) - until it is on his table again. Whatever was settled stays a card
export const isDown = (r, focus, waits, settled) => r.id !== focus && !settled.has(r.d.id) && waits.some((x) => x.id === r.d.id);

// THE CARD OF A TASK'S CHAT THAT DECISION `d` IS, as the list has it now - by its reviews, never by its place or its words
export const cardIn = (list, d) => {
  const cards = (list?.items || []).flatMap((x) => (x.kind === "card" ? [x] : x.cards || []));
  if (d.sort === "land") return cards.find((c) => c.what === "land" && c.id === d.key) || null;       // ...this ask to land, never a later one's
  const rids = new Set(d.rids || []), has = (c) => rids.has(c.review) || (c.rids || []).some((r) => rids.has(r)) || (c.rows || []).some((r) => rids.has(r.ReviewId));
  return rids.size ? cards.findLast(has) || null : null;
};
// ...the landing card draws the task's newest ask: an older one is only said, once another came after it
export const landedOver = (list, card) => (list?.items || []).flatMap((x) => (x.kind === "card" ? [x] : x.cards || [])).findLast((c) => c.what === "land")?.id !== card?.id;
// ...or, for a question with no card of its own, what the agent asked - this asking of it (`target`), never the same words answered yesterday - with
// the others of its turn, which one card answers together: {qs, q}
export const askIn = (list, d) => {
  const is = (q) => !!q && q.target === d.target;
  if (!d.request) return null;
  const qs = Object.values(list?.asked || {}).find((g) => g.some(is)) || (is(list?.asking) ? [{ ...list.asking, open: true }] : null);
  return qs ? { qs, q: qs.find(is) } : null;
};

// WHAT CAME OF A DECISION, SAID ONLY BY ITS OWN CARD AS READ - never by a list that lacks it, which may be older than the decision. A post still to
// check and a press that failed are his until the server stops saying so (`open`: it is among the decisions still)
export const settledIn = (card, ask, d, open) => (card ? !stillOwed(card) && (d.state === "pending" || !open) : !!ask && !ask.q.open);
// ...and nothing more can come of it: a send still on its way, or with its agent, may yet fail - its task is read until it cannot. One that failed is
// over once the server no longer counts it as his (`open`): there is no press left on it
export const isOver = (card, ask, open = false) => (card ? card.status !== "pending" && !["pressed", "handed", "pending", ...(open ? ["failed"] : [])].includes(card.view?.state) && !["posting", "handing", "handed", "unconfirmed", "not_seen"].includes(card.view?.post) : !!ask && !ask.q.open);

// a read that failed is asked again, further apart each time, and never given up on
export const retryIn = (fails) => Math.min(30000, 3000 * 2 ** (fails - 1));

// ...a letter's to-do, by its row (Deliver.slot): what lets him not send it (SlotList.Letter), where no task's list is at hand
export const slotsOf = (card) => Object.fromEntries([card?.row, ...(card?.rows || [])].flatMap((r) => { if (r?.Kind !== "slot") return [];
  try { const id = JSON.parse(r.Deliver || "{}").slot; return id ? [[r.ReviewId, { id }]] : []; } catch { return []; } }));

// ...said the same way in its row and in the line: what he is asked, then whose task it is
export const wants = (d) => { const w = String(d.what || "").trim(); 
  if (d.sort === "trust") return w;            // ...a whole sentence already, and nothing he approves
  if (d.sort === "permit") return `Its terminal asks your permission${w ? `: ${w}` : ""}`;
  return d.kind === "question" ? w || "It has a question" : d.state === "check" ? `Check whether ${w} went up` : d.state === "failed" ? `Look at ${w || "its next step"}: it did not go` : `Approve ${w || "its next step"}`; };

// ...and what waits, by name, where nothing was said yet
export const firstOf = (waits = []) => [...new Set(waits.map((d) => d.title).filter(Boolean))].slice(0, 3);
// THE TOP IN ONE SENTENCE: what needs him, then who works
const COUNT = ["No", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine", "Ten"];
// ...`on_you` is the number every surface says (lanes.census), a reply he owes in it; where the last read failed (`old`) nothing is said to be clear
export const headline = (d, old = false) => { const n = d.on_you || 0, k = (d.decisions || []).length, m = (d.working || []).length;
  return { needs: n ? `${COUNT[n] || n} ${n === 1 ? "thing needs" : "things need"} you.` : k ? `${plural(k, "card waits", "cards wait")} for you.` : "", rest: old ? "Not up to date." : [!n && !k && "No waiting cards.", m && `${plural(m, "agent is", "agents are")} working.`].filter(Boolean).join(" ") }; };

// HIS AGENTS AS THEY STAND, drawn beside his conversation: who is at `work` - the picture and colour of the step it is on (replayKinds) - who `asks` something of him, and what came back `done`
export function agentsOf(data) {
  const row = (x, more) => ({ tid: x.tid, title: x.title || x.ref || "", since: x.since || 0, ...more });
  const pic = (s) => { const k = stepOf(s?.kind); return { icon: ICONS[s ? k.icon : "file"], light: k.light, dark: k.dark, did: s ? k.did : "Starting" }; };
  return {
    work: (data?.working || []).map((a) => { const steps = stepsIn({ steps: a.steps || (a.step ? [a.step] : []) }); return row(a, { ...pic(steps.at(-1)), trail: steps.slice(0, -1).map((s) => ({ id: s.id, ...pic(s) })) }); }),
    asks: [...new Map((data?.decisions || []).map((d) => [d.tid, d])).values()].map((d) => row(d)),
    done: (data?.done || []).map((a) => row(a)),
  };
}
// THE LAST DAY AS IT WENT: one column an hour, the one he is in last, each agent's work standing in the hour it was done - [[tid]], 24 of them
export const dayOf = (done, now = Date.now()) => { const hours = Array.from({ length: 24 }, () => []);
  for (const x of done) { const h = 23 - Math.floor((now / 1000 - x.since) / 3600); if (h >= 0) hours[Math.min(23, h)].push(x.tid); }
  return hours; };
// ...all of them round one middle: those at work nearest it, then those that wait for him, then the done - [{ key, r, of: [{ tid, x, y, a }] }], x and y from the middle, `a` its angle.
// A round with more on it than fit side by side at `room` apart is drawn at a wider one, so no two stand on each other
export const orbitOf = (kinds, from = [46, 78, 106]) => { let least = 0;
  return kinds.map(({ key, rows, room = 20 }, i) => { const r = Math.max(from[i], least, rows.length * room / (2 * Math.PI)); least = r + 26;
    return { key, r, of: rows.map((x, n) => { const a = 2 * Math.PI * (n / rows.length) - Math.PI / 2 + i * .7; return { ...x, a, x: r * Math.cos(a), y: r * Math.sin(a) }; }) }; }); };

// HIS WORD ON THE TASKS HE GOES THROUGH TOGETHER, as the list stands before he touches it: the advice on each - {task: {is, until}} - and whether it can go: a later one has its day
export const adviceOf = (r, mine = {}) => Object.fromEntries((r.sweep || []).map((x) => { const { is, until } = mine[x.tid] || r.word?.[x.tid] || x; return [x.tid, { is, until: until || "" }]; }));      // ...or what he chose since (`word`), here and not yet read back (`mine`)
export const wordStands = (word) => Object.values(word).every((w) => w.is !== "later" || !!w.until);

// HIS CONVERSATION, in the order it was, as the one chat's rows (GeneralWorkspace.AssistantThread): his lines, the answers - each the turn his line began, by that name from his Enter on -
// and as rows of its own ("own") what was brought up, and what is to say or press under a line of his. A thing brought up again is drawn at its newest place, a line where it stood before
export function laid(talk = []) {
  const out = [], newest = new Map(talk.filter((r) => r.d).map((r) => [r.d.id, r.id])), told = new Set(); let last = null;
  for (const r of talk) {
    if (r.role === "user") {
      out.push({ kind: "line", id: r.id, text: r.text, at: r.at, files: r.files }); last = r.id;
      if (receiptOf(r)) out.push({ kind: "own", id: `${r.id}:under`, under: r });
      if (r.state === "running") out.push({ kind: "turn", id: `t:${r.id}:0`, state: "working", started: tsMs(r.at) / 1000, cards: [], steps: [] });
    } else if (r.role === "shown") out.push({ kind: "own", id: r.id, ...(r.came?.did === "below" || r.d && newest.get(r.d.id) !== r.id ? { again: r } : { shown: r }) });
    else {
      // ...the line it answers (`for`), not the newest: he can ask another while one is still being answered
      const line = r.for || last, first = line && !told.has(line), id = first ? `t:${line}:0` : r.id, at = first ? out.findIndex((x) => x.id === id) : -1, own = first ? out.findIndex((x) => x.id === line) : -1;
      const turn = { kind: "turn", id, at: r.at, state: "done", cards: [], steps: [{ k: "said", id: `${r.id}:s`, text: r.text }] }; if (first) told.add(line);
      if (at >= 0) out[at] = turn; else if (own >= 0 && out.slice(own + 1).some((x) => x.kind === "line")) out.splice(own + 1, 0, turn); else out.push(turn);
    }
  }
  return out;
}
// WHAT IT SAYS AS IT IS WRITTEN (live.WORDS: {line, text}) stands in the turn of the line, or the press (`step`), it answers - and in no other
export const heard = (items, words, step) => { const at = words && (words.line === step?.line_id ? "step" : `t:${words.line}:0`);
  return words ? items.map((x) => (x.id === at && x.kind === "turn" && x.state !== "done" && !x.steps.length ? { ...x, state: "working", steps: [{ k: "said", id: "saying", text: words.text }] } : x)) : items; };
// ...what he settled, as the line his press lands as: "Approve" under two tasks kept open was read as a yes to something, and he was asked to what
export const choicesSaid = (r, word) => [["over", label("close")], ["later", label("defer")], ["wanted", "Keep open"]].map(([is, says]) => [says, r.sweep.filter((x) => word[x.tid]?.is === is).map((x) => x.title)])
  .filter(([, t]) => t.length).map(([says, t]) => `${says}: ${t.join(", ")}`).join(". ");
export const titleOf = (r) => r.d?.title || r.item?.title || (r.sweep ? `${r.sweep.length} tasks open for a while` : `${r.news?.length || 0} things to know`);
// WHAT HIS MOVING ON DID to a thing shown (metawalk._leave), said once under it
export const cameOf = (r) => { const { did, why = "", undone } = r.came || {}; if (undone) return "It is back.";
  return { later: `Back ${r.came?.until}.`, closed: why ? `Closed: ${why}` : "Marked done.", unread: "Still unread.", below: "It comes again below.", read: r.news && did === "read" && r.came.keys.length < r.news.length ? `${r.came.keys.length} of ${r.news.length} marked read.` : "Marked read.", kept: why ? `Stays open: ${why}.` : "Stays open.", handed: "With its agent now.", cleared: r.came?.words, new: "Something new came, so it is below as it is now." }[did] || ""; };
// WHAT ONLY INFORMS HIM, as the server told it: [{under, items}] in its order, and what each says beside its title - what its agent did, else its own words, and whose
export const newsBy = (news) => [...news.reduce((by, c) => by.set(c.under, [...(by.get(c.under) || []), c]), new Map())].map(([under, items]) => ({ under, items }));
const bare = (s) => String(s || "").trim().replace(/[\s.]+$/, "");
const past = (s, title) => { const [x, y] = [s, title].map(bare); if (!y || !x.toLowerCase().startsWith(y.toLowerCase())) return y.toLowerCase().startsWith(x.toLowerCase()) ? "" : x === y ? "" : String(s).trim();
  return x.slice(y.length).replace(/^[\s.:,\u00b7-]+/, ""); };          // ...what it says beyond its title
// ...a report of rows says what they add up to, as its card does (reportRows); and nothing says again what the heading over it says: a report landed, an idea is the Advisor's
const counted = (c) => { const rows = jsonRows(c.rows); return rows?.length ? reportSummary(rows) : ""; };
export const saidOf = (c) => [c.who === c.under ? "" : c.who, c.summary || counted(c) || (/^\s*[{[]/.test(c.preview || "") ? "" : c.preview) || (c.kind === "report" && !c.brief_today ? "" : c.why)].map((s) => (s ? past(s, c.title) : "")).filter(Boolean).join(" \u00b7 ");
// WHAT CAME OF A LINE OF HIS, as its row has it (metachat._became) - '' where the conversation says it
export const taskOf = (r) => `${r.ref} ${r.title}`.trim();
export const receiptOf = (r) => { const who = r.title ? `the agent on ${taskOf(r)}` : "", why = r.why || "";
  return { has: `Sent to ${who}.`, waiting: `Waiting for ${who}.`, trust: `Kept for ${who} until you trust who wrote there.`, stopped: `The agent on ${taskOf(r)} stopped before it finished with this.`,
    failed: r.among ? `Not sent to ${who}. ${why}`.trim() : why, unsure: `Not confirmed: it is not known whether ${who} has this. ${why}`.trim(), pick: "Which task is this for?",
    left: "Let go. Nothing was sent.",
    unfinished: "This did not finish: Taskuary closed as it was read. What it did by then is not known." }[r.state] || ""; };

const here = () => globalThis.sessionStorage;
// WHAT STOOD BEFORE HIM AS HE BEGAN the words in his box, kept with them: `{ at }`, or null - read with no word, written with one
export const began = (...w) => { try { if (!w.length) return JSON.parse(here().getItem("tq-meta-began")); if (w[0]) here().setItem("tq-meta-began", JSON.stringify(w[0])); else here().removeItem("tq-meta-began"); } catch { /* about what stands now, then */ } return null; };
// ...and what he chose on a list of his, until the server has it
const CHOSE = "tq-meta-chose:";
export const chose = (id) => { try { return JSON.parse(here().getItem(CHOSE + id)) || {}; } catch { return {}; } };
export const keepChose = (id, w) => { try { if (Object.keys(w).length) here().setItem(CHOSE + id, JSON.stringify(w)); else here().removeItem(CHOSE + id); } catch { /* the list still has them */ } };
