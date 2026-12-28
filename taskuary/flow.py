"""A workflow as steps: code runs what is the same every time, a model only where a step asks for one.

A workflow used to be ONE prompt an agent re-read on every run: it redid the SQL, the API calls and the file moves by its own
choices each time, and nothing was recorded per step (the owner, 2026-10-18: "it just runs the same prompt over and over even if
part of it should be deterministic ... so that part is repeatable if no errors"). Reports already had the answer - a typed source
card, executed by plain code, with ONE model call on top - so a workflow step of kind `source` IS a report source card, run
through the same gate, connection and scope ladder (reports.gate / resolve_cfg / executor_for), with the same yes-gated proposal
below scope (proposals 'run_tool').

cfg['flow'] = [{id, kind, label, only_if?, ...the kind's own keys}], top to bottom:
  source  a report source card - read or write any catalog type          -> head, body, rows
  ai      one model call that judges, summarizes or drafts (text|yes_no|fields) -> answer / why / fields
  task    a task opened by code, from the templated text                -> TQ-n
  draft   an email the routine writes on its run task and sends (slots.draft) -> sent, or the card that waits for his Send
  agent   the escape hatch, always last: the run task handed to an agent with what the steps above found

`only_if` is the branch without a model: {"step": "s2", "is": "yes"|"no"|"rows"|"empty"}. Later steps read earlier output with
{{s1}} (its body), {{s1.head}}, {{s1.rows}}, {{s2.answer}}, {{s2.why}}, {{s2.fields.amount}}, {{inputs.x}}, {{run.date}},
{{run.trigger}} - by id, or by the step's label. Braces, not the report prompt's [type.label]: brackets are T-SQL ([dbo].[x]).

AI runs three times at most: once at setup (compose.compose_workflow drafts the steps), at a workflow's own `ai` steps, and on
demand after a failure (repair, which only ever PROPOSES a changed list unless the owner set repair to auto).
A workflow with no `flow` is one agent step (steps_of), so every workflow saved before this runs exactly as it did.
"""
import hashlib, json, re, time
from .say import said as _said            # a failure written to the chat is said in his words (say.py)
from datetime import datetime
from loguru import logger

from .timewords import plural
from . import databases, redact, workerstate
from .store import task_ref
from . import processing_order as po
from . import shipped

KINDS = ('source', 'ai', 'task', 'draft', 'agent')
KIND_WORDS = {'source': 'Read/write a system', 'ai': 'AI judgment', 'task': 'Open a task', 'draft': 'Send a message', 'agent': 'Hand to an agent'}
USES_AI = ('ai', 'agent')            # what "no AI used" is counted from: a draft step lays the words its AI step wrote
STEP_KEYS = ('id', 'kind', 'label', 'only_if')
ONLY_IF = ('yes', 'no', 'rows', 'empty')
OUTPUTS = ('text', 'yes_no', 'fields')
BODY_CAP, MAX_STEPS = 4000, 20
NOT_A_STEP = ('agent', 'assistant', 'zoho_monthly_invoices', 'image_generate')   # the agent is its own kind; the others are whole jobs
AI_TYPES = ('digest',)          # a read the reports road runs with a model inside it (the sent-words judge): counted as AI
# what a step connects with is the step's as saved: a token in one would let a row or a mail choose where the card's credentials
# go (reports.CONNECTION_KEYS). `url` is the page a read reads - pasting a link an earlier step found into it is the point.
FIXED = ('type', 'connector_id')
# WHAT A STEP READ NEVER BECOMES CODE (reports.run_python_script): the script a step runs, and the file it runs, are what the owner
# saved - no token is ever laid into them, not even an input's. What an earlier step read reaches the script as its stdin (`input`).
CODE_KEYS = {'python_script': ('script', 'path')}
CODE_PASTE = ('the script is run exactly as saved - nothing can be pasted into it or into its path. Hand what an earlier step read '
              'to it as `input` (it arrives on stdin), and read it there')
def code_keys(s: dict) -> tuple: return CODE_KEYS.get((s or {}).get('type'), ())
def pasted_code(s: dict) -> list: return [k for k in code_keys(s) if _refs(s.get(k))]


def fixed_keys() -> tuple:
    from .reports import CONNECTION_KEYS
    return (*FIXED, *sorted(CONNECTION_KEYS - {'url', 'connector_id'}))
TOKEN = re.compile(r'\{\{\s*([^{}\n]{1,120}?)\s*\}\}')

FLOW_AI_SYSTEM = shipped.prompt('flow-ai-step')
# what a step read stands inside these in an AI prompt; a marker inside the data itself is defused, so it cannot close its fence
FENCE = re.compile(r'<<<\s*(?:end data|data from)', re.I)

# A WORKFLOW IS A GOAL (the owner, 2026-10-18): when the world under a step moves - a page changed its layout, a column or a URL
# moved, an API renamed a field - the repair is applied by itself and the run goes on, because the goal did not change. The owner
# is asked only when it did, or when the change is large, or when it would write or send somewhere new (auto_ok).
REPAIR_SYSTEM = shipped.prompt('flow-repair')
REPAIR_GARBLED = 'the AI gave no change to the steps that could be used, so nothing was changed'
MAX_REPAIRS = 2                 # per run: a third try is a loop, not a fix - the run stops and says so, with Fix with AI on it
REPAIR_MODES = ('auto', 'propose', 'off')
WHERE = ('path', 'to', 'folder', 'bucket', 'key', 'prefix', 'container', 'blob', 'object', 'table', 'url', 'database', 'channel', 'list')
# what a SQL write reaches - the verb and the object: an UPDATE of one table repaired into a DELETE from another is a new place
SQL_WRITE = re.compile(r'(?i)\b(insert\s+into|update|delete\s+from|delete|merge\s+into|truncate\s+table|drop\s+table|alter\s+table|'
                       r'create\s+table|exec(?:ute)?)\s+([\w\[\]."`]+)')
# a change to any of these is never "small", whatever the model calls it: what a step is, and whom and when it reaches
SIZE_KEYS = ('kind', 'type', 'connector_id', 'only_if', 'to', 'cc', 'assignee', 'channel', 'method')


def repair_mode(cfg: dict) -> str:
    """auto (the default): a same-goal fix is kept at once; propose: every fix waits on the owner; off: a failure just stops."""
    m = str((cfg or {}).get('repair') or 'auto')
    return m if m in REPAIR_MODES else 'auto'


def _addrs(v) -> list:
    v = v if isinstance(v, list) else [v]
    return [a.strip().lower() for x in v for a in str(x or '').replace(';', ',').split(',') if a.strip()]


def targets(flow) -> set:
    """Every place a list of steps reaches: the systems it reads, and - the part a self-repair may never widen - who it sends to,
    whom it opens work for, and where and how hard it writes. Read off the steps as written, before any output is pasted in,
    so nothing the workflow read can add one."""
    from . import scopes
    from .reports import CONNECTION_KEYS, card_of
    out = set()
    for s in flow or []:
        k = s.get('kind') if isinstance(s, dict) else None
        if k == 'draft': out |= {f'send:{a}' for a in _addrs(s.get('to')) + _addrs(s.get('cc'))}
        elif k == 'task': out.add(f"task:{s.get('assignee') or 'owner'}")
        elif k == 'agent': out.add('agent')
        elif k == 'source':
            t, cid = s.get('type'), s.get('connector_id') or ''
            out.add(f"system:{card_of(t)}:{cid}")
            # WHERE THE CARD'S CREDENTIALS GO, when the step names it itself (reports.CONNECTION_KEYS): a repair that moved `server`
            # or `base_url` would hand the card's token to a host a page or a mail named. `url` is the page a reader or a scraper
            # reads (its key goes to the provider), and a page that moved is the repair this is for - so it is not counted here.
            out |= {f"creds:{card_of(t)}:{x}:{_host(s.get(x))}" for x in sorted(CONNECTION_KEYS - {'connector_id', 'url', 'endpoint'}) if s.get(x)}
            if writes(t, s): out.add(f"write:{scopes.needs(t)}:{t}:{cid}:" + '|'.join(str(s.get(x) or '') for x in WHERE))
            # a SQL card is read-level in scopes, yet a card with write access runs the statement as written: an UPDATE repaired
            # into a DELETE FROM is a wider write whatever the card's level, so the statement's verb and object count on every card
            out |= {f"write:{t}:{cid}:{' '.join(v.lower().split())}:{o.strip(chr(34) + '[]`').lower()}"
                    for v, o in SQL_WRITE.findall(str(s.get('query') or s.get('script') or ''))}
            if str(s.get('method') or 'GET').upper() not in ('GET', 'HEAD'): out.add(f"method:{card_of(t)}:{cid}:{str(s['method']).upper()}")
            # THE CODE A STEP RUNS is a place of its own: a repair that rewrote a script, or pointed the step at another file, runs
            # something the owner never read - so it always waits for their yes, whatever the model calls its size
            out |= {f"code:{t}:{k}:{hashlib.sha256(str(s.get(k) or '').encode()).hexdigest()[:16]}" for k in code_keys(s) if s.get(k)}
    return out


def _host(v) -> str:
    from urllib.parse import urlsplit
    v = str(v or '').strip().lower()
    return (urlsplit(v).hostname or v) if '://' in v else v


def size_of(d: list) -> str:
    """'large' when a repair adds or drops a step, or changes what a step IS or whom and when it reaches (SIZE_KEYS) - read off the
    diff, so a new recipient the model calls "small" is still large."""
    return 'large' if any(x['change'] != 'changed' or any(k['key'] in SIZE_KEYS for k in x['keys']) for x in d) else 'small'


def steps_of(cfg: dict) -> list:
    """The steps a run walks - the saved flow, a saved report's sources (report_steps), or the one agent step every prompt-only workflow
    always was."""
    f = (cfg or {}).get('flow')
    if isinstance(f, list) and f: return f
    if (r := report_steps(cfg)): return r
    return [{'id': 's1', 'kind': 'agent', 'label': 'Agent works it', 'prompt': (cfg or {}).get('prompt') or '', 'skill': (cfg or {}).get('skill') or ''}]


