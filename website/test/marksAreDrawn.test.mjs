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

// every point a path goes through or bends towards, so a box round them holds the whole line
const points = (d) => {
  const at = [], n = d.match(/[a-zA-Z]|-?(?:\d+\.\d+|\.\d+|\d+)/g); let x = 0, y = 0, c = "", i = 0;
  const num = () => Number(n[i++]), to = (nx, ny) => at.push([x = nx, y = ny]);
  while (i < n.length) {
    if (/[a-zA-Z]/.test(n[i])) c = n[i++];
    if (/z/i.test(c)) continue;
    const rel = c === c.toLowerCase(), ox = rel ? x : 0, oy = rel ? y : 0, k = c.toUpperCase();
    if (k === "H") to(ox + num(), y);
    else if (k === "V") to(x, oy + num());
    else if (k === "M" || k === "L") to(ox + num(), oy + num());
    else if (k === "C") { at.push([ox + num(), oy + num()], [ox + num(), oy + num()]); to(ox + num(), oy + num()); }
    else if (k === "S") { at.push([ox + num(), oy + num()]); to(ox + num(), oy + num()); }
    else if (k === "A") { i += 5; to(ox + num(), oy + num()); }          // a quarter turn, inside the box of its ends
    else assert.fail(`a path command this test cannot read: ${c}`);
  }
  return at;
};

test("the hand and the flag are the app's own, whole at the size they are drawn, and light enough to be a colour", () => {   // "cut off a little bit ... too dark" (2026-12-25)
  const glyph = read("../src/StateGlyph.jsx"), badge = read("../src/statusMark.css").match(/\.tq-mark \.badge \{([^}]*)\}/)[1];
  assert.deepEqual(points("M1 2V4h3 1c1 1 2 2 3 3"), [[1, 2], [1, 4], [4, 4], [5, 4], [6, 5], [7, 6], [8, 7]]);
  const drawn = [...glyph.matchAll(/drawn\("(\w+)", "var\([^,]+, #(\w{6})\)", (\w+), ([\d.]+), (\w+), ([\d.]+)\)/g)];
  assert.deepEqual(drawn.map((m) => m[1]), ["hand", "flag"]);
  const lum = (hex) => hex.match(/../g).map((s) => parseInt(s, 16) / 255).map((n) => (n <= .04045 ? n / 12.92 : ((n + .055) / 1.055) ** 2.4)).reduce((a, c, i) => a + c * [.2126, .7152, .0722][i], 0);
  for (const [, name, hex, line, wide, fill, soft] of drawn) {
    for (const [path, w] of [[line, wide], [fill, soft]]) for (const [x, y] of points(glyph.match(new RegExp(`${path} = "([^"]+)"`))[1]))
      for (const v of [x, y]) assert.ok(v - w / 2 >= 0 && v + w / 2 <= 14, `${name}'s ${path} meets the edge at ${x} ${y}`);
    const on = 1.05 / (lum(hex) + .05);
    assert.ok(on >= 3 && on < 5, `${name}: #${hex} reads on white (${on.toFixed(1)}:1) and is not another dark mark`);
  }
  assert.doesNotMatch(glyph, /BackHand|icons-material\/(?:Outlined)?Flag/, "the icon set's hand fills its box to the edge");
  assert.match(glyph, /overflow: "visible"/);
  assert.doesNotMatch(badge, /background|border-radius|box-shadow/, "no disc bites a hole in the logo");
});

test("a mark's colour is said once: the hand's and the flag's in their drawing, a state's in ROLES, a step lighter than its word", () => {
  const roles = [...read("../src/theme.jsx").matchAll(/\n  (\w+):\s+\{ solid: "[^"]+", ink: "([^"]+)", mark: "([^"]+)"/g)], css = read("../src/statusMark.css"), ui = read("../src/ui.jsx");
  assert.equal(roles.length, 8);
  for (const [, role, ink, mark] of roles) assert.equal(ink.split(",")[0], mark.split(",")[0], `${role}: the same colour at night`);
  assert.match(read("../src/StatusMark.jsx"), /className="mark" aria-hidden="true" style=\{\{ color: \(ROLES\[status\.role\] \|\| ROLES\.muted\)\.mark \}\}/);
  const chip = ui.split("export const StateChip")[1].split("export const")[0];
  assert.match(chip, /"& \.MuiChip-icon": \{ color: st\.c\.mark \|\| "inherit", fontSize: 13,/, "the library's 18px fills a chip of 19");
  for (const [name, text] of [["statusMark.css", css.replace(/\/\*[\s\S]*?\*\//g, "")], ["the chip", chip]]) assert.doesNotMatch(text, /data-tq-drawn|\.mark \{ color|\.badge[^{]*\{[^}]*[; ]color:/, `${name} colours no mark of its own`);
});
