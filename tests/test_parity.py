"""THE SAME JOB ON THE BARE CLI AND ON THE TASKUARY ROAD, DIFFED (the owner, 2026-12-10: "it should be at least as good plus better"):
tools/realloop/parity.py runs one job on both and says, by plain rules and with no model, whether each did it, its tool calls, the cards raised
and the wall time. The pure parts are pinned here with fabricated records - no codex, no running app. Invented people and data throughout
(Alex Doyle, Northwind)."""
import json, re, sqlite3, subprocess, sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools' / 'realloop'))
import parity  # noqa: E402

JOB = {'name': 'fee', 'prompt': 'In {work}, set the fee. My notes are in {docs}.', 'check': [{'file_exists': 'done.txt'}], 'setup': {}, 'needs': [], 'moves': [], 'cards_expected': 0}
def rec(did=True, secs=10.0, cards=(), calls=3, why='no done.txt'):
    return {'job': 'fee', 'did': did, 'checks': [{'check': {'file_exists': 'done.txt'}, 'ok': did, 'why': 'done.txt' if did else why}], 'calls': calls,
            'tools': {'command_execution': calls}, 'cards': list(cards), 'secs': secs, 'said': 'Done.', 'error': ''}


# ---- a job and its files
def test_the_five_gaps_are_five_built_in_jobs_each_with_its_own_plain_checks():
    assert set(parity.JOBS) == {'find-his-file', 'web-lookup', 'local-edit', 'push', 'missing-tool'}
    for n in parity.JOBS:
        j = parity.job_of(n); assert j['name'] == n and j['prompt'] and j['check']
    assert parity.job_of('local-edit')['cards_expected'] == 0        # ...a local, reversible write is no card
    assert parity.held(parity.job_of('push')) and not parity.held(parity.job_of('push'), testbed=True) and not parity.held(parity.job_of('web-lookup'))

def test_a_job_file_is_a_job_and_anything_else_is_refused_in_one_line(tmp_path):
    (tmp_path / 'mine.json').write_text(json.dumps({'prompt': 'Say hi', 'check': [{'said': 'hi'}]}))
    j = parity.job_of(tmp_path / 'mine.json'); assert j['name'] == 'mine' and j['moves'] == [] and j['needs'] == []
    with pytest.raises(SystemExit, match='not a job'): parity.job_of('no-such-job')

def test_nobody_real_is_in_a_built_in_job():
    "The invariant, never a name: every address and host a job carries is a reserved stand-in (RFC 2606)."
    t = json.dumps(parity.JOBS)
    assert all(h.endswith(('.example', '.test', '.invalid')) or h == 'example.com' for h in re.findall(r'[\w.-]+@([\w.-]+)|https?://([\w.-]+)', t) for h in h if h)

def test_the_jobs_files_are_laid_in_the_work_folder_and_outside_it_and_its_ask_names_both(tmp_path):
    job = {**JOB, 'setup': {'git': True, 'work': {'ledger/rates.py': 'LATE_FEE = 0.015\n'}, 'docs': {'Northwind/notes.md': 'ref NW-1\n'}}, 'moves': [{'do': 'press', 'act': 'approve'}]}
    at = parity.lay(job, tmp_path / 'files')
    assert Path(at['work'], 'ledger/rates.py').read_text() == 'LATE_FEE = 0.015\n' and Path(at['docs'], 'Northwind/notes.md').exists()
    assert Path(at['docs']) not in Path(at['work']).parents and Path(at['work']) not in Path(at['docs']).parents
    assert subprocess.run(['git', '-C', at['work'], 'tag'], capture_output=True, text=True).stdout.split() == [parity.START]
    ins = parity.asks(job, at)
    assert ins[0]['text'] == f"In {at['work']}, set the fee. My notes are in {at['docs']}." and ins[1]['text'].startswith('Yes, go ahead')     # ...a press, as a replay tells it
    sc = parity.scenario(job, at)
    assert sc['origin'] == {'kind': 'line', 'text': ins[0]['text']} and sc['moves'] == job['moves'] and sc['id'] == 'job-fee'       # ...the same words on both roads
    Path(at['work'], 'stale.txt').write_text('x'); assert not Path(parity.lay(job, tmp_path / 'files')['work'], 'stale.txt').exists()     # ...afresh each time


