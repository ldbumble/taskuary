"""Both worker kinds start by themselves, by default, and the owner can switch either off (PW-069 to PW-073).

Only coding self-dispatched; a `general` task landed on the Board and waited for a click, which
for the owner meant every non-coding job was a job they had to start by hand. Now a general task
opens its own assistant session the moment triage says so, coding opens its CLI as before, and a
personal `task` stays the owner's to-do. Each kind has its own Settings switch (default on; an
install that had switched coding off keeps unattended starts off for both). The same gates apply
to both: the stranger hold, a configured worker, a repository choice for coding - and a start that
is blocked or fails says so on the task instead of looking like nobody got round to it. One item
starts once: a later message on the same task reuses what is live.
"""
import json, pathlib, unittest
from unittest import mock

from taskuary import buttons, general, ingest, senders, words
from taskuary.ingest import auto_start_ok, ingest_message
from taskuary.store import MemoryStore

ASK = 'Can you sit in on the board meeting Thursday and take the minutes?'


def llm_says(kind, **extra):
    return lambda sy, u, **k: json.dumps({'intent': 'task', 'kind': kind, 'why': 'w', **extra})


def mail(**kw):
    base = {'external_id': 'x1', 'channel': 'email', 'subject': 'board meeting', 'body': ASK, 'from_email': 'sam@northwind.example',
            'from_name': 'Sam', 'conversation_id': 'AAQk-board', 'sent_at': '2026-09-06 09:00', 'source_name': 'dana@northwind.example'}
    return {**base, **kw}


def store(**settings):
    s = MemoryStore()
    s.set_setting('owner_email', 'dana@northwind.example', 't')
    for k, v in settings.items(): s.set_setting(k, v, 't')
    return s


def ingested(s, m, kind, providers=({'pick': 'cli:claude', 'type': 'cli'},), **extra):
    from taskuary import turnend
    # ...a start is in flight from here, as the real _spawn marks it (turnend.starting: what live_agent reads)
    mark = lambda fn, *a, **k: fn in (ingest._auto_general, ingest._auto_code) and turnend.start(*a[:2])
    with mock.patch('taskuary.ingest._spawn', side_effect=mark) as spawn, mock.patch.object(senders, 'wrote_to', return_value=True), \
         mock.patch.object(general, 'provider_options', return_value=list(providers)):
        out = ingest_message(s, m, llm=llm_says(kind, **extra))
    return out, [getattr(c[0][0], '__name__', '') for c in spawn.call_args_list]


def last_reason(s): return s._rows('SELECT * FROM route ORDER BY RouteId DESC')[0]['Reason']
def comments(s, tid): return [c['Body'] for c in s.list_comments(tid)]


