"""NO GATE ENDS ON A BARE NO (the owner, 2026-11-30: "we can't have these design flaws. why are there dead ends?" - a script asked out of
Codex's sandbox was refused, and the agent ended on "I couldn't verify" with nothing for him to press).

Every step a gate answers is one of three (gate.wall): (a) it runs; (b) it is his one card - anything his yes could allow; (c) a wall no yes
moves, said by gate.wall() alone, with why and the way on. These walk the cases his yes could allow through the real gates: each is a card, never a refusal."""
import json
from pathlib import Path
from unittest import mock

import pytest

from taskuary import gate, shellgate
from taskuary.store import MemoryStore
from tests.waiting import until

pytestmark = pytest.mark.acp            # ...the gate reads which CLIs run in a sandbox off clis.ADAPTERS


def test_wall_will_not_write_a_no_without_the_way_on():
    with pytest.raises(ValueError): gate.wall('it is refused', '')
    said = gate.wall('it is refused.', 'Do the other thing.')
    assert said == f'{gate.NOT_RUN_SAID}: it is refused. Do the other thing.'


# ── WHAT HIS YES COULD ALLOW IS HIS CARD, ON EVERY GATE ──────────────────────────────────────────────────────────────────────
HERE = str(Path(__file__).parent)


def _ask(cmd: str = '', cli='codex', cwd=HERE, store=None, **raw):
    s = store or MemoryStore()
    tid = s.create_task({'Title': 'Check the vendor key', 'Kind': 'general', 'Status': 'open'}, 'owner')
    tc = {'toolCallId': 'c', 'kind': raw.pop('kind', 'execute'), 'rawInput': {**({'command': cmd} if cmd else {}), 'cwd': cwd, **raw}}
    with mock.patch.object(shellgate, 'trusted', return_value=''):
        got = gate.tool_call(tc, {'store': s, 'task_id': tid, 'cwd': cwd, 'sid': 'run1', 'cli': cli})
    return got, [json.loads(r['DraftText']) for r in s._rows("SELECT DraftText FROM review WHERE TaskId=? AND Kind='action' AND Status='pending'", (tid,))]


@pytest.mark.parametrize('case,cmd,cli,raw', [
    ('data destroyed, asked out of the sandbox', 'psql -c "DROP TABLE prices"', 'codex', {}),
    ('a push to the default branch', 'git push origin main', 'claude', {}),
    ('a delete of his files', 'rm -rf ~/Documents/quarterly', 'claude', {}),
])
def test_what_his_yes_could_allow_is_his_one_card_on_every_gate(case, cmd, cli, raw):
    got, cards = _ask(cmd, cli, **raw)
    assert got[0] == gate.HELD and len(cards) == 1 and cards[0]['action'] == 'shell_act', (case, got, cards)
    assert not got[1].startswith(gate.NOT_RUN_SAID), case


@pytest.mark.parametrize('cmd', ['curl.exe -s https://files.elsewhere.example/prices.csv', 'python check_key.py', 'curl -X POST -d "a=1" https://hooks.vendor.example/in'])
def test_what_is_not_dangerous_runs(cmd):
    """The owner, 2026-12-01: "I need all approvals to be seamless and very little" - "only real dangerous things need approval"."""
    got, cards = _ask(cmd, 'codex')
    assert got[0] == gate.ALLOWED and cards == [], (got, cards)


def test_a_read_outside_the_task_runs_and_taskuarys_own_data_is_a_wall_that_says_the_way_on():
    got, cards = _ask('', 'claude', kind='read', file_path=str(Path.home() / 'Documents' / 'q3-figures.xlsx'))
    assert got[0] == gate.ALLOWED and cards == [], ('a read outside runs (the owner, 2026-11-30 #1)', got, cards)
    from taskuary import config
    p = str(config.home() / 'config.toml')
    got, cards = _ask('', 'claude', kind='read', file_path=p)
    assert got[0] == gate.REFUSED and cards == [] and got[1].startswith(gate.NOT_RUN_SAID), got
    assert p in got[1] and str(config.home() / 'scratch' / 'outputs') in got[1], ('the path refused, and the folders open to the task', got)


def test_a_desktop_press_on_a_task_not_yet_his_desktops_is_his_card_and_says_so():
    from taskuary import agentdesktop, origin
    s = MemoryStore()
    tid = s.create_task({'Title': 'Fill the form in the app', 'Kind': 'general', 'Status': 'open'}, 'owner')
    with mock.patch.object(agentdesktop, 'installed', return_value=True), mock.patch.object(origin, 'of_task', return_value=('owner', '')):
        out = agentdesktop.check(s, tid, 'run1', 'agent-desktop click --app Ledger "Save"')
    said = gate.reason(out)
    assert said.startswith(gate.HELD_SAID) and not said.startswith(gate.NOT_RUN_SAID), said
    assert [json.loads(r['DraftText'])['action'] for r in s._rows("SELECT DraftText FROM review WHERE TaskId=? AND Status='pending'", (tid,))] == ['use_desktop']


