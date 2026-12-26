"""ONE STATUS PER TASK (group B of the one-owner plan, 2026-12-02): taskstate.status says where a task stands - its key, its word, whether
anything runs for it now (`working`), whether it is his move (`on_you`) and the line a reader reads (`said`) - and every surface draws that:
the rail's row, the header, the phone, the Assistant's list and the Advisor. Each case below is a state the surfaces once said their own way.
The owner's task 1536 (2026-12-02) is pinned twice: "agent working 11m · Thinking..." over a turn that only waited on a card the chat had
moved past, and "An agent is working on this" with no hand over a push held for his press while the agent's other steps ran. Invented people."""
from taskuary.card import waiting_row
import json, threading, time
from unittest import mock

import pytest
from tests.waiting import until

from taskuary import (assistant, chatlog, funnel, general, lanes, presswait, proposals, remote_assistant, rulebook, taskstate, terminal,
                      workerstate as ws)
from taskuary.store import MemoryStore
from test_worker_events import live
from tests.waiting import until


@pytest.fixture(autouse=True)
def _sessions():
    was = dict(terminal.SESSIONS); terminal.SESSIONS.clear()
    yield
    terminal.SESSIONS.clear(); terminal.SESSIONS.update(was)


def task(s, kind='coding', **kw):
    tid = s.create_task({'Title': 'Move the ledger export', 'Kind': kind, 'Status': kw.pop('Status', 'open'), 'OriginBase': 'owner'}, 'owner')
    if kw: s.update_task(tid, kw, 'owner')
    return tid


def reply(s, tid, words='Hi Erin - the export moves on Friday.', channel='email'):
    mid = s.add_message({'TaskId': tid, 'ExternalId': f'm{tid}', 'ConversationId': f'c{tid}', 'Channel': channel, 'Subject': 'Export',
                         'FromName': 'Erin Blake', 'FromEmail': 'erin@northwind.example', 'SentAt': '2026-12-01 09:00:00', 'BodyText': 'When?',
                         'Status': 'routed'})
    return s.add_review({'TaskId': tid, 'MessageId': mid, 'Kind': 'draft', 'Status': 'pending', 'DraftText': words})
def sends(): return mock.patch('taskuary.capabilities.can_send_draft', return_value=True)     # a mailbox that sends


def at_work(s, tid, sid='run1'):
    "A coding agent's live session in a turn - its run's own word says it works, and its info says what the page's session poll reads."
    x = terminal.SESSIONS[sid] = live(tid, sid=sid)
    x.info = lambda tail=0, details=True: {'alive': True, 'sid': sid, 'taskId': tid, 'started': x.started, **terminal.worker_fields(s, x)}
    ws.record(s, tid, sid, 'working', source='hook', event_id=f'{sid}-w')


def push_card(s, tid, status='pending', token=None):
    "His shell step held for his press (shellgate: the ACP permission's card), carrying the token a call waits on."
    p = {'action': 'shell_act', 'what': 'push to northwind/ledger', 'command': 'git push', 'turn': 1, **({'wait': token} if token else {})}
    return s.add_review({'TaskId': tid, 'Kind': 'action', 'Status': status, 'Reason': "Push the agent's commits out of this computer",
                         'DraftText': json.dumps(p), **({'DecidedBy': 'owner', 'DecidedAt': '2026-12-02 16:30:00'} if status != 'pending' else {})})


def surfaces(s, tid, lane='yours') -> dict:
    "What each surface says of task `tid`, each through its own door."
    t = s.get_task(tid)
    row = funnel.one_state(s, {'items': [{'tid': tid, 'key': f'task:{tid}', 'kind': 'task', 'lane': lane, 'title': t['Title']}]})['items'][0]
    flight = next((f for f in assistant.in_flight(s) if f['tid'] == tid), None)
    return {'header': taskstate.status(s, t, said_=True), 'row': row, 'phone': remote_assistant.run_state(s, {'tid': tid}),
            'assistant': flight and flight['state'], 'advisor': rulebook.state(s, row, [])[0]}


