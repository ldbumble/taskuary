"""What he can pick as he types, under the prompt box (the owner, 2026-12-03: "it's not just suggesting next word but also action cards,
like email something ... where you can select action or people while typing").

ONE ROAD, ONE ANSWER: `chips(store, text, where, task_id, caret, rank)` -> {chips, ms, ranker, engine, why?}. A chip is a THING from his
world he can put in the box as one unit (a token) - {kind, id, label, sub, span, score}:
- `action`: an act Taskuary can take on a connection he has connected (the catalogue's own `actions` per card, a calendar on a mail card,
  and Taskuary's own report, dashboard and routine) - never one his connections cannot do;
- `person`: someone he works with, by name and real address (peoplesearch.index - who wrote, who he wrote to, the org chart, the directory
  remembered), the ones he writes with most and lately first;
- `task`: his open tasks, by ref and title; `file`: the files of the task the box is in; `note`: his Hub notes;
- `word`: words to finish his line, only where he set an engine for them (`own`, his quick model; `intent1`, MagicX) - else none.
`span` is where the words it matched stand in his line ([start, end)); the box swaps them for the token. Picking writes, sends and runs
nothing: Enter sends his line, and the tokens in it ride as facts the task's agent hears (`facts`) - it does the work and raises the one
card for his press.

TWO STEPS, NEVER A BLANK LIST:
(a) `rank=False`, every keystroke: candidates by plain prefix match on the words under the caret, from pools read once and kept until his
    world changes - no model, a few ms. '@' narrows to people, '/' to actions; otherwise every kind, at most MAX_CHIPS.
(b) `rank=True`, once per pause in his typing: the same candidates, ordered by the decision-model card picked in Settings
    (decide.picked: TypeSafe Jev or SubQ Snap, through decide.ask - one typed question per candidate, calibrated probabilities in one
    parallel pass, its own door scrubs the state). Below FLOOR a chip goes - all of them, and the list goes: he is writing, not picking.
    A decision model that errs or is slower than JEV_WAIT leaves (a)'s order, said in `why` - never an empty list for its failing. It is
    a third party: refused while HIPAA AI is his engine.

THE WORDS' ENGINES (`words`): OUR OWN AI (`own`) is the quick model through the one model road (llm.build_llm, job 'suggest', the light
gear), handed his world as facts built once and kept until one of them changes (`world`). INTENT-1 (`intent1`) is MagicX's /api/suggest,
hosted with his key or at a self-hosted base URL - the hosted one refused while HIPAA AI is his engine. Quiet by construction: the switch
off, no AI, an engine that fails - each is no chips, with `why` for the log and the bench, never an error drawn under the box.
"""
import json, re, threading, time, uuid
from concurrent.futures import ThreadPoolExecutor, TimeoutError as Late
from datetime import datetime, timezone
from loguru import logger

from . import shipped

ON, ENGINE, KEY, URL, RANK = 'suggest_on', 'suggest_engine', 'intent1_key', 'intent1_url', 'suggest_rank'
SECRET = (KEY,)                       # read back masked, saved sealed (server.settings / set_setting)
WORLD_KNOBS = (ON, ENGINE, KEY, URL, RANK, 'owner_name', 'playbooks_enabled')   # a change to one forgets what was held
ENGINES = ('none', 'own', 'intent1')  # what finishes his words: nothing unless he picks one (a decision model cannot write words)
RANKERS = ('decision', 'none')   # the decision-model card picked under Where reports go, or plain order - or one card by name (connector:<id>)
HOSTED = 'https://api.ai-autocomplete.com'
MIN_CHARS, MAX_CHARS, MAX_WORDS = 3, 400, 4
MAX_CHIPS = 12                        # things in the list at most
PER_KIND = {'action': 6, 'person': 6, 'task': 4, 'file': 3, 'note': 3}
TIMEOUT = 4.0                         # a late answer is dropped by the page anyway: the box moved on
JEV_WAIT, FLOOR = 0.6, 0.05           # the decision model's answer is used only within this; a chip under FLOOR goes
WORLD_CAP = 3500                      # characters of facts the quick model reads with each call
CONTEXT_CAP = 2000                    # Intent-1's additional_context limit, compacted bytes
SYSTEM = shipped.prompt('suggest')


