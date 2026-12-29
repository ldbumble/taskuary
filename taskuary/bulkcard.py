"""ONE CARD FOR A BULK JOB (the owner, 2026-11-16: "We will have to build never-ending action cards to fit all different scenarios. For a job
that is a bulk process you should be able to review a few of them and then send them all out ... On the action card we need a bulk and a
single version. On the bulk version, the send should show a progress bar in the action card since it can take a long time.").

Any act an agent raises - an email, a GitHub issue closed, an API call, a SQL row, a post - it may raise as MANY at once: one tool call
carrying `items` (agenttools.call). Each item is the ordinary card it would have been, filed by the same door, and the rows share a `Batch`:
the line of cards (cardqueue) holds them as ONE card, the chat draws them as one (the bulk form: the list, tick boxes, any one opened in its
single form), and one press runs them all here - each row by the very road its own press takes (verdicts.decide), in the background, its
progress kept and drawn as a bar in the card, cancel stopping the rest. The agent is told ONCE, at the end: how many went, which failed and
why, and how many he left out."""
import contextlib, threading, uuid
from loguru import logger
from . import cardrow, commandrun

YES = 'approve'
OK, OUT = 'ok', 'left'        # what the run did with a row, on the row (review.Went): done, left out by him - else why it did not go
LEFT = 'left out by you'      # a row he unticked: closed, never done
CHANGED = 'it was changed after your press - nothing was done; it waits on the card as it reads now'
_CLAIM = threading.Lock()      # a press claims the card's run (run)


def new_key() -> str: return uuid.uuid4().hex[:12]
def rows(store, key: str) -> list: return cardrow.members(store, key)


def state(store, key: str, rs: list = None) -> dict:
    """The run as it stands: {key, tid, total, done, failed, left, state: idle|running|cancelling|stopped|finished, rows: {rid: 'ok'|'left'|why}}.
    ONE FACT, STORED ONCE: where the run stands is its card's row (cardrow.run), what it did with each item that item's own row (`Went`), and
    every count is counted off those rows - so a second press carries on from them, and a restart loses nothing."""
    rs = rows(store, key) if rs is None else rs
    went = {str(r['ReviewId']): r['Went'] for r in rs if r.get('Went')}
    tid = rs[0]['TaskId'] if rs else None; now = cardrow.run(store, tid, rs[0]['ReviewId']) if tid else {}
    # A command is approved before its exit is known. Keep it in the total until Went lands.
    from . import card
    total = sum(1 for r in rs if r.get('Went') or r['Status'] == 'pending' or card.execution(r) == 'running')
    return {'key': key, 'tid': tid, 'state': now.get('state') or 'idle', 'id': now.get('id'),       # ...`id`: which press's run this is (the page: newest)
            'total': total, 'done': sum(1 for x in went.values() if x == OK),
            'failed': sum(1 for x in went.values() if x not in (OK, OUT)), 'left': sum(1 for x in went.values() if x == OUT), 'rows': went}


def at_work(store, tid) -> bool:
    """A bulk card on task `tid` whose run is under way (2026-11-17): its rows read pending until each is done, so the task read "agent waiting
    on you" over the very press doing them - the task's state reads it at work, as any act in flight (taskstate.TaskState.key). Until the run
    ends, its last row done too: what it does after its rows (the set's one wait, run) is the run at work, never "agent done" first."""
    return bool(cardrow.running(store, tid))


def _push(store, st: dict) -> None:
    "How far the run is, pushed to his page as it moves: the count itself rides the wake-up, so the bar draws with no read."
    if st.get('tid'): store._poke('task-changed', task_id=st['tid'], batch={k: st[k] for k in ('key', 'id', 'state', 'total', 'done', 'failed', 'left')})


def pressed(r: dict) -> list:
    "What a press on this row does - the act, its words, where they go and what rides with them: what his press covers (run)."
    from . import verdicts
    return [r.get('Kind'), r.get('TaskId'), r.get('MessageId'), r.get('AnswersMid'), r.get('DraftText'), verdicts.content_envelope(r)]


def _failure(reason) -> str:
    """Keep an error message from becoming a successful or skipped Went value."""
    text = str(reason)[:300] or 'it did not go'
    return f'Failed: {text}' if text in (OK, OUT) else text


