"""Compare the decision models on one small job: ranking what the owner is reaching for as he types.

    DECIDE_KEY=sk-... python tools/decide_bench.py typesafe
    DECIDE_KEY=sk-... python tools/decide_bench.py subq [--n 10] [--model subq-snap-1.3]

The key comes from the environment only (DECIDE_KEY, or TYPESAFE_API_KEY / SUBQ_API_KEY by card type) and is never written
anywhere. It asks N small ranking questions through the app's own client (taskuary.decide.ask - the same road, scrub and
error words the judge and the prompt-box ranker use): the half-typed line 'email er', and one yes/no per candidate, N times. Prints each
question's probabilities, best first, then p50 and max milliseconds per call.
"""
import argparse, os, statistics, sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from taskuary import decide  # noqa: E402

CANDIDATES = ['Email', 'Post to LinkedIn', 'Schedule a meeting', 'Erin Blake', 'Gail Moreno', 'Pay a bill']
LINE = 'email er'


def questions() -> dict:
    return {f'c{i}': (f'The owner is typing a line into a prompt box. Is "{c}" the thing they are reaching for?',
                      f'The words typed so far point at "{c}".') for i, c in enumerate(CANDIDATES)}


def run(kind: str, key: str, n: int = 10, model: str = '', ask=None) -> dict:
    ask = ask or decide.ask
    qs, ms, rows = questions(), [], []
    for typed in [LINE] * n:
        t0 = time.monotonic()
        got = ask(key, f'Typed so far: {typed!r}', qs, 20, kind=kind, model=model)
        ms.append((time.monotonic() - t0) * 1000)
        ranked = sorted(((CANDIDATES[int(k[1:])], p) for k, (_y, p) in got.items()), key=lambda x: -x[1])
        rows.append((typed, ranked))
    return {'rows': rows, 'p50': statistics.median(ms), 'max': max(ms)}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('kind', choices=decide.types(), help='the card type to ask')
    ap.add_argument('--n', type=int, default=10)
    ap.add_argument('--model', default='', help="blank = the provider's default (connectorcatalog.json)")
    a = ap.parse_args(argv)
    key = os.environ.get('DECIDE_KEY') or os.environ.get({'typesafe': 'TYPESAFE_API_KEY', 'subq': 'SUBQ_API_KEY'}.get(a.kind, ''), '')
    if not key: raise SystemExit('set DECIDE_KEY (or TYPESAFE_API_KEY / SUBQ_API_KEY) in the environment')
    out = run(a.kind, key, a.n, a.model)
    for typed, ranked in out['rows']:
        print(f'{typed!r:12} ' + '  '.join(f'{c} {p:.2f}' for c, p in ranked))
    print(f"{a.kind} ({a.model or decide.provider(a.kind)['model']}): {len(out['rows'])} calls, "
          f"p50 {out['p50']:.0f} ms, max {out['max']:.0f} ms")
    return out


if __name__ == '__main__':
    main()
