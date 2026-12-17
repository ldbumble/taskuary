import test from "node:test";
import assert from "node:assert/strict";
import { comparePeriods, matrix, timeline } from "../src/dashboard/periods.js";
import { delta, daysAgo } from "../src/dashboard/slice.js";

const now = new Date("2026-03-11T12:00:00");
const row = (age, channel, cost) => ({ day: daysAgo(age, now), channel, cost });
const tile = { x: "channel" };
const data = [row(0,"mail",4), row(6,"mail",2), row(7,"mail",1), row(13,"chat",6), row(14,"mail",99)];

test("periods include both edges, separate previous records and keep a source drill for each mark", () => {
  const { series } = comparePeriods(data, tile, "day", 7, now);
  assert.deepEqual(series.map(g => [g.key,g.value,g.was,g.change]), [["mail",2,1,1],["chat",0,1,-1]]);
  assert.deepEqual(series[0].rows, data.slice(0,2));
  assert.deepEqual(series[0].prior, [data[2]]);
  assert.equal(comparePeriods(data.slice(0,2),tile,"day",7,now).series[0].change,null);
  assert.equal(comparePeriods(data,tile,"day",0,now).hasPrior,false);
  assert.equal(delta(data.slice(0,2),"day",7,"count",null,now),null);
});

test("heatmap keeps calendar boundaries, missing prices and the exact records through bucketing", () => {
  const points = [...data,row(5,"chat",null),row(-1,"mail",999),{day:"2026-02-31",channel:"bad"}];
  const m = matrix(points, {...tile,agg:"sum",y:"cost"}, "day",7,now);
  assert.equal(m.bins.length,7);
  assert.equal(m.series[0].cells[0].value,2);
  assert.equal(m.series[0].cells[6].value,4);
  assert.equal(m.series[1].cells[1].value,null);
  assert.equal(m.peak,4);
  const month = matrix(points,tile,"day",30,now);
  assert.equal(month.series.flatMap(g=>g.cells.flatMap(cell=>cell.rows)).length,6);
  assert.ok(month.bins.length<=14);
  assert.equal(matrix([],tile,"day",0,now),null);
});

test("timeline keeps equal-day records in input order and caps the list after sorting", () => {
  const input = [data[4],data[0],row(0,"chat",0),{day:"bad"}];
  const groups = timeline(input,"day",2);
  assert.deepEqual(groups,[[daysAgo(0,now),input.slice(1,3)]]);
  assert.equal(input[0],data[4]);
});
