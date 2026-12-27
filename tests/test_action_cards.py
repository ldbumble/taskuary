"""Each connector declares what its act's card looks like (the owner, 2026-11-05: "each connector should have settings what the action
view looks like no?"): the catalogue names the fields a card shows, which the owner may change before the press, which the agent may name,
and the per-connection defaults; one card draws them. LinkedIn end to end: the connection's defaults fill the agent's proposal, the owner's
change on the card is what goes, and "Save as draft" saves it in LinkedIn's draft state. LinkedIn's HTTP is stubbed - nothing leaves.
"""
import json, unittest
import pytest
from unittest import mock
from fastapi.testclient import TestClient
from taskuary import config, connectorcatalog as cat, docsync, guard, linkedin, proposals, scopes, server, verdicts
from taskuary.reports import REGISTRY, card_of

c = TestClient(server.app)
SRV = config.load()['server']
TYPES = {'text', 'line', 'money', 'image', 'choice', 'people', 'files'}


def agent(tid): return {'X-Taskuary-Token': SRV['agent_token'], guard.TASK_HDR: guard.task_proof(SRV, tid)}


class TheCatalogueDeclares(unittest.TestCase):
    def test_every_declared_act_is_well_formed(self):
        acts = [(card, a) for card in cat.cards() for a in card.get('actions') or []]
        self.assertGreaterEqual({card['type'] for card, _ in acts}, {'linkedin', 'bluesky', 'mastodon', 'outlook', 'gmail', 'teams', 'slack', 'jira'})
        for card, a in acts:
            self.assertIn(a['road'], ('run_tool', 'reply'), card['type'])
            self.assertTrue(a.get('press') and a.get('done') and a.get('undone'), card['type'])
            if a['road'] == 'run_tool':     # a run_tool card's tool is a real executor on this card, one whose call reaches somebody
                self.assertIn(a['tool'], REGISTRY); self.assertEqual(card_of(a['tool']), card['type']); self.assertIn(a['tool'], scopes.REACHES)
            for f in a['fields']:
                self.assertIn(f['type'], TYPES, f)
                if f['type'] == 'choice': self.assertIn(str(f.get('default')), [str(x['value']) for x in f['choices']], f)
                if f.get('setting'): self.assertEqual(f['type'], 'choice', f)   # a default is a pick, never words

    def test_linkedin_declares_audience_and_post_now_or_draft(self):
        a = cat.action_for('linkedin_post')
        self.assertEqual((a['card'], a['press']), ('linkedin', 'Post to LinkedIn'))
        self.assertEqual([f['key'] for f in a['fields']], ['text', 'image', 'visibility', 'publish'])
        self.assertEqual([x['label'] for x in cat.field(a, 'visibility')['choices']], ['Anyone', 'Connections only'])
        draft = next(x for x in cat.field(a, 'publish')['choices'] if x['value'] == 'draft')
        self.assertEqual(draft['press'], 'Save as draft')
        self.assertEqual(cat.text_key(cat.action_for('jira_comment')), 'body')
        self.assertIsNone(cat.action_for('sharepoint_save'))


class Defaults(unittest.TestCase):
    P = {'action': 'run_tool', 'type': 'linkedin_post', 'text': 'Hi'}

    def test_post_proposal_preserves_poll_and_never_downgrades_it_to_text(self):
        data = {'network': 'linkedin', 'text': 'Inbox labels', 'poll': {
            'question': 'What would you change?', 'options': ['Keep', 'Rename', 'Merge', 'Add']}}
        p = proposals.post_of(data)
        self.assertEqual(p['poll_option_4'], 'Add')
        self.assertEqual(p['poll_question'], data['poll']['question'])
        self.assertNotIn('poll_duration', cat.with_defaults(self.P, {}))
        self.assertFalse([f['key'] for f in cat.action_for('linkedin_post', self.P)['fields'] if f['key'].startswith('poll_')], 'an ordinary post has no poll boxes')
        self.assertIn('poll_option_4', [f['key'] for f in cat.action_for('linkedin_post', p)['fields']])
        for bad in [{'network': 'x'}, {'media': 'photo.png'}, {'poll': {}}, {'poll': {**data['poll'], 'options': ['Just one']}}]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                proposals.post_of({**data, **bad})

    def test_the_connections_default_fills_what_the_agent_left_out(self):
        self.assertEqual(cat.with_defaults(self.P, {})['visibility'], 'PUBLIC')             # the catalogue's
        got = cat.with_defaults(self.P, {'default_visibility': 'CONNECTIONS', 'default_publish': 'draft'})
        self.assertEqual((got['visibility'], got['publish']), ('CONNECTIONS', 'draft'))
        self.assertEqual(cat.with_defaults({**self.P, 'visibility': 'PUBLIC'}, {'default_visibility': 'CONNECTIONS'})['visibility'], 'PUBLIC')
        self.assertEqual(cat.with_defaults(self.P, {'default_visibility': 'EVERYONE'})['visibility'], 'PUBLIC')   # a stray value is no default

    def test_the_owner_changes_only_what_the_card_declares_editable(self):
        self.assertEqual(cat.owner_edits(self.P, {'visibility': 'CONNECTIONS'})['visibility'], 'CONNECTIONS')
        for bad in ({'connector_id': 9}, {'image': 'x.png'}, {'type': 'bluesky_post'}, {'visibility': 'EVERYONE'}):
            with self.assertRaises(ValueError): cat.owner_edits(self.P, bad)

    def test_a_tracker_comments_box_is_its_body(self):
        p = {'action': 'run_tool', 'type': 'jira_comment', 'item': 'NW-12', 'body': 'Done.'}
        self.assertEqual(proposals._edited(p, 'Done - the fix is out.')['body'], 'Done - the fix is out.')


