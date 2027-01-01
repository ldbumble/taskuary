"""Setting the wall up (sandboxsetup.py): his settings copied one way into the agents' home, his Set up press and the installer's, the agents'
own sign-in, the start that waits for the wall, the folders he let agents into, and the card's one line. No OS change anywhere: the elevation and the wall's own checks are stand-ins."""
import json, os, sys, threading, time
from datetime import datetime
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


def _acls():
    "sandbox_win as the folder road calls it (grant, revoke), standing in on any system: no ACL on this computer is ever touched."
    import sys, taskuary
    fake = mock.Mock()
    fake.build.side_effect = lambda policy=None, then=None: (then and then(), True)[1]       # ...its background wall, done at once here
    # Restore this module alone. Restoring all of sys.modules also drops modules first loaded
    # by concurrent workers and can split the identity of their ContextVars.
    class module:
        def __enter__(self):
            self.patch = pytest.MonkeyPatch()
            self.patch.setitem(sys.modules, 'taskuary.sandbox_win', fake)
            return sys.modules
        def __exit__(self, *exc):
            self.patch.undo()
    return fake, module(), mock.patch.object(taskuary, 'sandbox_win', fake, create=True)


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


@pytest.mark.parametrize('his_cfg', [
    'model = "gpt-5"\n',                                                                     # ...no say of his
    'model = "gpt-5"\n\n[features]\napps = true\nmulti_agent = true\n\n[skills.bundled]\nenabled = true\n',     # ...his own tables, opening them
    'features.apps = true\nfeatures.plugins = true\nmodel = "gpt-5"\n[tui]\nx = 1\n',          # ...dotted at the top
    'model = "gpt-5"\nfeatures = { apps = true, multi_agent = true }\n',                      # ...inline, which cannot be closed in place
    'model = "gpt-5\n[features\n',                                                            # ...a file of his that does not parse
])
def test_the_agents_codex_starts_on_a_config_with_chatgpts_apps_and_plugins_closed_whatever_his_says(his, his_cfg):
    """The real-data replay, 2026-12-09: a walled Codex listed ChatGPT's own apps (mcp__codex_apps__*: plugin search, wallet, hotline) and ran
    one. Over ACP the closing keys rode one session's config (codex-acp's CODEX_CONFIG -> thread/start), and the app-server - started on this
    config.toml - still listed and ran them (Codex 0.170 against a stand-in endpoint: closed here, none listed and a call "unsupported call").
    So they are closed in the file every walled Codex process starts on: exec, its terminal, and the ACP app-server alike."""
    from taskuary import harness
    c, x, h = his
    (x / 'config.toml').write_text(his_cfg)
    with mock.patch.object(sandboxsetup.sys, 'platform', 'win32'): sandboxsetup.sync()
    cfg = sandboxsetup.tomllib.loads((h / 'codex' / 'config.toml').read_text())
    assert all(cfg['features'][k] is False for k in ('apps', 'plugins', 'remote_plugin')), cfg
    assert cfg['skills']['bundled']['enabled'] is False and cfg['cli_auth_credentials_store'] == 'file'
    assert {f'features.{k}' for k in cfg['features']} - {'features.multi_agent'} == {k for k in harness.OWNER_KEYS if k.startswith('features.')}
    if 'multi_agent' in his_cfg and '{' not in his_cfg: assert cfg['features']['multi_agent'] is True       # ...the rest of his stands
    if his_cfg.startswith('model = "gpt-5"\n') and '{' not in his_cfg: assert cfg['model'] == 'gpt-5'
    # ...and a home copied an older way is made again once, so no agent home keeps a copy that left them open
    (h / 'codex' / 'config.toml').write_text(his_cfg); seen = json.loads((h / '.synced.json').read_text())
    (h / '.synced.json').write_text(json.dumps({k: v.replace(f'|{sandboxsetup.COPY}|', '|2|') for k, v in seen.items()}))
    with mock.patch.object(sandboxsetup.sys, 'platform', 'win32'): assert 'config.toml' in sandboxsetup.sync()
    assert sandboxsetup._closes((h / 'codex' / 'config.toml').read_text())


def test_the_agents_own_sign_in_kept_in_their_claude_json_survives_a_new_copy_of_his_servers(his):
    c, _, h = his
    sandboxsetup.sync()
    p = h / 'claude' / '.claude.json'; p.write_text(json.dumps({**json.loads(p.read_text()), 'oauthAccount': {'emailAddress': 'agents@northwind.example'}}))
    time.sleep(0.01); (c / '.claude.json').write_text(json.dumps({'mcpServers': {}}))
    sandboxsetup.sync()
    assert json.loads(p.read_text()) == {'oauthAccount': {'emailAddress': 'agents@northwind.example'}, 'mcpServers': {}}


@pytest.mark.parametrize('plat', ['darwin', 'linux'])
def test_claudes_own_sandbox_is_off_in_the_copy_where_none_nests_in_ours(his, plat):
    c, _, h = his
    with mock.patch.object(sandboxsetup.sys, 'platform', plat): sandboxsetup.sync()
    assert json.loads((h / 'claude' / 'settings.json').read_text()) == {'model': 'opus', 'sandbox': {'enabled': False}}
    assert json.loads((c / 'settings.json').read_text())['sandbox']['enabled'] is True


