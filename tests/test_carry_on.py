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

    def arrives(self, s, room=True, tick=False):
        "A colleague's new work lands on the stopped coding task (or, `tick`, the waiting room's clock comes round) -> the session start asked for."
        from taskuary import waitroom
        with mock.patch.object(terminal, 'start_on_task', return_value={}) as start, mock.patch.object(ingest, 'has_room', return_value=room):
            waitroom.tick(s) if tick else ingested(s, mail(**AGAIN))
        return start

    def test_a_stopped_coding_task_reopens_its_own_session_told_what_came_in(self):
        "By the one road (general.to_agent -> the waiting room -> waitroom.reopen_coding), as a typed line and an approval reach it."
        s = store(); tid = coding_task(s, self.cwd)
        args, kw = self.arrives(s).call_args
        self.assertEqual((args[1], args[2], kw['actor']), (tid, 'coder', 'router'))
        self.assertEqual((kw['resume'], kw['cwd'], kw['brain']), ('cli-conv-1', self.cwd, 'cli:claude'))      # its own session, not a fresh one
        self.assertIn(AGAIN['body'], kw['instruction'])
        self.assertFalse(s.waiting_notes(tid))                                                      # handed over, once
        self.assertTrue(s._rows("SELECT 1 FROM heard WHERE TaskId=? AND Kind='turn'", (tid,)))      # ...and the hand-over is the ledger's
        self.assertIsNone(s.get_dispatch(tid)); self.assertFalse(turnend.starting(s, tid))

    def test_a_reopen_that_finds_no_room_keeps_its_turn_and_takes_it_when_there_is(self):
        s = store(); tid = coding_task(s, self.cwd)
        self.assertFalse(self.arrives(s, room=False).called)
        self.assertEqual(len(s.waiting_notes(tid)), 1)                                              # kept, never "Continue picks it up" over nothing
        self.assertFalse([c for c in s.list_comments(tid) if 'Continue picks it up' in c['Body']])
        start = self.arrives(s, tick=True)
        self.assertEqual(start.call_args.kwargs['resume'], 'cli-conv-1'); self.assertIn(AGAIN['body'], start.call_args.kwargs['instruction'])
        self.assertFalse(s.waiting_notes(tid))

    def test_not_when_coding_starts_are_switched_off_and_the_task_says_why_once(self):
        s = store(coding_auto_enabled='0'); tid = coding_task(s, self.cwd)
        self.assertFalse(self.arrives(s).called); self.assertFalse(s.waiting_notes(tid))
        self.assertEqual(len([c for c in s.list_comments(tid) if c['Body'].startswith(ingest.NOT_STARTED)]), 1)

    def test_a_checkout_that_is_gone_starts_a_fresh_session_on_the_handover_never_nothing(self):
        s = store(); tid = coding_task(s, self.cwd + '-gone')
        kw = self.arrives(s).call_args.kwargs
        self.assertIsNone(kw.get('resume')); self.assertIn(AGAIN['body'], kw['instruction'])
        self.assertFalse(s.waiting_notes(tid))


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

    def test_a_line_its_open_task_already_had_is_no_fyi_when_the_task_is_closed(self):
        """His live app, 2026-12-28: a mail filed onto his open task was read and answered by its agent; he marked the task done and the same
        mail came back as an FYI. Only what arrives after the close is news there."""
        from datetime import datetime
        from taskuary import processing_unread as pu
        s = store(); tid = finished_task(s); s.set_setting(pu.FILED_SINCE, '2026-01-01 00:00:00', 't')
        pic, _ = arrived(s, mail(**PICTURE), 'fyi')
        s._exec("UPDATE message SET CreatedAt='2026-11-02 09:00:00' WHERE MessageId=?", (pic['message_id'],))
        closed = lambda at: (s._exec('UPDATE task SET ClosedAt=? WHERE TaskId=?', (at, tid)), [c['mid'] for c in pu.filed_news(s, datetime(2026, 11, 2, 12))])[1]
        self.assertEqual(closed('2026-11-02 09:10:00'), [])                   # it was on the task before he closed it
        self.assertEqual(closed('2026-11-02 08:50:00'), [pic['message_id']])  # ...and one that came after the close still shows

    def test_all_read_on_filed_news_receipts_only_the_visible_mail(self):
        from taskuary import processing_unread as pu
        s = store(); tid = finished_task(s)
        s.set_setting(pu.FILED_SINCE, '2026-01-01 00:00:00', 't')
        stamp = '2026-11-16 09:00:00'
        s.reconcile_processing_membership(fixed_now=stamp)
        s.activate_processing_reads(fixed_now=stamp, live_state=[])
        first, _ = arrived(s, mail(**WORDS), 'fyi')
        next_mail, _ = arrived(s, mail(**{**WORDS, 'external_id': 'x4', 'sent_at': '2026-10-28 12:30:00'}), 'fyi')
        s.set_funnel_state('filed:' + str(first['message_id']), 'done')
        ids = {r['LocalId'] for r in s._rows("SELECT LocalId FROM processing_read_receipt WHERE EntityKind='message' AND Origin='explicit_done'")}
        self.assertIn(str(first['message_id']), ids)
        self.assertNotIn(str(next_mail['message_id']), ids)
        self.assertEqual(s.get_task(tid)['Status'], 'done')

    def test_a_line_filed_on_a_closed_task_is_titled_by_its_own_subject_and_names_the_task_apart(self):
        # the owner, 2026-12-11: the row read "<who> wrote on <task> (closed): <first line>", the subject faint under it, the line again below
        from datetime import datetime
        from taskuary import processing_unread as pu
        s = store(); tid = finished_task(s); s.set_setting(pu.FILED_SINCE, '2026-01-01 00:00:00', 't')
        arrived(s, mail(**WORDS, subject='Re: September numbers'), 'fyi')
        [c] = pu.filed_news(s, datetime.now())
        self.assertEqual((c['title'], c['who'], c['kept_title']), ('Re: September numbers', 'Erin Blake', s.get_task(tid)['Title']))
        self.assertNotIn('wrote on', c['title'])
        arrived(s, mail(**{**WORDS, 'external_id': 'x4', 'sent_at': '2026-10-28 12:30:00'}, subject=''), 'fyi')
        [c] = pu.filed_news(s, datetime.now())
        self.assertEqual(c['title'], WORDS['body'])                              # ...no subject: its first line stands for one