class LinkedIn:
    "LinkedIn's HTTP, stubbed: every call recorded, none leaves the machine."
    def __init__(self): self.calls = []
    def get(self, url, **kw):
        self.calls.append(('GET', url)); return mock.Mock(ok=True, json=lambda: {'sub': 'ALEX1', 'name': 'Alex Doyle'})
    def post(self, url, **kw):
        self.calls.append(('POST', url, kw.get('json'))); return mock.Mock(ok=True, headers={'x-restli-id': 'urn:li:share:42'}, json=lambda: {})
    def posted(self): return [x[2] for x in self.calls if x[0] == 'POST' and x[1].endswith('/rest/posts')]


def stubbed(net): return mock.patch.multiple(linkedin.requests, get=net.get, post=net.post)


class TheExecutor(unittest.TestCase):
    def test_save_as_draft_is_linkedins_draft_state_with_no_feed_link(self):
        net = LinkedIn()
        with stubbed(net):
            out = linkedin.run_linkedin_post({'token': 't', 'text': 'Hi', 'author': 'urn:li:person:a', 'publish': 'draft', 'visibility': 'CONNECTIONS'})
        sent = net.posted()[0]
        self.assertEqual((sent['lifecycleState'], sent['visibility']), ('DRAFT', 'CONNECTIONS'))
        self.assertEqual((out['rows'][0]['url'], out['rows'][0]['publish']), ('', 'draft'))

    def test_post_now_is_published(self):
        net = LinkedIn()
        with stubbed(net): linkedin.run_linkedin_post({'token': 't', 'text': 'Hi', 'author': 'urn:li:person:a'})
        self.assertEqual(net.posted()[0]['lifecycleState'], 'PUBLISHED')
        with self.assertRaises(RuntimeError): linkedin.run_linkedin_post({'token': 't', 'text': 'Hi', 'author': 'a', 'publish': 'later'})


