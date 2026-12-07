"""INSIDE THE WALL CODEX RUNS NO SANDBOX OF ITS OWN, AND EVERY COMMAND IT RUNS REACHES THE GATE (the owner, 2026-12-07: "the sandbox must work
exactly the same as no sandbox apart from permission asks"; "It should work like normal.."). Codex's MXC sandbox nested in the wall let a command
into its writable roots alone, and git failed in his checkout. The wall is the sandbox: no road names a [windows] sandbox for a walled Codex,
its sessions run in the mode that asks, so Codex asks to run each command and the gate judges it - a delete of his file waits for his press -
and a folder he named is never made one of Codex's writable roots to get past it.

THIS FILE IS THE OWNER'S: no agent edits it, or tests/contract/LOCK, without his written OK (tests/test_contract_lock.py holds its hash).
A test here that fails is a broken product, never a test to adjust.
"""
import json
from unittest import mock

import pytest

from taskuary import agents, agenttools, gate, harness, sandbox, sandboxsetup, shellgate
from taskuary.store import MemoryStore

try: import tomllib
except ImportError: import tomli as tomllib

pytestmark = [pytest.mark.acp, pytest.mark.wall]      # ...the real adapters' launch and the real wall, never conftest's stand-ins
PS = r'C:\WINDOWS\System32\WindowsPowerShell\v1.0\powershell.exe'


def test_a_walled_codex_has_no_sandbox_of_its_own_and_asks_for_every_command(tmp_path):
    named = tmp_path / 'ledger'; named.mkdir()
    s = MemoryStore()
    tid = s.create_task({'Title': 'Keep cents', 'Kind': 'general', 'Source': 'manual', 'OriginBase': 'owner',
                         'Summary': f'In my checkout at {named}: keep the cents.'}, 'owner')
    with mock.patch.object(sandbox, 'platform', lambda: 'win'):
        assert sandbox.on() and sandbox.nests()
        args = agenttools.session_args(s, 'codex', tid)
        with mock.patch.object(agents, '_resolve_cmd', return_value=['codex']):
            launch = agents.acp_launch({'cmd': 'codex', 'args': args, 'acp_cmd': ['codex-acp']})
    assert not [a for a in args if 'windows.' in str(a) or 'danger-full-access' in str(a)], args
    assert launch['mode'] == 'workspace-write', 'its sessions run in the mode that asks (on-request)'
    assert 'windows' not in tomllib.loads(harness.codex_config(1, 'AI', 'https://gateway.example/v1', 'hydrogen')), "an AI card's Codex too"
    for his in ('elevated', 'mxc', 'unelevated'):
        assert 'sandbox' not in (tomllib.loads(sandboxsetup.codex_config(f'[windows]\nsandbox = "{his}"\n')).get('windows') or {}), his
    # ...a folder he named is never one of its writable roots: a command there is asked, as every other
    roots = [a for a in args if str(a).startswith(agents.ROOTS + '=')]
    assert not any(named.name in str(r) for r in roots) and not any(named.name in d for d in launch['dirs']), (roots, launch['dirs'])


def test_a_delete_of_his_file_codex_asks_to_run_waits_for_his_press(tmp_path):
    s = MemoryStore(); tid = s.create_task({'Title': 'Tidy the ledger', 'Kind': 'general', 'Status': 'open'}, 'owner')
    cmd = r'Remove-Item C:\Users\alex\Documents\ledger\junk.txt' if __import__('os').name == 'nt' else 'rm -rf /Users/alex/Documents/old'
    tc = {'toolCallId': 'c0', 'title': 'Run command', 'kind': 'execute', 'rawInput': {'command': f'"{PS}" -Command "{cmd}"', 'cwd': str(tmp_path)}}
    with mock.patch.object(shellgate, 'trusted', return_value=''):
        got = gate.tool_call(tc, {'store': s, 'task_id': tid, 'cwd': str(tmp_path), 'sid': 'run1', 'cli': 'codex'})
    cards = s._rows("SELECT DraftText FROM review WHERE TaskId=? AND Kind='action' AND Status='pending'", (tid,))
    assert got[0] == gate.HELD and len(cards) == 1 and cmd in json.loads(cards[0]['DraftText'])['command'], (got, cards)
