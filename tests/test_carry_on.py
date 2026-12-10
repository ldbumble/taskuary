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
    def test_new_work_carries_the_stopped_conversation_on(self):
        s = store(); tid = finished_task(s)
        out, spawned = ingested(s, mail(**AGAIN))
        self.assertEqual(out['task_id'], tid)
        self.assertEqual(spawned, ['_continue_general'])                     # the same conversation - no _auto_general, no second agent
        self.assertNotEqual(s.get_task(tid)['Status'], 'done')
        self.assertTrue(any('carries on its conversation here by itself' in c['Body'] for c in s.list_comments(tid)))
        self.assertTrue(any(a['Action'] == 'auto_continue' for a in s._rows('SELECT * FROM audit WHERE EntityId=?', (str(tid),))))
        self.assertTrue(turnend.starting(s, tid)); turnend.unstart(s, tid)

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

    def test_a_reason_is_matched_by_its_code_so_its_words_can_change(self):
        # the roads that keep quiet compared the sentences themselves, in four lists over four files: one reworded sentence and a
        # switched-off line would have been said as "No agent started", a first agent never started. One table, matched by code
        s = store(); tid = finished_task(s)
        s.set_setting('answer_to_agent', 'off', 't')
        with mock.patch.dict(ingest.WHY, {'off': 'you turned off passing new lines to agents'}):
            why = ingest.carry_on_why(s, tid, mail(**AGAIN), None, {'intent': 'task'})
            self.assertEqual((why, ingest.code_of(why)), ('you turned off passing new lines to agents', 'off'))
            self.assertEqual(ingested(s, mail(**AGAIN))[1], [])
        self.assertFalse([c for c in s.list_comments(tid) if c['Body'].startswith(ingest.NOT_STARTED)])

    def test_not_when_the_owner_switched_unattended_starts_off(self):
        s = store(); tid = finished_task(s)
        s.set_setting('general_auto_enabled', '0', 't')
        _out, spawned = ingested(s, mail(**AGAIN))
        self.assertEqual(spawned, [])
        self.assertTrue(ingest.carry_on_why(s, tid, mail(**AGAIN), None, {'intent': 'task'}))

    def test_the_owners_off_switch_for_lines_to_agents_holds_a_carry_on_too(self):
        # ONE GATE (2026-11-10): answer_to_agent=off stopped a pass-in and a wake but carried a stopped conversation on - quiet, as on those roads
        s = store(); tid = finished_task(s)
        s.set_setting('answer_to_agent', 'off', 't')
        self.assertEqual(ingested(s, mail(**AGAIN))[1], [])
        self.assertEqual(ingest.carry_on_why(s, tid, mail(**AGAIN), None, {'intent': 'task'}), 'passing lines to the agent is switched off')
        self.assertFalse([c for c in s.list_comments(tid) if c['Body'].startswith(ingest.NOT_STARTED)])

    def test_a_dismissed_task_starts_nothing_and_says_nothing(self):
        # ...FOLDED into another (ingest.folded): one he let go is still his, and a line owed him reopens it (test_reopened_arrives_now)
        s = store(); tid = finished_task(s); s.update_task(tid, {'Status': 'dropped'}, 't'); s.audit('task', tid, ingest.FOLDED, 't')
        with mock.patch.object(senders, 'wrote_to', return_value=True):
            self.assertFalse(ingest._carry_on(s, tid, mail(**AGAIN), None, {'intent': 'task'}, 't'))
        self.assertFalse([c for c in s.list_comments(tid) if c['Body'].startswith(ingest.NOT_STARTED)])

    def test_a_question_is_the_agents_replan_not_a_second_drafter(self):
        # ...one drafter on a task its agent works (the owner, 2026-11-09): the quick writer's draft of the same line was withdrawn as stale
        s = store(); finished_task(s)
        _out, spawned = ingested(s, mail(**{**AGAIN, 'body': 'Did you get my last note?'}), intent='reply_only')
        self.assertNotIn('_continue_general', spawned)
        self.assertEqual(spawned, ['_replan_general'])

    def test_the_answer_the_task_waits_on_reaches_its_agent_whatever_triage_read(self):
        """Walk 18 (L1): the agent asked Gail for the vendor split and waited on her; her holding reply with the quote's picture "woke" the
        task, but triage read it fyi, nothing passed it on, and the chip read "agent done" - the picture was read only when the next mail came
        6 minutes later. The answer it waits on goes to its agent as it arrives; until a turn runs it never reads "agent done"."""
        from taskuary import taskstate, waiton
        s = store()
        out, _ = ingested(s, mail())
        tid = out['task_id']; turnend.unstart(s, tid)
        s.add_comment(tid, 'owner', general.USER_TYPE, 'Can you draft a pilot plan for the new box?')
        s.add_comment(tid, 'assistant', general.ASSISTANT_TYPE, 'Asked Gail for the vendor split; waiting on her.')
        waiton.declare(s, tid, 'gail@northwind.example', 'agent')
        s._exec("UPDATE task SET WaitingSince='2026-01-01 09:00:00' WHERE TaskId=?", (tid,))       # ...asked a while before she answers
        gail = dict(external_id='x3', from_email='gail@northwind.example', from_name='Gail Moreno', sent_at='2026-10-28 10:00',
                    body='Still working on the split - the quote is in the picture.')
        out, spawned = ingested(s, mail(**gail), intent='fyi')
        self.assertEqual((out['task_id'], spawned), (tid, ['_continue_general']))
        self.assertTrue(any('answered what it waits on' in c['Body'] for c in s.list_comments(tid)))
        turnend.unstart(s, tid)
        self.assertEqual(taskstate.standing(s, tid)['waits_on'], 'agent')
        self.assertEqual(taskstate.state(s, s.get_task(tid)), 'queued', 'its agent owes the next move: never "agent done"')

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

    def test_a_coding_task_with_no_saved_session_waits_for_the_owners_continue(self):
        s = store(); tid = finished_task(s)
        s.update_task(tid, {'Kind': 'coding'}, 't')
        self.assertEqual(ingest.carry_on_why(s, tid, mail(**AGAIN), None, {'intent': 'task'}), 'no saved coding session to reopen')

    def test_the_turn_is_continue_told_what_came_in(self):
        s = store(); tid = finished_task(s)
        ses = mock.Mock()
        with mock.patch.object(general, 'start_session', return_value=ses) as start, \
             mock.patch.object(continuity, 'news_block', return_value='NEW SINCE YOUR LAST TURN: one message'):
            turnend.start(s, tid)
            ingest._continue_general(s, tid)
        self.assertEqual(start.call_args.kwargs.get('actor'), 'router')
        args, kw = ses.send_prompt.call_args
        # the news IS the turn, filed as Taskuary's brief (2026-11-03) - and never Resume's "the owner chose Resume": nobody pressed it (2026-11-09)
        self.assertEqual(args[0], 'NEW SINCE YOUR LAST TURN: one message\n\n' + ingest.CARRY_ON_PROMPT)
        self.assertEqual((kw.get('brief'), 'delivery_instructions' in kw), (True, False))
        self.assertFalse(turnend.starting(s, tid))

    def test_a_full_house_queues_the_carry_on_and_a_free_slot_runs_it(self):
        # ..."type to carry on" in a full house was a start nobody picked up (the owner, 2026-11-10: "job of agent is to be helpful and do as
        # much as possible"): it waits its turn like a fresh start, and the drain carries the conversation on
        from taskuary import blackboard
        s = store(); tid = finished_task(s)
        with mock.patch.object(ingest, 'has_room', return_value=False):
            _out, spawned = ingested(s, mail(**AGAIN))
            ingested(s, mail(**{**AGAIN, 'external_id': 'x9', 'body': 'And the third site too, please.'}))
        bodies = [c['Body'] for c in s.list_comments(tid)]
        self.assertEqual((spawned, s.get_dispatch(tid)['Turn']), ([], 'carry_on'))
        self.assertEqual(len([b for b in bodies if b.startswith('Waiting its turn:')]), 1)                   # a burst waits as one turn
        self.assertFalse([b for b in bodies if 'type to carry on' in b or b.startswith(ingest.NOT_STARTED)])
        ses = mock.Mock()
        with mock.patch.object(ingest, 'has_room', return_value=True), mock.patch.object(general, 'start_session', return_value=ses), \
             mock.patch.object(continuity, 'news_block', return_value='NEW SINCE YOUR LAST TURN: two messages'):
            blackboard.drain(s)
        self.assertEqual(ses.send_prompt.call_args[0][0], 'NEW SINCE YOUR LAST TURN: two messages\n\n' + ingest.CARRY_ON_PROMPT)
        self.assertIsNone(s.get_dispatch(tid)); self.assertFalse(turnend.starting(s, tid))

    def test_a_line_on_a_start_still_queued_says_no_agent_did_not_start(self):
        # a full house queued the task's first start, and the sender wrote again before a slot freed: the line read "No agent started: no
        # conversation to carry on" under "Waiting its turn" - the queued start opens on the task with every message on it, the new one too
        s = store()
        with mock.patch.object(ingest, 'has_room', return_value=False), \
             mock.patch('taskuary.ingest._spawn', side_effect=lambda fn, *a, **k: fn(*a, **k)), \
             mock.patch.object(senders, 'wrote_to', return_value=True), \
             mock.patch.object(general, 'provider_options', return_value=[{'pick': 'cli:claude', 'type': 'cli'}]):
            tid = ingest_message(s, mail(), llm=llm_says())['task_id']
            self.assertEqual(ingest_message(s, mail(**AGAIN), llm=llm_says())['task_id'], tid)
        self.assertIsNotNone(s.get_dispatch(tid))
        self.assertFalse([c['Body'] for c in s.list_comments(tid) if c['Body'].startswith(ingest.NOT_STARTED)])
        self.assertEqual(ingest.code_of(ingest.carry_on_why(s, tid, mail(**AGAIN), None, {'intent': 'task'})), 'queued')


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

    def test_a_stopped_coding_task_reopens_its_own_session(self):
        s = store(); tid = coding_task(s, self.cwd)
        out, spawned = ingested(s, mail(**AGAIN))
        self.assertEqual((out['task_id'], spawned), (tid, ['_continue_coding']))
        self.assertTrue(any('coding agent reopens its own session' in c['Body'] for c in s.list_comments(tid)))
        self.assertTrue(turnend.starting(s, tid))
        # ...BY THE ONE ROAD (general.to_agent -> the waiting room -> waitroom.reopen_coding), as a typed line and an approval reach it: it
        # started the CLI itself, so nothing was written down as heard and a start that found no room was never tried again
        with mock.patch.object(terminal, 'start_on_task', return_value={}) as start, mock.patch.object(ingest, 'has_room', return_value=True): ingest._continue_coding(s, tid)
        args, kw = start.call_args
        self.assertEqual((args[1], args[2], kw['actor']), (tid, 'coder', 'router'))
        self.assertEqual((kw['resume'], kw['cwd'], kw['brain']), ('cli-conv-1', self.cwd, 'cli:claude'))
        self.assertIn(ingest.CARRY_ON_PROMPT, kw['instruction'])                                    # told what came in, in the carry-on's own words
        self.assertFalse(s.waiting_notes(tid))                                                      # handed over, once
        self.assertTrue(s._rows("SELECT 1 FROM heard WHERE TaskId=? AND Kind='turn'", (tid,)))      # ...and the hand-over is the ledger's
        self.assertFalse(turnend.starting(s, tid))

    def test_a_reopen_that_finds_no_room_keeps_its_turn_and_takes_it_when_there_is(self):
        from taskuary import waitroom
        s = store(); tid = coding_task(s, self.cwd)
        with mock.patch.object(terminal, 'start_on_task', return_value={}) as start:
            with mock.patch.object(ingest, 'has_room', return_value=False): ingest._continue_coding(s, tid)
            self.assertFalse(start.called); self.assertEqual(len(s.waiting_notes(tid)), 1)          # kept, never "Continue picks it up" over nothing
            self.assertFalse([c for c in s.list_comments(tid) if 'Continue picks it up' in c['Body']])
            with mock.patch.object(ingest, 'has_room', return_value=True): waitroom.tick(s)
        self.assertEqual(start.call_args.kwargs['resume'], 'cli-conv-1'); self.assertFalse(s.waiting_notes(tid))

    def test_a_full_house_queues_the_reopen_and_a_free_slot_reopens_it(self):
        from taskuary import blackboard
        s = store(); tid = coding_task(s, self.cwd)
        with mock.patch.object(ingest, 'has_room', return_value=False): self.assertEqual(ingested(s, mail(**AGAIN))[1], [])
        self.assertEqual((s.get_dispatch(tid)['Turn'], s.get_dispatch(tid)['Agent']), ('carry_on', 'coder'))
        with mock.patch.object(ingest, 'has_room', return_value=True), mock.patch.object(terminal, 'start_on_task') as start: blackboard.drain(s)
        self.assertEqual(start.call_args.kwargs['resume'], 'cli-conv-1')                                    # its own session, not a fresh one
        self.assertIsNone(s.get_dispatch(tid)); self.assertFalse(turnend.starting(s, tid))

    def test_a_line_whose_session_ended_reopens_it_by_itself(self):
        # ..."Continue picks it up" left the line owed with nothing running (the owner, 2026-11-10: "job of agent is to be helpful and do as much as possible")
        s = store(); tid = coding_task(s, self.cwd)
        try:
            with mock.patch.dict(terminal.SESSIONS, {}, clear=True), mock.patch.object(terminal, 'say_to_task', return_value=False), \
                 mock.patch('taskuary.ingest._spawn') as spawn, mock.patch.object(senders, 'wrote_to', return_value=True):
                ingest._pass_coding(s, tid, {**mail(**AGAIN), 'message_id': None})
            self.assertEqual([c[0][0].__name__ for c in spawn.call_args_list], ['_continue_coding'])
            self.assertFalse([c for c in s.list_comments(tid) if 'Continue picks it up' in c['Body']])
        finally: turnend.unstart(s, tid)

    def test_not_when_coding_starts_are_switched_off(self):
        s = store(coding_auto_enabled='0'); tid = coding_task(s, self.cwd)
        self.assertNotIn('_continue_coding', ingested(s, mail(**AGAIN))[1])
        self.assertTrue(ingest.carry_on_why(s, tid, mail(**AGAIN), None, {'intent': 'task'}))

    def test_not_when_its_checkout_is_gone(self):
        s = store(); tid = coding_task(s, self.cwd + '-gone')
        self.assertIn('no longer exists', ingest.carry_on_why(s, tid, mail(**AGAIN), None, {'intent': 'task'}))


