"""EVERY BUTTON SNAPPY WHILE AGENTS WORK (the owner, 2026-12-14: "i need next/back and all buttons instant.." - "i need this perfectly snappy.
test every button in the entire app." His log: Next and Back 0.3-3.5 s while agents were working, 0.1-0.5 s idle - presses waited on other work,
never on their own). Each class of press, on the cold rail's home (600 tasks, 3,000 FYI, sixty senders nobody trusted) - COUNTED, NEVER TIMED
(the owner, 2026-12-11: "Test the code not the speed"): what a press reads that it never needed (every held task, the whole rail), and what it
waits on that is another writer's. The stopwatch behind these is tests/processing/measure_press_latency.py; the table, docs/plans/button-latency.md.
Invented people only."""
import time

import pytest
from fastapi.testclient import TestClient

from taskuary import origin, server
from tests.processing.test_cold_rail_after_restart import home, restarted  # noqa: F401 - the shared home

pytestmark = pytest.mark.timeout(300)
OWNER = {'X-Taskuary-Token': 'pytest-owner-token'}
c = TestClient(server.app)


def test_trust_judges_only_the_tasks_its_person_wrote_on(restarted, monkeypatch):
    """A TRUST IS A PERSON'S: the press remembers who wrote on its task (senders.vouch), so it can let go only a task one of them wrote on. It
    judged every held task in the home again - ~5,000 statements, a third of a second idle and over a second under an agent - to start the
    handful its person held. Here each of sixty strangers holds ten tasks: one press judges that person's, and starts every one of them."""
    s, tids = restarted
    held = [t for t in tids if s.get_task(t)['Status'] not in ('done', 'dropped') and origin.hold(s, t)]
    assert len(held) > 100, 'the home holds a stranger\'s words on most open tasks'
    pressed = held[0]
    sender = s.list_messages(pressed)[0]['FromEmail']
    theirs = sorted(t for t in held[1:] if any(m['FromEmail'] == sender for m in s.list_messages(t)))
    judged, starts, real = [], [], origin._hold
    monkeypatch.setattr(origin, '_hold', lambda st, tid, *a, **k: judged.append(tid) or real(st, tid, *a, **k))
    monkeypatch.setattr(server, '_trusted_starts', lambda tid, lifted=True: starts.append(tid) or 'started')
    r = c.post(f'/api/tasks/{pressed}/trust', headers=OWNER)
    assert r.status_code == 200 and r.json()['started'] == 'started', r.text
    assert sorted(r.json().get('released') or []) == theirs and sorted(starts) == sorted([pressed, *theirs]), 'every task of theirs started'
    assert set(judged) <= {pressed, *theirs}, f'the press judged {len(set(judged) - {pressed, *theirs})} tasks nobody on it wrote'
    assert all(origin.hold(s, t) for t in held if t not in (pressed, *theirs)), 'a task another stranger wrote stays held'


def test_trust_starts_a_task_the_app_stopped_before_judging(restarted, monkeypatch):
    """A task's origin is written by the chat log's worker: the app stopped before it got there, and the task had none - Trust on its sender
    passed it by, held for good."""
    s, tids = restarted
    held = [t for t in tids if s.get_task(t)['Status'] not in ('done', 'dropped') and origin.hold(s, t)]
    sender = s.list_messages(held[0])[0]['FromEmail']
    other = next(t for t in held[1:] if any(m['FromEmail'] == sender for m in s.list_messages(t)))
    with s.lock: s.cx.execute('UPDATE task SET Origin=NULL WHERE TaskId=?', (other,)); s.cx.commit()
    monkeypatch.setattr(server, '_trusted_starts', lambda tid, lifted=True: 'started')
    r = c.post(f'/api/tasks/{held[0]}/trust', headers=OWNER)
    assert other in (r.json().get('released') or []), r.text


