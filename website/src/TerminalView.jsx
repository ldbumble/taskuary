// Real terminals in the app: xterm.js over a websocket over a pty. A session belongs to the
// task it is working, and it is shown where that task is worked: the task page, and - for a
// "Get AI to set it up" session - the connector card whose guide it is following (still a task
// on the Board). No terminal tab, no dock at the bottom of the screen. The pty lives
// server-side, so leaving the page (or reloading) never kills it - coming back re-attaches.
import React, { useEffect, useMemo, useRef, useState } from "react";
import { flushSync } from "react-dom";
import { Box, CircularProgress, IconButton, Tooltip, Typography } from "@mui/material";
import { Terminal } from "@xterm/xterm";
import { FitAddon } from "@xterm/addon-fit";
import { WebLinksAddon } from "@xterm/addon-web-links";
import { Unicode11Addon } from "@xterm/addon-unicode11";
import "@xterm/xterm/css/xterm.css";
import OpenInFullIcon from "@mui/icons-material/OpenInFull";
import CloseFullscreenIcon from "@mui/icons-material/CloseFullscreen";
import { FULL_SX, useFullScreen } from "./fullScreen.js";
import { BORDER, CATPPUCCIN, FAINT, XTERM_THEME, mono } from "./theme.jsx";
import { MicButton } from "./ui.jsx";
import { adoptPtyGeometry, canRevealTerminal, changedTerminalSize, holdTerminalHeight, safeTerminalRows, usableTerminalBox } from "./terminalSizing.js";
import { wirePaste } from "./terminalInput.js";
import { terminalOutputBatcher } from "./terminalOutput.js";
import { createPool, paneCap } from "./terminalPool.js";
import api from "./api.js";
import BrowserPane, { LastView } from "./BrowserPane.jsx";
import { paneLayout, paneShare, ratioFromPointer, rememberRatio, savedRatio, shortUrl, showsBrowser, isBlankPage,
  viewOnScreen, CHIP_BELOW, PAGE_SHOW, LINK_OPENING, openingLeft, paneRead, chatShare, paneFolds } from "./browserSplit.js";

// Programming fonts first: agent TUIs draw boxes and progress bars out of block glyphs,
// which only line up in a font with real box-drawing coverage.
const TERM_FONT = "'Cascadia Mono', 'JetBrains Mono', 'Fira Code', Consolas, 'Courier New', monospace";

// The palettes people actually run their terminals in. A CLI like codex has no theme command
// of its own - it paints with the TERMINAL's colors - so this picker is how you restyle it
// (claude additionally themes itself; see ThemeHint). Choice sticks per browser.
// WHITE FIRST (the owner, 2026-10-07): a pane is white with dark text unless you pick otherwise. The light
// palettes come first; every dark one is still a pick away.
const THEMES = {
  "GitHub Light": { background: "#ffffff", foreground: "#1f2328", cursor: "#1f2328", selectionBackground: "#cce5ff",
    black: "#24292f", red: "#cf222e", green: "#116329", yellow: "#4d2d00", blue: "#0969da",
    magenta: "#8250df", cyan: "#1b7c83", white: "#6e7781", brightBlack: "#57606a", brightRed: "#a40e26",
    brightGreen: "#1a7f37", brightYellow: "#633c01", brightBlue: "#218bff", brightMagenta: "#a475f9",
    brightCyan: "#3192aa", brightWhite: "#8c959f" },
  "Catppuccin Latte": { background: "#eff1f5", foreground: "#4c4f69", cursor: "#dc8a78", selectionBackground: "#acb0be",
    black: "#5c5f77", red: "#d20f39", green: "#40a02b", yellow: "#df8e1d", blue: "#1e66f5",
    magenta: "#ea76cb", cyan: "#179299", white: "#acb0be", brightBlack: "#6c6f85", brightRed: "#d20f39",
    brightGreen: "#40a02b", brightYellow: "#df8e1d", brightBlue: "#1e66f5", brightMagenta: "#ea76cb",
    brightCyan: "#179299", brightWhite: "#bcc0cc" },
  "Solarized Light": { background: "#fdf6e3", foreground: "#657b83", cursor: "#586e75", selectionBackground: "#eee8d5",
    black: "#073642", red: "#dc322f", green: "#859900", yellow: "#b58900", blue: "#268bd2",
    magenta: "#d33682", cyan: "#2aa198", white: "#eee8d5", brightBlack: "#002b36", brightRed: "#cb4b16",
    brightGreen: "#586e75", brightYellow: "#657b83", brightBlue: "#839496", brightMagenta: "#6c71c4",
    brightCyan: "#93a1a1", brightWhite: "#fdf6e3" },
  "One Light": { background: "#fafafa", foreground: "#383a42", cursor: "#526fff", selectionBackground: "#e5e5e6",
    black: "#383a42", red: "#e45649", green: "#50a14f", yellow: "#c18401", blue: "#4078f2",
    magenta: "#a626a4", cyan: "#0184bc", white: "#a0a1a7", brightBlack: "#4f525e", brightRed: "#e06c75",
    brightGreen: "#98c379", brightYellow: "#e5c07b", brightBlue: "#61afef", brightMagenta: "#c678dd",
    brightCyan: "#56b6c2", brightWhite: "#ffffff" },
  "Catppuccin Mocha": XTERM_THEME,
  Dracula: { background: "#282a36", foreground: "#f8f8f2", cursor: "#f8f8f2", selectionBackground: "#44475a",
    black: "#21222c", red: "#ff5555", green: "#50fa7b", yellow: "#f1fa8c", blue: "#bd93f9",
    magenta: "#ff79c6", cyan: "#8be9fd", white: "#f8f8f2", brightBlack: "#6272a4", brightRed: "#ff6e6e",
    brightGreen: "#69ff94", brightYellow: "#ffffa5", brightBlue: "#d6acff", brightMagenta: "#ff92df",
    brightCyan: "#a4ffff", brightWhite: "#ffffff" },
  "Tokyo Night": { background: "#1a1b26", foreground: "#c0caf5", cursor: "#c0caf5", selectionBackground: "#33467c",
    black: "#15161e", red: "#f7768e", green: "#9ece6a", yellow: "#e0af68", blue: "#7aa2f7",
    magenta: "#bb9af7", cyan: "#7dcfff", white: "#a9b1d6", brightBlack: "#414868", brightRed: "#f7768e",
    brightGreen: "#9ece6a", brightYellow: "#e0af68", brightBlue: "#7aa2f7", brightMagenta: "#bb9af7",
    brightCyan: "#7dcfff", brightWhite: "#c0caf5" },
  "Gruvbox Dark": { background: "#282828", foreground: "#ebdbb2", cursor: "#ebdbb2", selectionBackground: "#504945",
    black: "#282828", red: "#cc241d", green: "#98971a", yellow: "#d79921", blue: "#458588",
    magenta: "#b16286", cyan: "#689d6a", white: "#a89984", brightBlack: "#928374", brightRed: "#fb4934",
    brightGreen: "#b8bb26", brightYellow: "#fabd2f", brightBlue: "#83a598", brightMagenta: "#d3869b",
    brightCyan: "#8ec07c", brightWhite: "#ebdbb2" },
  "One Dark": { background: "#282c34", foreground: "#abb2bf", cursor: "#abb2bf", selectionBackground: "#3e4451",
    black: "#282c34", red: "#e06c75", green: "#98c379", yellow: "#e5c07b", blue: "#61afef",
    magenta: "#c678dd", cyan: "#56b6c2", white: "#abb2bf", brightBlack: "#5c6370", brightRed: "#e06c75",
    brightGreen: "#98c379", brightYellow: "#d19a66", brightBlue: "#61afef", brightMagenta: "#c678dd",
    brightCyan: "#56b6c2", brightWhite: "#ffffff" },
};
const LIGHT = new Set(["GitHub Light", "Catppuccin Latte", "Solarized Light", "One Light"]);
export const DEFAULT_THEME = "GitHub Light";
export const isLightTheme = (n) => LIGHT.has(n);
let toldServer = null;                                   // the light/dark this page last told the server (pane_theme)
const savedTheme = () => {
  try { const n = localStorage.getItem("tq-term-theme"); return THEMES[n] ? n : DEFAULT_THEME; }
  catch { return DEFAULT_THEME; }
};

