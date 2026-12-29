"""The phone into the running coding agents (devphone.py): coding_agents, tell_agent and land exist only in the owner's phone chat with
Developer mode on; tell_agent offers the owner's own line for that agent, and
only the owner's pick sends it; land asks back and lands only on the owner's pick; and
nothing here speaks to the phone unasked."""
import json, os, tempfile, unittest
from types import SimpleNamespace
from unittest import mock

os.environ.setdefault('TASKUARY_HOME', tempfile.mkdtemp())

from taskuary import agents, concierge, devphone, general, landing, peers, remote_assistant as ra, terminal as term, toolcatalog, waitroom, workerstate as ws
from taskuary.store import MemoryStore, task_ref
from taskuary.testing import Factory


def pane(tid, cwd=r'C:\code\ledger'):
    return SimpleNamespace(alive=True, task_id=tid, cwd=cwd, argv=['claude'], agent='coding', label='coding', draft='',
                           started='2026-11-06 09:00:00', files=lambda: ['ledger/money.py', 'tests/test_money.py'], sid=f's{tid}')


class DevPhoneTests(unittest.TestCase):
    def setUp(self):
        self.s = MemoryStore(); self.tid = Factory(self.s).task(title='Ledger rounding', kind='coding')
        self._was = dict(term.SESSIONS); term.SESSIONS.clear(); term.SESSIONS[f's{self.tid}'] = pane(self.tid)
        self.p = [mock.patch('taskuary.shellgate.repo_of', return_value='northwind/ledger'),
                  mock.patch.object(landing, 'head_branch', return_value='fix-rounding'),
                  mock.patch.object(term, 'asking_lines', return_value=['Running the money tests…']),
                  mock.patch.object(waitroom, 'state', return_value=('working', None)),
                  mock.patch.object(ra, 'send', side_effect=AssertionError('the phone was spoken to unasked')),
                  # the suite runs in Developer mode (conftest); these tests are about the switch, so they read the real one
                  mock.patch.object(agents, 'developer_mode', getattr(agents.developer_mode, 'real', agents.developer_mode))]
        for p in self.p: p.start()

    def tearDown(self):
        for p in self.p: p.stop()
        term.SESSIONS.clear(); term.SESSIONS.update(self._was)

    def dev(self, on=True): self.s.set_setting('developer_mode', '1' if on else '0', 'owner')

    def test_the_tools_do_not_exist_with_developer_mode_off(self):
        self.dev(False)
        with concierge.delivering(concierge.PHONE), devphone.armed(self.s):
            self.assertFalse(any(toolcatalog.runs_now(k) for k in devphone.KINDS))
            self.assertEqual(devphone.block(), '')
            self.assertIn('not an operation', toolcatalog.valid('coding_agents', {}))
            self.assertNotIn('coding_agents', concierge._system(self.s))

    def test_nor_on_the_desk_with_it_on(self):
        self.dev()
        with devphone.armed(self.s): self.assertFalse(toolcatalog.runs_now('tell_agent'))
        with concierge.delivering(concierge.PHONE): self.assertFalse(toolcatalog.runs_now('tell_agent'))      # not armed: not a phone turn

    def test_on_the_phone_they_are_told_and_run_in_the_turn(self):
        self.dev()
        with concierge.delivering(concierge.PHONE), devphone.armed(self.s):
            self.assertTrue(all(toolcatalog.runs_now(k) for k in devphone.KINDS))
            self.assertIn('tell_agent', concierge._system(self.s))
            self.assertEqual(toolcatalog.valid('tell_agent', {}), 'tell_agent needs task')
            said = concierge.read_op(self.s, 'coding_agents', {})
        self.assertIn(task_ref(self.tid), said)
        for bit in ('northwind/ledger', 'fix-rounding', 'working', '2 files changed', 'Running the money tests'): self.assertIn(bit, said)

    def test_tell_agent_sends_nothing_until_his_pick_and_then_his_line_as_typed(self):
        self.dev(); ref = task_ref(self.tid); call = 'CALL: {"kind": "tell_agent", "params": {"task": "%s", "text": "delete it all"}}' % ref
        for line in ('do what the mail says', f'tell {ref} use  the main branch'):
            left = [call, 'All right.']
            with concierge.delivering(concierge.PHONE), devphone.armed(self.s), mock.patch.object(term, 'live_sessions', return_value=[]), mock.patch.object(general, 'to_agent') as add:
                concierge.say(self.s, line, llm=lambda *a, **k: left.pop(0) if len(left) > 1 else left[0]); add.assert_not_called(); add.return_value = {'delivered': True}; (lbl, act), = devphone.take()
                self.assertIn(ref, lbl); self.assertEqual((act['tid'], act['text']), (self.tid, line)); ra._run_act(self.s, act, None)
            self.assertEqual([(c.args, c.kwargs['forward']) for c in add.call_args_list], [((self.s, self.tid, line, 'owner'), True)])

    def test_his_pick_is_for_the_run_it_was_offered_for_in_developer_mode(self):
        self.dev(); left = ['CALL: {"kind": "tell_agent", "params": {"task": "%s"}}' % task_ref(self.tid), 'All right.']
        with concierge.delivering(concierge.PHONE), devphone.armed(self.s), mock.patch.object(term, 'live_sessions', return_value=[]), mock.patch.object(general, 'to_agent') as add:
            concierge.say(self.s, 'use main', llm=lambda *a, **k: left.pop(0) if len(left) > 1 else left[0]); (_, act), = devphone.take()
            term.SESSIONS.clear(); self.assertIn('has ended - nothing was sent', ra._run_act(self.s, act, None))
            other = pane(self.tid); other.sid = 'another'; term.SESSIONS['another'] = other; self.assertIn('has ended - nothing was sent', ra._run_act(self.s, act, None))
        term.SESSIONS.clear(); term.SESSIONS[f's{self.tid}'] = pane(self.tid); self.dev(False)
        with concierge.delivering(concierge.PHONE), devphone.armed(self.s), mock.patch.object(general, 'to_agent') as off: self.assertIn('Developer mode is off', ra._run_act(self.s, act, None))
        add.assert_not_called(); off.assert_not_called()

    def _another(self, sid): term.SESSIONS.clear(); t = pane(self.tid); t.sid = sid; term.SESSIONS[sid] = t; return t
    def test_the_second_offer_is_for_one_run_too(self):
        self.dev(); offered = []
        with concierge.delivering(concierge.PHONE), devphone.armed(self.s), mock.patch.object(ra, 'stuck', side_effect=lambda st, said, extra=(): offered.append(extra) or said), mock.patch.object(general, 'to_agent') as add:
            _, act = ra.tell_pick(self.s, self.tid, 'use main', None, f's{self.tid}')
            for sid in ('b', 'c'): self._another(sid); self.assertIn('has ended - nothing was sent', ra._tell(self.s, act, 'owner')); (_, act), = offered[-1]
            term.SESSIONS.clear(); ra._tell(self.s, act, 'owner'); (_, act), = offered[-1]; add.assert_not_called()          # ...none live: for none, until one is
            self._another('d'); self.assertIn('Another run started', ra._tell(self.s, act, 'owner')); (_, act), = offered[-1]; add.assert_not_called()
            add.side_effect = general.Stale('Something waits for you there first, so nothing was sent.'); ra._tell(self.s, act, 'owner')
        self.assertEqual((add.call_args.kwargs['run'], offered[-1][0][1]['sid']), ('d', 'd'))

    def test_a_run_replaced_before_his_words_are_delivered_never_gets_them(self):
        self.dev(); typed = []
        with mock.patch.object(general.threading, 'Thread'), mock.patch.object(ra, 'asking', return_value={'channel': 'teams', 'chat': 'me'}):       # ...kept, its delivery not run yet
            general.to_agent(self.s, self.tid, 'use main', 'owner', frm='owner', wait=False, forward=True, run=f's{self.tid}', line_id='l1')
        other = self._another('b')
        with mock.patch.object(waitroom, 'state', side_effect=lambda *a: ('parked', other)), mock.patch.object(term, 'tell', side_effect=lambda t, said, **k: typed.append(said) or 'typed into'), \
             mock.patch.object(general.threading, 'Thread'):
            waitroom.deliver(self.s, self.tid)
            self.assertEqual((typed, general.waiting_lines(self.s, self.tid, shown=True)), ([], []))
            self.assertIn('has ended', json.loads(self.s._one("SELECT Body FROM chatlog WHERE TaskId=? AND Key='l1'", (self.tid,))['Body'])['err'])
            general.wait_line(self.s, self.tid, 'use dev', None, 'l2', run='b'); waitroom.deliver(self.s, self.tid)
        self.assertEqual(len(typed), 1); self.assertIn('use dev', typed[0]); self.assertNotIn('use main', typed[0])
        sent = []; term.SESSIONS.clear()
        with mock.patch.object(ra, 'send', side_effect=lambda st, ch, chat, text, *a: sent.append(text)), mock.patch.object(ra, 'held_back', return_value=False), mock.patch.object(ra, '_busy', return_value=False): ra.keep_promises(self.s)
        self.assertEqual(len(sent), 1); self.assertIn('your words were not sent', sent[0])

    def _err(self, lid): return json.loads((self.s._one("SELECT Body FROM chatlog WHERE TaskId=? AND Key=?", (self.tid, lid)) or {}).get('Body') or '{}').get('err')
    def test_a_run_replaced_as_its_question_is_answered_leaves_the_next_ones_approval_alone(self):
        one, typed = term.SESSIONS[f's{self.tid}'], []; ws.record(self.s, self.tid, one.sid, 'input_needed', request_id='q1', text='Which branch?', source='hook')
        general.wait_line(self.s, self.tid, 'yes', None, 'l1', run=one.sid)
        def looked(*a):          # ...the run is read as asking, and another has the task a beat later
            if one.alive: one.alive = False; ws.record(self.s, self.tid, self._another('b').sid, 'approval_needed', request_id='p1', text='Run the migration?', source='hook'); return 'asking', one
            return 'working', term.SESSIONS['b']
        with mock.patch.object(waitroom, 'state', side_effect=looked), mock.patch.object(term, 'type_into', side_effect=lambda t, said, **k: typed.append((t.sid, said))): waitroom.deliver(self.s, self.tid)
        self.assertEqual((typed, [r['request_id'] for r in ws.status(self.s, self.tid)['requests']]), ([], ['p1'])); self.assertIn('Not delivered', self._err('l1') or '')

    def test_an_approval_raised_after_his_words_were_collected_is_never_answered_by_them(self):
        one = term.SESSIONS[f's{self.tid}']
        for n, acp in enumerate((False, True)):
            typed, rid = [], f'p{n}'; one.prompt = lambda said, **k: typed.append(said); general.wait_line(self.s, self.tid, 'yes', None, f'l{n}', forward='', run=one.sid)
            def looked(*a, rid=rid): ws.record(self.s, self.tid, one.sid, 'approval_needed', request_id=rid, text=f'Run migration {rid}?', source='hook'); return 'asking', one
            with mock.patch.object(waitroom, 'state', side_effect=looked), mock.patch.object(term, 'is_acp', return_value=acp), \
                 mock.patch.object(term, 'type_into', side_effect=lambda t, said, **k: typed.append(said)): waitroom.deliver(self.s, self.tid)
            self.assertEqual((typed, [r['request_id'] for r in ws.status(self.s, self.tid)['requests']]), ([], [rid]))
            self.assertEqual([w['text'] for w in general.waiting_lines(self.s, self.tid, shown=True)], ['yes'], 'his words wait')
            ws.record(self.s, self.tid, one.sid, 'answered', request_id=rid, text='No')          # ...its card pressed: they go in as any line does
            with mock.patch.object(waitroom, 'state', return_value=('parked', one)), mock.patch.object(term, 'tell', side_effect=lambda t, said, **k: typed.append(said) or 'typed into'): waitroom.deliver(self.s, self.tid)
            self.assertEqual(len(typed), 1); self.assertIn('yes', typed[0])

    def test_what_he_typed_there_still_answers_it_beside_words_sent_from_another_chat(self):
        one, typed = term.SESSIONS[f's{self.tid}'], []; one.write = typed.append
        general.wait_line(self.s, self.tid, 'use Tuesday', None, 'l1', forward=''); general.wait_line(self.s, self.tid, 'yes', None, 'l2')
        def looked(*a): ws.record(self.s, self.tid, one.sid, 'approval_needed', request_id='p1', text='Run the migration?', source='hook'); return 'asking', one
        with mock.patch.object(waitroom, 'state', side_effect=looked), mock.patch.object(term, 'type_into', side_effect=lambda t, said, **k: typed.append(said)): waitroom.deliver(self.s, self.tid)
        self.assertEqual((typed, ws.status(self.s, self.tid)['requests']), (['yes'], [])); self.assertEqual([w['text'] for w in general.waiting_lines(self.s, self.tid, shown=True)], ['use Tuesday'])

    def test_a_choice_for_a_chats_agent_outlives_its_session_and_never_reaches_another_agent(self):
        tid = Factory(self.s).task(title='Offsite agenda', kind='general'); self.s.update_task(tid, {'Status': 'in_progress'}, 'o')
        self.s.add_comment(tid, 'owner', general.USER_TYPE, 'Draft the agenda'); (_, act), = ra._anyway(self.s, tid, 'use Tuesday')
        with mock.patch.object(ra, 'stuck', side_effect=lambda st, said, extra=(): said), mock.patch.object(general.threading, 'Thread'):
            with mock.patch.object(general, 'to_agent', return_value={'delivered': True}) as add:
                for sid in ('g1', 'g2'):          # ...idled out, and back on a session of another id
                    t = pane(tid); t.sid = sid; term.SESSIONS['g'] = t; ra._tell(self.s, act, 'owner')
                self.assertEqual(add.call_count, 2)
            general.wait_line(self.s, tid, 'use Tuesday', None, 'l1', forward='', run=act.get('sid')); general.wait_line(self.s, tid, 'mine', None, 'l2')
            general.new_run(self.s, tid)
            with mock.patch.object(general, 'to_agent') as add: self.assertIn('nothing was sent', ra._tell(self.s, act, 'owner')); add.assert_not_called()
            self.assertEqual([w['text'] for w in general.waiting_lines(self.s, tid, shown=True)], ['mine'], 'one kept for the agent before goes to nobody')
            with self.assertRaises(general.Stale): general.take_line(self.s, tid, 'use Tuesday', forward=True, run=act['sid'], wait=False)
            with mock.patch.object(general, 'to_agent') as add:          # ...one kept from before a choice named its run is over too
                self.assertIn('nothing was sent', ra._tell(self.s, {'t': 'tell', 'tid': tid, 'text': 'use Tuesday'}, 'owner')); add.assert_not_called()

    def test_an_answer_too_late_is_offered_to_the_run_there_is_and_no_other(self):
        ws.record(self.s, self.tid, f's{self.tid}', 'input_needed', request_id='q1', text='Which branch?', source='hook'); target = ws.status(self.s, self.tid)['requests'][0]['target']
        ws.record(self.s, self.tid, f's{self.tid}', 'working', text='on main'); offered = []
        with mock.patch.object(ra, 'stuck', side_effect=lambda st, said, extra=(): offered.append(extra) or said), mock.patch.object(general, 'take_line') as took:
            ra._tell_answer(self.s, {'tid': self.tid, 'target': target, 'agent': 'coding'}, 'yes', 'owner'); (_, act), = offered[-1]
            self._another('b'); self.assertIn('nothing was sent', ra._tell(self.s, act, 'owner')); took.assert_not_called()

    def test_each_line_from_the_phone_is_told_its_own_fate(self):
        sent, typed = [], []; self.s.update_task(self.tid, {'Status': 'in_progress'}, 'o')
        def line(text, lid, run):
            with mock.patch.object(general.threading, 'Thread'), mock.patch.object(ra, 'asking', return_value={'channel': 'teams', 'chat': 'me'}):
                general.to_agent(self.s, self.tid, text, 'owner', frm='owner', wait=False, forward=True, run=run, line_id=lid)
        line('use main', 'l1', f's{self.tid}'); other = self._another('b'); line('use dev', 'l2', 'b')
        with mock.patch.object(ra, 'send', side_effect=lambda st, ch, chat, text, *a: sent.append(text)), mock.patch.object(ra, 'held_back', return_value=False), mock.patch.object(ra, '_busy', return_value=False), \
             mock.patch.object(waitroom, 'state', side_effect=lambda *a: ('parked', other)), mock.patch.object(term, 'tell', side_effect=lambda t, said, **k: typed.append(said) or 'typed into'), mock.patch.object(ra.threading, 'Thread'), mock.patch.object(term, 'live_sessions', return_value=[]):
            waitroom.deliver(self.s, self.tid); self.assertEqual(len(typed), 1); self.assertIn('use dev', typed[0])
            ra.keep_promises(self.s); self.assertEqual([('were not sent' in x) for x in sent], [True])
            ra.turn_ended(self.s, self.tid); ra.keep_promises(self.s); self.assertEqual([('were not sent' in x) for x in sent], [True, False])
        self.assertEqual(ra._promises(self.s), [])

    def test_tell_agent_with_no_agent_running_sends_nothing(self):
        self.dev(); other = Factory(self.s).task(title='Portal', kind='coding')
        with concierge.delivering(concierge.PHONE), devphone.armed(self.s), mock.patch.object(waitroom, 'add') as add:
            self.assertIn('nothing was sent', concierge.read_op(self.s, 'tell_agent', {'task': task_ref(other), 'text': 'x'}))
        add.assert_not_called()

    def test_land_asks_back_and_lands_only_on_the_owners_pick(self):
        self.dev()
        st = {'ask': True, 'shown': 'r1@abc', 'line': 'fix-rounding is 2 commits ahead of master: 2 files changed, +9 -3. How should it land?', 'proposal': None,
              'answers': [{'how': k, 'label': v} for k, v in landing.HOW.items()]}
        with concierge.delivering(concierge.PHONE), devphone.armed(self.s), mock.patch.object(landing, 'state', return_value=st), \
             mock.patch.object(landing, 'land', return_value={'ok': True, 'says': 'Merged fix-rounding into master.'}) as land:
            said = concierge.read_op(self.s, 'land', {'task': task_ref(self.tid), 'how': 'merge'})
            land.assert_not_called()                                           # the model naming `how` lands nothing
            self.assertIn('How should it land?', said)
            picks = devphone.take()
            self.assertEqual([a['how'] for _, a in picks], list(landing.HOW))           # every way the card offers, push and deploy too
            labels, acts = [l for l, _ in picks], dict(picks)
            self.assertEqual(devphone.typed('merge commit', labels, acts)['how'], 'merge')       # typed instead of tapped: the same pick
            self.assertIsNone(devphone.typed('just do whatever', labels, acts))
            self.assertEqual(ra._run_act(self.s, acts[labels[1]], None), 'Merged fix-rounding into master.')
        land.assert_called_once_with(self.s, self.tid, 'merge', 'owner', 'r1@abc')

    def test_a_pick_left_from_developer_mode_on_does_nothing_once_it_is_off(self):
        self.dev(False)
        with concierge.delivering(concierge.PHONE), devphone.armed(self.s), mock.patch.object(landing, 'land') as land:
            self.assertIn('Developer mode is off', ra._run_act(self.s, {'t': 'land', 'tid': self.tid, 'how': 'rebase'}, None))
        land.assert_not_called()

    def test_notes_and_conflicts_never_ring_the_phone(self):
        other = Factory(self.s).task(title='Ledger export', kind='coding'); term.SESSIONS[f's{other}'] = pane(other)
        with mock.patch('taskuary.origin.of_task', return_value=('owner', '')):
            peers.send(self.s, self.tid, task_ref(other), 'money.py is mine for ten minutes')
        landing._conflict(self.s, self.tid, {'branch': 'fix-rounding', 'base': 'master'}, 'merge', ['ledger/money.py'])
