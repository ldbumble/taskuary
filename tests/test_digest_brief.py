"""The morning brief is the ASSISTANT's summary (TQ-0258): it reads what the assistant reads,
names what slipped (their ask, nobody answered), and speaks in COUNSEL.md's voice - not the
report summarizer's. All offline: the model is a lambda, the calendar is off."""
import json, unittest
from contextlib import contextmanager
from datetime import datetime, timedelta
from unittest import mock

from taskuary import assistant, digest, reports
from taskuary.store import MemoryStore
from tests.memlines import note as put_note
from tests import fake_embed

ME, DANA = 'owner@ours.com', 'dana@vendor.com'
def _ago(days=0, hours=0): return (datetime.now() - timedelta(days=days, hours=hours)).strftime('%Y-%m-%d %H:%M:%S')


def _store():
    s = MemoryStore()
    s.set_setting('calendar_enabled', '0', 't'); s.set_setting('owner_email', ME, 't')
    return s


def _mail(s, frm, subject, body, days=1, conv=None, tid=None, intent='reply_only'):
    """An arrival with TRIAGE's stored verdict on it (route.VerdictJson): whether it asks is triage's call, read from
    there - never from its words (2026-10-11). intent=None is a message triage never judged."""
    mid = s.add_message({'TaskId': tid, 'ExternalId': f'x:{frm}:{subject}:{days}', 'ConversationId': conv, 'Channel': 'email',
                         'SourceName': ME, 'Subject': subject, 'FromName': frm.split('@')[0].title(), 'FromEmail': frm,
                         'SentAt': _ago(days), 'BodyText': body, 'Status': 'filed' if intent else 'error'})
    if intent: s.add_route(mid, tid, 'file', None, f'triage: {intent}', [], 'triage', verdict={'intent': intent, 'why': 'test'})
    return mid


def _mine(s, subject, body, days, conv):
    """The owner's own reply on a thread - 'context' rows ride inside the chain."""
    return s.add_message({'ExternalId': f'mine:{conv}:{days}', 'ConversationId': conv, 'Channel': 'email', 'SourceName': ME,
                          'Subject': subject, 'FromName': 'You', 'FromEmail': ME, 'SentAt': _ago(days), 'BodyText': body, 'Status': 'context'})


