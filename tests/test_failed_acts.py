"""An act the owner confirmed that did NOT happen is never told as done, and never a dead end (2026-09-29).

A Close out on a pull request came back from GitHub with a 403 - the token could not merge - and the chat
said "Not done - 403 Client Error: Forbidden for url: ..." with nothing under it: no Retry, no Mark done,
no way on. Its mirror was worse: a reply whose send threw was receipted "Done" and the walk settled it,
because the verdict came back ok with the error tucked in `send_error`.
"""
from taskuary import testing
import json, unittest
from unittest import mock

from tests.test_chat_proposals import arrive, brain, pile, run, say, store


def drafted(s):
    out = arrive(s, subject='Where is the June invoice?', body='Can you send it?', llm=brain('reply_only', None))
    rv = testing.reply_card(s, out['task_id']); s.save_review_draft(rv['ReviewId'], 'Attached - sorry for the wait.')
    item = pile(s)[0]
    from taskuary import concierge, general
    concierge.set_current(s, general.dock_task(s)[0]['TaskId'], item['key'])      # on the table, as the walk puts it
    p = say(s, 'approve', key=item['key'], model='Sending it.\nCALL: {"kind": "approve", "params": {}}')['proposal']
    return out['task_id'], rv['ReviewId'], item, p


class AFailedSendIsNotDoneTests(unittest.TestCase):
    def test_a_send_that_threw_is_an_error_the_review_waits_and_the_task_stays_open(self):
        s = store(); tid, rid, item, p = drafted(s)
        with mock.patch('taskuary.outbound.reply_to_message', side_effect=RuntimeError('SMTP 550 mailbox unavailable')):
            got = run(s, p).json()
        self.assertEqual(got['status'], 'error')
        self.assertIn('SMTP 550', got['error'])
        self.assertTrue(got['receipt'].startswith('Not sent'), got['receipt'])
        self.assertEqual(s.get_review(rid)['Status'], 'pending')
        self.assertEqual(s.get_task(tid)['Status'], 'open')

    def test_a_send_nobody_answered_is_not_done_either(self):
        import requests
        s = store(); tid, rid, item, p = drafted(s)
        with mock.patch('taskuary.outbound.reply_to_message', side_effect=requests.exceptions.ReadTimeout("read timed out")), \
             mock.patch('taskuary.outbound.reconcile_sent', return_value=None):
            got = run(s, p).json()
        self.assertEqual(got['status'], 'error')
        self.assertIn('delivery unknown', got['error'])
        self.assertEqual(s.get_review(rid)['Status'], 'pending')


def failed_send(s, tid, rid, item, p, model=None):
    """Confirm the reply with the send throwing; a model, when given, stands by - it is never asked about the failure."""
    from taskuary import concierge
    with mock.patch('taskuary.outbound.reply_to_message', side_effect=RuntimeError('SMTP 550 mailbox unavailable')), \
         mock.patch.object(concierge, 'brain', return_value=(lambda *a, **k: model) if model else None):
        return run(s, p).json()


class AFailureCarriesItsWayOnTests(unittest.TestCase):
    """The choices are code's, and so are the words: the failure's own sentence."""
    def test_the_failure_offers_try_again_the_items_other_verbs_and_next_never_the_act_that_failed(self):
        s = store(); got = failed_send(s, *drafted(s))
        verbs = [c['verb'] for c in got['chips']]
        self.assertEqual(verbs[0], 'retry'); self.assertIn('next', verbs); self.assertNotIn('approve', verbs)
        self.assertIn('close', verbs)                                              # Mark done: the way out that always works

    def test_what_went_wrong_is_the_failures_own_sentence_never_a_model_asked_again(self):
        # a model was asked "what went wrong and what fixes it" over a failure the op already words (failures.classify): two wordings of
        # one fact, and a model call where a stored fact answers (the owner's rules, 2026-11-10)
        s = store(); tid, rid, item, p = drafted(s)
        got = failed_send(s, tid, rid, item, p, model='Their mail server bounced it - the address may be wrong.\nPICK: 3')
        self.assertTrue(got['receipt'].startswith('Not sent - '), got['receipt']); self.assertIn('SMTP 550', got['receipt'])
        self.assertNotIn('bounced', got['receipt']); self.assertEqual(got['chips'][0]['verb'], 'retry')

    def test_try_again_runs_the_same_confirmation_and_lands_it(self):
        s = store(); tid, rid, item, p = drafted(s)
        retry = failed_send(s, tid, rid, item, p)['chips'][0]
        with mock.patch('taskuary.outbound.reply_to_message', return_value={'channel': 'email', 'to': ['craig@vendor.com'], 'cc': []}):
            again = run(s, {'id': retry['op'], 'version': retry['version']}).json()
        self.assertEqual(again['status'], 'done'); self.assertIn(s.get_review(rid)['Status'], ('approved', 'edited'))

    def test_a_grant_github_named_as_missing_is_never_offered_as_try_again(self):
        from taskuary import concierge, operations
        s = store(); tid, rid, item, p = drafted(s)
        s.update_operation(p['id'], {'Status': 'error', 'Error': 'the GitHub token may not merge #7 - it needs Contents: write',
                                     'OutcomeJson': json.dumps({'needs': 'Contents: write', 'rid': rid})})
        way = concierge.recover(s, operations.get(s, p['id']))
        self.assertNotIn('retry', [c['verb'] for c in way['chips']])


