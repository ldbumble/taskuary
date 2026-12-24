"""Next-day continuity reuses saved records, without automatic checkpoint/summarizer jobs."""
import io
import json
from unittest import mock

import pytest
from fastapi.testclient import TestClient

from taskuary import agents, continuity, general, guard, llm, server, terminal, turnend
from taskuary.store import MemoryStore, SQLiteStore
from backups_fixture import set_backups


def task(store, **fields):
    return store.create_task({'Title': 'Prepare item numbers', 'Kind': 'general', 'Status': 'open', **fields}, 'owner')


CONNS = {}


@pytest.fixture(autouse=True)
def connections():
    """A brain is a connected CLI tool (config.toml's cli_connections), never a profile row - so that is what connect() writes."""
    from taskuary import config
    real = config.load; CONNS.clear()
    with mock.patch.object(config, 'load', side_effect=lambda: {**real(), 'cli_connections': dict(CONNS)}), \
         mock.patch.object(agents, 'connection_brains', getattr(agents.connection_brains, 'real', agents.connection_brains)):
        yield CONNS


def connect(store, name='claude', args=None):
    CONNS[name] = {'cmd': name, 'args': args or (['exec'] if name == 'codex' else ['-p'])}


def brain(text='The numbers are collected. Next: prepare a summary.', sid='native-thread'):
    def answer(*a, **kw): return text
    answer.session_id = sid
    return answer


@pytest.mark.parametrize('provider', ['claude', 'codex'])
def test_database_reopen_restores_exact_native_thread_and_model(tmp_path, provider):
    db = tmp_path / 'tasks.db'; store = SQLiteStore(db); connect(store, provider)
    tid = task(store)
    with mock.patch.object(llm, 'build_llm', return_value=brain()):
        session = general.GeneralSession(store, tid, pick=f'cli:{provider}', model='chosen-model')
        session.send_prompt('Collect item numbers')
    store.close()
    fresh = SQLiteStore(db)
    try:
        resumed = general.GeneralSession(fresh, tid)
        assert resumed.pick == f'cli:{provider}' and resumed.model == 'chosen-model'
        assert resumed.cli_sid == 'native-thread'
        with mock.patch.object(llm, 'build_llm', return_value=brain()) as build:
            resumed.send_prompt('Continue with the summary')
        assert build.call_args.kwargs['resume'] == 'native-thread'
        assert 'Collect item numbers' in build.call_args.kwargs['fallback_user']
        assert general.default_pick(fresh, fresh.get_task(tid)) == f'cli:{provider}'
    finally: fresh.close()


def test_provider_switch_and_changed_configuration_do_not_reuse_a_foreign_thread():
    store = MemoryStore(); connect(store); connect(store, 'codex'); tid = task(store)
    session = general.GeneralSession(store, tid, pick='cli:claude')
    session.cli_sid = 'claude-only'; session._remember_session()
    session.select_provider(pick='cli:codex')
    assert session.cli_sid == ''
    session.cli_sid = 'codex-only'; session._remember_session()
    connect(store, 'codex', ['exec', '-c', 'profile="other"'])
    with mock.patch.object(llm, 'build_llm', return_value=brain(sid='new-context')) as build:
        session.send_prompt('Continue')
    assert not build.call_args.kwargs.get('resume')
    assert store.saved_session(tid)['NativeId'] == 'new-context'
    connect(store, 'codex')
    assert general.GeneralSession(store, tid).cli_sid == ''
    store.delete_task(tid)
    assert store.saved_session(tid) is None


def test_missing_native_session_falls_back_to_saved_history_and_says_so():
    store = MemoryStore(); connect(store); tid = task(store)
    store.add_comment(tid, 'owner', general.USER_TYPE, 'Use the August period, not September.')
    session = general.GeneralSession(store, tid, pick='cli:claude')
    session.cli_sid = 'expired'; session._remember_session()
    failed = mock.Mock(side_effect=RuntimeError('session not found'))
    seen = {}
    def restored(system, user, **kw): seen['user'] = user; return 'Continuing the August report.'
    restored.session_id = 'replacement'
    with mock.patch.object(llm, 'build_llm', side_effect=[failed, restored]):
        session.send_prompt(continuity.RESUME_PROMPT, as_owner=False)
    assert 'August period' in seen['user'] and continuity.RESUME_PROMPT in seen['user']
    assert session.info()['resume_notice']
    assert store.saved_session(tid)['NativeId'] == 'replacement'


