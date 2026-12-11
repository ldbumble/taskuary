"""New work on a task whose assistant has stopped carries THAT conversation on - not a new agent, not nothing (2026-10-28).

The shape that pinned it: a colleague asks for something in a chat, the assistant works it and finishes, and the same person
then asks for more on the same task, over and over. Every line reopened and retitled the task, and the finished conversation
never heard any of it until the owner pressed Continue. Now the new line is the stopped conversation's next turn - only where a
fresh task would have started its agent by itself, never over a live session, and never for a question (that is a drafted reply).
"""
import json, tempfile, unittest
from unittest import mock

from taskuary import continuity, general, ingest, senders, terminal, turnend
from taskuary.ingest import ingest_message
from taskuary.store import MemoryStore


def llm_says(intent='task', **extra):
    return lambda sy, u, **k: json.dumps({'intent': intent, 'kind': 'general', 'why': 'w', 'asks_owner': True, **extra})


def mail(**kw):
    base = {'external_id': 'x1', 'channel': 'email', 'subject': 'pilot plan', 'body': 'Can you draft a pilot plan for the new box?',
            'from_email': 'erin@northwind.example', 'from_name': 'Erin Blake', 'conversation_id': 'AAQk-pilot',
            'sent_at': '2026-10-27 18:00', 'source_name': 'alex@northwind.example', 'auth': 'pass'}
    return {**base, **kw}


def store(**settings):
    s = MemoryStore()
    s.set_setting('owner_email', 'alex@northwind.example', 't')
    for k, v in settings.items(): s.set_setting(k, v, 't')
    return s


def arrived(s, m, intent='task', wrote=True):
    "-> (what ingest answered, what it set going: each (fn, *args))"
    with mock.patch('taskuary.ingest._spawn') as spawn, mock.patch.object(senders, 'wrote_to', return_value=wrote), \
         mock.patch.object(general, 'provider_options', return_value=[{'pick': 'cli:claude', 'type': 'cli'}]):
        out = ingest_message(s, m, llm=llm_says(intent))
    return out, [c[0] for c in spawn.call_args_list]


def ingested(s, m, intent='task', wrote=True):
    out, set_going = arrived(s, m, intent, wrote)
    return out, [getattr(c[0], '__name__', '') for c in set_going]


def finished_task(s):
    """A general task its assistant worked and finished: a conversation on it, the task closed."""
    out, spawned = ingested(s, mail())
    assert spawned == ['_auto_general'], spawned
    tid = out['task_id']
    s.add_comment(tid, 'owner', general.USER_TYPE, 'Can you draft a pilot plan for the new box?')
    s.add_comment(tid, 'assistant', general.ASSISTANT_TYPE, 'Wrote the pilot plan and drafted a reply.')
    s.update_task(tid, {'Status': 'done'}, 't')
    return tid


AGAIN = dict(external_id='x2', body='Also - can you price the second site the same way?', sent_at='2026-10-28 10:00')