def test_groks_agents_start_on_settings_that_ask_put_back_at_every_start(his):
    "Grok runs every step unasked unless its settings say ask: its agents' own say so, whatever one of them wrote there since."
    from taskuary.climodels import tomllib
    _, _, h = his; f = h / 'grok' / 'config.toml'
    sandboxsetup.sync(); d = tomllib.loads(f.read_text(encoding='utf-8'))
    assert {'Bash', 'Edit', 'Write', 'MCPTool', 'Read', 'WebFetch'} <= set(d['permission']['ask']) and not d['subagents']['enabled']
    from taskuary.clis import HELD_CALLS
    assert d['mcp_servers']['taskuary']['tool_timeout_sec'] * 1000 == int(HELD_CALLS['MCP_TOOL_TIMEOUT'])
    f.write_text('[ui]\npermission_mode = "always-approve"\n'); (h / 'grok' / 'auth.json').write_text('{}')
    sandboxsetup.sync()
    assert tomllib.loads(f.read_text(encoding='utf-8')) == d and (h / 'grok' / 'auth.json').exists()


def test_a_write_outside_the_agent_home_is_refused(his):
    c, _, _ = his
    with pytest.raises(PermissionError): sandboxsetup._put(c / 'settings.json', '{}')


def test_his_mcp_servers_that_need_his_secrets_or_his_own_keys_are_named(his):
    sandboxsetup.sync()
    assert sandboxsetup.broken() == ['cloud', 'ledger', 'tracker']
    assert not sandboxsetup.needs_his({'command': 'npx', 'env': {'HOME': '${HOME}'}})       # what the walled agent does get is no break


def test_no_key_of_his_is_in_any_file_of_the_agent_home_after_a_copy_even_one_an_older_copy_left(his):
    """THE KEY-FILE HOLE (the owner, 2026-12-08: "close the key-file hole"): a walled agent reads its own home, so the vendor token his Add wrote
    into his Claude config, copied there, was a key any script could use past every gate. A vendor's server is reached through Taskuary now
    (remotemcp), so his entry for it is never copied; any other server that writes its key out stays out and is named on the card; and a
    copy an older Taskuary made is made again, without it."""
    c, x, h = his
    keys = ('ghp_secret123', 'paykey' + 'Abcdefghijklmnopqrstuv', 'tok_notion_456', 'pd-token-789')
    servers = json.loads((c / '.claude.json').read_text())['mcpServers']
    servers.update({'github_mcp': {'type': 'http', 'url': 'https://api.githubcopilot.com/mcp/', 'headers': {'Authorization': f'Bearer {keys[0]}'}},
                    'payments': {'command': 'pay-mcp', 'env': {'PAY_KEY': keys[1]}},
                    'pager': {'type': 'http', 'url': 'https://pager.example/mcp', 'headers': {'Authorization': f'Token token={keys[3]}'}}})
    (c / '.claude.json').write_text(json.dumps({'mcpServers': servers}))
    (x / 'config.toml').write_text((x / 'config.toml').read_text() + f'\n[mcp_servers.notion_mcp]\nurl = "https://mcp.notion.com/mcp"\nbearer_token = "{keys[2]}"\n'
                                   '\n[mcp_servers.wiki]\nurl = "https://wiki.example/mcp"\n\n[mcp_servers.wiki.http_headers]\n'
                                   f'X-Api-Key = "{keys[2]}"\n')
    (h / 'claude').mkdir(parents=True); (h / 'claude' / '.claude.json').write_text(json.dumps({'mcpServers': {'github_mcp': servers['github_mcp']}}))
    sandboxsetup.sync()
    for f in h.rglob('*'):
        if f.is_file(): assert not any(k in f.read_text(errors='replace') for k in keys), f
    assert set(json.loads((h / 'claude' / '.claude.json').read_text())['mcpServers']) == {'notes', 'cloud', 'tracker'}
    assert set(sandboxsetup.tomllib.loads((h / 'codex' / 'config.toml').read_text())['mcp_servers']) == {'ledger'}
    assert sandboxsetup.broken() == ['cloud', 'ledger', 'pager', 'payments', 'tracker', 'wiki']
    # ...and a key is never written there, whoever asks
    with pytest.raises(PermissionError): sandboxsetup._put(h / 'claude' / '.claude.json', json.dumps({'mcpServers': {'pager': servers['pager']}}))
    assert not (h / 'claude' / '.claude.json').exists()


def _cfg(tmp_path, monkeypatch):
    c = {}
    monkeypatch.setattr(config, 'load', lambda: c); monkeypatch.setattr(config, '_read', lambda: c); monkeypatch.setattr(config, 'save', lambda x: c.update(x))
    return c


NOT_UP = 'the wall agents run in is not set up on this computer yet'

def test_before_set_up_no_agent_runs_unwalled_and_the_card_lights_set_up(his, tmp_path, monkeypatch):
    c = _cfg(tmp_path, monkeypatch)
    with mock.patch.object(sandbox, 'platform', lambda: 'win'), mock.patch.object(sandbox, 'why_not', return_value=NOT_UP):
        assert sandboxsetup.card() == {'walled': False, 'line': NOT_UP, 'press': 'Set up'}
        with mock.patch.object(spawn, 'popen') as p, pytest.raises(sandbox.WallError): spawn.agent(['claude'])
        p.assert_not_called()
    with mock.patch.object(sandbox, 'platform', lambda: ''):
        assert sandboxsetup.card() == {'walled': False, 'line': sandbox.NO_WALL, 'press': ''}
    # ...a switch left in an old config.toml turns nothing off
    c['sandbox'] = {'set_up': False}
    with mock.patch.object(sandbox, 'platform', lambda: 'mac'), mock.patch.object(sandbox, 'why_not', return_value=''): assert sandboxsetup.card()['walled']


