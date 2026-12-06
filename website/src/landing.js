// The landing card's words (LandingCard.jsx), apart from React so a node test reads them.
import { plural as n } from "./timeWords.js";
import { generated } from "./diffView.js";

export const HOW = { rebase: "Rebase and fast-forward", merge: "Merge commit", pr: "Open a PR", discard: "Discard" };

// ...AND WHAT A PRESS DID, said on the button it took (the card stays in its turn - the owner, 2026-11-09: "compact the land")
export const DONE = { rebase: "Rebased", merge: "Merged", pr: "PR opened", discard: "Discarded" };

export function landingWords(s) {
  if (!s) return {};
  const stat = `${n(s.changed || 0, "file")} changed, +${s.plus || 0} −${s.minus || 0}`
    + (s.own ? ` · ${n(s.ahead || 0, "commit")} ahead` : s.commits ? ` · ${n(s.commits, "commit")} of its own` : "");
  const p = s.proposal;
  return {
    stat,
    proposal: p?.how ? `The agent proposes ${HOW[p.how] || p.how}${p.why ? ` — ${p.why}` : ""}.` : "",
    hint: s.own ? "A conflict lands nothing: the agent gets it to resolve. Open a PR pushes the branch and opens a draft." : "",
    question: "How should it land?",
    // the button the press most likely is: the agent's pick
    primary: p?.how && (s.answers || []).some((a) => a.how === p.how) ? p.how : "",
    landed: s.landed ? `Landed · ${HOW[s.landed.how] || s.landed.how}` : "",
    // ...ON A BRANCH EVERYONE COMMITS TO, said: what it counts is this task's own commits and edits, never the branch's whole history since
    shared: s.shared ? `${s.base} is shared with other agents and releases - this counts only this task's own commits and edits.` : "",
    // ONE TITLE LINE (the owner, 2026-11-09: "compact the land"): what the press does and how big it is - the files fold behind Show the files
    title: landingTitle(s),
    // ...the second button: the next likeliest land
    first: firstHow(s, p), second: secondHow(s, p),
    done: s.landed ? `✓ ${DONE[s.landed.how] || HOW[s.landed.how] || s.landed.how}` : "",
    doneLine: s.landed ? String(s.landed.sha || "").slice(0, 7) : "",
  };
}

const files = (s) => n(s.changed || 0, "file");
// ...THE REPOSITORY IT GOES TO, NAMED (design round 5, 2026-11-19: a general agent's push from a checkout he named - which one, said on the card)
const of = (s) => s.name ? ` of ${s.name}` : "";
function landingTitle(s) {
  // ...a passed card keeps the title it asked with: the same card, greyed (LandingCard `past`)
  if (s.own && (s.ask || s.passed || s.landed)) return `Land ${s.branch} into ${s.base}${of(s)} - ${n(s.commits || s.ahead || 0, "commit")}, ${files(s)}`;
  return `Worked on ${s.branch} - ${files(s)}`;
}
// ...the one filled button: the agent's pick, else the first way to land
function firstHow(s, p) { const hs = (s.answers || []).map((a) => a.how); return p?.how && hs.includes(p.how) ? p.how : hs[0] || ""; }
function secondHow(s, p) { const f = firstHow(s, p); return (s.answers || []).map((a) => a.how).find((h) => h !== f && h !== "discard") || ""; }

// THE CARD'S FILE LIST, AS THE DIFF VIEW ORDERS IT: the source first, the generated files (a build's bundles, lock files) apart, folded
export const landingFiles = (files) => ({ src: (files || []).filter((f) => !generated(f.path)), gen: (files || []).filter((f) => generated(f.path)) });

// WHICH TURN THE LANDING CARD IS PART OF: the agent's turn its newest change came in - the last that began at or before it (`at`, landing.state) -
// else the newest. null with no agent turn yet: the card waits at the chat's foot
const stamp = (x) => String(x || "").replace("T", " ").slice(0, 19);
export function landingTurn(messages, at) {
  const turns = (messages || []).filter((m) => m?.role === "assistant" && m.id);
  if (!turns.length) return null;
  const by = at ? turns.filter((m) => m.createdAt && stamp(m.createdAt) <= stamp(at)).at(-1) : null;
  return (by || turns.at(-1)).id;
}

// WHEN THE LANDING CARD READS AGAIN (the owner's live app, 2026-12-05: a pull request's task asked /landing 11 times in 26 s as it opened, 1-3 s
// of git each): what it shows moves when the agent's turn starts or ends, or the land card it raised changes - never with each line the turn
// streams. The chat's key for that; a read is owed only where a key the card read at gives way to another
const landsOf = (items) => (items || []).flatMap((x) => (x?.kind === "card" ? [x] : x?.cards || [])).filter((c) => c?.what === "land").map((c) => c.status || "");
export const landingKey = (list) => (list ? `${list.working ? "working" : "rest"}|${landsOf(list.items).join(",")}` : "");
export const landingReads = (was, key) => !!was && !!key && was !== key;
