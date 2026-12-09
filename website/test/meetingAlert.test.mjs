// A meeting is a notification fifteen minutes before it, with Prepare (the owner, 2026-11-09: "just add a notification ... 15 minutes
// before the meeting, not two hours"). The poll rings each meeting once; Prepare posts the event as the server's MeetingPrepBody.
import test from "node:test";
import assert from "node:assert/strict";
import { AHEAD_MIN, LEAD_MIN, dueMeetings, meetingId, nextLook, prepBody, rememberRung, rungBefore } from "../src/meetingAlert.js";

const at = (now, m) => { const d = new Date(now + m * 60000), p = (n) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}`; };

test("only a timed meeting inside fifteen minutes, not begun and not rung before, is due", () => {
  const now = new Date(2026, 10, 9, 14, 0).getTime();
  const evs = [["Ops sync", 10], ["Budget check", LEAD_MIN], ["Vendor call", 60], ["Late review", 120], ["Started", -2]]
    .map(([subject, m]) => ({ subject, start: at(now, m), end: at(now, m + 30), all_day: false }));
  evs.push({ subject: "Holiday", start: at(now, 5), all_day: true });
  assert.deepEqual(dueMeetings(evs, now).map((e) => e.subject), ["Ops sync", "Budget check"]);
  assert.deepEqual(dueMeetings(evs, now, new Set([meetingId(evs[0])])).map((e) => e.subject), ["Budget check"]);
  assert.deepEqual(dueMeetings(null, now), []);
});

// ...AND THE CALENDAR IS READ WHEN A MEETING COMES DUE, NEVER EVERY MINUTE (the owner, 2026-12-09: "if code is running for no reason it
// should be fixed"): the next look is the moment the soonest meeting not yet rung comes inside its fifteen, else as what was read runs out
test("the calendar is looked at again when the next meeting comes due, else once what was read is nearly used up", () => {
  const now = new Date(2026, 10, 9, 14, 0).getTime(), ev = (subject, m, more = {}) => ({ subject, start: at(now, m), all_day: false, ...more });
  const edge = (AHEAD_MIN - LEAD_MIN - 1) * 60000;
  assert.equal(nextLook([], now), edge, "nothing ahead: once the hour read is nearly used up, a meeting at its far end not yet inside its fifteen");
  assert.equal(nextLook(null, now), edge);
  assert.equal(nextLook([ev("Vendor call", 40), ev("Late review", 55)], now), 25 * 60000 + 500, "at the moment the soonest comes inside fifteen minutes");
  assert.equal(nextLook([ev("Ops sync", 10), ev("Holiday", 30, { all_day: true })], now), edge, "one already inside rang at this read; an all-day one never rings");
  const first = ev("Vendor call", 40);
  assert.equal(nextLook([first, ev("Late review", 55)], now, new Set([meetingId(first)])), 40 * 60000 + 500, "one rung before is not waited for again");
  let reads = 0; for (let t = 0; t < 3600000; t += nextLook([], now + t)) reads += 1;
  assert.ok(reads <= 2, `${reads} reads in an empty hour (it was 60)`);
});

test("a meeting rung is remembered across reloads for a day, then let go", () => {
  const box = {}, st = { getItem: (k) => box[k] ?? null, setItem: (k, v) => { box[k] = v; } };
  rememberRung(st, ["2026-11-09 14:10|Ops sync"], 1000);
  assert.ok(rungBefore(st).has("2026-11-09 14:10|Ops sync"));
  rememberRung(st, ["2026-11-10 09:00|Standup"], 1000 + 86400000 + 1);
  assert.deepEqual([...rungBefore(st)], ["2026-11-10 09:00|Standup"]);
});

