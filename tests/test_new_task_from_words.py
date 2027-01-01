"""A new task started from the owner's own words is its own thing - not the item on the table (2026-10-01).

Typed while one task was open on the table ("stop sending me the vendor-create mails" over the GL task), the assistant rightly
started a NEW task - and its card, both receipts and the settle named the task on the table. And the new task wore the Advisor's
mark on the rail though the owner had asked for it."""
import contextlib, importlib.util, json, unittest
from unittest import mock

from taskuary import concierge, general, ingest, processing_all
from taskuary.store import MemoryStore

REAL_START = general.start_session          # ...the real start, for a test that follows it past the patch its class puts on it


@contextlib.contextmanager
def triage_reads(same_as, seen=None):
    "Triage's verdict on words that start work (ingest.same_work - the one join decider): an open task they already are, or none."
    def judge(store, msg, llm, *a, **k):
        if seen is not None: seen.append(msg)
        return {'intent': 'task', 'same_as': same_as}, {}
    with mock.patch('taskuary.llm.build_llm', return_value=lambda *a, **k: ''), mock.patch.object(ingest, 'judge', judge): yield


class NewTaskFromWordsTests(unittest.TestCase):
    def setUp(self):
        self.s = MemoryStore()
        self.dock = general.dock_task(self.s)[0]['TaskId']
        self.table_tid = self.s.create_task({'Title': 'Build the GL version', 'Kind': 'coding', 'Status': 'open'}, 'owner')
        self.table = {'key': f'task:{self.table_tid}', 'kind': 'task', 'lane': 'asked', 'title': 'Build the GL version',
                      'tid': self.table_tid, 'ref': 'TQ-%04d' % self.table_tid}

    def propose(self, text, d_text=''):
        with mock.patch('taskuary.terminal.known_repo', return_value=None), mock.patch('taskuary.terminal.known_repos', return_value=[]):
            return concierge.propose_for(self.s, self.dock, {'verb': 'coding_agent', 'text': d_text}, self.table, text)

    def test_words_make_a_proposal_that_names_none_of_the_table(self):
        p = self.propose('Stop sending me the vendor-create mails unless there is an error')
        self.assertEqual(p['kind'], 'task.create_from_text')
        self.assertEqual((p['key'], p['ref'], p['tid'], p['settles']), (None, None, None, False))
        self.assertNotIn(self.table['ref'], p['say'])
        self.assertNotIn('Build the GL version', p['summary'])

    def test_a_button_with_no_words_still_hands_on_the_item_itself(self):
        p = self.propose('')
        self.assertEqual((p['key'], p['tid']), (self.table['key'], self.table_tid))
        self.assertIn('Build the GL version', p['params']['text'])


