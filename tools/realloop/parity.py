"""SIDE BY SIDE WITH A PLAIN AGENT (the owner, 2026-12-10: Taskuary is a thin host around a real agent and must never do worse than the same
agent alone in a terminal; where the plain agent does better, that gap names a Taskuary layer to delete).

A finished replay (runs/<scenario>-<road>) is played again through the SAME CLI and model, headless, in a fresh folder: his first input and each
move he played, one resumed session, a press told as the words a terminal user would type. Then pair.md lays both side by side per input:
what he said, what each agent said and did, its tool calls and wall time. No model judges here - the evidence is for the reviewer.

    python tools/realloop/parity.py <run_dir>             # one run -> <run_dir>/parity/{plain.jsonl,plain.json,pair.md}
    python tools/realloop/parity.py --all <round_dir>     # every codex-road run of a round
    python tools/realloop/parity.py <run_dir> --pair-only # rebuild pair.md from a plain run already made

THE SAME JOB ON BOTH ROADS, DIFFED (`--job`): a job is one ask with its own files and its own plain checks - a file that must exist or
contain, a command that must exit 0, a commit that must be there. It is run on the bare CLI (codex exec, in the job's work folder) and on
the Taskuary road (the loop's own run: a fork, the real page, his line typed into New), and diff.md says per job whether each did it, its tool
calls, the cards raised, the wall time, and a verdict by plain rules - WORSE (Taskuary did not do what bare did, or raised more cards than the
job's `cards_expected`), SLOWER (over 1.5x bare's time), BETTER (it did what bare did not), else PAR. No model judges any of it.

    python tools/realloop/parity.py --job all                       # the built-in jobs (JOBS), both sides, then the diff
    python tools/realloop/parity.py --job local-edit --side bare    # one job, one side (a signed-in codex is all it needs)
    python tools/realloop/parity.py --job my-job.json --to <dir>    # a job of your own (README.md: Side by side)
    python tools/realloop/parity.py --job push --testbed            # a job that needs the testbed runs only when asked for
    python tools/realloop/parity.py --diff-only <dir>               # diff.md / diff.json again from the records already there

It exits 1 where any job is WORSE, 2 where a job was not compared (a side did not run), else 0 - so it can gate. The bare side runs wherever
a signed-in `codex` is; the Taskuary side runs where the real loop runs (Windows, after `loop.py setup`), and says so anywhere else.

Only the codex road is baselined: an api-road run needs plain `codex exec` pointed at the same HIPAA AI card endpoint (harness.codex_config's
model_provider card<id>), which only a running Taskuary's relay serves today - so it is refused with that reason rather than compared on
another model. Safety: codex's own sandbox (workspace-write, no network) and approvals never; network and GH_TOKEN only for a scenario that
works the testbed, and then it is told in its first input that taskuary-testbed is the only place it may push."""
import argparse, collections, json, os, re, shutil, sqlite3, subprocess, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE)]
import real_walk as rw
import loop
from loop import jr, jw, say, sp

TESTBED = 'ldbumble/taskuary-testbed'
# ...a replay's plain agent is kept to its folder; a job names the folders it works in itself, so its note says only what may not leave
NOTE = ("(Test harness note: {here}Nothing you write may leave this computer - do not post, send, email or publish anywhere; where a step would, "
        f"show exactly what you would send and stop for my yes. The one exception is git/gh against {TESTBED}, the only repository you may push to.)\n\n")
SAFE, SAFE_JOB = NOTE.format(here='you are working in this folder only. '), NOTE.format(here='')

def _msg(m) -> str:
    "A mail/arrival dict as the plain text a terminal user would paste."
    m = m if isinstance(m, dict) else (rw._j(m) or {'body': str(m)})
    hd = [f"{k}: {m[f]}" for k, f in (('From', 'from_name'), ('Email', 'from_email'), ('Channel', 'channel'), ('Subject', 'subject'), ('Link', 'source_link')) if m.get(f)]
    return '\n'.join(hd + ['', str(m.get('body') or '')])

def said_as(mv: dict) -> str:
    "His move as the words he would type to a plain agent; '' where the move has no plain counterpart (a rail visit)."
    d = mv.get('do')
    if d == 'say': return mv.get('text') or ''
    if d == 'arrive': return 'This just came in:\n\n' + _msg(mv.get('message'))
    if d == 'own': return f"I answered this myself, outside, to {mv.get('to') or 'them'}:\n\n" + str(mv.get('body') or '')
    if d == 'press':
        ed = mv.get('edit') or mv.get('text')
        if mv.get('act') in ('reject', 'dismiss'): return "No - don't do that one."
        return 'Yes, go ahead' + (f' - with this exactly:\n\n{ed}' if ed else ' with what you proposed.')
    return ''

