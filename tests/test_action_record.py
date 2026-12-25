"""One record of an act an agent asks for (the spine audit, 2026-11-09).

What an agent may ask for was two lists that had drifted: the marker's refused a held step, the tool's did not - an agent could file its
own "held step" and have the owner's Approve run it. A press that FAILED lived only in the answer to that press: after a reload the card
stood as if never pressed, and the agent was told nothing. An approved held step told only an agent that was running - one that rested was
left asleep. The owner's words typed into an empty merge box went nowhere. Invented people."""
import json, time, unittest
from types import SimpleNamespace
from unittest import mock

from taskuary import agenttools, card, events, general, proposals, shellgate as sg, terminal as term, turnend, verdicts
from taskuary.store import MemoryStore, task_ref
from taskuary.testing import Factory, ran_by
from tests.waiting import until, stays


def next_turn(s, tid) -> str: return events.take(s, tid)[0]      # what the agent's next turn is told

HELD = r'C:\work\ledger'
SAID = 'https://github.com/northwind/ledger/pull/12#issuecomment-1'


class WhatAnAgentMayAsk(unittest.TestCase):
    def test_the_tool_and_the_marker_refuse_the_same_acts(self):
        self.assertLessEqual(set(proposals.HELD_ACTS), set(proposals.NOT_ASKED), 'a held step is raised by its hook, never asked for')
        for a in proposals.NOT_ASKED:
            with self.subTest(a):
                ask = {'action': a, 'sid': 'run1', 'command': 'git push origin main', 'args': ['click', '@e1']}
                with self.assertRaises(ValueError): agenttools.proposal_of(ask)
                self.assertEqual(proposals.parse(f'{proposals.MARK} {json.dumps(ask)}'), [])

    def test_what_the_marker_takes_the_tool_takes(self):
        # a push straight onto the base was the mark's to ask and the tool's "owner's own act" - the agent left nothing to ask with
        for a in set(proposals.ACTIONS) - set(proposals.NOT_ASKED):
            with self.subTest(a):
                self.assertEqual(proposals.parse(f'{proposals.MARK} {json.dumps({"action": a})}')[0]['action'], a)
                self.assertEqual(agenttools.proposal_of({'action': a, 'text': '# T\nwhen: w\nsteps: s'})['action'], a)

    def test_neither_lets_an_agent_mark_its_own_ask(self):
        ask = {'action': 'comment_issue', 'body': 'Fixed in the next release.', 'closeout': True, 'flow_run': {'run': 1}}
        want = {'action': 'comment_issue', 'body': 'Fixed in the next release.'}
        self.assertEqual(agenttools.proposal_of({**ask, 'task_id': 4}), want)
        self.assertEqual(proposals.parse(f'{proposals.MARK} {json.dumps(ask)}'), [want])


class Acts(unittest.TestCase):
    def setUp(self):
        self.s = MemoryStore(); self.tid = Factory(self.s).task('Answer the review on the ledger fix')

    def action(self, p):
        rid = Factory(self.s).review(self.tid, kind='action', reason='The agent asks', draft=json.dumps(p))
        return self.s.get_review(rid if isinstance(rid, int) else rid['ReviewId'])

    def answered(self):
        self.s.add_comment(self.tid, 'assistant', general.ASSISTANT_TYPE, 'The comment is ready - press Approve.')
        self.s._exec("UPDATE comment SET CreatedAt='2000-01-01 00:00:00' WHERE TaskId=?", (self.tid,))


