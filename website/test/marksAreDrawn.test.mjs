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

test("no screen prints a mark as it is kept", () => {
  for (const f of ["StatusMark", "HubView", "AssistantView", "BoardView", "ui", "TodayMeetingsStrip", "QueuedStart", "ChatThread"])
    assert.doesNotMatch(read(`../src/${f}.jsx`), /<i[^>]*>\{(?:mark|badge|meta\.mark)\}|(?<!=)\{(?:k|v|value|meta|st|SECTION\[k\])\.(?:mark|icon)\} |`\$\{\w+(?:\.\w+)?\.mark\} |>[📅🎤⏳] /u, f);
});

test("the hand and the flag are the app's own, whole at the size they are drawn, and light enough to be a colour", () => {   // "cut off a little bit ... too dark" (2026-12-25)
  const glyph = read("../src/StateGlyph.jsx"), css = read("../src/statusMark.css");
  const nums = (name) => glyph.match(new RegExp(`${name} = "([^"]+)"`))[1];
  for (const [line, wide] of [["FINGERS", 2], ["POLE", 1.5]])   // absolute points only: every end of a line, with half its width, stays inside the fourteen
    for (const [, x, y] of nums(line).matchAll(/M([\d.]+) ([\d.]+)/g)) for (const v of [+x, +y]) assert.ok(v - wide / 2 >= 0 && v + wide / 2 <= 14, `${line} ${v}`);
  assert.doesNotMatch(glyph, /BackHand|icons-material\/(?:Outlined)?Flag/, "the icon set's hand fills its box to the edge");
  assert.match(glyph, /overflow: "visible"/);
  const badge = css.match(/\.tq-mark \.badge \{([^}]*)\}/)[1];
  assert.doesNotMatch(badge, /background|border-radius|box-shadow/, "no disc bites a hole in the logo");
  const lum = (hex) => hex.match(/../g).map((s) => parseInt(s, 16) / 255).map((n) => (n <= .04045 ? n / 12.92 : ((n + .055) / 1.055) ** 2.4)).reduce((a, c, i) => a + c * [.2126, .7152, .0722][i], 0);
  for (const hex of [badge.match(/#(\w{6})/)[1], css.match(/\.badge\.wave \{ color: [^#]*#(\w{6})/)[1]]) {
    const on = 1.05 / (lum(hex) + .05);
    assert.ok(on >= 3 && on < 5, `#${hex} reads on white (${on.toFixed(1)}:1) and is not another dark mark`);
  }
});

test("a state's mark is one colour in its pill and in its chip, a step lighter than its word", () => {
  const roles = [...read("../src/theme.jsx").matchAll(/\n  (\w+):\s+\{ solid: "[^"]+", ink: "([^"]+)", mark: "([^"]+)"/g)], css = read("../src/statusMark.css");
  assert.equal(roles.length, 8);
  for (const [, role, ink, mark] of roles) {
    assert.equal(ink.split(",")[0], mark.split(",")[0], `${role}: the same colour at night`);
    if (role !== "passed") assert.ok(css.includes(`.role-${role} .mark { color: ${mark}; }`) || css.includes(`.role-${role} .mark, .tq-status-pill.role-none .mark { color: ${mark}; }`), role);
  }
  const chip = read("../src/ui.jsx").split("export const StateChip")[1].split("export const")[0];
  assert.match(chip, /"& \.MuiChip-icon": \{ color: st\.c\.mark \|\| "inherit", fontSize: 13,/, "the library's 18px fills a chip of 19");
  const hand = css.match(/\.mark \[data-tq-drawn="hand"\] \{ color: ([^;]+);/)[1];
  assert.ok(chip.includes(`[data-tq-drawn="hand"]': { color: "${hand}" }`), "the hand is one amber in both");
});
