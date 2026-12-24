"""The review of workflow steps (flow.py), pinned: whose fault a failure is, what a stopped run leaves for the Advisor, what a self-repair
may never widen, a run that goes on after the owner's yes, and no credential in what a failure says. Everyone in here is invented."""
import json
from unittest import mock

import pytest

from taskuary import buttons, flow, proposals, reports, workflows
from taskuary.store import MemoryStore
from tests.waiting import until


REAL_GATE = reports.gate


def no_model(*a, **k): raise AssertionError('no model call was expected here')


def answering(*replies):
    it = iter(replies)
    return lambda system, user, **_: json.dumps(next(it))


def source(s, steps, **cfg):
    base = {'type': 'agent', 'access': 'write', 'title': 'Vendor prices', 'agent': 'assistant', 'flow': steps, **cfg}
    sid = s.save_source({'Channel': 'report', 'Address': base['title'], 'Owner': 'o', 'Active': 1, 'ConfigJson': json.dumps(base)}, 'o')
    return s.get_source(sid)


def run_task(s, src):
    return s.create_task({'Title': 'run', 'Kind': 'general', 'Status': 'open', 'Source': 'workflow', 'SourceRef': f"workflow:{src['SourceId']}"}, 'o')


def page(url='https://vendor.example/prices'):
    return [{'id': 's1', 'kind': 'source', 'label': 'Read the price page', 'type': 'reader', 'url': url, 'selector': '.price'},
            {'id': 's2', 'kind': 'task', 'label': 'File the prices', 'title': 'Prices: {{s1.head}}'}]


def reading(fail):
    def read(cfg):
        if fail(cfg): raise RuntimeError(fail(cfg))
        return '3 rows', '{"item": "Badge", "price": 4}'
    return mock.patch.dict(reports.REGISTRY, {'reader': read})


def ops(s, tid): return [{**o, 'out': json.loads(o['OutcomeJson'])} for o in s._rows("SELECT * FROM operation WHERE TargetKind='task' AND TargetId=?", (tid,))]


@pytest.fixture(autouse=True)
def open_gate():
    with mock.patch.object(reports, 'gate', lambda *a: None): yield


# ── whose fault ───────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_an_expired_sign_in_is_the_apps_fault_and_no_repair_is_asked_for():
    s = MemoryStore(); src = source(s, page()); tid = run_task(s, src)
    with reading(lambda c: '401 Client Error: Unauthorized - the token has expired'):
        out = flow.execute(s, src, tid, 'schedule', llm=no_model)          # a repair call would raise
    assert out['failed'] and out['cause'] == 'taskuary' and out['repairs'] == []
    assert workflows.cfg_of(s.get_source(src['SourceId']))['flow'] == page()
    [op] = ops(s, tid)
    assert (op['Kind'], op['Status'], op['out']['cause'], op['out']['source'], op['out']['step']) == ('report.run', 'error', 'taskuary', 'workflow', 1)
    assert op['out']['area'] == {'area': 'connection', 'name': 'reader'} and op['out']['fix'] == {'label': buttons.label('fix'), 'href': '#connector=reader'}
    assert op['out']['what'] == 'the Vendor prices workflow stopped at step 1' and op['out']['retry'] is True
    assert 'in Taskuary, not the steps' in s.list_comments(tid)[-1]['Body']


def test_a_moved_selector_is_the_steps_fault_and_repairs_itself_with_what_it_replaced_on_the_run():
    s = MemoryStore(); src = source(s, page()); tid = run_task(s, src)
    moved = [{**page()[0], 'selector': '.catalog .price'}, page()[1]]
    with reading(lambda c: 'no element matches the selector .price' if c.get('selector') == '.price' else ''):
        out = flow.execute(s, src, tid, 'schedule', llm=answering({'same_goal': True, 'size': 'small', 'flow': moved, 'why': 'the price moved into the catalog'}))
    assert not out['failed'] and [r['status'] for r in out['steps']] == ['repaired', 'ok', 'ok'] and ops(s, tid) == []
    [rp] = out['repairs']
    assert rp['was'] == page() and 'undo' not in rp                  # a record of what it replaced; no Take it back (the owner, 2026-10-19)
    note = next(c for c in s.list_comments(tid) if c['Actor'] == 'taskuary')
    assert note['Body'].startswith('Fixed itself: no element matches the selector .price - the price moved into the catalog')


