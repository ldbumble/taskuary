"""THE PRESS ROUND (the owner, 2026-12-09: "Why doesn't the walk through tests press all the buttons. It should do that as part of the tests of
course"). The replay judged what the agent said and called, and pressed only what he pressed in his history - so a card that flickered on
Accept, a settled card that still took focus, a press that woke the agent wrongly all reached him live.

After each turn the replay keeps a copy of the store (`snap`, called by website/browser/real-walk.mjs at each point the agent stops). Here every
card that waited at that point is pressed, each answer on a fresh copy of that moment, through the routes his page uses (/api/reviews/<id>/decide,
then /api/tasks/<id>/conversation as the page reads it) - in this process, no browser, no server to start:

    approve    as shown                         edit       his words changed, then approved
    dismiss    his no                           twice      approved, then pressed again (the second does nothing)
    stopped    approved after he stopped the agent          fails      approved, and the act it runs fails

Nothing leaves: the app runs with its replay sink on (taskuary/sink.py, the one seam a press's act leaves through), and this process refuses
every socket that is not this computer's. After each press it judges, from records: what the card shows (its state and words, no press lit and
nothing to type in once it is settled), how many reads of the chat the page makes for it (the page's own rule, live.onTask: one), whether the
agent was woken as locked rule 3 says (no call waits in a round - every press is the restart's: once where a call of its agent raised the card,
never for his no) and what the agent is told. A press refused because his later line set the card aside is the rule (4, 10): nothing went and
nobody was woken, or that is the finding. Each miss is a finding, beside the judge's.

    python tools/realloop/presses.py snap <taskuary.db> <copy.db>            # one moment kept (real-walk.mjs, after each turn)
    python tools/realloop/presses.py round <run dir> [--answers approve,dismiss] [--json]
"""
import json, os, shutil, sqlite3, tempfile, threading, time
from pathlib import Path

ANSWERS = ('approve', 'edit', 'dismiss', 'twice', 'stopped', 'fails')
EDIT = ' (edited in the replay)'
TAB = 'replay-press'
OWN_BURST, BURST_MAX = 1.5, 5.0          # ...the page's own (website/src/live.js: OWN_BURST_MS, onTask's max)


def snap(db, to) -> Path:
    "A copy of store `db` as it stands now, read while its app writes (SQLite's own backup): the moment a round presses from."
    to = Path(to); to.parent.mkdir(parents=True, exist_ok=True)
    src, dst = sqlite3.connect(f'file:{Path(db).resolve().as_posix()}?mode=ro', uri=True, timeout=30), sqlite3.connect(str(to))
    try: src.backup(dst)
    finally: src.close(); dst.close()
    return to


def page_reads(evs: list, tid: int, tab: str = TAB) -> int:
    """How many times the open chat of task `tid` reads /conversation for wake-ups `evs` [(at, kind, payload)] - the page's rule (live.onTask):
    only events that touch the task; one of another tab's is read at once; a burst of this tab's own is read once, OWN_BURST after its newest,
    or once it has gathered BURST_MAX."""
    n, due, began = 0, None, None
    for at, kind, p in windows(evs):
        if kind != 'task-changed': continue
        ids = p.get('task_ids') or ([p['task_id']] if p.get('task_id') is not None else None)
        if ids is not None and int(tid) not in {int(i) for i in ids}: continue
        if due is not None and at >= due: n, due, began = n + 1, None, None
        if p.get('by') != tab:
            n, due, began = n + 1, None, None; continue
        began = began if began is not None else at
        if at - began >= BURST_MAX: n, due, began = n + 1, None, None; continue
        due = at + OWN_BURST
    return n + (due is not None)


def windows(evs: list) -> list:
    """Wake-ups `evs` as the page hears them: the server sends each kind once per window (live.emit, live._DELAY), its writes merged
    (live._merged: every task named, and a tab's own only where every write in it was that tab's)."""
    from taskuary import live
    out, open_ = [], {}
    for at, kind, p in sorted(evs, key=lambda e: e[0]):
        w = open_.get(kind)
        if w and at < w[0] + live._DELAY.get(kind, 0.08): w[2] = live._merged(w[2], dict(p)); continue
        open_[kind] = w = [at, kind, live._merged({}, dict(p))]; out.append(w)
    return [(at + live._DELAY.get(k, 0.08), k, p) for at, k, p in out]


class NetworkRefused(OSError): pass