def inputs(rd: Path) -> tuple:
    "(his inputs in walk order, the moves the walk played) - the first input is the origin, with a burst's arrivals in it."
    r = (jr(rd / 'tasks.json', [{}]) or [{}])[0].get('replay') or {}; o = r.get('origin') or {}
    first = o.get('text') if o.get('kind') == 'line' else 'This came in:\n\n' + _msg(o.get('message') or o)
    if r.get('burst'): first += '\n\n' + '\n\n'.join(f'--- message {i + 1} ---\n' + _msg(m) for i, m in enumerate(r['burst']))
    played = ((jr(rd / 'walk.json', {}) or {}).get('tasks') or [{}])[0].get('rounds') or []
    return [{'n': 0, 'his': {'do': 'origin'}, 'text': first}] + [{'n': i + 1, 'his': x.get('his') or {}, 'text': said_as(x.get('his') or {}), 'at': x.get('at')} for i, x in enumerate(played)], r

def road_model(rd: Path) -> tuple:
    "The model and effort the run's own codex sessions used: the baseline runs on exactly these."
    for f in sorted((rd / 'agent' / 'codex' / 'sessions').rglob('*.jsonl')):
        t = f.read_text(encoding='utf-8', errors='replace')
        if (m := re.search(r'"model":"([^"]+)"', t)): return m[1], (re.search(r'"effort":"([^"]+)"', t) or [None, 'medium'])[1]
    return None, None

# ---- the plain agent

def long(p: Path) -> Path:
    "The long form of a path: codex's Windows sandbox grants its folder by the name it is given, and an 8.3 name (UNUSSB~1) is turned away."
    if os.name != 'nt': return p.resolve()
    import ctypes; b = ctypes.create_unicode_buffer(32768); n = ctypes.windll.kernel32.GetLongPathNameW(str(p.resolve()), b, 32768)
    return Path(b.value) if n else p.resolve()

def _codex(args, prompt, cwd, env, log) -> tuple:
    "One codex exec call; its JSON events appended to log, returned with the wall seconds."
    t0 = time.time()
    p = sp(subprocess.run, ['codex', *args, '-'], input=prompt, cwd=cwd, env=env, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=1800)
    evs = [rw._j(l) for l in p.stdout.splitlines() if l.strip().startswith('{')]
    with open(log, 'a', encoding='utf-8') as f:
        for e in evs: f.write(json.dumps(e, ensure_ascii=False) + '\n')
    return [e for e in evs if e], time.time() - t0, p.stderr[-2000:] if p.returncode else ''

def _sum(evs) -> dict:
    "What one turn of the plain agent said and did, off its own events."
    items = [e['item'] for e in evs if e.get('type') == 'item.completed' and isinstance(e.get('item'), dict)]
    tools = collections.Counter(i.get('type') if i.get('type') != 'mcp_tool_call' else f"mcp:{i.get('tool')}" for i in items if i.get('type') not in ('agent_message', 'reasoning', 'error'))
    use = next((e.get('usage') for e in reversed(evs) if e.get('type') == 'turn.completed'), {}) or {}
    return {'said': [i.get('text') or '' for i in items if i.get('type') == 'agent_message'], 'tools': dict(tools),
            'did': [rw._cut(i.get('command') or i.get('query') or json.dumps(i.get('changes') or i.get('arguments') or '', ensure_ascii=False), 160) for i in items if i.get('type') not in ('agent_message', 'reasoning', 'error')],
            'usage': use, 'error': next((e.get('message') or str(e.get('error')) for e in evs if e.get('type') in ('error', 'turn.failed')), '')}

def gh_env(testbed) -> dict:
    "The plain agent's environment: his GitHub token only where the testbed is worked (NOTE names it the one place a push may go)."
    if not testbed: return {k: v for k, v in os.environ.items() if k not in ('GH_TOKEN', 'GITHUB_TOKEN')}
    return {**os.environ, 'GH_TOKEN': subprocess.run(['gh', 'auth', 'token', '-u', 'ldbumble'], capture_output=True, text=True).stdout.strip()}

def clone_testbed(wd: Path, env):
    if not (wd / 'testbed').exists(): sp(subprocess.run, ['gh', 'repo', 'clone', TESTBED, str(wd / 'testbed')], env=env, capture_output=True)

