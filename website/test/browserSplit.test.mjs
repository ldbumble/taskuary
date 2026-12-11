import test from "node:test";
import assert from "node:assert/strict";
import {
  DEFAULT_RATIO, linkOpener,
  clampRatio,
  fitFrame,
  keyMessage, isPaste, pasteMessages,
  paneFolded, paneLayout,
  mayShape,
  mouseMessage,
  parseMessage,
  ratioFromPointer,
  shortUrl,
  showsBrowser, pageShown, paneRead,
  toPage,
  viewportFor,
  viewportMoved,
  viewOnScreen,
  heldOn, pressable, pageBars, moved, tabList,
  isTurn,
  askPlaceholder,
  wheelMessage,
  pageOpen, pageWhy,
} from "../src/browserSplit.js";
import { proposalPresentation } from "../src/reviewProposal.js";

test("the split stays between a third and four fifths, and defaults when unset", () => {
  assert.equal(clampRatio(0.58), 0.58);
  assert.equal(clampRatio(0.1), 0.3);
  assert.equal(clampRatio(0.95), 0.8);
  assert.equal(clampRatio(NaN), DEFAULT_RATIO);
});

test("dragging the handle sets the browser's share from the pointer's place across the slot", () => {
  assert.equal(ratioFromPointer(400, 0, 1000), 0.6);        // pointer at 40%: terminal 40, browser 60
  assert.equal(ratioFromPointer(950, 0, 1000), 0.3);        // past the minimum: pinned
  assert.equal(ratioFromPointer(100, 0, 0), DEFAULT_RATIO);
});

test("a frame is letterboxed whole into its box, never cropped or stretched", () => {
  assert.deepEqual(fitFrame(1280, 720, 640, 640), { x: 0, y: 140, w: 640, h: 360, scale: 0.5 });
  assert.deepEqual(fitFrame(1280, 720, 1000, 360), { x: 180, y: 0, w: 640, h: 360, scale: 0.5 });
  assert.equal(fitFrame(0, 0, 100, 100).scale, 0);
});

test("a pointer on the canvas maps back to page pixels, and the margin is nowhere", () => {
  const fit = fitFrame(1280, 720, 640, 640);
  assert.deepEqual(toPage(320, 320, fit), { x: 640, y: 360 });
  assert.equal(toPage(10, 10, fit), null);                  // on the letterbox above the page
  assert.equal(toPage(10, 10, null), null);
});

test("mouse and wheel events become CDP input at page coordinates", () => {
  const fit = fitFrame(1280, 720, 640, 640);
  assert.deepEqual(mouseMessage("mousedown", { offsetX: 320, offsetY: 320, button: 0 }, fit),
    { type: "input_mouse", eventType: "mousePressed", x: 640, y: 360, button: "left", clickCount: 1, modifiers: 0 });
  assert.equal(mouseMessage("mousemove", { offsetX: 320, offsetY: 320, button: 0 }, fit).clickCount, 0);
  assert.equal(mouseMessage("mousedown", { offsetX: 1, offsetY: 1, button: 0 }, fit), null);
  assert.equal(mouseMessage("dblclick", { offsetX: 320, offsetY: 320, button: 0 }, fit), null);
  const w = wheelMessage({ offsetX: 320, offsetY: 320, deltaY: 120, shiftKey: true }, fit);
  assert.equal(w.eventType, "mouseWheel"); assert.equal(w.deltaY, 120); assert.equal(w.modifiers, 8);
});

