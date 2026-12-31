"""ONE CARD (the design review, change 6: "six kinds of 'waiting on him', each with its own told-back road"). Whatever waits on the owner - a
reply or an email to Send, an act to Approve (a proposal, a post, a held step, a close-out, a bulk batch), the agent's question, a
step handed to him on a page (a sign-in, his turn), the landing question, a stranger's Trust - is read here as ONE object:

    {id, task, kind, sort, state, verb, what, rids, at, decided, by, error, front}

kind   send | approve | answer | on_page | land | trust          (what his press is: words that go, an act that runs, a fact, his hands, ...)
sort   reply | email | calendar | post | act | held | closeout | question | signin | turn | land | trust
state  pending -> pressed (a send under way) -> handed (his press gave its act to the agent) -> done | failed | withdrawn | set_aside

The rows stay where they live (review, worker_event, landing's record): this module only reads them, one function per question -
`waiting` (what waits on him), `front` (what is in front), `may_close` (may a press close the task), `did` (what a press did) - and presses
them by ONE road (`press`): a review through the desk's own door (server.press_review, the stale-thread check and verdicts.decide behind it), a
question or a page step through workerstate.answer. The desk, the phone and the Assistant read and press here; `settled` is what the agent's
events read of the presses since its cursor."""
import contextvars, hashlib, json, re
from contextlib import contextmanager

from . import cardqueue as cq

SEND, APPROVE, ANSWER, ON_PAGE, LAND, TRUST = 'send', 'approve', 'answer', 'on_page', 'land', 'trust'
PERMIT = 'permit'                               # ...a permission its terminal stands on: his to give there
STATES = ('pending', 'pressed', 'handed', 'done', 'failed', 'withdrawn', 'set_aside')
OPEN = ('pending', 'pressed', 'handed')
HOLDS_CLOSE = (SEND, APPROVE, LAND)             # ...what keeps a task open past a Send and close: a question or a page step never did
TAKERS = ('agent', 'assistant', 'taskuary')     # who takes a card back: never his no


def _p(r) -> dict: return cq._p(r)
def asked(r) -> bool:
    "Is review `r` the agent's questions card (proposals.ASKS) - whose yes is his answers, never an approval?"
    from .proposals import ASKS
    return (r or {}).get('Kind') == 'action' and _p(r).get('action') == ASKS
def settled_as(r) -> str:
    """The word for how review `r` was settled, as its row has it - a questions card he answered reads `answered` (the walks, 2026-12-07: his
    answers came back to the agent as "rv1 approved")."""
    return 'answered' if r.get('Status') in ('approved', 'edited') and asked(r) else str(r.get('Status') or '')


def sort_of(r: dict) -> str:
    "A review row's card, finer than its kind: what the page draws it as."
    from .proposals import CLOSEOUT, HELD_ACTS, is_post
    if r.get('Kind') != 'action':
        try: own = json.loads(r.get('Deliver') or '{}') or {}
        except (TypeError, ValueError): own = {}
        return 'calendar' if isinstance(own, dict) and own.get('kind') == 'calendar' else 'email' if r.get('Kind') == 'slot' else 'reply'
    p = _p(r); a = p.get('action')
    return ('closeout' if p.get('closeout') or a in CLOSEOUT else 'held' if a in HELD_ACTS
            else 'post' if is_post(p) else 'act')


def state_of(r: dict) -> str:
    """THE ONE STATE MACHINE of a review's card. pending: his to press (a press that failed and left it standing too - `error` says why);
    pressed: his Send is under way; handed: his press gave its act to the agent, not done yet (cardqueue.handed); done: his press settled it,
    yes or no (`verb`); failed: his press ran and nothing of it was done; withdrawn: its agent or Taskuary took it back; set_aside: the chat
    moved past it (proposals.passed)."""
    from .proposals import passed
    s = r.get('Status')
    # ...an act's press is claimed in the process (verdicts.under_way), a Send's in the row: either is his press under way, on every road
    from .verdicts import under_way
    if s in ('pending', 'held'): return 'pressed' if r.get('DeliveryClaim') or r.get('DeliveryState') == 'sending' or under_way(r.get('ReviewId')) else 'pending'
    if cq.handed(r): return 'pressed' if cq.posting(r) else 'handed'       # ...his press under way on the card (sitepost), else the agent's
    if passed(r) or closed_with(r): return 'set_aside'       # ...his close put it down: he pressed nothing on it (the live app, 2026-12-08)
    if failed(r): return 'failed'
    if s in ('approved', 'edited', 'sent', 'copied'): return 'done'
    return 'done' if s in ('rejected', 'no_reply', 'closed_unsent') and r.get('DecidedBy') not in TAKERS else 'withdrawn'


def failed(r: dict) -> bool:
    """HIS PRESS RAN AND NOTHING OF IT WAS DONE: any act's press that failed, settled with its error (verdicts; shellgate's FAILED / NOT_RUN for
    a held step and the steps after it) - a card HE PRESSED, so it stays where he pressed it, never read as a draft rewritten."""
    from .shellgate import FAILED, NOT_RUN
    return r.get('Status') == 'superseded' and (r.get('DecideNote') in (FAILED, NOT_RUN) or bool(r.get('ActError')))


def press_failed(r: dict) -> bool:
    """His press ran and did not go, as its agent is woken on it (verdicts.told): an act settled with its error, or a card still standing whose
    act failed or whose Send did not go, or may not have. A held step's (shellgate's FAILED / NOT_RUN) is told by its own road."""
    s = r.get('Status')
    if s == 'pending' and execution(r) == 'unknown': return False
    return r.get('Kind') == 'action' and s == 'superseded' and bool(r.get('ActError')) or s == 'pending' and (
        bool(r.get('ActError')) or r.get('DeliveryState') in ('failed', 'unknown'))


def execution(r: dict) -> str:
    """A decision can be durable before the command's outcome is known."""
    if r.get('Kind') != 'action': return ''
    if r.get('Status') == 'pending' and r.get('ActError'):
        from .general import ACT_CUT
        if r['ActError'] == ACT_CUT: return 'unknown'
    if r.get('Status') not in ('approved', 'edited'): return ''
    receipt = cq._pressed(r)
    result = receipt.get('result')
    # Older live handoffs stored only the command description and an empty answer.
    # Direct runs saved their output or a run ID. Leave permission-only reads alone.
    if (receipt.get('action') == 'shell_act' and receipt.get('wait') and receipt.get('command')
            and isinstance(result, dict) and set(result) == {'performed', 'said'} and result['said'] == ''):
        return 'unknown'
    phase = result.get('execution') if isinstance(result, dict) else None
    return phase if phase in ('released', 'running', 'unknown', 'queued', 'skipped') else ''


def uncertain(r: dict) -> bool:
    """A dispatched action with no receipt can already have affected the destination."""
    from . import cardqueue
    if r.get('DeliveryState') == 'unknown' or r.get('Post') in (cardqueue.NOT_SEEN, cardqueue.UNCONFIRMED): return True
    if execution(r): return True
    if r.get('Kind') != 'action' or not r.get('DeliveryAttemptedAt'): return False
    p = cardqueue._pressed(r)
    return p.get('action') == 'browser_act' and (p.get('result') or {}).get('unconfirmed') is True


CHECK_OUTCOME = 'Outcome unknown.'


def result_state(r: dict) -> str:
    """What happened to the action. A settled decision can still have no execution result."""
    if uncertain(r): return 'unconfirmed'
    state = state_of(r)
    if state == 'done' and VERBS.get(r.get('Status')) == 'no': return 'declined'
    return state


def told_failed(store, rows) -> None:
    "Its agent was woken with what failed (ActTold): the card says so under its error, so he is not left wondering who moves next (_error)."
    for x in rows:
        if x.get('ActError') and not x.get('ActTold'): store.review_told(x['ReviewId'])


VERBS = {'copied': 'copy', 'approved': 'yes', 'sent': 'yes', 'edited': 'edited', 'rejected': 'no', 'no_reply': 'no', 'closed_unsent': 'no'}
# ...A CARD HIS CLOSE PUT DOWN IS NO ANSWER TO IT (the real-AI walk, 2026-12-08: told "he turned it down" of a reply his Mark done had closed
# unsent, both roads told him he had marked it "not needed"; on screen it read "No reply needed" beside a Dismiss marked as his press): set aside
def closed_with(r: dict) -> bool:
    "Was card row `r` put down by its task's close (concierge.close_task), never answered itself?"
    from .concierge import CLOSED_TASK
    return (r or {}).get('DecideNote') == CLOSED_TASK


def _error(r, told: bool = True) -> str:
    "What its press failed on - and, `told`, that its agent was told so (told_failed)."
    from .general import AGENT_TOLD
    if (e := cq._flat(r.get('ActError'))): return f"{e.rstrip('. ')}. {AGENT_TOLD}" if told and r.get('ActTold') else e
    if r.get('DeliveryState') not in ('failed', 'unknown'): return ''
    return cq._flat(r.get('Reason')) or ('the send was refused' if r['DeliveryState'] == 'failed' else 'the provider has not confirmed it')


