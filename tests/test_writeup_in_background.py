"""The write-up runs behind the press (writeup.py, 2026-10-20): Mark done on a live agent, Close agent and Stop and save return at
once, and the server's own job harvests the session, writes it up and - for a close - closes the task. It leaves exactly what the
two requests the page used to make left; a close pressed meanwhile waits for it and never ends the session unharvested; a
restart mid-job finishes from the saved harvest; a write-up that fails still closes and says so on the task."""
import json, re, threading, time
from unittest import mock

import pytest
from fastapi.testclient import TestClient

from taskuary import handbook, skills, server, terminal, writeup, wrapup
from taskuary.store import MemoryStore

SESSION = 'matched the hardware store to vendor 87, expense account 6120, created bill 1043 for 84.10. ' * 8


def brain(system, user, **kw):
    if 'determination' in str(system):
        return json.dumps({'determination': 'Matched the charge.', 'actions': 'Created bill 1043', 'summary': 'Posted the bill.', 'outcome': 'did_work'})
    return json.dumps({'entries': [], 'skill': None})


def rows(s):
    """Every row of every table, without the clock, the session id, file names stamped with it, or an event's clock-made key (press:<ns>)."""
    out = {}
    for (name,) in s.cx.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"):
        if name in ('setting', 'operation', 'change_gen'): continue   # the job's own record (emptied), the proposal ids, a count of writes
        cur = s.cx.execute(f'SELECT * FROM "{name}"'); cols = [d[0] for d in cur.description]
        keep = [i for i, c in enumerate(cols) if not (c.endswith('At') or c.endswith('Time') or c in ('Detail', 'OperationId', 'Version'))]
        out[name] = sorted(re.sub(r'[0-9a-f]{64}', 'H', re.sub(r'\d{8}-\d{6}-\d{6}|\d{4}-\d\d-\d\d \d\d:\d\d:\d\d|:\d{16,}', 'TS', json.dumps([r[i] for i in keep], default=str)))
                           for r in cur.fetchall())
    return out


@pytest.fixture
def world(monkeypatch, tmp_path):
    monkeypatch.setattr(handbook, 'enabled', lambda store: False)
    monkeypatch.setattr(skills, 'folder', lambda: tmp_path / 'skills')
    monkeypatch.setattr(writeup, '_folder', lambda store: str(tmp_path))
    closed, order = [], []
    def transcript_for(store, tid): order.append('harvest'); return SESSION, 'coding', f'sid-{tid}'
    def close(sid, behind=False, then=None): order.append('close'); closed.append(sid); return True
    stack = [mock.patch('taskuary.terminal.transcript_for', transcript_for), mock.patch('taskuary.terminal.close', close),
             mock.patch('taskuary.terminal.session_for', lambda tid, *_: None), mock.patch('taskuary.llm.build_llm', return_value=brain)]
    for p in stack: p.start()
    def make():
        s = MemoryStore(); monkeypatch.setattr(server, 'store', s)
        tid = s.create_task({'Title': 'Post the hardware store charge', 'Kind': 'coding', 'Status': 'in_progress'}, 'owner')
        return s, tid
    yield make, order
    for p in stack: p.stop()
    writeup._JOBS.clear(); writeup._STATE.clear()


def held(gate):
    """The write-up held once its harvest is saved, until `gate` is set - held on an Event, never timed (the owner, 2026-12-11: "Test the
    code not the speed"): a press that waited for the write-up would come back only once the hold ran out, the write-up done."""
    real = wrapup.wrap
    def wrap(store, tid_, **k):
        def saved(h): k['on_harvest'](h); gate.wait(30)
        return real(store, tid_, **{**k, 'on_harvest': saved})
    return mock.patch.object(wrapup, 'wrap', wrap)


def press_close_today(c, tid):
    c.post(f'/api/tasks/{tid}/wrap', json={'close': False, 'no_reply': True})
    op = c.post('/api/operations', json={'kind': 'task.complete', 'target': tid, 'params': {}}).json()
    c.post(f"/api/operations/{op['id']}/execute", json={'version': op['version']})


