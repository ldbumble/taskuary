"""THE LIVE GATE: every update to the owner's app goes through here (the owner, 2026-12-09: "make sure it works when you update code so if it's
not working by me it means it's not working"). His running app is the truth, so the check is on it, fast:

    python tools/livegate.py [<sha or ref>, default origin/master] [--check]      # --check: only check the app running now, move nothing

The sha he is on is kept; his checkout moves to the candidate (his uncommitted edits carried over), his app restarts in a window he can see, and then: it
answers, the pile comes back within 90 s, two py-spy dumps 5 s apart do not both show 3+ threads waiting in store.py's acquire, its log has
no Traceback since the restart, and a recent task opens under 2 s. Any fail: back to the kept sha, restarted, and why. Evidence: %TEMP%/livegate/<sha>."""
import argparse, json, os, re, subprocess, sys, tempfile, time, urllib.request
from pathlib import Path

HOME = Path(os.environ.get('TASKUARY_HOME') or Path.home() / '.taskuary')
REPO = Path(subprocess.run(['git', '-C', str(Path(__file__).parent), 'rev-parse', '--path-format=absolute', '--git-common-dir'], capture_output=True, text=True).stdout.strip()).parent
NOWIN, STUCK = 0x08000000, re.compile(r'^\s+acquire \(taskuary[\\/]store\.py:', re.M)
def git(*a, ok=False): r = subprocess.run(['git', '-C', str(REPO), *a], capture_output=True, text=True, creationflags=NOWIN); return r if ok else r.stdout.strip()
def url(): return json.loads((HOME / 'instance.json').read_text())['url'].rstrip('/')
def pid():
    try: return json.loads((HOME / 'instance.json').read_text()).get('pid')
    except (OSError, ValueError): return None

def get(path, tok=None, t=10, data=None):
    q = urllib.request.Request(url() + path, data=data, headers={'Content-Type': 'application/json', **({'X-Taskuary-Token': tok} if tok else {})})
    with urllib.request.urlopen(q, timeout=t) as r: return r.read()

def token():
    "The owner token by the app's own door (launchkey.remote_link): a challenge word read back from his home, a one-time key, the seeded page."
    name = json.loads(get('/api/launch-key', data=b'{}'))['challenge']
    k = json.loads(get('/api/launch-key', data=json.dumps({'challenge': name, 'word': (HOME / 'launch' / name).read_text()}).encode()))['key']
    return re.search(r'taskuary_token",("[^"]+")', get(f'/?k={k}').decode()).group(1).strip('"')

def stop():
    if (p := pid()): subprocess.run(['taskkill', '/T', '/F', '/PID', str(p)], capture_output=True, creationflags=NOWIN)
    (HOME / 'instance.json').unlink(missing_ok=True)

def start():
    subprocess.run(['powershell', '-NoProfile', '-Command', f"Start-Process cmd.exe -ArgumentList '/k title Taskuary & taskuary.exe' -WorkingDirectory '{REPO}'"], creationflags=NOWIN)

def move(ref, ev, branch=None):
    "His checkout to `ref`, his uncommitted edits to tracked files carried over (kept in the evidence too)."
    old, new = git('rev-parse', 'HEAD'), git('rev-parse', 'origin/master' if ref == 'master' else ref)
    fs = [f for f in git('diff', '--name-only', 'HEAD').split('\n') if f] if old != new else []      # ...the same commit: his edits stay put
    kept = {f: (REPO / f).read_bytes() for f in fs if (REPO / f).exists()}
    for f, b in kept.items(): (ev / 'his' / f).parent.mkdir(parents=True, exist_ok=True); (ev / 'his' / f).write_bytes(b)
    if kept: git('checkout', '--', *kept)
    on = git('show-ref', '--verify', '-q', f'refs/heads/{ref}', ok=True).returncode == 0
    r = git('checkout', *(['-B', branch, ref] if branch else ['-B', 'master', 'origin/master'] if ref == 'master' else [ref] if on else ['--detach', ref]), ok=True)
    if r.returncode: print(r.stderr.strip())
    for f, b in kept.items():      # ...his edit goes back on a file the move did not change; else it waits in the evidence for him
        if git('diff', '--quiet', old, new, '--', f, ok=True).returncode == 0: (REPO / f).write_bytes(b)
        else: print(f'{f} changed in {ref[:9]}: his edit is kept at {ev / "his" / f}')

