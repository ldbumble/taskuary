"""What each AI call used: the model that answered, its tokens and its time, on that call's brainroute row (the owner, 2026-11-06:
"count of tokens per agent ... time it took ... which model it used so we can build dashboard ... the token usage and per model").

The route row is written before the call (brainroute.log); what the call USED is only known after it. `Metered` wraps the brain
build_llm hands out, and every call it makes runs inside a meter (a context variable, like llm.watching): the provider's own count
is noted into it wherever an answer comes back - Anthropic's `usage`, the OpenAI-style `usage` of chat completions and the Responses
API (OpenAI, Azure, OpenRouter, the OpenAI-compatible cards, the ChatGPT plan), a Claude CLI's `result` event and a Codex CLI's
`turn.completed`, an ACP turn's PromptResponse (else its CLI's own log - acp_turn). A brain whose answer carries no count (Gemini's
and the other CLIs' one-shots) leaves the tokens blank - never a guess. An agent session in a pane is counted from its CLI's own log when it is saved (sessionrecord.save -> session).

Tokens follow sessionrecord's convention: `in` is every input token, cached ones included; `cached` is how many of them were.
"""
import contextvars, functools, os, time, weakref
from contextlib import contextmanager
from datetime import datetime, timedelta
from loguru import logger

_METER = contextvars.ContextVar('tq_ai_meter', default=None)
# WHO ASKED, AND ABOUT WHICH MESSAGE (2026-11-11). A row said what its brain was BUILT for (Job), and one brain serves many askers: the
# poll's triage brain judges every mail of the poll and titles a hand-made task, a report's brain triages its own run - so "triage"
# on the usage page was neither all of triage nor only triage, and no triage row could be matched to its mail. The asker pins a note
# to its own piece of work (a context variable, like the meter); the one road that writes a route row reads it (brainroute.log), and
# a brain asked under a different note writes a row of its own (brainroute.Lazy). A call nobody named is recorded blank, never guessed.
_ASKED = contextvars.ContextVar('tq_ai_asked', default=None)
# the fixed names, one per asker - a new one is added here, so the breakdown's lines are a closed list
CALLERS = ('setup.probe', 'triage.classify', 'triage.same', 'triage.report', 'triage.idea', 'triage.proof', 'triage.eval', 'triage.repomap',
           'advisor.idea', 'advisor.think', 'advisor.run', 'advisor.lookout',
           'reports.judge', 'reports.summary', 'reports.agent', 'sent.judge', 'memory.learn', 'memory.reflect', 'skills.learn', 'rank.rerank')


class Asked:
    "One asker's note: its fixed name, the message it asks about (None until one is saved), and the route rows written under it."
    def __init__(self, caller: str, message_id=None): self.caller, self.message_id, self.rids = caller, message_id, []


@contextmanager
def asking(caller: str, message_id=None):
    "Every AI call made inside this, on this thread of work, is `caller`'s - and about `message_id` when it has one. The inner one wins."
    a = Asked(caller, int(message_id) if str(message_id or '').isdigit() else None)
    tok = _ASKED.set(a)
    try: yield a
    finally: _ASKED.reset(tok)


def named(caller: str):
    "A function whose AI calls are `caller`'s (asking, as a decorator)."
    def deco(f):
        @functools.wraps(f)
        def g(*a, **kw):
            with asking(caller): return f(*a, **kw)
        return g
    return deco


def asked(): return _ASKED.get()


def gateway_feature():
    """The fixed caller or routing job, without test prefixes or user data."""
    caller = asked()
    if caller and caller.caller in CALLERS: return caller.caller
    job = (_METER.get() or {}).get('job')
    return job if job in _WHO_JOB or job in ('memory', 'report') else 'other'


def gateway_headers(headers, feature=None, *, adapted=False, version=False):
    """LiteLLM already records the user agent beside spend. Use fixed labels only.
    One counter per logical operation, shared by transport and response-shape retries.
    The prefix separates automated testing from normal usage even on a shared key.
    `version`: which Taskuary asked, on a job no task's diagnostics ride on - sorted mail cost what an old build costs, and nothing said which (2026-12-30).
    """
    from itertools import count
    from uuid import uuid4
    if feature not in ('agent', 'voice', 'search', 'image'):
        feature = gateway_feature()
    if os.getenv('TASKUARY_FIXTURE_EVALS') == '1': feature = 'eval.' + feature
    elif os.getenv('TASKUARY_CAPTURE') == '1': feature = 'replay.' + feature
    base = {k: v for k, v in headers.items() if k.lower() not in ('user-agent', 'x-litellm-tags', 'x-litellm-trace-id', 'x-litellm-session-id')}
    # A trace is random per client operation. Keep it out of aggregate tags and never derive it from customer data.
    trace, sequence = 'tq-' + uuid4().hex, count(1)
    from . import __version__

    def send(reason='compatibility'):
        attempt = next(sequence)
        mode = 'retry' if attempt > 1 else 'primary'
        if reason not in ('connect', 'transient', 'empty', 'length', 'compatibility'): reason = 'other'
        why = reason if attempt > 1 else 'initial'
        return {**base, 'User-Agent': f'Taskuary/1 ({feature}; {mode})', 'x-litellm-trace-id': trace,
                'x-litellm-tags': f'tq.feature.{feature},tq.attempt.{attempt},tq.reason.{why}' + (',tq.room.adapted' if adapted else '') + (f',tq.version.{__version__}' if version else '')}
    return send


