"""Hooks tell us what an agent is doing - every state the owner asked about, as an EVENT, not a guess.

Until 2026-09-20 we installed four Claude Code events and read a permission out of a notification by
the word "permission". Claude has a hook for the very things the screen could never tell apart: a
turn that died on a rate limit or a token ceiling (StopFailure, with the error type), the agent
asking inside its own TUI (read off its screen; its Notification carries no question), the permission decision itself
(PermissionRequest) and the session ending (SessionEnd). Codex has hooks too now, the same schema.
These tests hold what each event becomes on the record, that the hooks are installed once at user
scope for both CLIs (so setup can do it before any checkout exists), and that the setup flow does so.
"""
import json, os, tempfile, unittest
from types import SimpleNamespace
from unittest import mock

from taskuary import cliinstall, hooks, terminal as term, workerstate as ws, turnend
from taskuary.store import MemoryStore
from taskuary.testing import Factory

CWD = r'C:\code\repo'


def live(tid, sid='run1', cwd=CWD, agent='coding', argv=('claude',), ext_id=''):
    return SimpleNamespace(sid=sid, alive=True, task_id=tid, cwd=cwd, agent=agent, label=agent, argv=list(argv), last=1.0,
                           ext_id=ext_id, started='2026-09-20 09:00:00', typed=[], files=lambda: [], tail=lambda n=3: [],
                           idle=lambda: 0.0, witness=SimpleNamespace(note=lambda n: None), store=None)


class Base(unittest.TestCase):
    def setUp(self):
        self.s = MemoryStore(); self.fx = Factory(self.s)
        self._sessions = dict(term.SESSIONS); term.SESSIONS.clear()
        self.tid = self.fx.task(title='Fix the cron', kind='coding')
        self._bind = mock.patch.object(term, 'bind_ext', lambda t, sid: setattr(t, 'ext_id', sid)); self._bind.start()

    def tearDown(self):
        self._bind.stop(); term.SESSIONS.clear(); term.SESSIONS.update(self._sessions)

    def session(self, argv=('claude',), ext_id='c-sess'):
        t = live(self.tid, argv=argv, ext_id=ext_id); t.store = self.s
        term.SESSIONS['run1'] = t
        return t

    def fire(self, event, cli='claude', sid='c-sess', **fields):
        return hooks.receive({'hook_event_name': event, 'session_id': sid, 'cwd': CWD, **fields}, cli=cli)

    def state(self): return ws.status(self.s, self.tid)


class StopFailureTests(Base):
    def test_a_rate_limit_is_a_stall_the_owner_can_see(self):
        """The screen showed a prompt and we said "waiting on you". It was a wall, not a question."""
        self.session()
        self.fire('StopFailure', error_type='rate_limit', error_message='You have hit your usage limit until 3pm.')
        st = self.state()
        self.assertEqual(st['state'], 'stalled')
        req = st['requests'][-1]
        self.assertEqual(req['kind'], 'stalled')
        self.assertIn('rate limit', req['text']); self.assertIn('3pm', req['text'])
        self.assertIn('rate limit', ws.request_line('coding', req))

    def test_a_stall_outranks_an_older_question(self):
        """A question cannot be answered through a wall; what is actually blocking leads."""
        self.session()
        ws.record(self.s, self.tid, 'run1', 'input_needed', request_id=ws.question_id('abcdef0123', 1), text='Which branch?', source='hook')
        self.assertEqual(self.state()['state'], 'input_needed')
        self.fire('StopFailure', error_type='max_output_tokens', error_message='Output too long.')
        self.assertEqual(self.state()['state'], 'stalled')

    def test_a_stall_clears_when_the_run_speaks_again(self):
        self.session()
        self.fire('StopFailure', error_type='overloaded', error_message='Overloaded.')
        self.assertEqual(self.state()['state'], 'stalled')
        self.fire('Stop', last_assistant_message='Resumed and finished the search.')
        self.assertNotEqual(self.state()['state'], 'stalled'); self.assertEqual(self.state()['requests'], [])

    def test_a_quota_auto_resume_clears_the_stall_too(self):
        self.session()
        self.fire('StopFailure', error_type='rate_limit', error_message='Limit.')
        self.fire('Notification', notification_type='quota_auto_resume_fired', message='Resuming.')
        self.assertEqual(self.state()['requests'], [])