def _went(out: dict) -> str:
    "'' when the row's press went through, else why not - in the words its own card would have said."
    if not out.get('ok'): return _failure(out.get('send_error') or out.get('why') or out.get('error') or 'it did not go')
    if out.get('act_failed') or out.get('delivery') in ('failed', 'unknown'): return _failure(out.get('send_error') or out.get('act_failed') or 'it did not go')
    return ''


def unlike_drawn(store, r: dict, drawn: dict) -> bool:
    """Is row `r` not the one his card drew (`drawn`: {card: what a single card's press sends as `shown`, text: its words as drawn})? The same
    rule a single card's press is held to (proposals.unlike_shown), and a letter's words too - a bulk press carries no words of its own."""
    from . import proposals
    if not isinstance(drawn, dict): return False
    if proposals.unlike_shown(r, drawn.get('card'), 'approve', store): return True
    return r.get('Kind') != 'action' and 'text' in drawn and str(r.get('DraftText') or '') != str(drawn['text'] or '')


class StartFailed(ValueError):
    def __init__(self, run_id):
        super().__init__('It did not start - try again')
        self.run_id = run_id


def run(store, key: str, skip=(), actor: str = 'owner', wait: bool = False, drawn: dict = None, approve_system=False) -> dict:
    """His one press: every waiting row of bulk card `key` done by its own road, in order, in the background (`wait`: here, for a test);
    the rows in `skip` closed as left out. `drawn`: {row id: what his card drew of it} - a row unlike it waits as changed (red team round 7:
    a row rewritten by `replaces` after it was drawn went at his press). A SECOND PRESS CARRIES ON: what went before stays counted, and only
    the rows that still wait are done. -> the run's state as it starts."""
    from . import proposals, verdicts
    # ...ONE RUN AT A TIME, however many presses (a double click, the phone and the desk): checked and marked at work as one step - two runs each
    # found the other's row in hand, counted it failed, and its agent heard the run twice, half of it "failed"
    with _CLAIM:
        rs = rows(store, key); todo = [r for r in rs if r['Status'] == 'pending']
        # Keep the run claimed through the final progress update.
        if rs and rs[0]['TaskId'] and cardrow.run(store, rs[0]['TaskId'], rs[0]['ReviewId']).get('state') in (cardrow.RUNNING, cardrow.CANCELLING):
            return state(store, key, rs)
        # ...one his line set aside (in the line's own write, proposals.pass_cards) says so, as its own press would
        if not todo and (past := next((r for r in rs if proposals.passed(r)), None)): raise ValueError(proposals.passed_why(store, past))
        if not todo: raise ValueError('nothing on this card waits any more')
        tid, first, skip = todo[0]['TaskId'], rs[0]['ReviewId'], {int(x) for x in skip or ()}
        # ...A CARD THE CHAT MOVED PAST PRESSES NOTHING (verdicts._decide's rule): asked here, before the run is marked at work - a bulk card at
        # work is never written past (proposals._older), so each row's own refusal would read it as still standing
        if tid and (gone := proposals.written_past(store, tid)) and (past := [r for r in todo if r['ReviewId'] in gone]): raise ValueError(proposals.passed_why(store, past[0]))
        # ...HIS PRESS IS FOR THE ROWS AS THEY READ AT THE PRESS (locked rule 2, round 5): each was read again at its own turn, so its agent
        # could rewrite who a row not yet sent goes to, or what it says, after the press. A row that differs then is not done
        shown = {r['ReviewId']: pressed(r) for r in todo}
        # ...and HIS PRESS IS FOR THE ROWS AS HIS CARD DREW THEM (red team round 7): one changed between the draw and the press is not his
        stale = {r['ReviewId'] for r in todo if (drawn and str(r['ReviewId']) not in drawn)
                 or unlike_drawn(store, r, (drawn or {}).get(str(r['ReviewId'])))}
        # ...the run is its card's row's from here (cardrow.run_set) - a card not yet in his chat is put there first, as any read would put it
        mine = tid and cardrow.run_set(store, tid, first, cardrow.RUNNING)
        if tid and not mine:
            from . import chatlog
            chatlog.advance(store, tid); mine = cardrow.run_set(store, tid, first, cardrow.RUNNING)
            if not mine: raise ValueError('this card is not on your screen yet - the one before it waits first')
        st = state(store, key, [{**r, 'Went': None} if r['Status'] == 'pending' else r for r in rs]); _push(store, st)
    # ...whether a call of its agent waits at this card, read as the run begins: by its end the rows are settled and that call may be gone on
    from . import presswait
    held = any(presswait.holding(r['ReviewId'], (store, r['TaskId'])) for r in todo if r.get('TaskId'))
    def live():        # ...where this very run stands: '' once it is no longer this process's (a restart cut it)
        now = cardrow.run(store, tid, first)
        return now['state'] if now.get('id') == mine else ''
    selection = {r['ReviewId']: (drawn or {}).get(str(r['ReviewId']), {}).get('card')
                 for r in todo if r['ReviewId'] not in stale | skip} if approve_system else {}
    def go():
        tok = verdicts.QUIET.set(True)
        try:
            for r in todo:
                current = live() if tid else cardrow.RUNNING
                if current != cardrow.RUNNING:
                    if current != cardrow.CANCELLING: return
                    if proposals._action(r) != 'shell_act':
                        st.update(state(store, key))
                        break
                rid = r['ReviewId']
                # Only the row about to be retried loses its previous result. Stop may leave the rest waiting.
                if r.get('Went'):
                    store._exec('UPDATE review SET Went=NULL WHERE ReviewId=?', (rid,))
                try:
                    now = store.get_review(rid) or r
                    # Stop and Skip both close rows, so both need the same snapshot check as approval.
                    if rid in stale or pressed(now) != shown[rid]:
                        why = CHANGED
                    elif current == cardrow.CANCELLING:
                        why = 'Not run - stopped'
                        store.decide_review(rid, 'superseded', None, actor, why)
                    elif rid in skip:
                        store.decide_review(rid, 'closed_unsent' if r['Kind'] != 'action' else 'rejected', r.get('DraftText'), actor, LEFT); why = OUT
                    else:
                        def stopped():
                            return tid and live() != cardrow.RUNNING
                        token = commandrun.CURRENT.set({'review': rid, 'attempt': mine, 'cancelled': stopped, 'store': store})
                        try:
                            from . import systemaccess
                            with systemaccess.choice(selection):
                                out = verdicts.decide(store, now, YES, actor=actor)
                        finally: commandrun.CURRENT.reset(token)
                        result = out.get('result') or {}
                        why = (_went(out) if out else CHANGED) or OK
                        if result.get('execution') == 'running':
                            why = commandrun.wait(store, rid, result['run'], stopped)
                        elif result.get('execution') == 'released':
                            why = 'Released - outcome unconfirmed'
                except Exception as e:
                    logger.warning(f'batch {key}: rv{rid} - {e}'); why = _failure(e)
                # ...EACH ITEM'S RESULT ON ITS OWN ROW, and the count pushed as it lands
                store._exec('UPDATE review SET Went=? WHERE ReviewId=?', (why, rid))
                st['rows'][str(rid)] = why; st['done' if why == OK else 'left' if why == OUT else 'failed'] += 1
                # Stop can land during the call. Publish its result in this run's current phase.
                if tid and live() == cardrow.CANCELLING:
                    st['state'] = cardrow.CANCELLING
                _push(store, st)
        finally:
            verdicts.QUIET.reset(tok)
            # ...and its end is written by the run that is still this card's: one a restart cut was said at startup (cut), never again here
            st['state'] = cardrow.STOPPED if tid and live() == cardrow.CANCELLING else cardrow.FINISHED
            if not tid or cardrow.run_set(store, tid, first, st['state'], mine):
                _push(store, st)
                try: told(store, key, st, actor, held)
                except Exception as e: logger.warning(f'batch {key}: its agent was not told - {e}')
    if wait: go()
    else:
        try: threading.Thread(target=go, daemon=True, name=f'batch-{key}').start()
        except (RuntimeError, OSError) as exc:
            # No worker will reach go's finally. Release only this press and update the live card too.
            with _CLAIM:
                if tid and cardrow.run_set(store, tid, first, cardrow.STOPPED, mine):
                    _push(store, state(store, key))
            raise StartFailed(mine) from exc
    return st


