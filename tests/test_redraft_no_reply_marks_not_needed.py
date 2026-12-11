"""A colleague answers the question on the thread while a reply draft waits: the redraft's NO REPLY puts the draft down as not needed -
closed unsent, kept under Not sent with its words (the owner, 2026-11-09: no card, no Send for a reply nobody owes) - instead of leaving it
"ready to send"."""
import os, tempfile
from unittest import mock

import pytest

from taskuary import learning
from taskuary.store import MemoryStore, SQLiteStore
from tests.test_review_delivery_safety import make_review, BODY


@pytest.fixture
def s():
    v = MemoryStore(); yield v; v.close()


def test_a_draft_marked_under_the_old_rule_is_retired_when_the_store_opens():
    # one marked Not needed before 2026-11-09 still sat pending with Send under it: it goes where a withdrawn draft goes
    fn = os.path.join(tempfile.mkdtemp(), 'old.db')
    s = SQLiteStore(fn); tid, mid, rid = make_review(s)
    s._exec("UPDATE review SET NotNeeded='Gail answered it' WHERE ReviewId=?", (rid,)); s.close()
    s = SQLiteStore(fn)
    rv = s.get_review(rid)
    assert (rv['Status'], rv['DecideNote'], rv['DraftText']) == ('closed_unsent', 'withdrawn - Gail answered it', BODY)
    s.close()


def test_the_reply_his_own_answer_greyed_is_the_one_not_needed_retires(s):
    """Walk 11: he answered the sender outside the app; his mail set the waiting draft aside as its agent heard it, and the agent's
    reply_not_needed was told "no reply is waiting on this task" - it told him so, over the greyed letter still standing there."""
    from taskuary import proposals, verdicts
    tid, mid, rid = make_review(s)
    assert s.decide_review(rid, 'superseded', None, 'taskuary', note=proposals.SET_ASIDE)
    out = verdicts.not_needed(s, tid, 'you told Erin yourself to hold off until Friday', 'agent')
    rv = s.get_review(rid)
    assert out == {'ok': True, 'review_id': rid}, out
    assert rv['Status'] == 'closed_unsent' and rv['DecideNote'].startswith('withdrawn - ') and rv['DraftText'] == BODY