def held(cfg: dict) -> list:
    """The steps as a run reads them (agent_brief): its agent step with the words and skill it runs by - a lone one the routine's own, one
    behind other steps its own first. The one 'before' a change is read against: its card, its record and its press's check."""
    s = steps_of(cfg)
    if not (s and isinstance(s[-1], dict) and s[-1].get('kind') == 'agent'): return s
    first, then = (s[-1], cfg) if len(s) > 1 else (cfg, s[-1])
    return [*s[:-1], {**s[-1], **{k: first.get(k) or then.get(k) or '' for k in ('prompt', 'skill')}}]


def report_steps(cfg: dict) -> list:
    """A SAVED REPORT'S SOURCES AS THE STEPS ITS RUN READS OR WRITES (the owner, 2026-11-25: "saved report can write on schedule if you
    authorize it on setup"): each a `source` step by its place, so a report's write is a routine's write - its card, its "Always approve
    this step" (grant), and his standing yes read by the same key. [] for a routine, an agent job, or a report Taskuary runs itself."""
    from .compose import NOT_A_SOURCE, REPORT_KEYS
    cfg, t = cfg or {}, str((cfg or {}).get('type') or '')
    if cfg.get('flow') or not t or t in ('agent', *NOT_A_SOURCE): return []
    subs = [x for x in cfg.get('sources') or [] if isinstance(x, dict) and x.get('type')] or [{k: v for k, v in cfg.items() if k not in REPORT_KEYS}]
    return [{**x, 'id': f'source{i}', 'kind': 'source', 'label': x.get('label') or x.get('type')} for i, x in enumerate(subs, 1)]


def held_writes(store, sid, cfg: dict) -> list:
    "The steps of saved report `sid` that write to a connected system and that he has not always approved as saved: each waits for his press."
    from . import scopes
    return [x for x in report_steps(cfg) if writes(x['type'], x) and scopes.reaches(x['type'], x) and not standing(store, sid, x)]


def is_flow(cfg: dict) -> bool:
    """Anything but a lone agent step runs here; a lone agent step is the agent road it has always been."""
    s = steps_of(cfg)
    return not (len(s) == 1 and s[0].get('kind') == 'agent')


def slug(s) -> str: return ' '.join(str(s or '').lower().replace('_', ' ').replace('-', ' ').split())


def _refs(v) -> list:
    """Every step a value's tokens name - the part before the first dot."""
    if isinstance(v, dict): return [r for x in v.values() for r in _refs(x)]
    if isinstance(v, list): return [r for x in v for r in _refs(x)]
    return [m.group(1).split('.', 1)[0].strip() for m in TOKEN.finditer(v)] if isinstance(v, str) else []


# WHAT A STEP READ NEVER BECOMES SQL: a vendor's name, a row or a mail pasted into a query is text that can end it and write its own.
# The owner's inputs and the run's facts may still fill one; a judgement on the rows belongs to an AI step or "only if".
SQL_KEYS = ('query', 'filter')
RESERVED = ('inputs', 'run', 'mail')           # names the run keeps for itself - never a step's
SQL_PASTE = ("the query cannot have an earlier step's output pasted into it - what a step read could rewrite the query. Keep the query "
             'fixed, and judge its rows in an AI step or with "only if"')
def pasted_sql(s: dict) -> list:         # ...a SQL step's statement whichever field names it (databases.stated, the one reader)
    return [r for v in (*(s.get(k) for k in SQL_KEYS), *(databases.stated(s) if s.get('type') in databases.SQL else ())) for r in _refs(v) if r not in ('inputs', 'run')]


def writes(t: str, step: dict = None) -> bool:
    "Does this step change something - what its call is (scopes.kind_of, the one answer: a SQL statement by its grammar, an unclassified type a write)?"
    from . import scopes
    return scopes.kind_of(t, step) != 'read'


def validate(store, flow, strict: bool = False) -> tuple:
    """(ok, why) - a broken list is never saved. `strict` (the composer) also refuses a type whose connection is not ready."""
    from . import compose
    from .reports import REGISTRY, PLANNED
    if not isinstance(flow, list) or not flow: return False, 'the workflow has no steps'
    if len(flow) > MAX_STEPS: return False, f'a workflow holds at most {MAX_STEPS} steps'
    seen = {}
    for n, s in enumerate(flow, 1):
        if not isinstance(s, dict): return False, f'step {n} is not a step'
        sid, kind, label = str(s.get('id') or '').strip(), s.get('kind'), str(s.get('label') or '').strip()
        at = f"step {n}{f' ({label})' if label else ''}"
        if not sid: return False, f'{at} has no id'
        if sid in seen: return False, f'{at}: two steps answer to "{sid}"'
        if sid in RESERVED or slug(label) in RESERVED: return False, f'{at}: "{sid}" is a name the run keeps for itself'
        if kind not in KINDS: return False, f"{at}: unknown kind {kind!r} - one of {', '.join(KINDS)}"
        if kind == 'agent' and n != len(flow): return False, f'{at}: handing to an agent is always the last step'
        known = {**seen, **{slug(v['label']): k for k, v in seen.items() if v.get('label')}}
        for r in _refs({k: v for k, v in s.items() if k not in STEP_KEYS}):
            if r not in RESERVED and r not in known and slug(r) not in known:
                return False, f'{at} reads {{{{{r}}}}}, which is not a step before it'
        oi = s.get('only_if')
        if oi:
            if not isinstance(oi, dict) or oi.get('step') not in seen: return False, f'{at}: "only if" must name a step before it'
            if oi.get('is') not in ONLY_IF: return False, f"{at}: \"only if\" is one of {', '.join(ONLY_IF)}"
        # `_write` commits a SQL batch on a read-level card: only an approved proposal or the card's own authority sets one
        if any(str(k).startswith('_') for k in s): return False, f"{at}: a setting starting with _ is Taskuary's own, never a step's"
        if kind == 'source':
            t, pasted = s.get('type'), [k for k in fixed_keys() if _refs(s.get(k))]
            if pasted: return False, f"{at}: {', '.join(pasted)} cannot come from an earlier step - it says where the step connects"
            if pasted_sql(s): return False, f"{at}: {SQL_PASTE}"
            if pasted_code(s): return False, f"{at}: {CODE_PASTE}"
            if t not in REGISTRY or t in PLANNED: return False, f'{at}: unknown system type {t!r}'
            if t in NOT_A_STEP: return False, f'{at}: {t} is not a step - use the agent step for work that needs an agent'
            if strict:
                ok, why = compose.validate_source(store, s, 'step')
                if not ok: return False, f'{at}: {why}'
            else:
                missing = [k for k in compose.REQUIRED.get(t, ()) if not any(s.get(a) for a in k.split('|'))]
                if missing: return False, f"{at} is not finished: it has no {' / '.join(missing)}"
        elif kind == 'ai':
            if not str(s.get('prompt') or '').strip(): return False, f'{at} has no prompt'
            if (s.get('output') or 'text') not in OUTPUTS: return False, f"{at}: the answer is one of {', '.join(OUTPUTS)}"
            if s.get('output') == 'fields' and not [f for f in s.get('fields') or [] if str(f).strip()]: return False, f'{at}: name the fields it fills'
        elif kind == 'task' and not str(s.get('title') or '').strip(): return False, f'{at}: the task has no title'
        elif kind == 'task' and s.get('priority') and not po.known(s['priority']): return False, f"{at}: the priority is one of {', '.join(po.LEVELS)}"
        elif kind == 'draft':
            if (s.get('channel') or 'email') != 'email': return False, f'{at}: a draft step writes email'
            if not str(s.get('to') or '').strip() or not str(s.get('about') or '').strip(): return False, f'{at}: say who it goes to and what it is about'
        elif kind == 'agent' and not (str(s.get('prompt') or '').strip() or str(s.get('skill') or '').strip()):
            return False, f'{at}: say what the agent should do'
        seen[sid] = s
    return True, ''


# ── a workflow that only reads is a report ──────────────────────────────────────────────────────────────────────────────
# A WORKFLOW DOES SOMETHING: it moves data from one system to another, opens work, drafts what goes out - and every run of it is
# a task (the owner, 2026-10-18). Steps that only read and judge, with nothing written, opened or sent, are a report wearing the
# wrong shape: the right tool reads on its schedule, summarizes once and lands under Reports, and makes no task to close.
def only_reads(steps) -> bool:
    """True when nothing in the list writes, opens, drafts or hands to an agent - read steps and AI judgements only."""
    return bool(steps) and all(isinstance(s, dict) and (s.get('kind') == 'ai' or (s.get('kind') == 'source' and not writes(s.get('type'), s)))
                               for s in steps)


def as_report(cfg: dict) -> dict:
    """The same reads as a report config: each read step its source card, the AI step's prompt its summary instruction - with a
    {{sN}} token turned into the report's own [type.label] token, so the rows still land where the prompt talked about them."""
    steps = [s for s in (cfg or {}).get('flow') or [] if isinstance(s, dict)]
    srcs = [{**{k: v for k, v in s.items() if k not in STEP_KEYS}, 'label': s.get('label') or s.get('type')} for s in steps if s.get('kind') == 'source']
    keys = {s['id']: f"[{s.get('type')}.{slug(s.get('label') or s.get('type'))}]" for s in steps if s.get('kind') == 'source'}
    def tok(m):
        head = m.group(1).split('.', 1)[0].strip()
        return keys.get(head, '') if '.' not in m.group(1) else ''
    prompt = '\n\n'.join(TOKEN.sub(tok, str(s.get('prompt') or '')).strip() for s in steps if s.get('kind') == 'ai')
    out = {'title': (cfg or {}).get('title') or '', **({'ai_prompt': prompt} if prompt else {}),
           **{k: cfg[k] for k in ('cron', 'daily_at', 'every_minutes', 'on_startup') if (cfg or {}).get(k)}}
    if len(srcs) == 1: return {**out, **srcs[0]}
    return {**out, 'type': srcs[0]['type'] if srcs else 'rest', 'sources': srcs}