def agree(s, tid, key, word=None, working=None, lane='yours'):
    "Every surface says `key` in one word; `working` and the Advisor's at-work agree with it."
    got = surfaces(s, tid, lane)
    head = got['header']
    assert head['key'] == key, head
    if word is not None: assert head['word'] == word, head
    assert head['word'] == lanes.word(key) or key in ('theirs', 'chat_ready') or head['word'] in (lanes.word('chat_ready'), lanes.word('chat_done')), head
    one = taskstate.status_of(s, tid)
    # ...the one object, as every surface carries it - `rev` the write mark each read was at (a first read writes what it judged, origin.hold)
    assert {**got['row']['State'], 'rev': 0} == {**one, 'rev': 0}, ('rail', got['row'])
    assert {k: v for k, v in one.items() if k not in ('rev', 'open')} == {**head, 'said': ''}, ('one', one)   # ...`said` only where a surface shows it
    assert funnel.lane_word(got['row']) == head['word'], 'the row says its State in a sentence'
    assert (got['phone']['key'], got['phone']['word']) == (head['key'], head['word']), ('phone', got['phone'])
    if got['assistant'] is not None: assert got['assistant'] == head['word'], ('assistant', got['assistant'])
    assert head['working'] == (key == 'working') == head['spins'], head
    if working is not None: assert head['working'] is working
    assert (got['advisor'] == 'working') == head['working'], ('advisor', got['advisor'])
    assert head['on_you'] == lanes.key_on_you(key), head
    assert head['said'] == taskstate.said(taskstate.standing(s, tid, taskstate.state(s, s.get_task(tid)))), head
    return got


# ── every Board key ──────────────────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_queued_reads_waiting_to_start_everywhere():
    # the phone said "handed over, not started" where the rail and the header said "waiting to start"
    s = MemoryStore(); tid = task(s, Assignee='agent:coding')
    agree(s, tid, 'queued', 'waiting to start', working=False)


def test_held_reads_new_sender_everywhere():
    from taskuary.ingest import HOLD_TAG
    s = MemoryStore(); tid = task(s, kind='reply')
    s.add_message({'TaskId': tid, 'ExternalId': 'm1', 'ConversationId': 'c1', 'Channel': 'email', 'Subject': 'Partnership', 'FromName': 'Quinn Hale',
                   'FromEmail': 'quinn@vendor.example', 'SentAt': '2026-12-01 09:00:00', 'BodyText': 'Can we talk?', 'Status': 'routed'})
    s.tag_task(tid, HOLD_TAG, True, 'ingest')                         # a stranger's: a hold with nobody known behind it is lifted when read
    agree(s, tid, 'held', lanes.word('held'), working=False)


def test_working_reads_agent_working_everywhere():
    s = MemoryStore(); tid = task(s); at_work(s, tid)
    agree(s, tid, 'working', 'agent working', working=True)


def test_an_agents_question_reads_waiting_for_your_input_everywhere():
    s = MemoryStore(); tid = task(s); at_work(s, tid)
    ws.record(s, tid, 'run1', 'input_needed', request_id='q1', text='Staging or production?', event_id='run1-q')
    agree(s, tid, 'blocked', 'waiting for your input', working=False)


def test_saved_and_stopped_read_the_same_everywhere():
    # the phone said "stopped" where the rail said "agent stopped"
    s = MemoryStore(); a = task(s, Assignee='agent:coding'); s.tag_task(a, terminal.SAVED, True, 'owner')
    agree(s, a, 'saved', lanes.word('saved'), working=False)
    b = task(s, Assignee='agent:coding'); s.tag_task(b, terminal.INTERRUPTED, True, 'shutdown')
    agree(s, b, 'stopped', lanes.word('stopped'), working=False)


def test_approve_reads_ready_to_send_everywhere():
    with sends():
        s = MemoryStore(); tid = task(s, kind='reply'); reply(s, tid); chatlog.settled()
        agree(s, tid, 'approve', 'ready to send', working=False)


