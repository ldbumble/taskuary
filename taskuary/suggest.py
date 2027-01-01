"""What he can pick under the prompt box as he types (the owner, 2026-12-03: "it's not just suggesting next word but also action cards,
like email something ... where you can select action or people while typing").

ONE ROAD, ONE ANSWER: `chips(store, text, where, task_id, caret, rank)` -> {chips, ms, ranker, why?}. A chip is a THING from his world he
can put in the box as one unit (a token) - {kind, id, label, sub, span, score}:
- `action`: an act Taskuary can take on a connection he has connected (the catalogue's own `actions` per card, a calendar on a mail card,
  and Taskuary's own report, dashboard and routine) - never one his connections cannot do;
- `person`: someone he works with, by name and real address (peoplesearch.index - who wrote, who he wrote to, the org chart, the directory
  remembered), the ones he writes with most and lately first;
- `task`: his open tasks, by ref and title; `file`: the files of the task the box is in; `note`: his Hub notes;
- `skill`: his skills switched on (skills.offered), by name; `routine`: his routines, reports and dashboards (workflows.setups), by title
  (the owner, 2026-12-04: "Shouldn't prompt completion include skills? and also routines") - each named with its kind word, so 'user
  management ski' finds and becomes 'user management skill';
- `system`: a connected system by its name; and its OWN STEPS (the owner, 2026-12-04: "it should have the tools related to the sql server since
  i'm asking about it no? ... meaning it should say query then table x.."): each read its card's tools take, as an act on it ('Query Finance
  SQL', 'Read issues on GitHub'), and its own OBJECTS (the owner, 2026-12-04: "it should work on all tools of course"): a database's
  tables, a tracker's projects, GitHub's repos, a drive's folders - `object`s, each by the connector's own word, listed by the connector's
  own read (connectorcatalog.lists, run on its executor). A connector that lists nothing offers its tools alone.
`span` is where the words it matched stand in his line ([start, end)); the box swaps them for the token. Picking writes, sends and runs
nothing: Enter sends his line, and the tokens in it ride as facts the task's agent hears (`facts`) - it does the work and raises the one
card for his press.

ONE SETTING (the owner, 2026-12-04): Suggestions by - a decision-model card switched on with a key (TypeSafe Jev, SubQ Snap), by name,
or Off. A chat model is too slow for typing. Nothing is picked for him: no card picked, or the card off, is no list.

CONTEXT, NOT LETTERS: the systems his WHOLE line points at (`named`: a token he picked, or its name, its card's title or its own `match`
words anywhere in his words) bring their own steps into the list whatever letters stand at the caret, and stand above a thing his letters
merely start; a fragment under three letters brings nothing by itself but a person ('on t' is no list of every act on T...).

TWO STEPS, NEVER A BLANK LIST:
(a) `rank=False`, every keystroke: candidates whose own NAME the word at his caret starts, from the start of one of its words (never its
    sub-text, a mail domain, a word list of what it means, nor mid-word - the owner, 2026-12-11: "I type something about sql and it completes
    stampli or some random thing.."), and the steps of the systems his line names,
    from pools read once and kept until his world changes - no model, a few ms. '@' narrows to people, '/' to actions; otherwise every kind,
    at most MAX_CHIPS. A system's objects are read from the cache only.
(b) `rank=True`, once per pause in his typing: the objects of the systems his line names are listed where the cache is old (`refresh`, off the
    keystroke, its own short wait), then the same candidates, judged against his whole line by his card (decide.ask - one typed question per candidate,
    calibrated probabilities in one parallel pass, its own door scrubs the state). Below FLOOR a chip goes - all of them, and the list
    goes: he is writing, not picking. A card that errs or is slower than JEV_WAIT leaves (a)'s order, said in `why` - never an empty list
    for its failing. It is a third party: refused while HIPAA AI is his engine.
"""
import json, re, threading, time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, TimeoutError as Late
from loguru import logger

BY = 'suggest_by'                     # 'off' | 'connector:<id>' - the decision-model card his suggestions come by
OFF = 'off'
MAX_CHARS = 400
MAX_CHIPS = 12                        # things in the list at most
PER_KIND = {'action': 6, 'person': 6, 'system': 3, 'object': 6, 'task': 4, 'file': 3, 'note': 3, 'skill': 3, 'routine': 3}
JEV_WAIT, FLOOR = 0.6, 0.05           # the decision model's answer is used only within this; a chip under FLOOR goes
RANKED_CAP = 64                       # pauses whose order is kept: the same words and things are never asked twice
_LOCK = threading.Lock()


# The gateway builds these generic priors once. No typed data or labels are sent for ranking.
LOCAL = 'gemini-decision-2'
SCORES = json.loads(Path(__file__).with_name('suggest_scores.json').read_text(encoding='utf-8'))['scores']


def card(store):
    "The decision-model card his suggestions come by - one switched on with a key, the one he picked - else None: Off."
    from . import decide
    v = str(store.get_setting(BY) or '')
    if v == LOCAL: return {'Type': LOCAL} if hipaa(store) else None
    return next((c for c in decide.cards(store, keyed=True) if v == f"connector:{c['ConnectorId']}"), None)


