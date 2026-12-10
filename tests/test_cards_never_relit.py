"""A CARD THAT IS OVER IS NEVER LIT AGAIN (the owner, 2026-11-30: "never have action card open after we moved on.." / "it's not reposted. You
can never even relight an action card once we are past it by next turn.." / "Please make sure this never ever changes").

Held two ways, beside the locked contract (tests/contract/test_cards_stay_contract.py): the database refuses the write (store's trigger),
and no SQL of Taskuary's writes a card back to waiting but the store's own two roads (the source, read here). What still applies is a new
card the agent raises itself. Invented people (Alex Doyle, northwind.example)."""
import ast, json, re
from pathlib import Path

import pytest

from taskuary.store import MemoryStore, NEVER_RELIT_SAID

PKG = Path(__file__).resolve().parent.parent / 'taskuary'
SETTLED = ('superseded', 'approved', 'edited', 'rejected', 'closed_unsent', 'sent', 'failed')


def card(s, status='pending'):
    tid = s.create_task({'Title': 'Posts about the ledger portal', 'Kind': 'general', 'Status': 'open', 'OriginBase': 'owner'}, 'owner')
    rid = s.add_review({'TaskId': tid, 'Kind': 'action', 'Status': 'pending', 'DraftText': json.dumps({'action': 'run_tool', 'text': 'The portal is live.'})})
    if status != 'pending': s._exec('UPDATE review SET Status=? WHERE ReviewId=?', (status, rid))
    return rid


@pytest.mark.parametrize('status', SETTLED)
def test_the_database_refuses_to_light_a_settled_card_again(status):
    s = MemoryStore(); rid = card(s, status)
    for back in ('pending', 'held'):
        with pytest.raises(Exception, match=NEVER_RELIT_SAID):
            s._exec('UPDATE review SET Status=? WHERE ReviewId=?', (back, rid))
        assert s.get_review(rid)['Status'] == status


def test_only_a_held_back_card_and_his_one_try_again_of_a_failed_press_wait_again():
    s = MemoryStore(); rid = card(s, 'held')
    s.unhold_review(rid); assert s.get_review(rid)['Status'] == 'pending', 'held back, never shown: it comes to stand'
    rid = card(s)
    s.review_act_failed(rid, 'the site refused', 'owner', retry=True); s._exec("UPDATE review SET Status='superseded' WHERE ReviewId=?", (rid,))
    assert s.review_try_again(rid) and s.get_review(rid)['Status'] == 'pending', 'his own Try again on the card whose press failed'
    s._exec("UPDATE review SET Status='superseded' WHERE ReviewId=?", (rid,))
    assert not s.review_try_again(rid), 'once'


def _code():
    for f in sorted(PKG.rglob('*.py')):
        yield f, f.read_text(encoding='utf-8')


def test_no_code_writes_a_card_back_to_waiting():
    """No SQL of Taskuary's moves a review's Status to 'pending' but the store's own two (a held-back card shown, his Try again), and no call
    decides a review 'pending'."""
    sql, back = re.compile(r"UPDATE\s+review\s+SET(.*?)(?:\bWHERE\b|$)", re.I | re.S), re.compile(r"(?:^|,)\s*Status\s*=\s*'pending'", re.I)
    sets = lambda v: any(back.search(m[1]) for m in sql.finditer(v))
    found = []
    for f, t in _code():
        tree = ast.parse(t)
        for fn in ast.walk(tree):
            if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)): continue
            for n in ast.walk(fn):
                if isinstance(n, ast.Constant) and isinstance(n.value, str) and sets(n.value): found.append(f'{f.name}:{fn.name}')
                if (isinstance(n, ast.Call) and getattr(n.func, 'attr', '') == 'decide_review' and len(n.args) > 1
                        and isinstance(n.args[1], ast.Constant) and n.args[1].value in ('pending', 'held')): found.append(f'{f.name}:{fn.name} decide_review')
    assert sorted(set(found)) == ['store.py:review_try_again', 'store.py:unhold_review'], sorted(set(found))


