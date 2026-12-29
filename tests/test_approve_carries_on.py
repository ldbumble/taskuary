"""AN APPROVAL IS AN EVENT, AND THE AGENT GOES ON (the owner, 2026-11-09: "i hit approve why was this then an input on the right side?? ... once i
approve it should say sent and what to do next, not a new prompt on right side"). Taskuary's note to the agent after the press is never
recorded as the owner's line, on any transport; the press itself is an event with its result; every yes that went wakes the agent."""
from taskuary.card import waiting_row
import json, re, threading, time, unittest
from contextlib import closing
from types import SimpleNamespace
from unittest import mock

from taskuary import (agenttools, card, cardqueue, events, general, landing, proposals, sessionrecord, shellgate as sg, terminal as term,
                      verdicts, waitroom, workerstate as ws)
from taskuary.store import MemoryStore
from taskuary.testing import Factory, ran_by
from tests.waiting import stays, until

HELD = r'C:\work\ledger'
SAID = 'https://github.com/northwind/ledger/pull/12#issuecomment-1'


def words(s, rid=None, tid=None) -> str:
    "A card's own sentence (card.view) - the one the agent hears of it; `tid`: the task's newest card."
    rid = rid or s._one('SELECT MAX(ReviewId) AS r FROM review WHERE TaskId=?', (tid,))['r']
    return card.view(s, s.get_review(rid))['words']


def told_with(s, tid, *said) -> str:
    "What its agent got: the words that rode the wake, and the events past its cursor that its turn is told (events.take)."
    return '\n'.join([*map(str, said), events.take(s, tid)[0]])


THEN = 'post the run log on the issue'          # ...the agent's own step after his press, as it raised the card (card.raising)


def acted_card(s, tid, then=THEN) -> int:
    "An act he pressed Approve on (a held run, a tool's step), raised with the agent's own step after it."
    rid = s.add_review({'TaskId': tid, 'Kind': 'action', 'Status': 'pending', 'DraftText': json.dumps({'action': 'run_tool'}), 'NextStep': then})
    s.decide_review(rid, 'approved', None, 'owner'); return rid


def sent_card(s, tid, then=None, by='agent:claude') -> int:
    "A card he pressed Send on, as the store writes it: its event is what the agent hears of the press (events.card). `by`: who wrote its words."
    rid = s.add_review({'TaskId': tid, 'Kind': 'draft_reply', 'Status': 'pending', 'NextStep': then})
    s.update_review_draft(rid, 'Confirmed.', None, by=by)
    s.decide_review(rid, 'approved', 'Confirmed.', 'owner'); return rid


def approved(s, rid) -> str:
    "His press on card `rid` went, and no call of its agent waits at it: the press's one road to its agent (verdicts.told)."
    return verdicts.told(s, s.get_review(rid))


class HeldStep(unittest.TestCase):
    def setUp(self):
        self.s = MemoryStore(); self.tid = Factory(self.s).task('Answer the review on the ledger fix')
        sg.check(self.s, self.tid, 'run1', "gh pr comment 12 --body 'Thanks - merged after the fix'", 'Bash', HELD)
        [self.rv] = self.s._rows("SELECT * FROM review WHERE TaskId=? AND Kind='action' AND Status='pending'", (self.tid,))

    def approve(self, sess):
        run = ran_by(lambda *a, **k: SimpleNamespace(returncode=0, stdout=SAID, stderr=''))
        with mock.patch('taskuary.workerstate._live', return_value=sess), mock.patch.object(sg.os.path, 'isdir', lambda p: p == HELD), run, \
             mock.patch.object(term, 'stranger_now', return_value=''):
            out = verdicts.decide(self.s, self.rv, 'approve')
        self.assertTrue(out['ok'], out)
        return out

    def test_over_acp_the_note_is_taskuarys_never_the_owners(self):
        got = []
        sess = SimpleNamespace(sid='run1', acp=True, alive=True, task_id=self.tid, waiting=lambda: True, status_tail=lambda n=8: [], taking=set(),
                               prompt=lambda text, brief=False, shown=None, done=None: (got.append((text, brief)), done(True)),
                               say=lambda *a, **k: self.fail('an approval note went in as an owner prompt'))
        with mock.patch.dict(term.SESSIONS, {'run1': sess}, clear=True): self.approve(sess)      # ...by the one road in (general.to_agent)
        until(lambda: got, 5)
        [(text, brief)] = got
        self.assertTrue(brief, 'drawn as Taskuary\'s brief (_meta.taskuary), never a "You" bubble')
        self.assertIn('The owner approved it', text)

    def test_on_a_pty_the_note_is_kept_as_a_seed_and_the_record_reads_it_as_a_brief(self):
        typed = []
        sess = SimpleNamespace(sid='run1', task_id=self.tid, cli='claude', write=lambda s: typed.append(s), n=0, alive=True, waiting=lambda: True,
                               tail=lambda n=8: [], status_tail=lambda n=8: [])
        with mock.patch.object(term, 'in_box', return_value=None), mock.patch.object(term, 'SEED_CHUNK_GAP', 0), mock.patch.object(term, 'SEED_ENTER', 0),              mock.patch.dict(term.SESSIONS, {'run1': sess}, clear=True):      # ...a pane at rest: the waiting room types it in (general.to_agent)
            self.approve(sess)
            until(lambda: typed, 5)
        line = ''.join(typed)
        steps = sessionrecord.mark_briefs(self.tid, [{'k': 'you', 'text': line.strip()}])
        self.assertEqual([x['k'] for x in steps], ['brief'], steps)

    def test_the_press_is_an_event_with_its_result_and_no_owner_line(self):
        self.approve(SimpleNamespace(sid='run1', send_prompt=lambda text, as_owner=True: None))
        self.assertEqual(general.press_lines(self.s, self.tid), [], 'until the owner writes again it is the pressed card in the turn, not a line')
        owner = [c for c in self.s.list_comments(self.tid, internal=True) if c.get('ActorType') == general.USER_TYPE and c.get('Actor') != general.BRIEF_ACTOR]
        self.assertEqual(owner, [], 'nothing drawn as typed by the owner')
        self.s._exec("INSERT INTO comment (TaskId, Actor, ActorType, Body, CreatedAt) VALUES (?, 'owner', ?, 'Thanks - now the changelog', '2000-01-01')",
                     (self.tid, general.USER_TYPE))      # ...an owner line whose time is before the press: still the card
        self.assertEqual(general.press_lines(self.s, self.tid), [])
        self.s._exec("UPDATE comment SET CreatedAt='2999-01-01' WHERE Body='Thanks - now the changelog'")
        # ...the owner wrote again: still the card, in its turn (the owner, 2026-11-09: "compact the land") - never a line in its place
        self.assertEqual(general.press_lines(self.s, self.tid), [])
        kept = json.loads(self.s.get_review(self.rv['ReviewId'])['FinalText'])
        self.assertTrue(kept['result']['said'].startswith('exit 0 in ') and kept['result']['said'].endswith(SAID), 'the card keeps what the run came to, to read as its result')


class EveryYesCarriesOn(unittest.TestCase):
    def setUp(self):
        self.s = MemoryStore(); self.tid = Factory(self.s).task('Post the release note')

    def action(self, p, tid=None, then=THEN):
        rid = Factory(self.s).review(tid or self.tid, kind='action', reason='The agent asks', draft=json.dumps(p))
        rid = rid if isinstance(rid, int) else rid['ReviewId']; self.s.set_review_next_step(rid, then)
        return self.s.get_review(rid)

    def test_a_card_approved_on_a_live_agent_is_its_next_prompt_by_taskuary(self):
        rv = self.action({'action': 'comment_issue', 'body': 'Fixed in the next release.'})
        with mock.patch.object(proposals, 'execute', return_value={'commented': 'northwind/ledger#7', 'url': SAID}), \
             mock.patch('taskuary.workerstate._live', return_value=SimpleNamespace(sid='run1')), mock.patch('taskuary.waitroom.deliver', return_value={}):
            self.assertTrue(verdicts.decide(self.s, rv, 'approve')['ok'])
        [n] = self.s.waiting_notes(self.tid)
        self.assertEqual(n['CreatedBy'], 'router', 'Taskuary\'s note - never drawn as the owner\'s (chatlog.beside, waitroom.batch)')
        self.assertIn(words(self.s, rv['ReviewId']), n['Note']); self.assertIn(SAID, n['Note'])
        # ...and nothing invites a line about a link that did not come (agent walk 2, 2026-11-10: "No link came back with it", after every Send)
        self.assertNotIn('if it gave one', n['Note'])

    def test_a_resting_general_agent_that_answered_is_woken_once_never_as_the_owner(self):
        self.s.add_comment(self.tid, 'assistant', general.ASSISTANT_TYPE, 'The reply is ready - press Send.')
        rv = self.action({'action': 'comment_issue', 'body': 'Fixed.'})
        told = []
        ses = SimpleNamespace(send_prompt=lambda text, **kw: told.append((text, kw)))
        with mock.patch.object(proposals, 'execute', return_value={'commented': 'northwind/ledger#7'}), \
             mock.patch.object(general, 'start_session', return_value=ses), mock.patch.object(general, 'handles', return_value=True):
            self.assertTrue(verdicts.decide(self.s, rv, 'approve')['ok'])
            until(lambda: told, 5)
        [(text, kw)] = told
        self.assertFalse(kw.get('as_owner', True)); self.assertIn(words(self.s, rv['ReviewId']), told_with(self.s, self.tid, text))

    def test_a_wake_that_never_started_leaves_the_next_press_to_start_it(self):
        self.s.add_comment(self.tid, 'assistant', general.ASSISTANT_TYPE, 'The reply is ready - press Send.')
        tried, told = [], []
        def start(*a, **kw):
            tried.append(1)
            if len(tried) == 1: raise RuntimeError('no AI is connected')
            return SimpleNamespace(send_prompt=lambda text, **k: told.append(text))
        with mock.patch.object(general, 'start_session', side_effect=start), mock.patch.object(general, 'handles', return_value=True):
            self.assertEqual(approved(self.s, sent_card(self.s, self.tid, THEN)), 'woke')
            until(lambda: self.tid not in general._STARTING, 5)
            self.assertEqual(approved(self.s, sent_card(self.s, self.tid, THEN)), 'woke', 'the first woke nobody')
            until(lambda: told, 5)
        self.assertEqual(len(told), 1); self.assertIn(words(self.s, tid=self.tid), told_with(self.s, self.tid, told[0]))

    def test_a_send_whose_wake_never_started_is_still_news_to_the_next_turn(self):
        """No AI connected when he pressed Send on the agent's email: the send went, the wake did not start - and the press was marked told
        before the start was tried, so no later turn heard the email went (the stress round, 2026-11-18). Marked told only once it began."""
        from taskuary import outbound, slots
        cid = self.s.add_comment(self.tid, 'assistant', general.ASSISTANT_TYPE, 'The email to Paula is ready - press Send.')
        self.s._exec('UPDATE comment SET CreatedAt=? WHERE CommentId=?', ('2000-01-01 00:00:00', cid))      # its answer, before the press
        rid = slots.draft(self.s, self.tid, 'Hi Paula', to='paula@northwind.example', subject='Q4')['review_id']
        tried = []
        def start(*a, **kw): tried.append(1); raise RuntimeError('no AI is connected')
        with mock.patch.object(general, 'start_session', side_effect=start), mock.patch.object(general, 'handles', return_value=True), \
             mock.patch.object(outbound, 'send_out', return_value={'channel': 'email', 'to': ['paula@northwind.example'], 'cc': []}), \
             mock.patch.object(outbound, 'send_block', return_value=''), mock.patch('taskuary.learning.learn_from'):
            self.assertTrue(verdicts.decide(self.s, self.s.get_review(rid), 'approve')['ok'])
            until(lambda: tried, 1)       # ...a short look: on this road no start is tried at all, and a wait for one ran out its whole budget
            self.assertTrue(stays(lambda: words(self.s, rid) in events.take(self.s, self.tid)[0], .1), 'the failed start marked it told')
        self.assertIn(words(self.s, rid), events.take(self.s, self.tid)[0]); self.assertIn('Went to paula@northwind.example', events.take(self.s, self.tid)[0])   # ...still past its cursor: its next turn hears it
    def test_a_second_press_while_the_first_wake_is_starting_rides_in_that_turn(self):
        # two held steps on two cards, pressed a few seconds apart on a resting agent: the second found its answer already woken and no session
        # up yet, so its words went nowhere - and the turn that started answered past it, so the agent never heard it
        self.s.add_comment(self.tid, 'assistant', general.ASSISTANT_TYPE, 'Two steps are held for you.')
        told, second = [], threading.Event()             # the first wake's start is still under way when the second press comes
        def start(*a, **kw): second.wait(5); return SimpleNamespace(send_prompt=lambda text, **k: told.append((text, k)))
        with mock.patch.object(general, 'start_session', side_effect=start), mock.patch.object(general, 'handles', return_value=True):
            self.assertEqual(general.to_agent(self.s, self.tid, 'The owner approved it and Taskuary ran `git push origin deploy`.'), 'woke')
            self.assertEqual(general.to_agent(self.s, self.tid, 'The owner approved it and Taskuary ran `git push origin --tags`.'), 'woke')
            second.set()
            until(lambda: told, 5)
            self.assertTrue(stays(lambda: len(told) == 1, .1), told)
        [(text, kw)] = told
        self.assertIn('origin deploy', told_with(self.s, self.tid, text)); self.assertIn('origin --tags', told_with(self.s, self.tid, text)); self.assertFalse(kw.get('as_owner', True))

    def test_no_agent_ever_on_it_wakes_nothing(self):
        self.assertEqual(approved(self.s, sent_card(self.s, self.tid, by='')), '')

    def test_a_live_coding_chat_hears_an_approval_as_taskuarys_brief(self):
        """The north-star audit, 2026-11-10: the waiting room handed an ACP coding session Taskuary's own note (an approval, a landing) with
        no owner line in it and `brief` unset - drawn in the coding chat as a "You" bubble, the 2026-11-09 complaint ("i hit approve why was
        this then an input on the right side??") on the one road every approval now takes."""
        got = []
        sess = SimpleNamespace(sid='run1', acp=True, alive=True, task_id=self.tid, waiting=lambda: True, status_tail=lambda n=8: [], taking=set(),
                               prompt=lambda text, brief=False, shown=None, done=None: (got.append((text, brief, shown)), done(True)))
        rv = self.action({'action': 'comment_issue', 'body': 'Fixed.'})
        with mock.patch.dict(term.SESSIONS, {'run1': sess}, clear=True), \
             mock.patch.object(proposals, 'execute', return_value={'commented': 'northwind/ledger#7', 'url': SAID}):
            self.assertTrue(verdicts.decide(self.s, rv, 'approve')['ok'])
        [(text, brief, shown)] = got
        self.assertTrue(brief, "Taskuary's brief, never the owner's bubble"); self.assertEqual(shown, []); self.assertIn(words(self.s, rv['ReviewId']), told_with(self.s, self.tid, text))

    def ended(self):
        "A coding task whose agent worked it and whose session has ended (its transcript filed, nothing live, not idled out)."
        tid = Factory(self.s).task('Fix the export', kind='coding'); self.s.add_transcript(tid, 'run1', 'Fixed the export.', 'claude', HELD)
        return tid

    def test_a_branch_landed_is_handed_back_to_its_agent(self):
        tid = self.ended()
        with mock.patch.object(landing, 'record', return_value={'proposal': {'how': 'pr', 'then': 'say the PR is up'}}), mock.patch.object(landing, '_save'),              mock.patch('taskuary.waitroom.deliver', return_value={}):
            landing._landed(self.s, tid, 'pr', 'Pushed fix-export and opened pull request #12 into main: ' + SAID, 'owner')
        [n] = self.s.waiting_notes(tid)
        self.assertEqual(n['CreatedBy'], 'router'); self.assertIn('Open a PR', n['Note'])

    def test_an_approval_reaches_a_coding_agent_whose_session_ended(self):
        """The north-star audit, 2026-11-10: an approved merge or comment on a coding task whose session had ended was told nobody, and
        nothing said so - while a landing on the same task reopened its agent through the waiting room. One road (general.to_agent) now."""
        tid = self.ended()
        rv = self.action({'action': 'comment_issue', 'body': 'Fixed.'}, tid)
        with mock.patch.object(proposals, 'execute', return_value={'commented': 'northwind/ledger#7', 'url': SAID}), \
             mock.patch('taskuary.waitroom.deliver', return_value={'delivered': 1, 'state': 'restarted'}) as reopened:
            self.assertTrue(verdicts.decide(self.s, rv, 'approve')['ok'])
        [n] = self.s.waiting_notes(tid)
        self.assertEqual(n['CreatedBy'], 'router'); self.assertIn(words(self.s, rv['ReviewId']), n['Note']); self.assertIn(SAID, n['Note'])
        reopened.assert_called()

    def test_a_landing_starts_an_agent_where_none_left_an_answer_and_says_so_where_none_can(self):
        "The loop audit, 2026-12-27: a first turn that left nothing read as no agent at all, so what his press landed was told to nobody."
        def land(**how):
            with mock.patch.object(landing, 'record', return_value={'proposal': {'how': 'merge', 'then': 'deploy it'}}), mock.patch.object(landing, '_save'), \
                 mock.patch.object(general, 'to_agent', **how) as told: landing._landed(self.s, self.tid, 'merge', 'Merged fix-export into main.', 'owner')
            self.assertTrue(told.call_args.kwargs['start'])
            return [c for c in self.s.list_comments(self.tid) if 'No agent could be told' in c['Body']]
        self.assertEqual(land(return_value='started'), [])
        self.assertEqual(len(land(return_value='')), 1)


