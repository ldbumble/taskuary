"""HELPERS OVER ACP (the owner, 2026-12-29: "we need a better way of showing what's running, especially things running in parallel ... there's
something still wrong about the ACP"). The updates below are the shapes the real adapters send a client that takes subagent sessions, recorded
off claude-agent-acp 0.101 and read off codex-acp 2.5: a helper has a session of its own, and says there what it does. Each test reads what
the chat's log holds of them, by the road every agent's updates take (acp.ACPClient, chatlog.feed)."""
import pytest
from taskuary import acp, agents, chatlog, conversation
from taskuary.store import MemoryStore

LEAD, KID, GRANDKID = 'lead-1', 'kid-1', 'kid-2'
def words(t, mid, **kw): return {'sessionUpdate': 'agent_message_chunk', 'messageId': mid, 'content': {'type': 'text', 'text': t}, **kw}
def of(call, tool=None): return {'_meta': {'claudeCode': {**({'toolName': tool} if tool else {}), 'parentToolUseId': call}}}
def text(t): return [{'type': 'content', 'content': {'type': 'text', 'text': t}}]
def stands(kid, state=None, **kw): return {'sessionUpdate': 'subagent_update', 'sessionId': kid, **kw, **({'state': state} if state else {})}
IDLE, RUNS = {'state': 'idle', 'stopReason': 'end_turn'}, {'state': 'running'}

# claude-agent-acp: a helper started in the background - the call that started it "completed" 20 ms after the helper began
STARTED = [
    (LEAD, words('Two parts can be checked apart. ', 'm1')),
    (LEAD, {'sessionUpdate': 'tool_call', 'toolCallId': 'toolu_1', 'status': 'pending', 'kind': 'think', 'title': 'Check the refunds',
            'rawInput': {'description': 'Check the refunds', 'prompt': 'Check them'}, '_meta': {'claudeCode': {'toolName': 'Agent'}}}),
    (LEAD, stands(KID, RUNS, title='Check the refunds', description='general-purpose', capabilities={'cancel': {}})),
    (LEAD, {'sessionUpdate': 'session_message', 'messageId': 'toolu_1', 'senderSessionId': LEAD, 'recipientSessionId': KID, 'content': [{'type': 'text', 'text': 'Check them'}]}),
    (KID, {'sessionUpdate': 'config_option_update', 'configOptions': [{'id': 'mode', 'category': 'mode', 'currentValue': 'bypassPermissions'}]}),
    (LEAD, {'sessionUpdate': 'tool_call_update', 'toolCallId': 'toolu_1', 'status': 'completed', 'rawOutput': [{'type': 'text', 'text': 'Async agent launched successfully. agentId: kid-1'}],
            'content': text('Async agent launched successfully. agentId: kid-1'), '_meta': {'claudeCode': {'toolName': 'Agent'}}}),
    (KID, words('I will read the file.', 'k1', **of('toolu_1'))),
    (KID, {'sessionUpdate': 'tool_call', 'toolCallId': 'toolu_2', 'status': 'pending', 'kind': 'read', 'title': 'Read refunds.py', 'rawInput': {'file_path': 'refunds.py'}, **of('toolu_1', 'Read')}),
]
DONE = [
    (KID, {'sessionUpdate': 'tool_call_update', 'toolCallId': 'toolu_2', 'status': 'completed', 'content': text('def refund(): ...'), **of('toolu_1', 'Read')}),
    (KID, words('Refunds round down.', 'k2', **of('toolu_1'))),
    (LEAD, stands(KID, IDLE)),
    (LEAD, words('Refunds are fine.', 'm2')),
]


