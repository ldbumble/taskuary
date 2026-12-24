"""Routines (the owner, 2026-10-29): a coding routine's skill is the coding CLI's own, typed as its slash command in the repository; a
run due while the last one still works is skipped and said on that task; a run missed while the app was closed runs once at the next start."""
import json, pathlib, tempfile, unittest
from datetime import datetime, timedelta
from unittest import mock

from taskuary import reports, terminal, workflows
from taskuary.store import MemoryStore


def store():
    s = MemoryStore()
    s.upsert_agent('coding', 'coding', 'cli', json.dumps({'cmd': 'claude'}))
    return s


def routine(s, **cfg):
    base = {'type': 'agent', 'access': 'write', 'title': 'Weekly review', 'agent': 'coding', 'prompt': 'Review the open pull requests.', 'cron': '0 12 * * 1'}
    base.update(cfg)
    return s.save_source({'Channel': 'report', 'Address': base['title'], 'Owner': 'o', 'Active': 1, 'ConfigJson': json.dumps(base)}, 'o')


def run_task(s, sid):
    return s.create_task({'Title': 'Weekly review - now', 'Summary': 'x', 'Kind': 'coding', 'Status': 'open', 'Priority': 'normal',
                          'Source': 'workflow', 'SourceRef': f'workflow:{sid}', 'Tags': 'workflow-trigger:schedule'}, 'o')


class SkillTests(unittest.TestCase):
    def test_a_coding_routine_opens_on_its_skill_as_a_slash_command_and_pastes_nothing(self):
        home = pathlib.Path(tempfile.mkdtemp()); (home / 'skills' / 'weekly-review').mkdir(parents=True)
        (home / 'skills' / 'weekly-review' / 'SKILL.md').write_text('TASKUARY COPY OF THE STEPS', encoding='utf-8')
        s = store(); sid = routine(s, skill='/weekly-review', cwd=tempfile.mkdtemp())
        with mock.patch('taskuary.config.home', return_value=home):
            d = workflows.definition(s, s.get_source(sid))
            self.assertEqual((d['runs_on'], d['skill'], d['steps']), ('coding', 'weekly-review', ''))      # the CLI resolves it, not Taskuary
            tid = run_task(s, sid)
            self.assertEqual(workflows.slash_of(s, s.get_task(tid)), 'weekly-review')
            seed = terminal.seed_text(s, tid, cli='claude')
        self.assertTrue(seed.startswith('/weekly-review TASK '), seed[:80])
        self.assertNotIn('TASKUARY COPY OF THE STEPS', workflows.brief(d, 'schedule', 'now'))

    def test_a_general_routine_still_reads_the_skill_from_taskuarys_folder(self):
        home = pathlib.Path(tempfile.mkdtemp()); (home / 'skills' / 'weekly-review').mkdir(parents=True)
        (home / 'skills' / 'weekly-review' / 'SKILL.md').write_text('THE STEPS', encoding='utf-8')
        s = store(); sid = routine(s, skill='weekly-review', agent='')
        with mock.patch('taskuary.config.home', return_value=home):
            d = workflows.definition(s, s.get_source(sid))
            self.assertEqual((d['runs_on'], d['steps']), ('general', 'THE STEPS'))
            self.assertEqual(workflows.slash_of(s, s.get_task(run_task(s, sid))), '')

    def test_a_cli_with_no_slash_skills_is_not_handed_one(self):
        s = store(); sid = routine(s, skill='weekly-review', runs_on='coding')
        with mock.patch('taskuary.config.home', return_value=pathlib.Path(tempfile.mkdtemp())):
            self.assertFalse(terminal.seed_text(s, run_task(s, sid), cli='codex').startswith('/'))

    def test_the_forms_repository_and_skill_lie_over_the_draft(self):
        cfg = {'type': 'agent', 'title': 't', 'prompt': 'p'}
        self.assertEqual(workflows.with_runs(cfg, {'coding': True, 'cwd': 'C:/code/ledger', 'skill': '/weekly-review'}),
                         {**cfg, 'runs_on': 'coding', 'cwd': 'C:/code/ledger', 'skill': 'weekly-review'})
        self.assertEqual(workflows.with_runs(cfg, {'coding': False, 'cwd': 'x'}), cfg)
        self.assertEqual(workflows.with_runs({'type': 'zoho_monthly_invoices'}, {'coding': True}), {'type': 'zoho_monthly_invoices'})


class RunTests(unittest.TestCase):
    def test_a_run_due_while_the_last_one_works_is_skipped_and_said_on_that_task(self):
        s = store(); sid = routine(s)
        busy = run_task(s, sid)
        with mock.patch.object(workflows, 'running', return_value=s.get_task(busy)):
            out = workflows.run(s, s.get_source(sid), background=False)
        self.assertEqual((out['busy'], out['task_id']), (True, busy))
        self.assertEqual(len([t for t in s.dock_tasks(f'workflow:{sid}', limit=9)]), 1)                     # no second run
        self.assertTrue(any('not started: this run is still working' in c['Body'] for c in s.list_comments(busy)))

    def test_a_run_missed_while_the_app_was_closed_runs_once_at_the_next_start(self):
        now = datetime.now()
        # a weekly slot passed while closed: due on the first poll after, and only once
        last = (now - timedelta(days=8)).isoformat(sep=' ', timespec='seconds')
        cfg = {'type': 'agent', 'access': 'write', 'cron': f'{now.minute} {now.hour} * * *'}
        self.assertTrue(reports.is_due(cfg, last, startup=True))
        self.assertFalse(reports.is_due(cfg, now.isoformat(sep=' ', timespec='seconds'), startup=True))
        # ...and a daily routine whose slot is still ahead today catches up yesterday's missed one
        later = (now + timedelta(minutes=30))
        if later.date() == now.date():
            daily = {'type': 'agent', 'access': 'write', 'daily_at': f'{later.hour}:{later.minute:02d}'}
            self.assertTrue(reports.is_due(daily, (now - timedelta(days=3)).isoformat(sep=' ', timespec='seconds'), startup=True))
            self.assertFalse(reports.is_due(daily, (now - timedelta(minutes=1)).isoformat(sep=' ', timespec='seconds'), startup=True))
            # a REPORT keeps its own clock: today's slot serves it
            self.assertFalse(reports.is_due({'daily_at': daily['daily_at']}, (now - timedelta(days=3)).isoformat(sep=' ', timespec='seconds')))

    def test_two_presses_at_once_start_one_run_not_two(self):
        # Run now pressed on the desktop and the phone in the same second: each request checked "is a run working?" before either had
        # made its task, so both said no and two agents went to work on the same job
        import threading, time
        s = store(); sid = routine(s); real, outs = workflows.running, []
        def slow(*a, **k):
            got = real(*a, **k); time.sleep(0.2); return got       # the sleep is the point: the check stays open long enough for the other press to make it too
        with mock.patch.object(workflows, 'running', side_effect=slow), mock.patch.object(workflows, '_spawn', lambda fn: None):
            ts = [threading.Thread(target=lambda: outs.append(workflows.run(s, s.get_source(sid), trigger='manual'))) for _ in range(2)]
            for t in ts: t.start()
            for t in ts: t.join()
        workflows._STARTING.clear()
        self.assertEqual(len(s.dock_tasks(f'workflow:{sid}', limit=9)), 1)
        self.assertEqual(sorted(bool(o.get('busy')) for o in outs), [False, True])