def test_a_start_the_wall_held_keeps_its_conversation():
    """The owner's live app, 2026-12-08: at his restart every agent start waited for the wall to go on his folders, and each was read as "could
    not resume": the task's conversation was dropped and the next turn began a fresh one. Nothing was asked of it - it is kept for the retry."""
    from taskuary import sandbox
    store = MemoryStore(); connect(store); tid = task(store)
    session = general.GeneralSession(store, tid, pick='cli:claude')
    session.cli_sid = 'live'; session._remember_session()
    def held(system, user, **kw):
        try: raise sandbox.WallError('the wall is still going on your folders (0 of 3 done)')
        except OSError as e: raise RuntimeError('claude-agent-acp did not start') from e
    again = mock.Mock(return_value='Started over.')
    with mock.patch.object(llm, 'build_llm', side_effect=[held, again]), pytest.raises(Exception):
        session.send_prompt('Carry on')
    assert not again.called and not session.info()['resume_notice']
    assert session.cli_sid == 'live' and store.saved_session(tid)['NativeId'] == 'live'


def test_the_fresh_conversation_is_the_same_turn_under_the_same_instructions(tmp_path):
    """The retry was a second copy of the turn's assembly, written by hand, and it had drifted (the spine audit, 2026-11-09): the fresh
    conversation was not told of the files sent with the turn, and was built without the right to look things up or its place among the
    open CLIs. It is the one turn asked again: no id to resume, and the conversation said in full."""
    store = MemoryStore(); connect(store); tid = task(store)
    store.add_comment(tid, 'owner', general.USER_TYPE, 'Use the August period, not September.')
    f = tmp_path / 'numbers.csv'; f.write_text('a,b')
    session = general.GeneralSession(store, tid, pick='cli:claude')
    session.cli_sid = 'expired'; session._remember_session()
    seen = []
    def failed(system, user, **kw): seen.append((system, user)); raise RuntimeError('session not found')
    def restored(system, user, **kw): seen.append((system, user)); return 'Continuing the August report.'
    restored.session_id = 'replacement'
    with mock.patch.object(llm, 'build_llm', side_effect=[failed, restored]) as build:
        session.send_prompt('Carry on with these', attachments=[str(f)])
    (first, turn), (again, whole) = seen
    assert again == first, 'one set of instructions, whichever conversation hears them'
    assert 'August period' not in turn and 'August period' in whole
    assert all('ATTACHED FILES' in u and 'numbers.csv' in u for u in (turn, whole))
    a, b = (c.kwargs for c in build.call_args_list)
    assert a['resume'] == 'expired' and b['resume'] is None
    assert {**a, 'resume': None} == b and b['keep'] == f'general:{tid}' and 'August period' in b['fallback_user']


def test_a_session_closed_under_its_turn_stops_it_and_starts_no_fresh_conversation():
    """Mark done on a working agent closes its session and its CLI dies under the turn: that is a stop, never "could not resume" - the whole
    turn was said again to a fresh conversation on the closed task, and its answer landed there 25 s later (the agent walk, 2026-11-09)."""
    import threading
    store = MemoryStore(); connect(store); tid = task(store)
    session = general.GeneralSession(store, tid, pick='cli:claude')
    session.cli_sid = 'live'; session._remember_session()
    def killed(system, user, **kw): session.close(learn=False, report=False); raise RuntimeError('the agent process ended')
    again = mock.Mock(return_value='Both drafts are still waiting for your Send.')
    stop = threading.Event()
    with mock.patch.object(llm, 'build_llm', side_effect=[killed, again]), pytest.raises(general.Stopped):
        session.send_prompt('Carry on', cancel=stop)
    assert not again.called, 'nothing was asked of a second conversation'
    assert stop.is_set(), 'the turn is told to stop: a brain with no process to kill reads this'
    assert not [c for c in store.list_comments(tid, internal=True) if c.get('ActorType') == general.ASSISTANT_TYPE]


