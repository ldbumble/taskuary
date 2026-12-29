"""NOTHING OF THE AGENT'S IS DRAWN AFTER A CARD THAT WAITS (locked rules 3 and 10; walk 5, Codex: its closing words stood under the four-network
card while its tabs waited). On a road whose calls do not block, what it writes while a card waits is kept, and drawn in its order - under the
card - once the card is settled. Through the real routes (the locked chat's World), invented people."""
import json
from taskuary import cardrow
from unittest import mock
import pytest
from tests.contract.test_cards_stay_contract import OWNER, World, c, drawn, rows
from taskuary import cardqueue, chatlog, general, taskstate, terminal as term

WORDS = 'Published the Mastodon post; the rest are on the card.'


@pytest.fixture
def w(tmp_path):
    world = World(tmp_path / 'taskuary.db')
    with mock.patch.dict(term.SESSIONS, {}, clear=True): yield world
    world.close()


def edits(rid, text): assert c.post(f"/api/reviews/{rid}/held", headers=OWNER, json={"edit": {"text": text}}).json()["ok"]
def said(w) -> str:
    "The agent's words the chat draws: each turn's words as they streamed, and what its answer said beyond them (its `tail`)."
    cardqueue._SEEN.clear()
    got = c.get(f'/api/tasks/{w.tid}/conversation', headers=OWNER).json()['items']
    return '\n'.join(s.get('text') or '' for x in got if x['kind'] == 'turn' for s in [*(x.get('steps') or []), {'text': x.get('tail')}] if s.get('k', 'said') == 'said')


@pytest.mark.parametrize('queued', [False, True])
def test_words_written_while_a_card_waits_are_kept_and_drawn_under_it_once_it_is_settled(w, queued):
    w.read()
    chatlog.put(w.s, w.tid, 'turn', 't:9', {'started': 2e9}, state='working')
    chatlog.step(w.s, w.tid, 'run1', 'm-1', {'k': 'said', 'text': 'Setting the posts up.'})
    a = w.post(); w.read()                     # ...drawn waiting on his screen
    if queued:                          # ...his first card waits, the agent's next is kept behind it and drawn at the foot once it is settled
        b = w.one_call([{'network': n, 'text': f'The ledger portal is live ({n}).'} for n in ('linkedin', 'x')]); w.read(); w.press(a); w.read()
        a = b[0]
    pushed = []
    n = chatlog.step(w.s, w.tid, 'run1', 'm-2', {'k': 'said', 'text': WORDS})
    pushed.append(chatlog.pushed(w.s, w.tid, n))
    w.s.add_comment(w.tid, 'assistant', general.ASSISTANT_TYPE, WORDS); chatlog.update(w.s, w.tid, 't:9', state='done', text=WORDS)
    assert pushed == [{}], 'not pushed to the open chat under the card'
    assert WORDS not in said(w), 'kept while the card waits'
    assert WORDS not in said(w), 'a reload keeps it kept'
    st = taskstate.status_of(w.s, w.tid); assert st['on_you'] and not st['working'], f'one status reads waiting on you meanwhile: {st}'
    while w.waiting(): w.press(w.waiting()[0], 'reject')
    got = said(w)
    assert got.count(WORDS) >= 1, 'drawn once the card is settled'