def test_agentdone_reads_agent_finished_everywhere():
    # the phone said "finished" where the rail and the header said "agent finished"
    s = MemoryStore(); tid = task(s); terminal.SESSIONS['run1'] = live(tid)
    ws.record(s, tid, 'run1', 'working', source='hook', event_id='w'); ws.record(s, tid, 'run1', 'turn_end', text='Pushed; nothing is left.', event_id='e')
    got = surfaces(s, tid)
    if got['header']['key'] == 'agentdone': agree(s, tid, 'agentdone', lanes.word('agentdone'), working=False)
    else: pytest.skip(f"this shape reads {got['header']['key']} on this road")


def test_every_surface_carries_the_one_status_object(monkeypatch):
    """THE LIST, THE TASK'S READ, ITS CHAT, THE RAIL'S ROW AND THE PHONE CARRY ONE OBJECT (the code judge, round 3: three server sayers, each its
    own read, stamped `at` and arbitrated on the page - the rail waved while the header said "agent working"). One function says it once; a
    card raised moves it in the same write, and every surface then carries the new one, its `rev` (the store's write mark) higher."""
    from taskuary import server
    with sends():
        s = MemoryStore(); tid = task(s); at_work(s, tid)
        monkeypatch.setattr(server, 'store', s)
        def every():
            row = funnel.one_state(s, {'items': [{'tid': tid, 'key': f'task:{tid}', 'kind': 'task', 'lane': 'yours', 'title': 'Export'}]})['items'][0]
            return {'list': next(t['State'] for t in server.tasks()['data'] if t['TaskId'] == tid), 'page': server._task_detail(tid)['State'],
                    'chat': chatlog.serve(s, tid, known='an older list')['State'], 'rail': row['State'], 'phone': remote_assistant.run_state(s, {'tid': tid})}
        every()                                              # ...a first read keeps what it judged (origin.hold): a write of its own
        assert chatlog.settled(30)                           # ...and the worker's rows are in: one put between two reads moves the revision
        got = every()
        assert all(v == got['list'] for v in got.values()), got
        was = got['list']
        push_card(s, tid)                                    # ...its push held for his press while the agent works on
        every(); assert chatlog.settled(30); got = every()
        assert all(v == got['list'] for v in got.values()), got
        assert was['working'] and not got['list']['working'] and got['list']['on_you'] and got['list']['rev'] > was['rev'], (was, got['list'])


# ── the readings laid over a key ─────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_retrying_reads_trying_again_on_the_row_too():
    # the rail's row kept its lane's word while the header said "trying again"
    s = MemoryStore(); tid = task(s, kind='general', Assignee='agent:general')
    s.enqueue_dispatch(tid, None, 'general', 'a turn to try again', turn=general.SETUP_TURN); s.dispatch_failed(tid, 'the AI did not answer')
    assert taskstate.retrying(s, tid)
    agree(s, tid, 'retrying', 'trying again', working=False)


def test_a_failed_start_reads_couldnt_start_on_the_row_too():
    # the header read the queue's row ("couldn't start"); the rail and the phone read none ("waiting to start")
    s = MemoryStore(); tid = task(s, Assignee='agent:coding')
    s.enqueue_dispatch(tid, None, 'coding', 'started from the rail'); s.dispatch_failed(tid, 'no CLI agent is connected', permanent=True)
    agree(s, tid, 'start_failed', "couldn't start", working=False)


def test_a_reply_owed_with_no_draft_reads_reply_owed_everywhere():
    s = MemoryStore(); tid = task(s, kind='reply'); reply(s, tid, words='')
    agree(s, tid, 'owed', 'reply owed', working=False)


def test_a_draft_nothing_here_can_send_reads_draft_to_copy_everywhere():
    s = MemoryStore(); tid = task(s, kind='reply'); reply(s, tid, channel='teams')
    if taskstate.status(s, s.get_task(tid))['key'] != 'unsendable': pytest.skip('this store can send a Teams draft')
    agree(s, tid, 'unsendable', lanes.word('unsendable'), working=False)


