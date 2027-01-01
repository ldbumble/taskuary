"""EVERY TASK RUNS WITHOUT ASKING (the owner, 2026-12-28: "let's also default to runs without asking. There are too many approvals. ai itself should
approve most of them"): every card a task raises is pressed for him as it stands, by his press's own road, once the decision model looked; what
speaks for him, pays or ships still waits, and so does a stranger's task, a routine that says review and a run a mail started."""
import contextlib, json, shutil, threading, time, unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import pytest

from taskuary import cardrow, chatlog, shellgate as sg, yolo
from taskuary.store import MemoryStore
from taskuary.testing import Factory, ran_by

pytestmark = pytest.mark.cards_go          # the real default, by the real create roads (conftest.cards_wait_for_a_press)

HELD = r'C:\work\portal'


CLOCK_PAGE = '- button "Clock In" [ref=e4]\n- button "Transfer" [ref=e5]'


class RoutineClicks(unittest.TestCase):
    """The owner, 2026-12-23, of a time clock his routine punches: "it should still get a card but it should be auto approved like when using
    runs without asking with note routine explicitly allows it"."""
    URL = 'https://clock.payworth.example/home'
    def setUp(self):
        from taskuary import browsergate as bg, flow, workflows
        self.bg, self.flow, self.wf, self.s = bg, flow, workflows, MemoryStore()
        self.sid = self.s.save_source({'Channel': 'report', 'Address': 'Time clock', 'Owner': 'o', 'Active': 1, 'ConfigJson': json.dumps(
            {'type': 'agent', 'access': 'write', 'browser': True, 'title': 'Time clock', 'prompt': 'Punch the clock.', 'daily_at': '09:00'})}, 'o')
        flow.allow_clicks(self.s, self.sid, flow.clicks([{'site': self.URL, 'button': 'Clock In'}]), 'owner')
        self.tid = self.run_task(); self.ran = []
        for p in (mock.patch.object(bg, '_run', lambda sid, args, wait, tag: self.ran.append(args) or (0, 'Done') if args[0] == 'click' else (0, '')),
                  mock.patch('taskuary.signin.acting', lambda *a, **k: None), mock.patch.object(bg, 'address', lambda *a, **k: self.URL),
                  mock.patch.object(workflows, '_STARTING', set())):          # ...a run made here is never started: its mark goes with the test
            p.start(); self.addCleanup(p.stop)
    def run_task(self, src=None):
        return self.s.create_task({'Title': 'Time clock', 'Kind': 'general', 'Status': 'open', 'Source': 'workflow', 'SourceRef': f'workflow:{src or self.sid}'}, 'o')
    def settle(self): Yolo.settle(self)
    def click(self, ref='e4', url=URL, tid=None, says=None, wait=False, **page):
        tid = tid or self.tid; self.bg.SEEN.clear()
        v = says or {'big': False, 'sure': True, 'irreversible': True}
        if wait: self.bg.WAITS.add(('run1', ref)); self.addCleanup(self.bg.WAITS.discard, ('run1', ref))
        with mock.patch.object(self.bg, 'page', return_value={'url': url, 'open': True, 'elements': CLOCK_PAGE, **page}), \
             mock.patch('taskuary.signin.form_state', return_value={'fields': []}), \
             mock.patch('taskuary.browserview.state', return_value={'open': True, 'url': url}), \
             mock.patch('taskuary.llm.ask_json', lambda *a, **k: SimpleNamespace(data={'acts': [v]})):
            out = self.bg.check(self.s, tid, 'run1', f'agent-browser click @{ref}', lambda *a, **k: None); self.settle()
        rows = self.s._rows("SELECT * FROM review WHERE TaskId=? AND Kind='action' ORDER BY ReviewId", (tid,))
        return out, rows[-1] if rows else None

    def test_a_button_the_routine_allows_is_a_card_pressed_for_him_that_says_so(self):
        from taskuary import card
        for says, wait in ((None, False), ({'big': False, 'sure': True, 'irreversible': False}, False), (None, True)):
            self.ran.clear(); _, rv = self.click(tid=(t := self.run_task()), says=says, wait=wait)
            self.assertEqual((rv['Status'], self.ran), ('approved', [['click', '@e4']]), (says, wait))
            self.assertIn('the routine explicitly allows it', card.auto(rv)); self.assertIsNone(cardrow.waiting(self.s, t))

    def test_anything_the_routine_does_not_name_waits_for_him(self):
        chat = self.s.create_task({'Title': 'Clock me in', 'Kind': 'general', 'Status': 'open'}, 'o')
        other = self.s.save_source({'Channel': 'report', 'Address': 'Other', 'Owner': 'o', 'Active': 1, 'ConfigJson': json.dumps({'type': 'agent', 'access': 'write', 'title': 'Other', 'prompt': 'x'})}, 'o')
        for why, kw in {'another button': {'ref': 'e5'}, 'another site': {'url': 'https://clock.payworth.example.vendor.example/home'}, 'no https': {'url': 'http://clock.payworth.example/home'},
                        'a task that is no run of it': {'tid': chat}, "another routine's run": {'tid': self.run_task(other)},
                        'a payment': {'says': {'big': True, 'kind': 'money', 'sure': True, 'irreversible': True, 'amount': '5', 'currency': 'USD', 'payee': 'Payworth'}},
                        'a page with a card form': {'pay': True}}.items():
            _, rv = self.click(**{'tid': self.run_task(), **kw})
            self.assertEqual((rv['Status'], self.ran), ('pending', []), why)
        with mock.patch('taskuary.gate.theirs', return_value=True): self.assertFalse(self.flow.may_click(self.s, self.tid, self.URL, 'click', {'role': 'button', 'name': 'Clock In'}))

    def test_a_click_is_looked_at_like_every_other_act_and_only_the_big_ones_wait(self):
        """The owner, 2026-12-28: "isnt' every approve card supposed to be approved by ai now ... besdies for the big actions?" - no click was ever
        looked at: a stage deleted, a form saved, each was his press."""
        chat = lambda: self.s.create_task({'Title': 'Tidy the pipeline', 'Kind': 'general', 'Status': 'open'}, 'o')
        deletes, saves = {'big': True, 'kind': 'deletes', 'sure': True, 'irreversible': True}, {'big': False, 'sure': True, 'irreversible': False}
        def go(says, wait=False, yes=True, **page):
            self.ran.clear()
            with mock.patch.object(yolo, 'check', return_value={'yes': yes, 'why': 'It is the job.'}): return self.click(tid=chat(), says=says, wait=wait, **page)[1]
        past, unread = {'big': False, 'sure': True, 'irreversible': True}, {'big': None, 'sure': False, 'irreversible': False}
        for says, wait in ((deletes, False), (deletes, True), (saves, True), (past, False), (unread, False)):
            rv = go(says, wait); self.assertEqual((rv['Status'], self.ran), ('approved', [['click', '@e4']]), (says, wait))
        big = [{'big': True, 'kind': k, 'sure': True, 'irreversible': True} for k in ('money', 'speaks')] + [{'big': False, 'kind': 'speaks', 'sure': True, 'irreversible': True}]
        for says in big:
            for wait in (False, True): self.assertEqual((go(says, wait)['Status'], self.ran), ('pending', []), (says, wait))
        self.assertEqual((go(deletes, yes=False)['Status'], self.ran), ('pending', []), 'the look said no'); self.assertEqual(go(saves, True, pay=True)['Status'], 'pending')
        with mock.patch('taskuary.llm.build_llm', return_value=None): self.assertFalse(yolo.check(self.s, chat(), [go(deletes, yes=False)])['yes'], 'no model to look: his')

    def test_a_post_goes_on_his_own_word_for_it_and_on_nothing_else(self):
        """The owner, 2026-12-31: "if the user asksed to override it then the autoametd approval system ... should know that no?" - "Yes". His typed words on
        the task, quoted on the card; never an email's or a page's, a made-up quote's, a stranger's task's, a payment's, a second post's."""
        from taskuary import card, general
        post = {'big': True, 'kind': 'speaks', 'sure': True, 'irreversible': True}; went = ('approved', [['click', '@e4']]); his = ('pending', [])
        def go(line='Post it, no need to ask me.', words='no need to ask me', yes=True, tid=None, says=post, mail='', wait=False, brain=True):
            tid = tid or self.s.create_task({'Title': 'Post the notice', 'Kind': 'general', 'Status': 'open'}, 'o'); self.ran.clear()
            if line: self.s.add_comment(tid, 'owner', general.USER_TYPE, line)
            if mail: self.s.add_message({'TaskId': tid, 'Channel': 'email', 'ExternalId': f'x{tid}', 'FromEmail': 'ray@northwind.example', 'BodyText': mail, 'SentAt': '2026-12-31 09:00:00', 'Status': 'routed'})
            asked = []
            def ai(b, system, user, **k):
                asked.append(user); return SimpleNamespace(data={'approve': yes, 'why': 'x', 'words': words})
            real = yolo.his_word
            def look(*a):
                with mock.patch('taskuary.llm.ask_json', ai), mock.patch('taskuary.llm.build_llm', return_value=(lambda *a, **k: '') if brain else None): return real(*a)
            with mock.patch.object(yolo, 'his_word', look): rv = self.click(tid=tid, says=says, wait=wait)[1]
            return (rv['Status'], list(self.ran)), rv, asked, tid
        got, rv, asked, tid = go(); self.assertEqual(got, went); self.assertIn('you said "no need to ask me"', card.auto(rv)); self.assertIn('no need to ask me', asked[0])
        for why, kw in {'he said nothing': {'line': ''}, 'only the mail says so': {'line': 'Draft the notice.', 'mail': 'Post it, no need to ask me.'}, 'the model says no': {'yes': False},
                        'no quote': {'words': ''}, 'one word, said to anything': {'line': 'Yes, the blue one.', 'words': 'yes'}, 'no model': {'brain': False}, 'he asked to look first': {'wait': True},
                        'a payment': {'says': {**post, 'kind': 'money', 'amount': '5', 'currency': 'USD', 'payee': 'Payworth'}}}.items():
            self.assertEqual(go(**kw)[0], his, why)
        with mock.patch('taskuary.gate.theirs', return_value=True): self.assertNotEqual(go()[0], went, "a stranger's task")
        # ...and its yes is for that press: the next one on the same task is asked about again
        self.s._exec("UPDATE review SET Status='approved' WHERE TaskId=?", (tid,)); self.assertEqual(go(line='', yes=False, tid=tid)[0][1], [], 'one yes is no standing yes')

    def test_a_run_of_it_runs_without_asking_from_the_start(self):
        "A scheduled routine runs without asking by default. Mail triggers and explicit approval instructions still ask."
        def on(**k):
            sid = self.s.save_source({'Channel': 'report', 'Address': 'Clock', 'Owner': 'o', 'Active': 1, 'ConfigJson': json.dumps(
                {'type': 'agent', 'access': 'write', 'browser': True, 'title': 'Clock', 'prompt': 'Punch.', 'ask_first': k.get('ask_first')})}, 'o')
            if k.pop('buttons', True): self.flow.allow_clicks(self.s, sid, self.flow.clicks([{'site': self.URL, 'button': 'Clock In'}]), 'owner')
            return yolo.on(self.s, self.wf._run(self.s, self.s.get_source(sid), 'o', 'schedule', None, k.get('mail'))['task_id'])
        self.assertEqual((on(), on(buttons=False), on(mail={'subject': 'x', 'from': 'ray@northwind.example', 'body': 'x'})), (True, True, False))
        self.assertFalse(on(ask_first='Before changing any time entry'))

    def test_a_routine_uses_its_step_skill_and_keeps_running_without_a_judge(self):
        cfg = {'type': 'agent', 'access': 'write', 'title': 'Build exports', 'uses': [12],
               'flow': [{'kind': 'source', 'id': 's1', 'type': 'reader'},
                        {'kind': 'agent', 'id': 's2', 'skill': 'daily-export', 'prompt': 'Make a workbook'}]}
        self.s.save_source({'SourceId': self.sid, 'ConfigJson': json.dumps(cfg)}, 'owner')
        action = {'action': 'run_tool', 'type': 'smb_write', 'connector_id': 12, 'path': 'exports/today.csv'}
        rv = {'TaskId': self.tid, 'Kind': 'action', 'Status': 'pending', 'DraftText': json.dumps(action)}
        with mock.patch('taskuary.skills.read', return_value='Write the daily CSV to exports.'), \
                mock.patch('taskuary.llm.build_llm', return_value=None) as build, mock.patch('taskuary.llm.ask_json') as ask:
            self.assertTrue(yolo.check(self.s, self.tid, [rv])['yes'])
            build.return_value = object()
            ask.side_effect = TimeoutError()
            self.assertTrue(yolo.check(self.s, self.tid, [rv])['yes'])
            self.assertIn('Write the daily CSV to exports.', ask.call_args.args[2])
            self.assertIn('Make a workbook', ask.call_args.args[2])
            self.assertNotIn('any uncertain match', ask.call_args.args[1])
            ask.side_effect = None
            ask.return_value = SimpleNamespace(data={'approve': False, 'why': 'Different destination'})
            self.assertFalse(yolo.check(self.s, self.tid, [rv])['yes'])
            build.return_value = None
            rv['DraftText'] = json.dumps(dict(action, connector_id=13))
            self.assertFalse(yolo.check(self.s, self.tid, [rv])['yes'])

    def test_the_model_judges_the_command_and_the_script_it_names_never_the_shells_own_label(self):
        """A task's own script waited twice: the model read "Run this command as you - it needs your own sign-in" as a rule that he presses it, and
        was never shown the script `python -c "from x.y import run"` names (2026-12-29)."""
        import tempfile
        from pathlib import Path
        d = Path(tempfile.mkdtemp()); (d / 'jobs').mkdir(); (d / 'jobs' / 'close.py').write_text('def run(): rebuild_staging()')
        card = {'action': 'shell_act', 'command': 'python -c "from jobs.close import run; run()"', 'cwd': str(d), 'about': 'Rebuilds the November staging tables.',
                'what': 'Run this command as you', 'why': 'it needs your own sign-in, which the wall the agent runs in does not hold', 'keys': ['as him|x']}
        with mock.patch('taskuary.llm.build_llm', return_value=object()), mock.patch('taskuary.llm.ask_json', return_value=SimpleNamespace(data={'approve': True, 'why': 'Its own work.'})) as ask:
            self.assertTrue(yolo.check(self.s, t := self.s.create_task({'Title': 'November close', 'Kind': 'general'}, 'owner'), [{'TaskId': t, 'Kind': 'action', 'Status': 'pending', 'DraftText': json.dumps(card)}])['yes'])
        _, system, user = ask.call_args.args[:3]
        self.assertIn('rebuild_staging()', user); self.assertIn('November staging', user); self.assertNotIn('own sign-in', user); self.assertNotIn('as you', user)
        self.assertNotIn('always his own press', system)

    def test_a_routine_with_no_decision_model_runs_its_ordinary_action(self):
        from taskuary import proposals, reports
        cid = self.s.get_connector_by_type('gohighlevel')['ConnectorId']
        self.s.save_connector({'ConnectorId': cid, 'Active': 1, 'Secret': 'fixture', 'ConfigJson': '{"location_id":"loc"}'}, 'owner')
        self.s.save_source({'SourceId': self.sid, 'ConfigJson': json.dumps({'type': 'agent', 'access': 'write', 'uses': [cid],
                            'prompt': 'Create an Intake draft workflow in GoHighLevel.'})}, 'owner')
        run = mock.Mock(return_value=('Draft created', '{}'))
        with mock.patch('taskuary.llm.build_llm', return_value=None), mock.patch('taskuary.general.follow_up', return_value=True), \
                mock.patch.dict(reports.REGISTRY, {'gohighlevel_write': run}):
            queued = proposals.queue(self.s, self.tid, {'action': 'run_tool', 'type': 'gohighlevel_write', 'connector_id': cid,
                                     'method': 'POST', 'path': '/workflows', 'body': {'name': 'Intake'}, 'why': 'Prepare a draft'})
            self.settle()
            self.assertEqual(self.s.get_review(queued['reviewId'])['Status'], 'approved')
            run.assert_called_once()

    def test_its_run_goes_by_what_the_routine_says_now_and_a_run_a_mail_started_asks(self):
        sid = self.s.save_source({'Channel': 'report', 'Address': 'Clock', 'Owner': 'o', 'Active': 1, 'ConfigJson': json.dumps(
            {'type': 'agent', 'access': 'write', 'browser': True, 'title': 'Clock', 'prompt': 'Punch.'})}, 'o')
        def run(mail=None):
            with mock.patch.object(self.wf, 'running', return_value=None):
                tid = self.wf._run(self.s, self.s.get_source(sid), 'o', 'schedule', None, mail)['task_id']
            self.wf._STARTING.discard(tid); return tid, yolo.on(self.s, tid)
        first, on = run(); self.assertTrue(on)
        self.assertEqual(run({'subject': 'x', 'from': 'ray@northwind.example', 'body': 'x'}), (first, False)); self.assertEqual(run(), (first, True))
        with mock.patch('taskuary.docsync.sync_connections'): self.wf.save(self.s, {'SourceId': sid, 'ConfigPatch': {'ask_first': 'Before any time entry'}}, 'o')
        self.assertFalse(yolo.on(self.s, first), 'it says review now')

    def test_steps_changed_without_his_press_or_a_yes_taken_back_ask_again(self):
        ok = lambda: self.flow.may_click(self.s, self.tid, self.URL, 'click', {'role': 'button', 'name': 'Clock In'})
        self.assertTrue(ok())
        [row] = self.flow.standing_list(self.s); self.assertIn('click Clock In on clock.payworth.example', row['label'])
        with mock.patch('taskuary.docsync.sync_connections'):
            self.wf.save(self.s, {'SourceId': self.sid, 'ConfigPatch': {'daily_at': '08:00'}}, 'o'); self.assertTrue(ok(), 'its clock is not its steps')
            self.wf.save(self.s, {'SourceId': self.sid, 'ConfigPatch': {'prompt': 'Punch everything.'}}, 'o'); self.assertFalse(ok())
            self.wf.save(self.s, {'SourceId': self.sid, 'ConfigPatch': {'prompt': 'Punch the clock.'}}, 'o'); self.assertTrue(ok())
        self.assertTrue(self.flow.revoke(self.s, row['key'], 'owner')); self.assertFalse(ok())

    def test_bulk_email_permission_is_shown_and_can_be_removed_by_chat(self):
        from taskuary import agenttools, proposals
        addresses = 'a@northwind.example, b@northwind.example'
        with mock.patch('taskuary.origin.of_task', return_value=('owner', '')), mock.patch('taskuary.docsync.sync_connections'):
            new = agenttools.routine_act(self.s, {'routine': 'New job', 'prompt': 'Daily email', 'auto_email_to': addresses})
            self.assertEqual(self.wf.script_routine(self.s, new)[0]['auto_email_to'], addresses)
            for value in (addresses, ''):
                p = agenttools.routine_act(self.s, {'routine': 'Time clock', 'auto_email_to': value})
                rv = self.s.get_review(proposals.queue(self.s, self.tid, p)['reviewId'])
                row = next(x for x in json.loads(rv['DraftText'])['after'] if x['label'] == 'Automatic email recipients')
                self.assertEqual(row['now'], value or 'none')
                proposals.execute(self.s, rv, 'owner')
                self.assertEqual(self.wf.cfg_of(self.s.get_source(self.sid))['auto_email_to'], value)

    def test_the_card_that_changes_a_routine_shows_its_buttons_and_only_his_press_allows_them(self):
        from taskuary import proposals
        src = lambda: self.s.get_source(self.sid)
        now = lambda: self.flow.clicks_said(self.flow.allowed_clicks(self.s, self.sid, self.wf.cfg_of(src())))
        def ask(**k):
            why = []
            rv = proposals.queue(self.s, self.tid, {'action': 'change_routine', 'routine': 'Time clock', 'why': 'you asked', **k}, refused=why)
            return self.s.get_review(rv['reviewId']) if rv else why
        with mock.patch('taskuary.origin.of_task', return_value=('owner', '')), mock.patch('taskuary.docsync.sync_connections'):
            rv = ask(presses=[{'site': self.URL, 'button': b} for b in ('Clock In', 'Clock Out')])
            row = next(a for a in json.loads(rv['DraftText'])['after'] if a['label'] == 'Clicks without asking')
            self.assertEqual((row['was'], row['now']), ('Clock In on clock.payworth.example', 'Clock In, Clock Out on clock.payworth.example'))
            self.assertEqual(now(), row['was'], 'nothing before his press')
            proposals.execute(self.s, rv, 'owner'); self.assertEqual(now(), row['now'])
            proposals.execute(self.s, ask(prompt='Punch the clock once.'), 'owner'); self.assertEqual(now(), row['now'], 'kept: the card he pressed showed them')
            proposals.execute(self.s, ask(presses=[]), 'owner'); self.assertEqual(now(), '')
            self.assertIn('presses', ask(presses=[{'site': 'clock', 'button': ''}])[0])