test("keystrokes carry text for printable keys and Enter, none for chords and specials", () => {
  assert.deepEqual(keyMessage("keydown", { key: "a", code: "KeyA" }),
    { type: "input_keyboard", eventType: "keyDown", key: "a", code: "KeyA", modifiers: 0, text: "a", windowsVirtualKeyCode: 65, nativeVirtualKeyCode: 65 });
  // the editing keys run off the Windows key code in Chrome - without it Backspace did nothing (2026-11-03)
  for (const [key, vk] of [["Backspace", 8], ["Delete", 46], ["Tab", 9], ["ArrowLeft", 37], ["ArrowRight", 39], ["Home", 36], ["End", 35]]) {
    const m = keyMessage("keydown", { key, code: key });
    assert.equal(m.eventType, "rawKeyDown"); assert.equal(m.windowsVirtualKeyCode, vk, key); assert.equal(m.text, undefined);
    assert.equal(keyMessage("keyup", { key, code: key }).windowsVirtualKeyCode, vk);
  }
  const all = keyMessage("keydown", { key: "a", code: "KeyA", ctrlKey: true });
  assert.equal(all.windowsVirtualKeyCode, 65); assert.equal(all.modifiers, 2);
  assert.equal(keyMessage("keydown", { key: "Enter", code: "Enter" }).windowsVirtualKeyCode, 13);
  assert.ok(isPaste({ key: "v", ctrlKey: true }) && isPaste({ key: "V", metaKey: true }) && !isPaste({ key: "v" }));
  // ...a paste goes in as a paste: the words inserted once (a user box that reads its keys took no keyDowns with no keyUp), a line break an Enter
  assert.deepEqual(pasteMessages("a\r\nb").map((m) => [m.type, m.eventType || "", m.text || ""]),
    [["input_text", "", "a"], ["input_keyboard", "keyDown", "\r"], ["input_keyboard", "keyUp", ""], ["input_text", "", "b"]]);
  assert.deepEqual(pasteMessages("alex.doyle@northwind.example"), [{ type: "input_text", text: "alex.doyle@northwind.example" }]);
  // a password's shifted symbols and capitals go in as typed: the character is the key's own, Shift rides only in the modifiers (2026-11-04)
  for (const [key, code, keyCode] of [["!", "Digit1", 49], ["@", "Digit2", 50], ["&", "Digit7", 55], ["Z", "KeyZ", 90], ["~", "Backquote", 192], ['"', "Quote", 222]]) {
    const m = keyMessage("keydown", { key, code, keyCode, shiftKey: true });
    assert.equal(m.text, key, key); assert.equal(m.modifiers, 8); assert.equal(m.windowsVirtualKeyCode, keyCode);
  }
  assert.equal(pasteMessages("P@ss!w0rd#$%^&*()").map((m) => m.text).join(""), "P@ss!w0rd#$%^&*()");
  assert.equal(keyMessage("keydown", { key: "a", code: "KeyA", ctrlKey: true }).text, undefined);
  assert.equal(keyMessage("keydown", { key: "Enter", code: "Enter" }).text, "\r");
  // ...and as a key that types: Chrome drops a rawKeyDown's text, so Enter in a password box sent no form
  assert.equal(keyMessage("keydown", { key: "Enter", code: "Enter" }).eventType, "keyDown");
  assert.equal(keyMessage("keydown", { key: "Tab", code: "Tab" }).eventType, "rawKeyDown");
  assert.equal(keyMessage("keyup", { key: "a", code: "KeyA" }).eventType, "keyUp");
  assert.equal(keyMessage("keypress", { key: "a", code: "KeyA" }), null);
});

test("frames parse into something drawable; other messages pass through; junk is dropped", () => {
  const f = parseMessage(JSON.stringify({ type: "frame", seq: 3, data: "AAAA", metadata: { deviceWidth: 800, deviceHeight: 600, timestamp: 5 } }));
  assert.deepEqual(f, { type: "frame", seq: 3, src: "data:image/jpeg;base64,AAAA", w: 800, h: 600, at: 5 });
  assert.deepEqual(parseMessage('{"type":"url","url":"https://a.test/"}'), { type: "url", url: "https://a.test/" });
  assert.equal(parseMessage("not json"), null);
  assert.equal(parseMessage("42"), null);
});

test("urls are shown without scheme, cut in the middle when long", () => {
  assert.equal(shortUrl("https://login.vendor.example/home/userLogin.xhtml"), "login.vendor.example/home/userLogin.xhtml");
  assert.equal(shortUrl("https://a.test/"), "a.test");
  assert.equal(shortUrl(""), "");
  const long = shortUrl(`https://a.test/${"x".repeat(200)}`, 40);
  assert.ok(long.length <= 41 && long.includes("…"));
});

