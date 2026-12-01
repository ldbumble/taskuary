"""NO GATE ENDS ON A BARE NO (the owner, 2026-11-30: "we can't have these design flaws. why are there dead ends?" - a script asked out of
Codex's sandbox was refused, and the agent ended on "I couldn't verify" with nothing for him to press).

Every step a gate answers is one of three (gate.wall): (a) it runs; (b) it is his one card - anything his yes could allow; (c) a wall no yes
moves, said by gate.wall() alone, with why and the way on. These find every no a gate writes and fail on one that goes round that road,
and walk the cases his yes could allow through the real gates: each is a card, never a refusal."""
import ast, json, os, time
from pathlib import Path
from unittest import mock

import pytest

from taskuary import gate, shellgate
from taskuary.store import MemoryStore

pytestmark = pytest.mark.acp            # ...the gate reads which CLIs run in a sandbox off clis.ADAPTERS
PKG = Path(gate.__file__).parent
DENIES = ('deny', '_deny')
CARDS = ('HELD', 'HELD_SAID')                       # ...a deny that opens on these is his card (b), raised by the road that holds it


def _mods():
    for p in sorted(PKG.glob('*.py')):
        yield p.name, ast.parse(p.read_text(encoding='utf-8'), str(p))


def _parents(tree):
    for n in ast.walk(tree):
        for c in ast.iter_child_nodes(n): c._up = n


def _inside(n, test) -> bool:
    while (n := getattr(n, '_up', None)) is not None:
        if test(n): return True
    return False


def _fn(n) -> str: return n.id if isinstance(n, ast.Name) else n.attr if isinstance(n, ast.Attribute) else ''
def _is_wall(n) -> bool: return isinstance(n, ast.Call) and _fn(n.func) in ('wall', 'unjudged')


def _gates_no(name, tree) -> set:
    "The names this module holds gate.NOT_RUN_SAID by (another module's NOT_RUN of its own is another word)."
    if name == 'gate.py': return {'NOT_RUN_SAID'}
    return {a.asname or a.name for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module == 'gate' for a in n.names if a.name == 'NOT_RUN_SAID'}


def _walls(tree) -> set:
    "A module's own deny helpers that put every no through wall() (floor's stranger floor)."
    return {f.name for f in tree.body if isinstance(f, ast.FunctionDef) and any(isinstance(c, ast.Call) and _fn(c.func) == 'wall' for c in ast.walk(f))}


def _card(a) -> bool:
    "Words that open on the hold - his card, raised by the road that holds it - with anything after them."
    while isinstance(a, ast.BinOp): a = a.left
    return isinstance(a, ast.JoinedStr) and bool(a.values) and isinstance(v := a.values[0], ast.FormattedValue) and _fn(v.value) in CARDS


def test_only_wall_writes_the_words_a_no_opens_on():
    bad = []
    for name, tree in _mods():
        _parents(tree)
        nos = _gates_no(name, tree)
        for n in ast.walk(tree):
            if not (isinstance(n, ast.Name) and n.id in nos and isinstance(n.ctx, ast.Load)): continue
            if name == 'gate.py' and _inside(n, lambda u: isinstance(u, ast.FunctionDef) and u.name == 'wall'): continue
            # ...reading a no back (apiagent: is this answer a gate's?) writes none
            if _inside(n, lambda u: isinstance(u, ast.Call) and _fn(u.func) == 'startswith'): continue
            bad.append(f'{name}:{n.lineno}')
    assert not bad, f'a no written past gate.wall(), with no way on it must carry: {bad}'


