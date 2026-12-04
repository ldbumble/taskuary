"""What he can pick under the prompt box as he types (the owner, 2026-12-03: "it's not just suggesting next word but also action cards,
like email something ... where you can select action or people while typing").

ONE ROAD, ONE ANSWER: `chips(store, text, where, task_id, caret, rank)` -> {chips, ms, ranker, why?}. A chip is a THING from his world he
can put in the box as one unit (a token) - {kind, id, label, sub, span, score}:
- `action`: an act Taskuary can take on a connection he has connected (the catalogue's own `actions` per card, a calendar on a mail card,
  and Taskuary's own report, dashboard and routine) - never one his connections cannot do;
- `person`: someone he works with, by name and real address (peoplesearch.index - who wrote, who he wrote to, the org chart, the directory
  remembered), the ones he writes with most and lately first;
- `task`: his open tasks, by ref and title; `file`: the files of the task the box is in; `note`: his Hub notes.
`span` is where the words it matched stand in his line ([start, end)); the box swaps them for the token. Picking writes, sends and runs
nothing: Enter sends his line, and the tokens in it ride as facts the task's agent hears (`facts`) - it does the work and raises the one
card for his press.

ONE SETTING (the owner, 2026-12-04): Suggestions by - a decision-model card switched on with a key (TypeSafe Jev, SubQ Snap), by name,
or Off. A chat model is too slow for typing. Nothing is picked for him: no card picked, or the card off, is no list.

TWO STEPS, NEVER A BLANK LIST:
(a) `rank=False`, every keystroke: candidates by plain prefix match on the words under the caret, from pools read once and kept until his
    world changes - no model, a few ms. '@' narrows to people, '/' to actions; otherwise every kind, at most MAX_CHIPS.
(b) `rank=True`, once per pause in his typing: the same candidates, ordered by his card (decide.ask - one typed question per candidate,
    calibrated probabilities in one parallel pass, its own door scrubs the state). Below FLOOR a chip goes - all of them, and the list
    goes: he is writing, not picking. A card that errs or is slower than JEV_WAIT leaves (a)'s order, said in `why` - never an empty list
    for its failing. It is a third party: refused while HIPAA AI is his engine.
"""
import re, threading, time
from concurrent.futures import ThreadPoolExecutor, TimeoutError as Late
from loguru import logger

BY = 'suggest_by'                     # 'off' | 'connector:<id>' - the decision-model card his suggestions come by
OFF = 'off'
MAX_CHARS = 400
MAX_CHIPS = 12                        # things in the list at most
PER_KIND = {'action': 6, 'person': 6, 'system': 3, 'task': 4, 'file': 3, 'note': 3}
JEV_WAIT, FLOOR = 0.6, 0.05           # the decision model's answer is used only within this; a chip under FLOOR goes
RANKED_CAP = 64                       # pauses whose order is kept: the same words and things are never asked twice
_LOCK = threading.Lock()


def card(store):
    "The decision-model card his suggestions come by - one switched on with a key, the one he picked - else None: Off."
    from . import decide
    v = str(store.get_setting(BY) or '')
    return next((c for c in decide.cards(store, keyed=True) if v == f"connector:{c['ConnectorId']}"), None)


def _stamp(store) -> tuple:
    "What the pools read, as one small read: the connectors' change count, the tasks', the memory's and the newest message."
    row = store._one("""SELECT (SELECT Gen FROM change_gen WHERE Tbl='connector') c,
                               (SELECT IFNULL(MAX(UpdatedAt),'') || '/' || COUNT(*) FROM task) t,
                               (SELECT IFNULL(MAX(UpdatedAt),'') || '/' || COUNT(*) FROM memory_line) m,
                               (SELECT MAX(MessageId) FROM message) n""") or {}
    return tuple(row.values()) if isinstance(row, dict) else tuple(row or ())


def forget() -> None:
    with _LOCK: _POOLS.clear(); _RANKED.clear()


def hipaa(store) -> bool:
    "Whether HIPAA AI is his engine: an AI card of that kind is on. Then nothing he types goes to a hosted service."
    return any(c.get('Active') and c.get('Type') == 'hipaa_ai' for c in store.list_connectors())


