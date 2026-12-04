"""What the owner can pick under the prompt box as he types (suggest.py): things from his world - acts his connections take, people with
their addresses, tasks, files, notes - found by plain match at once, ordered by TypeSafe's Jev at a pause; words only from an engine he set.
A pick writes nothing; his line carries it to the agent as facts. Invented people only (Alex Doyle at Northwind, Erin Blake, Payworth)."""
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
    v.set_setting(suggest.ENGINE, 'own', 't')          # ...the words' tests: his own quick model, set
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
    out = suggest.chips(s, 'reply to Erin', 'new', rank=True, brain=b)
    assert out['engine'] == 'own' and out['ms'] >= 0
    assert [c for c in out['chips'] if c['kind'] == 'word'] == [
        {'kind': 'word', 'id': 'Blake', 'label': 'Blake', 'insert': 'reply to Erin Blake'},
        {'kind': 'word', 'id': 'about the Payworth invoice', 'label': 'about the Payworth invoice', 'insert': 'reply to Erin about the Payworth invoice'}]
    system, user, kw = b.calls[0]
    assert system == suggest.SYSTEM and user.endswith('BOX (new): reply to Erin')
    for fact in ('OWNER: Alex Doyle', 'Payworth (payworth)', 'Erin Blake <erin@northwind.example>', "Erin's Payworth invoice question"):
        assert fact in user, fact
    assert kw.get('max_tokens') == 120


def test_the_facts_are_built_once_and_again_only_when_his_world_changes(s):
    with mock.patch.object(suggest, '_build', wraps=suggest._build) as built:
        for t in ('reply to Erin', 'reply to Erin B', 'reply to Erin Bl'): suggest.words(s, t, 'task', brain=Brain())
        assert built.call_count == 1, 'never per keystroke'
        s.create_task({'Title': 'Census report for Gail Moreno'}, 't')
        suggest.words(s, 'draft the census', 'task', brain=Brain())
        assert built.call_count == 2, 'a new task is a new world'
    assert 'Census report for Gail Moreno' in suggest.world(s)


def test_no_model_call_for_an_empty_short_or_unchanged_box(s):
    b = Brain()
    with mock.patch('taskuary.llm.build_llm', side_effect=AssertionError('no model for this')):
        for t in ('', '   ', 'hi'): assert suggest.chips(s, t, rank=True)['chips'] == []
    suggest.words(s, 'pay the Payworth bill', brain=b)
    again = suggest.words(s, 'pay the Payworth bill', brain=b)
    assert len(b.calls) == 1 and again['why'] == 'unchanged' and again['chips']


def test_one_switch_turns_them_off(s):
    s.set_setting(suggest.ON, '0', 't'); b = Brain()
    assert suggest.chips(s, 'reply to Erin', rank=True, brain=b) == {'chips': [], 'engine': 'own', 'ranker': 'plain', 'ms': mock.ANY, 'why': 'off'}
    assert b.calls == []


def test_a_chip_never_sends_runs_or_writes_anything(s):
    def count(): return {t: s._one(f'SELECT COUNT(*) n FROM {t}')['n'] for t in ('task', 'review', 'message')}
    before = count()
    for t in ('reply to Erin', 'email er', '@er', '/'): suggest.chips(s, t, 'task', task_id=1, rank=True, brain=Brain())
    assert count() == before
    # ...and what it gives back is things to put in the box: a token's name and where it stands, or words - nothing to run
    for c in suggest.chips(s, 'email er', rank=True, brain=Brain())['chips']:
        assert set(c) <= {'kind', 'id', 'label', 'sub', 'span', 'match', 'score', 'insert'}


def test_a_model_that_echoes_or_rambles_is_cleaned_to_four_short_new_chips(s):
    b = Brain(['reply to Erin', 'Blake', 'blake', '', ', thanks', *[f'option {i}' for i in range(9)]])
    got = suggest.words(s, 'reply to Erin', brain=b)['chips']
    assert [c['label'] for c in got] == ['Blake', ', thanks', 'option 0', 'option 1']
    assert got[1]['insert'] == 'reply to Erin, thanks'


