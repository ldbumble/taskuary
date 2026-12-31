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
# Over the cap (`disk_cap_gb`) the caches go by age, younger than their window too, until under it - never a task's files, which keep their
# days; past that it says what is big and stays. NEVER: the database and its backups, config.toml, wall.key, any sign-in file, SOUL/JOB/memory, attachments (mail he received),
# artifacts and outputs (files an agent handed him - locked rule 10), and anything of a task that is open, waiting or has a live session.
import json, os, subprocess, sys, threading

KEEP_DAYS_KEY, KEEP_DAYS_DEFAULT = 'disk_keep_days', 60
CAP_KEY, CAP_DEFAULT_GB = 'disk_cap_gb', 20
SURVEY_KEY = 'disk_survey'                  # the last survey and what the cleanup removed - the Settings line reads it (storage_line)
GB = 1024 ** 3
_DISK = threading.Lock()


def _num(store, key, default, lo):
    try: return max(lo, int(float(store.get_setting(key) or default)))
    except (TypeError, ValueError): return default
def disk_keep_days(store) -> int: return _num(store, KEEP_DAYS_KEY, KEEP_DAYS_DEFAULT, 1)
def cap_bytes(store) -> int: return _num(store, CAP_KEY, CAP_DEFAULT_GB, 0) * GB         # 0 = no cap


def homes() -> dict:
    from . import config, sandbox
    return {'home': config.home(), 'agent': sandbox.agent_home()}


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


def _job(store, now: datetime) -> dict:
    "What the cleanup's process is told, read from the store alone - it looks at the disk, the app never does."
    from . import outputs
    from .readgate import _slug
    h, live, tasks = homes(), _live_tids(), []
    for row in store._rows("SELECT TaskId, IFNULL(ClosedAt, UpdatedAt) Closed FROM task WHERE Status IN ('done','dropped')", ()):
        tid, closed = int(row['TaskId']), _ts(row['Closed'])
        if tid in live or not closed: continue
        work = h['home'] / 'scratch' / 'work' / outputs.task_ref(tid)
        ids = {r['ExtId'] for r in store._rows('SELECT DISTINCT ExtId FROM transcript WHERE TaskId=?', (tid,)) if r['ExtId']}
        ids |= {r['NativeId'] for r in store._rows('SELECT NativeId FROM session_resume WHERE TaskId=?', (tid,)) if r['NativeId']}
        tasks.append({'tid': tid, 'closed': closed, 'work': str(work), 'slug': _slug(str(work)), 'ids': sorted(map(str, ids))})
    return {'home': str(h['home']), 'agent': str(h['agent']), 'now': now.timestamp(), 'keep_days': disk_keep_days(store), 'cap': cap_bytes(store), 'tasks': tasks}


def disk_cleanup(store, now: datetime = None, actor: str = 'retention') -> dict:
    """The survey, the due deletions, then the cap's, by a PROCESS OF ITS OWN (diskclean.py) that takes only what the computer has spare; each removal
    logged and kept in the audit, and the survey stored for Settings. On a thread of the app it held Python while it walked 79 GB: every press waited
    behind it, Next 4 s and a row 26 s (the owner, 2026-12-31: "Why can't it be background process not affecting teh core operations?")."""
    from . import spawn
    now = now or datetime.now()
    kw = {'creationflags': subprocess.IDLE_PRIORITY_CLASS | spawn.CREATE_NO_WINDOW} if os.name == 'nt' else {'preexec_fn': lambda: os.nice(19)}
    r = spawn.run([sys.executable, '-m', 'taskuary.diskclean'], input=json.dumps(_job(store, now)), capture_output=True, text=True, encoding='utf-8', **kw)
    if r.returncode: raise RuntimeError(f'the cleanup stopped: {(r.stderr or "").strip()[-300:]}')
    out = json.loads(r.stdout)
    for c in out.pop('gone'):
        logger.info(f"disk retention: removed {c['path']} ({c['bytes']} bytes, {c['kind']}, {c['why']}){f' - {n} file(s) skipped' if (n := c['skipped']) else ''}")
        store.audit('disk', c.pop('tid') or 0, 'disk_retention_delete', actor, actor_type='system', detail=c)
    out = {'at': now.strftime('%Y-%m-%d %H:%M:%S'), **out, 'keep_days': disk_keep_days(store)}
    store.set_setting(SURVEY_KEY, json.dumps(out), actor)
    if out['over']: logger.warning(f"disk retention: still {out['total']} bytes after cleanup, over the cap of {out['cap']} - biggest {out['big']}")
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