if __name__ == '__main__': unittest.main()




# ONE ROAD, ONE STORED QUEUE (design gap 7): a mail reaches its task's agent by general.to_agent alone, which tells it, queues it on the stored
# dispatch row, or starts it - whatever triage called the line. What the old roads did: a list in memory and a thread asleep on `busy`
def Chat(s, tid, busy=False):
    "A chat agent's live session: at work or at rest, each turn it is handed kept with what that turn is told (the events past its cursor)."
    from taskuary import events
    ses = mock.Mock(busy=busy, alive=True, sid='sid1', turns=[], task_id=tid)
    def turn(text, *a, **kw):
        told, upto = events.take(s, tid)
        ses.turns.append('\n\n'.join(x for x in (text, told) if x)); events.commit(s, tid, upto)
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
        self.assertLess(fresh.turns[0].index(AGAIN['body']), fresh.turns[0].index(MORE['body']), 'in the order they came')
        self.assertIsNone(s.get_dispatch(tid))

    def test_no_turn_is_owed_without_a_real_event_and_every_owed_row_carries_its_input(self):
        """Locked rule 3, design gate item 10: what wakes the agent is a real event - new mail on its task, a check-back it set, his line, his
        press. A turn owed behind the turn at work is that event's, written down; an event with nothing in it (a mail a turn already took)
        owes no turn of Taskuary's."""
        from taskuary import events
        s = store(); tid = worked_task(s); ses = Chat(s, tid, busy=True)
        owed = lambda: (q := s.get_dispatch(tid)) and q.get('Turn') == general.TURN_OWED and q
        a, b = self.live(ses)
        with a, b:
            general.event_in(s, tid, '')
            self.assertFalse(owed(), 'nothing came in: no turn is owed')
            ingested(s, mail(**MORE))
            self.assertTrue(owed()); self.assertIn(MORE['body'], events.take(s, tid)[0], 'the row owes the mail, past the cursor')
            events.commit(s, tid, events.top(s, tid)); s.clear_dispatch(tid)
            general.event_in(s, tid, 'Your check-back: has Erin Blake answered about the August totals?')
            self.assertTrue(owed())
            self.assertTrue(owed().get('Brief') or events.pending(s, tid), 'the check-back rides the turn it owes')
        self.assertEqual(ses.turns, [], 'nothing is told over the turn at work')

    def owed_then_restart(self):
        "A mail found its agent's turn at work, a turn is owed on the row, and the app restarted: no session, only the store."
        s = store(); tid = worked_task(s)
        a, b = self.live(Chat(s, tid, busy=True))
        with a, b: ingested(s, mail(**MORE))
        self.assertEqual(s.get_dispatch(tid)['Turn'], general.TURN_OWED)
        return s, tid

    def test_queued_checkbacks_keep_a_shorter_instruction_through_retry(self):
        from taskuary import checkback
        s = store(); tid = worked_task(s)
        with mock.patch.object(general, 'starting', return_value=True):
            for what in ('Check stock. Ask for a quote', 'Check stock', 'Check stock'):
                self.assertEqual(checkback.fire(s, tid, what), 'queued')
            self.assertEqual(general.run_owed(s, tid), 'queued')
        s.dispatch_failed(tid, 'handoff failed', permanent=True)
        self.assertTrue(s.dispatch_retry(tid))
        with mock.patch.object(general, 'to_agent', return_value='told') as handoff:
            for _ in range(2): general.run_owed(s, tid)
            handoff.assert_called_once()
            rows = general.woke_rows(handoff.call_args.args[2])
            self.assertEqual([r['words'] for r in rows], ['Check stock. Ask for a quote.', 'Check stock.'])
        self.assertIsNone(s.get_dispatch(tid))

    def test_owed_handoff_keeps_work_added_while_it_runs(self):
        for replace in (False, True):
            with self.subTest(replace=replace):
                s = store(); tid = worked_task(s)
                general._owe(s, tid, brief='First')
                heard = []
                def deliver(st, task, said, *args, **kw):
                    heard.append(said)
                    if len(heard) == 1:
                        if replace: st.clear_dispatch(task)
                        general._owe(st, task, brief='Second')
                    return 'told'
                with mock.patch.object(general, 'to_agent', side_effect=deliver):
                    general.run_owed(s, tid)
                    self.assertEqual((s.get_dispatch(tid) or {}).get('Brief'), 'Second')
                    for _ in range(2): general.run_owed(s, tid)
                self.assertEqual(heard, ['First', 'Second'])
                self.assertIsNone(s.get_dispatch(tid))

    def test_late_prompt_failure_keeps_the_next_wakes_joined_lines(self):
        from taskuary import taskstate
        s = store(); tid = worked_task(s)
        workers, heard, delivered = [], [], []
        def send(words, **kwargs):
            if words == 'First':
                for line in ('Second', 'Third'):
                    general.follow_up(s, tid, said=line, heard=lambda w=line: heard.append(w), cut=True)
                raise RuntimeError('first prompt refused')
            delivered.append(words)
        with mock.patch.dict(general._STARTING, clear=True), \
             mock.patch.object(general, 'start_session') as session, \
             mock.patch.object(general.threading.Thread, 'start', autospec=True) as launch:
            launch.side_effect = lambda worker: workers.append(worker) if worker.name == f'follow-up-{tid}' else None
            session.return_value.send_prompt.side_effect = send
            general.follow_up(s, tid, said='First', cut=True, wait=True)
            self.assertEqual(len(workers), 1)
            self.assertEqual(taskstate.status(s, s.get_task(tid))['key'], 'working')
            workers[0].run()
            self.assertFalse(turnend.starting(s, tid))
        self.assertEqual(delivered, ['Second\n\nThird'])
        self.assertEqual(heard, ['Second', 'Third'])

    def test_follow_up_worker_launch_failure_leaves_retry_free_to_deliver(self):
        s = store(); tid = worked_task(s)
        general._owe(s, tid, brief='Review the revised draft')
        with mock.patch.object(ingest, 'has_room', return_value=True), \
             mock.patch.object(general, 'start_session') as session, \
             mock.patch.object(general.threading.Thread, 'start', autospec=True) as launch:
            def refuse(worker):
                if worker.name == f'follow-up-{tid}': raise RuntimeError('worker unavailable')
            launch.side_effect = refuse
            self.assertEqual(general.run_owed(s, tid), 'failed')
            self.assertEqual(s.get_dispatch(tid)['State'], 'failed')
            self.assertFalse(general.at_work(s, tid))
            general.run_owed(s, tid)
            session.assert_not_called()
            self.assertTrue(s.dispatch_retry(tid))
            launch.side_effect = lambda worker: worker.run() if worker.name == f'follow-up-{tid}' else None
            for _ in range(2): general.run_owed(s, tid)
            session.return_value.send_prompt.assert_called_once()
            self.assertIn('Review the revised draft', session.return_value.send_prompt.call_args.args[0])
            self.assertIsNone(s.get_dispatch(tid))

    def test_failed_owed_turn_waits_for_retry_even_when_a_slot_frees(self):
        s = store(); tid = worked_task(s)
        general._owe(s, tid, brief='Review the revised draft')
        s.dispatch_failed(tid, 'handoff failed', permanent=True)
        with mock.patch.object(general, 'to_agent', return_value='told') as handoff:
            for _ in range(2): general.run_owed(s, tid)
            handoff.assert_not_called()
            self.assertEqual(s.get_dispatch(tid)['State'], 'failed')
            self.assertTrue(s.dispatch_retry(tid))
            for _ in range(2): general.run_owed(s, tid)
            handoff.assert_called_once()
            self.assertIsNone(s.get_dispatch(tid))

    def test_a_turn_owed_behind_its_own_agent_is_not_a_start_waiting_for_room(self):
        "The review's I3: after a mail and a restart the header read 'waiting to start', his move, with no card. A full house's row still does."
        from taskuary import taskstate
        s, tid = self.owed_then_restart()
        self.assertNotIn(taskstate.status(s, s.get_task(tid))['key'], ('queued', 'start_failed'))
        s.clear_dispatch(tid)
        with mock.patch.object(ingest, 'has_room', return_value=False): ingested(s, mail(**AGAIN))
        self.assertEqual(taskstate.state(s, s.get_task(tid), None, s.get_dispatch(tid)), 'queued', 'a start that waits for room says so')

    def test_a_turn_that_ends_between_the_look_at_it_and_the_row_owed_still_runs_the_row(self):
        """The timing: the mail finds its agent's turn at work, the turn ends - its end drains a queue the row is not in yet - and only then
        is the row written. Nothing else would ever run it: the queue is drained for it."""
        from taskuary import blackboard
        s = store(); tid = worked_task(s); ses = Chat(s, tid, busy=True)
        def ends(*a):
            ses.busy = False; blackboard.drain(s)           # ...the turn's end, and its drain (blackboard.freed), before the row exists
            return False
        ses.steer.side_effect = ends
        a, b = self.live(ses)
        with a, b, mock.patch.object(blackboard, 'drain_later', lambda st, delay=0: blackboard.drain(st)):      # ...the timer, run in place
            ingested(s, mail(**MORE))
            self.assertTrue(settled(lambda: ses.turns), 'the turn owed in that window never ran')
            self.assertTrue(settled(lambda: s.get_dispatch(tid) is None))
        self.assertEqual(len(ses.turns), 1); self.assertIn(MORE['body'], ses.turns[0])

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

    def ending(self, s, tid):
        "A chat's session that looks alive as it is found, and has ended by the time the turn is put to it (an idle close, a CLI that died)."
        ses = Chat(s, tid); ses.closing = ses.ending = False
        def gone(*a, **k): ses.alive = False; raise general.Ended()
        ses.send_prompt.side_effect = gone
        return ses

    def failed_lines(self, s, tid): return [c['Body'] for c in s.list_comments(tid, internal=True) if "Couldn't start" in c['Body'] or 'could not be told' in c['Body']]

    def test_a_wake_on_a_session_just_closing_goes_once_to_a_fresh_one(self):
        """The wake found the agent's session alive, it ended, and the owner read "Couldn't start: this assistant session has ended", Start lit,
        his mail waiting for a press - where a line he types there goes to a fresh session by itself. Every wake does now, and none says so."""
        from taskuary import checkback
        wakes = {'mail': (lambda s, tid: ingested(s, mail(**AGAIN)), AGAIN['body']),
                 'check-back': (lambda s, tid: checkback.fire(s, tid, 'whether the export landed'), 'whether the export landed'),
                 'press': (lambda s, tid: general.follow_up(s, tid, said='The letter was sent.', wait=True), 'The letter was sent.')}
        for way, (wake, words) in wakes.items():
            for found in ('resting', 'live'):
                if way == 'press' and found == 'live': continue          # ...a live chat's is _next_turn's, the check-back's road
                with self.subTest(way=way, found=found):
                    s = store(); tid = worked_task(s); dying, fresh = self.ending(s, tid), Chat(s, tid)
                    a, b = self.live(dying) if found == 'live' else self.live(None)
                    with a, b, mock.patch.object(ingest, 'has_room', return_value=True), \
                         mock.patch.object(general, 'start_session', side_effect=[fresh] if found == 'live' else [dying, fresh]):
                        wake(s, tid)
                        self.assertTrue(settled(lambda: (fresh.turns or self.failed_lines(s, tid)) and not turnend.starting(s, tid)))
                    self.assertEqual((len(fresh.turns), '\n'.join(fresh.turns).count(words), dying.send_prompt.call_count), (1, 1, 1))
                    self.assertEqual((self.failed_lines(s, tid), s.get_dispatch(tid)), ([], None), 'nothing is said, and no press is left to him')

    def test_a_wake_whose_fresh_session_ends_too_is_said_once_and_kept_for_start(self):
        s = store(); tid = worked_task(s); two = [self.ending(s, tid), self.ending(s, tid)]
        a, b = self.live(None)
        with a, b, mock.patch.object(ingest, 'has_room', return_value=True), mock.patch.object(general, 'start_session', side_effect=two) as start:
            ingested(s, mail(**AGAIN))
            self.assertTrue(settled(lambda: self.failed_lines(s, tid) and not turnend.starting(s, tid)))
        self.assertEqual((start.call_count, len(self.failed_lines(s, tid)), s.get_dispatch(tid)['State']), (2, 1, 'failed'))
        self.assertTrue(general._unheard(s, tid), 'the mail is still to be told')

    def test_a_wake_on_a_session_he_closed_or_a_turn_that_began_is_never_said_again(self):
        "Closed on purpose, nothing starts again; and a turn whose AI was asked is never handed to a second session, however it failed."
        for shut, e in ((True, general.Ended()), (False, RuntimeError('the CLI exited: its session has ended'))):
            s = store(); tid = worked_task(s); ses = Chat(s, tid); ses.closing, ses.ending = shut, False; ses.send_prompt.side_effect = e
            with mock.patch.object(general, 'start_session', return_value=ses) as start: general.follow_up(s, tid, said='The letter was sent.', wait=True)
            self.assertEqual((start.call_count, ses.send_prompt.call_count), (1, 1))

    def test_a_shared_tasks_second_turn_whose_session_ended_is_owed_alone(self):
        "Two agents: the first answered, and the session ended as the other's turn was put to it - the whole hand-over was said to a fresh one again."
        from taskuary import brainroute, browserview, debate, events
        s = store(); tid = worked_task(s); said = []
        ses = mock.Mock(store=s, task_id=tid, alive=True, ending=False, closing=False, busy=False, last=1, waiting_turns=0, upto=0)
        def turn(text, *a, exchange=None, **k):
            said.append(text)
            if len(said) > 1: raise general.Ended()
            import threading
            exchange.update(reply='Done.', speaker='Codex', next=['cli:claude', 'm'], at=1, cancel=threading.Event()); return 'Done.'
        ses._send_prompt.side_effect = turn
        with mock.patch.object(debate, 'unreviewed', return_value={}), mock.patch.object(brainroute, 'off', return_value=''), \
             mock.patch.object(browserview, 'handing', return_value=False), mock.patch.object(events, 'resting', return_value=False), \
             mock.patch.object(general, 'start_session') as start:
            self.assertEqual(general.told_live(s, tid, mock.Mock(send_prompt=lambda t, **k: debate.exchange(ses, {}, t, **k)), 'Go on'), 'Done.')
        start.assert_not_called()
        self.assertEqual((len(said), s.get_dispatch(tid)['Turn'], s.get_dispatch(tid)['Brief']), (2, general.TURN_OWED, said[1]))

    def test_a_check_back_come_due_takes_the_same_road(self):
        from taskuary import checkback
        s = store(); tid = worked_task(s); ses = Chat(s, tid)
        a, b = self.live(ses)
        with a, b:
            checkback.fire(s, tid, 'whether the export landed')
            self.assertTrue(settled(lambda: ses.turns))
        self.assertIn('whether the export landed', ses.turns[0])

    def test_two_roads_opening_a_resting_agent_at_once_open_one_session(self):
        """The press-after-restart shape (seed 58): his press wakes the agent whose call the restart took (follow_up), while his line typed
        before the restart starts again on the session that ended under it (say_line's second try). Both looked for a live session, found none
        and opened one each: two runs live, both turns told the same events - the agent woken twice. The second now gets the first's."""
        import threading
        s = store(); tid = worked_task(s)
        made, second_in = [], threading.Event()
        class Opening:
            "A session that takes its time coming up: the first waits there until the second road has come in, or a second has passed."
            mode, alive, busy, pick, browser_wanted, resume_notice, spoke = 'assistant', True, False, 'cli:claude', False, '', False
            def __init__(self, store, task_id, *a, sid=None):
                self.task_id, self.sid, self.started = task_id, sid or f'run{len(made) + 1}', '2026-12-11 09:00:00'
                made.append(self)
                if len(made) == 1: second_in.wait(1.0)
                else: second_in.set()
        got = []
        roads = [threading.Thread(target=lambda: got.append(general.start_session(s, tid, actor='owner'))) for _ in range(2)]
        try:
            with mock.patch.object(general, 'GeneralSession', Opening):
                roads[0].start()
                self.assertTrue(settled(lambda: made, 2), 'the first road never began opening')
                roads[1].start()
                for r in roads: r.join(5)
            self.assertEqual((len(made), len(got)), (1, 2), 'one session is opened for the two roads')
            self.assertIs(got[0], got[1], 'the second road takes the session the first opened')
            self.assertEqual([x for x in terminal.SESSIONS.values() if getattr(x, 'task_id', None) == tid], [made[0]])
        finally:
            for x in made: terminal.SESSIONS.pop(x.sid, None)

    def test_a_hand_over_that_fails_is_said_once_in_the_one_line_with_start_lit(self):
        "A check-back, a mail's owed turn, a fold: each said a failed wake its own way, or not at all - one line now, the queue's, Start lit."
        from taskuary import blackboard, checkback
        no = RuntimeError('no CLI login')
        for way in (lambda s, tid: checkback.fire(s, tid, 'whether the export landed'),
                    lambda s, tid: (general._owe(s, tid, brief='Gail Moreno wrote again'), general.run_owed(s, tid)),
                    lambda s, tid: ingest.folded_in(s, tid, tid, 'the same job', [])):
            s = store(); tid = worked_task(s)
            with mock.patch.object(general, 'to_agent', side_effect=no), mock.patch.object(ingest, '_reach', return_value=True): way(s, tid)
            said = [c['Body'] for c in s.list_comments(tid) if c['Body'].startswith("Couldn't")]
            self.assertEqual(said, [blackboard.failed_line(no)], [c['Body'] for c in s.list_comments(tid)][-3:])
            self.assertEqual((s.get_dispatch(tid) or {}).get('State'), 'failed', 'kept on its row: Start tries again')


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


