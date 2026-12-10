"""THE AGENT'S NOTE TO HIM IS ONE FIELD, DRAWN ON ITS CARD, BORN WITH IT - LOCKED (the owner, 2026-12-06: "all flaws fix like this and then lock").

A card's note to him is `why`, the one field every card draws over its words. A saved session's `why_to` is read as that note, never kept
where no card draws it (the Claude walk, 2026-12-06: its answer to his question went in a reply's `why_to`, and he saw it only after his
press). And the note is written before the card is first put in his chat - never a line added to a card already drawn (the page walk, same
night: a card grew 246 -> 272 px as its note came a beat late). Real tools, no browser, no model. Invented people.

THIS FILE IS THE OWNER'S: no agent edits it, or tests/contract/LOCK, without his written OK (tests/test_contract_lock.py holds its hash).
A test here that fails is a broken product, never a test to adjust.
"""
from taskuary import agenttools, chatlog, wrapup
from taskuary.store import MemoryStore

NOTE = 'Friday because Thursday is out for her'


def _task():
    s = MemoryStore()
    tid = s.create_task({'Title': 'Menu tasting', 'Kind': 'general', 'Status': 'in_progress', 'OriginBase': 'owner'}, 't')
    s.add_message({'TaskId': tid, 'ExternalId': 'g-1', 'ConversationId': 'c-g', 'Channel': 'email', 'SourceName': 'alex@northwind.example', 'Subject': 'Menu tasting',
                   'FromName': 'Gail Moreno', 'FromEmail': 'gail@northwind.example', 'SentAt': '2026-12-06 09:00:00', 'BodyText': 'Friday at 10?', 'Status': 'routed'})
    doors = {'reply': lambda t, text, to='', files=(), **who: wrapup.agent_reply(s, t, text, files=files, to=to, **who)}
    return s, tid, doors


def test_the_note_is_the_one_field_every_card_draws():
    assert 'why_to' not in agenttools.TOOLS['propose'][2]['properties'] and 'why' in agenttools.TOOLS['propose'][2]['properties']
    s, tid, doors = _task()
    agenttools.call(s, tid, 'propose', {'kind': 'reply', 'text': 'Yes, Friday at 10 works.', 'why_to': NOTE}, doors)
    assert [r['DraftWhy'] for r in s._rows('SELECT DraftWhy FROM review WHERE TaskId=?', (tid,))] == [NOTE]


def test_the_card_is_first_put_with_its_note(monkeypatch):
    s, tid, doors = _task()
    seen, real = [], chatlog._advance
    def put(store, t):          # ...each time the task's cards are put in his chat: never while one call is still filing its card (chatlog.filing)
        if (id(store), int(t)) not in chatlog._FILING: seen.append([r['DraftWhy'] for r in s._rows('SELECT DraftWhy FROM review WHERE TaskId=?', (tid,))])
        return real(store, t)
    monkeypatch.setattr(chatlog, '_advance', put)
    agenttools.call(s, tid, 'propose', {'kind': 'reply', 'text': 'Yes, Friday at 10 works.', 'why': NOTE}, doors)
    chatlog.advance(s, tid)                  # ...and the first read of his chat after it: its answer recaps no screen, so nothing else put it there
    assert seen and all(x == [NOTE] for x in seen if x), seen