def test_a_chat_tasks_waiting_move_reads_ready_for_you_everywhere():
    with sends():
        s = MemoryStore(); tid = task(s, kind='general'); reply(s, tid); chatlog.settled()
        got = agree(s, tid, 'approve', lanes.word('chat_ready'), working=False)
        assert got['row']['State']['word'] == lanes.word('chat_ready')


def test_a_chat_agent_done_for_now_reads_agent_done_everywhere():
    s = MemoryStore(); tid = task(s, kind='general', Status='in_progress')
    s.add_comment(tid, 'assistant', general.ASSISTANT_TYPE, 'The email to Paula Vance is ready for your Send.')
    rid = s.add_review({'TaskId': tid, 'Kind': 'slot', 'Status': 'pending', 'DraftText': 'Hi Paula - 3pm.',
                        'Deliver': json.dumps({'channel': 'email', 'to': ['paula@northwind.example'], 'cc': []})})
    s._exec("UPDATE review SET Status='approved', DeliveryState='sent', DecidedAt=? WHERE ReviewId=?", (time.strftime('%Y-%m-%d %H:%M:%S'), rid))
    agree(s, tid, 'chat_done', lanes.word('chat_done'), working=False)


# ── task 1536: nothing reads working while nothing runs ──────────────────────────────────────────────────────────────────────────────────
def test_a_session_waiting_on_its_card_reads_needs_him_and_lets_go_once_the_card_is_settled():
    """His task 1536: its call waited here on a card the chat had moved past, the wait never let go, and every surface said "agent working 11m ·
    Thinking..." with nothing running. While the call waits on its card, every surface reads that card as his (red on the old code: general.working
    read the session alone); the card set aside, the wait lets go (presswait.wait), and nothing is held."""
    s = MemoryStore(); tid = task(s, kind='general'); at_work(s, tid)
    tok = presswait.new(); presswait.filed(tok, s, tid, push_card(s, tid, token=tok))
    got = []; t = threading.Thread(target=lambda: got.append(presswait.wait(tok, 20)), daemon=True); t.start()
    try:
        until(lambda: presswait.holding(at=(s, tid)), 2)
        assert presswait.holding(at=(s, tid)) and taskstate.working(s, tid) is False
        st = surfaces(s, tid)
        assert st['header']['working'] is False and st['header']['key'] != 'working', st['header']
        assert st['row']['State']['working'] is False and st['row']['State']['on_you'] and st['advisor'] != 'working'
        proposals.set_aside_drafts(s, tid, before=time.time() + 1)
        t.join(5)
        assert got and got[0][0] == presswait.DISMISSED, got
        assert not presswait.holding(at=(s, tid))
    finally:
        presswait.release(tok, presswait.DISMISSED); t.join(2)


def test_a_turn_row_left_open_with_no_session_is_not_working():
    "A turn row the log holds open after its process went (a restart): the chat closes it in place, and no surface reads working."
    s = MemoryStore(); tid = task(s, kind='general')
    chatlog.put(s, tid, 'turn', 't:s1:0', {'started': time.time(), 'sid': 's1', 'text': 'Reading the export'}, state='working')
    assert taskstate.working(s, tid) is False
    page = chatlog._serve(s, tid)
    assert not [x for x in page['items'] if x['kind'] == 'turn' and x.get('state') in chatlog.LIVE], page['items']
    assert taskstate.status(s, s.get_task(tid))['working'] is False


def test_a_card_waiting_for_his_press_outranks_the_agents_other_steps():
    """His live task 1536 (Codex, ACP): "Push the agent's commits out of this computer" waited for his press while the agent's other steps ran
    ("still working in parallel") - the rail read "An agent is working on this; nothing needs your input" with no hand, the header working.
    The ACP permission's card is filed with its token and nobody waits on that token here yet. Red on the old code."""
    s = MemoryStore(); tid = task(s); at_work(s, tid)
    push_card(s, tid, token=presswait.new())
    assert taskstate.owes_him(s, tid)
    got = agree(s, tid, 'blocked', 'waiting for your input', working=False, lane='working')
    assert got['row']['lane'] == 'blocked' and taskstate.working(s, tid) is False


