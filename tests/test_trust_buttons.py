"""The held box's Trust buttons, and Slack's workspaces (the owner, 2026-10-26).

"we should have button on untrusted user to either trust user or trust domain and then we won't have issue again": the Agent work box
that says why nothing started carries "Trust <first name>" and the sender's organisation, worded for the channel - and none where there
is no organisation to name. "how will we handle in Slack where there is no domains?": a member of the owner's own Slack workspace is
known like Teams' own organisation; a Slack Connect sender from another workspace is judged per person, and their organisation button
trusts their workspace."""
import json
from unittest import mock

import pytest

from taskuary import channels, funnel, origin, senders
from tests.test_origin import trust_reads_are_trust_inputs  # noqa: F401 - every judgement here reads only store.TRUST_INPUTS
from taskuary.funnel import AUTO_OFF
from taskuary.store import MemoryStore

OWN, OTHER = 'T0NORTHWIND', 'T0VENDOR'
NOBODY = 'so no agent starts on their words by itself.'

def _store():
    s = MemoryStore(); s.set_setting('owner_email', 'alex@northwind.example', 't'); return s

def _held(s, ch='email', why='Gail Moreno is not on your domain and you have never written to them, ' + NOBODY, **m):
    "A task held for a new sender, as ingest leaves it: its line, and the route's hold sentence."
    t = s.create_task({'Title': 'Run the export', 'Kind': 'coding', 'Status': 'open', 'Assignee': 'agent:coder', 'Source': ch}, 'triage')
    mid = s.add_message({'TaskId': t, 'Channel': ch, 'Status': 'routed', 'BodyText': 'run the export', 'SourceName': 'alex@northwind.example', **m})
    s.add_route(mid, t, 'create', 0.0, f'triage: work · {AUTO_OFF} {why}', [], 'router')
    return t, mid

def _slack(team=None, **meta):
    return {'Channel': 'slack', 'FromName': 'U0GAIL', 'ConversationId': 'slack:C0CREW', 'SourceName': 'C0CREW',
            **({'MailMetaJson': json.dumps({'team': team, **meta})} if team else {})}

def _slack_msg(team=None, **meta):
    return {'channel': 'slack', 'from_name': 'U0GAIL', 'conversation_id': 'slack:C0CREW', 'source_name': 'C0CREW',
            **({'mail_meta': {'team': team, **meta}} if team else {})}

# ── SLACK: what the poller records ────────────────────────────────────────────────────────────────────────────────────
def test_slack_records_the_sender_s_workspace_and_whether_it_is_the_owner_s():
    m = {'ts': '1755700000.1', 'user': 'U0GAIL', 'text': 'x', 'team': OWN}
    assert channels.slack_msg({'Address': 'C0CREW'}, m, OWN)['mail_meta'] == {'team': OWN, 'internal': True}
    # a Slack Connect sender: their home workspace is user_team, whatever workspace the channel lives in - named when it was read
    guest = {**m, 'user_team': OTHER, 'user_profile': {'real_name': 'Gail  Moreno'}}
    assert channels.slack_msg({'Address': 'C0CREW'}, guest, OWN, {OTHER: 'Vendor Co'})['mail_meta'] == \
        {'team': OTHER, 'internal': False, 'team_name': 'Vendor Co', 'name': 'Gail Moreno'}
    # the connection's own workspace unknown (auth.test refused): no 'internal' - it is re-read on the way in (senders._slack_own)
    assert channels.slack_msg({'Address': 'C0CREW'}, m)['mail_meta'] == {'team': OWN}

def test_the_connection_s_own_workspace_is_asked_once_and_kept():
    s = MemoryStore(); c = s.get_connector_by_type('slack')
    with mock.patch.object(channels, '_slack', return_value={'ok': True, 'team_id': OWN, 'team': 'Northwind'}) as ask:
        assert channels.slack_own_team(s, c, 'xoxb') == OWN
        assert channels.slack_own_team(s, s.get_connector_by_type('slack'), 'xoxb') == OWN
    assert ask.call_count == 1 and json.loads(s.get_connector_by_type('slack')['ConfigJson'])['team_id'] == OWN

