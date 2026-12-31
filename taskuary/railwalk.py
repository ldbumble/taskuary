"""THE WALK HAS ONE OWNER (docs/superpowers/specs/2026-10-30-walk-one-owner-design.md). Next, Back, a row opened and every close decide
"what is on the table now" here and nowhere else: the page sends an action, draws the Answer that comes back, and remembers only which
row is on its table. Five places used to decide it and disagreed - a Send that skipped a task, a Back that read an FYI batch, a walk
opened out of order that never reached the rows above it (the owner, 2026-10-30). `walk.py` is the scripted setup tour; this is the rail's.

THE SEVEN RULES (the owner, 2026-10-30, final):
  1 the rail order is fixed - Tasks, Reports, FYI, oldest first by arrival (funnel.order_key); rows never move
  2 Next is the row directly below the one on screen, a clicked row included
  3 Back is what was on the screen just before this, as it was, step by step - one he closed since is passed over; greyed where nothing was;
    Back never reads or passes anything (the owner, 2026-12-31: "it's also confusing what back goes back to" - it was the row above, whatever
    he had come from)
  4 Next on a task leaves it on the rail; Next on a report, an idea, an FYI or an agent's finished task reads it and it leaves; opening never reads
  5 Mark done, Close with a note, a Send that closes, Remind me and Not a task close the row AND move to the row that was below it, in one step
  6 never skip: there is no hidden "passed" and no "seen in this walk"
  7 the next item draws at once - `peek` is the same answer `next` gives, built by the same function
The walk starts at the TOP of the rail.

The concierge still words the row (present_turn) and operations still run the closes: this decides WHICH row and WHICH effect."""
import builtins
import contextvars
import hashlib
import json
import threading
import time
from collections import OrderedDict
from contextlib import contextmanager
from datetime import datetime

from loguru import logger

from . import funnel, lanes

KEY = 'rail_walk'
LEGACY_KEYS = ('walk_place', 'walk_started_at')        # what this replaced (2026-10-30): read through once, then cleared
PLACES = 64                                           # rows whose place is kept after they leave the rail (a retry, a double press)
PRESSES = 32
STEPS = 30                                            # how many steps Back can take
_LOCK = threading.RLock()
_first = builtins.next                                # `next` below is the walk's Next
_PRESSES = OrderedDict()                              # press id -> the Answer it got: a repeated press is that answer, no second line


# ── the line ────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────
def view(store, st=None):
    """The selected view belongs to the phone cursor, including between incoming turns."""
    if not seat(): return 'all'
    return (state(store) if st is None else st).get('view') or 'all'


def line(items: list, store=None, st=None) -> list:
    rows = full_line(items)
    mode = view(store, st) if store is not None else 'all'
    if mode == 'all': return rows
    from . import phone_walk
    return phone_walk.filtered(store, rows, mode)


def full_line(items: list) -> list:
    """The rows the walk stands on, in the rail's own drawing order: everything the rail draws but For later (rows Remind me put away,
    rule 5) and rows still being triaged. Nothing else filters it - if the rail draws a row, the walk can stand on it. Watching is walked
    (the owner, 2026-11-02: Watch it "should keep it on the walk") - it sits below Tasks, so the walk reaches it after them (watch.py)."""
    # ...SORTED ONCE A PRESS (2026-12-10): a move, its words (_present) and where it stands (_stand) each asked for the line of the same
    # rows, and a quiet Next sorted the whole rail five times - 19,283 order keys, most of its 65 ms. The line of the rows last asked is kept
    # ...AND ITS ORDER KEYS KEPT WITH IT (keys_of; the owner, 2026-12-14: "next is still not instant why?"): Back and Next made the key of
    # every row on the rail again, twice a press, to find the row above and below - 700-1,000 keys a press on top of the sort's own
    # ...AND A ROW OF THE LAST LINE KEEPS ITS KEY (the owner, 2026-12-14: "all buttons instant"): a close answers off the line it had less the
    # row it closed - a new list of the same rows - and every row's key was made again for it. The last line holds its rows, so a row met
    # again here is that same row, its key the one made for it
    global _LINE
    if (hit := _LINE)[0] is items and hit[1] == len(items or ()): return hit[2]
    had = {id(r): k for r, k in zip(hit[2], hit[3])}
    keyed = sorted(((had.get(id(r)) or funnel.order_key(r), r) for r in items or () if not r.get('settling') and lanes.level_of(r) not in AWAY),
                   key=lambda kr: kr[0])
    ln = [r for _, r in keyed]
    _LINE = (items, len(items or ()), ln, [k for k, _ in keyed])
    return ln


def keys_of(ln: list) -> list:
    "The order key of each row of `ln`, in its order: the line's own, kept with it (line) - made here only for rows that are no line."
    return hit[3] if (hit := _LINE)[2] is ln else [funnel.order_key(r) for r in ln]


_LINE = (None, 0, [], [])                             # (the rows, how many, their line, its keys): one slot, swapped whole - never written in place


AWAY = ('later',)                                     # the section the walk never stands on: put away with a date
TASKS = ('task', 'watching')                          # a task's rows: Next leaves them on the rail, opening clears their +N


def _rows(store) -> list:
    """The rail as last built - the cached pile, the same one /api/funnel/pile serves; built only when something moved since. ...Or the
    line a walk move left in hand (_hold), while nothing but that move has written: a Next's own writes (the read, the badge, its line in
    the chat, the walk's place) emptied the pile's cache, and the next press rebuilt the whole rail for them - 0.5-0.7 s a press on a
    real home of 5,600 rows, twice a Next (2026-10-31). Spec 7.3: the walk reads the rail, it never builds it."""
    # ...and no older than the pile's own cache may be: a Later row comes due with nothing written
    if (hand := _in_hand(store)) is not None: return hand
    # ...AND BEFORE THIS RUN HAS BUILT ONE, THE RAIL HE SEES (funnel.kept, the last run's): the first build after a restart ran 11.7 s beside the
    # tasks the start warms, and Walk me through tasks waited it out (the owner, 2026-12-14: "walk me through tasks takes too long") - the walk
    # moves on the rows on his screen, the build wakes the page when done
    if (k := funnel.kept(store)) is not None:
        if not funnel.building(): threading.Thread(target=funnel.pile, args=(store,), daemon=True, name='taskuary-kept-rail').start()
        return list(k['items'])
    return list(funnel.pile(store)['items'])