def _stamp(store) -> tuple:
    """What the pools read, as one small read: the connectors' change count, the tasks', the memory's, the newest message, his saved
    routines and reports - and the skills folder's own stamp (one stat, never a scan)."""
    row = store._one("""SELECT (SELECT Gen FROM change_gen WHERE Tbl='connector') c,
                               (SELECT IFNULL(MAX(UpdatedAt),'') || '/' || COUNT(*) FROM task) t,
                               (SELECT IFNULL(MAX(UpdatedAt),'') || '/' || COUNT(*) FROM memory_line) m,
                               (SELECT MAX(MessageId) FROM message) n,
                               (SELECT COUNT(*) || '/' || IFNULL(MAX(SourceId),0) || '/' || IFNULL(SUM(Active),0) || '/' || IFNULL(SUM(LENGTH(ConfigJson)),0)
                                FROM source WHERE Channel='report') r""") or {}
    from . import skills
    try: books = skills.folder().stat().st_mtime_ns
    except OSError: books = 0
    return (*(row.values() if isinstance(row, dict) else row or ()), books)


def forget() -> None:
    with _LOCK: _POOLS.clear(); _RANKED.clear(); _OBJECTS.clear()


def hipaa(store) -> bool:
    "Whether HIPAA AI is his engine: an AI card of that kind is on. Then nothing he types goes to a hosted service."
    return any(c.get('Active') and c.get('Type') == 'hipaa_ai' for c in store.list_connectors())


# ---- the things he can pick: pools read once, kept until his world changes -------------------------------------------------------
# A thing is found by its own NAMES only (`names`: [(words, anywhere)]) - the words he types at his caret start a word of one of them, in
# order: an act by the start of its label or a word of the system it is on, a person by a word of their name, a system by a word of its name,
# its card's title or its own `match` - never by a word list of what it means, its sub-text, a person's company or mail domain, nor mid-word
# (the owner, 2026-12-11: "I type something about sql and it completes stampli or some random thing.."). Which he is reaching for is (b)'s.
CALENDAR = ('outlook', 'gmail')                     # the mail cards whose calendar Taskuary writes (calwrite)
MEETING = ('meeting', 'Schedule a meeting')
OWN_ACTS = (('report', 'Report'), ('dashboard', 'Dashboard'), ('routine', 'Routine'))
OWN = 'Taskuary'
KINDS = ('action', 'person', 'system', 'object', 'task', 'file', 'note', 'skill', 'routine')
TITLED = ('task', 'file', 'note', 'skill', 'routine')     # things found by a title of his: offered at his pause, from four letters
SAID = {'action': 'the act', 'person': 'the person', 'system': 'the connection', 'object': 'the', 'task': 'the task', 'file': 'the file',
        'note': 'the Hub note', 'skill': 'his skill', 'routine': 'his'}
_POOLS, _RANKED, POOL_TTL = {}, {}, 60.0


def _words(s) -> list: return re.findall(r'[a-z0-9]+', str(s or '').lower())


def actions(store) -> list:
    """Every act his connections can take now, once each: [{kind, id, label, sub, on, words}]. From the catalogue's own `actions` of each
    connected card, a meeting where a mail card's calendar is connected, and Taskuary's own report, dashboard and routine."""
    from . import connectorcatalog as cc
    by = {}
    def add(aid, label, on):
        a = by.setdefault(aid, {'kind': 'action', 'id': aid, 'label': label, 'on': [], 'names': [(tuple(_words(label)), False)]})
        if on not in a['on']:
            a['on'].append(on)
            if on != OWN: a['names'].append((tuple(_words(on)), True))
    live = cc.connected(store)
    for c in live:
        card, name = cc.by_type(c['Type']) or {}, str(c.get('Name') or '').strip() or (cc.by_type(c['Type']) or {}).get('title') or c['Type']
        for a in card.get('actions') or []:
            k = a.get('kind')
            if k == 'email': add('email', 'Email', name)
            elif k in ('chat', 'post'): add(f"{k}:{c['Type']}", f"{'Message' if k == 'chat' else 'Post'} on {name}", name)
            elif a.get('tool') and a.get('press'): add(f"{c['Type']}:{a['tool']}", f"{a['press']} on {name}", name)
    for c in live:
        if c['Type'] in CALENDAR: add(*MEETING, str(c.get('Name') or '').strip() or c['Type'])
    for aid, label in OWN_ACTS: add(aid, label, OWN)
    return [{**a, 'sub': 'on ' + ', '.join(a['on'])} for a in by.values()] + reads(store)