# Exercise the fallback mechanics on simulated non-subscription providers.
@mock.patch("taskuary.brainroute.subscription", new=lambda store, pick: False)
def test_backup_provider_receives_history_without_primary_session_id():
    store = MemoryStore(); connect(store); connect(store, 'codex')
    set_backups(store, 'cli:codex')
    seen = {}
    def make(st, name, *args, **kw):
        seen[name] = kw.get('resume')
        if name == 'claude': return mock.Mock(side_effect=RuntimeError('provider unavailable'))
        def backup(system, user, **kw): seen['context'] = user; return 'Restored'
        backup.session_id = 'codex-thread'
        return backup
    with mock.patch.object(llm, 'make_cli_llm', side_effect=make), mock.patch.object(agents, 'availability_failure', return_value=True):
        answer = llm._build_llm(store, pick='cli:claude', resume='claude-thread', fallback_user='The complete saved conversation')
        assert answer('system', 'Continue') == 'Restored'
    assert seen == {'claude': 'claude-thread', 'codex': None, 'context': 'The complete saved conversation'}
    assert answer.last_pick == 'cli:codex' and answer.session_id == 'codex-thread'


def test_backup_brains_do_not_retry_the_same_cli_under_another_profile_name():
    # LEGACY picks naming profiles (`cli:<profile>`, saved before brains named tools) still run by their rows
    store = MemoryStore()
    store.upsert_agent('coding', 'coding', 'cli', json.dumps({'cmd': 'claude', 'args': ['-p']}))
    store.upsert_agent('researcher', 'research', 'cli', json.dumps({'cmd': 'claude', 'args': ['-p']}))
    store.upsert_agent('codex', 'coding', 'cli', json.dumps({'cmd': 'codex', 'args': ['exec']}))
    set_backups(store, 'cli:researcher,cli:codex')
    made = []
    def make(st, name, *args, **kw):
        made.append(name)
        if name == 'coding': return mock.Mock(side_effect=RuntimeError('provider unavailable'))
        return lambda *a, **k: 'Codex answered'
    with mock.patch.object(llm, 'make_cli_llm', side_effect=make), \
         mock.patch.object(agents, 'availability_failure', return_value=True):
        answer = llm._build_llm(store, pick='cli:coding')
        with pytest.raises(RuntimeError, match='provider unavailable'):
            answer('system', 'question')
    assert made == ['coding']


@pytest.mark.parametrize('provider', ['claude', 'codex'])
def test_runner_uses_exact_resume_id_and_keeps_existing_permissions(provider):
    process = mock.Mock()
    process.stdin = io.StringIO(); process.stderr = io.StringIO()
    process.stdout = io.StringIO(json.dumps({'type': 'result', 'result': 'Ready', 'session_id': 'native-thread'}) + '\n')
    process.returncode = 0
    args = ['exec', '--sandbox', 'read-only'] if provider == 'codex' else ['-p', '--tools', '']
    with mock.patch.object(agents, '_resolve_cmd', return_value=[provider]), mock.patch.object(agents, '_git', return_value=''), \
         mock.patch('taskuary.spawn.popen', return_value=process) as launched:
        agents.run_cli({'cmd': provider, 'args': args}, 'Continue', lambda *a: None, resume='native-thread')
    cmd = launched.call_args.args[0]
    if provider == 'codex':
        assert cmd[-4:] == ['resume', 'native-thread', '--json', '-']
        assert cmd[cmd.index('--sandbox') + 1] == 'read-only'
    else:
        assert cmd[-2:] == ['--resume', 'native-thread']
        assert cmd[cmd.index('--tools') + 1] == ''
    assert '--last' not in cmd


def test_previous_work_uses_saved_recaps_excludes_finished_and_busy_and_prioritizes_review():
    store = MemoryStore()
    resumed = task(store); ready = task(store, Title='Ready report', Status='waiting')
    finished = task(store, Status='done'); dock = task(store, SourceRef='assistant:dock'); working = task(store)
    for tid in (resumed, ready, finished, dock, working):
        store.add_comment(tid, 'assistant', general.ASSISTANT_TYPE, 'The figures are ready. Waiting for your review.')
    rid = store.add_review({'TaskId': ready, 'Kind': 'action', 'Status': 'pending', 'DraftText': '{"action":"save_skill"}'})
    live = mock.Mock(task_id=working, alive=True, mode='assistant', busy=True)
    with mock.patch.dict(terminal.SESSIONS, {'working': live}, clear=True):
        rows = continuity.previous_work(store)
    assert {r['taskId'] for r in rows} == {resumed, ready}
    assert next(r for r in rows if r['taskId'] == ready)['reviewId'] == rid
    assert next(r for r in rows if r['taskId'] == resumed)['action'] == 'resume'


