"""THE CARD'S INVARIANTS, AS A STATE MACHINE (docs/plans/fresh-design.md section 3; docs/plans/card-core-verdict.md; the owner, 2026-12-10:
"I need this built once and for all. No more looping."). Not examples: seeded random interleavings of everything that can happen on one task,
driven through the REAL functions on a scratch store - the agent's calls through the door every road reaches (/api/mcp, the ACP permission),
its stream through chatlog.step, his presses and lines through the routes his page uses, mail through the real ingest - and after EVERY step:

    I1 append-only   what the last served read drew is still drawn, in the same order: nothing vanishes or changes places
    I2 one prompt    at most one card waits on his screen, and nothing of the agent's stands after it - only his own line may
    I3 header==chat  the task's header reads needs-him if and only if a waiting card is in the served read (== cardrow.waiting)
    I4 hold==card    every call blocked at a card has exactly that card waiting, its row Held=waits, Body.call the step that raised it and the
                     card served right after that step; every waiting card is pressable
    I7 once          each card executes at most once, with exactly the words on it - or his edit
    I8 restart-equal a restart draws the same chat; the waiting card stays lit, its Held reads gone, and its press executes and wakes once

Plus the live shape the owner saw: after a pressed card the turn says a line, reads, then raises a reply - drawn after its call, Send lit.
Invented people only (CLAUDE.md)."""
import json, random, threading, time

import pytest

import coreworld as W
from coreworld import PAULA, until
from taskuary import acp, cardrow, chatlog, gate, general, outbound, shellgate, taskstate, terminal

pytestmark = [pytest.mark.timeout(180)]
MAIL = {'intent': 'reply_only', 'kind': 'task', 'title': 'Erin asks if Tuesday works'}
OPTS = [{'optionId': 'y', 'kind': 'allow_once'}, {'optionId': 'n', 'kind': 'reject_once'}]
WAITS, AGENTS, STEPS, SEEDS = ('pending', 'offer'), ('card', 'step', 'said'), 25, 20      # AGENTS: what is the agent's in the served read
norm = lambda t: ' '.join(str(t or '').split())


