"""What the owner can pick under the prompt box as he types (suggest.py): things from his world - acts his connections take, people with
their addresses, tasks, files, notes - found by plain match at once, ordered at a pause by the decision-model card he picked (Suggestions by).
A pick writes nothing; his line carries it to the agent as facts. Invented people only (Alex Doyle at Northwind, Erin Blake, Payworth)."""
import json
from unittest import mock

import pytest
from fastapi.testclient import TestClient

from taskuary import server, suggest
from taskuary.decide import ask as REAL_ASK
from taskuary.store import MemoryStore


def test_the_endpoint_answers_the_box():
    with mock.patch.object(suggest, 'chips', return_value={'chips': [], 'ranker': 'plain', 'ms': 1.0}) as f:
        r = TestClient(server.app).post('/api/suggest', json={'text': 'reply to Erin', 'where': 'task', 'task_id': 7, 'caret': 5, 'rank': True,
                                                              'picked': [{'kind': 'action', 'id': 'email'}], 'skip': [[0, 5]]})
    assert r.status_code == 200 and r.json()['ranker'] == 'plain'
    assert f.call_args.args[1:] == ('reply to Erin', 'task', 7)
    assert f.call_args.kwargs == {'caret': 5, 'rank': True, 'picked': [{'kind': 'action', 'id': 'email'}], 'skip': [[0, 5]]}


# ---- the things he can pick ------------------------------------------------------------------------------------------------------

@pytest.fixture
def w(tmp_path, monkeypatch):
    """His world: Gmail and LinkedIn connected, GitHub's card there but off; Erin Blake wrote; one open task. Suggestions by his TypeSafe
    Jev card - which answers nothing unless a test says what it answers (its failing is the plain order). His home is his own: a skill
    another test left in the shared one was offered here ('vendor revi' found a vendor W-9 skill first, CI part 7)."""
    from taskuary import config
    monkeypatch.setattr(config, 'home', lambda: tmp_path)
    suggest.forget()
    v = MemoryStore()
    v.set_setting('owner_email', 'alex@northwind.example', 't')
    for t, n in (('gmail', 'Gmail'), ('linkedin', 'LinkedIn')): v.save_connector({'Type': t, 'Name': n, 'Active': 1, 'Secret': 'x'}, 't')
    v.add_message({'ExternalId': 'in-1', 'ConversationId': 'c-1', 'Channel': 'email', 'SourceName': 'alex@northwind.example', 'FromName': 'Erin Blake',
                   'FromEmail': 'erin@northwind.example', 'Subject': 'Vendor pricing', 'BodyText': 'Hi', 'SentAt': '2026-11-30 08:00:00', 'Status': 'routed'})
    v.add_message({'ExternalId': 'in-2', 'ConversationId': 'c-2', 'Channel': 'email', 'SourceName': 'alex@northwind.example', 'FromName': 'Ray Colton',
                   'FromEmail': 'ray@vendor.example', 'Subject': 'Quote', 'BodyText': 'Hi', 'SentAt': '2026-11-29 08:00:00', 'Status': 'routed'})
    v.create_task({'Title': 'Vendor review'}, 't')
    jev = v.save_connector({'Type': 'typesafe', 'Name': 'TypeSafe Jev', 'Active': 1, 'Secret': 'ts-test'}, 't')
    v.set_setting(suggest.BY, f'connector:{jev}', 't')
    with mock.patch('taskuary.decide.ask', side_effect=RuntimeError('no decision model in this test')): yield v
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
    # ...the word at his caret only: the act 'email' named stood while he was on it, and goes once he types on (the owner, 2026-12-11)
    assert [(c['kind'], c['label'], c['span']) for c in out['chips']] == [('person', 'Erin Blake', [6, 8])]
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
        for t in ('e', 'em', 'ema', 'emai', 'email', 'email e', 'email er', 'email eri'): out = suggest.chips(w, t)
        assert out['ranker'] == 'plain'
    assert picks(suggest.candidates(w, 'about vendor revi'))[:1] == [('task', 'TQ-0001 Vendor review')], 'the longer fit first'
    assert not [c for c in suggest.candidates(w, 'tell them the ven') if c['kind'] == 'task'], 'a task from four letters on'
    # ...a person by their name only - never by their mail domain ('vend' is not Ray at vendor.example)
    assert [(c['kind'], c['label']) for c in suggest.candidates(w, 'tell them the vend')] == [('task', 'TQ-0001 Vendor review')]
    # ...and at a keystroke only acts and people: a task, file or note comes with his pause, weighed
    assert suggest.chips(w, 'tell them the vend')['chips'] == []
    assert 'task' not in [c['kind'] for c in suggest.chips(w, 'tell them the vend', task_id=1, rank=True)['chips']], 'never the task the box is in'
    assert 'task' in [c['kind'] for c in suggest.chips(w, 'tell them the vend', rank=True)['chips']]
    assert picks(suggest.chips(w, 'email '))[:1] == [('action', 'Email')], 'past the word, the act it named stands - no blink at the space'
    assert 'task' not in [c['kind'] for c in suggest.candidates(w, 'about vendor ')], '...but a task only for the word he is typing'
    assert not [c for c in suggest.chips(w, 'about the vendor')['chips'] if c['span'][0] < 10], "a word typed before the caret's names only a whole act or person"


