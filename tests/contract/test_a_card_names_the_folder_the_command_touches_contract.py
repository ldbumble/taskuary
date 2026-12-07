"""A CARD NAMES THE FOLDER THE COMMAND TOUCHES, OR NONE (the owner, 2026-12-07: "help the user complete their tasks and don't leave them
hanging and say one thing but do another"; and, 2026-12-06, "all flaws fix like this and then lock"). A walled agent's script kept a folder
in a variable and made it; the operating system refused it by its last name alone ("Access to the path 'market' is denied"), that name was
read against the folder Taskuary's own process runs in, and his card asked him to open the app's checkout - "read market in <the checkout>" -
for a folder the command never touched. His yes opened the wrong place, and the right one stayed shut.

Every shell (Bash, PowerShell, cmd) x every way a path is given (spelled out, kept in a variable of the line, relative with the shell's
folder known, relative with it unknown, under ~), on every road that names a folder: the reader of a shell line (readgate.command_paths), the
card a wall's refusal raises (readgate.refused), a file tool's own argument (readgate.tool_paths). Each names exactly the folder the command
touches, or none - and a path nobody can place still waits as unknown. The process's own folder holds the same names here, as a trap: no
road may read a path against it. The real functions and a real store; invented people.

THIS FILE IS THE OWNER'S: no agent edits it, or tests/contract/LOCK, without his written OK (tests/test_contract_lock.py holds its hash).
A test here that fails is a broken product, never a test to adjust.
"""
import json, os
from unittest import mock

import pytest

from taskuary import readgate, sandbox
from taskuary.store import MemoryStore
from taskuary.testing import Factory

pytestmark = pytest.mark.wall           # ...the real road, never conftest's stand-in that starts agents unwalled

# each shell's way to make the folder `market`: {a} the folder spelled out whole
SHELLS = {
    'Bash': {'literal': 'mkdir -p "{a}"', 'variable': 'dir="{a}"; mkdir -p "$dir"',
             'relative': 'mkdir -p ../shared/market', 'home': 'mkdir -p ~/market'},
    'PowerShell': {'literal': 'New-Item -ItemType Directory -Force -Path "{a}"',
                   'variable': '$dir = "{a}"\nNew-Item -ItemType Directory -Force -Path $dir | Out-Null',
                   'relative': 'New-Item -ItemType Directory -Force -Path ../shared/market', 'home': 'New-Item -ItemType Directory -Force -Path ~/market'},
    'cmd': {'literal': 'cmd /c mkdir "{a}"', 'variable': 'cmd /c "set D={a}&& mkdir %D%"',
            'relative': 'cmd /c mkdir ../shared/market', 'home': 'cmd /c mkdir %USERPROFILE%/market'},
}
GIVEN = ('literal', 'variable', 'relative', 'relative, its shell\'s folder unknown', 'home')
MAY_BE_NONE = {('cmd', 'variable')}     # ...a variable only cmd's own `set` gives: unread is honest, a guess is not
REFUSAL = "New-Item : Access to the path 'market' is denied."       # ...how .NET names what it refused: by its last name alone


def _n(p) -> str: return os.path.normcase(os.path.realpath(str(p)))
def _pending(s, tid): return s._rows("SELECT * FROM review WHERE TaskId=? AND Kind='action' AND Status='pending'", (tid,))


@pytest.fixture
def world(tmp_path, monkeypatch):
    "The agent's work folder, the folder beside it the command reaches, his home - and the process's own folder, holding the same names."
    for d in ('work', 'shared', 'home', 'trap/market', 'trap/shared/market'): (tmp_path / d).mkdir(parents=True)
    monkeypatch.setenv('HOME', str(tmp_path / 'home')); monkeypatch.setenv('USERPROFILE', str(tmp_path / 'home'))
    monkeypatch.chdir(tmp_path / 'trap' / 'shared')
    return tmp_path


@pytest.mark.parametrize('given', GIVEN)
@pytest.mark.parametrize('shell', SHELLS)
def test_every_shell_and_every_way_a_path_is_given_names_the_folder_touched_or_none(world, shell, given):
    lost = given.endswith('unknown')
    parent = world / ('home' if given == 'home' else 'shared')
    line = SHELLS[shell][given.split(',')[0]].format(a=(parent / 'market').as_posix())
    cwd = '' if lost else str(world / 'work')
    exact = not lost and (shell, given) not in MAY_BE_NONE

    # the reader of a shell line: every path it names is the one touched
    writes = []
    reads = readgate.command_paths(line, cwd, {}, writes=writes)
    named = {_n(p) for p in reads + writes if p}
    assert named <= {_n(parent / 'market')}, f'{shell}, {given}: it named {named}, and the command touches {parent / "market"}'
    assert bool(named) == exact or not exact and (shell, given) in MAY_BE_NONE
    if not named: assert None in writes, f'{shell}, {given}: a write nobody can place waits as unknown, never dropped'

    # the wall refused it by its last name: the card is that folder's, a write as the line writes it - or there is no card
    s = MemoryStore(); tid = Factory(s).task(title='Size the market', kind='general', status='in_progress')
    with mock.patch.object(sandbox, 'platform', lambda: 'win'), mock.patch.object(sandbox, 'why_not', return_value=''):
        out = readgate.refused(s, tid, 'sid-1', {'rawOutput': {'output': REFUSAL}}, cmd=line, cwd=cwd)
    cards = [json.loads(r['DraftText']) for r in _pending(s, tid)]
    assert all(_n(f) == _n(parent) for c in cards for f in [*c['reads'], c['where']]), f'{shell}, {given}: his card names {cards[0]["reads"]}'
    if named:
        [c] = cards
        assert c['what'] == f'write market in {parent.name}' and out
    else: assert not cards and out == {}, f'{shell}, {given}: no folder is known, so none is asked for'


def test_a_refusal_with_no_line_names_only_what_is_there_in_its_shells_folder(world):
    s = MemoryStore(); tid = Factory(s).task(title='Size the market', kind='general', status='in_progress')
    (world / 'work' / 'market').mkdir()
    with mock.patch.object(sandbox, 'platform', lambda: 'win'), mock.patch.object(sandbox, 'why_not', return_value=''):
        assert readgate.refused(s, tid, 'sid-1', REFUSAL) == {} and not _pending(s, tid), 'nothing says where: no card names a guess'
        assert readgate.refused(s, tid, 'sid-1', REFUSAL.replace('market', 'plans'), cwd=str(world / 'work')) == {} and not _pending(s, tid)
        assert readgate.refused(s, tid, 'sid-1', REFUSAL, cwd=str(world / 'work'))
    [c] = [json.loads(r['DraftText']) for r in _pending(s, tid)]
    assert [_n(f) for f in c['reads']] == [_n(world / 'work' / 'market')]


def test_a_file_tools_relative_path_is_read_in_its_sessions_folder_or_is_unknown(world):
    assert readgate.tool_paths({'file_path': 'market/notes.md'}) == [None]
    assert readgate.tool_paths({'file_path': 'market/notes.md'}, cwd=str(world / 'work')) == [os.path.join(str(world / 'work'), 'market', 'notes.md')]
    assert readgate.at('~/market') == os.path.join(str(world / 'home'), 'market') and readgate.at('market') is None
