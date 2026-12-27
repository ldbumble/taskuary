// The README hero: the game being played - a line at your desk, a reply sent, things closed, a round won (the owner, 2026-10-08: "the main hero
// shot should be of the game in the assistant"). Real UI, the demo's fictional data; nothing is connected and nothing leaves the page.
// npm exec --yes --package=node@22 -- node website/capture-hero.mjs [--probe | --encode] [--video out.mp4]   (FFMPEG_PATH, or python with imageio_ffmpeg)
//   --encode re-encodes the frames already in .codex-tmp/hero without opening a browser; --video writes the same frames as an mp4 too
import { build, preview } from 'vite';
import { mkdir, writeFile, rm } from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { execFileSync } from 'node:child_process';
import { launch } from './browser.mjs';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const scratch = path.join(root, '.codex-tmp/hero'), args = process.argv, video = args.includes('--video') ? path.resolve(args[args.indexOf('--video') + 1]) : '';
const W = 1280, H = 810, FPS = 20, STEP = 1000 / FPS;
// An animated WebP, not a GIF (2026-10-09): a walking crowd changes pixels all over the frame, and 256 colours a frame put 20 fps of it at
// 20 MB; WebP carries the same motion at a third of that. GitHub and PyPI show it like an image.
const encode = () => {
  const ffmpeg = process.env.FFMPEG_PATH || execFileSync('python', ['-c', 'import imageio_ffmpeg; print(imageio_ffmpeg.get_ffmpeg_exe())'], { encoding: 'utf8' }).trim();
  const run = (...out) => execFileSync(ffmpeg, ['-y', '-v', 'error', '-framerate', String(FPS), '-i', path.join(scratch, '%05d.png'), ...out]);
  run('-vf', 'scale=1120:-1:flags=lanczos', '-c:v', 'libwebp_anim', '-quality', '74', '-compression_level', '6', '-loop', '0', path.join(root, 'docs/hero.webp'));
  if (video) run('-vf', 'crop=trunc(iw/2)*2:trunc(ih/2)*2', '-c:v', 'libx264', '-crf', '18', '-pix_fmt', 'yuv420p', '-movflags', '+faststart', video);
};
if (args.includes('--encode')) { encode(); process.exit(0); }