def for_message(store, rids, mid) -> None:
    "The message a judged mail was SAVED as, onto the rows (an Asked's `rids`) of the calls that judged it: a new mail has no row until its verdict is in."
    for rid in (rids or ()) if mid else ():
        try: store.set_brain_route(rid, MessageId=int(mid))
        except Exception as e: logger.debug(f'aiusage: route {rid} not given its message - {e}')
# WHO THE AI WORKED FOR (the owner, 2026-11-24: "spend per day ... per triage/advisor/tasks/assistant"): every row lands on one of these,
# by its asker when it named one (CALLERS) and else by the job its brain was built for - stored facts, the same answer every run
WHO = ('Triage', 'Advisor', 'Tasks', 'Assistant', 'Other')
_WHO_ASKER = {'triage': 'Triage', 'rank': 'Triage', 'sent': 'Triage', 'advisor': 'Advisor', 'reports': 'Other', 'memory': 'Other', 'skills': 'Tasks'}
_WHO_JOB = {'triage': 'Triage', 'rank': 'Triage', 'judge': 'Triage', 'advisor': 'Advisor', 'assistant': 'Assistant',
            'general': 'Tasks', 'coding': 'Tasks', 'quick_work': 'Tasks', 'draft': 'Tasks', 'summary': 'Tasks'}


def who(job, caller='') -> str:
    "Which of WHO a call was for: the asker's word first (a report triaging its own run is the report's), else its job's."
    return _WHO_ASKER.get(str(caller or '').split('.')[0]) or _WHO_JOB.get(job or 'triage', 'Other')


TIER_WORDS = {'light': 'quick', 'standard': 'normal', 'strong': 'hard', 'fixed': 'as set', 'held': 'held'}
RUN_JOBS = ('general', 'coding', 'quick_work')       # an agent's work: one row is a run, not one message's answer
def is_run(r: dict) -> bool: return bool(r.get('Sid')) or (r.get('Job') in RUN_JOBS and r.get('Rule') not in ('agent asked', 'independent review'))


def ran_model(store, tid, picks=()) -> str:
    """THE MODEL THAT RAN this task's agent: its newest run's own record (Ran, the model that answered; else the one its route named) - what
    every surface names it by, never the card's configured model the router stepped past (walk 38: the head read "HIPAA AI · claude-sonnet-5-5"
    over a run whose every call went to the card's model). Only a run on one of `picks` where they are given (the AI it is on now); ''
    before any run."""
    try: rs = store.brain_routes(int(tid), limit=20) if str(tid or '').isdigit() else []
    except Exception: return ''
    return next((str(r.get('Ran') or r.get('Model')) for r in rs
                 if is_run(r) and (r.get('Ran') or r.get('Model')) and (not picks or r.get('Pick') in picks)), '')



# ── A MODEL ANSWERING SLOWER THAN ITS USUAL (the owner, 2026-12-04: a card's hard model took 45-60 s a call for a day of demand at its provider,
# where it answers in a few; "leave it but notify users") ─────────────────────────────────────────────────────────────────────────────
# ANOTHER MODEL TOOK THE STEP is a fact of the route rows (fell_from), said while the task works; HOW FAST a model answers is never said: a
# CLI or agent road's "call" is a whole step of its work, 3 s or 3 min by what the step does, so set against its "usual" it read "answering
# slowly" on a normal turn (the owner, 2026-12-10: "it always says answering slowly. It's just false. It's normal"). Read once a PACE_EVERY.
PACE_SINCE, PACE_EVERY = timedelta(days=7), 20     # ...the week fell_from reads a model's usual answerer in
_PACES = weakref.WeakKeyDictionary()


