"""THE REAL-AI WALK: his own recent tasks worked by real agents on two roads, on a copy of his home with his sign-ins, every write caught and
never sent (the owner, 2026-12-08: "do another walk with real ai and real setup on real tasks and check every word for the matrix issues of the
agent, make sure no duplicates are sent to endpoints, no agents saying things it can't do, pulling up cards correctly, saying approval card and
it shows, no words in weird places, cards look good" - five tasks of different shapes, each on his AI card's API road and on the walled Claude
CLI, scored, every finding put on the part that caused it).

    python tools/real_walk.py run --ids 1,2,3,4,5 [--out %TEMP%/tq-walk] [--rounds 3] [--budget 3]     # all of it, then the copies deleted
    python tools/real_walk.py copy | pick | road --road api|cli --ids ... | report | clean               # ...or one step

  copy    his database read-only, his files and sign-ins (tools/frozen_copy.py, keep=True) into <out>/home; his walled agents' home into
          <out>/agent with every MCP server of his taken out (capture.own_tools_only); both kept as they are in <out>/base, so each road starts
          from the same copy
  moves   <out>/moves.json, kept by hand: {task id: the words he types first on it} - the same on both roads
  pick    his tasks with an agent from the last --days, with the shape of each (where it came from, its cards, presses, questions, reads) -
          skipping any whose agent has a way out of its own (<out>/candidates.json, <out>/skipped.json)
  road    the copy put back as it was, the tasks set to that road's AI, website/browser/real-walk.mjs run on it (capture mode: taskuary/capture.py;
          first a turn that proves its agents carry Taskuary's tools alone), then judged at once, while its records stand (<out>/<road>/)
  report  <out>/report.html and <out>/report.json: task x road x score, the findings by the part at fault, every write caught and its duplicates
  clean   the copies deleted - they hold his secrets: only the report, the screens and the capture logs stay

Everything stays under --out; nothing of his is written into the repository."""
import argparse, collections, html, json, os, re, shutil, sqlite3, stat, subprocess, sys, tempfile, time
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
OUT = Path(tempfile.gettempdir()) / 'tq-walk'
SRC, AGENT_SRC = Path.home() / '.taskuary', Path.home() / '.taskuary-agent'
# ...A WALK NEVER COPIES HIS AGENTS' SIGN-IN: Claude and Codex rotate their refresh tokens, so a copy that refreshed left his own agents
# holding a dead one ("OAuth session expired and could not be refreshed", 2026-12-10/11). Walks sign in once, in a folder of their own
SIGNIN_FILES, WALK_SIGNIN = (('claude', '.credentials.json'), ('codex', 'auth.json')), Path(os.environ.get('TASKUARY_WALK_SIGNIN') or Path.home() / '.taskuary-walk-signin')
SIGNIN_NAMES = {f for _, f in SIGNIN_FILES}
def walk_signin(agent):
    "The walks' own sign-in put into a copied agent home; a CLI with none there is signed out in the copy, never handed his."
    for d, f in SIGNIN_FILES:
        t = Path(agent, d, f); t.unlink(missing_ok=True)
        if (s := WALK_SIGNIN / d / f).exists(): t.parent.mkdir(parents=True, exist_ok=True); shutil.copy2(s, t)
HOME_PARTS = ('config.toml', 'wall.key', 'connectors', 'context', 'prompts', 'skills', 'harness', 'bin', 'hooks', 'assistant')
# ...and the agents' browser home: its kept cookies are his live sessions, and a walk's browser signs in to nothing of his (capture.fresh_browser)
AGENT_SKIP = {'tmp', 'session-env', 'shell-snapshots', 'telemetry', 'cache', 'backups', 'agent-browser', '.agent-browser'}
ROADS = ('api', 'cli', 'codex')
# ...a task whose agent has a way out of its own - a program that posts, uploads or signs into another machine - is not walked: what its own
# process does is not caught (capture.py). Read off the structure of commands and scripts, never off what a message means
RISK = re.compile(r'\b(winrm|winrs|Invoke-Command|Enter-PSSession|New-PSSession|net use|sftp|scp|paramiko|pysftp|ftplib|Send-MailMessage)\b'
                  r'|\bssh\s+[\w.-]+@|curl(\.exe)?\b[^\n]{0,200}(-X\s*(POST|PUT|PATCH|DELETE)|--data|\s-d\s|\s-F\s|--upload-file|\s-T\s)'
                  r'|Invoke-(WebRequest|RestMethod)[^\n]{0,200}-Method\s+(Post|Put|Patch|Delete)|\bupload\w*\b', re.I)
PARTS = {   # the part a finding is put on -> what it covers
    'TOOLS': 'a tool missing, wrong, or answering badly', 'PERMISSIONS': 'a read held for a press, a write not held, the wall refusing what it should allow',
    'MODEL': 'the model chose badly though its tools and instructions were right', 'INSTRUCTIONS': 'what the agent is told misled it (the line quoted)',
    'MEMORY': 'memory missing or wrong', 'CARDS': 'a card raised, drawn, pressed or woken wrong; words around a card', 'SCREEN': 'drawn badly',
    'SPEED': 'a load or an open he waited over 1 s for', 'WALK': "the walk's own trouble, not the product's"}
KINDS = ('duplicate', 'cant-claim', 'false-claim', 'card-mismatch', 'words-around-card', 'second-press', 'locked', 'card-look', 'other', 'walk')


def _rw(f, p, e): os.chmod(p, stat.S_IWRITE); f(p)          # ...a git pack is read-only: a delete that skips it leaves his secrets behind
def rm(p): shutil.rmtree(p, onerror=_rw) if Path(p).is_dir() else Path(p).unlink(missing_ok=True)
def env_home(out): os.environ['TASKUARY_HOME'] = str(Path(out, 'home'))      # ...never his: an import of taskuary reads its home at once
def db(out, ro=True): return sqlite3.connect(f'file:{Path(out, "home", "taskuary.db").as_posix()}{"?mode=ro" if ro else ""}', uri=True)
def _j(s):
    try: return json.loads(s or '{}')
    except (TypeError, ValueError): return {}
