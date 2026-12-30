"""His saved signature is a fact his agent is given (signatures.told; the owner, 2026-12-11: "email signs like posts"): what the agent
proposes is the whole letter, the card shows it whole and editable, and his press sends exactly the box - nothing signed, cut, or swapped
for the draft (locked rule 11)."""
import json
from unittest import mock

import pytest

from taskuary import outbound, responder, signatures, verdicts
from taskuary.store import MemoryStore
from taskuary.testing import Factory

SIG = 'Alex Doyle\nOperations | Northwind'
NW, SIDE = 'alex@northwind.example', 'alex@board.example'


@pytest.fixture
def s():
    s = MemoryStore()
    s.set_setting('email_signature', SIG, 'owner')
    return s


def thread(s, channel='email', box=NW, draft=None):
    f = Factory(s)
    tid = f.task(title='August export', kind='reply')
    mid = f.message(tid, channel=channel, from_email='erin@northwind.example', from_name='Erin Blake', source_name=box,
                    conversation_id=f'{channel}:c1', subject='August export')
    return tid, mid, f.review(tid, mid, draft=draft)


def send(s, rid, text=None):
    """Approve with `text` in the box; what reached the provider."""
    with mock.patch.object(outbound, 'reply_to_message', return_value={'channel': 'email', 'to': ['erin@northwind.example']}) as out, \
         mock.patch.object(outbound, 'send_block', return_value=''), mock.patch.object(outbound, 'can_reply', return_value=True), \
         mock.patch('taskuary.learning.learn_from'):
        got = verdicts.decide(s, s.get_review(rid), 'approve', text)
    return got, (out.call_args.args[2] if out.called else None)


def test_the_owners_own_typed_reply_goes_as_the_box_held_it(s):
    # the empty box opened on the block, so what he typed goes with it; a block he cleared stays cleared - sending signs nothing (2026-11-17)
    _, _, rid = thread(s, draft='')
    got, body = send(s, rid, f'Hi Erin,\n\nAttached.\n\n{SIG}')
    assert got['ok'], got
    assert body == f'Hi Erin,\n\nAttached.\n\n{SIG}'
    _, _, rid = thread(s, draft='')
    assert send(s, rid, 'Hi Erin,\n\nAttached.')[1] == 'Hi Erin,\n\nAttached.'


def test_a_signed_draft_sent_unedited_is_an_approve(s):
    _, _, rid = thread(s, draft=f'Hi Erin,\n\nThe export ran.\n\n{SIG}')
    got, body = send(s, rid)
    assert body == f'Hi Erin,\n\nThe export ran.\n\n{SIG}' and got['status'] == 'approved'


def test_an_already_signed_draft_is_not_signed_twice(s):
    _, _, rid = thread(s, draft=f'Hi Erin,\n\nThe export ran.\n\n{SIG}')
    _, body = send(s, rid, f'Hi Erin,\n\nThe export ran - all rows.\n\n{SIG}')
    assert body.count('Operations | Northwind') == 1


def test_the_box_goes_exactly_as_it_holds_his_signature_and_all(s):
    """A box holding only his saved signature was read as an EMPTY box: with a draft filed, the draft went in place of what he typed; with
    none, the press was refused "only your signature in the box". And his edit ending in the signature was compared with the draft above it.
    One design now: the box is the letter, whole - what it holds goes, nothing stripped, appended or swapped for the draft."""
    _, _, rid = thread(s, draft='')
    got, body = send(s, rid, SIG)
    assert got['ok'] and body == SIG, got
    _, _, rid = thread(s, draft='Hi Erin,\n\nThe export ran.')
    got, body = send(s, rid, SIG)
    assert got['ok'] and body == SIG and got['status'] == 'edited', (got, body)
    _, _, rid = thread(s, draft=f'Hi Erin,\n\nThe export ran.\n\n{SIG}')
    mine = f'Hi Erin,\n\nThe export ran - all rows.\n\n{SIG}'
    got, body = send(s, rid, mine)
    assert body == mine and got['status'] == 'edited'
    _, _, rid = thread(s, draft='Hi Erin,\n\nThe export ran.')
    got, body = send(s, rid, f'Hi Erin,\n\nThe export ran.\n\n{SIG}')
    assert body == f'Hi Erin,\n\nThe export ran.\n\n{SIG}' and got['status'] == 'edited', 'his signature put on is his edit, sent as typed'


