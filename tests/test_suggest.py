"""Suggestions under the prompt box as the owner types (suggest.py): one road, two engines, one answer - and a chip only edits the
box. Invented people only (Alex Doyle at Northwind, Erin Blake, Payworth)."""
import json
from unittest import mock

import pytest
from fastapi.testclient import TestClient

from taskuary import appfacts, brainroute, demo, server, suggest
from taskuary.store import MemoryStore


@pytest.fixture
def s():
    suggest.forget()
    v = MemoryStore()
    v.set_setting('owner_name', 'Alex Doyle', 't'); v.set_setting('owner_email', 'alex@northwind.example', 't')
    v.add_message({'ExternalId': 'in-1', 'ConversationId': 'c-1', 'Channel': 'email', 'SourceName': 'alex@northwind.example',
                   'FromName': 'Erin Blake', 'FromEmail': 'erin@northwind.example', 'Subject': 'Invoice', 'BodyText': 'Hi',
                   'SentAt': '2026-11-30 08:00:00', 'Status': 'routed'})
    v.save_connector({'Type': 'payworth', 'Name': 'Payworth', 'Active': 1}, 't')
    v.create_task({'Title': "Erin's Payworth invoice question"}, 't')
    yield v
    suggest.forget(); v.close()


class Brain:
    "A quick model that says what it was asked to and counts its calls."
    def __init__(self, chips=('Blake', 'about the Payworth invoice')): self.calls, self.chips = [], list(chips)
    def __call__(self, system, user, **kw): self.calls.append((system, user, kw)); return json.dumps({'chips': self.chips})


def test_the_quick_model_reads_his_world_as_facts_and_its_chips_finish_his_words(s):
    b = Brain()
    out = suggest.chips(s, 'reply to Erin', 'new', brain=b)
    assert out['engine'] == 'own' and out['ms'] >= 0
    assert out['chips'] == [{'text': 'Blake', 'insert': 'reply to Erin Blake'},
                            {'text': 'about the Payworth invoice', 'insert': 'reply to Erin about the Payworth invoice'}]
    system, user, kw = b.calls[0]
    assert system == suggest.SYSTEM and user.endswith('BOX (new): reply to Erin')
    for fact in ('OWNER: Alex Doyle', 'Payworth (payworth)', 'Erin Blake <erin@northwind.example>', "Erin's Payworth invoice question"):
        assert fact in user, fact
    assert kw.get('max_tokens') == 120


def test_the_facts_are_built_once_and_again_only_when_his_world_changes(s):
    with mock.patch.object(suggest, '_build', wraps=suggest._build) as built:
        for t in ('reply to Erin', 'reply to Erin B', 'reply to Erin Bl'): suggest.chips(s, t, 'task', brain=Brain())
        assert built.call_count == 1, 'never per keystroke'
        s.create_task({'Title': 'Census report for Gail Moreno'}, 't')
        suggest.chips(s, 'draft the census', 'task', brain=Brain())
        assert built.call_count == 2, 'a new task is a new world'
    assert 'Census report for Gail Moreno' in suggest.world(s)


def test_no_model_call_for_an_empty_short_or_unchanged_box(s):
    b = Brain()
    with mock.patch('taskuary.llm.build_llm', side_effect=AssertionError('no model for this')):
        for t in ('', '   ', 'hi'): assert suggest.chips(s, t)['chips'] == []
    suggest.chips(s, 'pay the Payworth bill', brain=b)
    again = suggest.chips(s, 'pay the Payworth bill', brain=b)
    assert len(b.calls) == 1 and again['why'] == 'unchanged' and again['chips']


def test_one_switch_turns_them_off(s):
    s.set_setting(suggest.ON, '0', 't'); b = Brain()
    assert suggest.chips(s, 'reply to Erin', brain=b) == {'chips': [], 'engine': 'own', 'ms': mock.ANY, 'why': 'off'}
    assert b.calls == []


def test_a_chip_never_sends_runs_or_writes_anything(s):
    def count(): return {t: s._one(f'SELECT COUNT(*) n FROM {t}')['n'] for t in ('task', 'review', 'message')}
    before = count()
    suggest.chips(s, 'reply to Erin', 'task', task_id=1, brain=Brain())
    assert count() == before
    # ...and what it gives back is words: a chip has its text and the box it makes, nothing to run
    assert all(set(c) == {'text', 'insert'} for c in suggest.chips(s, 'reply to Erin and', brain=Brain())['chips'])


def test_a_model_that_echoes_or_rambles_is_cleaned_to_four_short_new_chips(s):
    b = Brain(['reply to Erin', 'Blake', 'blake', '', ', thanks', *[f'option {i}' for i in range(9)]])
    got = suggest.chips(s, 'reply to Erin', brain=b)['chips']
    assert [c['text'] for c in got] == ['Blake', ', thanks', 'option 0', 'option 1']
    assert got[1]['insert'] == 'reply to Erin, thanks'


def test_a_model_that_fails_or_has_no_ai_is_quiet(s):
    def boom(*a, **k): raise TimeoutError('slow')
    assert suggest.chips(s, 'reply to Erin', brain=boom)['chips'] == []
    with mock.patch('taskuary.llm.build_llm', return_value=None):
        out = suggest.chips(s, 'reply to Erin B')
    assert out['chips'] == [] and out['why'] == 'no AI'


# ---- Intent-1 ----------------------------------------------------------------------------------------------------------------

class Answer:
    def __init__(self, j, code=200): self.j, self.status_code = j, code
    def json(self): return self.j


