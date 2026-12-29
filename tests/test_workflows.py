"""Workflows are configured jobs; procedures are how a matching request is handled (PW-203 to PW-208).

A scheduled agent workflow used to run inside the report loop through a coding CLI and file its answer as a
report that triage read back as an arrival. Now a triggered workflow is dispatched straight to its worker:
a task carrying the definition and this run's context, through the same capacity gate as any unattended
start, never through message triage, and never a coding agent unless the job is code. A skill stays a
skill; a PTO-style request still selects its procedure in triage without being forced to coding and
without a second agent start.
"""
from datetime import datetime, timedelta
import json, os, tempfile, unittest
from unittest import mock

from fastapi.testclient import TestClient

from taskuary import blackboard, general, ingest, skills, reports, server, terminal, triage, workflows
from taskuary.store import MemoryStore

BILL = ('# Post a vendor bill\nwhen: a card transaction or an invoice arrives\nuses: intacct\nsteps: match the vendor, post it\n'
        'alone: yes\nask first: anything over 500\ndone when: the bill shows in Intacct\n')


def store():
    s = MemoryStore()
    s.upsert_agent('coding', 'coding', 'cli', json.dumps({'cmd': 'claude'}))
    s.set_setting('general_auto_enabled', '1', 't'); s.set_setting('coding_auto_enabled', '1', 't')
    return s


def workflow(s, **cfg):
    base = {'type': 'agent', 'access': 'write', 'title': 'Weekly access review', 'agent': 'coding', 'prompt': 'Review who got admin this week and revoke stale grants.',
            'cron': '0 8 * * 1', 'uses': ['entra'], 'inputs': {'window': '7d'}, 'ask_first': 'revoking a grant', 'done_when': 'the review is posted'}
    base.update(cfg)
    return s.save_source({'Channel': 'report', 'Address': base['title'], 'Owner': 'o', 'Active': 1, 'ConfigJson': json.dumps(base)}, 'o')


class DefinitionTests(unittest.TestCase):
    def test_a_routine_uses_a_skill_by_link_and_keeps_its_own_instructions(self):
        """The owner, 2026-11-26: a routine is its own instructions and, optionally, a skill it uses. The skill is read from the one
        library on every run - edited there, the next run reads the new words - and the routine's words are never turned into one."""
        from taskuary import flow
        home = __import__('pathlib').Path(tempfile.mkdtemp())
        with mock.patch('taskuary.config.home', return_value=home):
            skills._moved.clear(); skills.write('bill', BILL)
            s = store(); sid = workflow(s, skill='bill')
            d = workflows.definition(s, s.get_source(sid))
            self.assertEqual(d['skill'], 'bill'); self.assertIn('match the vendor, post it', d['steps'])
            said = workflows.brief(d, 'schedule', 'Monday 08:00')
            self.assertIn('OBJECTIVE: ' + d['objective'], said); self.assertIn('match the vendor, post it', said)       # both parts, each its own
            self.assertEqual(workflows.uses_skill(s), {'bill': ['Weekly access review']})
            self.assertEqual([b['slug'] for b in skills.list_all()], ['bill'])                 # the routine's instructions made no skill
            skills.write('bill', skills.read('bill').replace('match the vendor, post it', 'match the vendor, then ask Erin'))
            self.assertIn('then ask Erin', workflows.definition(s, s.get_source(sid))['steps'])       # a link, never a copy
            # ...and a skill named on ONE agent step is read for that step: it rode as a name alone
            step = {'id': 's2', 'kind': 'agent', 'prompt': 'Post what the read found.', 'skill': 'bill'}
            plain = workflow(s, title='Post the feed')
            told = flow.agent_brief(s, s.get_source(plain), step, {'steps': {}, 'labels': {}}, [], 'schedule', 'Monday 08:00')
            self.assertIn('OBJECTIVE: Post what the read found.', told); self.assertIn('then ask Erin', told)
            self.assertEqual(workflows.definition(s, s.get_source(plain))['steps'], '')              # a routine with no skill uses none
            from fastapi.testclient import TestClient
            with mock.patch.object(server, 'store', s):
                row, = TestClient(server.app).get('/api/skills').json()['data']
            self.assertEqual((row['slug'], row['used_by']), ('bill', ['Weekly access review']))

    def test_a_workflow_is_read_as_a_definition_and_a_skill_stays_a_procedure(self):
        s = store(); sid = workflow(s)
        d = workflows.definition(s, s.get_source(sid))
        self.assertEqual((d['title'], d['runs_on'], d['connections'], d['inputs']),
                         ('Weekly access review', 'general', ['entra'], {'window': '7d'}))
        self.assertEqual((d['approvals'], d['done_when'], d['schedule']), ('revoking a grant', 'the review is posted', {'cron': '0 8 * * 1'}))
        self.assertTrue(workflows.is_workflow(s.get_source(sid)))
        self.assertFalse(workflows.is_workflow({'type': 'agent', 'prompt': 'read only'}))                   # a report reads; it is not a workflow
        self.assertEqual(workflows.runs_on({'type': 'agent', 'access': 'write', 'cwd': 'C:/repo'}), 'coding')   # a checkout: code work
        self.assertEqual(workflows.runs_on({'type': 'agent', 'access': 'write', 'runs_on': 'coding'}), 'coding')
        home = tempfile.mkdtemp()
        with mock.patch('taskuary.config.home', return_value=__import__('pathlib').Path(home)):
            skills.write('bill', BILL)
            cat = workflows.catalog(s)
        self.assertEqual([w['title'] for w in cat['workflows']], ['Weekly access review'])
        self.assertEqual([(p['slug'], p['description']) for p in cat['procedures']], [('bill', 'Post a vendor bill. Use when a card transaction or an invoice arrives')])
        with mock.patch('taskuary.config.home', return_value=__import__('pathlib').Path(home)):
            self.assertEqual([b['slug'] for b in skills.list_all()], ['bill'])                              # untouched (PW-207)
        with mock.patch.object(server, 'store', s), mock.patch('taskuary.config.home', return_value=__import__('pathlib').Path(home)):
            got = TestClient(server.app).get('/api/workflows').json()
        self.assertEqual((len(got['workflows']), len(got['procedures'])), (1, 1))