# ---- the things he can pick: pools read once, kept until his world changes -------------------------------------------------------
# An act is found by its label, its card's name and the words of its kind - matched by the start of a word, nothing judged here: which
# one he is reaching for is the decision model's to weigh (b).
KIND_WORDS = {'email': ('email', 'mail', 'reply', 'send', 'write'), 'chat': ('message', 'chat', 'send', 'dm'),
              'post': ('post', 'share', 'publish'), 'tracker': ('issue', 'ticket', 'bug', 'comment'),
              'record': ('bill', 'pay', 'expense', 'invoice', 'record')}
CALENDAR = ('outlook', 'gmail')                     # the mail cards whose calendar Taskuary writes (calwrite)
MEETING = ('meeting', 'Schedule a meeting', ('meeting', 'meet', 'schedule', 'invite', 'calendar', 'call'))
OWN_ACTS = (('report', 'Report', ('report',)), ('dashboard', 'Dashboard', ('dashboard', 'chart')),
            ('routine', 'Routine', ('routine', 'schedule', 'every', 'daily', 'weekly', 'recurring')))
KINDS = ('action', 'person', 'system', 'task', 'file', 'note')
SAID = {'action': 'the act', 'person': 'the person', 'system': 'the connection', 'task': 'the task', 'file': 'the file', 'note': 'the Hub note'}
_POOLS, _RANKED, POOL_TTL = {}, {}, 60.0


def _words(s) -> list: return re.findall(r'[a-z0-9]+', str(s or '').lower())


def actions(store) -> list:
    """Every act his connections can take now, once each: [{kind, id, label, sub, on, words}]. From the catalogue's own `actions` of each
    connected card, a meeting where a mail card's calendar is connected, and Taskuary's own report, dashboard and routine."""
    from . import connectorcatalog as cc
    by = {}
    def add(aid, label, on, more=()):
        a = by.setdefault(aid, {'kind': 'action', 'id': aid, 'label': label, 'on': [], 'words': set(_words(label)) | set(more)})
        if on not in a['on']: a['on'].append(on); a['words'] |= set(_words(on))
    live = cc.connected(store)
    for c in live:
        card, name = cc.by_type(c['Type']) or {}, str(c.get('Name') or '').strip() or (cc.by_type(c['Type']) or {}).get('title') or c['Type']
        for a in card.get('actions') or []:
            k = a.get('kind')
            if k == 'email': add('email', 'Email', name, KIND_WORDS['email'])
            elif k in ('chat', 'post'): add(f"{k}:{c['Type']}", f"{'Message' if k == 'chat' else 'Post'} on {name}", name, KIND_WORDS[k])
            elif a.get('tool') and a.get('press'): add(f"{c['Type']}:{a['tool']}", f"{a['press']} on {name}", name, KIND_WORDS.get(k, ()))
    for c in live:
        if c['Type'] in CALENDAR: add(MEETING[0], MEETING[1], str(c.get('Name') or '').strip() or c['Type'], MEETING[2])
    for aid, label, more in OWN_ACTS: add(aid, label, 'Taskuary', more)
    return [{**a, 'sub': 'on ' + ', '.join(a['on']), 'words': sorted(a['words'])} for a in by.values()]


def systems(store) -> list:
    """His connected systems an agent can read or act in with a tool - a database, a mailbox, a tracker - one each, by its own name
    (the owner, 2026-12-04: "it does not have connectors? meaning it can't pull with a tool?"). AI and decision cards are not systems."""
    from . import connectorcatalog as cc, decide
    from .llm import AI_TYPES
    out = []
    for c in cc.connected(store):
        if c['Type'] in AI_TYPES or decide.is_decision(c['Type']): continue
        card = cc.by_type(c['Type']) or {}
        name, title = str(c.get('Name') or '').strip() or card.get('title') or c['Type'], card.get('title') or c['Type']
        out.append({'kind': 'system', 'id': str(c['ConnectorId']), 'label': name, 'sub': f'{title} connection' if title != name else 'connection',
                    'words': sorted(set(_words(name)) | set(_words(title)) | {w for m in card.get('match') or () for w in _words(m)})})
    return out


