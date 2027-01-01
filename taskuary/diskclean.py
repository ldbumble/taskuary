"""The disk cleanup's own process (retention.disk_cleanup): `python -m taskuary.diskclean` reads the job as JSON, walks both homes, removes what may go and
prints what it did. It never opens the store, and nothing here runs inside the app."""
import json, os, sys
from pathlib import Path

from .sharing import replay_old

CACHE_IDLE_DAYS = 7
BROWSER_CACHES = frozenset({'Cache', 'Code Cache', 'GPUCache', 'CacheStorage', 'ScriptCache', 'GrShaderCache', 'ShaderCache',
                            'DawnCache', 'DawnGraphiteCache', 'DawnWebGPUCache', 'component_crx_cache'})
# ...never removed whatever path leads to them: a name anywhere in a candidate's path, or a file's own name inside one that goes
KEPT_PARTS = frozenset({'attachments', 'artifacts', 'outputs', 'output-turns', 'backups', 'memory', 'Local Storage', 'Session Storage',
                        'IndexedDB', 'Cookies', 'Login Data', 'Network'})
KEPT_NAMES = frozenset({'taskuary.db', 'taskuary.db-wal', 'taskuary.db-shm', 'config.toml', 'wall.key', '.credentials.json', 'auth.json',
                        'SOUL.md', 'JOB.md', 'LEARNED.md', 'MEMORY.md', 'Cookies', 'Cookies-journal', 'Login Data', 'Login Data-journal',
                        'Web Data', 'Preferences', 'Local State'})


def _size(p: Path) -> tuple:
    "(bytes, newest mtime) of a file or a tree - symlinks counted as themselves, never followed; what cannot be read counts nothing."
    try: st = os.lstat(p)
    except OSError: return 0, 0.0
    if not os.path.isdir(p) or os.path.islink(p): return st.st_size, st.st_mtime
    n, at = 0, 0.0                                   # ...a tree's age is its newest file's: a folder's own stamp moves with any listing
    for root, dirs, files in os.walk(p, onerror=lambda e: None):
        for f in files + [d for d in dirs if os.path.islink(os.path.join(root, d))]:
            try: s = os.lstat(os.path.join(root, f)); n += s.st_size; at = max(at, s.st_mtime)
            except OSError: pass
    return n, at or st.st_mtime


def survey(homes: dict) -> dict:
    "Bytes per top-level folder of each home, biggest first, and each home's total."
    out = {}
    for name, h in homes.items():
        folders = {}
        try: kids = list(os.scandir(h))
        except OSError: kids = []
        for e in kids:
            b = _size(Path(e.path))[0]
            key = e.name if e.is_dir(follow_symlinks=False) else '(files)'
            folders[key] = folders.get(key, 0) + b
        out[name] = {'path': str(h), 'total': sum(folders.values()), 'folders': dict(sorted(folders.items(), key=lambda kv: -kv[1]))}
    return out


def _kept(p: Path, base: Path) -> bool:
    "Is `p` something this cleanup never removes - by a name on its path under `base`, or its own name."
    try: parts = p.relative_to(base).parts
    except ValueError: return True                   # ...nor anything outside the homes
    return not parts or p.name in KEPT_NAMES or any(x in KEPT_PARTS for x in parts)


def _session_index(h: dict) -> dict:
    "{native session id: [its files and folders]} across the agent home's claude/projects, codex/sessions and each AI card's Codex home."
    idx = {}
    def add(k, p): idx.setdefault(k, []).append(p)
    proj = h['agent'] / 'claude' / 'projects'
    for d in (proj.iterdir() if proj.is_dir() else ()):
        for f in (d.iterdir() if d.is_dir() else ()):
            add(f.stem if f.suffix == '.jsonl' else f.name, f)
    for sess in [h['agent'] / 'codex' / 'sessions', *(h['home'] / 'harness').glob('card-*/sessions')]:
        for f in (sess.rglob('rollout-*.jsonl') if sess.is_dir() else ()):
            add(f.stem[-36:], f)
    return idx


