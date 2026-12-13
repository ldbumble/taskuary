"""Trust their organisation (the owner, 2026-10-22: "hit trust domain and then all users from that domain are good"). A Teams
colleague from a sister organisation - another Microsoft tenant - read as a stranger: the directory lookup 404s outside the owner's
own tenant and nothing said the two were one company. One press now names the sender's organisation as the owner's: its mail
domain, and the Teams tenant it was learned with, from the chat's own member list when the line did not carry it."""
import json
from unittest import mock

import pytest

from taskuary import chatlog, origin, senders
from tests.test_origin import trust_reads_are_trust_inputs  # noqa: F401 - every judgement here reads only store.TRUST_INPUTS
from taskuary.store import MemoryStore


def _task(s, **m):
    t = s.create_task({'Title': 'x', 'Kind': 'coding', 'Source': m.get('Channel', 'email')}, 'router')
    s.add_message({'TaskId': t, 'Status': 'routed', **m}); return t


def test_trusting_a_mail_sender_s_organisation_trusts_everyone_at_that_domain():
    s = MemoryStore()
    t = _task(s, Channel='email', FromEmail='gail@partner.example')
    assert origin.of_task(s, t)[0] == 'stranger'
    assert senders.trust_org(s, t, 'owner') == {'domain': 'partner.example', 'tenant': ''}
    assert origin.of_task(s, t)[0] == 'trusted'
    later = _task(s, Channel='email', FromEmail='omar@partner.example')                 # a colleague of theirs, never seen
    assert origin.of_task(s, later)[0] == 'trusted'
    assert origin.of_task(s, _task(s, Channel='email', FromEmail='x@elsewhere.example'))[0] == 'stranger'


def test_a_public_mail_domain_is_never_one_organisation():
    s = MemoryStore(); t = _task(s, Channel='email', FromEmail='someone@gmail.com')
    with pytest.raises(ValueError, match='public mail service'): senders.trust_org(s, t, 'owner')
    assert senders.trusted_orgs(s) == [] and origin.of_task(s, t)[0] == 'stranger'


def test_a_teams_sender_from_another_tenant_is_placed_by_the_chat_s_members():
    s = MemoryStore()
    line = dict(Channel='teams', FromEmail='teams:aaaa-1', SourceName='alex@northwind.example', ConversationId='teams:19:room@thread.v2')
    t = _task(s, **line)
    member = {'tenant': 'tenant-sister', 'email': 'ethan@sister.example'}
    with mock.patch('taskuary.channels.teams_member', return_value=member) as ask:
        assert senders.trust_org(s, t, 'owner') == {'domain': 'sister.example', 'tenant': 'tenant-sister'}
        assert chatlog.settled(10)        # ...the judging its writes queued (origin.judge on the chat log's worker) is through before the count
        asked = ask.call_count        # (the hold's sender and the press both read the member - channels.teams_member keeps it, one call to Teams)
        # a colleague of theirs in another chat, recorded with their tenant at ingest: trusted without asking anyone
        other = _task(s, **{**line, 'FromEmail': 'teams:bbbb-2', 'MailMetaJson': json.dumps({'tenant': 'tenant-sister'})})
        assert origin.of_task(s, other)[0] == 'trusted'
        assert chatlog.settled(10)
    assert ask.call_count == asked


def test_his_untrust_during_a_build_is_not_lost_under_the_settings_it_read_first():
    """Red team round 7: a build holds the settings it read first (held_settings); a hold judged on them was stamped with the generation read
    later, so his Untrust pressed from another thread mid-build left the task unheld after it - until some other trust write."""
    import threading
    s = MemoryStore()
    t1, t2 = (_task(s, Channel='email', FromEmail=f'{w}@partner.example', MailMetaJson='{"auth": "pass"}') for w in ('gail', 'omar'))
    senders.trust_org(s, t1, 'owner')
    with s.held_settings():
        assert not origin.hold(s, t1) and senders.trusted_orgs(s)              # ...the build reads trusted_orgs once
        (w := threading.Thread(target=lambda: s.set_setting('trusted_orgs', '[]', 'owner'))).start(); w.join()
        origin.hold(s, t2)                                                      # judged on what the build read
    assert origin.hold(s, t2)                                                   # after it, his Untrust stands


def test_a_teams_member_list_is_asked_once_ever_so_a_restart_never_opens_a_task_on_a_call_to_teams():
    # ...live: after a restart the first open of a task a Teams person wrote on waited on the chat's member list - 11 s on one page
    from taskuary import channels, config
    (config.home() / 'cache' / 'teams_members.json').unlink(missing_ok=True); channels._MEMBER.clear()
    r = mock.Mock(status_code=200, json=lambda: {'value': [{'userId': 'u-erin', 'tenantId': 'T-OTHER', 'email': 'erin@vendor.example'}]})
    with mock.patch('taskuary.outbound._graph_token', return_value='tok'), mock.patch('taskuary.outbound._source_connector_id', return_value=1), \
         mock.patch('taskuary.channels.requests.get', return_value=r) as get:
        a = channels.teams_member(None, 'alex', 'teams:19:chat-1', 'teams:u-erin')
        channels._MEMBER.clear()                                   # ...a restart: the process forgot, the disk did not
        b = channels.teams_member(None, 'alex', 'teams:19:chat-1', 'teams:u-erin')
    assert a == b == {'tenant': 't-other', 'email': 'erin@vendor.example'} and get.call_count == 1
    r.status_code, r.json = 503, lambda: {}                       # ...a failed read is never kept: it is asked again next time
    with mock.patch('taskuary.outbound._graph_token', return_value='tok'), mock.patch('taskuary.outbound._source_connector_id', return_value=1), \
         mock.patch('taskuary.channels.requests.get', return_value=r) as get:
        channels.teams_member(None, 'alex', 'teams:19:chat-2', 'teams:u-ray'); channels._MEMBER.clear()
        channels.teams_member(None, 'alex', 'teams:19:chat-2', 'teams:u-ray')
    assert get.call_count == 2
