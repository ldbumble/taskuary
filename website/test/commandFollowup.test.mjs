import test from "node:test";
import assert from "node:assert/strict";
import { commandBar } from "../src/bulkCard.js";

test("a running command's bar fills only once it has ended", () => {
  const run = {run:"7-a", running:true, progress:{pct:100,text:"100%"}};
  assert.equal(commandBar(run).value,null);
  Object.assign(run,{running:false,exit:0,ended:"2026-12-15T16:11:04"});
  assert.equal(commandBar(run).value,100);
});

test("quiet output does not turn a maintenance step into a command result", () => {
  const run = {running:true, tail:"DBCC execution completed.", secs:1120, quiet_secs:1050};
  assert.match(commandBar(run).said, /Running.*No new output for 17 min/);
  assert.doesNotMatch(commandBar({...run,quiet_secs:0}).said, /No new output/);
  for (const exit of [0, 1]) {
    const label = commandBar({...run, running:false, exit}).said;
    assert.match(label, exit ? /Failed/ : /Finished/);
    assert.doesNotMatch(label, /No new output/);
  }
});
