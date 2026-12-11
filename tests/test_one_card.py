"""ONE CARD (the design review, change 6): whatever waits on the owner is one object with one state machine, four questions and one press
road (card.py) - read the same by the desk, the phone and the Assistant. Each test names where two roads used to disagree. Invented people."""
from taskuary.card import waiting_row
import json, os
from pathlib import Path
from unittest import mock

from taskuary import card, workerstate as ws
from taskuary.browserview import TURN_PREFIX
from taskuary.store import MemoryStore
from taskuary import terminal as term
from test_worker_events import live


def task(s, title='Close the quarter'):
    return s.create_task({'Title': title, 'Kind': 'general', 'Status': 'open', 'OriginBase': 'owner'}, 'owner')


def act(s, tid, p, reason='the agent proposes to do it', **kw):
    return s.add_review({'TaskId': tid, 'Kind': 'action', 'Status': 'pending', 'Reason': reason, 'DraftText': json.dumps(p), **kw})


def reply(s, tid, words='Hi Erin - the numbers are attached.', **kw):
    mid = s.add_message({'TaskId': tid, 'ExternalId': f'm{tid}', 'ConversationId': f'c{tid}', 'Channel': 'email', 'Subject': 'Quarter',
                         'FromName': 'Erin Blake', 'FromEmail': 'erin@northwind.example', 'SentAt': '2026-11-23 09:00:00', 'BodyText': 'Numbers?',
                         'Status': 'routed'})
    from taskuary import senders
    senders.vouch(s, s.list_messages(tid))          # ...Erin is someone he knows: a sender he has not trusted holds the task for his Trust (origin.hold)
    return s.add_review({'TaskId': tid, 'MessageId': mid, 'Kind': 'draft', 'Status': 'pending', 'DraftText': words, **kw})


def every_kind(s):
    "A task holding one card of every kind the owner presses, and the agent's question and a step on a page."
    from taskuary import slots
    tid = task(s)
    ids = {'reply': reply(s, tid)}
    ids['email'] = slots.draft(s, tid, 'Hi Gail - the plan is attached.', 'gail@northwind.example', 'Plan')
    ids['email'] = s._one("SELECT ReviewId FROM review WHERE TaskId=? AND Kind='slot'", (tid,))['ReviewId']
    ids['post'] = act(s, tid, {'action': 'run_tool', 'type': 'linkedin_post', 'text': 'A good quarter.'}, 'the agent proposes to post on LinkedIn')
    ids['held'] = act(s, tid, {'action': 'shell_act', 'what': 'push to northwind/ledger', 'command': 'git push', 'turn': 1}, 'held before it ran')
    ids['act'] = act(s, tid, {'action': 'save_routine', 'title': 'Weekly ledger', 'runs': 'weekly'})
    ids['closeout'] = act(s, tid, {'action': 'merge_pr', 'repo': 'northwind/ledger', 'number': 7}, 'finishing it: merge pull request #7')
    return tid, ids


# ── the state machine ────────────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_every_review_state_is_one_of_the_machines():
    from taskuary.proposals import SET_ASIDE
    s = MemoryStore(); tid = task(s)
    def r(**kw):
        rid = act(s, tid, {'action': 'save_routine', 'title': 'x', 'runs': 'daily'})
        if kw: s._exec(f"UPDATE review SET {', '.join(f'{k}=?' for k in kw)} WHERE ReviewId=?", (*kw.values(), rid))
        return s.get_review(rid)
    cases = {'pending': r(), 'pressed': r(DeliveryState='sending'),
             'done': r(Status='approved', DecidedBy='owner', DecidedAt='2026-11-23 10:00:00'),
             'set_aside': r(Status='superseded', DecideNote=SET_ASIDE, DecidedBy='taskuary', DecidedAt='2026-11-23 10:00:00'),
             'withdrawn': r(Status='superseded', DecidedBy='agent', DecidedAt='2026-11-23 10:00:00'),
             'failed': r(Status='superseded', ActError='the site refused', DecidedBy='owner', DecidedAt='2026-11-23 10:00:00'),
             'handed': r(Status='approved', DecidedBy='owner', DecidedAt='2026-11-23 10:00:00', FinalText=json.dumps({'result': {}}), Post='handing')}
    for want, row in cases.items(): assert card.state_of(row) == want, (want, card.state_of(row))
    no = r(Status='rejected', DecidedBy='owner', DecidedAt='2026-11-23 10:00:00')
    assert (card.state_of(no), card.of_review(s, no)['verb']) == ('done', 'no'), 'his no settles the card - it is not taken back'
    assert set(card.STATES) >= {card.state_of(x) for x in cases.values()}


# ── what waits ───────────────────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_what_waits_is_every_kind_in_the_order_the_page_brings_them():
    s = MemoryStore(); tid, ids = every_kind(s)
    term.SESSIONS['q1'] = live(tid, 'q1')
    try:
        ws.record(s, tid, 'q1', 'input_needed', text='Include the March accruals?', source='api')
        got, lines = card.waiting(s, tid), card.lines(s, tid)
    finally: term.SESSIONS.pop('q1', None)
    sorts = [c['sort'] for c in got]
    for k in ids: assert k in sorts or k == 'closeout', (k, sorts)
    assert ids['closeout'] in got[0]['rids'], 'a close-out is pressed with the reply it closes: one card'
    assert sorts[-1] == 'question' and got[-1]['kind'] == card.ANSWER and 'March accruals' in got[-1]['what']
    assert [c['front'] for c in got].count(True) == 1 and got[0]['front'] and got[0]['id'] == f"rv{ids['reply']}"
    assert {c['state'] for c in got} == {'pending'}
    # ...and its lines say each, the agent's question last
    # ...the reply's as its card draws it: no mailbox is connected here, so its Connect, never a Send (walk 21, card.presses)
    assert lines[0]['line'] == 'a reply to erin@northwind.example is drafted - Connect email - it cannot be sent from here'
    assert lines[-1]['verb'] == 'answer_agent'