class NewsBoxIsTheOneStartTests(unittest.TestCase):
    """F1, the walks 2026-11-18: New's box went through the Assistant's model, which picked a form - "send me this every Monday" with a CSV
    attached landed on an empty SQL "New report" form, his words and his file gone - and refused a code fix "No coding tool is connected"
    behind Developer mode. His words and files go to the one start (POST /api/start -> concierge.handoff_task); the agent does the kind."""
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

    def test_swarm_start_sends_a_skill_to_one_pinned_native_lead(self):
        from taskuary import agents, swarm, browserview, llm
        leads = []
        options = [dict(pick='cli:claude', type='cli', cmd='claude', label='Claude Code', model='sonnet', models=['sonnet'])]
        def call(argv, env, cwd, cancel, family):
            return dict(loggedIn=True, authMethod='claude.ai', apiProvider='firstParty', subscriptionType='max')
        def lead(store, **kw):
            def answer(system, user, **args):
                leads.append((kw, str(user)))
                return 'Checked'
            return answer
        class Now:
            def __init__(self, target, **kw): self.target = target
            def start(self): self.target()
        general.start_session.side_effect = lambda store, tid, **kw: general.GeneralSession(store, tid, pick=kw.get('pick'), model=kw.get('model'))
        with contextlib.ExitStack() as stack:
            for obj, key, value in [(general, 'brain_options', options), (general, 'provider_options', options),
                                    (agents, 'connection_brains', [('claude', {'cmd': 'claude'})]),
                                    (agents, '_resolve_cmd', ['claude']), (agents, 'spawn_env', {}),
                                    (browserview, 'installed', False), (browserview, 'can_set_up', False)]:
                stack.enter_context(mock.patch.object(obj, key, return_value=value))
            stack.enter_context(mock.patch.object(swarm, '_call', call))
            stack.enter_context(mock.patch.object(llm, 'build_llm', lead))
            stack.enter_context(mock.patch('taskuary.concierge.threading', mock.Mock(Thread=Now)))
            args = dict(pick='cli:claude', model='sonnet')
            assert self.start('Check timer', swarm=True, **args, partner=args).status_code == 422
            assert self.start('Check timer', swarm=True, pick='connector:3').status_code == 422
            result = self.start('Check timer', swarm=True, vision='Signal when time expires',
                                perspectives=['qa-engineer'], interview=True, saveSwarmSkill=True, **args)
            assert result.status_code == 200, result.text
            tid = result.json()['taskId']
            assert self.s.get_task(tid)['SwarmPick'] == 'cli:claude'
            assert len(leads) == 1 and leads[0][0]['pinned']
            # ...what success looks like stands in his own message, and his to-do is the job alone
            [line] = [json.loads(r['Body'])['text'] for r in self.s._rows("SELECT Body FROM chatlog WHERE TaskId=? AND Kind='line'", (tid,))]
            assert line == 'Check timer\n\nWhat success looks like:\nSignal when time expires'
            assert [x['Text'] if 'Text' in x else x['text'] for x in self.s.task_checklist(tid)] == ['Check timer']
            skill = self.s.get_task(tid)['SwarmSkill']
            assert skill in leads[0][1] and 'Claude Code subagents' in leads[0][1]
            assert 'Signal when time expires' in skill and 'ask_owner' in skill and 'add_skill' in skill
            assert '# QA engineer' in skill and '# Architect' not in skill
            assert not self.s.begin_swarm(tid)

    def test_the_ai_picked_in_a_tasks_box_is_what_its_agent_runs_on_swarm_or_not(self):
        """The owner, 2027-01-01: "you can't choose which model provider on swarms why?" - another provider was refused, and every line of the chat
        carried the AI the page had last read, which put the old one back. Followed past the page, to what each turn is built on: the start, a pick
        between turns, a pick while a turn works (it stops, the work goes on on the pick), the line after each - a swarm's lead like any agent."""
        import threading, time
        from taskuary import agents, swarm, browserview, llm
        ai = lambda key, label, *ms: dict(pick=f'cli:{key}', type='cli', cmd=key, label=label, model=ms[0], models=list(ms), ready=True)
        options = [ai('claude', 'Claude Code', 'opus', 'sonnet'), ai('codex', 'Codex CLI', 'gpt-6.2', 'gpt-6-mini')]
        ran, hold, held = [], threading.Event(), threading.Event(); hold.set()
        def built(store, pick=None, model=None, cancel=None, **kw):
            def answer(system, user, **a):
                if kw.get('job') == 'memory': return ''             # ...what the closed session learned, not its work
                ran.append((pick, model))
                if not hold.is_set():
                    held.set()
                    while not hold.is_set() and not (cancel and cancel.is_set()): time.sleep(0.01)
                return 'Checked'
            return answer
        def until(f):
            end = time.time() + 15
            while not f() and time.time() < end: time.sleep(0.02)
            return f()
        general.start_session.side_effect = REAL_START
        for lead in (True, False):
            with contextlib.ExitStack() as stack:
                for obj, key, value in [(general, 'brain_options', options), (general, 'provider_options', options), (agents, '_resolve_cmd', ['x']), (agents, 'spawn_env', {}),
                                        (agents, 'connection_brains', [(k, {'cmd': k}) for k in ('claude', 'codex')]), (browserview, 'installed', False), (browserview, 'can_set_up', False)]:
                    stack.enter_context(mock.patch.object(obj, key, return_value=value))
                stack.enter_context(mock.patch.object(swarm, 'verified', side_effect=lambda store, pick, cancel: (pick[4:], [], {})))
                stack.enter_context(mock.patch.object(llm, 'build_llm', built))
                ran.clear(); hold.set(); held.clear()
                r = self.start('Check the timer', pick='cli:claude', model='sonnet', **({'swarm': True, 'vision': 'It rings'} if lead else {})); self.assertEqual(r.status_code, 200, r.text)
                tid = r.json()['taskId']; self.addCleanup(general.drop_session, tid)
                idle = lambda: until(lambda: not general.session_for(tid).busy)
                pick = lambda **b: self.assertEqual((x := self.c.post(f'/api/tasks/{tid}/continue-work', json=b)).status_code, 200, x.text)
                def say(text):
                    n = len(ran); self.assertEqual(self.c.post(f'/api/tasks/{tid}/assistant/messages', json={'text': text}).status_code, 200)
                    self.assertTrue(until(lambda: len(ran) > n), text); self.assertTrue(idle())
                self.assertTrue(until(lambda: ran)); self.assertTrue(idle()); self.assertEqual(set(ran), {('cli:claude', 'sonnet')})
                names = lambda: (lambda d: (d['ranOn']['pick'], d['ranOn']['model'], general.session_for(tid).info()['model']))(self.c.get(f'/api/tasks/{tid}').json())
                pick(pick='cli:claude', model='opus'); self.assertEqual(names(), ('cli:claude', 'opus', 'opus'), 'the box names what runs next')
                ran.clear(); pick(pick='cli:codex', model='gpt-6-mini'); self.assertEqual(ran, [], 'a pick at rest only switches')
                say('And the alarm?'); say('And the snooze?'); self.assertEqual(set(ran), {('cli:codex', 'gpt-6-mini')}, 'the next line, and the one after')
                # ...picked while a turn works: the turn ends on the AI it began on, and his next line goes to the pick (the owner, 2027-01-01)
                hold.clear(); ran.clear(); self.c.post(f'/api/tasks/{tid}/assistant/messages', json={'text': 'Try it at noon'}); self.assertTrue(held.wait(15))
                pick(pick='cli:claude', model='opus'); self.assertTrue(general.session_for(tid).busy, 'the turn at work is left alone')
                self.assertEqual(self.c.get(f'/api/tasks/{tid}').json()['nextAi'], {'pick': 'cli:claude', 'model': 'opus'}, 'and the box names what takes his next line')
                hold.set(); self.assertTrue(idle()); self.assertEqual(set(ran), {('cli:codex', 'gpt-6-mini')}); n = len(ran); say('And at midnight?'); self.assertEqual(set(ran[n:]), {('cli:claude', 'opus')})
                t = self.s.get_task(tid); self.assertEqual(t['SwarmPick'], 'cli:claude' if lead else None)
                if lead:
                    self.assertIn('It rings', t['SwarmSkill'], 'what he asked of it stays')
                    no = self.c.post(f'/api/tasks/{tid}/continue-work', json={'pick': 'connector:3'}); self.assertEqual(no.status_code, 422); self.assertIn('Claude Code or Codex', no.text)

    def test_two_agents_receive_each_others_work_on_one_task(self):
        self.run_debate()

    def test_partner_sign_in_failure_does_not_disable_first_agent(self):
        self.run_debate(RuntimeError('not logged in, run codex login'))

    def test_interrupted_partner_session_belongs_to_partner(self):
        from taskuary import clipool
        self.run_debate(clipool.PartWay('interrupted', session_id='review-only-id'))

    def test_both_sessions_resume_only_their_own_conversation(self):
        self.run_debate(native=True)

    def test_debate_stops_for_a_card(self):
        with mock.patch('taskuary.debate.card.front', return_value={'state': 'pending'}):
            self.run_debate(count=1)

    def test_a_job_whose_to_dos_are_all_ticked_starts_no_other_turn(self):
        self.run_debate(complete=True, count=1)

    def test_stop_between_replies_does_not_start_another_agent(self):
        self.run_debate(stop=True, count=1)

    def run_debate(self, failure=None, native=False, complete=False, count=6, stop=False):
        from taskuary import agents, browserview, llm, brainroute, continuity, server
        sessions = []
        options = [{'pick': 'cli:claude', 'type': 'cli', 'model': 'left', 'models': ['left', 'right'], 'label': 'Claude Code'}]
        if failure:
            options.append({'pick': 'cli:codex', 'type': 'cli', 'model': 'right', 'models': ['right'], 'label': 'Codex'})
        def opened(store, tid, connector_id=None, model=None, actor='owner', pick=None):
            session = general.GeneralSession(store, tid)
            session.pick, session.provider, session.model = pick, 'Claude Code', model
            sessions.append(session)
            return session
        general.start_session.side_effect = opened
        calls, resumes = [], []
        answers = iter(['Plan', 'Check', 'Implementation', 'Defect', 'Correction', 'Verified'])
        def model(store, pick, chosen, *args, **kwargs):
            resumes.append(args[2] if len(args) > 2 else kwargs.get('resume'))
            def answer(system, user, **kw):
                if len(calls) == (0 if complete else 5):        # ...the exchange ends where an agent records that it agrees: nothing else ends the answers
                    from taskuary import events
                    events.rested(store, sessions[0].task_id, 'Claude Code / left')
                calls.append((chosen, str(user)))
                if failure and len(calls) == 2: raise failure
                if failure and len(calls) == 1: return 'First plan'
                return next(answers)
            if native: answer.session_id = chosen + '-session'
            return answer
        def route(store, job, task=None, want_pick='cli:claude', want_model='left', gear='main', **kw):
            return brainroute.Route(job, 'standard', want_pick, want_model, gear, [], 'fixed', '')
        class Now:
            def __init__(self, target, **kw): self.target = target
            def start(self): self.target()
        for patcher in (mock.patch.object(agents, 'heal_brains'), mock.patch.object(continuity, 'can_resume', return_value=True)):
            patcher.start()
            self.addCleanup(patcher.stop)
        recorder = mock.patch.object(agents, 'record_cli_test')
        if stop:
            def pause(*args):
                self.assertTrue(sessions[0].stop())
                return None
            front = mock.patch('taskuary.debate.card.front', side_effect=pause)
            front.start()
            self.addCleanup(front.stop)
        record = recorder.start()
        self.addCleanup(recorder.stop)
        with mock.patch.object(general, 'provider_options', return_value=options), \
             mock.patch.object(general, 'brain_options', return_value=options), \
             mock.patch.object(browserview, 'installed', return_value=False), \
             mock.patch.object(browserview, 'can_set_up', return_value=False), \
             mock.patch.object(llm, '_build_llm', side_effect=model), \
             mock.patch.object(brainroute, 'choose', side_effect=route), \
             mock.patch.object(brainroute, 'off', return_value=''), \
             mock.patch('taskuary.concierge.threading', mock.Mock(Thread=Now)):
            args = dict(pick='cli:claude', model='left')
            invalid = self.start('Build a timer', **args, partner=args)
            self.assertEqual(invalid.status_code, 422)
            general.start_session.assert_not_called()
            result = self.start('Build a timer', **args, partner=dict(pick='cli:codex' if failure else 'cli:claude', model='right'))
            self.assertEqual(result.status_code, 200, result.text)
            tid = result.json()['taskId']
            self.assertTrue(self.s.get_task(tid)['AgentPair'])
            if failure:
                self.assertEqual(len(calls), 2)
                self.assertEqual(sessions[0].pick, 'cli:codex')
                if sessions[0].cli_sid:
                    self.assertEqual(self.s.saved_session(tid)['Pick'], 'cli:codex')
                if 'login' in str(failure):
                    self.assertEqual(record.call_args.args[1], 'codex')
                return
            self.assertEqual([m for m, _ in calls], (['left', 'right'] * 3)[:count])
            if native:
                self.assertEqual(resumes, [None, None, 'left-session', 'right-session', 'left-session', 'right-session'])
            for (_, prompt), message in zip(calls[1:], ['Plan', 'Check', 'Implementation', 'Defect', 'Correction']):
                self.assertIn(message, prompt)
                if not native: self.assertIn('Build a timer', prompt)
            import json
            rows = self.s._rows("SELECT Body FROM chatlog WHERE TaskId=? AND Kind='turn' ORDER BY Id", (tid,))
            turns = [json.loads(r['Body']) for r in rows]
            turns = [r for r in turns if r.get('answer')]
            self.assertEqual([r.get('speaker') for r in turns], (['Claude Code / left', 'Claude Code / right'] * 3)[:count])

    @contextlib.contextmanager
    def shared(self, native=True, hook=None, ticks=4, solo=False):
        """Two agents on one task, each brain a stand-in that answers 'reply N': `calls` (model, what it was told), `resumes` (model, the id
        it resumed). `hook`: called with the world inside each answer, before it is given. `ticks`: the answer whose agent records that it agrees.
        `solo`: the same world with one agent, started the same way."""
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
            chosen = chosen or w.session.model        # ...one agent: its AI's own model
            w.resumes.append((chosen, args[2] if len(args) > 2 else kwargs.get('resume')))
            def answer(system, user, **kw):
                w.calls.append((chosen, str(user)))
                if len(w.calls) == ticks: __import__('taskuary.events', fromlist=['x']).rested(store, w.session.task_id, f'{w.session.provider} / {w.session.model}')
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
            r = self.start('Build a timer', pick='cli:claude', model='left', **({} if solo else {'partner': dict(pick='cli:codex', model='right')}))
            self.assertEqual(r.status_code, 200, r.text)
            w.tid = r.json()['taskId']
            yield w

    def turn_rows(self, tid):
        "The rows of task `tid`'s turns an agent worked or stands to work: one put up for a start and ended with nothing in it was nobody's."
        rows = [(r['State'], json.loads(r['Body'])) for r in self.s._rows("SELECT State, Body FROM chatlog WHERE TaskId=? AND Kind='turn' ORDER BY Id", (tid,))]
        return [b for st, b in rows if st in ('starting', 'working') or b.get('sid') or b.get('text') or b.get('answer')]

    def test_a_check_back_that_wakes_the_agent_is_an_input_in_the_chat_before_the_turn_it_began(self):
        """The owner, 2026-12-18 ("anything that triggers agent should show on canvas as a rule"; his live task: its agent came back for the
        check-back it had set, and the chat showed "Started a fresh session" and then its answer under "Agent" - nothing said why it woke).
        The live shape: the session that set it is gone, the check comes due, a fresh one is started on it. What it is handed is an input row
        of the chat, before the turn it begins, and that turn's row names the agent that ran it."""
        from taskuary import chatlog, checkback, terminal
        with self.shared(solo=True) as w:
            terminal.SESSIONS.pop(w.session.sid, None)            # ...the session that set it is gone by the time it is due
            self.assertEqual(checkback.fire(self.s, w.tid, "whether Erin's export landed"), 'woke')
            self.assertEqual(len(w.calls), 2); self.assertIn("the check-back you set on this task is due - whether Erin's export landed", w.calls[1][1])
            items = chatlog.read(self.s, w.tid)['items']
            at = next((i for i, x in enumerate(items) if str(x['id']).startswith('w:')), None)
            self.assertIsNotNone(at, [(x['kind'], x['id']) for x in items])
            woke = items[at]
            self.assertEqual((woke['kind'], woke['head'], woke['channel'], woke['words'], woke['own']), ('arrival', 'Check-back', 'checkback', "whether Erin's export landed.", False))
            said = lambda x: x['kind'] == 'turn' and 'reply 2' in json.dumps(x)
            self.assertFalse([x['id'] for x in items[:at] if said(x)], 'the turn it began is under it')
            after = [x for x in items[at + 1:] if said(x)]
            self.assertEqual([x.get('speaker') for x in after], ['Claude Code / left'], "and its head names the agent that ran it")
            self.assertFalse([x['id'] for x in items[at + 1:] if x['kind'] in ('line', 'arrival', 'press')], 'nothing else stands between them')

    def test_one_agents_agree_ends_the_exchange_and_the_chat_says_who_agreed(self):
        """Design invariant 2 (the owner, 2026-12-18: "they stop when the agent says i agree"): the agent that calls `agree` in its turn wakes
        nobody with that turn's answer, and the chat says who agreed - by the tool's own record, no reading of anyone's words."""
        from taskuary import agenttools, sessionrecord
        said = []
        def agrees(w):
            if len(w.calls) == 2: said.append(agenttools.call(self.s, w.session.task_id, 'agree', {}, {}))
        with self.shared(ticks=0, hook=agrees) as w:
            self.assertEqual([m for m, _ in w.calls], ['left', 'right'])
            self.assertIn('Recorded', said[0])
            notes = [c['Body'] for c in self.s.list_comments(w.tid, internal=True) if c.get('Actor') == sessionrecord.NOTE_ACTOR]
            self.assertEqual([n for n in notes if 'agrees' in n], ['Codex \u00b7 right agrees.'])

    def test_every_turn_row_records_the_agent_that_ran_it_as_the_row_is_written(self):
        """Design invariant 4: who ran a turn is one fact, on every row of it, written with the row - its AI's label and model, and on a shared
        task which of the two it is (the pill's tint). The live shape: his line replaced a started turn, the turn that answered it went on
        in a row of its own (`cont`), and that row named nobody - so the chat drew one agent's answer under the other's name."""
        import time
        from taskuary import chatlog, turnend
        with self.shared(ticks=3) as w:
            got = self.turn_rows(w.tid)
            self.assertEqual([(b.get('speaker'), b.get('seat')) for b in got if b.get('answer')],
                             [('Claude Code / left', 1), ('Codex / right', 2), ('Claude Code / left', 1)])
            self.assertFalse([b for b in got if not b.get('speaker')], 'a row of a turn names nobody')
            turnend.floor(self.s, w.tid, w.session.speaker()); self.addCleanup(turnend.floor, self.s, w.tid)      # ...its agent takes a turn
            chatlog.step(self.s, w.tid, w.session.sid, 'a', {'k': 'said', 'text': 'Reading the totals.'})
            chatlog.put(self.s, w.tid, 'line', 'l:late', {'at': time.time(), 'text': 'And the totals?'})         # ...his line, while it works
            chatlog.step(self.s, w.tid, w.session.sid, 'b', {'k': 'said', 'text': 'They add up.'})
            new = self.turn_rows(w.tid)[len(got):]
            self.assertTrue([b for b in new if b.get('cont')], 'the turn went on in a row under his line')
            self.assertEqual({(b.get('speaker'), b.get('seat')) for b in new}, {('Claude Code / left', 1)})

    def test_after_a_restart_between_one_agents_answer_and_the_others_turn_the_other_runs_once_in_its_own_conversation(self):
        """Design invariant 5: the app closes as one agent answers, before the other's turn begins. After the restart the other agent runs
        once, in the conversation it had - never afresh, never the first one's - and is told the answer it had not heard, once."""
        from taskuary import terminal
        self.addCleanup(terminal.CLOSING.clear)
        def closes(w):
            if len(w.calls) == 3: terminal.CLOSING.set()
        with self.shared(ticks=5, hook=closes) as w:
            terminal.CLOSING.clear()
            self.assertEqual([m for m, _ in w.calls], ['left', 'right', 'left'], "the other agent's turn never began")
            w.resumes.clear()
            general.GeneralSession(self.s, w.tid).send_prompt('Carry on')
            self.assertEqual([m for m, _ in w.calls[3:]], ['left', 'right'])
            self.assertEqual(w.resumes, [('left', 'left-session'), ('right', 'right-session')])
            told = w.calls[4][1]
            self.assertEqual(told.count('reply 3'), 1); self.assertIn('reply 4', told); self.assertIn('Carry on', told)
            self.assertNotIn('reply 2', told, 'its own words, read back as news')

    def test_a_line_naming_an_ai_the_task_was_not_started_with_goes_to_the_agent_he_started_it_with(self):
        """His live task, 2026-12-24: after a restart the page named the other agent's AI on its default model, and his line was answered
        "This AI is outside the selected pair." - nobody ran."""
        with self.shared() as w:
            pick = json.loads(self.s.get_task(w.tid)['AgentPair'])[1][0]; w.calls.clear()
            general.GeneralSession(self.s, w.tid).send_prompt('Carry on', pick=pick, model='its default')
            self.assertEqual(w.calls[0][0], 'left'); self.assertIn('Carry on', w.calls[0][1])

    def test_both_agents_of_a_shared_task_have_agree_in_hand_from_the_start_and_one_agent_does_not(self):
        """TQ-1633 (2026-12-18): `agree` sat behind find_tools, neither agent ever found it, and the two told each other "Closed." 27 times.
        On a task he started with two agents it is listed up front, as the core is; a task with one agent does not list it."""
        from taskuary import agenttools
        with self.shared() as w:
            self.assertIn('agree', [e['name'] for e in agenttools.listing(tid=w.tid, store=self.s)])
        with self.shared(solo=True) as w:
            self.assertNotIn('agree', [e['name'] for e in agenttools.listing(tid=w.tid, store=self.s)])

    def test_a_task_with_one_agent_gets_no_hand_off_no_agree_and_no_seat(self):
        """Design invariant 6: one agent on a task is the plain road - its answer wakes nobody, it is never asked to review anyone, `agree`
        records nothing, and its turn rows name its AI with no seat (the chat tints no pill)."""
        from taskuary import agenttools, debate, terminal
        said = []
        with self.shared(solo=True, hook=lambda w: said.append(agenttools.call(self.s, w.session.task_id, 'agree', {}, {}))) as w, \
             mock.patch.dict(terminal.SESSIONS, {w.session.sid: w.session}):
            w.session.send_prompt('Add a pause button')
            self.assertEqual([m for m, _ in w.calls], ['left', 'left'])
            self.assertFalse([told for _, told in w.calls if debate.HAND_OFF in told])
            self.assertIn('one agent', said[0])
            self.assertFalse(self.s._rows("SELECT 1 AS x FROM event WHERE TaskId=? AND Kind IN ('agent', 'rest')", (w.tid,)))
            got = self.turn_rows(w.tid)
            self.assertTrue(got); self.assertEqual({(b.get('speaker'), b.get('seat')) for b in got}, {('Claude Code / left', None)})

    def test_one_agents_question_holds_both_agents_then_his_answer_is_its_calls_answer_and_the_other_is_woken(self):
        """Design invariant 3, two agents: while one agent's call waits at its question no turn of either starts and nothing is written under
        it; his answer is that call's answer, the same turn carries on, and only at its end is the other agent woken."""
        import threading, time
        from taskuary import guard, presswait, server, terminal as term
        out, got, let_go = {}, {}, threading.Event()
        def asks(w):
            if len(w.calls) != 1: return
            cfg, tid = server.cfg['server'], w.session.task_id
            term.SESSIONS[w.session.sid] = w.session; self.addCleanup(term.SESSIONS.pop, w.session.sid, None)
            r = self.c.post(f'/api/mcp?task={tid}', headers={'X-Taskuary-Token': cfg['agent_token'], guard.TASK_HDR: guard.task_proof(cfg, tid)},
                            json={'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call', 'params': {'name': 'ask_owner', 'arguments': {
                                'questions': [{'question': 'Should the timer count up or down?', 'choices': ['Up', 'Down']}]}}})
            out['said'] = r.json()['result']['content'][0]['text']
        def world():
            with mock.patch.object(general, 'waits', lambda st, sess: False), self.shared(hook=asks, ticks=2) as w:
                got['w'] = w; let_go.wait(20)
        waiting = lambda: self.s._one("SELECT ReviewId, TaskId, DraftText FROM review WHERE Status='pending' ORDER BY ReviewId DESC LIMIT 1")
        th = threading.Thread(target=world, daemon=True); th.start()
        end = time.time() + 15
        while time.time() < end and not ((r := waiting()) and presswait.holding(r['ReviewId'])): time.sleep(.02)
        self.assertTrue(r and presswait.holding(r['ReviewId']), f'no call waits at a question: {out}')
        rows = lambda: [x['Kind'] for x in self.s._rows('SELECT Kind FROM chatlog WHERE TaskId=? ORDER BY Id', (r['TaskId'],))]
        before = rows()
        time.sleep(.3)
        self.assertEqual(before[-1], 'card'); self.assertEqual(rows(), before)            # ...nothing under the question that waits
        self.assertNotIn('said', out)                                                       # ...its call still held, and no turn of either agent begun
        pressed = self.c.post(f"/api/reviews/{r['ReviewId']}/decide", headers={'X-Taskuary-Token': 'pytest-owner-token'},
                              json={'verb': 'approve', 'shown': json.loads(r['DraftText']), 'fields': {'answers': ['Down']}})
        self.assertLess(pressed.status_code, 300, pressed.text)
        end = time.time() + 15
        while time.time() < end and 'w' not in got: time.sleep(.02)
        let_go.set(); th.join(10)
        w = got['w']
        self.assertIn('Down', out['said'])                                                  # ...his answer was that call's answer
        self.assertEqual([m for m, _ in w.calls], ['left', 'right'])                        # ...and only then the other agent, told the first one's answer
        self.assertIn('Claude Code / left: reply 1', w.calls[1][1])

    def test_an_agent_that_cannot_run_keeps_his_line_from_nobody(self):
        "One agent signed out mid-exchange: its failure is said under its name, and his next line is the other agent's to answer."
        import time
        def signed_out(w):
            if w.calls[-1][0] == 'right': w.off['cli:codex'] = 'failed its last test'; raise RuntimeError('not logged in, run codex login')
        with self.shared(hook=signed_out) as w:
            self.assertEqual([m for m, _ in w.calls], ['left', 'right'])
            time.sleep(0.3)                             # ...the failed turn's session ends a tenth of a second on (_end_soon)
            general.start_session(self.s, w.tid).send_prompt('Carry on without it')
            self.assertEqual([m for m, _ in w.calls[2:]], ['left'])          # ...and no turn is started on the one signed out, only to fail again
            self.assertIn('Carry on without it', w.calls[2][1])
            self.assertFalse([c['Body'] for c in self.s.list_comments(w.tid) if 'Choose two' in str(c.get('Body'))])


    def test_each_agents_turn_reads_whose_task_it_is_afresh(self):
        "A stranger's line that joins while the first agent works: the second agent's turn reads the task as it is now, not as the exchange began."
        from taskuary import origin
        whose = ['owner']
        def joins(w): whose[0] = 'stranger'
        with mock.patch.object(origin, '_of_task', side_effect=lambda *a, **k: (whose[0], '')), \
             mock.patch.object(origin, 'teammate_bound', return_value='a teammate chat is bound to it'), self.shared(hook=joins) as w:
            self.assertEqual([m for m, _ in w.calls], ['left'])


    def test_a_conversation_said_afresh_names_who_said_what(self):
        "An agent whose conversation is said afresh reads each answer under the name the chat draws it under, never the other's words as its own."
        with self.shared(native=False) as w:
            told = w.calls[2][1]
            self.assertIn('Claude Code / left: reply 1', told)
            self.assertIn('Codex / right: reply 2', told)
            self.assertNotIn('ASSISTANT: reply', told)


    def test_each_agent_hears_his_line_and_the_others_answer_in_its_own_conversation(self):
        """His next line, after a restart: it goes to the agent he started the task with, picked back up in its own conversation - never started
        afresh, never in the other's - told his line and the other's answer once, as events, and nothing it said itself; the other then reviews."""
        from taskuary import events
        with self.shared(ticks=2, hook=lambda w: len(w.calls) == 4 and events.rested(self.s, w.tid, 'Claude Code / left')) as w:
            self.assertEqual([m for m, _ in w.calls], ['left', 'right'])
            w.resumes.clear()
            general.GeneralSession(self.s, w.tid).send_prompt('Add a pause button')
            self.assertEqual(w.resumes, [('left', 'left-session'), ('right', 'right-session')], 'his line goes to the agent he started it with')
            told = w.calls[2][1]
            self.assertIn('The owner wrote in this chat:\nAdd a pause button', told)
            self.assertIn('Codex / right wrote in this chat:', told)
            self.assertIn('reply 2', told)
            self.assertNotIn('reply 1', told)
            self.assertNotIn('reply 2', w.calls[3][1])
            self.assertIn('reply 3', w.calls[3][1])


    def test_the_agents_answer_each_other_until_one_agrees_whatever_its_to_dos_say_each_asked_to_review_the_other(self):
        """The owner, 2026-12-18 ("of course they go"; "they stop when the agent says i agree"): no cap, and no to-do ends it - the first answer
        ticks the task's last to-do and the two go on, each woken by the other's answer with the ask to review it adversarially, until one
        records that it agrees: that answer is the last."""
        from taskuary import debate
        done = lambda w: len(w.calls) == 1 and self.s.tick_checklist_item(w.tid, self.s.task_checklist(w.tid)[0]['id'], True, 'assistant')
        with self.shared(ticks=9, hook=lambda w: hasattr(w, 'tid') and done(w)) as w:
            self.assertEqual([m for m, _ in w.calls], ['left', 'right'] * 4 + ['left'])
            for (_, told), n in zip(w.calls[1:], range(1, 9)):
                self.assertIn(f'reply {n}', told); self.assertIn(debate.HAND_OFF, told)
            self.assertNotIn(debate.HAND_OFF, w.calls[0][1])
            marks = [json.loads(r['Body']) for r in self.s._rows("SELECT Body FROM chatlog WHERE TaskId=? AND Kind='turn'", (w.tid,))]
            self.assertFalse([b for b in marks if b.get('debatePaused')])


    def test_a_weekly_summary_with_a_csv_is_a_task_with_his_words_and_his_file_its_agent_at_work(self):
        ask = 'Send me the vendor spend summary from this every Monday morning'
        r = self.start(ask, images=[str(self.up)])
        self.assertEqual(r.status_code, 200, r.text)
        t = self.s.get_task(r.json()['taskId'])
        self.assertEqual((t['Kind'], t['Summary']), ('general', ask), "his words alone: the file is the task's Files field")
        from taskuary import outputs, store
        self.assertEqual(store.files_of(t), [str(outputs.folder(t['TaskId']) / 'october-spend.csv')])
        self.assertTrue(r.json()['started']); general.start_session.assert_called_once()
        self.assertNotIn('the Assistant chat', ' '.join(str(c.get('Body')) for c in self.s.list_comments(t['TaskId'], internal=True)))

    def test_a_code_fix_starts_its_agent_whatever_developer_mode_says(self):
        r = self.start('Fix the rounding bug in the ledger totals, checkout at C:/work/ledger')
        self.assertEqual(r.status_code, 200, r.text); self.assertTrue(r.json()['started'])

    def test_the_ai_and_model_picked_on_news_chooser_are_what_its_agent_starts_on(self):
        """The owner, 2026-11-24: "in New I asked for a certain model astra, the agent did not start with it?" - /api/start took his words
        alone, so the session opened on what routing picks whatever he wanted. New's chooser (the task header's SwitchAi) rides the start, and
        the session - the real one - opens on exactly that AI and model and saves them, so the task's header names them after."""
        cid = self.s._exec("INSERT INTO connector (Type,Name,ConfigJson,Secret,Active) VALUES "
                           "('hipaa_ai','HIPAA AI','{\"model\": \"claude-sonnet-5-5\"}','k',1)")
        self.s._exec("INSERT INTO connector (Type,Name,ConfigJson,Secret,Active) VALUES ('openai','OpenAI','{\"model\": \"gpt-6\"}','k',1)")
        pick = f'connector:{cid}'
        general.start_session.side_effect = REAL_START
        with mock.patch('threading.Thread', side_effect=lambda target, **k: mock.Mock(start=lambda: None)):
            r = self.start('Compare the two payroll vendors and say which is cheaper', pick=pick, model='gemini-4-astra')
            self.assertEqual(r.status_code, 200, r.text)
            tid = r.json()['taskId']
            s = general.session_for(tid); self.addCleanup(general.drop_session, tid)
            self.assertEqual((s.pick, s.model), (pick, 'gemini-4-astra'))
            self.assertEqual((self.s.saved_session(tid)['Pick'], self.s.saved_session(tid)['Model']), (pick, 'gemini-4-astra'))
            # ...an AI that is not here is said as the header's chooser says it, and nothing is made
            n = len(self.s.list_tasks())
            r = self.start('Compare the two payroll vendors', pick='connector:999', model='gemini-4-astra')
            self.assertEqual(r.status_code, 422); self.assertIn('not ready here', r.text); self.assertEqual(len(self.s.list_tasks()), n)

    def test_a_file_attached_in_new_is_named_in_the_first_turn_under_his_own_ask(self):
        """Walk 9, 2026-11-23: five asks with a file attached in New - "make a chart of monthly spend from this" + budget.csv - and the agent's
        first turn named no file ("your request came through with no figures or attachment"), while the same file on a chat line was read.
        His ask was headed "TASKUARY'S WORDS ON THIS TURN - not the owner's", and triage's reading ("the message has no body or attached data")
        replaced his words as the task's summary that my_task hands the agent."""
        from taskuary import browserview as bv, llm, outputs, agenttools
        seen = []
        class Card:
            def __call__(self, system, user, **kw): seen.append(str(system) + str(user)); return 'Done.'
        def opened(store, tid, **kw):
            s_ = general.GeneralSession(store, tid); s_.pick, s_.provider, s_.model = 'connector:1', 'Northwind AI', ''
            return s_
        general.start_session.side_effect = opened
        class Now:                         # ...the first turn, run where it is started
            def __init__(self, target, args=(), **kw): self.target, self.args = target, args
            def start(self): self.target(*self.args)
        ask = 'Make a chart of monthly spend from this.'
        with mock.patch.object(llm, 'build_llm', return_value=Card()), mock.patch.object(bv, 'installed', return_value=False), \
             mock.patch.object(bv, 'can_set_up', return_value=False), \
             mock.patch('taskuary.capabilities.has_ai', return_value=True), mock.patch('taskuary.concierge.threading', mock.Mock(Thread=Now)), mock.patch('taskuary.ingest.threading', mock.Mock(Thread=Now)):
            tid = concierge.handoff_task(self.s, ask, 'general', 'owner', said=ask, files=[str(self.up)], door='New')['taskId']
        self.assertTrue(seen, 'the first turn ran')
        self.assertIn(str(outputs.folder(tid) / 'october-spend.csv'), seen[0])
        self.assertNotIn("TASKUARY'S WORDS", seen[0])
        mine = agenttools.call(self.s, tid, 'my_task', {}, {})
        self.assertNotIn('no attached data', mine); self.assertIn('october-spend.csv', mine)

    def test_with_no_ai_nothing_is_made_and_the_line_carries_its_way_past(self):
        r = self.start('Find three caterers near the office', ai=False)
        self.assertEqual(r.status_code, 422); self.assertEqual(self.s.list_tasks(None), [])
        self.assertIn('No AI is connected', r.json()['detail']); self.assertEqual(r.json()['fix']['label'], 'Connect an AI')

    def test_an_ask_from_new_is_a_new_task_at_once_never_read_by_triage_first(self):
        # the owner, 2026-11-22: "it should not go through triage, no one asked for that. It should create new task right away"
        there = self.s.create_task({'Title': 'Find caterers for the offsite', 'Kind': 'general', 'Status': 'open'}, 'owner')
        seen, asked = [], []
        with triage_reads(there, seen), mock.patch.object(general, 'take_line') as told, \
             mock.patch('taskuary.triage.classify_intent', side_effect=lambda *a, **k: asked.append(a) or {}):
            r = self.start('Find three caterers near the office for the offsite')
        self.assertNotEqual(r.json()['taskId'], there); self.assertFalse(r.json().get('joined'))
        self.assertEqual((seen, asked), ([], []), 'no triage reading, before the task stands or after'); told.assert_not_called()
        # ...HIS WORDS STAY HIS (2026-11-23): no summary, no to-dos read out of them - the one box is his ask as typed; its agent reads it
        t, ask = self.s.get_task(r.json()['taskId']), 'Find three caterers near the office for the offsite'
        self.assertEqual((t['Summary'], [i['text'] for i in self.s.task_checklist(t['TaskId'])]), (ask, [ask]))

    def test_his_ask_through_the_assistant_never_passes_triage_either(self):
        """Every door his own ask comes by - New, the phone, the Assistant's hand-off - is the one start (handoff_task), and none of them
        asks triage whether it is open work, how hard it is, or what its steps are: it is a task of its own, its agent at work on his words."""
        there = self.s.create_task({'Title': 'Find caterers for the offsite', 'Kind': 'general', 'Status': 'open'}, 'owner')
        seen, asked = [], []
        with triage_reads(there, seen), mock.patch('taskuary.triage.classify_intent', side_effect=lambda *a, **k: asked.append(a) or {}), \
             mock.patch.object(concierge, '_handoff_brief', return_value='Find three caterers near the office'), \
             mock.patch.object(concierge, 'start_refusal', return_value=''):
            made = concierge.handoff_task(self.s, 'Find three caterers near the office', 'general', 'owner')
        self.assertNotEqual(made['taskId'], there); self.assertFalse(made.get('joined'))
        self.assertEqual((seen, asked), ([], []))
        self.assertIsNone(self.s.task_judged(made['taskId']).get('Difficulty'), 'nothing judged how hard it is')


