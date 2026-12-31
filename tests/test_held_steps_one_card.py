"""ONE CARD, ONE APPROVE FOR A TURN'S HELD STEPS (the owner, 2026-11-09: "this should be one action button and one card"): steps held under the
same owner line share a turn; the one Approve runs each through the same decide door, in order, stops at the first failure and says which,
and the agent hears once."""
import json, unittest
from types import SimpleNamespace
from unittest import mock

from taskuary import card, general, proposals, shellgate as sg, verdicts
from taskuary.store import MemoryStore
from taskuary.testing import Factory, ran_by

HELD = r'C:\work\portal'


class HeldStepsOneCard(unittest.TestCase):
    def setUp(self):
        self.s = MemoryStore(); self.tid = Factory(self.s).task('Ship the portal fix to deploy')

    def hold(self, cmd):
        sg.check(self.s, self.tid, 'run1', cmd, 'Bash', HELD)
        return self.s._rows("SELECT * FROM review WHERE TaskId=? AND Kind='action' AND Status='pending' ORDER BY ReviewId", (self.tid,))[-1]

    def turn(self, rv): return json.loads(rv['DraftText'])['turn']

    def test_steps_under_one_owner_line_share_a_turn_and_a_later_line_starts_another(self):
        a, b = self.hold('git push origin deploy'), self.hold('git push origin master')
        self.assertEqual(self.turn(a), self.turn(b))
        self.s.add_comment(self.tid, 'owner', general.USER_TYPE, 'and tag it')
        self.assertNotEqual(self.turn(self.hold('git push origin v2')), self.turn(a))

    def run_all(self, rcs, verb='approve'):
        ids = [self.hold(c)['ReviewId'] for c in ('git push origin deploy', 'git push origin master', 'git push origin --tags')]
        ran, told, seen = [], [], []
        def run(argv, **k): ran.append(argv[-1]); rc = rcs[len(ran) - 1]; return SimpleNamespace(returncode=rc, stdout=b'ok' if not rc else b'rejected', stderr=b'')
        real = verdicts.decide
        def door(store, rv, v, **kw): seen.append(rv['ReviewId']); return real(store, rv, v, **kw)
        with mock.patch.object(sg.subprocess, 'run', run), ran_by(run), mock.patch.object(sg.os.path, 'isdir', lambda p: p == HELD), \
             mock.patch.object(sg, 'git_bash', return_value='bash'), mock.patch.object(sg, '_tell', lambda st, tid, t, **k: told.append(t)):
            out = sg.approve_steps(self.s, ids, door, 'owner', verb)
        return ids, out, ran, told, seen

    def test_one_approve_runs_every_step_in_order_through_the_decide_door_and_tells_the_agent_once(self):
        ids, out, ran, told, seen = self.run_all([0, 0, 0])
        self.assertTrue(out['ok']); self.assertEqual(seen, ids, 'each step through the one decide door, in order')
        self.assertEqual(ran, ['git push origin deploy', 'git push origin master', 'git push origin --tags'])
        self.assertEqual([self.s.get_review(i)['Status'] for i in ids], ['approved'] * 3)
        self.assertEqual(len(told), 1, told)

    def test_it_stops_at_the_first_failure_and_says_which(self):
        ids, out, ran, told, _ = self.run_all([0, 1, 0])
        self.assertFalse(out['ok']); self.assertEqual(out['failed']['step'], 2); self.assertEqual(out['failed']['review'], ids[1])
        self.assertEqual(len(ran), 2, 'the third step never ran'); self.assertEqual(out['left'], [ids[2]])
        [t] = told; self.assertIn('step 2 failed', t)

    def test_a_step_that_failed_is_over_and_the_agents_never_a_card_still_lit(self):
        # the owner, 2026-11-10 ("no idea what this is. it's broken"): "1 of 2 ran - the rest wait" with Approve lit under the failure; the agent,
        # told they still waited, worked the failure while his next press ran the same step into it again
        ids, out, ran, told, _ = self.run_all([0, 1, 0])
        self.assertEqual([self.s.get_review(i)['Status'] for i in ids], ['approved', 'superseded', 'superseded'])
        self.assertIn('exited with code 1: rejected', self.s.get_review(ids[1])['ActError'])
        self.assertIsNone(card.pending(self.s, self.tid, 'held'), 'nothing on the card waits on him')
        self.assertEqual(len(told), 1, told)
        again = sg.approve_steps(self.s, ids[1:], verdicts.decide)                      # a second press on the old card runs nothing
        self.assertFalse(again['ok']); self.assertEqual(len(ran), 2)

    def test_a_step_refused_while_it_waits_is_never_answered_as_decided_already(self):
        # every refusal came back `already`, which a card reads as "decided elsewhere, nothing to say": his press on a step that still waited
        # lit Approve again with no word why. `already` is the decide door's own word now, said only of a step that was answered
        rid = self.hold('git push origin deploy')['ReviewId']
        self.assertTrue(verdicts._claim_act(self.s, rid))                              # ...its act is running on another press
        try: out = sg.approve_steps(self.s, [rid], verdicts.decide)
        finally: verdicts._RUNNING.discard(rid)
        self.assertEqual((out['ok'], out['status'], out['left'], out['failed']), (False, 'pending', [rid], None))
        self.assertNotIn('already', out); self.assertIn('nothing was run again', out['send_error'])
        with mock.patch.object(sg, '_no'): self.assertTrue(sg.approve_steps(self.s, [rid], verdicts.decide, verb='reject')['ok'])
        self.assertTrue(sg.approve_steps(self.s, [rid], verdicts.decide)['already'], 'one that was answered is')

    def test_the_failure_is_the_line_that_says_why_never_the_list_of_files(self):
        said = 'U site/a.js\nU site/b.js\nerror: Merging is not possible because you have unmerged files.\nhint: Fix them up\nfatal: Exiting.'
        self.assertEqual(sg.failed(said, 128), 'The held step failed: error: Merging is not possible because you have unmerged files.')
        self.assertEqual(sg.failed('To example.com:org/app.git\n ! [rejected] master -> master (fetch first)\nerror: failed to push some refs', 1),
                         'The held step failed: error: failed to push some refs — ! [rejected] master -> master (fetch first)')   # ...git's own why (say.reason)
        self.assertEqual(sg.failed('', 3), 'The held step failed: exit 3')

    def ended(self):
        "The turn's end as every road files it (turnend.file); the queued presses it lets go run, and are waited for here."
        import threading
        from taskuary import turnend
        turnend.file(self.s, self.tid, 'run1', 'hook', 'merged it')
        for t in [t for t in threading.enumerate() if t.name.startswith('queued-presses-')]: t.join(10)

    def test_a_card_pressed_while_its_agent_works_is_queued_and_runs_once_its_turn_ends(self):
        # locked rule 2, a press never leaves nothing happening: it answered "press it again once its turn has ended", nothing run and nothing
        # queued. Now the press is kept, its card working, and the steps run in order, once, when the turn ends - the agent told once
        busy = SimpleNamespace(sid='run1', alive=True, task_id=self.tid, busy=True)
        ids = [self.hold(c)['ReviewId'] for c in ('git push origin deploy', 'git push origin master')]
        ran, told = [], []
        def run(argv, **k): ran.append(argv[-1]); return SimpleNamespace(returncode=0, stdout=b'ok', stderr=b'')
        with mock.patch.dict('taskuary.terminal.SESSIONS', {'run1': busy}, clear=True), mock.patch.object(sg.subprocess, 'run', run), ran_by(run), \
             mock.patch.object(sg.os.path, 'isdir', lambda p: p == HELD), mock.patch.object(sg, 'git_bash', return_value='bash'), \
             mock.patch.object(sg, '_tell', lambda st, tid, t, **k: told.append(t)):
            out = sg.approve_steps(self.s, ids, verdicts.decide, 'owner')
            self.assertNotIn('press it again', json.dumps(out)); self.assertTrue(out['ok'], out); self.assertEqual(ran, [])
            self.assertEqual([card.state_of(self.s.get_review(i)) for i in ids], ['pressed'] * 2, 'working on its card, never lit for a second press')
            again = verdicts.decide(self.s, self.s.get_review(ids[0]), 'approve')
            self.assertFalse(again['ok']); self.assertEqual(ran, [], 'a second press runs nothing and queues nothing twice')
            busy.busy = False
            self.ended()
            self.assertEqual(ran, ['git push origin deploy', 'git push origin master'])
            self.assertEqual([self.s.get_review(i)['Status'] for i in ids], ['approved'] * 2); self.assertEqual(len(told), 1, told)
            self.ended()
            self.assertEqual(len(ran), 2, 'once')

    def test_a_single_press_while_its_agent_works_is_queued_and_its_card_shows_what_came_of_it(self):
        # the phone's or the assistant's Approve on one held step (verdicts.decide, not the card's /steps): it was refused "press it again" - a
        # press that left nothing happening; raised inside the act before that, the card was settled as failed and the agent woken "IT FAILED"
        rv, told, ran = self.hold('git push origin deploy'), [], []
        def run(argv, **k): ran.append(argv[-1]); return SimpleNamespace(returncode=0, stdout=b'pushed', stderr=b'')
        busy = SimpleNamespace(sid='run1', alive=True, task_id=self.tid, busy=True)
        with mock.patch.dict('taskuary.terminal.SESSIONS', {'run1': busy}, clear=True), mock.patch.object(sg.subprocess, 'run', run), ran_by(run), \
             mock.patch.object(sg.os.path, 'isdir', lambda p: p == HELD), mock.patch.object(sg, 'git_bash', return_value='bash'), \
             mock.patch.object(general, 'to_agent', lambda st, t, said, *a, **k: told.append(said) or 'told'):
            out = verdicts.decide(self.s, rv, 'approve')
            self.assertTrue(out['ok'], out); self.assertEqual(out['queued'], verdicts.QUEUED); self.assertNotIn('press it again', json.dumps(out))
            r = self.s.get_review(rv['ReviewId']); self.assertEqual((r['Status'], card.state_of(r)), ('pending', 'pressed')); self.assertFalse(r.get('ActError'))
            self.assertEqual((ran, told), ([], []), 'nothing ran yet, nothing to tell')
            # ...and its card says that, never that it runs (the owner's live task, 2026-12-31: "Running..." for good, nothing running)
            v = card.view_of(self.s, rv['ReviewId']); self.assertEqual((v['words'], v.get('queued')), (verdicts.QUEUED, True))
            busy.busy = False
            self.ended()
        self.assertEqual(ran, ['git push origin deploy'])
        r = self.s.get_review(rv['ReviewId']); self.assertEqual(r['Status'], 'approved'); self.assertNotEqual(card.state_of(r), 'pressed')
        self.assertNotIn('queued', card.view_of(self.s, rv['ReviewId']))

    def test_a_press_queued_behind_a_turn_runs_when_that_turn_stops_at_its_next_card(self):
        """The owner's live task, 2026-12-31: his Approve on a merge waited for the agent's turn to end, and the turn stood at its next card, kept
        behind the merge's - "Running..." for good, nothing running. A turn that stands at a card is waited out: the press runs, once - whether
        that card is one its call raised (hold) or a line held for his press (wait: a `git push`, a `gh` of its shell)."""
        for road in ('hold', 'wait'):
            with self.subTest(road): self.setUp(); self.queued_then_stands(road)
    def queued_then_stands(self, road):
        import threading
        from taskuary import presswait
        rv, ran, let = self.hold('git push origin deploy'), [], threading.Event()
        def run(argv, **k):
            if str(argv[-1]).startswith('git push'): ran.append(argv[-1])
            return SimpleNamespace(returncode=0, stdout='pushed' if k.get('text') else b'pushed', stderr='' if k.get('text') else b'')
        ses = SimpleNamespace(alive=True, busy=True, sid='run1', task_id=self.tid)
        with mock.patch.dict('taskuary.terminal.SESSIONS', {'run1': ses}), mock.patch.object(sg.subprocess, 'run', run), ran_by(run), \
             mock.patch.object(sg.os.path, 'isdir', lambda p: p == HELD), mock.patch.object(sg, 'git_bash', return_value='bash'), \
             mock.patch.object(general, 'to_agent', lambda *a, **k: 'told'):
            self.assertEqual(verdicts.decide(self.s, rv, 'approve')['queued'], verdicts.QUEUED); self.assertEqual(ran, [])
            nxt = sg.check(self.s, self.tid, 'run1', 'git push origin master', 'Bash', HELD, waits=True)['wait'] if road == 'wait' else ''
            stand = (lambda: presswait.wait(nxt, 15, gone=let.is_set)) if nxt else lambda: presswait.hold([rv['ReviewId'] + 1], let.is_set, timeout=15, at=(self.s, self.tid))
            t = threading.Thread(target=stand, daemon=True); t.start()
            for _ in range(150):
                if self.s.get_review(rv['ReviewId'])['Status'] == 'approved': break
                threading.Event().wait(.1)
            let.set(); presswait.moved(self.s, self.tid); t.join(10)
        self.assertEqual(ran, ['git push origin deploy']); self.assertEqual(self.s.get_review(rv['ReviewId'])['Status'], 'approved')

    def test_a_press_queued_behind_a_turn_runs_once_when_its_pane_dies_with_no_turns_end_filed(self):
        # locked rule 4, no dead ends: a pane whose CLI dies mid-turn files no turn's end (turnend.file/cut), so the press queued behind it read
        # working on its card, a second press refused by its claim, until a restart. The session's own exit (Term._pump's end) runs it, once
        import os, sys, threading
        from taskuary import terminal
        gone = threading.Event()
        class Pty:
            def __init__(self, *a, **k): pass
            def read(self): gone.wait(20); return ''           # ...its CLI dies when the test says so: EOF
            def write(self, s): pass
            def resize(self, r, c): pass
            def alive(self): return not gone.is_set()
            def kill(self): gone.set()
        rv, ran = self.hold('git push origin deploy'), []
        def run(argv, **k):
            if 'push' not in ' '.join(map(str, argv)): return SimpleNamespace(returncode=0, stdout='' if k.get('text') else b'', stderr='' if k.get('text') else b'')
            ran.append(argv[-1]); return SimpleNamespace(returncode=0, stdout=b'pushed', stderr=b'')
        with mock.patch.object(terminal, '_WinPty', Pty), mock.patch.object(terminal, '_UnixPty', Pty), \
             mock.patch.object(sg.subprocess, 'run', run), ran_by(run), mock.patch.object(sg.os.path, 'isdir', lambda p: p == HELD), \
             mock.patch.object(sg, 'git_bash', return_value='bash'), mock.patch.object(general, 'to_agent', lambda *a, **k: 'told'), \
             mock.patch.object(terminal, 'release_task'), mock.patch('taskuary.wrapup.wrap'):
            pumped, pump = threading.Event(), terminal.Term._pump
            def whole(self_):
                try: pump(self_)
                finally: pumped.set()
            with mock.patch.object(terminal.Term, '_pump', whole):
                t = terminal.Term([sys.executable, '-c', "print('hello-from-pty')"], os.getcwd(), 'coding', self.tid, 'coding', store=self.s, cli='claude')
                t.sid, t.busy, t.on_purpose = 'run1', True, True
                with mock.patch.dict('taskuary.terminal.SESSIONS', {'run1': t}, clear=True):
                    self.assertEqual(verdicts.decide(self.s, rv, 'approve')['queued'], verdicts.QUEUED)
                    self.assertEqual(ran, [])
                    gone.set()                                 # ...the CLI dies: no turn's end is filed
                    self.assertTrue(pumped.wait(20), 'its reader ran to its end')
                    for q in [q for q in threading.enumerate() if q.name.startswith('queued-presses-')]: q.join(10)
        self.assertEqual(ran, ['git push origin deploy'], 'his press ran once, when the session ended')
        self.assertEqual(self.s.get_review(rv['ReviewId'])['Status'], 'approved')
        verdicts.after_turn(self.s, self.tid); self.assertEqual(len(ran), 1, 'once')

    def test_a_press_queued_behind_a_turn_runs_once_after_a_restart_and_a_forged_queue_row_runs_nothing(self):
        # locked rule 7: a restart between his press and its run keeps it - the queue lived in the process, so the card lit again and his
        # press was lost. Now the press's own sealed row replays it at start, once; a row an agent wrote itself (no seal) replays nothing
        import threading
        rv, forged, ran = self.hold('git push origin deploy'), self.hold('git push origin master'), []
        def run(argv, **k): ran.append(argv[-1]); return SimpleNamespace(returncode=0, stdout=b'pushed', stderr=b'')
        busy = SimpleNamespace(sid='run1', alive=True, task_id=self.tid, busy=True)
        with mock.patch.dict('taskuary.terminal.SESSIONS', {'run1': busy}, clear=True), mock.patch.object(sg.subprocess, 'run', run), ran_by(run), \
             mock.patch.object(sg.os.path, 'isdir', lambda p: p == HELD), mock.patch.object(sg, 'git_bash', return_value='bash'), \
             mock.patch.object(general, 'to_agent', lambda *a, **k: 'told'):
            self.assertEqual(verdicts.decide(self.s, rv, 'approve')['queued'], verdicts.QUEUED)
            self.s.audit('review', forged['ReviewId'], 'act_queued', 'owner', detail={'task': self.tid, 'said': '["approve", null, null]', 'sig': 'x'})
        verdicts._QUEUED.clear(); verdicts._RUNNING.clear()                         # ...the restart: nothing of the process survives
        with mock.patch.dict('taskuary.terminal.SESSIONS', {}, clear=True), mock.patch.object(sg.subprocess, 'run', run), ran_by(run), \
             mock.patch.object(sg.os.path, 'isdir', lambda p: p == HELD), mock.patch.object(sg, 'git_bash', return_value='bash'), \
             mock.patch.object(general, 'to_agent', lambda *a, **k: 'told'):
            for _ in range(2):
                verdicts.resume_queued(self.s)
                for t in [t for t in threading.enumerate() if t.name.startswith('queued-presses-')]: t.join(10)
        self.assertEqual(ran, ['git push origin deploy'], 'his press ran once; the forged row ran nothing')
        self.assertEqual((self.s.get_review(rv['ReviewId'])['Status'], self.s.get_review(forged['ReviewId'])['Status']), ('approved', 'pending'))

    def test_a_read_let_in_while_its_agent_works_is_granted_at_once(self):
        # a read outside the task's folders runs nothing in the agent's folder: its yes never waits on the turn
        sg.check(self.s, self.tid, 'run1', '', 'Bash', HELD, reads=[{'tool': 'read', 'what': 'read files outside this task', 'why': 'outside its folders', 'folder': '/srv/shared'}])
        rv = self.s._rows("SELECT * FROM review WHERE TaskId=? AND Status='pending'", (self.tid,))[-1]
        busy = SimpleNamespace(sid='run1', alive=True, task_id=self.tid, busy=True)
        with mock.patch.dict('taskuary.terminal.SESSIONS', {'run1': busy}, clear=True), mock.patch.object(sg, '_tell', lambda *a, **k: None):
            out = verdicts.decide(self.s, rv, 'approve')
        self.assertTrue(out['ok'], out); self.assertEqual(self.s.get_review(rv['ReviewId'])['Status'], 'approved')

    def test_one_dismiss_dismisses_them_all_and_the_agent_hears_it_once_with_its_next_turn(self):
        # his no never wakes the agent (the owner, 2026-11-26): it is the task's event, said once, in the turn his next line starts
        from taskuary import events
        ids, out, ran, told, _ = self.run_all([0, 0, 0], 'reject')
        self.assertEqual(ran, []); self.assertEqual([self.s.get_review(i)['Status'] for i in ids], ['rejected'] * 3)
        self.assertEqual(told, []); self.assertEqual(events.take(self.s, self.tid)[0].count('The owner dismissed 3 held steps'), 1)

    def test_a_second_press_on_an_answered_card_runs_nothing_and_tells_nobody(self):
        # a double click, or the card pressed again from a page or phone that had not read the first press: the steps were already approved
        # (or dismissed), so nothing failed - the agent was woken with "step 1 failed: this one was already approved" and the card read it
        for verb in ('approve', 'reject'):
            with self.subTest(verb=verb):
                self.setUp(); ids, *_ = self.run_all([0, 0, 0], verb)
                told = []
                with mock.patch.object(sg, '_tell', lambda st, tid, t, **k: told.append(t)):
                    again = sg.approve_steps(self.s, ids, verdicts.decide, 'owner', verb)
                self.assertEqual(told, [], 'the agent heard the press once, at the first')
                self.assertFalse(again['ok']); self.assertIsNone(again['failed'], 'nothing failed'); self.assertTrue(again.get('already'))
                self.assertEqual({self.s.get_review(i)['Status'] for i in ids}, {'approved' if verb == 'approve' else 'rejected'})

    def test_a_step_answered_on_its_own_stops_the_card_without_a_failure_and_the_agent_hears_what_ran(self):
        ids = [self.hold(c)['ReviewId'] for c in ('git push origin deploy', 'git push origin master')]
        verdicts.decide(self.s, self.s.get_review(ids[1]), 'reject')           # step 2 dismissed from an older card
        told = []
        def run(argv, **k): return SimpleNamespace(returncode=0, stdout=b'ok', stderr=b'')
        with ran_by(run), mock.patch.object(sg.os.path, 'isdir', lambda p: p == HELD), \
             mock.patch.object(sg, 'git_bash', return_value='bash'), mock.patch.object(sg, '_tell', lambda st, tid, t, **k: told.append(t)):
            out = sg.approve_steps(self.s, ids, verdicts.decide)
        self.assertIsNone(out['failed']); self.assertEqual([d['review'] for d in out['done']], [ids[0]])
        self.assertEqual(self.s.get_review(ids[1])['Status'], 'rejected', 'its own answer stands')
        [t] = told; self.assertIn('git push origin deploy', t); self.assertNotIn('failed', t)

    def test_only_held_shell_steps_go_together(self):
        rid = Factory(self.s).review(self.tid, kind='action', reason='x', draft=json.dumps({'action': 'comment_issue', 'body': 'hi'}))
        with self.assertRaises(ValueError): sg.approve_steps(self.s, [rid if isinstance(rid, int) else rid['ReviewId']], verdicts.decide)

    def test_a_restart_keeps_every_held_step_of_the_turn(self):
        # the store's startup heal kept only the newest pending review of a kind per task: a turn's first push vanished on restart
        import os, tempfile
        from taskuary.store import SQLiteStore
        path = os.path.join(tempfile.mkdtemp(), 'held.db'); s = SQLiteStore(path); tid = Factory(s).task('Ship it')
        for c in ('git push origin deploy', 'git push origin master'): sg.check(s, tid, 'run1', c, 'Bash', HELD)
        self.assertEqual(len(SQLiteStore(path)._rows("SELECT 1 FROM review WHERE TaskId=? AND Status='pending'", (tid,))), 2)

    def test_the_hold_tells_the_agent_the_button_is_the_ask(self):
        said = sg.check(self.s, self.tid, 'run1', 'git push origin deploy', 'Bash', HELD)['hookSpecificOutput']['permissionDecisionReason']
        from taskuary.selfclose import CARD_TAIL
        self.assertIn(CARD_TAIL, said)                    # ...and the one tail every hold ends on: the card says it waits, so the agent never does