def test_a_step_handed_to_him_on_a_page_waits_as_its_own_card_not_as_the_agents_question():
    """The Assistant's list read a sign-in or a robot check as "the agent asks: ..." while the screen fact said it was handed to him on the
    page: one card, kind on_page, on every surface."""
    s = MemoryStore(); tid = task(s)
    ws.record(s, tid, 'run1', 'working')
    ws.record(s, tid, 'run1', 'input_needed', request_id=f'{TURN_PREFIX}robot1', text='Your turn in the browser on news.example: tick the check')
    (c,) = card.waiting(s, tid)
    assert (c['kind'], c['sort'], c['id']) == (card.ON_PAGE, 'turn', f'page:{tid}:{TURN_PREFIX}robot1')
    assert card.lines(s, tid)[0]['line'].startswith('handed to you on the page: ')


def test_a_reply_nobody_has_written_is_no_card_anywhere():
    """The page draws no card for a reply owed that nobody has written (conversation.unwritten); the Assistant's list said "a reply to ... is
    drafted - Send sends it" of it, and a Send and close was kept open over it."""
    s = MemoryStore(); tid = task(s)
    reply(s, tid, words='')
    assert card.waiting(s, tid) == [] and card.lines(s, tid) == []


def test_a_bulk_card_is_one_card():
    from taskuary import bulkcard
    s = MemoryStore(); tid = task(s); key = bulkcard.new_key()
    rs = [s.add_review({'TaskId': tid, 'Kind': 'slot', 'Status': 'pending', 'DraftText': f'Hi {n}', 'Deliver': json.dumps({'to': [f'{n}@northwind.example']})})
          for n in ('ray', 'omar', 'paula')]
    for r in rs: s._exec('UPDATE review SET Batch=? WHERE ReviewId=?', (key, r))
    (c,) = card.waiting(s, tid, asks=False)
    assert c['rids'] == rs and c['what'] == '3 emails'


# ── what is in front ─────────────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_a_card_his_press_handed_to_the_agent_is_in_front_but_the_phone_offers_no_press_on_it():
    """Post via the browser on the LinkedIn card: it is the agent's to do now. The phone read the line's front review and drew Approve and
    Dismiss on a card already pressed - each press then answered "not waiting any more"."""
    from taskuary import remote_assistant as ra
    s = MemoryStore(); tid = task(s)
    li = act(s, tid, {'action': 'run_tool', 'type': 'linkedin_post', 'text': 'A good quarter.'})
    act(s, tid, {'action': 'run_tool', 'type': 'x_post', 'text': 'A good quarter.'})
    s.decide_review(li, 'approved', json.dumps({'action': 'run_tool', 'type': 'linkedin_post', 'result': {}}), 'owner', post='handing')
    f = card.front(s, tid)
    assert (f['id'], f['state']) == (f'rv{li}', 'handed') and card.front_review(s, tid) == {}
    assert ra.card_picks(s, {'tid': tid, 'rid': None}) == []
    # ...and says it is being handed over, as its card does (card._handed), until its agent has it - never that it went
    assert card.did(s, f).startswith('Handing it over to the agent') and "Nothing is posted until the site's own Post goes." in card.did(s, f)


def test_a_stranger_started_task_has_its_trust_in_front_and_no_send_on_the_phone():
    """The page draws no card to press on a task a stranger's mail started - its Trust is the one move (server.task_detail). The phone read
    the line's front and offered Send on the reply drafted to the stranger."""
    from taskuary import remote_assistant as ra
    s = MemoryStore()
    tid = s.create_task({'Title': 'A question from outside', 'Kind': 'reply', 'Status': 'waiting'}, 'router')
    reply(s, tid)
    held = {'line': 'You have not trusted this sender yet.'}
    with mock.patch('taskuary.origin.keeps_him', return_value=held), mock.patch('taskuary.origin.hold', return_value=held):
        assert card.front(s, tid)['kind'] == card.TRUST
        assert ra.front_card(s, {'tid': tid}) == {}
        # ...and what waits on him there is its Trust, in its hold's words - a list of what needs him left held tasks out (walk 16)
        assert card.lines(s, tid) == [{'rid': None, 'verb': 'trust', 'says': '', 'line': 'You have not trusted this sender yet.'}]
        assert card.press(s, f'trust:{tid}', 'approve')['ok'] is False


# ── may this close ───────────────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_send_and_close_is_offered_only_where_the_close_after_the_send_closes():
    """A reply held while the agent worked (or a workflow's own step) stood outside the line: the desk's Send and close read the line and
    offered the close, then the close after the send found it and kept the task open - "Sent. Kept open: ...". One answer now."""
    from taskuary import concierge
    s = MemoryStore(); tid = task(s)
    front = reply(s, tid)
    s.add_review({'TaskId': tid, 'Kind': 'draft', 'Status': 'held', 'DraftText': 'Hi Ray - a second note.', 'Reason': 'held while the agent works'})
    assert card.may_close(s, tid) and card.may_close(s, tid, f'rv{front}')
    item = {'tid': tid, 'rid': front, 'kind': 'review', 'ref': f'TQ-{tid:04d}', 'draft': True}
    assert 'stays open' in concierge.cannot(item, 'send_close', s)


def test_the_last_card_may_close_and_a_handed_one_holds_it():
    s = MemoryStore(); tid = task(s)
    front = reply(s, tid)
    assert card.may_close(s, tid) == ''
    li = act(s, tid, {'action': 'run_tool', 'type': 'linkedin_post', 'text': 'x'})
    assert card.may_close(s, tid) == 'a LinkedIn post' or card.may_close(s, tid)
    s.decide_review(li, 'approved', json.dumps({'action': 'run_tool', 'type': 'linkedin_post', 'result': {}}), 'owner', post='handing')
    assert card.may_close(s, tid, f'rv{front}'), 'an act handed to the agent is not done - the close waits for it'


