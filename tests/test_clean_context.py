"""Clean, complete context for triage (PW-026 to PW-030).

The model used to see a 12-line, 300-characters-a-line excerpt of the thread and the current body
cut at 1,500 characters - silently, as if that were the whole conversation - with the corporate
wrapper (external-sender banner, "Sent from my iPhone", unsubscribe footers) riding along and the
quoted copy of every earlier mail repeated inside every reply. Now one cleaner
(`triage.strip_boilerplate`) serves every connector and surface; quoted copies are dropped only when
their words are already in the assembled chain (`triage.dedupe_quoted`), so unique forwarded material
and inline answers survive; the exchange carries every message's substantive words under a
character budget and SAYS when it had to drop the oldest; and the current body is cut only under a
large budget, with the cut disclosed. Stored messages are never edited - cleaning is a triage
representation.
"""
import json, unittest

from taskuary import ingest, triage
from taskuary.store import MemoryStore

BANNER = 'This email was sent from outside of the organization. Do not click links unless you recognize the sender.\n'
HINT = "[You don't often get email from dana@vendor.example. Learn why this is important at https://aka.ms/LearnAboutSenderIdentification]\n"
SIG = '\n\nBest regards,\nDana Whitfield\nDirector of Finance\nPhone: 555-0100\n'
LEGAL = '\n\nCONFIDENTIALITY NOTICE: This message is intended solely for the addressee and may contain privileged information.'


class CleanerTests(unittest.TestCase):
    def test_a_banner_and_a_stamp_reach_the_model_and_only_the_named_wrapper_leaves_the_screen(self):
        # which text is a mail system's wrapper is the model's word (its verdict's `wrapper`), never a phrase list (2026-10-28)
        body = BANNER + HINT + 'Can you send the reconciled ledger by Friday?\n\nSent from my iPhone\n'
        self.assertEqual(triage.strip_boilerplate(body).strip(), body.strip())
        self.assertEqual(triage.strip_wrapper(body, (BANNER, HINT, 'Sent from my iPhone')), 'Can you send the reconciled ledger by Friday?')

    def test_sign_off_and_legal_footer_stay_and_the_contact_lines_go(self):
        # a sign-off word or a confidentiality sentence is not where the sender's words end - a P.S. comes after
        # one - so neither is cut on its words any more (2026-10-11); the phone line is a shape and still goes
        ask = 'Please fix the importer today, it drops the last row.'
        self.assertEqual(triage.strip_boilerplate(ask + SIG).strip(), ask + '\n\nBest regards,\nDana Whitfield\nDirector of Finance')
        self.assertIn('CONFIDENTIALITY NOTICE', triage.strip_boilerplate(ask + SIG + LEGAL))

    def test_a_phone_line_that_names_which_phone_still_goes(self):
        """Outlook writes the label after the number - "(540) 776-7588 Office" - and the contact
        pattern anchored the number to the end of the line, so the block stopped being trimmed
        one line early and the number rode onto the card (TQ-0665)."""
        body = 'Can you send me the link on the 2027 budgets?\n\nRay Colton\n(540) 776-7588 Office\nray.west@northwind.example\n'
        self.assertEqual(triage.strip_boilerplate(body).strip(), 'Can you send me the link on the 2027 budgets?\n\nRay Colton')

    def test_own_words_stop_where_the_forwarded_chain_starts(self):
        body = ('Alex,\n\nCan you send me the link on the 2027 budgets?\n\nThanks,\n\nRay Colton\nVP Marketing\n\n'
                'From: Barnes, Michael L. <m@northwind.example>\nSent: Thursday, September 17, 2026 2:07 PM\n'
                'To: Colton, Ray <b@northwind.example>\nSubject: Fw: 2027 Budgets\n\nPeter Barnes\nVice President\n')
        self.assertEqual(triage.own_words(body).strip(), 'Alex,\n\nCan you send me the link on the 2027 budgets?\n\nThanks,\n\nRay Colton\nVP Marketing')
        # a message with no chain under it is its own words, whole
        plain = 'The payroll export failed again overnight - same KeyError as last week.'
        self.assertEqual(triage.own_words(plain), plain)

    def test_a_request_about_a_notice_or_security_is_not_stripped(self):
        body = 'Notice the error at the top of the security settings page - can you fix the login before Friday?\nThe signature block on the PDF is also wrong.'
        self.assertEqual(triage.strip_boilerplate(body), body)


