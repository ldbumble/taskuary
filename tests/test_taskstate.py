"""One state per task for the Tasks list and the Board (T1-T9, the owner, 2026-09-25): the rail's rules and words,
decided once on the server."""
import unittest

from taskuary import buttons, taskstate, terminal
from taskuary.store import MemoryStore


def task(s, **kw):
    tid = s.create_task({'Title': 'Fix the export', 'Kind': kw.pop('Kind', 'coding'), 'Status': kw.pop('Status', 'open')}, 'o')
    if kw: s.update_task(tid, kw, kw.pop('by', 'o') if 'by' in kw else 'o')
    return tid


def row(s, tid, **extra): return {**s.get_task(tid), **extra}
def card_waits(s, tid):
    "A reply its agent wrote waits for his Send: its card stands in the task's chat (the row every surface reads whether one waits)."
    from taskuary import chatlog
    rid = s.add_review({'TaskId': tid, 'Kind': 'draft_reply', 'DraftText': 'Hi Ray - fixed.', 'Status': 'pending'}); chatlog.settled()
    return rid


class StateTests(unittest.TestCase):
    def test_the_list_says_what_the_rail_says(self):
        s = MemoryStore()
        t = task(s, Assignee='agent:coding')
        self.assertEqual(taskstate.state(s, row(s, t)), 'queued')                      # handed on, nothing started
        s.tag_task(t, terminal.SAVED, True, 'owner')
        self.assertEqual(taskstate.state(s, row(s, t)), 'saved')                       # you ended its session
        s.tag_task(t, terminal.SAVED, False, 'owner'); s.tag_task(t, terminal.INTERRUPTED, True, 'shutdown')
        self.assertEqual(taskstate.state(s, row(s, t)), 'stopped')                     # it ended without finishing
        self.assertEqual(taskstate.state(s, row(s, task(s))), 'yours')                 # nobody was handed it

    def test_a_live_session_is_working_or_waiting_on_you(self):
        s = MemoryStore(); t = task(s)
        self.assertEqual(taskstate.state(s, row(s, t), {'alive': True, 'waiting': False}), 'working')
        self.assertEqual(taskstate.state(s, row(s, t), {'alive': True, 'waiting': True}), 'blocked')

    def test_a_parked_agent_over_its_drafted_reply_is_the_reply_waiting(self):
        # the email walk, 2026-10-29: one Board card said "agent waiting on you" and "ready to send" - the rail said the reply
        s = MemoryStore(); t = task(s, Kind='general')
        parked, asking = {'alive': True, 'waiting': True, 'state': 'parked'}, {'alive': True, 'waiting': True, 'state': 'asking', 'request': {'text': 'Which date?'}}
        card_waits(s, t)
        self.assertEqual(taskstate.state(s, row(s, t), parked), 'approve')
        self.assertEqual(taskstate.column('approve'), 'agentdone')
        self.assertEqual(taskstate.state(s, row(s, t), asking), 'blocked')      # a question still outranks it
        t = task(s, Kind='general')                                               # ...another chat, with no card
        # ...A CHAT SESSION THAT NEVER BEGAN A TURN IS NO AGENT AT REST (recorded on the real CLI, 2026-11-13: a start refused behind Trust left
        # its session open, parked - "agent done", Mark done lit, over a chat holding only the sender's message): it reads as with no session
        self.assertEqual(taskstate.state(s, row(s, t), parked), 'yours')
        # ...and a chat turn that drafted nothing and asked nothing is done for now, never waiting on you (the owner, 2026-11-07)
        from taskuary import general
        s.add_comment(t, 'assistant', general.ASSISTANT_TYPE, 'Nothing to do here - it is already booked.')
        self.assertEqual(taskstate.state(s, row(s, t), parked), 'agentdone')
        self.assertEqual(taskstate.state(s, row(s, task(s)), parked), 'blocked')                         # a coding agent parked still waits on you

    def test_a_coding_agent_parked_over_its_reply_reads_as_a_chat_s_does_to_every_reader(self):
        # the audit, 2026-11-10: read with no session in hand (the rail, the story), a coding agent parked over the reply it set up read "stopped -
        # ran on this and left without finishing it" off the transcript an earlier session filed, where its page and a chat read approve
        from unittest import mock
        from taskuary import funnel
        s = MemoryStore(); t = task(s, Assignee='agent:coding')
        s.add_transcript(t, 'old', 'Agent: looked at it', 'coding', '.', 'ext-1', brain='claude')
        class Parked:
            task_id, alive, sid, started, store = t, True, 'live-1', '2026-11-10 09:00:00', s
            def waiting(self): return True
            def info(self, details=True): return {'sid': self.sid, 'alive': True, 'waiting': True, 'state': 'parked', 'request': None, 'mode': 'full'}
        with mock.patch.dict(terminal.SESSIONS, {'live-1': Parked()}, clear=True):
            card_waits(s, t)
            st = taskstate.task_state(s, tid=t)
            self.assertEqual((st.key, st.left), ('approve', ''))
            self.assertEqual(funnel.idle_state(s, t)['kind'], 'live', funnel.idle_state(s, t))       # ...never "left without finishing it"

    def test_a_coding_agent_that_answered_and_idled_out_never_left_without_finishing(self):
        """Recorded on the real CLI, 2026-11-16: a coding agent answered, its session idled out (quiet when idle), and its chat's last line
        and its row said "The coding agent ran on this and left without finishing it" - over the answer it had just finished. An agent at rest
        by its own last word (a turn's end) waits on you, as it did live; only one whose record says it stopped is "left"."""
        from unittest import mock
        from taskuary import funnel, workerstate
        s = MemoryStore(); t = task(s, Assignee='agent:coding')
        s.add_transcript(t, 'acp-1', 'Agent: total() adds tax as an amount', 'coding', '.', 'ext-1', brain='claude')
        workerstate.record(s, t, 'acp-1', 'turn_end', text='total() adds tax as an amount')
        workerstate.idled(s, t, 'acp-1')                     # ...its process closed quietly, as ACPCoding.idle_out closes it
        with mock.patch.dict(terminal.SESSIONS, {}, clear=True):
            got = funnel.idle_state(s, t)
            self.assertNotEqual(got['kind'], 'left', got)
            self.assertNotIn('without finishing', got['line'])
            self.assertIn('finished its turn', got['line'])

    def test_a_done_task_continued_is_live_work_but_a_stale_terminal_is_not(self):
        s = MemoryStore(); t = task(s); s.update_task(t, {'Status': 'done'}, 'owner')
        closed = s.get_task(t)['ClosedAt']
        self.assertEqual(taskstate.state(s, row(s, t), {'alive': True, 'started': '2999-01-01 00:00:00'}), 'working')
        self.assertEqual(taskstate.state(s, row(s, t), {'alive': True, 'started': '2000-01-01 00:00:00'}), 'closed')
        self.assertTrue(closed)

    def test_a_reply_ready_and_a_task_waiting_on_them_are_different_things(self):
        s = MemoryStore(); t = task(s, Status='waiting')
        self.assertEqual(taskstate.state(s, row(s, t)), 'theirs')
        rid = card_waits(s, t)
        self.assertEqual(taskstate.state(s, row(s, t)), 'approve')

    def test_a_queued_start_stays_waiting_to_start_even_when_it_failed(self):
        s = MemoryStore(); t = task(s, Assignee='agent:coding')
        self.assertEqual(taskstate.state(s, row(s, t), queued={'State': 'failed'}), 'queued')

    def test_a_new_sender_s_held_task_reads_held_never_waiting_to_start(self):
        # 2026-11-17: a stranger's task read "waiting to start" on the chip, the list and the Board - as if it would start by itself -
        # while only the phone said it was held; nothing starts on it until the owner trusts the sender
        from taskuary.ingest import HOLD_TAG
        s = MemoryStore(); t = task(s, Kind='general', Assignee='agent:general')
        s.tag_task(t, HOLD_TAG, True, 'router')
        self.assertEqual(taskstate.state(s, row(s, t), queued={'State': 'waiting'}), 'held')
        self.assertEqual(taskstate.state(s, row(s, t)), 'held')
        self.assertEqual(taskstate.column('held'), 'queued')                          # the Board keeps it where it stood
        from taskuary import funnel, lanes                                             # ...and the rail's row, which the phone reads, says it too
        self.assertEqual((funnel.lane_word({'lane': 'queued', 'hold': True}), funnel.mark_for({'lane': 'queued', 'hold': True})),
                         (lanes.word('held'), '🔒'))
        self.assertEqual(taskstate.state(s, row(s, t), {'alive': True, 'waiting': False}), 'working')    # ...an agent at work is at work
        s.tag_task(t, HOLD_TAG, False, 'owner')                                        # Trust lifts it: a plain wait again
        self.assertEqual(taskstate.state(s, row(s, t), queued={'State': 'waiting'}), 'queued')

    def test_who_closed_it_decides_agent_finished(self):
        s = MemoryStore(); t = task(s)
        s.add_comment(t, 'coding', 'agent', 'The agent closed this itself: fixed.')
        s.update_task(t, {'Status': 'done'}, 'coding')
        self.assertEqual(taskstate.state(s, row(s, t)), 'agentdone')
        s.update_task(t, {'Status': 'done'}, 'owner')                                  # you edited it last
        self.assertEqual(taskstate.state(s, row(s, t)), 'closed')

    def test_board_columns(self):
        self.assertEqual([taskstate.column(k) for k in ('queued', 'working', 'blocked', 'saved', 'stopped', 'agentdone', 'approve')],
                         ['queued', 'working', 'blocked', 'left', 'left', 'agentdone', 'agentdone'])
        self.assertIsNone(taskstate.column('yours')); self.assertIsNone(taskstate.column('theirs'))

    def test_how_the_last_run_ended_is_the_state_when_nothing_is_live(self):
        """The run's own word about how it ended (workerstate.ended) - the list and the Board said "on you" over a run that failed or
        was stopped, and "waiting to start" over one that finished (G7, 2026-10-20)."""
        from taskuary import workerstate as ws
        s = MemoryStore()
        def ran(*kinds, **kw):
            t = task(s, **kw)
            for k in kinds: ws.record(s, t, 'r1', k, text='the test database was not reachable' if k == 'failed' else '')
            return t
        self.assertEqual(taskstate.state(s, row(s, ran('working', 'failed'))), 'stopped')
        self.assertEqual(taskstate.state(s, row(s, ran('working', 'stopped'))), 'stopped')
        self.assertEqual(taskstate.state(s, row(s, ran('working', 'finished'))), 'agentdone')
        self.assertEqual(taskstate.state(s, row(s, ran('working', 'finished', Assignee='agent:coding'))), 'agentdone')
        self.assertEqual(taskstate.state(s, row(s, ran('working', 'finished', 'working', 'turn_end'))), 'yours')   # asked for more since
        self.assertEqual(taskstate.state(s, row(s, ran('working', 'turn_end'))), 'yours')                          # silence is not an ending
        t = ran('working', 'stopped'); s.tag_task(t, terminal.SAVED, True, 'owner')
        self.assertEqual(taskstate.state(s, row(s, t)), 'saved')
        self.assertEqual((ws.ended(s, ran('working', 'failed')), ws.ended(s, ran('working', 'turn_end'))), ('failed', None))

    def test_a_stopped_run_or_a_failed_start_needs_him_only_while_a_card_of_his_waits(self):
        """Locked rule 6: needs-him exactly while a card, a question or a sign-in waits. The header read "needs you" over a run that stopped and
        over a start that failed with nothing waiting (seed 31's I3, CI's start_failed): their Try again and Start are lit, no decision of his waits."""
        from taskuary import cardrow, workerstate as ws
        s = MemoryStore()
        stopped = task(s); ws.record(s, stopped, 'r1', 'working'); ws.record(s, stopped, 'r1', 'failed', text='the test database was not reachable')
        failed = task(s, Assignee='agent:coding'); s.enqueue_dispatch(failed, None, 'coding', 'his line'); s.dispatch_failed(failed, 'no CLI here', True)
        for t, key in ((stopped, 'stopped'), (failed, 'start_failed')):
            st = taskstate.status(s, row(s, t))
            self.assertEqual((st['key'], st['on_you'], cardrow.waiting(s, t)), (key, False, None), f'{key}: nothing of his waits')
            card_waits(s, t)
            st = taskstate.status(s, row(s, t))
            self.assertTrue(st['on_you'] and cardrow.waiting(s, t) is not None, f'{key}: a card of his waits - {st}')

    def test_how_its_newest_turn_ended_is_read_off_that_turn_never_off_a_missing_answer(self):
        """A coding turn files no answer: its run ended, its chat's turn row said failed with Try again, and the list and the header read
        "agent finished" - no answer comment read as a finished turn (design rule 2: a reader never infers a state from absence)."""
        import time
        from taskuary import agenttools, general, turnend, workerstate as ws
        s = MemoryStore()
        def turn(t, state, n):
            turnend.begin(s, t, f't:acp-1:{n}', {'started': time.time(), 'text': 'Ran the export tests.'}, state='working', src='test')
            turnend.close_row(s, t, f't:acp-1:{n}', state)
        def coding(*states):
            t = task(s, Assignee='agent:coding'); ws.record(s, t, 'acp-1', 'working'); ws.record(s, t, 'acp-1', 'finished')
            for n, st in enumerate(states): turn(t, st, n)
            return t
        read = lambda t: (taskstate.state(s, row(s, t)), taskstate.status(s, row(s, t))['key'])
        self.assertEqual(read(coding('failed')), ('stopped', 'stopped'), 'a failed coding turn is no finished one')
        self.assertEqual(read(coding('stopped')), ('stopped', 'stopped'), 'nor one he stopped')
        self.assertEqual(read(coding('done')), ('agentdone', 'agentdone'))
        self.assertEqual(read(coding('failed', 'done')), ('agentdone', 'agentdone'), 'a retry that went through is done')
        self.assertEqual(read(coding('done', 'failed')), ('stopped', 'stopped'), 'and a newer failure beats an older finish')
        t = coding('failed'); turnend.begin(s, t, 't:none', {'started': time.time()}, src='test'); turnend.close_row(s, t, 't:none', 'done', was='starting')
        self.assertEqual(read(t), ('stopped', 'stopped'), 'a start that never happened says nothing of how the turn before it ended')
        # ...a chat alike: its answer filed earlier, its newest turn failed
        c = task(s, Kind='general'); s.add_comment(c, 'assistant', general.ASSISTANT_TYPE, 'Booked it.'); turn(c, 'failed', 9)
        self.assertEqual(taskstate.state(s, row(s, c)), 'stopped')
        # ...and his question waiting over the failure is his move (locked rule 6), whatever the turn did
        agenttools.call(s, c, 'ask_owner', {'questions': [{'question': 'Friday or Monday?', 'choices': ['Friday', 'Monday']}]}, {})
        st = taskstate.status(s, row(s, c)); self.assertEqual((st['key'] in ('blocked', 'chat_ready'), st['on_you']), (True, True), st)
        t = coding('failed'); agenttools.call(s, t, 'ask_owner', {'questions': [{'question': 'Which branch?', 'choices': ['main', 'dev']}]}, {})
        st = taskstate.status(s, row(s, t)); self.assertEqual((st['key'], st['on_you']), ('blocked', True), st)