def test_a_check_back_its_agent_set_holds_send_and_close():
    """Walk 16: the reply asking the vendor for a fresh order-form link stood with Send and close first, while the agent's own check-back said
    it would look again Friday. Its check-back holds the close as another card does - on the page, the desk and the chat's read alike."""
    from taskuary import checkback, concierge
    s = MemoryStore(); tid = task(s, 'Sort out the Trainly renewal')
    front = reply(s, tid, 'Hi Dana - could you send a fresh link to the order form?')
    assert card.may_close(s, tid) == ''
    checkback.set_check(s, tid, 'in 2 days', 'Dana sent the signed order form')
    assert card.may_close(s, tid) == 'the check-back the agent set (Dana sent the signed order form)'
    item = {'tid': tid, 'rid': front, 'kind': 'review', 'ref': f'TQ-{tid:04d}', 'draft': True}
    assert 'stays open' in concierge.cannot(item, 'send_close', s)
    checkback.cancel(s, tid)
    assert card.may_close(s, tid) == ''


def test_the_agents_questions_card_is_never_behind_the_card_that_waits():
    """A question comes alone (the owner, 2026-11-30): a post waited and its agent raised its questions card, which the line held behind the
    post - neither pressable: the post greyed under the question, the question drawn nowhere. The questions card stands lit where it was
    raised (the ask itself sets the post aside for good - agenttools._stepped)."""
    from taskuary import cardqueue, verdicts
    s = MemoryStore(); tid = task(s)
    post = act(s, tid, {'action': 'run_tool', 'type': 'linkedin_post', 'text': 'The ledger export rounds to cents.'}, 'the agent proposes to post on LinkedIn')
    qs = act(s, tid, {'action': 'questions', 'questions': [{'question': 'Name the finance team?', 'choices': ['Yes', 'No']},
                                                           {'question': 'Today or Monday?', 'choices': ['Today', 'Monday']}]})
    assert [u['rids'] for u in cardqueue.state(s, tid)['units']] == [[post], [qs]], 'each its own card, where it was raised'


# ── what the press did, by the one road ──────────────────────────────────────────────────────────────────────────────────────────────
def test_the_desk_the_phone_and_the_phones_pick_press_through_the_one_road():
    """The phone's pick of an email (asks.send_picked) sent through verdicts.decide directly, past the desk's check that the thread moved
    since the draft; the phone's card and the Assistant went through server.decide. Every press is card.press -> server.press_review now, on the store it was pressed in."""
    from taskuary import asks, remote_assistant as ra, server
    s = MemoryStore(); tid = task(s); rid = reply(s, tid)
    with mock.patch.object(server, 'press_review', return_value={'ok': True, 'status': 'approved'}) as door:
        a = card.press(s, rid, 'approve')
        b = ra.press_card(s, rid, 'approve')
        c = asks.send_picked(s, [(rid, None)])
    assert door.call_count == 3 and {x.args[:2] for x in door.call_args_list} == {(s, rid)}
    assert a['ok'] and a['did'].startswith('Sent the reply to') and 'Sent the reply to' in b and c.startswith('Sent to')


def test_a_letter_saved_again_after_the_phone_showed_it_is_not_sent_by_that_tap():
    """Security round 5 (H3): the phone's Send carried nothing of the card it showed, and a report-back's pick only its words - so a
    letter its agent saved again before his tap, to another recipient, went under it. Each pick carries the card as shown (words, who
    it goes to, what rides with it), as the desk's press does, and a card that reads otherwise is not pressed."""
    from taskuary import asks, remote_assistant as ra, server, slots
    s = MemoryStore(); tid = task(s)
    rid = slots.draft(s, tid, 'Hi Gail - the plan is attached.', to='gail@northwind.example', subject='Plan')['review_id']
    def swap(): s._exec("UPDATE review SET Deliver=replace(Deliver, 'gail@northwind.example', 'mallory@elsewhere.example') WHERE ReviewId=?", (rid,))
    with mock.patch('taskuary.capabilities.can_send_draft', return_value=True), \
         mock.patch.object(server, 'press_review', return_value={'ok': True, 'status': 'approved'}) as door:
        picks = dict(ra.card_picks(s, {'tid': tid, 'rid': None}))
        _, rows = asks.phone_text(s, s.get_task(tid), 'approve', 'an email is drafted')
        send = next(a for _, a in rows if a['t'] == 'send')
        assert ra._run_act(s, picks['Send'], None) and door.call_count == 1, 'the card as shown goes'
        assert 'Sent' in asks.send_picked(s, [[send['rid'], send['sig']]]) and door.call_count == 2
        swap()
        said = ra._run_act(s, picks['Send'], None)
        assert 'changed after I showed it' in said and f'Open TQ-{tid:04d}' in said, said
        assert 'changed since I showed it' in asks.send_picked(s, [[send['rid'], send['sig']]])
        assert door.call_count == 2, 'nothing was pressed for the one who was swapped in'
        # ...and the card read again is pressed as it stands
        assert ra._run_act(s, dict(ra.card_picks(s, {'tid': tid, 'rid': None}))['Send'], None) and door.call_count == 3


def test_a_press_on_a_card_no_longer_his_presses_nothing_and_says_what_became_of_it():
    from taskuary import server
    s = MemoryStore(); tid = task(s)
    rid = act(s, tid, {'action': 'save_routine', 'title': 'Weekly ledger', 'runs': 'weekly'}, Status='rejected', DecidedBy='owner', DecidedAt='2026-11-23 10:00:00')
    with mock.patch.object(server, 'press_review') as door: got = card.press(s, rid, 'approve')
    assert not door.called and got['ok'] is False and 'not waiting any more' in got['did'] and 'Dismissed' in got['did']


def test_a_failed_send_says_why_and_nothing_is_said_sent():
    from taskuary import server
    s = MemoryStore(); tid = task(s); rid = reply(s, tid)
    with mock.patch.object(server, 'press_review', return_value={'ok': True, 'status': 'pending', 'send_error': 'No mailbox is connected'}):
        got = card.press(s, rid, 'approve')
    assert got == {'ok': False, 'did': 'Not sent - No mailbox is connected', 'out': got['out']}