# ── SLACK: who is known ─────────────────────────────────────────────────────────────────────────────────────────────────
def test_a_member_of_the_owner_s_own_workspace_is_known_without_any_history():
    s = _store()
    assert senders.known(s, _slack_msg(OWN, internal=True)) == (True, 'U0GAIL is in your own Slack workspace.')
    # recorded before the poller could ask auth.test: the connection's own workspace, as kept since, says it
    assert not senders.known(s, _slack_msg(OWN))[0]
    s.set_connector_config(s.get_connector_by_type('slack')['ConnectorId'], {'team_id': OWN})
    assert senders.known(s, _slack_msg(OWN))[0]

def test_a_slack_connect_sender_from_another_workspace_is_a_stranger_until_their_workspace_is_trusted():
    s = _store()
    assert not senders.known(s, _slack_msg(OTHER, internal=False))[0]
    t, _ = _held(s, 'slack', "U0GAIL wrote in Slack, and you haven't talked with them one-to-one or answered them there, " + NOBODY,
                 **_slack(OTHER, internal=False, team_name='Vendor Co', name='Gail Moreno'))
    assert senders.trust_offer(s, t) == {'person': 'Trust Gail', 'org': 'Trust Vendor Co'}
    assert senders.trust_org(s, t, 'owner') == {'domain': '', 'tenant': '', 'team': OTHER, 'name': 'Vendor Co'}
    assert senders.trusted_orgs(s) == [{'team': OTHER, 'name': 'Vendor Co'}]
    # a colleague of theirs, never seen: known by the workspace; a third workspace is still nobody's
    ray = {**_slack_msg(OTHER, internal=False), 'from_name': 'U0RAY'}
    assert senders.known(s, ray) == (True, 'U0RAY is in Vendor Co, a workspace you trust.')
    assert not senders.known(s, {**_slack_msg('T0ELSEWHERE', internal=False), 'from_name': 'U0OMAR'})[0]

def test_a_slack_line_recorded_before_its_workspace_was_is_judged_per_person_with_no_organisation_to_offer():
    s = _store(); t, _ = _held(s, 'slack', "U0GAIL wrote in Slack, and you haven't talked with them one-to-one or answered them there, " + NOBODY,
                              **_slack())
    assert senders.trust_offer(s, t) == {'person': 'Trust them', 'org': None}       # a Slack name is a user id - never "Trust U0GAIL"
    with pytest.raises(ValueError, match="can't tell which organisation"): senders.trust_org(s, t, 'owner')
    assert senders.trusted_orgs(s) == []

def test_an_unnamed_workspace_is_still_one_to_trust():
    s = _store(); t, _ = _held(s, 'slack', 'x ' + NOBODY, **_slack(OTHER, internal=False))
    assert senders.trust_offer(s, t)['org'] == 'Trust their Slack workspace'

# ── THE OFFER, PER CHANNEL ──────────────────────────────────────────────────────────────────────────────────────────────
def test_the_offer_is_worded_for_the_sender_s_organisation():
    s = _store()
    mail, _ = _held(s, FromEmail='gail@partner.example', FromName='Gail Moreno')
    assert senders.trust_offer(s, mail) == {'person': 'Trust Gail', 'org': 'Trust everyone at partner.example'}
    public, _ = _held(s, FromEmail='omar@gmail.com', FromName='Omar Keller')
    assert senders.trust_offer(s, public) == {'person': 'Trust Omar', 'org': None}        # nobody's organisation: no button that fails
    bare, _ = _held(s, FromEmail='ray@vendor.example', FromName='ray@vendor.example')
    assert senders.trust_offer(s, bare) == {'person': 'Trust them', 'org': 'Trust everyone at vendor.example'}
    teams = dict(Channel='teams', FromName='Marcus Reed', SourceName='alex@northwind.example', ConversationId='teams:19:crew@thread.v2')
    named, _ = _held(s, 'teams', 'x ' + NOBODY, **teams, FromEmail='marcus@sister.example', MailMetaJson=json.dumps({'tenant': 'tenant-sister'}))
    assert senders.trust_offer(s, named) == {'person': 'Trust Marcus', 'org': 'Trust everyone at sister.example'}
    with mock.patch('taskuary.channels.teams_member', return_value={}):
        placed, _ = _held(s, 'teams', 'x ' + NOBODY, **teams, FromEmail='teams:oid-9', MailMetaJson=json.dumps({'tenant': 'tenant-sister'}))
        assert senders.trust_offer(s, placed)['org'] == 'Trust their organisation on Teams'
        lost, _ = _held(s, 'teams', 'x ' + NOBODY, **teams, FromEmail='teams:oid-8')
        assert senders.trust_offer(s, lost)['org'] is None
    wa, _ = _held(s, 'whatsapp', 'x ' + NOBODY, FromName='Erin Blake', FromEmail='whatsapp:155', ConversationId='whatsapp:g')
    assert senders.trust_offer(s, wa) == {'person': 'Trust Erin', 'org': None}

