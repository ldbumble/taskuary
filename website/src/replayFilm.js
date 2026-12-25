// THE REPLAY: a finished task as a short film (the owner, 2026-12-25: "show the success of the agent ... really cool ... sliding in
// animations"). One pure function of time draws every frame on a plain 2D canvas - frameAt(ctx, film, t, look) - so the page plays it, the
// video is made of the same frames, and a test can draw any instant of it. It is handed only what replayFacts.js lets through: kinds of
// step and numbers, never a word of the task.
//
// Five movements, each flowing into the next: what came in -> the camera flies through every step, slow first and then faster than you can
// read -> the steps gather as one wall -> the wall folds into what was made -> the last frame, which stands.
import { ICONS, STEP } from "./replayKinds.js";

export const W = 1600, H = 900, FPS = 60;

// ── motion ──────────────────────────────────────────────────────────────────────────────────────────────────────────────
const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
const mix = (a, b, u) => a + (b - a) * u;
const span = (t, from, len) => clamp((t - from) / len);
const out3 = (u) => 1 - (1 - u) ** 3, out5 = (u) => 1 - (1 - u) ** 5, inOut = (u) => (u < 0.5 ? 4 * u ** 3 : 1 - (-2 * u + 2) ** 3 / 2), in3 = (u) => u ** 3;
// ...a spring that passes its mark once, by a little, and settles
const spring = (u) => (u >= 1 ? 1 : 1 - Math.exp(-6.5 * u) * Math.cos(8.2 * u) * (1 - u * u * 0.4));
const rand = (n) => { const x = Math.sin(n * 127.1 + 11.7) * 43758.5453; return x - Math.floor(x); };

// ── the two looks ───────────────────────────────────────────────────────────────────────────────────────────────────────
export const LOOKS = {
  light: { bg: ["#fbfaf8", "#ebe7e0"], fog: "#f3f0eb", glow: 0.26, card: "#ffffff", edge: "rgba(38,37,33,.09)", ink: "#262521", dim: "#6e685f", bar: "#e3ded6", bar2: "#cfc8bd", well: "#f5f2ed",
    shadow: "rgba(70,62,48,.13)", dust: "85,105,122", green: "#4f9a62", red: "#cc6a72", term: "#2b3138" },
  dark: { bg: ["#262a2f", "#131517"], fog: "#1d2023", glow: 0.34, card: "#2b2f34", edge: "rgba(255,255,255,.10)", ink: "#f4f1ec", dim: "#a9aeb4", bar: "#434950", bar2: "#5d656d", well: "#23272b",
    shadow: "rgba(0,0,0,.55)", dust: "190,208,224", green: "#58b276", red: "#e07a85", term: "#17191c" },
};
const tone = (k, look) => (STEP[k] || STEP.tool)[look === "dark" ? "dark" : "light"];

// ── the shooting script: when everything happens, worked out once ───────────────────────────────────────────────────────
const FLOWN = 36, TILES = 240, FLY = 5.6, OPEN = 1.55;
export function filmOf(facts) {
  const steps = facts.steps, n = steps.length;
  // ...every step has its tile on the wall; the camera passes each of them, or - a long job - as many as an eye can take, evenly picked
  const pick = n <= FLOWN ? steps.map((_, i) => i) : [...Array(FLOWN)].map((_, i) => (i < 6 ? i : Math.round(mix(6, n - 1, (i - 6) / (FLOWN - 7)))));
  let dt = pick.map((_, i) => Math.max(0.07, 0.78 * 0.84 ** i));
  if (pick.length <= 6) dt = pick.map(() => 0.78);
  const sum = dt.reduce((a, b) => a + b, 0), k = Math.min(1, FLY / (sum || 1));
  // ...and after the rush it comes to rest on the last one: how it ended
  if (pick.length > 6) dt[pick.length - 1] = 0.78 / k;
  let t = OPEN;
  const at = dt.map((d) => { const x = t; t += d * k; return x; });
  const wall = t - 0.3, fold = wall + (n > 12 ? 1.85 : 1.45), made = fold + 0.72, end = made + 1.15, length = end + 3;
  // 0 where the camera takes its time, 1 where the cards fly by, and smooth between
  const pace = dt.map((d) => clamp((0.32 - d * k) / 0.18)), rush = (x) => { let i = pick.length - 1; while (i > 0 && at[i] > x) i -= 1; return mix(pace[i], pace[i + 1] ?? pace[i], clamp((x - at[i]) / (dt[i] * k))); };
  return { facts, n, pick, rush, at, dt: dt.map((d) => d * k), wall, fold, made, end, length };
}
export const posterAt = (film) => film.length - 0.05;

