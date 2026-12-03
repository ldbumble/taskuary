"""EVERY KIND OF CARD, ONE LIFECYCLE (the owner, 2026-11-25: "are you only testing posting and PRs? what about other action cards? ... future ones
should work as well, so think for all types of action cards. Make these design fixes so we don't have these issues in general").

Whatever a card carries - an act Taskuary knows (every proposals.ACTIONS entry), a write on a connector (every executor in reports.REGISTRY
that scopes.ACTIONS does not call a read), a letter, a bulk card, the landing question, a post put up through the browser, a step handed to
him on a page - it goes the same way:

    raised -> drawn as ONE card with its press -> his press executes it once -> its outcome stands on the card -> the agent is woken only
    where the card carries its own next step (`then`); a press whose execution FAILS stays on its card with why, and wakes its agent once.

THE KINDS ARE READ OFF THE CODE, NEVER LISTED: a new action or executor added later is a new case here by itself. Each kind's far side is
stood in at the one seam its press runs through (proposals._run for an act, reports.REGISTRY for an executor, outbound.send_out for a
letter), so nothing leaves the machine; the raise, the line, the chat's list, the press route and the wake are the real code. Invented people."""
import json, time
from unittest import mock

import pytest
from fastapi.testclient import TestClient

from taskuary import (bulkcard, card, cardqueue, chatlog, conversation, general, handsign, landing, outbound, pagestep, proposals, reports, scopes, server,
                      signin, workerstate as ws)
from taskuary.store import MemoryStore

c = TestClient(server.app)
OWNER = {'X-Taskuary-Token': 'pytest-owner-token'}
ACTS = sorted(proposals.ACTIONS)                                        # every act a card can carry
WRITES = sorted(t for t in reports.REGISTRY if scopes.needs(t) != 'read' and t not in reports.PLANNED and t not in scopes.NEVER_AGENT)
REFUSED = 'the far side refused it: the account is closed'


class World:
    "One owner's Taskuary in memory: one task its agent works, every wake of that agent kept."
    def __init__(self):
        self.s = MemoryStore(); self.woken = []
        self.tid = self.s.create_task({'Title': 'Close the month', 'Kind': 'general', 'Status': 'open', 'OriginBase': 'owner'}, 'owner')
        conversation.hear(self.s, self.tid, turn=True)
        self.s.add_comment(self.tid, 'assistant', general.ASSISTANT_TYPE, 'It is set up for your press.')
        self._on = [mock.patch.object(server, 'store', self.s),
                    mock.patch.object(general, 'to_agent', lambda st, t, said='', actor='owner', heard=None, **k: self.woken.append(said) or (heard and heard('woke')) or 'woke'),
                    # ...his signature saved: a card that asked for one (handsign.asked) is pressed like any other once it is
                    mock.patch.object(handsign, 'stored', return_value='hand.png')]
        for m in self._on: m.start()
        general._WOKEN.clear()

    def close(self):
        for m in self._on: m.stop()

    def act(self, p: dict, then: str = '') -> int:
        "An act's card as the store keeps it (proposals.queue's own row)."
        return self.s.add_review({'TaskId': self.tid, 'Kind': 'action', 'Status': 'pending', 'Origin': 'agent', 'DraftText': json.dumps(p),
                                  'Reason': f"the agent proposes to {proposals.ACTIONS[p['action']][0]}", 'NextStep': then or None})

    def cards(self) -> dict:
        cardqueue._SEEN.clear()
        return {k['review']: k for x in chatlog.read(self.s, self.tid)['items'] for k in ([x] if x['kind'] == 'card' else x.get('cards') or [])}

    def press(self, rid: int, verb='approve', text=None) -> dict:
        out = c.post(f'/api/reviews/{rid}/decide', headers=OWNER, json={'verb': verb, **({'final_text': text} if text is not None else {})})
        end = time.time() + .4
        while time.time() < end and not self.woken: time.sleep(.02)
        return out.json()

    def lifecycle(self, rid: int, ran: list, wakes: int):
        "Drawn with its press -> pressed once -> its outcome on the card -> `wakes` wakes; a second press runs nothing."
        drawn = self.cards().get(rid)
        assert drawn and drawn['status'] == 'pending', f'not drawn as a card to press: {drawn}'
        mine = next(k for k in card.waiting(self.s, self.tid) if rid in k['rids'])
        assert mine['state'] == 'pending' and 'approve' in mine['presses'], mine
        out = self.press(rid)
        assert out.get('ok'), out
        assert len(ran) == 1, f'executed {len(ran)} times'
        after = self.cards().get(rid)
        assert after and after['status'] in ('approved', 'edited', 'sent'), f'its outcome is not on its card: {after}'
        assert card.did(self.s, card.of_review(self.s, self.s.get_review(rid))), 'the press says nothing of what it did'
        self.press(rid)
        assert len(ran) == 1, 'a second press ran it again'
        assert len(self.woken) == wakes, f'woke its agent {len(self.woken)} times, not {wakes}: {self.woken}'

    def failure(self, rid: int):
        "A press whose execution fails: kept on its card with why, its agent woken once."
        out = self.press(rid)
        assert not out.get('ok') and REFUSED[:24] in str(out.get('send_error')), out
        rv = self.s.get_review(rid)
        assert REFUSED[:24] in str(rv.get('ActError') or rv.get('Reason') or ''), f'the failure is not kept on its card: {rv}'
        assert self.cards().get(rid), 'the failed card is gone from the chat'
        assert len(self.woken) == 1, f'a failed press woke its agent {len(self.woken)} times'


@pytest.fixture
def w():
    world = World()
    yield world
    world.close()


def _filled(a: str) -> dict:
    "A proposal of act `a` with every field its declaration requires."
    return {'action': a, **{k: 'x' for k in proposals.ACTIONS[a][1]}, **({'sid': 'run1', 'request': 'yourturn:x'} if a in proposals.HELD_ACTS else {})}


@pytest.mark.parametrize('a', ACTS)
@pytest.mark.parametrize('then', ['', 'tell Erin it is done'])
def test_every_act_is_drawn_pressed_once_says_what_it_did_and_wakes_only_for_its_then(w, a, then):
    ran = []
    with mock.patch.object(proposals, 'validate', return_value=(True, '')), mock.patch.object(pagestep, 'sync'), \
         mock.patch.object(proposals, '_run', side_effect=lambda *x, **k: ran.append(1) or {'done': True}):
        rid = w.act(_filled(a), then)
        # ...a held step's own gate tells its agent what it ran (perform), so its press goes through no wake of its own here
        # ...and his answers to its questions are always its agent's to go on with (card.carries_on)
        w.lifecycle(rid, ran, wakes=1 if (then or a == proposals.ASKS) and a not in proposals.HELD_ACTS else 0)


@pytest.mark.parametrize('a', ACTS)
def test_every_act_that_fails_at_its_press_keeps_the_failure_on_its_card_and_wakes_its_agent_once(w, a):
    def fails(*x, **k): raise RuntimeError(REFUSED)
    with mock.patch.object(proposals, 'validate', return_value=(True, '')), mock.patch.object(pagestep, 'sync'), \
         mock.patch.object(proposals, '_run', side_effect=fails):
        w.failure(w.act(_filled(a)))


def _connected(w, t: str) -> int:
    "The connection executor `t` runs on, switched on as an agent tool."
    kind = reports.card_of(t)
    conn = w.s.get_connector_by_type(kind) or {'ConnectorId': w.s.save_connector({'Type': kind, 'Name': kind, 'Active': 1}, 'owner')}
    w.s.save_connector({'ConnectorId': conn['ConnectorId'], 'Active': 1, 'Roles': 'tool', 'Scope': 'admin', 'Secret': 'stand-in'}, 'owner')
    return conn['ConnectorId']


def _write(w, t: str) -> dict:
    """A write of type `t` as its own declaration shapes it: the fields its card draws where the catalogue declares one (connectorcatalog),
    the item a tracker's act is on, an MCP call's tool - else its words."""
    from taskuary import connectorcatalog as cat, trackers
    p = {'action': 'run_tool', 'type': t, 'connector_id': _connected(w, t)}
    if (act := cat.action_for(t)):
        fill = {'choice': lambda f: f['choices'][0]['value'], 'image': lambda f: None}
        named = {'repo': 'northwind/ledger', 'number': '12', 'subreddit': 'accounting'}
        p.update({f['key']: v for f in act['fields'] if (v := named.get(f['key']) or fill.get(f['type'], lambda f: 'Posted from the month-end close.')(f)) is not None})
    else: p['text'] = 'Posted from the month-end close.'
    if t in trackers.TYPES:                                       # ...the item it is on, and what its verb needs (trackers.NEED)
        tracker, verb = trackers.TYPES[t][:2]
        p.update({'item': '1234567' if tracker == 'monday' else 'NW-12', **({need: 'Done'} if (need := trackers.NEED.get(verb)) else {})})
    if t == 'mcp': p['tool'] = 'add_note'
    return p


