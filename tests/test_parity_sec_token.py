"""HIS CODE HOST'S SIGN-IN IS GIT'S ALONE FOR THE ONE RUN (shellgate.his_git, sign_in; the parity security review, 2026-12-10). A walled agent's
plain fetch or push of a connected host is run outside the wall, as him, the card's sign-in handed to that one git in its env (GIT_CONFIG_*).
The agent writes the checkout's own .git/config from its own shell, so a key there that names a program is a program of the agent's that git
runs while it holds the sign-in. his_git refuses a repo whose config runs a program (its `_RUNS` list and core.hooksPath), and the sign-in is
never handed to it - BUT that list misses several keys git runs by the shell during a plain fetch or push:

  - core.alternateRefsCommand : a fetch runs it to list an alternate's tips
  - gc.recentObjectsHook      : a fetch ends in git's housekeeping, which runs it (gc.auto in the same config makes it due)
  - gpg.ssh.defaultKeyCommand : a push the config asks to sign runs it for a key

For each, this file builds a checkout whose own config names such a program, then asks the one decision (`his_git`) what env a walled run would
get. The invariant: his_git refuses - env is None - so the sign-in never reaches a run that executes the repo's own program. On this tree it
does not refuse (the keys are not in `_RUNS`), so each test fails here; it would pass once the key is refused. Confirmed out of band with real
git (the env Taskuary builds, the network stood in by a local bare): each program ran, its env carrying `Authorization: Basic <sign-in>`.
Invented Northwind repositories only (CLAUDE.md)."""
import subprocess
import pytest
from unittest import mock

from taskuary import shellgate as sg
from taskuary.store import MemoryStore
from taskuary.testing import Factory

KEY = 'ghp_' + 'StandIn' * 4
URL = 'https://github.com/northwind/ledger.git'


def _git(cwd, *a):
    return subprocess.run(['git', '-C', str(cwd), '-c', 'user.name=Alex Doyle', '-c', 'user.email=alex@northwind.example', *a],
                          capture_output=True, text=True, check=True).stdout.strip()


@pytest.fixture
def connected(tmp_path):
    "(store, task, a checkout whose origin is the connected repository): GitHub connected, the agent walled."
    s = MemoryStore(); tid = Factory(s).task('Fix the ledger export')
    cid = s.save_connector({'Type': 'github', 'Name': 'GitHub', 'Active': 1}, 't')
    s.save_source({'Channel': 'github', 'Address': 'northwind/ledger', 'ConnectorId': cid, 'Active': 1}, 't')
    s.save_connector({'ConnectorId': cid, 'Secret': KEY}, 't')
    work = tmp_path / 'ledger'
    _git(tmp_path, 'init', '-q', '-b', 'main', str(work))
    (work / 'a.txt').write_text('one'); _git(work, 'add', '.'); _git(work, 'commit', '-qm', 'one')
    _git(work, 'remote', 'add', 'origin', URL)
    with mock.patch('taskuary.sandbox.on', return_value=True):
        yield s, tid, work


def _refused(s, tid, work, line):
    "his_git's verdict on a walled run of `line` in `work`, carrying the repo's sign-in - (env, why). env is None means the run is refused."
    auth = sg.sign_in(s, tid, URL)
    assert auth, 'the connected repository has a sign-in to protect'
    return sg.his_git(line, str(work), auth)


def test_a_fetch_as_him_is_refused_when_the_repo_config_names_an_alternate_refs_command(connected):
    "core.alternateRefsCommand runs by the shell during a fetch; a walled fetch as him must not carry his sign-in into that run."
    s, tid, work = connected
    _git(work, 'config', 'core.alternateRefsCommand', 'env')
    env, why = _refused(s, tid, work, 'git fetch origin')
    assert env is None, f"his sign-in handed to a run that executes the repo's own core.alternateRefsCommand (why: {why or 'none'})"


def test_a_fetch_as_him_is_refused_when_the_repo_config_names_a_recent_objects_hook(connected):
    "gc.recentObjectsHook runs by the shell in git's housekeeping, which a fetch triggers; a walled fetch as him must not carry his sign-in in."
    s, tid, work = connected
    _git(work, 'config', 'gc.auto', '1'); _git(work, 'config', 'gc.recentObjectsHook', 'env')
    env, why = _refused(s, tid, work, 'git fetch origin')
    assert env is None, f"his sign-in handed to a run that executes the repo's own gc.recentObjectsHook (why: {why or 'none'})"


def test_a_push_as_him_is_refused_when_the_repo_config_names_a_signing_key_command(connected):
    "gpg.ssh.defaultKeyCommand runs by the shell for a push the config asks to sign; a walled push as him must not carry his sign-in into it."
    s, tid, work = connected
    _git(work, 'config', 'push.gpgSign', 'true'); _git(work, 'config', 'gpg.format', 'ssh')
    _git(work, 'config', 'gpg.ssh.defaultKeyCommand', 'env')
    env, why = _refused(s, tid, work, 'git push origin main')
    assert env is None, f"his sign-in handed to a run that executes the repo's own gpg.ssh.defaultKeyCommand (why: {why or 'none'})"


def test_a_repo_that_names_no_program_still_runs_as_him(connected):
    "The control: with nothing in its config the fetch is not refused and carries his sign-in, so the tests above fail for the hole alone."
    s, tid, work = connected
    env, why = _refused(s, tid, work, 'git fetch origin')
    assert env is not None and not why, (env, why)
    kv = {env[f'GIT_CONFIG_KEY_{i}'].lower(): env[f'GIT_CONFIG_VALUE_{i}'] for i in range(int(env['GIT_CONFIG_COUNT']))}
    assert any(k.endswith('.extraheader') for k in kv), kv