class QuestionAndPermissionTests(Base):
    def test_claudes_waiting_for_your_input_is_never_an_ask(self):
        """The owner's live app, 2026-12-01: he pressed Trust on a task held for a stranger's mail, the agent started, and under its
        "working 4s" stood a card "Claude is waiting for your input" - nothing asked, nothing to press - and the box read "Answer the
        agent's question". Claude's idle_prompt and agent_needs_input carry no question of their own, at a turn's start or after its end:
        no request, no ask in the chat, no "waiting for your input" in the header."""
        from taskuary import taskstate
        self.session()
        self.fire('UserPromptSubmit', prompt='The mail Trust let through')
        for kind, msg in (('idle_prompt', 'Claude is waiting for your input'), ('agent_needs_input', 'Claude is waiting for your input'),
                          ('idle_prompt', ''), ('agent_needs_input', 'Claude needs your input')):
            self.fire('Notification', notification_type=kind, message=msg)
            self.assertEqual((self.state()['state'], self.state()['requests']), ('working', []), kind)
            task = self.s.get_task(self.tid)
            self.assertIsNone(taskstate.asking(self.s, task, term.SESSIONS['run1']), kind)
            self.assertNotEqual(taskstate.status(self.s, task)['word'], 'waiting for your input', kind)
        self.fire('Stop', last_assistant_message='Replied to the sender.')
        self.fire('Notification', notification_type='idle_prompt', message='Claude is waiting for your input')
        self.assertEqual(self.state()['requests'], [])

    def test_a_real_question_is_still_the_questions_card_and_the_notice_never_replaces_it(self):
        """The recorded coding walk, 2026-11-12: a minute after the agent asked, "Claude is waiting for your input" took the ask's place."""
        from taskuary import taskstate
        self.session()
        self.fire('UserPromptSubmit', prompt='Set up the ledger export')
        ws.record(self.s, self.tid, 'run1', 'input_needed', request_id=ws.question_id('abcdef0123', 1), text='Which ledger, 2024 or 2025?', choices=['2024', '2025'], source='hook')
        self.fire('Notification', notification_type='idle_prompt', message='Claude is waiting for your input')
        self.fire('Notification', notification_type='agent_needs_input', message='Claude is waiting for your input')
        st = self.state()
        self.assertEqual((st['state'], [(r['text'], r['choices']) for r in st['requests']]), ('input_needed', [('Which ledger, 2024 or 2025?', ['2024', '2025'])]))
        ask = taskstate.asking(self.s, self.s.get_task(self.tid), term.SESSIONS['run1'])
        self.assertEqual((ask['text'], ask['choices']), ('Which ledger, 2024 or 2025?', ['2024', '2025']))

    def test_a_turn_s_end_lets_go_of_the_start_in_flight(self):
        """The recorded walk, 2026-11-12: a coding task's first turn in its terminal began before its session existed, nothing took the start's
        mark off, and the chat read "working 15m" over his sign-in."""
        from taskuary import general
        self.session(); turnend.start(self.s, self.tid)
        try:
            self.fire('Stop', last_assistant_message='Payworth is on its sign-in page.')
            self.assertFalse(turnend.starting(self.s, self.tid))
        finally: turnend.unstart(self.s, self.tid)

    def test_a_permission_request_names_the_tool_and_its_arguments(self):
        self.session()
        self.fire('PermissionRequest', tool_name='Bash', tool_input={'command': 'rm -rf build'}, tool_use_id='tu1')
        st = self.state()
        self.assertEqual(st['state'], 'approval_needed')
        self.assertEqual(st['requests'][0]['text'], 'run rm -rf build')        # ...the act in plain words (gate.call_words), never the tool's name
        # ...and the tool then RUNNING is the permission having been granted in the pane
        self.fire('PostToolUse', tool_name='Bash', tool_input={'command': 'rm -rf build'}, tool_response={})
        self.assertEqual(self.state()['requests'], [])

    def test_over_acp_a_permission_request_is_no_stop(self):
        """The live shape (2026-11-11): over ACP the adapter asks for every tool and Taskuary's gate answers in code at once, yet Claude's
        hook fired for each ask - "the agent needs your approval: Bash cd ...; timeout 300 ..." stood over a test run for as long as it ran,
        with nothing to press."""
        self.session().acp = True
        self.fire('UserPromptSubmit', prompt='run the tests')
        self.fire('PermissionRequest', tool_name='Bash', tool_input={'command': 'cd ../other; timeout 300 python -m pytest -q 2>&1 | tail -3'})
        self.fire('Notification', notification_type='permission_prompt', message='Claude needs your permission to use Bash')
        self.assertEqual((self.state()['state'], self.state()['requests']), ('working', []))

    def test_the_typed_permission_notification_still_works(self):
        self.session()
        self.fire('Notification', notification_type='permission_prompt', message='Claude needs your permission to use Bash')
        self.assertEqual(self.state()['state'], 'approval_needed')

    def test_asking_the_owner_is_a_question_not_a_permission(self):
        """Claude asks leave to run AskUserQuestion: never "needs your approval: AskUserQuestion {json}" (2026-09-20) - and never a second ask
        beside the questions card its ask hook raised (the owner, 2026-12-01: "there should never be 2 cards of the same thing")."""
        self.session()
        q = {'questions': [{'question': 'alpha or beta?', 'header': 'Name', 'options': [{'label': 'alpha'}, {'label': 'beta'}]}]}
        self.fire('PermissionRequest', tool_name='AskUserQuestion', tool_input=q, tool_use_id='tu2')
        self.fire('PostToolUse', tool_name='AskUserQuestion', tool_input=q, tool_response={'answers': {'alpha or beta?': 'alpha'}})
        self.assertEqual(self.state()['requests'], [])

    def test_the_generic_permission_sentence_never_replaces_the_specific_one(self):
        self.session()
        self.fire('PermissionRequest', tool_name='Edit', tool_input={'file_path': 'server.py'}, tool_use_id='tu3')
        self.fire('Notification', notification_type='permission_prompt', message='Claude needs your permission')
        st = self.state()
        self.assertEqual(len(st['requests']), 1); self.assertIn('Edit', st['requests'][0]['text'])

    def test_an_mcp_elicitation_is_a_question_until_answered(self):
        self.session()
        self.fire('Elicitation', server_name='jira', tool_name='create_issue', prompt='Which project key?', input_type='text')
        self.assertEqual(self.state()['state'], 'input_needed'); self.assertIn('Which project key', self.state()['requests'][0]['text'])
        self.fire('ElicitationResult', server_name='jira', tool_name='create_issue', prompt='Which project key?', response='OPS')
        self.assertEqual(self.state()['requests'], [])