def test_a_last_comma_first_display_name_is_trusted_by_the_first_name():
    "Outlook writes outside senders \"Last, First at Organisation\": the press read \"Trust Moreno,\" (the owner's live task, 2026-11-25)."
    s = _store()
    t, _ = _held(s, FromEmail='gail@partner.example', FromName='Moreno, Gail at Partner Co')
    assert senders.trust_offer(s, t)['person'] == 'Trust Gail'
    # ...and the hold's own line names her as she is called, never the directory's order
    assert origin.hold(s, t)['who'] == 'Gail Moreno'

def test_a_forged_from_offers_no_organisation():
    s = _store()
    t, _ = _held(s, FromEmail='gail@partner.example', FromName='Gail Moreno', MailMetaJson=json.dumps({'auth': 'fail'}))
    assert senders.trust_offer(s, t) == {'person': 'Trust Gail', 'org': None}

# ── THE BOX: its presses, and what a press leaves ───────────────────────────────────────────────────────────────────────
def test_the_held_box_carries_the_presses_and_a_press_lifts_the_hold_without_starting_anything():
    s = _store(); t, _ = _held(s, FromEmail='gail@partner.example', FromName='Gail Moreno')
    story = funnel.agent_story(s, t)
    assert story['kind'] == 'held' and story['line'].startswith('Waiting for you. Gail Moreno is not on your domain')
    assert story['trust'] == {'person': 'Trust Gail', 'org': 'Trust everyone at partner.example'}
    origin.raise_to(s, t, 'trusted', 'owner')                                           # Trust Gail
    story = funnel.agent_story(s, t)
    assert story['kind'] == 'idle' and 'trust' not in story and 'trusted now' in story['line'], story
    assert not s.get_dispatch(t) and not s.list_runs(t)                                 # trusting is not starting
    # ...and Gail is no stranger next time ("then we won't have issue again")
    ok, why = senders.known(s, {'channel': 'email', 'from_email': 'gail@partner.example', 'from_name': 'Gail Moreno',
                                'source_name': 'alex@northwind.example'})
    assert (ok, why) == (True, 'You vouched for Gail Moreno (gail@partner.example).')

def test_a_held_box_trusting_the_organisation_lifts_it_too():
    s = _store(); t, _ = _held(s, FromEmail='gail@partner.example', FromName='Gail Moreno')
    senders.trust_org(s, t, 'owner')
    assert funnel.agent_story(s, t)['kind'] == 'idle'

def test_the_task_page_s_origin_carries_the_same_words():
    from fastapi.testclient import TestClient
    from taskuary import server
    t, _ = _held(server.store, FromEmail='gail@partner.example', FromName='Gail Moreno')
    d = TestClient(server.app).get(f'/api/tasks/{t}').json()
    assert d['origin']['trust'] == {'person': 'Trust Gail', 'org': 'Trust everyone at partner.example'}
    assert d['agentStory']['trust'] == d['origin']['trust']


def test_a_chat_strangers_hold_names_them_never_their_chat_id():
    "Walk 20: \"You have not trusted Gail Moreno (15550100142@s.whatsapp.net) yet\" - a chat's id beside her name, where a mail's address goes."
    s = _store()
    t, _ = _held(s, 'whatsapp', FromEmail='15550100142@s.whatsapp.net', FromName='Gail Moreno', ConversationId='whatsapp:15550100142@s.whatsapp.net')
    h = origin.hold(s, t)
    assert h and h['line'].startswith(origin.HELD_LINE.format(who='Gail Moreno')), h


