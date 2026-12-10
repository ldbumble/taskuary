"""HOW THE OWNER WRITES TO EACH PERSON (phase C, 2026-10-23): STYLE.md's "By recipient" is the drafter's memory. A voice lesson was
learned into LEARNED.md, which no drafter reads."""
from taskuary import byrecipient, responder
from taskuary.store import MemoryStore


def test_the_drafter_reads_the_voice_lessons_for_whom_it_writes_to():
    s = MemoryStore()
    byrecipient.add(s, 'erin@northwind.example', 'No greeting line; answer first.')
    byrecipient.add(s, 'vendor.example', 'Formal, with the invoice number in the first line.')
    byrecipient.add(s, 'everyone', 'Never more than five sentences.')
    tid = s.create_task({'Title': 'Totals', 'Kind': 'reply', 'Source': 'email'}, 'test')
    s.add_message({'TaskId': tid, 'ExternalId': 'v1', 'Channel': 'email', 'Subject': 'Q3 totals', 'FromEmail': 'erin@northwind.example',
                   'BodyText': 'Can you send the Q3 totals?', 'Status': 'routed'})
    seen = {}
    responder.draft_reply(s, tid, llm=lambda sys_, usr, **k: (seen.update(p=sys_), 'ok')[1])
    p = seen['p']
    assert 'No greeting line' in p and 'Never more than five sentences' in p and 'invoice number' not in p
    assert p.index('No greeting line') < p.index('Never more than five sentences'), 'this person first, then everyone'
    assert 'No greeting line' not in responder.style_doc(s), "one person's line never rides the whole document into every reply"


