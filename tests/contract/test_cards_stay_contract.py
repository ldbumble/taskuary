"""WHAT STANDS IN A CHAT STAYS, AND A CARD STANDS WHERE THE AGENT RAISED IT (the owner, 2026-11-26 and 2026-12-01, in his words):

    "Things on chat don't go away."
    "No text after an approval card until the approval card is denied or approved, then agent moves on."
    "Cards never just disappear."
    "A click on a card only wakes an agent if there is an error or if the agent has to do something next."
    "Nothing comes back automatically."
    "just cards should show where the agent needs the user" - "card is not hard coded at bottom, it's where the agent needs you"

Pinned through the real code, as tests/contract/ pins the basic interactions: a stand-in agent calls Taskuary's own tools over the route
every CLI uses (/api/mcp), the owner presses through the routes his page uses, and what comes of it is read off the store and the chat's own
read (/api/tasks/<id>/conversation - the one list every page draws, in its one order). No browser, no model, no waiting on a clock. The
people and the company are invented (Alex Doyle, northwind.example).

The shapes a card has, decided by HOW THE AGENT CALLED, never by a count or by what the cards are about:
- separate calls are separate cards, one after another - never tabs of one another;
- one call carrying a set of DIFFERENT acts (the same post for LinkedIn, for X, for Bluesky) is one card with a tab each;
- one call carrying ONE act to many (three posts to one network, a letter to three people) is one list card, one press doing them all;
- an act whose press needs the agent to carry on after it (a post through the browser) is always its own card, never a tab or an item: one
  call mixing both is the set of the acts that finish on the card, and each other act its own card queued behind it (the owner's written OK,
  2026-12-04: "logic is more general. If it needs agent to be triggered after you hit post then it has to be separate").
"""
import contextlib, json, shutil, threading
from datetime import datetime, timedelta
from unittest import mock

import pytest
from fastapi.testclient import TestClient

from taskuary import (browsergate, cardqueue, checkback, config, events, general, guard, linkedin, outputs, proposals, selfclose, server,
                      terminal as term, workerstate as ws)
from taskuary.store import SQLiteStore

c = TestClient(server.app)
SRV = config.load()['server']
OWNER = {'X-Taskuary-Token': 'pytest-owner-token'}
ASK = 'Announce the ledger portal.'
NETS = ('linkedin', 'x', 'bluesky')


class LinkedIn:
    "LinkedIn's HTTP, stood in: every call kept, none leaves the machine. `fail`: it answers 500."
    def __init__(self): self.calls, self.fail = [], False
    def get(self, url, **kw): self.calls.append(('GET', url)); return mock.Mock(ok=True, json=lambda: {'sub': 'ALEX1', 'name': 'Alex Doyle'})
    def put(self, url, **kw): self.calls.append(('PUT', url)); return mock.Mock(ok=True)
    def post(self, url, **kw):
        self.calls.append(('POST', url, kw.get('json')))
        if self.fail: return mock.Mock(ok=False, status_code=500, text='server error', json=lambda: {'message': 'server error'})
        return mock.Mock(ok=True, headers={'x-restli-id': 'urn:li:share:42'}, json=lambda: {})
    @property
    def posted(self): return [x[2]['commentary'] for x in self.calls if x[0] == 'POST']