class OneRoadIntoTheAgent(unittest.TestCase):
    """ONE ROAD INTO THE AGENT (one road per decision, #10): a press, a browser hand-over closed and a sign-in done each woke the agent their own
    way - a chat heard a press only on the waiting room's next look (up to 10 s, the chat at rest meanwhile) and a page's Done at once."""
    def setUp(self):
        self.s = MemoryStore(); self.tid = Factory(self.s).task('Pay the toll invoice')

    def test_a_press_and_a_page_done_reach_a_live_chat_the_same_way_at_once(self):
        from taskuary import browsergate
        told = []
        sess = SimpleNamespace(sid='run1', task_id=self.tid, alive=True, send_prompt=lambda text, **kw: told.append((text, kw)))
        with mock.patch.dict(term.SESSIONS, {'run1': sess}, clear=True), mock.patch.object(waitroom, 'tick', side_effect=AssertionError('no clock')) as clock:
            self.assertEqual(approved(self.s, sent_card(self.s, self.tid, THEN)), 'told')
            browsergate._tell(self.s, self.tid, "The owner pressed I'm done: they say they finished the step.", wake=True)
            until(lambda: len(told) >= 2, 5)
        clock.assert_not_called()       # heard at once, on the direct road - never on the waiting room's clock
        self.assertEqual([kw for _t, kw in told], [{'as_owner': False}] * 2, "one road: the same call for both, never the owner's line")
        self.assertIn(words(self.s, tid=self.tid), told_with(self.s, self.tid, *[t for t, _ in told])); self.assertIn("I'm done", told_with(self.s, self.tid, *[t for t, _ in told]))
        self.assertEqual(self.s.waiting_notes(self.tid), [], 'nothing left for a clock to deliver')

    def test_who_it_is_from_says_the_road(self):
        with self.assertRaises(ValueError): general.to_agent(self.s, self.tid, 'hi', frm='the assistant')
        with mock.patch.object(ws, 'answer', return_value={'delivered': True}) as ans, mock.patch.object(ws, 'stands', return_value=True), mock.patch.object(general, 'take_line', return_value={'kept': 1}) as line:
            general.to_agent(self.s, self.tid, 'Yes', frm='owner', target='q1')
            general.to_agent(self.s, self.tid, 'Also check March', frm='owner', wait=False)
        self.assertEqual((ans.call_args.args[3], ans.call_args.kwargs['target']), ('Yes', 'q1')); self.assertEqual(line.call_args.args[1:3], (self.tid, 'Also check March'))
        with mock.patch.object(waitroom, 'deliver', return_value={}):
            general.to_agent(self.s, self.tid, 'Kept for its next stop', frm='owner', wake=False)
            general.to_agent(self.s, self.tid, 'Erin Blake on Teams: the file is up', frm='sender')
        self.assertEqual([n['CreatedBy'] for n in self.s.waiting_notes(self.tid)], ['owner', waitroom.TEAMMATE])


class ParkedOnItsOwnQuestion(unittest.TestCase):
    """The agent walk, 2026-11-09: the agent had asked "Should the reply go out as drafted?" and the owner pressed Send. Taskuary's note
    about the press reached it as the owner's ANSWER to that question: their bubble in the chat ("You: The owner pressed Send on what you
    set up..."), their words in the record the Advisor learns the owner from - and the press itself waited twelve seconds on the turn."""
    Q = 'Should the reply to Erin go out as drafted?'
    def setUp(self):
        self.s = MemoryStore(); self.tid = Factory(self.s).task('Answer Erin on the renewal')

    def parked(self, **kw):
        return SimpleNamespace(sid='run1', task_id=self.tid, alive=True, waiting=lambda: True, **kw)

    def asked(self, sess):
        self.assertTrue(ws.record(self.s, self.tid, sess.sid, 'input_needed', text=self.Q, source='api'))
        self.assertEqual(waitroom.state(self.s, self.tid)[0], 'asking')

    def after(self):
        [ev] = [e for e in ws.events(self.s, self.tid) if e['Kind'] == 'answered']
        self.assertNotEqual(ev.get('Source'), 'owner', 'the owner said nothing: the Advisor reads an owner answer as their own words')
        self.assertEqual(self.s.waiting_notes(self.tid), [])
        said = [c for c in self.s.list_comments(self.tid, internal=True) if c.get('ActorType') == general.USER_TYPE and c.get('Actor') != general.BRIEF_ACTOR]
        self.assertEqual(said, [], 'nothing filed as typed by the owner')

    def test_a_chat_agent_hears_it_as_taskuarys_brief_and_the_press_does_not_wait_on_its_turn(self):
        told, turn, ran = [], threading.Event(), []
        def send_prompt(text, **kw): told.append((text, kw)); turn.wait(5); ran.append(text)
        sess = self.parked(send_prompt=send_prompt)
        with mock.patch.dict(term.SESSIONS, {'a': sess}, clear=True):
            self.asked(sess)
            self.assertEqual(approved(self.s, acted_card(self.s, self.tid)), 'told')
            self.assertEqual(ran, [], 'the press answered before the turn it began had run')
            until(lambda: told, 5)
            turn.set()
            [(text, kw)] = told
            self.assertTrue(kw.get('brief'), "Taskuary's brief in the chat (general.BRIEF_ACTOR) - never the owner's line")
            self.assertIn(words(self.s, tid=self.tid), told_with(self.s, self.tid, text))
            self.after()

    def test_on_a_pty_it_is_kept_as_a_seed_the_record_reads_as_a_brief(self):
        typed = []
        sess = self.parked(cli='claude', write=lambda s: typed.append(s), n=0)
        with mock.patch.dict(term.SESSIONS, {'a': sess}, clear=True), mock.patch.object(term, 'in_box', return_value=None), \
             mock.patch.object(term, 'SEED_CHUNK_GAP', 0), mock.patch.object(term, 'SEED_ENTER', 0):
            self.asked(sess)
            landing._save(self.s, self.tid, {'proposal': {'how': 'merge', 'then': 'deploy it'}})
            landing._landed(self.s, self.tid, 'merge', 'Merged the branch into main (f0ce6ca).', 'owner')
            until(lambda: ''.join(typed).strip(), 5)
            until(lambda: not self.s.waiting_notes(self.tid) and any(e['Kind'] == 'answered' for e in ws.events(self.s, self.tid)), 5)
            self.after()
        steps = sessionrecord.mark_briefs(self.tid, [{'k': 'you', 'text': ''.join(typed).strip()}])
        self.assertEqual([x['k'] for x in steps], ['brief'], steps)

    def test_over_acp_it_is_a_prompt_marked_taskuarys(self):
        got = []
        sess = self.parked(acp=True, taking=set(), prompt=lambda text, brief=False, shown=None, done=None: (got.append((text, brief)), done(True)),
                           say=lambda *a, **k: self.fail("Taskuary's note went in as the owner's prompt"))
        with mock.patch.dict(term.SESSIONS, {'a': sess}, clear=True):
            self.asked(sess)
            self.assertEqual(approved(self.s, acted_card(self.s, self.tid)), 'told')
            self.after()
        [(text, brief)] = got
        self.assertTrue(brief); self.assertIn(words(self.s, tid=self.tid), told_with(self.s, self.tid, text))

    def test_the_owners_own_answer_is_still_theirs(self):
        told = []
        sess = self.parked(send_prompt=lambda text, **kw: told.append((text, kw)))
        with mock.patch.dict(term.SESSIONS, {'a': sess}, clear=True):
            self.asked(sess)
            self.assertEqual(waitroom.add(self.s, self.tid, 'Yes, send it as it is', 'owner')['state'], 'answered')
        [(text, kw)] = told
        self.assertEqual(text, 'Yes, send it as it is'); self.assertFalse(kw.get('brief'))
        [ev] = [e for e in ws.events(self.s, self.tid) if e['Kind'] == 'answered']
        self.assertEqual(ev.get('Source'), 'owner')


class InputsAreTypedOrCameIn(unittest.TestCase):
    """The owner's rule (2026-11-09): an input is what they typed, or what came in on the thread. A typed waiting-room batch on a pty is
    Taskuary's head round the owner's notes: their notes are theirs, the head a brief."""
    def test_a_typed_batch_splits_into_the_owners_lines(self):
        from taskuary import waitroom
        typed = waitroom.batch([{'Note': 'try now', 'CreatedBy': 'owner'}, {'Note': 'and the docs', 'CreatedBy': 'owner'}], remaining=1)
        got = sessionrecord.mark_briefs(424242, [{'k': 'you', 'text': typed}])
        self.assertEqual([(x['k'], x['text']) for x in got if x['k'] == 'you'], [('you', 'try now'), ('you', 'and the docs')])
        self.assertEqual([x['k'] for x in got], ['brief', 'you', 'you'])
        mine = waitroom.batch([{'Note': 'Pushed 2 commits.', 'CreatedBy': 'router'}])
        self.assertEqual([x['k'] for x in sessionrecord.mark_briefs(424242, [{'k': 'you', 'text': mine}])], ['brief'])



# A CARD YOU HAVE MOVED PAST IS OLD NEWS (the owner, 2026-11-10: "no once youa re passed it, it should stay where it is with buttons grayed out.
# You can ask the agent to bring it back?"). Every kind of action card, every kind of agent: raised in a turn, then the owner writes on the task
# - through each agent's own road - and the card is passed: still there at its place, not pressable from any press road, its agent told once it
# is old news; asked again, the agent raises it again and that is a new live card after the old one.
import pytest
from taskuary import acpcoding, hooks