def _paces(store) -> dict:
    "{task: its newest run row that another model answered} - read once a PACE_EVERY."
    got = _PACES.get(store)
    if got and time.time() - got[0] < PACE_EVERY: return got[1]
    since = (datetime.now() - PACE_SINCE).strftime('%Y-%m-%d %H:%M:%S')
    rows = {r['TaskId']: {**r, 'since': since} for r in store.brain_fell(since, RUN_JOBS)}
    _PACES[store] = (time.time(), rows)
    return rows


def pace(store, tid) -> str:
    "'' or the line saying another model took the newest step of task `tid`'s agent - from its route rows alone."
    try: mine = _paces(store).get(int(tid))
    except Exception as e:
        logger.debug(f'aiusage: the route rows were not read - {e}'); return ''
    return fell_from(store, mine) if mine else ''


def fell_from(store, mine: dict) -> str:
    """'' or the line saying another model answered route row `mine`'s newest call ("Neon did not answer - Hydrogen took this step"; the owner,
    2026-12-04: "If it errors out, agent says so and moves on to Hydrogen"). Its row keeps the model asked for once one fell back (FellFrom) and the
    model that answered last (Ran); the model that usually answers that ask is the one asked by name, else - an alias the gateway resolves - the
    one that answered it last on a row that never fell back. Once the usual answers again, nothing is said."""
    from .llm import _FAMILY, _model_id, took_line
    asked, ran = str(mine.get('FellFrom') or ''), str(mine.get('Ran') or '')
    if not asked or not ran: return ''
    if _FAMILY.search(_model_id(asked)): usual = asked
    elif 'usual' in mine: usual = mine['usual']
    else: usual = mine['usual'] = store.brain_usual(mine.get('since') or '', mine.get('Pick'), mine.get('Model'))
    if not usual or _model_id(usual) == _model_id(ran): return ''
    return took_line(usual, ran)


def note(model: str = '', i=None, cached=None, o=None, cost=None, *, write=None, write1h=None) -> None:
    "What one answer used, into the call's meter - nothing when no meter is open (a call made outside build_llm). `cost`: dollars, as the provider said."
    m = _METER.get()
    if m is None: return
    if isinstance(model, str) and model: m['model'] = model
    for k, v in (('in', i), ('cached', cached), ('out', o), ('write', write), ('write1h', write1h)):
        if v is not None: m[k] = m.get(k, 0) + int(v)
    if cost is not None: m['cost'] = round(m.get('cost', 0) + cost, 6)


def fell(asked: str) -> None:
    "This call was answered by another model than `asked` (llm.fell_back): its route row says so (FellFrom)."
    if (m := _METER.get()) is not None and asked: m['fell_from'] = asked


def _n(o, k):
    v = o.get(k) if isinstance(o, dict) else getattr(o, k, None)
    return int(v) if isinstance(v, (int, float)) else 0


def anthropic(r) -> None:
    "An Anthropic Messages answer (the SDK's object, or the same as a dict): its input_tokens leave the cache out, so they are added in."
    u = r.get('usage') if isinstance(r, dict) else getattr(r, 'usage', None)
    if not u: return
    hit = _n(u, 'cache_read_input_tokens')
    creation = u.get('cache_creation') if isinstance(u, dict) else getattr(u, 'cache_creation', None)
    note(r.get('model') if isinstance(r, dict) else getattr(r, 'model', ''),
         _n(u, 'input_tokens') + _n(u, 'cache_creation_input_tokens') + hit, hit, _n(u, 'output_tokens'),
         write=_n(u, 'cache_creation_input_tokens') or None, write1h=_n(creation, 'ephemeral_1h_input_tokens') or None)


def call_id(headers) -> str:
    "The gateway's own id of the call it answered (LiteLLM's x-litellm-call-id) - '' where the endpoint is no such gateway."
    v = (headers or {}).get('x-litellm-call-id') if hasattr(headers or {}, 'get') else ''
    return v.strip()[:100] if isinstance(v, str) else ''


def called(r, model: str = '') -> None:
    "This answer's gateway id onto the call's meter, refused or not: kept with its route's task (record)."
    if (m := _METER.get()) is not None and (i := call_id(getattr(r, 'headers', None))): m.setdefault('ids', []).append((i, r.status_code, model))


def _usd(v):
    try: f = float(v)
    except (TypeError, ValueError): return None
    return f if f >= 0 and f == f and f != float('inf') else None