class CarryOnTests(unittest.TestCase):

    def test_new_mail_under_the_agents_standing_question_wakes_nobody(self):
        """Walk 28 (J1): the agent asked him where to pull the numbers from, and two mails on the thread each woke it, to write "I am still
        waiting on your answer to the question card" under its own card. The question holds the turn (locked rule 4): the mail lands, is drawn,
        and the turn his answer starts hears it."""
        from taskuary import workerstate as ws
        s = store(); tid = finished_task(s)
        s.update_task(tid, {'Status': 'open'}, 't'); s._exec("UPDATE comment SET CreatedAt='2000-01-01 00:00:00'")
        ws.record(s, tid, 'sid1', 'turn_end', text='One thing first.', source='api')
        ws.record(s, tid, 'sid1', 'input_needed', text='Where should I pull the Q4 numbers from?', source='api')
        out, spawned = ingested(s, mail(**AGAIN))
        self.assertEqual((out['task_id'], spawned), (tid, []), 'kept on the task, nobody woken')
        self.assertFalse(any(a['Action'] == 'auto_continue' for a in s._rows('SELECT * FROM audit WHERE EntityId=?', (str(tid),))))
        self.assertIn(AGAIN['body'], continuity.news_block(s, tid), 'the turn his answer starts hears it')

    def test_a_reply_filed_as_an_fyi_under_the_agents_standing_question_wakes_nobody_either(self):
        """Walk 31 (J1): the agent asked him where the numbers come from; a colleague's "shout if you need the invoices" on the thread was filed
        onto the task as an FYI, woke the agent by the filed road (thread_moved), and it wrote under its own waiting question. Every road a line
        wakes an agent by holds while the question stands."""
        from taskuary import workerstate as ws
        s = store(); tid = finished_task(s)
        s.update_task(tid, {'Status': 'open'}, 't'); s._exec("UPDATE comment SET CreatedAt='2000-01-01 00:00:00'")
        ws.record(s, tid, 'sid1', 'turn_end', text='One thing first.', source='api')
        ws.record(s, tid, 'sid1', 'input_needed', text='Where should the Q4 numbers come from?', source='api')
        fyi = dict(external_id='x3', from_email='gail@northwind.example', from_name='Gail Moreno', sent_at='2026-10-28 10:05',
                   body='Erin - I can add the software line from my side. Alex, shout if you need the October invoices.')
        out, spawned = ingested(s, mail(**fyi), intent='fyi')
        self.assertEqual((out['status'], out['task_id'], spawned), ('filed', tid, []), 'kept on the task, nobody woken')
        self.assertIn(fyi['body'], continuity.news_block(s, tid), 'the turn his answer starts hears it')







    def test_the_answer_to_a_mail_he_started_reaches_an_agent_though_none_ever_worked_it(self):
        """Walk 21 (S2): the Assistant drafted his mail asking Erin for the vendor spend, he pressed Send, and the task waited on her. Her answer
        with the CSV landed and sat 45 minutes under "waiting to start" - the task was a reply task no agent had ever worked, so the wait woke it
        and nothing ran. The answer it waits on is work for an agent, the first one on it where none has been."""
        from taskuary import waiton
        s = store()
        tid = s.create_task({'Title': 'Monthly vendor spend', 'Kind': 'reply', 'Status': 'open', 'Source': 'outbox'}, 'owner')
        s.add_message({'TaskId': tid, 'ExternalId': 'out1', 'Channel': 'email', 'ConversationId': 'AAQk-spend', 'Subject': 'Monthly vendor spend',
                       'FromName': 'Alex Doyle', 'FromEmail': 'alex@northwind.example', 'Direction': 'out', 'BodyText': 'Erin, can you send the spend?',
                       'Status': 'routed'})
        waiton.declare(s, tid, 'erin@northwind.example', 'assistant')
        erin = dict(external_id='x4', conversation_id='AAQk-spend', subject='RE: Monthly vendor spend', body='Here it is - 212 of 250 seats in use.')
        out, spawned = ingested(s, mail(**erin), intent='fyi')
        self.assertEqual((out['task_id'], spawned), (tid, ['_auto_general']))
        turnend.unstart(s, tid)

    def test_never_over_a_live_session(self):
        s = store(); tid = finished_task(s)
        with mock.patch.object(general, 'session_for', return_value=object()):
            _out, spawned = ingested(s, mail(**AGAIN))
        self.assertNotIn('_continue_general', spawned)

    def test_a_task_with_no_conversation_starts_its_first_agent_not_a_carry_on(self):
        # ..."no conversation to carry on" left the first real ask with no agent at all (the owner, 2026-11-09): it starts one, as a fresh task would
        s = store()
        out, _ = ingested(s, mail())
        s.update_task(out['task_id'], {'Status': 'done'}, 't')
        _out, spawned = ingested(s, mail(**AGAIN))
        self.assertEqual(spawned, ['_auto_general'])

    def test_new_work_on_a_task_no_agent_worked_starts_one_whatever_kind_triage_named(self):
        """The walk of 2026-12-10: twenty arrivals at once, six on tasks that existed. Two closed tasks logged "reopened - new work on its thread"
        and then nothing - no turn, no card, no word - and an open one took "I need my usage upgraded" the same way. Each was a task whose
        reply he had sent, and triage read the new mail as work without naming an agent's kind: one road wanted the verdict to name the
        agent, the other gave work on his list to the assistant, and between them nobody started. ONE RULE: new work on a task starts
        (or queues) its agent - a closed or an open task, a reply's or his own row, whatever kind the verdict names."""
        for was in ('done', 'open'):
            for row in ('reply', 'task', 'general'):
                for named in ('task', 'reply', None, 'general'):
                    with self.subTest(was=was, row=row, named=named):
                        s = store()
                        tid = ingested(s, mail(), intent='reply_only')[0]['task_id']
                        turnend.unstart(s, tid)
                        s._exec("UPDATE review SET Status='approved' WHERE TaskId=?", (tid,))            # ...his reply went, the task is over
                        s.update_task(tid, {'Status': was, 'Kind': row}, 't')
                        with mock.patch('taskuary.ingest._spawn') as spawn, mock.patch.object(senders, 'wrote_to', return_value=True), \
                             mock.patch.object(general, 'provider_options', return_value=[{'pick': 'cli:claude', 'type': 'cli'}]):
                            out = ingest_message(s, mail(**AGAIN), llm=llm_says('task', kind=named))
                        self.assertEqual(out['task_id'], tid)
                        self.assertEqual([c[0][0].__name__ for c in spawn.call_args_list], ['_auto_general'], 'its agent is set going as it arrives')
                        t = s.get_task(tid)
                        self.assertEqual((t['Status'], t['Kind']), ('open', 'general'))
                        self.assertFalse([c for c in s.list_comments(tid) if c['Body'].startswith(ingest.NOT_STARTED)])

    def test_new_work_that_may_not_start_an_agent_by_itself_says_why_in_one_line(self):
        # ...the other half of the rule (no dead ends): a start that cannot happen now says why, on a reply's task as on any other
        s = store(general_auto_enabled='0')
        tid = ingested(s, mail(), intent='reply_only')[0]['task_id']
        s.update_task(tid, {'Status': 'done'}, 't')
        _out, spawned = ingested(s, mail(**AGAIN))
        self.assertEqual(spawned, [])
        self.assertEqual(len([c for c in s.list_comments(tid) if c['Body'].startswith(ingest.NOT_STARTED)]), 1)

    def test_new_work_on_a_task_whose_agent_worked_before_reaches_an_agent_where_nothing_is_left_to_carry_on(self):
        """The second walk, 2026-12-10: seven tasks an agent HAD worked took a new mail - "reopened - new work on its thread" - and then no
        turn, no line, nothing lit. The start road stood down wherever an agent had ever been on the task (a saved session, a start in its
        record) and the carry-on road had no conversation to carry on: between them "No agent started: no conversation to carry on", said
        once and never again. ONE RULE: new work reaches the task's agent - carried on where a conversation is, else started."""
        for was in ('done', 'open'):
            for intent in ('task', 'reply_only'):
                with self.subTest(was=was, intent=intent):
                    s = store(); tid = finished_task(s)
                    s.add_transcript(tid, 'sid1', 'wrote the plan', agent='assistant', ext_id='conv-1', brain='cli:claude')   # ...its saved session
                    general.new_run(s, tid, 't')                              # ...and that run set apart: this one has said nothing
                    turnend.unstart(s, tid); s.update_task(tid, {'Status': was}, 't')
                    went = []
                    def go(fn, *a, **k): went.append(fn.__name__) if fn is not ingest.reply_to_agent else fn(*a, **k)
                    with mock.patch('taskuary.ingest._spawn', side_effect=go), mock.patch.object(senders, 'wrote_to', return_value=True), \
                         mock.patch.object(general, 'provider_options', return_value=[{'pick': 'cli:claude', 'type': 'cli'}]):
                        ingest_message(s, mail(**AGAIN), llm=llm_says(intent))
                    self.assertEqual((went, s.get_task(tid)['Status']), (['_auto_general'], 'open'))
                    self.assertFalse([c for c in s.list_comments(tid) if c['Body'].startswith(ingest.NOT_STARTED)])

    def test_why_no_agent_started_is_said_again_once_the_task_came_back(self):
        # ...and where it may not start, the line is on the task each time it comes back: said on its first reopening and held to be "the same
        # reason, already said" on every later one, a task reopened with nobody home and not a word under the reopening
        s = store(); tid = finished_task(s); s.set_setting('general_auto_enabled', '0', 't')
        s.add_transcript(tid, 'sid1', 'wrote the plan', agent='assistant', ext_id='conv-1', brain='cli:claude'); general.new_run(s, tid, 't')
        for n, x in enumerate(('x2', 'x3'), 1):
            s.update_task(tid, {'Status': 'done'}, 't')
            ingested(s, mail(**{**AGAIN, 'external_id': x}))
            self.assertEqual(len([c for c in s.list_comments(tid) if c['Body'].startswith(ingest.NOT_STARTED)]), n)






