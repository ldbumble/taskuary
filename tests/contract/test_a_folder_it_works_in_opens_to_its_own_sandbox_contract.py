"""A COMMAND THE AGENT RUNS IN A FOLDER IT WAS GIVEN WORKS THE SAME WALLED AS UNWALLED (the owner, 2026-12-07: "the sandbox must work exactly
the same as no sandbox apart from permission asks"). Inside the wall a CLI's own sandbox lets a command into its roots alone - Codex's MXC
one refused git in his checkout ("this operation must be run in a work tree") - so every folder of his a task works in is one of them: each
checkout, each folder he named on the task, each folder he let agents into, by its long name, on the argv road and over ACP alike.

THIS FILE IS THE OWNER'S: no agent edits it, or tests/contract/LOCK, without his written OK (tests/test_contract_lock.py holds its hash).
A test here that fails is a broken product, never a test to adjust.
"""
import json, os
from pathlib import Path
from unittest import mock

import pytest

from taskuary import agents, agenttools, readgate, sandboxsetup
from taskuary.store import MemoryStore


pytestmark = pytest.mark.acp            # ...the real adapters' launch, as the ACP road's own tests see it


def _long(p) -> str: return os.path.normcase(os.path.realpath(p))


def test_every_folder_a_task_works_in_is_a_root_of_its_clis_own_sandbox(tmp_path):
    named, kept, co, never = (tmp_path / n for n in ('his books', 'shared folder', 'a checkout', 'not given'))
    for d in (named, kept, co, never): d.mkdir()
    s = MemoryStore()
    tid = s.create_task({'Title': 'Fix the totals', 'Kind': 'general', 'Source': 'manual', 'OriginBase': 'owner',
                         'Summary': f'The files are in {named} - fix the totals there.'}, 'owner')
    s.set_setting(sandboxsetup.FOLDERS, json.dumps({str(kept): 'write'}), 'owner')
    with mock.patch.object(readgate, 'checkouts', return_value=[str(co)]):
        given = readgate.work_folders(s, tid) + readgate.granted(s, tid)
        args = agenttools.session_args(s, 'codex', tid)
    assert {_long(p) for p in (named, kept, co)} <= {_long(p) for p in given}
    [roots] = [agents._toml_value(a.split('=', 1)[1]) for a in args if str(a).startswith(agents.ROOTS + '=')]
    with mock.patch.object(agents, '_resolve_cmd', return_value=['codex']):
        dirs = agents.acp_launch({'cmd': 'codex', 'args': args, 'acp_cmd': ['codex-acp']})['dirs']
    for road in (roots, dirs):
        have = {_long(r) for r in road}
        assert all(_long(p) in have for p in given), (road, given)
        assert _long(never) not in have, road
