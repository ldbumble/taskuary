"""WHAT AN ACP TURN USED, AND THE MODEL IT RUNS ON (the owner's live install, 2026-11-06). A general turn over ACP logged its model and its
time but no tokens: the argv road reads claude's `result` and codex's `turn.completed`, and the ACP road read nothing. Both adapters answer
session/prompt with the turn's `usage` and name its model in _meta.quota; a turn whose answer has none is read from the CLI's own log by
its session id, from the turn's start. And our model ids are matched to the agent's own spelling quietly - "claude offers no model
'claude-opus-5-5' over ACP - it runs on opus" was an agent step in the owner's chat. The agent is tests/fake_acp_server.py."""
import json, sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

import pytest

from taskuary import acp, agents, aiusage, brainroute, sessionrecord
from taskuary.store import MemoryStore

pytestmark = pytest.mark.acp
FAKE = [sys.executable, str(Path(__file__).parent / 'fake_acp_server.py')]
HERE = str(Path(__file__).parent)


def _metered_turn(s, tid, prof, env=None):
    "One general turn through the meter build_llm puts round every brain (aiusage.Metered), onto a route row of its own."
    r = brainroute.choose(s, 'general', task=tid)
    rid = brainroute.log(s, r, tid)
    brain = aiusage.Metered(s, rid, lambda *a, **k: agents.run_cli(prof, 'find the venue', lambda *a: None, extra_env=env)[0])
    with mock.patch.object(agents, '_resolve_cmd', return_value=[FAKE[0]]), agents.run_context(s, tid): out = brain()
    return out, s.brain_routes(tid, limit=1)[0]


def _task(s): return s.create_task({'Title': 'Find the venue address', 'Status': 'open'}, 'owner')


def test_the_adapters_own_count_lands_on_the_route_row():
    s = MemoryStore(); tid = _task(s)
    prof = {'cmd': FAKE[0], 'args': [], 'acp': FAKE[1:], 'acp_ok': True, 'cwd': HERE}
    out, row = _metered_turn(s, tid, prof, {'FAKE_ACP_USAGE': '1'})
    assert out.startswith('granted')
    # inputTokens leave the cache out (as Anthropic's do): in = 12 + 400 written + 3000 read
    assert (row['Ran'], row['TokensIn'], row['Cached'], row['TokensOut'], row['Calls']) == ('claude-opus-5-5', 3412, 3000, 250, 1)
    assert row['Ms'] is not None


def test_a_cut_short_turn_keeps_its_reported_usage_once():
    s = MemoryStore(); tid = _task(s)
    prof = {'cmd': FAKE[0], 'args': [], 'acp': FAKE[1:], 'acp_ok': True, 'cwd': HERE}
    with pytest.raises(acp.CutShort):
        _metered_turn(s, tid, prof, {'FAKE_ACP_USAGE': '1', 'FAKE_ACP_STOP': 'cancelled'})
    for _ in range(2):
        row = s.brain_routes(tid, limit=1)[0]
        assert (row['Calls'], row['TokensIn'], row['Cached'], row['TokensOut']) == (1, 3412, 3000, 250)


@pytest.mark.parametrize('failed', [True, False])
def test_continuation_keeps_each_completed_response_usage(failed):
    s = MemoryStore(); tid = _task(s)
    prof = {'cmd': FAKE[0], 'args': [], 'acp': FAKE[1:], 'acp_ok': True, 'cwd': HERE}
    request = acp.ACPClient.request
    prompts = []
    def adapter_request(client, method, *args, **kwargs):
        if method != 'session/prompt': return request(client, method, *args, **kwargs)
        prompts.append(method)
        if len(prompts) > 1:
            if failed: raise acp.ACPAgentError('continuation failed')
            return request(client, method, *args, **kwargs)
        client.carry.append('Synthetic refusal')
        return {'stopReason': 'cancelled', 'usage': {'inputTokens': 10, 'cachedReadTokens': 2, 'outputTokens': 4}}
    with mock.patch.object(acp.ACPClient, 'request', adapter_request):
        if failed:
            with pytest.raises(acp.ACPAgentError, match='continuation failed'):
                _metered_turn(s, tid, prof)
        else:
            out, _ = _metered_turn(s, tid, prof, {'FAKE_ACP_USAGE': '1'})
            assert out.startswith('granted')
    assert len(prompts) == 2
    for _ in range(2):
        row = s.brain_routes(tid, limit=1)[0]
        expected = (1, 12, 2, 4) if failed else (1, 3424, 3002, 254)
        assert (row['Calls'], row['TokensIn'], row['Cached'], row['TokensOut']) == expected
        assert aiusage.row(s, row)['tokens'] == (14 if failed else 676)


