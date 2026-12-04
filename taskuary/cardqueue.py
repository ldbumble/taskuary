"""THE CARDS ON A TASK, AS THEY STAND (the owner, 2026-12-01: "just cards should show where the agent needs the user" - "for action cards or
approval cards it can hold up writing until that's clear then move on" - "dont' hide things from the user"). Every card on a task - a reply or
an email to Send, an act to Approve (a push, a PR, a post, a SQL write, a held step), a calendar answer, the landing question - stands where it
was raised, each with its own press. The call that raised it is held at it (presswait), and every card queues (state - the owner, 2026-12-02:
"never 2 cards waiting"): one waits on his screen, the next is kept and drawn at the foot once it is settled. A card his press handed to the agent is the agent's to finish (handed);
the agent hears a press through the call held at its card, or once no card of the task waits (row_over) where a step of its own follows, and
at once where a press failed. HIS NO NEVER WAKES IT (the owner, 2026-11-26): it is recorded on its card and is that card's event
(events.card), told as his own with the agent's next turn. A press never sends or closes another card; nothing goes without its own press.

Plain code, read wherever a card is drawn, listed or told: the chat's list (chatlog.advance), the page's detail (server.task_detail), what
waits on the owner (card.waiting), and what its agent hears (agenttools, events.py, general.approved/failed)."""
import json, time, weakref

LAND = 'land'                   # the landing question (landing.record): a card with no review row
FRESH = 1.0                     # seconds one read of a task's line serves the reads beside it, while nothing was written


# ...ONE READ OF A PAGE ASKS IT ONCE (tests/test_big_task_opens_fast: the task's open, its state, what waits on him and its pill each asked
# the line again): kept for a second, and only while this store has written nothing since
_SEEN: dict = {}
def fresh(store, key, fn):
    w = getattr(store, '_writes', None)
    if w is None: return fn()
    k, now = (id(store), key), time.monotonic()
    # ...and only for this very store: a store gone and a new one at its address (a test's) is another store
    if (got := _SEEN.get(k)) and got[3]() is store and got[0] == w and now - got[1] < FRESH: return got[2]
    if len(_SEEN) > 512: _SEEN.clear()
    # ...kept from when it was READ, not asked: a read longer than FRESH (a 1,500-line chat) was stale as it landed and read again by every caller
    v = fn(); _SEEN[k] = (w, time.monotonic(), v, weakref.ref(store)); return v


def _p(r) -> dict:
    try: d = json.loads(r.get('DraftText') or '{}') or {}
    except (TypeError, ValueError): d = {}
    return d if isinstance(d, dict) else {}


def _pressed(r) -> dict:
    "An act as he pressed it (its FinalText: what went, or what failed with his words on it) - {} for one not pressed."
    try: d = json.loads(r.get('FinalText') or '{}') or {}
    except (TypeError, ValueError): d = {}
    return d if isinstance(d, dict) else {}


def handed(r: dict) -> bool:
    """PRESSED IS NOT DONE (walk 6, 2026-11-23: Post via the browser on a LinkedIn card approved it, and its agent was told "Done 7:31 AM: post to
    LinkedIn" in the very message asking it to go and post it; the X card came forward as if it had gone, and the Assistant's list of what
    waits left it out). THE ONE STATE of a press that handed its act to the agent to do - pressed, not yet done - read by the line (the next
    card waits behind it), the agent's screen fact and what the Assistant says a task holds (card.lines). Cleared by its real
    result (done)."""
    if r.get('Kind') != 'action' or r.get('Status') not in ('approved', 'edited'): return False
    try: got = (json.loads(r.get('FinalText') or '{}') or {}).get('result') or {}
    except (TypeError, ValueError, AttributeError): got = {}
    return isinstance(got, dict) and bool(got.get('browser')) and not got.get('done')


def done(store, tid: int, said: str) -> list:
    """The act a press handed to the agent, done: its own final press ran (browsergate.perform) - the oldest handed card on task `tid` settles
    with `said` as its result (_settle), and the line moves on. -> its review id, or []."""
    r = in_flight(store, tid)
    return [r['ReviewId']] if r and _settle(store, r, {**_pressed(r)['result'], 'done': str(said or 'done')[:300]}) else []


def posting(r: dict) -> bool:
    "Is Taskuary putting this post up on its card now (sitepost) - his press under way, its agent not handed it?"
    return handed(r) and bool(_pressed(r)['result'].get('posting'))
def post_state(r: dict) -> str:
    """Where a post he pressed for the browser stands, as a state every surface draws by (card.view `post`) - never read off a sentence:
    posting (Taskuary puts it up on its card) | handing | handed (its agent has it) | unconfirmed (sent, not yet seen) | posted - else ''."""
    if posted(r): return POSTED
    if not handed(r): return ''
    g = _pressed(r)['result']
    return 'posting' if g.get('posting') else 'unconfirmed' if g.get('acted') else 'handed' if g.get('told') else 'handing'