class EveryPressOfTheOwnersIsSaidInWords(Acts):
    """A press with no phrase of its own is said by its audit row's bare name (general.presses): the chat read "You check back cancelled.",
    "You merged from task.", "You closed out.", and - on the task a break-out made - "You split from task." (the stress round, 2026-11-10)."""
    def lines(self, tid=None): return [m['content'][0]['text'] for m in general.press_lines(self.s, tid or self.tid)]

    def test_a_check_back_taken_off_and_a_merge_say_what_they_were(self):
        from datetime import date, timedelta
        from taskuary import checkback, reshape
        checkback.set_check(self.s, self.tid, (date.today() + timedelta(days=3)).isoformat(), 'see whether Erin answered', 'assistant')
        checkback.cancel(self.s, self.tid, 'owner')
        self.assertEqual(self.lines(), ['You took off the check-back - see whether Erin answered.'])
        f = Factory(self.s); other = f.task('Seats again'); f.message(other, from_name='Erin Blake', body='And the seats?')
        reshape.merge_tasks(self.s, other, self.tid, 'owner')
        self.assertEqual(self.lines()[-1], f'You merged {task_ref(other)} into this task.')
        self.assertEqual(self.lines(other), [f'You merged this task into {task_ref(self.tid)}.'])

    def test_the_x_on_a_turn_is_one_press_whatever_agent_works_it(self):
        # ...a general chat's turn stopped read "cancelled" as a failure, a coding one's nothing at all (the side-by-side walk, 2026-11-11)
        chat = SimpleNamespace(stop=lambda: True); turnend.STOPPED_AT.clear()      # ...each test's task numbers start again at 1
        with mock.patch.object(general, 'session_for', return_value=chat): self.assertTrue(turnend.stop(self.s, self.tid))
        turnend.STOPPED_AT.clear()                     # ...another turn, on another agent: its own stop (a stop is heard once a turn)
        with mock.patch.object(general, 'session_for', return_value=None), mock.patch.object(turnend, '_cancel', return_value=True):
            self.assertTrue(turnend.stop(self.s, self.tid))
        turnend.STOPPED_AT.clear()
        with mock.patch.object(general, 'session_for', return_value=None), mock.patch.object(turnend, '_cancel', return_value=False):
            self.assertFalse(turnend.stop(self.s, self.tid), 'nothing at work: nothing stopped, nothing said')
        self.assertEqual(self.lines(), ['You stopped the agent.', 'You stopped the agent.'])

    def test_a_stopped_turn_is_a_turn_in_the_chat(self):
        # the overnight walk, 2026-11-11: a general turn he stopped filed no answer, so the page it showed stood under his line with no AGENT
        # head, where a coding chat keeps "AGENT · ran 1s" - the turn stands, ended at the stop, between his line and the press
        self.s.add_comment(self.tid, 'owner', general.USER_TYPE, 'Start the draft for Paula Vance')
        self.s._exec("UPDATE comment SET CreatedAt='2000-01-01 00:00:00' WHERE TaskId=?", (self.tid,))
        with mock.patch.object(general, 'session_for', return_value=SimpleNamespace(stop=lambda: True)): turnend.stop(self.s, self.tid)
        shown = [(m['role'], bool(m.get('press'))) for m in general.shown_history(self.s, self.tid)]
        self.assertEqual(shown[-3:], [('user', False), ('assistant', False), ('user', True)])

    def test_the_task_a_break_out_made_says_where_it_came_from(self):
        f = Factory(self.s); f.message(self.tid, from_name='Erin Blake', body='Where is the Payworth invoice?')
        mid = f.message(self.tid, from_name='Erin Blake', body='Also, can we renew the Trainly seats?')
        q = proposals.queue(self.s, self.tid, {'action': 'break_out', 'title': 'Renew the Trainly seats', 'messages': [f'm{mid}'], 'why': 'another matter'}, 'agent')
        with mock.patch.object(verdicts, 'told'): out = verdicts.decide(self.s, self.s.get_review(q['reviewId']), 'approve')
        self.assertEqual(self.lines(out['result']['task']), [f'You made this task from part of {task_ref(self.tid)}.'])
        # ...ONE PRESS, SAID ONCE (the stress round, 2026-11-10): on the task it was pressed on, the split the card ran wrote its own row in the
        # owner's name - a second line beside the pressed card, and told twice in the agent's next turn ("split part of it off" and "pressed
        # Approve on rv1"). What a card's press did is that card's
        self.assertEqual(self.lines(), [], 'the pressed card says it - no line of its own beside it')
        self.answered()
        self.assertEqual(next_turn(self.s, self.tid).count(f"Card rv{q['reviewId']} "), 2, 'raised, then done - each once, by its card')
        self.assertIn(card.view(self.s, self.s.get_review(q['reviewId']))['words'], next_turn(self.s, self.tid))

    def test_a_pull_request_opened_or_a_push_made_by_their_own_press_says_what_it_was(self):
        "The task's own Publish (server /land) writes ci's rows in the owner's name: with no phrase they read \"You pr opened.\"."
        self.s.audit('task', self.tid, 'pr_opened', 'owner', detail={'repo': 'northwind/ledger', 'number': 12})
        self.s.audit('task', self.tid, 'pushed_direct', 'owner', detail={'repo': 'northwind/ledger', 'base': 'main', 'sha': 'abc1234def', 'commits': 2})
        self.assertEqual(self.lines(), ['You opened draft pull request northwind/ledger#12.', 'You pushed 2 commits straight onto main (abc1234).'])

    def test_a_pull_request_his_card_opened_is_said_by_that_card_never_again_as_a_line(self):
        """Walk 28 (G1): "✓ Opened the pull request" on the card, then "You opened draft pull request northwind/ledger#7." under it. The PR his
        card's press opened is that card's act: no line besides, and its agent hears it as the card's event, as any card's press."""
        from taskuary import ci, github, landing
        plan = {'repo': 'northwind/ledger', 'branch': 'fix-rounding', 'base': 'main', 'title': 'Fix rounding', 'cwd': '.'}
        with mock.patch.object(landing, '_push_as_agent', return_value=(0, '', '')), mock.patch.object(ci, '_conn', return_value={'Secret': 'x'}), \
             mock.patch.object(github, 'open_pr', return_value={'number': 7, 'url': 'https://github.example/northwind/ledger/pull/7'}), \
             mock.patch.object(ci, '_save_pr'):
            ci.push_and_open(self.s, self.tid, plan, 'body', 'owner', review=41)
            self.assertEqual(self.lines(), [], 'said by its card only')
            ci.push_and_open(self.s, self.tid, plan, 'body', 'owner')          # ...the task's own Publish, no card: its line, as before
        self.assertEqual(self.lines(), ['You opened draft pull request northwind/ledger#7.'])

    def test_their_own_typed_line_and_a_close_out_that_went_are_no_line_of_their_own(self):
        from taskuary import waitroom
        with mock.patch.object(waitroom, 'deliver', return_value={'delivered': 0, 'state': 'held'}): waitroom.add(self.s, self.tid, 'also check the Spendly export', 'owner')
        proposals.closed_out(self.s, self.tid, 'owner', 'Closed out.')
        self.assertEqual(self.lines(), [], 'the note is their bubble, and the close-out card says it went')