class MakeATaskTests(unittest.TestCase):
    def test_a_message_that_is_already_a_task_is_not_offered_make_a_task(self):
        # the owner, 2026-09-25: "why am i getting make this a task?? it already is" (desktop and the phone's poll)
        from taskuary import concierge
        s = MemoryStore()
        on = lambda item: [c['verb'] for c in concierge.chips_for(s, item)]
        self.assertIn('mine', on({'key': 'msg:7', 'kind': 'asked', 'mid': 7}))
        t = s.create_task({'Title': 'Send the August reports', 'Kind': 'general', 'Status': 'open'}, 'o')
        mine = {'key': 'msg:7', 'kind': 'asked', 'mid': 7, 'tid': t, 'ref': f'TQ-{t:04d}'}
        self.assertNotIn('mine', on(mine))
        self.assertIn('already a task', concierge.cannot(mine, 'mine', s))
        # ...but on a task an agent holds it takes it back, and says so
        s.update_task(t, {'Assignee': 'agent:coding'}, 'o')
        # ONE name per button (buttons.json): the hover says it takes the work back
        took = [c for c in concierge.chips_for(s, mine) if c['verb'] == 'mine']
        self.assertEqual([c['label'] for c in took], [buttons.label('mine')]); self.assertIn('back', took[0]['hint'])

    def test_an_idea_or_an_fyi_that_already_has_its_task_is_not_offered_make_a_task(self):
        # the owner, 2026-10-01: "no Make a task on an item that already IS a task" - an Advisor idea that triage opened a
        # task for, and an fyi filed under a task, still offered it (and the walk's sentence still said "make it a task")
        from taskuary import concierge
        s = MemoryStore()
        on = lambda item: [c['verb'] for c in concierge.chips_for(s, item)]
        self.assertIn('mine', on({'key': 'idea:3', 'kind': 'idea', 'idea': 3, 'title': 'Chase the invoice'}))
        t = s.create_task({'Title': 'Chase the invoice', 'Kind': 'general', 'Status': 'open'}, 'o')
        idea = {'key': 'idea:3', 'kind': 'idea', 'idea': 3, 'tid': t, 'ref': f'TQ-{t:04d}', 'title': 'Chase the invoice'}
        self.assertNotIn('mine', on(idea))
        self.assertNotIn(buttons.label('mine'), concierge.fallback(idea, True))
        s.update_task(t, {'Status': 'done'}, 'o')
        self.assertIn('mine', on(idea), "a closed task is history - new work on it may be a task again")
        live = s.create_task({'Title': 'Payroll notice', 'Kind': 'task', 'Status': 'open'}, 'o')
        fyi = {'key': 'msg:9', 'kind': 'fyi', 'mid': 9, 'tid': live, 'ref': f'TQ-{live:04d}', 'title': 'Payroll notice', 'who': 'Erin Blake'}
        self.assertNotIn(buttons.label('mine'), concierge.fallback(fyi, True))
        self.assertIn('mine', on({**fyi, 'tid': None}))     # ...and on every FYI that is no task yet (the owner, 2026-12-22)

    def test_the_mine_door_on_a_message_with_a_task_returns_that_task_and_makes_no_second(self):
        from unittest import mock
        from fastapi.testclient import TestClient
        from taskuary import server
        s = MemoryStore()
        t = s.create_task({'Title': 'Send the August reports', 'Kind': 'task', 'Status': 'open', 'Assignee': 'owner'}, 'o')
        mid = s.add_message({'ExternalId': 'm1', 'Channel': 'email', 'Subject': 'August reports', 'FromEmail': 'erin@northwind.example',
                             'BodyText': 'Can you send them?', 'TaskId': t, 'Status': 'routed'})
        with mock.patch.object(server, 'store', s):
            r = TestClient(server.app).post(f'/api/messages/{mid}/mine', json={})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()['taskId'], t)
        self.assertEqual(len(s.list_tasks()), 1)


