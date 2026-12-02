"""Typed words in the Assistant, after the owner's rulings on the 2026-10-01 press audit:

1. typed words that ask for an agent START it (the owner, 2026-11-02: "why can't assistant start an agent. i'm okay with that. it
   itself should not be the agent" - superseding 2026-10-01's "never"): a new job is written up in New and its Send to agent pressed;
2. the assistant only offers or runs actions that are real buttons for the item on the table - "what is this about?"
   over a report came back as a "File it" card, and File it is not a button a report has;
3. a typed question reads the item on the table first, another task when the words name one, and a search when they
   ask to find one - and naming a task by its person and subject finds it ("Omar's Spendly lockout" matched nothing,
   because the search wanted the literal phrase);
4. an idea or a meeting has no thread and no task, and the model invented TQ refs for it - it is told so, and a
   reference that does not exist is never put in front of the owner.
"""
import json, unittest
from unittest import mock

from taskuary import concierge, funnel, lookups, operations, terminal
import tests.test_assistant_reactions as T
from tests.test_table_context import ask, call, scripted, two_tasks


def an_idea(s, text='The Payworth contract auto-renews on 15 Oct and nobody has reviewed the seat count - review it?'):
    s.upsert_idea({'key': 'idea:payworth', 'kind': 'idea', 'text': text, 'sig': 'p', 'action': {}}, T.ago(hours=1))
    return next(i for i in T.pile(s) if i.get('kind') == 'idea')


def a_report(s):
    s.save_source({'Channel': 'report', 'Address': 'Nightly AR aging', 'Owner': 'o', 'Active': 1,
                   'ConfigJson': json.dumps({'type': 'agent', 'title': 'Nightly AR aging'})}, 'o')
    m = s.add_message({'ExternalId': 'r1', 'Channel': 'report', 'SourceName': 'Nightly AR aging', 'Subject': 'Nightly AR aging - 214 open invoices',
                       'FromName': 'Nightly AR aging', 'SentAt': T.ago(1), 'BodyText': 'Open invoices: 214 (up from 198).', 'Status': 'feed'})
    s.add_route(m, None, 'feed', None, 'a report you set up', [], 'feed')
    return next(i for i in T.pile(s) if i.get('kind') == 'report')


def tasks(s): return len(s.list_tasks())


class TypedWordsStartAnAgent(unittest.TestCase):
    def test_an_agent_asked_for_over_an_idea_is_new_work_pressed_for_the_owner(self):
        s = T.store()
        s.upsert_agent('researcher', 'research', 'cli', json.dumps({'cmd': 'claude'}))
        item, before = an_idea(s), tasks(s)
        llm, _ = scripted('I would have it researched.\n' + call('regular_agent', text='review the Payworth seat count', **{'as': 'researcher'}))
        with mock.patch('taskuary.capabilities.has_ai', return_value=True), mock.patch('taskuary.general.start_session'), mock.patch('taskuary.server.store', s):
            out = ask(s, 'what should I do next?', item['key'], llm)
        self.assertNotIn('proposal', out); self.assertNotIn('new', out)
        self.assertTrue(out['say'].startswith('Started TQ-'), out['say'])                   # started on a task of its own, and opened
        self.assertEqual(tasks(s), before + 1); self.assertTrue(out['open'].startswith('#task='))

    def test_on_a_phone_a_typed_hand_off_starts_at_once_and_an_unclear_checkout_waits_for_the_pick(self):
        s = T.store()
        s.upsert_agent('researcher', 'research', 'cli', json.dumps({'cmd': 'claude'}))
        token = concierge.DELIVERY.set(concierge.PHONE)
        try:
            with mock.patch.object(terminal, 'live_sessions', return_value=[]):
                llm, _ = scripted('CALL: ' + json.dumps({'kind': 'task.create_from_text', 'params': {'kind': 'general', 'text': 'find what the CLI Anything project does'}}))
                out = concierge.say(s, 'have an agent find out what CLI Anything does', llm=llm)
                self.assertTrue(out['proposal'].get('auto'), out['proposal'])
                self.assertNotIn(concierge.WAITS, out['say'])
                s.upsert_agent('coding', 'coding', 'cli', json.dumps({'cmd': 'claude', 'cwd_map': {'northwind/ledger': 'C:/x/l', 'northwind/portal': 'C:/x/p'}}))
                llm, _ = scripted('CALL: ' + json.dumps({'kind': 'task.create_from_text', 'params': {'kind': 'coding', 'text': 'fix the login crash'}}))
                with mock.patch.object(concierge, '_coding', return_value=True):
                    out = concierge.say(s, 'have a coding agent fix the login crash', llm=llm)
                self.assertFalse(out['proposal'].get('auto'), 'which checkout is still to pick')
        finally: concierge.DELIVERY.reset(token)

    def test_a_new_hand_off_with_a_named_checkout_is_pressed_on_new(self):
        s = T.store()
        s.save_doc('soul', '# SOUL.md\n## Repository map\n- **northwind/ledger**: the ledger app\n', 'owner')
        s.upsert_agent('coding', 'coding', 'cli', json.dumps({'cmd': 'claude', 'cwd_map': {'northwind/ledger': 'C:/x/ledger'}}))
        llm, _ = scripted('CALL: ' + json.dumps({'kind': 'task.create_from_text', 'params': {'kind': 'coding', 'text': 'fix the login crash', 'repo': 'ledger'}}))
        with mock.patch.object(terminal, 'live_sessions', return_value=[]), mock.patch('taskuary.capabilities.can_code', return_value=True),              mock.patch('taskuary.ingest._spawn'), mock.patch('taskuary.server.store', s), mock.patch('taskuary.capabilities.has_ai', return_value=True):
            out = concierge.say(s, 'start a coding agent on ledger to fix the login crash', llm=llm)
        self.assertNotIn('proposal', out); self.assertNotIn('new', out)
        t = s.get_task(int(out['open'].split('=')[1]))
        self.assertIn('repo:ledger', str(t.get('Tags')))      # the checkout the ask named goes with it

    def test_continue_session_in_words_is_a_card_but_the_button_still_runs_at_once(self):
        self.assertIn('continue', concierge.AGENT_STARTS)
        self.assertIn('continue', concierge.AUTO)        # the chip under the composer is a press: it runs


