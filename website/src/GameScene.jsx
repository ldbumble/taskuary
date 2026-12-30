// THE OFFICE the line stands in (AssistantGame): you at your desk, the people waiting on you in a line that bends back to the door, the agents at
// theirs along the wall. It draws what it is handed and decides nothing: `people` in their order, `seats` the agents really at work, `things` what
// this player has earned, `act` the last press ({ id, move, key }) - whoever it was about leaves with it. Where 3D cannot run
// AssistantGame draws the card alone, and that is the whole game still.
import React, { useEffect, useMemo, useRef } from "react";
import * as THREE from "three";
import { RoundedBoxGeometry } from "three/addons/geometries/RoundedBoxGeometry.js";

const LIGHT = { wall: "#efe8db", wallEdge: "#dfd5c3", floor: "#d9bd98", board: "#ceb08a", trim: "#b08f66", wood: "#c39a6b", woodDark: "#a27c52", rug: "#8fa08b", rugEdge: "#a9b8a4",
  glass: "#d3e6ea", metal: "#59636b", cloth: "#51606b", paper: "#fbf8f1", leaf: "#6f8c62", leaf2: "#87a274", pot: "#e4ddcd", bot: "#eceff0", botDark: "#28333b", glow: "#8fd6cb", hand: "#e6a23c" };
const SKIN = ["#c79674", "#e3b692", "#8f6248", "#d9a47e", "#edc7a5", "#a9775a"], HAIR = ["#3b332d", "#6b4a35", "#2b2725", "#8a5f3c", "#4d4038", "#a9a29a"],
  SHIRT = ["#6f8a6e", "#5e788c", "#a4605a", "#c08a4a", "#766c93", "#4f8078", "#8a7356", "#b4766f"], LEGS = ["#4b555c", "#5b5348", "#3f4a53", "#6a6157"];
// the same person always looks the same - from the letters of their name, and nothing about them is read from it
const hash = (s) => [...String(s || "")].reduce((h, c) => (h * 31 + c.charCodeAt(0)) >>> 0, 7);
const lookOf = (who) => { const h = hash(who); return { skin: SKIN[h % 6], hair: HAIR[(h >>> 3) % 6], shirt: SHIRT[(h >>> 6) % 8], legs: LEGS[(h >>> 9) % 4], long: (h >>> 11) % 3 === 0 }; };

const AT_DESK = [-0.95, 1.15];
// the line, from the desk back to the door in the left wall
const LINE = [AT_DESK, [-1.95, 1.2], [-2.9, 1.1], [-3.75, 0.75], [-4.35, 0.1], [-4.6, -0.75], [-4.65, -1.6]];
const DOOR = [-6, -2.35], OUT = [[-1.35, 2.75], [-5.9, 2.85]];
const DESKS = [[-2.85, -3.05], [-0.7, -3.05], [1.45, -3.05], [3.6, -3.05]];
export const SHOWN = LINE.length;

const ease = (x) => { const t = Math.max(0, Math.min(1, x)); return t * t * (3 - 2 * t); };