class World:
    """One owner's Taskuary on a database file of its own: LinkedIn connected - X and Bluesky too, stood in and never pressed to post here -
    Reddit not set up (its post goes through the browser), one task its agent works. `agent` is
    the stand-in agent's tool call; `press`, `run` and `types` are the owner; `read` is the chat as every page is served it."""
    def __init__(self, path):
        self.s = SQLiteStore(str(path)); self._on = mock.patch.object(server, 'store', self.s); self._on.start()
        self.s.set_setting('chatlog_backup', 'a new database: nothing from before the log to copy', 'owner')      # ...so its chat is the log's from its first read
        general._WOKEN.clear(); browsergate.HANDS.clear()
        self.tid = self.s.create_task({'Title': 'Posts about the ledger portal', 'Kind': 'general', 'Status': 'in_progress', 'OriginBase': 'owner'}, 'owner')
        self.s.add_message({'TaskId': self.tid, 'ExternalId': 'own-1', 'Channel': 'own', 'Subject': 'Posts about the ledger portal', 'FromName': 'You', 'BodyText': ASK, 'Status': 'routed'})
        for k in ('linkedin', 'x', 'bluesky'):
            cn = self.s.get_connector_by_type(k)
            self.s.save_connector({'ConnectorId': cn['ConnectorId'], 'Active': 1, 'Secret': 'stand-in',
                                   'ConfigJson': json.dumps({'member_name': 'Alex Doyle', 'author': 'urn:li:person:ALEX1', 'handle': 'alex.northwind.example'})}, 'owner')
        shutil.rmtree(outputs.folder(self.tid), ignore_errors=True); outputs.folder(self.tid).mkdir(parents=True, exist_ok=True)
        self.woken, self.net, self.seen = [], LinkedIn(), set()

    def close(self):
        self._on.stop(); shutil.rmtree(outputs.folder(self.tid), ignore_errors=True); general._WOKEN.clear(); browsergate.HANDS.clear()

    # ── the agent ──
    def agent(self, name, **args):
        "One tool call of the task's agent, over the route a CLI's MCP client posts to: what it was answered (its JSON)."
        hdr = {'X-Taskuary-Token': SRV['agent_token'], guard.TASK_HDR: guard.task_proof(SRV, self.tid)}
        r = c.post(f'/api/mcp?task={self.tid}', headers=hdr, json={'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call', 'params': {'name': name, 'arguments': args}})
        res = r.json()['result']
        assert r.status_code == 200 and not res['isError'], res
        return json.loads(res['content'][0]['text'])

    def post(self, network='linkedin', text='The ledger portal is live.', **more):
        "A call of its own: one post, one card. -> its review id."
        return self.agent('propose', kind='post', network=network, text=text, **more)['review']

    def one_call(self, items, **more):
        "ONE call carrying a set (`items`). -> the review ids it filed, in the order given."
        was = {r['ReviewId'] for r in self.s._rows('SELECT ReviewId FROM review WHERE TaskId=?', (self.tid,))}
        out = self.agent('propose', kind='post', items=items, **more)
        assert out.get('not_done') and not out.get('done'), f'a card nobody pressed is not done: {out}'
        return [r['ReviewId'] for r in self.s._rows('SELECT ReviewId FROM review WHERE TaskId=? AND Batch IS NOT NULL ORDER BY ReviewId', (self.tid,)) if r['ReviewId'] not in was]

    def says(self, words):
        "Its answer, filed as a turn's is - and the turn's end."
        self.s.add_comment(self.tid, 'assistant', general.ASSISTANT_TYPE, words); ws.record(self.s, self.tid, 'run1', 'turn_end', text=words, source='api')

    # ── the owner ──
    @contextlib.contextmanager
    def wakes(self):
        """Every turn Taskuary starts on the task while this holds lands in `woken` (the words it was started with), none run: the one road in
        (general.to_agent) is the real one - what it keeps as an event under a card that waits starts nothing - and only where a turn would
        begin is stood in (a live agent's next turn, a resting one's wake, a new start)."""
        real, now = general.to_agent, ['']
        def to(st, t, said='', *a, **k): now[0] = said; return real(st, t, said, *a, **k)
        turn = lambda *a, **k: self.woken.append(now[0])
        def woke(store, tid, actor='owner', said='', heard=None, **k): turn(); heard and heard(); return True
        with mock.patch.object(general, 'to_agent', to), mock.patch.object(general, '_next_turn', turn), mock.patch.object(general, 'follow_up', woke), \
             mock.patch.object(server, '_start_new_task', lambda *a, **k: turn() or {'started': True}):
            yield

    def press(self, rid, verb='approve'):
        "His press on a card, as his page sends it (the card as drawn rides along): the route's answer."
        p = json.loads(self.s.get_review(rid)['DraftText'])
        body = {'verb': verb, **({'final_text': p.get('text'), 'shown': p} if verb == 'approve' else {})}
        with mock.patch.multiple(linkedin.requests, get=self.net.get, post=self.net.post, put=self.net.put), self.wakes():
            return c.post(f'/api/reviews/{rid}/decide', headers=OWNER, json=body).json()

    def run(self, key, skip=()):
        "His one press on a list card: every ticked row done, each by its own road - to its end."
        with mock.patch.multiple(linkedin.requests, get=self.net.get, post=self.net.post, put=self.net.put), self.wakes():
            r = c.post(f'/api/reviews/batch/{key}/run', headers=OWNER, json={'skip': list(skip)})
            assert r.status_code == 200, r.text
            for t in [t for t in threading.enumerate() if t.name == f'batch-{key}']: t.join(30)
        return c.get(f'/api/reviews/batch/{key}', headers=OWNER).json()

    def types(self, words, key):
        "His own line, heard by the turn it starts - which begins with it, as a turn does (conversation.hear)."
        from taskuary import conversation
        general.wait_line(self.s, self.tid, words, line_id=key); general.take_kept(self.s, self.tid); conversation.hear(self.s, self.tid, turn=True)

    # ── the chat ──
    def read(self):
        "The chat as the page is served it. Every read is checked against the two rules that hold at ALL times: it stays, and nothing of the agent's comes after a card that waits."
        cardqueue._SEEN.clear()
        got = c.get(f'/api/tasks/{self.tid}/conversation', headers=OWNER).json()
        now = {r[:2] for r in rows(got)}
        assert not self.seen - now, f'gone from the chat: {sorted(self.seen - now, key=str)}'
        assert not under_a_waiting_card(got), f'drawn under a card that still waits: {under_a_waiting_card(got)}'
        self.seen |= now
        return got

    def waiting(self): return [r['ReviewId'] for r in self.s._rows("SELECT ReviewId FROM review WHERE TaskId=? AND Status='pending' ORDER BY ReviewId", (self.tid,))]
    def told(self): return events.take(self.s, self.tid)[0]
    def told_now(self):
        "Its turn took what was new: told, once (the cursor moves)."
        told, upto = events.take(self.s, self.tid); events.commit(self.s, self.tid, upto); return told


