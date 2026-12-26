"""Chat retention (PW-156 to PW-161): archived guide conversations expire on their own clock.

A history read used to be the cleanup: concierge.chats() marked anything older than a hardcoded twenty
days `dropped` on the way past, so listing past chats mutated them. Retention is now one scheduled
lifecycle operation - once a day, from the app's own clock - with a setting (`chat_keep_days`,
fifteen by default). It removes only ARCHIVED guide conversations whose last word is older than the
cutoff: never the open chat, never a real task. What a chat said about a task was mirrored onto that
task as it was said (concierge.record_related), operation receipts and correction evidence are keyed
to their targets, and memories and rules are their own rows - none of it lives on the archive, so
none of it goes with it.
"""
from datetime import datetime, timedelta
from loguru import logger

from . import general

KEY, DEFAULT_DAYS, RAN_KEY = 'chat_keep_days', 15, 'chat_cleanup_at'


def keep_days(store) -> int:
    try: return max(1, int(store.get_setting(KEY) or DEFAULT_DAYS))
    except (TypeError, ValueError): return DEFAULT_DAYS


def cutoff(store, now: datetime = None) -> str:
    return ((now or datetime.now()) - timedelta(days=keep_days(store))).strftime('%Y-%m-%d %H:%M:%S')


def last_word(store, task: dict) -> str:
    rows = general.chat_rows(store, task['TaskId'])
    return str((rows[-1]['CreatedAt'] if rows else task.get('CreatedAt')) or '')


def eligible(store, now: datetime = None) -> list:
    """Archived guide conversations whose last word is older than the cutoff. The open chat is never archived
    (its status is open), so it is never here whatever its age."""
    cut = cutoff(store, now)
    return [t for t in store.dock_tasks(general.DOCK_TAG, limit=10_000) if t.get('Status') in ('done', 'dropped') and last_word(store, t) < cut]


def cleanup(store, now: datetime = None, actor: str = 'retention') -> dict:
    """Remove every eligible archive: the conversation rows and the guide task that held them, nothing else."""
    from .concierge import SID_KEY
    cut, gone = cutoff(store, now), []
    for t in eligible(store, now):
        tid = t['TaskId']
        store.set_setting(f'{SID_KEY}:{tid}', '', actor)           # the model conversation behind it is over too
        store.delete_task(tid)
        store.audit('task', tid, 'chat_retention_delete', actor, detail={'cutoff': cut})
        gone.append(tid)
    if gone: logger.info(f'chat retention: removed {len(gone)} archived chat(s) older than {cut}')
    return {'removed': gone, 'cutoff': cut, 'keep_days': keep_days(store)}


def tick(store, now: datetime = None, wait: bool = False) -> dict | None:
    """Once a day, on the app's own clock - at start-up and on the sync timer, never from a history read."""
    now = now or datetime.now()
    if str(store.get_setting(RAN_KEY) or '')[:10] == now.strftime('%Y-%m-%d'): return None
    out = cleanup(store, now)
    # ...and the brain-route log past its month (brainroute.KEEP_DAYS): which AI ran what is worth a month, not for ever
    from . import brainroute
    try: out['routes_trimmed'] = brainroute.trim(store, now)
    except Exception as e: logger.debug(f'retention: route log not trimmed - {e}')
    store.set_setting(RAN_KEY, now.strftime('%Y-%m-%d %H:%M:%S'), 'retention')
    # ...and both homes' disk (disk_cleanup, below): a walk of many gigabytes, so off the start-up's path unless the caller waits for it
    if wait: _disk_tick(store, now)
    else: threading.Thread(target=_disk_tick, args=(store, now), daemon=True, name='disk-retention').start()
    return out


# ── DISK (the owner, 2026-12-11: "We can't have just never ending size of the data.."): the same daily clock keeps both homes - his
# (config.home(), ~/.taskuary) and the walled agents' (sandbox.agent_home(), ~/.taskuary-agent) - from growing for ever. Plain code, never a
# model. It surveys every top-level folder, then removes only what can be rebuilt or is a finished task's working leftovers, oldest first:
#   cache      - the home's cache/ (attachment text, tool versions): rebuilt on the next read, gone once idle CACHE_IDLE_DAYS; and a task's
#                replay video (scratch/replays), after its day
#   browser    - a browser profile's caches (Cache, Code Cache, GPUCache, Service Worker's CacheStorage...): never its Cookies, Login Data or
#                Local Storage, where his sign-ins live; gone once idle CACHE_IDLE_DAYS
#   task       - a CLOSED task's scratch/work folder and its agents' session logs (the agent home's claude/projects and codex/sessions, an AI
#                card's harness/card-N/sessions), once it has been closed `disk_keep_days`. The chat's own record of those sessions is kept
#                in artifacts/ (sessionrecord.save) and never goes; a CLI asked to resume one that went starts afresh (agents._GONE)
# Over the cap (`disk_cap_gb`) the same kinds go by age, younger than their window too, until under it; past that it says what is big and
# stays. NEVER: the database and its backups, config.toml, wall.key, any sign-in file, SOUL/JOB/memory, attachments (mail he received),
# artifacts and outputs (files an agent handed him - locked rule 10), and anything of a task that is open, waiting or has a live session.
import json, os, shutil, threading
from pathlib import Path

