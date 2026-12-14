"""A RUN, WRITTEN DOWN AND SET BESIDE ANOTHER: report.md (per task, per group, totals, what failed and why), the side-by-side table of
several runs (a model x road each: score per group, time, tokens, cost, asks, looks), and `compare` - what regressed since a baseline."""
import json
from pathlib import Path

from .score import GROUPS, TITLES

# ...beyond these, a number that got worse is a regression (compare): a share of the baseline AND an absolute floor, so noise is not one
WORSE = {'wall_s': (0.5, 30), 'tokens_in': (0.3, 20_000), 'tokens_out': (0.3, 2_000), 'cost_usd': (0.3, 0.05), 'asks': (0, 1), 'failed_calls': (0, 2),
         'empty_space': (0, 1), 'clipped_or_empty': (0, 1), 'slowest_open_ms': (0.5, 300)}
WORDS = {'wall_s': 'time', 'tokens_in': 'tokens in', 'tokens_out': 'tokens out', 'cost_usd': 'cost', 'asks': 'things put to him', 'failed_calls': 'failed tool calls',
         'empty_space': 'empty space on screen', 'clipped_or_empty': 'clipped or empty cards', 'slowest_open_ms': 'slowest open from the rail (ms)'}
SUM = ('wall_s', 'turn_s', 'connect_s', 'connect_tries', 'tokens_in', 'tokens_cached', 'tokens_out', 'cost_usd', 'asks', 'cards', 'holds', 'questions', 'presses', 'tool_calls', 'failed_calls', 'ai_calls',
       'screenshots', 'empty_space', 'clipped_or_empty', 'words_not_drawn', 'frames')


def totals(results: list) -> dict:
    ran = [r for r in results if not r.get('skipped')]
    g = {k: {'got': sum((r['groups'].get(k) or {}).get('got', 0) for r in ran), 'of': sum((r['groups'].get(k) or {}).get('of', 0) for r in ran)} for k in GROUPS}
    got, of = sum(x['got'] for x in g.values()), sum(x['of'] for x in g.values())
    return {'tasks': len(results), 'ran': len(ran), 'skipped': len(results) - len(ran), 'groups': g, 'got': got, 'of': of, 'percent': round(100 * got / of, 1) if of else 0.0,
            'metrics': {k: round(sum(float((r.get('metrics') or {}).get(k) or 0) for r in ran), 4) for k in SUM}}


def _pct(g: dict) -> str: return f"{g['got']}/{g['of']}" if g.get('of') else '-'
def _n(v) -> str: return f'{v:,.0f}' if isinstance(v, (int, float)) and abs(v) >= 1000 else f'{v:g}' if isinstance(v, float) else str(v)
def _looks(m: dict) -> str:
    if not m.get('screenshots'): return 'no shots'
    bad = int(m.get('empty_space') or 0) + int(m.get('clipped_or_empty') or 0)
    return 'clean' if not bad else f'{bad} finding(s)'