def test_an_adapter_error_after_a_counted_response_keeps_usage(tmp_path):
    s = MemoryStore(); tid = _task(s)
    prof = {'cmd': FAKE[0], 'args': [], 'acp': FAKE[1:], 'acp_ok': True, 'cwd': HERE}
    script = tmp_path / 'turn.json'
    script.write_text(json.dumps([{'when': 'venue', 'first': 'Synthetic adapter failure'}]))
    prompt = acp.ACPClient.prompt
    def adapter_prompt(client, *args, **kwargs):
        client.unnamed_own = True
        return prompt(client, *args, **kwargs)
    with mock.patch.object(acp.ACPClient, 'prompt', adapter_prompt), pytest.raises(acp.ACPAgentError, match='Synthetic adapter failure'):
        _metered_turn(s, tid, prof, {'FAKE_ACP_USAGE': '1', 'FAKE_ACP_SCRIPT': str(script)})
    row = s.brain_routes(tid, limit=1)[0]
    assert (row['Calls'], row['TokensIn'], row['Cached'], row['TokensOut']) == (1, 3412, 3000, 250)


def test_the_shape_of_both_adapters_prompt_response():
    claude = {'stopReason': 'end_turn', 'usage': {'inputTokens': 5, 'cachedReadTokens': 100, 'cachedWriteTokens': 20, 'outputTokens': 7, 'totalTokens': 132},
              '_meta': {'quota': {'model_usage': [{'model': 'claude-haiku-5', 'token_count': {'outputTokens': 1}},
                                                  {'model': 'claude-opus-5-5', 'token_count': {'outputTokens': 6}}]}}}
    assert aiusage.acp(claude) == {'model': 'claude-opus-5-5', 'in': 125, 'cached': 100, 'write': 20, 'out': 7}       # the model that did the most
    assert aiusage.acp({'stopReason': 'end_turn', 'usage': None, '_meta': {'quota': {'token_count': None, 'model_usage': []}}}) == {}
    assert aiusage.acp({'stopReason': 'end_turn'}) == {}


@pytest.mark.parametrize('missing', [0, 1])
@pytest.mark.parametrize('recovered, complete', [
    ({}, False),
    ({'in': 5, 'cached': 1, 'out': 2}, False),
    ({'in': 32, 'cached': 2, 'out': 3}, False),
    ({'in': 32, 'cached': 2, 'out': 9}, True),
])
def test_partial_continuation_uses_the_whole_interval_once(missing, recovered, complete):
    replies = [{'stopReason': 'cancelled'}, {'stopReason': 'end_turn'}]
    replies[1 - missing]['usage'] = {'inputTokens': 12, 'outputTokens': 4}
    turn = aiusage.acp_response(aiusage.acp_response({}, replies[0]), replies[1])
    with mock.patch.object(sessionrecord, 'cli_usage', return_value=recovered) as read:
        assert aiusage.acp_turn('claude', turn, 'fake', 'start') == (recovered if complete else {'in': 12, 'cached': 0, 'out': 4})
        read.assert_called_once_with('claude', 'fake', 'start')


def test_a_turn_with_no_count_is_read_from_the_cli_s_own_log_from_the_turn_s_start(tmp_path):
    s = MemoryStore(); tid = _task(s)
    log = tmp_path / '.claude' / 'projects' / 'venue'; log.mkdir(parents=True)
    utc = lambda d: (datetime.now(timezone.utc) + d).isoformat().replace('+00:00', 'Z')
    line = lambda mid, at, n: json.dumps({'type': 'assistant', 'timestamp': at, 'message': {'id': mid, 'model': 'claude-sonnet-5-5',
                                          'usage': {'input_tokens': n, 'cache_read_input_tokens': 50, 'output_tokens': 9}}})
    def prompt_and_log(real):
        def go(self, text, *a, **kw):
            out = real(self, text, *a, **kw)
            # the CLI writes this turn's line as it answers; the line before it is an earlier turn of the same conversation
            (log / 'sess_fake_1.jsonl').write_text(line('old', utc(timedelta(hours=-1)), 999) + '\n' + line('new', utc(timedelta(seconds=1)), 11) + '\n',
                                                   encoding='utf-8')
            return out
        return go
    prof = {'cmd': 'claude', 'args': [], 'acp': FAKE[1:], 'acp_ok': True, 'cwd': HERE}
    with mock.patch.object(sessionrecord, '_home', lambda: tmp_path), mock.patch.object(acp.ACPClient, 'prompt', prompt_and_log(acp.ACPClient.prompt)):
        out, row = _metered_turn(s, tid, prof)
    assert (row['TokensIn'], row['Cached'], row['TokensOut']) == (61, 50, 9)                              # only this turn's line