class OnlyRealButtons(unittest.TestCase):
    def test_a_question_over_a_report_is_answered_not_filed(self):
        s = T.store(); item = a_report(s)
        llm, _ = scripted("It is your AR aging report: 214 open invoices, up from 198.\n" + call('message.file'))
        out = ask(s, 'what is this about?', item['key'], llm)
        self.assertIsNone(out.get('proposal'), 'File it is not a button a report has')
        self.assertIn('214 open invoices', out['say'])
        self.assertIsNone(concierge.open_proposal(s, concierge.general.dock_task(s, 'owner')[0]['TaskId']))

    def test_a_decision_that_is_not_a_button_falls_back_to_words(self):
        s = T.store(); item = a_report(s)
        llm, seen = scripted(call('not_ours'), 'It is the nightly AR aging report - 214 open invoices.')
        out = ask(s, 'what is this about?', item['key'], llm)
        self.assertIsNone(out.get('proposal'))
        self.assertIn('214 open invoices', out['say'])
        self.assertIn('not one of', seen[-1])

    def test_a_real_button_is_still_offered(self):
        s, a, b, item = two_tasks()
        item = dict(item)
        # ...a move that is not a put-down (those are pressed now, typed-put-down-acts): Remind me is lit, not run
        llm, _ = scripted('CALL: {"kind": "button.light", "params": {"button": "defer"}}')
        out = ask(s, 'remind me about this one', item['key'], llm)
        self.assertEqual(out['light']['verb'], 'defer', 'Remind me is a button on its row - lit, not run')

    def test_a_chip_the_task_view_does_not_draw_is_not_lit(self):
        # a mail with a task behind it is drawn as the task's view, whose row has no Not ours - it was lit there over nothing (verify,
        # 2026-10-19); the model answers in words instead
        s, a, b, item = two_tasks()
        llm, seen = scripted(call('not_ours'), 'That one is a task now - Mark done or Remind me are its moves.')
        out = ask(s, 'not ours', dict(item)['key'], llm)
        self.assertNotIn('light', out)
        self.assertIn('Mark done', out['say'])


