"""Setup asks a few short questions for SOUL.md and JOB.md, filled from the mail where it can, and ends in a finish the owner
presses (the owner, 2026-10-15: "we need survey like a few short question on setup screen to fill out soul.md and job.md (though you
can generate as much as possible from history) ... we only have repo's in the soul.md not what other corporate system connectors
they have for non technical people ... forgot to ask for their name ... we should be able to dismiss the walk through and then the
morning digest screen will show up")."""
import json, unittest
from datetime import datetime
from unittest import mock

import pytest

from taskuary import firstrun, histgen
from taskuary.store import MemoryStore
from tests.waiting import until, stays

ANSWERS = {'name': 'Alex Doyle', 'org': 'Northwind', 'role': 'Finance systems lead', 'systems': ['Workday', 'Salesforce', 'Payworth']}
LEARNED = ('### What my job is\n- I run the finance systems the month-end close depends on.\n'
           '### Who I work with\n- Erin Blake writes most about the close.')
STYLE_GUIDE = ('### Greeting & sign-off\n- I open with "Hi" and the first name, and sign off "Best, {{owner_first}}".\n'
               '### Tone & length\n- Two or three sentences, the answer first.')


def learned(s, body=LEARNED):
    """JOB.md as Generate from history leaves it - the marked block after the template's own section."""
    from taskuary import histgen
    s.save_doc('job', histgen._splice(s.get_doc('job') or '## The job\n', f'_generated 2026-10-16 08:00 — 9 messages_\n\n{body}',
                                      histgen.TITLES['job']), 'histgen')


def mailboxes(s, *boxes):
    """Mailboxes connected the way setup connects them: the card switched on, its address a source on that card."""
    for typ, addr in boxes:
        cid = s.get_connector_by_type(typ)['ConnectorId']
        s.save_connector({'ConnectorId': cid, 'Active': 1}, 't')
        s.save_source({'Channel': 'email', 'Address': addr, 'Active': 1, 'ConnectorId': cid}, 't')
    return s


# the drafts wait for the first read of the mail (firstrun._await_first_read); these tests' mailboxes are never read, so it is in - but
# for the tests of that wait itself
@pytest.fixture(autouse=True)
def _first_read_in(request, monkeypatch):
    if 'first_read' not in request.node.name: monkeypatch.setattr(firstrun, 'first_read_done', lambda store: True)


