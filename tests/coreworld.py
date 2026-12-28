"""THE CORE'S SCENARIO HARNESS (the owner, 2026-12-03: "solve this once and for all. Design it well.. high iteration speed" - "good skeleton
so the agent has the flexibility to do its job but chat order never changes, card approvals are in the right place").

A timeline on one task, driven through the REAL code in seconds: mail and Teams messages arrive by the real ingest road, the owner types and
presses through the routes his page uses, and a stand-in agent's turns are scripted in process - each turn makes its tool calls through the
door every CLI uses (/api/mcp), blocking at a card as a real call does (`held`) or not (`tool`). It is the audit corpus's world
(audit_scenarios.world, the API road) with the director in memory and no second of pacing between steps.

After EVERY step `snap` holds the chat to the skeleton's invariants (`broken`) - what must be true whatever the agent chose to do:

    order     an input that came before a turn began never stands under it; the chat only grows at its foot
    once      each thing is in the chat once: a row, a message, a card, the agent's words
    waiting   nothing of the agent's stands after a card that waits for his press
    wakes     a settle starts at most one turn (the scenario says how many it owes)
    presses   every press was answered, and left its result where it was pressed
    reload    a first open, a poll and a second read draw the same chat

Invented people only (CLAUDE.md)."""
import contextlib, json, queue, threading

import audit_scenarios as A
from audit_scenarios import ERIN, ME, PAULA, RAY, until      # noqa: F401 - the scenarios' own names

INPUTS, AGENTS = ('line', 'arrival', 'press'), ('turn', 'card', 'fail', 'handover')
WAITS = ('pending', 'offer')


class Director:
    "The stand-in agent's model, in process: each turn's prompt is put here and waits for the scenario's answer (fake_director's file road, in memory)."
    def __init__(self): self.turns, self.n, self.all, self.over = queue.Queue(), 0, [], False
    def __call__(self, prompt, folder=None):
        if self.over: return 'Ok.'
        t = {'prompt': prompt, 'out': queue.Queue(), 'k': self.n}; self.n += 1
        self.all.append(t); self.turns.put(t)
        # ...until the scenario answers it, or is over (close) - never by a clock: on a slow runner the turn of a process the scenario had restarted
        # answered "Ok." a minute later, into the turn at work after it (macOS CI, 2026-12-25)
        return 'Ok.' if self.over else t['out'].get()
    def close(self):
        "The scenario is over: every turn still open is answered, and one that begins after this answers at once - no thread outlives its world."
        self.over = True
        for t in self.all: t['out'].put('Ok.')


class Held:
    "One call of the agent's held at the card it raised, on a thread of its own as its CLI makes it: `rid` its card, `answer()` what the call returned."
    def __init__(self, r, name, args):
        from taskuary import presswait
        self.out, self.r = {}, r
        self.t = threading.Thread(target=lambda: self.out.update(said=r.tool(name, **args)), daemon=True); self.t.start()
        # ...the card its call waits on, as the app itself knows it (presswait): a reply may fill a row the arrival already owed
        from taskuary import cardrow
        def at():                                  # ...read off its card's row: the one card that waits on him, a call at it
            c = cardrow.waiting(r.s, r.tid)
            if not c or not presswait.holding(c['Key'], (r.s, r.tid)) or c['Key'].startswith('land:'): return None
            return int(c['Key'][2:]) if c['Key'][2:].isdigit() else next(iter(json.loads(c['Body'] or '{}').get('rids') or ()), None)
        until(lambda: at() or not self.t.is_alive(), 10)
        self.rid = at()
        if not self.rid: r.bad.append(f'(held) {name} is held at no card: said={str(self.out)[:300]}')
        r.snap(f'held at {name}')
    def waiting(self) -> bool: return self.t.is_alive()
    def answer(self, secs=10) -> str:
        self.t.join(secs * A.SLACK); assert not self.t.is_alive(), 'the held call was never answered'
        return self.out['said']