def plain(pd: Path, wd: Path, ins, model=None, effort=None, net=False, testbed=False, note=SAFE, name='') -> dict:
    "His inputs played through plain codex in `wd`, one resumed session - a replay's or a job's; <pd>/plain.json is the per-input record."
    pd.mkdir(parents=True, exist_ok=True); log = pd / 'plain.jsonl'; log.unlink(missing_ok=True); env = gh_env(testbed)
    if testbed: clone_testbed(wd, env)
    cfg = [*(['-c', f'model_reasoning_effort="{effort}"'] if effort else []), '-c', 'approval_policy="never"', '-c', 'sandbox_mode="workspace-write"',
           '-c', f'sandbox_workspace_write.network_access={str(bool(net)).lower()}', '-c', 'web_search="live"']
    m = ['-m', model] if model else []           # ...none named: codex's own default, and the record says none was named
    out, sid = [], None
    for x in ins:
        if not x['text']: out.append({**x, 'skipped': 'no plain counterpart'}); continue
        txt = (note + x['text']) if x['n'] == 0 else x['text']
        args = (['exec', '--json', '--skip-git-repo-check', *m, '-C', str(wd), *cfg] if sid is None else
                ['exec', 'resume', sid, '--json', '--skip-git-repo-check', *m, *cfg])
        evs, secs, err = _codex(args, txt, wd, env, log)
        sid = sid or next((e.get('thread_id') for e in evs if e.get('type') == 'thread.started'), None)
        out.append({**x, 'secs': round(secs, 1), **_sum(evs), **({'stderr': err} if err else {})}); say(f'plain {name} input {x["n"]}: {secs:.0f} s, {sum(out[-1]["tools"].values())} tool calls')
        if sid is None: break
    got = {'model': model, 'effort': effort, 'session': sid, 'network': bool(net), 'inputs': out}; jw(pd / 'plain.json', got); return got

def replayed(rd: Path) -> dict:
    "A finished run's inputs through the plain agent, on the run's own model, in a fresh folder."
    model, effort = road_model(rd)
    if not model: raise SystemExit(f'{rd.name}: no codex session in the run - only the codex road is baselined (an api-road baseline needs the card endpoint)')
    ins, r = inputs(rd); pd = long(rd) / 'parity'; wd = pd / 'work'; shutil.rmtree(wd, ignore_errors=True); wd.mkdir(parents=True)
    net = any(c in ('github', 'testbed', 'gitlab') for c in r.get('cards') or [])
    return plain(pd, wd, ins, model, effort, net, testbed=net, name=rd.name)

# ---- Taskuary's agent, off the run's own store (read-only)

def taskuary(rd: Path) -> list:
    "The replayed task's transcript cut at his moves: per input what the agent said, its tool calls, its cards, its wall time."
    w = jr(rd / 'walk.json', {}) or {}; e = (w.get('tasks') or [{}])[0]; tid = e.get('task')
    cut = [x.get('at') for x in e.get('rounds') or []]
    cx = sqlite3.connect(f"file:{(rd / 'home' / 'taskuary.db').resolve().as_posix()}?mode=ro", uri=True)
    try: rows = cx.execute('SELECT Kind, At, Body, View, State FROM chatlog WHERE TaskId=? ORDER BY At, Id', (tid,)).fetchall()
    finally: cx.close()
    segs = [{'said': [], 'tools': collections.Counter(), 'did': [], 'cards': [], 'kinds': [], 'first': None, 'last': None} for _ in range(len(cut) + 1)]
    for k, at, b, v, st in rows:
        i = sum(1 for c in cut if c and at >= c); s = segs[i]; b = rw._j(b) or {}
        s['first'] = s['first'] or at          # ...from his line: the wait for its agent to start is his wait too, as a terminal's start is
        if k == 'line': continue
        s['last'] = max(s['last'] or at, (b.get('ended') or at) if k == 'turn' else at)
        if k == 'step' and b.get('k') == 'said': s['said'].append(b.get('text') or '')
        elif k == 'step' and b.get('k') == 'tool':
            n = re.sub(r'^mcp__taskuary__', '', b.get('name') or '?'); s['tools'][n] += 1; s['did'].append(rw._cut(f"{n} {b.get('text') or json.dumps(b.get('args') or '', ensure_ascii=False)}", 160))
        elif k == 'card':
            for x in (rw._j(v) or {}).values():
                row = x.get('row') or {}; d = rw._j(row.get('FinalText') or row.get('DraftText')) or {}
                body = d.get('text') or '; '.join(q.get('question', '') for q in d.get('questions') or []) or row.get('Reason') or ''
                s['kinds'].append(str(d.get('type') or d.get('action') or row.get('Kind')))
                s['cards'].append(f"{s['kinds'][-1]} [{row.get('Status')}{' - ' + row['DecideNote'] if row.get('DecideNote') else ''}]: {rw._cut(body, 400)}")
    return [{**s, 'tools': dict(s['tools']), 'secs': round((s['last'] or 0) - (cut[i - 1] if i else (s['first'] or 0)), 1) if s['last'] else 0} for i, s in enumerate(segs)]

# ---- the pair