// ── drawing ─────────────────────────────────────────────────────────────────────────────────────────────────────────────
const SANS = "'IBM Plex Sans', sans-serif", FACE = "'Space Grotesk', 'IBM Plex Sans', sans-serif";
const box = (c, x, y, w, h, r) => { c.beginPath(); c.roundRect(x, y, w, h, Math.max(0, Math.min(r, w / 2, h / 2))); };
const bar = (c, x, y, w, h, fill) => { if (w <= 0.5) return; box(c, x, y, w, h, h / 2); c.fillStyle = fill; c.fill(); };
const say = (c, s, x, y, size, fill, { face = SANS, weight = 500, align = "left", alpha = 1, track = 0 } = {}) => {
  c.font = `${weight} ${size}px ${face}`; c.textAlign = align; c.textBaseline = "alphabetic"; c.fillStyle = fill;
  if ("letterSpacing" in c) c.letterSpacing = `${track}px`;
  const a = c.globalAlpha; c.globalAlpha = a * alpha; c.fillText(s, x, y); c.globalAlpha = a;
};
const paths = new Map();
const pathOf = (d) => { let p = paths.get(d); if (!p) paths.set(d, p = new Path2D(d)); return p; };
const icon = (c, name, x, y, size, stroke, width = 1.7) => {
  c.save(); c.translate(x - size / 2, y - size / 2); c.scale(size / 24, size / 24);
  c.strokeStyle = stroke; c.lineWidth = width; c.lineCap = "round"; c.lineJoin = "round"; c.stroke(pathOf(ICONS[name] || ICONS.tool)); c.restore();
};
const raised = (c, L, w, h, r, lift = 1) => {
  c.save(); c.shadowColor = L.shadow; c.shadowBlur = 54 * lift; c.shadowOffsetY = 20 * lift; box(c, -w / 2, -h / 2, w, h, r); c.fillStyle = L.card; c.fill(); c.restore();
  box(c, -w / 2, -h / 2, w, h, r); c.strokeStyle = L.edge; c.lineWidth = 1.5; c.stroke();
};
const clock = (s) => { const x = Math.max(0, Math.round(s)), h = Math.floor(x / 3600), m = Math.floor((x % 3600) / 60), p = (n) => String(n).padStart(2, "0"); return h ? `${h}:${p(m)}:${p(x % 60)}` : `${p(m)}:${p(x % 60)}`; };

// ...the words of the task are hidden, so where they stood there are bars - their lengths are made up, never measured off the real ones
const lines = (c, L, seed, x, y, w, rows, u, gap = 34, h = 14) => {
  for (let i = 0; i < rows; i += 1) {
    const len = w * (i === rows - 1 ? 0.38 + 0.2 * rand(seed + i) : 0.76 + 0.24 * rand(seed + i * 3)), g = out3(span(u, i * 0.11, 0.42));
    bar(c, x, y + i * gap, len, h, L.bar); bar(c, x, y + i * gap, len * g, h, L.bar2);
  }
};

