"""xAI's Grok Build as a CLI agent. Its calls below are the shapes grok 1.0.46 sent over ACP, run against a stand-in model (2026-12-31).

Nothing here starts grok: what it sends is fed to Taskuary's own reader, and the gate answers.
"""
import os
from unittest import mock

import pytest

from taskuary import acp, agents, cliinstall, climodels, clis, clisetup, conversation, floor, gate, terminal


def call(tool, kind='other', title='', **raw):
    return {'toolCallId': 'c1', 'kind': kind, 'title': title, 'rawInput': raw, '_meta': {'x.ai/tool': {'version': 1, 'name': tool, 'kind': kind}}}


def asked(tc):
    "The toolCall the permission rule is handed for a request grok sends."
    c, seen = object.__new__(acp.ACPClient), []
    c.permit = lambda p: seen.append(p['toolCall']) or acp.pick(p['options'], True)
    c.carry, c._send = [], lambda m: seen.append(m)
    c._asked({'id': 1, 'method': 'session/request_permission', 'params': {'toolCall': tc, 'options': [{'optionId': 'once', 'kind': 'allow_once'}]}})
    assert seen[-1]['result']['outcome']['optionId'] == 'once'
    return seen[0]


def test_it_is_started_over_acp_so_that_it_asks():
    with mock.patch.object(agents, '_resolve_cmd', return_value=['grok']):
        l = agents.acp_launch({**clis.row('grok'), 'model': 'grok-4.5@low'})
    assert l['cmd'] == ['grok', 'agent', '--no-leader', 'stdio'] and l['meta'] == {'yoloMode': False}
    assert l['gears']                                                      # ...its model is the session's option
    assert not any('approve' in str(a) for a in [*l['cmd'], *clis.preset_args('grok')])


def test_our_own_tool_called_through_its_use_tool_is_ours():
    tc = asked(call('use_tool', title='taskuary__my_task', variant='UseTool', tool_name='taskuary__my_task', tool_input={'a': 1}))
    t = gate.tool_of(tc)
    assert (t['server'], t['tool']) == ('taskuary', 'my_task') and gate.tool_call(tc, {'cli': 'grok'})[0] == gate.ALLOWED
    other = asked(call('use_tool', title='notes__post', variant='UseTool', tool_name='notes__post', tool_input={'text': 'hi'}))
    assert gate.tool_call(other, {'cli': 'grok'})[0] == gate.REFUSED       # ...an outside server's, with no task to put a card on


def test_the_chat_names_a_tool_by_itself():
    "The call as its update says it: the row is my_task's with its arguments, never `use_tool`."
    got, c = [], object.__new__(acp.ACPClient)
    c.helpers, c.on_update = None, got.append
    c._notified({'method': 'session/update', 'params': {'sessionId': 's', 'update': {'sessionUpdate': 'tool_call', **call('use_tool', title='use_tool',
                 tool_name='taskuary__my_task', tool_input={'a': 1})}}})
    assert conversation._served(got[0]) == ('mcp__taskuary__my_task', {'a': 1})


def test_its_command_is_judged_in_the_shell_it_runs():
    t = gate.tool_of(asked(call('run_terminal_command', 'execute', 'Execute `git push`', variant='Bash', command='git push', is_background=False)))
    assert (t['command'], t['shell']) == ('git push', 'PowerShell' if os.name == 'nt' else 'Bash')
    assert gate.tool_of(asked(call('monitor', title='Start monitor: d', variant='Monitor', command='git push')))['command'] == 'git push'


@pytest.mark.parametrize('tool,kind,raw', [('read_file', 'read', {'target_file': 'a/notes.txt'}), ('list_dir', 'other', {'target_directory': 'a/notes.txt'}),
                                           ('write', 'edit', {'file_path': 'a/notes.txt', 'content': 'x'})])
def test_every_file_step_is_judged_on_the_path_it_names(tmp_path, tool, kind, raw):
    "A listing came as kind `other` with its folder under a name no gate read - allowed unread."
    tc = asked(call(tool, kind, 'x', **raw)); cwd = str(tmp_path)
    assert [os.path.normpath(str(p)) for p in gate._paths(tc, cwd)] == [os.path.normpath(str(tmp_path / 'a' / 'notes.txt'))]
    assert gate._writes(tc) is (tool == 'write')


def test_another_clis_update_is_left_as_it_came():
    for u in ({'sessionUpdate': 'agent_message_chunk', 'content': {'type': 'text', 'text': 'hi'}},
              {'toolCallId': 'x', 'kind': 'execute', 'rawInput': {'server': 'taskuary', 'tool': 'show', 'arguments': {}}},
              {'toolCallId': 'x', 'rawInput': {'command': 'ls'}, '_meta': {'claudeCode': {'toolName': 'Bash'}}}):
        assert acp.plain_call(u) is u


def test_signed_out_is_said_as_a_sign_in_and_signing_in_shows_a_code():
    for said in ('Authentication required - no auth method id provided', 'Error: Not signed in. To authenticate without a browser, run:'):
        assert agents._SIGNED_OUT.search(said)
    assert clisetup.LOGIN['grok'] == ['login', '--device-auth'] and 'grok' in clisetup.SETUP
    assert floor.signin('~/.grok/auth.json') and not floor.signin('~/.grok/bin/grok.exe')