def reads(store) -> list:
    """Each read a connected system's own tools take, as an act on it: a database's 'Query <its name>', another's 'Read <what> on <its name>' -
    every tool type its card runs (docsync._kinds) that is a read (scopes.kind_of). Found by its label's start ('query', 'read'); the system's name
    brings it by context (`named`), never as letters to swap: 'in Finance SQL' stays his words."""
    from . import databases, scopes
    from .docsync import _kinds
    out = []
    for s in systems(store):
        t = s['type']
        for k in _kinds({'Type': t}):
            if scopes.kind_of(k, {}) != 'read': continue
            what = (k[len(t):] if k.startswith(t) else k).strip('_').replace('_', ' ')
            label = f"Query {s['label']}" if k in databases.SQL else f"Read {what} on {s['label']}" if what else f"Read {s['label']}"
            out.append({'kind': 'action', 'id': f"read:{s['id']}:{k}", 'label': label, 'sub': f"read on {s['label']}", 'on': [s['label']],
                        'sys': s['id'], 'tool': k, 'names': [(tuple(_words(label)), False)]})
    return out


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
                    'type': c['Type'], 'names': [n for n in dict.fromkeys(' '.join(_words(x)) for x in (name, title, *(card.get('match') or ())))
                                                 if len(n) >= 3]})
    return out


def _title(title):
    return ' '.join(str(title or '').split())[:70]


def _tasks(store) -> list:
    rows = store._rows("""SELECT TaskId, Title FROM task WHERE IFNULL(SourceRef,'') <> 'assistant:dock'
                          AND Status IN ('open','in_progress','waiting') ORDER BY UpdatedAt DESC LIMIT 300""")
    from .store import task_ref
    return [{'kind': 'task', 'id': str(r['TaskId']), 'label': f"{task_ref(r['TaskId'])} {_title(r['Title'])}".strip(),
             'sub': 'open task', 'names': [(tuple(_words(f"{task_ref(r['TaskId'])} {_title(r['Title'])}")), True),
                       (tuple(_words(_title(r['Title']))), False),
                                           *(((x,), False) for x in (str(r['TaskId']), f"tq{r['TaskId']}", task_ref(r['TaskId']).lower().replace('-', '')))]} for r in rows]


def _notes(store) -> list:
    try: rows = store.lore_posts(limit=200, sort='top')
    except Exception: return []
    return [{'kind': 'note', 'id': str(r['LoreId']), 'label': _title(r['Title']), 'sub': f"Hub · {r.get('Topic') or 'note'}",
             'names': [(tuple(_words(_title(r['Title']))), True)]} for r in rows if r.get('Title')]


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
                    # ...by a word of their name; by the address only where '@' asks for people, or where there is no name
                    'names': [(tuple(_words(r.get('name'))), True)] if _words(r.get('name')) else [], 'at': [(tuple(_words(local)), True)]})
    return out


def _named(name: str, word: str) -> str:
    "A skill's or a routine's name as he picks it: its words, with its kind word after where the name does not say it ('user management skill')."
    n = ' '.join(re.sub(r'[-_]+', ' ', str(name or '')).split())[:70]
    return n if word in _words(n) else f'{n} {word}'.strip()


def _skills(store) -> list:
    from . import skills
    try: books = skills.offered(store)
    except Exception as e: logger.debug(f'suggest: skills not read - {e}'); return []
    return [{'kind': 'skill', 'id': b['slug'], 'label': _named(b.get('title') or b['slug'], 'skill'), 'sub': ' '.join(b['description'].split())[:80],
             'names': [(tuple(_words(_named(b.get('title') or b['slug'], 'skill'))), True), (tuple(_words(b['slug'])), True)]} for b in books]


def _routines(store) -> list:
    from . import workflows
    try: rows = workflows.setups(store)
    except Exception as e: logger.debug(f'suggest: routines not read - {e}'); return []
    return [{'kind': 'routine', 'id': r['id'], 'label': _named(r['title'], r['kind']), 'sub': f"{r['kind']} #{r['id']}", 'word': r['kind'],
             'names': [(tuple(_words(_named(r['title'], r['kind']))), True)]} for r in rows if r['title']]


def _files(store, task_id) -> list:
    if not task_id: return []
    from . import outputs
    try: rows = outputs.task_files(store, int(task_id))
    except Exception: return []
    return [{'kind': 'file', 'id': str(f.get('path') or f.get('id') or ''), 'label': str(f.get('name') or 'a file'), 'sub': 'file of this task',
             'names': [(tuple(_words(f.get('name'))), True)]} for f in rows if not f.get('chrome') and (f.get('path') or f.get('id'))]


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
                                         'note': _notes(store), 'skill': _skills(store), 'routine': _routines(store)})
    return {**got, 'file': held((id(store), str(task_id)), lambda: _files(store, task_id)) if task_id else []}


# ---- what his whole line points at -------------------------------------------------------------------------------------------
def _pairs(picked, skip) -> list:
    "His tokens as [(thing, [start, end] or None)] - the page sends both in its tokens' one order (suggest.js picked, skipOf)."
    ps = [p for p in picked or () if isinstance(p, dict)]
    sk = [tuple(x)[:2] for x in skip or () if len(tuple(x)) >= 2]
    return list(zip(ps, sk)) if len(ps) == len(sk) else [(p, None) for p in ps]


