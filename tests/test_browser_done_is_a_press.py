"""THE VIEW'S DONE IS A PRESS (the spine audit, 2026-11-09). A step handed to the owner on the agent's page - a captcha, a code only he
has - has a Done on the view (a held press is a card in the chat since 2026-11-18, never handed over on the page). It went to a chat as words typed in the owner's name: a bubble they never wrote, a turn of its own, and
known to the server only by matching those words. It is their press now, by the road every other press takes: the hand-over closes, the
agent is told by Taskuary that they SAY it is done (nothing saw the page move, so it looks first), and the page reads one quiet line.
And the press the page itself saw read "You browser act pressed." under Taskuary's own line saying the same. Invented people."""
import json, time, unittest
from types import SimpleNamespace
from unittest import mock

from taskuary import browsergate as bg, browserview, general, workerstate as ws
from taskuary.store import MemoryStore
from taskuary.testing import Factory, turn_told
from tests.waiting import until, stays

PAY, SITE = 'https://pay.vendor.example/checkout', 'vendor.example'      # the one name of a site (signin.site_name)


def signin_mod():
    from taskuary import signin
    return signin


class DoneIsAPress(unittest.TestCase):
    def setUp(self):
        self.s = MemoryStore(); self.tid = Factory(self.s).task('Pay the course fee')
        self.told = []
        self.sess = SimpleNamespace(sid='run1', alive=True, task_id=self.tid, send_prompt=lambda text, as_owner=True, **k: self.told.append((turn_told(self.s, self.tid, text), as_owner)))
        live = mock.patch.dict('taskuary.terminal.SESSIONS', {'run1': self.sess}, clear=True); live.start()
        self.addCleanup(live.stop)
        up = mock.patch.object(browserview, 'state', return_value={'open': True, 'url': PAY}); up.start(); self.addCleanup(up.stop)

    def turn(self):
        "The agent handed the page over for a step only a person can do."
        with mock.patch.object(browserview, 'state', return_value={'open': True, 'url': PAY}):
            return browserview.your_turn(self.s, self.tid, 'run1', 'tick the "I\'m not a robot" box', watch=None)
    def heard(self):
        return until(lambda: self.told, 5) or self.told
    def lines(self): return [m['content'][0]['text'] for m in general.press_lines(self.s, self.tid)]
    def said(self): return [c['Body'] for c in self.s.list_comments(self.tid, internal=True) if c.get('ActorType') == general.USER_TYPE]
    def open(self): return [r['RequestId'] for r in ws.open_requests(ws.events(self.s, self.tid))]

    def test_every_answer_says_whether_the_page_is_on_his_screen_and_his_line_past_the_step_tells_the_agent_it_left(self):
        """The owner, 2026-12-09 (real Codex, his live log): the agent wrote "I opened the portal, it's waiting for you to sign in" over
        nothing on his screen - the browser tool said "on his screen" whatever his view drew, and his line greying the step's card took the
        page off it with its agent never told. ONE fact (browserview.pane) is what his view draws by and what every answer says: on his
        screen while the browser is open on a page, until his Hide - kept for the task - and shown again for a step handed to him."""
        from fastapi.testclient import TestClient
        from taskuary import agenttools, webtools, pagestep, proposals, server
        self.addCleanup(browserview._folds().clear)
        self.s.add_comment(self.tid, 'owner', general.USER_TYPE, 'pay the course fee on the portal')
        def browse():
            with mock.patch.object(webtools, 'browse', return_value='DONE: Opened it.'): return agenttools.call(self.s, self.tid, 'browser', {'act': 'open', 'url': PAY}, {})
        self.assertIn('on_his_screen: true', browse(), 'it browses: the page is beside his chat, and the answer says so')
        self.assertNotIn('on his screen', agenttools.TOOLS['browser'][1], 'the tool says what it does, never where his eyes are')
        c = TestClient(server.app, base_url='http://127.0.0.1', headers={'X-Taskuary-Token': server.cfg['server'].get('token') or ''})
        with mock.patch.object(server, 'store', self.s):
            hid = c.post('/api/terminals/run1/browser/hide', json={'hidden': True}).json()
            self.assertEqual((hid['open'], hid['shown'], hid['hidden']), (True, False, True), 'his Hide: open still, off his screen')
            self.assertFalse(c.get('/api/terminals/run1/browser').json()['shown'], 'the read his view draws by says the same')
        self.assertIn('on_his_screen: false (he hid it)', browse(), 'the agent goes on working in it, told he does not see it')
        with mock.patch.object(signin_mod(), 'shows_signin', return_value=False), mock.patch.object(bg, 'page_error', return_value=''), \
             mock.patch('taskuary.presswait.raised'):
            got = browserview.hand_over(self.s, self.tid, 'tick the "I\'m not a robot" box', '', 'run1', watch=None)
        self.assertTrue(browserview.pane(self.s, self.tid)['shown'])
        card = pagestep.card_id(self.s, self.tid, self.open()[0])
        self.s.add_comment(self.tid, 'owner', general.USER_TYPE, 'forget the portal - just send me the invoice')
        self.assertIn(card, proposals.set_aside_drafts(self.s, self.tid, before=time.time() + 1))
        self.assertFalse(browserview.pane(self.s, self.tid)['shown'], 'his line moved past the step: his hide stands again')
        self.assertIn('forget the portal', json.loads(agenttools.came(self.s, [card], ''))['not_done'], 'and the call held at its card is not done, with his line')
        with mock.patch.object(server, 'store', self.s): self.assertTrue(c.post('/api/terminals/run1/browser/hide', json={'hidden': False}).json()['shown'], 'his press on the chip')
        with mock.patch.object(browserview, 'state', return_value={'open': True, 'url': 'file:///tmp/receipt.html'}):
            browserview._folds().clear()
            self.assertFalse(browserview.pane(self.s, self.tid)['shown'], "the agent's own file takes no room until he opens it")

    def test_done_on_the_view_closes_the_step_and_is_never_a_line_the_owner_typed(self):
        from taskuary import pagestep
        rid = self.turn(); pagestep.sync(self.s, self.tid)            # ...the step's card, as the chat makes it (chatlog.advance)
        out = ws.answer(self.s, self.tid, rid, '', press=True)
        self.assertEqual((out['delivered'], out['state']), (True, 'delivered'))
        [(words, as_owner)] = self.heard()
        self.assertFalse(as_owner, "Taskuary's note to the agent, never the owner's line")
        self.assertIn("The owner pressed I'm done", words); self.assertIn("tick the \"I'm not a robot\" box", words)
        self.assertNotIn('did not see the page move', words)            # ...what the page shows now is said, never a refusal (the walk, 2026-12-02)
        self.assertEqual(self.said(), [], 'no bubble, and no line by Taskuary either')
        # ...and NO LINE UNDER ITS CARD (the owner, 2026-11-27: "if you write something it's not the card, not below it"): the card says it
        self.assertEqual(self.lines(), [])
        self.assertEqual(self.open(), []); self.assertTrue(bg.hand(self.s, self.tid, rid)['closed'], 'closed once, on its card row')
        again = ws.answer(self.s, self.tid, rid, '', press=True)                  # a second press, or the watch got there first
        self.assertEqual((again['delivered'], again['state']), (False, 'resolved')); self.assertEqual(len(self.told), 1)

    def test_the_steps_card_says_the_step_in_its_own_words_framed_once(self):
        """The recorded re-walk, 2026-12-02: "Your step on the page, open beside this card: Your turn in the browser on 127.0.0.1: Sign in..."
        - the card's frame and the request's frame both. The card frames it once; its step is the agent's own words."""
        from taskuary import cardqueue, pagestep
        rid = self.turn(); pagestep.sync(self.s, self.tid)
        self.assertTrue(ws.status(self.s, self.tid)['requests'][-1]['text'].startswith(ws.NAMED_STEP))
        sp = pagestep.card_of(self.s, self.tid, rid)
        self.assertEqual(cardqueue.step_says(sp), 'tick the "I\'m not a robot" box')
        self.assertEqual(ws.step_of('Your turn in the browser on 127.0.0.1:8080: Sign in to the portal'), 'Sign in to the portal')

    def test_his_im_done_on_the_steps_card_reads_done_there_with_no_line_under_it_and_the_agent_hears_it_once(self):
        """The owner, 2026-11-27: "why do we have these words?? ... if you write something it's not the card, not below it". The agent handed
        him "Review and click Save" as a card; he pressed I'm done; the card read Done - and under it the chat drew "You pressed I'm done on
        <site>", and the agent heard the press twice: as that line's event and as Taskuary's note."""
        from taskuary import card, pagestep
        rid = self.turn(); pagestep.sync(self.s, self.tid)
        step = pagestep.card_of(self.s, self.tid, rid)['ReviewId']
        got = card.press(self.s, step, 'approve')
        self.assertTrue(got['ok'], got)
        [(words, _)] = self.heard()
        self.assertTrue(stays(lambda: len(self.told) == 1), 'told once')
        self.assertEqual(words.count("pressed I'm done"), 1, words)
        self.assertEqual(self.s.get_review(step)['Status'], 'approved', 'the card shows his press')
        self.assertEqual((self.lines(), self.said()), ([], []), 'and nothing is drawn under it')
        # ...the press is still on the record, said by its card
        [row] = self.s._rows("SELECT Detail FROM audit WHERE EntityId=? AND Action='browser_act_pressed'", (self.tid,))
        self.assertEqual(json.loads(row['Detail'])['review'], step)

    def test_his_done_puts_the_browser_back_on_the_steps_own_tab_before_the_agent_looks(self):
        """The owner, 2026-11-15: sites are tabs of one browser, and while a step was his he could show another tab - the agent, told to
        look at the page, worked whichever tab he left showing. The tab the step was handed over on is kept with it, and his I'm done
        switches the browser back to it before the agent is told."""
        order = []
        with mock.patch.object(browserview, 'active_tab', return_value='5E59148433CDB7E3310EE4A0CD72F41B'): rid = self.turn()
        self.sess.send_prompt = lambda text, as_owner=True, **k: order.append(('told', text[:20]))
        with mock.patch.object(browserview, 'switch_tab', side_effect=lambda sid, tab: order.append(('tab', sid, tab)) or True):
            ws.answer(self.s, self.tid, rid, '', press=True)
            until(lambda: len(order) >= 2, 5)
        self.assertEqual(order[0], ('tab', 'run1', '5E59148433CDB7E3310EE4A0CD72F41B'))
        self.assertEqual(order[1][0], 'told')
        self.assertTrue(browserview.TAB_REF.fullmatch('5E59148433CDB7E3310EE4A0CD72F41B'))
        self.assertIsNone(browserview.TAB_REF.fullmatch('t1 & del x'))

    def test_from_his_done_until_the_agent_is_told_the_task_is_at_work(self):
        """Recorded on the real CLI (the browser audit, 2026-11-15): he passed the check and pressed I'm done; the step closed, and until the
        told agent's turn had begun the task read as nothing at work, the page still drawn beside a chat that said nothing was happening.
        The telling is an input on its way to the agent: at work from the press until it has handed on."""
        import threading
        go, begun = threading.Event(), threading.Event()
        def told(text, as_owner=True, **k): begun.set(); go.wait(5); self.told.append((text, as_owner))
        self.sess.send_prompt = told
        rid = self.turn()
        self.assertFalse(general.starting(self.s, self.tid))
        self.assertTrue(ws.answer(self.s, self.tid, rid, '', press=True)['delivered'])
        self.assertTrue(general.starting(self.s, self.tid), 'at work from the press, before the agent has been told')
        self.assertTrue(begun.wait(5)); go.set(); self.heard()
        self.assertTrue(until(lambda: not general.starting(self.s, self.tid), 5), 'and no longer once it has handed on')

    def test_a_page_that_moved_on_without_his_press_leaves_his_step_standing_and_his_press_tells_what_it_shows(self):
        # walk 7, 2026-11-23: the page turned into a browser error and the chat read "You did the step on" it - he had pressed nothing. The walk,
        # 2026-12-02: a sign-in page that moved on to its code page closed his step. Only his I'm done ends it (locked rule 5)
        rid = self.turn()
        here, nxt = {'href': PAY, 'title': 'Pay', 'marks': ['i:card']}, {'href': PAY + '/code', 'title': 'Enter your code', 'marks': ['i:code']}
        class Conn:
            seen = 0
            def js(self, src): Conn.seen += 1; return here if Conn.seen < 2 else nxt
            def close(self): pass
        self.assertFalse(bg.watch(self.s, self.tid, 'run1', rid, conn=Conn(), every=0, until=.3), 'the page moving closes nothing')
        self.assertIn(rid, self.open()); self.assertEqual(self.told, [])
        with mock.patch('taskuary.signin.connect', return_value=Conn()):
            self.assertTrue(ws.answer(self.s, self.tid, rid, '', press=True)['delivered'])
        [(words, _)] = self.heard()
        self.assertIn("The owner pressed I'm done", words); self.assertIn('"Enter your code"', words)
        self.assertNotIn(rid, self.open())

    def test_a_page_the_agent_moved_on_is_never_said_as_his(self):
        # the owner's rule, tell the truth (2026-11-19): the agent opened another page while a human check waited on him, and the chat read
        # "You did the step on nowsecure.nl - the agent goes on" - he had done nothing
        rid = self.turn()
        browserview._BEGAN['run1'] = time.time() + 1                  # the agent's own command, after the hand-over
        self.addCleanup(browserview._BEGAN.pop, 'run1', None)
        self.assertTrue(bg.agent_moved(self.s, self.tid, 'run1', rid))
        self.assertTrue(bg.left_by_agent(self.s, self.tid, rid))
        self.assertEqual(self.lines(), [], 'no press of his')
        self.assertEqual(self.said(), [])
        self.assertNotIn(rid, self.open())
        notes = [c['Body'] for c in self.s.list_comments(self.tid, internal=True)]
        self.assertTrue(any(n.startswith(bg.NOT_NEEDED_ANY_MORE) for n in notes)) and self.assertFalse(any('You did the step' in n for n in notes))
        # ...its own move is no new input (walk 7, 2026-11-23: an agent at rest was woken four times after its turn, one more paragraph each):
        # at rest it begins no turn; at work it goes into that turn
        self.assertEqual(self.told, [], 'an agent at rest is never woken by what its own work did')
        steered = []; self.sess.steer = lambda said=None: steered.append(said) or True
        rid = self.turn(); self.assertTrue(bg.left_by_agent(self.s, self.tid, rid))
        self.assertEqual(self.told, []); self.assertIn('they did nothing there', steered[0])

    def test_a_step_that_was_not_done_draws_no_press(self):
        rid = self.turn()
        self.assertTrue(bg.not_pressed(self.s, self.tid, rid, 'the browser was closed before it was done'))
        self.assertIn('NOT done', self.heard()[0][0]); self.assertEqual(self.lines(), [])

    def test_a_terminal_agent_is_told_the_same_way(self):
        # ...by the one road into the agent (general.to_agent): a terminal's is the waiting room, Taskuary's note typed in at its stop -
        # never keys over a turn at work
        pane = SimpleNamespace(sid='run1', alive=True, task_id=self.tid, cli='claude')
        with mock.patch.dict('taskuary.terminal.SESSIONS', {'run1': pane}, clear=True), mock.patch('taskuary.waitroom.deliver', return_value={}):
            rid = self.turn()
            self.assertTrue(ws.answer(self.s, self.tid, rid, '', press=True)['delivered'])
        [n] = self.s.waiting_notes(self.tid)
        self.assertIn("The owner pressed I'm done", n['Note']); self.assertEqual(n['CreatedBy'], 'router', "Taskuary's, never the owner's line")

    def test_a_resting_agent_is_started_on_it(self):
        rid, woke = self.turn(), []
        with mock.patch.dict('taskuary.terminal.SESSIONS', {}, clear=True), mock.patch.object(general, 'to_agent', lambda s, t, w, *a, **kw: woke.append(w) or 'woke'):
            self.assertTrue(ws.answer(self.s, self.tid, rid, '', press=True)['delivered'])
        self.assertIn('the page was at', woke[0]); self.assertEqual(self.open(), [])

    def test_his_im_done_on_a_sign_in_card_whose_run_died_under_its_held_call_wakes_the_agent_once(self):
        """The recorded walk of 0.4.6.43 (Claude CLI): the agent handed him a sign-in step, its call held at the card; the CLI's turn died under
        it and its session ended. His later I'm done on the card answered "Failed, no live worker" - a press into nothing. A card no call waits
        on (locked rule 3): his press does its act and wakes the agent once with what came of it."""
        from taskuary import card, pagestep, signin
        signin.needs(self.s, self.tid, 'run1', SITE, watch=None)
        rid = next(r for r in self.open() if r.startswith(signin.PREFIX)); pagestep.sync(self.s, self.tid)
        step, woke = pagestep.card_of(self.s, self.tid, rid)['ReviewId'], []
        with mock.patch.dict('taskuary.terminal.SESSIONS', {}, clear=True), \
                mock.patch.object(general, 'to_agent', lambda s, t, w, *a, **kw: woke.append((w, kw.get('frm', 'taskuary'))) or 'woke'):
            got = card.press(self.s, step, 'approve')
        self.assertTrue(got['ok'], got)
        self.assertEqual(self.s.get_review(step)['Status'], 'approved', 'the card reads done, never "Failed, no live worker"')
        [(words, frm)] = woke
        self.assertEqual(frm, 'taskuary'); self.assertIn("pressed I'm done", words)
        self.assertEqual(self.open(), [], 'the step is closed')
        self.assertFalse(any('no live worker' in (c['Body'] or '') or 'open it to continue' in (c['Body'] or '')
                             for c in self.s.list_comments(self.tid, internal=True)), 'and no dead end is said')

    def test_a_step_whose_page_closed_says_so_and_its_press_brings_it_back(self):
        # the owner, 2026-11-10 ("i cant see the screen"): a step handed over on portal.vendor.example, then the session gone (a restart, a
        # stop) and its browser with it. The card still read "on the page" with Done over no page, and Done told the agent he had finished.
        # It says the page closed, and its one press has the agent open it again and hand the step back
        from taskuary import taskstate
        rid, woke = self.turn(), []
        with mock.patch.dict('taskuary.terminal.SESSIONS', {}, clear=True), mock.patch.object(browserview, 'state', return_value={'open': False}),                 mock.patch.object(general, 'to_agent', lambda s, t, w, *a, **kw: woke.append(w) or 'woke'):
            ask = bg.shown_ask({**taskstate.open_question(self.s, self.tid), 'resting': True})
            self.assertIn('has closed', ask['text']); self.assertNotIn('on the page. I', ask['text'])
            self.assertEqual(ask['choices'], ['Try again']); self.assertEqual(ask['request_id'], rid)
            self.assertTrue(ws.answer(self.s, self.tid, rid, '', press=True)['delivered'])
        self.assertIn('the page was at', woke[0]); self.assertNotIn('they say they finished', woke[0])
        self.assertEqual(self.open(), []); self.assertEqual(self.lines(), [], 'nothing was pressed on the page')
        self.assertEqual(bg.shown_ask({'request_id': rid, 'sid': 'run1', 'text': 'x'})['text'], 'x')   # live, its page up: as it was

    def test_another_run_on_the_task_is_never_handed_the_press(self):
        rid = self.turn()
        other = SimpleNamespace(sid='run2', alive=True, task_id=self.tid, send_prompt=lambda *a, **k: self.told.append(a))
        with mock.patch.dict('taskuary.terminal.SESSIONS', {'run2': other}, clear=True):
            self.assertEqual(ws.answer(self.s, self.tid, rid, '', press=True)['state'], 'stale')
        self.assertEqual(self.told, []); self.assertEqual(self.lines(), [])

    def test_words_are_still_needed_where_nothing_was_pressed(self):
        rid = self.turn()
        with self.assertRaises(ValueError): ws.answer(self.s, self.tid, rid, '')
        from taskuary import server
        body = server.WorkerAnswerBody(request_id=rid, press=True)
        self.assertEqual((body.text, body.press), ('', True)); self.assertFalse(server.WorkerAnswerBody(request_id=rid, text='ok').press)

    def test_a_row_filed_before_this_reads_in_plain_words_too(self):
        self.assertEqual(general.PRESSES['browser_act_pressed']({'site': SITE}), f'did the step on {SITE}')
        self.assertEqual(general.PRESSES['browser_act_pressed']({}), 'did the step on the page')
        self.assertIn('browser_act_not_pressed', general.QUIET)

    def held_hand_over(self, what):
        "The agent's hand_over call, held at its card on a thread of its own (agenttools.held) - (the thread, what it answered once let go)."
        import threading
        from taskuary import agenttools
        got, self.sess.waiting = {}, lambda: False           # ...its session at work in its turn, inside the call
        t = threading.Thread(target=lambda: got.update(json.loads(agenttools.call(self.s, self.tid, 'hand_over', {'what': what}, {}))), daemon=True)
        t.start()
        until(self.open, 5)
        return t, got

    def test_a_step_only_he_can_do_is_one_card_and_the_call_waits_there_until_his_im_done(self):
        """Walk 7, 2026-11-23, and the owner: "Anything for sign in etc should be handed to users with a card ... I need the agent to do its
        job." The owner, 2026-12-01: "for action cards or approval cards it can hold up writing until that's clear then move on". One call:
        a card for him, the call waits at it (nothing of the agent's comes after it, no second step is handed under it), and his I'm done is
        that call's answer - nobody is woken."""
        from taskuary import signin
        t, got = self.held_hand_over('tick the "I\'m not a robot" box')
        rid = self.open()
        self.assertEqual(len(rid), 1)
        self.assertTrue(until(lambda: __import__('taskuary.presswait', fromlist=['x']).holding(at=(self.s, self.tid)), 5), 'held at its card')
        self.assertTrue(t.is_alive() and not got, 'the call waits at its card'); self.assertEqual(self.told, [], 'nobody is woken')
        ws.answer(self.s, self.tid, rid[0], '', press=True)
        t.join(10)
        self.assertFalse(t.is_alive()); self.assertTrue(got.get('done') and 'not_done' not in got, got)
        self.assertIn("I'm done", got['done']); self.assertEqual(self.told, [], 'his I am done is the call answer, never a wake')
        # ...a sign-in Taskuary can do itself is done with no card; one it cannot is his card
        with mock.patch.object(signin, 'saved', return_value={'Secret': 'x', 'Origin': signin.origin_of(PAY)}), mock.patch.object(signin, '_auto'), \
                mock.patch.object(signin, 'shows_signin', return_value=True):
            got = browserview.hand_over(self.s, self.tid, 'sign in', 'vendor.example', 'run1', watch=None)
        self.assertTrue(got['ok'] and got.get('auto')); self.assertEqual(self.open(), [], 'the saved sign-in goes in: nothing asked of him')
        with mock.patch.object(signin, 'saved', return_value=None), mock.patch.object(signin, 'shows_signin', return_value=True):
            got = browserview.hand_over(self.s, self.tid, 'sign in', 'vendor.example', 'run1', watch=None)
        self.assertTrue(got['ok'] and not got.get('auto')); self.assertEqual([ws.ask_of(r)['ask'] for r in self.open()], ['signin'])

    def test_a_step_handed_over_mid_turn_is_his_move_on_every_surface_while_the_turn_ends(self):
        """Walk 36: the agent handed him the vendor portal's sign-in and its turn went on ending - the header read "agent working", the rail "An
        agent is working on this", while the page said "Your turn ... Sign in". Who moves next is him: one state, every surface."""
        from taskuary import agenttools, funnel, pagestep, taskstate
        busy = {'sid': 'run1', 'taskId': self.tid, 'alive': True, 'waiting': False, 'busy': True, 'mode': 'assistant', 'state': None, 'request': None}
        self.assertEqual(taskstate.state(self.s, self.s.get_task(self.tid), busy), 'working')
        t, got = self.held_hand_over('sign in to the vendor portal')
        pagestep.sync(self.s, self.tid)
        self.assertEqual(taskstate.state(self.s, self.s.get_task(self.tid), busy), 'blocked')
        rows = funnel.from_agents(self.s, live_state=[busy])
        self.assertEqual([(r['lane'], r['request_id']) for r in rows], [('blocked', pagestep.front(self.s, self.tid)['request_id'])])
        ws.answer(self.s, self.tid, self.open()[0], '', press=True); pagestep.sync(self.s, self.tid); t.join(10)
        self.assertIsNone(pagestep.front(self.s, self.tid))
        self.assertEqual(taskstate.state(self.s, self.s.get_task(self.tid), busy), 'working', 'his I am done hands the move back')

    def test_a_chat_turn_that_handed_over_its_sign_in_is_not_at_work_on_the_header_or_in_the_chat(self):
        """Walk 37: the rail said "Agent is waiting on you", the header "agent working" and the chat "working 23s" with the step drawn as the
        typing line - a chat's own session (GeneralSession) read its turn as at work, since only a CLI session's requests counted."""
        import threading
        from taskuary import agenttools, pagestep, presswait
        chat = general.GeneralSession.__new__(general.GeneralSession)
        chat.store, chat.task_id, chat.sid, chat.alive, chat.busy, chat.spoke = self.s, self.tid, 'run1', True, True, True
        from taskuary import turnend
        turnend.begin(self.s, self.tid, 't:1', {'started': 1.0, 'text': ''})          # its turn at work, as every surface reads it: its row
        with mock.patch.dict('taskuary.terminal.SESSIONS', {'run1': chat}, clear=True), mock.patch.object(chat, 'waiting', lambda: False, create=True):
            self.assertTrue(general.working(self.s, self.tid))
            # ...the hand-over's call holds at its card (agenttools.held) until his I'm done - as the agent's own CLI makes it, on a thread
            got = {}
            th = threading.Thread(target=lambda: got.update(out=agenttools.call(self.s, self.tid, 'hand_over', {'what': 'sign in to the vendor portal'}, {})), daemon=True)
            th.start()
            until(lambda: pagestep.card_id(self.s, self.tid, (self.open() or [None])[0]) and presswait.holding(at=(self.s, self.tid)), 5)
            self.assertTrue(th.is_alive(), 'the call waits at his step')
            self.assertFalse(general.working(self.s, self.tid), 'the header: his move')
            self.assertFalse(general.at_work(self.s, self.tid), 'the chat: no turn at work drawn over his step')
            ws.answer(self.s, self.tid, self.open()[0], '', press=True); pagestep.sync(self.s, self.tid)
            th.join(10)
            self.assertFalse(th.is_alive(), 'his I am done is the call\'s answer'); self.assertIn('"done"', got['out'])
            self.assertTrue(general.working(self.s, self.tid), 'his I am done hands the move back')

    def test_a_payment_on_a_page_that_reads_as_a_sign_in_is_told_as_the_step_he_pressed_im_done_on(self):
        """The hold probe, 2026-12-01 (Claude, payment hand-over): the checkout asked for the card's code, so the hand-over took the sign-in
        road, and his I'm done on the card reached the agent as "The owner pressed Signed in on the vendor.example page". One hand-over road
        for his press: what he pressed, and the step he was handed, in the agent's own words."""
        from taskuary import pagestep, signin
        with mock.patch.object(signin, 'on_signin_page', return_value=True), mock.patch.object(signin, 'watch'), \
                mock.patch.object(signin, 'keep_typed', return_value=None):
            got = browserview.hand_over(self.s, self.tid, 'Pay $120.00 for invoice INV-2207', '', 'run1', watch=None)
            [rid] = self.open()
            self.assertTrue(got['ok'] and rid.startswith(signin.PREFIX), (got, rid))        # ...the sign-in road, as the page read
            pagestep.perform(self.s, self.tid, {'request': rid})
        [(words, as_owner)] = self.heard()
        self.assertIn("The owner pressed I'm done", words); self.assertIn('Pay $120.00 for invoice INV-2207', words)
        self.assertNotIn('Signed in', words)

    def test_his_line_while_a_call_is_held_at_its_card_is_that_calls_answer_never_a_steer_or_a_turn(self):
        """The hold probe, 2026-12-01: a line steered into a session whose call was held cut that call on Claude ("The tool call was interrupted"),
        and on Codex a prompt into a turn at work is a cancel and a new turn. His line while a call of its agent waits at a card moves the chat
        past the card, and what came of it - his words with it - is that call's answer: no steer, no turn of its own, on any road."""
        import threading
        from taskuary import agenttools
        rid = self.s.add_review({'TaskId': self.tid, 'Kind': 'action', 'Status': 'pending', 'Reason': 'the agent proposes to post on LinkedIn',
                                 'DraftText': json.dumps({'action': 'run_tool', 'type': 'linkedin_post', 'text': 'The portal is live.'})})
        got, started = {}, []
        th = threading.Thread(target=lambda: got.update(said=agenttools.wait_for(self.s, self.tid, [rid])), daemon=True); th.start()
        until(lambda: __import__('taskuary.presswait', fromlist=['x']).holding(rid), 5)
        with mock.patch.object(general, '_start_behind', lambda *a, **k: started.append(a)), mock.patch.object(general, '_start_line', lambda *a, **k: started.append(a)):
            out = general.take_line(self.s, self.tid, 'Hold the post - name the finance team first.', wait=False)
        th.join(10)
        self.assertFalse(th.is_alive(), 'the held call is let go')
        self.assertEqual(started, [], 'no turn and no steer of its own'); self.assertTrue(out.get('answered'), out)
        self.assertIn('Hold the post - name the finance team first.', got['said'])

    def test_a_mail_while_a_call_is_held_at_its_card_is_kept_and_stays_its_own_event_never_that_calls_answer(self):
        """Walk 42: a colleague's mail came in while the agent's call was held at its card - passed into the held turn, it was drawn under the
        card that waited, and Claude CLI was woken by it. Nothing wakes the agent while a card waits (locked rules 3, 10): the mail is kept by
        the box, and once the card is settled the held call's answer carries it, and it enters the chat under the card."""
        import threading
        from taskuary import agenttools, conversation, ingest, presswait, verdicts
        rid = self.s.add_review({'TaskId': self.tid, 'Kind': 'action', 'Status': 'pending', 'Reason': 'the agent proposes to post on LinkedIn',
                                 'DraftText': json.dumps({'action': 'run_tool', 'type': 'linkedin_post', 'text': 'The portal is live.'})})
        got = {}
        th = threading.Thread(target=lambda: got.update(said=agenttools.wait_for(self.s, self.tid, [rid])), daemon=True); th.start()
        until(lambda: presswait.holding(rid), 5)
        mid = self.s.add_message({'TaskId': self.tid, 'ExternalId': 'e-1', 'ConversationId': 'th-erin', 'Channel': 'email', 'Subject': 'Course fee',
                                  'FromName': 'Erin Blake', 'FromEmail': 'erin@northwind.example', 'BodyText': 'Use the team card for it, please.', 'Status': 'routed'})
        from taskuary import senders
        senders.vouch(self.s, [self.s.get_message(mid)])                 # ...a colleague he knows, never held behind Trust
        with mock.patch.object(ingest, 'live_agent', return_value='general'), mock.patch.object(ingest, 'start_lifted', return_value=None), \
                mock.patch.object(general, 'to_agent', return_value='told') as passed_in:
            ingest.thread_moved(self.s, self.tid, {'channel': 'email'}, mid, {'intent': 'task'}, 'triage')
        self.assertEqual(passed_in.call_count, 0, 'passed into the held turn - under the card that waits')
        self.assertFalse(conversation.heard(self.s, self.tid, 'mail', [mid]), 'kept by the box while the card waits')
        verdicts.decide(self.s, self.s.get_review(rid), 'reject', None, None, 'owner')
        th.join(10)
        self.assertFalse(th.is_alive(), 'the held call is let go')
        # ...and it is no part of that call's answer (the owner's ruling, 2026-12-09): the card's own events alone - the mail stays untold, the event it is
        from taskuary import events
        self.assertNotIn('Use the team card for it, please.', got['said']); self.assertIn(f'Card rv{rid}', got['said'])
        self.assertIn(mid, [e.get('mid') for e in events.pending(self.s, self.tid) if e['kind'] == 'message'], 'still to be told, as new mail is')

    def test_his_signed_in_on_a_step_whose_call_is_held_is_that_calls_answer_and_never_steered_beside_it(self):
        """The hold probe, 2026-12-01 (Claude, payment hand-over): his press on the step's card steered "The owner pressed Signed in ..." into
        the busy session while its hand_over call was held at that card - Claude dropped the held call to take the line ("The tool call was
        interrupted before a result was received"), and elsewhere the agent was told twice. With a call held, his press is that call's answer
        only: noted for it, never steered or prompted beside it."""
        import threading
        from taskuary import events, presswait, signin
        steered = []
        chat = general.GeneralSession.__new__(general.GeneralSession)
        chat.store, chat.task_id, chat.sid, chat.alive, chat.busy = self.s, self.tid, 'run1', True, True
        rid, done = self.s.add_review({'TaskId': self.tid, 'Kind': 'action', 'Status': 'pending', 'DraftText': '{}'}), threading.Event()
        th = threading.Thread(target=lambda: presswait.hold([rid], done.is_set, at=(self.s, self.tid)), daemon=True); th.start()
        try:
            until(lambda: presswait.holding(rid), 5)
            with mock.patch.dict('taskuary.terminal.SESSIONS', {'run1': chat}, clear=True), \
                    mock.patch.object(chat, 'steer', lambda said=None: steered.append(said) or True, create=True), \
                    mock.patch.object(chat, 'send_prompt', lambda *a, **k: steered.append(a), create=True):
                self.assertTrue(signin._continue(self.s, self.tid, 'signin:vendor.example', 'vendor.example', 'owner'))
        finally: done.set(); presswait.moved(); th.join(5)
        self.assertEqual(steered, [], 'nothing steered into the turn whose call is held')
        self.assertTrue(any(e['kind'] == 'note' and signin.DONE in str(e) for e in events.pending(self.s, self.tid)), 'said with the call\'s answer')

    def test_a_saved_sign_in_typed_mid_turn_never_takes_back_the_turn_s_own_answer(self):
        """Walk 10 (2026-11-23): the agent called hand_over mid-turn, a saved sign-in was typed, and the road written for a turn that ENDED on
        a sign-in marker took back "the next answer" as a step - the turn's closing words (what it did, why it stopped) never reached the chat.
        Mid-turn the answer is the turn's own; a marker's turn ended on the hand-over, and only that answer is a step."""
        import threading
        from taskuary import conversation, signin, vault
        self.addCleanup(signin._TRIED.clear)
        for ended, back in ((False, False), (True, True)):
            signin._TRIED.clear()
            with mock.patch.object(signin, 'saved', return_value={'User': 'u', 'Secret': 's', 'Origin': signin.origin_of(PAY)}), mock.patch.object(vault, 'unseal', return_value='pw'), \
                    mock.patch.object(signin, 'shows_signin', return_value=True), mock.patch.object(signin, 'asks_code', return_value=False), \
                    mock.patch.object(signin, 'type_in', return_value={}), mock.patch.object(signin, '_continue'), \
                    mock.patch.object(signin, '_chat', return_value=True), mock.patch.object(signin, 'typing'), mock.patch.object(signin, '_used'), \
                    mock.patch.object(signin, '_audit'), mock.patch.object(conversation, 'take_back') as took:
                got = browserview.hand_over(self.s, self.tid, 'sign in', 'vendor.example', 'run1', watch=None, ended=ended)
                for th in [t for t in threading.enumerate() if t.name == f'signin-{self.tid}']: th.join(5)
            self.assertTrue(got.get('auto'), got)
            self.assertEqual(took.called, back, f'ended={ended}')

    def test_a_step_named_with_its_site_on_a_page_that_asks_no_sign_in_is_his_turn_and_says_so(self):
        """Walk 10 (2026-11-23): "Enter your date of birth" on a sign-up page, handed over with its site, took the saved sign-in's road and
        answered "Taskuary is signing in ... with what it keeps" - while the step went to him as a card ten seconds later."""
        from taskuary import signin
        typed = []
        with mock.patch.object(signin, 'saved', return_value={'Secret': 'x'}), mock.patch.object(signin, '_auto', side_effect=lambda *a: typed.append(a)), \
                mock.patch.object(signin, 'shows_signin', return_value=False), mock.patch.object(signin, 'on_signin_page', return_value=False):
            got = browserview.hand_over(self.s, self.tid, 'Enter your date of birth, then press Next', 'signup.vendor.example', 'run1', watch=None)
        self.assertTrue(got['ok'] and not got.get('auto'), got)
        self.assertIn('Handed to the owner', got['says']); self.assertNotIn('signing in', got['says'])
        self.assertEqual([ws.ask_of(r)['ask'] for r in self.open()], ['turn']); self.assertEqual(typed, [], 'no saved sign-in typed into it')

    def test_a_post_page_or_an_unreadable_one_handed_over_with_its_site_is_his_turn_and_nothing_is_typed_or_sent(self):
        """Walk 11 (2026-11-23): the agent handed over the last step on a news site's submit page - title, address and text boxes, a user-name
        box elsewhere, no password - and the app answered "Taskuary is signing in", typed the saved user name into the TITLE and sent the post.
        A page is a sign-in only where it shows a password or a code box; one that cannot be read is never one. Both are his card."""
        from taskuary import signin
        class Page:
            def __init__(self, f): self.f = f
            def fields(self, want=''): return self.f
            def close(self): pass
        class Gone:
            def fields(self, want=''): raise signin.SignInError('the page did not let Taskuary look at it')
            def close(self): pass
        post = {'top': True, 'href': 'https://news.example/submit', 'user': True, 'password': False, 'loose': 3}
        for page in (Page(post), Gone()):
            for r in self.open(): ws.answer(self.s, self.tid, r, '', press=True)
            typed = []
            with mock.patch.object(signin, 'saved', return_value={'User': 'u', 'Secret': 's'}), mock.patch.object(signin, 'connect', return_value=page), \
                    mock.patch.object(signin, '_auto', side_effect=lambda *a: typed.append(a)), mock.patch.object(signin, 'type_in', side_effect=lambda *a, **k: typed.append(a)), \
                    mock.patch.object(bg, 'page_error', return_value=''):
                got = browserview.hand_over(self.s, self.tid, 'Press submit to post the story', 'news.example', 'run1', watch=None)
            self.assertTrue(got['ok'] and not got.get('auto'), got); self.assertNotIn('signing in', got['says'].lower())
            self.assertEqual([ws.ask_of(r)['ask'] for r in self.open()], ['turn']); self.assertEqual(typed, [], 'no saved sign-in typed or sent')

    def test_a_hand_over_is_the_page_of_the_tab_it_names_and_an_error_page_is_never_his(self):
        """Walk 9 (CLI 8, 4): three sites in three tabs - "Sign in to Reddit" was handed over as "Your turn in the browser on linkedin.com", the
        tab in front; and LinkedIn's own error page was handed to him as a "security check". The tab of the site named comes to the front first,
        by each tab's own address; an error page goes back to the agent as the error it is, with nothing raised for him."""
        tabs = [{'id': 'AAA1', 'type': 'page', 'url': 'https://www.linkedin.example/feed'}, {'id': 'BBB2', 'type': 'page', 'url': 'https://www.reddit.example/login'}]
        switched = []
        with mock.patch.object(browserview, 'pages', return_value=tabs), mock.patch.object(browserview, 'active_tab', return_value='AAA1'), \
                mock.patch.object(browserview, 'switch_tab', side_effect=lambda sid, t: switched.append(t) or True), \
                mock.patch.object(bg, 'page_error', return_value=''), mock.patch('taskuary.signin.shows_signin', return_value=True), \
                mock.patch('taskuary.signin.needs') as needs:
            browserview.hand_over(self.s, self.tid, 'Sign in to Reddit so I can post the tip', 'reddit.example', 'run1', watch=None)
        self.assertEqual(switched, ['BBB2']); self.assertTrue(needs.called)
        bad = 'TASKUARY: https://www.linkedin.example/checkpoint answered with an error (HTTP 404). Decide the next step: ...'
        with mock.patch.object(browserview, 'pages', return_value=tabs), mock.patch.object(browserview, 'active_tab', return_value='AAA1'), \
                mock.patch.object(bg, 'page_error', return_value=bad):
            got = browserview.hand_over(self.s, self.tid, 'complete the security check', 'linkedin.example', 'run1', watch=None)
        self.assertFalse(got['ok']); self.assertIn('HTTP 404', got['why']); self.assertEqual(self.open(), [], 'nothing was handed to him')

    def test_a_page_that_turned_a_sign_in_away_is_his_step_to_get_past(self):
        """A recorded walk (2026-12-03): the site answered a sign-in with 401, and every hand_over after it was refused - "answered with a
        refusal" - so the one step that gets past a refusal, his, was never his: five minutes and 25 steps. A 401/403 page is handed over; a
        404 or a server error still goes back to the agent."""
        from taskuary import signin
        class Page:
            def __init__(self, n): self.n = n
            def js(self, expr): return {'status': self.n, 'url': 'http://localhost:18742/login', 'title': 'Sign in'}
            def close(self): pass
        with mock.patch.object(signin, 'connect', return_value=Page(404)):
            got = browserview.hand_over(self.s, self.tid, 'Sign in, enter the code and pass the device check', '', 'run1', watch=None)
        self.assertFalse(got['ok']); self.assertIn('HTTP 404', got['why']); self.assertEqual(self.open(), [])
        with mock.patch.object(signin, 'connect', return_value=Page(401)), mock.patch.object(signin, 'shows_signin', return_value=False):
            got = browserview.hand_over(self.s, self.tid, 'Sign in, enter the code and pass the device check', '', 'run1', watch=None)
        self.assertTrue(got['ok'], got); self.assertEqual([ws.ask_of(r)['ask'] for r in self.open()], ['turn'])

    def test_a_step_on_a_connected_services_site_for_what_its_card_does_is_never_handed_to_him_and_reading_still_is(self):
        """The owner, 2026-11-26: "we have linkedin connected, no need for browser what is wrong here?" - his post's agent opened linkedin.com
        and handed him "Sign in to LinkedIn so I can attach the video to the draft". What the step is for is the guard model's to read: one
        for what the connected card does goes back to the agent as that fact, nothing raised; a sign-in to read his own posts is still his
        step; and with no AI to read it the step stands - the site is never shut, only its act is the card's."""
        from taskuary import outbound, signin
        asked = []
        def brain(system, user, **kw): asked.append((system, user)); return json.dumps({'writes': 'attach the video' in user})
        on = [mock.patch.object(browserview, 'state', return_value={'open': True, 'url': 'https://www.linkedin.com/uas/login'}), mock.patch.object(bg, 'page_error', return_value=''),
              mock.patch.object(outbound, 'connect_fix', return_value=None), mock.patch.object(signin, 'shows_signin', return_value=True),
              mock.patch.object(signin, 'saved', return_value=None)]
        for m in on: m.start(); self.addCleanup(m.stop)
        self.assertEqual(bg.check(self.s, self.tid, 'run1', 'agent-browser open https://www.linkedin.com/feed/'), {}, 'its site opens and reads like any other')
        with mock.patch('taskuary.llm.build_llm', return_value=brain):
            got = browserview.hand_over(self.s, self.tid, 'Sign in to LinkedIn so I can attach the video to the draft', 'linkedin.com', 'run1', watch=None)
            self.assertFalse(got['ok'], got); self.assertEqual(self.open(), [], 'nothing was handed to him')
            for want in ('LinkedIn is connected', 'its card', 'with its picture or video', 'still open and read'): self.assertIn(want, got['why'])
            self.assertIn('LinkedIn', asked[0][0]); self.assertIn('attach the video', asked[0][1])
            got = browserview.hand_over(self.s, self.tid, 'Sign in to LinkedIn so I can read your recent posts', 'linkedin.com', 'run1', watch=None)
            self.assertTrue(got['ok'], got); self.assertEqual(len(self.open()), 1)
        with mock.patch('taskuary.llm.build_llm', return_value=None):
            self.assertEqual(bg.card_act(self.s, 'https://www.linkedin.com/uas/login', 'Sign in to LinkedIn so I can attach the video to the draft'), '')

    def test_a_bare_sign_in_on_a_connected_services_site_is_read_with_what_he_asked(self):
        """Walk 25, 2026-11-26: "Post this video on LinkedIn", LinkedIn connected - the agent opened linkedin.com and handed him "Sign in to
        LinkedIn". The step says nothing of what it is for, so the guard read nothing in it and it stood. What he asked of this task's agent
        goes to the same reader: asked to post, the sign-in is for the post and the card's road is the answer; asked to read, it is his step."""
        from taskuary import outbound, signin
        seen = []
        def brain(system, user, **kw): seen.append(user); return json.dumps({'writes': 'Post this video' in user})
        on = [mock.patch.object(browserview, 'state', return_value={'open': True, 'url': 'https://www.linkedin.com/uas/login'}), mock.patch.object(bg, 'page_error', return_value=''),
              mock.patch.object(outbound, 'connect_fix', return_value=None), mock.patch.object(signin, 'shows_signin', return_value=True),
              mock.patch.object(signin, 'saved', return_value=None), mock.patch('taskuary.llm.build_llm', return_value=brain)]
        for m in on: m.start(); self.addCleanup(m.stop)
        self.s.add_comment(self.tid, 'owner', general.USER_TYPE, 'Read my last three LinkedIn posts and say which did best')
        self.assertEqual(bg.card_act(self.s, 'https://www.linkedin.com/uas/login', 'Sign in to LinkedIn', said=bg.asked(self.s, self.tid)), '',
                         'asked to read, the sign-in is his step')
        self.assertIn('Read my last three', seen[0])
        self.s.add_comment(self.tid, 'owner', general.USER_TYPE, 'Post this video on LinkedIn')
        got = browserview.hand_over(self.s, self.tid, 'Sign in to LinkedIn', 'linkedin.com', 'run1', watch=None)
        self.assertFalse(got['ok'], got); self.assertEqual(self.open(), [], 'nothing was handed to him')
        self.assertIn('LinkedIn is connected', got['why']); self.assertIn('its card', got['why'])
        self.assertIn('Sign in to LinkedIn', seen[-1]); self.assertIn('Post this video on LinkedIn', seen[-1])

    def test_the_press_a_gate_refused_is_never_handed_to_him_as_his_step(self):
        """Walk 25, 2026-11-26: his X post handed over, the agent's typing did not land and its Post was refused over the empty box - "the
        post's words are not on x.com". It then handed him "Click the Post button on x.com to publish your post (the text and image are
        already filled in)", and that stood as a page step. The press the gate answered with a fact is answered with the same fact at this
        door, while the fact stands; another step on that page is his as ever, and once the words are in the refusal is gone."""
        post = {'action': 'run_tool', 'type': 'x_post', 'network': 'X', 'text': 'Northwind now closes its books in four days.'}
        card = self.s.add_review({'TaskId': self.tid, 'Kind': 'action', 'Status': 'pending', 'DraftText': json.dumps(post), 'Reason': 'the agent proposes to post on X'})
        self.s.decide_review(card, 'approved', json.dumps({**post, 'result': {}}), 'owner', post='handing')        # ...he pressed Post via the browser
        pg = {'url': 'https://x.com/compose/post', 'open': True, 'name': 'X', 'fields': [],
              'elements': '- textbox "What is happening?!" [ref=e9]\n- button "Post" [ref=e11]'}
        speaks = [{'hold': True, 'what': 'Publish your post on X', 'why': 'it speaks for you', 'kind': 'speaks'}]
        asked = []
        def brain(system, user, **kw): asked.append(user); return json.dumps({'same': 'Click the Post button' in user})
        on = [mock.patch.object(browserview, 'state', return_value={'open': True, 'url': pg['url']}), mock.patch.object(bg, 'page_error', return_value=''),
              mock.patch.object(bg, 'page', side_effect=lambda sid: pg), mock.patch.object(bg, 'judge', side_effect=lambda store, todo, *a, **k: speaks[:len(todo)]),
              mock.patch('taskuary.llm.build_llm', return_value=brain)]
        for m in on: m.start(); self.addCleanup(m.stop)
        self.addCleanup(bg.REFUSED.clear)
        robot = 'tick the "I am not a robot" box'
        self.assertTrue(browserview.hand_over(self.s, self.tid, robot, '', 'run1', watch=None)['ok'], 'nothing was refused yet: any step is his')
        ws.answer(self.s, self.tid, self.open()[0], '', press=True); self.assertEqual(asked, [])
        no = bg.check(self.s, self.tid, 'run1', "agent-browser click '@e11'")['hookSpecificOutput']['permissionDecisionReason']
        self.assertIn("the page's box is empty", no)
        got = browserview.hand_over(self.s, self.tid, 'Click the Post button on x.example to publish your post (the text and image are already filled in)', '', 'run1', watch=None)
        self.assertFalse(got['ok'], got); self.assertEqual(self.open(), [], 'nothing was handed to him')
        self.assertIn("the page's box is empty", got['why']); self.assertIn('Type the post into its box first', got['why'])
        self.assertIn('Publish your post on X', asked[0]); self.assertIn('Click the Post button', asked[0])
        self.assertTrue(browserview.hand_over(self.s, self.tid, robot, '', 'run1', watch=None)['ok'], 'another step on that page is his')
        ws.answer(self.s, self.tid, self.open()[0], '', press=True)
        pg['fields'] = [{'k': 'text', 't': 'textarea', 'f': 0, 'v': post['text']}]                               # ...the words are in
        n = len(asked)
        self.assertEqual(bg.refused_press(self.s, self.tid, 'run1', 'Click the Post button on x.example'), '')
        self.assertEqual((len(asked), bg.REFUSED), (n, {}), 'the fact no longer stands: nothing is asked, nothing kept')