def test_a_model_that_fails_or_has_no_ai_is_quiet(s):
    def boom(*a, **k): raise TimeoutError('slow')
    assert suggest.words(s, 'reply to Erin', brain=boom)['chips'] == []
    with mock.patch('taskuary.llm.build_llm', return_value=None):
        out = suggest.words(s, 'reply to Erin B')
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
    out = suggest.words(s, 'reply to Erin', post=post)
    assert out['chips'] == [] and 'HIPAA AI' in out['why'] and 'self-hosted' in out['why']
    # ...a self-hosted address is used instead, and only it
    s.set_setting(suggest.URL, 'https://intent.northwind.example/', 't')
    post = mock.Mock(return_value=Answer(INTENT1))
    out = suggest.chips(s, 'reply to Erin', rank=True, post=post)
    assert post.call_args.args[0] == 'https://intent.northwind.example/api/suggest'
    assert [c['label'] for c in out['chips'] if c['kind'] == 'word'] == ['about the invoice', 'by Friday'] and out['engine'] == 'intent1'


def test_intent1_hosted_takes_his_key_and_the_world_within_its_limit(s):
    s.set_setting(suggest.ENGINE, 'intent1', 't'); s.set_setting(suggest.KEY, 'pk_v1_test', 't')
    post = mock.Mock(return_value=Answer(INTENT1))
    out = suggest.words(s, 'reply to Erin', 'task', task_id=1, post=post)
    url, kw = post.call_args.args[0], post.call_args.kwargs
    assert url == f'{suggest.HOSTED}/api/suggest' and kw['headers']['Authorization'] == 'Bearer pk_v1_test'
    body = kw['json']
    assert body['data']['raw_query'] == 'reply to Erin' and len(json.dumps(body['data']['additional_context'], separators=(',', ':')).encode()) <= 2000
    assert body['meta']['request_id'] and body['meta']['request_at']
    assert out['chips'][0] == {'kind': 'word', 'id': 'about the invoice', 'label': 'about the invoice', 'insert': 'reply to Erin about the invoice'}


def test_no_words_unless_he_sets_an_engine_and_intent1_needs_its_key_or_address():
    v = MemoryStore()
    try:
        assert suggest.engine(v) == 'none' and suggest.words(v, 'reply to Erin')['chips'] == []
        with mock.patch('taskuary.llm.build_llm', side_effect=AssertionError('no words engine is his')):
            assert not [c for c in suggest.chips(v, 'reply to Erin', rank=True)['chips'] if c['kind'] == 'word']
    finally: v.close()


def test_intent1_needs_its_key_or_address(s):
    s.set_setting(suggest.ENGINE, 'intent1', 't'); post = mock.Mock()
    assert suggest.words(s, 'reply to Erin', post=post)['why'].startswith('Intent-1 needs')
    post.assert_not_called()


# ---- the doors ---------------------------------------------------------------------------------------------------------------

def test_the_endpoint_answers_the_box():
    with mock.patch.object(suggest, 'chips', return_value={'chips': [], 'engine': 'own', 'ms': 1.0}) as f:
        r = TestClient(server.app).post('/api/suggest', json={'text': 'reply to Erin', 'where': 'task', 'task_id': 7, 'caret': 5, 'rank': True,
                                                              'picked': [{'kind': 'action', 'id': 'email'}], 'skip': [[0, 5]]})
    assert r.status_code == 200 and r.json()['engine'] == 'own'
    assert f.call_args.args[1:] == ('reply to Erin', 'task', 7)
    assert f.call_args.kwargs == {'caret': 5, 'rank': True, 'picked': [{'kind': 'action', 'id': 'email'}], 'skip': [[0, 5]]}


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