def test_a_mail_that_comes_in_while_he_edits_a_card_waits_by_the_box_and_is_heard_once_after_his_press(w):
    """A CARD IN HIS HANDS IS HIS UNTIL HE SETTLES IT (the owner, 2026-12-23; locked rule 3). The shape of cards-stay A8: he has started editing a post,
    and the sender of the thread writes again by the real arrival road. Her mail does not take it from him: the card stays lit and pressable, nothing is drawn under it, her mail waits by the box and nobody is
    woken. His press runs the post; then her mail stands under the card, at the foot, and the agent is woken once and hears it."""
    from taskuary import conversation, ingest, proposals
    w.s.set_setting('owner_name', 'Alex Doyle', 'owner'); w.s.set_setting('owner_email', 'alex@northwind.example', 'owner')
    # ...raised before the log's worker wrote the thread (A8's order; ~1 run in 6 by the clock): the held call's turn opened with her mail unwritten,
    # and the open turn kept it out of the chat above the card. Pinned here: the worker is a beat late for her mail
    with mock.patch.object(chatlog, 'advance_soon', lambda *a, **k: None):
        first = w.s.add_message({'TaskId': w.tid, 'ExternalId': 'eb-1', 'Channel': 'email', 'FromName': 'Erin Blake', 'FromEmail': 'erin@northwind.example',
                         'ToEmail': 'alex@northwind.example', 'Subject': 'The ledger portal', 'ConversationId': 'th-portal',
                         'BodyText': 'Could you announce the ledger portal? Erin', 'Status': 'routed'})
    a = w.post(); w.says('The post is set up.'); edits(a, 'The ledger portal is live.')
    before = rows(w.read())
    assert ('arrival', f'm:{first}') in before[:before.index(('card', a, 'pending'))], f'the thread the card was raised on stands above it: {before}'
    verdict = lambda *x, **k: json.dumps({'intent': 'task', 'kind': 'general', 'why': 'Erin follows up on the portal post.', 'new_job': None})
    with w.wakes(), mock.patch.object(ingest, '_spawn', lambda f, *x, **k: f(*x, **k)):
        mid = ingest.ingest_message(w.s, {'external_id': 'eb-2', 'channel': 'email', 'conversation_id': 'th-portal', 'subject': 'RE: The ledger portal',
                                          'body': 'Also mention the export fix, please. Erin', 'from_name': 'Erin Blake', 'from_email': 'erin@northwind.example',
                                          'to': ['alex@northwind.example'], 'source_name': 'alex@northwind.example'}, llm=verdict)['message_id']
        chatlog.catch_up(w.s, w.tid)
    assert w.s.get_message(mid)['TaskId'] == w.tid, 'her mail joined the task'
    assert w.woken == [], 'nobody is woken while the card waits'
    got = w.read()
    assert w.s.get_review(a)['Status'] == 'pending' and a not in proposals.written_past(w.s, w.tid), 'her mail moves nothing past the card'
    assert rows(got) == before, f'nothing written above or below the waiting card: {rows(got)}'
    assert f'm:{mid}' in [p['id'] for p in got.get('pending') or []], 'her mail waits by the box'
    assert chatlog.card_waits(w.s, w.tid) and cardrow.waiting(w.s, w.tid), 'every road reads the card waiting: nothing the agent writes is drawn'
    out = w.press(a)
    assert out.get('ok') is not False and w.net.posted == ['The ledger portal is live.'], f'the press runs the post as shown: {out}'
    assert len(w.woken) == 1, f'woken once, by the settle: {w.woken}'
    conversation.hear(w.s, w.tid, turn=True)                      # ...the turn the wake began takes what waited
    got = rows(w.read())
    at, m = next(i for i, r in enumerate(got) if r[:2] == ('card', a)), got.index(('arrival', f'm:{mid}'))
    assert got[:at] == [r for r in before if r[:2] != ('card', a)][:at] and m > at, f'her mail at the foot, under the settled card: {got}'
    assert ('mail', str(mid)) in {(r['Kind'], r['Ref']) for r in w.s._rows('SELECT Kind, Ref FROM heard WHERE TaskId=?', (w.tid,))}, 'the agent heard it'