def test_mark_done_in_the_background_leaves_what_the_two_requests_left(world):
    make, order = world
    s, tid = make(); c = TestClient(server.app)
    press_close_today(c, tid); wrapup.forget(tid); today = rows(s)
    s, tid = make(); c = TestClient(server.app)
    gate = threading.Event()
    with held(gate):
        r = c.post(f'/api/tasks/{tid}/wrap', json={'close': False, 'no_reply': True, 'background': True, 'then_close': True})
        assert r.status_code == 200 and r.json()['wrap'] == 'started'
        assert writeup.running(tid) and not gate.is_set(), 'the press came back with its write-up still held'
        gate.set(); assert writeup.wait_for(tid, 30)
    wrapup.forget(tid)
    assert rows(s) == today
    assert (s.get_task(tid) or {}).get('Status') == 'done'
    assert writeup.state(tid)['close'] is True, 'a close says so: Close out does not wait on it, the task leaves the table'


def test_stop_and_save_in_the_background_leaves_what_it_left(world):
    make, _ = world
    s, tid = make(); c = TestClient(server.app)
    c.post(f'/api/tasks/{tid}/wrap', json={'close': False}); wrapup.forget(tid); today = rows(s)
    s, tid = make(); c = TestClient(server.app)
    assert c.post(f'/api/tasks/{tid}/wrap', json={'close': False, 'background': True}).json()['wrap'] == 'started'
    assert writeup.wait_for(tid, 30); wrapup.forget(tid)
    assert rows(s) == today and (s.get_task(tid) or {}).get('Status') != 'done'


def test_a_close_pressed_during_the_write_up_never_cuts_it_short_and_the_task_ends_closed_with_its_report(world):
    # ...the press itself no longer waits (the owner, 2026-12-10: "hitting done should be instant"): the row closes at once, and the
    # session is ended behind it, after the harvest (concierge._stop_behind)
    from taskuary import concierge
    make, order = world
    s, tid = make(); c = TestClient(server.app)
    gate = threading.Event()
    with held(gate):                                                       # ...the write-up held, so the close lands during it
        c.post(f'/api/tasks/{tid}/wrap', json={'close': False, 'no_reply': True, 'background': True, 'then_close': True})
        op = c.post('/api/operations', json={'kind': 'task.complete', 'target': tid, 'params': {}}).json()     # Mark done from elsewhere, at once
        c.post(f"/api/operations/{op['id']}/execute", json={'version': op['version']})
        assert writeup.running(tid) and 'close' not in order, 'the close was pressed while the write-up ran, and ended nothing under it'
        gate.set(); assert writeup.wait_for(tid, 30), 'the write-up ran to its end under the close'
    until = time.monotonic() + 30
    while concierge._STOPPING and time.monotonic() < until: time.sleep(0.02)     # ...and the stop behind the close
    assert order.index('harvest') < order.index('close'), 'the session was harvested before anything closed it'
    assert (s.get_task(tid) or {}).get('Status') == 'done'
    assert any(str(x.get('Body') or '').startswith(wrapup.REPORT) for x in s.list_comments(tid)), 'the report was kept'
    wrapup.forget(tid)


# A CLOSE THAT LOST THE RESULT IS NO CLOSE (the owner, 2026-11-02: Mark done "will save the result and move on"): it used to close anyway
def test_a_write_up_that_fails_keeps_the_task_open_and_says_why_on_it(world):
    make, _ = world
    s, tid = make(); c = TestClient(server.app)
    with mock.patch('taskuary.session_artifacts.coding', side_effect=RuntimeError('disk full')):
        c.post(f'/api/tasks/{tid}/wrap', json={'close': False, 'no_reply': True, 'background': True, 'then_close': True})
        assert writeup.wait_for(tid, 30)
    assert (s.get_task(tid) or {}).get('Status') not in ('done', 'dropped')
    said = [x['Body'] for x in s.list_comments(tid) if str(x.get('Body') or '').startswith(writeup.FAILED)]
    assert said and 'disk full' in said[-1] and 'still open' in said[-1], said
    wrapup.forget(tid)