# ---- the things he can pick ------------------------------------------------------------------------------------------------------

@pytest.fixture
def w():
    "His world: Gmail and LinkedIn connected, GitHub's card there but off; Erin Blake wrote; one open task."
    suggest.forget()
    v = MemoryStore()
    v.set_setting('owner_email', 'alex@northwind.example', 't')
    for t, n in (('gmail', 'Gmail'), ('linkedin', 'LinkedIn')): v.save_connector({'Type': t, 'Name': n, 'Active': 1, 'Secret': 'x'}, 't')
    v.add_message({'ExternalId': 'in-1', 'ConversationId': 'c-1', 'Channel': 'email', 'SourceName': 'alex@northwind.example', 'FromName': 'Erin Blake',
                   'FromEmail': 'erin@northwind.example', 'Subject': 'Vendor pricing', 'BodyText': 'Hi', 'SentAt': '2026-11-30 08:00:00', 'Status': 'routed'})
    v.add_message({'ExternalId': 'in-2', 'ConversationId': 'c-2', 'Channel': 'email', 'SourceName': 'alex@northwind.example', 'FromName': 'Ray Colton',
                   'FromEmail': 'ray@vendor.example', 'Subject': 'Quote', 'BodyText': 'Hi', 'SentAt': '2026-11-29 08:00:00', 'Status': 'routed'})
    v.create_task({'Title': 'Vendor review'}, 't')
    yield v
    suggest.forget(); v.close()


def picks(out): return [(c['kind'], c['label']) for c in (out['chips'] if isinstance(out, dict) else out)]


def test_only_acts_his_connections_take_are_offered(w):
    got = picks(suggest.chips(w, '/'))
    assert ('action', 'Email') in got and ('action', 'Post on LinkedIn') in got and ('action', 'Schedule a meeting') in got
    assert {('action', 'Report'), ('action', 'Dashboard'), ('action', 'Routine')} <= set(got)
    assert all(k == 'action' for k, _ in got), "'/' is acts only"
    assert not [l for _, l in got if 'GitHub' in l or ' X' in l], 'a card that is off, or not there, offers nothing'
    w.save_connector({'Type': 'x', 'Name': 'X', 'Active': 1, 'Secret': 'x'}, 't')
    assert ('action', 'Post on X') in picks(suggest.chips(w, '/post'))
    # ...and with no mail card connected there is no Email and no meeting to schedule
    for c in w.list_connectors():
        if c['Type'] == 'gmail': w.save_connector({'ConnectorId': c['ConnectorId'], 'Active': 0}, 't')
    got = picks(suggest.chips(w, '/'))
    assert ('action', 'Email') not in got and ('action', 'Schedule a meeting') not in got


def test_a_person_carries_the_real_address_and_at_narrows_to_people(w):
    out = suggest.chips(w, 'email er')
    assert [(c['kind'], c['label'], c['span']) for c in out['chips']][:2] == [('action', 'Email', [0, 5]), ('person', 'Erin Blake', [6, 8])]
    erin = next(c for c in out['chips'] if c['kind'] == 'person')
    assert erin['id'] == erin['sub'] == 'erin@northwind.example'
    at = suggest.chips(w, 'loop in @r')['chips']
    assert {c['kind'] for c in at} == {'person'} and [c['id'] for c in at] == ['ray@vendor.example'] and at[0]['span'] == [8, 10]
    assert [c['id'] for c in suggest.chips(w, '@')['chips']] == ['erin@northwind.example', 'ray@vendor.example'], 'the latest correspondent first'
    assert 'alex@northwind.example' not in [c['id'] for c in suggest.chips(w, '@al')['chips']], 'never himself'