# WHAT CAME OF A POST IS KEPT ON THE TAB THAT HOLDS ITS WORDS, WHICHEVER ROAD PUT IT UP (his live app, 2026-12-02: a Reddit tab read "the agent
# stopped without finishing it" while that very post stood on the site): his press's own Post on the card (sitepost), the agent's act his press
# covered (browsergate.after), or a later act of the agent's he approved (browsergate.perform) - its link, and whether its picture went with it
POSTED = 'posted'
def posted(r: dict) -> dict:
    "What became of post `r` that went up on its site, as went_up keeps it ({url, picture, ...}) - {} for any other card."
    g = _pressed(r).get('result') if r else None
    return g if isinstance(g, dict) and g.get('done') == POSTED else {}
def went_up(store, r: dict, url: str = '', picture=None, seen: bool = True) -> bool:
    """THE ONE WRITER OF WHAT CAME OF A POST'S SEND, whichever road sent it (sitepost, browsergate.went). Post `r`, a card he pressed, is up on its
    site: its result says so - `url` its link where the page gave one, `picture` whether its picture went with it (None: nobody saw) - and its
    card reads done, whatever it read before (handed, failed). `seen` False: its Post was sent and its words left the composer, but the page
    does not show it - `acted`, still handed, and its agent's check settles it (unfinished). -> True where written."""
    if not r or posted(r) or not seen and not handed(r): return False
    p = _pressed(r) or _p(r)
    more = {**({'url': url} if url else {}), **({'picture': bool(picture)} if picture is not None and p.get('image') else {})}
    if not seen: return store.review_result(r['ReviewId'], json.dumps({**p, 'result': {**p['result'], 'acted': time.strftime('%Y-%m-%d %H:%M:%S'), **more}}))
    got = {k: v for k, v in (p.get('result') or {}).items() if k not in ('posting', 'signin', 'left')}
    from .card import went_said
    return _settle(store, r, {**got, **went_result(url, picture if p.get('image') else None)}, lambda: went_said(store, r, {**got, **more}))
def went_result(url: str = '', picture=None, image: str = '') -> dict:
    "What a post that went up keeps on its card, whichever road put it up: posted, its link, whether its picture went (None: not known), its file."
    return {'browser': True, 'done': POSTED, **({'url': url} if url else {}), **({'picture': bool(picture)} if picture is not None else {}),
            **({'image': image} if image else {})}
def _settle(store, r: dict, result: dict, said=None) -> bool:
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
        if not (store.review_result(rid, final) or store.review_overcome(rid, final, OVERCOME)): return False
    ledger.went(store, rid); card.went(store, r); finished_without(store, int(r['TaskId']), rid)
    if over and said: chatlog.went(store, int(r['TaskId']), rid, said())
    return True


def step(u: dict) -> dict | None:
    """THE STEP OF A HANDED CARD'S BROWSER ROAD THAT WAITS FOR HIS PRESS (walk 22, 2026-11-25: the final Post on X was held, joined to the X card
    he had pressed, and drawn nowhere - both agents said a card waited): that card's own next press, drawn on it - the newest held, or None.
    ON WHICHEVER ROW OF THE CARD HE PRESSED (walk 25, 2026-11-26: a sign-in on one tab of a set stood behind the set, for good)."""
    cards = {r['ReviewId'] for r in u.get('rows') or [] if handed(r)}
    return next((r for r in reversed(_waits(u)) if _p(r).get('card') in cards), None)


def step_card(u: dict, sp: dict) -> dict:
    "The row of card `u` that held step `sp` is the next press of: the one he pressed (a set's tab, a card of one)."
    return next(r for r in u['rows'] if r['ReviewId'] == _p(sp).get('card'))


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
    return (bool(tid) and review['Kind'] == 'action' and review['Status'] not in ('approved', 'edited')
            and readgate.opened(store, tid, _p(review)))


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
        if r['Kind'] == 'action' and (p := _p(r)).get('action') in HELD_ACTS and (c := of.get(p.get('card'))) and (r['Status'] != 'pending' or c[1]['Status'] in ('approved', 'edited')):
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
def _land(store, tid: int) -> dict | None:
    "The landing question's unit on task `tid` (landing.record), where one was put and the chat has not moved past it."
    from . import landing
    from .conversation import ep
    from .proposals import moved_on
    rec = landing.record(store, int(tid)); q = rec.get('proposal') or {}
    if not (q.get('at') and not q.get('passed') and max(float(rec.get('moved') or 0), moved_on(store, int(tid))) <= ep(q['at'])): return None
    went = str((rec.get('landed') or {}).get('at') or '')
    return {'rids': [LAND], 'rows': [], 'at': ep(q.get('first') or q['at']), 'done': ep(went) if went >= q['at'] else None, 'how': q.get('how')}