if __name__ == '__main__': unittest.main()


class TheHandedTabIsHis(unittest.TestCase):
    """WALK 9 (2026-11-23): the agent handed him a robot check on one tab, he approved another card of the task, and that press's result was
    bound as the ANSWER to the hand-over - it closed, the task idled out, the browser went with it, and the agent's last words still promised
    the page. A tab handed to him is his (browsergate.owner_tabs) until his I'm done: Taskuary's words go in as the next turn, the gate never
    moves or closes that tab, and a tab that closes anyway says so on his card with a way on."""
    setUp = DoneIsAPress.setUp
    turn = DoneIsAPress.turn
    open = DoneIsAPress.open

    def test_a_press_elsewhere_reaches_the_agent_and_never_closes_his_step(self):
        rid = self.turn()
        self.sess.waiting = lambda: True                                            # the chat at rest after the turn that handed it over
        with mock.patch.object(general, '_next_turn') as nt:
            self.assertEqual(general.to_agent(self.s, self.tid, 'The owner approved it and Taskuary ran the click.', frm='taskuary', pressed=True), 'told')
        self.assertTrue(nt.called)
        self.assertEqual(self.open(), [rid], 'the robot check is still his')
        self.assertTrue(general.page_needs_owner(self.s, self.tid), 'and the session is not idled out from under it')
        from taskuary import waitroom
        with mock.patch.object(waitroom, 'state', return_value=('asking', self.sess)), \
             mock.patch.object(waitroom, 'to_general', return_value=False) as tg, mock.patch.object(general, 'GeneralSession', SimpleNamespace):
            waitroom.add(self.s, self.tid, 'Your landing went in.', 'router'); waitroom._deliver(self.s, self.tid)
        self.assertTrue(tg.called); self.assertEqual(self.open(), [rid])

    def test_the_gate_never_moves_or_closes_his_tab_and_a_new_tab_runs(self):
        with mock.patch.object(browserview, 'active_tab', return_value='T1'): self.turn()
        with mock.patch.object(browserview, 'active_tab', return_value='T1'):
            for cmd in ('agent-browser open https://futuretools.example/news', 'agent-browser reload', 'agent-browser tab close', 'agent-browser close'):
                said = bg.check(self.s, self.tid, 'run1', cmd)['hookSpecificOutput']['permissionDecisionReason']
                self.assertIn("the owner's", said, cmd)
            self.assertEqual(bg.check(self.s, self.tid, 'run1', 'agent-browser tab new https://futuretools.example/news'), {})
        with mock.patch.object(browserview, 'active_tab', return_value='T2'):
            self.assertEqual(bg.check(self.s, self.tid, 'run1', 'agent-browser open https://futuretools.example/news'), {})
            self.assertIn('close', bg.check(self.s, self.tid, 'run1', 'agent-browser close')['hookSpecificOutput']['permissionDecisionReason'])

    def test_a_tab_that_closes_anyway_says_so_on_his_card_and_the_agent_is_told(self):
        with mock.patch.object(browserview, 'active_tab', return_value='T1'): rid = self.turn()
        req = ws.asking_of(self.s, self.sess)
        # ...the tabs as Chrome lists them, and as his screen last saw them (browserview.seen_pages): his screen never waits on the agent's Chrome
        with mock.patch.object(browserview, 'pages', return_value=[{'id': 'T2', 'url': PAY}]),              mock.patch.object(browserview, 'seen_pages', return_value=[{'id': 'T2', 'url': PAY}]), mock.patch.object(bg, '_tell') as told:
            self.assertTrue(bg.shown_ask(req, (self.s, self.tid))['gone'])
            self.assertTrue(bg.tab_gone(self.s, self.tid, rid))
        self.assertIn('closed before they did the step', told.call_args[0][2])
        with mock.patch.object(browserview, 'seen_pages', return_value=[{'id': 'T1', 'url': PAY}]): self.assertNotIn('gone', bg.shown_ask(req, (self.s, self.tid)))

    def test_tabs_seen_before_a_step_was_handed_over_never_say_its_tab_went(self):
        # an earlier run's browser under the same session id left its tab list behind; the step handed after it, on a tab of the new browser,
        # read as gone on his screen - only a list seen since the hand-off can say its tab closed
        with mock.patch.object(browserview, '_devtools', return_value=[{'type': 'page', 'id': 'OLD', 'url': PAY}]): browserview.pages('run1')
        try:
            with mock.patch.object(browserview, 'active_tab', return_value='T1'): self.turn()
            self.assertNotIn('gone', bg.shown_ask(ws.asking_of(self.s, self.sess), (self.s, self.tid)))
            with mock.patch.object(browserview, '_devtools', return_value=[{'type': 'page', 'id': 'NEW', 'url': PAY}]): browserview.pages('run1')
            self.assertTrue(bg.shown_ask(ws.asking_of(self.s, self.sess), (self.s, self.tid))['gone'], 'a list seen since says it went')
        finally: browserview.SEEN_TABS.pop('run1', None)