class AboutTests(unittest.TestCase):
    """ONE QUESTION A SCREEN, AND THE JOB READ OUT OF THE MAIL (the owner, 2026-10-16: "about your work is too much on one screen ...
    wait for email to read through all of them then let them fill out name/org/name of role/ then what they are responsible or job
    description should be prefilled using ai from their email and ask them if it's good description")."""
    def test_the_answers_land_where_they_are_read_and_the_name_everywhere(self):
        s = MemoryStore(); learned(s)
        firstrun.save_about(s, ANSWERS)
        soul, job = s.get_doc('soul'), s.get_doc('job')
        self.assertIn('## Systems I work in', soul)
        for x in ('Workday', 'Salesforce', 'Payworth'): self.assertIn(f'- {x}', soul)
        self.assertLess(soul.index('## Systems I work in'), soul.index('## Connected systems'))
        self.assertIn('Finance systems lead', job); self.assertIn('Northwind', job)
        self.assertIn('I run the finance systems', job)                             # the learned job, kept as it was
        self.assertEqual(s.owner()['owner'], 'Alex Doyle')
        self.assertEqual((s.get_setting('owner_company'), s.get_setting('owner_title')), ('Northwind', 'Finance systems lead'))
        self.assertTrue(firstrun.state(s)['about_done'])

    def test_the_job_as_the_owner_corrected_it_replaces_the_learned_one(self):
        s = MemoryStore(); learned(s)
        firstrun.save_about(s, {**ANSWERS, 'job': '### What my job is\n- I own payroll and vendor payments, end to end.'})
        job = s.get_doc('job')
        self.assertIn('I own payroll and vendor payments', job); self.assertNotIn('month-end close depends on', job)
        self.assertEqual(job.count('<!-- fromhistory:start -->'), 1)
        self.assertEqual(firstrun.learned_job(s), '### What my job is\n- I own payroll and vendor payments, end to end.')

    def test_the_signature_checked_at_setup_is_the_one_saved(self):
        s = MemoryStore()
        sig = 'Best,\nAlex Doyle\nNorthwind'
        firstrun.save_about(s, {**ANSWERS, 'signature': sig})
        self.assertEqual(s.get_setting('email_signature'), sig)
        self.assertEqual(firstrun.about(s)['signature'], sig)
        firstrun.save_about(s, ANSWERS)                                                   # not asked: left as it was
        self.assertEqual(s.get_setting('email_signature'), sig)

    def test_saving_again_replaces_the_answers_and_keeps_the_owners_own_lines(self):
        s = MemoryStore()
        firstrun.save_about(s, ANSWERS)
        s.save_doc('soul', s.get_doc('soul') + '\n## My notes\n- Never wire money on a Friday.\n', 'owner')
        firstrun.save_about(s, {**ANSWERS, 'systems': ['ADP']})
        soul = s.get_doc('soul')
        self.assertIn('- ADP', soul); self.assertNotIn('- Workday', soul); self.assertEqual(soul.count('## Systems I work in'), 1)
        self.assertIn('Never wire money on a Friday.', soul)
        self.assertEqual(firstrun.about(s)['systems'], ['ADP'])

    def test_the_prefill_reads_signatures_names_and_bodies_not_only_subjects(self):
        """Read off counts and subject lines alone, the role came back "exact job title not shown in the mail" and the people as
        bare addresses, while every signature said the title (a fresh-install walk, 2026-10-16)."""
        s = MemoryStore()
        s.set_setting('owner_email', 'alex@northwind.example', 'owner')
        msgs = [{'FromEmail': 'erin@northwind.example', 'FromName': 'Erin Blake', 'Subject': 'Month-end close', 'Status': 'routed',
                 'BodyText': 'Can you sign off the AP accruals in Workday by Thursday?', 'SentAt': '2026-10-15 09:00:00'}]
        sent = [{'subject': 'Re: close', 'receivedDateTime': '2026-10-14T10:00:00Z',
                 'body': {'content': 'Hi Erin,\n\nSigned off.\n\nBest,\nAlex Doyle\nFinance Systems Lead | Northwind'}}]
        def brain(system, user, **kw):
            brain.user = user
            return json.dumps({'name': 'Alex Doyle', 'org': 'Northwind', 'role': 'Finance Systems Lead', 'systems': ['Workday']})
        with mock.patch('taskuary.histgen.sent_mail', return_value=(sent, [], 1, 'IMAP')), \
             mock.patch('taskuary.histgen._db_window', return_value=msgs), mock.patch('taskuary.llm.build_llm', return_value=brain):
            out = firstrun.suggest_about(s)
        self.assertEqual(out, {'name': 'Alex Doyle', 'org': 'Northwind', 'role': 'Finance Systems Lead', 'systems': ['Workday'],
                               'signature': ''})                     # one sent mail is no shared ending (test_signature_learn)
        for seen in ('alex@northwind.example', 'Finance Systems Lead | Northwind', 'Erin Blake', 'sign off the AP accruals'):
            self.assertIn(seen, brain.user)

    def test_the_systems_are_read_off_three_months_of_who_writes_not_the_last_few_mails(self):
        """On a real mailbox the forty newest mails were alerts and the systems came back as "SFTP" and "SharePoint" (the owner,
        2026-10-16: "the softwares mentioned in my emails were not accurate"). The model is shown which vendors write in and how
        often, across the whole window, and told a protocol or a file share is not a system."""
        s = MemoryStore()
        s.set_setting('owner_email', 'alex@northwind.example', 'owner')
        msgs = [{'FromEmail': f'noreply@payworth.example', 'FromName': 'Payworth', 'Subject': f'Payroll import {i} failed', 'Status': 'routed',
                 'BodyText': 'The import failed.', 'SentAt': '2026-09-01 09:00:00'} for i in range(12)]
        msgs += [{'FromEmail': 'erin@northwind.example', 'FromName': 'Erin Blake', 'Subject': 'SFTP folder for the bank file', 'Status': 'routed',
                  'BodyText': 'Can you open the SFTP folder?', 'SentAt': '2026-10-15 09:00:00'}]
        def brain(system, user, **kw):
            brain.system, brain.user = system, user
            return json.dumps({'name': '', 'org': '', 'role': '', 'systems': ['Payworth']})
        with mock.patch('taskuary.histgen.sent_mail', return_value=([], [], 0, 'IMAP')), \
             mock.patch('taskuary.histgen._db_window', return_value=msgs), mock.patch('taskuary.llm.build_llm', return_value=brain):
            out = firstrun.suggest_about(s)
        self.assertEqual(out['systems'], ['Payworth'])
        self.assertIn('payworth.example: 12 mails', brain.user)                       # who writes in, counted over the window
        self.assertNotIn('northwind.example: ', brain.user.split('WHO WRITES IN')[1].split('\n\n')[0])   # the owner's own domain is not a vendor

    def test_long_sent_mail_never_pushes_the_vendors_out_of_what_the_model_reads(self):
        """A real mailbox's sent-mail endings ran to 39K characters and the one 16K cut came after them: the model never saw who
        writes in, and named the one product the owner's own mail complained about (2026-10-16)."""
        s = MemoryStore()
        s.set_setting('owner_email', 'alex@northwind.example', 'owner')
        sent = [{'subject': 'Re: x', 'body': {'content': ('x' * 1500 + '\n') * 8 + 'Best,\nAlex Doyle'}} for _ in range(12)]
        msgs = [{'FromEmail': 'noreply@payworth.example', 'FromName': 'Payworth', 'Subject': 'Payroll import failed', 'Status': 'routed',
                 'BodyText': 'y' * 3000, 'SentAt': '2026-09-01 09:00:00'} for _ in range(60)]
        def brain(system, user, **kw):
            brain.user = user
            return json.dumps({'name': 'Alex Doyle', 'org': '', 'role': '', 'systems': []})
        with mock.patch('taskuary.histgen.sent_mail', return_value=(sent, [], 1, 'IMAP')), \
             mock.patch('taskuary.histgen._db_window', return_value=msgs), mock.patch('taskuary.llm.build_llm', return_value=brain):
            firstrun.suggest_about(s)
        self.assertIn('payworth.example: 60 mails', brain.user)
        self.assertIn('Alex Doyle', brain.user)                                       # the signature itself survives the cut
        self.assertLess(len(brain.user), 20000)

    def test_a_suggestion_that_fails_says_why_and_the_form_still_works(self):
        s = MemoryStore()
        with mock.patch('taskuary.histgen.sent_mail', side_effect=RuntimeError('no mail history yet')):
            out = firstrun.suggest_about(s)
        self.assertIn('no mail history yet', out['error'])

    def test_the_job_is_written_from_the_mail_once_the_role_is_known_and_its_state_is_said(self):
        s = MemoryStore()
        self.assertEqual(firstrun.job_state(s)['state'], 'none')
        names = []
        def gen(store, name, days=90, **kw):
            names.append(name)
            if name == 'job': learned(store)
        with mock.patch('taskuary.histgen.generate', side_effect=gen):
            firstrun.learn(s, {'name': 'Alex Doyle', 'org': 'Northwind', 'role': 'Finance systems lead'}, wait=True)
        self.assertEqual(names, ['job', 'style', 'soul'])                    # every draft, in order: who you are reads the job
        self.assertEqual((s.owner()['owner'], s.get_setting('owner_company')), ('Alex Doyle', 'Northwind'))
        st = firstrun.job_state(s)
        self.assertEqual(st['state'], 'ready'); self.assertTrue(st['text'].startswith('### What my job is')); self.assertNotIn('_generated', st['text'])

    def test_a_job_that_cannot_be_written_says_why(self):
        s = MemoryStore()
        with mock.patch('taskuary.histgen.generate', side_effect=RuntimeError('no mail history to learn the job from')):
            firstrun.learn(s, {'name': 'Alex Doyle', 'org': '', 'role': ''}, wait=True)
        st = firstrun.job_state(s)
        self.assertEqual(st['state'], 'failed'); self.assertIn('no mail history', st['why'])

    # IS THIS YOU? (the owner, 2026-12-24): one page of what the mail says, read behind it, his to correct
    MAIL = {'name': 'Alex Doyle', 'org': 'Northwind', 'role': 'Finance systems lead', 'signature': 'Alex Doyle', 'systems': ['Workday']}

    def read(self, s, ans=None, says=None, failed=()):
        "The page opened, and its read seen through: (what it answered at once, what it says after, the drafts written)."
        import threading
        wrote, shown = [], threading.Event()
        def mail(st): shown.wait(5); return dict(says or self.MAIL)
        def write(name):
            wrote.append(name)
            if name in failed: raise RuntimeError('the AI is down')
            if name != 'workstreams': histgen.put_learned(s, name, f'_generated now_\n\n- {name}', 'histgen')
        with mock.patch.object(firstrun, 'suggest_about', side_effect=mail) as asked, \
             mock.patch.object(firstrun, '_propose', side_effect=lambda st: write('workstreams')), mock.patch('taskuary.histgen.generate', side_effect=lambda st, name, days=90, **kw: write(name)):
            first = firstrun.read_me(s, ans); shown.set()
            over = lambda: firstrun._reading(s)['state'] != 'running' and firstrun._drafts(s)['_on'] == 0 and all(d['state'] != 'running' for d in firstrun.drafts(s).values())
            self.assertTrue(until(over, 5) and stays(over, .1))
        return first, firstrun.about(s), wrote, asked.call_count

    def test_the_page_is_filled_in_from_the_mail_and_the_mail_is_never_written_down_as_his_answer(self):
        s = MemoryStore()
        first, a, wrote, asked = self.read(s)
        self.assertEqual(first['reading']['state'], 'running', 'the page is there at once')
        self.assertEqual({k: a[k] for k in self.MAIL}, self.MAIL); self.assertEqual(sorted(wrote), sorted(firstrun.DRAFTS))
        self.assertEqual((s.owner()['owner'] == 'Alex Doyle', s.get_setting('owner_title'), s.get_setting('email_signature')), (False, None, ''))
        self.assertIn('Finance systems lead', histgen.owner_block(s), 'the drafts are written knowing it')
        self.assertFalse(firstrun.state(s)['about_done'])
        # ...his press on Looks right is what makes it his
        firstrun.save_about(s, {k: a[k] for k in self.MAIL})
        self.assertEqual((s.owner()['owner'], s.get_setting('owner_title'), s.get_setting('email_signature')), ('Alex Doyle', 'Finance systems lead', 'Alex Doyle'))
        self.assertEqual(firstrun.guess(s), {})

    def test_opened_again_the_page_reads_nothing_twice(self):
        """Left for his tasks and come back to, or the app restarted: what was read is shown, and only a draft that is missing is written."""
        s = MemoryStore()
        self.read(s)
        self.assertEqual(self.read(s)[2:], ([], 0))
        firstrun._JOB.pop(s); wrote = self.read(s)[2:]
        self.assertEqual(wrote, (['workstreams'], 0), 'a restart: the one draft with nothing kept, and the mail not asked who he is again')
        firstrun.save_about(s, self.MAIL); firstrun._JOB.pop(s)
        self.assertEqual(self.read(s)[2:], ([], 0), 'answered: never read again by itself')

    def test_what_he_typed_is_his_whatever_the_mail_says_after(self):
        s = MemoryStore()
        self.read(s, {'role': 'Payroll lead', 'signature': '', 'systems': ['ADP']})
        a = firstrun.about(s)
        self.assertEqual((a['role'], a['signature'], a['systems'], a['name']), ('Payroll lead', '', ['ADP'], 'Alex Doyle'))

    def test_a_box_he_emptied_stays_empty(self):
        s = MemoryStore()
        self.read(s)
        firstrun.read_me(s, {'org': '', 'name': '', 'systems': []}); a = firstrun.about(s)
        self.assertEqual((a['org'], a['name'], a['systems'], a['role']), ('', '', [], 'Finance systems lead'))
        firstrun.read_me(s, {'role': 'Payroll lead'}); a = firstrun.save_about(s, {**self.MAIL, 'role': '', 'org': ''})
        self.assertEqual((a['role'], a['org'], s.get_setting('owner_title')), ('', '', ''))

    def test_a_read_that_failed_is_asked_again_as_the_page_opens_and_one_never_looks_over_before_its_drafts_are_under_way(self):
        s = MemoryStore()
        self.read(s, says={'error': 'no mail read yet'}, failed=('job', 'style'))
        _, a, wrote, asked = self.read(s)
        self.assertEqual((a['reading']['state'], a['role'], asked, sorted(wrote)), ('ready', 'Finance systems lead', 1, ['job', 'style']))
        t, quiet = MemoryStore(), []
        with mock.patch.object(firstrun, 'learn', side_effect=lambda st, ans, docs=(), **kw: quiet.append(firstrun._reading(st)['state'])), mock.patch.object(firstrun, 'suggest_about', return_value=dict(self.MAIL)):
            firstrun.read_me(t); self.assertTrue(until(lambda: firstrun._reading(t)['state'] == 'ready', 5))
        self.assertEqual(quiet, ['running'])

    def test_generated_drafts_can_be_cleared_on_leaving_setup_and_on_confirmation(self):
        s = MemoryStore()
        self.read(s)
        for name in ('style', 'soul'):
            with self.subTest(name=name):
                firstrun.accept(s, name, '')
                self.assertEqual(firstrun.job_state(s, name), {'state': 'ready', 'why': '', 'text': ''})
                self.assertIn(firstrun.HIS, s.get_doc(name))
        firstrun._JOB.pop(s)
        self.assertFalse({'style', 'soul'}.intersection(self.read(s)[2]), 'empty answers survive a reopen')
        original = firstrun.learned_job(s)
        self.assertTrue(original)
        firstrun.save_about(s, ANSWERS)
        self.assertEqual(firstrun.learned_job(s), original, 'omitting a draft preserves it')
        firstrun.save_about(s, {**ANSWERS, 'job': ''})
        self.assertEqual(firstrun.job_state(s), {'state': 'ready', 'why': '', 'text': ''})
        self.assertIn(firstrun.HIS, s.get_doc('job'))

    def test_in_flight_generation_cannot_write_over_owner_edits_including_a_clear(self):
        import threading
        generated = '- The mail suggested a detailed writing style. ' * 4
        for answer in ('- my own words', ''):
            with self.subTest(answer=answer):
                s, started, go = MemoryStore(), threading.Event(), threading.Event()
                histgen.put_learned(s, 'style', '_generated earlier_\n\n- Old text', 'histgen')
                def generate(*args):
                    started.set()
                    if not go.wait(5): raise RuntimeError('fixture did not release the generator')
                    return generated, 'fixture mail', []
                with mock.patch.dict(histgen.GENERATORS, {'style': generate}), mock.patch('taskuary.llm.build_llm', return_value=object()), \
                     mock.patch.object(histgen, 'put_learned', wraps=histgen.put_learned) as put:
                    firstrun.learn(s, {}, docs=('style',))
                    self.assertTrue(started.wait(5))
                    firstrun.accept(s, 'style', answer)
                    go.set()
                    self.assertTrue(until(lambda: firstrun._drafts(s)['_on'] == 0, 5))
                    put.assert_called_once()
                    self.assertEqual(firstrun.learned_job(s, 'style'), answer)
                    firstrun.learn(s, {}, wait=True, docs=('style',), replace_edits=False)
                    put.assert_called_once()
                    firstrun.learn(s, {}, wait=True, docs=('style',))
                    self.assertEqual(firstrun.learned_job(s, 'style'), generated.strip())

    def test_his_name_confirmed_changes_no_draft_and_the_page_shows_names_not_tokens(self):
        """The name read off alex@ is "Alex": confirmed as Alex Doyle, a sign-off "Best, Alex" turned into "Best, Alex Doyle", and a job he never touched
        was marked corrected by him. The style guide's own {{owner_first}} stood on the page as it is written."""
        s = MemoryStore(); s.set_setting('owner_name', 'Alex', 'owner')
        histgen.put_learned(s, 'style', '_generated now_\n\n- I sign off "Best, {{owner_first}}" or "Alex"', 'histgen')
        histgen.put_learned(s, 'job', '_generated now_\n\n- Alex runs the close', 'histgen')
        d = firstrun.drafts(s)
        self.assertEqual(d['style']['text'], '- I sign off "Best, Alex" or "Alex"')
        firstrun.save_about(s, {**ANSWERS, 'job': d['job']['text']})
        self.assertEqual((firstrun.learned_job(s, 'style'), firstrun.learned_job(s)), ('- I sign off "Best, Alex" or "Alex"', '- Alex runs the close'))
        self.assertNotIn(firstrun.HIS, s.get_doc('job')); self.assertEqual(s.owner()['owner'], 'Alex Doyle')

    def test_another_source_is_read_too_and_a_draft_he_corrected_stays_his(self):
        s = MemoryStore()
        self.read(s)
        firstrun.accept(s, 'style', '- short, and to the point')
        with mock.patch.object(firstrun, 'sources', return_value=[{'address': 'alex@northwind.example'}]):
            _, a, wrote, asked = self.read(s, says={**self.MAIL, 'role': 'Finance lead'})
            self.assertEqual((sorted(wrote), asked, a['role']), (['job', 'soul', 'workstreams'], 1, 'Finance lead'))
            firstrun._JOB.pop(s); self.assertEqual(self.read(s)[3], 0, 'read once, a restart since or not')
        self.assertEqual(self.read(s)[2:], ([], 0), 'a source taken away is nothing new to read')
        self.assertIn('short, and to the point', a['drafts']['style']['text'])

    def test_a_read_that_fails_says_why_and_the_page_still_takes_his_answers(self):
        s = MemoryStore()
        a = self.read(s, says={'error': 'no mail read yet'}, failed=('job',))[1]
        self.assertEqual((a['reading'], a['drafts']['job']['state']), ({'state': 'failed', 'why': 'no mail read yet'}, 'failed'))
        firstrun.save_about(s, ANSWERS); self.assertTrue(firstrun.state(s)['about_done'])

    def test_the_mailbox_step_lists_every_mailbox_connected_and_switched_on(self):
        """EVERY MAILBOX BEFORE THE JOB (the owner, 2026-10-20): setup's mailbox step lists what is connected so far - each Gmail and
        IMAP card's own, an Outlook card's mailboxes - once each, and never a card switched off."""
        s = mailboxes(MemoryStore(), ('gmail', 'alex.doyle@mail.example'), ('imap', 'alex@northwind.example'), ('imap', 'ALEX@northwind.example'))
        off = s.get_connector_by_type('outlook')['ConnectorId']
        s.save_source({'Channel': 'email', 'Address': 'shared@northwind.example', 'Active': 1, 'ConnectorId': off}, 't')   # its card is off
        self.assertEqual(firstrun._mailboxes(s), [{'address': 'alex.doyle@mail.example', 'type': 'gmail'},
                                                          {'address': 'alex@northwind.example', 'type': 'imap'}])

    def test_the_job_is_learned_from_every_mailbox_with_a_section_per_organisation(self):
        """JOB.md FROM EVERY MAILBOX (the owner, 2026-10-20): an Outlook mailbox at one organisation and an IMAP one at another are two
        jobs - each section written from its own mailbox's mail alone, the Outlook card no longer ending the read."""
        s = mailboxes(MemoryStore(), ('outlook', 'alex@northwind.example'), ('imap', 'alex@riverside.example'))
        s.set_setting('owner_email', 'alex@northwind.example', 'owner')
        graph_sent = [{'subject': 'Re: month-end close', 'receivedDateTime': '2026-10-01T10:00:00Z', 'conversationId': 'n1',
                       'toRecipients': [{'emailAddress': {'address': 'erin@northwind.example', 'name': 'Erin Blake'}}],
                       'body': {'content': 'Signed off the accruals.'}, 'mailbox': 'alex@northwind.example'}]
        graph_in = [{'subject': 'Month-end close', 'receivedDateTime': '2026-10-01T09:00:00Z', 'conversationId': 'n1', 'mailbox': 'alex@northwind.example',
                     'from': {'emailAddress': {'address': 'erin@northwind.example', 'name': 'Erin Blake'}}}]
        imap_sent = [{'subject': 'Board minutes', 'sent_at': '2026-10-02 08:00:00', 'conversation_id': 'r1', 'from_email': 'alex@riverside.example',
                      'to': ['ray@riverside.example'], 'body': 'Minutes attached for the volunteer board.'}]
        imap_in = [{'FromEmail': 'ray@riverside.example', 'FromName': 'Ray Colton', 'Subject': 'Volunteer rota', 'Status': 'routed',
                    'BodyText': 'Can you draw up the rota?', 'SentAt': '2026-10-02 07:00:00', 'SourceName': 'alex@riverside.example',
                    'ConversationId': 'r1'}]
        asked = []
        def brain(system, user, **kw):
            if 'JOB IS' not in system: return STYLE_GUIDE
            asked.append((system, user))
            org = 'Northwind' if 'work at Northwind' in user else 'riverside'
            return f'### What my job is\n- I do the {org} work, every week, and answer the people there who depend on it being done right.'
        with mock.patch('taskuary.histgen._graph_mail', return_value=(graph_sent, graph_in, 1)), \
             mock.patch('taskuary.imapmail.sent_history', return_value=imap_sent), \
             mock.patch('taskuary.histgen._db_window', return_value=imap_in), mock.patch('taskuary.llm.build_llm', return_value=brain):
            firstrun.learn(s, {'name': 'Alex Doyle', 'org': 'Northwind', 'role': 'Finance lead'}, wait=True)
        self.assertEqual(firstrun.job_state(s)['state'], 'ready')
        job = firstrun.learned_job(s)
        self.assertEqual(job.count('\n## ') + job.startswith('## '), 2, job)
        self.assertLess(job.index('## At Northwind (alex@northwind.example)'), job.index('## At riverside.example (alex@riverside.example)'))
        self.assertIn('I do the Northwind work', job); self.assertIn('I do the riverside work', job)
        (sys1, north), (_s, river) = asked
        self.assertIn('ONE OF SEVERAL JOBS', sys1)
        # each organisation read from its own mailbox: Northwind's colleagues never in the other's evidence, and the reverse
        self.assertIn('erin@northwind.example', north); self.assertNotIn('ray@riverside.example', north)
        self.assertIn('ray@riverside.example', river); self.assertNotIn('erin@northwind.example', river)
        self.assertIn('Finance lead', north); self.assertNotIn('Finance lead', river)     # the title setup was told is the owner's own org's

    def test_how_you_write_and_who_you_are_are_drafts_with_a_state_and_a_failure_said(self):
        """Two drafts after the job (the owner, 2026-10-20): STYLE.md was written silently behind the job and its failure only logged -
        now each draft says running, ready or failed with why, and only the docs asked for are written."""
        s = MemoryStore()
        def gen(store, name, days=90, **kw):
            if name == 'style': raise RuntimeError('no sent mail to learn from - connect a mailbox')
            from taskuary import histgen
            histgen.put_learned(store, name, f'_generated now_\n\n### What matters to me\n- {name} written', 'histgen')
        with mock.patch('taskuary.histgen.generate', side_effect=gen):
            firstrun.learn(s, {'name': 'Alex Doyle'}, wait=True, docs=('style', 'soul'))
        d = firstrun.drafts(s)
        self.assertEqual((d['job']['state'], d['style']['state'], d['soul']['state']), ('none', 'failed', 'ready'))
        self.assertIn('no sent mail', d['style']['why'])
        self.assertEqual(d['soul']['text'], '### What matters to me\n- soul written')
        self.assertEqual(firstrun.learned_job(s, 'soul'), '### What matters to me\n- soul written')

    def test_a_mailbox_connected_but_not_yet_read_says_wait_not_connect_one(self):
        """The setup sweep, 2026-10-28: "Your job" failed with "connect a mailbox" for an owner who had just connected one - its first
        read had not landed yet."""
        s = MemoryStore()
        def gen(store, name, days=90, **kw): raise RuntimeError('no mail history to learn the job from - connect a mailbox (Outlook, Gmail or IMAP)')
        with mock.patch('taskuary.histgen.generate', side_effect=gen):
            with mock.patch.object(firstrun, 'sources', return_value=[]):
                firstrun.learn(s, {'name': 'Alex Doyle'}, wait=True, docs=('job',))
            self.assertIn('connect a mailbox', firstrun.drafts(s)['job']['why'])
            with mock.patch.object(firstrun, 'sources', return_value=[{'address': 'alex@northwind.example', 'type': 'outlook', 'title': 'Email'}]):
                with mock.patch.object(firstrun, 'first_read_done', return_value=False), mock.patch.object(firstrun, '_await_first_read'):
                    firstrun.learn(s, {'name': 'Alex Doyle'}, wait=True, docs=('job',))
                self.assertEqual(firstrun.drafts(s)['job']['why'], firstrun.FIRST_READ)
                # ...read, and nothing in it: never "has not been read yet - its card says why" over a card that says nothing (a new machine, 2026-12-30)
                firstrun.learn(s, {'name': 'Alex Doyle'}, wait=True, docs=('job',))
                self.assertEqual(firstrun.drafts(s)['job']['why'], 'no mail to learn it from came back from alex@northwind.example')

    def test_inbox_without_sent_examples_is_optional_and_can_be_retried(self):
        from taskuary import histgen
        s = MemoryStore()
        with mock.patch.object(firstrun, '_mailboxes', return_value=[{'type': 'outlook'}]), \
             mock.patch.object(histgen, 'generate', side_effect=histgen.NoSentExamples('no sent mail')), \
             mock.patch.object(firstrun, '_await_first_read', side_effect=RuntimeError('poll failed')):
            firstrun.learn(s, {}, wait=True, docs=('style', 'soul'))
            for doc in ('style', 'soul'):
                draft = firstrun.job_state(s, doc)
                self.assertEqual(draft['state'], 'empty')
                self.assertIn('write this yourself', draft['why'])
        with mock.patch.object(histgen, 'generate', side_effect=RuntimeError('Mailbox access denied')):
            firstrun.learn(s, {}, wait=True, docs=('style',))
        self.assertEqual(firstrun.job_state(s, 'style')['state'], 'failed')
        self.assertIn('access denied', firstrun.job_state(s, 'style')['why'])

    def test_the_drafts_start_only_once_the_first_read_is_in(self):
        """Written before the first read landed, "What you work on" stood in red - "your mail did not show separate workstreams yet" -
        while that read was still running (2026-11-20). Until the read is in each draft is running and nothing is asked of the mail;
        the moment it is in, they are written."""
        s, asked, read = MemoryStore(), [], {'done': False}
        def gen(store, name, days=90, **kw): asked.append(name); histgen.put_learned(store, name, f'_generated now_\n\n- {name}', 'histgen')
        from taskuary import histgen
        with mock.patch('taskuary.histgen.generate', side_effect=gen), mock.patch.object(firstrun, 'FIRST_TICK', 0.02), \
             mock.patch.object(firstrun, 'first_read_done', side_effect=lambda st: read['done']):
            firstrun.learn(s, {'name': 'Alex Doyle'}, docs=('job', 'soul'))
            self.assertTrue(stays(lambda: not asked, .3))
            self.assertEqual((asked, firstrun.drafts(s)['job']['state'], firstrun.drafts(s)['soul']['state']), ([], 'running', 'running'))
            read['done'] = True
            until(lambda: firstrun.drafts(s)['soul']['state'] == 'ready', 5)
        self.assertEqual(asked, ['job', 'soul'])

    def test_the_drafts_are_written_side_by_side_and_who_you_are_once_the_job_is(self):
        """2026-12-22: setup stood on "being written" for half an hour - up to fifteen minutes on the first read, then four drafts one after
        another, each behind a slow AI, with Next grey and Skip away meanwhile."""
        import threading
        s, at, go, seen = MemoryStore(), [], threading.Event(), {}
        def write(name):
            at.append(name); seen[name] = firstrun.drafts(s)['job']['state']
            if name != 'soul': go.wait(10)
        with mock.patch('taskuary.histgen.generate', side_effect=lambda store, name, days=90, **kw: write(name)), \
             mock.patch.object(firstrun, '_propose', side_effect=lambda st: write('workstreams')):
            firstrun.learn(s, {'name': 'Alex Doyle'})
            self.assertTrue(until(lambda: len(at) == 3, 5), at)
            self.assertEqual(sorted(at), ['job', 'style', 'workstreams'])           # three at once, none behind another
            go.set()
            self.assertTrue(until(lambda: 'soul' in seen and firstrun._drafts(s)['_on'] == 0, 5))
        self.assertNotEqual(seen['soul'], 'running', 'who you are reads the job: written after it')
        self.assertEqual(sorted(at), ['job', 'soul', 'style', 'workstreams'])
        self.assertEqual({d['state'] for k, d in firstrun._drafts(s).items() if k in firstrun.DRAFTS} - {'ready'}, set())

    def test_who_he_is_comes_from_the_first_mail_in_and_his_systems_again_once_all_of_it_is(self):
        """2026-12-31: "the about you page took 3 minutes" - his name and signature are in his Sent folder, and waited for the whole mailbox."""
        s, read, says = MemoryStore(), {'some': False, 'all': False}, [{**self.MAIL, 'systems': ['Workday']}, {**self.MAIL, 'name': 'Somebody else', 'systems': ['Workday', 'ADP']}]
        with mock.patch.object(firstrun, 'FIRST_TICK', .01), mock.patch.object(firstrun, 'first_read_done', side_effect=lambda st: read['all']), \
             mock.patch.object(firstrun, '_some_read', side_effect=lambda st: read['some']), mock.patch.object(firstrun, 'learn'), \
             mock.patch.object(firstrun, 'suggest_about', side_effect=lambda st: dict(says.pop(0))):
            firstrun.read_me(s); self.assertTrue(stays(lambda: not firstrun.guess(s), .1))
            read['some'] = True; self.assertTrue(until(lambda: firstrun.about(s)['name'] == 'Alex Doyle', 5)); self.assertEqual(firstrun.about(s)['systems'], ['Workday'])
            read['all'] = True; self.assertTrue(until(lambda: firstrun._reading(s)['state'] == 'ready', 5))
        a = firstrun.about(s); self.assertEqual((a['name'], a['systems']), ('Alex Doyle', ['Workday', 'ADP']))

    def test_enough_mail_is_what_he_received_not_what_he_sent(self):
        s = MemoryStore()
        for i in range(firstrun.IN_MAILS):
            self.assertFalse(firstrun._some_read(s)); s.add_message({'Channel': 'email', 'ExternalId': f'x{i}', 'Subject': 'Report', 'FromEmail': 'erin@northwind.example', 'BodyText': 'x', 'Status': 'new', 'SentAt': datetime.now().strftime('%Y-%m-%d %H:%M:%S')})
        self.assertTrue(firstrun._some_read(s))

    def test_how_he_writes_does_not_wait_for_what_he_received(self):
        s, asked, read = MemoryStore(), [], {'done': False}
        with mock.patch('taskuary.histgen.generate', side_effect=lambda st, name, days=90, **kw: asked.append(name)), mock.patch.object(firstrun, 'FIRST_TICK', .01), \
             mock.patch.object(firstrun, 'first_read_done', side_effect=lambda st: read['done']):
            firstrun.learn(s, {'name': 'Alex Doyle'}, docs=('job', 'style'))
            self.assertTrue(until(lambda: asked == ['style'], 5)); self.assertTrue(stays(lambda: asked == ['style'], .1))
            read['done'] = True; self.assertTrue(until(lambda: firstrun._drafts(s)['_on'] == 0, 5))
        self.assertEqual(asked, ['style', 'job'])

    def test_the_sent_folder_is_read_once_for_the_whole_page_and_a_failed_read_is_asked_again(self):
        s, n, one = MemoryStore(), [], {'subject': 'Close', 'mailbox': 'alex@northwind.example'}
        with mock.patch.object(histgen, '_read_sent', side_effect=lambda st, days: (n.append(days), ([], [], 1, 'IMAP') if len(n) == 1 else ([one], [], 1, 'IMAP'))[1]):
            self.assertEqual(histgen.sent_mail(s, 90)[0], []); got = histgen.sent_mail(s, 90)[0]; got.clear()
            self.assertEqual(histgen.sent_mail(s, 90)[0], [one], 'one reader never changes what the next is handed'); self.assertEqual(n, [90, 90])
            histgen.sent_mail(s, 30); self.assertEqual(n, [90, 90, 30], 'another window is another read')

    def test_how_he_signs_and_who_he_is_come_from_his_last_mails_while_the_first_read_goes_on(self):
        """His own setup, 2026-12-31: "your signature should take 2 seconds just look at one or 2 emails. It spins for 4 minutes"."""
        import threading
        s, gate, asked, whole = MemoryStore(), threading.Event(), [], [False]
        body = 'Hi Erin,\n\nMail %d.\n\nBest,\nAlex Doyle\nFinance Systems Lead | Northwind'
        last = [{'subject': f'Re: close {i}', 'receivedDateTime': f'2099-10-0{i}T10:00:00Z', 'body': {'contentType': 'text', 'content': body % i}} for i in range(1, 4)]
        def brain(system, user, **kw):
            asked.append(user); gate.wait(5)
            return json.dumps({'name': 'Alex Doyle', 'org': 'Northwind', 'role': 'Finance Systems Lead', 'systems': ['Workday'] if len(asked) > 1 else []})
        with mock.patch.object(histgen, 'newest_sent', return_value=last), mock.patch.object(histgen, 'sent_mail', return_value=(last, [], 1, 'IMAP')), \
             mock.patch.object(firstrun, 'first_read_done', side_effect=lambda st: whole[0]), \
             mock.patch.object(firstrun, 'FIRST_TICK', .01), mock.patch.object(firstrun, 'FIRST_WAIT', 5), mock.patch.object(firstrun, 'learn'), mock.patch('taskuary.llm.build_llm', return_value=brain):
            firstrun.read_me(s)
            self.assertTrue(until(lambda: 'Alex Doyle' in firstrun.about(s)['signature'], 5), 'the signature is there before the AI has answered anything')
            self.assertEqual(firstrun.about(s)['role'], ''); gate.set()
            self.assertTrue(until(lambda: firstrun.about(s)['role'] == 'Finance Systems Lead', 5), 'and who he is, with the mailbox still being read')
            self.assertEqual((firstrun._reading(s)['state'], len(asked)), ('running', 1)); whole[0] = True
            self.assertTrue(until(lambda: firstrun._reading(s)['state'] == 'ready', 5))
            self.assertEqual(firstrun.about(s)['systems'], ['Workday'], 'the systems, once all of it is in')

    def test_the_page_counts_what_is_being_read_in_one_line(self):
        from taskuary import imapmail
        s = MemoryStore(); self.assertEqual(firstrun._progress(s), {})
        firstrun._drafts(s)['you']['state'] = 'running'
        with mock.patch.dict(histgen.SENT_READ, {'n': 40, 'of': 120}): self.assertEqual(firstrun.about(s)['progress'], {'text': 'Reading your sent emails: 40 of 120', 'n': 40, 'of': 120})
        with mock.patch.object(firstrun, 'first_read_done', return_value=False):
            with mock.patch.dict(imapmail.READING, {3: [30, 200], 4: [10, 100]}): self.assertEqual(firstrun._progress(s)['text'], 'Reading the emails you received: 40 of 300')
            self.assertEqual(firstrun._progress(s)['of'], 0, 'a server that does not say how many: no made-up total')
        self.assertIn('0 of 4', firstrun._progress(s)['text'])

    def test_a_first_read_that_goes_on_holds_the_drafts_two_minutes_at_most(self):
        s, asked = MemoryStore(), []
        self.assertLessEqual(firstrun.FIRST_WAIT, 120)
        with mock.patch('taskuary.histgen.generate', side_effect=lambda store, name, days=90, **kw: asked.append(name)), mock.patch.object(firstrun, 'FIRST_TICK', .01), \
             mock.patch.object(firstrun, 'FIRST_WAIT', .1), mock.patch.object(firstrun, 'first_read_done', return_value=False):
            firstrun.learn(s, {'name': 'Alex Doyle'}, docs=('job',))
            self.assertTrue(until(lambda: asked == ['job'], 5))

    def test_the_first_read_is_in_when_every_source_card_was_read_through_or_failed(self):
        s = MemoryStore()
        self.assertTrue(firstrun.first_read_done(s), 'nothing connected: nothing to wait for')
        o = s.get_connector_by_type('outlook')
        s.save_connector({'ConnectorId': o['ConnectorId'], 'Active': 1, 'Secret': 'S'}, 't')
        sid = s.save_source({'Channel': 'email', 'Address': 'alex@northwind.example', 'ConnectorId': o['ConnectorId'], 'Active': 1}, 't')
        self.assertFalse(firstrun.first_read_done(s), 'a mailbox never read')
        s.cx.execute("UPDATE connector SET LastError='sign-in expired' WHERE ConnectorId=?", (o['ConnectorId'],))
        self.assertTrue(firstrun.first_read_done(s), 'a card that failed says why on its card - no wait on it')
        s.cx.execute("UPDATE connector SET LastError='' WHERE ConnectorId=?", (o['ConnectorId'],))
        s.cx.execute("UPDATE source SET LastPolledAt='2026-11-20 09:00:00' WHERE SourceId=?", (sid,))
        self.assertTrue(firstrun.first_read_done(s), 'read through once')

    def test_a_draft_accepted_as_edited_is_kept_and_one_left_alone_stays_as_written(self):
        s = MemoryStore()
        from taskuary import histgen
        histgen.put_learned(s, 'style', '_generated now_\n\n### Tone & length\n- short', 'histgen')
        before = s.get_doc('style')
        firstrun.accept(s, 'style', '### Tone & length\n- short')                       # Looks right on the draft as written
        self.assertEqual(s.get_doc('style'), before)
        firstrun.accept(s, 'style', '### Tone & length\n- short, and never on a Friday')
        self.assertEqual(firstrun.learned_job(s, 'style'), '### Tone & length\n- short, and never on a Friday')
        self.assertIn('corrected by you at setup', s.get_doc('style'))
        with self.assertRaises(ValueError): firstrun.accept(s, 'triage', 'x')

    def roles_world(self, roles):
        """One organisation, a personal mailbox and a shared payroll one; the brain answers `roles` when asked for them."""
        s = mailboxes(MemoryStore(), ('outlook', 'alex@northwind.example'), ('imap', 'payroll@northwind.example'))
        s.set_setting('owner_email', 'alex@northwind.example', 'owner'); s.set_setting('owner_company', 'Northwind', 'owner')
        sent = [{'subject': 'Re: laptop', 'receivedDateTime': '2026-10-01T10:00:00Z', 'conversationId': 'a1', 'mailbox': 'alex@northwind.example',
                 'toRecipients': [{'emailAddress': {'address': 'erin@northwind.example'}}],
                 'body': {'content': 'Reset it for you.\n\nAlex Doyle\nIT lead | Northwind'}},
                {'subject': 'Re: missing overtime', 'receivedDateTime': '2026-10-02T10:00:00Z', 'conversationId': 'p1',
                 'mailbox': 'payroll@northwind.example', 'toRecipients': [{'emailAddress': {'address': 'gail@northwind.example'}}],
                 'body': {'content': 'Added to this run.\n\nNorthwind Payroll'}}]
        inbox = [{'subject': 'Laptop will not start', 'receivedDateTime': '2026-10-01T09:00:00Z', 'conversationId': 'a1',
                  'mailbox': 'alex@northwind.example', 'from': {'emailAddress': {'address': 'erin@northwind.example'}}},
                 {'subject': 'Missing overtime on my payslip', 'receivedDateTime': '2026-10-02T09:00:00Z', 'conversationId': 'p1',
                  'mailbox': 'payroll@northwind.example', 'from': {'emailAddress': {'address': 'gail@northwind.example'}}}]
        asked = []
        def brain(system, user, **kw):
            if 'distinct ROLES' in system: asked.append(('roles', user)); return json.dumps({'roles': roles})
            if 'JOB IS' not in system: return STYLE_GUIDE
            role = 'Payroll' if 'as Payroll at' in user else 'IT' if 'as IT at' in user else 'all'
            asked.append((role, system, user))
            return f'### What my job is\n- I do the {role} work here, every week, for the people who depend on it being done right.'
        with mock.patch('taskuary.histgen._graph_mail', return_value=(sent, inbox, 1)), mock.patch('taskuary.imapmail.sent_history', return_value=[]), \
             mock.patch('taskuary.histgen._db_window', return_value=[]), mock.patch('taskuary.llm.build_llm', return_value=brain):
            firstrun.learn(s, {'name': 'Alex Doyle', 'org': 'Northwind', 'role': 'IT lead'}, wait=True, docs=('job',))
        return s, asked

    def test_one_organisation_with_two_roles_is_a_sub_section_per_role(self):
        """AN ORGANISATION CAN BE MORE THAN ONE ROLE (the owner, 2026-10-20): a personal mailbox and a shared payroll one at the same
        organisation are two roles - "## At Northwind" with "### IT" and "### Payroll" under it, each from its own mailbox's mail."""
        s, asked = self.roles_world([{'role': 'IT', 'mailboxes': ['alex@northwind.example']},
                                     {'role': 'Payroll', 'mailboxes': ['payroll@northwind.example']}])
        roles = asked[0][1]
        for x in ('MAILBOX alex@northwind.example', 'IT lead | Northwind', 'MAILBOX payroll@northwind.example', 'Missing overtime'):
            self.assertIn(x, roles)                                                  # read off the address, the signature, the asks
        job = firstrun.learned_job(s)
        self.assertEqual(job.count('## At Northwind'), 1, job)
        self.assertLess(job.index('## At Northwind'), job.index('### IT'))
        self.assertLess(job.index('### IT'), job.index('### Payroll'))
        self.assertIn('#### What my job is\n- I do the IT work', job); self.assertIn('I do the Payroll work', job)
        (_r, it_sys, it), (_p, _ps, pay) = [a for a in asked if a[0] in ('IT', 'Payroll')]
        self.assertIn('ONE ROLE OF SEVERAL', it_sys)
        self.assertIn('erin@northwind.example', it); self.assertNotIn('gail@northwind.example', it)       # each role its own mailbox's people
        self.assertIn('gail@northwind.example', pay); self.assertNotIn('erin@northwind.example', pay)

    def test_one_role_across_two_mailboxes_stays_one_section(self):
        s, asked = self.roles_world([{'role': 'IT lead', 'mailboxes': ['alex@northwind.example', 'payroll@northwind.example']}])
        job = firstrun.learned_job(s)
        self.assertNotIn('## At', job); self.assertNotIn('#### ', job)
        self.assertTrue(job.startswith('### What my job is\n- I do the all work'), job)
        self.assertEqual([a[0] for a in asked], ['roles', 'all'])

    def test_a_role_answer_naming_no_mailbox_of_this_organisation_is_one_role(self):
        s, _asked = self.roles_world([{'role': 'IT', 'mailboxes': ['alex@northwind.example']},
                                      {'role': 'Board', 'mailboxes': ['someone@elsewhere.example']}])
        self.assertNotIn('### Board', firstrun.learned_job(s))

    def test_one_organisation_is_one_job_as_before(self):
        s = mailboxes(MemoryStore(), ('gmail', 'alex@northwind.example'), ('imap', 'ap@northwind.example'))
        from taskuary import histgen
        self.assertEqual(histgen.org_groups(s), [('northwind.example', ['alex@northwind.example', 'ap@northwind.example'])])

    def test_the_systems_offered_are_the_catalogues_corporate_ones(self):
        offered = firstrun.about(MemoryStore())['offered']
        self.assertTrue(len(offered) >= 8); self.assertTrue(all(isinstance(x, str) and x for x in offered))


