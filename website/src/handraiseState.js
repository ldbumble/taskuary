import { says, subState } from "./laneSays.js";
import { shownAgent } from "./kinds.js";
// Pure hand-raise state. Keeping this out of React makes the polling edge cases testable:
// delayed responses, uncertain idle screens, vanished processes, and multiple live rows.

const payload = (row, identity, cycle, finished = false) => ({
  tid: row.TaskId,
  ref: `TQ-${String(row.TaskId).padStart(4, "0")}`,
  agent: shownAgent(row),   // Taskuary, or a coding session's tool - never the profile (kinds.js)
  title: row.Title || "",
  asking: !finished && !!row.asking,
  state: finished ? "" : row.state || "", line: finished ? "" : row.line || "",   // the ONE sentence (laneSays), from the server
  finished,
  tail: (row.tail || []).slice(-2).join(" "),
  identity,
  eventId: `${row.TaskId}:${identity}:${finished ? "ended" : cycle}`,
});

const observations = (rows, idleWaiting) => {
  const out = new Map();
  for (const row of rows || []) {
    const tid = Number(row.TaskId);
    if (!Number.isFinite(tid)) continue;
    const session = row.kind === "session";
    const waiting = session && !!(row.asking || (row.waiting ?? (Number(row.idle) >= idleWaiting)));
    // A CLI prompt/spinner is authoritative. An unknown silent screen is only a fallback and
    // must repeat before it can change the stable state.
    const certain = !session || !!row.asking || row.phase === (waiting ? "parked" : "working");
    const identity = `${row.kind || "run"}:${row.StartedAt || row.RunId || "unknown"}:${row.AgentName || "agent"}`;
    const observation = { tid, state: waiting ? "waiting" : "working", certain, identity, row: { ...row, TaskId: tid } };
    const old = out.get(tid);
    // A terminal session is the owner's interactive truth when a headless run row for the
    // same task is also present. Array order must not decide the notification.
    if (!old || session || old.row.kind !== "session") out.set(tid, observation);
  }
  return out;
};

// Returns {state, raises}. Missing rows remain remembered: one incomplete live-runs response
// must not erase history. Two consecutive successful polls without a formerly-working process
// confirm that it ended and needs the owner's attention.
export function advanceHandRaises(previous = {}, rows = [], idleWaiting = 45) {
  const state = { ...previous }, raises = [], seen = observations(rows, idleWaiting);

  for (const [tid, obs] of seen) {
    const key = String(tid), old = previous[key];
    if (!old || old.identity !== obs.identity || old.ended) {
      // A fast CLI can ask before the first 8-second poll. Treat an authoritative prompt as
      // the event it is instead of requiring an earlier "working" snapshot. Unknown idle
      // screens still need a confirming poll so one stalled response cannot ring the bell.
      const firstWaiting = obs.state === "waiting" && obs.certain;
      state[key] = { identity: obs.identity, stable: firstWaiting ? "waiting" : "working",
        candidate: obs.state === "waiting" && !obs.certain ? "waiting" : null,
        count: obs.state === "waiting" && !obs.certain ? 1 : 0,
        cycle: firstWaiting ? 1 : 0, missing: 0, ended: false, row: obs.row };
      if (firstWaiting) raises.push(payload(obs.row, obs.identity, 1));
      continue;
    }
    if (old.stable === obs.state) {
      state[key] = { ...old, candidate: null, count: 0, missing: 0, row: obs.row };
      continue;
    }
    const count = old.candidate === obs.state ? old.count + 1 : 1;
    if (obs.certain || count >= 2) {
      const cycle = old.cycle + (obs.state === "waiting" ? 1 : 0);
      state[key] = { ...old, stable: obs.state, candidate: null, count: 0, cycle,
        missing: 0, ended: false, row: obs.row };
      if (obs.state === "waiting") raises.push(payload(obs.row, obs.identity, cycle));
    } else {
      state[key] = { ...old, candidate: obs.state, count, missing: 0, row: obs.row };
    }
  }

  for (const [key, old] of Object.entries(previous)) {
    if (seen.has(Number(key))) continue;
    const missing = (old.missing || 0) + 1;
    state[key] = { ...old, missing };
    if (missing >= 2 && old.stable === "working" && !old.ended) {
      state[key] = { ...state[key], ended: true };
      raises.push(payload(old.row, old.identity, old.cycle, true));
    } else if (missing >= 2) {
      state[key] = { ...state[key], ended: true };
    }
  }
  return { state, raises };
}

