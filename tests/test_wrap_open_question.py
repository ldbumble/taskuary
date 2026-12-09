"""A run put away while it was still asking the owner something did not finish: it drafts no reply, and its result says
what was left open.

The vendor wrote "the outage is fixed, please retry and tell us". The agent could not retry from where it ran, wrote the owner a
note ("only the allowed host can connect; run this check there - nothing goes to them until you've approved it") and ASKED what
the check showed. The owner put the session away without answering, and finish() handed the responder that note as the finished
result - so the vendor's draft relayed the agent's notes, in the owner's voice, as the answer (TQ-1207 shape, the owner,
2026-10-26: "you are responding I did not review. that's not helpful"). Ruled the same day: "if they end it there it should
close and summarize the session with what was left off as question".
"""
import unittest
from unittest import mock

from taskuary import general, wrapup
from taskuary.store import MemoryStore

NOTE = ("I couldn't retry the login from here - only the allowed host can connect. Run the check there. "
        "Nothing goes to them until you've approved it.\n\nWhat did the check show on the allowed host?")
ASK = 'What did the check show on the allowed host?'


def vendor_task(s):
    tid = s.create_task({'Title': 'Retry the file login', 'Kind': 'general', 'Status': 'in_progress'}, 't')
    mid = s.add_message({'TaskId': tid, 'ExternalId': 'v-1', 'ConversationId': 'AAQk-v', 'Channel': 'email', 'SourceName': 'alex@northwind.example',
                         'Subject': 'RE: File transfer login', 'FromName': 'Payworth Support', 'FromEmail': 'support@vendor.example',
                         'SentAt': '2026-10-26 12:17:00', 'BodyText': 'The interruption is fixed. Please retry the login and let us know.',
                         'Status': 'routed'})
    return tid, mid


def ev(s, tid, kind, text='', source='api', rid=None):
    s.add_worker_event({'TaskId': tid, 'Sid': 'g1', 'Kind': kind, 'RequestId': rid, 'Text': text, 'Source': source})


def reports(s, tid): return [c['Body'] for c in s.list_comments(tid) if wrapup.is_report(c['Body'])]


