"""HIS TYPED ANSWER REACHES THE AGENT WHOLE - LOCKED (the owner, 2026-12-06: "all flaws fix like this and then lock"; locked rules 4 and 11).

His line typed under a questions card that a call waits on is that call's answer: the agent is told his line as he wrote it, never cut at a
comma by the split that marks each question's row on the card. The HIPAA walk, 2026-12-06: "1. No need to post it - just write it here, I
will put it up myself" reached the agent as "No need to post it - just write it here". Real tools, no browser, no model. Invented people.

THIS FILE IS THE OWNER'S: no agent edits it, or tests/contract/LOCK, without his written OK (tests/test_contract_lock.py holds its hash).
A test here that fails is a broken product, never a test to adjust.
"""
import threading, time

from taskuary import agenttools, events, presswait, proposals
from taskuary.store import MemoryStore

LINE = '1. No need to post it - just write it here, I will put it up myself 2. Plain, no emoji'


def test_his_line_under_a_card_a_call_waits_on_reaches_the_agent_whole():
    s = MemoryStore()
    tid = s.create_task({'Title': "Today's post for the bakery", 'Kind': 'general', 'Status': 'in_progress', 'OriginBase': 'owner'}, 't')
    agenttools.call(s, tid, 'ask_owner', {'questions': [{'question': 'Post it to the page, or write it here?', 'choices': ['Post it', 'Write it here']},
                                                        {'question': 'Which tone?', 'choices': ['Plain', 'Playful']}]}, {})
    [r] = proposals.asks_waiting(s, tid)
    rid = r['ReviewId']
    th = threading.Thread(target=presswait.hold, args=([rid], lambda: (s.get_review(rid) or {}).get('Status') != 'pending'), kwargs={'timeout': 10, 'at': (s, tid)})
    th.start()
    for _ in range(100):
        if presswait.holding(rid): break
        time.sleep(0.05)
    assert presswait.holding(rid), 'a call waits on the card'
    assert proposals.by_line(s, tid, LINE) == [rid]
    th.join(10)
    told = events.render(events.pending(s, tid), fresh=True)            # ...what the call that waited is answered with (agenttools._came_of)
    assert LINE in told, told
