// Polls that exist to keep a visible screen honest should not run while the window is
// in the background. The Studio animation clock still ticks this way; Timeline / Board /
// Studio *data* now rides the live socket (live.js) instead. Hand-raise notifications
// are the remaining exception: they fire BECAUSE you are on another tab, so they keep
// their own timer.
//
// No document (node:test, SSR) behaves as visible - the interval just runs.

export function pollWhileVisible(fn, ms) {
  let id = 0;
  const visible = () => typeof document === "undefined" || document.visibilityState !== "hidden";
  const arm = (fromVisibility) => {
    clearInterval(id);
    id = 0;
    if (visible()) {
      // Re-arming on hidden->visible used to only start the interval, so the
      // Timeline could sit on a 30s-stale list until the first tick.
      if (fromVisibility) fn();
      id = setInterval(fn, ms);
    }
  };
  arm(false);
  const onChange = () => arm(true);
  if (typeof document !== "undefined") document.addEventListener("visibilitychange", onChange);
  return () => {
    clearInterval(id);
    if (typeof document !== "undefined") document.removeEventListener("visibilitychange", onChange);
  };
}

// Views kept mounted behind another tab need a fresh read at the moment they become
// active, not only when their next interval happens to fire.
export function pollWhileActive(active, fn, ms) {
  if (!active) return undefined;
  if (typeof document === "undefined" || document.visibilityState !== "hidden") fn();
  return pollWhileVisible(fn, ms);
}

// A POLL THAT CALMS WHILE NOTHING MOVES (2026-11-09). A running agent's page read its task every 3 s and its chat every 2.5 s, at
// 0.4-4 s a read on a busy home, the same answer nearly every time - and each read waited behind the rail's build for the next
// press. `fn` resolves false when its read changed nothing: the gap doubles, up to `most`; any other answer (a change, an error)
// snaps it back to `ms`. Writes still arrive at once over the live socket (task-changed) - this is only the safety net. `first`:
// read at once, as pollWhileActive does. Hidden, it waits; shown again, it reads at once and starts from `ms`.
export function pollCalming(active, fn, ms, most = ms * 4, first = true) {
  if (!active) return undefined;
  let gap = ms, id = 0, dead = false;
  const hidden = () => typeof document !== "undefined" && document.visibilityState === "hidden";
  const arm = () => { clearTimeout(id); id = 0; if (!dead && !hidden()) id = setTimeout(beat, gap); };
  async function beat() {
    let moved = true;
    try { moved = (await fn()) !== false; } catch { moved = true; }
    gap = moved ? ms : Math.min(most, gap * 2);
    arm();
  }
  const onChange = () => { if (hidden()) { clearTimeout(id); id = 0; } else { gap = ms; clearTimeout(id); beat(); } };
  if (first && !hidden()) beat(); else arm();
  if (typeof document !== "undefined") document.addEventListener("visibilitychange", onChange);
  return () => {
    dead = true; clearTimeout(id);
    if (typeof document !== "undefined") document.removeEventListener("visibilitychange", onChange);
  };
}

// A BURST OF WAKE-UPS IS ONE READ (2026-11-09). A working agent's hooks poke task-changed every few seconds, and the coding chat read
// itself again on each one - beside its own poll, about once a second at 0.5-3 s a read, each queued beside the press the owner was
// making. `wake()` runs `fn` at once when it has not run for `ms`, else once at the end of that gap; never two at a time (a wake
// during a read is one more read after it). Returns [wake, stop]; `stop()` says whether a read was still owed (a wake not yet run, or one
// heard during the read at work) - so whoever takes over the wakes reads it, never drops it.
export function coalesced(fn, ms) {
  let last = -Infinity, id = 0, busy = false, again = false, dead = false;
  const run = async () => {
    id = 0;
    if (dead) return;
    if (busy) { again = true; return; }
    busy = true; last = Date.now();
    try { await fn(); } catch { /* a failed read is the next wake's to retry */ }
    busy = false;
    if (again && !dead) { again = false; wake(); }
  };
  function wake() {
    if (dead || id) return;
    if (busy) { again = true; return; }
    id = setTimeout(run, Math.max(0, last + ms - Date.now()));
  }
  return [wake, () => { const owed = !dead && (!!id || again); dead = true; clearTimeout(id); id = 0; again = false; return owed; }];
}

// A LOOK AT REST, BESIDE THE SOCKET (stress round, 2026-11-18): a view that a push wakes still looks by itself now and then - for a lost
// event, a hidden tab whose wake-ups wait, and a write that pokes nothing - at every tick while the socket is down, else once per
// REST_LOOK_MS (or `every`) since its `last` read. One rule for the chat, at rest and at work, and the hand-raise watch.
export const REST_LOOK_MS = 30000;
export const restLook = ({ socket = false, last = 0, now = Date.now(), every = REST_LOOK_MS } = {}) => !socket || now - last >= every;

// ...AND THE TICK IS A WAKE LIKE ANY OTHER (his live app, 2026-12-02: a turn's state read every second while each read took 10-17 s - five of
// one task's reads at once, each slowing the others, the slowest 124 s): pokes and the look at rest go through one coalesced read, so a tick
// during a read is one read after it, never a second beside it. `socket()`: is the live socket up. Returns [wake, stop].
export function looking(fn, ms, tick, every, socket) {
  let last = Date.now();
  const [wake, stop] = coalesced(() => { last = Date.now(); return fn(); }, ms);
  const t = setInterval(() => { if (restLook({ socket: socket(), last, now: Date.now(), every })) wake(); }, tick);
  return [wake, () => { clearInterval(t); return stop(); }];
}

// A VALUE'S CHANGE, ONCE (speed round, 2026-11-18): `moved(now)` is true when `now` is not what the previous call saw - the first call only
// remembers `first`, so an effect that runs on its first draw is not a change. The chat's "working" flag tells the page through it.
export const changes = (first) => { let was = first; return (now) => { const moved = was !== now; was = now; return moved; }; };

// WHAT IS FETCHED ONLY WHERE HE CAN SEE IT, one rule for a row's outputs, a diff, a file's preview and a clip: `f`, once, as `el` comes within `near`
// of the screen - counted from the edge of the chat it scrolls in too (`scrollMargin`; a browser without it waits for the edge itself). -> its cancel
export const whenSeen = (el, f, near = "200px") => {
  if (!el || typeof IntersectionObserver === "undefined") { f(); return () => {}; }
  const io = new IntersectionObserver((es) => { if (es.some((e) => e.isIntersecting)) { io.disconnect(); f(); } }, { rootMargin: near, scrollMargin: near });
  io.observe(el); return () => io.disconnect();
};
export const AHEAD = "800px";        // ...a file, a picture, a clip: about a screen ahead of him