def markdown(run: dict) -> str:
    t = run['totals']; m = t['metrics']; results = run['tasks']
    out = [f"# Eval run: {run['road']}" + (f" · {run['model']}" if run.get('model') else ''), '',
           f"{run.get('started')} - {run.get('ended')} · build {run.get('commit') or '?'} · eval set v{run.get('version')}", '',
           f"**{t['got']}/{t['of']} points ({t['percent']}%)** over {t['ran']} task(s)" + (f", {t['skipped']} not run" if t['skipped'] else '') +
           f" · {m['wall_s']:,.0f} s · {m['tokens_in']:,.0f} tokens in ({m['tokens_cached']:,.0f} cached), {m['tokens_out']:,.0f} out · ${m['cost_usd']:.2f} · "
           f"{m['asks']:.0f} things put to him · {m['tool_calls']:.0f} tool calls ({m['failed_calls']:.0f} failed)", '',
           f"**Verdict**  {sum(r.get('verdict') == 'pass' for r in results)} passed, {sum(r.get('verdict') == 'fail' for r in results)} failed, {sum(r.get('verdict') not in ('pass', 'fail') for r in results)} unscored", '',
           '## Per group', '', '| group | points |', '|---|---|', *[f"| {TITLES[g]} | {_pct(t['groups'][g])} |" for g in GROUPS], '',
           '## Per task', '', '| task | score | ' + ' | '.join(TITLES[g] for g in GROUPS) + ' | time | tokens in / out | cost | asks | calls (failed) | looks |', '|---|---|' + '---|' * (len(GROUPS) + 6)]
    for r in run['tasks']:
        if r.get('skipped'): out.append(f"| {r['task']} | {r['skipped']} |" + ' |' * (len(GROUPS) + 6)); continue
        x = r['metrics']
        out.append(f"| {r['task']} | **{r['got']}/{r['of']}** ({r['percent']}%) | " + ' | '.join(_pct(r['groups'][g]) for g in GROUPS) +
                   f" | {x['wall_s']:.0f} s | {x['tokens_in']:,} / {x['tokens_out']:,} | ${x['cost_usd']:.2f} | {x['asks']} | {x['tool_calls']} ({x['failed_calls']}) | {_looks(x)} |")
    fails = [(r['task'], c) for r in run['tasks'] for c in r.get('criteria') or [] if c['pass'] is False]
    out += ['', f'## What failed ({len(fails)})', '']
    out += [f"- **{task}** · `{c['id']}` ({c['points']} pt): {c['why']}" for task, c in fails] or ['Nothing.']
    judged = [(r['task'], j) for r in run['tasks'] for j in (r.get('judge') or {}).get('findings') or []]
    if any(r.get('judge') for r in run['tasks']):
        out += ['', f'## The judge (a model\'s reading, apart from the score: {len(judged)} finding(s))', '']
        out += [f"- **{task}** · {j.get('kind')}: {j.get('says')}" + (f" ({j.get('shot')})" if j.get('shot') else '') for task, j in judged] or ['Nothing.']
    out += ['', '## Every criterion', '']
    for r in run['tasks']:
        if r.get('skipped'): continue
        out += [f"### {r['task']}", '', '| | criterion | pts | why |', '|---|---|---|---|',
                *[f"| {'n/a' if c['pass'] is None else 'PASS' if c['pass'] else '**FAIL**'} | `{c['id']}` | {c['points']} | {str(c['why']).replace('|', '/')[:300]} |" for c in r['criteria']], '']
    return '\n'.join(out) + '\n'


def load(folder) -> dict:
    p = Path(folder); p = p / 'run.json' if p.is_dir() else p
    return json.loads(p.read_text(encoding='utf-8'))


