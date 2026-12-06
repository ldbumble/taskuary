"""A TURN THE RESTART CUT KEEPS WHAT IT SAID (the product audit, 2026-11-08). A long ask ran 70 seconds - seven steps and "I've collected the
pricing..." - and a restart erased it all: the turn lived only in the process until it filed its reply, and nothing in the chat said it was
cut. The trace is on disk as it grows; at start-up a turn still there is filed with its words, its steps and one quiet line. Invented world."""
import json, types


from taskuary import general, sessionrecord
from taskuary.store import MemoryStore


def turn(s, tid):
    "A session mid-turn, as send_prompt leaves it, its trace written through _remember_trace."
    me = types.SimpleNamespace(task_id=tid, busy=True, trace=[{'type': 'start', 'session': {}}], trace_revision=0, _trace_detail=lambda k, d: d)
    for k, n, d in [('tool_call', 'WebSearch', {'args': {'query': 'expense tools pricing'}}), ('progress', 'thinking', 'Compare per seat.'),
                    ('progress', 'text', "I've collected the pricing for Spendly and Payworth."), ('live', 'assistant', 'scrolling')]:
        general.GeneralSession._remember_trace(me, k, n, d)
    return me


def test_a_cut_turn_is_filed_with_its_words_its_steps_and_one_line():
    s = MemoryStore(); tid = s.create_task({'Title': 'Expense tools for Northwind', 'Kind': 'general', 'Status': 'open'}, 'owner')
    turn(s, tid)
    assert general.keep_cut_turns(s) == [tid]
    got = [c for c in s.list_comments(tid) if c['ActorType'] == general.ASSISTANT_TYPE]
    assert len(got) == 1 and got[0]['Body'].startswith("I've collected the pricing") and got[0]['Body'].endswith(general.CUT)
    kept = [json.loads(x) for x in sessionrecord._gen_path(tid).read_text(encoding='utf-8').splitlines()]
    assert kept[-1]['reply'] == got[0]['CommentId'] and [x['k'] for x in kept[-1]['steps']][:2] == ['tool', 'thought']
    assert general.keep_cut_turns(s) == [], 'taken off disk once filed'


def test_a_cut_turn_tells_him_to_type_only_while_nothing_else_carries_it_on():
    """Walk 38: a restart cut a turn whose browser click waited his press; his press after the restart woke the agent and it answered - and
    "type to carry on" stood over that answer. A card that waits is the way on - no line at all under it (the owner, 2026-12-03: "No line,
    card just waits") - and once a turn after a cut one begins its line asks nothing.
    AND NOTHING ON SCREEN MOVES FOR IT (the owner's approved design, 2026-12-02: the chat only grows at its foot - a filed answer drawn above
    a card already on screen was the same reordering as a page drawn under one): the card stays after the step it came after, the turn's
    line under it, and his press moves nothing."""
    import time
    from taskuary import chatlog, conversation
    s = MemoryStore(); tid = s.create_task({'Title': 'Register Northwind on the portal', 'Kind': 'general', 'Status': 'open'}, 'owner')
    general.wait_line(s, tid, 'Register us on the vendor portal', line_id='l-1'); conversation.hear(s, tid, ['l-1'], turn=True)
    chatlog.step(s, tid, 'sid1', 'call-1', {'k': 'tool', 'name': 'browser', 'what': 'Filled the sign-up form'}, state='completed')
    rid = s.add_review({'TaskId': tid, 'Kind': 'action', 'Status': 'pending', 'Origin': 'agent', 'Reason': 'held before it ran: click Submit',
                        'DraftText': json.dumps({'action': 'browser_act', 'sid': 'fx', 'site': 'portal.vendor.example', 'what': 'click Submit', 'command': 'click Submit'})})
    chatlog.advance(s, tid)
    time.sleep(1.1); turn(s, tid); general.keep_cut_turns(s)            # sleep is the point: the restart in a later second than the card (whole-second stamps)
    said = lambda: [c['Body'] for c in s.list_comments(tid) if c['ActorType'] == general.ASSISTANT_TYPE]
    assert 'restarted' not in said()[-1], said()            # ...the owner, 2026-12-03: "No line, card just waits"
    def drawn():
        t = next(x for x in chatlog.serve(s, tid)['items'] if x['kind'] == 'turn')
        return t, [s_['text'] if s_['k'] == 'said' else s_['what'] for s_ in t['steps']], [(c['review'], c['after']) for c in t['cards']]
    t, steps, cards = drawn()
    assert steps == ['Filled the sign-up form'] and 'restarted' not in str(t.get('tail') or '') and cards == [(rid, 's:sid1:call-1')], (steps, cards, t.get('tail'))
    time.sleep(1.1); s.decide_review(rid, 'approved', None, 'owner'); chatlog.advance(s, tid)      # sleep is the point: his press in a later second
    assert drawn()[2] == cards, 'his press moves nothing'
    other = s.create_task({'Title': 'Expense tools', 'Kind': 'general', 'Status': 'open'}, 'owner')
    turn(s, other); general.keep_cut_turns(s)
    cut = [c['Body'] for c in s.list_comments(other) if c['ActorType'] == general.ASSISTANT_TYPE]
    assert cut[-1].endswith(general.CUT) and cut[-1].startswith("I've collected the pricing")
    general.carried_on(s, other)                                     # ...a turn after it begins (send_prompt)
    now = [c['Body'] for c in s.list_comments(other) if c['ActorType'] == general.ASSISTANT_TYPE]
    assert now[-1] == cut[-1][:-len(general.CUT)] + general.CUT_ON and general.CARRY_ON not in now[-1], now