def _tasks(store) -> list:
    rows = store._rows("""SELECT TaskId, Title FROM task WHERE IFNULL(SourceRef,'') <> 'assistant:dock'
                          AND Status IN ('open','in_progress','waiting') ORDER BY UpdatedAt DESC LIMIT 300""")
    from .store import task_ref
    return [{'kind': 'task', 'id': str(r['TaskId']), 'label': f"{task_ref(r['TaskId'])} {' '.join(str(r['Title'] or '').split())[:70]}".strip(),
             'sub': 'open task', 'words': _words(r['Title']) + ['tq', str(r['TaskId']), f"tq{r['TaskId']}", task_ref(r['TaskId']).lower().replace('-', '')]} for r in rows]


def _notes(store) -> list:
    try: rows = store.lore_posts(limit=200, sort='top')
    except Exception: return []
    return [{'kind': 'note', 'id': str(r['LoreId']), 'label': ' '.join(str(r['Title'] or '').split())[:70], 'sub': f"Hub · {r.get('Topic') or 'note'}",
             'words': _words(r['Title']) + ['hub', 'note']} for r in rows if r.get('Title')]


def _people(store) -> list:
    from . import peoplesearch
    try: rows = sorted(peoplesearch.index(store)[0].values(), key=lambda r: (peoplesearch._rank(r), str(r.get('last') or '')), reverse=True)
    except Exception as e: logger.debug(f'suggest: people not read - {e}'); return []
    out = []
    for r in rows:
        e = str(r.get('to') or '')
        local, _, dom = e.partition('@')
        if not local or not dom: continue                # ...a chat handle is no address to write to
        out.append({'kind': 'person', 'id': e, 'label': str(r.get('name') or '').strip() or e, 'sub': e,
                    'words': _words(r.get('name')) + _words(local) + _words(r.get('company')) + _words(dom.split('.')[0])})
    return out


def _files(store, task_id) -> list:
    if not task_id: return []
    from . import outputs
    try: rows = outputs.task_files(store, int(task_id))
    except Exception: return []
    return [{'kind': 'file', 'id': str(f.get('path') or f.get('id') or ''), 'label': str(f.get('name') or 'a file'), 'sub': 'file of this task',
             'words': _words(f.get('name'))} for f in rows if not f.get('chrome') and (f.get('path') or f.get('id'))]


def pools(store, task_id=None) -> dict:
    """{kind: [things]}, read once and kept while nothing they read moved (the same stamp as the facts) and for at most a minute - one
    set for the store; the files are the task's own, kept by task the same way."""
    stamp, now = _stamp(store), time.monotonic()
    def held(key, read):
        with _LOCK:
            got = _POOLS.get(key)
            if got and got[0] == stamp and now - got[1] < POOL_TTL: return got[2]
        val = read()
        with _LOCK:
            if len(_POOLS) > 32: _POOLS.clear()
            _POOLS[key] = (stamp, now, val)
        return val
    got = held((id(store), ''), lambda: {'action': actions(store), 'person': _people(store), 'system': systems(store), 'task': _tasks(store),
                                         'note': _notes(store)})
    return {**got, 'file': held((id(store), str(task_id)), lambda: _files(store, task_id)) if task_id else []}


# ---- what is under the caret --------------------------------------------------------------------------------------------------
_TRIGGER = re.compile(r'(?:^|(?<=\s))([@/])([^\s@/]*(?: [^\s@/]+){0,2})$')
TRIGGERS = {'@': 'person', '/': 'action'}
RUN_WORDS = 4                        # 'reply to Erin Bl': the act four words back, the person at the caret


def under(text: str, caret: int, skip=()) -> tuple:
    """(only, [(start, end, words, at_caret)]) - the runs of words before the caret that a thing may stand for. '@' or '/' starting a word narrows to
    people or acts, its run from the mark to the caret (empty lists them all). Else every run among the last RUN_WORDS words, the caret's
    word in each that ends at it (`at_caret`) - after a space, none is; a word inside a token (`skip`: its [start, end)) is never one."""
    before = text[:caret]
    end = caret + len(re.match(r'\S*', text[caret:]).group(0))           # ...the caret inside a word: the whole word goes
    if m := _TRIGGER.search(before):
        if not any(s <= m.start(1) < e for s, e in skip): return TRIGGERS[m.group(1)], [(m.start(1), end, m.group(2), True)]
    if not before: return None, []
    cut = max([e for s, e in skip if e <= caret] or [0])
    ws = [(w.start(), w.end()) for w in re.finditer(r'\S+', before) if w.start() >= cut][-RUN_WORDS:]
    typing = not before[-1].isspace()            # ...after a space no word is at the caret: the words before it may still name an act or a person
    runs = []
    for i in range(len(ws)):
        for j in range(i, len(ws)):
            here = typing and j == len(ws) - 1
            s0, e0 = ws[i][0], (end if here else ws[j][1])
            q = text[s0:e0]
            # ...a word he is typing counts from two letters; one he typed before it from three ('to', 'a' find nothing)
            if j == i and len(''.join(_words(q))) < (2 if here else 3): continue
            runs.append((s0, e0, q, here))
    return None, runs