def rows(got) -> list:
    "The chat top to bottom, one entry a thing drawn: ('line' | 'turn' | 'note' ..., its id), and ('card', review, status) where the card stands."
    out = []
    for x in got['items']:
        if x['kind'] == 'card': out.append(('card', x['review'], x['status'])); continue
        out.append((x['kind'], x['id']))
        out += [('card', k['review'], k['status']) for k in x.get('cards') or []]
    return out


def drawn(got) -> list: return [r for r in rows(got) if r[0] == 'card']


def under_a_waiting_card(got) -> list:
    "What of the agent's is drawn after a card that still waits, this side of his next line: by the rule, nothing - a turn of its own least of all."
    bad, waits = [], False
    for r in rows(got):
        if r[0] == 'line': waits = False
        elif r[0] == 'card': waits = waits or r[2] == 'pending'
        elif waits and r[0] == 'turn': bad.append(r)
    return bad


@pytest.fixture
def w(tmp_path):
    world = World(tmp_path / 'taskuary.db')
    with mock.patch.dict(term.SESSIONS, {}, clear=True): yield world          # ...no session of its own is live: its agent rests between turns
    world.close()


def alone(w): return [w.post()]
def a_set(w): return w.one_call([{'network': n, 'text': f'The ledger portal is live ({n}).'} for n in NETS])
def a_list(w): return w.one_call([{'text': f'Ledger portal tip {i}.'} for i in (1, 2, 3)], network='linkedin')
def separate(w): return [w.post(text='The ledger portal is live.'), w.post(text='A second post about the portal.')]
SHAPES = {'a card alone': alone, 'a set under tabs': a_set, 'a list card': a_list, 'separate cards': separate}


@pytest.fixture(params=list(SHAPES))
def cards(request, w):
    "Each shape of card, raised by the agent's own tool and said in its turn."
    ids = SHAPES[request.param](w); w.says('It is set up for your press.')
    return ids


# ── THE SHAPES: decided by how the agent called ──────────────────────────────────────────────────────────────────────────────────────────

def test_separate_calls_are_separate_cards_one_after_another_never_tabs_and_never_two_waiting(w):
    """Two unrelated things - a call each - are two cards, each with its own press, never tabs of one. Never two waiting on his screen (the
    owner's written OK, 2026-12-02: "there should never be 2 cards (you can have tabs in one card) but never 2 cards waiting" - "Only one action
    card waits on screen. The second is kept (never lost) and appears at the bottom the moment the first is pressed or dismissed"; "everything
    should queue"): the first is drawn, the second kept behind it, and his press on the first brings the second at the foot of his chat."""
    a, b = separate(w); w.says('Two posts are set up.')
    assert w.read()['queue'] == {'sets': {}}
    assert drawn(w.read()) == [('card', a, 'pending')], 'one card waits on his screen; the second is kept behind it'
    assert w.waiting() == [a, b], 'kept, never lost'
    assert w.press(a)['ok']
    got = w.read()
    assert drawn(got) == [('card', a, 'approved'), ('card', b, 'pending')], 'the first stays, pressed; the second now waits'
    assert rows(got)[-1] == ('card', b, 'pending'), 'at the foot of his chat'