def test_a_coding_turn_over_acp_adds_onto_its_session_s_row(tmp_path, monkeypatch):
    from taskuary import acpcoding
    s = MemoryStore(); tid = s.create_task({'Title': 'Comment the ledger totals', 'Kind': 'coding', 'Status': 'in_progress'}, 'owner')
    t = acpcoding.ACPCoding.__new__(acpcoding.ACPCoding)
    t.store, t.task_id, t.sid, t.cli, t.started = s, tid, 'pane1', 'claude', datetime.now().isoformat(sep=' ', timespec='seconds')
    t.client = mock.Mock(session_id='sess_fake_1', last_turn={'usage': {'inputTokens': 10, 'cachedReadTokens': 0, 'cachedWriteTokens': 0, 'outputTokens': 4},
                                                              '_meta': {'quota': {'model_usage': [{'model': 'claude-opus-5-5'}]}}})
    rid = brainroute.log(s, brainroute.choose(s, 'coding', task=tid), tid)        # the route the router logged as the pane opened
    t._used(t.started, 1200); t._used(t.started, 800)
    row = s.brain_routes(tid, limit=1)[0]
    assert (row['Id'], row['Sid'], row['Ran'], row['TokensIn'], row['TokensOut'], row['Calls'], row['Ms']) == (rid, 'pane1', 'claude-opus-5-5', 20, 8, 2, 2000)


# ── our model id, the agent's spelling ─────────────────────────────────────────────────────────────────────────────────────
CLAUDE = ['default', 'opus', 'opus[1m]', 'sonnet', 'sonnet[1m]', 'haiku']


@pytest.mark.parametrize('want,offered,to', [
    ('claude-opus-5-5', CLAUDE, ''), ('claude-sonnet-5-5', CLAUDE, ''), ('claude-haiku-5', CLAUDE, ''), ('opus', CLAUDE, 'opus'),
    ('claude-opus-5-5', ['claude-opus-5-5-20261001', 'claude-sonnet-5-5-20261001'], ''),
    ('claude-opus-5-5', ['claude-opus-5-5[1m]', 'claude-opus-5-5'], 'claude-opus-5-5'),
    ('gpt-5.5-codex', ['gpt-5.5', 'gpt-5.5-codex', 'gpt-5.4-codex'], 'gpt-5.5-codex'), ('GPT-5.5', ['gpt-5.5', 'gpt-5.5-codex'], 'gpt-5.5'),
    ('gpt-5.5-codex', ['gpt-5.5', 'gpt-5.4'], ''), ('gpt-9', ['opus', 'sonnet'], ''), ('claude-opus-5-5', ['sonnet', 'haiku'], '')])
def test_our_model_id_is_matched_to_what_the_agent_offers(want, offered, to):
    assert agents.offered_model(want, offered) == to


def test_effort_goes_to_the_nearest_offered():
    assert [agents.offered_effort(w, ['low', 'medium', 'high']) for w in ('max', 'xhigh', 'minimal', 'medium', 'odd')] == ['high', 'high', 'low', 'medium', '']


@pytest.mark.parametrize('pick,models,said', [('claude-opus-5-5@max', 'default,claude-opus-5-5,sonnet,haiku', 'model=claude-opus-5-5 effort=high'),
                                              ('haiku', 'default,opus,sonnet,haiku', 'model=haiku'),
                                              ('gpt-5.5-codex@low', 'gpt-5.5,gpt-5.5-codex', 'model=gpt-5.5-codex effort=low')])
def test_a_matched_model_is_set_quietly_and_nothing_reaches_the_chat(monkeypatch, pick, models, said):
    monkeypatch.setenv('FAKE_ACP_MODELS', models)
    ev, c = [], acp.ACPClient(FAKE[0], FAKE[1:], timeout=30)
    try:
        c.connect(); c.new_session(HERE)
        agents._acp_gears(c, {'model': pick}, 'claude', lambda k, n, d=None: ev.append((k, n, d)))
        _stop, out = c.prompt('go')
    finally: c.close()
    assert said in out and not ev


def test_a_model_this_sign_in_cannot_run_is_said_in_plain_words(monkeypatch):
    monkeypatch.setenv('FAKE_ACP_MODELS', 'sonnet,haiku')
    ev, c = [], acp.ACPClient(FAKE[0], FAKE[1:], timeout=30)
    try:
        c.connect(); c.new_session(HERE)
        with pytest.raises(acp.ACPAgentError, match='Cannot select'):
            agents._acp_gears(c, {'model': 'claude-opus-5-5'}, 'C:/tools/claude.exe', lambda k, n, d=None: ev.append((k, n, d)))
    finally: c.close()
    assert 'Available models: sonnet, haiku' in ev[0][2]


