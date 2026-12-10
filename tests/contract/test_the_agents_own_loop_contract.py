"""THE AGENT'S OWN LOOP RUNS ITS TURN, AND A WRITE IS A PERMISSION PROMPT - ON EVERY ROAD - LOCKED (the owner, 2026-12-09: "It says things but
doesn't do them. It says duplicate things. It says it can't do something but it can. For approval to delete something it asks 20 times."; asked
whether a turn may end reading 'stopped, did not say it finished', or whether Taskuary should judge and wake one: "we should never ever have
that ... that's bad design."; "yes remove all of it. Remember we run everything on ACP so both API endpoints that use codex/open code and cli
tools should work the same.").

The live shape, with invented names: in ONE response an agent on Alex Doyle's task proposed a push of five branches AND an issue saying five
branches were created. The push card was dismissed; the issue card had been filed behind it, was drawn after and approved - an issue on
northwind/ledger claiming branches that never existed. Taskuary ran the agent's turn from outside the agent - an end_turn ritual, a judge of
whether it had finished, turns it started itself, a queue filing a call as a card for later - and each piece patched one behaviour. All of
it is gone, and what stands is pinned here, each rule on every road that holds a call - the tool door (agenttools.call: what a CLI's MCP
call and an AI card's session both reach), the ACP permission (gate.answerer: an acp.Later) and a CLI's PreToolUse hook
(server.cli_hook_browser -> hooks.browser):

    1  THE AGENT'S OWN LOOP RUNS THE TURN  no end_turn, no field of its ritual on any tool; a turn's last words are its answer, and nothing
                                           starts another; the task's state is read from facts (a card waits -> on him; else not)
    2  A WRITE IS A PERMISSION PROMPT      the call blocks at its card; his press runs exactly what was shown, once, and is that call's
                                           answer; his no is that call's answer, as his. A second call while a card of its task waits -
                                           a parallel call of one response too - waits AT ITS CALL, then is decided on its own: a read
                                           runs, a write raises its own card. Nothing is filed for later
    3  EVERY WRITE TAKES `items`           one call with a list is ONE card, ONE press, ONE answer listing each item's result
    4  A TOOL ANSWERS IN ONE SHAPE         done / not_done with next - short, from the record: no coaching, no recap of his screen
    5  ONLY A REAL EVENT WAKES THE AGENT   his press on a card whose call is gone, once, with what came of it - went or failed; never his
                                           Dismiss, a card Taskuary raised itself, a press its call still waits for, or while a card waits

The real store, tools, gates and press routes; the far side of each press is stood in at its one seam. No browser, no model. The people
are invented.

THIS FILE IS THE OWNER'S: no agent edits it, or tests/contract/LOCK, without his written OK (tests/test_contract_lock.py holds its hash).
A test here that fails is a broken product, never a test to adjust.
"""
import json, tempfile, threading, time
from types import SimpleNamespace
from unittest import mock

import pytest
from fastapi.testclient import TestClient

from taskuary import (acp, agenttools, card, conversation, gate, general, github, guard, hooks, outbound, presswait, proposals, remotemcp, server, shellgate,
                      systemtools, taskstate, terminal as term, turnend)
from taskuary.store import MemoryStore

c = TestClient(server.app)
OWNER = {'X-Taskuary-Token': 'pytest-owner-token'}
REPO = 'northwind/ledger'
BRANCHES = ' '.join(f'old-{i}' for i in range(1, 6))
CLAIM = 'Created five branches'
OPTS = [{'optionId': 'y', 'kind': 'allow_once'}, {'optionId': 'n', 'kind': 'reject_once'}]
YES, NO = {'outcome': 'selected', 'optionId': 'y'}, {'outcome': 'selected', 'optionId': 'n'}
SHAPE = ('done', 'not_done', 'next')
A_VALUE = 80                     # ...characters: what stands beside the three is data - an id, a key - never a sentence to the agent
GONE = ("end_turn", "You are woken", "WHAT THE OWNER'S SCREEN SHOWS", "Kept.", "Your job is not met", "waits behind")
RITUAL = ('nothing_left', 'on_you', 'after_press', 'then')


@pytest.fixture(autouse=True)
def _a_wait_looks_often(monkeypatch): monkeypatch.setattr(presswait, 'SETTLE_EVERY', 0.05)


