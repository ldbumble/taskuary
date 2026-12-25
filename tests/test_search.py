"""One search over everything (search.py): tasks, every arrived message whatever became of it, and the sources."""
import unittest
from taskuary import search
from taskuary.store import MemoryStore


def mail(s, subject, body, conv, channel='email', link=None, who='Erin Blake', tid=None, status='filed'):
    return s.add_message({'Channel': channel, 'Subject': subject, 'BodyText': body, 'ConversationId': conv, 'FromName': who,
                          'FromEmail': 'erin@northwind.example', 'SentAt': '2026-10-13 09:00:00', 'SourceLink': link,
                          'SourceName': 'alex@northwind.example', 'TaskId': tid, 'Status': status, 'Direction': 'in',
                          'ExternalId': f'x:{subject}:{conv}'})


class SearchTests(unittest.TestCase):
    def setUp(self):
        self.s = s = MemoryStore()
        self.tid = s.create_task({'Title': 'Renew the portal certificate', 'Summary': 'The certificate lapses in January.',
                                  'Kind': 'general', 'Status': 'open'}, 't')
        self.old = s.create_task({'Title': 'Old certificate question', 'Kind': 'general', 'Status': 'done'}, 't')
        # a forward nobody made a task of - filed, the thing the old box could not find
        self.fw = mail(s, 'Fw: your certificate order expires in 90 days', 'Is this still needed?', 'c1')
        mail(s, 'Re: your certificate order expires in 90 days', 'Also, the certificate renewal quote is attached.', 'c1')
        self.pr = mail(s, 'northwind/portal#12 renew the certificate in CI', 'Bumps the certificate pin.', 'gh:northwind/portal#12',
                       channel='github', link='https://github.example/northwind/portal/pull/12', tid=self.tid, status='routed')
        mail(s, 'northwind/portal#13 certificate warning on login', 'Users see a warning.', 'gh:northwind/portal#13',
             channel='github', link='https://github.example/northwind/portal/issues/13')
        mail(s, '', 'can you check the certificate on the portal', 'teams:1', channel='teams', who='Gail Moreno')
        s.save_source({'Channel': 'email', 'Address': 'certificates@northwind.example', 'Active': 1}, 't')

    def hits(self, q): return search.everything(self.s, q)['hits']

    def test_a_run_its_next_run_superseded_is_never_what_search_shows(self):
        """The whole-app walk, 2026-12-02: search showed a dashboard's earlier run - "Came in 39" - while the rail showed this morning's,
        "Came in 47". A run the next one superseded (reports.expire_previous_runs) is not news: search finds the run that stands."""
        from taskuary import reports
        sid = self.s.save_source({'Channel': 'report', 'Address': 'Northwind at a glance', 'Active': 1}, 't')
        run = lambda n, day: self.s.add_message({'Channel': 'report', 'Subject': f'Northwind at a glance - Came in {n}', 'BodyText': f'Came in {n} this week.',
                                                 'ConversationId': f'report:{sid}', 'SentAt': f'2026-10-{day} 07:00:00', 'Status': 'filed',
                                                 'Direction': 'in', 'ExternalId': f'run:{day}'})
        old = run(39, 12); new = run(47, 13)
        self.assertEqual(reports.expire_previous_runs(self.s, self.s.get_source(sid), {}, new), [old])
        self.assertEqual([x['mid'] for x in self.hits('glance') if x.get('mid')], [new])
        self.assertEqual([x['mid'] for x in self.hits('came in 39') if x.get('mid')], [], 'its old numbers find nothing')

    def test_pr_finds_every_task_of_pull_requests_closed_today_or_not(self):
        "The owner, 2026-12-25: \"pr\" beside Done today showed one of three closed tasks of pull requests - the one whose mail happened to hold the letters."
        two, ten = (self.s.create_task({'Title': t, 'Kind': 'general', 'Status': 'done'}, 't') for t in ('2 pull requests on northwind/ledger', '10 pull requests on northwind/ledger'))
        for t in (two, ten): self.s.update_task(t, {'Status': 'done'}, 't')
        for q in ('pr', 'PRs', 'done:today pr', 'pr ledger'):
            got = {x['tid']: x['why'] for x in self.hits(q) if x['type'] == 'task'}
            self.assertLessEqual({two, ten}, set(got), q); self.assertNotIn(self.old, got, q); self.assertEqual(got[two], '', 'its title says why')

    def test_a_mail_no_task_holds_is_found_by_the_start_of_a_word(self):
        h = [x for x in self.hits('certif still') if x['type'] == 'email']
        self.assertEqual([x['mid'] for x in h], [self.fw])
        self.assertIn('still needed', h[0]['snippet'])

    def test_an_fyi_row_is_found_by_the_title_the_rail_shows(self):
        """The walk, 2026-11-18: "Nothing matches 'Unverified Payworth invoice'" while that row sat in the FYI rail behind the dialog - the rail
        names a message by triage's title, and search read only its subject, sender and body."""
        mid = mail(self.s, 'Invoice PW-2291', 'Please pay by Friday.', 'c-pay', who='Payworth Billing')
        self.s._exec('UPDATE message SET TriageTitle=? WHERE MessageId=?', ('Unverified invoice PW-2291 payment demand from Payworth', mid))
        self.assertEqual([x['mid'] for x in self.hits('Unverified Payworth invoice') if x['type'] == 'email'], [mid])

    def test_every_kind_wears_its_pill_and_a_thread_is_one_row(self):
        by = {}
        for x in self.hits('certificate'): by.setdefault(x['type'], []).append(x)
        # ...a connection card whose own words match may join them (the ADP card's TLS 'certificate', 2026-11-08) - it is not one of these kinds
        self.assertEqual(sorted(k for k in by if k != 'connector'), ['chat', 'email', 'issue', 'pr', 'source', 'task'])
        self.assertEqual(len(by['email']), 1); self.assertEqual(by['email'][0]['more'], 1)
        self.assertEqual(by['pr'][0]['title'], '#12 renew the certificate in CI')
        self.assertEqual(by['chat'][0]['title'], 'can you check the certificate on the portal')    # no subject: its own words
        self.assertEqual(by['source'][0]['pick'], 'src:email:certificates@northwind.example')

    def test_a_message_says_the_task_it_is_on_and_open_tasks_come_first(self):
        h = self.hits('certificate')
        self.assertEqual([x['tid'] for x in h if x['type'] == 'task'], [self.tid, self.old])
        self.assertEqual(next(x for x in h if x['type'] == 'pr')['ref'], 'TQ-%04d' % self.tid)

    def test_nothing_typed_is_nothing_found(self):
        self.assertEqual(self.hits('  '), [])
        self.assertEqual(self.hits('zzzz'), [])


    # the 2026-10-19 UI walk (G9): the footer said "15 of 15" over a list cut at eight tasks
    def test_the_totals_count_past_the_caps(self):
        for i in range(search.N_TASKS + 3): self.s.create_task({'Title': f'Certificate batch {i}', 'Kind': 'general', 'Status': 'open'}, 't')
        r = search.everything(self.s, 'certificate')
        self.assertEqual(sum(h['type'] == 'task' for h in r['hits']), search.N_TASKS)
        self.assertEqual(r['totals']['task'], search.N_TASKS + 5)
        self.assertEqual(r['totals']['email'], 1); self.assertFalse(r['capped'])

    # ..."4" listed TQ-0004 fourth, behind three tasks with a 4 in their words
    def test_an_id_typed_outright_comes_first(self):
        for t in ('Close is short by 4,180', 'Year 4 audit', 'Batch 14'): self.s.create_task({'Title': t, 'Kind': 'general', 'Status': 'open'}, 't')
        four = self.s.create_task({'Title': 'Invoice past due', 'Kind': 'general', 'Status': 'done'}, 't')
        for q in (str(four), f'TQ-{four:04d}', f'tq-{four}'):
            self.assertEqual(next(h for h in self.hits(q) if h['type'] == 'task')['tid'], four, q)

    def test_a_task_ref_is_read_back_one_way_in_a_sentence_and_one_way_typed_by_itself(self):
        """The audit, 2026-11-15: eleven regexes read a TQ ref and no two families agreed - the Assistant's "you named another task" check
        and the brief's links wanted the dash and capitals ("tq-0002" named nothing), the one that found tasks the owner named kept
        "TQ-4" and "TQ-0004" as two. One for a ref inside a sentence, one for an id typed by itself, beside task_ref which writes it."""
        from taskuary import concierge, devphone, digest, peers, store
        self.assertEqual(store.TQ_REF.findall('see tq-0012, TQ7 and TQ-10000 - not ATQ-3 or TQ-x'), ['12', '7', '10000'])
        self.assertEqual([bool(store.TYPED_REF.fullmatch(w)) for w in ('TQ-0004', 'tq4', '0004', '4', 'TQ-4b', 'four')], [True] * 4 + [False] * 2)
        self.assertEqual(search._ids(['tq-0004', '4', 'TQ4', 'export']), {4})
        self.assertEqual(devphone._tid({'task': 'tq-0004'}), 4)
        self.assertTrue(concierge.off_subject('That is tq-0002, drafted and waiting.', {'tid': 1}))      # another task, however it was written
        self.assertFalse(concierge.off_subject('TQ-0001 is drafted and waiting.', {'tid': 1}))
        self.assertIn('#task=12', digest._linked('tq-0012 is waiting on Gail'))
        a = self.s.create_task({'Title': 'Ledger export', 'Kind': 'general', 'Status': 'open'}, 't')
        self.assertEqual(concierge.named_now(self.s, f'what about TQ-{a} and TQ-{a:04d}?').count('TASK NOW'), 1)       # one task, named twice
        for mod in (concierge, digest, peers, devphone): self.assertFalse(hasattr(mod, '_REF') or hasattr(mod, '_TQ_REF'), mod.__name__)

    # ..."open" listed every open task: a status is a column of the Tasks tab, asked for here as status:open
    def test_a_status_is_asked_for_by_name_not_matched_as_a_word(self):
        self.assertEqual([h for h in self.hits('open') if h['type'] == 'task'], [])
        self.assertEqual([h['tid'] for h in self.hits('status:done')], [self.old])
        self.assertEqual([h['tid'] for h in self.hits('certificate status:open') if h['type'] == 'task'], [self.tid])
        # the Tasks tab still filters on the column
        self.assertIn(self.tid, [t['TaskId'] for t in self.s.list_tasks(None, q='open')])

    # DONE TODAY (the owner, 2026-11-06): a filter of the search box only - the tasks closed today, newest first, with or without words
    def test_done_today_lists_only_the_tasks_closed_today(self):
        s = self.s
        a = s.create_task({'Title': 'Send Erin the deck', 'Kind': 'general', 'Status': 'open'}, 't')
        b = s.create_task({'Title': 'Book the portal review', 'Kind': 'general', 'Status': 'open'}, 't')
        gone = s.create_task({'Title': 'Not a task at all', 'Kind': 'general', 'Status': 'open'}, 't')
        for t, st in ((a, 'done'), (b, 'done'), (gone, 'dropped')): s.update_task(t, {'Status': st}, 't')
        s._exec("UPDATE task SET ClosedAt=datetime('now','localtime','-1 day') WHERE TaskId=?", (self.old,))
        # ...at this midnight, never "a minute ago": run in the day's first minute that was yesterday (CI at 00:02 UTC)
        s._exec("UPDATE task SET ClosedAt=datetime('now','localtime','start of day') WHERE TaskId=?", (a,))
        r = search.everything(s, search.DONE_TODAY)
        self.assertEqual([h['tid'] for h in r['hits']], [b, a], 'closed today, newest first; yesterday and a dropped one are not')
        self.assertEqual({h['type'] for h in r['hits']}, {'task'})
        self.assertEqual([h['tid'] for h in self.hits(f'deck {search.DONE_TODAY}')], [a], 'words narrow it')

    # ...a sender's name listed tasks with nothing on them saying why
    def test_a_task_found_through_its_mail_says_so(self):
        t = self.s.create_task({'Title': 'AP cutover date', 'Kind': 'reply', 'Status': 'open'}, 't')
        mail(self.s, 'AP cutover - Thursday?', 'Are we still on?', 'c9', who='Ray Colton', tid=t, status='routed')
        h = next(x for x in self.hits('Colton') if x['type'] == 'task')
        self.assertEqual((h['tid'], h['why']), (t, 'a mail on it is from Ray Colton'))
        self.assertEqual(next(x for x in self.hits('cutover') if x['type'] == 'task')['why'], '')     # the title shows it

    def test_a_task_hit_says_whom_it_came_from_never_its_kind_and_source(self):
        """Walk 8, 2026-11-20: a closed task's hit read "general · assistant · closed" - Taskuary's own codes for its kind and where it began."""
        own = self.s.create_task({'Title': 'Fix ledger rounding', 'Kind': 'general', 'Source': 'assistant', 'Status': 'done'}, 't')
        t = self.s.create_task({'Title': 'AP cutover date', 'Kind': 'reply', 'Source': 'email', 'Status': 'open'}, 't')
        mail(self.s, 'AP cutover - Thursday?', 'Are we still on?', 'c9', who='Ray Colton', tid=t, status='routed')
        sub = {x['tid']: x['sub'] for x in self.hits('ledger cutover') + self.hits('ledger') + self.hits('cutover') if x['type'] == 'task'}
        self.assertEqual((sub[own], sub[t]), ('your ask', 'from Ray Colton'))

    # ...and says WHAT matched, as the owner reads it (verify, 2026-10-20): "assigned to person:ray@...", and "a link on its mail"
    def test_the_why_names_the_holder_and_the_link_it_matched(self):
        t = self.s.create_task({'Title': 'Vendor follow-up', 'Kind': 'reply', 'Status': 'open', 'Assignee': 'person:ray@vendor.example'}, 't')
        mail(self.s, 'Status', 'Any news?', 'c10', tid=t, status='routed', link='https://tracker.example/case/7731')
        why = lambda q: next(x for x in self.hits(q) if x['tid'] == t)['why']
        self.assertEqual(why('vendor.example'), 'assigned to ray@vendor.example')
        self.assertEqual(why('7731'), 'a mail on it links to tracker.example/case/7731')

    # ..."Gmail" and "model" found nothing, though a Connections card and four settings are called that
    def test_settings_and_connections_are_found_and_carry_their_link(self):
        g = next(h for h in self.hits('gmail') if h['type'] == 'connector')
        self.assertEqual((g['href'], g['sub']), ('#connector=gmail', 'not connected'))
        k = next(h for h in self.hits('semantic search') if h['type'] == 'setting')
        self.assertEqual(k['href'], '#settings=config&group=Assistant&key=kb_semantic')
        self.assertFalse(any(h['type'] == 'setting' and h['id'] == 'set:funnel_max' for h in self.hits('funnel')))

