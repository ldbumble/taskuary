// A SYSTEM HE APPROVES FOR A TASK (taskuary/systemaccess.py; the owner, 2026-12-18): what the card says of it before his press - which
// computer and account, and exactly what his yes covers. Plain data in, words out: SystemAccess.jsx draws it, on a command card and a list of them.
import { proposalFrom } from "./reviewProposal.js";
import { label as verbLabel } from "./buttons.js";

// ...his rule in his words: reading there, for this task - never a write, never a secret
export const GRANT_SAID = "Approving the system lets the agent read there as you for the rest of this task without asking again - listings, "
  + "status, logs, queries. Anything that writes, changes, deletes, sends, pays, installs or deploys still asks every time; so does a script, "
  + "whose own steps are not on its line, and so do your keys, sign-in files, environment and clipboard.";

// ...where the line runs, said one way on every card that shows it
export const folderLine = (p) => `${p?.system_offer && p.system_offer.transport !== "local" ? "Started from" : "Working folder"} · ${p?.cwd || ""}`;

// The systems the selected rows of a card run on: `label` the press that approves the ones not yet approved ("" where none is offered),
// `once` when every selected row is a command a system's yes could cover - its plain press then reads "Run once".
export function disclosure(rows, selected) {
  const systems = new Map(), shown = {};
  rows.forEach((row, index) => {
    const p = proposalFrom(row);
    if (!selected.includes(row.ReviewId) || !p) return;
    shown[row.ReviewId] = p;
    const offer = p.system_offer;
    if (!offer) return;
    if (!systems.has(offer.scope)) systems.set(offer.scope, { ...offer, rows: [], existing: !!p.access_id });
    systems.get(offer.scope).rows.push(index + 1);
  });
  const all = [...systems.values()], fresh = all.filter((s) => !s.existing);
  const label = fresh.length === 1 ? verbLabel("approve", "system").replace("{system}", fresh[0].system)
    : fresh.length ? verbLabel("approve", "systems").replace("{n}", fresh.length) : "";
  const once = selected.length > 0 && selected.length === Object.keys(shown).length && Object.values(shown).every((p) => p.system_offer);
  return { all, shown, label: once ? label : "", once };
}
