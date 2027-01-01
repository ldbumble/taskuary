"""Continue (A19, the owner, 2026-09-25): a pill on work an agent left - stopped, saved by you, or paused when
Taskuary stopped - for coding and non-coding agents alike, with what to tell it as it picks up."""
import json, threading, unittest
from unittest import mock

from fastapi.testclient import TestClient

from taskuary import buttons, concierge, continuity, messengers, remote_assistant as ra, server, turnend
from taskuary.store import MemoryStore

JID = '15550001234@s.whatsapp.net'


class PillTests(unittest.TestCase):
    def test_it_leads_on_stopped_saved_and_paused_work(self):
        s = MemoryStore()
        for extra in ({'lane': 'stopped'}, {'lane': 'saved'}, {'lane': 'blocked', 'paused': True, 'kind': 'agent'}):
            item = {'key': 'k', 'kind': 'todo', 'tid': 7, 'ref': 'TQ-0007', **extra}
            self.assertEqual(concierge.chips_for(s, item)[0]['label'], 'Continue', extra)
        self.assertNotIn('continue', [c['verb'] for c in concierge.chips_for(s, {'key': 'k', 'kind': 'todo', 'tid': 7, 'lane': 'yours'})])

    def test_finished_work_is_closed_or_opened_not_continued(self):
        """An agent that reported done, its session still on file: the row offered Continue after its close (the owner, 2026-10-18:
        "no keep going if finished") - more for it is said in the task's own box."""
        s = MemoryStore()
        with mock.patch.object(s, 'resumable_session', return_value={'ExtId': 'thread-1'}):
            verbs = [c['verb'] for c in concierge.chips_for(s, {'key': 'k', 'kind': 'agentdone', 'tid': 7, 'ref': 'TQ-0007', 'lane': 'yours'})]
        self.assertNotIn('continue', verbs); self.assertTrue(verbs, 'it still has moves to offer')

    def test_a_general_agent_is_continued_in_its_chat_so_there_is_no_pill(self):
        """Its card's own chat box is the way on (the owner, 2026-09-29), so the row draws no Continue - and the Advisor, offered
        one, picked it: its line was hidden as a move the row could not make, and the owner got no next step at all (2026-10-15)."""
        s = MemoryStore()
        tid = s.create_task({'Title': 'Look into the census dip', 'Kind': 'general', 'Status': 'in_progress'}, 'o')
        for lane in ('stopped', 'saved'):
            verbs = [c['verb'] for c in concierge.chips_for(s, {'key': 'k', 'kind': 'todo', 'tid': tid, 'lane': lane})]
            self.assertNotIn('continue', verbs, lane); self.assertTrue(verbs, 'it still has moves to offer')


