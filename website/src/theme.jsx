// Taskuary design system - "Beacon": warm oat paper, slate-blue brand, sage second, and ONE
// loud colour reserved for the only thing that ever needs you. Hairline borders, small quiet
// type, no decoration that carries meaning.
import React from "react";
import { createTheme } from "@mui/material/styles";
import { SvgIcon } from "@mui/material";
import { WORD } from "./lanes.js";
import { DARK, darkVariables } from "./appPalette.js";
import { GAP, HINT } from "./touchHint.js";

// Contrast is the design: near-black ink, secondary text you can actually read, and the
// gray reserved for what is truly tertiary. The old DIM/FAINT washed the review panel's
// blurbs into fog at README scale - quiet, not illegible.
export const BG = "var(--tq-canvas, #f6f4f1)";           // page canvas - a cool paper, not grey
export const PANEL = "var(--tq-panel, #fffdfb)";        // cards - warm white, not clinical white
export const PANEL2 = "var(--tq-inset, #e9e3d8)";       // inset panels / code-ish blocks
export const BORDER = "var(--tq-border, #e1dcd5)";
export const INK = "var(--tq-text, #262521)";          // primary text - near black, faintly warm
export const DIM = "var(--tq-secondary, #4d4a43)";          // secondary text - readable, not fog
export const FAINT = "var(--tq-muted, #6e685f)";        // tertiary (timestamps, rails) - twice darkened: the first two
                                       // passes still read as fog against oat paper
export const ACCENT = "#55697a";       // slate blue - the brand: chrome, links, buttons
export const ACCENT2 = "#6f8a6e";      // sage - section labels, secondary emphasis
// THE FIVE (the owner, 2026-10-06, "choose 4/5 colors that go together ... and then use them everywhere"): the task steps'
// slate, sage and oxblood, with brass and oat from the same family. Every colour that MEANS something is one of these; the
// sage, brass and oat are the shade that carries white text at 4.5:1, since pills are solid with white words.
export const PALETTE = { slate: "#55697a", sage: "#5f7a5f", oxblood: "#8a3646", brass: "#827356", oat: "#7b7366" };
// ...one per rail band: the pill, the row's dot and the day card's dot all wear it
export const LEVEL_COLOR = { task: PALETTE.sage, watching: PALETTE.oat, later: PALETTE.oat,
  reports: PALETTE.brass, ideas: PALETTE.brass, fyi: PALETTE.oat };
// THE THREE PRIORITIES IN THE APP'S OWN COLOURS (the owner, 2026-10-25: "match the app's scheme"): regular is the task band's sage,
// important the brand's slate, urgent the one loud oxblood - no new hues
export const PRIORITY_COLOR = { regular: PALETTE.sage, important: PALETTE.slate, urgent: PALETTE.oxblood };
// ...and the pale tint of each, for the row on the table: green in Tasks, brass in Reports (the owner, 2026-10-06)
export const LEVEL_TINT = { task: "var(--tq-tint-sage, #e5ece2)", watching: "var(--tq-tint-neutral, #efece6)", later: "var(--tq-tint-neutral, #efece6)",
  reports: "var(--tq-tint-brass, #ede7da)", ideas: "var(--tq-tint-brass, #ede7da)", fyi: "var(--tq-tint-neutral, #ece8e1)" };
// the primary was a slate-to-sage gradient; the brand is slate, solid
export const GRADIENT = ACCENT;
// The assistant shares the sync control's slate-to-sage family: the sage end identifies its
// posts without the old light-blue wash, and primary actions use the exact same gradient.
// The tint and border sit close to the paper on purpose: a saturated green panel among cream
// cards read as a warning rather than as a voice (the owner, 2026-08-30 - "make it more subtle
// like the rest of the colors"). Identity comes from the dot, the icon and the label, which stay
// sage; the surfaces stay quiet. Timeline rows take no assistant tint at all.
// THE BRAND IS SLATE (variant C, 2026-10-06): the mark, the assistant's circle and every primary button
export const BRAND = { solid: PALETTE.slate, deep: "#46586a", ink: "var(--tq-link, #41525f)", tint: "var(--tq-tint-slate, #e4e9ee)", bd: "var(--tq-edge-slate, #cbd4dc)" };
export const ASSISTANT = {
  solid: "#7d9a7c", ink: "var(--tq-success, #526b53)", tint: "var(--tq-tint-sage, #f3f5f0)", bd: "var(--tq-edge-sage, #dde1d6)", gradient: GRADIENT,
};

