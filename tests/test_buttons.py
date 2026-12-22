"""THE ONE LIST OF BUTTONS (taskuary/buttons.json): every word the server puts on a button is a label on that list, a removed
button is never drawn, and a sentence names only a button the item it is about actually shows (the owner, 2026-10-17: "if it's
in one code place it's easy to update it later")."""
import json, re, unittest
from pathlib import Path
from unittest import mock

from taskuary import buttons, concierge, counsel, funnel, proposals, toolcatalog, rulebook
from taskuary.store import MemoryStore

LABELS = buttons.labels()
TEMPLATES = Path(counsel.__file__).parent / 'templates'
# the wordings the owner dropped - none may come back as a button's name, in a tool's sentence or in COUNSEL
DROPPED = ('Make a task', 'Take it myself', 'Snooze', 'Hand to agent', 'Regular agent', 'A non-coding agent', 'File it',
           'Silence this sender', 'Block them in Settings', 'Send back to the agent', 'Continue the agent', 'Merge & close', 'Close out',
           'Refresh the draft', 'Redraft it', 'Mark it handled', 'Test the connection', 'Run the report again',
           'Send the answer to the agent', 'Prep me', 'Archive it', 'Handled', 'Push it back', 'Skip until tomorrow', 'Draft a follow-up')
def dropped_in(text: str) -> list:
    return [w for w in DROPPED if w in text] + (['Run it'] if re.search(r'\bRun it\b(?! again)', text) else [])

# one item of every kind the walk carries, in the states whose buttons differ
ITEMS = [
    {'kind': 'review', 'key': 'review:1', 'title': 'Invoice question', 'who': 'Erin Blake', 'mid': 1, 'rid': 1, 'tid': 1, 'draft': True},
    {'kind': 'review', 'key': 'review:2', 'title': 'Invoice question', 'who': 'Erin Blake', 'mid': 2, 'rid': 2, 'tid': 2},
    {'kind': 'action', 'key': 'review:3', 'title': 'Merge the fix', 'mid': 3, 'rid': 3, 'tid': 3, 'draft': True,
     'closeout': proposals.CLOSEOUT['merge_pr'], 'why': 'the agent finished'},
    {'kind': 'action', 'key': 'review:4', 'title': 'Run the import', 'mid': 4, 'rid': 4, 'tid': 4, 'draft': True},
    {'kind': 'agent', 'key': 'task:5', 'title': 'Fix the export', 'tid': 5, 'asking': True, 'tail': ['Which branch?'], 'agent': 'The agent'},
    {'kind': 'agent', 'key': 'task:6', 'title': 'Fix the export', 'tid': 6, 'lane': 'stopped', 'tail': [], 'agent': 'The agent'},
    {'kind': 'agent', 'key': 'task:7', 'title': 'Fix the export', 'tid': 7, 'paused': True, 'why': 'its work is saved', 'tail': []},
    {'kind': 'meeting', 'key': 'meeting:1', 'title': 'Budget review', 'why': 'in an hour'},
    {'kind': 'report', 'key': 'report:1', 'title': 'Weekly spend', 'source_id': 1, 'bad': True},
    {'kind': 'report', 'key': 'report:2', 'title': 'Weekly spend', 'source_id': 2},
    {'kind': 'agentdone', 'key': 'task:8', 'title': 'Fix the export', 'tid': 8, 'mid': 8, 'summary': 'fixed it', 'who': 'Gail Moreno'},
    {'kind': 'wrapup', 'key': 'task:9', 'title': 'Fix the export', 'tid': 9},
    {'kind': 'idea', 'key': 'idea:1', 'title': 'Chase Ray about the lease', 'idea': 1, 'why': 'quiet for a week'},
    {'kind': 'task', 'key': 'task:10', 'title': 'Renew the lease', 'tid': 10},
    {'kind': 'asked', 'key': 'msg:11', 'title': 'Can you send the deck?', 'who': 'Paula Vance', 'mid': 11, 'channel': 'email'},
    {'kind': 'asked', 'key': 'task:12', 'title': 'Can you send the deck?', 'who': 'Paula Vance', 'mid': 12, 'tid': 12, 'lane': 'queued',
     'why_idle': 'Waiting for you. First message from this sender.', 'channel': 'email'},
    {'kind': 'todo', 'key': 'task:13', 'title': 'Send Omar the numbers', 'who': 'Omar Keller', 'mid': 13, 'tid': 13, 'why': 'you promised', 'channel': 'email'},
    {'kind': 'fyi', 'key': 'msg:14', 'title': 'Office closed Friday', 'who': 'Marcus Reed', 'mid': 14, 'channel': 'email'},
    {'kind': 'connection', 'key': 'conn:1', 'title': 'Mail stopped answering'},
    {'kind': 'task', 'key': 'task:15', 'title': 'Lease figures from Ray', 'tid': 15, 'lane': 'forgotten'},
]
def chips(item):
    with concierge.delivering(concierge.PHONE): return concierge.chips_for(None, item)      # the phone's words: the desk's rail draws no Send


