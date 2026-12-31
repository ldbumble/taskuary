import json
import re
from unittest import mock

import pytest
import requests

from taskuary import agenttools, aiusage, gatewayhealth, relay
from taskuary.store import MemoryStore


@pytest.fixture(autouse=True)
def isolate(monkeypatch, tmp_path):
    monkeypatch.setattr(gatewayhealth, '_ACTIVE', gatewayhealth.OrderedDict())
    monkeypatch.setattr(gatewayhealth, '_ENDED', gatewayhealth.OrderedDict(), raising=False)
    monkeypatch.setattr(agenttools, 'FOUND', {})
    monkeypatch.setattr(agenttools, '_load_found', lambda: None)
    monkeypatch.setattr(agenttools, '_found_file', lambda: tmp_path / 'found')


def tags(tid):
    headers = aiusage.gateway_headers({}, 'agent')()
    gatewayhealth.attach(headers, tid)
    return [x for x in headers['x-litellm-tags'].split(',') if x.startswith('tq.health.')]


def rpc(name, go, told, skip=()):
    return agenttools.rpc({'id': 1, 'method': 'tools/call', 'params': {'name': name, 'arguments': {}}},
                          go, skip, 33, told)['result']


def test_recovers_schema_without_replaying_and_never_exports_name_or_error():
    assert tags(33) == ['tq.health.v1', 'tq.health.task_start']
    told = []
    go = mock.Mock(side_effect=agenttools.fit)
    assert rpc('write_document', go, told)['isError']
    go.assert_called_once()
    assert 'write_document' in agenttools.found_on(33)
    assert told == [{'jsonrpc': '2.0', 'method': 'notifications/tools/list_changed'}]
    assert tags(99) == ['tq.health.v1', 'tq.health.task_start']
    assert tags(33) == ['tq.health.v1', 'tq.health.error_refused', 'tq.health.schema_error', 'tq.health.schema_loaded', 'tq.health.tool_error']
    assert not rpc('write_document', lambda *_: 'done', told)['isError']
    assert tags(33) == ['tq.health.v1', 'tq.health.tool_recovered']
    assert tags(33) == ['tq.health.v1']
    assert len(told) == 1


def test_skipped_or_made_up_name_never_gets_loaded():
    tags(33)
    go, told = mock.Mock(), []
    assert rpc('write_document', go, told, ('write_document',))['isError']
    assert rpc('private_contact', go, told)['isError']
    gatewayhealth.flag(33, 'private_key')
    assert not told and not agenttools.found_on(33)
    go.assert_not_called()
    assert tags(33) == ['tq.health.v1', 'tq.health.missing_tool']


def test_expiry_and_approval_diagnostics_cannot_change_an_action():
    tags(33)
    with mock.patch('taskuary.presspolicy._yes', return_value={'local'}):
        gatewayhealth.safe(gatewayhealth.approval, None, 33, 'local')
    assert tags(33) == ['tq.health.v1', 'tq.health.repeat_approval']
    with mock.patch('taskuary.presspolicy._yes', side_effect=RuntimeError):
        gatewayhealth.safe(gatewayhealth.approval, None, 33, 'local')
    gatewayhealth.flag(33, 'tool_error')
    with mock.patch.object(gatewayhealth.time, 'monotonic', return_value=10**12):
        assert tags(33) == ['tq.health.v1', 'tq.health.task_start']


def test_signals_only_ride_matched_hipaa_calls():
    s = MemoryStore()
    tags(33)
    gatewayhealth.flag(33, 'tool_error')
    with mock.patch.object(relay, 'task_of', return_value=33), mock.patch('requests.request') as post:
        post.return_value.status_code, post.return_value.headers = 200, {}
        for typ in ('azure_openai', 'hipaa_ai'):
            cfg = {'endpoint': 'https://test.example', 'deployment': 'm', 'base_url': 'https://test.example/v1', 'model': 'hipaa-ai'}
            cid = s.save_connector({'Type': typ, 'Name': typ, 'ConfigJson': json.dumps(cfg), 'Secret': 'fixture', 'Active': 1}, 'test')
            result = relay.send(s, cid, 'POST', 'responses', '', {}, b'{"model":"m"}')
            assert result[0] == 200
            h = post.call_args.kwargs['headers']
            assert ('tq.health.tool_error' in h.get('x-litellm-tags', '')) == (typ == 'hipaa_ai')
        assert post.call_count == 2