// what each kind of step looks like while it happens: `u` 0 -> 1 as it comes to the front. The body is 560 x 210, its corner at 0,0
const BODY = {
  read: (c, L, s, u, col) => { lines(c, L, s.seed, 0, 14, 560, 6, u);
    // ...what it was looking for lights up as the reading passes it
    for (let i = 0; i < 2; i += 1) { const row = 1 + i * 2 + Math.floor(rand(s.seed + i) * 2), g = out3(span(u, 0.16 + row * 0.13, 0.22)), x = 30 + 180 * rand(s.seed + 9 + i), w = 110 + 110 * rand(s.seed + 5 + i); bar(c, x, 12 + row * 34, w * g, 18, col); }
    const y = mix(4, 196, inOut(span(u, 0.05, 0.9))); c.save(); c.globalAlpha *= 0.9 * Math.sin(Math.PI * span(u, 0.02, 0.96)); bar(c, -14, y, 588, 4, col); c.restore(); },
  search: (c, L, s, u, col) => {
    box(c, 0, 0, 560, 58, 29); c.fillStyle = L.well; c.fill(); c.strokeStyle = L.edge; c.lineWidth = 1.5; c.stroke(); icon(c, "search", 34, 29, 24, col, 2.2);
    bar(c, 62, 22, 250 * out3(span(u, 0, 0.35)), 14, L.bar2);
    for (let i = 0; i < 3; i += 1) { const g = out3(span(u, 0.28 + i * 0.13, 0.36)); c.save(); c.globalAlpha *= g; c.translate(0, 26 * (1 - g)); bar(c, 6, 92 + i * 44, 18, 18, i === 0 ? col : L.bar2); bar(c, 42, 94 + i * 44, 300 + 200 * rand(s.seed + i), 14, i === 0 ? L.bar2 : L.bar); c.restore(); }
  },
  web: (c, L, s, u, col) => {
    box(c, 0, 0, 560, 210, 16); c.fillStyle = L.well; c.fill(); [0, 1, 2].forEach((i) => bar(c, 20 + i * 22, 18, 12, 12, L.bar2)); bar(c, 104, 16, 300, 16, L.bar);
    const g = out5(span(u, 0.1, 0.6)); c.save(); c.globalAlpha *= g; box(c, 20, 54, 214 * g, 136, 10); c.fillStyle = col; c.globalAlpha *= 0.85; c.fill(); c.restore();
    c.save(); c.translate(256, 62); lines(c, L, s.seed, 0, 0, 280, 4, span(u, 0.25, 0.75), 34); c.restore();
  },
  write: (c, L, s, u, col) => {
    c.beginPath(); c.roundRect(0, 0, 560, 206, [22, 22, 22, 6]); c.fillStyle = col; c.save(); c.globalAlpha *= 0.13; c.fill(); c.restore();
    // ...written as it is read: a line at a time, the caret at the end of the words
    const w = [500, 470, 505, 300].map((x, i) => x - 40 * rand(s.seed + i)), all = w.reduce((a, b) => a + b, 0); let left = all * inOut(span(u, 0.02, 0.86)), end = [28, 34];
    w.forEach((x, i) => { const g = clamp(left / x); left -= x; if (g > 0) { bar(c, 28, 34 + i * 40, x * g, 15, col); end = [28 + x * g, 34 + i * 40]; } }); if (u < 0.97) { c.fillStyle = L.ink; c.fillRect(end[0] + 9, end[1] - 6, 3.5, 27); }
  },
  edit: (c, L, s, u) => {
    const total = (s.add || 0) + (s.del || 0) || 1, dels = s.del ? clamp(Math.round((s.del / total) * 6), 1, 3) : 0;
    for (let i = 0; i < 6; i += 1) {
      const g = out3(span(u, 0.04 + i * 0.1, 0.34)), gone = i < dels, w = 300 + 210 * rand(s.seed + i * 5), y = 6 + i * 35, col = gone ? L.red : L.green;
      c.save(); c.globalAlpha *= 0.16 * g; box(c, 0, y - 7, 560, 29, 7); c.fillStyle = col; c.fill(); c.restore();
      say(c, gone ? "−" : "+", 14, y + 14, 22, col, { weight: 600, alpha: g }); bar(c, 42, y, w * g, 14, gone ? L.bar2 : col);
    }
  },
  run: (c, L, s, u) => {
    box(c, 0, 0, 560, 210, 16); c.fillStyle = L.term; c.fill(); const g0 = out3(span(u, 0, 0.3));
    say(c, "›", 24, 44, 28, "#8fd19e", { weight: 600 }); bar(c, 50, 30, 280 * g0, 13, "#dfe5ea");
    for (let i = 0; i < 3; i += 1) bar(c, 26, 72 + i * 30, (200 + 260 * rand(s.seed + i)) * out3(span(u, 0.25 + i * 0.12, 0.25)), 11, "#5b6670");
    const g = spring(span(u, 0.62, 0.38)); if (g > 0) { c.save(); c.translate(38, 178); c.scale(g, g); icon(c, "check", 0, 0, 30, "#8fd19e", 3); c.restore(); bar(c, 64, 172, 120 * clamp(g), 13, "#8fd19e"); }
  },
  make: (c, L, s, u, col) => {
    for (let i = 0; i < 8; i += 1) { const h = (54 + 136 * rand(s.seed + i * 7)) * spring(span(u, 0.04 + i * 0.05, 0.6)); box(c, 8 + i * 70, 206 - h, 48, h, 9); c.fillStyle = i % 3 === 1 ? col : L.bar2; c.fill(); }
    bar(c, 0, 206, 560, 3, L.bar2);
  },
  plan: (c, L, s, u, col) => { for (let i = 0; i < 4; i += 1) { const g = spring(span(u, 0.12 + i * 0.16, 0.34)), y = 24 + i * 54; box(c, 2, y - 15, 30, 30, 9); c.strokeStyle = L.bar2; c.lineWidth = 2.5; c.stroke();
    if (g > 0) { c.save(); c.translate(17, y); c.scale(g, g); box(c, -15, -15, 30, 30, 9); c.fillStyle = col; c.fill(); icon(c, "check", 0, 0, 21, "#fff", 3.2); c.restore(); } bar(c, 54, y - 7, 260 + 220 * rand(s.seed + i), 14, i / 4 < u ? L.bar2 : L.bar); } },
  press: (c, L, s, u, col) => {
    lines(c, L, s.seed, 0, 10, 560, 3, span(u, 0, 0.5)); const down = Math.sin(Math.PI * span(u, 0.5, 0.2)), k = 1 - 0.07 * down, done = u > 0.62;
    c.save(); c.translate(96, 168); c.scale(k, k); box(c, -96, -32, 192, 64, 32); c.fillStyle = done ? L.green : "#5b82a6"; c.fill(); if (done) icon(c, "check", 0, 0, 34, "#fff", 3); else bar(c, -42, -7, 84, 14, "rgba(255,255,255,.9)"); c.restore();
    const r = span(u, 0.6, 0.4); if (r > 0 && r < 1) { c.save(); c.globalAlpha *= 0.5 * (1 - r); box(c, 0 - 46 * r, 136 - 46 * r, 192 + 92 * r, 64 + 92 * r, 60); c.strokeStyle = L.green; c.lineWidth = 4; c.stroke(); c.restore(); }
    c.save(); c.translate(mix(360, 128, inOut(span(u, 0.1, 0.42))), mix(236, 182, inOut(span(u, 0.1, 0.42)))); c.scale(1.5 * k, 1.5 * k); c.fillStyle = L.ink; c.strokeStyle = L.card; c.lineWidth = 2; const p = pathOf("M0 0 L0 22 L6 17 L10 26 L14 24 L10 15.5 L18 15 Z"); c.stroke(p); c.fill(p); c.restore();
  },
};
const bodyOf = (k) => BODY[(STEP[k] || STEP.tool).body] || BODY.read;