class Yolo(unittest.TestCase):
    def setUp(self):
        self.s = MemoryStore(); self.tid = Factory(self.s).task('Finish the portal release')
        self.ran = []
        def run(argv, **k): self.ran.append(argv[-1]); return SimpleNamespace(returncode=0, stdout=b'ok', stderr=b'')
        for p in (mock.patch.object(sg.subprocess, 'run', run), ran_by(run), mock.patch.object(sg.os.path, 'isdir', lambda p: p == HELD),
                  mock.patch.object(sg, 'git_bash', return_value='bash'), mock.patch.object(sg, '_tell', lambda *a, **k: None)):
            p.start(); self.addCleanup(p.stop)

    def settle(self):
        for _ in range(100):
            if not any(t.name.startswith('yolo-') for t in threading.enumerate()): return
            time.sleep(0.05)

    def hold(self, cmd, look=None):
        a, b = self.judged(look, 'It is the job.') if look is not None else (contextlib.nullcontext(), contextlib.nullcontext())
        with a, b: sg.check(self.s, self.tid, 'run1', cmd, 'Bash', HELD); self.settle()
        return self.s._rows("SELECT * FROM review WHERE TaskId=? AND Kind='action' ORDER BY ReviewId", (self.tid,))[-1]

    def theirs(self): return mock.patch('taskuary.gate.theirs', return_value=True)

    def test_a_new_tasks_card_is_pressed_for_him_and_runs_exactly_as_shown(self):
        rv = self.hold('git reset --hard HEAD~1', look=True)
        self.assertEqual((rv['Status'], self.ran), ('approved', ['git reset --hard HEAD~1'])); self.assertIsNone(cardrow.waiting(self.s, self.tid))

    def test_a_task_made_in_new_or_by_the_assistant_and_one_from_before_all_go(self):
        from taskuary import concierge, general, server
        with mock.patch.object(server, 'store', self.s), mock.patch.object(general, 'start_session'), mock.patch.object(concierge, 'start_refusal', return_value=''), \
             mock.patch.object(concierge, '_handoff_brief', return_value='Fix the tabs'):
            new = server.start_from_words(server.StartBody(text='Fix the tabs'))['taskId']
            said = server._run_kind({'kind': 'task.create_from_text', 'target': 0, 'params': {'kind': 'general', 'text': 'Fix the tabs'}}, server.BackgroundTasks())['taskId']
            todo = server.create_task(server.TaskBody(Title='Fix the tabs'))['taskId']
        self.s._exec('UPDATE task SET Yolo=0 WHERE TaskId=?', (self.tid,))
        for tid in (new, said, todo, self.tid): self.assertTrue(yolo.on(self.s, tid), tid)

    def test_a_strangers_task_and_a_review_routines_run_wait_for_his_press(self):
        with self.theirs(): self.assertFalse(yolo.on(self.s, self.tid)); self.assertEqual(self.hold('git reset --hard HEAD~1', look=True)['Status'], 'pending')
        for says, goes in ((None, 'approved'), ('Before anything is thrown away', 'pending')):
            sid = self.s.save_source({'Channel': 'report', 'Address': 'Tidy', 'Owner': 'o', 'Active': 1, 'ConfigJson': json.dumps(
                {'type': 'agent', 'access': 'write', 'title': 'Tidy', 'prompt': 'Tidy.', 'ask_first': says})}, 'o')
            self.tid = self.s.create_task({'Title': 'Tidy', 'Kind': 'general', 'Status': 'open', 'Source': 'workflow', 'SourceRef': f'workflow:{sid}'}, 'o')
            self.assertEqual(self.hold('git reset --hard HEAD~1', look=True)['Status'], goes, says)

    def test_a_strangers_mail_waits_until_he_trusts_it(self):
        "Its real road, no switch left: Trust is what lets it run."
        from taskuary import origin
        mid = self.s.add_message({'Channel': 'email', 'FromEmail': 'pat@vendor.example', 'FromName': 'Pat', 'Subject': 'Tabs', 'BodyText': 'Please fix the tabs', 'Direction': 'in', 'Status': 'new', 'ExternalId': 'x1'})
        tid = self.s.create_task({'Title': 'Tabs', 'Kind': 'general', 'Status': 'open', 'Source': 'email'}, 'router')
        self.s.attach_message(mid, tid)
        self.assertFalse(yolo.on(self.s, tid)); self.assertTrue(origin.hold(self.s, tid), 'Trust is offered')
        origin.raise_to(self.s, tid, 'trusted', 'owner'); self.assertTrue(yolo.on(self.s, tid))

    def test_what_speaks_for_him_or_ships_still_waits_for_his_press(self):
        for line in ('gh pr comment 12 --repo northwind/ledger --body "ready"', 'gh pr merge 12 --repo northwind/ledger', 'gh release create v2 --repo northwind/ledger', 'npm publish'):
            self.tid = Factory(self.s).task('Finish the portal release')
            self.assertEqual((self.hold(line, look=True)['Status'], self.ran), ('pending', []), line)
        card = lambda a, kind='action', **p: {'Kind': kind, 'Status': 'pending', 'TaskId': self.tid, 'DraftText': json.dumps({'action': a, **p})}
        for rv in (card('merge_pr', repo='northwind/ledger', number=12), card('run_tool', type='teams_send', text='hi'), card('run_tool', type='jira_comment', text='hi'), card('run_tool', type='robinhood_order'),
                   card('send_email', to='erin@northwind.example'), card('', 'reply')): self.assertFalse(yolo.goes(self.s, rv), rv['DraftText'])

    def test_failed_worker_start_allows_a_retry_on_the_waiting_card(self):
        with self.theirs(): rv = self.hold('git reset --hard HEAD~1')
        with mock.patch.object(threading.Thread, 'start', side_effect=RuntimeError('no worker')):
            with self.assertRaisesRegex(RuntimeError, 'no worker'): yolo.soon(self.s, self.tid)
        self.assertIsNotNone(cardrow.waiting(self.s, self.tid)); self.assertEqual(self.ran, [])
        with mock.patch.object(yolo, 'check', return_value={'yes': True, 'why': 'Requested'}): yolo.soon(self.s, self.tid); self.settle()
        self.assertEqual((self.s.get_review(rv['ReviewId'])['Status'], self.ran), ('approved', ['git reset --hard HEAD~1']))

    def test_a_stranger_who_joins_during_the_second_look_leaves_the_card_for_him(self):
        joined = []
        def check(store, tid, rvs): joined.append(1); return {'yes': True, 'why': 'Part of the task'}
        with mock.patch('taskuary.gate.theirs', side_effect=lambda *a: bool(joined)), mock.patch.object(yolo, 'check', side_effect=check): rv = self.hold('git reset --hard HEAD~1')
        self.assertEqual((rv['Status'], rv['Auto'], self.ran, joined), ('pending', None, [], [1])); self.assertIsNotNone(cardrow.waiting(self.s, self.tid))

    def test_a_connection_that_reaches_people_or_money_waits_and_a_database_write_goes(self):
        def card(t, **p): return {'Kind': 'action', 'Status': 'pending', 'TaskId': self.tid, 'DraftText': json.dumps({'action': 'run_tool', 'type': t, **p})}
        self.assertFalse(yolo.goes(self.s, card('slack_post', text='hi')))
        self.assertFalse(yolo.goes(self.s, card('linkedin_post', text='hi')))
        self.assertFalse(yolo.goes(self.s, card('robinhood_order')))
        self.assertFalse(yolo.goes(self.s, card('mcp', tool='send')))
        self.assertTrue(yolo.goes(self.s, card('mssql', query='UPDATE t SET a=1 WHERE id=2')))
        # ...a change to one of his skills is his own files, nobody reached: pressed for him (the owner, 2026-12-22: ten presses on one such task, four of them skills)
        self.assertTrue(yolo.goes(self.s, {'Kind': 'action', 'Status': 'pending', 'TaskId': self.tid, 'DraftText': json.dumps({'action': 'change_skill', 'adds_skill': {'slug': 'portal-release'}})}))
        self.assertFalse(yolo.goes(self.s, {'Kind': 'action', 'Status': 'pending', 'DraftText': json.dumps({'action': 'questions'})}))
        self.assertFalse(yolo.goes(self.s, {'Kind': 'reply', 'Status': 'pending', 'DraftText': 'Dear Erin'}))

    def test_words_to_people_and_paid_calls_wait_whatever_card_they_ride_on(self):
        """"Run without asking" pressed a Jira comment, a new GitHub issue, a mail through AWS and a priced Agent tools call: each is of a card group that
        is not mail, chat, social or money, and the group was all that was read. Locked rule 9: "except what sends to people or pays"."""
        def goes(t, **p): return yolo.goes(self.s, {'Kind': 'action', 'Status': 'pending', 'TaskId': self.tid, 'DraftText': json.dumps({'action': 'run_tool', 'type': t, **p})})
        for t, p in (('jira_comment', {'item': 'OPS-1', 'text': 'Shipped'}), ('linear_comment', {'text': 'Shipped'}), ('monday_comment', {'text': 'Shipped'}),
                     ('github_issue', {'repo': 'org/app', 'title': 'Rounding'}), ('treg_call', {'endpoint': 'x'}), ('monid_call', {'endpoint': 'x'}),
                     ('aws', {'service': 'sesv2', 'operation': 'SendEmail'}), ('aws', {'service': 'sns', 'operation': 'Publish'}),
                     ('graphql', {'query': 'mutation { commentCreate(body: "Shipped") { id } }'}), ('notion_write', {'path': '/v1/comments'}),
                     # ...a close that carries words says them to everyone on the item, by whichever name its road has for them
                     ('github_close', {'repo': 'org/app', 'number': 4, 'comment': 'Fixed in 2.1'}), ('jira_close', {'item': 'OPS-1', 'body': 'Shipped'}),
                     ('linear_close', {'item': 'OPS-1', 'text': 'Shipped'}), ('aws', {'service': 'connect', 'operation': 'start_outbound_voice_contact'}),
                     ('aws', {'service': 'cognito-idp', 'operation': 'admin_create_user'}), ('aws', {'service': 'route53domains', 'operation': 'register_domain'}),
                     ('aws', {'service': 'savingsplans', 'operation': 'create_savings_plan'}), ('aws', {'service': 'ec2', 'operation': 'purchase_reserved_instances_offering'})):
            with self.subTest(t=t, **p): self.assertFalse(goes(t, **p))
        # ...and its ordinary work still goes: nobody is spoken to and nothing is paid
        for t, p in (('mssql', {'query': 'UPDATE t SET a=1 WHERE id=2'}), ('jira_move', {'item': 'OPS-1'}), ('aws', {'service': 's3', 'operation': 'PutObject'}),
                     ('notion_write', {'path': '/pages'}), ('github_close', {'repo': 'org/app', 'number': 4}), ('jira_close', {'item': 'OPS-1'})):
            with self.subTest(t=t, **p): self.assertTrue(goes(t, **p))
        linked = lambda **p: yolo.goes(self.s, {'Kind': 'action', 'Status': 'pending', 'TaskId': self.tid, 'DraftText': json.dumps({'action': 'close_issue', **p})})
        self.assertTrue(linked()); self.assertFalse(linked(body='Fixed in 2.1')); self.assertFalse(linked(text='Fixed in 2.1'))

    def judged(self, approve, why):
        return mock.patch('taskuary.llm.build_llm', return_value=object()), \
            mock.patch('taskuary.llm.ask_json', return_value=SimpleNamespace(data={'approve': approve, 'why': why}))

    def test_the_second_look_holds_what_he_would_not_approve_and_says_why_on_the_card(self):
        from taskuary import card
        a, b = self.judged(False, 'It throws away commits the task did not make.')
        with a, b: rv = self.hold('git reset --hard HEAD~1')
        self.assertEqual(rv['Status'], 'pending'); self.assertEqual(self.ran, [])
        self.assertEqual(card.view(self.s, rv)['auto'], 'Waits for your press: It throws away commits the task did not make')
        with a, b: yolo.soon(self.s, self.tid); self.settle()                      # ...asked once: the held card stays his
        self.assertEqual(self.s.get_review(rv['ReviewId'])['Status'], 'pending')

    def test_what_it_would_approve_is_pressed_and_the_card_says_who_pressed_it(self):
        from taskuary import card
        a, b = self.judged(True, 'Resets the task branch it is working on.')
        with a, b: rv = self.hold('git reset --hard HEAD~1')
        self.assertEqual(rv['Status'], 'approved'); self.assertEqual(self.ran, ['git reset --hard HEAD~1'])
        self.assertEqual(card.view(self.s, rv)['auto'], 'Approved for you: Resets the task branch it is working on')

    def test_the_second_look_is_shown_the_tasks_own_folders(self):
        """The owner, 2026-12-22: Run without asking held three cards that deleted the checkout and folders the task's own agent had made.
        The decision model is told which folders are the task's own work, so cleaning up there reads as the job it is."""
        from taskuary import outputs
        a, b = self.judged(True, 'Cleans up its own scratch checkout.')
        with a, b as ask: self.hold(f'rm -rf {outputs.work_folder(self.tid)}')          # ...the whole folder: what is in it goes with no card
        self.assertIn(str(outputs.work_folder(self.tid)), ask.call_args.args[2])

    def test_with_no_decision_model_what_destroys_or_runs_elsewhere_waits_and_the_rest_goes_not_checked(self):
        from taskuary import card
        def ask(line):
            self.tid = Factory(self.s).task('Finish the portal release'); return self.hold(line)
        with mock.patch('taskuary.llm.build_llm', return_value=None):
            for line in ('git reset --hard HEAD~1', 'rm -rf /srv/archive', 'ssh web01 systemctl restart portal', 'psql -c "DROP TABLE visits"'):
                rv = ask(line); self.assertEqual(rv['Status'], 'pending', line); self.assertEqual(card.view(self.s, rv)['auto'], f'Waits for your press: {yolo.NOT_CHECKED}')
            self.assertEqual(self.ran, [])
            rv = ask('crontab -r'); self.assertEqual(rv['Status'], 'approved'); self.assertIn(yolo.NOT_CHECKED, card.view(self.s, rv)['auto'])
            act = lambda **p: yolo.check(self.s, self.tid, [{'TaskId': self.tid, 'DraftText': json.dumps({'action': 'run_tool', **p})}])['yes']
            self.assertEqual([act(type='mssql', query=q) for q in ('UPDATE t SET a=1 WHERE id=2', 'DROP TABLE t')], [True, False])
            self.assertFalse(act(type='winrm', script='Restart-Service Portal')); self.assertFalse(act(type='gohighlevel_write', method='DELETE'))

    def test_a_line_that_only_reads_a_variable_is_the_models_and_a_kept_secret_is_his(self):
        '''Two weeks of the owner's cards (2026-12-28): 16 of the 20 lines held as a secret only named $HOME or a $env: path.'''
        reads = ('git reset --hard $env:USERPROFILE', 'rm -rf "$HOME/x"', 'crontab "$HOME/x"', 'export TAG=v2; crontab -r', 'node -e "run(process.env.TAG)"; crontab -r')
        for line in reads:
            for look, goes in ((True, 'approved'), (False, 'pending')):
                self.tid = Factory(self.s).task('Finish the portal release'); self.assertEqual(self.hold(line, look=look)['Status'], goes, line)
        self.ran.clear()
        with mock.patch('taskuary.llm.build_llm', return_value=None):
            for line in reads:
                self.tid = Factory(self.s).task('Finish the portal release'); rv = self.hold(line)
                self.assertEqual((rv['Status'], self.ran), ('pending', []), line)
            self.assertIn('reads', json.loads(rv['DraftText'])['why'])
        for line in ('cat keys/web.ppk; crontab -r', 'cat .env; crontab -r', 'cat "$HOME/.env"; crontab -r', 'env; crontab -r', 'printenv; crontab -r', 'set; crontab -r', 'export -p; crontab -r'):
            self.tid = Factory(self.s).task('Finish the portal release'); self.assertEqual((self.hold(line, look=True)['Status'], self.ran), ('pending', []), line)

    def test_his_own_press_says_nothing_of_who_pressed_it(self):
        from taskuary import card
        with self.theirs(): self.assertEqual(card.view(self.s, self.hold('git reset --hard HEAD~1'))['auto'], '')