class ANamedTaskIsFound(unittest.TestCase):
    def test_the_timeline_finds_a_task_by_its_person_and_subject_words(self):
        s, a, b, item = two_tasks()
        from tests import fake_embed           # by MEANING (embeddings), never a count of shared word stems (2026-10-28)
        meaning = fake_embed.meaning({'lockout': ['Spendly lockout', 'Spendly locked me out']})
        meaning.__enter__(); self.addCleanup(meaning.__exit__, None, None, None)
        hits = concierge.search_timeline(s, {'contains': "Omar's Spendly lockout"})
        self.assertTrue(hits, 'the literal phrase is not in the mail; its person and subject are')
        self.assertEqual(hits[0]['ref'], f'TQ-{a:04d}')
        with mock.patch.object(s, 'message_search', return_value=None):        # a store with no index scans the feed the same way
            self.assertEqual(concierge.search_timeline(s, {'contains': "Omar's Spendly lockout"})[0]['ref'], f'TQ-{a:04d}')
        self.assertEqual(concierge.search_timeline(s, {'contains': 'quarterly budget forecast'}), [])

    def test_tasks_list_finds_it_the_same_way(self):
        s, a, b, item = two_tasks()
        # by MEANING (embeddings), never a count of shared word stems (2026-10-28)
        from tests import fake_embed
        with fake_embed.meaning({'lockout': ['Spendly lockout', 'Spendly locked me out']}):
            out = lookups.tasks_list(s, {'contains': 'Omar Spendly lockout'})
        self.assertTrue(out.startswith(f'TQ-{a:04d}'), out)
        with fake_embed.no_embedder(): self.assertIn('No open tasks match', lookups.tasks_list(s, {'contains': 'Omar Spendly lockout'}))

    def test_the_turn_is_told_to_read_the_table_first_then_a_named_task_then_search(self):
        s = T.store(); item = an_idea(s)
        systems, seen = [], []
        def llm(system, user, **kw): systems.append(system); seen.append(user); return 'The seat count.'
        ask(s, "what's left to do?", item['key'], llm)
        # said ONCE, in the instructions the conversation is launched with (concierge.TURN_GUIDE), not again on every turn
        self.assertIn('"it" and "this" are the item on the table', systems[0])
        self.assertIn('task.read reads another task', systems[0])
        self.assertNotIn('"it" and "this" are the item on the table', seen[0])


class NoThreadNoInventedRefs(unittest.TestCase):
    def test_an_idea_is_said_to_have_no_thread_and_no_task(self):
        s = T.store(); item = an_idea(s)
        llm, seen = scripted('It is about the Payworth seat count.')
        ask(s, 'summarize the thread', item['key'], llm)
        self.assertIn('no thread and no task', seen[0])

    def test_a_reference_that_does_not_exist_never_reaches_the_owner(self):
        s = T.store(); item = an_idea(s)
        llm, seen = scripted('There is no task TQ-0123 - which do you mean?\nOPTIONS: TQ-0123 | the item on the table',
                             'Nobody asked - the Advisor raised it: the Payworth renewal is close.')
        out = ask(s, 'who asked and when?', item['key'], llm)
        self.assertNotIn('TQ-0123', out['say'] + ' '.join(out['options']))
        self.assertIn('TQ-0123', seen[-1])

    def test_a_reference_the_owner_named_himself_may_be_answered_about(self):
        s = T.store(); item = an_idea(s)
        llm, seen = scripted('There is no task TQ-0999 - that number was never used.')
        out = ask(s, 'what happened with TQ-0999?', item['key'], llm)
        self.assertIn('TQ-0999', out['say'])
        self.assertEqual(len(seen), 1)

    def test_a_look_up_of_a_task_that_does_not_exist_says_the_table_has_none(self):
        s = T.store(); item = an_idea(s)
        llm, seen = scripted(call('task.read', ref='TQ-0123'), 'It is the Payworth seat count.')
        ask(s, "what's the latest on it?", item['key'], llm)
        self.assertIn('no thread and no task', seen[1])


if __name__ == '__main__': unittest.main()


