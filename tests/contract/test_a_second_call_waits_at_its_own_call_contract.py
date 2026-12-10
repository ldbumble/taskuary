"""A SECOND CALL WAITS AT ITS OWN CALL; NOTHING IS FILED FOR LATER - LOCKED (the owner, 2026-12-09: "It says things but doesn't do them ...
It says it can't do something but it can"; "it should use whatever the existing harness uses and just add this to it. No extra machinery").

The live shape: in ONE response an agent proposed a push of five branches AND an issue saying "Created five branches". The push card was
dismissed; the issue's card, filed behind it for later, was drawn after and approved - a real issue claimed branches that never existed. And
every other call made while a card waited was answered "not done: the card waits for his press", so the agent said it could not do what it could.

A write is a permission prompt, exactly like a CLI's own: a call made while a card of its task waits - a read, a command, a card of its own -
WAITS AT ITS OWN CALL until that card is settled (agenttools.in_line, the one road every door takes), then is decided on its own. Nothing is
answered "the card waits", nothing is filed behind the agent's back, and two cards asked for at once are raised one after the other. A call
that waited behind a card he said no to, or whose press failed, is not run - as a CLI cancels the calls beside a rejected one. A call whose
turn ended while it waited is let go and files nothing. Pinned through the real store, tools, press route and every door: Taskuary's tools
over MCP (/api/mcp), a CLI's own tool at its ACP permission (gate.answerer) and at its hook (hooks.browser). No browser, no model; the far
side of each press is stood in. The people are invented.

THIS FILE IS THE OWNER'S: no agent edits it, or tests/contract/LOCK, without his written OK (tests/test_contract_lock.py holds its hash).
A test here that fails is a broken product, never a test to adjust.
"""
import json, threading, time
from types import SimpleNamespace
from unittest import mock

import pytest
from fastapi.testclient import TestClient

from taskuary import acp, agenttools, card, gate, general, guard, hooks, outbound, presswait, proposals, server, shellgate, terminal as term
from taskuary.store import MemoryStore

c = TestClient(server.app)
PAULA, RAY = 'paula@northwind.example', 'ray@northwind.example'
OPTS = [{'optionId': 'y', 'kind': 'allow_once'}, {'optionId': 'n', 'kind': 'reject_once'}]
YES, NO = {'outcome': 'selected', 'optionId': 'y'}, {'outcome': 'selected', 'optionId': 'n'}
pytestmark = pytest.mark.timeout(120)


def until(ok, secs=10.0):
    end = time.time() + secs
    while time.time() < end:
        if (got := ok()): return got
        time.sleep(.02)
    return ok()