def test_a_turn_that_ended_here_leaves_nothing_and_a_closed_task_gets_no_cut_line():
    s = MemoryStore()
    tid = s.create_task({'Title': 'Vendor list', 'Kind': 'general', 'Status': 'open'}, 'owner')
    turn(s, tid); sessionrecord.drop_live(tid)                       # the turn's own end (send_prompt's finally)
    gone = s.create_task({'Title': 'Old ask', 'Kind': 'general', 'Status': 'done'}, 'owner')
    turn(s, gone)
    assert general.keep_cut_turns(s) == []
    assert not [c for t in (tid, gone) for c in s.list_comments(t) if c['ActorType'] == general.ASSISTANT_TYPE]


def test_a_turn_that_said_nothing_yet_still_says_it_was_cut():
    s = MemoryStore(); tid = s.create_task({'Title': 'Board pack', 'Kind': 'general', 'Status': 'open'}, 'owner')
    sessionrecord.keep_live(tid, [{'type': 'start'}, {'type': 'tool_call', 'name': 'Read', 'detail': {'args': {'file': 'pack.pdf'}}}])
    general.keep_cut_turns(s)
    assert [c['Body'] for c in s.list_comments(tid) if c['ActorType'] == general.ASSISTANT_TYPE] == [general.CUT]


def test_a_turn_whose_cli_died_part_way_keeps_its_steps_and_its_failure_where_it_happened(tmp_path):
    """THE SAME SHAPE AS A RESTART'S CUT, ON A LIVE CLI (chat-render, 2026-11-18): a turn read a file and its CLI exited. It filed nothing, so the
    chat drew its failure only while it was the task's last word - and once he wrote again the turn read "1 step" with no reason under it, and
    the next turn's clock counted from the dead one's start ("working 12s" the moment he pressed Enter). Invented world."""
    from unittest import mock
    from taskuary import clipool, conversation, terminal
    from test_general_turn_ends_short import a_claude, researcher
    import unittest
    # ...its patches stopped when it ends: thrown away, they stayed on for every later test in the run (CI, 2026-11-18: "No AI is connected"
    # across a shard), and its turn's steps kept in its own folder, never a folder another test's task 1 wrote into
    from contextlib import ExitStack
    from taskuary import session_artifacts
    stack = ExitStack(); case = unittest.TestCase(); case.addCleanup = stack.callback
    stack.enter_context(mock.patch.object(session_artifacts, 'root', lambda: tmp_path))
    a_claude(case)
    with stack: _died_part_way(case)


