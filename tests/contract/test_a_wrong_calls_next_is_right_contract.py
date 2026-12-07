"""A WRONG CALL'S NEXT IS A CALL THAT WORKS, AND A SYSTEM'S NO IS TOLD AS THE SYSTEM'S - LOCKED (the owner, 2026-12-06: "all flaws fix like this
and then lock"; 2026-12-07: "help the user complete their tasks and don't leave them hanging and say one thing but do another").

The walks, 2026-12-07, each refused call read back from the agent's own log:
- `run_system {"type": "postgresql", "connector_id": 45}` was answered "`query` was not given. Next: call run_system {"type": "postgresql",
  "connector_id": 45}" - the call it had just refused;
- a query the database itself rejected was answered "run_system failed inside Taskuary ... your call was not at fault ... do not call it
  again"; the agent made its query right and it ran - the answer had lied twice.
Pinned for every tool and every system type, through the real tools and route:
- drop each field a call needs, in turn: the step it is answered with is a call its tool takes, carrying that field and what the call had right;
- whatever a system's executor raises as it runs is told as what the system said (reports.Said), with the way on - never as Taskuary's own
  failure, never "do not call it again" - and a run that failed is answered not done, never "Done" around its error.
No browser, no model. The people and the company are invented.

THIS FILE IS THE OWNER'S: no agent edits it, or tests/contract/LOCK, without his written OK (tests/test_contract_lock.py holds its hash).
A test here that fails is a broken product, never a test to adjust.
"""
import json
from unittest import mock

import pytest
from fastapi.testclient import TestClient

from taskuary import agenttools, docsync, guard, reports, server
from taskuary.store import MemoryStore

c = TestClient(server.app)
OWNER = {'X-Taskuary-Token': 'pytest-owner-token'}
SAID = 'syntax error at or near "FORM"'
TYPES = sorted(t for t in reports.REGISTRY if t not in reports.PLANNED)
LIES = ('inside Taskuary', 'not at fault', 'do not call it again')


def _next_call(said: str) -> tuple:
    "(tool, arguments) of a refusal's step 'call <tool> {...}'."
    step = said.rsplit(agenttools.NEXT_STEP, 1)[1].strip()
    assert step.startswith('call '), said
    name, _, args = step[5:].partition(' ')
    return name, json.loads(args)


@pytest.mark.parametrize('name', sorted(agenttools.TOOLS))
def test_every_tools_call_with_a_needed_field_dropped_is_answered_with_a_call_it_takes(name):
    whole = agenttools.example(name)
    for f in agenttools.needs(name, whole):
        try: agenttools.fit(name, {k: v for k, v in whole.items() if k != f})
        except ValueError as e:
            tool, args = _next_call(str(e))
            assert tool == name and f in args, (f, str(e))
            agenttools.fit(tool, args)                             # ...the door's own check takes it


@pytest.mark.parametrize('t', TYPES)
def test_every_system_types_call_with_a_field_dropped_is_answered_with_a_call_carrying_it(t):
    fields = [f for f, _, _ in docsync.tool_fields(t)[1]]
    for f in [*fields, 'a_field_its_manual_never_named']:
        mine = {k: 'Northwind' for k in fields if k != f}
        tool, args = _next_call(agenttools.failed('run_system', KeyError(f), {'type': t, 'connector_id': 45, **mine}))
        assert tool == 'run_system' and (args['type'], args['connector_id']) == (t, 45) and f in args, (f, args)
        assert all(args[k] == v for k, v in mine.items()), 'what the call had right is kept'
        assert not (f in docsync._COUNTS and isinstance(args[f], str)), f'a placeholder where a number goes: {args}'
        agenttools.fit(tool, args)


class Driver(Exception): "A database driver's own error class - none of Python's."
UPSTREAM = [RuntimeError(SAID), ConnectionError(SAID), TimeoutError(SAID), OSError(SAID), Driver(SAID)]


def _connected(s, t: str) -> int:
    "The connection executor `t` runs on, switched on as an agent tool - 0 for one of Taskuary's own records, which no card holds."
    if t in reports.OWN_RECORDS: return 0
    kind = reports.card_of(t)
    conn = s.get_connector_by_type(kind) or {'ConnectorId': s.save_connector({'Type': kind, 'Name': kind, 'Active': 1}, 'owner')}
    s.save_connector({'ConnectorId': conn['ConnectorId'], 'Active': 1, 'Roles': 'tool', 'Scope': 'admin', 'Secret': 'stand-in'}, 'owner')
    return conn['ConnectorId']


@pytest.fixture(scope='module')
def s():
    store = MemoryStore()
    with mock.patch.object(server, 'store', store), mock.patch.object(reports, 'resolve_cfg', side_effect=lambda st, cfg: dict(cfg)): yield store


@pytest.mark.parametrize('t', TYPES)
def test_whatever_every_executor_raises_as_it_runs_is_told_as_what_its_system_said_with_the_way_on(s, t):
    cid, ran = _connected(s, t), []
    for e in UPSTREAM:
        def refuses(cfg, e=e): ran.append(1); raise e
        with mock.patch.dict(reports.REGISTRY, {t: refuses}):
            out = c.post('/api/tools/run', headers=OWNER, json={'type': t, **({'connector_id': cid} if cid else {}), 'query': 'SELECT 1 FORM visit'}).json()
        if not ran: pytest.skip(f'its door answered before its executor ran: {out}')
        assert out.get('ok') is False and SAID in out['error'], (type(e).__name__, out)
        assert not any(x in out['error'] for x in LIES), (type(e).__name__, out['error'])
        assert agenttools.NEXT_STEP in out['error'] and 'call it again made right' in out['error'], out['error']


def _mcp(tid, name, args):
    srv = server.cfg['server']
    r = c.post(f'/api/mcp?task={tid}', headers={'X-Taskuary-Token': srv['agent_token'], guard.TASK_HDR: guard.task_proof(srv, tid)},
               json={'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call', 'params': {'name': name, 'arguments': args}}).json()['result']
    return r['content'][0]['text'], r['isError']


def test_an_agents_read_its_database_refused_is_answered_not_done_in_the_databases_words(s):
    tid = s.create_task({'Title': 'Overdue invoices', 'Kind': 'general', 'Status': 'in_progress', 'OriginBase': 'owner'}, 'owner')
    cid = _connected(s, 'postgresql')
    def refuses(cfg): raise Driver(SAID)
    with mock.patch.dict(reports.REGISTRY, {'postgresql': refuses}):
        said, err = _mcp(tid, 'run_system', {'type': 'postgresql', 'connector_id': cid, 'query': 'SELECT 1 FORM invoice'})
    assert err and said.startswith(agenttools.NOT_DONE) and SAID in said and not any(x in said for x in LIES), said


def test_an_agents_read_with_no_query_is_answered_not_done_with_the_call_that_has_one(s):
    tid = s.create_task({'Title': 'Overdue invoices', 'Kind': 'general', 'Status': 'in_progress', 'OriginBase': 'owner'}, 'owner')
    cid = _connected(s, 'postgresql')
    def needs_query(cfg): return 'rows', cfg['query']
    with mock.patch.dict(reports.REGISTRY, {'postgresql': needs_query}):
        said, err = _mcp(tid, 'run_system', {'type': 'postgresql', 'connector_id': cid})
    tool, args = _next_call(said)
    assert err and said.startswith(agenttools.NOT_DONE) and '`query` was not given' in said, said
    assert tool == 'run_system' and args == {'type': 'postgresql', 'connector_id': cid, 'query': '<query>'}, args