def test_a_versioned_model_runs_on_the_row_the_adapter_says_runs_it_never_a_sibling(monkeypatch):
    """The live shape: claude-fable-5-2 was asked, and claude-fable-5 - the sibling whose name it begins - ran, 40 times in a week, at its
    price. The adapter knows which of its rows runs an id it does not list; that row is set, and an id it cannot run is said, nothing run."""
    monkeypatch.setenv('FAKE_ACP_MODELS', 'default,claude-fable-5,sonnet')
    monkeypatch.setenv('FAKE_ACP_RESOLVES', 'claude-fable-5-2:default')
    c = acp.ACPClient(FAKE[0], FAKE[1:], timeout=30)
    try:
        c.connect(); c.new_session(HERE)
        agents._acp_gears(c, {'model': 'claude-fable-5-2'}, 'claude', mock.Mock())
        assert c.option('model')['currentValue'] == 'default'
    finally: c.close()
    monkeypatch.setenv('FAKE_ACP_MODELS', 'claude-fable-5,sonnet'); monkeypatch.delenv('FAKE_ACP_RESOLVES')
    c = acp.ACPClient(FAKE[0], FAKE[1:], timeout=30)
    try:
        c.connect()
        c.new_session(HERE)
        with pytest.raises(acp.ACPAgentError, match='Cannot select claude-fable-5-2'):
            agents._acp_gears(c, {'model': 'claude-fable-5-2'}, 'claude', mock.Mock())
        assert c.option('model')['currentValue'] != 'claude-fable-5'
        agents._acp_gears(c, {'model': 'claude-fable-5'}, 'claude', mock.Mock())
        c.option('model')['currentValue'] = 'sonnet'
        with mock.patch.object(c, 'request') as request:
            with pytest.raises(acp.ACPAgentError, match='Prompt withheld'):
                c.prompt('go')
            request.assert_not_called()
    finally: c.close()


def test_acp_retention_only_enriches_matching_usage(tmp_path, monkeypatch):
    monkeypatch.setenv('TASKUARY_AGENT_HOME', str(tmp_path))
    root = tmp_path / 'claude/projects/test'
    root.mkdir(parents=True)
    usage = dict(input_tokens=3, cache_read_input_tokens=100, cache_creation_input_tokens=7,
                 output_tokens=2, cache_creation={'ephemeral_1h_input_tokens': 6})
    msg = dict(type='assistant', timestamp='2026-12-20 12:00:10', message=dict(id='m', usage=usage))
    (root / 'pricing-test.jsonl').write_text(json.dumps(msg))
    turn = dict(usage=dict(inputTokens=3, cachedReadTokens=100, cachedWriteTokens=7, outputTokens=2))
    read = lambda: aiusage.acp_turn('claude', turn, 'pricing-test', '2026-12-20 12:00:00')
    assert read() == {'in': 110, 'cached': 100, 'write': 7, 'write1h': 6, 'out': 2}
    turn['usage']['outputTokens'] = 3
    assert 'write1h' not in read()


def test_claude_quota_label_yields_only_to_matching_single_model_log(tmp_path, monkeypatch):
    monkeypatch.setenv('TASKUARY_AGENT_HOME', str(tmp_path))
    root = tmp_path / 'claude/projects/test'
    root.mkdir(parents=True)
    log = root / 'dual.jsonl'
    fable, opus = 'claude-fable-5-2', 'claude-opus-5-5'
    usage = dict(input_tokens=10, cache_read_input_tokens=202878, cache_creation_input_tokens=61532, output_tokens=8218)
    msg = dict(type='assistant', timestamp='2026-12-21 13:25:13', message=dict(id='m', model=fable, usage=usage))
    log.write_text(json.dumps(msg))
    turn = dict(usage=dict(inputTokens=10, cachedReadTokens=202878, cachedWriteTokens=61532, outputTokens=8218),
                _meta=dict(quota=dict(model_usage=[dict(model=opus)])))
    def read(): return aiusage.acp_turn('claude', turn, 'dual', '2026-12-21 13:24:55')
    assert read() == dict(model=fable, cached=202878, write=61532, out=8218, **{'in': 264420})
    turn['usage']['outputTokens'] += 1
    assert read()['model'] == opus
    other = dict(msg, message=dict(id='n', model=opus, usage=dict(output_tokens=1)))
    log.write_text(json.dumps(msg) + '\n' + json.dumps(other))
    assert read()['model'] == opus