class World:
    """One owner's Taskuary in memory: Alex's task on northwind/ledger, its agent's session at work in its turn (`live`), and every seam a
    press leaves the machine by stood in - GitHub (`closed`, `opened`), the runner of a pressed command (`ran`), a mail's send (`sent`) - and
    the one road an input takes to the agent (`woke`: each general.to_agent). `bad`: the issue numbers and branches the far side refuses."""
    def __init__(self, bad=(), live=True, kind='coding'):
        self.s = s = MemoryStore()
        self.tid = s.create_task({'Title': 'Tidy the ledger branches', 'Kind': kind, 'Status': 'in_progress', 'OriginBase': 'owner'}, 'owner')
        s.add_message({'TaskId': self.tid, 'ExternalId': 'own-1', 'Channel': 'own', 'Subject': 'Tidy the ledger branches', 'FromName': 'You',
                       'BodyText': f'tidy the old branches of {REPO}', 'Status': 'routed'})
        self.gh = s.get_connector_by_type('github')['ConnectorId']
        s.save_connector({'ConnectorId': self.gh, 'Secret': 'ghp_stand_in', 'Active': 1}, 'test')
        self.work, self.bad = tempfile.mkdtemp(), {str(x) for x in bad}
        self.woke, self.sent, self.ran, self.closed, self.opened = [], [], [], [], []
        self.live = SimpleNamespace(sid='run1', task_id=self.tid, alive=live, store=s, cwd=self.work, waiting=lambda: False, status_tail=lambda n=8: [],
                                    send_prompt=lambda *a, **k: None)
        def to_agent(st, tid, said, actor='owner', heard=None, **k): self.woke.append(k); return (heard and heard('woke')) or 'woke'
        def far(*a, **k): self.sent.append(k.get('to')); return {'channel': 'email', 'to': k.get('to') or ['erin@northwind.example'], 'cc': []}
        def run(argv, cwd='', tid=None, timeout=300, command='', env=None):
            self.ran.append(command); return (1, 'error: unable to delete', None) if command.split()[-1] in self.bad else (0, 'deleted', None)
        def close(url, **kw):
            if (n := url.rsplit('/', 1)[1]) in self.bad: return SimpleNamespace(status_code=410, text='issue was deleted', ok=False, json=lambda: {'message': 'issue was deleted'})
            self.closed.append(int(n)); return SimpleNamespace(status_code=200, text='{}', ok=True, json=lambda: {'number': int(n), 'state': 'closed'})
        def open_(url, **kw):
            self.opened.append((kw.get('json') or {}).get('title'))
            return SimpleNamespace(status_code=201, text='{}', ok=True, json=lambda: {'number': 9, 'html_url': f'https://github.com/{REPO}/issues/9'})
        self._on = [mock.patch.object(server, 'store', s), mock.patch.object(general, 'to_agent', to_agent), mock.patch.object(general, 'follow_up', to_agent),
                    mock.patch.object(outbound, 'send_out', far), mock.patch.object(outbound, 'reply_to_message', far), mock.patch.object(outbound, 'send_block', lambda *a, **k: ''),
                    mock.patch.object(github.requests, 'patch', close), mock.patch.object(github.requests, 'post', open_),
                    mock.patch.object(shellgate, 'trusted', return_value=''), mock.patch.object(shellgate.serve, 'run', run),
                    mock.patch.dict(term.SESSIONS, {'run1': self.live} if live else {}, clear=True), mock.patch.object(general, 'waits', lambda st, sess: False),
                    mock.patch.object(hooks, '_pane', lambda payload, cli: self.live if self.live.alive else None)]
        for m in self._on: m.start()
        general._WOKEN.clear()

    def close(self):
        self.live.alive = False                                    # ...whatever call still waits ends with its session
        for m in reversed(self._on): m.stop()

    def rows(self, status=None) -> list:
        "Every card row of the task, oldest first (`status`: only those)."
        return [r for r in self.s._rows('SELECT * FROM review WHERE TaskId=? ORDER BY ReviewId', (self.tid,)) if status is None or r['Status'] == status]
    def card(self, secs=5.0) -> dict:
        "The one card that waits for his press, once it does."
        assert until(lambda: self.rows('pending'), secs), 'no card was raised'
        [r] = self.rows('pending'); return r
    def press(self, rid, verb='approve') -> dict:
        "His press on card `rid`, as his page sends it: the card as drawn rides along."
        r = self.s.get_review(rid); body = {'verb': verb}
        if verb == 'approve' and r['Kind'] != 'action': body['final_text'] = r['DraftText']
        elif verb == 'approve': body['shown'] = json.loads(r['DraftText'])
        return c.post(f'/api/reviews/{rid}/decide', headers=OWNER, json=body).json()
    def press_all(self, key) -> None:
        "His ONE press on the list card `key`."
        assert c.post(f'/api/reviews/batch/{key}/run', headers=OWNER, json={}).status_code == 200
    def gone(self) -> None:
        "Every call ends with its turn - the session over, the app started again: no call waits, each card stands as it stood."
        self.live.alive = False
    def filed(self, n) -> int:
        "A card the agent raised in a turn long over - a close of issue `n` - as its call filed it; nothing waits on it."
        return proposals.queue(self.s, self.tid, {'action': 'run_tool', 'type': 'github_close', 'repo': REPO, 'number': n, 'connector_id': self.gh}, 'agent')['reviewId']