@pytest.mark.parametrize('t', WRITES)
def test_every_write_on_a_connector_waits_as_one_card_and_its_press_runs_it_once(w, t):
    ran = []
    with mock.patch.dict(reports.REGISTRY, {t: lambda cfg: ran.append(cfg) or ('done', 'it went')}), \
         mock.patch.object(reports, 'resolve_cfg', side_effect=lambda store, cfg: dict(cfg)), mock.patch.object(reports, 'checked', side_effect=lambda store, p: p):
        rid = w.act(_write(w, t))
        assert not ran, 'it ran before his press'
        w.lifecycle(rid, ran, wakes=0)


@pytest.mark.parametrize('t', WRITES)
def test_every_write_that_its_system_refuses_stays_on_its_card_and_wakes_its_agent_once(w, t):
    def fails(cfg): raise RuntimeError(REFUSED)
    with mock.patch.dict(reports.REGISTRY, {t: fails}), mock.patch.object(reports, 'resolve_cfg', side_effect=lambda store, cfg: dict(cfg)):
        w.failure(w.act(_write(w, t)))


# ── the kinds that are no act of a catalogue: a letter, many of one, the work's own question, the browser's road, his step on a page ──────
def _letter(w, to='erin@northwind.example', then='') -> int:
    return w.s.add_review({'TaskId': w.tid, 'Kind': 'slot', 'Status': 'pending', 'DraftText': 'Hi Erin - the October close is done. Alex', 'NextStep': then or None,
                           'Reason': 'assistant wrote this email', 'Deliver': json.dumps({'channel': 'email', 'to': [to], 'subject': 'October close'})})


@pytest.mark.parametrize('then', ['', 'file her answer'])
def test_a_letter_is_drawn_sent_once_and_wakes_only_for_its_then(w, then):
    sent = []
    with mock.patch.object(outbound, 'send_out', lambda *a, **k: sent.append(k.get('to')) or {'channel': 'email', 'to': k.get('to') or []}), \
         mock.patch.object(outbound, 'send_block', lambda *a, **k: ''):
        rid = _letter(w, then=then)
        drawn = w.cards().get(rid)
        assert drawn and drawn['status'] == 'pending', drawn
        out = w.press(rid, text='Hi Erin - the October close is done. Alex')
        assert out.get('ok') and len(sent) == 1, out
        assert w.cards()[rid]['status'] in ('approved', 'edited', 'sent')
        w.press(rid, text='Hi Erin - the October close is done. Alex')
        assert len(sent) == 1 and len(w.woken) == (1 if then else 0), w.woken


def test_a_letter_that_does_not_go_stays_on_its_card_and_wakes_its_agent_once(w):
    def fails(*a, **k): raise RuntimeError(REFUSED)
    with mock.patch.object(outbound, 'send_out', fails), mock.patch.object(outbound, 'send_block', lambda *a, **k: ''):
        rid = _letter(w)
        out = w.press(rid, text='Hi Erin - the October close is done. Alex')
        assert not out.get('ok') or out.get('send_error'), out
        assert w.s.get_review(rid)['Status'] == 'pending' and w.cards().get(rid), 'the letter that did not go still stands for his Send'
        assert len(w.woken) == 1, w.woken


def test_a_bulk_card_is_one_card_whose_one_press_does_every_row_once(w):
    sent = []
    rids = [_letter(w, to=f'owner{i}@cedar.example') for i in range(3)]
    key = bulkcard.new_key()
    w.s._exec(f"UPDATE review SET Batch=? WHERE ReviewId IN ({','.join('?' * len(rids))})", (key, *rids))
    with mock.patch.object(outbound, 'send_out', lambda *a, **k: sent.append(k.get('to')) or {'channel': 'email', 'to': k.get('to') or []}), \
         mock.patch.object(outbound, 'send_block', lambda *a, **k: ''):
        assert len(cardqueue.state(w.s, w.tid)['units']) == 1, 'many of one act are one card'
        st = bulkcard.run(w.s, key, wait=True)
        assert (st['done'], st['failed']) == (3, 0) and len(sent) == 3, st
        try: bulkcard.run(w.s, key, wait=True)
        except ValueError: pass
        assert len(sent) == 3 and not w.woken, 'pressed again, nothing more went; all went, nobody woken'


@pytest.mark.no_send  # pins the hand-off road: a composer with no send
def test_a_post_put_up_through_the_browser_keeps_every_further_press_on_its_one_card(w):
    """Not connected: his press hands the post to the agent's browser; the sign-in it needs and the site's final Post are HIS, each drawn on
    that same card as its next press - never a second card, never nothing to press."""
    x = w.act({'action': 'run_tool', 'type': 'x_post', 'text': 'We close the month in four days.'})
    assert w.cards()[x]['status'] == 'pending'
    assert proposals.via_browser(w.s, x, '')['ok'] and len(w.woken) == 1, 'his press hands it to its agent, once'
    assert not w.cards()[x].get('step'), 'handed: nothing of his to press yet'
    ws.record(w.s, w.tid, 'run1', 'input_needed', request_id='yourturn:signin-x', text='Your turn in the browser on x.example: sign in to X', source='api')
    got = w.cards()
    signin = pagestep.card_of(w.s, w.tid, 'yourturn:signin-x')
    assert got[x]['status'] == 'pending' and got[x]['step'] == {'review': signin['ReviewId'], 'what': 'sign in to X', 'card': x, 'press': 'done'}, got[x]
    assert signin['ReviewId'] not in got, 'his sign-in is on the post\'s card, never a card beside it'
    ws.record(w.s, w.tid, 'run1', 'answered', request_id='yourturn:signin-x', text="I'm done", source='owner')
    assert not w.cards()[x].get('step') and w.s.get_review(signin['ReviewId'])['Status'] == 'approved'
    # ...and a shell step held on the way (the re-walk, 2026-11-25: the picture's upload, held, stood as a third tab behind LinkedIn)
    li = w.act({'action': 'run_tool', 'type': 'linkedin_post', 'text': 'We close the month in four days.'}); w.cards()          # ...LinkedIn on his screen: X is the agent's to put up
    up = proposals.queue(w.s, w.tid, {'action': 'shell_act', 'sid': 'run1', 'turn': 0, 'command': 'agent-browser upload @e10 close.png', 'what': 'attach the picture'})['reviewId']
    got = w.cards()
    # ...one thing asked at a time (locked 5; the owner, 2026-12-02: "never 2 cards waiting"): LinkedIn waits on his screen, the upload kept
    # behind it as the X card's next press - never a card of its own
    assert not got[x].get('step') and up not in got and got[li]['status'] == 'pending' and up in cardqueue.queued(w.s, w.tid), got
    w.s.decide_review(li, 'rejected', None, 'owner')
    assert w.cards()[x]['step']['review'] == up and up not in w.cards(), 'LinkedIn settled: the held upload is the X card\'s next press'
    with mock.patch.object(proposals, '_run', return_value={'performed': 'attach the picture'}): assert w.press(up).get('ok')
    held = proposals.queue(w.s, w.tid, {'action': 'browser_act', 'sid': 'run1', 'args': ['click', '@e20'], 'what': 'Publish your post on X'})['reviewId']
    got = w.cards()
    assert got[x]['step']['review'] == held and held not in got
    with mock.patch.object(proposals, '_run', side_effect=lambda *a, **k: cardqueue.done(w.s, w.tid, 'Posted on x.example') and {'performed': 'Publish'}):
        assert w.press(held).get('ok')
    got = w.cards()
    assert got[x]['status'] == 'approved' and not got[x].get('step') and held not in got and not cardqueue.state(w.s, w.tid)['units']


def test_a_step_he_dismisses_stays_one_card(w):
    """Walk 25, 2026-11-26: he pressed Dismiss on a sign-in the agent handed him. His no wakes nobody (locked 3), and a read between the
    card's settling and the step's own close raised a SECOND card for the same step, drawn greyed under the one he had dismissed."""
    ws.record(w.s, w.tid, 'run1', 'input_needed', request_id='yourturn:signin-li', text='Your turn in the browser on linkedin.example: sign in', source='api')
    got = w.cards(); step = pagestep.card_of(w.s, w.tid, 'yourturn:signin-li')['ReviewId']
    assert got[step]['status'] == 'pending'
    steps = lambda: [r['ReviewId'] for r in w.s._rows("SELECT * FROM review WHERE TaskId=? AND Kind='action'", (w.tid,)) if proposals._action(r) == pagestep.ACT]
    w.s.decide_review(step, 'rejected', None, 'owner')         # ...his Dismiss, as its press settles the card first (verdicts.decide)
    w.cards()                                                  # ...and the page reads before the step itself is closed
    assert steps() == [step], 'one step, one card'
    proposals.settle(w.s, w.s.get_review(step), 'reject')
    got = w.cards()
    assert steps() == [step] and got[step]['status'] == 'rejected' and not w.woken, 'his no: on its card, and nobody woken'


