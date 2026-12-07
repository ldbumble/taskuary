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