def test_finished_writeup_survives_a_failed_record_clear(world):
    make, _ = world
    s, tid = make()
    key = writeup.PREFIX + str(tid)
    save = s.set_setting
    def fail_clear(name, value, *args, **kwargs):
        if name == key and value == '': raise OSError('clear failed')
        return save(name, value, *args, **kwargs)
    with mock.patch.object(s, 'set_setting', side_effect=fail_clear):
        writeup.start(s, tid, close=False, no_reply=True)
        assert writeup.wait_for(tid, 10)
    detail = server._writeup_state(tid)
    assert s.get_setting(key)
    wrapup.forget(tid)
    assert writeup.resume(s) == 1 and writeup.wait_for(tid, 10)
    assert writeup.resume(s) == 0
    assert sum(c['Body'].startswith(wrapup.REPORT) for c in s.list_comments(tid)) == 1
    assert detail['stage'] == 'done' and not detail['running']


def test_invalid_job_record_does_not_block_the_next_writeup(world):
    make, _ = world
    s, tid = make()
    other = s.create_task({'Title': 'Second task', 'Status': 'in_progress'}, 'owner')
    bad = writeup.PREFIX + str(tid)
    good = writeup.PREFIX + str(other)
    s.set_setting(bad, 'null', 'owner')
    writeup._save(s, other, {'close': False}, {'session': 'second'})
    with mock.patch.object(s, 'settings_like', create=True, side_effect=lambda _: [(k, s.get_setting(k)) for k in (bad, good)]), \
            mock.patch.object(wrapup, 'wrap') as wrap:
        assert writeup.resume(s) == 1 and writeup.wait_for(other, 10)
        assert writeup.resume(s) == 0
    wrap.assert_called_once()
    assert wrap.call_args.args[1] == other and not s.get_setting(good)
    assert s.get_setting(bad) == 'null' and not writeup.closing(tid)


@pytest.mark.parametrize('bad_path', [False, True], ids=['truncated', 'invalid-path'])
def test_truncated_session_does_not_block_the_next_writeup(world, tmp_path, bad_path):
    make, _ = world
    s, tid = make()
    other = s.create_task({'Title': 'Second task', 'Status': 'in_progress'}, 'owner')
    broken = tmp_path / 'partial.json'
    broken.write_bytes(b'{"session":')
    writeup._save(s, tid, {'close': True, 'harvest': ['invalid'] if bad_path else str(broken)})
    writeup._save(s, other, {'close': False}, {'session': 'second'})
    keys = [writeup.PREFIX + str(i) for i in (tid, other)]
    with mock.patch.object(s, 'settings_like', create=True, side_effect=lambda _: [(k, s.get_setting(k)) for k in keys]), \
            mock.patch.object(wrapup, 'wrap') as wrap:
        assert writeup.resume(s) == 2
        assert all(writeup.wait_for(i, 10) for i in (tid, other))
        assert writeup.resume(s) == 0
    wrap.assert_called_once()
    assert wrap.call_args.args[1] == other and wrap.call_args.kwargs['harvested'] == {'session': 'second'}
    assert s.get_task(tid)['Status'] == 'in_progress' and not writeup.closing(tid)
    assert writeup.state(tid)['stage'] == 'failed'
    assert any('could not read' in c['Body'] and writeup.KEPT in c['Body'] for c in s.list_comments(tid))


def test_failed_resume_does_not_hide_an_open_task_or_lose_its_record(world):
    make, _ = world
    s, tid = make()
    writeup._save(s, tid, {'close': True, 'actor': 'owner'})
    key = writeup.PREFIX + str(tid)
    saved = s.get_setting(key)
    with mock.patch.object(threading.Thread, 'start', side_effect=RuntimeError('unavailable')):
        assert writeup.resume(s) == 0
    assert not writeup.closing(tid) and writeup.wait_for(tid, 0)
    assert writeup.state(tid)['stage'] == 'failed'
    assert s.get_task(tid)['Status'] == 'in_progress' and s.get_setting(key) == saved
    assert writeup.resume(s) == 1 and writeup.wait_for(tid, 10)
    assert not s.get_setting(key) and s.get_task(tid)['Status'] == 'in_progress'
    assert any(writeup.KEPT in c['Body'] for c in s.list_comments(tid))