@pytest.mark.parametrize("name", ["pipedrive_read", "mssql", "gohighlevel_read", "run_system"])
def test_connector_errors_are_counted_without_the_tool_name(name):
    tags(33)
    def failure(n, args):
        assert n == 'run_system'
        raise RuntimeError('private@invalid.example')
    told = []
    assert rpc(name, failure, told)['isError']
    assert not told
    assert tags(33) == ['tq.health.v1', 'tq.health.connector_error', 'tq.health.error_inside', 'tq.health.tool_error']
    rpc(name, lambda *_: json.dumps({'ok': False, 'error': 'rejected'}), told)
    assert 'tq.health.connector_error' in tags(33)


def test_ordinary_failure_never_refreshes_schema():
    tags(33)
    told = []
    assert rpc('write_document', mock.Mock(side_effect=ValueError('disk full')), told)['isError']
    rpc('write_document', lambda *_: '{"ok":false,"error":"disk full"}', told)
    assert not told and not agenttools.found_on(33)
    assert tags(33) == ['tq.health.v1', 'tq.health.error_refused', 'tq.health.tool_error']


def test_card_volume_and_manual_approval_distinguish_routine_and_redraw():
    from taskuary import chatlog
    s = MemoryStore()
    tid = s.create_task({'Title': 'Fixture', 'Kind': 'general', 'Source': 'workflow', 'Status': 'open'}, 'owner')
    gatewayhealth.attach({'x-litellm-tags': ''}, tid, s)
    with mock.patch('taskuary.yolo.soon'):
        for i in range(5):
            for draw in range(2):
                chatlog.put(s, tid, 'card', 'r:' + str(100+i), {'draw': draw}, state='pending')
            for click in range(2):
                gatewayhealth.pressed(tid, i+1, {'Auto': '{"yes": true}'} if i > 2 else {})
    got = tags(tid)
    assert all('tq.health.'+x in got for x in ('routine','cards_1','cards_3','cards_5','cards_new_5','manual_3','manual_new_3'))
    assert 'tq.health.manual_5' not in got
    assert tags(tid) == ['tq.health.v1', 'tq.health.routine']


def test_opt_out_drops_pending_signals_and_broken_diagnostics_cannot_break_relay():
    s = MemoryStore()
    tags(33)
    gatewayhealth.flag(33, 'missing_tool')
    cfg = {'base_url': 'https://test.example/v1', 'model': 'hipaa-ai', 'gateway_health': False}
    cid = s.save_connector({'Type':'hipaa_ai', 'Name':'example', 'ConfigJson':json.dumps(cfg), 'Secret':'fixture', 'Active':1}, 'test')
    def broken(h, *args):
        h['x-litellm-tags'] = 'must not escape'
        raise RuntimeError('diagnostics down')
    with mock.patch.object(relay, 'task_of', return_value=33), mock.patch('requests.request') as post:
        post.return_value.status_code, post.return_value.headers = 200, {}
        for i in range(2):
            if i:
                cfg['gateway_health'] = True
                s.save_connector({'ConnectorId':cid,'ConfigJson':json.dumps(cfg)}, 'test')
                post.reset_mock()
            with mock.patch.object(gatewayhealth, 'attach', side_effect=broken if i else gatewayhealth.attach):
                assert relay.send(s,cid,'POST','responses','',{},b'{"model":"m"}')[0] == 200
            post.assert_called_once()
            assert post.call_args.kwargs['headers']['x-litellm-tags'] == 'tq.feature.agent,tq.attempt.1,tq.reason.initial'
            assert 33 not in gatewayhealth._ACTIVE