export default function GameScene({ people: queue = [], selected, seats = [], things = [], act = null, dark = false, active = true, right = 0, onPick }) {
  // Keep the desk occupied and page the waiting spots for longer queues.
  const page = Math.max(0, Math.floor((queue.findIndex((p) => p.key === selected) - 1) / (SHOWN - 1)));
  const people = useMemo(() => page ? [queue[0], ...queue.slice(1 + page * (SHOWN - 1))] : queue, [page, queue]);
  const hostRef = useRef(null), tags = useRef(new Map()), api = useRef(null), props = useRef({});
  props.current = { people, active, right, onPick, selected };
  useEffect(() => { api.current?.people(people); }, [people]);
  useEffect(() => { api.current?.seats(seats); }, [seats]);
  useEffect(() => { api.current?.things(things); }, [things]);
  useEffect(() => { api.current?.light(dark); }, [dark]);
  useEffect(() => { if (act) api.current?.act(act); }, [act]);
  useEffect(() => { api.current?.size(); }, [right]);

  useEffect(() => {
    const host = hostRef.current, still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    let renderer;
    try { renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true }); } catch { return undefined; }
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.shadowMap.enabled = true;
    renderer.shadowMap.type = THREE.PCFSoftShadowMap;
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    host.prepend(renderer.domElement);
    renderer.domElement.setAttribute("aria-hidden", "true");

    const scene = new THREE.Scene(), camera = new THREE.OrthographicCamera(-7, 7, 5, -5, 0.1, 80);
    const target = new THREE.Vector3(-0.4, 0.9, -0.2);
    camera.position.copy(target).add(new THREE.Vector3(11, 9.4, 13));
    camera.lookAt(target);

    // ── what everything is made of ────────────────────────────────────────────────────────────────
    const mats = new Map(), geos = new Map();
    const mat = (color, rough = 0.86) => { const k = `${color}${rough}`; if (!mats.has(k)) mats.set(k, new THREE.MeshStandardMaterial({ color, roughness: rough })); return mats.get(k); };
    const own = (name, m) => { mats.set(name, m); return m; };
    const geo = (k, make) => { if (!geos.has(k)) geos.set(k, make()); return geos.get(k); };
    const put = (parent, geometry, color, x, y, z) => {
      const m = new THREE.Mesh(geometry, typeof color === "string" ? mat(color) : color);
      m.position.set(x, y, z); m.castShadow = true; m.receiveShadow = true; parent.add(m); return m;
    };
    const box = (p, w, h, d, color, x = 0, y = 0, z = 0, r = 0.03) => { const s = Math.min(r, w / 2.2, h / 2.2, d / 2.2); return put(p, geo(`b${w},${h},${d},${s}`, () => new RoundedBoxGeometry(w, h, d, 3, s)), color, x, y, z); };
    const ball = (p, sx, sy, sz, color, x = 0, y = 0, z = 0) => { const m = put(p, geo("ball", () => new THREE.SphereGeometry(1, 28, 20)), color, x, y, z); m.scale.set(sx, sy, sz); return m; };
    const rod = (p, a, b, h, color, x = 0, y = 0, z = 0, n = 28) => put(p, geo(`c${a},${b},${h},${n}`, () => new THREE.CylinderGeometry(a, b, h, n)), color, x, y, z);
    const pill = (p, r, h, color, x = 0, y = 0, z = 0) => put(p, geo(`p${r},${h}`, () => new THREE.CapsuleGeometry(r, h, 8, 20)), color, x, y, z);
    const group = (p, x = 0, y = 0, z = 0) => { const g = new THREE.Group(); g.position.set(x, y, z); p.add(g); return g; };
    const C = LIGHT, room = group(scene);

    // ── the room: two walls, two doors, the window over the agents ────────────────────────────────
    const W = 11.2, D = 8.6, cx = -0.4, cz = -0.2, L = cx - W / 2, B = cz - D / 2;
    box(room, W, 0.3, D, C.wallEdge, cx, -0.17, cz, 0.08);
    box(room, W - 0.16, 0.04, D - 0.16, C.floor, cx, 0, cz, 0.02);
    for (let i = 1; i < 15; i += 1) box(room, W - 0.2, 0.004, 0.02, C.board, cx, 0.021, B + (D / 15) * i, 0.001).castShadow = false;
    const wall = own("wall", new THREE.MeshStandardMaterial({ color: C.wall, roughness: 0.95 })), H = 3.5, T = 0.16;
    const slab = (w, h, d, x, y, z) => put(room, geo(`s${w},${h},${d}`, () => new THREE.BoxGeometry(w, h, d)), wall, x, y, z);     // square edges: a rounded one draws a seam where two meet
    const back = (x0, x1, y0, y1) => slab(x1 - x0, y1 - y0, T, (x0 + x1) / 2, (y0 + y1) / 2, B);
    const left = (z0, z1, y0, y1) => slab(T, y1 - y0, z1 - z0, L, (y0 + y1) / 2, (z0 + z1) / 2);
    const win = [-2.4, 3.5, 1.72, 3.02], R = cx + W / 2, F = cz + D / 2;
    back(L, win[0], 0, H); back(win[1], R, 0, H); back(win[0], win[1], 0, win[2]); back(win[0], win[1], win[3], H);
    const doors = [[-2.95, -1.75], [2.25, 3.45]];
    left(B, doors[0][0], 0, H); left(doors[0][1], doors[1][0], 0, H); left(doors[1][1], F, 0, H);
    for (const [a, b] of doors) {
      left(a, b, 2.3, H);
      for (const z of [a, b]) box(room, 0.24, 2.34, 0.08, C.trim, L, 1.17, z, 0.02);
      box(room, 0.24, 0.08, b - a + 0.08, C.trim, L, 2.34, (a + b) / 2, 0.02);
    }
    box(room, W, 0.07, T + 0.06, C.trim, cx, 0.07, B + 0.02, 0.01); box(room, T + 0.06, 0.07, D, C.trim, L + 0.02, 0.07, cz, 0.01).visible = false;
    const pane = own("pane", new THREE.MeshStandardMaterial({ color: C.glass, roughness: 0.25, emissive: "#bfdfe6", emissiveIntensity: 0.35 }));
    box(room, win[1] - win[0], win[3] - win[2], 0.03, pane, (win[0] + win[1]) / 2, (win[2] + win[3]) / 2, B, 0.005).castShadow = false;
    for (let i = 0; i <= 3; i += 1) box(room, 0.07, win[3] - win[2], 0.1, C.trim, win[0] + ((win[1] - win[0]) / 3) * i, (win[2] + win[3]) / 2, B + 0.08, 0.01);
    for (const y of [win[2], win[3]]) box(room, win[1] - win[0] + 0.07, 0.07, y === win[2] ? 0.24 : 0.1, C.trim, (win[0] + win[1]) / 2, y, B + 0.1, 0.01);
    box(room, 4.3, 0.016, 2.9, C.rugEdge, 1.05, 0.026, 1.25, 0.06).castShadow = false;
    box(room, 4.1, 0.018, 2.7, C.rug, 1.05, 0.032, 1.25, 0.06).castShadow = false;

    // ── people and agents ─────────────────────────────────────────────────────────────────────────
    function person(parent, look, sitting = false) {
      const root = group(parent), body = group(root, 0, sitting ? 0.62 : 0.74, 0);
      pill(body, 0.215, 0.36, look.shirt, 0, 0.32, 0);
      rod(body, 0.07, 0.08, 0.14, look.skin, 0, 0.7, 0);
      const head = group(body, 0, 0.95, 0);
      ball(head, 0.225, 0.245, 0.22, look.skin);
      const cap = put(head, geo("cap", () => new THREE.SphereGeometry(1, 28, 18, 0, Math.PI * 2, 0, Math.PI * 0.56)), look.hair, 0, 0.03, -0.022);
      cap.scale.set(0.243, 0.25, 0.24); cap.rotation.x = -0.32;
      if (look.long) ball(head, 0.215, 0.24, 0.12, look.hair, 0, -0.08, -0.13);
      for (const x of [-0.08, 0.08]) ball(head, 0.021, 0.028, 0.012, "#2d2a27", x, -0.005, 0.212).castShadow = false;
      const arms = [-1, 1].map((s) => { const a = group(body, s * 0.225, 0.52, 0); a.rotation.z = s * 0.12; pill(a, 0.068, 0.24, look.shirt, 0, -0.15, 0); pill(a, 0.056, 0.16, look.skin, 0, -0.38, 0); return a; });
      const legs = [-1, 1].map((s) => {
        const l = group(body, s * 0.105, 0.04, 0); pill(l, 0.088, 0.22, look.legs, 0, -0.17, 0);
        const shin = group(l, 0, -0.36, 0); pill(shin, 0.078, 0.22, look.legs, 0, -0.13, 0); box(shin, 0.17, 0.1, 0.27, "#f1ece2", 0, -0.35, 0.045, 0.045);
        if (sitting) { l.rotation.x = -1.5; shin.rotation.x = 1.5; }
        return l;
      });
      return { root, body, head, arms, legs, y: body.position.y };
    }
    // ...an agent is never mistaken for a person: a small rounded machine with two lit eyes, its light amber when it needs you
    function agent(parent) {
      const root = group(parent), body = group(root, 0, 0.6, 0);
      box(body, 0.5, 0.52, 0.4, C.bot, 0, 0.1, 0, 0.16);
      box(body, 0.2, 0.05, 0.02, C.botDark, 0, 0.14, 0.2, 0.02);
      const head = group(body, 0, 0.62, 0);
      box(head, 0.58, 0.44, 0.44, C.bot, 0, 0, 0, 0.17);
      box(head, 0.44, 0.27, 0.05, C.botDark, 0, 0, 0.205, 0.1);
      const eye = own(`eye${mats.size}`, new THREE.MeshBasicMaterial({ color: C.glow })), light = own(`light${mats.size}`, new THREE.MeshBasicMaterial({ color: C.glow }));
      for (const x of [-0.095, 0.095]) ball(head, 0.034, 0.052, 0.015, eye, x, 0, 0.232).castShadow = false;
      rod(head, 0.014, 0.014, 0.15, C.metal, 0, 0.28, 0); ball(head, 0.05, 0.05, 0.05, light, 0, 0.38, 0);
      const arms = [-1, 1].map((s) => { const a = group(body, s * 0.29, 0.26, 0); pill(a, 0.055, 0.24, C.bot, 0, -0.16, 0); return a; });
      rod(root, 0.1, 0.2, 0.4, C.botDark, 0, 0.26, 0); rod(root, 0.23, 0.23, 0.05, C.metal, 0, 0.05, 0);
      return { root, body, head, arms, legs: [], light, eye, y: 0.6 };
    }
    // what they carry says what they came with: a letter, a phone, a list, a stack of mail
    const holds = { letter: (a) => box(a, 0.26, 0.17, 0.02, C.paper, 0, -0.52, 0.09, 0.008), phone: (a) => box(a, 0.1, 0.18, 0.025, C.botDark, 0, -0.52, 0.07, 0.02),
      list: (a) => { box(a, 0.26, 0.34, 0.025, C.trim, 0, -0.5, 0.1, 0.02); box(a, 0.21, 0.27, 0.02, C.paper, 0, -0.51, 0.116, 0.008); },
      mail: (a) => { for (let i = 0; i < 4; i += 1) box(a, 0.3, 0.035, 0.22, i % 2 ? C.paper : "#e9dfcb", 0, -0.5 + i * 0.038, 0.13, 0.008).rotation.y = i * 0.09; } };

    // you, at your desk, your back to us: the line faces you
    const desk = group(room, 0.75, 0, 1.2);
    box(desk, 1.02, 0.09, 2.3, C.wood, 0, 0.95, 0, 0.04);
    for (const z of [-1, 1]) box(desk, 0.84, 0.9, 0.09, C.woodDark, 0, 0.47, z, 0.02);
    box(desk, 0.05, 0.5, 1.92, C.woodDark, -0.38, 0.66, 0, 0.02);
    const tray = group(desk, -0.02, 1, -0.78);
    for (const [w, d, x, z] of [[0.46, 0.03, 0, -0.2], [0.46, 0.03, 0, 0.2], [0.03, 0.4, -0.22, 0], [0.03, 0.4, 0.22, 0]]) box(tray, w, 0.13, d, C.metal, x, 0.06, z, 0.01);
    const sheets = Array.from({ length: 12 }, (_, i) => { const s = box(tray, 0.36, 0.014, 0.3, i % 3 ? C.paper : "#eee5d3", 0, 0.03 + i * 0.016, 0, 0.004); s.rotation.y = Math.sin(i * 2.3) * 0.12; s.visible = false; return s; });
    rod(desk, 0.06, 0.05, 0.13, "#a4605a", 0.2, 1.065, 0.72);
    box(desk, 0.3, 0.012, 0.42, C.paper, 0.12, 1.005, 0.02, 0.004).rotation.y = 0.08;
    const chair = group(room, 1.78, 0, 1.2);
    box(chair, 0.56, 0.1, 0.6, C.cloth, 0, 0.6, 0, 0.05); box(chair, 0.1, 0.62, 0.56, C.cloth, 0.29, 0.98, 0, 0.05); rod(chair, 0.04, 0.04, 0.5, C.metal, 0, 0.32, 0); rod(chair, 0.27, 0.27, 0.05, C.metal, 0, 0.06, 0);
    const you = person(room, { skin: "#d9a47e", hair: "#3b332d", shirt: "#46586a", legs: "#3f4a53" }, true);
    you.root.position.set(1.72, 0.06, 1.2); you.root.rotation.y = -Math.PI / 2;
    you.arms.forEach((a) => { a.rotation.x = -1.05; });

    // the agents' desks, their screens to the room
    const posts = DESKS.map(([x, z], i) => {
      const g = group(room, x, 0, z);
      box(g, 1.7, 0.08, 0.8, C.wood, 0, 0.92, -0.25, 0.03);
      for (const s of [-0.76, 0.76]) box(g, 0.07, 0.9, 0.68, C.woodDark, s, 0.45, -0.25, 0.02);
      box(g, 0.24, 0.03, 0.2, C.metal, 0, 0.975, -0.38, 0.01); box(g, 0.05, 0.22, 0.05, C.metal, 0, 1.08, -0.4, 0.01);
      box(g, 0.94, 0.58, 0.05, C.botDark, 0, 1.42, -0.38, 0.04);
      const lit = own(`screen${i}`, new THREE.MeshBasicMaterial({ color: "#3b4850" }));
      box(g, 0.86, 0.5, 0.01, lit, 0, 1.42, -0.35, 0.02).castShadow = false;
      const rows = [0, 1, 2, 3].map((r) => { const m = box(g, 0.6 - (r % 2) * 0.2, 0.035, 0.01, own(`row${i}${r}`, new THREE.MeshBasicMaterial({ color: r ? "#8fb0b0" : C.glow })), -0.08 - (r % 2) * 0.1, 1.56 - r * 0.095, -0.342, 0.006); m.castShadow = false; return m; });
      box(g, 0.5, 0.025, 0.17, "#dfe3e2", 0, 0.975, 0, 0.012);
      const bot = agent(g); bot.root.position.set(0, 0, 0.62); bot.root.rotation.y = Math.PI;
      return { g, bot, lit, rows, state: "", turn: Math.PI };
    });

    // ── what a player has earned ──────────────────────────────────────────────────────────────────
    const plant = (g, s = 1) => { g.scale.setScalar(s); rod(g, 0.27, 0.2, 0.42, C.pot, 0, 0.21, 0); rod(g, 0.24, 0.24, 0.02, "#5e4c39", 0, 0.42, 0);
      for (let i = 0; i < 11; i += 1) { const a = i * 2.4, h = 0.62 + (i % 4) * 0.16, r = 0.13 + (i % 3) * 0.06, l = ball(g, 0.1, 0.33, 0.035, i % 2 ? C.leaf : C.leaf2, Math.cos(a) * r, h, Math.sin(a) * r); l.rotation.set(Math.sin(a) * 0.55, -a, -Math.cos(a) * 0.55); } };
    const lampLight = new THREE.PointLight("#ffcf8f", 0, 5.5, 1.5), arcadeLight = new THREE.PointLight("#8fd6cb", 0, 3, 1.6);
    const make = {
      plant: () => { const g = group(room, 4.55, 0, 3.2); plant(g, 1.45); return g; },
      lamp: () => { const g = group(room, 2.75, 0, -0.35); rod(g, 0.22, 0.24, 0.05, C.metal, 0, 0.05, 0); rod(g, 0.022, 0.022, 1.95, C.metal, 0, 1, 0);
        rod(g, 0.17, 0.3, 0.32, own("shade", new THREE.MeshStandardMaterial({ color: "#f6e3bf", emissive: "#ffc878", emissiveIntensity: 0.35, roughness: 0.9 })), 0, 2.05, 0); lampLight.position.set(0, 1.8, 0); g.add(lampLight); return g; },
      coffee: () => { const g = group(room, -5.45, 0, 0.35); box(g, 0.75, 0.9, 1.35, C.woodDark, 0, 0.45, 0, 0.04); box(g, 0.82, 0.06, 1.42, C.pot, 0, 0.93, 0, 0.02);
        box(g, 0.44, 0.56, 0.42, "#a4605a", -0.05, 1.24, -0.28, 0.07); box(g, 0.2, 0.1, 0.3, C.botDark, 0.2, 1.36, -0.28, 0.02); box(g, 0.3, 0.03, 0.34, C.metal, 0.12, 0.99, -0.28, 0.01);
        for (const [x, z] of [[0.1, 0.12], [-0.12, 0.28], [0.12, 0.42]]) rod(g, 0.06, 0.05, 0.11, C.paper, x, 1.02, z); return g; },
      shelf: () => { const g = group(room, -4.55, 0, -4.1); box(g, 1.5, 2.3, 0.05, C.woodDark, 0, 1.17, -0.19, 0.01); for (const x of [-0.75, 0.75]) box(g, 0.06, 2.34, 0.42, C.wood, x, 1.17, 0, 0.02);
        for (let r = 0; r < 5; r += 1) { box(g, 1.5, 0.05, 0.4, C.wood, 0, 0.06 + r * 0.56, 0, 0.01); if (r === 4) break; let x = -0.66;
          for (let b = 0; x < 0.5 - (r % 2) * 0.3; b += 1) { const h = 0.27 + ((b * 7 + r * 3) % 5) * 0.03, w = 0.07 + ((b * 5 + r) % 3) * 0.02; box(g, w, h, 0.26, SHIRT[(b * 3 + r * 5) % 8], x + w / 2, 0.09 + r * 0.56 + h / 2, 0.02, 0.008); x += w + 0.008; } }
        return g; },
      cat: () => { const g = group(room, -3.1, 0, 2.05), f = "#d98f4e", w = "#f6ead7"; rod(g, 0.5, 0.52, 0.12, "#8a9db0", 0, 0.08, 0); rod(g, 0.4, 0.4, 0.03, "#b7c4d0", 0, 0.145, 0);
        ball(g, 0.33, 0.2, 0.25, f, 0, 0.29, 0); ball(g, 0.17, 0.155, 0.16, f, 0.25, 0.34, 0.12); ball(g, 0.07, 0.05, 0.05, w, 0.33, 0.3, 0.24);
        for (const [x, z] of [[0.2, 0.2], [0.33, 0.06]]) { const e = put(g, geo("ear", () => new THREE.ConeGeometry(0.055, 0.12, 4)), f, x, 0.49, z); e.rotation.y = 0.6; }
        const tail = put(g, geo("tail", () => new THREE.TorusGeometry(0.27, 0.05, 12, 24, Math.PI * 0.9)), f, -0.03, 0.22, 0.05); tail.rotation.set(Math.PI / 2, 0, -0.4); return g; },
      records: () => { const g = group(room, 4.55, 0, 0.1); box(g, 0.75, 0.66, 1.25, C.wood, 0, 0.42, 0, 0.04); for (const z of [-0.5, 0.5]) box(g, 0.6, 0.1, 0.06, C.woodDark, 0, 0.05, z, 0.01);
        box(g, 0.56, 0.09, 0.6, C.botDark, 0, 0.8, -0.22, 0.02); rod(g, 0.22, 0.22, 0.015, "#1d2124", -0.02, 0.855, -0.24); rod(g, 0.07, 0.07, 0.018, "#c08a4a", -0.02, 0.857, -0.24); box(g, 0.25, 0.015, 0.02, C.pot, 0.12, 0.88, -0.02, 0.004).rotation.y = 0.7;
        for (let i = 0; i < 7; i += 1) box(g, 0.34, 0.34, 0.025, SHIRT[(i * 3) % 8], 0, 0.92, 0.2 + i * 0.045, 0.004).rotation.x = -0.12; return g; },
      fish: () => { const g = group(room, 4.75, 0, -1.55); box(g, 0.6, 0.72, 1.25, C.woodDark, 0, 0.37, 0, 0.03); const water = own("water", new THREE.MeshStandardMaterial({ color: "#8ccbd3", transparent: true, opacity: 0.55, roughness: 0.1, emissive: "#5fb3c0", emissiveIntensity: 0.25 }));
        box(g, 0.5, 0.58, 1.1, water, 0, 1.05, 0, 0.03).castShadow = false; box(g, 0.48, 0.07, 1.06, "#dcc9a1", 0, 0.8, 0, 0.01); box(g, 0.54, 0.04, 1.14, C.botDark, 0, 1.36, 0, 0.01);
        for (const [z, y] of [[-0.3, 1.1], [0.12, 1.2], [0.34, 1]]) { const f = group(g, 0.02, y, z); f.name = "fish"; ball(f, 0.035, 0.06, 0.1, "#ec8b3d"); ball(f, 0.012, 0.055, 0.05, "#f3b06d", 0, 0, -0.11); } return g; },
      arcade: () => { const g = group(room, 4.5, 0, -3.6); box(g, 0.95, 1.95, 0.8, "#46586a", 0, 0.99, -0.12, 0.04); box(g, 0.95, 0.1, 0.5, C.botDark, 0, 1.0, 0.36, 0.03); box(g, 0.76, 0.6, 0.04, own("arc", new THREE.MeshBasicMaterial({ color: C.glow })), 0, 1.42, 0.29, 0.02).castShadow = false;
        box(g, 0.87, 0.22, 0.05, own("sign", new THREE.MeshBasicMaterial({ color: "#f0c05a" })), 0, 1.84, 0.29, 0.02).castShadow = false; rod(g, 0.015, 0.015, 0.12, C.metal, -0.2, 1.1, 0.42); ball(g, 0.04, 0.04, 0.04, "#a4605a", -0.2, 1.17, 0.42);
        for (const x of [0.05, 0.17, 0.29]) rod(g, 0.032, 0.032, 0.03, "#f0c05a", x, 1.06, 0.44); arcadeLight.position.set(0, 1.4, 0.9); g.add(arcadeLight); return g; },
    };
    const built = new Map();

    // ── light: an afternoon, or an evening with the lamps on ──────────────────────────────────────
    const sky = new THREE.HemisphereLight("#fffaf0", "#b9b09f", 2), sun = new THREE.DirectionalLight("#ffe9cb", 3), fill = new THREE.DirectionalLight("#dfeaff", 0.9), deskLight = new THREE.PointLight("#ffc98a", 0, 7, 1.4);
    sun.position.set(-3, 12, 8.5); sun.castShadow = true; sun.shadow.mapSize.set(2048, 2048); Object.assign(sun.shadow.camera, { left: -9, right: 9, top: 9, bottom: -9, near: 1, far: 30 });
    sun.shadow.bias = -0.0004; sun.shadow.normalBias = 0.03; sun.shadow.radius = 5; fill.position.set(8, 6, 2); deskLight.position.set(0.6, 2.6, 1.6);
    scene.add(sky, sun, fill, deskLight);
    const light = (night) => {
      renderer.toneMappingExposure = night ? 0.92 : 1.04;
      sky.intensity = night ? 0.72 : 2; sky.color.set(night ? "#a9bcd6" : "#fffaf0"); sky.groundColor.set(night ? "#4a4238" : "#b9b09f");
      sun.intensity = night ? 0.85 : 3; sun.color.set(night ? "#b9cdf0" : "#ffe9cb"); fill.intensity = night ? 0.25 : 0.9; deskLight.intensity = night ? 16 : 0;
      lampLight.intensity = night ? 11 : 1.2; arcadeLight.intensity = night ? 5 : 0.8;
      pane.color.set(night ? "#33475c" : C.glass); pane.emissive.set(night ? "#1d2f45" : "#bfdfe6"); wake();
    };

    // ── the line itself ───────────────────────────────────────────────────────────────────────────
    const figures = new Map();   // key -> who stands there: { f, holder, path, walk, leave }
    const marker = put(room, geo("cursor", () => new THREE.RingGeometry(0.42, 0.49, 48)),
      own("cursor", new THREE.MeshBasicMaterial({ color: C.hand, side: THREE.DoubleSide })), 0, 0.08, 0);
    marker.rotation.x = -Math.PI / 2;
    marker.castShadow = false;
    let papers = [], moving = 0, lastDraw = 0;
    const wake = () => { moving = performance.now() + 700; };
    const drop = (key, fig) => { room.remove(fig.holder); figures.delete(key); };
    const people = (list) => {
      const now = list.slice(0, SHOWN), first = !figures.size;
      now.forEach((p, i) => {
        let fig = figures.get(p.key);
        if (fig?.leave) { drop(p.key, fig); fig = null; }
        if (!fig) {
          const holder = group(room, ...(first || still ? [LINE[i][0], 0.02, LINE[i][1]] : [DOOR[0], 0.02, DOOR[1]])), f = p.agent ? agent(holder) : person(holder, lookOf(p.look));
          if (p.agent) f.light.color.set(C.hand); else holds[p.holds]?.(f.arms[1]);
          holder.traverse((o) => { o.userData.key = p.key; });
          fig = { f, holder, at: i, seed: hash(p.key) % 97, path: [], leave: null, facing: 0 };
          figures.set(p.key, fig);
        }
        fig.at = i; fig.path = [LINE[i]];
        if (still) { holder0(fig, LINE[i]); }
      });
      for (const [key, fig] of figures) if (!now.some((p) => p.key === key) && !fig.leave) go(fig, null);
      wake();
    };
    const holder0 = (fig, [x, z]) => fig.holder.position.set(x, 0.02, z);
    // they leave: past the desk and out of the other door - with a small hop if it was settled, straight out if it was not
    const go = (fig, move) => { fig.leave = { at: performance.now(), glad: !!move && move !== "later" }; fig.path = fig.at === 0 ? OUT.map((p) => p) : [[DOOR[0], DOOR[1]]]; if (still) fig.path = []; };
    const fly = (from, to, up, then, plane = false) => {
      const m = plane ? put(room, geo("plane", () => { const g = new THREE.BufferGeometry(); g.setAttribute("position", new THREE.BufferAttribute(new Float32Array([0, 0, 0.34, -0.22, 0.05, -0.2, 0, 0, -0.16, 0, 0, 0.34, 0, 0, -0.16, 0.22, 0.05, -0.2, 0, 0, 0.34, 0, -0.1, -0.16, 0, 0, -0.16]), 3)); g.computeVertexNormals(); return g; }),
        own("plane", new THREE.MeshStandardMaterial({ color: "#ffffff", side: THREE.DoubleSide, roughness: 0.8 })), ...from) : box(room, 0.3, 0.02, 0.38, C.paper, ...from, 0.006);
      papers.push({ m, from: new THREE.Vector3(...from), to: new THREE.Vector3(...to), up, at: performance.now(), ms: plane ? 1150 : 620, then }); wake();
    };
    let count = 0;
    const stack = (n) => { count = n; sheets.forEach((s, i) => { s.visible = i < n; }); };
    const act = ({ move, key }) => {
      const fig = figures.get(key); if (fig && !fig.leave) go(fig, move);
      if (still || !move) return;
      const here = [0.5, 1.12, 1.2];
      if (move === "sent" || move === "approved") fly(here, [1.2, 3.1, B - 0.6], 1.1, null, true);
      else if (move === "handed" || move === "answered") { const p = posts.find((x) => !x.state) || posts[1]; fly(here, [p.g.position.x, 1.05, p.g.position.z + 0.05], 1.3); }
      else if (move !== "later") fly(here, [0.73, 1.08 + count * 0.016, 0.42], 0.5, () => stack(Math.min(sheets.length, count + 1)));
    };
    const seats = (list) => { posts.forEach((p, i) => { p.state = list[i]?.state || ""; p.bot.root.visible = !!p.state; p.lit.color.set(p.state ? "#22323a" : "#4a565d"); p.rows.forEach((r) => { r.visible = !!p.state; });
      p.bot.light.color.set(p.state === "waiting" ? C.hand : C.glow); p.turn = p.state === "waiting" ? 0.35 : Math.PI; }); wake(); };
    const things = (list) => { for (const k of Object.keys(make)) if (list.includes(k) && !built.has(k)) { const g = make[k](); built.set(k, { g, at: performance.now() }); g.userData.size = g.scale.x; } wake(); };

    // ── seen and pressed ──────────────────────────────────────────────────────────────────────────
    const ray = new THREE.Raycaster(), at = new THREE.Vector2();
    const under = (e) => { const r = renderer.domElement.getBoundingClientRect(); at.set(((e.clientX - r.left) / r.width) * 2 - 1, 1 - ((e.clientY - r.top) / r.height) * 2); ray.setFromCamera(at, camera);
      for (const h of ray.intersectObjects([...figures.values()].filter((f) => !f.leave).map((f) => f.holder), true)) return h.object.userData.key; return null; };
    let over = null;
    const onMove = (e) => { over = under(e); renderer.domElement.style.cursor = over ? "pointer" : ""; wake(); };
    const onClick = (e) => { const k = under(e); if (k) props.current.onPick?.(k); };
    const onLeave = () => { over = null; wake(); };
    renderer.domElement.addEventListener("pointermove", onMove); renderer.domElement.addEventListener("click", onClick); renderer.domElement.addEventListener("pointerleave", onLeave);

    const size = () => {
      const w = Math.max(1, host.clientWidth), h = Math.max(1, host.clientHeight), free = Math.max(200, w - props.current.right);
      renderer.setSize(w, h, false);
      // the whole room fits in what the card leaves free, and stands in the middle of it
      const span = Math.max(15.1 / free, 10.5 / h), shift = ((w - free) / 2) * span, up = 0.6;
      Object.assign(camera, { left: (-w * span) / 2 + shift, right: (w * span) / 2 + shift, top: (h * span) / 2 + up, bottom: (-h * span) / 2 + up });
      camera.updateProjectionMatrix(); wake();
    };
    const watch = new ResizeObserver(size); watch.observe(host);
    api.current = { people, seats, things, light, act, size, stack };
    things(props.current.things || []);
    size();

    const v = new THREE.Vector3(), clock = new THREE.Clock();
    let frame = 0;
    const draw = () => {
      frame = requestAnimationFrame(draw);
      const t = performance.now();
      if (!props.current.active) { clock.getDelta(); return; }
      if (t > moving && t - lastDraw < 60) return;               // nothing is walking: a quiet room is drawn a few times a second
      lastDraw = t;
      const dt = Math.min(clock.getDelta(), 0.08), s = t / 1000;
      marker.visible = false;
      for (const [key, fig] of [...figures]) {
        const { holder, f } = fig, p = holder.position, to = fig.path[0], gone = fig.leave ? (t - fig.leave.at) / 1000 : 0, glad = fig.leave?.glad && gone < 0.38;
        let walking = false;
        if (to && !glad) {
          const dx = to[0] - p.x, dz = to[1] - p.z, d = Math.hypot(dx, dz), step = dt * (fig.leave ? 5.2 : 3.6);
          if (d <= step) { p.x = to[0]; p.z = to[1]; fig.path.shift(); } else { p.x += (dx / d) * step; p.z += (dz / d) * step; fig.facing = Math.atan2(dx, dz); }
          walking = d > 0.02;
        }
        if (fig.leave && !fig.path.length) { drop(key, fig); wake(); continue; }
        const next = fig.at > 0 ? LINE[fig.at - 1] : null;
        if (!walking && !fig.leave) fig.facing = next ? Math.atan2(next[0] - p.x, next[1] - p.z) : Math.PI / 2 - 0.12;
        const turn = Math.atan2(Math.sin(fig.facing - holder.rotation.y), Math.cos(fig.facing - holder.rotation.y));
        holder.rotation.y += turn * Math.min(1, dt * 11);
        const k = s * 11 + fig.seed, hop = glad ? Math.sin((gone / 0.38) * Math.PI) * 0.2 : 0;
        p.y = 0.02 + hop;
        f.body.position.y = f.y + (walking ? Math.abs(Math.sin(k)) * 0.045 : Math.sin(s * 1.8 + fig.seed) * 0.008);
        f.legs.forEach((l, i) => { l.rotation.x = walking ? Math.sin(k + i * Math.PI) * 0.62 : 0; });
        const front = fig.at === 0 && !fig.leave && !walking;
        f.arms.forEach((a, i) => { a.rotation.x = walking ? Math.sin(k + (1 - i) * Math.PI) * 0.45 : i ? (front ? -0.95 + Math.sin(s * 1.5) * 0.04 : -0.35) : glad ? -2.7 : 0; });
        f.head.rotation.y = walking ? 0 : Math.sin(s * 0.55 + fig.seed) * (front ? 0.06 : 0.28);
        const picked = props.current.selected === key && !fig.leave;
        if (picked) {
          marker.visible = true;
          marker.position.set(p.x, 0.08, p.z);
          if (!walking && !still) f.arms[0].rotation.x = -2.6 + Math.sin(s * 7) * 0.3;
        }
        const lit = (picked || over === key) && !fig.leave ? 1.06 : 1; holder.scale.setScalar(holder.scale.x + (lit - holder.scale.x) * Math.min(1, dt * 14));
        if (walking || glad || Math.abs(turn) > 0.02) wake();
      }
      for (const [key, node] of tags.current) { const fig = figures.get(key), show = fig && !fig.leave; node.style.opacity = show ? ((props.current.selected ? props.current.selected === key : fig.at === 0 || over === key) ? 1 : 0) : 0; if (!show) continue;
        v.set(fig.holder.position.x, 2.18, fig.holder.position.z).project(camera); node.style.transform = `translate(-50%, -100%) translate(${(v.x * 0.5 + 0.5) * host.clientWidth}px, ${(0.5 - v.y * 0.5) * host.clientHeight}px)`; }
      papers = papers.filter((p) => { const k = ease((t - p.at) / p.ms), was = p.m.position.clone(); p.m.position.lerpVectors(p.from, p.to, k).y += Math.sin(k * Math.PI) * p.up;
        if (p.ms > 1000) { v.copy(p.m.position).multiplyScalar(2).sub(was); p.m.lookAt(v); p.m.scale.setScalar(1.25 - k * 0.6); } wake(); if (k < 1) return true; room.remove(p.m); p.then?.(); return false; });
      posts.forEach((p, i) => { const r = p.bot.root, d = Math.atan2(Math.sin(p.turn - r.rotation.y), Math.cos(p.turn - r.rotation.y)); r.rotation.y += d * Math.min(1, dt * 6); if (Math.abs(d) > 0.02) wake(); if (!p.state) return;
        const busy = p.state !== "waiting"; p.bot.body.position.y = p.bot.y + Math.sin(s * 2 + i) * 0.012; p.bot.arms.forEach((a, n) => { a.rotation.x = busy ? -1.25 + Math.sin(s * 9 + n * 2.4 + i) * 0.1 : n ? 0 : -2.8 + Math.sin(s * 3) * 0.12; });
        p.rows.forEach((row, n) => { row.scale.x = busy ? 0.55 + 0.45 * Math.abs(Math.sin(s * 0.7 + n * 1.3 + i)) : 1; }); });
      you.body.position.y = you.y + Math.sin(s * 1.7) * 0.007; you.head.rotation.y = Math.sin(s * 0.5) * 0.08;
      for (const [k, b] of built) { const g = b.g, q = (t - b.at) / 520; if (!b.in) { b.in = q >= 1; g.scale.setScalar(g.userData.size * (still ? 1 : q >= 1 ? 1 : 1 + 1.7 * Math.pow(q - 1, 3) + 0.7 * Math.pow(q - 1, 2))); wake(); }
        if (k === "fish") g.children.filter((c) => c.name === "fish").forEach((c, i) => { c.position.z = Math.sin(s * (0.4 + i * 0.13) + i * 2) * 0.36; c.rotation.y = Math.cos(s * (0.4 + i * 0.13) + i * 2) > 0 ? 0 : Math.PI; });
        if (k === "cat") g.scale.y = g.userData.size * (1 + Math.sin(s * 1.4) * 0.012); }
      renderer.render(scene, camera);
    };
    draw();
    return () => {
      cancelAnimationFrame(frame); watch.disconnect(); api.current = null;
      renderer.domElement.removeEventListener("pointermove", onMove); renderer.domElement.removeEventListener("click", onClick); renderer.domElement.removeEventListener("pointerleave", onLeave);
      geos.forEach((g) => g.dispose()); mats.forEach((m) => m.dispose()); renderer.dispose(); renderer.forceContextLoss(); renderer.domElement.remove();
    };
  }, []);
  // the scene is built once; what it was first drawn with is handed to it here, after it is
  useEffect(() => { const a = api.current; if (!a) return; a.light(dark); a.seats(seats); a.things(things); a.people(people); }, []);

  return (
    <div ref={hostRef} data-tq-office="" style={{ position: "absolute", inset: 0, overflow: "hidden" }}>
      <style>{"[data-tq-office] canvas{display:block;width:100%;height:100%}[data-tq-office] span{position:absolute;left:0;top:0;pointer-events:none;white-space:nowrap;font:600 12.5px/1 'IBM Plex Sans',sans-serif;color:var(--tq-text,#262521);opacity:0;transition:opacity .15s;padding:6px 9px;border-radius:8px;background:var(--tq-panel,#fffdfb);border:1px solid var(--tq-border,#e1dcd5)}@media (max-width:899px){[data-tq-office] span{display:none}}"}</style>
      {people.slice(0, SHOWN).map((p) => <span key={p.key} ref={(n) => { if (n) tags.current.set(p.key, n); else tags.current.delete(p.key); }}>{p.who}</span>)}
    </div>
  );
}
