"""A task keeps its outcome criteria. A failed action must reach the model as a failure."""
import json
from contextlib import closing

import pytest

from taskuary import agenttools, flow, general, terminal, workflows
from taskuary.store import MemoryStore


@pytest.fixture
def task():
    with closing(MemoryStore()) as s:
        tid = s.create_task(dict(Title='Allocate seats', Status='open', Kind='general',
                                 DoneWhen='The signed list matches the roster.'), 'owner')
        yield s, tid


def test_criteria_reach_fresh_resumed_and_terminal_tasks(task):
    s, tid = task
    expected = 'The signed list matches the roster.'
    for text in (general.prompt_parts(s, tid)[2], general.on_goal(s, tid, 'The roster changed.'),
                 terminal.seed_text(s, tid, instruction='Continue')):
        assert text.count(expected) == 1
    first = general.on_goal(s, tid, 'Continue')
    assert general.on_goal(s, tid, first).count(expected) == 1


def test_a_turn_is_told_its_goal_and_the_check_that_stands_and_no_way_to_work(task):
    """The loop review, 2026-12-28: every turn's prompt carried a standing instruction of Taskuary's ("Before finishing, verify what happened ...").
    The agent decides how a turn ends: what it needs - the goal, the check that stands, when and for what - is told as facts, on every road."""
    from taskuary import checkback
    s, _ = task
    goal = 'Email Erin the quote'
    tid = s.create_task(dict(Title=goal, Kind='general', Status='open', OriginBase='owner'), 'owner')
    check = checkback.set_check(s, tid, 'in 2 days', 'Did Erin confirm the price?')
    for text in (general.prompt_parts(s, tid)[2], general.on_goal(s, tid, 'Message sent.'),
                 terminal.seed_text(s, tid, instruction='Continue')):
        assert goal in text and 'Before finishing' not in text and 'follow-up' not in text.partition(goal)[0]
        assert check['at'] in text and check['what'] in text
        again = general.on_goal(s, tid, text)
        assert again.count('Next scheduled check (') == 1
    assert s.get_task(tid)['Goal'] == goal
    assert checkback.of_task(s.get_task(tid)) == {k: check[k] for k in ('at', 'what')}
    snapshot = agenttools.call(s, tid, 'my_task', {}, {})
    assert check['at'] in snapshot and check['what'] in snapshot


@pytest.mark.parametrize('dock', [True, False])
def test_what_a_task_is_checked_for_stays_out_of_guide_and_untrusted_tasks(task, monkeypatch, dock):
    from taskuary import checkback, origin
    s, tid = task; checkback.set_check(s, tid, 'in 2 days', 'Did Erin confirm the price?')
    monkeypatch.setattr(general, 'is_dock', lambda t: dock)
    monkeypatch.setattr(origin, 'stranger', lambda *args, **kwargs: not dock)
    for text in (general.prompt_parts(s, tid)[2], general.on_goal(s, tid, 'Continue'),
                 terminal.seed_text(s, tid)):
        assert 'Next scheduled check' not in text


def test_goal_guidance_cannot_replace_short_owner_words(task):
    s, _ = task
    tid = s.create_task(dict(Title='reply', Kind='general', Status='open', OriginBase='owner'), 'owner')
    s.add_comment(tid, 'owner', general.USER_TYPE, 'verify')
    assert general.on_goal(s, tid, 'Message sent.').startswith('First asked: reply\nHis latest line: verify\n')


def test_workflow_goal_survives_step_prompt_and_long_skill(task):
    s, _ = task
    cfg = dict(type='agent', title='Audit', goal='Confirm every location received its parts',
               prompt='Compare receipts', done_when='Each part accounted for', access='write')
    src = dict(SourceId=321, ConfigJson=json.dumps(cfg))
    definition = workflows.definition(s, src)
    definition['steps'] = 'x' * 20000
    brief = workflows.brief(definition, 'schedule', 'today')
    instruction = 'Check discrepancies'
    step = flow.agent_brief(s, src, dict(prompt=instruction), {}, [], 'schedule', 'today')
    for text in [brief[:500], step]:
        assert cfg['goal'] in text and cfg['done_when'] in text
    assert step.count(instruction) == 1


