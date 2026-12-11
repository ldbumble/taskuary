"""A From address is a claim; the receiving server's Authentication-Results is the evidence (DMARC/DKIM).

A forged From - a colleague's address, or the owner's own domain, typed into a stranger's mail - must not be trusted
for an unattended start. No results at all keeps today's rules, so mail stored before this never flips."""
import email, json
from unittest import mock
from taskuary import ingest, mailauth, origin, senders, imapmail
from taskuary.channels import _header_marks
from taskuary.store import MemoryStore

FROM = ('From', 'Erin Blake <erin@northwind.example>')
RCV = ('Received', 'from mail.vendor.example (mail.vendor.example [192.0.2.7]) by mx.northwind.example with ESMTPS id 4f; Tue, 6 Oct 2026')
def AR(v): return ('Authentication-Results', v)

def test_dmarc_pass_and_fail():
    assert mailauth.verdict([AR('mx.northwind.example; spf=pass smtp.mailfrom=northwind.example; dmarc=pass header.from=northwind.example'), RCV, FROM]) == 'pass'
    assert mailauth.verdict([AR('mx.northwind.example; dmarc=fail (p=reject dis=none) header.from=northwind.example'), RCV, FROM]) == 'fail'
    assert mailauth.verdict([AR('mx.northwind.example; dmarc=quarantine header.from=northwind.example'), RCV, FROM]) == 'fail'

def test_a_quoted_semicolon_a_pass_for_another_domain_and_two_froms_are_no_pass():
    """Red team round 7: the receiver's own honest stamp echoing a sender's quoted `"x;dmarc=pass"@...` read as a pass; a dmarc pass for
    another header.from counted for this From; and with two From headers the first won whichever the receiver judged."""
    quoted = 'mx.northwind.example; spf=pass smtp.mailfrom="x;dmarc=pass"@attacker.example; dkim=none; dmarc=fail header.from=northwind.example'
    assert mailauth.verdict([AR(quoted), RCV, FROM]) == 'fail'
    assert mailauth.verdict([AR('mx.northwind.example; dmarc=pass header.from=attacker.example'), RCV, FROM]) == 'none'
    two = [AR('mx.northwind.example; dmarc=pass header.from=northwind.example'), RCV, FROM, ('From', 'Mallory <m@attacker.example>')]
    assert mailauth.verdict(two) == 'none'
    assert mailauth.verdict([AR('mx.northwind.example; dmarc=pass'), RCV, FROM]) == 'pass'        # ...a pass that names no header.from, as before


def test_aligned_dkim_pass_is_a_pass_and_an_unaligned_one_is_not():
    assert mailauth.verdict([AR('mx.northwind.example; dkim=pass header.d=northwind.example; dmarc=none'), RCV, FROM]) == 'pass'
    assert mailauth.verdict([AR('mx.northwind.example; dkim=pass header.d=mail.northwind.example'), RCV, FROM]) == 'pass'
    assert mailauth.verdict([AR('mx.northwind.example; dkim=pass header.d=vendor.example'), RCV, FROM]) == 'none'
    assert mailauth.verdict([AR('mx.northwind.example; dkim=pass header.d=vendor.example; dmarc=fail header.from=northwind.example'), RCV, FROM]) == 'fail'

def test_aligned_dkim_fail_with_no_pass_is_a_fail():
    assert mailauth.verdict([AR('mx.northwind.example; dkim=fail (bad signature) header.d=northwind.example'), RCV, FROM]) == 'fail'

