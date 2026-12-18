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
        assert out['rounds_left'] == 1
        draft.write_text('Revised terms')
        assert review.ask(store, tid, 'Fixed?', 'Changed date', [str(draft)])['rounds_left'] == 0
        with pytest.raises(ValueError, match='Two reviews'):
            review.ask(store, tid, 'Again?', 'draft')
        assert build.call_count == 2 and build.call_args.kwargs['backups'] == []
    assert 'First draft' in seen[0] and 'First draft' not in seen[1]
    assert 'Check the expiry date.' in seen[1] and 'Revised terms' in seen[1]
    assert aiusage.for_task(store, tid)['rows'][0]['what'] == 'an independent review'
    from taskuary import chatlog
    with store.lock:
        turn = turnend._open_(store, tid)[0]
        steps = [json.loads(r[0]) for r in store.cx.execute("SELECT Body FROM chatlog WHERE Parent=?", (turn['Id'],))]
    replay = chatlog.detailed(dict(kind='turn', steps=steps, state='completed'), 'summary', more='later')
    assert [json.loads(s['output'])['round'] for s in replay['steps'] if s.get('name') == 'review_exchange'] == [1, 2]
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


def test_on_a_task_of_two_agents_the_review_is_the_other_agents_and_no_third_model_is_called(task):
    store, tid = task
    door = {'request_review': lambda *a: pytest.fail('a third review was started')}
    store._exec('UPDATE task SET AgentPair=? WHERE TaskId=?', (json.dumps([['claude', 'opus'], ['codex', 'gpt-5']]), tid))
    with patch('taskuary.llm._build_llm', side_effect=AssertionError('a model was called')):
        got = agenttools.call(store, tid, 'request_review', {'question': 'Any issues?', 'context': 'the draft'}, door)
    assert "This task's other agent reviews each of your answers; no third review is started." in got
    store._exec('UPDATE task SET AgentPair=NULL WHERE TaskId=?', (tid,))
    door = {'request_review': lambda *a: {'ok': True, 'review': 'Check the expiry date.'}}
    assert 'Check the expiry date.' in agenttools.call(store, tid, 'request_review', {'question': 'Any issues?'}, door), 'one agent still gets its review'