# A FILE WITH THE WORDS GOES WITH THE JOB THEY START (the stress round of New's attachments): New's first box is one Assistant turn, and a PDF
# attached there reached the Assistant's model - but the task it started carried his typed words alone (his_words), so the agent on that
# task never heard of the file, nothing was copied into its folder, and his line drew no pill
class AFileGoesWithTheJob(unittest.TestCase):
    def test_a_file_attached_to_the_words_is_the_started_tasks_own(self):
        from taskuary import config, conversation, general, outputs, ownwork
        s = T.store()
        s.upsert_agent('researcher', 'research', 'cli', json.dumps({'cmd': 'claude'}))
        d = config.home() / 'attachments' / 'prompt' / '209902'; d.mkdir(parents=True, exist_ok=True)
        pdf = d / '20990228-101010-abc123-q3 census.pdf'; pdf.write_bytes(b'%PDF-1.4 census'); self.addCleanup(pdf.unlink, missing_ok=True)
        llm, _ = scripted('CALL: ' + json.dumps({'kind': 'task.create_from_text', 'params': {'kind': 'general', 'text': 'Summarise the attached Q3 census for Erin Blake'}}))
        with mock.patch('taskuary.capabilities.has_ai', return_value=True), mock.patch('taskuary.general.start_session'), \
                mock.patch('taskuary.server.store', s), mock.patch.object(terminal, 'live_sessions', return_value=[]):
            out = concierge.say(s, 'summarise this for Erin', llm=llm, images=[str(pdf)])
        tid = int(out['open'].split('=')[1])
        kept = outputs.folder(tid) / 'q3 census.pdf'
        self.assertTrue(kept.is_file(), 'the file is in the task folder')
        from taskuary.store import files_of
        self.assertEqual(files_of(s.get_task(tid)), [str(kept)], 'the task keeps it, beside his words, where its agent can read it')
        # ...its session opens (ownwork.ensure) and its first turn is heard: the chat opens on his words, the file a pill on them (chatlog.opener)
        import time
        from taskuary import chatlog
        ownwork.ensure(s, tid); chatlog.heard(s, tid, [('turn', 'first')], time.time())
        line = next(x for x in conversation.items(s, tid)['items'] if x['kind'] == 'line')
        self.assertEqual((line['text'], line['files']), ('summarise this for Erin', [str(kept)]))
        self.assertEqual(s.get_task(tid)['Title'][:9], 'Summarise', 'a title made of his words, never of a path')
        self.assertIn(str(kept), general.prompt_parts(s, tid)[2], "the agent's own prompt names it")

    def test_a_new_task_asked_on_the_phone_starts_titled_by_what_it_is(self):
        """Walk 9 (44): "start a new task find a dentist near the office" on the phone - the task was titled with his wrapper words
        ('Start a new task "find a dentist ..."') and an extra yes asked before anything was made. A start is titled by the job the words
        name, and on the phone it is made at once: his ask is his go-ahead. The model's to-do word is `todo` - the tool's word for it was
        "task", the very word he uses for any job."""
        s = T.store()
        for kind, text in (('general', 'Find a dentist near the office'), ('todo', 'Book a dentist near the office')):
            self.made_at_once(s, kind, text)

    def made_at_once(self, s, kind, text):
        llm, _ = scripted('CALL: ' + json.dumps({'kind': 'task.create_from_text', 'params': {'kind': kind, 'text': text}}))
        with mock.patch('taskuary.capabilities.has_ai', return_value=True), mock.patch('taskuary.general.start_session'), \
                mock.patch('taskuary.server.store', s), mock.patch.object(terminal, 'live_sessions', return_value=[]), \
                concierge.delivering(concierge.PHONE):
            out = concierge.say(s, f'start a new task "{text.lower()}"', llm=llm, actor='owner-whatsapp')
            from taskuary import remote_assistant
            said = remote_assistant.carry_out(s, out, None)
        self.assertTrue((out.get('proposal') or {}).get('auto'), out.get('say'))
        made = [t for t in s.list_tasks() if t.get('Title') == text]
        self.assertEqual(len(made), 1, (said, [t['Title'] for t in s.list_tasks()]))
        self.assertNotIn('Nothing happens until you say yes', said)

    def test_a_file_attached_to_a_message_goes_on_its_task_and_its_ask(self):
        from taskuary import config, outbox, outputs
        s = T.store()
        d = config.home() / 'attachments' / 'prompt' / '209902'; d.mkdir(parents=True, exist_ok=True)
        pdf = d / '20990228-101011-abc124-q3 census.pdf'; pdf.write_bytes(b'%PDF-1.4 census'); self.addCleanup(pdf.unlink, missing_ok=True)
        llm, _ = scripted('CALL: ' + json.dumps({'kind': 'task.create_from_text', 'params': {'kind': 'send', 'channel': 'email',
                                                                                          'to': 'erin@northwind.example', 'text': 'The Q3 census, attached'}}))
        from taskuary import general
        with mock.patch('taskuary.capabilities.send_refusal', return_value=''), mock.patch.object(concierge, 'start_refusal', return_value=''), \
                mock.patch.object(general, 'to_agent', return_value='started'), mock.patch('taskuary.server.store', s), \
                mock.patch.object(terminal, 'live_sessions', return_value=[]):
            out = concierge.say(s, 'send this to erin@northwind.example', llm=llm, images=[str(pdf)])
        tid = int(out['open'].split('=')[1])
        kept = outputs.folder(tid) / 'q3 census.pdf'
        self.assertTrue(kept.is_file(), 'the file is in the task folder')
        from taskuary.store import files_of
        self.assertEqual(files_of(s.get_task(tid)), [str(kept)], 'his ask keeps the file beside his words')
        self.assertEqual(next(m for m in s.list_messages(tid) if outbox.is_ask(m))['BodyText'], 'The Q3 census, attached', 'his ask is his words, no path')

    def test_a_chat_messages_title_is_his_words_not_the_file_block(self):
        from taskuary import outbox
        s = T.store()
        from taskuary import general
        with mock.patch('taskuary.capabilities.send_refusal', return_value=''), mock.patch.object(general, 'to_agent', return_value='started'):
            o = outbox.compose(s, 'whatsapp', 'erin', 'see this')
        self.assertEqual(s.get_task(o['taskId'])['Title'], 'see this')
        with mock.patch('taskuary.capabilities.send_refusal', return_value=''), mock.patch.object(general, 'to_agent', return_value='started'):
            o = outbox.compose(s, 'whatsapp', 'erin', 'see this', files=['/x/q3.pdf'])
        self.assertEqual(s.get_task(o['taskId'])['Title'], 'see this')