class OneRoadTests(unittest.TestCase):
    def test_a_regular_agent_resumes_its_conversation_with_the_note_first(self):
        """A note is a line the owner typed, and takes the one road every typed line takes (general.take_line, 2026-11-10): kept as his, then
        his conversation's next turn - the mail since and the Assistant's words ride as Taskuary's, never in his line."""
        from taskuary import general
        s = MemoryStore()
        tid = s.create_task({'Title': 'Draft the vendor letter', 'Kind': 'general', 'Status': 'open'}, 'o')
        session = mock.Mock(alive=True)
        with mock.patch.object(server, 'store', s), mock.patch('taskuary.general.handles', return_value=True), \
             mock.patch('taskuary.general.provider_options', return_value=['x']), \
             mock.patch('taskuary.general.start_session', return_value=session), \
             mock.patch('threading.Thread', side_effect=lambda target, **k: mock.Mock(start=target)):
            out = TestClient(server.app).post(f'/api/tasks/{tid}/continue-work', json={'note': 'use the new letterhead'}).json()
        self.assertEqual(out['kind'], 'general')
        args, kw = session.send_prompt.call_args
        self.assertEqual(args[0], 'use the new letterhead')
        self.assertEqual(kw['waiting'], general.waiting_lines(s, tid)[0]['id'], 'the line it kept, which the turn takes')

    def test_a_general_continue_says_a_turn_is_coming_until_its_thread_has_run(self):
        """The page reloads /assistant as soon as /continue-work answers - before the thread has a session - and polls only while
        it reads busy or `starting`: unmarked, it never saw the continued turn (the agents walk, 2026-10-26)."""
        from taskuary import general
        s = MemoryStore()
        tid = s.create_task({'Title': 'Compare payroll vendors', 'Kind': 'general', 'Status': 'open'}, 'o')
        held = []
        with mock.patch.object(server, 'store', s), mock.patch('taskuary.general.handles', return_value=True),              mock.patch('taskuary.general.provider_options', return_value=['x']),              mock.patch('taskuary.general.start_session', return_value=mock.Mock()),              mock.patch('threading.Thread', side_effect=lambda target, **k: mock.Mock(start=lambda: held.append(target))):
            TestClient(server.app).post(f'/api/tasks/{tid}/continue-work', json={'note': 'one more thing'})
            self.assertTrue(turnend.starting(s, tid), 'starting from the answer on')
            held[0]()
        self.assertFalse(turnend.starting(s, tid), 'and no longer once the turn has run')

    def test_a_general_continue_writes_the_owners_note_before_it_answers(self):
        """The page reads the conversation the moment /continue-work answers: the note written by the turn, once its CLI had started,
        was missed, and showed seconds later under an agent already "working" (the owner, 0.3.9.51). Kept once, by the one road, before it answers."""
        from taskuary import general
        s = MemoryStore()
        tid = s.create_task({'Title': 'Compare payroll vendors', 'Kind': 'general', 'Status': 'open'}, 'o')
        session, held = mock.Mock(alive=True), []
        with mock.patch.object(server, 'store', s), mock.patch('taskuary.general.handles', return_value=True), \
             mock.patch('taskuary.general.provider_options', return_value=['x']), \
             mock.patch('taskuary.general.start_session', return_value=session), \
             mock.patch('threading.Thread', side_effect=lambda target, **k: mock.Mock(start=lambda: held.append(target))):
            TestClient(server.app).post(f'/api/tasks/{tid}/continue-work', json={'note': 'look at the south office first'})
            self.assertEqual([w['text'] for w in general.waiting_lines(s, tid)], ['look at the south office first'], 'kept before the turn runs')
            self.assertTrue(general.at_work(s, tid), 'and at work from the answer on')
            held[0]()
        self.assertIsNotNone(session.send_prompt.call_args.kwargs['waiting'], 'and the turn does not write it a second time')
        turnend.unstart(s, tid)

    def test_a_picture_with_no_note_is_his_line_too(self):
        """The attach stress round, 2026-11-18: Continue's box lets a picture go with no words ("(images)", the page says), and the server took the
        line road only for a note - the picture was dropped and the agent carried on as if nothing was sent. What he attached is a line of his."""
        from taskuary import config, general, outputs
        s = MemoryStore()
        tid = s.create_task({'Title': 'Draft the vendor letter', 'Kind': 'general', 'Status': 'open'}, 'o')
        up = config.home() / 'attachments' / 'prompt' / '209901' / '20991231-235959-abc123-letterhead.png'
        up.parent.mkdir(parents=True, exist_ok=True); up.write_bytes(b'\x89PNG letterhead'); self.addCleanup(up.unlink, missing_ok=True)
        session = mock.Mock(alive=True)
        with mock.patch.object(server, 'store', s), mock.patch('taskuary.general.handles', return_value=True), \
             mock.patch('taskuary.general.provider_options', return_value=['x']), \
             mock.patch('taskuary.general.start_session', return_value=session), \
             mock.patch('threading.Thread', side_effect=lambda target, **k: mock.Mock(start=target)):
            TestClient(server.app).post(f'/api/tasks/{tid}/continue-work', json={'note': None, 'images': [str(up)]}).json()
        args, kw = session.send_prompt.call_args
        self.assertEqual((args[0], args[1]), ('', [str(outputs.folder(tid) / 'letterhead.png')]))
        self.assertEqual(kw['waiting'], general.waiting_lines(s, tid)[0]['id'], 'his line, kept with its picture')
        general.answered(tid, every=True)

    def test_continue_on_a_session_that_just_ended_goes_to_a_fresh_one(self):
        """The Continue round, 2026-11-18, recorded: a general agent's CLI died mid-turn, and Continue (Try again) was pressed while that session was
        still closing. The press answered "continued", the turn met "this assistant session has ended", and that was logged and said nowhere -
        nothing ran, nothing lit. A typed line in the same spot is handed once to a fresh session (say_line); Continue takes that road too."""
        from taskuary import general
        s = MemoryStore()
        tid = s.create_task({'Title': 'Compare payroll vendors', 'Kind': 'general', 'Status': 'open'}, 'o')
        dying, fresh = mock.Mock(alive=False), mock.Mock(alive=True)
        dying.send_prompt.side_effect = general.Ended()
        with mock.patch.object(server, 'store', s), mock.patch('taskuary.general.handles', return_value=True), \
             mock.patch('taskuary.general.provider_options', return_value=['x']), \
             mock.patch('taskuary.general.start_session', side_effect=[dying, fresh]), \
             mock.patch('threading.Thread', side_effect=lambda target, **k: mock.Mock(start=target)):
            out = TestClient(server.app).post(f'/api/tasks/{tid}/continue-work', json={}).json()
        self.assertTrue(out['continued'])
        args, kw = fresh.send_prompt.call_args
        self.assertTrue(args[0].endswith(continuity.RESUME_PROMPT)); self.assertEqual((kw['brief'], kw['kept']), (True, True))
        self.assertFalse(turnend.starting(s, tid))

    def test_a_coding_agent_reopens_its_own_session_or_a_fresh_one(self):
        from taskuary import general, ingest, terminal
        s = MemoryStore()
        tid = s.create_task({'Title': 'Fix the export', 'Kind': 'coding', 'Status': 'open'}, 'o')
        with mock.patch.object(server, 'store', s), mock.patch('taskuary.general.handles', return_value=False), \
             mock.patch.object(ingest, '_resumable_coding', return_value=({'Agent': 'coding', 'Cwd': '/w', 'ExtId': 'conv-1'}, '')), \
             mock.patch.object(server, '_brainless', return_value=''), mock.patch.object(server, '_refresh_chat_context', return_value={}), \
             mock.patch('threading.Thread', side_effect=lambda target, **k: mock.Mock(start=target)), \
             mock.patch.object(terminal, 'start_on_task', return_value={'sid': 'sid'}) as reopen:
            TestClient(server.app).post(f'/api/tasks/{tid}/continue-work', json={'note': 'run the tests first'}).json()
        self.assertEqual(reopen.call_args.kwargs['resume'], 'conv-1'); self.assertIn('run the tests first', reopen.call_args.kwargs['instruction'])
        general.answered(tid, every=True)
        with mock.patch.object(server, 'store', s), mock.patch('taskuary.general.handles', return_value=False), \
             mock.patch.object(server, '_resumable', return_value=(None, 'no saved session')), \
             mock.patch.object(server, 'continue_task', return_value={'session': 'sid'}) as fresh:
            TestClient(server.app).post(f'/api/tasks/{tid}/continue-work', json={})
        fresh.assert_called_once()

    # HANDED TO ANOTHER AI (the owner, 2026-11-18: "i need way to hand this to new AI agent instead of the one that blocked me"): the AI picked
    # at the task's head takes the conversation on, told what happened so far, and the press is his one line in the chat
    def test_a_pick_while_it_works_waits_for_his_next_prompt(self):
        from taskuary import general, terminal
        s = MemoryStore()
        tid = s.create_task({'Title': 'Compare payroll vendors', 'Kind': 'general', 'Status': 'in_progress'}, 'o')
        old, new = mock.Mock(alive=True, busy=True, sid='old'), mock.Mock(alive=True)
        def stop(store, t): old.busy = False; return True
        ready = [{'pick': 'cli:claude', 'label': 'Claude Code'}, {'pick': 'cli:codex', 'label': 'Codex CLI'}]
        with mock.patch.object(server, 'store', s), mock.patch('taskuary.general.handles', return_value=True),              mock.patch('taskuary.general.provider_options', return_value=['x']), mock.patch('taskuary.general.brain_options', return_value=ready),              mock.patch('taskuary.general.session_for', side_effect=[old, old, new, new, new, new]), mock.patch('taskuary.turnend.stop', side_effect=stop) as stopped,              mock.patch.object(terminal, 'close') as closed, mock.patch('taskuary.general.start_session', return_value=new) as start,              mock.patch('threading.Thread', side_effect=lambda target, **k: mock.Mock(start=target)):
            # ...while it works the pick is his NEXT prompt's (the owner, 2027-01-01: "mid stream or nly for next prompt? probably should be the latter..")
            later = TestClient(server.app).post(f'/api/tasks/{tid}/continue-work', json={'pick': 'cli:codex', 'model': 'gpt-6.2'}).json()
            self.assertEqual((later['continued'], later.get('later')), (False, True)); stopped.assert_not_called(); closed.assert_not_called(); start.assert_not_called()
            self.assertEqual(general.next_ai(s, tid), {'pick': 'cli:codex', 'model': 'gpt-6.2'}); self.assertEqual(general.his_ai(s, tid), ('', ''), 'the one at work is as it was')
            server.to_next_ai(tid, general.next_ai(s, tid))
        stopped.assert_called_once(); closed.assert_called_once_with('old'); self.assertEqual(general.next_ai(s, tid), {})
        self.assertEqual((start.call_args_list[0].kwargs['pick'], start.call_args_list[0].kwargs['model']), ('cli:codex', 'gpt-6.2'))
        self.assertIn('You handed this to Codex CLI (gpt-6.2).', [m['content'][0]['text'] for m in general.press_lines(s, tid)])

    def test_his_next_line_goes_to_the_ai_he_picked_and_says_why_where_it_cannot(self):
        from fastapi import HTTPException
        from taskuary import general, presswait
        s = MemoryStore(); tid = s.create_task({'Title': 'Compare payroll vendors', 'Kind': 'general', 'Status': 'in_progress'}, 'o')
        with mock.patch.object(server, 'store', s), mock.patch.object(general, '_start_line', return_value='sent'), mock.patch.object(server, '_take_ai') as take:
            s.keep_next_ai(tid, 'cli:codex', 'gpt-6.2')
            with mock.patch.object(presswait, 'holding', return_value=True): general.take_line(s, tid, 'Yes, that one')
            take.assert_not_called()                           # an answer to a call held at a card is that call's, on the AI that asked
            general.take_line(s, tid, 'And the total row?'); take.assert_called_once_with(tid, 'cli:codex', 'gpt-6.2')
            s.keep_next_ai(tid, 'cli:codex'); take.side_effect = HTTPException(422, 'That AI is not ready here')
            with self.assertRaisesRegex(ValueError, 'not ready'): general.take_line(s, tid, 'Go on')
            self.assertEqual(general.next_ai(s, tid), {}, 'and his line can go to the one there is')

    def test_picking_the_ai_already_on_the_chat_keeps_its_session_and_goes_on(self):
        from taskuary import general, terminal
        s = MemoryStore()
        tid = s.create_task({'Title': 'Total the vendor sheet', 'Kind': 'general', 'Status': 'in_progress'}, 'o')
        live = mock.Mock(alive=True, busy=False, sid='live', pick='cli:codex', model='gpt-6.2')
        ready = [{'pick': 'cli:claude', 'label': 'Claude Code'}, {'pick': 'cli:codex', 'label': 'Codex CLI'}]
        with mock.patch.object(server, 'store', s), mock.patch('taskuary.general.handles', return_value=True),              mock.patch('taskuary.general.provider_options', return_value=['x']), mock.patch('taskuary.general.brain_options', return_value=ready),              mock.patch('taskuary.general.session_for', return_value=live), mock.patch.object(terminal, 'close') as closed,              mock.patch('taskuary.general.start_session') as start, mock.patch('taskuary.general.to_agent', return_value={}) as took:
            out = TestClient(server.app).post(f'/api/tasks/{tid}/continue-work', json={'pick': 'cli:codex', 'note': 'And the total row?'}).json()
        self.assertTrue(out['continued']); took.assert_called_once()
        closed.assert_not_called(); start.assert_not_called()          # the same AI, its live session: nothing closed, nothing opened again
        self.assertFalse([a for a in s._rows("SELECT Action FROM audit WHERE Action='ai_switched'")], 'no hand-over is said or filed')

    def test_a_bare_pick_of_the_ai_at_work_on_the_chat_only_switches(self):
        """Its turn at work, he picks the SAME AI with no line: nothing was stopped, so nothing is owed - no brief is written into the chat (under
        a card that may wait) and no second turn is queued behind the one running (locked 3, 10)."""
        from taskuary import general, terminal
        s = MemoryStore()
        tid = s.create_task({'Title': 'Total the vendor sheet', 'Kind': 'general', 'Status': 'in_progress'}, 'o')
        live = mock.Mock(alive=True, busy=True, sid='live', pick='cli:codex', model='gpt-6.2')
        ready = [{'pick': 'cli:codex', 'label': 'Codex CLI'}]
        with mock.patch.object(server, 'store', s), mock.patch('taskuary.general.handles', return_value=True),              mock.patch('taskuary.general.provider_options', return_value=['x']), mock.patch('taskuary.general.brain_options', return_value=ready),              mock.patch('taskuary.general.session_for', return_value=live), mock.patch.object(terminal, 'close') as closed,              mock.patch('taskuary.general.say_line') as said:
            out = TestClient(server.app).post(f'/api/tasks/{tid}/continue-work', json={'pick': 'cli:codex'}).json()
        self.assertEqual((out.get('continued'), out.get('switched')), (False, True)); said.assert_not_called(); closed.assert_not_called()
        self.assertFalse([c for c in s.list_comments(tid, internal=True) if general.BRIEF_ACTOR in (c.get('Author'), c.get('Actor'))], 'no brief written into the chat')

    def test_his_line_stopped_then_a_pick_answers_at_once_and_the_line_goes_on_on_the_pick(self):
        """The live order (2026-12-08): his line, its turn at work, his Stop, then another AI picked. The pick waited 71 s on the old session's
        memory call to the gateway, and a pick after a Stop only switched - his line stood unanswered with nothing running (rule 13)."""
        import threading
        from taskuary import clipool, general, handbook, terminal, workerstate as ws
        s = MemoryStore()
        tid = s.create_task({'Title': 'Make a picture of bricks being moulded', 'Kind': 'general', 'Status': 'in_progress'}, 'o')
        s.add_comment(tid, 'owner', general.USER_TYPE, 'Make it look real, bricks coming out of the mould')
        old, new = general.GeneralSession(s, tid), mock.Mock(alive=True, busy=False, sid='new', task_id=tid)
        ws.record(s, tid, old.sid, 'working'); ws.record(s, tid, old.sid, 'stopped', text='stopped')
        gate, answered, learned, said = threading.Event(), threading.Event(), [], []
        def learn(*a, **k): gate.wait(3); learned.append(answered.is_set())
        ready = [{'pick': 'connector:7', 'label': 'HIPAA AI'}, {'pick': 'cli:codex', 'label': 'Codex CLI'}]
        with mock.patch.object(server, 'store', s), mock.patch.dict(terminal.SESSIONS, {old.sid: old}), mock.patch.object(clipool, 'close'), \
             mock.patch('taskuary.general.provider_options', return_value=['x']), mock.patch('taskuary.general.brain_options', return_value=ready), \
             mock.patch.object(handbook, 'enabled', return_value=True), mock.patch.object(handbook, 'learn_from_session', side_effect=learn), \
             mock.patch('taskuary.general.start_session', return_value=new) as start, \
             mock.patch('taskuary.general.say_line', side_effect=lambda st, t, turn, *a, **k: said.append(turn)):
            out = TestClient(server.app).post(f'/api/tasks/{tid}/continue-work', json={'pick': 'cli:codex'}).json()
            answered.set(); gate.set()
            for t in [t for t in threading.enumerate() if t.name in (f'learn-{tid}', f'continue-{tid}')]: t.join(5)
        self.assertEqual(learned, [True], 'the press answered before any model was asked')
        self.assertTrue(out['continued']); self.assertEqual(start.call_args.kwargs['pick'], 'cli:codex')
        self.assertEqual(len(said), 1, 'the work he stopped goes on, on the AI he picked')
        self.assertIn('Make it look real', general.conversation_text(s, tid), 'carrying his line')
        turnend.unstart(s, tid)

    def test_a_turn_that_failed_is_owed_work_and_a_pick_goes_on_with_it_once_on_every_road(self):
        """The owner, 2026-12-09: "if you switch ai on top it did not continue". His line, its turn failed - its AI's budget used up - and
        another AI picked at the task's head: the pick only switched, his line stood unanswered with nothing running. A failed turn is owed
        work, as a stopped one is (rule 13): the pick starts the new AI on it, once, from the saved conversation - an AI card's road and a CLI's."""
        from taskuary import clipool, general, terminal, workerstate as ws
        for pick in ('connector:7', 'cli:codex', 'cli:claude'):
            s = MemoryStore()
            tid = s.create_task({'Title': 'Draft the vendor comparison', 'Kind': 'general', 'Status': 'in_progress'}, 'o')
            s.add_comment(tid, 'owner', general.USER_TYPE, 'Compare the three payroll vendors for Alex')
            old, new = general.GeneralSession(s, tid), mock.Mock(alive=True, busy=False, sid='new', task_id=tid)
            ws.record(s, tid, old.sid, 'working'); ws.record(s, tid, old.sid, 'failed', text="Payworth AI's monthly budget is used up")
            said = []
            ready = [{'pick': 'connector:7', 'label': 'HIPAA AI'}, {'pick': 'cli:codex', 'label': 'Codex CLI'}, {'pick': 'cli:claude', 'label': 'Claude Code'}]
            with mock.patch.object(server, 'store', s), mock.patch.dict(terminal.SESSIONS, {old.sid: old}), mock.patch.object(clipool, 'close'),                  mock.patch('taskuary.general.provider_options', return_value=['x']), mock.patch('taskuary.general.brain_options', return_value=ready),                  mock.patch('taskuary.general.start_session', return_value=new) as start,                  mock.patch('taskuary.general.say_line', side_effect=lambda st, t, turn, *a, **k: said.append(turn)):
                out = TestClient(server.app).post(f'/api/tasks/{tid}/continue-work', json={'pick': pick}).json()
                for t in [t for t in threading.enumerate() if t.name == f'continue-{tid}']: t.join(5)
            self.assertTrue(out['continued'], pick); self.assertEqual(start.call_args.kwargs['pick'], pick)
            self.assertEqual(len(said), 1, f'the work its failed turn owed goes on, once, on {pick}')
            self.assertTrue(said[0].endswith(continuity.RESUME_PROMPT), 'from the saved conversation')
            turnend.unstart(s, tid)

    def test_a_question_standing_when_he_switches_the_model_stands_on_the_new_run(self):
        """His model switch closed the run that asked and started a new one: the question was the old run's, so it fell off his chat and the
        new agent was never told it stood. It is carried onto the new run - his to answer still, and said to the agent as a fact."""
        from taskuary import cardqueue, general, taskstate, terminal, workerstate as ws
        s = MemoryStore()
        tid = s.create_task({'Title': 'Plan the offsite', 'Kind': 'general', 'Status': 'in_progress'}, 'o')
        old, new = mock.Mock(alive=True, busy=False, sid='old', task_id=tid), mock.Mock(alive=True, busy=False, sid='new', task_id=tid)
        for n, q in enumerate(('Which city?', 'How many nights?')):
            ws.record(s, tid, 'old', 'input_needed', request_id=f'q:0123456789:{n}', text=q, choices=['Lisbon', 'Porto'] if not n else None)
        ready = [{'pick': 'cli:claude', 'label': 'Claude Code'}, {'pick': 'cli:codex', 'label': 'Codex CLI'}]
        def start(*a, **k): terminal.SESSIONS['new'] = new; return new
        with mock.patch.object(server, 'store', s), mock.patch('taskuary.general.handles', return_value=True), \
             mock.patch('taskuary.general.provider_options', return_value=['x']), mock.patch('taskuary.general.brain_options', return_value=ready), \
             mock.patch('taskuary.general.session_for', side_effect=[old, new, new, new, new]), mock.patch.object(terminal, 'close'), \
             mock.patch('taskuary.general.start_session', side_effect=start), mock.patch.dict(terminal.SESSIONS, {}), \
             mock.patch('threading.Thread', side_effect=lambda target, **k: mock.Mock(start=target)):
            TestClient(server.app).post(f'/api/tasks/{tid}/continue-work', json={'pick': 'cli:codex'})
            q = taskstate.open_question(s, tid)
            self.assertTrue(q, 'the question still stands'); self.assertEqual(str(q['sid']), 'new')
            self.assertEqual(q['questions'], ['Which city?', 'How many nights?']); self.assertEqual(q['choices'], ['Lisbon', 'Porto'])
            self.assertIn("'id': 'question'", '\n'.join(map(str, cardqueue.cards(s, tid))), 'the new agent is told it stands')
            # ...AND THE SWITCH ONLY SWITCHES (locked rule 4; walk 28, Q2: the new run searched again and raised a second question card under the
            # first): his answer starts the next run, on the new AI
            new.send_prompt.assert_not_called()
            self.assertEqual([r['text'] for r in ws.status(s, tid)['requests'] if ws.own_question(r)], ['Which city?', 'How many nights?'])

    def test_a_pick_with_no_line_on_a_task_at_rest_only_switches_in_every_state(self):
        """Walk 30, C: picking DeepSeek on a finished task ran a 2-minute turn re-checking three sites before he typed a word - walk 28's "a switch
        only switches" held only while a card waited. Done, at rest, or waiting on him: the pick is recorded, nothing runs, and his next line
        starts on it. (At work, it waits for his next prompt: test_a_pick_while_it_works_waits_for_his_next_prompt.)"""
        from taskuary import general, terminal, workerstate as ws
        ready = [{'pick': 'cli:claude', 'label': 'Claude Code'}, {'pick': 'connector:7', 'label': 'HIPAA AI'}]
        for status, asked in (('done', False), ('in_progress', False), ('in_progress', True)):
            s = MemoryStore()
            tid = s.create_task({'Title': 'Compare three bakery suppliers', 'Kind': 'general', 'Status': status}, 'o')
            old, new = mock.Mock(alive=True, busy=False, sid='old', task_id=tid), mock.Mock(alive=True, busy=False, sid='new', task_id=tid)
            if asked: ws.record(s, tid, 'old', 'input_needed', request_id='q:0123456789:0', text='Which supplier first?')
            with mock.patch.object(server, 'store', s), mock.patch('taskuary.general.handles', return_value=True), \
                 mock.patch('taskuary.general.provider_options', return_value=['x']), mock.patch('taskuary.general.brain_options', return_value=ready), \
                 mock.patch('taskuary.general.session_for', side_effect=[old, new, new, new, new]), mock.patch.object(terminal, 'close'), \
                 mock.patch('taskuary.general.start_session', return_value=new) as start, \
                 mock.patch('taskuary.general.say_line', side_effect=AssertionError('no turn runs on a bare pick')), \
                 mock.patch('threading.Thread', side_effect=lambda target, **k: mock.Mock(start=target)):
                out = TestClient(server.app).post(f'/api/tasks/{tid}/continue-work', json={'pick': 'connector:7', 'model': 'deepseek-v4'}).json()
            self.assertEqual((out['continued'], out.get('switched')), (False, True), (status, asked))
            self.assertEqual(start.call_args.kwargs['pick'], 'connector:7'); new.send_prompt.assert_not_called()
            self.assertEqual(s.get_task(tid)['Status'], status, 'a done task stays done')
            self.assertIn('You handed this to HIPAA AI (deepseek-v4).', [m['content'][0]['text'] for m in general.press_lines(s, tid)])

    def test_a_coding_task_handed_to_another_cli_starts_it_fresh_with_the_handover(self):
        from taskuary import agents, general
        s = MemoryStore()
        tid = s.create_task({'Title': 'Fix the export', 'Kind': 'coding', 'Status': 'open'}, 'o')
        ready = [{'value': 'cli:claude', 'label': 'Claude Code', 'ready': True}, {'value': 'cli:codex', 'label': 'Codex CLI', 'ready': True}]
        with mock.patch.object(server, 'store', s), mock.patch('taskuary.general.handles', return_value=False),              mock.patch.object(agents, 'coding_options', return_value=ready), mock.patch('taskuary.general.session_for', return_value=None),              mock.patch.object(server.hub_term, 'session_for', return_value=mock.Mock(alive=True, sid='pty')),              mock.patch.object(server, '_pause_task') as paused, mock.patch.object(server, '_brainless', return_value=''),              mock.patch.object(server, '_resumable', side_effect=AssertionError('the old CLI is not reopened')),              mock.patch.object(server, 'continue_task', return_value={'session': 'sid'}) as fresh:
            TestClient(server.app).post(f'/api/tasks/{tid}/continue-work', json={'pick': 'cli:codex'})
        paused.assert_called_once_with(tid)
        self.assertEqual(fresh.call_args.args[1].brain, 'codex')
        self.assertIn('You handed this to Codex CLI.', [m['content'][0]['text'] for m in general.press_lines(s, tid)])

    def test_a_coding_task_at_rest_keeps_the_cli_and_model_he_picked_for_his_next_line(self):
        """His pick at rest only switches; the line he typed after it opened the CLI he chose on that CLI's own model, the model he picked lost."""
        from taskuary import agents, general, terminal, waitroom
        s = MemoryStore()
        tid = s.create_task({'Title': 'Fix the export', 'Kind': 'coding', 'Status': 'in_progress'}, 'o')
        s.add_transcript(tid, 'p1', 'claude worked', 'coding', '.', 'thread-1', brain='claude')
        ready = [{'value': 'cli:claude', 'label': 'Claude Code', 'ready': True}, {'value': 'cli:codex', 'label': 'Codex CLI', 'ready': True}]
        with mock.patch.object(server, 'store', s), mock.patch.object(agents, 'coding_options', return_value=ready), \
             mock.patch.object(terminal, 'start_on_task', return_value={'sid': 'x'}) as start:
            out = TestClient(server.app).post(f'/api/tasks/{tid}/continue-work', json={'pick': 'cli:codex', 'model': 'gpt-6-mini'}).json()
            self.assertEqual((out['continued'], out.get('switched')), (False, True)); start.assert_not_called()
            waitroom.reopen_coding(s, tid, [], 'And the header row')
        self.assertEqual((start.call_args.kwargs['brain'], start.call_args.kwargs['model']), ('codex', 'gpt-6-mini'))

    def test_an_ai_that_is_not_ready_is_refused_and_nothing_is_stopped(self):
        from taskuary import agents
        s = MemoryStore()
        tid = s.create_task({'Title': 'Fix the export', 'Kind': 'coding', 'Status': 'open'}, 'o')
        with mock.patch.object(server, 'store', s), mock.patch.object(agents, 'coding_options', return_value=[{'value': 'cli:codex', 'label': 'Codex CLI', 'ready': False}]),              mock.patch.object(server, '_pause_task', side_effect=AssertionError('nothing stops for an AI that cannot take it')):
            r = TestClient(server.app).post(f'/api/tasks/{tid}/continue-work', json={'pick': 'cli:codex'})
        self.assertEqual(r.status_code, 422); self.assertIn('not ready', r.json()['detail'])

    def test_a_coding_continue_with_only_a_picture_hands_the_picture_over(self):
        """Continue on a coding task with a screenshot and no words: the coding branch never looked at the pictures, so the session
        reopened on the resume prompt alone and what he attached was lost. It is a line like any other (take_line), its file the task's."""
        from taskuary import config, general, ingest, outputs, terminal
        s = MemoryStore()
        tid = s.create_task({'Title': 'Fix the export', 'Kind': 'coding', 'Status': 'open'}, 'o')
        shot = config.home() / 'attachments' / 'prompt' / '202611' / '20261118-101500-abc123-broken-header.png'
        shot.parent.mkdir(parents=True, exist_ok=True); shot.write_bytes(b'\x89PNG-shot')
        with mock.patch.object(server, 'store', s), mock.patch('taskuary.general.handles', return_value=False), \
             mock.patch.object(ingest, '_resumable_coding', return_value=({'Agent': 'coding', 'Cwd': '/w', 'ExtId': 'conv-1'}, '')), \
             mock.patch.object(server, '_brainless', return_value=''), mock.patch.object(server, '_refresh_chat_context', return_value={}), \
             mock.patch('threading.Thread', side_effect=lambda target, **k: mock.Mock(start=target)), \
             mock.patch.object(terminal, 'start_on_task', return_value={'sid': 'sid'}) as reopen:
            TestClient(server.app).post(f'/api/tasks/{tid}/continue-work', json={'images': [str(shot)]}).json()
        self.assertIn(str(outputs.folder(tid) / 'broken-header.png'), reopen.call_args.kwargs['instruction'])
        general.answered(tid, every=True)

    def test_continue_stays_on_the_cli_that_made_the_conversation_even_when_it_cannot_reopen(self):
        """TQ-0887 shape: codex made the conversation, codex could not reopen it - the way on is a fresh CODEX session with the
        handover, never the default CLI (the owner, 2026-09-30: "it should start as codex if i hit continue of course")."""
        from taskuary import general, ingest, terminal
        s = MemoryStore()
        tid = s.create_task({'Title': 'Fix the export', 'Kind': 'coding', 'Status': 'open'}, 'o')
        with mock.patch.object(server, 'store', s), mock.patch('taskuary.general.handles', return_value=False), \
             mock.patch.object(ingest, '_resumable_coding', return_value=({'Agent': 'coding', 'Brain': 'codex', 'Cwd': '/w', 'ExtId': 'conv-1'}, '')), \
             mock.patch.object(server, '_brainless', return_value=''), mock.patch.object(server, '_refresh_chat_context', return_value={}), \
             mock.patch('threading.Thread', side_effect=lambda target, **k: mock.Mock(start=target)), \
             mock.patch.object(terminal, 'start_on_task', side_effect=[ValueError('codex is out of sessions'), {'sid': 'sid'}]) as start:
            TestClient(server.app).post(f'/api/tasks/{tid}/continue-work', json={'note': 'check the E09 mails'}).json()
        fresh = start.call_args_list[-1].kwargs
        self.assertEqual(fresh['brain'], 'codex'); self.assertNotIn('resume', fresh)
        self.assertIn('check the E09 mails', fresh['instruction'])
        self.assertTrue(any('fresh codex session' in c['Body'] for c in s.list_comments(tid)))
        general.answered(tid, every=True)

    def test_a_cli_picked_with_no_line_is_the_one_his_next_line_starts(self):
        """Live shape: Claude made the conversation, he picked Codex at the head of the resting task (it only switches), then typed a line -
        and Claude was reopened, the pick kept only in the log. His pick outranks the CLI that made the conversation, on the next start."""
        from taskuary import agents, general, ingest, terminal
        s = MemoryStore()
        tid = s.create_task({'Title': 'Fix the export', 'Kind': 'coding', 'Status': 'in_progress'}, 'o')
        ready = [{'value': 'cli:claude', 'label': 'Claude Code', 'ready': True}, {'value': 'cli:codex', 'label': 'Codex CLI', 'ready': True}]
        made = {'Agent': 'coding', 'Brain': 'claude', 'Cwd': '/w', 'ExtId': 'conv-1', 'CreatedAt': '2026-01-01 09:00:00'}
        with mock.patch.object(server, 'store', s), mock.patch('taskuary.general.handles', return_value=False),              mock.patch.object(agents, 'coding_options', return_value=ready), mock.patch('taskuary.general.session_for', return_value=None),              mock.patch.object(server.hub_term, 'session_for', return_value=None), mock.patch.object(server, '_brainless', return_value=''),              mock.patch.object(ingest, '_resumable_coding', return_value=(made, '')), mock.patch.object(s, 'last_transcript', return_value=made),              mock.patch.object(server, '_refresh_chat_context', return_value={}),              mock.patch('threading.Thread', side_effect=lambda target, name='', **k: mock.Mock(start=target if name.startswith('line-') else lambda: None)),              mock.patch.object(terminal, 'start_on_task', return_value={'sid': 'sid'}) as start:
            out = TestClient(server.app).post(f'/api/tasks/{tid}/continue-work', json={'pick': 'cli:codex'}).json()
            self.assertEqual(out.get('switched'), True); start.assert_not_called()
            TestClient(server.app).post(f'/api/tasks/{tid}/continue-work', json={'note': 'check the export again'}).json()
        got = start.call_args.kwargs
        self.assertEqual(got['brain'], 'codex'); self.assertFalse(got.get('resume'), "Claude's conversation is not Codex's to reopen")
        self.assertIn('check the export again', got['instruction'])
        general.answered(tid, every=True)


