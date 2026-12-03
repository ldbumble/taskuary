"""Suggestions under the prompt box as he types (the owner, 2026-12-03: "try intent-1 since they have self hosted version but you
can try it with our own ai and see if it feels quick enough").

ONE ROAD, TWO ENGINES, ONE ANSWER: `chips(store, text, where, task_id)` -> {chips: [{text, insert}], ms, engine, why?}. `text` is
what a chip shows (the words it adds), `insert` the whole box once it is taken. A chip only edits his words: nothing here sends,
runs or writes anything, and Enter sends exactly what is in the box (locked rule 12).

- OUR OWN AI (`own`, the default): the quick model through the one model road (llm.build_llm, job 'suggest', the light gear - the
  quick slot, HIPAA AI's quick default where that is his engine). It is handed his world as facts - what Taskuary is connected to,
  the people he works with, his open tasks, his skills, his memory - built once and kept until one of those changes
  (`world`), never read per keystroke; so each call is the facts (cached) and his few words.
- INTENT-1 (`intent1`, off until he sets it up in Settings): MagicX's /api/suggest, at their hosted address with his key, or at a
  self-hosted base URL. Where HIPAA AI is his engine the hosted service is refused - his keystrokes would leave for a service with
  no BAA - and only a self-hosted base URL is used.

Quiet by construction: an empty or too-short box, an unchanged box (`_last`), the switch off, no AI, an engine that fails - each is
`chips: []`, with `why` for the log and the settings page, never an error drawn under the box.
"""
import json, re, threading, time, uuid
from datetime import datetime, timezone
from loguru import logger

from . import shipped

ON, ENGINE, KEY, URL = 'suggest_on', 'suggest_engine', 'intent1_key', 'intent1_url'
SECRET = (KEY,)                       # read back masked, saved sealed (server.settings / set_setting)
WORLD_KNOBS = (ON, ENGINE, KEY, URL, 'owner_name', 'playbooks_enabled')   # a change to one forgets what was held
ENGINES = ('own', 'intent1')
HOSTED = 'https://api.ai-autocomplete.com'
MIN_CHARS, MAX_CHARS, MAX_CHIPS = 3, 400, 4
TIMEOUT = 4.0                         # a late answer is dropped by the page anyway: the box moved on
WORLD_CAP = 3500                      # characters of facts the quick model reads with each call
CONTEXT_CAP = 2000                    # Intent-1's additional_context limit, compacted bytes
SYSTEM = shipped.prompt('suggest')


def on(store) -> bool: return str(store.get_setting(ON, '1') or '1') == '1'
def engine(store) -> str: return e if (e := store.get_setting(ENGINE, 'own') or 'own') in ENGINES else 'own'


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
    with _LOCK: _WORLD.clear(); _LAST.clear()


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
        seen.add(w.lower()); out.append({'text': w, 'insert': joined(text, w)})
    return out[:MAX_CHIPS]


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


_LAST, LAST_CAP = {}, 64        # (where, task, text, engine) -> the answer: an unchanged box is never asked twice


def chips(store, text: str, where: str = 'box', task_id=None, brain=None, post=None) -> dict:
    t0 = time.perf_counter()
    text = str(text or '')[:MAX_CHARS]
    eng = engine(store)
    def done(out: dict) -> dict:
        out = {'chips': out.get('chips') or [], 'engine': eng, 'ms': round((time.perf_counter() - t0) * 1000, 1), **({'why': out['why']} if out.get('why') else {})}
        logger.debug(f"suggest {eng} {where}: {len(out['chips'])} chips in {out['ms']} ms{' - ' + out['why'] if out.get('why') else ''}")
        return out
    if not on(store): return done({'why': 'off'})
    if len(text.strip()) < MIN_CHARS: return done({'why': 'too short'})
    key = (where, str(task_id or ''), text, eng)
    if key in _LAST: return done({**_LAST[key], 'why': 'unchanged'})
    out = intent1(store, text, where, task_id, post=post) if eng == 'intent1' else own(store, text, where, task_id, brain=brain)
    if not out.get('why'):
        if len(_LAST) >= LAST_CAP: _LAST.pop(next(iter(_LAST)))
        _LAST[key] = {'chips': out['chips']}
    return done(out)
