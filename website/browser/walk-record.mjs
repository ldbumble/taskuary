// What a real walk (real-walk.mjs) reads of its agents' tools, and how it keeps its record - plain functions, no browser, so a test can run them.
import { rename, writeFile } from "node:fs/promises";
import path from "node:path";

// ...an MCP tool is named `mcp__<server>__<tool>` by one CLI and `mcp__<server>.<tool>` by another: one reading for both, the server its own part
const MCP = /\bmcp__([A-Za-z0-9-]+(?:_[A-Za-z0-9-]+)*)(?:__|\.)[\w-]+/g;
export const mcpTools = (text) => [...new Map([...String(text).matchAll(MCP)].map((m) => [m[0], { name: m[0], server: m[1] }])).values()];
export const outside = (tools) => tools.filter((t) => t.server !== "taskuary").map((t) => t.name);

// ...A TURN AT WORK, by its own state (GeneralWorkspace ConvTurn): one at work that has drawn nothing yet is its dots alone, with no head and so no
// Stop - read off the Stop, a walk took an agent still opening for a calm chat and judged it before it did anything
export const AT_WORK = '[data-tq-turn="working"], [data-tq-turn="starting"]';

// ...HIS PRESS BY ITS ROLE, AS HIS MOVE MEANT IT (gap-harness, 2026-12-11): his yes is the card's yes - Approve, Send, a bulk card's do-them-all -
// and his no its Dismiss, whatever kind of card waits now. Matched by kind, a bulk card his yes was for read "has no Dismiss - left waiting".
export const NOT = /dismiss|reject|cancel|edit|later|skip|back|remove|copy|open|more|stop|undo|not|^no$|deny|decline|connect/i;
const NO = /dismiss|reject|drop|^no$/i;
export const pressFor = (card, yes) => (card?.buttons || []).find((x) => !x.off && (yes ? !NOT.test(x.id) : NO.test(x.id))) || null;

// ...the record is on disk as it happens: a walk stopped from outside (its ceiling, a crash) is judged as it stood, never as one that did not run.
// Written whole beside itself, then moved over: a stop in the middle of a write leaves the last whole record
export function keeper(out, result, log) {
  let last = Promise.resolve();
  const put = async (name, text) => { const f = path.join(out, name); await writeFile(`${f}.part`, text); await rename(`${f}.part`, f); };
  const save = async () => { await put("walk.json", JSON.stringify(result, null, 1)); await put("server.log", log()); };
  return () => (last = last.then(save, save));
}