def test_his_no_to_a_step_of_a_card_he_handed_over_ends_that_card_as_dismissed(w):
    """Walk 26, 2026-11-27, all three roads: Post via the browser on a Reddit card, the agent handed him the sign-in, he pressed Dismiss. The
    card went on reading "Handed to the agent - it puts this up on Reddit in the browser, and its Post waits for you": nobody was putting
    it up, the task read done, and the card behind it (LinkedIn) waited for good. His no to the step is his no to that card's road: it
    reads dismissed where it stands, its agent is told so as his own, nobody is woken. One thing is asked at a time (locked 5; the owner,
    2026-12-02: "never 2 cards waiting"): the sign-in is kept behind LinkedIn till that one is settled."""
    rd = w.act({'action': 'run_tool', 'type': 'reddit_post', 'text': 'We close the month in four days. Ask me anything.'})
    li = w.act({'action': 'run_tool', 'type': 'linkedin_post', 'text': 'We close the month in four days.'})
    assert proposals.via_browser(w.s, rd, '')['ok']; w.woken.clear(); w.cards()          # ...LinkedIn comes up on his screen
    ws.record(w.s, w.tid, 'run1', 'input_needed', request_id='signin:reddit.example', text='Sign in to Reddit so the post can be put up', source='api')
    got = w.cards(); step = pagestep.card_of(w.s, w.tid, 'signin:reddit.example')['ReviewId']
    assert not got[rd].get('step') and got[li]['status'] == 'pending' and step in cardqueue.queued(w.s, w.tid), 'kept behind LinkedIn'
    w.s.decide_review(li, 'approved', None, 'owner')
    got = w.cards()
    assert got[rd]['step']['review'] == step and cardqueue.handed(w.s.get_review(rd)), 'LinkedIn settled: the sign-in is the Reddit card\'s next press'
    w.s.decide_review(step, 'rejected', None, 'owner'); proposals.settle(w.s, w.s.get_review(step), 'reject')
    got = w.cards()
    assert not cardqueue.handed(w.s.get_review(rd)) and got[rd]['status'] == 'rejected' and not got[rd].get('step'), got[rd]
    said = cardqueue.screen(w.s, w.tid)
    assert card.view(w.s, w.s.get_review(rd))['words'] in said and 'Handed to you by his press' not in said and not w.woken, said


@pytest.mark.no_send  # pins the hand-off road: a composer with no send
def test_a_sign_in_is_one_card_that_carries_its_way_to_the_fill_page(w):
    """The card gallery, 2026-11-25: a sign-in step said its words twice - a chat line with "fill it in securely" over its card. One step, one
    card: the card says it and carries the fill page's way (`fill`), on its own or as the next press of the post it is on; a code the site asks
    is typed on the page, so its card carries none."""
    ws.record(w.s, w.tid, 'run1', 'input_needed', request_id='signin:x.example', text='Sign in to X to continue', source='api')
    got = w.cards(); c = pagestep.card_of(w.s, w.tid, 'signin:x.example')
    assert json.loads(c['DraftText'])['fill'] is True and got[c['ReviewId']]['status'] == 'pending'
    ws.record(w.s, w.tid, 'run1', 'answered', request_id='signin:x.example', text='Signed in', source='owner'); w.cards()
    x = w.act({'action': 'run_tool', 'type': 'x_post', 'text': 'We close the month in four days.'})
    assert proposals.via_browser(w.s, x, '')['ok']
    ws.record(w.s, w.tid, 'run1', 'input_needed', request_id='signin:x.example~2', text='Sign in to X to continue', source='api')
    assert w.cards()[x]['step']['fill'] is True, 'on the post it is the next press of: the same way there'
    ws.record(w.s, w.tid, 'run1', 'answered', request_id='signin:x.example~2', text='Signed in', source='owner'); w.cards()
    ws.record(w.s, w.tid, 'run1', 'input_needed', request_id='signin:x.example~3', text='x.example took the saved sign-in and asks for a code - type it on the page to continue', source='api')
    assert 'fill' not in w.cards()[x]['step'], 'a code is typed on the page'


def test_a_step_handed_to_him_on_a_page_is_a_card_drawn_where_it_was_handed_and_his_done_settles_it(w):
    """The owner's live task, 2026-11-25: the agent wrote "I also opened a sign-in card for whois.com", the pane read "opening browser", and no
    card stood. The step is a card like any other, with its I'm done, which closes it and tells its agent once - and one thing is asked at a
    time (locked 5; the owner, 2026-12-02: "never 2 cards waiting"): handed while a letter waits, it is kept behind it and drawn at the foot
    once the letter is settled."""
    from taskuary import browsergate
    letter = _letter(w)
    ws.record(w.s, w.tid, 'run1', 'input_needed', request_id='yourturn:whois', text='Your turn in the browser on whois.example: sign in to see your domain', source='api')
    got = w.cards(); step = pagestep.card_of(w.s, w.tid, 'yourturn:whois')
    assert step and step['ReviewId'] not in got and got[letter]['status'] == 'pending', 'the letter waits on his screen, the step kept behind it'
    w.s.decide_review(letter, 'rejected', None, 'owner')
    got = w.cards()
    assert got[step['ReviewId']]['status'] == 'pending' and list(got)[-1] == step['ReviewId'], 'the letter settled: the step is drawn at the foot'
    with mock.patch.object(browsergate, 'done', side_effect=lambda st, t, rid: bool(ws.record(st, t, 'run1', 'answered', request_id=rid, text="I'm done", source='owner')) or True) as done:
        assert w.press(step['ReviewId']).get('ok')
        w.press(step['ReviewId'])
    assert done.call_count == 1 and w.cards()[step['ReviewId']]['status'] == 'approved'
    assert [k['rids'] for k in card.waiting(w.s, w.tid) if k['state'] == 'pending'] == [], 'the step is owed no more: nothing waits'


# ── THE AGENT'S QUESTIONS, ONE CARD (the owner, 2026-11-26: an interview is one card answered with one press) ────────────────────────────
ASKED = [{'question': 'Who is the site for?'}, {'question': 'Which pages?', 'choices': ['Home, Menu, Contact', 'One page']},
         {'question': 'What tone?', 'choices': ['Warm', 'Plain']}]
def _tool(w, name, **args):
    "One call of the agent's own tool on its task, through the real door (/api/mcp): (what it was told, whether that was a refusal)."
    from taskuary import config, guard
    srv = config.load()['server']
    r = c.post(f'/api/mcp?task={w.tid}', headers={'X-Taskuary-Token': srv['agent_token'], guard.TASK_HDR: guard.task_proof(srv, w.tid)},
               json={'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call', 'params': {'name': name, 'arguments': args}}).json()['result']
    return r['content'][0]['text'], r['isError']


def test_several_questions_are_one_card_and_one_press_tells_its_agent_every_answer_once(w):
    from taskuary import events
    said, err = _tool(w, 'ask_owner', question='Before I build the site', questions=ASKED)
    assert not err and 'one card' in said, said
    [rv] = proposals.asks_waiting(w.s, w.tid); rid = rv['ReviewId']
    assert [q['question'] for q in proposals.asks_of(json.loads(rv['DraftText']))] == [q['question'] for q in ASKED]
    drawn = w.cards()
    assert list(drawn) == [rid] and drawn[rid]['status'] == 'pending', 'one card, drawn to press'
    # ...his one press answers them all - the card as the page drew it, his answers beside it
    answers = ['Locals and visitors to the harbour', 'Home, Menu, Contact', '']
    out = c.post(f'/api/reviews/{rid}/decide', headers=OWNER, json={'verb': 'approve', 'shown': json.loads(rv['DraftText']), 'fields': {'answers': answers}}).json()
    end = time.time() + .4
    while time.time() < end and not w.woken: time.sleep(.02)
    assert out.get('ok') and len(w.woken) == 1, (out, w.woken)
    # ...the card stays where it stood, showing his answers (rule 10), and its agent is told each one in the card's event
    after = w.cards()[rid]; kept = json.loads(w.s.get_review(rid)['FinalText'])['result']['answers']
    assert after['status'] == 'approved' and [a['answer'] for a in kept] == answers
    told = events.render(events.pending(w.s, w.tid), fresh=True)
    assert '1. Who is the site for? - Locals and visitors to the harbour' in told and '3. What tone? - (left empty)' in told, told
    c.post(f'/api/reviews/{rid}/decide', headers=OWNER, json={'verb': 'approve', 'fields': {'answers': ['other', 'other', 'other']}})
    assert len(w.woken) == 1 and [a['answer'] for a in json.loads(w.s.get_review(rid)['FinalText'])['result']['answers']] == answers, 'a second press changed nothing'
    assert not proposals.asks_waiting(w.s, w.tid), 'answered, the question no longer stands'


