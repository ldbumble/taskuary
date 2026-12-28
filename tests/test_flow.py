"""A workflow as steps (flow.py): code runs every step it can, a model only where a step says AI.

The owner, 2026-10-18: "it just runs the same prompt over and over even if part of it should be deterministic ... at least we will
use ai the least". These pin the runner: a workflow with no AI step runs with no model at all; an `ai` step is one call answering in
the shape asked; only_if is the branch without a model; a failed step stops the run and says which; a write below the card's
authority waits on the owner's yes; a step test never writes; a repair is a proposal the owner keeps or not; and a workflow saved
before any of this still runs as the one agent prompt it always was. Everyone in here is invented.
"""
import json, os, sqlite3, tempfile
from unittest import mock

import pytest
from fastapi.testclient import TestClient

from taskuary import compose, flow, ingest, proposals, reports, server, workflows
from taskuary.store import MemoryStore


def no_model(*a, **k): raise AssertionError('a step with no AI in it never calls a model')


def answering(*replies, seen=None):
    """A fake brain that answers in order - and records what it was asked."""
    it = iter(replies)
    def llm(system, user, **_):
        if seen is not None: seen.append({'system': system, 'user': user})
        r = next(it)
        return r if isinstance(r, str) else json.dumps(r)
    return llm


@pytest.fixture
def db():
    """A small vendor-bill table, as a sqlite file - the deterministic read every test below can use."""
    d = tempfile.mkdtemp(); p = os.path.join(d, 'ap.db')
    cx = sqlite3.connect(p)
    cx.execute('CREATE TABLE bill (vendor TEXT, amount REAL, invoice TEXT)')
    cx.executemany('INSERT INTO bill VALUES (?,?,?)', [('Payworth', 1200, 'INV-1'), ('Payworth', 1200, 'INV-1'), ('Trainly', 80, 'T-9')])
    cx.commit(); cx.close()
    return p


def source(s, steps, **cfg):
    base = {'type': 'agent', 'access': 'write', 'title': 'Duplicate bill check', 'agent': 'assistant', 'flow': steps, **cfg}
    sid = s.save_source({'Channel': 'report', 'Address': base['title'], 'Owner': 'o', 'Active': 1, 'ConfigJson': json.dumps(base)}, 'o')
    return s.get_source(sid)


def run_task(s, src):
    return s.create_task({'Title': 'run', 'Kind': 'general', 'Status': 'open', 'Source': 'workflow', 'SourceRef': f"workflow:{src['SourceId']}"}, 'o')


def test_routine_can_switch_between_all_three_outcomes_without_changing_its_schedule():
    s = MemoryStore()
    src = source(s, [dict(id='s1', kind='agent', label='Check', prompt='Check totals')], daily_at='09:00')
    tid = run_task(s, src)
    for choice, label in [({'keep_open': True}, 'Keep open'),
                          ({'show_result': False}, 'Mark done and remove from Tasks'),
                          ({'show_result': True}, 'Mark done and keep in Tasks until read')]:
        card, error = workflows.change_of(s, tid, choice)
        assert not error, error
        assert next(r['now'] for r in card['rows'] if r['label'] == 'After success') == label
        flow.apply(s, src['SourceId'], card['flow'], 'owner', patch=card['patch'])
        saved = workflows.cfg_of(s.get_source(src['SourceId']))
        assert workflows.result_words(saved) == label
        assert saved['daily_at'] == '09:00'


@pytest.mark.parametrize('choice,result,visible', [
    (None, 'receipt', False), (None, 'information', True), (None, None, True),       # ...a reading that named no kind keeps the result
    (True, 'receipt', True), (False, 'information', False),
])
def test_agent_handoff_uses_routine_preference_before_automatic_result(choice, result, visible):
    s = MemoryStore()
    src = source(s, [dict(id='s1', kind='agent', label='Check', prompt='Check totals')], show_result=choice)
    tid = run_task(s, src)
    rid = s.add_report_run(src['SourceId'], dict(at='2026-01-01 08:00:00', type='flow', task_id=tid))
    s.set_report_run_steps(rid, [{'kind': 'agent', 'status': 'ok'}], False, None)
    verdict = dict(done=True, waiting=False, result=result, why='')
    with mock.patch('taskuary.llm.build_llm', return_value=object()), \
         mock.patch('taskuary.llm.ask_json', return_value=mock.Mock(data=verdict)), \
         mock.patch('taskuary.taskstate.at_work', return_value=False), \
         mock.patch('taskuary.taskstate.task_state', return_value=mock.Mock(key='agentdone')), \
         mock.patch('taskuary.taskstate.standing', return_value={}):
        workflows.settle_run(s, tid, 'Finished')
    assert s.get_task(tid)['Status'] == 'done'
    assert s.get_report_run(rid)['showResult'] is visible


def test_report_survives_session_cleanup_and_a_later_silent_run():
    from taskuary import processing_unread
    s = MemoryStore()
    src = source(s, [], prompt='Summarize the exceptions')
    tid = run_task(s, src)
    s.add_report_run(src['SourceId'], dict(at='2026-01-01 08:00:00', type='agent', task_id=tid))
    s.add_comment(tid, 'assistant', 'assistant_agent', 'Two exceptions')
    s.add_comment(tid, 'workflow', 'agent', workflows.TO_READ + '.')
    s.update_task(tid, {'Status': 'done'}, 'workflow')
    s.add_comment(tid, 'workflow', 'human', 'Stopped the agent - the task was closed from the chat.')
    assert processing_unread.finish_evidence(s, tid)['summary'] == 'Two exceptions'
    s.add_report_run(src['SourceId'], dict(at='2099-01-02 08:00:00', type='agent', task_id=tid))
    assert processing_unread.finish_evidence(s, tid) is None


@pytest.mark.parametrize('keep,show', [(True, True), (False, True), (False, False)])
def test_agent_success_can_wait_for_owner_or_close(keep, show):
    from taskuary import processing_unread
    s = MemoryStore()
    src = source(s, [], prompt='Research alternatives', keep_open=keep)
    tid = run_task(s, src)
    s.add_report_run(src['SourceId'], dict(at='2026-01-01 08:00:00', type='agent', task_id=tid))
    run = s.report_run_of_task(tid)
    s.add_comment(tid, 'assistant', 'assistant_agent', 'Three options')
    with mock.patch('taskuary.taskstate.at_work', return_value=False), \
         mock.patch('taskuary.taskstate.task_state', return_value=mock.Mock(key='agentdone')), \
         mock.patch('taskuary.taskstate.standing', return_value={}):
        workflows.close_run(s, tid, run, show)
    assert (s.get_task(tid)['Status'] == 'done') == (not keep)
    if not keep:
        assert s.report_run_of_task(tid)['showResult'] is show
        s.add_comment(tid, 'workflow', 'human', 'Session ended')
        assert bool(processing_unread.finish_evidence(s, tid)) == show


@pytest.mark.parametrize('done,waiting', [(True, False), (False, True), (False, False)])
def test_waiting_for_a_choice_is_neither_a_failure_nor_a_completed_run(done, waiting):
    s = MemoryStore()
    src = source(s, [], prompt='Prepare the selected option', show_result=False)
    tid = run_task(s, src)
    rid = s.add_report_run(src['SourceId'], dict(at='2026-01-01 08:00:00', type='agent', task_id=tid))
    verdict = dict(done=done, waiting=waiting, result='information', why='test verdict')
    with mock.patch('taskuary.llm.build_llm', return_value=object()), \
         mock.patch('taskuary.llm.ask_json', return_value=mock.Mock(data=verdict)) as judge, \
         mock.patch.object(workflows, 'close_run') as close:
        workflows.settle_run(s, tid, 'A turn ended')
    judge.assert_called_once()
    assert close.call_count == int(done)
    assert s.get_report_run(rid)['failed'] == (not done and not waiting)


def test_keep_open_applies_to_step_only_routines():
    s = MemoryStore()
    src = source(s, [dict(id='s1', kind='ai', label='Choices', prompt='List two options')], keep_open=True)
    tid = run_task(s, src)
    result = flow.execute(s, src, tid, llm=answering('April or May?'))
    assert not result['failed'] and s.get_task(tid)['Status'] == 'open'
    assert 'April or May?' in result['summary']


def read_dupes(db): return {'id': 's1', 'kind': 'source', 'label': 'Read AP bills', 'type': 'sqlite', 'db': db,
                            'query': 'SELECT vendor, invoice, COUNT(*) n FROM bill GROUP BY vendor, invoice HAVING n > 1'}