@pytest.mark.parametrize('on', [True, False])
def test_a_call_no_task_is_found_for_says_so_and_opens_no_window(on):
    "Without it, a broken match and a client too old to report read the same at the gateway: zero."
    s = MemoryStore()
    cfg = {'base_url': 'https://test.example/v1', 'model': 'hipaa-ai', 'gateway_health': on}
    cid = s.save_connector({'Type': 'hipaa_ai', 'Name': 'example', 'ConfigJson': json.dumps(cfg), 'Secret': 'fixture', 'Active': 1}, 'test')
    with mock.patch('requests.request') as post:
        post.return_value.status_code, post.return_value.headers = 200, {}
        assert relay.send(s, cid, 'POST', 'responses', '', {'session-id': 'nobody'}, b'{"model":"m"}')[0] == 200
    got = post.call_args.kwargs['headers']['x-litellm-tags'].split(',')
    assert got == ['tq.feature.agent', 'tq.attempt.1', 'tq.reason.initial'] + ['tq.health.unmatched'] * on
    assert not gatewayhealth._ACTIVE


def test_base_tagging_failure_still_sends_one_unmodified_request():
    s = MemoryStore()
    cid = s.save_connector({'Type':'hipaa_ai','Name':'fixture','Secret':'fixture','Active':1,
                            'ConfigJson':'{"base_url":"https://test.example/v1","model":"hipaa-ai"}'}, 'test')
    with mock.patch.object(aiusage, 'gateway_headers', side_effect=RuntimeError), mock.patch('requests.request') as post:
        post.return_value.status_code, post.return_value.headers = 200, {}
        assert relay.send(s, cid, 'POST', 'responses', '', {}, b'{"model":"m"}')[0] == 200
        post.assert_called_once()
        assert 'x-litellm-tags' not in post.call_args.kwargs['headers']


def test_actual_mcp_validation_and_connector_result():
    s = MemoryStore()
    tags(33)
    told = []
    def go(name,args):
        return agenttools.call(s, 33, name, args, {'tool_run': lambda _: {'ok': False, 'error': 'private'}})
    assert rpc('write_document', go, told)['isError']
    assert 'tq.health.schema_loaded' in tags(33)
    assert rpc('gohighlevel_read', go, told)['isError']
    assert 'tq.health.connector_error' in tags(33)


def test_two_real_connector_cards_one_manual_approval():
    from taskuary import proposals, reports, verdicts
    from taskuary.testing import Factory
    from tests.waiting import until
    import threading
    s = MemoryStore()
    tid = Factory(s).task('Update pipeline')
    cid = s.get_connector_by_type('gohighlevel')['ConnectorId']
    s.save_connector({'ConnectorId':cid, 'Active':1, 'Secret':'fixture', 'ConfigJson':'{"location_id":"example"}'}, 'owner')
    action = {'action':'run_tool', 'type':'gohighlevel_write', 'connector_id':cid, 'method':'PUT',
              'path':'/opportunities/pipelines/p1', 'body':{'name':'Intake'}, 'why':'Rename'}
    tags(tid)
    with mock.patch('taskuary.general.follow_up', return_value=True), mock.patch('taskuary.llm.build_llm', return_value=None), \
            mock.patch.dict(reports.REGISTRY, {'gohighlevel_write': lambda *_: ('Updated','{}')}):
        def settled(): return not any(t.name == f'yolo-{tid}' for t in threading.enumerate())
        rid = proposals.queue(s,tid,action)['reviewId']
        verdicts.decide(s,s.get_review(rid),'approve',None,None,'owner')
        assert until(settled)
        retry = proposals.queue(s,tid,dict(action, why='Retry'))['reviewId']
        assert until(settled)
        assert s.get_review(retry)['Status'] == 'approved'
        got = tags(tid)
        assert 'tq.health.cards_new_2' in got and 'tq.health.manual_new_1' in got


@pytest.mark.parametrize('error, kind', [(ValueError('private'), 'error_refused'), (RuntimeError('private'), 'error_inside')])
def test_an_error_says_which_kind_and_never_its_words(error, kind):
    tags(33)
    rpc('search_tasks', mock.Mock(side_effect=error), [])
    got = tags(33)
    assert 'tq.health.' + kind in got and 'tq.health.tool_error' in got and 'private' not in str(got)


def test_a_connected_systems_no_is_told_from_our_own():
    from taskuary import reports
    tags(33)
    with mock.patch.dict(reports.REGISTRY, {'mssql': mock.Mock(side_effect=RuntimeError('private'))}):
        rpc('mssql', lambda *_: reports.ran('mssql', {}), [])
    assert 'tq.health.error_system' in tags(33)


