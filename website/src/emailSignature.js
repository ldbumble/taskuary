// Explicit signatures only. Never infer a name or import a sent-mail footer here.
export function savedSignature(settings, mailbox) {
  if (!settings?.on) return "";
  const address = String(mailbox || "").trim().toLowerCase();
  const box = settings.mailboxes?.find((b) => b.address?.toLowerCase() === address);
  return (box?.signature?.trim() || settings.default?.trim() || "").replaceAll("\\n", "\n");
}

// A suggestion for the editable box. No send-time transformation.
export function signedDraft(draft, signature) {
  if (!signature || !draft?.trim()) return draft;
  const normalize = (s) => s.trim().replace(/\s+/g, " ").toLowerCase();
  const tail = normalize(draft);
  const lines = signature.split(/\r?\n/).map(normalize).filter(Boolean);
  if (!lines.length || tail.endsWith(normalize(signature)) || tail.endsWith(lines.join(" / "))) return draft;
  // Don't double up an agent's own sign-off, including a partial personal block.
  const ending = draft.trim().split(/\r?\n/).slice(-lines.length - 1).map(normalize);
  if (ending.some((line) => line && (lines.includes(line) || line.includes("taskuary ai assistant")))) return draft;
  return draft.trimEnd() + "\n\n" + signature;
}