INTENT1 = {'data': {'raw_query': 'reply to Erin', 'input': None, 'is_ready': False, 'suggestions': [
    {'type': 'topic', 'text': 'topic', 'required': False, 'options': [{'text': 'about the invoice', 'is_tappable': True},
                                                                         {'text': 'not this', 'is_tappable': False}]},
    {'type': 'when', 'text': 'by Friday', 'required': False}]}, 'meta': {}}


def test_intent1_hosted_is_refused_while_hipaa_ai_is_his_engine(s):
    s.set_setting(suggest.ENGINE, 'intent1', 't'); s.set_setting(suggest.KEY, 'pk_v1_test', 't')
    s.save_connector({'Type': 'hipaa_ai', 'Name': 'HIPAA AI', 'Active': 1}, 't')
    post = mock.Mock(side_effect=AssertionError('nothing he types may leave for the hosted service'))
    out = suggest.chips(s, 'reply to Erin', post=post)
    assert out['chips'] == [] and 'HIPAA AI' in out['why'] and 'self-hosted' in out['why']
    # ...a self-hosted address is used instead, and only it
    s.set_setting(suggest.URL, 'https://intent.northwind.example/', 't')
    post = mock.Mock(return_value=Answer(INTENT1))
    out = suggest.chips(s, 'reply to Erin', post=post)
    assert post.call_args.args[0] == 'https://intent.northwind.example/api/suggest'
    assert [c['text'] for c in out['chips']] == ['about the invoice', 'by Friday'] and out['engine'] == 'intent1'


def test_intent1_hosted_takes_his_key_and_the_world_within_its_limit(s):
    s.set_setting(suggest.ENGINE, 'intent1', 't'); s.set_setting(suggest.KEY, 'pk_v1_test', 't')
    post = mock.Mock(return_value=Answer(INTENT1))
    out = suggest.chips(s, 'reply to Erin', 'task', task_id=1, post=post)
    url, kw = post.call_args.args[0], post.call_args.kwargs
    assert url == f'{suggest.HOSTED}/api/suggest' and kw['headers']['Authorization'] == 'Bearer pk_v1_test'
    body = kw['json']
    assert body['data']['raw_query'] == 'reply to Erin' and len(json.dumps(body['data']['additional_context'], separators=(',', ':')).encode()) <= 2000
    assert body['meta']['request_id'] and body['meta']['request_at']
    assert out['chips'][0] == {'text': 'about the invoice', 'insert': 'reply to Erin about the invoice'}


def test_intent1_off_by_default_and_needs_its_key_or_address(s):
    assert suggest.engine(s) == 'own'
    s.set_setting(suggest.ENGINE, 'intent1', 't'); post = mock.Mock()
    assert suggest.chips(s, 'reply to Erin', post=post)['why'].startswith('Intent-1 needs')
    post.assert_not_called()


# ---- the doors ---------------------------------------------------------------------------------------------------------------

def test_the_endpoint_answers_the_box():
    with mock.patch.object(suggest, 'chips', return_value={'chips': [], 'engine': 'own', 'ms': 1.0}) as f:
        r = TestClient(server.app).post('/api/suggest', json={'text': 'reply to Erin', 'where': 'task', 'task_id': 7})
    assert r.status_code == 200 and r.json()['engine'] == 'own'
    assert f.call_args.args[1:] == ('reply to Erin', 'task', 7)


def test_the_intent1_key_is_sealed_masked_and_never_read_out():
    c = TestClient(server.app)
    try:
        with mock.patch('taskuary.vault.seal', side_effect=lambda v: f'vault:test:{v[::-1]}'):
            assert c.patch('/api/settings', json={'name': suggest.KEY, 'value': 'pk_v1_secret'}).json()['ok']
        assert server.store.get_setting(suggest.KEY) == 'vault:test:terces_1v_kp'
        row = next(r for r in c.get('/api/settings').json()['data'] if r['Name'] == suggest.KEY)
        assert 'secret' not in json.dumps(row) and row['Value'].startswith('••')
        c.patch('/api/settings', json={'name': suggest.KEY, 'value': row['Value']})          # the mask saved back changes nothing
        assert server.store.get_setting(suggest.KEY) == 'vault:test:terces_1v_kp'
        said = next(k for k in appfacts.settings(server.store) if k['key'] == suggest.KEY)
        assert said['value'] == 'set' and 'terces' not in json.dumps(said)
        audit = server.store._rows("SELECT * FROM audit ORDER BY Id DESC LIMIT 3")
        assert audit and not any('secret' in json.dumps(a) or 'terces' in json.dumps(a) for a in audit)
    finally: server.store.set_setting(suggest.KEY, '', 't')


def test_the_quick_job_rides_the_light_gear_and_is_never_stepped_up(s):
    assert 'suggest' in brainroute.JOBS and 'suggest' in brainroute.ONE_SHOT and 'suggest' not in brainroute.ESCALATES
    r = brainroute.choose(s, 'suggest')
    assert r.gear == 'light' and not r.escalate


def test_the_demo_answers_from_the_world_it_was_handed():
    facts = "OWNER: Alex Doyle\nCONNECTED: Payworth (payworth)\nPEOPLE: Erin Blake <erin@northwind.example>\nOPEN TASKS: #3 Erin's invoice question\n\nBOX (new): reply to erin"
    got = json.loads(demo.brain()(suggest.SYSTEM, facts))['chips']
    assert got[:3] == ['Blake', "about Erin's invoice question", 'from Payworth']