class ThePageOfAStepIsThere(unittest.TestCase):
    """The owner's live app, 2026-11-29: an agent handed him "Sign in to the camp site (Returning Camper) to review the application and pay the
    deposit" as a card that said "The page is open beside this card" - and no page was open anywhere: its run and its browser had gone (a
    restart) while the card stood, and nothing on it could bring them back. The card is told where the page is, and its Open the page brings
    the step's own run back on the step's page by the launch road - or says why it cannot. Invented people and sites."""
    CAMP = 'https://camp.example/returning'

    def setUp(self):
        from taskuary import pagestep
        self.s = MemoryStore(); self.tid = Factory(self.s).task('Read the five camp pages')
        from taskuary import terminal
        self.up, self.live = {'open': True, 'url': self.CAMP}, terminal.SESSIONS
        for p in (mock.patch.dict(terminal.SESSIONS, {'run1': SimpleNamespace(sid='run1', alive=True, task_id=self.tid, send_prompt=lambda *a, **k: None)}, clear=True), mock.patch.dict(general.IDLED, {}, clear=True),
                  mock.patch.object(browserview, 'state', side_effect=lambda sid, fresh=False: dict(self.up)),
                  mock.patch.object(browserview, 'last_page', return_value=self.CAMP)):
            p.start(); self.addCleanup(p.stop)
        self.rid = browserview.your_turn(self.s, self.tid, 'run1', 'pay the $500 deposit', watch=None); pagestep.sync(self.s, self.tid)

    def restart(self):
        "The app restarts while the card stands: no run of the task is live, its browser is gone, and nothing watches the step."
        from taskuary import cardrow
        self.live.clear(); cardrow.reboot(); self.up = {'open': False, 'url': ''}

    def asking(self):
        from taskuary import taskstate
        return taskstate.asking(self.s, self.s.get_task(self.tid))

    def back(self, store, tid, actor='owner', **k):
        "start_session as it brings a run back: the sid idle_out left (IDLED), live again."
        sid = general.IDLED.pop(tid, None) or 'fresh'
        self.live[sid] = SimpleNamespace(sid=sid, alive=True, task_id=tid, send_prompt=lambda *a, **k: None)
        return self.live[sid]

    def test_a_card_whose_page_went_with_a_restart_says_so_and_open_brings_its_own_run_back_on_its_page(self):
        from taskuary import pagestep
        self.assertNotIn('gone', self.asking(), 'while its page is up the card is beside it')
        self.restart()
        self.assertTrue(self.asking()['gone'], 'the page is said gone, so the card never claims it is open beside it')
        opened = []
        def start(sid, url): opened.append((sid, url)); self.up = {'open': True, 'url': url}; return True
        with mock.patch.object(general, 'start_session', side_effect=self.back) as began, mock.patch.object(browserview, 'start', side_effect=start), \
             mock.patch.object(browserview, 'active_tab', return_value='T9'):
            got = pagestep.open_page(self.s, self.tid, watch=None)
        self.assertTrue(got['ok'], got)
        self.assertEqual(list(self.live), ['run1'], "the run that handed the step over comes back as itself - its step is still its own")
        self.assertTrue(began.called)
        self.assertEqual(opened, [('run1', self.CAMP)], 'its browser opens on the page the step was on')
        self.assertNotIn('gone', self.asking(), 'and the card is beside its page again')
        self.assertEqual(bg.hand(self.s, self.tid, self.rid)['tab'], 'T9', 'watched on the tab it opened on')
        # ...and his I'm done there is the step's own hand-back, to that run - never "the page closed"
        with mock.patch.object(bg, '_tell') as told: out = ws.answer(self.s, self.tid, self.rid, '', press=True)
        self.assertEqual(out['state'], 'delivered'); self.assertIn("pressed I'm done", told.call_args[0][2])

    def test_a_restart_while_its_page_is_watched_settles_nothing_and_open_brings_it_back(self):
        # walk 32 (locked rule 7): "Review and submit" handed over, the app restarted, and its own browser shutting was read by the step's watch
        # as "the browser was closed before it was done" - the step answered, its card greyed, the agent stopped, no Open the page
        from taskuary import pagestep, proposals
        class Conn:
            def __init__(s, test): s.test = test
            def js(s, _):
                if not s.test.up['open']: raise ConnectionError('the browser is gone')
                s.test.restart(); return {'href': self.CAMP, 'title': 'Review', 'there': False, 'marks': ['i:amount']}
            def close(s): pass
        self.assertFalse(bg.watch(self.s, self.tid, 'run1', self.rid, conn=Conn(self), every=0, until=2), 'the watch closes nothing')
        self.assertIn(self.rid, [r['RequestId'] for r in ws.open_requests(ws.events(self.s, self.tid))], 'the step stands')
        pagestep.sync(self.s, self.tid)
        self.assertIsNotNone(pagestep.card_of(self.s, self.tid, self.rid), 'and its card waits, never greyed')
        self.assertTrue(self.asking()['gone'], 'saying its page is gone')
        def start(sid, url): self.up = {'open': True, 'url': url}; return True
        with mock.patch.object(general, 'start_session', side_effect=self.back), mock.patch.object(browserview, 'start', side_effect=start), \
             mock.patch.object(browserview, 'active_tab', return_value='T9'):
            self.assertTrue(pagestep.open_page(self.s, self.tid, watch=None)['ok'])
        self.assertNotIn('gone', self.asking(), 'Open the page puts it beside its card again')

    def test_a_sign_in_card_whose_page_went_says_so_too(self):
        from taskuary import signin
        ws.answer(self.s, self.tid, self.rid, '', press=True)
        with mock.patch.object(signin, 'saved', return_value=None), mock.patch.object(signin, 'on_signin_page', return_value=True):
            signin.needs(self.s, self.tid, 'run1', 'camp.example', what='Sign in as a Returning Camper', watch=None)
        self.assertEqual(self.asking()['ask'], 'signin'); self.assertNotIn('gone', self.asking())
        self.restart()
        self.assertTrue(self.asking()['gone'])

    def test_open_on_a_page_that_is_up_opens_nothing_more(self):
        from taskuary import pagestep
        with mock.patch.object(browserview, 'start') as start, mock.patch.object(general, 'start_session') as began:
            self.assertTrue(pagestep.open_page(self.s, self.tid, watch=None)['ok'])
        self.assertFalse(start.called or began.called)

    def test_a_browser_that_cannot_start_is_said_with_why_and_the_card_stays(self):
        from taskuary import pagestep
        self.restart()
        with mock.patch.object(general, 'start_session', side_effect=self.back), mock.patch.object(browserview, 'start', return_value=False), \
             mock.patch.dict(browserview.FAILED, {'run1': 'Chrome did not answer within 25 s of starting'}):
            got = pagestep.open_page(self.s, self.tid, watch=None)
        self.assertFalse(got['ok']); self.assertIn('Chrome did not answer', got['why'])
        self.assertIsNotNone(pagestep.card_of(self.s, self.tid, self.rid), 'the step stays his, its card standing')

    def test_an_agent_that_cannot_start_is_said_with_why(self):
        from taskuary import pagestep
        self.restart()
        with mock.patch.object(general, 'start_session', side_effect=ValueError('No AI is connected')), mock.patch.object(browserview, 'start') as start:
            got = pagestep.open_page(self.s, self.tid, watch=None)
        self.assertFalse(got['ok']); self.assertIn('No AI is connected', got['why']); self.assertFalse(start.called)
        self.assertNotIn(self.tid, general.IDLED, 'nothing left behind for a later start to take')

    def test_no_step_waiting_opens_nothing(self):
        from taskuary import pagestep
        ws.answer(self.s, self.tid, self.rid, '', press=True)
        got = pagestep.open_page(self.s, self.tid, watch=None)
        self.assertFalse(got['ok']); self.assertIn('no step', got['why'])

    def test_a_hand_over_with_no_page_open_is_never_a_card_that_claims_one(self):
        """A step is a page card only where a page is up as it is handed over: with none, it is asked in words (browserview.your_turn)."""
        from taskuary import pagestep
        ws.answer(self.s, self.tid, self.rid, '', press=True); self.up = {'open': False, 'url': ''}
        rid = browserview.your_turn(self.s, self.tid, 'run1', 'pay the deposit', watch=None); pagestep.sync(self.s, self.tid)
        self.assertFalse(rid.startswith(browserview.TURN_PREFIX)); self.assertIsNone(pagestep.card_of(self.s, self.tid, rid))

    def test_the_route_answers_his_press(self):
        from taskuary import pagestep, server
        p = mock.patch.object(server, 'store', self.s); p.start(); self.addCleanup(p.stop)
        with mock.patch.object(pagestep, 'open_page', return_value={'ok': False, 'why': 'its agent could not be started - No AI is connected'}):
            with self.assertRaises(server.HTTPException) as no: server.task_page_open(self.tid)
        self.assertEqual(no.exception.status_code, 409); self.assertIn('No AI', no.exception.detail)
        with mock.patch.object(pagestep, 'open_page', return_value={'ok': True, 'url': self.CAMP}):
            self.assertEqual(server.task_page_open(self.tid)['url'], self.CAMP)


