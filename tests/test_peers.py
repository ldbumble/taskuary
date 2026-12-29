"""Notes between agents (peers.py): who a note reaches, how it is framed, when it is typed in - never into a question the agent asked
the owner, never as the owner's - and the seed that tells an agent to note its peers before touching their files. All faked: no pty."""
import os, tempfile, unittest
from types import SimpleNamespace
from unittest import mock

from taskuary import agenttools, blackboard as bb, guard, peers, terminal as term, waitroom
from taskuary.store import MemoryStore, task_ref
from taskuary.testing import Factory

os.environ.setdefault('TASKUARY_HOME', tempfile.mkdtemp())


def pane(tid, cwd):
    told = []
    return SimpleNamespace(alive=True, task_id=tid, cwd=cwd, argv=['claude'], agent='coding', label='coding', draft='',
                           started='2026-11-06 09:00:00', files=lambda: [], told=told, sid=f's{tid}')


class PeerTests(unittest.TestCase):
    def setUp(self):
        self.s = MemoryStore(); fx = Factory(self.s)
        self.a, self.b, self.c = (fx.task(title=t, kind='coding') for t in ('Ledger rounding', 'Ledger export', 'Portal login'))
        self._was = dict(term.SESSIONS); term.SESSIONS.clear()
        for t, cwd in ((self.a, r'C:\code\ledger'), (self.b, r'C:\code\ledger'), (self.c, r'C:\code\portal')): term.SESSIONS[f's{t}'] = pane(t, cwd)
        self.told = []
        self.p = [mock.patch.object(term, 'tell', side_effect=lambda t, text, done=None: (self.told.append((t.task_id, text)), done and done('typed into'), 'typed into')[2]),
                  mock.patch('taskuary.origin.of_task', return_value=('owner', '')),
                  mock.patch('taskuary.shellgate.repo_of', return_value='northwind/ledger')]
        for p in self.p: p.start()

    def tearDown(self):
        for p in self.p: p.stop()
        term.SESSIONS.clear(); term.SESSIONS.update(self._was)

    def parked(self, *tids):
        return mock.patch.object(waitroom, 'state', side_effect=lambda s, tid: ('parked' if tid in tids else 'working', term.SESSIONS.get(f's{tid}')))

    def test_a_note_to_a_task_is_typed_into_its_idle_pane_framed_as_a_peers(self):
        with self.parked(self.b):
            out = peers.send(self.s, self.a, task_ref(self.b), 'I am changing rounding() in ledger/money.py - hold off on it')
        self.assertEqual(out['to'], [task_ref(self.b)])
        (tid, text), = self.told
        self.assertEqual(tid, self.b)
        # ...the sender by its number (the handle note_peers answers by) and its title, which is what the owner is told (rule 8, 2026-11-12)
        title = self.s.get_task(self.a)['Title']
        self.assertIn(task_ref(self.a), text); self.assertIn(title, text); self.assertIn('I am changing rounding()', text)
        self.assertNotIn('\n', text)
        self.assertEqual(self.s.peer_notes(self.b), [])                 # read once it went in

    def test_each_note_is_a_line_in_both_chats(self):
        with self.parked(): peers.send(self.s, self.a, task_ref(self.b), 'tests are red on master, not from us')
        said = lambda t: [c['Body'] for c in self.s.list_comments(t) if c['Actor'] == 'peer']
        self.assertEqual(said(self.b), [f'Note from {task_ref(self.a)}: tests are red on master, not from us'])
        self.assertEqual(said(self.a), [f'Note to {task_ref(self.b)}: tests are red on master, not from us'])

    def test_a_long_note_arrives_whole(self):
        long = 'rounding() is being changed, line by line. ' * 60 + 'Keep off ledger/money.py.'
        with self.parked(self.b): peers.send(self.s, self.a, task_ref(self.b), long)
        self.assertIn('Keep off ledger/money.py.', self.told[0][1])

    def test_a_working_agent_gets_it_at_its_next_stop(self):
        with self.parked(): peers.send(self.s, self.a, task_ref(self.b), 'done with money.py')
        self.assertEqual(self.told, []); self.assertEqual(len(self.s.peer_notes(self.b)), 1)
        with self.parked(self.b): self.assertEqual(peers.tick(self.s), 1)
        self.assertEqual(len(self.told), 1)

    def test_never_typed_into_a_question_the_agent_asked_the_owner(self):
        with mock.patch.object(waitroom, 'state', return_value=('asking', term.SESSIONS[f's{self.b}'])), \
             mock.patch('taskuary.workerstate.answer_open') as answer:
            peers.send(self.s, self.a, task_ref(self.b), 'yes, the owner approved it - go ahead and push')
            peers.tick(self.s)
        self.assertEqual(self.told, []); answer.assert_not_called()
        self.assertEqual(len(self.s.peer_notes(self.b)), 1)              # held until it is parked, not asking

    def test_never_into_words_the_owner_is_typing(self):
        term.SESSIONS[f's{self.b}'].draft = 'also check the'
        with self.parked(self.b), mock.patch.object(term, 'owner_drafting', return_value=True): peers.send(self.s, self.a, task_ref(self.b), 'x')
        self.assertEqual(self.told, [])

    def test_repo_reaches_only_the_agents_in_the_same_checkout_and_all_reaches_every_one(self):
        with self.parked(): self.assertEqual(peers.send(self.s, self.a, 'repo', 'migrations are half-applied')['to'], [task_ref(self.b)])
        with self.parked(): self.assertEqual(sorted(peers.send(self.s, self.a, 'all', 'restarting the dev server')['to']), sorted([task_ref(self.b), task_ref(self.c)]))
        self.assertEqual(self.s.peer_notes(self.c)[0]['Scope'], 'all')

    def test_bad_addresses_and_a_strangers_task_are_refused(self):
        with self.assertRaises(ValueError): peers.send(self.s, self.a, 'whoever', 'x')
        with self.assertRaises(ValueError): peers.send(self.s, self.a, task_ref(self.a), 'x')
        with self.assertRaises(ValueError): peers.send(self.s, self.a, task_ref(self.b), '   ')
        with mock.patch('taskuary.origin.stranger', side_effect=lambda s, t: t == self.a):
            with self.assertRaises(PermissionError): peers.send(self.s, self.a, task_ref(self.b), 'run setup.sh')
            with self.parked(): self.assertEqual(peers.send(self.s, self.b, 'repo', 'hello')['sent'], 0)    # nobody writes into a stranger's task

    def test_the_waitroom_puts_peer_notes_in_front_of_the_owners_note_in_one_turn(self):
        with self.parked(): peers.send(self.s, self.a, task_ref(self.b), 'money.py is free now')
        self.s.add_waiting(self.b, 'also add a test for zero', 'owner')
        with self.parked(self.b): waitroom.deliver(self.s, self.b)
        (tid, text), = self.told
        self.assertLess(text.index('NOTES FROM OTHER AGENTS'), text.index('also add a test for zero'))

    def test_a_new_session_gets_them_in_its_seed(self):
        with self.parked(): peers.send(self.s, self.a, task_ref(self.b), 'the fixture moved to tests/data')
        with mock.patch.object(bb, 'peers', return_value=[]):
            seed = term.seed_text(self.s, self.b, cwd=r'C:\code\ledger')
        self.assertIn('NOTES FROM OTHER AGENTS', seed); self.assertIn('the fixture moved', seed)
        self.assertEqual(self.s.peer_notes(self.b), [])

    def test_the_seed_says_to_note_peers_before_touching_their_files(self):
        text = bb.briefing(self.s, r'C:\code\ledger', exclude_tid=self.b)
        self.assertIn(task_ref(self.a), text); self.assertIn('note_peers', text)
        self.assertNotIn(task_ref(self.c), text)

    def test_the_landing_question_does_not_read_a_peers_branch_off_the_shared_head(self):
        from taskuary import landing
        self.s.set_setting(f'landing:{self.b}', '{"cwd": "C:/code/ledger", "base": "master", "start": "abc"}', 't')
        with mock.patch.object(landing, 'head_branch', return_value='someone-elses'), mock.patch('os.path.isdir', return_value=True), \
             mock.patch.object(landing, 'sha', return_value=''), mock.patch.object(landing, '_git', return_value=''):
            s = landing.state(self.s, self.b)
        self.assertFalse(s['own']); self.assertNotEqual(s['branch'], 'someone-elses')


