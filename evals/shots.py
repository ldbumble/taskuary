"""THE SCREEN, PHOTOGRAPHED (the owner, 2026-11-30: "take picture of every single type of card/image/visual to ensure it looks right"): the
task's page as the app serves it, in a headless Chrome of the run's own, shot each time something waits on him and at the end - the whole
chat, then every card and view by itself - with the empty-space measure the walks use (website/browser/gaps.mjs, read from that file, never
copied) run on each. No Node: Chrome's DevTools socket, spoken by the client the app itself uses (taskuary.signin.Cdp)."""
import base64, json, os, re, shutil, socket, subprocess, time, urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
CARDS = '[data-tq-review-card], [data-tq-card-view], [data-tq-held-steps], [data-tq-passed], [data-tq-turn-file]'
MAX_FRAMES = 6000

# THE PAGE, SAMPLED ON EVERY CHANGE (the walks watch website/browser/recorder.mjs's frames for a flicker, a jump, a blank beat; this is that, as
# data): put into the camera's page before anything of the app loads, it writes one compact frame each time the page changes (a mutation, a
# scroll; at most every 50 ms, and every 250 ms regardless) while a task is open - what the chat holds in order, each card's box and state,
# whether the agent is drawn at work, the rail row's state and the task header's, the chat's scroll. The camera drains them (Camera.drain) and
# the scorer reads them (score.frames_rules). A frame taken while the camera itself moved the page (a shot's scroll, a page's reload) says so
# (`cam`), and `L` names the page's load: a reload starts a new one.
SAMPLER = r"""(() => {
  if (window.__tqSampler) return; window.__tqSampler = 1;
  const F = window.__tqFrames = [], L = Math.random().toString(36).slice(2, 8), R = Math.round;
  let last = "", due = 0, timer = 0;
  const top = (e) => !e.parentElement || !e.parentElement.closest("[data-tq-act-state]");
  const snap = () => {
    timer = 0; due = Date.now();
    const m = /task=(\d+)/.exec(location.hash || ""), tid = m ? +m[1] : null;
    const page = tid && document.querySelector(`[data-tq-task-page="${tid}"]`), vp = page && page.querySelector(".tq-aui-viewport");
    const f = { task: tid, cam: window.__tqCam ? 1 : 0, items: [], cards: [], work: 0, rail: null, head: null, sc: null };
    if (tid) {
      const r = document.querySelector(`[data-tq-tid="${tid}"] [data-tq-status]`); f.rail = r ? r.getAttribute("data-tq-status") : null;
      const h = page && page.querySelector("[data-tq-task-head] [data-tq-status-pill]"); f.head = h ? h.getAttribute("data-tq-status-pill") : null;
    }
    if (vp) {
      const vr = vp.getBoundingClientRect(), y0 = vr.top - vp.scrollTop;
      f.sc = [R(vp.scrollTop), R(vp.scrollHeight), R(vp.clientHeight)];
      for (const e of vp.querySelectorAll("[data-tq-item]")) {
        if (e.parentElement && e.parentElement.closest("[data-tq-item]")) continue;
        const b = e.getBoundingClientRect();
        if (!b.width && !b.height) continue;
        const kind = e.classList.contains("tq-aui-user") ? "line" : e.hasAttribute("data-tq-turn") ? "turn" : e.classList.contains("tq-aui-press") ? "press" : "item";
        f.items.push([String(e.getAttribute("data-tq-item")), kind, R(b.top - y0), R(b.height)]);
      }
      let i = 0;
      for (const c of vp.querySelectorAll("[data-tq-act-state]")) {
        if (!top(c)) continue;
        const b = c.getBoundingClientRect(); i++;
        if (!b.width && !b.height) continue;
        const key = c.getAttribute("data-tq-review-card") || c.getAttribute("data-tq-passed") || (c.hasAttribute("data-tq-held-steps") ? "held:" + c.getAttribute("data-tq-held-steps") : "") || "#" + i;
        const it = c.closest("[data-tq-item]"), hd = c.querySelector("[data-tq-card-head]");
        const tab = c.querySelector('[data-tq-tab-state][aria-selected="true"], [data-tq-tab][aria-selected="true"]');
        // ...the agent's words in the same turn as this card (its [data-tq-said] blocks, none inside a card)
        const words = it ? [...it.querySelectorAll("[data-tq-said]")].filter((w) => !w.closest("[data-tq-act-state]")).reduce((n, w) => n + (w.innerText || "").trim().length, 0) : 0;
        f.cards.push({ k: String(key), s: c.getAttribute("data-tq-act-state") || "", w: R(b.width), h: R(b.height), y: R(b.top - y0), item: it ? String(it.getAttribute("data-tq-item")) : "",
                       inert: c.closest("[inert]") ? 1 : 0, tab: tab ? (tab.textContent || "").trim().slice(0, 40) : "", words,
                       vis: b.bottom > vr.top && b.top < vr.bottom ? 1 : 0, hd: hd ? R(hd.getBoundingClientRect().top - vr.top) : null, tall: b.height > vr.height ? 1 : 0 });
      }
      f.work = page.querySelector('[data-tq-working], [data-tq-working-line], [data-tq-turn="working"], [data-tq-turn="starting"]') ? 1 : 0;
    }
    if (!tid) return;
    const k = JSON.stringify(f);
    if (k === last && Date.now() - (F.length ? F[F.length - 1].t * 1000 : 0) < 2000) return;
    last = k; f.t = Date.now() / 1000; f.L = L;
    if (F.length < """ + str(MAX_FRAMES) + """) F.push(f);
  };
  const soon = () => { if (!timer) timer = setTimeout(snap, Math.max(0, 50 - (Date.now() - due))); };
  const go = () => {
    new MutationObserver(soon).observe(document.documentElement, { subtree: true, childList: true, attributes: true, characterData: true });
    document.addEventListener("scroll", soon, true); addEventListener("hashchange", soon); setInterval(snap, 250); snap();
  };
  if (document.documentElement) go(); else addEventListener("DOMContentLoaded", go);
})()"""