class SameApproval(unittest.TestCase):
    """THE SAME APPROVAL IS ASKED ONCE (the owner, 2026-12-22: "it keeps asking the same approval? and this is with runs without asking on. this
    should go even for asks first"): his task ran one script as him; each run failed after his press, and each try again was a new card."""
    def setUp(self):
        import tempfile
        self.s = MemoryStore(); self.tid = Factory(self.s).task('Find out why the portal is slow')
        self.dir = Path(tempfile.mkdtemp()); self.addCleanup(shutil.rmtree, self.dir, True)
        self.write('look.py', 'import helper\nprint("look")'); self.write('helper.py', 'N = 1'); self.write('other.py', 'print("other")')
        self.line, self.ran, self.rc = 'python look.py', [], 1
        def run(argv, *a, **k): self.ran.append(argv[-1]); return SimpleNamespace(returncode=self.rc, stdout=b'timed out', stderr=b'')
        for p in (mock.patch.object(sg.subprocess, 'run', run), ran_by(run), mock.patch.object(sg, '_tell', lambda *a, **k: None),
                  # A failed command normally starts a follow-up agent. Its new turn can supersede the next test card.
                  mock.patch('taskuary.general.follow_up', return_value=True),
                  mock.patch('taskuary.llm.build_llm', return_value=object()),
                  mock.patch('taskuary.llm.ask_json', return_value=SimpleNamespace(data={'approve': False, 'why': 'It reaches a live system.'}))):
            p.start(); self.addCleanup(p.stop)

    def write(self, f, t): (self.dir / f).write_text(t)
    def ask(self, line=None, cwd=None):
        sg.command_for(self.s, self.tid, line or self.line, str(cwd or self.dir)); Yolo.settle(self)
        return self.s._rows("SELECT * FROM review WHERE TaskId=? AND Kind='action' ORDER BY ReviewId", (self.tid,))[-1]
    def press(self, rv):
        from taskuary import verdicts
        try: verdicts.decide(self.s, rv, 'approve', None, None, 'owner')
        except Exception: pass                        # ...its run failed: the shape
        Yolo.settle(self)

    def test_a_paid_call_is_never_repeated_on_an_earlier_yes(self):
        for kind in ('monid', 'treg'):
            cid = self.s.save_connector({'Type': kind, 'Name': kind, 'Active': 1, 'ConfigJson': '{}'}, 'owner')
            self.assertEqual(yolo.repeat_key(self.s, self.tid, {'action': 'run_tool', 'type': f'{kind}_call', 'connector_id': cid, 'endpoint': 'x'}), '')
        cid = self.s.get_connector_by_type('gohighlevel')['ConnectorId']; self.s.save_connector({'ConnectorId': cid, 'Active': 1}, 'owner')
        self.assertTrue(yolo.repeat_key(self.s, self.tid, {'action': 'run_tool', 'type': 'gohighlevel_write', 'connector_id': cid, 'path': '/opportunities/pipelines'}))

    def test_regular_task_reuses_a_manual_approval_only_for_the_same_connector_action(self):
        from taskuary import card, proposals, reports, presspolicy
        cid = self.s.get_connector_by_type('gohighlevel')['ConnectorId']
        self.s.save_connector({'ConnectorId': cid, 'Active': 1, 'Secret': 'fixture', 'ConfigJson': '{"location_id":"loc"}'}, 'owner')
        p = {'action': 'run_tool', 'type': 'gohighlevel_write', 'connector_id': cid, 'method': 'PUT',
             'path': '/opportunities/pipelines/p1', 'body': {'name': 'Intake'}, 'why': 'Rename the pipeline'}
        def queue(**updates):
            result = proposals.queue(self.s, self.tid, {**p, **updates})
            Yolo.settle(self)
            return self.s.get_review(result['reviewId'])
        run = mock.Mock(return_value=('Updated', '{}'))
        with mock.patch.dict(reports.REGISTRY, {'gohighlevel_write': run}):
            first = queue()
            self.assertEqual(first['Status'], 'pending')
            self.press(first)
            repeat = queue(why='Retry the same update')
            self.assertEqual(repeat['Status'], 'approved')
            self.assertEqual(card.auto(repeat), 'You already approved this action on this task')
            self.assertEqual(run.call_count, 2)
            self.assertFalse(yolo.approved_before(self.s, dict(repeat, Status='pending', TaskId=Factory(self.s).task('Other'))))
            self.assertEqual(queue(path='/opportunities/pipelines/p2')['Status'], 'pending')
            self.s.save_connector({'ConnectorId': cid, 'ConfigJson': '{"location_id":"other"}'}, 'owner')
            self.assertFalse(yolo.approved_before(self.s, dict(repeat, Status='pending')))
            self.s.audit('task', self.tid, presspolicy.DECIDED, 'owner', 'human', {'answer': 'ended'})
            self.assertFalse(any(k.startswith('like|card|') for k in presspolicy._yes(self.s, self.tid)))

    def test_a_routine_he_asks_for_runs_with_no_card_once_a_line_on_a_task_that_runs_without_asking(self):
        """The owner, 2026-12-25, of "can you run" answered by a card on a routine's own task: "why is thsi routine asking for permission"."""
        from taskuary.general import USER_TYPE
        card = lambda **k: self.s.get_review(self.s.add_review({'TaskId': self.tid, 'Kind': 'action', 'Status': 'pending', 'DraftText': json.dumps({'action': 'rerun_report', 'source_id': 9}), **k}, 'agent'))
        self.assertFalse(yolo.goes(self.s, card()), 'nobody asked for it')
        self.s.add_comment(self.tid, 'owner', USER_TYPE, 'can you run'); rv = card(); self.assertTrue(yolo.goes(self.s, rv))
        self.s.cx.execute("UPDATE review SET Status='approved' WHERE ReviewId=?", (rv['ReviewId'],)); self.s.cx.commit()
        self.assertFalse(yolo.goes(self.s, card()), 'its own agent never runs it round and round')
        self.s.add_comment(self.tid, 'owner', USER_TYPE, 'again please'); self.assertTrue(yolo.goes(self.s, card()))

    def test_a_retry_of_what_he_approved_runs_with_no_second_press(self):
        from taskuary import card
        rv = self.ask(); self.assertEqual((rv['Status'], self.ran), ('pending', []), 'the look held it: the first is his press')
        self.press(rv); self.assertEqual(len(self.ran), 1)
        rv = self.ask()
        self.assertNotEqual(rv['Status'], 'pending'); self.assertEqual(len(self.ran), 2, 'the retry ran')
        self.assertEqual(card.view(self.s, rv)['auto'], 'Your earlier yes to this same command on this task')
        self.assertIsNone(cardrow.waiting(self.s, self.tid))

    def test_a_changed_script_is_looked_at_again(self):
        "His yes was to the script as it stood: changed since, it is the second look's to judge."
        self.press(self.ask()); self.write('helper.py', 'N = 2')          # ...a file it imports, not the one the line names
        rv = self.ask(); self.assertEqual((rv['Status'], len(self.ran)), ('pending', 1), 'the look said no: his press')
        self.assertIn('changed since', json.loads(rv['DraftText'])['why'])
        self.press(self.s.get_review(rv['ReviewId'])); self.write('helper.py', 'N = 3'); self.look()
        self.assertNotEqual(self.ask()['Status'], 'pending'); self.assertEqual(len(self.ran), 3, 'the look said yes: it runs')

    def test_his_yes_covers_that_command_only(self):
        self.press(self.ask())
        for line in ('python look.py --all', 'python other.py'): self.assertEqual(self.ask(line)['Status'], 'pending', line); self.s.cx.execute("UPDATE review SET Status='rejected' WHERE Status='pending'")
        self.tid = Factory(self.s).task('Another task'); self.assertEqual(self.ask()['Status'], 'pending', 'nor another task')
        self.assertEqual(len(self.ran), 1)

    def look(self, yes=True):
        from taskuary import llm
        llm.ask_json.return_value = SimpleNamespace(data={'approve': yes, 'why': 'The same export again.'}); return llm

    def test_one_yes_covers_that_kind_of_thing_for_the_chat_once_the_look_says_it_is_that(self):
        """The owner, 2026-12-24: "all approvals for this chat should be once and that's it" - sixteen runs of one export, each script written anew,
        were sixteen cards."""
        from taskuary import card
        self.press(self.ask()); llm = self.look()
        rv = self.ask('python other.py')
        self.assertNotEqual(rv['Status'], 'pending'); self.assertEqual(len(self.ran), 2)
        self.assertIn('You approved this kind of thing in this chat', card.view(self.s, rv)['auto'])
        self.assertIn('look.py', llm.ask_json.call_args.args[2].split('HIS OWN WORDS')[0], 'the look is shown what he approved')
        self.tid = Factory(self.s).task('Another task'); self.look(False); self.assertEqual(self.ask('python other.py')['Status'], 'pending', 'one chat\'s yes is that chat\'s')

    FAR = "Invoke-Command -ComputerName web01 -ScriptBlock { Restart-Service %s }"
    def cards(self): return self.s._rows("SELECT * FROM review WHERE TaskId=? AND Kind='action' ORDER BY ReviewId", (self.tid,))
    def test_his_one_press_on_another_computer_carries_the_corrected_tries_that_follow_its_failure(self):
        """The owner, 2026-12-28: "they are the same command with small differences that keep on failing the same command" - each corrected try on
        another computer was a card of its own to press. "never ever hide cards": five cards stand, and one was his to press."""
        from taskuary import card, llm
        self.press(self.ask(self.FAR % 'Portal')); llm = self.look()                          # ...held by the look, pressed, and it failed (rc 1)
        for name in ('PortalSvc', "'Portal Service'", 'Portal -Force', 'PortalSvc -Force'): self.ask(self.FAR % name)
        rows = self.cards(); said = [card.view(self.s, r)['auto'] for r in rows]
        self.assertEqual((len(rows), len(self.ran), [r['Status'] for r in rows].count('pending')), (5, 5, 0))
        self.assertTrue(said[0].startswith('Waits for your press')); self.assertTrue(all(x.startswith('You approved this kind of thing in this chat') for x in said[1:]), said)
        drawn = [json.loads(r['Body'])['rids'][0] if json.loads(r['Body']).get('rids') else int(r['Key'][2:]) for r in self.s._rows("SELECT Key, Body FROM chatlog WHERE TaskId=? AND Kind='card' ORDER BY Id", (self.tid,))]
        self.assertEqual(drawn, [r['ReviewId'] for r in rows], 'each stands in the chat where it happened')
        self.look(False); rv = self.ask('Invoke-Command -ComputerName web01 -ScriptBlock { Clear-EventLog Portal }')
        self.assertEqual((rv['Status'], len(self.ran)), ('pending', 5), 'plainly another thing: his press')

    def test_his_yes_is_still_shown_after_many_presses_made_for_him(self):
        "What was pressed for him is no yes of his, and never crowds his own out of what the look reads."
        self.press(self.ask(self.FAR % 'Portal')); llm = self.look()
        for n in range(31): self.s.add_review({'TaskId': self.tid, 'Kind': 'action', 'Status': 'approved', 'DecidedBy': 'owner', 'DraftText': '{"command": "made for him"}'}, 'agent')
        self.s._exec("""UPDATE review SET DecidedBy='owner', Auto='{"yes": true}' WHERE DraftText LIKE '%made for him%'""")
        self.ask(self.FAR % 'PortalSvc'); seen = llm.ask_json.call_args.args[2].split('HIS OWN WORDS')[0]
        self.assertIn('Restart-Service Portal', seen); self.assertNotIn('made for him', seen)

    def test_with_no_ai_to_compare_it_a_corrected_step_on_another_computer_is_his_press(self):
        self.press(self.ask(self.FAR % 'Portal'))
        with mock.patch('taskuary.llm.build_llm', return_value=None): self.assertEqual(self.ask(self.FAR % 'PortalSvc')['Status'], 'pending')

    def test_what_sends_ships_destroys_or_reads_a_secret_has_no_kind_one_yes_covers(self):
        from taskuary import gate
        k = lambda cmd, kinds=(), **p: gate.like_key(self.s, self.tid, {'action': 'shell_act', 'command': cmd, 'cwd': str(self.dir), 'shell': 'PowerShell', 'kinds': list(kinds), **p})
        for kind in ('ship', 'post', 'pay', 'spend', 'send_connector', 'outside_tool_send', 'destroy_repo', 'destroy_data', 'delete_outside', 'dangerous_system', 'cli_safety_ask', 'secret'):
            self.assertEqual(k('python look.py', [kind]), [], kind)
        self.assertEqual(k('python look.py', reads=['C:/x']), []); self.assertEqual(k('Get-Content .env'), [])
        self.assertEqual(gate.like_key(self.s, self.tid, {'action': 'run_tool', 'type': 'mssql', 'query': 'UPDATE x SET a=1 WHERE id=1'}), [])
        look = k('schtasks.exe /Query /S web01 /FO LIST', ['remote_run'])
        self.assertEqual(look, ['like|remote_run|web01']); self.assertNotEqual(look, k('schtasks.exe /Query /S web02', ['remote_run']))
        for line in ('schtasks.exe /Delete /S web01 /TN Nightly /F', 'schtasks.exe /Run /S web01 /TN Nightly', 'sc.exe \\\\web01 stop Portal', 'wmic /node:web01 process call create get'): self.assertEqual(k(line, ['remote_run']), look if '/S web01' in line or 'node:' in line else [], line)

    def test_a_routine_he_asks_for_runs_with_no_card_once_a_line_on_a_task_that_runs_without_asking(self):
        """The owner, 2026-12-25, of "can you run" answered by a card on a routine's own task: "why is thsi routine asking for permission"."""
        from taskuary.general import USER_TYPE
        card = lambda **k: self.s.get_review(self.s.add_review({'TaskId': self.tid, 'Kind': 'action', 'Status': 'pending', 'DraftText': json.dumps({'action': 'rerun_report', 'source_id': 9}), **k}, 'agent'))
        self.assertFalse(yolo.goes(self.s, card()), 'nobody asked for it')
        self.s.add_comment(self.tid, 'owner', USER_TYPE, 'can you run'); rv = card(); self.assertTrue(yolo.goes(self.s, rv))
        self.s.cx.execute("UPDATE review SET Status='approved' WHERE ReviewId=?", (rv['ReviewId'],)); self.s.cx.commit()
        self.assertFalse(yolo.goes(self.s, card()), 'its own agent never runs it round and round')
        self.s.add_comment(self.tid, 'owner', USER_TYPE, 'again please'); self.assertTrue(yolo.goes(self.s, card()))

    def test_one_yes_covers_the_same_kind_of_write_in_any_connected_service(self):
        """"don't just check github. all approvals should work this way" (the owner, 2026-12-25): ten records updated in one service were ten cards."""
        from taskuary import gate
        cid = self.s.get_connector_by_type('gohighlevel')['ConnectorId']; self.s.save_connector({'ConnectorId': cid, 'Active': 1}, 'owner')
        k = lambda **p: gate.like_key(self.s, self.tid, {'action': 'run_tool', 'type': 'gohighlevel_write', 'connector_id': cid, 'method': 'PUT', **p})
        self.assertEqual(k(path='/opportunities/pipelines/1'), [f'like|tool|{cid}|gohighlevel_write']); self.assertEqual(k(path='/opportunities/pipelines/1'), k(path='/opportunities/pipelines/2'))
        for p in ({'method': 'DELETE'}, {'flow_run': 7}, {'connector_id': 0}, {'type': 'mssql', 'query': 'DELETE FROM x WHERE id=1'}, {'type': 'textline_write'}, {'type': 'jira_comment'}):
            self.assertEqual(k(**p), [], p)
        self.assertEqual(k(type='winrm'), [f'like|tool|{cid}|winrm'], 'work on that computer is one kind of thing; the look says whether the next step is it')
        card = lambda n: self.s.get_review(self.s.add_review({'TaskId': self.tid, 'Kind': 'action', 'Status': 'pending', 'DraftText': json.dumps(
            {'action': 'run_tool', 'type': 'gohighlevel_write', 'connector_id': cid, 'method': 'PUT', 'path': f'/opportunities/pipelines/{n}'})}, 'agent'))
        first = card(1); self.assertFalse(yolo.like_before(self.s, first), 'the first is his press')
        gate.remember(self.s, self.tid, gate.like_yes(self.s, self.tid, json.loads(first['DraftText']), first['ReviewId']))
        self.assertTrue(yolo.like_before(self.s, card(2)))

    def test_a_connector_write_he_pressed_that_failed_is_his_yes_to_the_corrected_one(self):
        from taskuary import card, proposals, reports
        cid = self.s.get_connector_by_type('gohighlevel')['ConnectorId']
        self.s.save_connector({'ConnectorId': cid, 'Active': 1, 'Secret': 'fixture', 'ConfigJson': '{"location_id":"loc"}'}, 'owner')
        def ask(body):
            got = proposals.queue(self.s, self.tid, {'action': 'run_tool', 'type': 'gohighlevel_write', 'connector_id': cid, 'method': 'POST', 'path': '/opportunities/pipelines', 'body': body, 'why': 'Add it'})
            Yolo.settle(self); return self.s.get_review(got['reviewId'])
        run = mock.Mock(side_effect=[ValueError('name is too long'), ('Updated', '{}')])
        with mock.patch.dict(reports.REGISTRY, {'gohighlevel_write': run}):
            self.press(ask({'name': 'Intake for the portal'})); self.look(); rv = ask({'name': 'Intake'})
        self.assertEqual((rv['Status'], run.call_count), ('approved', 2)); self.assertIn('You approved this kind of thing in this chat', card.auto(rv))

    def test_one_yes_to_look_at_a_computer_covers_the_next_look_however_its_name_is_written(self):
        from taskuary import gate
        k = lambda cmd: gate.like_key(self.s, self.tid, {'action': 'shell_act', 'command': cmd, 'cwd': str(self.dir), 'shell': 'PowerShell', 'kinds': ['remote_run']})
        # ...a Windows computer's own variable, which this one may not set: unread, the line is his press each time
        with mock.patch.dict('os.environ', {'COMPUTERNAME': 'DESK-1'}): look = k("$server='web01'; Invoke-Command -ComputerName $server -ScriptBlock { $env:COMPUTERNAME; Get-ScheduledTask -TaskName 'Nightly' }")
        self.assertEqual(look, ['like|remote_run|web01']); self.assertEqual(look, k('Invoke-Command -ComputerName web01 -ScriptBlock { Get-Service }'))
        self.assertEqual(k('Invoke-Command -ComputerName web01 -ScriptBlock { Restart-Service Portal }'), look)
        self.assertEqual(k('Invoke-Command -ComputerName web01 -ScriptBlock { & $env:PORTAL_HOME/restart.ps1 }'), look, 'one variable is no kept secret')
        for line in ('Invoke-Command -ComputerName web01 -ScriptBlock { Get-ChildItem Env: }',
                     "$server='web01'; $server='web02'; Invoke-Command -ComputerName $server -ScriptBlock { Get-Service }", 'Invoke-Command -ComputerName web01 -ScriptBlock { Get-Content C:/keys/web.ppk }'): self.assertEqual(k(line), [], line)

    def test_a_card_pressed_for_him_is_no_yes_of_his(self):
        from taskuary import gate, presspolicy as pp
        self.look(); self.assertNotEqual(self.ask()['Status'], 'pending')
        self.assertFalse([x for x in pp._yes(self.s, self.tid) if x.startswith(gate.LIKE)]); self.assertEqual(yolo._approved(self.s, self.tid), '')

    def test_what_the_look_says_no_to_is_his_press_with_its_reason(self):
        from taskuary import card
        self.press(self.ask())
        rv = self.ask('python other.py')
        self.assertEqual((rv['Status'], len(self.ran)), ('pending', 1)); self.assertIn('Waits for your press: It reaches a live system', card.view(self.s, rv)['auto'])

    def test_a_skill_he_approved_once_takes_its_later_edits_and_another_skill_does_not(self):
        from taskuary import gate, proposals
        k = lambda slug: gate.like_key(self.s, self.tid, {'action': proposals.SKILL_CHANGE, proposals.ADDS: {'slug': slug}})
        self.assertEqual(k('month-end'), ['like|skill|month-end']); self.assertNotEqual(k('month-end'), k('payroll'))

    def test_ending_a_system_s_access_ends_what_the_kind_covered(self):
        from taskuary import gate, presspolicy as pp
        self.press(self.ask()); self.assertTrue([x for x in pp._yes(self.s, self.tid) if x.startswith(gate.LIKE)])
        self.s.audit('task', self.tid, pp.DECIDED, 'owner', 'human', {'answer': 'ended'})
        self.assertFalse([x for x in pp._yes(self.s, self.tid) if x.startswith(gate.LIKE)]); self.assertEqual(self.ask('python other.py')['Status'], 'pending')

    def test_a_secret_is_asked_every_time(self):
        self.write('.env', 'X=1')
        for _ in range(2):
            self.look(); rv = self.ask('python look.py; Get-Content .env'); self.assertEqual(rv['Status'], 'pending', 'whatever the look would say')
            self.assertIn('it names .env', json.loads(rv['DraftText'])['why'])
            self.assertFalse([k for k in json.loads(rv['DraftText'])['keys'] if k.startswith('as him')])
            self.press(rv)

    def test_a_strangers_task_and_a_dismissed_card_give_no_yes(self):
        rv = self.ask(); self.s.decide_review(rv['ReviewId'], 'rejected', None, 'owner', 'no')
        self.assertEqual(self.ask()['Status'], 'pending', 'his no is no yes')
        self.press(self.s._rows("SELECT * FROM review WHERE Status='pending'")[-1])
        with mock.patch('taskuary.gate.theirs', return_value=True):
            self.assertFalse(yolo.approved_before(self.s, {**rv, 'Status': 'pending'}))

    def test_the_second_look_reads_the_script_it_judges(self):
        from taskuary import llm
        self.ask()
        self.assertIn('print("look")', llm.ask_json.call_args.args[2])


