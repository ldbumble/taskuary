"""EVERY WRITE TO A CONNECTOR WAITS FOR HIS PRESS, AND HIS PRESS DOES IT - LOCKED (the owner, 2026-11-25: "why would file uploads, QuickBooks
bills or Intacct records have their own rules? If you want to run a report that pulls data that's fine, but to write to the systems or any
connector should require approval mechanically, correct? ... And the approval by the user sends it without further triggering the agent
unless it fails of course or there are next steps"; and on routines: "for a routine that writes to a system we can have a saved 'always
approved' option for this specific call that will be allowed, correct?").

Through the real code: a stand-in agent calls run_system over the route every CLI uses (/api/mcp), the owner presses through his page's
route, a routine walks its steps (flow.execute). Each connector's far side is stood in at its executor, so nothing leaves the machine. No
browser, no model. The people and the company are invented.

THIS FILE IS THE OWNER'S: no agent edits it, or tests/contract/LOCK, without his written OK (tests/test_contract_lock.py holds its hash).
A test here that fails is a broken product, never a test to adjust.
"""
import json, threading, time
from types import SimpleNamespace
from unittest import mock

import pytest
from fastapi.testclient import TestClient

from taskuary import config, flow, general, guard, presswait, reports, server, terminal as term
from taskuary.store import SQLiteStore

c = TestClient(server.app)
SRV = config.load()['server']
OWNER = {'X-Taskuary-Token': 'pytest-owner-token'}


class Books:
    "QuickBooks, stood in at its executors: every bill posted is kept; `fail` refuses the post."
    def __init__(self): self.posted, self.fail = [], ''
    def bill(self, cfg):
        if self.fail: raise RuntimeError(self.fail)
        self.posted.append({k: cfg.get(k) for k in ('vendor', 'amount')}); return 'bill created', 'Id 41'
    def vendors(self, cfg): return '2 vendors', 'Payworth\nTrainly'


class Share:
    "The network share, stood in at smb_write: every file put is kept by its path."
    def __init__(self): self.put = []
    def write(self, cfg): self.put.append(cfg.get('path')); return f"wrote {cfg.get('path')}", ''


class World:
    """One owner's Taskuary on a database file of its own: QuickBooks connected at FULL Authority as an agent tool, one task its agent works,
    and that agent's live session AT WORK (not waiting on him) - the shape where a press used to tell it as its next turn."""
    def __init__(self, path):
        self.s = SQLiteStore(str(path))
        self._on = [mock.patch.object(server, 'store', self.s)]
        for m in self._on: m.start()
        general._WOKEN.clear()
        self.tid = self.s.create_task({'Title': 'Post the Payworth bill', 'Kind': 'general', 'Status': 'open', 'OriginBase': 'owner'}, 'owner')
        qb = self.s.get_connector_by_type('quickbooks')
        self.s.save_connector({'ConnectorId': qb['ConnectorId'], 'Active': 1, 'Roles': 'tool', 'Scope': 'admin', 'Secret': 'stand-in'}, 'owner')
        smb = self.s.get_connector_by_type('smb_file')
        self.s.save_connector({'ConnectorId': smb['ConnectorId'], 'Active': 1, 'Scope': 'admin'}, 'owner')
        self.qb, self.books, self.share, self.woken = qb['ConnectorId'], Books(), Share(), []
        self.live = SimpleNamespace(sid='run1', task_id=self.tid, alive=True, waiting=lambda: False, status_tail=lambda n=8: [],
                                    send_prompt=lambda text, **k: self.woken.append(text))
        self._on += [mock.patch.dict(reports.REGISTRY, {'quickbooks_bill': self.books.bill, 'quickbooks_vendors': self.books.vendors,
                                                        'smb_write': self.share.write}),
                     mock.patch.dict(term.SESSIONS, {'run1': self.live}, clear=True),
                     mock.patch.object(general, 'to_agent', lambda st, t, said='', actor='owner', heard=None, **k:
                                       self.woken.append(said or k.get('frm') or 'woke') or (heard and heard('woke')) or 'woke')]
        for m in self._on[1:]: m.start()

    def close(self):
        for m in reversed(self._on): m.stop()
        general._WOKEN.clear()

    def agent(self, name, **args):
        "One tool call of the task's agent over /api/mcp: (what it was answered, was it an error)."
        hdr = {'X-Taskuary-Token': SRV['agent_token'], guard.TASK_HDR: guard.task_proof(SRV, self.tid)}
        r = c.post(f'/api/mcp?task={self.tid}', headers=hdr, json={'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call', 'params': {'name': name, 'arguments': args}})
        assert r.status_code == 200, r.text
        res = r.json()['result']; return res['content'][0]['text'], res['isError']

    def cards(self, tid=None):
        return self.s._rows("SELECT * FROM review WHERE TaskId=? AND Kind='action' AND Status='pending' ORDER BY ReviewId", (tid or self.tid,))
    def newest(self): return (self.s._one('SELECT MAX(ReviewId) AS m FROM review WHERE TaskId=?', (self.tid,)) or {}).get('m') or 0

    def held(self, name, **args):
        """A call of its agent's at work, on a thread of its own as its CLI makes it (the owner, 2026-12-01: "for action cards or approval cards
        it can hold up writing until that's clear then move on"): it holds at the card it raised until he settles it. -> the call (Held)."""
        return Held(self, name, args)

    def press(self, rid, **more):
        "His press on a card, as his page sends it (the card as drawn rides along as `shown`): the route's answer."
        p = json.loads(self.s.get_review(rid)['DraftText'])
        out = c.post(f'/api/reviews/{rid}/decide', headers=OWNER, json={'verb': 'approve', 'shown': p, **more}).json()
        time.sleep(.3)                                                    # ...any wake on its own thread has landed
        return out

    def routine(self, steps):
        "A routine he saved: (its source row, the task one run of it works on)."
        cfg = {'type': 'agent', 'access': 'write', 'title': 'File the AP export', 'agent': 'assistant', 'flow': steps}
        sid = self.s.save_source({'Channel': 'report', 'Address': cfg['title'], 'Owner': 'owner', 'Active': 1, 'ConfigJson': json.dumps(cfg)}, 'owner')
        return self.s.get_source(sid)

    def run(self, src):
        "One run of the routine on its own task: (the run, its task)."
        tid = self.s.create_task({'Title': 'run', 'Kind': 'general', 'Status': 'open', 'Source': 'workflow', 'SourceRef': f"workflow:{src['SourceId']}"}, 'owner')
        return flow.execute(self.s, src, tid, llm=lambda *a, **k: ''), tid