# ── back-compat ─────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_a_workflow_with_no_steps_is_the_one_agent_prompt_it_always_was():
    cfg = {'type': 'agent', 'access': 'write', 'title': 'Vendor sweep', 'prompt': 'Post the bills Erin Blake approved.', 'skill': 'ap-sweep'}
    assert flow.steps_of(cfg) == [{'id': 's1', 'kind': 'agent', 'label': 'Agent works it', 'prompt': cfg['prompt'], 'skill': 'ap-sweep'}]
    assert not flow.is_flow(cfg) and not flow.is_flow({**cfg, 'flow': [{'id': 's1', 'kind': 'agent', 'prompt': 'x'}]})
    assert flow.is_flow({**cfg, 'flow': [{'id': 's1', 'kind': 'task', 'title': 'x'}]})


def test_a_legacy_workflow_still_goes_straight_to_the_agent_with_its_brief():
    s = MemoryStore()
    src = source(s, None, prompt='Post the bills Erin Blake approved.')
    with mock.patch.object(workflows, '_spawn', lambda fn: fn()), mock.patch.object(ingest, '_auto_general') as gen, \
            mock.patch.object(flow, 'execute', side_effect=AssertionError('a prompt-only workflow never runs as steps')):
        out = workflows.run(s, src, trigger='manual')
    tid, brief = gen.call_args[0][1], gen.call_args[0][2]
    assert tid == out['task_id'] and not out['steps'] and 'OBJECTIVE: Post the bills Erin Blake approved.' in brief
    assert s.get_task(tid)['Summary'] == brief


def test_a_lone_saved_agent_step_reads_its_words_from_the_step():
    s = MemoryStore()
    src = source(s, [{'id': 's1', 'kind': 'agent', 'label': 'Agent', 'prompt': 'Reconcile the August payroll export.'}])
    assert workflows.definition(s, src)['objective'] == 'Reconcile the August payroll export.'


# ── the deterministic runner ────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize('choice', [True, False, None])
def test_successful_result_stays_until_read_only_when_requested(choice, tmp_path):
    from datetime import datetime
    from taskuary import processing_unread, funnel
    from taskuary.store import SQLiteStore
    s = SQLiteStore(str(tmp_path / 'routine.db'))
    now = datetime.now().isoformat(sep=' ', timespec='seconds')
    s.reconcile_processing_membership(fixed_now=now)
    s.activate_processing_reads(fixed_now=now, live_state=[])
    funnel.invalidate()
    funnel.forget_states()
    def unread():
        s.reconcile_processing_membership(fixed_now=now)
        funnel.invalidate()
        return [i for i in funnel.build(s, live_state=[])['items'] if i.get('tid') == tid]
    step = dict(id='s1', kind='ai', label='Findings', prompt='What happened?')
    src = source(s, [step], **({} if choice is None else {'show_result': choice}))
    tid = run_task(s, src)
    answer = 'Two retries.\n' + 'Details for the owner. ' * 20
    result = flow.execute(s, src, tid, llm=answering(answer))
    assert not result['failed'] and s.get_task(tid)['Status'] == 'done'
    evidence = processing_unread.finish_evidence(s, tid)
    if not choice:
        assert evidence is None and not unread()
        s.close()
        return
    assert evidence['summary'].startswith('Two retries.')
    assert flow.turn(s, tid, False)['text'] == answer.strip()
    [item] = unread()
    funnel.settle(s, item['key'], 'surfaced', 'owner', read=True)
    assert not unread()
    s.close()


def test_read_only_routine_in_own_chat_answers_once_per_owner_request_without_approval(db):
    from taskuary import general
    s = MemoryStore()
    src = source(s, [read_dupes(db), dict(id='s2', kind='ai', label='Report', prompt='Summarize {{s1}}')])
    tid = run_task(s, src)
    s.add_comment(tid, 'owner', general.USER_TYPE, 'can you run')
    seen = []
    with mock.patch.object(flow, '_llm', return_value=answering('Check INV-1', 'Another result', seen=seen)), \
         mock.patch.object(workflows, 'rerun_card', side_effect=AssertionError('unexpected approval')), \
         mock.patch.object(workflows, 'running', side_effect=AssertionError('chat should not block its own read')):
        first = workflows.read_now(s, tid, str(src['SourceId']))
        assert 'Check INV-1' in first and 'Payworth' in seen[0]['user']
        assert workflows.run_now(s, tid, src)['says'] == first
        assert len(seen) == 1
        s.add_comment(tid, 'owner', general.USER_TYPE, 'again please')
        assert 'Another result' in workflows.run_now(s, tid, src)['says']
    assert len(s.report_runs(src['SourceId'])) == 2
    assert not s._rows('SELECT * FROM review')


@pytest.mark.parametrize('failed', [True, False])
def test_a_cut_turn_settles_its_routine_as_a_finished_one_does(db, failed):
    "The loop audit, 2026-12-27: only a turn that ended by itself did - a run whose turn failed stayed a good run, and the run owed after it never started."
    from taskuary import turnend
    s = MemoryStore()
    src = source(s, None, prompt='Post the totals.')
    with mock.patch.object(workflows, '_spawn', lambda fn: fn()), mock.patch.object(ingest, '_auto_general'):
        tid = workflows.run(s, src, trigger='manual')['task_id']
        s.add_report_run(src['SourceId'], {'at': '2026-12-27 09:00:00', 'type': 'agent', 'title': 'Post the totals', 'failed': False, 'task_id': tid, 'steps': []})
        with mock.patch('taskuary.llm.ask_json', side_effect=AssertionError('a turn that failed is a fact, never judged')):
            turnend.cut(s, tid, 'sid', 'api', 'The AI is over its limit', failed=failed)
        r = s.report_runs(src['SourceId'], 1)[0]
        assert bool(r['failed']) is failed and (r['error'] == 'The AI is over its limit' or not failed)
        workflows.after_turn(s, tid, src['SourceId'], {})
        with mock.patch.object(workflows, 'run') as run, mock.patch.object(workflows, 'running', return_value=None):
            turnend.cut(s, tid, 'sid', 'api', 'stopped', failed=failed)
            run.assert_called_once()


def test_a_run_asked_for_in_its_own_busy_chat_starts_once_as_that_turn_ends(db):
    """The owner, 2026-12-25: "i need routines to never get stuck again". A routine that writes, asked for in its own chat, found its own agent at
    work: "still working", and nothing ever ran."""
    from taskuary import verdicts
    s = MemoryStore()
    src = source(s, [read_dupes(db), dict(id='s2', kind='agent', label='Post it', prompt='Post the totals.')])
    tid = run_task(s, src); rv = s.get_review(workflows.rerun_card(s, tid, src)['review'])
    held = {'busy': True, 'queued': False, 'task_id': tid, 'ref': 'TQ-1', 'sourceId': src['SourceId']}
    with mock.patch.object(server, '_rerun_report', return_value=held): proposals.execute(s, rv, 'owner')
    assert s.get_setting(f'{workflows.OWED}{tid}') == str(src['SourceId'])
    assert verdicts.in_words(workflows.after_turn(s, tid, src['SourceId'], held)).startswith('It starts by itself')
    with mock.patch.object(workflows, 'run') as run, mock.patch.object(workflows, 'running', return_value=None):
        assert workflows.start_owed(s, tid) and not workflows.start_owed(s, tid)
        run.assert_called_once()
        with mock.patch.object(workflows, '_spawn', lambda f: f()):
            workflows.after_turn(s, tid, src['SourceId'], held); workflows.resume_owed(s); workflows.resume_owed(s)
        assert run.call_count == 2                              # ...a restart in between: once
    with mock.patch.object(workflows, 'run') as run, mock.patch.object(workflows, 'running', return_value={'TaskId': tid}), mock.patch.object(workflows.time, 'sleep'):
        workflows.after_turn(s, tid, src['SourceId'], held); assert not workflows.start_owed(s, tid); run.assert_not_called()
        assert s.get_setting(f'{workflows.OWED}{tid}')          # ...kept for the turn's real end