def side_by_side(runs: list) -> str:
    "Several runs beside each other - each a model on a road: the totals, then every task's score, time and cost in each."
    name = lambda r: f"{r['road']}" + (f" · {r['model']}" if r.get('model') else '')
    out = ['# Side by side', '', '| | ' + ' | '.join(name(r) for r in runs) + ' |', '|---|' + '---|' * len(runs)]
    row = lambda label, f: out.append(f'| {label} | ' + ' | '.join(str(f(r)) for r in runs) + ' |')
    row('**score**', lambda r: f"**{r['totals']['got']}/{r['totals']['of']}** ({r['totals']['percent']}%)")
    for g in GROUPS: row(TITLES[g], lambda r, g=g: _pct(r['totals']['groups'][g]))
    row('tasks run', lambda r: f"{r['totals']['ran']} of {r['totals']['tasks']}")
    M = lambda k: (lambda r: r['totals']['metrics'].get(k, 0))
    row('time', lambda r: f"{M('wall_s')(r):,.0f} s"); row('agent turns / AI connect (tries)', lambda r: f"{M('turn_s')(r):,.0f} s / {M('connect_s')(r):,.0f} s ({M('connect_tries')(r):.0f})"); row('tokens in (cached)', lambda r: f"{M('tokens_in')(r):,.0f} ({M('tokens_cached')(r):,.0f})")
    row('tokens out', lambda r: f"{M('tokens_out')(r):,.0f}"); row('cost', lambda r: f"${M('cost_usd')(r):.2f}")
    row('things put to him (cards / held steps / questions)', lambda r: f"{M('asks')(r):.0f} ({M('cards')(r):.0f} / {M('holds')(r):.0f} / {M('questions')(r):.0f})")
    row('tool calls (failed)', lambda r: f"{M('tool_calls')(r):.0f} ({M('failed_calls')(r):.0f})")
    row('looks: empty space / clipped or empty cards', lambda r: f"{M('empty_space')(r):.0f} / {M('clipped_or_empty')(r):.0f} in {M('screenshots')(r):.0f} shots")
    row('turns whose words were never drawn', lambda r: f"{M('words_not_drawn')(r):.0f}")
    out += ['', '## Per task (score · time · cost)', '', '| task | ' + ' | '.join(name(r) for r in runs) + ' |', '|---|' + '---|' * len(runs)]
    for t in dict.fromkeys(x['task'] for r in runs for x in r['tasks']):
        cells = []
        for r in runs:
            x = next((x for x in r['tasks'] if x['task'] == t), None)
            cells.append('-' if not x else 'not run' if x.get('skipped') else f"{x['got']}/{x['of']} · {x['metrics']['wall_s']:.0f} s · ${x['metrics']['cost_usd']:.2f}")
        out.append(f'| {t} | ' + ' | '.join(cells) + ' |')
    out += ['', '## Where they differ (a criterion one passes and another fails)', '']
    for t in dict.fromkeys(x['task'] for r in runs for x in r['tasks']):
        by = {}
        for r in runs:
            for c in (next((x for x in r['tasks'] if x['task'] == t), None) or {}).get('criteria') or []: by.setdefault(c['id'], {})[name(r)] = c
        for cid, got in by.items():
            if {c['pass'] for c in got.values()} >= {True, False}:
                out.append(f"- **{t}** · `{cid}`: " + '; '.join(f"{n} {'passes' if c['pass'] else 'FAILS - ' + str(c['why'])[:160]}" for n, c in got.items() if c['pass'] is not None))
    return '\n'.join(out) + '\n'


def compare(run: dict, base: dict) -> dict:
    """What got worse since `base`: a criterion that passed and fails now, a task that ran and no longer does, a score that dropped, and time,
    tokens, cost, asks, failed calls or screen findings past their thresholds (WORSE). -> {regressions, improved, lines}."""
    reg, better = [], []
    for b in base['tasks']:
        r = next((x for x in run['tasks'] if x['task'] == b['task']), None)
        if b.get('skipped'): continue
        if not r or r.get('skipped'): reg.append(f"{b['task']}: ran in the baseline, {'not in this run' if not r else 'not run now - ' + r['skipped']}"); continue
        was = {c['id']: c for c in b['criteria']}
        for c in r['criteria']:
            w = was.get(c['id'])
            if w and w['pass'] is True and c['pass'] is False: reg.append(f"{b['task']} · {c['id']}: passed, FAILS now - {c['why']}")
            if w and w['pass'] is False and c['pass'] is True: better.append(f"{b['task']} · {c['id']}: failed, passes now")
        if r['percent'] < b['percent'] - 0.05: reg.append(f"{b['task']}: score {b['got']}/{b['of']} ({b['percent']}%) -> {r['got']}/{r['of']} ({r['percent']}%)")
        for k, (share, floor) in WORSE.items():
            old, new = float(b['metrics'].get(k) or 0), float(r['metrics'].get(k) or 0)
            if new - old >= floor and new > old * (1 + share): reg.append(f"{b['task']}: {WORDS[k]} {_n(old)} -> {_n(new)}")
    return {'regressions': reg, 'improved': better,
            'lines': [f"# Compared with {base.get('name') or 'the baseline'} ({base['road']} {base.get('model') or ''}, build {base.get('commit') or '?'})", '',
                      f"score {base['totals']['got']}/{base['totals']['of']} ({base['totals']['percent']}%) -> {run['totals']['got']}/{run['totals']['of']} ({run['totals']['percent']}%)", '',
                      f'## Regressions ({len(reg)})', '', *([f'- {x}' for x in reg] or ['None.']), '', f'## Improved ({len(better)})', '', *([f'- {x}' for x in better] or ['None.']), '']}