/* The one loud colour, and the whole point of this palette: ALERT means "this is on you" and
   is spent on nothing else. It is deliberately COOLER than the paper - a warm red on warm oat
   has no temperature contrast to separate it, which is how two earlier passes came out looking
   first like salmon and then like a stain. Oxblood is the answer: dark and muted enough to read
   as deliberate rather than as a warning light, and pulled far enough toward the slate that it
   shares a family with the blue-grey instead of arguing with it. It is the only saturated thing
   on the screen. */
export const ALERT = "#8a3646";        // oxblood - solid: dots, badges, the needs-you pill
export const ALERT_INK = "var(--tq-danger, #7a2f3c)";    // text on a tint
export const ALERT_TINT = "var(--tq-tint-red, #f3e6e8)";   // the tint, mixed toward the paper
export const ALERT_BD = "var(--tq-edge-red, #e0c6cb)";

/* ── ROLES: one colour per MEANING, and nothing else decides a colour ────────────────────
   The bug this fixes is not any single hex. It is that "in progress" was wearing the
   needs-you red, "report" and "inbound" were wearing a cool grey-green on warm paper, and
   every chip picked its own pair by hand - so the same meaning looked different in three
   tabs and different meanings looked the same in one. Seven roles, each with a solid (dots,
   badges, the one loud pill), an ink (text on a tint), a tint and a border. Everything that
   carries meaning reads from here; anything not in this table does not get to be coloured. */
// `mark`: the line icon beside a state's word, a step lighter than the word - a thin line in the word's own ink reads as black (the owner, 2026-12-25: "you made it too dark")
export const ROLES = {
  you:     { solid: "#5f7a5f", ink: "var(--tq-success, #3f5943)", mark: "var(--tq-success, #4a875b)", tint: "var(--tq-tint-sage, #e3eadf)",  bd: "var(--tq-edge-sage, #c4d2c0)" },  // it is on YOU - sage, not an alarm (2026-10-06)
  working: { solid: "#55697a", ink: "var(--tq-link, #41525f)", mark: "var(--tq-link, #557a99)", tint: "var(--tq-tint-slate, #e4e9ee)",  bd: "var(--tq-edge-slate, #cbd4dc)" },  // an agent has it
  handled: { solid: "#6f8a6e", ink: "var(--tq-success, #4c6450)", mark: "var(--tq-success, #4a875b)", tint: "var(--tq-tint-sage, #e4ebe2)",  bd: "var(--tq-edge-sage, #cdd9cb)" },  // done for you
  done:    { solid: "#47654a", ink: "var(--tq-success, #3c5740)", mark: "var(--tq-success, #4a875b)", tint: "var(--tq-tint-sage, #e2ebe0)",  bd: "var(--tq-edge-sage, #c9dcc8)" },  // finished
  info:    { solid: "#827356", ink: "var(--tq-warning, #5f5440)", mark: "var(--tq-warning, #94742f)", tint: "var(--tq-tint-brass, #ece5d6)",  bd: "var(--tq-edge-brass, #d8ccb4)" },  // a report, to read - brass
  muted:   { solid: "#7b7366", ink: "var(--tq-secondary, #5e574c)", mark: "var(--tq-secondary, #7f776a)", tint: "var(--tq-tint-neutral, #ebe6de)",  bd: "var(--tq-border, #d8d0c3)" },  // filed, ignored - oat
  // PASSED is still yours, only put off - "your task" softened, never fyi's beige (the owner, 2026-09-28: "in rail
  // fyi/passed have same color?" - the one read as nothing to do, the other is work waiting on you)
  passed:  { solid: "#b58790", ink: "var(--tq-danger, #86505b)", mark: "var(--tq-danger, #a5606d)", tint: "var(--tq-tint-red, #f5eaec)",  bd: "var(--tq-edge-red, #e6d2d6)" },
  bad:     { solid: "#7e2d2d", ink: "var(--tq-danger, #7e2d2d)", mark: "var(--tq-danger, #b54a4a)", tint: "var(--tq-tint-red, #f4e7e5)",  bd: "var(--tq-edge-red, #e2c6c2)" },  // failed, rejected
};