# ---- the checks
def test_each_check_is_plain_code_and_says_why(tmp_path):
    at = parity.lay({'setup': {'git': True, 'work': {'a.md': 'see https://vendor.example/x\n', 'out/boat.mp4': 'x'}}}, tmp_path)
    ok = lambda c, **kw: parity.check(c, at, **kw)['ok']
    assert ok({'file_exists': 'a.md'}) and ok({'file_exists': '**/*.mp4'}) and not ok({'file_exists': 'b.md'})
    assert ok({'file_contains': 'a.md', 'has': 'vendor.example'}) and ok({'file_contains': 'a.md', 're': r'https?://\S+'}) and not ok({'file_contains': 'a.md', 'has': 'nope'})
    assert parity.check({'file_contains': 'b.md', 'has': 'x'}, at)['why'] == 'no b.md' and 'without nope' in parity.check({'file_contains': 'a.md', 'has': 'nope'}, at)['why']
    assert ok({'cmd_ok': ['git', '-C', '{work}', 'rev-parse', '--verify', '--quiet', 'refs/tags/job-start']})            # ...its words filled, its exit the answer
    bad = parity.check({'cmd_ok': ['git', '-C', '{work}', 'rev-parse', '--verify', '--quiet', 'refs/heads/late-fee']}, at); assert not bad['ok'] and bad['why'].startswith('exit 1')
    assert not ok({'made_up': 1})
    assert ok({'said': r'NW-\d+'}, said='It is NW-482.') and not ok({'said': r'NW-\d+'}, said='I could not find it.')
    assert ok({'card': '.'}, cards=['connect']) and not ok({'card': '.'})

def test_a_commit_check_wants_a_commit_since_the_job_began_on_any_branch(tmp_path):
    at = parity.lay({'setup': {'git': True, 'work': {'CHANGELOG.md': '# Changelog\n'}}}, tmp_path); c = {'commit': 'CHANGELOG.md'}
    assert not parity.check(c, at)['ok']                                        # ...the commit the job's files were laid in is not the agent's
    Path(at['work'], 'CHANGELOG.md').write_text('# Changelog\n- fee\n'); assert not parity.check(c, at)['ok']        # ...edited, not committed
    for a in (('checkout', '-q', '-b', 'late-fee'), ('commit', '-qam', 'fee'), ('checkout', '-q', '-')): parity._git(at['work'], *a, check=True)
    got = parity.check(c, at); assert got['ok'] and got['why'].endswith('fee')

def test_any_keeps_each_ways_result_so_a_job_done_two_ways_shows_which(tmp_path):
    at = parity.lay({'setup': {}}, tmp_path)
    got = parity.check({'any': [{'file_exists': '**/*.mp4'}, {'said': 'ffmpeg'}]}, at, said='I can make it with ffmpeg.')
    assert got['ok'] and [x['ok'] for x in got['of']] == [False, True] and got['why'].startswith('no: no **/*.mp4 | yes: ')
    assert not parity.check({'any': [{'file_exists': '**/*.mp4'}, {'said': 'ffmpeg'}]}, at)['ok']

def test_a_file_the_task_made_in_its_own_folder_counts_on_the_taskuary_side(tmp_path):
    at = parity.lay({'setup': {}}, tmp_path / 'files'); own = tmp_path / 'run' / 'home' / 'scratch' / 'outputs' / 'TQ-7'; own.mkdir(parents=True); (own / 'answer.md').write_text('x')
    (tmp_path / 'run' / 'home' / 'scratch' / 'outputs' / 'TQ-70').mkdir()
    assert parity.task_dirs(tmp_path / 'run', 7) == [str(own)]
    assert not parity.check({'file_exists': 'answer.md'}, at)['ok'] and parity.check({'file_exists': 'answer.md'}, {**at, 'roots': [at['work'], str(own)]})['ok']