if __name__ == '__main__': unittest.main()


def test_a_held_steps_card_is_pressed_through_the_one_decide_door():
    """ONE PRESS ROAD (walk 8, 2026-11-20): the held steps' card had a road of its own (/api/reviews/steps). It is the decide door with the
    card's other steps (`steps`): the step pressed first, the rest in order - and the old road is gone."""
    from fastapi.testclient import TestClient
    from taskuary import server
    c = TestClient(server.app)
    tid = Factory(server.store).task('Ship the portal fix')
    ids = [server.store.add_review({'TaskId': tid, 'Kind': 'action', 'Status': 'pending', 'DraftText': json.dumps({'action': 'shell_act', 'command': f'git push {n}'})})
           for n in ('deploy', 'master')]
    with mock.patch.object(sg, 'approve_steps', return_value={'ok': True, 'done': [], 'failed': None, 'left': []}) as run:
        r = c.post(f'/api/reviews/{ids[0]}/decide', json={'verb': 'approve', 'steps': ids})
    assert r.status_code == 200 and run.call_args[0][1] == ids and run.call_args[0][2] is verdicts.decide, r.text
    assert c.post('/api/reviews/steps', json={'ids': ids, 'verb': 'approve'}).status_code in (404, 405, 422)


# ── A COMMAND ITS SANDBOX REFUSED, PRESSED TO RUN OUTSIDE IT, AND KEPT UP WHEN IT LISTENS (another owner's Codex, 2026-12-03: the web app's
# server started inside the sandbox, nothing could connect, and the agent told him to run `node server.js` in his own PowerShell) ───────
import socket, sys, urllib.request
import pytest
from taskuary import concierge, gate, serve