class Contract(unittest.TestCase):
    def test_the_json_is_the_contract(self):
        j = json.loads((Path(buttons.__file__).with_name('buttons.json')).read_text(encoding='utf-8'))
        self.assertEqual(set(buttons.VERBS), {k for k in j['verbs'] if not k.startswith('_')})
        self.assertEqual(buttons.label('approve'), j['verbs']['approve']['label'])
        self.assertEqual(buttons.label('approve', 'action'), j['verbs']['approve']['states']['action'])
        self.assertEqual(buttons.label('redraft', 'none'), j['verbs']['redraft']['states']['none'])
        self.assertEqual((buttons.canon('later'), buttons.canon('skip'), buttons.canon('archive'), buttons.canon('done'), buttons.canon('prep')),
                         ('defer', 'defer', 'not_ours', 'close', None))
        self.assertEqual(buttons.canon('reply'), 'reply')
        self.assertEqual(buttons.label('later'), buttons.label('defer'))      # an old word reads as the button it became


class EveryLabelIsOnTheList(unittest.TestCase):
    def test_chips(self):
        with mock.patch.object(concierge, '_on_task', return_value=False):
            for it in ITEMS:
                for c in chips(it): self.assertIn(c['label'], LABELS, (it['kind'], c))
                for c in chips(it): self.assertEqual(c['label'], buttons.label(c['verb'], 'action' if c['label'] == 'Approve' else
                                                                               'none' if c['verb'] == 'redraft' and not it.get('draft') else
                                                                               'fyi' if c['verb'] == 'mine' and it.get('kind') == 'fyi' else None), c)

    def test_state_labels_where_the_state_holds(self):
        with mock.patch.object(concierge, '_on_task', return_value=False):
            act = next(c for c in chips(ITEMS[2]) if c['verb'] == 'approve')
            self.assertEqual(act['label'], buttons.label('approve', 'action'))
            self.assertEqual(next(c for c in chips(ITEMS[3]) if c['verb'] == 'approve')['label'], buttons.label('approve', 'action'))
            self.assertFalse([c for it in ITEMS for c in chips(it) if c['verb'] == 'redraft'], 'no Redraft: other words are his line to its agent')
        self.assertEqual(concierge.closeout_label(ITEMS[2]), buttons.label('approve', 'action'))
        self.assertEqual(proposals.CLOSE_WORD, buttons.label('approve', 'action'))

    def test_proposals_and_the_cards_question(self):
        for v, (_kind, lbl, _s) in concierge.PROPOSALS.items():
            if v in buttons.VERBS: self.assertEqual(lbl, buttons.label(v), v)
        for group, pairs in list(concierge.ALTS.items()) + [('idea', concierge.IDEA_ALTS)]:
            self.assertEqual(tuple(pairs), buttons.choices(group))
            for v, _ in pairs: self.assertIn(v, buttons.VERBS)

    def test_op_labels_that_name_a_button(self):
        ops = [('task.create_from_message', {'kind': k}) for k in ('coding', 'general', 'task')] + \
              [('task.create_from_text', {'kind': k}) for k in ('coding', 'general', 'task')] + \
              [('idea.act', {'verb': v}) for v in ('task', 'agent', 'dismiss', 'dismiss_kind')] + \
              [('preference.exclude_sender', {'scope': 'sender'}), ('item.settle', {'tid': 1}), ('item.settle', {}),
               ('agent.continue', {}), ('report.rerun', {}), ('connection.test', {}), ('task.reopen', {}), ('task.split', {}),
               ('dispatch.prepare', {'kind': 'general'}), ('dispatch.prepare', {'kind': 'coding'}), ('task.complete', {}),
               ('review.approve', {}), ('agent.stop', {}), ('agent.answer', {}), ('message.file', {})]
        for kind, p in ops: self.assertIn(concierge.op_label(kind, p), LABELS, (kind, p))
        self.assertTrue(concierge.op_label('task.defer', {'until': 'monday'}).startswith(buttons.label('defer')))


