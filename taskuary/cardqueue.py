"""THE CARDS ON A TASK, AS THEY STAND (the owner, 2026-12-01: "just cards should show where the agent needs the user" - "for action cards or
approval cards it can hold up writing until that's clear then move on" - "dont' hide things from the user"). Every card on a task - a reply or
an email to Send, an act to Approve (a push, a PR, a post, a SQL write, a held step), a calendar answer, the landing question - stands where it
was raised, each with its own press. The call that raised it is held at it (presswait), and every card queues (state - the owner, 2026-12-02:
"never 2 cards waiting"): one waits on his screen, the next is kept and drawn at the foot once it is settled. A card his press handed to the agent is the agent's to finish (handed);
the agent hears a press through the call held at its card, or - that call gone - by one wake with what came of it (verdicts.told).
HIS NO NEVER WAKES IT (the owner, 2026-11-26): it is recorded on its card and is that card's event
(events.card), told as his own with the agent's next turn. A press never sends or closes another card; nothing goes without its own press.

Plain code, read wherever a card is drawn, listed or told: the chat's list (chatlog.advance), the page's detail (server.task_detail), what
waits on the owner (card.waiting), and what its agent hears (agenttools, events.py, verdicts.told)."""
import json, time, weakref
from . import cardrow

LAND = 'land'                   # the landing question (landing.record): a card with no review row
FRESH = 1.0                     # seconds one read of a task's line serves the reads beside it, while nothing was written


# ...ONE READ OF A PAGE ASKS IT ONCE (tests/test_big_task_opens_fast: the task's open, its state, what waits on him and its pill each asked
# the line again): kept for a second, and only while this store has written nothing since - and nothing to a card's own tables by ANY road
# (the closing walk, 2026-12-06: a card settled through chatlog.keep's own statements, which never moved the store's _exec count, and the
# task's next reads held its settled cards as they were before it - the card he pressed was in none of them for 3.3 s)
CARD_TABLES = ('kept', 'review')
_SEEN: dict = {}
def fresh(store, key, fn):
    w = getattr(store, '_writes', None)
    if w is None: return fn()
    if hasattr(cx := getattr(store, 'cx', None), 'read_gen'): w = (w, cx.read_gen(CARD_TABLES))
    k, now = (id(store), key), time.monotonic()
    # ...and only for this very store: a store gone and a new one at its address (a test's) is another store
    if (got := _SEEN.get(k)) and got[3]() is store and got[0] == w and now - got[1] < FRESH: return got[2]
    if len(_SEEN) > 512: _SEEN.clear()
    # ...kept from when it was READ, not asked: a read longer than FRESH (a 1,500-line chat) was stale as it landed and read again by every caller
    v = fn(); _SEEN[k] = (w, time.monotonic(), v, weakref.ref(store)); return v


def unkeep(store, key) -> None: _SEEN.pop((id(store), key), None)          # ...a read that failed is no answer to the next one
def moved(store) -> None:
    """What a task's reads stand on moved outside the store's tables (a start in flight: turnend._BEHIND): what fresh kept for this store goes. A
    read once wrote (origin's hold, a task's workstream) and so let it go; no read writes now (the owner, 2026-12-09), so the move says so itself."""
    for k in [k for k in _SEEN if k[0] == id(store)]: _SEEN.pop(k, None)


def _p(r) -> dict:
    try: d = json.loads(r.get('DraftText') or '{}') or {}
    except (TypeError, ValueError): d = {}
    return d if isinstance(d, dict) else {}


def _pressed(r) -> dict:
    "An act as he pressed it (its FinalText: what went, or what failed with his words on it) - {} for one not pressed."
    try: d = json.loads(r.get('FinalText') or '{}') or {}
    except (TypeError, ValueError): d = {}
    return d if isinstance(d, dict) else {}


# WHERE A POST HE PRESSED FOR THE BROWSER STANDS IS ONE COLUMN, review.Post - THE ONLY STORE OF IT (design-gaps 9: it was four keys of its
# FinalText's result, found by LIKE): handing (pressed, its agent not told yet) | posting (Taskuary puts it up on its card, sitepost) | handed
# (its agent has it) | unconfirmed (its Post ran, not yet seen on the site) - these four are out, not done (OUT) - then posted, or done (an act
# its agent finished, `done`) - or not_seen: its Post ran, the turn that had it ended, and the site never showed it (unfinished): Not confirmed,
# Check lit, never posted and never a second Post. One writer each step (store.decide_review / review_result / review_post), every reader below.
HANDING, POSTING, HANDED, UNCONFIRMED, NOT_SEEN, DONE = 'handing', 'posting', 'handed', 'unconfirmed', 'not_seen', 'done'
OUT = (HANDING, POSTING, HANDED, UNCONFIRMED)
def handed(r: dict) -> bool:
    """PRESSED IS NOT DONE (walk 6, 2026-11-23: Post via the browser on a LinkedIn card approved it, and its agent was told "Done 7:31 AM: post to
    LinkedIn" in the very message asking it to go and post it; the X card came forward as if it had gone, and the Assistant's list of what
    waits left it out). THE ONE STATE of a press that handed its act to the agent to do - pressed, not yet done - read by the line (the next
    card waits behind it), the agent's screen fact and what the Assistant says a task holds (card.lines). Cleared by its real
    result (done)."""
    return r.get('Kind') == 'action' and r.get('Status') in ('approved', 'edited') and r.get('Post') in OUT


def done(store, tid: int, said: str, *, rid=None) -> list:
    """The act a press handed to the agent, done: its own final press ran (browsergate.perform) - the oldest handed card on task `tid` settles
    with `said` as its result (_settle), and the line moves on. -> its review id, or []."""
    r = in_flight(store, tid)
    if rid is not None and (not r or r['ReviewId'] != rid): return []
    return [r['ReviewId']] if r and _settle(store, r, {**(_pressed(r).get('result') or {}), 'done': str(said or 'done')}, post=DONE) else []