class World:
    "One owner's Taskuary in memory: one task, its agent's turn at work on it (a live session), every seam a press leaves the machine by stood in."
    def __init__(self, fail=False):
        self.s, self.sent, self.n = MemoryStore(), [], 0
        self.tid = self.s.create_task({'Title': 'The launch moved', 'Kind': 'general', 'Status': 'in_progress', 'OriginBase': 'owner'}, 'owner')
        def far(*a, **k):
            if fail: raise RuntimeError('the far side refused it: the account is closed')
            self.sent.append(k.get('to') or a); return {'channel': 'email', 'to': k.get('to') or [PAULA], 'cc': []}
        self._on = [mock.patch.object(server, 'store', self.s), mock.patch.object(general, 'to_agent', lambda *a, **k: 'woke'),
                    mock.patch.object(outbound, 'send_out', far), mock.patch.object(outbound, 'reply_to_message', far),
                    mock.patch.object(outbound, 'send_block', lambda *a, **k: ''), mock.patch.object(proposals, 'validate', return_value=(True, '')),
                    mock.patch.object(shellgate, 'trusted', return_value=''),
                    mock.patch.object(presswait, 'SETTLE_EVERY', .05), mock.patch.object(presswait, 'HOLD_MAX', 60.0)]
        for m in self._on: m.start()
        with mock.patch.object(general, '_selected', return_value=('cli:claude', 'Claude', '')): self.sess = general.GeneralSession(self.s, self.tid)
        term.SESSIONS[self.sess.sid] = self.sess
        self.sess.busy, self.sess.last = True, time.time()               # ...its turn at work

    def close(self):
        self.sess.busy = False; term.SESSIONS.pop(self.sess.sid, None)
        try: self.sess.close()
        except Exception: pass
        for m in reversed(self._on): m.stop()
    def __enter__(self): return self
    def __exit__(self, *a): self.close()

    def stop(self): self.sess.busy = False                               # ...he stopped the turn: no turn at work in its session

    def hdr(self):
        cfg = server.cfg['server']
        return {'X-Taskuary-Token': cfg['agent_token'], guard.TASK_HDR: guard.task_proof(cfg, self.tid)}
    def tool(self, name, **args) -> str:
        "One tool call of the agent's, through the door every road's session reaches (/api/mcp)."
        self.n += 1
        r = c.post(f'/api/mcp?task={self.tid}', headers=self.hdr(), json={'jsonrpc': '2.0', 'id': self.n, 'method': 'tools/call',
                                                                         'params': {'name': name, 'arguments': args}}).json()
        if 'error' in r: return f"ERROR {r['error']['message']}"
        return ('ERROR ' if r['result'].get('isError') else '') + r['result']['content'][0]['text']
    def rows(self, status=None):
        return [r for r in self.s._rows('SELECT * FROM review WHERE TaskId=? ORDER BY ReviewId', (self.tid,)) if status is None or r['Status'] == status]
    def ids(self, status=None): return {r['ReviewId'] for r in self.rows(status)}
    def press(self, rid, verb='approve'):
        r = self.s.get_review(rid); body = {'verb': verb}
        if verb == 'approve' and r['Kind'] == 'action': body['shown'] = json.loads(r['DraftText'])
        elif verb == 'approve': body['final_text'] = r['DraftText']
        out = c.post(f'/api/reviews/{rid}/decide', headers={'X-Taskuary-Token': 'pytest-owner-token'}, json=body)
        assert out.status_code < 300, out.text[:300]
        return out.json()
    def letter(self, to=PAULA): return Call(self, lambda: self.tool('propose', kind='email', to=[to], subject='Launch moved', text=f'The launch moved to Friday, {to}.'))
    def standing(self, to=PAULA) -> int:
        "A card of the task that waits with no call at it (mail's reply card, a restart): filed as the store files every card."
        return self.s.add_review({'TaskId': self.tid, 'Status': 'pending', 'Origin': 'agent', 'Reason': 'the agent wrote this', 'Kind': 'slot',
                                  'DraftText': 'The launch moved to Friday.', 'Deliver': json.dumps({'channel': 'email', 'to': [to], 'subject': 'Launch moved'})})


class Call:
    "One call of the agent's on a thread of its own, as its CLI makes it: it may wait. `card()` the card it raised; `answer()` what it returned."
    def __init__(self, w, go):
        self.w, self.out, self.was = w, {}, w.ids()
        self.t = threading.Thread(target=lambda: self.out.update(said=go()), daemon=True); self.t.start()
    def waits(self) -> bool: return self.t.is_alive()
    def new(self) -> list: return sorted(self.w.ids() - self.was)
    def card(self, secs=10):
        until(lambda: [x for x in self.new() if x in self.w.ids('pending')] or not self.t.is_alive(), secs)
        if (rid := next((x for x in self.new() if x in self.w.ids('pending')), None)) is None: return None
        # ...and its call waiting at it (presswait): raised whole, as he is shown it - a press before that is a press on a card still changing
        at = lambda: {str(rid), str(json.loads(self.w.s.get_review(rid)['DraftText']).get('wait') if self.w.s.get_review(rid)['Kind'] == 'action' else '')}
        assert until(lambda: at() & set(presswait.held_keys()), secs), 'its call does not wait at the card it raised'
        return rid
    def answer(self, secs=20):
        self.t.join(secs); assert not self.t.is_alive(), 'the call was never answered'
        return self.out['said']
    def stays(self, secs=1.0) -> bool:
        "Does the call go on waiting for `secs`, no card of its task filed meanwhile but the ones that stood?"
        n = len(self.w.rows())
        return not until(lambda: not self.t.is_alive() or len(self.w.rows()) != n, secs)


# ── Taskuary's own tools, over MCP ───────────────────────────────────────────────────────────────────────────────────────────────────────
def test_two_cards_asked_for_at_once_are_raised_one_after_the_other_each_call_answered_with_what_came_of_its_own():
    with World() as w:
        x, y = w.letter(PAULA), w.letter(RAY)                             # ...in parallel: whichever the door takes first
        ra = x.card()
        assert ra and x.waits() and y.stays(), f'one card, and both calls wait - one at it, one at its call with nothing filed: {[(r["ReviewId"], r["Status"]) for r in w.rows()]}'
        assert len(w.rows()) == 1 and not w.sent
        w.press(ra)
        a = until(lambda: next((k for k in (x, y) if not k.waits()), None)); b = y if a is x else x
        said_a = a.answer()
        rb = b.card()
        assert rb and rb != ra and b.waits(), f'the second, decided now, stands at its own card: {b.out}'
        assert len(w.sent) == 1 and f'rv{ra}' in said_a and f'rv{rb}' not in said_a, said_a
        w.press(rb); said_b = b.answer()
        assert len(w.sent) == 2 and f'rv{rb}' in said_b and f'rv{ra}' not in said_b, said_b
        assert not any(a['Action'] == 'card_queued' for a in w.s._rows('SELECT Action FROM audit')), 'no card of an agent\'s own call ever waited behind another'