# ...a plain TCPServer: HTTPServer's bind asks DNS for its own name first, which on a macOS runner held the port shut for half a minute
SERVER = '''import http.server, socketserver, sys
port = int(sys.argv[1]) if len(sys.argv) > 1 else {port}
s = socketserver.TCPServer(("127.0.0.1", port), http.server.SimpleHTTPRequestHandler)
print(f"Serving the planner at http://localhost:{{port}}/", flush=True)
s.serve_forever()
'''


def _free_port() -> int:
    with socket.socket() as x: x.bind(('127.0.0.1', 0)); return x.getsockname()[1]


def _answers(port) -> bool:
    try:
        with socket.create_connection(('127.0.0.1', port), timeout=0.5): return True
    except OSError: return False


def _sandboxed_server(tmp_path, allow_test_port):
    "A task whose agent's server the sandbox refused, asked again outside it as Codex asks: (store, task, card, port)."
    port = allow_test_port(_free_port())
    script = tmp_path / 'server.py'; script.write_text(SERVER.format(port=port)); (tmp_path / 'index.html').write_text('<h1>Planner</h1>')
    s = MemoryStore(); tid = Factory(s).task('Build Alex a small planner web app')
    argv = [sys.executable, '-I', str(script)]
    gate.sandboxed(tid, ' '.join(argv))                      # ...what agents.run_acp does when the sandbox's own refusal comes back
    tc = {'toolCallId': 'c2', 'kind': 'execute', 'rawInput': {'command': argv, 'cwd': str(tmp_path)}}
    with mock.patch.object(sg, 'trusted', return_value=''):
        got = gate.tool_call(tc, {'store': s, 'task_id': tid, 'cwd': str(tmp_path), 'sid': 'run1', 'cli': 'codex', 'waits': True})
    assert got[0] == gate.HELD, got
    [rv] = s._rows("SELECT * FROM review WHERE TaskId=? AND Kind='action' AND Status='pending'", (tid,))
    return s, tid, rv, port