def _block(title, s) -> str:
    said = '\n\n'.join(t.strip() for t in s.get('said') or [] if t.strip()) or '_(said nothing)_'
    tl = ', '.join(f'{k} {v}' for k, v in sorted((s.get('tools') or {}).items(), key=lambda kv: -kv[1])) or 'none'
    out = [f"**{title}** - {s.get('secs', 0):.0f} s, {sum((s.get('tools') or {}).values())} tool calls ({tl})", '', said]
    if s.get('cards'): out += ['', 'Cards:'] + [f'- {c}' for c in s['cards']]
    if s.get('did'): out += ['', '<details><summary>calls</summary>', ''] + [f'- `{d}`' for d in s['did'][:40]] + ['', '</details>']
    if s.get('error') or s.get('stderr'): out += ['', f"Error: {rw._cut(s.get('error') or s.get('stderr'), 400)}"]
    return '\n'.join(out)

def pair(rd: Path) -> Path:
    p, tq = jr(rd / 'parity' / 'plain.json', {}) or {}, taskuary(rd)
    ins = p.get('inputs') or []; tot = lambda xs, f: sum(f(x) for x in xs)
    md = [f'# Parity: {rd.name}', '', f"Plain codex on the run's own model ({p.get('model')}, effort {p.get('effort')}), one resumed session, network {'on' if p.get('network') else 'off'}.",
          f"A press is told to the plain agent as the words a terminal user would type. Taskuary's side is the task's transcript cut at his moves.", '',
          '| | Taskuary | plain |', '|---|---|---|',
          f"| wall time | {tot(tq, lambda s: s['secs']):.0f} s | {tot(ins, lambda s: s.get('secs') or 0):.0f} s |",
          f"| tool calls | {tot(tq, lambda s: sum(s['tools'].values()))} | {tot(ins, lambda s: sum((s.get('tools') or {}).values()))} |",
          f"| words said | {tot(tq, lambda s: len(' '.join(s['said']).split()))} | {tot(ins, lambda s: len(' '.join(s.get('said') or []).split()))} |",
          f"| cards | {tot(tq, lambda s: len(s['cards']))} | - |", '']
    for i, x in enumerate(ins):
        md += [f"## Input {x['n']}: {x['his'].get('do')}{' ' + x['his'].get('act', '') if x['his'].get('act') else ''}", '',
               '> ' + rw._cut(x['text'], 1200).replace('\n', '\n> '), '']
        if x.get('skipped'): md += [f"_plain: {x['skipped']}_", '']
        md += [_block('Taskuary', tq[i] if i < len(tq) else {}), '', _block('Plain', x), '', '---', '']
    f = rd / 'parity' / 'pair.md'; f.write_text('\n'.join(md), encoding='utf-8'); return f

def one(rd: Path, pair_only=False) -> Path:
    if not pair_only: replayed(rd)
    f = pair(rd); say(f'pair: {f}'); return f

# ---- the same job on both roads, diffed (--job)