def test_a_pass_the_sender_typed_is_never_the_receiving_server_s():
    "The red team, 2026-11-24 (T1c): a server that stamps nothing left the sender's own 'dmarc=pass' the top-most result - read as verified."
    typed = AR('mx.google.example; dkim=pass header.d=northwind.example; dmarc=pass header.from=northwind.example')
    hs = [('Received', 'from smtp.evil.example by mx.smallhost.example with ESMTP'), ('Received', 'from [198.51.100.9] by smtp.evil.example'), FROM, typed]
    assert mailauth.verdict(hs) == 'none' and mailauth.verdict(hs, internal=True) == 'none'
    assert mailauth.verdict([FROM, typed]) == 'none'                                  # ...and with no Received at all, nobody took it in
    assert mailauth.verdict([FROM, AR('dmarc=pass header.from=northwind.example')]) == 'none'     # a nameless one is Exchange's on Graph only
    # Gmail's shape: an IP-only hand-over on top, its ARC result above the hop that took the mail in, its plain result below that hop
    gmail = [('Received', 'by 2002:a05:7300:5d8b with SMTP id x'), ('ARC-Authentication-Results', 'i=1; mx.google.example; dmarc=pass header.from=northwind.example'),
             ('Received', 'from mail.vendor.example by mx.google.example'), AR('mx.google.example; dmarc=pass header.from=northwind.example'), FROM]
    assert mailauth.verdict(gmail) == 'pass'

def test_a_result_below_the_receivers_own_hop_is_the_senders_typing():
    """Red team round 6: on a server that stamps nothing (or stamps under another id), a result typed under the receiving host's own id sat
    below its Received with no other hop between - and read as its word. Headers are prepended: only what stands above that hop is its own."""
    typed = AR('mx.northwind.example; dkim=pass header.d=northwind.example; dmarc=pass header.from=northwind.example')
    arc = ('ARC-Authentication-Results', 'i=1; mx.northwind.example; dmarc=pass header.from=northwind.example')
    for forged in (typed, arc):
        assert mailauth.verdict([RCV, forged, FROM]) == 'none'
        assert mailauth.verdict([RCV, FROM, forged]) == 'none'
        assert mailauth.verdict([AR('mta7.northwind.example; dmarc=none'), RCV, forged, FROM]) == 'none'       # ...it stamps under another id
        # ...nor under a hop the sender typed too, in the receiver's name, with the result above it
        assert mailauth.verdict([RCV, forged, ('Received', 'from localhost by mx.northwind.example'), FROM]) == 'none'
        # ...nor where the hop that took the mail in names no host: the sender's own typed hop is not the receiver
        assert mailauth.verdict([('Received', 'from smtp.evil.example by 10.0.0.5 with ESMTP'), forged, ('Received', 'from x by mx.northwind.example'), FROM]) == 'none'
        assert mailauth.verdict([forged, RCV, FROM]) == 'pass'                                                 # the stamped shape still passes

def test_a_sibling_host_of_the_receivers_own_domain_is_not_the_receiver():
    "Red team round 4: a typed result under the id of another host of the receiving organisation read as the receiving server's own word."
    for name, v in (('Authentication-Results', 'mail.northwind.example; dmarc=pass header.from=northwind.example'),
                    ('ARC-Authentication-Results', 'i=1; relay.northwind.example; dmarc=pass header.from=northwind.example')):
        assert mailauth.verdict([AR('mx.northwind.example; dmarc=none'), (name, v), RCV, FROM]) == 'none', name
        assert mailauth.verdict([(name, v), RCV, FROM]) == 'none', name
    # ...and the receiver's own id is believed only above the first hop someone else wrote: below it, it is the sender's typing
    typed = AR('mx.northwind.example; dmarc=pass header.from=northwind.example')
    assert mailauth.verdict([RCV, ('Received', 'from [198.51.100.9] by smtp.vendor.example'), FROM, typed]) == 'none'
    assert mailauth.verdict([typed, RCV, ('Received', 'from [198.51.100.9] by smtp.vendor.example'), FROM]) == 'pass'

def test_exchange_internal_mail_is_a_pass():
    assert mailauth.verdict({'From': FROM[1], 'X-MS-Exchange-Organization-AuthAs': 'Internal', 'X-MS-Exchange-Organization-AuthSource': 'mx01.northwind.example'}, internal=True) == 'pass'
    assert mailauth.verdict({'From': FROM[1], 'X-MS-Exchange-Organization-AuthAs': 'Internal',
                             'X-MS-Exchange-Organization-AuthSource': 'mx01.northwind.example'}) == 'none'   # IMAP: just text
    assert mailauth.verdict({'From': FROM[1], 'X-MS-Exchange-Organization-AuthAs': 'Anonymous'}, internal=True) == 'none'