def test_a_chat_reply_gets_no_signature(s):
    _, _, rid = thread(s, channel='teams', box='Erin Blake', draft='on it')
    _, body = send(s, rid, 'on it - done by noon')
    assert body == 'on it - done by noon'


def test_switch_off_no_signature_anywhere(s):
    s.set_setting('sign_replies', '0', 'owner')
    _, _, rid = thread(s, draft='')
    assert responder.signature_for(s) == '' and 'his saved email signature' not in signatures.told(s)
    _, body = send(s, rid, 'Hi Erin,\n\nAttached.')
    assert body == 'Hi Erin,\n\nAttached.'


def test_each_mailbox_signs_as_itself(s):
    s.save_connector({'Type': 'outlook', 'Name': 'Outlook', 'Active': 1, 'ConfigJson': json.dumps({'address': NW})}, 't')
    b = s.save_connector({'Type': 'imap', 'Name': 'Board', 'Active': 1, 'ConfigJson': json.dumps({'address': SIDE})}, 't')
    signatures.save_mailbox(s, SIDE, 'Alex Doyle\nBoard of Northwind')
    assert json.loads(s.get_connector(b)['ConfigJson'])['signatures'] == {SIDE: 'Alex Doyle\nBoard of Northwind'}
    assert responder.signature_for(s, NW) == SIG
    assert responder.signature_for(s, SIDE) == 'Alex Doyle\nBoard of Northwind'
    view = signatures.overview(s)
    assert [m['address'] for m in view['mailboxes']] == [NW, SIDE] and view['on'] and view['default'] == SIG


def test_the_writer_never_signs_and_nothing_saved_signs_with_the_owners_name():
    s = MemoryStore()
    assert responder.signature_for(s) == ''
    s.set_setting('owner_name', 'Alex Doyle', 'owner')
    assert responder.signature_for(s) == 'Alex Doyle'


def test_settings_offers_the_signature_read_off_the_sent_mail_once():
    s = MemoryStore()
    assert signatures.overview(s)['offer']
    with mock.patch.object(responder, 'learn_signature', return_value=SIG) as learn:
        assert signatures.suggest(s, NW) == SIG
    assert learn.call_args.kwargs['mailbox'] == NW
    assert not signatures.overview(s)['offer'] and s.get_setting('email_signature') == ''    # offered, never saved behind their back


def test_learning_reads_only_the_named_mailboxes_sent_mail():
    mail = [{'mailbox': NW, 'body': {'content': f'Done.\n\n{SIG}'}}, {'mailbox': NW, 'body': {'content': f'Yes.\n\n{SIG}'}},
            {'mailbox': SIDE, 'body': {'content': 'Ok.\n\nAlex - the board'}}, {'mailbox': SIDE, 'body': {'content': 'Fine.\n\nAlex - the board'}}]
    with mock.patch('taskuary.histgen.sent_mail', return_value=(mail, [], 2, 'IMAP')):
        assert responder.learn_signature(MemoryStore(), mailbox=SIDE) == 'Alex - the board'
        assert responder.learn_signature(MemoryStore(), mailbox=NW) == SIG


def test_an_agents_email_goes_exactly_as_it_wrote_it_its_sign_off_and_all(s):
    """EMAIL SIGNS LIKE POSTS (the owner, 2026-12-11): the agent's sign-off was cut and the saved block put on, so a letter it ended "Best,\nAlex"
    as he asked left under his full block. What the agent proposes is the whole email; the card shows it, and his press sends it."""
    from taskuary import wrapup, slots
    tid, mid, _ = thread(s, draft='')
    mine = 'Hi Erin,\n\nThe export ran.\n\nBest,\nAlex'
    rid = wrapup.agent_reply(s, tid, mine, 'coding')['review_id']
    assert s.get_review(rid)['DraftText'] == mine and 'signature' not in s.get_review(rid)['Reason']
    assert send(s, rid)[1] == mine
    got = slots.draft(s, tid, 'Hi Ray,\n\nThe export ran.\n\nThanks,\nAlex', to='ray@northwind.example', subject='Export')
    assert s.get_review(got['review_id'])['DraftText'] == 'Hi Ray,\n\nThe export ran.\n\nThanks,\nAlex'