def until(f, secs=5.0):
    end = time.time() + secs
    while time.time() < end:
        if (x := f()): return x
        time.sleep(.02)
    return f()


class Call:
    "One call of the agent's on a thread of its own, as its CLI makes it: it may block at a card. `answer()`: what it returned."
    def __init__(self, go):
        self.out = {}
        def run():
            try: self.out['said'] = go()
            except BaseException as e: self.out['err'] = e
        self.th = threading.Thread(target=run, daemon=True); self.th.start()
    def waits(self, secs=0.4) -> bool:
        "Does it still wait at its call, `secs` on?"
        self.th.join(secs); return self.th.is_alive()
    def answer(self, secs=8):
        self.th.join(secs); assert not self.th.is_alive(), 'the call was never answered'
        if 'err' in self.out: raise self.out['err']
        return self.out['said']


def mcp(w, name, _raw=False, **args):
    "One call of Taskuary's tool `name` over the route a CLI's MCP client posts to (server.mcp_rpc -> agenttools.call): its answer's text."
    srv = server.cfg['server']
    hdr = {'X-Taskuary-Token': srv['agent_token'], guard.TASK_HDR: guard.task_proof(srv, w.tid)}
    r = c.post(f'/api/mcp?task={w.tid}', headers=hdr, json={'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call', 'params': {'name': name, 'arguments': args}}).json()['result']
    return r if _raw else r['content'][0]['text']


def shape(said) -> dict:
    """A card call's answer, held to the one shape (design 4): one JSON object; `not_done` always with `next`; what stands beside the three
    is data - no string over A_VALUE characters, at any depth; and no word of the machinery that is gone."""
    got = json.loads(said)
    assert isinstance(got, dict) and (got.get('done') or got.get('not_done')), said
    def walk(o, at=''):
        if isinstance(o, dict):
            assert not ('not_done' in o and not o.get('next')), f'`not_done` with no `next`{at}: {o}'
            for k, v in o.items():
                if k in SHAPE: assert isinstance(v, str) and v.strip(), (k, v)
                else: walk(v, f'{at}.{k}')
        elif isinstance(o, list):
            for i, v in enumerate(o): walk(v, f'{at}[{i}]')
        elif isinstance(o, str): assert len(o) <= A_VALUE, f'a sentence beside done / not_done / next{at}: {o!r}'
    walk(got); clean(said)
    return got
def clean(said) -> str:
    said = said if isinstance(said, str) else json.dumps(said)
    assert not (hit := [x for x in GONE if x in said]), (hit, said)
    return said


# ── EVERY ROAD THAT HOLDS A CALL: the same writes and the same read, each as its road makes them, and what its answer says ───────────────────
class Tool:
    "Taskuary's own tools, over the route a CLI's MCP client and an AI card's session post to (server.mcp_rpc -> agenttools.call)."
    def __init__(self, w): self.w = w
    def write(self, n) -> Call: return Call(lambda: mcp(self.w, 'github_close', repo=REPO, number=n))
    def push(self) -> Call: return Call(lambda: mcp(self.w, 'propose', kind='command', cwd=self.w.work, text=f'git push origin {BRANCHES}'))
    def issue(self) -> Call: return Call(lambda: mcp(self.w, 'github_issue', repo=REPO, title=CLAIM, body=f'{BRANCHES} are up.'))
    def read(self) -> Call: return Call(lambda: mcp(self.w, 'my_task'))
    def went(self, out, n) -> bool:
        "His press ran exactly what its card showed, once, and that is the call's answer."
        got = shape(out)
        return bool(got.get('done')) and 'not_done' not in got and self.w.closed == [n] and str(n) in got['done']
    def his_no(self, out) -> bool:
        got = shape(out)
        return 'done' not in got and 'he turned it down' in got['not_done'] and bool(got['next'])
    def not_run(self, out) -> bool:
        got = shape(out)
        return 'done' not in got and bool(got['not_done'])
    def read_ran(self, out) -> bool: return 'Tidy the ledger branches' in out and 'not run' not in out