class Core(A.Run):
    "A.Run's doors (arrive, type, press, send, tool, restart), its turns scripted in memory, each step held to the skeleton (`bad`)."
    def begin(self, director):
        self.dir, self.cur, self.early, self.bad, self.wakes, self.shown = director, None, None, [], 0, []

    # ── the agent's side ──────────────────────────────────────────────────────────────────────────────────────────
    def _next(self, secs):
        if self.early: t, self.early = self.early, None; return t
        try: return self.dir.turns.get(timeout=secs)
        except queue.Empty: return None

    def at_work(self, *calls, secs=15, label=None) -> str:
        "The agent's next turn begun: its prompt taken, `calls` [(tool, {args})] made while it works - no answer yet. -> the prompt."
        self.cur = self._next(secs * A.SLACK)
        assert self.cur, f'turn {self.k} never started (no prompt reached the agent)'
        self.k += 1; self.wakes += 1
        self.prompts.append(self.cur['prompt']); self.told.append((len(self.snaps), self.cur['prompt']))
        self.results = [c() if callable(c) else self.tool(c[0], **c[1]) for c in calls]
        if label: self.snap(label)
        return self.cur['prompt']

    def answer(self, say: str, label=None, secs=15):
        "The turn at work answers `say` and ends."
        from taskuary import general, presswait
        mark = lambda: (s := general._live_of(self.tid)) is not None and getattr(s, 'busy', False) and getattr(s, 'last', None)
        was = mark()
        self.cur['out'].put(say); self.cur = None
        # ...or kept in its log under a card that still waits (the base world's rule): waited for on the screen alone, a turn that answers
        # under a failed card burned the whole budget - two minutes a turn on CI's clock, and the shard's watchdog ended the run
        if say.strip(): until(lambda: any(say.strip()[:40] in x for x in self.payload()['said']) or self.kept(say), secs)
        # ...and its session done with THIS turn (its answer, then its summary, filed) - at rest, on to its next turn, or held at a card until
        # his press: under a card that waits the chat reads needs-him while the turn still files its tail, and on a loaded runner a read
        # between the two drew the turn before its summary (a second read differed)
        until(lambda: not was or mark() != was or presswait.holding(at=(self.s, self.tid)), secs)
        self.settle()
        self.snap(label or f'turn: {say[:40]}')

    def quiet(self, secs=.5, label=None) -> bool:
        "No turn starts within `secs` (one that does is kept for the next at_work)."
        self.early = self._next(secs)
        self.started = bool(self.early)
        self.snap(label or 'quiet')
        return not self.started

    def settle(self, secs=15):
        "Until no turn is at work and nothing waits to be taken - or the next turn has begun by itself."
        from taskuary import chatlog, general
        chatlog.settled(2)
        # ...or what waits waits under a card of his (by the box until it is settled): nothing moves before his press, so nothing is waited for
        # ...nor a turn the scenario itself holds open (his press while its call is held at the card): it works until the scenario answers it
        until(lambda: self.cur or not self.dir.turns.empty() or self.early or not (p := self.payload())['working'] and not general.working(self.s, self.tid) and (not p['waiting'] or chatlog.card_waits(self.s, self.tid)), secs)

    def held(self, name, **args) -> Held: return Held(self, name, args)

    def crash(self, *held, label='restart mid-turn'):
        """THE PROCESS DIES WITH A TURN AT WORK and starts again: every call held at a card goes with it (its card stays), the turn's thread is
        gone, and start-up files what the turn had got to (general.keep_cut_turns), as server's start does."""
        from taskuary import general, presswait
        from taskuary.workerstate import STOP
        STOP.set()
        try:
            for h in held: h.t.join(5)
        finally: STOP.clear()
        from taskuary import cardrow
        cardrow.reboot(self.s)
        with presswait._LOCK: presswait._W.clear()
        # ...its session is not closed - a close files the turn as stopped; a process that died filed nothing: the session is simply gone, its
        # turn's thread left where it stood (never answered), and what it had got to is on disk for the start to file
        from taskuary import acpcoding, terminal
        self.cur = None
        for t in [t for t in list(terminal.SESSIONS.values()) if getattr(t, 'task_id', None) == self.tid]:
            terminal.SESSIONS.pop(t.sid, None); t.alive = False
        general.IDLED.clear(); acpcoding.IDLED.clear(); general.answered(self.tid, every=True)
        general.keep_cut_turns(self.s)
        self.snap(label)
    def newest(self) -> int: return (self.s._one('SELECT MAX(ReviewId) AS m FROM review WHERE TaskId=?', (self.tid,)) or {}).get('m') or 0

    # ── the owner's side ────────────────────────────────────────────────────────────────────────────────────────────
    def press(self, path, body=None, label=None, ok=True):
        "His press, as his page sends it: answered, and - `ok` - answered without an error."
        before = self.conv()
        r = self.c.post(path, json=body or {})
        if ok and r.status_code >= 300: self.bad.append(f'(presses) {path} -> {r.status_code} {r.text[:200]}')
        self.settle(); self.pressed.append(len(self.snaps))
        self.snap(label or f'press {path}')
        # ...and it left something where it was pressed: the chat moved, or the press said why not
        if ok and _plain(before) == _plain(self.conv()) and not (r.status_code < 300 and _says(r)): self.bad.append(f'(presses) {path} changed nothing and said nothing')
        return r

    def dismiss(self, rid=None, label=None): return self.press(f"/api/reviews/{rid or self.card()['id']}/decide", {'verb': 'reject'}, label=label or 'dismiss')

    def teams(self, verdict: dict, **mail) -> int:
        "A Teams message, by the same ingest road."
        return self.arrive(verdict, channel='teams', subject='', conversation_id=mail.pop('conversation_id', 'teams-room'), **mail)

    # ── what is read, and held to the skeleton ──────────────────────────────────────────────────────────────────────
    def conv(self, **q) -> dict:
        """The chat as his page reads it - once the chatlog worker has put what it was told of (chatlog.settled): a card row it files a beat
        after a press is not yet there for one read and there for the next (macOS and Windows CI)."""
        from taskuary import chatlog
        chatlog.settled(5)
        return self.c.get(f'/api/tasks/{self.tid}/conversation', params=q).json()

    def snap(self, label):
        if self.tid:
            c = self.conv()
            self.bad += [f'{b} @{len(self.snaps)} {label[:40]!r}' for b in broken(self, c)]
            self.shown.append(flat(c))
        super().snap(label)


