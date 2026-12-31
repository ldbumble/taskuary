// Explicit signatures only. Never infer a name or import a sent-mail footer here.
export function savedSignature(settings, mailbox) {
  if (!settings?.on) return "";
  const address = String(mailbox || "").trim().toLowerCase();
  const box = settings.mailboxes?.find((b) => b.address?.toLowerCase() === address);
  return (box?.signature?.trim() || settings.default?.trim() || "").replaceAll("\\n", "\n");
}

// Where the draft's own ending is this signature but for its blank lines, spacing or a closing stop - an agent types it, and one full stop cost
// the mail its mascot (the owner, 2026-12-31: "why is it sendind without it?"): the words above it, else null.
function above(draft, signature) {
  const same = (s) => s.trim().replace(/\s+/g, " ").replace(/[.,;]+$/, "").toLowerCase();
  const want = signature.split(/\r?\n/).map(same).filter(Boolean), lines = draft.trimEnd().split(/\r?\n/);
  while (want.length && lines.length) { const l = same(lines.pop()); if (l && l !== want.pop()) return null; }
  return want.length || !lines.join("").trim() ? null : lines.join("\n").trimEnd();
}
// A suggestion for the editable box. No send-time transformation.
export function signedDraft(draft, signature) {
  if (!signature || !draft?.trim()) return draft;
  const words = above(draft, signature);
  if (words) return words + "\n\n" + signature;
  const normalize = (s) => s.trim().replace(/\s+/g, " ").toLowerCase();
  const tail = normalize(draft);
  const lines = signature.split(/\r?\n/).map(normalize).filter(Boolean);
  if (!lines.length || tail.endsWith(normalize(signature)) || tail.endsWith(lines.join(" / "))) return draft;
  // Don't double up an agent's own sign-off, including a partial personal block.
  const ending = draft.trim().split(/\r?\n/).slice(-lines.length - 1).map(normalize);
  if (ending.some((line) => line && (lines.includes(line) || line.includes("taskuary ai assistant")))) return draft;
  return draft.trimEnd() + "\n\n" + signature;
}