def posting(r: dict) -> bool:
    "Is Taskuary putting this post up on its card now (sitepost) - his press under way, its agent not handed it?"
    return handed(r) and r.get('Post') == POSTING
def post_state(r: dict) -> str:
    """Where a post he pressed for the browser stands, as a state every surface draws by (card.view `post`) - never read off a sentence:
    posting (Taskuary puts it up on its card) | handing | handed (its agent has it) | unconfirmed (sent, not yet seen) | posted - else ''."""
    return POSTED if posted(r) else r['Post'] if handed(r) or r.get('Post') == NOT_SEEN else ''


# WHAT CAME OF A POST IS KEPT ON THE TAB THAT HOLDS ITS WORDS, WHICHEVER ROAD PUT IT UP (his live app, 2026-12-02: a Reddit tab read "the agent
# stopped without finishing it" while that very post stood on the site): his press's own Post on the card (sitepost), the agent's act his press
# covered (browsergate.after), or a later act of the agent's he approved (browsergate.perform) - its link, and whether its picture went with it
POSTED = 'posted'
def posted(r: dict) -> dict:
    "What became of post `r` that went up on its site, as went_up keeps it ({url, picture, ...}) - {} for any other card."
    g = _pressed(r).get('result') if r and r.get('Post') == POSTED else None
    return g if isinstance(g, dict) else {}
def went_up(store, r: dict, url: str = '', picture=None, seen: bool = True) -> bool:
    """THE ONE WRITER OF WHAT CAME OF A POST'S SEND, whichever road sent it (sitepost, browsergate.went). Post `r`, a card he pressed, is up on its
    site: its result says so - `url` its link where the page gave one, `picture` whether its picture went with it (None: nobody saw) - and its
    card reads done, whatever it read before (handed, failed). `seen` False: its Post was sent and its words left the composer, but the page
    does not show it - `acted`, still handed, and its agent's check settles it (unfinished). -> True where written."""
    if not r or posted(r) or not seen and not handed(r): return False
    p = _pressed(r) or _p(r)
    more = {**({'url': url} if url else {}), **({'picture': bool(picture)} if picture is not None and p.get('image') else {})}
    if not seen: return store.review_result(r['ReviewId'], json.dumps({**p, 'result': {**(p.get('result') or {}), **more}}), post=UNCONFIRMED)
    got = {k: v for k, v in (p.get('result') or {}).items() if k not in ('signin', 'left')}
    from .card import went_said
    # ...WHAT WAS SEEN IS THE CARD'S OWN, by its id and the words he approved (design rule 1: identity, never a match)
    return _settle(store, r, {**got, **went_result(url, picture if p.get('image') else None), 'review': int(r['ReviewId']), 'approved': approved(p)},
                   lambda: went_said(store, r, {**got, **more}), post=POSTED)
def approved(p: dict) -> str:
    "The revision of a post he pressed: a print of exactly what his press approved - its words, its title, its picture's name."
    import hashlib
    return hashlib.sha256(json.dumps([str(p.get(k) or '') for k in ('text', 'body', 'title', 'image')]).encode()).hexdigest()[:16]
def went_result(url: str = '', picture=None, image: str = '') -> dict:
    "What a post that went up keeps on its card, whichever road put it up: posted, its link, whether its picture went (None: not known), its file."
    return {'done': POSTED, **({'url': url} if url else {}), **({'picture': bool(picture)} if picture is not None else {}),
            **({'image': image} if image else {})}
def _settle(store, r: dict, result: dict, said=None, post: str = DONE) -> bool:
    """THE ONE SETTLE OF WHAT CAME OF A PRESS HANDED ON (done, went_up): `result` - and WHEN it went, by the clock it went on, never his press's
    (walk 27: "Done 9:11 PM" for a post the site took at 9:14) - on its card, on the record (ledger.py), the to-do it does ticked (card.went)
    and a step held on its road that it went without over with it (finished_without). A card already over is never rewritten: what came of it
    is a new line, `said()` (chatlog.went) - read in the write's own lock, so the chat's worker settles the card before it (a line) or after
    it (on the card), never both and never neither (the code judge, 2026-12-03: 0 or 1 notes by the race). -> True where written."""
    from . import card, chatlog, ledger
    from .browsergate import OVERCOME
    from .proposals import finished_without
    rid, p = r['ReviewId'], _pressed(r) or _p(r)
    final = json.dumps({**p, 'result': {**result, 'at': time.strftime('%Y-%m-%d %H:%M:%S')}})
    with store.lock:
        over = bool(store._one('SELECT 1 AS x FROM kept WHERE ReviewId=?', (int(rid),)))
        if not (store.review_result(rid, final, post) or store.review_overcome(rid, final, OVERCOME, post)): return False
    ledger.went(store, rid); card.went(store, r); finished_without(store, int(r['TaskId']), rid)
    if over and said: chatlog.went(store, int(r['TaskId']), rid, said())
    return True


def step(u: dict) -> dict | None:
    """THE STEP OF A HANDED CARD'S BROWSER ROAD THAT WAITS FOR HIS PRESS (walk 22, 2026-11-25: the final Post on X was held, joined to the X card
    he had pressed, and drawn nowhere - both agents said a card waited): that card's own next press, drawn on it - the newest held, or None.
    ON WHICHEVER ROW OF THE CARD HE PRESSED (walk 25, 2026-11-26: a sign-in on one tab of a set stood behind the set, for good)."""
    cards = {r['ReviewId'] for r in u.get('rows') or [] if handed(r)}
    return next((r for r in reversed(_waits(u)) if _p(r).get('card') in cards), None)