KEEP_DAYS_KEY, KEEP_DAYS_DEFAULT = 'disk_keep_days', 60
CAP_KEY, CAP_DEFAULT_GB = 'disk_cap_gb', 20
SURVEY_KEY = 'disk_survey'                  # the last survey and what the cleanup removed - the Settings line reads it (storage_line)
CACHE_IDLE_DAYS = 7
GB = 1024 ** 3
BROWSER_CACHES = frozenset({'Cache', 'Code Cache', 'GPUCache', 'CacheStorage', 'ScriptCache', 'GrShaderCache', 'ShaderCache',
                            'DawnCache', 'DawnGraphiteCache', 'DawnWebGPUCache', 'component_crx_cache'})
# ...never removed whatever path leads to them: a name anywhere in a candidate's path, or a file's own name inside one that goes
KEPT_PARTS = frozenset({'attachments', 'artifacts', 'outputs', 'output-turns', 'backups', 'memory', 'Local Storage', 'Session Storage',
                        'IndexedDB', 'Cookies', 'Login Data', 'Network'})
KEPT_NAMES = frozenset({'taskuary.db', 'taskuary.db-wal', 'taskuary.db-shm', 'config.toml', 'wall.key', '.credentials.json', 'auth.json',
                        'SOUL.md', 'JOB.md', 'LEARNED.md', 'MEMORY.md', 'Cookies', 'Cookies-journal', 'Login Data', 'Login Data-journal',
                        'Web Data', 'Preferences', 'Local State'})
_DISK = threading.Lock()


def _num(store, key, default, lo):
    try: return max(lo, int(float(store.get_setting(key) or default)))
    except (TypeError, ValueError): return default
def disk_keep_days(store) -> int: return _num(store, KEEP_DAYS_KEY, KEEP_DAYS_DEFAULT, 1)
def cap_bytes(store) -> int: return _num(store, CAP_KEY, CAP_DEFAULT_GB, 0) * GB         # 0 = no cap


def homes() -> dict:
    from . import config, sandbox
    return {'home': config.home(), 'agent': sandbox.agent_home()}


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


def survey() -> dict:
    "Bytes per top-level folder of each home, biggest first, and each home's total."
    out = {}
    for name, h in homes().items():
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


def _ts(s) -> float:
    try: return datetime.strptime(str(s)[:19], '%Y-%m-%d %H:%M:%S').timestamp()
    except (TypeError, ValueError): return 0.0


def _live_tids() -> set:
    "Tasks with a live agent session or a run of theirs still going - never touched, whatever their status."
    got = set()
    try:
        from . import peers
        got |= {int(t.task_id) for t in peers.working() if getattr(t, 'task_id', None)}
    except Exception as e: logger.debug(f'disk retention: live sessions not read - {e}')
    try:
        from . import serve
        got |= {int(m['tid']) for m in serve._all() if m.get('tid') and serve.state(m['run'])['running']}
    except Exception as e: logger.debug(f'disk retention: runs not read - {e}')
    return got


def _session_index(h: Path) -> dict:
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


def candidates(store, now: datetime) -> list:
    """Everything this cleanup MAY remove, oldest first: {path, base, kind, at (epoch), bytes, tid, due}. `due` is the plain rule's: a cache
    idle CACHE_IDLE_DAYS, a task closed disk_keep_days. The rest are only for the cap."""
    from . import outputs, sharing
    from .readgate import _slug
    h, out, t = homes(), [], now.timestamp()
    idle, keep = t - CACHE_IDLE_DAYS * 86400, t - disk_keep_days(store) * 86400
    def add(p, base, kind, due_at, tid=None, at=None):
        if not os.path.lexists(p) or _kept(Path(p), base): return
        b, m = _size(Path(p))
        at = m if at is None else at
        out.append({'path': Path(p), 'base': base, 'kind': kind, 'at': at, 'bytes': b, 'tid': tid, 'due': at < due_at})
    cache = h['home'] / 'cache'
    for f in (cache.iterdir() if cache.is_dir() else ()): add(f, h['home'], 'cache', idle)
    replays = h['home'] / 'scratch' / 'replays'
    for f in (replays.iterdir() if replays.is_dir() else ()):
        if sharing.replay_old(f, t): add(f, h['home'], 'cache', t)          # ...a younger one may still be being made: never the cap's either
    for base, root in ((h['home'], h['home'] / 'browser-profiles'), (h['agent'], h['agent'] / 'agent-browser')):
        for r, dirs, _ in os.walk(root, onerror=lambda e: None):
            for d in [d for d in dirs if d in BROWSER_CACHES]:
                dirs.remove(d); add(Path(r) / d, base, 'browser', idle)
            dirs[:] = [d for d in dirs if d not in KEPT_PARTS]
    live, idx = _live_tids(), None
    for row in store._rows("SELECT TaskId, IFNULL(ClosedAt, UpdatedAt) Closed FROM task WHERE Status IN ('done','dropped')", ()):
        tid, closed = int(row['TaskId']), _ts(row['Closed'])
        if tid in live or not closed: continue
        work = h['home'] / 'scratch' / 'work' / outputs.task_ref(tid)
        add(work, h['home'], 'task', keep, tid, closed)
        add(h['agent'] / 'claude' / 'projects' / _slug(str(work)), h['agent'], 'task', keep, tid, closed)
        ids = {r['ExtId'] for r in store._rows('SELECT DISTINCT ExtId FROM transcript WHERE TaskId=?', (tid,)) if r['ExtId']}
        ids |= {r['NativeId'] for r in store._rows('SELECT NativeId FROM session_resume WHERE TaskId=?', (tid,)) if r['NativeId']}
        if ids and idx is None: idx = _session_index(h)
        for i in ids:
            for p in (idx or {}).get(str(i), ()): add(p, h['agent'] if p.is_relative_to(h['agent']) else h['home'], 'task', keep, tid, closed)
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