from tests.contract.test_cards_stay_contract import w, cards, SHAPES  # noqa: F401  (the contract's world, its cards in every shape)


def test_a_card_his_line_greyed_is_still_told_after_the_turn_it_began_ends_a_second_later(w, cards):
    # CI, 2026-11-30: his line greyed the card, the turn answered in the NEXT second, and the agent's screen dropped the greyed card -
    # the window ran from the last answer alone, so it held only when the two fell in one second
    import time
    from taskuary import cardqueue
    w.read(); w.types('First something else - then we redo these.', 'l-redo')
    time.sleep(1.1)      # the sleep is the point: stamps are whole seconds, and the answer must fall in the next one
    w.post(text='Something else entirely.'); w.says('That is set up.')
    assert "'state': 'set_aside'" in '\n'.join(map(str, cardqueue.cards(w.s, w.tid)))


# A SETTLED CARD IS WRITTEN ONCE, WHERE IT STOOD (the owner, 2026-12-02: "Once we are past cards old cards mean nothing. we don't need status..
# once the next turn goes or it's clicked it's settled" / "we can have visuals yes but otherwise straight transcripts"): its view goes into the
# chat's own row as it settles (card.settle), and every read after draws it as stored - only the card still waiting is worked out live.
from tests.contract.test_cards_stay_contract import OWNER, c  # noqa: E402


def _views(got) -> dict:
    return {k['review']: k.get('view') for x in got['items'] for k in ([x] if x['kind'] == 'card' else x.get('cards') or [])}


def _asks(w, words) -> int:
    "His line, and the turn it begins: what the agent raises next is raised in that turn. -> how many cards the task held before."
    had = w.s._one('SELECT COUNT(*) AS n FROM review')['n']
    w.types(words, f'l-ask-{had}'); return had


def _dismissed(w, n):
    "`n` separate cards, each raised by its own call and dismissed by his press, one after another (each the next in line once the last is)."
    had = _asks(w, 'Post the portal notes.')
    rids = [w.post(text=f'Portal note {had + i}.') for i in range(n)]; w.says('They are set up.')
    for rid in rids: w.read(); w.press(rid, 'reject')
    assert all(w.s.get_review(r)['Status'] == 'rejected' for r in rids)
    return rids


def test_a_settled_card_is_drawn_as_it_settled_whatever_its_row_says_after(w):
    a = w.post(); w.says('Set up for your press.'); w.read()
    assert w.press(a)['ok']
    was = _views(w.read())[a]
    assert was['state'] == 'done' and was['mark'] == 'approved'
    w.s._exec("UPDATE review SET Status='superseded', ActError='the site refused it', DecideNote='failed' WHERE ReviewId=?", (a,))
    assert _views(w.read())[a] == was, 'a card that is over is drawn as it settled, never worked out again'
    # ...its review as it settled rides on its own card in the chat (one transcript, pass 1); the task read sends it no second time
    card = next(k for x in w.read()['items'] for k in ([x] if x['kind'] == 'card' else x.get('cards') or []) if k.get('review') == a)
    assert card['view'] == was and card['row']['ReviewId'] == a, 'the chat card carries it'
    assert card['row']['Status'] != 'superseded' and not card['row'].get('ActError'), 'as it settled - its View - never its review read again'
    assert a not in [r['ReviewId'] for r in c.get(f'/api/tasks/{w.tid}', headers=OWNER).json()['reviews']], 'never sent twice'
    body = json.loads(w.s._one('SELECT Body FROM chatlog WHERE TaskId=? AND Key=?', (w.tid, f'r:{a}'))['Body'])
    assert not {'decided', 'was', 'status', 'step'} & set(body), f'how it settled is its View alone, never a copy in its body: {body}'


