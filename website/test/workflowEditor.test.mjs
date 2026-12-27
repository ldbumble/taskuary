// A workflow has its own page (the owner, 2026-10-15: "there are a lot of buttons in weird places in workflows").
import assert from "node:assert/strict";
import fs from "node:fs";
import test from "node:test";

const read = (name) => fs.readFileSync(new URL(`../src/${name}`, import.meta.url), "utf8");
// the schedule helpers are plain functions; import them without React by slicing them out of the module
const src = read("WorkflowEditor.jsx");
test("write approval ignores only the step name and object key order", () => {
  const code = read("ApproveWrite.jsx");
  const sameStep = new Function(code.slice(code.indexOf("const stable"), code.indexOf("export function useWrites"))
    .replace("export const", "const") + "; return sameStep;")();
  const saved = { label: "Original", params: [{ label: "A", id: 1 }] };
  assert.equal(sameStep(saved, { params: [{ id: 1, label: "A" }], label: "Rename" }), true);
  assert.equal(sameStep(saved, { ...saved, params: [{ label: "B", id: 1 }] }), false);
  assert.equal(sameStep({ params: { a: 1, b: 2 } }, { params: { "a:1,b": 2 } }), false);
});
test("late write reads cannot undo Take back or clear a newer approval", async () => {
  const code = read("ApproveWrite.jsx");
  const pending = [];
  const api = { get: () => new Promise((resolve, reject) => pending.push({
    finish: approved => resolve({ data: { data: [{ step: "a", approved }] } }), reject,
  })) };
  let state, memo, version, cleanup, changed;
  const useWrites = new Function("api", "useState", "useEffect", "useMemo",
    code.slice(code.indexOf("function useWrites"), code.indexOf("export default function")) + "; return useWrites;")(
    api, initial => [state ?? initial, value => { state = value; }],
    effect => { if (changed) { cleanup?.(); cleanup = effect(); } },
    factory => { if (changed) memo = factory(); return memo; });
  const render = (saved = "{}") => {
    changed = version !== saved;
    version = saved;
    return useWrites("synthetic", saved);
  };
  const [, reload] = render();
  const afterRevoke = reload();
  pending[1].finish(false);
  await afterRevoke;
  pending[0].finish(true);
  await Promise.resolve();
  assert.equal(render()[0].a.approved, false);
  const stale = reload(), current = reload();
  pending[3].finish(true);
  await current;
  pending[2].reject(new Error("late"));
  await stale;
  assert.equal(render()[0].a.approved, true);
  assert.deepEqual(render("edited")[0], {});
  await reload();
  assert.equal(pending.length, 5);
  pending[4].finish(false);
  await Promise.resolve();
  assert.equal(render("edited")[0].a.approved, false);
});
const helpers = src.slice(src.indexOf("const DAYS"), src.indexOf("const Field"));
const { scheduleOf, withSchedule } = new Function(`${helpers.replace(/export /g, "")}; return { scheduleOf, withSchedule };`)();

test("every Monday at 8 is a weekly cron, and reads back as Monday - never daily", () => {
  const c = withSchedule({ title: "x", daily_at: "08:00" }, { mode: "weekly", at: "08:00", days: [1] });
  assert.deepEqual(c, { title: "x", cron: "0 8 * * 1" });
  assert.deepEqual(scheduleOf(c), { mode: "weekly", at: "08:00", days: [1] });
});

test("each schedule is one key, and the others are cleared", () => {
  assert.deepEqual(withSchedule({ cron: "0 8 * * 1" }, { mode: "daily", at: "07:30" }), { daily_at: "07:30" });
  assert.deepEqual(withSchedule({ daily_at: "07:30" }, { mode: "monthly", at: "09:00", day: 1 }), { cron: "0 9 1 * *" });
  assert.deepEqual(withSchedule({ daily_at: "07:30" }, { mode: "every", minutes: "45" }), { every_minutes: 45 });
  assert.deepEqual(withSchedule({ daily_at: "07:30", every_minutes: 5 }, { mode: "manual" }), {});
  assert.deepEqual(scheduleOf({ cron: "0 7 * * 1-5" }), { mode: "weekly", at: "07:00", days: [1, 2, 3, 4, 5] });
  assert.deepEqual(scheduleOf({ cron: "*/5 * * * *" }), { mode: "cron", cron: "*/5 * * * *" });
});

// THE OWNER, 2026-11-29: "by default routines should overwrite each other ... it should be a setting if routines overwrite each other. default
// they do" - the routine's own switch, on unless he turns it off (taskuary/workflows.py replaces reads the same)
test("a routine's runs replace each other unless its own switch is off", () => {
  const { replacesRuns } = new Function(`${helpers.replace(/export /g, "")}; return { replacesRuns };`)();
  assert.equal(replacesRuns({}), true); assert.equal(replacesRuns({ replace_runs: true }), true); assert.equal(replacesRuns({ replace_runs: false }), false);
});