class Inline:
    "A thread that runs where it is started - a read left to the background would be judged after the test looked."
    def __init__(self, target=None, args=(), kwargs=None, **kw): self.go = lambda: target(*args, **(kwargs or {}))
    def start(self): self.go()


class AQuestionInProseIsNoRequest(Base):
    """A turn that ended on a question in its prose records nothing, and no model reads it (the owner, 2026-11-10: nothing is asked on
    the rail). A light model used to read every turn's last message and write "Agent asked you: ..." onto the row in its own wording -
    over a card that already stood in the task with the same ask. A question the agent means the owner to answer is one it ASKS."""
    def setUp(self):
        super().setUp(); self.read = []
        brain = lambda system, user, **kw: self.read.append(user) or '{"asks": true, "question": "Card or bank?"}'
        for p in (mock.patch('taskuary.llm.build_llm', return_value=brain), mock.patch.object(hooks.threading, 'Thread', Inline)):
            p.start(); self.addCleanup(p.stop)

    def test_the_prose_is_read_by_nobody_and_writes_nothing(self):
        self.session()
        self.fire('Stop', last_assistant_message='Two ways to refund this. Should it go to the card or the bank?')
        self.assertEqual((self.read, self.state()['requests']), ([], []))

    def test_a_session_with_ask_owner_asks_by_it_alone_never_by_a_marker_read_off_its_words(self):
        """The owner's live app, 2026-12-01 ("same thing twice"): a Codex with ask_owner was told the marker too, asked by both, and its Stop
        read the words as a second question beside the card. One road: its call (the owner: "remove all second way of doing things")."""
        t = self.session(argv=('codex',)); t.cli, t.mode = 'codex', 'full'
        self.fire('Stop', cli='codex', last_assistant_message='Need a pick. [[TASKUARY-ASK]] Which account? | Card | Bank')
        self.assertEqual(self.state()['requests'], [])

    def test_a_row_an_older_build_wrote_is_no_question(self):
        self.session()
        ws.record(self.s, self.tid, 'run1', 'turn_end', text='Should I also update the docs?', source='hook')
        ws.record(self.s, self.tid, 'run1', 'input_needed', text='Docs too?', source=ws.READ_OFF_PROSE)
        self.assertEqual(self.state()['requests'], [])