def test_failed_close_after_successful_writeup_is_visible(world):
    make, _ = world
    s, tid = make()
    with mock.patch.object(wrapup, 'wrap'), mock.patch.object(
            server, 'execute_operation', return_value={'status': 'error', 'error': 'Close refused'}) as execute:
        writeup.start(s, tid, close=True)
        assert writeup.wait_for(tid, 10)
    execute.assert_called_once()
    assert s.get_task(tid)['Status'] == 'in_progress'
    assert server._writeup_state(tid)['stage'] == 'failed'
    assert 'Close refused' in server._writeup_state(tid)['error']
    assert len([c for c in s.list_comments(tid) if 'Close refused' in c['Body']]) == 1


def test_a_restart_mid_job_finishes_from_the_saved_harvest(world):
    make, order = world
    s, tid = make(); c = TestClient(server.app)
    # ...the job stalls once its harvest is saved, as a process a restart takes down mid-job: held on an Event, never raced (no AI is asked
    # in this world, so a stalled brain held nothing and the job could end before its record was read)
    class Gone(BaseException): "the process went away: nothing after it runs, no failure is written"
    gate, real = threading.Event(), wrapup.wrap
    def cut(store, tid_, **k):
        def saved(h): k['on_harvest'](h); gate.wait(30); raise Gone()
        return real(store, tid_, **{**k, 'on_harvest': saved})
    with mock.patch.object(wrapup, 'wrap', cut):
        c.post(f'/api/tasks/{tid}/wrap', json={'close': False, 'no_reply': True, 'background': True, 'then_close': True})
        record = json.loads(s.get_setting(writeup.PREFIX + str(tid)))
        assert record['harvest'], 'the harvest is on disk before any AI answered'
        # ...the restart: this process's job is gone, the record and the harvest stay
        saved = s.get_setting(writeup.PREFIX + str(tid))
        writeup._JOBS.clear(); wrapup.forget(tid)
    old = [t for t in threading.enumerate() if t.name == f'writeup-{tid}']
    with mock.patch('taskuary.terminal.transcript_for', side_effect=AssertionError('the session is gone after a restart')):
        s.set_setting(writeup.PREFIX + str(tid), saved, 'test')
        assert writeup.resume(s) == 1 and writeup.wait_for(tid, 30)
    with mock.patch.object(threading, 'excepthook', lambda a: None):
        gate.set()
        for t in old: t.join(30)
    assert (s.get_task(tid) or {}).get('Status') == 'done'
    assert any(str(x.get('Body') or '').startswith(wrapup.REPORT) for x in s.list_comments(tid))
    assert not s.get_setting(writeup.PREFIX + str(tid))
    wrapup.forget(tid)


def chat_task(s):
    from taskuary import general
    tid = s.create_task({'Title': 'Post the hardware store charge', 'Kind': 'general', 'Status': 'in_progress'}, 'owner')
    s.add_comment(tid, 'owner', general.USER_TYPE, 'Post the hardware store charge.'); s.add_comment(tid, 'assistant', general.ASSISTANT_TYPE, SESSION)
    return tid


def test_mark_done_on_a_chat_agents_task_answers_before_its_ending_asks_any_ai(world):
    """A chat agent's conversation is the task's own comments: its ending has no session to read first, so the press has nothing to wait
    for (the agent walk, 2026-11-09: Mark done held the page 12.9 s - the whole ending, its AI calls included, ran inside the press)."""
    from taskuary import general
    make, _ = world
    s, _coding = make(); c = TestClient(server.app); tid = chat_task(s)
    # ...the ending held once its harvest is saved, not behind an AI: an ending drafts nothing new (no skill question, 2026-11-26), so an
    # AI-held ending was not held at all, and a fast runner (macOS CI) had it done before the press's answer was read
    gate, real = threading.Event(), wrapup.wrap
    def held(store, tid_, **k):
        def saved(h): k['on_harvest'](h); gate.wait(30)
        return real(store, tid_, **{**k, 'on_harvest': saved})
    with mock.patch.object(wrapup, 'wrap', held):
        c.post(f'/api/tasks/{tid}/wrap', json={'close': False, 'no_reply': True, 'background': True, 'then_close': True})
        assert writeup.running(tid) and not gate.is_set(), 'the press answered while the ending was still at work'
        assert json.loads(s.get_setting(writeup.PREFIX + str(tid))).get('harvest'), 'what a restart finishes it from is saved'
        gate.set(); assert writeup.wait_for(tid, 30)
    assert (s.get_task(tid) or {}).get('Status') == 'done'
    assert any(str(x.get('Body') or '').startswith(wrapup.REPORT) for x in s.list_comments(tid, internal=True))
    # ...and the press is one line in the chat, in the button's own words ("You close from assistant." was the audit row's name)
    assert [x['content'][0]['text'] for x in general.press_lines(s, tid)] == ['You marked it done.']
    wrapup.forget(tid)


