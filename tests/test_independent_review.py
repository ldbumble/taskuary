import json
from unittest.mock import patch

import pytest

from taskuary import agenttools, aiusage, brainroute, independent_review as review, turnend
from taskuary.store import MemoryStore


@pytest.fixture
def task():
    store = MemoryStore()
    cid = store.get_connector_by_type('openai')['ConnectorId']
    store.save_connector({'ConnectorId': cid, 'Secret': 'sk-test-0123456789', 'Active': 1,
                          'ConfigJson': json.dumps({'model': 'gpt-5-mini'})}, 'owner')
    store.set_setting('assistant_ai', f'connector:{cid}', 'owner')
    tid = store.create_task({'Title': 'Review renewal terms', 'Status': 'open', 'Kind': 'general'}, 'owner')
    return store, tid


def test_revision(task, tmp_path):
    store, tid = task
    draft = tmp_path / 'draft.md'
    draft.write_text('First draft')
    seen = []
    def respond(system, user):
        seen.append(user)
        with pytest.raises(ValueError, match='already running'):
            review.ask(store, tid, 'Second?', 'Concurrent')
        return 'Check the expiry date.' if len(seen) == 1 else 'Resolved.'
    with patch('taskuary.agentchannels.cwd_of', return_value=str(tmp_path)), patch('taskuary.llm._build_llm', return_value=respond) as build:
        out = review.ask(store, tid, 'Any issues?', files=[str(draft)])
        assert out['ok']
        draft.write_text('Revised terms')
        assert review.ask(store, tid, 'Fixed?', 'Changed date', [str(draft)])['ok']
        assert review.ask(store, tid, 'Again?', 'draft')['ok'], 'as often as the agent asks: no count of ours stops it'
        assert build.call_count == 3 and build.call_args.kwargs['backups'] == []
    assert 'First draft' in seen[0] and 'First draft' not in seen[1]
    assert 'Check the expiry date.' in seen[1] and 'Revised terms' in seen[1]
    assert aiusage.for_task(store, tid)['rows'][0]['what'] == 'an independent review'
    from taskuary import chatlog
    with store.lock:
        turn = turnend._open_(store, tid)[0]
        steps = [json.loads(r[0]) for r in store.cx.execute("SELECT Body FROM chatlog WHERE Parent=?", (turn['Id'],))]
    replay = chatlog.detailed(dict(kind='turn', steps=steps, state='completed'), 'summary', more='later')
    assert [json.loads(s['output'])['round'] for s in replay['steps'] if s.get('name') == 'review_exchange'] == [1, 2, 3]
    assert 'request_review' in agenttools.find(store, tid, 'request_review')


def test_closed_and_failed(task):
    store, tid = task
    with patch('taskuary.llm._build_llm', return_value=lambda *_: ''):
        assert not review.ask(store, tid, 'Why?', 'draft')['ok']
    def late(*_):
        with store.lock: row, _ = turnend._open_(store, tid)
        assert turnend.end(store, tid, row['Key'], 'stopped')
        return 'Too late.'
    with patch('taskuary.llm._build_llm', return_value=late):
        with pytest.raises(ValueError, match='ended'):
            review.ask(store, tid, 'Why?', 'draft')


def test_new_input_cannot_inherit_a_late_review(task):
    from taskuary import chatlog
    store, tid = task
    def reply(*_):
        chatlog.put(store, tid, 'line', 'l:new', {'text': 'Change of plan'})
        return 'Old reply'
    with patch('taskuary.llm._build_llm', return_value=reply):
        with pytest.raises(ValueError, match='ended'):
            review.ask(store, tid, 'Ready?', 'Original draft')


def test_limits(task, tmp_path):
    store, tid = task
    with patch('taskuary.agentchannels.cwd_of', return_value=str(tmp_path / 'work')):
        with pytest.raises(ValueError, match='workspace'):
            review.ask(store, tid, 'Why?', files=[str(tmp_path / 'outside')])
    with pytest.raises(ValueError, match='question'):
        review.ask(store, tid, 'Why?')


def test_review_route(task):
    store, tid = task
    route = brainroute.Route('general', 'standard', 'cli:codex', 'gpt', 'main', ['cli:claude'], 'fixed', '')
    with patch('taskuary.agents.ready_brains', return_value=['claude']), patch.object(brainroute, 'choose', return_value=route), patch.object(brainroute, 'off', return_value=''):
        r, *_ = review._route(store, store.get_task(tid))
        assert (r.pick, r.model) == ('cli:claude', '')
    with patch.object(brainroute, 'choose', return_value=route._replace(off='cli:other')):
        assert review._route(store, store.get_task(tid))[0].pick == 'cli:codex'