# ...a card taller than the chat, scrolled so it spans the chat's top: where its sticky head stands then (walk check: pinned at the chat's top)
STICKY = f"""(async () => {{ const c = document.querySelectorAll({json.dumps(CARDS)})[$I], v = c && c.closest(".tq-aui-viewport"), h = c && c.querySelector("[data-tq-card-head]");
  if (!c || !v || !h) return null; const vr = v.getBoundingClientRect(), r = c.getBoundingClientRect(); if (r.height <= vr.height) return null;
  v.scrollTop += (r.top - vr.top) + r.height / 2 - vr.height / 2; await new Promise((ok) => setTimeout(ok, 250));
  const b = c.getBoundingClientRect(), hb = h.getBoundingClientRect();
  return {{ card: c.getAttribute("data-tq-review-card") || "", card_top: Math.round(b.top - vr.top), head_top: Math.round(hb.top - vr.top), pad: parseFloat(getComputedStyle(v).paddingTop) || 0 }}; }})()"""
LINKS = """(() => { const v = document.querySelector("[data-tq-task-page] .tq-aui-viewport"), L = "[data-tq-home-path], [data-tq-local-path], [data-tq-turn-file], [data-tq-shown-folder]";
  if (!v) return null;
  const links = [...v.querySelectorAll(L)].map((e) => ({ k: e.hasAttribute("data-tq-home-path") ? "home" : e.hasAttribute("data-tq-local-path") ? "local" : "file",
    text: e.hasAttribute("data-tq-shown-folder") ? "" : (e.innerText || e.textContent || "").trim().slice(0, 400), path: e.getAttribute("title") || e.getAttribute("data-tq-local-path") || e.getAttribute("data-tq-turn-file") || e.getAttribute("data-tq-shown-folder") || "" }));
  const plain = [...v.querySelectorAll("[data-tq-said]")].filter((w) => !w.closest("[data-tq-act-state]")).map((w) => { const c = w.cloneNode(true);
    c.querySelectorAll(L).forEach((x) => x.remove()); return c.textContent || ""; }).join("\\n");
  return { links, plain }; })()"""
OPEN = """(async () => { const row = document.querySelector('[data-tq-tid="$T"] .card') || document.querySelector('[data-tq-tid="$T"]');
  if (!row) return { why: 'no row of the task on the rail' };
  for (let i = 0; i < 40 && document.querySelector('[data-tq-task-page="$T"]'); i++) await new Promise((ok) => setTimeout(ok, 100));
  if (document.querySelector('[data-tq-task-page="$T"]')) return { why: 'the task stayed open off its page' };
  const t0 = performance.now(); row.click();
  while (performance.now() - t0 < 8000) { if (document.querySelector('[data-tq-task-page="$T"] .tq-aui-viewport [data-tq-item]')) return { ms: Math.round(performance.now() - t0) };
    await new Promise((ok) => requestAnimationFrame(ok)); }
  return { ms: Math.round(performance.now() - t0), why: 'the chat drew nothing in 8 s' }; })()"""