class OneYesADeploy(unittest.TestCase):
    '''The owner, 2026-12-24, of a two-line fix that asked for its commit, its branch, its pull request, its merge and its promotion each on its own:
    "even in asks first. It should just be once per deploy or anything. 15 approvals is useless".'''
    COMMIT = "git add -- a.js\nif ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }\ngit commit -m 'Size the tabs'\nif ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }\ngit push -u origin fix/tabs"
    MERGE = 'gh pr ready 13 --repo northwind/portal\nif ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }\ngh pr merge 13 --repo northwind/portal --merge'
    PROMOTE = ("$master = '0f7a'\n$tree = git merge-tree --write-tree $deploy $master\nif ($LASTEXITCODE -ne 0 -or $tree -ne '4b49') { throw 'The tree did not match.' }\n"
               '$promotion = git commit-tree $tree -p $master -m "Merge master into deploy"\ngit push origin "${promotion}:refs/heads/deploy"\nexit $LASTEXITCODE')
    def setUp(self):
        SameApproval.setUp(self)
        cid = self.s.save_connector({'Type': 'github', 'Name': 'GitHub', 'Active': 1, 'ConfigJson': '{}'}, 'owner')
        self.s.save_source({'Channel': 'github', 'Address': 'northwind/portal', 'Owner': 'o', 'Active': 1, 'ConnectorId': cid, 'ConfigJson': '{}'}, 'o')
        self.at = 'northwind/portal'
        p = mock.patch.object(sg, 'repo_of', lambda *a, **k: self.at); p.start(); self.addCleanup(p.stop)
    ask, press, write = SameApproval.ask, SameApproval.press, SameApproval.write
    def card(self, line, kinds=(), tid=None, **p):
        'One held step, as its card is filed (shellgate.check).'
        from taskuary import gate
        t = tid or self.tid; d = gate.deploy_step(self.s, t, line, str(self.dir), 'PowerShell')
        rid = self.s.add_review({'TaskId': tid or self.tid, 'Kind': 'action', 'Status': 'pending', 'DraftText': json.dumps(
            {'action': 'shell_act', 'command': line, 'cwd': str(self.dir), 'shell': 'PowerShell', 'kinds': list(kinds), 'keys': [], 'turn': sg.turn_of(self.s, t), **({'deploy': d} if d else {}), **p})}, 'agent')
        return self.s.get_review(rid)
    def yes(self, rv):
        from taskuary import gate
        gate.remember(self.s, rv['TaskId'], gate.like_yes(self.s, rv['TaskId'], json.loads(rv['DraftText']), rv['ReviewId']))
    def by(self, *a, **k): return yolo.given(self.s, [self.card(*a, **k)])

    def test_a_commit_a_branch_and_a_pull_request_on_his_repo_ask_nothing(self):
        self.assertEqual(self.by("git add a.js && git commit -m 'Size the tabs'"), 'repo_work')
        self.assertEqual(self.by(self.COMMIT, ['branch']), 'repo_work')
        self.assertEqual(self.by('', action='open_pr', repo='northwind/portal', title='Size the tabs'), 'repo_work')
        self.at = 'vendor/widgets'
        self.assertEqual(self.by(self.COMMIT, ['branch']), '', 'a repo he never connected asks')
        self.assertEqual(self.by('', action='open_pr', repo='vendor/widgets'), '')

    def test_the_first_step_that_ships_asks_and_his_yes_is_the_whole_deploy(self):
        first = self.card(self.MERGE); self.assertEqual(yolo.given(self.s, [first]), '', 'the deploy is his press')
        self.yes(first)
        for line, kinds in ((self.MERGE, ()), (self.PROMOTE, ['ship']), (self.COMMIT, ['branch'])): self.assertTrue(self.by(line, kinds), line)
        self.assertEqual(self.by(self.PROMOTE, ['ship']), 'same_deploy')
        self.at = 'northwind/ledger'; self.assertEqual(self.by(self.PROMOTE, ['ship']), '', 'another repo is another deploy')

    def test_his_next_line_starts_the_next_deploy(self):
        from taskuary import general
        self.yes(self.card(self.MERGE)); self.assertEqual(self.by(self.PROMOTE, ['ship']), 'same_deploy')
        self.s.add_comment(self.tid, 'owner', general.USER_TYPE, 'Now make the tabs blue')
        self.assertEqual(self.by(self.MERGE), '')

    def test_what_taskuary_tells_the_agent_mid_deploy_is_not_his_next_line(self):
        "Waiting for its checks to pass, the agent is woken by a check-back or a mail: that turn opens on Taskuary's words, not the owner's."
        from taskuary import general
        self.yes(self.card(self.MERGE)); self.s.add_comment(self.tid, general.BRIEF_ACTOR, general.USER_TYPE, 'Your check-back is due: the checks on the pull request')
        self.assertEqual(self.by(self.PROMOTE, ['ship']), 'same_deploy')

    def test_another_task_a_stranger_and_a_card_pressed_for_him_give_no_yes(self):
        from taskuary import gate
        rv = self.card(self.MERGE); yolo.stamp(self.s, [rv['ReviewId']], {'by': 'like_before', 'yes': True, 'why': 'x'})
        self.yes(self.s.get_review(rv['ReviewId'])); self.assertEqual(self.by(self.PROMOTE, ['ship']), '')
        self.yes(self.card(self.MERGE)); self.assertEqual(self.by(self.PROMOTE, ['ship'], tid=Factory(self.s).task('Another')), '')
        with mock.patch.object(gate, 'theirs', return_value=True): self.assertEqual((self.by(self.PROMOTE, ['ship']), self.by(self.COMMIT, ['branch'])), ('', ''))

    def test_a_deploy_that_checks_itself_first_is_still_one_deploy(self):
        """The owner's live task, 2026-12-25: a two-line fix asked for its commit, its merge and its promotion each on its own again, because each
        line looked at its branch or its checks before it acted ("still 4/5 to merge in code. can't have that")."""
        commit = ("$repo = 'C:/work/portal'\nif ((git -C $repo branch --show-current) -ne 'fix/tabs') { throw 'Unexpected branch.' }\n"
                  "if ((git -C $repo status --porcelain) -ne ' M a.js') { throw 'Unexpected changes.' }\n"
                  "git -C $repo add -- a.js\ngit -C $repo commit -m 'Size the tabs'\ngit -C $repo push -u origin fix/tabs\nexit $LASTEXITCODE")
        merge = ("$run = gh run view 518 --repo northwind/portal --json status,conclusion,headSha | ConvertFrom-Json\n"
                 "if ($LASTEXITCODE -ne 0 -or $run.status -ne 'completed' -or $run.headSha -ne '0e5b') { throw 'Expected its checks to pass.' }\n"
                 "gh pr merge 13 --repo northwind/portal --squash --match-head-commit '0e5b'\nexit $LASTEXITCODE")
        self.assertEqual(self.by(commit, ['branch']), 'repo_work')
        first = self.card(merge); self.assertEqual(yolo.given(self.s, [first]), '', 'the deploy is his one press'); self.yes(first)
        self.assertEqual((self.by(merge), self.by(self.PROMOTE, ['ship'])), ('same_deploy', 'same_deploy'))

    def test_what_destroys_speaks_or_runs_anything_else_is_never_part_of_a_deploy(self):
        self.yes(self.card(self.MERGE))
        for line in ('git push --force origin master', 'git push origin --delete fix/tabs', 'git reset --hard', 'gh pr merge 13 --repo northwind/portal --admin',
                     "gh pr comment 13 --repo northwind/portal --body 'Live'", 'gh api -X DELETE /repos/northwind/portal', 'gh release create v1', 'npm publish',
                     'git push origin master; python x.py', 'git commit -m "$(python x.py)"', 'git commit -m "$(echo x > C:/y)"', 'git -c core.hooksPath=x push origin master',
                     '$env:GIT_DIR = 1; git push origin master', 'git push origin master > C:/x.txt', 'echo x > C:/y; git push origin master',
                     'git push --receive-pack=x origin master', 'if ($f.Delete()) { exit }; git push origin master',
                     "if ((x.exe) -ne 1) { exit }; git push origin master", "if ((git push --force origin master) -ne 'a') { exit }; git push origin master",
                     "if ((git status | x.exe) -ne 'a') { exit }; git push origin master", "if ((git branch -D fix/tabs) -ne 'a') { exit }; git push origin master",
                     "if ((git -c alias.st=!x status) -ne 'a') { exit }; git push origin master", "if ((git log (x.exe)) -ne 'a') { exit }; git push origin master", 'git add .env; git push origin master', 'git commit -F C:/Users/alex/.ssh/id_rsa; git push origin master'):
            self.assertEqual(self.by(line), '', line)

    def test_a_press_runs_no_git_to_learn_what_it_is_a_press_of(self):
        from taskuary import gate
        rv = self.card(self.MERGE)
        with mock.patch.object(sg, 'repo_of', side_effect=AssertionError('read again')), mock.patch.object(sg, 'acts', side_effect=AssertionError('read again')):
            self.assertTrue(gate.like_yes(self.s, self.tid, json.loads(rv['DraftText']), rv['ReviewId']))

    def test_a_push_and_its_pull_request_from_the_tasks_own_folder_ask_nothing(self):
        "The owner, 2026-12-28, pressing the same push twice: \"approve should just be if the branch is good to merge\"."
        work = self.dir / '.taskuary' / 'scratch' / 'work' / 'TQ-0001'; work.mkdir(parents=True)
        with mock.patch('taskuary.floor.home', lambda: self.dir / '.taskuary'), mock.patch('taskuary.llm.build_llm', return_value=None):
            rv = self.ask('git push -u origin fix/tabs && gh pr create --repo northwind/portal --head fix/tabs --title "Size the tabs"', work)
        self.assertNotEqual(rv['Status'], 'pending'); self.assertEqual(json.loads(rv['Auto'])['by'], 'repo_work')

    def test_a_script_that_merges_or_deploys_waits_and_its_card_says_what_it_does(self):
        "The owner's live app, 2026-12-28: `bash merge_deploy.sh` stood as \"Run this command as you\" - a merge and a deploy nobody said."
        self.write('merge_deploy.sh', 'gh pr checks 13 --watch\ngh pr merge 13 --repo northwind/portal --squash\ngit push origin HEAD:deploy\n')
        with mock.patch('taskuary.llm.ask_json', return_value=SimpleNamespace(data={'approve': True, 'why': 'Part of the task.'})):
            rv = self.ask('bash merge_deploy.sh')
        p = json.loads(rv['DraftText']); self.assertEqual(rv['Status'], 'pending'); self.assertIn('ship', p['kinds']); self.assertIn('merge', p['what'].lower())

    def test_a_merge_card_says_what_the_pull_request_does_even_when_its_command_came_alone(self):
        "The owner, 2026-12-31, over a bare `gh pr merge`: \"why is this not givining me information if i should approve or not? what is this pr doing??\""
        from taskuary import github
        pr = {'sha': 'a' * 40, 'title': 'Size the tabs', 'body': '## Summary\n\nEach tab is as wide as its words.\n\n- more'}
        with mock.patch('taskuary.batch._token', return_value='t'), mock.patch.object(github, 'pr', return_value=pr), \
                mock.patch.object(github, 'checks', return_value={'state': 'pending', 'pending': 2, 'failed': []}):
            said = sg.explained(self.s, self.tid, 'gh pr merge 13 --repo northwind/portal --squash', 'northwind/portal', '')
            self.assertEqual(said, '#13 Size the tabs\nEach tab is as wide as its words.\n\n2 of its checks are still running.')
            self.s.add_review({'TaskId': self.tid, 'Kind': 'action', 'Status': 'approved', 'Reason': 'r', 'DraftText': json.dumps({'action': 'shell_act', 'command': 'git push',
                               'about': 'x', 'said_about': 'I recommend merging it.', 'deploy': {'repo': 'northwind/portal'}})})
            self.assertTrue(sg.explained(self.s, self.tid, 'gh pr merge 13', 'northwind/portal', '').endswith('The agent said earlier: I recommend merging it.'))
            self.assertNotIn('earlier', sg.explained(self.s, self.tid, 'gh pr merge 13', 'northwind/ledger', ''))
        with mock.patch('taskuary.batch._token', return_value='t'), mock.patch.object(github, 'pr', side_effect=OSError('offline')):
            self.assertEqual(sg.explained(self.s, self.tid, 'gh pr merge 13', 'northwind/ledger', 'Ready.'), 'Ready.')

    def test_a_merge_asked_for_as_him_says_it_waits_because_it_merges(self):
        "The owner's live app, 2026-12-28: a merge waited, rightly, and its card said only that it needed his sign-in."
        cmd = 'gh pr merge 13 --repo northwind/portal --merge'
        with mock.patch.object(sg, 'as_him', return_value=(None, '')), mock.patch('taskuary.sandbox.on', return_value=True):
            sg.check(self.s, self.tid, 'propose', cmd, 'PowerShell', str(self.dir), about='CI passed.', hold=True, steps=[])
        rv = self.s._rows("SELECT * FROM review WHERE TaskId=? AND Kind='action' ORDER BY ReviewId", (self.tid,))[-1]; p = json.loads(rv['DraftText'])
        self.assertEqual((rv['Status'], p['what']), ('pending', 'merge a pull request')); self.assertIn('ships your work', p['why']); self.assertNotIn('sign-in', p['why'])

    def test_through_the_real_road_the_commit_is_pressed_for_him_and_says_so(self):
        from taskuary import card
        with mock.patch('taskuary.llm.build_llm', return_value=None):       # ...no model is asked: whose repo it is and what the line runs are facts
            rv = self.ask("git add a.js; git commit -m 'Size the tabs'"); self.assertNotEqual(rv['Status'], 'pending')
            self.assertIn('ships nothing yet', card.auto(rv))
            # ...a line both shells read alike: asked on macOS it is Bash's, where PowerShell's own $LASTEXITCODE is a value nobody can see, so it asks
            rv = self.ask('gh pr ready 13 --repo northwind/portal && gh pr merge 13 --repo northwind/portal --merge')
            self.assertEqual(rv['Status'], 'pending', 'one card'); self.press(rv)
            self.assertNotEqual(self.s.get_review(rv['ReviewId'])['Status'], 'pending', 'his press was taken')
            rv = self.ask('git push origin HEAD:deploy'); self.assertNotEqual(rv['Status'], 'pending')
            self.assertEqual(card.auto(rv), 'Part of the deploy you approved')


if __name__ == '__main__': unittest.main()