def test_resume_rechecks_pending_reviews_and_never_starts_work_for_them():
    store = MemoryStore(); tid = task(store)
    rid = store.add_review({'TaskId': tid, 'Kind': 'action', 'Status': 'pending', 'DraftText': '{}'})
    with mock.patch.object(server, 'store', store), mock.patch.object(general, 'start_session') as start:
        out = TestClient(server.app).post(f'/api/tasks/{tid}/resume').json()
    assert out['action'] == 'review' and out['reviewId'] == rid and not start.called
    assert guard.denied('POST', f'/api/tasks/{tid}/resume')


def test_resume_starts_once_after_owner_click_and_reopens_a_finished_task():
    store = MemoryStore(); tid = task(store); finished = task(store, Status='done')
    dismissed = task(store, Status='dropped'); seen = []
    session = mock.Mock()
    def start(st, task_id, *a, **kw):
        assert turnend.starting(store, task_id); seen.append(task_id); return session
    with mock.patch.object(server, 'store', store), mock.patch.object(general, 'provider_options', return_value=[{}]), \
         mock.patch.object(general, 'start_session', side_effect=start), mock.patch.dict(terminal.SESSIONS, {}, clear=True):
        client = TestClient(server.app)
        assert client.post(f'/api/tasks/{dismissed}/resume').status_code == 409
        # a task the agent finished and closed is still a conversation the owner can pick back up -
        # and picking it up means there is live work again, so it comes back to the work tab
        assert client.post(f'/api/tasks/{finished}/resume').status_code == 200
        assert store.get_task(finished)['Status'] == 'in_progress'
        assert client.post(f'/api/tasks/{tid}/resume').status_code == 200
        turnend.start(store, tid)
        try: assert client.post(f'/api/tasks/{tid}/resume').json()['action'] == 'open'
        finally: turnend.unstart(store, tid)
    assert seen == [finished, tid]
    kw = session.send_prompt.call_args.kwargs
    assert (kw['as_owner'], kw['echo'], kw.get('delivery_instructions')) == (False, False, None)


def test_a_conversation_its_cli_no_longer_has_is_one_plain_line_and_the_turn_runs_in_full():
    """The owner's chat after a restart, 2026-11-16: the CLI no longer had the saved conversation (agents.Gone, on either road). The turn runs on a
    fresh one told the whole conversation, and the chat says it in one plain line - the coding pane's - never the CLI's error."""
    from taskuary import agents
    store = MemoryStore(); connect(store); tid = task(store)
    store.add_comment(tid, 'owner', general.USER_TYPE, 'Use the August period, not September.')
    session = general.GeneralSession(store, tid, pick='cli:claude')
    session.cli_sid = 'gone-conv'; session._remember_session()
    failed = mock.Mock(side_effect=agents.Gone('gone-conv'))
    seen = {}
    def fresh(system, user, **kw): seen['user'] = user; return 'Continuing the August report.'
    fresh.session_id = 'replacement'
    with mock.patch.object(llm, 'build_llm', side_effect=[failed, fresh]) as build:
        session.send_prompt('and the totals?')
    assert build.call_args_list[0].kwargs['resume'] == 'gone-conv' and not build.call_args_list[1].kwargs['resume']
    assert 'August period' in seen['user'] and 'and the totals?' in seen['user']
    notes = [c['Body'] for c in store.list_comments(tid)]
    assert notes.count(agents.GONE_LINE) == 1 and not any('No conversation found' in n for n in notes)
    assert not session.info()['resume_notice'] and session.cli_sid == 'replacement'


# THE FILES A TURN CARRIES, EACH IN ONE BLOCK OF THE ONE WORDING (the prompt-shape round, 2026-11-18): the first turn named an attached file three
# times - twice in his line's own block and once more under "(read these when relevant)", a second wording of the block with_files writes. The
# turn adds the block for each file no block in it carries; a path met in his words is not a block - "compare /d/a.pdf.bak with it" names no a.pdf
def _blocked(user):
    "Each file the files blocks of a turn name, as often as they name it."
    return general.prompt_files(user)


def _turn_with(words, resumed):
    import tempfile
    from pathlib import Path
    store = MemoryStore(); connect(store); tid = task(store)
    d = Path(tempfile.mkdtemp()); f = d / 'a.pdf'; f.write_text('x'); (d / 'a.pdf.bak').write_text('y')
    session = general.GeneralSession(store, tid, pick='cli:claude')
    if resumed: session.cli_sid = 'live'; session._remember_session()
    seen = []
    def answered(system, user, **kw): seen.append(user); return 'Read it.'
    answered.session_id = 'live'
    with mock.patch.object(llm, 'build_llm', return_value=answered):
        session.send_prompt(words.format(d=d), attachments=[str(f)])
    return seen[0], str(f.resolve())