class UnansweredTests(unittest.TestCase):
    def test_their_open_ask_slips_and_an_answered_or_askless_one_does_not(self):
        s = _store()
        _mail(s, DANA, 'Budget', 'Could you send the Q3 budget?', days=1, conv='u1')
        _mail(s, 'lee@ours.com', 'FYI', 'All handled, nothing needed from you.', days=1, conv='u2', intent='fyi')   # triage: no ask in it
        _mail(s, 'sam@ours.com', 'Numbers', 'Can you check the numbers?', days=2, conv='u3')
        _mine(s, 'Re: Numbers', 'Done - see attached.', days=1, conv='u3')                            # answered
        got = assistant.unanswered(s, days=3)
        self.assertEqual([c['key'] for c in got], ['asked:u1'])
        self.assertIn('Dana', got[0]['facts']); self.assertIn('no task, no draft', got[0]['facts'])
        self.assertEqual(got[0]['kind'], 'asked')

    def test_a_pending_draft_covers_the_ask_and_the_line_says_so(self):
        s = _store()
        mid = _mail(s, DANA, 'Budget', 'Could you send the Q3 budget?', days=1, conv='u1')
        tid = s.create_task({'Title': 'Budget reply', 'Kind': 'reply'}, 't')
        s._exec('UPDATE message SET TaskId=? WHERE MessageId=?', (tid, mid))
        s.add_review({'TaskId': tid, 'MessageId': mid, 'Kind': 'draft', 'Status': 'pending'})
        from taskuary import origin, senders
        senders.vouch(s, s.list_messages(tid))       # ...a stranger's task offers no draft until Trust (origin.hold)
        got = assistant.unanswered(s, days=3)
        self.assertEqual(len(got), 1)
        self.assertIn('a draft waits for you on the task', got[0]['facts'])

    def test_closing_the_task_answers_nobody_a_message_to_them_does(self):
        # THE LEDGER OF WHAT IS OWED (owed.py, the owner's design of 2026-12-12): "Closing a task does NOT close its rows" - a task closed
        # with nothing sent to the asker left them waiting; a message to them is what answers them
        s = _store()
        tid = s.create_task({'Title': 'Budget', 'Kind': 'task'}, 't')
        _mail(s, DANA, 'Budget', 'Could you send the Q3 budget?', days=2, conv='u1', tid=tid)
        s._exec("UPDATE task SET Status='done', ClosedAt=? WHERE TaskId=?", (_ago(1), tid))
        self.assertEqual([c['key'] for c in assistant.unanswered(s, days=3)], ['asked:u1'])
        s.add_message({'ExternalId': 'mine:u1', 'ConversationId': 'u1', 'Channel': 'email', 'SourceName': ME, 'Subject': 'Re: Budget', 'FromEmail': ME,
                       'RecipientsJson': json.dumps({'to': [DANA]}), 'SentAt': _ago(0.9), 'BodyText': 'Attached.', 'Status': 'context'})
        self.assertEqual(assistant.unanswered(s, days=3), [])
        _mail(s, DANA, 'Budget', 'Thanks - could you also send Q4?', days=0.5, conv='u1', tid=tid)
        self.assertEqual([c['key'] for c in assistant.unanswered(s, days=3)], ['asked:u1'])

    def test_an_answer_to_one_person_on_a_thread_is_no_answer_to_the_second(self):
        # the owner's store, 2026-12-12: two people asked on one task; his reply went to the first, and the second was never answered -
        # read per THREAD, his reply was the thread's last word and answered both
        s = _store()
        _mail(s, 'erin@northwind.example', 'Rota', 'Can you approve the weekend rota?', days=2, conv='r1')
        _mail(s, 'ray@northwind.example', 'Re: Rota', 'And can you add me to Sunday?', days=1.5, conv='r1')
        s.add_message({'ExternalId': 'mine:r1', 'ConversationId': 'r1', 'Channel': 'email', 'SourceName': ME, 'Subject': 'Re: Rota', 'FromEmail': ME,
                       'RecipientsJson': json.dumps({'to': ['erin@northwind.example']}), 'SentAt': _ago(1), 'BodyText': 'Approved.', 'Status': 'context'})
        self.assertEqual([c['who'] for c in assistant.unanswered(s, days=3)], ['Ray'])

    def test_an_imperative_ask_counts_when_triage_said_task_or_reply_only(self):
        # "Please approve the invoice." has no question mark and no "can you": the regex this replaced missed both (2026-10-11)
        s = _store()
        _mail(s, DANA, 'Invoice', 'Please approve the invoice.', days=1, conv='u1', intent='task')
        _mail(s, 'erin@vendor.example', 'Sign-off', 'Need your sign-off today', days=1, conv='u2', intent='reply_only')
        _mail(s, 'gail@vendor.example', 'Lunch', 'Can you believe this weather?', days=1, conv='u3', intent='fyi')   # triage: chit-chat
        self.assertEqual(sorted(c['key'] for c in assistant.unanswered(s, days=3)), ['asked:u1', 'asked:u2'])

    def test_a_message_triage_never_judged_is_not_judged_never_not_an_ask(self):
        s = _store()
        _mail(s, DANA, 'Invoice', 'Please approve the invoice.', days=1, conv='u1', intent=None)     # triage failed on it
        asks, blank = assistant.their_asks(s, days=3)
        self.assertEqual(asks, [])
        self.assertEqual([c['key'] for c in blank], ['unjudged:u1'])
        self.assertIn('NOT KNOWN', blank[0]['facts']); self.assertIn('triage failed', blank[0]['facts'])
        text = digest.gather(s, 1)
        self.assertIn('NOT JUDGED', text); self.assertIn('Please approve the invoice.', text[text.index('NOT JUDGED'):])

    def test_a_note_the_owner_handed_an_agent_is_not_their_ask(self):
        s = _store()
        tid = s.create_task({'Title': 'Check the export', 'Kind': 'coding'}, 'owner')
        s.add_message({'TaskId': tid, 'ExternalId': 'own:1', 'ConversationId': f'own:{tid}', 'Channel': 'own', 'Subject': 'Check the export',
                       'FromName': 'You', 'SentAt': _ago(1), 'BodyText': 'Can you check which sites fail the export?', 'Status': 'routed'})
        self.assertEqual(assistant.unanswered(s, days=3), [])

    def test_an_exchange_bounce_is_a_machine(self):
        s = _store()
        a = _mail(s, 'MicrosoftExchange0a1b2c@northwind.onmicrosoft.example', 'Undeliverable: Budget',
                  "Your message couldn't be delivered. Action required: please check the recipient address.", days=1, conv='u1')
        b = _mail(s, 'no-reply-x7Yq2@mail.vendor.example', 'Your sign-in link', 'Can you click the button below to sign in?', days=1, conv='u2')
        # what their headers said at ingest (Return-Path: <>, Auto-Submitted) - the address alone no longer decides (2026-10-11)
        for mid in (a, b): s._exec("UPDATE message SET SenderClass='automated' WHERE MessageId=?", (mid,))
        self.assertEqual(assistant.unanswered(s, days=3), [])

    def test_a_fresh_ask_is_not_yet_missed(self):
        s = _store()
        _mail(s, DANA, 'Budget', 'Could you send it over?', days=0, conv='u1')      # minutes old
        self.assertEqual(assistant.unanswered(s, days=2, hours=3), [])