// How much of the run fits on screen. A coding CLI writes far more than it asks, so the
// useful size here is smaller than a font you would READ prose at - most of these lines are
// scanned, not read, and every point of size costs you rows of context. 7 and 8 exist for
// exactly that: at 7px a 700px pane holds ~90 rows instead of ~50, which is the difference
// between watching a diff go past and reading it.
const SIZES = [7, 8, 9, 10, 11, 12, 12.5, 14];
const DEFAULT_SIZE = 10;
// Changing DEFAULT_SIZE moves nobody who has already used the app: their old choice is in
// localStorage and wins forever. Bumping this rev re-defaults every browser ONCE, then their
// next A-/A+ sticks as usual - the only way a new default reaches people who are already here.
const SIZE_REV = "2";
const savedSize = () => {
  try {
    if (localStorage.getItem("tq-term-size-rev") !== SIZE_REV) {
      localStorage.setItem("tq-term-size-rev", SIZE_REV);
      localStorage.setItem("tq-term-size", String(DEFAULT_SIZE));
      return DEFAULT_SIZE;
    }
    const n = parseFloat(localStorage.getItem("tq-term-size"));
    return SIZES.includes(n) ? n : DEFAULT_SIZE;
  } catch { return DEFAULT_SIZE; }          // private mode: the default every time, which is fine
};
// Leading has to come down WITH the size or the gain is thrown away: 1.15 line-height on 7px
// text spends a fifth of the pane on whitespace between lines nobody is reading closely.
// ...but never under the glyphs' own height: at 1.0-1.08 every row's tops were cut off - the sign-in URL and "Successfully logged
// in" read as torn text (the owner, 2026-10-15: "terminal is broken display")
export const leading = (n) => (n <= 8 ? 1.12 : 1.2);

const wsUrl = (sid) => {
  const t = localStorage.getItem("taskuary_token");
  return `${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/api/terminals/${sid}/ws${t ? `?token=${encodeURIComponent(t)}` : ""}`;
};

// Panes put out of sight stay alive (terminalPool.js), up to the "Agents at once" setting - read once per page load.
const POOL = createPool((s) => s.dispose());
let poolCap = null;
const keptCap = () => {
  if (poolCap === null) {
    poolCap = 4;
    api.get("/api/settings").then(({ data }) => {
      poolCap = paneCap((data?.data || []).find((row) => row.Name === "auto_sessions")?.Value);
    }).catch(() => {});
  }
  return poolCap;
};

const makeTerm = (readOnly) => {
  const term = new Terminal({ fontSize: savedSize(), fontFamily: TERM_FONT, fontWeightBold: 600,
    theme: THEMES[savedTheme()], cursorBlink: !readOnly, cursorStyle: "bar", scrollback: 10000,
    disableStdin: readOnly, rightClickSelectsWord: false,      // a right-click pastes (wirePaste), on a Mac too
    allowProposedApi: true, drawBoldTextInBrightColors: false, letterSpacing: 0, lineHeight: leading(savedSize()) });
  const fit = new FitAddon();
  term.loadAddon(fit);
  term.loadAddon(new WebLinksAddon((_e, uri) => window.open(uri, "_blank", "noopener")));
  const uni = new Unicode11Addon();
  term.loadAddon(uni);
  term.unicode.activeVersion = "11";              // emoji + box glyphs measure correctly
  return { term, fit };
};