@pytest.mark.timeout(60)
def test_a_server_pressed_out_of_the_sandbox_is_kept_running_and_its_card_links_what_answers(tmp_path, allow_test_port):
    s, tid, rv, port = _sandboxed_server(tmp_path, allow_test_port)
    p = json.loads(rv['DraftText'])
    assert p['action'] == 'shell_act' and 'outside the sandbox' in p['what'] and not p.get('wait'), p
    told = []
    try:
        # ...its link on its card at the press, or - a server slower to come up than serve.GRACE (a busy CI runner) - once it listens
        result = lambda: json.loads((r_ := s.get_review(rv['ReviewId']))['FinalText'] or r_['DraftText']).get('result') or {}
        with mock.patch.object(sg, '_tell', lambda st, t, text, **k: told.append(text)):
            out = verdicts.decide(s, s.get_review(rv['ReviewId']), 'approve')
            assert out['ok'], out
            try:
                _until(lambda: result().get('url') and told)
            except AssertionError as exc:
                res = result()
                meta = serve._meta(res['run']) if res.get('run') else {}
                raise AssertionError(f'server receipt timed out: listening={_answers(port)}, '
                                     f'run={bool(meta)}, verified={bool(meta.get("url"))}, '
                                     f'card_link={bool(res.get("url"))}, notifications={len(told)}') from exc
        res = result()
        assert res['url'] == f'http://localhost:{port}/' and res['run'], res
        with urllib.request.urlopen(res['url'], timeout=5) as r: assert r.status == 200 and b'Planner' in r.read()
        st = serve.state(res['run'])
        assert st['running'] and 'Serving the planner' in st['tail'] and st['url'] == res['url']
        [t] = told; assert res['url'] in t and 'keeps running' in t, 'the agent hears it is up, and where'
        # ...A SECOND PRESS DOES NOTHING: no second server, nothing told
        again = verdicts.decide(s, s.get_review(rv['ReviewId']), 'approve')
        assert not again['ok'] and len(serve.of_task(tid)) == 1 and len(told) == 1, again
        # ...STOP on its card ends it, and all it started
        assert serve.stop(res['run']) and not serve.state(res['run'])['running']
        assert not _answers(port) and not serve.stop(res['run']), 'stopped once; a second Stop has nothing to stop'
    finally: serve.stop_task(tid)