@pytest.mark.parametrize('press', ['open', 'remind'])
def test_a_press_that_looks_its_row_up_never_waits_on_another_writers_census(restarted, monkeypatch, press):
    """A row opened (walk/open) or a task put away from the table (Remind me) reads its one row by its key (funnel.next_item's keyed build). While
    an agent writes every few milliseconds the membership worker is never caught up, and the lookup waited for it - SETTLE_WAIT, twice: 3.2 s
    under load for a row already on his screen. The row is read as it stands; only a lookup that finds nothing it names waits."""
    import sys
    from taskuary import funnel, processing_all, railwalk
    s, tids = restarted
    funnel.pile(s)
    row = next(r for r in railwalk.line(railwalk._known(s)) if r.get('tid'))
    agent = next(t for t in tids if s.get_task(t)['Status'] == 'open' and t != int(row['tid']))
    s.add_comment(agent, 'agent', 'agent', 'still at the letters')          # ...an agent's line, its census not yet reconciled
    assert s.processing_reconcile_status()['pending'], 'the worker is behind the agent'
    waited, real = [], processing_all.wait_settled
    def wait(st, *a, **k):
        if 'processing_unread' in sys._getframe(1).f_code.co_filename: waited.append(1)
        return real(st, *a, **k)
    monkeypatch.setattr(processing_all, 'wait_settled', wait)
    if press == 'open': r = c.post('/api/walk/open', headers=OWNER, json={'key': row['key'], 'fyi': 50, 'light': True})
    else:
        monkeypatch.setattr(__import__('taskuary.concierge', fromlist=['on_table']), 'on_table',
                            lambda st, op: funnel.next_item(st, row['key'], include_surfaced=True) is not None)
        r = c.post(f"/api/tasks/{row['tid']}/remind", headers=OWNER, json={'until': '2027-01-04'})
    assert r.status_code == 200, r.text
    assert not waited, f'the press waited on the membership worker {len(waited)} times for a row it could read'


def _desk(s, tids):
    "His own task with a thread, and the presses he makes on it and around it - each a fresh press (its own card, its own task)."
    import json
    from taskuary import railwalk
    own = s.create_task({'Title': 'October close', 'Kind': 'general', 'Status': 'open', 'Source': 'email', 'OriginBase': 'owner'}, 'owner')
    for j in range(20):
        s.add_message({'TaskId': own, 'Channel': 'email', 'ExternalId': f'oct-{j}', 'ConversationId': 'oct', 'Subject': 'October close',
                       'FromName': 'Erin Blake', 'FromEmail': 'erin@northwind.example', 'SourceName': 'alex@northwind.example',
                       'BodyText': f'line {j} on the close', 'Status': 'routed', 'Direction': 'in', 'SentAt': f'2026-11-2{j % 7} 09:00:00'})
    deliver = json.dumps({'channel': 'email', 'to': ['erin@northwind.example'], 'subject': 'October close'})
    card = {'send': lambda: s.add_review({'TaskId': own, 'Kind': 'slot', 'Status': 'pending', 'DraftText': 'Done. Alex', 'Reason': 'a reply', 'Deliver': deliver}),
            'approve': lambda: s.add_review({'TaskId': own, 'Kind': 'action', 'Status': 'pending', 'Origin': 'agent', 'Reason': 'a split',
                                             'DraftText': json.dumps({'action': 'break_out', 'title': 'Split the close'})}),
            'dismiss': lambda: s.add_review({'TaskId': own, 'Kind': 'draft', 'Status': 'pending', 'DraftText': 'A draft', 'Reason': 'drafted'})}
    opened = [t for t in tids if s.get_task(t)['Status'] == 'open']
    fyi = [r['MessageId'] for r in s._rows("SELECT MessageId FROM message WHERE TaskId IS NULL AND Status='filed' ORDER BY MessageId DESC LIMIT 5")]
    at = lambda: next(r['key'] for r in railwalk.line(railwalk._known(s)) if r.get('tid'))
    walk = lambda how: lambda: c.post(f'/api/walk/{how}', headers=OWNER, json={'light': True, 'fyi': 50, 'from_key': at()})
    decide = lambda kind, verb: lambda: c.post(f'/api/reviews/{card[kind]()}/decide', headers=OWNER, json={'verb': verb})
    return {
        'next': walk('next'), 'back': walk('back'),
        'open': lambda: c.post('/api/walk/open', headers=OWNER, json={'key': at(), 'fyi': 50, 'light': True}),
        'done': lambda: c.post('/api/walk/leave', headers=OWNER, json={'key': f'task:{opened[-1]}', 'how': 'done', 'fyi': 50, 'light': True}),
        'all read': lambda: c.post('/api/funnel/settle', headers=OWNER, json={'key': f'msg:{fyi[0]}', 'verb': 'done', 'pressed': 'All read', 'fyi': 50}),
        'send': decide('send', 'approve'), 'approve': decide('approve', 'approve'), 'dismiss': decide('dismiss', 'reject'),
        'line': lambda: c.post(f'/api/tasks/{own}/assistant/messages', headers=OWNER, json={'text': 'And the sheet, please'}),
        'reply': lambda: c.post(f'/api/messages/{fyi[1]}/reply', headers=OWNER, json={}),
        'remind': lambda: c.post(f'/api/tasks/{opened[-2]}/remind', headers=OWNER, json={'until': '2027-01-04'}),
        'stop': lambda: c.post(f'/api/tasks/{own}/agent/stop', headers=OWNER),
        'new': lambda: c.post('/api/tasks', headers=OWNER, json={'Title': 'Call Gail about Trainly seats'}),
        'setting': lambda: c.patch('/api/settings', headers=OWNER, json={'name': 'calendar_enabled', 'value': '0'}),
    }


