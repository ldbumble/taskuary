"""RUN WITHOUT ASKING, ONE TASK (the owner, 2026-12-20: "on the new tab where you start a task it should have yolo mode but yes sending things,
paying money need approval. so this is only for that task"). His standing yes for every card that task raises, pressed for him the moment it
stands on his screen - by his own press's road (verdicts.decide, shellgate.approve_steps), so it runs exactly as shown, once, and says what came
of it where it stands. What speaks for him to other people or moves his money still waits for his press, and so does any card this cannot read
the act of (fail closed): one that is not an act (a question, a sign-in, a page step), an outside tool, a mail or a chat reply. Locked rule 9."""
import json, threading, time
from loguru import logger

ASKS = frozenset({'post', 'pay', 'spend', 'outside_tool_send'})                 # presspolicy kinds that still wait: it speaks, pays or spends
ACTS = frozenset({'shell_act', 'run_tool', 'land', 'open_pr', 'merge_pr', 'close_issue'})
SPEAKS = frozenset({'Messaging', 'Email', 'Social', 'Markets & finance'})       # connection groups whose writes reach people or money
_BUSY, _AGAIN, _LOCK = set(), set(), threading.Lock()


def on(store, tid) -> bool:
    try: return bool((store._one('SELECT Yolo FROM task WHERE TaskId=?', (int(tid),)) or {'Yolo': 0})['Yolo'])
    except Exception: return False


def turn(store, tid: int, yes: bool, actor: str = 'owner') -> bool:
    "His switch on task `tid`: on, the card that waits now is pressed for him too. -> it as it now stands."
    with store.lock:
        store.cx.execute('UPDATE task SET Yolo=? WHERE TaskId=?', (1 if yes else 0, int(tid))); store.cx.commit()
    store.audit('task', int(tid), 'yolo_on' if yes else 'yolo_off', actor)
    store._poke('task-changed', task_id=int(tid))
    if yes: soon(store, tid)
    return bool(yes)


def _shell_kinds(store, tid, p: dict) -> set:
    if p.get('kinds'): return set(p['kinds'])
    from . import shellgate
    try: return {a.get('kind') for a in shellgate.acts(str(p.get('command') or ''), str(p.get('cwd') or ''), shellgate.began(store, tid))} or {'unknown'}
    except Exception: return {'unknown'}


def goes(store, rv: dict) -> bool:
    "May card `rv` be pressed for him on a task that runs without asking? Only an act it can read, that neither speaks for him nor moves money."
    if not rv or rv.get('Kind') != 'action' or rv.get('Status') != 'pending': return False
    try: p = json.loads(rv.get('DraftText') or '{}')
    except ValueError: return False
    a = p.get('action')
    if a not in ACTS: return False
    if a == 'shell_act': return not (_shell_kinds(store, rv.get('TaskId'), p) & ASKS)
    if a != 'run_tool': return True                    # a code host's own acts on the task's repo: a pull request, its merge, its issue closed
    from . import connectorcatalog, proposals, reports, scopes
    t = str(p.get('type') or '').strip().lower()
    if not t or t == 'mcp' or t in proposals.POSTS: return False
    if scopes.kind_of(t, p) in ASKS: return False
    return (connectorcatalog.by_type(reports.card_of(t)) or {}).get('group') not in SPEAKS


def soon(store, tid) -> None:
    "Press the card that waits on task `tid`, off this thread - the write that raised it finishes first. Nothing when the task asks as usual."
    if not on(store, tid): return
    with _LOCK:
        if int(tid) in _BUSY: return _AGAIN.add(int(tid))     # ...raised while one is being pressed: looked at again once that press is done
        _BUSY.add(int(tid))
    threading.Thread(target=_press, args=(store, int(tid)), daemon=True, name=f'yolo-{tid}').start()


def _press(store, tid: int) -> None:
    from . import cardrow, chatlog, shellgate, verdicts
    try:
        time.sleep(0.2)
        for _ in range(50):                            # ...each card pressed brings the next one kept behind it to his screen
            if not on(store, tid) or not (w := cardrow.waiting(store, tid)): return
            body = json.loads(w.get('Body') or '{}')
            rids = [int(r) for r in body.get('rids') or [w['Key'][2:]] if str(r).isdigit()]
            rvs = [store.get_review(r) for r in rids]
            if not rvs or not all(goes(store, rv) for rv in rvs): return
            store.audit('task', tid, 'yolo_pressed', 'taskuary', 'system', {'reviews': rids})
            with chatlog.filing(store, tid):
                if any(json.loads(rv.get('DraftText') or '{}').get('action') == 'shell_act' for rv in rvs):
                    shellgate.approve_steps(store, rids, verdicts.decide, 'owner', 'approve')
                else: verdicts.decide(store, rvs[0], 'approve', None, None, 'owner')
            if (x := cardrow.waiting(store, tid)) and x['Id'] == w['Id']: return     # ...a press that left it waiting (busy, refused): his
    except Exception as e: logger.warning(f'yolo: task {tid} - the card was left for his press - {e}')
    finally:
        with _LOCK: _BUSY.discard(tid); again = tid in _AGAIN; _AGAIN.discard(tid)
        if again: soon(store, tid)