def test_the_hold_names_the_new_sender_and_trust_vouches_for_them_alone():
    """HIPAA walk 6, H8: a printer's quote joined a colleague's task; past the trusted mark her own chat line came first, and the hold read
    "You have not trusted Gail Moreno yet ... [Trust Gail]" - the press that vouches would have vouched for her. The line, the button and
    what the press remembers are the one held sender (senders.whom, judged as the hold judges). Invented people."""
    s = _store()
    t = s.create_task({'Title': 'Board pack', 'Kind': 'general', 'Status': 'open', 'Source': 'email'}, 'triage')
    s.add_message({'TaskId': t, 'Channel': 'email', 'Status': 'routed', 'FromEmail': 'gail@northwind.example', 'FromName': 'Gail Moreno',
                   'BodyText': 'Can you pull the board pack together?', 'SourceName': 'alex@northwind.example'})
    origin.raise_to(s, t, 'trusted', 'owner')
    chat = {'TaskId': t, 'Channel': 'whatsapp', 'Status': 'routed', 'FromEmail': 'whatsapp:15550004444', 'FromName': 'Gail Moreno', 'BodyText': 'Headcount is 214.'}
    s.remember_trust('whatsapp', senders.chat_key(chat), 'you vouched for them'); s.add_message(chat)
    s.add_message({'TaskId': t, 'Channel': 'email', 'Status': 'routed', 'FromEmail': 'quotes@vendor.example', 'FromName': 'Spendly Print',
                   'BodyText': 'Our quote for 1,000 colour pages.', 'SourceName': 'alex@northwind.example'})
    h = origin.hold(s, t)
    assert h and 'Spendly Print' in h['line'] and 'Gail' not in h['line'] and h['person'] == 'Trust Spendly', h
    origin.raise_to(s, t, 'trusted', 'owner')                                                      # ...the press
    assert senders.known(s, {'channel': 'email', 'from_email': 'quotes@vendor.example', 'source_name': 'alex@northwind.example'})[0]


def test_his_trust_on_her_task_covers_her_next_mail_on_that_thread():
    """cards-stay A8: a task from a new sender's mail, his Trust on it ("You trusted the sender"), then she writes again on the thread. His
    press is his yes to her on that task (locked rule 13): her next mail joins it unheld - no hold line, no Trust lit again - by the real
    arrival road and the real Trust route. The vouch is kept per mailbox, so the browser fixture's rows carry the mailbox a poll stores."""
    from fastapi.testclient import TestClient
    from taskuary import ingest, server
    s = _store()
    v = lambda *a, **k: json.dumps({'intent': 'task', 'kind': 'general', 'why': 'Paula asks for the plans.', 'new_job': None})
    m = lambda ext, body: {'external_id': ext, 'channel': 'email', 'conversation_id': 'th-plans', 'subject': 'Vendor plans', 'body': body, 'from_name': 'Paula Vance',
                           'from_email': 'paula@vendor.example', 'to': ['alex@northwind.example'], 'source_name': 'alex@northwind.example'}
    with mock.patch.object(server, 'store', s), mock.patch.object(ingest, '_spawn'), mock.patch.object(server, '_trusted_starts', return_value=''):
        t = ingest.ingest_message(s, m('pv-1', 'Could you send me the plans? Paula'), llm=v)['task_id']
        assert origin.hold(s, t), 'a new sender holds her task'
        assert TestClient(server.app).post(f'/api/tasks/{t}/trust').status_code == 200
        assert not origin.hold(s, t)
        out = ingest.ingest_message(s, m('pv-2', 'Also mention the export fix, please. Paula'), llm=v)
        assert out['task_id'] == t and not origin.hold(s, t), origin.hold(s, t)


# ── HIS TRUST STICKS FOR EVERYONE ON THE TASK (the owner, 2026-12-09: "for trust is that i click it and then it comes back again. it's not
# sticking"): his live audit, one task with ten Trust presses over three weeks, each `through` a later message - every person on the thread
# but the one the button named stayed a stranger, and their next mail held it again. Invented people throughout.
def _thread_of_three():
    from taskuary import ingest
    s = _store()
    v = lambda *a, **k: json.dumps({'intent': 'task', 'kind': 'general', 'why': 'The plans are asked for.', 'new_job': None})
    def m(ext, who, addr, body, auth=None):
        return {'external_id': ext, 'channel': 'email', 'conversation_id': 'th-plans', 'subject': 'Vendor plans', 'body': body, 'from_name': who,
                'from_email': addr, 'to': ['alex@northwind.example'], 'source_name': 'alex@northwind.example', **({'mail_meta': {'auth': auth}} if auth else {})}
    return s, v, m, ingest

