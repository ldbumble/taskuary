// WHAT METACHAT SHOWS OF ITS ONE READ (GET /api/metachat, taskuary/metachat.py), kept apart from its drawing (MetaChatView.jsx): his agents and
// what each is at, what its history holds and where, what became of words he passed on, and which card of a task's chat a decision is.
import { age, plural } from "./timeWords.js";
import { stillOwed } from "./chatStream.js";
import { ICONS } from "./replayKinds.js";
import { doingOf, firstLine, stepOf, stepsIn } from "./swarmLanes.js";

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

// THE TOP IN ONE SENTENCE: what needs him, then who works
const COUNT = ["No", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine", "Ten"];
// ...`on_you` is the number every surface says (lanes.census), a reply he owes in it; where the last read failed (`old`) nothing is said to be clear
export const headline = (d, old = false) => { const n = d.on_you || 0, k = (d.decisions || []).length, m = (d.working || []).length;
  return { needs: n ? `${COUNT[n] || n} ${n === 1 ? "thing needs" : "things need"} you.` : k ? `${plural(k, "card waits", "cards wait")} for you.` : "", rest: old ? "Not up to date." : [!n && !k && "No waiting cards.", m && `${plural(m, "agent is", "agents are")} working.`].filter(Boolean).join(" ") }; };

// HIS AGENTS AS THEY STAND: who needs him (`you`), who is at `work`, and what came back `done` - each with its task, the picture of what it is about (replayKinds), how long
// it has been so, and what it says: its ask in a sentence, the step it is on in the chat's own words, or its last word
const ASKS = { email: "mail", reply: "mail", calendar: "clock", post: "send", trust: "you", permit: "run", held: "run", land: "check", closeout: "check" };
export function agentsOf(data, now = Date.now()) {
  const row = (x, more) => ({ tid: x.tid, title: x.title || x.ref, at: x.since ? age(x.since * 1000, now) : "", ...more });
  return {
    you: (data?.decisions || []).map((d) => { const icon = d.kind === "question" ? "ask" : ASKS[d.sort] || "tool", mail = icon === "mail" && d.state === "pending", w = mail ? `${d.what} is ready to send` : wants(d);
      return row(d, { id: d.id, d, mail, icon: ICONS[icon], says: `${w.charAt(0).toUpperCase()}${w.slice(1)}${/[.?!]$/.test(w) ? "" : "."}` }); }),
    work: (data?.working || []).map((a) => { const s = stepsIn({ steps: a.step ? [a.step] : [] })[0], k = stepOf(s?.kind);
      return row(a, { says: s ? doingOf(s) : "Reading the task", moved: a.moved || 0, icon: ICONS[s ? k.icon : "file"], light: k.light, dark: k.dark }); }),
    done: (data?.done || []).map((a) => row(a, { says: firstLine(a.said) || "Its work is done.", turn: a.turn, icon: ICONS.check })),
  };
}
// THE LINES OF THOSE AT WORK, one each: `t` 0 fanned out and running into the one row at `mid`, 1 each straight to its own row, `high` apart - and where its picture rides on it
const COLS = [0.36, 0.44, 0.3, 0.22];
export const fanOf = (n, { left, t, mid, high, pics = true }) => Array.from({ length: n }, (_, i) => {
  const to = (a, b) => a + (b - a) * t, own = high * (i + 0.5) + 3, y = to(mid + (i - (n - 1) / 2) * Math.min(20, 84 / Math.max(1, n - 1)), own), e = to(mid, own), end = left + 12, turn = left * 0.5, half = (turn + end) / 2;
  const x = to(left * (n === 1 ? 0.5 : COLS[i % 4]), left + 25), u = Math.min(1, Math.max(0, (x - turn) / (end - turn))), f = (v) => +v.toFixed(1), gap = pics && x + 13 < turn ? `H${f(x - 13)}M${f(x + 13)} ${f(y)}` : "";
  return { d: `M0 ${f(y)}${gap}H${f(turn)}C${f(half)} ${f(y)} ${f(half)} ${f(e)} ${f(end)} ${f(e)}`, x: f(x), y: f(y + (e - y) * u * u * (3 - 2 * u)) };
});
// WHAT HIS AGENTS SAY IN THE CONVERSATION: what is done, but for what he was told or brought already (`talk`), then each that needs him, but for the one on his table (`now`)
export const saysOf = ({ you, done }, talk = [], now = null) => { const had = new Set(talk.flatMap((r) => [r.item?.tid, ...(r.news || []).map((c) => c.tid)])); return [...done.filter((r) => !had.has(r.tid)), ...you.filter((r) => r.id !== now)]; };

// HIS WORD ON THE TASKS HE GOES THROUGH TOGETHER, as the list stands before he touches it: the advice on each - {task: {is, until}} - and whether it can go: a later one has its day
export const adviceOf = (r, mine = {}) => Object.fromEntries((r.sweep || []).map((x) => { const { is, until } = mine[x.tid] || r.word?.[x.tid] || x; return [x.tid, { is, until: until || "" }]; }));      // ...or what he chose since (`word`), here and not yet read back (`mine`)
export const wordStands = (word) => Object.values(word).every((w) => w.is !== "later" || !!w.until);

// HIS CONVERSATION, in the order it was: [{ rows }] as the chat draws them, [{ under }] a line of his with something to say or press under it, [{ shown }]
// what was brought up (metawalk) - the same decision brought up again stands at its newest place alone
const rowOf = (r) => (r.role === "user" ? { kind: "line", id: r.id, text: r.text, at: r.at, files: r.files } : { kind: "turn", id: r.id, at: r.at, state: "done", cards: [], steps: [{ k: "said", id: `${r.id}:s`, text: r.text }] });
export function laid(talk = []) {
  const out = [], put = (x) => (x.rows && out.at(-1)?.rows ? out.at(-1).rows.push(...x.rows) : out.push(x)), newest = new Map(talk.filter((r) => r.d).map((r) => [r.d.id, r.id]));
  for (const r of talk) { if (r.role !== "shown") { put({ rows: [rowOf(r)] }); if (receiptOf(r)) put({ under: r }); } else if (!r.d || newest.get(r.d.id) === r.id) put({ shown: r }); }
  return out;
}
// WHAT HIS MOVING ON DID to a thing shown (metawalk._leave), said once under it
export const cameOf = (r) => { const { did, why = "", undone } = r.came || {}; if (undone) return "It is back.";
  return { later: `Back ${r.came?.until}.`, closed: `Closed: ${why}`, read: r.news && did === "read" && r.came.keys.length < r.news.length ? `${r.came.keys.length} of ${r.news.length} marked read.` : "Marked read.", kept: why ? `Stays open: ${why}.` : "Stays open.", handed: "With its agent now.", new: "Something new came, so it is below as it is now." }[did] || ""; };
// WHAT ONLY INFORMS HIM, as the server told it: [{under, items}] in its order, and what each says beside its title - what its agent did, else its own words, and whose
export const newsBy = (news) => [...news.reduce((by, c) => by.set(c.under, [...(by.get(c.under) || []), c]), new Map())].map(([under, items]) => ({ under, items }));
export const saidOf = (c) => [c.who, c.summary || c.preview || c.why].filter(Boolean).join(" · ");
// WHAT CAME OF A LINE OF HIS, as its row has it (metachat._became) - '' where the conversation says it
export const taskOf = (r) => `${r.ref} ${r.title}`.trim();
export const receiptOf = (r) => { const who = r.title ? `the agent on ${taskOf(r)}` : "", why = r.why || "";
  return { has: `Sent to ${who}.`, waiting: `Waiting for ${who}.`, trust: `Kept for ${who} until you trust who wrote there.`, stopped: `The agent on ${taskOf(r)} stopped before it finished with this.`,
    failed: r.among ? `Not sent to ${who}. ${why}`.trim() : why, unsure: `Not confirmed: it is not known whether ${who} has this. ${why}`.trim(), pick: "Which task is this for?",
    left: "Let go. Nothing was sent.",
    unfinished: "This did not finish: Taskuary closed as it was read. What it did by then is not known." }[r.state] || ""; };

// WHOM HIS BOX SPEAKS TO: the question on his table while it waits - or while words he typed for it are still unsent - - his press alone turns it to MetaChat
export const boxFor = (now, waits, draft) => (now?.kind === "question" && (waits.some((d) => d.id === now.id) || draft(now.id)) ? now : null);

// WHAT ONE BOX OF HIS HOLDS, in this tab until the server has it: its words, its files, and - pressed - the line they went as (`sent`), whose name they keep:
// the same words and files sent again are that line and no other, said of what stood on his table when he first pressed (`at`)
const BOX = "tq-meta-box:", here = () => globalThis.sessionStorage;
export const boxOf = (id) => { try { return JSON.parse(here().getItem(BOX + id)) || {}; } catch { return {}; } };
export const keepBox = (id, b) => { try { if (b?.text?.trim() || b?.files?.length) here().setItem(BOX + id, JSON.stringify(b)); else here().removeItem(BOX + id); } catch { /* the box still has them */ } };
// ...and what he chose on a list of his, until the server has it
const CHOSE = "tq-meta-chose:";
export const chose = (id) => { try { return JSON.parse(here().getItem(CHOSE + id)) || {}; } catch { return {}; } };
export const keepChose = (id, w) => { try { if (Object.keys(w).length) here().setItem(CHOSE + id, JSON.stringify(w)); else here().removeItem(CHOSE + id); } catch { /* the list still has them */ } };
export const boxesFor = () => { try { return Object.keys(here()).filter((k) => k.startsWith(BOX)).map((k) => boxOf(k.slice(BOX.length)).to).filter(Boolean); } catch { return []; } };
export const lineFor = (sent, said, name, stood = {}) => { const { line_id, at, word, ...rest } = sent || {}; return line_id && JSON.stringify(rest) === JSON.stringify(said) ? sent : { ...said, ...stood, line_id: name() }; };