def _in_hand(store) -> list | None:
    "The line a move held, while nothing that moves the rail was written since (_still) - None otherwise."
    # ...and a rail whose build began after the line was held has everything the line has: the built one is the rail from then on
    ok = (_HAND.get('store') is store and _HAND.get('mark') is not None and time.time() - _HAND['at'] < funnel.PILE_EVERY
          and funnel.began(store) <= _HAND['held'] and _still(store))
    return list(_HAND['rows']) if ok else None


def _current(store) -> list | None:
    "The rail as it stands now, where that is known without a build: the line in hand, or the pile's own cache while it is warm."
    if (hand := _in_hand(store)) is not None: return hand
    return list(funnel.cached_pile(store)['items']) if funnel.warm(store) else None


def _still(store) -> bool:
    """Nothing that moves the rail written since the line in hand was held: no write at all, or only the Assistant's own chat - a badge
    stamped, a line said on its dock task (funnel._chat_only, the pile's own reading of its cache). The badge "All read, next" wears is
    stamped after the move held its line, and the walk's peek built the whole rail again for it: 1.4 s a press (the owner, 2026-12-01)."""
    now, was = _mark(store), _HAND['mark']
    if now is None or now[1] != was[1]: return False
    if now[0] != was[0]:
        if not funnel._chat_only(store, was[0], now[0]): return False
        _HAND['mark'] = now
    return True


_HAND = {}
KNOWN_FOR = 300                                       # how old a held line a close may still answer off (_known); past it, the rail is built


def _known(store) -> list:
    """The rail as this process last knew it, never a build while it knows one: the line a move held (_hold) or the pile's cached build,
    the newer of the two, however much has been written since. A close answers off it (leave) - the row it closed taken out - and the
    page reads the rail behind the answer (MARK DONE TOOK ~45 S, the owner, 2026-11-09: a press built the whole rail twice, before
    and after its own close, each one 20-60 s on a busy home - the next task drew a minute after the press)."""
    # ...THE NEWER OF THE TWO by when each was taken, the build by when it began (_in_hand's own test) - never by the pile's cache, which
    # a write empties: a line held before triage finished a chat line won over the rail built since, the page drew the line at its
    # arrival place, and Next opened the batch below it - the line passed over (the owner, 2026-12-11: "fyi skipped first one??")
    if _HAND.get('store') is store and time.time() - _HAND['at'] < KNOWN_FOR and funnel.began(store) <= _HAND['held']:
        return list(_HAND['rows'])
    # ...and the rail last built, emptied from the cache by a write since: a busy agent writes every few seconds, so the cache was empty
    # at almost every press and Mark done waited out a whole build behind the Advisor's and the tabs' (67 s, 2026-11-09)
    last = funnel.known(store)
    return list(last['items']) if last else _rows(store)


def known_item(store, key: str) -> dict | None:
    """The item a key names, off the rail this process knows (_known) - where it has every row of it and no press changed one since
    (_moved); None otherwise, and never a build. The row on the table read back by every chat poll (concierge.restore_current) built
    the rail for its one key each time: 3-12 s a poll on a big home, behind every open (2026-12-09)."""
    if funnel.known(store) is None and not (_HAND.get('store') is store and time.time() - _HAND['at'] < KNOWN_FOR): return None
    rows = _known(store)
    got = [find(rows, k) for k in members_of(key)]
    return as_item(store, got) if got and all(got) and not any(_moved(store, r) for r in got) else None


def _mark(store):
    """Everything that moves the rail: a write anywhere (the store's dirty-row top) and the live workers (funnel.pile's own two checks)."""
    try: workers = funnel.workers_signature(funnel.observe())
    except Exception: workers = None
    top = funnel._rail_top(store)
    return None if top is None or workers is None else (top, workers)


def _moved(store, row: dict) -> bool:
    """Was this row's own task written since the rail this process knows was read, by more than what moves only a card (processing_rail
    .CARD_ONLY: what an agent at work writes every few seconds) - a press that changes what the row is, as his Trust does? It is then read
    on the rail as it stands (the phone, 2026-12-09: Trust answered "no longer held" over the same card, still held, Trust them its first
    choice). A write to any other task leaves the known row as good as it was."""
    marks = [m for m in ((_HAND.get('mark') or (None,))[0] if _HAND.get('store') is store else None,
                         funnel._CACHE.get('mark') if funnel._CACHE.get('store') is store else None) if m is not None]
    return bool(marks) and str(row.get('tid') or '').isdigit() and store.rail_task_moved(int(row['tid']), max(marks))


def _hold(store, rows):
    """The rows a move computed with its own effect applied, held as the rail until anything else writes - taken after the move's last
    write, so its own writes do not count against it."""
    _HAND.update(store=store, rows=list(rows), mark=_mark(store), at=time.time(), held=time.perf_counter())


def _is(row: dict, key: str) -> bool: return bool(key) and (row.get('key') == key or key in (row.get('aliases') or ()))


def find(rows, key):
    return _first((r for r in rows or () if _is(r, key)), None)
def _on_it(rows, key) -> bool:
    "Is the row `key` on `rows` - an FYI batch's every member? A batch is no row of its own, and its rows on the rail are a line to walk on."
    return all(find(rows, k) is not None for k in members_of(key))


def members_of(key: str) -> list:
    return [k for k in str(key)[5:].split(',') if k] if str(key or '').startswith('fyis:') else [key] if key else []


def batchable(row: dict) -> bool:
    """Read in an FYI batch: a plain FYI row. An idea is its own section and always walked alone (funnel.batchable)."""
    return lanes.level_of(row) == 'fyi' and funnel.batchable(row)


def kind_of(row: dict | None) -> str:
    """The effect Next has on a row, taken from its section WHEN IT WAS PUT ON SCREEN (3.5): `stays` under Tasks, `reads` under Reports,
    Advisor ideas and FYI - and an agent's finished task, though it sits in Tasks (2026-11-02) - `stays` under Watching too, `none` for a
    For later row or a closed task opened by name."""
    if not row: return 'none'
    if row.get('kind') in ('agentdone', 'fyis'): return 'reads'
    level = lanes.level_of(row)
    # ...a CLOSED TASK opened by name is `none` whatever lane its card speaks through (a closed task's card reads as its last message, FYI):
    # taken for an FYI, Next read it - and once he had typed it open again, its agent at work, Next took it off the rail (the owner, live)
    # ...news FILED onto a closed task is no closed task: it is its message, with no task id (processing_unread.filed_news), read by Next as FYI
    if row.get('closed') and (level == 'task' or row.get('tid')): return 'none'
    return 'stays' if level in TASKS else 'none' if level in AWAY else 'reads'


