"""CHECK-BACKS COME DUE, EVERY ONE, ONCE (taskuary/checkback.py; design review 2026-12-13, item 4 - rule 3, durable delivery): the task's next check
is the earliest of its agent's own and every open promise's day, each keeping its reason; a due one is claimed by task, reason and time, and
retired only once its turn was taken - a failed hand-off is due again at the next tick, a reschedule in between survives, a replay after a
crash runs once. Invented people throughout."""
from datetime import datetime, timedelta
from unittest import mock

import pytest

from taskuary import cardqueue, checkback, general, owed
from taskuary.store import MemoryStore

ERIN, RAY = 'erin@northwind.example', 'ray@northwind.example'
def _day(days=0): return (datetime.now() + timedelta(days=days)).strftime('%Y-%m-%d')
def _at(**kw): return datetime.now() + timedelta(**kw)


@pytest.fixture
def s():
    s = MemoryStore()
    for k in ('calendar_enabled', 'coding_auto_enabled'): s.set_setting(k, '0', 't')
    return s


def _task(s): return s.create_task({'Title': 'Weekend rota', 'Kind': 'general', 'Status': 'open', 'OriginBase': 'owner'}, 'owner')
def _promise(s, tid, who, what, due, n=[0]):
    n[0] += 1
    return owed.promised(s, 'promise', who, who.split('@')[0].title(), what, f'p{n[0]}', tid, None, 'rota', None, due)
def _sync(fn, *a):
    "The clock's spawn, run here: a hand-off that raises is the thread's, never the clock's."
    try: fn(*a)
    except Exception: pass


def test_done_then_checkback_preserves_unfinished_work(s):
    tid = _task(s)
    first, second = s.set_task_checklist(tid, ['Confirm delivery', 'Verify the daily schedule'], 'owner')
    s.tick_checklist_item(tid, first['id'], True, 'agent')
    checkback.set_check(s, tid, _day(1), 'verify the daily schedule')
    s.update_task(tid, {'Status': 'done'}, 'owner')
    assert s.task_checklist(tid) == [{**first, 'done': True}, second]
    assert len(_tick(s, _at(days=2))) == 1
    assert s.task_checklist(tid) == [{**first, 'done': True}, second]
    assert '- [ ] Verify the daily schedule' in s.checklist_markdown(tid, ids=True)
    assert not _tick(s, _at(days=2))


def _tick(s, when, took=('told',)):
    "One tick of the reminders' clock at `when`; each hand-off the agent's road answers with the next of `took` (an exception raises). -> the words handed."
    said, took = [], list(took)
    def road(st, tid, text, **k):
        said.append(text); how = took.pop(0) if took else 'told'
        if isinstance(how, Exception): raise how
        return how
    with mock.patch.object(general, 'event_in', side_effect=road): checkback.due(s, when, spawn=_sync)
    return said


def test_two_promises_out_of_order_come_due_earliest_first_each_with_its_reason(s):
    "A promise due in a week, then one due tomorrow, over the agent's own check in three days: tomorrow's is next, and none is lost."
    tid = _task(s)
    week = _promise(s, tid, ERIN, 'send the final rota', _day(7))
    checkback.set_check(s, tid, _day(3), 'Ray Colton confirmed the van')
    soon = _promise(s, tid, RAY, 'send the van booking', _day(1))
    assert str(s.get_task(tid)['CheckBackAt'])[:10] == _day(1) and 'send the van booking' in s.get_task(tid)['CheckBackWhat']
    assert [w[w.index('- ') + 2:] for w in _tick(s, _at(days=2))] == [owed.check_what('Ray', 'send the van booking', _day(1)) + '.']
    assert str(s.get_task(tid)['CheckBackAt'])[:10] == _day(3)                 # ...the agent's own is next, its reason kept
    assert [r['OwedId'] for r in owed.rows(s, tid)] == [week, soon]            # ...a check firing keeps no promise: only evidence does
    assert len(_tick(s, _at(days=4))) == 1 and str(s.get_task(tid)['CheckBackAt'])[:10] == _day(7)
    owed.delivered_by(s, [week], 'rv1')                                        # ...delivered: its check has nothing left to look for
    assert not s.get_task(tid).get('CheckBackAt') and _tick(s, _at(days=8)) == []


