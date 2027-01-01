"""A call to a name that is no tool says what the name is and the way in (TQ-1354, 2026-11-08): an agent sending from a Gmail mailbox
called run_system with "gmail" and read only "unknown tool type: gmail". The fix there stopped listing the mailbox as a tool; this is the
general one - whatever card an agent reaches for, the refusal names the right next call."""
import pytest
from taskuary import docsync
from taskuary.store import MemoryStore


def test_a_card_with_tools_names_them():
    assert 'handbook_search' in docsync.not_a_tool(MemoryStore(), 'handbook')

def test_a_mailbox_points_at_the_email_review():
    w = docsync.not_a_tool(MemoryStore(), 'gmail')
    assert 'mailbox' in w and 'propose (kind email)' in w and 'unknown' not in w

def test_a_vendor_mcp_server_points_at_its_own_tools():
    from taskuary import connectorcatalog
    t = next(c['type'] for c in connectorcatalog.cards() if c.get('mcp'))
    assert 'MCP server' in docsync.not_a_tool(MemoryStore(), t)

def test_a_near_miss_offers_the_real_name():
    w = docsync.not_a_tool(MemoryStore(), 'handbook_serch')
    assert 'handbook_search' in w

def test_every_answer_carries_what_is_connected_now():
    # the owner, 2026-11-29: "Even connectors should be progressive disclosure" - no brief lists the systems up front, so the wrong call does
    for t in ('gmail', 'nothing_like_this', 'handbook'):
        w = docsync.not_a_tool(MemoryStore(), t); assert 'Company Hub (connector_id' in w and 'handbook_search' in w and 'in your brief' not in w, w

def test_no_type_at_all_says_run_system_needs_one():
    "run_system {} read 'unknown tool type:  YOUR SYSTEMS...' - a blank where the name should be."
    w = docsync.not_a_tool(MemoryStore(), '')
    assert 'unknown tool type' not in w and '`type`' in w and 'YOUR SYSTEMS' in w


def test_a_connector_id_that_is_no_card_is_said_as_that():
    """A wrong connector_id was answered "intacct has no connection card an owner turned on - it is not an agent tool" while the Intacct
    card stood on, marked a tool: untrue, and it sent the agent away from a system it could use. A number that is no card says so."""
    import json
    from unittest import mock
    from test_agent_toolbox import server, tool, world
    s, tid, _ = world()
    with mock.patch.object(server, 'store', s):
        card = s.get_connector_by_type('intacct')
        s.save_connector({'ConnectorId': card['ConnectorId'], 'Active': 1, 'Roles': 'tool'}, 'test')
        said, err = tool(tid, 'run_system', type='intacct', object='VENDOR', connector_id=card['ConnectorId'] + 9999)
    assert err and 'turned on' not in said and 'not an agent tool' not in said
    assert str(card['ConnectorId'] + 9999) in said and 'list_systems' in said


def test_two_cards_of_a_type_are_read_in_turn_and_the_one_that_answered_is_named():
    """Two Intacct companies, each a card marked a tool: a call with no connector_id ran on whichever row came first - one company's
    books read as the other's. With one tool card of the type it is that one, even beside a card that is no tool; with two a read runs
    until one answers and says which it was (the owner, 2026-12-28) - never silently."""
    import json
    from unittest import mock
    from test_agent_toolbox import server, tool, world
    from taskuary.reports import REGISTRY
    s, tid, _ = world()
    ran = []
    with mock.patch.object(server, 'store', s), mock.patch.dict(REGISTRY, {'intacct': lambda cfg: ran.append(cfg['connector_id']) or ('1 row', 'x')}):
        first = s.get_connector_by_type('intacct')
        s.save_connector({'ConnectorId': first['ConnectorId'], 'Active': 1, 'Roles': 'report'}, 'test')     # on, but no agent tool
        second = s.save_connector({'Type': 'intacct', 'Name': 'Intacct - Northwind West', 'Active': 1, 'Roles': 'tool'}, 'test')
        second = second if isinstance(second, int) else second['ConnectorId']
        said, err = tool(tid, 'run_system', type='intacct', object='VENDOR')
        assert not err and ran == [second], said
        s.save_connector({'ConnectorId': first['ConnectorId'], 'Roles': 'tool'}, 'test')
        said, err = tool(tid, 'run_system', type='intacct', object='VENDOR')
        assert not err and len(ran) == 2, said
        assert 'read on connection' in said and str(first['ConnectorId']) in said and str(second) in said


