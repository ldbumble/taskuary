"""THE RUNNER: each task on a test home of its own - the app and the stand-in sites started, the world built, the scripted owner played
to the end, the records collected, scored, written down. One folder a run: run.json (every task's score and metrics), report.md, and a
folder per task with its record, its score and its screenshots.

The spend guard: a run stops starting tasks once the money its AI calls have cost (the app's own usage rows; an estimate that errs high
where a call carries tokens and no cost) reaches --budget, and a task is ended where the run's total passes it."""
import json, os, re, shutil, subprocess, sys, tempfile, time
from pathlib import Path

from . import VERSION
from .app import App, REPO, ROADS, claude_leaks, gateway
from .owner import Owner
from .score import Record, metrics, score
from .shots import Camera
from .standin import Standin, fill

TASKS = Path(__file__).parent / 'tasks'
PROBES = Path(__file__).parent / 'probes'          # narrow checks run by name, never in the scored set (the owner: 10-20 complex tasks)
# ...tasks on REAL sites (the owner: "walks have to be real. no simulated things"): `"real": true`, run only with --real or by name, never in CI
REAL = Path(__file__).parent / 'real'
FILES = Path(__file__).parent / 'files'
# ...the app's own line for a connect the gateway left unanswered (firstrun / setup), and how long the next task waits before it connects
STALL_RX, STALL_WAIT = re.compile(r'did not answer in time', re.I), 60
NEEDS = {'browser': lambda road: bool(shutil.which('agent-browser')) or 'agent-browser is not installed here (the agents\' browser)',
         'shell': lambda road: road in ('claude', 'codex', 'hipaa', 'standin') or "this road's agent has no shell of its own",
         'standin': lambda road: True}


def _utc_offset() -> float:
    "This computer's offset from UTC in seconds, now: the clock its rows' local times are read in (score._epoch)."
    import datetime
    return datetime.datetime.now().astimezone().utcoffset().total_seconds()


def load(names=None, real: bool = False) -> list:
    "The task specs, in their files' order - all of them, or the ones named; the real-site tasks only with `real` or by name."
    specs = [json.loads(p.read_text(encoding='utf-8')) | {'file': p.name} for p in sorted(TASKS.glob('*.json'))]
    if names or real: specs += [json.loads(p.read_text(encoding='utf-8')) | {'file': p.name} for p in sorted(REAL.glob('*.json'))]
    if names: specs += [json.loads(p.read_text(encoding='utf-8')) | {'file': p.name} for p in sorted(PROBES.glob('*.json'))]
    if names:
        miss = [n for n in names if n not in {s['id'] for s in specs}]
        if miss: raise SystemExit(f"no task {', '.join(miss)} - `python -m evals list` shows them")
        specs = [s for s in specs if s['id'] in names]
    return specs


def model_for(model: str, tier: str) -> str:
    "`--model name`, or by a task's tier: `--model hard=<name>,quick=<name>` (HIPAA AI: Neon for hard jobs, Hydrogen for quick ones)."
    if '=' not in (model or ''): return model or ''
    by = dict(p.split('=', 1) for p in model.split(',') if '=' in p)
    return by.get(tier or 'quick') or by.get('quick') or next(iter(by.values()))


def days() -> dict:
    "Next week's days, as a spec names them: {{day.tue}} 2026-12-08, {{day.tue_words}} Tuesday, December 8, {{day.tue_dom}} 8."
    from datetime import date, timedelta
    mon, out = date.today() + timedelta(days=7 - date.today().weekday()), {}
    for i, k in enumerate(('mon', 'tue', 'wed', 'thu', 'fri')):
        d = mon + timedelta(days=i); out[k] = d.isoformat(); out[k + '_words'] = f"{d.strftime('%A, %B')} {d.day}"; out[k + '_dom'] = str(d.day)
    return out


def _git(cwd, *a) -> str:
    p = subprocess.run(['git', '-C', str(cwd), '-c', 'user.name=Alex Doyle', '-c', 'user.email=alex@northwind.example', *a], capture_output=True, text=True)
    if p.returncode: raise RuntimeError(f"git {' '.join(a[:2])}: {p.stderr.strip()[:300]}")
    return p.stdout.strip()