class NoRemovedButton(unittest.TestCase):
    def test_nowhere(self):
        for v in buttons.REMOVED:
            self.assertFalse(any(v in vs for vs in concierge.CHIPS.values()), v)
            for table in (concierge.PROPOSALS, concierge.CHIP_WORDS, toolcatalog.DECISIONS, concierge.RECEIPTS):
                self.assertNotIn(v, table, v)
            self.assertNotIn(v, concierge.VERBS)
        with mock.patch.object(concierge, '_on_task', return_value=False):
            for it in ITEMS:
                self.assertFalse({c['verb'] for c in chips(it)} & set(buttons.REMOVED), it['kind'])
                self.assertFalse({v['verb'] for v in rulebook.offered(None, it)} & set(buttons.REMOVED), it['kind'])
                # an old word typed promotes the button it became - never itself
                self.assertFalse({c['verb'] for c in concierge.chips_for(None, it, first='later')} & set(buttons.REMOVED))
            self.assertEqual(concierge.chips_for(None, ITEMS[13], first='later')[0]['verb'], 'defer')

    def test_a_typed_removed_word_lands_on_its_button(self):
        self.assertEqual(concierge.canon_verb('done'), 'close')
        self.assertEqual(concierge.canon_verb('coder'), 'coding_agent')
        _, d = concierge.parse_decision('Done.\nCALL: {"kind": "done", "params": {}}')
        self.assertEqual(d['verb'], 'close')


class PhantomGuard(unittest.TestCase):
    """A sentence about an item names only buttons that item shows. Next is left out of the scan: the walk always carries it."""
    def names(self, text, it=None):
        """The buttons a line names. A label inside a longer one ("Send" in "Send to agent") is the longer one, and the item's own
        title ("Send Omar the numbers") names no button - both read as Send once approve's label became that word (2026-10-18)."""
        for own in ((it or {}).get('title'), (it or {}).get('ref')): text = text.replace(own, ' ') if own else text
        found = set()
        for l in sorted(LABELS - {buttons.label('next')}, key=len, reverse=True):
            pat = rf'(?<![\w]){re.escape(l)}(?![\w])'
            if re.search(pat, text): found.add(l); text = re.sub(pat, ' ', text)
        return found

    def test_every_fallback_line(self):
        with mock.patch.object(concierge, '_on_task', return_value=False):
            for it in ITEMS:
                shown = {c['label'] for c in chips(it)}
                for opening in (True, False):
                    line = concierge.fallback(dict(it), opening)
                    self.assertLessEqual(self.names(line, it), shown, (it['kind'], it.get('lane'), line))
                self.assertLessEqual(self.names(concierge._from_you(None, it), it), shown)

    def test_a_held_row_says_its_state_once(self):
        # the phone read "No agent has started on it. Waiting for you. ..." - two heads for one fact; the row's own sentence leads with it
        it = next(i for i in ITEMS if i.get('why_idle'))
        with mock.patch.object(concierge, '_on_task', return_value=False):
            line = concierge.fallback(dict(it), True)
        self.assertIn(f". {it['why_idle']} From you:", line); self.assertNotIn('No agent has started', line)

    def test_the_cannot_lines(self):
        with mock.patch.object(concierge, '_on_task', return_value=True):
            for it in ITEMS:
                shown = {c['label'] for c in chips(it)}
                for v in ('not_ours_kind', 'approve', 'regular_agent', 'coding_agent'):
                    why = concierge.cannot(it, v)
                    self.assertLessEqual(self.names(why, it) - {buttons.label('regular_agent')}, shown, (it['kind'], v, why))

    def test_lane_hints_name_no_button_they_do_not_carry(self):
        for row in funnel._VOCAB['lanes'] + funnel._VOCAB['kinds'] + funnel._VOCAB['states']:
            allowed = {'unjudged': {buttons.label('retriage')}}.get(row['key'], set())    # the task page's own Sort it again
            self.assertLessEqual(self.names(row.get('hint') or ''), allowed, row['key'])

    def test_the_why_not_started_sentences_name_no_button(self):
        s = MemoryStore()
        tid = s.create_task({'Title': 'Fix the export', 'Kind': 'coding', 'Assignee': 'agent:coding'}, 'owner')
        st = funnel.idle_state(s, tid if isinstance(tid, int) else tid['TaskId'])
        self.assertFalse(self.names(st['line']), st['line'])