class Machine:
    "One task's world and what the test knows of it: the call held at a card (`held`), calls waiting behind it, each card's words, what executed."
    def __init__(self, r, mp, seed=0):
        self.r, self.s, self.rng, self.n, self.bad, self.last = r, r.s, random.Random(seed), 0, [], []
        self.held, self.behind, self.cards, self.execs, self.fail, self.restarts, self.log = None, [], {}, [], [False], 0, []
        r.snap = lambda label: None                                    # ...the invariants here are this file's own, read after every step
        def far(*a, **k):
            if self.fail[0]: raise RuntimeError('the far side refused it: the account is closed')
            self.execs.append(next((x for x in reversed(a) if isinstance(x, str) and 'Note ' in x), k.get('body') or str(a)))
            return {'channel': 'email', 'to': k.get('to') or [PAULA], 'cc': []}
        mp.setattr(outbound, 'send_out', far); mp.setattr(outbound, 'reply_to_message', far); mp.setattr(shellgate, 'trusted', lambda *a, **k: '')
        r.arrive(MAIL, body='Are you free Tuesday at 3?'); self.tid = r.tid; self.sync()

    # ── what is read ──
    def served(self) -> dict:
        getattr(chatlog, 'settled', lambda n: None)(3)
        return chatlog.serve(self.s, self.tid, 'everything', 'x')
    def flat(self) -> list: return [(k, i, st) for k, i, _, st in W.flat(self.served()) if i]
    def header(self) -> dict: return taskstate.status(self.s, self.s.get_task(self.tid))
    def pending(self) -> list: return [x['ReviewId'] for x in self.s._rows("SELECT ReviewId FROM review WHERE TaskId=? AND Status='pending' ORDER BY ReviewId", (self.tid,))]
    def lit(self):
        "The review id of the card that waits in the served read (None: none)."
        w = [i for k, i, st in self.flat() if k == 'card' and st in WAITS]
        return int(w[-1][2:]) if w and w[-1][2:].isdigit() else None
    def say(self, rule, why):
        if not any(b.startswith(rule) for b in self.bad): self.bad.append(f'{rule}: {why} [after {" > ".join(self.log[-6:])}]')

    def sync(self):
        "Until what the last step started has begun: a turn Taskuary started is taken (its prompt), a call that was answered is read."
        end, quiet = time.time() + 5, time.time() + .12
        while self.r.cur is None and time.time() < min(end, quiet) and self.r.dir.turns.empty():
            if self.header().get('working'): quiet = time.time() + .05
            time.sleep(.02)
        if self.r.cur is None and not self.r.dir.turns.empty(): self.r.at_work()
        for c in [self.held, *self.behind]:
            if c and not c['t'].is_alive(): self.over(c)
    def over(self, c):
        "A call that has its answer: its step reads completed, as its road reports it."
        if c is self.held: self.held = None
        if c in self.behind: self.behind.remove(c)
        if self.r.cur is not None: chatlog.step(self.s, self.tid, c['sid'], c['ref'], c['step'], state='completed')

    # ── the agent ──
    def call(self, name, go, raises=True) -> dict:
        "One call of the turn at work, as its road makes it: its step told first, then the call on a thread of its own - it may wait at a card."
        self.n += 1
        c = {'sid': self.r.sid() or 'sid1', 'ref': f'call-{self.n}', 'step': {'k': 'tool', 'name': name, 'what': f'{name} {self.n}'}, 'out': {}, 'rid': None, 'n': self.n}
        was = set(self.pending())
        if raises or not self.lit(): chatlog.step(self.s, self.tid, c['sid'], c['ref'], c['step'], state='in_progress')
        c['t'] = threading.Thread(target=lambda: c['out'].update(said=go()), daemon=True); c['t'].start()
        if raises:
            until(lambda: set(self.pending()) - was or not c['t'].is_alive(), 5)
            c['rid'] = next(iter(sorted(set(self.pending()) - was)), None)
            if c['rid'] and c['t'].is_alive(): until(lambda: cardrow.holding(self.s, self.tid, c['rid']), .5)
        return c
    def says(self): self.n += 1; chatlog.step(self.s, self.tid, self.r.sid() or 'sid1', f'm-{self.n}', {'k': 'said', 'text': f'Word {self.n}: looking at the launch thread.'})
    def reads(self): c = self.call('my_task', lambda: self.r.tool('my_task'), raises=False); c['t'].join(5); self.over(c)
    def letter(self, reply=False):
        words = f'Note {self.n + 1}: the launch moved to Friday.'
        go = (lambda: self.r.tool('propose_reply', text=words)) if reply else (lambda: self.r.tool('propose', kind='email', to=[PAULA], subject='Launch moved', text=words))
        self.held = self.call('propose', go); self.cards[self.held['rid']] = {'kind': 'letter', 'n': self.held['n'], 'agent': True}
    def asks(self):
        self.held = self.call('ask_owner', lambda: self.r.tool('ask_owner', question='Which day suits you?', choices=['Thursday', 'Friday']))
        self.cards[self.held['rid']] = {'kind': 'question', 'n': self.held['n'], 'agent': True}
    def shell(self):
        "The CLI's own command, held at its permission (gate.answerer): the card is his yes for it."
        def go():
            x = gate.answerer({'store': self.s, 'task_id': self.tid, 'cwd': '/work/ledger', 'sid': self.r.sid()})(
                {'toolCall': {'toolCallId': f'call-{self.n}', 'kind': 'execute', 'rawInput': {'command': 'git push origin main'}}, 'options': OPTS})
            return x.run(lambda: False) if isinstance(x, acp.Later) else x
        self.held = self.call('Bash', go); self.cards[self.held['rid']] = {'kind': 'shell', 'n': self.held['n'], 'agent': True}
    def second(self):
        "A call made while a card waits: it waits at its own call (rule 3)."
        c = self.call('my_task', lambda: self.r.tool('my_task'), raises=False)
        if until(lambda: not c['t'].is_alive(), .2): self.say('I2', f'a call made while card rv{self.lit()} waits was answered at once, not held at its own call: {str(c["out"])[:160]}')
        self.behind.append(c)
    def ends(self):
        self.n += 1; self.r.cur['out'].put(f'Word {self.n}: that is all for now.'); self.r.cur = None
        until(lambda: not self.header().get('working') or not self.r.dir.turns.empty(), 5)

    # ── the owner, and the world ──
    def standing(self):
        "A card no call raised - a mail's reply, as triage files it."
        self.n += 1
        rid = self.s.add_review({'TaskId': self.tid, 'Kind': 'slot', 'Status': 'pending', 'Origin': 'triage', 'DraftText': f'Note {self.n}: live Monday. Alex',
                                 'Deliver': json.dumps({'channel': 'email', 'to': ['erin@northwind.example'], 'subject': 'Portal'})})
        self.cards[rid] = {'kind': 'letter', 'n': self.n, 'agent': False}
    def press(self, rid, how='approve') -> dict:
        "His press on card `rid` as his page sends it: approve, edit (his words), dismiss, fail (the far side refuses)."
        row, cd = self.s.get_review(rid), self.cards.setdefault(rid, {'kind': 'letter', 'n': 0, 'agent': False})
        body = {'verb': 'reject' if how == 'dismiss' else 'approve'}
        if body['verb'] == 'approve' and row['Kind'] == 'action': body['shown'] = json.loads(row['DraftText'])
        elif body['verb'] == 'approve': body['final_text'] = f"Note {cd['n']} as he edited it." if how == 'edit' else row['DraftText']
        if body['verb'] == 'approve' and row['Status'] == 'pending' and how != 'fail': cd.setdefault('went', body.get('final_text'))
        self.fail[0] = how == 'fail'
        try: out = self.r.c.post(f'/api/reviews/{rid}/decide', json=body)
        finally: self.fail[0] = False
        if how == 'fail' and rid in self.pending(): self.r.c.post(f'/api/reviews/{rid}/decide', json={'verb': 'reject'})      # ...it stayed on its card: his no ends it
        for c in [x for x in [self.held, *self.behind] if x]: until(lambda: not c['t'].is_alive(), 5 if rid not in self.pending() else .3)
        return out.json() if out.status_code < 300 else {'ok': False, 'refused': out.status_code}
    def line(self):
        self.n += 1; self.r.type(f'Line {self.n}: hold on, one more thing.')
        for c in [x for x in [self.held, *self.behind] if x]: until(lambda: not c['t'].is_alive(), 3)
    def arrival(self): self.n += 1; self.r.arrive({**MAIL, 'refines': False}, body=f'Mail {self.n}: and can you book the room?')
    def restart(self):
        "The process dies and starts again: every thread that waited is gone, the store stands (cardrow.reboot); then, half the time, he presses the card."
        from taskuary import acpcoding, presswait
        from taskuary.workerstate import STOP
        self.restarts += 1
        before, rid, lit = self.flat(), self.lit(), [x for x in [self.held, *self.behind] if x]
        was = self.held and self.held['rid'] == rid and self.held['t'].is_alive()
        STOP.set()
        try:
            for c in lit: c['t'].join(5)
        finally: STOP.clear()
        for name in ('_HELD', '_W'):
            if (d := getattr(presswait, name, None)) is not None:
                with presswait._LOCK: d.clear()
        for t in [t for t in list(terminal.SESSIONS.values()) if getattr(t, 'task_id', None) == self.tid]: terminal.SESSIONS.pop(t.sid, None); t.alive = False
        general.IDLED.clear(); acpcoding.IDLED.clear(); getattr(general, 'answered', lambda *a, **k: None)(self.tid, every=True)
        self.held, self.behind, self.r.cur = None, [], None
        cardrow.reboot(self.s); getattr(general, 'keep_cut_turns', lambda s: None)(self.s)
        keep = lambda f: [x for x in f if x[0] in ('card', 'step', 'line', 'arrival')]
        if keep(self.flat()) != keep(before): self.say('I8', f'the chat differs after a restart: {keep(before)[-4:]} -> {keep(self.flat())[-4:]}')
        if rid and self.lit() != rid: self.say('I8', f'the card rv{rid} that waited is not lit after a restart (lit: {self.lit()})')
        if rid and was and cardrow.held(self.s, self.tid, rid) != cardrow.GONE: self.say('I8', f'after a restart the row of rv{rid} reads Held={cardrow.held(self.s, self.tid, rid)!r}, not gone')
        if rid and was and self.cards[rid]['kind'] == 'letter' and self.pending() == [rid] and self.rng.random() < .6:      # ...no other card kept behind it: its press owes the one wake
            n, k = self.r.dir.n, len(self.execs); self.log.append('press-after-restart')
            out = self.press(rid)
            if not out.get('ok') or len(self.execs) != k + 1: self.say('I8', f'a press after a restart did not execute rv{rid}: {str(out)[:160]}')
            until(lambda: self.r.dir.n > n, 5); until(lambda: self.r.dir.n > n + 1, .3)
            if self.r.dir.n != n + 1: self.say('I8', f'a press after a restart woke the agent {self.r.dir.n - n} times, not once')

    # ── one random legal move ──
    def moves(self) -> list:
        live, lit, busy = self.r.cur is not None, self.lit(), bool(self.held or self.behind)
        m = [('line', self.line, 2), ('arrival', self.arrival, 1)]
        if self.restarts < 2: m.append(('restart', self.restart, 2 if lit else 1))
        if not live or self.held: m.append(('standing card', self.standing, 2))
        if live and not lit and not busy and not self.pending():
            m += [('says', self.says, 3), ('reads', self.reads, 2), ('propose', self.letter, 5), ('ask_owner', self.asks, 2), ('shell', self.shell, 2), ('turn end', self.ends, 2)]
        if live and lit and len(self.behind) < 2: m.append(('second call', self.second, 2))
        if lit:
            edits = self.cards.get(lit, {}).get('kind') == 'letter'
            m.append(('dismiss', lambda: self.pressed(lit, 'dismiss'), 2))
            # ...a command whose CLI is gone (a restart) has nothing here to run it: his yes on it is not this file's to judge
            if self.cards.get(lit, {}).get('kind') != 'shell' or self.held: m += [('approve', lambda: self.pressed(lit, 'approve'), 5), ('twice', lambda: self.twice(lit), 2)]
            if edits: m += [('edit', lambda: self.pressed(lit, 'edit'), 3), ('act fails', lambda: self.press(lit, 'fail'), 2)]
        if (old := [r for r, c in self.cards.items() if r and r not in self.pending() and c['kind'] == 'letter']): m.append(('stale press', lambda: self.stale(old), 1))
        return m
    def pressed(self, rid, how):
        out = self.press(rid, how)
        if not out.get('ok'): self.say('I4', f'the waiting card rv{rid} was not pressable ({how}): {str(out)[:200]}')
    def twice(self, rid): self.pressed(rid, 'approve'); self.press(rid, 'approve')
    def stale(self, old): self.press(self.rng.choice(old), 'approve')
    def step(self):
        m = self.moves(); name, go, _ = self.rng.choices(m, weights=[w for *_, w in m])[0]
        self.log.append(name); go(); self.sync(); self.check()

    # ── the invariants, after every step ──
    def check(self):
        f, s, tid = self.flat(), self.s, self.tid
        ids, was = [i for _, i, _ in f], [i for _, i, _ in self.last]
        if len(set(ids)) != len(ids): self.say('I1', f'drawn twice: {sorted({i for i in ids if ids.count(i) > 1})}')
        if (gone := [i for i in was if i not in ids]): self.say('I1', f'gone from the served read: {gone[:4]}')
        elif [i for i in ids if i in set(was)] != was: self.say('I1', 'rows changed places')
        self.last = f
        w = [n for n, (k, _, st) in enumerate(f) if k == 'card' and st in WAITS]
        if len(w) > 1: self.say('I2', f'{len(w)} cards wait at once: {[f[n][1] for n in w]}')
        if w and (under := [(k, i) for k, i, _ in f[w[0] + 1:] if k in AGENTS]): self.say('I2', f'under the waiting card {f[w[0]][1]}: {under[:4]}')
        h, row = self.header(), cardrow.waiting(s, tid)
        if not (bool(h.get('on_you')) == bool(w) == (row is not None)):
            self.say('I3', f"header on_you={h.get('on_you')} ({h.get('key')}), a waiting card in the served read={bool(w)}, cardrow.waiting={row and row['Key']}")
        if (c := self.held) and c['t'].is_alive():
            rid = c['rid']; r = cardrow.row(s, tid, rid) if rid else None
            body = json.loads((r or {}).get('Body') or '{}'); at = body.get('call')
            if not rid or self.lit() != rid: self.say('I4', f"the call held at rv{rid} ({c['step']['name']}) has no waiting card in the served read (lit: {self.lit()})")
            elif not cardrow.holding(s, tid, rid): self.say('I4', f"a call waits at rv{rid} and its row reads Held={r.get('Held')!r}, not waits")
            elif not at or not (st := chatlog.get(s, tid, at)) or s._one('SELECT Parent FROM chatlog WHERE TaskId=? AND Key=?', (tid, at))['Parent'] != r['Parent']:
                self.say('I4', f"the row of rv{rid} names no step of its turn as the call that raised it: Body.call={at!r}")
            elif at not in ids or ids.index(r['Key']) != ids.index(at) + 1: self.say('I4', f"rv{rid} is not served right after its call {at}: {ids[-4:]}")
        if w and not ((v := self.view(f[w[0]][1])).get('presses') and v.get('waits')): self.say('I4', f'the waiting card {f[w[0]][1]} is not pressable as served: {v}')
        for rid, cd in self.cards.items():
            ran = [e for e in self.execs if f"Note {cd['n']} " in e + ' ' or f"Note {cd['n']}:" in e]
            if len(ran) > 1: self.say('I7', f'rv{rid} executed {len(ran)} times')
            if ran and norm(ran[0]) != norm(cd.get('went')): self.say('I7', f"rv{rid} went as {norm(ran[0])[:70]!r}, not as shown and pressed {norm(cd.get('went'))[:70]!r}")
    def view(self, key) -> dict: return next((c.get('view') or {} for t in self.served()['items'] for c in [t, *(t.get('cards') or [])] if c['id'] == key), {})