def _sys_of(p: dict) -> str:
    "The system a token of his stands on: the system itself, a read on it ('read:<id>:<tool>'), one of its objects ('<id>:<name>') - else ''."
    kind, pid = str(p.get('kind') or ''), str(p.get('id') or '')
    if kind == 'system': return pid
    if kind == 'action' and pid.startswith('read:'): return pid.split(':')[1]
    if kind == 'object': return pid.split(':', 1)[0]
    return ''


def named(store, text: str, picked=(), skip=()) -> list:
    """[the ids of his systems his line points at]: one a token of his stands on, and one his own words name anywhere in the line - its name,
    its card's title or a phrase of its card's own `match`, whole words. Plain reading of names, no model: which of their steps he is reaching
    for is (b)'s to judge."""
    spans = sorted(tuple(x)[:2] for x in skip or () if len(tuple(x)) >= 2)
    plain, at = [], 0
    for s0, e0 in spans: plain.append(text[at:max(at, s0)]); at = max(at, e0)
    said = f" {' '.join(_words(' '.join(plain) + ' ' + text[at:]))} "
    ids = [x for p, _ in _pairs(picked, skip) if (x := _sys_of(p))]
    ids += [s['id'] for s in pools(store)['system'] if any(f' {n} ' in said for n in s.get('names') or ())]
    return list(dict.fromkeys(ids))


_OBJECTS, OBJECT_TTL, OBJECT_WAIT, OBJECTS_MAX = {}, 300.0, 0.4, 50_000     # a system's listing is kept 5 min; a pause waits on it this long
_READ = ThreadPoolExecutor(max_workers=2, thread_name_prefix='suggest-objects')
_FETCHING = {}


def objects(store, sid) -> list:
    "[(word, name)] last listed by system `sid` itself - [] where none was read yet. Any age: `refresh` keeps it new."
    return (_OBJECTS.get((id(store), str(sid))) or (0, []))[1]


def _how(s: dict) -> dict:
    """How system `s` lists its objects (connectorcatalog.lists) - {} where it lists none, or where its listing is not a read of its own card:
    the listing runs unpressed, so only a read the connector's own executor does may run here."""
    from . import connectorcatalog as cc, scopes
    from .reports import REGISTRY, card_of
    how = cc.lists(s['type'])
    t = how.get('tool') or ''
    ok = t in REGISTRY and card_of(t) == s['type'] and scopes.kind_of(t, how.get('with') or {}) == 'read'
    return how if ok and how.get('word') and how.get('name') else {}


def _rows(body):
    "An executor's body as data: one JSON answer, or JSON lines (reports.rows_out)."
    if not isinstance(body, str): return body
    try: return json.loads(body)
    except ValueError: pass
    try: return [json.loads(x) for x in body.splitlines() if x.strip()]
    except ValueError: return []


def _at(x, path):
    "x's value at a dotted path, its keys in any case, a number the place in a list (Notion's title.0) - None where it is not there."
    for k in str(path or '').split('.') if path else ():
        if isinstance(x, list) and k.isdigit(): x = x[int(k)] if int(k) < len(x) else None; continue
        if not isinstance(x, dict): return None
        x = x.get(k, next((v for kk, v in x.items() if str(kk).lower() == k.lower()), None))
    return x


def _listing(store, s: dict, how: dict) -> list:
    "One listing read on the system's own executor (reports.REGISTRY, run_system's road), as [(word, name)] in its own order."
    from .reports import REGISTRY, resolve_cfg, pair, wide_rows
    limit = OBJECTS_MAX if how['word'] == 'table' else 500
    cfg = resolve_cfg(store, {**(how.get('with') or {}), 'type': how['tool'], 'connector_id': int(s['id']), 'max_rows': limit})
    # Use the catalogue itself, before the report summary's text cutoff.
    def read(request):
        with wide_rows():
            data = _at(_rows(pair(REGISTRY[how['tool']](request))[1]), how.get('rows'))
        return [data] if isinstance(data, dict) and not how.get('rows') else data
    if how['tool'] == 'mssql':
        from . import mssql
        rows = mssql.catalogue(cfg, read)
    else: rows = read(cfg)
    keys = how['name'] if isinstance(how['name'], list) else [how['name']]
    want = (how.get('where') or {}).items()
    out = []
    for r in rows if isinstance(rows, list) else ():
        if not isinstance(r, dict) or any((_at(r, k) is None) if v is True else (_at(r, k) != v) for k, v in want): continue
        if n := '.'.join(str(v) for k in keys if (v := _at(r, k)) not in (None, '')): out.append((how['word'], n))
    return list(dict.fromkeys(out))[:limit]