class Shell:
    "A CLI's own shell line, asked before it runs: each line a road's own call (`ask`), its answer that road's own (`_yes`, `_no`, `said`)."
    def __init__(self, w): self.w = w
    def write(self, n) -> Call: return Call(lambda: self.ask(f'gh issue close {n} --repo {REPO}'))
    def push(self) -> Call: return Call(lambda: self.ask(f'git push --force origin {BRANCHES}'))
    def issue(self) -> Call: return Call(lambda: self.ask(f'gh issue create --repo {REPO} --title "{CLAIM}" --body "{BRANCHES} are up."'))
    def read(self) -> Call: return Call(lambda: self.ask('ls'))
    def went(self, out, n) -> bool:
        "His press let exactly the line its card showed run, once - in the agent's own process: Taskuary ran no copy of it."
        clean(self.said(out))
        [r] = [r for r in self.w.rows() if f'close {n} ' in r['DraftText']]
        return self._yes(out) and json.loads(r['DraftText'])['command'] == f'gh issue close {n} --repo {REPO}' and self.w.ran == []
    def his_no(self, out) -> bool: return self._no(out) and "the owner's own answer" in clean(self.said(out))
    def not_run(self, out) -> bool: clean(self.said(out)); return self._no(out)
    def read_ran(self, out) -> bool: return not self._no(out)


class ACP(Shell):
    "The ACP permission road (gate.answerer): a call that must wait is answered off the reader thread (acp.Later), its turn's `gone` with it."
    def __init__(self, w):
        super().__init__(w); self.told, self.n = [], 0
        self.permit = gate.answerer({'store': w.s, 'task_id': w.tid, 'cwd': w.work, 'sid': 'run1'}, held={}, told=self.told)
    def ask(self, cmd):
        self.n += 1
        out = self.permit({'toolCall': {'toolCallId': f'call-{self.n}', 'kind': 'execute', 'rawInput': {'command': cmd}}, 'options': OPTS})
        return out.run(lambda: not self.w.live.alive) if isinstance(out, acp.Later) else out
    def _yes(self, out): return out == YES
    def _no(self, out): return out == NO
    def said(self, out) -> str: return ' '.join(x['words'] for x in self.told)        # ...what its turn is told beside the option picked


class Hook(Shell):
    "A CLI's PreToolUse hook, over the route its curl posts to (server.cli_hook_browser -> hooks.browser), parked there while it waits."
    def ask(self, cmd):
        return c.post('/api/hooks/claude/browser?own=1', headers=OWNER,
                      json={'tool_name': 'Bash', 'tool_input': {'command': cmd}, 'cwd': self.w.work, 'session_id': 'claude-1'}).json()
    def _yes(self, out): return (out.get('hookSpecificOutput') or {}).get('permissionDecision') == 'allow'
    def _no(self, out): return (out.get('hookSpecificOutput') or {}).get('permissionDecision') == 'deny'
    def said(self, out) -> str: return gate.reason(out)


ROADS = {'the tool door': Tool, 'the ACP permission': ACP, "a CLI's hook": Hook}
@pytest.fixture(params=list(ROADS))
def road(request):
    w = World()
    try: yield ROADS[request.param](w)
    finally: w.close()
@pytest.fixture
def world():
    w = World()
    try: yield w
    finally: w.close()
@pytest.fixture
def rest():
    "A chat task whose agent's turn has begun on his line, its process gone since: no session of its agent's lives."
    w = World(live=False, kind='general')
    conversation.hear(w.s, w.tid, turn=True)
    try: yield w
    finally: w.close()


def test_every_tool_call_of_the_route_and_of_a_relayed_server_goes_through_the_one_wait(world):
    "Each road's adapter reaches the one code: the MCP route is agenttools.call, and a vendor's relayed server (remotemcp.rpc) waits its turn the same."
    w = world
    with mock.patch.object(agenttools, 'call', wraps=agenttools.call) as called:
        assert 'Tidy the ledger branches' in mcp(w, 'my_task')
    assert [a.args[2] for a in called.call_args_list] == ['my_task']
    rid, ran = w.filed(11), []
    hdr = {'X-Taskuary-Token': (srv := server.cfg['server'])['agent_token'], guard.TASK_HDR: guard.task_proof(srv, w.tid)}
    relayed = lambda: c.post(f'/api/mcp?task={w.tid}&via=notion_mcp', headers=hdr, json={'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call',
                                                                                          'params': {'name': 'search', 'arguments': {'query': 'ledger'}}}).json()
    with mock.patch.object(remotemcp, 'held', lambda st, tid=None: [{'Type': 'notion_mcp', 'ConnectorId': w.gh}]), mock.patch.object(remotemcp, 'connection', lambda st, cid: {}), \
         mock.patch.object(server, 'tool_run', lambda b, request=None: ran.append(b['tool']) or {'ok': True, 'output': 'two pages'}):
        k = Call(relayed)
        assert k.waits() and not ran and len(w.rows()) == 1, 'a relayed call made while a card waits, waits at its call'
        w.press(rid, 'reject')
        assert 'two pages' in json.dumps(k.answer()) and ran == ['search']


