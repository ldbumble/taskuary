import test from "node:test";
import assert from "node:assert/strict";
import { aloneAs, arrange, asks, kindsIn, marks, meta, nothingYet, personHits, terms, kindOf, nothingMatches, totalOf, nameRank } from "../src/searchHits.js";

const hits = [
  { type: "email", id: "msg:1", title: "Your certificate expires" },
  { type: "task", id: "task:7", title: "Renew the certificate" },
  { type: "pr", id: "msg:2", title: "#12 fix the build" },
  { type: "source", id: "src:email:alex@northwind.example", title: "alex@northwind.example" },
  { type: "email", id: "msg:3", title: "Fw: Your certificate expires" },
];

test("hits are grouped by kind, tasks first, the server's order kept inside a group", () => {
  const { groups, flat } = arrange(hits);
  assert.deepEqual(groups.map((g) => g.group), ["Tasks", "Email", "Code", "Sources"]);
  assert.deepEqual(flat.map((h) => h.id), ["task:7", "msg:1", "msg:3", "msg:2", "src:email:alex@northwind.example"]);
});

test("a mixed list shows a few of each kind, and a group knows the kinds that show all of it", () => {
  const many = Array.from({ length: 9 }, (_, i) => ({ type: "email", id: `msg:${i}` }));
  assert.equal(arrange([...many, hits[1]], 6).flat.length, 7); assert.equal(arrange(many).flat.length, 9);
  assert.equal(arrange(Array.from({ length: 9 }, (_, i) => ({ type: "connector", id: `con:${i}` })), 6).flat.length, 3, "the app's own places take less room");
  assert.deepEqual(kindsIn("Code"), ["pr", "issue"]);
});

test("the page he is on breaks a tie, with more of its own; a better name elsewhere still leads", () => {
  const cards = Array.from({ length: 9 }, (_, i) => ({ type: "connector", id: `con:${i}` })), { groups } = arrange([{ type: "email", id: "msg:1" }, { type: "task", id: "task:7" }, ...cards], 6, [], ["Connections"]);
  assert.deepEqual(groups.map((g) => [g.group, g.hits.length]), [["Connections", 6], ["Tasks", 1], ["Email", 1]]);
  assert.deepEqual(arrange([{ type: "connector", id: "a", title: "Reads mail" }, { type: "page", id: "b", title: "Mail rules" }], 6, ["mail"], ["Connections"]).flat.map((h) => h.id), ["b", "a"]);
});

test("a name beats a mention, across the kinds and inside one; tasks and mail keep the order they came in", () => {
  const h = (type, title, id = title) => ({ type, title, id: `${type}:${id}`, ...(type === "email" ? { mid: 1 } : {}) });
  const got = arrange([h("task", "Close the books"), h("email", "Re: the bill"), h("setting", "Use skills"), h("setting", "AI that sorts your mail"), h("connector", "Mail for work")], 6, ["mail"]);
  assert.deepEqual(got.flat.map((x) => x.title), ["Mail for work", "AI that sorts your mail", "Use skills", "Close the books", "Re: the bill"]);
  assert.deepEqual([nameRank(h("setting", "Mail rules"), ["mail"]), nameRank(h("setting", "Email signature"), ["mail"]), nameRank(h("setting", "Rules for mail"), ["mail", "rul"]), nameRank(h("email", "Mail rules"), ["mail"])], [0, 2, 1, 1]);
  assert.deepEqual(arrange([h("task", "b invoice"), h("task", "Invoice a")], 6, ["invoice"]).flat.map((x) => x.title), ["b invoice", "Invoice a"]);
});

test("a title below the group limit does not outrank a visible title match", () => {
  const tasks = Array.from({ length: 6 }, (_, i) => ({ type: "task", id: `task:${i}`, title: `Open request ${i}` }));
  const hidden = { type: "task", id: "task:6", title: "Mail cleanup" };
  const setting = { type: "setting", id: "setting:1", title: "Mail rules" };
  const hits = [...tasks, hidden, setting];
  const mixed = arrange(hits, 6, ["mail"]);
  assert.deepEqual(mixed.flat, [setting, ...tasks]);
  assert.deepEqual(arrange(hits, 0, ["mail"]).flat, hits);
});

test("a match is marked from the start of a word, as the index matched it", () => {
  const w = terms("cert exp");
  assert.deepEqual(marks("Your certificate expires; concert", w).filter((p) => p.hit).map((p) => p.t), ["cert", "exp"]);
  assert.deepEqual(marks("nothing here", w), [{ t: "nothing here", hit: false }]);
});

test("a kind the page does not know still gets a pill", () => {
  assert.equal(kindOf({ type: "whatever" }).label, "Item");
});

// the 2026-10-19 UI walk (G9): the footer said "15 of 15" over a list cut at eight tasks
test("the count is the server's whole count, past the cap, and '+' where the mail index stopped counting", () => {
  const res = { q: "certificate", hits, totals: { task: 23, email: 2, pr: 1, source: 1 }, capped: false };
  assert.deepEqual(totalOf(res), { n: 27, more: false });
  assert.deepEqual(totalOf(res, "Tasks"), { n: 23, more: false });
  assert.deepEqual(totalOf({ ...res, capped: true }, "Email"), { n: 2, more: true });
  assert.deepEqual(totalOf({ ...res, capped: true }, "Tasks"), { n: 23, more: false });       // the task count is exact
  assert.deepEqual(totalOf({ q: "x", hits }), { n: 5, more: false });                          // an older server: what came back
});

test("a status is asked for by name, and is no word to mark", () => {
  assert.deepEqual(terms("invoice status:open"), ["invoice"]);
  assert.ok(asks("status:done")); assert.ok(!asks("status:")); assert.ok(!asks(" a "));
  assert.deepEqual(terms('is:email from:"Erin Blake" budget'), ["budget"]);
  assert.ok(asks("is:open")); assert.ok(!asks("from:")); assert.ok(!asks('from:"'));
});

test("settings and connections are kinds of their own", () => {
  assert.deepEqual(arrange([{ type: "setting", id: "set:a" }, { type: "connector", id: "con:gmail" }]).groups.map((g) => g.group), ["Connections", "Settings"]);
});

test("a person opened with nothing on record is said to have nothing yet - never a list of only them to press again", () => {
  const lena = { type: "person", id: "person:lortiz@dynamo.example", title: "Lena Ortiz", to: "lortiz@dynamo.example" };
  assert.equal(aloneAs({ q: "lortiz@dynamo.example", hits: [lena] }), "Lena Ortiz");
  assert.match(nothingYet("Lena Ortiz"), /^Nothing from or about Lena Ortiz yet/);
  // anything else on the address, the list speaks for itself; a name typed (no address yet) is the people list, not a person opened
  assert.equal(aloneAs({ q: "lortiz@dynamo.example", hits: [lena, { type: "email", id: "msg:9", title: "Freight quote" }] }), "");
  assert.equal(aloneAs({ q: "lena", hits: [lena] }), "");
  assert.equal(aloneAs({ q: "lortiz@dynamo.example", hits: [] }), "");
});

test("a page named exactly what was typed stands over everything that only starts with it", () => {
  const got = arrange([{ type: "task", id: "task:1", title: "Memory use on the server" }, { type: "hub", id: "hub:2", title: "Memory notes" }, { type: "page", id: "page:m", title: "Memory" }], 6, ["memory"]);
  assert.equal(got.flat[0].id, "page:m");
});