CARDS = {'shell_act': {'action': 'shell_act', 'sid': 'run1', 'command': 'git push origin main', 'what': 'Push the fix', 'cwd': HELD},
         'browser_act': {'action': 'browser_act', 'sid': 'run1', 'what': 'Press Save on the vendor form', 'site': 'vendor.example'},
         'desktop_act': {'action': 'desktop_act', 'sid': 'run1', 'what': 'Click Submit in the payroll app'},
         'break_out': {'action': 'break_out', 'title': 'Chase the August invoice', 'what': 'Move the invoice chase to its own task'},
         'save_routine': {'action': 'save_routine', 'title': 'Weekly export check', 'what': 'Keep the export check as a routine'},
         'run_tool': {'action': 'run_tool', 'tool': 'export', 'what': 'Run the August export'},
         'comment_issue': {'action': 'comment_issue', 'repo': 'northwind/ledger', 'number': 12, 'text': 'Fixed in main', 'what': 'Comment on the issue'}}


def _raised(s, tid, p):
    rid = s.add_review({'TaskId': tid, 'Kind': 'action', 'Status': 'pending', 'DraftText': json.dumps(p), 'Reason': p['what']})
    s._exec("UPDATE review SET CreatedAt='2026-01-01 09:00:01' WHERE ReviewId=?", (rid,))
    return rid


def _line(s, tid, agent, said):
    "The owner's next line on the task, through `agent`'s own road; what that agent is told next."
    if agent == 'general':                        # the chat's agent (an API card's too: the same session, its brain an API)
        heard = []
        with mock.patch.object(general, '_selected', return_value=('api:test', 'Test', 'm')):
            sess = general.GeneralSession(s, tid)
        with mock.patch.object(general.llm_mod, 'build_llm', return_value=lambda system, user, **kw: heard.append(user) or 'On it.'):
            sess.send_prompt(said)
        return '\n'.join(heard)
    if agent == 'acp':                            # a coding agent over ACP: what its next turn is sent, as that turn begins (_begins)
        a = acpcoding.ACPCoding.__new__(acpcoding.ACPCoding)
        a.store, a.task_id = s, tid
        return a._begins([(said, False, [], None)], said)[0]
    told = []                                     # a coding agent in a terminal: its prompt hook, then Taskuary's next line
    with mock.patch.object(general, 'to_agent', lambda st, t, note, actor='owner': told.append(note) or 'told'):
        hooks._events(SimpleNamespace(store=s, task_id=tid, sid='run1', bg={}), {'hook_event_name': 'UserPromptSubmit', 'prompt': said})
    return told_with(s, tid, *told)


@pytest.mark.parametrize('agent', ['general', 'acp', 'pty'])
@pytest.mark.parametrize('kind', list(CARDS))
def test_a_card_he_writes_past_greys_in_its_place_on_every_agents_road_and_its_agent_is_told(kind, agent):
    """REVISED 2026-11-12 (from the owner's root rule - a chat only grows at its foot and the live action is the last thing, "the agent should
    bring it up"): his next line sets a waiting card aside on every agent's road - greyed in its own place, never pressable - and the turn
    that hears him is told it was set aside because he wrote again (never that he declined), to raise it again if it is still needed.
    (2026-11-11's "a waiting card stays lit" is replaced: the card he asked about now greys, and the agent raises it again below, last.)"""
    from taskuary import conversation
    s = MemoryStore(); tid = Factory(s).task('Fix the August export')
    s.add_comment(tid, 'assistant', general.ASSISTANT_TYPE, 'I set it up - it waits for your press.')
    s._exec("UPDATE comment SET CreatedAt='2026-01-01 09:00:00' WHERE TaskId=?", (tid,))
    rid = _raised(s, tid, CARDS[kind])
    if agent == 'acp': conversation.hear(s, tid, ['l-acp'])            # ...the coding session's road hears his line as its turn begins
    heard = _line(s, tid, agent, 'What does that step change?')
    rv = s.get_review(rid)
    told = heard.split(f'Card rv{rid} ')[-1]
    assert proposals.passed(rv), rv
    assert f'Card rv{rid} ' in heard and words(s, rid) in told, heard
    # ...and it keeps its record: never pressable, said so
    out = verdicts.decide(s, s.get_review(rid), 'approve')
    assert (out['ok'], out['send_error']) == (False, proposals.passed_why(s, rv)), out


def _turn(s, tid, said, answer):
    "His line on a chat task and the turn it starts, to its end: the agent answers `answer` (general's own road, its brain stood in)."
    with mock.patch.object(general, '_selected', return_value=('api:test', 'Test', 'm')): sess = general.GeneralSession(s, tid)
    with mock.patch.object(general.llm_mod, 'build_llm', return_value=lambda system, user, **kw: answer): sess.send_prompt(said)


def _waiting_post(s, tid) -> int:
    s.add_comment(tid, 'assistant', general.ASSISTANT_TYPE, 'The post waits for your press.')
    s._exec("UPDATE comment SET CreatedAt='2026-01-01 09:00:00' WHERE TaskId=?", (tid,))
    return _raised(s, tid, {'action': 'run_tool', 'type': 'bluesky_post', 'text': 'Our AP team closed October in four days.', 'what': 'Post it on Bluesky'})


def test_a_greyed_card_is_never_raised_again_under_the_agents_open_question_nor_after_his_answer():
    """Walk 24 (2026-11-25, all three roads): a post waited; his line asked for something new "but ask me first"; the line greyed the post, the
    agent asked its one question and raised nothing (its own propose is refused there) - and at the turn's end Taskuary raised the greyed post
    again, live with every button, directly under the question. Locked rule 4: nothing is raised under his question, on any road. And nothing
    comes back after his answer either (the owner, 2026-11-30: "it's not reposted"): what still applies is the agent's new card. Invented people."""
    s = MemoryStore(); tid = Factory(s).task('Post about the October close')
    post = _waiting_post(s, tid)
    live = lambda: [r['ReviewId'] for r in s._rows("SELECT ReviewId FROM review WHERE TaskId=? AND Status='pending'", (tid,))]
    _turn(s, tid, 'Also email Gail that we closed in four days - but ask me first whether to copy Paula.', 'One question first.')
    # ...its question is a card its own call raises (ask_owner's one questions card): no words of a turn are read into one any more
    ask = proposals.queue(s, tid, proposals.asks_card('', [{'question': 'Copy Paula on it?', 'choices': ['Copy Paula', 'Gail only']}])[0], 'agent')['reviewId']
    assert proposals.passed(s.get_review(post)) and live() == [ask], 'a card stands live beside his open question'
    assert "'state': 'set_aside'" in '\n'.join(map(str, cardqueue.cards(s, tid)))
    _turn(s, tid, 'Gail only', 'Understood - Gail only.')
    assert post not in live() and proposals.passed(s.get_review(post)), 'his answer brought the old post back by itself'


@pytest.mark.parametrize('acp', [False, True])
def test_a_prompt_that_is_not_his_never_sets_his_waiting_reply_aside(acp, tmp_path, monkeypatch):
    """Recorded on the real CLI, 2026-11-15: a coding session's prompt hook set every waiting card aside on ANY prompt - a note another agent
    left, a brief Taskuary typed - and told its agent "THE OWNER MOVED ON PAST THESE CARDS": the reply to the colleague greyed a second after
    the note arrived, the owner having touched nothing, and the agent would not raise it again. Only his own words move the conversation on
    (the record's one rule for whose a told step is - sessionrecord.mark_briefs); over ACP his line is heard as the turn begins (_begins)."""
    from taskuary import session_artifacts, sessionrecord
    monkeypatch.setattr(session_artifacts, 'root', lambda: tmp_path)
    s = MemoryStore(); tid = Factory(s).task('Comment the ledger totals')
    rid = s.add_review({'TaskId': tid, 'Kind': 'draft_reply', 'Status': 'pending', 'DraftText': 'Hi Gail - total() returns the sum plus tax.'})
    s._exec("UPDATE review SET CreatedAt='2026-01-01 09:00:01' WHERE ReviewId=?", (rid,))
    told, note = [], 'A note for you from the agent on TQ-0009: it changed totals.py in this checkout - read its diff before you edit the same lines.'
    sess = SimpleNamespace(store=s, task_id=tid, sid='run1', bg={}, acp=acp)
    with mock.patch.object(general, 'to_agent', lambda st, t, n, actor='owner': told.append(n) or 'told'):
        sessionrecord.keep_seed(tid, note)                         # Taskuary typed it (terminal.type_into `brief`)
        hooks._events(sess, {'hook_event_name': 'UserPromptSubmit', 'prompt': note})
        assert s.get_review(rid)['Status'] == 'pending' and not told, (s.get_review(rid)['Status'], told)
        hooks._events(sess, {'hook_event_name': 'UserPromptSubmit', 'prompt': 'Actually make the reply shorter.'})
    # ...his own line in a terminal is heard here; over ACP the hook leaves it to the turn's own beginning
    assert s.get_review(rid)['Status'] == ('pending' if acp else 'superseded')
    # ...and HIS LINE IS THE ONE EVENT (design gate, item 10): the card set aside is an event his next turn reads, never a wake of Taskuary's
    assert not told and (acp or f'Card rv{rid} ' in events.take(s, tid)[0]), told



def test_taskuarys_words_typed_into_a_chat_go_in_as_its_brief_never_his_line():
    """The HIPAA walk, 2026-11-21: the waiting room handed a chat agent Taskuary's word of an approved sign-up by typing it into its composer,
    which sent it as the owner's own line - a "You" bubble speaking of him in the third person, [[TASKUARY-SIGNIN]] marker and all."""
    got, typed, done = [], [], threading.Event()
    sess = SimpleNamespace(task_id=1, write=typed.append, send_prompt=lambda text, **k: got.append((text, k)))
    term.type_into(sess, 'The owner approved the sign-up on 127.0.0.3.', done=lambda ok: done.set(), brief=True)
    assert done.wait(5) and got == [('The owner approved the sign-up on 127.0.0.3.', {'brief': True})] and typed == []


if __name__ == '__main__': unittest.main()