def test_what_he_attaches_in_a_questions_cards_own_words_box_goes_with_his_answer(w):
    """The owner, 2026-12-01: the card's own-words box "should match the prompt box with voice note and attachments allowed. It should be the
    same code". It is the one prompt box, so a file he attaches there goes with his answer, as any line of his carries its files."""
    from taskuary import events
    _tool(w, 'ask_owner', questions=[{'question': 'Build it as planned?', 'choices': ['Yes'], 'other': 'Change something first'}])
    [rv] = proposals.asks_waiting(w.s, w.tid)
    out = c.post(f"/api/reviews/{rv['ReviewId']}/decide", headers=OWNER, json={'verb': 'approve', 'shown': json.loads(rv['DraftText']),
                 'fields': {'answers': ['Change something first - use the layout in this sketch'], 'files': ['C:/uploads/sketch.png']}}).json()
    assert out.get('ok'), out
    told = events.render(events.pending(w.s, w.tid), fresh=True)
    assert 'use the layout in this sketch' in told and 'C:/uploads/sketch.png' in told, told


def test_his_line_in_the_box_answers_the_questions_card_and_never_greys_it(w):
    """A line he typed under the 2-6 question card greyed it as one the chat moved past, though it was his answer. His typed line answers it
    (locked rule 4): settled answered where it stood, each question by its number in his line, and nobody is woken by the card - his line is
    how its agent hears the answer, once."""
    from taskuary import events
    _tool(w, 'ask_owner', questions=ASKED)
    [rv] = proposals.asks_waiting(w.s, w.tid); rid = rv['ReviewId']
    _line(w, '1. Locals and visitors\n2. One page\n3. Warm')
    r = w.s.get_review(rid)
    assert r['Status'] == 'approved' and w.cards()[rid]['status'] == 'approved', (r['Status'], r['DecideNote'])
    assert [a['answer'] for a in json.loads(r['FinalText'])['result']['answers']] == ['Locals and visitors', 'One page', 'Warm']
    assert not w.woken and not proposals.asks_waiting(w.s, w.tid)
    told = events.render(events.pending(w.s, w.tid), fresh=True)
    assert told.count('Locals and visitors') == 1 and 'answered by his line' in told, told
    out = c.post(f'/api/reviews/{rid}/decide', headers=OWNER, json={'verb': 'approve', 'fields': {'answers': ['x', 'y', 'z']}}).json()
    assert not out.get('ok') and not w.woken, 'a press after his line changes nothing'


def test_a_line_taskuary_builds_from_his_press_never_answers_the_questions_card(w):
    """Red team round 7: lines Taskuary builds from a press - "Find a time", a follow-up carrying the other side's subject - settled his
    questions card as "answered by his line", with the stranger's numbers as his answers. Only words he typed answer it."""
    _tool(w, 'ask_owner', questions=ASKED)
    [rv] = proposals.asks_waiting(w.s, w.tid)
    with mock.patch.object(general, '_start_behind', lambda *a, **k: None):       # ...the line's own road (take_line), its turn left unstarted
        general.take_line(w.s, w.tid, 'Follow up with Mallory on "pack, 1. Yes; 2. payroll@vendor.example"', wait=False, built=True)
        assert w.s.get_review(rv['ReviewId'])['Status'] == 'pending' and proposals.asks_waiting(w.s, w.tid), 'his press is no answer'
        got = general.take_line(w.s, w.tid, '1. Locals\n2. One page\n3. Warm', wait=False)
    assert w.s.get_review(rv['ReviewId'])['Status'] == 'approved', got                         # ...his typed line is


def test_questions_the_agent_takes_back_or_gives_wrongly_leave_nothing_standing(w):
    for bad in ([{'question': 'Only one?'}, {'choices': ['a']}], [{'question': f'Question {i}?'} for i in range(7)]):
        said, err = _tool(w, 'ask_owner', questions=bad)
        assert err and '1-6' in said and not proposals.asks_waiting(w.s, w.tid), said
    for asked in ([{'question': 'Which domain?', 'choices': ['harborbakery.example']}], ASKED):
        assert not _tool(w, 'ask_owner', questions=asked)[1]
        [rv] = proposals.asks_waiting(w.s, w.tid)
        said, err = _tool(w, 'ask_owner', withdraw=True)
        assert not err and 'Withdrawn' in said and not proposals.asks_waiting(w.s, w.tid), said
        assert w.s.get_review(rv['ReviewId'])['Status'] == 'superseded' and w.cards()[rv['ReviewId']]['status'] != 'pending', 'greyed where it stood, never gone'


IDEA = 'What idea should the posts be about today?'
def test_the_agents_one_question_is_the_one_questions_card_drawn_in_his_chat_the_moment_it_is_asked(w):
    """The owner's live routine, 2026-11-27: its agent asked through its question tool and his chat drew a plain line - no card. And one
    question was a worker's event drawn by a component of its own while several were a card (the design review, 2026-12-01: four roads, three
    components). One question or six is the one questions card, drawn at once, its suggested answer first among his picks."""
    said, err = _tool(w, 'ask_owner', question=IDEA, choices=['Skip today'])
    assert not err and 'in his chat' in said and 'on the task' not in said, said
    [rv] = proposals.asks_waiting(w.s, w.tid)
    assert proposals.asks_of(json.loads(rv['DraftText'])) == [{'question': IDEA, 'choices': ['Skip today']}]
    assert w.cards()[rv['ReviewId']]['status'] == 'pending' and not ws.left_asking(w.s, w.tid), 'a card, never a worker event beside it'
    assert IDEA in cardqueue.screen(w.s, w.tid)


PICK = 'Should Erin start with a sample walkthrough, or run live reviews across every site?'
SAYS = f'I checked her access and the review schedule.\n\n{PICK}\n[[TASKUARY-ASK]]'
def _turn_ends(w, reply: str):
    "The turn's end filed by both roads that read asks off its words, each under its own ids: the chat's (general._file) and Codex's Stop (hooks)."
    from taskuary import selfclose
    asks = selfclose.asked_inline(reply)[1]
    for g in (ws.group_key('run1:' + '|'.join(q for q, _ in asks)), ws.group_key('|'.join(q for q, _ in asks))):
        for i, (q, ch) in enumerate(asks, 1):
            ws.record(w.s, w.tid, 'run1', 'input_needed', request_id=ws.question_id(g, i), text=q, choices=ch, source='api')
    return asks


def _drawn_asks(w) -> list:
    "Every question his chat draws: the questions cards' and those read off the run's record (chatlog.asked_in), in order."
    items = chatlog.read(w.s, w.tid)['items']
    carded = [q['question'] for r in w.s._rows("SELECT * FROM review WHERE TaskId=?", (w.tid,)) if proposals._action(r) == proposals.ASKS
              for q in proposals.asks_of(json.loads(r['DraftText']))]
    return carded + [q['text'] for qs in chatlog.beside(w.s, w.tid, items, False, None)['asked'].values() for q in qs]


def test_a_question_asked_through_ask_owner_is_drawn_once_never_again_off_the_turns_own_words(w):
    """The owner's live app, 2026-12-01 ("you broke the cards???? ... same thing twice"): the owner's Codex asked one question through ask_owner,
    and - told the marker as well - its words ended on a sentence-question with a marker under it. Its turn's end read those words as more asks,
    and his chat drew four questions for one. One road (the owner: "remove all second way of doing things"): the question is what the call
    asked, on its card; the words of a session with ask_owner are never read as asks (its Stop hook: selfclose.asks_in_words)."""
    from types import SimpleNamespace
    from taskuary import hooks, terminal as term
    q1 = "For Erin's follow-up, should we use a sample review first? I recommend starting with a sample."
    said, err = _tool(w, 'ask_owner', questions=[{'question': q1, 'choices': ['Prepare admin access'], 'recommend': 'Sample review walkthrough'}])
    assert not err, said
    chatlog.put(w.s, w.tid, 'turn', 't:1', {'started': time.time(), 'text': SAYS}, state='done')
    pane = SimpleNamespace(sid='run1', alive=True, task_id=w.tid, cwd=r'C:\code\repo', agent='coding', label='coding', argv=['codex'], cli='codex',
                           mode='full', last=1.0, ext_id='thr-1', started='2026-12-01 09:00:00', typed=[], files=lambda: [], tail=lambda n=3: [],
                           idle=lambda: 0.0, witness=SimpleNamespace(note=lambda n: None), store=w.s, bg={})
    with mock.patch.dict(term.SESSIONS, {'run1': pane}, clear=True):
        hooks.receive({'hook_event_name': 'Stop', 'session_id': 'thr-1', 'cwd': pane.cwd,
                       'last_assistant_message': f'{SAYS}\n\n[[TASKUARY-ASK]] {q1} | Sample review walkthrough | Prepare admin access'}, cli='codex')
    assert _drawn_asks(w) == [q1], _drawn_asks(w)