@pytest.mark.parametrize('ending', ['dismissed', 'failed', 'set aside by his line'])
def test_a_call_behind_a_card_that_did_not_go_is_answered_not_done_and_no_card_of_it_is_ever_filed(ending):
    "The live shape: a push card and an issue saying the push was made, in one response - his no on the first, and the second is never raised."
    with World(fail=ending == 'failed') as w:
        a = w.letter(PAULA); ra = a.card()
        b = Call(w, lambda: w.tool('propose', kind='email', to=[RAY], subject='Launch moved', text='Paula has the new date, so plan on Friday.'))
        assert ra and b.stays()
        if ending == 'set aside by his line':
            w.s.add_comment(w.tid, 'owner', general.USER_TYPE, 'hold on - not yet'); proposals.set_aside_drafts(w.s, w.tid, before=time.time() + 1)
        else: w.press(ra, 'reject' if ending == 'dismissed' else 'approve')
        if ending == 'failed' and w.s.get_review(ra)['Status'] == 'pending': w.press(ra, 'reject')      # ...it stayed on its card: his no ends it
        said = b.answer(); a.answer()
        got = json.loads(said)                                             # ...a card call answers one object: not done, why, the way on
        assert set(got) == {'not_done', 'next'} and 'not run' in got['not_done'] and f'rv{ra}' in got['not_done'] and got['next'] == 'call it again if it still applies', said
        assert len(w.rows()) == 1 and not w.sent, f'nothing was raised or sent for the call behind it: {[(r["ReviewId"], r["Status"]) for r in w.rows()]}'
        assert not until(lambda: len(w.rows()) > 1, .5), 'nor does a card of it appear later, by itself'


def test_a_read_made_while_a_card_waits_returns_after_his_press_with_its_real_result():
    with World() as w:
        a = w.letter(); ra = a.card()
        r = Call(w, lambda: w.tool('my_task'))
        assert ra and r.stays(), f'the read waits at its call: {r.out}'
        w.press(ra); a.answer()
        said = r.answer()
        assert not said.startswith('ERROR') and 'not done' not in said.lower() and 'The launch moved' in said, said[:400]


def test_twenty_calls_wait_at_once_and_every_one_is_answered():
    "Each wait is its call's own, outside the tools' deadline: none is answered \"still running\", dropped or refused for want of a thread."
    with World() as w, mock.patch.object(agenttools, 'DEADLINE_ANY', 5.0), mock.patch.dict(agenttools.DEADLINE, {}, clear=True):
        a = w.letter(); ra = a.card()
        calls = [Call(w, lambda: w.tool('my_task')) for _ in range(20)]
        time.sleep(6.0)                                                   # ...past the deadline every tool's own work has
        assert ra and all(x.waits() for x in calls), [x.out for x in calls if not x.waits()][:2]
        w.press(ra); a.answer()
        said = [x.answer(30) for x in calls]
        assert all('The launch moved' in x and not x.startswith('ERROR') for x in said), [x[:200] for x in said if 'The launch moved' not in x][:2]


def test_a_call_whose_turn_he_stopped_while_it_waited_is_let_go_and_files_nothing_later():
    with World() as w:
        a = w.letter(); ra = a.card()
        b = w.letter(RAY)
        assert ra and b.stays()
        w.stop()
        got = json.loads(b.answer())
        assert set(got) == {'not_done', 'next'} and 'not run' in got['not_done'], got
        w.press(ra)
        assert not until(lambda: len(w.rows()) > 1, .6) and len(w.sent) == 1, 'his later press runs the first card alone'


def test_a_card_that_stands_with_no_call_at_it_is_waited_behind_too_and_with_no_turn_at_work_the_call_is_answered_that_it_waits():
    with World() as w:
        rid = w.standing()
        b = w.letter(RAY)
        assert b.stays() and w.ids() == {rid}, 'a call of a turn at work waits behind a card no call raised'
        w.press(rid)
        rb = b.card(); assert rb and b.waits()
        w.press(rb); b.answer()
    with World() as w:
        w.stop(); rid = w.standing()
        said = w.tool('my_task')                                          # ...no turn at work (a restart): no call can wait - said so, at once
        assert said.startswith('Not done') and 'waits for his press' in said and 'Next:' in said and w.s.get_review(rid)['Status'] == 'pending', said[:300]