@pytest.mark.parametrize('his', [True, False])
def test_her_newer_mail_on_a_reply_that_waits_goes_to_the_agent_unless_he_is_editing_it(w, his):
    """THE STALE-DRAFT ROAD, THE SAME RULE (locked rule 3; the owner, 2026-12-23). A reply to Erin waits with its words for his Send, and she writes
    again on the thread: its agent is handed her mail at once. With his own words in it, it stays his (`his`): her mail waits by the box. His press settles the card,
    and its agent is handed her line once, by the one road in (verdicts.told -> general.to_agent)."""
    from taskuary import ingest
    w.s.set_setting('owner_name', 'Alex Doyle', 'owner'); w.s.set_setting('owner_email', 'alex@northwind.example', 'owner')
    w.s.remember_trust('alex@northwind.example', 'erin@northwind.example', 'you vouched for them')
    w.s.update_task(w.tid, {'Kind': 'reply'}, 'owner')
    first = w.s.add_message({'TaskId': w.tid, 'ExternalId': 'eb-1', 'Channel': 'email', 'FromName': 'Erin Blake', 'FromEmail': 'erin@northwind.example',
                             'ToEmail': 'alex@northwind.example', 'SourceName': 'alex@northwind.example', 'Subject': 'Vendor plans', 'ConversationId': 'th-plans',
                             'BodyText': 'Could you send me the vendor plans? Erin', 'Status': 'routed'})
    rid = w.s.add_review({'TaskId': w.tid, 'MessageId': first, 'Kind': 'draft', 'Status': 'pending', 'Origin': 'agent', 'Reason': 'needs a reply',
                          'DraftText': 'Hi Erin, the vendor plans are attached. Alex'})
    if his: edits(rid, 'Hi Erin, they are attached. Alex')
    w.read()
    handed, verdict = [], lambda *x, **k: json.dumps({'intent': 'reply_only', 'why': 'Erin asks for the July file too.'})
    with w.wakes(), mock.patch.object(ingest, '_spawn', lambda f, *x, **k: f(*x, **k)), \
         mock.patch.object(ingest, 'first_agent', lambda st, t, *a, **k: handed.append(t) or True):
        mid = ingest.ingest_message(w.s, {'external_id': 'eb-2', 'channel': 'email', 'conversation_id': 'th-plans', 'subject': 'RE: Vendor plans',
                                          'body': 'And the July file too, please. Erin', 'from_name': 'Erin Blake', 'from_email': 'erin@northwind.example',
                                          'to': ['alex@northwind.example'], 'source_name': 'alex@northwind.example'}, llm=verdict)['message_id']
        chatlog.catch_up(w.s, w.tid)
    assert w.s.get_message(mid)['TaskId'] == w.tid, 'her mail joined the task'
    if not his: assert handed == [w.tid], 'her mail goes to the agent at once'; return
    assert (handed, w.woken) == ([], []), f'nobody handed the redraft or woken while the card waits: {handed} {w.woken}'
    assert w.s.get_review(rid)['Status'] == 'pending', 'the card stays his to press'
    assert f'm:{mid}' in [p['id'] for p in w.read().get('pending') or []], 'her mail waits by the box'
    with mock.patch.object(general, 'to_agent', lambda *a, **k: w.woken.append('') or 'woke'):
        assert c.post(f'/api/reviews/{rid}/decide', headers=OWNER, json={'verb': 'reject'}).status_code == 200
    assert len(w.woken) == 1, f'handed on once, by the settle: {w.woken}'


def test_a_dismiss_of_the_card_its_turn_ended_at_leaves_the_mail_that_came_in_before_it_owed(w):
    """A mail found its agent's turn at work and was owed one turn (general.to_agent); that turn ended at a card, and the owed row was thrown
    away as "nothing to start under a card" - his Dismiss wakes nobody, so the mail was unheard and nothing owed it (the review, 2026-12-10).
    The row stays through the card and his Dismiss, and the queue's next look hands the mail on, once. Through the real routes."""
    from taskuary import events
    mid = w.s.add_message({'TaskId': w.tid, 'ExternalId': 'eb-9', 'Channel': 'email', 'FromName': 'Erin Blake', 'FromEmail': 'erin@northwind.example',
                           'Subject': 'Vendor plans', 'BodyText': 'And the July file too, please. Erin', 'Status': 'routed'})
    assert general._unheard(w.s, w.tid), 'her mail is an event no turn was handed'
    general._owe(w.s, w.tid)                          # ...as to_agent owes it behind the turn at work
    rid = w.post(); w.read()                          # ...and that turn ends at its card: its end tries the row (blackboard.freed)
    with w.wakes(): assert general.run_owed(w.s, w.tid) == 'queued' and w.woken == [], 'nothing starts under the card'
    assert (w.s.get_dispatch(w.tid) or {}).get('Turn') == general.TURN_OWED, 'still owed'
    with w.wakes():
        assert c.post(f'/api/reviews/{rid}/decide', headers=OWNER, json={'verb': 'reject'}).status_code == 200
        assert w.woken == [], 'his Dismiss wakes nobody'
        assert (w.s.get_dispatch(w.tid) or {}).get('Turn') == general.TURN_OWED and general._unheard(w.s, w.tid), 'her mail is still owed its turn'
        assert general.run_owed(w.s, w.tid) in ('told', 'woke') and len(w.woken) == 1, f'handed on once: {w.woken}'
        general._through(w.s, w.tid, upto=events.top(w.s, w.tid)); assert w.s.get_dispatch(w.tid) is None, 'the turn it woke has begun: owed no more'