class ThePhoneNumbersTheWayOnTests(unittest.TestCase):
    def test_a_failed_pick_answers_with_numbered_choices_and_try_again_runs_by_number(self):
        from taskuary import concierge, operations, remote_assistant as ra, server, terminal
        s = store(); tid, rid, item, p = drafted(s)
        for pt in (mock.patch.object(server, 'store', s), mock.patch.object(terminal, 'live_sessions', return_value=[])):
            pt.start(); self.addCleanup(pt.stop)
        with mock.patch('taskuary.outbound.reply_to_message', side_effect=RuntimeError('SMTP 550 mailbox unavailable')), \
             mock.patch.object(concierge, 'brain', return_value=None):
            text = ra._ran(s, p, concierge.run_proposal(s, operations.get(s, p['id'])), item, 'owner')
        self.assertIn('Not sent', text); self.assertIn('Reply with one of:', text); self.assertIn('1 · Try again', text)
        rows = dict(ra.recovery_rows(s, concierge.recover(s, operations.get(s, p['id']))['chips']))
        with mock.patch('taskuary.outbound.reply_to_message', return_value={'channel': 'email', 'to': ['craig@vendor.com'], 'cc': []}):
            said = ra.run_act(s, rows['Try again'], item)
        self.assertTrue(said.startswith('Done'), said); self.assertIn(s.get_review(rid)['Status'], ('approved', 'edited'))


class TelegramTypesTheNumberTests(unittest.TestCase):
    """Telegram: the way on is the same list - buttons under the message, and a typed "1" runs Try again too."""
    def test_a_failed_send_on_telegram_offers_numbers_and_1_tries_again(self):
        from taskuary import concierge, messengers, operations, remote_assistant as ra, server, terminal
        s = store(); tid, rid, item, p = drafted(s)
        for pt in (mock.patch.object(server, 'store', s), mock.patch.object(terminal, 'live_sessions', return_value=[]),
                   mock.patch.object(concierge, 'brain', return_value=None)):
            pt.start(); self.addCleanup(pt.stop)
        with mock.patch('taskuary.outbound.reply_to_message', side_effect=RuntimeError('SMTP 550 mailbox unavailable')):
            text = ra._ran(s, p, concierge.run_proposal(s, operations.get(s, p['id'])), item, 'owner')
        sent = []
        with mock.patch.object(messengers, 'tg_send', side_effect=lambda st, chat, body, connector_id=None, buttons=None: sent.append(buttons)):
            ra.owner_spoke(s, 'telegram', '4242'); ra.send(s, 'telegram', '4242', text)
        self.assertEqual(sent[-1][0], 'Try again')                       # the bot's own buttons; the number still answers
        self.assertEqual(ra.resolve_index(s, 'telegram', '4242', '1'), ('Try again', True))
        act = ra.acts_for(s, 'telegram', '4242')['Try again']
        with mock.patch('taskuary.outbound.reply_to_message', return_value={'channel': 'email', 'to': ['craig@vendor.com'], 'cc': []}):
            self.assertTrue(ra.run_act(s, act, item).startswith('Done'))
        self.assertIn(s.get_review(rid)['Status'], ('approved', 'edited'))

    def test_a_push_waits_on_a_telegram_chat_that_is_talking_whatever_store_handle_sent_it(self):
        from taskuary import remote_assistant as ra
        s = store()
        class Proxy: _store = s                                     # a poll worker's writer proxy (channels._Writer)
        ra.talked(Proxy(), 'telegram', 4242)
        self.assertFalse(ra.quiet(s, 'telegram', '4242'))


class AYesAnswersTheTableTests(unittest.TestCase):
    def test_a_yes_typed_after_walking_on_never_runs_the_proposal_left_behind(self):
        from taskuary import concierge, general, terminal
        s = store(); first = arrive(s, subject='Can you fix the export?')
        second = arrive(s, subject='Is the payroll file in?', body='Payroll closes Thursday.', hours=2)
        items = {i['tid']: i for i in pile(s)}
        say(s, 'close it', key=items[first['task_id']]['key'], model='Closing.\nCALL: {"kind": "close", "params": {}}')
        with mock.patch.object(terminal, 'live_sessions', return_value=[]):
            concierge.surface(s, key=items[second['task_id']]['key'], llm=lambda *a, **k: 'Payroll is asking about the file.')
            got = concierge.confirm_open(s, general.dock_task(s)[0]['TaskId'], items[second['task_id']], False)
        self.assertIn('Nothing is waiting on your yes', got['say'])
        self.assertEqual(s.get_task(first['task_id'])['Status'], 'open')


    def test_the_same_ask_again_is_the_same_proposal_still_waiting_not_a_change(self):
        s = store(); out = arrive(s); item = pile(s)[0]
        # (Not ours itself runs at once now - owner-approved, 2026-10-21 - so the act that waits is its From now on)
        first = say(s, 'ignore this sender', key=item['key'], model='Filing it.\nCALL: {"kind": "not_ours_sender", "params": {}}')['proposal']
        again = say(s, 'yes ignore them', key=item['key'], model='Filing it.\nCALL: {"kind": "not_ours_sender", "params": {}}')['proposal']
        self.assertEqual((again['id'], again['version']), (first['id'], first['version']))
        self.assertTrue(again['say'].startswith('Still waiting for your yes'), again['say'])
        self.assertEqual(s.get_task(out['task_id'])['Status'], 'open')


