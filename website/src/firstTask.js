// SETUP'S LAST PAGE, IN WORDS (firsttask.py, FirstTask.jsx): the first task an agent worked on, what the page says of it and the one press each has
import { activityLabel } from "./agentSteps.js";
import { label } from "./buttons.js";
import { eventsOf, turnParts, turnSteps, workRows } from "./chatStream.js";
import { plural } from "./timeWords.js";

export const LINES = 3;                  // the lines its steps take: all of them, or how many came before and the newest two
const one = (to) => (to && !/[,;]/.test(to) ? ` to ${to}` : "");
// {title, line, press} of task `t`
export function saidOf(t) {
  const did = "An agent did this while you were setting up.";
  if (t.state === "ready" && t.card?.text) { const kind = t.card.kind === "email" ? "email" : "reply";
    return { title: `Your ${kind}${one(t.card.to)} is already written`, line: `${did} Nothing goes out until you send it.`, press: `Open the ${kind}` }; }
  if (t.state === "ready") return { title: "Your first task is ready for your OK", line: `${did} It waits for your press.`, press: "Take a look" };
  if (t.state === "done") return { title: "Your first task is already done", line: did, press: "See what it did" };
  if (t.state === "asks") return { title: "Your first task has one question for you", line: "An agent is on it, and needs something only you know.", press: label("answer_agent") };
  if (t.state === "working") return { title: "An agent is already on your first task", line: "It carries on without you, and the result will be in your day.", press: "Watch it work" };
  if (t.state === "next") return { title: "An agent is about to start your first task", line: "It starts by itself. No need to wait.", press: "Open the task" };
  return { title: "Your first task is waiting for your OK", line: "The sender is new here, so no agent starts until you say so.", press: "Take a look" };
}

// the line with no task to show: what came in, and what happens next - never more than is true
export function noneSaid(n) {
  if (!n || n.came === undefined) return "Taskuary is reading and sorting what came in. Your day is ready - everything waiting, most important first.";
  if (n.sorting || n.reading) return `Taskuary is sorting what came in${n.sorting ? `, ${n.sorting} to go` : ""}. When something needs an agent, one starts by itself.`;
  const why = String(n.why || "").trim().replace(/\.$/, "");
  const got = n.came ? `${plural(n.came, "message")} read and sorted${n.waiting ? `, ${n.waiting} waiting in your day` : ""}.` : "Nothing new has come in yet.";
  return `${got} ${why ? `${why[0].toUpperCase()}${why.slice(1)}.` : "When one needs an agent, it starts by itself."}`;
}

// asked again while it can still change by itself; one that waits for him stands as it is
export const moving = (t) => !!t && (["working", "next"].includes(t.state) || (t.state === "none" && !!(t.sorting || t.reading || t.missed)));
// what the page shows after a read: a read that failed (null) leaves it as it stood and is tried again, and a task gone for two reads running - its agent stopped, or was
// stopped - gives way to what came in. Once is the moment between an agent's last step and its card
export const stillShown = (shown, got) => (!shown?.tid ? got || { state: "none", missed: true } : got?.tid ? got : got && shown.gone ? got : { ...shown, gone: !!got });
// worth stopping him for on his way into his day
export const worked = (t) => ["ready", "done", "asks", "working"].includes(t?.state);

// its steps, each in the words the task's own chat says them in: {rows: [{id, text, running}], before}
export function stepsSaid(t) {
  const rows = workRows(turnParts(eventsOf(turnSteps({ steps: t.steps || [] }), t.state === "working")))
    .map((r) => ({ id: r.id, text: r.type === "edit" ? r.summary : activityLabel(r), running: r.running || r.status === "running" }));
  return rows.length > LINES ? { rows: rows.slice(1 - LINES), before: rows.length + 1 - LINES } : { rows, before: 0 };
}