def refresh(store, ids, wait: float = OBJECT_WAIT) -> bool:
    """List the objects of each system among `ids` that lists its own (`_how`) where its listing is missing or older than OBJECT_TTL - its
    own read, on a thread of its own, waiting at most `wait` here: one still out fills the cache for the next pause."""
    now, futs = time.monotonic(), []
    by = {s['id']: s for s in pools(store)['system']}
    for sid in ids:
        s, key = by.get(str(sid)), (id(store), str(sid))
        if not s or not (how := _how(s)): continue
        got = _OBJECTS.get(key)
        if got and now - got[0] < OBJECT_TTL: continue
        with _LOCK:
            if (f := _FETCHING.get(key)) and not f.done(): futs.append(f); continue
            def read(s=s, how=how, key=key):
                try: val = _listing(store, s, how)
                except Exception as e: logger.debug(f'suggest: objects of {key[1]} not listed - {e}'); val = None
                # ...one that failed is tried again a minute on, its last listing kept
                _OBJECTS[key] = (time.monotonic(), val) if val is not None else (time.monotonic() - OBJECT_TTL + 60, objects(store, key[1]))
            _FETCHING[key] = f = _READ.submit(read)
        futs.append(f)
    end = time.monotonic() + wait
    for f in futs:
        try: f.result(timeout=max(0.0, end - time.monotonic()))
        except Exception: pass
    return any(not f.done() for f in futs)


def _catalogue_hits(rows, sid, query, have):
    # Rank the full catalogue before allocating chips. A match inside a compound
    # identifier (invoice in apInvoiceHistory) comes after exact and prefix hits.
    if not rows or rows[0][0] != 'table': return rows
    buckets = ([], [], [])
    limit = PER_KIND['object']
    for word, name in rows:
        full = name.lower()
        if query and query not in full and query != word: continue
        if f'object:{sid}:{name}' in have: continue
        short = full.rsplit('.', 1)[-1]
        rank = 0 if query in (short, full) else 1 if short.startswith(query) or full.startswith(query) else 2
        if len(buckets[rank]) < limit: buckets[rank].append((word, name))
        if not query and len(buckets[1]) == limit: break
    return [row for bucket in buckets for row in bucket][:limit]


def _objects_of(store, ids, query, have) -> list:
    by = {s['id']: s['label'] for s in pools(store)['system']}
    return [{'kind': 'object', 'id': f'{sid}:{n}', 'label': f'{w} {n}', 'sub': f'in {by.get(sid, "")}', 'sys': sid, 'word': w,
             'names': [(tuple(_words(f'{w} {n}')), True)]} for sid in ids for w, n in _catalogue_hits(objects(store, sid), sid, query, have)]


# ---- what is under the caret --------------------------------------------------------------------------------------------------
_TRIGGER = re.compile(r'(?:^|(?<=\s))([@/])([^\s@/]*(?: [^\s@/]+){0,2})$')
TRIGGERS = {'@': 'person', '/': 'action'}
RUN_WORDS = 4                        # 'reply to Erin Bl': the act four words back, the person at the caret


def under(text: str, caret: int, skip=()) -> tuple:
    """(only, [(start, end, words, at_caret)]) - the runs of words ending at his caret that a thing may stand for. '@' or '/' starting a word
    narrows to people or acts, its run from the mark to the caret (empty lists them all). Else every run among the last RUN_WORDS words that
    ends with the word at his caret (`at_caret`) - or, straight after a space, with the word before it, whole; a word he typed before that
    names nothing any more ('the', 'from' never brought an act on a system his line is not about - the owner, 2026-12-11); a word inside a
    token (`skip`: its [start, end)) is never one."""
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
        for j in range(len(ws) - 1, len(ws)):
            here = typing
            s0, e0 = ws[i][0], (end if here else ws[j][1])
            q = text[s0:e0]
            # ...a word he is typing counts from two letters (a person's, below); one he typed before the space from three
            if j == i and len(''.join(_words(q))) < (2 if here else 3): continue
            # ...and a run of words needs one of three letters: 'on t' started every act 'on' a T... (the owner's line, 2026-12-04)
            if j > i and max(map(len, _words(q)), default=0) < 3: continue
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


def _names(kind: str, thing: dict, only=None) -> list:
    "[(words, anywhere)] a thing is matched by: its own names (pools) - a system by its name, title and card's `match`; '@' adds an address."
    if kind == 'system': return [(tuple(n.split()), True) for n in thing.get('names') or ()]
    return list(thing.get('names') or ()) + (list(thing.get('at') or ()) if only == 'person' or not thing.get('names') else [])


def _fit(q: list, names: list, whole: bool = False, start: bool = False) -> int:
    """How the run `q` fits a thing's names: its words are a name's words in order, from the name's start (or any word of it where `anywhere`),
    the last one the start of its word unless `whole` - each whole word 3, the last one's start 2; the best name, from its start 1 more.
    0 = it does not fit: never mid-word, never a word out of order."""
    best, n = 0, len(q)
    for ws, anywhere in names:
        for i in range(len(ws) - n + 1 if anywhere and not start else min(1, len(ws) - n + 1)):
            if ws[i:i + n - 1] != tuple(q[:-1]) or not (ws[i + n - 1] == q[-1] if whole else ws[i + n - 1].startswith(q[-1])): continue
            best = max(best, 3 * (n - 1) + (3 if ws[i + n - 1] == q[-1] else 2) + (i == 0))
    return best