if __name__ == '__main__':
    unittest.main()



class TheAppIndexed(unittest.TestCase):
    """search.places: everything the app can bring up, best first, each with its link (the owner, 2026-10-20: "index the entire app")."""
    def first(self, s, q): return (search.places(s, q) or [{}])[0].get('href')

    def test_a_capitalised_title_is_found_by_its_word(self):
        """A whitespace helper named _fold, added to store.py, replaced the store's case-fold that search imports: "routines" no longer
        hit "Reports → Routines" and brought up Mail rules (the merge check, 2026-11-27)."""
        s = MemoryStore()
        self.assertEqual(self.first(s, 'routines'), '#report=workflows')
        self.assertEqual(self.first(s, 'sound'), '#settings=config&group=Notifications&key=hand_sound')

    def test_a_setting_by_the_word_that_names_it_and_the_rest_weighs_nothing(self):
        s = MemoryStore()
        self.assertEqual(self.first(s, 'turn off the sound'), '#settings=config&group=Notifications&key=hand_sound')
        self.assertEqual(self.first(s, 'where do I change my signature'), '#settings=config&group=Replies&key=email_signature')
        self.assertEqual(self.first(s, 'the sync interval'), '#settings=config&group=Sync%20%26%20startup&key=poll_minutes')

    def test_a_panel_whose_words_hold_the_word_is_offered_behind_the_settings_never_dropped(self):
        """The owner, 2026-11-10: "login" found the two settings that mention it and not Saved sign-ins - a panel was dropped whenever a
        setting held every word. It joins behind them; the Email signature knob still leads its own question."""
        s, vault = MemoryStore(), '#settings=config&group=Agent%20permissions&key=panel%3Asignins'
        for q in ('login', 'log in', 'sign in', 'password'):
            self.assertIn(vault, [h['href'] for h in search.places(s, q)], q)
            self.assertIn('Saved sign-ins', [h['title'] for h in search._settings(q.split())], q)
        top = [h['title'] for h in search._settings(['login'])]
        self.assertEqual(top[-1], 'Saved sign-ins', 'behind the settings the word found')
        self.assertEqual(self.first(s, 'where do I change my signature'), '#settings=config&group=Replies&key=email_signature')
        self.assertEqual([h['title'] for h in search._settings(['signature'])][0], 'Email signature')

    def test_cards_pages_reports_and_documents(self):
        s = MemoryStore()
        s.save_connector({'Type': 'outlook', 'Name': 'Work mail', 'Active': 1}, 't')
        s.save_doc('soul', '# SOUL', 't')
        sid = s.save_source({'Channel': 'report', 'Address': 'AP ageing', 'Owner': 'o', 'Active': 1, 'ConfigJson': '{"title": "AP ageing weekly"}'}, 'o')
        self.assertEqual(self.first(s, 'linkedin'), '#connector=linkedin')
        self.assertEqual(self.first(s, 'my second outlook'), '#connector=outlook')
        self.assertEqual(self.first(s, 'work mail'), '#connector=outlook')
        self.assertEqual(self.first(s, 'the database card'), '#connector=database')
        self.assertEqual(self.first(s, 'audit log'), '#settings=audit')
        self.assertEqual(self.first(s, 'soul'), '#about=docs&doc=soul')
        self.assertTrue(str(self.first(s, 'AP ageing')).startswith('#report='))
        self.assertEqual(search.places(s, 'zzqx'), [])
        self.assertNotIn('MySQL', ' '.join(h['title'] for h in search.places(s, 'my style')))       # "my" is a whole word