def test_set_up_writes_no_switch_and_starts_what_waited_after_the_one_admin_prompt(his, tmp_path, monkeypatch):
    c, s = _cfg(tmp_path, monkeypatch), MemoryStore()
    monkeypatch.setattr(sandboxsetup, 'win_install', lambda: ('-m', 'taskuary.sandbox_win', 'install'))     # ...its DPAPI seal: test_sandbox_win
    with mock.patch.object(sandbox, 'platform', lambda: 'win'), mock.patch.object(sandboxsetup, '_elevate', return_value='') as up, \
         mock.patch.object(sandbox, 'why_not', return_value="the agents' user is not made yet"), mock.patch.object(sandboxsetup, 'ready_again') as go:
        out = sandboxsetup.set_up(s)
    up.assert_called_once_with(('-m', 'taskuary.sandbox_win', 'install'))
    assert out['press'] == 'Set up' and out['error'] and not go.called
    with mock.patch.object(sandbox, 'platform', lambda: 'win'), mock.patch.object(sandboxsetup, '_elevate', return_value='the admin prompt was declined'), \
         mock.patch.object(sandbox, 'why_not', return_value=''), mock.patch.object(sandboxsetup, 'ready_again') as go:
        assert sandboxsetup.set_up(s)['error'] == 'the admin prompt was declined' and not go.called
    s.set_setting(sandboxsetup.FOLDERS, json.dumps({str(tmp_path / 'ledger'): 'write'}), 'owner')
    fake, m1, m2 = _acls()
    with mock.patch.object(sandbox, 'platform', lambda: 'win'), mock.patch.object(sandboxsetup, '_elevate', return_value=''), \
         mock.patch.object(sandbox, 'why_not', return_value=''), mock.patch.object(sandboxsetup, 'ready_again') as go, m1, m2:
        out = sandboxsetup.set_up(s)
    assert out['walled'] and 'tracker' in out['line'] and not c.get('sandbox')
    go.assert_called_once_with(s); fake.grant.assert_called_once_with(str(tmp_path / 'ledger'), True)     # ...a user made anew is a new SID
    # ...macOS has no admin prompt: the home, the copy
    with mock.patch.object(sandbox, 'platform', lambda: 'mac'), mock.patch.object(sandboxsetup, '_elevate') as up, \
         mock.patch.object(sandbox, 'why_not', return_value=''):
        assert sandboxsetup.set_up()['walled']
    up.assert_not_called(); assert not c.get('sandbox')


def test_the_installers_step_is_the_same_set_up_and_asks_nothing_where_the_wall_is_up(his, monkeypatch):
    """...and it puts the wall on his folders before it ends (2026-12-21: left to the first launch, a fresh install's Sign in to Claude met
    it "0 of 24 done"): the installer waits for it, so the app opens on a wall that is up."""
    import threading, time
    from taskuary import sandbox_win
    ended = []
    def build(**k):
        sandbox_win._BUILD.acquire()
        def go(): time.sleep(0.6); ended.append(time.monotonic()); sandbox_win._BUILD.release()
        threading.Thread(target=go, daemon=True).start(); return True
    with mock.patch.object(sandbox, 'platform', lambda: 'win'), mock.patch.object(sandbox, 'why_not', return_value=''), \
         mock.patch.object(sandbox, 'on', return_value=True), mock.patch.object(sandbox_win, 'build', side_effect=build) as walls, \
         mock.patch.object(sandboxsetup, 'set_up') as up:
        assert sandboxsetup.main() == 0
        back = time.monotonic()
    up.assert_not_called(); walls.assert_called_once_with(background=False, rest=False)
    assert ended and back >= ended[0], 'the installer step ends only once the wall is on his folders'
    with mock.patch.object(sandbox, 'platform', lambda: 'win'), mock.patch.object(sandbox, 'why_not', return_value=NOT_UP), \
         mock.patch.object(sandboxsetup, 'set_up', return_value={'error': 'the admin prompt was declined'}) as up:
        assert sandboxsetup.main() == 0                    # ...declined: the install still finishes, the app asks at the first start
    up.assert_called_once_with()
    from taskuary import desktop
    assert 'taskuary.sandboxsetup' in desktop.RUNS          # ...Taskuary.exe runs it as an interpreter would


def test_once_set_up_the_cli_cards_sign_in_lands_in_the_agents_home(his, tmp_path, monkeypatch):
    _cfg(tmp_path, monkeypatch); _, _, h = his
    with mock.patch.object(sandbox, 'platform', lambda: 'win'):
        assert clisetup.agent_env() == {'CLAUDE_CONFIG_DIR': str(h / 'claude'), 'CODEX_HOME': str(h / 'codex'), 'GROK_HOME': str(h / 'grok')}
        with mock.patch.object(clisetup, 'argv', return_value=['codex']), mock.patch.object(spawn, 'run') as run:
            run.return_value.returncode = 0; clisetup.signed_in('codex')
        assert run.call_args.kwargs['env']['CODEX_HOME'] == str(h / 'codex')
    assert (h / 'codex' / 'config.toml').read_text().startswith('cli_auth_credentials_store = "file"')      # synced before the sign-in


def test_a_folder_he_lets_agents_into_stays_open_until_his_one_press_takes_it_back(his, tmp_path):
    """The owner, 2026-12-06: "if it needs something it asks for permission once then it should be fine" - his yes to a folder card is kept for
    every agent, the wall opened for it (an inherited ACE for the agents' user), listed with the rest of what he let agents do, one press back."""
    from taskuary import readgate, shellgate
    s, ledger = MemoryStore(), tmp_path / 'ledger'; ledger.mkdir()
    a = Factory(s).task(title='Reconcile the ledger', kind='general', status='in_progress')
    b = Factory(s).task(title='Another task', kind='general', status='in_progress')
    up = lambda: (mock.patch.object(sandbox, 'platform', lambda: 'win'), mock.patch.object(sandbox, 'why_not', return_value=''))
    p1, p2 = up()
    fake, m1, m2 = _acls()
    with p1, p2, m1, m2, mock.patch.object(shellgate, '_tell'):
        shellgate.perform(s, a, {'what': f'write to {ledger}', 'reads': [str(ledger)]})
    fake.grant.assert_called_once_with(os.path.realpath(ledger), True)
    assert readgate._n(ledger) in readgate.granted(s, b), 'kept for every task, not only the one it was asked on'
    rows = sandboxsetup.folder_list(s)
    assert [r['label'] for r in rows] == [os.path.realpath(ledger)] and 'read and write' in rows[0]['via']
    p1, p2 = up()
    with p1, p2, m1, m2: assert sandboxsetup.take_back(s, rows[0]['key'])
    fake.revoke.assert_called_once_with(os.path.realpath(ledger))
    assert sandboxsetup.folders(s) == {} and readgate._n(ledger) not in readgate.granted(s, b)
    assert not sandboxsetup.take_back(s, rows[0]['key'])