class FinishTests(unittest.TestCase):
    def test_setup_stays_until_the_owner_finishes_it(self):
        s = MemoryStore()
        self.assertFalse(firstrun.state(s)['dismissed'])
        firstrun.finish(s)
        self.assertTrue(firstrun.state(s)['dismissed'])

    def test_an_install_already_working_before_this_is_treated_as_finished(self):
        """The finish button is new: an install that set up before it must not open on setup again."""
        s = MemoryStore()
        with mock.patch.object(firstrun, 'state', return_value={'step': 'done'}):
            firstrun.settle_existing(s)
        self.assertEqual(s.get_setting('first_run_dismissed'), '1')
        t = MemoryStore()
        with mock.patch.object(firstrun, 'state', return_value={'step': 'ai'}):
            firstrun.settle_existing(t)
        self.assertEqual(t.get_setting('first_run_dismissed'), '0')
        with mock.patch.object(firstrun, 'state', return_value={'step': 'done'}):
            firstrun.settle_existing(t)                                  # once decided, never re-decided
        self.assertEqual(t.get_setting('first_run_dismissed'), '0')

    def test_a_finished_install_that_never_answered_about_your_work_opens_setup_on_it_once(self):
        """An install settled as finished before About your work existed never saw it - setup reopens once for it, and the owner's
        Finish closes it for good."""
        s = MemoryStore()
        s.set_setting('first_run_dismissed', '1', 'system')
        firstrun.offer_about(s)
        self.assertEqual(s.get_setting('first_run_dismissed'), '0')
        firstrun.finish(s); firstrun.offer_about(s)                      # offered once: Finish without answering is final
        self.assertEqual(s.get_setting('first_run_dismissed'), '1')
        t = MemoryStore()
        t.set_setting('first_run_dismissed', '1', 'system')
        firstrun.save_about(t, ANSWERS)
        firstrun.offer_about(t)                                           # answered already: nothing to reopen
        self.assertEqual(t.get_setting('first_run_dismissed'), '1')