def openai(j: dict, headers=None) -> None:
    """An OpenAI-style answer: chat completions (prompt/completion_tokens) or the Responses API (input/output_tokens) - and what it cost where
    the provider says: a LiteLLM gateway (the HIPAA AI card) in its x-litellm-response-cost header, OpenRouter in the usage's own `cost`."""
    u = (j or {}).get('usage') if isinstance(j, dict) else None
    if not isinstance(u, dict): return
    said = _usd((headers or {}).get('x-litellm-response-cost'))
    cost = said if said is not None else _usd(u.get('cost'))
    chat = 'prompt_tokens' in u
    d = u.get('prompt_tokens_details' if chat else 'input_tokens_details') or {}
    # ...a gateway in front of Claude or Gemini may say its cache read the Anthropic way beside it (LiteLLM's cache_read_input_tokens)
    note(j.get('model') or '', _n(u, 'prompt_tokens' if chat else 'input_tokens'), _n(d, 'cached_tokens') or _n(u, 'cache_read_input_tokens'),
         _n(u, 'completion_tokens' if chat else 'output_tokens'), cost)


READ = ('inputTokens', 'cacheReadInputTokens', 'cacheCreationInputTokens', 'cachedReadTokens', 'cachedWriteTokens')
def main_model(used: dict) -> str:
    """THE MODEL THE AGENT'S TURN RAN ON, of {model: its count}: the one that read the most - the agent's own model reads the whole
    conversation at every step, a side model (Claude Code's Haiku on a web page) only its page, and may write more than the agent did (the
    whole-app walk, 2026-12-02: the head named Haiku over Sonnet's work). Then what it wrote. '' for none."""
    return max(used, key=lambda k: (sum(_n(used[k], x) for x in READ), _n(used[k], 'outputTokens')), default='')


def claude_result(j: dict) -> None:
    "A Claude CLI's closing `result` event: the turn's usage, and its model (main_model - modelUsage names Claude Code's side model too)."
    if not isinstance(j, dict): return
    model = main_model(j.get('modelUsage') if isinstance(j.get('modelUsage'), dict) else {})
    if isinstance(j.get('usage'), dict): anthropic({'usage': j['usage'], 'model': model})
    elif model: note(model)


def codex_turn(u: dict) -> None:
    "A Codex CLI's `turn.completed` usage: its input_tokens already count the cached ones."
    if isinstance(u, dict): note('', _n(u, 'input_tokens'), _n(u, 'cached_input_tokens'), _n(u, 'output_tokens'))


# ── the ACP road ─────────────────────────────────────────────────────────────────────────────────────────────────────────────────
# Both adapters we ship (claude-agent-acp 0.101.0, codex-acp 2.5.0) answer session/prompt with the TURN's own count - `usage`
# {inputTokens, cachedReadTokens, cachedWriteTokens, outputTokens}, its inputTokens leaving the cache out as Anthropic's do - and name
# the model in _meta.quota.model_usage. Their usage_update notifications are the context window's fill, not a count: not read here.
# A turn whose answer carries none (codex-acp when Codex reported nothing, a native ACP CLI) is read from the CLI's own log by the ACP
# session id - the CLI's own conversation id - counting only lines from the turn's start (sessionrecord.cli_usage).
def acp_response(previous, current):
    """Keep the latest reply, adding per-prompt counts across a refusal and its continuation.
    Remember gaps so acp_turn can recover the whole interval in either reply order."""
    before, after = previous.get('usage'), current.get('usage')
    if 'in' not in acp(current):
        return {**current, 'usage': before, '_usage_gap': True}
    if previous.get('_usage_gap'): current = {**current, '_usage_gap': True}
    if not isinstance(before, dict): return current
    counts = {k: _n(before, k) + _n(after, k) for k in
              ('inputTokens', 'cachedReadTokens', 'cachedWriteTokens', 'outputTokens', 'totalTokens', 'thoughtTokens')
              if k in before or k in after}
    return {**current, 'usage': {**after, **counts}}


def acp(r) -> dict:
    "{'model', 'in', 'cached', 'out'} from one ACP PromptResponse - only the keys it carries."
    if not isinstance(r, dict): return {}
    mu = ((r.get('_meta') or {}).get('quota') or {}).get('model_usage') if isinstance(r.get('_meta'), dict) else None
    ms = [x for x in mu if isinstance(x, dict) and x.get('model')] if isinstance(mu, list) else []
    out = {'model': main_model({x['model']: x.get('token_count') or {} for x in ms})} if ms else {}
    u = r.get('usage')
    if not isinstance(u, dict) or not any(_n(u, k) for k in ('inputTokens', 'cachedReadTokens', 'cachedWriteTokens', 'outputTokens')): return out
    hit = _n(u, 'cachedReadTokens')
    if writes := _n(u, 'cachedWriteTokens'): out['write'] = writes
    return {**out, 'in': _n(u, 'inputTokens') + _n(u, 'cachedWriteTokens') + hit, 'cached': hit, 'out': _n(u, 'outputTokens')}