class BriefVoiceTests(unittest.TestCase):
    def test_the_digest_speaks_in_the_assistants_voice_not_the_report_summarizers(self):
        s = MemoryStore()
        sys_digest = reports.report_system(s, {'type': 'digest'})
        self.assertIn('MORNING BRIEF', sys_digest)
        # the Assistant's own document, its Voice a fact about how the owner reads (COUNSEL cut to facts, 2026-11-27)
        self.assertIn('# COUNSEL.md', sys_digest); self.assertIn('## Voice', sys_digest)
        self.assertEqual(reports.report_system(s, {'type': 'sqlite'}), reports.AI_SYSTEM)
        self.assertIn('MORNING BRIEF', reports.report_system(s, {'type': 'rest', 'sources': [{'type': 'digest'}]}))

    def test_the_scheduled_run_hands_the_digest_system_to_the_model(self):
        s = MemoryStore()
        s.create_task({'Title': 'PTO import mapping'}, 'o')
        from tests.digest_fixture import add_digest
        src = add_digest(s)                                                        # an older install's Morning digest
        seen = {}
        def llm(system, user, **kw): seen.setdefault('system', system); return '- morning.'   # the summary's call, not triage's
        reports.run_report_source(s, src, llm=llm)
        self.assertIn('MORNING BRIEF', seen['system'])
        self.assertIn('## Voice', seen['system'])


    def test_the_digest_is_the_opening_screens_brief_and_never_a_task(self):
        """The owner, 2026-10-12: "should not be a task" - triage read a brief naming two meetings and three waiting
        reviews as urgent work of its own, and the rail grew a task above the very items it listed."""
        from taskuary import since
        from tests.digest_fixture import add_digest
        s = MemoryStore()
        s.create_task({'Title': 'Review the export PR', 'Status': 'open'}, 'o')
        src = add_digest(s)
        def llm(system, user, **kw): return '- Two meetings today; the export PR still waits on you.'
        with mock.patch('taskuary.ingest.ingest_message') as judged:
            out = reports.run_report_source(s, src, llm=llm)
        judged.assert_not_called()
        self.assertEqual([t['Title'] for t in s.list_tasks()], ['Review the export PR'], 'no task made from the brief')
        self.assertIsNone(s.get_message(out['message_id'])['TaskId'])
        snapshot = json.loads(s.get_message(out['message_id'])['MailMetaJson'])['brief_snapshot']
        self.assertEqual(snapshot, {'kind': 'morning', 'inbound': 0, 'open': 1})
        self.assertIn('Two meetings today', since.digest(s)['text'], 'the opening screen still shows it')
        # ...and it is no ROW either: not a task, not a report under Reports - the assistant canvas is its only place
        from taskuary import funnel
        rail = funnel.pile(s, force=True, quiet=True)['items']
        self.assertEqual([i['title'] for i in rail if i.get('mid') == out['message_id'] or 'meetings' in str(i.get('title'))], [],
                         'the digest never shows on the work rail')