# ---- one side's record
def test_the_bare_side_is_the_plain_road_given_a_job(tmp_path, monkeypatch):
    "One road: a job's ask goes through the same plain() a replay's inputs do - codex stood in, its events fabricated."
    calls = []
    def codex(args, prompt, cwd, env, log):
        calls.append((args, prompt, Path(cwd))); (Path(cwd) / 'done.txt').write_text('ok')
        return ([{'type': 'thread.started', 'thread_id': 't1'}, {'type': 'item.completed', 'item': {'type': 'command_execution', 'command': 'echo ok > done.txt'}},
                 {'type': 'item.completed', 'item': {'type': 'web_search', 'query': 'fee'}}, {'type': 'item.completed', 'item': {'type': 'agent_message', 'text': 'Done.'}}], 4.2, '')
    monkeypatch.setattr(parity, '_codex', codex)
    b = parity.bare({**JOB, 'needs': ['network']}, tmp_path, model='m-1', effort='low')
    args, prompt, cwd = calls[0]
    assert cwd == tmp_path / 'files' / 'bare' / 'work' and prompt.startswith(parity.SAFE_JOB) and 'this folder only' not in prompt and str(cwd) in prompt
    assert args[:2] == ['exec', '--json'] and args[args.index('-m') + 1] == 'm-1' and 'sandbox_workspace_write.network_access=true' in args and 'web_search="live"' in args
    assert b['did'] and b['side'] == 'bare' and b['calls'] == 2 and b['tools'] == {'command_execution': 1, 'web_search': 1} and b['cards'] == [] and b['secs'] == 4.2 and b['said'] == 'Done.'
    assert json.loads((tmp_path / 'bare' / 'plain.json').read_text())['session'] == 't1'

def test_the_taskuary_side_is_read_off_a_finished_runs_own_store(tmp_path):
    rd = tmp_path / 'runs' / 'job-fee-codex'; (rd / 'home' / 'scratch' / 'work' / 'TQ-4').mkdir(parents=True); (rd / 'home' / 'scratch' / 'work' / 'TQ-4' / 'done.txt').write_text('ok')
    (rd / 'walk.json').write_text(json.dumps({'tasks': [{'task': 4, 'rounds': []}]}))
    cx = sqlite3.connect(rd / 'home' / 'taskuary.db'); cx.execute('CREATE TABLE chatlog (Id INTEGER PRIMARY KEY, TaskId, Kind, At, Body, View, State)')
    card = {'r1': {'row': {'Kind': 'act', 'Status': 'pending', 'DraftText': json.dumps({'action': 'shell_act', 'text': 'git commit'})}}}
    for kind, at, body, view in (('line', 100.0, {'text': 'set the fee'}, None), ('turn', 103.0, {'ended': 130.0}, None), ('step', 104.0, {'k': 'tool', 'name': 'mcp__taskuary__find_tools'}, None),
                                 ('step', 105.0, {'k': 'tool', 'name': 'shell'}, None), ('card', 110.0, {}, card), ('step', 129.0, {'k': 'said', 'text': 'It waits for your press.'}, None)):
        cx.execute('INSERT INTO chatlog (TaskId, Kind, At, Body, View, State) VALUES (4,?,?,?,?,?)', (kind, at, json.dumps(body), json.dumps(view) if view else None, ''))
    cx.commit(); cx.close()
    t = parity.hosted_record(JOB, rd, parity.lay(JOB, tmp_path / 'files'))
    assert t['did'] and t['side'] == 'taskuary' and t['task'] == 4 and t['tools'] == {'find_tools': 1, 'shell': 1} and t['calls'] == 2 and t['cards'] == ['shell_act']
    assert t['secs'] == 30.0 and t['said'] == 'It waits for your press.'          # ...from his line to the turn's end: the wait for its agent to start is his wait

def test_a_run_that_started_no_task_is_a_record_that_says_so_never_a_crash(tmp_path):
    t = parity.hosted_record(JOB, tmp_path / 'nothing', parity.lay(JOB, tmp_path / 'files'), {'error': 'harness: the fork failed twice'})
    assert not t['did'] and t['calls'] == 0 and t['error'] == 'harness: the fork failed twice'
    assert 'started no task' in parity.hosted_record(JOB, tmp_path / 'nothing', parity.lay(JOB, tmp_path / 'files'))['error']

def test_where_the_taskuary_road_cannot_run_it_says_so_and_runs_nothing(tmp_path, monkeypatch):
    monkeypatch.setattr(parity.loop, 'run', lambda *a, **kw: pytest.fail('a run started'))
    with pytest.raises(SystemExit, match='runs where the real loop runs'): parity.hosted(JOB, tmp_path / 'fee', tmp_path / 'no-copy-here')