class TheWalkResumesTheTableTests(unittest.TestCase):
    """The incident: Close out failed on one pull request, the owner picked "Walk me through my tasks", and the walk
    started afresh - skipping the item it had just shown, still waiting on them - and put up the next one."""
    def test_walk_me_through_starts_at_the_top_and_never_skips_the_item_whose_act_failed(self):
        """A walk starts at the TOP of the rail now (spec 2), so it no longer resumes the table - but nothing it showed is
        skipped (rule 6): the item whose act failed is still in its place, and Next walks down to it."""
        from taskuary import concierge, railwalk, remote_assistant as ra, server, terminal
        s = store(); tid, rid, item, p = drafted(s)
        arrive(s, subject='Is the payroll file in?', body='Payroll closes Thursday.', hours=3)
        for pt in (mock.patch.object(server, 'store', s), mock.patch.object(terminal, 'live_sessions', return_value=[]),
                   mock.patch.object(concierge, 'brain', return_value=None)):
            pt.start(); self.addCleanup(pt.stop)
        concierge.surface(s, key=item['key'])                                        # shown: the old walk skipped it for hours
        with mock.patch('taskuary.outbound.reply_to_message', side_effect=RuntimeError('SMTP 550 mailbox unavailable')):
            run(s, p)
        card = ra.walk(s).split('\n\n', 2)[-1]                                       # past the opener's who-wants-what
        self.assertIn('Payroll closes', card)                                        # the oldest arrival is the top
        self.assertEqual(railwalk.next(s)['item']['tid'], tid)                       # ...and the failed one is the row below it

    def test_with_nothing_left_on_the_table_the_walk_takes_the_next_thing(self):
        from taskuary import concierge, general, terminal
        s = store(); arrive(s, subject='Is the payroll file in?', body='Payroll closes Thursday.')
        with mock.patch.object(terminal, 'live_sessions', return_value=[]), mock.patch.object(concierge, 'brain', return_value=None):
            concierge.set_current(s, general.dock_task(s)[0]['TaskId'], None)
            out = concierge.resume(s)
        self.assertIn('payroll', (out.get('item') or {}).get('title', '').lower())


class PlainFailureWordsTests(unittest.TestCase):
    def test_a_status_prefix_and_a_local_path_never_reach_the_chat(self):
        from fastapi import HTTPException
        from taskuary.operations import plain
        said = plain(HTTPException(422, r'guessing would put an agent in C:\Users\alex\Documents\ledger. Pick one on the card'))
        self.assertEqual(said, 'guessing would put an agent in ledger. Pick one on the card')
        self.assertEqual(plain(RuntimeError('see https://api.github.com/repos/northwind/ledger')), 'see https://api.github.com/repos/northwind/ledger')


def test_a_post_its_connection_refused_keeps_connect_and_try_again_on_its_card_and_waits_on_him():
    """Walk 28 (a failing press): LinkedIn answered 401 - the token expired. The failed card showed the error and nothing to press; a Try again
    stood outside it, under the agent's words, and re-ran the turn, never the post; the header read "agent done". The card keeps its own way
    past it (locked rule 2): Connect, then Try again, which runs exactly what was shown, once - and the task waits on him meanwhile."""
    import requests
    from taskuary import taskstate
    from tests.contract.test_his_edit_is_what_goes_contract import World, _far_side
    w, ran = World(), []
    try:
        def expired():
            e = requests.HTTPError('the access token expired'); e.response = mock.Mock(status_code=401); return e
        left = [expired]
        a, b, d = _far_side('linkedin_post', ran, lambda: left.pop()() if left else None)
        with a, b, d:
            rid = w.act(w.write('linkedin_post'))
            out = w.press(rid)
            assert not out.get('ok') and out.get('retry'), out
            drawn = w.drawn(rid)
            assert drawn['ActRetry'] == 1 and drawn['connect'] and drawn['connect']['label'].startswith('Connect'), drawn
            st = taskstate.standing(w.s, w.tid)
            assert st['waits_on'] == 'you' and 'agent replied' not in taskstate.said(st), st
            w.s.touch_connector(json.loads(w.s.get_review(rid)['DraftText'])['connector_id'])      # ...he reconnected
            out = w.press(rid)                                                                    # ...and Try again, on the card
        assert out.get('ok') and len(ran) == 2 and w.s.get_review(rid)['Status'] == 'approved', (out, ran)
        assert not w.press(rid).get('ok') and len(ran) == 2, 'pressed again, nothing more went'
    finally: w.close()


if __name__ == '__main__':
    unittest.main()
