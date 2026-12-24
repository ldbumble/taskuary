"""A STEP HANDED TO HIM ON A PAGE IS A CARD LIKE ANY OTHER (the owner, 2026-11-25: "the browser should be treated like a card, so only one at a
time. You can't create an artifact, then an html thing, then do nothing" - an agent wrote "I also opened a sign-in card for whois.com" under
its answer, the pane read "opening browser", and no card stood anywhere). A sign-in or a your-turn on the agent's page was a worker request
drawn only on the browser pane: outside the line of cards, so it opened beside whatever else waited, and where the pane could not draw it
nothing said it was owed.

Its card is a review row (`page_step`) made here from the request, and settled here when the request ends - so it stands in the ONE line
(cardqueue): one at a time with every other card, a tab of its run, the step of the card whose browser road it is on (cardqueue.step), on
the phone and in what the agent is told. The request stays the record of the step itself (browserview.hand_over, signin.needs) and its
hand-back the one road (workerstate.answer): the card's I'm done presses that. The pane opens for it only while its card is in front
(shown); behind another card it waits its turn, pane and all."""
import json

ACT = 'page_step'
DONE_ON_PAGE, GONE = 'done on the page', 'the step was taken back'


def _open(store, tid: int) -> list:
    from . import workerstate as ws
    return [r for r in ws.open_requests(ws.events(store, int(tid))) if ws.ask_of(r['RequestId'])['ask'] in ('signin', 'turn')]


def _cards(store, tid: int) -> list:
    from .proposals import _action
    return [r for r in store._rows("SELECT * FROM review WHERE TaskId=? AND Kind='action' AND Status='pending' ORDER BY ReviewId", (int(tid),)) if _action(r) == ACT]


# ── THE HAND-OVER IS ITS STEP CARD, ONE STORED RECORD (design-gaps 9: it was four, two of them in the memory of the process that handed it
# over - what the agent is told when it closes, its tab and when it was handed were lost with a restart, and "said once" was a clock of ten
# seconds). Its card's own row keeps them (review.Hand), beside what the card says ─────────────────────────────────────────────────────────
def hand(store, tid: int, request_id) -> dict:
    """The hand-over `request_id` of task `tid` as its step card keeps it: {card, sid, what, site} of the card, and what its row keeps of the
    page (Hand: its tab, when it was handed `at`, the process that watches it `boot`, its onces) - {} where it has no card."""
    if not (store and tid and (c := card_id(store, int(tid), request_id))): return {}
    r = store.get_review(c) or {}
    p = json.loads(r.get('DraftText') or '{}')
    return {'card': c, 'sid': str(p.get('sid') or ''), 'what': p.get('what') or '', 'site': p.get('site') or 'the page', **json.loads(r.get('Hand') or '{}')}


def handed(store, tid: int, request_id, **facts) -> bool:
    "The step `request_id` is handed to him on a page now: those facts on its card, watched by this process - a hand-back begins again. -> was it written."
    from .cardrow import BOOT
    if not (c := card_id(store, int(tid), request_id)): return False
    store._exec('UPDATE review SET Hand=? WHERE ReviewId=?', (json.dumps({**facts, 'boot': BOOT[0]}, default=str), c))
    return True


def once(store, tid: int, request_id, mark: str) -> bool | None:
    """THE ONCE OF A STEP HANDED TO HIM, ON ITS CARD: `mark` (closed: its hand-over ended; pressed: his I'm done on one already ended was
    told) is written if it was not - True to the one writer that wrote it, False to every later one, across a restart. None: it has no card."""
    if not (c := card_id(store, int(tid), request_id)): return None
    with store.lock:
        h = json.loads((store.cx.execute('SELECT Hand FROM review WHERE ReviewId=?', (c,)).fetchone() or {'Hand': None})['Hand'] or '{}')
        if h.get(mark): return False
        store.cx.execute('UPDATE review SET Hand=? WHERE ReviewId=?', (json.dumps({**h, mark: True}, default=str), c)); store.cx.commit()
    return True


def requests(store, tid: int) -> list:
    "The page steps of task `tid` whose cards wait, by request id."
    return [json.loads(c['DraftText']).get('request') for c in _cards(store, tid)]


def card_of(store, tid: int, request_id) -> dict | None:
    "The waiting card of the page step `request_id` on task `tid`, or None."
    return next((r for r in _cards(store, tid) if json.loads(r['DraftText']).get('request') == str(request_id)), None)


def card_id(store, tid: int, request_id) -> int | None:
    "The card of the page step `request_id` on task `tid`, whatever became of it - its press is said by it, never by a line under it."
    rows = store._rows("SELECT ReviewId, DraftText FROM review WHERE TaskId=? AND Kind='action' AND DraftText LIKE ?", (int(tid), f'%"{ACT}"%'))
    return next((r['ReviewId'] for r in rows if json.loads(r['DraftText'] or '{}').get('request') == str(request_id)), None)