class OnePress(unittest.TestCase):
    def setUp(self):
        s = server.store
        self.tid = s.create_task({'Title': 'A post about the spring hiring fair', 'Kind': 'general', 'Status': 'open'}, 'owner')
        self.card = s.get_connector_by_type('linkedin')
        s.save_connector({'ConnectorId': self.card['ConnectorId'], 'Active': 1, 'Secret': 'tok', 'ConfigJson': json.dumps(
            {'member_name': 'Alex Doyle', 'default_visibility': 'CONNECTIONS', 'default_publish': 'draft'})}, 'linkedin')

    def tearDown(self): server.store.save_connector({'ConnectorId': self.card['ConnectorId'], 'Active': 0, 'ConfigJson': '{}'}, 'test')

    def propose(self, **kw):
        r = c.post('/api/agent/propose', headers=agent(self.tid), json={'task_id': self.tid, 'action': 'run_tool', 'type': 'linkedin_post',
                                                                         'connector_id': self.card['ConnectorId'], **kw})
        self.assertEqual(r.status_code, 200, r.text)
        return server.store.get_review(r.json()['review'])

    def test_native_poll_uses_the_reviewed_choices(self):
        net = LinkedIn()
        with stubbed(net):
            rv = self.propose(text='Inbox labels', poll={'question': 'Keep them?', 'options': ['Yes', 'No']})
            p = json.loads(rv['DraftText'])
            self.assertEqual(p['poll_duration'], 'SEVEN_DAYS')
            self.assertEqual(net.calls, [])
            r = c.post(f"/api/reviews/{rv['ReviewId']}/decide", json={'verb': 'approve', 'shown': p,
                       'final_text': 'Our inbox labels', 'fields': {'publish': 'now', 'poll_duration': 'THREE_DAYS',
                       'poll_option_2': 'Rename', 'poll_option_3': 'Merge', 'poll_question': 'Which change?'}})
        self.assertTrue(r.json()['ok'], r.text)
        sent, = net.posted()
        self.assertEqual(sent['commentary'], 'Our inbox labels')
        self.assertEqual(sent['content'], {'poll': {'question': 'Which change?', 'options': [{'text': x} for x in ['Yes', 'Rename', 'Merge']],
                                                    'settings': {'duration': 'THREE_DAYS'}}})

    def test_browser_poll_skips_the_text_only_composer_and_hands_over_the_edit(self):
        rv = self.propose(text='Inbox labels', publish='now', poll={'question': 'Keep them?', 'options': ['Yes', 'No']})
        p = json.loads(rv['DraftText'])
        with mock.patch('taskuary.sitepost.start') as plain, mock.patch('taskuary.general.to_agent', return_value='told') as tell:
            def send(**kw): return proposals.via_browser(server.store, rv['ReviewId'], 'Inbox labels', **kw)
            self.assertIn('is connected', send(shown=p)['why'])          # a connected poll has one road, its connection
            off = mock.patch('taskuary.outbound.review_connect', return_value={'label': 'Connect LinkedIn'}); off.start(); self.addCleanup(off.stop)
            self.assertFalse(send(shown={**p, 'poll_question': 'Stale?'})['ok'])
            self.assertFalse(send(fields={'poll_option_2': 'yes'})['ok'])
            self.assertFalse(send(fields={'publish': 'draft'})['ok'])
            tell.assert_not_called()
            self.assertTrue(send(shown=p, fields={'poll_option_2': 'Change'})['ok'])
            plain.assert_not_called()
            words = tell.call_args.args[2]
            self.assertIn('Change', words)
            self.assertIn('SEVEN_DAYS', words)
            self.assertIn('Keep them?', words)

    def test_defaults_fill_the_proposal_and_the_owners_change_is_what_goes(self):
        net = LinkedIn()
        with stubbed(net):
            rv = self.propose(text='Northwind is at the spring hiring fair on Friday.')
            p = json.loads(rv['DraftText'])
            self.assertEqual((p['visibility'], p['publish']), ('CONNECTIONS', 'draft'))        # the connection's own defaults
            card = next(x for x in c.get(f'/api/tasks/{self.tid}/assistant').json()['cards'] if x['ReviewId'] == rv['ReviewId'])
            self.assertEqual((card['network'], card['as'], card['post']['publish']), ('LinkedIn', 'Alex Doyle', 'draft'))
            self.assertEqual(net.calls, [])                                                     # nothing reached LinkedIn before the press
            r = c.post(f"/api/reviews/{rv['ReviewId']}/decide", json={'verb': 'approve', 'final_text': 'See you Friday at the fair.',
                                                                      'fields': {'publish': 'now'}})
        self.assertTrue(r.json()['ok'], r.text)
        sent = net.posted()[0]
        self.assertEqual((sent['commentary'], sent['visibility'], sent['lifecycleState']), ('See you Friday at the fair.', 'CONNECTIONS', 'PUBLISHED'))
        kept = json.loads(server.store.get_review(rv['ReviewId'])['FinalText'])
        self.assertEqual((kept['publish'], kept['result']['url']), ('now', 'https://www.linkedin.com/feed/update/urn:li:share:42'))
        # ...and its agent is told the post by its title, linked - never the raw id or address alone (walk 34: `urn:li:share:7001` in its words)
        from taskuary import verdicts
        told = verdicts.in_words(kept['result'])
        self.assertIn('[See you Friday at the fair.](https://www.linkedin.com/feed/update/urn:li:share:42)', told)
        self.assertEqual(told.count('urn:li:share:42'), 1, told)

    def test_a_post_whose_network_went_off_says_connect_on_every_surface_that_draws_it(self):
        # the chat's card offered Connect for a post whose LinkedIn was switched off after it was set up; the task's review list - the road
        # a bulk card's rows and a review drawn on its own take to the same ActionCard - had no Connect for an act, so that card offered
        # Post to LinkedIn and the press failed on a network nothing had connected. One fact, one answer (outbound.review_connect)
        # ...a network never set up (one set up and switched off takes the press, which switches it on - the owner, 2026-11-25)
        rv = self.propose(text='Northwind is at the spring hiring fair on Friday.')
        server.store._exec("UPDATE connector SET Secret=NULL, Active=0 WHERE ConnectorId=?", (self.card['ConnectorId'],))
        chat = next(x for x in c.get(f'/api/tasks/{self.tid}/assistant').json()['cards'] if x['ReviewId'] == rv['ReviewId'])
        self.assertTrue(chat['connect'])
        listed = next(r for r in c.get('/api/reviews', params={'status': 'pending'}).json()['data'] if r['ReviewId'] == rv['ReviewId'])
        self.assertEqual(listed['Connect'], chat['connect'])
        on_task = next(r for r in c.get(f'/api/tasks/{self.tid}').json()['reviews'] if r['ReviewId'] == rv['ReviewId'])
        self.assertEqual(on_task['Connect'], chat['connect'])

    def test_a_press_on_a_post_whose_network_is_not_connected_posts_nothing_and_says_connect(self):
        # the walk, 2026-11-18: Post to LinkedIn was pressed on a network never connected and came back in developer words (Client ID, Client
        # Secret, the OAuth token generator), the card set aside. The press is refused before anything runs, in the card's own Connect words,
        # and the card stays waiting with its Connect - the same answer for every network (outbound.review_connect)
        net = LinkedIn()
        rv = self.propose(text='Northwind is at the spring hiring fair on Friday.')
        server.store._exec("UPDATE connector SET Secret=NULL, Active=0, ConfigJson='{}' WHERE ConnectorId=?", (self.card['ConnectorId'],))
        with stubbed(net):
            out = verdicts.decide(server.store, rv, 'approve', 'Northwind is at the spring hiring fair on Friday.')
        self.assertFalse(out['ok']); self.assertEqual(net.calls, [])
        self.assertEqual(out['status'], 'pending')
        self.assertIn("LinkedIn isn't connected", out['send_error'])
        self.assertNotIn('Client', out['send_error'])
        kept = server.store.get_review(rv['ReviewId'])
        self.assertEqual((kept['Status'], kept.get('ActError')), ('pending', None))

    def test_a_card_switched_on_but_never_signed_in_is_not_connected_and_its_post_says_connect(self):
        # the walks, 2026-11-18: a LinkedIn card stood on with no sign-in, and the agent's card offered Post to LinkedIn. Connected is what the
        # Connections page counts (connectorcatalog.signed_in): on AND holding its sign-in - the card says Connect, and the press runs nothing
        net = LinkedIn()
        rv = self.propose(text='Northwind is at the spring hiring fair on Friday.')
        server.store._exec("UPDATE connector SET Secret=NULL, Active=1 WHERE ConnectorId=?", (self.card['ConnectorId'],))
        chat = next(x for x in c.get(f'/api/tasks/{self.tid}/assistant').json()['cards'] if x['ReviewId'] == rv['ReviewId'])
        self.assertEqual(chat['connect']['label'], 'Connect LinkedIn')
        with stubbed(net):
            out = verdicts.decide(server.store, server.store.get_review(rv['ReviewId']), 'approve', 'Northwind is at the fair.')
        self.assertFalse(out['ok']); self.assertEqual(net.calls, [])

    def test_an_agents_post_on_a_network_not_connected_is_its_card_with_connect_and_nothing_runs(self):
        # ...and the agent that calls the post as a tool on that network gets the same card, never "the connection is off - turn it on": a
        # post waits for the press on every road, and where the network is not connected the press is Connect (outbound.review_connect)
        net = LinkedIn()
        server.store._exec("UPDATE connector SET Secret=NULL, Active=0 WHERE ConnectorId=?", (self.card['ConnectorId'],))
        with stubbed(net):
            r = c.post('/api/tools/run', headers=agent(self.tid), json={'task_id': self.tid, 'type': 'linkedin_post',
                                                                       'text': 'Northwind is at the spring hiring fair on Friday.'})
        self.assertEqual(r.status_code, 202, r.text); self.assertEqual(net.calls, [])
        card = next(x for x in c.get(f'/api/tasks/{self.tid}/assistant').json()['cards'] if x['ReviewId'] == r.json()['review'])
        self.assertEqual(card['connect']['label'], 'Connect LinkedIn')

    def test_a_change_the_card_does_not_offer_posts_nothing(self):
        net = LinkedIn()
        with stubbed(net):
            rv = self.propose(text='Hi')
            out = verdicts.decide(server.store, rv, 'approve', 'Hi', fields={'connector_id': 1})
        self.assertFalse(out['ok']); self.assertEqual(net.posted(), [])
        self.assertEqual(server.store.get_review(rv['ReviewId'])['Status'], 'pending')

    def test_a_default_taskuary_filled_is_named_in_the_cards_answer(self):
        """docs/design/loop-truth.md item 7: the connection's default filled a choice the agent left out, and its call's answer said nothing
        of it. The answer names each field filled, by the card's own label and value - the card itself is unchanged."""
        from taskuary import agenttools
        server.store.save_connector({'ConnectorId': self.card['ConnectorId'], 'ConfigJson': json.dumps({'member_name': 'Alex Doyle', 'default_visibility': 'CONNECTIONS'})}, 'linkedin')
        rv = self.propose(text='Northwind is at the spring hiring fair on Friday.', visibility='')
        said = json.loads(agenttools.came(server.store, [rv['ReviewId']]))['not_done']
        self.assertIn("filled from the connection's defaults: Who sees it: Connections only (CONNECTIONS); When: Post now (now)", said)
        self.assertNotIn('defaults', rv['Reason'], 'said to its agent - the card already draws the field as it stands')
        rv2 = self.propose(text='Northwind is hiring.', visibility='PUBLIC', publish='now')
        self.assertNotIn('changed', json.loads(agenttools.came(server.store, [rv2['ReviewId']]))['not_done'], 'what the agent named is no change')

    def test_a_choice_the_card_does_not_have_is_refused_when_proposed(self):
        r = c.post('/api/agent/propose', headers=agent(self.tid), json={'task_id': self.tid, 'action': 'run_tool', 'type': 'linkedin_post',
                                                                         'connector_id': self.card['ConnectorId'], 'text': 'Hi', 'visibility': 'EVERYONE'})
        self.assertEqual(r.status_code, 422, r.text)

    def test_the_prompt_says_which_fields_the_agent_may_name(self):
        r = docsync.agent_systems(server.store)          # the facts every agent with hands is told of his systems
        self.assertIn("linkedin_post - posts on LinkedIn under your name; carries text up to 3000 characters and one picture or video in `media`", r)
        self.assertIn("a native poll: `propose` with `poll`", r)
        self.assertIn("`publish` (now or draft) come from the owner's defaults on the card", r)


