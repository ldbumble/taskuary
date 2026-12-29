"""The worker-lifecycle scenarios the walkthrough enumerates (PW-142, PW-228, PW-229, PW-234), one test each, against
the real status model (workerstate.py), the funnel, the hand-raise, self-close and the wrap."""
from unittest import mock
from fastapi.testclient import TestClient

from taskuary import blackboard as bb, wrapup, funnel, server, terminal as term, workerstate as ws
from tests.test_worker_events import Base, answer, live, typing


# ── PW-142: question relay ─────────────────────────────────────────────────────────────────
class Relay(Base):
    def test_two_waiting_agents_each_get_their_own_answer(self):
        other = self.fx.task(title='Other job', kind='coding')
        a, b = live(self.tid, 'a'), live(other, 'b'); a.send_prompt = lambda t: a.typed.append(t); b.send_prompt = lambda t: b.typed.append(t)
        term.SESSIONS.update(a=a, b=b)
        ws.record(self.s, self.tid, 'a', 'input_needed', text='Branch?', source='hook'); ws.record(self.s, other, 'b', 'input_needed', text='Region?', source='hook')
        self.assertTrue(ws.answer_open(self.s, self.tid, a, ws.asking_of(self.s, a), 'main', 'owner')['delivered'])
        self.assertEqual((a.typed, b.typed), (['main'], []))
        self.assertEqual([r['text'] for r in ws.status(self.s, other)['requests']], ['Region?'], 'the other agent still waits')

    def test_a_duplicate_click_delivers_once(self):
        a = live(self.tid); a.send_prompt = lambda t: a.typed.append(t); term.SESSIONS['run1'] = a
        ws.record(self.s, self.tid, 'run1', 'input_needed', request_id='q1', text='Branch?', source='hook')
        first, second = answer(self.s, self.tid, 'q1', 'main'), answer(self.s, self.tid, 'q1', 'main')
        self.assertEqual((first['delivered'], second['delivered'], second['state'], a.typed), (True, False, 'resolved', ['main']))

    def test_a_stale_approval_after_a_run_change_is_refused(self):
        ws.record(self.s, self.tid, 'run1', 'approval_needed', request_id='p1', text='Run the migration?', source='hook')
        b = live(self.tid, 'run2'); b.send_prompt = lambda t: b.typed.append(t); term.SESSIONS['run2'] = b
        out = answer(self.s, self.tid, 'p1', 'yes')
        self.assertEqual((out['delivered'], out['state'], b.typed), (False, 'resolved', []))

    def test_restart_recovery_keeps_the_open_request_and_says_disconnected(self):
        term.SESSIONS['run1'] = live(self.tid)
        ws.record(self.s, self.tid, 'run1', 'input_needed', request_id='q1', text='Branch?', source='hook')
        term.SESSIONS.clear()                                                   # the process restarted: sessions are gone, events are not
        st = ws.status(self.s, self.tid)
        # the question survives the restart and is still the state that shows; `live` says nobody is there to take the answer
        self.assertEqual((st['state'], st['live'], [r['request_id'] for r in st['requests']]), ('input_needed', False, ['q1']))
        # ...and his answer is its agent's next line, a new run's first (general.take_line) - nothing is said undelivered while one can take it
        with mock.patch('taskuary.general.take_line', return_value={'kept': 7}) as line: answer(self.s, self.tid, 'q1', 'main')
        self.assertEqual(line.call_args.args[1:3], (self.tid, 'main')); self.assertEqual(line.call_args.kwargs['target'], st['requests'][0]['target'])

    def test_acceptance_is_visible_in_the_discussion(self):
        a = live(self.tid, agent='coding'); a.send_prompt = lambda t: a.typed.append(t); term.SESSIONS['run1'] = a
        ws.record(self.s, self.tid, 'run1', 'input_needed', request_id='q1', text='Branch?', source='hook')
        answer(self.s, self.tid, 'q1', 'main')
        body = self.s.list_comments(self.tid)[-1]['Body']
        self.assertIn('delivered to coding (run run1)', body); self.assertIn('main', body)

    def test_a_general_and_a_coding_agent_relay_through_the_same_road(self):
        general = self.fx.task(title='Compare vendors', kind='general')
        g = live(general, 'g', agent='assistant'); g.send_prompt = lambda t: g.typed.append(t)
        c = live(self.tid, 'c'); term.SESSIONS.update(g=g, c=c)
        ws.record(self.s, general, 'g', 'input_needed', text='Which vendor?', source='api'); ws.record(self.s, self.tid, 'c', 'input_needed', text='Which branch?', source='hook')
        with mock.patch.object(term, 'type_into', side_effect=typing(lambda t, text: t.typed.append(text))):
            for t, tid, said, path in ((g, general, 'Acme', 'api'), (c, self.tid, 'main', 'pty')):
                self.assertEqual(ws.answer_open(self.s, tid, t, ws.asking_of(self.s, t), said)['path'], path)
        self.assertEqual((g.typed, c.typed), (['Acme'], ['main']))