const CW = 660, CH = 372;
function stepCard(c, L, look, s, u) {
  const k = STEP[s.k] || STEP.tool, col = tone(s.k, look);
  raised(c, L, CW, CH, 26);
  c.save(); c.translate(-CW / 2 + 50, -CH / 2 + 60); box(c, -22, -28, 56, 56, 16); c.fillStyle = col; c.fill(); icon(c, k.icon, 6, 0, 33, "#fff", 1.9);
  say(c, k.did, 54, 11, 33, L.ink, { weight: 600, face: FACE, track: -0.3 });
  if (s.k === "edit" && (s.add || s.del)) { const g = out3(span(u, 0.1, 0.7)); say(c, `−${Math.round((s.del || 0) * g).toLocaleString("en")}`, 560, 10, 26, L.red, { align: "right", weight: 600 }); const w = c.measureText(`−${Math.round((s.del || 0) * g)}`).width; say(c, `+${Math.round((s.add || 0) * g).toLocaleString("en")}`, 560 - w - 14, 10, 26, L.green, { align: "right", weight: 600 }); }
  c.translate(0, 56); bodyOf(s.k)(c, L, s, u, col); c.restore();
}

// ...the room takes the colour of the step in front, one flowing into the next
const rgb = (h) => [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16));
function glow(c, L, a, b, u, alpha) {
  if (alpha <= 0) return; const p = rgb(a), q = rgb(b), m = p.map((v, i) => Math.round(mix(v, q[i], u))).join(","), g = c.createRadialGradient(W / 2, H / 2 - 40, 80, W / 2, H / 2 - 40, 860);
  g.addColorStop(0, `rgba(${m},${(L.glow * alpha).toFixed(3)})`); g.addColorStop(0.55, `rgba(${m},${(L.glow * alpha * 0.4).toFixed(3)})`); g.addColorStop(1, `rgba(${m},0)`); c.fillStyle = g; c.fillRect(0, 0, W, H);
}
function backdrop(c, L, film, t, drift) {
  const g = c.createRadialGradient(W / 2, H * 0.42, 60, W / 2, H * 0.5, W * 0.72); g.addColorStop(0, L.bg[0]); g.addColorStop(1, L.bg[1]); c.fillStyle = g; c.fillRect(0, 0, W, H);
  const look = L === LOOKS.dark ? "dark" : "light", col = (i) => tone(film.facts.steps[film.pick[clamp(i, 0, film.pick.length - 1)]]?.k, look), i = Math.floor(drift.p);
  if (drift.p < 0) glow(c, L, tone(film.facts.came, look), col(0), clamp(drift.p + 1), span(t, 0.1, 0.9)); else if (t < film.wall + 0.6) glow(c, L, col(i), col(i + 1), drift.p - i, (1 - span(t, film.wall, 0.6)) * (1 - 0.85 * drift.rush));      // ...which would flicker in the rush, so there it pales
  glow(c, L, L.green, L.green, 0, 0.75 * out3(span(t, film.made, 0.4)) * (1 - 0.45 * span(t, film.end, 1)));
  // ...dust in the air: what tells the eye the camera is moving, and how fast. It is gone once the flight is over: at rest it is specks
  const air = 1 - span(t, film.wall, 0.5);
  for (let i = 0; air > 0 && i < 90; i += 1) {
    const z = ((rand(i) * 9 - drift.z * 1.15) % 9 + 9) % 9 + 0.12, k = 1.5 / z, x = W / 2 + (rand(i + 200) - 0.5) * W * 1.5 * k, y = H / 2 + (rand(i + 400) - 0.5) * H * 1.7 * k;
    if (x < -40 || x > W + 40 || y < -40 || y > H + 40) continue;
    const long = Math.min(150, drift.v * 17 * k), a = Math.atan2(y - H / 2, x - W / 2);
    c.strokeStyle = `rgba(${L.dust},${(clamp(1 - z / 9) * 0.34 * air).toFixed(3)})`; c.lineWidth = clamp(2.4 * k, 0.8, 5); c.lineCap = "round"; c.beginPath(); c.moveTo(x, y); c.lineTo(x + Math.cos(a) * (long + 0.1), y + Math.sin(a) * (long + 0.1)); c.stroke();
  }
}