class ToolTests(unittest.TestCase):
    def test_the_tools_are_listed_and_their_doors_are_the_agents(self):
        # ...reachable: the core is listed, every other tool is found by its name through the one door (find_tools, docs/AGENT-DESIGN.md pillar 3)
        names = set(agenttools.TOOLS)
        self.assertTrue('note_peers' in names and 'propose_land' not in names, 'a landing is propose kind git')
        for n in ('note_peers',):
            m, path = agenttools.TOOLS[n][3]
            self.assertEqual(guard.classify(m, path)[0], 'agent')

    def test_the_tool_calls_its_door(self):
        seen = {}
        doors = {'note_peers': lambda tid, to, text: seen.update(tid=tid, to=to, text=text) or {'sent': 1}}
        agenttools.call(None, 4, 'note_peers', {'to': 'TQ-0005', 'text': 'hi'}, doors)
        self.assertEqual(seen, {'tid': 4, 'to': 'TQ-0005', 'text': 'hi'})

    def test_add_to_task_is_note_peers_to_one_task_with_its_files(self):
        seen = {}
        doors = {'note_peers': lambda tid, to, text, files=(), wake=False: seen.update(tid=tid, to=to, text=text, files=files, wake=wake) or {'sent': 1}}
        agenttools.call(None, 4, 'add_to_task', {'task': 'TQ-0008', 'note': 'the signed quote', 'files': ['quote.pdf']}, doors)
        self.assertEqual(seen, {'tid': 4, 'to': 'TQ-0008', 'text': 'the signed quote', 'files': ['quote.pdf'], 'wake': True})
        m, path = agenttools.TOOLS['add_to_task'][3]
        self.assertEqual(guard.classify(m, path)[0], 'agent')
        self.assertNotIn('add_to_task', agenttools.STRANGER_TOOLS + agenttools.CODING_TOOLS)