# ── PW-229: every provider, every ending ───────────────────────────────────────────────────
class Providers(Base):
    def test_long_silence_of_a_working_run_raises_no_hand(self):
        a = live(self.tid); a.idle = lambda: 3600.0; a.tail = lambda n=3: ['> ']; term.SESSIONS['run1'] = a
        ws.record(self.s, self.tid, 'run1', 'working', source='hook')
        self.assertIs(ws.waiting_of(self.s, a), False); self.assertEqual(ws.status(self.s, self.tid)['state'], 'working')

    def test_repaint_noise_is_not_a_question(self):
        a = live(self.tid); a.tail = lambda n=3: ['Do you want to continue? (y/n)', '\x1b[2J> ']; term.SESSIONS['run1'] = a
        ws.record(self.s, self.tid, 'run1', 'working', source='hook')
        self.assertIs(ws.waiting_of(self.s, a), False, 'the run said working; the screen is repaint noise')

    def test_a_run_whose_turn_ended_is_no_longer_painted_as_working(self):
        """The wall, 2026-09-10: hooks fired, the turn ended at its prompt, and the card kept pulsing
        `coding - Bash cd ... - 12m` because a silent word was read as "definitely not waiting"."""
        a = live(self.tid); a.idle = lambda: 900.0; a.tail = lambda n=3: ['bypass permissions on (shift+tab to cycle)']
        term.SESSIONS['run1'] = a
        ws.record(self.s, self.tid, 'run1', 'working', source='hook')
        self.assertIs(ws.waiting_of(self.s, a), False)
        ws.record(self.s, self.tid, 'run1', 'turn_end', text='Done with the T12 half.', source='hook')
        self.assertIsNone(ws.waiting_of(self.s, a), 'the turn ended: the run says nothing about the owner')
        self.assertIs(term.worker_fields(self.s, a)['waiting'], True, 'so the screen decides, and it is parked')

    def test_approval_allow_and_deny_are_both_answers(self):
        a = live(self.tid); a.send_prompt = lambda t: a.typed.append(t); term.SESSIONS['run1'] = a
        ws.record(self.s, self.tid, 'run1', 'approval_needed', request_id='p1', text='Delete the branch?', source='hook')
        self.assertTrue(answer(self.s, self.tid, 'p1', 'no')['delivered'])
        self.assertEqual(ws.status(self.s, self.tid)['requests'], []); self.assertEqual(a.typed, ['no'])

    def test_a_line_typed_in_the_tasks_own_chat_answers_the_approval_that_waits(self):
        from taskuary import general, waitroom
        a = live(self.tid); a.write = a.typed.append; term.SESSIONS['run1'] = a; self.s.update_task(self.tid, {'Status': 'in_progress'}, 'o')
        # ...an option by its name, else his next line - and the same right after he answered another question by its card
        for n, (line, went, named) in enumerate((('yes', ['1'], False), ('use staging', ['\x1b', 'use staging'], False), ('yes', ['1'], True))):
            if named:
                ws.record(self.s, self.tid, 'run1', 'input_needed', request_id='q1', text='Which branch?', source='hook')
                with mock.patch.object(term, 'type_into', side_effect=typing(lambda t, text: None)): answer(self.s, self.tid, 'q1', 'main')
            a.typed.clear(); ws.record(self.s, self.tid, 'run1', 'approval_needed', request_id=f'p{n}', text=f'Run migration {n}?', source='hook')
            with mock.patch.object(waitroom, 'state', return_value=('asking', a)), mock.patch.object(term, 'screen_question', return_value={'choices': ['Yes', 'No']}), \
                 mock.patch.object(ws, 'PUT_DOWN', 0), mock.patch.object(term, 'type_into', side_effect=typing(lambda t, text: t.typed.append(text))):
                out = general.take_line(self.s, self.tid, line)
            self.assertEqual((out['state'], a.typed, ws.status(self.s, self.tid)['requests'], general.waiting_lines(self.s, self.tid)), ('answered', went, [], []))

    def test_a_plain_line_after_he_answered_a_questions_card_answers_the_approval_that_came_since(self):
        import json
        from taskuary import general, proposals, waitroom
        a = live(self.tid); a.write = a.typed.append; term.SESSIONS['run1'] = a; self.s.update_task(self.tid, {'Status': 'in_progress'}, 'o')
        ws.record(self.s, self.tid, 'run1', 'input_needed', request_id='q1', text='Which branch?', source='hook')
        rid = self.s.add_review({'TaskId': self.tid, 'Kind': 'action', 'Status': 'pending', 'Origin': 'agent',
                                 'DraftText': json.dumps({'action': proposals.ASKS, 'params': {'questions': [{'question': 'Which region?', 'choices': []}]}})})
        with mock.patch.object(waitroom, 'state', return_value=('asking', a)), mock.patch.object(term, 'screen_question', return_value={'choices': ['Yes', 'No']}), \
             mock.patch.object(ws, 'PUT_DOWN', 0), mock.patch.object(term, 'tell', lambda t, text, done=None: (t.typed.append(text), done and done('typed into'), 'typed into')[2]), \
             mock.patch.object(term, 'type_into', side_effect=typing(lambda t, text: t.typed.append(text))):
            general.take_line(self.s, self.tid, 'North', target=f'rv{rid}')
            self.assertEqual((self.s.get_review(rid)['Status'], general.waiting_lines(self.s, self.tid)), ('approved', [])); self.assertIn('North', a.typed[-1])
            self.assertEqual([r['request_id'] for r in ws.status(self.s, self.tid)['requests']], ['q1'], 'what else it asked still waits')
            a.typed.clear(); ws.record(self.s, self.tid, 'run1', 'approval_needed', request_id='p1', text='Run the migration?', source='hook')
            with mock.patch.object(ws, 'asking_of', lambda store, t: next(r for r in ws.status(store, self.tid)['requests'] if r['request_id'] == 'p1')):
                out = general.take_line(self.s, self.tid, 'yes')
        self.assertEqual((out['state'], a.typed, general.waiting_lines(self.s, self.tid)), ('answered', ['1'], []))

    def test_an_empty_workspace_has_no_status(self):
        term.SESSIONS['run1'] = live(self.tid)
        st = ws.status(self.s, self.tid)
        self.assertEqual((st['state'], st['requests'], st['result']), ('unknown', [], None))
        self.assertIsNone(ws.waiting_of(self.s, term.SESSIONS['run1']), 'never reported: the caller may fall back to the screen')

    def test_duplicate_and_stale_events_are_dropped(self):
        term.SESSIONS['run1'] = live(self.tid)
        self.assertTrue(ws.record(self.s, self.tid, 'run1', 'input_needed', text='Branch?', source='hook', event_id='e1'))
        self.assertFalse(ws.record(self.s, self.tid, 'run1', 'input_needed', text='Branch?', source='hook', event_id='e1'), 'replayed event id')
        self.assertFalse(ws.record(self.s, self.tid, 'run1', 'input_needed', text='Branch?', source='hook'), 'same open question')
        self.assertFalse(ws.record(self.s, self.tid, 'old', 'working', source='hook'), 'a run that is not the live one')
        self.assertEqual(len(ws.status(self.s, self.tid)['requests']), 1)

    def test_reconnection_replays_nothing(self):
        term.SESSIONS['run1'] = live(self.tid)
        for _ in range(3): ws.record(self.s, self.tid, 'run1', 'working', source='hook', event_id='boot-1')
        self.assertEqual(len(ws.events(self.s, self.tid)), 1)

    def test_one_hand_raise_per_request_in_the_pile(self):
        funnel.invalidate()
        req = {'request_id': 'q1', 'kind': 'input_needed', 'text': 'Which branch?', 'choices': []}
        state = [{'taskId': self.tid, 'sid': 'run1', 'agent': 'coding', 'started': '2026-09-06 12:00:00', 'waiting': True, 'request': req, 'tail': ['> ']},
                 {'taskId': self.tid, 'sid': 'run1', 'agent': 'coding', 'started': '2026-09-06 12:00:00', 'waiting': True, 'request': req, 'tail': ['> ']}]
        items = funnel.from_agents(self.s, live_state=state)
        self.assertEqual(len({i['key'] for i in items}), 1)


