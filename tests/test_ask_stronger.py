"""The agent asks a stronger model itself when it is stuck (the owner, 2026-11-06: "don't like cap. if it needs it, it calls it"):
one call on the strong gear of its brain, no daily cap, logged as a route with what it used."""
import json
from unittest import mock

from taskuary import aiusage, askstronger, brainroute
from taskuary.store import MemoryStore


def _post(body, status=200):
    r = mock.Mock(); r.status_code, r.text = status, json.dumps(body); r.json.return_value = body; return r


def test_ask_stronger_runs_once_on_the_strong_gear_with_no_cap_and_is_on_the_fold():
    s = MemoryStore(); cid = s.get_connector_by_type('openai')['ConnectorId']
    s.save_connector({'ConnectorId': cid, 'Secret': 'sk-test-0123456789', 'Active': 1,
                      'ConfigJson': json.dumps({'model': 'gpt-5-mini'})}, 'owner')
    s.set_setting('assistant_ai', f'connector:{cid}', 'owner')
    brainroute.save_by_level(s, {'hard': {'pick': f'connector:{cid}', 'model': 'gpt-5-pro'}})     # hard work's one place
    s.set_setting(brainroute.CAP_KEY, '0', 'owner')                     # the day's cap is spent: the agent's own ask is not under it
    tid = s.create_task({'Title': 'Which contract wins', 'Status': 'open', 'Kind': 'general'}, 'owner')
    sent = []
    def post(url, headers=None, json=None, timeout=None):
        sent.append(json['model'])
        return _post({'model': json['model'], 'choices': [{'message': {'content': 'Contract B.'}}], 'usage': {'prompt_tokens': 700, 'completion_tokens': 90}})
    with mock.patch('taskuary.llm.requests.post', side_effect=post):
        out = askstronger.ask(s, tid, 'Which renewal is cheaper over 3 years?', 'A: $4,860/yr flat. B: $4,200 rising 5%.')
    assert out['ok'] and out['answer'] == 'Contract B.' and sent == ['gpt-5-pro']
    r = s.brain_routes(tid, limit=1)[0]
    assert (r['Rule'], r['Tier'], r['TokensIn'], r['TokensOut']) == ('agent asked', 'strong', 700, 90)
    assert aiusage.for_task(s, tid)['rows'][0]['what'] == 'a question the agent asked a stronger model'
    # ...and it is told the task by the one line every turn is headed with (general.on_goal): its goal as it was made, not the name it has by now
    s.update_task(tid, {'Title': 'Renewal maths'}, 'owner'); asked = []
    def heard(url, headers=None, json=None, timeout=None):
        asked.append(json['messages'][-1]['content'])
        return _post({'model': json['model'], 'choices': [{'message': {'content': 'B.'}}], 'usage': {'prompt_tokens': 1, 'completion_tokens': 1}})
    with mock.patch('taskuary.llm.requests.post', side_effect=heard):
        askstronger.ask(s, tid, 'Which renewal is cheaper over 3 years?')
    assert asked == ['First asked: Which contract wins\n\nThe question:\nWhich renewal is cheaper over 3 years?'], asked


def test_ask_stronger_with_nothing_stronger_says_so_and_the_tool_is_listed():
    from taskuary import agenttools
    s = MemoryStore(); cid = s.get_connector_by_type('mistral')['ConnectorId']
    s.save_connector({'ConnectorId': cid, 'Secret': 'sk-test-0123456789', 'Active': 1, 'ConfigJson': json.dumps({'model': 'mistral-large'})}, 'owner')
    s.set_setting('assistant_ai', f'connector:{cid}', 'owner')
    tid = s.create_task({'Title': 'Hard call', 'Status': 'open', 'Kind': 'general'}, 'owner')
    out = askstronger.ask(s, tid, 'Which one?')
    assert not out['ok'] and 'no brain here has a stronger model' in out['says']
    # ...reachable: the core is listed, every other tool is found by its name through the one door (find_tools, docs/AGENT-DESIGN.md pillar 3)
    assert 'ask_stronger' in agenttools.TOOLS and 'find_tools' in {t['name'] for t in agenttools.listing()}
    assert agenttools.call(s, tid, 'ask_stronger', {'question': 'q'}, {'ask_stronger': lambda t, q, c: {'ok': True, 'answer': 'A'}}) == agenttools.DONE + 'A'
    # ...and no answer is the tool's failure, with the way on - never handed back as if it were the stronger model's word
    import pytest
    with pytest.raises(ValueError, match='own judgement'):
        agenttools.call(s, tid, 'ask_stronger', {'question': 'q'}, {'ask_stronger': lambda t, q, c: {'ok': False, 'says': 'Mistral could not be started - go on with your own judgement'}})
    from taskuary import general


def test_several_searches_in_one_call_run_together():
    """The walk, 2026-11-22: a price check was minutes on the HIPAA road - each web search its own model round, one after another. Several
    queries in one call run at once, each answer under its own query."""
    import time as _t
    from unittest import mock
    from taskuary import agenttools, webtools
    from taskuary.store import MemoryStore
    s = MemoryStore(); tid = s.create_task({'Title': 'Chair prices', 'Kind': 'general', 'Status': 'in_progress'}, 'owner')
    def slow(store, t, q, *a, **k): _t.sleep(0.5); return f'price for {q}'      # the sleep is the point: three slow searches must take one's time, not three
    with mock.patch.object(webtools, 'search', side_effect=slow), mock.patch('taskuary.harness.searcher', return_value=None):
        t0 = _t.time(); out = agenttools.call(s, tid, 'web_search', {'queries': ['Aeron new price', 'Aeron used price', 'Leap price']}, {})
    assert _t.time() - t0 < 1.2 and all(f'SEARCH: {q}' in out and f'price for {q}' in out for q in ('Aeron new price', 'Aeron used price', 'Leap price'))