def check(ev, since=None) -> list:
    bad, t0, tok = [], time.time(), None
    while time.time() - t0 < 60 and tok is None:
        try: tok = token()
        except Exception: time.sleep(1)
    if tok is None: return ['the app did not answer within 60 s']
    t = time.time()
    try: pile = json.loads(get('/api/funnel/pile', tok, 90))
    except Exception as e: return [f'/api/funnel/pile failed or took over 90 s ({type(e).__name__})']
    (ev / 'timings.txt').write_text(f'answered {t - t0:.1f}s\npile {time.time() - t:.1f}s\n')
    dumps = []
    for i in (1, 2):
        d = subprocess.run(['py-spy', 'dump', '--pid', str(pid()), '--subprocesses'], capture_output=True, text=True, timeout=30, creationflags=NOWIN).stdout
        (ev / f'dump{i}.txt').write_text(d, encoding='utf-8'); dumps.append(len(STUCK.findall(d))); time.sleep(5 if i == 1 else 0)
    if min(dumps) >= 3: bad.append(f'{dumps} threads stuck in store.py acquire in both dumps (store.lock pile-up)')
    ids = [o['tid'] for o in pile.get('items', []) if o.get('tid')]
    if not pile.get('items'): bad.append('the pile came back with no rows')
    for i, tid in enumerate(ids[:2]):      # ...the first open warms a cold start (30 s); the second is what he waits for (2 s)
        t = time.time()
        try: get(f'/api/tasks/{tid}/open', tok, 30 if i == 0 else 10); dt = f'{time.time() - t:.2f}s'
        except Exception as e: dt = f'failed ({type(e).__name__})'
        with open(ev / 'timings.txt', 'a') as f: f.write(f'open task {i + 1} {dt}\n')
        if dt.startswith('failed') or i and float(dt[:-1]) > 2: bad.append(f'a recent task open {"(cold)" if i == 0 else ""}: {dt}')
    if len(ids) < 2: bad.append('the pile has no two tasks to open')
    log = (HOME / 'taskuary.log').read_bytes() if since is not None else b''; log = log[since:] if len(log) >= (since or 0) else log
    (ev / 'log.txt').write_bytes(log)
    if b'Traceback' in log: bad.append(f'Traceback in its log since the restart ({ev / "log.txt"})')
    return bad

def restart(ref, ev, branch=None):
    since = (HOME / 'taskuary.log').stat().st_size if (HOME / 'taskuary.log').exists() else 0
    stop(); move(ref, ev, branch); start(); return check(ev, since)

if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('ref', nargs='?', default='origin/master'); ap.add_argument('--check', action='store_true'); a = ap.parse_args()
    git('fetch', '-q', 'origin'); sha = git('rev-parse', '--short=9', a.ref)
    ev = Path(tempfile.gettempdir()) / 'livegate' / (sha + ('-check' if a.check else '')); ev.mkdir(parents=True, exist_ok=True)
    if a.check: bad = check(ev)
    else:
        # ...back is the commit he was on, his branch put back on it: 'master' alone would roll forward to origin/master
        was, on = git('rev-parse', 'HEAD'), git('symbolic-ref', '--short', '-q', 'HEAD'); print(f'from {on or ""} {was[:9]} to {sha}')
        bad = restart('master' if sha == git('rev-parse', '--short=9', 'origin/master') else a.ref, ev)
    print('PASS' if not bad else 'FAIL: ' + '; '.join(bad), f'(evidence: {ev})')
    if bad and not a.check:
        print(f'rolling back to {was[:9]}'); (rb := ev / 'rollback').mkdir(exist_ok=True); back = restart(was, rb, on or None)
        print('rollback ' + ('PASS' if not back else 'FAIL: ' + '; '.join(back)))
    sys.exit(1 if bad else 0)