def test_a_token_already_in_the_box_is_neither_offered_nor_matched_again(w):
    out = suggest.chips(w, 'Email er', picked=[{'kind': 'action', 'id': 'email'}], skip=[[0, 5]])
    assert picks(out)[:1] == [('person', 'Erin Blake')] and ('action', 'Email') not in picks(out)


def test_a_pick_takes_only_the_words_that_start_its_name(w):
    """The owner, 2026-12-04: typing "send" and picking Email swapped his word for it. A thing found by meaning keeps his words (its span
    empty, after them); one whose name his words start takes those words only ('erin bl' -> Erin Blake, 'email' before it stays)."""
    from taskuary.suggest import _own
    assert _own('send', 0, 4, 'Email') == 4 and _own('please send', 0, 11, 'Email') == 11
    assert _own('email er', 0, 8, 'Erin Blake') == 6 and _own('em', 0, 2, 'Email') == 0


def test_his_connected_system_is_a_pick_and_its_agent_is_told_which_connection(w):
    """The owner, 2026-12-04: "pull data from sql" offered nothing - "it does not have connectors? meaning it can't pull with a tool?". Each
    connected system is a pick by its own name; an AI card is not one."""
    cid = w.save_connector({'Type': 'mssql', 'Name': 'Finance SQL', 'Active': 1, 'Secret': 'x'}, 't')
    suggest.forget()
    got = suggest.chips(w, 'after you pull data from sql')['chips']
    sql = next(c for c in got if c['kind'] == 'system')
    assert sql['id'] == str(cid) and sql['label'] == 'Finance SQL' and sql['match'] == 'sql'
    assert not [c for c in got if c['kind'] == 'system' and c['label'] == 'TypeSafe Jev']
    assert 'the connection: Finance SQL' in suggest.facts(w, [{'kind': 'system', 'id': str(cid)}])


def test_picking_writes_and_sends_nothing(w):
    def count(): return {t: w._one(f'SELECT COUNT(*) n FROM {t}')['n'] for t in ('task', 'review', 'message', 'comment', 'audit')}
    before = count()
    with mock.patch('taskuary.outbound.send', side_effect=AssertionError('nothing is sent from the box'), create=True):
        for t in ('email er', '@', '/', 'post on li'): suggest.chips(w, t, rank=True); suggest.facts(w, suggest.chips(w, t)['chips'])
    assert count() == before


# ---- the decision model orders them ---------------------------------------------------------------------------------------------------------------

@pytest.fixture
def ema(w):
    "Emaline Ward wrote too: 'ema' starts both her name and the act Email - the word at his caret fits two things."
    w.add_message({'ExternalId': 'in-3', 'ConversationId': 'c-3', 'Channel': 'email', 'SourceName': 'alex@northwind.example', 'FromName': 'Emaline Ward',
                   'FromEmail': 'emaline@northwind.example', 'Subject': 'Hello', 'BodyText': 'Hi', 'SentAt': '2026-11-28 08:00:00', 'Status': 'routed'})
    suggest.forget()
    return w


def test_jevs_probabilities_order_the_list(ema):
    seen = {}
    def ask(key, state, questions, timeout=20, **kw):
        seen.update(key=key, state=state, questions=questions)
        p = {q: 0.01 for q in questions}
        for n, (_i, crit) in questions.items():
            if crit.endswith(': Emaline Ward'): p[n] = 0.80
            if crit.endswith(': Email'): p[n] = 0.15
        return {n: (v >= 0.5, v) for n, v in p.items()}
    with mock.patch('taskuary.decide.ask', side_effect=ask):
        out = suggest.chips(ema, 'ask ema', 'task', task_id=1, rank=True)
    assert out['ranker'] == 'typesafe' and [(c['label'], c['score']) for c in out['chips']] == [('Emaline Ward', 0.8), ('Email', 0.15)], 'under the floor: gone'
    assert seen['key'] == 'ts-test' and 'HE IS TYPING: ask ema' in seen['state'] and 'IN HIS TASK: Vendor review' in seen['state']
    assert 'He is reaching for the act: Email' in [c for _i, c in seen['questions'].values()]
    assert 'He is reaching for the person: Emaline Ward' in [c for _i, c in seen['questions'].values()]
    # ...one pass a pause: the same words and things are not asked again
    with mock.patch('taskuary.decide.ask', side_effect=AssertionError('asked twice')):
        assert [c['label'] for c in suggest.chips(ema, 'ask ema', 'task', task_id=1, rank=True)['chips']] == ['Emaline Ward', 'Email']


