// Records the prompt-pills design mock (mock.html) as the owner will watch it.
//   node recordings/intent-pills/record.mjs            -> intent-pills.mp4 (1440x900), intent-pills-zoom.mp4 (2x on the box), frames/*.png
// Plays at 2x (a 2880x1800 window, the page at zoom 2: headless screencast frames are always 1 device px per CSS px) so the
// close-up is cut from real pixels, not an upscale. Needs ffmpeg on PATH.
import { createRequire } from 'node:module';
import { execFileSync } from 'node:child_process';
import { mkdirSync, rmSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

// playwright through require: it resolves a global install (NODE_PATH) as well as website/node_modules
const { chromium } = createRequire(import.meta.url)('playwright');
const here = dirname(fileURLToPath(import.meta.url));
const tmp = join(here, '.raw');
rmSync(tmp, { recursive: true, force: true }); mkdirSync(tmp, { recursive: true });
mkdirSync(join(here, 'frames'), { recursive: true });

const W = 1440, H = 900, S = 2;
// SLOW: the page plays at 1/SLOW speed (every animation through CDP, the page's own timers through window.SLOW, the hand's waits
// here) and the frames are laid back on real time - the screencast manages ~23 fps at 2880x1800, which is 3-4 frames for a
// 160 ms transition; slowed 3x it is ~70
const SLOW = 3;
const browser = await chromium.launch();
const ctx = await browser.newContext({ viewport: { width: W * S, height: H * S } });
const page = await ctx.newPage();
// Playwright's own recorder draws at 1x whatever the scale: frames come from the CDP screencast instead, each kept with its
// timestamp, and ffmpeg lays them on a steady 30 fps clock afterwards
const cdp = await ctx.newCDPSession(page);
const shots = [];
let n = 0;
cdp.on('Page.screencastFrame', async ({ data, metadata, sessionId }) => {
  const f = join(tmp, `s${String(n++).padStart(5, '0')}.jpg`);
  writeFileSync(f, Buffer.from(data, 'base64'));
  shots.push({ f, t: metadata.timestamp });
  cdp.send('Page.screencastFrameAck', { sessionId }).catch(() => {});
});
page.on('pageerror', (e) => { console.error('page error:', e.message); process.exitCode = 1; });
const t0 = Date.now();
const marks = [];
await page.goto(pathToFileURL(join(here, 'mock.html')).href);
await page.evaluate(([s, slow]) => { document.documentElement.style.zoom = s; window.SLOW = slow; return document.fonts.ready; }, [S, SLOW]);
await cdp.send('Animation.enable');
await cdp.send('Animation.setPlaybackRate', { playbackRate: 1 / SLOW });
await cdp.send('Page.startScreencast', { format: 'jpeg', quality: 92, maxWidth: W * S, maxHeight: H * S, everyNthFrame: 1 });

// a human hand: 70-150 ms a key, a little longer after a space; seeded so every take is the same
let seed = 7; const rnd = () => ((seed = (seed * 16807) % 2147483647) / 2147483647);
const wait = (ms) => page.waitForTimeout(ms * SLOW);
const type = async (s) => { for (const ch of s) { await page.keyboard.type(ch); await wait(70 + rnd() * 80 + (ch === ' ' ? 60 : 0)); } };
const press = async (k, hold = 0) => { await page.keyboard.press(k); if (hold) await wait(hold); };
const cap = (t) => page.evaluate((t) => window.caption(t), t);
// a key frame: the whole screen at 2x, as his own display draws it
const frame = async (name) => { marks.push(name); await page.screenshot({ path: join(here, 'frames', `${name}.png`) }); };

await wait(1200);
await cap('He types in the task’s box');
await type('email er');
await wait(350); await cap('Choices rise as pills - an act, a person, a task. The first is Tab');
await wait(900); await frame('1-pills-and-ghost'); await wait(700);
await cap('Tab: the ghost pill becomes a chip in his words');
await press('Tab', 900); await frame('2-email-chip');
await cap('He keeps typing');
await type('i'); await wait(700);
await press('Tab', 900);
await cap('Backspace takes a chip whole');
await press('Backspace', 1100);
await type('eri'); await wait(350); await press('Tab', 700);
await cap('');
await type(' about the Q3'); await wait(500); await frame('3-two-chips-task-pill');
await type(' numbers'); await wait(800);
await cap('Enter: his line goes up with its chips - the agent starts at once');
await press('Enter', 700); await frame('4-sent-working'); await wait(1900);

await cap(''); await wait(400);
await page.evaluate(() => window.resetChat()); await wait(500);
await cap('Take 2 - @ lists people only');
await type('@'); await wait(1000); await frame('5-at-people');
await cap('Arrows move the highlight, Enter picks');
await press('ArrowDown', 800); await press('Enter', 900);
await cap('/ lists acts only');
await type('/'); await wait(1000);
await press('ArrowDown', 500); await press('ArrowDown', 700); await frame('6-slash-acts');
await press('Enter', 800);
await cap('');
await type(' a call with Er'); await wait(500); await press('Tab', 600);
await type(' next week'); await wait(700);
await press('Enter', 2600);
await cap(''); await wait(600);

await cdp.send('Page.stopScreencast');
await ctx.close(); await browser.close();
// a still page sends no frames: each frame lasts until the next one
const list = shots.map((s, i) => `file '${s.f}'\nduration ${(((shots[i + 1]?.t ?? s.t + 0.5) - s.t) / SLOW).toFixed(4)}`).join('\n') + `\nfile '${shots.at(-1).f}'\n`;
const raw = join(tmp, 'list.txt'); writeFileSync(raw, list);
const span = shots.at(-1).t - shots[0].t;
console.log('screencast', shots.length, 'frames over', (span / SLOW).toFixed(1), 's of real time =', (shots.length * SLOW / span).toFixed(1), 'fps');
console.log('recorded in', ((Date.now() - t0) / 1000).toFixed(1), 's; frames:', marks.join(', '));

const ff = (...a) => execFileSync('ffmpeg', ['-loglevel', 'error', '-y', ...a], { stdio: 'inherit' });
const enc = ['-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-crf', '18', '-preset', 'slow', '-movflags', '+faststart', '-r', '60'];
ff('-f', 'concat', '-safe', '0', '-i', raw, '-vf', `scale=${W}:${H}:flags=lanczos`, ...enc, join(here, 'intent-pills.mp4'));
// the close-up: the chat's foot, the pill lane and the whole box with its Send - the task panel's full width, 1004x565 CSS px
// (16:9) from the 2x pixels,
// 1920x1080 out: ~1.9x what the full video shows
const [cx, cy, cw, ch] = [418, 335, 1004, 565].map((v) => v * S);
ff('-f', 'concat', '-safe', '0', '-i', raw, '-vf', `crop=${cw}:${ch}:${cx}:${cy},scale=1920:1080:flags=lanczos`, ...enc, join(here, 'intent-pills-zoom.mp4'));
rmSync(tmp, { recursive: true, force: true });