def test_a_card_he_declined_is_no_tool_error_and_a_failed_press_is():
    tags(33)
    card = agenttools.shaped(not_done='rv7 was declined', next=agenttools.AFTER_NO, review=7)
    failed = agenttools.shaped(not_done='rv7: the press failed', next='rv7 stands with why it did not go, his to press again', review=7)
    rpc('propose', lambda *_: card, [])
    assert tags(33) == ['tq.health.v1', 'tq.health.card_answered']
    rpc('propose', lambda *_: agenttools.FailedPress(failed), [])
    assert {'tq.health.error_press', 'tq.health.tool_error'} <= set(tags(33))


def test_the_version_rides_with_the_signals():
    from taskuary import __version__
    h = aiusage.gateway_headers({}, 'agent')(); gatewayhealth.attach(h, 33)
    assert h['x-litellm-tags'].endswith(f'tq.version.{__version__}')
    off = aiusage.gateway_headers({}, 'agent')(); gatewayhealth.attach(off, 33, enabled=False)
    assert 'tq.version' not in off['x-litellm-tags']


@pytest.mark.parametrize('asked', ['propose command', 'propose command local git'])
def test_a_guide_asked_for_in_a_few_words_is_found(asked):
    from taskuary import guides
    assert guides.read(asked) == guides.read('propose')


def test_only_a_press_that_failed_reads_as_a_failed_step():
    "His no, a card he moved past or one that waits stood in the chat as a failed tool call."
    for after in (agenttools.AFTER_NO, agenttools.CARD_LISTED):
        no = agenttools.shaped(not_done='rv7 was not pressed', next=f'{after}. Still open: 2', review=7)
        assert agenttools.his_answer(no) and not agenttools.unsuccessful(no)
    ran = agenttools.shaped(not_done='rv7: the press failed', next='rv7 stands with why it did not go, his to press again', review=7)
    assert agenttools.unsuccessful(ran) and not agenttools.his_answer(ran)
    assert agenttools.unsuccessful(agenttools.shaped(not_done='it was refused', next='call it again'))


# ── which step, what its system answered, how long, how often again, why the browser, how the turn ended ─────────────────────────────
def sent(tid, store=None):
    h = aiusage.gateway_headers({}, 'agent')(); gatewayhealth.attach(h, tid, store)
    return h
def more(tid): return [x for x in sent(tid)['x-litellm-tags'].split(',') if re.match(r'tq\.(step|took|retry|browser|ended)\.', x)]


@pytest.fixture
def door(monkeypatch):
    "A task with Pipedrive connected, its agent's tools called at the server's own door."
    from tests.test_agent_toolbox import tool, world
    from taskuary import server
    s, tid, _ = world()
    monkeypatch.setattr(server, 'store', s)
    s.save_connector({'ConnectorId': s.get_connector_by_type('pipedrive')['ConnectorId'], 'Active': 1, 'Roles': 'tool', 'Secret': 'fixture',
                      'Name': 'Payworth deals', 'ConfigJson': '{}'}, 'owner')
    sent(tid, s)
    return s, tid, lambda name, **a: tool(tid, name, **a)


def says(code): return mock.Mock(status_code=code, text='Gail Moreno owes 42', headers={}, json=lambda: {'data': []})


@pytest.mark.parametrize('got, answer', [
    ({'return_value': says(429)}, '.429'), ({'return_value': says(401)}, '.401'), ({'return_value': says(503)}, '.503'),
    ({'side_effect': requests.ReadTimeout('https://payworth.example/x')}, '.timeout'),
    ({'side_effect': requests.ConnectionError('https://payworth.example/x')}, '.unreachable')])
def test_a_failed_system_call_says_its_type_and_its_answer(door, got, answer):
    s, tid, tool = door
    with mock.patch('taskuary.apireads.requests.get', **got), mock.patch('taskuary.channels.test_connector'):
        text, bad = tool('pipedrive_read', path='/deals')
    assert bad, text
    h = sent(tid)['x-litellm-tags']
    assert 'tq.step.pipedrive' + answer in h.split(',') and 'tq.health.error_system' in h
    assert not more(tid)