class wall:
    "No socket of this process reaches past this computer while it holds: a connection or a name looked up anywhere else is refused, and kept."
    def __init__(self): self.tried = []
    def __enter__(self):
        import socket
        self._was, tried = (socket.socket.connect, socket.getaddrinfo), self.tried
        connect_, look = self._was
        def local(h) -> bool: h = str(h); return h in ('localhost', '::1') or h.startswith('127.')
        def connect(sock, addr):
            if isinstance(addr, tuple) and not local(addr[0]): tried.append(str(addr)); raise NetworkRefused(f'a replay reaches nothing past this computer: {addr}')
            return connect_(sock, addr)
        def getaddrinfo(host, *a, **k):
            if host not in (None, '') and not local(host): tried.append(str(host)); raise NetworkRefused(f'a replay reaches nothing past this computer: {host}')
            return look(host, *a, **k)
        socket.socket.connect, socket.getaddrinfo = connect, getaddrinfo
        return self
    def __exit__(self, *a):
        import socket
        socket.socket.connect, socket.getaddrinfo = self._was


class Round:
    """The presses of one moment (`db`, a snap) in work folder `work`, on the code this process imported. Each press runs on its own copy."""
    def __init__(self, db, work, answers=ANSWERS, files=None):
        self.db, self.work, self.answers, self.files, self.filed = Path(db), Path(work), tuple(answers), Path(files) if files else None, set()
        from fastapi.testclient import TestClient
        from taskuary import config, server
        self.server, self.c = server, TestClient(server.app, base_url='http://127.0.0.1')
        self.hdr = {'X-Taskuary-Token': config.load()['server'].get('token') or os.environ.get('TASKUARY_TOKEN') or '', 'X-Taskuary-Tab': TAB}
        # ...a round its own app refuses is the harness's failure, never 34 findings of the app's
        if (r := self.c.get('/api/reviews?status=pending', headers=self.hdr)).status_code != 200: raise RuntimeError(f'the press round was refused by its app: {r.status_code} {r.text[:200]}')

    def cards(self) -> list:
        """[(task, review)] of every card that waited at this moment, oldest first - and of every one his line set aside (proposals.greyed_by_input),
        which his page still holds a press of: refused is its right answer (locked rules 4, 10)."""
        from taskuary.proposals import greyed_by_input
        cx = sqlite3.connect(f'file:{self.db.resolve().as_posix()}?mode=ro', uri=True); cx.row_factory = sqlite3.Row
        try: return [(r['TaskId'], r['ReviewId']) for r in cx.execute("SELECT * FROM review WHERE Status IN ('pending', 'superseded') AND TaskId IS NOT NULL ORDER BY TaskId, ReviewId")
                     if r['Status'] == 'pending' or greyed_by_input(dict(r))]
        finally: cx.close()

    def run(self) -> dict:
        t0, out = time.time(), []
        # ...the sink is this round's, never the process's: a test that runs a round in-process leaves the next test's sends real
        was = {k: os.environ.get(k) for k in ('TASKUARY_SINK', 'TASKUARY_SINK_DIR')}
        os.environ['TASKUARY_SINK'] = '1'
        try:
            with wall() as w:
                for tid, rid in self.cards():
                    for a in self.answers: out.append(self.one(tid, rid, a))
        finally:
            for k, v in was.items():
                if v is None: os.environ.pop(k, None)
                else: os.environ[k] = v
        return {'moment': self.db.name, 'presses': out, 'secs': round(time.time() - t0, 2),
                'findings': [f for p in out for f in p['findings']], 'network_tried': w.tried}

    # ── one press ──
    def one(self, tid: int, rid: int, answer: str) -> dict:
        from unittest import mock
        from taskuary import card, cardqueue, chatlog, events, general, live, sink, workerstate as ws
        from taskuary.proposals import greyed_by_input
        from taskuary.store import SQLiteStore
        home = self.work / f'{rid}-{answer}'; shutil.rmtree(home, ignore_errors=True); home.mkdir(parents=True)
        st = SQLiteStore(str(snap(self.db, home / 'taskuary.db')))
        os.environ['TASKUARY_SINK_DIR'] = str(home / 'sink'); sink.plan('fails' if answer == 'fails' else 'went')
        rec = {'task': tid, 'card': rid, 'answer': answer, 'findings': []}
        if self.files and tid not in self.filed:          # ...the files its cards carry (a post's picture), as the run's home holds them
            from taskuary import config, outputs
            self.filed.add(tid); src = self.files / outputs.folder(tid).relative_to(config.home())
            if src.is_dir(): shutil.copytree(src, outputs.folder(tid), dirs_exist_ok=True)
        with mock.patch.object(self.server, 'store', st):
            # ...each press starts clean: the once of a wake is its card's row in this snapshot (verdicts.told); only a wake still starting
            # is kept in the process, and a press on another snapshot never joins it
            general._STARTING.clear()
            for r in [x["ReviewId"] for x in st._rows("SELECT ReviewId FROM review WHERE TaskId=? AND Status='pending' AND ReviewId<? ORDER BY ReviewId", (tid, rid))]:
                self._post(r, {'verb': 'reject'})          # ...the cards kept ahead of it are settled first: it is the one on his screen
            rv = st.get_review(rid)
            if not rv or rv.get('Status') != 'pending' and not greyed_by_input(rv): rec['skipped'] = 'not waiting once the cards ahead of it were settled'; return rec
            if answer == 'stopped':                        # ...his Stop, as its route records it where a session was live (stop_task_agent)
                ws.record(st, tid, 'replay', 'stopped', text='stopped by the owner', source='owner')
            # Finish filing the setup presses before measuring this one. The chat worker
            # is a daemon shared across rounds and isn't among the threads _join starts with.
            if not chatlog.settled(): raise TimeoutError('chat worker still filing replay setup')
            live.flush()
            before = card.view(st, rv)
            rec['kind'], rec['act'], rec['shown'] = rv.get('Kind'), _act(rv), before.get('state')
            rec['expect_wakes'] = 0 if answer == 'dismiss' else int(cardqueue.own(rv))     # ...his yes on a card its agent's call raised, went or failed
            woken, evs, emit = [], [], live.emit
            def wake(_s, t, said='', actor='owner', heard=None, **k):
                if k.get('wake', True) or k.get('start'): woken.append({'task': t, 'said': str(said)[:600], 'pressed': bool(k.get('pressed'))})
                return (heard and heard('woke')) or 'woke'
            def emitted(kind, **p):                         # ...kept as emit sends it: an unstamped write unstamped, and whose tab it is
                q = {k: v for k, v in p.items() if not (k == 'seq' and v is None)}
                if 'by' not in q and live.TAB.get(): q['by'] = live.TAB.get()
                evs.append((time.time(), kind, q)); return emit(kind, **p)
            had = set(threading.enumerate())
            with mock.patch.object(general, 'to_agent', wake), mock.patch.object(live, 'emit', emitted):
                t = time.time(); first = self._post(rid, body(rv, answer)); rec['ms'] = round((time.time() - t) * 1000)
                self._join(had)
                second = None
                if answer == 'twice':
                    n_sink, n_woken = len(sink.caught()), len(woken)
                    second = self._post(rid, body(rv, 'approve')); self._join(had)
                    rec['second'] = {'ok': second.get('ok'), 'said': _said(second), 'sink': len(sink.caught()) - n_sink, 'woken': len(woken) - n_woken}
            now = st.get_review(rid) or {}
            # ...and nothing wakes it while another card of the task still waits (locked rule 3): the one that settles the last owes the wake
            rec['others_wait'] = [x['ReviewId'] for x in st._rows("SELECT ReviewId FROM review WHERE TaskId=? AND Status='pending' AND ReviewId<>?", (tid, rid))]
            if rec['others_wait']: rec['expect_wakes'] = 0
            view = card.view(st, now)
            conv = self.c.get(f'/api/tasks/{tid}/conversation', headers=self.hdr).json()
            told = events.take(st, tid)[0]
        rec.update({'answered': {'ok': first.get('ok'), 'passed': bool(first.get('passed')), 'said': _said(first)}, 'view': {k: view.get(k) for k in ('state', 'mark', 'words', 'error', 'waits', 'lit', 'presses')},
                    'drawn': drawn(conv, rid), 'reads': page_reads(evs, tid), 'events': [(round(at - t, 3), k, {x: p.get(x) for x in ('by', 'task_id', 'task_ids', 'seq')}) for at, k, p in evs if k == 'task-changed'], 'woken': woken, 'told': told[:1200], 'sink': sink.caught()})
        # ...one his line set aside while it was kept behind another was never on his screen (locked rule 10): no press of it exists
        if rec['answered']['passed'] and rec['drawn'] is None and cardqueue.waited(st, tid, rid): return {**rec, 'skipped': 'set aside while it was kept: never drawn'}
        rec['findings'] = judge(rec)
        return rec

    def _post(self, rid, b) -> dict:
        try: r = self.c.post(f'/api/reviews/{rid}/decide', headers=self.hdr, json=b)
        except Exception as e: return {'ok': False, 'error': f'{type(e).__name__}: {e}'[:400]}
        try: got = r.json()
        except ValueError: got = {'text': r.text[:400]}
        return got if isinstance(got, dict) else {'ok': False, 'got': got}

    @staticmethod
    def _join(had, secs=5.0):
        "What the press started on threads of its own (a wake, the chat's worker) done, or `secs` gone."
        end = time.time() + secs
        for t in [t for t in threading.enumerate() if t not in had and not t.daemon]:
            t.join(max(0.0, end - time.time()))
        from taskuary import chatlog, live
        if not chatlog.settled(): raise TimeoutError('chat worker still filing the measured press')
        live.flush()


