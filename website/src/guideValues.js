// A GUIDE STEP NEVER NAMES A VALUE IT DOES NOT GIVE (the owner, 2026-12-01: "the instruction for linkedin guide are terrible. It says use this
// host exactly but does not say what host"). A value Taskuary knows - the redirect URL its own sign-in sends, the push path, the scopes - is
// written in the step as {key} and drawn as that exact value with a copy icon (CopyValue); the server fills it from the same function the
// sign-in uses (taskuary/guidevalues.py), and the AI walk reads the same step filled in. KEYS is that function's list.
export const GUIDE_KEYS = Object.freeze(["redirect_uri", "ms_redirect", "ms_scopes", "scopes", "push_path"]);
const SLOT = /\{(\w+)\}/g;
// what a value is called while it has not come yet (a card not saved, the server not answering): its name, never the bare braces
export const guideName = (k) => ({ redirect_uri: "the redirect URL", ms_redirect: "the redirect URI", ms_scopes: "the permissions",
  scopes: "the scopes", push_path: "the push path" }[k] || k);
// a step as its pieces: words, and each value it names - {key, value} ('' while the value has not come)
export const stepParts = (s, vals = {}) => {
  const out = []; let at = 0;
  for (const m of String(s || "").matchAll(SLOT)) {
    if (!GUIDE_KEYS.includes(m[1])) continue;
    if (m.index > at) out.push(s.slice(at, m.index));
    out.push({ key: m[1], value: String(vals?.[m[1]] || "") }); at = m.index + m[0].length;
  }
  if (at < String(s || "").length) out.push(String(s).slice(at));
  return out;
};
// a step that points at a value - "shown here", "this host", "the redirect URL" - without carrying it. "any redirect URL" is a
// vendor's box that takes anything, so names no value of ours.
const POINTS = /\bshown (here|below|above|on (this|the) card)\b|\b(this|that) (host|url|uri|address|origin)\b|\b(the|this|a) (redirect|callback)( ur[il]| url| address)?\b|\bredirect ur[il] http/i;
export const unbound = (s) => POINTS.test(String(s || "")) && !stepParts(s).some((p) => typeof p === "object");