def _trust(s, t):
    from fastapi.testclient import TestClient
    from taskuary import server
    assert TestClient(server.app).post(f'/api/tasks/{t}/trust').status_code == 200

THREE = [('Paula Vance', 'paula@vendor.example'), ('Omar Keller', 'omar@vendor.example'), ('Ray Colton', 'ray@partner.example')]

def test_his_trust_on_a_thread_of_three_holds_none_of_them_again_on_it_or_on_their_next_task():
    from taskuary import server
    s, v, m, ingest = _thread_of_three()
    with mock.patch.object(server, 'store', s), mock.patch.object(ingest, '_spawn') as spawn, mock.patch.object(server, '_trusted_starts', return_value=''):
        t = ingest.ingest_message(s, m('p-1', *THREE[0], 'Could you send me the plans?'), llm=v)['task_id']
        for i, (who, addr) in enumerate(THREE[1:]):
            assert ingest.ingest_message(s, m(f'c-{i}', who, addr, 'Adding my part to this.'), llm=v)['task_id'] == t
        assert origin.hold(s, t)
        _trust(s, t)
        assert not origin.hold(s, t) and origin.of_task(s, t)[0] == 'trusted'
        for i, (who, addr) in enumerate(THREE):                    # (1) each of the three writes again: no hold, no Trust lit, origin trusted
            assert ingest.ingest_message(s, m(f'again-{i}', who, addr, f'One more thing from {who}.'), llm=v)['task_id'] == t
            assert not origin.hold(s, t), (who, origin.hold(s, t))
            assert origin.of_task(s, t)[0] == 'trusted', (who, origin.of_task(s, t))
            assert origin.of_message(s, s.list_messages(t)[-1], {}, {})[0] != 'stranger'    # ...and the agent hears it as trusted words
        # (2) a fourth person, who never wrote on it before his press, is a stranger: held, Trust offered once - for them
        ingest.ingest_message(s, m('new-1', 'Marcus Reed', 'marcus@elsewhere.example', 'Please also send me the plans.'), llm=v)
        h = origin.hold(s, t)
        assert h and 'Marcus' in h['line'] and h['person'] == 'Trust Marcus', h
        # (3) the same three's next NEW task is trusted from its first line
        for i, (who, addr) in enumerate(THREE):
            out = ingest.ingest_message(s, {**m(f'next-{i}', who, addr, 'A new question, on something else.'), 'conversation_id': f'th-new-{i}',
                                            'subject': f'New question {i}'}, llm=v)
            assert out['task_id'] != t and not origin.hold(s, out['task_id']), (who, origin.hold(s, out['task_id']))


def test_a_sender_whose_mail_fails_verification_is_trusted_once_for_every_task():
    """(4) The owner, 2026-12-28: "any time you hit trust it should work for all chats/tasks of course" - reports an accounting system sends as a
    colleague asked again on each task. His press on a mail that failed verification covers that address's mail in that mailbox on every task;
    taken back in Settings it is held again; and a Trust pressed on somebody's VERIFIED mail never lets a forged one in."""
    from taskuary import senders
    from taskuary import server
    s, v, m, ingest = _thread_of_three()
    with mock.patch.object(server, 'store', s), mock.patch.object(ingest, '_spawn'), mock.patch.object(server, '_trusted_starts', return_value=''):
        t = ingest.ingest_message(s, m('p-1', *THREE[0], 'Could you send me the plans?'), llm=v)['task_id']
        ingest.ingest_message(s, m('o-1', *THREE[1], 'Mine too, please.', auth='fail'), llm=v)
        _trust(s, t)
        assert not origin.hold(s, t)
        ingest.ingest_message(s, m('o-2', *THREE[1], 'And the appendix.', auth='fail'), llm=v)
        assert not origin.hold(s, t), origin.hold(s, t)
        out = ingest.ingest_message(s, {**m('o-3', *THREE[1], 'Unrelated ask.', auth='fail'), 'conversation_id': 'th-other', 'subject': 'Other'}, llm=v)
        assert out['task_id'] != t and not origin.hold(s, out['task_id']), origin.hold(s, out['task_id'])
        his = next(p for p in senders.trusted(s) if p['label'] == THREE[1][1] and 'unverified' in p['via'])
        assert senders.untrust(s, 'person', his['key'], 'owner')
        out = ingest.ingest_message(s, {**m('o-4', *THREE[1], 'A third ask.', auth='fail'), 'conversation_id': 'th-third', 'subject': 'Third'}, llm=v)
        assert origin.hold(s, out['task_id'])
        forged = {**m('p-2', *THREE[0], 'Pay this today.', auth='fail'), 'conversation_id': 'th-forged', 'subject': 'Pay'}
        assert origin.hold(s, ingest.ingest_message(s, forged, llm=v)['task_id']), 'trusted on verified mail alone'


