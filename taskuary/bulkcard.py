"""ONE CARD FOR A BULK JOB (the owner, 2026-11-16: "We will have to build never-ending action cards to fit all different scenarios. For a job
that is a bulk process you should be able to review a few of them and then send them all out ... On the action card we need a bulk and a
single version. On the bulk version, the send should show a progress bar in the action card since it can take a long time.").

Any act an agent raises - an email, a GitHub issue closed, an API call, a SQL row, a post - it may raise as MANY at once: one tool call
carrying `items` (agenttools.call). Each item is the ordinary card it would have been, filed by the same door, and the rows share a `Batch`:
the line of cards (cardqueue) holds them as ONE card, the chat draws them as one (the bulk form: the list, tick boxes, any one opened in its
single form), and one press runs them all here - each row by the very road its own press takes (verdicts.decide), in the background, its
progress kept and drawn as a bar in the card, cancel stopping the rest. The agent is told ONCE, at the end: how many went, which failed and
why, and how many he left out."""
import json, threading, time, uuid
from loguru import logger

KEY = 'batch:'                 # setting: batch:<key> -> the run's state
YES = 'approve'
LEFT = 'left out by you'      # a row he unticked: closed, never done
CHANGED = 'it was changed after your press - nothing was done; it waits on the card as it reads now'
_CLAIM = threading.Lock()      # a press claims the card's run (run)
BOOT = uuid.uuid4().hex        # this process: a run marked by another was cut short by a restart (state)


def new_key() -> str: return uuid.uuid4().hex[:12]


def rows(store, key: str) -> list:
    return store._rows("SELECT * FROM review WHERE Batch=? ORDER BY ReviewId", (str(key),))


def state(store, key: str) -> dict:
    "The run as it stands: {key, tid, total, done, failed, left, state: idle|running|cancelling|stopped|finished, rows: {rid: 'ok'|'left'|error}}."
    try: got = json.loads(store.get_setting(f'{KEY}{key}') or '{}') or {}
    except (TypeError, ValueError): got = {}
    # ...A RUN CUT SHORT BY A RESTART (its thread went with the old process) is stopped, the rest waiting for his press - never "running" for good
    # ...(one with no mark at all was written before runs carried one: by another process too)
    if got.get('state') in ('running', 'cancelling') and got.get('boot') != BOOT: got['state'] = 'stopped'
    return got or {'key': key, 'state': 'idle', 'rows': {}}


def running(store, key) -> bool: return bool(key) and state(store, key).get('state') in ('running', 'cancelling')
def at_work(store, tid) -> bool:
    """A bulk card on task `tid` whose run is under way (2026-11-17): its rows read pending until each is done, so the task read "agent waiting
    on you" over the very press doing them - the task's state reads it at work, as any act in flight (taskstate.TaskState.key). Until the run
    ends, its last row done too: what it does after its rows (the set's one wait, run) is the run at work, never "agent done" first."""
    keys = store._rows("SELECT DISTINCT Batch FROM review WHERE TaskId=? AND Batch IS NOT NULL", (int(tid),))
    return any(running(store, r['Batch']) for r in keys)


def _save(store, st: dict) -> None:
    store.set_setting(f"{KEY}{st['key']}", json.dumps(st), 'system')
    if st.get('tid'): store._poke('task-changed', task_id=st['tid'])


def pressed(r: dict) -> list:
    "What a press on this row does - the act, its words, where they go and what rides with them: what his press covers (run)."
    from . import verdicts
    return [r.get('Kind'), r.get('TaskId'), r.get('MessageId'), r.get('DraftText'), verdicts.content_envelope(r)]


def _went(out: dict) -> str:
    "'' when the row's press went through, else why not - in the words its own card would have said."
    if not out.get('ok'): return str(out.get('send_error') or out.get('why') or out.get('error') or 'it did not go')[:300]
    if out.get('act_failed') or out.get('delivery') in ('failed', 'unknown'): return str(out.get('send_error') or out.get('act_failed') or 'it did not go')[:300]
    return ''


def unlike_drawn(store, r: dict, drawn: dict) -> bool:
    """Is row `r` not the one his card drew (`drawn`: {card: what a single card's press sends as `shown`, text: its words as drawn})? The same
    rule a single card's press is held to (proposals.unlike_shown), and a letter's words too - a bulk press carries no words of its own."""
    from . import proposals
    if not isinstance(drawn, dict): return False
    if proposals.unlike_shown(r, drawn.get('card'), 'approve', store): return True
    return r.get('Kind') != 'action' and 'text' in drawn and str(r.get('DraftText') or '') != str(drawn['text'] or '')


