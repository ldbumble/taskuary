"""A PRESS IS ANSWERED BY ITS OWN REQUEST, WITH ITS CARD'S ROW (the plan check, 2026-12-10: a third press road answered 202 `working` after
50 ms and kept what came of it in a memory map, read by push or a poll of the press's id - a result no restart kept, and a page left on
`unknown`). Through the real routes: every press answers itself; the card's press carries the card's chat row and its task's rows rev; one
whose act leaves the computer is answered as its row reads running (his page asks: `Prefer: respond-async`), and what came of it is that
row - stored, pushed, served by the normal read - a second press doing nothing. Invented people only."""
import threading, time
from unittest import mock

from contract.test_agent_job_contract import LinkedIn, OWNER, World, c
from taskuary import card, cardrow, chatlog, railwalk, server, terminal as term

PAGE = {**OWNER, 'Prefer': 'respond-async'}
AT_ONCE = 1.0          # seconds: a bound no held act fits under (it waits for the test's own release)


def pressed(path, body=None, headers=PAGE):
    t0 = time.monotonic()
    r = c.post(path, headers=headers, json=body or {})
    return r, time.monotonic() - t0


def until(what, secs=10):
    end = time.monotonic() + secs
    while time.monotonic() < end:
        if (got := what()): return got
        time.sleep(.02)


def test_no_press_is_answered_with_an_id_to_ask_about_later():
    "The third road is gone: nothing answers 202 with a press's id, and there is no door that reads one."
    assert not hasattr(server, 'pressroad') and c.get('/api/presses/0123456789abcdef', headers=OWNER).status_code == 404
    with mock.patch.object(railwalk, 'next', lambda *a, **k: {'ok': True, 'at': None}):
        r, _ = pressed('/api/walk/next')
    assert r.status_code == 200 and 'press' not in r.json() and 'preference-applied' not in r.headers, r.text


def test_a_press_answers_with_its_cards_row_and_its_tasks_rows_rev(tmp_path):
    w = World(tmp_path / 'taskuary.db')
    try:
        with mock.patch.dict(term.SESSIONS, {'run1': w.live}, clear=True):
            rid, _ = w.post('linkedin', 'The Northwind ledger portal is live Monday.')
            for headers in (OWNER, PAGE):
                r, _ = pressed(f'/api/reviews/{rid}/decide', {'verb': 'reject'}, headers)
                out = r.json()
                assert r.status_code == 200 and out['view']['state'] == card.state_of(w.s.get_review(rid)), out
                assert out['row']['review'] == rid and out['row']['task'] == w.tid and out['row']['n'][1] > 0, out
    finally: w.close()


def test_a_real_card_reads_working_while_its_press_runs_and_its_result_is_its_stored_row(tmp_path):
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
            with mock.patch.multiple(linkedin.requests, get=w.net.get, post=w.net.post, put=w.net.put), w.wakes():
                r, took = pressed(f'/api/reviews/{rid}/decide', body)
                out = r.json()
                assert r.status_code == 200 and out['working'] and not out['ok'] and took < AT_ONCE, (r.text, took)
                assert out['view']['state'] == 'pressed' == card.state_of(w.s.get_review(rid)), 'the answer is the card as it reads now: running'
                assert out['row']['review'] == rid and 'press' not in out and r.headers['preference-applied'] == 'respond-async'
                again, took = pressed(f'/api/reviews/{rid}/decide', body)
                assert not again.json()['ok'] and again.json()['view']['state'] == 'pressed' and took < AT_ONCE and not w.net.posted, 'pressed again while it runs: nothing more'
                gate.set()
                assert until(lambda: card.state_of(w.s.get_review(rid)) == 'done'), 'what came of it is written on the card, by the act itself'
                assert w.net.posted == ['The Northwind ledger portal is live Monday.']
                # ...and read as every card is: no id of a press, nothing this process alone remembers
                stored = until(lambda: (x := chatlog._item(cardrow.row(w.s, w.tid, rid)))['status'] == 'approved' and x)
                assert stored, 'the settled row is stored'
                assert [x['Status'] for x in w.chat()['cards'] if x['ReviewId'] == rid] == ['approved'], 'and the chat\'s own read serves it'
                late, _ = pressed(f'/api/reviews/{rid}/decide', body)
                assert late.status_code == 200 and late.json().get('already') and len(w.net.posted) == 1, 'pressed again: nothing more leaves'
    finally: gate.set(); w.close()


def test_a_press_that_breaks_behind_its_answer_is_kept_on_its_card_never_left_working(tmp_path):
    """Locked rule 2: a failed execution stays on its card, with the way past it. The act raised outside its own failure road after the page
    was answered `working`: it was only logged, and the card read "working" on his page for good."""
    w = World(tmp_path / 'taskuary.db')
    gate = threading.Event()
    def broke(*a, **k): assert gate.wait(10); raise RuntimeError('the disk is full')
    try:
        with mock.patch.dict(term.SESSIONS, {'run1': w.live}, clear=True):
            rid, _ = w.post('linkedin', 'The Northwind ledger portal is live Monday.')
            p = w.proposal(rid)
            from taskuary import linkedin, proposals
            with mock.patch.multiple(linkedin.requests, get=w.net.get, post=w.net.post, put=w.net.put), w.wakes(), mock.patch.object(proposals, 'receipt', broke):
                r, took = pressed(f'/api/reviews/{rid}/decide', {'verb': 'approve', 'final_text': p['text'], 'shown': p})
                assert r.json()['working'] and r.json()['view']['state'] == 'pressed' and took < AT_ONCE, (r.text, took)
                gate.set()
                rv = until(lambda: (x := w.s.get_review(rid)) and card.press_failed(x) and x)
                assert rv, 'the failure is written on the card'
                v = card.view(w.s, rv)
                assert v['state'] != 'pressed' and 'the disk is full' in v['error'], v
                assert [(x['Status'], 'the disk is full' in str(x.get('ActError'))) for x in w.chat()['cards'] if x['ReviewId'] == rid] == [('pending', True)], "and the chat's own read serves it"
    finally: gate.set(); w.close()


def test_a_caller_that_reads_no_rows_is_answered_when_its_act_has_ended(tmp_path):
    "A script, the phone's road, every test before this one: no `Prefer`, so the press's own answer is what came of it."
    w = World(tmp_path / 'taskuary.db')
    try:
        with mock.patch.dict(term.SESSIONS, {'run1': w.live}, clear=True):
            rid, _ = w.post('linkedin', 'The Northwind ledger portal is live Monday.')
            p = w.proposal(rid)
            from taskuary import linkedin
            with mock.patch.multiple(linkedin.requests, get=w.net.get, post=w.net.post, put=w.net.put), w.wakes():
                r, _ = pressed(f'/api/reviews/{rid}/decide', {'verb': 'approve', 'final_text': p['text'], 'shown': p}, OWNER)
            out = r.json()
            assert out['ok'] and out['status'] == 'approved' and out['view']['state'] == 'done' and out['row']['status'] == 'approved', out
    finally: w.close()