// where the camera is, in cards: it rests on each of the first, and stops resting as it speeds up
function camera(film, t) {
  const { at, dt } = film, n = at.length;
  if (!n || t < at[0] - 0.65) return -3.2;
  if (t < at[0]) return mix(-3.2, 0, out3(span(t, at[0] - 0.65, 0.8)) * span(t, at[0] - 0.65, 0.65) ** 0.3);
  let i = n - 1; while (i > 0 && at[i] > t) i -= 1;
  const u = span(t, at[i], dt[i]), rest = clamp((dt[i] - 0.14) / 0.3), go = span(u, 0.42, 0.58);
  return i + mix(u, 0.05 * u + 0.95 * inOut(go), rest);
}
const spot = (i) => ({ side: i % 2 ? 1 : -1, x: (i % 2 ? 1 : -1) * (330 + 90 * rand(i)), y: (rand(i + 30) - 0.5) * 300, r: (rand(i + 70) - 0.5) * 0.09 });

// how far along the step a card shows is, by its own time in front - so it never stands still while the camera rests on it
const doing = ({ at, dt }, j, t) => { const lead = clamp((j ? dt[j - 1] : 0.65) * 0.5, 0.2, 0.34); return clamp((t - at[j] + lead) / (lead + Math.max(0.12, dt[j] * 0.8))); };
function flight(c, L, look, film, t, P) {
  const { steps } = film.facts, { pick } = film;
  for (let j = Math.min(pick.length - 1, Math.ceil(P) + 5); j >= Math.max(0, Math.floor(P) - 1); j -= 1) {
    const d = j - P; if (d > 5 || d < -0.94) continue;
    // ...one waits off to its side, turned to the middle; comes to the front, square on; and leaves past the camera by the side it came from
    const s = spot(j), away = Math.max(0, -d) / 0.94, wait = out3(clamp(d / 1.5)), k = d >= 0 ? 1.16 / (1 + d * 0.62) : 1.16 + 0.75 * away ** 1.4;
    const x = d >= 0 ? s.x * wait * (1 + d * 0.16) : s.side * 1750 * away ** 1.55, y = d >= 0 ? s.y * wait * (1 - d * 0.06) : s.y * 0.9 * away, yaw = s.side * (d >= 0 ? wait * 0.62 : -away * 0.75);
    c.save(); c.translate(W / 2 + x, H / 2 - 44 + y); c.rotate(s.r * (d >= 0 ? wait : away * 2)); c.transform(Math.cos(yaw), Math.sin(yaw) * -0.2, 0, 1, 0, 0); c.scale(k, k);
    stepCard(c, L, look, { ...steps[pick[j]], seed: pick[j] + 1 }, doing(film, j, t));
    const fog = 1 - clamp(1 - Math.max(0, d) / 5) ** 1.25; if (fog > 0.01) { c.globalAlpha = fog; box(c, -CW / 2 - 1, -CH / 2 - 1, CW + 2, CH + 2, 27); c.fillStyle = L.fog; c.fill(); } c.restore();
  }
}

// THE STRIP at the foot: one tick a step, in its kind's colour, lit as the camera passes it - and then the wall is made of these very ticks
const stripX = (film, i) => { const w = Math.min(1120, film.n * 46); return W / 2 - w / 2 + (film.n > 1 ? (i / (film.n - 1)) * w : w / 2); };
const passed = (film, P) => { const { pick, n } = film; if (P < 0) return P > -0.4 ? 1 : 0; const i = Math.min(pick.length - 1, Math.floor(P + 0.4)); return Math.min(n, pick[i] + 1); };
function strip(c, L, look, film, t, P) {
  const { facts, n } = film, a = out3(span(t, OPEN - 0.5, 0.5)) * (1 - span(t, film.wall, 0.22)), got = passed(film, P); if (a <= 0) return;
  c.save(); c.globalAlpha = a;
  const tw = Math.min(26, Math.max(2.5, Math.min(1120, n * 46) / n - 3));
  for (let i = 0; i < n; i += 1) { const lit = i < got, up = lit ? 13 * Math.max(0, 1 - (got - 1 - i) / 4) : 0; box(c, stripX(film, i) - tw / 2, 822 - up, tw, 10 + up, 5); c.fillStyle = lit ? tone(facts.steps[i].k, look) : L.bar; c.fill(); }
  const secs = got ? facts.steps[got - 1].at : 0;
  if (facts.timed) say(c, clock(secs), W / 2, 786, 50, L.ink, { align: "center", weight: 500, face: FACE });
  c.restore();
}