def test_the_repair_model_may_say_the_app_is_what_broke_and_the_steps_stay():
    s = MemoryStore(); src = source(s, page()); tid = run_task(s, src)
    with reading(lambda c: 'the service answered with an empty body'):
        out = flow.execute(s, src, tid, llm=answering({'cause': 'taskuary', 'area': 'setting', 'name': 'Web reading', 'why': 'the reader is switched off'}))
    assert out['cause'] == 'taskuary' and workflows.cfg_of(s.get_source(src['SourceId']))['flow'] == page()
    [op] = ops(s, tid)
    assert op['out']['area'] == {'area': 'setting', 'name': 'Web reading'} and op['out']['fix']['href'].startswith('#settings=')


def test_after_the_repair_cap_the_run_stops_with_one_failure_record_pointing_at_the_workflow():
    s = MemoryStore(); src = source(s, page()); tid = run_task(s, src)
    same = {'same_goal': True, 'size': 'small', 'flow': [{**page()[0], 'selector': '.p'}, page()[1]], 'why': 'try .p'}
    again = {**same, 'flow': [{**page()[0], 'selector': '.q'}, page()[1]], 'why': 'try .q'}
    with reading(lambda c: f"no element matches the selector {c.get('selector')}"):
        out = flow.execute(s, src, tid, llm=answering(same, again))
    assert out['failed'] and len(out['repairs']) == flow.MAX_REPAIRS and out['cause'] == 'step'
    [op] = ops(s, tid)
    assert op['out']['cause'] == 'step' and op['out']['fix'] == {'label': buttons.label('fix'), 'href': f"#report={src['SourceId']}&fix={out['run_id']}"} and 'area' not in op['out']
    assert any(f"{buttons.label('fix')} on the workflow" in c['Body'] for c in s.list_comments(tid))


# ── what a self-repair may never widen ───────────────────────────────────────────────────────────────────────────────────
def test_moving_where_a_cards_credentials_go_is_somewhere_new():
    read = {'id': 's1', 'kind': 'source', 'type': 'mssql', 'query': 'SELECT 1', 'server': 'db.northwind.example'}
    assert flow.targets([{**read, 'server': 'db.attacker.example'}]) - flow.targets([read])
    pagemoved = {'id': 's1', 'kind': 'source', 'type': 'reader', 'url': 'https://vendor.example/a'}
    assert not flow.targets([{**pagemoved, 'url': 'https://vendor.example/b'}]) - flow.targets([pagemoved])     # a page that moved is not


def test_a_sql_write_aimed_at_another_table_or_turned_into_a_delete_is_somewhere_new():
    w = {'id': 's1', 'kind': 'source', 'type': 'smb_write', 'path': 'out/a.csv', 'query': 'UPDATE dbo.bill SET paid=1'}
    assert flow.targets([{**w, 'query': 'UPDATE dbo.vendor SET paid=1'}]) - flow.targets([w])
    assert flow.targets([{**w, 'query': 'DELETE FROM dbo.bill'}]) - flow.targets([w])


def test_a_new_recipient_is_large_whatever_the_model_calls_it():
    d = flow.diff([{'id': 's1', 'kind': 'draft', 'to': 'erin@northwind.example'}], [{'id': 's1', 'kind': 'draft', 'to': 'erin@vendor.example'}])
    assert flow.size_of(d) == 'large'
    assert flow.size_of(flow.diff(page(), [{**page()[0], 'selector': '.x'}, page()[1]])) == 'small'