# ── templating ──────────────────────────────────────────────────────────────────────────────────────────────────────────
def context(cfg: dict, trigger: str = 'manual', sid=None, outputs: dict = None, mail: dict = None) -> dict:
    """What a token can name: the steps run so far (their records, `full` bodies kept beside them), the inputs, the run - and, on a
    run a mail started (workflows.from_mail), that mail: {{mail.from}}, {{mail.subject}}, {{mail.body}}. The mail is someone else's
    words, so it is DATA like a step's read: fenced in an AI prompt, and never pasted into a query (pasted_sql)."""
    return {'steps': dict(outputs or {}), 'labels': {}, 'inputs': (cfg or {}).get('inputs') or {}, 'mail': dict(mail or {}),
            'run': {'date': datetime.now().strftime('%Y-%m-%d'), 'trigger': trigger, 'source_id': sid, 'title': (cfg or {}).get('title') or ''}}


def _add(ctx, step, rec, full=None):
    ctx['steps'][rec['id']] = {**rec, 'body': full if full is not None else rec.get('body', '')}
    if step.get('label'): ctx['labels'][slug(step['label'])] = rec['id']


def _value(ctx, path: str):
    head, *rest = [p.strip() for p in path.split('.')]
    if head in RESERVED:
        v = ctx.get(head) or {}
        for k in rest: v = v.get(k) if isinstance(v, dict) else None
        return v
    rec = ctx['steps'].get(head) or ctx['steps'].get(ctx['labels'].get(slug(head), ''))
    if rec is None: return None
    if not rest: return rec.get('body', '')
    k = rest[0]
    # ...a text step's answer IS its text (the visual audit, 2026-11-13: a draft "from {{s2.answer}}" off a text step named nothing)
    if k == 'answer': return ('yes' if rec['answer'] else 'no') if rec.get('answer') is not None else rec.get('body') if rec.get('kind') == 'ai' else None
    if k == 'fields' and len(rest) > 1: return (rec.get('fields') or {}).get(rest[1])
    if k in ('head', 'rows', 'why', 'body', 'task', 'status', 'error'): return rec.get('ref' if k == 'task' else k)
    return None


def render(v, ctx, warnings: list = None, cap: int = None, fence: bool = False):
    """Every {{token}} in strings, through dicts and lists. A token that names nothing stays visible and is a warning. `fence` (an AI
    prompt) stands what an earlier step read between data markers - the owner's inputs and the run's own facts are not data."""
    from .reports import AI_CHARS, BODY_CHARS
    cap = cap or BODY_CHARS
    if isinstance(v, dict): return {k: render(x, ctx, warnings, cap, fence) for k, x in v.items()}
    if isinstance(v, list): return [render(x, ctx, warnings, cap, fence) for x in v]
    if not isinstance(v, str): return v
    def swap(m):
        got = _value(ctx, m.group(1))
        if got is None:
            if warnings is not None: warnings.append(f'{m.group(0)} names nothing - left as written')
            return m.group(0)
        s = got if isinstance(got, str) else json.dumps(got, default=str) if isinstance(got, (dict, list)) else str(got)
        if len(s) > cap: s = s[:cap] + ('\n…(data truncated here - later rows were NOT shown to you)' if cap == AI_CHARS else '')
        path = m.group(1).strip()
        if not fence or path.split('.', 1)[0].strip() in ('inputs', 'run'): return s
        return f"\n<<<data from {path}>>>\n{FENCE.sub('<< <', s)}\n<<<end data>>>\n"
    return TOKEN.sub(swap, v)


def _skip(step, ctx) -> str:
    """Why this step does not run this time ('' = it runs): its only_if against the named step's answer or rows."""
    oi = step.get('only_if')
    if not oi: return ''
    rec = ctx['steps'].get(oi.get('step')) or {}
    if rec.get('status') in ('skipped', None): return f"skipped - {oi.get('step')} did not run"
    want, ans, rows = oi.get('is'), rec.get('answer'), rec.get('rows') or 0
    held = {'yes': ans is True, 'no': ans is False, 'rows': rows > 0, 'empty': rows == 0}.get(want, False)
    return '' if held else f"skipped - {rec.get('label') or oi.get('step')} was not {'has rows' if want == 'rows' else want}"


# ── one step ────────────────────────────────────────────────────────────────────────────────────────────────────────────
def _source(store, step, ctx, llm, tid, dry, warns, title):
    from . import artifacts, proposals, reports, scopes
    raw = {k: v for k, v in step.items() if k not in STEP_KEYS and not str(k).startswith('_')}
    if pasted_sql(raw): raise RuntimeError(SQL_PASTE)       # saved before validate refused it: what a step read never rewrites a query
    if pasted_code(raw): raise RuntimeError(CODE_PASTE)
    # ...A SCRIPT IS HANDED EVERY ROW THE READ BEFORE IT GOT (the stress round, 2026-11-18): cut at the AI pass's budget, a read of 150 rows reached
    # the script as 116 and its total was a quarter short, said as the total. A step keeps what its read returned (wide_rows), each reader
    # caps it as it must - an AI prompt saying where it was cut (render), the run's record at BODY_CAP - and a script takes it whole
    cfg = {**render(raw, ctx, warns, reports.WIDE_CHARS if code_keys(raw) else None), **{k: raw[k] for k in (*fixed_keys(), *code_keys(raw)) if k in raw}}
    t, w, run = cfg.get('type'), writes(cfg.get('type'), cfg), ctx['run']
    if run.get('in_chat'):
        if w: raise RuntimeError('This step would write after its inputs were filled in. The read stopped.')
        if t == 'calendar': cfg['_task'] = tid
    from . import apiwrites
    try:
        if t in map(apiwrites.rtype, apiwrites.types()): reports.gate(store, cfg, routine_step=True)
        else: reports.gate(store, cfg)
        why = ''
    except PermissionError as e:
        if not w: raise
        why = str(e)
    # A WRITE WAITS FOR HIS PRESS (the owner, 2026-11-25: "to write to the systems or any connector should require approval mechanically") -
    # unless he always approved THIS step of THIS routine as saved (standing). His own saved script is not a connector's (scopes.reaches)
    from_mail = run.get('trigger') == 'mail' or bool(ctx.get('mail'))
    if not why and w and scopes.reaches(t, cfg) and (from_mail or not standing(store, run.get('source_id'), step, cfg)):
        why = WAITS
    if why:
        if dry: return {'status': 'dry', 'head': f'would wait for your yes: {t}', 'why': why[:300], 'body': json.dumps(cfg, indent=1, default=str)}
        # ...the same review an agent's run_tool proposal is; `key` is the call as it runs, which his "always" press keeps (grant)
        fr = {'flow_run': {'source_id': run['source_id'], 'run_id': run['run_id'], 'step': step.get('id'), 'key': step_key(step, cfg)}} if run.get('run_id') else {}
        if fr:
            from . import workflows
            src = store.get_source(run['source_id'])
            if from_mail or requires_review(cfg) or workflows.ask_of(workflows.cfg_of(src)):
                fr['flow_run'].pop('key')
        p = proposals.queue(store, tid, {'action': 'run_tool', **cfg, 'why': f"workflow {title} step {step.get('label') or step.get('id')}", **fr}, 'workflow')
        if not p: raise RuntimeError(f'{why} - and the proposal to run it was refused')
        return {'status': 'waiting', 'head': 'waiting for your yes', 'why': why[:300], 'review_id': p['reviewId']}
    if dry and w: return {'status': 'dry', 'head': f'would run {t}', 'body': json.dumps(cfg, indent=1, default=str)}
    with reports.wide_rows(): head, body = reports.executor_for(t)(reports.resolve_cfg(store, cfg))
    return {'head': str(head)[:300], 'body': body or '', 'rows': len(artifacts.rows_from_body(body or ''))}


# ── his standing yes: "always approve this step for this routine" ───────────────────────────────────────────────────────────────────────
# The owner, 2026-11-25: "for a routine that writes to a system we can have a saved 'always approved' option for this specific call". Kept per
# routine, per step AS SAVED: the executor, its connection, its target and every other key it holds, before any output is pasted in. A step
# changed (another folder, another card, a repair) is another key, so it waits again; an agent's own call during the run is never a step.
STANDING, WAITS = 'routine_writes', 'a write to a connected system waits for your press'
# ...AND HIS YES IS FOR THE CALL HE PRESSED, ITS TARGETS FILLED IN (red team round 7: the key was the template, so `path: "{{s0.body}}"` wrote
# wherever an earlier read pointed it, unpressed). The key is the call as it runs - what an earlier step filled in included - less only the
# act's words (its catalogue text field), which a daily export changes as it should. A step with no template in its target keys the same
# saved or run, so the setup page's yes (write_steps) still covers it; one whose target an earlier step fills is a card each time it differs
def step_key(step: dict, cfg: dict = None) -> str:
    "The call as one key: what it runs, on which connection, and a hash of every key it runs with but its words (`cfg`: rendered; else as saved)."
    from .connectorcatalog import action_for, text_key
    s, base = step or {}, step if cfg is None else cfg
    words = text_key(action_for(s.get('type'))) if s.get('type') else None
    bare = {k: v for k, v in (base or {}).items() if k not in (*STEP_KEYS, words) and not str(k).startswith('_')}
    return f"{s.get('type') or ''}:{s.get('connector_id') or ''}:" + hashlib.sha256(json.dumps(bare, sort_keys=True, default=str).encode()).hexdigest()[:24]

def _standing(store) -> dict:
    try: got = json.loads(store.get_setting(STANDING) or '{}')
    except (TypeError, ValueError): got = {}
    return got if isinstance(got, dict) else {}

def standing(store, sid, step: dict, cfg: dict = None) -> bool:
    """Did he always approve this step of routine `sid` making exactly this call (`cfg`: as it runs; else as saved)? A yes kept before the
    key was the call (_saved_key) stands for the step while what it runs is what was saved - no earlier step fills in its target. A payment
    never has one (presspolicy.FLOOR)."""
    if requires_review(step): return False
    if sid:
        from . import workflows
        src = store.get_source(int(sid))
        if src and workflows.ask_of(workflows.cfg_of(src)): return False
    ks = (_standing(store).get(str(sid)) or {}) if sid else {}
    key = step_key(step, cfg)
    if key in ks: return not ks[key].get('revoked')
    return _saved_key(step) in ks and (cfg is None or step_key(step) == key)