def candidates(h: dict, job: dict) -> list:
    """Everything this cleanup MAY remove, oldest first: {path, base, kind, at (epoch), bytes, tid, due}. `due` is the plain rule's: a cache
    idle CACHE_IDLE_DAYS, a task closed `keep_days`. The caches that are not are only for the cap."""
    out, t = [], job['now']
    idle, keep = t - CACHE_IDLE_DAYS * 86400, t - job['keep_days'] * 86400
    def add(p, base, kind, due_at, tid=None, at=None):
        if not os.path.lexists(p) or _kept(Path(p), base): return
        b, m = _size(Path(p))
        at = m if at is None else at
        out.append({'path': Path(p), 'base': base, 'kind': kind, 'at': at, 'bytes': b, 'tid': tid, 'due': at < due_at})
    cache = h['home'] / 'cache'
    for f in (cache.iterdir() if cache.is_dir() else ()): add(f, h['home'], 'cache', idle)
    replays = h['home'] / 'scratch' / 'replays'
    for f in (replays.iterdir() if replays.is_dir() else ()):
        if replay_old(f, t): add(f, h['home'], 'cache', t)          # ...a younger one may still be being made: never the cap's either
    for base, root in ((h['home'], h['home'] / 'browser-profiles'), (h['agent'], h['agent'] / 'agent-browser')):
        for r, dirs, _ in os.walk(root, onerror=lambda e: None):
            for d in [d for d in dirs if d in BROWSER_CACHES]:
                dirs.remove(d); add(Path(r) / d, base, 'browser', idle)
            dirs[:] = [d for d in dirs if d not in KEPT_PARTS]
    idx = None
    for k in job['tasks']:
        tid, closed = k['tid'], k['closed']
        if closed >= keep: continue                  # ...a task's files keep their days however far over the cap: one closed yesterday lost 216 MB, and was reopened
        add(Path(k['work']), h['home'], 'task', keep, tid, closed)
        add(h['agent'] / 'claude' / 'projects' / k['slug'], h['agent'], 'task', keep, tid, closed)
        if k['ids'] and idx is None: idx = _session_index(h)
        for i in k['ids']:
            for p in (idx or {}).get(i, ()): add(p, h['agent'] if p.is_relative_to(h['agent']) else h['home'], 'task', keep, tid, closed)
    seen, uniq = set(), []
    for c in sorted(out, key=lambda c: c['at']):               # ...one path once, a task's folder before a file inside it
        if any(c['path'] == s or c['path'].is_relative_to(s) for s in seen): continue
        seen.add(c['path']); uniq.append(c)
    return uniq


def _remove(c: dict) -> tuple:
    """(bytes freed, files skipped) - file by file, so one that is locked or kept is skipped and the rest still go; empty folders after."""
    p, freed, skipped = c['path'], 0, 0
    def one(f: Path):
        nonlocal freed, skipped
        if f.name in KEPT_NAMES: skipped += 1; return
        try: n = os.lstat(f).st_size; os.unlink(f); freed += n
        except OSError: skipped += 1
    if os.path.isdir(p) and not os.path.islink(p):
        for r, dirs, files in os.walk(p, topdown=False, onerror=lambda e: None):
            for f in files + [d for d in dirs if os.path.islink(os.path.join(r, d))]: one(Path(r) / f)
            try: os.rmdir(r)
            except OSError: pass
    else: one(p)
    return freed, skipped


def run(job: dict) -> dict:
    h = {'home': Path(job['home']), 'agent': Path(job['agent'])}
    before = survey(h)
    total, cap, gone, by_kind, skipped = sum(v['total'] for v in before.values()), job['cap'], [], {}, 0
    def go(c, why):
        nonlocal total, skipped
        freed, sk = _remove(c)
        skipped += sk; total -= freed
        if not freed and sk: return
        by_kind[c['kind']] = by_kind.get(c['kind'], 0) + freed
        gone.append({'path': f"{'agent home' if c['base'] == h['agent'] else 'home'}/{c['path'].relative_to(c['base']).as_posix()}", 'tid': c['tid'],
                     'kind': c['kind'], 'bytes': freed, 'why': why, 'skipped': sk})
    cands = candidates(h, job)
    for c in [c for c in cands if c['due']]: go(c, 'due')
    for c in [c for c in cands if not c['due']]:
        if not cap or total <= cap: break
        go(c, 'over the cap')
    after = survey(h) if gone else before
    total = sum(v['total'] for v in after.values())
    big = sorted(((f"{'agent home' if n == 'agent' else 'home'}/{k}", b) for n, v in after.items() for k, b in v['folders'].items()), key=lambda kv: -kv[1])[:3]
    return {'total': total, 'homes': after, 'removed_bytes': sum(by_kind.values()), 'removed': len(gone), 'by_kind': by_kind, 'skipped': skipped, 'cap': cap,
            'over': bool(cap and total > cap), 'big': big, 'gone': gone}


if __name__ == '__main__': print(json.dumps(run(json.loads(sys.stdin.read()))))