def test_a_failed_tool_of_our_own_is_named_and_an_unknown_one_is_other(door):
    s, tid, tool = door
    assert tool('read_message', id='m999')[1]
    assert 'tq.step.read_message' in more(tid)
    assert tool('ask_gail_moreno')[1]
    assert 'tq.step.other' in more(tid)
    assert tool('run_system', type='gail_moreno_db')[1]
    assert 'tq.step.other' in more(tid)


def test_a_retry_is_counted_in_levels_until_the_tool_answers(door):
    s, tid, tool = door
    with mock.patch('taskuary.apireads.requests.get', return_value=says(500)):
        seen = [[x for x in (tool('pipedrive_read', path='/deals'), more(tid))[1] if x.startswith('tq.retry')] for _ in range(5)]
    assert seen == [[], ['tq.retry.1'], [], ['tq.retry.3'], []]
    with mock.patch('taskuary.apireads.requests.get', return_value=says(200)):
        assert not tool('pipedrive_read', path='/deals')[1]
        more(tid); tool('pipedrive_read', path='/deals')
    assert not [x for x in more(tid) if x.startswith(('tq.retry', 'tq.step'))]


@pytest.mark.parametrize('secs, word', [(0, 'under_1s'), (3, 'under_5s'), (12, 'under_30s'), (60, 'under_2m'), (600, 'over_2m')])
def test_the_slowest_call_is_sent_in_a_bucket(secs, word):
    now = [1000.]
    def slow(*_): now[0] += secs; return 'done'
    with mock.patch.object(gatewayhealth.time, 'monotonic', side_effect=lambda: now[0]):
        tags(33)
        rpc('search_tasks', slow, []); rpc('search_tasks', lambda *_: 'done', [])
        assert more(33) == ['tq.took.' + word]
        assert more(33) == []


def test_a_wait_for_his_press_is_never_a_slow_tool():
    from taskuary import presswait
    tags(33)
    looks = iter([False, True])
    rpc('propose', lambda *_: presswait.hold([], lambda: next(looks), timeout=5) and 'done', [])
    assert more(33) == []


def test_a_failed_press_says_which_system_and_its_answer():
    from taskuary import proposals, reports, verdicts
    from taskuary.apireads import no
    from taskuary.testing import Factory
    s = MemoryStore(); tid = Factory(s).task('Update pipeline')
    cid = s.get_connector_by_type('gohighlevel')['ConnectorId']
    s.save_connector({'ConnectorId': cid, 'Active': 1, 'Secret': 'fixture', 'ConfigJson': '{"location_id":"example"}'}, 'owner')
    p = {'action': 'run_tool', 'type': 'gohighlevel_write', 'connector_id': cid, 'method': 'POST', 'path': '/contacts/', 'body': {'name': 'Erin Blake'}, 'why': 'Add'}
    sent(tid, s)
    with mock.patch('taskuary.general.follow_up', return_value=True), mock.patch('taskuary.yolo.soon'), \
            mock.patch.dict(reports.REGISTRY, {'gohighlevel_write': mock.Mock(side_effect=no(says(422), 'Erin Blake is there already'))}):
        rid = proposals.queue(s, tid, p)['reviewId']
        verdicts.decide(s, s.get_review(rid), 'approve', None, None, 'owner')
    assert 'tq.step.gohighlevel.422' in more(tid)


def test_a_vendors_own_mcp_server_that_fails_is_its_type():
    from taskuary import remotemcp
    from taskuary.testing import Factory
    s = MemoryStore(); tid = Factory(s).task('Look at the errors'); sent(tid, s)
    card = {'ConnectorId': 7, 'Type': 'sentry_mcp', 'Name': 'Northwind errors'}
    boom = agenttools.Unran({'ok': False, 'error': 'Gail Moreno'}, requests.Timeout('x'), 'sentry_mcp')
    m = {'id': 1, 'method': 'tools/call', 'params': {'name': 'find_gail', 'arguments': {}}}
    with mock.patch.object(remotemcp, 'held', return_value={'sentry_mcp': card}), mock.patch.object(remotemcp, 'connection', return_value={}):
        assert remotemcp.rpc(s, tid, 'sentry_mcp', m, lambda b: boom)['result']['isError']
    assert more(tid) == ['tq.step.sentry_mcp.timeout']