# PRESSES IN A ROW WAKE THE AGENT ONCE (the owner, 2026-11-23; walk 6: told "you hear how they went once the last is pressed", it was woken by
# every Send and wrote one line each, saying what the card's own Sent already said). Each press is recorded on its card; the agent is woken
# when nothing waits any more, or at once by a press that fails (general.failed). THE ONE ANSWER to "is the row finished"
def row_over(store, tid: int) -> bool:
    """Does nothing on task `tid` wait for his press? A card its press handed to the agent to do (handed) is the agent's now, not his, and one
    whose press runs now (verdicts.pressing) is that press's."""
    from .verdicts import pressing
    # ...no row of it pending and no landing question open: nothing to read the line for (the code judge, 2026-12-03: ~30 reads of every Send)
    if not store._one("SELECT 1 AS x FROM review WHERE TaskId=? AND Status='pending'", (int(tid),)) and ((l := _land(store, tid)) is None or l['done'] is not None):
        return True
    return not any(u['rids'] == [LAND] or any(not pressing(r['ReviewId']) for r in _waits(u)) for u in state(store, tid)['units'])


def unheard(store, tid: int) -> list:
    "His yeses on cards of the line gone since task `tid`'s agent last answered that it was never woken on (general.TOLD), oldest first."
    from .general import TOLD, _last_answer
    told = lambda r: store._one("SELECT 1 AS x FROM audit WHERE EntityType='review' AND EntityId=? AND Action=? AND CreatedAt>=?", (r['ReviewId'], TOLD, r['DecidedAt']))
    return [r for r in store._rows("SELECT * FROM review WHERE TaskId=? AND Status IN ('approved','edited') AND DecidedAt>=? ORDER BY ReviewId",
                                   (int(tid), _last_answer(store, int(tid)) or '')) if in_line({**r, 'Status': 'pending', 'DecideNote': None}) and not told(r)]


def called(store, r: dict) -> str:
    "Card `r` as its agent is told it and names it back: what it is, and a tab of a set by its tab as well - its tabs can read alike."
    w = what(store, {'rids': [r['ReviewId']], 'rows': [r]}, True)
    if not r.get('Batch') or not is_set(store._rows('SELECT * FROM review WHERE Batch=?', (r['Batch'],))): return w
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
    waits = [u for u in _units(store, tid, past) if u['done'] is None]
    # ...a card his press handed to the agent waits on the agent, not on him (handed): it holds nothing behind it
    his, drawn = [u for u in waits if u['rids'] == [LAND] or _waits(u)], {int(k[2:]) for k in _drawn_waiting(store, tid)}
    shown = [u for u in his if u['rids'][0] in drawn and not handed(u['rows'][0])] or his[:1]      # ...a handed card drawn waited on the agent, not on him
    behind = [u for u in his if u not in shown]
    return {'units': [u for u in waits if u not in behind] + behind, 'past': past, 'queued': {r for u in behind for r in u['rids']}}
def _drawn_waiting(store, tid: int) -> list:
    "The keys of the card rows his chat draws waiting on task `tid` (chatlog.advance): 'r:<review id>'."
    try: return [r['Key'] for r in store._rows("SELECT Key FROM chatlog WHERE TaskId=? AND Kind='card' AND State='pending' AND Key LIKE 'r:%' AND Key NOT LIKE 'r:%:%'", (int(tid),))
                 if r['Key'][2:].isdigit()]
    except Exception: return []                       # ...a store with no chat log (MemoryStore): nothing is drawn yet
def queued(store, tid: int) -> set: return state(store, tid)['queued']
def _was_drawn(store, tid: int, rid: int) -> bool:
    "Was card `rid` of task `tid` ever drawn in his chat (chatlog.advance)?"
    try: return bool(store._one("SELECT 1 AS x FROM chatlog WHERE TaskId=? AND Key=?", (int(tid), f'r:{int(rid)}')))
    except Exception: return False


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


def behind_says(store, tid: int, rids) -> str:
    "Where cards `rids` stand when they are queued behind the head, in one sentence for their agent - '' when none of them is."
    q = state(store, tid)
    if not (mine := [r for r in rids if r in q['queued']]) or not (h := head(q)): return ''
    return (f"Not on his screen yet: {', '.join(f'rv{r}' for r in mine)} waits behind {what(store, h, True)}, which waits for his press; it is "
            "drawn at the foot of his chat once he has settled that one.")
def head(q: dict) -> dict | None:
    "The card on his screen that the queue waits on (state `q`): the first that waits for his press and is not queued itself."
    return next((u for u in q['units'] if (u['rids'] == [LAND] or _waits(u)) and not set(u['rids']) & q['queued']), None)