class DispatchTests(unittest.TestCase):
    def _run(self, s, sid, trigger='schedule'):
        session = mock.Mock()
        with mock.patch.object(general, 'start_session', return_value=session) as start, mock.patch.object(general, 'history', return_value=[]), \
             mock.patch.object(ingest, 'ingest_message') as ingested, mock.patch.object(triage, 'classify_intent') as classified, \
             mock.patch.object(blackboard, 'live_count', return_value=0), mock.patch('taskuary.llm.make_cli_llm') as cli, \
             mock.patch.object(workflows, '_spawn', lambda fn: fn()):
            out = reports.run_report_source(s, s.get_source(sid), None, trigger=trigger)
        return out, start, session, ingested, classified, cli

    def test_a_scheduled_run_goes_straight_to_the_regular_agent_with_the_definition(self):
        s = store(); sid = workflow(s)
        out, start, session, ingested, classified, cli = self._run(s, sid)
        t = s.get_task(out['task_id'])
        self.assertEqual((t['Kind'], t['Source'], t['SourceRef']), ('general', 'workflow', f'workflow:{sid}'))
        start.assert_called_once(); self.assertEqual(start.call_args[0][1], out['task_id'])
        text = session.send_prompt.call_args[0][0]
        for line in ('WORKFLOW RUN: Weekly access review - scheduled', 'OBJECTIVE: Review who got admin', 'INPUTS: {"window": "7d"}', 'CONNECTIONS: entra',
                     'ASK FIRST: revoking a grant', 'DONE WHEN: the review is posted'):
            self.assertIn(line, text)
        ingested.assert_not_called(); classified.assert_not_called(); cli.assert_not_called()               # no triage, no coding CLI
        self.assertEqual([m for m in s.feed(limit=50) if m.get('Channel') == 'report'], [])                  # nothing filed as a report
        runs = s.report_runs(sid, 3)
        self.assertEqual(len(runs), 1); self.assertIn(f"TQ-{out['task_id']:04d}", runs[0]['subject']); self.assertFalse(runs[0].get('failed'))

    def test_run_now_is_the_same_road_and_says_so(self):
        s = store(); sid = workflow(s)
        out, start, session, *_ = self._run(s, sid, trigger='manual')
        self.assertIn('manual', s.report_runs(sid, 1)[0]['subject'])

    def test_a_full_house_queues_the_run_and_starts_nothing(self):
        s = store(); sid = workflow(s)
        with mock.patch.object(general, 'start_session') as start, mock.patch.object(blackboard, 'live_count', return_value=99), \
             mock.patch('taskuary.llm.make_cli_llm'), mock.patch.object(workflows, '_spawn', lambda fn: fn()):
            out = reports.run_report_source(s, s.get_source(sid), None)
        start.assert_not_called()
        self.assertEqual([q['TaskId'] for q in s.queued_dispatches()], [out['task_id']])                     # capacity is respected (PW-204)

    def test_a_read_only_agent_report_keeps_its_road_and_a_coding_workflow_is_a_task_too(self):
        """A coding workflow used to stay on the report road - a one-shot CLI in its checkout, filed under Reports - while its Run
        now made a task (the owner, 2026-10-16). Now only the read-only report reads through the CLI; the code job is a task."""
        s = store()
        report = workflow(s, title='Nightly digest', access=None); s_cfg = json.loads(s.get_source(report)['ConfigJson']); s_cfg.pop('access', None)
        s.save_source({'SourceId': report, 'ConfigJson': json.dumps(s_cfg)}, 'o')
        code = workflow(s, title='Dependency bumps', cwd='C:/work/repo')
        calls = []
        def make(store_, name, model=None, cwd=None, **kw):
            calls.append(cwd); return lambda system, user, **k: 'ran it\n- ok'
        # ...on the CLI the one resolver picks: its `agent` names the coding profile, which no road reads since profiles went
        with mock.patch('taskuary.llm.make_cli_llm', make), mock.patch('taskuary.agents.resolve_brain', return_value='cli:claude'), \
             mock.patch.object(general, 'start_session') as start, \
             mock.patch.object(ingest, '_auto_code') as auto_code, mock.patch.object(workflows, '_spawn', lambda fn: fn()):
            reports.run_report_source(s, s.get_source(report), None)
            out = reports.run_report_source(s, s.get_source(code), None)
        start.assert_not_called()                                                                          # neither is the regular agent's
        self.assertEqual(calls, [None])                                                                    # only the report reads through the CLI
        self.assertEqual((s.get_task(out['task_id'])['Kind'], s.get_task(out['task_id'])['Source']), ('coding', 'workflow'))
        auto_code.assert_called_once_with(s, out['task_id'])


