import { createHash } from "node:crypto";

const digest = (text) => createHash("sha256").update(text || "", "utf8").digest("hex");

// A replay copies the original external id behind its unique delivery prefix.
// Local database ids change when a fixture is created.
export function mismatch(move, row, message) {
  const e = move.expected;
  if (!e || !row || row.Status !== "pending") return "missing approval evidence";
  if (row.Batch || row.Stale) return "batch or stale card";
  if (e.kind !== move.kind || e.kind !== row.Kind) return "different action kind";
  if (e.delivery !== digest(row.Deliver)) return "different delivery";
  const id = row.AnswersMid || row.MessageId;
  const external = message?.ExternalId?.replace(/^replay:[^:]+:\d+-\d+:/, "");
  if (id ? !external || e.message !== digest(external) : e.message !== null) return "different reply target";
  if (e.draft !== digest(row.DraftText)) return "different proposal";
  if (row.FinalText && row.FinalText !== row.DraftText) return "already edited";
  if (move.edit && (row.Kind === "action" || move.act !== "approve")) return "unsupported edit";
  if (e.final !== digest(move.edit || row.DraftText)) return "different approved content";
  if (!["approve", "reject"].includes(move.act)) return "unknown decision";
  return "";
}