class AFailedPressIsHandedBack(unittest.TestCase):
    """THE OWNER, 2026-11-16: "we can't have an agent asking to do something then it does nothing or errors out, at least hand back to agent so
    we are not left hanging". A coding agent set up an INSERT on a database card; the owner pressed Approve; the card said the error in red and
    nothing else moved - its agent never heard, the task sat on "waiting on you". Every press that ran and failed now reaches its agent once."""
    def setUp(self):
        import os, sqlite3, tempfile
        self.s = MemoryStore()
        fd, self.db = tempfile.mkstemp(suffix='.db'); os.close(fd); self.addCleanup(lambda: os.path.exists(self.db) and os.remove(self.db))
        cx = sqlite3.connect(self.db); cx.execute('CREATE TABLE ledger (id INTEGER, amount REAL)'); cx.commit(); cx.close()
        c = self.s.get_connector_by_type('database')
        self.s.save_connector({'ConnectorId': c['ConnectorId'], 'ConfigJson': json.dumps({'conn_str': f'sqlite:///{self.db}'}), 'Active': 1}, 'test')
        # ...the engine itself stood in by sqlite3 (CI installs no sqlalchemy): the card, the road and the result's words are the real ones
        from taskuary import db             # ...its receipt the driver's own (db._affected): a plain dict is a column, never a count
        def engine(cs, query, n, write=False):
            cx = sqlite3.connect(cs.split(':///', 1)[1])
            try:
                cur = cx.execute(query)
                rows = [dict(zip([d[0] for d in cur.description], r)) for r in cur.fetchmany(n)] if cur.description else db._affected(cur.rowcount, write)
                cx.commit() if write else cx.rollback(); return rows
            except sqlite3.Error as e: raise RuntimeError(f'(sqlite3.{type(e).__name__}) {e}')
            finally: cx.close()
        p = mock.patch('taskuary.db._rows_sqlalchemy', engine); p.start(); self.addCleanup(p.stop)

    def coding_ended(self):
        tid = Factory(self.s).task('Copy the September rows', kind='coding'); self.s.add_transcript(tid, 'run1', 'Set up the insert.', 'claude', HELD)
        return tid

    def card(self, tid, query, action='run_tool', **p):
        d = {'action': action, 'type': 'database', 'query': query} if action == 'run_tool' else {'action': action, **p}
        rid = Factory(self.s).review(tid, kind='action', reason='The agent asks', draft=json.dumps(d))
        rid = rid if isinstance(rid, int) else rid['ReviewId']; self.s.set_review_next_step(rid, THEN)
        return self.s.get_review(rid)

    def press(self, rv):
        with mock.patch('taskuary.waitroom.deliver', return_value={'delivered': 1, 'state': 'restarted'}):
            return verdicts.decide(self.s, self.s.get_review(rv['ReviewId']), 'approve')

    def test_an_approved_sql_that_fails_wakes_its_coding_agent_once_with_the_error(self):
        tid = self.coding_ended(); rv = self.card(tid, 'INSERT INTO ledgr (id, amount) SELECT 1, 9.5')
        out = self.press(rv)
        self.assertFalse(out['ok']); self.assertIn('ledgr', out['send_error']); self.assertTrue(out.get('told'))
        [n] = self.s.waiting_notes(tid)
        self.assertEqual(n['CreatedBy'], 'router', "Taskuary's words, never the owner's line")
        r = self.s.get_review(rv['ReviewId'])
        self.assertEqual(r['Status'], 'superseded', 'the card is over, its error kept - no Try again (the owner, 2026-11-16)')
        self.assertTrue(verdicts.decide(self.s, r, 'approve').get('already'), 'nothing on it presses again')
        from taskuary import card
        self.assertIn('The agent was told', card._error(self.s.get_review(rv['ReviewId'])), 'the card says who moves next (ActTold)')
        self.assertEqual(events.take(self.s, tid)[0], '', "told once: nothing of it is past its cursor")

    def test_a_failed_press_settles_with_its_agent_told_whenever_the_chats_worker_runs(self):
        """The code judge, 2026-12-03: the failure settled its card at once (no Try again) and the agent was told after - a worker quick enough
        kept the card without "the agent was told", for good. The press's outcome is whole before its card can settle."""
        from taskuary import card, chatlog
        tid = self.coding_ended(); rv = self.card(tid, 'INSERT INTO ledgr (id, amount) SELECT 1, 9.5')
        with mock.patch.object(chatlog, 'advance_soon', lambda st, t, whole=False: chatlog.advance(st, t)): self.assertTrue(self.press(rv).get('told'))
        self.assertIn('The agent was told', card.kept(self.s, tid)[rv['ReviewId']]['error'])

    def test_a_press_that_raises_before_its_act_lets_its_claim_go_and_the_next_press_runs(self):
        """CI, 2026-12-09: a press raised between its claim and its act (the card's own "pressed" notice), and the claim stayed held for good:
        every later press of that card answered "This is already being done" with nothing running - in that test and every test after it."""
        tid = self.coding_ended(); rv = self.card(tid, 'INSERT INTO ledger (id, amount) SELECT 1, 9.5')
        real, boom = self.s._review_changed, [1]
        def changed(rid, *a, **k):
            if boom: boom.clear(); raise RuntimeError('the notice broke')
            return real(rid, *a, **k)
        with mock.patch.object(self.s, '_review_changed', changed), self.assertRaises(RuntimeError): self.press(rv)
        self.assertFalse(verdicts.pressing(rv['ReviewId']), 'its claim is let go')
        out = self.press(rv)
        self.assertTrue(out['ok'], out)

    def test_the_agents_new_card_is_the_way_past_and_its_yes_is_told_it_went(self):
        tid = self.coding_ended(); self.press(self.card(tid, 'INSERT INTO ledgr (id, amount) SELECT 1, 9.5'))
        out = self.press(self.card(tid, 'INSERT INTO ledger (id, amount) SELECT 1, 9.5'))
        self.assertTrue(out['ok'], out)
        notes = self.s.waiting_notes(tid)
        self.assertEqual(len(notes), 2, 'each press reaches the agent once')
        self.assertIn(words(self.s, tid=tid), notes[-1]['Note']); self.assertIn('1 row changed', notes[-1]['Note'])

    def test_a_close_out_that_failed_is_over_and_its_agents_again(self):
        tid = self.coding_ended()
        rv = self.card(tid, '', 'close_issue', closeout=True)
        with mock.patch.object(proposals, 'linked', return_value=('northwind/ledger', 7)),              mock.patch('taskuary.ci._conn', side_effect=RuntimeError('GitHub is not answering')):
            out = self.press(rv)
        self.assertFalse(out['ok']); [n] = self.s.waiting_notes(tid); self.assertIn(words(self.s, rv['ReviewId']), n['Note'])
        r = self.s.get_review(rv['ReviewId'])
        self.assertEqual((r['Status'], r['DecideNote']), ('superseded', proposals.FAILED_NOTE), 'as any act that failed (the owner, 2026-12-27)')
        self.assertIn('GitHub is not answering', r['ActError'])

    def test_a_resting_general_agent_is_woken_on_the_failure(self):
        tid = Factory(self.s).task('Copy the September rows'); self.s.add_comment(tid, 'assistant', general.ASSISTANT_TYPE, 'The insert is ready - press Approve.')
        told = []
        ses = SimpleNamespace(send_prompt=lambda text, **kw: told.append((text, kw)))
        with mock.patch.object(general, 'start_session', return_value=ses), mock.patch.object(general, 'handles', return_value=True):
            self.press(self.card(tid, 'INSERT INTO ledgr VALUES (1, 2)'))
            until(lambda: told, 5)
        [(text, kw)] = told
        self.assertFalse(kw.get('as_owner', True)); self.assertIn(words(self.s, tid=tid), told_with(self.s, tid, text))

    def test_no_agent_ever_on_it_wakes_nothing_and_the_card_says_only_its_error(self):
        tid = Factory(self.s).task('Copy the September rows', kind='coding'); rv = self.card(tid, 'INSERT INTO ledgr VALUES (1, 2)')
        out = self.press(rv)
        self.assertFalse(out.get('told')); self.assertEqual(self.s.waiting_notes(tid), [])
        self.assertNotIn('The agent was told', self.s.get_review(rv['ReviewId'])['ActError'])

    def test_a_held_browser_step_that_cannot_run_is_handed_back(self):
        tid = self.coding_ended()
        rv = self.card(tid, '', 'browser_act', sid='s1', args=['click', '@e3'], url='https://portal.example/pay', what='press Pay', command='click @e3')
        with mock.patch('taskuary.browserview.state', return_value={'open': False}), mock.patch('taskuary.browserview.ended_on'), \
                mock.patch('taskuary.browserview.start', return_value=False):            # ...closed, and its page cannot be opened again
            out = self.press(rv)
        self.assertFalse(out['ok']); [n] = self.s.waiting_notes(tid); self.assertIn('browser is closed', n['Note'])

    def test_a_pushed_work_github_refused_is_handed_back(self):
        tid = self.coding_ended(); self.s.set_setting('agent_push_enabled', '1', 'test')
        rv = self.card(tid, '', 'open_pr')
        with mock.patch('taskuary.ci.open_for_task', side_effect=RuntimeError('GitHub refused the push: the branch is protected')):
            out = self.press(rv)
        self.assertFalse(out['ok']); [n] = self.s.waiting_notes(tid); self.assertIn('branch is protected', n['Note'])

    def test_a_setting_change_that_cannot_land_is_handed_back(self):
        tid = self.coding_ended()
        rv = self.card(tid, '', 'settings', changes=[{'name': 'poll_minutes', 'value': 5}])
        with mock.patch.object(self.s, 'set_setting', side_effect=RuntimeError('the settings file is locked')):
            out = self.press(rv)
        self.assertFalse(out['ok']); [n] = self.s.waiting_notes(tid); self.assertIn('settings file is locked', n['Note'])

    def test_held_steps_approved_together_tell_once_for_the_card(self):
        tid = self.coding_ended()
        for cmd in ('git push origin fix', 'gh pr create --fill'): sg.check(self.s, tid, 'run1', cmd, 'Bash', HELD)
        rids = [r['ReviewId'] for r in self.s._rows("SELECT * FROM review WHERE TaskId=? AND Kind='action' AND Status='pending'", (tid,))]
        said = []
        no = SimpleNamespace(returncode=1, stdout=b'rejected', stderr=b'')
        with mock.patch.object(sg, '_tell', lambda st, t, text, **k: said.append(text)), mock.patch.object(sg, 'mid_turn', return_value=''), \
             mock.patch.object(sg.os.path, 'isdir', lambda p: True), ran_by(lambda *a, **k: no):
            sg.approve_steps(self.s, rids, verdicts.decide)
        self.assertEqual(len(said), 1, said); self.assertEqual(self.s.waiting_notes(tid), [], 'the card told it - never a second note')


class AFailedSendIsHandedBack(unittest.TestCase):
    "A Send that ran and did not go: its agent hears it at once, in the words owner_did keeps for it."
    def setUp(self):
        self.s = MemoryStore()
        self.tid = Factory(self.s).task('Answer Erin on the renewal', kind='coding')
        self.s.add_transcript(self.tid, 'run1', 'Drafted the reply.', 'claude', HELD)
        mid = self.s.add_message({'TaskId': self.tid, 'ExternalId': 'graph:x1', 'ConversationId': 'th-1', 'Channel': 'email', 'Subject': 'Renewal',
                                  'FromEmail': 'erin@northwind.example', 'BodyText': 'Can you confirm?', 'SentAt': '2026-10-01 09:00:00', 'Status': 'routed'})
        self.rid = self.s.add_review({'TaskId': self.tid, 'MessageId': mid, 'Kind': 'draft_reply', 'Status': 'pending',
                                      'Deliver': json.dumps({'kind': 'reply', 'to': ['erin@northwind.example'], 'cc': [], 'mode': 'reply_to'})})
        self.s.update_review_draft(self.rid, 'Confirmed.', None, by='agent:claude')          # ...its agent wrote it: a call of its own raised the card

    def test_a_send_tells_its_agent_whom_it_went_to_as_the_owner_left_it(self):
        """The owner moved the reply off Erin and onto Gail, copying Ray, and pressed Send. Its agent heard only "the reply was sent", and
        its next turn told the owner it had answered Erin. It hears whom the reply went to and who was copied - the card's envelope as sent."""
        from taskuary import outbound
        self.s.set_review_envelope(self.rid, {'kind': 'reply', 'mode': 'reply_to', 'to': ['gail@northwind.example'], 'cc': []})
        heard = []
        sent = lambda st, m, body, to=None, cc=None, **k: {'channel': 'email', 'to': to, 'cc': cc or []}
        with mock.patch('taskuary.outbound.reply_to_message', side_effect=sent), mock.patch.object(outbound, 'send_block', return_value=''), \
             mock.patch.object(verdicts, 'context_moved', return_value=(False, None)), \
             mock.patch.object(general, 'to_agent', side_effect=lambda st, tid, said, actor='owner', **k: heard.append(said) or 'told'):
            out = verdicts.decide(self.s, self.s.get_review(self.rid), 'approve', None, None, 'owner', cc=['ray@northwind.example'])
        self.assertTrue(out['ok'], out)
        said = told_with(self.s, self.tid, *heard).split(f'Card rv{self.rid} ')[-1].split(chr(10) * 2)[0]      # ...what became of the card, as the send left it (under it, where the task's job stands: taskstate.job)
        self.assertIn('gail@northwind.example', said); self.assertIn('ray@northwind.example', said)
        self.assertNotIn('erin', said.lower())

    def test_a_send_the_provider_refused_wakes_its_agent_once(self):
        from taskuary import outbound
        with mock.patch('taskuary.outbound.reply_to_message', side_effect=RuntimeError('mailbox is over its sending limit')), \
             mock.patch.object(outbound, 'send_block', return_value=''), mock.patch('taskuary.waitroom.deliver', return_value={}), \
             mock.patch.object(verdicts, 'context_moved', return_value=(False, None)):
            out = verdicts.decide(self.s, self.s.get_review(self.rid), 'approve')
        self.assertEqual(out.get('delivery'), 'failed', out)
        [n] = self.s.waiting_notes(self.tid)
        self.assertIn(words(self.s, self.rid), n['Note']); self.assertEqual(events.take(self.s, self.tid)[0], '', 'told once')

    def test_a_press_that_lands_before_the_raising_call_holds_is_still_that_calls_answer(self):
        """The black-box spec, 2026-12-10 (a coding session): his press landed between the card's filing and the call's own hold beginning,
        found no call waiting, and woke the agent with what the call was then answered - told twice, a turn begun by itself. A call that
        will hold waits at its card from its filing; one that will not (no turn at work) never does."""
        from taskuary import cardrow, presswait
        at = (self.s, self.tid)
        self.assertFalse(presswait.holding(self.rid, at), 'a card no call raised: none waits at it')
        self.assertTrue(until(lambda: cardrow.raised(self.s, self.tid, self.rid), 5), "the raise writes it on the card's row, before any hold begins")
        self.assertTrue(presswait.holding(self.rid, at))
        with mock.patch.object(general, 'to_agent') as woke, mock.patch.object(verdicts, 'context_moved', return_value=(False, None)), \
             mock.patch('taskuary.outbound.reply_to_message', return_value={'channel': 'email', 'to': ['erin@northwind.example'], 'cc': []}), \
             mock.patch('taskuary.outbound.send_block', return_value=''):
            out = verdicts.decide(self.s, self.s.get_review(self.rid), 'approve')
            self.assertTrue(out.get('ok'), out); woke.assert_not_called()
        self.assertTrue(presswait.hold([self.rid], lambda: self.s.get_review(self.rid)['Status'] != 'pending', at=at), 'its hold, begun after the press, is answered at once')
        self.assertEqual(cardrow.held(self.s, self.tid, self.rid), cardrow.ANSWERED, 'and the call that heard it wrote so on the row')
        self.assertFalse(presswait.holding(self.rid, at), 'the call answered, nothing waits at its card')

    def test_a_call_held_at_a_reply_whose_send_failed_is_let_go_at_once_with_why(self):
        """The real-AI walk, 2026-12-08: the agent's propose was held at its reply card; his Send was refused by the channel, the card kept its
        error and its Send again - and the call stayed held, the turn "working" for eight minutes, nobody told (locked rule 2: what cannot
        finish on the card moves on at once, its agent told what is left and why)."""
        from taskuary import agenttools, outbound, presswait
        got = {}
        th = threading.Thread(target=lambda: got.update(said=agenttools.wait_for(self.s, self.tid, [self.rid])), daemon=True); th.start()
        self.assertTrue(until(lambda: presswait.holding(self.rid), 5), 'the call waits at its card')
        with mock.patch('taskuary.outbound.reply_to_message', side_effect=RuntimeError('the chat bridge refused the message')), \
             mock.patch.object(outbound, 'send_block', return_value=''), mock.patch.object(verdicts, 'context_moved', return_value=(False, None)):
            out = verdicts.decide(self.s, self.s.get_review(self.rid), 'approve')
        self.assertEqual(out.get('delivery'), 'failed', out)
        th.join(10)
        self.assertFalse(th.is_alive(), 'the held call is let go once his press failed')
        ans = json.loads(agenttools.came(self.s, [self.rid], got.get('said')))
        self.assertNotIn('done', ans); self.assertIn('bridge refused', ans['not_done'], 'told why')
        self.assertNotIn('next turn', ans.get('next', ''), 'never told to wait for a press that already came')
        self.assertEqual(self.s.get_review(self.rid)['Status'], 'pending', 'the card stays, with its Send again (the way past it)')

    def test_a_failed_press_is_answered_with_one_way_on_its_cards_own(self):
        """A replay, 2026-12-09: a post card whose press failed stood with its error, and its held call was answered "It waits for a press
        again" beside "what still applies is a new card of yours" - so the agent raised the post again over the standing card. The way on is
        read off the card: one left standing is his to press again; only one its failure settled is answered with a new card."""
        from taskuary import agenttools
        act = lambda: self.s.add_review({'TaskId': self.tid, 'Kind': 'action', 'Status': 'pending', 'DraftText': json.dumps({'action': 'run_tool'})})
        stands, over = act(), act()
        self.s.review_act_failed(stands, 'the site refused the post', 'owner')
        self.s.decide_review(over, 'approved', None, 'owner'); self.s.review_unhanded(over, 'superseded', 'the site refused the post', None)
        ans = lambda *rids: json.loads(agenttools.came(self.s, list(rids), events.render(events.pending(self.s, self.tid), fresh=True)))
        a, b = ans(stands), ans(over)
        self.assertIn('the site refused the post', a['not_done']); self.assertNotIn('done', a)
        self.assertIn(f'rv{stands} stands', a['next']); self.assertNotIn('new card', a['next'], 'a card that waits for his press again is not also over')
        self.assertEqual(b['next'], 'propose raises what still applies as a new card', b)
        self.assertEqual(self.s.get_review(stands)['Status'], 'pending')

    def test_the_owners_own_words_on_a_send_that_failed_reach_its_agent(self):
        """He rewrote the reply in the box and pressed Send, and the provider refused it: its agent heard "IT DID NOT GO" and nothing of his
        words - so the one it set up again went back to its own (the stress round, 2026-11-18). His words ride with the failure, as with a yes."""
        from taskuary import outbound
        self.s.snap_draft(self.rid, self.s.add_comment(self.tid, 'claude', 'agent', 'Drafted the reply.'))     # the turn that left it
        with mock.patch('taskuary.outbound.reply_to_message', side_effect=RuntimeError('mailbox is over its sending limit')), \
             mock.patch.object(outbound, 'send_block', return_value=''), mock.patch('taskuary.waitroom.deliver', return_value={}), \
             mock.patch.object(verdicts, 'context_moved', return_value=(False, None)):
            verdicts.decide(self.s, self.s.get_review(self.rid), 'approve', 'Confirmed - and the new rate starts in March.')
        [n] = self.s.waiting_notes(self.tid)
        self.assertIn(words(self.s, self.rid), n['Note']); self.assertIn('the new rate starts in March', n['Note'])
        self.assertNotIn('What went:', n['Note'])

    # A SEND THAT DID NOT GO HOLDS NOTHING BACK (the loop audit, 2026-12-27): its Try again read as a card still waiting for his press, so what
    # the agent was to hear next - its own check-back, GitHub's checks, his press on another card - woke nobody until he settled the failed one
    def pressed(self, rid, went=True):
        "His Send on card `rid`: it goes, or the mailbox refuses it. -> (the answer, how often it was sent)"
        from taskuary import outbound
        far = dict(side_effect=lambda *a, **k: {'channel': 'email', 'to': ['erin@northwind.example'], 'cc': []}) if went else dict(side_effect=RuntimeError('mailbox is over its sending limit'))
        with mock.patch('taskuary.outbound.reply_to_message', **far) as reply, mock.patch('taskuary.outbound.send_out', **far) as out, \
             mock.patch.object(outbound, 'send_block', return_value=''), mock.patch('taskuary.waitroom.deliver', return_value={}), \
             mock.patch.object(verdicts, 'context_moved', return_value=(False, None)):
            got = verdicts.decide(self.s, self.s.get_review(rid), 'approve')
        return got, reply.call_count + out.call_count

    def test_its_own_check_back_reaches_the_agent_under_a_send_that_failed(self):
        from datetime import datetime, timedelta
        from taskuary import checkback, taskstate
        checkback.set_check(self.s, self.tid, 'in 1 hour', 'Erin confirmed the renewal')
        due = lambda: checkback.due(self.s, datetime.now() + timedelta(hours=2), spawn=lambda fn, *a: fn(*a))
        with mock.patch.object(general, 'event_in', return_value='told') as told:
            due(); told.assert_not_called()                      # ...a card he has not pressed still holds it
            self.pressed(self.rid, went=False); due(); due()
        told.assert_called_once(); self.assertIn('Erin confirmed the renewal', told.call_args[0][2])
        self.assertTrue(taskstate.status_of(self.s, self.tid)['on_you'], 'the failed card is still his')

    def test_his_press_on_another_card_wakes_the_agent_under_a_send_that_failed(self):
        self.pressed(self.rid, went=False); events.take(self.s, self.tid)
        other = OneCardAtATime.email(self, self.tid, 'gail@northwind.example', 'The renewal is on its way.')
        with mock.patch.object(general, 'to_agent', return_value='told') as woke: got, n = self.pressed(other)
        self.assertTrue(got['ok'], got); self.assertEqual(n, 1); woke.assert_called_once()

    def test_try_again_on_a_send_that_failed_still_sends_it_once(self):
        self.pressed(self.rid, went=False)
        rv = self.s.get_review(self.rid); self.assertEqual((rv['Status'], rv['DeliveryState']), ('pending', 'failed'))
        got, n = self.pressed(self.rid); self.assertTrue(got['ok'], got); self.assertEqual(n, 1)
        self.assertEqual(self.pressed(self.rid)[1], 0, 'pressed again, nothing more goes')

    def test_new_mail_under_a_send_that_failed_is_handed_over_as_before(self):
        from taskuary import ingest
        self.pressed(self.rid, went=False)
        msg = {'TaskId': self.tid, 'ExternalId': 'graph:x2', 'ConversationId': 'th-1', 'Channel': 'email', 'Subject': 'Renewal', 'FromName': 'Erin Blake',
               'FromEmail': 'erin@northwind.example', 'BodyText': 'One more thing.', 'SentAt': '2026-10-01 10:00:00', 'Status': 'routed'}
        with mock.patch.object(ingest, 'start_lifted', return_value=None), mock.patch.object(ingest, '_reach', return_value=True), \
             mock.patch.object(general, 'event_in', return_value='told') as told:
            self.assertTrue(ingest.thread_moved(self.s, self.tid, msg, self.s.add_message(msg), None, 'router'))
        told.assert_called_once(); self.assertIn('One more thing', told.call_args[0][2])
        self.assertEqual(self.s.get_review(self.rid)['DeliveryState'], 'failed')