class ReplaceRunsTests(unittest.TestCase):
    """The owner, 2026-11-29: "we should not have duplicates ... by default routines should overwrite each other ... it should be a setting".
    Each run made a task of its own, titled with its minute - yesterday's run, its drafts still waiting, stood on the rail beside today's."""
    def _runs(self, s, sid, n=2, between=None):
        told, ses = [], mock.Mock()
        self.asked = []; ses.send_prompt.side_effect = lambda said, **k: self.asked.append(said)
        with mock.patch.object(general, 'start_session', return_value=ses), \
             mock.patch.object(blackboard, 'live_count', return_value=0), mock.patch('taskuary.llm.make_cli_llm'), \
             mock.patch.object(general, 'to_agent', lambda st, tid, said, actor='owner', **k: told.append((tid, said, k.get('frm'))) or 'woke'), \
             mock.patch.object(workflows, '_spawn', lambda fn: fn()):
            outs = []
            for i in range(n):
                outs.append(reports.run_report_source(s, s.get_source(sid), None, trigger='schedule'))
                if between and i < n - 1: between(outs[-1]['task_id'])
        return outs, told

    def test_two_runs_are_one_task_its_last_card_greyed_with_his_edit_and_its_agent_told(self):
        from taskuary import events, proposals
        from taskuary.store import his_edit
        s = store(); sid = workflow(s, title='Weekly vendor summary', agent=None)
        rid = {}
        def first_run_ends(tid):
            # ...the first run's agent left a letter for his press, and he typed into it
            rid['r'] = s.add_review({'TaskId': tid, 'Kind': 'slot', 'Status': 'pending', 'DraftText': 'The vendor summary, as drafted.', 'Reason': 'assistant wrote this email',
                                     'Deliver': json.dumps({'channel': 'email', 'to': ['erin@northwind.example'], 'subject': 'Vendor summary'})})
            s.hold_review_edit(rid['r'], {'text': 'The vendor summary, as Alex Doyle rewrote it.'})
            s.add_comment(tid, 'assistant', general.ASSISTANT_TYPE, 'The summary is drafted for your Send.')
        (one, two), told = self._runs(s, sid, between=first_run_ends)
        self.assertEqual(one['task_id'], two['task_id'], 'one task for the routine')
        tid = one['task_id']
        self.assertEqual([t['TaskId'] for t in s._rows("SELECT TaskId FROM task WHERE SourceRef=?", (f'workflow:{sid}',))], [tid])
        self.assertEqual(s.get_task(tid)['Title'], 'Weekly vendor summary', 'titled by the routine alone, no minute')
        rv = s.get_review(rid['r'])
        self.assertEqual((rv['Status'], rv['DecideNote']), ('superseded', proposals.RUN_REPLACED))
        self.assertTrue(proposals.passed(rv), 'greyed where it stands - never pressable again')
        self.assertEqual((rv['DraftText'], his_edit(rv)['text']), ('The vendor summary, as drafted.', 'The vendor summary, as Alex Doyle rewrote it.'), 'his edit kept')
        # ...the second run starts its agent as the first did, on the routine's brief - a conversation of its own (the owner, 2026-11-30: "it
        # should clear the chat and start over every day"), told nothing of the first run's cards
        self.assertEqual(told, [], "never a word to the last run's agent")
        self.assertEqual(len(self.asked), 2); self.assertTrue(self.asked[1].startswith('WORKFLOW RUN: Weekly vendor summary - scheduled at'))
        self.assertNotIn(f"rv{rid['r']}", events.render(events.pending(s, tid)) or '')
        # ...two turns' inputs in its one chat: what started each run, in order
        arrivals = [r['Key'] for r in s._rows("SELECT Key FROM chatlog WHERE TaskId=? AND Kind='arrival' ORDER BY Id", (tid,))]
        self.assertTrue(arrivals and arrivals[-1].startswith(f's:{tid}:'), arrivals)
        self.assertTrue(s.reopened_at(tid), "the run is the row's new arrival on the rail")
        # ...and in the Tasks list too (his live app, 2026-12-02: a daily routine's task read "3d ago" on the day its run came in)
        s._exec("UPDATE task SET CreatedAt='2026-11-29 08:00:57' WHERE TaskId=?", (tid,))
        with mock.patch.object(server, 'store', s), mock.patch.object(server, '_rail_tids', lambda: set()):
            row = next(t for t in TestClient(server.app).get('/api/tasks').json()['data'] if t['TaskId'] == tid)
        self.assertEqual(row['ArrivedAt'], s.reopened_at(tid), "the list's age is the run's, never the task's creation")
        # ...read for the tasks listed alone (the code judge, 2026-12-02: an unfiltered GROUP BY over the whole audit on every list)
        self.assertEqual((s.reopens([tid]), s.reopens([tid + 999]), s.reopens([])), ({tid: s.reopened_at(tid)}, {}, {}))

    def test_a_post_the_next_run_greyed_reaches_the_page_with_his_edit_and_what_set_it_aside(self):
        # Walk 30: the greyed X post drew the agent's draft and "Not posted - dismissed" - the page had his edit (OwnerEdit) but not what greyed
        # it, so it read every not-live card as his no. The chat's payload carries both (actionCard.stateOf, heldEdits.cardEdit draw them)
        from taskuary import proposals
        s = store(); sid = workflow(s, title='Social post drafts', agent=None)
        rid = {}
        def first_run_ends(tid):
            rid['r'] = s.add_review({'TaskId': tid, 'Kind': 'action', 'Status': 'pending', 'Reason': 'the post you asked for',
                                     'DraftText': json.dumps({'action': 'run_tool', 'type': 'x_post', 'text': 'Fresh sourdough, three flavors.'})})
            s.hold_review_edit(rid['r'], {'text': 'Fresh sourdough at Northwind Bakery - three flavors, from Friday.'})
        (one, _), _ = self._runs(s, sid, between=first_run_ends)
        with mock.patch.object(server, 'store', s):
            card = next(c for c in server._assistant_payload(one['task_id'])['cards'] if c['ReviewId'] == rid['r'])
        self.assertEqual((card['Status'], card['DecideNote']), ('superseded', proposals.RUN_REPLACED))
        self.assertEqual(json.loads(card['OwnerEdit'])['text'], 'Fresh sourdough at Northwind Bakery - three flavors, from Friday.')

    def test_a_closed_routine_task_is_opened_again_by_the_next_run(self):
        s = store(); sid = workflow(s, title='Weekly vendor summary', agent=None)
        (one, two), _ = self._runs(s, sid, between=lambda tid: s.update_task(tid, {'Status': 'done'}, 'owner'))
        self.assertEqual(one['task_id'], two['task_id']); self.assertEqual(s.get_task(two['task_id'])['Status'], 'open')

    def test_each_run_is_a_conversation_of_its_own_its_last_question_let_go(self):
        """The owner, 2026-11-30, on his "social post drafts": "is this the idea to keep the routine chat full history so each call brings in all
        the data forever?? it should clear the chat and start over every day no?" - the second run resumed the first's CLI conversation and read
        its turns back. Now the second run's agent is told its brief alone; the first run's turns stay on the task, set apart."""
        from taskuary import terminal, workerstate as ws
        from taskuary.proposals import RUN_REPLACED
        s = store(); sid = workflow(s, title='Social post drafts', agent=None)
        live = mock.Mock(alive=True, mode='assistant', busy=False)
        live.close.side_effect = lambda **k: setattr(live, 'alive', False)
        def first_run_ends(tid):
            s.add_comment(tid, general.BRIEF_ACTOR, general.USER_TYPE, self.asked[0])                       # the brief, as send_prompt files it
            s.add_comment(tid, 'assistant', general.ASSISTANT_TYPE, 'Draft one: fresh sourdough at Northwind Bakery, three flavors.')
            s.save_session(tid, 'cli:claude', None, 'cli-conversation-day-1', 'k')
            # ...and it asked once for the idea, which he never answered
            ws.record(s, tid, 'run-1', 'input_needed', request_id='q:aaaaaaaaaa:0', text='Which product should the post feature?', source='api')
            live.task_id, live.sid = tid, 'run-1'; terminal.SESSIONS['run-1'] = live
        try: (one, two), _ = self._runs(s, sid, between=first_run_ends)
        finally: terminal.SESSIONS.pop('run-1', None)
        tid = two['task_id']
        live.close.assert_called_once(); self.assertNotIn('run-1', terminal.SESSIONS)          # ...its live session closed, never picked back up
        self.assertEqual(s.saved_session(tid)['NativeId'], '', 'the CLI conversation of day one is not resumed')
        # ...the question he never answered is let go, said why; the new run's agent asks its own
        self.assertEqual(ws.open_requests(ws.events(s, tid, 'run-1')), [])
        self.assertIn(('answered', RUN_REPLACED), [(e['Kind'], e['Text']) for e in ws.events(s, tid, 'run-1')])
        # ...and what the second run's agent reads is its brief alone - nothing of the first run's turns
        s.add_comment(tid, general.BRIEF_ACTOR, general.USER_TYPE, self.asked[1])
        with mock.patch('taskuary.general.handles', return_value=True): user = general.prompt_parts(s, tid, turn=True)[2]
        self.assertIn(self.asked[1].splitlines()[0], user)
        self.assertNotIn('Draft one', user); self.assertNotIn('EARLIER AGENT', user)
        self.assertEqual([m['content'][0]['text'] for m in general.history(s, tid)], [self.asked[1]])
        self.assertEqual(len(general.chat_rows(s, tid)), 3, 'every turn is still on the task')

    def test_the_next_run_asking_the_same_question_draws_its_card_open_in_its_own_turn(self):
        """His live routine, 2026-11-30: the second day's turn read "asked you a question" and the box "Answer the agent's question...", and no
        questions card was drawn under it - the same words' id was yesterday's, and the card was drawn once, at yesterday's turn."""
        import time
        from datetime import datetime
        from taskuary import chatlog, workerstate as ws
        s = store(); sid = workflow(s, title='Social post drafts', agent=None)
        Q, T = "What idea would you like today's posts to focus on?", time.time()
        stamp = lambda t: datetime.fromtimestamp(t).isoformat(sep=' ', timespec='seconds')
        def first_run_ends(tid):
            # ...its words its own step, as a run's last words are written (one transcript, pass 4: chatlog.said_rest)
            chatlog.said_rest(s, tid, chatlog.put(s, tid, 'turn', 't:run-1:0', {'started': T - 100}, state='done', at=T - 100), f'Today needs a topic. {Q}', T - 100)
            ws.record(s, tid, 'run-1', 'input_needed', request_id=ws.request_id_for(Q), text=Q, source='api')
            s._exec('UPDATE worker_event SET CreatedAt=? WHERE TaskId=?', (stamp(T - 50), tid))
        (one, two), _ = self._runs(s, sid, between=first_run_ends)
        tid = two['task_id']
        chatlog.said_rest(s, tid, chatlog.put(s, tid, 'turn', 't:run-2:0', {'started': T - 10}, state='done', at=T - 10), f"Today's drafts wait on your topic. {Q}", T - 10)
        ws.record(s, tid, 'run-2', 'input_needed', request_id=ws.request_id_for(Q), text=Q, source='api')
        turns = [x for x in chatlog.read(s, tid)['items'] if x['kind'] == 'turn']
        asked = chatlog.asked_in(s, tid, turns)
        self.assertEqual([(q['text'], q['open']) for q in asked.get('t:run-2:0', [])], [(Q, True)], asked)
        self.assertEqual([q['open'] for q in asked.get('t:run-1:0', [])], [False], "yesterday's, let go by today's run")

    def test_switched_off_each_run_is_its_own_task(self):
        s = store(); sid = workflow(s, title='Weekly vendor summary', agent=None, replace_runs=False)
        (one, two), told = self._runs(s, sid)
        self.assertNotEqual(one['task_id'], two['task_id'])
        self.assertTrue(s.get_task(two['task_id'])['Title'].startswith('Weekly vendor summary - 20'), "today's title, with its minute")
        self.assertEqual(told, [], 'each a fresh start, none a word to an old task')

    def test_a_run_still_working_blocks_the_next(self):
        s = store(); sid = workflow(s, title='Weekly vendor summary', agent=None)
        with mock.patch.object(workflows, 'at_work', return_value=True):
            (one, two), told = self._runs(s, sid)
        self.assertIn('not started', two['subject']); self.assertEqual(two['task_id'], one['task_id']); self.assertEqual(told, [])
        self.assertIn('not started: this run is still working', s.list_comments(one['task_id'])[-1]['Body'])
        self.assertTrue(two.get('busy'))
        self.assertEqual([r['subject'] for r in s.report_runs(sid, 3)], [one['subject']])
        self.assertEqual(s.report_runs(sid, 1)[0]['taskId'], one['task_id'])
        self.assertEqual(reports.last_runs(s)[sid]['subject'], one['subject'])

    def test_busy_write_keeps_the_run_waiting_for_approval(self):
        s = store()
        sid = s.save_source({'Channel': 'report', 'Address': 'Example', 'Owner': 'o', 'Active': 1,
                             'ConfigJson': json.dumps({'type': 'rest', 'title': 'Example'})}, 'o')
        previous = {'at': '2026-12-24 09:00:00', 'subject': 'Waiting for approval'}
        s.add_report_run(sid, previous)
        s.set_setting(f'{reports.LAST_RUN}{sid}', json.dumps(previous), 'report')
        with mock.patch('taskuary.flow.held_writes', return_value=True), mock.patch.object(
                workflows, 'run', return_value={'busy': True, 'ref': 'T-1', 'task_id': 1}):
            skipped = reports.run_one(s, s.get_source(sid))
        self.assertTrue(skipped.get('busy'))
        self.assertEqual(reports.last_runs(s)[sid], previous)
        self.assertEqual([r['subject'] for r in s.report_runs(sid, 3)], [previous['subject']])