def _own(text: str, s0: int, e0: int, label: str) -> int:
    """Where a pick's token starts in the run [s0, e0): at the first of the run's last words that each start a word of its LABEL - only the words
    that are the start of its name go ('erin bl' -> Erin Blake). A word that found it by meaning stays his (the owner, 2026-12-04: 'send' became
    Email - "it should keep the words before it"): where none does, the token goes after the run, his words kept."""
    lw, ws = _words(label), [(m.start() + s0, m.group(0).lower()) for m in re.finditer(r'[A-Za-z0-9]+', text[s0:e0])]
    k = len(ws)
    while k and any(x.startswith(ws[k - 1][1]) for x in lw): k -= 1
    return ws[k][0] if k < len(ws) else e0


def _fit(q: list, words) -> int:
    "Each word of the run must start one of the thing's words: a whole word 3, the start of one 2. 0 = it does not fit."
    total = 0
    for w in q:
        if w in words: total += 3
        elif any(x.startswith(w) for x in words): total += 2
        else: return 0
    return total


def candidates(store, text: str, caret: int = None, task_id=None, picked=(), skip=(), settled: bool = True) -> list:
    """(a): the things the words under the caret may stand for, plain order - a stronger and longer fit first, then the earlier words, then
    acts, people, tasks, files, notes - at most MAX_CHIPS (PER_KIND each). Each with its `span` and a plain `score` in 0..1.
    `settled=False` (a keystroke, nothing narrowed): acts and people only - a task, file or note waits for his pause, where the decision model weighs it (in
    prose a title came up under every word that started one, and went with the next key - the intent-box recording)."""
    caret = len(text) if caret is None else max(0, min(int(caret), len(text)))
    only, runs = under(text, caret, [tuple(x)[:2] for x in skip or () if len(tuple(x)) >= 2])
    if not runs: return []
    have, pool = {f"{p.get('kind')}:{p.get('id')}" for p in picked or () if isinstance(p, dict)}, pools(store, task_id)
    best = {}
    for kind in ([only] if only else KINDS if settled else ('action', 'person', 'system')):
        for n, thing in enumerate(pool.get(kind) or []):
            if f"{kind}:{thing['id']}" in have or (kind == 'task' and thing['id'] == str(task_id or '')): continue     # ...nor the task he is in
            for s0, e0, q, here in runs:
                qw = _words(q)
                if not qw:                               # ...a bare '@' or '/': all of that kind, in their own order
                    f = 1
                elif not (f := _fit(qw, thing['words'])): continue
                # ...words he typed before the one at his caret name an act or a person, and only whole ('the' finds nothing; 'email' its act)
                elif not here and (kind not in ('action', 'person', 'system') or f < 3 * len(qw)): continue
                # ...and a task, file or note from four letters on, where nothing narrowed the list: typing 'the' or 'si' in a sentence
                # brought up a list of titles under every word (the intent-box recording)
                elif not only and kind in ('task', 'file', 'note') and len(qw[-1]) < 4: continue
                k = (kind, thing['id'])
                rank = (f * 10 + len(qw) * 5, -s0, -KINDS.index(kind), -n)
                if k not in best or rank > best[k][0]:
                    a0 = s0 if only else _own(text, s0, e0, thing['label'])      # ...an '@' or '/' pick takes its mark too
                    best[k] = (rank, {**{x: thing[x] for x in ('kind', 'id', 'label', 'sub')}, 'span': [a0, e0], 'match': text[a0:e0]})
    out, count = [], {}
    for rank, c in sorted(best.values(), key=lambda x: x[0], reverse=True):
        if not only and count.get(c['kind'], 0) >= PER_KIND[c['kind']]: continue      # ...one kind asked for: the whole list is its
        count[c['kind']] = count.get(c['kind'], 0) + 1
        out.append({**c, 'score': rank[0]})
        if len(out) >= MAX_CHIPS: break
    top = max([c['score'] for c in out] or [1]) or 1
    return [{**c, 'score': round(c['score'] / top, 2)} for c in out]