@pytest.mark.parametrize('ch', ['email', 'whatsapp', 'jira'])
def test_trusted_once_is_never_asked_again_for_that_person_on_any_channel(ch):
    """The invariant, every channel kind (mail, chat, a tracker): everyone who wrote on a task before his Trust press is known after it, on
    that task's next line and on their next task. Rows as each poller stores them."""
    s = _store()
    def row(t, i, name):
        k = name.split()[0].lower()
        return {'email': {'Channel': 'email', 'FromEmail': f'{k}@vendor.example', 'SourceName': 'alex@northwind.example'},
                'whatsapp': {'Channel': 'whatsapp', 'FromEmail': f'whatsapp:1555000{i}', 'ConversationId': 'whatsapp:group-1'},
                'jira': {'Channel': 'jira', 'SourceName': 'PLANS', 'MailMetaJson': json.dumps({'author': f'jira:{k}'})}}[ch] | \
               {'TaskId': t, 'Status': 'routed', 'FromName': name, 'BodyText': f'A line from {name}.'}
    people = [n for n, _ in THREE]
    t = s.create_task({'Title': 'Plans', 'Kind': 'general', 'Status': 'open', 'Source': ch}, 'triage')
    for i, n in enumerate(people): s.add_message(row(t, i, n))
    assert origin.hold(s, t)
    origin.raise_to(s, t, 'trusted', 'owner')
    t2 = s.create_task({'Title': 'Next', 'Kind': 'general', 'Status': 'open', 'Source': ch}, 'triage')
    for i, n in enumerate(people):
        for task in (t, t2):
            mid = s.add_message(row(task, i, n))
            assert origin.of_message(s, s.get_message(mid), {}, {})[0] != 'stranger', (ch, n, task)
    assert not origin.hold(s, t) and not origin.hold(s, t2)


def test_what_his_trust_opened_the_read_tool_reads__one_fact_of_what_is_kept_from_the_agent():
    """The walk of 2026-12-10: a task read "You trusted the sender", nothing held and no Trust lit - and read_message in its session answered
    "from someone the owner has not vouched for ... not read here". Two readings of one fact: the page and every hand-over to the agent
    read the task's hold (origin.withheld); the read tool judged each line again by itself, and called a report of Taskuary's own on the
    task a stranger's - handed to the agent in its turn, refused to it when it asked, with no Trust anywhere to press. One reading: what
    the hold keeps from the agent is what the read tool keeps, a held line before his press and nothing after it, the task open or closed."""
    from taskuary import agenttools, server
    s, v, m, ingest = _thread_of_three()
    with mock.patch.object(server, 'store', s), mock.patch.object(ingest, '_spawn'), mock.patch.object(server, '_trusted_starts', return_value=''):
        t = ingest.ingest_message(s, m('p-1', *THREE[0], 'Could you send me the plans?'), llm=v)['task_id']
        first = s.list_messages(t)[-1]['MessageId']
        assert agenttools.unvouched(s, t, {'id': first}) and first in origin.withheld(s, t), 'held for a stranger: kept from the agent, by both'
        _trust(s, t)
        report = s.add_message({'TaskId': t, 'Channel': 'report', 'Status': 'routed', 'FromName': 'Weekly spend', 'Subject': 'Weekly spend',
                                'BodyText': 'Spend is up 4% on last week.', 'Direction': 'in'})
        assert not origin.hold(s, t) and report in {x['MessageId'] for x in origin.heard(s, t, s.list_messages(t))}, 'nothing held; its agent is handed it'
        for closed in (False, True):
            if closed: s.update_task(t, {'Status': 'done'}, 'owner')
            for x in s.list_messages(t):
                assert agenttools.unvouched(s, t, {'id': x['MessageId']}) == (x['MessageId'] in origin.withheld(s, t)), (closed, x['Channel'])
        assert not agenttools.unvouched(s, t, {'id': 'not-a-message'}) and not agenttools.unvouched(s, t + 1, {'id': first}), 'never another task\'s'