def _arrival(store, item: dict):
    """A task opened by name that is not on the rail is placed under Tasks by its arrival (funnelPile.pulledRow is the page's mirror)."""
    tid = item.get('tid')
    if not tid: return item.get('arrived_at')
    from .processing_unread import arrival
    return arrival(store, store.get_task(int(tid)) or {'TaskId': int(tid)}, store.list_messages(int(tid))) or item.get('arrived_at')


def _tuple(at): return tuple(at) if at is not None else None


def place_of(store, key: str, st: dict = None, rows: list = None):
    """(first, last) - where a row sits on the line, as order keys. A row not on the rail still has a place: the row on screen keeps the
    one it was put up at, a row the walk stood on lately keeps its own, and a task opened by name is placed by its arrival under Tasks."""
    st = st if st is not None else state(store)
    rows = rows if rows is not None else _rows(store)
    if not key: return None
    if str(key).startswith('fyis:'):
        got = [p for p in (place_of(store, k, st, rows) for k in members_of(key)) if p]
        if got: return (min(p[0] for p in got), max(p[1] for p in got))
    # the row on screen keeps the place it was put up at, even where it has moved since: closed by its agent, made a task by
    # Put it on my list, a task's mail filed as FYI by Not a task - Next goes on from where the walk stood (5: "a row changes section")
    if st.get('on') and (key == st['on'] or key in (st.get('members') or ())) and st.get('first'):
        return (_tuple(st['first']), _tuple(st['last']))
    r = find(rows, key)
    if r is not None: return (funnel.order_key(r),) * 2
    if key in (st.get('places') or {}): return tuple(_tuple(x) for x in st['places'][key])
    it = funnel.item_for_key(store, key) or _lookup(store, key)     # a task or a message by its own rows first: never the whole history
    if not it: return None
    if it.get('tid') and not find(rows, it.get('key')):
        it = {**it, 'order_band': 2, 'deferred': False, 'watching': False, 'arrived_at': _arrival(store, it)}
    return (funnel.order_key(it),) * 2


def _lookup(store, key: str) -> dict | None:
    """The item a key names, read or not, on the rail or not - never the whole rail rebuilt for it (funnel.next_item's keyed build)."""
    if str(key).startswith('fyis:'): return funnel.batch_item(store, key)
    # ...and a message by its own id whatever became of it: a Search pick, a #msg= link (funnel.message_item)
    try: return funnel.next_item(store, key, include_surfaced=True) or funnel.message_item(store, key)
    except Exception as e:
        logger.debug(f'railwalk: {key} could not be looked up - {e}'); return None


def _below(ln: list, place, skip=()) -> int | None:
    """Where Next goes: the row below, and at the bottom nothing - the walk's end (rules 2 and 6). A row's +N says on the rail what landed
    on it since he looked; it never moves the walk (spec 7.1). Next at the bottom went back up to the first row with a +N (2026-11-18), and
    the owner's Next on his last FYI landed on the task he had open, its sender having written again (the owner, 2026-11-30)."""
    return _first((n for n, (r, k) in enumerate(zip(ln, keys_of(ln))) if k > place and not any(_is(r, s) for s in skip)), None)


def _batch(store, ln: list, n: int) -> list:
    "The rows put up together from ln[n] down: FYI reads a handful at once (3.2). Never across a section's edge; an idea is always alone."
    if not batchable(ln[n]): return [ln[n]]
    out = ln[n:n + funnel.fyi_batch_size(store)]
    return out[:_first((i for i, r in enumerate(out) if not batchable(r)), len(out))]


def as_item(store, rows: list) -> dict:
    """One row as itself; a handful of FYI as ONE item (funnel.batch_item's shape), so words said about it land on something."""
    if len(rows) == 1: return funnel._present_one(store, rows[0])
    key = 'fyis:' + ','.join(r['key'] for r in rows)
    return funnel._present_one(store, funnel._item(key, 'fyis', 'fyi', f"{len(rows)} fyi", who='', when=rows[0].get('when'),
                                                   since=rows[0].get('since'), channel=rows[0].get('channel'),
                                                   why='people told you things; nothing to do', items=[dict(r) for r in rows],
                                                   members=[r['key'] for r in rows]))


# ── whose walk ──────────────────────────────────────────────────────────────────────────────────────────────────────────────────────
_SEAT = contextvars.ContextVar('railwalk_seat', default=None)


def seat() -> str:
    """WHOSE WALK THIS IS: the desk's ('') or one phone chat's own ('channel:chat'). Each has its own row on screen and its own place, and
    nothing one does moves the other (the owner, 2026-11-23: they shared one, so an answer on the phone moved the desk to another task, the
    phone's next turn said its agent was "not the one on the table", and the phone's Next measured from the desk's place). A phone turn's
    chat is remote_assistant.asking(); a look that speaks to a chat unasked names it (seated)."""
    if (s := _SEAT.get()) is not None: return s
    from . import remote_assistant
    h = remote_assistant.asking()
    return f"{h['channel']}:{h['chat']}" if h and h.get('chat') else ''


@contextmanager
def seated(s: str):
    tok = _SEAT.set(s or '')
    try: yield
    finally: _SEAT.reset(tok)


def _key() -> str: return f'{KEY}:{s}' if (s := seat()) else KEY


# ── the state ───────────────────────────────────────────────────────────────────────────────────────────────────────────────────────
def _blank() -> dict: return {'v': 1, 'on': None, 'step': None, 'steps': [], 'members': [], 'first': None, 'last': None, 'kind': 'none', 'ended': False, 'places': {}}


def state(store) -> dict:
    """This seat's walk (3.3): the row on screen, kept even after that row has left the rail."""
    try: st = json.loads(store.get_setting(_key()) or 'null')
    except (ValueError, TypeError): st = None
    if not isinstance(st, dict) or st.get('v') != 1: st = _blank()
    return st


def _write(store, st: dict):
    places = st.get('places') or {}
    if len(places) > PLACES: st['places'] = dict(list(places.items())[-PLACES:])
    store.set_setting(_key(), json.dumps(st, default=str), 'system')
    for k in LEGACY_KEYS:
        if store.get_setting(k): store.set_setting(k, '', 'system')