# WHAT IS ONE CARD, AND WHAT IS A TAB (the owner, 2026-11-26, taking back 11-25's "a run of cards is one card with tabs" - a routine change and
# a post stood as two tabs of one card): THE AGENT'S CALL DECIDES, never a count and never what the cards are about.
# - separate calls are separate cards, one after another (each call held at its card until he settles it) - never tabs of one another;
# - ONE call carrying a set (`items`, bulkcard.py - its rows share a Batch) is ONE card: where its items are the same act (one letter to many,
#   forty issues closed) the list card, one press doing them all with its progress on it; where they are DIFFERENT acts - the same post for
#   X, for Reddit and for LinkedIn - one card with a tab each (`sets`), each tab the card of its own act with its own press.
def is_set(rows: list) -> bool:
    "Are the rows of one call's card different acts (a tab each), not one act to many (the list)? By each row's own act, as it was filed."
    return all(r.get('Kind') == 'action' for r in rows) and len({_p(r).get('type') or _p(r).get('action') for r in rows}) > 1


def sets(store, tid: int) -> dict:
    """{its Batch: [{'key', 'rid', 'name', 'done', 'no'}]} for each card on task `tid` that is a set under tabs (is_set), its tabs in the order
    they were raised: `name` where it goes ('LinkedIn'), `done` once settled, `no` settled without going - his no, or a press that failed."""
    by = {}
    for r in store._rows('SELECT * FROM review WHERE TaskId=? AND Batch IS NOT NULL ORDER BY ReviewId', (int(tid),)): by.setdefault(r['Batch'], []).append(r)
    went = ('approved', 'edited', 'sent')
    return {k: [{'key': str(r['ReviewId']), 'rid': r['ReviewId'], 'name': tab(store, r), 'done': r['Status'] != 'pending' and not handed(r),
                 **({'moved': True} if moved(r) else {'no': True} if r['Status'] not in ('pending', *went) else {})} for r in rs] for k, rs in by.items() if is_set(rs)}


# WHAT CANNOT FINISH ON ITS CARD MOVES ON AT ONCE (the owner, 2026-12-02: "if it can't be solved on card it should move on always. General rule
# always wins"; his live task: he pressed X's tab of three for the browser, read "Handed to the agent", and nothing happened - its wake was held
# for the tabs still waiting). A tab whose press the card cannot finish - handed to its agent for the site, or failed - settles its card: the
# tabs still waiting are moved off it (kept, his edits on them too), its agent is woken now with what is left, and once that work is over
# Taskuary raises the moved tabs again as a new card at the foot (bring_back). A tab done on the card just moves the card on (rule 10)
MOVED, MOVES, BACK = 'moved to the card below - Taskuary raises it again once the work on the tab pressed is over', 'tabs_moved', 'tabs_back'
def moved(r: dict) -> bool: return bool(r) and r.get('Status') == 'superseded' and r.get('DecideNote') == MOVED
def move_on(store, rv: dict) -> list:
    "Tab `rv` cannot finish on its card: its set's tabs that still wait are moved off it, to come back as a new card. -> their ids."
    rs = store._rows('SELECT * FROM review WHERE Batch=? ORDER BY ReviewId', (rv['Batch'],)) if rv and rv.get('Batch') else []
    if not is_set(rs): return []
    left = [r['ReviewId'] for r in rs if r['ReviewId'] != rv['ReviewId'] and r['Status'] == 'pending'
            and store.decide_review(r['ReviewId'], 'superseded', None, 'taskuary', MOVED)]
    if left: store.audit('review', int(rv['ReviewId']), MOVES, 'taskuary', 'system', {'task': int(rv['TaskId']), 'rids': left})
    return left
def turn_over(store, tid: int, ended: bool = False) -> None:
    """Task `tid`'s agent's turn is over: what it was handed and left unfinished fails on its card (unfinished), and the tabs moved off a card
    stand again (bring_back). `ended`: its run is over (failed, stopped) - nothing of it will hear a press not yet told either."""
    unfinished(store, tid, ended); bring_back(store, tid)