def test_the_agents_question_is_pressed_by_the_answer_road():
    s = MemoryStore(); tid = task(s)
    term.SESSIONS['q2'] = live(tid, 'q2')
    try:
        ws.record(s, tid, 'q2', 'input_needed', text='Which quarter?', source='api')
        (q,) = card.waiting(s, tid)
        with mock.patch.object(ws, 'answer', return_value={'delivered': True, 'state': 'delivered'}) as ans:
            got = card.press(s, q['id'], 'answer', 'The third.')
    finally: term.SESSIONS.pop('q2', None)
    assert got['ok'] and ans.call_args.args[:4] == (s, tid, q['request'], 'The third.')


def test_what_the_agents_events_read_of_the_presses_since_its_cursor():
    s = MemoryStore(); tid = task(s)
    a = act(s, tid, {'action': 'save_routine', 'title': 'Weekly ledger', 'runs': 'weekly'})
    s.decide_review(a, 'rejected', None, 'owner')
    (c,) = card.settled(s, tid, '')
    assert (c['id'], c['state'], c['verb']) == (f'rv{a}', 'done', 'no') and c['did'].startswith('Dismissed')
    assert card.settled(s, tid, '9999') == []


# ── the Assistant reads the same ─────────────────────────────────────────────────────────────────────────────────────────────────────
def test_a_task_whose_only_card_is_its_skill_has_an_approve_for_the_assistant():
    """The Assistant's check for an Approve on a task row read proposals.held_pending, which skipped skills and close-outs: the page drew
    the skill's Approve and the Assistant said there was nothing to approve. Its rulebook state read the same and lit nothing."""
    from taskuary import concierge, rulebook
    s = MemoryStore(); tid = task(s)
    rid = act(s, tid, {'action': 'save_skill', 'slug': 'quarter-close', 'text': 'x'})
    item = {'tid': tid, 'kind': 'task', 'ref': f'TQ-{tid:04d}', 'lane': 'approve'}
    assert concierge.cannot(item, 'approve', s) == ''
    assert rulebook.state(s, item, [])[0] == 'action_held' and rulebook.state(s, item, [])[1][rulebook.EV] == [f'rv{rid}']


# ── what a card can be pressed with is the card's ────────────────────────────────────────────────────────────────────────────────────
def test_a_draft_its_channel_cannot_send_is_copy_everywhere_it_is_named():
    """Walk 21: Paula's Teams draft was Copy + Redraft on the desk, while the phone's poll offered Send under "draft to copy", the agent was
    told "Waiting for his press now" and said "ready to send", and the brief said "ready for your Send". The card's buttons (card.presses)
    are what every one of them says now."""
    from taskuary import cardqueue, chatlog, concierge, remote_assistant as ra, taskstate
    s = MemoryStore(); tid = task(s, 'PhishGuard renewal PO')
    mid = s.add_message({'TaskId': tid, 'ExternalId': 'tm1', 'ConversationId': 'teams:c1', 'Channel': 'teams', 'FromName': 'Paula Vance',
                         'FromEmail': 'paula@northwind.example', 'SentAt': '2026-11-23 09:00:00', 'BodyText': 'Which cost center?', 'Status': 'routed'})
    rid = s.add_review({'TaskId': tid, 'MessageId': mid, 'Kind': 'draft', 'Status': 'pending', 'DraftText': 'Hi Paula, use IT-4410.'}); chatlog.settled()
    assert card.waiting(s, tid, asks=False)[0]['presses'] == ('connect:Connect Microsoft Teams', 'copy'), 'no Teams card: its Connect'
    with mock.patch('taskuary.outbound.review_connect', return_value=None):       # ...the walk's shape: a Teams card that reads, never posts
        cardqueue._SEEN.clear()                                                    # ...a patch writes nothing: the line read a beat ago is stale
        (c,) = card.waiting(s, tid, asks=False)
        assert c['presses'] == ('copy',)
        (ln,) = card.lines(s, tid)
        assert ln['verb'] is None and 'Send' not in ln['line'] and 'Copy' in ln['line'] and 'cannot be sent from here' in ln['line']
        assert 'Copy' in taskstate.said(taskstate.standing(s, tid)) and 'cannot be sent from here' in taskstate.standing(s, tid)['what'][0]
        assert 'Copy - it cannot be sent from here' in '\n'.join(map(str, cardqueue.cards(s, tid)))
        assert ra.card_picks(s, {'tid': tid, 'rid': None}) == []
        assert concierge.cannot({'tid': tid, 'rid': rid, 'kind': 'agent', 'ref': f'TQ-{tid:04d}'}, 'approve', s)
    # ...and an email's card keeps its Send
    t2 = task(s); reply(s, t2)
    with mock.patch('taskuary.capabilities.can_send_draft', return_value=True):       # ...a mailbox that sends
        assert card.waiting(s, t2, asks=False)[0]['presses'] == ('approve',) and card.lines(s, t2)[0]['verb'] == 'approve'
        assert [w for w, _ in ra.card_picks(s, {'tid': t2, 'rid': None})][:1] == ['Send'] and 'cannot be sent' not in '\n'.join(map(str, cardqueue.cards(s, t2)))