// ...and the red of a filled press, under white words: the shade of bad's own sign, a step deeper under the pointer
export const RED = { fill: "#b54a4a", deep: "#9c3d3d", words: "#fff" };
const role = (r, label) => ({ bg: ROLES[r].tint, fg: ROLES[r].ink, label });
export const ACTION_COLORS = {
  auto: role("handled", "auto-answered"),
  draft: role("you", WORD.approve),             // drafted, still yours to send - lanes.json's word (T4)
  ignore: role("muted", "ignored"),
  report: role("info", "report"),
  feed: role("info", "info"),
  filed: role("muted", "filed"),
  skip: role("muted", "skipped"),
  task_only: role("working", "task created"),
  triaging: role("muted", "triaging…"),          // shown first, decided next (ingest.deferred)
};
// What a message IS - triage's verdict in one word (taskuary/categories.py decides it). 'info'
// is GREEN because a person told you something; the same "nothing to do" from a mailing list
// is 'promo' and grey - a colleague's FYI and a vendor's newsletter must not wear the same tag.
export const TAGS = {
  coding:    { ...role("working", "coding"),   hint: "sent to the coding agent" },
  todo:      { ...role("working", "to do"),    hint: "real work, on your own list - not code" },
  review:    { ...role("you", "review"),       hint: "a reply is drafted for you to send" },
  info:      { ...role("done", "info"),        hint: "a person told you something; nothing to do" },
  automated: { ...role("info", "automated"),   hint: "a system told you something; nothing to do" },
  promo:     { ...role("muted", "promo"),      hint: "marketing or a newsletter - skim past" },
  filed:     { ...role("muted", "filed"),      hint: "kept; triage found nothing to do" },
  ignored:   { ...role("muted", "ignored"),    hint: "a policy, or you, said no" },
  report:    { ...role("info", "report"),      hint: "a scheduled report - hover to read the summary" },
  feed:      { ...role("info", "feed"),        hint: "shown for information - this connection is a feed" },
  yours:     { ...role("handled", "your reply"), hint: "you sent this - kept so the thread shows both sides" },
  triaging:  { ...role("muted", "triaging…"),  hint: "on the timeline first - triage is deciding" },
  assistant: { bg: ASSISTANT.tint, fg: ASSISTANT.ink, label: "assistant",
    hint: "the assistant's own post - what it noticed and what it would do; open it to talk back or act" },
};

// Catppuccin Mocha — the palette the Claude Code / Codex theme plugins use, so a session
// looks the same in Taskuary as it does in your own terminal. Full 16-colour ANSI set:
// agent TUIs paint spinners, diffs and boxes with these, and a partial palette washes out.
export const CATPPUCCIN = {
  bg: "#1e1e2e", bgAlt: "#181825", fg: "#cdd6f4", dim: "#a6adc8", faint: "#6c7086",
  surface: "#313244", overlay: "#585b70", cursor: "#f5e0dc",
  red: "#f38ba8", green: "#a6e3a1", yellow: "#f9e2af", blue: "#89b4fa",
  magenta: "#f5c2e7", cyan: "#94e2d5", mauve: "#cba6f7", peach: "#fab387",
};
export const XTERM_THEME = {
  background: CATPPUCCIN.bg, foreground: CATPPUCCIN.fg, cursor: CATPPUCCIN.cursor,
  cursorAccent: CATPPUCCIN.bg, selectionBackground: CATPPUCCIN.overlay, selectionForeground: "#ffffff",
  black: "#45475a", red: CATPPUCCIN.red, green: CATPPUCCIN.green, yellow: CATPPUCCIN.yellow,
  blue: CATPPUCCIN.blue, magenta: CATPPUCCIN.magenta, cyan: CATPPUCCIN.cyan, white: "#bac2de",
  brightBlack: CATPPUCCIN.overlay, brightRed: "#f38ba8", brightGreen: "#a6e3a1", brightYellow: "#f9e2af",
  brightBlue: "#89b4fa", brightMagenta: "#f5c2e7", brightCyan: "#94e2d5", brightWhite: "#f5f5f7",
  // xterm's default slider is 20% white on a dark pane - invisible, so a session that scrolls
  // perfectly well reads as "I cannot scroll back". These are opaque enough to see and grab.
  scrollbarSliderBackground: "#5c6378", scrollbarSliderHoverBackground: "#7b83a0",
  scrollbarSliderActiveBackground: "#9aa2c0",
};

export const TASK_STATUS_COLORS = {
  open: ROLES.muted.solid, in_progress: ROLES.working.solid, waiting: ROLES.you.solid,
  done: ROLES.done.solid, dropped: ROLES.muted.solid,
};

// WHAT STANDS OVER THE PAGE (appTheme.css --tq-lift*): one edge, one shadow by height, one scrim - warm ink, not the old green
export const LIFT_EDGE = "var(--tq-lift-edge, #dcd6cd)", LIFT = "var(--tq-lift, 0 8px 24px rgba(38,37,33,.14))";
const LIFT_HIGH = "var(--tq-lift-high, 0 24px 60px rgba(38,37,33,.22))",
  LIFT_SIDE = "var(--tq-lift-side, -12px 0 40px rgba(38,37,33,.14))", SCRIM = "var(--tq-scrim, rgba(38,37,33,.32))";
