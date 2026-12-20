"""LOCKED RULE 3, two agents on one task (the owner, 2026-12-17: "yes on these"): the other agent's answer is one more input that wakes an agent,
the way his line or new mail does - until one of them records it has nothing more; a card one of them raised holds both."""
import contextlib, json, unittest
from unittest import mock

from taskuary import events, general, ingest
from taskuary.store import MemoryStore


class AnotherAgentsAnswerWakesTests(unittest.TestCase):
    def setUp(self):
        from fastapi.testclient import TestClient
        from taskuary import config, server
        self.s = MemoryStore()
        for p in (mock.patch.object(server, 'store', self.s), mock.patch.object(general, 'start_session'),
                  mock.patch('taskuary.concierge.brain', return_value=None), mock.patch.object(ingest, 'judge', side_effect=RuntimeError('no triage here'))):
            p.start(); self.addCleanup(p.stop)
        self.c, self.up = TestClient(server.app), config.home() / 'attachments' / 'new-box' / 'october-spend.csv'
        self.up.parent.mkdir(parents=True, exist_ok=True); self.up.write_text('vendor,amount' + chr(10) + 'Payworth,1200' + chr(10), encoding='utf-8')

    def start(self, text, ai=True, **kw):
        with mock.patch('taskuary.capabilities.has_ai', return_value=ai):
            return self.c.post('/api/start', json={'text': text, **kw})

    @contextlib.contextmanager
    def shared(self, native=True, hook=None, ticks=4):
        """Two agents on one task, each brain a stand-in that answers 'reply N': `calls` (model, what it was told), `resumes` (model, the id
        it resumed). `hook`: called with the world inside each answer, before it is given. `ticks`: the answer whose agent records that it agrees (`agree`)."""
        from types import SimpleNamespace
        from taskuary import agents, browserview, llm, brainroute, continuity
        w = SimpleNamespace(calls=[], resumes=[], off={}, options=[
            {'pick': 'cli:claude', 'type': 'cli', 'model': 'left', 'models': ['left'], 'label': 'Claude Code'},
            {'pick': 'cli:codex', 'type': 'cli', 'model': 'right', 'models': ['right'], 'label': 'Codex'}])
        def opened(store, tid, connector_id=None, model=None, actor='owner', pick=None):
            w.session = general.GeneralSession(store, tid, connector_id, model, pick)
            return w.session
        general.start_session.side_effect = opened
        def model(store, pick, chosen, *args, **kwargs):
            w.resumes.append((chosen, args[2] if len(args) > 2 else kwargs.get('resume')))
            def answer(system, user, **kw):
                w.calls.append((chosen, str(user)))
                if len(w.calls) == ticks: events.rested(store, w.session.task_id, f'{w.session.provider} / {w.session.model}')
                if hook: hook(w)
                return f'reply {len(w.calls)}'
            if native: answer.session_id = chosen + '-session'
            return answer
        def route(store, job, task=None, want_pick='cli:claude', want_model='left', gear='main', **kw):
            return brainroute.Route(job, 'standard', want_pick, want_model, gear, [], 'fixed', '')
        class Now:
            def __init__(self, target, **kw): self.target = target
            def start(self): self.target()
        with mock.patch.object(agents, 'heal_brains'), mock.patch.object(agents, 'record_cli_test'), \
             mock.patch.object(continuity, 'can_resume', return_value=True), \
             mock.patch.object(general, 'provider_options', side_effect=lambda *a, **k: w.options), \
             mock.patch.object(general, 'brain_options', side_effect=lambda *a, **k: w.options), \
             mock.patch.object(browserview, 'installed', return_value=False), mock.patch.object(browserview, 'can_set_up', return_value=False), \
             mock.patch.object(llm, '_build_llm', side_effect=model), mock.patch.object(brainroute, 'choose', side_effect=route), \
             mock.patch.object(brainroute, 'off', side_effect=lambda store, pick, *a, **k: w.off.get(pick, '')), \
             mock.patch('taskuary.concierge.threading', mock.Mock(Thread=Now)):
            r = self.start('Build a timer', pick='cli:claude', model='left', partner=dict(pick='cli:codex', model='right'))
            self.assertEqual(r.status_code, 200, r.text)
            w.tid = r.json()['taskId']
            yield w

    def test_one_agents_card_holds_both_agents_then_its_answer_reaches_the_other(self):
        """Two agents and one card: while the first agent's call waits at its card the other is not woken and nothing is written under the card;
        his press is that call's answer; then the other agent hears the first one's answer."""
        import json, threading, time
        from taskuary import guard, outbound, presswait, server, terminal as term
        out, got, let_go = {}, {}, threading.Event()
        def raises(w):
            if len(w.calls) != 1: return
            cfg, tid = server.cfg['server'], w.session.task_id
            term.SESSIONS[w.session.sid] = w.session; self.addCleanup(term.SESSIONS.pop, w.session.sid, None)
            r = self.c.post(f'/api/mcp?task={tid}', headers={'X-Taskuary-Token': cfg['agent_token'], guard.TASK_HDR: guard.task_proof(cfg, tid)},
                            json={'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call', 'params': {'name': 'propose', 'arguments': {
                                'kind': 'email', 'to': ['erin@northwind.example'], 'subject': 'Timer', 'text': 'The timer is built.'}}})
            out['said'] = r.json()['result']['content'][0]['text']
        def world():
            sent = lambda *a, **k: {'channel': 'email', 'to': k.get('to') or ['erin@northwind.example'], 'cc': []}
            with mock.patch.object(outbound, 'send_out', sent), mock.patch.object(outbound, 'send_block', lambda *a, **k: ''), \
                 mock.patch.object(general, 'waits', lambda st, sess: False), self.shared(hook=raises, ticks=2) as w:
                got['w'] = w; let_go.wait(20)
        waiting = lambda: self.s._one("SELECT ReviewId, TaskId, DraftText FROM review WHERE Status='pending' ORDER BY ReviewId DESC LIMIT 1")
        th = threading.Thread(target=world, daemon=True); th.start()
        end = time.time() + 15
        while time.time() < end and not ((r := waiting()) and presswait.holding(r['ReviewId'])): time.sleep(.02)
        self.assertTrue(r and presswait.holding(r['ReviewId']), f'no call waits at a card: {out}')
        rows = lambda: [x['Kind'] for x in self.s._rows('SELECT Kind FROM chatlog WHERE TaskId=? ORDER BY Id', (r['TaskId'],))]
        before = rows()
        time.sleep(.3)
        self.assertEqual(before[-1], 'card'); self.assertEqual(rows(), before)            # ...nothing under the card that waits
        self.assertNotIn('said', out)                                                       # ...its call still held
        pressed = self.c.post(f"/api/reviews/{r['ReviewId']}/decide", headers={'X-Taskuary-Token': 'pytest-owner-token'}, json={'verb': 'approve', 'final_text': r['DraftText']})
        self.assertLess(pressed.status_code, 300, pressed.text)
        end = time.time() + 15
        while time.time() < end and 'w' not in got: time.sleep(.02)
        let_go.set(); th.join(10)
        w = got['w']
        self.assertIn('Sent', out['said'])                                                  # ...his press was that call's answer
        self.assertEqual([m for m, _ in w.calls], ['left', 'right'])                        # ...and only then the other agent, told the first one's answer
        self.assertIn('Claude Code / left: reply 1', w.calls[1][1])


    def test_his_follow_up_wakes_both_agents_until_one_records_it_agrees(self):
        """One agreed, then his follow-up: the two answer each other again, and what ends it is the fact one of them records with its `agree`
        tool (the owner, 2026-12-18: "they stop when the agent says i agree") - the other is not woken by that turn's answer, and is told of it.
        His line at rest goes to the agent he started the task with, never to whichever spoke last (the owner, 2026-12-20: "If it's end of
        turn it goes to the original first ai"); a line typed mid-turn goes into that turn (steer)."""
        from taskuary import guard, server, terminal as term
        out = {}
        def rests(w):
            if len(w.calls) not in (5, 7): return
            cfg = server.cfg['server']
            r = self.c.post(f'/api/mcp?task={w.tid}', headers={'X-Taskuary-Token': cfg['agent_token'], guard.TASK_HDR: guard.task_proof(cfg, w.tid)},
                            json={'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call', 'params': {'name': 'agree', 'arguments': {}}})
            out['said'] = r.json()['result']['content'][0]['text']
        with self.shared(ticks=2, hook=rests) as w, mock.patch.dict(term.SESSIONS, {w.session.sid: w.session}):
            self.assertEqual([m for m, _ in w.calls], ['left', 'right'])
            w.session.send_prompt('Now make it count down')
            self.assertEqual([m for m, _ in w.calls[2:]], ['left', 'right', 'left'])
            self.assertIn('Recorded', out['said'])
            w.session.send_prompt('Thanks')
            self.assertEqual([m for m, _ in w.calls[5:]], ['left', 'right'])
            self.assertIn('Claude Code / left agrees.', w.calls[6][1])
