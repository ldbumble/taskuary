"""THE ASSISTANT BUILDS IT, ON ITS OWN PAGE (the owner, 2026-11-13: "the agents are in tasks but assistant is ai about taskuary itself";
"make the code centralized and straightforward ... no memory, just full knowledge of how to access the entire app ... it should be able
to build things"). One road for every Set up with AI - a report, a dashboard, a routine, a skill (a
connection is an ordinary task: suggest.facts):

    draft (the kind's own composer, the knowledge of what it can be made of) -> check it in plain code (validate, and a preview where a
    preview only reads) -> SAVE it -> done; a check that fails goes back to the model as the problem with its last draft, TRIES times;
    a question only the owner can answer is asked once, on the page, and the build waits for the answer.

It acts on the server, never by pressing the page (the page-driven road lost the ask on the way: the routine builder opened and stayed
empty, 2026-11-13). Its only memory is this build's own steps. Saving is its to press (the owner, 2026-11-13: "yes let's save it");
anything that leaves the computer is never pressed here - a report whose executor writes is saved without its preview, a routine is
saved off its clock's first slot (save_source), and a secret is the owner's to paste into its own box."""
import json, re, threading, time, uuid
from loguru import logger
from . import shipped

TRIES = 3                        # drafts after a failed check before it says it is stuck
KEEP = 3600                      # a finished build is forgotten an hour later
BUILDS, _LOCK = {}, threading.Lock()
NOUN = {'report': 'report', 'dashboard': 'dashboard', 'workflow': 'routine', 'skill': 'skill'}


def _step(b, text, kind='done'): b['steps'].append({'kind': kind, 'text': str(text)[:500]})
def _ask(b, q): b['ask'] = str(q)[:600]; return 'ask'
def _stuck(b, why): b['error'] = str(why)[:600]; _step(b, why, 'failed'); return 'stuck'


def _context(store) -> dict:
    """What it may read about the owner's work beside what each composer reads (the owner: "it can read job.md and soul.md if it wants")."""
    out = {}
    for k, name in (('job', 'JOB.md'), ('soul', 'SOUL.md')):
        try: t = str(store.doc(k) or '').strip()
        except Exception: t = ''
        if t: out[f'the_owner_{name}'] = t[:3000]
    return out


# ── the kinds: one turn each - draft, check, save ──────────────────────────────────────────────────────────────────────────
def _save_source(store, cfg: dict) -> int:
    from . import server
    title = str(cfg.get('title') or 'Untitled').strip()
    try: return server.save_source(server.SourceBody(Channel='report', Address=title, Active=1, ConfigJson=json.dumps(cfg)))['sourceId']
    except server.HTTPException as e: raise ValueError(e.detail) from e


def preview_problem(store, cfg: dict) -> str:
    """'' when the report's dry run answered; else what went wrong. A report whose executor WRITES is not previewed - its dry run would
    post (server.report_preview) - and is said so instead."""
    from . import scopes, server
    if any(scopes.kind_of(s.get('type'), s) != 'read' for s in [cfg, *(s for s in cfg.get('sources') or [] if isinstance(s, dict))] if s.get('type')): return ''
    out = server.report_preview(cfg)
    return '' if out.get('ok') else str(out.get('error') or 'the preview did not answer')


def _source_turn(store, b, llm, kind: str) -> str:
    from . import compose, dashboards
    fn = {'report': compose.compose, 'dashboard': compose.compose_dashboard, 'workflow': compose.compose_workflow}[kind]
    out = fn(store, b['words'], llm, answers={**b['answers'], **_context(store)} or None)
    if out.get('questions'): return _ask(b, out['questions'][0])
    # ...a routine that only reads is a report (compose_workflow's own verdict): built as one, and said
    if kind == 'workflow' and isinstance(out.get('report'), dict):
        b['kind'] = kind = 'report'; out = {'config': out['report']}
        _step(b, 'It only reads and reports, so I set it up as a report')
    if out.get('error') or not isinstance(out.get('config'), dict): return _stuck(b, out.get('error') or f'I could not draft the {NOUN[kind]}.')
    cfg = out['config']
    _step(b, f"Drafted: {cfg.get('title') or NOUN[kind]}")
    if kind == 'dashboard':
        ok, why = dashboards.validate(cfg, store)
        if ok:
            probs = dashboards.problems(cfg, dashboards.collect(store, cfg))
            why = '; '.join(map(str, probs))[:400] if probs else ''
    elif kind == 'report':
        ok, why = compose.validate(store, cfg)
        why = '' if ok else why
        if not why: why = preview_problem(store, cfg)
    else: why = ''
    if not why:
        try: b['ref'] = _save_source(store, cfg)
        except ValueError as e: why = str(e)
    if why:
        b['answers']['problem_with_your_last_draft'] = why
        _step(b, f'Checked it: {why}', 'failed'); return 'retry'
    b['link'] = f"#report={b['ref']}"
    _step(b, f"Saved {cfg.get('title') or 'it'}" + (' - previewed first' if kind != 'workflow' else '')); return 'done'


SKILL_SYSTEM = shipped.prompt('build-skill')