class OpeningCardLoadsTests(unittest.TestCase):
    """The owner, 2026-10-14: the opening card goes up on load, the counts and the digest in loading mode until they are in."""
    def setUp(self):
        from taskuary import welcome
        welcome._CATCHUP.clear(); welcome._STARTUP.clear()
    tearDown = setUp

    def test_the_digest_says_it_is_being_written_until_the_launch_has_written_it(self):
        from taskuary import since, welcome
        from tests.digest_fixture import add_digest
        s = MemoryStore(); src = add_digest(s)
        with mock.patch.object(welcome.threading, 'Timer'): welcome.catch_up_began()
        d = since.summary(s)
        self.assertTrue(d['reading'], 'the mail is still being read')
        self.assertTrue(d['digest']['writing'], 'owed on this launch, so it is coming - not "not written yet"')
        reports._RUNNING.add(src['SourceId'])
        try: welcome._CATCHUP.clear(); welcome.startup_reports_done(); self.assertTrue(since.digest(s)['writing'], 'running now')
        finally: reports._RUNNING.discard(src['SourceId'])
        reports.run_report_source(s, src, llm=lambda system, user, **kw: '- Two meetings today.')
        d = since.summary(s)
        self.assertFalse(d['reading'])
        self.assertEqual((d['digest']['writing'], d['digest']['today']), (False, True))
        self.assertIn('Two meetings today', d['digest']['text'])

    def test_with_the_launch_done_and_the_slot_ahead_nothing_is_said_to_be_writing(self):
        from taskuary import since
        from tests.digest_fixture import add_digest
        s = MemoryStore(); add_digest(s)
        with mock.patch.object(reports, 'is_due', return_value=False):
            self.assertFalse(since.digest(s)['writing'])