PRESSES = ['next', 'back', 'open', 'done', 'all read', 'send', 'approve', 'dismiss', 'line', 'reply', 'remind', 'stop', 'new', 'setting']


@pytest.mark.parametrize('press', PRESSES)
def test_no_press_builds_the_rail_or_waits_on_the_census_while_an_agent_writes(restarted, monkeypatch, press):
    """EVERY PRESS ANSWERS ITS OWN WORK (the owner's log, 2026-12-14: presses 0.3-3.5 s while agents worked, never on their own work). While an
    agent writes a step and a line every few milliseconds, each press is made, and on its own thread: never the whole rail built (the page
    reads it behind the answer), and never a wait for the membership worker to catch up with the agent's writes."""
    import sys, threading
    from unittest import mock
    from taskuary import funnel, general, outbound, processing_all, proposals
    s, tids = restarted
    monkeypatch.setattr(outbound, 'send_out', lambda *a, **k: {'channel': 'email', 'to': k.get('to') or []})
    monkeypatch.setattr(outbound, 'send_block', lambda *a, **k: '')
    monkeypatch.setattr(proposals, '_run', lambda *a, **k: {'done': True})
    monkeypatch.setattr(general, 'say_line', lambda *a, **k: None)
    started = mock.MagicMock(); started.return_value.send_prompt.return_value = 'On it.'
    monkeypatch.setattr(general, 'start_session', started)
    go = _desk(s, tids)[press]
    funnel.pile(s)
    agent_tid = next(t for t in tids if s.get_task(t)['Status'] == 'open')
    # ...the press runs on the server's worker thread, never this one: what is counted is any thread but the agent's
    stop, agent = threading.Event(), set()
    def works():
        agent.add(threading.get_ident()); k = 0
        while not stop.wait(0.005):
            k += 1
            with s.one_write():
                s.add_worker_event({'TaskId': agent_tid, 'Sid': 'busy', 'Kind': 'tool', 'Text': f'step {k}'})
                s.add_comment(agent_tid, 'agent', 'agent', f'still at it, step {k}')
    built, waited, real_build, real_wait = [], [], funnel.build, processing_all.wait_settled
    def build(*a, **k):
        if threading.get_ident() not in agent and k.get('keys') is None: built.append(1)
        return real_build(*a, **k)
    def wait(st, *a, **k):
        if threading.get_ident() not in agent and 'processing_unread' in sys._getframe(1).f_code.co_filename: waited.append(1)
        return real_wait(st, *a, **k)
    monkeypatch.setattr(funnel, 'build', build); monkeypatch.setattr(processing_all, 'wait_settled', wait)
    th = threading.Thread(target=works, daemon=True); th.start()
    try:
        import time; time.sleep(0.05)
        r = go()
    finally:
        stop.set(); th.join()
    assert r.status_code < 300, r.text
    assert not built, f'{press} built the whole rail {len(built)} times inside the press'
    assert not waited, f'{press} waited on the membership worker {len(waited)} times for the agent\'s writes'