class Chat:
    "A task's chat with an agent's connection writing it, and no process behind it."
    def __init__(self):
        self.s = MemoryStore(); self.tid = self.s.create_task({'Title': 'Check the tax', 'Kind': 'general', 'Status': 'open'}, 'owner')
        conversation.hear(self.s, self.tid, turn=True)
        self.c = acp.ACPClient.__new__(acp.ACPClient)
        self.c.session_id, self.c.state, self.c.options = LEAD, {}, [{'id': 'mode', 'category': 'mode', 'currentValue': 'auto'}]
        self.c.on_update = lambda u: chatlog.feed(self.s, self.tid, 'sid1', 'acp', u)
    def hears(self, ups):
        for sid, u in ups: self.c._notified({'method': 'session/update', 'params': {'sessionId': sid, 'update': u}})
        chatlog.flush(self.s, self.tid); return self
    def steps(self): return chatlog.read(self.s, self.tid, 'everything')['items'][-1]['steps']
    def call(self, ref): return next(x for x in self.steps() if x.get('call') == ref)
    def said(self): return [x['text'] for x in self.steps() if x['k'] == 'said']


def test_a_helper_in_the_background_reads_at_work_until_it_stops_and_then_says_what_it_found():
    chat = Chat().hears(STARTED)
    row = chat.call('toolu_1')
    assert row['status'] not in ('completed', 'failed') and not row.get('end'), 'its call answered as it was sent off, and it read done while it worked'
    assert 'launched' not in str(row.get('output')), "that answer is the agent's, never what the helper found"
    chat.hears(DONE)
    row = chat.call('toolu_1')
    assert (row['status'], row['output']) == ('completed', 'Refunds round down.') and row['end'] >= row['at']


def test_a_helpers_words_are_its_own_never_a_line_of_the_leads():
    chat = Chat().hears(STARTED + DONE)
    assert chat.said() == ['Two parts can be checked apart.', 'Refunds are fine.']
    assert chat.call('toolu_2')['parent'] == 'toolu_1', 'its step names the call that started it'


def test_a_helpers_session_never_changes_the_leads():
    # a helper's own mode came as the session's: read as the lead's, a session that must run in one mode would have been ended for it
    chat = Chat().hears(STARTED)
    assert chat.c.options[0]['currentValue'] == 'auto' and 'options' not in chat.c.state


def test_a_background_helper_whose_call_was_never_told_of_has_its_row_all_the_same():
    # the same adapter where no permission was asked for the helper: no call at all, only the words handed to it, named by the call's id
    chat = Chat().hears([x for x in STARTED if x[1].get('toolCallId') != 'toolu_1'])
    row = chat.call('toolu_1')
    assert (row['name'], row['args']['description'], row['status']) == ('Agent', 'Check the refunds', 'in_progress')
    assert chat.call('toolu_2')['parent'] == 'toolu_1' and [x['k'] for x in chat.steps()] == ['said', 'tool', 'tool'], 'above its own steps'
    assert chat.hears(DONE).call('toolu_1')['output'] == 'Refunds round down.'


def test_a_helper_only_its_session_tells_of_has_a_row_and_its_steps_stand_under_it():
    # codex-acp: no call says a helper was started - its session does, by the path it was started at - and a helper starts helpers of its own
    run = lambda sid, ref, cmd: (sid, {'sessionUpdate': 'tool_call', 'toolCallId': ref, 'status': 'in_progress', 'kind': 'execute', 'title': cmd, 'rawInput': {'command': cmd}})
    chat = Chat().hears([(LEAD, stands(KID, title='compare_exports', capabilities={})), (LEAD, stands(KID, RUNS)), run(KID, 'c1', 'python compare.py'),
                         (KID, stands(GRANDKID, title='count_rows', capabilities={})), (KID, stands(GRANDKID, RUNS)), run(GRANDKID, 'c2', 'wc -l nov.csv'),
                         (GRANDKID, words('412 rows.', 'g1')), (KID, stands(GRANDKID, IDLE))])
    row, under = chat.call('helper:kid-1'), chat.call('helper:kid-2')
    assert (row['name'], row['args']['description'], row['status']) == ('Agent', 'compare exports', 'in_progress')
    assert (chat.call('c1')['parent'], under['parent'], chat.call('c2')['parent']) == ('helper:kid-1', 'helper:kid-1', 'helper:kid-2')
    assert (under['status'], under['output']) == ('completed', '412 rows.')
    # ...and one started again by its lead is at work again
    chat.hears([(LEAD, stands(KID, {'state': 'idle', 'stopReason': 'error'}))]); assert chat.call('helper:kid-1')['status'] == 'failed'
    chat.hears([(LEAD, stands(KID, RUNS))]); row = chat.call('helper:kid-1')
    assert row['status'] == 'in_progress' and not row.get('end')