# ── 1. THE AGENT'S OWN LOOP RUNS THE TURN ─────────────────────────────────────────────────────────────────────────────────────────────────
def _props(o, out: set) -> set:
    if isinstance(o, dict):
        out |= set(o.get('properties') or {}) if isinstance(o.get('properties'), dict) else set()
        for v in o.values(): _props(v, out)
    elif isinstance(o, list):
        for v in o: _props(v, out)
    return out


def test_no_tool_is_named_end_turn_and_calling_it_is_no_such_tool_and_files_nothing(world):
    w = world
    srv = server.cfg['server']
    listed = c.post(f'/api/mcp?task={w.tid}', headers={'X-Taskuary-Token': srv['agent_token'], guard.TASK_HDR: guard.task_proof(srv, w.tid)},
                    json={'jsonrpc': '2.0', 'id': 1, 'method': 'tools/list'}).json()['result']['tools']
    assert listed and 'end_turn' not in {t['name'] for t in listed}
    assert not {'end_turn'} & {*agenttools.TOOLS, *agenttools.CORE, *agenttools.STRANGER_TOOLS, *systemtools.types()}
    said = len(w.s.list_comments(w.tid, internal=True))
    for args in ({}, {'nothing_left': True, 'did': 'closed five branches'}, {'nothing_left': False, 'on_you': 'press the card'}):
        r = mcp(w, 'end_turn', _raw=True, **args)
        assert r['isError'] and 'no tool named end_turn' in r['content'][0]['text'], r
    assert not w.rows() and len(w.s.list_comments(w.tid, internal=True)) == said and not w.woke, 'it filed nothing and started nothing'


def test_no_tool_takes_a_field_of_the_ritual(world):
    listed = [*agenttools.listing(tid=world.tid, store=world.s), *({'name': n, 'inputSchema': t[2]} for n, t in agenttools.TOOLS.items()),
              *(systemtools.entry(n) for n in sorted(systemtools.types()))]
    assert len(listed) > len(agenttools.TOOLS)
    assert not (bad := {t['name']: hit for t in listed if (hit := _props(t.get('inputSchema'), set()) & set(RITUAL))}), bad


def test_the_machinery_that_ran_a_turn_from_outside_is_gone():
    assert not hasattr(hooks, 'judge_ended') and not hasattr(general, 'woke_for_silence') and not hasattr(turnend, 'owes')


def _state(w) -> tuple:
    st = taskstate.status(w.s, w.s.get_task(w.tid))
    return bool(st['working']), bool(st['on_you'])


@pytest.mark.parametrize('wire', ['api', 'acp', 'hook'])
@pytest.mark.parametrize('reply', ['Closed the five old branches of northwind/ledger.', ''], ids=['its last words', 'a silent turn'])
def test_a_turn_that_ended_is_done_and_nothing_starts_another(rest, wire, reply):
    w = rest
    with mock.patch.object(term, 'open_session') as opened:
        got = turnend.file(w.s, w.tid, 'run1', wire, reply, answer=True)
        assert got['end'] == 'done' and got['reply'] == reply and not got['cards'], got
        time.sleep(.3)                                             # ...and no clock of Taskuary's starts one after it
        assert not w.woke and not opened.called and not term.SESSIONS, 'a turn Taskuary started with no input'
    assert _state(w) == (False, False), taskstate.status(w.s, w.s.get_task(w.tid))
    if reply: assert [x['Body'] for x in w.s.list_comments(w.tid, internal=True) if x.get('ActorType') == general.ASSISTANT_TYPE] == [reply], 'its last words are its answer'