def test_a_field_the_tool_needs_and_did_not_get_is_named():
    """An executor that reads a field it was not given (graphql's cfg['query'], sqlite's cfg['db']) failed as "error": "'query'" - a
    Python KeyError's text, which says nothing to the agent. It says the tool needs that field, the way every Taskuary tool does."""
    from unittest import mock
    from test_agent_toolbox import server, tool, world
    from taskuary.reports import REGISTRY
    s, tid, _ = world()
    with mock.patch.object(server, 'store', s), mock.patch.dict(REGISTRY, {'intacct': lambda cfg: cfg['object']}):
        card = s.get_connector_by_type('intacct')
        s.save_connector({'ConnectorId': card['ConnectorId'], 'Active': 1, 'Roles': 'tool'}, 'test')
        said, _ = tool(tid, 'run_system', type='intacct')
    assert '`object` was not given' in said, said


def test_a_long_failure_keeps_its_next_step():
    """tool_run cut agenttools.failed's answer at 1000 characters AGAIN, after failed had bounded what happened to keep the next step whole:
    a long failure lost its next step (the robustness judge, 2026-11-18). What happened is cut (WHAT_MAX); a step within its own bound
    (STEP_MAX: an answer's way on is a fact or two) is never what the cut takes."""
    from unittest import mock
    from test_agent_toolbox import server, tool, world
    from taskuary import agenttools
    from taskuary.reports import REGISTRY
    step = 'z' * (agenttools.STEP_MAX - 60) + ' - call it again with a shorter `object`'
    def long(cfg): raise ValueError(agenttools.refusal('y' * 1200, step))
    s, tid, _ = world()
    with mock.patch.object(server, 'store', s), mock.patch.dict(REGISTRY, {'intacct': long}):
        card = s.get_connector_by_type('intacct')
        s.save_connector({'ConnectorId': card['ConnectorId'], 'Active': 1, 'Roles': 'tool'}, 'test')
        said, _ = tool(tid, 'run_system', type='intacct')
    # ...the error's last line, whole - and the failed run a refusal itself, its step a line of its own (never "Done" around its error)
    assert said.endswith(f'\n{agenttools.NEXT_STEP}{step}') and said.startswith(agenttools.NOT_DONE) and 'y' * agenttools.WHAT_MAX + '…' in said, said[-200:]


def test_a_write_no_connection_makes_raises_no_card_and_names_the_website():
    """A real task, 2026-12-28: a write the connection does not make stood as a card, failed at his press, and the agent told him the vendor
    could not do it. Every connection that writes answers it as it is asked, and names the way on."""
    import pytest
    from taskuary import apireads, apiwrites, reports
    closed = [t for t in apiwrites.types() if not apiwrites.opened(apireads.table()[t])]; assert closed
    for t in closed:          # ...one opened to its whole API answers at the vendor: a path nobody listed is asked for, not refused
        s = MemoryStore(); cid = s.get_connector_by_type(t)['ConnectorId']
        s.save_connector({'ConnectorId': cid, 'Active': 1, 'Secret': 'k', 'ConfigJson': '{"location_id": "l", "site": "x"}'}, 't')
        with pytest.raises(apiwrites.NotAWrite) as e:
            reports.checked(s, {'action': 'run_tool', 'type': apiwrites.rtype(t), 'connector_id': cid, 'method': 'DELETE', 'path': '/nothing/here'})
        assert 'browser_reason' in str(e.value)[:300], (t, str(e.value))


def test_a_connection_that_only_reads_says_its_website_is_the_way_to_change_it():
    from taskuary import apireads, apiwrites, agenttools
    for t in apireads.table():
        if t in apiwrites.types(): continue
        head, step = agenttools.steps_of(docsync.not_a_tool(MemoryStore(), f'{t}_write'))
        assert f'{t}_read' in head and 'browser_reason' in step, (t, step)


def test_a_systems_refusal_names_its_website_and_a_databases_does_not():
    from taskuary import agenttools, reports
    step = lambda t: agenttools.steps_of(str(reports.Said(t, RuntimeError('missing scope'))))[1]
    assert 'browser_reason' in step('hubspot_read') and 'go on without it' not in step('hubspot_read')
    assert 'browser_reason' not in step('postgresql')