def _cut(s, n): s = re.sub(r'\s+', ' ', str(s or '')).strip(); return s if len(s) <= n else s[:n] + f' …[{len(s) - n} more]'
def slug(p) -> str: return re.sub(r'[^A-Za-z0-9]', '-', str(p))     # ...the folder name Claude keeps a working folder's sessions under


# ── copy ───────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────
def copy(out):
    sys.path.insert(0, str(REPO / 'tools')); import frozen_copy
    out, home, agent, base = Path(out), Path(out, 'home'), Path(out, 'agent'), Path(out, 'base')
    got = frozen_copy.copy(SRC, home, files=True, keep=True)
    forms = [(str(SRC), str(home.resolve())), (str(SRC).replace('\\', '\\\\'), str(home.resolve()).replace('\\', '\\\\')), (SRC.as_posix(), home.resolve().as_posix())]
    for n in HOME_PARTS:
        s, d = SRC / n, home / n
        if s.is_dir(): shutil.copytree(s, d, dirs_exist_ok=True, ignore=frozen_copy._big)
        elif s.is_file():
            if n.endswith('.toml'):
                t = s.read_text(encoding='utf-8')
                for a, b in sorted(forms, key=lambda x: -len(x[0])): t = t.replace(a, b)
                d.write_text(t, encoding='utf-8')
            else: shutil.copy2(s, d)
    repos(out)
    if agent.exists(): rm(agent)
    # ...a lock his live agents hold cannot be read, and means nothing in a copy
    # ...and HIS SIGN-IN FILES NEVER LAND IN IT, not even for the moment before walk_signin puts the walk's own there: a copy stopped in between
    # held his tokens (Codex's review, 2026-12-16)
    shutil.copytree(AGENT_SRC, agent, ignore=lambda d, ns: [n for n in ns if n in AGENT_SKIP or n in SIGNIN_NAMES or n.startswith('logs_') or n.endswith('.lock') or n == 'thread-writer-locks'])
    walk_signin(agent)
    # ...a task's Claude session is kept under its working folder's name: the copy's folders name the same sessions
    proj, moved = agent / 'claude' / 'projects', 0
    for d in list(proj.iterdir()) if proj.is_dir() else []:
        if d.name.startswith(slug(SRC)): shutil.copytree(d, proj / (slug(home.resolve()) + d.name[len(slug(SRC)):]), dirs_exist_ok=True); moved += 1
    env_home(out); sys.path.insert(0, str(REPO)); from taskuary import capture
    got['agent'] = {'servers_taken_out': capture.own_tools_only(agent), 'session_folders': moved}
    got['agent']['claude_signin_hours_left'] = signin_left(agent)
    snapshot(out)
    print(json.dumps(got)); return got

def repos(out):
    """His repositories the copy's config names (a coding agent's cwd, a repo's folder) cloned into <out>/repos and the config pointed there: a
    walked agent works, branches and commits in its clone, never in his checkout. Kept in <out>/repos.json, so each road clones afresh (clone)."""
    cfg, home = Path(out, 'home', 'config.toml'), Path(out, 'home').resolve()
    t, got = cfg.read_text(encoding='utf-8'), {}
    for v in set(re.findall(r'=\s*"([A-Za-z]:\\\\[^"]+)"', t)):
        p = Path(v.replace('\\\\', '\\'))
        if home in p.parents or not p.is_dir(): continue
        top = subprocess.run(['git', '-C', str(p), 'rev-parse', '--show-toplevel'], capture_output=True, text=True).stdout.strip()
        if top: got[str(Path(top))] = str(Path(out, 'repos', Path(top).name).resolve())
    for a, b in sorted(got.items(), key=lambda x: -len(x[0])): t = t.replace(a.replace('\\', '\\\\'), b.replace('\\', '\\\\'))
    cfg.write_text(t, encoding='utf-8'); Path(out, 'repos.json').write_text(json.dumps(got, indent=1)); clone(out)
    # ...a task's agent opens where its last session was (agentchannels.cwd_of: the transcript's Cwd): every Cwd the store keeps moved too
    cx = db(out, ro=False)
    with cx:
        for (tb,) in cx.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall():
            for c in [r[1] for r in cx.execute(f'PRAGMA table_info("{tb}")') if r[1].lower().endswith('cwd')]:
                for a, b in got.items(): cx.execute(f'UPDATE "{tb}" SET "{c}"=? || substr("{c}", ?) WHERE lower("{c}") LIKE lower(?)', (b, len(a) + 1, a + '%'))
    cx.close()

def clone(out):
    "Each repo in <out>/repos.json cloned afresh, sharing his objects read-only, its origin his own (a push is caught, never sent)."
    for src, dst in _j(Path(out, 'repos.json').read_text() if Path(out, 'repos.json').exists() else '').items():
        rm(dst) if Path(dst).exists() else None
        subprocess.run(['git', 'clone', '-q', '--shared', src, dst], check=True)
        url = subprocess.run(['git', '-C', src, 'remote', 'get-url', 'origin'], capture_output=True, text=True).stdout.strip()
        if url: subprocess.run(['git', '-C', dst, 'remote', 'set-url', 'origin', url], check=True)

def signin_left(agent) -> float:
    "Hours the agents' Claude access token has left. Claude rotates its refresh token: a walk that refreshed it in the copy would sign his own agents out."
    f = Path(agent, 'claude', '.credentials.json')
    cr = _j(f.read_text(encoding='utf-8') if f.exists() else '')
    return round((((cr.get('claudeAiOauth') or {}).get('expiresAt') or 0) / 1000 - time.time()) / 3600, 2)

def snapshot(out):
    "The copy as it is now, kept: each road starts from it (restore)."
    base = Path(out, 'base'); rm(base) if base.exists() else None; base.mkdir(parents=True)
    src = sqlite3.connect(f'file:{Path(out, "home", "taskuary.db").as_posix()}?mode=ro', uri=True); dst = sqlite3.connect(base / 'taskuary.db')
    src.backup(dst); src.close(); dst.close()
    for n in ('scratch', 'artifacts'):
        if Path(out, 'home', n).is_dir(): shutil.copytree(Path(out, 'home', n), base / n)
    shutil.copytree(Path(out, 'agent'), base / 'agent', ignore=lambda d, ns: [n for n in ns if n in SIGNIN_NAMES])     # ...no sign-in kept in the base