if __name__ == '__main__': unittest.main()


class MoreConnectionsTests(unittest.TestCase):
    """More connections is the Connections page itself: what it counts, and what it never offers as a system."""
    def setUp(self):
        self.s = MemoryStore()
        firstrun.save_about(self.s, ANSWERS)

    def test_more_connections_counts_what_is_connected_beyond_the_ai_and_the_mail(self):
        """The rail never ticked More connections, however many were set up - it was optional, so never done (the owner, 2026-10-16:
        "i have many more connections setup, why is it still not checked")."""
        self.assertEqual(firstrun.more_connected(self.s), 0)
        for t in ('outlook', 'azure_openai', 'handbook', 'intacct', 'teams'):
            cid = self.s.get_connector_by_type(t)['ConnectorId']; self.s.save_connector({'ConnectorId': cid, 'Active': 1, 'Secret': 'k'}, 'o')
        self.assertEqual(firstrun.more_connected(self.s), 2)                     # Sage Intacct and Teams: not the AI, the mail or the Hub
        # ...counted as the card says it (connectorcatalog.connected): one switched on and never signed in is not set up
        self.s.save_connector({'ConnectorId': self.s.get_connector_by_type('linkedin')['ConnectorId'], 'Active': 1}, 'o')
        self.assertEqual(firstrun.more_connected(self.s), 2)

    def test_a_generic_transfer_or_storage_card_is_never_a_system(self):
        """"SFTP is the best next connection" - SFTP is how files move, not a system one works in (the owner, 2026-10-16: "remove
        this sftp because it can be many systems")."""
        self.assertFalse({'SFTP', 'Network file share'} & set(firstrun.about(self.s)['offered']))

    def test_more_connections_asks_no_ai_to_suggest(self):
        """THE ADVISOR'S SUGGESTION OVER MORE CONNECTIONS IS GONE (the owner, 2026-11-20: "the advisor ideas on the top of the chat in
        the setup is useless. remove it"): no model call picks cards there, and its route answers nothing."""
        self.assertFalse(hasattr(firstrun, 'suggest_connections'))