def test_no_results_is_none():
    assert mailauth.verdict([FROM, ('Received', 'from mx.vendor.example')]) == 'none'
    assert mailauth.verdict([]) == 'none' and mailauth.verdict(None) == 'none'

def test_folded_case_insensitive_exchange_style_and_graph_shape():
    v = 'spf=pass (sender IP is 192.0.2.1)\r\n smtp.mailfrom=northwind.example; DKIM=Pass (signature was verified)\r\n\theader.d=Northwind.example;dmarc=pass action=none header.from=northwind.example;compauth=pass reason=100'
    assert mailauth.verdict([{'name': 'from', 'value': FROM[1]}, {'name': 'authentication-results', 'value': v}], internal=True) == 'pass'

def test_a_fail_anywhere_beats_a_pass_a_sender_could_have_written_themselves():
    hs = [AR('mx.northwind.example; dmarc=fail header.from=northwind.example'), AR('forged.example; dmarc=pass'), RCV, FROM]
    assert mailauth.verdict(hs) == 'fail'

def test_arc_results_count_only_from_the_receiving_server():
    arc = ('ARC-Authentication-Results', 'i=1; mx.northwind.example; dmarc=pass header.from=northwind.example')
    assert mailauth.verdict([AR('mx.northwind.example; dmarc=none'), arc, RCV, FROM]) == 'pass'
    other = ('ARC-Authentication-Results', 'i=1; relay.vendor.example; dmarc=pass header.from=northwind.example')
    assert mailauth.verdict([AR('mx.northwind.example; dmarc=none'), other, RCV, FROM]) == 'none'


def _store():
    s = MemoryStore(); s.set_setting('owner_email', 'alex@northwind.example', 't')
    s.save_source({'Channel': 'email', 'Address': 'alex@northwind.example', 'Owner': 'me', 'Active': 1}, 't')
    return s

def _msg(frm, **kw): return {'channel': 'email', 'from_email': frm, 'source_name': 'alex@northwind.example', **kw}

def test_known_refuses_a_failed_colleague_address_and_keeps_pass_and_none():
    s = _store()
    with mock.patch.object(s, 'trusted_sender', return_value=True):
        ok, why = senders.known(s, _msg('ray@partner.example', auth='fail'))
        assert not ok and 'failed sender verification' in why and 'ray@partner.example' in why
        assert senders.known(s, _msg('ray@partner.example', auth='pass'))[0]
        assert senders.known(s, _msg('ray@partner.example'))[0]

def test_an_own_domain_from_with_dmarc_fail_is_not_trusted():
    s = _store()
    assert senders.known(s, _msg('erin@northwind.example', auth='pass'))[0]
    assert not senders.known(s, _msg('erin@northwind.example'))[0]           # ...unverified, his domain is anyone's to type (F3)
    assert not senders.known(s, _msg('erin@northwind.example', auth='fail'))[0]
    assert not senders.known(s, _msg('erin@northwind.example', MailMetaJson=json.dumps({'auth': 'fail'})))[0]
    assert not senders.known(s, _msg('alex@northwind.example', auth='fail'))[0]

def test_origin_marks_a_forged_own_domain_task_stranger():
    s = _store(); t = s.create_task({'Title': 'a', 'Kind': 'coding', 'Source': 'email'}, 'router')
    s.add_message({'TaskId': t, 'Channel': 'email', 'SourceName': 'alex@northwind.example', 'FromEmail': 'erin@northwind.example',
                   'Subject': 'x', 'BodyText': 'y', 'Status': 'routed', 'MailMetaJson': json.dumps({'folder': 'inbox', 'auth': 'fail'})})
    o, why = origin.of_task(s, t)
    assert o == 'stranger' and 'forged' in why


def _meta(s, ext): return json.loads(s.message_by_external(ext)['MailMetaJson'])

