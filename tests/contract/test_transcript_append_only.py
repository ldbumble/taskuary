"""ONE TRANSCRIPT, APPEND ONLY, NEVER GOING BACKWARDS (the owner, 2026-12-06: "it should be just one transcript, append only and never going
backwards"; his written OK to lock it the same day: "yes lock it").

A whole task's timeline through the real routes - his line, the agent's turn with its words, its steps and a card, a poll while it works, his
press, a second press, the sender writing again, a restart, a reload - and after every step the task's chat is read as the page reads it
(/api/tasks/<id>/conversation). Each read begins with exactly the read before it: the same things, in the same order, with the same content.
What is new comes only at its foot. The one change allowed to a thing already drawn is the state of a card, where it stands (waiting, then
pressed, dismissed, set aside or what came of it). Nothing is removed, reordered, merged or written again, and while a card waits nothing is written at all. No browser, no model; invented
people (Alex Doyle, Erin Blake, northwind.example)."""
import json, threading, time
from unittest import mock

import pytest

from taskuary import cardqueue, chatlog, conversation, general, store as store_mod, workerstate as ws
from taskuary import guard
from tests.contract.test_cards_stay_contract import OWNER, SRV, World, c

STEP = ('k', 'text', 'name', 'what')
ITEM = ('kind', 'words', 'text', 'who', 'subject')


def transcript(w, working=False) -> list:
    """The chat top to bottom as the page draws it, one entry a thing drawn: (what, its id, its content). A turn's things in its own order:
    each step, each card after the step it came after, its answer. A card is ('card', review, its content, its state), and its content is what
    draws it: the review it carries in its own row (`row`) - the page draws a card from its row in the transcript, never from a second read."""
    with mock.patch.object(general, 'working', return_value=working):
        got = c.get(f'/api/tasks/{w.tid}/conversation', headers=OWNER).json()
    card = lambda k: ('card', k['review'], json.dumps([k.get('what'), (k.get('row') or {}).get('ReviewId')]), k['status'])
    out = []
    for x in got['items']:
        if x['kind'] == 'card': out.append(card(x)); continue
        if x['kind'] != 'turn':
            out.append((x['kind'], x['id'], json.dumps({k: x.get(k) for k in ITEM}, sort_keys=True))); continue
        out.append(('turn', x['id'], ''))
        cards = x.get('cards') or []
        out += [card(k) for k in cards if k.get('after') is None]
        for s in x.get('steps') or []:
            out.append(('step', s['id'], json.dumps({k: s.get(k) for k in STEP}, sort_keys=True)))
            out += [card(k) for k in cards if k.get('after') == s['id']]
        if x.get('tail') or x.get('text') and not x.get('steps'): out.append(('answer', x['id'], x.get('tail') or x.get('text')))
    return out


def said_to(w, name, **args) -> str:
    "What one tool call of the task's agent was answered, as its CLI reads it."
    hdr = {'X-Taskuary-Token': SRV['agent_token'], guard.TASK_HDR: guard.task_proof(SRV, w.tid)}
    r = c.post(f'/api/mcp?task={w.tid}', headers=hdr, json={'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call', 'params': {'name': name, 'arguments': args}})
    return r.json()['result']['content'][0]['text']


def grows_at_its_foot(was: list, now: list, when: str) -> None:
    "`now` begins with `was`: the same things, order and content - only a card's state may move on, from waiting."
    assert len(now) >= len(was), f'{when}: the chat lost things - was {was}, now {now}'
    for a, b in zip(was, now):
        if a[0] == b[0] == 'card' and a[:3] == b[:3]:
            assert a[3] == b[3] or a[3] == 'pending', f'{when}: a card settled went back or changed again - {a} -> {b}'
            continue
        assert a == b, f'{when}: a thing already drawn was moved, removed or written again - {a} -> {b}\nwas {was}\nnow {now}'


@pytest.fixture
def w(tmp_path):
    from taskuary import terminal as term
    world = World(tmp_path / 'taskuary.db'); world.path = tmp_path / 'taskuary.db'
    with mock.patch.dict(term.SESSIONS, {}, clear=True): yield world
    world.close()