class OpenQuestionAtWrap(unittest.TestCase):
    def setUp(self): self._prev, wrapup.REFRESH = wrapup.REFRESH, None
    def tearDown(self): wrapup.REFRESH = self._prev

    def finish(self, s, tid):
        with mock.patch('taskuary.responder.draft_for_review', return_value='draft') as wd:
            out = wrapup.finish(s, tid, {'summary': NOTE}, None, 'assistant', keep_open=True)
        return out, wd

    def test_a_run_ended_on_an_unanswered_question_drafts_no_reply(self):
        s = MemoryStore(); tid, mid = vendor_task(s)
        ev(s, tid, 'working'); ev(s, tid, 'turn_end', NOTE); ev(s, tid, 'input_needed', ASK, rid='q1')
        out, wd = self.finish(s, tid)
        wd.assert_not_called(); self.assertFalse(out['drafting'])
        self.assertEqual(s.list_reviews('pending'), [])
        self.assertTrue(any('waiting on your answer - no reply drafted' in c['Body'] for c in s.list_comments(tid)))

    def test_finished_work_still_raises_the_reply_as_before(self):
        s = MemoryStore(); tid, mid = vendor_task(s)
        ev(s, tid, 'working'); ev(s, tid, 'turn_end', 'Retried from the allowed host - it connects and the files came through.')
        s.add_review({'TaskId': tid, 'MessageId': mid, 'Kind': 'draft', 'Status': 'pending', 'Origin': 'triage', 'Reason': 'needs a reply'})
        out, wd = self.finish(s, tid)
        wd.assert_not_called(); self.assertTrue(out['drafting'])         # the reply owed, its agent's to write (2026-11-10)
        self.assertTrue(s.list_reviews('pending')[0]['Reason'].startswith('the agent finished without writing the reply'))

    def test_a_run_stopped_mid_turn_says_stopped_not_finished(self):
        "The overnight run, 2026-11-03: Stop and save mid-turn left a draft saying 'the agent finished the work'."
        s = MemoryStore(); tid, mid = vendor_task(s)
        ev(s, tid, 'working'); ev(s, tid, 'stopped', 'the agent stopped in the middle of its turn')
        s.add_review({'TaskId': tid, 'MessageId': mid, 'Kind': 'draft', 'Status': 'pending', 'Origin': 'triage', 'Reason': 'needs a reply'})
        self.finish(s, tid)
        self.assertTrue(s.list_reviews('pending')[0]['Reason'].startswith('you stopped the agent'))

    def test_a_question_the_owner_answered_since_is_not_still_open(self):
        s = MemoryStore(); tid, mid = vendor_task(s)
        ev(s, tid, 'input_needed', ASK, rid='q1'); ev(s, tid, 'working', 'It passed - the files came through.')
        ev(s, tid, 'turn_end', 'Confirmed working.')
        self.assertEqual(wrapup.unanswered(s, tid), [])
        self.assertTrue(self.finish(s, tid)[0]['drafting'])

    def test_an_approval_it_was_waiting_on_is_unfinished_work_too(self):
        s = MemoryStore(); tid, mid = vendor_task(s)
        ev(s, tid, 'approval_needed', 'Allow it to connect to the file host?', source='hook', rid='p1')
        self.assertEqual([r['kind'] for r in wrapup.unanswered(s, tid)], ['approval_needed'])

    def test_stop_and_save_on_a_chat_leads_its_result_with_the_question_once_and_drafts_nothing(self):
        s = MemoryStore(); tid, mid = vendor_task(s)
        s.add_comment(tid, 'owner', general.USER_TYPE, 'Payworth says it is fixed - retry the login.')
        s.add_comment(tid, 'assistant', general.ASSISTANT_TYPE, NOTE)
        ev(s, tid, 'turn_end', NOTE); ev(s, tid, 'input_needed', ASK, rid='q1')
        with mock.patch('taskuary.responder.draft_for_review') as wd:
            out = wrapup.wrap(s, tid, close=False, actor='owner')
        wd.assert_not_called(); self.assertFalse(out['drafting'])
        general.report_note(s, tid)                                    # the session's own close, after: the same answer, not a second note
        self.assertEqual(reports(s, tid), [f'AGENT REPORT\nLEFT OPEN - the agent was waiting on your answer: {ASK}\n\n{NOTE}'])

    def test_a_result_filed_plain_before_the_wrap_is_superseded_by_one_that_says_what_was_left_open(self):
        s = MemoryStore(); tid, mid = vendor_task(s)
        s.add_comment(tid, 'assistant', general.ASSISTANT_TYPE, NOTE)
        general.report_note(s, tid)
        general.report_note(s, tid, lead=wrapup.left_open([{'text': ASK}]))
        self.assertEqual(len(reports(s, tid)), 2); self.assertTrue(wrapup.report_body(reports(s, tid)[-1]).startswith('LEFT OPEN'))


    def test_the_question_is_on_the_first_line_and_no_question_is_no_clause(self):
        # the Agent column shows a result's first line: it read "...your answer to:" and nothing (the email walk, 2026-10-29)
        self.assertEqual(wrapup.left_open([{'text': ASK}]).splitlines()[0], f'LEFT OPEN - the agent was waiting on your answer: {ASK}')
        self.assertEqual(wrapup.left_open([{'text': ASK}, {'text': 'Which host?'}]).splitlines()[1], '- Which host?')
        self.assertEqual(wrapup.left_open([{'text': '  '}]), '')


if __name__ == '__main__':
    unittest.main()