def test_found_at_once_from_plain_data_with_no_model(w):
    with mock.patch('taskuary.llm.build_llm', side_effect=AssertionError('no model per keystroke')), \
         mock.patch('taskuary.decide.ask', side_effect=AssertionError('no Jev per keystroke')):
        suggest.chips(w, 'email er')
        import time
        t0 = time.perf_counter()
        for t in ('e', 'em', 'ema', 'emai', 'email', 'email e', 'email er', 'email eri'): out = suggest.chips(w, t)
        assert (time.perf_counter() - t0) / 8 < 0.03 and out['ranker'] == 'plain'
    assert picks(suggest.candidates(w, 'about vendor revi'))[:1] == [('task', 'TQ-0001 Vendor review')], 'the longer fit first'
    assert not [c for c in suggest.candidates(w, 'tell them the ven') if c['kind'] == 'task'], 'a task from four letters on'
    assert [(c['kind'], c['label']) for c in suggest.candidates(w, 'tell them the vend')][:2] == [('person', 'Ray Colton'), ('task', 'TQ-0001 Vendor review')]
    # ...and at a keystroke only acts and people: a task, file or note comes with his pause, weighed
    assert [c['kind'] for c in suggest.chips(w, 'tell them the vend')['chips']] == ['person']
    assert 'task' not in [c['kind'] for c in suggest.chips(w, 'tell them the vend', task_id=1, rank=True)['chips']], 'never the task the box is in'
    assert 'task' in [c['kind'] for c in suggest.chips(w, 'tell them the vend', rank=True)['chips']]
    assert picks(suggest.chips(w, 'email '))[:1] == [('action', 'Email')], 'past the word, the act it named stands - no blink at the space'
    assert 'task' not in [c['kind'] for c in suggest.candidates(w, 'about vendor ')], '...but a task only for the word he is typing'
    assert not [c for c in suggest.chips(w, 'about the vendor')['chips'] if c['span'][0] < 10], "a word typed before the caret's names only a whole act or person"


def test_a_token_already_in_the_box_is_neither_offered_nor_matched_again(w):
    out = suggest.chips(w, 'Email er', picked=[{'kind': 'action', 'id': 'email'}], skip=[[0, 5]])
    assert picks(out)[:1] == [('person', 'Erin Blake')] and ('action', 'Email') not in picks(out)


def test_picking_writes_and_sends_nothing(w):
    def count(): return {t: w._one(f'SELECT COUNT(*) n FROM {t}')['n'] for t in ('task', 'review', 'message', 'comment', 'audit')}
    before = count()
    with mock.patch('taskuary.outbound.send', side_effect=AssertionError('nothing is sent from the box'), create=True):
        for t in ('email er', '@', '/', 'post on li'): suggest.chips(w, t, rank=True); suggest.facts(w, suggest.chips(w, t)['chips'])
    assert count() == before


# ---- the decision model orders them ---------------------------------------------------------------------------------------------------------------

def jev_on(v):
    v.save_connector({'Type': 'typesafe', 'Name': 'TypeSafe Jev', 'Active': 1, 'Secret': 'ts-test'}, 't')


def test_jevs_probabilities_order_the_list(w):
    jev_on(w)
    seen = {}
    def ask(key, state, questions, timeout=20, **kw):
        seen.update(key=key, state=state, questions=questions)
        p = {q: 0.01 for q in questions}
        for n, (_i, crit) in questions.items():
            if crit.endswith(': Erin Blake'): p[n] = 0.80
            if crit.endswith(': Email'): p[n] = 0.15
        return {n: (v >= 0.5, v) for n, v in p.items()}
    with mock.patch('taskuary.decide.ask', side_effect=ask):
        out = suggest.chips(w, 'email er', 'task', task_id=1, rank=True)
    assert out['ranker'] == 'typesafe' and [(c['label'], c['score']) for c in out['chips']] == [('Erin Blake', 0.8), ('Email', 0.15)], 'under the floor: gone'
    assert seen['key'] == 'ts-test' and 'HE IS TYPING: email er' in seen['state'] and 'IN HIS TASK: Vendor review' in seen['state']
    assert 'He is reaching for the act: Email' in [c for _i, c in seen['questions'].values()]
    assert 'He is reaching for the person: Erin Blake' in [c for _i, c in seen['questions'].values()]
    # ...one pass a pause: the same words and things are not asked again
    with mock.patch('taskuary.decide.ask', side_effect=AssertionError('asked twice')):
        assert [c['label'] for c in suggest.chips(w, 'email er', 'task', task_id=1, rank=True)['chips']] == ['Erin Blake', 'Email']


