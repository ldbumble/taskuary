"""FIVE DELETES ARE ONE CARD, ONE PRESS, ONE ANSWER - LOCKED (the owner, 2026-12-09: "For approval to delete something it asks 20 times"; his
ruling the same day: every write takes `items` - one call with a list is ONE card, ONE press, ONE answer listing each item's result).

On every road a write reaches his press by, through the real code: a connection's own tool, `propose`, and a found tool run through
`find_tools` over the door every CLI uses (/api/mcp), each held at its card as a live turn's call is; a command of several acts asked by a
harness's own shell tool over ACP (gate.answerer) and through Claude's hook (hooks.browser). His press goes through his page's routes. The
far side is a stand-in GitHub and a stand-in runner, so nothing leaves the machine. No browser, no model. Invented people only.

THIS FILE IS THE OWNER'S: no agent edits it, or tests/contract/LOCK, without his written OK (tests/test_contract_lock.py holds its hash).
A test here that fails is a broken product, never a test to adjust.
"""
import json, threading
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import pytest

from taskuary import acp, cardqueue, gate, github, hooks, presswait, server, shellgate, terminal as term, verdicts
from taskuary.store import MemoryStore
from test_agent_toolbox import hdr
from test_bulk_card import GitHub, REPO, c, world
from tests.waiting import until

OWNER = {'X-Taskuary-Token': 'pytest-owner-token'}
HERE = str(Path(__file__).parent)
FIVE = [{'number': n} for n in range(1, 6)]
LINES = [f'git push origin --delete old-{i}' for i in range(1, 6)]
ONE_LINE = 'git push origin --delete old-1 old-2 old-3 old-4 old-5'
# ...the same five closes by each door of Taskuary's own: (tool, its call)
DOORS = {'a connection\'s own tool': ('github_close', {'repo': REPO, 'reason': 'not_planned', 'items': FIVE}),
         'propose': ('propose', {'kind': 'system', 'type': 'github_close', 'repo': REPO, 'reason': 'not_planned', 'items': FIVE}),
         'find_tools run': ('find_tools', {'query': 'github_close', 'run': {'repo': REPO, 'reason': 'not_planned', 'items': FIVE}})}
ANSWER = {'done', 'not_done', 'next', 'review', 'results'}


class Held:
    "One call of the task's agent, its turn at work, on a thread of its own as its CLI makes it: `rows()` the cards it raised, `answer()` what it heard."
    def __init__(self, s, tid, name, args):
        self.s, self.tid, self.out = s, tid, {}
        post = lambda: c.post(f'/api/mcp?task={tid}', headers=hdr(tid), json={'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call', 'params': {'name': name, 'arguments': args}})
        self.t = threading.Thread(target=lambda: self.out.update(r=post().json()['result']), daemon=True); self.t.start()
    def rows(self, n=5):
        got = until(lambda: len(r := self.s._rows("SELECT * FROM review WHERE TaskId=? AND Status='pending' ORDER BY ReviewId", (self.tid,))) == n and r, 10)
        assert got and until(lambda: all(presswait.holding(r['ReviewId']) for r in got), 10) and self.t.is_alive(), f'the call waits at its card: {self.out}'
        return got
    def answer(self):
        self.t.join(20); assert not self.t.is_alive(), 'the call still waits after he settled its card'
        assert not self.out['r']['isError'], self.out
        return json.loads(self.out['r']['content'][0]['text'])


class live:
    "The task's agent at work in a turn (its session live, not waiting on him): a card its call raises holds that call."
    def __init__(self, s, tid):
        self.on = [mock.patch.object(server, 'store', s), mock.patch.object(presswait, 'HOLD_MAX', 60), mock.patch.object(presswait, 'SETTLE_EVERY', .05),
                   mock.patch.dict(term.SESSIONS, {'run1': SimpleNamespace(sid='run1', alive=True, task_id=tid, waiting=lambda: False)}, clear=True)]
    def __enter__(self): [m.start() for m in self.on]
    def __exit__(self, *a): [m.stop() for m in reversed(self.on)]


def one_card(s, tid, rows) -> str:
    "The rows are ONE card on his screen, sharing one Batch -> its key."
    assert len({r['Batch'] for r in rows}) == 1 and rows[0]['Batch'], [(r['ReviewId'], r['Batch']) for r in rows]
    assert [u['rids'] for u in cardqueue.state(s, tid)['units']] == [[r['ReviewId'] for r in rows]], 'one card, never five'
    return rows[0]['Batch']


