// A SWARM'S HELPERS AS LANES ON ONE CLOCK (SwarmStrip.jsx draws them): pure, off the server's one read (swarmview.py). A tick is a step where it
// began, in its kind's colour (replayKinds); what a helper does now is its newest step in the words the chat's own rows use (agentSteps).
import { activityLabel, stepsOf } from "./agentSteps.js";
import { STEP } from "./replayKinds.js";

const KIND = { read: "read", skill: "read", list: "read", search: "search", web: "web", page: "web", run: "run", edit: "edit", data: "data", mail: "mail", task: "data", plan: "plan", helper: "helper" };
const WORD = { working: "Working", done: "Finished", stopped: "Stopped" };
export const nameOf = (n) => { const t = String(n || "helper").replace(/[_-]+/g, " ").trim(); return t.length < 3 ? t.toUpperCase() : t.replace(/^./, (c) => c.toUpperCase()); };
export const clock = (s) => { const n = Math.max(0, Math.round(s)); return n < 60 ? `${n}s` : `${Math.floor(n / 60)}m ${String(n % 60).padStart(2, "0")}s`; };
export const stepOf = (kind) => STEP[KIND[kind]] || STEP.data;

// one helper's calls as the chat's own steps, each with where it began and how it stands
export const stepsIn = (h) => (h.steps || []).map((s) => {
  const { id, args, title, tool_kind, paths, did } = s;
  const t = [{ type: "tool_call", name: s.name, detail: { tool_call_id: id, args, title, tool_kind, paths, did } }];
  if (s.status !== "in_progress") t.push({ type: "tool_result", name: s.id, detail: { tool_call_id: s.id, is_error: s.status === "failed", result: "" } });
  const step = stepsOf(t, { keepStart: false })[0];
  return step && { ...step, id: s.id, at: s.at };
}).filter(Boolean);

// ...the step it is on, or made last, in those words: one that failed did not do what it names
export const doingOf = (s) => (s.status === "error" ? `${activityLabel({ ...s, status: "running" })} did not work` : activityLabel(s.status === "running" ? s : { ...s, status: "done" }));

export function lanesOf(data) {
  const hs = data?.helpers || [], now = data?.now || 0;
  if (!hs.length) return { lanes: [], working: 0, took: 0 };
  const from = Math.min(...hs.map((h) => h.at)), working = hs.filter((h) => h.state === "working").length;
  const to = working ? now : Math.max(...hs.map((h) => h.ended || h.at)), span = Math.max(20, to - from), x = (at) => Math.min(100, Math.max(0, ((at - from) / span) * 100));
  const lanes = hs.map((h, i) => {
    const steps = stepsIn(h), end = h.state === "working" ? to : h.ended || to, last = steps.at(-1);
    const doing = h.state !== "working" ? firstLine(h.said) || WORD[h.state] : last ? doingOf(last) : "Reading its part of the job";
    return { id: h.id, seat: i % 6, name: nameOf(h.name), state: h.state, word: WORD[h.state], doing, said: h.said || "", steps, n: steps.length + (h.cut || 0), took: Math.max(0, end - h.at),
      left: x(h.at), width: Math.max(1, x(end) - x(h.at)), ticks: steps.map((s) => ({ id: s.id, x: x(s.at), color: stepOf(s.kind), bad: s.status === "error", label: activityLabel(s) })) };
  });
  return { lanes, working, took: to - from };
}
// ...what it found, in its first sentence's own words, the marks of its Markdown off - a heading over it only where there is nothing else
export const firstLine = (t) => String(t || "").split("\n").sort((a, b) => /^\s*#/.test(a) - /^\s*#/.test(b)).map((l) => l.replace(/^[#>*\-\s]+/, "").replace(/\*\*|`/g, "").trim()).find(Boolean) || "";
export const headOf = ({ lanes, working }) => { const n = lanes.length, one = (k) => `${k} ${k === 1 ? "helper" : "helpers"}`;
  if (!working) return lanes.every((l) => l.state === "done") ? `${one(n)} finished` : `${one(n)}, ${lanes.filter((l) => l.state === "stopped").length} stopped`;
  return working === n ? `${one(n)} at work` : `${working} of ${one(n)} at work`; };