def test_a_hand_off_that_fails_stays_due_and_the_next_tick_hands_it_over_once(s):
    tid = _task(s); checkback.set_check(s, tid, 'in 1 hour', 'the refund cleared on the card')
    assert len(_tick(s, _at(hours=2), took=[RuntimeError('no AI connected')])) == 1
    assert s.get_task(tid)['CheckBackAt'], 'a failed start loses no check'
    assert len(_tick(s, _at(hours=2), took=['failed'])) == 1 and s.get_task(tid)['CheckBackAt']     # ...nor one the road said failed
    assert len(_tick(s, _at(hours=3))) == 1 and not s.get_task(tid).get('CheckBackAt')
    assert _tick(s, _at(hours=4)) == []                                         # ...taken: once


def test_a_check_no_agent_can_take_is_said_on_its_task_never_crossed_off_in_silence(s):
    from taskuary import server
    tid = s.create_task({'Title': 'Importer', 'Kind': 'coding', 'Status': 'in_progress', 'OriginBase': 'owner'}, 'owner')
    checkback.set_check(s, tid, 'in 1 hour', 'the refund cleared on the card')
    with mock.patch.object(server, '_start_new_task', return_value={'started': False}) as start: checkback.due(s, _at(hours=2), spawn=_sync)
    assert start.call_count == 1, 'no conversation to resume: its agent is started on it'
    assert any('the refund cleared on the card' in (c['Body'] or '') for c in s.list_comments(tid)) and s.get_task(tid)['Status'] == 'open'


def test_a_reschedule_between_the_read_and_the_claim_survives(s):
    tid = _task(s); checkback.set_check(s, tid, 'in 1 hour', 'the refund cleared on the card')
    later = f'{_at(days=2):%Y-%m-%d %H:%M:%S}'
    def moved(store, t, **k): checkback.set_check(store, t, later, 'the refund cleared, second look'); return True
    with mock.patch.object(cardqueue, 'row_over', side_effect=moved):
        assert _tick(s, _at(hours=2)) == []
    assert (s.get_task(tid)['CheckBackAt'], s.get_task(tid)['CheckBackWhat']) == (later, 'the refund cleared, second look')
    def again(fn, *a):                                                          # ...and one made while its turn is handed over
        checkback.set_check(s, tid, later, 'the refund cleared, third look'); fn(*a)
    with mock.patch.object(general, 'event_in', return_value='told'): checkback.due(s, _at(days=3), spawn=again)
    assert (s.get_task(tid)['CheckBackAt'], s.get_task(tid)['CheckBackWhat']) == (later, 'the refund cleared, third look')


def test_a_waiting_card_keeps_it_due(s):
    tid = _task(s); checkback.set_check(s, tid, 'in 1 hour', 'Erin Blake answered the invite')
    with mock.patch.object(cardqueue, 'row_over', return_value=False): assert _tick(s, _at(hours=2)) == []
    assert s.get_task(tid)['CheckBackAt']
    assert len(_tick(s, _at(hours=2))) == 1 and _tick(s, _at(hours=3)) == []


def test_a_replay_after_a_crash_runs_once(s):
    "Claimed, then the app stopped: before its hand-off (handed over at the next start), and after its turn was queued (read first, never twice)."
    tid = _task(s); checkback.set_check(s, tid, 'in 1 hour', 'the form was accepted')
    checkback.due(s, _at(hours=2), spawn=lambda fn, *a: None)                    # ...claimed; the process died before the hand-off
    assert _tick(s, _at(hours=2)) == []                                           # ...this run's own claim is not taken twice
    with mock.patch.object(checkback, 'BOOT', 'the next start'):
        assert len(_tick(s, _at(hours=2))) == 1 and _tick(s, _at(hours=3)) == []
    checkback.set_check(s, tid, 'in 1 hour', 'the second form was accepted')
    with mock.patch('taskuary.ingest.has_room', return_value=False), mock.patch.object(checkback, '_retire', side_effect=SystemExit):
        try: checkback.due(s, _at(hours=2), spawn=lambda fn, *a: fn(*a))          # ...queued by the road, then the app stopped
        except SystemExit: pass
    assert 'the second form was accepted' in (s.get_dispatch(tid) or {}).get('Brief', '')
    with mock.patch.object(checkback, 'BOOT', 'a third start'):
        assert _tick(s, _at(hours=2)) == [] and not s.get_task(tid).get('CheckBackAt')