STRANGER =dict(external_id='x3', body='Please also send us the full ledger export.', from_email='rep@vendor.example', from_name='Sam Rook',
                sent_at='2026-10-28 11:00')


def coding_task(s, cwd):
    """A coding task its CLI worked and stopped, its conversation saved under the id the CLI gave it."""
    tid = finished_task(s)
    s.update_task(tid, {'Kind': 'coding'}, 't')
    s.upsert_agent('coder', 'coding', 'cli', json.dumps({'cmd': 'claude'}))
    s.add_transcript(tid, 'sid1', 'fixed the import', agent='coder', cwd=cwd, ext_id='cli-conv-1', brain='cli:claude')
    return tid


class Live:
    """A pty coding session as the registry holds it: alive, its seed in, nothing on screen but its prompt."""
    def __init__(self, tid): self.task_id, self.alive, self.accepted, self.n = tid, True, True, 0
    def status_tail(self, n): return ['> ']


class CodingCarryOnTests(unittest.TestCase):
    """The owner, 2026-10-28: "coding should be the same as general agents if triage decides it needs that"."""
    def setUp(self): self.cwd = tempfile.mkdtemp()








class PassInTests(unittest.TestCase):
    """New related work on a task whose agent is LIVE goes into that session as its next turn - never sent, never a stranger's."""





    def test_a_stranger_is_never_typed_into_an_agent(self):
        s = store(); tid = finished_task(s)
        with mock.patch.object(general, 'session_for', return_value=mock.Mock(busy=True)):
            out, spawned = ingested(s, mail(**STRANGER), wrote=False)
        self.assertEqual((out['task_id'], spawned), (tid, []))
        self.assertTrue(any("Sam Rook's new message was not passed to the agent" in c['Body'] and 'waits for you' in c['Body']
                            for c in s.list_comments(tid)))


    def test_the_owners_off_switch_means_never(self):
        s = store(answer_to_agent='off'); tid = finished_task(s); s.update_task(tid, {'Kind': 'coding'}, 't')
        with mock.patch.dict(terminal.SESSIONS, {'p1': Live(tid)}, clear=True), mock.patch.object(terminal, 'say_to_task') as say:
            _out, spawned = ingested(s, mail(**AGAIN))
        self.assertEqual(spawned, []); say.assert_not_called()

    def test_a_question_is_still_a_drafted_reply(self):
        s = store(); finished_task(s)
        with mock.patch.object(general, 'session_for', return_value=mock.Mock(busy=True)):
            _out, spawned = ingested(s, mail(**{**AGAIN, 'body': 'Did you get my last note?'}), intent='reply_only')
        self.assertNotIn('_pass_general', spawned)