def test_a_press_down_the_operations_road_reads_the_tables_row_off_the_rail_it_knows(restarted, monkeypatch):
    """Every press down the operations road (a priority, a step's tick, a chip, Reopen) asks first whether its act is about the item on the
    Assistant's table (concierge.on_table), and while an agent wrote it looked that row up again - a keyed build over the whole snapshot,
    50-70 ms and hundreds of statements - only to read which task the row is. A row's task does not move under it: the rail the walk knows
    says. Here the walk has a row up, an agent writes, and a priority is pressed on another task."""
    import threading
    from taskuary import funnel
    s, tids = restarted
    c.post('/api/walk/start', headers=OWNER, json={'light': True, 'fyi': 50}).raise_for_status()
    other = next(t for t in tids if s.get_task(t)['Status'] == 'open')
    s.add_comment(next(t for t in reversed(tids) if s.get_task(t)['Status'] == 'open'), 'agent', 'agent', 'still at the letters')
    looked, real = [], funnel.build
    monkeypatch.setattr(funnel, 'build', lambda *a, **k: (looked.append(k.get('keys')) if k.get('keys') else None, real(*a, **k))[1])
    o = c.post('/api/operations', headers=OWNER, json={'kind': 'task.update', 'target': other, 'params': {'priority': 'urgent'}}).json()
    r = c.post(f"/api/operations/{o['id']}/execute", headers=OWNER, json={'version': o['version']})
    assert r.status_code == 200 and r.json()['status'] == 'done', r.text
    assert not looked, f'the press looked rows up again: {looked}'


def test_a_close_makes_no_order_key_for_the_rows_it_kept(restarted, monkeypatch):
    """Mark done answers off the line it had, less the row it closed - a new list of the same rows - and the line made every row's order key
    again for it (railwalk.line): ~2,700 keys a close on this home, a third of the press. A row of the last line keeps its key; only a row
    the line never had is keyed."""
    from taskuary import funnel, railwalk
    s, tids = restarted
    first = c.post('/api/walk/start', headers=OWNER, json={'light': True, 'fyi': 50}).json()
    at = (c.post('/api/walk/next', headers=OWNER, json={'light': True, 'fyi': 50, 'from_key': first['item']['key']}).json().get('item') or {}).get('key')
    rows = len(railwalk.line(railwalk._known(s)))
    keys, real = [], funnel.order_key
    monkeypatch.setattr(funnel, 'order_key', lambda item: keys.append(1) or real(item))
    tid = next(r['tid'] for r in railwalk.line(railwalk._known(s)) if r.get('tid') and s.get_task(int(r['tid']))['Status'] == 'open')
    r = c.post('/api/walk/leave', headers=OWNER, json={'key': f'task:{tid}', 'how': 'done', 'fyi': 50, 'light': True, 'from_key': at})
    assert r.status_code == 200, r.text
    assert len(keys) < 50, f'a close made {len(keys)} order keys over a line of {rows}'