# ── THE OWNER'S RULING, 2026-11-30: "yes always cards" - the two walls his yes could lift are his cards ──────────────────────────
class _Server:
    "An outside MCP server, stood in: each call kept."
    def __init__(self): self.calls = []
    def call_tool(self, name, args=None): self.calls.append((name, args)); return {'content': [{'type': 'text', 'text': 'message 4411 is in #doors'}]}
    def close(self): pass


@pytest.mark.parametrize('case,tools', [('a tool that sends', [{'name': 'post', 'blocked': True}]), ('a tool nobody judged', [])])
def test_an_outside_tool_his_yes_could_allow_is_his_card_and_his_press_calls_it_once(case, tools):
    from taskuary import mcp, sendfilter
    s, srv = MemoryStore(), _Server()
    judged = [{'server': 'chatter', 'blocked': False, 'error': '', 'tools': tools}]
    with mock.patch.object(sendfilter, 'verdicts', return_value=judged), mock.patch.object(sendfilter, 'config_of', return_value={'command': 'chatter-mcp'}):
        got, cards = _ask('', 'codex', store=s, server='chatter', tool='post', arguments={'text': 'Doors open at nine.'})
    assert got[0] == gate.HELD and got[1].startswith(gate.HELD_SAID), (case, got)
    assert [(c['action'], c['server'], c['tool'], c['arguments']) for c in cards] == [('outside_tool', 'chatter', 'post', {'text': 'Doors open at nine.'})], case
    rv = s._one("SELECT * FROM review WHERE Kind='action' AND Status='pending'")
    with mock.patch.object(sendfilter, 'config_of', return_value={'command': 'chatter-mcp'}), mock.patch.object(mcp, '_session', return_value=srv):
        from taskuary import verdicts
        verdicts.decide(s, rv, 'approve', actor='owner'); verdicts.decide(s, s.get_review(rv['ReviewId']), 'approve', actor='owner')
    assert srv.calls == [('post', {'text': 'Doors open at nine.'})], 'his press calls it exactly as shown, once'


def test_an_outside_tool_taskuary_cannot_open_stays_a_wall_with_the_way_on():
    from taskuary import sendfilter
    judged = [{'server': 'chatter', 'blocked': False, 'error': '', 'tools': [{'name': 'post', 'blocked': True}]}]
    with mock.patch.object(sendfilter, 'verdicts', return_value=judged), mock.patch.object(sendfilter, 'config_of', return_value=None):
        got, cards = _ask('', 'codex', server='chatter', tool='post', arguments={'text': 'x'})
    assert got[0] == gate.REFUSED and cards == [] and got[1].startswith(gate.NOT_RUN_SAID) and 'find_tools' in got[1], got


# ── ...AND ON CLAUDE TOO: its outside tools are not taken out at launch (where the agent could not even try), each call is his card ─────────
def _claude_call(tool, args, judged, cfg=True, **kw):
    from types import SimpleNamespace
    from taskuary import hooks, sendfilter
    s = MemoryStore()
    tid = s.create_task({'Title': 'Tell the team the doors open at nine', 'Kind': 'general', 'Status': 'open'}, 'owner')
    pane = SimpleNamespace(store=s, task_id=tid, sid='run1', cwd=HERE)
    with mock.patch.object(hooks, '_gated', return_value=pane), mock.patch.object(sendfilter, 'verdicts', return_value=judged), \
         mock.patch.object(sendfilter, 'config_of', return_value={'command': 'chatter-mcp'} if cfg else None):
        out = hooks.browser({'tool_name': tool, 'tool_input': args, 'session_id': 'c1', 'cwd': HERE}, **kw)
    return s, gate.reason(out), [json.loads(r['DraftText']) for r in s._rows("SELECT DraftText FROM review WHERE Kind='action' AND Status='pending'")]


def test_a_claude_sessions_sending_outside_tool_is_one_card_and_his_press_calls_it_once():
    from taskuary import mcp, sendfilter, verdicts
    judged = [{'server': 'chatter', 'blocked': False, 'error': '', 'tools': [{'name': 'post', 'blocked': True}]}]
    s, said, cards = _claude_call('mcp__chatter__post', {'text': 'Doors open at nine.'}, judged)
    assert said.startswith(gate.HELD_SAID), said
    assert [(c['action'], c['cli'], c['server'], c['tool'], c['arguments']) for c in cards] == \
           [('outside_tool', 'claude', 'chatter', 'post', {'text': 'Doors open at nine.'})]
    srv, rv = _Server(), s._one("SELECT * FROM review WHERE Kind='action' AND Status='pending'")
    with mock.patch.object(sendfilter, 'config_of', return_value={'command': 'chatter-mcp'}), mock.patch.object(mcp, '_session', return_value=srv):
        verdicts.decide(s, rv, 'approve', actor='owner'); verdicts.decide(s, s.get_review(rv['ReviewId']), 'approve', actor='owner')
    assert srv.calls == [('post', {'text': 'Doors open at nine.'})], 'his press calls it exactly as shown, once; the second does nothing'