# WHERE A TASK STANDS, SAID ONCE (the owner, 2026-11-24; walks 11-16): the rail, the header, the phone, the day's brief, the Advisor's input, the
# Assistant's facts, triage's open work and Send and close each told "who moves next" their own way - "agent done" right after the email that
# asked Erin something, a question's buttons live after it was answered, a closed question still "open" to the reopened agent
ERIN = 'erin@northwind.example'


def _chat(s, title):
    "A chat task whose agent answered a turn and rests (its run's events, as an idled-out agent leaves them)"
    import json
    from taskuary import general, workerstate as ws
    tid = s.create_task({'Title': title, 'Kind': 'general', 'Status': 'open'}, 'owner')
    s.add_comment(tid, 'owner', general.USER_TYPE, 'Get the vendor numbers.')
    s.add_comment(tid, 'assistant', general.ASSISTANT_TYPE, 'Done my part.')
    ws.record(s, tid, 'sid1', 'working', source='api'); ws.record(s, tid, 'sid1', 'turn_end', text='Done my part.', source='api')
    return tid


class StandingTests(unittest.TestCase):
    def setUp(self):
        self.s = MemoryStore(); self.s.set_setting('owner_email', 'alex@northwind.example', 't')
        # ...her name is the org chart's (calwrite.name_of), never made out of her address (walk 28: "waiting for Buy's input")
        import json
        self.s.set_setting('org_chart', json.dumps([{'email': ERIN, 'name': 'Erin Blake', 'pinned': True}]), 't')

    def surfaces(self, tid) -> dict:
        "What every surface says of task `tid`, each through its own door"
        from taskuary import assistant, card, concierge, context, evening, funnel, remote_assistant
        s, t = self.s, self.s.get_task(tid)
        row = funnel.one_state(s, {'items': [{'tid': tid, 'key': f'task:{tid}', 'kind': 'task', 'lane': 'yours'}]})['items'][0]
        line = lambda txt: next((l for l in txt.splitlines() if f'TQ-{tid:04d}' in l), '')
        return {'key': taskstate.state(s, t), 'header': taskstate.status(s, t)['word'], 'rail': (row['lane'], (row.get('State') or {}).get('word')),
                'phone': remote_assistant.run_state(s, {'tid': tid})['word'], 'brief': evening.stands(s, t, '2000-01-01'),
                'advisor': line(assistant._open(s)), 'assistant': concierge.task_now(s, tid),
                'triage': next((l for l in context.open_items(s) if f'(tid {tid})' in l), ''), 'may_close': card.may_close(s, tid)}

    def test_one_task_in_each_state_reads_the_same_on_every_surface(self):
        from taskuary import waiton, workerstate as ws
        s = self.s
        asks = _chat(s, 'Seat count'); ws.record(s, asks, 'sid1', 'input_needed', text='Is it 25 seats or 250?', source='api')
        erin = _chat(s, 'Vendor spend'); waiton.declare(s, erin, ERIN, 'agent')
        done = _chat(s, 'Old ask')
        mine, theirs, quiet = self.surfaces(asks), self.surfaces(erin), self.surfaces(done)
        # ...his input: the agent's question stands, at rest as live
        self.assertEqual((mine['key'], mine['header'], mine['rail'], mine['phone']),
                         ('blocked', 'waiting for your input', ('blocked', 'waiting for your input'), 'waiting for your input'))
        for k in ('brief', 'advisor', 'assistant', 'triage'): self.assertIn("waiting for your input: the agent's question: Is it 25 seats or 250?", mine[k], k)
        self.assertEqual(mine['may_close'], "the agent's question (Is it 25 seats or 250?)", 'his answer is owed first (J1)')
        # ...somebody else's, by name - never "agent done"
        self.assertEqual((theirs['key'], theirs['header'], theirs['rail'], theirs['phone']),
                         ('theirs', "waiting for Erin's input", ('theirs', "waiting for Erin's input"), "waiting for Erin's input"))
        for k in ('brief', 'advisor', 'assistant', 'triage'): self.assertIn("waiting for Erin's input: an answer from Erin", theirs[k], k)
        self.assertEqual(theirs['may_close'], 'an answer from Erin Blake')
        for k in ('header', 'brief', 'advisor', 'phone'): self.assertNotIn('agent replied', theirs[k], k)
        # ...nobody's: the agent is done for now, and nothing holds the close
        self.assertEqual((quiet['key'], quiet['header'], quiet['phone'], quiet['may_close']), ('agentdone', 'agent replied', 'agent replied', ''))
        for k in ('brief', 'advisor', 'assistant'): self.assertIn('no input awaited from anyone', quiet[k], k)
        self.assertNotIn('waiting for', quiet['triage'])

    def test_a_turn_that_ended_waits_on_him_only_where_a_card_or_its_question_does(self):
        """The owner, 2026-12-09: a task's state is read from facts. A turn that ended - whatever its words said of its job - is done; it waits
        on him exactly while a card set up for his press, or its question to him, stands (tests/contract/test_the_agents_loop_runs_the_turn_contract.py)."""
        import json
        from taskuary import general, workerstate as ws
        s = self.s
        tid = _chat(s, 'Rotate the keys')
        self.assertEqual((taskstate.standing(s, tid)['waits_on'], self.surfaces(tid)['header']), (None, 'agent replied'))
        # ...a card set up for his press is
        rv = s.add_review({'TaskId': tid, 'Kind': 'action', 'Status': 'pending', 'Reason': 'save the new key',
                           'DraftText': json.dumps({'action': 'browser_act', 'what': 'save the new key'})})
        self.assertEqual((taskstate.standing(s, tid)['waits_on'], self.surfaces(tid)['header']), ('you', 'waiting for your input'))
        # ...and so is its question to him
        s.decide_review(rv, 'rejected', None, 'owner'); ws.record(s, tid, 'sid1', 'input_needed', text='Which vault?', source='api')
        self.assertEqual((taskstate.standing(s, tid)['waits_on'], self.surfaces(tid)['header']), ('you', 'waiting for your input'))

    # "AGENT DONE" OVER A QUESTION (his live app; the review, 2026-12-10: not traced - reproduced here as its three shapes). A card or a
    # question that waits is on him, by that fact alone: whatever its words, whichever run asked it, however its turn ended
    def on_him(self, tid, why):
        st = taskstate.status(self.s, self.s.get_task(tid))
        self.assertEqual((taskstate.standing(self.s, tid)['waits_on'], st['on_you'], st['word']), ('you', True, 'waiting for your input'), why)
        self.assertNotIn(st['key'], ('agentdone', 'closed'), why)

    def test_a_questions_card_with_no_words_of_its_own_still_waits_on_him(self):
        from unittest import mock
        from taskuary import agenttools, cardqueue, proposals
        s = self.s; tid = _chat(s, 'Seat count')
        agenttools.call(s, tid, 'ask_owner', {'questions': [{'question': 'Is it 25 seats or 250?', 'choices': ['25', '250']}]}, {})
        self.assertEqual(len(proposals.asks_waiting(s, tid)), 1)
        with mock.patch.object(cardqueue, 'what', return_value=''): self.on_him(tid, 'a card that waits, its words empty')
        self.on_him(tid, 'and as it is worded')

    def test_a_question_asked_on_a_run_that_is_gone_stands_when_a_new_run_is_woken(self):
        "Asked, then its session idled out (or a restart took it); mail woke a NEW run - not him speaking - that asked nothing and ended."
        from taskuary import general, workerstate as ws
        s = self.s; tid = _chat(s, 'Seat count')
        ws.record(s, tid, 'sid1', 'input_needed', text='Is it 25 seats or 250?', source='api'); ws.idled(s, tid, 'sid1')
        self.on_him(tid, 'its session gone')
        ws.record(s, tid, 'sid2', 'working', text=ws.WAKE, source='api')
        self.assertEqual(taskstate.open_question(s, tid)['text'], 'Is it 25 seats or 250?', 'the new run at work: the question is still the task\'s')
        ws.record(s, tid, 'sid2', 'turn_end', text='Filed the invoice.', source='api'); s.add_comment(tid, 'assistant', general.ASSISTANT_TYPE, 'Filed the invoice.')
        self.on_him(tid, 'a new run woken by mail ended over it')
        self.assertEqual(taskstate.state(s, s.get_task(tid), {'alive': True, 'state': 'parked', 'waiting': True, 'sid': 'sid2'}), 'blocked', 'that run still up, at rest')
        self.assertIn("the agent's question: Is it 25 seats or 250?", self.surfaces(tid)['brief'])
        ws.record(s, tid, 'sid2', 'working', source='api')                           # ...his line: he spoke, and the question is answered
        ws.record(s, tid, 'sid2', 'turn_end', text='250 it is.', source='api'); s.add_comment(tid, 'assistant', general.ASSISTANT_TYPE, '250 it is.')
        self.assertEqual((taskstate.open_question(s, tid), taskstate.state(s, s.get_task(tid))), (None, 'agentdone'))

    def test_a_question_card_under_a_turn_that_ended_waits_on_him(self):
        from taskuary import agenttools, general, workerstate as ws
        s = self.s; tid = _chat(s, 'Seat count')
        ws.record(s, tid, 'sid1', 'working', source='api')
        agenttools.call(s, tid, 'ask_owner', {'questions': [{'question': 'Is it 25 seats or 250?', 'choices': ['25', '250']}]}, {})
        ws.record(s, tid, 'sid1', 'turn_end', text='I asked you which.', source='api'); s.add_comment(tid, 'assistant', general.ASSISTANT_TYPE, 'I asked you which.')
        self.on_him(tid, 'its turn ended under its card')
        ws.idled(s, tid, 'sid1'); self.on_him(tid, 'its session gone')
        ws.record(s, tid, 'sid2', 'working', text=ws.WAKE, source='api'); ws.record(s, tid, 'sid2', 'turn_end', text='Filed the invoice.', source='api')
        s.add_comment(tid, 'assistant', general.ASSISTANT_TYPE, 'Filed the invoice.')
        self.on_him(tid, 'a new run woken by mail ended over it')

    def test_the_agents_question_stands_until_he_answers_the_task_closes_or_the_agent_takes_it_back(self):
        from taskuary import agenttools, concierge, workerstate as ws
        s = self.s
        tid = _chat(s, 'Seat count'); ws.record(s, tid, 'sid1', 'input_needed', text='Is it 25 seats or 250?', source='api')
        # ...a later turn woken by mail that did not ask it again leaves it standing (it once vanished at the turn's end - walk 16, J1)
        ws.record(s, tid, 'sid1', 'working', text=ws.WAKE, source='api'); ws.record(s, tid, 'sid1', 'turn_end', text='Filed the invoice.', source='api')
        self.assertEqual(taskstate.standing(s, tid)['waits_on'], 'you')
        # ...the agent withdraws it, with the tool it asked with
        self.assertIn('Withdrawn: Is it 25 seats or 250?', agenttools.call(s, tid, 'ask_owner', {'withdraw': True}, {}))
        self.assertEqual((taskstate.standing(s, tid)['waits_on'], taskstate.state(s, s.get_task(tid))), (None, 'agentdone'))
        # ...or the task closes with it unanswered, said so on the close's row for the day's brief
        ws.record(s, tid, 'sid1', 'input_needed', text='Which vendor first?', source='api')
        self.assertEqual(taskstate.standing(s, tid)['waits_on'], 'you')
        concierge.close_task(s, tid)
        self.assertEqual(taskstate.open_question(s, tid), None, 'a reopened agent reads what the page reads')
        row = s._one("SELECT Detail FROM audit WHERE EntityType='task' AND EntityId=? AND Action='close_from_assistant'", (tid,))
        self.assertIn('Which vendor first?', row['Detail'])

    def test_send_and_close_is_not_offered_under_the_agents_standing_question(self):
        """Walk 18 (L3, S9): the agent drafted the reply to Erin and asked him which seat count is right; "Send and close" stood first under the
        card, though the question stands until he answers, the task closes or the agent takes it back (J1). Send stays; the close waits."""
        from taskuary import agenttools, card, concierge, workerstate as ws
        s = self.s
        tid = _chat(s, 'Seat count')
        mid = s.add_message({'TaskId': tid, 'ExternalId': 'q1', 'Channel': 'email', 'FromName': 'Erin Blake', 'FromEmail': ERIN,
                             'Subject': 'Seats', 'BodyText': 'How many seats?', 'Status': 'routed'})
        rv = s.add_review({'TaskId': tid, 'MessageId': mid, 'Kind': 'draft', 'Status': 'pending', 'DraftText': 'Hi Erin - checking the count.'})
        self.assertEqual(card.may_close(s, tid), '')
        ws.record(s, tid, 'sid1', 'input_needed', text='Is it 25 seats or 250?', source='api')
        self.assertEqual(card.may_close(s, tid), "the agent's question (Is it 25 seats or 250?)")
        item = {'tid': tid, 'rid': rv, 'kind': 'review', 'ref': f'TQ-{tid:04d}', 'draft': True}
        self.assertIn('stays open', concierge.cannot(item, 'send_close', s))
        self.assertIn('Withdrawn', agenttools.call(s, tid, 'ask_owner', {'withdraw': True}, {}))
        self.assertEqual(card.may_close(s, tid), '', 'taken back, nothing holds the close')

    def test_their_answer_or_a_check_back_come_due_moves_it_back_to_the_agent(self):
        from taskuary import checkback, waiton
        s = self.s
        tid = _chat(s, 'Vendor spend'); waiton.declare(s, tid, ERIN, 'agent')
        checkback.set_check(s, tid, 'in 2 days', 'Erin sent the numbers')
        st = taskstate.standing(s, tid)
        self.assertEqual((st['waits_on'], st['who'], bool(st['next'])), ('them', 'Erin Blake', True))
        self.assertIn('checks back', taskstate.said(st))
        s._exec("UPDATE task SET WaitingSince='2026-01-01 09:00:00' WHERE TaskId=?", (tid,))
        def erin_writes(at, body):
            m = s.add_message({'TaskId': tid, 'ExternalId': at, 'Channel': 'email', 'FromName': 'Erin Blake', 'FromEmail': ERIN, 'BodyText': body, 'Status': 'routed'})
            s._exec('UPDATE message SET CreatedAt=? WHERE MessageId=?', (at, m)); waiton.arrived(s, tid, s.get_message(m), m)
        def turn(): ws.record(s, tid, 'sid1', 'working', text=ws.WAKE, source='api'); ws.record(s, tid, 'sid1', 'turn_end', text='Read it.', source='api')
        from taskuary import workerstate as ws
        # ...her holding line moves it to the agent, the wait still standing - triage still sees whose answer it waits for (walk 17, K2)
        erin_writes('2026-01-01 10:00:00', 'Still working on the split - the quote is attached.')
        st = taskstate.standing(s, tid)
        self.assertEqual((st['waits_on'], [x['who'] for x in st['them']]), ('agent', ['Erin Blake']))   # ...named as her line names her (waiton.person)
        self.assertIn("also waiting for Erin's input", taskstate.said(st))
        self.assertNotEqual(taskstate.state(s, s.get_task(tid)), 'theirs')
        # ...the turn that read it still waits on her, and says so again: the wait stands
        ws.record(s, tid, 'sid1', 'working', text=ws.WAKE, source='api'); waiton.declare(s, tid, ERIN, 'agent')
        ws.record(s, tid, 'sid1', 'turn_end', text='Erin is still on the split.', source='api')
        self.assertEqual(taskstate.standing(s, tid)['waits_on'], 'them')
        # ...her real answer moves it to the agent; a turn that reads it and ends leaves the wait standing (walk 19, M2) ...
        s._exec("UPDATE task SET WaitingSince='2026-01-01 11:00:00' WHERE TaskId=?", (tid,))
        erin_writes('2026-01-01 12:00:00', 'More users - we added the sales team.')
        self.assertEqual(taskstate.standing(s, tid)['waits_on'], 'agent')
        turn()
        self.assertEqual((taskstate.standing(s, tid)['waits_on'], s.get_task(tid)['WaitingOn']), ('them', ERIN))
        s._exec("UPDATE task SET CheckBackAt='2000-01-01 09:00:00' WHERE TaskId=?", (tid,))
        self.assertEqual(taskstate.standing(s, tid)['waits_on'], 'agent')

    def test_the_brief_reads_where_it_stands_never_an_unticked_opening_ask(self):
        """Walk 17 (K3): "to-dos left: Post the Ask HN question" - the task's seeded to-do the agent never ticked - read as "held for your
        approval" after he had dismissed the post; and a standing check-back was never said."""
        from taskuary import checkback, evening
        s = self.s
        tid = _chat(s, 'Ask HN post'); s.set_task_checklist(tid, ['Post the Ask HN question'], 'agent')
        checkback.set_check(s, tid, 'in 2 days', 'the post got answers')
        row = evening.stands(s, s.get_task(tid), '2000-01-01')
        self.assertNotIn('Post the Ask HN question', row); self.assertIn('checks back', row)

    def test_agent_declares_whose_input_is_needed_after_a_send(self):
        from taskuary import waiton
        s = self.s
        tid = _chat(s, 'Vendor spend')
        s.add_review({'TaskId': tid, 'Kind': 'slot', 'Status': 'sent', 'Deliver': '{"to": ["Erin Blake <erin@northwind.example>"]}'})
        waiton.declare(s, tid, ERIN)
        self.assertEqual(self.surfaces(tid)['header'], "waiting for Erin's input")
        other = _chat(s, 'FYI sent')
        self.assertEqual(taskstate.standing(s, other)['waits_on'], None, 'a mail that asked nothing awaits nothing')