def test_one_call_of_different_acts_is_one_card_with_a_tab_each(w):
    "The same post for three networks, raised in ONE call: one card, a tab each named by where it goes, each tab pressed by itself."
    ids = a_set(w); w.says('Three posts are set up.')
    got = w.read(); [tabs] = got['queue']['sets'].values()
    assert [(t['rid'], t['name'], t['done']) for t in tabs] == [(ids[0], 'LinkedIn', False), (ids[1], 'X', False), (ids[2], 'Bluesky', False)], tabs
    assert drawn(got) == [('card', ids[0], 'pending')], 'ONE card'
    named = {r['ReviewId']: r.get('Tab') for r in c.get(f'/api/tasks/{w.tid}', headers=OWNER).json()['reviews']}
    assert [named[i] for i in ids] == ['LinkedIn', 'X', 'Bluesky'], 'each row tells the page its tab'


def test_one_call_of_one_act_to_many_is_one_list_card_never_tabs_and_one_press_does_them_all(w):
    "A bulk act: one list card, no tabs; his one press does every row, the run's progress kept on the card, a row he left out never done."
    ids = a_list(w); w.says('Three tips are on one card.')
    got = w.read()
    assert got['queue']['sets'] == {} and drawn(got) == [('card', ids[0], 'pending')]
    named = {r['ReviewId']: r.get('Tab') for r in c.get(f'/api/tasks/{w.tid}', headers=OWNER).json()['reviews']}
    assert not any(named.get(i) for i in ids), 'a list card has no tabs'
    st = w.run(w.s.get_review(ids[0])['Batch'], skip=[ids[1]])
    assert (st['state'], st['total'], st['done'], st['left'], st['failed']) == ('finished', 3, 2, 1, 0), st
    assert w.net.posted == ['Ledger portal tip 1.', 'Ledger portal tip 3.'] and len(w.woken) == 1, 'each as shown; no call waits at it, so its agent hears the whole run once'
    assert [r[:2] for r in drawn(w.read())] == [('card', ids[0])] and not w.waiting(), 'the card stays where it stood, done'


# ── "THINGS ON CHAT DON'T GO AWAY" / "CARDS NEVER JUST DISAPPEAR" ────────────────────────────────────────────────────────────────────────

def test_nothing_drawn_in_the_chat_goes_whatever_he_presses_and_whatever_is_said_after(w, cards):
    """Every read through a timeline - a no, the agent's later words, a yes, more words, his own line, the turn it starts - holds every row and
    every card the read before it held (World.read checks each one), and nothing of the agent's under a card that still waits - its agent
    speaks again once nothing waits on his press (an action card holds it at the call until then)."""
    w.read()
    assert w.press(cards[0], 'reject')['ok']; w.read()
    if not w.waiting(): w.says('Noted.'); w.read()
    for rid in w.waiting()[:1]: w.press(rid); w.read()
    if not w.waiting(): w.says('That is done.'); w.read()
    w.types('Hold the rest - what is on my calendar?', 'l-cal'); w.read()
    w.says('Nothing today.'); w.read()
    assert cards[0] in {r[1] for r in drawn(w.read())}, 'the card he said no to is still in the chat'


def test_a_pressed_card_stays_where_it_stood_saying_what_came_of_it(w):
    "Approved or failed: the card is still in the read, in its place, with what his press did."
    a = w.post(); w.says('The post is set up.')
    before = rows(w.read())
    assert w.press(a)['ok']
    after = rows(w.read())
    assert [r[:2] for r in after] == [r[:2] for r in before] and ('card', a, 'approved') in after, 'the same rows, the card now saying it went'
    w.says('One more.'); b = w.post(text='A second post.'); w.read()
    w.net.fail = True
    assert not w.press(b)['ok']
    assert b in {r[1] for r in drawn(w.read())} and w.s.get_review(b)['ActError'], 'a failed press stays on its card, with why'


def test_a_tab_he_pressed_is_still_a_tab_of_the_same_card_with_what_came_of_it(w):
    """He approved one tab of a card and it "disappeared" - the card had slid on. The server's half: the pressed item is still a tab of the same
    card, settled, crossed where he said no; the card's one row stays where it stood and waits while any tab does. (That the card then moves on
    to the next tab that waits - the owner's written OK, 2026-11-29 - is the page's own state: website/test/cardLine.test.mjs pins
    cardLine.moveOn.)"""
    ids = a_set(w); w.says('Three posts are set up.')
    before = rows(w.read())
    assert w.press(ids[1], 'reject')['ok'] and w.press(ids[0])['ok']
    got = w.read(); [tabs] = got['queue']['sets'].values()
    assert [(t['name'], t['done'], bool(t.get('no'))) for t in tabs] == [('LinkedIn', True, False), ('X', True, True), ('Bluesky', False, False)], tabs
    assert rows(got) == before, 'the one card where it stood, still waiting: one tab does'
    assert w.net.posted == ['The ledger portal is live (linkedin).']
    w.press(ids[2], 'reject')
    got = w.read()
    assert [r[:2] for r in drawn(got)] == [('card', ids[0])] and drawn(got)[0][2] != 'pending' and len(next(iter(got['queue']['sets'].values()))) == 3