@pytest.mark.timeout(60)
def test_closing_the_task_ends_the_server_its_press_kept(tmp_path, allow_test_port):
    s, tid, rv, port = _sandboxed_server(tmp_path, allow_test_port)
    try:
        with mock.patch.object(sg, '_tell', lambda *a, **k: None):
            assert verdicts.decide(s, s.get_review(rv['ReviewId']), 'approve')['ok']
            _until(lambda: _answers(port))                                   # ...up at the press, or soon after it on a slow runner
        assert serve.of_task(tid)
        concierge.close_task(s, tid)
        _until(lambda: not serve.of_task(tid))                               # ...behind the press: the row closes first (concierge._stop_behind)
        assert not serve.of_task(tid) and not _answers(port), 'nothing of a closed task runs on'
    finally: serve.stop_task(tid)


def test_a_command_that_ends_answers_as_it_always_did_and_keeps_nothing(tmp_path):
    script = tmp_path / 'build.py'; script.write_text('print("built 3 pages")\n')
    rc, said, kept = serve.run([sys.executable, '-I', str(script)], str(tmp_path), 7)
    assert (rc, said.strip(), kept) == (0, 'built 3 pages', None) and not serve.of_task(7)


def test_the_same_command_the_sandbox_did_not_refuse_runs_with_no_card(tmp_path):
    s = MemoryStore(); tid = Factory(s).task('Build Alex a small planner web app')
    gate.sandboxed(tid, 'node server.js')
    tc = {'toolCallId': 'c3', 'kind': 'execute', 'rawInput': {'command': ['node', 'build.js'], 'cwd': str(tmp_path)}}
    with mock.patch.object(sg, 'trusted', return_value=''):
        assert gate.tool_call(tc, {'store': s, 'task_id': tid, 'cwd': str(tmp_path), 'sid': 'run1', 'cli': 'codex'}) == (gate.ALLOWED, '')


