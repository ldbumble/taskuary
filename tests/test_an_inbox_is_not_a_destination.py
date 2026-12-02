"""A chat Taskuary READS is not a chat Taskuary writes to.

Report #140 "Assistant for Backend Monitoring" was posting its alert into the WhatsApp group it
takes its messages from. Nobody chose that: `send_targets` offered every input source as a
destination ("a chat you already take messages from"), sorted the list by most recent activity - so
a busy input group is always first and the owner's own chat, which has no timestamp, is always last
- and flipping on "AND ALSO TELL ME ON" called firstDest(), which took the first one.

It sat harmless for months because the alert block was DEAD for Assistant-sourced reports; when
06447455 made it fire, the first thing it did was post into the group (the owner, 2026-09-17: "it
should never send to input channels ... default should be the assistant channel").

The loop that looks like it follows - our own message read back in as a question - never happened:
the bridge stamps Taskuary's own sends and poll_whatsapp discards them before either interceptor.
"""
import json

import pytest

from taskuary import problems, outbound, reports
from taskuary.store import MemoryStore


@pytest.fixture
def store():
    s = MemoryStore()
    s.save_connector({'Type': 'whatsapp', 'Name': 'WhatsApp', 'Active': 1,
                      'ConfigJson': json.dumps({'assistant_chat': '15551234567@s.whatsapp.net'})}, 'test')
    s.save_source({'Channel': 'whatsapp', 'Address': '120363000000000001@g.us', 'Active': 1,
                   'Owner': 'test', 'ConfigJson': '{}'}, 'test')
    return s


def test_a_source_chat_is_an_inbox(store):
    assert outbound.input_chats(store)['whatsapp'] == {'120363000000000001@g.us'}


def test_an_email_source_is_not_an_inbox_in_this_sense(store):
    """Mailing yourself is an ordinary thing a report does - "Automation ideas" does it today."""
    store.save_source({'Channel': 'email', 'Address': 'owner@example.com', 'Active': 1,
                       'Owner': 'test', 'ConfigJson': '{}'}, 'test')
    assert 'email' not in outbound.input_chats(store)


def test_the_group_it_reads_is_refused_as_a_destination(store):
    why = outbound.refuse_input_chat(store, 'whatsapp', '120363000000000001@g.us')
    assert 'inbox, not a destination' in why


def test_the_owners_own_chat_is_not_refused(store):
    assert outbound.refuse_input_chat(store, 'whatsapp', '15551234567@s.whatsapp.net') == ''


def test_an_alert_addressed_at_an_inbox_does_not_send_and_says_why(store):
    """At the DOOR, not only in the picker: #140 already holds the old address."""
    cfg = {'title': 'Assistant for Backend Monitoring',
           'alert': {'channel': 'whatsapp', 'to': '120363000000000001@g.us'}}
    src = {'SourceId': 140, 'Address': 'Assistant for Backend Monitoring'}
    with pytest.raises(RuntimeError, match='it is an inbox, not a destination'):
        reports.send_alert(store, src, cfg, '1 came back', 'head', 'body')


def test_nothing_was_filed_for_the_refused_alert(store):
    """A send that never happened must not leave a receipt saying it did."""
    cfg = {'title': 'x', 'alert': {'channel': 'whatsapp', 'to': '120363000000000001@g.us'}}
    before = len(store.scan_messages())
    with pytest.raises(RuntimeError):
        reports.send_alert(store, {'SourceId': 140, 'Address': 'x'}, cfg, 'why', 'head', 'body')
    assert len(store.scan_messages()) == before


def test_an_alert_whose_send_fails_is_never_kept_as_sent(store):
    """Draft first, sent on the provider's receipt - the report's own road: the row read 'sent' before the send was even tried."""
    from unittest import mock
    from taskuary import remote_assistant
    cfg = alerting(store)
    remote_assistant.owner_spoke(store, 'whatsapp', cfg['alert']['to'])
    for fails in (RuntimeError('the bridge is not connected to WhatsApp'), None):
        with mock.patch('taskuary.outbound.send_out', **({'side_effect': fails} if fails else {'return_value': {'ok': True}})), pytest.raises(Exception):
            reports.send_alert(store, {'SourceId': 140, 'Address': 'x'}, cfg, 'why', 'head', 'body')
    assert [m['Status'] for m in store._rows("SELECT Status FROM message WHERE Direction='out' ORDER BY MessageId")] == ['draft', 'draft']