def test_a_walk_holding_the_store_lock_and_a_page_reading_a_task_never_deadlock(tmp_path):
    """The real-click walk, Python 3.10 (2026-12-11): the server hung at the 2nd-3rd Next, every press after it with no error. Next holds the
    store's write lock and builds the rail's TaskStates; the page's task read was inside a TaskState property waiting for that store lock.
    functools.cached_property before 3.12 holds ONE RLock per property for EVERY instance while it computes - Next's `key` waited on the page's
    `key` of another task, the page waited on Next's store lock. Each thread here takes its lock in the order the live ones did."""
    import threading
    from taskuary import funnel, railwalk
    from taskuary.store import SQLiteStore
    s = SQLiteStore(str(tmp_path / 'walk.db')); s.set_setting('funnel_hours', '72', 'fixture'); funnel.invalidate(); funnel.forget_states()
    from datetime import datetime
    now = datetime.now().replace(microsecond=0).isoformat(sep=' ')
    tids = []
    for i, who in enumerate(('erin@northwind.example', 'ray@vendor.example')):
        tid = s.create_task({'Title': f'Export {i}', 'Kind': 'coding', 'Status': 'open', 'Assignee': 'agent:codex'}, 'triage')
        s.add_message({'TaskId': tid, 'ExternalId': f'x:{i}', 'ConversationId': f'c:{i}', 'Channel': 'email', 'Subject': f'Export {i}',
                       'FromName': 'A Person', 'FromEmail': who, 'SentAt': now, 'BodyText': 'Please look at this.', 'Status': 'routed'})
        tids.append(tid)
    s.reconcile_processing_membership(fixed_now=now)
    page_in, walk_locked, done = threading.Event(), threading.Event(), []
    get_task = s.get_task

    def page_get_task(tid, *a, **kw):
        if threading.current_thread().name == 'page' and not page_in.is_set():
            page_in.set(); walk_locked.wait(2)            # ...inside the page's TaskState property, Next takes the store's lock
            with s.lock: return get_task(tid, *a, **kw)  # ...and the page's read needs it
        return get_task(tid, *a, **kw)
    s.get_task = page_get_task

    def page(): taskstate.TaskState(s, tid=tids[1]).key; done.append('page')
    def walk():
        page_in.wait(2)
        with s.lock: walk_locked.set(); railwalk.next(s)
        done.append('walk')
    threads = [threading.Thread(target=page, name='page', daemon=True), threading.Thread(target=walk, name='walk', daemon=True)]
    for th in threads: th.start()
    for th in threads: th.join(15)
    assert sorted(done) == ['page', 'walk'], f'deadlocked: only {done} finished'
    s.close()