def retired(r) -> bool: return (r or {}).get('Status') == 'superseded'       # ...put down by Taskuary or its agent, never by his press
UNSENT = ('closed_unsent', 'rejected')        # ...a letter put down unsent - by him, or taken back
def delivery(r: dict) -> str: return str((r or {}).get('DeliveryState') or '')      # ...a letter's send: '' | sending | sent | failed | unknown
def sent(r: dict) -> bool: return delivery(r) == 'sent'                              # ...a letter its channel confirmed it delivered
def note(r: dict) -> str: return str((r or {}).get('DecideNote') or '')              # ...what was said as it was settled (his note, Taskuary's why)


def settled_cols(r: dict) -> dict:
    "The row's own record of how it was settled - its error, its note - sent as it is beside its view, for a card that edits or retries it."
    return {k: (r or {}).get(k) for k in ('ActError', 'DecideNote')}


def doubt(r: dict) -> bool:
    "A Send that MAY have gone - under way, or not confirmed: never sent or set up again unasked, its saved attempt checked first."
    return r.get('DeliveryState') in ('unknown', 'sending') or bool(r.get('DeliveryClaim'))


def presses(store, r: dict) -> tuple:
    """THE BUTTONS A REVIEW'S CARD DRAWS, by verb - the one answer every surface that names a press reads (the phone's picks, the Assistant's
    lines, the agent's screen fact, where it stands). A card whose connection is not set up has no Send and no Approve: its Connect where a
    connection would lift it ('connect:<its label>', outbound.review_connect) - a post's own road through the browser before it (locked rule
    1), a connector's act with its words to Copy - else a letter's Copy alone, as the desk draws it (walk 21: "ready to send" and a phone
    poll's Send over a Teams card that had only Copy; the phone's Approve on a tracker comment its tracker never connected, which went
    nowhere); an act's card its own press (proposals.press_of: the agent's questions draw his picks, 'answer', never an Approve)."""
    from . import capabilities, outbound
    fix = lambda: capabilities._safe(lambda: outbound.review_connect(store, r), None) or {}
    if r.get('Kind') == 'action':
        from .connectorcatalog import action_for
        from .proposals import is_post, press_of
        if execution(r) == 'unknown': return ()
        p = _p(r)
        if not (lab := fix().get('label')): return (press_of(p),)
        return (*(('browser',) if is_post(p) else ()), f'connect:{lab}', *(('copy',) if p.get('action') == 'run_tool' and action_for(p.get('type')) else ()))
    if capabilities.can_send_draft(store, r.get('ReviewId')): return ('approve',)
    if not (f := fix()).get('label'): return ('copy',)
    return (f"connect:{f['label']}", *(('copy',) if f.get('waits') else ()))     # ...its draft kept to copy, where it says so


def press_words(c: dict) -> str:
    "A card's buttons by their names, for a reader that reads words: 'Copy - it cannot be sent from here'."
    from . import buttons
    ps = c.get('presses') or ()
    name = lambda v: v.partition(':')[2] or buttons.label(v, 'action' if c.get('kind') == APPROVE else None) or buttons.label('approve', v)
    return ', '.join(map(name, ps)) + (' - it cannot be sent from here' if c.get('kind') == SEND and 'approve' not in ps else '')


def _key(r) -> str:
    "The one name a card keeps for life, by its first row `r`: a set's its Batch - `id` is its first OPEN row's, another once that tab is pressed."
    return f"b:{r['Batch']}" if r.get('Batch') else f"rv{r['ReviewId']}"
def _of(store, rows: list, front: bool = False) -> dict:
    "A card of review rows (one, or a bulk card's / a turn's held steps): its state is the first open row's, else the first row's."
    rows = [r for r in rows if r]
    open_ = [r for r in rows if state_of(r) in OPEN]
    r = (open_ or rows)[0]; st = state_of(r)
    return {'id': f"rv{r['ReviewId']}", 'key': _key(rows[0]), 'task': r.get('TaskId'), 'kind': APPROVE if r.get('Kind') == 'action' else SEND, 'sort': sort_of(r),
            'state': st, 'verb': VERBS.get(r.get('Status')) if st in ('done', 'handed') else None,
            'what': cq.what(store, {'rids': [x['ReviewId'] for x in rows], 'rows': rows}), 'rids': [x['ReviewId'] for x in rows],
            'at': r.get('CreatedAt'), 'decided': r.get('DecidedAt'), 'by': r.get('DecidedBy'), 'error': _error(r), 'front': front, 'row': r,
            'presses': presses(store, r) if st == 'pending' else ()}


def of_review(store, r: dict) -> dict: return _of(store, [r])


def _ask(store, tid, q: dict, kind: str) -> dict:
    from . import pagestep
    sort = {ON_PAGE: q.get('ask'), PERMIT: PERMIT}.get(kind, 'question')
    # ...a step on a page is its step card's row, as the chat draws it; a question is the one asking (workerstate.ask_id), by the name his answer hands back
    r = store.get_review(pagestep.card_id(store, tid, q['request_id']) or 0) if kind == ON_PAGE else None
    name = _key(r) if r else f"{'page' if kind == ON_PAGE else 'ask'}:{int(tid)}:{q['target']}"
    return {'id': name, 'key': name, 'task': int(tid), 'kind': kind, 'sort': sort,
            'state': 'pending', 'verb': None, 'what': cq._flat(q.get('text'), 200), 'rids': [r['ReviewId']] if r else [], 'at': q.get('at'), 'decided': None, 'by': None,
            'error': '', 'front': False, 'request': q.get('request_id'), 'target': q['target']}


# ...the tasks whose questions could not be read, for the read that must say so rather than show none (metachat.snapshot)
UNREAD, _LOST = contextvars.ContextVar('card_unread', default=None), contextvars.ContextVar('card_lost', default=None)
def _asks(store, tid: int) -> list:
    """The agent's question and the steps handed to him on a page, as cards: the question the live run is asking (workerstate.asking_of - its
    group as one), else the ones a run that is over was still asking (left_asking, which the page draws) or an agent at rest still asks
    (taskstate.open_question: idled out, or after a restart - it stands until he answers, the task closes or the agent takes it back); each
    page step that waits."""
    from . import general, taskstate, workerstate as ws
    out = []
    try:
        live = general.session_for(tid) or ws._live(tid)
        qs = [q] if live and (q := ws.asking_of(store, live)) else [] if live and not general.handles(store.get_task(tid) or {}) else \
            ws.left_asking(store, tid)[:1] or [q for q in (taskstate.open_question(store, tid),) if q]
        # ...a stall asks nothing: it lifts by itself, and no answer goes through it (waitroom.state)
        out += [_ask(store, tid, q, PERMIT if q['kind'] == 'approval_needed' else ANSWER) for q in qs if q.get('text') and q.get('ask', 'question') == 'question' and q['kind'] != 'stalled']
    except Exception as e:
        from loguru import logger
        if (u := UNREAD.get()) is not None: u.add(int(tid))
        if (lost := _LOST.get()) is not None: lost.append(int(tid))
        logger.debug(f'card: the questions on task {tid} were not read - {e}')
    return out + [_ask(store, tid, q, ON_PAGE) for q in cq.on_page(store, tid)]


def _land(store, tid: int, u: dict) -> dict:
    from . import landing
    p = landing.record(store, tid).get('proposal') or {}
    return {'id': f'land:{int(tid)}', 'key': f"land:{p.get('first') or p.get('at') or ''}", 'task': int(tid), 'kind': LAND, 'sort': 'land', 'state': 'pending', 'verb': None, 'what': cq.what(store, u),
            'rids': [cq.LAND], 'at': None, 'decided': None, 'by': None, 'error': '', 'front': False}


def waiting(store, tid, asks: bool = True, trust: bool = True) -> list:
    """WHAT WAITS ON THE OWNER ON TASK `tid`, card by card, in the order the page brings them: the line (cardqueue.state - its front first,
    then what is held behind it, the landing question among them), then the cards outside the line still his to press (a workflow's own step,
    an email he wrote himself, a reply held while the agent worked), then - with `asks` - the agent's question and the steps handed to him on
    a page. A card his press handed to the agent stands as `handed`: owed by the agent now, not by him. On a task a stranger's mail started
    its Trust stands in front of them all (origin.keeps_him: the page draws no other card to press until he trusts them)."""
    if store is None or not str(tid or '').isdigit(): return []
    # ...one read of a page asks it once (cardqueue.fresh): its detail, its Send and close and its pill each ask
    key, was = ('cards', int(tid), bool(asks), bool(trust)), _LOST.set(lost := [])
    try: return cq.fresh(store, key, lambda: _waiting(store, int(tid), asks, trust))
    finally:
        _LOST.reset(was)
        if lost: cq.unkeep(store, key)