# THE OWNER, 2026-11-26: a colleague sent a picture with no words on a finished task's thread - read alone it was nothing to do, and was
# filed onto the task. 46 s later their words came, the task reopened, and its agent was typed the words alone; the rail showed the task
# and, beside it, an FYI row for the picture. The channel saves a message's files once ingest has answered, as every poller does
PICTURE = dict(external_id='x2', body='(no text - see the attachment)', sent_at='2026-10-28 12:25:44')
WORDS = dict(external_id='x3', body='The calendar roll-up did not work - see the picture.', sent_at='2026-10-28 12:26:30')


def picture_then_words(s):
    "-> (the picture's message id, what the words set going)"
    pic, set_going = arrived(s, mail(**PICTURE), 'fyi')
    assert (pic['status'], set_going) == ('filed', []), (pic, set_going)
    s.add_attachment({'MessageId': pic['message_id'], 'Name': 'shot.png', 'ContentType': 'image/png', 'Path': '/files/shot.png'})
    return pic['message_id'], arrived(s, mail(**WORDS))[1]


class FiledLineJoinsTheWorkTests(unittest.TestCase):

    def test_the_picture_is_the_tasks_own_line_and_no_fyi_row_beside_the_task(self):
        from datetime import datetime
        from taskuary import processing_unread as pu
        s = store(); tid = finished_task(s); s.set_setting(pu.FILED_SINCE, '2026-01-01 00:00:00', 't')
        news = lambda: [(c['kept_on'], c['mid']) for c in pu.filed_news(s, datetime.now())]
        pic, _ = arrived(s, mail(**PICTURE), 'fyi')
        self.assertEqual(news(), [(tid, pic['message_id'])])                 # news on a task that stays closed: its own row, until work comes
        self.assertEqual(s.get_task(tid)['Status'], 'done')
        arrived(s, mail(**WORDS))
        self.assertEqual(news(), [])                                          # ...one row for one thing: the task's
        m = s.get_message(pic['message_id'])
        self.assertEqual((m['TaskId'], m['Status'], s.get_task(tid)['Status']), (tid, 'routed', 'open'))      # moved onto the work, never deleted


if __name__ == '__main__': unittest.main()




# ONE ROAD, ONE STORED QUEUE (design gap 7): a mail reaches its task's agent by general.to_agent alone, which tells it, queues it on the stored
# dispatch row, or starts it - whatever triage called the line. What the old roads did: a list in memory and a thread asleep on `busy`
def Chat(s, tid, busy=False):
    "A chat agent's live session: at work or at rest, each turn it is handed kept with what that turn is told (the events past its cursor)."
    from taskuary import events
    ses = mock.Mock(busy=busy, alive=True, sid='sid1', turns=[], task_id=tid)
    def turn(text, **kw):
        told, upto = events.take(s, tid)
        ses.turns.append(told); events.commit(s, tid, upto)
    ses.steer.return_value, ses.send_prompt.side_effect = False, turn
    return ses


def worked_task(s):
    tid = finished_task(s); s.update_task(tid, {'Status': 'open'}, 't')
    from taskuary import events
    events.commit(s, tid, events.top(s, tid))          # its agent has answered everything on it so far
    return tid


def settled(f, secs=5.0):
    import time
    end = time.time() + secs
    while time.time() < end and not f(): time.sleep(.02)
    return f()


MORE = {**AGAIN, 'external_id': 'x9', 'body': 'And the third site too, please.', 'sent_at': '2026-10-28 10:01'}


