"""THE FACTORY (the owner, 2027-01-01: "we build something for you before you even know you want it", "make the full loop now work"). Once a night the
daily look (lookout.tick) reads what he is driving (memory.goals) and designs the most ambitious job for one goal with the team that makes and checks
it. This starts that team by itself: an ordinary task led by an ordinary agent, every rule of a task holding, so what sends, pays, merges or publishes
waits for his press. One team at a time, and none while OPEN of its results wait for him to read. What cannot start now is kept and started when it can."""
import json, threading
from loguru import logger

STARTS, SHIPS, OPEN, BY = 'factory_starts', 'factory_publish', 3, 'factory'
NOW, _LOCK = {}, threading.Lock()            # the run he pressed, as the page reads it: {goal, state: looking|started|waits|none, said, taskId}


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


def start_next(store, only: int = None) -> dict:
    "The oldest job that waits (or `only`, the one he pressed for), handed to its team: {taskId, ref}, or {} where none starts now."
    from . import assistant
    with _LOCK:
        x = next(((i, a) for i, a in queued(store) if only in (None, i['IdeaId'])), None)
        if not x or held(store): return {}
        i, a = x
        out = assistant._make_task(store, i, a | {'by': BY}, True, BY)
        store.set_idea_status(i['IdeaId'], 'done', BY)
        store.audit('idea', i['IdeaId'], 'factory_started', BY, 'agent', out)
    logger.info(f"factory: {out['ref']} started - {i['Text']}")
    return out


def tick(store) -> dict:
    "The clock's turn: a job that waits is started as soon as one may be."
    return start_next(store) if on(store) else {}


def run(store, key: str) -> dict:
    "His press on a goal: design a job for it and start its team, now. Answers at once; NOW says what came of it."
    from . import lookout, memory
    g = next((r for r in memory.goals(store) if r['key'] == key), None)
    if not g: raise LookupError('that goal is not there any more')
    if NOW.get('state') == 'looking': raise ValueError('it is already working out a job - this takes a few minutes')
    if (llm := lookout.brain(store)) is None: raise ValueError('no AI is connected to do it')
    NOW.clear(); NOW.update(goal=key, state='looking', said='Reading your work and designing the job. This takes a few minutes.')
    def go():
        try:
            out = lookout.tick(store, llm, force=True, wait=True, goal=g['Subject'])
            if not out['raised']: NOW.update(state='none', said=_why(store, out)); return
            title = store.get_idea(out['raised'][0])['Text']
            if (t := start_next(store, out['raised'][0])): NOW.update(state='started', said=title, **t)
            else: NOW.update(state='waits', said=f'{title}. It starts by itself when it can: {held(store)}.')
        except Exception as e:
            logger.opt(exception=True).warning(f'factory: the run he pressed broke - {e}'); NOW.update(state='none', said=f'It stopped: {e}')
    threading.Thread(target=go, daemon=True, name='factory-run').start()
    return dict(NOW)


def _why(store, out) -> str:
    if not out.get('ran'): return 'It could not run just now. Press again in a minute.'
    h = json.loads(store.get_setting('lookout_held') or '[]') if out.get('held') else []
    return 'It found no job it could back up with what it read.' + (f" It dropped \"{h[0]['title']}\": {h[0]['why']}." if h else '') + ' Press again to have it look further.'


def state(store) -> dict:
    return {'on': on(store), 'now': dict(NOW), 'held': held(store), 'queued': [i['Text'] for i, _ in queued(store)]}