// THE AGENT'S OWN FILE IN ITS BROWSER IS NAMED, never shown as a disk path (the stress test, 2026-11-02: the chip read
// "browser · file:///C:/Users/<you>/.taskuary/scratch/...")
test("a page the agent opened from disk is its file's name, never the path to it", () => {
  assert.equal(shortUrl("file:///C:/Users/alex/.taskuary/scratch/outputs/TQ-0001/desk%20plan.svg"), "file · desk plan.svg");
  assert.equal(shortUrl("file:///home/alex/out/notes.html#top"), "file · notes.html");
  assert.equal(shortUrl("FILE:///C:/a/b/"), "file · b");
  assert.doesNotMatch(shortUrl(`file:///C:/Users/alex/${"deep/".repeat(30)}report.html`, 28), /Users|C:|\//);
});

// ONE LAYOUT FOR EVERY SLOT (the design loop, 2026-11-20): the same hand-over drew as a chip on a coding task (layoutFor: chip under 700/560,
// the view stacked over the chat) and a split on a chat task (quietLayout: chip under 420)
test("one rule lays out every pane: nothing, the view beside the chat, folded by his Fold, a chip only at a phone's width", () => {
  assert.equal(paneLayout(1200, false), "none");
  for (const w of [0, 420, 555, 600, 700, 900, 1400]) assert.equal(paneLayout(w, true), "split", `${w}px is beside the chat`);
  assert.equal(paneLayout(390, true), "chip");
  assert.equal(paneLayout(900, true, true), "folded");
  assert.equal(paneLayout(390, true, true), "chip", "a phone's width is the chip, folded or not");
  assert.ok(viewOnScreen("split") && !viewOnScreen("chip") && !viewOnScreen("folded") && !viewOnScreen("none"));
});

test("what waits on the view: a held act of THIS browser, and the agent's hand-over", () => {
  const row = (p, id = 7) => ({ ReviewId: id, DraftText: JSON.stringify(p) });
  const act = { action: "browser_act", sid: "s1", command: "agent-browser click @e7", what: 'press "Register" on events.trainly.example',
    site: "trainly.example", url: "https://events.trainly.example/r", why: "it can't be undone" };
  assert.deepEqual(heldOn(row(act), "s1"), { id: 7, what: act.what, site: act.site, url: act.url, why: act.why });
  assert.equal(heldOn(row(act), "s2"), null, "another session's act stays on its card");
  assert.equal(heldOn(row({ ...act, action: "shell_act" }), "s1"), null, "a shell step is not the browser's");
  assert.equal(heldOn({ ReviewId: 1, DraftText: "not json" }, "s1"), null);
  assert.equal(heldOn(row({ ...act, what: "" }), "s1").what, act.command);
  assert.ok(isTurn({ ask: "turn" }));
  assert.ok(!isTurn({ ask: "signin", site: "bank.example" }) && !isTurn({ ask: "question" }) && !isTurn(null));
});

test("the view's Approve line names only a card the chat draws for his press, and one bar stands at a time", () => {
  // walk 10 (2026-11-23): "Waits for your Approve in the chat" named a held sign-up for 15 minutes while the turn at work drew no card, and
  // stood stacked over his turn on another tab
  const working = { items: [{ id: "t:1", kind: "turn", state: "working", cards: [] }] };
  assert.deepEqual([...pressable(working)], [], "a turn at work draws no card: nothing to point at");
  const ended = { items: [{ id: "t:1", kind: "turn", state: "done", cards: [{ id: "r:7", review: 7, status: "pending" }, { id: "r:8", review: 8, status: "passed" }] },
    { id: "r:9", kind: "card", review: 9, status: "pending" }] };
  assert.deepEqual([...pressable(ended)].sort(), [7, 9], "a greyed card is no card to press");
  assert.deepEqual([...pressable(null)], []);
  // walk 22 (2026-11-25): the final Post of a card's browser road, held - it is that card's next press (`step`), so the view names it too
  assert.deepEqual([...pressable({ items: [{ id: "r:2", kind: "card", review: 2, status: "pending", step: { review: 4, what: "Publish your post" } }] })].sort(), [2, 4]);
  const held = [{ id: 7, what: "Submit the sign-up on RentScope" }];
  assert.deepEqual(pageBars({ ask: "turn" }, held), { turn: { ask: "turn" }, held: [] }, "his turn on the page stands alone");
  assert.deepEqual(pageBars(null, held), { turn: null, held });
});

test("the page is given the pane's shape, at a desktop width", () => {
  // 55% of the pane was black because a 16:9 render was fitted into a tall box (measured
  // 2026-09-14). Matching the SHAPE removes the bars; holding the WIDTH keeps the desktop layout.
  assert.deepEqual(viewportFor(860, 1060), { w: 1200, h: 1479 });   // narrow pane: width floors at 1200
  assert.deepEqual(viewportFor(1600, 800), { w: 1600, h: 800 });    // a wide pane keeps its own width
  // ...but a laptop's pane (under NARROW_PANE) gets 980: at 1200 a 540px pane drew the page at 45% (2026-10-25)
  assert.deepEqual(viewportFor(488, 605), { w: 980, h: 1215 });
  assert.equal(viewportFor(538, 347).w, 980);
  assert.equal(viewportFor(0, 600), null);
  assert.equal(viewportFor(600, 0), null);
  assert.ok(viewportFor(1200, 10).h >= 400, "never a slit: a floor keeps the page usable");
});

test("dragging the splitter does not re-lay-out Chrome for six pixels", () => {
  const was = { w: 1200, h: 1400 };
  assert.equal(viewportMoved(was, { w: 1200, h: 1410 }), false);
  assert.equal(viewportMoved(was, { w: 1200, h: 1460 }), true);
  assert.equal(viewportMoved(null, was), true, "the first measurement always lands");
  assert.equal(viewportMoved(was, null), false);
});

test("only a browser open on a page is shown: not one still starting, nor an empty tab (2026-11-04)", () => {
  assert.equal(showsBrowser(true, "https://fares.example/results"), true);
  assert.equal(showsBrowser(true, "file:///receipt.html"), true);         // a local file: its pane, folded to its chip by the server's fact (browserview.pane)
  assert.equal(showsBrowser(true, "about:blank"), false);                 // "no browser should open if we don't have a URL"
  assert.equal(showsBrowser(true, ""), false);
  assert.equal(showsBrowser(false, "https://fares.example/results"), false);   // closed, or still coming up
});

test("only the tab the owner is at shapes the page, so a phone tab cannot reshape the desktop's", () => {
  assert.equal(mayShape(false, true), true);
  assert.equal(mayShape(false, false), false);             // a background window's resize
  assert.equal(mayShape(false, false, true), true);        // a press in the pane, Take over, the window coming back
  assert.equal(mayShape(true, true, true), false);         // a hidden tab never does
});

test("an empty tab is not a page: the view folds to its chip until the agent opens one, or something waits on it", async () => {
  const { isBlankPage, waitsOnPage } = await import("../src/browserSplit.js");
  assert.equal(isBlankPage("about:blank"), true);
  assert.equal(isBlankPage(""), true);
  assert.equal(isBlankPage(" about:newtab"), true);
  assert.equal(isBlankPage("https://portal.example/login"), false);
  // "your turn - click the page and type" is for a wait ON the page - its hand-over or a sign-in - never a question asked in words
  assert.equal(waitsOnPage({ ask: "turn" }), true);
  assert.equal(waitsOnPage({ ask: "signin", site: "portal.example" }), true);
  assert.equal(waitsOnPage({ request_id: "571e07b97197", text: "First month free, or a price now?" }), false);
  assert.equal(waitsOnPage(null), false);
});

// A CHAT TASK'S BROWSER (the owner, 2026-11-05): drawn only when the owner has a part on the page, and then beside the chat
test("a chat task's browser shows only when the owner is needed, side by side", async () => {
  // ...whether he is needed is the server's answer (taskstate.needs_owner, tests/test_signin.py); the page lays it out
  const { paneShare, CHAT_SHARE } = await import("../src/browserSplit.js");
  for (const r of [0.3, 0.58, 0.8, NaN]) assert.ok(1 - paneShare(r) >= CHAT_SHARE - 1e-9 && paneShare(r) >= 0.3);
});

// THE BROWSER AUDIT, 2026-11-15: a step handed over on the page drew "Answer the agent's question..." in the box - it was no question
test("the box says what waits on him: a sign-in, a step on the page, or a question", () => {
  assert.equal(askPlaceholder(null), "");
  assert.equal(askPlaceholder({ ask: "signin", site: "bank.example" }), "Message the agent - never your password");
  assert.equal(askPlaceholder({ ask: "turn" }), "Your step is on the page - or tell the agent here…");
  assert.equal(askPlaceholder({ request_id: "q:1" }), "Answer the agent's question…");
});

// The owner's live app, 2026-11-29: "not acceptable? did not open?" - a step's card said "The page is open beside this card" over no page at
// all (its run and browser gone with a restart). Its words follow where the page is, and where it is not, the card offers Open the page.
test("a page step's card says the page is beside it only while it is, and offers Open the page where it is not", () => {
  const card = proposalPresentation({ Kind: "action", DraftText: JSON.stringify({ action: "page_step", request: "yourturn:1", what: "Pay the $500 deposit", site: "camp.example" }) });
  assert.equal(card.page, true, "its line is drawn as the page stands");
  assert.ok(!/open beside this card/.test(card.leadWhy || ""), "never a fixed claim that the page is open");
  const said = (page, fill = false) => { const w = pageWhy(fill, pageOpen(page)); return `${w.head}${pageOpen(page) ? "" : "[Open the page]"}${w.tail}`; };
  assert.equal(said({ gone: false, on: true }), "The page is open beside this card - do the step there, then press I'm done.");
  assert.equal(said({ gone: false, on: null }), "The page is open beside this card - do the step there, then press I'm done.", "while its view is read for the step");
  assert.equal(said({ gone: true, on: null }), "The page is not open on your screen - [Open the page], then do the step there and press I'm done.");
  assert.equal(said({ gone: false, on: false }), "The page is not open on your screen - [Open the page], then do the step there and press I'm done.", "folded or not drawn");
  assert.equal(said({ gone: true }, true), "The page is not open on your screen - [Open the page] and sign in there");
  assert.equal(said(null), "The page is open beside this card - do the step there, then press I'm done.", "no chat around it: as it always read");
});

// His live app, 2026-12-02: one link pressed again while its page loaded was four opens of it - four tabs loading one page, in turn
test("a link pressed again while it is opening joins that opening; pressed after it, it opens again", async () => {
  const asked = [], ends = [];
  const open = linkOpener((tid, url) => { asked.push([tid, url]); return new Promise((r) => ends.push(r)); });
  const presses = [open(7, "https://vendor.example/a"), open(7, "https://vendor.example/a"), open(7, "https://vendor.example/a")];
  const other = open(7, "https://vendor.example/b");
  await Promise.resolve(); await Promise.resolve();
  assert.deepEqual(asked, [[7, "https://vendor.example/a"], [7, "https://vendor.example/b"]]);
  ends[0]({ data: { sid: "s1" } }); ends[1]({ data: { sid: "s1" } });
  assert.deepEqual((await Promise.all(presses)).map((r) => r.data.sid), ["s1", "s1", "s1"]);
  await other;
  open(7, "https://vendor.example/a"); await Promise.resolve(); await Promise.resolve();
  assert.equal(asked.length, 3);
  ends[2]({ data: {} });
});

test("the tab shown follows its page: a move on it renames it, never the tabs behind", () => {
  // the recorded re-walk, 2026-12-02: the tab read "/login" while the page was /device
  const tabs = tabList({ tabs: [{ tabId: "t1", url: "http://127.0.0.1:8080/login", title: "/login", active: true },
    { tabId: "t2", url: "https://portal.example/", title: "Portal", active: false }] });
  const now = moved(tabs, "http://127.0.0.1:8080/device");
  assert.deepEqual(now.map((t) => [t.name, t.url]), [["127.0.0.1", "http://127.0.0.1:8080/device"], ["Portal", "https://portal.example/"]]);
  assert.equal(moved(now, "http://127.0.0.1:8080/device"), now, "the same page is no change");
});

test("an untitled page's address-as-title from before a move never names the tab (walk 5: localhost:18742/code on /device)", () => {
  // Chrome titles an untitled page by its address, and its tab list can still carry the last page's as the page moves on (a form's POST and
  // redirect, a route changed in place): that is no title - the tab reads by its host
  const [t] = tabList({ tabs: [{ tabId: "t1", url: "http://localhost:18742/device", title: "localhost:18742/code", active: true }] });
  assert.equal(t.name, "localhost:18742");
  const [u] = tabList({ tabs: [{ tabId: "t1", url: "http://localhost:18742/device", title: "Payworth - confirm this device", active: true }] });
  assert.equal(u.name, "Payworth - confirm this device", "a real title still names it");
  assert.equal(moved([t], "http://localhost:18742/code")[0].name, "localhost:18742", "and back on /code, never the stale title kept for it");
});

// The owner, 2026-12-09 ("leave open if doing something (with hide button of course)"): whether a page is on his screen is the server's one fact
// (browserview.pane), the same one its agent is answered - the view lays out any browser open on a page, a chat's too, with no step of his on it
test("a browser open on a page has its pane, in a chat as on a canvas; a canvas keeps its last view", () => {
  const at = { quiet: true, kept: false, open: true, url: "https://pay.example/device" };
  assert.equal(pageShown(at), true, "the agent browses: the page has its pane, no step of his needed");
  assert.equal(pageShown({ ...at, url: "about:blank" }), false, "an empty tab is no page");
  assert.equal(pageShown({ ...at, open: false, kept: true }), false, "a chat keeps no last view");
  assert.equal(pageShown({ ...at, quiet: false, open: false, kept: true }), true, "the canvas keeps its last view");
});

// Walk 6 (the third round of it): after a reload the chat drew at 811 px and narrowed to 361 a beat later, when the view's own read of the
// browser answered. Until a read of its session answers, the fact the payload carries is its read - the first paint is final
test("the browser's fact stands from the first paint, read from the payload until the view's own read answers", () => {
  const page = { open: true, url: "https://portal.vendor.example/login", sid: "s1", shown: true }, closed = { open: false, url: "" };
  const first = paneRead({ sid: "s1", read: closed, page, readFor: -1, handed: 1 });
  assert.deepEqual(first, { browser: page, fresh: true });
  assert.equal(pageShown({ quiet: true, kept: false, open: first.browser.open, url: first.browser.url }), true, "shown at once");
  const own = { open: true, url: "https://portal.vendor.example/code", sid: "s1", shown: true };
  assert.deepEqual(paneRead({ sid: "s1", read: own, page, readFor: 1, handed: 1 }), { browser: own, fresh: true }, "its own read, once it answered, is the read");
  assert.equal(paneRead({ sid: "s1", read: own, page, readFor: 1, handed: 2 }).fresh, false, "a step handed since waits for its read");
  assert.deepEqual(paneRead({ sid: "s1", read: closed, page: null, readFor: -1, handed: 0 }), { browser: closed, fresh: false }, "no browser of the task: as before");
  assert.equal(paneRead({ sid: "s2", read: own, page: { ...page, sid: "s2" }, readFor: 1, handed: 1 }).browser.sid, "s2", "another session's read is not this one's");
});

// THE PANE SHOWS WHILE IT IS IN USE, AND FOLDS WHEN IT IS NOT (the owner's live app, 2026-12-11: an agent browsed a site and raised a card; the pane
// stood beside the chat ever after - through a later talk of a skill with no browser in use - and the chat stayed narrowed under it). One rule from
// the page's facts, no timer (paneFolded), laid out by the one layout (paneLayout). A timeline on one task: the agent browses, hands him a sign-in,
// its turn ends with nothing waiting, he opens it again, the next turn.
test("the pane opens on the agent's browse, stays while a step waits on him, folds when the turn ends with nothing waiting, and is his to reopen", () => {
  const page = { open: true, shown: true }, at = (f) => paneLayout(1300, true, paneFolded({ ...page, ...f }));
  assert.equal(at({ idle: false }), "split", "the agent browses: beside the chat");
  assert.equal(at({ idle: true, need: true }), "split", "a sign-in handed to him waits: it stays");
  assert.equal(at({ idle: true, yourTurn: true }), "split", "his step on the page: it stays");
  assert.equal(at({ idle: true, held: 1 }), "split", "a browser act held for his press: it stays");
  assert.equal(at({ idle: true }), "folded", "the turn ended, nothing waits: folded to its edge, the chat its whole width again");
  assert.equal(at({ idle: true, own: true }), "split", "he opens it again: it stands");
  assert.equal(at({ idle: true, inside: true }), "split", "he is working in it himself: it never folds under him");
  assert.equal(at({ idle: false, hide: true }), "folded", "his Hide wins while the agent works");
  assert.equal(at({ idle: false, shown: false }), "folded", "the server's fact (his Hide kept, an agent's own file) wins");
  assert.equal(paneLayout(1300, false, paneFolded({ open: false, idle: true })), "none", "no page: nothing");
});
