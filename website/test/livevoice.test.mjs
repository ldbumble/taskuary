// TALKING TO METACHAT, the page's side (livevoice.js): the microphone asked for only where there is somebody to talk with, the sound cut the moment he speaks, and every way it can end said in one line.
import test from "node:test";
import assert from "node:assert/strict";
import { converse, micLine, pcmOf, RATE, speaker } from "../src/livevoice.js";

const sound = () => { const made = []; return { made, currentTime: 0, sampleRate: 48000, destination: {}, resume() {}, close() { this.closed = true; },
  createBuffer: (c, n) => ({ n, getChannelData: () => new Float32Array(n) }), createBufferSource: () => { const s = { connect() {}, start(at) { s.at = at; }, stop() { s.stopped = true; } }; made.push(s); return s; } }; };
const piece = (secs) => new Int16Array(RATE * secs).fill(1).buffer;
function talk(mic = async () => () => {}) {
  const ctx = sound(), got = { states: [], ends: [], sent: [] }; let ws;
  const w = { AudioContext: function () { return ctx; }, WebSocket: function (u) { ws = this; this.url = u; this.readyState = 1; this.send = (m) => got.sent.push(m); this.close = () => { got.closed = true; }; } };
  const end = converse({ w, mic, onState: (s) => got.states.push(s), onEnd: (e) => got.ends.push(e) });
  return { ctx, got, end, ws, says: (m) => ws.onmessage({ data: m instanceof ArrayBuffer ? m : JSON.stringify(m) }) };
}
const soon = () => new Promise((r) => setTimeout(r, 5));

test("the microphone's sound is brought to the one rate, and its pieces join with no step between them", () => {
  const wave = Float32Array.from({ length: 4410 }, (_, i) => Math.sin(i / 40)), whole = pcmOf(wave, 44100), left = { at: 0, last: 0 }, parts = [];
  for (let i = 0; i < wave.length; i += 128) parts.push(...pcmOf(wave.slice(i, i + 128), 44100, left));
  assert.ok(Math.abs(whole.length - 2400) <= 1 && Math.abs(parts.length - whole.length) <= 1);
  for (let i = 0; i < whole.length; i += 1) assert.ok(Math.abs(whole[i] - parts[i]) <= 1, `sample ${i}`);
  assert.deepEqual([...pcmOf(Float32Array.from([2, -2, 2]), RATE)], [32767, -32768]);
});

test("what is said follows on with no gap, and is cut at once - with how much of it he heard", () => {
  const ctx = sound(), out = speaker(ctx); out.item("a"); out.play(piece(1)); out.play(piece(1)); out.item("b"); out.play(piece(1));
  assert.equal(ctx.made[1].at - ctx.made[0].at, 1); ctx.currentTime = 1.52;
  assert.deepEqual(out.stop(), [{ item: "a", ms: 1500 }, { item: "b", ms: 0 }]); assert.ok(ctx.made.every((s) => s.stopped) && !out.on); assert.deepEqual(out.stop(), []);
});

test("a talk from his press to his press: the microphone opens once there is a voice, and he cuts in", async () => {
  let hears, shut = 0, asked = 0; const t = talk(async (ctx, on) => { asked += 1; hears = on; return () => { shut += 1; }; });
  assert.match(t.ws.url, /\/api\/metachat\/voice\/ws/); assert.equal(asked, 0); t.says({ type: "opening" }); await soon(); assert.equal(asked, 1);
  hears(piece(.04)); assert.equal(t.got.sent.length, 0, "nobody hears him yet"); t.says({ type: "ready", by: "x" }); hears(piece(.04)); assert.equal(t.got.sent.length, 1);
  t.says({ type: "state", state: "working" }); t.says({ type: "item", id: "i1" }); t.says(piece(1)); assert.equal(t.got.states.at(-1), "speaking"); t.ctx.currentTime = .27; t.says({ type: "stop" });
  assert.deepEqual(JSON.parse(t.got.sent.at(-1)), { type: "heard", item: "i1", ms: 250 }); assert.equal(t.got.states.at(-1), "working");
  t.end(); t.end(); assert.ok(shut === 1 && t.ctx.closed && t.got.closed); assert.deepEqual(t.got.ends, [null]);
});

test("every other end is one line with the way on", async () => {
  const no = talk(async () => { throw Object.assign(new Error(), { name: "NotAllowedError" }); }); no.says({ type: "opening" }); await soon(); assert.match(no.got.ends[0].line, /blocked the microphone.*Allow it/); assert.ok(no.got.closed);
  const key = talk(), fix = { label: "Open its card", href: "#connector=3" }; key.says({ type: "error", line: "OpenAI Realtime refused the key on its card.", fix }); key.ws.onclose(); assert.deepEqual(key.got.ends, [{ line: "OpenAI Realtime refused the key on its card.", fix }]);
  const gone = talk(); gone.says({ type: "opening" }); gone.says({ type: "ready" }); gone.ws.onclose(); assert.match(gone.got.ends[0].line, /was lost/);
  // ...a microphone that opens after he ended it is shut
  let shut = 0; const late = talk(async () => { await soon(); return () => { shut += 1; }; }); late.says({ type: "opening" }); late.end(); await soon(); await soon(); assert.equal(shut, 1);
  for (const name of ["NotAllowedError", "NotFoundError", "NotReadableError", "Insecure", "x"]) assert.ok(!micLine({ name }, true).includes("\n") && /press the button|check/i.test(micLine({ name }, true)));
});