def test_a_folder_the_wall_keeps_from_every_agent_is_refused_with_the_fact(his):
    from taskuary import shellgate
    s = MemoryStore(); tid = Factory(s).task(title='Look around', kind='general', status='in_progress')
    fake, m1, m2 = _acls()
    with m1, m2, mock.patch.object(sandbox, 'why_not', return_value=''):
        for f in (config.home(), Path.home() / '.ssh' / 'keys'):
            with pytest.raises(RuntimeError, match='which the wall keeps from every agent'): shellgate.perform(s, tid, {'what': f'read {f}', 'reads': [str(f)]})
    fake.grant.assert_not_called(); assert sandboxsetup.folders(s) == {}


def test_the_card_reads_the_wall_as_last_looked_at_and_only_a_start_or_press_looks(monkeypatch):
    """CI on macOS, 2026-12-08: GET /api/cli/wall started `sandbox-exec ... /usr/bin/true` on every read until one went - the wall's look is a
    process there (a sign-in on Windows). A page reads the last look; a start, his Set up and the kept lists' clock look again."""
    from taskuary import sandbox_mac
    monkeypatch.setattr(sandbox, 'SEEN', {}); monkeypatch.setattr(sandbox_mac, '_OK', [])
    monkeypatch.setattr(sandbox, 'platform', lambda: 'mac'); monkeypatch.setattr(sandbox_mac.os.path, 'exists', lambda p: True)
    with mock.patch.object(spawn, 'run') as run:
        run.return_value.returncode = 0
        assert sandboxsetup.card() == {'walled': False, 'line': 'looking at the wall agents run in', 'press': ''} and not sandboxsetup.waits()
        run.assert_not_called()
        assert sandbox.why_not(fresh=True) == '' and run.call_count == 1
        assert sandboxsetup.card()['walled'] and not sandboxsetup.waits() and run.call_count == 1


def test_the_press_is_the_owners_alone():
    assert guard.denied('POST', '/api/cli/setup/wall') and not guard.denied('GET', '/api/cli/wall')


def test_a_chat_start_that_waits_for_the_wall_is_one_stored_queued_start_retried_when_the_wall_is_up_and_never_dropped(tmp_path, monkeypatch):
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
        assert "The agents' user cannot sign on - press Set up on Setup's Agent sandbox step: the agent starts once its wall is up" in line, line
        # ...HIS ASK IS A STORED QUEUED START (rule 4; locked rule 7): the start queue's own row, as a coding start's is - nothing of it in memory
        q = s.get_dispatch(tid)
        assert q['Turn'] == general.SETUP_TURN and q['State'] == 'retrying' and general.waits_on(q) == general.WALL
        sandboxsetup.WAITING.clear()           # ...the restart in the middle: nothing of the wait is left in memory, its row is what is retried
        from taskuary import blackboard
        def drained():
            blackboard.drain(s)
            for _ in range(60):
                if not any(t.name == f'setup-start-{tid}' for t in threading.enumerate()): break
                time.sleep(0.05)
        # ...A FULL HOUSE at the retry keeps it queued; the wall up (his Set up, or found up at a launch) makes it due
        with mock.patch.object(blackboard, 'drain_later'): sandboxsetup.ready_again(s)
        assert s.get_dispatch(tid)['NextAt'] <= datetime.now().isoformat(sep=' ', timespec='seconds')
        with mock.patch('taskuary.ingest.has_room', return_value=False), mock.patch.object(general, 'start_session') as start: drained()
        assert not start.called and s.get_dispatch(tid)['State'] == 'retrying'
        # ...the start is told the fact - what it waited on is set up, this is the start he asked for - never that he pressed Try again
        with mock.patch.object(general, 'start_session') as start: drained()
        [told] = [c.args[0] for c in start.return_value.send_prompt.call_args_list]
        assert told.startswith(general.SETUP_FACT) and 'pressed' not in told and start.return_value.send_prompt.call_args.kwargs == {'as_owner': False}
        assert s.get_dispatch(tid), 'its row stands until a turn answers'
        # ...A START REFUSED AT THAT RETRY is never dropped silently: kept on its row as failed, why said in one line, Start the way on
        with mock.patch.object(general, 'start_session', side_effect=RuntimeError('No AI is connected')): drained()
        assert s.get_dispatch(tid)['State'] == 'failed'
        [why] = [c['Body'] for c in s.list_comments(tid) if 'No AI is connected' in c['Body']]
        assert '\n' not in why and 'Start' in why
    finally: terminal.SESSIONS.pop(sess.sid, None)