# ── "NO TEXT AFTER AN APPROVAL CARD UNTIL IT IS DENIED OR APPROVED" ──────────────────────────────────────────────────────────────────────

def test_a_card_is_drawn_once_where_its_turn_raised_it_and_never_moves_after(w):
    """The owner, 2026-12-01: "just cards should show where the agent needs the user" - "card is not hard coded at bottom, it's where the agent
    needs you". A card raised during a turn is drawn at once, while the turn works, after what the turn said before raising it; what the agent
    says after his press goes under it, in the same turn. From then on its place in the read never changes: not at his press, not at the
    turn's end, not at what is said once it is settled."""
    from taskuary import chatlog
    w.read()
    chatlog.put(w.s, w.tid, 'turn', 't:9', {'started': 2e9}, state='working')
    chatlog.step(w.s, w.tid, 'run1', 'm-1', {'k': 'said', 'text': 'Setting the post up.'})
    a = w.post()
    with mock.patch.object(general, 'working', return_value=True): got = w.read()
    turn = next(x for x in got['items'] if x['id'] == 't:9')
    assert rows(got)[-1] == ('card', a, 'pending') and got['working'], 'while its turn works: drawn at once, and the chat says the agent is at work'
    assert [(k['review'], k['after']) for k in turn['cards']] == [(a, 's:run1:m-1')], 'after what the turn said before raising it'
    place = [r[:2] for r in rows(got)]
    w.press(a)
    chatlog.step(w.s, w.tid, 'run1', 'm-2', {'k': 'said', 'text': 'It is posted.'})
    with mock.patch.object(general, 'working', return_value=True): got = w.read()
    turn = next(x for x in got['items'] if x['id'] == 't:9')
    assert [r[:2] for r in rows(got)] == place and [k['after'] for k in turn['cards']] == ['s:run1:m-1'], 'his press: the same place'
    assert [st['text'] for st in turn['steps']] == ['Setting the post up.', 'It is posted.'], 'what it said after his press is under the card, in its turn'
    chatlog.update(w.s, w.tid, 't:9', state='done')
    got = w.read(); turn = next(x for x in got['items'] if x['id'] == 't:9')
    assert [r[:2] for r in rows(got)] == place and [k['after'] for k in turn['cards']] == ['s:run1:m-1'], 'its turn ended: the same place'
    assert [r[:2] for r in rows(w.read())] == place, 'a refresh: the same place'
    w.says('Anything else?')
    assert [r[:2] for r in rows(w.read())][:len(place)] == place, 'and what is said once it is settled goes under it'


def test_what_can_still_arrive_while_a_card_waits_goes_under_it_and_the_card_never_moves(w, cards):
    """Nothing wakes the agent while a card waits (the tests under "a click on a card ..."), so nothing of its own comes after the card. What
    can still arrive - a note of Taskuary's - is drawn where it came, under the card; the card is never set down anywhere else (the owner,
    2026-12-01: "dont' hide things from the user, don't do gymnastics"). Settled, it stays where it stood and what comes later goes under it."""
    from taskuary import chatlog
    front = cards[0]
    got = rows(w.read()); at = next(i for i, r in enumerate(got) if r[:2] == ('card', front))
    chatlog.put(w.s, w.tid, 'note', 'n-1', {'text': 'Taskuary checked the connection.'})
    got = rows(w.read())
    assert got[at] == ('card', front, 'pending') and got.index(('note', 'n-1')) > at, f'the note under the card, the card where it stood: {got}'
    while w.waiting(): w.press(w.waiting()[0], 'reject'); w.read()
    w.says('All turned down.')
    got = rows(w.read())
    assert got[at][:2] == ('card', front) and got[at][2] != 'pending' and got.index(('note', 'n-1')) > at and got[-1][0] == 'turn', f'settled: it stays, and later words go under it: {got}'
    assert rows(w.read()) == got, 'the same on the next read - a refresh, the phone'


def test_only_his_own_line_comes_after_a_waiting_card_and_the_card_never_crosses_it(w):
    "His line ends what is above it: a card raised before it stays above it, the turn his line starts is under the line."
    a = w.post(); w.says('The post is set up.'); w.read()
    w.types('Leave the post for now - what is on my calendar?', 'l-cal')
    w.says('Nothing today.')
    got = rows(w.read())
    line, card = got.index(('line', 'l-cal')), next(i for i, r in enumerate(got) if r[:2] == ('card', a))
    assert card < line and got[-1][0] == 'turn', got