# ---- (b) the decision model orders them ---------------------------------------------------------------------------------------
JEV_HIPAA = 'The decision model is a third party - not used while HIPAA AI is your engine; suggestions keep their plain order'
NO_CARD = ('Suggestions come only from a decision-model card - TypeSafe Jev or SubQ Snap - switched on with its key under Connections; '
           'a chat model is too slow for typing. None is on yet.')
_JEV = ThreadPoolExecutor(max_workers=6, thread_name_prefix='suggest-rank')    # the decision model's calls
ASK = 'Is the owner, typing the words in the state into his work assistant, reaching for this thing to put in them?'


def rank_card(store) -> tuple:
    "(his card, with its key, '') to rank with, or (None, why not)."
    if hipaa(store): return None, JEV_HIPAA
    c = card(store)
    full = (store.get_connector(int(c['ConnectorId']), with_secret=True) or {}) if c else {}
    return (full, '') if full.get('Secret') else (None, NO_CARD)


def knob_notes(store) -> dict:
    """What Settings draws for the one row on this install now: {BY: {Options, OptionLabels, Note?, Link?}} - Off and each decision-model
    card switched on with a key, by its name; with none, the row says so and links to Connections; under HIPAA AI, that it orders nothing."""
    from . import decide
    have = decide.cards(store, keyed=True)
    out = {'Options': [OFF, *[f"connector:{c['ConnectorId']}" for c in have]],
           'OptionLabels': {OFF: 'Off', **{f"connector:{c['ConnectorId']}": decide.label(c) for c in have}}}
    if not have: out |= {'Note': NO_CARD, 'Link': 'connections'}
    elif hipaa(store): out |= {'Note': JEV_HIPAA + '.'}
    return {BY: out}


def state(store, text: str, task_id=None) -> str:
    "What the decision model reads: his line so far, and in a task its title and its newest message's subject and sender - short."
    out = [f'HE IS TYPING: {text.strip()}']
    if task_id:
        try:
            t = store.get_task(int(task_id))
            if t: out.append(f"IN HIS TASK: {' '.join(str(t.get('Title') or '').split())[:120]}")
            m = store._one('SELECT Subject, FromName, FromEmail FROM message WHERE TaskId=? ORDER BY SentAt DESC LIMIT 1', (int(task_id),))
            if m: out.append(f"ITS NEWEST MESSAGE: {' '.join(str(m.get('Subject') or '').split())[:120]} - from {m.get('FromName') or m.get('FromEmail') or ''}")
        except (TypeError, ValueError): pass
    return '\n'.join(out)


_ASKING = threading.BoundedSemaphore(4)     # ...decision-model calls in flight at once: a slow one never piles up a queue of stale pauses


def order(store, text: str, task_id, things: list, ask=None) -> tuple:
    "(things in the decision model's order, its card type, '') - or (things as they were, 'plain', why) where none is his, it errs or is slow."
    if not things: return things, 'plain', ''
    card, why = rank_card(store)
    if not card: return things, 'plain', why
    st = state(store, text, task_id)
    key = (st, tuple(f"{c['kind']}:{c['id']}" for c in things))
    if (got := _RANKED.get(key)) is None:
        from . import decide
        qs = {f'c{i}': (ASK, f"He is reaching for {SAID[c['kind']]}: {c['label']}") for i, c in enumerate(things)}
        if not _ASKING.acquire(blocking=False): return things, 'plain', 'the decision model is still answering earlier pauses - plain order'
        try: fut = _JEV.submit(ask or decide.ask_card, card, st, qs, 2)
        except Exception: _ASKING.release(); raise
        fut.add_done_callback(lambda _f: _ASKING.release())
        try: got = {k: p for k, (_yes, p) in fut.result(timeout=JEV_WAIT).items()}
        except Late: fut.cancel(); return things, 'plain', f'{decide.label(card)} took longer than {int(JEV_WAIT * 1000)} ms - plain order'
        except Exception as e: return things, 'plain', f'{decide.label(card)} did not answer ({type(e).__name__}) - plain order'
        if len(_RANKED) >= RANKED_CAP: _RANKED.pop(next(iter(_RANKED)))
        _RANKED[key] = got
    scored = sorted(((float(got.get(f'c{i}', 0.0)), -i, c) for i, c in enumerate(things)), key=lambda x: x[:2], reverse=True)
    # ...a bare '@' or '/' asked for the whole list: ordered, nothing dropped
    whole = all(c.get('match') in TRIGGERS for c in things)
    # ...and where the decision model finds him reaching for none of them, there is no list: he is writing words, not picking
    kept = [{**c, 'score': round(p, 2)} for p, _i, c in scored if whole or p >= FLOOR]
    return kept, card['Type'], ''


