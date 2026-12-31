"""THE CAPTURED BROWSER GATE ON A REAL BROWSER (the incident, 2026-12-09; tests/test_capture_browser_gate.py runs the same shapes with no browser).
    python tools/browser_gate_proof.py [scratch dir]      - needs agent-browser and Chrome; touches nothing but the scratch dir and this computer.
Fixture proof: a 'social' page with a composer and a Post button, served on 127.0.0.1 and also reached as social.example.com (Chrome maps the
name to this computer), driven by a real agent-browser + Chrome through browsergate in capture mode, then in product mode."""
import json, os, re, sys, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import tempfile
SP = Path(sys.argv[1] if len(sys.argv) > 1 else tempfile.mkdtemp(prefix='tq-gate-proof-')); REPO = Path(__file__).resolve().parents[1]
for k, d in (('TASKUARY_HOME', 'home'), ('TASKUARY_AGENT_HOME', 'agent')): os.environ[k] = str(SP / d)
os.environ.update(TASKUARY_CAPTURE='1', TASKUARY_CAPTURE_LOG=str(SP / 'capture.jsonl')); os.environ.pop('AGENT_BROWSER_HOME', None); os.environ.pop('TASKUARY_TARGETS', None)
(SP / 'capture.jsonl').unlink(missing_ok=True)
sys.path.insert(0, str(REPO))
SOCIAL = b"""<!doctype html><title>Social</title><div id=wrap><div contenteditable=true role=textbox aria-multiline=true aria-label="Post text"
 style="width:500px;height:120px;border:1px solid #999"></div><button id=post>Post</button></div><ul id=feed></ul>
<script>post.onclick=()=>{const b=document.querySelector('[contenteditable]'),t=b.innerText;fetch('/post',{method:'POST',body:t});
feed.insertAdjacentHTML('beforeend','<li>'+t+'</li>');b.innerText='';}</script>"""
FORM = b"""<!doctype html><title>Register</title><form method=post action=/register><input name=name aria-label=Name><input name=email aria-label=Email>
<textarea name=notes aria-label=Notes style="width:400px;height:80px"></textarea><button type=submit>Register</button></form>"""
SEARCH = b"""<!doctype html><title>Search</title><form role=search action=/s><textarea role=combobox name=q aria-label=Search style="width:400px;height:40px"></textarea><button>Search</button></form>"""
MENUS = b"""<!doctype html><title>Submit a tool</title><form method=post action=/post><input name=tool value=Northwind><select name=plan><option value=7>Free<option value=42 selected>Office software</select>
<button>Submit</button></form><select name=cat><option value=-1>Select Category<option value=3>Email</select>"""
HITS = []
class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        body = {'/': SOCIAL, '/form': FORM, '/search': SEARCH, '/menus': MENUS}.get(self.path.split('?')[0], b'ok')
        self.send_response(200); self.send_header('Content-Type', 'text/html'); self.end_headers(); self.wfile.write(body)
    def do_POST(self):
        n = int(self.headers.get('Content-Length') or 0); HITS.append((self.headers.get('Host'), self.path, self.rfile.read(n).decode()))
        self.send_response(200); self.end_headers(); self.wfile.write(b'ok')
srv = ThreadingHTTPServer(('127.0.0.1', 0), H); P = srv.server_port; threading.Thread(target=srv.serve_forever, daemon=True).start()
LIVE, FIX = f'http://social.example.com:{P}/', f'http://127.0.0.1:{P}/'

from taskuary import browsergate as bg, browserview, capture, gate, signin
from taskuary.store import MemoryStore
from taskuary.testing import Factory
browserview.CHROME_ARGS.append('--host-resolver-rules=MAP social.example.com 127.0.0.1')
s = MemoryStore(); tid = Factory(s).task('Post the four-day close'); sid = 'proof1'
capture.install(s)
print('browser home:', browserview.home(), '| his:', Path.home() / '.agent-browser')
assert browserview.start(sid, 'about:blank'), browserview.failed_why(sid)
def go(url): rc, said = bg._run(sid, ['open', url], 30, 'open'); assert rc == 0, said; time.sleep(.8)
def refs():
    pg = bg.page(sid); el = pg['elements']
    ref = lambda role, name: re.search(rf'{role} "{name}"[^\n]*ref=(e\d+)', el)[1]
    return pg, ref