class FailedToolTests(Base):
    def test_a_tool_that_failed_closes_its_approval(self):
        """The permission was decided and the run went on; only PostToolUse closed it, so a failed tool left the row
        "waiting for your approval" over a working agent (2026-09-28)."""
        self.session()
        self.fire('PermissionRequest', tool_name='Bash', tool_input={'command': 'npm test'})
        self.assertEqual(self.state()['state'], 'approval_needed')
        self.fire('PostToolUseFailure', tool_name='Bash', tool_input={'command': 'npm test'}, error='exit 1')
        self.assertEqual(self.state()['requests'], [])

    def test_another_claude_in_the_folder_never_speaks_for_a_bound_pane(self):
        """The owner's own CLI beside a resumed coding agent: its question is not the coding agent's."""
        self.session(ext_id='agent-thread')
        out = self.fire('PermissionRequest', sid='owners-own', tool_name='AskUserQuestion',
                        tool_input={'questions': [{'question': 'Build it?', 'options': [{'label': 'yes'}]}]})
        self.assertFalse(out['bound']); self.assertEqual(self.state()['requests'], [])


class OnlyItsOwnSessionTests(Base):
    """2026-09-28: a resumed coding agent pane was claimed by the first hook from ANY claude in the folder - the owner's own
    CLI, then this checkout's other agent - and their questions were drawn as the coding agent asking."""
    def test_a_running_cli_in_the_folder_cannot_claim_an_unnamed_pane(self):
        t = self.session(argv=('codex',), ext_id='')
        for ev in ('UserPromptSubmit', 'Stop', 'Notification', 'PermissionRequest'):
            self.assertFalse(self.fire(ev, cli='codex', sid='owners-own', notification_type='idle_prompt')['bound'], ev)
        self.assertEqual((t.ext_id, ws.events(self.s, self.tid, 'run1')), ('', []))

    def test_a_forked_codex_resume_answers_to_both_its_ids(self):
        """Codex forks a resumed thread: the rollout renames the pane while a hook may still carry the old id."""
        t = self.session(argv=('codex',), ext_id='forked-id'); t.resumed_from = 'asked-id'
        self.assertTrue(self.fire('Stop', cli='codex', sid='asked-id', last_assistant_message='ok')['bound'])
        self.assertTrue(self.fire('Stop', cli='codex', sid='forked-id', last_assistant_message='ok')['bound'])
        self.assertFalse(self.fire('Stop', cli='codex', sid='someone-else', last_assistant_message='ok')['bound'])