function gridOf(n) {
  const m = Math.min(n, TILES), w = 1240, h = 430; let best = null;
  for (let cols = 1; cols <= m; cols += 1) { const rows = Math.ceil(m / cols), s = Math.min(w / cols, h / rows, 172); if (!best || s > best.s - 0.01) best = { cols, rows, s, m }; }
  return best;
}
function wallTiles(c, L, look, film, t) {
  const { facts, n } = film, G = gridOf(n), g = G.s * 0.12, size = G.s - g, y0 = H / 2 + 62 - (G.rows * G.s) / 2;
  const u0 = t - film.wall, f0 = t - film.fold;
  for (let i = 0; i < G.m; i += 1) {
    const real = n > G.m ? Math.round((i / (G.m - 1)) * (n - 1)) : i, row = Math.floor(i / G.cols), col = i % G.cols, inRow = row === G.rows - 1 ? G.m - row * G.cols : G.cols;
    const x1 = W / 2 - (inRow * G.s) / 2 + (col + 0.5) * G.s, y1 = y0 + (row + 0.5) * G.s, wave = (col / G.cols) * 0.34 + (row / G.rows) * 0.22;
    const u = span(u0, wave * 0.9, 0.72), a = spring(u), x0 = stripX(film, real), y00 = 827;
    let x = mix(x0, x1, out5(u)), y = mix(y00, y1, a), w = mix(Math.min(26, 1120 / n), size, out3(u)), h = mix(10, size, a), k = 1, alpha = 1, turn = 0;
    if (f0 > 0) { // ...and home: each on its own curve, the far ones last
      const dist = Math.hypot(x1 - W / 2, y1 - H / 2) / 700, v = in3(span(f0, dist * 0.2, 0.56)), ang = Math.atan2(y1 - H / 2, x1 - W / 2) + v * 1.5, r = Math.hypot(x1 - W / 2, y1 - H / 2) * (1 - v);
      x = W / 2 + Math.cos(ang) * r; y = H / 2 - 20 * v + Math.sin(ang) * r; k = mix(1, 0.12, v); alpha = 1 - span(v, 0.82, 0.18); turn = v * 1.2;
    }
    if (alpha <= 0) continue;
    const tint = tone(facts.steps[real].k, look), sheen = Math.max(0, 1 - Math.abs((x1 + y1 * 0.6 - 200) / 1500 - span(u0, 0.95, 0.85) * 1.5 + 0.1) * 7) * (u0 < 2 ? 1 : 0);
    c.save(); c.globalAlpha = alpha; c.translate(x, y); c.rotate(turn); c.scale(k * (1 + sheen * 0.05), k * (1 + sheen * 0.05));
    box(c, -w / 2, -h / 2, w, h, Math.min(size * 0.2, 20)); c.fillStyle = tint; c.fill();
    const ic = span(u, 0.42, 0.4); if (size > 20 && ic > 0) { c.save(); c.globalAlpha *= ic; icon(c, (STEP[facts.steps[real].k] || STEP.tool).icon, 0, 0, size * 0.46, "#ffffff", 1.9); c.restore(); }
    if (sheen > 0) { box(c, -w / 2, -h / 2, w, h, Math.min(size * 0.2, 20)); c.fillStyle = `rgba(255,255,255,${(sheen * 0.32).toFixed(3)})`; c.fill(); }
    c.restore();
  }
  const a = out3(span(u0, 0.5, 0.45)) * (1 - span(f0, 0, 0.25)); if (a <= 0) return;
  c.save(); c.globalAlpha = a; c.translate(0, 26 * (1 - out3(span(u0, 0.5, 0.6))));
  const m = Math.max(1, Math.round(n * out3(span(u0, 0.4, 0.8)))); say(c, `${m.toLocaleString("en")} ${m === 1 ? "step" : "steps"}`, W / 2, y0 - 56, 88, L.ink, { align: "center", weight: 600, face: FACE, track: -1.5 }); c.restore();
}