def _waiting(store, tid: int, asks: bool, trust: bool = True) -> list:
    from . import origin
    from .conversation import unwritten
    # ...the line itself read once whatever is asked beside it (the Trust, the agent's question): Send and close and where it stands each ask -
    # and before the hold, whose first judging of the task's origin writes it down (origin.of_task), which a line kept would not outlive
    # ...AND ON A WATCHED TASK THE TRUST IS OWED TO NOBODY (the owner, 2026-11-25: "Trust <name>" lit, "on you", on a thread somebody else
    # handles): no work of his waits on it - it stands in the chat for him to press if he wants an agent on it, and waits on nothing
    if asks or trust:
        from . import watch
        # ...and A HOLD THAT ONLY JOINED HIS TASK IS HIS TO MOVE TOO (the walk, 2026-12-10: "agent done" over "You have not trusted ... yet") - by the
        # one fact its chat draws that line by (origin.hold) - once no card of his waits: it takes no Send off one that does (the ruling, 2026-11-19)
        line, h = waiting(store, tid, asks=False, trust=False), origin.hold(store, tid) if trust and not watch.watching(store.get_task(tid)) else None
        out = [{'id': f'trust:{tid}', 'key': f"trust:{tid}:{min(h.get('mids') or [0])}", 'task': tid, 'kind': TRUST, 'sort': 'trust', 'state': 'pending', 'verb': None, 'what': cq._flat(h.get('line')),
                'rids': [], 'at': None, 'decided': None, 'by': None, 'error': '', 'front': True}] if h and (not line or origin.keeps_him(store, tid)) else []
        # ...A STEP ON A PAGE IS ONE CARD (pagestep): its ask (`on_page`) where asks are read, never its review's card beside it as well
        # ...where that ask is open: a card whose step stands asked of nobody is still its own card to press, never in no list at all
        if asks:
            from .pagestep import _cards, _open
            asked = {r['RequestId'] for r in _open(store, tid)}
            pg = {r['ReviewId'] for r in _cards(store, tid) if json.loads(r['DraftText'] or '{}').get('request') in asked}
            line = [x for x in line if not (x.get('rids') and set(x['rids']) <= pg)]
        return out + line + (_asks(store, tid) if asks else [])
    out, st = [], cq.state(store, tid)
    for i, u in enumerate(st['units']):
        out.append(_land(store, tid, u) if u['rids'] == [cq.LAND] else _of(store, cq._waits(u) or u['rows']))
        out[-1]['front'] = i == 0
        if u['rows']: out[-1]['key'] = _key(u['rows'][0])            # ...the whole card's first row, whichever of its tabs still waits
    seen, by = {x for u in st['units'] for x in u['rids']} | set(st['past']), {}
    from .proposals import retryable
    for r in store._rows("SELECT * FROM review WHERE TaskId=? AND (Status IN ('pending','held') OR ActRetry=1) ORDER BY ReviewId", (tid,)):
        if r['ReviewId'] in seen or unwritten(r) or cq.obsolete_read(store, tid, r) or r['Status'] not in ('pending', 'held') and not retryable(store, r): continue
        by.setdefault(cq._turn(r), []).append(r)
    return out + [_of(store, rs) for rs in by.values()]


def front(store, tid, trust: bool = True, asks: bool = True) -> dict | None:
    """THE CARD IN FRONT on task `tid` - the one his next press is for - or None: a stranger's Trust, else the line's front, else the first
    card outside it, else (with `asks`) the agent's question. A handed one is in front, but it is the agent's to do. `trust`: False reads
    past the Trust."""
    pick = lambda cs: next((c for c in cs if c['front']), None) or next(iter(cs), None)
    cs = [c for c in waiting(store, tid, asks=False) if trust or c['kind'] != TRUST]
    return pick(cs) or (pick(waiting(store, tid)) if asks else None)


CHECK = 'check'                  # a card's state: its site Post ran and was not seen there - his Check hands its agent the look
def his(store, tid, cards: list = None) -> list:
    """THE CARDS THAT ARE HIS TO MOVE ON TASK `tid`, in the order his presses are for: each that waits on his screen, each failed one that offers Try
    again, then each post waiting for his Check - never one his press already runs (a card of many too, until its run ends) or handed to the agent. The status and MetaChat read it.
    `cards`: its waiting(), where the caller holds it."""
    from .cardrow import drawn, running
    on, run = set().union(*map(_rids, drawn(store, tid))), running(store, tid)
    got = [c for c in (waiting(store, tid) if cards is None else cards) if (c.get('row') or {}).get('Batch') not in run
           if c['state'] == 'failed' or c['state'] == 'pending' and (c['kind'] in (TRUST, ANSWER, ON_PAGE, PERMIT) or on & set(c['rids']))]
    rows = (store.get_review(r) for r in cq.state(store, tid).get('checks') or ())
    return got + [{**_of(store, [r]), 'state': CHECK} for r in rows if r]


def front_review(store, tid) -> dict:
    """The review row of the card in front that waits for HIS press now - {} where none does: nothing waits, the front is no review (the
    landing question, a stranger's Trust), or his press already handed it to the agent."""
    c = front(store, tid, asks=False)
    return dict(c['row']) if c and c.get('row') and c['state'] == 'pending' and on_row(store, tid) & set(c['rids']) else {}     # ...and waits in its chat


def pending(store, tid, sort: str) -> dict | None:
    """The review row of the oldest card of `sort` ('closeout', 'held', 'act', 'post', ...; 'acts': any act to Approve) still
    waiting for his press on task `tid`, in the line or out of it - None when none does."""
    if not tid: return None
    for r in store._rows("SELECT * FROM review WHERE TaskId=? AND Status='pending' ORDER BY ReviewId", (int(tid),)):
        if (sort == 'acts' and r.get('Kind') == 'action') or sort_of(r) == sort: return r
    return None


def holds_close(store, tid, pressing=None) -> list:
    """The cards that keep task `tid` open past a press that would close it: every send, act and landing question still open on it but the
    one being pressed (`pressing`: its card id or review id). THE ONE ANSWER the close-offering buttons (may_close) and the close after a
    send (concierge.close_after_send) read."""
    p = str(pressing or '')
    skip = lambda c: p and (c['id'] == p or p.lstrip('rv') in {str(x) for x in c['rids']})
    return [c for c in waiting(store, tid, asks=False, trust=False) if c['kind'] in HOLDS_CLOSE and not skip(c)]


def may_close(store, tid, pressing=None) -> str:
    """MAY A PRESS ON THE CARD IN FRONT CLOSE TASK `tid` WITH IT (Send and close, Approve and close)? '' when nothing else holds the close,
    else what does, in words ('the email to Erin Blake'). `pressing`: the card pressed - the front where none is named. An answer awaited from
    somebody else, the agent's own question and a check-back its agent set hold it too, as the task stands (taskstate.standing - walk 16: Send and close stood first
    under a reply while the agent's own check-back said the work goes on) - Send and Mark done stay, and a check-back outlives Mark done."""
    if not tid: return ''
    if pressing is None: pressing = next((c['id'] for c in waiting(store, tid, asks=False, trust=False) if c['front'] and c['kind'] != TRUST), None)
    if (c := next((c['what'] or 'another card' for c in holds_close(store, tid, pressing)), '')): return c
    from .taskstate import standing
    st = standing(store, tid)
    # ...and the agent's own question to him (the owner, 2026-11-24, J1: it stands until he answers, the task closes or the agent withdraws it -
    # walk 18: Send and close stood first under it)
    if st.get('ask'): return f"the agent's question ({' '.join(st['ask'].split()[:12])})"
    if st['them']: return st['them'][0]['what']
    return f"the check-back the agent set ({' '.join(st['check']['what'].split()[:12]) or 'its next look'})" if st['check'] else ''