class OneCardAtATime(unittest.TestCase):
    """THE OWNER, 2026-11-16: "where there are 2 action cards, like approve push then email, it should wait on each approval step or action
    card, so the agent should wait on it and then go to next steps" - and 2026-12-01: "dont' hide things from the user". The agent's call is
    held at its card (presswait), so it raises the next only after his press; cards raised with no call held (here) each stand where they were
    raised. The agent hears what came of a press, with what still waits, and takes back what the press changed. Invented people."""
    setUp, coding_ended, card, press = (AFailedPressIsHandedBack.setUp, AFailedPressIsHandedBack.coding_ended, AFailedPressIsHandedBack.card,
                                        AFailedPressIsHandedBack.press)

    def email(self, tid, to, words):
        rid = self.s.add_review({'TaskId': tid, 'Kind': 'slot', 'Status': 'pending', 'Reason': 'assistant wrote this email - approve to send',
                                 'Deliver': json.dumps({'channel': 'email', 'to': [to], 'cc': [], 'subject': 'Ledger fix', 'slot': to})})
        self.s.update_review_draft(rid, words, None, by='agent:assistant'); return rid

    def answered(self, tid, words, when=None):
        cid = self.s.add_comment(tid, 'assistant', general.ASSISTANT_TYPE, words)
        if when: self.s._exec('UPDATE comment SET CreatedAt=? WHERE CommentId=?', (when, cid))

    def test_a_push_that_failed_is_told_once_the_email_behind_it_is_settled(self):
        # ...NOTHING WAKES IT WHILE A CARD WAITS (locked rule 3; the real-data walk, 2026-12-08: a failed post woke its agent with two cards
        # still waiting, and it wrote under them): the failure stands on its card, the email comes next, and his press on that is the one wake
        tid = self.coding_ended(); self.s.set_setting('agent_push_enabled', '1', 'test')
        self.answered(tid, 'The push and the note to Erin are set up.', '2000-01-01 00:00:00')
        push, note = self.card(tid, '', 'open_pr'), self.email(tid, 'erin@northwind.example', 'Erin - the ledger fix is live.')
        self.assertEqual([u['rids'] for u in cardqueue.state(self.s, tid)['units']], [[push['ReviewId']], [note]])
        # ...one card waits on his screen; the email is kept behind the push (every card queues - the owner, 2026-12-02: "never 2 cards waiting")
        self.assertEqual({r['ReviewId'] for r in self.s.waiting_reviews() if r['TaskId'] == tid}, {push['ReviewId']})
        self.assertEqual(cardqueue.queued(self.s, tid), {note})
        with mock.patch('taskuary.ci.open_for_task', side_effect=RuntimeError('GitHub refused the push: the branch is protected')):
            out = self.press(push)
        self.assertFalse(out['ok']); self.assertEqual(self.s.waiting_notes(tid), [], 'woken with the email still waiting')
        self.assertEqual([u['rids'] for u in cardqueue.state(self.s, tid)['units']], [[note]], 'the email still stands')
        with mock.patch('taskuary.waitroom.deliver', return_value={'delivered': 1, 'state': 'restarted'}):
            verdicts.decide(self.s, self.s.get_review(note), 'reject')
        [n] = self.s.waiting_notes(tid)
        self.assertIn('branch is protected', n['Note'])
        self.assertEqual([u['rids'] for u in cardqueue.state(self.s, tid)['units']], [], 'nothing waits')

    def test_a_push_that_went_with_the_email_still_standing_wakes_nobody(self):
        tid = self.coding_ended(); self.s.set_setting('agent_push_enabled', '1', 'test')
        self.answered(tid, 'The push and the note to Erin are set up.', '2000-01-01 00:00:00')
        push, note = self.card(tid, '', 'open_pr'), self.email(tid, 'erin@northwind.example', 'Erin - the ledger fix is live.')
        with mock.patch('taskuary.ci.open_for_task', return_value={'url': 'https://github.com/northwind/ledger/pull/12'}):
            self.assertTrue(self.press(push)['ok'])
        self.assertEqual(self.s.waiting_notes(tid), [], 'a card still waits: the press is recorded, nobody is woken')
        self.assertEqual([u['rids'] for u in cardqueue.state(self.s, tid)['units']], [[note]])

    def test_presses_in_a_row_wake_the_agent_once_after_the_last(self):
        """Walk 6 (the owner, 2026-11-23): three letters stood in a row and the agent was told it would hear once the last was pressed - then
        it was woken by every Send and wrote "Gail's copy has gone." under a card that already said Sent. One wake, after the last, naming all."""
        from taskuary import outbound
        tid = Factory(self.s).task('Send the board pack'); self.answered(tid, 'Three letters are set up.', '2000-01-01 00:00:00')
        ids = [self.email(tid, f'{n}@northwind.example', f'{n.title()} - the pack is attached.') for n in ('erin', 'gail', 'paula')]
        told = []
        with mock.patch.object(general, 'to_agent', lambda st, t, said, actor='owner', heard=None, **k: told.append(said) or (heard and heard('woke')) or 'woke'), \
             mock.patch('taskuary.learning.learn_from'), \
             mock.patch.object(outbound, 'send_out', side_effect=lambda st, ch, to, *a, **k: {'channel': ch, 'to': to, 'cc': []}), \
             mock.patch.object(outbound, 'send_block', return_value=''):
            for i, rid in enumerate(ids):
                self.assertTrue(verdicts.decide(self.s, self.s.get_review(rid), 'approve')['ok'])
                self.assertEqual(len(told), 0 if i < 2 else 1, f'after press {i + 1}')
        said = told_with(self.s, tid, *told)
        for rid in ids: self.assertIn(f'Card rv{rid} (the email to', said)

    def test_a_no_never_wakes_the_agent_and_is_told_as_his_with_the_next_turn(self):
        """The owner's live app, 2026-11-26: X, Reddit and LinkedIn stood as one card; he wanted LinkedIn only and pressed Dismiss on X, then on
        Reddit. Each Dismiss woke the agent, which wrote "X draft declined. Reddit and LinkedIn are still available for review." under the card
        still waiting. A click on a card wakes its agent only where it failed or the agent has something to do next: his no never does - with
        cards still waiting or with none - and each is told as his own with the agent's next turn."""
        tid = Factory(self.s).task('Announce the ledger portal'); self.answered(tid, 'Three posts are set up.', '2000-01-01 00:00:00')
        x, reddit, li = [self.s.add_review({'TaskId': tid, 'Kind': 'action', 'Status': 'pending', 'Reason': 'the post you asked for',
                                            'DraftText': json.dumps({'action': 'run_tool', 'type': t, 'text': 'The ledger portal is live.'})})
                         for t in ('x_post', 'reddit_post', 'linkedin_post')]
        woken = []
        with mock.patch.object(general, 'to_agent', lambda st, t, said='', actor='owner', heard=None, **k: woken.append(said) or (heard and heard('woke')) or 'woke'):
            self.assertTrue(verdicts.decide(self.s, self.s.get_review(x), 'reject')['ok'])
            self.assertTrue(verdicts.decide(self.s, self.s.get_review(reddit), 'reject')['ok'])
            self.assertEqual(woken, [], 'a Dismiss woke the agent while LinkedIn still waited')
            self.assertEqual([u['rids'] for u in cardqueue.state(self.s, tid)['units']], [[li]], 'the one he wants is his to press')
            said = events.take(self.s, tid)[0]
            for rid in (x, reddit): self.assertIn(f'Card rv{rid} (the post you asked for): {words(self.s, rid)} - he turned it down', said)
            # ...and the no that leaves nothing waiting wakes nobody either: told with the turn his next line starts
            self.assertTrue(verdicts.decide(self.s, self.s.get_review(li), 'reject')['ok'])
        self.assertEqual(woken, [], woken)
        self.assertIn(f'Card rv{li} (the post you asked for): {words(self.s, li)} - he turned it down', events.take(self.s, tid)[0])

    def test_a_yes_with_its_own_next_step_pressed_before_the_rest_is_owed_its_wake_when_a_no_ends_the_row(self):
        "One card approved first, no call waiting at it, then the other dismissed: nothing waits now, and what came of the yes is told once."
        tid = Factory(self.s).task('Answer the two issues'); self.answered(tid, 'Two comments are set up.', '2000-01-01 00:00:00')
        li, x = [self.s.add_review({'TaskId': tid, 'Kind': 'action', 'Status': 'pending', 'Reason': f'comment on issue {n}', 'NextStep': then,
                                    'DraftText': json.dumps({'action': 'comment_issue', 'repo': 'northwind/ledger', 'number': n, 'body': 'Fixed in the next release.'})})
                 for n, then in ((7, 'reply to Gail that it is fixed'), (8, None))]
        woken = []
        with mock.patch.object(general, 'to_agent', lambda st, t, said='', actor='owner', heard=None, **k: woken.append(said) or (heard and heard('woke')) or 'woke'), \
             mock.patch.object(proposals, 'execute', return_value={'url': 'https://social.example/post/1'}):
            self.assertTrue(verdicts.decide(self.s, self.s.get_review(li), 'approve')['ok'])
            self.assertEqual(woken, [], 'the other still waits: nobody is woken')
            self.assertTrue(verdicts.decide(self.s, self.s.get_review(x), 'reject')['ok'])
        self.assertEqual(len(woken), 1, woken)

    def test_separate_calls_are_separate_cards_and_a_set_raised_in_one_call_is_one_card_with_a_tab_each(self):
        """The owner, 2026-11-26 (taking back 11-25's "a run of cards is one card with tabs"): a routine change and a post stood as two tabs of
        one card. Separate calls are separate cards, one after another - never tabs; one call carrying the same post for three networks is
        ONE card with a tab each, a press on a tab settling that one alone; one act to many is the list card, never tabs."""
        from taskuary import bulkcard, cardrow
        tid = Factory(self.s).task('Announce the release'); self.answered(tid, 'It is set up.', '2000-01-01 00:00:00')
        post = lambda t, key=None: self.s.add_review({'TaskId': tid, 'Kind': 'action', 'Status': 'pending', 'Reason': 'the post you asked for',
                                                      'DraftText': json.dumps({'action': 'run_tool', 'type': t, 'text': 'We shipped the ledger export.'})})
        def call(*types, form=cardrow.TABS):        # ...list or tabs is filed once, at the call (agenttools._many)
            key, ids = bulkcard.new_key(), [post(t) for t in types]
            for i in ids: self.s._exec('UPDATE review SET Batch=?, Form=? WHERE ReviewId=?', (key, form, i))
            return ids
        a, b = post('x_post'), post('linkedin_post')                      # ...two calls: two cards, each where it was raised
        self.assertEqual(([u['rids'] for u in cardqueue.state(self.s, tid)['units']], cardqueue.sets(self.s, tid)), ([[a], [b]], {}))
        for i in (a, b): self.s.decide_review(i, 'rejected', None, 'owner')
        ids = call('x_post', 'linkedin_post', 'reddit_post')              # ...one call, three different acts: one card, a tab each
        tabs = lambda: [(t['name'], t['done'], bool(t.get('no'))) for t in next(iter(cardqueue.sets(self.s, tid).values()))]
        self.assertEqual(([u['rids'] for u in cardqueue.state(self.s, tid)['units']], tabs()), ([ids], [('X', False, False), ('LinkedIn', False, False), ('Reddit', False, False)]))
        self.s.decide_review(ids[2], 'rejected', None, 'owner')
        self.assertEqual(tabs(), [('X', False, False), ('LinkedIn', False, False), ('Reddit', True, True)], 'a press on a tab settles that one alone')
        for i in ids[:2]: self.s.decide_review(i, 'rejected', None, 'owner')
        self.assertEqual(len(tabs()), 3, 'settled, it is still the one card with its three tabs')
        many = call('linkedin_post', 'linkedin_post', 'linkedin_post', form=None)   # ...one act to many: the list card, never tabs
        self.assertEqual(([u['rids'] for u in cardqueue.state(self.s, tid)['units']], len(cardqueue.sets(self.s, tid))), ([many], 1))

    def test_a_no_to_the_only_card_that_waits_wakes_nobody(self):
        tid = Factory(self.s).task('Answer Gail'); self.answered(tid, 'The letter is set up.', '2000-01-01 00:00:00')
        only = self.email(tid, 'gail@northwind.example', 'Gail - the rate is 4%.')
        with mock.patch.object(general, 'to_agent', side_effect=AssertionError('his no is heard with his next line, never by a wake')):
            self.assertTrue(verdicts.decide(self.s, self.s.get_review(only), 'reject')['ok'])
        self.assertIn(f'Card rv{only} (the email to gail@northwind.example): {words(self.s, only)} - he turned it down', told_with(self.s, tid))