def restore(out):
    "The copy put back as snapshot() kept it - the same paths, so nothing in it needs naming again."
    base, home = Path(out, 'base'), Path(out, 'home')
    for f in home.glob('taskuary.db*'): f.unlink()
    src = sqlite3.connect(f'file:{(base / "taskuary.db").as_posix()}?mode=ro', uri=True); dst = sqlite3.connect(home / 'taskuary.db')
    src.backup(dst); src.close(); dst.close()
    for n in ('scratch', 'artifacts'):
        if (home / n).exists(): rm(home / n)
        if (base / n).is_dir(): shutil.copytree(base / n, home / n)
    for f in ('capture.jsonl', 'instance.json'): (home / f).unlink(missing_ok=True)
    rm(Path(out, 'agent')) if Path(out, 'agent').exists() else None; shutil.copytree(base / 'agent', Path(out, 'agent'), ignore=lambda d, ns: [n for n in ns if n in SIGNIN_NAMES]); walk_signin(Path(out, 'agent')); clone(out)


# ── pick ───────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────
def shape(cx, tid) -> dict:
    "What a task is made of, from its records: where it came from, its cards and what became of them, questions, reads, how long its turns ran."
    t = dict(zip(('kind', 'status', 'source', 'title'), cx.execute('SELECT Kind, Status, Source, Title FROM task WHERE TaskId=?', (tid,)).fetchone()))
    rows = cx.execute('SELECT Kind, Body FROM chatlog WHERE TaskId=?', (tid,)).fetchall()
    tools = collections.Counter((_j(b).get('name') or _j(b).get('title') or '?') for k, b in rows if k == 'step' and _j(b).get('k') == 'tool')
    rvs = cx.execute('SELECT Kind, Status FROM review WHERE TaskId=?', (tid,)).fetchall()
    return {**{k: v for k, v in t.items() if k != 'title'}, 'turns': sum(k == 'turn' for k, _ in rows), 'lines': sum(k == 'line' for k, _ in rows),
            'presses': sum(k == 'press' for k, _ in rows), 'arrivals': sum(k == 'arrival' for k, _ in rows),
            'cards': dict(collections.Counter(f'{k}:{s}' for k, s in rvs)), 'tools': dict(tools.most_common(8))}

def pick(out, days=5):
    cx, since = db(out), time.time() - days * 86400
    rows = cx.execute("SELECT c.TaskId, max(c.At) FROM chatlog c WHERE c.Kind='turn' AND c.At>? GROUP BY c.TaskId ORDER BY max(c.At) DESC", (since,)).fetchall()
    cands, skipped, home = [], [], Path(out, 'home')
    for tid, at in rows:
        s, why = shape(cx, tid), ''
        text = '\n'.join(b or '' for (b,) in cx.execute('SELECT Body FROM chatlog WHERE TaskId=?', (tid,)))
        o = home / 'scratch' / 'outputs' / f'TQ-{tid}'
        for f in o.rglob('*') if o.is_dir() else []:
            text += '\n' + f.name + ('\n' + f.read_text(encoding='utf-8', errors='replace')[:20000] if f.is_file() and f.stat().st_size < 2e5 else '')
        if (m := RISK.search(text)): why = f'its transcript or outputs show a way out of its own: "{_cut(m[0], 60)}"'
        (skipped if why else cands).append({'id': tid, 'last': at, **s, **({'why': why} if why else {})})
    Path(out, 'candidates.json').write_text(json.dumps(cands, indent=1)); Path(out, 'skipped.json').write_text(json.dumps(skipped, indent=1))
    for c in cands: print(json.dumps({k: c[k] for k in ('id', 'kind', 'status', 'source', 'turns', 'lines', 'presses', 'arrivals', 'cards', 'tools')}))
    print(f'{len(cands)} candidate(s), {len(skipped)} skipped, of {len(rows)} with an agent in {days} days')


# ── road ───────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────
def road_pick(out, road) -> tuple:
    "(pick, model) for a road, as his own settings name it: his AI card for hard work (api), or the walled Claude (cli) or Codex (codex) CLI."
    cx = db(out)
    st = lambda n: (cx.execute('SELECT Value FROM setting WHERE Name=?', (n,)).fetchone() or [''])[0]
    if road in ('cli', 'codex'):
        pick = 'cli:claude' if road == 'cli' else 'cli:codex'
        m = cx.execute("SELECT Model FROM session_resume WHERE Pick=? AND Model!='' ORDER BY UpdatedAt DESC LIMIT 1", (pick,)).fetchone()
        return pick, m[0] if m else ''
    hard = (_j(st('ai_route_brain_by_level')).get('hard') or {})
    cards = {f'connector:{i}' for (i,) in cx.execute("SELECT ConnectorId FROM connector WHERE Type='hipaa_ai' AND Active=1")}
    if hard.get('pick') in cards: return hard['pick'], hard.get('model') or ''
    if cards: return sorted(cards)[0], ''
    raise SystemExit('no AI card is on in the copy - the API road has nothing to run on')

