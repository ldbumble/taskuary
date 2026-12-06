"""Setting the wall up (sandboxsetup.py): his settings copied one way into the agents' home, his Set up press, the agents' own sign-in, the start
a wall that cannot be built holds, and the card's one line. No OS change anywhere: the elevation and the wall's own checks are stand-ins."""
import json, os, time
from pathlib import Path
from unittest import mock

import pytest

from taskuary import clisetup, config, funnel, general, guard, sandbox, sandboxsetup, spawn, taskstate, terminal
from taskuary.store import MemoryStore
from taskuary.testing import Factory


@pytest.fixture
def his(tmp_path, monkeypatch):
    "His ~/.claude, ~/.claude.json and ~/.codex (invented), and an empty agent home."
    c, x, h = tmp_path / 'his' / '.claude', tmp_path / 'his' / '.codex', tmp_path / 'agent'
    for d in (c / 'skills' / 'pdf', c / 'agents', x / 'skills' / 'deck'): d.mkdir(parents=True)
    (c / 'settings.json').write_text(json.dumps({'model': 'opus', 'sandbox': {'enabled': True}}))
    (c / 'CLAUDE.md').write_text('# Alex Doyle\n')
    (c / 'skills' / 'pdf' / 'SKILL.md').write_text('pdf skill')
    (c / '.claude.json').write_text(json.dumps({'oauthAccount': {'emailAddress': 'alex@northwind.example'}, 'mcpServers': {
        'notes': {'command': 'npx', 'args': ['notes-mcp']},
        'cloud': {'command': 'aws-mcp', 'env': {'AWS_SHARED_CREDENTIALS_FILE': '~/.aws/credentials'}},
        'tracker': {'command': 'tracker-mcp', 'env': {'TRACKER_TOKEN': '${TRACKER_TOKEN}'}}}}))
    (x / 'config.toml').write_text('model = "gpt-5"\ncli_auth_credentials_store = "keyring"\n\n[windows]\nsandbox = "elevated"\n\n'
                                   '[mcp_servers.ledger]\ncommand = "ledger-mcp"\nenv_vars = ["LEDGER_KEY"]\n')
    (x / 'AGENTS.md').write_text('be brief')
    (x / 'auth.json').write_text('{"his": "sign-in"}')
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(c)); monkeypatch.setenv('CODEX_HOME', str(x)); monkeypatch.setenv('TASKUARY_AGENT_HOME', str(h))
    return c, x, h


def _snap(d: Path) -> dict: return {str(p): (p.read_bytes(), p.stat().st_mtime_ns) for p in d.rglob('*') if p.is_file()}


def test_his_settings_are_copied_one_way_and_his_originals_are_never_written(his):
    c, x, h = his
    before = _snap(c.parent)
    with mock.patch.object(sandboxsetup.sys, 'platform', 'win32'): assert sandboxsetup.sync()
    assert _snap(c.parent) == before
    assert (h / 'claude' / 'CLAUDE.md').read_text() == '# Alex Doyle\n' and (h / 'claude' / 'skills' / 'pdf' / 'SKILL.md').is_file()
    assert json.loads((h / 'claude' / 'settings.json').read_text())['sandbox']['enabled'] is True        # ...on Windows his settings stand
    # his user-scope MCP servers ride over; his own sign-in's account does not
    j = json.loads((h / 'claude' / '.claude.json').read_text())
    assert set(j['mcpServers']) == {'notes', 'cloud', 'tracker'} and 'oauthAccount' not in j
    cfg = (h / 'codex' / 'config.toml').read_text()
    assert 'elevated' not in cfg and 'keyring' not in cfg and cfg.startswith('cli_auth_credentials_store = "file"\n')
    assert sandboxsetup.tomllib.loads(cfg)['cli_auth_credentials_store'] == 'file'
    assert (h / 'codex' / 'AGENTS.md').read_text() == 'be brief' and not (h / 'codex' / 'auth.json').exists()     # never a copy of his sign-in
    # ...unchanged, nothing is copied again; a change is, alone
    # ...on the same system (the copy is stamped with it: a Mac's differs, Claude's sandbox off)
    with mock.patch.object(sandboxsetup.sys, 'platform', 'win32'): assert sandboxsetup.sync() == []
    time.sleep(0.01); (c / 'CLAUDE.md').write_text('# changed\n')
    with mock.patch.object(sandboxsetup.sys, 'platform', 'win32'): assert sandboxsetup.sync() == ['CLAUDE.md'] and (h / 'claude' / 'CLAUDE.md').read_text() == '# changed\n'