class TheChatMovedOn(unittest.TestCase):
    """THE OWNER, 2026-11-16 (said ~20 times): "The second a new prompt comes in, from manual or email, it should gray out the action card but
    never move. Why do I have to click things on top while I kept on chatting." Recorded live on a coding task: a "Push 2 commits to master and
    deploy" card stood lit above his newer line "what needs to deploy?"; he scrolled up, pressed it, and it failed. One rule for every card -
    Taskuary's own close-out and landing question included: an input after it greys it in place at once, nothing presses it, and its agent
    hears the input and raises what is still wanted under it. Invented people."""
    def setUp(self):
        self.s = MemoryStore(); self.tid = Factory(self.s).task('Deploy the ledger fix')

    def closeout(self):
        rid = self.s.add_review({'TaskId': self.tid, 'Kind': 'action', 'Status': 'pending', 'Reason': 'finishing it: close the issue it came from',
                                 'DraftText': json.dumps({'action': 'close_issue', 'closeout': True})})
        self.s._exec("UPDATE review SET CreatedAt='2026-11-16 09:00:00' WHERE ReviewId=?", (rid,))
        return rid

    def test_a_card_raised_in_his_lines_own_second_is_told_by_which_came_first(self):
        "queue-rec B, 2026-12-02: a post raised in the second he typed, just before his line, stood ungreyed beside it - the stamps tied."
        from taskuary import conversation
        before = self.closeout()
        general.wait_line(self.s, self.tid, 'hold both - the numbers changed', line_id='l-hold')
        after = self.closeout()
        self.s._exec("UPDATE comment SET CreatedAt='2026-11-16 09:00:00' WHERE TaskId=?", (self.tid,))      # ...all three in one second
        general.wait_line(self.s, self.tid, 'and tell Gail', line_id='l-gail')                         # ...his next line's write reads the tied stamps
        self.assertTrue(proposals.passed(self.s.get_review(before)), 'the one raised before his line is set aside in the line\'s own write')
        self.assertEqual(self.s.get_review(after)['Status'], 'superseded', 'and the one between his two lines by the second')
        conversation.hear(self.s, self.tid, ['l-hold', 'l-gail'])
        self.assertTrue(proposals.passed(self.s.get_review(before)), 'for good: hearing the line changes nothing')

    def test_a_close_out_greys_the_moment_his_line_comes_and_presses_nothing(self):
        from taskuary import conversation
        rid = self.closeout()
        self.assertEqual(proposals.written_past(self.s, self.tid), set())
        self.assertIn(rid, [r['ReviewId'] for r in self.s.waiting_reviews()])
        general.wait_line(self.s, self.tid, 'what needs to deploy?', line_id='l-deploy')          # ...typed while its agent works: not heard yet
        self.assertTrue(proposals.passed(self.s.get_review(rid)), 'set aside at once, in the line\'s own write, before any agent hears it')
        self.assertNotIn(rid, [r['ReviewId'] for r in self.s.waiting_reviews()]); self.assertIsNone(waiting_row(self.s, self.tid))
        out = verdicts.decide(self.s, self.s.get_review(rid), 'approve')
        self.assertTrue(out.get('passed') and not out['ok'], out)
        self.assertTrue(proposals.passed(self.s.get_review(rid)) and not self.s.get_review(rid).get('FinalText'), 'never pressed - and never gone: it is still its card, greyed')
        conversation.hear(self.s, self.tid, ['l-deploy'])                                          # ...its agent takes the line
        r = self.s.get_review(rid)
        self.assertTrue(proposals.passed(r), 'and it stays so as the agent hears it')
        # ...and the agent is told, by what it is (a card of one is named, never numbered - walk 11)
        said = next(l for l in map(str, cardqueue.cards(self.s, self.tid)) if "'state': 'set_aside'" in l)
        self.assertIn('finishing it', said)

    def reply_to_gail(self):
        """Gail asked on her thread, and her reply is ready."""
        self.s.set_setting('owner_email', 'alex@northwind.example', 'owner')                  # ...colleagues' mail: no stranger held behind trust
        mid = self.s.add_message({'TaskId': self.tid, 'ExternalId': 'g-0', 'ConversationId': 'th-gail', 'Channel': 'email', 'Subject': 'Deploy',
                                  'FromName': 'Gail Moreno', 'FromEmail': 'gail@northwind.example', 'BodyText': 'When does it go out?', 'Status': 'routed'})
        self.s._exec("UPDATE message SET CreatedAt='2026-11-16 08:00:00' WHERE MessageId=?", (mid,))
        rid = self.s.add_review({'TaskId': self.tid, 'MessageId': mid, 'Kind': 'draft_reply', 'Status': 'pending', 'DraftText': 'Hi Gail - Thursday.'})
        self.s._exec("UPDATE review SET CreatedAt='2026-11-16 09:00:00' WHERE ReviewId=?", (rid,))
        return rid

    def test_a_message_its_agent_hears_greys_what_waited_but_a_card_he_is_editing(self):
        """The owner, 2026-12-23: a message on the task moves the chat on as his line does - as its agent hears it, never before (greyed unheard, it
        could not be pressed and nothing ever heard her) - but for a card he has put his hand to."""
        from taskuary import conversation
        rid, act = self.reply_to_gail(), self.closeout()
        paula = self.s.add_message({'TaskId': self.tid, 'ExternalId': 'p-1', 'ConversationId': 'chat-paula', 'Channel': 'teams', 'Subject': '',
                                    'FromName': 'Paula Vance', 'FromEmail': 'paula@northwind.example', 'BodyText': 'Can you add me to the rollout?', 'Status': 'routed'})
        self.assertEqual(proposals.written_past(self.s, self.tid), set(), "nobody has heard Paula's line yet")
        self.s.hold_review_edit(rid, {'text': 'Hi Gail - Thursday, as planned.'})
        conversation.hear(self.s, self.tid, turn=True)                                             # ...its agent hears Paula's line
        self.assertEqual([self.s.get_review(x)['Status'] for x in (rid, act)], ['pending', 'superseded'], 'his edited reply stands')
        self.assertTrue(conversation.heard(self.s, self.tid, 'mail', [paula]))
        self.s.add_message({'TaskId': self.tid, 'ExternalId': 'g-1', 'ConversationId': 'th-gail', 'Channel': 'email', 'Subject': 'RE: Deploy',
                            'FromName': 'Gail Moreno', 'FromEmail': 'gail@northwind.example', 'BodyText': 'Hold it until Friday.', 'Status': 'routed'})
        self.assertEqual(proposals.written_past(self.s, self.tid), set(), "Gail wrote again on her thread: unheard, it moves nothing")
        general.wait_line(self.s, self.tid, 'hold everything', line_id='l-hold')                    # ...his own line redirects the whole task
        self.assertTrue(all(proposals.passed(self.s.get_review(x)) for x in (rid, act)), 'his own line passes his edited card too')

    def test_the_senders_newer_mail_waits_by_the_box_while_he_edits_her_reply(self):
        """A card he has started editing is his until he settles it (the owner, 2026-12-23): the reply stays his to press, his edit on it, and her mail waits by
        the box - no agent is handed it until the card is settled."""
        from taskuary import ingest
        rid = self.reply_to_gail()
        self.s.hold_review_edit(rid, {'text': 'Hi Gail - Thursday, as planned.'})
        mid = self.s.add_message({'TaskId': self.tid, 'ExternalId': 'g-1', 'ConversationId': 'th-gail', 'Channel': 'email', 'Subject': 'RE: Deploy',
                                  'FromName': 'Gail Moreno', 'FromEmail': 'gail@northwind.example', 'BodyText': 'Hold it until Friday.', 'Status': 'routed'})
        with mock.patch.object(ingest, 'live_agent', return_value='general'), mock.patch.object(ingest, 'start_lifted', return_value=None),              mock.patch.object(general, 'to_agent', return_value='told') as passed_in:
            self.assertTrue(ingest.thread_moved(self.s, self.tid, {'channel': 'email'}, mid, {'intent': 'task'}, 'triage'), 'owed to its agent, heard once the card is settled')
        r = self.s.get_review(rid)
        self.assertEqual(r['Status'], 'pending', 'the reply still waits for his press')
        self.assertIn('Thursday, as planned', r.get('OwnerEdit') or '', 'his edit is kept on it')
        self.assertEqual(passed_in.call_count, 0, 'her mail waits by the box while the card waits')

    # ONE SENTENCE FOR A GREYED CARD ON EVERY SURFACE (2026-11-17): his own answer to the sender read "you wrote again", and a press on a card
    # the sender's new mail moved past was refused with "set aside when you moved on" - the chat, the press and the page said three things
    def test_his_own_answer_to_the_sender_says_he_answered_them(self):
        self.s.set_setting('owner_email', 'alex@northwind.example', 'owner')
        mid = self.s.add_message({'TaskId': self.tid, 'ExternalId': 'g-1', 'ConversationId': 'th-1', 'Channel': 'email', 'Subject': 'Pilot',
                                  'FromName': 'Gail Moreno', 'FromEmail': 'gail@northwind.example', 'BodyText': 'Can you price site two?', 'Status': 'routed'})
        self.s._exec("UPDATE message SET CreatedAt='2026-11-16 08:00:00' WHERE MessageId=?", (mid,))
        rid = self.s.add_review({'TaskId': self.tid, 'MessageId': mid, 'Kind': 'draft_reply', 'Status': 'pending', 'DraftText': 'Hi Gail - yes, by Friday.'})
        self.s._exec("UPDATE review SET CreatedAt='2026-11-16 09:00:00' WHERE ReviewId=?", (rid,))
        self.s.add_message({'TaskId': self.tid, 'ExternalId': 'a-1', 'ConversationId': 'th-1', 'Channel': 'email', 'Subject': 'RE: Pilot', 'Direction': 'out',
                            'FromName': 'Alex Doyle', 'FromEmail': 'alex@northwind.example', 'BodyText': 'Done - see attached.', 'Status': 'routed'})
        self.assertEqual(proposals.passed_why(self.s, self.s.get_review(rid)), 'Not sent - you answered Gail Moreno yourself')

    def test_a_press_on_a_card_the_sender_wrote_under_is_never_refused_as_moved_past(self):
        # ...the owner, 2026-12-03: her mail waits by the box, and it greys nothing. This reply no agent wrote, on a task none worked, is
        # checked against the thread as ever (verdicts.context_moved) - an agent's goes on the press (verdicts.stands)
        rid = self.reply_to_gail()
        self.s.add_message({'TaskId': self.tid, 'ExternalId': 'g-1', 'ConversationId': 'th-1', 'Channel': 'email', 'Subject': 'Deploy',
                            'FromName': 'Gail Moreno', 'FromEmail': 'gail@northwind.example', 'BodyText': 'Hold the deploy until Friday.', 'Status': 'routed'})
        out = verdicts.decide(self.s, self.s.get_review(rid), 'approve')
        self.assertTrue(out.get('stale')); self.assertNotIn('passed', out); self.assertEqual(self.s.get_review(rid)['Status'], 'pending')

    def test_the_landing_question_greys_by_the_same_rule(self):
        landing._save(self.s, self.tid, {'start': 'abc', 'cwd': HELD, 'base': 'master', 'proposal': {'how': 'pr', 'why': 'ship it', 'at': '2026-11-16 09:00:00'}})
        self.assertEqual([u['rids'] for u in cardqueue.state(self.s, self.tid)['units']], [[cardqueue.LAND]])
        general.wait_line(self.s, self.tid, 'what needs to deploy?', line_id='l-deploy')
        self.assertEqual(cardqueue.state(self.s, self.tid)['units'], [], 'greyed: no longer the card that stands')
        from taskuary import conversation
        self.assertTrue(landing.pass_over(self.s, self.tid, conversation.ep('2026-11-16 09:00:00') - 1) is False, 'an input before it moves nothing')
        conversation.hear(self.s, self.tid, ['l-deploy'])
        self.assertTrue(landing.record(self.s, self.tid)['proposal'].get('passed'))
        self.assertFalse(landing.asked(self.s, self.tid))

    def test_a_push_raised_again_after_its_press_was_refused_keeps_its_place_before_the_email(self):
        """Recorded on the real CLI, 2026-11-16: Push was refused, the agent set the push up again, and it went behind the email announcing it
        - which then stood first; the agent took the email back and wrote it again. A card asked again while it still stands keeps its place."""
        from taskuary import conversation
        ask = {'owed': True, 'ask': True, 'own': True, 'branch': 'fix', 'repo': 'northwind/ledger', 'answers': [{'how': 'pr'}], 'line': 'fix is 1 commit ahead of master'}
        landing._save(self.s, self.tid, {'start': 'abc', 'cwd': HELD, 'base': 'master', 'proposal': {'how': 'pr', 'why': 'ship it', 'at': '2026-11-16 09:00:00'}})
        note = self.s.add_review({'TaskId': self.tid, 'Kind': 'slot', 'Status': 'pending', 'DraftText': 'Erin - the fix is live.', 'Reason': 'assistant wrote this email - approve to send',
                                  'Deliver': json.dumps({'channel': 'email', 'to': ['erin@northwind.example'], 'cc': [], 'subject': 'Fix', 'slot': 'erin'})})
        self.s._exec("UPDATE review SET CreatedAt='2026-11-16 09:00:05' WHERE ReviewId=?", (note,))
        with mock.patch.object(landing, 'state', return_value=ask), mock.patch('taskuary.agentchannels.landing_proposed', lambda *a: None):
            landing.propose(self.s, self.tid, 'pr', 'the pull request was refused - asking again')
        self.assertEqual([u['rids'] for u in cardqueue.state(self.s, self.tid)['units']], [[cardqueue.LAND], [note]])

    def test_a_draft_the_working_turn_wrote_after_his_line_stands_when_the_line_is_heard(self):
        """The owner's live task, 2026-11-16 ("there was no earlier draft. This is broken?"): an ask came in on WhatsApp, the agent started, he
        typed "Do it for the Hillside school" at 15:29:22 while it worked, and the turn - which never read his line - finished its draft at
        15:30:31. The next turn heard his line and set that draft aside, and it read "set aside when you moved on" as if he had done something
        to a draft he never saw. THE OWNER'S STORED TASK, 2026-12-10 (seed 40 of tests/test_card_invariants.py: the same shape heard at a restart
        put out a card that was lit): his line greys what stood when he typed it, never a card raised after it - the draft stands, his to press."""
        from taskuary import conversation
        general.wait_line(self.s, self.tid, 'Do it for the Hillside school', line_id='l-school')
        self.s._exec("UPDATE comment SET CreatedAt='2026-11-16 15:29:22' WHERE LineId='l-school'")
        rid = self.s.add_review({'TaskId': self.tid, 'Kind': 'slot', 'Status': 'pending', 'DraftText': 'Hi - the form for Lakeside is attached.',
                                 'Reason': 'assistant wrote this email - approve to send', 'Deliver': json.dumps({'channel': 'email', 'to': ['gail@northwind.example']})})
        self.s._exec("UPDATE review SET CreatedAt='2026-11-16 15:30:31' WHERE ReviewId=?", (rid,))
        self.assertEqual(proposals.written_past(self.s, self.tid), set(), 'written after his line: nothing moved past it before it is heard')
        conversation.hear(self.s, self.tid, ['l-school'])                                     # ...the next turn takes his line
        self.assertEqual(self.s.get_review(rid)['Status'], 'pending', 'newer than his line: hearing the line greys nothing raised after it')

    def test_a_card_a_line_came_after_says_he_wrote_after_it(self):
        rid = self.closeout()
        general.wait_line(self.s, self.tid, 'what needs to deploy?', line_id='l-deploy')
        self.assertEqual(proposals.passed_why(self.s, self.s.get_review(rid)), 'Not sent - you wrote "what needs to deploy?" after it')