def test_a_take_back_goes_through_to_the_card_that_waits():
    with World() as w:
        a = w.letter(); ra = a.card()
        said = w.tool('withdraw_draft', review=ra, why='the date changed again')
        assert not said.startswith('ERROR') and 'not run' not in said and w.s.get_review(ra)['Status'] != 'pending', said
        a.answer()


# ── a CLI's own tool, at its ACP permission ───────────────────────────────────────────────────────────────────────────────────────────────
def _permit(w, cmd, told=None):
    return gate.answerer({'store': w.s, 'task_id': w.tid, 'cwd': '/work/ledger', 'sid': w.sess.sid}, told=told)(
        {'toolCall': {'toolCallId': 'c1', 'kind': 'execute', 'rawInput': {'command': cmd}}, 'options': OPTS})


def test_over_acp_the_clis_own_command_waits_at_its_permission_until_the_card_is_settled_then_is_decided_on_its_own():
    with World() as w:
        assert _permit(w, 'ls') == YES, 'no card waits: answered at once'
        rid = w.standing()
        later = _permit(w, 'ls')
        assert isinstance(later, acp.Later), 'the permission stays open: never refused "a card waits"'
        ask = Call(w, lambda: later.run(lambda: False))
        assert ask.stays()
        w.press(rid)
        assert ask.answer() == YES
        # ...and one that is itself his card is raised only then, and waits at it
        r2 = w.standing(RAY)
        push = _permit(w, 'git push origin main'); assert isinstance(push, acp.Later)
        ask = Call(w, lambda: push.run(lambda: False))
        assert ask.stays() and w.ids('pending') == {r2}, 'its card is not filed behind the one that waits'
        w.press(r2)
        rp = ask.card(); assert rp and 'git push origin main' in w.s.get_review(rp)['DraftText'] and ask.waits()
        w.press(rp)
        assert ask.answer() == YES


def test_over_acp_a_command_behind_a_card_he_dismissed_is_not_run_and_one_whose_turn_ended_is_let_go():
    with World() as w:
        rid, told = w.standing(), []
        later = _permit(w, 'git push origin main', told)
        ask = Call(w, lambda: later.run(lambda: False)); assert ask.stays()
        w.press(rid, 'reject')
        assert ask.answer() == NO and len(w.rows()) == 1, 'refused, and no card of it filed'
        assert told and 'was not run' in told[0]['words'] and f'rv{rid}' in told[0]['words'], told
        r2, gone, told = w.standing(RAY), [], []
        later = _permit(w, 'git push origin main', told)
        ask = Call(w, lambda: later.run(lambda: bool(gone))); assert ask.stays()
        gone.append(1)
        assert ask.answer() == NO and not told and w.ids('pending') == {r2}, 'its turn over: let go, nothing filed, nobody told'


# ── a CLI's own tool, at its hook ─────────────────────────────────────────────────────────────────────────────────────────────────────────
def _pane(w):
    return SimpleNamespace(sid='run1', alive=True, task_id=w.tid, cwd='/work/ledger', argv=['claude'], ext_id='c-1', resumed_from='', store=w.s, mode='full', cli='claude')


def test_at_the_hook_the_clis_own_command_waits_behind_the_card_then_is_judged_and_held_at_its_own():
    with World() as w:
        pay = lambda cmd: {'tool_name': 'Bash', 'tool_input': {'command': cmd}, 'session_id': 'c-1', 'cwd': '/work/ledger'}
        with mock.patch.dict('taskuary.terminal.SESSIONS', {'run1': _pane(w)}, clear=True):
            assert hooks.browser(pay('ls')) == {}
            rid = w.standing()
            assert hooks.browser(pay('ls')) == {'behind': [rid], 'wait_behind': True, 'task': w.tid}, 'not judged yet: it waits on the permits\' threads'
            ask = Call(w, lambda: hooks.behind(pay('ls'))); assert ask.stays()
            w.press(rid)
            assert ask.answer() == {}
            r2 = w.standing(RAY)
            ask = Call(w, lambda: hooks.behind(pay('git push origin main'))); assert ask.stays() and w.ids('pending') == {r2}
            w.press(r2)
            rp = ask.card(); assert rp and ask.waits()
            w.press(rp)
            assert ask.answer()['hookSpecificOutput']['permissionDecision'] == 'allow'
            r3 = w.standing()
            ask = Call(w, lambda: hooks.behind(pay('git push origin main'))); assert ask.stays()
            w.press(r3, 'reject')
            got = ask.answer()['hookSpecificOutput']
            assert got['permissionDecision'] == 'deny' and 'was not run' in got['permissionDecisionReason'] and w.ids('pending') == set(), got