PRIOR = 'Hi Alex,\n\nCould you look at the export job? It failed twice this week.\n\nThanks,\nDana'


class QuotedTests(unittest.TestCase):
    def test_a_quoted_copy_of_a_retained_message_is_dropped_and_the_new_words_kept(self):
        reply = ('Yes - it failed again this morning, log attached.\n\nOn Tue, 6 Sep 2026 at 09:00, Dana <dana@vendor.example> wrote:\n'
                 + '\n'.join('> ' + l for l in PRIOR.splitlines()))
        self.assertEqual(triage.dedupe_quoted(reply, [PRIOR]).strip(), 'Yes - it failed again this morning, log attached.')

    def test_an_outlook_style_quoted_history_is_dropped_when_retained(self):
        reply = ('Approved, go ahead.\n\n-----Original Message-----\nFrom: Dana Whitfield\nSent: Tuesday, September 6, 2026 9:00 AM\n'
                 'To: Alex\nSubject: Export job\n\n' + PRIOR)
        self.assertEqual(triage.dedupe_quoted(reply, [PRIOR]).strip(), 'Approved, go ahead.')

    def test_unique_forwarded_material_is_kept(self):
        fwd = ('FYI - see what the vendor said below.\n\n---------- Forwarded message ---------\nFrom: Vendor <ops@vendor.example>\n\n'
               'Your contract renews on 1 October at the new rate unless cancelled in writing.')
        out = triage.dedupe_quoted(fwd, [PRIOR])
        self.assertIn('renews on 1 October', out); self.assertIn('see what the vendor said', out)

    def test_mixed_outlook_block_keeps_new_instructions_and_their_known_context(self):
        prior = 'The old export failed last week.'
        reply = ('Please read this update.\n\n-----Original Message-----\n'
                 'From: Dana Whitfield\nSent: Sunday, September 6, 2026 9:00 AM\n'
                 'Subject: Export cleanup\n\nThe old export failed last week.\n'
                 'New requirement: preserve the audit log before deleting the database.')

        out = triage.dedupe_quoted(reply, [prior])

        self.assertIn('Please read this update.', out)
        self.assertIn(prior, out)
        self.assertIn('New requirement: preserve the audit log before deleting the database.', out)

    def test_mixed_quote_prefixed_block_is_kept_as_one_unit(self):
        prior = 'The old export failed last week.'
        reply = ('Please read this update.\n\n'
                 '> The old export failed last week.\n'
                 '> New requirement: preserve the audit log before deleting the database.')

        out = triage.dedupe_quoted(reply, [prior])

        self.assertIn(prior, out)
        self.assertIn('New requirement: preserve the audit log before deleting the database.', out)

    def test_changed_comparison_operator_is_not_deduped_as_the_old_instruction(self):
        prior = 'Approve only when x >= 3.'
        correction = '> Approve only when x <= 3.'

        out = triage.dedupe_quoted(correction, [prior])

        self.assertEqual(out, 'Approve only when x <= 3.')

    def test_changed_path_case_is_not_deduped_as_the_old_identifier(self):
        prior = 'Use /Data/Export.csv.'
        correction = '> Use /data/export.csv.'

        out = triage.dedupe_quoted(correction, [prior])

        self.assertEqual(out, 'Use /data/export.csv.')

    def test_inline_answers_survive_and_the_quoted_questions_they_answer_do_not_repeat(self):
        questions = 'Two things:\n1. Which environment failed?\n2. Do you need the old export kept?'
        reply = '> 1. Which environment failed?\nProduction, both nights.\n> 2. Do you need the old export kept?\nNo, overwrite it.'
        out = triage.dedupe_quoted(reply, [questions])
        self.assertEqual([l for l in out.splitlines() if l.strip()], ['Production, both nights.', 'No, overwrite it.'])

    def test_a_quote_of_something_not_in_the_chain_is_kept(self):
        reply = 'Agreed.\n\nOn Mon, Alex wrote:\n> Let us move the release to Thursday.'
        self.assertIn('move the release to Thursday', triage.dedupe_quoted(reply, [PRIOR]))