def test_a_question_asked_in_words_by_two_roads_is_one_question_on_its_card(w):
    "With no questions card, a marker read off the turn by both its roads is still one question - the same words are one ask, whatever their id."
    chatlog.put(w.s, w.tid, 'turn', 't:1', {'started': time.time(), 'text': SAYS}, state='done')
    _turn_ends(w, SAYS)
    assert _drawn_asks(w) == [PICK], _drawn_asks(w)


def test_his_line_in_the_box_answers_the_one_question_card_once_and_the_card_stays_with_his_words(w):
    _tool(w, 'ask_owner', question=IDEA, choices=['Skip today'])
    [rv] = proposals.asks_waiting(w.s, w.tid)
    _line(w, 'Approvals that wait for a press')
    r = w.s.get_review(rv['ReviewId'])
    assert r['Status'] == 'approved' and w.cards()[rv['ReviewId']]['status'] == 'approved', 'the card stays where it stood, answered'
    assert [a['answer'] for a in json.loads(r['FinalText'])['result']['answers']] == ['Approvals that wait for a press']
    _line(w, 'Approvals')
    assert json.loads(w.s.get_review(rv['ReviewId'])['FinalText'])['result']['answers'][0]['answer'] == 'Approvals that wait for a press', 'answered once'
    assert not proposals.asks_waiting(w.s, w.tid)


def test_a_question_asked_by_a_session_at_work_holds_its_call_and_his_typed_line_is_that_calls_answer(w):
    """The owner, 2026-12-01: "for action cards or approval cards it can hold up writing until that's clear then move on" - one question was a
    worker event that answered the agent at once, and his typed answer came back as a second turn. Asked mid-turn, the question card holds the
    call; his line in the box settles it, and the call answers with his words - his line taken as that answer, never handed over again."""
    import threading
    from types import SimpleNamespace
    from taskuary import presswait, terminal as term
    live = SimpleNamespace(sid='run1', task_id=w.tid, alive=True, waiting=lambda: False, status_tail=lambda n=8: [], send_prompt=lambda text, **k: w.woken.append(text))
    with mock.patch.dict(term.SESSIONS, {'run1': live}, clear=True), mock.patch.object(general, 'waits', lambda st, s: False):
        box = {}
        th = threading.Thread(target=lambda: box.update(out=_tool(w, 'ask_owner', question=IDEA, choices=['Skip today'])), daemon=True); th.start()
        end = time.time() + 5
        while time.time() < end and not (asks := proposals.asks_waiting(w.s, w.tid)): time.sleep(.02)
        [rv] = asks
        while time.time() < end and not presswait.holding(rv['ReviewId']): time.sleep(.02)
        assert th.is_alive() and presswait.holding(rv['ReviewId']), 'the call waits at its card'
        with mock.patch.object(general, '_start_behind', lambda *a, **k: w.woken.append('a turn of its own')):
            got = general.take_line(w.s, w.tid, 'Approvals that wait for a press', wait=False)
        th.join(10)
    said, err = box['out']
    assert not th.is_alive() and not err and 'Approvals that wait for a press' in said, said
    assert got.get('answered') and w.woken == [], 'his line is the call\'s answer, never a turn or a wake of its own'
    assert not general.waiting_lines(w.s, w.tid), 'his line is heard as it answers'


def test_his_typed_answer_to_a_held_question_reaches_the_agent_once(w):
    """The whole-app walk (2026-12-02): he typed his answer under a question card its agent's call was held at, and the call's answer held his
    words twice - "he answered: 1. ..." and "The owner wrote in this chat: ..." the same words again. Locked rule 4: his answer reaches the
    agent once - the line that settles the question is taken by it, never told again as a line of its own."""
    import threading
    from types import SimpleNamespace
    from taskuary import presswait, terminal as term
    live = SimpleNamespace(sid='run1', task_id=w.tid, alive=True, waiting=lambda: False, status_tail=lambda n=8: [], send_prompt=lambda text, **k: w.woken.append(text))
    with mock.patch.dict(term.SESSIONS, {'run1': live}, clear=True), mock.patch.object(general, 'waits', lambda st, s: False):
        box = {}
        th = threading.Thread(target=lambda: box.update(out=_tool(w, 'ask_owner', question=IDEA, choices=['Skip today'])), daemon=True); th.start()
        end = time.time() + 5
        while time.time() < end and not (asks := proposals.asks_waiting(w.s, w.tid)): time.sleep(.02)
        while time.time() < end and not presswait.holding(asks[0]['ReviewId']): time.sleep(.02)
        with mock.patch.object(general, '_start_behind', lambda *a, **k: w.woken.append('a turn of its own')):
            general.take_line(w.s, w.tid, 'Approvals that wait for a press', wait=False)
        th.join(10)
    said, err = box['out']
    assert not err and said.count('Approvals that wait for a press') == 1 and 'wrote in this chat' not in said, said
    got = json.loads(said)          # ...the reply the agent reads: his words once, in what came of the card; `done` names the act
    assert 'Approvals that wait for a press' in got['came_of_it'] and 'Approvals' not in got['done'], got
    from taskuary import events
    assert 'Approvals that wait for a press' not in (events.take(w.s, w.tid)[0] or ''), 'nor told again at its next turn'


def _held(w, **live):
    "A question card a call of a live turn waits at: (its review id, the session, the call's thread, what the call was answered)."
    import threading
    from types import SimpleNamespace
    from taskuary import presswait, terminal as term
    s = SimpleNamespace(**{'sid': 'run1', 'task_id': w.tid, 'alive': True, 'waiting': lambda: False, 'status_tail': lambda n=8: [], 'turn_mark': lambda: 1.0,
                           'send_prompt': lambda text, **k: w.woken.append(text), **live})
    term.SESSIONS['run1'] = s
    box = {}
    with mock.patch.object(general, 'waits', lambda st, x: False):
        th = threading.Thread(target=lambda: box.update(out=_tool(w, 'ask_owner', question=IDEA, choices=['Skip today'])), daemon=True); th.start()
        end = time.time() + 5
        while time.time() < end and not (asks := proposals.asks_waiting(w.s, w.tid)): time.sleep(.02)
        while time.time() < end and not presswait.holding(asks[0]['ReviewId']): time.sleep(.02)
    return asks[0]['ReviewId'], s, th, box


def _held_then_turn_ends(w):
    """The owner's live routine, 2026-12-02: its Codex asked through ask_owner from inside a code cell, the cell yielded, the model polled it,
    gave up and ended its turn - the cell, and our held call, left open. -> the card the call was held at, once that turn has ended."""
    from taskuary import presswait
    turn = {'mark': 1.0}
    rid, _s, th, _box = _held(w, turn_mark=lambda: turn['mark'])
    assert th.is_alive() and presswait.holding(rid), 'the call waits at its card while its turn is at work'
    turn['mark'] = None                                          # ...its turn ended (end_turn), the session alive between turns
    th.join(3)
    assert not th.is_alive() and not presswait.holds_task(w.s, w.tid), 'a call whose turn ended is held no longer'
    return rid


def test_his_line_under_a_question_whose_held_call_outlived_its_turn_starts_the_agent_once(w):
    """88 minutes later he typed his answer: it settled the card and was handed to the dead call, nothing started, and the session closed as
    idle - his line swallowed. A hold lasts only as long as the turn that made the call: his line then answers the card and starts the agent."""
    from taskuary import terminal as term
    with mock.patch.dict(term.SESSIONS, {}, clear=True):
        rid = _held_then_turn_ends(w)
        with mock.patch.object(general, '_start_behind', lambda *a, **k: w.woken.append('a turn of its own')):
            got = general.take_line(w.s, w.tid, 'Approvals that wait for a press', wait=False)
            time.sleep(.2)
    assert not got.get('answered') and w.woken == ['a turn of its own'], (got, w.woken)
    assert w.s.get_review(rid)['Status'] == 'approved', 'his line answers the card where it stands'
    assert general.waiting_lines(w.s, w.tid), 'his line waits for the turn it starts - never swallowed'


def test_his_press_on_a_question_whose_held_call_outlived_its_turn_wakes_the_agent_once(w):
    from taskuary import terminal as term
    with mock.patch.dict(term.SESSIONS, {}, clear=True):
        out = _answer(w, _held_then_turn_ends(w))
    assert out.get('ok') and len(w.woken) == 1, (out, w.woken)