class Held:
    "One held call: `rid` the card it holds at, `answer()` what it was answered once he settled it."
    def __init__(self, w, name, args):
        before, self.out = w.newest(), {}
        self.th = threading.Thread(target=lambda: self.out.update(said=w.agent(name, **args)), daemon=True); self.th.start()
        end = time.time() + 5
        while time.time() < end and self.th.is_alive() and not (w.newest() > before and presswait.holding(w.newest())): time.sleep(.02)
        self.rid = w.newest() if w.newest() > before else None
        assert self.th.is_alive() and self.rid, f"{name} raised no card that holds it: {self.out}"
    def answer(self):
        self.th.join(10)
        assert not self.th.is_alive(), 'the call still waits after he settled its card'
        return self.out['said']


@pytest.fixture
def w(tmp_path):
    world = World(tmp_path / 'taskuary.db')
    yield world
    world.close()


BILL = {'type': 'quickbooks_bill', 'vendor': 'Payworth', 'amount': 1200, 'account': 'Payroll services', 'date': '2026-11-25', 'memo': 'November'}


# ── 1. A WRITE IS A CARD, A READ RUNS ─────────────────────────────────────────────────────────────────────────────────────────────────────

def test_a_connector_write_an_agent_raises_is_a_card_and_nothing_runs_before_his_press(w):
    """Mechanically, at any Authority - the card here is FULL: the bill is a card on the agent's own task and QuickBooks is not touched until
    he presses; his press posts it, once."""
    call = w.held('run_system', connector_id=w.qb, **BILL)
    assert w.books.posted == []
    [rv] = w.cards()
    assert json.loads(rv['DraftText'])['type'] == 'quickbooks_bill'
    out = w.press(rv['ReviewId'])
    assert out['ok'], out
    said, err = call.answer()
    assert not err and w.books.posted == [{'vendor': 'Payworth', 'amount': 1200}], said


def test_a_connector_read_runs_at_once_with_no_card(w):
    "A read pulls data: it runs on the agent's call and its rows come back - nothing is put to him."
    said, err = w.agent('run_system', connector_id=w.qb, type='quickbooks_vendors')
    assert not err and 'Payworth' in said, said
    assert w.cards() == []