def lines(store, tid, asks: bool = True) -> list:
    """What waits on him on task `tid`, a line each, for the Assistant, the dock and the phone's reads: {rid, verb, line, says} - `line` the
    short line, `verb` the button that answers it, `says` the words a Send and close kept open says. The page's own waiting cards
    (`waiting`), never a reading of its own. A stranger's Trust in front is the one line, in its hold's words: nothing behind it is his to
    press until then (walk 16: the phone's "list them all" left both held senders out - their tasks had no line)."""
    from . import buttons, proposals
    A, S, out = buttons.label('approve', 'action'), buttons.label('approve'), []
    cs = waiting(store, tid, asks)
    if cs and cs[0]['kind'] == TRUST: return [{'rid': None, 'verb': 'trust', 'says': '', 'line': cs[0]['what']}]      # ...no press it holds open (HOLDS_CLOSE)
    for c in cs:
        r = c.get('row') or {}
        # ...AS ITS CARD STANDS (view): his press under way is said as that, never as a draft still his to send; and an act's card with no
        # Approve by the presses it draws (presses) - the agent's questions as its question, a connection to set up by its Connect
        if c['state'] == 'pressed': out.append({'rid': r.get('ReviewId'), 'verb': None, 'says': (w := did(store, c)), 'line': w})
        elif c['kind'] == APPROVE and asked(r) and c['state'] == 'pending': out.append({'rid': r['ReviewId'], 'verb': 'answer_agent', 'says': f"the agent's question still waits for your answer - {c['what']}", 'line': f"the agent asks: {c['what']}"})
        elif c['kind'] == APPROVE and c['state'] == 'pending' and 'approve' not in c['presses']:
            w = f"a {proposals.POSTS[_p(r)['type']]} post waits" if c['sort'] == 'post' else ' '.join(str(r.get('Reason') or 'a proposal').split())[:200]
            w = f'{w} - {press_words(c)}'
            out.append({'rid': r['ReviewId'], 'verb': None, 'says': w, 'line': w})
        elif c['kind'] == SEND:
            d = json.loads(r.get('Deliver') or '{}') if str(r.get('Deliver') or '').startswith('{') else {}
            to = ', '.join(d['to']) if isinstance(d.get('to'), list) else str(d.get('to') or '')
            from .continuity import answers
            to = to or str((store.get_message(mid) or {}).get('FromEmail') or '') if (mid := answers(r)) else to
            what, held = f"{'an email' if r.get('Kind') == 'slot' else 'a reply'}{' to ' + to if to else ''}", r.get('Status') == 'held'
            says = (f"an email this task owes still waits for your {S}" if r.get('Kind') == 'slot' else
                    'a reply held while the agent worked comes back for your Send' if held else f'another reply still waits for your {S}')
            # ...as its card draws it (presses): one its channel cannot deliver has no Send to name
            if c['state'] == 'pending' and 'approve' not in c['presses']:
                out.append({'rid': r['ReviewId'], 'verb': None, 'says': f'{what} still waits to be copied - {press_words(c)}',
                            'line': f'{what} is drafted - {press_words(c)}'}); continue
            out.append({'rid': r['ReviewId'], 'verb': 'approve', 'says': says, 'line': f"{what} is drafted - {S} sends it" + (' (held while the agent works)' if held else '')})
        elif c['kind'] == APPROVE and c['state'] == 'handed':
            d = json.loads(r.get('FinalText') or '{}') if str(r.get('FinalText') or '').startswith('{') else {}
            what = f"the {proposals.POSTS[d['type']]} post" if proposals.is_post(d) else ' '.join(str(r.get('Reason') or 'the act').split())[:120]
            if cq.post_state(r) == cq.UNCONFIRMED:        # ...its act ran under his press: posted only once the site shows it (browsergate.confirmed)
                out.append({'rid': r['ReviewId'], 'verb': None, 'says': f'{what} is posting - not yet seen on the site', 'line': f'{what} is posting - not yet seen on the site'})
            else: out.append({'rid': r['ReviewId'], 'verb': None, 'says': f'{what} is with the agent, not done yet',
                              'line': f"{what} is handed to the agent - not done yet; its final press waits for your yes"})
        elif c['kind'] == APPROVE:
            d = _p(r)
            if c['sort'] == 'held':
                step = d.get('what') or str(d.get('command') or 'a step')[:120]
                says, line = f"the agent's held step still waits for your {A} - {step}", f"the agent's held step - {step} - waits for your {A}"
            else:
                why = ' '.join(str(r.get('Reason') or 'a proposal').split())[:200]
                says, line = f"{why} - still waiting for your {A}", f"a {proposals.POSTS[d['type']]} post waits for your {A}" if c['sort'] == 'post' else f"{why} - {A} does it"
            out.append({'rid': r['ReviewId'], 'verb': 'approve', 'says': says, 'line': line})
        elif c['kind'] == LAND:
            out.append({'rid': None, 'verb': None, 'says': f"{c['what']} question still waits for your answer", 'line': f"{c['what']} question waits for your answer"})
        elif c['kind'] == ANSWER: out.append({'rid': None, 'verb': 'answer_agent', 'says': '', 'line': f"the agent asks: {c['what']}"})
        elif c['kind'] == PERMIT: out.append({'rid': None, 'verb': None, 'says': '', 'line': f"its terminal waits for a permission: {c['what']}"})
        elif c['kind'] == ON_PAGE: out.append({'rid': None, 'verb': None, 'says': '', 'line': f"handed to you on the page: {c['what']}"})
    return out


def did(store, c: dict, verb: str = None) -> str:
    """WHAT BECAME OF A CARD, IN ONE SENTENCE - the one the desk, the phone's receipt, the Assistant and the agent's events all say of it (the
    owner, 2026-12-02: "Yes, one wording"), read off the card as it stands now. Said so it reads true to him and to its agent alike: no "you",
    no "I". `verb`: the press just made, for a card whose row has not moved yet."""
    st, what, r = c['state'], c['what'], c.get('row') or {}
    # ...whether its agent was told is the card's line, not what became of it; and a send's own "Not sent: " is this sentence's to say, once
    letter, err = c['kind'] == SEND, (_error(r, told=False) if r else c['error']).rstrip('. ').removeprefix('Not sent: ')
    if st == 'handed': return _handed(store, r)
    if phase := execution(r):
        if phase == 'released': return f'Approved {what}. Waiting for the result.'
        if phase == 'running': return f'Running {what}.'
        return f'Result not confirmed for {what}. Check whether it took effect before trying again.'
    if st == 'failed': return f"The press failed - {err or 'it did not go'}{cq.connection_now(store, r)}."
    if st == 'set_aside' and err: return f"{'Maybe sent' if r.get('DeliveryState') == 'unknown' else 'Not sent' if letter else 'Not done'} - {err}."
    if st == 'set_aside': return f'Greyed - the chat moved past {what}; nothing went.'
    if st == 'withdrawn': return f'Taken back - {what} will not go.'
    from .verdicts import QUEUED, queued
    if st == 'pressed' and queued(r.get('ReviewId')): return QUEUED       # ...nothing runs yet (the owner's live task, 2026-12-31: it read "Running…" for good)
    if st == 'pressed': return f"Posting on {cq.tab(store, r) or 'the site'} in the browser…" if cq.posting(r) else f"{'Sending' if letter else 'Doing'} {what}…"
    v = c.get('verb') or {'approve': 'yes', 'edit': 'edited', 'reject': 'no', 'no_reply': 'no', 'close_unsent': 'no', 'merge_anyway': 'yes'}.get(verb or '')
    if st == 'pending' and c.get('error') and not verb:
        from .general import ACT_CUT
        if c['error'].startswith(ACT_CUT[:40]): return c['error']
        if r.get('DeliveryState') == 'unknown': return f"Maybe sent - {c['error']}; whether {what} went is not known yet. Check delivery before anything else."
        return f"{'Not sent' if letter else 'Not done'} - {err}."
    if st == 'pending' and not verb: return f'Waiting for his press: {what}.'
    if v == 'no': return f"{'Not sent' if letter else 'Dismissed'}: {what} - nothing {'went' if letter else 'ran'}."
    if v == 'copy': return 'Copied for manual sending in Teams. Delivery unconfirmed.'
    if v == 'edited': return f'Sent {what}, as edited.'
    if st == 'done' and (g := cq.posted(r)): return went_said(store, r, g)
    if st == 'done' and cq.post_state(r) == cq.NOT_SEEN: return NOT_CONFIRMED
    if v == 'yes':
        got = cq._result(r) if r and st == 'done' else ''
        return f"{'Answered:' if asked(r) else 'Approved' if not letter else 'Sent'} {what}{'' if what[-1:] in '.?!' else '.'}" + (f' {got}' if got else '')
    return ''


# A PRESS THAT HANDED ITS ACT TO THE AGENT FOR A SITE (proposals.via_browser) SAYS WHERE THE HAND-OVER IS - never "Posted" before anything went up
# (the owner, 2026-11-22), "Handed" only once the agent has it (its result's `told`; the owner, 2026-12-02: "Never leave user hanging.."), and
# once its act ran under his press, posted while its agent checks it went ("otherwise just end yes")
# ...and NEVER POSTED UNTIL THE SITE SHOWS IT (the owner, 2026-12-13): its Post ran and is being confirmed, then posted, or not confirmed
HANDING, POSTED_CHECKING, NOT_YET = 'Handing it over to the agent…', 'Posting - its Post ran; not yet seen on the site.', "Nothing is posted until the site's own Post goes."
NOT_CONFIRMED = 'Not confirmed - its Post ran, but the post was not seen on the site. Check has the agent look; nothing is posted again.'
def went_said(store, r: dict, g: dict) -> str:
    "A post that went up, as its tab keeps it (cardqueue.went_up): where, with its picture where that is known, its link - and where it is not on it."
    from .signin import named
    return (f"Posted on {named(cq.tab(store, r)) or 'the site'}" + (' with its picture' if g.get('picture') is True else '') + (f" - {g['url']}" if g.get('url') else '')
            + ('. Its picture is not on it' if g.get('picture') is False else '') + '.')
def _handed(store, r: dict) -> str:
    got, st = cq._pressed(r).get('result') or {}, cq.post_state(r)
    if st == cq.UNCONFIRMED: return POSTED_CHECKING
    if st != cq.HANDED: return f'{HANDING} {NOT_YET}'
    # ...and why Taskuary could not put it up on the card, as its agent was told it (proposals.hand_post's `left`): the card and the agent read one fact
    left = f"{got['left'].rstrip('. ')}. " if got.get('left') else ''
    return f"Handed to the agent - {left}{'I' if left else 'i'}t puts this up on {cq.tab(store, r) or 'the site'} in the browser, with these words. {NOT_YET}"


