"""Print one part of the pytest files, balanced by size, for CI to run the suite in parallel halves.
Windows took 20-24 of its 35 minutes in one job, and a slow runner ran out of time with no test failing (2026-11-09)."""
import sys
from pathlib import Path

# ...but a small file can be a long run: the audit corpus drives every scenario on every agent backend (about 9 minutes) - weighed as that
# share of the suite's ~45 minutes, so it gets a part to itself rather than doubling one (2026-11-10)
# ...and so can five more (Windows part 3, 2026-11-26: the split is by size, a file grew, and all five fell into one part - 34 minutes at 84%
# when the job's 35 ran out, no test hanging). Each by its measured share of the Windows run, so no part can draw them all
SHARE = {'test_audit_scenarios.py': 0.11, 'test_assistant_queries.py': 0.04, 'test_landing.py': 0.005, 'test_line_road.py': 0.01,
         'test_every_card_kind.py': 0.008,
         # ...and the core spec (2026-12-13): 91 tests, each a real turn on four roads with real git pushes, ~12 s apiece on Windows - 18 minutes
         # from a 40 KB file, drawn into one part with two other long ones: part 5 was at 36% when its 35 minutes ran out, on both OSes
         'test_core_simple_spec.py': 0.15,
         # ...and the card invariants (2026-12-14): 60 random timelines, 20 minutes on Windows from a 30 KB file - Windows part 5 ran out of
         # its 35 minutes at 68% on three runs in a row, no test hanging
         'test_card_invariants.py': 0.135,
         # ...each now its measured part of the Windows run (2026-12-15, two full runs: core spec 23 of 152 minutes, card invariants 21, audit 17)
         }

# A PUSH'S OWN SET IS SPLIT BY WHAT EACH FILE TOOK (seconds on ubuntu, 2026-12-29): by size and the shares above one part ran 17 of its 20 minutes and
# another 6, and a slow runner ran out of time with no test failing. The rest of the set is seconds a file, weighed by its size
TOOK = {'test_reads_answer_at_once.py': 250, 'test_presses_count_statements.py': 240, 'test_road_conformance.py': 260, 'test_moves_instant.py': 170,
        'test_presses_fast.py': 140, 'test_chatlog.py': 145, 'test_card_invariants.py': 115, 'test_demo.py': 80, 'test_acp_coding.py': 78,
        'test_bulk_card.py': 73, 'test_shell_gate.py': 70, 'test_acp_road.py': 60, 'test_agent_job_contract.py': 50, 'test_every_card_takes_items.py': 38}

def quality(root='tests') -> list[Path]:
    "The files tests/QUALITY names - a folder for every test file in it."
    names = [l.strip() for l in (Path(root) / 'QUALITY').read_text(encoding='utf-8').splitlines() if l.strip() and not l.startswith('#')]
    return [f for n in names for f in (sorted(Path(n).rglob('test_*.py')) if Path(n).is_dir() else [Path(n)])]

def shard(part: int, of: int, root='tests', only=None) -> list[str]:
    all_ = only or list(Path(root).rglob('test_*.py'))
    # a SHARE is that file's part of the whole run, so it is weighed against the rest's size, not the folder's (2026-12-15: weighed against the
    # folder's, 0.12 came out as 7% - the 23-minute core spec drew 11 more minutes into its part, and Windows part 3 ran out of its 35)
    rest = sum(p.stat().st_size for p in all_ if p.name not in SHARE); shared = sum(SHARE[p.name] for p in all_ if p.name in SHARE)
    size = lambda p: int(rest * SHARE[p.name] / (1 - shared)) if p.name in SHARE else p.stat().st_size
    if only: size = lambda p: TOOK.get(p.name) or min(30, 2 + p.stat().st_size / 10000)
    fs = sorted(all_, key=lambda p: (-size(p), str(p)))
    bins = [[0, []] for _ in range(of)]
    for f in fs: b = min(bins, key=lambda x: x[0]); b[0] += size(f); b[1].append(f.as_posix())
    return sorted(bins[part - 1][1])

if __name__ == '__main__':     # `part of` - the whole suite; `--quality part of` - only what tests/QUALITY names
    q = sys.argv[1] == '--quality'; a = sys.argv[2:] if q else sys.argv[1:]
    print('\n'.join(shard(int(a[0]), int(a[1]), only=quality() if q else None)))