class ASendIsSaidByItsCard(unittest.TestCase):
    """The owner, 2026-11-25, twice in one night on a WhatsApp reply: Send woke the agent and it wrote "You sent Gabi..." under the card that
    read Sent - once while it was still at work (the waiting room handed it the press as it stopped), once at rest with no summary filed. Words
    he sent are said by their card; the agent hears them in its next turn, and is woken only where it said a step of its own follows."""
    def setUp(self):
        self.s = MemoryStore(); self.tid = self.s.create_task({'Title': 'Reply to Gail', 'Kind': 'general', 'Status': 'open'}, 'owner')

    def test_a_send_no_agent_wrote_starts_no_turn_and_an_agents_own_is_told_once_with_a_step_named_after_it_or_none(self):
        """The owner, 2026-12-09: a press is its call's answer, and only a call that is gone is woken for. A reply no agent wrote never had a
        call: its Send starts nothing, at work or at rest. An agent's own card whose call is gone is told what came of it - `then` or none."""
        rid = sent_card(self.s, self.tid, by='')
        with mock.patch.object(general, 'to_agent', return_value='told') as told:
            for busy in (True, False):
                with mock.patch.object(general, 'at_work', return_value=busy):
                    self.assertEqual(approved(self.s, rid), '', f'at work: {busy}')
            told.assert_not_called()
        for then in ('tell Ray the date is fixed', None):
            own = sent_card(self.s, self.tid, then)
            with mock.patch.object(general, 'to_agent', lambda st, t, said='', actor='owner', heard=None, **k: [heard and heard('told'), 'told'][1]):
                self.assertEqual(approved(self.s, own), 'told')
                self.assertEqual(approved(self.s, own), '', 'once')

    def test_a_send_never_answers_a_question_its_agent_asked(self):
        """Walk 20: a reply card to a vendor and ONE question on what headcount to share, in the same turn - his words sent to someone else are
        not his answer to it. Only his answer closes a question (a question comes alone - the owner, 2026-11-30)."""
        rid, sess = sent_card(self.s, self.tid, by=''), SimpleNamespace(sid='run1', task_id=self.tid, alive=True, waiting=lambda: True)
        head = 'What headcount should I share with them?'
        with mock.patch.object(general, 'to_agent', return_value='told') as told, mock.patch.dict(term.SESSIONS, {'run1': sess}, clear=True),              mock.patch.object(general, 'at_work', return_value=False):
            self.assertTrue(ws.record(self.s, self.tid, 'run1', 'input_needed', text=head, source='api'))
            self.assertEqual(approved(self.s, rid), '')       # ...the Send is its card's
            told.assert_not_called()
            self.assertEqual([r['text'] for r in ws.status(self.s, self.tid)['requests']], [head], 'his Send answered nothing')
            act = acted_card(self.s, self.tid)
            self.assertEqual(approved(self.s, act), 'told')            # ...an act its agent raised, its call gone

    def test_an_approved_merge_whose_call_is_gone_wakes_it_once_with_a_step_named_after_it_or_none(self):
        for then in (None, 'deploy, then reply that it is live'):
            merge = acted_card(self.s, self.tid, then)
            self.s.add_comment(self.tid, 'assistant', general.ASSISTANT_TYPE, f'The merge is set up ({then}).')
            told = []
            with mock.patch.object(general, 'start_session', return_value=SimpleNamespace(send_prompt=lambda text, **k: [(k.get('on_ask') or str)(), told.append(text)])), \
                 mock.patch.object(general, 'handles', return_value=True):
                self.assertEqual(approved(self.s, merge), 'woke')
                until(lambda: told, 5)
                self.assertEqual(approved(self.s, merge), '', 'once')
            self.assertEqual(len(told), 1)


@pytest.mark.parametrize('road', ['tool', 'cli', 'marker'])
def test_then_is_kept_on_the_card_whatever_road_raised_it_and_a_rewrite_without_it_clears_it(road):
    """One rule on every road a card is raised by - an agent's tool (general CLI, Codex, API agents over MCP), `taskuary --reply/--draft --then`
    (the CLI's endpoint, server._raising) and a TASKUARY-PROPOSE mark - kept on the card itself, so a restart between the card and his press
    keeps it. A later raise of the same card speaks for it: rewritten with no `then`, it has none. The card's record only: it decides no wake."""
    s = MemoryStore(); tid = Factory(s).task('Onboard the new hire')
    text = '5'
    doors = {'propose': lambda t, p: {'ok': bool(q := proposals.queue(s, t, p)), 'review': q and q['reviewId']}}
    def raise_(then, words):
        p = {'action': 'settings', 'changes': [{'name': 'poll_minutes', 'value': words}]}
        if road == 'tool': agenttools.call(s, tid, 'propose', {'kind': 'act', **p, **({'then': then} if then else {})}, doors)
        elif road == 'marker': proposals.queue(s, tid, {**p, **({'then': then} if then else {})})
        else:
            with card.raising(s, tid, then): proposals.queue(s, tid, p)
        return s._rows("SELECT * FROM review WHERE TaskId=? ORDER BY ReviewId DESC", (tid,))[0]
    first = raise_('tell Erin it is up', text)
    assert card.then_of(s.get_review(first['ReviewId'])) == 'tell Erin it is up'
    assert card.then_of(s.get_review(raise_('', text + '0')['ReviewId'])) == ''


def test_the_to_do_a_card_does_is_ticked_by_its_press_and_nobody_is_woken_for_it():
    """Walk 22, 2026-11-25 (Codex): every card carried `then: "mark the to-do complete"`, so every Send, Post and bulk run woke the agent to tick
    a box and say under the card what the card already said. The card names the to-do it does (`todo`); the press that goes ticks it - plain
    code, no `then`, no turn needed for it - and with several cards for one to-do, only once the last has gone."""
    s = MemoryStore(); tid = Factory(s).task('Write the onboarding skill')
    todo = s.merge_task_checklist(tid, ['Save the onboarding skill'], 'owner')[0]['id']
    doors = {'propose': lambda t, p: {'ok': bool(q := proposals.queue(s, t, p)), 'review': q and q['reviewId']}}
    done = lambda: next(i['done'] for i in s.task_checklist(tid) if i['id'] == todo)
    for name in ('Onboarding check', 'Offboarding check'):          # ...two cards for one to-do (one skill card stands on a task: two routines)
        agenttools.call(s, tid, 'propose', {'kind': 'routine', 'routine': name, 'todo': todo, 'prompt': 'Day one: the laptop.'}, doors)
    a, b = s._rows("SELECT * FROM review WHERE TaskId=? ORDER BY ReviewId", (tid,))
    assert 'todo' not in a['DraftText'], 'the to-do is the card\'s record, never part of what runs'
    with mock.patch.object(general, 'to_agent', return_value='woke') as told:
        assert verdicts.decide(s, a, 'approve')['ok'] and not done(), 'a card for it still waits'
        assert verdicts.decide(s, b, 'approve')['ok'] and done()
    assert told.call_count == 1, 'no call waits at them: its agent hears what came of both once, when nothing waits'