# ── THE ONE VIEW OF A CARD (the centralize plan, group A; the owner, 2026-12-02: "We need this design perfect") ─────────────────────────────
# Every surface drew a review's card from its raw row - the desk, the chat, the bulk card, the rail, the phone, the agent's events - each with
# its own reading of Status, DecideNote, ActError and DeliveryState, and they drifted (a card set aside drawn "Dismissed", a press handed to the
# agent drawn "ran"). The server says what the card IS, here, once; every surface draws `view`. The raw fields stay for editing only.
MARKS = {'failed': 'failed', 'handed': 'handed', 'set_aside': 'aside', 'withdrawn': 'withdrawn'}
def unbacked(r: dict) -> dict:
    "{'unbacked': [claim, ...]} - the claims about him on card `r` that rest on nothing he can see (sources_of) - {} for none."
    try: got = [x['claim'] for x in json.loads((r or {}).get('Sources') or '[]') if not x.get('backed')]
    except (ValueError, TypeError, KeyError): got = []
    return {'unbacked': got} if got else {}


def view(store, r: dict, off=None) -> dict:
    """{id, state, verb, words, mark, error, url, presses, waits, lit, aside, post} of review row `r`. state: STATES; words: what became of it (did);
    mark: approved | copied | dismissed | failed | handed | aside | withdrawn | '' (not pressed yet); waits: his to press now (pending, not moved
    past, not queued behind another); lit: a press of his drawn lit on it; aside: why it stands greyed. `off`: the task's rows that do not
    stand for his press (store.off_table), read once for many rows; doubt: a Send that may have gone (doubt); send: its delivery (delivery)."""
    from .verdicts import queued
    c = of_review(store, r); st = c['state']
    waits = st == 'pending' and r.get('Status') == 'pending' and not execution(r) and r['ReviewId'] not in (
        off if off is not None else store.off_table(r['TaskId']) if r.get('TaskId') and hasattr(store, 'off_table') else ())
    mark = ('copied' if c['verb'] == 'copy' else 'dismissed' if c['verb'] == 'no' else 'approved') if st == 'done' else MARKS.get(st, '')
    return {'id': c['id'], 'state': st, 'verb': c['verb'], 'words': did(store, c), 'mark': mark, 'error': c['error'], 'url': _url(r),
            **({'execution': phase} if (phase := execution(r)) else {}), **({'queued': True} if st == 'pressed' and queued(r['ReviewId']) else {}),
            'presses': list(c['presses']), 'waits': waits, 'lit': waits and any(p != 'copy' for p in c['presses']), 'aside': _aside(store, r, mark), 'auto': auto(r),
            'doubt': doubt(r), 'send': delivery(r), 'post': cq.post_state(r), **unbacked(r), **({'run': run} if (run := run_of(r)) else {})}


# ...A COMMAND HIS PRESS STARTED HAS A CARD OF ITS OWN under the one he pressed (his live task, 2026-12-08: the command ran an hour, and its card
# read "approved" over a "waiting for your input" pill - "not sure what it's doing??"): what it is now, read off its run (serve.state), rides
# on the pressed card's view so the run's card is drawn whole at once - running with how far and how long, then how it ended. The pressed
# card itself stays as he pressed it; the pill (taskstate) reads the same run.
RUN_KEYS = ('run', 'phase', 'running', 'since', 'secs', 'quiet_secs', 'ended', 'exit', 'stopped', 'url', 'tail', 'progress', 'command', 'log')
def run_of(r: dict) -> dict | None:
    "The run his press on held step `r` started (serve.state, its tail cut for the card), else None."
    if (r or {}).get('Kind') != 'action' or r.get('Status') in ('pending', 'held'): return None
    rid = (cq._pressed(r).get('result') or {}).get('run')
    if not rid: return None
    from . import serve
    st = serve.state(str(rid))
    return {**{k: st.get(k) for k in RUN_KEYS}, 'tail': str(st.get('tail') or '')[-1500:], 'said': serve.said(st)}


def drawn(r) -> dict:
    """A REVIEW'S CARD AS THE CHAT'S ROW DRAWS IT (chatlog.advance): where it stands and its words, its status read off the one state machine
    (state_of): one set aside - or taken back by anyone but him - reads `passed`, greyed where it stood (decided 2026-11-20, the moved-past
    ruling: whether his line or the agent's rewrite came first is a race, and no race decides what he sees); one whose press failed `failed`
    (a card HE PRESSED, which stays under the answer he pressed it under - the recorded held step, 2026-11-11)."""
    from .conversation import DRAFTS
    from .kinds import OWNER_ACTORS
    from .wrapup import WITHDRAWN
    # ...A DRAFT ITS AGENT TOOK BACK STAYS WHERE IT STOOD, greyed, with its words (the owner's live task, 2026-11-12: he wrote again, the agent
    # withdrew its reply in the turn that answered him, and the card went from the chat - no page draws a draft "closed unsent")
    # ...and one set aside as he wrote past it (proposals.set_aside_drafts) the same way: a draft is its words, which the page draws greyed
    words = str(r.get('DraftText') or '').strip() if r['Kind'] in (*DRAFTS, 'slot') else ''
    # ...and an action's is what it would do (its proposal's own words) - so one he wrote past is drawn greyed with them, in the frame he wrote
    if r['Kind'] == 'action':
        try: d = json.loads(r.get('DraftText') or '{}') or {}
        except (TypeError, ValueError): d = {}
        words = ' '.join(str((d.get('what') or d.get('command') or r.get('Reason') or '') if isinstance(d, dict) else r.get('Reason') or '').split())
        # ...but an act a connector declares a card for (a post, a tracker comment) is drawn by that card (ActionCard) with its own words,
        # dismissed too: handed `was`, the page swapped it for "Not sent" over the agent's reason a beat after it said "dismissed" (2026-11-18)
        from .connectorcatalog import action_for
        if r['Status'] == 'rejected' and isinstance(d, dict) and d.get('action') == 'run_tool' and action_for(d.get('type')): words = ''
    gone = r['Status'] == 'closed_unsent' and str(r.get('DecideNote') or '').startswith(WITHDRAWN) and words
    # ...AND ONE HE SAID NO TO STAYS TOO, its words under "not sent" (the real-CLI walk, 2026-11-16: Don't send took the card off the chat, and
    # only "You dropped the email" was left - the basic flow's "no card gone from the canvas")
    st = {'set_aside': 'passed', 'failed': 'failed'}.get(state_of(r)) or ('withdrawn' if gone else 'passed' if r['Status'] == 'superseded'
                                                                          and r.get('DecidedBy') not in OWNER_ACTORS else r['Status'])
    return {'id': f"r:{r['ReviewId']}", 'kind': 'card', 'review': r['ReviewId'], 'what': r['Kind'], 'status': st, **unbacked(r),
            'at': r['CreatedAt'], 'decided': r.get('DecidedAt'), **({'was': {'text': words if r['Kind'] == 'action' else r['DraftText']}} if words and st in ('passed', 'withdrawn', 'pending', 'rejected') else {})}


def view_of(store, rid) -> dict | None:
    """Review `rid`'s view, read once while nothing is written (cardqueue.fresh): the chat asks it of every card that still waits, at every poll.
    ...and read again as its press is claimed or let go (verdicts.under_way), which is no write: its `pressed` is drawn at the claim, and queued till it runs."""
    from .verdicts import queued, under_way
    return cq.fresh(store, ('view', int(rid), under_way(int(rid)), queued(int(rid))), lambda: (rv := store.get_review(int(rid))) and view(store, rv))