def test_approved_read_in_own_chat_uses_saved_steps_and_returns_actual_answer(db):
    s = MemoryStore()
    src = source(s, [read_dupes(db), dict(id='s2', kind='ai', label='Report', prompt='Summarize {{s1}}')])
    tid = run_task(s, src)
    rv = s.get_review(workflows.rerun_card(s, tid, src)['review'])
    seen = []
    with mock.patch.object(flow, '_llm', return_value=answering('Check INV-1', seen=seen)), \
         mock.patch.object(server, '_rerun_report', side_effect=AssertionError('restarted its own chat')):
        receipt = proposals.execute(s, rv, 'owner')
    assert 'Payworth' in seen[0]['user']
    assert receipt['result'] == 'Check INV-1' and not receipt['queued']
    assert receipt['run_id'] == s.report_run_of_task(tid)['runId']
    assert s.get_task(tid)['Status'] == 'open' and not workflows.at_work(tid)
    assert flow.turn(s, tid, False)['text'] == 'Check INV-1'
    assert s._one("SELECT State FROM chatlog WHERE TaskId=? AND Kind='turn' ORDER BY Id DESC LIMIT 1", (tid,))['State'] == 'done'


def test_rerun_does_not_bypass_writes_or_report_busy_as_success():
    s = MemoryStore()
    src = source(s, [dict(id='s1', kind='task', title='Open work')])
    tid = run_task(s, src)
    rv = s.get_review(workflows.rerun_card(s, tid, src)['review'])
    with mock.patch.object(server, '_rerun_report', return_value={'busy': True, 'ref': 'TQ-1234'}):
        with pytest.raises(RuntimeError, match='did not start'):
            proposals.execute(s, rv, 'owner')
    assert not s.report_run_of_task(tid)


def test_steps_with_no_ai_run_without_any_model_and_every_step_is_recorded(db):
    s = MemoryStore()
    src = source(s, [read_dupes(db),
                     {'id': 's2', 'kind': 'task', 'label': 'Open a task', 'title': 'Duplicate bills: {{s1.rows}} pair',
                      'summary': 'Found:\n{{s1}}', 'only_if': {'step': 's1', 'is': 'rows'}}])
    tid = run_task(s, src)
    out = flow.execute(s, src, tid, 'manual', llm=no_model)
    [a, b] = out['steps']
    assert (a['status'], a['rows'], b['status']) == ('ok', 1, 'ok') and 'Payworth' in a['body']
    made = s.get_task(b['task_id'])
    assert made['Title'] == 'Duplicate bills: 1 pair' and 'INV-1' in made['Summary']
    assert (made['Source'], made['SourceRef'], made['ParentId']) == ('workflow', f"workflow:{src['SourceId']}", tid)
    assert out['summary'].startswith('Ran 2 steps in') and 'no AI used' in out['summary']
    assert s.get_task(tid)['Status'] == 'done'                                  # nothing waits on the owner
    run = s.report_run_of_task(tid)
    assert run['type'] == 'flow' and [x['status'] for x in run['steps']] == ['ok', 'ok'] and not run['failed']
    said = [c['Body'] for c in s.list_comments(tid)]
    assert any(x.startswith('Step 1/2 Read AP bills:') for x in said) and any(x.startswith('Step 2/2 Open a task: TQ-') for x in said)
    assert json.loads(s.get_setting(f"report_last_run:{src['SourceId']}"))['steps'][0]['rows'] == 1


def mailer(sent):
    "outbound.send_out as a fixture outbox: what would have left is kept in `sent`."
    def send(store, channel, to, subject, body, cc=None, **_):
        sent.append({'channel': channel, 'to': list(to) if isinstance(to, (list, tuple)) else [to], 'cc': list(cc or []), 'subject': subject, 'body': body})
        return {'channel': channel, 'to': sent[-1]['to'], 'cc': sent[-1]['cc']}
    return mock.patch('taskuary.outbound.send_out', side_effect=send)


def test_a_routines_email_goes_from_its_run_task_and_opens_nothing_else(db):
    """The owner, 2026-11-17: "routines should send on their own too". A draft step went through outbox.compose, which opened a second task
    holding a card that waited for his yes - so a routine's email never went. It is the run task's own letter (slots.draft), sent at once."""
    from taskuary import outbound, taskstate
    s = MemoryStore()
    steps = [read_dupes(db), {'id': 's2', 'kind': 'ai', 'label': 'Sum up', 'prompt': 'Summarise {{s1}}', 'output': 'text'},
             {'id': 's3', 'kind': 'draft', 'label': 'Email Gail', 'to': 'gail@northwind.example', 'about': 'This week: {{s2}}', 'subject': 'Duplicate bills'}]
    src = source(s, steps, auto_email_to='gail@northwind.example'); tid = run_task(s, src); sent = []
    with mailer(sent), mock.patch.object(outbound, 'send_block', return_value=''), mock.patch('taskuary.learning.learn_from'):
        workflows._STARTING.add(tid)                                                # the run has its task, as workflows.run marks it
        try: out = flow.execute(s, src, tid, 'manual', llm=answering('One duplicate: Payworth INV-1.', 'Hi Gail, one duplicate this week: Payworth INV-1. Alex'))
        finally: workflows._STARTING.discard(tid)
    assert [m['to'] for m in sent] == [['gail@northwind.example']] and 'Payworth INV-1' in sent[0]['body'] and sent[0]['subject'] == 'Duplicate bills'
    assert [t['TaskId'] for t in s.list_tasks()] == [tid]                              # no second task
    assert s._rows("SELECT * FROM review WHERE Status='pending'") == []                # and no card waiting for a yes
    assert out['steps'][2]['head'] == 'sent to gail@northwind.example' and not out['failed']
    assert any(c['Body'].startswith('Step 3/3 Email Gail: sent to gail@northwind.example') for c in s.list_comments(tid))
    assert taskstate.closed_why(s, s.get_task(tid)).startswith('Closed by the routine: Ran 3 steps')
    assert not any('Mark done' in c['Body'] for c in s.list_comments(tid))          # ...never told to close what closes itself


def test_a_routines_email_that_did_not_go_waits_on_the_run_task(db):
    # ...one whose address an earlier step read is not fixed at setup, so it waits for his Send - on the run task, which stays open
    from taskuary import outbound
    s = MemoryStore()
    steps = [{'id': 's1', 'kind': 'ai', 'label': 'Who', 'prompt': 'who?', 'output': 'fields', 'fields': ['email']},
             {'id': 's2', 'kind': 'draft', 'label': 'Email them', 'to': '{{s1.fields.email}}', 'about': 'the bills', 'subject': 'Bills'}]
    src = source(s, steps); tid = run_task(s, src); sent = []
    with mailer(sent), mock.patch.object(outbound, 'send_block', return_value=''):
        out = flow.execute(s, src, tid, 'manual', llm=answering({'email': 'erin@northwind.example'}, 'Hi Erin, the bills. Alex'))
    [rv] = s._rows("SELECT * FROM review WHERE Status='pending'")
    assert sent == [] and rv['TaskId'] == tid and [t['TaskId'] for t in s.list_tasks()] == [tid]
    assert out['steps'][1]['head'] == 'draft for erin@northwind.example - waiting for your Send' and s.get_task(tid)['Status'] != 'done'
    assert out['summary'].endswith('1 email waits for your Send.'), out['summary']          # ...and the run's outcome says what it left him


def test_a_token_that_names_nothing_is_left_visible_and_said():
    ctx = flow.context({'inputs': {'site': 'North'}}, 'schedule')
    warns = []
    assert flow.render({'q': ['{{inputs.site}} on {{run.trigger}}', '{{s9.head}}']}, ctx, warns) == {'q': ['North on schedule', '{{s9.head}}']}
    assert warns == ['{{s9.head}} names nothing - left as written']


def test_a_text_steps_answer_is_its_text_and_a_draft_from_nothing_is_never_written(db):
    # the visual audit, 2026-11-13: a Friday status routine drafted "Weekly status ... from {{s2.answer}}" off a text step, the token named
    # nothing, and the email to Erin Blake held the model's apology for the unfilled placeholder - on the rail as "ready to send"
    s = MemoryStore()
    steps = [read_dupes(db), {'id': 's2', 'kind': 'ai', 'label': 'Write it', 'prompt': 'Summarise {{s1}}', 'output': 'text'},
             {'id': 's3', 'kind': 'draft', 'label': 'Tell Erin', 'to': 'erin@northwind.example', 'about': 'Status: {{s2.answer}}'}]
    src = source(s, steps)
    # ...and the email is the words its AI step wrote, as the step lays them out - one model call, no second writer redrafting them
    with mock.patch('taskuary.slots.routine_sends', return_value={}):
        out = flow.execute(s, src, tid := run_task(s, src), llm=answering('One duplicate: Payworth INV-1.'))
    assert out['steps'][2]['status'] == 'ok', out['steps'][2]
    [rv] = s._rows("SELECT * FROM review WHERE Status='pending'")
    assert rv['TaskId'] == tid and rv['DraftText'] == 'Status: One duplicate: Payworth INV-1.'
    assert json.loads(rv['Deliver'])['subject'] == 'Duplicate bill check'          # no subject set: the routine's own title
    # ...and a token that still names nothing stops the draft step, said where it happened - never an email written around the hole
    ctx = flow.context({'title': 'Weekly'}, 'manual', None)
    rec = flow.run_step(s, {'id': 's3', 'kind': 'draft', 'label': 'Tell Erin', 'to': 'erin@northwind.example', 'about': '{{s9.why}}'}, ctx, None, task_id=7)
    assert rec['status'] == 'failed' and '{{s9.why}}' in rec['error']