class StepsRunTests(unittest.TestCase):
    def test_a_routine_running_its_steps_reads_at_work_and_its_chat_shows_the_steps_then_the_outcome(self):
        """A routine whose steps run by code read "not started yet" with an empty chat for as long as they ran (walk, 2026-11-17): nothing
        read the run in flight. Mid-run - the second step still going - it reads working, the done step drawn in a turn at work; after, that
        turn holds both steps and the run's own last word."""
        from taskuary import conversation, flow, funnel, taskstate
        s = store()
        sid = s.save_source({'Channel': 'report', 'Address': 'Duplicate bill check', 'Owner': 'o', 'Active': 1, 'ConfigJson': json.dumps(
            {'type': 'agent', 'access': 'write', 'title': 'Duplicate bill check', 'flow': [
                {'id': 's1', 'kind': 'source', 'label': 'Read AP bills', 'type': 'sqlite'}, {'id': 's2', 'kind': 'source', 'label': 'Read vendors', 'type': 'sqlite'}]})}, 'o')
        mid = {}
        def step(store_, st, ctx, llm, tid, *a, **k):
            if st['id'] == 's2':
                mid.update(key=taskstate.state(s, s.get_task(tid)), idle=funnel.idle_state(s, tid)['row'], chat=conversation.items(s, tid))
            return {'head': f"read {st['label'].split()[-1]}"}
        with mock.patch.dict(flow.RUNNERS, {'source': step}):
            out = workflows.run(s, s.get_source(sid), trigger='manual', background=False)
        self.assertEqual((mid['key'], mid['idle']), ('working', 'working'))
        turns = [x for x in mid['chat']['items'] if x['kind'] == 'turn']
        self.assertTrue(mid['chat']['working'])
        self.assertEqual([(t['state'], [x['text'] for x in t['steps']]) for t in turns], [('working', ['Read AP bills: read bills'])])
        # ...and the run itself opens its chat, named - what started it, never only the box's chip (the owner, 2026-11-18)
        self.assertEqual([(x['kind'], x.get('head')) for x in mid['chat']['items']][:1], [('arrival', 'From the routine Duplicate bill check')])
        xs = conversation.items(s, out['task_id'])['items']
        self.assertEqual((xs[0]['id'], xs[0]['head']), (f"s:{out['task_id']}", 'From the routine Duplicate bill check'))
        turns = [x for x in xs if x['kind'] == 'turn']
        # ...its last word written once, as its own step at the turn's foot (one transcript, pass 4: chatlog.said_rest)
        self.assertEqual([(t['state'], [x['k'] for x in t['steps']][2:]) for t in turns], [('done', ['said'])])
        self.assertTrue(turns[0]['steps'][-1]['text'].startswith('Ran 2 steps in'))