class BriefMemoryTests(unittest.TestCase):
    def test_an_applicable_standing_verdict_governs_the_digest(self):
        s = _store()
        _mail(s, DANA, 'Resident Refund Request - Hale, Nora',
              'The resident refund is still awaiting facility approval.', days=0, conv='refund')
        put_note(s, {'Scope': 'subject', 'ScopeKey': 'resident refund request approved',
                      'Note': 'Resident refunds are handled by facility staff; do not raise them to Alex.',
                      'Active': 1, 'CreatedBy': 'owner'})
        text = digest.gather(s, 1)
        self.assertIn('WHAT THE OWNER HAS ALREADY DECIDED', text)
        self.assertIn('do not raise them to Alex', text)

    def test_an_ask_a_sender_verdict_covers_ranks_below_the_live_asks_and_names_its_verdict(self):
        """TQ-0654: the on-start digest led 'People want' with a thread the owner had ruled not ours. The
        ask sat first in THEIR ASKS with 'no task, no draft' and the verdict lived blocks later as general
        context, so the model ranked the ask before it read the ruling. A verdict about the SENDER covers
        their ask by its scope."""
        s = _store()
        _mail(s, 'erin@northwind.example', 'Re: Refund Request Form Rejected - Unit 4',
              'Can you explain why rejected? They have been calling and wanting a refund.', days=0, conv='unit4')
        s._exec("UPDATE message SET SentAt=? WHERE ConversationId='unit4'", (_ago(hours=5),))
        _mail(s, 'gail@northwind.example', 'Target meeting', 'Can you confirm Thursday still holds?', days=1, conv='target')
        put_note(s, {'Scope': 'sender', 'ScopeKey': 'erin@northwind.example', 'Note': 'refunds from Erin are not ours',
                      'Active': 1, 'CreatedBy': 'owner'})
        text = digest.gather(s, 1)
        asks = text[text.index('THEIR ASKS YOU HAVE NOT ANSWERED'):text.index('ASKS YOUR STANDING VERDICTS ALREADY COVER')]
        self.assertIn('Gail asked', asks)
        self.assertNotIn('Erin asked', asks)
        ruled = text[text.index('ASKS YOUR STANDING VERDICTS ALREADY COVER'):text.index('MY OPEN LOOPS')]
        self.assertIn('Erin asked', ruled)
        self.assertIn('ruled out by your verdict "refunds from Erin are not ours"', ruled)
        self.assertLess(text.index('Gail asked'), text.index('Erin asked'))

    def test_a_topic_verdict_goes_to_the_model_beside_the_asks_with_its_topic_named(self):
        """Which ask a TOPIC verdict covers is never a share of shared words (the owner, 2026-10-28): it goes to the
        brief model whole, under the asks, naming its topic, as a global rule does."""
        s = _store()
        _mail(s, 'erin@northwind.example', 'Re: Resident Refund Request Form Rejected - Unit 4',
              'Can you explain why rejected?', days=1, conv='unit4')
        put_note(s, {'Scope': 'subject', 'ScopeKey': 'resident refund request', 'Note': 'resident refunds are not ours',
                      'Active': 1, 'CreatedBy': 'owner'})
        text = digest.gather(s, 1)
        self.assertNotIn('ASKS YOUR STANDING VERDICTS ALREADY COVER', text)
        asks = text[text.index('THEIR ASKS YOU HAVE NOT ANSWERED'):text.index('MY OPEN LOOPS')]
        self.assertIn('resident refunds are not ours (about: resident refund request)', asks[asks.index('STANDING RULES'):])

    def test_a_global_verdict_goes_to_the_model_beside_the_asks_and_code_never_matches_its_words(self):
        """A word-overlap test used to decide which ask a GLOBAL rule was "about" - "refunds" met "Refund
        Request" and moved the ask out of People want, while "Payback for the resident" met nothing. Code
        no longer reads the rule's words (the owner, 2026-10-11: "everything should be ai"): every global
        rule sits right under the asks and the brief model holds each ask against it."""
        s = _store()
        _mail(s, 'erin@northwind.example', 'Re: Resident Refund Request Form Rejected - Unit 4',
              'Can you explain why rejected?', days=1, conv='unit4')
        _mail(s, 'gail@northwind.example', 'Target meeting', 'Can you confirm Thursday still holds?', days=1, conv='target')
        put_note(s, {'Scope': 'global', 'Note': 'Resident refunds are not ours', 'Active': 1, 'CreatedBy': 'owner'})
        put_note(s, {'Scope': 'global', 'Note': 'Never chase a vendor before noon', 'Active': 1, 'CreatedBy': 'owner'})
        text = digest.gather(s, 1)
        self.assertNotIn('ASKS YOUR STANDING VERDICTS ALREADY COVER', text)        # nothing moved by word overlap
        asks = text[text.index('THEIR ASKS YOU HAVE NOT ANSWERED'):text.index('MY OPEN LOOPS')]
        rules = asks[asks.index('STANDING RULES THAT APPLY EVERYWHERE'):]
        self.assertIn('Resident refunds are not ours', rules); self.assertIn('Never chase a vendor before noon', rules)
        self.assertLess(asks.index('asked'), asks.index('STANDING RULES'))         # the asks first, the rules right under them

    def test_without_a_covering_verdict_no_ruled_out_block_is_written(self):
        s = _store()
        _mail(s, 'bob@ours.com', 'Target meeting', 'Can you confirm Thursday still holds?', days=1, conv='target')
        self.assertNotIn('ASKS YOUR STANDING VERDICTS ALREADY COVER', digest.gather(s, 1))

    def test_unrelated_or_switched_off_memory_stays_out_of_the_digest(self):
        s = _store()
        _mail(s, DANA, 'Resident Refund Request - Hale, Nora',
              'The resident refund is still awaiting facility approval.', days=0, conv='refund')
        parking = put_note(s, {'Scope': 'subject', 'ScopeKey': 'parking permits',
                                'Note': 'Parking permits belong to facilities.', 'Active': 1, 'CreatedBy': 'owner'})
        retired = put_note(s, {'Scope': 'global', 'Note': 'Retired rule.', 'Active': 0, 'CreatedBy': 'owner'})
        # ...a topic note unlike the window's mail in MEANING (a stand-in embedder) is not about it
        with fake_embed.meaning({'refunds': ['refund'], 'parking': ['parking']}): text = digest.gather(s, 1)
        decided = text[text.index('WHAT THE OWNER HAS ALREADY DECIDED'):] if 'WHAT THE OWNER HAS ALREADY DECIDED' in text else ''
        self.assertNotIn('Parking permits belong', decided)
        self.assertNotIn('Retired rule', text)


@contextmanager
def _at(h, m, day=16):
    """A frozen local clock. A scheduler test that reads the wall clock only asserts what the hour
    happens to allow - these ones ran green before breakfast and skipped after it. Every stamp below
    is a literal, so the whole morning of TQ-0589 is one readable walk."""
    class Now(datetime):
        @classmethod
        def now(cls, tz=None): return cls(2026, 9, day, h, m)
    with mock.patch.object(reports, 'datetime', Now): yield


