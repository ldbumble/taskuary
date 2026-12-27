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
    I9 no orphan     every card of the line that waits (cardqueue.state) has its chat row from the write that raised it (cardrow.row) - read
                     before the worker is waited for: pending on his screen, or kept behind the one that is

Plus the live shape the owner saw: after a pressed card the turn says a line, reads, then raises a reply - drawn after its call, Send lit.
Invented people only (CLAUDE.md)."""
import json, os, random, threading, time

import pytest

import coreworld as W
from coreworld import PAULA, until
from unittest import mock
from taskuary import acp, browsergate, browserview, bulkcard, cardqueue, cardrow, chatlog, gate, general, linkedin, outbound, shellgate, taskstate, terminal
from taskuary import workerstate as ws

pytestmark = [pytest.mark.timeout(180)]
MAIL = {'intent': 'reply_only', 'kind': 'task', 'title': 'Erin asks if Tuesday works'}
OPTS = [{'optionId': 'y', 'kind': 'allow_once'}, {'optionId': 'n', 'kind': 'reject_once'}]
WAITS, AGENTS, STEPS = ('pending', 'offer'), ('card', 'step', 'said'), 25
SEEDS = int(os.environ.get('TASKUARY_INVARIANT_SEEDS') or 60)      # every push runs a few timelines (tests/QUALITY); the nightly run all 60      # AGENTS: what is the agent's in the served read
norm = lambda t: ' '.join(str(t or '').split())
NETS, BULK = ('linkedin', 'x', 'bluesky'), 100                                 # a set's tabs; how many letters one bulk call carries
PAGE = {'open': True, 'url': 'https://pay.vendor.example/checkout'}
class Killed(BaseException): "The process died under a run's thread (restart): nothing of that thread is written after it."



class Machine:
    "One task's world and what the test knows of it: the call held at a card (`held`), calls waiting behind it, each card's words, what executed."
    def __init__(self, r, mp, seed=0):
        self.r, self.s, self.rng, self.n, self.bad, self.last = r, r.s, random.Random(seed), 0, [], []
        self.held, self.behind, self.cards, self.execs, self.fail, self.restarts, self.log, self.dead, self.bulks = None, [], {}, [], [False], 0, [], set(), 0
        r.snap = lambda label: None                                    # ...the invariants here are this file's own, read after every step
        def far(*a, **k):
            if self.fail[0]: raise RuntimeError('the far side refused it: the account is closed')
            if threading.current_thread().name.startswith('batch-'): time.sleep(.002)        # ...a slow mailbox: a restart lands mid-run
            self.execs.append(next((x for x in reversed(a) if isinstance(x, str) and 'Note ' in x), k.get('body') or str(a)))
            return {'channel': 'email', 'to': k.get('to') or [PAULA], 'cc': []}
        mp.setattr(outbound, 'send_out', far); mp.setattr(outbound, 'reply_to_message', far); mp.setattr(shellgate, 'trusted', lambda *a, **k: '')
        # ...LinkedIn, X and Bluesky connected (a post's press goes through the connection, LinkedIn's HTTP stood in); Reddit not: through the browser
        for k in NETS:
            cn = self.s.get_connector_by_type(k)
            self.s.save_connector({'ConnectorId': cn['ConnectorId'], 'Active': 1, 'Secret': 'stand-in',
                                   'ConfigJson': json.dumps({'member_name': 'Alex Doyle', 'author': 'urn:li:person:ALEX1', 'handle': 'alex.northwind.example'})}, 'owner')
        def li_post(url, **kw): self.execs.append((kw.get('json') or {}).get('commentary') or url); return mock.Mock(ok=True, headers={'x-restli-id': 'urn:li:share:42'}, json=lambda: {})
        mp.setattr(linkedin.requests, 'get', lambda *a, **k: mock.Mock(ok=True, json=lambda: {'sub': 'ALEX1', 'name': 'Alex Doyle'}))
        mp.setattr(linkedin.requests, 'put', lambda *a, **k: mock.Mock(ok=True)); mp.setattr(linkedin.requests, 'post', li_post)
        mp.setattr(outbound, 'review_connect', lambda store, r, memo=None: outbound.connect_fix(store, 'reddit') if 'reddit' in str(r.get('FinalText') or r.get('DraftText') or '') else None)
        mp.setattr(browserview, 'state', lambda *a, **k: PAGE); mp.setattr(browsergate, 'page_error', lambda *a, **k: '')
        # ...a run's thread the restart killed dies between two rows (its next look at the run's state) and writes nothing more
        look = cardrow.run
        def looked(*a, **k):
            if threading.current_thread() in self.dead: raise Killed()
            return look(*a, **k)
        mp.setattr(cardrow, 'run', looked)
        mp.setattr(threading, 'excepthook', lambda a: None if a.exc_type is Killed else threading.__excepthook__(a))
        r.arrive(MAIL, body='Are you free Tuesday at 3?'); self.tid = r.tid; until(lambda: not r.dir.turns.empty(), 15); self.sync()      # ...the mail starts its agent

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
        # ...a prompt that reached the stand-in from a process a restart ended (its session gone) begins no turn here: the call made in it was held by nobody
        if self.r.cur is None and not self.r.dir.turns.empty():
            if general._live_of(self.tid) is not None: self.r.at_work()
            else: self.r.dir.turns.get()
        for c in [self.held, *self.behind]:
            if c and not c['t'].is_alive(): self.over(c)
    def over(self, c):
        "A call that has its answer: its step reads completed, as its road reports it."
        if c is self.held: self.held = None
        if c in self.behind: self.behind.remove(c)
        if self.r.cur is not None: chatlog.step(self.s, self.tid, c['sid'], c['ref'], c['step'], state='completed')

    # ── the agent ──
    def call(self, name, go, raises=True, many=0) -> dict:
        "One call of the turn at work, as its road makes it: its step told first, then the call on a thread of its own - it may wait at a card."
        self.n += 1
        c = {'sid': self.r.sid() or 'sid1', 'ref': f'call-{self.n}', 'step': {'k': 'tool', 'name': name, 'what': f'{name} {self.n}'}, 'out': {}, 'rid': None, 'n': self.n}
        was = set(self.pending())
        if raises or not self.lit(): chatlog.step(self.s, self.tid, c['sid'], c['ref'], c['step'], state='in_progress')
        c['t'] = threading.Thread(target=lambda: c['out'].update(said=go()), daemon=True); c['t'].start()
        if raises:
            until(lambda: set(self.pending()) - was or not c['t'].is_alive(), 5)
            c['rid'] = next(iter(sorted(set(self.pending()) - was)), None)
            if c['rid'] and many: until(lambda: len(set(self.pending()) - was) >= many or not c['t'].is_alive(), 20)
            c['rids'] = sorted(set(self.pending()) - was)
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
    def raised(self, kind, name, go, many=0):
        self.held = c = self.call(name, go, many=many)
        if c['rid']: self.cards[c['rid']] = {'kind': kind, 'n': c['n'], 'agent': True, 'rids': c['rids']}
        elif not c['t'].is_alive():
            self.held = None                                           # ...refused with why (no page open after a restart): no card, nothing held
            if not str(c['out'].get('said')).startswith('ERROR'): self.say('I4', f'a {kind} call raised no card and was not refused: {str(c["out"])[:200]}')
            self.over(c)
    def bulk(self):
        "ONE call with `items`: one list card of BULK letters, one press does them all (locked rule 8)."
        n = self.n + 1; self.bulks += 1
        self.raised('bulk', 'propose_email', lambda: self.r.tool('propose_email', items=[{'to': f'reader{i}@vendor.example', 'subject': 'Launch moved', 'text': f'Item {n}.{i}: the launch moved to Friday.'} for i in range(BULK)]), many=BULK)
    def tabs(self):
        "ONE call with a post for three connected networks: one card, a tab each, each pressed by itself."
        n = self.n + 1
        self.raised('tabs', 'propose', lambda: self.r.tool('propose', kind='post', items=[{'network': k, 'text': f'Note {n}: the portal is live ({k}).'} for k in NETS]), many=len(NETS))
    def browser(self):
        "A post for a network that is not connected: its own card, its press goes up through the browser."
        n = self.n + 1
        self.raised('browser', 'propose', lambda: self.r.tool('propose', kind='post', network='reddit', text=f'Note {n}: the portal is live.'))
    def signin(self):
        "A step only he can do on the agent's page, handed to him."
        self.raised('page', 'hand_over', lambda: self.r.tool('hand_over', what='tick the "I am not a robot" box'))
    def versions(self):
        "One letter written two ways: one card, he picks one, only that one goes."
        n = self.n + 1
        self.raised('versions', 'propose', lambda: self.r.tool('propose', kind='email', to=[PAULA], subject='Launch moved', versions=[{'label': 'Short', 'text': f'Note {n}: moved to Friday.'}, {'label': 'Long', 'text': f'Note {n}: the launch moved to Friday, same room.'}]))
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
        cd = self.cards.setdefault(rid, {'kind': 'letter', 'n': 0, 'agent': False})
        if (sp := getattr(self, f"press_{cd['kind']}", None)) and how in ('approve', 'dismiss'):
            out = sp(rid, cd, how)
            for c in [x for x in [self.held, *self.behind] if x]: until(lambda: not c['t'].is_alive(), 5 if rid not in self.pending() else .3)
            return out
        row = self.s.get_review(rid)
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
    def decide(self, rid, verb, **more):
        out = self.r.c.post(f'/api/reviews/{rid}/decide', json={'verb': verb, **more})
        return out.json() if out.status_code < 300 else {'ok': False, 'refused': out.status_code, 'why': out.text[:160]}
    def press_versions(self, rid, cd, how):
        "He picks the second version: his press sends the box - that one alone."
        if how == 'dismiss' or rid not in self.pending(): return self.decide(rid, 'reject' if how == 'dismiss' else 'approve')
        cd['went'] = f"Note {cd['n']}: the launch moved to Friday, same room."
        return self.decide(rid, 'approve', final_text=cd['went'])
    def press_tabs(self, rid, cd, how):
        "Each tab pressed by itself - LinkedIn posted (or dismissed), the others dismissed: no tab's press wakes the agent, and the call at the card is answered once every tab is settled."
        todo, c, n, out = [r for r in cd['rids'] if r in self.pending()], self.held, self.r.dir.n, {'ok': False}
        waits = bool(c and c['rid'] == rid and c['t'].is_alive())
        for i, r in enumerate(todo):
            p = json.loads(self.s.get_review(r)['DraftText'])
            if how == 'approve' and r == cd['rids'][0]: cd['went'] = p.get('text'); out = self.decide(r, 'approve', final_text=p.get('text'), shown=p)
            else: out = self.decide(r, 'reject')
            if not out.get('ok'): self.say('I4', f"tab rv{r} of the set rv{rid} was not pressable: {str(out)[:160]}")
            if i < len(todo) - 1 and waits and until(lambda: not c['t'].is_alive(), .15): self.say('I4', f'the call at the set rv{rid} was answered after tab {i + 1} of {len(todo)}, not once every tab is settled')
        if waits and not until(lambda: not c['t'].is_alive(), 5): self.say('I4', f'every tab of rv{rid} is settled and the call at it was not answered')
        if waits and (until(lambda: self.r.dir.n > n, .3) or self.r.dir.n != n): self.say('I4', f'pressing the tabs of rv{rid}, a call waiting at it, woke the agent {self.r.dir.n - n} times')
        return out
    def press_browser(self, rid, cd, how):
        "Post via the browser: that press is his yes for the site's own Post of exactly these words, handed to the agent at once."
        if how == 'dismiss': return self.decide(rid, 'reject')
        out = self.r.c.post(f'/api/reviews/{rid}/via-browser', json={'final_text': f"Note {cd['n']}: the portal is live."})
        if out.status_code >= 300: return {'ok': False, 'refused': out.status_code, 'why': out.text[:160]}
        if out.json().get('ok') and not out.json().get('already'):      # ...its agent puts it up on the site and says so: the card is done
            from taskuary import cardqueue
            cardqueue.done(self.s, self.tid, 'posted at https://social.example/alex/posts/1')
        return out.json()
    def press_page(self, rid, cd, how):
        "His I'm done on the step handed to him (his no: the card's dismiss)."
        if how == 'dismiss' or not (step := browserview.handing(self.s, self.tid)): return self.decide(rid, 'reject')
        return {'ok': bool(ws.answer(self.s, self.tid, step['RequestId'], '', press=True).get('delivered'))}
    def press_bulk(self, rid, cd, how, cut=False):
        "His one press on the list card runs every row that waits; `cut`: the process dies mid-run (restart), and he presses again after it."
        if how == 'dismiss': return self.decide(next((r for r in cd['rids'] if r in self.pending()), rid), 'reject')
        key = self.s.get_review(rid)['Batch']
        out = self.r.c.post(f'/api/reviews/batch/{key}/run', json={'skip': []})
        if out.status_code >= 300: return {'ok': False, 'refused': out.status_code, 'why': out.text[:160]}
        run = [t for t in threading.enumerate() if t.name == f'batch-{key}']
        if cut:
            until(lambda: 5 <= bulkcard.state(self.s, key).get('done', 0) or bulkcard.state(self.s, key).get('state') == 'finished', 20)
            self.restart(press=False)
            if (st := bulkcard.state(self.s, key)).get('state') in ('running', 'cancelling'): self.say('I8', f'a bulk run cut by a restart still reads {st.get("state")}')
            self.items(rid, cd, 'after a restart mid-run')
            if [r for r in cd['rids'] if r in self.pending()] and self.lit() != rid: self.say('I8', f'the list card rv{rid} with rows still to do is not lit after a restart mid-run (lit: {self.lit()})')
            elif self.lit() == rid: return self.press_bulk(rid, cd, how)      # ...he presses again: the rest goes, nothing twice
            return {'ok': True}
        for t in run: t.join(60)
        if (st := bulkcard.state(self.s, key)).get('state') != 'finished' or st['done'] + st['failed'] + st['left'] != st['total']: self.say('I7', f'the list card rv{rid} does not say what came of every row: {({k: v for k, v in st.items() if k != "rows"})}')
        self.items(rid, cd, 'after its run')
        return {'ok': True}
    def items(self, rid, cd, when):
        "I7 PER ITEM: no row of the list done twice, none dropped - a row that went reads sent, one that reads sent went, the rest still waits."
        went = lambda i: sum(1 for e in self.execs if f"Item {cd['n']}.{i}:" in str(e))
        for i, r in enumerate(cd['rids']):
            rv = self.s.get_review(r)
            if (k := went(i)) > 1: self.say('I7', f'row {i} (rv{r}) of the list card rv{rid} went {k} times ({when})')
            elif k and rv['Status'] == 'pending': self.say('I7', f'row {i} (rv{r}) of the list card rv{rid} went and still waits for a press ({when}): {rv.get("DeliveryState")}')
            elif not k and rv['Status'] in ('approved', 'sent', 'edited'): self.say('I7', f'row {i} (rv{r}) of the list card rv{rid} reads {rv["Status"]} and never went ({when})')
    def line(self):
        self.n += 1; self.r.type(f'Line {self.n}: hold on, one more thing.')
        for c in [x for x in [self.held, *self.behind] if x]: until(lambda: not c['t'].is_alive(), 3)
    def arrival(self):
        "A message on the task moves the chat past a waiting card as his line does (locked rule 3, 2026-12-23): the calls held at it are let go."
        self.n += 1; self.r.arrive({**MAIL, 'refines': False}, body=f'Mail {self.n}: and can you book the room?')
        for c in [x for x in [self.held, *self.behind] if x]: until(lambda: not c['t'].is_alive(), 3)
    def restart(self, press=True):
        "The process dies and starts again: every thread that waited is gone, the store stands (cardrow.reboot); then, half the time, he presses the card."
        from taskuary import acpcoding, presswait
        from taskuary.workerstate import STOP
        self.restarts += 1
        runs = [t for t in threading.enumerate() if t.name.startswith('batch-')]; self.dead.update(runs)
        for t in runs: t.join(20)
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
        # ...and the starts it stood behind went with it (test_road_conformance's restart): one still on its way as the process died - a slow
        # runner's hand-over of a press - never comes back up (CI, macOS, 2026-12-11: I3 read "working" over the card after a restart)
        from taskuary import turnend
        turnend._BEHIND.pop(self.s, None)
        general.IDLED.clear(); acpcoding.IDLED.clear(); getattr(general, 'answered', lambda *a, **k: None)(self.tid, every=True)
        self.held, self.behind, self.r.cur = None, [], None
        cardrow.reboot(self.s); bulkcard.cut(self.s); getattr(general, 'keep_cut_turns', lambda s: None)(self.s)      # ...startup: older waits gone, a run it cut stopped
        keep = lambda f: [x for x in f if x[0] in ('card', 'step', 'line', 'arrival')]
        if keep(self.flat()) != keep(before): self.say('I8', f'the chat differs after a restart: {keep(before)[-4:]} -> {keep(self.flat())[-4:]}')
        if rid and self.lit() != rid: self.say('I8', f'the card rv{rid} that waited is not lit after a restart (lit: {self.lit()}; cards served: {[x for x in self.flat() if x[0] == "card"][-3:]}; its row: {(cardrow.row(self.s, self.tid, rid) or {}).get("State")})')
        if rid and was and cardrow.held(self.s, self.tid, rid) != cardrow.GONE: self.say('I8', f'after a restart the row of rv{rid} reads Held={cardrow.held(self.s, self.tid, rid)!r}, not gone')
        if press and rid and was and self.cards[rid]['kind'] == 'letter' and self.pending() == [rid] and self.rng.random() < .6:      # ...no other card kept behind it: its press owes the one wake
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
            m += [('says', self.says, 3), ('reads', self.reads, 2), ('propose', self.letter, 5), ('ask_owner', self.asks, 2), ('shell', self.shell, 2), ('turn end', self.ends, 2),
                  ('tabs', self.tabs, 2), ('browser post', self.browser, 2), ('sign-in', self.signin, 2), ('versions', self.versions, 2)]
            if not self.bulks: m.append(('bulk', self.bulk, 2))
        if live and lit and len(self.behind) < 2: m.append(('second call', self.second, 2))
        if lit:
            edits = self.cards.get(lit, {}).get('kind') == 'letter'
            if self.cards.get(lit, {}).get('kind') == 'bulk' and self.restarts < 2: m.append(('cut mid-run', lambda: self.press_bulk(lit, self.cards[lit], 'approve', cut=True), 6))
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
        s, tid = self.s, self.tid
        for u in cardqueue.state(s, tid)['units']:           # ...I9 first: as the step left it, before the worker is waited for (flat)
            if u['rids'] != [cardqueue.LAND] and (ws := cardqueue._waits(u)) and not (cardrow.row(s, tid, u['rids'][0]) or cardrow.row(s, tid, ws[0]['ReviewId'])):
                self.say('I9', f"the card of rv{ws[0]['ReviewId']} ({ws[0]['Kind']}) waits with no row in the chat")
        f = self.flat()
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
    def view(self, key) -> dict:
        "The card `key` as it is served to be pressed - a card of many rows (a list, tabs): its next row that waits."
        rid = int(key[2:]) if key[2:].isdigit() else None
        if (rids := self.cards.get(rid, {}).get('rids')) and len(rids) > 1 and (nxt := next((r for r in rids if r in self.pending()), None)):
            from taskuary import card
            return card.view(self.s, self.s.get_review(nxt))
        return next((c.get('view') or {} for t in self.served()['items'] for c in [t, *(t.get('cards') or [])] if c['id'] == key), {})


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


@pytest.mark.parametrize('how', ('approve', 'dismiss'))
def test_a_line_typed_before_a_card_starts_no_turn_under_it_and_is_taken_once_it_is_settled(how, tmp_path, monkeypatch):
    """I2, seed 28 on macOS (2026-12-25): his line waited behind the turn at work, that turn raised a card and ended with it still waiting, and the
    line began the next turn at once - the agent's words drawn under the lit card (locked rules 3 and 10). The order set by hand: the line, the
    card, the turn's end. The line waits by the box till the card is settled, then one turn takes it - the press's, or the waiting room's clock."""
    from taskuary import waitroom
    with W.world(tmp_path, monkeypatch) as r:
        m = Machine(r, monkeypatch); n, line = r.dir.n, 'One more thing: copy Gail on it.'
        r.type(line); m.letter(); rid = m.held['rid']; m.ends(); m.sync(); waitroom.hand(m.s, m.tid); m.check()
        assert not m.bad, m.bad
        assert m.lit() == rid and r.dir.n == n, 'a turn began under the card that waits'
        assert [x['text'] for x in general.waiting_lines(m.s, m.tid)] == [line] and not general.starting(m.s, m.tid), 'his line waits by the box, nothing said to start'
        assert m.press(rid, how).get('ok')
        if how == 'dismiss': waitroom.hand(m.s, m.tid)
        assert until(lambda: r.dir.n > n, 5) and line in r.at_work(), 'the turn after the card is settled takes his line'
        m.check(); assert not m.bad and r.dir.n == n + 1 and not general.waiting_lines(m.s, m.tid), m.bad


