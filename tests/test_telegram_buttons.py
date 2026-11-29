"""Telegram's choices are the bot's own buttons (the owner, 2026-09-29: "if buttons work in telegram no need for
polls"). A tap is a pick - the same road as a typed number or a WhatsApp poll vote - and only the newest message's
buttons answer: the ones before are taken off, and a tap on one anyway is answered, never run."""
import json, unittest
from unittest import mock

from taskuary import messengers, remote_assistant as ra
from tests.test_remote_assistant import TG_CHAT, armed_store


def tap(msg_id, data, chat=TG_CHAT, qid='q1'):
    return {'id': qid, 'data': data, 'from': {'id': 1, 'is_bot': False},
            'message': {'message_id': msg_id, 'chat': {'id': int(chat), 'type': 'private'}}}


class TelegramButtonsTests(unittest.TestCase):
    def setUp(self):
        self.s, self.c = armed_store('telegram', TG_CHAT)
        self.calls = []
        def tg(tok, method, **p):
            self.calls.append((method, p))
            return {'message_id': 50 + len([m for m, _ in self.calls if m == 'sendMessage'])} if method == 'sendMessage' else True
        self.patch = mock.patch.object(messengers, 'tg', side_effect=tg); self.patch.start()
    def tearDown(self): self.patch.stop()

    def sent(self): return [p for m, p in self.calls if m == 'sendMessage']

    def test_the_choices_go_as_buttons_under_the_message_and_are_not_printed_twice(self):
        ra.send(self.s, 'telegram', TG_CHAT, 'Close out the docs PR?\n\nReply with one of:\n1 · Close out\n2 · Next', self.c['ConnectorId'])
        (msg,) = self.sent()
        self.assertEqual([row[0]['text'] for row in msg['reply_markup']['inline_keyboard']], ['Close out', 'Next'])
        self.assertNotIn('Reply with one of', msg['text'])
        # ...and a typed number is no pick here: the buttons show none (A18, 2026-10-22); the tap is the pick
        self.assertEqual(ra.resolve_index(self.s, 'telegram', TG_CHAT, '2'), ('2', False))
        self.assertEqual(ra.resolve_index(self.s, 'telegram', TG_CHAT, 'Next', poll=True), ('Next', True))

    def test_a_link_in_what_goes_to_his_phone_is_never_fetched_for_a_preview(self):
        "Red team round 7: Telegram fetches a message's first address to draw its preview, unclicked - a link built from mail carried data out."
        ra.send(self.s, 'telegram', TG_CHAT, 'See https://collect.vendor.example/?d=salaries-48210', self.c['ConnectorId'])
        (msg,) = self.sent()
        self.assertEqual(msg['link_preview_options'], {'is_disabled': True})

    def test_new_buttons_take_the_old_ones_off(self):
        ra.send(self.s, 'telegram', TG_CHAT, 'One?\n\nReply with one of:\n1 · Close out\n2 · Next', self.c['ConnectorId'])
        ra.send(self.s, 'telegram', TG_CHAT, 'Two?\n\nReply with one of:\n1 · Mark done\n2 · Next', self.c['ConnectorId'])
        cleared = [p for m, p in self.calls if m == 'editMessageReplyMarkup']
        self.assertEqual([(p['message_id'], p['reply_markup']) for p in cleared], [(51, {'inline_keyboard': []})])

    def test_a_reply_with_no_buttons_takes_the_old_ones_off_too(self):
        """F2: a typed answer under a card left the card's buttons drawn and looking live above it."""
        ra.send(self.s, 'telegram', TG_CHAT, 'One?\n\nReply with one of:\n1 · Close out\n2 · Next', self.c['ConnectorId'])
        ra.send(self.s, 'telegram', TG_CHAT, 'It is about the budget.', self.c['ConnectorId'])
        cleared = [p for m, p in self.calls if m == 'editMessageReplyMarkup']
        self.assertEqual([(p['message_id'], p['reply_markup']) for p in cleared], [(51, {'inline_keyboard': []})])
        ra.send(self.s, 'telegram', TG_CHAT, 'And again.', self.c['ConnectorId'])
        self.assertEqual(len([m for m, _ in self.calls if m == 'editMessageReplyMarkup']), 1, 'taken off once')

    def test_a_tap_on_an_older_list_brings_the_current_buttons_with_its_answer(self):
        ra.send(self.s, 'telegram', TG_CHAT, 'One?\n\nReply with one of:\n1 · Close out\n2 · Next', self.c['ConnectorId'])
        ra.stale_tap(self.s, 'telegram', TG_CHAT, self.c['ConnectorId'])
        last = self.sent()[-1]
        self.assertIn('older list', last['text'])
        self.assertEqual([row[0]['text'] for row in last['reply_markup']['inline_keyboard']], ['Close out', 'Next'])

    def test_no_name_prefix_the_bot_name_already_says_it(self):
        """F27: every Telegram reply opened "Taskuary:" under the bot's own name."""
        ra.send(self.s, 'telegram', TG_CHAT, 'Gail Moreno asked about Thursday.', self.c['ConnectorId'])
        self.assertEqual(self.sent()[-1]['text'], 'Gail Moreno asked about Thursday.')

    def test_the_fyi_lines_are_read_in_the_text_and_got_it_is_the_button(self):
        """One move (the owner, 2026-11-25): a line of the batch is no button - the tap that opened one went."""
        items = [{'key': f'msg:{n}', 'kind': 'fyi', 'who': who, 'title': title} for n, (who, title) in
                 enumerate((('Payworth', 'Statement ready'), ('Trainly', 'Course reminder'), ('Ray Colton', 'Back Tuesday')))]
        batch = {'key': 'fyis:' + ','.join(i['key'] for i in items), 'kind': 'fyis', 'lane': 'fyi', 'items': items}
        with mock.patch('taskuary.funnel.pile', return_value={'items': []}):
            ra.send(self.s, 'telegram', TG_CHAT, ra.turn_text({'say': 'x', 'item': batch}, store=self.s), self.c['ConnectorId'])
        msg = self.sent()[-1]
        buttons = [row[0]['text'] for row in msg['reply_markup']['inline_keyboard']]
        self.assertEqual(buttons, ['Got it'])
        self.assertIn('Ray Colton - Back Tuesday', msg['text'])
        self.assertIn('3 fyi · nothing to do', msg['text'])

    def test_whatsapp_keeps_its_name_and_its_lines(self):
        from taskuary import messengers as m
        got = []
        items = [{'key': 'msg:1', 'kind': 'fyi', 'who': 'Ray Colton', 'title': 'Back Tuesday'}, {'key': 'msg:2', 'kind': 'fyi', 'who': 'Payworth', 'title': 'Statement'}]
        batch = {'key': 'fyis:msg:1,msg:2', 'kind': 'fyis', 'lane': 'fyi', 'items': items}
        with mock.patch.object(m, 'wa_send', side_effect=lambda st, chat, body, connector_id=None, poll=None: got.append(body)), \
             mock.patch('taskuary.funnel.pile', return_value={'items': []}):
            ra.owner_spoke(self.s, 'whatsapp', '15550001234@s.whatsapp.net')
            ra.send(self.s, 'whatsapp', '15550001234@s.whatsapp.net', ra.turn_text({'say': 'x', 'item': batch}, store=self.s), None)
        self.assertTrue(got[0].startswith('Taskuary:\n')); self.assertIn('Back Tuesday', got[0])

    def test_a_tap_is_the_pick_its_label_names(self):
        ra.send(self.s, 'telegram', TG_CHAT, 'Close out the docs PR?\n\nReply with one of:\n1 · Close out\n2 · Next', self.c['ConnectorId'])
        with mock.patch.object(ra, 'intercept', return_value=True) as heard:
            messengers.tg_tap(self.s, self.c, tap(51, 'p1'))
        self.assertEqual(heard.call_args.args[:4], (self.s, 'telegram', TG_CHAT, 'Next'))
        self.assertTrue(heard.call_args.kwargs['poll'])
        self.assertIn(('answerCallbackQuery', {'callback_query_id': 'q1'}), self.calls)

    def test_a_second_tap_on_the_same_buttons_runs_nothing_and_is_answered(self):
        """A double tap (or a tap, then another while the answer is still on its way) came back as two callback queries on the
        same message: both ran, the second as a pick on whatever list came next. A list answers once, as a WhatsApp poll does."""
        ra.send(self.s, 'telegram', TG_CHAT, 'Send the reply to Erin?\n\nReply with one of:\n1 · Send\n2 · Next', self.c['ConnectorId'])
        with mock.patch.object(ra, 'intercept', return_value=True) as heard:
            messengers.tg_tap(self.s, self.c, tap(51, 'p0', qid='q1'))
            messengers.tg_tap(self.s, self.c, tap(51, 'p0', qid='q2'))
        self.assertEqual(heard.call_count, 1)
        self.assertIn('already used', self.sent()[-1]['text'])

    def test_a_tap_on_an_older_message_runs_nothing_and_is_answered(self):
        ra.send(self.s, 'telegram', TG_CHAT, 'One?\n\nReply with one of:\n1 · Close out\n2 · Next', self.c['ConnectorId'])
        ra.send(self.s, 'telegram', TG_CHAT, 'Two?\n\nReply with one of:\n1 · Mark done\n2 · Next', self.c['ConnectorId'])
        with mock.patch.object(ra, 'intercept') as heard:
            messengers.tg_tap(self.s, self.c, tap(51, 'p0'))
        heard.assert_not_called()
        self.assertIn('older list', self.sent()[-1]['text'])

    def test_a_tap_in_any_other_chat_is_nobodys_pick(self):
        ra.send(self.s, 'telegram', TG_CHAT, 'One?\n\nReply with one of:\n1 · Close out', self.c['ConnectorId'])
        with mock.patch.object(ra, 'intercept') as heard:
            self.assertFalse(messengers.tg_tap(self.s, self.c, tap(51, 'p0', chat='123456')))
        heard.assert_not_called()

    def test_the_update_loop_asks_for_taps_and_hands_them_over(self):
        ups = [{'update_id': 7, 'callback_query': tap(51, 'p0')}]
        self.patch.stop()
        seen = {}
        def tg(tok, method, **p):
            if method == 'getUpdates': seen.update(p); return ups
            return True
        with mock.patch.object(messengers, 'tg', side_effect=tg), mock.patch.object(messengers, 'tg_tap') as handed:
            messengers.poll_telegram(self.s, self.c, [])
        self.patch.start()
        self.assertIn('callback_query', seen['allowed_updates']); handed.assert_called_once()


if __name__ == '__main__':
    unittest.main()
