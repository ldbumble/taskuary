"""What each helper of a swarm is doing, read from what its own CLI writes (swarmview) - invented logs in the shape Codex and Claude write them."""
import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from taskuary import concierge, outputs, server, swarm, swarmview, turnend
from taskuary.store import MemoryStore, task_ref

iso = lambda t: datetime.fromtimestamp(t, timezone.utc).isoformat().replace('+00:00', 'Z')


@pytest.fixture
def world(monkeypatch, tmp_path):
    s = MemoryStore(); tid = s.create_task({'Title': 'Review the setup screens', 'Kind': 'general', 'Status': 'in_progress'}, 'o')
    s.cx.execute('UPDATE task SET SwarmPick=? WHERE TaskId=?', ('cli:codex', tid)); s.cx.commit()
    now = datetime.now(); day = tmp_path / 'sessions' / f'{now:%Y}' / f'{now:%m}' / f'{now:%d}'; day.mkdir(parents=True)
    monkeypatch.setattr(swarmview, '_homes', lambda: [tmp_path]); monkeypatch.setattr(swarmview, '_LOGS', {})
    return s, tid, day, now.timestamp()


def helper(day, name, at, cwd, *events, source=None):
    head = {'type': 'session_meta', 'timestamp': iso(at), 'payload': {'id': f'id-{name}', 'parent_thread_id': 'lead', 'timestamp': iso(at), 'cwd': cwd,
            'source': source or {'subagent': {'thread_spawn': {'parent_thread_id': 'lead', 'agent_path': f'/root/{name}'}}}}}
    f = day / f'rollout-{name}.jsonl'; f.write_text(''.join(json.dumps(x) + '\n' for x in (head, *events)), encoding='utf8'); return f


def ev(at, type_, **p): return {'type': 'event_msg' if type_.startswith(('task_', 'item_', 'turn_')) else 'response_item', 'timestamp': iso(at), 'payload': {'type': type_, **p}}
def began(at): return ev(at, 'task_started', turn_attribution={'parent_turn_id': 'lead-turn'})
def call(at, id_, cmd): return ev(at, 'function_call', name='exec_command', call_id=id_, arguments=json.dumps({'cmd': cmd}))


def test_reused_task_numbers_do_not_mix_helpers(world):
    s, tid, day, t = world
    cwd = outputs.work_folder(tid)
    helper(day, 'foreign', t, str(day / task_ref(tid)), began(t))
    helper(day, 'older', t - 60, str(cwd), began(t))
    helper(day, 'current', t, str(cwd), began(t))
    assert [h['name'] for h in swarmview.read(s, tid, True)['helpers']] == ['current']


def test_work_directory_alias_and_target_are_both_recognized(world):
    s, tid, day, t = world
    folder = outputs.work_folder(tid)
    alias = folder / '..' / folder.name
    helper(day, 'alias', t, str(alias), began(t))
    helper(day, 'target', t, str(folder.resolve()), began(t))
    assert {h['name'] for h in swarmview._codex(alias, t - 1)} == {'alias', 'target'}


def test_polling_does_not_stop_a_working_helper_or_start_the_turn(world, monkeypatch):
    from taskuary import chatlog
    s, tid, day, t = world
    monkeypatch.setattr(server, 'store', s)
    helper(day, 'qa', t, str(outputs.work_folder(tid)), began(t))
    turnend.start(s, tid, handed=True)
    try:
        for _ in range(2):
            assert server.task_swarm(tid)['helpers'][0]['state'] == 'working'
            assert chatlog.open_turn(s, tid)['State'] == 'starting'
    finally:
        turnend.unstart(s, tid, handed=True)


def test_each_helper_has_its_own_steps_and_none_of_the_leads(world):
    s, tid, day, t = world; cwd = str(outputs.work_folder(tid))
    helper(day, 'qa', t, cwd, call(t, 'lead-1', 'echo the lead'), began(t + 1), call(t + 2, 'a', 'rg -n setup src'), ev(t + 3, 'function_call_output', call_id='a', output='Process exited with code 0'),
           call(t + 4, 'b', 'npm test'))
    helper(day, 'security', t + 1, cwd, began(t + 2), call(t + 3, 'c', 'rg token src'), ev(t + 4, 'function_call_output', call_id='c', output='Process exited with code 2'),
           ev(t + 5, 'task_complete', last_agent_message='No secret is shown.'))
    helper(day, 'other', t, 'C:/work/TQ-9999', began(t), call(t, 'z', 'ls'))                 # ...another task's helper
    helper(day, 'lead', t, cwd, began(t), call(t, 'y', 'ls'), source='cli')                  # ...the lead itself
    qa, sec = swarmview.read(s, tid, True)['helpers']
    assert (qa['name'], qa['state'], [(x['name'], x['args']['command'], x['status']) for x in qa['steps']]) == \
        ('qa', 'working', [('Bash', 'rg -n setup src', 'completed'), ('Bash', 'npm test', 'in_progress')])
    assert (sec['name'], sec['state'], sec['said'], sec['steps'][0]['status']) == ('security', 'done', 'No secret is shown.', 'failed')