def test_an_agents_email_without_a_sign_off_goes_without(s):
    from taskuary import wrapup
    tid, mid, _ = thread(s, draft='')
    out = wrapup.agent_reply(s, tid, 'Hi Erin,\n\nThe export ran.', 'coding')
    assert s.get_review(out['review_id'])['DraftText'] == 'Hi Erin,\n\nThe export ran.' and 'ends_with' not in out
    assert send(s, out['review_id'])[1] == 'Hi Erin,\n\nThe export ran.'


def test_the_facts_the_agent_hears_name_his_saved_signature(s):
    from taskuary import memory
    said = signatures.told(s)
    assert f'his saved email signature: "{" / ".join(SIG.splitlines())}"' in said and 'in place of' not in said
    from taskuary import agenttools
    assert 'plain text' in agenttools.TOOLS['propose'][2]['properties']['text']['description'], 'the channel says what it is, on the tool'
    tid = Factory(s).task(title='Q3 plan', kind='general')
    assert 'his saved email signature' in memory.of_task(s, tid), 'on every road (the one block every road hands its agent)'
    s.set_setting('sign_replies', '0', 'owner')
    assert 'his saved email signature' not in signatures.told(s)


MD = 'Hi Erin,\n\n## Flights\n\n- **Tue 9:05** out, `NW 12`\n- see [the fares](https://fares.example/x)\n\n| Day | Fare |\n|---|---|\n| Tue | 210 |'
# ...a link keeps its address in the plain text (a walk, 2026-11-18: a reply's links went out as bare labels)
PLAIN = 'Hi Erin,\n\nFlights\n\n- Tue 9:05 out, NW 12\n- see the fares (https://fares.example/x)\n\nDay · Fare\nTue · 210'


def test_an_email_goes_as_its_card_shows_it_markdown_and_all(s):
    """plain_text rewrote the agent's words as they were filed and again as they left - the card showed one thing, another went. Now the card
    is what goes; that email is plain text is a fact the agent hears (told)."""
    from taskuary import wrapup
    tid, mid, _ = thread(s, draft='')
    out = wrapup.agent_reply(s, tid, MD, 'coding')
    assert s.get_review(out['review_id'])['DraftText'] == MD
    assert send(s, out['review_id'], f'**Hi** Erin,\n\n# Done\n\n{SIG}')[1] == f'**Hi** Erin,\n\n# Done\n\n{SIG}'


def test_a_chat_reply_keeps_its_text_as_typed(s):
    _, _, rid = thread(s, channel='teams', box='Erin Blake', draft='on it')
    _, body = send(s, rid, 'on it - **noon**')
    assert body == 'on it - **noon**'


def test_an_agents_chat_reply_is_filed_exactly_as_it_wrote_it(s):
    """Its name line was cut and its Markdown rewritten as it was filed (chat_said); the card is what goes now, as the agent wrote it."""
    from taskuary import wrapup
    s.set_setting('owner_name', 'Alex Doyle', 'owner')
    tid, mid, _ = thread(s, channel='teams', box='Paula Vance', draft='')
    md = 'on it - **noon**. [Calculator](https://print.example/calc)\nAlex'
    assert s.get_review(wrapup.agent_reply(s, tid, md, 'coding')['review_id'])['DraftText'] == md


