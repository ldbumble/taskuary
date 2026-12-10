"""A REPLY TO A MAIL GOES ON THAT MAIL'S THREAD - LOCKED (the owner, 2026-12-06: "all flaws fix like this and then lock").

On his own ask ("tell Gail yes, Friday at 10"), the agent's reply naming Gail's mail by `answers` is that mail's reply: the mail joins his
task and the card answers it on its thread - never a fresh "Re:" email with no thread while her mail stands "to go" on the rail (the HIPAA
walk, 2026-12-06). Real tools, no browser, no model. The people are invented.

THIS FILE IS THE OWNER'S: no agent edits it, or tests/contract/LOCK, without his written OK (tests/test_contract_lock.py holds its hash).
A test here that fails is a broken product, never a test to adjust.
"""
import json

from taskuary import agenttools, wrapup
from taskuary.store import MemoryStore


def test_a_reply_naming_a_mail_on_his_own_ask_answers_it_on_its_thread():
    s = MemoryStore()
    own = s.create_task({'Title': 'Tell Gail yes', 'Kind': 'general', 'Status': 'in_progress', 'OriginBase': 'owner'}, 'owner')
    mid = s.add_message({'ExternalId': 'g-1', 'ConversationId': 'c-g', 'Channel': 'email', 'SourceName': 'alex@northwind.example', 'Subject': 'Menu tasting next week',
                         'FromName': 'Gail Moreno', 'FromEmail': 'gail@northwind.example', 'SentAt': '2026-12-05 09:00:00',
                         'BodyText': 'Could we hold the tasting on Friday at 10?', 'Status': 'routed'})
    doors = {'reply': lambda t, text, to='', files=(), **who: wrapup.agent_reply(s, t, text, files=files, to=to, **who)}
    out = json.loads(agenttools.call(s, own, 'propose', {'kind': 'reply', 'answers': mid, 'text': 'Hi Gail, yes - Friday at 10 works.'}, doors))
    assert out.get('review') and not out.get('done'), out
    rv = s.get_review(out['review'])
    assert (rv['TaskId'], rv['Kind'], rv['MessageId']) == (own, 'draft_reply', mid), 'the reply to her mail, never a new email'
    assert s.get_message(mid)['TaskId'] == own, 'her mail is on his task, no longer on the rail'
    assert 'gail@northwind.example' in json.dumps(s.review_envelope(rv['ReviewId']))