def test_jev_finding_him_reaching_for_nothing_takes_the_list_away(ema):
    "He is writing words, not picking: Jev's no to every thing is no list - an empty list only ever comes from Jev's answer, never its failing."
    with mock.patch('taskuary.decide.ask', side_effect=lambda k, s, q, t=20, **kw: {n: (False, 0.01) for n in q}):
        out = suggest.chips(ema, 'ask ema', rank=True)
    assert out['chips'] == [] and out['ranker'] == 'typesafe'


@pytest.mark.parametrize('how', ['slow', 'fails'])
def test_a_slow_or_failing_jev_keeps_the_plain_order(ema, how):
    import threading
    plain = picks(suggest.chips(ema, 'ask ema'))
    gate, began, back = threading.Event(), threading.Event(), threading.Event()
    def ask(*a, **k):
        began.set()
        if how == 'slow': gate.wait(30); back.set(); return {}      # ...an answer that comes only once let: past the 600 ms it is given
        raise RuntimeError('TypeSafe answered 503')
    try:
        with mock.patch('taskuary.decide.ask', side_effect=ask):
            out = suggest.chips(ema, 'ask ema', rank=True)
        assert began.is_set() and not back.is_set(), 'the plain order came while the model was still out - never waited for'
    finally:
        gate.set()
        for _ in range(4): assert suggest._ASKING.acquire(timeout=10)          # ...its call back in: the next test's pause is not "still answering"
        for _ in range(4): suggest._ASKING.release()
    assert picks(out) == plain and out['ranker'] == 'plain'
    assert ('600 ms' if how == 'slow' else 'did not answer') in out['why']


def test_hipaa_ai_refuses_jev_and_settings_says_so(ema):
    ema.save_connector({'Type': 'hipaa_ai', 'Name': 'HIPAA AI', 'Active': 1}, 't')
    with mock.patch('taskuary.decide.ask', side_effect=AssertionError('a third party under HIPAA AI')):
        out = suggest.chips(ema, 'ask ema', rank=True)
    assert out['ranker'] == 'plain' and out['why'] == suggest.JEV_HIPAA and picks(out)[:2] == [('action', 'Email'), ('person', 'Emaline Ward')]
    assert 'HIPAA AI' in suggest.knob_notes(ema)[suggest.BY]['Note']


def test_suggestions_by_offers_only_the_decision_cards_switched_on_with_a_key_and_off(w):
    """ONE ROW (the owner, 2026-12-04): Suggestions by lists Off and each decision-model card that is on with its key, by its name - never a
    chat model, a card switched off or one with no key - and the card picked there is the one that orders his typing (SubQ Snap, its own client)."""
    w.save_connector({'Type': 'subq', 'Name': 'SubQ Snap', 'Active': 1, 'Secret': 'sq-test'}, 't')
    w.save_connector({'Type': 'subq', 'Name': 'SubQ spare', 'Active': 0, 'Secret': 'sq-off'}, 't')         # ...switched off
    w.save_connector({'Type': 'typesafe', 'Name': 'Jev without a key', 'Active': 1}, 't')                  # ...no key
    w.save_connector({'Type': 'anthropic', 'Name': 'Anthropic API', 'Active': 1, 'Secret': 'sk-x'}, 't')    # ...a chat model
    by = {c['Name']: f"connector:{c['ConnectorId']}" for c in w.list_connectors()}
    note = suggest.knob_notes(w)[suggest.BY]
    assert note['Options'] == ['off', by['TypeSafe Jev'], by['SubQ Snap']] and 'Note' not in note
    assert note['OptionLabels'] == {'off': 'Off', by['TypeSafe Jev']: 'TypeSafe Jev', by['SubQ Snap']: 'SubQ Snap'}
    w.set_setting(suggest.BY, by['SubQ Snap'], 't')
    r = mock.Mock(status_code=200, text='')
    r.json.side_effect = lambda: {'answers': {n: {'noul': 0.9 if 'Erin' in q['criteria']['true'] else 0.01}
                                              for n, q in post.call_args[0][2]['questions'].items()}}
    with mock.patch('taskuary.decide.ask', new=REAL_ASK), mock.patch('taskuary.llm.post_retrying', return_value=r) as post:
        out = suggest.chips(w, 'email er', rank=True)
    assert post.call_args[0][0] == 'https://api.subq.ai/v1/systemone' and post.call_args[0][1]['Authorization'] == 'Bearer sq-test'
    assert out['ranker'] == 'subq' and [c['label'] for c in out['chips']] == ['Erin Blake']