class AnActOnTheLinkedIssueNeedsOne(Acts):
    """A comment or a close "on the linked issue", proposed on a task that came from mail, passed every check and stood as a card whose
    Approve could only fail (the stress round, 2026-11-10)."""
    def ask(self, tid, a):
        miss = []
        return proposals.queue(self.s, tid, {'action': a, 'body': 'Fixed.', 'why': 'x'}, 'agent', refused=miss), miss

    def test_it_is_refused_at_the_door_with_the_other_road(self):
        for a in ('comment_issue', 'close_issue'):
            with self.subTest(a):
                q, miss = self.ask(self.tid, a)
                self.assertIsNone(q); self.assertIn(proposals.NO_LINK, miss[0]); self.assertIn('run_tool', miss[0])
        self.assertEqual(self.s._rows("SELECT 1 x FROM review WHERE TaskId=? AND Kind='action'", (self.tid,)), [], 'no card that cannot run')

    def test_a_task_from_an_issue_takes_it(self):
        # ...with the GitHub card's own switches off, as they ship (the owner, 2026-11-25: "classic example of saying it can't do something"):
        # 'Reply to issue/PR authors' and 'GitHub is the issue tracker' decide what Taskuary does by itself - the card is his press
        tid = Factory(self.s).task('Export drops a row', source='github', SourceRef='https://github.com/northwind/ledger/issues/7')
        self.s.save_connector({'Type': 'github', 'Name': 'GitHub', 'Active': 1, 'ConfigJson': json.dumps({'reply_comments': False, 'use_as_tracker': False})}, 'owner')
        for a in ('comment_issue', 'close_issue'):
            with self.subTest(a):
                q, miss = self.ask(tid, a)
                self.assertTrue(q, miss); self.assertEqual(miss, [])
        self.assertEqual(proposals.linked(self.s, tid), ('northwind/ledger', 7))

    def test_a_repos_batch_of_one_takes_the_item_its_mail_names(self):
        # ...the real-data walk, 2026-12-08: "1 pull request on <repo>" - a repo's batch, its PR on its one item - refused a comment on that PR
        # ("this task carries no GitHub issue/PR"), and the agent asked for its own shell's gh instead
        tid = Factory(self.s).task('1 pull request on northwind/ledger', source='github', SourceRef='batch:github:northwind/ledger')
        def item(n): self.s.add_message({'TaskId': tid, 'ExternalId': f'gh:northwind/ledger#{n}@be0fcf7990e8', 'ConversationId': f'gh:northwind/ledger#{n}',
                                         'Channel': 'github', 'Subject': f'northwind/ledger#{n} Export drops a row', 'BodyText': '[pull request by erin]', 'Status': 'routed'})
        item(280)
        self.assertEqual(proposals.linked(self.s, tid), ('northwind/ledger', 280))
        q, miss = self.ask(tid, 'comment_issue')
        self.assertTrue(q, miss)
        item(281)
        self.assertIsNone(proposals.linked(self.s, tid), 'two items: which one is not guessed')


class APressThatFailed(Acts):
    WHY = 'GitHub refused it: the token may not comment on northwind/ledger'
    def fail(self, rv, why=None):
        with mock.patch.object(proposals, '_run', side_effect=RuntimeError(why or self.WHY)), mock.patch.object(proposals, 'validate', return_value=(True, 'comment')):
            return verdicts.decide(self.s, rv, 'approve')

    def test_is_kept_on_its_settled_card(self):
        rv = self.action({'action': 'comment_issue', 'body': 'Fixed.'})
        out = self.fail(rv)
        self.assertEqual((out['ok'], out['status'], out['send_error']), (False, 'superseded', self.WHY))
        now = self.s.get_review(rv['ReviewId'])
        # ...over, with its error (the owner, 2026-11-16: no Try again - the agent sets up what goes next): a reload draws it failed
        self.assertEqual((now['Status'], now['ActError']), ('superseded', self.WHY))
        self.assertTrue(self.fail(now, 'GitHub is not answering').get('already'), 'nothing on it presses again')

    def test_wakes_its_agent_at_once_and_is_not_said_again(self):
        self.answered(); rv = self.action({'action': 'comment_issue', 'body': 'Fixed.'})
        told = []
        ses = SimpleNamespace(send_prompt=lambda text, **kw: told.append(text))
        with mock.patch.object(general, 'start_session', return_value=ses), mock.patch.object(general, 'handles', return_value=True):
            self.fail(rv)
            until(lambda: told, 5)
        self.assertEqual(told, [''], 'woken with no words of its own: its turn is told the events')
        said = next_turn(self.s, self.tid)
        self.assertIn(f"Card rv{rv['ReviewId']}", said); self.assertIn(card.view(self.s, self.s.get_review(rv['ReviewId']))['words'], said); self.assertIn('the token may not comment', said)

    def test_where_no_agent_could_be_told_it_is_said_with_the_owners_next_line(self):
        self.answered(); rv = self.action({'action': 'comment_issue', 'body': 'Fixed.'})
        with mock.patch.object(general, 'to_agent', return_value=''): self.fail(rv)
        did = next_turn(self.s, self.tid)
        self.assertIn(f"rv{rv['ReviewId']}", did); self.assertIn(card.view(self.s, self.s.get_review(rv['ReviewId']))['words'], did); self.assertIn('the token may not comment', did)

    def test_a_held_step_that_failed_says_so_on_its_row(self):
        sg.check(self.s, self.tid, 'run1', 'git push origin fix-export', 'Bash', HELD)
        [rv] = self.s._rows("SELECT * FROM review WHERE TaskId=? AND Kind='action' AND Status='pending'", (self.tid,))
        run = ran_by(lambda *a, **k: SimpleNamespace(returncode=1, stdout='', stderr='remote: Permission to northwind/ledger denied'))
        with mock.patch.object(sg.os.path, 'isdir', lambda p: p == HELD), run:
            self.assertFalse(verdicts.decide(self.s, rv, 'approve')['ok'])
        self.assertIn('Permission to northwind/ledger denied', self.s.get_review(rv['ReviewId'])['ActError'])