def test_a_restart_mid_ending_of_a_chat_agents_task_runs_the_ending_again(world):
    """...and a restart in those seconds loses nothing: the conversation is still on the task, so the ending is run again and the task closes -
    it read "restarted before the session was read" and stayed open."""
    make, _ = world
    s, _coding = make(); c = TestClient(server.app); tid = chat_task(s)
    class Gone(BaseException): "the process went away: nothing after it runs, no failure is written"
    gate, real = threading.Event(), wrapup.wrap
    def cut(store, tid_, **k):            # ...the ending stalls once its harvest is saved, as a process a restart takes down mid-ending
        def saved(h): k['on_harvest'](h); gate.wait(30); raise Gone()
        return real(store, tid_, **{**k, 'on_harvest': saved})
    with mock.patch.object(wrapup, 'wrap', cut):
        c.post(f'/api/tasks/{tid}/wrap', json={'close': False, 'no_reply': True, 'background': True, 'then_close': True})
        saved = s.get_setting(writeup.PREFIX + str(tid))
        assert json.loads(saved).get('harvest'), 'what a restart finishes it from is saved'
        writeup._JOBS.clear(); wrapup.forget(tid)
    s.set_setting(writeup.PREFIX + str(tid), saved, 'test')
    assert writeup.resume(s) == 1 and writeup.wait_for(tid, 30)
    old = [t for t in threading.enumerate() if t.name == f'writeup-{tid}']
    assert old, 'the cut ending was still held when the restart ran it again'
    with mock.patch.object(threading, 'excepthook', lambda a: None):
        gate.set()
        for t in old: t.join(30)
    assert (s.get_task(tid) or {}).get('Status') == 'done'
    assert [str(x.get('Body') or '') for x in s.list_comments(tid, internal=True) if writeup.FAILED in str(x.get('Body') or '')] == []
    assert sum(str(x.get('Body') or '').startswith(wrapup.REPORT) for x in s.list_comments(tid, internal=True)) == 1, 'the answer is filed once'
    wrapup.forget(tid)


# WHAT THE WRITE-UP IS DOING NOW (the owner, 2026-10-21): Stop and save opens Close out at once, and its pending block says the job's
# real stage - read from the job, never a timer - until the draft replaces it.
def stages_of(monkeypatch):
    seen, real = [], writeup._set
    def spy(tid, job, **kw):
        real(tid, job, **kw); st = writeup.state(tid) or {}
        if not seen or seen[-1] != (st.get('stage'), st.get('running')): seen.append((st.get('stage'), st.get('running')))
    monkeypatch.setattr(writeup, '_set', spy)
    return seen


def test_stop_and_save_says_each_stage_it_reaches_and_the_detail_carries_it(world, monkeypatch):
    make, _ = world
    s, tid = make(); c = TestClient(server.app); seen = stages_of(monkeypatch)
    r = c.post(f'/api/tasks/{tid}/wrap', json={'close': False, 'background': True}).json()
    assert r['job'] and writeup.wait_for(tid, 30)
    assert seen == [('report', True), ('reply', True), ('learning', True), ('done', False)]
    assert c.get(f'/api/tasks/{tid}').json()['writeup'] == {'job': r['job'], 'stage': 'done', 'running': False, 'error': '', 'close': False}
    wrapup.forget(tid)


