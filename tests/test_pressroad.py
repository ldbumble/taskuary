"""A PRESS NEVER HOLDS ITS REQUEST (the owner's log, 2026-12-09: a Send held its request 4.3 s at the median and 301 s at worst, Continue
71 s, a walk's Next up to 4.5 s - his screen waiting on each). Through the real routes, the act stood in slow: his page's press
(`Prefer: respond-async`) is answered at once with the press's id, its act runs behind it once, its card reads working from its own state,
and what came of it arrives down the push socket - a failure with its words, a second press doing nothing. A caller that cannot hear a push
(a script, the phone's road, every test before this one) is answered as it always was. Invented people only."""
import asyncio, threading, time
from unittest import mock

import pytest
from fastapi import BackgroundTasks, HTTPException
from fastapi.datastructures import Default, DefaultPlaceholder

from contract.test_agent_job_contract import LinkedIn, OWNER, SRV, World, c
from taskuary import card, guard, railwalk, server, terminal as term

PAGE = {**OWNER, 'Prefer': 'respond-async'}
AT_ONCE = 1.0          # seconds: a bound no slow act fits under (each waits for the test's own release), far over the road's 50 ms


class Slow:
    "An act that runs until the test lets it end: how many times it began, and what it answers (or raises)."
    def __init__(self, out=None): self.began, self.go, self.at, self.out = 0, threading.Event(), threading.Event(), {'ok': True} if out is None else out
    def __call__(self, *a, **k):
        self.began += 1; self.at.set()
        assert self.go.wait(10), 'the test never let the act end'
        if isinstance(self.out, Exception): raise self.out
        return dict(self.out)


def pressed(path, body=None, headers=PAGE):
    t0 = time.monotonic()
    r = c.post(path, headers=headers, json=body or {})
    return r, time.monotonic() - t0


def result(ws, pid):
    while True:
        ev = ws.receive_json()
        if ev.get('type') == 'press' and ev.get('id') == pid: return ev


# every press the log named, with the act its route runs: (path, body, where the act is)
PRESSES = [('/api/reviews/7/decide', {'verb': 'approve'}, (server, 'press_review')),
           ('/api/tasks/7/continue-work', {}, (server, 'continue_task')),
           ('/api/walk/start', {}, (railwalk, 'start')),
           ('/api/walk/next', {}, (railwalk, 'next')),
           ('/api/walk/back', {}, (railwalk, 'back')),
           ('/api/walk/leave', {'key': 'task:7', 'how': 'done'}, (railwalk, 'leave'))]


@pytest.mark.parametrize('path,body,act', PRESSES, ids=[p[0] for p in PRESSES])
def test_a_press_answers_at_once_and_its_result_arrives_by_push(path, body, act, tmp_path):
    w = World(tmp_path / 'taskuary.db')        # a store of its own; continue-work's task is a coding one with nothing to resume
    slow = Slow()
    try:
        if 'continue-work' in path:
            path = f"/api/tasks/{w.s.create_task({'Title': 'Fix the ledger export', 'Kind': 'coding', 'Status': 'open'}, 'owner')}/continue-work"
        with mock.patch.object(*act, slow), c.websocket_connect('/api/events/ws', headers=OWNER) as ws:
            r, took = pressed(path, body)
            assert r.status_code == 202 and r.json()['working'] and took < AT_ONCE, (r.status_code, r.text, took)
            assert slow.at.wait(10) and slow.began == 1 and r.headers['preference-applied'] == 'respond-async'
            pid = r.json()['press']
            assert c.get(f'/api/presses/{pid}', headers=OWNER).status_code == 202, 'still running, and said so'
            slow.go.set()
            ev = result(ws, pid)
            assert ev['status'] == 200 and ev['body'], ev
            kept = c.get(f'/api/presses/{pid}', headers=OWNER)
            assert kept.status_code == 200 and kept.json() == ev['body'], 'a page that missed the push reads the same answer'
    finally: slow.go.set(); w.close()


def test_every_press_route_is_on_the_one_road():
    "No route that is not a read answers by a path of its own: each plain one is the press road's wrapper (server._EncodedRoute)."
    plain = [r for r in server.app.routes if getattr(r, 'methods', None) and not {'GET', 'HEAD'} & r.methods and r.path.startswith('/api')
             and not asyncio.iscoroutinefunction(getattr(r.endpoint, '__wrapped__', r.endpoint))
             and r.status_code is None and isinstance(r.response_class, DefaultPlaceholder)]
    assert len(plain) > 250 and all(asyncio.iscoroutinefunction(r.endpoint) for r in plain), [r.path for r in plain if not asyncio.iscoroutinefunction(r.endpoint)]


def test_an_act_that_is_ready_answers_itself_and_a_caller_that_hears_no_push_waits_for_it():
    with mock.patch.object(server, 'press_review', lambda *a, **k: {'ok': True, 'status': 'approved'}):
        r, _ = pressed('/api/reviews/7/decide', {'verb': 'approve'})
        assert r.status_code == 200 and r.json()['status'] == 'approved' and 'preference-applied' not in r.headers
    slow = Slow({'ok': True, 'status': 'approved'})
    threading.Timer(.3, slow.go.set).start()
    for who in (OWNER, {'X-Taskuary-Token': SRV['agent_token'], 'Prefer': 'respond-async'}):
        with mock.patch.object(server, 'press_review', slow), mock.patch.object(guard, 'denied', lambda *a: None), mock.patch.object(guard, 'unproven', lambda *a: None):
            r, _ = pressed('/api/reviews/7/decide', {'verb': 'approve'}, who)
        assert r.status_code == 200 and r.json()['status'] == 'approved', (who, r.text)