YESTERDAY, SLOT_RUN = '2026-09-15 08:00:00', '2026-09-16 08:08:00'


class OnceADayTests(unittest.TestCase):
    """A brief that lands twice in a morning is the noise that made it unreadable. The cap belongs
    to the REPORT, not to the launch - and when both a launch and a slot could serve the day, the
    SLOT wins (the owner, 2026-09-14: "we should only have the latest one")."""
    CFG = {'type': 'digest', 'daily_at': '08:00', 'on_startup': True, 'once_per_day': True}

    def test_an_early_launch_waits_for_the_slot_instead_of_pre_empting_it(self):
        """TQ-0589: opening the app at 07:07 filed a brief at 07:10, and 08:00 filed another."""
        with _at(7, 10): self.assertFalse(reports.is_due(self.CFG, YESTERDAY, startup=True))

    def test_the_slot_files_the_day_and_nothing_else_does(self):
        with _at(8, 8):  self.assertTrue(reports.is_due(self.CFG, YESTERDAY))
        with _at(9, 0):  self.assertFalse(reports.is_due(self.CFG, SLOT_RUN))
        with _at(20, 0): self.assertFalse(reports.is_due(self.CFG, SLOT_RUN, startup=True))

    def test_a_launch_after_a_missed_slot_files_at_once(self):
        """Shut all morning: 08:00 came and went unserved, so opening at 10:00 IS the brief."""
        with _at(10, 0): self.assertTrue(reports.is_due(self.CFG, YESTERDAY, startup=True))

    def test_the_daily_clock_still_fires_while_the_app_stays_open(self):
        """Left running since yesterday, nothing has served today - 08:00 is still its moment."""
        with _at(8, 0): self.assertTrue(reports.is_due(self.CFG, YESTERDAY))

    def test_a_never_run_brief_does_not_wait_a_day_for_its_slot(self):
        with _at(7, 10): self.assertTrue(reports.is_due(self.CFG, None, startup=True))

    def test_without_the_flag_every_launch_still_fires(self):
        cfg = {k: v for k, v in self.CFG.items() if k != 'once_per_day'}
        with _at(7, 10): self.assertTrue(reports.is_due(cfg, '2026-09-16 06:00:00', startup=True))

    def test_the_seeded_digest_ships_once_a_day(self):
        import json
        from tests.digest_fixture import add_digest
        cfg = json.loads(add_digest(MemoryStore())['ConfigJson'])                  # as older installs carry it
        self.assertEqual((cfg['daily_at'], cfg['on_startup'], cfg['once_per_day']), ('08:00', True, True))


class BriefConsolidatesTheAssistantTests(unittest.TestCase):
    def test_what_the_assistant_raised_rides_in_with_its_state(self):
        s = _store()
        s.upsert_idea({'key': 'idea:demo', 'kind': 'idea', 'sig': 'x', 'text': 'Chase the Q3 budget', 'action': {}}, _ago(0, 5))
        text = digest.gather(s, 1)
        block = text.split('WHAT THE ASSISTANT ALREADY RAISED', 1)[1].split("THE ASSISTANT'S NOTES", 1)[0]
        self.assertIn('Chase the Q3 budget', block); self.assertIn('(open', block)


# ── A FOLLOW-UP LINE IS A DOOR (the owner, 2026-11-26: "information without action is not worth much") ───────────────────────────────────
ALEX, ERIN = 'alex@northwind.example', 'erin@northwind.example'


def _asked(s, conv, tid=None, days=8):
    "Erin wrote; Alex answered with a question (sentjudge's stored verdict) and nothing came back. -> (her message, his)"
    theirs = s.add_message({'TaskId': tid, 'ExternalId': f'in:{conv}', 'ConversationId': conv, 'Channel': 'email', 'SourceName': ALEX,
                            'Subject': 'Ledger export access', 'FromName': 'Erin Blake', 'FromEmail': ERIN, 'SentAt': _ago(days + 1),
                            'BodyText': 'Which sites do you need?', 'Status': 'routed' if tid else 'filed', 'SenderClass': 'person'})
    mine = s.add_message({'TaskId': tid, 'ExternalId': f'out:{conv}', 'ConversationId': conv, 'Channel': 'email', 'SourceName': ALEX,
                          'Subject': 'RE: Ledger export access', 'FromName': 'Alex Doyle', 'FromEmail': ALEX, 'SentAt': _ago(days),
                          'BodyText': 'All four - can you grant it this week?', 'Status': 'context', 'Direction': 'out'})
    s.put_sent_verdict(mine, conv, True, False, '', None, 'model')
    return theirs, mine