# ── ...and what it says when it does send ───────────────────────────────────────────────
# "Assistant for Backend Monitoring: 1 came back." then "Assistant for Backend Monitoring -
# 1 line(s)" then the finding: the name twice and a plural nobody writes, on a phone screen.
def sent_text(store, cfg, why, head, body):
    from unittest import mock
    from taskuary import remote_assistant
    # the owner's own chat hears an alert only while they are talking there (test_phone_only_when_asked): here they are
    remote_assistant.owner_spoke(store, 'whatsapp', cfg['alert']['to'])
    with mock.patch('taskuary.outbound.send_out', return_value={'channel': 'whatsapp'}):
        reports.send_alert(store, {'SourceId': 140, 'Address': 'x'}, cfg, why, head, body)
    return store.scan_messages()[0]['BodyText']


def alerting(store):
    return {'title': 'Assistant for Backend Monitoring',
            'alert': {'channel': 'whatsapp', 'to': '15551234567@s.whatsapp.net'}}


def test_the_report_names_itself_once(store):
    text = sent_text(store, alerting(store), '1 came back',
                     'Assistant for Backend Monitoring - 1 line(s)', 'the ledger job has not run')
    assert text.count('Assistant for Backend Monitoring') == 1
    assert 'line(s)' not in text
    assert text.startswith('Assistant for Backend Monitoring: 1 came back.')
    assert text.endswith('the ledger job has not run')


def test_a_headline_that_says_something_new_is_kept(store):
    """Only the ECHO goes. A row report's "12 rows" is news and stays."""
    text = sent_text(store, alerting(store), 'more than expected', '12 rows (capped at 200)', 'a\nb')
    assert '12 rows (capped at 200)' in text


def test_a_note_you_wrote_still_rides_along(store):
    cfg = alerting(store)
    cfg['alert']['note'] = 'check the VPN first'
    assert 'check the VPN first' in sent_text(store, cfg, 'x', 'Assistant for Backend Monitoring - 1 line(s)', 'y')


# ── ...and a refused alert is not SILENT ────────────────────────────────────────────────
# Refused at the door, it was a log line and nothing else: the owner went a week "not getting those
# messages" (2026-09-24). It rings the bell - one item per report, never a row on the rail (2026-09-28).
def _alerts(s): return [p for p in problems.collect(s) if p['key'].startswith('report_alert:')]


def test_a_refused_alert_rings_the_bell_once_and_files_no_row():
    s = MemoryStore()
    s.save_source({'Channel': 'whatsapp', 'Address': 'ops-room@g.test', 'Active': 1, 'Owner': 'test', 'ConfigJson': '{}'}, 'test')
    sid = s.save_source({'Channel': 'report', 'Address': 'Nightly checks', 'Active': 1, 'ConfigJson': '{}'}, 't')
    cfg = {'title': 'Nightly checks', 'alert': {'channel': 'whatsapp', 'to': 'ops-room@g.test'}}
    src = {'SourceId': sid, 'Address': 'Nightly checks'}
    err = reports.alert_or_file(s, src, cfg, '1 came back', 'head', 'the ledger job has not run')
    assert 'inbox, not a destination' in err
    assert not [m for m in s.scan_messages() if m.get('Channel') == 'report']
    assert len(_alerts(s)) == 1 and 'ops-room@g.test' in _alerts(s)[0]['detail']
    reports.alert_or_file(s, src, cfg, '1 came back', 'head', 'again, an hour later')
    assert len(_alerts(s)) == 1


def test_an_alert_that_went_clears_the_bell():
    from unittest import mock
    s = MemoryStore()
    sid = s.save_source({'Channel': 'report', 'Address': 'x', 'Active': 1, 'ConfigJson': '{}'}, 't')
    s.set_setting(f'{reports.SEND_FAILED}alert:{sid}', json.dumps({'what': 'w', 'error': 'e', 'at': '2026-09-28 08:00:00'}), 't')
    cfg = {'title': 'Nightly checks', 'alert': {'channel': 'whatsapp', 'to': 'me@s.test'}}
    with mock.patch('taskuary.outbound.send_out', return_value={'channel': 'whatsapp'}):
        assert reports.alert_or_file(s, {'SourceId': sid, 'Address': 'x'}, cfg, 'why', 'head', 'body') is None
    assert not _alerts(s)