class TheAssistantIsToldTodaysButtons(unittest.TestCase):
    def test_the_block_names_exactly_the_buttons_it_offers(self):
        b = toolcatalog.block()
        line = b.split('THE BUTTONS BY NAME')[1].split('\n')[1]
        said = set(re.findall(r'"([^"]+)"', line))
        vs = [v for v in list(toolcatalog.DECISIONS) + list(toolcatalog.CHIP_TOOL) if v in buttons.VERBS]
        # ONE LABEL PER BUTTON in the index (the owner, 2026-10-28: trim to fit) - the names it wears in a state are in tools.describe
        self.assertEqual(said, {buttons.label(v) for v in vs})
        self.assertFalse(dropped_in(b))
        for v in vs:
            d = toolcatalog.describe(v if v in toolcatalog.DECISIONS else toolcatalog.CHIP_TOOL[v])
            for w in [buttons.label(v), *(buttons.VERBS[v].get('states') or {}).values()]: self.assertIn(f'"{w}"', d, v)

    def test_each_decision_quotes_only_its_own_button(self):
        for v, text in toolcatalog.DECISIONS.items():
            quoted = set(re.findall(r'"([^"]+)"', text)) & LABELS
            own = {buttons.label(v)} | set((buttons.VERBS.get(v, {}).get('states') or {}).values()) if v in buttons.VERBS else set()
            self.assertLessEqual(quoted, own, v)
            self.assertFalse(dropped_in(text), v)
        for v, text in toolcatalog.PURPOSE.items(): self.assertFalse(dropped_in(text), v)

    def test_no_coding_tool_no_coding_button(self):
        with mock.patch('taskuary.agents.coding_ready', return_value=False):
            self.assertNotIn(buttons.label('coding_agent'), toolcatalog.block(MemoryStore()))
        with mock.patch('taskuary.agents.coding_ready', return_value=True):
            self.assertIn(buttons.label('coding_agent'), toolcatalog.block(MemoryStore()))

    def test_the_contracts_name_no_dropped_word(self):
        for text in (concierge.CONTRACT, concierge.PHONE_CONTRACT, counsel.NO_CODING): self.assertFalse(dropped_in(text))


class Counsel(unittest.TestCase):
    def test_counsel_names_buttons_only_by_their_labels(self):
        text = (TEMPLATES / 'counsel.md').read_text(encoding='utf-8')
        self.assertFalse(dropped_in(text))

    # NOTHING HERE DOES IT IS AN AGENT'S WORK (a walk, 2026-11-18): "pay the invoice" got a look-up, then "there's no payment connection,
    # so the payment hasn't been prepared" - no task, no card, no next step. With no button for it, the ask is handed off


def _mail(s, sender, tid=None, channel='email', who='erin@northwind.example'):
    # sender: the class triage (or the headers) stored on the message - a machine is never read off its address
    return s.add_message({'TaskId': tid, 'ExternalId': f'x{who}{tid}', 'Channel': channel, 'Subject': 'Run failed: CI - main', 'FromEmail': who,
                          'SentAt': '2026-11-10 09:00:00', 'BodyText': 'The run failed.', 'Status': 'routed', 'SenderClass': sender})