def test_a_step_may_be_named_by_its_label(db):
    s = MemoryStore()
    src = source(s, [read_dupes(db), {'id': 's2', 'kind': 'task', 'label': 'T', 'title': '{{read ap bills.rows}} found'}])
    out = flow.execute(s, src, run_task(s, src), llm=no_model)
    assert s.get_task(out['steps'][1]['task_id'])['Title'] == '1 found'


def test_only_if_skips_on_the_ai_answer_and_the_ai_step_is_one_call_in_the_shape_asked(db):
    s, seen = MemoryStore(), []
    steps = [read_dupes(db),
             {'id': 's2', 'kind': 'ai', 'label': 'Real duplicates?', 'prompt': 'Are these real duplicates?\n{{s1}}', 'output': 'yes_no'},
             {'id': 's3', 'kind': 'task', 'label': 'Tell finance', 'title': 'Duplicates: {{s2.why}}', 'only_if': {'step': 's2', 'is': 'yes'}}]
    src = source(s, steps)
    out = flow.execute(s, src, run_task(s, src), llm=answering({'answer': False, 'why': 'a reissued invoice'}, seen=seen))
    assert [x['status'] for x in out['steps']] == ['ok', 'ok', 'skipped'] and out['steps'][1]['answer'] is False
    assert len(seen) == 1 and seen[0]['system'] == flow.FLOW_AI_SYSTEM and 'Payworth' in seen[0]['user'] and '"answer": true or false' in seen[0]['user']
    assert '1 with AI' in out['summary']
    out = flow.execute(s, src, run_task(s, src), llm=answering('{"answer": true, "why": "same invoice twice"}'))
    assert out['steps'][2]['status'] == 'ok' and s.get_task(out['steps'][2]['task_id'])['Title'] == 'Duplicates: same invoice twice'


def test_a_scheduled_ai_step_that_reads_what_its_last_run_read_asks_nothing():
    """The owner, 2026-11-11: "if nothing changed in raw stuff ... just run it on changes". The answer is kept per routine and step."""
    s, calls = MemoryStore(), []
    def brain(system, user, **k): calls.append(user); return '{"answer": true, "why": "two bills match"}'
    src = source(s, [{'id': 's1', 'kind': 'ai', 'label': 'Judge', 'prompt': 'Are these duplicates?', 'output': 'yes_no'}])
    go = lambda trigger='schedule', src=src: flow.execute(s, src, run_task(s, src), trigger=trigger, llm=brain)['steps'][0]
    first, again = go(), go()
    assert len(calls) == 1 and again['answer'] is True and again['why'] == first['why']          # the same words: its answer, no call
    go('manual'); assert len(calls) == 2                                                            # Run now is the owner asking
    other = source(s, [{'id': 's1', 'kind': 'ai', 'label': 'Judge', 'prompt': 'Are these three duplicates?', 'output': 'yes_no'}], title='Other check')
    go(src=other); assert len(calls) == 3                                                           # other words are asked


def test_an_ai_answer_out_of_shape_or_empty_fails_the_step():
    s = MemoryStore()
    for reply, words in (('', 'empty'), ('maybe?', 'shape'), ('{"answer": "perhaps"}', 'yes or no')):
        src = source(s, [{'id': 's1', 'kind': 'ai', 'label': 'Judge', 'prompt': 'judge', 'output': 'yes_no'}])
        out = flow.execute(s, src, run_task(s, src), llm=answering(reply))
        assert out['failed'] and words in out['steps'][0]['error']
    src = source(s, [{'id': 's1', 'kind': 'ai', 'label': 'Pull', 'prompt': 'p', 'output': 'fields', 'fields': ['vendor', 'amount']}])
    assert 'left out amount' in flow.execute(s, src, run_task(s, src), llm=answering({'vendor': 'Payworth'}))['steps'][0]['error']
    out = flow.execute(s, src, run_task(s, src), llm=answering({'vendor': 'Payworth', 'amount': 1200}))
    assert out['steps'][0]['fields'] == {'vendor': 'Payworth', 'amount': 1200}


def test_a_failed_step_stops_the_run_and_the_run_says_which(db):
    s = MemoryStore()
    src = source(s, [{**read_dupes(db), 'query': 'SELECT * FROM no_such_table'},
                     {'id': 's2', 'kind': 'task', 'label': 'Never', 'title': 'never'}])
    tid = run_task(s, src)
    out = flow.execute(s, src, tid, llm=no_model)
    assert [x['status'] for x in out['steps']] == ['failed'] and 'no such table' in out['steps'][0]['error']
    run = s.report_run_of_task(tid)
    assert run['failed'] and run['error'].startswith('step 1 Read AP bills: ') and s.get_task(tid)['Status'] == 'open'
    assert s.list_comments(tid)[-1]['Body'].startswith('Step 1 failed: ')


def test_a_write_below_the_cards_authority_waits_for_the_owners_yes():
    s = MemoryStore()
    card = s.get_connector_by_type('smb_file')
    s.save_connector({'ConnectorId': card['ConnectorId'], 'Active': True, 'Scope': 'read'}, 'test')
    src = source(s, [{'id': 's1', 'kind': 'source', 'label': 'File the export', 'type': 'smb_write', 'path': 'exports/ap.csv', 'content': 'x'},
                     {'id': 's2', 'kind': 'task', 'label': 'After', 'title': 'after'}])
    tid = run_task(s, src)
    out = flow.execute(s, src, tid, llm=no_model)
    [r] = out['steps']
    assert (r['status'], out['waiting'], out['failed']) == ('waiting', True, False)
    rv = s._one('SELECT * FROM review WHERE ReviewId=?', (r['review_id'],))
    p = json.loads(rv['DraftText'])
    assert (rv['TaskId'], p['action'], p['type'], p['path']) == (tid, 'run_tool', 'smb_write', 'exports/ap.csv')
    assert 'step File the export' in p['why'] and out['summary'].startswith('Waiting for your yes on step 1')
    assert s.get_task(tid)['Status'] == 'open'
    # ...said in words: what it writes and on which connection - not "one query/script through a tool connection" (walk 2026-10-21)
    assert rv['Reason'].startswith(f"the workflow asks to write exports/ap.csv on {card['Name']}") and 'query/script' not in rv['Reason']


def test_the_last_agent_step_gets_what_the_steps_above_found(db):
    s = MemoryStore()
    src = source(s, [read_dupes(db), {'id': 's2', 'kind': 'agent', 'label': 'Fix them', 'prompt': 'Void the second copy of each pair.'}])
    tid = run_task(s, src)
    with mock.patch.object(ingest, '_auto_general') as gen: out = flow.execute(s, src, tid, llm=no_model)
    brief = gen.call_args[0][2]
    assert 'OBJECTIVE: Void the second copy of each pair.' in brief and '"done_so_far"' in brief and 'Payworth' in brief
    assert out['steps'][-1]['kind'] == 'agent' and s.get_task(tid)['Status'] == 'open'


def test_a_run_now_of_a_flow_makes_its_task_then_walks_the_steps(db):
    s = MemoryStore()
    src = source(s, [read_dupes(db)])
    with mock.patch.object(workflows, '_spawn', lambda fn: fn()), mock.patch.object(ingest, '_auto_general', side_effect=AssertionError('no agent')), \
            mock.patch('taskuary.llm.build_llm', side_effect=AssertionError('no model either')):
        out = workflows.run(s, src, trigger='manual')
    t = s.get_task(out['task_id'])
    assert out['steps'] and t['Summary'].startswith('WORKFLOW RUN: Duplicate bill check') and '1. Read/write a system - Read AP bills' in t['Summary']
    assert workflows.of_task(s, t)['steps'][0]['status'] == 'ok' and t['Status'] == 'done'
    assert reports_rows(s) == []