class APressARestartCut(Acts):
    """Taskuary restarted while a pressed act ran - a public comment going up, a push. Its only guard was in memory: the next start drew the
    card waiting as if never pressed, Approve lit, so a second press ran it twice, and its agent heard nothing of the first. Invented people."""
    def cut(self, rv):
        import threading
        going, hold = threading.Event(), threading.Event()
        class Gone(BaseException): pass                       # the old process: it never comes back to settle the card
        def run(*a, **k): going.set(); hold.wait(5); raise Gone()
        def press():
            try: verdicts.decide(self.s, rv, 'approve')
            except Gone: pass
        with mock.patch.object(proposals, '_run', run), mock.patch.object(proposals, 'validate', return_value=(True, 'comment')), \
                mock.patch.object(general, 'to_agent', return_value=''):
            t = threading.Thread(target=press, daemon=True); t.start()
            self.assertTrue(going.wait(5))
            term.recover_after_restart(self.s)                # what the next start reads: the act under way, its process gone
            now = self.s.get_review(rv['ReviewId'])
            hold.set(); t.join(5)
        return now

    def test_its_card_says_it_was_cut_and_may_have_gone(self):
        rv = self.action({'action': 'comment_issue', 'body': 'Fixed.'})
        now = self.cut(rv)
        self.assertEqual(now['Status'], 'pending', 'his to press again, or not - never settled as if it ran or failed')
        self.assertIn('Cut short when Taskuary restarted', now['ActError'] or '')
        self.assertIn('may have', now['ActError'])

    def test_its_agent_hears_it_may_have_gone_never_that_nothing_was_done(self):
        self.answered(); rv = self.action({'action': 'comment_issue', 'body': 'Fixed.'})
        self.cut(rv)
        did = next_turn(self.s, self.tid)
        self.assertIn(f"rv{rv['ReviewId']}", did); self.assertIn(card.view(self.s, self.s.get_review(rv['ReviewId']))['words'], did)
        self.assertNotIn('Nothing of', did)

    def test_a_press_that_finished_before_the_restart_is_not_cut(self):
        rv = self.action({'action': 'comment_issue', 'body': 'Fixed.'})
        with mock.patch.object(proposals, '_run', side_effect=RuntimeError('GitHub refused it')), mock.patch.object(proposals, 'validate', return_value=(True, 'comment')):
            verdicts.decide(self.s, rv, 'approve')
        term.recover_after_restart(self.s)
        self.assertEqual(self.s.get_review(rv['ReviewId'])['ActError'], 'GitHub refused it')


class AnApprovedHeldStepWakesItsAgent(Acts):
    def setUp(self):
        super().setUp()
        sg.check(self.s, self.tid, 'run1', "gh pr comment 12 --body 'Thanks - merged after the fix'", 'Bash', HELD)
        [self.rv] = self.s._rows("SELECT * FROM review WHERE TaskId=? AND Kind='action' AND Status='pending'", (self.tid,))

    def press(self, verb, told):
        ses = SimpleNamespace(send_prompt=lambda text, **kw: told.append((text, kw)))
        run = ran_by(lambda *a, **k: SimpleNamespace(returncode=0, stdout=SAID, stderr=''))
        with mock.patch('taskuary.workerstate._live', return_value=None), mock.patch.object(sg.os.path, 'isdir', lambda p: p == HELD), run, \
             mock.patch.object(general, 'start_session', return_value=ses), mock.patch.object(general, 'handles', return_value=True):
            self.assertTrue(verdicts.decide(self.s, self.rv, verb)['ok'])
            # ...a yes ends with its agent told, or the task saying nobody was; a no wakes nobody (a bounded look)
            if verb == 'approve': until(lambda: told or any('No agent is running' in n for n in self.notes()), 5)
            else: stays(lambda: not told, .3)

    def notes(self): return [c['Body'] for c in self.s.list_comments(self.tid, internal=True) if c.get('Actor') == 'taskuary']

    def test_a_resting_agent_that_answered_is_started_on_what_it_did(self):
        self.answered(); told = []
        self.press('approve', told)
        [(text, kw)] = told
        self.assertFalse(kw.get('as_owner', True), "Taskuary's words, never the owner's line")
        self.assertEqual(text, '', 'woken with no words of its own: its turn is told the events')
        said = next_turn(self.s, self.tid)
        self.assertIn('The owner approved it', said); self.assertIn(SAID, said)
        self.assertFalse(any('No agent is running' in n for n in self.notes()), 'it was told: the task does not say nobody was')

    def test_a_step_dismissed_wakes_nobody(self):
        self.answered(); told = []
        self.press('reject', told)
        self.assertEqual(told, [], 'a no is heard with the owner\'s next line - it starts no turn')
        # his no is on its card and kept for the agent's next turn as his own (browsergate._no): the task no longer says nobody was told
        self.assertFalse(any('No agent is running' in n for n in self.notes()))
        said = next_turn(self.s, self.tid)
        self.assertIn(f"rv{self.rv['ReviewId']}", said); self.assertIn('NOT done', said)

    def test_with_no_agent_ever_on_it_the_task_says_nobody_was_told(self):
        told = []
        self.press('approve', told)
        self.assertEqual(told, []); self.assertTrue(any('No agent is running' in n for n in self.notes()))