# ── "A CLICK ON A CARD ONLY WAKES AN AGENT IF THERE IS AN ERROR OR IF THE AGENT HAS TO DO SOMETHING NEXT" ────────────────────────────────

def test_a_no_never_wakes_the_agent_and_is_told_as_his_own_with_its_next_turn(w, cards):
    """His live app: Dismiss on X, then on Reddit - each woke the agent, which wrote under the card still waiting. His no wakes nobody - with
    cards still waiting or with none - and each is told as his own (locked rule 2) with the agent's next turn."""
    w.read()
    for n in range(len(cards)):
        assert w.press(w.waiting()[0], 'reject')['ok']
        assert w.woken == [], f'his no number {n + 1} woke the agent'
        w.read()
    assert w.told().count('he turned it down') == len(cards)


def test_a_yes_on_a_card_no_call_waits_at_wakes_its_agent_once_and_never_under_a_card_that_waits(w):
    """The owner, 2026-12-09: a press is its call's answer; where that call is gone the agent is woken once with what came of it - a step it named
    after the press or none. Through cards one after another: no turn is started while a card of the task still waits, the one queued behind
    it among them (the owner's written OK, 2026-12-02: "Only one action card waits on screen. The second is kept (never lost) and appears at
    the bottom the moment the first is pressed or dismissed"); what came of the press is the task's event, heard by the turn the last starts."""
    quiet = w.post(); w.says('The post is set up.')
    assert w.press(quiet)['ok'] and len(w.woken) == 1, 'no call waits at it: its agent hears what came of it, once'
    w.told_now(); w.woken.clear()
    step, last = w.post(text='A second post.', then='reply to Gail that it is posted'), w.post(text='A third post.')
    w.says('Two more.')
    assert last in cardqueue.queued(w.s, w.tid), 'the third is kept behind the second, not on his screen'
    assert w.press(step)['ok'] and w.woken == [], 'a card still waits behind it: nothing of the agent comes after a waiting card'
    assert cardqueue.queued(w.s, w.tid) == set() and w.waiting() == [last], 'his press brings the one kept behind it'
    assert w.press(last)['ok'] and len(w.woken) == 1, 'nothing waits now: one turn'
    told = w.told()
    assert f'rv{step}' in told and f'rv{last}' in told, f'the one wake carries what came of both: {told}'
    assert w.net.posted == ['The ledger portal is live.', 'A second post.', 'A third post.']


def test_a_press_that_fails_wakes_the_agent_once(w):
    a = w.post(); w.says('The post is set up.')
    w.net.fail = True
    assert not w.press(a)['ok'] and len(w.woken) == 1 and 'failed' in w.told()


def test_a_card_with_tabs_is_one_card_for_waking_heard_once_when_every_tab_is_settled(w):
    """The owner's written OK, 2026-11-29: "it should not wake agent when you hit post on one card, because it's the same as the regular rule that
    it's one action card that you do not move on until all 3 are either posted or errored or dismissed." A tab posted on the card or dismissed
    wakes nobody while another waits; once the last is settled the agent, no call of it waiting at the card, is woken once with what came of
    the tabs he pressed - went or failed alike (the owner, 2026-12-09) - and a set he dismissed whole wakes nobody."""
    ids = a_set(w); w.says('Three posts are set up.')
    assert w.press(ids[1], 'reject')['ok'] and w.press(ids[2], 'reject')['ok'] and w.woken == [], 'his no on a tab wakes nobody'
    w.net.fail = True
    assert not w.press(ids[0])['ok'] and len(w.woken) == 1, 'every tab settled: woken once, for the one that failed'
    w.net.fail = False
    told = w.told()
    assert 'failed' in told and told.count('he turned it down') == 2, told
    more = w.one_call([{'network': n, 'text': f'The ledger portal has a new export ({n}).'} for n in NETS]); w.says('Three more.'); w.woken.clear()
    w.told_now()
    assert w.press(more[0])['ok'] and w.woken == [], 'a tab posted while two wait'
    assert w.press(more[1], 'reject')['ok'] and w.woken == []
    assert w.press(more[2], 'reject')['ok'] and len(w.woken) == 1, 'every tab settled: woken once, with the one that went'
    last = w.one_call([{'network': n, 'text': f'The ledger portal has a new import ({n}).'} for n in NETS]); w.says('Three more.'); w.told_now(); w.woken.clear()
    assert all(w.press(r, 'reject')['ok'] for r in last) and w.woken == [], 'a set he dismissed whole wakes nobody'