def on(store) -> bool: return str(store.get_setting(ON, '1') or '1') == '1'
def engine(store) -> str: return e if (e := store.get_setting(ENGINE, 'none') or 'none') in ENGINES else 'none'
def ranker(store) -> str:
    "'none', 'connector:<id>' (the card he picked to rank with) or 'decision' (the one under Where reports go) - 'jev', saved before SubQ, is 'decision'."
    v = str(store.get_setting(RANK, 'decision') or '')
    return v if v == 'none' or v.startswith('connector:') else 'decision'


# ---- his world, as facts ------------------------------------------------------------------------------------------------------
# Built once and kept until it changes: the connectors' own change count, the tasks', the memory's and the newest message - one
# small read per request decides whether the block is still true. Skills are files: they are read again at most once a minute.

_WORLD, _LOCK = {}, threading.Lock()
SKILLS_TTL = 60.0


def _stamp(store) -> tuple:
    row = store._one("""SELECT (SELECT Gen FROM change_gen WHERE Tbl='connector') c,
                               (SELECT IFNULL(MAX(UpdatedAt),'') || '/' || COUNT(*) FROM task) t,
                               (SELECT IFNULL(MAX(UpdatedAt),'') || '/' || COUNT(*) FROM memory_line) m,
                               (SELECT MAX(MessageId) FROM message) n""") or {}
    return tuple(row.values()) if isinstance(row, dict) else tuple(row or ())


def _build(store) -> str:
    from . import memory, skills
    owner = (store.get_setting('owner_name') or '').strip()
    conns = sorted({f"{c.get('Name') or c.get('Type')} ({c.get('Type')})" for c in store.list_connectors() if c.get('Active') and c.get('Type')})
    people = [f"{p.get('Name') or ''} <{p['Email']}>".strip() for p in store.people(25) if p.get('Email')]
    tasks = [f"#{t['TaskId']} {str(t.get('Title') or '').strip()[:80]}" for t in store.list_tasks(active_only=True)[:25] if t.get('Status') != 'done']
    try: books = [f"{b['slug']}: {' '.join(b['description'].split())[:80]}" for b in skills.offered(store)][:20]
    except Exception: books = []
    try: said = [' '.join(str(r['Text']).split())[:120] for r in memory.in_use(store)][-20:]
    except Exception: said = []
    parts = [f'OWNER: {owner}' if owner else '', 'CONNECTED: ' + '; '.join(conns) if conns else '',
             'PEOPLE: ' + '; '.join(people) if people else '', 'OPEN TASKS: ' + '; '.join(tasks) if tasks else '',
             'SKILLS: ' + '; '.join(books) if books else '', 'MEMORY: ' + ' | '.join(said) if said else '']
    return '\n'.join(p for p in parts if p)[:WORLD_CAP]


def world(store) -> str:
    "His world as a few lines of facts, from cache unless something in it changed."
    key, stamp, now = id(store), _stamp(store), time.monotonic()
    with _LOCK:
        held = _WORLD.get(key)
        if held and held[0] == stamp and now - held[1] < SKILLS_TTL: return held[2]
    text = _build(store)
    with _LOCK: _WORLD[key] = (stamp, now, text)
    return text


def forget() -> None:
    with _LOCK: _WORLD.clear(); _LAST.clear(); _POOLS.clear(); _RANKED.clear()


# ---- the answer ---------------------------------------------------------------------------------------------------------------