// One browser window should claim a transition for all windows on the same Taskuary origin.
// The event id includes the waiting cycle, so it is safe to remember for the session's life:
// reloads do not ring again, while a later genuine stop has a new id and still does.
export function claimHandRaise(storage, raise) {
  if (!storage) return true;
  try {
    const key = `tq.handraise.${encodeURIComponent(raise.eventId || `${raise.tid}:${raise.identity}`)}`;
    if (storage.getItem(key)) return false;
    storage.setItem(key, "1");
    return true;
  } catch { return true; }
}

const TRACKER_KEY = "tq.handraise.tracker.v1";

export function loadHandRaiseState(storage) {
  if (!storage) return {};
  try {
    const got = JSON.parse(storage.getItem(TRACKER_KEY) || "{}");
    return got && typeof got === "object" && !Array.isArray(got) ? got : {};
  } catch { return {}; }
}

export function saveHandRaiseState(storage, state) {
  if (!storage) return;
  try { storage.setItem(TRACKER_KEY, JSON.stringify(state || {})); } catch { /* private mode/full storage */ }
}

export const isWatchingTask = (tab, selected, tid) => tab === "Tasks" && Number(selected) === Number(tid);

export const handRaiseWhat = (raise) => raise.finished ? `${raise.agent} finished` : raise.line || says(subState(raise), raise.agent);

export const enqueueHandRaise = (queue, raise) => [...(queue || []), raise];
// ...and a queued hand whose session has gone from the live rows is let go (the email walk, 2026-10-29: a task deleted while its agent
// asked still popped "asked you" with an Open to nowhere). A finished one is about a session that has gone: it stays.
export const pruneHandRaises = (queue, rows) => {
  const live = new Set((rows || []).map((r) => Number(r.TaskId)));
  const q = queue || [], kept = q.filter((r) => r.finished || live.has(Number(r.tid)));
  return kept.length === q.length ? q : kept;
};
export const dismissHandRaise = (queue) => (queue || []).slice(1);

// WHEN THE HAND-RAISE WATCH LOOKS AGAIN BY ITSELF (the owner, 2026-12-09: "if code is running for no reason it should be fixed" - it read
// /api/runs/live every 8 s on every page for as long as any agent was live, 4069 reads in his log, most over sessions parked on him). A
// write, a start and a session's output are pushed (task-changed, run-tail) and read as they come; what no event says is a session going
// quiet at its prompt. So it looks by itself only while that can happen: LOOK ms on while a change it saw is not yet confirmed (an unknown
// quiet screen, a row gone once), and while a session is at work at LOOK doubling with each look nothing was pushed before, to MOST. With
// every session waiting on him, or none, it asks nothing: null.
export const LOOK = 8000, LOOK_MOST = 64000;
export const nextLook = (state = {}, rows = [], quiet = 0, idleWaiting = 45) => {
  if (Object.values(state).some((s) => !s.ended && (s.candidate || s.missing))) return LOOK;
  const calm = Math.min(LOOK_MOST, LOOK * 2 ** quiet);
  // ...and a screen Taskuary cannot read parks by its quiet alone (terminal.stable_phase_of): looked at as that comes due
  return (rows || []).filter((r) => r.kind === "session" && !(r.asking || (r.waiting ?? false))).reduce((ms, r) =>
    Math.min(ms ?? calm, calm, r.phase === "working" ? calm : Math.max(2000, (idleWaiting + 1 - (Number(r.idle) || 0)) * 1000)), null);
};

// setInterval does not wait for promises. Without this gate, an older slow response can land
// after a newer one and rewind the tracker, making the next poll ring again at random.
export const nonOverlapping = (work) => {
  let inFlight = false;
  return async () => {
    if (inFlight) return false;
    inFlight = true;
    try { await work(); return true; }
    finally { inFlight = false; }
  };
};