def test_a_card_no_call_raised_has_its_row_and_the_header_its_card_with_the_worker_dead(monkeypatch):
    """plan-check F1 / design-gaps gap 4: a mail's reply draft lived only as a review until the worker wrote its chat row - with the worker late
    or dead the header said "approve" over a chat that drew no card. Its row is written by the write that raises it; a second one is kept
    behind it and comes to the foot in the write that settles the first."""
    from taskuary.store import MemoryStore
    s = MemoryStore(); tid = s.create_task({'Title': 'Vendor review for Erin', 'Kind': 'general', 'Status': 'in_progress'}, 'owner')
    assert chatlog.settled()
    monkeypatch.setattr(chatlog, '_queue', lambda *a, **k: None)             # ...the worker never runs
    draft = lambda words: s.add_review({'TaskId': tid, 'Status': 'pending', 'Kind': 'draft_reply', 'Channel': 'email', 'Origin': 'triage', 'DraftText': words})
    lit = lambda: [c['review'] for x in chatlog.serve(s, tid, 'everything', 'x')['items'] for c in ([x] if x['kind'] == 'card' else x.get('cards') or []) if c.get('status') == 'pending']
    one = draft('Hi Erin - yes, Tuesday works. Alex')
    assert (w := cardrow.waiting(s, tid)) and w['Key'] == f'r:{one}', 'the reply card has no row: only the worker would have written it'
    assert taskstate.status(s, s.get_task(tid)).get('on_you') and lit() == [one], 'the header says needs-him and the chat draws its card'
    two = draft('Hi Erin - and the room is booked. Alex')
    assert cardrow.row(s, tid, two) and cardrow.waiting(s, tid)['Key'] == f'r:{one}' and lit() == [one], 'the second is kept behind the first: it has its row, and is not drawn'
    s.decide_review(one, 'rejected', None, 'owner')
    assert cardrow.waiting(s, tid)['Key'] == f'r:{two}' and lit() == [two], 'the write that settles the first brings the second to the foot'