class SessionLifeTests(Base):
    def test_session_end_ends_the_run_on_the_record(self):
        self.session()
        self.fire('UserPromptSubmit', prompt='go')
        self.fire('SessionEnd', reason='other')
        self.assertEqual(self.state()['state'], 'disconnected')

    def test_clearing_the_conversation_is_not_the_run_ending(self):
        """/clear fires SessionEnd(reason=clear) while the process very much lives on."""
        self.session()
        self.fire('UserPromptSubmit', prompt='go')
        self.fire('SessionEnd', reason='clear')
        self.assertNotEqual(self.state()['state'], 'disconnected')

    def test_session_start_binds_the_session_before_it_says_anything(self):
        t = self.session(ext_id='')
        self.fire('SessionStart', sid='fresh-id', source='startup')
        self.assertEqual(t.ext_id, 'fresh-id')

    def test_a_pty_that_dies_writes_its_own_ending(self):
        """The one idempotent place that already knows a run ended (release_task) now says so on the
        worker record too - so a question left open by a dead run stops reading as open for ever."""
        self.s.update_task(self.tid, {'Status': 'in_progress'}, 'test')
        self.s.start_run(self.tid, 'coding', 'fix the cron', 'owner')          # a running row, as a live pty leaves one
        ws.record(self.s, self.tid, 'run1', 'input_needed', request_id='q1', text='Staging or prod?', source='hook')
        self.assertEqual(self.state()['state'], 'input_needed')
        term.release_task(self.s, self.tid)
        self.assertEqual(self.state()['state'], 'disconnected')


class CodexTests(Base):
    def test_a_codex_hook_binds_to_the_codex_session_in_that_checkout(self):
        t = self.session(argv=('codex',), ext_id='')
        self.assertTrue(self.fire('SessionStart', cli='codex', sid='thr-1', source='startup')['bound'])
        out = self.fire('Stop', cli='codex', sid='thr-1', last_assistant_message='done the search')
        self.assertTrue(out['bound']); self.assertEqual(t.ext_id, 'thr-1')
        self.assertEqual(ws.events(self.s, self.tid, 'run1')[-1]['Kind'], 'turn_end')

    def test_a_claude_payload_never_binds_to_a_codex_session(self):
        self.session(argv=('codex',), ext_id='')
        self.assertFalse(self.fire('Stop', cli='claude', sid='c-1', last_assistant_message='x')['bound'])

    def test_codex_events_become_the_same_record(self):
        self.session(argv=('codex',), ext_id='thr-1')
        self.fire('UserPromptSubmit', cli='codex', sid='thr-1', prompt='go')
        self.assertEqual(self.state()['state'], 'working')
        self.fire('PermissionRequest', cli='codex', sid='thr-1', tool_name='shell', tool_input={'command': 'git push'})
        self.assertEqual(self.state()['state'], 'approval_needed')
        self.fire('PostToolUse', cli='codex', sid='thr-1', tool_name='shell', tool_input={'command': 'git push'}, tool_response={})
        self.fire('Interrupt', cli='codex', sid='thr-1')
        # ...a stop, recorded as every road records one (turnend.cut): the run goes on, its session the fact of that
        self.assertEqual(ws.events(self.s, self.tid, 'run1')[-1]['Kind'], 'stopped')
        self.assertTrue(self.state()['live']); self.assertIsNone(ws.ended(self.s, self.tid))
        self.fire('SessionEnd', cli='codex', sid='thr-1', reason='other')
        self.assertEqual(self.state()['state'], 'disconnected')