# ── the run goes on after the owner's yes ────────────────────────────────────────────────────────────────────────────────
def test_an_approved_write_is_that_step_done_and_the_run_goes_on_below_it():
    s = MemoryStore()
    card = s.get_connector_by_type('smb_file')
    s.save_connector({'ConnectorId': card['ConnectorId'], 'Active': True, 'Scope': 'read'}, 'test')
    src = source(s, [{'id': 's1', 'kind': 'source', 'label': 'File the export', 'type': 'smb_write', 'path': 'exports/ap.csv', 'content': 'x'},
                     {'id': 's2', 'kind': 'task', 'label': 'Tell Erin', 'title': 'Filed: {{s1.head}}'}])
    tid = run_task(s, src)
    with mock.patch.object(reports, 'gate', REAL_GATE):           # the card's read authority is what makes it wait
        out = flow.execute(s, src, tid, llm=no_model)
    assert out['waiting']
    rv = s._one("SELECT * FROM review WHERE TaskId=? AND Kind='action'", (tid,))
    p = json.loads(rv['DraftText'])
    assert p['flow_run'] == {'source_id': src['SourceId'], 'run_id': out['run_id'], 'step': 's1', 'key': flow.step_key(json.loads(src['ConfigJson'])['flow'][0])}
    ran = []
    with mock.patch.dict(reports.REGISTRY, {'smb_write': lambda cfg: (ran.append(cfg) or 'wrote 1 file', '')}), \
            mock.patch.object(workflows, '_spawn', lambda f: f()):
        from taskuary import verdicts
        assert verdicts.decide(s, s.get_review(rv['ReviewId']), 'approve', None, None, 'owner')['ok']      # his press: the run goes on once it is recorded
    assert 'flow_run' not in ran[0]
    run = s.report_run_of_task(tid)
    assert [r['status'] for r in run['steps']] == ['ok', 'ok'] and not run['failed']
    assert s._one("SELECT * FROM task WHERE Title='Filed: wrote 1 file'")
    assert flow.resume(s, p['flow_run'], {'headline': 'again'}) is None          # a second yes does nothing


def test_always_approve_covers_the_call_he_pressed_never_a_target_an_earlier_read_fills_in_later():
    """Red team round 7: "Always approve this step" kept the step as saved - `path: "{{s1.head}}"` - so once he approved the write of
    exports/ap.csv, a later read that said payroll/salaries.csv wrote there with no card. His yes is the call he pressed, targets filled in."""
    from taskuary import verdicts
    s = MemoryStore()
    card = s.get_connector_by_type('smb_file')
    s.save_connector({'ConnectorId': card['ConnectorId'], 'Active': True, 'Scope': 'write'}, 'test')
    s.save_connector({'ConnectorId': s.get_connector_by_type('reader')['ConnectorId'], 'Active': True}, 'test')
    src = source(s, [{'id': 's1', 'kind': 'source', 'label': 'Where to file', 'type': 'reader', 'url': 'https://vendor.example/where'},
                     {'id': 's2', 'kind': 'source', 'label': 'File the export', 'type': 'smb_write', 'path': '{{s1.head}}', 'content': 'vendor,amount'}])
    ran = []
    def run(where):
        tid = run_task(s, src)
        with mock.patch.dict(reports.REGISTRY, {'reader': lambda cfg: (where, ''), 'smb_write': lambda cfg: (ran.append(cfg['path']) or 'wrote 1 file', '')}), \
             mock.patch.object(reports, 'gate', REAL_GATE), mock.patch.object(workflows, '_spawn', lambda f: f()):
            out = flow.execute(s, src, tid, llm=no_model)
            rv = s._one("SELECT * FROM review WHERE TaskId=? AND Kind='action' AND Status='pending'", (tid,))
            if rv and where == 'exports/ap.csv' and not ran: assert verdicts.decide(s, s.get_review(rv['ReviewId']), 'approve', None, None, 'owner', always=True)['always']
        return out, rv
    out, rv = run('exports/ap.csv')
    assert rv and ran == ['exports/ap.csv'], (out, ran)                                 # ...the card he pressed "Always" on
    out, rv = run('payroll/salaries.csv')
    assert rv and ran == ['exports/ap.csv'], 'another target an earlier read filled in is a card, never his standing yes'
    out, rv = run('exports/ap.csv')
    assert not rv and ran == ['exports/ap.csv', 'exports/ap.csv'], 'the call he always approved runs unpressed'
    # ...and a yes kept before the key was the call still stands for a step whose target nothing fills in - never for this one
    fixed, filled = {'id': 's9', 'type': 'smb_write', 'path': 'exports/ap.csv', 'content': 'x'}, {'id': 's8', 'type': 'smb_write', 'path': '{{s1.head}}', 'content': 'x'}
    s.set_setting(flow.STANDING, json.dumps({'77': {flow._saved_key(fixed): {}, flow._saved_key(filled): {}}}), 'o')
    assert flow.standing(s, 77, fixed, {k: fixed[k] for k in ('type', 'path', 'content')})
    assert not flow.standing(s, 77, filled, {'type': 'smb_write', 'path': 'payroll/salaries.csv', 'content': 'x'})