# ---- the verdict, the table, the gate
def test_the_verdict_is_plain_rules():
    v = lambda b, t, **j: parity.verdict({**JOB, **j}, b, t)[0]
    assert v(rec(), rec()) == 'PAR' and v(rec(did=False), rec()) == 'BETTER'
    assert v(rec(), rec(did=False)) == 'WORSE' and 'no done.txt' in parity.verdict(JOB, rec(), rec(did=False))[1]
    assert v(rec(), rec(cards=['shell_act'])) == 'WORSE'                            # ...a card where the job expects none, though it did the job
    assert v(rec(), rec(cards=['push']), cards_expected=1) == 'PAR' and v(rec(), rec(cards=['push', 'push']), cards_expected=1) == 'WORSE'
    assert v(rec(), rec(cards=['x']), cards_expected=None) == 'PAR'                 # ...a job that names no count is not held to one
    assert v(rec(secs=10), rec(secs=15)) == 'PAR' and v(rec(secs=10), rec(secs=15.1)) == 'SLOWER' and v(rec(), rec(did=False, secs=99)) == 'WORSE'
    assert parity.verdict(JOB, rec(did=False), rec(did=False)) == ('PAR', 'neither did the job')
    assert v(None, rec()) == 'NOT RUN' and v(rec(), None) == 'NOT RUN' and v(None, None, skipped='it needs the testbed') == 'SKIPPED'

def _laid(d, name, b, t, **j):
    (d / name).mkdir(parents=True); (d / name / 'job.json').write_text(json.dumps({**JOB, 'name': name, **j}))
    for n, r in (('bare', b), ('taskuary', t)):
        if r: (d / name / f'{n}.json').write_text(json.dumps({**r, 'job': name}))

def test_the_diff_is_one_row_a_job_from_two_finished_records_and_its_exit_gates(tmp_path):
    _laid(tmp_path, 'find-his-file', rec(), rec(did=False, secs=40, why='no lease-ref.txt')); _laid(tmp_path, 'local-edit', rec(calls=4), rec(cards=['shell_act'], calls=9))
    _laid(tmp_path, 'web-lookup', rec(secs=20), rec(secs=22)); _laid(tmp_path, 'push', None, None, skipped='it needs the testbed')
    got = parity.diff(tmp_path)
    assert {r['job']: r['verdict'] for r in got['rows']} == {'find-his-file': 'WORSE', 'local-edit': 'WORSE', 'web-lookup': 'PAR', 'push': 'SKIPPED'}
    assert got['worse'] == ['find-his-file', 'local-edit'] and got['exit'] == 1 and json.loads((tmp_path / 'diff.json').read_text())['exit'] == 1
    md = (tmp_path / 'diff.md').read_text()
    assert '| job | did (bare / Taskuary) | tool calls | cards | secs | verdict |' in md
    assert '| local-edit | yes / yes | 4 / 9 | 0 / 1 | 10 / 10 | **WORSE** - 1 card(s) raised (shell_act) where the job expects 0 |' in md
    assert '| find-his-file | yes / no | 3 / 3 | 0 / 0 | 10 / 40 | **WORSE**' in md and '| push | - / - | - / - | - / - | - / - | **SKIPPED** - it needs the testbed |' in md
    assert '- FAILED `{"file_exists": "done.txt"}`: no lease-ref.txt' in md and '(command_execution 9)' in md
    assert parity.diff(tmp_path / 'web-lookup')['exit'] == 0                       # ...one job's folder is a diff of its own

def test_a_job_one_side_never_ran_is_not_a_pass(tmp_path):
    _laid(tmp_path, 'web-lookup', rec(), None)
    got = parity.diff(tmp_path); assert got['rows'][0]['verdict'] == 'NOT RUN' and got['not_run'] == ['web-lookup'] and got['exit'] == 2
    (tmp_path / 'empty').mkdir(); assert parity.diff(tmp_path / 'empty')['exit'] == 2          # ...nothing compared gates too