# ── A LONG COMMAND HIS PRESS RUNS AS HIM RUNS TO ITS END (his walled agent's backup-and-upload script, 2026-12-08: run inside the press's own
# request, killed at a fixed 300 s, its card "It failed: Command [...] timed out" - his job cut off halfway). It starts detached, the press
# answers at once, nothing times it out, its end settles the card and tells the agent once - after a restart too ───────────────────────────
import os, time
from taskuary import outputs
LONG = '''import pathlib, sys, time
print("backup: part 1 of 3 written", flush=True)
flag = pathlib.Path(__file__).with_name("go")
while not flag.exists(): time.sleep(0.05)
print("upload: done", flush=True)
sys.exit(int(flag.read_text() or 0))
'''


def _long_card(tmp_path):
    "A task whose agent's long job the sandbox refused, asked again outside it: (store, task, card, the file that lets it end)."
    tmp_path.mkdir(parents=True, exist_ok=True)
    script, flag = tmp_path / 'full_once.py', tmp_path / 'go'
    script.write_text(LONG)
    s = MemoryStore(); tid = Factory(s).task('Run the full backup once')
    argv = [sys.executable, '-I', str(script)]
    gate.sandboxed(tid, ' '.join(argv))
    tc = {'toolCallId': 'c9', 'kind': 'execute', 'rawInput': {'command': argv, 'cwd': str(tmp_path)}}
    with mock.patch.object(sg, 'trusted', return_value=''):
        assert gate.tool_call(tc, {'store': s, 'task_id': tid, 'cwd': str(tmp_path), 'sid': 'run1', 'cli': 'codex'})[0] == gate.HELD
    [rv] = s._rows("SELECT * FROM review WHERE TaskId=? AND Kind='action' AND Status='pending'", (tid,))
    return s, tid, rv, flag


def _until(f, secs=30):
    end = time.monotonic() + secs
    while not f():
        assert time.monotonic() < end, 'it never came'
        time.sleep(0.05)


def _over(rid, flag):
    "Let it end and wait until its end was handed on - nothing of one test's run is told inside the next."
    flag.exists() or flag.write_text('0')
    # done claims delivery. Only told means the receipt was persisted and
    # resume() can no longer reclaim this run after a simulated restart.
    _until(lambda: serve._meta(rid).get('told'))


def _press(s, rv):
    out = verdicts.decide(s, s.get_review(rv['ReviewId']), 'approve')
    r_ = s.get_review(rv['ReviewId'])
    return out, json.loads(r_['FinalText'] or r_['DraftText'])['result']


@pytest.mark.timeout(60)
def test_a_long_command_his_press_runs_answers_at_once_and_its_card_reads_running(tmp_path):
    s, tid, rv, flag = _long_card(tmp_path)
    told = []
    try:
        with mock.patch.object(sg, '_tell', lambda st, t, text, **k: told.append(text)):
            out, res = _press(s, rv)
            assert out['ok'] and not flag.exists(), out      # answered while its command still runs: nothing lets it end yet
            st = serve.state(res['run'])
            assert st['running'] and st['since'] and 'part 1 of 3' in st['tail'] and '.log' not in json.dumps(res), (res, st)
            assert os.path.dirname(st['log']) == str(outputs.folder(tid)), 'its output streams to a log in the task\'s files'
            assert not told, 'nothing is told while it runs'
            _over(res['run'], flag)
    finally: flag.exists() or flag.write_text('0')