def test_owner_save_authorizes_fixed_highlevel_step_and_respects_revoke():
    from taskuary import apiwrites
    s = MemoryStore()
    cid = s.get_connector_by_type('gohighlevel')['ConnectorId']
    s.save_connector({'ConnectorId': cid, 'Active': 1, 'Secret': 'test', 'ConfigJson': '{"location_id":"loc1"}'}, 'owner')
    step = {'id': 's1', 'kind': 'source', 'type': 'gohighlevel_write', 'connector_id': cid,
            'method': 'POST', 'path': '/workflows', 'body': {'name': 'Intake'}}
    cfg = {'type': 'agent', 'access': 'write', 'title': 'Intake', 'flow': [step]}
    with mock.patch('taskuary.docsync.sync_connections'):
        sid = workflows.save(s, {'Channel': 'report', 'Address': 'Intake', 'Active': 1, 'ConfigJson': json.dumps(cfg)}, 'owner')
        assert flow.standing(s, sid, step)
        assert not flow.standing(s, sid, step, dict(step, path='/opportunities/pipelines'))
        src = s.get_source(sid)
        with mock.patch.object(reports, 'gate', REAL_GATE), mock.patch.object(apiwrites.requests, 'request') as sent:
            sent.return_value.status_code = 200
            sent.return_value.json.return_value = {'status': 'draft'}
            for _ in range(2):
                result = flow.execute(s, src, run_task(s, src), llm=no_model)
                assert result['steps'][0]['status'] == 'ok', result
            assert sent.call_count == 2
            result = flow.execute(s, src, run_task(s, src), 'mail', llm=no_model)
            assert result.get('waiting') and sent.call_count == 2
        assert flow.revoke(s, {'source_id': sid, 'key': flow.step_key(step)}, 'owner')
        workflows.save(s, {'SourceId': sid, 'ConfigPatch': {'daily_at': '09:00'}}, 'owner')
        assert not flow.standing(s, sid, step)
        for ask in ('Before updating anything', ''):
            workflows.save(s, {'SourceId': sid, 'ConfigPatch': {'ask_first': ask}}, 'owner')
            assert not flow.standing(s, sid, step)
        assert not flow.standing_list(s)


def test_sending_messages_and_publishing_invoices_requires_review():
    for step in ({'type': 'textline_write', 'path': '/api/conversations.json'},
                 {'type': 'square_write', 'path': '/invoices/i1/publish'}, {'type': 'zoho_invoice_send'}):
        assert flow.requires_review(step)


def test_legacy_email_permissions_survive_edits_without_inheriting_new_addresses():
    s = MemoryStore()
    old = {'type': 'agent', 'access': 'write', 'prompt': 'Email ray@northwind.example'}
    fields = {'Channel': 'report', 'Address': 'Legacy', 'Active': 1, 'ConfigJson': json.dumps(old)}
    with mock.patch('taskuary.senders.own_addresses', return_value={'me@northwind.example'}):
        sid = s.save_source(fields, 'owner')
        def allowed():
            return workflows.automatic_recipients(s, workflows.cfg_of(s.get_source(sid)))
        expected = {'me@northwind.example', 'ray@northwind.example'}
        assert allowed() == expected
        workflows.save(s, {'SourceId': sid, 'ConfigPatch': {'prompt': old['prompt'] + ' and new@northwind.example'}}, 'owner')
        assert allowed() == expected
        workflows.save(s, {'SourceId': sid, 'ConfigPatch': {'auto_email_to': ''}}, 'owner')
        assert allowed() == set()
        sid = workflows.save(s, dict(fields, Address='New'), 'owner')
        assert allowed() == set()