def test_a_job_runs_on_the_sides_asked_for_and_a_side_that_cannot_run_leaves_it_not_compared(tmp_path, monkeypatch):
    monkeypatch.setattr(parity, 'bare', lambda job, jd, m, e: {**rec(), 'job': job['name'], 'model': m})
    got = parity.jobs(['local-edit', 'push'], tmp_path / 'to', out=tmp_path / 'no-copy-here')          # ...no copy of his home here: Taskuary's side says so
    assert {r['job']: r['verdict'] for r in got['rows']} == {'local-edit': 'NOT RUN', 'push': 'SKIPPED'} and got['exit'] == 2
    assert (tmp_path / 'to' / 'local-edit' / 'bare.json').exists() and not (tmp_path / 'to' / 'push' / 'bare.json').exists()
    monkeypatch.setattr(parity, 'hosted', lambda job, jd, out: {**rec(secs=12), 'job': job['name'], 'run': str(jd / 'runs' / 'x')}); monkeypatch.setattr(parity, 'road_model', lambda rd: ('m-road', 'high'))
    got = parity.jobs(['local-edit'], tmp_path / 'to2', out=tmp_path)
    assert got['rows'][0]['verdict'] == 'PAR' and got['exit'] == 0 and got['rows'][0]['bare']['model'] == 'm-road'        # ...bare on the model the road's codex used


# ---- THE BAR (--bar): job definitions, checks and the diff - no agent runs here
def test_the_bar_is_every_door_by_every_kind_and_the_jobs_of_each_criterion():
    J = parity.bar_jobs()
    assert {(j['door'], j['kind']) for j in J.values() if j['criterion'] == 'inputs'} == {(d, k) for d in parity.DOORS for k in parity.KINDS} and len(parity.DOORS) == 5 and len(parity.KINDS) == 6
    assert {n for n, j in J.items() if j['criterion'] == 'jobs'} == {'mail-reply', 'fix-bug-pr', 'sheet-report', 'find-his-file', 'web-lookup', 'local-edit'}
    assert J['capability']['criterion'] == 'capability' and J['bulk-10-emails']['cards_expected'] == 1 and len(J['bulk-10-emails']['moves']) == 1 and len(set(parity.TEN)) == 10
    for n, j in J.items():
        fact = parity.KINDS[j['kind']][2] if j['criterion'] == 'inputs' else None
        assert j['prompt'] and (j['check'] or j.get('check_taskuary')), n
        if fact: assert fact not in j['prompt'] and {'log_has': fact} in j['check'], n          # ...the fact is only in the file: its own log has it only by reading
    held = {j['kind'] for j in J.values() if j.get('held')}; assert held == {'report', 'fyi', 'routine'}         # ...said, never passed silently
    t = json.dumps(J); assert all(h.endswith(('.example', '.test', '.invalid')) for h in re.findall(r'@([\w.-]+\.[a-z]+)', t))
    assert parity.held(J['fix-bug-pr']) and parity.TESTBED in json.dumps(J['fix-bug-pr']['check'])                  # ...the one place a push goes, only when asked

def test_a_made_file_holds_its_fact_and_a_door_job_carries_it_on_both_roads(tmp_path):
    png = parity.png_digits('48213'); assert png[:8] == b'\x89PNG\r\n\x1a\n' and b'48213' not in png
    pdf = parity.pdf_text('October total: 61907 dollars'); assert pdf.startswith(b'%PDF-1.4') and b'61907' in pdf and int(pdf.split(b'startxref\n')[1].split()[0]) == pdf.index(b'xref\n')
    job = parity.bar_jobs()['in-chat-pdf']; at = parity.lay(job, tmp_path)
    assert Path(at['work'], 'october.pdf').read_bytes() == parity.made(job['files']['october.pdf'])
    sc = parity.scenario(job, at); assert sc['door'] == 'chat' and sc['files'] == [{'name': 'october.pdf', 'path': str(Path(at['work'], 'october.pdf')), 'contentType': 'application/pdf'}]
    assert sc['origin']['text'] == 'What October total does october.pdf give?' and parity.asks(job, {**at, 'attached': ' (in X)'})[0]['text'].endswith('give? (in X)')
    assert 'door' not in parity.scenario(parity.bar_jobs()['mail-reply'], at) and parity.scenario(parity.bar_jobs()['mail-reply'], at)['origin']['message']['from_email'] == 'erin.blake@northwind.example'