def test_his_cancel_takes_the_one_shown_and_a_restart_keeps_the_rest(tmp_path):
    from taskuary.store import SQLiteStore
    db = str(tmp_path / 'taskuary.db'); s = SQLiteStore(db); tid = _task(s)
    checkback.set_check(s, tid, _day(5), 'Ray Colton confirmed the van')
    _promise(s, tid, ERIN, 'send the final rota', _day(2))
    s.close(); s = SQLiteStore(db)                                               # ...the app opened again
    assert str(s.get_task(tid)['CheckBackAt'])[:10] == _day(2)
    assert checkback.cancel(s, tid)['cancelled'] and s.get_task(tid)['CheckBackWhat'] == 'Ray Colton confirmed the van'
    s.update_task(tid, {'Status': 'dropped'}, 'owner'); s.update_task(tid, {'Status': 'open'}, 'owner')
    assert _tick(s, _at(days=6)) == [] and not s.get_task(tid).get('CheckBackAt')   # ...let go ended it, opened again or not
    s.close()


def test_stopped_handoff_retires_its_check_without_losing_next_promise(s):
    tid = _task(s)
    _promise(s, tid, ERIN, 'send the rota', _day(2))
    checkback.set_check(s, tid, 'in 1 hour', 'old check')
    checkback.set_check(s, tid, 'in 2 hours', 'updated check')
    s.update_task(tid, {'Status': 'done'}, 'owner')
    with mock.patch.object(general, 'to_agent', side_effect=general.Stopped()):
        checkback.due(s, _at(hours=3), spawn=_sync)
    assert s.get_task(tid)['Status'] != 'done'
    assert s.get_task(tid)['CheckBackWhat'] != 'updated check'
    assert _tick(s, _at(hours=4)) == []
    assert _tick(s, _at(hours=5)) == []
    [turn] = _tick(s, _at(days=3))
    assert 'send the rota' in turn
    assert _tick(s, _at(days=4)) == []


def test_multi_day_promises_survive_closed_task_restart_busy_turn_and_cancellation(tmp_path):
    from taskuary.store import SQLiteStore
    db = str(tmp_path / 'week.db')
    s = SQLiteStore(db)
    tid = _task(s)
    rota = _promise(s, tid, ERIN, 'send final rota', _day(2))
    van = _promise(s, tid, RAY, 'book van', _day(4))
    checkback.set_check(s, tid, _day(1), 'check route')
    s.update_task(tid, {'Status': 'done'}, 'owner')
    s.close()
    s = SQLiteStore(db)
    try:
        claimed = []
        checkback.due(s, _at(days=1, hours=16), spawn=lambda fn, *a: claimed.append((fn, a)))
        assert checkback.cancel(s, tid)['cancelled']
        with mock.patch.object(general, 'event_in') as send:
            fn, args = claimed[0]
            fn(*args)
            send.assert_not_called()
        assert len(_tick(s, _at(days=3), took=['failed'])) == 1
        with mock.patch('taskuary.ingest.has_room', return_value=False):
            checkback.due(s, _at(days=3), spawn=lambda fn, *a: fn(*a))
        assert 'send final rota' in s.get_dispatch(tid)['Brief']
        assert len(owed.rows(s, tid)) == 2
        s.close()
        s = SQLiteStore(db)
        assert s.get_dispatch(tid)['Brief'].count('send final rota') == 1
        assert _tick(s, _at(days=3)) == []
        assert owed.delivered_by(s, [rota], 'rv1') == 1
        assert [r['OwedId'] for r in owed.rows(s, tid)] == [van]
        [last] = _tick(s, _at(days=5))
        assert 'book van' in last
        assert owed.delivered_by(s, [van], 'rv2') == 1
        assert not owed.rows(s, tid) and not _tick(s, _at(days=8))
    finally:
        s.close()