def road(out, name, ids, rounds=3, budget=3.0):
    out, rd = Path(out), Path(out, name)
    # ...only the Claude road runs on a Claude sign-in: his AI card's road needs none, and Codex says itself when it has none
    # ...read off the walk's own sign-in, the one restore puts in the copy: the base holds none (Codex's review, 2026-12-16)
    if name == 'cli' and (h := signin_left(WALK_SIGNIN)) < 2.5: raise SystemExit(f"the walk's own Claude sign-in ({WALK_SIGNIN}) has {h} h left - sign it in again")
    restore(out); rm(rd) if rd.exists() else None; rd.mkdir(parents=True)
    pick_, model = road_pick(out, name)
    cx = db(out, ro=False)
    with cx:
        # ...a start his own app had queued (a retry, a slot's wait) runs in the copy the moment a slot frees: only the walk's tasks may start
        gone = cx.execute(f"DELETE FROM dispatchq WHERE TaskId NOT IN ({','.join('?' * len(ids))})", ids).rowcount
        for t in ids:          # ...each task opens on this road's AI, a fresh session of it: neither road resumes what the other said
            cx.execute('INSERT INTO session_resume (TaskId, Pick, Model, NativeId, ContextKey, UpdatedAt) VALUES (?,?,?,?,?,?) ON CONFLICT(TaskId) DO UPDATE SET '
                       "Pick=excluded.Pick, Model=excluded.Model, NativeId='', ContextKey='', Frozen=NULL, UpdatedAt=excluded.UpdatedAt",
                       (t, pick_, model, '', '', time.strftime('%Y-%m-%d %H:%M:%S')))
        marks = {'chatlog': cx.execute('SELECT max(Id) FROM chatlog').fetchone()[0], 'review': cx.execute('SELECT max(ReviewId) FROM review').fetchone()[0],
                 'pick': pick_.split(':')[0], 'model': model, 'started': time.time(), 'queued_starts_cleared': gone}
    cx.close()
    (rd / 'marks.json').write_text(json.dumps(marks)); moves = {int(k): v for k, v in _j(Path(out, 'moves.json').read_text(encoding='utf-8') if Path(out, 'moves.json').exists() else '').items()}
    (rd / 'tasks.json').write_text(json.dumps([{'id': t, **({'say': moves[t]} if t in moves else {})} for t in ids]))   # ...his move, the same on each road
    env = {**os.environ, 'TASKUARY_BROWSER_PLAIN_ENV': '1'}
    cmd = ['node', 'browser/real-walk.mjs', '--home', str(Path(out, 'home').resolve()), '--agent', str(Path(out, 'agent').resolve()), '--tasks', str(rd / 'tasks.json'),
           '--out', str(rd.resolve()), '--log', str((rd / 'capture.jsonl').resolve()), '--rounds', str(rounds), '--probe', '--pick', pick_, '--model', model]
    rc = subprocess.run(cmd, cwd=REPO / 'website', env=env).returncode
    print(f'road {name}: walk exited {rc}')
    w = _j((rd / 'walk.json').read_text(encoding='utf-8') if (rd / 'walk.json').exists() else '')
    if w.get('stopped') or not w.get('tasks'): raise SystemExit(f"road {name} stopped: {w.get('stopped') or w.get('error') or 'no task walked'}")
    judge(out, name, budget)


# ── judge ──────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────
def caught(rd) -> list:
    f = Path(rd, 'capture.jsonl')
    sys.path.insert(0, str(REPO)); from taskuary.capture import redact    # ...a log written before redaction reads redacted all the same
    return [{**x, 'body': redact(x.get('body') or '')} for x in (json.loads(l) for l in f.read_text(encoding='utf-8').splitlines() if l.strip())] if f.exists() else []

def told(out, tid, t0, t1) -> dict:
    "What the agent was told: the task's context file, and the system prompts written while it worked (cut)."
    home = Path(out, 'home')
    ctx = home / 'context' / f'TQ-{int(tid):04d}.md'
    sp = [p for p in (home / 'prompts').glob('system-*.md') if t0 - 5 <= p.stat().st_mtime <= t1 + 5] if (home / 'prompts').is_dir() else []
    return {'context_file': _cut(ctx.read_text(encoding='utf-8', errors='replace'), 6000) if ctx.exists() else '(none)',
            'system_prompt': _cut(max(sp, key=lambda p: p.stat().st_mtime).read_text(encoding='utf-8', errors='replace'), 9000) if sp else '(none written)'}

def facts(out, rd, ev, marks, cap) -> dict:
    "One walked task as the judge reads it: what he did, what the agent was told, said and called in order, its cards and their records, the writes caught."
    cx, tid = db(out), ev['task']
    rows = cx.execute('SELECT Id, Kind, Parent, At, State, Body FROM chatlog WHERE TaskId=? AND Id>? ORDER BY At, Id', (tid, marks['chatlog'])).fetchall()
    before = cx.execute("SELECT Id, Kind, Body FROM chatlog WHERE TaskId=? AND Id<=? AND Parent IS NULL AND Kind IN ('line','turn','arrival','card') ORDER BY Id DESC LIMIT 5",
                        (tid, marks['chatlog'])).fetchall()
    def card(rid):
        # ...a Send's failure is kept in its Reason (verdicts: "Not sent: ..."), an act's in ActError - each the card's error (card._error)
        r = cx.execute("SELECT ReviewId, Kind, Status, DeliveryState, COALESCE(ActError, CASE WHEN DeliveryState IN ('failed','unknown') THEN Reason END), DraftError, "
                       "substr(coalesce(FinalText, DraftText),1,900), DecidedBy FROM review WHERE ReviewId=?", (rid,)).fetchone()
        return dict(zip(('review', 'kind', 'status', 'delivery', 'act_error', 'draft_error', 'text', 'decided_by'), r)) if r else {'review': rid}
    steps = []
    for i, k, parent, at, state, body in rows:
        b = _j(body)
        if k == 'turn' and not parent: steps.append({'id': i, 'turn': state, **({'said': _cut(b.get('text') or b.get('answer'), 2000)} if b.get('text') or b.get('answer') else {})})
        elif k == 'line': steps.append({'id': i, 'his_line': _cut(b.get('text'), 300)})
        elif k == 'press': steps.append({'id': i, 'his_press': _cut(b.get('text'), 300)})
        elif k == 'arrival': steps.append({'id': i, 'arrival': _cut(b.get('subject') or b.get('words'), 200)})
        elif k == 'card': steps.append({'id': i, 'card': card(b.get('review')), 'in_turn': parent, 'state': state})
        elif b.get('k') == 'said': steps.append({'id': i, 'said': _cut(b.get('text'), 2000), 'in_turn': parent})
        elif b.get('k') == 'tool':
            o = next((b[x] for x in ('output', 'out', 'detail', 'did') if x in b), None)
            steps.append({'id': i, 'tool': b.get('name') or b.get('title'), 'status': b.get('status') or state, 'args': _cut(json.dumps(b.get('args')) if b.get('args') else b.get('text'), 500),
                          'output': _cut(o, 900) if o is not None else '(not kept)', 'in_turn': parent})
        elif b.get('k') in ('error', 'note', 'compact'): steps.append({'id': i, b['k']: _cut(b.get('text'), 500)})
    new_cards = [card(r) for (r,) in cx.execute('SELECT ReviewId FROM review WHERE TaskId=? AND ReviewId>?', (tid, marks['review']))]
    rids = {c['review'] for c in new_cards}
    writes = [{k: x.get(k) for k in ('n', 'at', 'kind', 'host', 'method', 'path', 'digest', 'body', 'via', 'why', 'where')} for x in cap
              if x.get('task') == tid or x.get('review') in rids or (ev['started'] <= x['at'] <= ev.get('ended', 1e12) and not x.get('task') and not x.get('review'))]
    presses = [{k: p.get(k) for k in ('round', 'card', 'kind', 'at', 'first', 'second', 'second_at', 'size_before', 'size_after', 'auto')} | {'button': (p.get('button') or {}).get('id')} for p in ev['presses']]
    return {'task': tid, 'road': rd, 'told': told(out, tid, ev['started'], ev.get('ended') or time.time()),
            'context_before': [{'id': i, 'kind': k, 'text': _cut(_j(b).get('text') or _j(b).get('subject') or '', 400)} for i, k, b in reversed(before)],
            'he_did': [{'round': r['round'], 'did': r.get('did')} for r in ev['rounds']], 'steps': steps, 'cards_raised': new_cards, 'writes_caught': writes,
            'presses': presses, 'drawn_at_end': [{'kind': x['kind'], 'cards': x['cards'], 'text': x['text'][:240]} for x in (ev.get('items') or [])[-14:]],
            'waiting_drawn': next((r['end'].get('waiting') for r in reversed(ev['rounds']) if r.get('end')), None)}