def chrome() -> str:
    named = [os.environ.get('TASKUARY_BROWSER_EXECUTABLE'), os.environ.get('PUPPETEER_EXECUTABLE_PATH')]
    found = [r'C:\Program Files\Google\Chrome\Application\chrome.exe', r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe',
             r'C:\Program Files\Microsoft\Edge\Application\msedge.exe', '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
             '/usr/bin/google-chrome', '/usr/bin/chromium', '/usr/bin/chromium-browser', shutil.which('chrome'), shutil.which('chromium')]
    return next((p for p in [*named, *found] if p and Path(p).exists()), '')


def gaps_js() -> str:
    "The walks' empty-space measure, as its own file defines it (BOXES and measure)."
    src = (REPO / 'website' / 'browser' / 'gaps.mjs').read_text(encoding='utf-8')
    boxes = re.search(r'export const BOXES = (\[.*?\]\.join\(", "\));', src, re.S).group(1)
    fn = src[src.index('function measure('):src.index('export const gaps')]
    return f'(() => {{ {fn}\n return measure({{ sel: {boxes}, px: 120, frac: 0.4 }}); }})()'


class Camera:
    "One headless Chrome on the app's page. Every method is best effort: a run is never failed by its camera (shots are evidence, `ok` says so)."
    def __init__(self, app, out: Path):
        self.app, self.out, self.proc, self.c, self.shots, self.ok, self.why = app, Path(out), None, None, [], False, ''
        self.frames, self.opens = [], []          # ...the page's frames (SAMPLER), and each task opened from its rail row (open_probe)
        self.out.mkdir(parents=True, exist_ok=True)

    def start(self):
        exe = chrome()
        if not exe: self.why = 'no Chrome or Edge found (set TASKUARY_BROWSER_EXECUTABLE)'; return self
        try:
            os.environ.setdefault('TASKUARY_HOME', str(self.app.home))          # ...before anything of taskuary is imported here: never the owner's home
            from taskuary.signin import Cdp
            with socket.socket() as s: s.bind(('127.0.0.1', 0)); port = s.getsockname()[1]
            self.proc = subprocess.Popen([exe, '--headless=new', f'--remote-debugging-port={port}', f'--user-data-dir={self.app.home / "camera"}', '--no-first-run',
                                          '--disable-background-networking', '--disable-sync', '--window-size=1440,1000', '--hide-scrollbars', 'about:blank'],
                                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            end = time.time() + 90          # ...a loaded machine (two roads at once, walk 35) took past 30 s, and the task ran with no screenshots
            while True:
                try: v = json.load(urllib.request.urlopen(f'http://127.0.0.1:{port}/json/version', timeout=2)); break
                except Exception:
                    if time.time() > end: raise
                    time.sleep(0.3)
            tabs = json.load(urllib.request.urlopen(f'http://127.0.0.1:{port}/json/list', timeout=5))
            self.c = Cdp(v['webSocketDebuggerUrl'], next(t['id'] for t in tabs if t.get('type') == 'page'), exact=True)
            self.c.call('Page.enable')
            self.c.call('Page.addScriptToEvaluateOnNewDocument', {'source': f'if (window === window.top) localStorage.setItem("taskuary_token", {json.dumps(self.app.token)});'})
            self.c.call('Page.addScriptToEvaluateOnNewDocument', {'source': f'if (window === window.top) {SAMPLER}'})
            self.c.call('Page.navigate', {'url': self.app.url + '/'}); time.sleep(3)
            self.ok = True
        except Exception as e: self.why = f'the camera did not start: {e}'
        return self

    def shoot(self, tid: int, label: str, cards: bool = False) -> dict:
        "The task's page now: the chat's foot (what he sees), the empty-space findings, and with `cards` every card and view by itself."
        if not self.ok: return {}
        name = re.sub(r'[^\w-]+', '-', label).strip('-')[:60]
        try:
            self.drain(); self.c.js('window.__tqCam = 1')
            self.c.js(f'location.hash = "task={int(tid)}"'); time.sleep(1.6)
            self.c.js('(() => { const v = document.querySelector("[data-tq-task-page] .tq-aui-viewport"); if (v) v.scrollTop = v.scrollHeight; })()'); time.sleep(0.5)
            shot = {'label': label, 'task': tid, 'file': f'{name}.png', 'at': round(time.time(), 1), 'gaps': self.c.js(gaps_js()) or [], 'cards': []}
            (self.out / shot['file']).write_bytes(base64.b64decode(self.c.call('Page.captureScreenshot', {'format': 'png'}, timeout=30)['data']))
            shot['text'] = str(self.c.js('document.querySelector("[data-tq-task-page] .tq-aui-viewport")?.innerText || ""') or '')[-40000:]      # ...the whole chat: the scorer finds each turn's words in what was drawn
            # ...each path drawn as a link that opens it (md.jsx HomePath / LocalPath, a file handed over: TurnFiles), and the agent's words with those
            # links taken out - what is left of a path there is one he cannot open (the owner, 2026-12-04: "a local file it made or names is a working link")
            got = self.c.js(LINKS) or {}
            shot['links'], shot['plain'] = got.get('links') or [], str(got.get('plain') or '')[-40000:]
            for i, b in enumerate((self.c.js(f"""[...document.querySelectorAll({json.dumps(CARDS)})].map((e) => {{ e.scrollIntoView({{block: 'center'}}); const r = e.getBoundingClientRect();
                    return {{ x: r.x, y: r.y + window.scrollY, w: r.width, h: r.height, sw: e.scrollWidth, cw: e.clientWidth, what: [...e.attributes].filter((a) => a.name.startsWith('data-tq-')).map((a) => a.name).join(' '), words: Math.max((e.innerText || '').length, (e.textContent || '').trim().length) }}; }})""") or []) if cards else []):
                if b['w'] < 20 or b['h'] < 20: continue
                self.c.js(f"document.querySelectorAll({json.dumps(CARDS)})[{i}].scrollIntoView({{block: 'center'}})"); time.sleep(0.25)
                r = self.c.js(f"(() => {{ const r = document.querySelectorAll({json.dumps(CARDS)})[{i}].getBoundingClientRect(); return {{ x: r.x, y: r.y, w: r.width, h: r.height }}; }})()")
                f = f'{name}-card{i}.png'
                (self.out / f).write_bytes(base64.b64decode(self.c.call('Page.captureScreenshot', {'format': 'png', 'clip': {'x': max(0, r['x'] - 8), 'y': max(0, r['y'] - 8), 'width': r['w'] + 16, 'height': min(r['h'] + 16, 4000), 'scale': 1}}, timeout=30)['data']))
                # ...clipped: its words run wider than its box; empty: a box with no words and no picture in it (its text read both ways - a LinkedIn
                # post card read 0 by innerText alone while its words stood on the screen, walk 35)
                shot['cards'].append({'file': f, 'what': b['what'], 'height': round(b['h']), 'clipped': b['sw'] > b['cw'] + 4, 'empty': b['words'] == 0 and b['h'] > 60,
                                      **({'sticky': s} if (s := self.c.js(STICKY.replace('$I', str(i)))) else {})})
            self.shots.append(shot); return shot
        except Exception as e:
            self.shots.append({'label': label, 'task': tid, 'error': str(e)[:200]}); return {}
        finally:
            self.unmark(tid)

    def unmark(self, tid=None):
        "The camera's own moves are over: the chat scrolled back to its foot (where he reads it), and frames from here on are his screen's again."
        try:
            if tid: self.c.js('(() => { const v = document.querySelector("[data-tq-task-page] .tq-aui-viewport"); if (v) v.scrollTop = v.scrollHeight; })()'); time.sleep(0.3)
            self.drain(); self.c.js('window.__tqCam = 0')
        except Exception: pass

    def watch(self, tid):
        "His screen on this task: the page left open on it between shots, so every frame the sampler writes is of the chat he is looking at."
        if not self.ok or not tid: return
        try:
            if self.c.js('location.hash') != f'#task={int(tid)}': self.c.js('window.__tqCam = 1'); self.c.js(f'location.hash = "task={int(tid)}"'); time.sleep(1.2); self.unmark(tid)
        except Exception: pass

    def live(self, conv: dict = None) -> None:
        """HIS SCREEN, AS IT IS NOW, for whoever watches the walk (the design loop's live page): a JPEG of the camera's view and the task's
        conversation beside the run's folder, each swapped in whole. A read of the page - nothing on it moves; best effort, never fails a run."""
        if not self.ok: return
        try:
            d = self.out.parent
            for name, data in (('live.jpg', base64.b64decode(self.c.call('Page.captureScreenshot', {'format': 'jpeg', 'quality': 70}, timeout=10)['data'])),
                               *((('live.json', json.dumps(conv, ensure_ascii=False, default=str).encode('utf-8')),) if conv else ())):
                (d / f'{name}.tmp').write_bytes(data); os.replace(d / f'{name}.tmp', d / name)
        except Exception: pass

    def drain(self) -> list:
        "The frames the page wrote since the last drain, kept in order (a reload loses at most what it wrote since)."
        if not self.ok: return []
        try: got = self.c.js('(window.__tqFrames || []).splice(0)') or []
        except Exception: got = []
        self.frames += got[:max(0, MAX_FRAMES * 4 - len(self.frames))]
        return got

    def open_probe(self, tid) -> dict:
        """THE TASK OPENED FROM ITS RAIL ROW, timed (walk check: a rail click to the chat drawn under 1 s): the page taken off the task, the task's
        row on the rail clicked as his mouse does, and the time until the task's chat draws its first item. -> {task, ms} or {task, why}."""
        if not self.ok or not tid: return {}
        out = {'task': tid, 'at': round(time.time(), 2)}
        try:
            # ...off the task first (a page of Settings: the rail stays, the task's chat goes), then its row pressed
            self.drain(); self.c.js('window.__tqCam = 1'); self.c.js('location.hash = "settings=config"'); time.sleep(1.5)
            got = self.c.js(OPEN.replace('$T', str(int(tid))))
            out.update(got if isinstance(got, dict) else {'why': 'the page did not answer'})
        except Exception as e: out['why'] = str(e)[:200]
        self.unmark(tid); self.opens.append(out); return out

    def page(self, hash_: str, label: str, focus: str = '') -> dict:
        "A page of the app by its hash (#connector=<id>): the screen, and `focus` (a selector) scrolled into view and photographed by itself."
        if not self.ok: return {}
        name = re.sub(r'[^\w-]+', '-', label).strip('-')[:60]
        try:
            # ...read fresh: the same hash twice is no hashchange, and the page kept what it had loaded
            self.c.js(f'location.hash = {json.dumps(hash_)}'); time.sleep(0.5); self.c.js('location.reload()'); time.sleep(4)
            if focus: self.c.js(f'document.querySelector({json.dumps(focus)})?.scrollIntoView({{block: "center"}})'); time.sleep(0.6)
            shot = {'label': label, 'hash': hash_, 'file': f'{len(self.shots):02d}-{name}.png', 'at': round(time.time(), 1), 'cards': []}
            (self.out / shot['file']).write_bytes(base64.b64decode(self.c.call('Page.captureScreenshot', {'format': 'png'}, timeout=30)['data']))
            shot['text'] = str(self.c.js(f'(document.querySelector({json.dumps(focus or "body")}) || document.body).innerText') or '')[:8000]
            if focus and (r := self.c.js(f"(() => {{ const e = document.querySelector({json.dumps(focus)}); if (!e) return null; const r = e.getBoundingClientRect(); return {{ x: r.x, y: r.y, w: r.width, h: r.height }}; }})()")):
                f = f'{len(self.shots):02d}-{name}-focus.png'
                (self.out / f).write_bytes(base64.b64decode(self.c.call('Page.captureScreenshot', {'format': 'png', 'clip': {'x': max(0, r['x'] - 8), 'y': max(0, r['y'] - 8), 'width': r['w'] + 16, 'height': min(r['h'] + 16, 4000), 'scale': 1}}, timeout=30)['data']))
                shot['cards'].append({'file': f, 'what': focus})
            self.shots.append(shot); return shot
        except Exception as e:
            self.shots.append({'label': label, 'hash': hash_, 'error': str(e)[:200]}); return {}

    def stop(self):
        try: self.c and self.c.close()
        except Exception: pass
        if self.proc:
            self.proc.kill()
            try: self.proc.wait(10)
            except Exception: pass