# NEVER HANDED AND LEFT HANGING (the owner, 2026-12-02: "Never leave user hanging.."; his live task: the agent ended its turn over a post it was
# handed and had not put up, its "attach the video, then press Post" a quiet line - the header read "agent done" and nothing was lit)
UNFINISHED = 'the agent stopped without finishing it - Try again, or put it up yourself in the browser pane'
def unfinished(store, tid: int, ended: bool = False) -> list:
    """Each card on task `tid` his press handed to its agent - told of it (or its run `ended`: a start that failed told it nothing), and no
    step of it waiting on him - that its turn ended with not done: failed on its card, with why and Try again lit (proposals.retryable), so
    the task waits on him. -> their ids."""
    from .card import met
    from .proposals import FAILED_NOTE
    steps = {_p(r).get('card') for r in store._rows("SELECT * FROM review WHERE TaskId=? AND Status IN ('pending','held')", (int(tid),))}
    out = []
    for r in store._rows("SELECT * FROM review WHERE TaskId=? AND Kind='action' AND Status IN ('approved','edited') ORDER BY ReviewId", (int(tid),)):
        if not handed(r) or posting(r) or not (ended or _told(store, r)) or r['ReviewId'] in steps: continue
        # ...ITS ACT RAN AND ITS AGENT CHECKED IT (the owner, 2026-12-02: "if something errored it it should continue. otherwise just end yes"):
        # a turn that ends with its goal met (end_turn nothing_left), after the act its press covered (browsergate.covered: `acted`) or its Post
        # pressed on the card and not yet seen (sitepost), settles it done - the agent's check; a post the page showed is settled already (went_up)
        got = _pressed(r).get('result') or {}
        if got.get('acted') and not ended and met(store, tid, got['acted']) is True:
            went_up(store, r, got.get('url') or '', got.get('picture')); continue
        if store.review_unhanded(r['ReviewId'], 'superseded', UNFINISHED, FAILED_NOTE):
            store._exec('UPDATE review SET ActRetry=1 WHERE ReviewId=?', (r['ReviewId'],)); store._review_changed(r['ReviewId']); out.append(r['ReviewId'])
    return out
def bring_back(store, tid: int) -> list:
    """The work after a move (move_on) is over - its agent's turn ended, or no agent could take it: the tabs moved off task `tid`'s cards stand
    again, raised by Taskuary as ONE new card at the chat's foot, each with his edits (rule 11), the first that waits open. -> the new ids."""
    from .store import REVIEW_COLS
    new = []
    for a in store._rows("SELECT * FROM audit WHERE EntityType='review' AND Action=? ORDER BY Id", (MOVES,)):
        d = json.loads(a['Detail'] or '{}')
        if int(d.get('task') or 0) != int(tid) or store._one("SELECT 1 AS x FROM audit WHERE EntityType='review' AND EntityId=? AND Action=?", (a['EntityId'], BACK)): continue
        store.audit('review', int(a['EntityId']), BACK, 'taskuary', 'system', {'task': int(tid)})
        rs = [r for x in d.get('rids') or () if moved(r := store.get_review(int(x)) or {})]
        # ...filed whole before it is drawn (chatlog.filing), and drawn once, at the foot, as a card that waited behind the work (keep_queued):
        # drawn row by row, or in the turn that was ending, it stood as one card, grew a tab, and slid down as that turn filled in
        from .chatlog import filing
        with filing(store, tid):
            ids = [store.add_review({**{k: r.get(k) for k in REVIEW_COLS if k not in ('FinalText', 'Status')}, 'Status': 'pending'}) for r in rs]
            for r, i in zip(rs, ids):
                store.audit('review', i, QUEUED, 'taskuary', 'system', {'behind': int(a['EntityId'])})
                if r.get('OwnerEdit'): store._exec('UPDATE review SET OwnerEdit=? WHERE ReviewId=?', (r['OwnerEdit'], i))
            if len(ids) > 1:
                from .bulkcard import new_key
                store._exec(f"UPDATE review SET Batch=? WHERE ReviewId IN ({','.join('?' * len(ids))})", (new_key(), *ids))
            for i in ids: store._review_changed(i)
        new += ids
    return new


# A SET IS ONE ACTION CARD FOR WAKING (the owner's written OK, 2026-11-29: "it should not wake agent when you hit post on one card, because it's
# the same as the regular rule that it's one action card that you do not move on until all 3 are either posted or errored or dismissed"): a
# press on one tab - posted or failed - wakes nobody while another tab of it still waits; the agent hears the whole set once it is settled
def is_tab(store, rv: dict) -> bool:
    "Is review `rv` a tab of a set (is_set)?"
    return bool(rv and rv.get('Batch')) and is_set(store._rows('SELECT * FROM review WHERE Batch=? ORDER BY ReviewId', (rv['Batch'],)))
def tabs_wait(store, rv: dict) -> bool:
    """Is review `rv` a tab of a set (is_set) another tab of which still waits for his press, or is handed to its agent, told, and not done?
    A tab he pressed for the browser while another waited is settled by his press - its hand-over is held for the set's one wake (held_hands)."""
    if not is_tab(store, rv): return False
    rs = store._rows('SELECT * FROM review WHERE Batch=? ORDER BY ReviewId', (rv['Batch'],))
    return any(r['ReviewId'] != rv['ReviewId'] and (r['Status'] == 'pending' or handed(r) and _told(store, r)) for r in rs)