@pytest.mark.parametrize('wire', ['api', 'acp', 'hook'])
def test_a_turn_that_ended_with_a_card_waiting_reads_on_him(rest, wire):
    w = rest
    rid = w.filed(11)
    got = turnend.file(w.s, w.tid, 'run1', wire, 'The close of #11 is on your card.', answer=True)
    assert got['end'] == 'needs_him' and got['cards'], got
    assert _state(w) == (False, True) and not w.woke, taskstate.status(w.s, w.s.get_task(w.tid))
    w.press(rid, 'reject')
    assert _state(w) == (False, False), 'his no settles it: nothing waits, nothing is at work'


# ── 2. A WRITE IS A PERMISSION PROMPT ─────────────────────────────────────────────────────────────────────────────────────────────────────
def test_a_write_blocks_at_its_card_and_his_approve_runs_what_was_shown_once_and_is_its_answer(road):
    w = road.w
    k = road.write(11)
    rid = w.card()['ReviewId']
    assert k.waits() and len(w.rows()) == 1 and not w.closed and not w.ran, 'the call waits at its card: nothing ran'
    assert w.press(rid)['status'] == 'approved'
    assert road.went(k.answer(), 11)
    w.press(rid)                                                   # ...a second press does nothing
    assert road.went(k.out['said'], 11) and len(w.rows()) == 1 and not w.woke, 'run once; and a press its call waited for wakes nobody'


def test_his_dismiss_is_that_calls_answer_as_his_and_nothing_ran(road):
    w = road.w
    k = road.write(11)
    rid = w.card()['ReviewId']
    assert k.waits()
    assert w.press(rid, 'reject')['status'] == 'rejected'
    assert road.his_no(k.answer())
    assert not w.closed and not w.ran and not w.woke and len(w.rows()) == 1, 'nothing ran, nobody was woken'


def test_a_second_write_of_one_response_waits_at_its_call_then_raises_its_own_card_and_a_read_waits_then_runs(road):
    w = road.w
    a = road.write(11)
    first = w.card()['ReviewId']
    b = road.write(12)                                             # ...the parallel call of the same response
    assert b.waits(1.0) and a.waits(0), 'both wait at their calls'
    assert [r['ReviewId'] for r in w.rows()] == [first], 'nothing of the second is filed, in any status, while the first card waits'
    w.press(first, 'reject')
    assert road.his_no(a.answer())
    second = w.card()
    was = w.s.get_review(first)
    assert second['ReviewId'] > first and second['CreatedAt'] >= was['DecidedAt'] and ' 12' in second['DraftText'].replace('"number": ', ' '), second
    assert b.waits() and len(w.rows()) == 2, 'decided on its own once the first was settled: its own card, its call held at it'
    r = road.read()                                                # ...a read arriving while a card waits
    assert r.waits() and b.waits(0) and len(w.rows()) == 2
    w.press(second['ReviewId'])
    assert road.went(b.answer(), 12) and road.read_ran(r.answer()), 'the write went at his press; the read ran once no card waited'
    assert len(w.rows()) == 2 and not w.woke


def test_the_live_shape_a_dismissed_push_and_the_issue_that_claimed_it(road):
    """One response: a push of five branches AND an issue saying they were created. The issue is no card until the push is settled - and
    then it is the agent's own call that raises it, holding at it, his no to the push already its other call's answer."""
    w = road.w
    push = road.push()
    a = w.card()
    assert 'git push' in a['DraftText'] and 'old-5' in a['DraftText']
    issue = road.issue()
    assert issue.waits(1.0) and push.waits(0) and [r['ReviewId'] for r in w.rows()] == [a['ReviewId']] and CLAIM not in json.dumps(w.rows()), 'no issue card behind the push'
    w.press(a['ReviewId'], 'reject')
    assert road.his_no(push.answer()), "his no to the push is its call's answer, as his"
    b = w.card()
    assert CLAIM in b['DraftText'] and b['ReviewId'] > a['ReviewId'] and issue.waits(), 'raised only now, its call still holding at it'
    assert not w.opened and not w.ran and not w.woke, 'nothing went: the agent has his no in hand before any issue can'
    w.press(b['ReviewId'], 'reject')
    issue.answer()
    assert not w.opened and not w.ran


def test_a_call_whose_turn_is_gone_while_it_waits_files_nothing(road):
    w = road.w
    push = road.push()
    a = w.card()
    issue = road.issue()
    assert issue.waits(1.0)
    w.gone()
    assert road.not_run(issue.answer()), 'not run, and said so'
    push.answer()
    assert [(r['ReviewId'], r['Status']) for r in w.rows()] == [(a['ReviewId'], 'pending')], 'nothing was filed behind the card, which stands'
    assert not w.opened and not w.ran and not w.woke