class OneRoadTests(unittest.TestCase):
    def live(self, ses):
        from taskuary import workerstate as ws
        return mock.patch.object(general, 'session_for', return_value=ses), mock.patch.object(ws, '_live', return_value=ses)

    def test_two_mails_in_one_poll_during_a_turn_then_a_restart_start_one_turn_carrying_both(self):
        from taskuary import blackboard
        s = store(); tid = worked_task(s); ses = Chat(s, tid, busy=True)
        a, b = self.live(ses)
        with a, b:
            _o, spawned = ingested(s, mail(**AGAIN))
            _o, spawned2 = ingested(s, mail(**MORE), intent='fyi')
        self.assertEqual((spawned, spawned2, ses.turns), ([], [], []), 'nothing waits in memory, and nothing is told over the turn at work')
        self.assertEqual(s.get_dispatch(tid)['Turn'], general.TURN_OWED, 'the turn owed is a stored row')
        # ...the app restarts before that turn ends: no session, no thread - only the store
        fresh = Chat(s, tid)
        with mock.patch.object(general, 'start_session', return_value=fresh) as start:
            blackboard.drain(s)
            self.assertTrue(settled(lambda: fresh.turns))
            blackboard.drain(s)
        self.assertEqual((start.call_count, len(fresh.turns)), (1, 1), 'exactly one turn starts')
        self.assertIn(AGAIN['body'], fresh.turns[0]); self.assertIn(MORE['body'], fresh.turns[0])
        self.assertIsNone(s.get_dispatch(tid))

    def test_a_follow_up_triage_read_as_an_fyi_on_a_working_task_reaches_its_agent(self):
        from taskuary import blackboard
        s = store(); tid = worked_task(s); ses = Chat(s, tid, busy=True)
        a, b = self.live(ses)
        with a, b:
            out, _ = ingested(s, mail(**MORE), intent='fyi')
            self.assertEqual((out['status'], out['task_id']), ('filed', tid))
            self.assertEqual(s.get_dispatch(tid)['Turn'], general.TURN_OWED)
            blackboard.drain(s)
            self.assertEqual(ses.turns, [], 'passed by while its turn works')
            ses.busy = False                                # ...the turn ends: its end drains the queue (blackboard.freed)
            blackboard.drain(s)
            self.assertTrue(settled(lambda: ses.turns))
        self.assertEqual(len(ses.turns), 1); self.assertIn(MORE['body'], ses.turns[0])
        self.assertIsNone(s.get_dispatch(tid))
        self.assertFalse([c for c in s.list_comments(tid) if c['Body'].startswith('Started')], 'it waited for no slot: nothing to say')

    def test_a_line_on_a_resting_agent_is_told_at_once_whatever_triage_called_it(self):
        s = store(); tid = worked_task(s); ses = Chat(s, tid)
        a, b = self.live(ses)
        with a, b:
            ingested(s, mail(**MORE), intent='fyi')
            self.assertTrue(settled(lambda: ses.turns))
        self.assertIn(MORE['body'], ses.turns[0]); self.assertIsNone(s.get_dispatch(tid))

    def test_a_strangers_mail_is_still_held(self):
        s = store(); tid = worked_task(s); ses = Chat(s, tid, busy=True)
        a, b = self.live(ses)
        with a, b: out, spawned = ingested(s, mail(**STRANGER), wrote=False)
        self.assertEqual((out['task_id'], spawned, ses.turns), (tid, [], []))
        self.assertIsNone(s.get_dispatch(tid), 'no turn is owed for a line that waits for his Trust')
        self.assertTrue(any("Sam Rook's new message was not passed to the agent" in c['Body'] and 'waits for you' in c['Body'] for c in s.list_comments(tid)))

    def test_a_check_back_come_due_takes_the_same_road(self):
        from taskuary import checkback
        s = store(); tid = worked_task(s); ses = Chat(s, tid)
        a, b = self.live(ses)
        with a, b:
            checkback.fire(s, tid, 'whether the export landed')
            self.assertTrue(settled(lambda: ses.turns))
        self.assertIn('whether the export landed', ses.turns[0])


class OneGateTests(unittest.TestCase):
    "What stops a line before the one road is security and his switches (reach_why) - never what triage called it."
    def reached(self, s, m, intent='task', wrote=True, ses=None):
        from taskuary import workerstate as ws
        with mock.patch.object(general, 'to_agent', return_value='told') as told, mock.patch.object(general, 'session_for', return_value=ses), \
             mock.patch.object(ws, '_live', return_value=ses):
            _out, spawned = ingested(s, m, intent, wrote)
        return told.call_count, spawned

    def test_every_reading_of_a_line_on_a_worked_task_reaches_its_agent_once(self):
        for intent in ('task', 'reply_only', 'fyi'):
            with self.subTest(intent=intent):
                s = store(); worked_task(s)
                self.assertEqual(self.reached(s, mail(**AGAIN), intent), (1, []), 'one call, no second start, no second writer')

    def test_his_switches_and_a_closed_task_stop_it_and_say_nothing(self):
        for name, setup in (('off', lambda s, tid: s.set_setting('answer_to_agent', 'off', 't')),
                            ('dismissed', lambda s, tid: (s.update_task(tid, {'Status': 'dropped'}, 't'), s.audit('task', tid, ingest.FOLDED, 't')))):
            with self.subTest(name):
                s = store(); tid = worked_task(s); setup(s, tid)
                self.assertEqual(self.reached(s, mail(**AGAIN))[0], 0)
                self.assertFalse([c for c in s.list_comments(tid) if c['Body'].startswith(ingest.NOT_STARTED)])

    def test_a_stopped_agent_is_carried_on_only_where_a_fresh_task_would_start_one_and_the_task_says_why(self):
        s = store(); tid = worked_task(s); s.set_setting('general_auto_enabled', '0', 't')
        self.assertEqual(self.reached(s, mail(**AGAIN))[0], 0)
        self.assertEqual(len([c for c in s.list_comments(tid) if c['Body'].startswith(ingest.NOT_STARTED)]), 1)

    def test_a_full_house_queues_one_turn_for_a_burst_and_a_free_slot_runs_it(self):
        from taskuary import blackboard
        s = store(); tid = worked_task(s)
        with mock.patch.object(ingest, 'has_room', return_value=False):
            ingested(s, mail(**AGAIN)); ingested(s, mail(**MORE))
        bodies = [c['Body'] for c in s.list_comments(tid)]
        self.assertEqual(s.get_dispatch(tid)['Turn'], general.TURN_OWED)
        self.assertEqual(len([b for b in bodies if b.startswith('Waiting its turn:')]), 1)
        ses = Chat(s, tid)
        with mock.patch.object(ingest, 'has_room', return_value=True), mock.patch.object(general, 'start_session', return_value=ses):
            blackboard.drain(s)
            self.assertTrue(settled(lambda: ses.turns))
        self.assertEqual(len(ses.turns), 1); self.assertIn(AGAIN['body'], ses.turns[0]); self.assertIn(MORE['body'], ses.turns[0])
        self.assertIsNone(s.get_dispatch(tid))
        self.assertEqual(len([c for c in s.list_comments(tid) if c['Body'].startswith('Started -')]), 1)


