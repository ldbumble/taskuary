"""THE SCREEN, PHOTOGRAPHED (the owner, 2026-11-30: "take picture of every single type of card/image/visual to ensure it looks right"): the
task's page as the app serves it, in a headless Chrome of the run's own, shot each time something waits on him and at the end - the whole
chat, then every card and view by itself - with the empty-space measure the walks use (website/browser/gaps.mjs, read from that file, never
copied) run on each. No Node: Chrome's DevTools socket, spoken by the client the app itself uses (taskuary.signin.Cdp)."""
import base64, json, os, re, shutil, socket, subprocess, time, urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
CARDS = '[data-tq-review-card], [data-tq-card-view], [data-tq-held-steps], [data-tq-passed], [data-tq-turn-file]'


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
            self.c.call('Page.navigate', {'url': self.app.url + '/'}); time.sleep(3)
            self.ok = True
        except Exception as e: self.why = f'the camera did not start: {e}'
        return self

    def shoot(self, tid: int, label: str, cards: bool = False) -> dict:
        "The task's page now: the chat's foot (what he sees), the empty-space findings, and with `cards` every card and view by itself."
        if not self.ok: return {}
        name = re.sub(r'[^\w-]+', '-', label).strip('-')[:60]
        try:
            self.c.js(f'location.hash = "task={int(tid)}"'); time.sleep(1.6)
            self.c.js('(() => { const v = document.querySelector("[data-tq-task-page] .tq-aui-viewport"); if (v) v.scrollTop = v.scrollHeight; })()'); time.sleep(0.5)
            shot = {'label': label, 'task': tid, 'file': f'{name}.png', 'at': round(time.time(), 1), 'gaps': self.c.js(gaps_js()) or [], 'cards': []}
            (self.out / shot['file']).write_bytes(base64.b64decode(self.c.call('Page.captureScreenshot', {'format': 'png'}, timeout=30)['data']))
            shot['text'] = str(self.c.js('document.querySelector("[data-tq-task-page] .tq-aui-viewport")?.innerText || ""') or '')[-40000:]      # ...the whole chat: the scorer finds each turn's words in what was drawn
            for i, b in enumerate((self.c.js(f"""[...document.querySelectorAll({json.dumps(CARDS)})].map((e) => {{ e.scrollIntoView({{block: 'center'}}); const r = e.getBoundingClientRect();
                    return {{ x: r.x, y: r.y + window.scrollY, w: r.width, h: r.height, sw: e.scrollWidth, cw: e.clientWidth, what: [...e.attributes].filter((a) => a.name.startsWith('data-tq-')).map((a) => a.name).join(' '), words: Math.max((e.innerText || '').length, (e.textContent || '').trim().length) }}; }})""") or []) if cards else []):
                if b['w'] < 20 or b['h'] < 20: continue
                self.c.js(f"document.querySelectorAll({json.dumps(CARDS)})[{i}].scrollIntoView({{block: 'center'}})"); time.sleep(0.25)
                r = self.c.js(f"(() => {{ const r = document.querySelectorAll({json.dumps(CARDS)})[{i}].getBoundingClientRect(); return {{ x: r.x, y: r.y, w: r.width, h: r.height }}; }})()")
                f = f'{name}-card{i}.png'
                (self.out / f).write_bytes(base64.b64decode(self.c.call('Page.captureScreenshot', {'format': 'png', 'clip': {'x': max(0, r['x'] - 8), 'y': max(0, r['y'] - 8), 'width': r['w'] + 16, 'height': min(r['h'] + 16, 4000), 'scale': 1}}, timeout=30)['data']))
                # ...clipped: its words run wider than its box; empty: a box with no words and no picture in it (its text read both ways - a LinkedIn
                # post card read 0 by innerText alone while its words stood on the screen, walk 35)
                shot['cards'].append({'file': f, 'what': b['what'], 'height': round(b['h']), 'clipped': b['sw'] > b['cw'] + 4, 'empty': b['words'] == 0 and b['h'] > 60})
            self.shots.append(shot); return shot
        except Exception as e:
            self.shots.append({'label': label, 'task': tid, 'error': str(e)[:200]}); return {}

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