def test_the_press_answers_while_the_job_writes_and_the_detail_says_where_it_is(world):
    make, _ = world
    s, tid = make(); c = TestClient(server.app)
    from taskuary import session_artifacts
    gate, filed = threading.Event(), session_artifacts.coding
    def slow(*a, **kw): gate.wait(10); return filed(*a, **kw)          # ...held where it files the session: no model writes the report now
    with mock.patch('taskuary.session_artifacts.coding', slow):
        r = c.post(f'/api/tasks/{tid}/wrap', json={'close': False, 'background': True}).json()
        st = c.get(f'/api/tasks/{tid}').json()['writeup']
        assert st['job'] == r['job'] and st['running'] and st['stage'] in ('reading', 'report')
        assert c.post(f'/api/tasks/{tid}/wrap', json={'close': False, 'background': True}).json()['job'] == r['job'], 'a second press joins it'
        gate.set(); assert writeup.wait_for(tid, 30)
    assert writeup.state(tid)['stage'] == 'done'
    wrapup.forget(tid)


def test_a_write_up_that_fails_says_failed_and_why(world):
    make, _ = world
    s, tid = make(); c = TestClient(server.app)
    with mock.patch('taskuary.session_artifacts.coding', side_effect=RuntimeError('disk full')):
        c.post(f'/api/tasks/{tid}/wrap', json={'close': False, 'background': True})
        assert writeup.wait_for(tid, 30)
    st = c.get(f'/api/tasks/{tid}').json()['writeup']
    assert st['stage'] == 'failed' and not st['running'] and 'disk full' in st['error']
    wrapup.forget(tid)


def test_a_wrap_outside_a_job_says_no_stage(world):
    make, _ = world
    s, tid = make(); c = TestClient(server.app)
    c.post(f'/api/tasks/{tid}/wrap', json={'close': False})
    assert writeup.state(tid) is None and c.get(f'/api/tasks/{tid}').json()['writeup'] is None
    wrapup.forget(tid)


def test_stop_pressed_twice_from_two_places_runs_one_write_up(world, monkeypatch):
    "Stop on the Agent pane's strip and the pane's own handle on its session, pressed together: one wrap, one report (2026-10-29)."
    make, _ = world
    s, tid = make(); c = TestClient(server.app)
    real, calls = wrapup.wrap, []
    def counted(*a, **kw): calls.append(a[1]); return real(*a, **kw)
    monkeypatch.setattr(wrapup, 'wrap', counted)
    from taskuary import session_artifacts
    gate, filed = threading.Event(), session_artifacts.coding
    def slow(*a, **kw): gate.wait(10); return filed(*a, **kw)          # ...held where it files the session: no model writes the report now
    with mock.patch('taskuary.session_artifacts.coding', slow):
        a = c.post(f'/api/tasks/{tid}/wrap', json={'close': False, 'background': True}).json()
        b = c.post(f'/api/terminals/sid-{tid}/wrap', json={'task_id': tid, 'close': False, 'background': True}).json()
        gate.set(); assert writeup.wait_for(tid, 30)
    assert b.get('already') and a['job'] == b['job'], 'the second press joined the first job'
    assert calls == [tid], 'one wrap-up ran'
    assert sum(str(x.get('Body') or '').startswith(wrapup.REPORT) for x in s.list_comments(tid)) == 1, 'one report filed'
    wrapup.forget(tid)


# MARK DONE ON A LIVE AGENT, FROM ANYWHERE (the owner, 2026-11-02): the chat's, the phone's and the walk's close - the task.complete
# operation. REVISED (the owner's ruling, 2026-11-27): Mark done just stops the agent and closes the task - the chat is the record, no
# write-up runs behind it, and nothing a write-up needs can keep the task open
class Live:
    alive, sid, mode, task_id = True, 'sid-live', '', None