def _told(store, r: dict) -> bool:
    """Was review `r`'s agent told of his press on it (general.TOLD), since that press - or handed what came of it with a turn or as the answer of
    the call held at it (events.card_heard)? Walk 3, F3: a failure its held call was answered with read as untold, and his later Dismiss woke it."""
    from .events import card_heard
    from .general import TOLD
    return bool(store._one("SELECT 1 AS x FROM audit WHERE EntityType='review' AND EntityId=? AND Action=? AND CreatedAt>=?", (r['ReviewId'], TOLD, r.get('DecidedAt') or ''))) \
        or bool(r.get('TaskId')) and card_heard(store, r['TaskId'], r['ReviewId'])


def unheard_failures(store, tid: int) -> list:
    """The tabs of task `tid`'s sets whose press failed - or that he pressed for the browser (handed) - while another tab still waited, its agent
    not yet told (general.TOLD): each owed to the set's one wake, oldest first. (walk 36: X's Post via the browser woke the agent with Reddit's
    tab still waiting - it told him Reddit waited, and Reddit's press then failed unheard)"""
    from .card import failed
    return [r for rs in sets(store, tid).values() for t in rs if (r := store.get_review(t['rid'])) and (failed(r) or handed(r)) and not _told(store, r)]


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
    if isinstance(own, dict) and own.get('kind') == 'calendar': return 'the calendar answer'
    to = to_whom(store, r, addr)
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


SCREEN_HEAD = ("WHAT THE OWNER'S SCREEN SHOWS ON THIS TASK NOW, AND WHAT CAME OF EACH CARD (Taskuary's record - a card it does not name is not "
               'on his screen; his own line greys what waited - never his answer to your question - a message only the cards to its sender or on '
               'its thread, and a greyed card stays greyed where it stood unless you keep it):')
NOTHING = 'Nothing waits for his press.'
SETTLED = 6                     # the settled cards told, newest last: enough that a sent letter is never drafted again


def _words(r) -> str:
    "A card's own words, as its card shows them: what went, else what waits - '' for an act with none."
    from .store import his_words
    # ...what he has typed into it, not pressed yet - and into one the chat moved past: what still applies is a new card, his words in it
    mine = his_words(r) if r.get('Status') in ('pending', 'held', 'superseded') else ''
    # ...an act's in the key its card's box edits (connectorcatalog.text_key: a close-out's `comment` was never said)
    from .connectorcatalog import action_for, text_key
    if r.get('Kind') == 'action': w = mine or (p := _pressed(r) or _p(r)).get(text_key(action_for(p.get('type'))) or 'text') or p.get('text') or p.get('body') or ''
    else: w = mine or r.get('FinalText') or r.get('DraftText') or ''          # ...his own words where he changed them, sent or not
    w = ' '.join(str(w).split())
    return f'"{w[:300]}{"…" if len(w) > 300 else ""}"' if w else ''


# A FAILED ACT ON A CONNECTION SAYS THAT CONNECTION AS IT STANDS (walk 31, C: a LinkedIn post failed "the session expired", and its agent handed
# him a browser sign-in to LinkedIn - which a connected card's post never goes through): Connections' own state of it, said once beside the error
def connection_now(store, r: dict) -> str:
    "'; his LinkedIn connection: Needs sign-in (Reconnect on its card in Connections)' for a failed act on a connection's card - '' for any other."
    from . import connectorcatalog as cat
    a = cat.action_for(_p(r).get('type')) if r and r.get('Kind') == 'action' else None
    if not (a and a.get('card') and (c := store.get_connector_by_type(a['card'])) and (card := cat.by_type(a['card']))): return ''
    st = cat.state(c, store.list_sources() if hasattr(store, 'list_sources') else ())
    fix = {'connected': ' - its press goes by that sign-in, never a browser\'s', 'failing': ''}.get(st['state'], ' (Reconnect on its card in Connections)')
    return f"; his {card.get('title') or a['card']} connection: {st['line']}{fix}"


def _result(r) -> str:
    "What a done act gave back, as its card says it - its link."
    from .verdicts import in_words
    try: got = (json.loads(r.get('FinalText') or '{}') or {}).get('result')
    except (TypeError, ValueError, AttributeError): got = None
    return in_words(got, 200) if got else ''


def _each(u: dict) -> list:
    """A CARD OF MANY AS ITS AGENT IS TOLD IT - NEVER ONE ROW'S FATE FOR ALL (walk 25, 2026-11-26: three posts in one call, one he dismissed, one
    he POSTED and one he never answered, told as "Turned down by him: rv7 + rv8 + rv9"): a set's tabs each alone, a list's rows by what came
    of them, a held step with the row it is the next press of. -> the card as units, one per fate; a card of one as it is."""
    rows = [r for r in u.get('rows') or [] if r.get('Batch')]
    if len(rows) < 2: return [u]
    from .card import VERBS, state_of
    from .conversation import ep
    by = {}
    for r in rows: by.setdefault(r['ReviewId'] if is_set(rows) else 'waits' if r['Status'] == 'pending' or handed(r) else (state_of(r), VERBS.get(r['Status'])), []).append(r)
    out = []
    for g in by.values():
        ids = {r['ReviewId'] for r in g}
        g = g + [r for r in u['rows'] if not r.get('Batch') and _p(r).get('card') in ids]
        out.append({'rids': [r['ReviewId'] for r in g], 'rows': g, 'at': u['at'],
                    'done': None if any(r['Status'] == 'pending' or handed(r) for r in g) else max(ep(r.get('DecidedAt')) for r in g)})
    return out


