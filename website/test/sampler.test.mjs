// THE ONE SAMPLER (website/browser/probes/sampler.js) READ IN A PAGE: what it writes of a card is what evals/screenrules.py judges. The agent's
// words beside a card (truth.no_words_beside_a_waiting_card) are only those that touch it, in its turn, whatever item holds them: the words right
// over it with no step between, and every word under it. Walk 2, 2026-12-07: an opening line with its steps between it and the card is no word
// beside the card. Invented people.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { JSDOM } from "jsdom";

const SAMPLER = readFileSync(new URL("../browser/probes/sampler.js", import.meta.url), "utf-8");
const OPEN = "I'll check the slip for the child's name, then prepare the reply to Gail for your approval.", NOTE = "Here is the reply to Gail.", AFTER = "Press Send when it reads right.";
const words = (t) => `<div data-tq-words="">${t}</div>`, steps = '<details class="tq-aui-working-fold"><summary>2 steps</summary></details>';
const card = '<div data-tq-turn-cards=""><div data-tq-act-state="waiting" data-tq-review-card="5"><button data-tq-press="send">Send</button></div></div>';
const turn = (id, ...blocks) => `<div class="tq-aui-message tq-aui-agent" data-tq-item="${id}" data-tq-turn="working"><div class="tq-aui-agent-body">${blocks.join("")}</div></div>`;
// ...the chat as the page draws it, sampled after its first paint
const sample = async (...items) => {
  const { window } = new JSDOM(`<!doctype html><body><div data-tq-task-page="7"><div class="tq-aui-viewport"><div class="tq-conv">${items.join("")}</div></div></div></body>`,
    { runScripts: "outside-only", pretendToBeVisual: true, url: "http://localhost/#task=7" });
  window.Element.prototype.getBoundingClientRect = () => ({ top: 10, bottom: 50, left: 10, right: 400, width: 390, height: 40 });
  // ...read on its beat (every 250 ms) - the paint loop stays still in a page that never paints
  window.MessageChannel = class { port1 = {}; port2 = { postMessage() {} }; };
  window.eval(SAMPLER);
  await new Promise((ok) => setTimeout(ok, 400));
  const f = window.__tqFrames.at(-1); window.close();
  return f.cards[0].words;
};

test("only the agent's words that touch a card are beside it: right over it with no step between, and anything under it", async () => {
  assert.equal(await sample(turn("t:1", words(OPEN), steps, card)), 0, "an opening line, its steps, then the card: no words beside it");
  assert.equal(await sample(turn("t:1", words(OPEN), steps, words(NOTE), card)), NOTE.length, "the words right over it count, the opening line does not");
  assert.equal(await sample(turn("t:1", words(OPEN), steps, card, words(AFTER))), AFTER.length, "words under it count");
  assert.equal(await sample(turn("t:1", steps, card, steps, words(AFTER))), AFTER.length, "under it, whatever came between");
  // ...whatever item of its turn holds them: its words in the item over the card's, and the card in an item of its own
  assert.equal(await sample(turn("t:1", words(OPEN), steps, words(NOTE)), turn("t:1+2", card)), NOTE.length, "over it, in the turn's item above");
  assert.equal(await sample(turn("t:1", words(OPEN), steps), turn("t:1+2", card)), 0, "the item above ends in steps: nothing touches it");
  assert.equal(await sample(turn("t:0", words(NOTE)), turn("t:1", card)), 0, "another turn's words are not its own");
});