def _died_part_way(case):
    from unittest import mock
    from taskuary import clipool, conversation, terminal
    from test_general_turn_ends_short import researcher
    s = MemoryStore(); tid = researcher(s)
    def dies(profile, prompt, trace, resume=None, **kw):
        trace('tool_call', 'Read', {'tool_call_id': 'tu1', 'args': {'file_path': 'gail.txt'}}); trace('tool_result', 'tu1', {'result': 'Hi Alex'})
        trace('progress', 'text', "Gail's note asks for the renewal terms.")
        raise RuntimeError(clipool.MID_TURN)
    with mock.patch.dict(terminal.SESSIONS, {}, clear=True), mock.patch('taskuary.agents.run_cli', side_effect=dies):
        sess = general.start_session(s, tid, pick='cli:claude')
        try: sess.send_prompt('Draft the reply to Gail', pick='cli:claude')
        except Exception: pass
    turns = lambda: [x for x in conversation.items(s, tid)['items'] if x['kind'] == 'turn']
    now = turns()
    # ...its words where it said them, after its read, and not again under it (chatlog.read: the words that streamed are its rows, `tail` the rest)
    assert len(now) == 1 and now[0]['state'] == 'failed' and [x['k'] for x in now[0]['steps']] == ['tool', 'said'] and not now[0].get('tail'), now
    assert now[0]['text'] == "Gail's note asks for the renewal terms." and 'middle of its turn' in now[0]['fail'], now
    # ...and once he writes again, it still says so, where it happened - and the next turn's clock is its own
    s.add_comment(tid, 'owner', general.USER_TYPE, 'Carry on, please')
    s.add_comment(tid, 'assistant', general.ASSISTANT_TYPE, 'The reply to Gail is drafted.')
    later = turns()
    assert later[0]['id'] == now[0]['id'] and later[0]['state'] == 'failed' and later[0]['fail'] == now[0]['fail'], later
    assert later[0]['text'] == now[0]['text'] and later[1]['text'] == 'The reply to Gail is drafted.', later
    assert later[1]['started'] is None or later[1]['started'] >= now[0]['ended'] - 1, later


def test_a_long_turn_keeps_every_step_it_took():
    """A LONG SESSION'S TURN NEVER LOSES ITS FIRST STEPS (chat-render, 2026-11-18): the trace kept only its newest 100 events, and every tool
    call is three or four of them (the call, its live line, its result, the result's line) - at its 26th call the turn at work lost its first
    steps off the top, and the turn was filed with only what was left. The live lines are narration of the same work: they make room first."""
    s = MemoryStore(); tid = s.create_task({'Title': 'Vendor audit for Northwind', 'Kind': 'general', 'Status': 'open'}, 'owner')
    me = types.SimpleNamespace(task_id=tid, busy=True, trace=[{'type': 'start', 'session': {}, 'at': 1.0}], trace_revision=0, _trace_detail=general.GeneralSession._trace_detail)
    for i in range(60):
        general.GeneralSession._remember_trace(me, 'tool_call', 'Read', {'tool_call_id': f'tu{i}', 'args': {'file_path': f'vendor-{i}.txt'}})
        general.GeneralSession._remember_trace(me, 'live', 'claude', f'→ Read: vendor-{i}.txt')
        general.GeneralSession._remember_trace(me, 'tool_result', f'tu{i}', {'result': 'x' * 5000})
        general.GeneralSession._remember_trace(me, 'live', 'claude', '· ' + 'x' * 200)
    tools = [x['text'] for x in sessionrecord.trace_steps(me.trace) if x['k'] == 'tool']
    assert tools == [f'vendor-{i}.txt' for i in range(60)], tools[:3]
    assert me.trace[0]['type'] == 'start', 'the turn keeps its start (keep_cut_turns: its files)'
    assert len(json.dumps(me.trace)) < 160_000, 'and no more is served on a read than the newest 100 events were (~150K here)'

