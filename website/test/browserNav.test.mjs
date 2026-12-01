// THE OWNER, 2026-12-01: the task's browser view is a regular browser on the same Chrome the agent drives - Back, Forward, Reload, its real
// tabs, its real address - and a web link in the chat opens there, never in a framed preview with "Open in browser" (his own Chrome, which
// neither Taskuary nor the agent sees). Nothing is drawn over the chat when nothing waits on him in the browser, and a search pick's open
// says it brings its item back by itself, never by a clock.
import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import btns from "../../taskuary/buttons.json" with { type: "json" };

const src = (f) => fs.readFileSync(new URL(`../src/${f}`, import.meta.url), "utf8");

test("the view's bar drives the real Chrome: Back, Forward, Reload, a tab closed or opened", () => {
  const pane = src("BrowserPane.jsx");
  assert.match(pane, /api\.post\(`\/api\/terminals\/\$\{sid\}\/browser\/nav`, \{ act, tab: t\?\.id \|\| "", url: t\?\.url \|\| "" \}\)/);
  for (const act of ["back", "forward", "reload"]) {
    assert.match(pane, new RegExp(`\\["${act}", \\w+Icon\\]`), `${act} is on the bar`);
    assert.ok(btns.verbs[`browser_${act}`]?.label, `${act}'s words are buttons.json's`);
  }
  assert.match(pane, /onClick=\{\(e\) => \{ e\.stopPropagation\(\); nav\("close", t\); \}\}/, "each tab closes by its x");
  assert.match(pane, /onClick=\{\(\) => nav\("new"\)\}/, "a new tab by +");
  assert.match(pane, /value=\{typed \?\? /, "the address bar shows the real address until he types over it");
  assert.doesNotMatch(pane, /Take over to switch to this tab/, "a tab is his to switch, as in any browser");
});

test("a web link in the chat opens in the task's own browser; the framed preview and its Open in browser are gone", () => {
  const md = src("md.jsx");
  assert.doesNotMatch(md, /LinkDialog|LinkPopups|<iframe|Open in browser/);
  assert.match(md, /api\.post\(`\/api\/tasks\/\$\{tid\}\/browser\/open`, \{ url \}/);
  assert.match(md, /else if \(web\) \{ e\.preventDefault\(\);[^}]*browse\(String\(href\)\.trim\(\)\)/);
  assert.match(src("GeneralWorkspace.jsx"), /<TaskLinks tid=\{task\.TaskId\}>/, "every link in the task's chat");
});

test("nothing is drawn over the chat when nothing waits on him in the browser", () => {
  const tv = src("TerminalView.jsx");
  assert.doesNotMatch(tv, /Nothing waits on you in the browser/);
  assert.match(tv, /const closedLine = !!sid && !quiet && /);
  assert.match(tv, /\(need && readFor === handed\.current \|\| mine\) && showsBrowser/, "a page he opened from the chat is shown until he folds it");
});

test("a search pick's own open carries back: true - no clock", () => {
  const se = src("SearchEverything.jsx"), av = src("AssistantView.jsx"), fv = src("FeedView.jsx");
  assert.doesNotMatch(se, /PICK_MS|tookSearchPick|picked = Date\.now\(\)/);
  assert.match(se, /export const PICK = \{ back: true \};/);
  assert.match(se, /onOpenTask\?\.\(h\.tid, h, PICK\)/);
  assert.match(se, /onOpenMessage\?\.\(h\.mid, h, PICK\)/);
  assert.match(fv, /onPress\(tid, h, o\)/); assert.match(fv, /\{ quiet: true, \.\.\.o \}/);
  assert.doesNotMatch(av, /tookSearchPick/);
  assert.match(av, /walkRoute === "open" && body\.key && body\.back \? \{ back: true \} : \{\}/);
  assert.match(av, /surface\(key, asUser \|\| null, null, false, "next", back \? \{ back: true \} : null\)/);
});