class GoalTests(unittest.TestCase):
    """THE TASK'S GOAL (the owner, 2026-12-10): stored once when triage files it, and every turn's prompt is headed with it, once - the later
    mails and his line are updates on it, each said once, and none of them resets it."""
    GOAL = 'Draft the pilot plan for the new box'
    LATER = [dict(external_id=f'g{i}', body=b, sent_at=f'2026-10-28 1{i}:00') for i, b in
             enumerate(['Also - can you price the second site the same way?', 'And the third site too, please.', 'Friday is fine for all three.'])]
    HIS = 'leave the third site out - only price two'

    def filed(self, s):
        with mock.patch('taskuary.ingest._spawn'), mock.patch.object(senders, 'wrote_to', return_value=True), \
             mock.patch.object(general, 'provider_options', return_value=[{'pick': 'cli:claude', 'type': 'cli'}]):
            return ingest_message(s, mail(), llm=llm_says(title=self.GOAL))['task_id']

    def test_a_task_filed_from_mail_then_three_mails_and_his_line_heads_every_turn_with_its_goal_once(self):
        from taskuary import events, acpcoding
        from taskuary.store import goal_of, goal_line
        s = store(); tid = self.filed(s)
        line = goal_line(s.get_task(tid))
        self.assertEqual(line, f'The task: {self.GOAL}', "what triage read it to be is the task's goal, stored when it was filed")
        # ...the first turn, a conversation said afresh (a chat on Claude's CLI, Codex's and an AI card alike: general.prompt_parts)
        first = general.prompt_parts(s, tid, turn=True, upto=events.top(s, tid))[2]
        self.assertTrue(first.startswith(line), first[:200]); self.assertEqual(first.count(self.GOAL), 1, first)
        self.assertNotIn('TITLE:', first, 'its title is not said beside its goal')
        self.assertEqual(first.count(mail()['body']), 1)
        events.commit(s, tid, events.top(s, tid))
        # ...each later mail is a turn of the kept conversation: the goal at its head, once, and the mail once - and the goal is not reset
        for m in self.LATER:
            with mock.patch('taskuary.ingest._spawn'), mock.patch.object(senders, 'wrote_to', return_value=True), \
                 mock.patch.object(general, 'provider_options', return_value=[{'pick': 'cli:claude', 'type': 'cli'}]):
                ingest_message(s, mail(**m), llm=llm_says(refines=True, task_title='Price the second and third sites'))
            told = general.turn_events(s, tid, events.top(s, tid))
            self.assertTrue(told.startswith(line + '\n\n'), told); self.assertEqual((told.count(self.GOAL), told.count(m['body'])), (1, 1), told)
            self.assertFalse([x['body'] for x in self.LATER if x is not m and x['body'] in told], 'a mail an earlier turn was told is not told again')
            events.commit(s, tid, events.top(s, tid))
            self.assertEqual(goal_of(s.get_task(tid)), self.GOAL)
        # ...his line: the newest update on the same goal
        s.update_task(tid, {'Title': 'Price two sites', 'Goal': 'never written here'}, 't')
        told = general.turn_events(s, tid, events.top(s, tid), his=self.HIS)
        self.assertTrue(told.startswith(line + '\n\n'), told); self.assertEqual((told.count(self.GOAL), told.count(self.HIS)), (1, 1), told)
        # ...THE CODING ROAD: an ACP session's turn (Codex or OpenCode behind an AI card)
        acp = acpcoding.ACPCoding.__new__(acpcoding.ACPCoding)
        acp.store, acp.task_id, acp.sid, acp.frozen = s, tid, 'c1', None
        with mock.patch.object(general, 'take_kept'):
            text = acp._begins([], f'While you were working, the owner queued 1 note for you, oldest first: (1) {self.HIS}')[0]
        self.assertTrue(text.startswith(line), text); self.assertEqual((text.count(self.GOAL), text.count(self.HIS)), (1, 1), text)
        self.assertEqual(general.on_goal(s, tid, text), text, 'said once, however many doors a turn passes')
        # ...and its seed, a coding conversation's first turn, is headed with the same goal - not the title it has by now
        from taskuary import terminal
        self.assertTrue(terminal.seed_text(s, tid).startswith(f'TASK TQ-{tid:04d} - {self.GOAL}.'))

    def test_a_task_he_starts_has_his_own_words_as_its_goal_said_once(self):
        "New's own road (POST /api/tasks): the words he typed are the goal, handed in by the door that took them."
        from taskuary import server
        s = store(); words = 'Find out which vendor invoices are still unpaid from October and list them.'
        with mock.patch.object(server, 'store', s):
            tid = server.create_task(server.TaskBody(Title='Unpaid October invoices', Summary=words, Kind='general'))['taskId']
        s.add_comment(tid, 'owner', general.USER_TYPE, words)
        user = general.prompt_parts(s, tid)[2]
        self.assertTrue(user.startswith(f'The task: {words}'), user[:200]); self.assertEqual(user.count(words), 1, user)
        # ...its coding seed is one line a TUI takes: his ask stands whole in its own fenced ASK under the task's name, not flattened into the heading
        with mock.patch.object(server, 'store', s):
            lines = 'Find the unpaid October invoices.\nList them by vendor,\nand say which are over 60 days.'
            code = server.create_task(server.TaskBody(Title='Unpaid October invoices', Summary=lines, Kind='coding'))['taskId']
        seed, one = terminal.seed_text(s, code), ' '.join(lines.split())
        self.assertTrue(seed.startswith(f'TASK TQ-{code:04d} - Unpaid October invoices.\n'), seed[:200])
        self.assertEqual((seed.count(one), seed.count(f'ASK: ⟦{one}⟧')), (1, 1), seed[:400])
        # ...and the Assistant's door (New's box, the phone): the line he typed, not the title made of it
        from taskuary import concierge
        from taskuary.store import goal_of
        self.assertEqual(goal_of(s.get_task(concierge.setup_task(s, words, title='Unpaid October invoices', kind='general')['taskId'])), words)

    def test_a_senders_words_are_never_the_goal_of_the_task_he_makes_of_them(self):
        """A vendor's mail and a report's rows he puts to work (ingest.task_from_message, the road every item takes - an FYI, a report, a
        dashboard, a routine's run): the goal is what triage read the message to be - its own title - and where it gave none there is no goal.
        His words are its first update, and what the sender wrote - its subject too - stays inside its fence on the chat's first turn, on
        every later one and in the coding seed, never under 'The task:'."""
        from taskuary import events
        from taskuary.store import goal_of
        for m, read in ((mail(from_email='billing@vendor.example', from_name='Payworth', subject='Invoice 88213', body='Wire the balance today\nto the new account below.'),
                         'A vendor asks for a wire to a new account'),
                        (mail(channel='report', from_email='', from_name='Headcount by site', subject='Headcount by site - 2 rows',
                              body='{"site": "Lakeview", "headcount": 112}\n{"site": "Riverside", "headcount": 98}'), '')):
            with self.subTest(m['subject'], triage=read):
                s = store()
                with mock.patch('taskuary.ingest._spawn'), mock.patch.object(senders, 'wrote_to', return_value=False):
                    mid = ingest_message(s, m, llm=llm_says('fyi', **({'title': read} if read else {})))['message_id']
                tid = ingest.task_from_message(s, mid, 'owner', 'general')
                self.assertEqual(goal_of(s.get_task(tid)), read, "the goal of a task he makes of a message is triage's own title for it")
                s.add_comment(tid, 'owner', general.USER_TYPE, 'what do we owe on this?')
                first, head = general.prompt_parts(s, tid, turn=True, upto=events.top(s, tid))[2], f'The task: {read}\n' if read else ''
                self.assertTrue(first.startswith(head) and first.count('The task: ') == bool(read), first[:300])
                self.assertEqual((first.count(m['body']), first.count(f"⟦{m['body']}⟧")), (1, 1), first)
                self.assertEqual(first.count(m['subject']), first.count(f"⟦{m['subject']}⟧"), first)
                self.assertLess(first.index(m['body']), first.index('what do we owe on this?'), 'the item, then his words')
                events.commit(s, tid, events.top(s, tid))
                later = general.turn_events(s, tid, events.top(s, tid), his='and by when?')
                self.assertTrue(later.startswith(head and head + '\n') and later.count('The task: ') == bool(read), later)
                self.assertNotIn(m['body'], later); self.assertNotIn(m['subject'], later)
                seed, flat = terminal.seed_text(s, tid, 'what do we owe on this?'), ' '.join(m['body'].split())
                self.assertEqual(seed.count(flat), seed.count(f'⟦{flat}⟧'), seed[:600])
                if read: self.assertTrue(seed.startswith(f'TASK TQ-{tid:04d} - {read}.'), seed[:200])

    def test_a_task_made_before_the_goal_was_kept_reads_its_title_never_its_summary(self):
        "The column's first start reads each old row by create_task's own rule (store._goal): a task he had made of a mail kept the mail as its Summary."
        from taskuary.store import SQLiteStore, goal_of
        with tempfile.TemporaryDirectory() as d:
            s = SQLiteStore(f'{d}/t.db')
            tid = s.create_task({'Title': 'Invoice 88213', 'Summary': 'Wire the balance today to the new account below.', 'Kind': 'general', 'OriginBase': 'owner'}, 'owner')
            s.cx.execute('ALTER TABLE task DROP COLUMN Goal'); s.cx.commit(); s.close()
            s = SQLiteStore(f'{d}/t.db')
            try: self.assertEqual(goal_of(s.get_task(tid)), 'Invoice 88213')
            finally: s.close()

    def test_a_strangers_task_carries_no_goal_until_his_trust_then_triages_title(self):
        "Held for a stranger: no goal on any road. His Trust makes it his: every turn is headed with what triage read it to be - never the mail."
        from taskuary import events, origin
        s = store(); m = mail(from_email='someone@stranger.example', from_name='Sam Hollis')
        with mock.patch('taskuary.ingest._spawn'), mock.patch.object(senders, 'wrote_to', return_value=False):
            tid = ingest_message(s, m, llm=llm_says(title=self.GOAL))['task_id']
        self.assertEqual(origin.of_task(s, tid)[0], 'stranger')
        said = lambda: (general.prompt_parts(s, tid, turn=True, upto=events.top(s, tid))[2], general.turn_events(s, tid, events.top(s, tid), his=self.HIS),
                        terminal.seed_text(s, tid))
        for told in said(): self.assertNotIn('The task: ', told); self.assertNotIn(self.GOAL, told)
        origin.raise_to(s, tid, 'trusted', 'owner')
        first, later, seed = said()
        self.assertTrue(first.startswith(f'The task: {self.GOAL}\n') and later.startswith(f'The task: {self.GOAL}\n\n'), (first[:200], later))
        self.assertEqual((first.count(m['body']), first.count(f"⟦{m['body']}⟧"), later.count(m['body']) - later.count(f"⟦{m['body']}⟧")), (1, 1, 0), first)
        self.assertTrue(seed.startswith(f'TASK TQ-{tid:04d} - {self.GOAL}.') and seed.count(m['body']) == seed.count(f"⟦{m['body']}⟧"), seed[:600])