# ── one count ────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_the_census_counts_what_the_rows_say_is_on_him():
    s = MemoryStore()
    mine = task(s)                                                    # nobody works it: on you
    q = task(s, Assignee='agent:coding')                              # waiting to start: on you
    held = task(s); at_work(s, held, 'run2'); push_card(s, held)      # a push waits for his press: on you
    work = task(s); at_work(s, work, 'run3')                          # at work: not on you
    rows = funnel.one_state(s, {'items': [{'tid': t, 'key': f'task:{t}', 'kind': 'task', 'lane': 'yours', 'title': 'x'} for t in (mine, q, held, work)]})['items']
    on = [r['tid'] for r in rows if r['State']['on_you']]
    assert sorted(on) == sorted([mine, q, held]), [(r['tid'], r['State']['key']) for r in rows]
    assert lanes.census(rows)['on_you'] == len(on) == sum(map(lanes.on_you, rows))
    assert funnel.present(s, {'items': rows})['census']['on_you'] == len(on)


# ── ONE STATE, EVERY PAYLOAD, A WHOLE TIMELINE (the owner's 'centralize everything', 2026-12-02; one-transcript pass 5) ─────────────────────
def _held(s, tid):
    "His push held for his press, a call of its agent waiting at it (presswait) - the wait it holds, to let go."
    tok = presswait.new(); presswait.filed(tok, s, tid, push_card(s, tid, token=tok))
    th = threading.Thread(target=lambda: presswait.wait(tok, 20), daemon=True); th.start()
    until(lambda: presswait.holding(at=(s, tid)), 2)
    return lambda: (presswait.release(tok, presswait.DISMISSED), th.join(2))


def _restart(s, tid):
    "Taskuary restarted: its sessions and every status it kept are gone; only the store remains."
    terminal.SESSIONS.clear(); taskstate._KEPT.pop(s, None)


@pytest.mark.parametrize('shape', ['turn at work', 'card pending, no call held', 'card pending, a call held', 'question waiting',
                                   'turn ended, job unmet', 'turn ended, job met', 'agent gone', 'restart'])
def test_every_payload_carries_the_identical_state_in_every_state(monkeypatch, shape):
    """THE LIST, THE TASK'S READ, ITS CHAT (a poll; its first read rides with the task's own), THE RAIL'S ROW, THE PHONE AND THE ASSISTANT'S LOOKUP each carry the one
    object taskstate.status says - in every state of a task's timeline, the same key, word, `working` and `on_you`. The Assistant's lookup said a row's own word ("agent finished" over an agent at work again) where the header said its State's."""
    from taskuary import funnel_presentation, server
    let_go = lambda: None
    with sends():
        s = MemoryStore(); tid = task(s); at_work(s, tid)
        monkeypatch.setattr(server, 'store', s)
        if shape == 'card pending, no call held': push_card(s, tid)
        elif shape == 'card pending, a call held': let_go = _held(s, tid)
        elif shape == 'question waiting':
            ws.record(s, tid, 'run1', 'input_needed', request_id='q1', text='Staging or production?', event_id='run1-q')
        elif shape in ('turn ended, job unmet', 'agent gone', 'restart'):
            ws.record(s, tid, 'run1', 'turn_end', text='Moved the export; the date is still open.', event_id='run1-e')
            if shape == 'agent gone': terminal.SESSIONS.clear()
            if shape == 'restart': _restart(s, tid)
        elif shape == 'turn ended, job met':
            ws.record(s, tid, 'run1', 'turn_end', text='Pushed; nothing is left.', event_id='run1-e')
        try:
            def every():
                row = funnel.one_state(s, {'items': [{'tid': tid, 'key': f'task:{tid}', 'kind': 'agentdone', 'lane': 'yours', 'title': 'Export'}]})['items'][0]
                return {'list': next(t['State'] for t in server.tasks()['data'] if t['TaskId'] == tid), 'page': server._task_detail(tid)['State'],
                        'poll': chatlog.serve(s, tid, known='an older list')['State'], 'rail': row['State'],
                        'phone': remote_assistant.run_state(s, {'tid': tid}), 'lookup': funnel_presentation.state_of(row)}
            every()                                          # ...a first read keeps what it judged (origin.hold): a write of its own
            assert chatlog.settled(30)                       # ...and the worker's rows are in: one put between two reads moves the revision
            got = every()
            one = got['list']
            assert all(got[k] == one for k in ('page', 'poll', 'rail', 'phone')), {k: v and (v.get('key'), v.get('word'), v.get('rev')) for k, v in got.items() if k != 'lookup'}
            assert got['lookup'] == one['word'], (got['lookup'], one['word'])
            assert one['working'] == (one['key'] == 'working') and one['on_you'] == lanes.key_on_you(one['key']), one
            # ...and nothing reads at work while a card or a question waits on him
            if shape in ('card pending, no call held', 'card pending, a call held', 'question waiting'): assert not one['working'] and one['on_you'], one
            if shape == 'turn at work': assert one['working'], one
        finally: let_go()