def step_says(sp: dict) -> str:
    "A held step in words, with what its page holds for it to send (browsergate.held_says) - one sentence for his card and for its agent."
    from .browsergate import held_says
    return held_says(_p(sp))


def in_flight(store, tid: int) -> dict | None:
    "The act on task `tid` a press handed to its agent and that is not done yet - the oldest one, as `done` settles them - or None."
    return next((r for r in store._rows("SELECT * FROM review WHERE TaskId=? AND Kind='action' AND Status IN ('approved','edited') ORDER BY ReviewId",
                                        (int(tid),)) if handed(r)), None)


def obsolete_read(store, tid, review) -> bool:
    """Hide obsolete requests to read an already allowed folder. Keep successful approvals in the history."""
    from . import readgate
    from .readonce import kept
    # ...once a page read for each card: a task's open asked it of every card three times over (its reviews, the line, the chat's pass)
    return (bool(tid) and review['Kind'] == 'action' and review['Status'] not in ('approved', 'edited')
            and kept(('obsolete_read', id(store), review['ReviewId'], review.get('DraftText')), lambda: readgate.opened(store, tid, _p(review))))


def in_line(r: dict) -> bool:
    """A card of the line: one the owner presses - the agent's, triage's, Taskuary's own close-out and skill, a routine's step and an email he
    wrote himself alike (his live app, 2026-11-23: the skill stood outside the line, so the email in front of it thought nothing waited behind
    and offered Send and close; the owner, 2026-12-02: "everything should queue"). Never one nobody has written (a reply owed, a to-do's email):
    that is no card yet."""
    from .conversation import unwritten
    from .proposals import passed
    if passed(r) or unwritten(r): return False
    return r['Kind'] != 'slot' or bool(str(r.get('DraftText') or '').strip())


def _closeout(r) -> bool:
    from .proposals import CLOSEOUT
    return r.get('Kind') == 'action' and (bool((p := _p(r)).get('closeout')) or p.get('action') in CLOSEOUT)


def _turn(r) -> str:
    """A turn's held steps are one card (heldGroups on the page), and so are the rows of a bulk card (bulkcard.py, its Batch): the key they
    share - a review's own id for any other card."""
    if r.get('Batch'): return f"b:{r['Batch']}"
    p = _p(r) if r['Kind'] == 'action' else {}
    return f"{p.get('sid') or ''}|{p['turn']}|{p.get('where') or p.get('cwd') or ''}" if p.get('action') == 'shell_act' and p.get('turn') is not None else f"rv{r['ReviewId']}"


def _units(store, tid: int, past: set) -> list:
    "Every card of the line on task `tid`, waiting or settled, oldest first: [{'rids', 'at', 'done', 'rows'}] - the landing question among them."
    from .card import press_failed
    from .conversation import ep
    from .proposals import HELD_ACTS
    out, by, of = [], {}, {}
    # ...A STEP HELD WHILE A PRESSED ACT IS UNDER WAY IS THAT ACT'S OWN NEXT PRESS (his live app, 2026-11-23: Post via the browser on the X card, the
    # agent signed in and wrote the post, and the gate held its final Post - queued as a card of its own behind the Reddit and LinkedIn cards, so
    # Reddit stood in front, the browser said nothing waited on him, and the agent ended on "I'll bring you the link"): it is a row of the card
    # he pressed (its `card`, written as it was held - proposals.queue), drawn on that card (step) - one a card taken back or failed left
    # waiting stands as a card of its own. `of`: each row's card - a set's tab is a row of its Batch's card, and its step joins that card
    for r in store._rows("SELECT * FROM review WHERE TaskId=? ORDER BY ReviewId", (int(tid),)):
        if r['ReviewId'] in past or obsolete_read(store, tid, r): continue
        # ...and so is one naming a card that still waits unpressed (gap-review-3: the raise read it so, this rule not - one road now, of_another)
        if r['Kind'] == 'action' and (p := _p(r)).get('action') in HELD_ACTS and (c := of.get(p.get('card'))) and (
                r['Status'] != 'pending' or c[1]['Status'] in ('approved', 'edited') or c[1]['Status'] == 'pending' and not press_failed(c[1])):
            c[0]['rids'].append(r['ReviewId']); c[0]['rows'].append(r); continue
        # ...a settled one by what it was while it waited: its run tells how many came together ("2 of 3")
        if r['Status'] != 'pending' and not r.get('DecidedAt'): continue
        if not in_line(r if r['Status'] == 'pending' else {**r, 'Status': 'pending', 'DecideNote': None}): continue
        # ...and a step held after his press on its turn's card is the next card, never a row of the one he pressed (walk 30: a failed press,
        # the agent's step in its stead stacked on the failed card - heldGroups on the page, the same rule). A set's rows (its Batch) are raised
        # together in one call, before any press
        k = _turn(r)
        if k in by and (k.startswith('b:') or not any(x['Status'] != 'pending' and x.get('DecidedAt') and ep(x['DecidedAt']) <= ep(r['CreatedAt']) for x in by[k]['rows'])): u = by[k]
        else: u = by[k] = {'rids': [], 'rows': [], 'at': ep(r['CreatedAt'])}; out.append(u)
        u['rids'].append(r['ReviewId']); u['rows'].append(r); of[r['ReviewId']] = (u, r)
    # ...A CLOSE-OUT IS PRESSED WITH THE REPLY IT CLOSES (ReviewDecision's `closeout`): one card with it, after it - alone only with no reply
    reply = lambda u: any(r['Kind'] not in ('action', 'slot') and r['Status'] == 'pending' for r in u['rows'])
    for co in [u for u in out if all(_closeout(r) and r['Status'] == 'pending' for r in u['rows'])]:
        if (to := next((u for u in out if u is not co and reply(u)), None)):
            to['rids'] += co['rids']; to['rows'] += co['rows']; out.remove(co)
    for u in out: u['done'] = None if any(r['Status'] == 'pending' or handed(r) for r in u['rows']) else max(ep(r.get('DecidedAt')) for r in u['rows'])
    if (l := _land(store, tid)): out.append(l); out.sort(key=lambda u: u['at'])
    return out