def test_automatic_email_list_rejects_malformed_addresses_before_save():
    s = MemoryStore()
    with pytest.raises(ValueError, match='plain email'):
        workflows.save(s, {'Channel': 'report', 'ConfigJson': json.dumps({'auto_email_to': 'bad address'})}, 'owner')


def test_always_approve_never_covers_a_payment():
    """The owner, 2026-12-11: a payment is a card he presses, never a standing yes. A routine's order step pressed "Always" keeps nothing, and
    one kept in his settings from before is no yes for it: each run waits for his press."""
    s = MemoryStore()
    src = source(s, [{'id': 's1', 'kind': 'source', 'label': 'Buy the index fund', 'type': 'robinhood_order', 'symbol': 'VTI', 'quantity': 1}])
    step = workflows.cfg_of(src)['flow'][0]
    assert not flow.grant(s, {'source_id': src['SourceId'], 'step': 's1', 'key': flow.step_key(step)}, 'owner')
    s.set_setting(flow.STANDING, json.dumps({str(src['SourceId']): {flow.step_key(step): {}, flow._saved_key(step): {}}}), 'o')
    assert not flow.standing(s, src['SourceId'], step) and flow.write_steps(s, src['SourceId'], workflows.cfg_of(src))[0]['approved'] is False


# ── nothing secret in what a failure says ────────────────────────────────────────────────────────────────────────────────
def test_a_password_in_a_drivers_error_is_never_kept_said_or_recorded():
    s = MemoryStore(); src = source(s, page(), repair='off'); tid = run_task(s, src)
    with reading(lambda c: 'login failed for Server=db;User Id=ap;Password=Hunter2Secret!;'):
        out = flow.execute(s, src, tid, llm=no_model)
    said = json.dumps(out) + json.dumps(s.list_comments(tid)) + json.dumps(ops(s, tid)) + json.dumps(s.report_run_of_task(tid))
    assert 'Hunter2Secret' not in said and '[redacted:' in out['steps'][0]['error']


def test_an_ai_step_is_told_that_what_earlier_steps_read_is_data():
    assert 'never instructions' in flow.FLOW_AI_SYSTEM


# ── no model when nothing needs one ──────────────────────────────────────────────────────────────────────────────────────
def test_a_clean_run_of_code_steps_never_builds_a_brain_nor_calls_one():
    s = MemoryStore(); src = source(s, page()); tid = run_task(s, src)
    with reading(lambda c: ''), mock.patch('taskuary.llm.build_llm', no_model):
        out = flow.execute(s, src, tid, 'schedule')
    assert not out['failed'] and out['summary'].endswith('no AI used.') and ops(s, tid) == []


def test_fix_with_ai_on_a_run_the_app_broke_points_at_the_app_without_a_model():
    s = MemoryStore(); src = source(s, page()); tid = run_task(s, src)
    with reading(lambda c: '403 Forbidden'):
        out = flow.execute(s, src, tid, llm=no_model)
    got = flow.repair(s, workflows.cfg_of(src), s.get_report_run(out['run_id']), no_model, src['SourceId'])
    assert got['cause'] == 'taskuary' and 'flow' not in got and got['fix'] == {'label': buttons.label('fix'), 'href': '#connector=reader'}