class APartThatIsAnotherJob(Acts):
    """Triage joined a second matter to the task - a chat line, a mail on another subject. The agent asks to break it out through the one
    record every ask of its takes; the owner's press runs the task page's own split. It had no way to ask: the mix-up came back as prose."""
    def setUp(self):
        super().setUp()
        f = Factory(self.s)
        self.fix = f.message(self.tid, from_name='Erin Blake', subject='Ledger fix review', body='Two comments on the rounding change.')
        self.other = f.message(self.tid, from_name='Ray Colton', subject='Parking permits', body='Can you renew the two parking permits by Friday?')
        self.s._write_checklist(self.tid, [{'id': 'a1', 'text': 'Answer the review'}, {'id': 'b2', 'text': 'Renew the parking permits'}], 'triage')
        self.ask = {'action': 'break_out', 'title': 'Renew the parking permits', 'summary': 'Ray asks for two permits renewed by Friday.',
                    'messages': [f'm{self.other}'], 'items': ['b2'], 'why': 'the permits have nothing to do with the ledger review'}

    def queue(self, **kw):
        q = proposals.queue(self.s, self.tid, agenttools.proposal_of({**self.ask, **kw, 'task_id': self.tid}), refused=(why := []))
        return (q and self.s.get_review(q['reviewId'])), why

    def test_it_is_a_card_that_says_what_goes_and_moves_nothing(self):
        rv, _ = self.queue()
        p = json.loads(rv['DraftText'])
        self.assertEqual((rv['Kind'], rv['Status'], p['messages'], p['items']), ('action', 'pending', [self.other], ['b2']))
        self.assertIn('move 1 message and 1 to-do to a task of its own, "Renew the parking permits"', rv['Reason'])
        self.assertIn('Ray Colton: Can you renew', p['moves']); self.assertIn('to-do: Renew the parking permits', p['moves'])
        self.assertEqual(len(self.s.list_messages(self.tid)), 2, 'nothing moves before the press')

    def test_the_press_runs_the_split(self):
        rv, _ = self.queue()
        out = verdicts.decide(self.s, rv, 'approve')
        self.assertTrue(out['ok'], out)
        new = out['result']['task']
        self.assertEqual([m['MessageId'] for m in self.s.list_messages(new)], [self.other])
        self.assertEqual([m['MessageId'] for m in self.s.list_messages(self.tid)], [self.fix])
        self.assertEqual(([i['id'] for i in self.s.task_checklist(new)], [i['id'] for i in self.s.task_checklist(self.tid)]), (['b2'], ['a1']))
        self.assertEqual(self.s.get_task(new)['Title'], 'Renew the parking permits')
        self.answered()
        self.assertEqual(next_turn(self.s, self.tid).count(card.view(self.s, self.s.get_review(rv['ReviewId']))['words']), 1, 'its agent hears the press - once, by its card')

    def test_a_part_an_open_task_already_is_goes_there_and_its_agent_is_told(self):
        """The owner's live app, 2026-11-18: a chat had made a coding task for adding a daily rate to the bed boards; the next day an agent
        on another task broke "the bed board" out into a brand-new coding task - two open tasks, one job. The model reads the open tasks
        first, as triage reads every message (ingest.same_work); the same work gets the part and its agent hears it - no second task."""
        there = Factory(self.s).task('Add a daily rate to the bed boards', kind='coding')
        self.ask = {**self.ask, 'title': 'Bed board daily rate', 'summary': 'Paula wants the daily rate column on the bed board.'}
        rv, _ = self.queue()
        seen, told = [], []
        def judge(store, msg, llm, *a, **k): seen.append(msg['body']); return {'intent': 'task', 'same_as': there}, {}
        had = len(self.s.list_tasks(None))
        with mock.patch('taskuary.llm.build_llm', return_value=lambda *a, **k: ''), mock.patch('taskuary.ingest.judge', judge),              mock.patch.object(general, 'to_agent', lambda st, tid, text, actor='owner', **k: told.append((tid, text)) or 'told'):
            out = verdicts.decide(self.s, rv, 'approve')
        self.assertTrue(out['ok'], out)
        self.assertEqual(len(self.s.list_tasks(None)), had, 'no second task')
        self.assertIn('Bed board daily rate', seen[0])                                       # triage read the part as it reads a message
        self.assertEqual((out['result']['task'], [m['MessageId'] for m in self.s.list_messages(there)]), (there, [self.other]))
        self.assertIn('b2', [i['id'] for i in self.s.task_checklist(there)])
        moved = [w for t, w in told if t == there]                       # ...the task that pressed it hears its own approval, as ever
        self.assertEqual(len(moved), 1); self.assertIn('Bed board daily rate', moved[0])

    def test_a_joined_part_reaches_its_agent_as_taskuarys_words_never_a_line_in_the_owners_name(self):
        """Only his words are his (the coordinator, 2026-11-18): the joined part rode take_line, the road of a line he types, and the receiving
        chat drew "Moved here from TQ-x ..." under You. It is Taskuary's note, by general.to_agent - into its agent's next prompt."""
        from taskuary import waitroom, workerstate
        there = Factory(self.s).task('Add a daily rate to the bed boards', kind='coding')
        self.ask = {**self.ask, 'title': 'Bed board daily rate'}
        rv, _ = self.queue()
        with mock.patch('taskuary.llm.build_llm', return_value=lambda *a, **k: ''), mock.patch('taskuary.ingest.judge', return_value=({'intent': 'task', 'same_as': there}, {})),              mock.patch.object(workerstate, '_live', lambda tid: tid == there), mock.patch.object(waitroom, 'deliver', return_value={'delivered': 0}):
            self.assertTrue(verdicts.decide(self.s, rv, 'approve')['ok'])
        self.assertEqual(general.waiting_lines(self.s, there), [], 'no line kept in his name')
        self.assertFalse([c for c in self.s.list_comments(there, internal=True) if c.get('ActorType') == general.USER_TYPE])
        notes = self.s.waiting_notes(there)
        self.assertEqual([n['CreatedBy'] for n in notes], ['router']); self.assertIn('Bed board daily rate', notes[0]['Note'])

    def test_a_part_the_model_reads_as_other_work_is_a_task_of_its_own(self):
        Factory(self.s).task('Add a daily rate to the bed boards', kind='coding')
        rv, _ = self.queue()
        with mock.patch('taskuary.ingest.same_work', return_value=None):
            out = verdicts.decide(self.s, rv, 'approve')
        self.assertEqual(self.s.get_task(out['result']['task'])['Title'], 'Renew the parking permits')

    def test_what_is_not_on_the_task_is_refused_with_the_way_on(self):
        for kw, said in (({'messages': ['m99999'], 'items': []}, 'not on this task'), ({'messages': [], 'items': []}, 'needs what goes'),
                         ({'messages': [self.fix, self.other]}, 'every message'), ({'title': ''}, 'needs title')):
            with self.subTest(kw):
                rv, why = self.queue(**kw)
                self.assertIsNone(rv); self.assertIn(said, why[0])

    def test_a_message_gone_by_the_press_moves_nothing(self):
        rv, _ = self.queue()
        self.s.attach_message(self.other, Factory(self.s).task('Parking'))
        out = verdicts.decide(self.s, rv, 'approve')
        self.assertEqual((out['ok'], out['status']), (False, 'superseded')); self.assertIn('not on this task', out['send_error'])
        self.assertEqual([i['id'] for i in self.s.task_checklist(self.tid)], ['a1', 'b2'])

    def split(self, **kw):
        self.s._exec("UPDATE task SET OriginBase='owner' WHERE TaskId=?", (self.tid,))          # ...his own task: a stranger's keeps the card
        return proposals.unasked(self.s, self.tid, agenttools.proposal_of({**self.ask, **kw, 'task_id': self.tid}))
    def line(self):
        from taskuary import chatlog
        return next((x for x in (chatlog.get(self.s, self.tid, r['Key']) for r in self.s._rows("SELECT Key FROM chatlog WHERE TaskId=? AND Kind='note'", (self.tid,))) if x.get('split')), None)

    def test_one_part_moves_at_once_with_an_undo_that_puts_it_back(self):
        """A card for sorting Taskuary's own list: nothing leaves this computer and it can be put back whole, so it runs as it is asked and the chat
        keeps one line of it, with Undo in place of the press."""
        from taskuary import reshape
        out = self.split()
        self.assertTrue(out['ok']); self.assertEqual(self.s._rows('SELECT * FROM review WHERE TaskId=?', (self.tid,)), [], 'no card')
        x = self.line(); new = x['split']
        self.assertEqual(([m['MessageId'] for m in self.s.list_messages(new)], [i['id'] for i in self.s.task_checklist(new)]), ([self.other], ['b2']))
        self.assertEqual(x['text'], f'Moved 1 message and 1 to-do to {task_ref(new)}, "Renew the parking permits"')
        self.assertEqual(general.press_lines(self.s, self.tid), [], 'nothing is said in his name')
        self.assertTrue(reshape.undo_split(self.s, self.tid, x['id'])['ok'])
        self.assertEqual({m['MessageId'] for m in self.s.list_messages(self.tid)}, {self.fix, self.other})
        self.assertEqual({i['id'] for i in self.s.task_checklist(self.tid)}, {'a1', 'b2'})
        self.assertEqual(self.s.get_task(new)['Status'], 'dropped'); self.assertIn('Undone: 1 message and 1 to-do back', self.line()['text'])
        self.assertTrue(reshape.undo_split(self.s, self.tid, x['id'])['already'], 'once')

    def test_undo_never_closes_a_task_with_work_of_its_own(self):
        from taskuary import reshape
        self.split(); x = self.line(); Factory(self.s).message(x['split'], from_name='Gail Moreno', body='And the visitor permit?')
        self.assertTrue(reshape.undo_split(self.s, self.tid, x['id'])['ok'])
        self.assertNotIn(self.s.get_task(x['split'])['Status'], ('done', 'dropped')); self.assertEqual(len(self.s.list_messages(x['split'])), 1)

    def test_undo_preserves_pending_and_held_drafts(self):
        from taskuary import reshape
        self.split()
        x = self.line()
        new = x['split']
        rid = self.s.add_review({'TaskId': new, 'MessageId': self.other, 'Kind': 'reply',
                                 'DraftText': 'The permits are ready.', 'Status': 'pending'})
        for status in ('pending', 'held'):
            with self.subTest(status=status):
                self.s._exec('UPDATE review SET Status=? WHERE ReviewId=?', (status, rid))
                out = reshape.undo_split(self.s, self.tid, x['id'])
                self.assertFalse(out['ok'])
                self.assertIn('draft waiting', out['why'])
                self.assertEqual(self.s.get_review(rid)['Status'], status)
                self.assertEqual(self.s.get_task(new)['Status'], 'open')
                self.assertEqual([m['MessageId'] for m in self.s.list_messages(new)], [self.other])
                self.assertFalse(self.line().get('undone'))

    def test_undo_is_refused_once_either_task_has_moved_on(self):
        """Undo dropped the new task with the owner's line and its agent's answer on it, and put the part back on a task already closed: nothing was open."""
        from taskuary import ingest, reshape
        self.split(); x = self.line(); new = x['split']; undo = lambda: reshape.undo_split(self.s, self.tid, x['id'])
        self.s.update_task(self.tid, {'Status': 'done'}, 'owner'); self.assertIn('reopen it first', undo()['why'])
        self.s.update_task(self.tid, {'Status': 'open'}, 'owner')
        with mock.patch.object(ingest, 'live_agent', return_value='general'): self.assertIn('worked on since', undo()['why'])
        self.s.add_comment(new, 'owner', 'human', 'Ask for a visitor permit too.'); self.assertIn('worked on since', undo()['why'])
        self.assertEqual((len(self.s.list_messages(new)), self.s.get_task(new)['Status']), (1, 'open')); self.assertFalse(self.line().get('undone'))

    def test_a_part_that_is_an_open_tasks_work_already_keeps_the_card(self):
        "It would move onto that task and set its agent on it, whoever's task it is - more than a row of his own list put in order."
        from taskuary import ingest
        with mock.patch.object(ingest, 'same_work', return_value=Factory(self.s).task('Parking permits')): self.assertIsNone(self.split())
        self.assertEqual(len(self.s.list_messages(self.tid)), 2)

    def test_a_strangers_task_a_wrong_id_and_several_at_once_keep_the_card(self):
        from taskuary import gate, systemaccess
        with mock.patch.object(gate, 'theirs', return_value=True): self.assertIsNone(self.split())
        self.assertIsNone(self.split(messages=['m99999']), 'the one gate refuses it, with its reason')
        t = systemaccess.FILING.set(True)
        try: self.assertIsNone(self.split(), 'several in one call are one card (locked rule 8)')
        finally: systemaccess.FILING.reset(t)
        self.assertEqual(len(self.s.list_messages(self.tid)), 2)

    def test_the_same_break_out_asked_twice_is_one_card(self):
        """The same break_out proposed twice (a retried call) stood as two cards: the second, pressed after the first, failed with "not on this
        task - name its own messages (their m-ids)", words for the agent shown to the owner. A repeat is the card already waiting; another
        break_out moving what a waiting one moves is refused to the agent, with the card it collides with."""
        one, _ = self.queue()
        two, _ = self.queue(why='said again')
        self.assertEqual(two['ReviewId'], one['ReviewId'])
        self.assertEqual(len(self.s._rows("SELECT * FROM review WHERE TaskId=? AND Status='pending'", (self.tid,))), 1)
        three, why = self.queue(title='Renew the permits this week', items=[])
        self.assertIsNone(three)
        self.assertIn(f"rv{one['ReviewId']}", why[0])