def run(key, **body): return c.post(f'/api/reviews/batch/{key}/run', headers=OWNER, json=body)


def shaped(got, n=5):
    "ONE answer: done / not_done / next, its card, and each item's own result - nothing else."
    assert set(got) <= ANSWER and isinstance(got.get('review'), int) and len(got['results']) == n, got
    assert all(set(x) <= {'done', 'not_done', 'next'} and (x.get('done') or x.get('not_done') and x.get('next')) for x in got['results']), got['results']
    assert all(len(str(v)) <= 400 for x in (got, *got['results']) for k, v in x.items() if k in ('done', 'not_done', 'next')), got
    return got['results']


@pytest.mark.parametrize('door', DOORS)
def test_five_closes_in_one_call_are_one_card_one_press_and_one_answer_of_five_results(door):
    s, tid = world(); gh = GitHub(); tool, args = DOORS[door]
    with live(s, tid), mock.patch.object(github.requests, 'patch', gh.patch):
        call = Held(s, tid, tool, args)
        key = one_card(s, tid, call.rows())
        assert gh.closed == [], 'nothing is done before his press'
        assert run(key).status_code == 200                                       # ...his ONE press
        got = call.answer()
        assert run(key).status_code == 409 and sorted(gh.closed) == [1, 2, 3, 4, 5], 'pressed twice, each ran once'
    res = shaped(got)
    assert got.get('done') == '5 of 5 done' and 'not_done' not in got and all(x.get('done') and f'#{i + 1}' in x['done'] for i, x in enumerate(res)), got


def test_an_item_that_fails_says_so_in_its_own_result_and_the_rest_still_go():
    s, tid = world(); gh = GitHub(bad={3})
    with live(s, tid), mock.patch.object(github.requests, 'patch', gh.patch):
        call = Held(s, tid, *DOORS['a connection\'s own tool'])
        assert run(one_card(s, tid, call.rows())).status_code == 200
        got = call.answer()
    res = shaped(got)
    assert sorted(gh.closed) == [1, 2, 4, 5] and [bool(x.get('done')) for x in res] == [True, True, False, True, True], got
    assert got['done'] == '4 of 5 done' and '#3' in got['not_done'] and got['next'] and 'issue was deleted' in res[2]['not_done'], got


def test_five_commands_in_one_call_are_one_card_one_press_and_one_answer(tmp_path):
    s, tid = world('coding'); ran = []
    def runner(argv, cwd, tid, command='', env=None): ran.append(command); return 0, f"- [deleted] {command.rsplit(' ', 1)[1]}", None
    with live(s, tid), mock.patch.object(shellgate.serve, 'run', runner):
        call = Held(s, tid, 'propose', {'kind': 'command', 'cwd': str(tmp_path), 'items': [{'text': x} for x in LINES]})
        key = one_card(s, tid, call.rows())
        assert ran == [] and run(key).status_code == 200
        got = call.answer()
        assert run(key).status_code == 409
    assert ran == LINES, 'each line, once, in order'
    assert got.get('done') == '5 of 5 done' and all(x.get('done') and line in x['done'] for line, x in zip(LINES, shaped(got))), got


def test_every_item_left_out_is_one_answer_and_nothing_ran():
    "His no to the whole list - every row unticked - is that call's one answer, as his; nothing is done."
    s, tid = world(); gh = GitHub()
    with live(s, tid), mock.patch.object(github.requests, 'patch', gh.patch):
        call = Held(s, tid, *DOORS['propose']); rows = call.rows()
        assert run(one_card(s, tid, rows), skip=[r['ReviewId'] for r in rows]).status_code == 200
        got = call.answer()
    assert gh.closed == [] and 'done' not in got and got['not_done'].startswith('5 of 5 not done') and got['next'], got
    assert all(x.get('not_done') and 'his no' in x['next'] for x in shaped(got)), got


def test_a_refused_item_is_answered_with_the_call_of_the_tool_called_and_no_card_is_raised():
    from taskuary import reports
    from test_systemtools import _connected
    s, tid = world(); cid = _connected(s, 'quickbooks_bill')
    with live(s, tid), mock.patch.object(reports, 'resolve_cfg', side_effect=lambda st, cfg: dict(cfg)):
        r = c.post(f'/api/mcp?task={tid}', headers=hdr(tid), json={'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call', 'params': {
            'name': 'quickbooks_bill', 'arguments': {'connector_id': cid, 'items': [{'vendor': 'Payworth', 'amount': 120}, {'vendor': 'Trainly'}]}}}).json()['result']
    said = r['content'][0]['text']
    assert 'item 2' in said and '`amount`' in said and 'quickbooks_bill' in said and 'call propose' not in said, said
    assert not s._rows('SELECT 1 AS x FROM review WHERE TaskId=?', (tid,)), 'a set is raised whole or not at all'


