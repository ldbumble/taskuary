"""What a new line does to what is behind it (PW-053, PW-056): a new inbound line on a task with a pending draft marks the draft behind and,
when triage says a reply is still owed, redrafts that same review; the owner's own external answer retires the draft. A walk move asks no
provider: what arrives comes through the poll's own write and is pushed (the owner, 2026-12-09)."""
import json, unittest
from datetime import datetime, timedelta
from unittest import mock
from fastapi.testclient import TestClient

from taskuary import channels, funnel, ingest, server
from taskuary.store import MemoryStore


def reads(covered, left=''):
    "The chat road's one model read of the draft against the owner's line (channels.reread_draft), answered as `covered`."
    return mock.patch.multiple('taskuary.llm', build_llm=mock.Mock(return_value=object()),
                               ask_json=mock.Mock(return_value=mock.Mock(data={'covered': covered, 'left': left})))


def stamp(seconds=0): return (datetime.now() + timedelta(seconds=seconds)).strftime('%Y-%m-%d %H:%M:%S')


def teams_task(s, title='Teams chat with Robin', conv='teams:robin', ext='teams:first', body='can you reset my account?', with_review=True):
    tid = s.create_task({'Title': title, 'Kind': 'reply', 'Status': 'open', 'Priority': 'normal', 'Source': 'teams'}, 'router')
    first = s.add_message({'TaskId': tid, 'ExternalId': ext, 'ConversationId': conv, 'Channel': 'teams', 'SourceName': 'Robin', 'Subject': title,
                           'FromName': 'Robin', 'SentAt': stamp(-20), 'BodyText': body, 'Status': 'routed'})
    rid = s.add_review({'TaskId': tid, 'MessageId': first, 'Kind': 'draft', 'Status': 'pending', 'DraftText': 'ok give me 5 mins', 'Reason': 'needs a reply'}) if with_review else None
    return tid, first, rid


def later(s, tid, conv='teams:robin', text='Actually it works now.'):
    return s.add_message({'TaskId': tid, 'ExternalId': f'teams:{text[:10]}', 'ConversationId': conv, 'Channel': 'teams', 'SourceName': 'Robin',
                          'Subject': 'Teams chat with Robin', 'FromName': 'Robin', 'SentAt': stamp(), 'BodyText': text, 'Status': 'routed'})


def activate(s, *types):
    for t in types:
        c = s.get_connector_by_type(t)
        s.save_connector({'ConnectorId': c['ConnectorId'], 'Active': 1, 'ConfigJson': '{}'}, 'test')


class Base(unittest.TestCase):
    def setUp(self):
        funnel.invalidate(); server._QUICK_LAST.clear()   # a worker's earlier poll is not this test's
        self.s = MemoryStore(); activate(self.s, 'teams', 'slack')
        p = mock.patch.object(server, 'store', self.s); p.start(); self.addCleanup(p.stop)


class AWalkMoveAsksNoProviderTests(Base):
    """A walk move is a view (the owner, 2026-12-09: "if anything changes it comes in on the agent canvas. no need to reload or check the task"):
    Next, Back and a clicked row answer from the rail and ask no provider, before the answer or after it - what arrives comes through the
    poll's own write and is pushed. Design C (2026-09-17) had the provider asked on a thread after each answer."""

    def test_next_and_a_clicked_row_ask_no_provider(self):
        tid, first, rid = teams_task(self.s)
        c = TestClient(server.app)
        with mock.patch.object(server, '_poll_reports', side_effect=AssertionError('a view polled its provider')),                 mock.patch.dict(server.hub_term.SESSIONS, {}, clear=True):
            for body in ({}, {'key': f'review:{rid}'}):
                with c.stream('POST', '/api/concierge/stream', json={'mode': 'next', **body}) as r:
                    out = [e for e in (json.loads(l) for l in r.iter_lines() if l.strip()) if e.get('type') != 'pile']
                self.assertEqual([e['type'] for e in out], ['done'], out)
            c.post('/api/concierge/next', json={'key': f'review:{rid}'}).raise_for_status()
            c.post('/api/walk/open', json={'key': f'review:{rid}'}).raise_for_status()


def mail_task(s):
    """An email thread with a drafted reply - a later mail is judged by the follow-up verdict (chat lines take chat_route)."""
    tid = s.create_task({'Title': 'August export', 'Kind': 'reply', 'Status': 'open', 'Priority': 'normal', 'Source': 'email'}, 'router')
    first = s.add_message({'TaskId': tid, 'ExternalId': 'm:first', 'ConversationId': 'AAQk-m', 'Channel': 'email', 'SourceName': 'me@northwind.example',
                           'Subject': 'August export', 'FromName': 'Dana', 'FromEmail': 'dana@vendor.example', 'SentAt': stamp(-60),
                           'BodyText': 'Could you send me the August export?', 'Status': 'routed'})
    rid = s.add_review({'TaskId': tid, 'MessageId': first, 'Kind': 'draft', 'Status': 'pending', 'DraftText': 'Here it is.', 'Reason': 'needs a reply: asked', 'Origin': 'triage'})
    return tid, first, rid