def test_a_reply_his_line_set_aside_unsent_is_what_end_turn_says_is_open():
    """The HIPAA walk, 2026-12-06: he asked "why did you say Friday?" under the waiting reply to Gail; his line set the card aside, the agent
    answered him and ended its turn as done - nothing waited and the reply never went. end_turn's answer now says the card was set aside."""
    from taskuary import agenttools, proposals
    s = MemoryStore(); tid, mid = vendor_task(s)
    rid = s.add_review({'TaskId': tid, 'MessageId': mid, 'Kind': 'draft', 'Status': 'pending', 'Origin': 'agent', 'Reason': 'needs a reply',
                        'DraftText': 'Yes, Friday at 10 works.'})
    assert 'never answered' not in agenttools.left_open(s, tid)
    s.decide_review(rid, 'superseded', None, 'taskuary', note=proposals.SET_ASIDE)
    said = agenttools.left_open(s, tid)
    assert 'never answered' in said and 'support@vendor.example' in said
    # ...and an email card alike (the Codex walk, same day: the card his line set aside was an email, and end_turn answered only "Kept.")
    eid = s.add_review({'TaskId': tid, 'Kind': 'slot', 'Status': 'pending', 'Origin': 'agent', 'Reason': 'an email', 'DraftText': 'Yes, Friday at 10 works.',
                        'Deliver': '{"to": ["gail@northwind.example"]}'})
    assert 'never answered' not in agenttools.left_open(s, tid)
    s.decide_review(eid, 'superseded', None, 'taskuary', note=proposals.SET_ASIDE)
    assert 'never answered' in agenttools.left_open(s, tid)
    # ...with the way on, as every answer an agent gets (the HIPAA walk after it: told the fact alone, it asked him in words what to draft)
    assert 'Next: propose' in agenttools.left_open(s, tid)
    # ...and whose decision it was: Taskuary's rule, never his no (three walks: each agent reported the set-aside as his choice and stopped)
    assert 'neither pressed nor dismissed' in agenttools.left_open(s, tid)
    # ...told in the call that raised the card too, by the same function (the held propose answered only "greyed - the chat moved past")
    import json
    got = json.loads(agenttools.came(s, [eid], 'He wrote: why?'))
    # ...and its call did not go: no ok, no done - his line is what happened meanwhile, never what came of the card
    assert got['ok'] is False and 'done' not in got and 'never answered' in got['not_done'] and got['meanwhile'] == 'He wrote: why?'


def test_a_turn_that_ends_its_job_unmet_with_its_card_never_answered_is_not_ended_kept():
    """Five walks on three brains, 2026-12-06: he asked "why did you say Friday?" under the reply to Gail, the agent answered him, said its job
    was not met (nothing_left: false) and stopped - told the card was never answered, it was still answered "Kept." and the reply never went.
    Such an end is kept, and the call fails with what is owed and the way on; a job it says is met, or a card that stands, ends as before."""
    import pytest
    from taskuary import agenttools, proposals
    s = MemoryStore(); tid, mid = vendor_task(s)
    rid = s.add_review({'TaskId': tid, 'MessageId': mid, 'Kind': 'draft', 'Status': 'pending', 'Origin': 'agent', 'Reason': 'needs a reply',
                        'DraftText': 'Yes, Friday at 10 works.'})
    s.decide_review(rid, 'superseded', None, 'taskuary', note=proposals.SET_ASIDE)
    with pytest.raises(ValueError, match='never answered[^$]*Next: propose'):
        agenttools.call(s, tid, 'end_turn', {'did': 'Told him why Friday.', 'nothing_left': False}, {})
    assert agenttools.call(s, tid, 'end_turn', {'did': 'He chose not to reply.', 'nothing_left': True}, {}).removeprefix(agenttools.DONE).startswith('Kept')
    # ...and once the agent put it in front of him again, its end is kept as any end under a card that waits
    s.add_review({'TaskId': tid, 'MessageId': mid, 'Kind': 'draft', 'Status': 'pending', 'Origin': 'agent', 'Reason': 'needs a reply', 'DraftText': 'Yes, Friday at 10.'})
    assert 'never answered' not in agenttools.call(s, tid, 'end_turn', {'did': 'Raised the reply again.', 'nothing_left': False}, {})