# ── 3. EVERY WRITE TAKES `items`: ONE CARD, ONE PRESS, ONE ANSWER ─────────────────────────────────────────────────────────────────────────
NUMBERS = [{'number': n} for n in range(1, 6)]
BULK = {'a connection\'s own tool': ('github_close', {'repo': REPO, 'items': NUMBERS}),
        'propose kind system': ('propose', {'kind': 'system', 'type': 'github_close', 'repo': REPO, 'items': NUMBERS}),
        'run_system': ('run_system', {'type': 'github_close', 'repo': REPO, 'items': NUMBERS}),
        'propose kind command': ('propose', {'kind': 'command', 'items': [{'text': f'git push origin --delete old-{n}'} for n in range(1, 6)]})}


def _one_card(w, n) -> str:
    "The ONE card `n` items stand as on his screen: its key."
    assert until(lambda: len(w.rows('pending')) == n and all(r['Batch'] for r in w.rows())), [(r['Status'], r['Batch']) for r in w.rows()]
    assert len(keys := {r['Batch'] for r in w.rows()}) == 1, keys
    assert [len(u['rids']) for u in card.waiting(w.s, w.tid)] == [n], 'one card on his screen'
    return keys.pop()


@pytest.mark.parametrize('how', list(BULK))
@pytest.mark.parametrize('bad', [(), ('3', 'old-3')], ids=['all five go', 'one is refused'])
def test_five_deletes_in_one_call_are_one_card_one_press_and_one_answer_listing_each(how, bad):
    w = World(bad=bad)
    try:
        name, args = BULK[how]
        k = Call(lambda: mcp(w, name, **({**args, 'cwd': w.work} if how == 'propose kind command' else args)))
        key = _one_card(w, 5)
        assert k.waits() and not w.closed and not w.ran, 'the one call waits at the one card'
        w.press_all(key)
        got = shape(k.answer(15))
        res = got['results']
        assert len(res) == 5 and all(('done' in x) != ('not_done' in x) for x in res), res
        assert [bool(x.get('done')) for x in res] == [not bad or n != 3 for n in range(1, 6)], 'each item says its own, in the order given'
        assert [x['review'] for x in res] == [r['ReviewId'] for r in w.rows()]
        went = [n for n in range(1, 6) if not bad or n != 3]
        if how == 'propose kind command': assert w.ran == [f'git push origin --delete old-{n}' for n in range(1, 6)], 'each line, once, in order'
        else: assert w.closed == went, 'each one closed once, in order - one refused, the others still go'
        assert ('not_done' in got) == bool(bad) and f'{len(went)} of 5' in got['done'], got
        assert len(w.rows()) == 5 and not w.woke, 'one call, one card, one answer - and nobody woken for a press its call waited for'
    finally: w.close()


def test_twenty_items_are_still_one_card(world):
    w = world
    k = Call(lambda: mcp(w, 'github_close', repo=REPO, items=[{'number': n} for n in range(1, 21)]))
    key = _one_card(w, 20)
    w.press_all(key)
    got = shape(k.answer(20))
    assert len(got['results']) == 20 and all(x.get('done') for x in got['results']) and w.closed == list(range(1, 21)), got


@pytest.mark.parametrize('kind', [ACP, Hook], ids=['the ACP permission', "a CLI's hook"])
def test_one_line_that_deletes_five_branches_is_one_card_on_a_clis_own_shell(world, kind):
    w, road = world, kind(world)
    k = Call(lambda: road.ask(f'git push origin --delete {BRANCHES}'))
    r = w.card()
    assert k.waits() and all(f'old-{n}' in r['DraftText'] for n in range(1, 6))
    w.press(r['ReviewId'])
    assert road._yes(k.answer()) and len(w.rows()) == 1


# ── 4. A TOOL ANSWERS IN ONE SHAPE (every answer above is held to it too: shape, clean) ───────────────────────────────────────────────────
ENDINGS = ('approved', 'dismissed', 'failed', 'its turn gone')
# ...a CLI's own line his press lets run, runs in the agent's own process: its failing is that process's to hear, never a press of Taskuary's
NOT_A_CASE = {('the ACP permission', 'failed'), ("a CLI's hook", 'failed')}
@pytest.mark.parametrize('name,ending', [(n, e) for n in ROADS for e in ENDINGS if (n, e) not in NOT_A_CASE])
def test_every_card_calls_answer_is_the_one_shape_at_every_ending(name, ending):
    w = World(bad=('11',) if ending == 'failed' else ())
    try:
        road = ROADS[name](w)
        k = road.write(11)
        rid = w.card()['ReviewId']
        assert k.waits()
        if ending == 'its turn gone': w.gone()
        else: w.press(rid, 'reject' if ending == 'dismissed' else 'approve')
        out = k.answer()
        if isinstance(road, Shell): clean(road.said(out)); assert road._yes(out) == (ending == 'approved'), out
        else:
            got = shape(out)
            assert ('done' in got) == (ending == 'approved') and got['review'] == rid, got
            if ending == 'failed': assert 'issue was deleted' in got['not_done'], got
            if ending == 'its turn gone': assert f'rv{rid} waits for his press' in got['not_done'], got
    finally: w.close()