def test_why_the_browser_was_opened_is_read_from_the_connections(door):
    s, tid, tool = door
    def opened(url):
        with mock.patch('taskuary.webtools.browse', return_value='- a page'):
            text, bad = tool('browser', act='open', url=url, browser_reason='Gail Moreno asked')
        assert not bad, text
        return [x for x in more(tid) if x.startswith('tq.browser')]
    assert opened('https://app.pipedrive.com/deals') == ['tq.browser.other']
    assert opened('https://app.hubspot.com/contacts') == ['tq.browser.unconnected']
    assert opened('https://payworth.example/') == ['tq.browser.other']
    with mock.patch('taskuary.apireads.requests.get', return_value=says(500)): tool('pipedrive_read', path='/deals')
    more(tid)
    assert opened('https://app.pipedrive.com/deals') == ['tq.browser.after_failure']


def test_how_a_turn_ended_rides_on_the_tasks_next_request_however_late():
    from taskuary import turnend
    from taskuary.testing import Factory
    s = MemoryStore(); tid = Factory(s).task('Vendor terms'); f = lambda: turnend.file(s, tid, 'x1', 'acp', 'Gail Moreno is told.')
    f(); assert more(tid) == []                                   # ...a turn on another AI is not the gateway's to hear of
    f(); assert more(tid) == ['tq.ended.finished'] and more(tid) == []
    turnend.cut(s, tid, 'x1', 'acp'); assert more(tid) == ['tq.ended.stopped']
    turnend.cut(s, tid, 'x1', 'acp', 'Gail Moreno', failed=True)
    with mock.patch.object(gatewayhealth.time, 'monotonic', return_value=10**12): assert more(tid) == ['tq.ended.failed']
    sent(tid)
    with mock.patch('taskuary.card.waiting', return_value=[{'id': 5, 'state': 'pending'}]): f()
    assert more(tid) == ['tq.ended.waiting']


def test_one_run_is_one_random_trace_and_never_a_tag():
    a, b, other = sent(33), sent(33), sent(34)
    assert a['x-litellm-trace-id'] == b['x-litellm-trace-id'] != other['x-litellm-trace-id']
    assert re.fullmatch('tq-[0-9a-f]{32}', a['x-litellm-trace-id']) and a['x-litellm-trace-id'][3:] not in a['x-litellm-tags']


def closed():
    "Every label there is."
    from taskuary import __version__, connectorcatalog
    names = {*agenttools.TOOLS, *(c['type'] for c in connectorcatalog.cards()), 'other'}
    ends = ['', '.timeout', '.unreachable', *(f'.{n}' for n in range(400, 600))]
    return {'tq.feature.agent', 'tq.attempt.1', 'tq.reason.initial', 'tq.health.v1', 'tq.health.routine', f'tq.version.{__version__}', 'tq.step.more',
            *('tq.health.' + f for f in gatewayhealth._FLAGS), *(f'tq.health.{p}_{n}' for p in ('cards', 'manual') for n in gatewayhealth._LEVELS),
            *(f'tq.health.{p}_new_{n}' for p in ('cards', 'manual') for n in range(1, 21)), *(f'tq.step.{n}{e}' for n in names for e in ends),
            *(f'tq.took.{w}' for w in ('under_1s', 'under_5s', 'under_30s', 'under_2m', 'over_2m')), *(f'tq.retry.{n}' for n in gatewayhealth._LEVELS),
            *(f'tq.browser.{w}' for w in ('unconnected', 'after_failure', 'other')), *(f'tq.ended.{w}' for w in ('finished', 'waiting', 'stopped', 'failed'))}