def of_another(store, tid: int, rv: dict) -> bool:
    """Is review `rv` no card of its own in the line on task `tid` (_units, the one rule): a row drawn on another card - a step of the card he
    pressed, a command of a turn whose card waits, a close-out pressed with its reply, a tab of a set - or no card at all (a read the gate lets
    through now). The write that raises a card asks this (chatlog.raise_card), so it and the worker's pass never place a card two ways."""
    return next((u['rids'][0] != rv['ReviewId'] for u in _units(store, tid, set()) if rv['ReviewId'] in u['rids']), True)
def _land(store, tid: int) -> dict | None:
    "The landing question's unit on task `tid` (landing.record), where one was put and the chat has not moved past it."
    from . import landing
    from .conversation import ep
    from .proposals import moved_on
    rec = landing.record(store, int(tid)); q = rec.get('proposal') or {}
    if not (q.get('at') and not q.get('passed') and max(float(rec.get('moved') or 0), moved_on(store, int(tid))) <= ep(q['at'])): return None
    went = str((rec.get('landed') or {}).get('at') or '')
    return {'rids': [LAND], 'rows': [], 'at': ep(q.get('first') or q['at']), 'done': ep(went) if went >= q['at'] else None, 'how': q.get('how')}


# DOES ANYTHING ON THE TASK WAIT FOR HIS PRESS: what no turn of Taskuary's own starts under (general.to_agent) and no check-back speaks under
def holds(r: dict) -> bool:
    """DOES PENDING CARD `r` WAIT FOR A PRESS HE HAS NOT MADE - what holds its agent, read one way by its next call (agenttools.front) and by all that
    would wake it (row_over). One he pressed that did not go holds nothing (the owner, 2026-12-27: "failed cards used to always trigger the
    agent"): it stays his, with its error and its Try again, and its agent goes on."""
    from .card import press_failed
    return r.get('Status') == 'pending' and not press_failed(r)
def row_over(store, tid: int, but=()) -> bool:
    """Does nothing on task `tid` wait for his press (holds)? A card its press handed to the agent to do (handed) is the agent's now, not his, and one
    whose press runs now (verdicts.pressing) is that press's. `but`: the cards just pressed."""
    from .verdicts import pressing
    but = set((but,) if isinstance(but, int) else but or ())
    # ...no row of it pending and no landing question open: nothing to read the line for (the code judge, 2026-12-03: ~30 reads of every Send)
    if not any(r['ReviewId'] not in but for r in store._rows("SELECT ReviewId FROM review WHERE TaskId=? AND Status='pending'", (int(tid),))) \
            and ((l := _land(store, tid)) is None or l['done'] is not None):
        return True
    his = lambda r: holds(r) and not pressing(r['ReviewId']) and r['ReviewId'] not in but
    return not any(u['rids'] == [LAND] or any(map(his, _waits(u))) for u in state(store, tid)['units'])


def own(r: dict) -> bool:
    """Was card `r` raised by a call of its task's agent, read off its record: an act not a routine's run's (`flow_run`), words its agent wrote
    (wrapup.agent_drafted) - never triage's or his own reply, which no call ever waited at."""
    from .wrapup import agent_drafted
    return '"flow_run"' not in str(r.get('DraftText') or '') if r.get('Kind') == 'action' else agent_drafted(r)


def called(store, r: dict) -> str:
    "Card `r` as its agent is told it and names it back: what it is, and a tab of a set by its tab as well - its tabs can read alike."
    w = what(store, {'rids': [r['ReviewId']], 'rows': [r]}, True)
    if not cardrow.tabs([r]): return w
    return w if (t := tab(store, r)).casefold() in w.casefold() else f'{w} (its {t} tab)'


# EVERY CARD QUEUES (the owner's written OK, 2026-12-02: "there should never be 2 cards (you can have tabs in one card) but never 2 cards
# waiting" - "Only one action card waits on screen. The second is kept (never lost) and appears at the bottom the moment the first is pressed or
# dismissed" - "everything should queue"): whatever road raised it - a held call, a session at rest, run_system, a routine's step, a restart -
# a card of the line is a unit here, and only the head is on his screen. The rest wait behind it, in the order raised, each drawn at the foot of
# his chat as the one before it is settled. A held call waits at its card until it is the head and settled, so the road never notices
def state(store, tid: int) -> dict: return fresh(store, ('state', int(tid)), lambda: _once(_state, store, tid))
def _once(fn, *a):
    "fn(*a) as one read (readonce): what each card asks of its task - the held reads' roots (readgate.opened) - is read once for all of them."
    from .readonce import once
    with once(): return fn(*a)
def _state(store, tid: int) -> dict:
    """The cards on task `tid` that wait ('units', the head first, the landing question among them), the ones of them behind the head that are not
    on his screen yet ('queued': their review ids) and the cards the chat moved past ('past': proposals.written_past). The head is the one his
    chat already draws waiting - a card on his screen never goes back behind another - else the oldest."""
    from .proposals import written_past
    past = written_past(store, int(tid))
    units = _units(store, tid, past)
    waits = [u for u in units if u['done'] is None]
    checks = [r['ReviewId'] for u in units for r in u['rows'] if r.get('Post') == NOT_SEEN and r['Status'] in ('approved', 'edited')]
    # ...a card his press handed to the agent waits on the agent, not on him (handed): it holds nothing behind it
    his, drawn = [u for u in waits if u['rids'] == [LAND] or _waits(u)], {int(k[2:]) for k in _drawn_waiting(store, tid)}
    # ...nor does one whose press failed (holds): it stays on his screen with its error and its Try again, and the card its agent raised after it is
    # shown too - it was kept behind the failed one, on no screen, its call waiting for good (the loop audit, 2026-12-27)
    due = [u for u in his if u['rids'] == [LAND] or any(map(holds, _waits(u)))]
    shown = [u for u in due if u['rids'][0] in drawn and not handed(u['rows'][0])] or due[:1]      # ...a handed card drawn waited on the agent, not on him
    behind, tried = [u for u in due if u not in shown], [u for u in his if u not in due]      # ...`tried`: pressed and did not go - after the one still to press
    return {**({'checks': checks} if checks else {}), 'units': [u for u in waits if u not in behind + tried] + tried + behind, 'past': past, 'queued': {r for u in behind for r in u['rids']}}