def test_a_run_of_steps_alone_names_no_agent_and_one_that_hands_off_still_does(db):
    s = MemoryStore()
    code, handed = source(s, [read_dupes(db)]), source(s, [read_dupes(db), {'id': 's2', 'kind': 'agent', 'label': 'Fix them', 'prompt': 'Void it.'}])
    wf = workflows.of_task(s, s.get_task(run_task(s, code)))
    assert wf['by_code'] is True and wf['runs_on'] == ''                         # nothing runs it on an agent, so none is named
    assert 'by_code' not in workflows.of_task(s, s.get_task(run_task(s, handed)))


def reports_rows(s): return s._rows("SELECT * FROM message WHERE Channel='report'")


# ── validation ──────────────────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize('steps, says', [
    ([], 'no steps'),
    ([{'id': 's1', 'kind': 'agent', 'prompt': 'x'}, {'id': 's2', 'kind': 'task', 'title': 't'}], 'always the last'),
    ([{'id': 's1', 'kind': 'task', 'title': 't'}, {'id': 's1', 'kind': 'task', 'title': 't'}], 'two steps'),
    ([{'id': 's1', 'kind': 'task', 'title': '{{s2.head}}'}, {'id': 's2', 'kind': 'task', 'title': 't'}], 'not a step before it'),
    ([{'id': 's1', 'kind': 'task', 'title': 't', 'only_if': {'step': 's1', 'is': 'yes'}}], 'must name a step before it'),
    ([{'id': 's1', 'kind': 'source', 'type': 'sqlite', 'db': 'x.db'}], 'no query'),
    ([{'id': 's1', 'kind': 'ai', 'prompt': 'p', 'output': 'fields'}], 'name the fields'),
    ([{'id': 's1', 'kind': 'nope'}], 'unknown kind'),
])
def test_a_broken_list_is_refused_with_what_to_change(steps, says):
    ok, why = flow.validate(MemoryStore(), steps)
    assert not ok and says in why


def test_a_broken_flow_cannot_be_saved():
    s = MemoryStore()
    with mock.patch.object(server, 'store', s):
        bad = TestClient(server.app).post('/api/sources', json={'Channel': 'report', 'Address': 'X', 'ConfigJson': json.dumps(
            {'type': 'agent', 'access': 'write', 'title': 'X', 'flow': [{'id': 's1', 'kind': 'task'}]})})
        good = TestClient(server.app).post('/api/sources', json={'Channel': 'report', 'Address': 'X', 'ConfigJson': json.dumps(
            {'type': 'agent', 'access': 'write', 'title': 'X', 'flow': [{'id': 's1', 'kind': 'task', 'title': 'Weekly check'}]})})
    assert bad.status_code == 422 and 'the task has no title' in bad.json()['detail']
    assert good.status_code == 200


def test_a_new_workflow_waits_for_its_next_slot_and_a_new_report_still_runs_at_once():
    """A weekly workflow saved on a Wednesday ran on the next tick, beside "Saved - runs Mon at 08:00", and again beside its
    own Save & run now: two laptop tasks and two approvals (walk 2026-10-21). A report keeps its first run straight away."""
    s = MemoryStore()
    every_midnight = {'cron': '0 0 * * *'}           # its last slot is always already behind us
    with mock.patch.object(server, 'store', s):
        c = TestClient(server.app)
        wf = c.post('/api/sources', json={'Channel': 'report', 'Address': 'Weekly', 'ConfigJson': json.dumps(
            {'type': 'agent', 'access': 'write', 'title': 'Weekly', 'prompt': 'draft the summary', **every_midnight})}).json()['sourceId']
        rp = c.post('/api/sources', json={'Channel': 'report', 'Address': 'Read', 'ConfigJson': json.dumps(
            {'type': 'taskuary', 'title': 'Read', **every_midnight})}).json()['sourceId']
        edited = c.post('/api/sources', json={'SourceId': wf, 'Address': 'Weekly (renamed)'}).json()['sourceId']
    src = s.get_source(wf)
    assert src['LastPolledAt'] and not reports.is_due(workflows.cfg_of(src), src['LastPolledAt'])
    assert s.get_source(rp)['LastPolledAt'] is None and reports.is_due({'type': 'taskuary', **every_midnight}, None)
    assert edited == wf


# ── test this step ──────────────────────────────────────────────────────────────────────────────────────────────────────
def test_testing_a_step_reads_for_real_and_never_writes(db):
    s = MemoryStore()
    steps = [read_dupes(db), {'id': 's2', 'kind': 'task', 'label': 'Tell finance', 'title': 'Duplicate pair: {{s1.rows}}'},
             {'id': 's3', 'kind': 'draft', 'label': 'Email Gail', 'to': 'gail@northwind.example', 'about': '{{s1}}'},
             {'id': 's4', 'kind': 'agent', 'label': 'Agent', 'prompt': 'Void them.'}]
    with mock.patch.object(server, 'store', s), mock.patch.object(server, '_llm', return_value=no_model):
        c = TestClient(server.app)
        first = c.post('/api/workflows/step-test', json={'flow': steps, 'index': 0}).json()
        outs = {'s1': first}
        task = c.post('/api/workflows/step-test', json={'flow': steps, 'index': 1, 'outputs': outs}).json()
        draft = c.post('/api/workflows/step-test', json={'flow': steps, 'index': 2, 'outputs': outs}).json()
        agent = c.post('/api/workflows/step-test', json={'flow': steps, 'index': 3, 'outputs': outs}).json()
    assert (first['status'], first['rows']) == ('ok', 1)
    assert task['status'] == 'dry' and task['head'] == "would open a task 'Duplicate pair: 1'"
    assert draft['status'] == 'dry' and draft['head'] == 'would draft for gail@northwind.example'
    assert agent['status'] == 'dry' and 'OBJECTIVE: Void them.' in agent['body'] and 'done_so_far' in agent['body']
    assert s.list_tasks() == [] and s._rows('SELECT * FROM review') == []


def test_testing_a_write_step_dry_runs_it():
    s = MemoryStore()
    card = s.get_connector_by_type('smb_file')
    s.save_connector({'ConnectorId': card['ConnectorId'], 'Active': True, 'Scope': 'admin'}, 'test')
    steps = [{'id': 's1', 'kind': 'source', 'label': 'Put', 'type': 'smb_write', 'path': 'out/{{run.date}}.csv'}]
    with mock.patch.object(server, 'store', s):
        r = TestClient(server.app).post('/api/workflows/step-test', json={'flow': steps, 'index': 0}).json()
    # ...and says it would wait: a write to a connected system waits for his press, whatever the card's Authority (the owner, 2026-11-25)
    assert r['status'] == 'dry' and r['head'] == 'would wait for your yes: smb_write' and '"path": "out/20' in r['body']


# ── repair: a workflow is a goal ────────────────────────────────────────────────────────────────────────────────────────
OLD_PAGE, NEW_PAGE = 'https://vendor.example/prices', 'https://vendor.example/catalog/prices'


def page_flow(**cfg):
    return [{'id': 's1', 'kind': 'source', 'label': 'Read the price page', 'type': 'reader', 'url': OLD_PAGE},
            {'id': 's2', 'kind': 'task', 'label': 'File the prices', 'title': 'Prices: {{s1.head}}'}]


@pytest.fixture
def site():
    """A vendor's price page that moved: the old address now fails, the new one reads."""
    def read(cfg):
        if cfg.get('url') != NEW_PAGE: raise RuntimeError('404: the page has no price table any more')
        return '3 rows', '{"item": "Badge", "price": 4}'
    with mock.patch.dict(reports.REGISTRY, {'reader': read}), mock.patch.object(reports, 'gate', lambda *a: None): yield


def fixed(**more):
    return [{'id': 's1', 'kind': 'source', 'label': 'Read the price page', 'type': 'reader', 'url': NEW_PAGE},
            {'id': 's2', 'kind': 'task', 'label': 'File the prices', 'title': 'Prices: {{s1.head}}', **more}]