def test_a_log_is_read_on_as_it_grows_and_a_half_written_line_waits(world):
    s, tid, day, t = world; f = helper(day, 'qa', t, str(outputs.work_folder(tid)), began(t))
    assert swarmview.read(s, tid, True)['helpers'][0]['steps'] == []
    line = json.dumps(call(t + 1, 'a', 'npm test')) + '\n'
    with open(f, 'a', encoding='utf8') as h: h.write(line[:40])
    assert swarmview.read(s, tid, True)['helpers'][0]['steps'] == []
    with open(f, 'a', encoding='utf8') as h: h.write(line[40:])
    assert [x['id'] for x in swarmview.read(s, tid, True)['helpers'][0]['steps']] == ['a']
    assert [x['id'] for x in swarmview.read(s, tid, True)['helpers'][0]['steps']] == ['a']      # ...read once, never twice


def test_a_helper_left_by_a_lead_that_stopped_is_stopped_and_its_command_reads_as_it_ran(world):
    s, tid, day, t = world; ran = 'curl -H "X-Trace: 12" https://portal.example'
    helper(day, 'qa', t, str(outputs.work_folder(tid)), began(t), call(t + 1, 'a', ran))
    got = swarmview.read(s, tid, False)
    assert got['helpers'][0]['state'] == 'stopped' and ran in [x['args'].get('command') for x in got['helpers'][0]['steps']]


def test_claudes_helpers_are_read_from_the_calls_under_them(world):
    from taskuary import chatlog
    s, tid, _, t = world; s.cx.execute("UPDATE task SET SwarmPick='cli:claude' WHERE TaskId=?", (tid,)); s.cx.commit()
    turn = chatlog.put(s, tid, 'turn', 't:1', {'started': t}, state='working')
    step = lambda id_, **b: chatlog.put(s, tid, 'step', f's:{id_}', {'k': 'tool', 'id': id_, 'call': id_, **b}, parent=turn, state=b.get('status'))
    step('h1', name='Agent', args={'description': 'Security review'}, status='in_progress'); step('k1', name='Bash', args={'command': 'rg token'}, parent='h1', status='completed')
    step('own', name='Bash', args={'command': 'ls'}, status='completed')
    h, = swarmview.read(s, tid, True)['helpers']
    assert (h['name'], h['state'], [x['id'] for x in h['steps']]) == ('Security review', 'working', ['k1'])
    step('h1', name='Agent', status='failed', output='Could not start the review')
    for working in (True, False):
        h, = swarmview.read(s, tid, working)['helpers']
        assert (h['state'], h['said']) == ('stopped', 'Could not start the review')


def test_claude_counts_older_steps_but_only_formats_the_visible_tail(world, monkeypatch):
    from taskuary import chatlog
    s, tid, _, t = world
    turn = chatlog.put(s, tid, 'turn', 't:1', {'started': t}, state='working')
    for i in range(5):
        chatlog.put(s, tid, 'step', f's:{i}', {'k': 'tool', 'id': str(i), 'parent': '0' if i else None,
                    'args': {'query': str(i)}}, parent=turn)
    monkeypatch.setattr(swarmview, 'STEPS', 2)
    seen = []
    monkeypatch.setattr(swarmview, '_shown', lambda args: seen.append(args['query']) or args)
    for _ in range(2):
        seen.clear()
        h, = swarmview._claude(s, tid)
        assert h.get('cut') == 2
        assert [step['id'] for step in h['steps']] == seen == ['3', '4']