def press(s, tid, action, status, error=None, **fields):
    rid = s.add_review(dict(TaskId=tid, Kind='action', Status='pending', DraftText=json.dumps(action)))
    s._exec("UPDATE review SET Status=?, ActError=?, DecidedBy='owner' WHERE ReviewId=?", (status, error, rid))
    for k, v in fields.items(): s._exec(f'UPDATE review SET {k}=? WHERE ReviewId=?', (v, rid))
    return rid


def on_wire(s, tid, rid):
    msg = dict(jsonrpc='2.0', id=1, method='tools/call', params=dict(name='propose', arguments={}))
    def run(*a):
        return agenttools.came(s, [rid], 'settled')
    return agenttools.rpc(msg, run, tid=tid, store=s)['result']


@pytest.mark.parametrize('tool', ['monid_call', 'treg_call'])
def test_rejected_arguments_reach_model_as_repairable_error(task, tool):
    s, tid = task
    rid = press(s, tid, dict(action='run_tool', type=tool, args=dict(period='recent')),
                'superseded', 'Invalid period. Expected week or year.')
    result = on_wire(s, tid, rid)
    assert not result['isError'], 'a card\'s answer is never a tool error: its call held at the card (tests/contract)'
    payload = json.loads(result['content'][0]['text'])
    assert s.get_review(rid)['ActError'] in payload['not_done']
    assert tool.replace('_call', '_inspect') in payload['next']
    assert tool in payload['next'] and 'done' not in payload
    assert len(s._rows('SELECT * FROM review')) == 1


def test_ambiguous_dispatch_never_recommends_a_replay(task):
    s, tid = task
    rid = press(s, tid, dict(action='run_tool', type='x_post'), 'approved', Post='not_seen',
                FinalText=json.dumps(dict(action='run_tool', type='x_post')), DeliveryAttemptedAt='2026-01-01 10:00:00')
    result = on_wire(s, tid, rid)
    assert not result['isError'], 'a card\'s answer is never a tool error: its call held at the card (tests/contract)'
    payload = json.loads(result['content'][0]['text'])
    assert 'done' not in payload and payload['not_done']
    assert s.get_review(rid)['Post'] == 'not_seen' and not s.get_review(rid)['ActRetry']


def test_owner_decline_is_an_answer_not_a_tool_error(task):
    s, tid = task
    rid = press(s, tid, dict(action='run_tool', type='monid_call'), 'rejected')
    result = on_wire(s, tid, rid)
    assert not result['isError']
    payload = json.loads(result['content'][0]['text'])
    assert payload['not_done'] and 'done' not in payload
    assert s.get_review(rid)['Status'] == 'rejected'


def test_my_task_keeps_original_goal_and_criteria_before_clipping(task):
    s, tid = task
    s.update_task(tid, {'Title': 'Latest update', 'Summary': 'history ' * agenttools.CAP}, 'owner')
    text = agenttools.call(s, tid, 'my_task', {}, {})
    row = s.get_task(tid)
    assert all(row[k] in text for k in ('Goal', 'Title', 'DoneWhen'))


@pytest.mark.parametrize('setup', [dict(prompt='Read the roster'), dict(script='print(42)')])
def test_routine_proposal_keeps_the_outcome_through_approval_and_next_run(task, setup):
    from taskuary import proposals
    s, tid = task
    args = dict(routine='Roster check', why='Save time', goal='Account for every attendee',
                done_when='Every missing seat is listed', daily_at='08:00', **setup)
    p = agenttools.routine_act(s, args, tid)
    card = proposals.queue(s, tid, p)
    approved = json.loads(s.get_review(card['reviewId'])['DraftText'])
    sid = workflows.save_script_routine(s, approved, 'owner')['source']
    brief = workflows.brief(workflows.definition(s, s.get_source(sid)), 'schedule', 'today')
    for key in ('goal', 'done_when'):
        assert approved[key] == args[key] and args[key] in brief