@pytest.mark.parametrize('system,url', [('Windows', 'install.ps1'), ('Darwin', 'install.sh'), ('Linux', 'install.sh')])
def test_it_installs_by_its_own_script_and_is_found_where_that_puts_it(tmp_path, system, url):
    roads = cliinstall.plan('grok', has_npm=False, system=system)
    assert len(roads) == 1 and f'https://x.ai/cli/{url}' in roads[0]['cmd'][-1]
    exe = tmp_path / '.grok' / 'bin' / 'grok.exe'; exe.parent.mkdir(parents=True); exe.write_bytes(b'')
    with mock.patch.object(cliinstall, 'WINDOWS', True), mock.patch.object(clis, 'which', return_value=''), mock.patch('pathlib.Path.home', return_value=tmp_path):
        assert cliinstall.find('grok') == str(exe)


def test_its_models_and_its_own_terminal():
    assert climodels.catalog('grok')['choices'] == ['grok-4.6', 'grok-4.5'] and climodels.effort_args('grok', 'low') == ['--reasoning-effort', 'low']
    p = clis.row('grok'); sid = '5f0c3c1e-0000-4000-8000-000000000001'
    assert terminal.interactive_args(p['args']) == [] and terminal.seed_argv(p, 'Fix it') == ['Fix it']
    assert agents.resume_argv(p, sid) == ['--resume', sid] and agents.assign_argv(p, sid) == ['--session-id', sid]


def test_its_own_ai_is_never_held_by_the_guard_on_what_agents_send():
    # the owner, 2027-01-01, the guard on: Grok started, every prompt it sent its own AI was stopped, and the chat stood with nothing said
    from taskuary import outgoing
    assert outgoing._within('cli-chat-proxy.grok.com', outgoing.AI) and outgoing._within('api.x.ai', outgoing.AI)
    assert not outgoing._within('grok.com.files.example', outgoing.AI)


def test_a_card_says_which_account_it_is_signed_in_to(tmp_path):
    """The owner, 2027-01-01: "waht account it's connect to etc???" - read from the sign-in file, as the agents' user where it is shut to him; the address alone is kept."""
    import base64, json
    from taskuary import spawn
    from taskuary.store import MemoryStore
    token = 'eyJhbGciOiJub25lIn0.' + base64.urlsafe_b64encode(json.dumps({'email': 'alex@northwind.example'}).encode()).decode().rstrip('=') + '.sig'
    (tmp_path / 'auth.json').write_text(json.dumps({'tokens': {'id_token': token}}))
    s, shut = MemoryStore(), mock.Mock(side_effect=PermissionError)
    class Cat:
        def communicate(self, timeout=None): return json.dumps({'user': 'erin@northwind.example', 'key': 'sk-made-up'}).encode(), None
    with mock.patch.object(clisetup, 'agent_env', lambda: {'CODEX_HOME': str(tmp_path), 'GROK_HOME': str(tmp_path)}):
        assert clisetup.keep_account(s, 'codex') == 'alex@northwind.example'
        with mock.patch.object(clisetup.Path, 'read_text', shut), mock.patch.object(spawn, 'agent', lambda *a, **k: Cat()):
            assert clisetup.keep_account(s, 'grok') == 'erin@northwind.example'
    assert clisetup.accounts(s) == {'codex': 'alex@northwind.example', 'grok': 'erin@northwind.example'} and 'sk-made-up' not in s.get_setting(clisetup.ACCOUNTS)


def test_every_card_starts_its_tool_as_its_current_version_takes_it():
    """The owner, 2027-01-01: "check all cli tools work. if we have card it has to work". Copilot's -p wants its prompt as a value now (a bare one stops
    the run), Cursor refuses a new folder headless without --trust, and each tool's own AI is let through the guard on what agents send."""
    from taskuary import outgoing
    by = {k['name']: k for k in clis.KNOWN}
    assert '-p' not in by['copilot']['args'] and '--trust' in by['cursor']['args']
    for h in ('api.anthropic.com', 'chatgpt.com', 'api2.cursor.sh', 'api.githubcopilot.com', 'server.codeium.com', 'api.meta.ai', 'api.kimi.com', 'dashscope.aliyuncs.com', 'opencode.ai'):
        assert outgoing._within(h, outgoing.AI), h
    assert not outgoing._within('files.aliyuncs.com', outgoing.AI), 'a cloud\'s file store is nobody\'s AI'


def test_a_sign_in_only_through_taskuary_shows_its_own_models(tmp_path):
    "Claude's and Codex's lists were read from his terminal's home alone: signed in only for the agents, he was shown the built-in list."
    import json
    from taskuary import sandbox
    (tmp_path / 'codex').mkdir(); (tmp_path / 'codex' / 'models_cache.json').write_text(json.dumps({'models': [{'slug': 'gpt-new', 'display_name': 'GPT New'}]}))
    with mock.patch.object(sandbox, 'own_home', lambda c: True), mock.patch.object(sandbox, 'agent_home', lambda: tmp_path), mock.patch.dict(os.environ, {'CODEX_HOME': str(tmp_path / 'his')}):
        assert [m['id'] for m in climodels.codex_models()] == ['gpt-new']