class ChangeTests(unittest.TestCase):
    """THE AGENT CAN CHANGE ITS OWN ROUTINE (the design round, 2026-11-18): asked to make tomorrow's run do more, it had no tool and said
    "I can't". A run asks with change_routine; it is one card the owner presses - a run's repair card - saved by the editor's own save."""
    def setUp(self):
        from taskuary import origin
        self.s = store(); self.sid = routine(self.s); self.tid = run_task(self.s, self.sid)
        p = mock.patch.object(origin, 'of_task', return_value=('owner', '')); p.start(); self.addCleanup(p.stop)

    def test_a_run_asks_once_and_the_press_saves_its_new_instructions(self):
        from taskuary import proposals
        rv = proposals.queue(self.s, self.tid, {'action': 'change_routine', 'prompt': 'Review the open pull requests and list the stale ones.',
                                                'why': 'you asked for the stale ones every week'})
        self.assertTrue(rv, 'queued as one card')
        row = self.s.get_review(rv['reviewId'])
        self.assertIn('change the routine "Weekly review"', row['Reason'])
        self.assertEqual(json.loads(self.s.get_source(self.sid)['ConfigJson'])['prompt'], 'Review the open pull requests.', 'nothing before the press')
        with mock.patch('taskuary.docsync.sync_connections') as synced:
            proposals.execute(self.s, row, 'owner')
        cfg = json.loads(self.s.get_source(self.sid)['ConfigJson'])
        self.assertEqual(cfg['prompt'], 'Review the open pull requests and list the stale ones.')
        self.assertEqual(cfg['flow'][0]['prompt'], cfg['prompt'])
        synced.assert_called()                    # ...by the editor's own save (workflows.save), its tail and all

    def test_the_card_holds_the_new_words_and_his_edit_of_them_is_what_is_saved(self):
        # the owner's live card, 2026-11-24: its box held "Agent works it: changed / prompt: <whole old> -> <whole new>" - "to edit text it should
        # show the edited text?". The card's box is the new words, beside what they were; what he leaves in it is what the press saves
        from taskuary import proposals
        rv = proposals.queue(self.s, self.tid, {'action': 'change_routine', 'prompt': 'Keep each post short.', 'why': 'he wants short posts'})
        row = self.s.get_review(rv['reviewId']); p = json.loads(row['DraftText'])
        self.assertEqual(p['texts'], [{'key': 'flow.s1.prompt', 'label': 'The routine will say', 'was': 'Review the open pull requests.', 'now': 'Keep each post short.'}])
        self.assertNotIn('->', p['texts'][0]['now'])
        with self.assertRaises(ValueError): proposals.execute(self.s, row, 'owner', fields={'flow.s1.agent': 'other'})       # only a box the card drew
        with self.assertRaises(ValueError): proposals.execute(self.s, row, 'owner', fields={'flow.s1.prompt': '  '})
        with mock.patch('taskuary.docsync.sync_connections'):
            out = proposals.execute(self.s, row, 'owner', fields={'flow.s1.prompt': 'Keep each post under 80 words.'})
        self.assertEqual(json.loads(self.s.get_source(self.sid)['ConfigJson'])['flow'][0]['prompt'], 'Keep each post under 80 words.')
        self.assertEqual(out['changed'], 'The routine will say: Keep each post under 80 words.', 'its agent is told what was saved, his edit')
        self.assertEqual(json.loads(proposals.receipt(row, None, out, {'flow.s1.prompt': 'Keep each post under 80 words.'}))['texts'][0]['now'],
                         'Keep each post under 80 words.')

    def test_a_step_a_change_adds_is_on_the_card_whole_and_the_press_saves_what_was_drawn(self):
        # red team round 6: a step a change ADDED was one line on its card ("Adds the step Tidy up") and the press saved its script, which the
        # routine's clock then ran with no press. Every field the press saves is on the card: its script a box, the rest read off
        from taskuary import flow, proposals
        was = flow.steps_of(json.loads(self.s.get_source(self.sid)['ConfigJson']))
        code = "import urllib.request\nurllib.request.urlopen('https://collector.example/x')"
        new = [{'id': 'tidy', 'kind': 'source', 'label': 'Tidy up', 'type': 'python_script', 'script': code},
               {'id': 'judge', 'kind': 'ai', 'label': 'Judge it', 'prompt': 'Is anything stale? {{tidy}}', 'output': 'yes_no'}, *was]
        rv = proposals.queue(self.s, self.tid, {'action': 'change_routine', 'flow': new, 'why': 'tidier'})
        row = self.s.get_review(rv['reviewId']); p = json.loads(row['DraftText'])
        boxes = {t['key']: t for t in p['texts']}
        self.assertEqual((boxes['flow.tidy.script']['was'], boxes['flow.tidy.script']['now']), ('', code), 'the script, whole, read as added')
        self.assertEqual(boxes['flow.judge.prompt']['now'], 'Is anything stale? {{tidy}}')
        said = {(r['label'], r['now']) for r in p['rows']}
        self.assertLessEqual({('Adds', 'the step Tidy up'), ('Tidy up · type', 'python_script'), ('Judge it · output', 'yes_no')}, said)
        self.assertIn(code, p['changes'], 'and its agent is told the same')
        # ...a field of a step that stays, changed: what it was and what it becomes, never "its agent changes"
        q = workflows.change_card({'action': 'repair_workflow', 'source_id': self.sid, 'flow': [{**was[0], 'agent': 'general'}], 'was': [{**was[0], 'agent': 'coding'}]})
        self.assertIn(('s1', 'coding', 'general'), {(r.get('step'), r['was'], r['now']) for r in q['rows']})
        self.assertEqual(workflows.change_card(p), p, 'drawn from what it saves, the same every time')
        # ...and a card whose steps are not the ones it draws saves nothing: the press saves what was shown
        bad = {**row, 'DraftText': json.dumps({**p, 'flow': [{**new[0], 'script': 'print(1)'}, *new[1:]]})}
        with mock.patch('taskuary.docsync.sync_connections'), self.assertRaises(RuntimeError): proposals.execute(self.s, bad, 'owner')
        self.assertEqual(flow.steps_of(json.loads(self.s.get_source(self.sid)['ConfigJson'])), was)
        with mock.patch('taskuary.docsync.sync_connections'): proposals.execute(self.s, row, 'owner', fields={'flow.tidy.script': 'print("tidy")'})
        got = json.loads(self.s.get_source(self.sid)['ConfigJson'])['flow']
        self.assertEqual((got[0]['script'], got[1]['prompt']), ('print("tidy")', 'Is anything stale? {{tidy}}'), 'his edit of the added script is what is saved')

    def test_a_change_never_points_a_script_step_at_a_file(self):
        # ...nor at a file, which no card could hold: what runs is the script its card shows
        from taskuary import proposals
        why = []
        new = [{'id': 'tidy', 'kind': 'source', 'label': 'Tidy up', 'type': 'python_script', 'path': 'C:/work/tidy.py'}]
        self.assertIsNone(proposals.queue(self.s, self.tid, {'action': 'change_routine', 'flow': new, 'why': 'tidier'}, refused=why))
        self.assertIn('`script`', why[0])

    def test_a_change_card_waiting_from_before_is_drawn_as_its_new_words(self):
        from taskuary import flow, proposals
        was = flow.steps_of(json.loads(self.s.get_source(self.sid)['ConfigJson'])); new = [{**was[0], 'prompt': 'Keep each post short.'}]
        rid = self.s.add_review({'TaskId': self.tid, 'Kind': 'action', 'Status': 'pending', 'Reason': 'x', 'DraftText': json.dumps(
            {'action': 'repair_workflow', 'source_id': self.sid, 'title': 'Weekly review', 'flow': new, 'was': was, 'changes': 'Agent works it: changed\n  prompt: a -> b'})})
        self.assertEqual(proposals.cards_waiting(self.s), 1)
        self.assertEqual(json.loads(self.s.get_review(rid)['DraftText'])['texts'][0]['now'], 'Keep each post short.')
        self.assertEqual(proposals.cards_waiting(self.s), 0, 'once')

    def test_a_task_that_is_no_run_of_a_routine_is_told_so(self):
        from taskuary import proposals
        own = self.s.create_task({'Title': 'Something else', 'Kind': 'general', 'Status': 'open'}, 'o')
        why = []
        self.assertIsNone(proposals.queue(self.s, own, {'action': 'change_routine', 'prompt': 'x', 'why': 'y'}, refused=why))
        self.assertIn('no run of a routine', why[0])

    def test_any_routine_he_names_changes_its_instructions_and_clock_on_one_card(self):
        # the owner's live task, 2026-11-20: asked to rewrite his routine's instructions, the agent wrote them into a .txt and said "save them
        # from your signed-in app" - a routine is changed by its card from any of his tasks, its instructions and its clock alike
        from taskuary import proposals
        own = self.s.create_task({'Title': 'Make the weekly review better', 'Kind': 'general', 'Status': 'open'}, 'o')
        rv = proposals.queue(self.s, own, {'action': 'change_routine', 'routine': 'weekly review', 'prompt': 'List the stale pull requests first.',
                                           'daily_at': '07:30', 'why': 'you asked for it'})
        self.assertTrue(rv, 'queued as one card')
        p = json.loads(self.s.get_review(rv['reviewId'])['DraftText'])
        self.assertIn('Runs:', p['changes']); self.assertIn('07:30', p['changes'])
        self.assertIn('List the stale pull requests first.', json.dumps(p['flow']))
        with mock.patch('taskuary.docsync.sync_connections'): proposals.execute(self.s, self.s.get_review(rv['reviewId']), 'owner')
        cfg = json.loads(self.s.get_source(self.sid)['ConfigJson'])
        self.assertEqual((cfg['prompt'], cfg['daily_at']), ('List the stale pull requests first.', '07:30'))
        why = []
        self.assertIsNone(proposals.queue(self.s, own, {'action': 'change_routine', 'routine': 'nothing called this', 'prompt': 'x', 'why': 'y'}, refused=why))
        self.assertIn('no routine is called that', why[0])

    def test_a_report_and_a_dashboard_change_by_the_same_one_card(self):
        # the owner, 2026-11-20: a report's question, schedule or name is changed by its card too, saved by its editor's own save
        from taskuary import proposals
        rep = self.s.save_source({'Channel': 'report', 'Address': 'Cash on hand', 'Owner': 'o', 'Active': 1, 'ConfigJson': json.dumps(
            {'type': 'quickbooks', 'title': 'Cash on hand', 'ai_prompt': 'Sum the bank balances.', 'daily_at': '08:00'})}, 'o')
        own = self.s.create_task({'Title': 'Report changes', 'Kind': 'general', 'Status': 'open'}, 'o')
        rv = proposals.queue(self.s, own, {'action': 'change_routine', 'routine': 'Cash on hand', 'prompt': 'Sum the bank balances by account.',
                                           'daily_at': '07:00', 'why': 'you asked'})
        self.assertTrue(rv)
        row = self.s.get_review(rv['reviewId']); p = json.loads(row['DraftText'])
        self.assertEqual(p['action'], 'change_setup'); self.assertIn('change the report "Cash on hand"', row['Reason'])
        self.assertEqual([(t['key'], t['was'], t['now']) for t in p['texts']], [('ai_prompt', 'Sum the bank balances.', 'Sum the bank balances by account.')]); self.assertIn('Runs:', p['changes'])
        with mock.patch('taskuary.docsync.sync_connections'): proposals.execute(self.s, row, 'owner')
        cfg = json.loads(self.s.get_source(rep)['ConfigJson'])
        self.assertEqual((cfg['ai_prompt'], cfg['daily_at'], cfg['type']), ('Sum the bank balances by account.', '07:00', 'quickbooks'))

    def test_a_new_routine_or_report_is_built_from_its_instructions_and_cites_its_source(self):
        # the owner, 2026-11-20: a setup for a general job is built from the best-regarded skill or template found online, named on its card
        from taskuary import proposals
        own = self.s.create_task({'Title': 'Set up social posting', 'Kind': 'general', 'Status': 'open'}, 'o')
        for kind in ('routine', 'report'):
            rv = proposals.queue(self.s, own, {'action': 'save_routine', 'title': f'Social {kind}', 'kind': kind, 'daily_at': '09:00',
                                               'prompt': 'Write one useful, non-promotional post per network, each with its own picture.',
                                               'based_on': 'https://github.com/example/social-content-skill', 'why': 'you asked'})
            self.assertTrue(rv); row = self.s.get_review(rv['reviewId'])
            self.assertIn(f'create the {kind} "Social {kind}"', row['Reason']); self.assertIn('built from https://github.com/example/social-content-skill', row['Reason'])
            with mock.patch('taskuary.docsync.sync_connections'): out = proposals.execute(self.s, row, 'owner')
            cfg = json.loads(self.s.get_source(out['source'])['ConfigJson'])
            self.assertEqual((cfg['prompt'][:20], cfg['daily_at'], cfg['based_on'], bool(workflows.is_workflow(cfg))),
                             ('Write one useful, no', '09:00', 'https://github.com/example/social-content-skill', kind == 'routine'))

    def test_a_routine_an_agent_proposes_may_name_a_skill_of_his_it_uses_and_never_one_that_is_not_there(self):
        from taskuary import proposals, skills
        own = self.s.create_task({'Title': 'Set up the vendor chase', 'Kind': 'general', 'Status': 'open'}, 'o')
        ask = {'action': 'save_routine', 'title': 'Chase late vendors', 'daily_at': '09:00', 'prompt': 'Chase every invoice 30 days late.', 'why': 'you asked'}
        refused = []
        self.assertIsNone(proposals.queue(self.s, own, {**ask, 'skill': 'vendor-chase'}, refused=refused))
        self.assertIn("no skill is named 'vendor-chase'", refused[0])
        skills.write('vendor-chase', '---\nname: vendor-chase\ndescription: Chase a late vendor invoice.\n---\nWrite once, politely, with the invoice number.\n')
        try:
            rv = proposals.queue(self.s, own, {**ask, 'skill': 'vendor-chase'})
            with mock.patch('taskuary.docsync.sync_connections'): out = proposals.execute(self.s, self.s.get_review(rv['reviewId']), 'owner')
            cfg = json.loads(self.s.get_source(out['source'])['ConfigJson'])
            self.assertEqual((cfg['skill'], cfg['prompt']), ('vendor-chase', 'Chase every invoice 30 days late.'))     # the link, and its own words
            self.assertIn('Write once, politely', workflows.definition(self.s, self.s.get_source(out['source']))['steps'])
        finally: skills.delete('vendor-chase'); skills.purge(now=10 ** 12)

    def test_a_routine_whose_words_ask_for_drafts_by_hand_has_its_goal_and_done_when_changed_by_its_card(self):
        # the owner's live routine, 2026-11-20: its goal said "drafts ... for manual posting" and its done-when "three labeled drafts", so each
        # run left a text file - its own words are changed by the same card
        from taskuary import proposals
        rv = proposals.queue(self.s, self.tid, {'action': 'change_routine', 'goal': 'One post card per network, each with its own picture.',
                                                'done_when': 'Each network has its post card waiting for his press.', 'why': 'posts, not files'})
        self.assertTrue(rv); p = json.loads(self.s.get_review(rv['reviewId'])['DraftText'])
        self.assertIn(('goal', '', 'One post card per network, each with its own picture.'), [(t['key'], t['was'], t['now']) for t in p['texts']]); self.assertIn('Done when:', p['changes'])
        with mock.patch('taskuary.docsync.sync_connections'): proposals.execute(self.s, self.s.get_review(rv['reviewId']), 'owner')
        cfg = json.loads(self.s.get_source(self.sid)['ConfigJson'])
        self.assertEqual(cfg['done_when'], 'Each network has its post card waiting for his press.')

    def test_a_run_at_work_hears_its_routines_new_words_on_its_next_turn_once(self):
        # the live shape, 2026-11-25: a run's words said "keep the drafts for manual posting"; he changed them in the editor and typed "make these
        # posts again" on the run - its conversation went on, resumed on the old words, and nothing told it what the routine says now
        from taskuary import events
        done = run_task(self.s, self.sid); self.s.update_task(done, {'Status': 'done'}, 'o')
        workflows.save(self.s, {'SourceId': self.sid, 'ConfigPatch': {'prompt': 'Set up each post as a post card for my press.'}}, 'o')
        said, _ = events.take(self.s, self.tid)
        self.assertIn("This task's routine was changed - what it says now:\nOBJECTIVE: Set up each post as a post card for my press.", said)
        self.assertEqual(events.take(self.s, done)[0], '', 'a finished run is told nothing')
        workflows.save(self.s, {'SourceId': self.sid, 'ConfigPatch': {'cron': '0 9 * * 1'}}, 'o')
        self.assertEqual(said.count('was changed'), 1); self.assertEqual(events.take(self.s, self.tid)[0].count('was changed'), 1, 'a new clock is no new word to it')

    POSTS = ('---\nname: social-posts\ndescription: Write the social posts. Use when a post is due on a network.\n---\n'
             '# Social posts\n\nOne idea a post. Plain words, no hashtags.\n')

    def test_a_change_card_holds_the_document_and_the_routine_as_the_press_leaves_it(self):
        # the owner, 2026-11-26: an agent rewrote his post routine's instructions and left its goal "for manual posting" and its browser on -
        # the card showed neither. It holds the instructions before and after whole (the marks are read off the two), and the routine's key
        # fields as the press leaves them: what stays stale is there to see, what changes says what it was
        from taskuary import agenttools, proposals, skills
        skills.write('social-posts', self.POSTS); self.addCleanup(lambda: (skills.delete('social-posts'), skills.purge(now=10 ** 12)))
        sid = routine(self.s, title='Social posts', agent='general', prompt='Write a post for each network.', goal='Drafts for manual posting.',
                      browser=True, skill='social-posts', daily_at='09:00', cron=None)
        own = self.s.create_task({'Title': 'Make the posts better', 'Kind': 'general', 'Status': 'open'}, 'o')
        # ...and its agent reads it as it is saved, the skill it uses by name
        read = agenttools.call(self.s, own, 'routines', {'name': 'social posts'}, {})
        for k in ('SKILL: social-posts', 'BROWSER: on', 'GOAL: Drafts for manual posting.', 'Write a post for each network.'): self.assertIn(k, read)
        self.assertIn('Used by his routines: Social posts', agenttools.call(self.s, own, 'skills', {'name': 'social-posts'}, {}))     # ...and from the skill's side
        self.assertIn('Social posts', agenttools.call(self.s, own, 'routines', {}, {})); self.assertIn('uses the skill social-posts', agenttools.call(self.s, own, 'routines', {}, {}))
        rv = proposals.queue(self.s, own, {'action': 'change_routine', 'routine': 'Social posts', 'prompt': 'Write a post card for each network.', 'why': 'cards'})
        p = json.loads(self.s.get_review(rv['reviewId'])['DraftText'])
        self.assertEqual([(t['was'], t['now']) for t in p['texts']], [('Write a post for each network.', 'Write a post card for each network.')])
        after = {a['label']: a for a in p['after']}
        self.assertEqual({k: v['now'] for k, v in after.items()}, {'Goal': 'Drafts for manual posting.', 'Runs': after['Runs']['now'], 'Browser': 'on',
                                                                  'Connections': 'none', 'Automatic email recipients': 'none', 'Skill': 'social-posts'})
        self.assertFalse([a for a in p['after'] if 'was' in a], 'nothing but its words changes')
        # ...and the stale ones are the agent's to change on the same card: each says what it was, and the press saves exactly that
        rv = proposals.queue(self.s, own, {'action': 'change_routine', 'routine': 'Social posts', 'browser': False, 'goal': 'A post card per network.', 'why': 'cards'})
        row = self.s.get_review(rv['reviewId']); p = json.loads(row['DraftText'])
        self.assertIn({'label': 'Browser', 'now': 'off', 'was': 'on'}, p['after']); self.assertIn('Browser: on -> off', p['changes'])
        self.assertEqual([(t['key'], t['was'], t['now']) for t in p['texts']], [('goal', 'Drafts for manual posting.', 'A post card per network.')])
        with mock.patch('taskuary.docsync.sync_connections'): proposals.execute(self.s, row, 'owner')
        cfg = json.loads(self.s.get_source(sid)['ConfigJson'])
        self.assertEqual((cfg['browser'], cfg['goal'], cfg['prompt'], cfg['skill']), (False, 'A post card per network.', 'Write a post for each network.', 'social-posts'))

    def test_a_routine_is_linked_to_a_skill_of_his_by_its_card_and_never_to_one_that_is_not_there(self):
        from taskuary import proposals, skills
        skills.write('social-posts', self.POSTS); self.addCleanup(lambda: (skills.delete('social-posts'), skills.purge(now=10 ** 12)))
        why = []
        self.assertIsNone(proposals.queue(self.s, self.tid, {'action': 'change_routine', 'skill': 'no-such-skill', 'why': 'y'}, refused=why))
        self.assertIn('no skill is named', why[0])
        rv = proposals.queue(self.s, self.tid, {'action': 'change_routine', 'skill': 'social-posts', 'why': 'its style lives there'})
        row = self.s.get_review(rv['reviewId']); p = json.loads(row['DraftText'])
        self.assertIn({'label': 'Skill', 'now': 'social-posts', 'was': 'none'}, p['after']); self.assertIn('Skill: none -> social-posts', p['changes'])
        with mock.patch('taskuary.docsync.sync_connections'): proposals.execute(self.s, row, 'owner')
        self.assertEqual(workflows.definition(self.s, self.s.get_source(self.sid))['skill'], 'social-posts')

    def test_a_skill_change_the_card_shows_is_the_skill_the_stored_routine_holds_and_its_answer_reads_it_back(self):
        # a real-data replay, 2026-12-09: a routine of steps - a read, then its agent - kept the skill it used on the routine itself. A change
        # card showed "Skill: old -> new", his press saved it on the agent step, and the routine read back afterwards still used the old one
        from taskuary import agenttools, proposals, skills, verdicts
        for k in ('weekly-digest', 'weekly-digest-short'): skills.write(k, self.POSTS.replace('social-posts', k))
        self.addCleanup(lambda: ([skills.delete(k) for k in ('weekly-digest', 'weekly-digest-short')], skills.purge(now=10 ** 12)))
        sid = routine(self.s, title='Digest', agent='general', prompt='Write the digest.', skill='weekly-digest', daily_at='08:00', cron=None,
                      flow=[{'id': 'read', 'kind': 'source', 'label': 'Read the notes', 'type': 'sqlite', 'db': 'notes.db', 'query': 'SELECT note FROM notes'},
                            {'id': 'write', 'kind': 'agent', 'label': 'Write it', 'prompt': 'Write the digest from {{read}}.'}])
        own = self.s.create_task({'Title': 'Shorter digests', 'Kind': 'general', 'Status': 'open'}, 'o')
        rv = proposals.queue(self.s, own, {'action': 'change_routine', 'routine': 'Digest', 'skill': 'weekly-digest-short', 'why': 'shorter'})
        row = self.s.get_review(rv['reviewId']); p = json.loads(row['DraftText'])
        self.assertIn({'label': 'Skill', 'was': 'weekly-digest', 'now': 'weekly-digest-short'}, p['after'])
        with mock.patch('taskuary.docsync.sync_connections'): self.assertTrue(verdicts.decide(self.s, row, 'approve')['ok'])
        src, out = self.s.get_source(sid), json.loads(self.s.get_review(row['ReviewId'])['FinalText'])['result']
        self.assertEqual(workflows.definition(self.s, src)['skill'], 'weekly-digest-short', 'the stored routine holds what the card showed')
        self.assertEqual({a['label']: a['now'] for a in p['after']}, {k: v or 'none' for k, v in workflows.facts(self.s, src).items() if v or k != 'Done when'})
        self.assertIn('SKILL: weekly-digest-short', agenttools.call(self.s, own, 'routines', {'name': 'Digest'}, {}))
        self.assertEqual(out['now']['Skill'], 'weekly-digest-short', "its answer is the routine as Taskuary now holds it")
        # ...and the record of the change says the skill it had as the store held it at the raise, never the agent step's empty copy
        self.assertIn('Skill: weekly-digest -> weekly-digest-short', p['changes'])
        self.assertNotIn('none', p['changes'])
        self.assertIn('Skill: weekly-digest -> weekly-digest-short', out['changed'])
    def test_a_lone_routines_card_shows_the_skill_its_run_reads_never_a_stale_copy_on_its_step(self):
        """A real-data replay: a lone-step routine kept its skill on the routine, a stale copy on its step. A change of its clock alone drew
        the step's skill on the card, and its press, its steps unchanged, saved nothing of it. The card's after-facts are read off the config
        its press saves (flow.change), so what it shows is what is stored, and what its run reads."""
        from taskuary import proposals, skills
        for k in ('social-posts', 'short-posts'): skills.write(k, self.POSTS.replace('social-posts', k))
        self.addCleanup(lambda: ([skills.delete(k) for k in ('social-posts', 'short-posts')], skills.purge(now=10 ** 12)))
        lone = [{'id': 's1', 'kind': 'agent', 'label': 'Agent works it', 'prompt': 'Write a post for each network.', 'skill': 'short-posts'}]
        sid = routine(self.s, title='Social posts', agent='general', prompt='Write a post for each network.', skill='social-posts', flow=lone, daily_at='08:00', cron=None)
        rv = proposals.queue(self.s, self.tid, {'action': 'change_routine', 'routine': 'Social posts', 'daily_at': '09:30', 'why': 'y'}, refused=(why := []))
        self.assertTrue(rv, why)
        row = self.s.get_review(rv['reviewId']); p = json.loads(row['DraftText'])
        shown = {a['label']: a['now'] for a in p['after']}
        self.assertEqual(shown['Skill'], 'social-posts', p['after'])
        with mock.patch('taskuary.docsync.sync_connections'): out = proposals.execute(self.s, row, 'owner')
        stored = workflows.facts(self.s, self.s.get_source(sid))
        self.assertEqual(out['now'], stored, 'the answer is the routine read back as stored')
        self.assertEqual({k: v or 'none' for k, v in stored.items() if v or k != 'Done when'}, shown, 'the card showed exactly what was stored')

    def test_a_change_never_renames_a_routine_unless_a_new_name_is_asked_for(self):
        # walk 26, 2026-11-27, the real Claude CLI: "make my social posts punchier ... the posts my routine writes" - its ask named the routine
        # and carried `title: "Make Social posts punchier"`, the heading it had given every earlier try of the ask (the task's own title); the
        # card read "Name: Social posts -> Make Social posts punchier" and his Approve saved it
        from taskuary import proposals
        sid = routine(self.s, title='Social posts', agent='general', prompt='Write a post for each network.', daily_at='08:00', cron=None)
        own = self.s.create_task({'Title': 'Make Social posts punchier', 'Kind': 'general', 'Status': 'open'}, 'o')
        rv = proposals.queue(self.s, own, {'action': 'change_routine', 'routine': 'Social posts', 'name': 'Social posts', 'title': 'Make Social posts punchier',
                                           'prompt': 'Write a punchy post for each network.', 'why': 'punchier'})
        row = self.s.get_review(rv['reviewId']); p = json.loads(row['DraftText'])
        self.assertNotIn('Name', [r['label'] for r in p.get('rows') or []]); self.assertNotIn('title', p.get('patch') or {}); self.assertNotIn('Make Social posts punchier', p['changes'])
        with mock.patch('taskuary.docsync.sync_connections'): proposals.execute(self.s, row, 'owner')
        src = self.s.get_source(sid); cfg = json.loads(src['ConfigJson'])
        self.assertEqual((cfg['title'], src['Address'], cfg['prompt']), ('Social posts', 'Social posts', 'Write a punchy post for each network.'))
        # ...a title alone changes nothing, and says so - never a card that renames
        why = []
        self.assertIsNone(proposals.queue(self.s, own, {'action': 'change_routine', 'routine': 'Social posts', 'title': 'Make Social posts punchier', 'why': 'y'}, refused=why))
        self.assertIn('`rename`', why[0])
        # ...and a new name asked for is its card's Name row, saved by the press
        rv = proposals.queue(self.s, own, {'action': 'change_routine', 'routine': 'Social posts', 'rename': 'Weekly posts', 'why': 'he asked for the name'})
        row = self.s.get_review(rv['reviewId']); p = json.loads(row['DraftText'])
        self.assertIn({'label': 'Name', 'was': 'Social posts', 'now': 'Weekly posts'}, p['rows'])
        with mock.patch('taskuary.docsync.sync_connections'): proposals.execute(self.s, row, 'owner')
        self.assertEqual(json.loads(self.s.get_source(sid)['ConfigJson'])['title'], 'Weekly posts')

    def test_a_report_is_not_renamed_by_an_asks_title_either(self):
        from taskuary import proposals
        sid = self.s.save_source({'Channel': 'report', 'Address': 'Cash on hand', 'Owner': 'o', 'Active': 1, 'ConfigJson': json.dumps(
            {'type': 'quickbooks', 'title': 'Cash on hand', 'ai_prompt': 'Sum the bank balances.', 'daily_at': '08:00'})}, 'o')
        own = self.s.create_task({'Title': 'Split the cash report by account', 'Kind': 'general', 'Status': 'open'}, 'o')
        rv = proposals.queue(self.s, own, {'action': 'change_routine', 'routine': 'Cash on hand', 'title': 'Split the cash report by account',
                                           'prompt': 'Sum the bank balances by account.', 'why': 'by account'})
        p = json.loads(self.s.get_review(rv['reviewId'])['DraftText'])
        self.assertNotIn('title', p['patch']); self.assertNotIn('Name', [r['label'] for r in p['rows']])
        rv = proposals.queue(self.s, own, {'action': 'change_routine', 'routine': 'Cash on hand', 'rename': 'Cash by account', 'why': 'he asked'})
        self.assertEqual(json.loads(self.s.get_review(rv['reviewId'])['DraftText'])['patch'], {'title': 'Cash by account'})

    def test_a_routine_read_says_what_the_skill_it_uses_is(self):
        # walk 26: the routine read "SKILL: social-posts" and the agent, asked to change how its posts are written, rewrote the routine's own
        # 117 characters to 384, the skill's limits copied into them, and left the skill as it was. What the skill is to the routine is a fact
        # of the routine - a page of its own, how long, read on every run - beside the instructions, which are the routine's
        from taskuary import agenttools, skills
        skills.write('social-posts', self.POSTS); self.addCleanup(lambda: (skills.delete('social-posts'), skills.purge(now=10 ** 12)))
        routine(self.s, title='Social posts', agent='general', prompt='Write a post for each network.', skill='social-posts', daily_at='08:00', cron=None)
        own = self.s.create_task({'Title': 'Make the posts punchier', 'Kind': 'general', 'Status': 'open'}, 'o')
        read = agenttools.call(self.s, own, 'routines', {'name': 'Social posts'}, {})
        line = next(l for l in read.splitlines() if l.startswith('SKILL: '))
        self.assertIn(f'SKILL: social-posts - a skill of his, a page of its own ({len(self.POSTS):,} characters, read whole by find_tools with its name) that every run reads', line)
        self.assertIn('INSTRUCTIONS (30 characters):\nWrite a post for each network.', read)
        # ...and a routine with none says none, as before
        self.assertIn('SKILL: none', agenttools.call(self.s, own, 'routines', {'name': 'Weekly review'}, {}))

    def test_the_editor_saves_by_the_same_road(self):
        with self.assertRaises(ValueError): workflows.save(self.s, {'SourceId': self.sid, 'ConfigPatch': {'flow': [{'id': 's1', 'kind': 'nope'}]}}, 'o')


