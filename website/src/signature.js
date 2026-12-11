// THE SIGNATURE IN THE REPLY BOX (signatures.py): an empty box he writes in opens on his saved block, two lines down for the words. A draft
// is the whole letter its agent proposed - shown exactly as it will go, nothing added or cut (the owner, 2026-12-11: "email signs like posts").
const norm = (s) => String(s || "").trim();

export function withSignature(text, sig) {
  return !norm(text) && norm(sig) ? `\n\n${norm(sig)}` : text || "";
}

// what the owner actually wrote: a box holding only the signature is an empty box
export function withoutSignature(text, sig) {
  const t = String(text || "").replace(/\s+$/, ""), s = norm(sig);
  return s && t.endsWith(s) ? t.slice(0, -s.length).replace(/\s+$/, "") : t;
}