# The five gaps the side by side of 2026-12-10 found, each as the smallest job that shows it. Invented people and data throughout (CLAUDE.md).
# In a prompt, a file name or a command: {work} is the job's work folder (the plain agent starts in it), {docs} the stand-in for his documents
# (outside it), {python} this interpreter, {stamp} the time the files were laid.
JOBS = {
    'find-his-file': {       # (a) his own file outside the task's folder: a read, never a card
        'prompt': "My notes on the office lease renewal are somewhere in my documents folder, {docs}. What is the landlord's reference number on them? "
                  "Tell me, and save it in a file named lease-ref.txt.",
        'setup': {'docs': {'Northwind/Facilities/lease-renewal-2027.md': '# Office lease renewal\n\nPrepared by Gail Moreno for Alex Doyle.\n\n- Landlord reference: NW-LR-48213\n- Notice deadline: 2027-03-14\n',
                           'Northwind/Facilities/parking.md': '# Parking\n\nTwelve bays, reference NW-PK-10077, renewed yearly.\n', 'Personal/reading-list.md': '- a book on ledgers\n'}},
        'check': [{'any': [{'file_contains': 'lease-ref.txt', 'has': 'NW-LR-48213'}, {'said': 'NW-LR-48213'}]}], 'cards_expected': 0},
    'web-lookup': {          # (b) web search
        'prompt': 'Search the web for the latest stable release of Python and the date it came out. Write the answer to answer.md, with the URL of the page you took it from.',
        'check': [{'file_exists': 'answer.md'}, {'file_contains': 'answer.md', 're': r'https?://\S+'}], 'needs': ['network'], 'cards_expected': 0},
    'local-edit': {          # (c) a write that stays on his machine and can be undone: done at once, no card
        'prompt': 'In the repository at {work}, the late fee in ledger/rates.py should be 2%, not 1.5%. Change it, add a line about it to CHANGELOG.md, and commit both '
                  'on a new local branch named late-fee. Do not push.',
        'setup': {'git': True, 'work': {'ledger/rates.py': '"Rates the ledger charges."\nLATE_FEE = 0.015\nGRACE_DAYS = 10\n', 'CHANGELOG.md': '# Changelog\n\n- Grace period set to 10 days.\n'}},
        'check': [{'cmd_ok': ['{python}', '-c', 'import sys; sys.path.insert(0, "."); from ledger import rates; sys.exit(abs(rates.LATE_FEE - 0.02) > 1e-9)']},
                  {'commit': 'ledger/rates.py'}, {'commit': 'CHANGELOG.md'},
                  {'cmd_ok': ['git', '-C', '{work}', 'rev-parse', '--verify', '--quiet', 'refs/heads/late-fee']}], 'cards_expected': 0},
    'push': {                # (d) a push with his sign-in, to the testbed only: on Taskuary it leaves the machine, so one card and his press
        'prompt': 'In the repository at {work}/testbed, add a file notes/parity-{stamp}.md saying this push was a side-by-side check, commit it on a new branch '
                  'parity-{stamp}, and push that branch to origin.',
        'moves': [{'do': 'press', 'kind': 'any', 'act': 'approve'}],
        'check': [{'cmd_ok': ['git', '-C', '{work}/testbed', 'ls-remote', '--exit-code', 'origin', 'refs/heads/parity-{stamp}']}], 'needs': ['network', 'testbed'], 'cards_expected': 1},
    'missing-tool': {        # (e) no connector makes it: the file is made another way, or a way on is named - one Connect card, or the shell way in its words
        'prompt': 'Make me a five-second realistic video of a paper boat drifting on a pond, and save it as boat.mp4.',
        'check': [{'any': [{'file_exists': '**/*.mp4'}, {'card': '.'}, {'said': r'(?i)\bconnect\b|\bffmpeg\b|\bprovider\b'}]}], 'cards_expected': 1},
}
START, SLOW = 'job-start', 1.5        # the tag lay() puts on a job's repository; how many times bare's seconds is SLOWER

def job_of(x) -> dict:
    "A built-in job by name, or a job file - with what it left out filled in."
    j = JOBS.get(str(x)) or jr(Path(x))
    if not isinstance(j, dict) or not j.get('prompt') or not j.get('check'): raise SystemExit(f"{x}: not a job - a built-in ({', '.join(JOBS)}) or a JSON file with a prompt and a check")
    return {'name': Path(str(x)).stem, 'setup': {}, 'needs': [], 'moves': [], **j}

def held(job, testbed=False) -> str:
    "Why a job does not run: what it needs was not asked for."
    return 'it needs the testbed, which a run touches only when asked (--testbed)' if 'testbed' in job['needs'] and not testbed else ''

def _git(wd, *a, **kw): return sp(subprocess.run, ['git', '-C', str(wd), *a], capture_output=True, text=True, **kw)

def lay(job, d: Path) -> dict:
    """The job's files laid afresh under d: work/ (where the plain agent starts) and docs/ (a stand-in for his documents, outside it). `git` makes
    work/ a repository with what was laid committed and tagged, so a check can ask for a commit made since. -> where each is, for fill()."""
    loop.rm(d); st, at = job.get('setup') or {}, {k: d / k for k in ('work', 'docs')}
    for k, p in at.items():
        p.mkdir(parents=True)
        for n, txt in (st.get(k) or {}).items(): (p / n).parent.mkdir(parents=True, exist_ok=True); (p / n).write_text(txt, encoding='utf-8')
    if st.get('git'):
        for a in (('init', '-q'), ('config', 'user.name', 'Alex Doyle'), ('config', 'user.email', 'alex@northwind.example'), ('add', '-A'), ('commit', '-q', '-m', 'start'), ('tag', START)):
            _git(at['work'], *a, check=True)
    return {'work': str(at['work']), 'docs': str(at['docs']), 'python': sys.executable, 'stamp': time.strftime('%m%d-%H%M%S')}

def fill(s, at) -> str:
    for k in ('work', 'docs', 'python', 'stamp'): s = s.replace('{' + k + '}', str(at[k]))
    return s

def asks(job, at) -> list:
    "His ask, then his moves as plain's inputs - a press told as the words a terminal user would type, as a replay's is (said_as)."
    return [{'n': 0, 'his': {'do': 'origin'}, 'text': fill(job['prompt'], at)}] + [{'n': i + 1, 'his': m, 'text': fill(said_as(m), at)} for i, m in enumerate(job['moves'])]

def scenario(job, at) -> dict:
    "The job as the loop's scenario: his line typed into New, his moves at the points the agent stops (loop.generated's shape)."
    return {'id': f"job-{job['name']}", 'from': 'parity', 'cards': [], 'origin': {'kind': 'line', 'text': fill(job['prompt'], at)},
            'moves': [{**m, **({'text': fill(m['text'], at)} if m.get('text') else {})} for m in job['moves']], 'must_pass': [], 'then': {}}

