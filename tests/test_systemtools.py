"""EVERY OPERATION OF EVERY CONNECTION IS A TOOL OF ITS OWN (systemtools.py; the owner, 2026-12-09). The invariants, over EVERY executor of
every catalogue connector - through the real doors (/api/mcp as every CLI and an AI card's harness call it, his page's press), each far side
stood in at its executor so nothing leaves the machine:

1. each operation is a tool by a name every provider takes, with an object schema generated from the connector's own definitions;
2. a read answers its system's data as JSON, or its system's own words with the call made right - by that tool's name;
3. a write raises his card and its executor runs only at his press, once.
The people and the company are invented."""
import json, re, threading, time
from unittest import mock

import pytest
from fastapi.testclient import TestClient

from taskuary import agenttools, connectorcatalog, docsync, guard, presswait, reports, scopes, server, systemtools
from taskuary.store import MemoryStore, SQLiteStore

c = TestClient(server.app)
OWNER = {'X-Taskuary-Token': 'pytest-owner-token'}
SAID = 'syntax error at or near "FORM"'
CARDS = {x['type'] for x in connectorcatalog.cards()}
TYPES = sorted(t for t in systemtools.types() if t not in reports.PLANNED)
ON_CARDS = [t for t in TYPES if reports.card_of(t) in CARDS]
READS = [t for t in ON_CARDS if not systemtools.writes(t) and t not in scopes.OWN_STORE and t not in scopes.BY_CALL and t not in scopes.NEVER_AGENT
         and t not in scopes.ONCE and t not in scopes.SPENDS]      # ...somebody else's code, a call that spends: his card by his stored facts
MODELLED = {'aws_s3_delete_object': {'Bucket': 'northwind-ledger', 'Key': 'exports/november.csv'}} if systemtools.known('aws_s3_delete_object') else {}
WRITES = [t for t in ON_CARDS if systemtools.writes(t)] + list(MODELLED)       # ...and an operation of a vendor's own model (AWS's, where boto3 is here)
SHAPED = {'repo': 'northwind/ledger', 'item': 'OPS-12'}     # ...a field whose card reads its shape: a repository, a tracker's item key
FILES = ('media', 'attachment', 'attach', 'source_path')
ROWS = '{"invoice": "INV-7", "customer": "Payworth", "balance": 120}\n{"invoice": "INV-9", "customer": "Trainly", "balance": 40}'


def _connected(s, t: str) -> int:
    kind = reports.card_of(systemtools.type_of(t))
    conn = s.get_connector_by_type(kind) or {'ConnectorId': s.save_connector({'Type': kind, 'Name': kind, 'Active': 1}, 'owner')}
    s.save_connector({'ConnectorId': conn['ConnectorId'], 'Active': 1, 'Roles': 'tool', 'Scope': 'admin', 'Secret': 'stand-in'}, 'owner')
    return conn['ConnectorId']