def on(store) -> str: return str(state(store).get('on') or '')


def _same(step: dict | None, item: dict) -> bool:
    "Is this step of his that very item - by its key, another of its keys, or its task? A report or an idea is itself, never the task it names."
    made = lambda k: k in ('report', 'idea')
    return bool(step) and (_is(item, step['key']) or bool(step.get('tid')) and step['tid'] == item.get('tid') and not made(step.get('kind')) and not made(item.get('kind')))


def _leave_step(st: dict):
    "What was on screen is a step behind now - Back's next."
    if st.get('step'): st['steps'] = [*(st.get('steps') or []), st['step']][-STEPS:]
    st['step'] = None


def _forget(st: dict, item: dict):
    "He closed it: Back passes over it (the owner, 2026-12-26: \"it went back to closed task.. something is wrong\")."
    if _same(st.get('step'), item): st['step'] = None
    st['steps'] = [x for x in st.get('steps') or [] if not _same(x, item)]


def _put(st: dict, item: dict, rows: list, place=None):
    """`item` on screen at its place: Next measures from its last member; what stood there is a step behind (Back); its effect class as it is
    now (3.5)."""
    if not _same(st.get('step'), item): _leave_step(st)
    if st.get('steps') and _same(st['steps'][-1], item): st['steps'].pop()     # ...what was between them is closed: one item is one step
    st['step'] = {'key': item['key'], 'title': str(item.get('title') or '')[:120], 'tid': item.get('tid'), 'kind': item.get('kind')}
    keys = members_of(item['key']) if item.get('kind') == 'fyis' else [item['key']]
    first, last = place or ((funnel.order_key(find(rows, keys[0]) or item), funnel.order_key(find(rows, keys[-1]) or item)))
    st.update(on=item['key'], members=keys, first=list(first), last=list(last), ended=False,
              kind='reads' if item.get('kind') == 'fyis' else kind_of(find(rows, item['key']) or item))
    places = st.setdefault('places', {})
    for k in {item['key'], *keys, *(item.get('aliases') or ())}:
        places.pop(k, None); places[k] = [list(first), list(last)]


# ── answers ─────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────
def answer_hash(out: dict) -> str:
    """What an Answer puts on the screen: the prepared one (peek) and the committed one are compared by it (rule 7)."""
    item = out.get('item') or {}
    shown = {'key': item.get('key'), 'say': out.get('say'), 'chips': out.get('chips'), 'options': out.get('options'), 'over': out.get('over')}
    return hashlib.sha256(json.dumps(shown, sort_keys=True, default=str).encode()).hexdigest()


def _walk(store, st: dict, rows: list) -> dict:
    """Where the walk stands on `rows`: {on, members, ended, reads, behind, below} - `below` the key Next would bring, `behind` what Back
    would ({key, title, tid}). Every Answer carries it, off the rows the move held (rule 7), and peek reads the same: one pass over one line."""
    ln = line(rows, store, st)
    if st.get('on') or st.get('ended'):
        last = _tuple(st.get('last'))
        b = (0 if ln else None) if last is None else _below(ln, last, skip=st.get('members') or ())
    else: b = 0 if ln else None
    # `reads`: Next on the row on screen reads it and it leaves the rail (rule 4, its kind as it was put up) - so the page takes it off at
    # the press, not when the answer lands: a slow answer held a read FYI batch in its heading's count, an idea passed on the rail (2026-11-01)
    return {'on': st.get('on'), 'members': st.get('members') or [], 'ended': bool(st.get('ended')), 'reads': st.get('kind') == 'reads',
            'behind': (st.get('steps') or [None])[-1], 'below': as_key(store, ln, b) if b is not None else None,
            # ...`top`: the row Walk me through puts up (start: row 0, wherever the walk stands) - drawn at its press, from the end page too
            'top': as_key(store, ln, 0) if ln else None}


def as_key(store, ln, n) -> str:
    rows = _batch(store, ln, n)
    return rows[0]['key'] if len(rows) == 1 else 'fyis:' + ','.join(r['key'] for r in rows)


def _answer(store, st, rows, out: dict, hold: bool = True) -> dict:
    """The move's Answer, its `rows` the rail with the move's own effect in it: held (_hold) for the next move, so the move's own writes -
    made by now, `out` included - never cost the next press a rebuild. `hold=False`: rows that lack the row put up (read alone, open) are
    no line to walk on - the next move reads the rail as built."""
    _hold(store, rows) if hold else _HAND.clear()
    out = {**out, 'walk': _walk(store, st, rows)}
    out['answer_hash'] = answer_hash(out)
    return out


def _dock(store, actor):
    from . import general
    return general.dock_task(store, actor)[0]['TaskId']


def _present(store, item, actor, *, picked, record=True, llm=None, rows=None):
    """The row's words, chips and card (concierge.present_turn). A PRESS ON THE DESK WRITES NO LINE (the owner, 2026-12-14: "Instant is the
    goal for every freaking button" - of the Assistant's line on a move: "I don't care about the dumb assistant. It's just a way to
    navigate"): "Next up: TQ-0001." was kept in the Assistant's chat, copied onto the task it named and kept against it once more - three
    writes a move, a quarter of its time, and the copy on the task moved that task's chat (store.CHAT_INPUTS), so the read the page held of
    it ahead of the press was let go by the press itself and every Next waited on the task read again. The row on the table is the walk's
    own state (state), read from there on a reload. A line is kept where the chat IS the screen or his words asked for the move: a phone
    (it has no card), a turn he typed (concierge._TURN), a model wording it."""
    from . import concierge
    record = record and (llm is not None or not concierge.routes() or concierge._TURN.get() is not None)
    return concierge.present_turn(store, item, actor=actor, picked=picked, record=record, llm=llm, left=max(0, len(line(rows or [], store)) - len(item.get('members') or [item.get('key')])))   # how many besides this one


def _end(store, st, rows, actor, record=True):
    from . import concierge
    # Exhausting one view does not mean the entire queue is empty.
    remaining = line(rows, store, st) or full_line(rows)
    return concierge.end_turn(store, remaining, actor=actor, write=record)


def _remember(press, out):
    if not press: return out
    _PRESSES[press] = out
    while len(_PRESSES) > PRESSES: _PRESSES.popitem(last=False)
    return out


def _again(press):
    return _PRESSES.get(press) if press else None


