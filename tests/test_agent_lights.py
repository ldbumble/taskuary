"""THE AGENT PICKS THE LIT BUTTON (the owner, 2026-11-08). On a task an agent works the light is read off the agent's own latest turn - the
Send of a card it set up (never one whose channel is not connected), Mark done where it said nothing is left, else nothing - and no model
reads it. The bar has no Reply or Hand it to a person while an AI is connected: the agent does those from the chat. A wake starts one turn per answer. Invented Northwind people only (CLAUDE.md)."""
import json
from unittest import mock

from taskuary import capabilities, concierge, general, selfclose, rulebook
from taskuary.store import MemoryStore


def agent_task(s, summary=None):
    tid = s.create_task({'Title': 'Post the safety numbers', 'Kind': 'general', 'Status': 'in_progress'}, 't')
    s.add_comment(tid, 'assistant', general.ASSISTANT_TYPE, 'Wrote the post.')
    return tid


def lit(s, tid):
    def no_model(*a, **kw): raise AssertionError('no model reads an agent task')
    return rulebook.decide(s, f'task:{tid}')


def test_a_turn_that_leaves_nothing_said_lights_nothing():
    s = MemoryStore(); tid = agent_task(s, {'about': 'Erin asked', 'did': 'Looked it up', 'on_you': []})
    assert lit(s, tid)['verb'] is None


def test_a_post_whose_network_is_not_connected_lights_nothing():
    s = MemoryStore(); tid = agent_task(s, {'about': 'a post', 'did': 'Wrote the post'})
    s.add_review({'TaskId': tid, 'Kind': 'action', 'Status': 'pending', 'Reason': 'a LinkedIn post',
                  'DraftText': json.dumps({'action': 'run_tool', 'type': 'linkedin_post', 'text': 'A year without a lost-time injury.'})})
    assert lit(s, tid)['verb'] is None
    with mock.patch('taskuary.outbound.connect_fix', return_value=None):
        assert lit(s, tid)['verb'] in ('approve', 'send_close'), 'connected, its Send is the move'


def test_with_an_ai_the_row_has_no_reply_or_hand_off_and_without_one_it_does():
    s = MemoryStore()
    mid = s.add_message({'ExternalId': 'e1', 'Channel': 'email', 'Subject': 'Invoice', 'FromName': 'Gail Moreno', 'FromEmail': 'gail@northwind.example',
                         'BodyText': 'Can you check it?', 'Status': 'routed'})
    tid = s.create_task({'Title': 'Check the invoice', 'Kind': 'reply', 'Status': 'open'}, 'router'); s.attach_message(mid, tid)
    it = {'kind': 'task', 'tid': tid, 'mid': mid, 'key': f'task:{tid}', 'channel': 'email'}
    verbs = lambda: {b['verb'] for b in concierge.row_buttons(s, it)}
    with mock.patch.object(capabilities, 'has_ai', return_value=False): assert {'reply', 'forward'} <= verbs()
    with mock.patch.object(capabilities, 'has_ai', return_value=True): assert not {'reply', 'forward'} & verbs()


def test_a_wake_starts_one_turn_per_answer():
    s = MemoryStore(); tid = agent_task(s, {'about': 'a', 'did': 'Drafted the forward to Ray'})
    with mock.patch.object(general, 'start_session') as go, mock.patch.object(general.threading, 'Thread') as th:
        th.side_effect = lambda target, **kw: mock.Mock(start=target)
        assert general.follow_up(s, tid) and go.return_value.send_prompt.call_args.kwargs['as_owner'] is False
        assert not general.follow_up(s, tid), 'once per turn'


def test_a_turn_cut_twice_before_any_answer_is_woken_by_each_cards_press():
    """The black-box spec, 2026-12-10: a restart took the agent's first turn at its card, his press woke it (follow_up's `cut`) - and the mark
    of that wake stood for the task until an answer came. A turn cut again under its next card (or the next store's task of that number, in
    one process) was then woken by no press at all: "turn 1 never started"."""
    s = MemoryStore(); tid = s.create_task({'Title': 'Tell Paula the launch moved', 'Kind': 'general', 'Status': 'in_progress'}, 'owner')
    with mock.patch.object(general, 'start_session') as go, mock.patch.object(general.threading, 'Thread') as th:
        th.side_effect = lambda target, **kw: mock.Mock(start=target)
        assert not general.follow_up(s, tid), 'no answer and no cut turn: nothing to carry on'
        assert general.follow_up(s, tid, cut=True) and go.return_value.send_prompt.call_count == 1
        assert general.follow_up(s, tid, cut=True) and go.return_value.send_prompt.call_count == 2, 'its turn over with no answer, the next press wakes it again'


def test_an_agents_email_draft_with_no_mailbox_lights_nothing():
    """A bare review row has no Channel: the mail it answers says it is email, and no mailbox is connected - the card says Connect email."""
    s = MemoryStore(); tid = agent_task(s, {'about': 'Erin asked', 'did': 'Drafted the answer'})
    mid = s.add_message({'ExternalId': 'e2', 'Channel': 'email', 'Subject': 'Overtime', 'FromName': 'Erin Blake', 'FromEmail': 'erin@northwind.example',
                         'BodyText': 'September overtime?', 'Status': 'routed', 'TaskId': tid})
    s.add_review({'TaskId': tid, 'MessageId': mid, 'Kind': 'draft_reply', 'Status': 'pending', 'DraftText': 'Hi Erin, 2,140 hours.'})
    assert lit(s, tid)['verb'] is None

