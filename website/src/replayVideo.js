// THE REPLAY AS A VIDEO: every frame drawn at its own instant and encoded (WebCodecs), so a slow machine makes the same film, only slower - never
// a recording of the screen. What the browser encodes is wrapped as IVF - a 32-byte head and 12 bytes before each frame, one wrapper for every
// codec it may have - and the server makes the MP4 the networks take with the converter a post's video already uses (linkedin.as_mp4).
import { FPS, H, W, frameAt } from "./replayFilm.js";

export const SIZE = [1920, 1080];
// ...the first its browser can do: H.264 is the one most machines do in hardware
export const CODECS = [{ codec: "avc1.64002a", four: "H264", more: { avc: { format: "annexb" } } }, { codec: "vp09.00.41.08", four: "VP90" }, { codec: "vp8", four: "VP80" }];
export const canFilm = (w = globalThis) => typeof w.VideoEncoder === "function" && typeof w.VideoFrame === "function";
export async function codecFor(w = globalThis) {
  if (!canFilm(w)) return null;
  for (const { codec, four, more } of CODECS) {
    const config = { codec, width: SIZE[0], height: SIZE[1], framerate: FPS, bitrate: 20_000_000, ...more };
    try { if ((await w.VideoEncoder.isConfigSupported(config))?.supported) return { config, four }; } catch { /* the next */ }
  }
  return null;
}

export function ivf(four, size, fps, frames) {
  const n = frames.reduce((a, f) => a + 12 + f.byteLength, 32), out = new Uint8Array(n), v = new DataView(out.buffer), put = (s, at) => [...s].forEach((c, i) => { out[at + i] = c.charCodeAt(0); });
  put("DKIF", 0); v.setUint16(6, 32, true); put(four, 8); v.setUint16(12, size[0], true); v.setUint16(14, size[1], true); v.setUint32(16, fps, true); v.setUint32(20, 1, true); v.setUint32(24, frames.length, true);
  let at = 32; frames.forEach((f, i) => { v.setUint32(at, f.byteLength, true); v.setUint32(at + 4, i, true); out.set(f, at + 12); at += 12 + f.byteLength; });
  return out;
}

// `onFrame(part)`: how far, 0 to 1; `stopped()`: true once nobody wants it. The film as IVF bytes, or null where it was stopped
export async function makeVideo(film, look, { onFrame = () => {}, stopped = () => false } = {}) {
  const got = await codecFor();
  if (!got) throw new Error("This browser can't make the video. Open Taskuary in Chrome or Edge.");
  const canvas = document.createElement("canvas"); [canvas.width, canvas.height] = SIZE;
  const c = canvas.getContext("2d", { alpha: false }), total = Math.round(film.length * FPS), frames = []; let failed = null;
  const enc = new VideoEncoder({ output: (chunk) => { const b = new Uint8Array(chunk.byteLength); chunk.copyTo(b); frames.push(b); }, error: (e) => { failed = e; } });
  enc.configure(got.config);
  try {
    for (let i = 0; i < total; i += 1) {
      if (failed) throw failed;
      if (stopped()) return null;
      frameAt(c, film, i / FPS, look, SIZE[0] / W);
      const f = new VideoFrame(canvas, { timestamp: Math.round((i * 1e6) / FPS), duration: Math.round(1e6 / FPS) });
      enc.encode(f, { keyFrame: i % (FPS * 2) === 0 }); f.close();
      // ...a breath for the page, and no more frames waiting than the encoder can hold
      if (i % 4 === 3 || enc.encodeQueueSize > 6) { onFrame(i / total); do await new Promise((r) => setTimeout(r, 0)); while (enc.encodeQueueSize > 6 && !failed); }
    }
    await enc.flush(); if (failed) throw failed;
  } finally { if (enc.state !== "closed") enc.close(); }
  return ivf(got.four, SIZE, FPS, frames);
}