class PassInTests(unittest.TestCase):
    """New related work on a task whose agent is LIVE goes into that session as its next turn - never sent, never a stranger's."""
    def test_a_running_assistant_gets_the_line_queued_as_its_next_turn(self):
        s = store(); tid = finished_task(s)
        ses = mock.Mock(busy=True)
        # ...its running turn ends while the line waits for it: the line goes in then, as the next turn (and with any that joined it)
        with mock.patch.object(general, 'session_for', return_value=ses), mock.patch.object(ingest.time, 'sleep', lambda _s: setattr(ses, 'busy', False)):
            _out, spawned = ingested(s, mail(**AGAIN))
            self.assertEqual(spawned, ['_pass_general'])                    # not a carry-on, not a second agent
            ingest._pass_general(s, tid, mail(**AGAIN))
        args, kw = ses.send_prompt.call_args
        self.assertIn('price the second site', args[0]); self.assertIn("not the owner's", args[0])
        self.assertTrue(kw.get('brief'))                                # Taskuary's brief: the chat shows the line it was handed
        self.assertTrue(any("Passed Erin Blake's new message to the agent" in c['Body'] for c in s.list_comments(tid)))

    def test_a_line_during_a_carried_on_turn_waits_for_that_turn_then_follows_it(self):
        s = store(); tid = finished_task(s)
        ses, looks = mock.Mock(busy=False), []
        def session_for(t):                     # the carried-on turn takes the session on the third look, and ends two looks on
            looks.append(1); ses.busy = 3 <= len(looks) < 5; return ses
        turnend.start(s, tid)
        try:
            with mock.patch.object(general, 'session_for', side_effect=session_for), mock.patch.object(ingest.time, 'sleep'):
                self.assertEqual(ingested(s, mail(**AGAIN))[1], ['_pass_general'])     # queued, not dropped
                ingest._pass_general(s, tid, mail(**AGAIN))
        finally: turnend.unstart(s, tid)
        self.assertGreaterEqual(len(looks), 3); ses.send_prompt.assert_called_once()

    def test_a_line_whose_session_ended_carries_the_conversation_on(self):
        # ...as one whose session ends under it already did, never "type to carry on" (the owner, 2026-11-10: "job of agent is to be
        # helpful and do as much as possible")
        s = store(); tid = finished_task(s); s.update_task(tid, {'Status': 'open'}, 't')
        try:
            with mock.patch.object(general, 'session_for', return_value=None), mock.patch.object(general, 'idled', return_value=False), \
                 mock.patch.object(ingest, '_replan_general') as replan:
                ingest._pass_general(s, tid, mail(**AGAIN))
            self.assertIn('price the second site', replan.call_args[0][2])
            self.assertFalse([c for c in s.list_comments(tid) if 'type to carry on' in c['Body']])
        finally: turnend.unstart(s, tid)

    def test_a_running_coding_agent_has_it_typed_into_its_session(self):
        s = store(); tid = finished_task(s); s.update_task(tid, {'Kind': 'coding'}, 't')
        with mock.patch.dict(terminal.SESSIONS, {'p1': Live(tid)}, clear=True):
            _out, spawned = ingested(s, mail(**AGAIN))
            self.assertEqual(spawned, ['_pass_coding'])
            with mock.patch.object(terminal, 'queue_codex', return_value=False), mock.patch.object(terminal, 'type_into', side_effect=lambda t, x, done=None: done(True)) as typed:
                ingest._pass_coding(s, tid, mail(**AGAIN))
        self.assertIn('price the second site', typed.call_args[0][1])
        self.assertTrue(any("Passed Erin Blake's new message to the agent (typed into" in c['Body'] for c in s.list_comments(tid)))

    def test_a_chooser_on_screen_is_never_typed_into(self):
        s = store(); tid = finished_task(s); s.update_task(tid, {'Kind': 'coding'}, 't')
        with mock.patch.dict(terminal.SESSIONS, {'p1': Live(tid)}, clear=True), mock.patch.object(terminal, 'chooser_in', return_value=True), \
             mock.patch.object(terminal, 'say_to_task') as say:
            ingest._pass_coding(s, tid, mail(**AGAIN))
        say.assert_not_called()

    def test_a_stranger_is_never_typed_into_an_agent(self):
        s = store(); tid = finished_task(s)
        with mock.patch.object(general, 'session_for', return_value=mock.Mock(busy=True)):
            out, spawned = ingested(s, mail(**STRANGER), wrote=False)
        self.assertEqual((out['task_id'], spawned), (tid, []))
        self.assertTrue(any("Sam Rook's new message was not passed to the agent" in c['Body'] and 'waits for you' in c['Body']
                            for c in s.list_comments(tid)))

    def test_a_dismissed_tasks_live_agent_is_not_handed_the_line(self):
        # ONE GATE (2026-11-10): passing in checked no task state at all, while a carry-on held a dismissed task back
        s = store(); tid = finished_task(s); s.update_task(tid, {'Status': 'dropped'}, 't'); s.audit('task', tid, ingest.FOLDED, 't')
        with mock.patch.object(general, 'session_for', return_value=mock.Mock(busy=True)), mock.patch.object(senders, 'wrote_to', return_value=True):
            self.assertEqual(ingest.pass_in_why(s, tid, mail(**AGAIN), None, {'intent': 'task'}), 'the task is closed')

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

    def test_nothing_is_ever_sent(self):
        s = store(); tid = finished_task(s)
        ses = mock.Mock(busy=True)
        with mock.patch.object(general, 'session_for', return_value=ses), mock.patch.object(ingest.time, 'sleep', lambda _s: setattr(ses, 'busy', False)), \
             mock.patch('taskuary.outbound.send_out') as send:
            ingested(s, mail(**AGAIN)); ingest._pass_general(s, tid, mail(**AGAIN))
        send.assert_not_called()
        self.assertFalse([a for a in s._rows('SELECT * FROM audit WHERE EntityId=?', (str(tid),)) if 'sent' in a['Action']])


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
    def test_a_live_coding_agent_is_typed_the_picture_filed_before_the_words_then_the_words(self):
        s = store(); tid = finished_task(s); s.update_task(tid, {'Kind': 'coding'}, 't')
        with mock.patch.dict(terminal.SESSIONS, {'p1': Live(tid)}, clear=True):
            _pic, set_going = picture_then_words(s)
            self.assertEqual([c[0].__name__ for c in set_going], ['_pass_coding', '_pass_coding'])
            with mock.patch.object(terminal, 'queue_codex', return_value=False), mock.patch.object(terminal, 'type_into', side_effect=lambda t, x, done=None: done(True)) as typed:
                for fn, *args in set_going: fn(*args)
        first, second = [c[0][1] for c in typed.call_args_list]
        self.assertIn('/files/shot.png', first); self.assertNotIn('roll-up', first)        # the picture, by its path on this machine
        self.assertIn('The calendar roll-up did not work', second)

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