def _drawn_waiting(store, tid: int) -> list:
    "The keys of the card rows his chat draws waiting on task `tid` (chatlog.advance): 'r:<review id>'."
    try: return [r['Key'] for r in store._rows("SELECT Key FROM chatlog WHERE TaskId=? AND Kind='card' AND State='pending' AND Key LIKE 'r:%' AND Key NOT LIKE 'r:%:%'", (int(tid),))
                 if r['Key'][2:].isdigit()]
    except Exception: return []                       # ...a store with no chat log (MemoryStore): nothing is drawn yet
def queued(store, tid: int) -> set: return state(store, tid)['queued']


# ...WHETHER A CARD WAITED BEHIND ANOTHER IS KEPT AS IT HAPPENS (chatlog.advance writes it the first time it finds the card queued): told after
# the fact from the times, a card raised and the one before it settled in the same second could not be told apart, and the record survives a restart
QUEUED = 'card_queued'
def keep_queued(store, q: dict) -> None:
    "Write down each card of state `q` now queued that was not already, with the card it waits behind."
    h = head(q)
    for rid in [r for r in q['queued'] if isinstance(r, int)]:
        if not store._one("SELECT 1 AS x FROM audit WHERE EntityType='review' AND EntityId=? AND Action=?", (rid, QUEUED)):
            store.audit('review', rid, QUEUED, 'taskuary', 'system', {'behind': (h or {}).get('rids', [None])[0]})
def waited(store, tid: int, rid: int) -> bool:
    """Did card `rid` of task `tid` wait behind another (keep_queued)? Come to the head, it is put at the chat's foot; settled while it waited
    (set aside, taken back, replaced), it is never drawn - it was never on his screen."""
    return bool(store._one("SELECT 1 AS x FROM audit WHERE EntityType='review' AND EntityId=? AND Action=? LIMIT 1", (int(rid), QUEUED)))


def head(q: dict) -> dict | None:
    "The card on his screen that the queue waits on (state `q`): the first that waits for his press and is not queued itself."
    return next((u for u in q['units'] if (u['rids'] == [LAND] or _waits(u)) and not set(u['rids']) & q['queued']), None)


# WHAT IS ONE CARD, AND WHAT IS A TAB (the owner, 2026-11-26, taking back 11-25's "a run of cards is one card with tabs" - a routine change and
# a post stood as two tabs of one card): THE AGENT'S CALL DECIDES, never a count and never what the cards are about.
# - separate calls are separate cards, one after another (each call held at its card until he settles it) - never tabs of one another;
# - ONE call carrying a set (`items`, bulkcard.py - its rows share a Batch) is ONE card: where the call gave `items` (one letter to many,
#   forty issues closed) the list card, one press doing them all with its progress on it; where they are DIFFERENT acts - the same post for
#   X, for Reddit and for LinkedIn - one card with a tab each (`sets`), each tab the card of its own act with its own press.
def sets(store, tid: int) -> dict:
    """{its Batch: [{'key', 'rid', 'name', 'done', 'no'}]} for each card on task `tid` that is a set under tabs (is_set), its tabs in the order
    they were raised (cardrow.tabs): `name` where it goes ('LinkedIn'), `done` once settled, `no` settled without going - his no, or a press that failed."""
    by = {}
    for r in store._rows('SELECT * FROM review WHERE TaskId=? AND Batch IS NOT NULL ORDER BY ReviewId', (int(tid),)): by.setdefault(r['Batch'], []).append(r)
    went = ('approved', 'edited', 'sent')
    return {k: [{'key': str(r['ReviewId']), 'rid': r['ReviewId'], 'name': tab(store, r), 'done': r['Status'] != 'pending' and not handed(r),
                 **({'no': True} if r['Status'] not in ('pending', *went) else {})} for r in rs] for k, rs in by.items() if cardrow.tabs(rs)}


# AN ACT THAT NEEDS ITS AGENT AFTER HIS PRESS IS ALWAYS ITS OWN CARD (the owner's written OK, 2026-12-04: "logic is more general. If it needs
# agent to be triggered after you hit post then it has to be separate"; before it: "If you can post from the card through the connection card you
# can combine them. If through browser it should do it one at a time as separate cards"). An act whose press finishes on its card - a connected
# network's post, an email, anything its connection does at his press - may share a card (a set's tabs, a list's items); one whose press hands
# the agent the rest - a post through the browser, a step held on a page or in the agent's browser - never does (agenttools._many splits there)
def needs_agent(store, p: dict) -> bool:
    "Does his press on act `p` (a proposal as it is filed: its `action`, `type`) need its agent to carry on after it? Read off the road its card picks."
    from .proposals import HELD_ACTS, is_post
    p = p if isinstance(p, dict) else {}
    # ...a command his press itself runs (shellgate.perform: no call waits on it, propose's `command`) finishes on its card, as a connection's act does
    if p.get('action') in HELD_ACTS: return p['action'] != 'shell_act' or bool(p.get('wait'))
    if not is_post(p): return False
    from .connectorcatalog import action_for
    from .outbound import connect_fix
    return bool(connect_fix(store, (action_for(p['type']) or {}).get('card')))