class CodexResumeModelTests(unittest.TestCase):
    """TQ-0887: codex's conversation was first opened with claude's model; `codex resume` reused it and every Continue died
    on a 400. A codex resume names codex's own model (2026-09-30)."""
    def test_a_codex_resume_names_codex_own_model(self):
        from taskuary import climodels, terminal
        with mock.patch.object(climodels, 'codex_current', return_value={'model': 'gpt-6'}):
            out = terminal.codex_resume_model(['C:/bin/codex.EXE', '--x', 'resume', 'abc'])
        self.assertEqual(out[-4:], ['resume', 'abc', '-m', 'gpt-6'])

    def test_a_model_asked_for_wins_and_one_already_named_is_left(self):
        from taskuary import terminal
        self.assertEqual(terminal.codex_resume_model(['codex', 'resume', 'abc'], 'gpt-6-mini')[-2:], ['-m', 'gpt-6-mini'])
        self.assertEqual(terminal.codex_resume_model(['codex', '-m', 'x', 'resume', 'abc']), ['codex', '-m', 'x', 'resume', 'abc'])

    def test_other_clis_are_untouched(self):
        from taskuary import terminal
        self.assertEqual(terminal.codex_resume_model(['claude', '--resume', 'abc']), ['claude', '--resume', 'abc'])