class WhatTheOldRoadsPinnedTests(unittest.TestCase):
    "The behaviour the tests of the six deleted roads pinned, on the one road - each named for what it keeps."
    def told(self, s, m, intent='task', wrote=True, **patches):
        "-> each hand-over the arrival made by the one road (general.to_agent): [(task, words)]"
        with mock.patch.object(general, 'to_agent', return_value='told') as told: ingested(s, m, intent, wrote)
        return [(c.args[1], c.args[2]) for c in told.call_args_list]

    def test_a_line_on_a_start_still_queued_starts_nothing_and_says_nothing(self):
        # ...the queued start opens on the task with every message on it: "No agent started" stood under "Waiting its turn"
        s = store(); tid = worked_task(s); s.enqueue_dispatch(tid, None, 'assistant', 'slot')
        self.assertEqual(self.told(s, mail(**AGAIN)), [])
        self.assertIsNone(s.get_dispatch(tid)['Turn'])
        self.assertFalse([c for c in s.list_comments(tid) if c['Body'].startswith(ingest.NOT_STARTED)])

    def test_the_answer_the_task_waits_on_reaches_its_agent_whatever_triage_read(self):
        # walk 18: her holding reply, read fyi, "woke" the task and reached no agent
        from taskuary import waiton
        s = store(); tid = worked_task(s)
        waiton.declare(s, tid, 'gail@northwind.example', 'agent')
        s._exec("UPDATE task SET WaitingSince='2026-01-01 09:00:00' WHERE TaskId=?", (tid,))
        gail = dict(external_id='x3', from_email='gail@northwind.example', from_name='Gail Moreno', sent_at='2026-10-28 10:00',
                    body='Still working on the split - the quote is in the picture.')
        self.assertEqual(self.told(s, mail(**gail), intent='fyi'), [(tid, '')])

    def test_a_reason_is_matched_by_its_code_so_its_words_can_change(self):
        s = store(answer_to_agent='off'); tid = worked_task(s)
        with mock.patch.dict(ingest.WHY, {'off': 'you turned off passing new lines to agents'}):
            why = ingest.reach_why(s, tid, mail(**AGAIN), None, {'intent': 'task'}, 'general')
            self.assertEqual((why, ingest.code_of(why)), ('you turned off passing new lines to agents', 'off'))
            self.assertEqual(self.told(s, mail(**AGAIN)), [])
        self.assertFalse([c for c in s.list_comments(tid) if c['Body'].startswith(ingest.NOT_STARTED)])

    def test_a_dismissed_tasks_live_agent_is_not_handed_the_line(self):
        s = store(); tid = worked_task(s); s.update_task(tid, {'Status': 'dropped'}, 't'); s.audit('task', tid, ingest.FOLDED, 't')
        with mock.patch.object(general, 'session_for', return_value=mock.Mock(busy=True)):
            self.assertEqual(ingest.code_of(ingest.reach_why(s, tid, mail(**AGAIN), None, {'intent': 'task'}, 'general')), 'closed')
            with mock.patch.object(general, 'to_agent') as told:
                self.assertFalse(ingest.thread_moved(s, tid, mail(**AGAIN), None, {'intent': 'task'}, 'router'))
        told.assert_not_called()

    def coding(self, s):
        tid = worked_task(s); s.update_task(tid, {'Kind': 'coding'}, 't')
        s.upsert_agent('coder', 'coding', 'cli', json.dumps({'cmd': 'claude'}))
        s.add_transcript(tid, 'sid1', 'fixed the import', agent='coder', cwd=tempfile.mkdtemp(), ext_id='cli-conv-1', brain='cli:claude')
        return tid

    def test_a_stopped_or_live_coding_agent_is_told_each_line_in_its_senders_words_in_the_order_they_came(self):
        # ...by the waiting room, which reopens an ended session, waits for room and never types into a chooser (waitroom.state) - one place
        from taskuary import waitroom
        for live in (False, True):
            with self.subTest(live=live):
                s = store(); tid = self.coding(s); notes = []
                with mock.patch.dict(terminal.SESSIONS, {'p1': Live(tid)} if live else {}, clear=True), \
                     mock.patch.object(waitroom, 'add', lambda st, t, text, *a, **k: notes.append(text)):
                    ingested(s, mail(**AGAIN)); ingested(s, mail(**MORE), intent='fyi')
                self.assertEqual(len(notes), 2)
                self.assertIn(AGAIN['body'], notes[0]); self.assertIn(MORE['body'], notes[1]); self.assertIn("not the owner's", notes[0])
                self.assertFalse(turnend.starting(s, tid), 'its hand-over is through')

    def test_a_coding_agent_is_not_carried_on_where_coding_starts_are_switched_off_and_the_task_says_why(self):
        s = store(coding_auto_enabled='0'); tid = self.coding(s)
        self.assertEqual(self.told(s, mail(**AGAIN)), [])
        self.assertEqual(len([c for c in s.list_comments(tid) if c['Body'].startswith(ingest.NOT_STARTED)]), 1)

    def test_a_wake_whose_events_a_turn_took_already_says_nothing_twice(self):
        # ...two hand-overs for one mail (a burst, the queue and its own turn's end): the second finds nothing past the cursor
        s = store(); tid = worked_task(s); ses = Chat(s, tid)
        a, b = OneRoadTests.live(self, ses)
        with a, b:
            ingested(s, mail(**AGAIN))
            self.assertTrue(settled(lambda: ses.turns and not turnend.starting(s, tid)))
            self.assertEqual(general.to_agent(s, tid, '', 'router', event=True), 'told')
            self.assertTrue(settled(lambda: len(ses.turns) == 2 and not turnend.starting(s, tid)))
        self.assertIn(AGAIN['body'], ses.turns[0]); self.assertEqual(ses.turns[1], '', 'nothing left to say: the real session ends such a turn unsaid')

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
        later = f'First asked: {self.GOAL}'                                   # ...a later turn says it as what it is: the first ask
        # ...each later mail is a turn of the kept conversation: the goal at its head, once, and the mail once - and the goal is not reset
        for m in self.LATER:
            with mock.patch('taskuary.ingest._spawn'), mock.patch.object(senders, 'wrote_to', return_value=True), \
                 mock.patch.object(general, 'provider_options', return_value=[{'pick': 'cli:claude', 'type': 'cli'}]):
                ingest_message(s, mail(**m), llm=llm_says(refines=True, task_title='Price the second and third sites'))
            told = general.turn_events(s, tid, events.top(s, tid))
            self.assertTrue(told.startswith(later + '\n\n'), told); self.assertEqual((told.count(self.GOAL), told.count(m['body'])), (1, 1), told)
            self.assertFalse([x['body'] for x in self.LATER if x is not m and x['body'] in told], 'a mail an earlier turn was told is not told again')
            events.commit(s, tid, events.top(s, tid))
            self.assertEqual(goal_of(s.get_task(tid)), self.GOAL)
        # ...his line: the newest update on the same goal
        s.update_task(tid, {'Title': 'Price two sites', 'Goal': 'never written here'}, 't')
        told = general.turn_events(s, tid, events.top(s, tid), his=self.HIS)
        self.assertTrue(told.startswith(later + '\n\n'), told); self.assertEqual((told.count(self.GOAL), told.count(self.HIS)), (1, 1), told)
        # ...THE CODING ROAD: an ACP session's turn (Codex or OpenCode behind an AI card)
        acp = acpcoding.ACPCoding.__new__(acpcoding.ACPCoding)
        acp.store, acp.task_id, acp.sid, acp.frozen = s, tid, 'c1', None
        with mock.patch.object(general, 'take_kept'):
            text = acp._begins([], f'While you were working, the owner queued 1 note for you, oldest first: (1) {self.HIS}')[0]
        self.assertTrue(text.startswith(later), text); self.assertEqual((text.count(self.GOAL), text.count(self.HIS)), (1, 1), text)
        self.assertEqual(general.on_goal(s, tid, text), text, 'said once, however many doors a turn passes')
        # ...and its seed, a coding conversation's first turn, is headed with the same goal - not the title it has by now
        from taskuary import terminal
        self.assertTrue(terminal.seed_text(s, tid).startswith(f'TASK TQ-{tid:04d} - {self.GOAL}.'))

    def test_a_later_turn_says_the_first_ask_and_his_latest_line_as_such(self):
        """Adversary, 2026-12-11: "The task: draft three posts" headed the turn that said "post the mp4 now", and the agent went on
        drafting. A later turn says the goal as his first ask, and his newest line beside it where the turn itself does not carry it."""
        s = store(); s.set_setting('owner_email', 'alex@northwind.example', 't')
        tid = s.create_task({'Title': 'Launch posts', 'Goal': 'draft three posts', 'Kind': 'general', 'Status': 'open', 'OriginBase': 'owner'}, 'owner')
        s.add_comment(tid, 'owner', general.USER_TYPE, 'draft three posts'); s.add_comment(tid, 'owner', general.USER_TYPE, 'post the mp4 now')
        told = general.on_goal(s, tid, general._turn_only(s, tid, 'post the mp4 now'))
        self.assertTrue(told.startswith('First asked: draft three posts\n\n'), told)
        self.assertEqual(told.count('post the mp4 now'), 1, told); self.assertNotIn('The task:', told)
        woke = general.on_goal(s, tid, 'Card pressed: the LinkedIn post went.')       # ...a turn his line did not start
        self.assertTrue(woke.startswith('First asked: draft three posts\nHis latest line: post the mp4 now\n\n'), woke)

    def test_every_turn_is_told_what_its_task_made_never_only_after_a_failure(self):
        """The blank-slate review, 2026-12-13: what the task had made was said only on Try again, a start queued on setup and a cut turn - on
        an ordinary later turn the agent asked for "the mp4 in that folder" and said there was none, three sitting there. Every turn's facts
        carry it: a later turn (a chat's and a coding session's alike, on_goal) and a conversation said afresh (prompt_parts) - once."""
        from taskuary import outputs
        s = store(); s.set_setting('owner_email', 'alex@northwind.example', 't')
        tid = s.create_task({'Title': 'Launch posts', 'Goal': 'draft three posts', 'Kind': 'general', 'Status': 'open', 'OriginBase': 'owner'}, 'owner')
        with tempfile.TemporaryDirectory() as d, mock.patch.object(outputs, 'folder', lambda t: __import__('pathlib').Path(d)):
            (__import__('pathlib').Path(d) / 'tour.mp4').write_bytes(b'x')
            told = general.on_goal(s, tid, general._turn_only(s, tid, 'post it now'))
            self.assertEqual(told.count('tour.mp4'), 1, told)
            self.assertEqual(general.on_goal(s, tid, told), told, 'said once, however many doors a turn passes')
            system, late, user = general.prompt_parts(s, tid)
            self.assertEqual(' '.join([system, *late, user]).count('tour.mp4'), 1)
            # ...and never in what a session freezes for its later turns: frozen, it said a removed file, and a new one twice (Codex, 2026-12-13)
            self.assertNotIn('tour.mp4', ' '.join([system, *late]))

    def test_his_long_line_reaches_the_turn_whole(self):
        "His line of 12,345 characters was cut at 8,000 with no word of where the rest was; its event says it whole, so this road does too."
        s = store(); tid = s.create_task({'Title': 'Paste', 'Kind': 'general', 'Status': 'open', 'OriginBase': 'owner'}, 'owner')
        his = ('row,' * 3087)[:12_345]
        told = general._turn_only(s, tid, his)
        self.assertIn(his, told); self.assertNotIn('trimmed', told)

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
                self.assertTrue(later.startswith(f'First asked: {read}\n' if read else '') and later.count('First asked: ') == bool(read), later)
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
        for told in said(): self.assertNotIn('The task: ', told); self.assertNotIn('First asked: ', told); self.assertNotIn(self.GOAL, told)
        origin.raise_to(s, tid, 'trusted', 'owner')
        first, later, seed = said()
        self.assertTrue(first.startswith(f'The task: {self.GOAL}\n') and later.startswith(f'First asked: {self.GOAL}\n\n'), (first[:200], later))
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