def test_a_site_that_changed_its_layout_is_repaired_by_itself_and_the_run_completes(site):
    s, seen = MemoryStore(), []
    src = source(s, page_flow(), goal='File this week\'s vendor prices as a task for the owner.')
    tid = run_task(s, src)
    out = flow.execute(s, src, tid, 'schedule', llm=answering({'same_goal': True, 'size': 'small', 'flow': fixed(), 'why': 'the page moved'}, seen=seen))
    asked = json.loads(seen[0]['user'])
    assert asked['goal'].startswith("File this week's") and asked['error'].startswith('404') and 'untrusted_data' in asked
    assert [r['status'] for r in out['steps']] == ['repaired', 'ok', 'ok'] and not out['failed']
    assert workflows.cfg_of(s.get_source(src['SourceId']))['flow'] == fixed() and s.get_task(tid)['Status'] == 'done'
    [rp] = s.report_run_of_task(tid)['repairs']
    assert rp['error'].startswith('404') and rp['why'] == 'the page moved' and rp['was'] == page_flow()
    assert any(c['Body'].startswith('Fixed itself: 404') and c['Actor'] == 'taskuary' for c in s.list_comments(tid))
    assert s._rows("SELECT * FROM review WHERE TaskId=?", (tid,)) == []
    # no Take it back (the owner, 2026-10-19): the repair is a record, and its steps are changed back in the editor like any step
    with mock.patch.object(server, 'store', s):
        assert TestClient(server.app).post(f"/api/workflows/{src['SourceId']}/undo-repair", json={'run_id': out['run_id']}).status_code in (404, 405)


def test_a_repair_that_adds_a_recipient_waits_for_the_owner(site):
    s = MemoryStore()
    steps = [*page_flow()[:1], {'id': 's2', 'kind': 'draft', 'label': 'Email Gail', 'to': 'gmoreno@northwind.example', 'about': '{{s1}}'}]
    src = source(s, steps)
    new = [fixed()[0], {**steps[1], 'to': 'gmoreno@northwind.example, buyer@vendor.example'}]
    tid = run_task(s, src)
    out = flow.execute(s, src, tid, 'schedule', llm=answering({'same_goal': True, 'size': 'small', 'flow': new, 'why': 'page moved'}))
    assert out['failed'] and workflows.cfg_of(s.get_source(src['SourceId']))['flow'] == steps
    p = json.loads(s._one("SELECT * FROM review WHERE TaskId=? AND Kind='action'", (tid,))['DraftText'])
    assert p['action'] == 'repair_workflow' and 'buyer@vendor.example' in p['why']


def test_a_repair_that_changes_the_goal_waits_for_the_owner(site):
    s = MemoryStore()
    src = source(s, page_flow())
    tid = run_task(s, src)
    out = flow.execute(s, src, tid, 'schedule', llm=answering({'same_goal': False, 'size': 'small', 'flow': fixed(), 'why': 'a different page'}))
    assert out['failed'] and workflows.cfg_of(s.get_source(src['SourceId']))['flow'] == page_flow()
    p = json.loads(s._one("SELECT * FROM review WHERE TaskId=? AND Kind='action'", (tid,))['DraftText'])
    assert 'it would change the goal' in p['why']
    with mock.patch.object(workflows, '_spawn', lambda f: None):                            # the run going on is pinned below
        proposals.execute(s, {'ReviewId': 0, 'TaskId': tid, 'DraftText': json.dumps(p)})      # the owner's yes keeps it
        assert workflows.cfg_of(s.get_source(src['SourceId']))['flow'] == fixed()
        with pytest.raises(RuntimeError, match='do not hold'):                              # a list that does not hold is never saved
            proposals.execute(s, {'ReviewId': 0, 'TaskId': tid, 'DraftText': json.dumps(workflows.change_card({**p, 'was': fixed(), 'flow': [{'id': 's1', 'kind': 'task'}]}))})


def test_repairs_stop_at_the_cap_and_never_loop(site):
    s = MemoryStore()
    src = source(s, page_flow())
    still = lambda n: [{**page_flow()[0], 'url': f'https://vendor.example/try{n}'}, page_flow()[1]]
    llm = answering(*[{'same_goal': True, 'size': 'small', 'flow': still(n), 'why': f'try {n}'} for n in range(5)])
    tid = run_task(s, src)
    out = flow.execute(s, src, tid, 'schedule', llm=llm)
    assert out['failed'] and len(out['repairs']) == flow.MAX_REPAIRS
    assert [r['status'] for r in out['steps']] == ['repaired', 'repaired', 'failed']
    assert any(c['Body'].startswith(f'Stopped after {flow.MAX_REPAIRS} repairs') for c in s.list_comments(tid))


def test_repair_off_just_stops_and_propose_always_asks(site):
    s = MemoryStore()
    src = source(s, page_flow(), repair='off')
    assert flow.execute(s, src, run_task(s, src), llm=no_model)['failed']
    src = source(s, page_flow(), repair='propose')
    tid = run_task(s, src)
    flow.execute(s, src, tid, llm=answering({'same_goal': True, 'size': 'small', 'flow': fixed(), 'why': 'moved'}))
    assert 'repairs wait on you' in json.loads(s._one("SELECT * FROM review WHERE TaskId=?", (tid,))['DraftText'])['why']


def test_the_gate_reads_the_steps_not_the_models_word():
    old = page_flow()
    assert flow.targets(fixed()) == flow.targets(old)                                         # a moved URL reaches nothing new
    assert flow.targets(fixed(assignee='ap')) - flow.targets(old) == {'task:ap'}
    put = {'id': 's3', 'kind': 'source', 'type': 'smb_write', 'path': 'Prices/now.csv'}
    assert any(t.startswith('write:') for t in flow.targets([*old, put]) - flow.targets(old))
    assert flow.targets([*old, {**put, 'path': 'Elsewhere/now.csv'}]) != flow.targets([*old, put])


def test_fix_with_ai_returns_a_diff_and_saves_nothing(db):
    s = MemoryStore()
    src = source(s, [{**read_dupes(db), 'query': 'SELECT * FROM bills'}], repair='off')
    out = flow.execute(s, src, run_task(s, src), llm=no_model)
    good = [{**read_dupes(db), 'query': 'SELECT * FROM bill'}]
    with mock.patch.object(server, 'store', s), mock.patch.object(server, '_llm', return_value=answering({'flow': good, 'why': 'bill', 'same_goal': True, 'size': 'small'})):
        r = TestClient(server.app).post(f"/api/workflows/{src['SourceId']}/repair", json={'run_id': out['run_id']}).json()
    assert r['flow'] == good and r['auto_ok'] and r['diff'][0]['keys'] == [{'key': 'query', 'was': 'SELECT * FROM bills', 'now': 'SELECT * FROM bill'}]
    assert workflows.cfg_of(s.get_source(src['SourceId']))['flow'][0]['query'] == 'SELECT * FROM bills'


# ── the composer writes the steps ───────────────────────────────────────────────────────────────────────────────────────
def test_the_composer_drafts_a_valid_flow_and_refuses_one_that_does_not_hold():
    s = MemoryStore(); s.upsert_agent('assistant', 'assistant', 'general', '{}')
    steps = [{'id': 's1', 'kind': 'source', 'label': 'Open tasks', 'type': 'taskuary', 'card': 'work'},
             {'id': 's2', 'kind': 'ai', 'label': 'Anything stuck?', 'prompt': 'Is anything stuck?\n{{s1}}', 'output': 'yes_no'},
             {'id': 's3', 'kind': 'task', 'label': 'Chase', 'title': 'Stuck work: {{s2.why}}', 'only_if': {'step': 's2', 'is': 'yes'}}]
    seen = []
    def llm(system, user, **_):
        seen.append(json.loads(user))
        return json.dumps({'config': {'type': 'agent', 'title': 'Stuck work check', 'agent': 'assistant', 'flow': steps, 'repair': 'propose', 'show_result': True}})
    out = compose.compose_workflow(s, 'every morning, open a task if work is stuck', llm)
    assert out['config']['show_result'] is True and 'show_result' in compose.WORKFLOW_SYSTEM
    assert out['config']['flow'] == steps and out['config']['repair'] == 'propose' and 'prompt' not in out['config']
    assert any(c['type'] == 'taskuary' for c in seen[0]['catalog']) and 'FLOW RULES' in compose.WORKFLOW_SYSTEM
    bad = compose.compose_workflow(s, 'x', lambda *a, **k: json.dumps({'config': {'type': 'agent', 'title': 'X', 'agent': 'assistant',
                                                                                  'flow': [{'id': 's1', 'kind': 'agent', 'prompt': 'p'}, {'id': 's2', 'kind': 'task', 'title': 't'}]}}))
    assert 'always the last step' in bad['error']