def acp_turn(cli: str, r, sid: str, since: str) -> dict:
    "What one ACP turn used: the adapter's own count, else the CLI's log for session `sid` from `since` (local 'YYYY-MM-DD HH:MM:SS')."
    got = acp(r)
    if not (sid and since): return got
    complete = 'in' in got and not r.get('_usage_gap')
    if complete and cli != 'claude': return got
    from .sessionrecord import cli_usage
    use = cli_usage(cli, sid, since)
    keys = ('in', 'cached', 'out')
    if complete:
        # The quota bucket can name Opus for a Fable turn. Trust the assistant messages
        # only when they agree on one model and account for this exact turn.
        if all(use.get(k) == got.get(k) for k in (*keys, 'write')):
            if use.get('model'): got['model'] = use['model']
            if use.get('write1h'): got['write1h'] = use['write1h']
        return got
    # A whole interval must include every count already reported by its replies.
    if any(use.get(k, 0) < got.get(k, 0) for k in keys): return got
    return {**got, **{k: use[k] for k in (*keys, 'write', 'write1h', 'model') if k in use}}


def note_turn(use: dict) -> None:
    note(use.get('model') or '', use.get('in'), use.get('cached'), use.get('out'),
         write=use.get('write'), write1h=use.get('write1h'))


def record(store, rid, ms: int, use: dict) -> None:
    if not rid: return
    try:
        for i, status, model in use.pop('ids', ()): store.add_gateway_call(i, status, model, route=rid)
        store.add_brain_usage(rid, ms, use)
    except Exception as e: logger.debug(f'aiusage: could not keep what route {rid} used - {e}')


class Metered:
    """A brain whose every call writes its time, tokens and the model that answered on its route row. It answers exactly as the brain
    it wraps, and proxies attributes (a failover sets session_id and last_pick DURING a call)."""
    def __init__(self, store, rid, brain):
        for k, v in (('_store', store), ('_rid', rid), ('_brain', brain)): object.__setattr__(self, k, v)
    def __call__(self, *a, **kw): return self._metered(object.__getattribute__(self, '_brain'), a, kw)
    def _metered(self, f, a, kw):
        from .brainroute import rid_of
        rid = rid_of(object.__getattribute__(self, '_rid'))      # the route row is written here, on the first call (brainroute.Lazy)
        job = getattr(getattr(object.__getattribute__(self, '_rid'), 'r', None), 'job', '')
        m, t0, out = {'job': job}, time.monotonic(), None
        tok = _METER.set(m)
        try: out = f(*a, **kw); return out
        finally:
            _METER.reset(tok)
            ms = int((time.monotonic() - t0) * 1000)
            m.pop('job', None)
            record(object.__getattribute__(self, '_store'), rid, ms, m)
            job = job or 'a call'
            logger.debug(f"ai {job} (route {rid}): in {m.get('in', f'~{est(*a)} (est.)')}, cached {m.get('cached', '?')}, "
                         f"out {m.get('out', f'~{est(out)} (est.)')}, {ms} ms")
    def __bool__(self): return bool(object.__getattribute__(self, '_brain'))
    def __getattr__(self, k):
        return getattr(object.__getattribute__(self, '_brain'), k)
    def __setattr__(self, k, v): setattr(object.__getattribute__(self, '_brain'), k, v)


def metered(store, rid, brain): return Metered(store, rid, brain) if brain and rid else brain


def est(*parts) -> int:
    "Tokens a call's words come to, ESTIMATED as characters / 4 - for the log where a provider gave no count, never stored as one."
    import json
    return sum(len(p if isinstance(p, str) else json.dumps(p, default=str)) for p in parts if p is not None) // 4


def today(store, day: str = None) -> dict:
    """{job: {'calls', 'in', 'cached', 'out'}} for one day (today by default), every call counted - what the Settings page's AI section
    reads to answer "what did the AI cost today, and for what" (the owner, 2026-11-10: "they spent 25 dollars in one day?")."""
    day = day or datetime.now().strftime('%Y-%m-%d')
    out = {}
    for r in store.brain_routes_since(f'{day} 00:00:00'):
        if str(r.get('At') or '')[:10] != day: continue
        g = out.setdefault(r.get('Job') or 'triage', {'calls': 0, 'in': 0, 'cached': 0, 'out': 0})
        g['calls'] += int(r.get('Calls') or 0)
        for k, c in (('in', 'TokensIn'), ('cached', 'Cached'), ('out', 'TokensOut')): g[k] += int(r.get(c) or 0)
    return out