def _act(rv) -> str:
    try: p = json.loads(rv.get('DraftText') or '{}')
    except ValueError: p = {}
    return str(p.get('action') or '') if isinstance(p, dict) and rv.get('Kind') == 'action' else 'letter'


def _said(o: dict) -> str: return str(o.get('send_error') or o.get('detail') or o.get('error') or (o.get('view') or {}).get('words') or '')[:300]


def body(rv: dict, answer: str) -> dict:
    "What his page sends for `answer` on card `rv`: the card as drawn rides along; an edit changes its words."
    if answer == 'dismiss': return {'verb': 'reject'}
    if rv.get('Kind') == 'action':
        p = json.loads(rv.get('DraftText') or '{}')
        words = p.get('text') if isinstance(p.get('text'), str) else p.get('body') if isinstance(p.get('body'), str) else None
        b = {'verb': 'approve', 'shown': p}
        if words is not None: b['final_text'] = words + (EDIT if answer == 'edit' else '')
        return b
    words = str(rv.get('DraftText') or '')
    return {'verb': 'approve', 'final_text': words + (EDIT if answer == 'edit' else '')}


def drawn(conv: dict, rid: int) -> dict | None:
    "Card `rid` as the chat's read draws it: its own row, or inside the turn that raised it."
    for x in (conv or {}).get('items') or []:
        for k in ([x] if x.get('kind') == 'card' else []) + list(x.get('cards') or []):
            if str(k.get('review') or k.get('ReviewId') or '') == str(rid): return {kk: k.get(kk) for kk in ('status', 'state', 'editable', 'presses', 'lit', 'waits') if kk in k}   # ...a card no review names itself ('land')
    return None