def test_opening_a_task_reads_no_row_per_settled_card(w, monkeypatch):
    from taskuary import chatlog
    from tests.processing.test_cold_rail_after_restart import _traced
    def count():
        chatlog.settled(10); w.read()                 # ...settled and drawn once; the open counted is the next
        reads = _traced(w.s, monkeypatch); w.read(); n = len(reads)
        for cx in (w.s.cx, w.s._rail_cx, *w.s._readers):
            if cx is not None: cx.set_trace_callback(None)
        return n
    _dismissed(w, 2); two = count()
    _dismissed(w, 18); twenty = count()
    assert twenty - two < 12, f'twenty settled cards ran {twenty} statements, two {two}'


def test_the_card_that_waits_is_live_and_its_press_works_beside_settled_ones(w):
    _dismissed(w, 3)
    _asks(w, 'Now the launch post.'); a = w.post(text='The ledger portal is live.'); w.says('Set up for your press.')
    v = _views(w.read())[a]
    assert v['state'] == 'pending' and v['waits'] and v['lit']
    assert w.press(a)['ok'] and _views(w.read())[a]['mark'] == 'approved'


def test_a_restart_keeps_every_settled_card_as_it_was_drawn(w, tmp_path):
    from unittest import mock
    from taskuary import server
    from taskuary.store import SQLiteStore
    rids = _dismissed(w, 3)
    _asks(w, 'Now the launch post.'); a = w.post(); w.says('Set up for your press.')
    before = w.read()
    w._on.stop(); w.s.close()
    w.s = SQLiteStore(str(tmp_path / 'taskuary.db')); w._on = mock.patch.object(server, 'store', w.s); w._on.start()
    after = w.read()
    assert [x['id'] for x in after['items']] == [x['id'] for x in before['items']]
    assert {k: v for k, v in _views(after).items() if k in rids} == {k: v for k, v in _views(before).items() if k in rids}
    assert _views(after)[a]['waits'] and w.press(a)['ok'], 'the card that waited still waits, and its press works'


def test_a_failed_post_is_over_once_the_chat_moves_past_it_and_its_going_up_after_is_a_new_line(w):
    """The shape of a post handed to its agent for the site: its turn ended unfinished (cardqueue.unfinished - failed, Try again lit), and the
    agent's next look found it up (the posted writer, cardqueue.went_up). Live while he may still Try again - one read, never lit again; over
    once his line moves the chat past it, failed with its error; and its going up after is a new line at the chat's foot - the owner,
    2026-12-03: "the chat is a straight transcript", the settled card never written again."""
    from taskuary import cardqueue, chatlog
    from taskuary.proposals import FAILED_NOTE
    a = w.post(); w.says('Set up for your press.'); w.read()
    w.s.review_act_failed(a, 'the agent stopped without finishing it', 'owner', retry=True)          # ...his press, handed on, ended undone
    w.s._exec("UPDATE review SET Status='superseded', DecideNote=? WHERE ReviewId=?", (FAILED_NOTE, a)); w.s._review_changed(a); chatlog.settled(10)
    kept = lambda: w.s._one('SELECT View FROM chatlog WHERE TaskId=? AND Key=?', (w.tid, f'r:{a}'))['View']
    assert _views(w.read())[a]['state'] == 'failed' and kept() is None, 'a failed press he may still Try again is live'
    _asks(w, 'Leave it for now.'); was = _views(w.read())[a]
    assert kept() and was['state'] == 'failed' and 'without finishing' in was['error'], 'the chat went on past it: over, failed, with its error'
    assert cardqueue.went_up(w.s, w.s.get_review(a), url='https://social.example/p/1'); chatlog.settled(10)
    got = w.read()
    assert _views(got)[a] == was, 'the settled card is drawn as it settled, for good'
    assert got['items'][-1]['kind'] == 'note' and 'https://social.example/p/1' in got['items'][-1]['text'], 'its going up is a new line at the foot'
    assert w.s._one('SELECT COUNT(*) AS n FROM kept WHERE ReviewId=?', (a,))['n'] == 1


