// A batch's items (batch.py): the ranked arrivals of one repository, let in as one task and worked top-down by one agent
// (read-only only where the triage judged an item dangerous). One shape for the task page and the rail: what each item's state is called, what the owner may press on it, and
// the one line that says how far the batch got.
import { label } from "./buttons.js";

export const CIRCLED = "①②③④⑤⑥⑦⑧⑨⑩⑪⑫⑬⑭⑮⑯⑰⑱⑲⑳";
export const circled = (n) => CIRCLED[n - 1] || String(n);
const OPEN = ["waiting", "working", "needs_you"];
export const isOpen = (i) => OPEN.includes(i?.State);

// the state, in words - one reviewed waits for the one card at the end, not for a press of its own
const again = (i) => i.State === "waiting" && !!i.Result;       // reviewed once, and something came on it since (batch.arrived)
export const stateWord = (i) => ({ waiting: again(i || {}) ? "changed since" : "not yet read", working: "being fixed", needs_you: "reviewed", done: "done",
  ended: (i?.EndedWhy || "").toLowerCase().includes("merged") ? "merged" : "closed" })[i?.State] || i?.State || "";

const isPull = (i) => /github\.com\/[^/]+\/[^/]+\/pull\/\d+/.test(i?.Link || "");

// what the owner can press on one line. Merge only on a pull request the agent has reviewed: the merge is pinned to the head
// it read (batch.act), so with nothing reviewed there is nothing to pin it to. The filled one is what the agent PROPOSED
// (--propose): a duplicate it says to close must not wear a filled Merge. Asking for changes is said on GitHub, so it opens it.
// FIX IT (batch.fix): where the review asked for changes, the changes made - by the batch's agent for our own people, in GitHub's
// cloud for an outsider (cloudfix.py). A fix that is done has its own pull request, and Merge merges that one.
export const fixing = (i) => i?.Fix === "running";
export function fixLine(i) {
  if (fixing(i)) return "Being fixed in GitHub's cloud…";
  if (i?.Fix === "done") return "Fixed in GitHub's cloud - its pull request is ready to merge.";
  if (i?.Fix === "failed") return "The cloud fix did not work.";
  return "";
}
export function actions(i) {
  if (!i) return [];
  if (fixing(i)) return [];
  if (!isOpen(i)) return [{ action: "reopen", label: "Open again" }];
  if (i.State !== "needs_you") return [{ action: "settle", label: "Nothing to do" }];
  const p = i.Propose, fixed = i.Fix === "done";
  const canFix = isPull(i) && p === "changes" && i.canFix !== false;
  const all = [...(canFix ? [{ action: "fix", label: i.Fix === "failed" ? `${label("fix")} again` : label("fix"), primary: true }] : []),
    ...(i.Link && p === "changes" ? [{ action: "open", label: "Ask for changes", href: i.Link, primary: !canFix }] : []),
    ...(fixed && i.FixLink ? [{ action: "open-fix", label: "See the fix", href: i.FixLink }] : []),
    ...(isPull(i) && i.reviewed ? [{ action: "merge", label: fixed ? "Merge the fix" : "Merge", primary: p === "merge" }] : []),
    ...(isPull(i) ? [{ action: "close", label: "Close it", primary: p === "close" }] : []), { action: "settle", label: "Nothing to do" }];
  return [...all.filter((a) => a.primary), ...all.filter((a) => !a.primary)];
}

// "3 of 5 reviewed · 1 changed since" - the rail's second line and the block's heading. REVIEWED, never merged or sent: those all go together on
// the one card at the end, so a count of them read 0 until the last press (the owner, 2026-12-25; batch.progress says the same)
const read = (state) => state === "needs_you" || !OPEN.includes(state);
export function progress(items) {
  const its = items || [], n = its.length, seen = its.filter((i) => read(i.State)).length, back = its.filter(again).length;
  if (!n) return "";
  if (its.every((i) => !isOpen(i))) return n > 1 ? `All ${n} done` : "Done";
  if (seen === n) return `${n > 1 ? `All ${n} reviewed` : "Reviewed"} · ready for your OK`;
  return `${seen} of ${n} reviewed${back ? ` · ${back} changed since` : ""}`;
}

// the rail row's own height has room for a count, not a sentence: "3/5" (reviewed of all)
export const railShort = (states) => `${(states || []).filter(read).length}/${(states || []).length}`;