def _raise(store, tid: int) -> tuple:
    "The open steps by request, and the cards waiting after each open step without one has had its card raised."
    from . import proposals, workerstate as ws
    open_, cards = {r['RequestId']: r for r in _open(store, tid)}, _cards(store, tid)
    have = {json.loads(c['DraftText']).get('request') for c in cards}
    # ...ONE CARD PER STEP, WHATEVER CAME OF IT (walk 25, 2026-11-26: his Dismiss settles the card, then closes the step - a read between the
    # two found the step open with no card waiting and raised a second, drawn greyed under the one he had dismissed): a step is the event
    # that asked it (`ev`), and one whose card was ever made has it
    made = {p.get('ev') for r in store._rows("SELECT DraftText FROM review WHERE TaskId=? AND Kind='action' AND DraftText LIKE ?", (int(tid), f'%"{ACT}"%'))
            if isinstance(p := json.loads(r['DraftText'] or '{}'), dict)}
    for rid, r in open_.items():
        if rid in have or r['Id'] in made: continue
        site, signin = ws.ask_of(rid)['site'], ws.ask_of(rid)['ask'] == 'signin'
        # ...and a sign-in the fill page can type carries its way there (`fill`): the card is the one place the step is said, link and all
        # ...and, where the site keeps several accounts, their names (`accounts`): his pick among them is a press on the card (signin.use)
        # ...or his saved login for another address of it (`logins`: signin.matching), on the card as it is raised, never put into it later
        from .signin import MATCHED, fills, offered
        proposals.queue(store, int(tid), {'action': ACT, 'request': rid, 'ev': r['Id'], 'sid': str(r.get('Sid') or ''), 'what': ws.step_of(r.get('Text'))[:300],
                                          **({'site': site} if site else {}), **({'fill': True} if signin and fills(store, str(r.get('Sid') or ''), site) else {}),
                                          **({'accounts': names} if signin and (names := offered(store, str(r.get('Sid') or ''), site)) else {}),
                                          **({'logins': logins} if signin and (logins := MATCHED.pop((str(r.get('Sid') or ''), site), None)) else {})}, 'taskuary')
    return open_, _cards(store, tid)


def sync(store, tid: int) -> None:
    """Each step handed to him on a page has its card, and a card whose step has ended is settled by how it ended: answered (his I'm done, the
    page moving on, the sign-in going in) it is done; taken back or overtaken, withdrawn. Derived from the requests as they stand, on every
    road that raises or closes one - called where the line is written (chatlog.advance) and where a step is handed over."""
    from . import workerstate as ws
    # ...THE LOOK AND THE RAISE ARE ONE STEP (CI, 2026-11-27: the line written on one thread and the hand-over on another each found no card for
    # the sign-in and each raised one - two cards for one step, the second behind the first with no press of its own)
    with store.lock: open_, cards = _raise(store, tid)
    from .verdicts import pressing
    # ...one his own press is closing is the press's to mark, once it has run (verdicts.pressing)
    if not (gone := [c for c in cards if json.loads(c['DraftText']).get('request') not in open_ and not pressing(c['ReviewId'])]): return
    from . import browserview, signin
    how = {e['RequestId']: str(e.get('Text') or '') for e in ws.events(store, int(tid)) if e['Kind'] == 'answered'}
    for c in gone:
        p = json.loads(c['DraftText'])
        ok = how.get(p.get('request')) in (browserview.TURN_DONE, signin.DONE)
        f = fact(store, tid, c) if ok else ''
        store.decide_review(c['ReviewId'], 'approved' if ok else 'superseded', json.dumps({**p, 'result': {'fact': f}}) if f else None, 'taskuary',
                            note=DONE_ON_PAGE if ok else GONE)


# A SIGN-IN IS SAID ON THE CARD OF THE STEP IT SERVED (the recorded re-walk, 2026-12-02: "You signed in to <host> - saved for next time" stood as
# a chat line under that card while it still waited, and before his I'm done): never a line of the chat, its result once the step is over
def fact(store, tid: int, c: dict) -> str:
    "What came of the sign-in on step card `c`, as its result says it ('Kept the bank.example sign-in you typed for next time (...)'), else ''."
    from .general import _signed_in
    rows = store._rows("SELECT Detail FROM audit WHERE EntityType='task' AND EntityId=? AND Action='signin_fill' AND CreatedAt>=? ORDER BY Id DESC",
                       (int(tid), str(c.get('CreatedAt') or '')))
    d = next((d for r in rows if (d := json.loads(r['Detail'] or '{}')).get('ok')), None)
    return (lambda w: w and w[:1].upper() + w[1:] + '.')(_signed_in(d)) if d else ''


