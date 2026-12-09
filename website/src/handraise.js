// The agent raised its hand: a session that was working has gone quiet at its prompt (the
// Board's "waiting on you"), or asked a question. This is the one moment worth a sound - you
// are on another tab or another app, and the thing you delegated is now waiting on you.
//
// Sounds are synthesised with WebAudio, so there is no file to ship and nothing to fetch;
// each is a few hundred milliseconds and deliberately soft. The desktop notification is the
// browser's own (Notification API); pywebview surfaces it as the OS's.
import { useEffect, useRef } from "react";
import api from "./api";
import { IDLE_WAITING } from "./ui.jsx";
import { advanceHandRaises, claimHandRaise, loadHandRaiseState, LOOK, nextLook, nonOverlapping,
  saveHandRaiseState } from "./handraiseState.js";
import { runsAgain, watchRuns } from "./liveRuns.js";
import { onLive } from "./live.js";
import { AHEAD_MIN, dueMeetings, meetingId, nextLook as nextMeetingLook, rememberRung, rungBefore } from "./meetingAlert.js";

export const SOUNDS = ["off", "chime", "bell", "knock", "pop"];

let ctx = null;
const ac = () => (ctx ||= new (window.AudioContext || window.webkitAudioContext)());

const tone = (freq, at, dur, gain = 0.18, type = "sine") => {
  const c = ac(), o = c.createOscillator(), g = c.createGain();
  o.type = type; o.frequency.setValueAtTime(freq, at);
  g.gain.setValueAtTime(0, at); g.gain.linearRampToValueAtTime(gain, at + 0.012); g.gain.exponentialRampToValueAtTime(0.0008, at + dur);
  o.connect(g).connect(c.destination); o.start(at); o.stop(at + dur + 0.05);
};
const noise = (at, dur, gain = 0.25) => {
  const c = ac(), n = Math.floor(c.sampleRate * dur), b = c.createBuffer(1, n, c.sampleRate), d = b.getChannelData(0);
  for (let i = 0; i < n; i++) d[i] = (Math.random() * 2 - 1) * (1 - i / n) ** 2;
  const s = c.createBufferSource(), g = c.createGain(), f = c.createBiquadFilter();
  f.type = "lowpass"; f.frequency.value = 900; s.buffer = b; g.gain.value = gain;
  s.connect(f).connect(g).connect(c.destination); s.start(at);
};

export function playSound(name) {
  if (!name || name === "off") return;
  try {
    const c = ac(); if (c.state === "suspended") c.resume();
    const t = c.currentTime + 0.02;
    if (name === "chime") { tone(880, t, 0.35); tone(1318.5, t + 0.16, 0.5, 0.14); }           // a fifth up, two notes
    else if (name === "bell") { tone(1046.5, t, 1.1, 0.16); tone(2093, t, 0.6, 0.05); tone(2637, t, 0.35, 0.03); } // one strike with overtones
    else if (name === "knock") { noise(t, 0.09); noise(t + 0.17, 0.09, 0.2); }                     // two soft knocks
    else if (name === "pop") { tone(520, t, 0.12, 0.2, "triangle"); tone(780, t + 0.05, 0.1, 0.12, "triangle"); }
  } catch { /* no audio device, or autoplay blocked before the first click - the toast still shows */ }
}

export async function desktopNotify(title, body, onClick) {
  if (typeof Notification === "undefined") return false;
  try {
    if (Notification.permission === "default") await Notification.requestPermission();
    if (Notification.permission !== "granted") return false;
    const n = new Notification(title, { body, silent: true, tag: title });
    if (onClick) n.onclick = () => { window.focus(); onClick(); n.close(); };
    return true;
  } catch { return false; }
}

// Watch every live agent; call onRaise({tid, ref, agent, title, asking, tail}) on the moment
// a task's agent flips from working to waiting. The tracker is persisted so a fast question
// seen on the very first poll rings once, while a reload cannot replay the same hand-raise.
// `onRows(rows)`: every read's live rows, so a queued hand whose session has gone can be let go (pruneHandRaises).
// ...on the one shared read of the live runs (liveRuns.js): asked as the socket says something moved, never by a clock of its own
export function useHandRaise(onRaise, onRows = null) {
  const tracker = useRef(null);
  useEffect(() => watchRuns((rows) => {
    let storage = null;
    try { storage = window.localStorage; } catch { /* private mode */ }
    if (tracker.current === null) tracker.current = loadHandRaiseState(storage);
    onRows?.(rows);
    const next = advanceHandRaises(tracker.current, rows, IDLE_WAITING);
    tracker.current = next.state;
    saveHandRaiseState(storage, next.state);
    for (const raise of next.raises) {
      if (claimHandRaise(storage, raise)) onRaise(raise);
    }
    // ...a change seen once (an unknown quiet screen, a row gone) is confirmed by the look after it
    if (nextLook(next.state) === LOOK) runsAgain(LOOK);
  }), [onRaise, onRows]);
}

// A MEETING FIFTEEN MINUTES OUT (meetingAlert.js): onDue(event) once per meeting. The calendar is read at the moment the next one comes
// due and when a sync has ended (meetingAlert.nextLook) - behind another tab too - never every minute
export function useMeetingAlerts(onDue) {
  const cb = useRef(onDue);
  cb.current = onDue;
  useEffect(() => {
    let alive = true, st = null, timer = 0;
    try { st = window.localStorage; } catch { /* private mode */ }
    const poll = nonOverlapping(async () => {
      clearTimeout(timer);
      let events = [];
      try {
        const { data } = await api.get("/api/calendar/upcoming", { params: { hours: AHEAD_MIN / 60 } });
        if (!alive) return;
        events = data?.events || [];
        const due = dueMeetings(events, Date.now(), rungBefore(st));
        if (due.length) { rememberRung(st, due.map(meetingId), Date.now()); due.forEach((e) => cb.current?.(e)); }
      } catch { /* the server is asleep or the calendar unread: looked at again below, and when the socket is back */ }
      if (alive) timer = setTimeout(poll, nextMeetingLook(events, Date.now(), rungBefore(st)));
    });
    poll();
    const off = onLive("ingest-status", () => alive && poll(), { wait: 5000, max: 60000, hidden: true });
    return () => { alive = false; clearTimeout(timer); off(); };
  }, []);
}