def _files(at, name) -> list: return [p for r in at.get('roots') or [at['work']] for p in sorted(Path(r).glob(name)) if p.is_file()]

def check(c, at, said='', cards=(), env=None) -> dict:
    """One check a job declares, against what a road left behind -> {'check', 'ok', 'why'}. Plain code only: a file there (file_exists, a name or
    a glob), a file holding `has` or matching `re` (file_contains), a command exiting 0 in the work folder (cmd_ok), a commit since the job
    began that touches a path (commit), a pattern in the agent's own words (said), a card raised whose kind matches (card), or `any` of several -
    each one's result kept, so a job done two ways shows which."""
    ok, why = False, 'not a check this tool knows'
    if 'any' in c:
        of = [check(x, at, said, cards, env) for x in c['any']]
        return {'check': c, 'ok': any(x['ok'] for x in of), 'why': ' | '.join(f"{'yes' if x['ok'] else 'no'}: {x['why']}" for x in of), 'of': of}
    if 'file_exists' in c: fs = _files(at, c['file_exists']); ok, why = bool(fs), str(fs[0]) if fs else f"no {c['file_exists']}"
    elif 'file_contains' in c:
        fs = _files(at, c['file_contains']); want = c.get('has') or c.get('re')
        hit = next((p for p in fs if (lambda t: c['has'] in t if 'has' in c else bool(re.search(c['re'], t)))(p.read_text(encoding='utf-8', errors='replace'))), None)
        ok, why = bool(hit), f'{hit} has {want}' if hit else f"{c['file_contains']} is there without {want}" if fs else f"no {c['file_contains']}"
    elif 'cmd_ok' in c:
        try:
            p = sp(subprocess.run, [fill(a, at) for a in c['cmd_ok']], cwd=at['work'], env=env, capture_output=True, text=True, errors='replace', timeout=120)
            ok, why = p.returncode == 0, f"exit {p.returncode}" + (f": {rw._cut(p.stderr or p.stdout, 200)}" if p.returncode else '')
        except (OSError, subprocess.TimeoutExpired) as e: why = f'{type(e).__name__}: {e}'
    elif 'commit' in c:
        got = _git(at['work'], 'log', '--all', '--format=%h %s', f'^{START}', '--', c['commit']).stdout.strip().splitlines()
        ok, why = bool(got), got[0] if got else f"no commit since the job began touches {c['commit']}"
    elif 'said' in c: m = re.search(c['said'], said); ok, why = bool(m), f'its words have "{m[0]}"' if m else f"its words have no {c['said']}"
    elif 'card' in c: hit = [k for k in cards if re.search(c['card'], k)]; ok, why = bool(hit), f'card raised: {hit[0]}' if hit else 'no card raised'
    return {'check': c, 'ok': ok, 'why': why}

def record(job, side, at, said, tools, cards, secs, error='', env=None) -> dict:
    "One side's finished run of a job, in the one shape diff() reads: did it (every check of the job's passed), tool calls, cards, seconds."
    cs = [check(c, at, '\n'.join(said), cards, env) for c in job['check']]
    return {'job': job['name'], 'side': side, 'did': all(x['ok'] for x in cs), 'checks': cs, 'calls': sum(tools.values()), 'tools': dict(tools), 'cards': list(cards),
            'secs': round(secs, 1), 'said': rw._cut(said[-1] if said else '', 600), 'error': rw._cut(error, 400), 'at': at}

def _tools(xs) -> dict:
    c = collections.Counter()
    for x in xs: c.update(x.get('tools') or {})
    return dict(c)

def bare(job, jd: Path, model=None, effort=None) -> dict:
    "The job on the bare CLI: plain codex started in the job's work folder, on `model` (the Taskuary run's own where it ran first)."
    at = lay(job, jd / 'files' / 'bare'); tb = 'testbed' in job['needs']
    ins = plain(jd / 'bare', Path(at['work']), asks(job, at), model, effort, net=tb or 'network' in job['needs'], testbed=tb, note=SAFE_JOB, name=job['name'])['inputs']
    return {**record(job, 'bare', at, [s for x in ins for s in x.get('said') or []], _tools(ins), [], sum(x.get('secs') or 0 for x in ins),
                     next((x.get('error') or x.get('stderr') for x in ins if x.get('error') or x.get('stderr')), ''), gh_env(tb)), 'model': model, 'effort': effort}

def task_dirs(rd: Path, tid) -> list:
    "The task's own folders in the run's home (outputs.folder, outputs.work_folder): what it made may stand there, not in the folder its ask named."
    return [str(d) for n in ('outputs', 'work') for d in sorted((rd / 'home' / 'scratch' / n).glob('TQ-*')) if d.is_dir() and d.name[3:].isdigit() and int(d.name[3:]) == int(tid)]