class AutoStartTests(unittest.TestCase):
    def test_a_general_task_opens_its_own_assistant_session_by_default(self):
        s = store()
        out, spawned = ingested(s, mail(), 'general')
        self.assertEqual(spawned, ['_auto_general'])
        # the record leads with whose it is, and says the start was set going - not that it started (a thread may yet fail)
        self.assertTrue(last_reason(s).startswith('triage: work for the agent - '), last_reason(s))
        self.assertIn('the agent was set to start by itself', last_reason(s))
        self.assertEqual(s.get_task(out['task_id'])['Kind'], 'general')

    def test_coding_still_opens_its_cli(self):
        s = store()
        _out, spawned = ingested(s, mail(subject='importer down', body='the importer throws in jobs/import.py'), 'coding')
        self.assertEqual(spawned, ['_auto_code'])

    def test_a_task_on_his_list_starts_its_agent(self):
        # ONE ARRIVAL RULE (the owner's GO, 2026-11-19): what is placed in Tasks starts its agent - his own list's kind is the general agent's
        s = store()
        _out, spawned = ingested(s, mail(), 'task')
        self.assertEqual(spawned, ['_auto_general']); self.assertTrue(last_reason(s).startswith('triage: work for'), last_reason(s))

    def test_each_kind_has_its_own_switch_and_off_keeps_the_work_visible_for_a_click(self):
        s = store(general_auto_enabled='0')
        out, spawned = ingested(s, mail(), 'general')
        self.assertEqual(spawned, [])
        self.assertEqual(s.get_task(out['task_id'])['Status'], 'open')
        # the switch's place, by its one name (words.json) - never a typed "Settings" path - and the place it really is: the general switch
        # sits under Agents, and the sentence sent the owner to Coding agent, where it is not
        knobs = json.loads((pathlib.Path(ingest.__file__).parent / 'settings_schema.json').read_text(encoding='utf-8'))['knobs']
        self.assertIn(f"held for you: Starting an agent by itself is switched off in Settings → {knobs['general_auto_enabled']['group']}.", last_reason(s))
        s2 = store(coding_auto_enabled='0')
        _out, spawned = ingested(s2, mail(external_id='c1'), 'coding')
        self.assertEqual(spawned, []); self.assertIn(f"Starting the coding agent by itself is switched off in {words.name('coding')}.", last_reason(s2))
        _out, spawned = ingested(s2, mail(external_id='g1', conversation_id='AAQk-2'), 'general')    # the other switch is untouched
        self.assertEqual(spawned, ['_auto_general'])

    def test_a_stranger_holds_both_kinds_with_the_reason_on_the_task(self):
        for kind in ('general', 'coding'):
            s = store()
            with mock.patch('taskuary.ingest._spawn') as spawn, mock.patch.object(senders, 'wrote_to', return_value=False), \
                 mock.patch.object(general, 'provider_options', return_value=[{'pick': 'cli:claude'}]):
                out = ingest_message(s, mail(from_email='stranger@evil.example'), llm=llm_says(kind))
            self.assertEqual(spawn.call_args_list, [], kind)
            self.assertTrue(s.task_has_tag(out['task_id'], ingest.HOLD_TAG), kind)
            # one whole sentence naming the sender, then where it stands - a state, never an instruction: the row has the button
            note = next(c for c in comments(s, out['task_id']) if c.startswith(ingest.NOT_STARTED))
            self.assertIn('Sam (stranger@evil.example) is not on your domain and you have never written to them', note)
            self.assertNotIn('yourself', note); self.assertNotIn(buttons.label('regular_agent'), note)
            self.assertIn('held for you: Sam (stranger@evil.example) is not on your domain', last_reason(s))

    def test_no_configured_assistant_provider_is_a_visible_hold_not_a_crash(self):
        s = store()
        out, spawned = ingested(s, mail(), 'general', providers=())
        self.assertEqual(spawned, [])
        self.assertIn(f"No AI is set up for an agent to run on yet ({words.name('ai')})", last_reason(s))
        self.assertTrue(any(c.startswith(ingest.NOT_STARTED) for c in comments(s, out['task_id'])))

    def test_coding_with_no_repository_is_started_like_any_coding_work(self):
        """Where it is done is the coding agent's to pick once it starts (repochoice, the owner 2026-11-06): no hold, no question to a
        light model first, nothing about repositories written on the task - only its kind."""
        s = store()
        out, spawned = ingested(s, mail(subject='fix the thing', body='fix the export in the thing'), 'coding',
                                needs_repo_choice=True, repo_reason='two repositories are plausible')
        self.assertNotIn('_choose_then_start', spawned)
        t = s.get_task(out['task_id'])
        self.assertEqual(t['Kind'], 'coding'); self.assertNotIn('repo', str(t.get('Tags') or ''))
        self.assertFalse(any('repositor' in c.lower() for c in comments(s, out['task_id'])))

    def test_a_github_item_keeps_its_own_repository_and_its_hand_promotion(self):
        """PW-093: a pull request belongs to the repository it came from, and github work queues for the owner to promote."""
        from taskuary import terminal
        s = store()
        out, spawned = ingested(s, mail(channel='github', source_name='org/a', no_auto=True,
                                        subject='PR: fix the export', body='fix the export'), 'coding')
        self.assertEqual(spawned, [])
        self.assertEqual(s.get_task(out['task_id'])['Kind'], 'coding')
        self.assertEqual(terminal.guess_repo(s, out['task_id'], {})[0], 'org/a')

    def test_a_second_message_on_the_task_does_not_start_a_second_worker(self):
        s = store()
        out, spawned = ingested(s, mail(), 'general')
        self.assertEqual(spawned, ['_auto_general'])
        from taskuary import general, turnend
        turnend.start(s, out['task_id'])                 # ...as its start set it going (ingest._spawn), its session still coming up
        with mock.patch.object(general, 'start_session') as start:
            out2, spawned2 = ingested(s, mail(external_id='x2', body='Also - can you bring the Q2 numbers?', sent_at='2026-09-06 09:05'), 'general')
        # ...the line is on the task the start opens on, with everything on it (general.to_agent) - never a second start
        self.assertEqual((out2['task_id'], spawned2), (out['task_id'], [])); start.assert_not_called()
        turnend.unstart(s, out['task_id'])

    def test_a_start_that_was_held_or_failed_leaves_the_task_as_untouched_work(self):
        """The router's own notes are pipeline state, not an agent's work: filing such a task deletes it
        as it would any task nothing ran on."""
        from fastapi.testclient import TestClient
        from taskuary import server
        s = store()
        with mock.patch.object(server, 'store', s):
            out, _spawned = ingested(s, mail(), 'general', providers=())     # held: no provider
            self.assertTrue(any(c.startswith(ingest.NOT_STARTED) for c in comments(s, out['task_id'])))
            r = TestClient(server.app).post(f"/api/messages/{out['message_id']}/file", json={'learn': False}).json()
        self.assertTrue(r['taskDeleted']); self.assertIsNone(s.get_task(out['task_id']))