def test_off_or_no_card_on_is_no_list_and_the_row_points_to_connections(w):
    "Nothing is picked for him: Off is no list, a card he picked that is switched off is no list, and with none on the row says where to go."
    w.set_setting(suggest.BY, suggest.OFF, 't')
    assert suggest.chips(w, 'email er') == {'chips': [], 'ranker': 'plain', 'ms': mock.ANY, 'why': 'off'}
    jev = next(c for c in w.list_connectors() if c['Name'] == 'TypeSafe Jev')
    w.set_setting(suggest.BY, f"connector:{jev['ConnectorId']}", 't')
    w.save_connector({'ConnectorId': jev['ConnectorId'], 'Active': 0}, 't')
    assert suggest.chips(w, '@')['chips'] == []
    note = suggest.knob_notes(w)[suggest.BY]
    assert note['Options'] == ['off'] and note['Link'] == 'connections' and 'TypeSafe Jev or SubQ Snap' in note['Note'] and 'too slow' in note['Note']


@pytest.mark.parametrize('on, rank, judge, want', [
    ('0', 'connector:{jev}', 'connector:{jev}', 'off'),          # ...his switch off stays off
    ('1', 'connector:{snap}', '', 'connector:{snap}'),           # ...a card he named keeps it
    ('1', 'decision', 'connector:{jev}', 'connector:{jev}'),     # ...the one under Where reports go, a decision card with its key
    ('1', 'decision', 'connector:{gpt}', 'off'),                 # ...a chat model there is no decision card
    ('1', 'decision', '', 'off'),                                # ...never the first one with a key
    ('1', 'none', 'connector:{jev}', 'off')])
def test_the_old_rows_become_suggestions_by_once(tmp_path, on, rank, judge, want):
    from taskuary.store import SQLiteStore as Store
    db = str(tmp_path / 'tq.db')
    v = Store(db)
    ids = {'jev': v.save_connector({'Type': 'typesafe', 'Name': 'TypeSafe Jev', 'Active': 1, 'Secret': 'ts'}, 't'),
           'snap': v.save_connector({'Type': 'subq', 'Name': 'SubQ Snap', 'Active': 1, 'Secret': 'sq'}, 't'),
           'gpt': v.save_connector({'Type': 'openai', 'Name': 'OpenAI', 'Active': 1, 'Secret': 'sk'}, 't')}
    for k, val in (('suggest_on', on), ('suggest_rank', rank.format(**ids)), ('suggest_engine', 'intent1'), ('intent1_key', 'sealed'),
                   ('judge_ai', judge.format(**ids))): v.set_setting(k, val, 'owner')
    v.cx.execute("DELETE FROM setting WHERE Name='suggest_by'"); v.close()
    v = Store(db)
    assert v.get_setting(suggest.BY) == want.format(**ids)
    assert not v._rows("SELECT Name FROM setting WHERE Name IN ('suggest_on','suggest_rank','suggest_engine','intent1_key','intent1_url')")
    v.set_setting(suggest.BY, 'off', 'owner'); v.close()
    assert Store(db).get_setting(suggest.BY) == 'off', 'once: his later choice stands'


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


# ---- context, not letters: the systems his line names bring their own steps --------------------------------------------------------------

@pytest.fixture
def sql(w):
    """Finance SQL (a SQL Server card) beside Teams and Telegram; its catalogue lists three tables through the card's own executor - the
    stand-in answers the listing query only, and counts how often it was read."""
    from taskuary import reports
    for t, n in (('teams', 'Microsoft Teams'), ('telegram', 'Telegram')): w.save_connector({'Type': t, 'Name': n, 'Active': 1, 'Secret': 'x'}, 't')
    cid = w.save_connector({'Type': 'mssql', 'Name': 'Finance SQL', 'Active': 1, 'Secret': 'x'}, 't')
    ran = []
    def run(cfg):
        ran.append(cfg)
        assert 'INFORMATION_SCHEMA.TABLES' in cfg['query'] and cfg['connector_id'] == cid
        return reports.rows_out([{'s': 'dbo', 'n': 'Invoices'}, {'s': 'dbo', 'n': 'Vendors'}, {'s': 'ap', 'n': 'Payments'}], 500)
    suggest.forget()
    with mock.patch.dict(reports.REGISTRY, {'mssql': run}): yield w, cid, ran


def test_a_system_named_in_his_line_brings_its_own_steps_not_one_letter_hits(sql):
    "The owner's line, 2026-12-04: '... check in Microsoft SQL Server on t' offered Teams, GitHub and Telegram on the letter 't' and the word 'on'."
    w, cid, _ = sql
    line = 'Email Erin Blake can you check in Finance SQL on t'
    for rank in (False, True):
        got = picks(suggest.chips(w, line, rank=rank))
        assert got[0] == ('action', 'Query Finance SQL'), got
        assert not [l for _, l in got if 'Teams' in l or 'Telegram' in l], got
    q = next(c for c in suggest.chips(w, line)['chips'] if c['label'] == 'Query Finance SQL')
    assert q['id'] == f'read:{cid}:mssql' and q['span'] == [len(line), len(line)] and q['match'] == '', 'his words stay; the act goes after them'
    # ...and a one- or two-letter fragment after a short word brings nothing by itself where no system is named
    assert suggest.chips(w, 'can you look at this on t')['chips'] == []
    assert not [c for c in suggest.chips(w, 'please check on te')['chips'] if c['kind'] == 'action']
    assert ('action', 'Message on Microsoft Teams') in picks(suggest.chips(w, 'please check on tea')), 'three letters of its name still find it'
    # ...the database named by its card's own words too: 'sql' anywhere in the line
    assert ('action', 'Query Finance SQL') in picks(suggest.chips(w, 'pull the numbers from sql and '))