await rm(scratch, { recursive: true, force: true }); await mkdir(scratch, { recursive: true });
// the demo as it ships, built once: the dev server meets the game's own libraries late and reloads the page under the camera
const demo = { root: path.join(root, 'website'), mode: 'demo', base: './', logLevel: 'error', build: { outDir: path.join(scratch, '../hero-site'), emptyOutDir: true } };
await build(demo);
const server = await preview({ ...demo, preview: { host: '127.0.0.1', port: 4179 } });
const origin = server.resolvedUrls.local[0].replace(/\/$/, '');
const browser = await launch({ args: ['--no-sandbox', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
const page = await browser.newPage(), errors = [];
page.on('pageerror', (e) => errors.push(e.stack || e.message));
const delay = (ms) => new Promise((r) => setTimeout(r, ms));
await page.setViewport({ width: W, height: H, deviceScaleFactor: 1.5 });
// THE CLOCK IS OURS (2026-10-09, the owner: "the movement looks stilted"): frames taken whenever a screenshot finished lurched. The page's time -
// performance.now, requestAnimationFrame, the timers and every CSS animation - moves only when tick() says, by exactly one frame per screenshot.
await page.evaluateOnNewDocument(() => {
  // a player some days in: a plant, a lamp, the coffee machine and the books are theirs, and this round brings the cat
  localStorage.setItem('taskuary.line.v1', JSON.stringify({ cleared: 57, day: '2026-01-01', today: 0, days: 0, best: 12 }));
  const real = performance.now.bind(performance), raf = window.requestAnimationFrame.bind(window), later = window.setTimeout.bind(window), never = window.clearTimeout.bind(window);
  let t = 0, held = false, q = [], timers = [], id = 1e6;
  const played = new WeakMap();
  performance.now = () => held ? t : real();
  window.requestAnimationFrame = (cb) => held ? (q.push(cb), q.length) : raf(cb);
  window.setTimeout = (cb, ms = 0, ...a) => held ? (timers.push({ id: ++id, at: t + ms, cb: () => cb(...a) }), id) : later(cb, ms, ...a);
  window.clearTimeout = (n) => { timers = timers.filter((x) => x.id !== n); never(n); };
  window.__hold = () => { t = real(); held = true; };
  window.__tick = (ms) => { t += ms;
    const due = timers.filter((x) => x.at <= t); timers = timers.filter((x) => x.at > t); due.forEach((x) => x.cb());
    const run = q; q = []; run.forEach((cb) => cb(t));
    for (const a of document.getAnimations()) { const at = (played.get(a) ?? -ms) + ms, end = a.effect?.getComputedTiming().endTime ?? 0; played.set(a, at); if (at >= end) a.finish(); else { a.pause(); a.currentTime = at; } } };
});
try {
  await page.goto(origin + '/?demo=explore', { waitUntil: 'networkidle0', timeout: 120000 });
  await page.click('[data-tq-view="game"]'); await page.waitForSelector('[data-tq-visitor] h2', { timeout: 60000 });
  await page.waitForSelector('[data-tq-office] canvas', { timeout: 60000 });     // a blank page is no hero
  await page.evaluate(() => document.activeElement?.blur());
  // the story opens on a reply ready to send: whoever stands before it is let wait
  const front = () => page.evaluate(() => document.querySelector('[data-tq-visitor] h2')?.innerText || '');
  for (let i = 0; i < 12 && !/^AP cutover/.test(await front()); i++) { await page.keyboard.press('w'); await delay(400); }
  await delay(6000);
  await page.evaluate(() => { const c = document.createElement('div'); c.id = 'hero-cursor';
    c.innerHTML = '<svg width="26" height="26" viewBox="0 0 24 24"><path d="M5 2.5v17l4.6-4.3 2.9 6.6 3.1-1.4-2.9-6.4h6.2z" fill="#1d2124" stroke="#fff" stroke-width="1.5" stroke-linejoin="round"/></svg>';
    c.style.cssText = 'position:fixed;left:0;top:0;z-index:99999;pointer-events:none;filter:drop-shadow(0 1px 2px rgba(0,0,0,.3))'; document.body.append(c); });
  if (args.includes('--probe')) {
    await page.screenshot({ path: path.join(scratch, 'probe.png') });
    await writeFile(path.join(scratch, 'probe.txt'), await page.evaluate(() => document.body.innerText));
    console.log('probe', errors);
  } else {
    // ...and an animation that starts while a picture is being taken waits for its first tick too: the browser's own rate is nothing
    const cdp = await page.createCDPSession(); await cdp.send('Animation.enable'); await cdp.send('Animation.setPlaybackRate', { playbackRate: 0 });
    let n = 0, cursor = [860, 760];
    const at = async ([x, y]) => { cursor = [x, y]; await page.evaluate((x, y) => { document.getElementById('hero-cursor').style.transform = `translate(${x - 5}px, ${y - 2}px)`; }, x, y); };
    const frame = async () => { await page.evaluate((ms) => window.__tick(ms), STEP); await delay(8); await page.screenshot({ path: path.join(scratch, `${String(n++).padStart(5, '0')}.png`) }); };
    const stay = async (ms) => { for (let t = 0; t < ms; t += STEP) await frame(); };
    // a button by its words: the cursor goes to it, rests a moment, presses
    const press = async (words, rest = 350) => {
      const to = await page.evaluate((w) => { const b = [...document.querySelectorAll('[data-tq-game] button')].find((e) => e.innerText.trim() === w && !e.disabled && e.checkVisibility({ visibilityProperty: true })); if (!b) return null; b.scrollIntoView({ block: 'nearest' }); const r = b.getBoundingClientRect(); return [r.x + r.width * 0.55, r.y + r.height * 0.6]; }, words);
      if (!to) throw new Error(`no "${words}" on: ${await page.evaluate(() => document.querySelector('[data-tq-game]').innerText)}`);
      const from = cursor, steps = 11;
      for (let i = 1; i <= steps; i++) { const k = i / steps, e = k * k * (3 - 2 * k); await at([from[0] + (to[0] - from[0]) * e, from[1] + (to[1] - from[1]) * e]); await frame(); }
      await page.mouse.move(...to); await stay(rest); await page.mouse.click(...to);
    };
    await page.evaluate(() => window.__hold()); await at(cursor); await stay(1500);
    await press('Send', 700); await stay(900); await press('Mark done'); await stay(2100);        // a reply goes out of the window, and the task with it
    await press('Send', 500); await stay(700); await press('Mark done', 200); await stay(2000);
    await press('Let them wait', 500); await stay(1700);                                         // not now: to the back of the line
    await press('Make it a task', 500); await stay(1900);
    await press('Mark done', 1300); await stay(2000);                                            // what an agent found, read and closed
    await press('Reply', 500); await stay(300);
    for (const c of 'Signed off. Post it.') { await page.keyboard.type(c); await frame(); }
    await press('Send', 300); await stay(4200);                                                  // five: the round is over, and the cat is in
    if (errors.length) throw new Error(errors.join('\n'));
    encode();
    console.log(`hero: ${n} frames at ${FPS} fps`);
  }
} catch (e) { await page.screenshot({ path: path.join(scratch, 'failed.png') }).catch(() => {}); console.error(e, errors.join('\n')); process.exitCode = 1; } finally { await browser.close(); await server.close(); process.exit(process.exitCode); }