class GateTests(unittest.TestCase):
    def _mid(self, s, frm):
        return s.add_message({'ExternalId': 'x', 'Channel': 'email', 'Subject': 's', 'FromEmail': frm, 'SentAt': '2026-09-06 09:00', 'BodyText': ASK, 'Status': 'routed'})

    def test_the_gate_reads_the_kind_then_its_switch_then_the_sender(self):
        s = store()
        with mock.patch.object(general, 'provider_options', return_value=[{'pick': 'p'}]), mock.patch.object(senders, 'wrote_to', return_value=True):
            self.assertEqual(auto_start_ok(s, mail(), self._mid(s, 'sam@northwind.example'), 'task')[0], False)
            self.assertEqual(auto_start_ok(s, mail(), self._mid(s, 'sam@northwind.example'), 'general')[0], True)
            self.assertEqual(auto_start_ok(s, mail(), self._mid(s, 'sam@northwind.example'), 'coding')[0], True)
        s.set_setting('general_auto_enabled', '0', 't')
        ok, why = auto_start_ok(s, mail(), self._mid(s, 'sam@northwind.example'), 'general')
        self.assertEqual((ok, 'Settings' in why), (False, True))

    def test_a_blocked_general_start_never_pays_for_the_sent_items_search(self):
        s = store(general_auto_enabled='0')
        with mock.patch.object(senders, 'wrote_to') as wrote:
            auto_start_ok(s, mail(from_email='new@else.example'), self._mid(s, 'new@else.example'), 'general')
        wrote.assert_not_called()