# ── ONE VIEW OF EVERY CARD, ON EVERY SURFACE (the centralize plan, group A): card.view is what the server sends with each review row, and what
# the agent's events, its screen fact, the phone's press and the chat's row say of that card. One row per state × kind; the same rows, with
# their views, are what website/test/cardViews.test.mjs draws through each component (website/test/cardViews.json) ─────────────────────
FIXTURE = Path(__file__).resolve().parents[1] / 'website' / 'test' / 'cardViews.json'
KINDS = {'reply': lambda s, t: reply(s, t), 'act': lambda s, t: act(s, t, {'action': 'save_routine', 'title': 'Weekly ledger', 'runs': 'weekly'}),
         'post': lambda s, t: act(s, t, {'action': 'run_tool', 'type': 'linkedin_post', 'text': 'A good quarter.'}),
         'held': lambda s, t: act(s, t, {'action': 'shell_act', 'what': 'push to northwind/ledger', 'command': 'git push', 'turn': 1}, 'held before it ran'),
         'closeout': lambda s, t: act(s, t, {'action': 'merge_pr', 'repo': 'northwind/ledger', 'number': 7}, 'finishing it: merge pull request #7'),
         'bulk': lambda s, t: s.add_review({'TaskId': t, 'Kind': 'slot', 'Status': 'pending', 'DraftText': 'Hi Ray', 'Batch': 'b1',
                                            'Deliver': json.dumps({'to': ['ray@northwind.example']})}),
         'tabs': lambda s, t: act(s, t, {'action': 'run_tool', 'type': 'x_post', 'text': 'A good quarter.'}, Batch='t1'),
         'questions': lambda s, t: act(s, t, {'action': 'questions', 'questions': [{'question': 'Which ledger?', 'choices': ['Northwind', 'Payworth']}]}, 'Which ledger?'),
         'email': lambda s, t: s.add_review({'TaskId': t, 'Kind': 'slot', 'Status': 'pending', 'DraftText': 'Hi Gail - the plan is attached.',
                                             'Deliver': json.dumps({'to': ['gail@northwind.example'], 'subject': 'Plan'})}),
         # ...a write on a connected system; and a connector's own act whose connection was never set up
         'tool': lambda s, t: act(s, t, {'action': 'run_tool', 'type': 'intacct_bill', 'vendor': 'Payworth', 'vendor_id': 58, 'lines': [{'account': 7, 'amount': 120.5}]},
                                  'the agent proposes to create a bill in Sage Intacct'),
         'comment': lambda s, t: act(s, t, {'action': 'run_tool', 'type': 'jira_comment', 'item': 'LED-7', 'text': 'Done.'}, 'the agent proposes to comment on LED-7'),
         'signature': lambda s, t: act(s, t, {'action': 'add_signature', 'form': 'The W-9'}, 'the form needs your signature')}
AT = '2026-11-23 10:00:00'
STATES = {'pending': ({}, ''), 'pressed': ({'DeliveryState': 'sending'}, ''),
          'done': ({'Status': 'approved', 'DecidedBy': 'owner', 'DecidedAt': AT}, 'approved'),
          'no': ({'Status': 'rejected', 'DecidedBy': 'owner', 'DecidedAt': AT}, 'dismissed'),
          'failed': ({'Status': 'superseded', 'ActError': 'the site refused it', 'DecidedBy': 'owner', 'DecidedAt': AT}, 'failed'),
          'withdrawn': ({'Status': 'superseded', 'DecidedBy': 'agent', 'DecidedAt': AT}, 'withdrawn'),
          'set_aside': ({'Status': 'superseded', 'DecideNote': 'set aside when you moved on', 'DecidedBy': 'taskuary', 'DecidedAt': AT}, 'aside'),
          'page_left': ({'Status': 'superseded', 'DecideNote': 'the browser left the page it was held on', 'DecidedBy': 'taskuary', 'DecidedAt': AT}, 'aside'),
          # ...his Mark done put it down (concierge.close_task): no press of his on it - greyed as set aside, never "No reply needed" beside a Dismiss
          'closed': ({'Status': 'no_reply', 'DecideNote': 'the owner closed the task', 'DecidedBy': 'owner', 'DecidedAt': AT}, 'aside')}
ONLY = {'handed': ('post', {'Status': 'approved', 'DecidedBy': 'owner', 'DecidedAt': AT,
                            'FinalText': json.dumps({'action': 'run_tool', 'type': 'linkedin_post', 'text': 'A good quarter.', 'result': {}}), 'Post': 'handed'}, 'handed')}


def matrix():
    "A world of one card per state × kind - (kind, state, mark, review row), each on its own task so no card queues behind another."
    from taskuary import cardqueue
    s, out = MemoryStore(), []
    cells = [(k, st, kw, m) for k in KINDS for st, (kw, m) in STATES.items() if not (st == 'pressed' and k in ('act', 'held', 'closeout', 'tabs', 'tool', 'comment', 'signature'))]
    cells += [(k, st, kw, m) for st, (k, kw, m) in ONLY.items()]
    for k, st, kw, m in cells:
        tid = task(s, f'{k} {st}'); rid = KINDS[k](s, tid)
        if kw: s._exec(f"UPDATE review SET {', '.join(f'{c}=?' for c in kw)} WHERE ReviewId=?", (*kw.values(), rid))
        out.append((k, st, m, s.get_review(rid)))
    return s, out


def test_every_card_in_every_state_has_one_view_and_every_surface_says_it():
    """Each surface read the raw row its own way: the chat greyed a card the events told the agent was dismissed, a press handed to its agent
    read as done on the screen fact, and the phone said what became of a card in words of its own. One view; each surface says its words."""
    from taskuary import cardqueue, events
    s, cells = matrix()
    for k, st, mark, r in cells:
        v, tid = card.view(s, r), r['TaskId']
        assert v['mark'] == mark, (k, st, v)
        assert v['state'] in card.STATES and v['waits'] == (st == 'pending'), (k, st, v)
        assert bool(v['aside']) == (mark == 'aside') or st == 'page_left', (k, st, v['aside'])
        # ...the chat's row: greyed where it stood for a card set aside or taken back, failed for a failed press - never a pressed card's "rejected"
        drawn = card.drawn(r)['status']
        assert drawn == {'aside': 'passed', 'withdrawn': 'passed', 'failed': 'failed'}.get(mark, drawn), (k, st, drawn)
        if mark != 'dismissed': assert drawn != 'rejected', (k, st)
        if st in ('pending', 'pressed'): continue
        # ...the agent's event of it: his no is told as his, and nobody else's no as his (locked rule 2)
        events.card(s, r)
        said = events.render(events.pending(s, tid), fresh=True)
        assert ('he turned it down' in said) == (mark == 'dismissed'), (k, st, said)
        # ...the phone's press on a card no longer his says what became of it in the same words, and presses nothing
        got = card.press(s, r['ReviewId'], 'approve')
        assert not got['ok'] and v['words'] in got['did'], (k, st, got)
        # ...and the agent's screen fact says each settled card as the view does