def _says(r) -> bool:
    try: j = r.json()
    except ValueError: return bool(r.text.strip())
    return bool(j) and any(v not in (None, '', [], {}, False) for k, v in j.items() if k != 'ok') if isinstance(j, dict) else bool(j)


VOLATILE = ('rev', 'State', 'now', 'ran', 'clock', 'elapsed', 'opening')
def _plain(x):
    "A payload with what only names a read (its rev, a running clock) taken off - what the page draws."
    if isinstance(x, dict): return {k: _plain(v) for k, v in x.items() if k not in VOLATILE}
    return [_plain(v) for v in x] if isinstance(x, list) else x


def flat(c: dict) -> list:
    """The chat as he reads it down the page: [(kind, id, words, status)] - each top-level item, a turn opened into its steps, its cards where
    they stand (after the step each came after) and its closing words."""
    out = []
    for x in c.get('items') or []:
        if x['kind'] != 'turn': out.append((x['kind'], x['id'], x.get('text') or x.get('words') or '', x.get('status') or x.get('state') or '')); continue
        cards = x.get('cards') or []
        for cd in (cd for cd in cards if cd.get('after') is None): out.append(('card', cd['id'], '', cd.get('status') or ''))
        for s in x.get('steps') or []:
            out.append(('said' if s.get('k') == 'said' else 'step', s.get('id') or '', s.get('text') or '' if s.get('k') == 'said' else '', ''))
            for cd in (cd for cd in cards if cd.get('after') == s.get('id')): out.append(('card', cd['id'], '', cd.get('status') or ''))
        if (t := x.get('tail') if 'tail' in x else x.get('text')): out.append(('said', f"{x['id']}:answer", t, ''))
    return out


def _came(r: Core, x: dict):
    "When an input of the chat came, by the store's own record (epoch) - None where it has none."
    from taskuary.conversation import ep
    if x['kind'] == 'arrival' and x.get('mid'):
        m = r.s.get_message(x['mid']) or {}
        return ep(m.get('CreatedAt') or m.get('SentAt'))
    if x['kind'] == 'line' and str(x['id']).startswith('c:'):
        return ep((r.s._one('SELECT CreatedAt FROM comment WHERE CommentId=?', (int(x['id'][2:]),)) or {}).get('CreatedAt'))
    return None