def test_a_start_in_flight_never_reads_working_over_a_card_that_waits(monkeypatch):
    """I3, seeds 30 and 48 on CI (macOS, 2026-12-11): his line's start was still in flight as the app restarted over a waiting card, and the
    header read "agent working" while the chat drew the card lit - a start in flight outranked his card. One of needs-him / done / working, from
    facts (contract 6): a card that waits is needs-him, whatever is starting beside it. Read by states: the start is put in flight by hand."""
    from taskuary import general, turnend
    from taskuary.store import MemoryStore
    s = MemoryStore(); tid = s.create_task({'Title': 'Vendor review for Erin', 'Kind': 'general', 'Status': 'in_progress'}, 'owner')
    monkeypatch.setattr(chatlog, '_queue', lambda *a, **k: None)
    rid = s.add_review({'TaskId': tid, 'Status': 'pending', 'Kind': 'draft_reply', 'Channel': 'email', 'Origin': 'triage', 'DraftText': 'Hi Erin - Tuesday works. Alex'})
    turnend.start(s, tid)
    try:
        assert general.starting(s, tid) and cardrow.waiting(s, tid)['Key'] == f'r:{rid}'
        h = taskstate.status(s, s.get_task(tid))
        assert h['on_you'] and not h['working'], f"a start in flight read {h['key']} over the card that waits"
        assert not taskstate.working(s, tid)
        s.decide_review(rid, 'rejected', None, 'owner')
        assert taskstate.status(s, s.get_task(tid))['working'], 'with no card waiting, the start in flight is the task at work'
    finally: turnend.unstart(s, tid)