def test_the_same_press_again_while_it_runs_is_that_press_and_runs_nothing():
    slow = Slow()
    with mock.patch.object(server, 'press_review', slow), c.websocket_connect('/api/events/ws', headers=OWNER) as ws:
        first, _ = pressed('/api/reviews/7/decide', {'verb': 'approve'})
        again, took = pressed('/api/reviews/7/decide', {'verb': 'approve'})
        assert again.json()['press'] == first.json()['press'] and slow.began == 1 and took < AT_ONCE
        slow.go.set()
        assert result(ws, first.json()['press'])['status'] == 200 and slow.began == 1


@pytest.mark.parametrize('failed,status,said', [(HTTPException(422, 'The card changed after it was shown.'), 422, 'The card changed'),
                                                (RuntimeError('the network fell over'), 500, 'the network fell over')])
def test_a_press_that_fails_behind_its_answer_says_so_by_push_as_its_request_would_have(failed, status, said):
    slow = Slow(failed)
    with mock.patch.object(server, 'press_review', slow), c.websocket_connect('/api/events/ws', headers=OWNER) as ws:
        pid = pressed('/api/reviews/7/decide', {'verb': 'approve'})[0].json()['press']
        slow.go.set()
        ev = result(ws, pid)
        assert ev['status'] == status and said in ev['body']['detail'], ev
        kept = c.get(f'/api/presses/{pid}', headers=OWNER)
        assert kept.status_code == status and kept.json() == ev['body']


def test_a_press_this_process_never_took_is_said_lost_and_only_to_him():
    "A restart in the middle of an act: its card says what was cut (verdicts.cut_acts); the page still asking after its press is told plainly."
    r = c.get('/api/presses/0123456789abcdef', headers=OWNER)
    assert r.status_code == 410 and r.json()['code'] == 'lost'
    slow = Slow()
    with mock.patch.object(server, 'press_review', slow):
        pid = pressed('/api/reviews/7/decide', {'verb': 'approve'})[0].json()['press']
        try: assert c.get(f'/api/presses/{pid}', headers={'X-Taskuary-Token': SRV['agent_token']}).status_code in (403, 410)
        finally: slow.go.set()


def test_what_an_act_leaves_for_after_its_answer_still_runs_when_the_answer_went_first():
    ran, slow = threading.Event(), Slow()
    def act(task_id: int, background: BackgroundTasks): slow(); background.add_task(ran.set); return {'ok': True}
    route = next(r for r in server.app.routes if getattr(r, 'path', '') == '/api/tasks/{task_id}/resume')
    with mock.patch.object(route.dependant, 'call', server._EncodedRoute('/x', act, methods=['POST'], response_class=Default(server.JSONResponse)).dependant.call):
        r, _ = pressed('/api/tasks/7/resume')
        assert r.status_code == 202 and not ran.is_set()
        slow.go.set()
        assert ran.wait(5)


def test_a_real_card_reads_working_while_its_press_runs_and_posts_once(tmp_path):
    "Locked rule 2 on the road: exactly what was shown, once; the card working from its own state while it runs, then its result."
    w = World(tmp_path / 'taskuary.db')
    gate = threading.Event()
    class Held(LinkedIn):
        def post(self, url, **kw): assert gate.wait(10); return super().post(url, **kw)
    try:
        with mock.patch.dict(term.SESSIONS, {'run1': w.live}, clear=True):
            rid, _ = w.post('linkedin', 'The Northwind ledger portal is live Monday.')
            w.net, p = Held(), w.proposal(rid)
            body = {'verb': 'approve', 'final_text': p['text'], 'shown': p}
            from taskuary import linkedin
            with mock.patch.multiple(linkedin.requests, get=w.net.get, post=w.net.post, put=w.net.put), w.wakes(), \
                    c.websocket_connect('/api/events/ws', headers=OWNER) as ws:
                r, took = pressed(f'/api/reviews/{rid}/decide', body)
                assert r.status_code == 202 and took < AT_ONCE, r.text
                assert card.state_of(w.s.get_review(rid)) == 'pressed', 'the card says its press is under way, from its own state'
                again, _ = pressed(f'/api/reviews/{rid}/decide', body)
                assert again.json()['press'] == r.json()['press']
                gate.set()
                ev = result(ws, r.json()['press'])
                assert ev['status'] == 200 and ev['body']['ok'] and ev['body']['status'] == 'approved', ev
                assert card.state_of(w.s.get_review(rid)) == 'done' and ev['body']['view'] and w.net.posted == ['The Northwind ledger portal is live Monday.']
                late, _ = pressed(f'/api/reviews/{rid}/decide', body)
                assert late.status_code == 200 and late.json().get('already') and len(w.net.posted) == 1, 'pressed again: nothing more leaves'
    finally: gate.set(); w.close()