def test_helpers_of_the_lead_before_stay_when_another_ai_leads(world):
    from taskuary import chatlog
    s, tid, day, t = world; helper(day, 'reviewer', t, str(outputs.work_folder(tid)))
    turn = chatlog.put(s, tid, 'turn', 't:1', {'started': t}, state='working')
    for k, b in (('h1', {'name': 'Agent', 'args': {'description': 'Security review'}}), ('k1', {'name': 'Bash', 'args': {'command': 'rg token'}, 'parent': 'h1'})):
        chatlog.put(s, tid, 'step', f's:{k}', {'k': 'tool', 'id': k, 'call': k, 'status': 'in_progress', **b}, parent=turn, state='in_progress')
    before = swarmview.read(s, tid, True)['helpers']; s.lead_swarm(tid, 'cli:claude')
    assert s.get_task(tid)['SwarmPick'] == 'cli:claude' and len(before) == 2 and swarmview.read(s, tid, True)['helpers'] == before


def test_a_task_with_no_swarm_reads_nothing(world, monkeypatch):
    s, tid, *_ = world; s.cx.execute('UPDATE task SET SwarmPick=NULL WHERE TaskId=?', (tid,)); s.cx.commit()
    monkeypatch.setattr(swarmview, '_codex', lambda *a: pytest.fail('read'))
    assert swarmview.read(s, tid, True)['helpers'] == []


def test_the_press_makes_the_task_without_asking_the_cli_who_is_signed_in(monkeypatch):
    "The sign-in was asked a second time at the press, and the task waited on it (the owner, 2026-12-27); the agent's own start asks (swarm.prepare)."
    s = MemoryStore(); monkeypatch.setattr(server, 'store', s)
    monkeypatch.setattr(server, 'swarm_available', lambda pick: pytest.fail('the CLI was asked at the press'))
    monkeypatch.setattr(concierge, 'handoff_task', lambda *a, **k: {'taskId': 7, 'ref': 'TQ-0007', 'started': True})
    monkeypatch.setattr(swarm, 'choose', lambda options, pick, model='': (pick, model))
    monkeypatch.setattr(server, '_ready_ai', lambda *a, **k: {'value': 'cli:codex'}, raising=False)
    assert server.start_from_words(server.StartBody(text='Review our setup screens', pick='cli:codex', swarm=True))['taskId'] == 7


def test_a_factorys_charter_is_read_back_from_what_its_lead_was_given(world, monkeypatch):
    "He saw the helpers at work and nowhere what they work toward, what they may never trade away or who they were meant to be (the owner, 2027-01-01)."
    s, tid, *_ = world; job = {'aim': 'Month end closes itself', 'done': 'Days to close: 9 now', 'constraints': ['Never approve for a person'], 'moves': ['A rule for each kind', 'An owner for the rest'],
        'team': [{'name': 'Builder', 'does': 'Writes each rule', 'model': 'strong', 'uses': 'the ledger'}, {'name': 'Checker', 'does': 'Runs it on last month'}]}
    of = lambda skill: (s.cx.execute('UPDATE task SET SwarmSkill=? WHERE TaskId=?', (skill, tid)), swarm.charter(s.get_task(tid)))[1]
    got = of(swarm.skill(job=job)); assert {k: got[k] for k in ('aim', 'done', 'constraints', 'moves')} == {k: job[k] for k in ('aim', 'done', 'constraints', 'moves')}
    assert got['team'] == [{'name': 'Builder', 'does': 'Writes each rule Uses the ledger. On a strong model.'}, {'name': 'Checker', 'does': 'Runs it on last month'}]
    assert of(swarm.skill('Nobody waits')) == {'done': 'Nobody waits'} and of(swarm.skill()) == {}
    monkeypatch.setattr(server, 'store', s); assert server.task_swarm(tid)['charter'] == {}


def test_a_lead_nobody_picked_runs_its_ais_newest_model(monkeypatch):
    from taskuary import brainroute, general
    monkeypatch.setattr(general, 'brain_options', lambda store: [{'type': 'cli', 'cmd': 'claude', 'pick': 'cli:claude', 'model': 'opus-old', 'models': [{'id': 'opus-new'}, {'id': 'opus-old'}]}])
    monkeypatch.setattr(brainroute, 'by_level', lambda store: {}); assert swarm.lead(None) == ('cli:claude', 'opus-new')
    monkeypatch.setattr(brainroute, 'by_level', lambda store: {'hard': {'pick': 'cli:claude', 'model': 'opus-old'}}); assert swarm.lead(None) == ('cli:claude', 'opus-old'), 'his own pick stands'
