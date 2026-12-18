// A COMMAND, A QUERY, A SCRIPT IS DRAWN WHOLE (the owner, 2026-12-04: "there was a scroll bar with a query that was cut off"): wrapped where
// it meets the card's edge, never a sideways scroll bar that hides its end, and in full - never a scroller of its own inside the chat's (the
// real-data audit, 2026-12-08: a held query stood in a 560 px box over a second scrollbar). ONE look for every card that shows code, the same
// while it waits and once settled
export const CODE_ROWS = 28;                       // ...the rows a box that can be typed into grows to (a box he types in scrolls, as any does)
export const CODE_WRAP = { whiteSpace: "pre-wrap", overflowWrap: "anywhere", wordBreak: "break-word" };
// ...AND ONE RULE BOUNDS EVERY CARD'S HEIGHT, EVERY KIND (the owner, 2026-12-09: "all cards are the same code why are they different?" - a routine's
// card stood 355 x 8101 px, another held 1526 px of words in a 359 px scroller of its own): a field longer than FOLD.rows folds to its first
// FOLD.shown lines, its whole a click away (Artifact FoldPress); opened, it stands whole and grows as he types - never a scroller inside a card
export const FOLD = { rows: 24, shown: 3, cols: 90 };
export const foldRows = (text) => String(text ?? "").split("\n").reduce((n, l) => n + Math.max(1, Math.ceil(l.length / FOLD.cols)), 0);
export const folds = (text) => foldRows(text) > FOLD.rows;
export const FOLDED = { display: "-webkit-box", WebkitLineClamp: FOLD.shown, WebkitBoxOrient: "vertical", overflow: "hidden" };
// ...AND WHAT A FORMATTER COULD LAY OUT IS SAID WITHOUT LOADING ONE (prettyCode.js comes at his press): by the language its card names, or by
// source that opens as a script or as JSON does - structure, read the same way the formatter picks its road
export const SQL_DIALECTS = { mssql: "transactsql", sqlserver: "transactsql", postgres: "postgresql", postgresql: "postgresql", mysql: "mysql", sqlite: "sqlite", sql: "sql" };
export const isScript = (raw, lang) => ["js", "javascript", "json", "typescript", "ts"].includes(lang) || /^\s*(?:function\s+\w+\s*\(|(?:const|let|var)\s+\w+\s*=)/.test(raw);
export const isJson = (raw) => /^\s*[\[{]/.test(raw);
export const canPretty = (source, language = "") => { const raw = String(source ?? ""), lang = String(language).toLowerCase();
  return !!raw.trim() && raw.length <= 100000 && (Object.hasOwn(SQL_DIALECTS, lang) || isScript(raw, lang) || isJson(raw)); };