if __name__ == '__main__': unittest.main()


def test_a_card_that_waits_outranks_an_input_still_being_handed_over():
    """Rule 6, a slow runner (2026-12-14): an input handed to its agent stood "on its way" after the turn that took it had already put its
    card up - and the task read working over the card that waited on him."""
    from taskuary import turnend
    s = MemoryStore(); tid = task(s, Kind='general')
    turnend.start(s, tid, handed=True)
    try:
        assert taskstate.working(s, tid), 'a hand-over with nothing waiting is at work'
        card_waits(s, tid)
        assert not taskstate.working(s, tid), 'a card of his waits: it is his move, whatever is still being handed'
    finally: turnend.unstart(s, tid)


def test_a_state_read_across_another_tasks_write_is_kept(tmp_path, monkeypatch):
    """With agents at work a write lands inside every reading of the rail's states (2026-12-31): once another reader had counted it, not one state
    of the ~260 read across it was kept, and the next reading began again. Only the task that was written is read again."""
    from taskuary import chatlog
    from taskuary.store import SQLiteStore
    s = SQLiteStore(str(tmp_path / 'states.db'))
    try:
        tids = [task(s, Kind='general') for _ in range(5)]
        s.reconcile_processing_membership(); assert chatlog.settled(30); s.reconcile_processing_membership()
        read, real = [], taskstate.status
        def status(store, t, *a, **k):
            read.append(t['TaskId'])
            if len(read) == 1:                            # ...an agent's step on the last task, and another reader of the states counts it
                s.add_comment(tids[-1], 'coding', 'agent', 'a step'); assert chatlog.settled(30); taskstate._kept(s)
            return real(store, t, *a, **k)
        monkeypatch.setattr(taskstate, 'status', status)
        first = taskstate.statuses(s, tids, ())
        read.clear(); read.append(0)
        again = taskstate.statuses(s, tids, ())
        assert read[1:] == [tids[-1]], f'read again: {read[1:]}'
        assert {t: x['key'] for t, x in first.items()} == {t: x['key'] for t, x in again.items()}
    finally: s.close()