def test_his_press_that_lands_between_the_calls_look_and_its_wait_is_its_answer():
    """A slow runner, 2026-12-14: the call looked, its card waited; his press landed before the wait's own look, the wait found nothing left
    to wait on, and the call was told its wait ended before what came of it - over a card he had answered."""
    from unittest import mock
    from taskuary import agenttools
    from taskuary.store import MemoryStore
    from taskuary.testing import Factory
    s = MemoryStore(); f = Factory(s)
    tid = f.task(title='Launch moved', kind='general')
    rid = s.add_review({'TaskId': tid, 'Kind': 'draft_reply', 'Status': 'pending', 'Channel': 'email', 'DraftText': 'It moved to Friday.'})
    real = agenttools.wait_for
    def late(store, t, rids, gone=None):
        store.decide_review(rid, 'rejected', None, 'owner', 'not this week')        # ...his press, in the gap
        return real(store, t, rids, gone)
    with mock.patch.object(agenttools, 'wait_for', late):
        got = agenttools.held(s, tid, '{"review": %d}' % rid, [rid], type('S', (), {'alive': True})())
    assert 'the wait at its card ended' not in got and str(rid) in got, got


def test_old_goal_in_wake_does_not_hide_changed_owner_scope():
    s = store()
    tid = s.create_task({'Title': 'Price three sites', 'Kind': 'general', 'Status': 'open', 'OriginBase': 'owner'}, 'owner')
    s.add_comment(tid, 'owner', general.USER_TYPE, 'Only price two sites')
    text = general.on_goal(s, tid, 'Check-back on Price three sites')
    assert text.count('Price three sites') == text.count('Only price two sites') == 1
    assert general.on_goal(s, tid, text) == text