def test_jev_finding_him_reaching_for_nothing_takes_the_list_away(w):
    "He is writing words, not picking: Jev's no to every thing is no list - an empty list only ever comes from Jev's answer, never its failing."
    jev_on(w)
    with mock.patch('taskuary.decide.ask', side_effect=lambda k, s, q, t=20, **kw: {n: (False, 0.01) for n in q}):
        out = suggest.chips(w, 'email er', rank=True)
    assert out['chips'] == [] and out['ranker'] == 'typesafe'


@pytest.mark.parametrize('how', ['slow', 'fails'])
def test_a_slow_or_failing_jev_keeps_the_plain_order(w, how):
    jev_on(w)
    import time
    plain = picks(suggest.chips(w, 'email er'))
    def ask(*a, **k):
        if how == 'slow': time.sleep(1.0); return {}
        raise RuntimeError('TypeSafe answered 503')
    t0 = time.perf_counter()
    with mock.patch('taskuary.decide.ask', side_effect=ask):
        out = suggest.chips(w, 'email er', rank=True)
    assert picks(out) == plain and out['ranker'] == 'plain' and time.perf_counter() - t0 < 0.9
    assert ('600 ms' if how == 'slow' else 'did not answer') in out['why']


def test_hipaa_ai_refuses_jev_and_settings_says_so(w):
    jev_on(w)
    w.save_connector({'Type': 'hipaa_ai', 'Name': 'HIPAA AI', 'Active': 1}, 't')
    with mock.patch('taskuary.decide.ask', side_effect=AssertionError('a third party under HIPAA AI')):
        out = suggest.chips(w, 'email er', rank=True)
    assert out['ranker'] == 'plain' and out['why'] == suggest.JEV_HIPAA and picks(out)[:2] == [('action', 'Email'), ('person', 'Erin Blake')]
    note = suggest.knob_notes(w)[suggest.RANK]
    assert 'HIPAA AI' in note['Note'] and 'decision' in note['Unavailable'] and set(note['Unavailable']) == set(note['Options']) - {'none'}


def test_the_decision_card_he_picks_under_ranked_by_ranks_whatever_reports_use(w):
    """Not Jev by name, and not only the card under Where reports go: Ranked by lists each decision-model card with a key by its name
    (the owner, 2026-12-04: "you should be able to choose decision model for prompts completion") - SubQ Snap through the same client."""
    jev_on(w)
    w.save_connector({'Type': 'subq', 'Name': 'SubQ Snap', 'Active': 1, 'Secret': 'sq-test'}, 't')
    sq = next(c for c in w.list_connectors() if c['Type'] == 'subq' and c['HasSecret'])
    ts = next(c for c in w.list_connectors() if c['Type'] == 'typesafe' and c['HasSecret'])
    from taskuary.reports import JUDGE_AI
    w.set_setting(JUDGE_AI, f"connector:{ts['ConnectorId']}", 't')          # ...reports judged by Jev
    note = suggest.knob_notes(w)[suggest.RANK]
    assert note['OptionLabels'][f"connector:{sq['ConnectorId']}"] == 'SubQ Snap' and 'Unavailable' not in note
    w.set_setting(suggest.RANK, f"connector:{sq['ConnectorId']}", 't')       # ...his typing ranked by SubQ
    r = mock.Mock(status_code=200, text='')
    r.json.side_effect = lambda: {'answers': {n: {'noul': 0.9 if 'Erin' in q['criteria']['true'] else 0.01}
                                              for n, q in post.call_args[0][2]['questions'].items()}}
    with mock.patch('taskuary.llm.post_retrying', return_value=r) as post:
        out = suggest.chips(w, 'email er', rank=True)
    assert post.call_args[0][0] == 'https://api.subq.ai/v1/systemone' and post.call_args[0][1]['Authorization'] == 'Bearer sq-test'
    assert out['ranker'] == 'subq' and [c['label'] for c in out['chips']] == ['Erin Blake']