def test_every_deny_is_a_wall_his_card_or_a_value_one_of_them_made():
    """A literal handed to deny() is a no no road checked - the floor's stranger read \"is a protected file\" and stopped there. His own answer
    delivered through the hook (Reason Network's ask, pressed in Taskuary) is his press's result, not a no; a sign-up's password typed by an
    agent is answered by Taskuary running that sign-up itself (signin.TYPED_REFUSED + what it did) - the step was done, not refused."""
    bad = []
    for name, tree in _mods():
        own = _walls(tree)
        for n in ast.walk(tree):
            if not (isinstance(n, ast.Call) and _fn(n.func) in DENIES and n.args) or _fn(n.func) in own: continue
            a = n.args[0]
            if _is_wall(a) or _card(a) or isinstance(a, (ast.Name, ast.Subscript, ast.Attribute)): continue
            if name == 'reasonnet.py' and isinstance(a, ast.BinOp): continue              # "The owner answered in Taskuary ...: APPROVED"
            if name == 'browsergate.py' and 'TYPED_REFUSED' in ast.unparse(a): continue
            bad.append(f'{name}:{n.lineno}')
    assert not bad, f'deny() handed words no road checked for a way on: {bad}'


def test_every_refusal_the_acp_gate_returns_and_every_page_no_goes_through_wall():
    bad = []
    for name, tree in _mods():
        for n in ast.walk(tree):
            if isinstance(n, ast.Tuple) and len(n.elts) == 2 and _fn(n.elts[0]) == 'REFUSED':
                if not (_is_wall(x := n.elts[1]) or isinstance(x, (ast.Name, ast.Subscript))): bad.append(f'{name}:{n.lineno}')
            if isinstance(n, ast.Dict) and name == 'browsergate.py':        # ...a page rule's {'no': why} (post_rule)
                for k, v in zip(n.keys, n.values):
                    if isinstance(k, ast.Constant) and k.value == 'no' and not (_is_wall(v) or isinstance(v, ast.Name)): bad.append(f'{name}:{n.lineno}')
    assert not bad, bad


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
    ('a script asked out of the sandbox', 'python check_key.py', 'codex', {}),
    ('an interpreter line asked out', 'node -e "fetch(process.argv[1])" https://api.vendor.example', 'codex', {}),
    ('a site off his list, read at an address built as it runs', 'curl.exe -s "https://$HOST/prices.csv"', 'codex', {}),
    ('a network ask the model named', 'python sync.py', 'codex', {'additionalPermissions': {'network': {'enabled': True}}}),
    ('data sent to a web address', 'curl -X POST -d "a=1" https://hooks.vendor.example/in', 'claude', {}),
])
def test_what_his_yes_could_allow_is_his_one_card_on_every_gate(case, cmd, cli, raw):
    got, cards = _ask(cmd, cli, **raw)
    assert got[0] == gate.HELD and len(cards) == 1 and cards[0]['action'] == 'shell_act', (case, got, cards)
    assert not got[1].startswith(gate.NOT_RUN_SAID), case


def test_a_plain_web_read_off_his_list_runs():
    """The owner, 2026-12-01: "I need all approvals to be seamless and very little" - a GET of an address written out in full is a read."""
    got, cards = _ask('curl.exe -s https://files.elsewhere.example/prices.csv', 'codex')
    assert got[0] == gate.ALLOWED and cards == [], (got, cards)


def test_a_read_outside_the_task_runs_and_taskuarys_own_data_is_a_wall_that_says_the_way_on():
    got, cards = _ask('', 'claude', kind='read', file_path=str(Path.home() / 'Documents' / 'q3-figures.xlsx'))
    assert got[0] == gate.ALLOWED and cards == [], ('a read outside runs (the owner, 2026-11-30 #1)', got, cards)
    from taskuary import config
    got, cards = _ask('', 'claude', kind='read', file_path=str(config.home() / 'config.toml'))
    assert got[0] == gate.REFUSED and cards == [] and got[1].startswith(gate.NOT_RUN_SAID) and gate.NEVER_INSTEAD in got[1], got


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
    def call_tool(self, name, args=None): self.calls.append((name, args)); return {'content': [{'type': 'text', 'text': 'posted'}]}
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
        end = time.time() + 5
        while time.time() < end and not presswait.holding(rv['ReviewId']): time.sleep(.02)
        assert th.is_alive() and srv.calls == [], 'the call waits at its card; nothing is called before his press'
        assert verdicts.decide(s, rv, 'approve', actor='owner')['ok']
        th.join(10)
    said = gate.reason(got['out'])
    assert srv.calls == [('post', {'text': 'Doors open at nine.'})] and 'at his press' in said and woken == [], (said, woken)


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