@pytest.mark.timeout(60)
def test_its_end_settles_the_card_and_tells_the_agent_once(tmp_path):
    for code in (0, 3):
        s, tid, rv, flag = _long_card(tmp_path / str(code))
        told, woke = [], []
        with mock.patch.object(sg, '_tell', lambda st, t, text, **k: told.append((text, k.get('wake')))), \
             mock.patch.object(verdicts, 'told', lambda st, r, *a, **k: woke.append(r['ReviewId'])):
            out, res = _press(s, rv)
            flag.write_text(str(code))
            _until(lambda: told or woke); _over(res['run'], flag)
            time.sleep(1.5)                     # ...and nothing more comes
        st = serve.state(res['run'])
        assert not st['running'] and st['exit'] == code and 'upload: done' in st['tail'], st
        if code == 0:
            [(t, wake)] = told; assert wake and 'upload: done' in t and not woke, told
        else:
            assert woke == [rv['ReviewId']] and not told, (told, woke)
            r_ = s.get_review(rv['ReviewId']); assert r_['Status'] == 'superseded' and 'code 3' in r_['ActError'] and card.failed(r_), r_
        assert not serve.ended(s, res['run']), 'its end is handed on once'


@pytest.mark.timeout(60)
def test_a_restart_mid_run_finds_it_again_and_its_end_is_told_once(tmp_path):
    s, tid, rv, flag = _long_card(tmp_path)
    told = []
    try:
        with mock.patch.object(sg, '_tell', lambda st, t, text, **k: told.append(text)):
            with mock.patch.object(serve, '_follow', lambda *a: None):          # ...the app goes down before it follows it
                _, res = _press(s, rv)
            serve.RUNS.clear(); serve._WATCHED.clear()                         # ...and all it held in memory is gone
            assert serve.state(res['run'])['running'] and serve.of_task(tid), 'found again by its record: running still'
            assert serve.resume(s) >= 1 and res['run'] in serve._WATCHED
            flag.write_text('0')
            _until(lambda: told); _over(res['run'], flag)
            assert serve.resume(s) == 0, 'an ended run is never followed again'
            time.sleep(1.2)
        [t] = told; assert 'upload: done' in t and serve.state(res['run'])['exit'] == 0
    finally: flag.exists() or flag.write_text('0')


@pytest.mark.timeout(60)
def test_no_clock_ends_it_and_stop_on_its_card_is_the_only_early_end(tmp_path):
    s, tid, rv, flag = _long_card(tmp_path)
    real, told = time.monotonic, []
    try:
        with mock.patch.object(sg, '_tell', lambda st, t, text, **k: told.append((text, k.get('wake')))):
            n = [0]
            def leap(): n[0] += 1; return real() + (10 * 3600 if n[0] > 1 else 0)
            with mock.patch.object(serve, 'time', SimpleNamespace(monotonic=leap, sleep=time.sleep)):
                out, res = _press(s, rv)                                    # ...the press's clock reads hours gone
            assert out['ok'] and serve.state(res['run'])['running'], 'never ended for running long'
            assert serve.stop(res['run'])
            _until(lambda: told); _over(res['run'], flag)
            time.sleep(1.2)
        [(t, wake)] = told; assert 'Stop' in t and not wake, 'his Stop is told, and wakes nobody'
        st = serve.state(res['run']); assert st['stopped'] and not st['running']
    finally: flag.exists() or flag.write_text('0'); serve.stop_task(tid)


@pytest.mark.timeout(90)
def test_steps_approved_together_go_on_after_a_long_one_with_no_second_press(tmp_path):
    # his one press approved every step: a long one that ends well runs the rest in order; one that fails stops them, and says what never ran
    for code in (0, 3):
        s, tid, rv, flag = _long_card(tmp_path / f'c{code}')
        mark = tmp_path / f'c{code}' / 'two.txt'
        two = tmp_path / f'c{code}' / 'two.py'; two.write_text(f'import pathlib; pathlib.Path({str(mark)!r}).write_text("ran"); print("step two ran")\n')
        argv = [sys.executable, '-I', str(two)]
        sg.check(s, tid, 'run1', ' '.join(argv), 'Bash', str(two.parent), hold=True)       # ...its second step, held in the same turn
        r2 = s._rows("SELECT * FROM review WHERE TaskId=? AND Kind='action' ORDER BY ReviewId", (tid,))[-1]
        s._exec('UPDATE review SET DraftText=? WHERE ReviewId=?', (json.dumps({**json.loads(r2['DraftText']), 'argv': argv, 'system_offer': None}), r2['ReviewId']))   # ...a card of argv offers no system (systemaccess.plan)
        rids = [r['ReviewId'] for r in s._rows("SELECT * FROM review WHERE TaskId=? AND Kind='action' ORDER BY ReviewId", (tid,))]
        assert len(rids) == 2 and rids[0] == rv['ReviewId'], [(r, s.get_review(r)['Status']) for r in rids]
        told = []
        with mock.patch.object(sg, '_tell', lambda st, t, text, **k: told.append((text, k.get('wake')))), \
             mock.patch.object(verdicts, 'told', lambda *a, **k: told.append(('verdicts.told', True))):
            out = sg.approve_steps(s, rids, verdicts.decide, 'owner')
            assert out['ok'] and s.get_review(rids[1])['Status'] == 'pending' and not told, (out, told)
            flag.write_text(str(code))
            _until(lambda: told)
            _until(lambda: s.get_review(rids[1])['Status'] != 'pending')
            time.sleep(1.5)
        [(t, wake)] = told; assert wake, told
        if code == 0:
            assert s.get_review(rids[1])['Status'] == 'approved' and mark.read_text() == 'ran', 'the next step ran on, with no second press'
            assert 'upload: done' in t and 'step two ran' in t, t
        else:
            assert not mark.exists() and s.get_review(rids[1])['DecideNote'] == sg.NOT_RUN, 'a failed step stops the rest'
            assert card.failed(s.get_review(rids[0])) and 'NOT run after it' in t and 'two.py' in t, t


# ── A LONG RUN IS NEVER A TASK OF ITS OWN: IT IS A CARD OF ITS OWN UNDER THE CARD HE PRESSED (his live task, 2026-12-08: pressed at 23:03, his
# job ran an hour, its card read "approved" and the task's pill "waiting for your input"; the owner, 2026-12-09: "dont' create new tasks for bulk
# process", "a new card not on the approval card of course showing what's happening"). One record says what the run is: the pressed card stays
# as he pressed it, its view carries the run for the run's card - running with how far, then how it ended - and the task's pill reads it too ──
LONG_COUNTED = """import pathlib, sys, time
for n in (1, 2, 3): print(f"FULL: batch {n}/5", flush=True)
flag = pathlib.Path(__file__).with_name("go")
while not flag.exists(): time.sleep(0.05)
print("upload: done", flush=True)
sys.exit(int(flag.read_text() or 0))
"""