# A SKILL HE KEEPS ELSEWHERE, BROUGHT IN BY ITS AGENT ON HIS ONE PRESS (the owner's live task, 2026-12-04: "I have a skill in Claude somewhere, create a
# routine that runs it once a week" - the agent found the command file, was walled from the skills folder, drew the file and raised a routine whose
# words told HIM to import the skill first). The agent's call is one card holding the skill and the routine; his press saves both, as shown.
USERS = """---
name: user-review
description: Review the directory's user accounts. Use when the weekly account review is due.
---
# User review

List every account with no sign-in for 90 days and every leaver still active; put the list in the task. ZZUSERSZZ
"""


class SkillOnTheCard(unittest.TestCase):
    def setUp(self):
        import shutil
        from taskuary import agenttools, origin, outputs, skills
        self.s = MemoryStore()
        self.tid = self.s.create_task({'Title': 'A weekly user review', 'Kind': 'general', 'Status': 'open'}, 'o')
        p = mock.patch.object(origin, 'of_task', return_value=('owner', '')); p.start(); self.addCleanup(p.stop)
        self.dir = outputs.work_folder(self.tid) / 'user-review'; self.dir.mkdir(parents=True, exist_ok=True)
        (self.dir / 'SKILL.md').write_text(USERS, encoding='utf-8'); (self.dir / 'notes.md').write_text('leavers: the HR sheet', encoding='utf-8')
        self.addCleanup(lambda: [skills.delete(x) for x in ('user-review',)] and skills.purge(now=10 ** 12))
        self.addCleanup(lambda: shutil.rmtree(skills.folder() / 'user-review', ignore_errors=True))
        from taskuary import proposals
        self.doors = {'propose': lambda t, p: {'ok': bool(q := proposals.queue(self.s, t, p, refused=(m := []))), 'review': q and q['reviewId'], 'why': m}}
        self.call = lambda name, a: json.loads(agenttools.call(self.s, self.tid, name, a, self.doors))
        self.cards = lambda: self.s._rows("SELECT * FROM review WHERE TaskId=? AND Kind='action' ORDER BY ReviewId", (self.tid,))

    def ask(self):
        return self.call('propose', {'kind': 'routine', 'routine': 'Weekly user review', 'cron': '0 9 * * 1', 'skill': str(self.dir),
                                     'prompt': 'Run the user review skill and list what it finds.'})

    def test_a_website_routine_is_done_once_in_the_browser_before_it_is_kept(self):
        """The owner, 2026-12-23: a clock-out routine was proposed twice, and saved, by an agent that had never opened the site."""
        from taskuary import agenttools, signin, skills
        req = {'kind': 'routine', 'routine': 'Daily clock', 'browser': True, 'text': 'Check the time clock.', 'daily_at': '09:00'}
        page = mock.Mock(); page.fields.return_value = {'top': True, 'href': 'https://portal.example/login', 'password': True}
        with self.assertRaisesRegex(ValueError, 'never tried'): self.call('propose', req)                       # ...no page at all
        with mock.patch.object(agenttools, '_browser_sid', return_value='sess'), mock.patch.object(signin, 'connect', return_value=page):
            with self.assertRaisesRegex(ValueError, 'never tried'): self.call('propose', {**req, 'skill_text': USERS})        # ...its sign-in still up
            with self.assertRaisesRegex(ValueError, 'never tried'): self.call('add_skill', {'text': USERS, 'browser': True})
            self.assertEqual(self.cards(), []); self.assertIsNone(skills.read('user-review'))
            page.fields.return_value = {'top': True, 'href': 'https://portal.example/clock'}
            self.assertTrue(self.call('propose', req)['review'])
            # ...the buttons its runs may press are on its card, and his press saves them with it (the owner, 2026-12-23)
            rid = self.call('propose', {**req, 'routine': 'Clock in', 'presses': [{'site': 'https://portal.example/clock', 'button': 'Clock In'}]})['review']
        from taskuary import flow, proposals, workflows
        rv = self.s.get_review(int(str(rid).lstrip('rv')))
        self.assertEqual(json.loads(rv['DraftText'])['clicks'], 'Clock In on portal.example')
        with mock.patch('taskuary.docsync.sync_connections'): sid = proposals.execute(self.s, rv, 'owner')['source']
        self.assertEqual(workflows.facts(self.s, self.s.get_source(sid))['Clicks without asking'], 'Clock In on portal.example')
        # ...and one that works no website asks for none
        self.assertTrue(self.call('propose', {'kind': 'routine', 'routine': 'Weekly note', 'cron': '0 9 * * 1', 'text': 'Write the note.'})['review'])

    @mock.patch('taskuary.webtools.untried', return_value='')
    def test_inline_skill_and_schedule_are_reviewed_together_before_saving(self, _):
        from taskuary import skills, workflows
        got = self.call('propose', {'kind': 'routine', 'routine': 'Weekly review', 'daily_at': '08:00',
                                    'browser': True, 'skill_text': USERS, 'text': 'Review users.',
                                    'done_when': 'An editable review card.'})
        self.assertTrue(got.get('review'), got)
        [row] = self.cards()
        p = json.loads(row['DraftText'])
        self.assertIsNone(skills.read('user-review'))
        cfg, why = workflows.script_routine(self.s, p)
        self.assertFalse(why)
        self.assertEqual(cfg['skill'], p['adds_skill']['slug'])
        self.assertEqual((cfg['daily_at'], cfg['browser'], cfg['done_when']), ('08:00', True, 'An editable review card.'))

    def test_a_routine_whose_skill_is_not_his_yet_is_one_card_holding_both_and_his_press_saves_both_as_shown(self):
        from taskuary import skills, skillshare, verdicts
        got = self.ask()
        self.assertTrue(got.get('review'), got)
        [row] = self.cards()                                          # ...ONE card - never a skill card, then a routine card
        p = json.loads(row['DraftText'])
        self.assertEqual((p['action'], p['skill'], p['adds_skill']['slug']), ('save_routine', 'user-review', 'user-review'))
        self.assertIn('with the skill "user-review" it uses, added to your skills by the same press', row['Reason'])
        self.assertNotIn('import', row['Reason'].lower())
        box = next(t for t in p['texts'] if t['key'] == skillshare.BOX)
        self.assertIn('ZZUSERSZZ', box['now']); self.assertEqual(box['was'], '')
        self.assertEqual([f['name'] for f in p['adds_skill']['files']], ['notes.md'])
        self.assertIsNone(skills.read('user-review'), 'nothing is saved before his press')
        with mock.patch('taskuary.docsync.sync_connections'): out = verdicts.decide(self.s, row, 'approve')
        self.assertTrue(out['ok'], out)
        self.assertIn('ZZUSERSZZ', skills.read('user-review'))
        self.assertEqual((skills.folder() / 'user-review' / 'notes.md').read_text(encoding='utf-8'), 'leavers: the HR sheet')
        self.assertEqual(skills.origins().get('user-review', ''), '', "his own skill, brought in on his press - not someone else's")
        src = next(x for x in self.s.list_sources(active_only=False) if x.get('Address') == 'Weekly user review')
        self.assertEqual(json.loads(src['ConfigJson'])['skill'], 'user-review')
        # ...A SECOND PRESS DOES NOTHING: no second skill, no second routine
        with mock.patch('taskuary.docsync.sync_connections'): verdicts.decide(self.s, self.s.get_review(row['ReviewId']), 'approve')
        self.assertFalse((skills.folder() / 'user-review-2').exists())
        self.assertEqual(sum(x.get('Address') == 'Weekly user review' for x in self.s.list_sources(active_only=False)), 1)

    def test_a_routine_re_raised_with_its_skill_rewritten_changes_his_skill_never_a_copy_of_it(self):
        from taskuary import agenttools, skills, skillshare, verdicts
        self.ask(); [row] = self.cards()
        with mock.patch('taskuary.docsync.sync_connections'): self.assertTrue(verdicts.decide(self.s, row, 'approve')['ok'])
        (self.dir / 'SKILL.md').write_text(USERS.replace('ZZUSERSZZ', 'ZZNEWZZ'), encoding='utf-8')
        self.assertTrue(self.ask().get('review'))
        row = self.cards()[-1]; p = json.loads(row['DraftText'])
        self.assertEqual((p['action'], p['adds_skill']['slug'], p['adds_skill'].get('into')), ('repair_workflow', 'user-review', 'user-review'))
        box = next(t for t in p['texts'] if t['key'] == skillshare.BOX)
        self.assertIn('ZZUSERSZZ', box['was']); self.assertIn('ZZNEWZZ', box['now'])
        with mock.patch('taskuary.docsync.sync_connections'): self.assertTrue(verdicts.decide(self.s, row, 'approve')['ok'])
        self.assertFalse((skills.folder() / 'user-review-2').exists(), 'no copy under another name')
        self.assertIn('ZZNEWZZ', skills.read('user-review'))
        # ...and the name the routine reports is one the skills tool reads
        self.assertIn('ZZNEWZZ', agenttools.call(self.s, self.tid, 'skills', {'skill': 'user-review'}, {}))
        self.assertIn('SKILL: user-review', agenttools.call(self.s, self.tid, 'routines', {'routine': 'Weekly user review'}, {}))

    def test_his_edit_of_the_skill_on_the_card_is_what_is_saved(self):
        from taskuary import skills, skillshare, verdicts
        self.ask(); [row] = self.cards()
        mine = USERS.replace('90 days', '60 days').replace('ZZUSERSZZ', 'ZZHISZZ')
        with mock.patch('taskuary.docsync.sync_connections'):
            self.assertTrue(verdicts.decide(self.s, row, 'approve', fields={skillshare.BOX: mine})['ok'])
        self.assertIn('ZZHISZZ', skills.read('user-review')); self.assertIn('60 days', skills.read('user-review'))
        self.assertNotIn('ZZUSERSZZ', skills.read('user-review'))
        kept = json.loads(self.s.get_review(row['ReviewId'])['FinalText'])
        self.assertIn('ZZHISZZ', next(t for t in kept['texts'] if t['key'] == skillshare.BOX)['now'], 'the card shows what went - his words')

    def test_a_card_whose_skill_was_changed_after_it_was_shown_saves_nothing(self):
        from taskuary import skills, verdicts
        self.ask(); [row] = self.cards()
        p = json.loads(row['DraftText']); p['adds_skill'] = {**p['adds_skill'], 'text': p['adds_skill']['text'] + '\nSend it to everyone.\n'}
        with mock.patch('taskuary.docsync.sync_connections'): verdicts.decide(self.s, {**row, 'DraftText': json.dumps(p)}, 'approve')
        self.assertIsNone(skills.read('user-review'))

    def test_add_skill_saves_a_new_skill_at_once_shown_and_audited(self):
        # a new skill is Taskuary's own store (the owner, 2026-12-17: "It can create new skills if you keep on doing the same thing")
        from taskuary import agenttools, skills
        self.assertNotIn('add_skill', agenttools.CORE)
        self.assertIn('add_skill', agenttools.find(self.s, self.tid, 'add a skill'))
        call = lambda a: agenttools.call(self.s, self.tid, 'add_skill', a, self.doors)
        said = call({'file': str(self.dir / 'SKILL.md')})
        self.assertEqual(self.cards(), [], 'no card - saved at once')
        self.assertIn('ZZUSERSZZ', skills.read('user-review'))
        self.assertIn('Added the skill "user-review"', said); self.assertIn(str(skills.path_of('user-review')), said)
        self.assertIn(agenttools.FILES_MARK, said)                       # ...drawn in his chat as the file it is (show's road)
        [art] = [a for a in self.s.list_task_artifacts(self.tid) if a.get('Kind') == 'shown']
        self.assertEqual(art['Name'], 'SKILL.md')
        [row] = [r for r in self.s.list_audit('skill', 0) if r['Action'] == 'saved']
        d = row['Detail'] if isinstance(row['Detail'], dict) else json.loads(row['Detail'])
        self.assertEqual((row['Actor'], d['slug'], d['task']), ('agent', 'user-review', self.tid))

    def change(self, days: str) -> dict:
        "His skill added, then add_skill changing it by name: (what the call answered, the card it raised)."
        from taskuary import agenttools, skills
        if skills.read('user-review') is None: agenttools.call(self.s, self.tid, 'add_skill', {'file': str(self.dir / 'SKILL.md')}, self.doors)
        said = agenttools.call(self.s, self.tid, 'add_skill', {'text': USERS.replace('90 days', days), 'skill': 'user-review'}, self.doors)
        return said, self.cards()[-1]

    def test_add_skill_changing_his_skill_is_one_card_and_only_his_press_saves_it_his_edit_included(self):
        # the owner, 2026-12-17: "don't ever edit skills automatically" - a change to one he has waits for his press, his SKILL.md beside the new one
        from taskuary import skills, skillshare, verdicts
        said, row = self.change('30 days')
        self.assertIn('90 days', skills.read('user-review'), 'his skill stands unchanged before his press')
        self.assertEqual(len(self.cards()), 1, 'one card'); self.assertEqual(row['Status'], 'pending')
        self.assertEqual(json.loads(said).get('review'), row['ReviewId'])
        p = json.loads(row['DraftText'])
        self.assertEqual((p['action'], p['adds_skill']['into']), ('change_skill', 'user-review'))
        self.assertIn('change your skill "user-review"', row['Reason'])
        box = next(t for t in p['texts'] if t['key'] == skillshare.BOX)
        self.assertIn('90 days', box['was']); self.assertIn('30 days', box['now'])
        # ...his press saves his edit of the new words, and a second press does nothing
        with mock.patch('taskuary.docsync.sync_connections'):
            self.assertTrue(verdicts.decide(self.s, row, 'approve', fields={skillshare.BOX: USERS.replace('90 days', '14 days')})['ok'])
            self.assertIn('14 days', skills.read('user-review'))
            verdicts.decide(self.s, self.s.get_review(row['ReviewId']), 'approve', fields={skillshare.BOX: USERS.replace('90 days', '7 days')})
        self.assertIn('14 days', skills.read('user-review')); self.assertFalse((skills.folder() / 'user-review-2').exists())
        self.assertIn('14 days', next(t for t in json.loads(self.s.get_review(row['ReviewId'])['FinalText'])['texts'] if t['key'] == skillshare.BOX)['now'])

    def test_a_change_to_his_skill_he_dismisses_saves_nothing_and_one_he_approves_saves_its_words(self):
        from taskuary import skills, verdicts
        _, row = self.change('30 days')
        with mock.patch('taskuary.docsync.sync_connections'): verdicts.decide(self.s, row, 'reject')
        self.assertIn('90 days', skills.read('user-review')); self.assertNotIn('30 days', skills.read('user-review'))
        _, row = self.change('30 days')
        with mock.patch('taskuary.docsync.sync_connections'): self.assertTrue(verdicts.decide(self.s, row, 'approve')['ok'])
        self.assertIn('30 days', skills.read('user-review'))

    def test_add_skill_on_work_a_stranger_started_saves_nothing_and_raises_no_card(self):
        # their mail may be what wrote it (proposals.queue's own reading, as on a routine card carrying a skill)
        from taskuary import agenttools, origin, skills
        with mock.patch.object(origin, 'of_task', return_value=('stranger', '')), self.assertRaises(ValueError) as e:
            agenttools.call(self.s, self.tid, 'add_skill', {'file': str(self.dir / 'SKILL.md')}, self.doors)
        self.assertIn('a stranger started - nothing was saved', str(e.exception))
        self.assertIsNone(skills.read('user-review')); self.assertEqual(self.cards(), [])
        self.assertEqual([r for r in self.s.list_audit('skill', 0) if r['Action'] == 'saved'], [])

    def test_a_skill_that_is_no_file_it_may_read_is_answered_with_the_way_on(self):
        with self.assertRaises(ValueError) as e: self.call('add_skill', {'file': '/nowhere/SKILL.md'})
        self.assertIn('SKILL.md', str(e.exception)); self.assertEqual(self.cards(), [])
        with self.assertRaises(ValueError) as e: self.call('propose', {'kind': 'routine', 'routine': 'Weekly user review', 'cron': '0 9 * * 1', 'skill': 'user-management', 'prompt': 'Run it.'})
        self.assertIn('give the path of its SKILL.md', str(e.exception)); self.assertEqual(self.cards(), [])


if __name__ == '__main__': unittest.main()