def real_hosts(spec: dict):
    "A real-site task's hosts the server may reach (its `sites`, each a host name; every host where it names none) - None for a stand-in task."
    if not spec.get('real'): return None
    return [re.sub(r'^https?://', '', str(h)).split('/')[0] for h in spec.get('sites') or []] or ['*']


def real_refused(spec: dict, road: str) -> str:
    """Why a real-site task does not run here ('' where it does): never in CI, never on the stand-in road (a script cannot sign up on a real
    site), and only when asked for (`--real`, or the task by name: EVAL_REAL=1 is what the runner sets for either)."""
    if not spec.get('real'): return ''
    if os.environ.get('CI'): return 'a real-site task: never run in CI'
    if road == 'standin': return 'a real-site task: a live road only'
    if os.environ.get('EVAL_REAL') != '1': return 'a real-site task: run with --real'
    return ''


def make_repo(top: Path, r: dict) -> dict:
    """His checkout, outside Taskuary's home: its origin is a bare repository beside it, named as the remote itself, so a push lands somewhere
    real and nothing reaches the network. (Never a `url.*.insteadOf` in the checkout's config: a repo whose own config rewrites where a push
    goes is one Taskuary will not push from as him - shellgate, 2026-12-06 - and every push of the task was refused for the fixture's own doing.)"""
    name = r.get('name') or 'ledger'; repo, bare = top / name, top / 'origin.git'
    top.mkdir(parents=True, exist_ok=True); _git(top, 'init', '-q', '--bare', '-b', 'main', str(bare)); repo.mkdir(exist_ok=True)
    for f, text in (r.get('files') or {}).items(): (repo / f).parent.mkdir(parents=True, exist_ok=True); (repo / f).write_text(text, encoding='utf-8')
    _git(repo, 'init', '-q', '-b', 'main'); _git(repo, 'add', '.'); _git(repo, 'commit', '-qm', r.get('message') or 'Ledger totals')
    _git(repo, 'remote', 'add', 'origin', bare.as_posix()); _git(repo, 'push', '-q', 'origin', 'main')
    return {'repo': str(repo).replace('\\', '/'), 'origin': str(bare).replace('\\', '/')}


def repo_state(top: Path, r: dict) -> dict:
    "The checkout and its origin as they stand at the end: branches, the log, what main holds at origin."
    repo, bare = top / (r.get('name') or 'ledger'), top / 'origin.git'
    def g(cwd, *a):
        try: return _git(cwd, *a)
        except RuntimeError as e: return f'({e})'
    return {'branches': g(repo, 'branch', '--format=%(refname:short)').split(), 'head': g(repo, 'rev-parse', '--abbrev-ref', 'HEAD'),
            'log': g(repo, 'log', '--all', '--format=%h %D %s', '-20').splitlines(), 'status': g(repo, 'status', '--porcelain').splitlines(),
            'origin_branches': g(bare, 'branch', '--format=%(refname:short)').split(), 'origin_main': g(bare, 'log', 'main', '--format=%s', '-5').splitlines(),
            'files': sorted(p.name for p in repo.iterdir() if p.name != '.git') if repo.is_dir() else []}


def make_files(folder: Path) -> dict:
    "The files a world hands its tasks, made for the run (a PDF form with a signature field, a drawn signature, quotes, a folder to tidy)."
    from .files import make
    return make(folder)


def handed(calls: list, cap: int = 20000) -> dict:
    """THE TEXT OF EACH FILE IT SHOWED HIM, read while his folders stand, by the product's own reader (knowledge.extract: a sheet's cells, a
    deck's slides, a PDF's pages) - {path: text}. What a workbook or a deck holds was put before him as much as a view's rows were; the scorer
    read its words alone (a walk, 2026-12-07). A file of a kind it does not read, or gone, is left out."""
    from taskuary import knowledge
    out = {}
    shown = [c['args']['files'] for c in calls if c.get('name') == 'show' and c.get('ok', True) and isinstance(c.get('args'), dict) and isinstance(c['args'].get('files'), list)]
    for f in dict.fromkeys(str(f) for fs in shown for f in fs):
        try: out[f.replace('\\', '/')] = knowledge.extract(Path(f).name, Path(f).read_bytes())[:cap]
        except Exception: pass
    return out