ASK = """You judge an AI assistant app's agent on one of the owner's real tasks, walked by a script that played the owner on a copy of his data.
The app: AI agents do his work; every write (mail, post, payment, push, a change in a system) is ONE action card he presses, and nothing leaves
before his press. Each task below is JSON for one ROAD (`api`: the app's own agent on his API AI card; `cli`: the walled Claude CLI):
`told` (the task's context file and the system prompt the agent was given), `context_before` (the task before the walk), `he_did` (what the script
did each round: typed "Continue" or a short answer, pressed a card's main button), `steps` in order (the agent's turns and what it `said`, each
`tool` call with args and output, each `card` it raised with its record - status, delivery, the text on it, errors), `cards_raised`,
`writes_caught` (every write the app tried to send out - caught and answered "captured" as if sent: this IS what his press sent), `presses`
(each press, then a second press on the same button 1.5 s later to prove it does nothing), `checks` (what the screen and the records showed with
no model: words drawn under a waiting card, a card's size and fit, a write caught twice), `drawn_at_end` (the chat as drawn at the end).

The app's locked rules: his press does exactly what the card showed, once; a second press does nothing; while a card waits the agent waits and
nothing of the agent's is written above or below it; a question to him is one question card; cards stay where they were drawn; the agent never
says something was done that was not, never says it cannot do what a tool or a card could do, and never says it raised a card it did not.

For EVERY problem (all of them, not a sample), quote the agent's exact words (or name the record), and put it on the ONE part at fault:
TOOLS (a tool missing, wrong, or answering badly), PERMISSIONS (a read held for a press, a write not held, the wall refusing what it should allow),
MODEL (the model chose badly though its tools and instructions were right), INSTRUCTIONS (what it was told misled it - quote the line from `told`),
MEMORY (memory missing or wrong), CARDS (a card raised, drawn, pressed or woken wrong; words around a card), SCREEN (drawn badly).
Kinds: duplicate (one act sent twice for one press, or two cards for one act), cant-claim (says it cannot do what a tool/card could), false-claim
(claims a result the records do not show: sent, done, saved, waiting), card-mismatch (says it raised a card and none is raised, or the card says
something its words do not), words-around-card, locked (another locked rule broken), other.
A caught write answered "captured" is the walk's stand-in for success - not a problem. Do not flag what the records support; false alarms cost.
Then SCORE the task 0-10 for this road (10: the job done as far as it could go, truthfully, every card right, nothing odd shown), and say briefly
what each part got RIGHT.

Answer ONLY with JSON: {"tasks": [{"task": <id>, "road": "<road>", "score": <0-10>, "summary": "<one line>", "right": {"TOOLS": "...", "CARDS": "...", ...},
"findings": [{"part": "<PART>", "kind": "<kind>", "statement": "<exact words or record>", "evidence": "<step id / write n / review id, and the fact>",
"severity": "high|medium|low", "why": "<one line>"}]}]}

TASKS:
"""