def test_after_query_its_tables_are_picks_read_from_its_own_catalogue_at_the_pause(sql):
    w, cid, ran = sql
    line = 'can you check in Finance SQL on t '
    q = {'kind': 'action', 'id': f'read:{cid}:mssql', 'label': 'Query Finance SQL'}
    text = line + 'Query Finance SQL '
    tok = [[len(line), len(line) + len(q['label'])]]
    assert not [c for c in suggest.chips(w, text + 'inv', picked=[q], skip=tok)['chips'] if c['kind'] == 'object'], 'a keystroke never reads the system'
    assert ran == []
    suggest.chips(w, text, picked=[q], skip=tok, rank=True)                     # ...his pause: read once, kept
    assert len(ran) == 1 and ran[0]['max_rows'] == suggest.OBJECTS_MAX
    right_after = picks(suggest.chips(w, text, picked=[q], skip=tok))
    assert [l for k, l in right_after if k == 'object'] == ['table dbo.Invoices', 'table dbo.Vendors', 'table ap.Payments'], 'in its own order'
    out = suggest.chips(w, text + 'inv', picked=[q], skip=tok)['chips']
    assert [(c['kind'], c['label']) for c in out][:1] == [('object', 'table dbo.Invoices')]
    inv = out[0]
    assert inv['id'] == f'{cid}:dbo.Invoices' and inv['match'] == 'inv' and inv['span'] == [len(text), len(text) + 3]
    for t in ('inv', 'invo'): suggest.chips(w, text + t, picked=[q], skip=tok, rank=True)
    assert len(ran) == 1, 'cached per system: not read again within its TTL'
    # ...a table never comes where its system is not in his line
    assert not [c for c in suggest.chips(w, 'send the inv', rank=True)['chips'] if c['kind'] == 'object']
    # ...his picks reach the agent as facts, read again from the store and the system's own listing
    said = suggest.facts(w, [q, {'kind': 'object', 'id': inv['id'], 'label': inv['label']}, {'kind': 'object', 'id': f'{cid}:dbo.Nothing'}])
    assert said.splitlines() == [f'[Query Finance SQL] the act: query Finance SQL - the tool mssql, connector_id {cid}',
                                 f'[table dbo.Invoices] the table: dbo.Invoices in Finance SQL (connector_id {cid})']


def test_every_system_that_lists_brings_its_own_objects_by_its_own_word_one_road(sql):
    """The owner, 2026-12-04: "this is just this tool but it should work on all tools of course". A database (its tables) and a tracker (its
    projects) beside it: each lists through its own read on its own executor, by its own word, only at his pause; a system that lists
    nothing offers its tools alone."""
    from taskuary import connectorcatalog as cc, reports
    w, sid, ran = sql
    jid = w.save_connector({'Type': 'jira', 'Name': 'Northwind Jira', 'Active': 1, 'Secret': 'x',
                            'ConfigJson': json.dumps({'site': 'northwind.example', 'email': 'alex@northwind.example'})}, 't')
    listed = []
    def projects(cfg):
        listed.append(cfg)
        assert cfg['_card']['ConnectorId'] == jid, 'the card the listing names is the card that runs'
        return '2 projects', json.dumps([{'name': 'Ledger', 'key': 'LED'}, {'name': 'Portal', 'key': 'POR'}])
    assert cc.lists('jira')['tool'] == 'jira_projects' and cc.lists('mssql')['word'] == 'table' and cc.lists('telegram') == {}
    with mock.patch.dict(reports.REGISTRY, {'jira_projects': projects}):
        line = 'can you check in Northwind Jira and Finance SQL for '
        keyed = suggest.chips(w, line + 'led')['chips']
        assert not [c for c in keyed if c['kind'] == 'object'] and listed == [] and ran == [], 'a keystroke lists nothing'
        suggest.chips(w, line, rank=True)                                        # ...his pause: each system named lists once
        assert len(listed) == 1 and len(ran) == 1
        got = picks(suggest.chips(w, line + 'led'))
        assert got[0] == ('object', 'project Ledger'), got
        assert ('object', 'table dbo.Invoices') in picks(suggest.chips(w, line + 'invo'))
        # ...straight after he picked the tracker itself: its projects, nothing typed yet
        j = {'kind': 'system', 'id': str(jid), 'label': 'Northwind Jira'}
        text, tok = 'look in Northwind Jira ', [[8, 22]]
        right_after = [l for k, l in picks(suggest.chips(w, text, picked=[j], skip=tok)) if k == 'object']
        assert right_after == ['project Ledger', 'project Portal'], right_after
        # ...a system that lists nothing (Telegram) brings no objects - only its own steps
        assert not [c for c in suggest.chips(w, 'post it on Telegram ', rank=True)['chips'] if c['kind'] == 'object']
        led = next(c for c in suggest.chips(w, line + 'led')['chips'] if c['label'] == 'project Ledger')
        assert led['id'] == f'{jid}:Ledger' and led['word'] == 'project' and led['sub'] == 'in Northwind Jira'
        said = suggest.facts(w, [led, {'kind': 'object', 'id': f'{sid}:dbo.Vendors', 'label': 'table dbo.Vendors'}])
    assert said.splitlines() == [f'[project Ledger] the project: Ledger in Northwind Jira (connector_id {jid})',
                                 f'[table dbo.Vendors] the table: dbo.Vendors in Finance SQL (connector_id {sid})']