// One session's xterm and socket, apart from the pane showing it: attach() puts it in a box, detach() takes it out
// and it goes on taking output out of sight, so showing it again needs no replay. What the pane displays (connection
// word, curtain, prompt note) is kept here and handed to whichever pane attaches next.
function liveSession(sid, readOnly) {
  const el = document.createElement("div");
  el.style.cssText = "width:100%;height:100%";
  const { term, fit } = makeTerm(readOnly);
  el.tqTerm = term;                                  // where the viewport stands, for browser/terminal-split.test.mjs
  // No WebGL renderer here on purpose: it renders nothing at all on software-GL stacks
  // (WebView2 without a GPU, remote desktop, headless), and a blank terminal is a much
  // worse failure than a few dropped frames. The DOM renderer draws the same colors.
  let ui = null, opened = false, disposed = false;
  const s = { sid, term, alive: true, state: "connecting", restoring: true, prompt: { pending: false, cli: "agent" } };
  const show = {
    state: (v) => { s.state = typeof v === "function" ? v(s.state) : v; ui?.setState(s.state); },
    restoring: (v) => { s.restoring = v; ui?.setRestoring(v); },
    prompt: (v) => { s.prompt = v; ui?.setPromptState(v); },
  };
  // ONE PTY, ONE GEOMETRY (server: Term.geom_owner). Several panes can watch one session - the
  // task page, a Wall cell, the Feed preview - and each used to fit its own box and send that
  // size to the shared pty. Whoever spoke last won, and every other pane was then rendering a
  // child that wraps at a width its emulator does not have: absolute cursor moves land on the
  // wrong rows and the pane shows two frames at once (the owner, 2026-09-16, on the Wall).
  // A pane that does not own the geometry renders at the pty's size instead of its box - and so does a pane put away,
  // which hands the geometry back and follows every resize the server reports while it is out of sight.
  let ownsGeometry = true, ptySize = null;
  const fitSafely = () => {
    if (!ownsGeometry || !ui) {
      if (ptySize && (term.cols !== ptySize.cols || term.rows !== ptySize.rows)) {
        term.resize(ptySize.cols, ptySize.rows);
      }
      return;
    }
    fit.fit();
    const rows = safeTerminalRows(term.rows);
    if (rows !== term.rows) term.resize(term.cols, rows);
  };
  const ws = new WebSocket(wsUrl(sid));
  const send = (m) => ws.readyState === 1 && ws.send(JSON.stringify(m));
  s.send = send;
  // ResizeObserver may fire several times for one unchanged box (and every parent poll used
  // to render this component again). Sending the same rows/cols still makes a full-screen TUI
  // repaint; Codex visibly flashed even though no dimensions changed. Only real size changes
  // belong on the wire. Do not remember a size before the socket opens, or the initial resize
  // would be swallowed.
  let sentSize = "";
  const sendSize = () => {
    // A Timeline preview watches the same PTY as the task page. It must never resize that PTY
    // to its smaller card or make the real terminal redraw and reflow beneath the agent.
    // ...and nothing before the server has said the pty's size: a pane shorter than it keeps its rows (holdForPty)
    if (readOnly || !ownsGeometry || !ui || ws.readyState !== 1 || !geomSeen) return;
    const sizeNow = changedTerminalSize(sentSize, term.rows, term.cols);
    if (!sizeNow) return;
    sentSize = sizeNow;
    hold(); send({ type: "resize", rows: term.rows, cols: term.cols });   // the child reprints for it: keep the frame (hold)
  };
  // the first size goes out once the server has said the pty's (the first geom frame, below): a pane shorter than the pty
  // at its width keeps the pty's rows instead of shrinking it (holdForPty)
  // ...and that first resize still gets the barrier's `ready`: a pane not owning the pty asks at the pty's own size, so its
  // curtain lifts without the four-second fallback
  let geomSeen = false;
  ws.onopen = () => { show.state("live"); };
  // Every xterm write is asynchronous. The replay can finish while live redraw frames are still
  // queued behind it, so one replayPending boolean was not enough: the curtain lifted between
  // those writes and exposed Codex repainting from top to bottom. Count ALL queued writes and
  // reveal only after the server's redraw barrier and xterm's final write callback both land.
  // The reveal happens ONCE per replay. Every write's completion used to call maybeLift(), and
  // once the curtain was up the condition stayed true - so every live frame Codex painted ran
  // lift() again: scrollToBottom + focus(), several times a second. That stole the keyboard from
  // every other input on the page (the queue bar, the New task dialog - the Tasks tab stays
  // mounted behind the others) and made the pane jump: "it just flickers, can't type in it".
  // Every xterm write completes asynchronously, and the pane can be unmounted in between (a
  // phone leaving the task page, a Wall cell closing). term.dispose() drops the renderer, and the
  // write's own callback then called scrollToBottom on a terminal with none - "Cannot read
  // properties of undefined (reading 'dimensions')" on every such exit (2026-09-18).
  let bail = null, revealFrame = null, pendingWrites = 0, readySeen = false, lifted = false;
  const lift = () => {
    if (disposed) return;
    clearTimeout(bail); cancelAnimationFrame(revealFrame);
    revealFrame = null; lifted = true;
    term.scrollToBottom(); show.restoring(false); if (!readOnly && ui?.autoFocus) term.focus();
  };
  const maybeLift = () => {
    if (canRevealTerminal(readySeen, pendingWrites, lifted) && !revealFrame) revealFrame = requestAnimationFrame(lift);
  };
  // A RESIZE IS NOT A REPLAY (the owner, 2026-11-03: "when you are using codex when it splits pane it scrolls from the top. stop that").
  // Codex and Claude Code clear the screen and print their whole history again on every pty resize, a few lines a frame, so a pane
  // narrowed by the page splitting watched the session scroll from its first line to its bottom. While the child answers a resize of
  // ours the pane shows the frame it had - a still copy of its rows laid over them - and lets go on the server's redraw barrier (ready)
  // once xterm has drawn it all, back where the owner was: the bottom, or as far up from it as they had scrolled.
  let still = null;
  const unhold = () => {
    if (!still) return;
    const { frame, cap, fromBottom } = still; still = null;
    clearTimeout(cap);
    if (disposed) { frame.remove(); return; }
    const b = term.buffer.active;
    if (fromBottom > 0) term.scrollToLine(Math.max(0, b.baseY - fromBottom)); else term.scrollToBottom();
    gauge();
    // ...and the copy goes once xterm has painted the rows where they now stand: removed at once, an owner reading higher up saw one
    // frame of the history's top, where the reprint had left the viewport
    requestAnimationFrame(() => requestAnimationFrame(() => frame.remove()));
  };
  const hold = () => {
    if (disposed || readOnly || !lifted || !ui) return;      // a curtained pane is already covered
    if (still) { still.ready = false; return; }             // a second resize in one gesture: the first frame stays up
    const rows = el.querySelector(".xterm-rows");
    if (!rows) return;
    const frame = rows.cloneNode(true);
    frame.setAttribute("data-tq-held-frame", "");
    Object.assign(frame.style, { position: "absolute", top: "0", left: "0", right: "0", bottom: "0", zIndex: "5", pointerEvents: "none",
      backgroundColor: term.options.theme?.background || "#000" });
    rows.parentElement.appendChild(frame);
    const b = term.buffer.active;
    // an older server sends no ready for a later resize: the frame never outstays a long reprint by more than this
    still = { frame, ready: false, fromBottom: b.baseY - b.viewportY, cap: setTimeout(unhold, 3000) };
    el.style.setProperty("--sbar", "0");                    // the slider would race from top to bottom under the still frame
  };
  // ...two frames after the last write lands: xterm paints on its own animation frame, so the rows under the copy are the new ones
  const maybeUnhold = () => {
    if (still?.ready && pendingWrites === 0) requestAnimationFrame(() => requestAnimationFrame(() => { if (still?.ready && pendingWrites === 0) unhold(); }));
  };
  const write = (data) => {
    if (revealFrame) { cancelAnimationFrame(revealFrame); revealFrame = null; }
    pendingWrites += 1;
    // behind the curtain the viewport follows the replay; once live, xterm's own follow-output
    // rule applies, so scrolling up to read while the agent works is not yanked back down
    term.write(data, () => { if (disposed) return; pendingWrites -= 1; if (!lifted) term.scrollToBottom(); maybeLift(); maybeUnhold(); });
  };
  // Codex repaints its full TUI for each key, spread over several websocket frames. Writing
  // every fragment into xterm separately makes rendering fall behind input while the agent is
  // active. One ordered write per browser paint keeps the live screen current without dropping
  // bytes. A ready/exit frame flushes synchronously so the reveal barrier remains exact.
  const output = terminalOutputBatcher(({ data, replay }) => {
    if (replay) { show.restoring(true); lifted = false; }
    write(data);
  });
  // Compatibility with an older server: this marks the barrier seen, but still NEVER uncovers
  // an unfinished replay. The old escape hatch called lift() directly at four seconds.
  bail = setTimeout(() => { readySeen = true; maybeLift(); }, 4000);
  // an agent that ends while its pane is put away has nothing left to switch back to: let it go at once
  const gone = () => { s.alive = false; if (!ui) { POOL.forget(sid, s); s.dispose(); } };
  let sawOutput = false;      // did this socket ever carry a screen? (see ws.onclose)
  ws.onmessage = (e) => {
    if (disposed) return;
    const m = JSON.parse(e.data);
    if (m.type === "out") {
      sawOutput = true;
      if (typeof m.promptPending === "boolean") {
        show.prompt({ pending: m.promptPending, cli: m.cli || "agent" });
      }
      output.push(m.data, m.replay);                    // a fresh replay curtains again when this batch writes
      // Read-only viewers deliberately send no resize, so the server has no redraw barrier to
      // answer with `ready`. The replay itself is their complete initial screen.
      if (readOnly && m.replay) { output.flush(); readySeen = true; maybeLift(); }
    }
    else if (m.type === "geom") {
      // Sent on attach, whenever a resize of ours was declined, and whenever the pty changes size. Taking ownership
      // back (the owning pane closed) means our box is authoritative again, so refit and say so.
      const was = ownsGeometry;
      ownsGeometry = m.owner !== false && !!ui;
      ptySize = { rows: m.rows, cols: m.cols };
      adoptPtyGeometry(term, m);                       // ConPTY grows top-anchored; xterm must too
      const first = !geomSeen; geomSeen = true;
      if (ownsGeometry && (first || !was)) holdForPty();   // gaining the pty, a shorter pane keeps its rows - first or regained
      // ...and the pty FREED (its owner was put away or closed) is taken by the pane that is on screen
      if (!ownsGeometry && m.free && !first && !readOnly && ui && onScreen()) { claim(); }
      fitSafely();
      if (!first && ownsGeometry && !was) { sentSize = ""; sendSize(); }
      else if (first) { sentSize = ""; if (ownsGeometry) sendSize(); else if (!readOnly) send({ type: "resize", rows: m.rows, cols: m.cols }); }
    }
    else if (m.type === "ready") { output.flush(); readySeen = true; maybeLift(); if (still) { still.ready = true; maybeUnhold(); } }
    else if (m.type === "exit") {
      output.flush(); show.state("exited"); readySeen = true;
      write("\r\n\x1b[90m— process exited —\x1b[0m\r\n"); ui?.onExit(); maybeLift(); gone();
    }
  };
  // A SESSION THAT IS ALREADY GONE SENDS NO `exit` FRAME. The socket just closes, so nothing was
  // ever written and the pane sat as a frozen black rectangle - while the page, never told, went
  // on saying "the agent is working" over a session that had ended (the owner, 2026-09-17: "it should
  // never be frozen black screen", on a task whose run had closed twenty minutes earlier).
  //
  // So say it on the screen, lift the curtain that is waiting for a replay that will never come,
  // and tell the page: onExit is what makes it re-read and fall back to the saved transcript.
  ws.onclose = () => {
    if (disposed) return;
    show.state((v) => (v === "exited" ? v : "closed"));
    if (!sawOutput) {
      output.flush();
      write(`\r\n\x1b[90m— this session is no longer running —\x1b[0m\r\n`);
    }
    readySeen = true; maybeLift();
    ui?.onExit(); gone();
  };
  const input = readOnly ? null : term.onData((d) => send({ type: "in", data: d }));
  let resizeTimer = null, ro = null;
  let wasHidden = false;
  // HIDDEN WHILE MOUNTED is put away too (the owner, 2026-10-15: "went to the board wall then came back to chat view then the
  // input box for claude is gone"). The Board and the Assistant stay mounted behind each other, display:none - so the Wall's
  // pane was never detached, kept the pty's geometry, and the task page drew Claude at the Wall cell's size with its input
  // box below the pane. Gone from sight, a pane hands the geometry back like detach() does; seen again, it asks for it.
  let away = false;
  const onScreen = () => { const b = el.parentElement?.getBoundingClientRect(); return !!b && usableTerminalBox(b.width, b.height); };
  let held = null;                                  // the box of the last REAL fit (holdTerminalHeight)
  const pin = (h, hostH) => { el.style.height = h == null ? "100%" : `${h}px`; el.style.marginTop = h == null ? "0" : `${hostH - h}px`; };
  // THE SESSION'S ROWS, NOT A SHORTER BOX'S (the owner, 2026-10-12: "every time i switch to it, or type in answer"). A pane
  // coming back - or connecting - at the pty's width but shorter than it (a question card under it, a list open above it)
  // keeps the pty's rows and shows their bottom. It used to fit the short box: Codex reprinted its whole history, and the
  // card leaving grew it back and reprinted it again. The cell height is the one FitAddon itself divides by.
  const cellH = () => term._core?._renderService?.dimensions?.css?.cell?.height || 0;
  const holdForPty = () => {
    if (readOnly || !ptySize) return false;
    pin(null);
    const box = el.parentElement?.getBoundingClientRect(), c = cellH(), d = fit.proposeDimensions();
    if (!box || !c || !d?.cols || d.cols !== ptySize.cols || safeTerminalRows(d.rows) >= ptySize.rows) return false;
    const h = Math.ceil((ptySize.rows + 1) * c);     // the height FitAddon divides to exactly these rows (safeTerminalRows keeps one)
    held = { width: box.width, height: h }; pin(h, box.height);
    return true;
  };
  const onResize = (real = true) => {
    if (disposed || !ui) return;
    const box = el.parentElement?.getBoundingClientRect();
    if (!box || !usableTerminalBox(box.width, box.height)) {
      if (!away && !readOnly && geomSeen && ownsGeometry) { send({ type: "release" }); ownsGeometry = false; away = true; }
      wasHidden = true; return;
    }
    // owner or not: a pane that claimed with a hold must keep it while the server's yes is on its way, or this unpins it
    if (!wasHidden && holdTerminalHeight({ real, held, width: box.width, height: box.height })) {
      pin(held.height, box.height); return;           // the rows stay; the top ones slide out of view until the page gives them back
    }
    pin(null); held = { width: box.width, height: box.height };
    fitSafely();
    // A pane hidden behind another tab (the Tasks tab stays mounted) comes back with the
    // canvas xterm painted before it went away - sometimes nothing at all, and no scroll
    // until the next byte arrives (the owner, 2026-09-18: "can't see anything ... especially
    // when I click away and come back"). Repaint every row from xterm's buffer on the way back.
    if (wasHidden) { wasHidden = false; term.refresh(0, Math.max(0, term.rows - 1)); }
    if (away) { away = false; claim(); }             // back on screen: ask for the geometry it gave away
    // Flex layout, tab visibility and the browser split can report several intermediate
    // boxes in one gesture. Codex redraws its whole TUI for every PTY resize; send only the
    // settled geometry while still fitting xterm locally on each frame.
    clearTimeout(resizeTimer);
    resizeTimer = setTimeout(sendSize, 90);
  };
  s.refit = () => onResize(true);                   // the size picker drives the same path
  // the window itself changing is a real resize; the observer firing in the same moment is that same change, not the page
  let windowAt = 0;
  const onWindow = () => { windowAt = Date.now(); onResize(true); };
  const onLayout = () => onResize(Date.now() - windowAt < 400);
  // ...and the same on the browser tab itself coming back to the foreground
  const onVisible = () => { if (!disposed && ui && document.visibilityState === "visible") term.refresh(0, Math.max(0, term.rows - 1)); };
  // The wheel never leaves the terminal. When xterm has nothing to scroll (an idle TUI in the
  // alternate buffer, or a CLI that exited) it lets the event BUBBLE, so scrolling over the
  // session yanked the whole page instead - "scroll defaults to page". A live TUI still gets
  // the wheel first (xterm consumes it before this fires); this only swallows the leftovers.
  const trap = (e) => e.preventDefault();
  el.addEventListener("wheel", trap, { passive: false });
  // his paste, by every key and the right-click, and a pasted picture (terminalInput.wirePaste)
  const unpaste = readOnly ? null : wirePaste({ term, el, send, upload: async (file) =>
    (await api.post(`/api/terminals/${sid}/image`, file, { headers: { "Content-Type": file.type } })).data.path });
  // ...and the scrollbar only shows when there is genuinely something behind it: a TUI in the
  // alternate buffer scrolls ITSELF (the wheel is forwarded to it), so xterm's own bar would be
  // a full-height slider that drags nothing.
  const gauge = () => {
    if (still) return;                              // a still frame is up: the slider waits with it (unhold)
    const scrollable = term.buffer.active.type === "normal" && term.buffer.active.length > term.rows;
    el.style.setProperty("--sbar", scrollable ? "1" : "0");
  };
  const d1 = term.onScroll(gauge), d2 = term.onRender(gauge);
  const unbind = () => {
    ui = null; ro?.disconnect(); ro = null; clearTimeout(resizeTimer);
    window.removeEventListener("resize", onWindow); document.removeEventListener("visibilitychange", onVisible);
  };
  // A kept pane coming back stays at the pty's size and ASKS for its box's: if another pane owns the geometry, fitting
  // first shrank it to this box and grew it back, which moves its rows - the next keystroke landed a row low on the
  // Wall (2026-10-01). The server answers with a geom frame either way, and a yes refits it (see m.type === "geom").
  const claim = () => {
    if (readOnly || ws.readyState !== 1) return;
    if (holdForPty()) fitSafely();                 // the rows it fits to are the pty's; the resize below then changes nothing
    const d = fit.proposeDimensions();
    if (!d?.cols || !d?.rows) return;
    const rows = safeTerminalRows(d.rows);
    sentSize = `${rows}x${d.cols}`;
    hold(); send({ type: "resize", rows, cols: d.cols });
  };
  s.attach = (host, binding) => {
    ui = binding;
    host.appendChild(el);
    const back = opened;
    if (!opened) { opened = true; term.open(el); gauge(); ownsGeometry = true; }   // a fresh pane: the first-resize barrier settles it
    binding.setState(s.state); binding.setRestoring(s.restoring); binding.setPromptState(s.prompt);
    sentSize = ""; wasHidden = true;
    window.addEventListener("resize", onWindow);
    document.addEventListener("visibilitychange", onVisible);
    ro = new ResizeObserver(onLayout);
    ro.observe(host);
    onResize();
    if (back || geomSeen) claim();                // ...and a fresh pane whose pty size is already known gets the same hold
    if (!readOnly && binding.autoFocus && !s.restoring) term.focus();
  };
  s.detach = () => {
    unhold();                                       // a still frame left up would greet the next attach
    unbind();
    send({ type: "release" });                      // out of sight: whatever is on screen sizes the pty
    ownsGeometry = false;
    el.remove();
    fitSafely();
  };
  s.dispose = () => {
    if (disposed) return;
    disposed = true; s.alive = false; unbind(); unhold();
    clearTimeout(bail); cancelAnimationFrame(revealFrame); output.dispose();
    el.removeEventListener("wheel", trap); unpaste?.();
    input?.dispose(); d1.dispose(); d2.dispose(); ws.close(); term.dispose(); el.remove();
  };
  return s;
}