def test_a_graph_message_records_its_verdict_beside_the_mail_meta():
    m = {'internetMessageHeaders': [{'name': 'From', 'value': FROM[1]},
                                    {'name': 'Authentication-Results', 'value': 'mx.northwind.example; dmarc=fail header.from=northwind.example'}]}
    marks = _header_marks(m)
    assert marks['auth'] == 'fail'
    s = _store()
    ingest.ingest_message(s, file_only=True, llm=None, msg={'external_id': 'graph:g1', 'subject': 's', 'body': 'b', 'sent_at': '2026-10-01 09:00',
                                                            **_msg('erin@northwind.example'), **marks, 'mail_meta': {'folder': 'inbox'}})
    assert _meta(s, 'graph:g1') == {'folder': 'inbox', 'auth': 'fail'}

def test_an_imap_raw_message_records_its_verdict():
    raw = (b'Authentication-Results: mx.northwind.example;\r\n dkim=pass header.d=northwind.example;\r\n dmarc=pass header.from=northwind.example\r\n'
           b'Received: from mail.vendor.example by mx.northwind.example with ESMTPS id 4f\r\n'
           b'From: Erin Blake <erin@northwind.example>\r\nSubject: s\r\n\r\nbody\r\n')
    marks = imapmail.protocol_marks(email.message_from_bytes(raw))
    assert marks['auth'] == 'pass'
    s = _store()
    ingest.ingest_message(s, file_only=True, llm=None, msg={'external_id': 'imap:i1', 'subject': 's', 'body': 'b', 'sent_at': '2026-10-01 09:00',
                                                            **_msg('erin@northwind.example'), **marks})
    assert _meta(s, 'imap:i1')['auth'] == 'pass'


def test_exchange_compauth_pass_rescues_a_forwarded_mail_from_fail():
    v = 'spf=fail smtp.mailfrom=northwind.example; dkim=fail (body hash did not verify) header.d=northwind.example; dmarc=fail action=none header.from=northwind.example; compauth=pass reason=130'
    assert mailauth.verdict([AR(v), RCV, FROM], internal=True) != 'fail'
    for c in ('softpass reason=201', 'none reason=405', 'fail reason=000'):
        assert mailauth.verdict([AR(v.replace('pass reason=130', c)), RCV, FROM], internal=True) == 'fail'

def test_nested_parens_parse_in_linear_time():
    # ...one pass over a hostile header (mailauth._uncomment): 100k deep is one comment gone, the result after it read
    deep = 'mx.northwind.example; ' + '(' * 100_000 + ')' * 100_000 + ' dmarc=pass'
    assert mailauth._uncomment(deep) == 'mx.northwind.example;   dmarc=pass'
    assert mailauth.verdict([AR(deep), RCV, FROM]) == mailauth.verdict([AR('mx.northwind.example; (one) dmarc=pass'), RCV, FROM]) == 'pass'

def test_a_forged_nameless_pass_below_exchange_s_own_result_is_not_trusted():
    real = AR('spf=none smtp.mailfrom=vendor.example; dkim=none (message not signed); dmarc=none action=none header.from=northwind.example')
    assert mailauth.verdict([FROM, real, AR('dmarc=pass header.from=northwind.example')]) == 'none'

def test_exchange_internal_is_honoured_only_where_exchange_wrote_it():
    hs = {'From': FROM[1], 'X-MS-Exchange-Organization-AuthAs': 'Internal'}
    assert mailauth.verdict(hs, internal=True) == 'pass' and mailauth.verdict(hs) == 'none'
    raw = b'X-MS-Exchange-Organization-AuthAs: Internal\r\nFrom: Erin Blake <erin@northwind.example>\r\nSubject: s\r\n\r\nb\r\n'
    assert 'auth' not in imapmail.protocol_marks(email.message_from_bytes(raw))
    assert _header_marks({'internetMessageHeaders': [{'name': 'From', 'value': FROM[1]},
                                                     {'name': 'X-MS-Exchange-Organization-AuthAs', 'value': 'Internal'}]})['auth'] == 'pass'

def test_a_header_that_breaks_the_parser_never_blocks_the_poll():
    with mock.patch.object(mailauth, 'verdict', side_effect=RuntimeError('bad header')):
        assert 'auth' not in _header_marks({'internetMessageHeaders': [{'name': 'From', 'value': FROM[1]}]})
        assert 'auth' not in imapmail.protocol_marks(email.message_from_bytes(b'From: a@b.example\r\n\r\nx'))