class AVerbOnlyWhereItBelongs(unittest.TestCase):
    """THE BUTTONS ARE THE ACTIONS THIS ITEM HAS (the owner, 2026-11-10: "github task resolutions is not email so it should not have reply
    ... THe buttons should reflect the actions on this type of task of course.. fix this globally"). Each verb's precondition is a fact of the
    item, checked in one place (concierge.cannot) that the row's buttons, the chips and the routes that act all ask."""
    def task(self, sender, channel='email'):
        s = MemoryStore(); tid = s.create_task({'Title': 'CI failed on main', 'Kind': 'general', 'Status': 'open'}, 't')
        mid = _mail(s, sender, tid, channel); return s, {'kind': 'task', 'key': f'task:{tid}', 'title': 'CI failed on main', 'tid': tid, 'mid': mid}

    def row(self, s, it):
        with mock.patch('taskuary.capabilities.has_ai', return_value=False), mock.patch.object(concierge, '_on_task', return_value=False):
            return {b['verb'] for b in concierge.row_buttons(s, it)}

    def test_reply_only_where_somebody_reads_one(self):
        s, person = self.task('person')
        self.assertEqual(concierge.cannot(person, 'reply', s), '')
        self.assertIn('reply', self.row(s, person))         # no AI: the row's own Reply stands, folded (concierge._shows)
        for sender in ('automated', 'bulk'):
            s, notice = self.task(sender)
            why = concierge.cannot(notice, 'reply', s)
            self.assertTrue(why and 'nobody' in why.lower(), why)
            self.assertNotIn('reply', self.row(s, notice))
            self.assertNotIn('reply', {c['verb'] for c in concierge.chips_for(s, notice | {'kind': 'asked'}, first='reply')})
        # ...nor on the owner's own note: nobody but the owner is behind it
        s = MemoryStore(); tid = s.create_task({'Title': 'Renew the lease', 'Kind': 'general', 'Status': 'open'}, 't')
        own = _mail(s, None, tid, channel='own')
        self.assertTrue(concierge.cannot({'kind': 'task', 'tid': tid, 'mid': own, 'title': 'Renew the lease'}, 'reply', s))

    def test_a_message_with_no_task_the_same(self):
        s = MemoryStore()
        for sender, owed in (('person', True), ('automated', False)):
            it = {'kind': 'asked', 'key': 'msg:1', 'title': 'Can you look?', 'mid': _mail(s, sender, who=f'{sender}@vendor.example')}
            self.assertEqual(not concierge.cannot(it, 'reply', s), owed, sender)

    def test_the_rail_item_says_whether_a_reply_is_read(self):
        """The cards draw their own Reply from the item (an FYI batch's line, a message card): the server says it, the page only reads it."""
        s = MemoryStore(); funnel.invalidate(); funnel.forget_states(); funnel._CACHE.update(cands_at=0.0, cands=[])
        p, n = _mail(s, 'person', who='erin@northwind.example'), _mail(s, 'automated', who='builds@codehost.example')
        for mid in (p, n): s.add_route(mid, None, 'file', None, 'for your information', [], 'triage')
        items = {i.get('mid'): i for i in funnel.build(s)['items']}
        self.assertEqual((items[p].get('replies'), items[n].get('replies')), (True, False))
        # ...and the card the table draws keeps it - an FYI batch's line, a WhatsApp one too: its Reply beside Send to agent
        wa = s.add_message({'Channel': 'whatsapp', 'ExternalId': 'wa1', 'FromEmail': '+15550100', 'Subject': 'Saw the home page', 'SentAt': '2026-11-10 09:00:00',
                            'BodyText': 'Saw the home page.', 'Status': 'routed', 'SenderClass': 'person'})
        s.add_route(wa, None, 'file', None, 'for your information', [], 'triage'); funnel.invalidate()
        items = {i.get('mid'): i for i in funnel.build(s)['items']}
        _, _, batch = concierge._fyi_card({}, [items[p], items[n], items[wa]], {})
        self.assertEqual([i.get('replies') for i in batch['items']], [True, False, True])
        self.assertEqual([i.get('own_reply') for i in batch['items']], [True] * 3)      # ...his own box is on each (the owner, 2026-12-22)

    def test_every_fyi_has_reply_and_make_it_a_task(self):
        """The owner, 2026-12-22: "still don't see make a task and reply on every single fyi": a person's, a machine's, a suspicious one and a
        chat's alike, alone and in a handful. The phone, which has no box of his, keeps no reply to a machine."""
        s = MemoryStore()
        rows = [_mail(s, 'person', who='erin@northwind.example'), _mail(s, 'automated', who='builds@codehost.example'), _mail(s, 'automated', who='alerts@vendor.example')]
        its = [{'kind': 'fyi', 'key': f'msg:{m}', 'mid': m, 'title': 'News', 'channel': 'email'} for m in rows]
        its[2]['danger'] = 'Wants Alex to sign in on a look-alike page.'
        for it in its:
            self.assertEqual([c['verb'] for c in concierge.chips_for(s, it)], ['reply', 'mine', 'regular_agent', 'next'], it)
        with concierge.delivering('phone'):
            self.assertNotIn('reply', [c['verb'] for c in concierge.chips_for(s, its[1])])
        self.assertFalse(concierge.own_box(its[0] | {'channel': 'assistant'}), 'nobody sent it')

    def test_an_idea_verb_never_on_an_fyi_batch(self):
        """The owner, 2026-11-10, over an FYI batch whose bar read "No more ideas like this": an idea's own put-down belongs to an idea."""
        batch = {'kind': 'fyis', 'key': 'fyis:msg:1,msg:2', 'title': '2 fyi', 'items': [{'key': 'msg:1', 'mid': 1}, {'key': 'msg:2', 'mid': 2}]}
        idea = {'kind': 'idea', 'key': 'idea:1', 'title': 'Chase Ray about the lease', 'idea': 1}
        self.assertTrue(concierge.cannot(batch, 'not_ours_kind'))
        self.assertEqual(concierge.cannot(idea, 'not_ours_kind'), '')
        self.assertNotIn('not_ours_kind', {c['verb'] for c in concierge.chips_for(None, batch, first='not_ours_kind')})
        self.assertNotIn('not_ours_kind', {c['verb'] for c in rulebook.offered(None, batch)})

if __name__ == '__main__': unittest.main()