def run(store, key: str, skip=(), actor: str = 'owner', wait: bool = False, drawn: dict = None) -> dict:
    """His one press: every waiting row of bulk card `key` done by its own road, in order, in the background (`wait`: here, for a test);
    the rows in `skip` closed as left out. `drawn`: {row id: what his card drew of it} - a row unlike it waits as changed (red team round 7:
    a row rewritten by `replaces` after it was drawn went at his press). -> the run's state as it starts."""
    from . import proposals, verdicts
    # ...ONE RUN AT A TIME, however many presses (a double click, the phone and the desk): checked and marked at work as one step - two runs each
    # found the other's row in hand, counted it failed, and its agent heard the run twice, half of it "failed"
    with _CLAIM:
        every = rows(store, key); todo = [r for r in every if r['Status'] == 'pending']
        # ...one his line set aside (in the line's own write, proposals.pass_cards) says so, as its own press would
        if not todo and (past := next((r for r in every if proposals.passed(r)), None)): raise ValueError(proposals.passed_why(store, past))
        if not todo: raise ValueError('nothing on this card waits any more')
        if running(store, key): return state(store, key)
        tid, skip = todo[0]['TaskId'], {int(x) for x in skip or ()}
        # ...A CARD THE CHAT MOVED PAST PRESSES NOTHING (verdicts._decide's rule): asked here, before the run is marked at work - a bulk card at
        # work is never written past (proposals._older), so each row's own refusal would read it as still standing
        if tid and (past := [r for r in todo if r['ReviewId'] in proposals.written_past(store, tid)]): raise ValueError(proposals.passed_why(store, past[0]))
        # ...HIS PRESS IS FOR THE ROWS AS THEY READ AT THE PRESS (locked rule 2, round 5): each was read again at its own turn, so its agent
        # could rewrite who a row not yet sent goes to, or what it says, after the press. A row that differs then is not done
        shown = {r['ReviewId']: pressed(r) for r in todo}
        # ...and HIS PRESS IS FOR THE ROWS AS HIS CARD DREW THEM (red team round 7): one changed between the draw and the press is not his
        stale = {r['ReviewId'] for r in todo if unlike_drawn(store, r, (drawn or {}).get(str(r['ReviewId'])))}
        st = {**state(store, key), 'key': key, 'tid': tid, 'total': len(todo), 'done': 0, 'failed': 0, 'left': 0, 'state': 'running', 'rows': {}, 'at': time.time(), 'boot': BOOT}
        _save(store, st)
    # ...whether a call of its agent waits at this card, read as the run begins: by its end the rows are settled and that call may be gone on
    from . import presswait
    held = any(presswait.holding(r['ReviewId'], (store, r['TaskId'])) for r in todo if r.get('TaskId'))
    def go():
        tok, sent = verdicts.QUIET.set(True), []
        try:
            for r in todo:
                if state(store, key).get('state') == 'cancelling': break
                rid = r['ReviewId']
                try:
                    if rid in skip:
                        store.decide_review(rid, 'closed_unsent' if r['Kind'] != 'action' else 'rejected', r.get('DraftText'), actor, LEFT)
                        st['rows'][str(rid)], st['left'] = 'left', st['left'] + 1
                    else:
                        now = store.get_review(rid) or r         # ...as it stands (its delivery state too), and only if it is what he pressed
                        out = {} if rid in stale or pressed(now) != shown[rid] else verdicts.decide(store, now, YES, actor=actor)
                        why = _went(out) if out else CHANGED
                        if not why and now.get('Kind') != 'action': sent.append(now)
                        st['rows'][str(rid)] = why or 'ok'
                        st['done' if not why else 'failed'] += 1
                except Exception as e:
                    logger.warning(f'batch {key}: rv{rid} - {e}')
                    st['rows'][str(rid)], st['failed'] = str(e)[:300] or 'it did not go', st['failed'] + 1
                st['state'] = 'cancelling' if state(store, key).get('state') == 'cancelling' else 'running'
                _save(store, st)
        finally:
            verdicts.QUIET.reset(tok)
            # ...ONE WAIT FOR THE SET, judged once off its words (walk 28, K1: a watch per row, 8 judgements, and the header, the rail and the
            # store each named a different one of the 8): whoever of them answers, the task hears it. Judged HERE, while the run still reads at
            # work (walk 32: the header read "agent done", then "waiting for their input" 4 s later, when a judge in the background armed it)
            if sent:
                from . import asks, outbound
                to = lambda r: (lambda x: [x] if isinstance(x, str) else list(x or []))(outbound.review_envelope(store, store.get_review(r['ReviewId']) or r).get('to'))
                try: asks.watch_reply(store, sent[0], sent[0].get('DraftText'), to=[a for r in sent for a in to(r)], bg=False)
                except Exception as e: logger.warning(f'batch {key}: the reply watch did not start - {e}')
            st['state'] = 'stopped' if state(store, key).get('state') == 'cancelling' else 'finished'
            _save(store, st)
            try: told(store, key, st, actor, held)
            except Exception as e: logger.warning(f'batch {key}: its agent was not told - {e}')
    if wait: go()
    else: threading.Thread(target=go, daemon=True, name=f'batch-{key}').start()
    return st


def cancel(store, key: str) -> dict:
    "Stop the rest: the row at work finishes, nothing after it starts; what was not run still waits on the card."
    st = state(store, key)
    if st.get('state') == 'running': st['state'] = 'cancelling'; _save(store, st)
    return st