def test_two_mails_of_one_poll_are_typed_into_a_coding_session_in_the_order_they_came():
    """Two mails of one poll on a coding task whose session was still opening: each pass waited for the opening on its own beat, and the
    one that woke first was typed in first - the second mail above the first."""
    import threading, time
    s = MemoryStore(); tid = s.create_task({'Title': 'Fix login', 'Kind': 'coding', 'Status': 'open'}, 'router')
    live = type('Live', (), {'task_id': tid, 'alive': True, 'accepted': True})()
    typed, done = [], threading.Event()
    def said(st, t, m):
        typed.append(m['body'])
        if len(typed) == 2: done.set()
        return True
    turnend.start(s, tid)
    try:
        with mock.patch.dict(terminal.SESSIONS, {'s-live': live}), mock.patch.object(ingest, '_said_coding', said), \
             mock.patch('taskuary.waitroom._screen', return_value=''):
            ingest._spawn(ingest._pass_coding, s, tid, {'body': 'The first mail.', 'message_id': 11}); time.sleep(0.3)      # the sleep is the point: the two passes' beats are staggered
            ingest._spawn(ingest._pass_coding, s, tid, {'body': 'The second mail.', 'message_id': 12}); time.sleep(0.3)     # the sleep is the point: ...so the second's beat comes first
            turnend.unstart(s, tid)               # the session is up: the second pass's beat comes round first
            assert done.wait(5)
    finally: turnend.unstart(s, tid)
    assert typed == ['The first mail.', 'The second mail.']
    assert not ingest._TYPING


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