def _a_restart_keeps_the_hand_over(self):
    """A hand-over was four records, two in the memory of the process that made it: after a restart his I'm done told the agent "the step
    you handed them (on the page)" - its words gone - on whatever tab was shown, the tab he was handed was no longer his, and "said once"
    was a clock of ten seconds. Its step card is the one record (pagestep.hand): the words, the tab and the once are read from it."""
    from taskuary import cardrow
    with mock.patch.object(browserview, 'active_tab', return_value='T7'): rid = self.turn()
    cardrow.reboot(); self.addCleanup(cardrow.reboot); getattr(bg, 'HANDS', {}).clear(); getattr(bg, '_DONE_AT', {}).clear()     # ...the app restarts
    h = bg.hand(self.s, self.tid, rid)
    self.assertEqual((h['tab'], h['what'], h['sid']), ('T7', 'tick the "I\'m not a robot" box', 'run1'))
    self.assertEqual(list(bg.owner_tabs(self.s, self.tid, 'run1')), ['T7'], 'the tab he was handed is still his')
    with mock.patch.object(browserview, 'switch_tab') as back: self.assertTrue(ws.answer(self.s, self.tid, rid, '', press=True)['delivered'])
    back.assert_called_once_with('run1', 'T7')
    [(words, _)] = self.heard()
    self.assertIn('tick the "I\'m not a robot" box', words, 'told the step it was, in its own words')
    late = time.time() + 60                                 # ...and a second press a minute on is still the same press: said once
    with mock.patch.object(bg.time, 'time', return_value=late): self.assertTrue(bg.done(self.s, self.tid, rid))
    self.assertTrue(stays(lambda: len(self.told) == 1), 'told once')