class AgentsNewTaskIsTheSameRoadTests(unittest.TestCase):
    """An agent's new_task whose work triage read as an open task's was routed there and nothing was made: the ask went to another agent in
    Taskuary's words. It is made and started as asked; that the open task looks like the same work is a fact in the answer."""
    def test_the_same_work_open_already_is_said_and_the_task_is_made_and_started(self):
        from taskuary import server
        s = MemoryStore()
        there = s.create_task({'Title': 'Add a daily rate to the bed boards', 'Kind': 'coding', 'Status': 'open', 'OriginBase': 'owner'}, 'owner')
        here = s.create_task({'Title': 'Weekly census review', 'Kind': 'general', 'Status': 'open', 'OriginBase': 'owner'}, 'owner')
        body = server.AgentNewTaskBody(task_id=here, title='Bed board daily rate', ask='Add the daily rate column to the bed board', kind='general')
        with mock.patch.object(server, 'store', s), mock.patch.object(server, '_own_task_only'), triage_reads(there), \
             mock.patch.object(general, 'to_agent') as told, mock.patch.object(server, '_start_new_task', return_value={'started': True}) as started:
            out = server.agent_new_task(body, None)
        new = max(t['TaskId'] for t in s.list_tasks(None))
        self.assertEqual(len(s.list_tasks(None)), 3); self.assertEqual(out['task'], 'TQ-%04d' % new)
        self.assertEqual(out['same_work'], 'TQ-%04d looks like the same work' % there)
        self.assertEqual(started.call_args.args[0], new); told.assert_not_called()


