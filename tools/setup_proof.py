"""SETUP ON A CLEAN MACHINE, EVERY AI (the owner, 2026-12-30: "try on 10 clean machines installing real ai ... never skip the first step of ai choice regardless ...
can't get past ai screen if ai is not tested"). The installed app itself, its own window open: each AI is put in by its card, tested, and its real sign-in opened.
Nobody is signed in on a runner, so what is proven is that every AI answers with a next step, setup stays on the AI step, and the app never stops.
`python tools/setup_proof.py <the command that starts Taskuary...>`; OLD_SETUP=1: over a set-up left half way, its AI already picked. Only on a CI runner."""
import json, os, re, sqlite3, subprocess, sys, threading, time, urllib.error, urllib.request
from pathlib import Path
assert os.environ.get('AI_INSTALL_PROOF') == '1', 'installs for real: only on a CI runner (AI_INSTALL_PROOF=1)'
from taskuary import config, instance, launchkey

HOME, START, bad, slow = Path(config.home()), sys.argv[1:], [], [0.0]
LOG = HOME / 'taskuary.log'
def say(*a): print(f'{time.strftime("%H:%M:%S")}', *a, flush=True)
def fail(why): bad.append(why); say('FAILED -', why)
def http(url, body=None, token='', secs=30):
    r = urllib.request.Request(url, data=None if body is None else json.dumps(body).encode(), headers={'Content-Type': 'application/json', 'X-Taskuary-Token': token})
    with urllib.request.urlopen(r, timeout=secs) as a: return a.read().decode('utf-8', 'replace')

def start():
    app, end = subprocess.Popen(START), time.time() + 180
    while time.time() < end:
        try: url = instance.holder()['url']; http(url + '/api/health'); return app, url
        except (KeyError, OSError, ValueError): time.sleep(1)
    sys.exit('Taskuary did not start in three minutes')

app, url = start()
if os.environ.get('OLD_SETUP') == '1':
    app.kill(); app.wait(); time.sleep(3)
    db = sqlite3.connect(next(HOME.glob('taskuary.db')))
    db.execute("INSERT OR REPLACE INTO setting (Name, Value, UpdatedBy) VALUES ('triage_ai', 'cli:claude', 'owner')"); db.commit(); db.close()
    app, url = start(); say('started again over a set-up left half way, claude picked')
page = http(launchkey.remote_link(url, HOME)); token = re.search(r'"taskuary_token",\s*"([^"]+)"', page)
if not token: sys.exit('the page gave no way in')
token = token[1]
def get(p, secs=60): return json.loads(http(url + p, None, token, secs))
def post(p, body=None, secs=420): return json.loads(http(url + p, body or {}, token, secs))

# ...the app is asked every second from here to the end: a freeze is seen whatever step it falls in
stop = threading.Event()
def watch():
    while not stop.wait(1):
        t = time.time()
        try: http(url + '/api/health', secs=45)
        except (OSError, ValueError) as e: return fail(f'the app stopped answering: {e}')
        slow[0] = max(slow[0], time.time() - t)
threading.Thread(target=watch, daemon=True).start()
def on_ai(when):
    st = get('/api/setup/first-run')
    if st['step'] != 'ai' or st.get('ai_confirmed'): fail(f"{when}: setup stands on {st['step']}, not on the AI step")
    return st
def hold_profile():
    """The user's profile kept as it is for the first minutes on a computer in use: Windows still walking it, so neither it nor AppData is open to
    the agents. Node looks at a folder it may not open by listing the one above, so holding AppData alone hid the crash (2026-12-30)."""
    import ctypes, threading
    from pathlib import Path
    from taskuary import sandbox_win as sw
    def go():
        home, n = str(Path.home()), 0
        while True:
            try:
                s = sw.sid()
                if s and any(k != getattr(sw, 'ROOT_OK', None) for t_, k, _ in sw._own(home, s) if t_ == 0):
                    pd, acl = sw._dacl(home)
                    try: sw._set_alone(home, pd, sw._without(acl, s))
                    finally: ctypes.windll.kernel32.LocalFree(pd)
                    n += 1; print(f'the profile is held unopened ({n})', flush=True) if n < 4 else None
            except Exception as e: print('could not hold the profile:', e, flush=True)
            time.sleep(.2)
    threading.Thread(target=go, daemon=True).start()