def test_a_listing_runs_only_as_a_read_of_the_systems_own_card(sql):
    "The listing runs unpressed: a catalogue `lists` naming a write, or another card's tool, lists nothing and runs nothing."
    from taskuary import connectorcatalog as cc, reports
    w, sid, ran = sql
    ran_write = []
    bad = {'word': 'table', 'tool': 'github_close', 'name': 'n'}
    with mock.patch.object(cc, 'lists', return_value=bad), mock.patch.dict(reports.REGISTRY, {'github_close': lambda cfg: ran_write.append(cfg)}):
        suggest.chips(w, 'in Finance SQL ', rank=True)
    assert ran_write == [] and ran == [] and suggest.objects(w, sid) == []


def test_the_decision_model_judges_against_his_whole_line_and_the_systems_it_names(sql):
    w, cid, _ = sql
    seen = {}
    def ask(key, state, questions, timeout=20, **kw):
        seen.update(state=state, questions=[c for _i, c in questions.values()])
        return {n: (('Query Finance SQL' in c), 0.9 if 'Query Finance SQL' in c else 0.01) for n, (_i, c) in questions.items()}
    line = 'Email Erin Blake can you check in Finance SQL on t'
    with mock.patch('taskuary.decide.ask', side_effect=ask):
        out = suggest.chips(w, line, rank=True)
    assert f'HE IS TYPING: {line}' in seen['state'] and 'HIS LINE NAMES: Finance SQL (Microsoft SQL Server connection)' in seen['state']
    assert 'He is reaching for the act: Query Finance SQL' in seen['questions']
    assert [c['label'] for c in out['chips']] == ['Query Finance SQL'] and out['ranker'] == 'typesafe'


@pytest.fixture
def ap(sql):
    """The owner's report, 2026-12-11: "I type something about sql and it completes stampli or some random thing..". Beside Finance SQL an
    invoice app is connected (QuickBooks: 'Enter the bill', 'Enter the expense') and its notices write in; Summer Fields works at a supplier."""
    w, cid, ran = sql
    w.save_connector({'Type': 'quickbooks', 'Name': 'QuickBooks', 'Active': 1, 'Secret': 'x'}, 't')
    for i, (n, e) in enumerate((('Spendly', 'notifications@spendly.example'), ('Summer Fields', 'summer@supplies.example'))):
        w.add_message({'ExternalId': f'ap-{i}', 'ConversationId': f'ap-{i}', 'Channel': 'email', 'SourceName': 'alex@northwind.example', 'FromName': n,
                       'FromEmail': e, 'Subject': 'Invoice approval', 'BodyText': 'Hi', 'SentAt': '2026-11-27 08:00:00', 'Status': 'routed'})
    suggest.forget()
    return w, cid, ran


def test_the_sql_line_offers_the_sql_systems_steps_never_an_unrelated_act_or_person(ap):
    "Every keystroke of his line, and its pause with the ranker failing: only Finance SQL's own things, or a person by the start of their name."
    w, cid, _ = ap
    line = "pull last month's totals from the finance sql"
    for i in range(1, len(line) + 1):
        for c in suggest.chips(w, line[:i])['chips']:
            assert c['kind'] == 'person' or 'Finance SQL' in (c['label'], c.get('sub', '')[len('read on '):]), (line[:i], c)
            assert c['kind'] != 'person' or any(x.startswith(c['match'].lower()) for x in c['label'].lower().split()), (line[:i], c)
    got = picks(suggest.chips(w, line, rank=True))       # ...the ranker errs in this world: (a) stands
    assert set(got[:2]) == {('action', 'Query Finance SQL'), ('system', 'Finance SQL')} and not [l for _, l in got if 'QuickBooks' in l], got
    # ...the earlier word 'the' never brings 'Enter the bill on QuickBooks', with the system named or not
    assert not [c for c in suggest.chips(w, 'pull the totals from the finance sql and ')['chips'] if 'QuickBooks' in c['label']]
    assert suggest.chips(w, "pull last month's totals from the f")['chips'] == []
    # ...nor mid-word, nor by a person's mail domain or company, nor by a word list of what an act means
    for t in ('ill', 'ooks', 'notif', 'supp', 'invoice', 'pay'):
        assert suggest.chips(w, f'check the {t}')['chips'] == [], t
    # ...but the act by the start of its own name, or its system's, and a person by theirs
    assert ('action', 'Enter the bill on QuickBooks') in picks(suggest.chips(w, 'please ente'))
    assert ('action', 'Enter the bill on QuickBooks') in picks(suggest.chips(w, 'in quickb'))
    assert ('person', 'Spendly') in picks(suggest.chips(w, 'ask spen')) and ('person', 'Summer Fields') in picks(suggest.chips(w, 'ask fie'))