def requires_review(step: dict) -> bool:
    """Payments and email sends have separate approval rules. An opaque MCP action cannot establish either exclusion."""
    from .yolo import review_tool
    return review_tool(step or {})
def _saved_key(step: dict) -> str:
    bare = {k: v for k, v in (step or {}).items() if k != 'label'}
    return f"{bare.get('type') or ''}:{bare.get('connector_id') or ''}:" + hashlib.sha256(json.dumps(bare, sort_keys=True, default=str).encode()).hexdigest()[:24]

def grant(store, fr: dict, actor: str, ran: bool = False, *, automatic=False) -> bool:
    """His "always" press on a routine's write card (`ran`: the call that card raised, its key the call as it ran) - that step of that routine
    making that call runs unpressed from now on, while the saved step still runs on the same tool and connection - or on its setup page,
    whose key is the step as saved now (a step changed since is another step)."""
    sid, key = str((fr or {}).get('source_id') or ''), str((fr or {}).get('key') or '')
    src = store.get_source(int(sid)) if sid.isdigit() else None
    if not src or not key: return False
    from . import workflows
    if workflows.ask_of(workflows.cfg_of(src)): return False
    step = next((x for x in steps_of(workflows.cfg_of(src)) if x.get('id') == fr.get('step')), None)
    if not step or requires_review(step) or (step_key(step).split(':')[:2] != key.split(':')[:2] if ran else step_key(step) != key): return False
    allx = _standing(store)
    if automatic and allx.get(sid, {}).get(key, {}).get('revoked'): return False
    allx.setdefault(sid, {})[key] = {'step': step.get('id'), 'label': step.get('label') or step.get('type') or '', 'at': datetime.now().strftime('%Y-%m-%d %H:%M')}
    store.set_setting(STANDING, json.dumps(allx), actor)
    store.audit('report', int(sid), 'always_approved', actor, detail={'step': step.get('id'), 'key': key})
    return True

def write_steps(store, sid, cfg: dict) -> list:
    """Every step of saved routine or report `sid` that writes to a connected system, as saved - its setup page's "Approve this write"
    (the owner, 2026-11-25), whose press is grant with this `key`, the same yes as the run card's "Always approve this step"."""
    from . import proposals, scopes, workflows
    return [{'step': x.get('id'), 'key': step_key(x), 'type': x.get('type'), 'what': proposals.tool_words(store, x), 'approved': standing(store, sid, x),
             **({'review_each_run': True} if requires_review(x) or workflows.ask_of(cfg) else {})}
            for x in steps_of(cfg) if x.get('kind') == 'source' and writes(x.get('type'), x) and scopes.reaches(x.get('type'), x)] + [
        {'step': (k := _click_key(cfg, r)), 'key': k, 'type': 'press', 'what': f"click {r['button']} on {r['site']}", 'approved': True} for r in allowed_clicks(store, sid, cfg)]

# ...AND THE BUTTONS ITS RUNS PRESS ON A SITE (the owner, 2026-12-23, of a time clock's Clock In: "it should still get a card but it should be auto
# approved like when using runs without asking with note routine explicitly allows it"): named on the card that saves the routine, kept here with
# his other standing yeses. Each is a button by its name on one site, for the steps as he approved them: a run's own repair is another key
def clicks(rows) -> list:
    "[{site, button}] as named, each site its host alone - a ValueError says what a row lacks."
    from urllib.parse import urlsplit
    out = []
    for r in rows if isinstance(rows, list) else [rows]:
        r = r if isinstance(r, dict) else {}
        u, name = str(r.get('site') or '').strip(), ' '.join(str(r.get('button') or '').split())
        host = (urlsplit(u if '://' in u else f'https://{u}').hostname or '') if u else ''
        if '.' not in host or not name: raise ValueError('each of `presses` is {"site": the address of the page, "button": the button\'s name on it}')
        if (x := {'site': host, 'button': name}) not in out: out.append(x)
    return out
def clicks_said(rows) -> str:
    by = {}
    for r in rows or []: by.setdefault(r['site'], []).append(r['button'])
    return '; '.join(f"{', '.join(b)} on {s}" for s, b in by.items())
def _click_key(cfg: dict, r: dict) -> str:
    return 'press:' + hashlib.sha256(json.dumps([held(cfg), r['site'], r['button'].casefold()], sort_keys=True, default=str).encode()).hexdigest()[:24]
def allowed_clicks(store, sid, cfg: dict) -> list:
    "The buttons routine `sid` may press as its steps stand now."
    ks = _standing(store).get(str(sid)) or {}
    return [v['click'] for k, v in ks.items() if isinstance(v, dict) and v.get('click') and k == _click_key(cfg, v['click'])]
def allow_clicks(store, sid, rows: list, actor: str) -> None:
    "His press on the routine's card: exactly these buttons, in place of any it had."
    from . import workflows
    cfg, allx = workflows.cfg_of(store.get_source(int(sid)) or {}), _standing(store)
    ks = {k: v for k, v in (allx.get(str(sid)) or {}).items() if not (isinstance(v, dict) and v.get('click'))}
    if not rows and ks == (allx.get(str(sid)) or {}): return
    at = datetime.now().strftime('%Y-%m-%d %H:%M')
    ks.update({_click_key(cfg, r): {'label': f"click {r['button']} on {r['site']}", 'click': r, 'at': at} for r in rows})
    if ks: allx[str(sid)] = ks
    else: allx.pop(str(sid), None)
    store.set_setting(STANDING, json.dumps(allx), actor)
    store.audit('report', int(sid), 'clicks_allowed', actor, detail={'clicks': rows})
def may_click(store, tid, url: str, verb: str, ctl: dict) -> bool:
    "Is this click, on a run of a routine, one of the buttons that routine allows? Never on a task a stranger wrote on."
    from urllib.parse import urlsplit
    from . import gate, workflows
    if verb != 'click' or (ctl or {}).get('role') not in ('button', 'link') or not str(tid or '').isdigit(): return False
    task = store.get_task(int(tid)) or {}
    if not (src := workflows.source_of(store, task)) or gate.theirs(store, tid): return False
    if workflows.trigger_of(task) == 'mail' or workflows.ask_of(workflows.cfg_of(src)): return False
    try: u = urlsplit(str(url or ''))
    except ValueError: return False
    name = ' '.join(str(ctl.get('name') or '').split()).casefold()
    return u.scheme == 'https' and any(r['site'] == u.hostname and r['button'].casefold() == name for r in allowed_clicks(store, src['SourceId'], workflows.cfg_of(src)))

def standing_list(store) -> list:
    "[{kind: 'routine_write', key, label, via}] - every routine step he always approved, for Settings -> Agent permissions (beside who he trusted)."
    out = []
    for sid, ks in _standing(store).items():
        src = store.get_source(int(sid)) if str(sid).isdigit() else None
        name = (src or {}).get('Address') or f'routine {sid}'
        out += [{'kind': 'routine_write', 'key': {'source_id': sid, 'key': k}, 'label': f"{name}: {v.get('label') or k}", 'via': 'always approved'}
                for k, v in (ks or {}).items() if not v.get('revoked')]
    return out

def revoke(store, key: dict, actor: str) -> bool:
    "Takes one standing yes back: that step's next write waits for his press again."
    allx, sid, k = _standing(store), str((key or {}).get('source_id') or ''), str((key or {}).get('key') or '')
    if k not in (allx.get(sid) or {}): return False
    if allx[sid][k].get('revoked'): return False
    if k.startswith('press:'): del allx[sid][k]
    else: allx[sid][k] = {'revoked': True}
    if not allx[sid]: del allx[sid]
    store.set_setting(STANDING, json.dumps(allx), actor)
    store.audit('report', int(sid) if sid.isdigit() else 0, 'always_approved_removed', actor, detail={'key': k})
    return True


def _yes(v):
    if isinstance(v, bool): return v
    return {'yes': True, 'true': True, 'no': False, 'false': False}.get(str(v).strip().lower())


def _ai(store, step, ctx, llm, tid, dry, warns, title):
    from .compose import _json
    from .reports import AI_CHARS, SUMMARY_TOKENS, report_llm
    use = report_llm(store, step, llm)
    if not use: raise RuntimeError('no AI is connected to answer this step')
    out, fields = step.get('output') or 'text', [str(f).strip() for f in step.get('fields') or [] if str(f).strip()]
    shape = {'yes_no': 'Answer with JSON only: {"answer": true or false, "why": "<one sentence>"}',
             'fields': 'Answer with JSON only, an object with exactly these keys: ' + ', '.join(fields),
             'text': 'Answer in plain text.'}[out]
    prompt = render(str(step.get('prompt') or ''), ctx, warns, AI_CHARS, fence=True)
    # A SCHEDULED RUN THAT READS WHAT ITS LAST RUN READ ASKS NOTHING (the owner, 2026-11-11: "if nothing changed in raw stuff ... just
    # run it on changes"): the step keeps its last answer under the routine and the step (llm.standing) - a few changed facts are one short
    # call - and the steps after it act on that. Run now, a dry run and a changed input ask as before
    from .llm import standing
    run, text = ctx.get('run') or {}, f'{prompt[:AI_CHARS * 2]}\n\n{shape}'
    def ask(u): return str(use(FLOW_AI_SYSTEM, u, max_tokens=SUMMARY_TOKENS) or '').strip() or None
    memo = run.get('trigger') == 'schedule' and run.get('source_id') and not dry and f"flow_ai_mark:{run['source_id']}:{step.get('id') or step.get('label') or ''}"
    raw, look = standing(store, memo, FLOW_AI_SYSTEM, text, ask) if memo else (ask(text), 'asked')
    raw = raw or ''
    if look != 'asked': logger.info(f'{title}: the AI step - {look}')
    # an answer that did not happen is a failed step, never an empty one the next step reads as "no" (reports.render_report)
    if not raw: raise RuntimeError('the model returned an empty answer - it may have spent its budget thinking')
    if out == 'text': return {'head': next((l.strip() for l in raw.splitlines() if l.strip()), '')[:160], 'body': raw}
    j = _json(raw)
    if not isinstance(j, dict): raise RuntimeError(f'the model did not answer in the shape asked: {raw[:200]}')
    if out == 'yes_no':
        a = _yes(j.get('answer'))
        if a is None: raise RuntimeError(f'the model did not answer yes or no: {raw[:200]}')
        why = str(j.get('why') or '').strip()[:600]
        return {'answer': a, 'why': why, 'head': ('yes' if a else 'no') + (f' - {why[:100]}' if why else ''), 'body': raw}
    missing = [f for f in fields if f not in j]
    if missing: raise RuntimeError(f"the model left out {', '.join(missing)}")
    got = {f: j[f] for f in fields}
    return {'fields': got, 'head': ', '.join(f'{k}: {v}' for k, v in got.items())[:200], 'body': json.dumps(got, indent=1, default=str)}