def turn_over(store, tid: int, ended: bool = False) -> None:
    """Task `tid`'s agent's turn is over: what it was handed and left unfinished fails on its card (unfinished). `ended`: its run is over
    (failed, stopped) - nothing of it will hear a press not yet told either."""
    unfinished(store, tid, ended)
# NEVER HANDED AND LEFT HANGING (the owner, 2026-12-02: "Never leave user hanging.."; his live task: the agent ended its turn over a post it was
# handed and had not put up, its "attach the video, then press Post" a quiet line - the header read "agent done" and nothing was lit)
UNFINISHED = 'the agent stopped without finishing it - Try again, or put it up yourself in the browser pane'
def unfinished(store, tid: int, ended: bool = False) -> list:
    """Each card on task `tid` his press handed to its agent - told of it (or its run `ended`: a start that failed told it nothing), and no
    step of it waiting on him - that its turn ended with not done: failed on its card, with why and Try again lit (proposals.retryable), so
    the task waits on him. -> their ids."""
    from .proposals import FAILED_NOTE
    steps = {_p(r).get('card') for r in store._rows("SELECT * FROM review WHERE TaskId=? AND Status IN ('pending','held')", (int(tid),))}
    out = []
    for r in store._rows("SELECT * FROM review WHERE TaskId=? AND Kind='action' AND Status IN ('approved','edited') ORDER BY ReviewId", (int(tid),)):
        if not handed(r) or posting(r) or not (ended or _told(store, r)) or r['ReviewId'] in steps: continue
        # ...ITS POST RAN AND THE SITE NEVER SHOWED IT (the owner's written OK, 2026-12-13: "press post should say posting and then check if it
        # went then status should be posted"): a turn's end - its run stopped or not - is no proof it went, nor leave to post it again. Not
        # confirmed, with Check (check); a post the page showed is settled already (went_up)
        # Native uploads can finish without a conventional form submit. Once the browser took over
        # from the card, a missing receipt calls for a read-only check, never another upload.
        if r['Post'] == UNCONFIRMED or (r['Post'] == HANDED and (_pressed(r).get('result') or {}).get('left')):
            store.review_post(r['ReviewId'], NOT_SEEN, was=(r['Post'],))
            continue
        if store.review_unhanded(r['ReviewId'], 'superseded', UNFINISHED, FAILED_NOTE):
            store._exec('UPDATE review SET ActRetry=1 WHERE ReviewId=?', (r['ReviewId'],)); store._review_changed(r['ReviewId']); out.append(r['ReviewId'])
    return out
# HIS CHECK ON A POST NOT CONFIRMED HANDS ITS AGENT THE READ, NEVER A SECOND WRITE: the card reads as its Post ran and is being confirmed
# (unconfirmed) - its press covers no Post on the site again (browsergate._card_out) - and its agent hears his press as the fact it is
CHECK_PRESS = ("The owner pressed Check on your {network} post card: its Post ran on {network}, and the post was not seen on the site. "
               "Nothing more is posted from this card.")
def check(store, rid: int, actor: str = 'owner') -> str:
    "His Check on post `rid`, not confirmed (NOT_SEEN): told to its agent on the one road a press takes (to_agent). -> how it went, '' for none."
    from .general import to_agent
    from .proposals import POSTS
    r = store.get_review(int(rid)) or {}
    if r.get('Post') != NOT_SEEN or not store.review_post(int(rid), UNCONFIRMED, was=(NOT_SEEN,)): return ''
    line = CHECK_PRESS.format(network=POSTS.get(_pressed(r).get('type'), 'the site'))
    told = ''
    try:
        told = to_agent(store, int(r['TaskId']), line, actor, start=True, pressed=True)
        return told
    finally:
        if not told: store.review_post(int(rid), NOT_SEEN, was=(UNCONFIRMED,))


# A SET IS ONE ACTION CARD FOR WAKING (the owner's written OK, 2026-11-29: "it should not wake agent when you hit post on one card, because it's
# the same as the regular rule that it's one action card that you do not move on until all 3 are either posted or errored or dismissed"): a
# press on one tab - posted or failed - wakes nobody while another tab of it still waits; the agent hears the whole set once it is settled
def is_tab(store, rv: dict) -> bool:
    "Is review `rv` a tab of a set (cardrow.tabs: as its call filed it)?"
    return bool(rv) and cardrow.tabs([rv])


def _told(store, r: dict) -> bool:
    """Was review `r`'s agent told of his press on it (general.TOLD), since that press - or handed what came of it with a turn or as the answer of
    the call held at it (events.card_heard)? Walk 3, F3: a failure its held call was answered with read as untold, and his later Dismiss woke it."""
    from .events import card_heard
    from .general import TOLD
    return bool(store._one("SELECT 1 AS x FROM audit WHERE EntityType='review' AND EntityId=? AND Action=? AND CreatedAt>=?", (r['ReviewId'], TOLD, r.get('DecidedAt') or ''))) \
        or bool(r.get('TaskId')) and card_heard(store, r['TaskId'], r['ReviewId'])


def tab(store, r: dict) -> str:
    "A tab's name: the network its post goes to ('LinkedIn'), else what its act is by its own name or words ('Push')."
    from .proposals import POSTS
    if (net := POSTS.get(_p(r).get('type'))): return net
    if _p(r).get('action') == 'browser_act' and (site := _p(r).get('name') or _p(r).get('site')): return str(site)      # ...the agent's own post on a page
    if (n := own_name(r)): return n
    w = what(store, {'rids': [r['ReviewId']], 'rows': [{**r, 'Batch': None}]})
    w = w[4:] if w.startswith('the ') else w
    return w[:1].upper() + w[1:]