class AdvisorMarkTests(unittest.TestCase):
    def test_only_an_advisor_idea_wears_the_advisor_mark(self):
        idea = {'Source': 'assistant', 'SourceRef': 'assistant:idea:42'}
        self.assertTrue(processing_all.advisor_task(idea))
        for ref in ('assistant:handoff', 'assistant:agent', 'assistant:setup', 'assistant:skill'):
            self.assertFalse(processing_all.advisor_task({'Source': 'assistant', 'SourceRef': ref}), ref)
        self.assertEqual(processing_all.task_mark([idea]), 'assistant')
        self.assertIsNone(processing_all.task_mark([{'Source': 'assistant', 'SourceRef': 'assistant:handoff'}]))
        self.assertEqual(processing_all.task_mark([{'Source': 'email'}]), 'email')


if __name__ == '__main__':
    unittest.main()


class SameWorkIsTriagesDecisionTests(unittest.TestCase):
    """ONE JOIN DECIDER (one road per decision, #2): whether words that start work are an open task's was asked of a model of its own (samework),
    beside triage's same_as for every message - two deciders of one question. Triage reads both now: the same open work, the same verdict."""
    def test_his_words_are_read_by_triage_as_a_message_is_and_samework_is_gone(self):
        s = MemoryStore()
        fix = s.create_task({'Title': 'Fix the ledger rounding bug', 'Kind': 'general', 'Status': 'open', 'OriginBase': 'owner'}, 'owner')
        words = 'The northwind/ledger totals are a cent off at month end again - fix the rounding'
        seen = []
        with triage_reads(fix, seen): self.assertEqual(ingest.same_work(s, words), fix)
        [msg] = seen                                     # one triage reading of them, as of any message - its same_as is the join
        self.assertEqual((msg['body'], msg['from_name'], msg['channel']), (words, ingest.OWNER_WORDS, ingest.WORDS_CHANNEL))
        self.assertIsNone(importlib.util.find_spec('taskuary.samework'), 'the second decider is gone')

    def test_an_agents_new_task_asks_the_same_reading(self):
        """His words in New and an agent's new_task ask triage alike: for the agent's it is said in its answer (New does not ask - 2026-11-22)."""
        from taskuary import server
        s = MemoryStore()
        there = s.create_task({'Title': 'Fix the ledger rounding bug', 'Kind': 'general', 'Status': 'open', 'OriginBase': 'owner'}, 'owner')
        here = s.create_task({'Title': 'Month-end close', 'Kind': 'general', 'Status': 'open', 'OriginBase': 'owner'}, 'owner')
        seen = []
        with triage_reads(there, seen), mock.patch.object(server, 'store', s), mock.patch.object(server, '_own_task_only'), \
             mock.patch.object(server, '_start_new_task', return_value={'started': True}):
            agents = server.agent_new_task(server.AgentNewTaskBody(task_id=here, title='Ledger rounding', ask='Fix the ledger rounding at month end'), None)
        self.assertEqual(agents['same_work'], 'TQ-%04d looks like the same work' % there)
        self.assertEqual([m['channel'] for m in seen], [ingest.WORDS_CHANNEL])

    def test_who_asks_skip_and_a_closed_task_are_kept(self):
        s = MemoryStore()
        fix = s.create_task({'Title': 'Fix the ledger rounding bug', 'Kind': 'general', 'Status': 'open', 'OriginBase': 'owner'}, 'owner')
        seen = []
        with triage_reads(fix, seen):
            self.assertIsNone(ingest.same_work(s, 'Fix the ledger rounding', skip={fix}))          # never the task that asks
            self.assertEqual(ingest.same_work(s, 'Fix the ledger rounding', who='Erin Blake on Teams'), fix)
            s.update_task(fix, {'Status': 'done'}, 'owner')
            self.assertIsNone(ingest.same_work(s, 'Fix the ledger rounding'), 'a closed task is no join for new work')
        self.assertEqual(seen[-2]['from_name'], 'Erin Blake on Teams')
        with mock.patch('taskuary.llm.build_llm', return_value=None):
            self.assertIsNone(ingest.same_work(s, 'Fix the ledger rounding'), 'no triage brain: new work')