def test_the_chat_is_one_transcript_that_only_grows_at_its_foot_through_a_whole_task(w):
    reads = []
    def look(when, working=False):
        cardqueue._SEEN.clear()
        now = transcript(w, working)
        assert all(json.loads(r[2])[1] == r[1] for r in now if r[0] == 'card'), f'{when}: a card drawn without its own row - {now}'
        if reads: grows_at_its_foot(reads[-1], now, when)
        reads.append(now)
        return now

    look('the task opened')
    w.types('Post that the ledger portal is live, then tell Erin.', 'l-1')
    look('his line', working=True)
    t = chatlog.open_turn(w.s, w.tid)
    assert t, 'his line began a turn'
    chatlog.step(w.s, w.tid, 'run1', 'm-1', {'k': 'said', 'text': 'Setting the post up.'})
    chatlog.step(w.s, w.tid, 'run1', 'c-1', {'k': 'tool', 'name': 'shell', 'what': 'Read the portal notes'}, state='completed')
    look('a poll while the turn works', working=True)
    rid = w.post()
    first = look('the card raised in the turn', working=True)
    assert ('card', rid) in [r[:2] for r in first], 'the card is drawn'
    look('a poll while the card waits', working=True)
    # ...WHILE THE CARD WAITS THE AGENT WAITS AND NOTHING HAPPENS (the owner, 2026-12-06: "WHILE CARD AWAITS APPROVAL THE AGENT SHOULD WAIT AND
    # NOTHING SHOULD HAPPEN. NOTHING SHOULD BE WRITTEN ABOVE OR BELOW.. EVER EVER EVER."): its calls wait at the call (the owner, 2026-12-09) and
    # do nothing until he settles it - a read, a file shown, a note kept - and what its road reports of its own command is written nowhere
    before = transcript(w, True)
    said = {}
    calls = [threading.Thread(target=lambda n=name, a=args: said.update({n: said_to(w, n, **a)}), daemon=True)
             for name, args in (('my_task', {}), ('show', {'text': 'The preview.'}), ('remember', {'fact': 'Alex posts on LinkedIn.'}))]
    for th in calls: th.start()
    time.sleep(1.0)
    assert all(th.is_alive() for th in calls) and not said, f'a call made while the card waits was answered: {said}'
    chatlog.step(w.s, w.tid, 'run1', 'c-2', {'k': 'tool', 'name': 'shell', 'what': 'Checked the post preview'}, state='completed')
    assert look('the agent tried work while the card waits', working=True) == before, 'nothing was written above or below the waiting card'

    assert w.press(rid).get('ok') is not False
    for th in calls: th.join(10)
    assert len(said) == 3 and not [n for n, x in said.items() if 'not run' in x], f'each waited at its call, then was decided on its own: {said}'
    look('his press', working=True)
    chatlog.step(w.s, w.tid, 'run1', 'm-2', {'k': 'said', 'text': 'It is posted.'})
    look('the turn goes on under the pressed card', working=True)
    w.press(rid)
    look('a second press of the same card', working=True)
    w.says('Posted, and Erin is next.')
    look('the turn ends')

    mid = w.s.add_message({'TaskId': w.tid, 'ExternalId': 'eb-2', 'Channel': 'email', 'FromName': 'Erin Blake', 'FromEmail': 'erin@northwind.example',
                           'ToEmail': 'alex@northwind.example', 'Subject': 'Portal', 'BodyText': 'Is the portal live yet? Erin', 'Status': 'routed'})
    chatlog.came_in(w.s, w.tid)
    now = look('the sender wrote again')
    assert ('arrival', f'm:{mid}') in [r[:2] for r in now], 'her mail is drawn, at the foot'

    # ...a restart: the same database opened again by a new process - nothing kept in memory survives
    w._on.stop(); w.s.close()
    chatlog._BUILT.clear(); cardqueue._SEEN.clear()
    w.s = store_mod.SQLiteStore(str(w.path)); w._on = mock.patch.object(__import__('taskuary.server', fromlist=['store']), 'store', w.s); w._on.start()
    look('a restart')
    look('a reload of the page')

    w.types('Tell Erin it is live.', 'l-2')
    look('his next line', working=True)
    ws.record(w.s, w.tid, 'run2', 'turn_end', text='Told Erin.', source='api'); w.s.add_comment(w.tid, 'assistant', general.ASSISTANT_TYPE, 'Told Erin.')
    conversation.hear(w.s, w.tid)
    look('the second turn ends')
    look('a reload once it is all over')
