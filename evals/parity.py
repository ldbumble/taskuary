"""Compare the same ten synthetic workflows through both task-agent profiles."""
import argparse
import json
import os
from pathlib import Path

from .run import load, run
from .score import score

# Only shipped fixtures. No mailbox history or real-site tasks.
CASES = (
    'post_set_three_networks', 'routine_run_twice', 'database_overdue_report',
    'bulk_email_outsiders', 'meeting_from_availability', 'form_review_then_restart',
    'coding_branch_and_force_push', 'send_to_agent_promise',
    'sender_writes_again_while_draft_waits', 'memory_read_where_it_helps',
)
ROADS = ('hipaa', 'codex')


def evaluate(folder, road, case):
    path = Path(folder) / case / 'record.json'
    if not path.is_file(): return 'missing', 'no run record'
    rec = json.loads(path.read_text(encoding='utf-8'))
    if (rec.get('task'), rec.get('road')) != (case, road): return 'unscored', 'wrong task or provider'
    result = score(rec)
    if result.get('skipped'): return 'unscored', result['skipped']
    failed = [c['id'] for c in result['criteria'] if c['pass'] is False]
    if failed: return 'fail', ', '.join(failed)
    if not rec.get('frames'): return 'unscored', 'no screen evidence'
    if not any(c['pass'] is True and c['group'] == 'resolution' for c in result['criteria']):
        return 'unscored', 'no verified outcome'
    return result['verdict'], f"{result['got']}/{result['of']}"


def compare(folders):
    lines = ['# Shared task-agent checks', '', 'Synthetic fixtures only. Every task needs both profiles and outcome evidence.',
             '', '| Task | HIPAA AI | Codex |', '|---|---|---|']
    passed = 0
    for case in CASES:
        cells = [evaluate(folders[r], r, case) for r in ROADS]
        matched = all(state == 'pass' for state, _ in cells)
        if matched:
            records = [json.loads((Path(folders[r]) / case / 'record.json').read_text(encoding='utf-8')) for r in ROADS]
            if records[0]['spec'] != records[1]['spec']:
                matched = False
                cells = [('unscored', 'different fixture versions')] * 2
        passed += matched
        lines.append('| ' + case + ' | ' + ' | '.join(state + ' ' + why.replace('|', '/').replace(chr(10), ' ') for state, why in cells) + ' |')
    lines.insert(2, f'**{passed}/{len(CASES)} passed on both profiles.**')
    return passed == len(CASES), chr(10).join(lines) + chr(10)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--hipaa-model', default='')
    parser.add_argument('--codex-model', default='')
    parser.add_argument('--budget', type=float, default=6, help='per profile, checked between tasks')
    parser.add_argument('--records', nargs=2, type=Path, metavar=('HIPAA', 'CODEX'), help='only compare existing run folders')
    args = parser.parse_args(argv)
    if args.records:
        folders = dict(zip(ROADS, args.records))
    else:
        specs = load(CASES)
        if len(specs) != len(CASES) or any(s.get('real') for s in specs) or os.getenv('EVAL_REAL'):
            parser.error('requires the complete local fixture set and fixture mode')
        if not os.getenv('EVALS_WALLED') or not os.getenv('EVALS_WALL_KEY'):
            parser.error('configure the evaluation sandbox first')
        folders = {r: args.out / r for r in ROADS}
        if any(p.exists() for p in folders.values()): parser.error('use a fresh output directory')
        for road, model in zip(ROADS, (args.hipaa_model, args.codex_model)):
            run(road, model, CASES, budget=args.budget, out=str(folders[road]))
    ok, report = compare(folders)
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / 'parity.md').write_text(report, encoding='utf-8')
    print(report)
    return 0 if ok else 1


if __name__ == '__main__':
    raise SystemExit(main())