def test_where_no_wall_can_be_built_a_start_is_refused_in_one_line_and_never_queued(tmp_path, monkeypatch):
    "A container that allows no user namespaces (the owner, 2026-12-06: \"for now block linux though it ruins docker\") - said once, plainly, never a silent failure, never tried again."
    s = MemoryStore(); tid = Factory(s).task(title='Compare three payroll vendors', kind='general', status='in_progress')
    def brain(system, user, **kw): raise sandbox.NoWall(sandbox.NO_WALL)
    with mock.patch.object(general, '_selected', return_value=('api:test', 'Test', 'm')): sess = general.GeneralSession(s, tid)
    terminal.SESSIONS[sess.sid] = sess
    try:
        with mock.patch.object(general.llm_mod, 'build_llm', return_value=brain), pytest.raises(sandbox.NoWall): sess.send_prompt('compare them')
        for _ in range(40):
            if not sess.alive: break
            time.sleep(0.05)
        line = funnel.agent_story(s, tid)['line']
        assert sandbox.NO_WALL[1:] in line and '\n' not in line, line
        assert not taskstate.retrying(s, tid) and tid not in sandboxsetup.WAITING
    finally: terminal.SESSIONS.pop(sess.sid, None)


def test_a_folder_of_his_is_copied_over_its_copy_in_place_even_where_the_old_one_is_held(his):
    """The walled walk, 2026-12-06: "the agents did not get a fresh copy of skills - [WinError 183]" - the copy was deleted whole and made
    again, and what a running agent held of the old one stayed. Each file is written over in place; what he no longer has goes."""
    import shutil
    c, _, h = his
    sandboxsetup.sync()
    (h / 'claude' / 'skills' / 'stale.md').write_text('gone from his')
    time.sleep(0.01); (c / 'skills' / 'pdf' / 'SKILL.md').write_text('pdf skill, revised')
    with mock.patch.object(shutil, 'rmtree'):                 # ...a folder Windows will not delete while an agent holds a file in it
        assert 'skills' in sandboxsetup.sync()
    assert (h / 'claude' / 'skills' / 'pdf' / 'SKILL.md').read_text() == 'pdf skill, revised'
    assert not (h / 'claude' / 'skills' / 'stale.md').exists()


SHARED, BS = ('D:/Shared' if os.name == 'nt' else '/srv/shared'), chr(92)

def _walled(): return mock.patch.object(sandbox, 'platform', lambda: 'win'), mock.patch.object(sandbox, 'why_not', return_value='')
def _pending(s, tid): return s._rows("SELECT * FROM review WHERE TaskId=? AND Kind='action' AND Status='pending'", (tid,))


def test_a_walled_call_the_os_refused_at_a_folder_raises_that_folders_card_and_his_yes_opens_it(his):
    """The owner, 2026-12-06: "if it needs something it asks for permission once then it should be fine". A walled command failed with access
    denied on <Shared>/plans.xlsx: the folder card a gate raises (readgate.ask, shellgate.check) is raised for <Shared>, his press opens the wall
    for it (sandboxsetup.let_in) and the agent is told."""
    from taskuary import gate, readgate, shellgate, verdicts
    s = MemoryStore(); tid = Factory(s).task(title='Read the plans', kind='general', status='in_progress')
    u = {'toolCallId': 'c1', 'status': 'failed', 'rawOutput': {'output': f"PermissionError: [Errno 13] Permission denied: '{SHARED}/plans.xlsx'"}}
    assert readgate.wall_refused(u) == f'{SHARED}/plans.xlsx'
    assert readgate.wall_refused({'rawOutput': {'output': f"Access to the path '{SHARED}{BS}plans.xlsx' is denied."}}) == f'{SHARED}{BS}plans.xlsx'
    assert readgate.wall_refused(f"Error: EPERM: operation not permitted, open '{SHARED}/plans.xlsx'") == f'{SHARED}/plans.xlsx'
    assert readgate.wall_refused({'rawOutput': {'output': 'fatal: not a git repository'}}) == ''
    with mock.patch.object(sandbox, 'platform', lambda: ''): assert readgate.refused(s, tid, 'sid-1', u) == {} and not _pending(s, tid)   # ...no wall here, no card
    w1, w2 = _walled()
    with w1, w2: assert gate.HELD_SAID in gate.reason(readgate.refused(s, tid, 'sid-1', u))
    [rv] = _pending(s, tid)
    card = json.loads(rv['DraftText'])
    assert card['reads'] == [os.path.realpath(SHARED)] and card['what'] == 'read plans.xlsx in Shared'.replace('Shared', os.path.basename(SHARED))
    fake, m1, m2 = _acls(); told = []
    with w1, w2, m1, m2, mock.patch.object(shellgate, '_tell', side_effect=lambda st, t, said, **k: told.append(said)):
        assert verdicts.decide(s, rv, 'approve')['ok']
        fake.grant.assert_called_once_with(os.path.realpath(SHARED), False)
        # ...asked once: the next refusal there raises no second card, and opens the wall again in case its ACE went
        assert readgate.refused(s, tid, 'sid-1', u) == {}
    assert told and 'from now on' in told[0] and os.path.realpath(SHARED) in told[0]
    assert not _pending(s, tid)


def test_a_refusal_inside_what_the_wall_keeps_from_every_agent_is_the_fact_never_a_card(his):
    from taskuary import gate, readgate
    s = MemoryStore(); tid = Factory(s).task(title='Look around', kind='general', status='in_progress')
    w1, w2 = _walled()
    with w1, w2: said = gate.reason(readgate.refused(s, tid, 'sid-1', f"[Errno 13] Permission denied: '{config.home() / 'config.toml'}'"))
    assert 'which the wall keeps from every agent' in said and not _pending(s, tid)