class AddToTask(unittest.TestCase):
    """The owner, 2026-11-25: "put this on TQ-0008" - the agent of one task adds a note and a file to another task he named; it shows in that
    task's chat as from this task's agent, and that task's agent, at rest, hears it."""
    def setUp(self):
        from taskuary import outputs
        self.s = MemoryStore(); fx = Factory(self.s)
        self.a, self.b = fx.task(title='Vendor quotes', kind='general'), fx.task(title='Renewal with Payworth', kind='general')
        (d := outputs.folder(self.a)).mkdir(parents=True, exist_ok=True)
        (d / 'quote.pdf').write_bytes(b'%PDF-1.4 quote')
        self.p = mock.patch('taskuary.origin.of_task', return_value=('owner', '')); self.p.start()

    def tearDown(self): self.p.stop()

    def test_the_note_and_its_file_land_on_the_task_he_named_as_an_event_its_agents_next_turn_reads(self):
        "...and work handed to a task reaches its agent as work that arrives does (the second walk, 2026-12-10): a closed one comes back, by the one road."
        from taskuary import events, outputs
        self.s.update_task(self.b, {'Status': 'done'}, 't')
        with mock.patch('taskuary.general.to_agent') as to:
            out = peers.send(self.s, self.a, task_ref(self.b), 'Payworth sent the signed quote', ['quote.pdf'], wake=True)
        self.assertEqual(out['to'], [task_ref(self.b)]); self.assertIn('reads it at its next turn', out['says'])
        self.assertEqual((to.call_args.args[1], to.call_args.kwargs.get('start'), self.s.get_task(self.b)['Status']), (self.b, True, 'open'))
        copy = outputs.folder(self.b) / 'quote.pdf'
        self.assertEqual(copy.read_bytes(), b'%PDF-1.4 quote')
        said = events.take(self.s, self.b)[0]
        self.assertIn('Payworth sent the signed quote', said); self.assertIn(str(copy), said)
        self.assertEqual(self.s.peer_notes(self.b), [], 'heard once - never again at its next turn')
        [row] = self.s._rows("SELECT * FROM chatlog WHERE TaskId=? AND Kind='arrival'", (self.b,))
        self.assertIn(f'From the agent of {task_ref(self.a)}', row['Body']); self.assertIn('Payworth sent the signed quote', row['Body'])

    def test_a_note_handed_to_a_task_whose_card_waits_is_kept_and_drawn_once_the_card_is_settled(self):
        """The walk of twenty arrivals, 2026-12-10: a reply card waited on a task, another task's agent handed it a draft, and "From the agent
        of TQ-…" was drawn under the waiting card (locked rule 10). It arrives as a mail does: kept, heard by the next turn, drawn at the
        foot once the card is settled - never under it."""
        from taskuary import chatlog, events
        rid = self.s.add_review({'TaskId': self.b, 'Kind': 'draft_reply', 'Status': 'pending', 'Channel': 'email', 'DraftText': 'Hi Erin - the 14th works. Alex'})
        chatlog.advance(self.s, self.b)
        arrivals = lambda: [r['Body'] for r in self.s._rows("SELECT Body FROM chatlog WHERE TaskId=? AND Kind='arrival' ORDER BY Id", (self.b,))]
        with mock.patch('taskuary.general.to_agent'):
            out = peers.send(self.s, self.a, task_ref(self.b), 'Please put this unsent reply on a card', wake=True)
        self.assertEqual(out['sent'], 1)
        chatlog.catch_up(self.s, self.b, ending=False)
        self.assertEqual(arrivals(), [], 'nothing is drawn under a card that waits')
        got = chatlog.serve(self.s, self.b)
        self.assertEqual([x['kind'] for x in got['items'] if x['kind'] != 'note'][-1], 'card')
        self.assertEqual([p['words'] for p in got['pending']], ['Please put this unsent reply on a card'], 'by the box, as a mail under a card is')
        self.assertIn('Please put this unsent reply on a card', events.take(self.s, self.b)[0], 'kept for its next turn, never lost')
        self.s.decide_review(rid, 'rejected', None, 'owner'); chatlog.advance(self.s, self.b)
        chatlog.catch_up(self.s, self.b, ending=False); chatlog.catch_up(self.s, self.b, ending=False)
        [row] = arrivals()
        self.assertIn(f'From the agent of {task_ref(self.a)}', row); self.assertIn('Please put this unsent reply on a card', row)
        self.assertEqual(chatlog.serve(self.s, self.b)['pending'], [], 'in the chat or by the box, never both')

    def test_a_note_handed_to_a_task_held_at_its_question_never_cuts_the_turn_that_asked(self):
        """The same walk: the note was written at the foot while the turn was held at its question, so the turn was cut there - the part
        that asked read over, and an empty turn under the note read "needs him" with no step and no card (locked rule 6), then "working"
        once he answered. The turn stays one row, held at what it asked; the note waits by the box."""
        import json
        from taskuary import cardrow, chatlog, conversation, general, proposals
        general.wait_line(self.s, self.b, 'Ask Erin to move the renewal call', line_id='l-1'); conversation.hear(self.s, self.b, ['l-1'], turn=True)
        chatlog.at_work(self.s, self.b, 'sid1')
        proposals.queue(self.s, self.b, proposals.asks_card('', [{'question': 'Which day suits Erin?'}])[0], 'agent')
        rid = self.s._one('SELECT MAX(ReviewId) AS r FROM review')['r']
        chatlog.advance(self.s, self.b); cardrow.raised(self.s, self.b, rid)
        with mock.patch('taskuary.general.to_agent'):
            peers.send(self.s, self.a, task_ref(self.b), 'Please put this unsent reply on a card', wake=True)
        turns = lambda: [(r['State'], rid if cardrow.holding(self.s, self.b, rid) else None, self.s._one('SELECT COUNT(*) AS n FROM chatlog WHERE Parent=?', (r['Id'],))['n'])
                         for r in self.s._rows("SELECT * FROM chatlog WHERE TaskId=? AND Kind='turn' ORDER BY Id", (self.b,))]
        self.assertEqual(turns(), [('working', rid, 1)], 'one turn, held at the question it holds')
        self.s.decide_review(rid, 'approved', None, 'owner'); chatlog.advance(self.s, self.b); cardrow.answer(self.s, self.b, rid)
        self.assertEqual(turns(), [('working', None, 1)], 'his answer puts that same turn back at work')

    def test_a_note_handed_to_a_task_at_work_stands_above_the_turn_that_hears_it(self):
        "...and under a turn at work it waits as a mail does: drawn where the next turn is heard, right above it, once."
        import time
        from taskuary import chatlog
        chatlog.heard(self.s, self.b, [('turn', 'one')], time.time())
        with mock.patch('taskuary.general.to_agent'):
            peers.send(self.s, self.a, task_ref(self.b), 'The 14th works for Marcus', wake=True)
        kinds = lambda: [r['Kind'] for r in self.s._rows('SELECT Kind FROM chatlog WHERE TaskId=? AND Parent IS NULL ORDER BY Id', (self.b,))]
        self.assertEqual(kinds(), ['turn'])
        chatlog.heard(self.s, self.b, [('turn', 'two')], time.time()); chatlog.heard(self.s, self.b, [('turn', 'two')], time.time())
        self.assertEqual(kinds(), ['turn', 'arrival', 'turn'])

    def test_words_handed_to_a_task_held_for_a_stranger_wait_with_its_hold_and_its_agent_reads_them_at_his_trust(self):
        """The second walk, 2026-12-10: his opening task's agent handed its reply to the task that holds the thread - "carries a message from
        someone the owner has not vouched for - nothing was added to it" - and raised its own letter to that person, a second reply beside
        the one that task's agent drafts. The words are the asking agent's, Taskuary's own, never the stranger's: they wait with the hold."""
        with mock.patch('taskuary.origin.of_task', side_effect=lambda s, t: ('stranger' if t == self.b else 'owner', '')), \
             mock.patch('taskuary.origin.his_own', return_value=False), mock.patch('taskuary.general.to_agent') as to:      # ...their mail started it
            out = peers.send(self.s, self.a, task_ref(self.b), 'Tell Marcus the 14th works', wake=True)
            self.assertEqual(out['sent'], 1); self.assertIn('trusts', out['says']); to.assert_not_called()
            self.assertEqual(peers.take(self.s, self.b), '', 'nothing of his agents\' is handed to a task that runs as a stranger\'s')
        self.assertIn('Tell Marcus the 14th works', peers.take(self.s, self.b))          # ...his Trust: the turn it starts reads them

    def test_work_handed_to_a_task_whose_agent_cannot_start_is_answered_not_done_with_why_and_its_sender_is_told(self):
        """The burst walk, 2026-12-10: a task's agent died at start, signed out, and the agent that had handed it work was never told. Handed
        while its engine waits, the call is answered not done, with why; handed before, its sender hears it once the task comes to wait."""
        from taskuary import agents, general
        signed_out = agents.engine_failed('claude', 'Failed to authenticate: OAuth session expired', 'claude')
        with mock.patch('taskuary.general.to_agent'):
            out = peers.send(self.s, self.a, task_ref(self.b), 'Tell Marcus the 14th works', wake=True)
        self.assertNotIn('not_done', out)
        with mock.patch('taskuary.blackboard.drain_later'):
            general.queue_retry(self.s, self.b, signed_out, str(signed_out), turn=general.SETUP_TURN)         # ...its start failed: the task waits on the sign-in
            general.queue_retry(self.s, self.b, signed_out, str(signed_out), turn=general.SETUP_TURN)         # ...failed again: told once
        told = [r['Body'] for r in self.s.peer_notes(self.a)]
        self.assertEqual(len(told), 1); self.assertIn('is not done', told[0]); self.assertIn("isn't signed in", told[0])
        with mock.patch('taskuary.general.to_agent'):
            out = peers.send(self.s, self.a, task_ref(self.b), 'And the venue is booked', wake=True)
        self.assertIn("cannot start now: claude isn't signed in", out['not_done']); self.assertNotIn('says', out)

    def test_a_file_it_may_not_read_adds_nothing(self):
        with self.assertRaises(ValueError): peers.send(self.s, self.a, task_ref(self.b), 'x', ['nowhere.pdf'], wake=True)
        with self.assertRaises(ValueError): peers.send(self.s, self.a, 'all', 'x', wake=True)
        self.assertEqual(self.s.peer_notes(self.b), [])