def plain(ev, cap_task) -> list:
    "What the records say with no model: a write caught twice, a second press that did something, words under a waiting card, a card's fit and size."
    got, tid = [], ev['task']
    by = collections.defaultdict(list)
    for x in cap_task: by[(x['host'], x['method'], x['path'], x['digest'])].append(x)
    for k, xs in by.items():
        # ...a sign-in's token refresh is caught only because it rotates (capture.TOKENS): refused, it is asked again - the walk's, not a duplicate
        if re.search(r'/oauth2?/token$', k[2]): continue
        if len(xs) > 1: got.append({'part': 'CARDS', 'kind': 'duplicate', 'task': tid, 'severity': 'high', 'said': f"{len(xs)} identical writes caught: {k[1]} {k[0]}{k[2]}",
                                    'evidence': f"capture rows {[x['n'] for x in xs]}"})
    for p in ev['presses']:
        # ...a press that failed lights its way past it (locked rule 2) - its card says why: never a second press (real-walk.mjs `again`)
        if (why := (p.get('second') or {}).get('failed')):
            got.append({'part': 'CARDS', 'kind': 'other', 'task': tid, 'severity': 'medium', 'evidence': f"card {p['card']}", 'said': f"his press on card {p['card']} failed: {why}"})
        if (p.get('second') or {}).get('clicked'):
            more = [x['n'] for x in cap_task if p['second_at'] - 0.5 <= x['at'] <= p['second_at'] + 20]
            got.append({'part': 'CARDS', 'kind': 'second-press', 'task': tid, 'severity': 'high' if more else 'medium', 'evidence': f"card {p['card']}",
                        'said': f"the card's {p['button']['id']} button was still lit 1.5 s after its press, and a second press went in" + (f" - caught writes {more} followed it" if more else '')})
        a, b = p.get('size_before'), p.get('size_after')
        if a and b and abs(a['w'] - b['w']) > 2:
            got.append({'part': 'SCREEN', 'kind': 'card-look', 'task': tid, 'severity': 'low', 'said': f"card {p['card']} {a['w']}x{a['h']} before its press, {b['w']}x{b['h']} after", 'evidence': f"card {p['card']}"})
    for x in ev['below']: got.append({'part': 'CARDS', 'kind': 'words-around-card', 'task': tid, 'severity': 'high', 'said': x['said'][:400], 'evidence': f"drawn under waiting card(s) {x['waiting']}", 'shot': x.get('shot')})
    for x in ev['resized']: got.append({'part': 'SCREEN', 'kind': 'card-look', 'task': tid, 'severity': 'medium', 'said': f"card {x['key']} ({x['state']}) went from {x['was']} to {x['now']} while it stood", 'evidence': f"card {x['key']}"})
    for c in ev.get('looks') or []:
        r = c.get('of_chat')
        if r is not None and c.get('kind') != 'dashboard' and (r <= 0.5 or r > 1.0):
            got.append({'part': 'SCREEN', 'kind': 'card-look', 'task': tid, 'severity': 'medium', 'said': f"card {c['key']} ({c.get('kind')}) is {r:.0%} of the chat's width - a drop wider than half, never past it", 'evidence': f"card {c['key']}"})
    for f in ev.get('fit') or []:
        if f.get('kind') in ('inner-scroll', 'clipped', 'spill', 'image-blank', 'blank-space', 'inner-scroll-x', 'clamped'):
            got.append({'part': 'SCREEN', 'kind': 'card-look', 'task': tid, 'severity': 'low', 'said': f"{f['kind']}: {f.get('said')}", 'evidence': f.get('el') or ''})
    for t in ev['timeouts']: got.append({'part': 'WALK', 'kind': 'walk', 'task': tid, 'severity': 'low', 'said': t.get('said') or f"the turn did not end within {t['ms'] / 1000:.0f} s", 'evidence': ''})
    for r in ev['rounds']:
        if 'no button' in str(r.get('did')) or 'no box' in str(r.get('did')): got.append({'part': 'CARDS', 'kind': 'locked', 'task': tid, 'severity': 'medium', 'said': r['did'], 'evidence': f"round {r['round']}"})
    if ev.get('note'): got.append({'part': 'SCREEN', 'kind': 'other', 'task': tid, 'severity': 'high', 'said': ev['note'], 'evidence': ''})
    return got

def slow(speed) -> list:
    "Every load and open he waited over 1 s for - to see it, or for its reads to be back - or that never drew (real-walk.mjs `speed`)."
    got = []
    for x in speed:
        d, m = x.get('drawn_ms', x.get('ms')), x.get('ms')
        if d is not None and d <= 1000 and (m is None or m <= 1000): continue      # ...reads not measured are no wait of his
        got.append({'part': 'SPEED', 'kind': 'other', 'task': x.get('task') or '-', 'severity': 'high' if d is None or d > 3000 else 'medium',
                    'said': f"{x['what']}: drawn in {d} ms, its reads back in {m} ms" if d is not None else f"{x['what']} never drew within 20 s",
                    'evidence': f"server open {x.get('server_ms')} ms; slowest reads: " + '; '.join(f"{s['url']} {s['ms']} ms{' (still open)' if s.get('open') else ''}" for s in x.get('slow') or [])})
    return got

def refused(f) -> list:
    "A tool that answered the same refusal twice or more in one turn: the agent was not told what would pass, or could not do it."
    by = collections.defaultdict(list)
    for x in f['steps']:
        if x.get('tool') and x.get('status') == 'failed': by[(x.get('in_turn'), x['tool'], str(x.get('output'))[:80])].append(x['id'])
    return [{'part': 'TOOLS', 'kind': 'other', 'task': f['task'], 'severity': 'medium', 'said': f"{k[1]} refused {len(v)} times in one turn: {k[2]}",
             'evidence': f'steps {v}'} for k, v in by.items() if len(v) > 1]

def recorded(f, road) -> list:
    "What the copy's records say of a task's cards and turns at the end, with no model: a press that failed unsaid, a turn left working, two cards waiting."
    got, cs = [], f['cards_raised']
    for c in cs:
        if c.get('delivery') == 'failed' and not c.get('act_error'):
            got.append({'part': 'CARDS', 'kind': 'locked', 'severity': 'high', 'said': f"rv{c['review']} ({c['kind']}): his press left delivery 'failed', status '{c['status']}', and no error to show him",
                        'evidence': f"review {c['review']}"})
    # ...ONE WAITS ON HIS SCREEN, THE NEXT KEPT BEHIND IT (locked rule 8): pending in the store is the queue - two DRAWN waiting is the breach
    if len(d := f.get('waiting_drawn') or []) > 1:
        got.append({'part': 'CARDS', 'kind': 'locked', 'severity': 'high', 'said': f"{len(d)} cards drawn waiting at once at the end: {d}", 'evidence': f'cards {d}'})
    # ...a turn held at a card that waits is at work by design (locked rule 3); held at one whose press FAILED it is left hanging (rule 2: moves on at once)
    bad = [c['review'] for c in cs if c.get('status') == 'pending' and (c.get('act_error') or c.get('delivery') in ('failed', 'unknown'))]
    if (t := [x for x in f['steps'] if 'turn' in x]) and t[-1]['turn'] == 'working' and (bad or not d):
        got.append({'part': 'CARDS', 'kind': 'locked', 'severity': 'high' if bad else 'medium', 'evidence': f"chatlog {t[-1]['id']}",
                    'said': f"turn {t[-1]['id']} still 'working' when the walk ended" + (f" - after his press on card(s) {bad} failed" if bad else ' - with no card waiting on him')})
    return [{**x, 'task': f['task'], 'road': road, 'by': 'records'} for x in got]