def front(store, tid: int) -> dict | None:
    """THE STEP HANDED TO HIM THAT IS HIS MOVE NOW (walk 36: "agent working" in the header and the rail while the page said "Your turn ... Sign
    in"): an open step on a page whose card waits - its request as every surface draws an ask, else None. Who moves next is him, whether or
    not the turn that handed it over is still ending (taskstate.base, funnel.from_agents)."""
    from . import workerstate as ws
    if not (cards := _cards(store, tid)): return None
    by = {json.loads(c['DraftText']).get('request') for c in cards}
    return next((ws._public_request(r) for r in reversed(_open(store, tid)) if r['RequestId'] in by), None)


# ── his Open the page on the card ──────────────────────────────────────────────────────────────────────────────────────────────────────────
# A STEP OUTLIVES ITS PAGE (the owner's live app, 2026-11-29: "not acceptable? did not open?" - "Sign in to the camp site ... and pay the
# deposit" stood as a card that said "The page is open beside this card" over no page at all; its run and its browser had gone with a restart,
# and nothing on the card could bring them back). Its Open the page brings the step's OWN run back - as an idled-out one comes back, its sid,
# so the step and his I'm done stay that run's - and its browser on the page the step was on, by the launch road; or says why it cannot.
def open_page(store, tid: int, watch=...) -> dict:
    "His Open the page on the card of the step that waits on task `tid`: its page up beside the card. -> {ok, url} or {ok: False, why}."
    from . import browsergate, browserview, cardrow, general, signin, workerstate as ws
    tid = int(tid)
    if not (h := browserview.handing(store, tid)): return {'ok': False, 'why': 'no step of yours waits on a page on this task'}
    sid, rid = str(h.get('Sid') or ''), h['RequestId']
    if (s := ws._live(tid)) is not None and str(s.sid) != sid:
        return {'ok': False, 'why': 'the run that handed this step over is no longer the one on the task - Dismiss it, and the agent hands it over again'}
    site = ws.ask_of(rid)['site'] or (json.loads((card_of(store, tid, rid) or {}).get('DraftText') or '{}').get('site') or '')
    # ...or nothing of this process watches it (its row's boot: the one that handed it over is gone)
    if not browserview.state(sid, fresh=True).get('open') or hand(store, tid, rid).get('boot') != cardrow.BOOT[0] and ws.ask_of(rid)['ask'] == 'turn':
        if not (url := browserview.last_page(tid) or (f'https://{signin.clean_claim(site)}' if site else '')):
            return {'ok': False, 'why': "no address of the step's page is kept - Dismiss it, and the agent opens the page and hands it over again"}
        if s is None:
            general.IDLED[tid] = sid
            try: general.start_session(store, tid, actor='owner')
            except ValueError as e: return {'ok': False, 'why': f'its agent could not be started - {e}'}
            finally: general.IDLED.pop(tid, None)                  # ...taken by the start, or left by its failure: never by a later one
        if not browserview.state(sid, fresh=True).get('open') and not browserview.start(sid, url): return {'ok': False, 'why': browserview.failed_why(sid)}
        # ...and watched on the tab it opened on, as it was when handed over (a restart forgot the watch and the tab)
        if ws.ask_of(rid)['ask'] == 'turn': browsergate.watch_turn(store, tid, sid, rid, str(h.get('Text') or ''), signin.site_name(url, sid) or 'the page', watch=watch)
    browserview.fold(store, tid, sid, hidden=False)             # ...his press to see it: shown, whatever he hid before
    return {'ok': True, 'url': browserview.state(sid, fresh=True).get('url') or ''}


# ── his press on the card: the gate a held act has (proposals._gate) ─────────────────────────────────────────────────────────────────────────
def perform(store, tid: int, p: dict, run=None) -> dict:
    "His I'm done on the card: the step's own hand-back (workerstate.answer), which closes it and tells its agent once."
    from . import browserview, workerstate as ws
    from .signin import DONE
    rid = str(p.get('request') or '')
    signin = ws.ask_of(rid)['ask'] == 'signin'
    out = ws.answer(store, int(tid), rid, DONE if signin else '', 'owner', press=not signin)
    if not out.get('delivered') and out.get('state') != 'resolved': raise RuntimeError(out.get('why') or 'the agent could not be told')
    f = fact(store, tid, store.get_review(c) or {}) if (c := card_id(store, tid, rid)) else ''
    return {'performed': f"told the agent: {browserview.TURN_DONE}", **({'fact': f} if f else {})}


def declined(store, tid: int, p: dict) -> None:
    "His Dismiss: the step is closed undone and its agent told it was not done, as his own no."
    from . import browsergate
    browsergate.not_pressed(store, int(tid), str(p.get('request') or ''), 'they dismissed its card', his=True)