# ---- the answer ---------------------------------------------------------------------------------------------------------------

def chips(store, text: str, where: str = 'box', task_id=None, caret=None, rank: bool = False, picked=(), skip=(), ask=None) -> dict:
    """{chips, ms, ranker, why?}. Off (no card picked, or his card off): none. `rank=False`: (a) alone, at once. `rank=True` (a pause): (a)
    in his card's order."""
    t0 = time.perf_counter()
    text, rk, why = str(text or '')[:MAX_CHARS], 'plain', []
    def done(out: list) -> dict:
        res = {'chips': out, 'ranker': rk, 'ms': round((time.perf_counter() - t0) * 1000, 1), **({'why': '; '.join(why)} if why else {})}
        (logger.debug if rank else logger.trace)(f"suggest {where} {'rank' if rank else 'match'}: {len(out)} chips by {rk} in {res['ms']} ms{' - ' + res['why'] if why else ''}")
        return res
    if not card(store): why.append('off'); return done([])
    things = candidates(store, text, caret, task_id, picked, skip, settled=rank)
    if not rank: return done(things)
    things, rk, w = order(store, text, task_id, things, ask)
    if w: why.append(w)
    return done(things)


# ---- what his picks tell the agent ----------------------------------------------------------------------------------------------

def facts(store, picked, task_id=None) -> str:
    """His picks as facts his line carries to its agent, one a line - each read again from the store, never taken from the page: an act
    his connections no longer take, a person nobody knows, a task, file or note that is not there is left out."""
    from . import peoplesearch
    from .store import TYPED_REF, task_ref
    lines, seen = [], set()
    for p in picked or ():
        if not isinstance(p, dict): continue
        kind, pid = str(p.get('kind') or ''), str(p.get('id') or '').strip()
        if (kind, pid) in seen or not pid: continue
        seen.add((kind, pid))
        line = ''
        if kind == 'action':
            a = next((a for a in actions(store) if a['id'] == pid), None)
            if a: line = f"[{a['label']}] the act: {a['label']} - {'Taskuary' if a['on'] == ['Taskuary'] else ', '.join(a['on']) + ' connected'}"
        elif kind == 'person':
            r = peoplesearch.index(store)[0].get(pid.lower())
            if r: line = f"[{p.get('label') or r.get('name') or r['to']}] the person: {(r.get('name') or '').strip() or r['to']} <{r['to']}>"
        elif kind == 'system':
            c = next((c for c in systems(store) if c['id'] == pid), None)
            if c: line = f"[{c['label']}] the connection: {c['label']} ({c['sub']}) - its tools read it"
        elif kind == 'task':
            m = TYPED_REF.fullmatch(pid)
            t = store.get_task(int(m.group(1))) if m else None
            if t: line = f"[{p.get('label') or task_ref(t['TaskId'])}] the task {task_ref(t['TaskId'])}: {' '.join(str(t.get('Title') or '').split())}"
        elif kind == 'file':
            f = next((f for f in _files(store, task_id) if f['id'] == pid), None)
            if f: line = f"[{f['label']}] the file: {f['id']}"
        elif kind == 'note' and pid.isdigit():
            n = store.lore_get(int(pid))
            if n: line = f"[{p.get('label') or n['Title']}] the Hub note #{n['LoreId']}: {' '.join(str(n.get('Title') or '').split())}"
        if line: lines.append(line)
    return '\n'.join(lines)