# ── 5. ONLY A REAL EVENT WAKES THE AGENT ──────────────────────────────────────────────────────────────────────────────────────────────────
def _gone(road, n=11) -> int:
    "A write of `road`'s whose call is gone before his press - its turn over, the app started again: the card it raised, standing."
    w = road.w
    k = road.write(n)
    rid = w.card()['ReviewId']
    assert k.waits()
    w.gone(); k.answer()
    presswait._HELD.clear(); presswait._W.clear()
    assert w.s.get_review(rid)['Status'] == 'pending' and not w.woke and not presswait.holding(rid)
    return rid


def test_his_press_on_a_card_whose_call_is_gone_runs_it_and_wakes_its_agent_once(road):
    w = road.w
    rid = _gone(road)
    assert w.press(rid)['status'] == 'approved'
    assert w.closed == [11] if isinstance(road, Tool) else w.ran == [f'gh issue close 11 --repo {REPO}'], 'his press runs exactly what was shown'
    assert until(lambda: w.woke, 2) and len(w.woke) == 1 and w.woke[0].get('pressed') is True, w.woke
    w.press(rid)
    time.sleep(.2)
    assert len(w.woke) == 1 and len(w.closed) + len(w.ran) == 1, 'a second press does nothing, and wakes nobody'


@pytest.mark.parametrize('name', list(ROADS))
def test_a_press_that_fails_with_its_call_gone_wakes_its_agent_once(name):
    w = World(bad=('11', REPO))
    try:
        rid = _gone(ROADS[name](w))
        w.press(rid)
        assert card.press_failed(r := w.s.get_review(rid)) or card.failed(r), r
        assert until(lambda: w.woke, 2) and len(w.woke) == 1 and w.woke[0].get('pressed') is True, w.woke
        assert not w.closed
    finally: w.close()


def test_his_dismiss_with_its_call_gone_wakes_nobody(road):
    w = road.w
    rid = _gone(road)
    assert w.press(rid, 'reject')['status'] == 'rejected'
    time.sleep(.2)
    assert not w.woke and not w.closed and not w.ran


def test_a_card_taskuary_raised_itself_wakes_nobody_at_its_press(rest):
    w = rest
    mid = w.s.add_message({'TaskId': w.tid, 'ExternalId': 'm-1', 'ConversationId': 'c-e', 'Channel': 'email', 'SourceName': 'alex@northwind.example',
                           'Subject': 'Old branches', 'FromName': 'Erin Blake', 'FromEmail': 'erin@northwind.example', 'SentAt': '2026-12-09 09:00:00',
                           'BodyText': 'Can the old branches go?', 'Status': 'routed'})
    rid = w.s.add_review({'TaskId': w.tid, 'MessageId': mid, 'Kind': 'draft', 'Status': 'pending', 'Origin': 'triage', 'Reason': 'needs a reply',
                          'DraftText': 'Yes - they go today. Alex'})                 # ...triage's reply draft: no call of the agent's raised it
    got = w.press(rid)
    assert got['status'] in ('approved', 'edited') and len(w.sent) == 1, got
    time.sleep(.2)
    assert not w.woke, 'a card that never had a call wakes nobody'


def test_no_wake_starts_while_a_card_still_waits_then_exactly_one(rest):
    w = rest
    first, second = w.filed(11), w.filed(12)                       # ...two cards of the agent's from a turn long over: no call waits on either
    assert w.press(first)['status'] == 'approved' and w.closed == [11]
    time.sleep(.2)
    assert not w.woke, 'the other card still waits: no wake starts'
    assert w.press(second)['status'] == 'approved' and w.closed == [11, 12]
    assert until(lambda: w.woke, 2) and len(w.woke) == 1 and w.woke[0].get('pressed') is True, w.woke
    time.sleep(.2)
    assert len(w.woke) == 1, 'one wake for the row of cards, never two'