function opening(c, L, look, film, t) {
  if (t > OPEN + 0.1) return;
  const { came } = film.facts, k = STEP[came] || STEP.you, col = tone(came, look), a = spring(span(t, -0.1, 0.95)), go = inOut(span(t, OPEN - 0.6, 0.62));
  c.save(); c.globalAlpha = 1; c.translate(W / 2, H / 2 - 10 + 460 * (1 - a) - 1050 * go); c.rotate(0.1 * (1 - a)); const s = mix(0.8, 1.16, a) * (1 + go * 0.5); c.scale(s, s);
  raised(c, L, 620, 268, 28);
  c.save(); c.translate(-230, -66); const pop = spring(span(t, 0.22, 0.6)); c.scale(pop, pop); box(c, -36, -36, 72, 72, 21); c.fillStyle = col; c.fill(); icon(c, k.icon, 0, 0, 40, "#fff", 1.9); c.restore();
  const w = out3(span(t, 0.3, 0.45)); c.save(); c.globalAlpha *= w; say(c, k.did, -170 + 18 * (1 - w), -52, 40, L.ink, { weight: 600, face: FACE, track: -0.4 }); c.restore();
  c.save(); c.translate(-264, 8); lines(c, L, 7, 0, 0, 528, 3, span(t, 0.4, 0.7)); c.restore(); c.restore();
}

const ring = (c, col, x, y, r, w, a) => { if (a <= 0) return; c.save(); c.globalAlpha = a; c.beginPath(); c.arc(x, y, r, 0, 7); c.strokeStyle = col; c.lineWidth = w; c.stroke(); c.restore(); };
function made(c, L, look, film, t) {
  const u = t - film.made + 0.1; if (u < 0) return;
  const { facts } = film, up = inOut(span(t, film.end - 0.15, 0.75)), a = spring(span(u, 0, 0.9)), y = mix(H / 2 - 20, 226, up), R = mix(118, 62, up);
  const burst = out5(span(u, 0.04, 1)); ring(c, L.green, W / 2, H / 2 - 20, 120 + 560 * burst, 26 * (1 - burst), 0.55 * (1 - burst)); const b2 = out5(span(u, 0.16, 1.1)); ring(c, L.green, W / 2, H / 2 - 20, 120 + 380 * b2, 12 * (1 - b2), 0.4 * (1 - b2));
  for (let i = 0; i < 26; i += 1) { const v = out5(span(u, 0.03, 0.95)), an = (i / 26) * Math.PI * 2 + rand(i), r = 120 + (170 + 330 * rand(i + 60)) * v; if (v < 1) { c.save(); c.globalAlpha = (1 - v) * 0.95; c.translate(W / 2 + Math.cos(an) * r, H / 2 - 20 + Math.sin(an) * r); c.rotate(an); bar(c, -15 * (1 - v), -4, 30 * (1 - v) + 3, 8 * (1 - v * 0.5), tone(facts.steps[i % film.n]?.k, look)); c.restore(); } }
  c.save(); c.translate(W / 2, y); c.scale(a, a); c.save(); c.shadowColor = L.shadow; c.shadowBlur = 60; c.shadowOffsetY = 20; c.beginPath(); c.arc(0, 0, R, 0, 7); c.fillStyle = L.green; c.fill(); c.restore();
  const g = out3(span(u, 0.24, 0.42)), k = R / 118; c.lineCap = "round"; c.lineJoin = "round"; c.lineWidth = 19 * k; c.strokeStyle = "#fff"; const A = [-46 * k, 4 * k], B = [-13 * k, 37 * k], C = [48 * k, -32 * k], g1 = clamp(g / 0.36), g2 = clamp((g - 0.36) / 0.64);
  if (g > 0) { c.beginPath(); c.moveTo(...A); c.lineTo(mix(A[0], B[0], g1), mix(A[1], B[1], g1)); if (g2 > 0) c.lineTo(mix(B[0], C[0], g2), mix(B[1], C[1], g2)); c.stroke(); } c.restore();
  const say1 = out3(span(u, 0.34, 0.5)) * (1 - span(t, film.end - 0.2, 0.3)); if (say1 > 0) { c.save(); c.globalAlpha = say1; say(c, facts.made, W / 2, H / 2 + 196 + 24 * (1 - out3(span(u, 0.34, 0.6))), 54, L.ink, { align: "center", weight: 600, face: FACE, track: -0.6 }); c.restore(); }
}

// ...a headline is set in one line, or in two where one would be small
const fit = (c, words, max, size) => { c.font = `600 ${size}px ${FACE}`; if ("letterSpacing" in c) c.letterSpacing = "-2px"; const all = words.join(" "); if (c.measureText(all).width <= max || words.length < 2) return { rows: [words], size: Math.min(size, (size * max) / c.measureText(all).width) };
  let best = null; for (let i = 1; i < words.length; i += 1) { const a = words.slice(0, i), b = words.slice(i), w = Math.max(c.measureText(a.join(" ")).width, c.measureText(b.join(" ")).width); if (!best || w < best.w) best = { w, rows: [a, b] }; } return { rows: best.rows, size: Math.min(size * 0.86, (size * max) / best.w) }; };