def test_an_agent_of_two_gets_the_review_it_asks_for(task):
    store, tid = task
    store._exec('UPDATE task SET AgentPair=? WHERE TaskId=?', (json.dumps([['claude', 'opus'], ['codex', 'gpt-5']]), tid))
    door = {'request_review': lambda *a: {'ok': True, 'review': 'Check the expiry date.'}}
    assert 'Check the expiry date.' in agenttools.call(store, tid, 'request_review', {'question': 'Any issues?'}, door)


# TWO AGENTS ON ONE TASK, THE SECOND'S TURN NOT TAKEN: its AI out, or the app closing between the two, left the task reading as done
@pytest.fixture
def two():
    "(store, task, its session, who was asked) on a task two CLIs share, each answering in its own name."
    from unittest import mock
    from taskuary import clipool, continuity, general, llm, terminal
    s = MemoryStore(); asked = []
    for n in ('claude', 'codex'): s.upsert_agent(n, 'general', 'cli', json.dumps({'cmd': n}))
    tid = s.create_task({'Title': 'Pilot plan', 'Kind': 'general'}, 'owner')
    s._exec('UPDATE task SET AgentPair=? WHERE TaskId=?', (json.dumps([['cli:claude', 'opus'], ['cli:codex', 'gpt-5']]), tid))
    opts = [{'pick': f'cli:{n}', 'type': 'cli', 'label': l, 'model': m, 'ready': True} for n, l, m in (('claude', 'Claude', 'opus'), ('codex', 'Codex', 'gpt-5'))]
    class Brain:
        session_id = 'conv-1'
        def __init__(self, pick): self.pick = pick
        def __call__(self, system, user, **k):
            asked.append(self.pick)
            if self.pick == 'cli:codex': agenttools.call(s, tid, 'agree', {}, {})
            elif s.closes: terminal.CLOSING.set()                # ...he quits as the first agent's answer comes in
            return f'{self.pick} answers.'
    s.closes = False
    # ...the owed turn starts by itself, the model a stand-in: the suite's guard in front of a start is put back to the start it guards
    real = next((c.cell_contents for c in general.start_session.__closure__ or () if getattr(c.cell_contents, '__name__', '') == 'start_session'), general.start_session)
    def build(*a, **k): return Brain(k.get('pick') or next(ses.pick for ses in [general.session_for(tid)]))
    with mock.patch.object(llm, 'build_llm', side_effect=build), mock.patch.object(general, 'provider_options', return_value=opts), \
         mock.patch.object(general, 'start_session', real), mock.patch.object(general, 'brain_options', return_value=opts), mock.patch('taskuary.agents.ready_brains', return_value=['claude', 'codex']), \
         mock.patch.object(continuity, 'can_resume', return_value=False), mock.patch.object(clipool, 'is_live', return_value=False):
        yield s, tid, asked
        terminal.CLOSING.clear()
        if g := general.session_for(tid): g.close(learn=False, report=False)
        general.drop_session(tid); turnend.unstart(s, tid)


def _state(s, tid):
    from taskuary import taskstate
    return taskstate.status(s, s.get_task(tid))


def test_a_shared_task_whose_second_agent_could_not_take_its_turn_never_reads_as_agreed(two):
    from taskuary import general
    s, tid, asked = two
    ses = general.start_session(s, tid, actor='owner')
    with patch.object(brainroute, 'off', side_effect=lambda st, pick, *a, **k: 'is limited until 3 PM' if pick == 'cli:codex' else ''):
        ses.send_prompt('Draft the pilot plan.')
        st = _state(s, tid)
    assert asked == ['cli:claude']
    assert st['word'] == 'not reviewed yet' and 'Codex' in st['hint'] and 'limited until 3 PM' in st['hint'] and not st['on_you'], st
    ses.send_prompt('Go on.')                                  # ...its AI is back: the other hears the next answer, and agrees
    assert asked == ['cli:claude', 'cli:claude', 'cli:codex'] and _state(s, tid)['word'] != 'not reviewed yet'


def test_the_second_agents_turn_cut_off_by_a_close_is_owed_and_run_at_the_next_start(two):
    from taskuary import general, terminal
    from tests.waiting import until
    s, tid, asked = two; s.closes = True
    general.start_session(s, tid, actor='owner').send_prompt('Draft the pilot plan.')
    assert asked == ['cli:claude'] and (s.get_dispatch(tid) or {}).get('Turn') == general.TURN_OWED, 'stored, as any wake is'
    assert _state(s, tid)['word'] == 'not reviewed yet'
    general.session_for(tid).close(learn=False, report=False); general.drop_session(tid)
    s.closes = False; terminal.CLOSING.clear()                 # ...the app starts again: the queue's drain
    general.run_owed(s, tid)
    until(lambda: len(asked) > 1 and not s.get_dispatch(tid) and not general.working(s, tid))
    assert asked == ['cli:claude', 'cli:codex'], 'the one whose turn it was, once - never the first again'
    assert _state(s, tid)['word'] != 'not reviewed yet'