class ExchangeBudgetTests(unittest.TestCase):
    def chain(self, s, n, words=40, conv='AAQk-long'):
        mids = []
        for i in range(n):
            mids.append(s.add_message({'ExternalId': f'x{i}', 'ConversationId': conv, 'Channel': 'email', 'Subject': 'Export job',
                                       'FromName': f'Sender {i}', 'FromEmail': f's{i}@vendor.example',
                                       'BodyText': f'message {i}: ' + ' '.join(f'word{i}_{k}' for k in range(words)) + SIG + LEGAL,
                                       'SentAt': f'2026-09-06 {8 + i // 60:02d}:{i % 60:02d}:00', 'Status': 'filed'}))
        return mids

    def test_every_message_of_a_long_chain_reaches_the_model_when_the_budget_allows(self):
        s = MemoryStore(); self.chain(s, 20)
        lines = ingest.exchange_lines(s, {'conversation_id': 'AAQk-long', 'subject': 'Re: Export job', 'sent_at': '2026-09-06 12:00:00'})
        self.assertEqual(len(lines), 20)
        self.assertIn('message 0:', lines[0]); self.assertIn('message 19:', lines[-1])

    def test_substantive_words_beyond_the_old_300_character_cut_survive(self):
        s = MemoryStore(); self.chain(s, 1, words=300)                       # about 2,400 characters of substance
        lines = ingest.exchange_lines(s, {'conversation_id': 'AAQk-long', 'subject': 'Re: Export job', 'sent_at': '2026-09-06 12:00:00'})
        self.assertIn('word0_299', lines[0])

    def test_over_budget_the_oldest_go_first_and_the_cut_is_disclosed(self):
        s = MemoryStore(); self.chain(s, 20)
        lines = ingest.exchange_lines(s, {'conversation_id': 'AAQk-long', 'subject': 'Re: Export job', 'sent_at': '2026-09-06 12:00:00'}, budget=1500)
        self.assertTrue(lines[0].startswith('…'), lines[0])
        self.assertRegex(lines[0], r'(\d+) earlier message')
        self.assertIn('message 19:', lines[-1])
        self.assertLessEqual(sum(len(l) for l in lines[1:]), 1500)

    def test_quoted_copies_are_not_repeated_across_the_chain(self):
        s = MemoryStore()
        first = 'Could you look at the export job? It failed twice this week.'
        s.add_message({'ExternalId': 'a', 'ConversationId': 'q', 'Channel': 'email', 'Subject': 'Export', 'FromName': 'Dana', 'FromEmail': 'd@v.example',
                       'BodyText': first, 'SentAt': '2026-09-06 09:00:00', 'Status': 'filed'})
        quoted = 'Yes, twice.\n\nOn Tue, Dana wrote:\n> Could you look at the export job? It failed twice this week.'
        s.add_message({'ExternalId': 'b', 'ConversationId': 'q', 'Channel': 'email', 'Subject': 'Re: Export', 'FromName': 'Alex', 'FromEmail': 'me@ours.example',
                       'BodyText': quoted, 'SentAt': '2026-09-06 09:30:00', 'Status': 'context'})
        lines = ingest.exchange_lines(s, {'conversation_id': 'q', 'subject': 'Re: Export', 'sent_at': '2026-09-06 10:00:00'})
        self.assertEqual(sum('failed twice this week' in l for l in lines), 1)
        self.assertEqual(s.get_message(2)['BodyText'], quoted)                 # stored history untouched


class PayloadTests(unittest.TestCase):
    def test_the_model_sees_the_clean_body_whole_and_no_forced_verdict(self):
        seen = {}
        def llm(sys_, usr_, **k): seen['sys'], seen['usr'] = sys_, json.loads(usr_); return '{"intent": "task", "kind": "general", "why": "x"}'
        body = BANNER + 'Please review the attached ' + ' '.join(f'item{k}' for k in range(600)) + ' and confirm by Friday.' + SIG + LEGAL
        notes = ['2026-08-25: "Export" - NOT OURS: x', '2026-08-26: "Export" - NOT OURS: y']
        triage.classify_intent({'from_email': 'd@v.example', 'subject': 'Re: Export', 'body': body}, llm=llm, notes=notes)
        self.assertIn('item599', seen['usr']['body']); self.assertIn('confirm by Friday', seen['usr']['body'])
        self.assertIn('outside of the organization', seen['usr']['body'])        # the model reads past a banner itself
        self.assertNotIn('body_truncated', seen['usr'])

    def test_a_body_past_the_budget_is_cut_with_the_cut_disclosed(self):
        seen = {}
        def llm(sys_, usr_, **k): seen['usr'] = json.loads(usr_); return '{"intent": "fyi", "why": "x"}'
        body = 'Please read: ' + ' '.join(f'w{k}' for k in range(5000))
        triage.classify_intent({'from_email': 'd@v.example', 'subject': 's', 'body': body}, llm=llm)
        self.assertTrue(seen['usr'].get('body_truncated'))
        self.assertLessEqual(len(seen['usr']['body']), triage.BODY_BUDGET + 100)