DoneIsAPress.test_a_restart_keeps_what_the_hand_over_was_its_tab_and_its_once = _a_restart_keeps_the_hand_over


def _once_after_a_restart(self, live: bool):
    """Locked rules 5 and 7: a step handed to him, its call held at the step's card (the row's Held: waits), then the app restarts - no
    thread waits any more (gone). His I'm done wakes the agent exactly once: the row's Held is the once, on whichever road tells it."""
    from taskuary import card, cardrow, chatlog, pagestep
    rid = self.turn(); pagestep.sync(self.s, self.tid)
    step, woke = pagestep.card_of(self.s, self.tid, rid)['ReviewId'], []
    chatlog.advance(self.s, self.tid)
    self.assertTrue(cardrow.raised(self.s, self.tid, step), 'the step card stands on its row, a call held at it')
    cardrow.reboot(self.s); self.addCleanup(cardrow.reboot)
    self.assertEqual(cardrow.held(self.s, self.tid, step), cardrow.GONE)
    def to_agent(s, t, w, *a, **kw): woke.append(w); return 'woke'
    with mock.patch.dict('taskuary.terminal.SESSIONS', {'run1': self.sess} if live else {}, clear=True), mock.patch.object(general, 'to_agent', to_agent):
        got = card.press(self.s, step, 'approve')
        self.assertTrue(got['ok'], got)
        stays(lambda: False, 0.5)
    self.assertEqual(len(woke) + len(self.told), 1, (woke, self.told))
    self.assertEqual(cardrow.held(self.s, self.tid, step), cardrow.ANSWERED, 'and the row says it was told')
DoneIsAPress.test_his_im_done_after_a_restart_wakes_a_live_agent_exactly_once = lambda self: _once_after_a_restart(self, True)
DoneIsAPress.test_his_im_done_after_a_restart_wakes_a_resting_agent_exactly_once = lambda self: _once_after_a_restart(self, False)