def week(store, now: datetime = None) -> dict:
    "The last seven days in numbers, today with them: what came in, what was closed, the reports that ran and the tokens used, whole and by day."
    from .since import _counts
    start = (now or datetime.now()).replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=6)
    mail, reports, closed = _counts(store, start); by = {r['day']: r['n'] or 0 for r in store._rows('SELECT substr(At,1,10) AS day, SUM(IFNULL(TokensIn,0)+IFNULL(TokensOut,0)) AS n FROM brainroute WHERE At>=? GROUP BY 1', (f'{start:%Y-%m-%d %H:%M:%S}',))}
    days = [{'day': k, 'tokens': int(by.get(k, 0))} for k in (f'{start + timedelta(days=i):%Y-%m-%d}' for i in range(7))]
    return {'messages_in': mail, 'tasks_closed': closed, 'reports_run': reports, 'ai_tokens': sum(d['tokens'] for d in days), 'days': days}


def by_caller(store, day: str = None) -> dict:
    """{job: {caller: {'calls', 'in', 'cached', 'out'}}} for one day - `today`'s totals split by who asked. A row written before the
    column, or by a call nobody named, is under ''."""
    day = day or datetime.now().strftime('%Y-%m-%d')
    out = {}
    for r in store.brain_routes_since(f'{day} 00:00:00'):
        if str(r.get('At') or '')[:10] != day: continue
        g = out.setdefault(r.get('Job') or 'triage', {}).setdefault(r.get('Caller') or '', {'calls': 0, 'in': 0, 'cached': 0, 'out': 0})
        g['calls'] += int(r.get('Calls') or 0)
        for k, c in (('in', 'TokensIn'), ('cached', 'Cached'), ('out', 'TokensOut')): g[k] += int(r.get(c) or 0)
    return out


# ── an agent session in a pane: counted when it is saved ─────────────────────────────────────────────────────────────────────────
def session(store, tid, sid: str, cli: str, started: str, rec: dict, model: str = '') -> int | None:
    """A coding pane's run onto the route row the router logged when it opened (brainroute.for_session), else a row of its own: the
    real model, the CLI's token count and how long it worked. Saved on exit AND on close, so it is written once per session (Sid)."""
    use, took = rec.get('usage') or {}, rec.get('took')
    fields = {'CacheWrite': use.get('write'), 'CacheWrite1h': use.get('write1h'),
              'Ran': model or None, 'TokensIn': use.get('in'), 'Cached': use.get('cached'), 'TokensOut': use.get('out'),
              'Ms': int(took * 1000) if isinstance(took, (int, float)) else None, 'Calls': 1, 'Sid': str(sid)}
    try:
        if (row := _session_row(store, tid, sid, started)): store.set_brain_route(row['Id'], **{k: v for k, v in fields.items() if v is not None}); return row['Id']
        return _own_row(store, tid, sid, cli, started, fields)
    except Exception as e:
        logger.debug(f'aiusage: session {sid} not counted - {e}'); return None


def _session_row(store, tid, sid: str, started: str):
    "The route row of coding session `sid`: by its Sid, else the one the router logged as the pane opened (brainroute.for_session)."
    row = store.brain_route_of_session(sid)
    if not row and tid and started:
        # the router logs the pane's route just before the pane starts: a couple of minutes' slack finds it, never an older run's
        since = (datetime.fromisoformat(str(started)[:19]) - timedelta(minutes=2)).isoformat(sep=' ', timespec='seconds')
        row = next((r for r in store.brain_routes_since(since, int(tid), limit=20) if r.get('Job') == 'coding' and not r.get('Sid')), None)
    return row


def _own_row(store, tid, sid, cli, started, fields: dict) -> int:
    return store.add_brain_route({'At': str(started or datetime.now().isoformat(sep=' ', timespec='seconds'))[:19].replace('T', ' '),
                                  'Job': 'coding', 'TaskId': int(tid) if str(tid or '').isdigit() else None, 'Pick': f'cli:{cli}' if cli else '',
                                  'Tier': 'fixed', 'Rule': 'session', 'Why': f'A session in a pane on {cli or "a CLI"}', 'Outcome': 'ok', **fields})


def coding_turn(store, tid, sid: str, cli: str, started: str, ms: int, use: dict) -> int | None:
    """One turn of a coding session over ACP (acpcoding) ADDED onto its session's route row - a session is many turns, and nothing
    files its tokens at the end the way a pane's CLI log is read on exit (session)."""
    try:
        row = _session_row(store, tid, sid, started)
        rid = row['Id'] if row else _own_row(store, tid, sid, cli, started, {'Sid': str(sid)})
        if row and not row.get('Sid'): store.set_brain_route(rid, Sid=str(sid))
        store.add_brain_usage(rid, ms, use); return rid
    except Exception as e:
        logger.debug(f'aiusage: an ACP turn of {sid} not counted - {e}'); return None