def disk_cleanup(store, now: datetime = None, actor: str = 'retention') -> dict:
    "The survey, the due deletions, then the cap's - each logged with its bytes and kept in the audit - and the survey stored for Settings."
    now = now or datetime.now()
    before = survey()
    total = sum(v['total'] for v in before.values())
    cands, cap = candidates(store, now), cap_bytes(store)
    removed, by_kind, skipped = [], {}, 0
    def go(c, why):
        nonlocal total, skipped
        freed, sk = _remove(c)
        skipped += sk; total -= freed
        if not freed and sk: return
        rel = f"{'agent home' if c['base'] == homes()['agent'] else 'home'}/{c['path'].relative_to(c['base']).as_posix()}"
        removed.append(rel); by_kind[c['kind']] = by_kind.get(c['kind'], 0) + freed
        logger.info(f"disk retention: removed {rel} ({freed} bytes, {c['kind']}, {why}){f' - {sk} file(s) skipped' if sk else ''}")
        store.audit('disk', c['tid'] or 0, 'disk_retention_delete', actor, actor_type='system',
                    detail={'path': rel, 'kind': c['kind'], 'bytes': freed, 'why': why, 'skipped': sk})
    for c in [c for c in cands if c['due']]: go(c, 'due')
    for c in [c for c in cands if not c['due']]:
        if not cap or total <= cap: break
        go(c, 'over the cap')
    after = survey() if removed else before
    total = sum(v['total'] for v in after.values())
    big = sorted(((f"{'agent home' if n == 'agent' else 'home'}/{k}", b) for n, v in after.items() for k, b in v['folders'].items()),
                 key=lambda kv: -kv[1])[:3]
    out = {'at': now.strftime('%Y-%m-%d %H:%M:%S'), 'total': total, 'homes': after, 'removed_bytes': sum(by_kind.values()),
           'removed': len(removed), 'by_kind': by_kind, 'skipped': skipped, 'keep_days': disk_keep_days(store), 'cap': cap,
           'over': bool(cap and total > cap), 'big': big}
    store.set_setting(SURVEY_KEY, json.dumps(out), actor)
    if out['over']: logger.warning(f'disk retention: still {total} bytes after cleanup, over the cap of {cap} - biggest {big}')
    return out


def _human(n) -> str:
    n = float(n or 0)
    for u in ('bytes', 'KB', 'MB', 'GB'):
        if n < 1024 or u == 'GB': return f'{n:.0f} {u}' if u in ('bytes', 'KB') else f'{n:.1f} {u}'
        n /= 1024


def storage_line(store) -> dict:
    "The one sentence Settings shows: the homes' size, what the last cleanup removed and when, and the keep-days and the cap it ran with."
    try: s = json.loads(store.get_setting(SURVEY_KEY) or '{}')
    except ValueError: s = {}
    keep, cap = disk_keep_days(store), cap_bytes(store)
    rule = f"Closed tasks' working files go after {keep} days; the cap is {_human(cap) if cap else 'off'}."
    if not s: return {'line': f'Not measured yet - the daily cleanup measures it. {rule}', 'survey': None}
    gone = (f"the last cleanup ({s['at'][:16]}) removed {_human(s['removed_bytes'])}" if s.get('removed_bytes')
            else f"the last cleanup ({s['at'][:16]}) had nothing to remove")
    line = f"Taskuary uses {_human(s['total'])} on this computer; {gone}. {rule}"
    if s.get('over'):
        line += (f" Still over the cap: nothing more can go without losing your data - biggest "
                 f"{', '.join(f'{k} {_human(b)}' for k, b in s.get('big') or [])}.")
    return {'line': line, 'survey': s}


def _disk_tick(store, now):
    if not _DISK.acquire(blocking=False): return
    try: disk_cleanup(store, now)
    except Exception as e: logger.warning(f'disk retention skipped: {e}')
    finally: _DISK.release()