class WorkerTests(unittest.TestCase):
    def test_the_assistant_session_gets_the_task_as_its_first_ask_once(self):
        s = store()
        tid = s.create_task({'Title': 'board meeting', 'Summary': ASK, 'Kind': 'general'}, 'triage')
        s.judge_task(tid, {'difficulty': 'hard'}, 'owner')                       # the full agent's start (quick and normal work is the warm agent's)
        session = mock.Mock()
        with mock.patch.object(general, 'start_session', return_value=session) as start, mock.patch.object(general, 'history', return_value=[]):
            ingest._auto_general(s, tid)
        start.assert_called_once(); session.send_prompt.assert_called_once()
        self.assertIn('board meeting', session.send_prompt.call_args[0][0])
        self.assertTrue(any(c == 'The assistant started by itself.' for c in comments(s, tid)))
        with mock.patch.object(general, 'start_session', return_value=session), mock.patch.object(general, 'history', return_value=[{'role': 'owner'}]):
            ingest._auto_general(s, tid)                                          # a live conversation is reused, not re-asked
        session.send_prompt.assert_called_once()
        # ...but a first turn that FAILED left only its own brief: the retry puts the ask again (the night run, 2026-11-09)
        with mock.patch.object(general, 'start_session', return_value=session), \
             mock.patch.object(general, 'history', return_value=[{'role': 'user', 'brief': True}]):
            ingest._auto_general(s, tid)
        self.assertEqual(session.send_prompt.call_count, 2)

    def test_a_failed_start_is_written_on_the_task_as_a_failure(self):
        s = store()
        tid = s.create_task({'Title': 'board meeting', 'Summary': ASK, 'Kind': 'general'}, 'triage')
        with mock.patch.object(general, 'start_session', side_effect=RuntimeError('no CLI login')):
            ingest._auto_general(s, tid)
        self.assertTrue(any(c.startswith("Couldn't start: no CLI login") for c in comments(s, tid)))
        self.assertEqual(s.get_task(tid)['Status'], 'open')

    def test_a_full_house_queues_the_general_task_like_a_coding_one(self):
        from taskuary import terminal
        s = store(auto_sessions='1')
        tid = s.create_task({'Title': 'board meeting', 'Summary': ASK, 'Kind': 'general'}, 'triage')
        s.judge_task(tid, {'difficulty': 'hard'}, 'owner')                       # the full agent's start (quick and normal work is the warm agent's)
        live = mock.Mock(alive=True, subagents=[])
        with mock.patch.dict(terminal.SESSIONS, {'busy': live}, clear=True), mock.patch.object(general, 'start_session') as start:
            ingest._auto_general(s, tid)
        start.assert_not_called()
        self.assertTrue(any(q['TaskId'] == tid for q in s.queued_dispatches()))


    def test_the_owners_own_start_takes_a_queued_start_off_the_queue(self):
        # a full house queued the assistant's start and the owner started it by hand (his starts never wait on the cap): the row stayed, the
        # rail read "queued - starts when a slot frees" over the working assistant, and the drain "started" it again when a slot freed.
        # A coding start leaves the queue whatever the door (terminal.open_session); a chat agent's is the same
        from taskuary import blackboard, funnel, terminal
        s = store(); tid = s.create_task({'Title': 'Take the minutes', 'Kind': 'general', 'Status': 'open'}, 'triage')
        s.enqueue_dispatch(tid, None, 'assistant', '4 agents are already running')
        try:
            general.start_session(s, tid, actor='owner')
            self.assertIsNone(s.get_dispatch(tid))
            self.assertNotEqual(funnel.idle_state(s, tid)['kind'], 'queued')
            # ...a conversation's queued NEXT TURN is not a start: the session opened meanwhile takes it (blackboard.drain)
            s.enqueue_dispatch(tid, None, 'assistant', '4 agents are already running', turn='carry_on')
            general.start_session(s, tid, actor='owner')
            self.assertEqual(s.get_dispatch(tid)['Turn'], 'carry_on')
        finally: general.drop_session(tid)


class SettingsTests(unittest.TestCase):
    def test_fresh_installs_default_both_on_and_an_old_opt_out_is_kept_for_both(self):
        s = MemoryStore()
        self.assertEqual((s.get_settings().get('coding_auto_enabled'), s.get_settings().get('general_auto_enabled')), ('1', '1'))
        s2 = MemoryStore()
        s2.set_setting('coding_auto_enabled', '0', 'owner')
        s2._exec("DELETE FROM setting WHERE Name='general_auto_enabled'")     # an install from before the switch existed
        s2.upgrade_auto_start()
        self.assertEqual(s2.get_settings().get('general_auto_enabled'), '0')
        s3 = MemoryStore(); s3.set_setting('general_auto_enabled', '1', 'owner'); s3.set_setting('coding_auto_enabled', '0', 'owner')
        s3.upgrade_auto_start()
        self.assertEqual(s3.get_settings().get('general_auto_enabled'), '1')  # an explicit choice is never overwritten

    def test_settings_exposes_both_switches(self):
        # the knob table is taskuary/settings_schema.json now - one file for the page and the assistant (2026-09-18)
        from taskuary import settings_schema
        knobs = settings_schema.knobs()
        self.assertIn('general_auto_enabled', knobs); self.assertIn('coding_auto_enabled', knobs)


if __name__ == '__main__':
    unittest.main()