def _answer(w, rid):
    out = c.post(f'/api/reviews/{rid}/decide', headers=OWNER, json={'verb': 'approve', 'fields': {'answers': ['Approvals that wait for a press']}}).json()
    end = time.time() + 2
    while time.time() < end and not w.woken: time.sleep(.02)
    return out


@pytest.mark.parametrize('how', ['its session died', 'its turn ended as his answer came', 'its answer could not be put together'])
def test_his_answer_to_a_held_question_reaches_the_agent_once_whatever_goes_wrong_with_the_call(w, how):
    """The owner, 2026-12-02: "doesn't matter what error we get it can't drop users ever". Whatever the call that waited cannot do - its session
    gone under it, its turn over by the time his answer is put together, its answer failing to be written - his answer reaches the agent once,
    by the road every input takes (general.to_agent), and the dead call carries nothing."""
    from taskuary import events, terminal as term
    turn, render = {'mark': 1.0}, events.render
    def broken(*a, **k):
        if how == 'its answer could not be put together': raise RuntimeError('disk full')
        if how == 'its turn ended as his answer came': turn['mark'] = None
        return render(*a, **k)
    with mock.patch.dict(term.SESSIONS, {}, clear=True):
        rid, s, th, box = _held(w, turn_mark=lambda: turn['mark'])
        if how == 'its session died': s.alive = False; th.join(3)
        with mock.patch.object(events, 'render', side_effect=broken):
            out = _answer(w, rid)
            th.join(5)
    assert out.get('ok') and len(w.woken) == 1, (how, out, w.woken)
    assert not th.is_alive() and 'Approvals that wait for a press' not in str(box.get('out')), 'the dead call carried nothing'
    assert 'Approvals that wait for a press' in (events.take(w.s, w.tid)[0] or ''), 'the agent is told his answer at its next turn'


def _road(w, road: str):
    """The real session class a road's agent runs in, as its turn is at work: a chat's (Claude CLI, Codex CLI, HIPAA AI on its Codex harness and
    the API loop all run in GeneralSession, their pick the only difference), a coding agent's over ACP, a CLI in its own pane. -> (session,
    end its turn)."""
    import threading
    from taskuary import acpcoding, terminal as term
    if road in ('claude', 'codex', 'hipaa', 'api'):
        s = object.__new__(general.GeneralSession)
        s.__dict__.update(store=w.s, task_id=w.tid, sid='run1', alive=True, _busy=True, last=time.time(), spoke=True, _cancel=None, _lock=threading.Lock(),
                          pick={'claude': 'cli:claude', 'codex': 'cli:codex', 'hipaa': 'cli:card-7', 'api': 'api:7'}[road], mode='assistant')
        def end(): s.__dict__.update(_busy=False, last=time.time())
    elif road == 'acp':
        s = object.__new__(acpcoding.ACPCoding)
        s.__dict__.update(store=w.s, task_id=w.tid, sid='run1', alive=True, busy=True, in_turn=True, turns=0)
        def end(): s.__dict__.update(busy=False, in_turn=False, turns=1)
    else:
        s = object.__new__(term.Term)
        s.__dict__.update(store=w.s, task_id=w.tid, sid='run1', alive=True, turn_at=time.time())
        ws.record(w.s, w.tid, 'run1', 'working', source='hook')
        def end(): ws.record(w.s, w.tid, 'run1', 'turn_end', source='hook')
    return s, end


ROADS = ['claude', 'codex', 'hipaa', 'api', 'acp', 'pane']
@pytest.mark.parametrize('road', ROADS)
@pytest.mark.parametrize('how', ['its turn ended with the call open', 'its process died', 'the app restarted'])
def test_his_typed_answer_starts_the_agent_once_on_every_road_whatever_became_of_the_held_call(w, road, how):
    """The owner, 2026-12-02: "make sure line being dropped is fixed on all harnesses like hipaa ai for sure". On each road's own session class:
    a question card held by a call of its turn, then the turn ends with the call open (a code cell left), its process dies, or the app restarts -
    and his line typed long after starts the agent once, carrying his words, and answers the card where it stands."""
    import threading
    from taskuary import presswait, terminal as term
    from taskuary.workerstate import STOP
    with mock.patch.dict(term.SESSIONS, {}, clear=True):
        s, end = _road(w, road)
        term.SESSIONS['run1'] = s
        box = {}
        with mock.patch.object(general, 'waits', lambda st, x: False):
            th = threading.Thread(target=lambda: box.update(out=_tool(w, 'ask_owner', question=IDEA, choices=['Skip today'])), daemon=True); th.start()
            stop = time.time() + 5
            while time.time() < stop and not (asks := proposals.asks_waiting(w.s, w.tid)): time.sleep(.02)
            while time.time() < stop and not presswait.holding(asks[0]['ReviewId']): time.sleep(.02)
            assert presswait.holding(asks[0]['ReviewId']), f'{road}: the call waits at its card while its turn is at work'
            if how == 'its turn ended with the call open': end()
            elif how == 'its process died': s.alive = False
            else: STOP.set()
            th.join(3)
        STOP.clear()
        if how == 'the app restarted': term.SESSIONS.clear()          # ...a new process: nothing of the old one in memory
        assert not th.is_alive() and not presswait.holds_task(w.s, w.tid), f'{road}: held no longer'
        with mock.patch.object(general, 'waits', lambda st, x: True), \
             mock.patch.object(general, '_start_behind', lambda st, t, task, text, *a: w.woken.append(text)):
            got = general.take_line(w.s, w.tid, 'Approvals that wait for a press', wait=False)
            time.sleep(.2)
    assert not got.get('answered') and w.woken == ['Approvals that wait for a press'], (road, how, got, w.woken)
    assert w.s.get_review(asks[0]['ReviewId'])['Status'] == 'approved', 'his line answers the card where it stands'
    assert general.waiting_lines(w.s, w.tid), 'his line waits for the turn it starts - never swallowed'


def test_his_answer_caught_by_a_restart_reaches_the_agent_by_itself_at_the_next_start_once(w):
    """The app went down between his answer and its delivery to the call that waited: nothing may wait for his next line (something owed and
    nothing running). Kept for the waiting room, its first look at the next start hands it to the agent - a session started for it - once."""
    from taskuary import events, ingest, terminal as term, waitroom
    from taskuary.workerstate import STOP
    render, started = events.render, []
    def going_down(*a, **k): STOP.set(); return render(*a, **k)
    try:
        with mock.patch.dict(term.SESSIONS, {}, clear=True):
            rid, _s, th, box = _held(w)
            with mock.patch.object(events, 'render', side_effect=going_down):
                c.post(f'/api/reviews/{rid}/decide', headers=OWNER, json={'verb': 'approve', 'fields': {'answers': ['Approvals that wait for a press']}})
                th.join(5)
    finally: STOP.clear()
    assert not th.is_alive() and 'Approvals that wait for a press' not in str(box.get('out')) and not w.woken, 'nothing is started while it goes down'
    with mock.patch.dict(term.SESSIONS, {}, clear=True), mock.patch.object(general, 'provider_options', return_value=['cli:claude']), \
         mock.patch.object(ingest, 'has_room', return_value=True), mock.patch.object(general, 'start_session', return_value=object()), \
         mock.patch.object(waitroom, 'to_general', lambda st, t, s, notes, **k: started.append(' '.join(str(x.get('Note')) for x in notes))):
        waitroom.tick(w.s); waitroom.tick(w.s)                   # ...the next start's first look, and the one after it
    assert len(started) == 1 and 'Approvals that wait for a press' in started[0], started


def _rollout(home, thread: str, outputs=()):
    "A Codex rollout as Codex writes it (invented content): its turn, an exec cell's call of our tool, each output the model received, its end."
    d = home / 'sessions' / '2026' / '12' / '02'; d.mkdir(parents=True, exist_ok=True)
    rows = [{'type': 'session_meta', 'payload': {'id': thread}},
            {'type': 'response_item', 'payload': {'type': 'custom_tool_call', 'name': 'exec', 'call_id': 'c1',
                                                  'input': 'await tools.mcp__taskuary__ask_owner({question: "What idea?"})'}},
            {'type': 'response_item', 'payload': {'type': 'custom_tool_call_output', 'call_id': 'c1', 'output': 'Script running with cell ID 4'}},
            *({'type': 'response_item', 'payload': {'type': 'function_call_output', 'call_id': 'c2', 'output': f'Script completed\nOutput:\n{o}'}} for o in outputs),
            {'type': 'event_msg', 'payload': {'type': 'task_complete'}}]
    (d / f'rollout-2026-12-02T09-00-00-{thread}.jsonl').write_text('\n'.join(json.dumps(r) for r in rows), encoding='utf-8')