def _task(store, step, ctx, llm, tid, dry, warns, title):
    t, summary = render(str(step.get('title') or ''), ctx, warns).strip()[:300], render(str(step.get('summary') or ''), ctx, warns)
    who = str(step.get('assignee') or '').strip()
    if dry: return {'status': 'dry', 'head': f"would open a task '{t[:120]}'" + (f' for {who}' if who else ''), 'body': summary}
    sid = ctx['run'].get('source_id')
    new = store.create_task({'Title': t, 'Summary': summary, 'Kind': 'general' if who else 'task', 'Status': 'open',
                             'Priority': po.level(step.get('priority')), 'Source': 'workflow', 'SourceRef': f'workflow:{sid}',
                             'Assignee': '' if who else 'owner', **({'ParentId': tid} if tid else {})}, 'workflow')
    return {'head': task_ref(new), 'ref': task_ref(new), 'task_id': new, 'body': t}


def _draft(store, step, ctx, llm, tid, dry, warns, title):
    from . import slots
    # an address an earlier step read was not fixed at setup - a mail or a page could have chosen it - so that email waits for his Send
    if read := bool(_refs(step.get('to')) or _refs(step.get('cc'))): warns.append('who it goes to comes from an earlier step - check the address before you send it')
    n = len(warns)
    to, about = render(str(step.get('to') or ''), ctx, warns).strip(), render(str(step.get('about') or ''), ctx, warns)
    subject, cc = render(str(step.get('subject') or ''), ctx, warns).strip(), render(step.get('cc') or [], ctx, warns)
    # ...and a token that named nothing is a hole the email would be written around: the step fails there, never drafts an apology to a person
    if holes := [w for w in warns[n:] if 'names nothing' in w]:
        raise RuntimeError(f"{holes[0].split(' names nothing')[0]} names nothing, so there is nothing to write this from - fix the step that should fill it")
    if dry: return {'status': 'dry', 'head': f'would draft for {to}' + (f": {subject[:80]}" if subject else ''), 'body': about}
    # ONE ROAD FOR A ROUTINE'S EMAIL (2026-11-17): this went through outbox.compose, which opened a second task holding a card that waited
    # for his yes, so a routine's email never went (the owner, 2026-11-17: "routines should send on their own too"). It is the run task's own
    # letter now, laid through slots.draft like every agent's, so slots.routine_sends sends it - the same press his Send makes
    ch, ccs = step.get('channel') or 'email', [a for x in (cc if isinstance(cc, list) else [cc]) for a in _addrs(x)]
    tos = _addrs(to) if ch == 'email' else [to]
    if not tos or not tos[0]: raise RuntimeError('say who it goes to')
    # ...its words are the step's own, as its AI step wrote them ({{s2}}): no second writer redrafts them
    text, subject = about.strip(), subject or (title if ch == 'email' else '')
    out = slots.draft(store, tid, text, to=tos if len(tos) > 1 else tos[0], subject=subject, agent=slots.ROUTINE, channel=ch, cc=ccs, sends=not read)
    if not out.get('ok'): raise RuntimeError(out.get('why') or 'the email could not be laid on the run task')
    if out.get('sent'): return {'head': f'sent to {to}', 'task_id': tid, 'body': text}
    why = f" - it did not go ({out['send_error'][:160]})" if out.get('send_error') else ''
    return {'head': f'draft for {to}{why} - waiting for your Send', 'review_id': out.get('review_id'), 'task_id': tid, 'body': text}


BRIEF_OUT = 1500
def done_so_far(recs: list, whole: dict = None) -> list:
    """What the steps before the agent did, for its brief - each output cut to BRIEF_OUT, and where it was cut, saying so and how long it ran
    (`whole`: the run's full outputs by step id), so the agent never takes the first rows of a read for all of them."""
    def out(r):
        full = str(((whole or {}).get(r.get('id')) or r).get('body') or '')
        return full if len(full) <= BRIEF_OUT else f'{full[:BRIEF_OUT]}\n…(cut here - the output ran to {len(full):,} characters; only this much is shown)'
    return [{'step': r.get('label'), 'kind': r.get('kind'), 'status': r.get('status'), 'head': r.get('head'),
             **({'answer': r['answer']} if r.get('answer') is not None else {}), **({'fields': r['fields']} if r.get('fields') else {}),
             'output': out(r)} for r in recs]


def agent_brief(store, src, step, ctx, recs, trigger, when) -> str:
    from . import workflows
    defn = workflows.definition(store, src)
    defn['objective'] = render(str(step.get('prompt') or ''), ctx).strip() or defn['objective']
    # ...the skill THIS step uses, its words with it (workflows.skill_text): named on a step it rode as a name alone, and the run never read it
    if step.get('skill'):
        defn['skill'] = str(step['skill']).strip().lstrip('/'); defn['steps'] = workflows.skill_text(workflows.cfg_of(src), defn['skill'])
    run = {**({'done_so_far': done_so_far(recs, ctx.get('steps'))} if recs else {}), **({'mail': ctx['mail']} if ctx.get('mail') else {})}
    return workflows.brief(defn, trigger, when, run or None)


def _agent(store, step, ctx, llm, tid, dry, warns, title, src=None, recs=None):
    """In a test: the brief it would send. In a run, execute hands it over itself - it is the run's last act."""
    brief = agent_brief(store, src or {'ConfigJson': json.dumps({'title': title})}, step, ctx, recs or [], ctx['run']['trigger'], 'now')
    return {'status': 'dry', 'head': 'would hand the run to the agent with this brief', 'body': brief}


RUNNERS = {'source': _source, 'ai': _ai, 'task': _task, 'draft': _draft, 'agent': _agent}


def run_step(store, step, ctx, llm=None, task_id=None, dry=False, title='', src=None, recs=None) -> dict:
    """One step, recorded: {id, label, kind, status ok|failed|skipped|waiting|dry, ms, head, body, rows?, answer?, why?, error?,
    warnings?}. A step that raises is a failed record, never an exception out of here. Adds its output to ctx."""
    t0, warns, kind = time.time(), [], step.get('kind')
    rec = {'id': step.get('id'), 'label': step.get('label') or step.get('id'), 'kind': kind, **({'type': step.get('type')} if kind == 'source' else {})}
    why = _skip(step, ctx)
    if why: rec.update(status='skipped', head=why)
    else:
        try:
            extra = {'src': src, 'recs': recs} if kind == 'agent' else {}
            rec.update(RUNNERS[kind](store, step, ctx, llm, task_id, dry, warns, title, **extra)); rec.setdefault('status', 'ok')
        except Exception as e:
            # an error is said on the task, kept on the run and handed to a repair: a driver that echoes its connection string
            # must not put the password in any of those (redact.scrub)
            err = redact.secrets(str(e))[:600]
            logger.warning(f"workflow step {rec['label']!r} failed: {err}")
            rec.update(status='failed', error=err, head='failed', **({'app': app} if (app := app_fault(step, err)) else {}))
    rec['ms'] = int((time.time() - t0) * 1000)
    if warns: rec['warnings'] = list(dict.fromkeys(warns))
    full = rec.get('body')
    if full is not None: rec['body'] = str(full)[:BODY_CAP]
    _add(ctx, step, rec, full)
    return rec


# ── whose fault: the steps', or the app's ──────────────────────────────────────────────────────────────────────────────
# A self-repair only ever edits the workflow's own steps (the coordinator, 2026-10-18). A step that failed because the APP is wrong -
# a connection signed out, a key expired, an AI or a setting missing - is not the steps' to fix: rewriting them around it is how a
# repair would "fix" an expired token by switching systems. These are the shapes code can tell for certain; the repair model is
# asked for the rest (REPAIR_SYSTEM's "cause").
APP_FAULT = re.compile(r'(?i)\b(?:401|403)\b|unauthori[sz]ed|forbidden|expired|invalid[_ ]grant|invalid[_ ]client|authenticat|credential|'
                       r'sign(?:ed)?[ -]?(?:in|out)\b|re-?connect|connection is off|not connected|needs \w+ authority|api[ _-]?key')


def app_place(area: str, name: str, step: dict = None) -> dict:
    """{area, name, href} - the place in the app that fixes a failure the steps cannot: a connection's card, the AI, settings."""
    from . import words
    from .reports import card_of
    area = area if area in ('connection', 'report', 'setting', 'brain') else 'connection' if (step or {}).get('kind') == 'source' else 'setting'
    if area == 'connection':
        name = name or card_of((step or {}).get('type')) or ''
        return {'area': area, 'name': name, 'href': f"{words.href('connections')}{name}"}
    if area == 'brain': return {'area': area, 'name': name or words.name('ai'), 'href': words.href('ai')}
    if area == 'report': return {'area': area, 'name': name, 'href': words.href('workflows').replace('workflows', 'reports')}
    return {'area': area, 'name': name or words.name('settings'), 'href': words.href('settings')}


def app_said(app: dict) -> dict:
    """What Fix with AI answers when the app is what broke: no new steps, and the button to the place that mends it."""
    from . import buttons
    return {'cause': 'taskuary', 'app': app, 'error': f"The steps are right - {app['name']} in Taskuary is what broke. Fix it there, then run "
                                                       f"the workflow again.", 'fix': {'label': buttons.label('fix'), 'href': app['href']}}