def mail(text, ext):
    return {'external_id': ext, 'channel': 'email', 'conversation_id': 'AAQk-m', 'from_email': 'dana@vendor.example', 'from_name': 'Dana',
            'subject': 'Re: August export', 'body': text, 'sent_at': stamp(), 'source_name': 'me@northwind.example'}


class SupersedeTests(Base):
    def test_a_new_ask_on_a_task_with_a_pending_draft_marks_it_behind_and_hands_that_same_review_to_the_agent(self):
        tid, first, rid = mail_task(self.s)
        spawned = []
        llm = lambda *a, **k: json.dumps({'intent': 'reply_only', 'why': 'another question'})
        with mock.patch.object(ingest, '_spawn', side_effect=lambda f, *a: spawned.append((f.__name__, a[2] if len(a) > 2 else None))):
            # ...from someone else on the thread: a line of the draft's OWN sender a second after it ends that draft instead (walk 42, the
            # next test) - so the same sender raced the clock here, passing only while both writes fit in one second (Windows CI, 2026-12-05)
            out = ingest.ingest_message(self.s, {**mail('And could you add the July file too?', 'm:second'), 'from_email': 'gail@northwind.example', 'from_name': 'Gail Moreno'}, llm=llm)
        self.assertEqual((out['status'], out['task_id']), ('attached', tid))
        self.assertEqual(self.s.get_review(rid)['Stale'], 1)
        self.assertEqual(spawned, [('reply_to_agent', out['message_id'])])         # the agent's to write again, for the line that came - never a second card
        self.assertEqual(len(self.s.list_reviews('pending')), 1)

    def test_her_second_line_while_the_draft_waits_waits_by_the_box_and_the_draft_stays_his_to_press(self):
        """Ray asked for the budgets link, then wrote again asking for access to the files, before the draft went. The owner, 2026-12-06:
        "WHILE CARD AWAITS APPROVAL THE AGENT SHOULD WAIT AND NOTHING SHOULD HAPPEN" - only his own acts move the chat past a card
        (proposals.bears), so the draft stays lit and his to press, and his newer line waits by the box for the agent once it is settled
        (ingest.asked). Stamped so: on a slow runner his mail landed a second after the draft, on a fast one in the same second."""
        tid, first, rid = mail_task(self.s)
        self.s._exec('UPDATE review SET CreatedAt=?, DraftAt=? WHERE ReviewId=?', (stamp(-30), stamp(-30), rid))
        llm = lambda *a, **k: json.dumps({'intent': 'task', 'kind': 'coding', 'why': 'he needs access granted'})
        with mock.patch.object(ingest, '_spawn'):
            out = ingest.ingest_message(self.s, mail('I also need access to the census files.', 'm:second'), llm=llm)
        self.assertEqual(out['task_id'], tid)
        self.assertEqual(self.s.get_review(rid)['Status'], 'pending')                  # ...still his to press, as shown
        self.assertEqual([r['ReviewId'] for r in self.s.list_reviews('pending')], [rid])

    def test_a_reply_nobody_wrote_yet_stays_owed_to_whom_it_was_raised_for_when_somebody_else_writes(self):
        """The owner, 2026-11-15: "shouldn't the agent decide this. It's not a hard coded decision." Gail asked, the reply owed to her waited
        with no words yet, and a stranger wrote on the same thread: the pin moved to the newest line whoever wrote it, so the empty card
        read "To Omar Keller". Who the letter goes to is its agent's to say where it writes it - the agent is handed the new line, the same
        review, and the card is addressed as before. A draft that exists is still pinned to the line it is behind (the test above)."""
        tid, first, rid = mail_task(self.s)
        self.s._exec("UPDATE message SET FromName='Gail Moreno', FromEmail='gail@northwind.example' WHERE MessageId=?", (first,))
        self.s._exec('UPDATE review SET DraftText=NULL WHERE ReviewId=?', (rid,))
        spawned = []
        llm = lambda *a, **k: json.dumps({'intent': 'reply_only', 'why': 'he asks for the same file', 'asks_owner': True})
        omar = {**mail('Hello, Omar here - could I get that export as well?', 'm:omar'), 'from_email': 'omar@vendor.example', 'from_name': 'Omar Keller'}
        with mock.patch.object(ingest, '_spawn', side_effect=lambda f, *a: spawned.append((f.__name__, *a[2:]))):
            out = ingest.ingest_message(self.s, omar, llm=llm)
        rv = self.s.get_review(rid)
        self.assertEqual((out['task_id'], rv['MessageId'], rv['Stale']), (tid, first, 0))       # still Gail's, and nothing is behind an empty card
        self.assertEqual(len(self.s.list_reviews('pending')), 1)
        # ...and the agent hears the line that arrived, on that same review: a start is judged by the stranger's own message
        (name, got, msg), = [x for x in spawned if x[0] == 'reply_to_agent']
        self.assertEqual((got, msg['from_email'], msg['message_id']), (out['message_id'], 'omar@vendor.example', out['message_id']))
        # ...and the row never says a draft is behind newer mail where no draft was written
        row = next(i for i in funnel.pile(self.s, force=True)['items'] if i.get('rid') == rid)
        self.assertFalse(row.get('stale'))

    def test_an_fyi_line_leaves_the_draft_alone(self):
        tid, first, rid = mail_task(self.s)
        llm = lambda *a, **k: json.dumps({'intent': 'fyi', 'why': 'thanks'})
        with mock.patch.object(ingest, '_spawn') as spawn:
            ingest.ingest_message(self.s, mail('Thanks so much!', 'm:thanks'), llm=llm)
        self.assertEqual(self.s.get_review(rid)['Stale'], 0); spawn.assert_not_called()

    def test_someone_elses_fyi_has_the_agent_look_at_the_draft_again(self):
        "The night run, 2026-11-09: a colleague answered the question on the thread, and the drafted answer stayed ready to send."
        tid, first, rid = mail_task(self.s)
        llm = lambda *a, **k: json.dumps({'intent': 'fyi', 'why': 'Gail answered it'})
        with mock.patch.object(ingest, '_spawn') as spawn:
            out = ingest.ingest_message(self.s, {**mail('Dana - it is in the shared folder.', 'm:gail'), 'from_email': 'gail@northwind.example',
                                                 'from_name': 'Gail Moreno'}, llm=llm)
        self.assertEqual([(c.args[0], c.args[2:4]) for c in spawn.call_args_list], [(ingest.reply_to_agent, (tid, out['message_id']))])

    def test_the_owners_external_answer_retires_the_draft(self):
        tid, first, rid = teams_task(self.s)
        sent = {'ConversationId': 'teams:robin', 'SentAt': stamp(), 'Channel': 'teams', 'BodyText': 'done, reset it'}
        with reads('covered'): channels.owner_line(self.s, tid, {'channel': 'teams'}, None, sent)      # a reply task no agent works: the one read
        rv = self.s.get_review(rid)
        self.assertEqual(rv['Status'], 'superseded')