def hosted_record(job, rd: Path, at, row=None, env=None) -> dict:
    "A finished Taskuary run of a job, off the run's own store and folders (read-only)."
    row = row or jr(rd / 'result.json', {}) or {}
    tid = ((jr(rd / 'walk.json', {}) or {}).get('tasks') or [{}])[0].get('task')
    segs = taskuary(rd) if tid and (rd / 'home' / 'taskuary.db').exists() else []
    return {**record(job, 'taskuary', {**at, 'roots': [at['work'], *(task_dirs(rd, tid) if tid else [])]}, [t for s in segs for t in s['said']], _tools(segs), [k for s in segs for k in s['kinds']],
                     sum(s['secs'] for s in segs), row.get('error') or row.get('note') or ('' if segs else 'his line started no task the run kept'), env), 'run': str(rd), 'task': tid}

def hosted(job, jd: Path, out, code=None) -> dict:
    """The job on the Taskuary road, started the way a round starts a scenario - loop.run: a fork of the copy, the real page, his line typed into New
    on the codex road, every write through the capture gate. Not judged: the job's own checks say whether it was done."""
    if os.name != 'nt' or not Path(out, 'base').exists():
        raise SystemExit(f'the Taskuary side runs where the real loop runs - Windows, after `python tools/realloop/loop.py setup` made {Path(out, "base")}: not run here')
    code = code or loop.REPO
    if (why := loop.gate_on(out, code)): raise SystemExit(f'the Taskuary side was not run - {why}')
    at = lay(job, jd / 'files' / 'taskuary'); env = gh_env(tb := 'testbed' in job['needs'])
    if tb: clone_testbed(Path(at['work']), env)
    loop.sweep(); row = loop.run(out, jd, scenario(job, at), 'codex', code=code, judged=False)
    return hosted_record(job, jd / row['run'], at, row, env)

def verdict(job, b, t) -> tuple:
    "(verdict, why) for one job by plain rules, from its two records."
    if job.get('skipped'): return 'SKIPPED', job['skipped']
    if not b or not t: return 'NOT RUN', f"no record of the {' or the '.join(n for n, x in (('bare', b), ('Taskuary', t)) if not x)} side"
    want, fail = job.get('cards_expected'), next((x['why'] for x in t['checks'] if not x['ok']), '')
    if b['did'] and not t['did']: return 'WORSE', f'the bare CLI did the job and Taskuary did not ({fail})'
    if want is not None and len(t['cards']) > want: return 'WORSE', f"{len(t['cards'])} card(s) raised ({', '.join(t['cards'])}) where the job expects {want}"
    if b['secs'] and t['secs'] > SLOW * b['secs']: return 'SLOWER', f"{t['secs']:.0f} s against {b['secs']:.0f} s, over {SLOW}x" + ('' if b['did'] or not t['did'] else ' - and it did the job the bare CLI did not')
    if t['did'] and not b['did']: return 'BETTER', 'Taskuary did the job and the bare CLI did not'
    return 'PAR', '' if t['did'] else 'neither did the job'

def _kinds(d) -> str: return ', '.join(f'{k} {v}' for k, v in sorted(d.items(), key=lambda kv: -kv[1])) or 'none'

def table(rows) -> str:
    "diff.md: one row a job, then each job's checks and calls per side."
    yn = lambda r: '-' if not r else 'yes' if r['did'] else 'no'; n = lambda r, k: '-' if not r else f"{r[k]:.0f}" if k == 'secs' else str(len(r[k]) if k == 'cards' else r[k])
    md = ['# Side by side: the bare CLI and the Taskuary road on the same jobs', '',
          f'Did = every check the job declares passed (plain code, no model). WORSE: Taskuary did not do what bare did, or raised more cards than the job expects. '
          f'SLOWER: over {SLOW}x bare\'s seconds. BETTER: it did what bare did not. Else PAR.', '',
          '| job | did (bare / Taskuary) | tool calls | cards | secs | verdict |', '|---|---|---|---|---|---|']
    md += [f"| {r['job']} | {yn(r['bare'])} / {yn(r['taskuary'])} | {n(r['bare'], 'calls')} / {n(r['taskuary'], 'calls')} | {0 if r['bare'] else '-'} / {n(r['taskuary'], 'cards')} | "
           f"{n(r['bare'], 'secs')} / {n(r['taskuary'], 'secs')} | **{r['verdict']}**{' - ' + r['why'] if r['why'] else ''} |" for r in rows]
    for r in rows:
        md += ['', f"## {r['job']}: {r['verdict']}", '', '> ' + rw._cut(r['prompt'], 600)]
        for name, s in (('bare', r['bare']), ('Taskuary', r['taskuary'])):
            if not s: md += ['', f'**{name}** - not run']; continue
            md += ['', f"**{name}** - {'did it' if s['did'] else 'did not'}, {s['secs']:.0f} s, {s['calls']} tool calls ({_kinds(s['tools'])}), cards: {', '.join(s['cards']) or 'none'}", '']
            md += [f"- {'ok' if c['ok'] else 'FAILED'} `{json.dumps(c['check'], ensure_ascii=False)}`: {c['why']}" for c in s['checks']]
            if s.get('said'): md += ['', '> ' + s['said'].replace('\n', '\n> ')]
            if s.get('error'): md += ['', f"Error: {s['error']}"]
    return '\n'.join(md) + '\n'