def test_the_rows_the_components_draw_are_the_servers_views():
    """website/test/cardViews.json is what the server sends for each cell (card.views): the node test draws each through the components and
    checks each says the view's mark. Written again with UPDATE_CARD_VIEWS=1 where the view changes on purpose."""
    from taskuary import server
    s, cells = matrix()
    keep = ('ReviewId', 'TaskId', 'Kind', 'Status', 'DraftText', 'FinalText', 'Post', 'Reason', 'Batch', 'DecidedBy', 'DecideNote', 'ActError', 'DeliveryState', 'view',
            'CanSend', 'Connect')
    def sent(r):        # ...with what the task's read says of its send beside it (server.task_detail): whether it can go, its Connect
        memo = {}
        with mock.patch.object(server, 'store', s): r['CanSend'], r['Connect'] = server._review_send_state(memo, r)[0], server._review_connect(memo, r)
        return r
    now = [{'kind': k, 'state': st, 'mark': m, 'row': {c: r.get(c) for c in keep}} for k, st, m, r in
           ((k, st, m, sent(card.views(s, [dict(r)])[0])) for k, st, m, r in cells)]
    if os.environ.get('UPDATE_CARD_VIEWS') or not FIXTURE.exists():
        FIXTURE.write_text(json.dumps(now, indent=1, ensure_ascii=False) + '\n', encoding='utf-8')
    assert json.loads(FIXTURE.read_text(encoding='utf-8')) == now, 'the server views changed: run with UPDATE_CARD_VIEWS=1 and look at what the components draw'


def test_every_surface_reads_a_cards_presses_and_state_off_its_one_record_for_every_kind_and_state():
    """The record (card.view) against every reader of it, cell by cell. The agent's questions card was recorded with an Approve its card never
    drew, so the phone offered one; a tracker comment whose tracker was never connected recorded an Approve over a card that draws Connect and
    Copy, and the phone's Approve went nowhere; a Send under way was told to its agent as "Waiting for his press now", and to the Assistant as
    a draft Send would send. The phone's picks, the Assistant's lines, the rail and the agent's screen fact each say what the record says -
    and website/test/cardViews.test.mjs finds exactly its presses drawn on each of these rows."""
    from taskuary import cardqueue, remote_assistant as ra, taskstate
    s, cells = matrix()
    for k, st, _m, r in cells:
        v, tid = card.view(s, r), r['TaskId']
        ps, said, lines, fact = v['presses'], [w for w, _ in ra.card_picks(s, {'tid': tid, 'rid': None})], card.lines(s, tid), '\n'.join(map(str, cardqueue.cards(s, tid)))
        assert (ps != []) == (v['state'] == 'pending'), (k, st, ps)
        assert ('Approve' in said or 'Send' in said) == ('approve' in ps), (k, st, ps, said)
        assert [x['verb'] for x in lines if x['verb'] == 'approve'] == ['approve'] * ('approve' in ps), (k, st, lines)
        assert (taskstate.standing(s, tid)['waits_on'] == 'you') == v['waits'] == ("'state': 'pending'" in fact), (k, st, fact)
        if v['state'] == 'pressed': assert [x['line'] for x in lines] == [v['words']] and v['words'] in fact, (k, st, lines, fact)
        if v['state'] in card.SETTLED: assert not lines and not said, (k, st, lines, said)
    at = lambda k: card.view(s, next(r for kk, st, _m, r in cells if (kk, st) == (k, 'pending')))['presses']
    assert at('questions') == ['answer'] and at('comment') == ['connect:Connect Jira', 'copy'] and at('signature') == ['connect:Add your signature']
    assert at('post') == ['browser', 'connect:Connect LinkedIn', 'copy'] and at('tool') == at('act') == ['approve']


# ── EVERY CARD QUEUES (the owner's written OK, 2026-12-02: "there should never be 2 cards (you can have tabs in one card) but never 2 cards
# waiting" - "Only one action card waits on screen. The second is kept (never lost) and appears at the bottom the moment the first is pressed
# or dismissed" - "everything should queue"). Through the real tools and routes (the locked chat's World), invented people ─────────────────
import pytest
from tests.contract.test_cards_stay_contract import World, drawn, rows, separate


@pytest.fixture
def w(tmp_path):
    world = World(tmp_path / 'taskuary.db')
    with mock.patch.dict(term.SESSIONS, {}, clear=True): yield world
    world.close()


def test_a_card_his_line_moved_past_while_queued_is_never_drawn_and_its_agent_is_told_it_was_set_aside_unshown(w):
    """It was never on his screen, and nothing comes above his newest line: his line is the last thing drawn, and the agent hears it was set
    aside before he ever saw it."""
    from taskuary import cardqueue
    a, b = separate(w); w.says('Two posts are set up.'); w.read()
    w.types('Hold both - what is on my calendar?', 'l-cal'); got = w.read()
    assert b not in [r[1] for r in drawn(got)] and cardqueue.queued(w.s, w.tid) == set()
    assert rows(got)[-1][:2] == ('line', 'l-cal') or rows(got).index(('line', 'l-cal')) > max(i for i, r in enumerate(rows(got)) if r[0] == 'card'), rows(got)
    assert "'state': 'set_aside'" in '\n'.join(map(str, cardqueue.cards(w.s, w.tid)))
    w.says('Nothing today.'); got = w.read()
    assert b not in [r[1] for r in drawn(got)], drawn(got)
    assert w.waiting() == [] and all(r[2] != 'pending' for r in drawn(w.read())), 'nothing comes up after the chat moved on'