def test_repair_sees_criteria_and_cannot_auto_resume_with_stale_outputs(task):
    s, tid = task
    a = dict(id='s1', kind='ai', label='Extract', prompt='Read the roster', output='text')
    b = dict(id='s2', kind='ai', label='Count', prompt='Count {{s1}}', output='text')
    cfg = dict(goal='Check seats', done_when='Gaps listed', ask_first='Before sending', flow=[a, b])
    run = dict(steps=[dict(id='s1', status='ok'), dict(id='s2', status='failed', error='Bad count')])

    def repair(steps):
        def model(system, user, **kwargs):
            data = json.loads(user)
            assert data['done_when'] == cfg['done_when'] and data['ask_first'] == cfg['ask_first']
            return json.dumps(dict(flow=steps, size='small', same_goal=True))
        return flow.repair(s, cfg, run, model)

    assert 'flow' not in repair([a, b])
    fixed = dict(b, prompt='Count unique names in {{s1}}')
    assert repair([a, fixed])['auto_ok']
    stale = repair([dict(a, prompt='Read another roster'), fixed])
    assert not stale['auto_ok']
    assert flow._repair_now(s, {'SourceId': 1}, cfg, tid, 1, 1, run['steps'],
                            lambda *_a, **_kw: json.dumps(dict(flow=stale['flow'], same_goal=True, size='small')), []) == 'proposed'
    card = s._one("SELECT * FROM review WHERE TaskId=? AND Status='pending'", (tid,))
    assert json.loads(card['DraftText'])['flow'] == stale['flow']


@pytest.mark.parametrize('field', ['ask_first', 'approvals'])
def test_current_routine_outcome_reaches_resumes(task, field):
    s, _ = task
    cfg = dict(title='Roster', type='agent', access='write', prompt='Compare counts',
               goal='Account for all seats', done_when='Unmatched seats are listed', **{field: 'Which room?'})
    sid = s.save_source(dict(Channel='report', Address='Roster', Owner='owner', Active=1, ConfigJson=json.dumps(cfg)), 'owner')
    tid = s.create_task(dict(Title='Roster', Status='open', Kind='general', Source='workflow',
                             SourceRef=f'workflow:{sid}', Summary='Run the roster'), 'owner')
    tool = agenttools.call(s, tid, 'my_task', {}, {})
    assert all(cfg[k] in tool for k in ('goal', 'done_when', field))
    for text in [workflows.lookup(s, 'Roster'), general.on_goal(s, tid, 'Continue'),
                 terminal.seed_text(s, tid, instruction='Continue'), general.prompt_parts(s, tid)[2]]:
        for term in [cfg['goal'], cfg['done_when'], cfg[field]]:
            assert text.count(term) == 1
    brief = workflows.brief(workflows.definition(s, s.get_source(sid)), 'schedule', 'today')
    assert general.on_goal(s, tid, brief).count(cfg[field]) == 1
    s.update_task(tid, {'Summary': brief}, 'workflow')
    restart = terminal.seed_text(s, tid, instruction='Continue')
    for term in [cfg['goal'], cfg['done_when'], cfg[field]]:
        assert restart.count(term) == 1