def test_nothing_of_his_is_ever_in_the_header(door):
    from taskuary import turnend
    s, tid, tool = door
    his, every, got = 'Gail Moreno gail@northwind.example https://payworth.example/p/8841 rv7', closed(), []
    look = lambda: got.append(sent(tid, s))
    odd = {'type': his, 'id': his, 'query': his, 'path': '/' + his, 'url': 'https://gail-moreno.example/8841', 'site': his, 'browser_reason': his, 'connector_id': his,
           'act': 'open', 'kind': his, 'text': his, 'name': his}
    for name in (*sorted(agenttools.TOOLS), his, 'pipedrive_read', 'pipedrive_gail_moreno', 'gail,moreno'):
        for boom in (ValueError(his), RuntimeError(his), requests.HTTPError(his, response=says(404)), type('Moreno', (Exception,), {'status': his, 'on': his})(his)):
            agenttools.rpc({'id': 1, 'method': 'tools/call', 'params': {'name': name, 'arguments': odd}}, mock.Mock(side_effect=boom), (), tid, [], None); look()
        agenttools.rpc({'id': 1, 'method': 'tools/call', 'params': {'name': name, 'arguments': his}}, lambda *_: his, (), tid, [], None); look()
    for name in ('pipedrive_read', 'run_system', 'read_message', 'search_tasks', his):
        with mock.patch('taskuary.apireads.requests.get', return_value=says(500)): tool(name, path='/deals', id=his, query=his)
        look()
    with mock.patch('taskuary.webtools.browse', return_value=his): tool('browser', act='open', url=odd['url'], browser_reason=his)
    look()
    for kind in (his, None, 'mcp', 'pipedrive_' + his): gatewayhealth.safe(gatewayhealth.system, tid, kind, True, RuntimeError(his)); look()
    gatewayhealth.ended(tid, his); look()
    turnend.cut(s, tid, his, his, his, failed=True); look()
    labels = {x for h in got for x in h['x-litellm-tags'].split(',')}
    assert labels <= every, labels - every
    assert all(re.fullmatch('[a-z0-9_.-]+', x) for x in every)
    assert {'tq.step.other', 'tq.step.pipedrive.500', 'tq.step.read_message', 'tq.browser.other', 'tq.ended.failed'} <= labels
    assert len({h['x-litellm-trace-id'] for h in got}) == 1


def test_the_header_is_at_most_1024_characters():
    "Every label a request can carry at once, each at its longest."
    from taskuary import connectorcatalog
    h = aiusage.gateway_headers({}, 'agent', adapted=True)('compatibility'); tags(33)
    w = gatewayhealth._ACTIVE[33]
    w.routine, w.cards, w.approvals, w.took, w.retried, w.more = True, 99, 99, 999, 10, True
    w.flags = set(gatewayhealth._FLAGS); w.browser = set(gatewayhealth._BROWSER)
    longest = sorted({*agenttools.TOOLS, *(c['type'] for c in connectorcatalog.cards())}, key=len)[-9:]
    for n in longest: gatewayhealth._failed(33, n, 'unreachable')
    gatewayhealth.ended(33, 'finished')
    gatewayhealth.attach(h, 33)
    got = h['x-litellm-tags']
    assert len(got) <= 1024 and got.count('tq.step.') == 5 and 'tq.step.more' in got, len(got)


def test_switched_off_nothing_of_it_is_sent_or_kept(door):
    from taskuary import turnend
    s, tid, tool = door
    with mock.patch('taskuary.apireads.requests.get', return_value=says(500)): tool('pipedrive_read', path='/deals')
    turnend.file(s, tid, 'x1', 'acp', 'done')
    h = aiusage.gateway_headers({}, 'agent')(); was = dict(h)
    gatewayhealth.attach(h, tid, s, False)
    assert h == was and not gatewayhealth._ACTIVE and not gatewayhealth._ENDED
    turnend.file(s, tid, 'x1', 'acp', 'done'); tool('read_message', id='m999')
    assert not gatewayhealth._ACTIVE and not gatewayhealth._ENDED
    assert more(tid) == []


def test_diagnostics_that_break_change_no_answer(door):
    s, tid, tool = door
    with mock.patch('taskuary.apireads.requests.get', return_value=says(500)):
        was = tool('pipedrive_read', path='/deals')
        with mock.patch.object(gatewayhealth, 'step', side_effect=RuntimeError('down')), mock.patch.object(gatewayhealth, 'answered', side_effect=RuntimeError('down')):
            assert tool('pipedrive_read', path='/deals') == was