def broken(r: Core, c: dict) -> list:
    "Every invariant of the skeleton the chat `c` breaks now, each '(rule) why'."
    out, items = [], c.get('items') or []
    say = lambda rule, why: out.append(f'({rule}) {why}')
    # (once) each row, each message, each card, each sentence of the agent's
    ids = [x['id'] for x in items]
    if len(ids) != len(set(ids)): say('once', f'a row drawn twice: {[i for i in set(ids) if ids.count(i) > 1]}')
    mids = [m for x in items if x['kind'] == 'arrival' for m in [x.get('mid'), *(e.get('mid') for e in x.get('earlier') or [])] if m]
    if len(mids) != len(set(mids)): say('once', f'a message drawn twice: {sorted(m for m in set(mids) if mids.count(m) > 1)}')
    f = flat(c)
    cards = [i for k, i, _, _ in f if k == 'card']
    if len(cards) != len(set(cards)): say('once', f'a card drawn twice: {[i for i in set(cards) if cards.count(i) > 1]}')
    words = [' '.join(w.split()) for k, _, w, _ in f if k in ('said', 'note') and len(w.split()) > 3]
    if len(words) != len(set(words)): say('once', f'said twice: {[w[:60] for w in set(words) if words.count(w) > 1]}')
    # (order) an input that came before a turn began stands above it - a second of slack: a stamp is no finer
    began = None
    for x in items:
        if x['kind'] == 'turn' and x.get('started'): began = max(began or 0, float(x['started'])); continue
        if x['kind'] in INPUTS and began and (t := _came(r, x)) and t < int(began) - 1:
            say('order', f"{x['kind']} {x['id']} came {began - t:.0f}s before a turn above it began")
    # (order) ...and the chat only grows at its foot: what stood in the last read stands in this one, in the same order
    if r.shown:
        was, now = [i for _, i, _, _ in r.shown[-1] if i], [i for _, i, _, _ in f if i]
        kept = [i for i in was if i in set(now)]
        if kept != [i for i in now if i in set(kept)]: say('order', 'rows changed places')
        if kept and (new := [i for i in now if i not in set(was)]) and max(now.index(i) for i in kept) > min(now.index(i) for i in new):
            # ...a card's own row may settle in place and a turn's steps fold; a NEW top-level row above an old one is the break
            tops = {x['id'] for x in items}
            if any(i in tops and now.index(i) < max(now.index(k) for k in kept if k in tops) for i in new if i in tops): say('order', f'a new row was drawn above an old one: {[i for i in new if i in tops][:3]}')
    # (waiting) NOTHING stands after a card that waits but his own line (locked rule 10): what comes in meanwhile waits by the box
    # ...but for one he pressed that did not go (cardrow.tried): it stays his, and what its agent says of it stands under it
    tried = {cd['id'] for x in items for cd in (x, *(x.get('cards') or [])) if cd.get('tried') and cd.get('step') is None}
    first = next((n for n, (k, i, _, st) in enumerate(f) if k == 'card' and st in WAITS and i not in tried), None)
    if first is not None:
        if (after := [(k, i) for k, i, w, st in f[first + 1:] if k != 'line']):
            say('waiting', f'under the waiting card {f[first][1]}: {after[:4]}')
        if len([1 for k, _, _, st in f if k == 'card' and st in WAITS]) > 1: say('waiting', 'two cards wait on his screen')
    # (reload) a second read, and a poll's, draw what this one drew
    from taskuary import chatlog
    # ...the route's read carries the state the chat stands on beside the log (`chat`, server._chat_read): its session's idle clock runs
    # between two reads, and the log's own poll (chatlog.serve) is the transcript alone
    def read(x):
        if isinstance(ses := (x.get('chat') or {}).get('session'), dict): x = {**x, 'chat': {**x['chat'], 'session': {k: v for k, v in ses.items() if k != 'idle'}}}
        return {k: v for k, v in x.items() if k != 'n'}       # ...and `n` is an answer's own place among the answers (chatlog.nth): never the same twice
    was, again = read(_plain(c)), read(_plain(r.conv())); chatlog.settled(5); poll = read(_plain(chatlog.serve(r.s, r.tid, None, 'x')))
    log = {k: v for k, v in again.items() if k != 'chat'}
    # ...a turn at work moves between two reads: held to it once it rests - and one that BEGAN between them (a wake after his press) too
    if c.get('working') or again.get('working') or poll.get('working'): pass
    elif was != again: say('reload', f'a second read differs: {_diff(was, again)}')
    elif {k: v for k, v in poll.items() if k in log} != log: say('reload', f"a poll's read differs: {_diff(log, poll)}")
    return out


def _diff(a, b, at='') -> str:
    if type(a) != type(b): return f'{at}: {str(a)[:80]} -> {str(b)[:80]}'
    if isinstance(a, dict): return next((d for k in sorted({*a, *b}, key=str) if (d := _diff(a.get(k), b.get(k), f'{at}.{k}'))), '')
    if isinstance(a, list): return f'{at}: {len(a)} -> {len(b)} rows' if len(a) != len(b) else next((d for i, (x, y) in enumerate(zip(a, b)) if (d := _diff(x, y, f'{at}[{i}]'))), '')
    return '' if a == b else f'{at}: {str(a)[:80]} -> {str(b)[:80]}'


@contextlib.contextmanager
def world(tmp, monkeypatch, blocks: bool = True):
    """One owner's Taskuary, its agent the API road's with its model scripted in memory. `blocks`: a card's call holds until his press, as every
    road's does; False - the call returns at once, the card one no call waits on (a restart, a turn that ended)."""
    import fake_director
    from taskuary import presswait
    d = Director()
    monkeypatch.setattr(A, 'pace', lambda: None)
    monkeypatch.setattr(fake_director, 'directed', d)
    with A.world('api', tmp, monkeypatch) as r:
        monkeypatch.setattr(presswait, 'HOLD_MAX', 30.0 if blocks else 0.05)
        monkeypatch.setattr(presswait, 'SETTLE_EVERY', 0.05)
        r.__class__ = Core; r.begin(d)
        try: yield r
        finally:
            d.close()