def test_a_start_on_its_way_as_the_process_dies_is_gone_after_the_restart(tmp_path, monkeypatch):
    """The machine's restart is a real one (seeds 9, 20, 48, 50 on macOS, 2026-12-11): a hand-over of his press still on its way to the agent as
    the process died stood on after the machine's restart, and the header read "working" over the card that waited - what no restarted process
    holds. Its timing set by hand: the hand-over is put in flight, then the process restarts."""
    from taskuary import turnend
    with W.world(tmp_path, monkeypatch) as r:
        m = Machine(r, monkeypatch, 0)
        m.letter(); m.sync()
        assert m.lit(), 'a card waits'
        turnend.start(m.s, m.tid, handed=True)                                  # ...a press's hand-over, on its way as the process dies
        m.restart(press=False); m.sync(); m.check()
        assert not turnend.starting(m.s, m.tid) and not m.bad, m.bad


def test_a_card_is_placed_by_the_lines_one_unit_rule_where_it_is_raised(monkeypatch):
    """gap-review-3: the write that raises a card judged "a row of another card" by a copy of cardqueue's unit rule (chatlog._of_another), and the
    copy drifted: a held step naming a card he did not press (dismissed) was "of another" to the raise and a card of its own to the line - with
    the worker late or dead it waited with no row (I9). One rule now (cardqueue.of_another, off _units): the raise writes its row."""
    import json
    from taskuary.store import MemoryStore
    s = MemoryStore(); tid = s.create_task({'Title': 'Vendor review for Erin', 'Kind': 'general', 'Status': 'in_progress'}, 'owner')
    assert chatlog.settled()
    monkeypatch.setattr(chatlog, '_queue', lambda *a, **k: None)             # ...the worker never runs
    act = lambda d: s.add_review({'TaskId': tid, 'Status': 'pending', 'Kind': 'action', 'DraftText': json.dumps(d)})
    post = act({'action': 'linkedin_post', 'text': 'The Northwind ledger portal is live Monday.'})
    s.decide_review(post, 'rejected', None, 'owner')
    step = act({'action': 'browser_act', 'card': post, 'what': 'Press Post on the page', 'url': 'https://social.example/compose'})
    units = [u['rids'] for u in cardqueue.state(s, tid)['units']]
    assert [step] in units, f'the line reads the step as a card of its own: {units}'
    assert (w := cardrow.waiting(s, tid)) and w['Key'] == f'r:{step}', 'the raise read it by another rule: the card waits with no row'


def test_another_process_opening_the_file_ends_no_wait(tmp_path):
    "A `taskuary` command an agent runs opens the same file under another boot: a call waiting at its card still waits - only the app's own start marks older waits gone."
    from taskuary.store import SQLiteStore
    a = SQLiteStore(str(tmp_path / 'taskuary.db')); tid = a.create_task({'Title': 'Reply to Erin', 'Kind': 'general', 'Status': 'in_progress'}, 't')
    a.cx.execute("INSERT INTO chatlog (TaskId, Key, Kind, State, Held, Boot, Body, At) VALUES (?, 'r:1', 'card', 'pending', ?, ?, '{}', 1)", (tid, cardrow.WAITS, cardrow.BOOT[0])); a.cx.commit()
    was = cardrow.BOOT[0]; cardrow.BOOT[0] = 'another-process'
    try: SQLiteStore(str(tmp_path / 'taskuary.db'))
    finally: cardrow.BOOT[0] = was
    assert a._one("SELECT Held FROM chatlog WHERE Key='r:1'")['Held'] == cardrow.WAITS