def test_what_goes_is_exactly_the_box_his_own_sign_off_kept(s):
    """The box showed the draft with the block; he wrote his own "Thanks,\nAlex" in its place and pressed Send, and the send road
    signed it again: 'Alex Doyle' landed under his sign-off, a line the box never showed (2026-11-17). The block goes on once, when
    the draft is made; what he sends - typed, or saved first and sent from another surface - goes as he left it."""
    from taskuary import wrapup, server
    from fastapi.testclient import TestClient
    tid, mid, _ = thread(s, draft='')
    rid = wrapup.agent_reply(s, tid, 'Hi Erin,\n\nThe export ran.', 'coding')['review_id']
    assert s.get_review(rid)['DraftText'] == 'Hi Erin,\n\nThe export ran.'      # as the agent wrote it
    mine = 'Hi Erin,\n\nThe export ran.\n\nThanks,\nAlex'
    with mock.patch.object(server, 'store', s):
        assert TestClient(server.app).patch(f'/api/reviews/{rid}', json={'body': mine}).json()['draft'] == mine
    got, body = send(s, rid)
    assert got['ok'], got
    assert body == mine
    _, _, other = thread(s, draft=f'Hi Erin,\n\nYes.\n\n{SIG}')
    assert send(s, other, 'Hi Erin,\n\nYes.\n\nThanks,\nAlex')[1] == 'Hi Erin,\n\nYes.\n\nThanks,\nAlex'

FOOTER = 'Alex Doyle\nEngineer\nDrafted with Pip, my Taskuary AI assistant'
ART = dict(pet='pip', look='courier', tone='lagoon', footer=FOOTER)


def test_animated_signature_from_approval_to_graph(s):
    from taskuary import server
    f = Factory(s)
    env = dict(to=['alex@example.com'], channel='email', subject='Hi')
    rid = f.review(f.task(title='Greeting'), kind='slot', draft='Hi', Deliver=json.dumps(env))
    body = server.DecideBody(verb='approve', final_text='Hi\n\n' + FOOTER, signature_art=ART,
                             shown=dict(to=env['to'], cc=None, bcc=None, subject='Hi', mailbox=None, attachments=[]))
    with mock.patch.object(outbound, 'send_out', return_value={'channel': 'email', 'to': env['to']}) as out, \
         mock.patch.object(outbound, 'send_block', return_value=''), mock.patch.object(outbound, 'can_reply', return_value=True), \
         mock.patch('taskuary.learning.learn_from'):
        result = server.press_review(s, rid, body)
    assert result['ok'], result
    args, kwargs = out.call_args
    assert args[4] == body.final_text
    with mock.patch('requests.post', return_value=mock.Mock(status_code=202)) as post:
        outbound._graph_send({}, NW, env['to'], [], [], 'Hi', args[4], None, [], kwargs['html'], False)
    message = json.loads(post.call_args.kwargs['data'])['message']['body']
    assert message['contentType'] == 'HTML'
    html = message['content']
    assert html.count('Alex Doyle') == 1 and '>Hi<' in html
    assert html.count('https://taskuary.com/email/pip/courier-lagoon.gif') == 1
    assert 'Drafted with Pip, my <a href="https://taskuary.com"' in html
    assert '>Taskuary</a> AI assistant' in html
    assert 'border-left:2px solid #117577' in html


def test_signature_links_only_brand_in_leading_credit():
    footer = 'Prepared by Pip · Taskuary AI assistant\nTaskuary team'
    html = signatures.animated_email('Hi Taskuary\n\n' + footer, dict(ART, footer=footer))
    assert html.count('href="https://taskuary.com"') == 1
    assert '>Taskuary</a> AI assistant' in html
    assert 'Hi Taskuary' in html and 'Taskuary team' in html


def test_animated_reply_and_plain_fallback(s):
    _, _, rid = thread(s, draft='Hi')
    with mock.patch.object(outbound, 'reply_to_message', return_value={'channel': 'email', 'to': [NW]}) as reply, \
         mock.patch.object(outbound, 'send_block', return_value=''), mock.patch.object(outbound, 'can_reply', return_value=True), \
         mock.patch('taskuary.learning.learn_from'):
        result = verdicts.decide(s, s.get_review(rid), 'approve', '<Hi> & you\n\n' + FOOTER, signature_art=ART)
    assert result['ok'], result
    html = reply.call_args.kwargs['html']
    assert '&lt;Hi&gt; &amp; you' in html and '<Hi>' not in html
    assert signatures.animated_email('Hi', ART) is None
    assert signatures.animated_email('Hi\n\n' + FOOTER, dict(ART, pet='bad" src="url')) is None
    assert signatures.animated_email('Hi\n\n' + FOOTER, None) is None