# ── the calls ───────────────────────────────────────────────────────────────────────────────────────────────────────────────────────
def start(store, actor: str = 'owner', press: str = None, llm=None, *, view='all') -> dict:
    """The Walk button, words asking for a walk, a walk again: the TOP row of the line on screen (a batch when it is FYI). Reads nothing."""
    with _LOCK:
        if (hit := _again(press)): return hit
        st, rows, was = _blank(), _rows(store), state(store)
        st.update(step=was.get('step'), steps=was.get('steps') or [])     # ...a walk begun again is a step like any: Back is what he was on
        if seat() and view != 'all': st['view'] = view
        st['started'] = datetime.now().strftime('%Y-%m-%d %H:%M:%S')     # which walk this is: the phone names an urgent arrival once a walk
        ln = line(rows, store, st)
        if not ln:
            _leave_step(st); st.update(ended=True); _write(store, st)
            return _remember(press, _answer(store, st, rows, _end(store, st, rows, actor)))
        item = as_item(store, _batch(store, ln, 0))
        _put(st, item, rows)
        _write(store, st)
        return _remember(press, _answer(store, st, rows, _present(store, item, actor, picked=False, llm=llm, rows=rows)))


def reset(store):
    """A new chat - his, or a relaunch's: the old table is forgotten and nothing is put up (the Walk button starts at the top). Read stays read."""
    with _LOCK: _write(store, _blank())


def _his_again(store, row: dict) -> bool:
    """Whether the task `row` speaks for is his move NOW: the row is as it was put up, and since then its agent may have asked again, or
    new mail opened the task it had finished (2026-12-28: moving on read it all the same, and took it off the rail). A report or an idea is itself, whatever
    its task does. An agent still at its last words on a task that is done is no reason (2026-12-30: his Next took the row off and it came straight back): what it
    asks of him brings the task up again by itself."""
    from . import card
    if not (tid := row.get('tid')) or row.get('kind') in ('report', 'idea'): return False
    t = store.get_task(int(tid)) or {}
    return row.get('kind') == 'agentdone' and t.get('Status') not in ('done', 'dropped') or bool(card.waiting(store, int(tid), trust=False))


def read_rows(store, rows, keys, batch: bool, actor: str) -> list:
    "What his moving on reads of `keys`, the rows he was shown, as they stand on `rows` now -> the rail keys it read."
    read = []
    with store.one_write() if hasattr(store, 'one_write') else _null():           # ...as the task stands in the write that reads it, never as it stood before
        for k in keys:
            row = find(rows, k)
            if row is not None and _his_again(store, row): continue
            # ...a member made a task by Should be a task is that task now, under Tasks: the batch's read is not its read (2026-11-03)
            if row is None or (batch and not batchable(row)): continue
            # ...with the mails folded under it, from the row in hand: the rail's cache is gone after the first member's settle
            try: funnel.settle(store, row['key'], 'surfaced', actor, note=row.get('sig'), read=True, thread=row.get('thread') or []); read.append(row['key'])
            except Exception as e: logger.debug(f'railwalk: {k} was not read - {e}')
    return read


def _effect(store, st, rows, frm, actor, dock):
    """Next's effect on the row it leaves (3.5): `reads` reads every member still on the rail - it leaves; `stays` writes nothing but the
    "Next" badge; `none` nothing at all. A row no longer there is not read. Returns the rail keys it read."""
    from . import concierge
    if not frm: return []
    held = frm == st.get('on') or frm in (st.get('members') or ())
    keys = (st.get('members') or members_of(frm)) if held else members_of(frm)
    batch = len(keys) > 1 or str(frm).startswith('fyis:')
    # ...a batch the walk no longer holds (the phone moved the shared walk) is still a batch: no rail row carries its key, and found by
    # it, it read as `none` - the desk's Next left it unread and the page gave it back
    kind = st.get('kind') if held else kind_of({'kind': 'fyis'} if batch else find(rows, frm))
    read = read_rows(store, rows, keys, batch, actor) if kind == 'reads' else []
    # ...A CLOSED TASK'S NEW MAIL IS ANOTHER ROW (processing_unread.filed_news), and it was in the chat he just read: leaving the task by Next
    # reads it too. Next read nothing there, so the task he had walked past stood on the rail again, press after press (the owner, 2026-12-31)
    if kind == 'none' and (news := [r for r in rows if r.get('filed') and r.get('kept_on')]):
        tid = (_lookup(store, frm) or {}).get('tid')
        if mine := [r['key'] for r in news if tid and int(r['kept_on']) == int(tid)]: read = read_rows(store, rows, mine, False, actor)
    try: concierge._stamp_next(store, dock, st.get('on') if held else frm)
    except Exception as e: logger.debug(f'railwalk: no badge for {frm} - {e}')
    return read


class _null:
    def __enter__(self): return self
    def __exit__(self, *a): return False


def _one(store, llm=None):
    """A MOVE IS ONE TRANSACTION (store.one_write; design-gaps 3: Next committed 7 times, Back 6): the read of the row it leaves, its badge,
    its line in the chat and the walk's place land at once or not at all. Never around a model's answer: the store's lock is held throughout
    - so the rail is read BEFORE it (next, back), never built in it: a build under the store's lock held every other writer behind it, and
    on a cold rail read no row at all - Next with nothing on screen said "Nothing's waiting." over a full rail (2026-12-10)."""
    return store.one_write() if llm is None and hasattr(store, 'one_write') else _null()


def next(store, from_key: str = None, actor: str = 'owner', press: str = None, read=(), llm=None, effect: bool = True, rows: list = None) -> dict:
    """The row directly below the one the page had on screen (`from_key`; with none, the stored one), after the effect of leaving it.
    A key no longer on the rail still resolves - through the stored place. At the bottom: item None, ended. Pressed again there with nothing
    new below, the same end answer and no new line. `read`: rows the owner was reading on a page over the table (the Reports page, 2026-10-30)."""
    with _LOCK:
        if (hit := _again(press)): return hit
        # ...its writes one transaction (_one); the rail it stands on is read before it - never built under the writer's lock - and the
        # answer's own reads (the walk beside it, _answer) come after its commit, as does a walk that starts at the top instead
        # `rows`: the line a close already holds (leave) - a press never waits on a rail build (2026-11-09)
        rows = list(rows) if rows is not None else _rows(store)
        with _one(store, llm): out = _next(store, from_key, actor, read, llm, effect, rows)
        return _remember(press, start(store, actor, llm=llm) if out is None else _answer(store, *out))


