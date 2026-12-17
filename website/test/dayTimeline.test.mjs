import test from "node:test";
import assert from "node:assert/strict";
import { tsMs, setTz } from "../src/dates.js";
import { agendaState, dayTimeline, duration, relativeMeeting } from "../src/dayTimeline.js";

test("pending calendars never advertise a missing connection", () => {
  const waiting = { events: [], sources: [], pending: true };
  assert.equal(agendaState(null), "loading");
  assert.equal(agendaState(waiting), "loading");
  assert.equal(agendaState({ events: [] }), "loading");
  assert.equal(agendaState({ ...waiting, off: true }), null);
  assert.equal(agendaState({ events: [], sources: [], errors: ["failed"] }), "error");
  assert.equal(agendaState({ events: [], sources: [] }), "none");
  assert.equal(agendaState({ events: [], sources: ["work"] }), "empty");
  assert.equal(agendaState({ events: [{ subject: "Meeting" }], sources: ["work"] }), "ready");
});

const date = "2026-12-16";
const at = (time) => date + " " + time;
const event = (subject, start, end) => ({ subject, start: at(start), end: end && at(end) });
const draw = (events, time) => dayTimeline({ date, events }, tsMs(at(time)));

test("the day opens on the first ongoing or upcoming meeting, then the last finished one", () => {
  const events = [event("Client", "10:00", "10:30"), event("Prep", "09:00", "09:15")];
  assert.equal(draw(events, "08:00").current.event.subject, "Prep");
  assert.equal(draw(events, "09:00").current.state, "live");
  assert.equal(draw(events, "09:15").current.event.subject, "Client");
  assert.equal(draw(events, "10:30").current.state, "past");
  assert.equal(duration(draw(events, "13:00").scheduled), "45m");
});

test("overlaps get separate lanes, while the time total counts each minute only once", () => {
  const plan = draw([event("A", "09:00", "10:00"), event("B", "09:30", "10:30"), event("C", "10:00", "10:10")], "09:40");
  assert.deepEqual(plan.meetings.map((m) => m.lane), [0, 1, 0]);
  assert.equal(duration(plan.scheduled), "1h 30m");
  assert.ok(plan.meetings[0].left < plan.nowAt && plan.meetings[2].left > plan.nowAt);
});

test("meeting countdowns update across start and end boundaries without inventing a finish time", () => {
  const { current } = draw([event("Finance", "10:00", "10:45")], "09:15");
  assert.equal(relativeMeeting(current, tsMs(at("09:15"))), "Starts in 45m");
  assert.equal(relativeMeeting(current, tsMs(at("10:00"))), "45m left");
  assert.equal(relativeMeeting(current, tsMs(at("10:44:59"))), "1m left");
  assert.equal(relativeMeeting(current, tsMs(at("10:45"))), "Finished");
  assert.equal(relativeMeeting({ start: 0, end: 0 }, tsMs(at("10:45"))), "");
});

test("all day, missing times and unknown durations stay accessible without inventing booked hours", () => {
  const holiday = { subject: "Holiday", all_day: true, start: date };
  const plan = draw([holiday, { subject: "Missing" }, event("Catch up", "12:00")], "09:00");
  assert.equal(plan.entries.length, 3);
  assert.equal(plan.meetings.length, 1);
  assert.equal(plan.scheduled, 0);
  assert.equal(draw([holiday], "09:00").current.event, holiday);
});

test("late meetings clip at midnight in the configured timezone", () => {
  setTz("Asia/Kolkata");
  try {
    const plan = draw([{ ...event("Night shift", "23:15"), end: "2026-12-17 01:00" }], "23:30");
    assert.equal(duration(plan.scheduled), "45m");
    assert.equal(plan.current.state, "live");
    assert.equal(plan.current.left + plan.current.width, 100);
    assert.equal(plan.ticks.at(-1), "12 AM");
  } finally { setTz(""); }
});