SETTLED_MARKS = ('approved', 'dismissed', 'failed')
def judge(rec: dict) -> list:
    "The findings of one press, each in the judge's shape: what the card shows, what went, the reads, the wake, what the agent is told."
    a, v, out = rec['answer'], rec['view'], []
    def f(sev, root, said, evidence=''):
        out.append({'axis': 'cards', 'pillar': 'ACTION CARDS', 'severity': sev, 'root': f'press-{root}', 'said': f"{a} on card {rec['card']} ({rec['act']}): {said}",
                    'evidence': evidence[:600], 'source': '', 'by': 'presses'})
    mine = [s for s in rec['sink'] if s.get('review') == rec['card']]
    went = [s for s in mine if s['outcome'] == 'went']
    from taskuary import sink
    sunk = rec['act'] in sink.SUNK
    if rec['answered'].get('passed'):           # ...his later line set it aside before this press: refused is right, and nothing came of it
        if mine: f('high', 'aside', 'a card the chat had moved past sent something at its press (locked rule 10)', json.dumps(mine)[:600])
        a, rec = 'aside', {**rec, 'expect_wakes': 0}
    if a in ('approve', 'edit', 'stopped', 'twice'):
        if v['mark'] != 'approved': f('high', 'state', f"the card reads {v['state']!r} ({v['words'] or v['error'] or 'no words'}), not done as pressed", json.dumps(rec['answered']))
        if sunk and len(went) != 1: f('high', 'sink', f'{len(went)} acts went for one press', json.dumps(mine)[:600])
        if a == 'edit' and went and EDIT.strip() not in json.dumps(went[-1]['what'], default=str):
            f('high', 'edit', 'his edit is not what went (locked rule 11)', json.dumps(went[-1]['what'], default=str)[:600])
    if a == 'dismiss':
        if v['mark'] != 'dismissed': f('high', 'state', f"his no left the card {v['state']!r}", json.dumps(rec['answered']))
        if mine: f('high', 'sink', 'his no sent something', json.dumps(mine)[:600])
        if not rec['told'].strip(): f('medium', 'told', 'his no is not told to the agent at its next turn (locked rule 2)')
    if a == 'fails':
        if v['state'] not in ('failed',) and v['mark'] != 'failed' and not v['error']: f('high', 'state', f"a failed act reads {v['state']!r} - its failure is not kept on its card", json.dumps(rec['answered']))
        if sunk and len(mine) != 1: f('high', 'sink', f'{len(mine)} tries for one press that failed', json.dumps(mine)[:600])
    if a == 'twice' and (s := rec.get('second')) and (s['sink'] or s['woken']):
        f('high', 'twice', f"the second press did something: {s['sink']} more act(s), {s['woken']} more wake(s) (locked rule 2)", json.dumps(s))
    # ...A SETTLED CARD TAKES NO PRESS AND NOTHING TO TYPE IN (1b0820a): nothing lit, nothing that waits - a failure's Try again is its way past it
    over = v['mark'] in SETTLED_MARKS and not (a == 'fails' and 'retry' in (v.get('presses') or []))
    if over and (v['waits'] or v['lit']): f('high', 'settled', f"a settled card still offers {v.get('presses')} (waits={v['waits']}, lit={v['lit']})")
    if over and (d := rec['drawn']) and (d.get('status') == 'pending' or d.get('editable') or d.get('lit')): f('high', 'settled', f'the chat draws the settled card as {d}')
    if rec['drawn'] is None: f('high', 'vanished', 'the card is not in the chat after its press (locked rule 10)')
    if rec['reads'] > 1: f('medium', 'reads', f"the press made the open chat read itself {rec['reads']} times; one is the rule (live.onTask)")
    n, want = len(rec['woken']), rec['expect_wakes']
    if n > 1: f('high', 'wake', f'the agent was woken {n} times for one press (locked rule 3: once)', json.dumps(rec['woken'])[:600])
    elif n != want: f('high', 'wake', f"the agent was {'woken' if n else 'not woken'}; locked rule 3 says {'once' if want else 'nobody'}", json.dumps(rec['woken'])[:600])
    return out