def cancel(store, key: str, run_id: str | None = None) -> dict:
    "Stop the rest: the row at work finishes, nothing after it starts; what was not run still waits on the card."
    rs = rows(store, key)
    if rs and rs[0].get('TaskId') and (now := cardrow.run(store, rs[0]['TaskId'], rs[0]['ReviewId'])).get('state') == cardrow.RUNNING:
        # A delayed second Stop belongs to the press he saw. Older clients only sent the batch key.
        cardrow.run_set(store, rs[0]['TaskId'], rs[0]['ReviewId'], cardrow.CANCELLING, now['id'] if run_id is None else run_id)
    # The worker may have finished since Stop read the rows. Pair the latest counts with the run state.
    with store.lock:
        st = state(store, key)
    _push(store, st)
    return st


def dismiss(store, key: str, actor: str = 'owner') -> dict:
    """HIS NO ON THE WHOLE CARD (a replay: ten emails, one press 'Send 10 emails', no way to say no - the call waited at it for good): every row
    that still waits is dismissed by the road a single card's Dismiss takes (verdicts.decide 'reject') - nothing runs, nothing is sent. A call
    that waits at the card is answered once, when its last row settles, each item his no (agenttools.held -> answer); none waiting, his no is
    told at its agent's next turn and wakes nobody (verdicts.told). A second press, or one while the run is at work, does nothing."""
    from . import verdicts
    with _CLAIM:
        rs = rows(store, key); todo = [r for r in rs if r['Status'] == 'pending']
        if not todo or (todo[0].get('TaskId') and cardrow.run(store, todo[0]['TaskId'], rs[0]['ReviewId']).get('state') in (cardrow.RUNNING, cardrow.CANCELLING)):
            return state(store, key, rs)
        from .chatlog import filing          # ...drawn once, settled whole, as one card's press is (server.press_review)
        with filing(store, todo[0]['TaskId']) if todo[0].get('TaskId') else contextlib.nullcontext():
            for r in todo:
                try: verdicts.decide(store, store.get_review(r['ReviewId']) or r, 'reject', actor=actor)
                except Exception as e: logger.warning(f'batch {key}: rv{r["ReviewId"]} was not dismissed - {e}')
    st = state(store, key); _push(store, st)
    return st