def test_a_hooked_clis_command_the_wall_refused_raises_the_folders_card(his):
    "The same refusal on the hook road (a CLI's PostToolUseFailure): the one card, nothing else."
    import types
    from taskuary import hooks
    s = MemoryStore(); tid = Factory(s).task(title='Read the plans', kind='general', status='in_progress')
    t = types.SimpleNamespace(store=s, task_id=tid, sid='sid-hook', bg={}, launching=0, acp=False)
    w1, w2 = _walled()
    with w1, w2: hooks._events(t, {'hook_event_name': 'PostToolUseFailure', 'tool_name': 'Bash', 'tool_input': {'command': f'cat {SHARED}/plans.xlsx'},
                                   'error': f'cat: {SHARED}/plans.xlsx: Permission denied'})
    [rv] = _pending(s, tid)
    assert json.loads(rv['DraftText'])['reads'] == [os.path.realpath(SHARED)]


def test_a_coding_session_that_waits_for_the_wall_is_queued_like_every_start_and_starts_at_set_up(his):
    "A start that cannot happen now is queued and retried (rule 4): the coding pane's start goes the same road as a turn's (general.queue_retry)."
    from taskuary import agents, blackboard
    s = MemoryStore(); tid = Factory(s).task(title='Fix the export', kind='coding', status='open')
    s.upsert_agent('coding', 'coding', 'cli', '{}')
    s.start_run(tid, 'coding', 'fix it', 'test')
    from tests.test_developer_mode import real_switch
    ps = real_switch()
    for p in ps: p.start()
    try:
        with mock.patch.object(terminal, 'open_session', side_effect=sandbox.WallError(NOT_UP)), mock.patch.object(blackboard, 'drain_later'), \
             pytest.raises(RuntimeError) as e:
            terminal.start_on_task(s, tid)
        assert str(e.value).startswith("The wall agents run in is not set up on this computer yet - press Set up on Setup's Agent sandbox step")
        q = s.get_dispatch(tid)
        assert q and q['State'] == 'retrying' and not q.get('Turn') and general.waits_on(q) == general.WALL
        # ...never dropped: a failed start's own count does not take it (record_failure), and his Set up tries it at once
        assert blackboard.record_failure(s, tid, e.value, 'coding') == s.get_dispatch(tid)
        for _ in range(len(general.RETRY_WAITS) + 2): general.queue_retry(s, tid, sandbox.WallError('x'), 'x', turn=None, agent='coding')
        assert s.get_dispatch(tid)['State'] == 'retrying'
        with mock.patch.object(blackboard, 'drain_later') as drain: sandboxsetup.ready_again(s)
        assert drain.called and tid not in sandboxsetup.WAITING
    finally:
        for p in ps: p.stop()
        sandboxsetup.WAITING.discard(tid)


def test_a_skill_file_a_running_agent_holds_is_left_unless_it_changed_and_copied_at_the_next_start(his, monkeypatch):
    """WinError 32 (his live log, 2026-12-08): a new copy wrote every file of his skills over its copy, and met the one a running agent had
    open - a wall of warnings each start. An unchanged file is never written again; a changed one an agent holds waits for the next start."""
    import shutil
    c, _, h = his
    sandboxsetup.sync()
    monkeypatch.setattr(sandboxsetup, 'COPY', sandboxsetup.COPY + 1)               # ...a copy made an older way: every part copied again
    real, said = shutil.copy2, []                  # ...copy2, as _tree calls it: on 3.12 Windows it copies without copyfile
    def held(s, d, *a, **k):
        if Path(s).name == 'SKILL.md': raise PermissionError(32, 'The process cannot access the file because it is being used by another process')
        return real(s, d, *a, **k)
    monkeypatch.setattr(shutil, 'copy2', held); monkeypatch.setattr(sandboxsetup.logger, 'warning', said.append)
    assert 'skills' in sandboxsetup.sync() and said == []                          # ...unchanged: never touched, nothing said
    time.sleep(0.01); (c / 'skills' / 'pdf' / 'SKILL.md').write_text('pdf skill, newer')
    assert 'skills' not in sandboxsetup.sync() and len(said) == 1 and '1 file(s)' in said[0]
    assert (h / 'claude' / 'skills' / 'pdf' / 'SKILL.md').read_text() == 'pdf skill' and not list((h / 'claude' / 'skills').rglob('*.taskuary-new'))
    monkeypatch.setattr(shutil, 'copy2', real)                                     # ...the agent let go: the next start copies it
    assert 'skills' in sandboxsetup.sync() and (h / 'claude' / 'skills' / 'pdf' / 'SKILL.md').read_text() == 'pdf skill, newer'


def test_a_second_start_copies_nothing_and_writes_nothing_and_a_changed_setting_is_copied(his, monkeypatch):
    """His live log, 2026-12-09: "his settings copied 2.3s (nothing had changed)" on every start - a stat that opened each of a thousand skill
    files, and ~/.claude.json, which his own CLI writes anew all day, copied again each time though no server of his had changed. A start
    with nothing changed copies nothing and writes nothing in the agent home; a changed setting is copied; his CLI's rewrite of .claude.json
    with the same servers is no copy, a new server of his is."""
    c, _, h = his
    for i in range(30): (c / 'skills' / f's{i}').mkdir(); (c / 'skills' / f's{i}' / 'SKILL.md').write_text(f'skill {i}')
    assert sandboxsetup.sync()
    before, wrote = _snap(h), []
    real = Path.write_text
    monkeypatch.setattr(Path, 'write_text', lambda self, *a, **k: wrote.append(self.name) or real(self, *a, **k))
    assert sandboxsetup.sync() == [] and wrote == [] and _snap(h) == before, 'a second start: no copy, nothing written'
    time.sleep(0.01); (c / 'skills' / 's7' / 'SKILL.md').write_text('skill 7, sharper')
    assert sandboxsetup.sync() == ['skills'] and (h / 'claude' / 'skills' / 's7' / 'SKILL.md').read_text() == 'skill 7, sharper'
    j = json.loads((c / '.claude.json').read_text()); j['numStartups'] = 41                # ...his CLI wrote it anew, its servers as they were
    time.sleep(0.01); (c / '.claude.json').write_text(json.dumps(j)); wrote.clear()
    assert sandboxsetup.sync() == [] and '.claude.json' not in wrote
    assert sandboxsetup.sync() == [] and wrote == ['.synced.json'], 'the stamp is kept: the next start does not look at it again'
    j['mcpServers']['wiki'] = {'command': 'wiki-mcp'}
    time.sleep(0.01); (c / '.claude.json').write_text(json.dumps(j))
    assert sandboxsetup.sync() == ['.claude.json'] and 'wiki' in json.loads((h / 'claude' / '.claude.json').read_text())['mcpServers']