class CodexSpoolTests(Base):
    """Codex's hook cannot reach the network on this box, sandbox on or off (measured 2026-09-20), while a
    file write from a hook succeeds every time. So the hook appends its stdin to a spool and we tail it."""

    def test_the_spool_is_decoded_however_cmd_wrote_it(self):
        utf16 = b'\xff\xfe' + json.dumps({'a': 1}).encode('utf-16-le') + '\r\n'.encode('utf-16-le')
        utf8 = (json.dumps({'b': 2}) + '\n').encode('utf-8')
        self.assertEqual([json.loads(l) for l in hooks.decode_spool(utf8 + utf16 + utf16)], [{'b': 2}, {'a': 1}, {'a': 1}])

    def test_spooled_payloads_reach_the_codex_session(self):
        t = self.session(argv=('codex',), ext_id='')
        raw = b'\xff\xfe' + (json.dumps({'hook_event_name': 'SessionStart', 'session_id': 'thr-9', 'cwd': CWD, 'source': 'startup'}) + '\r\n'
                             + json.dumps({'hook_event_name': 'Stop', 'session_id': 'thr-9', 'cwd': CWD, 'last_assistant_message': 'ok'})
                             + '\r\n').encode('utf-16-le')
        self.assertEqual(hooks.CodexSpool('unused').feed(raw), 2)
        self.assertEqual(t.ext_id, 'thr-9')
        self.assertEqual(ws.events(self.s, self.tid, 'run1')[-1]['Kind'], 'turn_end')

    def test_the_codex_hook_command_appends_stdin_to_the_spool(self):
        cmd = hooks.codex_command(r'C:\Users\me\.taskuary\hooks\codex.jsonl')
        self.assertIn('codex.jsonl', cmd); self.assertNotIn('curl', cmd); self.assertNotIn('http', cmd)