def test_the_agents_own_sign_in_kept_in_their_claude_json_survives_a_new_copy_of_his_servers(his):
    c, _, h = his
    sandboxsetup.sync()
    p = h / 'claude' / '.claude.json'; p.write_text(json.dumps({**json.loads(p.read_text()), 'oauthAccount': {'emailAddress': 'agents@northwind.example'}}))
    time.sleep(0.01); (c / '.claude.json').write_text(json.dumps({'mcpServers': {}}))
    sandboxsetup.sync()
    assert json.loads(p.read_text()) == {'oauthAccount': {'emailAddress': 'agents@northwind.example'}, 'mcpServers': {}}


def test_on_macos_claudes_own_sandbox_is_off_in_the_copy_seatbelt_does_not_nest(his):
    c, _, h = his
    with mock.patch.object(sandboxsetup.sys, 'platform', 'darwin'): sandboxsetup.sync()
    assert json.loads((h / 'claude' / 'settings.json').read_text()) == {'model': 'opus', 'sandbox': {'enabled': False}}
    assert json.loads((c / 'settings.json').read_text())['sandbox']['enabled'] is True


def test_a_write_outside_the_agent_home_is_refused(his):
    c, _, _ = his
    with pytest.raises(PermissionError): sandboxsetup._put(c / 'settings.json', '{}')


def test_his_mcp_servers_that_need_his_secrets_or_his_own_keys_are_named(his):
    sandboxsetup.sync()
    assert sandboxsetup.broken() == ['cloud', 'ledger', 'tracker']
    assert not sandboxsetup.needs_his({'command': 'npx', 'env': {'HOME': '${HOME}'}})       # what the walled agent does get is no break


def _cfg(tmp_path, monkeypatch):
    c = {}
    monkeypatch.setattr(config, 'load', lambda: c); monkeypatch.setattr(config, '_read', lambda: c); monkeypatch.setattr(config, 'save', lambda x: c.update(x))
    return c


def test_before_set_up_nothing_changes_and_the_card_says_agents_are_not_walled_in(his, tmp_path, monkeypatch):
    _cfg(tmp_path, monkeypatch); _, _, h = his
    with mock.patch.object(sandbox, 'platform', lambda: 'win'):
        assert sandboxsetup.card() == {'walled': False, 'line': 'agents are not walled in', 'press': 'Set up'}
        assert clisetup.agent_env() == {}                                   # his own sign-in, as today
        with mock.patch.object(spawn, 'popen') as p: spawn.agent(['claude']); p.assert_called_once()
    assert not h.exists()
    with mock.patch.object(sandbox, 'platform', lambda: ''):
        assert sandboxsetup.card() == {'walled': False, 'line': 'agents are not walled in on this system', 'press': ''}