def test_the_composer_may_peek_at_a_schema_before_it_writes_a_step(db):
    s, asked = MemoryStore(), []
    s.upsert_agent('assistant', 'assistant', 'general', '{}')
    replies = iter([{'peek': {'type': 'sqlite', 'db': db, 'query': "SELECT name FROM sqlite_master WHERE type='table'"}},
                    {'config': {'type': 'agent', 'title': 'Dupes', 'agent': 'assistant', 'flow': [read_dupes(db), TELL]}}])
    def llm(system, user, **_): asked.append(json.loads(user)); return json.dumps(next(replies))
    out = compose.compose_workflow(s, 'find duplicate bills', llm)
    assert out['config']['flow'] == [read_dupes(db), TELL] and out['looked_at'][0]['type'] == 'sqlite'
    assert '"name": "bill"' in asked[1]['what_you_looked_at'][0]['result']


TELL = {'id': 's2', 'kind': 'task', 'label': 'Tell finance', 'title': 'Duplicate bills: {{s1.rows}}'}


# ── a workflow that only reads is a report (the owner, 2026-10-18) ──────────────────────────────────────────────────────
def test_an_ask_that_only_pulls_and_summarizes_gets_the_report_verdict_not_steps():
    """The model judges the ask; the door says plainly it is a report and hands back the report drafted from the same read."""
    s, seen = MemoryStore(), {}
    s.upsert_agent('assistant', 'assistant', 'general', '{}')
    report = {'type': 'taskuary', 'card': 'work', 'title': 'Open work summary', 'daily_at': '08:00', 'ai_prompt': 'Summarize what is open.'}
    def llm(system, user, **_):
        seen.update(system=system); return json.dumps({'report': report, 'explain': 'It only reads and summarizes.'})
    out = compose.compose_workflow(s, 'every morning pull the open work and summarize it for me', llm)
    assert out['verdict'] == 'report' and 'config' not in out and 'flow' not in out['report']
    assert out['report']['type'] == 'taskuary' and out['report']['ai_prompt'] == 'Summarize what is open.'
    assert out['explain'].startswith(compose.REPORT_VERDICT) and 'every run of one is a task' in out['explain']


def test_drafted_steps_that_only_read_come_back_as_the_report_with_the_same_query(db):
    s = MemoryStore(); s.upsert_agent('assistant', 'assistant', 'general', '{}')
    steps = [read_dupes(db), {'id': 's2', 'kind': 'ai', 'label': 'Summary', 'prompt': 'Summarize these:\n{{s1}}\n{{s1.rows}} found', 'output': 'text'}]
    out = compose.compose_workflow(s, 'x', lambda *a, **k: json.dumps({'config': {'type': 'agent', 'title': 'Dupes', 'agent': 'assistant',
                                                                                   'flow': steps, 'cron': '0 8 * * 1'}}))
    r = out['report']
    assert out['verdict'] == 'report' and (r['type'], r['db'], r['query']) == ('sqlite', db, read_dupes(db)['query'])
    assert r['ai_prompt'] == 'Summarize these:\n[sqlite.read ap bills]\n found' and r['cron'] == '0 8 * * 1' and 'access' not in r
    assert flow.only_reads(steps) and not flow.only_reads([*steps, TELL]) and not flow.only_reads([])


def test_every_run_of_a_read_only_flow_is_still_a_task(db):
    """No record-only road: a saved workflow runs as a task whatever its steps are."""
    s = MemoryStore()
    src = source(s, [read_dupes(db)])
    with mock.patch.object(workflows, '_spawn', lambda fn: fn()):
        out = workflows.run(s, src, trigger='schedule')
    assert s.get_task(out['task_id'])['Source'] == 'workflow'


def test_a_run_of_steps_the_restart_cut_says_so_and_is_not_walked_again(db):
    # the app closed while a routine's AI step was asking: the run task stood open over step 1 with no outcome, nothing at work and no word
    s = MemoryStore()
    src = source(s, [read_dupes(db), {'id': 's2', 'kind': 'ai', 'label': 'Sum up', 'prompt': 'Summarise {{s1}}', 'output': 'text'},
                     {'id': 's3', 'kind': 'draft', 'label': 'Email Gail', 'to': 'gail@northwind.example', 'about': '{{s2}}'}])
    class Killed(BaseException): pass
    def dies(*a, **k): raise Killed()
    with mock.patch.object(workflows, '_spawn', lambda fn: fn()), mock.patch.object(flow, '_llm', return_value=dies), pytest.raises(Killed):
        workflows.run(s, src, trigger='schedule')
    workflows._STARTING.clear()                                                     # the process is gone
    [t] = s.list_tasks(); tid = t['TaskId']
    with mock.patch.object(flow, 'execute', side_effect=AssertionError('a cut run is not walked again by itself')):
        assert flow.keep_cut_runs(s) == [tid]
        assert flow.keep_cut_runs(s) == []                                          # said once
    run = s.report_run_of_task(tid)
    assert run['failed'] and run['summary'].startswith('Cut short when Taskuary restarted, after step 1 of 3') and 'Run now' in run['summary']
    assert flow.turn(s, tid, False)['text'] == run['summary']
    assert sum(c['Body'] == run['summary'] for c in s.list_comments(tid)) == 1
    last = json.loads(s.get_setting(f"report_last_run:{src['SourceId']}"))            # ...and the routine's row on the shelf says it too
    assert last['failed'] and last['summary'] == run['summary']
    # ...and a run kept before outcomes were written, that did reach its end or stopped on a yes, is not taken for a cut one
    done_ = run_task(s, src); s.add_report_run(src['SourceId'], {'type': 'flow', 'task_id': done_, 'steps': [{'id': f's{i}', 'status': 'ok'} for i in (1, 2, 3)]})
    held = run_task(s, src); s.add_report_run(src['SourceId'], {'type': 'flow', 'task_id': held, 'steps': [{'id': 's1', 'status': 'ok'}, {'id': 's2', 'status': 'waiting'}]})
    assert flow.keep_cut_runs(s) == []


def test_a_repair_whose_answer_cannot_be_read_says_so_never_asks_the_owner_to_say_it_another_way(db):
    # a scheduled run's script failed and the repair model answered prose: the task told the owner "I couldn't turn that into a report. Say it
    # another way" - words for an ask he typed, over a repair nobody asked for in words
    s = MemoryStore()
    src = source(s, [{'id': 's1', 'kind': 'source', 'label': 'Run the script', 'type': 'python_script', 'script': "import sys\nsys.exit('the ledger file is missing')"}])
    tid = run_task(s, src)
    out = flow.execute(s, src, tid, 'schedule', llm=answering('I think the file moved.'))
    said = [c['Body'] for c in s.list_comments(tid)]
    assert out['failed'] and not any('Say it another way' in x or 'a report' in x for x in said), said
    assert f'No repair was found: {flow.REPAIR_GARBLED}' in said


def test_a_script_is_handed_every_row_the_read_before_it_got():
    # a routine read 150 bills and handed them to its script for the total: cut at the AI pass's budget on the way, the script saw 116 and
    # said "116 bills, total 1160" under a read that said 150 rows - a wrong total the AI step and the email after it would have repeated
    d = tempfile.mkdtemp(); p = os.path.join(d, 'ap.db'); cx = sqlite3.connect(p)
    cx.execute('CREATE TABLE bill (vendor TEXT, amount REAL, memo TEXT)')
    cx.executemany('INSERT INTO bill VALUES (?,?,?)', [(f'Vendor {i}', 10, 'x' * 120) for i in range(150)]); cx.commit(); cx.close()
    script = "import sys, json\nrows = [json.loads(l) for l in sys.stdin if l.strip()]\nprint(f'{len(rows)} bills, total {sum(r[\"amount\"] for r in rows):.0f}')"
    s = MemoryStore()
    src = source(s, [{'id': 's1', 'kind': 'source', 'label': 'Read bills', 'type': 'sqlite', 'db': p, 'query': 'SELECT * FROM bill'},
                     {'id': 's2', 'kind': 'source', 'label': 'Total', 'type': 'python_script', 'script': script, 'input': '{{s1}}'},
                     {'id': 's3', 'kind': 'ai', 'label': 'Say it', 'prompt': 'Say the bills read:\n{{s1}}', 'output': 'text'}])
    seen = []
    out = flow.execute(s, src, run_task(s, src), 'manual', llm=answering('150 bills.', seen=seen))
    assert [r['status'] for r in out['steps']] == ['ok', 'ok', 'ok'], out['steps']
    assert out['steps'][0]['rows'] == 150 and out['steps'][1]['body'] == '150 bills, total 1500'
    assert 'later rows were NOT shown to you' in seen[0]['user']           # ...and the AI, given less, is told it was given less
    assert len(out['steps'][0]['body']) <= flow.BODY_CAP                    # the run's record stays its size