def test_trust_on_a_chat_sender_known_by_name_alone_starts_their_other_held_task(monkeypatch):
    """A chat line with no address is its sender's by name (senders.chat_key), and the vouch remembers them so: Trust on one of their tasks
    lets the other go - the narrowing reads people by the key the vouch keeps, never by an address alone."""
    from taskuary import chatlog
    from taskuary.testing import MemoryStore
    s = MemoryStore(); monkeypatch.setattr(server, 'store', s)
    def line(subject):
        t = s.create_task({'Title': subject, 'Kind': 'general', 'Source': 'teams', 'Status': 'open'}, 'router')
        s.add_message({'TaskId': t, 'Channel': 'teams', 'SourceName': 'Northwind', 'FromEmail': '', 'FromName': 'Omar Keller',
                       'Subject': subject, 'BodyText': 'Can you look at this?', 'Status': 'routed', 'ConversationId': f'chat-{subject}'})
        return t
    a, b = line('Invoice question'), line('Contract renewal')
    # ...and somebody with an address on the first too: read by addresses alone, the press would know only them
    s.add_message({'TaskId': a, 'Channel': 'teams', 'SourceName': 'Northwind', 'FromEmail': 'paula@vendor.example', 'FromName': 'Paula Vance',
                   'Subject': 'Invoice question', 'BodyText': 'Adding my numbers.', 'Status': 'routed', 'ConversationId': 'chat-Invoice question'})
    assert origin.hold(s, a) and origin.hold(s, b), 'a stranger by name holds both'
    assert chatlog.settled(10)
    starts = []; monkeypatch.setattr(server, '_trusted_starts', lambda tid, lifted=True: starts.append(tid) or 'started')
    r = c.post(f'/api/tasks/{a}/trust', headers=OWNER)
    assert r.status_code == 200 and r.json().get('released') == [b] and sorted(starts) == [a, b], r.text


def test_a_chip_on_a_row_the_rail_knows_never_looks_it_up_while_an_agent_writes(restarted, monkeypatch):
    """A chip under a row (Not ours, Chase, Put on my list) read its row through a keyed build over the whole snapshot before it proposed -
    50-70 ms, and every time while an agent wrote. The rail the walk knows has the row; only one off it, or whose task moved, is looked up."""
    from taskuary import funnel, railwalk
    s, tids = restarted
    funnel.pile(s)
    row = next(r for r in railwalk.line(railwalk._known(s)) if not r.get('tid') and r.get('kind') != 'idea')
    s.add_comment(next(t for t in tids if s.get_task(t)['Status'] == 'open'), 'agent', 'agent', 'still at the letters')
    looked, real = [], funnel.build
    monkeypatch.setattr(funnel, 'build', lambda *a, **k: (looked.append(k.get('keys')) if k.get('keys') else None, real(*a, **k))[1])
    p = c.post('/api/concierge/propose', headers=OWNER, json={'verb': 'not_ours', 'key': row['key'], 'table': True, 'press': True}).json()
    assert p.get('id'), p
    r = c.post(f"/api/operations/{p['id']}/execute", headers=OWNER, json={'version': p['version']})
    assert r.status_code == 200 and r.json()['status'] == 'done', r.text
    assert not looked, f'the chip looked rows up again: {looked}'


def _long_chat(s, turns=60, steps=20, files=100):
    "A task of ~1,300 chat rows and a folder of files, every turn over - an agent's long week on one job."
    from taskuary import chatlog, outputs, turnend
    tid = s.create_task({'Title': 'Weekly drafts', 'Kind': 'general', 'Status': 'open', 'Source': 'manual', 'OriginBase': 'owner'}, 'owner')
    for t in range(turns):
        chatlog.put(s, tid, 'line', f'l:{t}', {'text': f'next round {t}', 'at': time.time() - 10_000 + t})
        for k in range(steps):
            chatlog.feed(s, tid, f'run{t}', 'acp', {'sessionUpdate': 'tool_call', 'toolCallId': f'c{k}', 'title': f'read notes {k}', 'kind': 'read',
                                                    'status': 'completed', 'content': [{'type': 'content', 'content': {'type': 'text', 'text': 'x' * 400}}]})
        chatlog.feed(s, tid, f'run{t}', 'acp', {'sessionUpdate': 'agent_message_chunk', 'messageId': f'm{t}', 'content': {'type': 'text', 'text': 'Round done.'}})
        chatlog.flush(s, tid)
        with s.lock:
            for r in s.cx.execute("SELECT * FROM chatlog WHERE TaskId=? AND Kind='turn' AND State NOT IN ('done','stopped','failed')", (tid,)).fetchall():
                turnend.close_row_(s, dict(r), 'done')
            s.cx.commit()
    (d := outputs.folder(tid)).mkdir(parents=True, exist_ok=True)
    for k in range(files): (d / f'draft-{k}.md').write_text('draft ' * 50)
    return tid