class FirstDigestTests(unittest.TestCase):
    """Finishing setup writes the day's Morning digest once the mail is sorted, and the opener says it waits for that (the owner,
    2026-10-15: "run morning digest - say running in not yet processed")."""
    def test_finish_makes_the_report_once_and_a_deleted_one_stays_deleted(self):
        s = MemoryStore()
        sid = firstrun.ensure_digest(s)
        self.assertEqual(json.loads(s.get_source(sid)['ConfigJson'])['type'], 'digest')
        self.assertEqual(firstrun.ensure_digest(s), sid)                         # never a second one
        s.save_source({'SourceId': sid, 'Active': 0}, 'owner')                     # the owner switched it off
        self.assertIsNone(firstrun.ensure_digest(s))

    def test_it_waits_on_the_sorting_then_writes_and_says_so_meanwhile(self):
        from taskuary import since
        s, ran, gate = MemoryStore(), [], {'n': 3}
        with mock.patch.object(firstrun, '_sorting', side_effect=lambda st: gate['n']),              mock.patch('threading.Thread') as T:
            sid = firstrun.first_digest(s, ran.append, wait=60, tick=0)
            go = T.call_args.kwargs['target']
            self.assertEqual(since.digest(s)['waiting'], 3); self.assertTrue(since.digest(s)['writing'])
            with mock.patch('time.sleep', side_effect=lambda _: gate.update(n=0)): go()
        self.assertEqual([r['SourceId'] for r in ran], [sid])
        self.assertIsNone(firstrun.digest_waiting(s, sid))

    def test_one_written_today_is_not_written_again(self):
        from datetime import datetime
        s = MemoryStore(); sid = firstrun.ensure_digest(s)
        s.add_report_run(sid, {'at': datetime.now().strftime('%Y-%m-%d %H:%M:%S'), 'message_id': 7, 'failed': False})
        with mock.patch('threading.Thread') as T:
            firstrun.first_digest(s, lambda src: None)
        T.assert_not_called()