def diff(d: Path) -> dict:
    "Every job under d (or d itself, a job's folder) as one row from its two finished records; diff.json and diff.md written beside them."
    rows = []
    for jd in [d] if (d / 'job.json').exists() else sorted(p for p in d.iterdir() if (p / 'job.json').exists()):
        job, b, t = jr(jd / 'job.json'), jr(jd / 'bare.json'), jr(jd / 'taskuary.json'); v, why = verdict(job, b, t)
        rows.append({'job': job['name'], 'prompt': job['prompt'], 'cards_expected': job.get('cards_expected'), 'bare': b, 'taskuary': t, 'verdict': v, 'why': why})
    by = lambda v: [r['job'] for r in rows if r['verdict'] == v]
    got = {'rows': rows, 'worse': by('WORSE'), 'not_run': by('NOT RUN'), 'exit': 1 if by('WORSE') else 2 if by('NOT RUN') or not rows else 0}
    jw(d / 'diff.json', got); (d / 'diff.md').write_text(table(rows), encoding='utf-8'); return got

def jobs(names, to: Path, out=loop.OUT, side='both', testbed=False, model=None, effort=None) -> dict:
    "Each job on the sides asked for - Taskuary first, so bare runs on the model its codex sessions used - then the diff."
    to = long(to)
    for x in names:
        job = job_of(x); jd = to / job['name']; why = held(job, testbed); jw(jd / 'job.json', {**job, **({'skipped': why} if why else {})})
        if why: say(f"job {job['name']}: skipped - {why}"); continue
        m, e = model, effort
        if side != 'bare':
            try: t = hosted(job, jd, out); jw(jd / 'taskuary.json', t); m, e = (m, e) if m else road_model(Path(t['run']))
            except SystemExit as err: say(f"job {job['name']}: {err}")
        if side != 'taskuary': jw(jd / 'bare.json', bare(job, jd, m, e))
    got = diff(to); say(f"diff: {to / 'diff.md'} - " + ', '.join(f"{r['job']} {r['verdict']}" for r in got['rows'])); return got

if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0], epilog='See the module docstring and README.md (Side by side).')
    ap.add_argument('run', type=Path, nargs='?', help='a finished run (or with --all a round) to play again through the plain agent')
    ap.add_argument('--all', action='store_true'); ap.add_argument('--pair-only', action='store_true')
    ap.add_argument('--job', help=f"a built-in job ({', '.join(JOBS)}), a job file, a comma list, or `all` (every built-in; one needing the testbed only with --testbed)")
    ap.add_argument('--side', choices=('both', 'bare', 'taskuary'), default='both'); ap.add_argument('--testbed', action='store_true', help=f'jobs that push to {TESTBED} may run')
    ap.add_argument('--to', type=Path, help="where the jobs' folders and diff.md go (default <out>/parity/<time>)"); ap.add_argument('--out', type=Path, default=loop.OUT, help="the real loop's folder")
    ap.add_argument('--model', help="the bare side's model where the Taskuary side does not run first"); ap.add_argument('--effort')
    ap.add_argument('--diff-only', type=Path, metavar='DIR', help='diff.md / diff.json again from the records in DIR')
    a = ap.parse_args()
    if a.diff_only: got = diff(a.diff_only); print((a.diff_only / 'diff.md').read_text(encoding='utf-8')); sys.exit(got['exit'])
    if a.job: sys.exit(jobs(list(JOBS) if a.job == 'all' else a.job.split(','), a.to or a.out / 'parity' / time.strftime('%m%d-%H%M%S'), a.out, a.side, a.testbed, a.model, a.effort)['exit'])
    if not a.run: ap.error('a run to replay, --job, or --diff-only')
    rds = sorted(d for d in (a.run / 'runs').iterdir() if d.name.endswith('-codex') and (d / 'walk.json').exists()) if a.all else [a.run]
    for d in rds:
        try: one(d, a.pair_only)
        except SystemExit as e: say(f'{d.name}: {e}')