def _next(store, from_key, actor, read, llm, effect, rows):
    "`next`'s move: (the walk's state, the rail with the move in it, what it says) - None where the walk starts at the top instead."
    st = state(store)
    frm = from_key or st.get('on')
    if not frm and not st.get('ended'): return None
    place = (_tuple(st.get('first')), _tuple(st.get('last'))) if not frm else place_of(store, frm, st, rows)
    if place is None or place[1] is None:
        logger.debug(f'railwalk: {frm} has no place - the walk starts at the top')
        return None
    dock = _dock(store, actor)
    gone = _effect(store, st, rows, frm, actor, dock) if effect and frm else []
    for k in read or ():
        row = find(rows, k)
        if row is not None:
            try: funnel.settle(store, row['key'], 'surfaced', actor, read=True, thread=row.get('thread') or []); gone.append(row['key'])
            except Exception as e: logger.debug(f'railwalk: {k} on the page over the table was not read - {e}')
    # ...what was read has left the rail: taken off the rows in hand, never the whole rail rebuilt to see it gone
    if gone: rows = [r for r in rows if r['key'] not in set(gone)]
    ln = line(rows, store, st)
    n = _below(ln, place[1], skip=members_of(frm))
    if n is None:
        was_end = st.get('ended') and not frm
        _leave_step(st)
        st.update(ended=True, on=None, members=[], first=list(place[0]), last=list(place[1]), kind='none')
        _write(store, st)
        return st, rows, {**_end(store, st, rows, actor, record=not was_end), 'read': gone}
    item = as_item(store, _batch(store, ln, n))
    _put(st, item, rows)
    _write(store, st)
    # ...`read`: the rail rows this press read - the page took them off at the press, and puts back only what is not here (a read that
    # failed), never on the strength of a rail built before it
    return st, rows, {**_present(store, item, actor, picked=False, llm=llm, rows=rows), 'read': gone}


def back(store, from_key: str = None, actor: str = 'owner', press: str = None, key: str = None) -> dict:
    """What was on screen just before this one, as it was (rule 3). Writes nothing but the walk's own place: no read, no mark, no badge, nothing
    reopened (the owner, 2026-10-30: "if you click back it's not read only next"). `key`: the step the page went back to, drawn at its press -
    several presses are several steps, each its own. With none (the phone, his words), the last of this seat's own. Nothing behind: nothing moves."""
    with _LOCK:
        if (hit := _again(press)): return hit
        # BACK ANSWERS OFF THE RAIL ALREADY KNOWN, as Next, a click and a close do (_known): built here whenever anything was written since
        # - an agent at work writes every few seconds - Back was 217 ms, 576 at worst, of which the build was all but 40 (2026-12-10)
        st, rows = state(store), _known(store)
        steps, item, row = list(st.get('steps') or []), None, None
        at = _first((i for i in range(len(steps) - 1, -1, -1) if steps[i]['key'] == key), None) if key else None
        if at is not None: steps = steps[:at + 1]
        elif key: steps.append({'key': key})
        while steps and item is None:
            k = steps.pop()['key']
            row = find(rows, k); item = as_item(store, [row]) if row is not None else _lookup(store, k)
            if key: break
            # ...a step whose thing is gone is no step, nor is the row his words were said on
            if item and _is(item, from_key): item = None
        if item is None and key:
            from . import concierge
            return _remember(press, _answer(store, st, rows, concierge.missing_turn(store, key, actor)))
        if item is None: return _remember(press, _answer(store, st, rows, {'item': None, 'say': '', 'options': [], 'chips': [], 'top': True}))
        with _one(store):
            st.update(step=None, steps=steps)
            _stand(store, st, item, row, rows)
            _write(store, st)
            out = _present(store, item, actor, picked=True, rows=rows)
        return _remember(press, _answer(store, st, rows, out, hold=_on_it(rows, item['key'])))


def _stand(store, st, item, row, rows, at: str = None):
    "`item` on screen, `row` its rail row: at `at`'s place, its own, or - off the rail - where its arrival puts it, and Next there reads no task."
    _put(st, item, rows, place=place_of(store, at, st, rows) if at else place_of(store, item['key'], st, rows) if row is None else None)
    if row is None and item.get('tid') and kind_of(item) != 'reads': st['kind'] = 'none'


def open(store, key: str, actor: str = 'owner', press: str = None, llm=None, at: str = None, record: bool = True, back: bool = False) -> dict:
    """A rail click, a name, a link, a section heading (its first row), the Board's open, a search hit: that row on screen at its place.
    Reads nothing (rule 4) - but a task opened clears its "+N" (Q1): what landed on it has now been seen; it stays where it is.
    `at`: the row whose place it takes - Put it on my list keeps the new task on the table, and Next and Back go on from the report's
    place (3.5, W49). `record=False`: the row put on screen with no line in the chat - the caller words it (concierge.set_current).
    `back`: a search pick reopens a closed task. Other results come back unread."""
    with _LOCK:
        if (hit := _again(press)): return hit
        # THE CLICK ANSWERS OFF THE RAIL ALREADY KNOWN, as a close does (leave): the row he clicked is on the rail his page drew, and the
        # rail is read again behind the answer. Built here whenever anything had written since - a working agent writes every few seconds -
        # each open waited out a whole build, holding the walk against the page's own read of the rail (7-8 s an open on a big home,
        # 2026-12-09). Only a row that rail does not have (a name, a link, a search hit) is looked for on the rail as it stands
        st, rows = state(store), _known(store)
        row = find(rows, key)
        # ...nor one a press has changed since (_moved) - asked only where the row is drawn from this answer (`record`). A row that rail does
        # not have - a task he has just started, a name, a link - is read alone (_lookup) and placed by its arrival (place_of), never the
        # whole rail built for it: the open of a task just started waited out a whole build, 5-8 s on a big home (2026-12-09)
        if row is not None and record and _moved(store, row): rows = _rows(store); row = find(rows, key)
        # ...A CLOSED TASK PICKED IN SEARCH IS REOPENED (the owner, 2026-12-16): its row on the rail (an unread agent result) is a closed card
        # whose Next would dismiss it, so the task is read afresh as the open task it becomes
        if back and row and row.get('tid') and (store.get_task(row['tid']) or {}).get('Status') in ('done', 'dropped'):
            rows = [r for r in rows if r is not row]
            key, row = f"task:{row['tid']}", None
        # ...AND A SEARCH PICK IS THAT CLICK (the owner, 2026-12-11: "when you search and load task from search it takes a long time"): what it
        # brings back (funnel.bring_back) is read alone and placed as any row the rail does not have - it built the whole rail twice, to look
        # for the row and again after bringing it back, ~1 s on a big home where the same click answered in ~0.15. The page reads the rail behind
        brought = row is None and back and funnel.bring_back(store, key)
        item = as_item(store, [row]) if row is not None else _lookup(store, key)
        if not item:
            from . import concierge
            return _remember(press, _answer(store, st, rows, concierge.missing_turn(store, key, actor)))
        # ...but not an agent's finished task: that read is its whole read, and it would leave the rail under the open (the owner, 2026-09-24:
        # "it disappears instead of staying on sidebar until next") - it stays in Tasks until Next reads it (2026-11-02)
        # ...nor one just brought back: it came back unread, to stay until he reads it
        if row is not None and not brought and lanes.level_of(row) in (*TASKS, *AWAY) and row.get('kind') != 'agentdone':
            try: funnel.settle(store, row['key'], 'surfaced', actor, note=row.get('sig'), read=True)
            except Exception as e: logger.debug(f'railwalk: the +N on {key} was not cleared - {e}')
        _stand(store, st, item, row, rows, at)
        _write(store, st)
        return _remember(press, _answer(store, st, rows, _present(store, item, actor, picked=True, llm=llm, rows=rows, record=record), hold=_on_it(rows, key)))