def joined(text: str, more: str) -> str:
    "The box once a chip is taken: his words, then the chip's, one space between unless the chip starts with punctuation."
    t, m = str(text or '').rstrip(), str(more or '').strip()
    if not m: return t
    return t + m if re.match(r'^[,.;:!?)]', m) or not t else f'{t} {m}'


def _clean(text: str, offered) -> list:
    out, seen = [], set()
    for o in offered if isinstance(offered, list) else []:
        w = ' '.join(str(o.get('text') if isinstance(o, dict) else o or '').split())[:120]
        if not w or w.lower() in seen or w.lower() in str(text).lower(): continue
        seen.add(w.lower()); out.append({'kind': 'word', 'id': w, 'label': w, 'insert': joined(text, w)})
    return out[:MAX_WORDS]


def _task_line(store, task_id) -> str:
    if not task_id: return ''
    try: t = store.get_task(int(task_id))
    except (TypeError, ValueError): return ''
    return f"THIS TASK: #{t['TaskId']} {str(t.get('Title') or '').strip()[:120]}" if t else ''


def own(store, text: str, where: str, task_id=None, brain=None) -> dict:
    from . import llm
    try: brain = brain or llm.build_llm(store, job='suggest', gear='light', task_id=task_id)
    except Exception as e: return {'chips': [], 'why': f'no AI: {e}'}
    if not brain: return {'chips': [], 'why': 'no AI'}
    facts = '\n'.join(x for x in (world(store), _task_line(store, task_id)) if x)
    try:
        with llm.waiting_at_most(TIMEOUT):
            a = llm.ask_json(brain, SYSTEM, f'{facts}\n\nBOX ({where}): {text}', max_tokens=120,
                             want={'type': 'object', 'properties': {'chips': {'type': 'array', 'items': {'type': 'string'}}}, 'required': ['chips']})
    except Exception as e: return {'chips': [], 'why': f'the model did not answer: {type(e).__name__}'}
    return {'chips': _clean(text, (a.data or {}).get('chips') if isinstance(a.data, dict) else [])}


def hipaa(store) -> bool:
    "Whether HIPAA AI is his engine: an AI card of that kind is on. Then nothing he types goes to a hosted service."
    return any(c.get('Active') and c.get('Type') == 'hipaa_ai' for c in store.list_connectors())


def intent1_base(store) -> tuple:
    """(base URL, '') to call, or ('', why not). A self-hosted base URL wins; the hosted address needs his key and is refused
    while HIPAA AI is his engine."""
    url = str(store.get_setting(URL) or '').strip().rstrip('/')
    if url: return url, ''
    if hipaa(store): return '', 'Intent-1 hosted is not used while HIPAA AI is your engine - set a self-hosted base URL'
    if not key_of(store): return '', 'Intent-1 needs its key or a self-hosted base URL'
    return HOSTED, ''


def key_of(store) -> str:
    from . import vault
    raw = store.get_setting(KEY) or ''
    try: return vault.unseal(raw) if raw else ''
    except Exception: return ''


def _context(store, task_id) -> dict:
    "Intent-1's additional_context: the same facts, cut to its 2000 compacted bytes."
    text = '\n'.join(x for x in (world(store), _task_line(store, task_id)) if x)
    while text and len(json.dumps({'world': text}, separators=(',', ':')).encode()) > CONTEXT_CAP: text = text[:int(len(text) * 0.9)]
    return {'world': text} if text else {}