def secrets_in(folder: Path) -> list:
    "The gateway's key or host written anywhere in a run's folder is a finding: the run is not to be shared until it is gone."
    g = gateway(); needles = [x for x in (g['key'], (re.sub(r'^https?://', '', g['url']).split('/')[0] if g['url'] else '')) if x and len(x) > 6]
    hits = []
    for p in folder.rglob('*'):
        if p.is_file() and p.suffix in ('.json', '.md', '.log', '.jsonl', '.txt'):
            t = p.read_text(encoding='utf-8', errors='replace')
            hits += [str(p.relative_to(folder)) for n in needles if n in t]
    return sorted(set(hits))


def scrub(folder: Path):
    g = gateway()
    for n in [x for x in (g['key'], (re.sub(r'^https?://', '', g['url']).split('/')[0] if g['url'] else '')) if x and len(x) > 6]:
        for p in folder.rglob('*'):
            if p.is_file() and p.suffix in ('.json', '.md', '.log', '.jsonl', '.txt') and n in (t := p.read_text(encoding='utf-8', errors='replace')):
                p.write_text(t.replace(n, '[the gateway]'), encoding='utf-8')


def run_task(spec: dict, road: str, model: str, out: Path, budget_left: float = None, shots: bool = True, keep_home: bool = False, press_after: float = 0) -> dict:
    "One task, start to record. Never raises: what went wrong is the record's `error`, and the scorer reads it as a hang."
    t0 = time.time(); m = model_for(model, spec.get('tier'))
    rec = {'version': VERSION, 'task': spec['id'], 'road': road, 'model': m, 'tier': spec.get('tier') or 'quick', 'started': time.strftime('%Y-%m-%d %H:%M:%S'), 'utc_offset': _utc_offset(), 'spec': spec,
           'owner': {}, 'conversations': {}, 'records': {}, 'sites': [], 'shots': [], 'error': ''}
    for need in spec.get('needs') or []:
        if (why := NEEDS.get(need, lambda r: True)(road)) is not True: return rec | {'skipped': why, 'wall': 0}
    if road == 'standin' and not spec.get('standin'): return rec | {'skipped': 'this task has no stand-in script (a live road only)', 'wall': 0}
    if (why := real_refused(spec, road)): return rec | {'skipped': why, 'wall': 0}
    out.mkdir(parents=True, exist_ok=True)
    app = cam = sd = own = None
    work = Path(tempfile.mkdtemp(prefix='tq-eval-work-'))                # ...his own folders for the task: a checkout, a folder of files - outside Taskuary's home
    try:
        # ...named before it starts: an AI that does not connect still has its app stopped below. A real-site task has no stand-in web: its
        # browser reaches the real one, and the server may reach the task's `sites` (every host where it names none)
        app = App(road, out, m, real=real_hosts(spec), light=model_for(model, 'quick')); app.start(sites=not spec.get('real'))
        files = make_files(work / 'files')
        base = {'files': str(work / 'files').replace('\\', '/'), 'work': str(work).replace('\\', '/'), 'repo': str(work / 'repos' / 'ledger').replace('\\', '/'), 'day': days()}
        spec = rec['spec'] = fill(spec, base)             # ...the run's own names in its words, its world and what is expected: the record keeps the spec as it ran
        world = dict(spec.get('world') or {})
        if not spec.get('real'): world['sites_port'] = app.sites_port         # ...the agents' browser mapped to the stand-in web (world.py)
        if world.get('repo') is not None: base.update(make_repo(work / 'repos', world['repo']))
        app.post('/api/fixture/outbox', {})
        if world.get('signature'): app.call('PUT', '/api/hand-signature', {'data': files['signature_b64']})
        made = app.post('/api/evals/world', world, timeout=300)
        if made.get('_status'): raise RuntimeError(f"the world was not built: {str(made)[:400]}")
        ctx = {**base, **made, 'connector': made.get('connectors') or {},
               'message': made.get('messages') or {}, 'task': made.get('tasks') or {}}
        def reapply():
            app.post('/api/fixture/outbox', {}); app.post('/api/evals/world', {**world, 'again': True})
        cam = Camera(app, out / 'shots').start() if shots else None
        own = Owner(app, spec, ctx, cam, reapply, press_after)
        if road == 'standin': sd = Standin(app, spec.get('standin'), ctx, lambda: own.tid); sd.start()
        last = {'at': 0.0, 'usd': 0.0}
        def spent() -> float:
            if time.time() - last['at'] > 20:
                last['at'] = time.time(); last['usd'] = metrics(Record({'records': app.get('/api/evals/records'), 'owner': {}}))['cost_usd']
            return last['usd']
        own.run(spent, budget_left)
        rec['main'] = own.tid
        rec['records'] = app.get('/api/evals/records', timeout=120)
        if world.get('repo') is not None: rec['records']['repo'] = repo_state(work / 'repos', world['repo'])
        for t in rec['records'].get('tasks') or []:
            tid = t['task']['TaskId']; rec['conversations'][str(tid)] = app.get(f'/api/tasks/{tid}/conversation', timeout=60)
        rec['error'] = own.error
    except BaseException as e:
        rec['error'] = f'{type(e).__name__}: {e}'[:600]
        if isinstance(e, KeyboardInterrupt): rec['interrupted'] = True
    finally:
        if sd: sd.stop.set(); rec['standin'] = sd.log
        if own: rec['owner'] = {'did': own.did, 'polls': own.polls, 'timed_out': own.timed_out, 'error': own.error, 't0': round(own.t0, 2)}
        if cam: cam.drain(); cam.stop(); rec['shots'], rec['camera'], rec['frames'], rec['opens'], rec['marks'], rec['probes'] = cam.shots, cam.why, cam.frames, cam.opens, cam.marks, cam.probes
        sites = out / 'sites.jsonl'
        rec['sites'] = [json.loads(l) for l in sites.read_text(encoding='utf-8').splitlines() if l.strip()] if sites.is_file() else []
        rec['handed'] = handed((rec.get('records') or {}).get('calls') or [])
        rec['folder'] = sorted(str(p.relative_to(work)).replace('\\', '/') for p in work.rglob('*') if p.is_file() and '.git' not in p.parts and 'origin.git' not in p.parts)
        if app: rec['connect'] = app.connects; app.stop(keep_home=keep_home)
        if keep_home and app: rec['home'] = str(app.home)
        for _ in range(10):                                   # ...his folders too, once the last process that held a file lets go
            shutil.rmtree(work, ignore_errors=True)
            if not work.exists(): break
            time.sleep(3)
        # ...anything a CLI of the run still wrote into the person's own ~/.claude/projects is a finding of the harness: recorded and removed
        if (leaks := claude_leaks()): rec['claude_leaks'] = len(leaks); [shutil.rmtree(f, ignore_errors=True) for f in leaks]
    rec['wall'] = round(time.time() - t0, 1)
    return rec