def top(store) -> dict | None:
    """The row a walk starts on, as an item - read only: what `start` would put up, with nothing written."""
    ln = line(_rows(store), store)
    return as_item(store, _batch(store, ln, 0)) if ln else None


def section(store, level: str, actor: str = 'owner', press: str = None) -> dict:
    """A section heading clicked: its first row - FYI's handful, as Next reads them - and Next walks on down the rail past the section's end (Q6: no "Reports done." stop)."""
    if view(store) != 'all': reset(store)
    rows = _rows(store)
    first = _first((r for r in (line(rows) if level not in AWAY else rows) if lanes.level_of(r) == level and not r.get('settling')), None)
    if not first: return {'item': None, 'say': '', 'options': [], 'chips': [], 'walk': _walk(store, state(store), rows)}
    under = [r for r in rows if lanes.level_of(r) == level and not r.get('settling')]
    return open(store, as_item(store, _batch(store, under, 0))['key'], actor, press)


HOW = {'done': 'task.complete', 'note': 'task.complete', 'remind': 'task.defer', 'not_task': 'task.not_a_task', 'not_ours': 'message.file',
       'removed': 'task.not_a_task', 'put_on_list': 'task.create_from_message', 'watch': 'task.watching'}


def _badge(store, op, actor):
    """The press worn on its card, from the server, so a reload draws it - what the operations road the buttons took before did
    (concierge.receipt_turn, press=True): a close made through the walk went past it, and Mark done folded bare (2026-10-31)."""
    if not op: return
    from . import concierge, live as live_bus
    try: concierge.receipt_turn(store, op, actor, table=True, press=True); live_bus.emit(live_bus.CHAT)
    except Exception as e: logger.debug(f'railwalk: no badge for {op.get("id")} - {e}')


def _settle_unmoved(store, item: dict, actor: str):
    """A card's Done on the row on screen. On an FYI batch, only the members still in FYI: one made a task since by Should be a task is that
    task now, under Tasks (the owner, 2026-11-03) - the batch's All read never marks it a second time."""
    if item.get('kind') != 'fyis': return funnel.settle(store, item['key'], 'done', actor)
    moved = {k for i in item.get('items') or () if not batchable(i) for k in (i['key'], *(i.get('aliases') or ()))}
    if ks := [k for k in members_of(item['key']) if k not in moved]: funnel.settle(store, 'fyis:' + ','.join(ks), 'done', actor)


def _closed(store, item: dict) -> bool:
    "The item's task is closed, or its close is on its way (writeup). What has no task is closed by the press that put it away."
    from . import writeup
    return not item.get('tid') or writeup.closing(int(item['tid'])) or (store.get_task(int(item['tid'])) or {'Status': 'dropped'}).get('Status') in ('done', 'dropped')


def _act(store, item: dict, how: str, actor: str, note: str = None, until: str = None) -> dict:
    """The act `how` names, through the existing operation (3.6) - the same road the page's buttons take, so the demo runs it locally."""
    from . import concierge, operations
    if how == 'sent':
        if not item.get('tid'): return {'closed': False}
        out = concierge.close_after_send(store, int(item['tid']), actor)
        return {'closed': out.get('status') in ('done', 'dropped'), 'kept': out.get('kept_open')}
    if how in ('all_read', 'next'): return {'closed': True, 'read': True}
    # ...the act ran on its own road already (the task page's write-up, a hand-off, a fold, a typed put-down, a proposal): only the move,
    # and the row closed exactly when it has left the line - so a kept-open row is re-presented, never walked past
    # ...and a row whose close is on its way - Mark done on a live agent writes it up first, then closes it (writeup.py) - has left too
    # (the owner, 2026-11-08: "tasks are still coming back after mark done ... the walk does not work"): read while the write-up ran, the
    # task was still on the line, the walk re-presented it, and the page went back to the task just closed
    if how == 'left':
        # ...a task closed, or closing, is known from the task itself: the line was built again only to see it gone (2026-11-09)
        if item.get('tid') and _closed(store, item): return {'closed': True}
        return {'closed': not find(line(_known(store), store), item['key'])}
    # ...a card's own Done (an FYI batch's All read, a reply sent from its card): the row settled, nothing behind it closed
    if how == 'settle': _settle_unmoved(store, item, actor); return {'closed': True}
    # ...Remind me through the picker's own road (remind.set_reminder): its agent-open refusal and its receipt stay the same
    if how == 'remind' and item.get('tid'):
        from . import remind
        out = remind.set_reminder(store, int(item['tid']), until, actor)
        _badge(store, operations.record_direct(store, 'task.defer', int(item['tid']), {'until': until or 'none'}, actor, out), actor)
        return {'closed': True, 'outcome': out}
    if how == 'done' and item.get('kind') in ('agentdone', 'report', 'fyis') or (how == 'done' and not item.get('tid')):
        _settle_unmoved(store, item, actor); return {'closed': True}
    kind = HOW.get(how)
    if not kind: raise ValueError(f'unknown leave: {how}')
    target = item.get('mid') if kind in ('message.file', 'task.create_from_message') else item.get('tid')
    if not target:
        funnel.settle(store, item['key'], 'done', actor); return {'closed': True}
    t = store.get_task(int(target)) if kind.startswith('task.') and kind != 'task.create_from_message' else None
    if t and t.get('Status') in ('done', 'dropped') and how != 'remind': return {'closed': True, 'already': True}
    params = ({'note': note} if note else {}) if kind == 'task.complete' else {'until': until} if kind == 'task.defer' \
        else {'learn': False} if kind == 'message.file' else {'kind': 'task'} if kind == 'task.create_from_message' else {}
    done = concierge.run_proposal(store, operations.propose(store, kind, int(target), params, actor), actor)
    if done.get('status') != 'done': raise RuntimeError(done.get('error') or f'{kind} did not run')
    if how != 'put_on_list': _badge(store, done, actor)
    o = done.get('outcome') or done.get('result') or {}
    return {'closed': how != 'put_on_list', 'made': o.get('taskId') or o.get('task_id') or o.get('tid'), 'outcome': o}