# ── A SETTLED CARD IS WRITTEN ONCE, WHERE IT STOOD (the owner, 2026-12-02: "Once we are past cards old cards mean nothing. we don't need status..
# once the next turn goes or it's clicked it's settled" / "we can have visuals yes but otherwise straight transcripts"). Its view as it settled
# - words, mark, result, error, and what went (his edit, locked rule 11) - goes into its row of the task's chat log, and every surface reads it
# from there: nothing works out a card that is over again (a task of sixty cards read each one's moved-past, queue and why on every open).
# Every road that settles a review - his press, his no, the chat moving past it, its agent taking it back, a set's last tab - writes the review,
# and the review's write puts its card (store._poke_review -> chatlog.advance), which settles it here: one door, whatever road came to it.
SETTLED = ('done', 'failed', 'set_aside', 'withdrawn')
def final(store, rows: list, on: bool = False, past=()) -> dict | None:
    """{review id: its view, its review as it settled (`row`: what went is its FinalText, his edit - locked rule 11), the words it stood with
    while it waited (`was`, drawn) and - a post's - its card (`card`: post)} of a card of review rows `rows` (one, or a card of many) once every row
    of it is over - else None. Not over while the chat has not gone on past it (`on`): a Send that may still have gone (doubt), an act whose
    failed press he may still Try again (proposals.retryable). A later write of a row settles it again (chatlog.advance), by this same door.
    `past`: the rows the chat moved past (cardqueue.state) - over for good from that beat (locked rule 10), kept as they stood then: one
    left to be read again drew its buttons anew as its channel changed (walk 8, 2026-12-03: "Connect email" became "Send" on a greyed card)."""
    from .proposals import SET_ASIDE, retryable
    from .verdicts import pressing
    out = {}
    for r in (x for x in rows if x):
        if r['ReviewId'] in past and r.get('Status') == 'pending': r = {**r, 'Status': 'superseded', 'DecideNote': SET_ASIDE}      # ...as every read says it (views)
        v = view(store, r, set())
        if v.get('execution') in ('released', 'running'): return None
        # ...nor while its press is still at work on it (verdicts.decide): what came of it - its agent told - is part of it
        if v['state'] not in SETTLED or v['state'] == 'failed' and pressing(r['ReviewId']): return None
        if not on and (doubt(r) or v['state'] == 'failed' and r.get('ActRetry') == 1 and retryable(store, r)): return None
        out[str(r['ReviewId'])] = {**v, 'row': _as_drawn(store, r), **({'was': w} if (w := drawn(r).get('was')) else {}),
                                   **({'card': c} if (c := post(store, r)) else {})}
    return out or None


def _as_drawn(store, r: dict) -> dict:
    """Review `r` as the page draws its card once it is over: its own fields, the tab it stood under in a set, and the mailbox a letter went
    from - read once, as it settled. Nothing only a live card asks (can it send, its Connect, its signature to add, where a press moves it):
    words that went carry their signature, and a letter that did not go is drawn from the words it stood with (`was`)."""
    out = dict(r)
    from . import batch
    from .conversation import DRAFTS
    if a := batch.about(store, r.get('TaskId'), [r]).get(r['ReviewId']): out['About'] = a
    if r.get('Batch') and (tabs := cq.sets(store, r['TaskId']).get(r['Batch'])): out['Tab'] = next((t['name'] for t in tabs if t['rid'] == r['ReviewId']), None)
    if r['Kind'] in (*DRAFTS, 'slot') and r.get('Status') in ('approved', 'edited', 'sent'):
        from loguru import logger
        from . import outbound
        try: out['From'] = outbound.shown_from(store, r)
        except Exception as e: logger.debug(f"review {r['ReviewId']}: its mailbox not kept with its card - {e}")
    return out


def settle(store, tid, key: str, rows: list, on: bool = False, past=(), row: dict | None = None) -> bool:
    "Write card `key`'s settled view (final) into task `tid`'s chat: from then on it is drawn as stored (`row`: its chat row as just read, chatlog.keep). -> whether it settled now."
    from . import chatlog
    return bool((f := final(store, rows, on, past)) and chatlog.keep(store, tid, key, f, row))


# ...a post's card is kept as `card`, beside the view's own `post` (where it stands: walk 6, kept over it as `post`, every settled post read
# only "Posted" - its picture and link gone from its words); one settled before keeps its card under `post`, read as the card all the same
KEPT = ('row', 'was', 'card')            # ...what a settled card keeps beside its view
def kept_card(f: dict) -> dict | None: return (f or {}).get('card') or (p if isinstance(p := (f or {}).get('post'), dict) else None)
def shown(f: dict) -> dict:
    "A kept card's view, as every view is sent."
    if (f or {}).get('row') and not f.get('execution') and execution(f['row']) == 'unknown':
        f = {**f, 'execution': 'unknown'}
    # The approval is settled before its background command exits. Preserve the
    # decision, but resolve the command from its run record, also for older chats.
    if ((f or {}).get('run') or {}).get('running') and (st := run_of(f.get('row'))):
        f = {**f, 'run': st}
    return {k: v for k, v in (f or {}).items() if k not in KEPT and not (k == 'post' and isinstance(v, dict))}
SETTLED_RIDS = 'SELECT ReviewId FROM kept WHERE TaskId=?'        # ...the reviews whose card is over (chatlog.keep), by column
def _kept(store, tid) -> dict:
    "{review id: what its settled card keeps (final)} on task `tid` - its chat's View, the one copy; one read for all of them."
    def read():
        try: rows = store._rows("SELECT View FROM chatlog WHERE TaskId=? AND Kind='card' AND View IS NOT NULL", (int(tid),))
        except Exception: return {}                   # ...a store with no chat log (MemoryStore): nothing is kept
        # ...a View kept before the view had its own `post` state held a post's card under that name: read as `card`
        old = lambda v: {**{k: x for k, x in v.items() if k != 'post'}, 'card': v['post']} if isinstance(v.get('post'), dict) else v
        return {int(k): old(v) for r in rows for k, v in json.loads(r['View']).items()}
    return cq.fresh(store, ('kept', int(tid)), read) if tid else {}
def kept(store, tid) -> dict:
    "{review id: its settled view} of every card task `tid`'s chat holds settled (settle)."
    return {k: shown(v) for k, v in _kept(store, tid).items()}
def kept_rows(store, tid) -> list:
    "Every review of task `tid` whose card settled, as it settled (its View's `row`), with its view: the page draws these, never the review."
    return [{**v['row'], 'view': shown(v)} for v in _kept(store, tid).values() if v.get('row')]
def bare(r: dict) -> dict:
    "Review row `r` with a field that holds nothing (none, '', 0) left out - as a chat's card carries it (chatlog._serve)."
    return {k: x for k, x in r.items() if x not in (None, '', 0)}


# A POST'S CARD (a tool a catalogue card declares an action view for - a post, a tracker comment: connectorcatalog.action_for): what ActionCard
# draws - its words, who it goes out as, the network - kept with its view once it settled, read off its review only while it is live
def post(store, r: dict) -> dict | None:
    from . import connectorcatalog as cat, outbound
    from .proposals import POSTS, retryable
    if r.get('Kind') != 'action': return None
    try: p = json.loads(r.get('FinalText') or r.get('DraftText') or '{}')
    except ValueError: return None
    if not isinstance(p, dict) or p.get('action') != 'run_tool' or not (act := cat.action_for(p.get('type'), p)): return None
    c = store.get_connector(int(p['connector_id'])) if str(p.get('connector_id') or '').isdigit() else None
    try: who = json.loads((c or {}).get('ConfigJson') or '{}').get('member_name') or ''
    except ValueError: who = ''
    again, title = retryable(store, r), (cat.by_type(act['card']) or {}).get('title') or act['card']
    # ...WHO IT GOES OUT AS, never the network again (walk 28: "X (Twitter) · X" - the card's own default name stood where a person belongs)
    name = str((c or {}).get('Name') or '')
    return {**{k: r.get(k) for k in ('ReviewId', 'Status', 'CreatedAt', 'DecidedAt', 'Reason', 'OwnerEdit', 'Versions')}, **settled_cols(r), 'post': p,
            'ActRetry': 1 if again else None, 'network': POSTS.get(p['type']) or title,
            'as': who or (name if name.casefold() not in (title.casefold(), str(act['card']).casefold()) else ''),
            # ...a failed one whose connection refused it draws its Connect beside its Try again (verdicts: the act's 401)
            'connect': outbound.review_connect(store, r) if r.get('Status') == 'pending' or again else None}
def posts(store, tid) -> list:
    """Every post's card on task `tid`, oldest first, each with its `view`: one settled as its chat keeps it, one live from its review - only
    the reviews of cards not over are read."""
    tid = int(tid)
    live = [{**c, 'view': view(store, r)} for r in store._rows(f"SELECT * FROM review WHERE TaskId=? AND Kind='action' AND ReviewId NOT IN ({SETTLED_RIDS}) "
                                                               "ORDER BY ReviewId", (tid, tid)) if (c := post(store, r))]
    return sorted([*({**c, 'view': shown(v)} for v in _kept(store, tid).values() if (c := kept_card(v))), *live], key=lambda c: c['ReviewId'])


def view_set(store, rows: list) -> dict:
    "A card of many rows (a bulk card, a set under tabs): {state: the card's, rows: {review id: view}} - each row as it stands, never one for all."
    rows = [r for r in rows if r]
    if not rows: return {'state': '', 'rows': {}}
    off = store.off_table(rows[0]['TaskId']) if rows[0].get('TaskId') else set()
    return {'state': _of(store, rows)['state'], 'rows': {r['ReviewId']: view(store, r, off) for r in rows}}


def views(store, rows: list, past=(), q: dict = None) -> list:
    """Review rows, each with its `view` beside its raw fields - what the server sends wherever it sends review rows. -> the same list. `past`:
    rows the chat has moved past, greyed from this read on as they will read once its agent hears it (proposals.written_past). `q`: the task's
    line (cardqueue.state) where the caller read it already - its moved-past and queued rows are the task's off-table, never read again. A
    settled card's view is the one its chat keeps (kept), never worked out again."""
    from .proposals import SET_ASIDE
    offs = {int(rows[0]['TaskId']): set(q['past']) | set(q['queued'])} if q is not None and rows and rows[0].get('TaskId') else {}
    keeps = {}
    off = lambda t: offs[t] if t in offs else offs.setdefault(t, store.off_table(t) if t else set())
    keep = lambda t: keeps[t] if t in keeps else keeps.setdefault(t, kept(store, t))
    for r in rows or []:
        if not (r and r.get('ReviewId')): continue
        if r['ReviewId'] in past: r.update(Status='superseded', DecideNote=SET_ASIDE)
        r['view'] = keep(r.get('TaskId')).get(r['ReviewId']) or view(store, r, off(r.get('TaskId')))
    return rows