def test_what_a_helper_says_is_never_in_the_answer():
    c = acp.ACPClient.__new__(acp.ACPClient)
    c.session_id, c.state, c.options, c.on_update, c._alive, c.unnamed_own, c.joins = LEAD, {}, [], None, True, False, False
    c.verify_model = lambda: None
    def request(method, params=None, timeout=None, sent=None):
        for sid, u in [*STARTED, (LEAD, words('Refunds are ', 'm2')), (KID, words('Halfway through.', 'k3', **of('toolu_1'))), (LEAD, words('fine.', 'm2')), DONE[0]]:
            c._notified({'method': 'session/update', 'params': {'sessionId': sid, 'update': u}})
        return {'stopReason': 'end_turn'}
    c.request = request
    assert c.prompt('Check the tax')[1] == 'Refunds are fine.'
    out = []
    steps = agents.ACPSteps(lambda kind, name, detail=None: out.append(detail) if kind == 'progress' else None, 'claude')
    for u in [STARTED[0][1], STARTED[6][1], DONE[3][1]]: steps(u)
    steps.flush('end_turn'); assert out == ['Two parts can be checked apart.', 'Refunds are fine.']


@pytest.mark.parametrize('over', [False, True])
def test_a_call_keeps_when_it_began_and_ended_after_its_turn_too(over):
    from taskuary import turnend
    chat = Chat().hears(STARTED + DONE)
    if over:
        t = chat.s.cx.execute("SELECT Key FROM chatlog WHERE TaskId=? AND Kind='turn' ORDER BY Id DESC LIMIT 1", (chat.tid,)).fetchone()['Key']
        turnend.end(chat.s, chat.tid, t, 'done')
    row = chat.call('toolu_2'); assert row['at'] <= row['end']


def test_a_helpers_step_names_its_call_on_the_roads_that_number_their_own():
    # stream-json's ids are made the run's own (chatlog._own_ids): the step named the helper by the id it no longer had
    s = MemoryStore(); tid = s.create_task({'Title': 'Check the tax', 'Kind': 'general', 'Status': 'open'}, 'owner'); conversation.hear(s, tid, turn=True)
    for e in [{'type': 'prompt'}, {'type': 'tool_call', 'name': 'Task', 'detail': {'tool_call_id': 'h', 'args': {'description': 'Check the refunds'}}},
              {'type': 'tool_call', 'name': 'Read', 'detail': {'tool_call_id': 'r', 'args': {'file_path': 'refunds.py'}, 'parent': 'h'}}]: chatlog.feed(s, tid, 'sid1', 'trace', e)
    helper, read = [x for x in chatlog.read(s, tid, 'everything')['items'][-1]['steps'] if x['k'] == 'tool']
    assert read['parent'] == helper['call']


@pytest.mark.parametrize('report, opens', [('## Findings\n\n- **Two rows** differ.\nBoth are refunds.', 'Two rows differ.'), ('---\nשתי שורות שונות.', 'שתי שורות שונות.'), ('---', '')])
def test_a_finished_helper_is_told_by_the_first_words_of_its_report(report, opens):
    # the page has no whole output of a finished turn until a row is opened (chatlog._cut)
    assert chatlog._opens(report) == opens