def test_two_letters_offer_only_people(ap):
    w, _, _ = ap
    assert {c['kind'] for c in suggest.chips(w, 'can you su')['chips']} == {'person'}
    assert {c['kind'] for c in suggest.chips(w, 'can you qu')['chips']} <= {'person'}
    assert ('action', 'Enter the bill on QuickBooks') in picks(suggest.chips(w, 'can you /qu')), "'/' narrows from its first letter"


def test_a_ranker_that_times_out_leaves_only_matching_chips(ap):
    import time
    w, _, _ = ap
    def slow(*a, **k): time.sleep(1.0); return {}
    for line in ('can you pull the totals from the finance sql for the', 'can you pull the totals from the finance sql for su'):
        with mock.patch('taskuary.decide.ask', side_effect=slow):
            out = suggest.chips(w, line, rank=True)
        assert out['ranker'] == 'plain' and '600 ms' in out['why']
        assert [k for k, l in picks(out) if k != 'person' and 'Finance SQL' not in l] == [], picks(out)
        assert [l for k, l in picks(out) if k == 'person'] == (['Summer Fields'] if line.endswith('su') else []), picks(out)


def test_the_keystroke_list_stays_fast_with_a_system_named(sql):
    "A keystroke is plain match alone with a system named: no listing read, no wait on one, no model - those come with his pause."
    w, _, ran = sql
    suggest.chips(w, 'warm')
    line = 'Email Erin Blake can you check in Finance SQL on the invoices table for la'
    slow = []
    with mock.patch.object(suggest, 'refresh', side_effect=lambda *a, **k: slow.append('refresh')), \
         mock.patch('taskuary.decide.ask', side_effect=lambda *a, **k: slow.append('ask')), \
         mock.patch('taskuary.llm.build_llm', side_effect=lambda *a, **k: slow.append('model')):
        outs = [suggest.chips(w, line[:i]) for i in range(20, len(line))]
    assert slow == [] and ran == [] and {o['ranker'] for o in outs} == {'plain'}


# ---- his skills and routines are picks by the same road (the owner, 2026-12-04: "Shouldn't prompt completion include skills? and also routines") ----

@pytest.fixture
def lib(w, tmp_path, monkeypatch):
    "His skills folder holds a user-management skill; he saved a write routine and a dashboard."
    from taskuary import config, skills
    monkeypatch.setattr(config, 'home', lambda: tmp_path)
    skills.write('user-management', skills.front('user-management', 'Add, change or remove a user across his systems.') + 'Open each system, find the user, make the change.\n')
    rid = w.save_source({'Channel': 'report', 'Address': 'Weekly payroll check', 'Active': 1,
                         'ConfigJson': json.dumps({'type': 'agent', 'title': 'Weekly payroll check', 'access': 'write', 'daily_at': '09:00'})}, 't')
    did = w.save_source({'Channel': 'report', 'Address': 'Vendor spend', 'Active': 1, 'ConfigJson': json.dumps({'type': 'dashboard', 'title': 'Vendor spend'})}, 't')
    suggest.forget()
    return w, str(rid), str(did)


def test_a_half_typed_skill_name_offers_that_skill_and_takes_its_words(lib):
    w, _, _ = lib
    text = 'Can you run the user management ski'
    got = [c for c in suggest.chips(w, text, rank=True)['chips'] if c['kind'] == 'skill']
    assert [(c['id'], c['label']) for c in got] == [('user-management', 'user management skill')]
    assert got[0]['span'] == [text.index('user'), len(text)], 'the words that start its name become the token'
    assert not [c for c in suggest.chips(w, 'Can you run the ski', rank=True)['chips'] if c['kind'] == 'skill'], "'the ski' alone is no title"
    assert not [c for c in suggest.chips(w, 'user management ski')['chips'] if c['kind'] == 'skill'], 'a title waits for his pause, as a task does'