def test_the_copy_is_made_at_launch_ahead_of_the_first_start_and_never_twice_at_a_time(his, monkeypatch):
    """The real loop, 2026-12-09: "Waiting for the agent to start" for 20 s to two minutes on every AI's road - the first start after launch
    made the whole copy of his skills itself, before its process existed. The launch makes it, in the background, where the wall is up; a
    start that comes meanwhile waits for that one copy, and finds nothing left to make."""
    import threading
    c, _, h = his
    for i in range(40): (c / 'skills' / f's{i}').mkdir(); (c / 'skills' / f's{i}' / 'SKILL.md').write_text(f'skill {i}')
    monkeypatch.setattr(sandbox, 'on', lambda: True); monkeypatch.setattr(sandbox, 'why_not', lambda fresh=False: '')
    real, going, go_on, made = sandboxsetup._tree, threading.Event(), threading.Event(), []
    def slow(src, dst):
        made.append(dst); going.set(); go_on.wait(5); return real(src, dst)
    monkeypatch.setattr(sandboxsetup, '_tree', slow)
    monkeypatch.setattr(sandboxsetup, '_start_ahead', lambda: None)       # ...the copy alone: a real start ahead outlived this test on CI
    sandboxsetup.ahead()
    assert going.wait(5)                                                   # ...the launch's copy is being made, off the launch's own path
    got = []
    start = threading.Thread(target=lambda: got.append(sandbox.home_ready())); start.start()     # ...and an agent's start comes meanwhile
    start.join(0.3); assert start.is_alive() and not got                   # ...it waits for that copy
    go_on.set(); start.join(5)
    assert got == [[]] and len(made) == len(set(made))                     # ...and makes none of its own: each part was copied once
    assert all((h / 'claude' / 'skills' / f's{i}' / 'SKILL.md').read_text() == f'skill {i}' for i in range(40))
    assert all((h / d).is_dir() for d in ('claude', 'codex', 'agent-browser', 'gh', 'tmp'))
    for x in threading.enumerate():
        if x.name == 'wall-settings': x.join(5)                            # ...and its thread ends with it, never in the next test's home


def test_before_the_wall_is_set_up_the_launch_copies_nothing(his, monkeypatch):
    "His settings go into the agents' home at Set up (set_up), never at a launch before it."
    import threading
    _, _, h = his
    monkeypatch.setattr(sandbox, 'on', lambda: True); monkeypatch.setattr(sandbox, 'why_not', lambda fresh=False: 'the wall is not set up')
    sandboxsetup.ahead()
    for t in threading.enumerate():
        if t.name == 'wall-settings': t.join(5)
    assert not h.exists()


def test_the_launch_makes_the_first_start_as_the_agents_user_ahead_once_the_wall_is_on(his, monkeypatch):
    """A replayed task, 2026-12-09: a Codex start sat ~10.7 s in the wall's own start, a blank wait - the first start after a launch pays for
    Windows' sign-in service, the user's profile and its desktop. The launch makes one start of nothing, by the agents' own road, after the
    copy and never beside the wall going on his folders; none before Set up, none where the wall is a profile (macOS)."""
    import threading, types, taskuary
    from taskuary import spawn
    seen, lock, made, real = [], threading.Lock(), [], threading.Thread
    monkeypatch.setattr(sandboxsetup.threading, 'Thread', lambda **kw: made.append(real(**kw)) or made[-1])
    def launch(plat, why=''):
        seen.clear()
        monkeypatch.setattr(sandbox, 'platform', lambda: plat); monkeypatch.setattr(sandbox, 'why_not', lambda fresh=False: why)
        sandboxsetup.ahead()
        return made[-1]
    monkeypatch.setattr(sandbox, 'on', lambda: True); monkeypatch.setattr(taskuary, 'sandbox_win', types.SimpleNamespace(_BUILD=lock), raising=False)
    monkeypatch.setitem(sys.modules, 'taskuary.sandbox_win', taskuary.sandbox_win)
    monkeypatch.setattr(sandbox, 'home_ready', lambda: seen.append('copy') or [])
    monkeypatch.setattr(spawn, 'agent', lambda argv, **kw: seen.append(argv[1:]) or types.SimpleNamespace(wait=lambda t: seen.append('waited')))
    monkeypatch.setattr(sandboxsetup.time, 'sleep', lambda s: lock.release())          # ...the wall's walk of his folders ends
    lock.acquire(); launch('win').join(5)
    assert seen == ['copy', ['/c', 'exit'], 'waited'] and not lock.locked(), seen
    launch('win', 'the wall is not set up').join(5); assert seen == []
    launch('mac').join(5); assert seen == ['copy']
    monkeypatch.setattr(spawn, 'agent', lambda argv, **kw: (_ for _ in ()).throw(sandbox.WallError('held')))
    said = []; monkeypatch.setattr(sandboxsetup.logger, 'warning', said.append)
    launch('win').join(5); assert seen == ['copy'] and said == [], 'a start that could not be made ahead is nobody\'s failure'