def own_name(r: dict) -> str:
    "An act's thing by its own name, as written ('northwind/ledger#31' - an issue or a pull request), else ''."
    p = _p(r) if r.get('Kind') == 'action' else {}
    return f"{p['repo']}#{p['number']}" if p.get('repo') and p.get('number') is not None else ''



def what(store, u: dict, addr: bool = False) -> str:
    """A card in the owner's words: 'the email to Erin Blake', 'the reply to Gail Moreno', 'the push', 'delete the old export'. `addr`: as an
    agent is told it, each person with the address it went to ('the reply to gail@northwind.example (Gail Moreno)') - the screen names
    people, but an agent sends to addresses, and a name alone left it guessing which of two Gails the reply went to."""
    from . import landing
    if u['rids'] == [LAND]: return f"the {landing.HOW.get(u.get('how'), 'landing').lower()}"
    rows = _waits(u) or u['rows']; r = rows[0]
    if r.get('Batch') and len(u['rows']) > 1:
        rows = [x for x in rows if x.get('Batch')]           # ...its own items: a step held on one of them is that item's press, not one more
        from .timewords import plural
        # ...as the card heads itself (bulkCard.countOf): "24 emails", "40 issues" - the noun of the act's own press words, else "steps"
        if r.get('Kind') == 'slot': return plural(len(rows), 'email')
        if r.get('Kind') != 'action': return f"{len(rows)} like {what(store, {'rids': [r['ReviewId']], 'rows': [{**r, 'Batch': None}]}, addr)}"
        from .connectorcatalog import action_for
        press = str((action_for(_p(r).get('type')) or {}).get('press') or '').split()
        return plural(len(rows), press[1] if len(press) == 2 else 'step')
    if r.get('Kind') == 'action':
        if (n := own_name(r)): return n                                     # ...an issue by its own name
        from .proposals import act_words, cut
        return cut(act_words(r.get('Reason')), 90) or 'the next step'
    try: own = json.loads(r.get('Deliver') or '{}') or {}
    except (TypeError, ValueError): own = {}
    to = to_whom(store, r, addr)
    # ...A NEW MEETING IS THE INVITE IT SENDS (the walk, 2026-12-16: "the calendar answer" for a meeting he asked to set up; the agent then mailed
    # the same people to ask if the time worked) - an accept, a decline or a new time is the answer to theirs
    if isinstance(own, dict) and own.get('kind') == 'calendar': return 'the invite' + (f' to {to}' if to else '') if own.get('act') == 'schedule' else 'the calendar answer'
    return f"the {'email' if r.get('Kind') == 'slot' else 'reply'}" + (f' to {to}' if to else '')


def to_whom(store, r: dict, addr: bool = False) -> str:
    """Whom card row `r` goes to - or went to - by name, as its card says it: every surface that names a card's recipient reads it here (the
    card, the agent, the phone's receipt - walk 10, 2026-11-23: the phone said "Sent to gail@..." for a reply that went to Paula)."""
    try: own = json.loads(r.get('Deliver') or '{}') or {}
    except (TypeError, ValueError): own = {}
    # ...WHERE IT WENT IS THE ONE ANSWER THE CARD READS (outbound.review_envelope): what went out once sent, else where it would go - walk 2,
    # 2026-11-19: the card said "Sent to Erin Blake" and the agent was told the reply went to Gail, and drafted an apology to her
    from .outbound import review_envelope
    try: env = review_envelope(store, r)
    except Exception: env = own if isinstance(own, dict) else {}
    to = env.get('to') if isinstance(env, dict) else None
    # ...BY NAME, NOT ADDRESS (the design walk, 2026-11-20: "next: the reply to gail@northwind.example"): each address as the mail, the org
    # chart or the directory knows its person (calwrite.name_of, the one that names people in titles), the address only where none does
    from .calwrite import name_of
    def who(x, n): return f'{x} ({n})' if addr and x and n and n != x else n or x
    to = ', '.join(who(x, name_of(store, x)) if '@' in str(x) else str(x) for x in (to if isinstance(to, list) else [to] if to else []))
    if not to and r.get('MessageId'):
        m = store.get_message(r.get('AnswersMid') or r['MessageId']) or {}; e = str(m.get('FromEmail') or '')
        to = who(e, name_of(store, e)) if '@' in e else m.get('FromName') or e
    return to


def _waits(u: dict) -> list:
    "The rows of a card that still wait - a bulk card part-run (a send that did not go, a stop) is what is left on it, not what it once held."
    return [r for r in u.get('rows') or [] if r.get('Status') == 'pending']


def went(r, p: dict = None) -> str:
    """The words card `r` was pressed with (its FinalText: what went, or what failed with his words on it) - '' for one not pressed, or an act
    with none. An act's are in the key its card's box edits (connectorcatalog.text_key: a close-out's `comment` was never said). `p`: the
    act to read instead (as it waits)."""
    from .connectorcatalog import action_for, text_key
    if r.get('Kind') != 'action': return str(r.get('FinalText') or '')
    p = _pressed(r) if p is None else p
    return str(p.get(text_key(action_for(p.get('type'))) or 'text') or p.get('text') or p.get('body') or '')
def _words(r) -> str:
    "A card's own words, as its card shows them: what went, else what waits - '' for an act with none."
    from .store import his_words
    # ...what he has typed into it, not pressed yet - and into one the chat moved past: what still applies is a new card, his words in it
    mine = his_words(r) if r.get('Status') in ('pending', 'held', 'superseded') else ''
    w = mine or went(r) or (went(r, _p(r)) if r.get('Kind') == 'action' else r.get('DraftText')) or ''      # ...his own words where he changed them, sent or not
    return f'"{w}"' if (w := ' '.join(str(w).split())) else ''