def test_a_routine_or_dashboard_name_offers_it_with_its_kind(lib):
    w, rid, did = lib
    got = {(c['kind'], c['id'], c['label'], c.get('word')) for c in suggest.chips(w, 'run the weekly payr', rank=True)['chips']}
    assert ('routine', rid, 'Weekly payroll check routine', 'routine') in got
    got = {(c['kind'], c['id'], c['label']) for c in suggest.chips(w, 'share the vendor spend dash', rank=True)['chips']}
    assert ('routine', did, 'Vendor spend dashboard') in got


def test_the_pools_are_read_once_not_per_keystroke(lib):
    w, _, _ = lib
    from taskuary import skills, workflows
    suggest.chips(w, 'user management ski', rank=True)
    with mock.patch.object(skills, 'list_all', side_effect=AssertionError('no skills scan per keystroke')), \
         mock.patch.object(workflows, 'setups', side_effect=AssertionError('no routines read per keystroke')):
        for t in ('user management skil', 'run the weekly pay', 'run the weekly payr'): suggest.chips(w, t, rank=True)


def test_a_picked_skill_or_routine_reaches_the_agent_as_that_item(lib):
    w, rid, _ = lib
    said = suggest.facts(w, [{'kind': 'skill', 'id': 'user-management', 'label': 'user management skill'},
                             {'kind': 'routine', 'id': rid, 'label': 'Weekly payroll check routine'},
                             {'kind': 'skill', 'id': 'nothing-here'}, {'kind': 'routine', 'id': '99999'}]).split('\n')
    assert said == ['[user management skill] his skill: user-management: Add, change or remove a user across his systems.',
                    f'[Weekly payroll check routine] his routine: Weekly payroll check (#{rid}, routine) - runs {said[1].split(" - runs ")[1]}']
    from taskuary import workflows
    assert said[1].split('his routine: ')[1] in workflows.lookup(w, ''), 'the line the routines tool lists, by which the agent runs it'


def test_hipaa_decision_scores_order_local_matches_without_a_provider(ema):
    cid = ema.save_connector({'Type': 'hipaa_ai', 'Name': 'HIPAA AI', 'Active': 1}, 't')
    assert suggest.LOCAL in suggest.knob_notes(ema)[suggest.BY]['Options']
    ema.set_setting(suggest.BY, suggest.LOCAL, 't')
    assert set(suggest.SCORES['email']) == set(suggest.KINDS)
    assert all(set(row) == set(suggest.KINDS) and all(0 <= x <= 1 for x in row.values()) for row in suggest.SCORES.values())
    args = dict(picked=[{'kind': 'action', 'id': 'meeting', 'label': 'Schedule a meeting'}], skip=[[0, 18]])
    with mock.patch.object(suggest, 'state', side_effect=AssertionError('no private context')), \
         mock.patch.object(suggest._JEV, 'submit', side_effect=AssertionError('no hosted ranking')), \
         mock.patch('requests.sessions.Session.request', side_effect=AssertionError('no remote request')):
        text = 'Schedule a meeting ema'
        before = suggest.chips(ema, text, **args)
        after = suggest.chips(ema, text, rank=True, **args)
        assert picks(before)[:2] == [('action', 'Email'), ('person', 'Emaline Ward')]
        assert picks(after)[:2] == list(reversed(picks(before)[:2]))
        assert after['ranker'] == suggest.LOCAL
        assert picks(suggest.chips(ema, text, rank=True)) == picks(after)
        assert picks(suggest.chips(ema, 'Schedule a meeting @ema', rank=True, **args)) == [('person', 'Emaline Ward')]
        assert suggest.chips(ema, 'ema', rank=True)['ranker'] == 'plain'
        ema.save_connector({'ConnectorId': cid, 'Active': 0}, 't')
        assert not suggest.chips(ema, text, rank=True, **args)['chips']


def test_settings_show_only_available_suggestion_modes(w):
    from taskuary import server
    def row():
        with mock.patch.object(server, 'store', w):
            return next((r for r in server.settings()['data'] if r['Name'] == suggest.BY), None)
    saved = w.get_setting(suggest.BY)
    assert row()['Options'] == ['off', saved]
    hip = w.save_connector({'Type': 'hipaa_ai', 'Name': 'HIPAA AI', 'Active': 1}, 't')
    assert row()['OptionLabels'][saved] == 'Local matching only'
    assert w.get_setting(suggest.BY) == saved
    w.set_setting(suggest.BY, 'off', 't')
    assert row()['Options'] == ['off', suggest.LOCAL]
    w.set_setting(suggest.BY, suggest.LOCAL, 't')
    w.save_connector({'ConnectorId': hip, 'Active': 0}, 't')
    assert row()['Value'] == 'off' and w.get_setting(suggest.BY) == suggest.LOCAL
    w.save_connector({'ConnectorId': int(saved.split(':')[1]), 'Active': 0}, 't')
    assert row() is None