// ...AND WHAT STANDS ON IT: a card at rest, the picked one of a few, and whatever the pointer is on (appTheme.css)
export const REST = "var(--tq-rest, 0 1px 2px rgba(38,37,33,.04))", PICKED = "var(--tq-picked, 0 1px 2px rgba(38,37,33,.08))",
  RISE = "var(--tq-rise, 0 2px 8px rgba(38,37,33,.09))";

// A NOTE ON THE PAGE (MuiAlert): Material's own stood in its stock blue, green, orange and pink. The app's paper with a breath of the meaning's tint, its
// hairline and plain ink; the meaning is the sign before the words - four shapes, so it is told without its colour. The sign and the presses stand on the first line
const sign = (d) => <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={d} /></svg>;
export const SIGNS = { error: sign("M8.3 3h7.4L21 8.3v7.4L15.7 21H8.3L3 15.7V8.3zM12 8v4.6M12 16h.01"), warning: sign("M12 4 2.8 20h18.4zM12 10v4M12 17h.01"),
  info: sign("M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM12 11.2V16M12 8h.01"), success: sign("M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM8.3 12.2l2.6 2.6 4.8-5.2"),
  meeting: sign("M6 5h12a2.5 2.5 0 0 1 2.5 2.5V18a2.5 2.5 0 0 1-2.5 2.5H6A2.5 2.5 0 0 1 3.5 18V7.5A2.5 2.5 0 0 1 6 5zM3.5 10.2h17M8 2.8V6.4M16 2.8V6.4") };
const NOTE_ROLE = { error: "bad", warning: "info", info: "working", success: "done", meeting: "working" }, NOTE_LINE = "calc(1.5em + 16px)";
const note = ({ ownerState }) => { const r = ROLES[NOTE_ROLE[ownerState.color || ownerState.severity]] || ROLES.muted;
  return { padding: "0 12px", borderRadius: 10, border: `1px solid ${r.bd}`, backgroundColor: `color-mix(in srgb, ${r.tint} 45%, ${PANEL})`, color: INK, fontSize: 12.5, lineHeight: 1.5,
    "& .MuiAlert-icon": { color: r.mark, opacity: 1, fontSize: "inherit", height: NOTE_LINE, alignItems: "center", padding: 0, marginRight: 9 },
    "& .MuiAlert-message": { padding: "8px 0", flex: "1 1 auto", overflowWrap: "anywhere" },
    "& .MuiAlert-action": { height: NOTE_LINE, alignItems: "center", padding: "0 0 0 12px", marginRight: -6 } }; };
// ...AND A SMALL NOTICE AT THE FOOT OF THE PAGE (MuiSnackbar) IS TOLD THE SAME WAY: its sign before its words, on their first line. `kind`: a note's four, or a role and a line icon of its own
export const noticed = (kind, words, icon = null) => <span style={{ display: "flex", alignItems: "flex-start", gap: 9 }}>
  <span aria-hidden="true" style={{ display: "flex", alignItems: "center", justifyContent: "center", width: 17, height: 19, flexShrink: 0, color: (ROLES[NOTE_ROLE[kind] || kind] || ROLES.muted).mark }}>{icon || SIGNS[kind]}</span>
  <span style={{ minWidth: 0, lineHeight: "19px", overflowWrap: "anywhere" }}>{words}</span></span>;

// HOW FAR ALONG (MuiLinearProgress): one thin rounded track in the inset's shade - see-through, so it shows on an inset panel too - and one slate fill that glides
// to its place. Never sized where it is drawn. With motion turned down it stands: a known share at once, an unknown one as a full quiet line
export const TRACK = `color-mix(in srgb, ${FAINT} 22%, transparent)`;
const along = { root: { height: 4, borderRadius: 4, flexShrink: 0, backgroundColor: TRACK }, bar: { borderRadius: 4 },
  bar1Determinate: { transition: "transform .4s cubic-bezier(.2,.7,.2,1), background-color .25s ease", "@media (prefers-reduced-motion: reduce)": { transition: "none" } },
  bar1Indeterminate: { "@media (prefers-reduced-motion: reduce)": { animation: "none", left: 0, right: 0, opacity: 0.45 } },
  bar2Indeterminate: { "@media (prefers-reduced-motion: reduce)": { display: "none" } } };