class TheOwnersWordsInAnEmptyBox(Acts):
    def test_typed_over_a_merge_with_no_summary_they_are_its_body(self):
        from taskuary import ci, ghcloseout, github, outcomes
        rv = self.action({'action': 'merge_pr', 'repo': 'northwind/ledger', 'number': 12, 'sha': 'f0ce6ca', 'closeout': True})
        seen = {'pr': {'sha': 'f0ce6ca', 'url': SAID}, 'state': 'open', 'ok': True, 'offers': [], 'method': 'squash', 'note': '', 'reason': ''}
        went = []
        def merge(secret, repo, num, sha, title, body, **kw): went.append(body); return 'f0ce6ca0000'
        with mock.patch.object(proposals, 'validate', return_value=(True, '')), mock.patch.object(ci, '_conn', return_value={'Secret': 'x'}), \
             mock.patch.object(ghcloseout, 'assess', return_value=seen), mock.patch.object(github, 'merge_pr', merge), \
             mock.patch.object(ci, 'pr_of', return_value=None), mock.patch.object(outcomes, 'record'):
            proposals.execute(self.s, rv, 'owner', 'Export keeps its header row')
            proposals.execute(self.s, rv, 'owner', rv['DraftText'])          # the box untouched: as proposed, GitHub writes the message
        self.assertEqual(went, ['Export keeps its header row', None])