def test_undated_and_today_have_separate_checks_without_inventing_a_deadline(s):
    tid = _task(s)
    one = _promise(s, tid, ERIN, 'book the room', None)
    two = _promise(s, tid, RAY, 'send the rota', _day())
    assert not owed.get(s, one)['Due']
    assert owed.get(s, two)['Due'] == _day()
    assert s.get_task(tid)['CheckBackAt']
    first = _tick(s, _at(minutes=6))                    # the undated one is checked soon; the one due today later that day (owed._keep)
    second = _tick(s, _at(days=1))
    assert len(first) == len(second) == 1 and _tick(s, _at(days=1)) == []
    assert 'due None' not in str(first + second)
    assert 'book the room' in str(first + second) and 'send the rota' in str(first + second)


def test_promise_check_evidence_is_per_obligation(s):
    tid = _task(s)
    one = _promise(s, tid, ERIN, 'book the room', None)
    _promise(s, tid, RAY, 'send the rota', _day(1))
    checkback.set_check(s, tid, _day(2), 'unrelated')
    assert owed.scores(s)['check_backs'] == [2, 2]
    checkback.drop(s, tid, f'o{one}')
    assert owed.scores(s)['check_backs'] == [1, 2]
    assert len(_tick(s, _at(days=2))) == 1
    assert owed.scores(s)['check_backs'] == [1, 2]


def test_a_long_reason_is_kept_whole(s):
    tid, why = _task(s), 'see whether the vendor answered on each open line. ' * 12 + 'Then close it.'
    checkback.set_check(s, tid, _day(2), why)
    assert checkback.of_task(s.get_task(tid))['what'] == why


def test_the_time_its_agent_comes_back_is_what_the_task_says(s):
    """The owner's live app, 2026-12-28: a task whose agent named the hour it would look again read "waiting to start" once that hour came. Its
    status says when, then that it is checking - and a card of his still comes first."""
    from taskuary import taskstate
    tid = _task(s)
    word = lambda k: taskstate.status(s, s.get_task(tid), key=k)['word']
    plain = word('agentdone')
    checkback.set_check(s, tid, 'in 2 days', 'the late file arrived')
    assert word('agentdone').startswith('checks back ') and word('agentdone') != plain
    assert 'back' not in word('working')
    s._exec('UPDATE task SET CheckBackAt=? WHERE TaskId=?', (f"{_at(minutes=-1):%Y-%m-%d %H:%M:%S}", tid))
    assert word('agentdone') == word('queued') == 'checking back'
    s.update_task(tid, {'Status': 'done'}, 'owner')
    assert 'back' not in word('agentdone')


def test_a_check_the_days_ceiling_holds_says_so_on_its_chip(s, monkeypatch):
    "The loop review, 2026-12-28: past the day's ceiling a check-back stood due with its chip still naming an hour already gone."
    from taskuary import brainroute, server
    tid = _task(s); checkback.set_check(s, tid, 'in 1 hour', 'the refund cleared')
    s.set_setting(brainroute.AUTO_CAP_KEY, '1', 'owner'); monkeypatch.setattr(brainroute, 'calls_today', lambda *a, **k: 5); monkeypatch.setattr(server, 'store', s)
    shown = lambda: server._task_read(tid)['task']['CheckBackHeld']
    assert shown() == '', 'not due yet: nothing holds it'
    s._exec("UPDATE checkback SET At='2026-01-01 09:00:00'"); s._exec("UPDATE task SET CheckBackAt='2026-01-01 09:00:00' WHERE TaskId=?", (tid,))
    assert _tick(s, _at()) == [] and shown() == brainroute.auto_held(s) and 'in Settings' in shown()
    s.set_setting(brainroute.AUTO_CAP_KEY, '0', 'owner'); assert shown() == ''