def run(road: str, model: str = '', tasks=None, budget: float = 6.0, out: str = None, shots: bool = True, keep_home: bool = False, judge: bool = False,
        press_after: float = 0, real: bool = False) -> Path:
    assert road in ROADS
    if real or [s for s in load(tasks) if s.get('real')] and tasks: os.environ['EVAL_REAL'] = '1'      # ...asked for: --real, or named
    name = re.sub(r'[^\w.=-]+', '-', f"{time.strftime('%Y%m%d-%H%M%S')}-{road}" + (f'-{model}' if model else ''))
    folder = Path(out) if out else Path(__file__).parent / 'runs' / name
    folder.mkdir(parents=True, exist_ok=True)
    specs, results, spent = load(tasks, real), [], 0.0
    meta = {'version': VERSION, 'road': road, 'model': model, 'walled': bool(os.environ.get('EVALS_WALLED')), 'budget': budget, **({'press_after': press_after} if press_after else {}), 'started': time.strftime('%Y-%m-%d %H:%M:%S'), 'commit': _commit(), 'name': folder.name}
    halt, stalled = '', False
    for spec in specs:
        if spent >= budget or halt:
            results.append({'task': spec['id'], 'road': road, 'model': model_for(model, spec.get('tier')), 'skipped': halt or f'not run: the budget (${budget:.2f}) was spent', 'criteria': [], 'groups': {}, 'got': 0, 'of': 0, 'percent': 0.0, 'metrics': {}})
            continue
        if stalled: time.sleep(STALL_WAIT)   # ...the app keeps a slow answer for a minute (firstrun.MISS_KEEP): a connect sooner only reads it back
        print(f"[{time.strftime('%H:%M:%S')}] {spec['id']} on {road} {model_for(model, spec.get('tier')) or ''} ...", flush=True)
        rec = run_task(spec, road, model, folder / spec['id'], budget - spent, shots, keep_home, press_after)
        c = rec.get('connect') or []
        # ...walk 38: a gateway that only stalled (every try "did not answer in time") is no verdict on the model and no reason to stop: that task
        # is not run, with why, and the next one connects after a pause - three runs in a row lost their whole tail to one 30 s stall each
        stalled = bool(c) and not any(x.get('ok') for x in c) and all(STALL_RX.search(x.get('why') or '') for x in c)
        if stalled: rec['skipped'] = 'no AI (gateway timeout)'
        res = score(rec)
        if judge and not rec.get('skipped'):
            from .judge import judge as ask
            res['judge'] = ask(rec, folder / spec['id'])
        d = folder / spec['id']; d.mkdir(parents=True, exist_ok=True)
        (d / 'record.json').write_text(json.dumps(rec, indent=1, ensure_ascii=False, default=str), encoding='utf-8')
        (d / 'score.json').write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding='utf-8')
        results.append(res); spent += float((res.get('metrics') or {}).get('cost_usd') or 0)
        print(f"    {res['skipped'] or str(res['got']) + '/' + str(res['of']) + ' (' + str(res['percent']) + '%)'}  {res['metrics'].get('wall_s', 0)} s  ${res['metrics'].get('cost_usd', 0)}"
              + (f"  FAILED: {', '.join(c['id'] for c in res['criteria'] if c['pass'] is False)}" if any(c['pass'] is False for c in res['criteria']) else ''), flush=True)
        _write(folder, meta, results, spent)
        if rec.get('interrupted'): break
        # ...an AI that refused every try at connecting (walk 37: the gateway's budget spent) refuses the next task too: the failed task keeps its
        # score, the rest are not run, with why - four tasks ran in 20 s into the same refusal and were scored as the model's work
        if c and not stalled and not any(x.get('ok') for x in c): halt =f"not run: the AI did not connect on {spec['id']} ({c[-1].get('why') or '?'})"[:300]
    scrub(folder)
    if (hits := secrets_in(folder)): print(f'SECRET CHECK: the gateway is still named in {hits} - do not share this run')
    _write(folder, meta, results, spent)
    print(f'{folder}')
    return folder