if __name__ == '__main__': unittest.main()


def test_a_yes_its_agent_was_handed_is_said_once_not_again_under_what_the_owner_did():
    """THE SAME FACT, ONE SENTENCE (the owner's rules, part 3): an approved card woke its agent with "The owner pressed Approve on what you set
    up, and it went through" - and the same turn's WHAT THE OWNER DID said "pressed Approve on rv1 and it was done" again. A yes its agent was
    handed is said by that handing alone; one nobody was told of is still said there."""
    s = MemoryStore()
    tid = s.create_task({'Title': 'Post the Payworth notice', 'Kind': 'general', 'Status': 'open'}, 'owner')
    s.add_comment(tid, 'assistant', general.ASSISTANT_TYPE, 'Set up the post - press Approve, then I share its link with Erin.')
    told, kept = [], s.add_review({'TaskId': tid, 'Kind': 'action', 'Status': 'pending', 'DraftText': '{}', 'Reason': 'post it',
                                   'NextStep': 'share its link with Erin'})
    time.sleep(1.1)                                         # the sleep is the point: the press is stamped a whole second after its card
    s.decide_review(kept, 'approved', '{}', 'owner')
    with mock.patch.object(general, 'to_agent', side_effect=lambda st, t, said, actor='owner', heard=None, **kw: told.append(said) or (heard and heard('told')) or 'told'):
        assert verdicts.told(s, s.get_review(kept)) == 'told'
    assert told == [''], 'the wake carries no words of its own'
    assert events.take(s, tid)[0].count(card.view(s, s.get_review(kept))['words']) == 1, 'said once, by its card'