def _url(r: dict) -> str:
    got = cq._pressed(r).get('result')
    return str(got.get('url') or '') if isinstance(got, dict) else ''


def auto(r: dict) -> str:
    "Who pressed card `r` when he did not, and why - the record of its press for him (yolo.stamp); '' for his own press."
    try: a = json.loads(r.get('Auto') or 'null')
    except ValueError: return ''
    if not isinstance(a, dict): return ''
    why = str(a.get('why') or '').strip().rstrip('.')
    if a.get('by') == 'approved_before':
        from . import proposals
        if proposals._action(r) == 'shell_act': return 'Your earlier yes to this same command on this task'
        return 'You already approved this action on this task'
    if a.get('by') == 'like_before':
        return f"You approved this kind of thing in this chat: {why}" if a.get('yes') else f"Not covered by what you approved in this chat: {why}"    # ...the no: a card of before 2026-12-28
    if a.get('by') == 'repo_work': return 'Runs by itself: work on your repository that ships nothing yet'
    if a.get('by') == 'same_deploy': return 'Part of the deploy you approved'
    if a.get('by') == 'routine': return 'Approved automatically: the routine explicitly allows it'
    if a.get('yes') is False: return f"Waits for your press: {why}" if why else "Waits for your press"
    return f"Approved for you: {why}" if why else "Approved for you"


REPLACED_SAID = "Replaced by the agent's later reply"      # ...a draft a later turn's reply took the place of (wrapup.REPLACED)
def _aside(store, r: dict, mark: str) -> str:
    if mark == 'withdrawn': from .wrapup import REPLACED; return REPLACED_SAID if note(r) == REPLACED else ''
    if mark != 'aside': return ''
    from .proposals import passed_why
    return passed_why(store, r) or 'Greyed - the chat moved past it'


def on_row(store, tid) -> set:
    """WHAT WAITS ON HIS PRESS IN TASK `tid`'S CHAT: the review ids of its pending card row (cardrow.waiting - THE ONE STATE), cardqueue.LAND for the
    landing question's, empty where none waits. The header, the rail and the phone read WHETHER a card waits here; a review says only what it says."""
    from . import cardrow
    return _rids(c) if tid and (c := cardrow.waiting(store, int(tid))) else set()
def _rids(c: dict) -> set:
    if c['Key'].startswith('land:'): return {cq.LAND}
    return {int(x) for x in (json.loads(c['Body'] or '{}').get('rids') or [c['Key'][2:]]) if str(x).isdigit()}


def waiting_row(store, tid, kinds=()) -> dict | None:
    """THE NEWEST CARD THAT STANDS FOR HIS PRESS ON TASK `tid` - the review row (its words, its kind) of the card that waits in its chat (on_row),
    or None: one kept behind another or passed by the chat has no pending row. `kinds` narrows it (('draft', 'draft_reply'): the reply)."""
    rs = [r for i in sorted(on_row(store, tid) - {cq.LAND}, reverse=True) if (r := store.get_review(i)) and r['Status'] == 'pending']
    return next((r for r in rs if not kinds or r['Kind'] in kinds), None)


def press(store, cid, verb: str, text: str = None, **kw) -> dict:
    """THE ONE PRESS ROAD for every card, wherever it was pressed - {'ok', 'did', 'out'}. A review goes through the desk's own door
    (server.decide: the thread that moved stops it, verdicts.decide does it); a question by its own name (workerstate.ask_id) to its agent. A
    card no longer his to press is said as what became of it, and nothing is pressed."""
    cid = str(cid)
    if cid.isdigit() or cid.startswith('rv'): return _press_review(store, int(cid.lstrip('rv')), verb, text, **kw)
    kind, _, rest = cid.partition(':')
    if kind == 'ask':
        from . import general, workerstate
        tid, _, target = rest.partition(':')
        try: out = general.to_agent(store, int(tid), text or '', kw.get('actor') or 'owner', frm='owner', target=target, wait=False)
        except ValueError as e: return {'ok': False, 'did': f'Not answered - {e}.', 'out': {}}
        ok = workerstate.accepted(out)
        return {'ok': ok, 'did': ('On its way to the agent.' if out.get('state') == 'sending' else 'Told the agent.') if ok else f"Not answered - {out.get('why') or out.get('state') or 'it did not reach the agent'}.", 'out': out}
    return {'ok': False, 'out': {}, 'did': {'land': 'The landing question is answered on the task page - its own buttons say where the work goes.',
                                            'trust': 'Nothing waits but Trust: press Trust on the task, and its agent starts.'}.get(kind, 'No card of that name.')}


def _press_review(store, rid: int, verb: str, text: str = None, **kw) -> dict:
    from fastapi import HTTPException
    from . import server
    rv = store.get_review(rid) or {}
    c = of_review(store, rv) if rv else None
    if not c: return {'ok': False, 'did': 'No card of that name - nothing was pressed.', 'out': {}}
    if c['state'] != 'pending': return {'ok': False, 'did': f"That card is not waiting any more ({did(store, c) or c['state']}) - nothing was pressed.", 'out': {}}
    try: out = server.press_review(store, rid, server.DecideBody(verb=verb, final_text=text, **{k: v for k, v in kw.items() if k != 'actor'}))
    except HTTPException as e: return {'ok': False, 'did': f'Not done - {e.detail}. Nothing went.', 'out': {}}
    if out.get('stale') or out.get('send_error') or not out.get('ok', True):
        return {'ok': False, 'did': f"Not sent - {out.get('send_error') or 'it did not go'}", 'out': out}
    now = of_review(store, store.get_review(rid) or rv)
    # ...a door that answered for a row that has not moved (a press still settling) is said by the press that was made
    return {'ok': True, 'did': did(store, now if now['state'] != 'pending' else {**now, 'error': ''}, verb), 'out': out}


def settled(store, tid, since: str = '') -> list:
    """The cards on task `tid` settled since `since` (a stored time), oldest first - each with its state and what the press did (`did`): what
    an agent's events say of the presses since its cursor."""
    rows = store._rows("SELECT * FROM review WHERE TaskId=? AND Status NOT IN ('pending','held') AND DecidedAt>? ORDER BY DecidedAt, ReviewId",
                       (int(tid), str(since or '')))
    return [{**c, 'did': did(store, c)} for c in (of_review(store, r) for r in rows if cq.in_line({**r, 'Status': 'pending', 'DecideNote': None}))]


# THE AGENT'S OWN STEP AFTER HIS PRESS, AS IT SAID IT RAISING THE CARD (`then`): kept on the card's record, and no more - no press wakes its agent
# for it (the owner, 2026-12-09): a call that waits at its card goes on with the press as its answer, in its own turn
def then_of(c) -> str:
    "The agent's own step after his press on card `c` - a review row (NextStep) or the landing question's proposal (then) - '' for none."
    return ' '.join(str((c or {}).get('NextStep') or (c or {}).get('then') or '').split())




# WHAT A CARD'S WORDS SAY ABOUT HIM RESTS ON SOMETHING HE CAN SEE (the replays, 2026-12-09: drafting posts in his voice, the agent wrote "I run IT"
# from nothing it was given, and wrote of a video it never opened). Which words are a claim about him is the agent's to say, in the call's own
# `sources`; what each rests on is read here off records: a message on this task, a line of what it was handed about him (memory.of_task, SOUL,
# JOB, About you), or a file its own tool calls on this task opened (the chat's steps). One resting on nothing - a file it never opened
# included - is kept unbacked, drawn so on the card; never refused.
_MID = re.compile(r'\[?m(\d+)\]?', re.I)
_PATHY = re.compile(r'[/\\]|\.\w{1,5}$')
def _flat(x) -> str: return ' '.join(str(x or '').split()).casefold()
def opened(store, tid) -> list:
    "Every file a tool call of task `tid`'s agent named and that did not fail - its own record of steps (chatlog) - and each command it ran."
    out = []
    for r in store._rows("SELECT Body FROM chatlog WHERE TaskId=? AND Kind='step'", (int(tid),)):
        try: b = json.loads(r['Body'] or '{}')
        except ValueError: continue
        if b.get('k') != 'tool' or b.get('status') == 'failed': continue
        a = b.get('args') if isinstance(b.get('args'), dict) else {}
        out += [str(x) for x in (b.get('file'), *(b.get('paths') or ()), *(a.get(k) for k in ('file_path', 'path', 'filePath', 'absolute_path', 'file', 'url')),
                                 a.get('command') if isinstance(a.get('command'), str) else ' '.join(a.get('command') or ())) if x]
    return out
