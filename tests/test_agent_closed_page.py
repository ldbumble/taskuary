"""The task page says who closed a task and why (the owner, 2026-10-21: "when an agent closes a task and no close out is needed, I
have no idea what the agent did and why it closed"). No agent closes one any more (2026-12-12): its last words are its answer.

The page on the table has no list row, so it read the task's state from nothing: the agent's own close looked like "stopped
and saved", and the page opened on Close out with advice for an open task. The detail now carries the list's State and a
one-line reason."""

import pytest

from taskuary import general, server, taskstate
from taskuary.store import MemoryStore
from taskuary.testing import Factory

ANSWER = 'The nightly run in org/app failed on a missing DEPLOY_KEY secret. I re-added it and the re-run passed.'


@pytest.fixture
def s(monkeypatch):
    s = MemoryStore(); monkeypatch.setattr(server, 'store', s)
    return s


def worked(s):
    """A general task from a scheduled run's failure notice, the agent's answer in its chat - nobody to answer back."""
    tid = Factory(s).task(title='Check the failed nightly run', kind='general', status='in_progress', source='report')
    Factory(s).message(tid, channel='report', Subject='Nightly run failed - org/app', FromName='Nightly report')
    s.add_comment(tid, 'owner', general.USER_TYPE, 'Check why the nightly run failed.')
    s.add_comment(tid, 'assistant', general.ASSISTANT_TYPE, ANSWER)
    return tid


def test_a_task_the_owner_closed_carries_no_agent_reason(s):
    tid = worked(s)
    s.update_task(tid, {'Status': 'done'}, 'owner')
    d = server.task_detail(tid)
    assert d['state'] == 'closed' and d['closedWhy'] is None


def test_an_open_task_has_no_reason_line(s):
    tid = worked(s)
    assert taskstate.closed_why(s, s.get_task(tid)) is None