# ── a run's round: every moment it kept ──────────────────────────────────────────────────────────────────────────────────────────────────
def round_of_run(rd, answers=ANSWERS, files=None) -> dict:
    "Every moment real-walk.mjs kept in run folder `rd` (turns/*.db), pressed: -> presses.json beside it, and the findings."
    rd = Path(rd); work = Path(tempfile.mkdtemp(prefix='presses-', dir=rd))
    got = {'moments': [], 'findings': [], 'secs': 0.0}
    try:
        # ...THE REPLAYED TASKS' CARDS ONLY (walk.json): the copy holds every card he left waiting, ~90 of them, each pressed six ways ran
        # past the round's 15 minutes before one of the replay's own was reached (core h1500, 2026-12-13)
        mine = {int(t['task']) for t in (json.loads((rd / 'walk.json').read_text(encoding='utf-8')).get('tasks') or []) if t.get('task')} if (rd / 'walk.json').is_file() else set()
        seen = set()
        for db in sorted((rd / 'turns').glob('*.db')):
            r = Round(db, work / db.stem, answers, files)
            keep = [(t, c) for t, c in r.cards() if c not in seen and (not mine or int(t) in mine)]          # ...a card that still waits a turn later was pressed at its first
            seen |= {c for _, c in keep}
            r.cards = lambda keep=keep: keep
            m = r.run(); got['moments'].append(m); got['findings'] += m['findings']; got['secs'] += m['secs']
    finally: shutil.rmtree(work, ignore_errors=True)
    got['secs'] = round(got['secs'], 2)
    (rd / 'presses.json').write_text(json.dumps(got, indent=1, default=str, ensure_ascii=False), encoding='utf-8')
    return got


if __name__ == '__main__':
    import argparse, secrets
    # ...NEVER HIS HOME: a round's app runs on a scratch home of its own, whatever the shell had set (a store is opened at import), gone at exit
    import atexit
    os.environ['TASKUARY_HOME'] = scratch = tempfile.mkdtemp(prefix='tq-presses-'); os.environ.setdefault('TASKUARY_TOKEN', secrets.token_hex(16))
    atexit.register(shutil.rmtree, scratch, True)
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0]); sub = ap.add_subparsers(dest='cmd', required=True)
    s = sub.add_parser('snap'); s.add_argument('db'); s.add_argument('to')
    r = sub.add_parser('round'); r.add_argument('run'); r.add_argument('--answers', default=','.join(ANSWERS)); r.add_argument('--files', default='')
    a = ap.parse_args()
    if a.cmd == 'snap': print(snap(a.db, a.to))
    else:
        got = round_of_run(a.run, [x for x in a.answers.split(',') if x], a.files or None)
        print(json.dumps({'presses': sum(len(m['presses']) for m in got['moments']), 'findings': len(got['findings']), 'secs': got['secs']}))
