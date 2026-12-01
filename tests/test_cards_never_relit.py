"""A CARD THAT IS OVER IS NEVER LIT AGAIN (the owner, 2026-11-30: "never have action card open after we moved on.." / "it's not reposted. You
can never even relight an action card once we are past it by next turn.." / "Please make sure this never ever changes").

Held three ways, beside the locked contract (tests/contract/test_cards_stay_contract.py): the database refuses the write (store's trigger),
no code holds a road that would make it (the source, read here), and the agent's tools offer none. What still applies is a new card the
agent raises itself. Invented people (Alex Doyle, northwind.example)."""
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


def test_no_road_of_code_brings_a_card_back():
    """The roads that did are gone - the agent's keep_card, cardqueue.keep and its records, the question's stepped-back cards that stood again
    at his answer - and nothing names them again."""
    gone = re.compile(r"\b(keep_card|stepped_back|again_of|is_again|comes_back)\b|cardqueue\.keep\b")
    hits = [f'{f.name}:{i}' for f, t in _code() for i, l in enumerate(t.splitlines(), 1) if gone.search(l)]
    assert not hits, hits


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


def test_the_agent_is_offered_no_tool_that_brings_a_card_back():
    from taskuary import agenttools
    assert 'keep_card' not in agenttools.TOOLS and not any('keep_card' in str(v[1]) for v in agenttools.TOOLS.values())


from tests.contract.test_cards_stay_contract import w, cards, SHAPES  # noqa: F401  (the contract's world, its cards in every shape)


def test_a_card_his_line_greyed_is_still_told_after_the_turn_it_began_ends_a_second_later(w, cards):
    # CI, 2026-11-30: his line greyed the card, the turn answered in the NEXT second, and the agent's screen dropped the greyed card -
    # the window ran from the last answer alone, so it held only when the two fell in one second
    import time
    from taskuary import cardqueue
    w.read(); w.types('First something else - then we redo these.', 'l-redo')
    time.sleep(1.1); w.post(text='Something else entirely.'); w.says('That is set up.')
    assert 'Greyed for good' in cardqueue.screen(w.s, w.tid)
