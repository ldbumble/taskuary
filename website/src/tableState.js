// ONE RECORD OF WHAT IS ON THE TABLE (general fix 4, 2026-10-18): the item, its key, whether its view is folded or a page is open
// over it, and whether the Advisor may speak for it. The strip, the rail ring, the box's words and the Advisor each worked it out on
// their own, so a folded task kept its Advisor strip and its dark button acting on what nobody could see (re-audit item 4).
import { foldsAs } from "./funnelPile.js";
import { unlitWhy } from "./railStatus.js";

// ...SETUP IS QUIET ONLY WHILE IT IS IN VIEW: a task opened over it by its link or by Search (`over`, AssistantView's setupCard) is the
// item in front of the owner, and it drew its row with nothing lit and no line while the same task in the walk had both (the memory
// A/B's UI pass, 2026-10-26: "make the opened task get its advice too")
// ...AND WITH NOTHING PUT ON IT, THE CARD THE CHAT DRAWS LIVE (`drawn`, funnelPile.drawnKey - walk 11): after a restart the record was empty while
// the chat's newest task card drew live, so the task stood inside the home with the home's own box under its own and the home's icons in its head
export function tableOf({ current = null, cardKey = null, drawn = null, foldedKey = null, browsing = null, setup = false, over = false } = {}) {
  const key = current || cardKey || drawn || null;
  const folded = foldsAs(foldedKey, key), place = !!browsing;
  return { key, folded, place, speaks: !!key && !folded && !place && (!setup || !!over) };
}

// What a decision (rulebook.status's shape) means for the strip: ONE decision - a lit verb, its line '' when the move is obvious - or why
// nothing is lit. There is no "Thinking..." (the owner, 2026-10-23): the button is lit at once. A decision that lights nothing is kept too.
export function adviceRead(data, key) {
  if (!data || !key) return { advice: null };
  return { advice: data.verb || data.none || data.state ? { ...data, for: key } : null };
}

// ONLY AN IDEA ROW IS THE ADVISOR'S (the owner, 2026-11-09: "assistant/advisor should only be on rail"): every other row fills the task's own
// recommended move, served with the task and with the rail's item (`recommended`: { verb, label, why, state } or null) - no model, no ask
// ...known BY ITS ITEM, not its key: the rail hands every row a key of its own (processing:pi_...), an idea among them, and by the key alone
// the Advisor's row read as a task's - nothing asked, nothing lit. A bare key is an idea only where it says so (idea:4, opened by name)
export const isIdea = (o) => (o && typeof o === "object" ? o.kind === "idea" || isIdea(o.key) : /^idea:/.test(String(o || "")));
export const ownPick = (rec, key) => (rec?.verb && key
  ? { verb: rec.verb, label: rec.label || "", state: rec.state || "", why: rec.why || "", line: "", by: "agent", for: key, key }
  // ...and with nothing lit, the state's own sentence alone (railStatus.unlitWhy): no verb, so nothing is filled - the row says it
  : unlitWhy(rec) && key ? { verb: "", label: "", state: rec.state || "", why: unlitWhy(rec), line: "", by: "agent", for: key, key } : null);