def box(): return signin.looking(sid, lambda c: c.js("document.querySelector('[contenteditable]').innerText"), '?')
def reason(out): return gate.reason(out) if out else 'RAN'
out = []
# ── A. capture on, the live host: the agent's own calls, his press, and Taskuary's own run ──
go(LIVE); pg, ref = refs(); tb, post = ref('textbox', 'Post text'), ref('button', 'Post')
print('\nA. capture on, page', pg['url'])
for cmd in (f"agent-browser fill @{tb} 'Day four, done.'", 'agent-browser press Control+a', 'agent-browser press Backspace', f'agent-browser click @{post}'):
    print(f'  agent: {cmd!r} ->', reason(bg.check(s, tid, sid, cmd, None))[:150])
held = {'action': 'browser_act', 'sid': sid, 'args': ['click', f'@{post}'], 'command': f'agent-browser click @{post}', 'what': 'click the "Post" button',
        'site': 'social.example.com', 'url': LIVE}
r = bg.perform(s, tid, held); print('  his press on a held Post card ->', r)
try: bg._run(sid, ['fill', f'@{tb}', 'Day four, done.'], 15, 'act'); print('  taskuary run -> RAN')
except RuntimeError as e: print('  taskuary run ->', str(e)[:150])
print('  composer holds:', repr(box()), '| POSTs the site got:', HITS)
# ── B. capture on, the fixture: the same acts run ──
go(FIX); pg, ref = refs(); tb, post = ref('textbox', 'Post text'), ref('button', 'Post')
print('\nB. capture on, fixture', pg['url'])
cmd = f"agent-browser fill @{tb} 'Day four, done.'"
print('  agent fill ->', reason(bg.check(s, tid, sid, cmd, None)))
rc, said = bg._run(sid, ['fill', f'@{tb}', 'Day four, done.'], 15, 'act'); print('  ran fill rc', rc, '| after:', bg.after(s, tid, sid, cmd, rc))
rc, said = bg._run(sid, ['click', f'@{post}'], 15, 'act'); time.sleep(1); print('  ran Post rc', rc, '| POSTs the fixture got:', HITS)
rows = [json.loads(l) for l in (SP / 'capture.jsonl').read_text(encoding='utf-8').splitlines()]
print('\nwrites_caught (browser):'); [print('  ', x['method'], x['host'], 'task', x['task'], '|', x['why'][:110]) for x in rows if x['kind'] == 'browser']
# ── C. product mode (no capture): the post box waits for his press; a form and a search type as ever ──
os.environ['TASKUARY_CAPTURE'] = '0'
print('\nC. product mode')
go(FIX); pg, ref = refs(); tb = ref('textbox', 'Post text')
print('  fill the composer ->', reason(bg.check(s, tid, sid, f"agent-browser fill @{tb} 'Day four, done.'", None))[:170])
print('  Ctrl+A in it ->', reason(bg.check(s, tid, sid, 'agent-browser press Control+a', None))[:80])
go(FIX + 'form'); pg, ref = refs(); print('  fill Notes on a register form ->', reason(bg.check(s, tid, sid, f"agent-browser fill @{ref('textbox', 'Notes')} 'Weekdays only'", None)))
go(FIX + 'search'); pg, ref = refs(); print('  fill a search box ->', reason(bg.check(s, tid, sid, f"agent-browser fill @{ref('combobox', 'Search')} 'four-day close'", None)))
bg._run(sid, ['close'], 15, 'close'); capture.uninstall(); srv.shutdown()