def front(n=10):
    if os.environ.get('NO_WINDOW') == '1': return              # ...opened in his browser: no window of its own
    for _ in range(n):
        try: http(url + '/api/window', {})
        except ConnectionError as e: say('a press on the window was cut off, pressed again:', e)          # ...the answer came before the request's end was read
        except urllib.error.HTTPError as e: return fail(f'no window to show ({e.code})')
        time.sleep(.2)

if os.name == 'nt': hold_profile()
st = on_ai('first opened'); front(); say('his folders:', (st.get('wall') or {}).get('line') or 'nothing said')
def opened():
    "Is his profile open to the agents yet? What starts while it is not is what broke."
    from pathlib import Path
    from taskuary import sandbox_win as sw
    s = sw.sid(); return bool(s) and any(k != getattr(sw, 'ROOT_OK', None) for t_, k, _ in sw._own(str(Path.home()), s) if t_ == 0)

for ai in [a for a in st['ais'] if a['runs']]:
    name, t = ai['name'], time.time()
    if os.name == 'nt': say(name + ': his profile is', 'open to the agents' if opened() else 'not open to the agents yet')
    try:
        if not ai['installed'] and ai['install']:
            post('/api/cli/install', {'name': ai['install']})
            while (s := get(f"/api/cli/install/state"))['phase'] not in ('done', 'failed', 'error') and time.time() - t < 600: time.sleep(3)
            if s['phase'] != 'done': fail(f"{name}: not installed - {s.get('detail') or s['phase']}")
        out = post('/api/setup/first-run/ai', {'name': name})
        say(f"{name}: {out.get('why')} [{(out.get('fix') or {}).get('fix') if isinstance(out.get('fix'), dict) else out.get('fix')}] ({time.time() - t:.0f} s)")
        if out.get('ok'): fail(f'{name}: passed its test with nobody signed in')
        said = (LOG.read_text(encoding='utf-8', errors='replace').rsplit(f'first run: {name} did not answer', 1) + [''])[1].split('\n')[0]
        if re.search(r'EPERM|EACCES|not permitted|[Aa]ccess is denied|WinError', said): fail(f'{name}: the sandbox is in its way - {said[:300]}')
        if not out.get('why'): fail(f'{name}: no words for what happened')
        if re.search(r"doesn't start|sandbox isn't ready", out.get('why') or ''): fail(f"{name}: {out['why']}")
        here = next((a for a in on_ai(f'after {name}')['ais'] if a['name'] == name), {})
        if not here.get('installed'): say(f'{name}: no way to install it on this Windows, and setup says so')
        elif ai.get('setup'):
            # ...WHAT THE SIGN-IN SAYS IS READ (the owner, 2026-12-30: "how can you say it passed"): this looked only at whether a window opened, and passed over a crash in it
            pane, end, s = post('/api/cli/setup', {'name': ai['setup'], 'login': True}), time.time() + 75, {}
            if pane.get('error'): fail(f"{name}: its sign-in did not open - {pane['error']}"); continue
            while time.time() < end:
                s = get(f"/api/cli/setup/{pane['sid']}/signin")
                if s['url'] or not s['alive']: break
                time.sleep(1)
            say(f"{name}: its sign-in {'gave a link' if s.get('url') else 'gave no link'}, {'waiting' if s.get('alive') else 'ENDED'}; last line: {re.sub(r'https?://[^ ]+', '<link>', s.get('last') or '')[:160]}")
            if not s.get('url') and (not s.get('alive') or name in ('claude', 'codex')): fail(f"{name}: its sign-in never got to a link - {(s.get('last') or 'nothing said')[:200]}")
        front()
    except (OSError, ValueError, KeyError) as e: fail(f'{name}: {type(e).__name__} {e}')
about = get('/api/setup/first-run/about')
if about.get('state') == 'error' or about.get('error'): fail(f'"Is this you?" opened on an error: {about}')
front(20); time.sleep(5); stop.set()
if app.poll() is not None: fail(f'the app ended with {app.returncode}')
log = '\n'.join(p.read_text(encoding='utf-8', errors='replace') for p in HOME.glob('taskuary*.log'))
for line in re.findall(r'^.*(?:it froze|native crash|\| ERROR|CRITICAL|Traceback).*$', log, re.M)[:20]: fail(f'in the log: {line[:300]}')
say(f"longest wait for an answer {slow[0]:.1f} s; " + ('setup works here' if not bad else f'{len(bad)} FAILED:\n' + '\n'.join(bad)))
sys.exit(1 if bad else 0)