# ── PW-228: Working stays in Unread, not in the chat ───────────────────────────────────────
class Unread(Base):
    def test_a_working_run_is_no_blocked_row_and_no_chat_turn(self):
        funnel.invalidate()
        state = [{'taskId': self.tid, 'sid': 'run1', 'agent': 'coding', 'started': '2026-09-06 12:00:00', 'waiting': False, 'idle': 900, 'tail': ['> ']}]
        with mock.patch('taskuary.concierge.record') as rec:
            self.assertEqual(funnel.from_agents(self.s, live_state=state), [])
        self.assertFalse(rec.called)

    def test_a_request_is_promoted_with_its_text_and_a_finished_run_is_not_blocked_work(self):
        funnel.invalidate()
        asking = [{'taskId': self.tid, 'sid': 'run1', 'agent': 'coding', 'started': '2026-09-06 12:00:00', 'waiting': True,
                   'request': {'request_id': 'q1', 'kind': 'input_needed', 'text': 'Which branch?', 'choices': ['main']}, 'tail': ['> ']}]
        it = funnel.from_agents(self.s, live_state=asking)[0]
        self.assertEqual((it['lane'], it['asking'], it['tail']), ('blocked', True, ['Which branch?'])); self.assertNotIn('Which branch?', it['why'])
        term.SESSIONS['run1'] = live(self.tid)
        ws.record(self.s, self.tid, 'run1', 'finished', text='Done: exports fixed.', source='cli')
        finished = [{'taskId': self.tid, 'sid': 'run1', 'agent': 'coding', 'started': '2026-09-06 12:00:00', 'waiting': False, 'tail': ['> ']}]
        self.assertEqual(funnel.from_agents(self.s, live_state=finished), [], 'a result is a result, not a raised hand')
        self.assertEqual(ws.status(self.s, self.tid)['result'], 'Done: exports fixed.')

    def test_the_same_event_is_announced_once(self):
        funnel.forget_states(); funnel.invalidate()
        with mock.patch.object(funnel, 'agent_states', return_value={self.tid: ('working', 'coding')}), mock.patch.object(funnel, 'DWELL', 0):
            funnel.announce(self.s)                                                   # the first look only remembers
            self.assertEqual(funnel.announce(self.s), [])
            with mock.patch.object(funnel, 'agent_states', return_value={self.tid: ('asking', 'coding')}):
                first = funnel.announce(self.s); again = funnel.announce(self.s)
        self.assertEqual(len(first), 1); self.assertEqual(again, [])

    def test_a_waiting_session_still_takes_a_desk(self):
        a = live(self.tid); term.SESSIONS['run1'] = a
        ws.record(self.s, self.tid, 'run1', 'approval_needed', text='Run it?', source='hook')
        self.assertEqual(bb.live_count(), 1)


# ── PW-234: explicit completion ────────────────────────────────────────────────────────────
class Completion(Base):
    def test_follow_up_context_is_retained_after_a_finish(self):
        self.s.add_comment(self.tid, 'coding', 'agent', 'AGENT REPORT\nFixed the cron; the schedule was UTC.')
        seed = term.seed_text(self.s, self.tid, repo='org/exports', cwd=None)
        self.assertIn('schedule was UTC', seed)


class Routes(Base):
    def test_the_status_route_reports_requests_after_a_restart(self):
        ws.record(self.s, self.tid, 'run1', 'input_needed', request_id='q1', text='Branch?', source='hook')
        with mock.patch.object(server, 'store', self.s):
            st = TestClient(server.app).get(f'/api/tasks/{self.tid}/worker').json()
        self.assertEqual((st['state'], st['requests'][0]['request_id'], st['live']), ('input_needed', 'q1', False))
