"""Time the prompt box's suggestions on a running Taskuary - the list of things he can pick as he types, and Jev's order of it.

    python tools/suggest_bench.py <base url> <owner token> [N=20] [--plain] [--no-names]

    e.g. python tools/suggest_bench.py http://127.0.0.1:8742 "$TOKEN" 20

READ-ONLY: it reads that Taskuary's own people and open tasks (GET /api/people, GET /api/tasks) to build half-typed lines like the
ones he types ("email er", "reply to Erin Bl", "@ra", "/po", "about vendor rev"), then POSTs each to /api/suggest - which answers
and writes, sends and runs nothing (suggest.py). Each call is the one a pause in his typing makes (`rank: true`: plain match, then
Jev's one parallel pass); --plain times the at-once call instead (no Jev). It prints each call - end-to-end ms, the server's own ms,
the ranker that ordered it and the chips (--no-names: no line or name is printed - lengths, kinds and scores only, to share) - then p50 / p95 / max of both times.
The token is the one the running app holds (open Taskuary from its app: the page's address carries it); nothing is saved anywhere.
"""
import json, sys, time, urllib.error, urllib.request


def call(base, token, method, path, body=None, timeout=15):
    req = urllib.request.Request(base.rstrip('/') + path, method=method, data=json.dumps(body).encode() if body is not None else None,
                                 headers={'X-Taskuary-Token': token, 'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=timeout) as r: return json.loads(r.read().decode() or '{}')


def pct(xs, p):
    s = sorted(xs)
    return s[min(len(s) - 1, int(p / 100 * len(s)))] if s else 0.0


def lines(people, tasks, n):
    "Half-typed lines from his own world - the shapes he types, cut where a pause would fall."
    names = [str(p.get('Name') or '').split() for p in people if str(p.get('Name') or '').strip() and '@' in str(p.get('Email') or '')]
    words = [w for t in tasks for w in str(t.get('Title') or '').split() if len(w) > 4 and w.isalpha()]
    shapes = []
    for i in range(n * 3):
        nm = names[i % len(names)] if names else ['Erin', 'Blake']
        first, last = nm[0], (nm[1] if len(nm) > 1 else '')
        w = words[i % len(words)] if words else 'report'
        shapes.append([f'email {first[:2].lower()}', f'reply to {first} {last[:2]}'.strip(), f'@{first[:3].lower()}', f'/{["po", "pos", "em", "ema", "is", "iss"][i // 10 % 6]}', f'/{["meet", "mee", "me", "rep", "rou", "das"][i // 10 % 6]}',
                       f'loop in {first.lower()}', f'about {w[:4].lower()}', f'schedule a meeting with {first[:3]}', f'send {first} the {w.lower()}',
                       f'post on {"lxr"[i // 10 % 3]}'][i % 10])
    # ...each line once: Taskuary keeps Jev's answer for a line it has ordered, and a repeat would time that, not Jev
    return list(dict.fromkeys(shapes))[:n]


def main(argv):
    flags = {a for a in argv if a.startswith('--')}
    args = [a for a in argv if not a.startswith('--')]
    if len(args) < 2: print(__doc__); return 2
    base, token, n = args[0], args[1], int(args[2]) if len(args) > 2 else 20
    try:
        people = call(base, token, 'GET', '/api/people?limit=60').get('data') or []
        tasks = call(base, token, 'GET', '/api/tasks?active=true')
        tasks = tasks.get('data') if isinstance(tasks, dict) else tasks
    except urllib.error.HTTPError as e:
        print(f'{base} answered {e.code}: {e.read().decode()[:200]}'); return 1
    except OSError as e:
        print(f'{base} did not answer: {e}'); return 1
    print(f'{len(people)} people, {len(tasks or [])} open tasks read; {n} calls, {"plain (no Jev)" if "--plain" in flags else "a pause (Jev)"} each\n')
    e2e, srv, rankers = [], [], {}
    for text in lines(people, tasks or [], n):
        t0 = time.perf_counter()
        try: r = call(base, token, 'POST', '/api/suggest', {'text': text, 'rank': '--plain' not in flags, 'where': 'new'})
        except Exception as e: print(f'  {text!r}: failed - {e}'); continue
        ms = (time.perf_counter() - t0) * 1000
        e2e.append(ms); srv.append(float(r.get('ms') or 0)); rankers[r.get('ranker') or '?'] = rankers.get(r.get('ranker') or '?', 0) + 1
        chips = ', '.join(f"{c.get('kind')}{'' if '--no-names' in flags else ':' + str(c.get('label'))} {c.get('score')}" for c in r.get('chips') or [])
        print(f"  {ms:7.1f} ms  server {float(r.get('ms') or 0):6.1f} ms  {r.get('ranker', '?'):5}  {(text if '--no-names' not in flags else f'<{len(text)} chars>')!r:34} -> {chips or '(none)'}"
              + (f"   [{r['why']}]" if r.get('why') else ''))
    if not e2e: print('no call answered'); return 1
    print(f"\nend to end  p50 {pct(e2e, 50):7.1f}  p95 {pct(e2e, 95):7.1f}  max {max(e2e):7.1f} ms")
    print(f"server      p50 {pct(srv, 50):7.1f}  p95 {pct(srv, 95):7.1f}  max {max(srv):7.1f} ms")
    print('ranked by   ' + ', '.join(f'{k} x{v}' for k, v in sorted(rankers.items())))
    return 0


if __name__ == '__main__': sys.exit(main(sys.argv[1:]))
