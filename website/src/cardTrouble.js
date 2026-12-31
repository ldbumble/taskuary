// WHAT THE NOTE AT A CARD'S TOP SAYS AND OFFERS (CardRows.CardNote). The kind, the heading and the line are the server's (channels.card_trouble, say.TROUBLE): this picks the press
// that fixes each - never words read out of an error here.
import { label as btn } from "./buttons.js";

export const WAIT_KINDS = ["timeout", "slow", "service", "dropped", "offline"];      // nothing to change: it is tried again by itself
export const SIGN_KINDS = ["signin", "key", "access"];                                // his to fix, in the sign-in row

// A failed check leaves LastSyncAt intact. Retrying it should preserve the switch on a previously checked card.
// ...but in setup, which has no switch of its own, Connect is how an off card comes back on.
export const turnsOnAfterCheck = (conn, authorized = false, setup = false) => !conn.Active && (setup || (!conn.LastSyncAt && !authorized));

// the card's trouble, from its row: a missing Microsoft permission (`needs`: names) and a model not picked are said the same way
// ...`newKey`: one typed or saved since the last check, or a check running now: what the service said of the old one is over (the owner, 2026-12-31: "It's a new
// key so don't show the old error until you check")
export function troubleOf(conn, { needs = [], noModel = false, newKey = false } = {}) {
  if (newKey && SIGN_KINDS.includes(conn?.Trouble?.kind)) conn = { ...conn, Trouble: null };
  if (noModel && conn?.HasSecret && !["signin", "key", "access"].includes(conn?.Trouble?.kind)) return { kind: "model", title: "Pick its model", line: conn.Active
    ? "It is on with no model chosen, so nothing it is picked for runs." : "Its key is saved. Choose the model it should run and it is ready." };
  if (conn?.Trouble) return conn.Trouble;
  if (needs.length) return { kind: "access", title: "It needs permission", line: `Microsoft hasn't given it ${needs.join(", ")}. Sign in again to approve ${needs.length === 1 ? "it" : "them"}, or ask your admin.` };
  return null;
}

// {label, does} - does: "test" tries it again, "signin" opens the sign-in row. `signs`: the card has a sign-in button, not a key box
export function fixOf(trouble, signs = false) {
  if (!trouble) return null;
  if (trouble.kind === "model") return { label: "Choose a model", does: "signin" };
  if (trouble.kind === "signin") return { label: signs ? "Sign in again" : "Update the key", does: "signin" };
  if (trouble.kind === "key") return { label: signs ? "Sign in again" : "Update the key", does: "signin" };
  if (trouble.kind === "access") return { label: signs ? "Update permissions" : "Update the key", does: "signin" };
  if (trouble.kind === "address" || trouble.kind === "refused") return { label: "Check the address", does: "signin" };
  return { label: btn("try_again"), does: "test" };
}

// the head's line: "Connected · checked 4m ago", "Off", "Not connected yet"
export function headState(conn, checked = "") {
  const st = conn?.State?.state || "off";
  if (st === "connected") return `Connected${checked ? ` · checked ${checked}` : ""}`;
  if (st === "signed_out") return "Needs you to sign in";
  if (st === "needs_model") return "Needs its model";
  if (st === "failing") return "On, but not answering";
  if (st === "not_signed_in") return "Not signed in yet";
  return conn?.LastSyncAt ? "Off" : "Not connected yet";
}