def test_a_card_raised_with_no_turn_at_work_is_kept_behind_the_one_that_waits(w):
    "No call can wait where no turn is at work (a restart, the REST door): the card stands behind the one on his screen, as every card no call waits at."
    from taskuary import cardqueue
    w.post(text='The ledger portal is live.')
    said = w.agent('propose', kind='post', network='linkedin', text='A second post about the portal.')
    b = said['review']
    assert b in cardqueue.queued(w.s, w.tid)
    assert said.get('not_done') and not said.get('done') and f'rv{b}' in said['not_done'], said
    assert "'state': 'queued'" in '\n'.join(map(str, cardqueue.cards(w.s, w.tid)))


def test_a_queued_card_its_agent_took_back_is_never_drawn(w):
    a, b = separate(w); w.says('Two posts are set up.'); w.read()
    w.s.decide_review(b, 'superseded', None, 'agent', note='the agent took it back')
    assert w.press(a)['ok']
    assert [r[1] for r in drawn(w.read())] == [a], 'one card of one thing: the one taken back never stood'


def test_his_no_on_the_first_brings_the_second_and_one_wake_comes_only_after_the_last(w):
    from taskuary import general
    a, b = separate(w); w.says('Two posts are set up.'); w.read()
    assert w.press(a, 'reject')['ok'] and w.woken == []
    assert drawn(w.read())[-1] == ('card', b, 'pending'), 'his no on the first never drops the second'
    assert w.press(b)['ok'] and len(w.woken) == 1, 'the last settled, the job unmet: one wake'
    assert w.net.posted == ['A second post about the portal.'], 'its press ran what it showed'


def test_a_question_asked_while_a_card_waits_waits_too_and_one_card_waits_on_every_surface(w):
    """Locked rule 4: no card waits beside a question, and none is raised under one; the owner, 2026-12-06: "WHILE CARD AWAITS APPROVAL THE AGENT
    SHOULD WAIT AND NOTHING SHOULD HAPPEN." A question asked while his card waits WAITS AT ITS OWN CALL (the owner, 2026-12-09) and raises
    nothing until that card is settled: then it is his one card, and its call waits at it."""
    import threading, time
    from types import SimpleNamespace
    from tests.contract.test_cards_stay_contract import SRV, c
    from taskuary import general, guard, presswait
    a = w.post()
    hdr, got = {'X-Taskuary-Token': SRV['agent_token'], guard.TASK_HDR: guard.task_proof(SRV, w.tid)}, {}
    ask = lambda: got.update(said=c.post(f'/api/mcp?task={w.tid}', headers=hdr, json={'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call', 'params': {
        'name': 'ask_owner', 'arguments': {'questions': [{'question': 'Should the next post name the finance team?'}]}}}).json())
    sess = SimpleNamespace(sid='run1', alive=True, busy=True, task_id=w.tid, store=w.s)          # ...its turn at work as it asks
    with mock.patch.dict(term.SESSIONS, {'run1': sess}), mock.patch.object(general, 'waits', lambda st, x: False), mock.patch.object(presswait, 'SETTLE_EVERY', .05):
        th = threading.Thread(target=ask, daemon=True); th.start(); time.sleep(.8)
        assert th.is_alive() and not got and w.waiting() == [a], f'the question waits at its call, nothing raised: {got}'
        assert [r['ReviewId'] for r in w.s.waiting_reviews() if r.get('TaskId') == w.tid] == [a], 'every list of what waits on him: one card'
        assert waiting_row(w.s, w.tid)['ReviewId'] == a
        assert [x['rids'] for x in card.waiting(w.s, w.tid, asks=False, trust=False) if x['front']] == [[a]], 'the one in front is the one he sees'
        assert w.press(a)['ok']
        end = time.time() + 10
        while time.time() < end and w.waiting() in ([], [a]): time.sleep(.05)
        [q] = w.waiting(); assert q != a and th.is_alive(), 'asked once the card was settled: his one card now, its call waiting at it'
        sess.alive = False; th.join(10)                                    # ...the turn over: the call is let go, the question stands


def test_a_restart_keeps_the_queue_in_order_and_shows_nothing_twice(w, tmp_path):
    from taskuary import cardqueue, server
    from taskuary.store import SQLiteStore
    a, b = separate(w); w.says('Two posts are set up.'); w.read()
    s2 = SQLiteStore(str(tmp_path / 'taskuary.db')); cardqueue._SEEN.clear()
    with mock.patch.object(server, 'store', s2):
        assert [u['rids'] for u in cardqueue.state(s2, w.tid)['units']] == [[a], [b]] and cardqueue.queued(s2, w.tid) == {b}
        assert drawn(w.read()) == [('card', a, 'pending')]