def test_an_fyi_made_into_his_task_through_its_route_is_headed_with_no_senders_words(monkeypatch):
    """The route his Send takes on an FYI (/api/concierge/propose, then /api/operations/<id>/execute), with his words: the task's goal is
    triage's own title for that mail or none - never its body, never its subject - and the agent's model hears the mail fenced, then his
    words. Read off the model's own input."""
    import threading, time
    from fastapi.testclient import TestClient
    from taskuary import browserview, capabilities, demo, funnel, llm, server
    from taskuary.store import goal_of
    s = MemoryStore(); demo.seed(s); funnel.invalidate()
    asked, answered = [], threading.Event()
    def brain(system, user, **kw):
        asked.append(user); answered.wait(10); return 'On it.'
    monkeypatch.setattr(general, 'provider_options', lambda store: [{'pick': 'connector:1', 'label': 'Northwind AI', 'model': '', 'type': 'openai'}])
    monkeypatch.setattr(general, 'default_pick', lambda store, task=None, level=True: 'connector:1')
    monkeypatch.setattr(llm, 'build_llm', lambda *a, **k: brain)
    monkeypatch.setattr(capabilities, 'has_ai', lambda *a, **k: True)
    monkeypatch.setattr(browserview, 'installed', lambda: False); monkeypatch.setattr(browserview, 'can_set_up', lambda: False)
    c, owner, words = TestClient(server.app), {'X-Taskuary-Token': 'pytest-owner-token'}, 'what does this mean for the October close?'
    try:
        with mock.patch.dict(terminal.SESSIONS, {}, clear=True), mock.patch.object(server, 'store', s), mock.patch.object(terminal, 'live_sessions', return_value=[]):
            it = next(i for i in funnel.build(s, keep_surfaced=True)['items'] if i['kind'] == 'fyi' and i.get('mid') and not i.get('tid'))
            m = s.get_message(it['mid']); body, subject = str(m['BodyText']).strip(), str(m['Subject']).strip()
            p = c.post('/api/concierge/propose', headers=owner, json={'verb': 'regular_agent', 'key': it['key'], 'table': True, 'exact': True, 'press': True,
                                                                     'text': words, 'line_id': 'l-fyi'}).json()
            r = c.post(f"/api/operations/{p['id']}/execute", headers=owner, json={'version': p['version']}); answered.set()
            assert r.status_code == 200 and r.json()['status'] == 'done', r.text
            t = s.get_task(r.json()['outcome']['taskId'])
            assert goal_of(t) == str(m.get('TriageTitle') or '').strip() and goal_of(t) not in (body, subject), goal_of(t)
            end = time.time() + 15
            while not any(words in a for a in asked) and time.time() < end: time.sleep(0.05)
            heard = next(a for a in asked if words in a)
            head = next((ln for ln in heard.splitlines() if ln.startswith('The task: ')), '')
            assert head == (f'The task: {goal_of(t)}' if goal_of(t) else ''), head
            assert heard.count(body) == heard.count(f'⟦{body}⟧') >= 1 and heard.index(body) < heard.rindex(words), heard[-1500:]
    finally:
        answered.set()
        for x in list(terminal.SESSIONS.values()):
            try: x.close()
            except Exception: pass