// WHAT IS LAID OVER THE CHAT (truth.on_screen; a real run, 2026-12-09: the browser's view drawn over the chat's side, its words cut off under
// it): `cover`, the px of the chat's width under something of the task's page that is not of the chat - by where things stand, never a name
test("a pane of the page laid over the chat's side is read as covering it; one beside the chat is not", async () => {
  const frame = async (paneLeft) => {
    const { window } = new JSDOM('<!doctype html><body><div data-tq-task-page="7"><div class="tq-aui-viewport" style="padding: 0 18px"><div class="tq-conv"><div data-tq-item="t:1">Erin asked for the plans.</div></div></div><aside><button>Hide</button></aside></div></body>',
      { runScripts: "outside-only", pretendToBeVisual: true, url: "http://localhost/#task=7" });
    const pane = window.document.querySelector("aside"), vp = window.document.querySelector(".tq-aui-viewport");
    const box = (l, r) => ({ top: 0, bottom: 600, left: l, right: r, width: r - l, height: 600 });
    window.Element.prototype.getBoundingClientRect = function () { return this === pane ? box(paneLeft, 1300) : box(400, 900); };
    window.document.elementFromPoint = (x) => (x >= paneLeft ? pane.firstChild : vp);          // ...the point is on something inside the pane
    window.MessageChannel = class { port1 = {}; port2 = { postMessage() {} }; };
    window.eval(SAMPLER);
    await new Promise((ok) => setTimeout(ok, 400));
    const f = window.__tqFrames.at(-1); window.close();
    return f;
  };
  assert.equal((await frame(620)).cover, 280, "the view from 620 px over a chat that ends at 900");
  assert.equal((await frame(900)).cover, undefined, "the view beside the chat covers nothing of it");
});

// THE CHAT GLIDES TO WHERE IT IS SCROLLED (chatGlide.js; 2026-12-25): truth.chat_only_grows counts every top from the chat's first line, and that
// line glides with the rest - so the whole chat gliding is no row moving, and a row that moves by itself as it glides is still caught
test("a chat that glides has moved no row; a row that moves by itself while it glides has", async () => {
  const tops = async (glide, slip = 0) => {
    const { window } = new JSDOM('<!doctype html><body><div data-tq-task-page="7"><div class="tq-aui-viewport"><div class="tq-conv"><div data-tq-item="m:1">One</div><div data-tq-item="m:2">Two</div></div></div></div></body>',
      { runScripts: "outside-only", pretendToBeVisual: true, url: "http://localhost/#task=7" });
    const $ = (q) => window.document.querySelector(q), one = $('[data-tq-item="m:1"]'), two = $('[data-tq-item="m:2"]');
    if (glide) $(".tq-conv").style.transform = `matrix(1, 0, 0, 1, 0, ${glide})`;
    const box = (top, height) => ({ top, bottom: top + height, left: 10, right: 400, width: 390, height });
    window.Element.prototype.getBoundingClientRect = function () { return this === one ? box(100 + glide, 40) : this === two ? box(150 + glide + slip, 40) : box(0, 600); };
    window.MessageChannel = class { port1 = {}; port2 = { postMessage() {} }; };
    window.eval(SAMPLER);
    await new Promise((ok) => setTimeout(ok, 400));
    const f = window.__tqFrames.at(-1); window.close();
    return Array.from(f.items, (x) => x[2]);      // ...an array of this page, not of the one it was read in
  };
  const still = await tops(0);
  assert.deepEqual(still, [100, 150]);
  assert.deepEqual(await tops(77.4), still, "all of it 77 px on its way: nothing moved in the chat");
  assert.deepEqual(await tops(77.4, 26), [100, 176], "one row 26 px off its place as it glides: seen");
});

test("a card's head is read from where it stands once the glide is over, as its card's top is", async () => {
  const head = async (glide) => {
    const { window } = new JSDOM(`<!doctype html><body><div data-tq-task-page="7"><div class="tq-aui-viewport"><div class="tq-conv">${turn("t:1", card.replace("<button", '<b data-tq-card-head="">Reply</b><button'))}</div></div></div></body>`,
      { runScripts: "outside-only", pretendToBeVisual: true, url: "http://localhost/#task=7" });
    const $ = (q) => window.document.querySelector(q), vp = $(".tq-aui-viewport"), hd = $("[data-tq-card-head]");
    if (glide) $(".tq-conv").style.transform = `matrix(1, 0, 0, 1, 0, ${glide})`;
    const box = (top, height) => ({ top, bottom: top + height, left: 10, right: 400, width: 390, height });
    window.Element.prototype.getBoundingClientRect = function () { return this === vp ? box(0, 600) : this === hd ? box(37 + glide, 20) : box(glide, 900); };
    window.MessageChannel = class { port1 = {}; port2 = { postMessage() {} }; };
    window.eval(SAMPLER);
    await new Promise((ok) => setTimeout(ok, 400));
    const c = window.__tqFrames.at(-1).cards[0]; window.close();
    return [c.y, c.hd];
  };
  assert.deepEqual(await head(0), [0, 37]);
  assert.deepEqual(await head(40), [0, 37]);
});