def test_an_act_that_needs_the_agent_after_his_press_is_its_own_card_queued_behind_the_set_never_a_tab(w):
    """The owner's written OK, 2026-12-04: "logic is more general. If it needs agent to be triggered after you hit post then it has to be
    separate" - and before it: "If you can post from the card through the connection card you can combine them. If through browser it should do
    it one at a time as separate cards". One call for LinkedIn, Reddit (not connected: through the browser) and Bluesky: LinkedIn and Bluesky
    are ONE card with a tab each; Reddit is its own card, kept behind it, the agent told exactly that. Settled, the set never comes back; his
    press on Reddit's card hands it to the agent at once, once."""
    out = w.agent('propose', kind='post', items=[{'network': n, 'text': f'The ledger portal is live ({n}).'} for n in ('linkedin', 'reddit', 'bluesky')])
    assert len(out['results']) == 3 and all(x.get('not_done') for x in out['results']), f'answered with each card it raised, none of them done: {out}'
    tabs_of = lambda got: [[t['name'] for t in ts] for ts in got['queue']['sets'].values()]
    s = [r['ReviewId'] for r in w.s._rows('SELECT ReviewId FROM review WHERE TaskId=? AND Batch IS NOT NULL ORDER BY ReviewId', (w.tid,))]
    rd = next(r for r in w.waiting() if r not in s)
    assert rd > max(s) and w.s.get_review(rd)['Batch'] is None, 'its own card, filed after the set'
    w.says('Three posts are set up.')
    got = w.read()
    assert tabs_of(got) == [['LinkedIn', 'Bluesky']] and drawn(got) == [('card', s[0], 'pending')], 'the set is one card; Reddit is kept behind it'
    assert w.press(s[0])['ok'] and w.press(s[1], 'reject')['ok'] and w.woken == []
    got = w.read()
    assert rows(got)[-1] == ('card', rd, 'pending') and tabs_of(got) == [['LinkedIn', 'Bluesky']], 'Reddit at the foot, alone'
    with w.wakes(): out = c.post(f'/api/reviews/{rd}/via-browser', headers=OWNER, json={'final_text': 'Reddit: the ledger portal is live.'}).json()
    assert out['ok'] and len(w.woken) == 1 and 'Reddit: the ledger portal is live.' in w.woken[0], ('handed at once, once', w.woken)
    cardqueue.done(w.s, w.tid, 'posted at https://social.example/alex/posts/1'); w.says('Posted on Reddit.')
    assert w.waiting() == [] and len(w.woken) == 1, 'nothing comes back: a settled card is over'


def test_a_press_handed_to_no_agent_never_reads_handed_it_says_why_on_its_card_and_nothing_else_is_raised(w):
    """The owner, 2026-12-02: "If handing to agent then it should hand to agent. Never leave user hanging..". After his press exactly one is
    true: it works on the card, it is done, or the agent has it. Where no agent could take it, its card says so with the way past it."""
    rd = w.post(network='reddit'); w.says('The post is set up.')
    with mock.patch.object(general, 'to_agent', lambda *a, **k: ''):
        out = c.post(f'/api/reviews/{rd}/via-browser', headers=OWNER, json={'final_text': 'Reddit: the ledger portal is live.'}).json()
    r = w.s.get_review(rd)
    assert out['ok'] and r['Status'] == 'superseded' and 'no agent could take it' in r['ActError'], r
    assert w.waiting() == [], 'nothing else stands up in its place'


def test_nothing_of_taskuarys_own_wakes_the_agent_while_a_card_waits(w):
    "Not a turn's end, not a check-back come due: with a card waiting for his press the agent rests until he has approved or denied it."
    a = w.post(); w.says('The post is set up.')
    checkback.set_check(w.s, w.tid, f'{datetime.now() + timedelta(minutes=1):%Y-%m-%d %H:%M:%S}', 'whether the post got replies')
    fired, later = [], datetime.now() + timedelta(hours=2)
    with w.wakes():
        assert checkback.due(w.s, later, spawn=lambda fn, *args: fired.append(args)) == 0 and fired == [] and w.woken == []
        assert c.post(f'/api/reviews/{a}/decide', headers=OWNER, json={'verb': 'reject'}).json()['ok'] and w.woken == []
        assert checkback.due(w.s, later, spawn=lambda fn, *args: fired.append(args)) == 1 and len(fired) == 1, 'pressed: it is due now, once'


# ── "NOTHING COMES BACK AUTOMATICALLY" ───────────────────────────────────────────────────────────────────────────────────────────────────