@pytest.mark.parametrize('verb', ['approve', 'reject'])
def test_his_pick_on_a_view_starts_no_turn_under_a_card_and_rides_the_press_that_clears_it(w, verb):
    """The loop audit, 2026-12-27: he picked a plan on a view while a post waited, and the agent's turn began under the card (locked rule 3) - the pick
    went by his press's road, which every other press takes only once nothing waits. Through the real routes."""
    w.read(); a = w.post(); w.says('The post is set up.'); w.read()
    with w.wakes(): out = c.post(f'/api/tasks/{w.tid}/view-answer', headers=OWNER, json={'view': 'plans', 'el': 'pick', 'pick': 'The yearly plan', 'asked': 'Which plan?'}).json()
    assert out['ok'] and out['told'] == 'kept' and w.woken == [] and w.waiting() == [a], f'{out} {w.woken}'
    w.press(a, verb)
    assert len(w.woken) == 1 and 'The yearly plan' in w.told_now(), f'one turn, told his pick: {w.woken}'
    with w.wakes(): c.post(f'/api/tasks/{w.tid}/view-answer', headers=OWNER, json={'view': 'plans', 'el': 'seats', 'pick': 'Five', 'asked': 'Seats?'})
    assert len(w.woken) == 2, 'with nothing waiting it starts its turn at once, as before'


def test_no_road_steers_words_into_a_turn_whose_call_is_held_at_a_card():
    """The loop review, 2026-12-29: his own mail on the thread, and a check-back come due, were steered into a chat whose call waited at a card - on
    Claude that breaks the held call off, on Codex the turn (locked rule 3). One place says a turn takes words, on both roads."""
    from types import SimpleNamespace
    from taskuary import acpcoding, clipool, presswait
    chat = SimpleNamespace(busy=True, letting_go=lambda: False, keep=lambda: 'k', store=None, task_id=1)
    coding = SimpleNamespace(alive=True, in_turn=True, client=SimpleNamespace(can_steer=lambda: True), store=None, task_id=1)
    with mock.patch.object(clipool, 'steerable', return_value=True):
        for held in (False, True):
            with mock.patch.object(presswait, 'holding', return_value=held):
                assert (general.GeneralSession.can_steer(chat), acpcoding.ACPCoding.steerable(coding)) == (not held, not held)


def test_his_own_mail_while_a_call_is_held_is_owed_to_the_next_turn(w):
    from types import SimpleNamespace
    from taskuary import events, presswait
    steered = []
    ses = SimpleNamespace(sid='run1', alive=True, busy=True, task_id=w.tid, store=w.s, upto=0, send_prompt=lambda *a, **k: None, letting_go=lambda: False, keep=lambda: 'k')
    ses.can_steer = lambda: general.GeneralSession.can_steer(ses); ses.steer = lambda *a: ses.can_steer() and not steered.append(a)
    w.s.add_message({'TaskId': w.tid, 'ExternalId': 'o1', 'Channel': 'email', 'Direction': 'out', 'FromName': 'You', 'FromEmail': 'alex@northwind.example', 'BodyText': 'Gail - the file is on the drive.', 'Status': 'context'})
    with mock.patch('taskuary.workerstate._live', return_value=ses), mock.patch.object(general, '_asking', return_value=False), mock.patch.object(presswait, 'holding', return_value=True), \
         mock.patch('taskuary.clipool.steerable', return_value=True):
        assert general.event_in(w.s, w.tid) == 'queued' and not steered
    assert w.s.get_dispatch(w.tid)['Turn'] == general.TURN_OWED and events.pending(w.s, w.tid)