# ── WHAT A CALL COST (the owner, 2026-11-24: "spend is cost, not tokens") ─────────────────────────────────────────────────────────
# In this order: what the provider said it cost (Cost, kept as the answer came back); else its tokens at the model's list price
# (aiprices.json, LiteLLM's table); else nothing - "price unknown", never a guess. A CLI on its plan and the ChatGPT plan cost nothing per
# call ("on your plan"), a model on this machine nothing at all ("local").
BILLING = ('reported', 'priced', 'plan', 'local', 'unknown')
_PLAN_TYPES, _LOCAL_TYPES = ('chatgpt',), ('ollama',)


@functools.lru_cache(maxsize=1)
def prices() -> dict:
    import json
    from pathlib import Path
    return json.loads((Path(__file__).with_name('aiprices.json')).read_text(encoding='utf-8'))['per_million_usd']


def price_of(model) -> list | None:
    "[input, output, cached read] dollars per million tokens for a model id as a brain names it ('anthropic/claude-sonnet-4-5@high'), or None."
    m = str(model or '').strip().split('@')[0].rsplit('/', 1)[-1].lower()
    return prices().get(m) if m else None


def connection_type(store, pick, said):
    key = ('connection', pick)
    if key not in said:
        from .harness import card_id
        cid = card_id(pick) if pick else None
        if cid is None and str(pick or '').startswith('connector:') and pick[10:].isdigit():
            cid = int(pick[10:])
        if cid is None:
            said[key] = 'cli' if str(pick or '').startswith('cli:') else ''
        else:
            try: said[key] = (store.get_connector(cid) or {}).get('Type') or ''
            except Exception: said[key] = ''
    return said[key]


def usage_basis(store, r, billing, said):
    if connection_type(store, r.get('Pick') or '', said) == 'hipaa_ai': return 'hipaa'
    return billing if billing in ('plan', 'local') else 'api'


def total_tokens(r):
    i, o = r.get('TokensIn'), r.get('TokensOut')
    return None if i is None and o is None else (i or 0) + (o or 0)


def billing_of(store, pick: str, said: dict = None) -> str:
    "How a brain is paid for: 'plan' (a CLI, the ChatGPT plan), 'local' (Ollama), else 'metered' - per call, by the provider."
    said = {} if said is None else said
    t = connection_type(store, pick, said if said is not None else {})
    return 'plan' if t == 'cli' or t in _PLAN_TYPES else 'local' if t in _LOCAL_TYPES else 'metered'


def cost(store, r: dict, said: dict = None) -> tuple:
    "(dollars or None, how it is known - one of BILLING) for one route row."
    if r.get('Cost') is not None: return round(float(r['Cost']), 6), 'reported'
    how = billing_of(store, r.get('Pick') or '', said)
    if how != 'metered': return None, how
    return list_cost(r)


def list_cost(r: dict) -> tuple:
    """Token value at list prices. For a plan this is a comparison only, never a charge."""
    p, i, c, o = price_of(r.get('Ran') or r.get('Model')), r.get('TokensIn'), r.get('Cached') or 0, r.get('TokensOut')
    if not p or (i is None and o is None): return None, 'unknown'
    hit = min(c, i or 0)
    fresh = max(0, (i or 0) - hit)
    writes = min(fresh, r.get('CacheWrite') or 0)
    long = min(writes, r.get('CacheWrite1h') or 0)
    # Anthropic 5m / 1h writes cost 1.25x / 2x. Use the short rate for unspecified retention.
    model = str(r.get('Ran') or r.get('Model')).lower().rsplit('/', 1)[-1]
    premium = (writes - long) * .25 + long if model.startswith('claude-') else 0
    usd = (fresh + premium) * p[0] + hit * (p[2] if len(p) > 2 else p[0]) + (o or 0) * p[1]
    return round(usd / 1e6, 6), 'priced'


# ── what was used, as rows: the task's fold and the dashboard's dataset ───────────────────────────────────────────────────────────
def _brain(store, pick, said):
    if pick not in said:
        from .brainroute import _said
        try: said[pick] = _said(store, pick) if pick and pick != 'demo' else ('the demo' if pick == 'demo' else '')
        except Exception: said[pick] = str(pick or '')
    return said[pick]