class InstallTests(unittest.TestCase):
    def test_claude_hooks_install_once_at_user_scope_with_every_event(self):
        with tempfile.TemporaryDirectory() as home:
            p = os.path.join(home, '.claude', 'settings.json')
            os.makedirs(os.path.dirname(p)); json.dump({'theme': 'dark', 'hooks': {'Stop': [{'hooks': [{'type': 'command', 'command': 'say done'}]}]}}, open(p, 'w'))
            self.assertTrue(hooks.install_user('claude', base='http://127.0.0.1:1', token='t', home=home))
            cur = json.load(open(p, encoding='utf-8'))
            self.assertEqual(cur['theme'], 'dark')                                           # nothing else touched
            for ev in hooks.EVENTS: self.assertTrue(any(hooks.MARK in h['command'] for g in cur['hooks'][ev] for h in g['hooks']), ev)
            for ev in ('StopFailure', 'PermissionRequest', 'SessionEnd', 'SessionStart', 'Elicitation'): self.assertIn(ev, hooks.EVENTS)
            self.assertTrue(any(h['command'] == 'say done' for g in cur['hooks']['Stop'] for h in g['hooks']))   # theirs kept
            self.assertFalse(hooks.install_user('claude', base='http://127.0.0.1:1', token='t', home=home))     # idempotent

    def test_uninstall_takes_every_hook_of_ours_back_and_keeps_theirs(self):
        """A fresh-machine walk, 2026-12-21: uninstalled, Taskuary left its hooks in his CLIs - Claude's browser gate blocks on failure, and its
        fallback lived in the folder just deleted. Every entry of ours goes from each CLI's file; his own entries and settings stay."""
        with tempfile.TemporaryDirectory() as home:
            p = os.path.join(home, '.claude', 'settings.json')
            os.makedirs(os.path.dirname(p)); json.dump({'theme': 'dark', 'hooks': {'Stop': [{'hooks': [{'type': 'command', 'command': 'say done'}]}]}}, open(p, 'w'))
            for cli in ('claude', 'codex', 'copilot'): self.assertTrue(hooks.install_user(cli, base='http://127.0.0.1:1', token='t', home=home))
            with mock.patch.dict(os.environ, {'APPDATA': ''}): self.assertTrue(hooks.install_user('devin', base='http://127.0.0.1:1', token='t', home=home))
            self.assertEqual(len(hooks.remove_user(home)), 4)
            cur = json.load(open(p, encoding='utf-8'))
            self.assertEqual(cur, {'theme': 'dark', 'hooks': {'Stop': [{'hooks': [{'type': 'command', 'command': 'say done'}]}]}})
            self.assertNotIn('hooks', json.load(open(os.path.join(home, '.codex', 'hooks.json'), encoding='utf-8')))
            self.assertFalse(os.path.exists(os.path.join(home, '.copilot', 'hooks', 'taskuary.json')))
            self.assertEqual(hooks.remove_user(home), [])                                     # nothing of ours left

    def test_a_project_install_retires_our_old_entries_so_nothing_fires_twice(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertTrue(hooks.install(d, base='http://127.0.0.1:1'))                     # the legacy per-checkout file
            self.assertTrue(hooks.retire_project(d))
            cur = json.load(open(os.path.join(d, '.claude', 'settings.local.json'), encoding='utf-8'))
            self.assertFalse(any(hooks.MARK in h.get('command', '') for lst in cur.get('hooks', {}).values() for g in lst for h in g.get('hooks', [])))
            self.assertFalse(hooks.retire_project(d))                                        # nothing left to retire

    def test_codex_hooks_install_at_user_scope_within_its_three_second_clamp(self):
        with tempfile.TemporaryDirectory() as home:
            self.assertTrue(hooks.install_user('codex', base='http://127.0.0.1:1', token='t', home=home))
            cur = json.load(open(os.path.join(home, '.codex', 'hooks.json'), encoding='utf-8'))
            for ev in hooks.CODEX_EVENTS:
                for g in cur['hooks'][ev]:
                    for h in g['hooks']:
                        self.assertIn(hooks.CODEX_MARK, h['command']); self.assertLessEqual(h['timeout'], 3)
                        self.assertNotIn('NUL', h['command'])          # not a device under Codex's shell: an illegal file name

    def test_setup_installs_the_hooks_right_after_the_cli(self):
        with mock.patch.object(cliinstall, 'plan', return_value=[{'how': 'script', 'cmd': ['x'], 'timeout': 1}]), \
             mock.patch.object(cliinstall, '_run', return_value=(0, 'ok')), \
             mock.patch.object(cliinstall, 'find', return_value=r'C:\bin\claude.cmd'), \
             mock.patch.object(cliinstall, 'ensure_on_path'), \
             mock.patch.object(cliinstall, 'broken', return_value=''), \
             mock.patch.object(hooks, 'install_user') as inst:
            self.assertEqual(cliinstall.install('claude')['phase'], 'done')
        self.assertEqual(inst.call_args.args[0], 'claude')


class SpoolWithoutItsMarkTests(__import__('unittest').TestCase):
    """cmd writes the UTF-16 mark ONCE, at the spool's start; the tailer reads on from where it stopped, so every later chunk
    comes without it. Decoded as UTF-8, a payload with one curly quote or bullet broke and was dropped - codex's Stop among
    them, and TQ-0887 sat at "agent working" over a finished pane (2026-09-30)."""
    def test_a_utf16_chunk_without_its_mark_is_read(self):
        from taskuary.hooks import decode_spool
        import json
        line = '{"hook_event_name":"Stop","last_assistant_message":"it’s done • [[TASKUARY-ASK]] which account?"}\n'
        wide = line.encode('utf-16-le')
        for chunk in (wide, b'\x00' + wide):          # on the character grid, and one byte off it
            got = [json.loads(l) for l in decode_spool(chunk)]
            self.assertEqual(got[0]['hook_event_name'], 'Stop')
            self.assertIn('’', got[0]['last_assistant_message'])

    def test_utf8_is_left_as_it_was(self):
        from taskuary.hooks import decode_spool
        self.assertEqual(decode_spool('{"a":"café —"}\n'.encode('utf-8')), ['{"a":"café —"}'])


def test_an_idle_notice_the_hook_wrote_long_ago_never_draws_as_a_question(tmp_path):
    """The owner's live app, 2026-12-13: under his real question stood a second card, "Claude is waiting for your input", answered - drawn
    from rows the hook wrote before Claude's idle notice stopped being an ask. Opened, the store no longer holds one."""
    from taskuary import chatlog, workerstate as ws
    from taskuary.store import SQLiteStore, IDLE_NOTICE
    s = SQLiteStore(str(tmp_path / 't.db'))
    tid = s.create_task({'Title': 'QA sign-in', 'Kind': 'coding', 'Status': 'open'}, 'owner')
    s.cx.execute("INSERT INTO worker_event (TaskId, Sid, Kind, RequestId, Text, Source, CreatedAt) VALUES (?,?,?,?,?,?,?)",
                 (tid, 's1', 'input_needed', 'r1', IDLE_NOTICE, 'hook', '2026-09-23 14:42:37')); s.cx.commit(); s.close()
    s = SQLiteStore(str(tmp_path / 't.db'))
    try:
        assert not [e for e in ws.events(s, tid) if e['Text'] == IDLE_NOTICE]
        assert not chatlog.asked_in(s, tid, [{'id': 't1'}])
    finally: s.close()


@unittest.skipIf(os.name != 'nt', 'the user PATH in the registry')
def test_uninstall_takes_its_bin_folder_off_his_path_and_nothing_else():
    import winreg
    from taskuary import uninstall
    from taskuary.cliinstall import bin_dir
    store = {'Path': (r'C:\Tools;' + str(bin_dir()) + r';%USERPROFILE%\bin', winreg.REG_EXPAND_SZ)}
    class Key:
        def __enter__(self): return self
        def __exit__(self, *a): return False
    with mock.patch.object(winreg, 'OpenKey', lambda *a: Key()), \
         mock.patch.object(winreg, 'QueryValueEx', lambda k, n: store[n]), \
         mock.patch.object(winreg, 'SetValueEx', lambda k, n, r, kind, v: store.__setitem__(n, (v, kind))):
        assert uninstall.path() == ''
    assert store['Path'] == (r'C:\Tools;%USERPROFILE%\bin', winreg.REG_EXPAND_SZ)


@unittest.skipIf(os.name != 'nt', "the agents' Windows user")
def test_uninstall_never_asks_for_an_admin_yes_from_its_hidden_process(tmp_path):
    """A fresh-machine uninstall, 2026-12-21: the clean-up asked Windows for the admin yes from the hidden process the uninstaller waits on -
    the prompt only blinked in the taskbar and "Uninstalling Taskuary..." stood for good. It writes the elevated step for the uninstaller,
    which asks from its own window; it never elevates itself."""
    from taskuary import hooks, sandbox_win, sandboxsetup, uninstall
    out = tmp_path / 'wall-args.txt'
    with mock.patch.object(hooks, 'remove_user', return_value=True), mock.patch.object(uninstall, 'path', return_value=''), \
         mock.patch.object(sandboxsetup, '_elevate', side_effect=AssertionError('elevated from the hidden process')), \
         mock.patch.object(sandbox_win, 'sid', return_value=b'S'), mock.patch.object(sandbox_win, 'user_name', return_value='tq-agent-alex'):
        assert uninstall.main(['--wall-args', str(out)]) == 0
    a = out.read_text(encoding='utf-8')
    assert a.startswith('-m taskuary.sandbox_win uninstall --user ') and '--agent-home' in a
    with mock.patch.object(hooks, 'remove_user', return_value=True), mock.patch.object(uninstall, 'path', return_value=''), \
         mock.patch.object(sandbox_win, 'sid', return_value=None):
        assert uninstall.main(['--wall-args', str(out)]) == 0
    assert out.read_text(encoding='utf-8') == '', 'no agents\' user: nothing to elevate'