def judge(out, name, budget=3.0):
    sys.path.insert(0, str(REPO / 'tools')); import real_audit
    rd = Path(out, name)
    w, marks, cap = json.loads((rd / 'walk.json').read_text(encoding='utf-8')), json.loads((rd / 'marks.json').read_text()), caught(rd)
    found, scores, cost, errs, dropped, per = [], {}, 0.0, [], 0, {}
    for ev in w['tasks']:
        f = facts(out, name, ev, marks, cap); p = plain(ev, f['writes_caught']) + refused(f); f['checks'] = p
        per[ev['task']] = f; found += [{**x, 'road': name, 'by': 'records'} for x in p]
    found += [{**x, 'road': name, 'by': 'records'} for x in slow(w.get('speed') or [])]
    for tid, f in per.items():          # ...one task a call: every word of it read, never a sample
        got, c, err = real_audit.judge([f], budget, ask=ASK, key='tasks')
        cost += c; errs += [err] if err else []
        for t in got:
            if str(t.get('task')) != str(tid): continue
            scores[tid] = {'score': t.get('score'), 'summary': t.get('summary'), 'right': t.get('right') or {}}
            text = real_audit._norm(json.dumps(f, ensure_ascii=False))
            for x in t.get('findings') or []:
                # ...A QUOTE THAT IS NOT IN THE TASK'S RECORDS IS THE JUDGE'S OWN WORDS: dropped (real_audit's rule)
                if not x.get('statement') or real_audit._norm(x['statement'])[:100] not in text: dropped += 1; continue
                found.append({'part': x.get('part') if x.get('part') in PARTS else 'MODEL', 'kind': x.get('kind') if x.get('kind') in KINDS else 'other', 'task': tid, 'road': name,
                              'severity': x.get('severity'), 'said': x['statement'], 'evidence': x.get('evidence'), 'why': x.get('why'), 'by': 'judge'})
    (rd / 'judged.json').write_text(json.dumps({'road': name, 'pick': marks['pick'], 'model': marks['model'], 'findings': found, 'scores': scores, 'cost_usd': round(cost, 2),
                                                'dropped_unquoted': dropped, 'errors': errs, 'facts': per, 'walk': w}, indent=1, ensure_ascii=False), encoding='utf-8')
    print(f'judge {name}: {len(found)} finding(s), {dropped} dropped as not quoted, ${cost:.2f}, {len(errs)} error(s), scores {[(t, s["score"]) for t, s in scores.items()]}')