// One live session. Mounts xterm once, streams both ways, resizes the pty to the pane.
// The effect keys on `sid` ALONE: the task page re-renders every few seconds while a run
// polls, and taking a fresh callback identity as a dependency tore the terminal down and
// rebuilt it on every one of those renders - which is what "it just flashes" was.
const TermOnly = ({ sid, height = "70vh", onExit, readOnly = false, autoFocus = true }) => {
  const host = useRef(null);
  const exit = useRef(onExit);
  exit.current = onExit;
  const [state, setState] = useState("connecting");
  const [promptState, setPromptState] = useState({ pending: false, cli: "agent" });
  // Reopening a task replays the whole scrollback in one write, and xterm parses it with the
  // viewport following along - so you watched the session scroll from its first line down to
  // the bottom, every time. The pane stays curtained until the server says the live screen is
  // up (see the 'ready' frame); nobody needs to watch their own history rewind.
  // Start covered. Waiting for the first replay frame before raising the curtain lets the
  // first chunk visibly paint from row one; the whole point is that reopening looks settled.
  const [restoring, setRestoring] = useState(true);
  const [themeName, setThemeName] = useState(savedTheme);
  const [size, setSize] = useState(savedSize);
  // a NARROW pane has no room for the knobs: on a phone, in a Wall cell and inside the walk's agent
  // card they spanned the whole width and sat over the first rows of the run (2026-09-20). The
  // full-screen button stays; a pane that wide again gets them back.
  const [narrow, setNarrow] = useState(false);
  const root = useRef(null);
  useEffect(() => {
    const el = root.current;
    if (!el || typeof ResizeObserver === "undefined") return undefined;
    const ro = new ResizeObserver((entries) => setNarrow((entries[0]?.contentRect.width || 0) < 520));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  const termRef = useRef(null);
  const refit = useRef(null);                        // set at mount: refit + tell the pty
  const sendRef = useRef(null);                      // the socket's send, for the mic: dictated text is typed into the session
  useEffect(() => {                                  // live restyle, no reconnect
    try { localStorage.setItem("tq-term-theme", themeName); } catch { /* private mode */ }
    if (termRef.current) termRef.current.options.theme = THEMES[themeName];
    // ...and the server opens the NEXT Claude session in the matching theme (terminal.claude_theme_args): Claude
    // paints its own text colours, white under its dark theme, and they vanished on a white pane
    const mode = isLightTheme(themeName) ? "light" : "dark";
    if (mode !== toldServer) { toldServer = mode; api.patch("/api/settings", { name: "pane_theme", value: mode }).catch(() => { toldServer = null; }); }
  }, [themeName]);
  // resizing the FONT resizes the terminal: same pane, more rows. The pty has to be told, or
  // the CLI keeps painting for the old window and its TUI wraps against nothing.
  useEffect(() => {
    try { localStorage.setItem("tq-term-size", String(size)); } catch { /* private mode */ }
    if (!termRef.current) return;
    termRef.current.options.fontSize = size;
    termRef.current.options.lineHeight = leading(size);
    // one frame late on purpose: fit() divides the pane by the CHARACTER size, and xterm has
    // not remeasured the glyph yet on this tick - refitting now just recomputes the old rows
    const id = requestAnimationFrame(() => refit.current?.());
    return () => cancelAnimationFrame(id);
  }, [size]);
  useEffect(() => {
    if (import.meta.env.VITE_DEMO === "1") {
      setPromptState({ pending: false, cli: "agent" });
      const { term, fit } = makeTerm(readOnly);
      termRef.current = term;
      term.open(host.current);
      const fitSafely = () => { fit.fit(); const rows = safeTerminalRows(term.rows); if (rows !== term.rows) term.resize(term.cols, rows); };
      fitSafely();
      // the static demo has no socket to open: the session's recorded scrollback is typed out
      // instead, at reading speed, so an agent is visibly working on a page with no server
      let stop = false;
      refit.current = fitSafely;
      const observer = new ResizeObserver(() => {
        const box = host.current?.getBoundingClientRect();
        if (!stop && box && usableTerminalBox(box.width, box.height)) fitSafely();
      });
      observer.observe(host.current);
      (async () => {
        const api = (await import("./api.js")).default;
        const { data } = await api.get(`/api/terminals/${sid}`).catch(() => ({ data: null }));
        const NL = String.fromCharCode(10);
        const text = String(data?.scrollback || (data?.tail || []).join(NL)
          || "the agent's session replays here");
        for (const line of text.split(NL)) {
          if (stop) return;
          await new Promise((resolve) => term.writeln(line, resolve));
          if (stop) return;
          setState("live"); setRestoring(false);
          await new Promise((r) => setTimeout(r, 90));
        }
      })();
      return () => { stop = true; observer.disconnect(); refit.current = () => {}; term.dispose(); };
    }
    // A pane put away earlier on this page comes back as it was - the same xterm on the same socket, nothing to replay
    // and nothing to wait for. Switching between the agents you are juggling is instant (2026-10-01).
    const s = (!readOnly && POOL.take(sid)) || liveSession(sid, readOnly);
    termRef.current = s.term; sendRef.current = s.send; refit.current = s.refit;
    Object.assign(s.term.options, { theme: THEMES[savedTheme()], fontSize: savedSize(), lineHeight: leading(savedSize()) });  // picked elsewhere while it was away
    s.attach(host.current, { setState, setRestoring, setPromptState, autoFocus, onExit: () => exit.current?.() });
    return () => {
      refit.current = () => {};
      s.detach();
      if (readOnly || !s.alive) s.dispose();
      else POOL.keep(sid, s, keptCap());
    };
  }, [sid, readOnly, autoFocus]);
  return (
    // height="100%": the pane fills the flex slot its parent gives it (the task page sizes it to
    // whatever is left on screen); any other value is a fixed height as before
    <Box ref={root} sx={{ position: "relative", border: `1px solid ${BORDER}`, borderRadius: 2, overflow: "hidden",
      bgcolor: THEMES[themeName].background, ...(height === "100%" ? { display: "flex", flexDirection: "column", minHeight: 0 } : {}) }}>
      {/* the pane's two knobs, discreet until hovered: how it is painted, and how much of the
          run fits in it. Both restyle ANY CLI in the pane - codex and claude included - and
          both stick per browser. */}
      {/* right: 36, not 10 - SessionPane's full-screen button sits at right: 6 and covered the
          end of the palette's name ("Catppuccin Moch" on every Wall cell and the task page,
          2026-09-18). The connection word rides in this row too, instead of at a hardcoded
          offset that only fitted one width of the row. */}
      {/* ...on the pane's own background: the knobs used to float at 62% over the first row of the
          run, and its text printed straight through "A− 10 A+ Catppuccin Mocha" (2026-09-20). The
          backdrop is solid and only the knobs fade, so the row under them is covered, not blended. */}
      {!readOnly && !narrow && <Box sx={{ position: "absolute", top: 3, right: 36, zIndex: 2, display: "flex", alignItems: "center", gap: 0.5,
        bgcolor: THEMES[themeName].background, borderRadius: 1, pl: 0.75, pr: 0.5, py: 0.25,
        "& > *": { opacity: 0.62, transition: "opacity .15s" }, "&:hover > *": { opacity: 1 } }}>
        {state !== "live" && (
          <Typography variant="caption" sx={{ ...mono, fontSize: 11, mr: 0.5,
            color: state === "exited" ? CATPPUCCIN.green : CATPPUCCIN.yellow }}>
            {state}
          </Typography>
        )}
        {/* one step smaller is a couple more rows of the run without touching the layout -
            far cheaper than scrolling back for what just went past */}
        <Box component="button" onClick={() => setSize((n) => SIZES[Math.max(0, SIZES.indexOf(n) - 1)])}
          disabled={size === SIZES[0]} title="smaller text — more of the run on screen"
          sx={{ ...mono, fontSize: 11, lineHeight: 1, px: 0.5, py: 0.25, bgcolor: "transparent", color: "#867f74",
            border: "none", cursor: "pointer", "&:disabled": { opacity: 0.3, cursor: "default" },
            "&:hover:not(:disabled)": { color: "#e1dcd5" } }}>A−</Box>
        {/* the number, so the range is DISCOVERABLE: two unlabelled letters gave no way to
            tell whether you were already at the smallest or had five steps left */}
        <Typography sx={{ ...mono, fontSize: 11, color: "#867f74", minWidth: 16, textAlign: "center",
          fontVariantNumeric: "tabular-nums" }}>{size}</Typography>
        <Box component="button" onClick={() => setSize((n) => SIZES[Math.min(SIZES.length - 1, SIZES.indexOf(n) + 1)])}
          disabled={size === SIZES[SIZES.length - 1]} title="bigger text"
          sx={{ ...mono, fontSize: 13, lineHeight: 1, px: 0.5, py: 0.25, bgcolor: "transparent", color: "#867f74",
            border: "none", cursor: "pointer", "&:disabled": { opacity: 0.3, cursor: "default" },
            "&:hover:not(:disabled)": { color: "#e1dcd5" } }}>A+</Box>
        {/* dictate to the agent: the words are typed into the session as keystrokes, no Enter -
            you read them and press it yourself */}
        <MicButton size={15} sx={{ color: "#867f74", p: 0.25, "&:hover": { color: "#e1dcd5" } }}
          onText={(t) => { sendRef.current?.({ type: "in", data: t }); termRef.current?.focus(); }} />
        <Box component="select" value={themeName} onChange={(e) => setThemeName(e.target.value)}
          title="terminal palette"
          sx={{ ...mono, fontSize: 11, bgcolor: "transparent", color: "#867f74", border: "none",
            outline: "none", cursor: "pointer" }}>
          {[["Light", true], ["Dark", false]].map(([g, light]) => (
            <optgroup key={g} label={g}>{Object.keys(THEMES).filter((n) => isLightTheme(n) === light).map((n) => <option key={n} value={n} style={{ color: "#111" }}>{n}</option>)}</optgroup>))}
        </Box>
      </Box>}
      {/* A scrollbar on the session itself, the way a console has one.
          xterm 6 does not use a native scrollbar: it embeds VS Code's scrollable element, which
          AUTO-HIDES - the bar ships as `class="invisible scrollbar vertical fade"`, opacity 0 and
          pointer-events none. So the slider was there the whole time, correctly sized and
          positioned, and simply could not be seen or grabbed; the only scrollbar on screen was the
          page's, which is why reaching the scrollback meant scrolling the whole window instead.
          Colour comes from XTERM_THEME - this keeps the vertical bar on permanently. */}
      {/* Padding lives outside xterm's measured host. Putting it on a content-box flex child made
          the child larger than its slot, so overflow clipped the last TUI row. FitAddon measures
          this unpadded inner box and fitSafely keeps one row clear of pixel rounding. */}
      <Box sx={{ ...(height === "100%" ? { flex: 1, minHeight: 0 } : { height }), p: 1, boxSizing: "border-box" }}>
      <Box ref={host} onMouseDown={() => !readOnly && requestAnimationFrame(() => termRef.current?.focus())}
        // overflow hidden: a pane held at its height while the page squeezes it (holdTerminalHeight) shows its bottom rows only
        sx={{ width: "100%", height: "100%", minHeight: 0, overflow: "hidden", "& .xterm": { height: "100%" },
        // the rows never fill the slot exactly, and xterm paints the remainder #000 whatever the
        // theme says - a black band under a Catppuccin pane. The pane behind it wears the theme.
        "& .xterm-viewport": { backgroundColor: "transparent !important" },
        "& .xterm-scrollable-element > .scrollbar.vertical": {
          // pinned visible ONLY while scrollback exists (--sbar, set from the buffer state):
          // an alternate-screen TUI scrolls itself, and a dead full-height slider is a lie
          opacity: "var(--sbar, 0) !important", pointerEvents: "auto !important", visibility: "visible !important",
          // a visible TRACK, not just a slider: a bare thumb floating on a dark pane still reads
          // as "there is no scrollbar" - the channel is what says the pane scrolls
          ...(isLightTheme(themeName) ? { background: "rgba(0,0,0,.04)", borderLeft: "1px solid rgba(0,0,0,.08)" }
            : { background: "rgba(255,255,255,.06)", borderLeft: "1px solid rgba(255,255,255,.08)" }) },
        "& .xterm-scrollable-element > .scrollbar.vertical > .slider": {
          borderRadius: 99, width: "8px !important", marginLeft: "3px", transition: "background .15s" },
        "& .xterm-scrollable-element > .scrollbar.vertical:hover > .slider": { width: "11px !important" } }} />
      </Box>
      {/* the curtain: the pane's own background, so a reopened session looks like it was
          simply already there - and it lifts on the live screen, scrolled to the bottom */}
      {restoring && (
        <Box sx={{ position: "absolute", inset: 0, zIndex: 1, display: "flex", alignItems: "center",
          justifyContent: "center", gap: 1, bgcolor: THEMES[themeName].background, pointerEvents: "none" }}>
          <CircularProgress size={13} sx={{ color: CATPPUCCIN.yellow }} />
          <Typography variant="caption" sx={{ ...mono, fontSize: 11, color: CATPPUCCIN.yellow }}>
            restoring the session…
          </Typography>
        </Box>
      )}
      {!restoring && promptState.pending && (
        <Box sx={{ position: "absolute", top: 7, left: "50%", transform: "translateX(-50%)", zIndex: 2,
          display: "flex", alignItems: "center", gap: 0.75, px: 1, py: 0.35, borderRadius: 99,
          bgcolor: "rgba(24,24,37,.92)", border: `1px solid ${CATPPUCCIN.surface}`, pointerEvents: "none" }}>
          <CircularProgress size={10} sx={{ color: CATPPUCCIN.yellow }} />
          <Typography noWrap variant="caption" sx={{ ...mono, fontSize: 11, color: CATPPUCCIN.yellow }}>
            Task sent to {promptState.cli === "devin" ? "Devin" : promptState.cli} · waiting for first response…
          </Typography>
        </Box>
      )}
      {readOnly && state !== "live" && (
        <Typography variant="caption" sx={{ ...mono, position: "absolute", top: 6, right: 10, fontSize: 11,
          color: state === "exited" ? CATPPUCCIN.green : CATPPUCCIN.yellow }}>
          {state}
        </Typography>
      )}
    </Box>
  );
};

// The Timeline's agent step is the real terminal, not a lossy text tail. This attaches as a
// viewer only: clicking opens the task, while the websocket can neither type nor resize the PTY.
export const TerminalPreview = ({ sid, height = 280, onOpen }) => {
  const [shot, setShot] = useState(null);
  useEffect(() => {
    let alive = true;
    const load = async () => {
      try { const { data } = await api.get(`/api/terminals/${sid}/screen`, { params: { lines: 36 } });
        if (alive) setShot(data); } catch { /* server restart pending or session just ended */ }
    };
    load(); const id = setInterval(load, 850);
    return () => { alive = false; clearInterval(id); };
  }, [sid]);
  return (
    <Box onClick={onOpen} role={onOpen ? "button" : undefined} tabIndex={onOpen ? 0 : undefined}
      onKeyDown={(e) => { if (onOpen && (e.key === "Enter" || e.key === " ")) onOpen(); }}
      title="Open the live session"
      sx={{ height, boxSizing: "border-box", bgcolor: CATPPUCCIN.bg,
        border: `1px solid ${CATPPUCCIN.surface}`, borderRadius: 1.5, overflow: "hidden",
        cursor: onOpen ? "pointer" : "default", position: "relative",
        "&:hover": onOpen ? { borderColor: CATPPUCCIN.overlay } : {} }}>
      <Box sx={{ position: "absolute", top: 7, right: 10, display: "flex", alignItems: "center", gap: 0.55, zIndex: 1 }}>
        <Box sx={{ width: 6, height: 6, borderRadius: "50%", bgcolor: shot?.alive === false ? CATPPUCCIN.dim : CATPPUCCIN.green }} />
        <Typography sx={{ ...mono, fontSize: 11, color: CATPPUCCIN.faint }}>{shot?.promptPending ? "prompt sent · waiting for response…" : shot ? "live terminal · open ↗" : "reading terminal…"}</Typography>
      </Box>
      <Box component="pre" aria-label="Live terminal screen" sx={{ m: 0, p: "22px 10px 10px", height: "100%",
        boxSizing: "border-box", overflow: "hidden", whiteSpace: "pre", color: CATPPUCCIN.fg,
        fontFamily: TERM_FONT, fontSize: 8.5, lineHeight: 1.15, letterSpacing: 0 }}>
        {(shot?.lines || ["Reading the live terminal…"]).join("\n")}
      </Box>
    </Box>
  );
};

// The session and, when the agent opens a page, its browser beside it - the Split the owner chose
// (2026-08-30): terminal narrower, browser the larger share, a drag handle between, the pane
// appearing when a page opens and folding when it closes. Whether a browser is open comes from the
// server (agent-browser's own state files), polled - nothing here asks the agent. A slot too
// narrow for two panes (a Wall tile three across) gets a chip instead, which opens the browser
// OVER the terminal until dismissed. Every slot is laid out by the one rule (paneLayout): beside the chat, a chip only at a phone's width.
// `stack` (an agent's conversation, GeneralWorkspace): with no browser open, the task's kept last view (LastView) above it, never a pane. `held`, `turn`,
// `onDecided`: what waits on the owner, drawn on the view (BrowserPane). The conversation draws their cards whether the view is open or
// folded: folding only hides the pane (the owner, 2026-12-02: "when you close browser the whole thing reloads instead of just closing side bar").
// `quiet` (a chat task's conversation): the browser is drawn BESIDE the chat, as every pane is (paneLayout, chatShare), while the server's fact says it is
// on his screen (browserview.pane: open on a page, until his Hide - the owner, 2026-12-09); no last frame, no kept view, no "closed" line: the
// agent's answer is in the chat. `need`: he has a part on the page (needsOwner).
// `page`: that fact as the chat's payload read it - the view's read until a read of its own session answers,
// so the first paint is final (walk 6: after a reload the chat drew whole, then narrowed to its half when the view's own read came 0.5-5 s on)
// ...THE RUN HE HID THE PANE IN, per task, in this browser (browserSplit.paneFolds `hidAt`): his Hide holds through that run. Not kept (another
// browser, storage off): the newest run - it holds until a later one browses
const HID_KEY = (k) => `tq-pane-hid:${k}`;
const hidOf = (k) => { try { return JSON.parse(localStorage.getItem(HID_KEY(k)) || "null"); } catch { return null; } };
const keepHid = (k, line) => { try { localStorage.setItem(HID_KEY(k), JSON.stringify(line)); } catch { /* the newest run stands for it */ } };
export const SessionPane = ({ sid, height = "70vh", onExit, children, autoFocus = true,
                             canFull = false, yourTurn = false, idle = false, stack = false, taskId = null, held = [], turn = null,
                             onDecided, onPage, quiet = false, need = false, page = null, runs = null }) => {
  const slot = useRef(null);
  const [read, setBrowser] = useState({ open: false, url: "" });
  const [width, setWidth] = useState(0);
  // ...his Hide or his press on the chip, drawn at once (`hide`) until the server's read says the same (browserview.fold): kept there, by task
  const [hide, setHide] = useState(null);
  // the browser has been seen OPEN on this session: from then on a closed one folds the pane (showsBrowser)
  const [seen, setSeen] = useState(false);
  const [ratio, setRatio] = useState(savedRatio);
  const [peek, setPeek] = useState(false);
  const [opening, setOpening] = useState(null);           // his chat link on its way: {url, done}, its pane drawn at the press (linkOpening)
  const lastPage = useRef("");                            // where the browser last was, for the line that says it closed
  const slow = useRef(false), kick = useRef(null);
  // ...each step handed to him counts (`handed`), and the read that answered which one (`readFor`): the page is his once a read made after the
  // hand-over has answered (the browser audit, 2026-11-15: for up to 300 ms the view drew the read from before it - the last address, Take over)
  const handed = useRef(0);
  const [readFor, setReadFor] = useState(-1);
  // A Wall tile is one of four across and a drawer pane is 480px tall: enough to notice an agent
  // working, not enough to watch one - and far too little once a browser is beside the terminal.
  // The chat workspace runs this itself, from its own strip, so it asks for no button here.
  const { full, toggle: toggleFull } = useFullScreen();
  // NO SESSION YET is a slot like any other. The chat workspace mounts this before its first turn has a
  // session, so the conversation sits inside the same tree it will sit in once one exists - swapping the
  // wrapper in mid-turn would remount the thread that is streaming the answer (GeneralWorkspace.started).
  useEffect(() => {
    setBrowser({ open: false, url: "" }); setSeen(false); setHide(null); lastPage.current = "";
    if (!sid) return undefined;
    let stop = false, timer = 0, asking = false;
    const tick = async () => {
      if (asking) return;                    // a kick while one read is out: that read is the fresh one, and one chain of timers
      asking = true; clearTimeout(timer);
      const ep = handed.current;
      try {
        const r = await api.get(`/api/terminals/${sid}/browser`);
        if (stop) return;
        setBrowser({ ...(r.data || { open: false }), sid }); setReadFor(ep); setOpening((o) => openingLeft(o, r.data, ep === handed.current));
        if (r.data?.open && !isBlankPage(r.data.url)) setSeen(true);      // a page it opened - an empty tab was never one (isBlankPage)
        if (r.data?.open && r.data?.url && !/^about:/.test(r.data.url)) lastPage.current = r.data.url;
      } catch { /* server away for a moment: keep showing what we had */ }
      asking = false;
      // ...a step handed over while this read was out is answered by the next one, at once
      if (!stop) timer = setTimeout(tick, ep !== handed.current ? 0 : slow.current ? 15000 : 3000);
    };
    kick.current = tick;
    tick();
    return () => { stop = true; clearTimeout(timer); kick.current = null; };
  }, [sid]);
  // ...EVERY 15 S WHILE NOTHING CAN OPEN ONE (`idle`: the agent waits on the owner, no browser open): 3 s asked twenty times a minute of
  // an agent that was not running (the agents walk, 2026-10-26). Its next turn asks at once - that is when it may open one
  const { browser, fresh } = paneRead({ sid, read, page, readFor, handed: handed.current });
  slow.current = idle && !browser.open;
  const wasIdle = useRef(idle);
  useEffect(() => { if (wasIdle.current && !idle) kick.current?.(); wasIdle.current = idle; }, [idle]);
  // ...AND THE PAGE HANDED TO HIM IS READ AFRESH as it is handed (the browser audit, 2026-11-15): a saved sign-in that went in and met a code
  // step drew the page his with the read taken while it was typed - "Taskuary is signing in ... the picture resumes in a moment" over the code
  // box that was his to fill, for up to a poll. A step of his is raised only once any typing of Taskuary's has ended (signin._auto), so that
  // read's `filling` is over; set before the paint, then asked again at once
  // ...and A STEP OF HIS IS SHOWN, whatever Hide was kept (the server's fact: a hide from an earlier look hid the page he was now
  // asked to sign in on behind a chip - the design loop, 2026-11-20). His Hide from here hides it again
  React.useLayoutEffect(() => {
    if (!(need || yourTurn)) return;
    handed.current += 1; setHide(null);
    setBrowser((b) => (b.filling ? { ...b, filling: false } : b)); kick.current?.();
  }, [need, yourTurn]);  // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    // ...drawn for the new width in the frame that has it (flushSync: the observer runs before that frame's paint) - set a beat later, the
    // pane that had just been given the task list's room drew one frame with the chat at its old share of it (479px, then 655)
    const ro = new ResizeObserver(([e]) => flushSync(() => setWidth(e.contentRect.width)));
    ro.observe(slot.current);
    return () => ro.disconnect();
  }, []);
  // ...an empty tab is no view and no chip: only a page the agent opened is shown (showsBrowser)
  const showingBrowser = !!sid && showsBrowser(browser.open, browser.url);
  // ...ONE LAYOUT for every slot and kind (paneLayout), folded where the server's fact says the page is not on his screen (`shown`: his Hide,
  // or the agent's own file until he opens it - never a page a new step of his is on) - and, in a chat (`runs`), where the agent's use of the
  // browser says so (browserSplit.paneFolds). Show applies to this turn, Hide until a later request browses.
  const hidAt = useMemo(() => hidOf(taskId || sid), [taskId, sid, browser.kept]);   // eslint-disable-line react-hooks/exhaustive-deps
  // ...a step waiting on him keeps it open where the server's fact has it on his screen: his Hide on that very step holds (browserview.pane -
  // a step handed to him after his Hide reads shown again), so his press is never undone by the step it was pressed over
  const currentTurn = runs?.at(-1)?.turn ?? runs?.at(-1)?.line;
  const [shownAt, setShownAt] = useState(null);
  const turnFold = !!runs && paneFolds({ runs, shownAt, kept: browser.kept || "", hidAt, waits: (need || yourTurn || held.length > 0) && browser.shown !== false });
  const hidden = opening ? false : hide ?? (!!browser.open && ((browser.shown === false && !(runs && browser.kept === "hidden")) || turnFold));
  // ...his Hide over (a later turn browsed): the server's fact said so too, once - what the agent is told of his screen is what it shows
  const over = !!runs && !!browser.open && browser.kept === "hidden" && !paneFolds({ runs, kept: "hidden", hidAt });
  useEffect(() => { if (over && sid) api.post(`/api/terminals/${sid}/browser/hide`, { hidden: null }).catch(() => {}).finally(() => kick.current?.()); }, [over, sid]);
  useEffect(() => { if (hide != null && browser.open && (browser.shown === false) === hide) setHide(null); }, [hide, browser.open, browser.shown]);
  const layout = paneLayout(width, showingBrowser || !!opening, hidden);
  const share = paneShare(ratio), edge = quiet && layout === "folded", chatPart = chatShare(layout, share);
  const onScreen = showingBrowser && viewOnScreen(layout);
  // ...AND WHETHER HIS STEP'S PAGE IS ON HIS SCREEN, once read for that step (null until then): its card says so, never "open beside this card"
  // over no page (browserSplit.pageOpen; the owner's live app, 2026-11-29)
  const pageAt = !sid || !(need || yourTurn) || !fresh ? null : onScreen;
  React.useLayoutEffect(() => { onPage?.(pageAt); }, [pageAt]);  // eslint-disable-line react-hooks/exhaustive-deps
  // ...and the card's Open the page (PAGE_SHOW): the view unfolded - a phone's chip opened - and read afresh, the page it brought back drawn at once
  useEffect(() => {
    const show = () => { setOpening((o) => o && { ...o, done: true }); setShownAt(currentTurn); setHide(null); if ((slot.current?.clientWidth || 0) < CHIP_BELOW) setPeek(true); handed.current += 1; kick.current?.(); };
    window.addEventListener(PAGE_SHOW, show); return () => window.removeEventListener(PAGE_SHOW, show);
  }, [sid, currentTurn]);
  useEffect(() => {
    const on = ({ detail: d }) => { if (Number(taskId) === d.tid) setOpening(d.url ? { url: d.url } : null); };
    window.addEventListener(LINK_OPENING, on); return () => window.removeEventListener(LINK_OPENING, on);
  }, [taskId]);
  const fold = (f) => { setHide(f); if (!f) setShownAt(currentTurn); if (f) keepHid(taskId || sid, runs?.at(-1)?.line ?? null); api.post(`/api/terminals/${sid}/browser/hide`, { hidden: f }).catch(() => setHide(null)).finally(() => kick.current?.()); };
  // the handle: the pointer's place across the slot IS the split, remembered on release
  const startDrag = (e) => {
    e.preventDefault();
    const rect = slot.current.getBoundingClientRect();
    let r = ratio;
    const move = (ev) => { r = ratioFromPointer(ev.clientX, rect.left, rect.width); setRatio(r); };
    const up = () => { rememberRatio(r); window.removeEventListener("mousemove", move); window.removeEventListener("mouseup", up); };
    window.addEventListener("mousemove", move); window.addEventListener("mouseup", up);
  };
  const fixed = height !== "100%" && !full;
  // ...but A CHAT'S PANE HE HID IS ONLY HIDDEN (the owner, 2026-12-02: "when you close browser the whole thing reloads instead of just closing
  // side bar"): no row is put in above the chat - the side bar folds to its edge (`edge`), and a press there brings the page back
  const chip = (layout === "chip" || (layout === "folded" && !quiet)) && !peek && (
    // A ROW of its own, not a badge floating over the output. Absolutely positioned it sat on
    // top of the agent's first line - the one place a terminal is guaranteed to have something
    // worth reading - and there is no scrolling out from under it (the owner, 2026-08-31).
    <Box component="button" onClick={() => (layout === "chip" ? setPeek(true) : fold(false))}
      title={layout === "chip"
        ? (browser.open ? "the agent has a browser open - show it" : "the agent's browser is starting - show it")
        : "unfold the browser"}
      sx={{ ...mono, flex: "0 0 auto", alignSelf: "flex-start", m: "5px 0 0 10px", display: "flex",
        alignItems: "center", gap: 0.6,
        fontSize: 11, px: 0.9, py: 0.35, borderRadius: 99, cursor: "pointer", border: `1px solid ${BORDER}`,
        bgcolor: "#1a1a1acc", color: "#c9c3b9", "&:hover": { color: "#e1dcd5", borderColor: "#6b655c" } }}>
      <Box sx={{ width: 7, height: 7, borderRadius: 99,
        bgcolor: browser.open ? CATPPUCCIN.green : CATPPUCCIN.yellow }} />
      {/* ...and when the agent waits on the owner, the chip says so: at 1024px the agent's "open in the browser beside you" pointed at a
          chip that named only an address (2026-10-25) */}
      {!browser.open ? "browser · starting…"
        : held.length ? "browser · waits for your Approve - open it" : yourTurn ? "browser · your turn - open it"
        : `browser · ${shortUrl(browser.url, 36) || "open"}`}
    </Box>
  );
  /* A BROWSER THAT WAS OPEN AND CLOSED says so, where its chip or half sat: the pane just vanished, so a crash, a close and a glitch
     looked the same (2026-10-25). Words only - it comes back by itself when the agent opens a page again. */
  // ...but A CHAT'S PAGE THAT GOES SAYS NOTHING (the owner, 2026-12-01): a line saying nothing waited on him in the browser was a banner over the chat,
  // on a card - when nothing waits, nothing is drawn; when the browser needs him, that is a card in the chat
  const closedLine = !!sid && !quiet && seen && !browser.open && !opening && (
    <Typography data-tq-browser-closed="" sx={{ flex: "0 0 auto", fontSize: 12, color: "#a8a196", m: "5px 0 0 10px" }}>
      {/* ...in his words, never a terminal's (the roads audit, 2026-11-19: a mono "put away" banner read as a log line) */}
      {`The browser closed${lastPage.current ? ` (last on ${shortUrl(lastPage.current, 36)})` : ""}. It reopens when the agent next needs it.`}
    </Typography>
  );
  return (
    <Box ref={slot} data-tq-browser-layout={layout} sx={{ display: "flex", flexDirection: "row", position: "relative", minHeight: 0, minWidth: 0,
      ...(fixed ? { height } : { flex: 1 }),
      ...(full ? { ...FULL_SX, bgcolor: "#101010", flex: "unset" } : null) }}>
      {canFull && (
        <Tooltip title={full ? "Back to the page (Esc)" : "Give this session the whole window"}>
          <IconButton size="small" onClick={toggleFull} aria-label={full ? "Exit full screen" : "Full screen"}
            sx={{ position: "absolute", top: 4, right: 6, zIndex: 4, p: 0.4, color: "#b9b2a8",
              bgcolor: "#1a1a1acc", border: `1px solid ${BORDER}`, "&:hover": { color: "#e1dcd5", bgcolor: "#1a1a1a" } }}>
            {full ? <CloseFullscreenIcon sx={{ fontSize: 14 }} /> : <OpenInFullIcon sx={{ fontSize: 14 }} />}
          </IconButton>
        </Tooltip>
      )}
      <Box sx={{ flex: chatPart < 1 ? `0 0 calc(${(chatPart * 100).toFixed(2)}% - 4px)` : 1, minWidth: 0, minHeight: 0,
        display: "flex", flexDirection: "column", position: "relative",
        // the terminal takes what is left after the chip's row; only IT stretches
        "& > .tq-term-slot": { flex: 1, minHeight: 0, display: "flex", flexDirection: "column" },
        "& > .tq-term-slot > *": { flex: 1, minHeight: 0 } }}>
        {chip}{closedLine}
        {!showingBrowser && !opening && stack && !quiet && taskId && sid && <LastView taskId={taskId} sid={sid} narrow={width > 0 && width < CHIP_BELOW} />}
        <Box className="tq-term-slot">{children || <TermOnly sid={sid} height="100%" onExit={onExit} autoFocus={autoFocus} />}</Box>
      </Box>
      {layout === "split" && (
        <Box data-tq-browser-view="" sx={{ flex: `0 0 calc(${(share * 100).toFixed(2)}% + 4px)`, display: "flex", minWidth: 0, minHeight: 0 }}>
          <Box onMouseDown={startDrag} title="drag to resize"
            sx={{ flex: "0 0 8px", cursor: "col-resize", display: "flex", alignItems: "center", justifyContent: "center", "&:hover > *": { bgcolor: "#6b655c" } }}>
            <Box sx={{ width: 2, height: 36, borderRadius: 99, bgcolor: BORDER, transition: "background .15s" }} />
          </Box>
          <Box sx={{ flex: 1, minWidth: 0, minHeight: 0, display: "flex", flexDirection: "column", "& > *": { flex: 1, minHeight: 0 } }}>
            {!showingBrowser ? <Box data-tq-browser-opening="" role="status" sx={{ position: "relative", display: "flex", alignItems: "center", justifyContent: "center", px: 3, bgcolor: "var(--tq-panel, #fbfaf7)", border: `1px solid ${BORDER}`, borderRadius: 1 }}>
              <Typography sx={{ fontSize: 13, color: "#8a8378" }}>{`Opening ${shortUrl(opening?.url, 48)}…`}</Typography>
              <Box component="button" type="button" aria-label="Close" onClick={() => setOpening(null)} sx={{ position: "absolute", top: 6, right: 10, p: 0.5, border: 0, bgcolor: "transparent", color: "#8a8378", cursor: "pointer", fontSize: 16 }}>×</Box>
            </Box> : <BrowserPane sid={sid} taskId={taskId} url={browser.url} open={browser.open} filling={!!browser.filling}
              yourTurn={yourTurn} onFold={() => fold(true)} clearRight={canFull} waiting={held} turn={turn} onDecided={onDecided}
              />}
          </Box>
        </Box>
      )}
      {edge && (
        <Box component="button" data-tq-browser-edge="" onClick={() => fold(false)} aria-label="Show the browser"
          title={held.length ? "the browser waits for your Approve - show it" : yourTurn ? "your turn in the browser - show it" : `show the browser · ${shortUrl(browser.url, 36)}`}
          sx={{ flex: "0 0 20px", p: 0, pt: 1, border: 0, borderLeft: `1px solid ${BORDER}`, bgcolor: "var(--tq-panel, #fbfaf7)", cursor: "pointer", color: "#8a8378",
            display: "flex", flexDirection: "column", alignItems: "center", gap: 0.75, fontSize: 13, "&:hover": { bgcolor: "#00000010", color: "#4a453d" } }}>
          <Box sx={{ width: 7, height: 7, borderRadius: 99, bgcolor: held.length || yourTurn ? CATPPUCCIN.yellow : CATPPUCCIN.green }} />‹
        </Box>
      )}
      {/* peek is the CHIP layout's browser. Left standing when the box grew into a split - a wider
          window, the full-screen button - it mounted a second pane on the same session: two sockets,
          two decodes, two screencast clients on one Chrome, for one page. */}
      {peek && layout === "chip" && showingBrowser && <BrowserPane sid={sid} url={browser.url} open={browser.open} filling={!!browser.filling} yourTurn={yourTurn} overlay onFold={() => setPeek(false)} />}
    </Box>
  );
};