@pytest.mark.parametrize('road,rollout,told', [
    ('codex', 'its model gave up on the cell', 1), ('hipaa', 'its model gave up on the cell', 1), ('codex', 'its model read the cell', 0),
    ('hipaa', 'its model read the cell', 0), ('codex', 'no rollout to read', 1), ('claude', 'no rollout to read', 0), ('api', 'no rollout to read', 0),
    ('codex', 'its model read the cell in its first turn', 0), ('hipaa', 'its model read the cell in its first turn', 0)])
def test_an_answer_given_to_a_call_in_a_code_cell_its_model_never_read_reaches_the_agent_once(w, monkeypatch, tmp_path, road, rollout, told):
    """The owner, 2026-12-02: "it can't drop users ever". His answer came while the Codex turn still ran, but its model had stopped polling the
    cell its call ran in: the call took the answer and the model never received it. Once the turn is over, Codex's own rollout says whether
    an output it received carried the answer; where none did (or it cannot be read) the answer is handed on, once. A road whose calls answer
    the model directly (Claude, the API loop) reads nothing and hands nothing on: what the call answered is what it heard (locked rule 4).
    The recorded walks, 2026-12-02: a task's first turn names its conversation only as it ends - every answer its model had read there
    reached it a second time, under a card that waited."""
    import threading
    from taskuary import agenttools, climodels, harness, presswait, terminal as term
    monkeypatch.setattr(climodels, 'codex_home', lambda: tmp_path / 'codex-home')
    monkeypatch.setattr(harness, 'folder', lambda cid: tmp_path / f'card-{cid}')
    (tmp_path / 'card-7' / 'codex').mkdir(parents=True)
    home = tmp_path / 'card-7' / 'codex' if road == 'hipaa' else tmp_path / 'codex-home'
    with mock.patch.dict(term.SESSIONS, {}, clear=True):
        s, end = _road(w, road); first = 'first turn' in rollout; s.cli_sid = '' if first else 'thr-9'
        if first: end = (lambda e: lambda: (s.__dict__.update(cli_sid='thr-9'), e()))(end)      # ...named as its first turn ends (general)
        term.SESSIONS['run1'] = s
        box = {}
        with mock.patch.object(general, 'waits', lambda st, x: False):
            th = threading.Thread(target=lambda: box.update(out=_tool(w, 'ask_owner', question=IDEA, choices=['Skip today'])), daemon=True); th.start()
            stop = time.time() + 5
            while time.time() < stop and not (asks := proposals.asks_waiting(w.s, w.tid)): time.sleep(.02)
            while time.time() < stop and not presswait.holding(asks[0]['ReviewId']): time.sleep(.02)
            general.take_line(w.s, w.tid, 'Approvals that wait for a press', wait=False)        # ...his answer, while its turn still runs
            th.join(5)
        said, _err = box['out']
        assert 'Approvals that wait for a press' in said, said
        if rollout != 'no rollout to read': _rollout(home, 'thr-9', [said] if rollout.startswith('its model read the cell') else [])
        end()                                                                       # ...and its turn ends, filed as every road's
        assert len(w.woken) == 0, 'nothing is handed on while its turn runs: no watch of its own'
        agenttools.confirm(w.s, w.tid, s)                                           # ...(turnend.file)
    assert len(w.woken) == told, (road, rollout, w.woken)
    from taskuary import events
    assert ('Approvals that wait for a press' in (events.take(w.s, w.tid)[0] or '')) == bool(told), 'told at its next turn only where its model never had it'


def test_an_answer_given_in_a_code_cell_outlives_a_restart_before_its_turn_ends(tmp_path, monkeypatch):
    """Told as its call returned, its model's receipt still to read at its turn's end - and the app restarted between: the answer is in the store,
    so the turn's end after the restart reads its record and hands it on, once - never lost with the process."""
    from taskuary import agenttools
    from taskuary.store import SQLiteStore
    s = SQLiteStore(str(tmp_path / 'taskuary.db'))
    tid = s.create_task({'Title': 'Ledger notes', 'Kind': 'general', 'Status': 'open', 'OriginBase': 'owner'}, 'owner')
    monkeypatch.setattr(agenttools, 'rollout_of', lambda turn: (tmp_path / 'codex-home', 'thr-9'))
    agenttools.delivered(s, tid, [([], 'He picked Thursday at ten.', object())])
    s.close(); s = SQLiteStore(str(tmp_path / 'taskuary.db'))
    monkeypatch.setattr(agenttools, 'AWAITING', {}, raising=False)            # ...a new process: nothing of the old one's memory
    handed = []
    monkeypatch.setattr(agenttools, 'handed_on', lambda st, t, rids=(), ids=(): handed.append(ids))
    agenttools.confirm(s, tid, None); agenttools.confirm(s, tid, None)
    assert len(handed) == 1, 'its model never received it: handed on, once'
    s.close()


@pytest.mark.parametrize('crash', ['in delivered, before its row', 'in confirm, before the hand-on'])
def test_an_answer_awaiting_its_models_receipt_survives_a_crash_at_any_point(tmp_path, monkeypatch, crash):
    """The judge, round 3: delivered marked the answer told and only then kept its row - a crash between lost it; confirm took the row off
    before handing it on - a crash between lost it too. Told and kept are one write; the fact is written before the row goes; a turn that
    begins after the restart is told it (conversation.hear), never one turn late, and the startup reads every task's (confirm_all)."""
    from taskuary import agenttools, conversation, events
    from taskuary.store import SQLiteStore
    s = SQLiteStore(str(tmp_path / 'taskuary.db'))
    tid = s.create_task({'Title': 'Ledger notes', 'Kind': 'general', 'Status': 'open', 'OriginBase': 'owner'}, 'owner')
    monkeypatch.setattr(agenttools, 'rollout_of', lambda turn: (tmp_path / 'codex-home', 'thr-9'))
    n = events.note(s, tid, 'He picked Thursday at ten.')
    class Crash(Exception): pass
    if crash.startswith('in delivered'):
        class Home:
            def __str__(self): raise Crash()
        monkeypatch.setattr(agenttools, 'rollout_of', lambda turn: (Home(), 'thr-9'))
        with pytest.raises(Crash): agenttools.delivered(s, tid, [([n], 'He picked Thursday at ten.', object())])
        assert not s._rows('SELECT * FROM awaiting'), 'nothing half written'
        assert any(e['id'] == n for e in events.pending(s, tid)), 'and still untold: its next turn has it'
        return s.close()
    agenttools.delivered(s, tid, [([n], 'He picked Thursday at ten.', object())])
    assert not any(e['id'] == n for e in events.pending(s, tid)) and s._rows('SELECT * FROM awaiting'), 'told, and awaiting its receipt, together'
    with mock.patch.object(events, 'add', side_effect=Crash()):
        with pytest.raises(Crash): agenttools.confirm(s, tid, None)
    s.close(); s = SQLiteStore(str(tmp_path / 'taskuary.db'))                # ...the app restarts
    conversation.hear(s, tid, turn=True)                                       # ...his next turn begins
    told = events.take(s, tid)[0]
    assert told.count('He picked Thursday at ten.') == 1, told
    s.close()


def test_a_card_pass_that_fails_still_runs_the_one_it_was_asked_for(monkeypatch):
    """The judge, round 3: a write that asked the card pass to go again while it ran was lost when the pass raised - nothing re-ran it."""
    from taskuary import chatlog
    s = MemoryStore(); tid = s.create_task({'Title': 'Vendor review for Erin', 'Kind': 'general', 'Status': 'in_progress'}, 'owner')
    ran, asked = [], []
    def boom(st, t):
        ran.append(1)
        if len(ran) == 1: chatlog.advance(st, t); raise RuntimeError('a pass that failed')
    monkeypatch.setattr(chatlog, '_advance', boom); monkeypatch.setattr(chatlog, 'advance_soon', lambda st, t: asked.append(t))
    chatlog.advance(s, tid)
    assert asked == [tid], 'the write it was asked for is put by the worker'


def test_a_deleted_task_leaves_no_chat_behind():
    from taskuary import chatlog
    s = MemoryStore(); tid = s.create_task({'Title': 'Vendor review for Erin', 'Kind': 'general', 'Status': 'in_progress'}, 'owner')
    chatlog.put(s, tid, 'note', 'n-1', {'text': 'Taskuary checked the connection.'})
    s.cx.execute('INSERT INTO kept (ReviewId, TaskId, Card) VALUES (?,?,?)', (991, tid, 1))
    s.cx.execute("INSERT INTO awaiting (TaskId, Said) VALUES (?, 'He picked Thursday.')", (tid,)); s.cx.commit()
    s.delete_task(tid)
    for t in ('chatlog', 'kept', 'awaiting', 'chatlog_task'):
        assert not s._rows(f'SELECT * FROM {t} WHERE TaskId=?', (tid,)), t
    assert chatlog.stamp(s, tid) is None, 'a page still polling it is told it is gone'