@pytest.mark.parametrize('seed', range(SEEDS))
def test_the_cards_invariants_hold_after_every_step_of_a_random_timeline(seed, tmp_path, monkeypatch):
    with W.world(tmp_path, monkeypatch) as r:
        m = Machine(r, monkeypatch, seed)
        try:
            for _ in range(STEPS): m.step()
        except Exception as e:
            if not m.bad: raise                        # ...a driver's error under a broken invariant is that invariant's; alone it is the test's
            m.bad.append(f'(then the timeline could not go on: {type(e).__name__}: {str(e)[:160]})')
        assert not m.bad, f'seed {seed}: ' + '\n'.join(m.bad) + f'\ntimeline: {" > ".join(m.log)}'


def test_the_live_shape_a_reply_raised_after_a_line_and_a_read_stands_after_its_call_with_send_lit(tmp_path, monkeypatch):
    """The owner's live app, 2026-12-10: a card was pressed; the turn went on - one line, a read, then a reply raised. The card must be served
    after its call's step, that step served raised, the turn waiting, the header on him, Send drawable."""
    with W.world(tmp_path, monkeypatch) as r:
        m = Machine(r, monkeypatch)
        assert r.cur is not None, 'the mail started its agent'
        m.letter(); first = m.held['rid']
        assert first and m.press(first).get('ok') and m.held is None or (m.sync() or m.held is None), 'the first card was pressed and its call answered'
        m.sync(); m.says(); m.reads(); m.letter(reply=True); m.check()
        c = m.held; assert c and c['rid'] and c['t'].is_alive(), f'the reply\'s call waits at its card: {c and c["out"]}'
        turn = m.served()['items'][-1]; key, call = f"r:{c['rid']}", f"s:{c['sid']}:{c['ref']}"
        steps, cards = turn.get('steps') or [], {x['id']: x for x in turn.get('cards') or []}
        assert turn['kind'] == 'turn' and key in cards, f'the reply card is served in its turn: {[x["kind"] for x in m.served()["items"]]}, {list(cards)}'
        card = cards[key]
        assert steps and steps[-1]['id'] == call and card.get('after') == call, f"the card stands after its call's step, the last of the turn: after={card.get('after')!r}, steps={[x['id'] for x in steps][-3:]}"
        assert steps[-1].get('held') == 'raised', f"the step of the call that raised the card is served held='raised': {steps[-1].get('held')!r}"
        assert turn.get('state') == chatlog.WAITS, f"the turn is served waiting: {turn.get('state')!r}"
        assert m.header().get('on_you') and not m.header().get('working'), f'the header reads needs-him: {m.header()}'
        words = (card.get('was') or {}).get('text') or (card.get('row') or {}).get('DraftText') or ''
        assert card['status'] == 'pending' and f"Note {c['n']}:" in words and 'approve' in (card.get('view') or {}).get('presses', []), f'Send is drawable: {card["status"]}, {words[:60]!r}, {card.get("view")}'
        assert cardrow.holding(m.s, m.tid, c['rid']) and json.loads(cardrow.row(m.s, m.tid, c['rid'])['Body']).get('call') == call, 'its row says which call waits at it'
        assert not m.bad, '\n'.join(m.bad)
        k = len(m.execs)
        assert m.press(c['rid']).get('ok') and len(m.execs) == k + 1 and norm(m.execs[-1]) == norm(m.cards[c['rid']]['went']), 'his Send sends exactly what was shown, once'


def test_another_process_opening_the_file_ends_no_wait(tmp_path):
    "A `taskuary` command an agent runs opens the same file under another boot: a call waiting at its card still waits - only the app's own start marks older waits gone."
    from taskuary.store import SQLiteStore
    a = SQLiteStore(str(tmp_path / 'taskuary.db')); tid = a.create_task({'Title': 'Reply to Erin', 'Kind': 'general', 'Status': 'in_progress'}, 't')
    a.cx.execute("INSERT INTO chatlog (TaskId, Key, Kind, State, Held, Boot, Body, At) VALUES (?, 'r:1', 'card', 'pending', ?, ?, '{}', 1)", (tid, cardrow.WAITS, cardrow.BOOT[0])); a.cx.commit()
    was = cardrow.BOOT[0]; cardrow.BOOT[0] = 'another-process'
    try: SQLiteStore(str(tmp_path / 'taskuary.db'))
    finally: cardrow.BOOT[0] = was
    assert a._one("SELECT Held FROM chatlog WHERE Key='r:1'")['Held'] == cardrow.WAITS
