"""An answer with no words is never filled with the story of the task on the table (TQ-1251: asked to set up a mailbox, the chat
told the bank mail under it - "if it asks a different question don't respond about the task")."""
from contextlib import ExitStack
from unittest import mock
from taskuary import concierge, server
from tests import assistant_queries as aq


def ask(answer):
    s = aq._world()
    with ExitStack() as st:
        aq._guards(st, None, None); st.enter_context(mock.patch.object(server, 'store', s))
        item = concierge.funnel.item_for_key(s, aq.TABLES['todo'])
        return item, concierge.say(s, 'Help me set up Any mailbox (IMAP)', key=aq.TABLES['todo'], llm=lambda *a, **k: answer)


def test_no_words_back_says_so_and_never_tells_the_table():
    item, out = ask('')
    assert out['say'] == concierge.NO_ANSWER and item['title'] not in out['say']
    assert [c['ask'] for c in out['chips']] == ['Help me set up Any mailbox (IMAP)']