def _skill_turn(store, b, llm) -> str:
    from . import skills
    conns = sorted({c['Type'] for c in store.list_connectors() if c.get('Active')})
    user = {'request': b['words'], 'connection_types': conns, **b['answers'], **_context(store), **({'example_email': b['example']} if b.get('example') else {})}
    try: out = json.loads(_json_part(llm(SKILL_SYSTEM, json.dumps(user, default=str), max_tokens=2000)))
    except Exception as e: return _stuck(b, f'I could not draft the skill: {str(e)[:200]}')
    if out.get('questions'): return _ask(b, (out['questions'] if isinstance(out['questions'], list) else [out['questions']])[0])
    text = str(out.get('text') or '')
    try:
        pb = skills.check(text)
        if skills.read(skills.slugify(pb['name'] or pb['title'])) is not None: raise ValueError(f'a skill named {pb["name"] or pb["title"]!r} already exists - choose another name')
        _step(b, f"Drafted: {pb['title']}")
        b['ref'] = skills.write('new', text)
    except ValueError as e:
        b['answers']['problem_with_your_last_draft'] = str(e)
        _step(b, f'Checked it: {e}', 'failed'); return 'retry'
    b['link'] = f"#skill={b['ref']}"
    _step(b, f"Saved the skill {pb['title']}"); return 'done'


def _json_part(s: str) -> str:
    s = str(s or ''); i, j = s.find('{'), s.rfind('}')
    if i < 0 or j < i: raise ValueError('the answer was not JSON')
    return s[i:j + 1]


def _secretish(key: str) -> bool:
    from .guard import WRITE_ONLY_CONFIG, _secretish as named
    return named(key or '') or any(str(key or '').lower() in keys for keys in WRITE_ONLY_CONFIG.values())


# ...and the words on its box, for a proposed connection's keys too (server connection.create, 2026-11-15): it had a word list of its own, which
# let a passphrase and a signing key through and dropped a refresh interval. Its two words this list lacked are kept - passwd, bearer
_SECRET_WORDS = re.compile(r'(password|passwd|passphrase|secret|token|bearer|api[ _-]?key|private[ _-]?key|access key|client key|xox[bp]-)', re.I)

def secretish(key: str = '') -> bool:
    "A secret by its key (_secretish, the one the setup's own SAVE uses) or by its words."
    return _secretish(key) or bool(_SECRET_WORDS.search(str(key or '')))


def _turn(store, b, llm) -> str:
    k = b['kind']
    if k == 'skill': return _skill_turn(store, b, llm)
    return _source_turn(store, b, llm, k)


# ── the one loop ──────────────────────────────────────────────────────────────────────────────────────────────────────────
def _run(store, b):
    from . import concierge
    try:
        llm = concierge._compose_llm(store)
        if not llm: b['no_ai'] = True; _stuck(b, concierge.no_brain()); return
        for _ in range(TRIES):
            got = _turn(store, b, llm)
            if got != 'retry': break
        else: _stuck(b, f"I could not get the {NOUN[b['kind']]} to pass its check: {b['answers'].get('problem_with_your_last_draft')}")
        if got == 'done': b['done'] = True
    except Exception as e:
        logger.exception('build: the setup failed')
        _stuck(b, f'Something broke while setting it up: {str(e)[:200]}')
    finally:
        b['busy'], b['at'] = False, time.time()
        store.audit('build', 0, b['kind'], 'assistant', detail={'id': b['id'], 'done': b['done'], 'ref': b.get('ref'), 'steps': len(b['steps'])})


def _go(store, b):
    b['busy'], b['ask'], b['error'], b['no_ai'] = True, '', '', False
    b['thread'] = threading.Thread(target=_run, args=(store, b), daemon=True, name=f"build-{b['id']}"); b['thread'].start()


def start(store, kind: str, words: str, example: dict = None) -> dict:
    """Begin building `kind` from the owner's `words`."""
    if kind not in NOUN: raise ValueError(f'nothing called {kind!r} can be set up')
    words = str(words or '').strip()
    if not words: raise ValueError(f'Say what the {NOUN[kind]} should do.')
    with _LOCK:
        now = time.time()
        for k in [k for k, v in BUILDS.items() if not v['busy'] and now - v['at'] > KEEP]: BUILDS.pop(k, None)
        bid = uuid.uuid4().hex[:12]
        b = BUILDS[bid] = {'id': bid, 'kind': kind, 'words': words, 'ref': None, 'example': example,
                           'answers': {}, 'steps': [], 'ask': '', 'error': '', 'done': False, 'busy': False, 'link': '', 'at': now}
    _step(b, words, 'you')      # what was asked, first
    _go(store, b)
    return view(b['id'])


def answer(store, bid: str, text: str) -> dict:
    """The owner answered its question - or, after it got stuck, said what to change: the build goes on from there."""
    b = BUILDS.get(bid)
    if not b: raise KeyError(bid)
    if b['busy']: return view(bid)
    text = str(text or '').strip()
    if not text: raise ValueError('Say the answer.')
    b['answers'][b['ask'] or 'what_the_owner_said'] = text
    _step(b, text, 'you')
    _go(store, b)
    return view(bid)


def view(bid: str) -> dict | None:
    b = BUILDS.get(bid)
    if not b: return None
    return {'id': bid, 'kind': b['kind'], 'steps': list(b['steps']), 'busy': b['busy'], 'ask': '' if b['busy'] else b['ask'],
            'error': '' if b['busy'] else b['error'], 'no_ai': bool(b.get('no_ai')), 'done': b['done'], 'ref': b.get('ref'), 'link': b.get('link') or ''}