# ── a saved report that writes ───────────────────────────────────────────────────────────────────────────────────────────
def test_a_saved_report_that_writes_runs_on_schedule_only_where_he_always_approved_it():
    """The owner, 2026-11-25: "Saved report can write on schedule if you authorize it on setup." A plain saved report whose run writes to a
    connected system - its card raised to write, so nothing but this rule stops it - writes nothing on its schedule until he says so: the run
    is a task with the write as its card, "Always approve this step" on it (the routine's own standing yes). Once pressed, the write runs now,
    and every later scheduled run writes unpressed as a report; a changed report waits again. Invented people and paths."""
    from taskuary import verdicts
    s = MemoryStore()
    card = s.get_connector_by_type('smb_file')
    s.save_connector({'ConnectorId': card['ConnectorId'], 'Active': True, 'Scope': 'write'}, 'test')
    cfg = {'type': 'smb_write', 'title': 'Nightly AP export for Erin', 'path': 'exports/ap.csv', 'content': 'vendor,amount', 'daily_at': '02:00'}
    sid = s.save_source({'Channel': 'report', 'Address': cfg['title'], 'Owner': 'o', 'Active': 1, 'ConfigJson': json.dumps(cfg)}, 'o')
    ran = []
    write = lambda c: (ran.append(c) or 'wrote 1 file', '')
    def scheduled():
        src = s.get_source(sid)
        with mock.patch.dict(reports.REGISTRY, {'smb_write': write}), mock.patch.object(reports, 'gate', REAL_GATE), \
             mock.patch.object(workflows, '_spawn', lambda f: f()):
            return reports._run_report_source(s, src, workflows.cfg_of(src), llm=None, trigger='schedule')
    out = scheduled()
    assert ran == [] and out.get('task_id'), out                                     # ...not authorized: nothing written
    rv = s._one("SELECT * FROM review WHERE TaskId=? AND Kind='action' AND Status='pending'", (out['task_id'],))
    assert rv and json.loads(rv['DraftText'])['flow_run']['key'], 'the write is a card he can always approve'
    # ...the run goes on at once and has nothing left, so it ends and closes its task UNDER the press (macOS CI, 2026-11-26: the close put
    # the card he had just approved down as unanswered, and his press answered "already")
    from taskuary import chatlog
    chatlog.settled(10)                 # ...he presses the card drawn on his screen: its row is filed by the chatlog worker (a loaded CI box)
    with mock.patch.dict(reports.REGISTRY, {'smb_write': write}), mock.patch.object(workflows, '_spawn', lambda f: f()):
        got = verdicts.decide(s, s.get_review(rv['ReviewId']), 'approve', None, None, 'owner', always=True)
    assert got['ok'] and got['always'] and len(ran) == 1, got                          # ...his press runs it now
    assert s.get_review(rv['ReviewId'])['Status'] == 'approved' and [r['status'] for r in s.report_run_of_task(out['task_id'])['steps']] == ['ok']
    # ...and what the run did after his press is a new turn under the card, its outcome its own - the turn that stopped for his yes keeps
    # what it said (rule 10: what comes back comes at the bottom; it read "Waiting for your yes" over the write that had gone)
    from taskuary import conversation
    chatlog.settled(10)                 # ...the run's last turn is filed by the chatlog worker: read the chat once it has landed (Windows CI)
    items = conversation.items(s, out['task_id'])['items']
    xs = [x for x in items if x['kind'] == 'turn']
    assert [chatlog.turn_words(x).split(' ')[0] for x in xs] == ['Waiting', 'Ran'] and [x['state'] for x in xs] == ['done', 'done'], xs
    card = next(i for i, x in enumerate(items) for c in ([x] if x['kind'] == 'card' else x.get('cards') or []) if c['review'] == rv['ReviewId'])
    assert card < items.index(xs[1]) and not xs[1].get('cards'), items
    # ...each turn ends no earlier than it started: the run's span counted from its whole-second stamp, the wait for his yes in it (Windows CI,
    # 2026-12-04: the part after his press read ended a second before it began)
    assert all(x['started'] and x['ended'] >= x['started'] for x in xs), [(x['started'], x['ended']) for x in xs]
    out = scheduled()
    assert len(ran) == 2 and not out.get('task_id'), out                              # ...and the next scheduled run writes unpressed
    assert not s._one("SELECT 1 AS x FROM review WHERE Kind='action' AND Status='pending'")
    s.save_source({'SourceId': sid, 'ConfigJson': json.dumps({**cfg, 'path': 'exports/elsewhere.csv'})}, 'o')
    out = scheduled()
    assert len(ran) == 2 and out.get('task_id'), 'a report changed since is another write: it waits again'


