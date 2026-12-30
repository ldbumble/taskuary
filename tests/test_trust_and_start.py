"""A start refused for a stranger has one way on: Trust and start (the owner, 2026-10-22: "if i hit start it should just say not
trusted sender ... if i hit go then it should start anyway"). The refusal used to offer Try again - refused the same way - and name
another coding tool to switch to. Now the chip is the same proposal told to vouch first, and the runner vouches before it starts."""
import json
from unittest import mock

import pytest

from taskuary import concierge, operations, server
from tests.test_chat_proposals import store


def _refused(s):
    tid = s.create_task({'Title': 'Look at the new user setup', 'Kind': 'coding', 'Status': 'open'}, 'router')
    op = operations.propose(s, 'agent.continue', tid, {})
    # ...the refusal as the start raised it (origin.Refusal, re-raised as the door's 409): its KIND rides on the op, read off the type - the
    # way on was found by searching the sentence for "stranger's task", and a reworded sentence would have offered Try again
    from fastapi import HTTPException
    from taskuary import failures, origin
    try:
        try: raise origin.Refusal('this AI cannot be kept to only reading their words, so it does not start')
        except origin.Refusal as e: raise HTTPException(409, str(e))
    except HTTPException as e: c = failures.classify(e, act='agent.continue')
    s.update_operation(op['id'], {'Status': 'error', 'Error': c['sentence'], 'OutcomeJson': json.dumps(failures.outcome(c))})
    return tid, operations.get(s, op['id'])


def test_a_start_refused_for_a_stranger_offers_trust_and_start_not_try_again():
    s = store(); tid, op = _refused(s)
    chips = concierge.recover(s, op)['chips']
    assert chips[0]['label'] == 'Trust and start' and chips[0]['verb'] == 'revise' and chips[0]['params']['trust'] is True
    assert 'retry' not in [c['verb'] for c in chips]


def test_a_start_told_to_trust_vouches_for_the_task_before_it_runs():
    s = store(); tid, op = _refused(s)
    run = lambda **p: server._run_kind({**op, 'kind': 'task.comment', 'params': {'text': 'go', 'trust': True, **p}}, None)
    with mock.patch.object(server, 'store', s), mock.patch('taskuary.origin.raise_to') as vouch:
        with pytest.raises(ValueError, match='nobody was trusted'): run()            # ...a press that names nobody's words trusts nobody
        vouch.assert_not_called(); run(trust_seen='abc')
    vouch.assert_called_once_with(s, tid, 'trusted', server.ACTOR, 'abc', None)


def _pressed(state, at_work=False):
    """Trust on a batch whose agent rests with its session still open and everything on it already heard - one item gone back for another look
    or none. -> (what the press answers, what its agent was handed)."""
    from taskuary import batch, general, ingest, origin
    s = store(); tid = s.create_task({'Title': '2 pull requests on northwind/portal', 'Kind': 'coding', 'Status': 'in_progress'}, 'router')
    its = [{'Place': 1, 'Title': '#7 fix the totals', 'State': 'needs_you'}, {'Place': 2, 'Title': '#9 read later pages', 'State': state}]
    with mock.patch.object(server, 'store', s), mock.patch.object(origin, 'of_task', return_value=('trusted', '')), \
         mock.patch.object(ingest, 'hand_unheard', return_value=''), mock.patch.object(ingest, 'live_agent', return_value='coding'), \
         mock.patch('taskuary.taskstate.at_work', return_value=at_work), mock.patch.object(s, 'batch_items', return_value=its), \
         mock.patch.object(batch, 'brief_file', return_value='brief.md'), mock.patch.object(general, 'event_in', return_value='told') as told:
        return server._trust_start(tid, True, 'Quinn Hale'), [c.args[2] for c in told.call_args_list]


def test_trust_hands_an_agent_at_rest_the_items_still_to_review():
    # the owner's live app, 2026-12-26: 7 of 8 reviewed, Trust pressed, "Preparing a reply" - and no turn ever began
    (how, said), told = _pressed('waiting')
    assert how == 'handed' and not said and len(told) == 1 and '(2) #9 read later pages' in told[0] and '#7' not in told[0]


def test_trust_with_nothing_left_says_so_and_never_that_a_resting_agent_is_at_work():
    (how, said), told = _pressed('needs_you')
    assert how == '' and 'Nothing on this task was waiting' in said and not told


def test_trust_leaves_an_agent_at_work_to_its_turn():
    (how, said), told = _pressed('waiting', at_work=True)
    assert how == 'already' and not said and not told