# ── a harness's own shell tool: one command of five acts is one card, and his press is that call's answer ────────────────────────────────
def coding():
    s = MemoryStore(); return s, s.create_task({'Title': 'Clear the stale branches of northwind/ledger', 'Kind': 'coding', 'Status': 'open'}, 'owner')
def card_of(s, tid):
    [rv] = s._rows("SELECT * FROM review WHERE TaskId=? AND Kind='action' AND Status='pending'", (tid,))
    assert json.loads(rv['DraftText'])['command'] == ONE_LINE, 'the card shows the whole line: each act it holds'
    return rv
OPTS = [{'optionId': 'y', 'kind': 'allow_once'}, {'optionId': 'n', 'kind': 'reject_once'}]


@pytest.mark.parametrize('verb,answer', [('approve', 'y'), ('reject', 'n')])
def test_over_acp_one_command_of_five_deletes_is_one_card_and_his_press_is_its_permission_answer(verb, answer):
    s, tid = coding(); got, told = {}, []
    with mock.patch.object(shellgate, 'trusted', return_value=''), mock.patch.object(presswait, 'HOLD_MAX', 60):
        later = gate.answerer({'store': s, 'task_id': tid, 'cwd': HERE, 'sid': 'run1'}, told=told)(
            {'toolCall': {'toolCallId': 'c1', 'kind': 'execute', 'rawInput': {'command': ONE_LINE}}, 'options': OPTS})
        assert isinstance(later, acp.Later), 'the permission request stays open: nothing is answered before his press'
        rv = card_of(s, tid)
        th = threading.Thread(target=lambda: got.update(out=later.run(lambda: False)), daemon=True); th.start()
        assert until(lambda: presswait.live(json.loads(rv['DraftText'])['wait']), 5) and th.is_alive()
        assert verdicts.decide(s, rv, verb, actor='owner')['ok']                 # ...his ONE press
        th.join(10)
        assert not verdicts.decide(s, s.get_review(rv['ReviewId']), 'approve', actor='owner').get('ok'), 'a second press does nothing'
    assert got['out'] == {'outcome': 'selected', 'optionId': answer}, 'his press is the answer to that one request'
    assert not s._rows("SELECT 1 AS x FROM review WHERE TaskId=? AND Status='pending'", (tid,)), 'one card, settled'
    assert len(told) == (verb == 'reject') and all(ONE_LINE in t['words'] for t in told), f'his no is told once, as his: {told}'


@pytest.mark.parametrize('verb', ['approve', 'reject'])
def test_through_claudes_hook_one_command_of_five_deletes_is_one_card_and_his_press_is_its_answer(verb):
    s, tid = coding(); got = {}
    pane = SimpleNamespace(store=s, task_id=tid, sid='run1', cwd=HERE, alive=True)
    payload = {'tool_name': 'Bash', 'tool_input': {'command': ONE_LINE}, 'session_id': 'c1', 'cwd': HERE}
    with mock.patch.object(shellgate, 'trusted', return_value=''), mock.patch.object(hooks, '_gated', return_value=pane), mock.patch.object(presswait, 'HOLD_MAX', 60):
        out = hooks.browser(payload)
        rv = card_of(s, tid)
        assert out.get('wait') == json.loads(rv['DraftText'])['wait'], 'the call waits at its card'
        th = threading.Thread(target=lambda: got.update(out=hooks.pressed(payload, out['wait'], out)), daemon=True); th.start()
        assert until(lambda: presswait.live(out['wait']), 5) and th.is_alive()
        assert verdicts.decide(s, rv, verb, actor='owner')['ok']
        th.join(10)
        assert not verdicts.decide(s, s.get_review(rv['ReviewId']), 'approve', actor='owner').get('ok'), 'a second press does nothing'
    said = (got['out'].get('hookSpecificOutput') or {})
    assert said.get('permissionDecision') == ('allow' if verb == 'approve' else 'deny'), got
    assert not s._rows("SELECT 1 AS x FROM review WHERE TaskId=? AND Status='pending'", (tid,))
