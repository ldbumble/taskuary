"""python -m evals list | run | score | side | compare | rules   (evals/README.md)"""
import argparse, json, sys
from pathlib import Path


def main(argv=None) -> int:
    for s in (sys.stdout, sys.stderr):
        try: s.reconfigure(encoding='utf-8')
        except Exception: pass
    from .app import ROADS
    ap = argparse.ArgumentParser(prog='python -m evals', description='The eval set: the walks\' scenarios as scored tasks.')
    sub = ap.add_subparsers(dest='cmd', required=True)
    sub.add_parser('list', help='the tasks, and what each exercises')
    r = sub.add_parser('run', help='run tasks on a road, score them, write the run folder')
    r.add_argument('--road', required=True, choices=list(ROADS), help='; '.join(f'{k}: {v}' for k, v in ROADS.items()))
    r.add_argument('--model', default='', help='a model name, or by tier: hard=<name>,quick=<name>')
    r.add_argument('--tasks', default='', help='ids, comma separated (default: all)')
    r.add_argument('--budget', type=float, default=6.0, help='stop once the run has spent this many dollars (default 6)')
    r.add_argument('--out', default='', help='the run folder (default evals/runs/<time>-<road>-<model>)')
    r.add_argument('--no-shots', action='store_true', help='take no screenshots')
    r.add_argument('--keep-home', action='store_true', help="keep each task's test home (its path is in the record)")
    r.add_argument('--press-after', type=float, default=0, help="seconds he lets each task's first card wait before he presses it (a long hold)")
    r.add_argument('--real', action='store_true', help='also run the real-site tasks (evals/real/: real sites, accounts the agent makes itself; never in CI)')
    r.add_argument('--judge', action='store_true', help='also ask the judge model what code cannot decide (off by default; it spends)')
    s = sub.add_parser('score', help="score a run's records again with the scorer as it is now")
    s.add_argument('run')
    d = sub.add_parser('side', help='several runs side by side: score per group, time, tokens, cost, asks, looks')
    d.add_argument('runs', nargs='+'); d.add_argument('--out', default='')
    c = sub.add_parser('compare', help='what regressed since a baseline; exits 1 when anything did')
    c.add_argument('run'); c.add_argument('baseline')
    u = sub.add_parser('rules', help="the screen rules (evals/screenrules.py) on what CI's demo-world check recorded (website/browser/rule-checks.mjs); exits 1 when a row fails")
    u.add_argument('file'); u.add_argument('ids', nargs='*', help='only these rows'); u.add_argument('--out', default='', help='each row\'s verdict and why, as JSON')
    a = ap.parse_args(argv)
    if a.cmd == 'rules':
        from .screenrules import rules_cli
        return rules_cli(a.file, a.ids, a.out)
    if a.cmd == 'list':
        from .run import load
        for t in load(real=True): print(f"{t['id']:<26} {t.get('tier', 'quick'):<6} {('needs ' + ','.join(t['needs'])) if t.get('needs') else '':<16} {t['title']}\n{'':<26} exercises: {t.get('exercises', '')}")
        return 0
    if a.cmd == 'run':
        from .run import run
        run(a.road, a.model, [x for x in a.tasks.split(',') if x] or None, a.budget, a.out or None, not a.no_shots, a.keep_home, a.judge, a.press_after, a.real); return 0
    if a.cmd == 'score':
        from .run import rescore
        print(rescore(a.run)); return 0
    from .report import compare, load, side_by_side
    if a.cmd == 'side':
        text = side_by_side([load(x) for x in a.runs])
        if a.out: Path(a.out).write_text(text, encoding='utf-8')
        print(text); return 0
    got = compare(load(a.run), load(a.baseline))
    print('\n'.join(got['lines'])); print(side_by_side([load(a.baseline), load(a.run)]))
    return 1 if got['regressions'] else 0


if __name__ == '__main__': sys.exit(main())
