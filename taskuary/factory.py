"""THE FACTORY (the owner, 2027-01-01: "we build something for you before you even know you want it", "make the full loop now work"). Once a night the
daily look (lookout.tick) reads what he is driving (memory.goals) and designs the most ambitious job for one goal with the team that makes and checks
it. All of it on the clock, nothing to press (the owner, the same day: "i want it to be in the background"). This starts that team by itself: an ordinary task led by an ordinary agent, every rule of a task holding, so what sends, pays, merges or publishes
waits for his press. One team at a time, and none while OPEN of its results wait for him to read. What cannot start now is kept and started when it can."""
import json, threading
from loguru import logger

STARTS, SHIPS, OPEN, BY = 'factory_starts', 'factory_publish', 3, 'factory'
_LOCK = threading.Lock()


def on(store) -> bool: return str(store.get_setting(STARTS) or '1') == '1'


def ships(store, tid) -> bool:
    "May task `tid`'s team merge and publish with no press of his? Only one the factory started, and only where he switched that on."
    return str(store.get_setting(SHIPS) or '0') == '1' and any(a.get('by') == BY and a.get('tid') == tid for _, a in jobs(store, 'done'))


def jobs(store, *status) -> list:
    "Every job raised for a goal in one of `status`, oldest first, as [(idea row, its action)]."
    from . import lookout
    rows = ((i, json.loads(i.get('ActionJson') or '{}') or {}) for i in store._rows('SELECT * FROM idea WHERE Key LIKE ? ORDER BY IdeaId', (lookout.KEY + '%',)) if i['Status'] in status)
    return [(i, a) for i, a in rows if a.get('job')]


def queued(store) -> list: return jobs(store, 'open')


def held(store) -> str:
    "'' when a team may start now, else why not, in words."
    from .store import task_ref
    from .taskstate import working
    ts = [t for _, a in jobs(store, 'done') if a.get('by') == BY and (t := store.get_task(a.get('tid') or 0)) and t['Status'] not in ('done', 'dropped')]
    if (w := next((t for t in ts if working(store, t['TaskId'])), None)): return f"its team is still working on {task_ref(w['TaskId'])}"
    return f'{len(ts)} of its results wait for you to read' if len(ts) >= OPEN else ''


def tick(store) -> dict:
    "The clock's turn: the oldest job that waits is handed to its team as soon as one may start - {taskId, ref}, or {}."
    from . import assistant
    with _LOCK:
        if not on(store) or not (js := queued(store)) or held(store): return {}
        i, a = js[0]
        out = assistant._make_task(store, i, a | {'by': BY}, True, BY)
        store.set_idea_status(i['IdeaId'], 'done', BY)
        store.audit('idea', i['IdeaId'], 'factory_started', BY, 'agent', out)
    logger.info(f"factory: {out['ref']} started - {i['Text']}")
    return out
