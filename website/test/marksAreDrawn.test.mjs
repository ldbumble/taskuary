import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

// A STATE'S MARK IS A LINE ICON ON A SCREEN (StateGlyph.jsx; 2026-12-25): the tables keep an emoji - a phone's message can hold nothing else - and no
// screen prints it
const read = (p) => readFileSync(new URL(p, import.meta.url), "utf8");
const marks = [...new Set([...read("../../taskuary/lanes.json").matchAll(/"mark": "([^"]+)"/g), ...read("../src/HubView.jsx").matchAll(/\{ mark: "([^"]+)"/g)].map((m) => m[1]))].filter((m) => m !== "spinner");

test("every mark of the lanes, the states, the kinds and the hub has a line icon", () => {
  const drawn = read("../src/StateGlyph.jsx").replace(/\uFE0F/g, "");
  assert.ok(marks.length > 25, "the tables were read");
  assert.deepEqual(marks.filter((m) => !drawn.includes(`"${m.replace(/\uFE0F/g, "")}": `)), []);
});

// the owner, 2026-12-25: "update the hand back to what it was" - drawn as a filled icon it was dark, and its bottom was cut off at the box's edge
test("the hand on a logo's corner is the emoji itself; the flag there is filled", () => {
  const src = read("../src/StateGlyph.jsx"), filled = src.match(/const FILLED = \{(.*?)\};/)[1];
  assert.match(filled, /"🏁"/);
  assert.doesNotMatch(filled, /"👋"/);
  assert.match(src, /\(small \? FILLED : LINES\)\[m\]/);
});

test("no screen prints a mark as it is kept", () => {
  for (const f of ["StatusMark", "HubView", "AssistantView", "BoardView", "ui", "TodayMeetingsStrip", "QueuedStart", "ChatThread"])
    assert.doesNotMatch(read(`../src/${f}.jsx`), /<i[^>]*>\{(?:mark|badge|meta\.mark)\}|(?<!=)\{(?:k|v|value|meta|st|SECTION\[k\])\.(?:mark|icon)\} |`\$\{\w+(?:\.\w+)?\.mark\} |>[📅🎤⏳] /u, f);
});