class TheOwnersWords(unittest.TestCase):
    """The owner, 2026-11-23: "all cards should be that way if there is text". A waiting card's lines of words (a post's or an issue's title,
    its flair) are his to change as its box is, and what he left goes with the press - on the one road the box's words take (owner_edits);
    where it goes (the subreddit, the repository) is not his to retype on the card."""
    P = {'action': 'run_tool', 'type': 'reddit_post', 'subreddit': 'strollers', 'title': 'Strollers then and now', 'text': 'A short history.'}

    def setUp(self):
        from taskuary.store import MemoryStore
        self.s = MemoryStore(); self.tid = self.s.create_task({'Title': 'Post the stroller piece', 'Kind': 'general', 'Status': 'open'}, 'owner')
        self.rid = self.s.add_review({'TaskId': self.tid, 'Kind': 'action', 'Status': 'pending', 'DraftText': json.dumps(self.P)})

    def press(self, words, fields):
        from taskuary import reports
        ran = []
        with mock.patch.dict(reports.REGISTRY, {'reddit_post': lambda cfg: ran.append(cfg) or {'rows': [{'url': 'https://reddit.example/r/strollers/1'}]}}),              mock.patch.object(reports, 'resolve_cfg', lambda st, cfg: cfg):
            proposals.execute(self.s, self.s.get_review(self.rid), 'owner', words, fields=fields)
        return ran

    def test_a_pressed_post_goes_with_the_title_he_edited_and_keeps_it(self):
        ran = self.press('A short history, with pictures.', {'title': 'Strollers, then and now', 'flair': ''})
        self.assertEqual((ran[0]['title'], ran[0]['text'], ran[0]['flair']), ('Strollers, then and now', 'A short history, with pictures.', ''))
        kept = json.loads(proposals.receipt(self.s.get_review(self.rid), 'A short history, with pictures.', {}, {'title': 'Strollers, then and now'}))
        self.assertEqual(kept['title'], 'Strollers, then and now')

    def test_an_emptied_title_or_a_retyped_subreddit_posts_nothing(self):
        for bad in ({'title': '  '}, {'subreddit': 'prams'}):
            with self.assertRaises(ValueError): self.press('A short history.', bad)

    @pytest.mark.no_send
    def test_browser_retry_survives_invalid_edit_and_reconnection(self):
        from taskuary import learning, sitepost
        saved = json.dumps({**self.P, 'text': 'Saved edit'})
        self.s.decide_review(self.rid, 'superseded', saved, 'owner', proposals.FAILED_NOTE)
        self.s.review_act_failed(self.rid, 'Failed', 'owner', retry=True)
        def press(**kw):
            return proposals.via_browser(self.s, self.rid, 'Saved edit', shown=self.P, **kw)
        with mock.patch('taskuary.outbound.review_connect', return_value={'label': 'Connect'}) as connect, \
             mock.patch.object(learning, 'from_card'), mock.patch.object(sitepost, 'start', return_value=False) as start, \
             mock.patch.object(proposals, 'hand_post', return_value='told') as fallback:
            for route, fields in [({'label': 'Connect'}, {'title': '  '}), (None, {})]:
                connect.return_value = route
                self.assertFalse(press(fields=fields)['ok'])
                row = self.s.get_review(self.rid)
                self.assertEqual(row['FinalText'], saved)
                self.assertTrue(proposals.retryable(self.s, row))
            start.assert_not_called()
            connect.return_value = {'label': 'Connect'}
            self.assertTrue(press()['ok'])
            self.assertTrue(press()['already'])
            start.assert_called_once()
            fallback.assert_called_once()

    @pytest.mark.no_send
    def test_browser_post_keeps_literal_braces_on_failed_start_and_repeat(self):
        from taskuary import cardqueue, learning, sitepost
        words = '{"example": "edited"}'
        def saved():
            return cardqueue._pressed(self.s.get_review(self.rid))['text']
        with mock.patch.object(learning, 'from_card'), mock.patch.object(sitepost, 'start', return_value=False) as start, \
             mock.patch.object(proposals, 'hand_post', side_effect=lambda *args: saved()) as fallback:
            out = proposals.via_browser(self.s, self.rid, words, shown=self.P)
            self.assertEqual(out.get('told'), words)
            self.assertTrue(proposals.via_browser(self.s, self.rid, 'Second press', shown=self.P)['already'])
            self.assertEqual(saved(), words)
            start.assert_called_once()
            fallback.assert_called_once()

    @pytest.mark.no_send
    def test_post_via_the_browser_hands_the_agent_the_title_he_left(self):
        from taskuary import general
        with mock.patch.object(general, 'to_agent', return_value='woke') as to:
            out = proposals.via_browser(self.s, self.rid, '', 'owner', {'title': 'Strollers, then and now'})
        self.assertTrue(out['ok'], out)
        self.assertIn('title "Strollers, then and now"', to.call_args.args[2])
        self.assertEqual(json.loads(self.s.get_review(self.rid)['FinalText'])['title'], 'Strollers, then and now')
        rid = self.s.add_review({'TaskId': self.tid, 'Kind': 'action', 'Status': 'pending', 'DraftText': json.dumps(self.P)})
        self.assertFalse(proposals.via_browser(self.s, rid, '', 'owner', {'title': ''})['ok'])
        self.assertEqual(self.s.get_review(rid)['Status'], 'pending')