def test_the_run_that_goes_on_after_a_yes_reads_what_the_steps_before_read_whole():
    # the approved write was step 2; the script after it summed the bills step 1 read - rebuilt from the run's record, cut at BODY_CAP, it
    # saw 23 of 150 and said a total a sixth of the real one
    d = tempfile.mkdtemp(); p = os.path.join(d, 'ap.db'); cx = sqlite3.connect(p)
    cx.execute('CREATE TABLE bill (vendor TEXT, amount REAL, memo TEXT)')
    cx.executemany('INSERT INTO bill VALUES (?,?,?)', [(f'Vendor {i}', 10, 'x' * 120) for i in range(150)]); cx.commit(); cx.close()
    script = "import sys, json\nrows = [json.loads(l) for l in sys.stdin if l.strip()]\nprint(f'{len(rows)} bills, total {sum(r[\"amount\"] for r in rows):.0f}')"
    s = MemoryStore()
    card = s.get_connector_by_type('smb_file'); s.save_connector({'ConnectorId': card['ConnectorId'], 'Active': True, 'Scope': 'read'}, 'test')
    src = source(s, [{'id': 's1', 'kind': 'source', 'label': 'Read bills', 'type': 'sqlite', 'db': p, 'query': 'SELECT * FROM bill'},
                     {'id': 's2', 'kind': 'source', 'label': 'File it', 'type': 'smb_write', 'path': 'exports/ap.csv', 'content': 'x'},
                     {'id': 's3', 'kind': 'source', 'label': 'Total', 'type': 'python_script', 'script': script, 'input': '{{s1}}'}])
    out = flow.execute(s, src, run_task(s, src), 'manual', llm=no_model)
    assert out['waiting']
    went = flow.resume(s, {'source_id': src['SourceId'], 'run_id': out['run_id'], 'step': 's2'}, {'output': 'written', 'headline': 'wrote exports/ap.csv'})
    assert went['steps'][2]['body'] == '150 bills, total 1500', went['steps'][2]


def test_the_agent_after_the_steps_is_told_where_an_output_was_cut():
    # the agent step after a read of 150 bills got the first 1,500 characters as "output" with nothing saying there was more - and took
    # the dozen bills it could see for all of them
    d = tempfile.mkdtemp(); p = os.path.join(d, 'ap.db'); cx = sqlite3.connect(p)
    cx.execute('CREATE TABLE bill (vendor TEXT, amount REAL)')
    cx.executemany('INSERT INTO bill VALUES (?,?)', [(f'Vendor {i}', 10) for i in range(150)]); cx.commit(); cx.close()
    s = MemoryStore()
    src = source(s, [{'id': 's1', 'kind': 'source', 'label': 'Read bills', 'type': 'sqlite', 'db': p, 'query': 'SELECT * FROM bill'},
                     {'id': 's2', 'kind': 'agent', 'label': 'Chase them', 'prompt': 'Chase the vendors.'}])
    with mock.patch.object(ingest, '_auto_general') as gen: flow.execute(s, src, run_task(s, src), llm=no_model)
    brief = gen.call_args[0][2]
    assert 'Vendor 0' in brief and 'cut here - the output ran to' in brief
    whole = len('\n'.join(json.dumps({'vendor': f'Vendor {i}', 'amount': 10.0}) for i in range(150)))
    assert f'{whole:,} characters' in brief


def test_a_run_whose_task_the_owner_closes_stops_there_and_asks_no_repair(db):
    # the owner dropped a routine's run task while its first step ran: the walk went on - opened a task, failed its email on the closed task,
    # asked a repair model to fix steps that were fine, and told him "Fix it on the workflow"
    s = MemoryStore()
    src = source(s, [read_dupes(db), {'id': 's2', 'kind': 'task', 'label': 'Open a task', 'title': 'Follow up'},
                     {'id': 's3', 'kind': 'draft', 'label': 'Email Gail', 'to': 'gail@northwind.example', 'about': '{{s1}}'}])
    tid, real = run_task(s, src), flow.run_step
    def then_dropped(store, step, *a, **k):
        r = real(store, step, *a, **k)
        if step['id'] == 's1': store.update_task(tid, {'Status': 'dropped'}, 'owner')
        return r
    with mock.patch.object(flow, 'run_step', then_dropped):
        out = flow.execute(s, src, tid, 'manual', llm=no_model)
    assert [r['id'] for r in out['steps']] == ['s1'] and not out['failed'] and not out['repairs']
    assert out['summary'] == 'Stopped before step 2 of 3: the task was closed while the run worked, so nothing after it ran.'
    assert [t['TaskId'] for t in s.list_tasks()] == [tid] and s.get_task(tid)['Status'] == 'dropped'
    assert s._rows("SELECT * FROM operation") == []


def test_read_then_agent_in_own_chat_returns_work_to_current_turn(db):
    from taskuary import general, ingest
    s = MemoryStore()
    src = source(s, [read_dupes(db), dict(id='s2', kind='agent', prompt='Investigate {{s1}}')])
    tid = run_task(s, src)
    s.add_comment(tid, 'owner', general.USER_TYPE, 'can you run')
    with mock.patch.object(ingest, '_auto_general') as start:
        brief = workflows.read_now(s, tid, str(src['SourceId']))
        assert 'Investigate' in brief and 'Payworth' in brief
        start.assert_not_called()
    assert len(s.report_runs(src['SourceId'])) == 1
    assert not s._rows('SELECT * FROM review')


def test_wait_rechecks_external_settlement_without_local_notification(monkeypatch):
    from taskuary import presswait
    monkeypatch.setattr(presswait, 'RECHECK_SECONDS', .02)
    monkeypatch.setattr(presswait, 'SETTLE_EVERY', .005)
    checks = iter([False, False, True])
    assert presswait.hold([], lambda: next(checks), timeout=.5, at=(object(), 1688))


def test_a_run_that_went_on_to_its_agent_never_says_so_under_the_agents_answer(db):
    "\"Ran 2 steps in 1.1s, 1 with AI; the agent takes it from here.\" stood under the agent's finished answer (the owner's live app, 2026-12-26)."
    from unittest import mock
    from taskuary import ingest
    s = MemoryStore()
    src = source(s, [read_dupes(db), {'id': 's2', 'kind': 'agent', 'label': 'Fix them', 'prompt': 'Void the second copy of each pair.'}])
    tid = run_task(s, src)
    with mock.patch.object(ingest, '_auto_general'), mock.patch.object(ingest, '_auto_code'): flow.execute(s, src, tid, 'schedule', llm=no_model)
    assert flow.turn(s, tid, False)['text'] == '' and flow.turn(s, tid, False)['steps']
    assert not [r for r in s._rows("SELECT Body FROM chatlog WHERE TaskId=? AND Kind='step'", (tid,)) if '"said"' in r['Body']]

def test_a_runs_words_that_come_late_never_stand_under_its_agents_answer(monkeypatch):
    "His live chat, 2026-12-26: the steps' turn was written done before the run had its words; they came after the agent had answered, as a new turn below it."
    import time
    from taskuary import chatlog, turnend
    s = MemoryStore(); tid = s.create_task({'Title': 'Nightly export', 'Kind': 'general'}, 't'); t0 = time.time() - 100
    ft = {'kind': 'turn', 'id': f'run:{tid}:1', 'at': '2026-12-26 20:00:05', 'state': 'done', 'steps': [{'k': 'note', 'text': 'Counts: answered'}], 'text': '', 'cards': [], 'started': t0, 'ended': t0 + 2}
    monkeypatch.setattr(flow, 'turn', lambda *a: dict(ft)); chatlog.ran(s, tid)
    turnend.begin(s, tid, 't:agent', {'started': t0 + 3, 'ended': t0 + 90, 'text': 'All healthy.'}, state='done', src='a')
    ft['text'] = 'Ran 2 steps in 1.1s'; chatlog.ran(s, tid); chatlog.ran(s, tid)
    turns = lambda: [r['Key'] for r in s._rows("SELECT Key FROM chatlog WHERE TaskId=? AND Kind='turn' ORDER BY Id", (tid,))]
    assert turns() == [f'run:{tid}:1', 't:agent']
    ft['steps'] = ft['steps'] + [{'k': 'note', 'text': 'Sent'}]; ft['text'] = 'Ran 3 steps'; chatlog.ran(s, tid)
    assert len(turns()) == 3, 'a run that went on is its next part, below'
