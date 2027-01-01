// HE TALKS TO METACHAT AND IT TALKS BACK (taskuary/livevoice.py): this page is the microphone and the loudspeaker. One socket to Taskuary carries the sound both ways, PCM16 at
// 24 kHz; who the provider is, its key and every word are the server's. Kept apart from its button (LiveVoice.jsx) so what it does to sound can be checked without one.
import { inAppWindow } from "./dictation.js";
import { url } from "./live.js";

export const RATE = 24000;

// samples in [-1, 1] at `from` Hz, as they come from the microphone -> 16-bit ones at RATE. `left`: where between two of its samples the last piece ended, so the pieces join
export function pcmOf(samples, from, left = { at: 0, last: 0 }) {
  const step = from / RATE, out = [];
  let at = left.at;          // ...-1 is the last sample of the piece before
  for (; at < samples.length - 1; at += step) { const i = Math.floor(at), a = i < 0 ? left.last : samples[i]; out.push(a + (samples[i + 1] - a) * (at - i)); }
  left.at = at - samples.length; left.last = samples[samples.length - 1] || 0;
  return Int16Array.from(out, (x) => { const v = Math.max(-1, Math.min(1, x)); return v < 0 ? v * 0x8000 : v * 0x7fff; });
}

// WHAT IS SAID, one piece after another with no gap - and quiet at once: `stop` answers how much he heard of each thing that was still being said, which the provider has to be told
export function speaker(ctx, onIdle = () => {}) {
  let next = 0, live = [], item = null;
  return {
    item(id) { item = id; },
    play(buf) {
      const pcm = new Int16Array(buf); if (!pcm.length) return;
      const b = ctx.createBuffer(1, pcm.length, RATE), to = b.getChannelData(0); for (let i = 0; i < pcm.length; i++) to[i] = pcm[i] / 0x8000;
      const src = ctx.createBufferSource(), at = Math.max(ctx.currentTime + 0.02, next), x = { src, at, secs: pcm.length / RATE, item };
      src.buffer = b; src.connect(ctx.destination); src.start(at); next = at + x.secs; live.push(x);
      src.onended = () => { x.over = true; if (live.length && live.every((y) => y.over)) { live = []; onIdle(); } };
    },
    stop() {
      const now = ctx.currentTime, was = new Map(), open = new Set();
      for (const x of live) { const left = x.at + x.secs - now; was.set(x.item, (was.get(x.item) || 0) + Math.min(x.secs, Math.max(0, now - x.at))); if (left > 0) open.add(x.item); }
      for (const { src } of live) { src.onended = null; try { src.stop(); } catch { /* over already */ } }
      live = []; next = 0; onIdle();
      return [...open].filter(Boolean).map((id) => ({ item: id, ms: Math.floor(was.get(id) * 1000) }));
    },
    get on() { return live.length > 0; },
  };
}

// what he reads where his microphone will not open, with the way on
export const micLine = (e, app = inAppWindow()) => ({
  NotAllowedError: app ? "Taskuary may not use the microphone. Allow it in this computer's privacy settings, then press the button again." : "The browser blocked the microphone. Allow it in the address bar, then press the button again.",
  NotFoundError: "No microphone was found. Plug one in, then press the button again.",
  NotReadableError: "Another program has the microphone. Close it there, then press the button again.",
  Insecure: "A browser gives the microphone only to a page on https or on this computer. Open Taskuary there, then press the button again.",
}[e?.name] || "The microphone did not open. Check it in your sound settings, then press the button again.");

const TAP = "registerProcessor('tq-tap', class extends AudioWorkletProcessor { process([i]) { if (i[0]) this.port.postMessage(i[0].slice()); return true; } });";
async function microphone(ctx, onPcm, w) {
  const media = w.navigator.mediaDevices; if (!media?.getUserMedia) throw Object.assign(new Error(), { name: "Insecure" });
  const stream = await media.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true, channelCount: 1 } });
  try {
    const at = w.URL.createObjectURL(new w.Blob([TAP], { type: "text/javascript" })); try { await ctx.audioWorklet.addModule(at); } finally { w.URL.revokeObjectURL(at); }
    const tap = new w.AudioWorkletNode(ctx, "tq-tap", { numberOfOutputs: 0 }), left = { at: 0, last: 0 }; let held = [], n = 0;
    // ...sent a twenty-fifth of a second at a time
    tap.port.onmessage = ({ data }) => { held.push(data); n += data.length; if (n < ctx.sampleRate / 25) return;
      const all = new Float32Array(n); let o = 0; for (const p of held) { all.set(p, o); o += p.length; } held = []; n = 0; onPcm(pcmOf(all, ctx.sampleRate, left).buffer); };
    ctx.createMediaStreamSource(stream).connect(tap);
  } catch (e) { stream.getTracks().forEach((t) => t.stop()); throw e; }
  return () => stream.getTracks().forEach((t) => t.stop());
}

// ONE TALK, from his press to its end: `onState` opening | listening | hearing | working | speaking; `onEnd` once, with the line that says why where it was not his press ({line, fix}).
// Made in his press itself, or the browser keeps the sound shut. -> what ends it
export function converse({ onState, onEnd, w = window, mic = microphone }) {
  const ctx = new (w.AudioContext || w.webkitAudioContext)(), ws = new w.WebSocket(url("/api/metachat/voice/ws")); let over = false, ready = false, state = "opening", shut = null;
  const says = () => { if (!over) onState(ready && out.on && state !== "hearing" ? "speaking" : state); }, out = speaker(ctx, says);
  const end = (why = null) => { if (over) return; over = true; out.stop(); shut?.(); try { ws.close(); } catch { /* closed already */ } ctx.close?.(); onEnd(why); };
  const tell = (m) => { if (ws.readyState === 1) ws.send(m); };
  ws.binaryType = "arraybuffer"; ctx.resume?.(); onState("opening");
  ws.onmessage = ({ data }) => {
    if (over) return;
    if (typeof data !== "string") { out.play(data); return says(); }
    const m = JSON.parse(data);
    // ...asked for only once there is somebody to talk with
    if (m.type === "opening") mic(ctx, (pcm) => ready && tell(pcm), w).then((f) => { if (over) f(); else shut = f; }, (e) => end({ line: micLine(e) }));
    else if (m.type === "ready") { ready = true; state = "listening"; says(); }
    else if (m.type === "item") out.item(m.id);
    else if (m.type === "stop") for (const h of out.stop()) tell(JSON.stringify({ type: "heard", ...h }));
    else if (m.type === "state" && ready) { state = m.state; says(); }
    else if (m.type === "error") end({ line: m.line, fix: m.fix });
  };
  ws.onclose = () => end({ line: "The connection to Taskuary was lost. Press the button to talk again." });
  return () => end();
}