def _answer_before(store, tid: int, last: str) -> str:
    "The agent's answer before its last one ('' when none): where the turn that last answered began hearing."
    from .general import ASSISTANT_TYPE
    r = store._one("SELECT MAX(at) AS at FROM (SELECT CreatedAt AS at FROM comment WHERE TaskId=? AND ActorType=? UNION ALL "
                   "SELECT CreatedAt FROM worker_event WHERE TaskId=? AND Kind='turn_end') WHERE at<?", (tid, ASSISTANT_TYPE, tid, last)) or {}
    return str(r.get('at') or '') if last else ''


def screen(store, tid: int, skip=()) -> str:
    """THE ONE FACT OF WHAT STANDS ON THE OWNER'S SCREEN FOR TASK `tid`, AND WHAT CAME OF EACH CARD (the design round, 2026-11-18: an agent told
    him "each has its own Post button" when one stood and his next line had greyed it): each card that waits (state), each card greyed
    where the chat moved past it (written_past, proposals.passed_why) and each settled one by the state the chat draws it in
    (card.view) - sent, done with its link, failed and why, turned down. Told at the head of every turn and after every press and
    every card raised. `skip`: review ids said elsewhere in the same words (the reply draft's own block). '' on a task that never had a card."""
    from . import card
    from .continuity import clock
    from .proposals import SET_ASIDE, passed_why
    from . import general, landing
    past = state(store, tid)['past']
    since = str(general._last_answer(store, int(tid)) or '')
    # ...A CARD THE CHAT MOVED PAST IS TOLD THROUGH THE TURN THAT MOVED PAST IT, AND ITS END: his line greys it a beat before that turn's answer,
    # and a window from the last answer alone lost it once the two fell in different seconds (CI, 2026-11-30)
    grey_since = _answer_before(store, int(tid), since)
    waiting, settled, seen = [], [], set()
    def name(u, r):
        # ...a card of one by what it is, never its number (named); a card of many by the ids its tools take, its name beside them. ...A TAB OF A SET
        # IS A CARD OF ONE (walk 31, C: "The X (`rv14`) and Reddit (`rv16`) post drafts were turned down" - its agent quoted the ids it was told)
        ids = [w['ReviewId'] for w in _waits(u)] or u['rids']
        return (f"{' + '.join(f'rv{x}' for x in ids)}, {what(store, u, True)}" if len(u['rows']) > 1 else called(store, r) if (r or {}).get('ReviewId') else what(store, u, True)) + (f': {w}' if r and (w := _words(r)) else '')
    def greyed(r, n):
        # ...ONCE THE CHAT HAS MOVED PAST IT, IT IS OVER (the owner, 2026-11-30: "You can never even relight an action card once we are past it by
        # next turn"): greyed for good; where the work still applies, it is a new card of the agent's
        # ...one queued that never came to his screen is set aside unshown - he never saw it (the owner, 2026-12-02: "everything should queue")
        unseen = r.get('ReviewId') and waited(store, tid, r['ReviewId']) and not _was_drawn(store, tid, r['ReviewId'])
        head = ('Set aside before it was ever on his screen - the chat moved past it while it waited behind another' if unseen else
                'Greyed by an input your turn has not heard yet' if r.get('Status') == 'pending' else 'Greyed for good - the chat moved past it')
        settled.append((r.get('DecidedAt') or r.get('CreatedAt') or '', head + (f' ({w})' if (w := passed_why(store, r)) else '') + f': {n}'))
    for u in (x for c in _units(store, tid, set()) for x in _each(c)):
        seen.update(u['rids'])
        if set(u['rids']) & set(skip): continue
        r = (_waits(u) or u['rows'] or [{}])[0]; n, ids = name(u, r), set(u['rids'])
        if u['done'] is None:
            if (sp := step(u)):
                # ...its held step is HIS now, on the card he pressed - never "do it", never a card of its own (walk 22: both agents said one waited)
                waiting.append(f"Waiting for his press now, drawn on the card he pressed as its last step ({what(store, {'rids': [(c := step_card(u, sp))['ReviewId']], 'rows': [{**c, 'Batch': None}]}, True)}): "
                               f"{step_says(sp)}")
            elif (h := next((x for x in u['rows'] if handed(x)), None)):
                waiting.append(f"Handed to you by his press {clock(h.get('DecidedAt'))}, NOT done yet; it is done once its own final press "
                               f"has gone. Where you cannot do it, withdraw_draft takes it back with why: {name(u, h)}")
            elif r and ids <= past: greyed(r, n)
            elif ids & (q := state(store, tid))['queued']:
                waiting.append(f"Queued, NOT on his screen yet - drawn at the foot of his chat once {what(store, head(q), True)} is settled: {n}")
            else:
                # ...on the buttons its card draws where it has no Send (card.presses; walk 21: "ready to send" over Copy + Redraft), and what
                # came of a press on it that did not go, in its card's own words (card.view)
                v = card.view(store, r) if r else {'presses': [], 'error': ''}
                ps = tuple(v['presses']) if r and r.get('Kind') != 'action' else ('approve',)
                shown = '' if 'approve' in ps else f" (its card: {card.press_words({'kind': card.SEND, 'presses': ps})})"
                waiting.append(f"Waiting for his press now{' - ' + v['words'] if v['error'] else ''}: {n}{shown}")
            continue
        # ...EACH SETTLED CARD IN ITS CARD'S OWN SENTENCE (card.view - the one the desk and the phone say; the owner, 2026-12-02: "Yes, one
        # wording"), whose decision his no was beside it (locked rule 2)
        v = (card.kept(store, tid).get(r['ReviewId']) or card.view(store, r)) if r else {'state': 'done', 'mark': 'approved', 'words': 'Done.'}
        at = clock(r.get('DecidedAt')) if r else ''
        if v['state'] == 'set_aside': str(r.get('DecidedAt') or '') >= grey_since and greyed(r, n)
        elif v['state'] in ('done', 'failed') and not (v['mark'] == 'dismissed' and r.get('DecidedBy') in card.TAKERS):
            settled.append((r.get('DecidedAt') or '', f"{v['words']}{' He turned it down.' if v['mark'] == 'dismissed' else ''} ({at}): {n}"))
    # ...and Taskuary's own cards the chat moved past (a close-out, the landing question): greyed on his screen as the agent's are
    for r in store._rows("SELECT * FROM review WHERE TaskId=? AND Status='superseded' AND DecideNote=? AND DecidedAt>=?", (int(tid), SET_ASIDE, grey_since)):
        if r['ReviewId'] not in seen | set(skip): greyed(r, name({'rids': [r['ReviewId']], 'rows': [r]}, r))
    q = landing.record(store, int(tid)).get('proposal') or {}
    if (gone := str(q.get('passed') or '')) and gone >= grey_since:
        settled.append((gone, f"Greyed, will not go (the chat moved on past it): the {landing.HOW.get(q.get('how'), 'landing').lower()} question you raised"))
    # ...AND A STEP HANDED TO HIM ON A PAGE IS WAITING ON HIM TOO (walk 9, 2026-11-23: "Nothing waits for his press" while the robot check it had
    # handed him was still owed - the agent lost it): read off the one record of what he was asked (workerstate's open requests), as the page is
    waiting += [f"Handed to him on the page, NOT done yet: {_flat(q.get('text'))}" for q in on_page(store, tid)]
    # ...AND ITS OWN QUESTION, WHERE IT STANDS (the owner, 2026-11-27: a resumed agent told him "the topic question is on your task card"): a card
    # in his chat until he answers it there or in his box (chatlog.asked_in) - read off the record of what it asked, as the page is
    from .taskstate import open_question
    if (q := open_question(store, tid)):
        waiting.append(f"Your question, waiting for his answer as its card in his chat (on the card or in his box): {_flat(' | '.join(q.get('questions') or [q.get('text')]), 400)}")
    # ...AND WHAT ITS WORK LEAVES OPEN FOR A CLOSE-OUT NO CARD ASKS YET (proposals.owed_closeout: a pull request, an issue, a tracker item) - a fact
    from .proposals import owed_closeout
    opened = [o['fact']] if (o := owed_closeout(store, tid)) else []
    if not (waiting or settled or opened): return ''
    lines = [f'- {x}' for _, x in sorted(settled, key=lambda p: str(p[0]))][-SETTLED:] + ([f'- {x}' for x in waiting] or [NOTHING]) + [f'- {x}' for x in opened]
    return '\n'.join([SCREEN_HEAD, *lines])


def on_page(store, tid: int) -> list:
    "The steps handed to him on a page that still wait - a sign-in, his turn (workerstate.ask_of) - as their open requests."
    from . import workerstate as ws
    try: return [q for q in ws.status(store, int(tid))['requests'] if q.get('ask') in ('signin', 'turn')]
    except Exception as e:
        from loguru import logger
        logger.debug(f'cardqueue: the steps handed over on task {tid} were not read - {e}'); return []


def _flat(x, n: int = 200) -> str: return ' '.join(str(x or '').split())[:n]