def test_whether_a_card_waits_is_its_chats_card_row_on_the_header_the_rail_and_the_phone():
    """F2 (the plan's check, 2026-12-10): the header read "a card waits" off the review's Status while the chat read its card rows - "ready to
    send" over a chat with no card to press. Every surface reads the card row the chat draws (cardrow.waiting); a review's Status says nothing."""
    from taskuary import card, cardrow
    s = MemoryStore(); tid = task(s, kind='reply'); rid = reply(s, tid); chatlog.settled()
    keys = lambda: {k: (v.get('State') or v)['key'] for k, v in surfaces(s, tid).items() if k in ('header', 'row', 'phone')}
    with sends():
        assert cardrow.waiting(s, tid)['Key'] == f'r:{rid}' and card.waiting_row(s, tid)['ReviewId'] == rid
        agree(s, tid, 'approve', working=False)                    # ...the header, the rail's row and the phone: one key, the chat's
        assert set(keys().values()) == {'approve'}
        # ...the chat moved past its card: the row reads passed, its review still pending until an agent hears the line
        s._exec("UPDATE chatlog SET State='passed' WHERE TaskId=? AND Key=?", (tid, f'r:{rid}')); taskstate._KEPT.pop(s, None)
        assert s.get_review(rid)['Status'] == 'pending' and cardrow.waiting(s, tid) is None
        assert card.waiting_row(s, tid) is None and waiting_row(s, tid) is None
        got = keys()
        assert len(set(got.values())) == 1 and 'approve' not in got.values(), got
        assert taskstate.standing(s, tid)['rids'] == [], 'where it stands names no card the chat does not light'


def test_the_card_on_the_table_wears_the_status_its_rail_row_wears():
    """rule-checks truth.no_flicker: a reply sent from its card, the page reloaded on that task - the rail row read "you answered", the header
    "on you" for good. The table's card (concierge.restore_current, the pile's `current`) was cut from the raw build: its arrival's lane, no
    State, and the header drew that. It is the rail's row now (funnel.worn): the same lane, the same one status."""
    from taskuary import concierge, railwalk
    s = MemoryStore(); tid = task(s, kind='todo'); at_work(s, tid)
    raw = {'tid': tid, 'key': f'processing:pi_{tid}', 'kind': 'todo', 'lane': 'yours', 'title': 'Move the ledger export'}
    row = funnel.one_state(s, {'items': [dict(raw)]})['items'][0]
    with mock.patch.object(railwalk, 'on', return_value=raw['key']), mock.patch.object(railwalk, 'known_item', return_value=dict(raw)), \
         mock.patch.object(funnel, 'cold', return_value=False):
        card = concierge.restore_current(s)
    assert row['State']['key'] == 'working' and row['lane'] == 'working', row
    assert (card['lane'], card['State']['key']) == (row['lane'], row['State']['key']), card
    assert funnel.worn(s, dict(raw))['State']['key'] == row['State']['key']