class DidItsJobTests(unittest.TestCase):
    """His live routine, 2026-12-24: the 9:00 run did nothing, was recorded as fine, and nobody was told - "any real issues then alert user"."""
    def setUp(self):
        self.s = store()
        self.sid = self.s.save_source({'Channel': 'report', 'Address': 'Clock in', 'Owner': 'o', 'Active': 1, 'ConfigJson': json.dumps(
            {'type': 'agent', 'access': 'write', 'title': 'Clock in', 'goal': 'Clock in on the portal at 9:00', 'done_when': 'The punch shows on the page', 'prompt': 'Clock in.', 'browser': True})}, 'o')
        self.tid = self.s.create_task({'Title': 'Clock in', 'Kind': 'general', 'Status': 'open', 'Source': 'workflow', 'SourceRef': f'workflow:{self.sid}'}, 'o')
        at = (datetime.now() - timedelta(minutes=5)).strftime('%Y-%m-%d %H:%M:%S')      # the bell holds a day's failures
        self.s.add_report_run(self.sid, {'at': at, 'type': 'agent', 'title': 'Clock in', 'subject': 'Clock in handed over'})

    def ends(self, done, why='', llm=object(), result='none', said='I skipped the clock-in: the site asked for a sign-in.'):
        from types import SimpleNamespace
        from taskuary import turnend
        with mock.patch.object(workflows, '_spawn', lambda f: f()), mock.patch('taskuary.llm.build_llm', return_value=llm), \
             mock.patch('taskuary.llm.ask_json', return_value=SimpleNamespace(data={'done': done, 'why': why, 'result': result})) as asked:
            turnend.file(self.s, self.tid, 'sess', 'api', said, answer=True)
        return asked

    def rung(self):
        from taskuary import problems
        return [p for p in problems.collect(self.s) if p['key'] == f'report:{self.sid}']

    def test_old_turn_cannot_clear_a_new_start_failure(self):
        src = self.s.get_source(self.sid)
        with mock.patch.object(workflows, 'run', side_effect=RuntimeError('Worker unavailable')):
            with self.assertRaisesRegex(RuntimeError, 'Worker unavailable'):
                reports.run_one(self.s, src)
        self.assertTrue(self.rung())
        self.ends(True).assert_not_called()
        self.assertTrue(self.s.report_runs(self.sid, 1)[0]['failed'])
        self.assertEqual(reports.last_runs(self.s)[self.sid]['error'], 'Worker unavailable')
        self.assertTrue(self.rung())
        self.assertEqual(self.status(), 'open')

    def test_a_run_that_did_not_do_its_job_rings_the_bell_with_why_and_one_that_then_does_it_clears_it(self):
        self.assertEqual(self.rung(), [])
        asked = self.ends(False, 'It did not clock in: the site asked for a sign-in.')
        self.assertIn('Clock in on the portal', asked.call_args.args[2]); self.assertIn('The punch shows', asked.call_args.args[2]); self.assertIn('I skipped the clock-in', asked.call_args.args[2])
        rung = self.rung(); self.assertEqual([p['title'] for p in rung], ['Routine did not do its job: Clock in']); self.assertIn('did not clock in', rung[0]['detail'])
        self.assertTrue(self.s.report_runs(self.sid, 1)[0]['failed'])
        self.ends(True); self.assertEqual(self.rung(), []); self.assertFalse(self.s.report_runs(self.sid, 1)[0]['failed'])

    # A RUN THAT DID ITS JOB IS NOT KEPT OPEN (the owner, 2026-12-24: "should we close routines if they are succesful" ... "unless end of routine is to show data")
    def status(self): return self.s.get_task(self.tid)['Status']
    def reads(self): self.s.reconcile_processing_membership(fixed_now='2026-12-24 08:59:00'); self.s.activate_processing_reads(fixed_now='2026-12-24 08:59:00', live_state=[])
    def on_rail(self):
        "The run's row under what waits for him, or None."
        from taskuary import funnel, live
        self.s.reconcile_processing_membership(); funnel.invalidate(); funnel.forget_states()
        with mock.patch('taskuary.terminal.live_sessions', return_value=[]):
            return next((i for i in funnel.build(self.s)['items'] if i.get('tid') == self.tid and i.get('kind') == 'agentdone'), None)

    def opener(self):
        from taskuary import general
        self.s.add_comment(self.tid, 'taskuary', general.USER_TYPE, 'GOAL: Clock in on the portal at 9:00')

    def test_a_run_that_did_its_job_with_nothing_to_show_closes_and_leaves_the_list(self):
        self.reads(); self.opener()
        self.ends(True); self.assertEqual(self.status(), 'done'); self.assertIsNone(self.on_rail())

    def test_one_with_something_to_show_closes_and_stays_in_the_list_until_next_reads_it(self):
        from taskuary import funnel
        self.reads(); self.opener()
        self.ends(True, result='information', said='Two timesheets need correction.'); self.assertEqual(self.status(), 'done')
        row = self.on_rail(); self.assertIsNotNone(row); self.assertTrue(row['closed'])
        funnel.settle(self.s, row['key'], 'surfaced', read=True); self.assertIsNone(self.on_rail())
        # ...and the next run, on the same task, is judged by its own close
        self.s.add_report_run(self.sid, {'at': datetime.now().strftime('%Y-%m-%d %H:%M:%S'), 'type': 'agent', 'title': 'Clock in', 'subject': 'Clock in handed over'})
        with mock.patch.object(workflows, 'his_words', return_value=False):
            self.s.update_task(self.tid, {'Status': 'open'}, 'workflow'); self.ends(True)
        self.assertEqual(self.status(), 'done'); self.assertIsNone(self.on_rail())

    def test_requested_information_in_a_file_stays_until_read(self):
        self.reads()
        self.s.add_task_artifact({'TaskId': self.tid, 'Name': 'late.csv', 'ContentType': 'text/csv', 'Size': 1, 'Path': 'x', 'Kind': 'shown', 'CreatedBy': 'assistant'})
        self.ends(True, result='information', said='The list of late punches is attached.')
        self.assertEqual(self.status(), 'done'); self.assertIsNotNone(self.on_rail())

    def test_verified_punch_and_its_receipt_close_and_leave_tasks(self):
        self.reads(); self.opener()
        self.s.add_task_artifact({'TaskId': self.tid, 'Name': 'proof.png', 'ContentType': 'image/png', 'Size': 1, 'Path': 'x', 'Kind': 'shown', 'CreatedBy': 'assistant'})
        self.ends(True, result='receipt', said='Clock Out verified at 5:01 PM Eastern.')
        self.assertEqual(self.status(), 'done')
        self.assertIsNone(self.on_rail())
        self.assertFalse(self.s.report_runs(self.sid, 1)[0]['showResult'])

    def test_it_stays_open_when_the_job_was_not_done_nobody_could_tell_he_wrote_or_a_check_back_is_set(self):
        from taskuary import general
        self.ends(False, 'It was blocked.'); self.assertEqual(self.status(), 'open')
        self.ends(True, llm=None); self.assertEqual(self.status(), 'open')
        with mock.patch('taskuary.taskstate.standing', return_value={'check': {'at': '2099-01-01 09:00:00', 'what': 'the portal'}}):
            self.ends(True); self.assertEqual(self.status(), 'open')
        self.s.add_comment(self.tid, 'owner', general.USER_TYPE, 'Which site was it?')
        self.ends(True); self.assertEqual(self.status(), 'open')

    def test_with_no_ai_to_read_it_or_on_any_other_task_nothing_is_said(self):
        self.ends(False, llm=None); self.assertEqual(self.rung(), [])
        self.tid = self.s.create_task({'Title': 'Not a routine', 'Kind': 'general', 'Status': 'open'}, 'o')
        self.assertFalse(self.ends(False).called)

    def test_a_website_routine_is_told_its_goal_and_no_rule_of_when_to_stop(self):
        said = workflows.brief(workflows.definition(self.s, self.s.get_source(self.sid)), 'schedule', 'now')
        self.assertIn('GOAL: Clock in on the portal at 9:00', said)
        for w in ('sign-in', 'stop', 'password', 'BROWSER'): self.assertNotIn(w, said)