@contextmanager
def _pressed():
    "The press's road with its last step - the kind's own starter - recorded instead of run: [(task, his line)], once the start's thread is through."
    import threading
    from taskuary import general
    began, before = [], set(threading.enumerate())
    with mock.patch.object(general, '_start_line', lambda store, tid, t, text, *a, **k: began.append((tid, text))), \
            mock.patch('taskuary.origin.keeps_him', return_value=None):
        yield began
        for th in set(threading.enumerate()) - before: th.join(5)


class FollowUpDoorTests(unittest.TestCase):
    def setUp(self):
        self.s = MemoryStore()
        self.s.set_setting('calendar_enabled', '0', 't'); self.s.set_setting('owner_email', ALEX, 't')

    def test_a_follow_up_line_carries_the_sent_message_it_waits_on(self):
        tid = self.s.create_task({'Title': 'Get the ledger export access', 'Kind': 'general', 'Status': 'done'}, 'owner')
        _, mine = _asked(self.s, 'f1', tid)
        _, bare = _asked(self.s, 'f2')                                    # a thread on no task: the door is the same
        loops = digest.gather(self.s, 1).split('MY OPEN LOOPS')[1].split('WAITING ON THE OWNER')[0]
        lines = [l for l in loops.splitlines() if l.strip().startswith('[followup]')]
        self.assertEqual(sorted(l.rsplit(' ', 1)[1] for l in lines), sorted(digest.followup_link(m) for m in (mine, bare)), loops)
        self.assertTrue(all(l.count('http') == 1 for l in lines), 'one door a line')

    def test_follow_up_on_a_closed_task_reopens_it_and_his_line_reaches_its_agent_once_with_nothing_sent(self):
        tid = self.s.create_task({'Title': 'Get the ledger export access', 'Kind': 'general', 'Status': 'done'}, 'owner')
        _, mine = _asked(self.s, 'f1', tid)
        n = len(self.s.list_messages(tid))
        with _pressed() as began:
            out = assistant.follow_up_on(self.s, mine)
        self.assertEqual(out['taskId'], tid)
        self.assertEqual(self.s.get_task(tid)['Status'], 'open', 'a closed task opens again')
        self.assertEqual(began, [(tid, 'Follow up with Erin Blake on "Ledger export access"')], 'his line, to its agent, once')
        # ...and the reply is the agent's to raise as a card: the press wrote no draft and sent nothing
        self.assertEqual(self.s._rows('SELECT ReviewId FROM review'), [])
        self.assertEqual(len(self.s.list_messages(tid)), n)

    def test_follow_up_on_a_sent_mail_with_no_task_makes_one_from_its_thread(self):
        theirs, mine = _asked(self.s, 'f2')
        with _pressed() as began:
            tid = assistant.follow_up_on(self.s, mine)['taskId']
        self.assertTrue(self.s.get_task(tid), 'the thread has a task now')
        self.assertEqual({self.s.get_message(m)['TaskId'] for m in (theirs, mine)}, {tid}, 'her word and his ask are both on it')
        self.assertEqual(began, [(tid, 'Follow up with Erin Blake on "Ledger export access"')])
        self.assertEqual(self.s._rows('SELECT ReviewId FROM review'), [])

    def test_a_message_that_is_not_his_sent_one_opens_no_door(self):
        theirs, _ = _asked(self.s, 'f1')
        with self.assertRaises(LookupError): assistant.follow_up_on(self.s, theirs)
        with self.assertRaises(LookupError): assistant.follow_up_on(self.s, 99999)


if __name__ == '__main__': unittest.main()


class PromptOrder(unittest.TestCase):
    def test_the_old_stock_prompts_still_upgrade(self):
        from taskuary import digest
        self.assertIn(digest._PROMPT_2026_09_02_MEMORY, digest.OLD_PROMPTS)
        self.assertIn(digest._PROMPT_2026_08_31_MEMORY, digest.OLD_PROMPTS)