def test_a_turn_that_ends_its_job_unmet_with_nothing_he_can_press_is_told_so_with_the_way_on():
    """The replay of real tasks, 2026-12-09: the sender's attachment could not be read and a connection answered nothing, and each agent ended
    nothing_left false with the step left to him in words (`on_you`) - answered "Kept.", no card, no question, no check-back: a task waiting
    on him with nothing to press. Its end is kept and answered with that fact and the way on; one that a card, a check-back or a job met
    carries on ends as before."""
    from taskuary import agenttools
    s = MemoryStore(); tid, mid = vendor_task(s)
    s.update_task(tid, {'OriginBase': 'owner'}, 't')            # ...his own task: no stranger's Trust waits on it
    end = lambda **a: agenttools.call(s, tid, 'end_turn', {'did': 'Could not read their attachment.', **a}, {})
    said = end(nothing_left=False, on_you=['Upload the file Payworth sent so it can be read'])
    assert said.removeprefix(agenttools.DONE).startswith('Kept') and 'nothing moves it on' in said and f'{agenttools.NEXT_STEP}propose' in said
    assert 'nothing moves it on' not in end(nothing_left=True)
    # ...a check-back set is what moves it
    s.update_task(tid, {'CheckBackAt': '2099-01-01 09:00:00', 'CheckBackWhat': 'see if they sent it again'}, 't')
    assert 'nothing moves it on' not in end(nothing_left=False)
    s.update_task(tid, {'CheckBackAt': None}, 't')
    assert 'nothing moves it on' in end(nothing_left=False)
    # ...and the card that asks them for it stands in front of him: kept under it, as any end under a card that waits
    s.add_review({'TaskId': tid, 'MessageId': mid, 'Kind': 'draft', 'Status': 'pending', 'Origin': 'agent', 'Reason': 'needs a reply', 'DraftText': 'Could you send it again?'})
    assert 'nothing moves it on' not in end(nothing_left=False)


def test_every_card_his_line_set_aside_is_owed_whatever_its_kind_until_it_stands_again():
    """The replay of real tasks, 2026-12-09: a routine's run raised a change to the routine, then a post; his line about something else set
    each aside as it waited, and the turn ended its job unmet with neither in front of him again - end_turn and the task's state read only a
    reply or an email as owed, and only the newest, so nothing said either was left. One rule for every card the agent raised: each one his
    line set aside since a card of its last stood or was settled is owed, said once by its name; a step Taskuary held is no card of its."""
    import json, pytest
    from taskuary import agenttools, proposals, taskstate
    s = MemoryStore(); tid, mid = vendor_task(s)
    s.update_task(tid, {'OriginBase': 'owner'}, 't')
    act = lambda why, **p: s.add_review({'TaskId': tid, 'Kind': 'action', 'Status': 'pending', 'Origin': 'agent', 'Reason': why, 'DraftText': json.dumps(p)})
    grey = lambda rid: s.decide_review(rid, 'superseded', None, 'taskuary', note=proposals.SET_ASIDE)
    end = lambda **a: agenttools.call(s, tid, 'end_turn', {'did': 'Answered his line.', **a}, {})
    grey(act('change the routine "Weekly posts"', action='update_routine'))
    post = act('post the launch note', action='run_tool', type='linkedin_post', text='We shipped.'); grey(post)
    # ...a step Taskuary held in the turn after is not what the agent owes, and hides neither card
    s.decide_review(act('held before it ran: read the page', action='shell_act', command='curl northwind.example'), 'approved', None, 'owner')
    facts = [o['fact'] for o in agenttools.owed(s, tid)]
    assert len(facts) == 2 and 'Weekly posts' in facts[0] and 'ost the launch note' in facts[1] and all('never answered' in f for f in facts)
    assert [w for w in taskstate._left(s, tid) if 'never answered' in w] == [o['what'] for o in agenttools.owed(s, tid)]
    with pytest.raises(ValueError, match='Weekly posts[^$]*never answered[^$]*ost the launch note[^$]*Next: propose'): end(nothing_left=False)
    # ...the held call that raised it says so too, with the way on (it answered an act card "never answered" and nothing after)
    assert 'Next: propose' in json.loads(agenttools.came(s, [post], 'He wrote: and the picture?'))['not_done']
    # ...the same card written twice and set aside twice is one thing owed, by its name
    grey(act('post the launch note', action='run_tool', type='linkedin_post', text='We shipped it.'))
    assert len(agenttools.owed(s, tid)) == 2
    # ...and a card of its standing again is what he presses: nothing older is owed behind it
    act('post the launch note', action='run_tool', type='linkedin_post', text='We shipped it today.')
    assert agenttools.owed(s, tid) == [] and 'never answered' not in end(nothing_left=False)