def test_a_write_through_run_system_is_the_one_card_road_and_holds_its_call_as_a_question_does(w):
    """The owner, 2026-11-27 ("yes do all 10"): run_system filed its own write card around the card road - and could raise one under the
    agent's standing question (rule 4). The owner, 2026-12-01: "for action cards or approval cards it can hold up writing until that's clear
    then move on". A write asked there is the card propose raises, by its road, and holds its call as every card does: the agent, held at its
    question, raises nothing under it; answered, its next call is the bill's card, held until his press."""
    ask = w.held('ask_owner', questions=[{'question': 'Which account should the bill go under?'}])
    assert [r['ReviewId'] for r in w.cards()] == [ask.rid] and w.books.posted == [], 'held at its question: nothing under it'
    rv = w.s.get_review(ask.rid)
    assert c.post(f'/api/reviews/{ask.rid}/decide', headers=OWNER, json={'verb': 'approve', 'shown': json.loads(rv['DraftText']),
                                                                         'fields': {'answers': ['Payroll services']}}).json()['ok']
    said, err = ask.answer()
    assert not err and 'Payroll services' in said and w.woken == [], said
    bill = w.held('run_system', connector_id=w.qb, **BILL)
    assert [r['ReviewId'] for r in w.cards()] == [bill.rid] and w.books.posted == []
    assert w.press(bill.rid)['ok'] and not bill.answer()[1] and w.books.posted == [{'vendor': 'Payworth', 'amount': 1200}]


# ── 2. HIS PRESS DOES IT; THE AGENT IS WOKEN ONLY BY A NEXT STEP OR A FAILURE ─────────────────────────────────────────────────────────────

def test_a_press_with_no_then_that_succeeds_wakes_nobody_even_while_its_agent_works(w):
    "The approval sends it without further triggering the agent: no `then`, it went - nobody is woken, at work or at rest."
    call = w.held('run_system', connector_id=w.qb, **BILL)
    assert w.press(call.rid)['ok'] and w.books.posted
    said, err = call.answer()
    assert not err and w.woken == [], 'a press with no then that went wakes nobody: what came of it is the call\'s answer'


def test_a_press_whose_execution_fails_wakes_its_agent_once_with_the_reason(w):
    """Unless it fails: the failure stays on its card, with why, and its agent is told once to set up what goes next - the answer of the call
    held at it (the owner, 2026-12-01), or woken once where no call waits on it any more."""
    call = w.held('run_system', connector_id=w.qb, **BILL)
    w.books.fail = 'the vendor Payworth is inactive in QuickBooks'
    out = w.press(call.rid)
    assert not out['ok'] and 'inactive' in out['send_error'], out
    assert 'inactive' in (w.s.get_review(call.rid)['ActError'] or '')
    said, _ = call.answer()
    assert 'inactive' in said and w.woken == [], (said, w.woken)
    w.books.fail = ''
    w.live.waiting = lambda: True                                                  # ...a card no call waits on: woken once
    w.agent('run_system', connector_id=w.qb, **{**BILL, 'amount': 900})
    later = w.newest()
    w.books.fail = 'the vendor Payworth is inactive in QuickBooks'
    assert not w.press(later)['ok'] and len(w.woken) == 1, w.woken


# ── 3. A ROUTINE'S WRITE: A CARD, UNLESS HE ALWAYS APPROVED EXACTLY THAT CALL ─────────────────────────────────────────────────────────────

def test_a_routines_write_with_his_standing_approval_for_exactly_that_call_runs_and_another_target_is_a_card(w):
    """His saved routine writes the export to the share. Its first run waits on a card; he presses "Always approve this step", and it goes.
    The next run puts that same file with no card - and a step of the same routine writing somewhere else still waits for his press."""
    put = {'id': 's1', 'kind': 'source', 'label': 'File the export', 'type': 'smb_write', 'path': 'exports/ap.csv', 'text': 'x'}
    src = w.routine([put])
    out, tid = w.run(src)
    assert out['waiting'] and w.share.put == [], 'a routine write waits for his press until he says always'
    [rv] = w.cards(tid)
    got = w.press(rv['ReviewId'], always=True)
    assert got['ok'] and got.get('always') and w.share.put == ['exports/ap.csv'], got
    out, tid = w.run(src)
    assert not out['waiting'] and w.cards(tid) == [] and w.share.put == ['exports/ap.csv'] * 2, 'that exact call runs unpressed'
    w.s.save_source({'SourceId': src['SourceId'], 'ConfigJson': json.dumps({**json.loads(src['ConfigJson']),
                    'flow': [put, {**put, 'id': 's2', 'path': 'payroll/ap.csv'}]})}, 'owner')
    out, tid = w.run(w.s.get_source(src['SourceId']))
    assert out['waiting'] and w.share.put == ['exports/ap.csv'] * 3, 'the approved step ran; the other target waits'
    [rv] = w.cards(tid)
    assert json.loads(rv['DraftText'])['path'] == 'payroll/ap.csv'