def _two_databases(run):
    "Two SQL cards on and no connection named: what tools/run gives an agent for `run`, by card id."
    from contextlib import contextmanager
    from unittest import mock
    from taskuary import reports
    from test_agent_toolbox import server
    @contextmanager
    def on():
        s = server.store
        ids = [s.save_connector({'Type': 'mssql', 'Name': n, 'Active': 1, 'Roles': 'tool', 'Scope': 'write', 'ConfigJson': '{"server": "%s.example"}' % n.lower()}, 't') for n in ('Reporting', 'Payroll')]
        for c in s.connectors_by_type('mssql'):
            if c['ConnectorId'] not in ids: s.save_connector({'ConnectorId': c['ConnectorId'], 'Active': 0}, 't')
        with mock.patch.dict(reports.REGISTRY, {'mssql': lambda cfg: run(ids, cfg['connector_id'])}): yield ids
        for i in ids: s.save_connector({'ConnectorId': i, 'Active': 0}, 't')
    return on()


def _ask(**body):
    from fastapi.testclient import TestClient
    from test_agent_toolbox import server
    return TestClient(server.app).post('/api/tools/run', json={'type': 'mssql', **body})


def test_a_read_that_names_no_connection_is_tried_on_each_and_says_which_answered():
    tried = []
    def run(ids, cid):
        tried.append(cid)
        if cid == ids[0]: raise RuntimeError("Invalid object name 'pay.runs'")
        return 'one row', '7'
    with _two_databases(run) as ids: got = _ask(query='SELECT * FROM pay.runs').json()
    assert tried == ids and got['ok'] and got['output'] == '7'
    assert f'read on connection {ids[1]} (Payroll' in got['headline'] and f'not on {ids[0]} (Reporting' in got['headline']


def test_where_none_answers_each_ones_words_are_said():
    def run(ids, cid): raise RuntimeError(f'login {ids.index(cid)} failed for the table')
    with _two_databases(run): got = _ask(query='SELECT 1').json()
    assert not got['ok'] and 'login 0 failed' in got['error'] and 'login 1 failed' in got['error']


def test_a_write_that_names_no_connection_is_never_tried_on_any():
    tried = []
    with _two_databases(lambda ids, cid: tried.append(cid)) as ids: r = _ask(query='DELETE FROM pay.runs')
    assert not tried and r.status_code == 422 and all(str(i) in r.json()['detail'] for i in ids)


def test_a_server_never_reached_is_said_as_that_and_never_as_a_call_to_make_again():
    """2026-12-24 on: with a VPN off, 17 reads were answered with the driver's dump and a sample query for the same dead server. It says which server
    did not answer; what a server did say - a wrong column, a refused sign-in, its certificate - is still its own words."""
    from taskuary import agenttools, reports
    dead = ("('08001', '[08001] [Microsoft][ODBC Driver 17 for SQL Server]Named Pipes Provider: Could not open a connection to SQL Server [53].  (53) "
            "(SQLDriverConnect); [08001] Login timeout expired (0)')")
    def boom(cfg): raise RuntimeError(cfg['say'])
    def said(say):
        with pytest.MonkeyPatch.context() as mp:
            mp.setitem(reports.REGISTRY, 'mssql', boom)
            with pytest.raises(reports.Said) as e: reports.ran('mssql', {'server': 'NW-SQL01', 'say': say})
        return agenttools.steps_of(str(e.value))
    for say in (dead, "(2003, \"Can't connect to MySQL server on 'nw-db' (timed out)\")", 'connection to server at "nw-db", port 5432 failed: Connection timed out'):
        what, step = said(say)
        assert 'NW-SQL01' in what and 'never reached' in what and '08001' not in what, what
        assert 'call it again' not in step and 'could not be reached' in step, step
    for say in ("[42S22] Invalid column name 'drive'.", "[28000] Login failed for user 'alex'.", 'connection to server at "nw-db", port 5432 failed: FATAL:  password authentication failed',
                '[08001] SSL Provider: The certificate chain was issued by an authority that is not trusted.'):
        assert 'It said:' in said(say)[0], say