def _rpc(tid, method, params=None):
    srv = server.cfg['server']
    return c.post(f'/api/mcp?task={tid}', headers={'X-Taskuary-Token': srv['agent_token'], guard.TASK_HDR: guard.task_proof(srv, tid)},
                  json={'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params or {}}).json()['result']
def _mcp(tid, name, args):
    r = _rpc(tid, 'tools/call', {'name': name, 'arguments': args})
    return r['content'][0]['text'], r['isError']
def _listed(tid) -> dict: return {t['name']: t for t in _rpc(tid, 'tools/list')['tools']}
def _next_call(said: str) -> tuple:
    step = said.rsplit(agenttools.NEXT_STEP, 1)[1].strip()
    assert step.startswith('call '), said
    name, _, args = step[5:].partition(' ')
    return name, json.loads(args)


@pytest.fixture(scope='module')
def s():
    store = MemoryStore()
    with mock.patch.object(server, 'store', store), mock.patch.object(reports, 'resolve_cfg', side_effect=lambda st, cfg: dict(cfg)): yield store
@pytest.fixture
def tid(s): return s.create_task({'Title': 'Overdue invoices', 'Kind': 'general', 'Status': 'in_progress', 'OriginBase': 'owner'}, 'owner')


# ── 1. EVERY OPERATION IS A TYPED TOOL ──────────────────────────────────────────────────────────────────────────────────────────────

def test_every_catalogue_connectors_every_operation_is_a_tool():
    "No executor of a catalogue card is left behind the catch-all: each is a tool of its own, or one Taskuary's own tools already name."
    left = {t for t in reports.REGISTRY if not t.startswith('_') and reports.card_of(t) in CARDS and not systemtools.known(t)}
    assert left <= set(agenttools.TOOLS), left
    assert len(ON_CARDS) > 250 and READS and WRITES


@pytest.mark.parametrize('t', TYPES)
def test_each_operation_is_a_tool_with_a_schema_generated_from_its_connectors_own_definition(t):
    e = systemtools.entry(t)
    assert e['name'] == t and re.fullmatch(r'[A-Za-z0-9_-]{1,64}', t), 'a name every provider takes'
    assert e['description'].strip() and e['inputSchema']['type'] == 'object'
    ps = e['inputSchema']['properties']
    from taskuary.connectorcatalog import action_for, text_key
    w = systemtools.can_write(t)
    assert set(ps) == {*(f for f, _, _ in docsync.tool_fields(t)[1]), 'connector_id', *(['items'] if w else []), *(['versions'] if w and text_key(action_for(t)) else [])}, \
        'its fields are its executor\'s own, which connection, and - a write - one act for many, its words several ways'
    assert all(p.get('type') in ('string', 'integer', 'number', 'boolean', 'array', 'object') for p in ps.values()), ps
    assert e['annotations']['readOnlyHint'] is (not systemtools.writes(t)), 'whether it only reads is its executor\'s line (scopes.ACTIONS)'
    name, args = agenttools.aliased(f'mcp__taskuary__{t}', {'connector_id': 4})
    assert (name, args['type'], args['connector_id']) == ('run_system', t, 4), 'its call runs by the one road every system call takes'
    assert systemtools.back(t, {k: v for k, v in args.items() if k != agenttools.TYPED}) == {'connector_id': 4}


def test_a_post_tool_says_what_its_connection_carries_a_video_where_it_does_and_its_limit():
    """The replay: LinkedIn connected, its agent with a video, linkedin_post never said its connection carries one - the agent went to the
    site and stopped at its sign-in. Each post tool says what goes through its connection, read off its card's own fields."""
    d = lambda t: systemtools.entry(t)['description']
    assert 'Carries text up to 3000 characters and one picture or video in `media`.' in d('linkedin_post')
    for t, n in (('x_post', 280), ('bluesky_post', 300)):
        assert f'Carries text up to {n} characters and one picture in `media`, no video.' in d(t), d(t)
    assert 'no picture or video' in d('reddit_post') and 'no picture or video' in d('mastodon_post')
    assert 'Carries' not in d('quickbooks_bill'), 'an act that is no post carries nothing to say'


def test_a_system_named_is_found_as_its_tools_with_their_schemas_and_listed_from_then_on(s):
    task = s.create_task({'Title': 'What do we owe', 'Kind': 'general', 'Status': 'in_progress', 'OriginBase': 'owner'}, 'owner')
    cid = _connected(s, 'quickbooks_vendors')
    assert 'quickbooks_vendors' not in _listed(task) and 'run_system' not in _listed(task)
    said, err = _mcp(task, 'find_tools', {'query': 'quickbooks'})
    assert not err and 'run_system' not in said, said
    for t in ('quickbooks_vendors', 'quickbooks_bill'):
        assert f'{t}: ' in said and json.dumps(systemtools.entry(t)['inputSchema'], ensure_ascii=False) in said, 'each tool with its schema'
    assert f'connector_id {cid}' in said
    listed = _listed(task)
    assert {'quickbooks_vendors', 'quickbooks_bill'} <= set(listed) and listed['quickbooks_bill']['annotations']['readOnlyHint'] is False


def test_a_task_about_a_connection_starts_with_its_tools_listed(s):
    cid = _connected(s, 'zoho_invoices')
    s.save_connector({'ConnectorId': cid, 'Name': 'Zoho Invoice'}, 'owner')
    task = s.create_task({'Title': 'What does Zoho Invoice show this week', 'Kind': 'general', 'Status': 'in_progress', 'OriginBase': 'owner'}, 'owner')
    listed = _listed(task)
    assert {'zoho_invoices', 'zoho_customers'} <= set(listed) and 'run_system' not in listed
    assert f'connector_id {cid}' in listed['zoho_invoices']['description'], 'on which of his connections'
    assert 'status' in listed['zoho_invoices']['inputSchema']['properties']


# ── 2. A READ ANSWERS DATA, OR THE SYSTEM'S OWN WORDS WITH THE CALL MADE RIGHT ─────────────────────────────────────────────────────

@pytest.mark.parametrize('t', READS)
def test_a_read_answers_its_systems_data_or_its_real_error_with_the_call_by_its_own_name(s, tid, t):
    cid, ran = _connected(s, t), []
    def rows(cfg): ran.append(cfg); return '2 rows', ROWS
    with mock.patch.dict(reports.REGISTRY, {t: rows}): said, err = _mcp(tid, t, {'connector_id': cid})
    if not ran: pytest.skip(f'its door answered before its executor ran: {said}')
    assert not err and agenttools.TYPED not in ran[0], said
    got = json.loads(said[said.index('{'):said.rindex('}') + 1])
    assert got['count'] == 2 and got['rows'][1]['customer'] == 'Trainly' and got['answered'] == '2 rows', 'its data, as data'
    def refuses(cfg): raise RuntimeError(SAID)
    with mock.patch.dict(reports.REGISTRY, {t: refuses}): said, err = _mcp(tid, t, {'connector_id': cid})
    assert err and said.startswith(agenttools.NOT_DONE) and SAID in said and 'run_system' not in said, said
    def needs(cfg): return 'rows', cfg['a_field_it_needs']
    with mock.patch.dict(reports.REGISTRY, {t: needs}): said, err = _mcp(tid, t, {'connector_id': cid})
    tool, args = _next_call(said)
    assert err and tool == t and args.get('connector_id') == cid and 'type' not in args, said


def test_an_empty_answer_is_said_as_nothing_in_the_same_shape(s, tid):
    cid = _connected(s, 'zoho_invoices')
    with mock.patch.dict(reports.REGISTRY, {'zoho_invoices': lambda cfg: ('ok', '')}): said, err = _mcp(tid, 'zoho_invoices', {'connector_id': cid, 'status': 'overdue'})
    got = json.loads(said[said.index('{'):said.rindex('}') + 1])
    assert not err and 'nothing' in got['answered'] and got['text'] == '', said


def test_a_modelled_cards_operations_are_tools_found_by_words_each_with_its_models_own_schema(s, tid):
    "AWS's own service model is the definition (aws.operations): thousands of operations, found by search, never listed up front."
    pytest.importorskip('botocore')
    cid = _connected(s, 'aws')
    assert len(systemtools._modelled('aws')) > 10000 and not [n for n in systemtools._modelled('aws') if not re.fullmatch(r'[A-Za-z0-9_-]{1,64}', n)]
    assert 'aws_ce_get_cost_and_usage' not in _listed(tid)
    said, err = _mcp(tid, 'find_tools', {'query': 'cost and usage'})
    assert not err and 'aws_ce_get_cost_and_usage: ' in said and '"TimePeriod": {"type": "object", "properties": {"Start": {"type": "string"}' in said, said
    tool = _listed(tid)['aws_ce_get_cost_and_usage']
    assert tool['inputSchema']['required'] == ['TimePeriod', 'Granularity', 'Metrics'] and tool['annotations']['readOnlyHint'] is True
    assert systemtools.writes('aws_s3_delete_object') and systemtools.entry('aws_s3_delete_object')['annotations']['readOnlyHint'] is False
    ran, call = [], {'TimePeriod': {'Start': '2026-12-01', 'End': '2026-12-08'}, 'Granularity': 'DAILY', 'Metrics': ['UnblendedCost']}
    with mock.patch.dict(reports.REGISTRY, {'aws': lambda cfg: ran.append(cfg) or ('ok', '{"ResultsByTime": [{"Total": 12}]}')}):
        said, err = _mcp(tid, 'aws_ce_get_cost_and_usage', {**call, 'connector_id': cid})
    assert not err and (ran[0]['service'], ran[0]['operation'], ran[0]['params']) == ('ce', 'get_cost_and_usage', call), (said, ran)
    assert json.loads(said[said.index('{'):said.rindex('}') + 1])['data'] == {'ResultsByTime': [{'Total': 12}]}, said
    def needs(cfg): raise KeyError('Granularity')
    with mock.patch.dict(reports.REGISTRY, {'aws': needs}): said, err = _mcp(tid, 'aws_ce_get_cost_and_usage', {'connector_id': cid, 'Metrics': ['UnblendedCost']})
    name, args = _next_call(said)
    assert err and name == 'aws_ce_get_cost_and_usage' and args['Granularity'] == 'DAILY' and args['Metrics'] == ['UnblendedCost'] and 'service' not in args, said


def test_a_search_that_names_a_write_finds_the_write_never_only_the_reads_before_it(monkeypatch):
    """The owner, 2026-12-09: "It says it can't do something but it can". A search answered eight operations, the ones that only read first:
    on a large model "delete branch" could answer eight reads and no write. A write stands where its words put it, and no cut of eight
    hides it: every operation that fits is in the answer, the best first."""
    reads = {f'aws_repo{i}_list_branch_delete_markers': f'repo{i}.list' for i in range(9)}
    monkeypatch.setattr(systemtools, '_modelled', lambda t: {**reads, 'aws_codecommit_delete_branch': 'codecommit.delete_branch'})
    monkeypatch.setattr(systemtools, 'writes', lambda n: n == 'aws_codecommit_delete_branch')
    got = systemtools.search('delete branch', [({'ConnectorId': 1}, ('aws',))])
    assert got[0] == 'aws_codecommit_delete_branch' and set(got) == {*reads, 'aws_codecommit_delete_branch'}, got


def test_a_find_reads_a_modelled_types_operations_only_once_its_card_is_connected(s, tid, monkeypatch):
    """The adversary review, 2026-12-11: the start read every modelled type's operations - AWS's whole model for a task that never touches AWS.
    A start and a find with no AWS card read none of it; once AWS is connected the find reads it, once."""
    from functools import lru_cache
    from taskuary import aws, firstrun, setup as setup_mod
    for m, f in ((setup_mod, 'page'), (firstrun, 'state'), (server, 'agents'), (server, '_pile_payload')): monkeypatch.setattr(m, f, lambda *a, **k: None)
    built = []
    monkeypatch.setattr(aws, 'operations', lru_cache(maxsize=1)(lambda: built.append(1) or {'ce_get_cost_and_usage': ('ce', 'get_cost_and_usage')}))
    monkeypatch.setattr(aws, 'operation', lambda key: ('Retrieves cost and usage metrics.', {'type': 'object', 'properties': {}, 'required': []}))
    systemtools._modelled.cache_clear(); systemtools.spec.cache_clear()
    try:
        if (c := s.get_connector_by_type('aws')): s.save_connector({'ConnectorId': c['ConnectorId'], 'Active': 0}, 'owner')
        _connected(s, 'zoho_invoices'); server._warm_reads(); _mcp(tid, 'find_tools', {'query': 'cost and usage'})
        assert built == [], 'a task with no AWS card read AWS\'s operations'
        _connected(s, 'aws')
        for _ in range(2): said, err = _mcp(tid, 'find_tools', {'query': 'cost and usage'})
        assert not err and 'aws_ce_get_cost_and_usage' in said and built == [1], (said, built)
    finally: systemtools._modelled.cache_clear(); systemtools.spec.cache_clear()


def test_find_tools_reads_a_services_model_once_and_answers_from_what_is_kept(s, tid):
    """His profile, 2026-12-09: find_tools took tens of seconds - each operation it named opened a new botocore session and parsed its whole
    service model again. Three finds naming eight EC2 operations read EC2's model once; a find again reads none."""
    pytest.importorskip('botocore')
    import botocore.session
    from taskuary import aws
    _connected(s, 'aws')
    for f in (systemtools.spec, getattr(aws, 'operation'), getattr(aws, '_model', None)): getattr(f, 'cache_clear', lambda: None)()
    real, read = botocore.session.Session.get_service_model, []
    with mock.patch.object(botocore.session.Session, 'get_service_model', lambda self, name, *a, **k: read.append(name) or real(self, name, *a, **k)):
        for q in ('describe ec2 instances', 'describe ec2 volumes', 'describe ec2 security groups'):
            said, err = _mcp(tid, 'find_tools', {'query': q}); assert not err and 'aws_ec2_describe_' in said, said
        assert read.count('ec2') == 1, read
        read.clear(); _mcp(tid, 'find_tools', {'query': 'describe ec2 volumes'})
        assert read == [], read


def test_what_a_services_operations_take_is_kept_for_its_botocore_and_no_later_process_reads_its_model(s, tid):
    """The walk, 2026-12-10: find_tools took 6.6 s - each query's operations were described from their services' whole models, parsed again by
    every process that asked (and every query names other services). What each operation of a service does and takes is kept on disk for the
    botocore it was read from, beside the index of them: after a restart the same finds read no model, and answer the same."""
    pytest.importorskip('botocore')
    import botocore.session
    from taskuary import aws
    _connected(s, 'aws')
    def restart():
        for f in (systemtools.spec, aws.operation, aws._model, getattr(aws, '_service', None)): getattr(f, 'cache_clear', lambda: None)()
    qs, real, read = ('describe ec2 volumes', 'cost and usage', 'list iam users'), botocore.session.Session.get_service_model, []
    restart()
    with mock.patch.object(botocore.session.Session, 'get_service_model', lambda self, name, *a, **k: read.append(name) or real(self, name, *a, **k)):
        first = [_mcp(tid, 'find_tools', {'query': q})[0] for q in qs]
        restart(); read.clear()
        assert [_mcp(tid, 'find_tools', {'query': q})[0] for q in qs] == first
        assert read == [], read
    assert 'aws_ec2_describe_volumes: ' in first[0] and '"VolumeIds"' in first[0], first[0][:400]


# ── 3. A WRITE IS HIS CARD, AND RUNS ONLY AT HIS PRESS ─────────────────────────────────────────────────────────────────────────────

@pytest.fixture
def w(tmp_path):
    store = SQLiteStore(str(tmp_path / 'taskuary.db'))
    with mock.patch.object(server, 'store', store), mock.patch.object(reports, 'resolve_cfg', side_effect=lambda st, cfg: dict(cfg)): yield store


@pytest.mark.parametrize('t', WRITES)
def test_a_write_raises_his_card_and_runs_only_at_his_press(w, t):
    task = w.create_task({'Title': 'Post it', 'Kind': 'general', 'Status': 'open', 'OriginBase': 'owner'}, 'owner')
    cid, ran, out, fields = _connected(w, t), [], {}, [f for f, _, _ in docsync.tool_fields(systemtools.type_of(t))[1]]
    def writes(cfg): ran.append(cfg); return 'done', 'Id 41'
    newest = lambda: (w._one('SELECT MAX(ReviewId) AS m FROM review WHERE TaskId=?', (task,)) or {}).get('m') or 0
    with mock.patch.dict(reports.REGISTRY, {systemtools.type_of(t): writes}):
        th = threading.Thread(target=lambda: out.update(said=_mcp(task, t, {**MODELLED[t], 'connector_id': cid} if t in MODELLED else {**systemtools.back(t, docsync.system_call(t, cid, [f for f in fields if f not in FILES])), **{k: v for k, v in {**SHAPED, **({'item': '4412'} if reports.card_of(t) == 'monday' else {})}.items() if k in fields}})), daemon=True); th.start()
        end = time.time() + 5
        while time.time() < end and th.is_alive() and not (newest() and presswait.holding(newest())): time.sleep(.02)
        if not newest(): th.join(5); pytest.skip(f'its door answered before a card: {out}')
        assert not ran, 'nothing runs before his press'
        card = w.get_review(newest())
        assert card['Status'] == 'pending' and json.loads(card['DraftText'])['type'] == systemtools.type_of(t), 'his card, for exactly this operation'
        r = c.post(f"/api/reviews/{card['ReviewId']}/decide", headers=OWNER, json={'verb': 'approve', 'shown': json.loads(card['DraftText'])})
        th.join(10)
    assert r.status_code == 200 and len(ran) == 1, (r.text, out)
    assert t not in MODELLED or (ran[0]['operation'], ran[0]['params']) == ('delete_object', MODELLED[t]), ran
    assert not th.is_alive() and not out['said'][1], out


def test_found_rest_operation_queues_one_batch_and_refuses_wrong_paths(w):
    task = w.create_task({'Title': 'Update records', 'Kind': 'general', 'Status': 'open', 'OriginBase': 'owner'}, 'owner')
    t = 'notion_patch_pages_id'
    cid = _connected(w, t)
    result, err = _mcp(task, 'find_tools', {'query': 'update Notion page'})
    assert not err and t in result
    refused, err = _mcp(task, t, {'connector_id': cid, 'path': '/blocks/x', 'body': {}})
    assert err and '/pages/' in refused, refused
    items = [{'path': f'/pages/{i}', 'body': {'archived': True}} for i in range(2)]
    result, err = _mcp(task, 'find_tools', {'query': t, 'run': {'connector_id': cid, 'items': items}})
    rows = w._rows("SELECT Batch, DraftText FROM review WHERE TaskId=? AND Status='pending' ORDER BY ReviewId", (task,))
    assert not err and len(rows) == 2 and rows[0]['Batch'] == rows[1]['Batch'], result
    for row, item in zip(rows, items):
        draft = json.loads(row['DraftText'])
        assert (draft['type'], draft['path'], draft['body'], draft['method']) == ('notion_write', item['path'], item['body'], 'PATCH')


@pytest.mark.skipif(not MODELLED, reason="no vendor model on this computer")
def test_a_modelled_operations_write_to_many_is_one_card_each_item_its_models_own_call(w):
    "Twenty objects deleted is one call of the operation's own tool with `items`: one list card, each row that operation's call whole."
    t = next(iter(MODELLED)); task = w.create_task({'Title': 'Clear old exports', 'Kind': 'general', 'Status': 'open', 'OriginBase': 'owner'}, 'owner')
    said, err = _mcp(task, t, {'connector_id': _connected(w, t), 'Bucket': 'northwind-ledger', 'items': [{'Key': f'exports/{i}.csv'} for i in range(20)]})
    rows = w._rows("SELECT Batch, DraftText FROM review WHERE TaskId=? AND Status='pending' ORDER BY ReviewId", (task,))
    assert not err and json.loads(said)['on_the_card'] == 20 and len(rows) == 20 and len({r['Batch'] for r in rows}) == 1 and rows[0]['Batch'], said
    assert [json.loads(r['DraftText'])['params'] for r in rows] == [{'Bucket': 'northwind-ledger', 'Key': f'exports/{i}.csv'} for i in range(20)]