def test_settings_names_jev_off_without_its_card_and_none_turns_it_off(w):
    assert 'decision-model card' in suggest.knob_notes(w)[suggest.RANK]['Note']
    jev_on(w)
    assert 'Note' not in suggest.knob_notes(w)[suggest.RANK]
    w.set_setting(suggest.RANK, 'none', 't')
    with mock.patch('taskuary.decide.ask', side_effect=AssertionError('he set none')):
        assert suggest.chips(w, 'email er', rank=True)['ranker'] == 'plain'


# ---- his picks reach the agent as facts ----------------------------------------------------------------------------------------------

def test_his_picks_become_facts_read_from_the_store_never_from_the_page(w):
    said = suggest.facts(w, [{'kind': 'action', 'id': 'email', 'label': 'Email'},
                             {'kind': 'person', 'id': 'erin@northwind.example', 'label': 'Erin Blake'},
                             {'kind': 'task', 'id': '1', 'label': 'TQ-0001 Vendor review'},
                             {'kind': 'person', 'id': 'someone@elsewhere.example', 'label': 'Erin Blake'},     # ...an address nobody knows
                             {'kind': 'action', 'id': 'linkedin:x_post', 'label': 'Post on X'}])               # ...an act not connected
    assert said.splitlines() == ['[Email] the act: Email - Gmail connected',
                                 '[Erin Blake] the person: Erin Blake <erin@northwind.example>',
                                 '[TQ-0001 Vendor review] the task TQ-0001: Vendor review']


def test_his_line_on_screen_is_what_he_typed_and_the_agent_hears_the_facts_under_it():
    from taskuary import general
    line = general.with_picked('Email Erin Blake about TQ-0001', '[Erin Blake] the person: Erin Blake <erin@northwind.example>')
    assert line.endswith('<erin@northwind.example>') and general.PICKED_HEAD in line
    assert general.his_line(line)['text'] == 'Email Erin Blake about TQ-0001'
    assert general.his_line({'ActorType': 'human', 'Body': line})['text'] == 'Email Erin Blake about TQ-0001'
    assert general.with_picked('hi', '') == 'hi'


def test_enter_carries_the_tokens_to_the_agent_on_both_doors():
    facts = '[Erin Blake] the person: Erin Blake <erin@northwind.example>'
    c, sent = TestClient(server.app), [{'kind': 'person', 'id': 'erin@northwind.example', 'label': 'Erin Blake'}]
    tid = server.store.create_task({'Title': 'Vendor review', 'Kind': 'general'}, 't')
    with mock.patch.object(suggest, 'facts', return_value=facts) as f, mock.patch('taskuary.general.to_agent', return_value={'kept': 1}) as to:
        r = c.post(f'/api/tasks/{tid}/assistant/messages', json={'text': 'Email Erin Blake the quote', 'picked': sent})
    assert r.status_code == 200 and f.call_args.args[1] == sent
    heard = to.call_args.args[2]
    assert heard.startswith('Email Erin Blake the quote\n\n') and heard.endswith(facts)
    with mock.patch.object(suggest, 'facts', return_value=facts), \
         mock.patch('taskuary.concierge.handoff_task', return_value={'taskId': 9, 'ref': 'TQ-0009'}) as h:
        r = c.post('/api/start', json={'text': 'Email Erin Blake the quote', 'picked': sent})
    assert r.status_code == 200
    assert h.call_args.args[1].endswith(facts) and h.call_args.kwargs['said'] == 'Email Erin Blake the quote'
    # ...a line with no picks is his words alone, as before
    with mock.patch('taskuary.general.to_agent', return_value={'kept': 1}) as to:
        c.post(f'/api/tasks/{tid}/assistant/messages', json={'text': 'thanks'})
    assert to.call_args.args[2] == 'thanks'