def row(store, r: dict, said: dict = None) -> dict:
    "One route row in plain words: when, the job, the brain and model, quick/normal/hard, tokens and seconds (None where uncounted)."
    from .brainroute import JOB_WORDS
    from .llm import fallback_line
    said = {} if said is None else said
    brain, ms = _brain(store, r.get('Pick') or '', said), r.get('Ms')
    usd, how = cost(store, r, said)
    i, o, c = r.get('TokensIn'), r.get('TokensOut'), r.get('Cached')
    # TOKENS ARE THE NEW ONES: every step of an agent's loop re-sends the whole conversation and the provider reads most of it back from
    # its cache - counted in, a ten-minute task read as millions (2026-11-18). What the cache read is said apart ('cached').
    return {'id': r['Id'], 'at': r.get('At') or '', 'day': str(r.get('At') or '')[:10], 'task_id': r.get('TaskId'),
            'job': r.get('Job') or '', 'who': who(r.get('Job'), r.get('Caller')), 'brain': brain,
            'what': 'an independent review' if r.get('Rule') == 'independent review' else
                    'a question the agent asked a stronger model' if r.get('Rule') == 'agent asked' else JOB_WORDS.get(r.get('Job'), r.get('Job') or ''),
            'model': r.get('Ran') or r.get('Model') or brain, 'tier': TIER_WORDS.get(r.get('Tier'), r.get('Tier') or ''),
            'tokens_in': i, 'cached': c, 'tokens_out': o, 'tokens': None if i is None and o is None else max(0, (i or 0) - (c or 0)) + (o or 0),
            'seconds': None if ms is None else round(ms / 1000, 1), 'calls': r.get('Calls') or (1 if ms is not None else 0), 'cost': usd, 'billing': how,
            'run': is_run(r), 'outcome': r.get('Outcome') or 'ok',
            **({'fell_back': fallback_line(r['FellFrom'], r.get('Ran'))} if r.get('FellFrom') and r.get('Ran') else {})}


def for_task(store, tid: int, limit: int = 200) -> dict:
    "Every AI call and agent run on this task, newest first, with their totals - what the task's 'AI used' fold reads."
    said = {}
    rows = [row(store, r, said) for r in store.brain_routes(int(tid), limit=limit)]
    tot = lambda k: sum(x[k] or 0 for x in rows) if any(x[k] is not None for x in rows) else None
    return {'rows': rows, 'total': {'calls': len(rows), 'tokens': tot('tokens'), 'tokens_in': tot('tokens_in'), 'tokens_out': tot('tokens_out'),
                                    'cached': tot('cached'), 'seconds': tot('seconds'), 'cost': tot('cost')}}


def dataset(store, days) -> list:
    """The `ai_usage` dataset (dashboards.DATASETS): an agent run is a row of its own; the one-message calls are rolled up per day, job,
    brain, model and tier with how many there were - so 90 days of triage fit the dashboard's rows."""
    since = (datetime.now() - timedelta(days=max(1, int(days or 90)))).strftime('%Y-%m-%d %H:%M:%S')
    out, roll, said = [], {}, {}
    for r in store.brain_routes_since(since, limit=-1):
        if r.get('Pick') == 'demo' and r.get('TokensIn') is None: continue          # the demo's scripted answers used nothing
        x = row(store, r, said)
        base = {k: x[k] for k in ('day', 'job', 'who', 'what', 'brain', 'model', 'tier', 'billing')}
        basis = usage_basis(store, r, x['billing'], said)
        base['connection'] = {'plan': 'Subscription', 'api': 'API', 'hipaa': 'HIPAA AI', 'local': 'Local'}[basis]
        # The task detail shows fresh tokens. Both usage dashboards include cached input once.
        nums = {'tokens_in': x['tokens_in'], 'tokens_out': x['tokens_out'], 'cached': x['cached'], 'tokens': total_tokens(r), 'seconds': x['seconds'],
                'cost': None if basis == 'hipaa' and x['billing'] != 'reported' else x['cost']}
        if x['run']:
            out.append({**base, 'task_id': x['task_id'], 'kind': 'agent run', 'calls': max(1, x['calls']), **nums,
                        'minutes': None if x['seconds'] is None else round(x['seconds'] / 60, 1)}); continue
        k = tuple(base.values())
        g = roll.setdefault(k, {**base, 'task_id': None, 'kind': 'one call', 'calls': 0, **{n: None for n in nums}, 'minutes': None})
        g['calls'] += max(1, x['calls'])
        for n, v in nums.items():
            if v is not None: g[n] = round((g[n] or 0) + v, 1 if n == 'seconds' else 6) if n in ('seconds', 'cost') else (g[n] or 0) + v
    return sorted(out + list(roll.values()), key=lambda x: x['day'], reverse=True)