def intent1(store, text: str, where: str, task_id=None, post=None) -> dict:
    base, why = intent1_base(store)
    if not base: return {'chips': [], 'why': why}
    import requests
    post = post or requests.post
    body = {'data': {'raw_query': text, 'additional_context': _context(store, task_id)},
            'meta': {'request_id': str(uuid.uuid4()), 'request_at': datetime.now(timezone.utc).isoformat(), 'client_version': 'taskuary'}}
    head = {'Content-Type': 'application/json'} | ({'Authorization': f'Bearer {k}'} if (k := key_of(store)) else {})
    try:
        r = post(f'{base}/api/suggest', json=body, headers=head, timeout=TIMEOUT)
        j = r.json() if r.status_code == 200 else None
    except Exception as e: return {'chips': [], 'why': f'Intent-1 did not answer: {type(e).__name__}'}
    if not isinstance(j, dict): return {'chips': [], 'why': f'Intent-1 answered {getattr(r, "status_code", "?")}'}
    # ...each suggestion is a detail still to give, with options he can tap: an option is a chip, the detail's own word where none
    got = []
    for s in (j.get('data') or {}).get('suggestions') or []:
        opts = [o.get('text') for o in s.get('options') or [] if isinstance(o, dict) and o.get('is_tappable', True)]
        got += opts or [s.get('text')]
    return {'chips': _clean(text, got)}


_LAST, LAST_CAP = {}, 64        # (where, task, text, engine) -> the words: an unchanged box is never asked twice


def words(store, text: str, where: str = 'box', task_id=None, brain=None, post=None) -> dict:
    "Words to finish his line, from the engine he set ({chips, why?}); none where he set none."
    eng = engine(store)
    if eng == 'none': return {'chips': [], 'why': 'no engine for words'}
    if len(text.strip()) < MIN_CHARS: return {'chips': [], 'why': 'too short'}
    key = (where, str(task_id or ''), text, eng)
    if key in _LAST: return {**_LAST[key], 'why': 'unchanged'}
    out = intent1(store, text, where, task_id, post=post) if eng == 'intent1' else own(store, text, where, task_id, brain=brain)
    if not out.get('why'):
        if len(_LAST) >= LAST_CAP: _LAST.pop(next(iter(_LAST)))
        _LAST[key] = {'chips': out['chips']}
    return out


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
KINDS = ('action', 'person', 'task', 'file', 'note')
SAID = {'action': 'the act', 'person': 'the person', 'task': 'the task', 'file': 'the file', 'note': 'the Hub note'}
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
    got = held((id(store), ''), lambda: {'action': actions(store), 'person': _people(store), 'task': _tasks(store), 'note': _notes(store)})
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
    for kind in ([only] if only else KINDS if settled else ('action', 'person')):
        for n, thing in enumerate(pool.get(kind) or []):
            if f"{kind}:{thing['id']}" in have or (kind == 'task' and thing['id'] == str(task_id or '')): continue     # ...nor the task he is in
            for s0, e0, q, here in runs:
                qw = _words(q)
                if not qw:                               # ...a bare '@' or '/': all of that kind, in their own order
                    f = 1
                elif not (f := _fit(qw, thing['words'])): continue
                # ...words he typed before the one at his caret name an act or a person, and only whole ('the' finds nothing; 'email' its act)
                elif not here and (kind not in ('action', 'person') or f < 3 * len(qw)): continue
                # ...and a task, file or note from four letters on, where nothing narrowed the list: typing 'the' or 'si' in a sentence
                # brought up a list of titles under every word (the intent-box recording)
                elif not only and kind in ('task', 'file', 'note') and len(qw[-1]) < 4: continue
                k = (kind, thing['id'])
                rank = (f * 10 + len(qw) * 5, -s0, -KINDS.index(kind), -n)
                if k not in best or rank > best[k][0]:
                    best[k] = (rank, {**{x: thing[x] for x in ('kind', 'id', 'label', 'sub')}, 'span': [s0, e0], 'match': text[s0:e0]})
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
NO_CARD = 'No decision-model card (TypeSafe Jev or SubQ Snap) with a key under Connections - the list keeps its plain order.'
_JEV = ThreadPoolExecutor(max_workers=6, thread_name_prefix='suggest-rank')    # the decision model's calls, and the words' engine beside them
ASK = 'Is the owner, typing the words in the state into his work assistant, reaching for this thing to put in them?'