def test_set_up_writes_the_flag_only_where_the_wall_can_be_built_after_the_one_admin_prompt(his, tmp_path, monkeypatch):
    c = _cfg(tmp_path, monkeypatch)
    monkeypatch.setattr(sandboxsetup, 'win_install', lambda: ('-m', 'taskuary.sandbox_win', 'install'))     # ...its DPAPI seal: test_sandbox_win
    with mock.patch.object(sandbox, 'platform', lambda: 'win'), mock.patch.object(sandboxsetup, '_elevate', return_value='') as up, \
         mock.patch.object(sandbox, 'why_not', return_value='the agents\' user is not made yet'):
        out = sandboxsetup.set_up(cfg=c)
    up.assert_called_once_with(('-m', 'taskuary.sandbox_win', 'install'))
    assert not c.get('sandbox') and out['press'] == 'Set up' and out['error']
    with mock.patch.object(sandbox, 'platform', lambda: 'win'), mock.patch.object(sandboxsetup, '_elevate', return_value='the admin prompt was declined'), \
         mock.patch.object(sandbox, 'why_not', return_value=''):
        assert sandboxsetup.set_up(cfg=c)['error'] == 'the admin prompt was declined' and not c.get('sandbox')
    with mock.patch.object(sandbox, 'platform', lambda: 'win'), mock.patch.object(sandboxsetup, '_elevate', return_value=''), \
         mock.patch.object(sandbox, 'why_not', return_value=''):
        out = sandboxsetup.set_up(cfg=c)
    assert c['sandbox'] == {'set_up': True} and out['walled'] and 'tracker' in out['line']
    # ...macOS has no admin prompt: the home, the copy, the flag
    c.clear()
    with mock.patch.object(sandbox, 'platform', lambda: 'mac'), mock.patch.object(sandboxsetup, '_elevate') as up, \
         mock.patch.object(sandbox, 'why_not', return_value=''):
        sandboxsetup.set_up(cfg=c)
    up.assert_not_called(); assert c['sandbox'] == {'set_up': True}


def test_once_set_up_the_cli_cards_sign_in_lands_in_the_agents_home(his, tmp_path, monkeypatch):
    c = _cfg(tmp_path, monkeypatch); c['sandbox'] = {'set_up': True}; _, _, h = his
    with mock.patch.object(sandbox, 'platform', lambda: 'win'):
        assert clisetup.agent_env() == {'CLAUDE_CONFIG_DIR': str(h / 'claude'), 'CODEX_HOME': str(h / 'codex')}
        with mock.patch.object(clisetup, 'argv', return_value=['codex']), mock.patch.object(spawn, 'run') as run:
            run.return_value.returncode = 0; clisetup.signed_in('codex')
        assert run.call_args.kwargs['env']['CODEX_HOME'] == str(h / 'codex')
    assert (h / 'codex' / 'config.toml').read_text().startswith('cli_auth_credentials_store = "file"')      # synced before the sign-in


def test_the_press_is_the_owners_alone():
    assert guard.denied('POST', '/api/cli/setup/wall') and not guard.denied('GET', '/api/cli/wall')


def test_a_start_the_wall_holds_is_queued_says_why_in_one_line_and_starts_at_his_retry(tmp_path, monkeypatch):
    s = MemoryStore(); tid = Factory(s).task(title='Compare three payroll vendors', kind='general', status='in_progress')
    def brain(system, user, **kw): raise sandbox.WallError("the agents' user cannot sign on")
    with mock.patch.object(general, '_selected', return_value=('api:test', 'Test', 'm')): sess = general.GeneralSession(s, tid)
    terminal.SESSIONS[sess.sid] = sess
    try:
        with mock.patch.object(general.llm_mod, 'build_llm', return_value=brain), pytest.raises(sandbox.WallError): sess.send_prompt('compare them')
        for _ in range(40):
            if not sess.alive: break
            time.sleep(0.05)
        line = funnel.agent_story(s, tid)['line']
        assert line.startswith("The agents' user cannot sign on - the agent waits for its wall: Retry on AI CLI agents starts it"), line
        assert taskstate.retrying(s, tid) and tid in sandboxsetup.WAITING
        # ...never let go by the clock, and his Retry that builds it tries it at once
        for _ in range(len(general.RETRY_WAITS) + 2): general.queue_retry(s, tid, sandbox.WallError('x'), 'x')
        assert taskstate.retrying(s, tid)
        with mock.patch('taskuary.blackboard.drain_later') as drain: sandboxsetup.ready_again(s)
        assert tid not in sandboxsetup.WAITING and drain.called
    finally: terminal.SESSIONS.pop(sess.sid, None); sandboxsetup.WAITING.discard(tid)