# HIS FILE ON A CARD IS HIS PRESS (a walk, 2026-11-18): the bar's Attach put the owner's sheet on the agent's reply draft, he typed a line, the
# draft greyed, and the agent - never told - rebuilt the sheet from the mail and attached its own copy as "the full export". The file is kept
# in the task's folder, where the agent's attach finds it by name, and the press is a line in the chat and in what its agent hears next
class AFileOnACardIsAPress(Acts):
    def test_the_owners_file_on_a_reply_card_is_said_and_kept_where_the_agent_attaches_from(self):
        from pathlib import Path
        from taskuary import outputs
        rid = self.s.add_review({'TaskId': self.tid, 'Kind': 'draft_reply', 'DraftText': 'Hi Paula, the totals.', 'Status': 'pending',
                                 'Deliver': json.dumps({'kind': 'reply', 'to': ['paula@northwind.example']})})
        self.answered()
        verdicts.attach(self.s, rid, 'october-spend.csv', b'vendor,amount\nTrainly,9100\n', 'owner')
        self.assertEqual(outputs.named(self.tid, 'october-spend.csv').read_bytes(), b'vendor,amount\nTrainly,9100\n')
        self.assertEqual([m['content'][0]['text'] for m in general.press_lines(self.s, self.tid)], ['You attached october-spend.csv to the reply.'])
        self.assertIn('attached october-spend.csv to the reply', next_turn(self.s, self.tid))

    def test_the_agents_own_attach_is_no_press(self):
        rid = self.s.add_review({'TaskId': self.tid, 'Kind': 'draft_reply', 'DraftText': 'x', 'Status': 'pending',
                                 'Deliver': json.dumps({'kind': 'reply', 'to': ['paula@northwind.example']})})
        verdicts.attach(self.s, rid, 'made.csv', b'a,b\n', 'agent')
        self.assertEqual(general.press_lines(self.s, self.tid), [])


def test_try_again_is_a_press_its_agent_hears_never_his_own_line():
    """The owner, 2026-11-22 ("yes fix"): Try again sent "Try again." as his own typed line. It is a press - and, as every press of his is,
    a line of the chat where he made it (the owner, 2026-12-18: "anything that triggers agent should show on canvas"): told to its agent in
    words of Taskuary's alone, the turn began again with nothing on his screen to say why."""
    from taskuary import server
    s = MemoryStore(); tid = s.create_task({'Title': 'Look up the copper price', 'Kind': 'general', 'Status': 'open'}, 'owner')
    with mock.patch.object(server, 'store', s), mock.patch.object(general, 'to_agent', return_value='woke') as to:
        assert server.try_again(tid) == {'ok': True, 'how': 'woke'}
    said, kw = to.call_args.args[2], to.call_args.kwargs
    assert said == '' and kw.get('pressed') and kw.get('frm', 'taskuary') == 'taskuary', 'his press, heard as its event - no line of his'
    assert [m['content'][0]['text'] for m in general.press_lines(s, tid)] == ['You pressed Try again on the turn that stopped part-way.']
    assert [r['Kind'] for r in s._rows("SELECT Kind FROM chatlog WHERE TaskId=? AND Key LIKE 'p:%'", (tid,))] == ['press'], 'drawn where he pressed it'
    assert 'The owner pressed Try again on the turn that stopped part-way.' in next_turn(s, tid)
    with mock.patch.object(server, 'store', s), mock.patch.object(general, 'to_agent', return_value=''):
        assert server.try_again(tid)['ok'] is False


def test_his_press_that_began_a_turn_is_that_turns_input_and_one_that_began_none_stays_a_quiet_line():
    """The owner, 2026-12-18: "anything that triggers agent should show on canvas ... on the right side like input prompt". Try again and
    Trust begin a turn: the press right over the turn it began is served as its input (`woke`); one no turn began under is the line it was."""
    from taskuary import chatlog, turnend
    for action in ('try_again', 'origin_raised'):
        s = MemoryStore(); tid = s.create_task({'Title': 'Look up the copper price', 'Kind': 'general', 'Status': 'open'}, 'owner')
        s.audit('task', tid, 'use_repo', 'owner')
        press = lambda: [(x['text'], bool(x.get('woke'))) for x in chatlog.read(s, tid)['items'] if x['kind'] == 'press']
        s.audit('task', tid, action, 'owner')
        assert [w for _, w in press()] == [False, False], 'no turn began: a line of what he did'
        turnend.start(s, tid, handed=True)
        items = chatlog.read(s, tid)['items']
        assert [(x['kind'], bool(x.get('woke'))) for x in items] == [('press', False), ('press', True), ('turn', False)], (action, items)
        assert items[1]['text'] == f'You {general.PRESSES[action]({})}.'