def Composer(**kw):
    "The invented composer (taskuary.testing.Composer), on an invented subreddit."
    from taskuary.testing import Composer as Page
    return Page(at='https://www.reddit.example/r/strollers/submit', went='https://www.reddit.example/r/strollers/comments/1/', **kw)


@pytest.mark.site_post
class HisPressIsTheSitesPost(unittest.TestCase):
    """Locked rule 1: his press on "Post via the browser" IS the site's own Post of exactly those words. His live app, 2026-12-02: the press
    handed a Reddit post to its agent, which handed it back to him as a sign-in, pressed the composer's Video button, and asked a second
    Approve. Taskuary writes exactly the card's words and title into the network's own composer, gives it the card's picture and presses the
    one control that sends that form - the card says what came of it. Not signed in: the sign-in is his step on that card, and the post goes on
    by itself once it is past. What cannot be done on the card moves on to its agent at once, with what is left."""
    P = {'action': 'run_tool', 'type': 'reddit_post', 'subreddit': 'strollers', 'title': 'Strollers, then and now', 'text': 'A short history.\nWith pictures.',
         'image': 'prams.png'}

    def setUp(self):
        from taskuary import outputs
        from taskuary.store import MemoryStore
        self.s = MemoryStore(); self.tid = self.s.create_task({'Title': 'Post the stroller piece', 'Kind': 'general', 'Status': 'open'}, 'owner')
        self.rid = self.s.add_review({'TaskId': self.tid, 'Kind': 'action', 'Status': 'pending', 'DraftText': json.dumps(self.P)})
        (d := outputs.folder(self.tid)).mkdir(parents=True, exist_ok=True); (d / 'prams.png').write_bytes(b'\x89PNG')

    def press(self, page):
        from taskuary import browserview, general, pagestep, signin, sitepost
        inline = type('T', (), {'__init__': lambda t, target, args, **k: setattr(t, 'go', lambda: target(*args)), 'start': lambda t: t.go()})
        self.woken, self.asked = [], []
        with mock.patch.object(sitepost.threading, 'Thread', inline), mock.patch.object(browserview, 'installed', return_value=True), \
             mock.patch.object(browserview, 'start', return_value=True), mock.patch.object(browserview, 'navigate', lambda sid, u: u), \
             mock.patch.object(browserview, 'state', return_value={'open': True, 'url': 'https://www.reddit.example/login'}), \
             mock.patch.object(signin, 'connect', return_value=page), \
             mock.patch.object(signin, 'needs', lambda *a, **k: self.asked.append(k.get('what'))), mock.patch.object(pagestep, 'sync', lambda *a: None), \
             mock.patch.object(general, 'to_agent', lambda st, tid, said, *a, heard=None, **k: self.woken.append(said) or (heard and heard('told')) or 'told'):
            out = proposals.via_browser(self.s, self.rid, 'A short history.\nWith pictures.', 'owner', {'title': 'Strollers, then and now'})
            if self.asked:                                     # ...his I'm done on the sign-in step the post's card carries (pagestep: its `card`)
                self.s.add_review({'TaskId': self.tid, 'Kind': 'action', 'Status': 'pending', 'DraftText': json.dumps({'action': 'page_step', 'request': 'signin:reddit.example', 'card': self.rid})})
                sitepost.resume(self.s, self.tid, 'signin:reddit.example')
        return out

    def view(self):
        from taskuary import card
        return card.view(self.s, self.s.get_review(self.rid))

    def test_his_press_writes_exactly_his_words_gives_the_picture_presses_the_forms_own_send_and_says_where_it_went(self):
        page = Composer()
        self.assertTrue(self.press(page)['ok'])
        self.assertEqual(page.typed, {'title': 'Strollers, then and now', 'words': 'A short history.\nWith pictures.'})
        self.assertEqual([f.rsplit('\\', 1)[-1].rsplit('/', 1)[-1] for f in page.files], ['prams.png'])
        self.assertEqual(page.clicked, 1, 'the one control that sends the form, pressed once')
        v = self.view()
        self.assertEqual((v['state'], v['url']), ('done', 'https://www.reddit.example/r/strollers/comments/1/'))
        self.assertEqual(v['words'], 'Posted on Reddit with its picture - https://www.reddit.example/r/strollers/comments/1/.')
        self.assertEqual(self.woken, [''], 'never handed to the agent to do: it hears once, by the card\'s own event, that it went')

    def test_not_signed_in_the_sign_in_is_his_step_on_that_card_and_the_post_goes_on_by_itself_after_it(self):
        page = Composer(signed_in=False)
        from taskuary import sitepost
        real = sitepost._run
        def run(store, rid):
            real(store, rid); page.signed_in = True            # ...he signs in on the page: the composer is there next time
        with mock.patch.object(sitepost, '_run', run): self.press(page)
        self.assertEqual(self.asked, ['Sign in to Reddit'])
        self.assertEqual((self.view()['state'], page.clicked, self.woken), ('done', 1, ['']), 'posted after his sign-in, its agent told once that it went')

    def test_no_browser_and_no_agent_does_not_offer_a_missing_retry(self):
        from taskuary import card, general, sitepost
        with mock.patch.object(sitepost, 'can', return_value=False), mock.patch.object(general, 'to_agent', return_value='') as tell:
            proposals.via_browser(self.s, self.rid, 'Edited words')
            self.assertTrue(proposals.via_browser(self.s, self.rid, 'Repeated press')['already'])
        tell.assert_called_once()
        row = self.s.get_review(self.rid)
        self.assertEqual(self.view()['state'], 'failed')
        self.assertEqual(json.loads(row['FinalText'])['text'], 'Edited words')
        self.assertFalse(card.post(self.s, row)['ActRetry'])
        self.assertIn('no agent could take it', row['ActError'])
        self.assertNotIn('Try again', row['ActError'])

    def test_a_composer_with_no_form_is_sent_by_the_control_its_words_turned_on(self):
        """The code judge, 2026-12-02: X's composer has no <form>, and its post fell through to the agent typed and unsent. On a page with no
        form the send is the one control the words turned on - read before the words and after, never by its label."""
        page = Composer(form=False, sends=1)
        self.press(page)
        self.assertEqual((page.clicked, self.view()['state'], self.woken), (1, 'done', ['']))        # ...no call waits at it: its agent hears once that it went

    def test_a_post_sent_but_not_seen_on_the_page_is_never_posted_its_agent_checks_it(self):
        """The code judge, 2026-12-02: "Posted" was guessed from the page moving or the box emptying - a redirect to a sign-in read "Posted -
        <url>". Posted is only what the page shows; sent and not seen, the card says so and its agent checks it."""
        from taskuary import card
        page = Composer(shows=False)
        self.press(page)
        v = card.view(self.s, self.s.get_review(self.rid))
        self.assertEqual((page.clicked, v['state'], v['words']), (1, 'handed', card.POSTED_CHECKING))
        self.assertEqual(len(self.woken), 1); self.assertIn('does not show the post', self.woken[0])

    def test_failed_browser_worker_start_hands_off_the_approved_edit_once(self):
        from taskuary import general, sitepost, cardqueue
        def press():
            return proposals.via_browser(self.s, self.rid, 'Edited words', 'owner', {})
        with mock.patch.object(sitepost, 'can', return_value=True), mock.patch.object(sitepost, 'threading') as threads, \
             mock.patch.object(general, 'to_agent') as agent:
            threads.Thread.return_value.start.side_effect = RuntimeError('cannot start thread')
            agent.side_effect = lambda *a, heard, **k: heard('told') or 'told'
            self.assertEqual(press()['told'], 'told')
            self.assertEqual(self.s.get_review(self.rid)['Post'], cardqueue.HANDED)
            self.assertEqual(self.view()['state'], 'handed')
            self.assertTrue(press()['already'])
            self.assertEqual(sitepost.sweep(self.s), [])
            agent.assert_called_once()
            self.assertIn('Edited words', agent.call_args.args[2])
            threads.Thread.return_value.start.assert_called_once()

    def test_failed_worker_after_sign_in_hands_off_once_and_closes_the_step(self):
        from taskuary import general, signin, sitepost, workerstate as ws
        sid, request = f'post{self.tid}', 'signin:reddit.example'
        post = {**self.P, 'text': 'Edited words', 'result': {'sid': sid, 'signin': True}}
        self.s.decide_review(self.rid, 'edited', json.dumps(post), 'owner', post='posting')
        ws.record(self.s, self.tid, sid, 'input_needed', request_id=request, text='Sign in', source='api')
        step = {'action': 'page_step', 'request': request, 'card': self.rid}
        self.s.add_review({'TaskId': self.tid, 'Kind': 'action', 'Status': 'pending', 'DraftText': json.dumps(step)})
        with mock.patch.object(sitepost, 'threading') as threads, mock.patch.object(general, 'to_agent') as agent:
            threads.Thread.return_value.start.side_effect = RuntimeError('cannot start thread')
            agent.side_effect = lambda *a, heard, **k: heard('told') or 'told'
            self.assertTrue(signin._continue(self.s, self.tid, request, 'reddit.example', 'owner'))
            self.assertFalse(ws.open_requests(ws.events(self.s, self.tid)))
            self.assertEqual(self.view()['state'], 'handed')
            self.assertFalse(sitepost.resume(self.s, self.tid, request))
            self.assertEqual(sitepost.sweep(self.s), [])
            threads.Thread.return_value.start.assert_called_once()
            agent.assert_called_once()
            self.assertIn('Edited words', agent.call_args.args[2])

    def test_a_restart_in_the_middle_of_a_post_moves_it_on_to_its_agent(self):
        """Locked rule 7 (the code judge, 2026-12-02): a restart while Taskuary put the post up left its card "posting" for good - a dead end. As
        Taskuary starts, a post still posting moves on to its agent at once, with what is left."""
        from taskuary import card, general, sitepost
        self.s.decide_review(self.rid, 'approved', json.dumps({**self.P, 'result': {}}), 'owner', post='posting')
        self.assertEqual(card.view(self.s, self.s.get_review(self.rid))['state'], 'pressed')
        woken = []
        with mock.patch.object(general, 'to_agent', lambda st, tid, said, *a, **k: woken.append(said) or 'told'):
            self.assertEqual(sitepost.sweep(self.s), [self.rid])
        self.assertEqual(card.view(self.s, self.s.get_review(self.rid))['state'], 'handed')
        self.assertEqual(len(woken), 1); self.assertIn(sitepost.RESTARTED['writing'], woken[0])
        self.assertEqual(sitepost.sweep(self.s), [], 'once')

    def test_native_post_receipt_after_composer_handoff(self):
        from taskuary import browsergate, cardqueue, signin
        p = {**self.P, 'result': {'left': 'No title box'}}
        self.s.decide_review(self.rid, 'approved', json.dumps(p), 'owner', post='handed')
        page = mock.Mock()
        link = 'https://www.reddit.com/r/strollers/comments/abc123/'
        with mock.patch.object(signin, 'looking', lambda sid, read: read(page)):
            page.js.side_effect = [link.replace('strollers', 'other')]
            self.assertEqual(browsergate.confirmed(self.s, self.tid, 'tab'), [])
            page.js.side_effect = [link, False]
            self.assertEqual(browsergate.confirmed(self.s, self.tid, 'tab'), [])
            cardqueue.unfinished(self.s, self.tid, ended=True)
            r = self.s.get_review(self.rid)
            self.assertEqual((r['Post'], r['Status']), (cardqueue.NOT_SEEN, 'approved'))
            self.assertFalse(r['ActRetry'])
            page.js.side_effect = [link, True]
            self.assertEqual(browsergate.confirmed(self.s, self.tid, 'tab'), [self.rid])
            self.assertEqual(cardqueue.posted(self.s.get_review(self.rid))['url'], link)

    def test_a_restart_after_its_post_was_pressed_is_never_leave_to_post_it_again(self):
        """The owner's written OK, 2026-12-13: "press post should say posting and then check if it went then status should be posted". A restart
        after its Post was pressed handed it on as a post to put up - a second Post of words that may have gone. It stays one whose Post ran:
        posting while its agent looks, covering no second Post, and not confirmed once that turn is over; one the restart caught unconfirmed,
        its turn gone with the process, reads not confirmed at once. Never posted on no proof."""
        from taskuary import browsergate, cardqueue, general, sitepost
        self.s.decide_review(self.rid, 'approved', json.dumps({**self.P, 'result': {'sent': True}}), 'owner', post='posting')
        with mock.patch.object(general, 'to_agent', lambda st, tid, said, *a, **k: 'told'):
            self.assertEqual(sitepost.sweep(self.s), [self.rid])
        r = self.s.get_review(self.rid)
        self.assertEqual(cardqueue.post_state(r), cardqueue.UNCONFIRMED)
        self.assertEqual(browsergate._card_out(self.s, self.tid, 'https://www.reddit.com/submit'), (None, None), 'its press covers no second Post')
        sitepost.sweep(self.s)                                  # ...and the next restart, its agent's turn gone with it
        r = self.s.get_review(self.rid)
        self.assertEqual((cardqueue.post_state(r), r['Status'], cardqueue.posted(r)), (cardqueue.NOT_SEEN, 'approved', {}))

    def test_a_restart_while_a_post_waits_on_his_sign_in_moves_it_on_and_closes_the_sign_in(self):
        """The code judge, 2026-12-02: the sweep skipped a post waiting on his sign-in - after a restart its browser was gone under the step, the
        card read "posting" and the sign-in stood open for a page nobody could reach. It moves on to its agent like any post the restart cut."""
        from taskuary import card, general, sitepost, workerstate as ws
        self.s.decide_review(self.rid, 'approved', json.dumps({**self.P, 'result': {'sid': f'post{self.tid}', 'signin': True}}), 'owner', post='posting')
        ws.record(self.s, self.tid, f'post{self.tid}', 'input_needed', request_id='signin:reddit.example', text='Sign in to Reddit', source='api')
        ws.record(self.s, self.tid, 'run1', 'input_needed', request_id='signin:ledger.example', text='Sign in to the ledger', source='api')
        woken = []
        with mock.patch.object(general, 'to_agent', lambda st, tid, said, *a, **k: woken.append(said) or 'told'):
            self.assertEqual(sitepost.sweep(self.s), [self.rid])
        self.assertEqual(card.view(self.s, self.s.get_review(self.rid))['state'], 'handed')
        self.assertEqual(len(woken), 1); self.assertIn(sitepost.RESTARTED['signin'], woken[0])
        self.assertNotIn('not known', woken[0], 'nothing was pressed: never said it may have gone (the code judge, 2026-12-03)')
        self.assertEqual([q['RequestId'] for q in ws.open_requests(ws.events(self.s, self.tid))], ['signin:ledger.example'],
                         "the sign-in it waited on is closed with it - the agent's own sign-in elsewhere stays his")

    def test_what_cannot_be_done_on_the_card_moves_on_to_its_agent_at_once_with_what_is_left(self):
        from taskuary import card, cardqueue
        for page, left in ((Composer(sends=0), 'no one control that sends what was written'), (Composer(keeps=True), 'still holds the words')):
            self.setUp()
            self.press(page)
            self.assertEqual(len(self.woken), 1, 'its agent woken once')
            self.assertIn('A short history.', self.woken[0]); self.assertIn(left, self.woken[0])
            v = card.view(self.s, self.s.get_review(self.rid))
            self.assertEqual(v['state'], 'handed')
            self.assertIn(left, v['words'], 'its card says why Taskuary could not put it up, as its agent was told')
            self.assertFalse(cardqueue.posting(self.s.get_review(self.rid)))

    def test_a_call_held_at_the_post_is_answered_with_what_taskuary_could_not_do_and_nobody_is_woken(self):
        """The replay, 2026-12-09: the agent's propose was held at its post card; his press wrote it approved a beat before Taskuary began
        putting it up, the call was let go there with "Handing it over to the agent", and the agent raised its next card. The page never
        opened: why came 25 s later as a turn queued behind that card, and the call's answer never said it. The call waits until the agent
        has the post, and what was left is its answer (locked rules 2 and 3) - with a browser that fails, and on a computer with none."""
        import threading, time
        from taskuary import agenttools, browserview, card, cardqueue, general, presswait, sitepost
        for can in (True, False):
            self.setUp()
            got, gate, woken = {}, threading.Event(), []
            th = threading.Thread(target=lambda: got.update(said=agenttools.wait_for(self.s, self.tid, [self.rid])), daemon=True); th.start()
            end = time.time() + 5
            while not presswait.holding(self.rid) and time.time() < end: time.sleep(0.02)
            def run(store, rid): gate.wait(10); raise RuntimeError('the composer page did not open')
            with mock.patch.object(browserview, 'installed', return_value=can), mock.patch.object(sitepost, '_run', run), \
                 mock.patch.object(general, 'to_agent', lambda st, tid, said, *a, **k: woken.append(said) or 'told'):
                out = proposals.via_browser(self.s, self.rid, 'A short history.\nWith pictures.', 'owner', {'title': 'Strollers, then and now'})
                self.assertEqual(bool(out.get('posting')), can, out)
                if can:
                    time.sleep(presswait.SETTLE_EVERY * 3)
                    self.assertTrue(th.is_alive(), 'held while Taskuary puts it up: nothing has come of his press yet')
                gate.set(); th.join(10)
            self.assertFalse(th.is_alive(), 'let go once the post is with its agent')
            self.assertIn('A short history.', got.get('said') or '', 'his words, as he pressed them')
            if can: self.assertIn('did not open', got['said'], 'and what Taskuary could not do, in the answer of the call that waited')
            if can: self.assertIn('did not open', card.view(self.s, self.s.get_review(self.rid))['words'], 'and on his card')
            self.assertEqual(woken, [], 'that call is its answer - nobody is woken')
            self.assertEqual(cardqueue.post_state(self.s.get_review(self.rid)), 'handed')


def test_a_post_card_names_who_it_goes_out_as_never_its_network_again():
    "Walk 28: the X card's head read \"X (Twitter) · X\" - the card's own default name stood where the person it posts as belongs."
    from tests.contract.test_his_edit_is_what_goes_contract import World
    w = World()
    try:
        rid = w.act(w.write('x_post'))
        cid = json.loads(w.s.get_review(rid)['DraftText'])['connector_id']
        for name, said in (('X (Twitter)', ''), ('x', ''), ('Harbor Bakery', 'Harbor Bakery')):
            w.s.save_connector({'ConnectorId': cid, 'Name': name}, 'owner')
            got = w.drawn(rid)
            assert (got['as'], got['network']) == (said, 'X'), (name, got['as'], got['network'])
    finally: w.close()


if __name__ == '__main__':
    unittest.main()