def test_a_second_agents_failed_turn_is_named_and_tried_again_by_that_agent(two):
    """The loop review, 2026-12-29: Codex's turn died; Try again woke Claude and told it "Your last turn stopped" - a turn it never ran - and the
    review was never made. His own line still goes to the agent he started the task with, told whose turn it was."""
    from unittest import mock
    from taskuary import general
    from tests.waiting import until
    s, tid, asked = two; told, real = [], general.llm_mod.build_llm.side_effect
    def build(*a, **k):
        b = real(*a, **k)
        def run(system, user, **kw):
            told.append((b.pick, user))
            if len(told) in (2, 3): asked.append(b.pick); raise RuntimeError('tool host crashed')
            return b(system, user, **kw)
        return run
    with mock.patch.object(general.llm_mod, 'build_llm', side_effect=build):
        with pytest.raises(RuntimeError): general.start_session(s, tid, actor='owner').send_prompt('Draft the pilot plan.')
        for n in (3, 4):                                                      # ...and the one that fails again is still Codex's
            until(lambda: not general.working(s, tid) and general.session_for(tid) is None)
            if n == 4: break
            assert general.again(s, tid); until(lambda: len(told) == n)
        assert [p for p, _ in told] == ['cli:claude', 'cli:codex', 'cli:codex']
        assert "Codex / gpt-5's last turn stopped" in told[2][1] and 'Your last turn' not in told[2][1] and 'Review my work' in told[2][1]
        general.take_line(s, tid, 'Add a budget.'); until(lambda: len(told) == 5 and not general.working(s, tid))
    assert [p for p, _ in told[3:]] == ['cli:claude', 'cli:codex'] and "Codex / gpt-5's last turn stopped" in told[3][1]


@pytest.mark.parametrize('back', ['clock', 'sign-in', 'mail'])
def test_a_review_whose_ai_is_out_is_kept_and_made_once_that_ai_is_back(two, back):
    "The loop review, 2026-12-29: with the second agent's AI out as its review fell due, the review was dropped - the AI came back and nothing ever ran it."
    from datetime import datetime, timedelta
    from taskuary import blackboard, general, harness
    from tests.waiting import until
    s, tid, asked = two; out = [True]
    if back == 'clock': brainroute.cool(s, 'cli:codex', datetime.now() + timedelta(hours=2))
    with patch.object(brainroute, 'off', side_effect=lambda st, pick, *a, **k: 'is out' if out[0] and pick == 'cli:codex' else ''):
        general.start_session(s, tid, actor='owner').send_prompt('Draft the pilot plan.')
        q = s.get_dispatch(tid); assert (q['Turn'], q['State']) == (general.TURN_OWED, 'retrying')
        blackboard.drain(s); assert asked == ['cli:claude'] and _state(s, tid)['word'] == 'not reviewed yet', 'nothing runs only to fail again'
        assert (q['NextAt'] == general.NO_CLOCK) is (back != 'clock'), q
        if back == 'mail':                                                    # ...what comes in meanwhile waits on no one's AI
            s.add_message({'TaskId': tid, 'ExternalId': 'g1', 'Channel': 'email', 'FromName': 'Gail Moreno', 'FromEmail': 'gail@vendor.example', 'BodyText': 'Two boxes.', 'Status': 'routed'})
            s._exec('UPDATE task SET TrustedThrough=? WHERE TaskId=?', (10 ** 9, tid)); assert general.event_in(s, tid) in ('woke', 'told', 'queued')
            until(lambda: len(asked) == 2 and not general.working(s, tid)); assert asked == ['cli:claude'] * 2
            until(lambda: (s.get_dispatch(tid) or {}).get('State') == 'retrying')
        out[0], had = False, len(asked)
        if back == 'clock': s._exec("UPDATE dispatchq SET NextAt='2026-01-01 00:00:00' WHERE TaskId=?", (tid,)); blackboard.drain(s)
        else: harness.ready_again(s, 'codex'); blackboard.drain(s)
        until(lambda: len(asked) > had and not s.get_dispatch(tid) and not general.working(s, tid))
    assert asked[had:] == ['cli:codex'] and _state(s, tid)['word'] != 'not reviewed yet'