def test_fresh_harness_after_a_scope_change_gets_the_same_open_work():
    from taskuary import context, events, memory, terminal
    s = store()
    goal = 'Get quotes for three sites'
    revision = 'Only the first two sites. No orders.'
    amendment = 'The revised deadline is Friday.'
    tid = s.create_task({'Title': goal, 'Kind': 'general', 'Status': 'open', 'OriginBase': 'owner'}, 'owner')
    s.set_setting('owner_email', 'alex@northwind.example', 'owner')
    s.add_comment(tid, 'owner', general.USER_TYPE, revision)
    events.commit(s, tid, events.top(s, tid))
    mid = s.add_message(dict(TaskId=tid, Channel='email', ExternalId='rev', ConversationId='quotes',
                             FromEmail='erin@northwind.example', FromName='Erin Blake', Subject='Revised quote deadline',
                             SentAt='2026-11-10 10:00:00', BodyText=amendment, Status='routed'))
    s.add_route(mid, tid, 'attach', None, 'triage', [], 'triage', verdict={'intent': 'task', 'sender_class': 'person'})
    with mock.patch('taskuary.origin.withheld', return_value=set()):
        resumed = general.turn_events(s, tid, events.top(s, tid))
        assert all(word in resumed for word in (goal, revision, amendment))
        events.commit(s, tid, events.top(s, tid))
        fresh = general.prompt_parts(s, tid, turn=True, upto=events.top(s, tid))[2] + memory.of_task(s, tid)
        cli = terminal.seed_text(s, tid) + context.build(s, tid)
        for brief in (fresh, cli):
            for fact in (goal, revision, amendment, f'm{mid}', 'Revised quote deadline'):
                assert fact in brief, fact
    with mock.patch('taskuary.origin.withheld', return_value={mid}):
        from taskuary import owed
        assert not owed.lines(s, tid)