class BriefInParagraphsTests(unittest.TestCase):
    """The brief went to the CLI as one 8000-character line, which Claude showed as "(0 lines hidden)" with the task, the
    rules and the mail run together (2026-09-30). On the command line it keeps its paragraphs; typed, it is still one line."""
    def test_blocks_keep_a_blank_line_between_them_and_lose_their_inner_spacing(self):
        from taskuary import terminal
        out = terminal.paragraphs('TASK TQ-0001 - fix   the\nexport\n\n\n  RULES: stay in\n the checkout \n\nFROM Gail Moreno')
        self.assertEqual(out, 'TASK TQ-0001 - fix the export\n\nRULES: stay in the checkout\n\nFROM Gail Moreno')

    def test_typed_into_a_pane_it_is_still_one_line(self):
        from taskuary import terminal
        self.assertNotIn('\n', terminal.fit_typed('TASK one\n\nRULES two\n\nFROM three'))


class PhoneTests(unittest.TestCase):
    def test_a_note_held_behind_trust_is_said_as_held_never_as_continuing(self):
        """The Continue round, 2026-11-18: Continue from the phone on a task a stranger's mail started. The note was kept by the box behind Trust -
        nothing went to an agent - and the phone said "Continuing TQ-0001 with your note - it picks up where it left off". It says what happened."""
        from taskuary import general, origin
        s = MemoryStore()
        tid = s.create_task({'Title': 'Quote request', 'Kind': 'general', 'Status': 'done'}, 'o')
        line = 'You have not trusted Pat Lee (pat@vendor.example) yet - nothing goes to an agent until you do.'
        with mock.patch.object(server, 'store', s), mock.patch.object(origin, 'keeps_him', return_value={'line': line}),              mock.patch('taskuary.general.provider_options', return_value=['x']), mock.patch.object(server, '_brainless', return_value=''):
            said = ra._continue(s, str(tid), 'send them our price list')
        self.assertNotIn('Continuing', said); self.assertNotIn('picks up', said)
        self.assertIn('Your note waits on TQ-0001', said); self.assertIn(line, said)
        self.assertEqual([w['text'] for w in general.waiting_lines(s, tid)], ['send them our price list'])

    def test_the_assistant_says_a_held_note_as_held_too(self):
        "The same press from the Assistant's chat said \"Picked up TQ-0001 again with your note\" - one sentence for both (general.kept_held)."
        from taskuary import general, origin
        s = MemoryStore()
        tid = s.create_task({'Title': 'Quote request', 'Kind': 'general', 'Status': 'done'}, 'o')
        dock = s.create_task({'Title': 'Assistant', 'Kind': 'general', 'Status': 'open'}, 'o')
        line = 'You have not trusted Pat Lee (pat@vendor.example) yet - nothing goes to an agent until you do.'
        with mock.patch.object(server, 'store', s), mock.patch.object(origin, 'keeps_him', return_value={'line': line}),              mock.patch('taskuary.general.provider_options', return_value=['x']), mock.patch.object(server, '_brainless', return_value=''),              mock.patch.object(concierge, 'continuable', return_value=True):
            out = concierge._task_writes(s, dock, 'agent.continue', tid, {'note': 'send them our price list'}, 'TQ-0001', 'owner',
                                         said='send them our price list')
        self.assertEqual(out['say'], f'Your note waits on TQ-0001 - {line}')

    def test_his_note_on_his_own_task_a_stranger_joined_goes_on_never_held_behind_trust(self):
        """Design round 4 (H4): on his own task a stranger's mail only joined, his note is his line and goes to the agent (general.take_line)
        - never kept behind the stranger's Trust (origin.keeps_him)."""
        from taskuary import general, origin
        s = MemoryStore()
        tid = s.create_task({'Title': 'Quote request', 'Kind': 'general', 'Status': 'done'}, 'o')
        line = 'You have not trusted Pat Lee (pat@vendor.example) yet - nothing goes to an agent until you do.'
        with mock.patch.object(server, 'store', s), mock.patch.object(origin, 'hold', return_value={'line': line}), \
             mock.patch('taskuary.general.provider_options', return_value=['x']), mock.patch.object(server, '_brainless', return_value=''), \
             mock.patch.object(general, 'take_line', return_value={'kept': 1}) as took:
            said = ra._continue(s, str(tid), 'send them our price list')
        self.assertIn('Continuing TQ-0001 with your note', said); self.assertNotIn(line, said)
        self.assertEqual(took.call_args.args[1:3], (tid, 'send them our price list'))

    def test_the_pick_asks_and_the_next_typed_line_is_the_note(self):
        s = MemoryStore()
        tid = s.create_task({'Title': 'Fix the export', 'Kind': 'coding', 'Status': 'open'}, 'o')
        item = {'key': 'k', 'kind': 'todo', 'tid': tid, 'ref': 'TQ-0001', 'lane': 'stopped'}
        ra._ASKING.chat = {'channel': 'whatsapp', 'chat': JID, 'connector_id': None}
        try: asked = ra.run_act(s, {'t': 'verb', 'verb': 'continue', 'key': 'k'}, item)
        finally: ra._ASKING.chat = None
        self.assertIn(f"tap {buttons.label('continue')}", asked)
        with mock.patch.object(messengers, 'wa_send'), mock.patch('taskuary.general.dock_task', return_value=({'TaskId': 99}, False)), \
             mock.patch.object(concierge, 'restore_current', return_value=None), \
             mock.patch.object(concierge, 'say', side_effect=AssertionError('the note is not words for the model')), \
             mock.patch.object(ra, '_continue', return_value='Continuing') as cont:
            ra.respond(s, 'whatsapp', JID, 'run the tests first', None)
        cont.assert_called_once_with(s, str(tid), 'run the tests first', [])


if __name__ == '__main__': unittest.main()