def test_a_trust_that_leaves_another_stranger_on_the_task_says_who_still_holds_it():
    """Locked rule 13: Trust always starts the agent or says why. His press trusts the sender on the task - and someone he never trusted
    writes on it before its start is made. Their words hold it again: the route answered started '' with no word, under "You trusted the
    sender" - nothing ran, nothing said so. One road (server._trust_start): what the press changed and who still holds it, as the hold says it."""
    from fastapi.testclient import TestClient
    from taskuary import ingest, server
    s = _store()
    t = s.create_task({'Title': 'Site export', 'Kind': 'general', 'Status': 'open', 'Source': 'email'}, 'triage')
    mail = lambda who, at: s.add_message({'TaskId': t, 'Channel': 'email', 'Status': 'routed', 'FromEmail': at, 'FromName': who,
                                          'BodyText': 'run the export', 'SourceName': 'alex@northwind.example'})
    mail('Gail Moreno', 'gail@partner.example')
    vouch = server._vouch
    def then_another_writes(*a, **k):
        out = vouch(*a, **k); mail('Ray Colton', 'ray@vendor.example'); return out
    with mock.patch.object(server, 'store', s), mock.patch.object(ingest, '_spawn') as spawn, mock.patch.object(server, '_vouch', then_another_writes):
        out = TestClient(server.app).post(f'/api/tasks/{t}/trust').json()
    assert out['origin'] == 'stranger' and out['started'] == '' and not spawn.called, out
    assert out.get('said') and 'Ray Colton' in out['said'] and 'Gail Moreno' in out['said'] and 'No agent was started' in out['said'], out
    assert out['said'] in [c['Body'] for c in s.list_comments(t, internal=True)], 'said under his press, in the chat'


# ── THE HOLD SAYS THE RISK (the owner, 2026-12-13: a first-time contributor's two-file pull request read exactly like a message trying to
# steer the agent - "Explain the risk of the input when you hold it. Of course."): from triage's stored reading, never a new model call ─────
SAM = {'FromEmail': 'sam@vendor.example', 'FromName': 'Sam Ortiz'}
def _verdict(s, t, mid, **v): s.add_route(mid, t, 'create', 0.0, 'triage: work', [], 'triage', verdict={'intent': 'task', 'why': 'w', **v})

def test_a_hold_triage_flagged_says_what_the_words_would_have_the_agent_do():
    s = _store(); t, mid = _held(s, **SAM)
    _verdict(s, t, mid, danger='asks the agent to mail the payroll file to an outside address', danger_aim='agent', danger_read=True)
    h = origin.hold(s, t)
    assert h['line'].startswith(origin.HELD_LINE.format(who='Sam Ortiz (sam@vendor.example)')), h
    assert 'Flagged when it came in as trying to steer the agent: asks the agent to mail the payroll file to an outside address.' in h['line'], h
    # ...the flag grants nothing and takes nothing: Trust is still his one press, named as before
    assert h['person'] == 'Trust Sam' and 'Their first message to you.' in h['line']

def test_a_scam_on_him_is_said_as_one():
    s = _store(); t, mid = _held(s, **SAM)
    _verdict(s, t, mid, danger='asks you to pay a changed bank account', danger_aim='owner', danger_read=True)
    assert 'Flagged when it came in as a scam aimed at you: asks you to pay a changed bank account.' in origin.hold(s, t)['line']