class IncrementalKnownTests(unittest.TestCase):
    """exchange_lines walks a chain with ONE set of already-said lines, grown a body at a time. It
    must reach exactly what rebuilding that set from every prior body per message reached - the
    quadratic rebuild cost 241,491 regex calls to keep 10 lines of a 200-message thread."""

    NL = chr(10)
    CHAIN = [
        NL.join(['Can we move the release to Thursday?', 'The QA run is still going.']),
        NL.join(['Thursday works for me.', '', '> Can we move the release to Thursday?', '> The QA run is still going.']),
        NL.join(['Approved - Thursday it is.', '', 'On Tue, Sep 16, 2026, Ray wrote:', '> Thursday works for me.',
                 '> > Can we move the release to Thursday?']),
        NL.join(['One more thing: the changelog is not updated yet.', '> Approved - Thursday it is.']),
        NL.join(['Done, changelog pushed.', '', '> One more thing: the changelog is not updated yet.', '> > Approved - Thursday it is.']),
    ]

    def test_growing_the_set_matches_rebuilding_it_every_time(self):
        rebuilt, grown, priors, known = [], [], [], set()
        for body in self.CHAIN:
            rebuilt.append(triage.dedupe_quoted(body, priors))          # the old road: priors -> set, per call
            grown.append(triage.dedupe_quoted(body, (), known=known))   # the new road: one set, extended
            priors.append(body)
            known |= triage.known_lines((body,))
        self.assertEqual(grown, rebuilt)
        self.assertNotEqual(rebuilt[1], self.CHAIN[1], 'the fixture must actually exercise a quote drop')

    def test_a_caller_passing_no_set_is_unchanged(self):
        """extract_ask and every test above pass `priors` alone; that road builds the set itself."""
        self.assertEqual(triage.dedupe_quoted(self.CHAIN[1], [self.CHAIN[0]]),
                         triage.dedupe_quoted(self.CHAIN[1], (), known=triage.known_lines([self.CHAIN[0]])))


if __name__ == '__main__':
    unittest.main()