def rank_card(store) -> tuple:
    "(the decision-model card picked in Settings, with its key, '') to rank with, or (None, why not)."
    from . import decide
    if (r := ranker(store)) == 'none': return None, 'plain order (Settings: Ranked by none)'
    if hipaa(store): return None, JEV_HIPAA
    c = next((x for x in decide.cards(store, keyed=True) if r == f"connector:{x['ConnectorId']}"), None) or decide.picked(store)
    full = (store.get_connector(int(c['ConnectorId']), with_secret=True) or {}) if c else {}
    return (full, '') if full.get('Secret') else (None, NO_CARD)


def knob_notes(store) -> dict:
    """What holds for the knobs on this install now, for Settings: {name: {Note, Unavailable, Options, OptionLabels}} - each decision-model card
    with a key to rank with by name (the owner, 2026-12-04: "you should be able to choose decision model for prompts completion"), and the
    decision model refused under HIPAA AI, or no card."""
    from . import decide
    have = decide.cards(store, keyed=True)
    why = JEV_HIPAA if hipaa(store) else '' if have else NO_CARD
    pick = {'Options': ['decision', *[f"connector:{c['ConnectorId']}" for c in have], 'none'],
            'OptionLabels': {f"connector:{c['ConnectorId']}": decide.label(c) for c in have}}
    unavail = ['decision', *pick['Options'][1:-1]] if why else []
    return {RANK: {**pick, **({'Note': why + ('.' if not why.endswith('.') else ''), 'Unavailable': unavail} if why else {})}}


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
        if len(_RANKED) >= LAST_CAP: _RANKED.pop(next(iter(_RANKED)))
        _RANKED[key] = got
    scored = sorted(((float(got.get(f'c{i}', 0.0)), -i, c) for i, c in enumerate(things)), key=lambda x: x[:2], reverse=True)
    # ...a bare '@' or '/' asked for the whole list: ordered, nothing dropped
    whole = all(c.get('match') in TRIGGERS for c in things)
    # ...and where the decision model finds him reaching for none of them, there is no list: he is writing words, not picking
    kept = [{**c, 'score': round(p, 2)} for p, _i, c in scored if whole or p >= FLOOR]
    return kept, card['Type'], ''


# ---- the answer ---------------------------------------------------------------------------------------------------------------

def chips(store, text: str, where: str = 'box', task_id=None, caret=None, rank: bool = False, picked=(), skip=(),
          brain=None, post=None, ask=None) -> dict:
    """{chips, ms, ranker, engine, why?}. `rank=False`: (a) alone, at once. `rank=True` (a pause): (a) in the decision model's order, and words from his
    engine if he set one - both asked together, neither waits on the other's road."""
    t0 = time.perf_counter()
    text = str(text or '')[:MAX_CHARS]
    eng, rk, why = engine(store), 'plain', []
    def done(out: list) -> dict:
        res = {'chips': out, 'engine': eng, 'ranker': rk, 'ms': round((time.perf_counter() - t0) * 1000, 1), **({'why': '; '.join(why)} if why else {})}
        (logger.debug if rank else logger.trace)(f"suggest {where} {'rank' if rank else 'match'}: {len(out)} chips by {rk} in {res['ms']} ms{' - ' + res['why'] if why else ''}")
        return res
    if not on(store): why.append('off'); return done([])
    things = candidates(store, text, caret, task_id, picked, skip, settled=rank)
    if not rank: return done(things)
    said = _JEV.submit(words, store, text, where, task_id, brain, post) if eng != 'none' else None
    things, rk, w = order(store, text, task_id, things, ask)
    if w: why.append(w)
    more = []
    if said:
        try: got = said.result(timeout=TIMEOUT + 0.5)
        except Exception as e: got = {'chips': [], 'why': f'words: {type(e).__name__}'}
        more = got.get('chips') or []
        if got.get('why') and got['why'] != 'unchanged': why.append(got['why'])
    return done(things + more)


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