CUT = "Taskuary was restarted while the owner's press on the bulk card ({n} items) was running, and the run stopped there."
def cut(store) -> int:
    """STARTUP: A RUN A RESTART CUT IS STOPPED WHERE IT STOOD, AND ITS AGENT IS TOLD ONCE - exactly which items went and which did not, each
    off its own card's record (answer). The rest wait on the card for his press, which carries on (run). -> how many runs were cut."""
    from . import events
    cards = cardrow.cut(store)
    for tid, rid in cards:
        rs = rows(store, (store.get_review(rid) or {}).get('Batch')) if isinstance(rid, int) else []
        if not (got := answer(store, [r['ReviewId'] for r in rs])): continue
        said = lambda k: '; '.join(x[k] for x in got['results'] if k in x)
        events.note(store, int(tid), CUT.format(n=len(rs)) + (f" Went: {w}." if (w := said('done')) else ' None of them went.')
                    + (f" Did not go - each waits as its card says: {w}." if (w := said('not_done')) else ''))
        # ...every row of it settled: no press is left to wake its agent, so this is what does
        from . import agenttools, cardqueue
        if any(cardqueue.own(r) for r in rs) and cardqueue.row_over(store, int(tid)): agenttools.to_waiting(store, int(tid))
    return len(cards)


def pressed_on(store, tid, rid) -> bool:
    "Is his press on the bulk card that review `rid` is a row of still running? Its end tells its agent the whole run, once (told)."
    if not (key := (store.get_review(rid) or {}).get('Batch')): return False
    return bool(rs := rows(store, key)) and cardrow.run(store, tid, rs[0]['ReviewId']).get('state') in (cardrow.RUNNING, cardrow.CANCELLING)


def _follow_up(rs):
    from . import card, checkback
    return (' Only consider confirmed sends. ' + checkback.after_send()
            if any(card.sent(r) and r.get('Kind') != 'action' for r in rs) else '')


def summary(store, key: str, st: dict) -> str:
    """The run in words for its agent: what went, what failed and why, what he left out, what a cancel left waiting - each row that did not go
    in its own card's sentence (card.view_set: the words the bulk card draws beside it)."""
    from . import card
    rs = rows(store, key)
    vs = {str(k): v for k, v in card.view_set(store, rs)['rows'].items()}
    bad = [(rid, why) for rid, why in st.get('rows', {}).items() if why not in (OK, OUT)]
    # ...a send that did not go still waits on the card for his press, as a single card's does (card.press_failed); an act that failed is off it
    again = [rid for rid, _ in bad if vs.get(rid, {}).get('state') == 'pending']
    rest = [rid for rid, v in vs.items() if v['state'] == 'pending' and rid not in st.get('rows', {})]
    return (f"The owner pressed the bulk card ({st.get('total', 0)} items): {st.get('done', 0)} done, {st.get('failed', 0)} failed, {st.get('left', 0)} left out by them"
            + (f", {len(rest)} not run - they stopped it" if st.get('state') == 'stopped' and rest else '') + '.'
            + (' Failed: ' + ' '.join(_said(vs.get(rid), why) for rid, why in bad[:20]) + ('…' if len(bad) > 20 else '') if bad else '')
            + (f' Did not go and still on the card for their press: {len(again)}.' if again else '')
            + _follow_up(r for r in rs if st.get('rows', {}).get(str(r['ReviewId'])) == OK))