class TriageRoutesOnlyTests(unittest.TestCase):
    """TRIAGE ROUTES, AND NOTHING ELSE (the redesign, 2026-11-23): an arriving mail is placed - its thread's task, who sent it, work or fyi - and
    its agent reads the message itself. A reading triage made ("no attached data", a summary, to-dos) once reached the agent as fact."""
    OLD = {'intent': 'task', 'kind': 'general', 'why': 'TRIAGE-WHY the sheet has no attached data', 'title': 'Reconcile the October ledger',
           'summary': 'TRIAGE-SUMMARY Dana wants nothing attached checked', 'checklist': ['TRIAGE-TODO check nothing'],
           'difficulty': 'quick', 'sure': True, 'offer': 'TRIAGE-OFFER I can do it', 'sender_class': 'person'}

    def mail(self, s, **kw):
        return {'external_id': kw.pop('xid', 'm1'), 'conversation_id': 'conv-ledger', 'channel': 'email', 'direction': 'in',
                'from_email': 'dana@vendor.example', 'from_name': 'Dana Whitfield', 'to': ['alex@northwind.example'],
                'subject': 'October ledger', 'body': kw.pop('body', 'Hi Alex, the October ledger is attached - can you reconcile it by Friday?'),
                'sent_at': '2026-11-23 09:00:00', **kw}

    def test_a_verdict_that_still_writes_readings_puts_none_of_them_on_the_task(self):
        from unittest import mock
        s = MemoryStore(); s.set_setting('owner_email', 'alex@northwind.example', 'owner')
        with mock.patch.object(ingest, 'judge', return_value=(dict(self.OLD), {})), mock.patch.object(ingest, '_spawn'):
            tid = ingest.ingest_message(s, self.mail(s), llm=lambda *a, **k: '')['task_id']
        t = s.get_task(tid)
        self.assertEqual(t['Title'], 'Reconcile the October ledger')                       # the row's name is triage's
        self.assertNotIn('TRIAGE', t.get('Summary') or ''); self.assertEqual(s.task_checklist(tid), [])
        self.assertEqual(s.task_judged(tid).get('Difficulty'), 'quick')   # ...but its level, which picks his AI for it (Settings > AI routing)

    def test_a_mail_on_its_threads_task_joins_it_and_triage_writes_nothing_on_it(self):
        from unittest import mock
        s = MemoryStore(); s.set_setting('owner_email', 'alex@northwind.example', 'owner')
        with mock.patch.object(ingest, 'judge', return_value=(dict(self.OLD), {})), mock.patch.object(ingest, '_spawn'):
            tid = ingest.ingest_message(s, self.mail(s), llm=lambda *a, **k: '')['task_id']
        later = {**self.OLD, 'checklist': ['TRIAGE-TODO a second box'], 'reword': [{'n': 1, 'text': 'TRIAGE-TODO reworded'}]}
        with mock.patch.object(ingest, 'judge', return_value=(later, {})), mock.patch.object(ingest, '_spawn'):
            out = ingest.ingest_message(s, self.mail(s, xid='m2', subject='RE: October ledger', body='One more line: the Payworth refund is in it too.'),
                                        llm=lambda *a, **k: '')
        self.assertEqual(out['task_id'], tid); self.assertEqual(len(s.list_messages(tid)), 2)
        self.assertEqual(s.task_checklist(tid), [])

    def test_his_newest_line_is_the_turns_ask_over_the_colleagues_request_and_taskuarys_words_after_it(self):
        """The owner's live task, 2026-12-09 (invented people): a colleague asked him for credentials, he told the agent to find them, then
        typed something else; Taskuary's word of a set-aside card came after his line - and stood as the turn's words, his line one line of
        the conversation. His newest line no answer followed is the ask; the request stays as material, Taskuary's words as conversation."""
        from unittest import mock
        from taskuary import general
        s = MemoryStore(); s.set_setting('owner_email', 'alex@northwind.example', 'owner')
        s.remember_trust('', 'dana@vendor.example', 'in your Sent Items')
        with mock.patch.object(ingest, 'judge', return_value=(dict(self.OLD), {})), mock.patch.object(ingest, '_spawn'):
            tid = ingest.ingest_message(s, self.mail(s), llm=lambda *a, **k: '')['task_id']
        s.add_comment(tid, 'owner', general.USER_TYPE, 'find the ledger in northwind/ledger please')
        s.add_comment(tid, 'agent', general.ASSISTANT_TYPE, 'Found it. I drafted a reply to Dana.')
        s.add_comment(tid, 'owner', general.USER_TYPE, 'put the totals in the chat')
        s.add_comment(tid, general.BRIEF_ACTOR, general.USER_TYPE, 'The reply card to Dana was set aside.')
        user = general.prompt_parts(s, tid, turn=True)[2]
        material, _, ask = user.partition("THE OWNER'S ASK")
        self.assertEqual(ask.split(':', 1)[1].strip(), 'put the totals in the chat')
        self.assertIn('can you reconcile it by Friday?', material)
        self.assertIn('The reply card to Dana was set aside.', material)
        self.assertEqual(user.count('put the totals in the chat'), 1)

    def test_the_agents_first_turn_carries_the_message_and_no_triage_reading(self):
        from unittest import mock
        from taskuary import general
        s = MemoryStore(); s.set_setting('owner_email', 'alex@northwind.example', 'owner')
        s.remember_trust('', 'dana@vendor.example', 'in your Sent Items')         # ...someone he writes to: a held line reaches no agent (origin.withheld)
        with mock.patch.object(ingest, 'judge', return_value=(dict(self.OLD), {})), mock.patch.object(ingest, '_spawn'):
            tid = ingest.ingest_message(s, self.mail(s), llm=lambda *a, **k: '')['task_id']
        system, late, user = general.prompt_parts(s, tid)
        # ...a sender he has not trusted yet: the material rides in the stranger's file the turn points at - read whole, it is the agent's too
        import re
        from pathlib import Path
        if (f := re.search(r'in (\S+\.stranger\.md)', user)): user += Path(f.group(1)).read_text(encoding='utf-8')
        said = '\n'.join([system, *late, user])
        self.assertIn('the October ledger is attached - can you reconcile it by Friday?', user)
        for w in ('TRIAGE-WHY', 'TRIAGE-SUMMARY', 'TRIAGE-TODO', 'TRIAGE-OFFER', 'triage called it', 'beside the ask'): self.assertNotIn(w, said, w)