def test_a_post_that_goes_up_is_said_once_whenever_the_chats_worker_settles_its_card(w, monkeypatch):
    """The code judge, 2026-12-03: went_up wrote the post's result, the chat's worker settled its card on that write (drawn posted), and only
    then was the card read as over - so a second line said it again; read before the worker ran, none. Over before the write: one line, on
    the card none; over by the write: on the card, no line - whichever beat the worker runs on."""
    from taskuary import cardqueue, chatlog
    a = w.post(); w.says('Set up for your press.'); w.read()
    p = json.loads(w.s.get_review(a)['DraftText'])
    w.s._exec("UPDATE review SET Status='approved', DecidedAt=datetime('now'), FinalText=? WHERE ReviewId=?", (json.dumps({**p, 'result': {'browser': True, 'told': 1}}), a))
    w.s._review_changed(a); chatlog.settled(10)
    monkeypatch.setattr(chatlog, 'advance_soon', lambda st, t, whole=False: chatlog.advance(st, t))     # ...the worker at its quickest: on the write itself
    assert cardqueue.went_up(w.s, w.s.get_review(a), url='https://social.example/p/2')
    assert w.s._one('SELECT View FROM chatlog WHERE TaskId=? AND Key=?', (w.tid, f'r:{a}'))['View'], 'over by the write: settled posted'
    assert not w.s._one('SELECT 1 AS x FROM chatlog WHERE TaskId=? AND Key=?', (w.tid, f'n:went{a}')), 'said on its card, never a line again'


def test_a_second_pass_never_runs_beside_the_one_at_work_and_the_one_at_work_goes_once_more(w, monkeypatch):
    import threading
    from taskuary import chatlog
    went, gate, at = [], threading.Event(), [0]
    def slow(store, tid):
        at[0] += 1; assert at[0] == 1, 'two passes side by side'
        went.append(1); gate.wait(5) if len(went) == 1 else None; at[0] -= 1
    monkeypatch.setattr(chatlog, '_advance', slow)
    th = threading.Thread(target=chatlog.advance, args=(w.s, w.tid)); th.start()
    from tests.waiting import until
    assert until(lambda: went)
    other = threading.Thread(target=chatlog.advance, args=(w.s, w.tid)); other.start()
    assert until(lambda: chatlog._ADVANCING[(id(w.s), int(w.tid))][0]), 'the second caller marks the pass at work to go once more'
    gate.set(); th.join(5); other.join(5)
    assert len(went) == 2 and not chatlog._ADVANCING, 'the caller that came during it marked it to go once more, and nothing is left behind'


def test_a_card_settled_before_its_view_was_kept_is_drawn_as_it_settled_and_kept_by_the_next_pass(w):
    """A task from an older build: its settled cards carry no view. An open draws each as it settled and writes nothing (the owner, 2026-12-09:
    "no need to reload or check the task"); the log's next pass, which a write to the task queues, keeps each, once; then nothing moves."""
    from taskuary import chatlog
    rids = _dismissed(w, 3); want = _views(w.read())
    w.s._exec("UPDATE chatlog SET View=NULL WHERE TaskId=? AND Kind='card'", (w.tid,)); w.s._exec('DELETE FROM kept WHERE TaskId=?', (w.tid,))
    kept = lambda: w.s._one("SELECT COUNT(*) AS n FROM chatlog WHERE TaskId=? AND Kind='card' AND View IS NOT NULL", (w.tid,))['n']
    assert _views(w.read()) == want and kept() == 0, 'an open draws them as they settled, and writes nothing'
    chatlog.advance_soon(w.s, w.tid); assert chatlog.settled()
    assert kept() == len(rids), 'each settled card kept again, once'
    assert _views(w.read()) == want
    rev = w.s._one('SELECT Rev FROM chatlog_task WHERE TaskId=?', (w.tid,))['Rev']
    chatlog.advance_soon(w.s, w.tid); assert chatlog.settled(); w.read()
    assert w.s._one('SELECT Rev FROM chatlog_task WHERE TaskId=?', (w.tid,))['Rev'] == rev, 'a second pass and an open write nothing'
