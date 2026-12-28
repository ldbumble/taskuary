// A VIEW'S BUTTON LIGHTS THE REAL ONE (ViewSpec): an agent's view names a button of the page he is looking at, and a press on it outlines that
// button where it stands, for him to use. Nothing is pressed, typed or filled: the page is his, the work in a task its agent's.
import { rowNow } from "./actionRow.js";

const ROOTS = "[data-tq-browse], [data-tq-task-page], [data-tq-view]";
const SKIP = ".tq-dock, [data-tq-view-skip]";

// ── THE VIEW ON SCREEN ──
const shown = (el) => !!el && el.getClientRects().length > 0 && getComputedStyle(el).visibility !== "hidden";
const inView = (el) => { const r = el.getBoundingClientRect(), h = window.innerHeight, w = window.innerWidth;
  return Math.max(0, Math.min(r.bottom, h) - Math.max(r.top, 0)) * Math.max(0, Math.min(r.right, w) - Math.max(r.left, 0)); };
// the view he is looking at: of those on the canvas, the one most in sight - a task's view inside a browse card is the card's
// ...never the top bar's Chat / Board / Game switch (2026-11-02): its tabs wear data-tq-view too
// ...and A DIALOG OVER THE PAGE IS THE PAGE (the owner, 2026-11-02): Search everything, the Hub's Write one, the bell's list sit in a portal
// over a wider page beneath - the one opened last, on top, is what he is looking at
export function currentRoot() {
  const all = [...document.querySelectorAll(ROOTS)].filter((el) => shown(el) && !el.closest("[data-tq-view-switch]") && !el.parentElement?.closest(ROOTS));
  const top = all.filter((el) => !!el.closest(".MuiModal-root"));
  if (top.length) return top[top.length - 1];
  let best = null, area = -1;
  all.forEach((el) => { const a = inView(el); if (a >= area) { best = el; area = a; } });
  return best;
}
const words = (el) => String(el?.innerText ?? el?.textContent ?? "").replace(/\s+/g, " ").trim();
const norm = (s) => String(s || "").trim().toLowerCase();
const buttonsIn = (root) => [...root.querySelectorAll("button, [role=button], [role=tab]")]
  .filter((el) => !el.closest(SKIP) && shown(el) && !el.matches("[role=combobox], [aria-haspopup=listbox]"))
  .map((el) => ({ el, label: el.getAttribute("aria-label") || words(el) || el.getAttribute("title") || "" })).filter((b) => b.label);
// a task's own buttons are its row's: pointed at, they light where the row stands (setLighter, the chat's own light)
const rowButtons = () => (rowNow().list || []).filter((v) => !["next", "back"].includes(v.group) && v.label).map((v) => ({ row: v.id, label: v.label }));

// ── LIGHTING: the real thing, outlined where it stands (the setup's outline, data-tq-setup-lit) ──
let lighter = null, lit = [];
export const setLighter = (f) => { lighter = f; };
function unlight() { lit.forEach((el) => el.removeAttribute("data-tq-setup-lit")); lit = []; }
function light(el) {
  const t = el?.closest?.(".MuiButton-root") || el;
  if (!t) return;
  t.setAttribute("data-tq-setup-lit", "view"); lit.push(t);
  t.scrollIntoView?.({ block: "center", behavior: "smooth" });
}
if (typeof document !== "undefined") document.addEventListener("pointerdown", (e) => { if (e.isTrusted) unlight(); }, true);

// the button by its words: a row verb the page also draws (a draft's Send under it) is the row's, lit where the page draws it
export function point(name) {
  const root = currentRoot(), n = norm(name);
  if (!root || !n) return false;
  const dom = buttonsIn(root), all = [...(root.hasAttribute("data-tq-task-page") ? rowButtons() : []), ...dom];
  const b = all.find((x) => norm(x.label) === n) || all.find((x) => norm(x.label).includes(n));
  if (!b) return false;
  if (b.row && lighter) lighter(b.row, b.label);
  light(b.el || dom.find((d) => norm(d.label) === norm(b.label))?.el || document.querySelector(`.tq-dock [data-tq-verb="${CSS.escape(b.row)}"]`));
  return true;
}