@pytest.mark.parametrize('resumed', [False, True])
def test_an_attached_file_is_named_once_in_one_block_of_the_one_wording(resumed):
    user, f = _turn_with('read this', resumed)
    assert 'when relevant' not in user, user
    assert _blocked(user).count(f) == 1, user


@pytest.mark.parametrize('resumed', [False, True])
def test_a_path_in_his_words_that_begins_with_the_files_path_still_leaves_the_file_named(resumed):
    user, f = _turn_with('compare {d}/a.pdf.bak with it', resumed)
    assert _blocked(user).count(f) == 1, user


# A LINE STEERED INTO A TURN AT WORK READS AS THE SAME LINE AT REST (the prompt-shape round, 2026-11-18): steered in it arrived bare - a file-only
# line as blank lines and then the block, no "the owner says" - where at rest the same line is framed as his. One frame over what one steer takes;
# a steer that finds nothing taken (a line the steer before it already took) sends nothing, never a bare frame into the turn
def _steered(store, tid, session):
    from taskuary import clipool
    got = []
    with mock.patch.object(session, 'can_steer', return_value=True), \
         mock.patch.object(clipool, 'steer', side_effect=lambda keep, said: got.append(said() if callable(said) else said) or True):
        session.steer()
    return got


@pytest.mark.parametrize('words', ['read this'])
def test_a_steered_line_reads_as_the_same_line_at_rest(words):
    at_rest, f = _turn_with(words, resumed=True)
    store = MemoryStore(); connect(store); tid = task(store)
    session = general.GeneralSession(store, tid, pick='cli:claude')
    general.wait_line(store, tid, words, [f])
    [steered] = _steered(store, tid, session)
    from taskuary import events
    assert steered.startswith(events.HEAD) and f'The owner wrote in this chat:\n{words}' in steered, steered
    assert f'The owner wrote in this chat:\n{words}' in at_rest, at_rest[-300:]          # ...one shape, at rest and steered in
    assert _blocked(steered) == [f]


def test_lines_one_steer_takes_go_under_one_frame_and_a_steer_that_took_nothing_sends_nothing():
    store = MemoryStore(); connect(store); tid = task(store)
    session = general.GeneralSession(store, tid, pick='cli:claude')
    general.wait_line(store, tid, 'use the March export', [])
    general.wait_line(store, tid, 'and leave Payworth out', [])
    first, second = _steered(store, tid, session) + _steered(store, tid, session)
    from taskuary import events
    assert first.count(events.HEAD) == 1 and 'use the March export' in first and 'and leave Payworth out' in first, first
    assert second == '', 'the second steer found its line taken by the first: nothing goes into the turn'


def test_a_resumed_conversation_hears_only_what_is_new_and_a_fresh_one_hears_the_replay_once():
    """THE CLI'S OWN HISTORY IS THE TRANSCRIPT (design gate, item 8): a conversation picked back up by its id is told what came in since -
    his new line - never Taskuary's chat rows again; one that cannot be picked up (no id) hears them, once."""
    store = MemoryStore(); connect(store); tid = task(store)
    store.add_comment(tid, 'owner', general.USER_TYPE, 'Erin Blake wants the August figures.')
    store.add_comment(tid, 'assistant', general.ASSISTANT_TYPE, 'Pulled the August ledger totals for Erin.')
    seen = []
    def heard(system, user, **kw): seen.append(user); return 'Sent the summary to Gail Moreno.'
    heard.session_id = 'kept-thread'
    session = general.GeneralSession(store, tid, pick='cli:claude')
    session.cli_sid = 'kept-thread'; session._remember_session()
    with mock.patch.object(llm, 'build_llm', return_value=heard):
        session.send_prompt('Now send Gail Moreno the summary.')
    assert 'Now send Gail Moreno the summary.' in seen[0]
    assert 'August figures' not in seen[0] and 'Pulled the August ledger' not in seen[0], 'its own history carries them'
    fresh = general.GeneralSession(store, tid, pick='cli:claude'); fresh.cli_sid = ''
    with mock.patch.object(continuity, 'can_resume', return_value=False), mock.patch.object(llm, 'build_llm', return_value=heard):
        fresh.send_prompt('And copy Erin.')
    assert seen[1].count('Erin Blake wants the August figures.') == 1 and seen[1].count('Pulled the August ledger totals') == 1