function ending(c, L, look, film, t) {
  const u = t - film.end - 0.28; if (u < 0) return; const { facts } = film;
  const h = fit(c, facts.headline.split(/\s+/).filter(Boolean), 1360, 116), lh = h.size * 1.08, top = 418 - ((h.rows.length - 1) * lh) / 2; let n = 0;
  h.rows.forEach((row, r) => { c.font = `600 ${h.size}px ${FACE}`; if ("letterSpacing" in c) c.letterSpacing = "-2px"; const sp = c.measureText(" ").width, ws = row.map((w) => c.measureText(w).width); let x = W / 2 - (ws.reduce((a, b) => a + b, 0) + sp * (row.length - 1)) / 2;
    // ...each word rises out of its own line, one after another
    row.forEach((w, i) => { const g = out5(span(u, 0.16 + n * 0.075, 0.7)), y = top + r * lh + h.size * 0.36; n += 1; c.save(); c.beginPath(); c.rect(x - 20, y - h.size, ws[i] + 40, h.size * 1.32); c.clip(); say(c, w, x, y + h.size * 1.15 * (1 - g), h.size, L.ink, { weight: 600, face: FACE, track: -2 }); c.restore(); x += ws[i] + sp; }); });
  const S = facts.stats, colw = Math.min(350, 1300 / S.length), x0 = W / 2 - (colw * (S.length - 1)) / 2, y = 618 + (h.rows.length - 1) * 26;
  S.forEach((s, i) => { const g = out3(span(u, 0.62 + i * 0.12, 0.6)); c.save(); c.globalAlpha = g; c.translate(0, 34 * (1 - g)); say(c, s.of ? s.of(out3(span(u, 0.66 + i * 0.12, 0.85))) : s.n, x0 + i * colw, y, 70, L.ink, { align: "center", weight: 600, face: FACE, track: -1 }); say(c, s.say, x0 + i * colw, y + 46, 30, L.dim, { align: "center" }); c.restore();
    if (i) { c.save(); c.globalAlpha = g * 0.9; c.fillStyle = L.bar; c.fillRect(x0 + (i - 0.5) * colw - 1, y - 46, 2, 84); c.restore(); } });
  const g = out3(span(u, 1.05, 0.6)); c.save(); c.globalAlpha = g; mark(c, W / 2 - 92, 808, 46); say(c, "Taskuary", W / 2 - 56, 820, 37, L.dim, { weight: 600, face: FACE }); c.restore();
}
// the app's own mark, drawn
function mark(c, x, y, s) {
  c.save(); c.translate(x, y); c.scale(s / 512, s / 512); const g = c.createLinearGradient(-250, 0, 250, 0); g.addColorStop(0, "#46586a"); g.addColorStop(1, "#738494"); box(c, -248, -248, 496, 496, 112); c.fillStyle = g; c.fill();
  c.strokeStyle = c.fillStyle = "#fff"; c.lineWidth = 22; for (let i = 0; i < 6; i += 1) { const a = Math.PI / 6 + (i * Math.PI) / 3, q = [Math.cos(a) * 150, Math.sin(a) * 150]; c.beginPath(); c.moveTo(Math.cos(a) * 48, Math.sin(a) * 48); c.lineTo(...q); c.stroke(); c.beginPath(); c.arc(...q, 34, 0, 7); c.fill(); } c.beginPath(); c.arc(0, 0, 48, 0, 7); c.lineWidth = 20; c.stroke(); c.restore();
}

export function frameAt(c, film, t, look = "light", scale = 1) {
  const L = LOOKS[look] || LOOKS.light, P = camera(film, t), v = Math.max(0, (camera(film, t + 1 / 60) - P) * 60);
  c.save(); c.setTransform(scale, 0, 0, scale, 0, 0); c.globalAlpha = 1;
  backdrop(c, L, film, t, { p: P, rush: film.rush(t), z: P + t * 0.12, v: t < film.wall ? v : 0 });
  if (t < film.wall + 0.3 && P > -3.19) { c.save(); const gone = span(t, film.wall - 0.04, 0.24); c.globalAlpha = 1; if (gone < 1) flight(c, L, look, film, t, P + gone * 1.0); c.restore(); }
  opening(c, L, look, film, t); strip(c, L, look, film, t, P);
  if (t >= film.wall && t < film.made + 0.2) wallTiles(c, L, look, film, t);
  made(c, L, look, film, t); ending(c, L, look, film, t); c.restore();
}