def test_a_card_the_chat_moved_past_is_never_lit_or_posted_again_and_what_still_applies_is_a_new_card_at_the_foot(w, cards):
    """His live app: his line asked for a routine change, then a new post; the turn raised its own card - and at its end Taskuary raised the OLD
    post again beside it. The owner, 2026-11-30: "it's not reposted. You can never even relight an action card once we are past it by next
    turn.." ... "it can come back again on bottom not on top??? it's a f... chat" ... "Please make sure this never ever changes". Once the
    chat moves past a card - his line, his answer, the agent's question, the next turn, a restart - it is over: greyed where it stood, on no
    road lit or posted again. What still applies is the agent's own new card, at the foot."""
    from taskuary.store import SQLiteStore
    w.read()
    w.types('First something else - then we redo these.', 'l-redo')
    assert all(proposals.passed(w.s.get_review(r)) for r in cards), 'his line greys what waited'
    new = w.post(text='Something else entirely.')
    w.says('That is set up.')
    assert w.waiting() == [new], f'an old card came back by itself: {w.waiting()}'
    assert "'state': 'set_aside'" in '\n'.join(map(str, cardqueue.cards(w.s, w.tid))), 'and its agent is told the truth of it'
    for r in cards:                                  # ...no road of the database's lights it again (the store refuses the write)
        with pytest.raises(Exception): w.s._exec("UPDATE review SET Status='pending' WHERE ReviewId=?", (r,))
    again = SQLiteStore(w.s.cx.execute('PRAGMA database_list').fetchone()[2])          # ...a restart reads it as it stood
    assert all(proposals.passed(again.get_review(r)) for r in cards)
    w.press(new)
    old = w.post(text=json.loads(w.s.get_review(cards[0])['DraftText']).get('text') or 'The ledger portal is live.')
    got = rows(w.read())
    assert old not in cards and got[-1] == ('card', old, 'pending'), f'the same words are a new card, at the foot: {got}'
    assert all(r[2] != 'pending' for r in got if r[0] == 'card' and r[1] in cards), 'the old ones stay greyed above'


# ── A STEP HANDED TO HIM ON A PAGE IS A CARD LIKE ANY OTHER: HIS LINE MOVES PAST IT (rules 4 and 10) ────────────────────────────────────────

def test_his_line_over_a_step_handed_to_him_on_a_page_sets_it_aside_and_is_the_held_calls_answer_once():
    """Task 1514's shape, 2026-12-02: the agent's hand_over call was held at its page step; he typed a line instead. The step was the one kind
    his line never set aside, so the card stood, the call never let go, and his line - taken as that call's answer - reached nobody. His line
    moves the chat past it as past every card: set aside where it stood (never his no), the step's request closed, the held call answered
    with his words once, nothing left on him, the turn at work."""
    import time
    from types import SimpleNamespace
    from taskuary import agenttools, browserview, pagestep, presswait
    from taskuary.store import MemoryStore
    from taskuary.testing import Factory
    s = MemoryStore(); tid = Factory(s).task('Renew the domain')
    sess = SimpleNamespace(sid='run1', alive=True, busy=True, task_id=tid, store=s, send_prompt=lambda *a, **k: None)
    with mock.patch.dict('taskuary.terminal.SESSIONS', {'run1': sess}, clear=True), \
            mock.patch.object(browserview, 'state', return_value={'open': True, 'url': 'https://registrar.example/renew'}):
        req = browserview.your_turn(s, tid, 'run1', 'sign in to see your domain', watch=None)
        pagestep.sync(s, tid)
        step = pagestep.card_of(s, tid, req)['ReviewId']
        got = {}
        th = threading.Thread(target=lambda: got.update(said=agenttools.wait_for(s, tid, [step])), daemon=True); th.start()
        end = time.time() + 5
        while time.time() < end and not presswait.holding(step): time.sleep(.02)
        assert general.needs_him(s, tid), 'the step is on him while it waits'
        started = []
        with mock.patch.object(general, '_start_behind', lambda *a, **k: started.append(a)), mock.patch.object(general, '_start_line', lambda *a, **k: started.append(a)):
            out = general.take_line(s, tid, 'Skip the sign-in - just tell me when it expires.', wait=False)
        th.join(10)
        assert not th.is_alive(), 'the held call is let go'
        rv = s.get_review(step)
        assert (rv['Status'], rv['DecideNote']) == ('superseded', proposals.SET_ASIDE), 'set aside where it stood - never his no'
        assert req not in [r['RequestId'] for r in ws.open_requests(ws.events(s, tid))], 'its request is closed'
        assert out.get('answered') and started == [], "his line is the call's answer: no turn or steer of its own"
        assert got['said'].count('Skip the sign-in - just tell me when it expires.') == 1, got['said']
        assert general.needs_him(s, tid) is None and general.working(s, tid), 'nothing left on him; the turn is at work'