# A FAILED ACT ON A CONNECTION SAYS THAT CONNECTION AS IT STANDS (walk 31, C: a LinkedIn post failed "the session expired", and its agent handed
# him a browser sign-in to LinkedIn - which a connected card's post never goes through): Connections' own state of it, said once beside the error
def connection_now(store, r: dict) -> str:
    "'; his LinkedIn connection: Needs sign-in (Reconnect on its card in Connections)' for a failed act on a connection's card - '' for any other."
    from . import connectorcatalog as cat
    a = cat.action_for(_p(r).get('type'), _p(r)) if r and r.get('Kind') == 'action' else None
    if not (a and a.get('card') and (c := store.get_connector_by_type(a['card'])) and (card := cat.by_type(a['card']))): return ''
    st = cat.state(c, store.list_sources() if hasattr(store, 'list_sources') else ())
    fix = {'connected': ' - its press goes by that sign-in, never a browser\'s', 'failing': ''}.get(st['state'], ' (Reconnect on its card in Connections)')
    return f"; his {card.get('title') or a['card']} connection: {st['line']}{fix}"


def _result(r) -> str:
    "What a done act gave back, as its card says it - its link."
    from .verdicts import in_words
    try: got = (json.loads(r.get('FinalText') or '{}') or {}).get('result')
    except (TypeError, ValueError, AttributeError): got = None
    return in_words(got, 300) if got else ''


def _each(u: dict) -> list:
    """A CARD OF MANY AS ITS AGENT IS TOLD IT - NEVER ONE ROW'S FATE FOR ALL (walk 25, 2026-11-26: three posts in one call, one he dismissed, one
    he POSTED and one he never answered, told as "Turned down by him: rv7 + rv8 + rv9"): a set's tabs each alone, a list's rows by what came
    of them, a held step with the row it is the next press of. -> the card as units, one per fate; a card of one as it is."""
    rows = [r for r in u.get('rows') or [] if r.get('Batch')]
    if len(rows) < 2: return [u]
    from .card import VERBS, result_state
    from .conversation import ep
    by = {}
    for r in rows: by.setdefault(r['ReviewId'] if cardrow.tabs(rows) else (result_state(r), VERBS.get(r['Status'])), []).append(r)
    out = []
    for g in by.values():
        ids = {r['ReviewId'] for r in g}
        g = g + [r for r in u['rows'] if not r.get('Batch') and _p(r).get('card') in ids]
        out.append({'rids': [r['ReviewId'] for r in g], 'rows': g, 'at': u['at'],
                    'done': None if any(r['Status'] == 'pending' or handed(r) for r in g) else max(ep(r.get('DecidedAt')) for r in g)})
    return out


def cards(store, tid: int) -> list:
    """TASK `tid`'S CARDS AS DATA, each from its record, oldest first (my_task): [{id, what, state, result}]. `what`: what it is, to whom, its
    words (his own where he changed them); `state`: card.state_of - `queued` for one kept behind the card that waits, `set_aside` for one the
    chat moved past; `result`: its card's own sentence once settled (card.view - sent, done with its link, failed and why, his no), why it was
    set aside, or why a press on one that still stands did not go. A card of many is a row per fate (_each). The agent's open question and a
    step handed to him on a page are rows too, read off the record of what he was asked."""
    from . import card
    from .proposals import passed_why
    from .taskstate import open_question
    q, out = state(store, tid), []
    for u in (x for c in _units(store, tid, set()) for x in _each(c)):
        r = (_waits(u) or u['rows'] or [{}])[0]
        if not r.get('ReviewId'): continue
        ids = [w['ReviewId'] for w in _waits(u)] or [x for x in u['rids'] if isinstance(x, int)]
        v = (card.kept(store, tid).get(r['ReviewId']) if u['done'] is not None else None) or card.view(store, r)
        st = 'queued' if set(u['rids']) & q['queued'] else 'set_aside' if set(u['rids']) <= q['past'] else card.result_state(r)
        # ...a press on one that stands that did not go, or the buttons its card draws where it has no Send (card.press_words)
        res = passed_why(store, r) if st == 'set_aside' else (v['words'] + (' He turned it down.' if st == 'declined' else '')) if st not in ('pending', 'queued') else \
            v['error'] or ('' if r.get('Kind') == 'action' or 'approve' in v['presses'] else card.press_words({'kind': card.SEND, 'presses': v['presses']}))
        what_ = (called(store, r) if len(u['rows']) == 1 else what(store, u, True)) + (f': {w}' if (w := _words(r)) else '')
        # ...its held step is his next press on the card he pressed (step): a row of its own, by what the step is
        if u['done'] is None and (sp := step(u)): out.append({'id': f"rv{sp['ReviewId']}", 'what': f'{step_says(sp)} - the next press on {what_}', 'state': 'pending'}); continue
        out.append({'id': ' + '.join(f'rv{x}' for x in ids), 'what': what_, 'state': st, **({'result': res} if res else {})})
    have = ' '.join(c['what'] for c in out if c['state'] == 'pending')
    asks = [('page', _flat(p.get('text'))) for p in on_page(store, tid)] + [('question', _flat(' | '.join(a.get('questions') or [str(a.get('text') or '')]), 400)) for a in (open_question(store, tid),) if a]
    for k, w in asks:
        if w and w not in have: out.append({'id': k, 'what': w, 'state': 'pending'}); have += ' ' + w
    return out


def on_page(store, tid: int) -> list:
    "The steps handed to him on a page that still wait - a sign-in, his turn (workerstate.ask_of) - as their open requests."
    from . import workerstate as ws
    try: return [q for q in ws.status(store, int(tid))['requests'] if q.get('ask') in ('signin', 'turn')]
    except Exception as e:
        from loguru import logger
        logger.debug(f'cardqueue: the steps handed over on task {tid} were not read - {e}'); return []






def _flat(x, n: int = 200) -> str: return ' '.join(str(x or '').split())[:n]
