"""The phone into the running coding agents (devphone.py): coding_agents, tell_agent and land exist only in the owner's phone chat with
Developer mode on; tell_agent offers the owner's own line for that agent, and
only the owner's pick sends it; land asks back and lands only on the owner's pick; and
nothing here speaks to the phone unasked."""
import os, tempfile, unittest
from types import SimpleNamespace
from unittest import mock

os.environ.setdefault('TASKUARY_HOME', tempfile.mkdtemp())

from taskuary import agents, concierge, devphone, general, landing, peers, remote_assistant as ra, terminal as term, toolcatalog, waitroom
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