def test_one_cut_turn_that_cannot_be_filed_loses_none_of_the_others():
    """Every cut turn is taken off disk as it is read; one whose steps could not be written (a full disk) stopped the loop, and every cut
    turn after it was gone - its owner's line heard, nothing under it, no line saying it was cut."""
    from unittest import mock
    s = MemoryStore()
    a = s.create_task({'Title': 'Venues', 'Kind': 'general', 'Status': 'open'}, 'owner')
    b = s.create_task({'Title': 'Payroll export', 'Kind': 'general', 'Status': 'open'}, 'owner')
    turn(s, a); turn(s, b)
    real = sessionrecord.keep_turn
    def full(tid, *x):
        if tid == min(a, b): raise OSError('No space left on device')
        return real(tid, *x)
    with mock.patch.object(sessionrecord, 'keep_turn', full):
        got = general.keep_cut_turns(s)
    assert max(a, b) in got
    for t in (a, b):
        assert [c for c in s.list_comments(t) if c['ActorType'] == general.ASSISTANT_TYPE and c['Body'].endswith(general.CUT)], t


def test_a_long_command_keeps_its_key_so_its_step_reads_as_a_script_never_as_json():
    """The HIPAA walk, 2026-11-21: a 6,000-character inline script was kept as {'summary': <the JSON of every argument>}, and the step line
    read 'ran {"command": "python -c ...'. Each argument is cut on its own, its key kept, its end marked."""
    script = 'python -c "' + 'print(1)\n' * 900 + '"'
    got = general.GeneralSession._trace_detail('tool_call', {'tool_call_id': 't1', 'args': {'command': script, 'description': 'Build the deck'}})
    assert set(got['args']) == {'command', 'description'} and got['args']['description'] == 'Build the deck'
    assert got['args']['command'].startswith('python -c "print(1)') and got['args']['command'].endswith('…')
    assert len(got['args']['command']) == general.ARG_CHARS + 1


def test_a_turn_that_dies_while_its_card_waits_draws_nothing_under_the_card_and_his_press_is_the_way_on(tmp_path):
    """The recorded walk of 0.4.6.43 (Claude CLI): the agent handed him a sign-in step, its call held at the card; at 90 s the CLI's turn
    failed with an empty error, and the chat drew "It stopped without saying why" and Try again UNDER the card that still waited (locked rule
    10: nothing after a card that waits). The card is the way on - his press wakes the agent (rule 3) - so the dead turn draws nothing more:
    no failed line, no error step, no Try again; the agent still hears why it stopped, as its next turn. Invented world."""
    from contextlib import ExitStack
    import unittest
    from taskuary import session_artifacts
    stack = ExitStack(); case = unittest.TestCase(); case.addCleanup = stack.callback
    from unittest import mock
    from test_general_turn_ends_short import a_claude
    stack.enter_context(mock.patch.object(session_artifacts, 'root', lambda: tmp_path))
    a_claude(case)
    with stack: _died_under_its_card(case)


def _died_under_its_card(case):
    from unittest import mock
    from taskuary import conversation, events, terminal
    from taskuary.testing import Factory
    from test_general_turn_ends_short import researcher
    s = MemoryStore(); tid = researcher(s)
    def dies(profile, prompt, trace, resume=None, **kw):
        trace('progress', 'text', 'The portal needs you signed in first.')
        Factory(s).review(tid, draft='Hi Gail, the renewal terms are attached.')       # ...the card it raised, waiting for his press
        raise RuntimeError('')                       # ...the CLI's turn failed with an empty error, its held call cut
    with mock.patch.dict(terminal.SESSIONS, {}, clear=True), mock.patch('taskuary.agents.run_cli', side_effect=dies):
        sess = general.start_session(s, tid, pick='cli:claude')
        try: sess.send_prompt('Read the renewal terms on the portal', pick='cli:claude')
        except Exception: pass
    items = conversation.items(s, tid)['items']
    [t] = [x for x in items if x['kind'] == 'turn']
    assert [c['status'] for c in t.get('cards') or []] == ['pending'], t
    assert not t.get('fail') and not any(x.get('k') == 'error' for x in t['steps']), t
    assert not (t.get('summary') or {}).get('retry'), t
    assert [x['kind'] for x in items if x['kind'] == 'fail'] == [], items
    assert any(e['kind'] == 'stopped' for e in events.pending(s, tid)), 'the agent still hears that its turn stopped, and why'