# A FACT GOES ON THE CARD, NEVER IN A REFUSAL (audit-in-the-way, deletion 4): what Taskuary knows that might change his press - another task
# owes them too, nobody reads that inbox, the letter keeps a blank - is said where he presses, after the card's heading, and the agent is told
# the same lines in its answer. The card still waits for his press; the fact only informs it.
FACT = ' · '
def fact(store, rid, *lines, drawn=True) -> dict:
    """Put each true line on card `rid` once, after its heading; {'on_card': [lines]} for the agent's answer ({} for none). `drawn=False`: a
    line for its agent only - what Taskuary changed of what the agent gave, which the card already shows as it now stands."""
    ls = [w for w in (' '.join(str(x or '').split()) for x in lines) if w]
    if not ls or not rid: return {}
    r = store.get_review(rid) or {}; was = str(r.get('Reason') or '')
    if (add := [w for w in ls if w not in was and w not in facts(store, rid)]):
        if drawn: store.update_review_reason(rid, was + ''.join(FACT + w for w in add))
        # ...kept by line, with the revision it was said of, so every answer of the card's call reads them back whole (facts)
        store.audit('review', int(rid), FACTS, 'taskuary', 'system', {'lines': add, 'rev': hashlib.sha256(str(r.get('DraftText') or '').encode()).hexdigest()[:16]})
    return {'on_card': ls}
FACTS = 'card_fact'
def facts(store, rid) -> list:
    "The true lines `fact` put on card `rid`, in order - what its call's every answer says beside what came of it (agenttools.came, bulkcard.answer)."
    return [w for a in store._rows("SELECT Detail FROM audit WHERE EntityType='review' AND EntityId=? AND Action=? ORDER BY Id", (int(rid), FACTS))
            for w in (json.loads(a['Detail'] or '{}').get('lines') or ())]
def sources_of(store, tid, given) -> list:
    """[{claim, on, backed}] of a card call's `sources`, each checked against the records - a file not opened here is unbacked."""
    from .brief import background
    from . import memory
    items = [x if isinstance(x, dict) else {'claim': x} for x in (given if isinstance(given, list) else [given] if given else [])]
    known, seen, out = None, None, []
    for x in items:
        claim, on = ' '.join(str(x.get('claim') or '').split()), ' '.join(str(x.get('on') or x.get('from') or '').split())
        if not claim: continue
        if (m := _MID.fullmatch(on)): backed = (store.get_message(int(m[1])) or {}).get('TaskId') == int(tid)
        elif on and _PATHY.search(on):
            seen = opened(store, tid) if seen is None else seen
            f, ps = on.replace('\\', '/').rstrip('/'), {t.rstrip('/') for p in seen for t in re.split(r'[\s"\'<>|;]+', p.replace('\\', '/')) if t}
            backed = any(t == f or t.endswith('/' + f) or ('/' in t or '.' in t) and f.endswith('/' + t) for t in ps)
        else:
            known = _flat(memory.of_task(store, tid) + '\n' + background(store)) if known is None else known
            backed = bool(on) and _flat(on) in known
        out.append({'claim': claim, 'on': on, 'backed': backed})
    return out
def _standing(store, tid) -> tuple:
    from . import landing
    rows = store._rows("SELECT ReviewId, DraftText, DraftAt FROM review WHERE TaskId=? AND Status IN ('pending','held')", (int(tid),))
    return {r['ReviewId']: (r['DraftText'], r['DraftAt']) for r in rows}, landing.record(store, int(tid)).get('proposal')


@contextmanager
def raising(store, tid, then, todo=None, sources=None):
    """Run a call that raises cards on task `tid`: each card it raised or rewrote keeps `then` - none clears it, the newest raise speaks - the
    landing question's too, on its record (then_of). `todo`: the task's to-do those cards do (went).
    `sources`: what its words' claims about him rest on (sources_of), kept on each
    card it raised."""
    from . import chatlog, landing
    was = _standing(store, tid)
    with chatlog.filing(store, tid):
        yield
        now = _standing(store, tid)
        for rid in [k for k, v in now[0].items() if was[0].get(k) != v] if sources else (): store.set_review_sources(rid, json.dumps(sources))
    then = ' '.join(str(then or '').split())
    todo = next((i['id'] for i in store.task_checklist(int(tid)) if str(todo or '').strip().strip('[]') == i['id']), None)
    for rid in [k for k, v in now[0].items() if was[0].get(k) != v]:
        # ...a card Taskuary raised in the call's place comes with its own next act - the call itself, once his press opens the way
        # (workstreams.move_card) - and keeps it: cleared here, his Approve moved the task and woke nobody, the email owed (walk 25)
        if rid not in was[0] and then_of(store.get_review(rid)): continue
        store.set_review_next_step(rid, then)
        if todo: store.audit('review', rid, FULFILS, 'agent', 'agent', {'todo': todo})
    if now[1] and now[1] != was[1]: landing.keep(store, int(tid), 'then', then)


# THE PRESS'S RECORD IS TASKUARY'S, NEVER A TURN OF THE AGENT'S (the owner: "wake only for a real next step"; walk 22, 2026-11-25: every card
# carried `then: "mark the to-do complete"`, so every Send woke its agent to tick a box and say under the card what the card already said).
# A card names the to-do it does as it is raised (`todo`, raising); the to-do is ticked by plain code once every card raised for it has gone -
# every kind of card, by the one door a press that went passes (verdicts.decide; cardqueue.done for an act handed to the browser)
FULFILS = 'fulfils'
def _todos(store, rid, named: bool = False) -> set:
    "The to-dos review `rid` does; `named`: those its own call named (`todo`), never one ticked beside it (tie)."
    out = set()
    for r in store.list_audit('review', int(rid)):
        if r.get('Action') != FULFILS: continue
        try: d = r['Detail'] if isinstance(r.get('Detail'), dict) else json.loads(r.get('Detail') or '{}')
        except ValueError: d = {}
        if d.get('todo') and not (named and d.get('beside')): out.add(str(d['todo']))
    return out


# ...AND A TICK MADE BESIDE A CARD THAT WAITS IS THAT CARD'S (the card-tool design, 2026-11-27, the owner's OK; walks 25-26: an agent raised the
# post and ticked "post on X" at once, and the task read done while nothing had gone): ticked by `went` as that card's press goes, never by his
# no. ONE card, not the turn's every card (a turn of two letters: his no on one and Send on the other ticked it) - the one whose `todo` names
# it, else the newest raised beside it (with its bulk rows, one card)
def tie(store, tid, todo: str) -> list:
    """The card a call of the agent's raised on task `tid` (cardrow.ASKED) that still waits and does to-do `todo`: its rows' ids, [] for none. The one that
    names it, whichever turn raised it - a turn begun after its card (a restart, a dropped connection) ticked at once; one that names none does only what
    is ticked in its own turn (conversation.turn_mark, kept as it was raised): an old letter held every later tick, and ticked it as it went. One that names
    another to-do does that."""
    from . import cardrow, conversation
    calls = store._rows("SELECT Detail FROM audit WHERE EntityType='task' AND EntityId=? AND Action=?", (int(tid), cardrow.ASKED))
    mine = {rid: d.get('turn') for r in calls for d in [json.loads(r['Detail'])] for rid in d['rids']}
    rows = [r for r in store._rows("SELECT ReviewId, Batch FROM review WHERE TaskId=? AND Status IN ('pending','held') ORDER BY ReviewId", (int(tid),)) if r['ReviewId'] in mine]
    if own := [r['ReviewId'] for r in rows if todo in _todos(store, r['ReviewId'])]: return own
    now = conversation.turn_mark(store, tid)
    rows = [r for r in rows if mine[r['ReviewId']] == now and not _todos(store, r['ReviewId'], named=True)]; last = rows[-1] if rows else {}
    rids = [r['ReviewId'] for r in rows if r is last or (last.get('Batch') and r['Batch'] == last['Batch'])]
    for rid in rids: store.audit('review', rid, FULFILS, 'agent', 'agent', {'todo': todo, 'beside': True})
    return rids


def went(store, rv: dict) -> list:
    "His press on review `rv` went: -> the to-dos ticked, each one this card does with no other card for it still waiting or under way."
    tid, mine = rv.get('TaskId'), _todos(store, rv['ReviewId']) if rv.get('ReviewId') else set()
    # Both callers pass the pre-press row. Only the persisted result can complete its checklist item.
    if not (tid and mine) or result_state(store.get_review(rv['ReviewId']) or {}) != 'done': return []
    open_ = [r for r in store._rows("SELECT * FROM review WHERE TaskId=? AND ReviewId<>? AND Status IN ('pending','held','approved','edited')", (int(tid), rv['ReviewId']))
             if r['Status'] in ('pending', 'held') or cq.handed(r) or uncertain(r)]
    left = set().union(*(_todos(store, r['ReviewId']) for r in open_)) if open_ else set()
    return [t for t in sorted(mine - left) if store.tick_checklist_item(int(tid), t, True, 'taskuary')]