def test_a_bare_at_or_slash_keeps_its_whole_list_in_jevs_order(w):
    jev_on(w)
    with mock.patch('taskuary.decide.ask', side_effect=lambda k, s, q, t=20, **kw: {n: (False, 0.02 + i / 100) for i, n in enumerate(q)}):
        out = suggest.chips(w, '@', rank=True)
    assert out['ranker'] == 'typesafe' and [c['id'] for c in out['chips']] == ['ray@vendor.example', 'erin@northwind.example']


def test_the_bench_reads_his_world_and_only_asks_for_suggestions(capsys):
    "tools/suggest_bench.py: GETs to build its lines, then /api/suggest only - nothing written or sent."
    import importlib.util, pathlib
    spec = importlib.util.spec_from_file_location('suggest_bench', pathlib.Path(__file__).parent.parent / 'tools' / 'suggest_bench.py')
    bench = importlib.util.module_from_spec(spec); spec.loader.exec_module(bench)
    seen = []
    def call(base, token, method, path, body=None, timeout=15):
        seen.append((method, path.split('?')[0]))
        if path.startswith('/api/people'): return {'data': [{'Name': 'Erin Blake', 'Email': 'erin@northwind.example'}]}
        if path.startswith('/api/tasks'): return {'data': [{'Title': 'Vendor review'}]}
        return {'chips': [{'kind': 'person', 'label': 'Erin Blake', 'score': 0.8}], 'ms': 190.0, 'ranker': 'jev'}
    with mock.patch.object(bench, 'call', side_effect=call):
        assert bench.main(['http://127.0.0.1:8742', 'tok', '5', '--no-names']) == 0
    assert {m for m, p in seen if p != '/api/suggest'} == {'GET'} and [p for m, p in seen if m == 'POST'] == ['/api/suggest'] * 5
    out = capsys.readouterr().out
    assert 'p50' in out and 'p95' in out and 'jev x5' in out and 'Erin' not in out.split('\n\n', 1)[1].split('end to end')[0]


def test_his_line_kept_on_the_real_road_carries_the_facts_and_reads_as_his_words():
    "No mocks on the road: the line is kept with the facts under it for the agent, and every surface reads his words alone."
    from taskuary import general
    st = server.store
    st.add_message({'ExternalId': 'in-road-1', 'ConversationId': 'c-road', 'Channel': 'email', 'SourceName': 'alex@northwind.example', 'FromName': 'Erin Blake',
                    'FromEmail': 'erin@northwind.example', 'Subject': 'Quote', 'BodyText': 'Hi', 'SentAt': '2026-11-30 08:00:00', 'Status': 'routed'})
    suggest.forget()
    tid = st.create_task({'Title': 'Vendor review', 'Kind': 'general'}, 't')
    r = TestClient(server.app).post(f'/api/tasks/{tid}/assistant/messages', json={'text': 'Email Erin Blake the quote',
                                    'picked': [{'kind': 'person', 'id': 'erin@northwind.example', 'label': 'Erin Blake'}]})
    assert r.status_code == 200
    line = next(c for c in st.list_comments(tid, internal=True) if 'Email Erin Blake the quote' in str(c['Body']))
    assert general.line_said(line)['text'].endswith('[Erin Blake] the person: Erin Blake <erin@northwind.example>'), 'the agent hears the address'
    assert general.his_line(line)['text'] == 'Email Erin Blake the quote', 'his line on screen is what he typed'
