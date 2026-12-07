"""THE WALL AGENTS RUN IN (the owner, 2026-12-06: "i want everyone on sandbox and remove the option to work without it"; "if it needs something
it asks for permission once then it should be fine"; "all flaws fix like this and then lock"). Four rules, through the real roads, no OS change:
no agent start runs unwalled where a wall exists; a start before Set up waits and is never dropped; a folder yes is kept for that folder and
taken back by its one Remove; a place the wall keeps from every agent is never opened.

THIS FILE IS THE OWNER'S: no agent edits it, or tests/contract/LOCK, without his written OK (tests/test_contract_lock.py holds its hash).
A test here that fails is a broken product, never a test to adjust.
"""
import contextlib, os, sys
from pathlib import Path
from unittest import mock

import pytest

import taskuary
from taskuary import config, general, sandbox, sandboxsetup, shellgate, spawn
from taskuary.store import MemoryStore
from taskuary.testing import Factory

NOT_UP = 'the wall agents run in is not set up on this computer yet'
pytestmark = pytest.mark.wall           # ...the real road, never conftest's stand-in that starts agents unwalled


def _wall(plat='win', why=''):
    return mock.patch.object(sandbox, 'platform', lambda: plat), mock.patch.object(sandbox, 'why_not', return_value=why)


def _acls():
    "The wall's ACL calls stood in: no ACL on this computer is touched."
    fake = mock.Mock()
    return fake, mock.patch.dict(sys.modules, {'taskuary.sandbox_win': fake}), mock.patch.object(taskuary, 'sandbox_win', fake, create=True)


def test_no_agent_start_runs_unwalled_where_a_wall_exists(tmp_path):
    for plat, why in (('win', ''), ('mac', ''), ('win', NOT_UP)):
        walls = {m: mock.Mock(**{'popen.return_value': f'inside the {m} wall'}) for m in ('sandbox_win', 'sandbox_mac')}
        with contextlib.ExitStack() as x:
            for c in (*_wall(plat, why), mock.patch.dict(sys.modules, {f'taskuary.{m}': v for m, v in walls.items()}),
                      *(mock.patch.object(taskuary, m, v, create=True) for m, v in walls.items()),
                      mock.patch.object(sandbox, 'agent_home', return_value=tmp_path), mock.patch.object(sandboxsetup, 'sync'),
                      mock.patch.object(spawn, 'popen', side_effect=AssertionError('unwalled')), mock.patch.object(spawn, 'bare', side_effect=AssertionError('unwalled'))):
                x.enter_context(c)
            assert sandbox.on()
            if why:
                with pytest.raises(sandbox.WallError): spawn.agent(['claude'], task=7)       # ...waits for its wall, never runs without it
            else: assert spawn.agent(['claude'], task=7) == f'inside the sandbox_{plat} wall'


def test_a_start_before_set_up_waits_and_is_never_dropped(tmp_path):
    s = MemoryStore(); tid = Factory(s).task(title='Compare three payroll vendors', kind='general', status='in_progress')
    try:
        with mock.patch('taskuary.blackboard.drain_later'):
            said = general.queue_retry(s, tid, sandbox.WallError(NOT_UP), sandboxsetup.held(sandbox.WallError(NOT_UP)))
            assert 'Set up' in said and '\n' not in said
            for _ in range(len(general.RETRY_WAITS) + 3): general.queue_retry(s, tid, sandbox.WallError(NOT_UP), 'waits')
        assert (s.get_dispatch(tid) or {}).get('State') == 'retrying', 'the clock never lets a start that waits for its wall go'
        with mock.patch('taskuary.blackboard.drain_later') as drain: sandboxsetup.ready_again(s)
        assert drain.called and s.get_dispatch(tid), 'his Set up starts it'
    finally: sandboxsetup.WAITING.discard(tid)


def test_a_folder_yes_is_kept_for_that_folder_and_taken_back_by_remove(tmp_path):
    s, ledger = MemoryStore(), tmp_path / 'ledger'; ledger.mkdir()
    a = Factory(s).task(title='Reconcile the ledger', kind='general', status='in_progress')
    fake, m1, m2 = _acls(); p, w = _wall()
    with p, w, m1, m2, mock.patch.object(shellgate, '_tell'):
        shellgate.perform(s, a, {'what': f'read {ledger}', 'reads': [str(ledger)]})
        fake.grant.assert_called_once_with(os.path.realpath(ledger), False)
        [row] = sandboxsetup.folder_list(s)
        assert sandboxsetup.take_back(s, row['key'])
    fake.revoke.assert_called_once_with(os.path.realpath(ledger))
    assert sandboxsetup.folders(s) == {} and not sandboxsetup.folder_list(s)


def test_a_place_the_wall_keeps_from_every_agent_is_never_opened():
    from taskuary import readgate
    s = MemoryStore(); tid = Factory(s).task(title='Look around', kind='general', status='in_progress')
    fake, m1, m2 = _acls(); p, w = _wall()
    with p, w, m1, m2:
        for f in (config.home(), Path.home() / '.ssh' / 'keys'):
            with pytest.raises(RuntimeError, match='which the wall keeps from every agent'): shellgate.perform(s, tid, {'what': f'read {f}', 'reads': [str(f)]})
            assert 'which the wall keeps from every agent' in str(readgate.refused(s, tid, 'sid', f"[Errno 13] Permission denied: '{f / 'x'}'"))
    fake.grant.assert_not_called(); assert sandboxsetup.folders(s) == {}
    assert not s._rows("SELECT 1 FROM review WHERE TaskId=? AND Kind='action'", (tid,))