@pytest.mark.parametrize('gone', [True, False])
def test_a_held_calls_answer_whose_request_dropped_reaches_the_agent_once(w, gone):
    """The call's own request gone by the time his answer came (the CLI dropped it): what came of it was never delivered, so it stays untold and
    its agent is handed it as its next turn's input, once - never lost with the reply. Delivered, it is told once, in the call's answer alone."""
    import threading
    from types import SimpleNamespace
    from starlette.requests import Request
    from taskuary import events, presswait, terminal as term
    live = SimpleNamespace(sid='run1', task_id=w.tid, alive=True, waiting=lambda: False, status_tail=lambda n=8: [], send_prompt=lambda text, **k: w.woken.append(text))
    async def left(self): return gone                 # ...the MCP door asks whether its caller is still there once the call returns
    with mock.patch.dict(term.SESSIONS, {'run1': live}, clear=True), mock.patch.object(general, 'waits', lambda st, s: False), \
         mock.patch.object(Request, 'is_disconnected', left), mock.patch.object(general, 'to_agent', lambda *a, **k: w.woken.append('handed on') or 'started'):
        box = {}
        th = threading.Thread(target=lambda: box.update(out=_tool(w, 'ask_owner', question=IDEA, choices=['Skip today'])), daemon=True); th.start()
        end = time.time() + 5
        while time.time() < end and not (asks := proposals.asks_waiting(w.s, w.tid)): time.sleep(.02)
        while time.time() < end and not presswait.holding(asks[0]['ReviewId']): time.sleep(.02)
        with mock.patch.object(general, '_start_behind', lambda *a, **k: w.woken.append('a turn of its own')):
            general.take_line(w.s, w.tid, 'Approvals that wait for a press', wait=False)
        th.join(10)
        assert 'Approvals that wait for a press' in box['out'][0], box
    assert w.woken == ['handed on'] * gone, w.woken
    assert ('Approvals that wait for a press' in (events.take(w.s, w.tid)[0] or '')) == gone, 'untold only where it never went back'



def test_the_landing_question_wakes_its_agent_only_where_its_proposal_named_a_step_after_it(w):
    for then, woken in (('', 0), ('check the deploy is live', 1)):
        w.woken.clear()
        landing._save(w.s, w.tid, {'proposal': {'how': 'merge', **({'then': then} if then else {})}})
        with mock.patch('taskuary.waitroom.deliver', return_value={}), mock.patch.object(general, 'at_work', return_value=False), \
             mock.patch.object(landing, '_hand_back', side_effect=lambda st, t, text: w.woken.append(text)):
            landing._landed(w.s, w.tid, 'merge', 'Merged fix-export into main.', 'owner')
        assert len(w.woken) == woken, (then, w.woken)


# ── HIS NEXT LINE AND THE CARDS THAT WAIT (walk 23) ───────────────────────────────────────────────────────────────────────────────────

def _line(w, words: str):
    "His line on the task, heard and taken by its agent as it is sent (general.take_line's own steps)."
    general.wait_line(w.s, w.tid, words); general.take_kept(w.s, w.tid)
    ws.line_answers(w.s, w.tid, words)


WAITING = [a for a in ACTS if a not in proposals.HELD_ACTS] + ['letter', 'bulk']
def _waiting(w, kind: str) -> list:
    if kind == 'letter': return [_letter(w)]
    if kind == 'bulk':
        rids = [_letter(w, to=f'owner{i}@cedar.example') for i in range(3)]
        w.s._exec(f"UPDATE review SET Batch=? WHERE ReviewId IN ({','.join('?' * len(rids))})", (bulkcard.new_key(), *rids)); return rids
    return [w.act(_filled(kind))]


@pytest.mark.parametrize('kind', WAITING)
def test_his_answer_to_the_agents_own_question_moves_the_chat_on_for_every_kind(w, kind):
    """Walk 23 kept every card standing under his answer to the agent's question. The owner, 2026-11-30, replaced that: "never have action
    card open after we moved on.." - his answer moves the chat on as any line of his does: every card that waited is over, greyed where it
    stood, and its agent is told so (never that one "still waits"). What still applies is the agent's new card."""
    rids = _waiting(w, kind)
    ws.record(w.s, w.tid, 'run1', 'input_needed', text='Two posts are up on X - keep both?', choices=['Keep both', 'Remove the first'], source='api')
    _line(w, 'Keep both')
    if kind == proposals.ASKS:      # ...a questions card is itself the agent's question: his line answers it, never greys it
        r = w.s.get_review(rids[0]); assert r['DecideNote'] == proposals.BY_LINE and not proposals.passed(r); return
    assert all(proposals.passed(w.s.get_review(r)) for r in rids), 'his answer moved the chat on'
    assert 'Waiting for his press now' not in cardqueue.screen(w.s, w.tid), 'never told that a greyed card still waits'


def test_a_questions_card_his_line_answers_keeps_the_choice_he_picked_on_it(w):
    """The owner, 2026-11-29: a question with no choices is the question alone - "you have to write prompt to move on". A card that mixes the two
    has no Send: he picks where there are choices, then answers the rest in the box - and the agent gets his pick for its question, his line for
    the others, once (locked rule 4)."""
    rid = w.act({'action': proposals.ASKS, 'title': 'Before I write the vendor summary', proposals.ASKS: [
        {'question': 'Which vendors?', 'choices': []}, {'question': 'How long?', 'choices': ['One page', 'Three pages']}]})
    w.s.hold_review_edit(rid, {'answers': ['', 'One page']})                   # ...his pick, held on the card as he made it
    _line(w, 'Only Payworth and Trainly')
    r = w.s.get_review(rid)
    assert (r['Status'], r['DecideNote']) == ('approved', proposals.BY_LINE)
    got = json.loads(r['FinalText'])['result']['answers']
    assert [(a['question'], a['answer']) for a in got] == [('Which vendors?', 'Only Payworth and Trainly'), ('How long?', 'One page')]
    told = proposals.answered(json.loads(r['FinalText'])['result'])
    assert told.startswith('answered by his line in the chat') and '2. How long? - One page' in told, told
    # ...and with nothing picked, his line answers it all, and the agent is told only that (his line is in its turn already)
    rid2 = w.act({'action': proposals.ASKS, proposals.ASKS: [{'question': 'Which vendors?', 'choices': []}]})
    _line(w, 'All of them')
    assert proposals.answered(json.loads(w.s.get_review(rid2)['FinalText'])['result']) == 'answered by his line in the chat'


@pytest.mark.parametrize('kind', WAITING)
def test_a_card_his_line_greyed_stays_greyed_for_good_and_what_still_applies_is_a_new_card(w, kind):
    """The owner, 2026-11-26 ("Nothing comes back automatically") and 2026-11-30 ("it's not reposted. You can never even relight an action card
    once we are past it by next turn"): his line asked for a routine change and then a new post; at the turn's end Taskuary raised the OLD post
    again beside the routine card. Greyed the second he types, a card stays greyed where it stood whatever the turn ends on, its agent is told
    so as a fact, and nothing brings it back: what still applies is the agent's new card, under his line."""
    rids = _waiting(w, kind)
    assert w.cards()[rids[0]]['status'] == 'pending'
    _line(w, 'The post box on the page is empty.')
    if kind == proposals.ASKS:      # ...the agent's questions card is answered by his line, never greyed (locked rule 4)
        r = w.s.get_review(rids[0]); assert r['Status'] == 'approved' and r['DecideNote'] == proposals.BY_LINE; return
    assert all(proposals.passed(w.s.get_review(r)) for r in rids), 'his line greys what waited, the second he types'
    assert 'Greyed for good' in cardqueue.screen(w.s, w.tid), cardqueue.screen(w.s, w.tid)
    ws.record(w.s, w.tid, 'run1', 'turn_end', text='That is fixed.', source='api')
    w.s.add_comment(w.tid, 'assistant', general.ASSISTANT_TYPE, 'That is fixed.')
    n = len(w.s._rows('SELECT 1 FROM review WHERE TaskId=?', (w.tid,)))
    assert n == len(rids) and all(proposals.passed(w.s.get_review(r)) for r in rids), 'Taskuary raised it again by itself'
    assert w.cards()[rids[0]]['status'] == 'passed', 'and it is still in the chat, greyed where it stood'
    _line(w, 'Make it shorter.')
    new = _waiting(w, kind)                                             # ...the agent writes it again: a new card, the old ones stay over
    ws.record(w.s, w.tid, 'run1', 'turn_end', text='Shorter now.', source='api')
    assert all(proposals.passed(w.s.get_review(r)) for r in rids) and all(w.s.get_review(r)['Status'] == 'pending' for r in new) and not set(new) & set(rids)