@pytest.mark.parametrize('status,post,state', [
    ('pending', None, 'pending'), ('approved', 'handed', 'handed'),
    ('approved', 'posting', 'pressed'), ('approved', 'unconfirmed', 'unconfirmed'),
    ('approved', 'not_seen', 'unconfirmed'), ('rejected', None, 'declined'),
])
def test_deciding_a_card_is_not_execution(task, status, post, state):
    from taskuary import cardqueue, ledger, taskstate
    s, tid = task
    action = dict(action='run_tool', type='linkedin_post', text='Seats are open')
    rid = press(s, tid, action, status, Post=post, FinalText=json.dumps(action),
                DecidedAt=None if status == 'pending' else '2026-01-02 11:00:00')
    from taskuary import card
    item = s.add_checklist_items(tid, [{'text': 'Announce seats'}], 'owner')[0]['id']
    s.audit('review', rid, card.FULFILS, 'agent', 'agent', {'todo': item})
    assert not card.went(s, s.get_review(rid))
    assert not s.task_checklist(tid)[0]['done']
    payload = json.loads(on_wire(s, tid, rid)['content'][0]['text'])
    assert 'not_done' in payload and 'done' not in payload
    assert not ledger.went(s, rid)
    assert not ledger.rows(s, kind='act', task=tid)
    assert cardqueue.cards(s, tid)[0]['state'] == state
    assert 'went' not in taskstate.now(s, tid)
    if post:
        waiting = taskstate.standing(s, tid, 'agentdone')
        assert waiting['waits_on'] == ('you' if post == 'not_seen' else 'agent')
        assert taskstate._held('agentdone', waiting) != 'agentdone'
        assert cardqueue.went_up(s, s.get_review(rid), url='https://example.test/posts/7')
        assert 'done' in json.loads(on_wire(s, tid, rid)['content'][0]['text'])
        assert s.task_checklist(tid)[0]['done']
        assert len(ledger.rows(s, kind='act', task=tid)) == 1
        assert 'went' in taskstate.now(s, tid)
        assert not taskstate.standing(s, tid, 'agentdone')['waits_on']


def test_mixed_batch_keeps_each_result(task, monkeypatch):
    s, tid = task
    p = dict(action='run_tool', type='linkedin_post', text='New seats')
    sent = press(s, tid, p, 'approved', Post='posted', FinalText=json.dumps(dict(p, result=dict(url='https://example.test/1'))))
    unknown = press(s, tid, p, 'approved', Post='not_seen', FinalText=json.dumps(p))
    body = agenttools.came(s, [sent, unknown], 'settled')
    payload = json.loads(body)
    assert 'done' in payload['results'][0]
    assert 'not_done' in payload and 'not_done' in payload['results'][1]
    assert not isinstance(body, agenttools.FailedPress)
    s._exec("UPDATE review SET Batch='group1', DecidedAt='2026-01-02 12:00:00' WHERE TaskId=?", (tid,))
    monkeypatch.setattr(agenttools, 'wait_for', lambda *a, **kw: 'settled')
    wire = agenttools.held(s, tid, '{}', [sent, unknown], None)
    assert not isinstance(wire, agenttools.FailedPress)
    batch = json.loads(wire)
    first, second = batch['results']
    assert 'done' in first and 'done' not in second and second['not_done']
    assert s.get_review(unknown)['Post'] == 'not_seen' and not s.get_review(unknown)['ActRetry']


def test_late_handoff_cannot_overwrite_a_receipt_or_complete_the_next_card(task):
    from taskuary import cardqueue
    s, tid = task
    p = dict(action='run_tool', type='linkedin_post', text='Seats')
    a, b = [press(s, tid, p, 'approved', Post='handed', FinalText=json.dumps(p)) for _ in range(2)]
    original = s.get_review(a)
    assert cardqueue.went_up(s, original, url='https://example.test/receipt')
    assert not cardqueue.went_up(s, original, seen=False)
    assert not cardqueue.done(s, tid, 'late', rid=a)
    assert s.get_review(a)['Post'] == 'posted'
    assert s.get_review(b)['Post'] == 'handed'


def test_asking_for_approval_is_a_step_towards_the_original_outcome(task):
    s, _ = task
    cfg = dict(type='agent', access='write', title='Daily update', goal='Deliver the update',
               done_when='Delivery receipt for every destination', ask_first='Before sending',
               prompt='Prepare the message for approval')
    src = dict(SourceId=42, ConfigJson=json.dumps(cfg))
    step = dict(prompt='Prepare the message for approval' + ' x' * 10000)
    brief = flow.agent_brief(s, src, step, {}, [], 'schedule', 'today')
    for key in ('goal', 'done_when', 'ask_first'):
        assert brief.count(cfg[key]) == 1
        assert brief.index(cfg[key]) < brief.index(step['prompt'])