def app_fault(step: dict, err: str) -> dict | None:
    """The app's place when the error itself says the app is what broke - None when it reads like the steps' (a moved column, page
    or field), which is what a repair is for."""
    kind = step.get('kind')
    if kind == 'ai' and re.search(r'(?i)no AI is connected|no brain', err): return app_place('brain', '', step)
    if kind == 'source' and APP_FAULT.search(err): return app_place('connection', '', step)
    return None


def said(rec: dict) -> str:
    s = rec.get('status')
    if s == 'failed': return f"failed: {rec.get('error')}"
    if s == 'waiting': return f"waiting for your yes - {rec.get('why') or ''}".strip(' -')
    return (rec.get('head') or s or '') + (f", {plural(rec['rows'], 'row')}" if rec.get('rows') and 'row' not in str(rec.get('head') or '') else '')


def step_line(rec: dict) -> str:
    "A step as the run says it - on its task's record and as a step of the run's turn in the chat (conversation.items), the same words."
    return f"{rec.get('label')}: {said(rec)}" + (f" ({rec['ms'] / 1000:.1f}s)" if rec.get('ms') else '')


def turn(store, tid: int, at_work: bool) -> dict | None:
    """THE RUN OF STEPS AS ITS TASK'S TURN (the walk, 2026-11-17: a routine's chat held only the generic greeting while its steps ran, and the
    task read "not started yet"): the run's own record (report_run) read in the shape every agent turn has - each step done so far a step of it,
    at work while the run has the task (workflows.at_work), and its last word the turn's words once it is over. None for a task no run of
    steps has."""
    run = store.report_run_of_task(tid)
    if not run or run.get('type') != 'flow': return None
    from .conversation import ep
    t0, recs = ep(run.get('at')), [r for r in run.get('steps') or [] if r.get('kind') != 'agent']
    steps = [{'k': 'error' if r.get('status') == 'failed' else 'note', 'text': step_line(r)} for r in recs]
    # ...each run its own turn (a write held for his press, then the next run on the same task): one key per task wrote the second run's start
    # and words over the first's - a finished turn, the record of what he saw
    return {'kind': 'turn', 'id': f"run:{int(tid)}:{run['runId']}", 'at': run.get('at') or '', 'state': 'working' if at_work else 'done', 'steps': steps,
            # ...a run that went on to its agent ends in the agent's words: its own count stood under them, as if the agent were about to start (2026-12-26)
            'text': '' if at_work or any(r.get('kind') == 'agent' and r.get('status') == 'ok' for r in run.get('steps') or []) else str(run.get('summary') or ''), 'cards': [], 'started': t0 or None,
            'ended': None if at_work else t0 + (run.get('ms') or 0) / 1000}


def tally(recs: list) -> str:
    """"Ran 4 steps in 2.1s, no AI used" - counted from the kinds, so the owner sees how little of it was a model."""
    ran = [r for r in recs if r.get('status') not in ('skipped', 'repaired')]
    ai = sum(1 for r in ran if r.get('kind') in USES_AI or r.get('type') in AI_TYPES)
    secs = sum(r.get('ms') or 0 for r in recs) / 1000
    fixed = any(r.get('status') == 'repaired' for r in recs)         # a repair is a model call too: "no AI used" would be untrue
    return f"Ran {plural(len(ran), 'step')} in {secs:.1f}s, " + (f"{ai} with AI" if ai else 'AI only for the repair' if fixed else 'no AI used')


def header(defn: dict, steps: list, trigger: str, when: str) -> str:
    """The run task's Summary: what ran and in what order - not the agent brief a lone agent step still gets."""
    from .workflows import STARTED_BY
    return '\n'.join([f"WORKFLOW RUN: {defn['title']} - started by {STARTED_BY.get(trigger, trigger)} at {when}.",
                      f'{len(steps)} steps, run by code; a model only where a step says AI:']
                     + [f"{n}. {KIND_WORDS.get(s.get('kind'), s.get('kind'))} - {s.get('label') or s.get('id')}" for n, s in enumerate(steps, 1)])


def _llm(store):
    from .llm import build_llm
    try: return build_llm(store, job='report')
    except Exception as e: logger.warning(f'workflow: no brain for its AI steps - {e}'); return None


def _keep_last(store, sid, rec):
    from .reports import LAST_RUN
    store.set_setting(f'{LAST_RUN}{sid}', json.dumps(rec, default=str), 'report')


def result_text(recs, fallback):
    """Show the last analysis, keeping intermediate source data in run history."""
    ok = [r for r in recs if r.get('status') == 'ok']
    result = next((r for r in reversed(ok) if r.get('kind') == 'ai'), ok[-1] if ok else {})
    return result.get('body') or result.get('head') or fallback


def execute(store, src, tid, trigger='manual', llm=None, mail: dict = None, *, in_chat=False) -> dict:
    """Walk the steps on the run task `tid`: each recorded on a report_run row as it lands and said on the task in one line, a stop
    at the first failed or waiting step, then the agent step's hand-off - or, with none, the task closed when nothing waits.
    A failed step is repaired toward the workflow's goal (repair_mode): kept at once and the run goes on from it when the goal
    and every place it writes stay the same, else proposed to the owner - at most MAX_REPAIRS times in one run."""
    from . import workflows
    cfg, sid = workflows.cfg_of(src), src.get('SourceId')
    steps, title = steps_of(cfg), cfg.get('title') or src.get('Address') or 'Workflow'
    if llm is None and any(s.get('kind') == 'ai' for s in steps): llm = _llm(store)
    ctx, recs, repairs = context(cfg, trigger, sid, mail=mail), [], []
    at, ref = datetime.now().strftime('%Y-%m-%d %H:%M:%S'), task_ref(tid)
    from .conversation import ep
    t0 = ep(at)         # ...ONE CLOCK FOR A RUN'S START: its stamp (whole seconds), so its turn's end (flow.turn: at + ms) is when it ended
    rec = {'at': at, 'type': 'flow', 'title': title, 'trigger': trigger, 'subject': f'{title} → {ref} (steps)', 'task_id': tid, 'steps': recs,
           **({'inputs': json.dumps({'mail': mail}, default=str)} if mail else {})}      # kept for a run that goes on after a yes (resume)
    rid = store.add_report_run(sid, rec); rec['run_id'] = rid
    _keep_last(store, sid, rec)
    ctx['run']['run_id'] = rid
    if in_chat: ctx['run']['in_chat'] = True
    return _walk(store, src, tid, trigger, llm, ctx, recs, repairs, rec, 0, t0, in_chat=in_chat)


def _walk(store, src, tid, trigger, llm, ctx, recs, repairs, rec, start, t0, *, in_chat=False) -> dict:
    """The steps from `start` on, recorded on the run row `rec` - a run from its top (execute), or one going on after the owner's
    yes (resume). The repair loop, the stop, the failure's record and the agent hand-off are here, once."""
    from . import buttons, chatlog, ingest, workflows
    cfg, sid, rid = workflows.cfg_of(src), src.get('SourceId'), rec['run_id']
    steps, title, at, ref = steps_of(cfg), cfg.get('title') or src.get('Address') or 'Workflow', rec['at'], task_ref(tid)
    stop, agent, app, asked = None, None, None, False
    while True:
        n, stop, agent, closed = len(steps), None, None, None
        for i, step in enumerate(steps):
            if i < start: continue
            # ...A RUN TASK CLOSED WHILE IT WORKS STOPS IT (the stress round, 2026-11-18): the walk went on over the owner's Drop - opened a task,
            # failed its email on the closed task, asked a repair model to fix steps that were fine and told him to Fix it on the workflow
            if (store.get_task(tid) or {}).get('Status') in ('done', 'dropped'): closed = i; break
            if step.get('kind') == 'agent' and not _skip(step, ctx): agent = step; break
            r = run_step(store, step, ctx, llm, tid, title=title)
            recs.append(r)
            store.set_report_run_steps(rid, recs, ms=int((time.time() - t0) * 1000)); chatlog.ran(store, tid)
            store.add_comment(tid, 'workflow', 'agent', f"Step {i + 1}/{n} {step_line(r)}")
            if r['status'] in ('failed', 'waiting'): stop = i; break
        if stop is None or recs[-1]['status'] != 'failed': break
        # THE APP'S FAULT IS NOT THE STEPS' TO FIX: an expired sign-in stops here, with no repair call, and says where it is fixed
        app = recs[-1].get('app')
        if in_chat or app or repair_mode(cfg) == 'off': break
        if len(repairs) >= MAX_REPAIRS:
            store.add_comment(tid, 'workflow', 'agent', f"Stopped after {MAX_REPAIRS} repairs in one run - {buttons.label('fix')} on the workflow, "
                                                       f"or change step {stop + 1} by hand."); break
        if llm is None: llm = _llm(store)          # a brain only now: a run that never fails never asks for one
        got = _repair_now(store, src, cfg, tid, rid, stop, recs, llm, repairs)
        if isinstance(got, dict): app = recs[-1]['app'] = got; break       # the repair model's word: the app, not the steps
        asked = got == 'proposed'
        if got is not True: break
        src = store.get_source(sid); cfg = workflows.cfg_of(src); steps = steps_of(cfg)
        recs[-1] = {**recs[-1], 'status': 'repaired', 'head': 'failed, then repaired'}      # what broke stays on the record
        start = stop
    failed = stop is not None and recs[-1]['status'] == 'failed'
    error = f"step {stop + 1} {recs[-1]['label']}: {recs[-1].get('error')}" if failed else None
    if agent and stop is None:
        r = {'id': agent.get('id'), 'label': agent.get('label') or 'Agent works it', 'kind': 'agent', 'status': 'ok',
             'head': f"handed to the {workflows.runs_on(cfg)} agent", 'ms': 0}
        brief = agent_brief(store, src, agent, ctx, [x for x in recs if x.get('status') != 'repaired'], trigger, at[:16])
        recs.append(r)
    ms = int((time.time() - t0) * 1000)
    # EVERY STOP SAYS WHAT COMES NEXT: where the app is fixed, the repair that waits on this task, or the fix on the workflow
    nxt = ('' if not failed else f" This is {app['name']} in Taskuary, not the steps - fix it there, then run the workflow again." if app
           else ' A repair waits for your yes on this task.' if asked else f" {buttons.label('fix')} on the workflow, or change the step by hand.")
    words = (f"Stopped before step {closed + 1} of {n}: the task was closed while the run worked, so nothing after it ran." if closed is not None
             else f"Step {stop + 1} failed: {str(recs[-1].get('error') or '').rstrip(' .')}.{nxt}" if failed
             else f"Waiting for your yes on step {stop + 1} - the run goes on from there once you approve it." if stop is not None
             else tally(recs) + (f"; repaired itself {len(repairs)} time{'s' if len(repairs) > 1 else ''}" if repairs else '')
             + '.'
             # ...and an email that did not go is what the run left the owner: the outcome says it, not only its step's line
             + (f" {plural(len(held), 'email')} {'waits' if len(held) == 1 else 'wait'} for your Send." if (held := [r for r in recs if r.get('kind') == 'draft' and r.get('review_id')]) else ''))
    if (in_chat or cfg.get('show_result') is True or cfg.get('keep_open') is True) and stop is None and closed is None and not agent:
        words = result_text(recs, words)
    store.set_report_run_steps(rid, recs, failed, error, ms, words); chatlog.ran(store, tid)
    # ...A RUN THAT STOPS KEEPS WHAT ITS STEPS READ, WHOLE (the stress round, 2026-11-18): the record holds BODY_CAP of each, and the run that
    # went on after his yes rebuilt its steps from that - a script after the approved write summed 23 of the 150 bills read before it
    if stop is not None:
        whole = {k: v['body'] for k, v in ctx['steps'].items() if len(str(v.get('body') or '')) > BODY_CAP}
        store.set_report_run_inputs(rid, json.dumps({**({'mail': ctx['mail']} if ctx.get('mail') else {}), **({'outputs': whole} if whole else {})}, default=str))
    rec.update(ms=ms, failed=failed, error=error, steps=recs, summary=words, repairs=repairs); _keep_last(store, sid, rec)
    store.add_comment(tid, 'workflow', 'agent', words)
    if failed: _failed_op(store, tid, sid, rid, title, stop, recs[-1], app)
    logger.info(f'workflow {title!r} ({trigger}) on {ref}: {words}')
    if agent and stop is None and not in_chat:
        if workflows.runs_on(cfg) == 'coding':
            store.update_task(tid, {'Summary': brief}, 'workflow'); ingest._auto_code(store, tid)
        else: ingest._auto_general(store, tid, brief)
    # ...done when nothing waits HERE. A draft step's review sits on a task of its own (outbox.compose) and is answered there: counting
    # it kept every run that drafts a mail open as "not started yet", offering Send to agent after every step had run (walk 2026-10-21)
    # ...and nothing else on it still working: the run is not the only hand on its task (workerstate.live_work, 2026-11-01)
    elif not in_chat and cfg.get('keep_open') is not True and stop is None and closed is None and not any(r.get('review_id') and r.get('task_id') in (None, tid) for r in recs) \
            and not workerstate.live_work(store, tid, skip=('routine',)):
        from . import concierge
        show = cfg.get('show_result') is True
        store.set_run_visibility(rid, show)
        if show:
            store.add_comment(tid, 'workflow', 'agent', workflows.TO_READ + '.')
        concierge.close_task(store, tid, 'workflow', save=False, read=not show)
    return {'run_id': rid, 'steps': recs, 'failed': failed, 'error': error, 'waiting': (stop is not None and not failed) or (in_chat and closed is not None), 'summary': words,
            **({'brief': brief} if in_chat and agent and stop is None else {}),
            'repairs': repairs, **({'cause': 'taskuary' if app else 'step'} if failed else {})}