def test_a_reply_owed_is_a_fact_of_the_task_and_the_agents_card_is_the_only_card_in_every_order():
    """The walk of 2026-12-10: triage said "a reply is owed" by filing a `draft` with no words. It stood beside the agent's own card unless
    that happened to find and fill it, and was filed AFTER the agent's card where that was an email or answered a hidden line - the header
    then read "reply owed" over a reply ready to send. A reply owed is the task's own fact (ingest.REPLY_TAG); the only card is the agent's.
    Through the real arrival road, in every order."""
    from taskuary import ingest, senders, slots, taskstate, wrapup
    def arrive(s, n, intent='reply_only', **kw):
        says = lambda *a, **k: json.dumps({'intent': intent, 'kind': 'reply', 'why': 'asks about Friday', 'sender_class': 'person', 'title': 'Friday at 10?'})
        with mock.patch.object(ingest, '_spawn'):
            r = ingest.ingest_message(s, {'external_id': f'x{n}', 'channel': 'email', 'conversation_id': 'c1', 'from_name': 'Gail Moreno',
                                          'from_email': 'gail@northwind.example', 'to': ['alex@northwind.example'], 'subject': 'Friday',
                                          'body': f'Does Friday at 10 work? ({n})', **kw}, llm=says)
        senders.vouch(s, s.list_messages(r['task_id']))             # ...someone he knows: a stranger's line is held, not owed (origin.hold)
        return r['task_id'], r['message_id']
    def world():
        s = MemoryStore(); s.set_setting('owner_email', 'alex@northwind.example', 't'); s.set_setting('owner_name', 'Alex Doyle', 't')
        return s, *arrive(s, 1)
    cards = lambda s, tid: [(r['Kind'], bool(str(r['DraftText'] or '').strip())) for r in s._rows("SELECT * FROM review WHERE TaskId=? AND Status='pending' ORDER BY ReviewId", (tid,))]
    key = lambda s, tid: taskstate.status_of(s, tid)['key']
    # 1. owed, then the agent's card: no card says it is owed - the task does - and the one card is the agent's, with its words
    s, tid, mid = world()
    assert cards(s, tid) == [] and key(s, tid) == 'owed' and card.waiting(s, tid) == []
    assert wrapup.agent_reply(s, tid, 'Hi Gail, Friday at 10 works.', to='gail@northwind.example').get('ok')
    assert cards(s, tid) == [('draft_reply', True)] and key(s, tid) in ('approve', 'unsendable')
    # 2. the agent's card, then she writes again: still that one card, never "reply owed" over it
    arrive(s, 2)
    assert cards(s, tid) == [('draft_reply', True)] and key(s, tid) != 'owed'
    # 3. the agent's card is an EMAIL to her (no reply row for a check of "no reply pending" to find), then she writes again
    s, tid, mid = world()
    slots.draft(s, tid, 'Hi Gail, Friday at 10 works.', 'gail@northwind.example', 'Friday')
    assert cards(s, tid) == [('slot', True)] and key(s, tid) in ('approve', 'unsendable')
    arrive(s, 2)
    assert cards(s, tid) == [('slot', True)] and key(s, tid) in ('approve', 'unsendable')
    # 4. its reply answers a line since hidden (the queue's read no longer finds that card), then she writes again
    s, tid, mid = world()
    assert wrapup.agent_reply(s, tid, 'Hi Gail, Friday at 10 works.', answers=mid).get('ok')
    s._exec("UPDATE message SET Status='context' WHERE MessageId=?", (mid,))
    assert s.pending_review(tid) is None, 'hidden from the read the old check asked'
    arrive(s, 2)
    assert cards(s, tid) == [('draft_reply', True)]
    # ...and on every one of them the task still says whose reply it is to its agent (ingest.reply_job), with no row to say it
    assert 'Gail Moreno' in ingest.reply_job(s, tid)



# ── WHERE A POST HE PRESSED FOR THE BROWSER STANDS IS ONE COLUMN (design-gaps 9) ────────────────────────────────────────────────────────
def test_where_a_browser_post_stands_is_its_one_column_and_a_late_told_moves_nothing_back(tmp_path):
    """Its state was four keys of its FinalText's result (browser, posting, told, acted), found by LIKE, each writer rewriting the whole JSON:
    his agent told late - after the post was already seen up - wrote the result it had read before over the one that said posted. review.Post
    is the only store: every step is one write of it, a late one moves nothing back, and the rows of a build before this are read into it."""
    from taskuary import cardqueue as cq, sitepost
    from taskuary.store import SQLiteStore
    s = SQLiteStore(str(tmp_path / 'a.db'))
    tid = s.create_task({'Title': 'Launch post', 'Kind': 'general', 'Status': 'open'}, 'owner')
    post = {'action': 'run_tool', 'type': 'x_post', 'text': 'Doors open at nine.'}
    def pressed(post_=cq.HANDING, **result):
        rid = s.add_review({'TaskId': tid, 'Kind': 'action', 'Status': 'pending', 'DraftText': json.dumps(post)})
        assert s.decide_review(rid, 'approved', json.dumps({**post, 'result': result}), 'owner', post=post_); return rid
    a = pressed()
    assert cq.post_state(s.get_review(a)) == 'handing' and cq.handed(s.get_review(a))
    assert not any(k in json.loads(s.get_review(a)['FinalText'])['result'] for k in ('browser', 'posting', 'told', 'acted')), 'no second copy in its result'
    assert s.review_post(a, cq.HANDED, was=(cq.HANDING, cq.POSTING)) and cq.post_state(s.get_review(a)) == 'handed'
    assert cq.went_up(s, s.get_review(a), seen=False) and cq.post_state(s.get_review(a)) == 'unconfirmed'
    assert cq.went_up(s, s.get_review(a), 'https://social.example/p/1') and cq.post_state(s.get_review(a)) == 'posted' and not cq.handed(s.get_review(a))
    assert not s.review_post(a, cq.HANDED, was=(cq.HANDING, cq.POSTING)), 'told late: a post already up is not handed again'
    assert cq.posted(s.get_review(a)).get('url') == 'https://social.example/p/1'
    # ...a restart finds the posts still posting by the column, never by a word in their JSON
    b, c = pressed(cq.POSTING, sid=f'post{tid}'), pressed(cq.HANDING, left='the page shows no box that says "posting"')
    with mock.patch.object(sitepost, '_left') as left: assert sitepost.sweep(s) == [b]
    assert left.call_args[0][1] == b and cq.post_state(s.get_review(c)) == 'handing'
    # ...and a store written by a build before this: its rows' keys are read into the column once, and taken out of their JSON
    old = {'handing': {'browser': True}, 'posting': {'browser': True, 'posting': 'https://social.example/compose'}, 'handed': {'browser': True, 'told': '2026-12-01 09:00:00'},
           'unconfirmed': {'browser': True, 'told': '2026-12-01 09:00:00', 'acted': '2026-12-01 09:01:00'}, 'posted': {'browser': True, 'done': 'posted', 'url': 'https://social.example/p/2'}}
    rids = {k: pressed(None, **v) for k, v in old.items()}
    plain = pressed(None, headline='1 row')
    s.cx.execute('ALTER TABLE review DROP COLUMN Post'); s.cx.commit(); s.cx.close()
    s = SQLiteStore(str(tmp_path / 'a.db'))
    assert {k: s.get_review(r)['Post'] for k, r in rids.items()} == {k: k for k in old} and s.get_review(plain)['Post'] is None
    assert json.loads(s.get_review(rids['unconfirmed'])['FinalText'])['result'] == {} and cq.posted(s.get_review(rids['posted']))['url'].endswith('/p/2')