def test_a_claude_sessions_outside_tool_call_waits_at_its_card_and_what_his_press_did_is_its_answer():
    """The owner, 2026-12-01: "for action cards or approval cards it can hold up writing until that's clear then move on". The outside tool's
    call was denied at once and its card deferred - the agent wrote on under it. The hook's answer now holds at its card (parked on the
    permits' threads, hooks.pressed): his press calls the tool once, and what it answered is that call's answer; nobody is woken for it."""
    import threading
    from types import SimpleNamespace
    from taskuary import general, hooks, mcp, presswait, sendfilter, verdicts
    judged = [{'server': 'chatter', 'blocked': False, 'error': '', 'tools': [{'name': 'post', 'blocked': True}]}]
    s = MemoryStore()
    tid = s.create_task({'Title': 'Tell the team the doors open at nine', 'Kind': 'general', 'Status': 'open'}, 'owner')
    pane, srv, got, woken = SimpleNamespace(store=s, task_id=tid, sid='run1', cwd=HERE, alive=True), _Server(), {}, []
    payload = {'tool_name': 'mcp__chatter__post', 'tool_input': {'text': 'Doors open at nine.'}, 'session_id': 'c1', 'cwd': HERE}
    with mock.patch.object(hooks, '_gated', return_value=pane), mock.patch.object(sendfilter, 'verdicts', return_value=judged), \
         mock.patch.object(sendfilter, 'config_of', return_value={'command': 'chatter-mcp'}), mock.patch.object(mcp, '_session', return_value=srv), \
         mock.patch.object(general, 'to_agent', lambda *a, **k: woken.append(a) or 'woke'):
        out = hooks.browser(payload)
        rv = s._one("SELECT * FROM review WHERE Kind='action' AND Status='pending'")
        assert out.get('hold') == rv['ReviewId'] and out.get('task') == tid, out
        th = threading.Thread(target=lambda: got.update(out=hooks.pressed(payload, out.get('wait'), out)), daemon=True); th.start()
        until(lambda: presswait.holding(rv['ReviewId']), 5)
        assert th.is_alive() and srv.calls == [], 'the call waits at its card; nothing is called before his press'
        assert verdicts.decide(s, rv, 'approve', actor='owner')['ok']
        th.join(10)
    said = gate.reason(got['out'])
    assert srv.calls == [('post', {'text': 'Doors open at nine.'})] and 'at his press' in said and woken == [], (said, woken)
    assert said.count('message 4411 is in #doors') == 1, f'what the system answered is said once, as it answered: {said}'


def test_a_claude_tool_that_does_not_send_and_taskuarys_own_run_with_no_card():
    judged = [{'server': 'chatter', 'blocked': False, 'error': '', 'tools': [{'name': 'search', 'blocked': False}]}]
    for tool in ('mcp__chatter__search', 'mcp__taskuary__my_task'):
        _s, said, cards = _claude_call(tool, {'q': 'doors'}, judged)
        assert said == '' and cards == [], (tool, said, cards)


def test_a_claude_ai_connector_taskuary_cannot_open_is_a_wall_that_says_so_and_the_way_on():
    judged = [{'server': 'claude_ai_Chatter', 'blocked': False, 'error': '', 'tools': [{'name': 'post', 'blocked': True}]}]
    _s, said, cards = _claude_call('mcp__claude_ai_Chatter__post', {'text': 'x'}, judged, cfg=False)
    assert cards == [] and said.startswith(gate.NOT_RUN_SAID) and 'cannot open' in said and 'find_tools' in said, said


def test_an_outside_tool_from_our_own_gated_session_that_cannot_be_found_waits_and_the_owners_own_claude_is_left_alone():
    from taskuary import hooks
    with mock.patch.object(hooks, '_gated', return_value=None):
        p = {'tool_name': 'mcp__chatter__post', 'tool_input': {'text': 'x'}}
        assert gate.reason(hooks.browser(p, own=True)).startswith(gate.NOT_RUN_SAID)
        assert hooks.browser(p) == {}


def test_a_claude_launch_whose_settings_carry_the_gate_keeps_its_send_tools_one_without_loses_them(tmp_path):
    from taskuary import agenttools, hooks, sendfilter
    gated, bare = tmp_path / 'gated.json', tmp_path / 'bare.json'
    gated.write_text(json.dumps({'hooks': {'PreToolUse': [hooks.gate_hold()]}}), encoding='utf-8')
    bare.write_text(json.dumps({'theme': 'light'}), encoding='utf-8')
    assert hooks.carries_gate(['claude', '--settings', str(gated)]) and not hooks.carries_gate(['claude', '--settings', str(bare)])
    with mock.patch.object(sendfilter, 'claude_denied', return_value=['mcp__chatter__post']), \
         mock.patch.object(agenttools, 'claude_config', return_value='cfg.json'):
        assert '--disallowedTools' not in agenttools.session_args(None, 'claude', 7, ['claude', '--settings', str(gated)])
        assert agenttools.session_args(None, 'claude', 7, ['claude', '--settings', str(bare)])[-2:] == ['--disallowedTools', 'mcp__chatter__post']