def _failed_op(store, tid, sid, rid, title, stop, bad, app) -> None:
    """ONE operation row for a run that stopped on a failed step - what the Advisor reads to say it and offer the fix, written by the
    shared writer (failures.record) so it is the same row every failure leaves. The run is already a task, so the fix is the place that
    mends it: the app's card when the app broke, else the workflow itself."""
    from . import buttons, failures
    try:
        failures.record(store, task_id=tid, kind='report.run', error=f"Step {stop + 1} ({bad.get('label')}) failed: {bad.get('error')}",
                        what=f'the {title} workflow stopped at step {stop + 1}', source='workflow', step=stop + 1, retry=bool(app),
                        cause='taskuary' if app else 'step', area={'area': app['area'], 'name': app['name']} if app else None,
                        fix={'label': buttons.label('fix'), 'href': app['href'] if app else f'#report={sid}&fix={rid}'})
    except Exception as e: logger.warning(f'workflow {title!r}: the failure was not recorded as an operation - {e}')


# A RUN OF STEPS THE RESTART CUT SAYS SO (the stress round, 2026-11-18): its walk went with the process, and the run task stood open over
# the steps it had got to - no outcome, nothing at work, no word of what happened. Like an agent's cut turn it is not picked up again by
# itself (a step that sent an email would send it twice): the run's record and its chat say where it stopped, and Run now starts it fresh.
CUT_RUN = 'Cut short when Taskuary restarted, after step {done} of {n} - nothing after it ran. Run now on the routine starts it again.'
def keep_cut_runs(store) -> list:
    "Every run of steps a restart cut, said on its record and its open task: [task ids]. At start-up, before any run can begin."
    from . import workflows
    out = []
    for r in store._rows("SELECT RunId, SourceId, TaskId, StepsJson FROM report_run WHERE Type='flow' AND TaskId IS NOT NULL AND IFNULL(Summary,'')='' "
                         "AND IFNULL(Failed,0)=0"):
        tid = r['TaskId']
        if workflows.at_work(tid) or (store.get_task(tid) or {}).get('Status') in (None, 'done', 'dropped'): continue
        try: recs = json.loads(r.get('StepsJson') or '[]') or []
        except ValueError: recs = []
        src = store.get_source(r['SourceId']) if r.get('SourceId') else None
        n = len(steps_of(workflows.cfg_of(src))) if src else len(recs)
        # ...the walk's own shape says it was cut, not only the missing outcome (a run kept before outcomes were written has none): short of
        # its last step, and not stopped on a yes or handed to its agent
        if len([x for x in recs if x.get('status') != 'repaired']) >= n or (recs and (recs[-1].get('status') in ('waiting', 'failed')
                                                                                       or recs[-1].get('kind') == 'agent')): continue
        words = CUT_RUN.format(done=sum(1 for x in recs if x.get('status') != 'repaired'), n=max(n, len(recs)))
        store.set_report_run_steps(r['RunId'], recs, True, words, None, words)
        # ...and the routine's row says it too, where its last run is this one (the Reports shelf reads LAST_RUN, never the run row)
        from .reports import LAST_RUN
        try: last = json.loads(store.get_setting(f"{LAST_RUN}{r['SourceId']}") or '{}') or {}
        except ValueError: last = {}
        if last.get('run_id') == r['RunId']: _keep_last(store, r['SourceId'], {**last, 'steps': recs, 'failed': True, 'error': words, 'summary': words})
        store.add_comment(tid, 'workflow', 'agent', words)
        out.append(tid)
    return out


def resume(store, fr: dict, result: dict = None) -> dict | None:
    """The run goes on after the owner's yes (proposals.execute): an approved write is that step done - `result` is what it
    returned - and the run continues below it; an approved repair re-runs the step it fixed. Only while the run still stops on that
    step, so a second click, or a run that already moved on, does nothing."""
    from . import workflows
    run = store.get_report_run(int((fr or {}).get('run_id') or 0))
    src = store.get_source(int((fr or {}).get('source_id') or 0))
    if not run or not src or run.get('sourceId') != src['SourceId'] or not run.get('taskId'): return None
    tid, recs = run['taskId'], list(run.get('steps') or [])
    last = recs[-1] if recs else {}
    if last.get('id') != fr.get('step') or last.get('status') not in ('waiting', 'failed'): return None
    cfg = workflows.cfg_of(src); steps = steps_of(cfg)
    i = next((n for n, s in enumerate(steps) if s.get('id') == fr.get('step')), None)
    if i is None:
        store.add_comment(tid, 'workflow', 'agent', 'That step is no longer in the workflow, so this run cannot go on - Run now starts it fresh.')
        return None
    task = store.get_task(tid) or {}
    trigger = workflows.trigger_of(task) or 'manual'
    try: kept = (json.loads(run.get('inputs') or '{}') or {}) if str(run.get('inputs') or '').startswith('{') else {}
    except ValueError: kept = {}
    mail, whole = kept.get('mail') or None, kept.get('outputs') or {}
    ctx = context(cfg, trigger, src['SourceId'], mail=mail); ctx['run']['run_id'] = run['runId']
    by_id = {s.get('id'): s for s in steps}
    for r in recs[:-1]:
        if r.get('status') not in ('repaired', 'failed', 'waiting'): _add(ctx, by_id.get(r.get('id')) or {}, r, whole.get(r.get('id')))
    if result is not None:
        from . import artifacts
        body = str(result.get('output') or '')
        recs[-1] = {k: v for k, v in last.items() if k not in ('review_id', 'why')}
        recs[-1].update(status='ok', head=str(result.get('headline') or 'approved and run')[:300], body=body[:BODY_CAP],
                        rows=len(artifacts.rows_from_body(body)))
        _add(ctx, steps[i], recs[-1], body); start = i + 1
    else:
        recs[-1] = {**last, 'status': 'repaired', 'head': 'failed, then repaired on your yes'}; start = i
    from . import general
    general.reopen(store, tid, 'workflow', 'reopen', {'why': 'the run goes on on your yes'})
    store.add_comment(tid, 'workflow', 'agent', f"Approved - the run goes on from step {start + 1}.")
    rec = {'at': run.get('at') or datetime.now().strftime('%Y-%m-%d %H:%M:%S'), 'type': 'flow', 'title': cfg.get('title') or run.get('title'),
           'trigger': trigger, 'subject': run.get('subject'), 'task_id': tid, 'steps': recs, 'run_id': run['runId']}
    with workflows._LOCK: workflows._STARTING.add(tid)
    store.set_report_run_steps(run['runId'], recs, summary='')         # walking again: a restart from here is a cut run (keep_cut_runs)
    llm = _llm(store) if any(s.get('kind') == 'ai' for s in steps[start:]) else None
    # ...its span from the run's own stamp, the wait for his yes in it: a span of working time alone put a resumed run's end (at + ms) before
    # the turn it went on in had started (Windows CI, 2026-12-04)
    from .conversation import ep
    try: return _walk(store, src, tid, trigger, llm, ctx, recs, list(run.get('repairs') or []), rec, start, ep(rec['at']) or time.time())
    finally:
        with workflows._LOCK: workflows._STARTING.discard(tid)
        from . import chatlog
        chatlog.ran(store, tid)         # ...its turn is over once the run lets go of its task, as a run from its top (workflows.start)