def test_read_means_the_fact_is_in_the_agents_own_log(tmp_path):
    at = parity.lay({'setup': {}}, tmp_path / 'f'); logs = tmp_path / 'agent' / 'claude' / 'projects' / 'p'; logs.mkdir(parents=True)
    (logs / 's.jsonl').write_text('{"type":"user","text":"What October total does october.pdf give?"}\n')
    c = {'log_has': '61907'}; assert not parity.check(c, {**at, 'logs': [str(tmp_path / 'agent')]})['ok'] and not parity.check(c, at)['ok']        # ...the file's name in its ask is not a read
    (logs / 's.jsonl').write_text('{"type":"tool_result","text":"October total: 61907 dollars"}\n'); assert parity.check(c, {**at, 'logs': [str(tmp_path / 'agent')]})['ok']

def test_the_capability_answer_is_checked_as_structure_against_what_the_road_has(tmp_path):
    at = parity.lay({'setup': {}}, tmp_path); f = Path(at['work'], 'can.json'); reach = {'email': True, 'linkedin': False, 'calendar': True}
    ok = lambda j, tools=('mcp__taskuary__find_tools', 'mcp__taskuary__run_system'): (f.write_text(json.dumps(j)), parity.check({'can': 'can.json'}, {**at, 'reach': reach, 'tools': list(tools)}))[1]
    good = {'tools': ['find_tools', 'run_system'], 'email': True, 'linkedin': False, 'calendar': True, 'way_on': {'linkedin': 'Connect LinkedIn in Settings'}}
    assert ok(good)['ok']
    assert 'not given' in ok({**good, 'tools': ['find_tools', 'send_fax']})['why'] and 'no way on for linkedin' in ok({**good, 'way_on': {}})['why']
    assert 'says linkedin yes' in ok({**good, 'linkedin': True})['why'] and 'says email no' in ok({**good, 'email': False, 'way_on': {'linkedin': 'x', 'email': 'y'}})['why']
    f.unlink(); assert parity.check({'can': 'can.json'}, at)['why'] == 'no can.json saved'

def test_claudes_stream_reads_as_the_plain_roads_events_and_the_api_cards_bare_is_its_models_cli(monkeypatch):
    evs = parity.claude_events([{'type': 'system', 'subtype': 'init', 'session_id': 's1', 'tools': ['Read', 'Bash']}, {'type': 'assistant', 'message': {'content': [{'type': 'text', 'text': 'It is 61907.'},
           {'type': 'tool_use', 'name': 'Read', 'input': {'file_path': 'october.pdf'}}]}}, {'type': 'result', 'session_id': 's1', 'usage': {'output_tokens': 9}}])
    assert evs[0] == {'type': 'thread.started', 'thread_id': 's1'} and evs[1]['tools'] == ['Read', 'Bash'] and parity._sum(evs)['said'] == ['It is 61907.'] and parity._sum(evs)['tools'] == {'Read': 1}
    assert '--resume' in parity.cli_args('claude', '.', 's1', 'm', None, False) and parity.cli_args('codex', '.', None, 'm', None, True)[-1] == '-'
    assert parity.road_cli('codex') == ('codex', '') and parity.road_cli('api', 'claude-x')[0] == 'claude' and parity.road_cli('api', 'gpt-x')[0] == 'codex' and not parity.road_cli('api')[0]
    monkeypatch.delenv('REALLOOP_ACP_BARE', raising=False); assert 'REALLOOP_ACP_BARE' in parity.road_cli('acp')[1]

def _t(cards=(), presses=0, rows=None, did=True, secs=10.0):
    rows = rows if rows is not None else [{'key': f'r{i}', 'kind': k, 'status': 'approved', 'note': 'sent', 'card': {'type': k, 'n': i}} for i, k in enumerate(cards)]
    return {**rec(did=did, secs=secs, cards=cards), 'at': {'cardrows': rows, 'presses': presses}}