const TerminalPaneInner = (props) => <SessionPane {...props} />;

// Wall status polls should update the header, not ask React to reconcile xterm's DOM. xterm owns
// everything inside its host after mount; sid/height are the only props that change its surface.
const TerminalPaneOuter = (props) => <TerminalPaneInner canFull {...props} />;
export const TerminalPane = React.memo(TerminalPaneOuter,
  (a, b) => a.sid === b.sid && a.height === b.height && a.autoFocus === b.autoFocus
    && a.canFull === b.canFull);
TerminalPane.displayName = "TerminalPane";

// Taskuary's terminals default to a WHITE palette (GitHub Light), switchable per browser (top-right picker,
// light and dark groups) - that palette is what styles codex and every other CLI, since a TUI paints with the
// terminal's colors. Claude Code paints its own: a new Claude session opens in Claude's light or dark theme to
// match (terminal.claude_theme_args, per session - the owner's global CLI config is never written), and a custom
// Claude theme they picked themselves is left alone.
//
// The knobs it describes sit at 0.62 opacity until hovered, which is the whole reason this
// exists: nobody finds a discreet control they were never told about. `cli` narrows it to one
// row - Claude's line is noise under a codex pane, which paints with the terminal's palette.
export const ThemeHint = ({ cli = "" }) => (
  <Typography variant="caption" sx={{ color: FAINT, display: "block", mt: 1.5 }}>
    The session's top-right corner holds both knobs: A− / A+ set the text size, 7px to 14px with
    the current one shown between them (7 fits roughly twice the run on screen — the leading
    tightens with it, so the rows are gained rather than spent on whitespace), and the picker switches the terminal
    palette — light ones first (GitHub Light is the default; Catppuccin Latte, Solarized Light, One Light), then the
    dark ones (Catppuccin Mocha, Dracula, Tokyo Night, Gruvbox, One Dark). That restyles codex and any other CLI,
    since a TUI paints with the terminal's colors.
    {cli === "claude" && <>
      {" "}Claude Code paints its own colours, so the next Claude session you start opens in its light or dark theme to
      match — one already running keeps the theme it opened with. A custom theme you chose with /theme is left alone.
    </>}
  </Typography>
);