def test_a_step_he_approved_while_another_card_stood_is_told_when_he_dismisses_that_one():
    "Its agent hears nothing while a card waits - and the press that left none was a dismiss, which told only of cards that were no step: the result was never heard."
    from taskuary import shellgate
    s = MemoryStore(); tid = Factory(s).task('Make the report')
    proposals.queue(s, tid, {'action': 'settings', 'changes': [{'name': 'poll_minutes', 'value': '5'}]}, 'agent')
    s.add_review({'TaskId': tid, 'Status': 'pending', 'Kind': 'action', 'DraftText': json.dumps({'action': 'shell_act', 'sid': 'sid1', 'command': 'make report', 'cwd': '/tmp', 'what': 'Run make report'})})
    b, a = s._rows("SELECT * FROM review WHERE TaskId=? ORDER BY ReviewId", (tid,))
    with mock.patch.object(general, 'to_agent', return_value='woke') as told, mock.patch.object(shellgate, 'launch_owner', return_value=(0, 'built ok', None)):
        verdicts.decide(s, a, 'approve'); assert not told.call_count, 'the second card still waits'
        verdicts.decide(s, b, 'reject')
    assert told.call_count == 1, 'what came of the step is heard once nothing waits'


def test_a_landing_no_call_waits_at_is_handed_to_its_agent_with_a_step_named_after_it_or_none():
    s = MemoryStore(); tid = Factory(s).task('Fix the export', kind='coding'); s.add_transcript(tid, 'run1', 'Fixed the export.', 'claude', HELD)
    for n, then in enumerate(('', 'check the deploy is live'), 1):
        landing._save(s, tid, {'proposal': {'how': 'merge', **({'then': then} if then else {})}})
        with mock.patch('taskuary.waitroom.deliver', return_value={}), mock.patch.object(general, 'at_work', return_value=False):
            landing._landed(s, tid, 'merge', f'Merged fix-export into main ({then or "quiet"}).', 'owner')
        assert len(s.waiting_notes(tid)) == n, then


# ── THE SAME CALL MADE AGAIN (agenttools._again): it waits at the card it raised - and only at one that still waits for his press
def _mail(w): return lambda: w.tool('propose', kind='email', to='paula@northwind.example', subject='Launch', text='Hi Paula - the launch moved to Friday. Alex')
def _aside(f):
    box = {}; threading.Thread(target=lambda: box.update(out=f()), daemon=True).start(); return box


def test_a_letter_whose_send_failed_is_proposed_again_on_a_card_of_its_own():
    from tests.contract.test_a_second_call_waits_at_its_own_call_contract import World
    with World(fail=True) as w:
        a = _aside(_mail(w)); assert until(lambda: w.ids('pending')); time.sleep(.3)
        w.press(min(w.ids())); assert until(lambda: 'out' in a)
        _aside(_mail(w)); assert until(lambda: len(w.ids()) == 2, 8), 'the failed card was waited at, and its old failure was the answer for good'


def test_a_card_raised_after_a_send_that_failed_is_on_his_screen_and_is_the_one_to_press():
    """The loop audit, 2026-12-27: a letter to Paula failed and stood with its Try again; the agent's next one, to Gail, was kept behind it - on
    no screen, its call waiting for good. The failed card stays where it is, the new one is drawn at the foot and is the one in front."""
    from taskuary import card, cardqueue, cardrow
    from tests.contract.test_a_second_call_waits_at_its_own_call_contract import World
    with World(fail=True) as w:
        a = _aside(_mail(w)); assert until(lambda: w.ids('pending')); time.sleep(.3)
        w.press(first := min(w.ids())); assert until(lambda: 'out' in a)
        b = _aside(lambda: w.tool('propose', kind='email', to=['gail@northwind.example'], subject='Launch', text='Hi Gail - the launch moved. Alex'))
        assert until(lambda: len(w.ids()) == 2, 8); new = max(w.ids())
        drawn = lambda: [r['Key'] for r in w.s._rows("SELECT Key FROM chatlog WHERE TaskId=? AND Kind='card' AND State='pending' ORDER BY Id", (w.tid,))]
        assert until(lambda: drawn() == [f'r:{first}', f'r:{new}'], 5), drawn()
        assert not cardqueue.queued(w.s, w.tid) and cardrow.waiting(w.s, w.tid)['Key'] == f'r:{new}'
        assert card.front_review(w.s, w.tid)['ReviewId'] == new, 'the phone and the page press the same card'
        w.press(new, 'reject'); assert until(lambda: 'out' in b, 8), 'his answer reached the call that waited'
        assert w.s.get_review(first)['Status'] == 'pending' and card.front_review(w.s, w.tid)['ReviewId'] == first, 'the failed one is still his to try again'


def test_what_the_agent_says_of_a_send_that_failed_and_its_next_card_stand_under_it():
    """The loop audit, 2026-12-27: its turn over, his Send was refused, the agent was woken and said why - and the chat drew none of it, nor the
    card it raised next: the failed card read as one still waiting, and nothing is drawn under that. Pressed again, what stands there stays."""
    from taskuary import chatlog, turnend
    from tests.contract.test_a_second_call_waits_at_its_own_call_contract import World
    with World(fail=True) as w:
        s, tid = w.s, w.tid; w.stop()
        say = lambda x: (s.add_comment(tid, 'assistant', general.ASSISTANT_TYPE, x), turnend.unstart(s, tid), chatlog.catch_up(s, tid))
        chat = lambda: json.dumps(chatlog.serve(s, tid)['items'])
        _mail(w)(); say('The email is set up.')
        say('Something under a card he has not pressed.'); assert 'Something under' not in chat(), 'locked rule 10 holds as before'
        w.press(first := min(w.ids())); say('The mailbox refused it - I can post it instead.')
        assert 'I can post it instead' in chat(), 'its answer to the failure was kept from him'
        w.tool('propose', kind='email', to='gail@northwind.example', subject='Launch', text='Hi Gail - the launch moved. Alex')
        drawn = lambda: [c['id'] for x in chatlog.serve(s, tid)['items'] for c in ([x] if x['kind'] == 'card' else x.get('cards') or []) if c['status'] == 'pending']
        assert until(lambda: drawn() == [f'r:{first}', f'r:{max(w.ids())}'], 5), drawn()
        w.press(first); assert 'I can post it instead' in chat() and len(drawn()) == 2, 'pressed again, it took what stood under it away'


def test_his_no_to_one_of_two_identical_calls_is_the_others_too():
    from tests.contract.test_a_second_call_waits_at_its_own_call_contract import World
    with World() as w:
        a = _aside(_mail(w)); assert until(lambda: w.ids('pending')); time.sleep(.4)
        b = _aside(_mail(w)); time.sleep(.6)
        w.press(min(w.ids()), 'reject')
        assert until(lambda: 'out' in a and 'out' in b, 8) and len(w.ids()) == 1, 'the card he turned down came straight back'


@pytest.mark.parametrize('how', ['closed', 'stopped'])
def test_words_queued_behind_a_turn_he_ends_start_nothing(how):
    s = MemoryStore(); tid = Factory(s).task('Move the call')
    s.add_comment(tid, 'owner', general.USER_TYPE, 'Ask Erin'); s.add_comment(tid, 'assistant', general.ASSISTANT_TYPE, 'Asked.')
    with mock.patch.object(general, '_selected', return_value=('cli:claude', 'Claude', '')): ses = general.GeneralSession(s, tid)
    with mock.patch.dict(term.SESSIONS, {ses.sid: ses}, clear=True), mock.patch.object(general, 'start_session') as started:
        ses._lock.acquire(); ses.busy, ses.last = True, time.time()            # ...a turn at work
        general.to_agent(s, tid, 'The letter went', pressed=True, start=True); time.sleep(.3)
        if how == 'closed': s.update_task(tid, {'Status': 'done'}, 'owner')
        ses.close()
        try: ses._lock.release()
        except RuntimeError: pass
        assert stays(lambda: not started.called, 1.5)


def test_all_follow_ups_waiting_on_a_failed_start_remain_unheard():
    with closing(MemoryStore()) as store:
        tid = Factory(store).task('Send the close')
        started, unblock, failed = threading.Event(), threading.Event(), threading.Event()
        def start(*args, **kwargs):
            started.set()
            assert unblock.wait(5)
            raise RuntimeError('no AI is connected')
        with mock.patch.object(general, 'start_session', side_effect=start):
            assert general.follow_up(store, tid, said='The first letter went.', cut=True, failed=lambda error: failed.set())
            try:
                assert started.wait(5)
                assert general.follow_up(store, tid, said='The second letter went.', cut=True)
            finally:
                unblock.set()
            assert failed.wait(5)
        text, _ = events.take(store, tid)
        assert text.count('The first letter went.') == 1
        assert text.count('The second letter went.') == 1
        assert text.index('The first letter went.') < text.index('The second letter went.')


def test_lost_card_reply_replays_all_tabs_without_raising_them_again():
    from taskuary import cardrow, chatlog, presswait
    with closing(MemoryStore()) as store:
        tid = Factory(store).task('Publish the close')
        args = {'kind': 'post', 'text': 'The close is ready.', 'networks': [{'network': 'linkedin'}, {'network': 'mastodon'}]}
        with chatlog.filing(store, tid):
            rids = [store.add_review({'TaskId': tid, 'Kind': 'action', 'Status': 'pending', 'Batch': 'test-tabs', 'Form': cardrow.TABS,
                                     'DraftText': json.dumps({'action': 'comment_issue', 'body': text})}) for text in ('First tab', 'Second tab')]
        cardrow.asked(store, tid, rids, agenttools._ask('propose', args))
        store.decide_review(rids[0], 'approved', json.dumps({'result': {'commented': 'northwind/ledger#7'}}), 'owner')
        assert agenttools._again(store, tid, 'propose', args) == rids

        def finish(*args, **kwargs):
            store.decide_review(rids[1], 'rejected', None, 'owner')
            return True
        token = agenttools.GIVEN.set([])
        try:
            with mock.patch.object(presswait, 'hold', side_effect=finish):
                partial = json.loads(agenttools.held(store, tid, '', rids, SimpleNamespace(alive=True)))
        finally:
            agenttools.GIVEN.reset(token)
        assert ['done' in x for x in partial['results']] == [True, False]

        # Lose the reply, and let a wake consume its events before the call is retried.
        assert agenttools._again(store, tid, 'propose', args) == rids
        events.commit(store, tid, upto=events.top(store, tid))
        box = []
        token = agenttools.GIVEN.set(box)
        try:
            live = SimpleNamespace(alive=True)
            with mock.patch.object(agenttools, 'holder', return_value=live), mock.patch.object(agenttools, 'turn', return_value=live), \
                 mock.patch.object(agenttools, '_card_call', side_effect=AssertionError('duplicate card')):
                replay = json.loads(agenttools.call(store, tid, 'propose', args, {}))
        finally:
            agenttools.GIVEN.reset(token)
        assert replay['results'] == partial['results']
        agenttools.delivered(store, tid, box)
        assert agenttools._again(store, tid, 'propose', args) == []


def test_a_non_waiting_card_call_can_be_made_again_after_the_card_settles():
    from taskuary import cardrow
    with closing(MemoryStore()) as store:
        tid = Factory(store).task('Send the close')
        args = {'kind': 'email', 'to': ['erin@northwind.example'], 'text': 'The close is ready.'}
        rid = store.add_review({'TaskId': tid, 'Kind': 'action', 'Status': 'pending', 'DraftText': '{}'})
        cardrow.asked(store, tid, [rid], agenttools._ask('propose', args), waits=False)
        assert agenttools._again(store, tid, 'propose', args) == [rid]
        store.decide_review(rid, 'approved', None, 'owner')
        assert agenttools._again(store, tid, 'propose', args) == []


def test_retry_waiting_for_its_own_call_replays_a_declined_card():
    from taskuary import cardrow
    with closing(MemoryStore()) as store:
        tid = Factory(store).task('Send the close')
        args = {'kind': 'email', 'to': ['erin@northwind.example'], 'text': 'The close is ready.'}
        rid = store.add_review({'TaskId': tid, 'Kind': 'action', 'Status': 'pending', 'DraftText': '{}'})
        cardrow.asked(store, tid, [rid], agenttools._ask('propose', args))
        active = {'id': f'r:{rid}', 'rids': [rid], 'what': 'Send the close'}
        lock = agenttools.line(store, tid)
        result, looking = [], threading.Event()
        def front(*_):
            if store.get_review(rid)['Status'] != 'pending': return None
            looking.set()
            return active
        live = SimpleNamespace(alive=True)
        with mock.patch.object(agenttools, 'holder', return_value=live), mock.patch.object(agenttools, 'turn', return_value=live), \
             mock.patch.object(agenttools, 'front', side_effect=front), \
             mock.patch.object(agenttools, '_card_call', side_effect=AssertionError('duplicate card')):
            with lock:
                retry = threading.Thread(target=lambda: result.append(json.loads(agenttools.call(store, tid, 'propose', args, {}))))
                retry.start()
                assert looking.wait(5)
                store.decide_review(rid, 'rejected', None, 'owner')
            retry.join(5)
        assert not retry.is_alive()
        assert result[0]['review'] == rid
        assert 'not_done' in result[0]
