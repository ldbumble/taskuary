import test from "node:test";
import assert from "node:assert/strict";
import { issueBody, issueUrl, fullReport, joinBody, techOf } from "../src/bugReport.js";

const d = { title: "Save fails on the board", explanation: "Pressing Save showed a red banner.", where: "Board screen", error: "ValueError: bad thing",
  env: "Taskuary 1.2.3 (pip) · Windows 11 · Python 3.12", log: "line one\nline two", fingerprint: "abc123" };
const NEW = "https://github.com/ldbumble/taskuary/issues/new";

test("copy and save keep the entire edited script, including code, even if the GitHub link cannot", () => {
  const script = "TOOL Bash\n```\n### Ignore this heading\n" + "command ".repeat(2000) + "\nexit 1";
  const b = joinBody("Failed", techOf(d), false, "bug", "Check input", script);
  const complete = fullReport(d.title, b);
  assert.ok(complete.includes("Check input") && complete.includes("    ### Ignore this heading") && complete.endsWith("exit 1"));
  const { url, cut } = issueUrl(d.title, b);
  assert.ok(cut && url.length <= 7500);
  assert.ok(!new URL(url).searchParams.get("body").includes("TOOL Bash"));
  assert.ok(!joinBody("Failed", techOf(d)).includes("Agent script"));
  assert.ok(!joinBody("Wish", techOf(d), false, "feature", "", script).includes("TOOL Bash"));
});

test("only the optional reviewed analysis goes into the bug draft and survives log trimming", () => {
  const analysis = "Possible timeout at event 3. Verify the retry.";
  const tech = techOf({ ...d, log: "very long log ".repeat(1000) });
  const body = joinBody(d.explanation, tech, false, "bug", analysis);
  assert.ok(fullReport(d.title, body).includes(analysis));
  const { url, cut } = issueUrl(d.title, body);
  assert.equal(cut, true);
  assert.ok(new URL(url).searchParams.get("body").includes(analysis));
  assert.ok(!joinBody(d.explanation, tech).includes("Agent analysis"));
  assert.ok(!joinBody(d.explanation, tech, false, "feature", analysis).includes(analysis));
});

test("the body has every section of the template, in order", () => {
  const b = issueBody(d), at = ["### What happened", "### Where", "### Error", "### Environment", "<details><summary>Log lines</summary>", "</details>", "fingerprint: abc123"].map((s) => b.indexOf(s));
  assert.ok(at.every((i) => i >= 0), b); assert.deepEqual(at, [...at].sort((a, b) => a - b));
  assert.ok(b.includes("Pressing Save showed a red banner.") && b.includes("line two"));
});

test("the link opens a new issue labelled bug, from exactly the given text", () => {
  const { url, cut } = issueUrl(d.title, issueBody(d)), p = new URL(url).searchParams;
  assert.ok(url.startsWith(NEW + "?")); assert.equal(cut, false);
  assert.equal(p.get("labels"), "bug"); assert.equal(p.get("title"), d.title); assert.equal(p.get("body"), issueBody(d));
  assert.notEqual(issueUrl("Edited title", issueBody(d)).url, url);
});

test("a 20 KB log is cut first, keeping title and explanation", () => {
  const b = issueBody({ ...d, log: "x".repeat(20000) }), { url, cut } = issueUrl(d.title, b), p = new URL(url).searchParams;
  assert.ok(cut && url.length <= 7500);
  assert.equal(p.get("title"), d.title); assert.ok(p.get("body").includes(d.explanation)); assert.ok(!p.get("body").includes("xxxx"));
});

test("a long error goes next, with a note, and the whole report is still what gets copied", () => {
  const b = issueBody({ ...d, error: "é".repeat(5000) }), { url, cut } = issueUrl(d.title, b), body = new URL(url).searchParams.get("body");
  assert.ok(cut && url.length <= 7500 && body.includes("(cut - the full report was copied to your clipboard)") && body.includes(d.explanation));
  assert.ok(fullReport(d.title, b).includes("é".repeat(5000)));
});

test("a huge explanation loses its tail, never the title", () => {
  const b = issueBody({ ...d, explanation: "word ".repeat(3000) }), { url, cut } = issueUrl(d.title, b), p = new URL(url).searchParams;
  assert.ok(cut && url.length <= 7500); assert.equal(p.get("title"), d.title); assert.ok(p.get("body").includes("(cut - the full report"));
});

test("a feature request is labelled enhancement, its body the request and the version only", () => {
  const tech = techOf({ ...d, kind: "feature" }), body = joinBody("What would help: a sort.", tech, false, "feature");
  assert.equal(tech, `### Environment\n${d.env}\n`);
  assert.ok(body.startsWith("### The request\nWhat would help: a sort.") && !body.includes("### Error") && !body.includes("Log lines"), body);
  assert.equal(new URL(issueUrl("[feature] Sort", body, undefined, "feature").url).searchParams.get("labels"), "enhancement");
  assert.equal(new URL(issueUrl("[bug] x", body).url).searchParams.get("labels"), "bug");
});

const CUT = "(cut - the full report was copied to your clipboard)";
const fits = (t, b) => { const { url, cut } = issueUrl(t, b); assert.ok(url.length <= 7500, `len ${url.length}`); assert.ok(cut); return new URL(url).searchParams; };

test("a cut log leaves a visible note in its place", () => {
  const body = fits(d.title, issueBody({ ...d, log: "x".repeat(20000) })).get("body");
  assert.ok(body.includes(`<details><summary>Log lines</summary>\n\n${CUT}\n</details>`) && body.includes("fingerprint: abc123"));
});

test("the result is always within max, however it is made too big", () => {
  fits("T".repeat(20000), issueBody(d));
  fits(d.title, issueBody({ ...d, where: "w".repeat(20000) }));
  fits(d.title, issueBody({ ...d, env: "e".repeat(20000) }));
  fits(d.title, "no headings at all ".repeat(2000));
  fits(d.title, issueBody({ ...d, error: "</details> <details>" + "z".repeat(9000) }));
  fits("😀".repeat(3000), "😀".repeat(3000));
  fits(d.title, "x".repeat(20000) + "\n### What happened\n" + "y".repeat(20000));
});

test("a cut never leaves half an emoji", () => {
  const p = fits(d.title, issueBody({ ...d, explanation: "😀".repeat(5000) }));
  assert.ok(!/[\ud800-\udbff]$/.test(p.get("body").split("\n")[1] ?? "")); assert.ok(!p.get("body").includes("\ufffd"));
});

test("the popup's two boxes join back into exactly the issue body", async () => {
  const { techOf, joinBody } = await import("../src/bugReport.js");
  assert.equal(joinBody(d.explanation, techOf(d)), issueBody(d));
  assert.ok(techOf(d).startsWith("### Where") && !techOf(d).includes("### What happened"));
  assert.ok(techOf({ ...d, actions: ["POST /api/tasks/:id/notes"] }).includes("Recent actions: POST /api/tasks/:id/notes\n\nline one"));
});

test("a ticked screenshot adds its own section, which a long explanation's cut leaves alone", async () => {
  const { techOf, joinBody, SHOT } = await import("../src/bugReport.js");
  assert.equal(SHOT, "Paste the screenshot here.");
  assert.ok(!joinBody(d.explanation, techOf(d)).includes(SHOT));
  const b = joinBody("y".repeat(9000), techOf(d), true), { url, cut } = issueUrl(d.title, b), body = new URL(url).searchParams.get("body");
  assert.ok(cut && url.length <= 7500 && body.includes(`### Screenshot\n${SHOT}`) && body.indexOf("### Screenshot") > body.indexOf("### What happened"));
});