class ProcedureTests(unittest.TestCase):
    def test_a_pto_style_request_selects_its_procedure_without_forced_coding_or_a_second_start(self):
        s = store(); home = tempfile.mkdtemp()
        s.set_setting('team_domains', 'ours.com', 't')
        def llm(system, user, **kw): return json.dumps({'intent': 'task', 'kind': 'general', 'why': 'a PTO request', 'skill': 'pto'})
        session = mock.Mock()
        with mock.patch('taskuary.config.home', return_value=__import__('pathlib').Path(home)):
            skills.write('pto', '# PTO request\nwhen: someone asks for time off\nuses: bamboo\nsteps: log it\nalone: yes\nask first: overlaps\ndone when: it is in the calendar\n')
            with mock.patch.object(general, 'start_session', return_value=session) as start, mock.patch.object(general, 'history', return_value=[]), \
                 mock.patch.object(general, 'provider_options', return_value=[{'pick': 'x', 'label': 'x', 'type': 'api'}]), \
                 mock.patch.object(blackboard, 'live_count', return_value=0), mock.patch.object(ingest, '_spawn', lambda fn, *a: fn(*a)), \
                 mock.patch('taskuary.senders.known', return_value=(True, 'a colleague')):
                out = ingest.ingest_message(s, {'external_id': 'pto1', 'channel': 'email', 'conversation_id': 'c:pto', 'subject': 'PTO next Friday',
                                                'from_name': 'Erin', 'from_email': 'erin@ours.com', 'body': 'Can I take next Friday off?', 'to': ['owner@ours.com']}, llm=llm)
            t = s.get_task(out['task_id'])
            self.assertEqual((t['Kind'], skills.of_task(t)), ('general', 'pto'))                          # the procedure, not a coding verdict (PW-205)
            self.assertEqual(start.call_count, 1)                                                            # one start


if __name__ == '__main__':
    unittest.main()
