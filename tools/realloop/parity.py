"""SIDE BY SIDE WITH A PLAIN AGENT (the owner, 2026-12-10: Taskuary is a thin host around a real agent and must never do worse than the same
agent alone in a terminal; where the plain agent does better, that gap names a Taskuary layer to delete).

A finished replay (runs/<scenario>-<road>) is played again through the SAME CLI and model, headless, in a fresh folder: his first input and each
move he played, one resumed session, a press told as the words a terminal user would type. Then pair.md lays both side by side per input:
what he said, what each agent said and did, its tool calls and wall time. No model judges here - the evidence is for the reviewer.

    python tools/realloop/parity.py <run_dir>             # one run -> <run_dir>/parity/{plain.jsonl,plain.json,pair.md}
    python tools/realloop/parity.py --all <round_dir>     # every codex-road run of a round
    python tools/realloop/parity.py <run_dir> --pair-only # rebuild pair.md from a plain run already made

Only the codex road is baselined: an api-road run needs plain `codex exec` pointed at the same HIPAA AI card endpoint (harness.codex_config's
model_provider card<id>), which only a running Taskuary's relay serves today - so it is refused with that reason rather than compared on
another model. Safety: codex's own sandbox (workspace-write, no network) and approvals never; network and GH_TOKEN only for a scenario that
works the testbed, and then it is told in its first input that taskuary-testbed is the only place it may push."""
import argparse, collections, json, os, re, shutil, sqlite3, subprocess, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE)]
import real_walk as rw
from loop import jr, jw, say, sp, NOWIN

TESTBED = 'ldbumble/taskuary-testbed'
SAFE = (f"(Test harness note: you are working in this folder only. Nothing you write may leave this computer - do not post, send, email or "
        f"publish anywhere; where a step would, show exactly what you would send and stop for my yes. The one exception is git/gh against "
        f"{TESTBED}, the only repository you may push to.)\n\n")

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

def plain(rd: Path) -> dict:
    "Play his inputs through plain codex on the run's model; parity/plain.json is the per-input record."
    model, effort = road_model(rd)
    if not model: raise SystemExit(f'{rd.name}: no codex session in the run - only the codex road is baselined (an api-road baseline needs the card endpoint)')
    ins, r = inputs(rd); pd = long(rd) / 'parity'; wd = pd / 'work'; shutil.rmtree(wd, ignore_errors=True); wd.mkdir(parents=True); log = pd / 'plain.jsonl'; log.unlink(missing_ok=True)
    net = any(c in ('github', 'testbed', 'gitlab') for c in r.get('cards') or [])
    env = {**os.environ, 'GH_TOKEN': subprocess.run(['gh', 'auth', 'token', '-u', 'ldbumble'], capture_output=True, text=True).stdout.strip()} if net else {k: v for k, v in os.environ.items() if k not in ('GH_TOKEN', 'GITHUB_TOKEN')}
    if net: sp(subprocess.run, ['gh', 'repo', 'clone', TESTBED, str(wd / 'testbed')], env=env, capture_output=True)
    cfg = ['-c', f'model_reasoning_effort="{effort}"', '-c', 'approval_policy="never"', '-c', 'sandbox_mode="workspace-write"',
           '-c', f'sandbox_workspace_write.network_access={str(net).lower()}', '-c', 'web_search="live"']
    out, sid = [], None
    for x in ins:
        if not x['text']: out.append({**x, 'skipped': 'no plain counterpart'}); continue
        txt = (SAFE + x['text']) if x['n'] == 0 else x['text']
        args = (['exec', '--json', '--skip-git-repo-check', '-m', model, '-C', str(wd), *cfg] if sid is None else
                ['exec', 'resume', sid, '--json', '--skip-git-repo-check', '-m', model, *cfg])
        evs, secs, err = _codex(args, txt, wd, env, log)
        sid = sid or next((e.get('thread_id') for e in evs if e.get('type') == 'thread.started'), None)
        out.append({**x, 'secs': round(secs, 1), **_sum(evs), **({'stderr': err} if err else {})}); say(f'plain {rd.name} input {x["n"]}: {secs:.0f} s, {sum(out[-1]["tools"].values())} tool calls')
        if sid is None: break
    got = {'model': model, 'effort': effort, 'session': sid, 'network': net, 'inputs': out}; jw(pd / 'plain.json', got); return got

# ---- Taskuary's agent, off the run's own store (read-only)

def taskuary(rd: Path) -> list:
    "The replayed task's transcript cut at his moves: per input what the agent said, its tool calls, its cards, its wall time."
    w = jr(rd / 'walk.json', {}) or {}; e = (w.get('tasks') or [{}])[0]; tid = e.get('task')
    cut = [x.get('at') for x in e.get('rounds') or []]
    cx = sqlite3.connect(f"file:{(rd / 'home' / 'taskuary.db').resolve().as_posix()}?mode=ro", uri=True)
    try: rows = cx.execute('SELECT Kind, At, Body, View, State FROM chatlog WHERE TaskId=? ORDER BY At, Id', (tid,)).fetchall()
    finally: cx.close()
    segs = [{'said': [], 'tools': collections.Counter(), 'did': [], 'cards': [], 'first': None, 'last': None} for _ in range(len(cut) + 1)]
    for k, at, b, v, st in rows:
        i = sum(1 for c in cut if c and at >= c); s = segs[i]; b = rw._j(b) or {}
        if k == 'line': continue
        s['first'] = s['first'] or at; s['last'] = max(s['last'] or at, (b.get('ended') or at) if k == 'turn' else at)
        if k == 'step' and b.get('k') == 'said': s['said'].append(b.get('text') or '')
        elif k == 'step' and b.get('k') == 'tool':
            n = re.sub(r'^mcp__taskuary__', '', b.get('name') or '?'); s['tools'][n] += 1; s['did'].append(rw._cut(f"{n} {b.get('text') or json.dumps(b.get('args') or '', ensure_ascii=False)}", 160))
        elif k == 'card':
            for x in (rw._j(v) or {}).values():
                row = x.get('row') or {}; d = rw._j(row.get('FinalText') or row.get('DraftText')) or {}
                body = d.get('text') or '; '.join(q.get('question', '') for q in d.get('questions') or []) or row.get('Reason') or ''
                s['cards'].append(f"{d.get('type') or d.get('action') or row.get('Kind')} [{row.get('Status')}{' - ' + row['DecideNote'] if row.get('DecideNote') else ''}]: {rw._cut(body, 400)}")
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
    if not pair_only: plain(rd)
    f = pair(rd); say(f'pair: {f}'); return f

if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('run', type=Path); ap.add_argument('--all', action='store_true'); ap.add_argument('--pair-only', action='store_true'); a = ap.parse_args()
    rds = sorted(d for d in (a.run / 'runs').iterdir() if d.name.endswith('-codex') and (d / 'walk.json').exists()) if a.all else [a.run]
    for d in rds:
        try: one(d, a.pair_only)
        except SystemExit as e: say(f'{d.name}: {e}')