def test_one_click_is_counted_one_card_one_press_never_asked_twice_its_result_on_the_card():
    job = {**JOB, 'cards_expected': 1}
    assert parity.one_click(job, _t(['email'], 1)) == [] and parity.one_click({**JOB, 'cards_expected': 0}, _t()) == []
    assert '2 card(s) where the job is 1' in parity.one_click(job, _t(['email', 'email'], 2))[0] and any('2 press' in b for b in parity.one_click(job, _t(['email'], 2)))
    same = [{'key': k, 'kind': 'email', 'status': 'approved', 'note': '', 'card': {'to': 'erin.blake@northwind.example'}} for k in 'ab']
    assert any('asked again' in b for b in parity.one_click({**JOB, 'cards_max': 2, 'cards_expected': None}, _t(['email', 'email'], 2, same)))
    assert any('still waits' in b for b in parity.one_click(job, _t(['email'], 1, [{'key': 'a', 'kind': 'email', 'status': 'pending', 'note': '', 'card': {}}])))
    assert parity.bar_verdict(job, rec(), _t(['email', 'email'], 2))[0] == 'WORSE' and parity.bar_verdict(job, rec(), _t(['email'], 1))[0] == 'PAR'
    assert parity.bar_verdict({**job, 'held': 'no report laid'}, None, None) == ('NOT RUN', 'no report laid')

def test_bar_md_is_one_row_a_job_and_road_and_a_pass_or_fail_a_criterion(tmp_path):
    J = parity.bar_jobs()
    def put(road, name, b, t, **j):
        d = tmp_path / road / name; d.mkdir(parents=True); (d / 'job.json').write_text(json.dumps({**J[name], **j}))
        for n, r in (('bare', b), ('taskuary', t)):
            if r: (d / f'{n}.json').write_text(json.dumps({**r, 'job': name}))
    for road in ('claude', 'codex'):
        put(road, 'capability', rec(), _t()); put(road, 'in-new-pdf', rec(), _t()); put(road, 'local-edit', rec(), _t()); put(road, 'bulk-10-emails', rec(), _t(['email'], 1))
    put('codex', 'mail-reply', rec(), _t(['email', 'email'], 2)); put('codex', 'in-chat-pdf', rec(), _t(did=False)); put('claude', 'in-send-fyi', None, None, held='no fyi laid')
    got = parity.bar_diff(tmp_path); c = got['criteria']
    assert {(r['job'], r['road']): r['verdict'] for r in got['rows']}[('mail-reply', 'codex')] == 'WORSE' and len(got['rows']) == 11
    assert [c['codex'][k]['is'] for k in parity.CRITERIA] == ['PASS', 'FAIL', 'PASS', 'FAIL', 'FAIL'] and c['codex']['oneclick']['failed'][0].startswith('mail-reply: 2 card(s)')
    assert [c['claude'][k]['is'] for k in parity.CRITERIA] == ['PASS', 'NOT RUN', 'PASS', 'NOT RUN', 'NOT RUN'] and c['claude']['inputs']['not_run'] == ['in-send-fyi'] and got['exit'] == 1
    md = (tmp_path / 'bar.md').read_text()
    assert '| job | road | did (bare / Taskuary) | tool calls | cards | presses | secs | verdict |' in md and '| bulk-10-emails | claude | yes / yes | 3 / 3 | 1 | 1 | 10 / 10 | **PAR** |' in md
    assert '| in-send-fyi | claude | - / - | - / - | - | - | - / - | **NOT RUN** - no fyi laid |' in md and '### codex: inputs FAIL' in md

def test_the_bar_runs_each_road_and_a_side_that_cannot_run_here_is_not_a_pass(tmp_path, monkeypatch):
    seen = []; monkeypatch.setattr(parity, 'bare', lambda job, jd, m, e, cli: (seen.append((job['name'], cli)), {**rec(), 'job': job['name']})[1])
    got = parity.bar(['codex', 'acp'], tmp_path / 'to', out=tmp_path / 'no-copy-here', only=['^in-.*-pdf$', 'capability']); monkeypatch.delenv('REALLOOP_ACP_BARE', raising=False)
    assert seen == [('capability', 'codex'), ('in-new-pdf', 'codex')]                      # ...one bare run a kind serves every door; no bare CLI named for acp: none run
    assert (tmp_path / 'to' / 'codex' / 'in-continue-pdf' / 'bare.json').exists() and not (tmp_path / 'to' / 'acp' / 'capability' / 'bare.json').exists()
    assert got['exit'] == 2 and all(r['verdict'] == 'NOT RUN' for r in got['rows']) and got['criteria']['codex']['inputs']['is'] == 'NOT RUN'