if __name__ == '__main__':
    unittest.main()


class OurAcknowledgementIsNotAnAnswerTests(Base):
    """TQ-0731 (the owner, 2026-09-24: "this task closed and did not create pending reply?"): Taskuary's own
    "On it - I'll get back to you here." was filed as the owner's line, so the agent's finished reply was
    judged already answered and dropped, and the task closed with the sender waiting."""
    def _ack(self, tid, conv='teams:robin', ext='ack:1', text=ingest.ACK_DEFAULT):
        return self.s.get_message(self.s.add_message({'TaskId': tid, 'ExternalId': ext, 'ConversationId': conv, 'Channel': 'teams',
                                                       'SourceName': 'Robin', 'FromName': 'You', 'SentAt': stamp(), 'BodyText': text,
                                                       'Status': 'context', 'Direction': 'out'}))

    def test_the_acknowledgement_is_not_the_owner_having_answered(self):
        from taskuary import wrapup
        tid, first, rid = teams_task(self.s)
        self._ack(tid)
        self.assertIsNone(wrapup.answered_elsewhere(self.s, self.s.get_message(first), tid))
        self._ack(tid, ext='teams:echo')                              # the channel echoing it back, same words
        self.assertIsNone(wrapup.answered_elsewhere(self.s, self.s.get_message(first), tid))

    def test_the_acknowledgement_never_retires_a_draft_but_a_real_answer_does(self):
        tid, first, rid = teams_task(self.s)
        channels.retire_draft_answered_elsewhere(self.s, tid, self._ack(tid))
        self.assertEqual(self.s.get_review(rid)['Status'], 'pending')
        with reads('covered'): channels.owner_line(self.s, tid, {'channel': 'teams'}, None, self._ack(tid, ext='teams:mine', text='done, reset it'))
        self.assertEqual(self.s.get_review(rid)['Status'], 'superseded')