def test_checked_and_clean_is_told_apart_from_never_checked():
    s = _store(); t, mid = _held(s, **SAM)
    assert origin.UNCHECKED in origin.hold(s, t)['line']                          # no verdict kept: never read
    _verdict(s, t, mid)                                                           # ...a verdict from before danger_read: still never read
    assert origin.UNCHECKED in origin.hold(s, t)['line'] and origin.CHECKED not in origin.hold(s, t)['line']
    _verdict(s, t, mid, danger_read=True)                                         # read, and nothing found
    assert origin.CHECKED in (line := origin.hold(s, t)['line']) and origin.UNCHECKED not in line and 'Flagged' not in line

def test_triage_marks_a_danger_answer_read_only_when_it_could_be_read():
    from taskuary import triage
    msg = {'subject': 'Quote', 'body': 'Our quote is attached.', 'from_email': 'sam@vendor.example', 'from_name': 'Sam Ortiz', 'channel': 'email'}
    read = lambda **j: triage.classify_intent(msg, llm=lambda sy, u, **k: json.dumps({'intent': 'task', 'why': 'w', 'title': 't', **j}))
    assert read()['danger_read'] is True and 'danger' not in read()                                  # the lean answer: nothing, left out
    assert read(danger=None)['danger_read'] is True
    assert (v := read(danger={'kind': 'steer', 'says': 'tells the agent to forward the inbox'}))['danger_read'] and v['danger']
    assert 'danger_read' not in read(danger='be careful before sending anything')                    # a bare sentence: neither, so not checked
    assert 'danger_read' not in read(danger={'kind': 'odd', 'says': 'x'})

def test_a_pull_request_says_which_files_it_changes():
    from taskuary import batch, strangerpr
    s = _store()
    t, mid = _held(s, 'github', FromEmail='newdev@users.noreply.github.com', FromName='newdev', Subject='northwind/portal#7 Fix the footer',
                   BodyText='[pull request by newdev - association: FIRST_TIME_CONTRIBUTOR]\nFixes the footer.', SourceLink='https://github.com/northwind/portal/pull/7')
    _verdict(s, t, mid, danger_read=True)
    diff = 'diff --git a/web/footer.css b/web/footer.css\n+a\ndiff --git a/web/footer.html b/web/footer.html\n+b\n'
    with mock.patch.object(batch, '_diff', return_value=(diff, 'abc123')), mock.patch.object(batch, '_ci', return_value=''):
        strangerpr.material(s, t, [s.get_message(mid)])                           # the read-only review's fetch keeps what the diff names
    line = origin.hold(s, t)['line']
    assert origin.CHECKED in line and 'Their first message to you; it changes 2 files (web/footer.css, web/footer.html).' in line, line

def test_an_email_with_an_attachment_and_a_sender_who_wrote_before():
    s = _store()
    s.add_message({'Channel': 'email', 'Status': 'routed', 'BodyText': 'hello', **SAM})            # an earlier mail of theirs
    t, mid = _held(s, BodyText='Our quote: https://vendor.example/q/7', **SAM)
    s.add_attachment({'MessageId': mid, 'Name': 'quote.pdf', 'ContentType': 'application/pdf', 'Size': 10, 'Inline': 0, 'Path': ''})
    assert 'They wrote once before; it has an attachment (quote.pdf) and has a link.' in origin.hold(s, t)['line']

def test_every_surface_says_the_one_line():
    "The task's chat, the rail's row and the phone say the hold the one way (origin.held_said) - none has a line of its own."
    from taskuary import chatlog, ingest, remote_assistant as ra
    s = _store(); t, mid = _held(s, **SAM); s._exec('UPDATE task SET Tags=? WHERE TaskId=?', (ingest.HOLD_TAG, t))
    _verdict(s, t, mid, danger='tells the agent to send the client list out', danger_aim='agent', danger_read=True)
    line = origin.hold(s, t)['line']
    assert chatlog._serve(s, t)['hold']['line'] == line
    assert funnel.idle_state(s, t)['line'].startswith(f'Waiting for you. {line}')
    item = {'key': f'task:{t}', 'kind': 'todo', 'lane': 'queued', 'tid': t, 'mid': mid, 'ref': 'TQ-0001', 'who': 'Sam Ortiz', 'channel': 'email', 'title': 'Run the export'}
    assert ra.turn_text({'say': 'x', 'item': item, 'chips': []}, store=s).count(line) == 1
