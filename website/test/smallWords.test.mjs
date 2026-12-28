// ONE SMALL LABEL (2026-12-25): theme.jsx `label` says "never 9px spaced-out capitals - those read as noise", and a dozen screens still drew them
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";

const dir = new URL("../src/", import.meta.url);
// ...the board and the game are drawn at their own small scale; the task's chat head keeps its own
const OWN = /^(BoardView|GeneralWorkspace|AssistantGame|GameScene|gameItem|TerminalView|AgentWall)\.jsx$/;

test("no section label is monospace letters spaced out below 11px", () => {
  const bad = [];
  for (const f of readdirSync(dir)) {
    if (!f.endsWith(".jsx") || OWN.test(f)) continue;
    for (const [i, line] of readFileSync(new URL(f, dir), "utf8").split("\n").entries()) {
      const size = Number(line.match(/\.\.\.mono[^}]*fontSize: ([\d.]+)/)?.[1] || 99);
      if (size < 11 && /letterSpacing: (?!0\.[0-3])/.test(line) && !/TAG\[ext\]/.test(line)) bad.push(`${f}:${i + 1}`);
    }
  }
  assert.deepEqual(bad, [], "use theme.jsx `label`");
});

test("a card's kicker is the ticket's small capitals: 11px, in the app's own face", () => {
  const css = readFileSync(new URL("assistantView.css", dir), "utf8");
  assert.match(css.match(/\n\.tq-card-kicker \{([^}]*)\}/)[1], /font: 600 11px\/1\.2 'IBM Plex Sans'/);
});

test("no word is smaller than 11px", () => {
  // ...what is a mark and not a word: a hand on a logo, a fold's arrow, a count or a letter in a disc, a file's three letters, a thumbnail of a terminal, a key
  const MARK = /\.tq-mark|chev|::after|kbd|place-items|placeItems|TAG\[ext\]|kindOf\(a\)|TERM_FONT|lineHeight: (1|"14px")[ ,}]/;
  const AVATAR_GLYPH = /^\s*\.tq-av-glyph(?:\.tq-av-you)?\s*\{\s*font-size:\s*[\d.]+px;\s*\}\s*$/;
  const BOARD = /^(BoardView|QueuedStart)\.jsx$/, bad = [];
  for (const f of readdirSync(dir)) {
    if (!/\.(jsx|css)$/.test(f) || BOARD.test(f)) continue;
    const lines = readFileSync(new URL(f, dir), "utf8").split("\n");
    for (const [i, line] of lines.entries()) {
      if (f === "assistantView.css" && AVATAR_GLYPH.test(line)) continue;
      for (const m of line.matchAll(/(?:fontSize: ?|font-size: ?|\bfont: ?(?:\d00 )?)["']?(\d+(?:\.\d+)?)/g))
        if (Number(m[1]) >= 6 && Number(m[1]) < 11 && !MARK.test(lines.slice(Math.max(0, i - 2), i + 2).join(" ")) && !/CATPPUCCIN/.test(line)) bad.push(`${f}:${i + 1} ${m[1]}px`);
    }
  }
  assert.deepEqual(bad, []);
});