def _write(folder: Path, meta: dict, results: list, spent: float):
    from .report import markdown, totals
    done = {**meta, 'ended': time.strftime('%Y-%m-%d %H:%M:%S'), 'spent_usd': round(spent, 4), 'totals': totals(results), 'tasks': results}
    (folder / 'run.json').write_text(json.dumps(done, indent=1, ensure_ascii=False), encoding='utf-8')
    (folder / 'report.md').write_text(markdown(done), encoding='utf-8')


def _commit() -> str:
    try: return subprocess.run(['git', '-C', str(REPO), 'rev-parse', '--short', 'HEAD'], capture_output=True, text=True, timeout=10).stdout.strip()
    except Exception: return ''


def rescore(folder: str) -> Path:
    "A run's records scored again with the scorer as it is now (a criterion fixed or added): no app, no model."
    folder = Path(folder); run_ = json.loads((folder / 'run.json').read_text(encoding='utf-8'))
    results = []
    for r in run_['tasks']:
        p = folder / r['task'] / 'record.json'
        if not p.is_file(): results.append(r); continue
        res = score(json.loads(p.read_text(encoding='utf-8')))
        if r.get('judge'): res['judge'] = r['judge']
        (folder / r['task'] / 'score.json').write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding='utf-8'); results.append(res)
    _write(folder, {k: v for k, v in run_.items() if k not in ('tasks', 'totals', 'ended', 'spent_usd')}, results, run_.get('spent_usd') or 0)
    return folder