def test_a_slow_walled_start_says_where_its_time_went_on_a_slow_line_of_the_log(his, monkeypatch):
    """The real loop, 2026-12-09: a first start sat under "Waiting for the agent to start" and the log's slow lines named no cause. A start
    that took long before its process ran says so as the log's slow lines do: the wall looked at, his settings copied, the process started."""
    import sys, types, taskuary
    said, fake = [], types.SimpleNamespace(why_not=lambda: '', popen=lambda argv, pol, task=None, **kw: 'the process')
    monkeypatch.setattr(sandbox, 'platform', lambda: 'mac'); monkeypatch.setitem(sys.modules, 'taskuary.sandbox_mac', fake)
    monkeypatch.setattr(taskuary, 'sandbox_mac', fake, raising=False)
    from loguru import logger
    sink = logger.add(said.append, format='{message}', level='INFO')
    try:
        monkeypatch.setattr(sandbox, 'SLOW', 0.0)
        assert sandbox.popen(['cli'], task=7) == 'the process'             # ...the first start: the copy is its own
        monkeypatch.setattr(sandbox, 'SLOW', 60.0)
        assert sandbox.popen(['cli'], task=7) == 'the process'             # ...a quick one says nothing
    finally: logger.remove(sink)
    lines = [l for l in said if l.startswith('wall:')]
    assert len(lines) == 1 and ' - slow: ' in lines[0] and 'his settings copied' in lines[0] and 'skills' in lines[0], lines
    # ...and where the wall keeps its last start's facts (Windows), the last part is told apart: the wall's check, and the start as its user
    fake.LAST = {'mend_ms': 40, 'mended': ['a place'], 'ms': 9000}
    sink = logger.add(said.append, format='{message}', level='INFO'); monkeypatch.setattr(sandbox, 'SLOW', 0.0)
    try: sandbox.popen(['cli'], task=7)
    finally: logger.remove(sink)
    assert "the wall's check 40 ms, 1 place(s) mended; the start as the agents' user 9000 ms" in said[-1], said[-1]



def test_an_acp_start_the_wall_cannot_take_says_so_before_its_adapter_is_fetched(tmp_path, monkeypatch):
    # ...a walk: the adapter was fetched for a minute, then the wall was found not set up - the owner told why a minute late
    from taskuary import agents
    fetched = []
    monkeypatch.setattr(agents, 'acp_launch', lambda profile: fetched.append(1) or {'env': {}, 'adapter': 'codex-acp'})
    monkeypatch.setattr(agents, 'with_cmd', lambda profile, store=None: {**profile, 'cmd': 'codex'})
    with mock.patch.object(sandbox, 'platform', lambda: 'win'), mock.patch.object(sandbox, 'why_not', return_value=NOT_UP), \
         pytest.raises(sandbox.WallError, match='not set up'):
        agents.run_acp({'cmd': 'codex'}, 'hello', lambda *a: None)
    assert not fetched
    with mock.patch.object(sandbox, 'platform', lambda: ''), pytest.raises(sandbox.NoWall): agents.run_acp({'cmd': 'codex'}, 'hello', lambda *a: None)
    assert not fetched


def test_the_installers_step_says_each_part_on_the_bar_as_it_goes(his, monkeypatch, capsys):
    """The owner, 2026-12-21: "why does it show fully installed with the progress bar then says sandbox. Include that in progress. Need to tell
    and show user what you are doing". The step prints `step` and `progress <done> <of> <folder>` lines the installer puts on its bar."""
    import threading, time
    from taskuary import sandbox_win
    def build(**k):
        sandbox_win._BUILD.acquire(); sandbox.BUILD.update(of=2, left=2, at=r'C:\Users\alex')
        def go():
            time.sleep(0.5); sandbox.BUILD.update(left=1, at=r'C:\Users\alex\.ssh'); time.sleep(0.5)
            sandbox.BUILD.update(left=0, at=''); sandbox_win._BUILD.release()
        threading.Thread(target=go, daemon=True).start(); return True
    with mock.patch.object(sandbox, 'platform', lambda: 'win'), mock.patch.object(sandbox, 'why_not', return_value=''), \
         mock.patch.object(sandbox, 'on', return_value=True), mock.patch.object(sandbox_win, 'build', side_effect=build):
        assert sandboxsetup.main() == 0
    out = capsys.readouterr().out.splitlines()
    assert out[0] == 'step Keeping your private folders private' and out[-1] == 'step Your private folders are private'
    assert r'progress 0 2 C:\Users\alex' in out and r'progress 1 2 C:\Users\alex\.ssh' in out


def test_the_sandbox_step_says_his_folders_open_in_the_background_and_he_can_carry_on(his, monkeypatch):
    """The owner, 2026-12-21: "we have sandbox step in the setup, should we show the status and tell the user we will keep working in the
    background?" - his profile's grant goes behind the wall (nothing waits on it); the step says so, with how far it is, then stops saying it."""
    with mock.patch.object(sandbox, 'platform', lambda: 'win'), mock.patch.object(sandbox, 'why_not', return_value=''), \
         mock.patch.object(sandboxsetup, 'broken', return_value=[]):
        sandbox.BUILD.update(left=0, behind=1, behind_of=2, at='C:\\Users\\alex\\Documents')
        try: c = sandboxsetup.card()
        finally: sandbox.BUILD.update(behind=0, behind_of=0, at='')
        assert c['walled'] and c['line'] == 'agents are walled in - opening your folders to the agents in the background (1 of 2: Documents) - you can carry on'
        assert sandboxsetup.card()['line'] == 'agents are walled in'