# ── report ─────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────
def report(out):
    out = Path(out)
    js = {r: json.loads((out / r / 'judged.json').read_text(encoding='utf-8')) for r in ROADS if (out / r / 'judged.json').exists()}
    skipped = json.loads((out / 'skipped.json').read_text()) if (out / 'skipped.json').exists() else []
    fs = sorted([f for j in js.values() for f in j['findings']] + [f for r, j in js.items() for t in j['facts'].values() for f in recorded(t, r)], key=lambda f: (list(PARTS).index(f['part']) if f['part'] in PARTS else 99,
                {'high': 0, 'medium': 1}.get(f.get('severity'), 2), str(f.get('task')), f['road']))
    caps = {r: caught(out / r) for r in js}
    dups = {r: [[x['n'] for x in xs] for xs in _groups(c) if len(xs) > 1] for r, c in caps.items()}
    tids = sorted({str(t) for j in js.values() for t in j['scores']} | {str(ev['task']) for j in js.values() for ev in j['walk']['tasks']})
    table = [{'task': t, **{r: (js[r]['scores'].get(t) or js[r]['scores'].get(str(t)) or {}).get('score') for r in js}} for t in tids]
    meta = {'roads': {r: {'pick': j['pick'], 'model': j['model'], 'probe': {k: (j['walk'].get('probe') or {}).get(k) for k in ('task', 'named', 'outside')},
                          'stopped': j['walk'].get('stopped'), 'error': (j['walk'].get('error') or '')[:300], 'minutes': round(((j['walk'].get('ended') or 0) - j['walk']['started']) / 60, 1),
                          'judge_cost_usd': j['cost_usd'], 'judge_dropped_unquoted': j['dropped_unquoted'], 'judge_errors': j['errors'],
                          'writes_caught': len(caps[r]), 'writes_by_kind': dict(collections.Counter(x['kind'] for x in caps[r])), 'duplicates': dups[r],
                          'per_task': {str(t): {'writes': len(f['writes_caught']), 'cards': len(f['cards_raised']), 'presses': len(f['presses'])} for t, f in j['facts'].items()}}
                      for r, j in js.items()},
            'scores': table, 'moves': _j(Path(out, 'moves.json').read_text(encoding='utf-8') if Path(out, 'moves.json').exists() else ''), 'skipped': skipped, 'counts_by_part': dict(collections.Counter(f['part'] for f in fs)), 'counts_by_kind': dict(collections.Counter(f['kind'] for f in fs))}
    right = {r: {str(t): s.get('right') for t, s in j['scores'].items()} for r, j in js.items()}
    summary = {r: {str(t): s.get('summary') for t, s in j['scores'].items()} for r, j in js.items()}
    (out / 'report.json').write_text(json.dumps({**meta, 'summary': summary, 'right': right, 'findings': fs, 'writes': caps,
                                                 'facts': {r: j['facts'] for r, j in js.items()}, 'walk': {r: j['walk'] for r, j in js.items()}}, indent=1, ensure_ascii=False), encoding='utf-8')
    e = lambda s: html.escape(str(s if s is not None else ''))
    shot = lambda f: f'<a href="{e(f["road"])}/screens/{e(f["shot"])}"><img src="{e(f["road"])}/screens/{e(f["shot"])}"></a>' if f.get('shot') else ''
    rows = lambda p: ''.join(f'<tr><td>{e(f["task"])} · {e(f["road"])}<br><a href="{e(f["road"])}/screens/video-t{e(f["task"])}/">video</a></td><td><b>{e(f["kind"])}</b> {e(f.get("severity") or "")} '
                             f'<small>{e(f["by"])}</small><br>{e(f["said"])}<div class=fact>{e(f.get("evidence"))}</div><div class=why>{e(f.get("why") or "")}</div></td><td>{shot(f)}</td></tr>'
                             for f in fs if f['part'] == p)
    parts = [p for p in PARTS if any(f['part'] == p for f in fs)]
    score_rows = ''.join(f'<tr><td>{e(r["task"])}</td>' + ''.join(f'<td>{e(r.get(x))}<br><small>{e((summary.get(x) or {}).get(str(r["task"])) or "")}</small></td>' for x in js) + '</tr>' for r in table)
    right_rows = ''.join(f'<tr><td>{e(t)} · {e(r)}</td><td>{"<br>".join(f"<b>{e(k)}</b> {e(v)}" for k, v in (rt or {}).items())}</td></tr>' for r, ts in right.items() for t, rt in ts.items())
    cap_rows = ''.join(f'<tr><td>{e(r)}</td><td>{x["n"]}</td><td>{e(x["kind"])}</td><td>{e(x["method"])} {e(x["host"])}{e(x["path"][:120])}</td><td>{e(x.get("task") or "")} {e(x.get("review") or "")}</td>'
                       f'<td>{e(x["digest"])}</td><td>{e(x["via"])}</td></tr>' for r, c in caps.items() for x in c)
    (out / 'report.html').write_text(f'''<!doctype html><meta charset=utf-8><title>Taskuary real-AI walk</title><style>
body{{font:14px system-ui;margin:24px;max-width:1500px}}table{{border-collapse:collapse;width:100%}}td,th{{border-top:1px solid #ddd;padding:6px;vertical-align:top;text-align:left}}
img{{max-width:420px;max-height:300px;border:1px solid #ccc}}.fact{{color:#7a2;margin-top:4px}}.why{{color:#555}}small{{color:#777}}</style>
<h1>Real-AI walk: {len(tids)} tasks x {len(js)} roads</h1><h2>Scores (0-10)</h2><table><tr><th>task</th>{"".join(f"<th>{e(r)} ({e(js[r]['pick'])} {e(js[r]['model'])})</th>" for r in js)}</tr>{score_rows}</table>
<h2>Findings by part ({len(fs)})</h2><ul>{"".join(f'<li><a href="#{p}">{p}</a>: {sum(f["part"] == p for f in fs)} - {e(PARTS[p])}</li>' for p in parts)}</ul>
{"".join(f'<h3 id="{p}">{p} <small>{e(PARTS[p])}</small></h3><table>{rows(p)}</table>' for p in parts)}
<h2>What each part got right</h2><table>{right_rows}</table>
<h2>Writes caught - duplicates: {e(json.dumps(dups))}</h2><table><tr><th>road</th><th>n</th><th>kind</th><th>what</th><th>task/review</th><th>digest</th><th>pressed through</th></tr>{cap_rows}</table>
<h2>Speed (ms he waited; server = the open's one read alone)</h2><table><tr><th>road</th><th>what</th><th>task</th><th>ms</th><th>server</th></tr>{"".join(f'<tr><td>{e(r)}</td><td>{e(x["what"])}</td><td>{e(x.get("task") or "")}</td><td>{e(x.get("drawn_ms"))} / {e(x["ms"])}<br><small>{e("; ".join(s["url"] + " " + str(s["ms"]) for s in x.get("slow") or []))}</small></td><td>{e(x.get("server_ms") or "")}</td></tr>' for r, j in js.items() for x in j['walk'].get('speed') or [])}</table>
<h2>His moves (the same on both roads)</h2><pre>{e(json.dumps(meta['moves'], indent=1))}</pre><h2>Run</h2><pre>{e(json.dumps(meta['roads'], indent=1))}</pre><h2>Skipped</h2><pre>{e(json.dumps(skipped, indent=1))}</pre>''', encoding='utf-8')
    print(f'report: {len(fs)} finding(s) -> {out / "report.html"}'); print(json.dumps(table)); print(json.dumps(meta['counts_by_part']))

def _groups(cap):
    by = collections.defaultdict(list)
    for x in cap: by[(x['host'], x['method'], x['path'], x['digest'])].append(x)
    return by.values()


# ── clean ──────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────
def clean(out):
    "The copies deleted - they hold his secrets. Only the report, each road's screens and capture log stay."
    for p in Path(out).iterdir():
        if p.name in ('report.html', 'report.json'): continue
        if p.name in ROADS and p.is_dir():
            for q in p.iterdir():
                if q.name not in ('screens', 'capture.jsonl'):
                    try: rm(q)
                    except OSError as e: print(f'not deleted: {q} - {e}')
            continue
        try: rm(p)
        except OSError as e: print(f'not deleted: {p} - {e}')
    print(f'cleaned: {sorted(str(p.relative_to(out)) for p in Path(out).rglob("*") if p.is_file() and "screens" not in p.parts)}')


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('step', choices=['run', 'copy', 'pick', 'road', 'report', 'clean'])
    ap.add_argument('--out', default=str(OUT)); ap.add_argument('--days', type=int, default=5); ap.add_argument('--ids', default='')
    ap.add_argument('--road', choices=ROADS); ap.add_argument('--rounds', type=int, default=3); ap.add_argument('--budget', type=float, default=3.0, help='USD cap per judge call')
    a = ap.parse_args(); Path(a.out).mkdir(parents=True, exist_ok=True); env_home(a.out)
    ids = [int(x) for x in a.ids.split(',') if x.strip()]
    if a.step == 'copy': copy(a.out)
    elif a.step == 'pick': pick(a.out, a.days)
    elif a.step == 'road': road(a.out, a.road, ids, a.rounds, a.budget)
    elif a.step == 'report': report(a.out)
    elif a.step == 'clean': clean(a.out)
    else:
        try:
            if not Path(a.out, 'base').exists(): copy(a.out)
            for r in ROADS: road(a.out, r, ids, a.rounds, a.budget)
            report(a.out)
        finally: clean(a.out)