def test_his_line_on_a_shared_task_goes_to_the_agent_he_started_it_with():
    """The owner, 2026-12-20: after a run of turns he wrote, and the second agent - the one that spoke last - answered. His line is his own
    agent's (the first of the pair); only an answer's hand-off wakes the other, and an AI he named still takes it."""
    from unittest import mock
    from taskuary import brainroute, debate
    a, b = ['cli:claude', 'opus'], ['cli:codex', 'astra']
    with mock.patch.object(brainroute, 'off', return_value=False):
        assert debate.due(None, [a, b], b) == a, 'the last speaker does not keep his line'
        assert debate.due(None, [a, b], b, {'next': b}) == b, "an answer's hand-off still wakes the other"
        assert debate.due(None, [a, b], a, pick='cli:codex', model='astra') == b, 'an AI he named takes it'
    with mock.patch.object(brainroute, 'off', side_effect=lambda s, p: p == 'cli:claude'):
        assert debate.due(None, [a, b], b) == a, 'his subscription being off does not authorize switching'


class DualInWordsTests(unittest.TestCase):
    """The owner, 2026-12-21: "so i can voice note in dual mode and tell it to do it without approval and build it" - New's Dual switch said in
    words to the Assistant or his own phone chat. Its start did not carry it: the task ran Solo. (Without approval is every task's default since.)"""
    def setUp(self):
        self.s = MemoryStore()
        self.dock = general.dock_task(self.s)[0]['TaskId']
        self.opts = [{'pick': 'cli:claude', 'models': ['claude-opus-5-5'], 'ready': True}, {'pick': 'cli:codex', 'models': ['gpt-5.5'], 'ready': True}]

    def test_said_on_the_phone_the_task_starts_dual(self):
        from taskuary import server
        p = concierge.propose_for(self.s, self.dock, {'verb': 'regular_agent', 'text': 'Build the vendor onboarding checklist', 'dual': True},
                                  None, 'build the vendor onboarding checklist, dual mode, no approvals')
        self.assertEqual(p['kind'], 'task.create_from_text')
        self.assertTrue(p['params'].get('dual'))
        self.assertIn('Dual mode', p['label'])
        with mock.patch.object(server, 'store', self.s), mock.patch.object(general, 'start_session'), \
             mock.patch.object(general, 'brain_options', return_value=self.opts), mock.patch.object(general, 'opening', return_value=('cli:codex', None, 'level')), \
             mock.patch.object(concierge, '_handoff_brief', return_value='Build the vendor onboarding checklist'), mock.patch.object(concierge, 'start_refusal', return_value=''):
            made = server._run_kind({'kind': 'task.create_from_text', 'target': 0, 'params': p['params']}, server.BackgroundTasks())
        t = self.s.get_task(made['taskId'])
        self.assertEqual(json.loads(t['AgentPair']), [['cli:codex', 'gpt-5.5'], ['cli:claude', 'claude-opus-5-5']], 'the AI it opens on, then the other')

    def test_unsaid_it_starts_solo(self):
        p = concierge.propose_for(self.s, self.dock, {'verb': 'regular_agent', 'text': 'Build the checklist'}, None, 'build the checklist')
        self.assertNotIn('dual', p['params'])

    def test_dual_with_one_ai_says_so_and_makes_nothing(self):
        from taskuary import debate
        with mock.patch.object(general, 'opening', return_value=('cli:claude', None, 'level')):
            with self.assertRaisesRegex(ValueError, 'connect a second AI'): debate.auto(self.s, self.opts[:1])
            self.assertEqual(debate.auto(self.s, [{'pick': 'cli:claude', 'models': ['opus', 'sonnet']}]), [['cli:claude', 'opus'], ['cli:claude', 'sonnet']])
