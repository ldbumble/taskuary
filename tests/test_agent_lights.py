"""THE AGENT PICKS THE LIT BUTTON (the owner, 2026-11-08). On a task an agent works the light is the Send of a card it set up (never one
whose channel is not connected), else nothing - and no model reads it. The bar has no Reply or Hand it to a person while an AI is connected: the agent does those from the chat. A wake starts one turn per answer. Invented Northwind people only (CLAUDE.md)."""
import json
from unittest import mock

from taskuary import capabilities, concierge, general, rulebook
from taskuary.store import MemoryStore


def agent_task(s):
    tid = s.create_task({'Title': 'Post the safety numbers', 'Kind': 'general', 'Status': 'in_progress'}, 't')
    s.add_comment(tid, 'assistant', general.ASSISTANT_TYPE, 'Wrote the post.')
    return tid


def lit(s, tid): return rulebook.decide(s, f'task:{tid}')






def test_a_post_whose_network_is_not_connected_lights_nothing():
    s = MemoryStore(); tid = agent_task(s)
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
    s = MemoryStore(); tid = agent_task(s)
    with mock.patch.object(general, 'start_session') as go, mock.patch.object(general.threading, 'Thread') as th:
        th.side_effect = lambda target, **kw: mock.Mock(start=target)
        assert general.follow_up(s, tid) and go.return_value.send_prompt.call_args.kwargs['as_owner'] is False
        assert not general.follow_up(s, tid), 'once per turn'


def test_an_agents_email_draft_with_no_mailbox_lights_nothing():
    """A bare review row has no Channel: the mail it answers says it is email, and no mailbox is connected - the card says Connect email."""
    s = MemoryStore(); tid = agent_task(s)
    mid = s.add_message({'ExternalId': 'e2', 'Channel': 'email', 'Subject': 'Overtime', 'FromName': 'Erin Blake', 'FromEmail': 'erin@northwind.example',
                         'BodyText': 'September overtime?', 'Status': 'routed', 'TaskId': tid})
    s.add_review({'TaskId': tid, 'MessageId': mid, 'Kind': 'draft_reply', 'Status': 'pending', 'DraftText': 'Hi Erin, 2,140 hours.'})
    assert lit(s, tid)['verb'] is None