def leave(store, key: str, how: str, actor: str = 'owner', press: str = None, note: str = None, until: str = None, away: bool = False) -> dict:
    """Mark done, Close with a note, a Send that closes, Remind me, Watch it, Not a task, Not ours, Remove on the row on screen: the act, and IN THE
    SAME CALL the row that was directly below it (rule 5). An act that did not close it - a Send that kept the task open - leaves the same
    row on screen, re-presented. Put it on my list keeps the new task on the table; Next and Back still measure from the report's place.
    `away`: the page's table is on ANOTHER row by now - the owner opened one while this close was on its way (a write-up being filed, a
    send's beat). The act runs and nothing moves: the walk stays on the row he is on, and no row is presented over it."""
    with _LOCK:
        if (hit := _again(press)): return hit
        if how in ('all_read', 'next'):
            if not away: return _remember(press, next(store, key, actor, rows=_known(store)))
            st, rows = state(store), _known(store)
            read = _effect(store, st, rows, key, actor, _dock(store, actor))
            return _remember(press, _answer(store, st, [r for r in rows if r['key'] not in set(read)], {'item': None, 'away': True, 'read': read}))
        # THE PRESS ANSWERS OFF THE RAIL ALREADY KNOWN (2026-11-09): the row, its place and the row below it come from the line in hand
        # (_known), and the rail is built again behind the answer - by the page's own read - never inside it
        st, rows = state(store), _known(store)
        item = find(rows, key)
        # ...a task or a message off the line is read from its own rows (item_for_key): next_item's keyed miss builds the whole history, 8 s
        # ...and an FYI batch whose every line is on the rail as it stands now is made of them: looked up, its lines were carded off a build of
        # the rail (0.2 s). Never off an older line: a line made a task since is that task now, and the batch's read is not its read
        now = _current(store) if item is None and str(key).startswith('fyis:') else None
        held = [find(now, k) for k in members_of(key)] if now is not None else []
        item = as_item(store, [item]) if item is not None else funnel.batch_item(store, key, now) if held and all(held) \
            else (funnel.item_for_key(store, key) or _lookup(store, key))
        if not item: raise LookupError(f'nothing to leave: {key}')
        place = place_of(store, key, st, rows)
        done = _act(store, item, how, actor, note, until)
        if how != 'left': funnel.invalidate()
        # ...the line as the close left it: the rows in hand without the row closed (and a batch's members), a kept-open row looked up again
        gone = {key, *members_of(key), *(item.get('aliases') or ())}
        rows = [r for r in rows if not any(_is(r, k) for k in gone)] if done.get('closed') and how != 'put_on_list' else _known(store)
        # ...`shut`: he closed it, so Back passes over it. Read, put away with a date, watched or handed to an agent, it can be gone back to
        if shut := bool(done.get('closed')) and how not in ('settle', 'put_on_list') and _closed(store, item): _forget(st, item)
        if away:
            closed = done.get('closed') and how != 'put_on_list'
            if shut: _write(store, st)
            return _remember(press, _answer(store, st, rows, {'item': None, 'away': True, 'read': sorted(gone) if closed else [], 'shut': shut,
                                                              **({} if closed else {'kept': done.get('kept') or []}),
                                                              **({'left': done['outcome']} if done.get('outcome') else {})}))
        if how == 'put_on_list' and done.get('made'):
            made = _lookup(store, f"task:{int(done['made'])}")
            if made:
                _put(st, made, rows, place=place); st['kind'] = 'none'; _write(store, st)
                return _remember(press, _answer(store, st, rows, _present(store, made, actor, picked=True, rows=rows)))
        if not done.get('closed'):
            fresh = _lookup(store, key) or item
            _put(st, fresh, rows, place=place); _write(store, st)
            return _remember(press, _answer(store, st, rows, {**_present(store, fresh, actor, picked=True, record=False, rows=rows), 'kept': done.get('kept') or []}))
        st.update(on=key, members=members_of(key), first=list(place[0]), last=list(place[1]))
        _write(store, st)
        _hold(store, rows)                            # ...and Next below goes on from that same rail, never a second build of it
        # ...with what the act said (a removed task's Undo line, a reminder's warning) riding along for the page to draw
        # ...and `read` is what THIS press took off - the row and a batch's members. Next's own (none: effect=False) read as "nothing was read",
        # and the page gave an FYI batch's "All read, next" rows back until the next rail read (the owner, 2026-11-09: "then puts them back up")
        return _remember(press, {**next(store, key, actor, effect=False, rows=rows), 'read': sorted(gone), 'shut': shut,
                                 **({'left': done['outcome']} if done.get('outcome') else {})})


def peek(store, actor: str = 'owner', rows=None) -> dict:
    """Pure: {on, ended, below, behind} for the row on screen - `below` the key `next` would bring, `behind` the step `back` would. Names,
    never Answers: the page draws only what a move answers, and reads these to grey Back and Next (one pass over the line, spec 7.3).
    `rows`: the rail to read it on (the read's own, the last run's - funnel.kept); with none, the rail already known - never a build."""
    with _LOCK: return _walk(store, state(store), _known(store) if rows is None else rows)