// A BOX TO TYPE IN OR PICK FROM (MuiOutlinedInput): Material's own stood in stock gray, near-black under the pointer and a thick line once typed in. One hairline
// at every state, so nothing moves - warm, a step deeper under the pointer, slate while it is typed in, the app's red where the entry is wrong
const CONTROL_EDGE = `color-mix(in srgb, ${FAINT} 76%, ${PANEL})`;
const LINE = ".MuiOutlinedInput-notchedOutline", IDLE = ":not(:where(.Mui-focused, .Mui-error, .Mui-disabled))";
const box = { root: { [`&:hover${IDLE} ${LINE}`]: { borderColor: FAINT }, "@media (hover: none)": { [`&:hover${IDLE} ${LINE}`]: { borderColor: CONTROL_EDGE } },
  [`&.Mui-focused ${LINE}`]: { borderWidth: 1 }, [`&.Mui-disabled ${LINE}`]: { borderColor: BORDER } }, notchedOutline: { borderColor: CONTROL_EDGE } };

// A TICK AND A CHOICE (MuiCheckbox, MuiRadio), beside the switch: a soft-cornered box and a ring, one hairline at rest, slate once on, the tick thin and in the
// page's own colour. Drawn on whole pixels at the small size. The room of a press is Material's own; the keyboard's ring goes round the mark, as the switch's does
const markOf = (kids) => <SvgIcon>{kids}</SvgIcon>, EMPTY = { fill: "none", stroke: "currentColor", strokeWidth: 1.2 };
const full = (d) => markOf(<><rect x="3.6" y="3.6" width="16.8" height="16.8" rx="4.8" /><path d={d} fill="none" stroke={PANEL} strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" /></>);
const TICK = { icon: markOf(<rect x="4.2" y="4.2" width="15.6" height="15.6" rx="4.2" {...EMPTY} />), checkedIcon: full("M8.1 12.3l2.7 2.7 5.1-5.7"), indeterminateIcon: full("M8.3 12h7.4") };
const CHOICE = { icon: markOf(<circle cx="12" cy="12" r="7.8" {...EMPTY} />), checkedIcon: markOf(<><circle cx="12" cy="12" r="7.8" {...EMPTY} /><circle cx="12" cy="12" r="4.2" /></>) };
const picked = (round) => ({ color: CONTROL_EDGE,
  "@media (hover: hover)": { "&:hover:not(:where(.Mui-checked, .MuiCheckbox-indeterminate, .Mui-disabled))": { color: FAINT } },
  "&.Mui-focusVisible": { outline: "none", "& .MuiSvgIcon-root": { outline: `2px solid ${BRAND.ink}`, outlineOffset: -1, borderRadius: round } } });

export const createAppTheme = (mode = "light") => createTheme({
  palette: {
    mode,
    // MUI calculates alpha/contrast from these: use real colours here, CSS vars in the views.
    background: { default: mode === "dark" ? DARK.canvas : "#f6f4f1", paper: mode === "dark" ? DARK.panel : "#fffdfb" },
    primary: { main: mode === "dark" ? DARK.link : ACCENT, contrastText: mode === "dark" ? DARK.canvas : "#fff" },
    secondary: { main: mode === "dark" ? DARK.success : ACCENT2 },
    // ...what is wrong or takes something away: the app's red, never Material's stock one - its words lighter in the dark, its filled press the same in both
    error: { main: mode === "dark" ? DARK.danger : RED.fill, dark: RED.deep, contrastText: RED.words },
    text: { primary: mode === "dark" ? DARK.text : "#262521", secondary: mode === "dark" ? DARK.secondary : "#4d4a43" },
    divider: mode === "dark" ? DARK.border : "#e1dcd5",
  },
  typography: {
    fontFamily: "'IBM Plex Sans', 'Segoe UI', system-ui, sans-serif",
    // THREE REAL WEIGHTS (2026-10-06): the page loads Plex at 400-600, and 650-900 were asked for ~130 times - the browser
    // smeared 700 thicker to fake them, which is what read as "not clear font"
    fontWeightBold: 600,
    fontSize: 12.5,
    body2: { fontSize: 12.5 },
    caption: { fontSize: 11 },
    subtitle2: { fontSize: 12.5 },
    // ...AND NO SHOUTING (the design walk, 2026-11-20: all-caps headings - "SKILLS - WHAT THIS CONNECTION DOES FOR US"): an overline is a
    // small heading in the app's own words and case, never capitals spaced out
    overline: { textTransform: "none", letterSpacing: 0, fontWeight: 600, fontSize: 12, lineHeight: 1.6 },
  },
  shape: { borderRadius: 8 },
  components: {
    MuiCssBaseline: { styleOverrides: {
      ':root[data-theme="dark"]': darkVariables,
      // Windows paints a classic scrollbar - arrow buttons and all - on every box that can
      // scroll, and a box that overflows by a pixel shows up as a pair of stray arrows at
      // its edge. Thin, arrowless, the app's own colour, everywhere; nothing else changes.
      // Chromium ignores the ::-webkit-scrollbar rules once scrollbar-width is set, so the
      // standard property is for Firefox only; Edge and Chrome take the webkit rules below. SO NO BOX SETS ITS OWN `thin`: the chat did, and wore
      // the browser's gray bar with its arrows beside the app's own (2026-12-26). A box that shows no bar at all says `none`
      "@supports not selector(::-webkit-scrollbar)": { "*": { scrollbarWidth: "thin", scrollbarColor: "var(--tq-scrollbar, #d3ccc1) transparent" } },
      "b, strong": { fontWeight: 600 },
      "*::-webkit-scrollbar": { width: 8, height: 8 },
      "*::-webkit-scrollbar-thumb": { backgroundColor: "var(--tq-scrollbar, #d3ccc1)", borderRadius: 8 },
      "*::-webkit-scrollbar-track": { background: "transparent" },
      "*::-webkit-scrollbar-button": { display: "none", width: 0, height: 0 },
      "*::-webkit-scrollbar-corner": { background: "transparent" },
      // NOTHING SCROLLS THE PAGE SIDEWAYS: a tooltip near the edge of a phone ran 200px off it and the whole app panned (2026-10-19 UI walk)
      "html, body": { overflowX: "clip" },
      "@keyframes tq-late": { from: { opacity: 0 }, to: { opacity: 1 } },
    } },
    // A SPINNER IS FOR A REAL WAIT (2026-12-25): every page's flashed for a few hundredths of a second before its rows. It holds its place at
    // once and is seen only where the answer has not come in a quarter of one
    MuiCircularProgress: { styleOverrides: { indeterminate: { "& .MuiCircularProgress-svg": { animation: "tq-late 120ms ease-out 250ms both" } } } },
    MuiPaper: { styleOverrides: { root: { backgroundImage: "none", border: `1px solid ${BORDER}`, boxShadow: "none" } } },
    MuiButton: {
      styleOverrides: {
        // A BUTTON IS ONE LINE. Two causes, both shut here rather than per button: its label
        // wrapping, and flex squeezing it narrower than its own words in a row that has a
        // greedy neighbour (the owner, 2026-09-18: "i hate 2 line buttons ... check every
        // button"). A label too long for its room is a label to shorten, not to fold.
        root: { textTransform: "none", fontWeight: 600, fontSize: 12.5, borderRadius: 8,
          whiteSpace: "nowrap", flexShrink: 0 },
        contained: ({ theme, ownerState }) => ({
          boxShadow: "none", "&:hover": { boxShadow: RISE },
          ...(ownerState.color === "error" ? { backgroundColor: RED.fill } : {}),
          "&.Mui-disabled:is([aria-busy=true], :has(.MuiCircularProgress-root))": {
            backgroundColor: theme.palette[ownerState.color]?.main, color: theme.palette[ownerState.color]?.contrastText,
          },
        }),
      },
    },
    MuiChip: { styleOverrides: { root: { fontWeight: 600 } } },
    MuiTextField: { defaultProps: { size: "small" } },
    MuiSelect: { defaultProps: { size: "small" } },
    MuiOutlinedInput: { styleOverrides: box },
    MuiCheckbox: { defaultProps: { ...TICK, disableRipple: true }, styleOverrides: { root: picked(6) } },
    MuiRadio: { defaultProps: { ...CHOICE, disableRipple: true }, styleOverrides: { root: picked("50%") } },
    // a tooltip is a mouse's hint: on a touch screen a tap opened it over the drawer it had just opened, and it stayed (2026-10-19 UI walk)
    // - a finger gets the same words on a long press instead (touchHint.js)
    // ...and it stays on the screen: placed "right" of a full-width row on a phone, it ran 200px off the edge and the page panned. Let it
    // slide back across its row rather than leave the screen
    // ...ONE HINT: a plain element's `title` is said in this same bubble after the same short rest (touchHint.js), never in the browser's own box
    MuiTooltip: { defaultProps: { disableTouchListener: true, enterDelay: 300, enterNextDelay: 60,
      slotProps: { popper: { modifiers: [{ name: "preventOverflow", options: { altAxis: true, tether: false, padding: 8 } }] } } },
      styleOverrides: { tooltip: { ...HINT, ...Object.fromEntries([["bottom", "Top"], ["top", "Bottom"], ["left", "Right"], ["right", "Left"]].map(([side, m]) => [`.MuiTooltip-popper[data-popper-placement*="${side}"] &`, { [`margin${m}`]: GAP }])) } } },
    MuiDialog: {
      styleOverrides: {
        // ...its edge is its own: 4px of padding kept a head's rule and a foot's band from reaching the side (the search box, 2026-12-25)
        paper: { borderRadius: 16, border: `1px solid ${LIFT_EDGE}`, boxShadow: LIFT_HIGH, animation: "tq-lift-in .18s cubic-bezier(.2,.7,.2,1)" },
      },
      defaultProps: { transitionDuration: { enter: 160, exit: 110 }, slotProps: { backdrop: { sx: { backgroundColor: SCRIM, backdropFilter: "blur(2px)" } } } },
    },
    // ONE TITLE FOR EVERY DIALOG: 15px, on the same line, above the same gap - never sized where it is drawn (14.5, 15, 15.5 and 17 were, 2026-12-25)
    MuiDialogTitle: { styleOverrides: { root: { fontSize: 15, fontWeight: 600, lineHeight: 1.4, padding: "18px 24px 6px" } } },
    MuiDrawer: {
      styleOverrides: { paper: { boxShadow: LIFT_SIDE, borderTopLeftRadius: 16, borderBottomLeftRadius: 16 } },
      defaultProps: { slotProps: { backdrop: { sx: { backgroundColor: SCRIM, backdropFilter: "blur(2px)" } } } },
    },
    // WHAT OPENS OVER THE PAGE STANDS OVER IT, one way: a menu and a pop-over alike get one corner, one edge and one shadow (a pop-over had none, and in the
    // dark its fill is the page's own - it read as part of what it covered, 2026-12-25), and are there in a blink
    MuiPopover: { defaultProps: { transitionDuration: { enter: 140, exit: 90 } },
      styleOverrides: { paper: { borderRadius: 10, border: `1px solid ${LIFT_EDGE}`, boxShadow: LIFT } } },
    // ...a menu's lines: one size, an even row, the pointed-at one a soft inset band, the chosen one the brand's tint. "&&": a line sized where it is drawn
    // (12, 12.5, 13 and 14.3px stood in one app) still reads as every other, greyed ones too; a heading or a count (data-tq-menu-note) keeps its own
    MuiMenu: { defaultProps: { transitionDuration: { enter: 140, exit: 90 } }, styleOverrides: { list: { padding: 4 } } },
    MuiAutocomplete: { styleOverrides: { paper: { borderRadius: 10, border: `1px solid ${LIFT_EDGE}`, boxShadow: LIFT, fontSize: 12.5 }, listbox: { padding: 4 }, option: { borderRadius: 6 } } },
    MuiMenuItem: { styleOverrides: { root: { borderRadius: 6, paddingLeft: 10, paddingRight: 10, "&&:not([data-tq-menu-note])": { fontSize: 12.5 },
      "&.Mui-selected, &.Mui-selected:hover": { backgroundColor: BRAND.tint },
      "&.Mui-selected.Mui-focusVisible": { backgroundColor: `color-mix(in srgb, ${BRAND.tint} 88%, ${INK})` } } } },
    MuiAlert: { defaultProps: { iconMapping: SIGNS }, styleOverrides: { root: note } },
    // ONE SWITCH: a pill with its knob inside it, never Material's thin line under a big one. Its room is the one it had (40 by 24), so a press lands as before;
    // a colour given where it is drawn (viewSpec.css) is the pill's. The keyboard's ring goes round the pill: round the knob it was slate on slate
    MuiSwitch: { defaultProps: { size: "small", disableRipple: true }, styleOverrides: {
      root: { width: 40, height: 24, padding: 3, ".MuiFormControlLabel-labelPlacementEnd > &": { marginRight: 5 }, "& .MuiSwitch-switchBase": { padding: 5 }, "& .MuiSwitch-thumb": { width: 14, height: 14 } },
      switchBase: ({ theme }) => ({ "&:hover, &.Mui-checked:hover": { backgroundColor: "transparent" }, "&.Mui-focusVisible": { outline: "none" },
        "&.Mui-focusVisible + .MuiSwitch-track": { outline: `2px solid ${BRAND.ink}`, outlineOffset: 1 },
        "&.Mui-checked": { transform: "translateX(16px)" },
        "&.Mui-checked .MuiSwitch-thumb": { backgroundColor: theme.palette.primary.contrastText },
        "&.Mui-checked + .MuiSwitch-track": { backgroundColor: theme.palette.primary.main, opacity: 1 },
        "&.Mui-disabled .MuiSwitch-thumb": { opacity: 0.75 }, "&.Mui-disabled + .MuiSwitch-track": { opacity: 0.4 },
        "@media (prefers-reduced-motion: reduce)": { "&, & + .MuiSwitch-track": { transition: "none" } } }),
      thumb: { boxShadow: PICKED, backgroundColor: mode === "dark" ? FAINT : PANEL },
      track: { borderRadius: 9, opacity: 1, backgroundColor: `color-mix(in srgb, ${FAINT} 42%, ${PANEL})` },
    } },
    MuiLinearProgress: { styleOverrides: along },
    // the hand-raise toast: MUI's default is a black bar, the one thing on the screen not from
    // this palette. Paper, ink, a hairline and a soft shadow - a note left on the desk, not a siren
    MuiSnackbarContent: { styleOverrides: { root: { backgroundColor: PANEL, color: INK, border: `1px solid ${LIFT_EDGE}`,
      boxShadow: LIFT, borderRadius: 10, fontSize: 12.5, fontWeight: 500, maxWidth: 520,
      // ...no wider than what it says: "Saved" stood in a box made for a sentence
      "@media (min-width:600px)": { minWidth: 0 } } } },
  },
});

export const theme = createAppTheme();

export const mono = { fontFamily: "'IBM Plex Mono', 'Cascadia Code', Consolas, monospace" };
// ...and the app's own face, for words to the owner set inside a mono surface (the browser pane's hand-over - design round 5, 2026-11-19)
export const sans = { fontFamily: "'IBM Plex Sans', 'Segoe UI', system-ui, sans-serif" };
// Compact modern select styling, shared by the detail-header dropdowns and the hand-off form.
export const selSx = { fontSize: 12.5, bgcolor: "var(--tq-panel, #fff)", borderRadius: 2 };
export const card = { bgcolor: PANEL, border: `1px solid ${BORDER}`, borderRadius: 2, p: 1.5,
  boxShadow: REST };
// Double-border frame: a soft gray mat around a white card (layered, Linear/Arc-style).
// Use for the big detail surfaces - review panel, task detail - so they read as raised.
export const frame = { p: 0.75, bgcolor: "var(--tq-inset, #eae5dd)", border: "1px solid var(--tq-border, #dad4cb)", borderRadius: 3,
  boxShadow: "0 14px 44px rgba(38,37,33,.12)" };
// THE TASK CARD'S TWO PIECES (the cleanup, 2026-10-06). A LABEL is sentence case at the small size, never 9px spaced-out
// capitals - those read as noise, not as structure. A STEP is a section of the one card, divided by a hairline, never a
// bordered card inside a card.
export const label = { fontSize: 12, fontWeight: 500, color: FAINT, letterSpacing: 0, textTransform: "none", lineHeight: 1.4 };
export const step = { bgcolor: "transparent", border: 0, borderRadius: 0, boxShadow: "none", borderTop: `1px solid ${BORDER}` };
export const frameInner = { bgcolor: PANEL, border: `1px solid ${BORDER}`, borderRadius: 2.25, overflow: "hidden" };

export const hoverable = {
  transition: "box-shadow .15s, border-color .15s",
  "&:hover": { borderColor: "var(--tq-border, #d8cfbe)", boxShadow: RISE, cursor: "pointer" },
};
// Feed entrance: quiet slide-up fade, staggered per row by animationDelay at the call site.
export const fadeIn = {
  "@keyframes thubFadeIn": { from: { opacity: 0, transform: "translateY(6px)" }, to: { opacity: 1, transform: "none" } },
  animation: "thubFadeIn .35s ease both", "@media (prefers-reduced-motion: reduce)": { animation: "none" },
};
// Something at work: the one slow breath (tq-breathe, appTheme.css), still for anyone who asked for less motion
export const breathe = { animation: "tq-breathe 1.6s ease-in-out infinite", "@media (prefers-reduced-motion: reduce)": { animation: "none" } };

// Muted segmented-pill color pairs - the Timeline filter treatment, shared by every tab.
// the old names (amber/teal/green/gray/red/purple) said what a pill LOOKED like, which is how
// "in progress" ended up wearing the needs-you red. These say what it MEANS.
const pill = (r) => ({ bg: ROLES[r].tint, fg: ROLES[r].ink, bd: ROLES[r].bd });
export const PILL_COLORS = {
  // `pick` carries NO meaning: it is "this is the filter you have selected", for controls that
  // choose a SUBSET rather than report a state. Source-kind filters (code, boards, alerts) are
  // that: giving them state colours said an alerts feed was failing and a code feed was busy.
  pick: { bg: "var(--tq-tint-neutral, #e6e0d5)", fg: "var(--tq-text, #33302a)", bd: "var(--tq-border, #d3cabb)" },
  you: pill("you"), working: pill("working"), handled: pill("handled"),
  done: pill("done"), info: pill("info"), gray: pill("muted"), bad: pill("bad"),
  // kept so nothing breaks mid-rename, but pointed at the right meaning
  amber: pill("you"), teal: pill("working"), green: pill("done"), red: pill("bad"), purple: pill("working"),
};