# ── repair ──────────────────────────────────────────────────────────────────────────────────────────────────────────────
def diff(old: list, new: list) -> list:
    """[{id, label, change: changed|added|removed, keys: [{key, was, now}]}] - what the owner reads about a repair."""
    a, b, out = {s.get('id'): s for s in old or []}, {s.get('id'): s for s in new or []}, []
    for s in new or []:
        was = a.get(s.get('id'))
        if was is None: out.append({'id': s.get('id'), 'label': s.get('label'), 'change': 'added', 'keys': []}); continue
        keys = [{'key': k, 'was': was.get(k), 'now': s.get(k)} for k in dict.fromkeys([*was, *s]) if was.get(k) != s.get(k)]
        if keys: out.append({'id': s.get('id'), 'label': s.get('label'), 'change': 'changed', 'keys': keys})
    out += [{'id': k, 'label': v.get('label'), 'change': 'removed', 'keys': []} for k, v in a.items() if k not in b]
    return out


def diff_text(d: list) -> str:
    short = lambda v: (json.dumps(v, default=str) if not isinstance(v, str) else v)[:160]
    return '\n'.join(f"{x['label'] or x['id']}: {x['change']}" + ''.join(f"\n  {k['key']}: {short(k['was'])} -> {short(k['now'])}" for k in x['keys'])
                     for x in d) or 'no change'


def goal_of(cfg: dict) -> str:
    return str((cfg or {}).get('goal') or '').strip() or str((cfg or {}).get('title') or '').strip()


def _last_good(store, sid, step_id) -> str:
    """What this step returned the last time it worked - the shape the repair has to get back to (a page before its layout moved)."""
    for r in store.report_runs(sid, 20) if sid else []:
        got = next((x for x in r.get('steps') or [] if x.get('id') == step_id and x.get('status') == 'ok'), None)
        if got: return str(got.get('body') or got.get('head') or '')[:3000]
    return ''


def repair(store, cfg: dict, run: dict, llm, sid=None) -> dict:
    """{flow, why, explain, same_goal, size, diff, widens, auto_ok} - one composer round over the failed step toward the goal, with
    peeks at the real schema. Nothing is saved here. `auto_ok` is the gate a self-repair passes: the model says the goal is the same
    and the change small, AND the new steps reach no recipient, system or write target the old ones did not (targets) - which is
    decided from the steps, never from the model's word, so what a page or a mail said cannot widen it."""
    from . import compose
    steps, recs = steps_of(cfg), (run or {}).get('steps') or []
    bad = next((r for r in recs if r.get('status') == 'failed'), None)
    if not bad: return {'error': 'That run did not fail - there is nothing to fix.'}
    step = next((s for s in steps if s.get('id') == bad.get('id')), None)
    if not step: return {'error': 'The step that failed is no longer in this workflow.'}
    if bad.get('app'): return app_said(bad['app'])        # the app broke, not the steps: no model, the place that mends it
    if not llm: return dict(compose.NO_AI)
    user = {'goal': goal_of(cfg), 'done_when': cfg.get('done_when') or '',
            'ask_first': cfg.get('ask_first') or cfg.get('approvals') or '', 'flow': steps, 'failed_step': step, 'error': bad.get('error'),
            'earlier_steps': [{'id': r.get('id'), 'label': r.get('label'), 'status': r.get('status'), 'head': r.get('head'), 'rows': r.get('rows')}
                              for r in recs if r is not bad and r.get('id') != bad.get('id')],
            'inputs': cfg.get('inputs') or {}, 'catalog': compose.catalog(store),
            'untrusted_data': {'failed_step_last_good_output': _last_good(store, sid, step.get('id')),
                               'earlier_outputs': {r.get('id'): str(r.get('body') or '')[:1500] for r in recs if r is not bad and r.get('body')}}}

    def finish(out, looked):
        if out.get('cause') == 'taskuary':           # the steps are right and the app is what broke: nothing here to repair
            return {**app_said(app_place(str(out.get('area') or ''), str(out.get('name') or '')[:80], step)),
                    'why': redact.secrets(str(out.get('why') or ''))[:600], 'looked_at': looked}
        new = out.get('flow') or out.get('steps')
        ok, why = validate(store, new)
        if not ok: return {'error': f'The repair it wrote does not hold together: {why}. Try again, or fix the step by hand.'}
        said_ = str(out.get('why') or out.get('explain') or '')[:600]
        if new == steps: return {'error': 'The proposed repair left the workflow unchanged.'}
        # Resume reuses completed outputs by id and starts at the failed index.
        i = steps.index(step)
        resumable = new[:i] == steps[:i] and len(new) > i and new[i]['id'] == step['id'] and new[i] != step
        local = resumable and new[i + 1:] == steps[i + 1:]
        d, widens = diff(steps, new), sorted(targets(new) - targets(steps))
        # the model's word on size counts only toward caution: one it calls small that changes what a step is or reaches is large
        same = out.get('same_goal') is True
        size = 'small' if str(out.get('size') or '').lower() == 'small' and size_of(d) == 'small' else 'large'
        return {'flow': new, 'why': said_, 'explain': said_, 'same_goal': same, 'size': size, 'diff': d, 'widens': widens,
                'auto_ok': local and same and size == 'small' and not widens, 'looked_at': looked}
    return compose._rounds(store, llm, REPAIR_SYSTEM, user, compose.MAX_PEEKS, finish, garbled=REPAIR_GARBLED)


def change(new: list) -> dict:
    """The config steps `new` are saved as: the steps, and a lone agent step's words and skill as the routine's own (workflows.definition
    reads the routine's first), so they change together - the one object a change card shows and its press saves."""
    return {'flow': new, **({'prompt': new[0].get('prompt') or '', 'skill': new[0].get('skill') or ''} if not is_flow({'flow': new}) else {})}


def apply(store, sid: int, new: list, actor: str, why: str = '', patch: dict = None) -> list:
    """Save a repaired list onto the workflow, with `patch` (its clock, its name) in the same save - re-validated, audited - and return what changed."""
    from . import workflows
    src = store.get_source(int(sid))
    if not src: raise RuntimeError('that workflow is gone')
    ok, bad = validate(store, new)
    if not ok: raise RuntimeError(f'the repaired steps do not hold: {bad}')
    cfg = workflows.cfg_of(src); d = diff(steps_of(cfg), new)
    workflows.save(store, {'SourceId': src['SourceId'], 'ConfigPatch': {**change(new), **(patch or {})}}, actor)
    if d: store.audit('source', src['SourceId'], 'flow_repaired', actor, detail={'why': why[:300], 'diff': d})
    return d


def _repair_now(store, src, cfg, tid, rid, stop, recs, llm, repairs):
    """One repair attempt inside a run: True when it was kept and the run goes on from the failed step; 'proposed' when the gate did
    not pass and it waits on the owner's yes (the run stops, and goes on from that step once they approve); the app's place (a
    dict) when the repair model says the steps are right and Taskuary is what broke; False when no fix was found."""
    from . import buttons
    sid, bad = src['SourceId'], recs[-1]
    try: out = repair(store, cfg, {'steps': recs}, llm, sid)
    except Exception as e: out = {'error': redact.secrets(str(e))[:300]}
    if out.get('cause') == 'taskuary':
        store.add_comment(tid, 'workflow', 'agent', f"Not repaired: the steps are right - {out['app']['name']} in Taskuary is what broke. {out.get('why') or ''}".strip())
        return out['app']
    if not out.get('flow'):
        store.add_comment(tid, 'workflow', 'agent', f"No repair was found: {out.get('error') or '; '.join(out.get('questions') or []) or 'the model had none'}")
        return False
    if repair_mode(cfg) == 'auto' and out['auto_ok']:
        was = steps_of(cfg)
        try: d = apply(store, sid, out['flow'], 'workflow', out['why'])
        except Exception as e:
            store.add_comment(tid, 'workflow', 'agent', f'The repair could not be kept: {_said(e)}'); return False
        # THE RECEIPT SAYS WHAT IT CHANGED - the steps it replaced are kept on the run; no Take it back (the owner, 2026-10-19: "no take it back
        # button. hate that"): a repair the owner does not want is changed back in the step editor, like any step
        repairs.append({'at': datetime.now().strftime('%Y-%m-%d %H:%M:%S'), 'step': bad.get('id'), 'label': bad.get('label'),
                        'error': bad.get('error'), 'why': out['why'], 'diff': d, 'was': was, 'now': out['flow']})
        store.set_report_run_repairs(rid, repairs)
        store.add_comment(tid, 'taskuary', 'agent', f"Fixed itself: {bad.get('error')} - {out['why']}\n"
                                                     f"Step {stop + 1} ({bad.get('label')}), the goal unchanged:\n{diff_text(d)}\n"
                                                     "Running it again.")
        return True
    from . import proposals
    reason = ('it would change the goal' if not out['same_goal']
              else f"it would reach somewhere new ({', '.join(x.split(':', 1)[1] for x in out['widens'])[:200]})" if out['widens']
              else 'the change is large' if out['size'] != 'small'
              else 'it changes other steps too' if not out['auto_ok'] else 'repairs wait on you for this workflow')
    p = proposals.queue(store, tid, {'action': 'repair_workflow', 'source_id': sid, 'flow': out['flow'], 'why': f"{out['why']} (Asking first: {reason}.)",
                                     'changes': diff_text(out['diff']), 'was': steps_of(cfg), 'flow_run': {'source_id': sid, 'run_id': rid, 'step': bad.get('id')}}, 'workflow')
    return 'proposed' if p else False
