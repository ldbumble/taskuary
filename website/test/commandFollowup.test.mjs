import test from "node:test";
import assert from "node:assert/strict";
import { commandPositions } from "../src/chatStream.js";
import { commandBar } from "../src/bulkCard.js";

test("one running command follows owner questions and stays at the last one before exit", () => {
  const run = {run:"7-a", running:true, progress:{pct:100,text:"100%"}};
  const card = {kind:"card", view:{run}};
  const line = n => ({kind:"line", id:n, at:"2026-12-15 16:11:0"+n});
  const items = [{kind:"turn", cards:[card]},line(1),line(2),{...line(3),auto:true}];
  assert.equal(commandBar(run).value,null);
  assert.deepEqual([...commandPositions(items).after],[[2,[run]]]);
  Object.assign(run,{running:false,exit:0,ended:"2026-12-15T16:11:04"});
  assert.deepEqual([...commandPositions([...items,line(5)]).after],[[2,[run]]]);
  assert.equal(commandPositions([card,line(5)]).moved.size,0);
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