@pytest.mark.timeout(90)
def test_a_long_run_makes_no_task_and_its_pressed_card_shows_progress_then_the_exit(tmp_path):
    from taskuary import taskstate
    for code in (0, 2):
        s, tid, rv, flag = _long_card(tmp_path / str(code))
        (tmp_path / str(code) / 'full_once.py').write_text(LONG_COUNTED)
        told, tasks = [], [t['TaskId'] for t in s.list_tasks()]
        try:
            with mock.patch.object(sg, '_tell', lambda st, t, text, **k: told.append(text)), mock.patch.object(verdicts, 'told', lambda *a, **k: told.append('failed')):
                _, res = _press(s, rv)
                assert 'task' not in res and 'TQ-' not in json.dumps(res), res
                _until(lambda: (serve.state(res['run'])['progress'] or {}).get('done') == 3)
                assert [t['TaskId'] for t in s.list_tasks()] == tasks, 'no task is made for a run'
                assert 'task' not in serve._meta(res['run']) and 'task' not in serve.state(res['run']), 'its record links no task'
                r_ = s.get_review(rv['ReviewId'])
                v = card.view(s, r_, set())
                # Owner ruling, TQ-1633, December 18: progress belongs inside the approval.
                assert v['execution'] == 'running' and 'Running' in v['words'] and not card.final(s, [r_]), v
                assert v['run']['phase'] == 'running' and v['run']['progress']['text'] == 'batch 3/5' and v['run']['said'].startswith('Running · batch 3/5 · '), v
                assert v['run']['command'] and 'TQ-' not in v['run']['said'], v['run']
                st = taskstate.status(s, s.get_task(tid))
                assert (st['key'], st['word'], st['working']) == ('working', taskstate.RUNNING, True) and st['hint'].startswith('Running · batch 3/5 · '), st
                assert str(tmp_path) not in st['hint'] and 'python' not in st['hint'].lower(), st
                assert not told, 'nothing is told while it runs'
                words = v['words']
                flag.write_text(str(code)); _over(res['run'], flag); _until(lambda: told)
                r_ = s.get_review(rv['ReviewId'])
                v = card.view(s, r_, set())
                assert (v['words'] != words and v['mark'] == 'approved') if code == 0 else card.failed(r_), v
                assert (v['run']['phase'], v['run']['exit']) == (('finished', 0) if code == 0 else ('failed', 2)), v['run']
                assert v['run']['said'].startswith('Finished · exit 0 · ' if code == 0 else 'Failed · exit 2 · ') and 'upload: done' in v['run']['tail'], v['run']
                assert taskstate.status(s, s.get_task(tid))['word'] != taskstate.RUNNING, 'the task no longer reads running'
                assert len(told) == 1 and 'TQ-' not in told[0], ('its end told once, to the task that raised it', told)
                assert [t['TaskId'] for t in s.list_tasks()] == tasks
        finally: flag.exists() or flag.write_text('0')


def test_how_far_a_run_is_is_read_off_its_outputs_counter_or_percent():
    assert serve.progress('NIGHTLY: batch 3/5') == {'done': 3, 'of': 5, 'pct': 60, 'text': 'batch 3/5'}
    assert serve.progress('rows 2 of 8\ncopied 42% so far')['text'] == '42%', 'the newest line counts'
    assert serve.progress('report for 31/12') is None and serve.progress('nothing countable') is None
    assert serve.progress('report for 12/24/2026') is None
    assert serve.progress('batch 3/5\nreport for 12/12/2026')['pct'] == 60
    for label in ('batch 999/1000', '99.9%'):
        reading = serve.progress(label)
        assert reading['pct'] == 99 and reading['text'] == label
    assert serve.progress('batch 1000/1000')['pct'] == serve.progress('100%')['pct'] == 100
    assert [serve.took(x) for x in (None, 7, 61, 720, 3600, 7500)] == ['', '7 s', '1 min', '12 min', '1 h', '2 h 5 min']
    assert serve.said({'phase': 'running', 'secs': 720, 'task': 12, 'progress': {'text': 'batch 3/5'}}) == 'Running · batch 3/5 · 12 min'
    assert serve.said({'phase': 'finished', 'exit': 0, 'secs': 2820}) == 'Finished · exit 0 · 47 min'
    assert serve.said({'phase': 'failed', 'exit': 1, 'secs': 30}) == 'Failed · exit 1 · 30 s'


@pytest.mark.timeout(60)
def test_a_restart_follows_a_kept_run_only_while_its_task_is_open(tmp_path):
    """He quit between Done and the stop behind it: at the next start a closed task's run is ended, as its close would have - its card settled as
    stopped and the steps behind it retired (test_shell_gate.test_stop_retires_the_rest_of_the_approved_steps_without_waking) - and nothing of
    it wakes or is told to the closed task."""
    s, tid, rv, flag = _long_card(tmp_path)
    told = []
    try:
        with mock.patch.object(sg, '_tell', lambda st, t, text, **k: told.append(text)), mock.patch.object(serve, '_follow', lambda *a: None):
            _, res = _press(s, rv)
            serve.RUNS.clear(); serve._WATCHED.clear()                         # ...the app went down, and all it held in memory is gone
            s.update_task(tid, {'Status': 'done'}, 'owner')
            assert serve.state(res['run'])['running'], 'running still, by its record'
            serve.resume(s)
            _until(lambda: not serve.state(res['run'])['running'])
        assert not serve.of_task(tid) and not told, 'it was ended, and nothing of it is told to a closed task'
    finally: flag.exists() or flag.write_text('0')