def _said(v: dict | None, why: str) -> str:
    "A row that did not go: its card's sentence - and why, where the card still waits with no error of its own (a row changed after his press)."
    if not v: return f'an item no longer on it: {why}.'
    return v['words'] if v['error'] or v['state'] != 'pending' else f"{v['words'].rstrip('.')} - {why}."


HIS_NO, AGAIN, WAITS = 'his no - a call with this item raises it as a new card', 'fix what it says and call again with this item', 'it waits on its card for his press'
def answer(store, rids) -> dict | None:
    """ONE CALL OF MANY, ONE ANSWER (the owner, 2026-12-09: "For approval to delete something it asks 20 times"): what the call that raised the
    cards `rids` in one go is answered once they are settled - how many went, and under `results` each item in the order given, named (its
    command, whom it goes to, what it does) with what came of it as its own card's record has it (card.view): done, or not done with why
    and the way on. None for a call that raised one card."""
    from . import card, cardqueue, events
    from .proposals import cut
    rs = [r for r in map(store.get_review, sorted(x for x in rids if isinstance(x, int) and not isinstance(x, bool))) if r]
    if len(rs) < 2 or not any(r.get('Batch') for r in rs): return None
    def name(r):
        p = cardqueue._p(r) if r.get('Kind') == 'action' else {}
        return f"`{str(p['command'])[:200]}`" if p.get('action') == 'shell_act' and p.get('command') else cardqueue.what(store, {'rids': [r['ReviewId']], 'rows': [{**r, 'Batch': None}]}, True)
    res, bad = [], []
    for r in rs:
        v = card.view(store, r); said = cut(f"{name(r)}: {v['words']}", 400)
        if fs := card.facts(store, r['ReviewId']): said += f" Taskuary changed: {'; '.join(fs)}"      # ...whole, beside the cut (agenttools.came's)
        state = card.result_state(r)
        # ...and the words that went where he changed them, as a single card's answer has them (events._card): they are not the ones it wrote
        if state == 'done' and r.get('Status') == 'edited' and (w := cardqueue.went(r)): said += f' What went: "{events._flat(w)}"'
        if state == 'done': res.append({'done': said}); continue
        next_ = {'pending': WAITS, 'declined': HIS_NO, 'unconfirmed': card.CHECK_OUTCOME,
                 'pressed': 'execution in progress', 'handed': 'approved, awaiting execution'}.get(state, AGAIN)
        bad.append(name(r)); res.append({'not_done': said, 'next': next_})
    n, k = len(rs), len(rs) - len(bad)
    guidance = ("each one's own result says why, and its way on." if bad else '') + _follow_up(rs)
    return {**({'done': f'{k} of {n} done'} if k else {}),
            **({'not_done': cut(f"{len(bad)} of {n} not done: {'; '.join(bad)}", 400)} if bad else {}),
            **({'next': guidance.strip()} if guidance else {}),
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
    held = held and not (rs and presswait.left(store, st['tid'], rs[0]['ReviewId']))
    if rs and not held: cardrow.answer(store, st['tid'], rs[0]['ReviewId'])
    if held or any(presswait.holding(r['ReviewId'], (store, r['TaskId'])) for r in rs if r.get('TaskId')): return ''
    # ...nor is it woken under a card that still waits - the rows his Stop left on this one, the next in line: the press that leaves none does (verdicts.told)
    if not any(cardqueue.own(r) for r in rs) or not cardqueue.row_over(store, st['tid'], [r['ReviewId'] for r in rs if r.get('Went')]):
        events.note(store, int(st['tid']), summary(store, key, st)); return ''
    return general.to_agent(store, st['tid'], summary(store, key, st), actor, heard=heard, start=True, pressed=True)