def test_a_streamed_step_reads_none_of_what_its_chat_stands_on_again(restarted, monkeypatch):
    """A STEP IS ITS CHAT'S ROW, NOT ITS TASK'S STATE (his live app, 2026-12-15: an agent streaming on a 1,300-row task - the task's read 1.9 s, its
    conversation 3.1 s, a walk move 3.3 s; 50-200 ms quiet). Each step the agent streamed moved its chat's one name, and every read named by it
    was made again whole: the task's read (~50 statements), its agent's state (its files walked, its cards, its history). A step moves the chat's
    Steps (store.CHAT_INPUTS), the rows drawn from it are served anew, and what the chat stands on beside them is read once a name (chatlog.stood).
    The page reads while the agent streams - the task, its conversation, its open, Next and Back - and none of it is made again."""
    from taskuary import chatlog
    s, tids = restarted
    tid = _long_chat(s)
    assert s._one('SELECT COUNT(*) AS n FROM chatlog WHERE TaskId=?', (tid,))['n'] > 1_200
    c.post('/api/walk/start', headers=OWNER, json={'light': True, 'fyi': 50}).raise_for_status()
    rev = {}
    def conv():
        r = c.get(f'/api/tasks/{tid}/conversation', headers=OWNER, params={'rev': rev.get('c', '')}); rev['c'] = r.json()['rev']; return r
    at = lambda: c.get('/api/funnel/pile?fyi=50', headers=OWNER).json().get('walk', {}).get('on') or ''
    reads = {'task': lambda: c.get(f'/api/tasks/{tid}', headers=OWNER), 'conversation': conv,
             'open': lambda: c.get(f'/api/tasks/{tid}/open?ahead=1', headers=OWNER),
             'next': lambda: c.post('/api/walk/next', headers=OWNER, json={'light': True, 'fyi': 50, 'from_key': at()}),
             'back': lambda: c.post('/api/walk/back', headers=OWNER, json={'light': True, 'fyi': 50, 'from_key': at()})}
    for go in reads.values(): go().raise_for_status()                    # ...the page has read them all once
    made, real = [], server._assistant_payload
    monkeypatch.setattr(server, '_assistant_payload', lambda t, *a, **k: (made.append(t), real(t, *a, **k))[1])
    ran = {k: 0 for k in reads}
    for n in range(5):
        chatlog.feed(s, tid, 'live', 'acp', {'sessionUpdate': 'tool_call', 'toolCallId': f'go{n}', 'title': f'draft {n}', 'kind': 'edit', 'status': 'in_progress'})
        chatlog.feed(s, tid, 'live', 'acp', {'sessionUpdate': 'tool_call_update', 'toolCallId': f'go{n}', 'status': 'completed'})
        for k, go in reads.items():
            if k == 'task': ran[k] = max(ran[k], _count(s, monkeypatch, lambda: go().raise_for_status()))
            else: go().raise_for_status()
    assert not [t for t in made if t == tid], f'the agent\'s state was made again {made.count(tid)} times for five streamed steps'
    assert ran['task'] < 15, f'the task\'s read ran {ran["task"]} statements after a streamed step'


def _count(s, monkeypatch, go) -> int:
    from tests.processing.test_cold_rail_after_restart import _traced
    reads = _traced(s, monkeypatch)
    try: go()
    finally:
        for cx in (s.cx, s._rail_cx, *s._readers):
            if cx is not None: cx.set_trace_callback(None)
    return len(reads)