def test_a_close_on_a_live_agent_stops_it_and_closes_the_task(world):
    make, order = world
    s, tid = make(); c = TestClient(server.app)
    with mock.patch('taskuary.terminal.session_for', lambda t, *_: None if 'close' in order else Live()):
        op = c.post('/api/operations', json={'kind': 'task.complete', 'target': tid, 'params': {}}).json()
        r = c.post(f"/api/operations/{op['id']}/execute", json={'version': op['version']}).json()
    assert r['status'] == 'done', r
    assert order.count('close') == 1 and 'harvest' not in order, 'the session was ended once, with no write-up'
    assert (s.get_task(tid) or {}).get('Status') == 'done'
    wrapup.forget(tid)


def test_a_close_never_waits_on_a_write_up_that_would_fail(world):
    make, order = world
    s, tid = make(); c = TestClient(server.app)
    with mock.patch('taskuary.terminal.session_for', lambda t, *_: None if 'close' in order else Live()), \
         mock.patch('taskuary.session_artifacts.coding', side_effect=RuntimeError('disk full')):
        op = c.post('/api/operations', json={'kind': 'task.complete', 'target': tid, 'params': {}}).json()
        r = c.post(f"/api/operations/{op['id']}/execute", json={'version': op['version']}).json()
    assert r['status'] == 'done', r
    assert (s.get_task(tid) or {}).get('Status') == 'done'
    assert not any(str(x.get('Body') or '').startswith(writeup.FAILED) for x in s.list_comments(tid))
    wrapup.forget(tid)


# A SESSION WITH NOTHING WRITTEN CLOSES (the owner, 2026-11-08: "i can't close tasks now... it comes right back"): a session restored
# at a restart had no transcript, the write-up said "nothing to wrap up", and every Mark done kept the task open
def test_mark_done_on_a_session_with_nothing_to_wrap_up_closes_it(world):
    make, _ = world
    s, tid = make(); c = TestClient(server.app)
    with mock.patch('taskuary.wrapup.wrap', side_effect=ValueError('nothing to wrap up - this task has no session transcript')):
        c.post(f'/api/tasks/{tid}/wrap', json={'close': False, 'no_reply': True, 'background': True, 'then_close': True})
        assert writeup.wait_for(tid, 30)
    assert (s.get_task(tid) or {}).get('Status') in ('done', 'dropped')
    assert not [x for x in s.list_comments(tid) if str(x.get('Body') or '').startswith(writeup.FAILED)]
    wrapup.forget(tid)


# THE WALK GOES ON PAST A CLOSE ON ITS WAY (the owner, 2026-11-08: "tasks are still coming back after mark done ... the walk does not work"):
# Mark done on a live agent writes it up first and closes after; the walk's 'left', read meanwhile, found the task still on the line and
# re-presented it - the page went back to the task just closed
@pytest.mark.parametrize('failure', ['save', 'launch'])
def test_failed_writeup_start_leaves_mark_done_retryable(world, failure):
    make, order = world
    s, tid = make()
    target = writeup if failure == 'save' else threading.Thread
    with mock.patch.object(target, '_save' if failure == 'save' else 'start', side_effect=RuntimeError('unavailable')):
        with pytest.raises(RuntimeError, match='unavailable'):
            writeup.start(s, tid, close=True, no_reply=True)
    assert not writeup.closing(tid) and writeup.wait_for(tid, 0)
    assert writeup.state(tid)['stage'] == 'failed'
    assert not s.get_setting(writeup.PREFIX + str(tid))
    assert s.get_task(tid)['Status'] == 'in_progress' and not order
    retry = writeup.start(s, tid, close=True, no_reply=True)
    assert not retry.get('already') and writeup.wait_for(tid, 10)
    assert order.count('harvest') == 1 and s.get_task(tid)['Status'] == 'done'


def test_a_close_on_its_way_counts_as_closed_for_the_walk(world):
    make, _ = world
    s, tid = make()
    job = writeup._begin(tid, 'reading', True)
    with writeup._LOCK: writeup._JOBS[tid] = __import__('threading').Event()
    try:
        assert writeup.closing(tid)
        from taskuary import railwalk
        assert railwalk._act(s, {'key': f'task:{tid}', 'tid': tid}, 'left', 'owner', None, None)['closed'] is True
    finally:
        writeup._JOBS[tid].set(); writeup._set(tid, job, running=False)
    assert not writeup.closing(tid)