CONTEXT = 25                         # what a step of a system his line names adds to its plain score - above a word his letters merely start


def candidates(store, text: str, caret: int = None, task_id=None, picked=(), skip=(), settled: bool = True) -> list:
    """(a): the things his line may be reaching for, plain order - a stronger and longer fit first, then the earlier words, then acts, people,
    tasks, files, notes - at most MAX_CHIPS (PER_KIND each). Each with its `span` and a plain `score` in 0..1.
    A thing is offered where the words under the caret start its name, or where it is a step of a system his WHOLE line names (`named`: its
    reads, an act on it, its objects) - then above the others, put after his words where none of them start it. A system's object comes only
    with its system named, by its letters, or straight after he picked it or a read on it ('Query Finance SQL ' -> its tables).
    `settled=False` (a keystroke, nothing narrowed): acts, people, systems and objects only - a task, file or note waits for his pause, where the
    decision model weighs it (in prose a title came up under every word that started one, and went with the next key - the intent-box recording)."""
    caret = len(text) if caret is None else max(0, min(int(caret), len(text)))
    spans = [tuple(x)[:2] for x in skip or () if len(tuple(x)) >= 2]
    only, runs = under(text, caret, spans)
    ctx = [] if only else named(store, text, picked, skip)
    if not runs and not ctx: return []
    have = {f"{p.get('kind')}:{p.get('id')}" for p in picked or () if isinstance(p, dict)}
    query = runs[-1][2].lower() if runs else ''
    # Inside a picked connection's next identifier the user is filtering the catalogue.
    # Ordinary prose still goes through word-boundary matching and relevance ranking.
    searching = {sid for p, sp in _pairs(picked, skip) if sp and (sid := _sys_of(p))
                 and sp[1] <= caret and text[sp[1]:caret].strip().lower() == query}
    pool = {**pools(store, task_id), 'object': _objects_of(store, ctx, query, have)}
    names = {s['label'] for s in pool['system'] if s['id'] in ctx}
    end = caret + len(re.match(r'\S*', text[caret:]).group(0))
    # ...straight after a system he picked, or a read on one: its objects, nothing typed yet
    last = max(((p, sp) for p, sp in _pairs(picked, skip) if sp and sp[1] <= caret and not text[sp[1]:caret].strip()), key=lambda x: x[1][1], default=None)
    after = _sys_of(last[0]) if last and (last[0].get('kind') == 'system' or str(last[0].get('id') or '').startswith('read:')) else ''
    def related(kind, thing) -> bool:
        if thing.get('sys'): return thing['sys'] in ctx
        return kind == 'action' and bool(names & set(thing.get('on') or ()))
    best = {}
    for kind in ([only] if only else KINDS if settled else ('action', 'person', 'system', 'object')):
        for n, thing in enumerate(pool.get(kind) or []):
            if f"{kind}:{thing['id']}" in have or (kind == 'task' and thing['id'] == str(task_id or '')): continue     # ...nor the task he is in
            rel = related(kind, thing)
            k = (kind, thing['id'])
            table = kind == 'object' and thing['word'] == 'table' and thing['sys'] in searching
            for s0, e0, q, here in runs:
                qw = _words(q)
                if not qw:                               # ...a bare '@' or '/': all of that kind, in their own order
                    f = 1
                # ...the word before his space names an act, a person, a system or an object only whole ('email ' its act)
                elif not here and kind not in ('action', 'person', 'system', 'object'): continue
                elif table and here and q.lower() == query and len(q) >= 2: f = 3
                # One word in prose must start the title. A standalone search or a phrase
                # can still find words within a title.
                elif not (f := _fit(qw, _names(kind, thing, only), whole=not here,
                                    start=kind in TITLED and len(qw) == 1 and bool(text[:s0].strip()))): continue
                # ...and a thing found by its title from four letters on, where nothing narrowed the list: typing 'the' or 'si' in a sentence
                # brought up a list of titles under every word (the intent-box recording) - four in the word at the caret, or whole words of
                # its title before it ('user management ski' -> the user management skill)
                elif not only and kind in TITLED and len(qw[-1]) < 4 and not (len(qw) > 1 and len(''.join(qw[:-1])) >= 4): continue
                # ...a fragment under three letters brings a person ('er' -> Erin), nothing else ('su' is no list of every act)
                elif not only and len(''.join(qw)) < 3 and kind != 'person' and not table: continue
                # ...a system his words already named before the caret is offered by its steps, not as its name again
                elif not here and kind == 'system' and thing['id'] in ctx: continue
                rank = (f * 10 + len(qw) * 5 + (CONTEXT if rel else 0), -s0, -KINDS.index(kind), -n)
                if k not in best or rank > best[k][0]:
                    a0 = s0 if only or table else _own(text, s0, e0, thing['label'])      # ...an '@' or '/' pick takes its mark too
                    best[k] = (rank, {**{x: thing[x] for x in ('kind', 'id', 'label', 'sub', 'word') if x in thing}, 'span': [a0, e0], 'match': text[a0:e0]})
            # ...a step of a system his line names comes by that alone, after his words - an object only straight after it or a read he picked on it
            if rel and k not in best and not only and (kind != 'object' or thing['sys'] == after):
                best[k] = ((CONTEXT, -end, -KINDS.index(kind), -n), {**{x: thing[x] for x in ('kind', 'id', 'label', 'sub', 'word') if x in thing}, 'span': [end, end], 'match': ''})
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
    card switched on with a key, by its name; with none, the row says so and links to Connections; under HIPAA AI, the local ranking option."""
    from . import decide
    labels = {OFF: 'Off'}
    out = {'OptionLabels': labels}
    if hipaa(store):
        labels[LOCAL] = 'HIPAA AI (Gemini Decision 2, local)'
        out['Note'] = 'HIPAA AI can rank suggestions on this device. No text is sent to Gemini.'
        # An existing external selection keeps its local-only fallback while HIPAA AI is on.
        # Never offer another external service or change the stored choice.
        if (current := card(store)) and current['Type'] != LOCAL:
            labels[f"connector:{current['ConnectorId']}"] = 'Local matching only'
    else:
        labels.update({f"connector:{c['ConnectorId']}": decide.label(c) for c in decide.cards(store, keyed=True)})
        if len(labels) == 1: out |= {'Note': NO_CARD, 'Link': 'connections'}
    out['Options'] = list(labels)
    if store.get_setting(BY) not in labels: out['Value'] = OFF
    return {BY: out}


def state(store, text: str, task_id=None, ctx=()) -> str:
    """What the decision model reads: his whole line so far, the systems it names (`named`), and in a task its title and its newest message's
    subject and sender - short."""
    out = [f'HE IS TYPING: {text.strip()}']
    if ctx:
        by = {s['id']: s for s in pools(store)['system']}
        if said := [f"{by[i]['label']} ({by[i]['sub']})" for i in ctx if i in by]: out.append(f"HIS LINE NAMES: {', '.join(said)}")
    if task_id:
        try:
            t = store.get_task(int(task_id))
            if t: out.append(f"IN HIS TASK: {' '.join(str(t.get('Title') or '').split())[:120]}")
            m = store._one('SELECT Subject, FromName, FromEmail FROM message WHERE TaskId=? ORDER BY SentAt DESC LIMIT 1', (int(task_id),))
            if m: out.append(f"ITS NEWEST MESSAGE: {' '.join(str(m.get('Subject') or '').split())[:120]} - from {m.get('FromName') or m.get('FromEmail') or ''}")
        except (TypeError, ValueError): pass
    return '\n'.join(out)


_ASKING = threading.BoundedSemaphore(4)     # ...decision-model calls in flight at once: a slow one never piles up a queue of stale pauses


def order(store, text: str, task_id, things: list, ask=None, ctx=()) -> tuple:
    "(things in the decision model's order, its card type, '') - or (things as they were, 'plain', why) where none is his, it errs or is slow."
    if not things: return things, 'plain', ''
    card, why = rank_card(store)
    if not card: return things, 'plain', why
    st = state(store, text, task_id, ctx)
    key = (st, tuple(f"{c['kind']}:{c['id']}" for c in things))
    if (got := _RANKED.get(key)) is None:
        from . import decide
        qs = {f'c{i}': (ASK, f"He is reaching for {' '.join(filter(None, (SAID[c['kind']], c.get('word'))))}: {c['label']}") for i, c in enumerate(things)}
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
    selected = card(store)
    if not selected: why.append('off'); return done([])
    if not rank: return done(candidates(store, text, caret, task_id, picked, skip, settled=False))
    # ...at his pause: the objects of the systems his line names, where the cache is old - beside the decision model's call, never a keystroke's
    loading = refresh(store, ctx := named(store, text, picked, skip))
    things = candidates(store, text, caret, task_id, picked, skip, settled=True)
    if loading: return {**done(things), 'loading': True}
    # A picked SQL connection already establishes intent. Keep exact/prefix/fragment
    # order and avoid sending its table names through the optional model.
    end = len(text) if caret is None else caret
    for p, span in reversed(_pairs(picked, skip)):
        if not span or span[1] > end: continue
        if str(p.get('id', '')).startswith('read:') and len(text[span[1]:end].split()) <= 1:
            tables = [c for c in things if c.get('word') == 'table' and c['id'].partition(':')[0] == _sys_of(p)]
            if tables: return done(tables)
        break
    if selected['Type'] == LOCAL:
        # Only break ties between equally good local matches. Explicit @ and / lists
        # and the order within each category stay exactly as the user knows them.
        action = next((str(p.get('id')).split(':')[0] for p, span in reversed(_pairs(picked, skip))
                       if p.get('kind') == 'action' and span and span[1] <= end), '')
        if not action and things:
            before = ' ' + text[:things[0]['span'][0]].rstrip().casefold()
            action = next((c['id'].split(':')[0] for c in pools(store, task_id)['action']
                           if before.endswith(' ' + c['label'].casefold())), '')
        if (scores := SCORES.get(action)) and not any(c['match'].startswith(('@', '/')) for c in things):
            rk = LOCAL
            things.sort(key=lambda c: (c['score'], scores[c['kind']]), reverse=True)
        return done(things)
    things, rk, w = order(store, text, task_id, things, ask, ctx)
    if w: why.append(w)
    return done(things)


# ---- what his picks tell the agent ----------------------------------------------------------------------------------------------

def facts(store, picked, task_id=None) -> str:
    """His picks as facts his line carries to its agent, one a line - each read again from the store, never taken from the page: an act
    his connections no longer take, a person nobody knows, a task, file, note, skill or routine that is not there is left out. A skill is
    said as the agent's own list says it (skills.line), a routine as the `routines` tool lists it (workflows.setups) - by its name the agent
    reads or runs it."""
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
            if a and a.get('tool'): line = f"[{a['label']}] the act: {a['label'][:1].lower() + a['label'][1:]} - the tool {a['tool']}, connector_id {a['sys']}"
            elif a: line = f"[{a['label']}] the act: {a['label']} - {'Taskuary' if a['on'] == ['Taskuary'] else ', '.join(a['on']) + ' connected'}"
        elif kind == 'object':
            sid, _, name = pid.partition(':')
            c = next((c for c in systems(store) if c['id'] == sid), None)
            have = lambda: next((w for w, n in objects(store, sid) if n == name), '')
            if c and not have(): refresh(store, [sid], wait=2.0)       # ...listed again where none is kept (a restart)
            if c and (w := have()): line = f"[{p.get('label') or w + ' ' + name}] the {w}: {name} in {c['label']} (connector_id {sid})"
        elif kind == 'person':
            r = peoplesearch.index(store)[0].get(pid.lower())
            if r: line = f"[{p.get('label') or r.get('name') or r['to']}] the person: {(r.get('name') or '').strip() or r['to']} <{r['to']}>"
        elif kind == 'system':
            c = next((c for c in systems(store) if c['id'] == pid), None)
            if c: line = f"[{c['label']}] the connection: {c['label']} ({c['sub']}) - its tools read it"
        elif kind == 'connection' and pid.isdigit():
            # SET UP WITH AI ON A CARD IS A TASK LIKE ANY OTHER (the owner, 2026-12-31: "same task as every otehr task that has full agent ability"): the
            # card, its boxes and the steps written on it - what the page shows him, handed to its agent
            c = store.get_connector(int(pid))
            if c:
                strs = lambda xs, n: [' '.join(str(x).split())[:n] for x in (xs or [])[:20] if isinstance(x, str) and x.strip()]
                from . import guidevalues, server
                try: vals = guidevalues.values(store, c, server.cfg['server'])
                except Exception as e: logger.debug(f"set up with AI: the card's own values were not read - {e}"); vals = {}
                boxes, steps = strs(p.get('boxes'), 120), [guidevalues.fill(s, vals) for s in strs(p.get('guide'), 1200)]
                line = '\n'.join([f"[{c.get('Name') or c['Type']}] the connection card: type {c['Type']}, connector_id {c['ConnectorId']}, {'on' if c.get('Active') else 'not set up yet'}",
                                  *([f"its boxes: {'; '.join(boxes)}"] if boxes else []), *([f"its secret, typed by the owner on the card: {str(p['secret'])[:120]}"] if p.get('secret') else []),
                                  *(['the steps its card gives:'] + [f'{i}. {s}' for i, s in enumerate(steps, 1)] if steps else [])])
        elif kind == 'task':
            m = TYPED_REF.fullmatch(pid)
            t = store.get_task(int(m.group(1))) if m else None
            if t: line = f"[{p.get('label') or task_ref(t['TaskId'])}] the task {task_ref(t['TaskId'])}: {' '.join(str(t.get('Title') or '').split())}"
        elif kind == 'file':
            f = next((f for f in _files(store, task_id) if f['id'] == pid), None)
            if f: line = f"[{f['label']}] the file: {f['id']}"
        elif kind == 'skill':
            from . import skills
            b = next((b for b in skills.offered(store) if b['slug'] == pid), None)
            if b: line = f"[{p.get('label') or b['slug']}] his skill: {skills.line(b)[2:]}"
        elif kind == 'routine':
            from . import workflows
            r = next((r for r in workflows.setups(store) if r['id'] == pid), None)
            if r: line = f"[{p.get('label') or r['title']}] his {r['kind']}: {r['line']}"
        elif kind == 'note' and pid.isdigit():
            n = store.lore_get(int(pid))
            if n: line = f"[{p.get('label') or n['Title']}] the Hub note #{n['LoreId']}: {' '.join(str(n.get('Title') or '').split())}"
        if line: lines.append(line)
    return '\n'.join(lines)