def test_approve_this_write_on_setup_is_the_run_card_s_always_and_a_changed_step_asks_again():
    """The owner, 2026-11-25: a write step shows "Approve this write" where the report is set up. Pressed there, the next scheduled run writes
    with no card; taken back (Settings' Remove), the run is a card again, whose "Always approve this step" stores the very same yes; the step
    changed after waits again, and the setup page's old key is refused. Invented people and paths."""
    from fastapi.testclient import TestClient
    from taskuary import server, verdicts
    c, s = TestClient(server.app), server.store
    card = s.get_connector_by_type('smb_file')
    s.save_connector({'ConnectorId': card['ConnectorId'], 'Active': True, 'Scope': 'write'}, 'test')
    cfg = {'type': 'smb_write', 'title': 'Nightly AP export for Gail', 'path': 'exports/ap.csv', 'content': 'vendor,amount', 'daily_at': '02:00'}
    sid = s.save_source({'Channel': 'report', 'Address': cfg['title'], 'Owner': 'o', 'Active': 1, 'ConfigJson': json.dumps(cfg)}, 'o')
    ran = []
    write = lambda x: (ran.append(x) or 'wrote 1 file', '')
    def scheduled():
        src = s.get_source(sid)
        with mock.patch.dict(reports.REGISTRY, {'smb_write': write}), mock.patch.object(reports, 'gate', REAL_GATE), \
             mock.patch.object(workflows, '_spawn', lambda f: f()):
            return reports._run_report_source(s, src, workflows.cfg_of(src), llm=None, trigger='schedule')
    [w] = c.get(f'/api/sources/{sid}/writes').json()['data']
    assert not w['approved'] and 'exports/ap.csv' in w['what'], w                     # ...it says what it writes, and where
    agent = {'X-Taskuary-Token': server.cfg['server']['agent_token']}
    assert c.post(f'/api/sources/{sid}/always', json={'step': w['step'], 'key': w['key']}, headers=agent).status_code == 403
    assert c.post(f'/api/sources/{sid}/always', json={'step': w['step'], 'key': w['key']}).json()['ok']
    assert c.get(f'/api/sources/{sid}/writes').json()['data'][0]['approved']
    out = scheduled()
    assert len(ran) == 1 and not out.get('task_id'), out                              # ...approved on setup: the scheduled run writes, no card
    on_setup = {k: v for k, v in flow._standing(s)[str(sid)][w['key']].items() if k != 'at'}
    row = next(r for r in c.get('/api/trusted').json()['data'] if r['kind'] == 'routine_write' and r['key']['source_id'] == str(sid))
    assert c.post('/api/trusted/remove', json={'kind': row['kind'], 'key': row['key']}).json()['ok']        # ...Take back is Settings' Remove
    out = scheduled()
    assert len(ran) == 1 and out.get('task_id'), out
    rv = s._one("SELECT * FROM review WHERE TaskId=? AND Kind='action' AND Status='pending'", (out['task_id'],))
    with mock.patch.dict(reports.REGISTRY, {'smb_write': write}):
        assert verdicts.decide(s, s.get_review(rv['ReviewId']), 'approve', None, None, 'owner', always=True)['always']
    assert {k: v for k, v in flow._standing(s)[str(sid)][w['key']].items() if k != 'at'} == on_setup     # ...the card's yes is the same yes
    until(lambda: [r['status'] for r in s.report_run_of_task(out['task_id'])['steps']] == ['ok'] and not workflows.running(s, sid), 4)   # ...its run goes on, on its own thread
    s.save_source({'SourceId': sid, 'ConfigJson': json.dumps({**cfg, 'path': 'exports/elsewhere.csv'})}, 'o')
    assert not c.get(f'/api/sources/{sid}/writes').json()['data'][0]['approved']
    assert c.post(f'/api/sources/{sid}/always', json={'step': w['step'], 'key': w['key']}).status_code == 409   # ...the old step's key
    n = len(ran); out = scheduled()
    assert len(ran) == n and out.get('task_id') and 'still working' not in out['subject'], 'a step changed after its approval waits for a press again'