def summary(store, key: str, st: dict) -> str:
    """The run in words for its agent: what went, what failed and why, what he left out, what a cancel left waiting - each row that did not go
    in its own card's sentence (card.view_set: the words the bulk card draws beside it)."""
    from . import card
    vs = {str(k): v for k, v in card.view_set(store, rows(store, key))['rows'].items()}
    bad = [(rid, why) for rid, why in st.get('rows', {}).items() if why not in ('ok', 'left')]
    # ...a send that did not go still waits on the card for his press, as a single card's does (card.press_failed); an act that failed is off it
    again = [rid for rid, _ in bad if vs.get(rid, {}).get('state') == 'pending']
    rest = [rid for rid, v in vs.items() if v['state'] == 'pending' and rid not in st.get('rows', {})]
    return (f"The owner pressed the bulk card ({st.get('total', 0)} items): {st.get('done', 0)} done, {st.get('failed', 0)} failed, {st.get('left', 0)} left out by them"
            + (f", {len(rest)} not run - they stopped it" if st.get('state') == 'stopped' and rest else '') + '.'
            + (' Failed: ' + ' '.join(_said(vs.get(rid), why) for rid, why in bad[:20]) + ('…' if len(bad) > 20 else '') if bad else '')
            + (f' Did not go and still on the card for their press: {len(again)}.' if again else ''))


def _said(v: dict | None, why: str) -> str:
    "A row that did not go: its card's sentence - and why, where the card still waits with no error of its own (a row changed after his press)."
    if not v: return f'an item no longer on it: {why}.'
    return v['words'] if v['error'] or v['state'] != 'pending' else f"{v['words'].rstrip('.')} - {why}."


HIS_NO, AGAIN, WAITS = 'his no stands - call again with this item only if he asks', 'fix what it says and call again with this item', 'it waits on its card for his press'
def answer(store, rids) -> dict | None:
    """ONE CALL OF MANY, ONE ANSWER (the owner, 2026-12-09: "For approval to delete something it asks 20 times"): what the call that raised the
    cards `rids` in one go is answered once they are settled - how many went, and under `results` each item in the order given, named (its
    command, whom it goes to, what it does) with what came of it as its own card's record has it (card.view): done, or not done with why
    and the way on. None for a call that raised one card."""
    from . import card, cardqueue
    from .proposals import cut
    rs = [r for r in map(store.get_review, sorted(x for x in rids if isinstance(x, int) and not isinstance(x, bool))) if r]
    if len(rs) < 2 or not any(r.get('Batch') for r in rs): return None
    def name(r):
        p = cardqueue._p(r) if r.get('Kind') == 'action' else {}
        return f"`{str(p['command'])[:200]}`" if p.get('action') == 'shell_act' and p.get('command') else cardqueue.what(store, {'rids': [r['ReviewId']], 'rows': [{**r, 'Batch': None}]}, True)
    res, bad = [], []
    for r in rs:
        v = card.view(store, r); said = cut(f"{name(r)}: {v['words']}", 400)
        if v['state'] == 'done' and v['verb'] != 'no': res.append({'done': said}); continue
        bad.append(name(r)); res.append({'not_done': said, 'next': WAITS if v['state'] in ('pending', 'pressed') else HIS_NO if v['state'] == 'done' else AGAIN})
    n, k = len(rs), len(rs) - len(bad)
    return {**({'done': f'{k} of {n} done'} if k else {}),
            **({'not_done': cut(f"{len(bad)} of {n} not done: {'; '.join(bad)}", 400), 'next': 'each one\'s own result says why, and its way on'} if bad else {}),
            'review': rs[0]['ReviewId'], 'results': res}


def told(store, key: str, st: dict, actor: str = 'owner', held: bool = False) -> str:
    "Its agent hears the whole run once, by the one road (general.to_agent) - and nothing is said of it again with his next line. `held`: a call waited at it as the run began."
    from . import general
    def heard(how):
        for rid in st.get('rows', {}): store.audit('review', int(rid), general.TOLD, actor, 'system', {'task': st['tid'], 'how': how, 'batch': key})
    # ...an event on the task (general.to_agent -> events.note), with each card's own state beside it (events.card)
    if not st.get('tid'): return ''
    # ...a run a call of its agent waits on is that call's answer, its rows' events (agenttools.held): said, never a wake; one whose call is
    # gone wakes it once with the whole run (verdicts.told's rule); a list no call of an agent raised wakes nobody
    from . import cardqueue, events, presswait
    rs = rows(store, key)
    if held or any(presswait.holding(r['ReviewId'], (store, r['TaskId'])) for r in rs if r.get('TaskId')): return ''
    if not any(cardqueue.own(r) for r in rs): events.note(store, int(st['tid']), summary(store, key, st)); return ''
    return general.to_agent(store, st['tid'], summary(store, key, st), actor, heard=heard, start=True, pressed=True)
