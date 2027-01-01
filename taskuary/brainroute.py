"""Which brain does this job: one door in front of every AI call (the router, 2026-10-25).

Every job had one fixed brain, chosen by whichever of five resolvers its caller happened to ask. A
newsletter and a reply to the owner's manager were written by the same model - the triage one - and
nothing said so. `choose` is the single answer. Each call site names its JOB (what the call is for,
never a word from the mail), and `choose` says which brain, which model and which gear run it, with a
one-line reason a person can read.

Not `routing.py`: that name, and the `route` table, already mean mail-to-task matching.

AUTO is what an install runs unless its owner chose Fixed (the owner, 2026-11-06: "it should be on auto routing by default using
triage designation"): triage's quick/standard/hard judgement picks the brain's light, card or strong model, and a brain with only
one model thinks less or harder instead where its CLI takes an effort flag (`lift`). FIXED is the cards, exactly as before the
router - in it `choose` asks the one pick resolver, agents.resolve_brain (which llm.effective_pick, general._selected/opening and
concierge.pick read their card through), so a fixed install behaves as it always did (tests/test_brainroute.py's golden matrix).
`choose` is THE answer to "which AI runs this job" - pick, model, gear and why; capabilities.has_ai asks it whether one is there.

All router state lives in the store - settings and the `brainroute` log - never in module globals: the
poller and the server are separate processes (dirty triggers are cross-process).
"""
import json, re, threading, weakref
from datetime import datetime, timedelta
from typing import NamedTuple
from loguru import logger
from .kinds import ASSISTANT
from .timewords import clock
from .readonce import connector

# What a call is FOR. Closed: a new call site picks one of these, and an AST test fails a build_llm without it.
JOBS = ('triage', 'draft', 'summary', 'advisor', 'memory', 'rank', 'assistant', 'general', 'coding', 'judge', 'report', 'quick_work')
# the one-message jobs on triage's card: read, judge, write - none of them can act, so asking again cannot do anything twice
ONE_SHOT = ('triage', 'draft', 'summary', 'memory', 'rank', 'judge', 'report')
# ...and THE ADVISOR THINKS ON THE NORMAL MODEL (the owner, 2026-11-24): its look runs where general work does - the general agent's AI at
# its normal gear, and in Auto the AI the owner set for normal work (by_level) - never triage's quick sorting model
NORMAL = ('advisor',)
# ...of which these may be asked again of a strong model (a report may research with tools, so it is not one of them)
ESCALATES = ('triage', 'draft', 'summary', 'judge', 'advisor', 'rank', 'memory')
JOB_WORDS = {'triage': 'triage', 'draft': 'a redraft', 'summary': 'a summary', 'advisor': 'the Advisor', 'memory': 'memory',
             'rank': 'ranking', 'assistant': ASSISTANT, 'general': 'general work', 'coding': 'coding',
             'quick_work': 'quick general work', 'judge': 'a judgement', 'report': 'a report'}


class Route(NamedTuple):
    job: str; tier: str            # 'light'|'standard'|'strong'|'fixed'
    pick: str; model: str          # 'cli:<key>'|'connector:<id>'|''; a model id, 'model@effort', or '' for the brain's own
    gear: str                      # what make_cli_llm runs: 'light'|'main'|'strong'
    # the backups behind `pick`, in the owner's order - the ONE list a failover walks: the backups he set for the work's level (backups),
    # a coding pane's the CLIs among them (session_chain)
    chain: list
    rule: str; why: str            # 'fixed' | 'you chose it' | a rule id; one sentence built from the inputs, never by a model
    difficulty: str = ''; data_class: str = ''
    escalate: str = ''             # the tier a retry would go up to, '' when none
    level: str = ''                # 'quick'|'normal'|'hard' when the owner's AI for that level runs it (by_level), else ''
    off: str = ''                  # the AI this call was moved off because it is off now (off), else ''


KEEP_DAYS = 30           # how long a route's reason is kept (retention.tick trims the rest)
USAGE_DAYS = 90          # ...and the row itself, for what the call used: the AI-use dashboard reads 90 days (aiusage)


def log(store, r: 'Route', task_id=None, outcome: str = 'ok', pick: str = None, escalated_from=None) -> int | None:
    """One row per brain CALLED (Lazy) or refused: the job, what runs it and why - never the prompt or the answer. A log that cannot be
    written is never the reason a call fails, so a failure here is a debug line and None."""
    escalated_from = rid_of(escalated_from)
    from .aiusage import asked
    a = asked()            # who is asking, and about which message - the asker's own note, blank when nobody named the call
    try:
        rid = store.add_brain_route({'At': datetime.now().isoformat(sep=' ', timespec='seconds'), 'Job': r.job,
                                     'TaskId': int(task_id) if str(task_id or '').isdigit() else None, 'Pick': r.pick if pick is None else pick,
                                     'Model': r.model, 'Tier': r.tier, 'Rule': r.rule, 'Why': r.why, 'Difficulty': r.difficulty or None,
                                     'DataClass': r.data_class or None, 'EscalatedFrom': escalated_from, 'Outcome': outcome,
                                     'Caller': a.caller if a else None, 'MessageId': a.message_id if a else None})
        if a and rid: a.rids.append(rid)
        return rid
    except Exception as e:
        logger.debug(f'brainroute: could not log a {r.job} route - {e}'); return None


# A ROW PER CALL, NOT PER BUILD (the owner's live install, 2026-11-06): the row was written when a brain was BUILT, and the chat poll
# built triage's once a second and never called it - 234 rows in four minutes, every one without a task, a time or a token, counted on
# the AI-use dashboard and the task's AI-used list as calls. build_llm hands out a Lazy instead: the row is written on the brain's first
# call (aiusage.Metered), or when the build itself ends in a refusal or an error (outcome) - so the reason is kept whenever it mattered.
# ...AND A ROW PER ASKER (2026-11-11): one triage brain is built for a poll and judges every mail in it, so its one row said "3 calls"
# and one sum for three mails. Asked under another note (aiusage.asking - another mail, another function), the brain writes a new row.
class Lazy:
    """A route row written on first use: called, it is the row's id (written then, once per asker - aiusage.Asked, the calls nobody
    named sharing one of their own); a brain built and never called writes nothing. `last` is the row to MARK (outcome): the one last
    written, so a mark made once the asker has left never opens a new, empty row."""
    def __init__(self, store, r: 'Route', task_id=None, pick: str = None):
        self.store, self.r, self.task_id, self.pick, self._lock = store, r, task_id, pick, threading.Lock()
        self._ids, self._own, self._last = weakref.WeakKeyDictionary(), None, None
    def _new(self):
        self._last = log(self.store, self.r, self.task_id, pick=self.pick) or 0; return self._last
    def __call__(self) -> int | None:
        from .aiusage import asked
        a = asked()
        with self._lock:
            if a is None:
                if self._own is None: self._own = self._new()
                return self._own or None
            if a not in self._ids: self._ids[a] = self._new()
            return self._ids[a] or None
    def last(self) -> int | None:
        with self._lock:
            if self._last is None: self._own = self._new()
            return self._last or None

def rid_of(rid): return rid() if isinstance(rid, Lazy) else rid


def outcome(store, rid, said: str, why: str = None) -> None:
    "How the call ended when it was not as built: 'fallback:<pick>', 'refused:<why>', 'error'."
    rid = rid.last() if isinstance(rid, Lazy) else rid
    if not rid: return
    try: store.set_brain_route(rid, Outcome=said, **({'Why': why} if why else {}))
    except Exception as e: logger.debug(f'brainroute: could not mark route {rid} {said} - {e}')


def trim(store, now: datetime = None) -> int:
    at = lambda d: ((now or datetime.now()) - timedelta(days=d)).isoformat(sep=' ', timespec='seconds')
    return store.trim_brain_routes(at(USAGE_DAYS), at(KEEP_DAYS))


def why_for_task(store, task_id) -> str:
    "The reason behind the newest route on this task - the brain line's tooltip. '' when no AI call has been made for it."
    try: rows = store.brain_routes(int(task_id), limit=1)
    except Exception: return ''
    if not rows: return ''
    r = rows[0]
    said = str(r.get('Outcome') or 'ok')
    why = str(r.get('Why') or '').rstrip('.')
    return f'{why}.' + (f' {_said(store, said[9:])} answered instead, as its backup.' if said.startswith('fallback:') else '') if why else ''


def judged(store, task) -> dict:
    """{difficulty, sure, data_class, by} - triage's judgements on this task, or the owner's correction of them; '' / None where no
    verdict gave one. How an unjudged task's work routes is facts'. The level (difficulty) is his correction where he made one, else triage's
    (store.judge_task), and picks the AI Settings > AI routing gives it (choose). How sure is his alone."""
    tid = task.get('TaskId') if isinstance(task, dict) else task
    try: j = store.task_judged(int(tid)) if str(tid or '').isdigit() else {}
    except Exception: j = {}
    his = j.get('By') == 'owner'
    # ...and what "hard" means for his AI routing: where hard work of this task's kind goes, per his settings (hard_road) - only on a task judged
    # hard, the one mark that says it: every task's open ran the whole routing choice five times for a line no other task draws
    hard = ''
    if (j.get('Difficulty') or '') == 'hard':
        try: hard = hard_road(store, 'coding' if (store.get_task(int(tid)) or {}).get('Kind') == 'coding' else 'general')
        except Exception as e: logger.debug(f'brainroute: could not say where hard work runs - {e}')
    return {'difficulty': j.get('Difficulty') or '', 'sure': None if not his or j.get('Sure') is None else bool(j['Sure']),
            'data_class': j.get('DataClass') or '', 'by': j.get('By') or '', 'hard': hard}


def hard_road(store, job: str = 'general') -> str:
    """WHAT HARD MEANS FOR HIS AI ROUTING, in one line (2026-12-03: the judged mark said "in Auto, hard work runs on the strong model" - no
    model by name, and not what his settings said): the AI and model a hard `job` runs on this minute (runs - the same answer Settings'
    "right now" rows give), and in Fixed that the level moves nothing."""
    x = runs(store, job, difficulty='hard')
    if not x['pick']: return 'Nothing can run hard work right now - see Settings > AI routing'
    on = f"{x['brain']}, {x['model']}" if x['model'] else x['brain']
    if mode(store) == 'fixed': return f'AI routing is Fixed: hard work runs on {on}, like any other work'
    return f'In AI routing, hard work runs on {on}'


def mode(store) -> str:
    """'auto' (triage's judgement picks the model) or 'fixed' (the cards, exactly as before the router). Auto unless the owner chose
    Fixed: a fresh install seeds 'auto', and an install still on the old 'fixed' seed nobody chose moves to it once (store.Store)."""
    return 'fixed' if str(store.get_setting('ai_route_mode') or '').strip().lower() == 'fixed' else 'auto'


def backups(store, level: str = None) -> list:
    """The backups he set for work of this level (quick, normal or hard), in his order - set beside each level's AI under AI routing. No
    level: every one he set, levels in order, once each - what any call may fall to."""
    saved = _levels(store)
    out = []
    for l in ([level] if level else LEVEL_OF.values()):
        out += [p for p in (saved.get(l) or {}).get('backups') or [] if p not in out]
    return out



def _said(store, pick: str) -> str:
    "The brain by the name the cards use - 'claude (CLI)', 'Azure OpenAI' - for the reason line."
    if not pick: return 'no AI'
    if pick == 'demo': return 'the demo'
    from .harness import card_id
    if (cid := card_id(pick)) is not None: return _said(store, f'connector:{cid}')          # an AI card's harness: the card, by its name
    if pick.startswith('cli:'):
        # the name its card and every picker say (clis.KNOWN: 'OpenAI Codex CLI'), never a second one ('codex (CLI)') for the same thing
        from . import agents
        from .clis import KNOWN
        k = pick[4:]
        return {x['cmd']: x['label'] for x in KNOWN}.get(agents.cli_of(dict(agents.connection_brains(store)).get(k), k)) or f'{k} (CLI)'
    cid = pick[10:] if pick.startswith('connector:') else ''
    c = connector(store, int(cid)) if cid.isdigit() else None
    return (c.get('Name') or c.get('Type')) if c else pick


def _own(store, pick: str, field: str, cfg=None) -> str:
    "A value the owner set on this brain itself - its CLI connection, or its AI card's config - or ''."
    import json
    if str(pick or '').startswith('cli:'):
        from . import agents, config
        cfg = config.load() if cfg is None else cfg
        key = agents.brain_key(store, pick, cfg)
        return str(((cfg.get('cli_connections') or {}).get(key) or {}).get(field) or '').strip()
    cid = str(pick or '')[10:] if str(pick or '').startswith('connector:') else ''
    c = connector(store, int(cid)) if cid.isdigit() else None
    try: return str(json.loads((c or {}).get('ConfigJson') or '{}').get(field) or '').strip()
    except ValueError: return ''


def strong_of(store, pick: str, cfg=None) -> str:
    """This brain's STRONG model: the one the Hard row under AI routing names on it (by_level, the one place for hard work's model - the
    owner, 2026-12-02), else its card's default for hard work (HIPAA AI's), else ''. Nothing is inferred from a model's name."""
    h = by_level(store).get('hard') or {}
    if pick and h.get('pick') == pick and h.get('model'): return h['model']
    return _default(store, pick, 'hard')


def _default(store, pick: str, level: str) -> str:
    "The model a blank pick on an AI card runs at `level` (llm.level_default: HIPAA AI's aliases), '' on any other brain."
    from . import llm
    cid = str(pick or '')[10:] if str(pick or '').startswith('connector:') else ''
    c = connector(store, int(cid)) if cid.isdigit() else None
    return llm.level_default(c['Type'], level, llm.served(_cfg(c))) if c and c.get('Type') == 'hipaa_ai' else ''


def _cfg(c) -> dict:
    try: return json.loads((c or {}).get('ConfigJson') or '{}') or {}
    except (ValueError, TypeError): return {}


# ONE MODEL, STILL THREE STEPS (the owner, 2026-11-06: "if it's api or something that only has one model use effort instead if they
# support it"). A brain with no model of its own for a tier runs its one model at this effort - the 'model@effort' pick every CLI road
# already spells in its own flag (climodels.effort_args), and make_llm sends to the API cards whose provider takes one
# (llm.EFFORT_TAKERS). Any other brain keeps its answer.
LIFT = {'light': 'low', 'strong': 'high'}
EFFORTS = ('minimal', 'low', 'medium', 'high', 'xhigh', 'max')


def _cli(store, pick: str, cfg=None) -> str:
    from . import agents, config
    from .aidefaults import _cli_of
    cfg = config.load() if cfg is None else cfg
    return _cli_of(cfg, agents.brain_key(store, pick, cfg))


def lift(store, pick: str, tier: str, model: str = '', cfg=None, agent: bool = False) -> str:
    """'<model>@<effort>' - `model` (else the brain's own) at the effort `tier` runs at - for a brain with no model of its own for that
    tier that takes an effort: a CLI with an effort flag, or an AI card whose provider takes one. '' otherwise. A quick gear a CLI already
    ships (llm.LIGHT_DEFAULT: codex's low effort) is its own answer, and an effort already at or past the step is no step.
    `agent`: the tier is an AGENT's (LEVEL_JOBS) - on an AI card its quick work is its own model thinking less, never the card's light model,
    which serves the one-shot jobs alone (the owner, 2026-11-20: a gateway's quick model took every quick agent task, and did it badly)."""
    p = str(pick or '')
    card_agent = agent and tier == 'light' and p.startswith('connector:') and bool(_own(store, p, 'model', cfg))
    if tier not in LIFT or not p.startswith(('cli:', 'connector:')): return ''
    if (strong_of(store, p) if tier == 'strong' else _own(store, p, 'light_model', cfg)) and not card_agent: return ''
    from . import climodels, llm
    if p.startswith('cli:'):
        cli = _cli(store, p, cfg)
        if not climodels.effort_args(cli, 'x') or (tier == 'light' and llm.LIGHT_DEFAULT.get(cli)): return ''
    else:
        c = connector(store, int(p[10:])) if p[10:].isdigit() else None
        # ...a provider that takes no effort runs an agent's quick work on the card's own model all the same
        if (c or {}).get('Type') not in llm.EFFORT_TAKERS: return _own(store, p, 'model', cfg) if card_agent else ''
    m, e = climodels.split_pick(model or _own(store, p, 'model', cfg))
    want = LIFT[tier]
    if e in EFFORTS and (EFFORTS.index(e) <= EFFORTS.index(want) if tier == 'light' else EFFORTS.index(e) >= EFFORTS.index(want)):
        return (model or _own(store, p, 'model', cfg)) if card_agent else ''
    return f'{m}@{want}'


def spell(model: str) -> str:
    "'opus@high' -> 'opus, high effort'; '@high' -> 'its own model, high effort' - a pick as the reason line and Settings say it."
    from .llm import HIPAA_AI_WORDS
    m, _, e = str(model or '').partition('@')
    m = HIPAA_AI_WORDS.get(m, m)
    return f"{m or 'its own model'}, {e} effort" if e else m


# ── the data-type seam ─────────────────────────────────────────────────────────────────────────────────────────────────────────
# Triage judges whether a task carries sensitive data; each AI card has the owner's own "may read sensitive data" flag, off by
# default and never set by code (no card is pre-marked - a gateway's card included). Once the owner turns the rule on, a sensitive
# task reaches only a marked AI, its failover included, and with none it WAITS and says why: it never falls back to one the rule
# keeps out. HIPAA later is a class and a flag, not a new engine (the router, 2026-10-25).
SENSITIVE_OK = 'sensitive_ok'
NO_SENSITIVE = 'No AI here may read sensitive data; mark one on its card in Settings'


def may_read_sensitive(store, pick: str, cfg=None) -> bool:
    return _own(store, pick, SENSITIVE_OK, cfg) in ('1', 'true', 'yes')


def subscription(store, pick) -> bool:
    """Treat local CLI accounts conservatively. A connector's CLI harness belongs to its API card."""
    key = str(pick or '').split(',', 1)[0].strip()
    if key.startswith('cli:card-'): key = 'connector:' + key[9:]
    if key.startswith('cli:') or key == 'connector:chatgpt': return True
    if not key.startswith('connector:'): return False
    from .llm import pick_card
    return (pick_card(store, key) or {}).get('Type') == 'chatgpt'


def session_chain(store, brain: str = None, level: str = 'normal') -> list:
    "A coding pane's brains in order, head first: `brain`, then the CLIs among the level's backups (agents.brain_chain) - what terminal.start_on_task walks."
    from . import agents
    return [p[4:] for p in handed(store, [f'cli:{k}' for k in agents.brain_chain(store, brain, level=level)])]


def handed(store, picks) -> list:
    """`picks` in order, where a subscription's work goes only to a backup he NAMED: naming it is his permission (the owner, 2026-12-25), and
    nothing else takes a subscription's work unasked."""
    out, named, own = [], backups(store), False
    for p in picks:
        if own and p not in named: continue
        out.append(p); own = own or subscription(store, p)
    return out


def _fall(store, job: str, pick: str, level: str) -> list:
    "What `pick` falls to on `job` at `level`: a coding pane's CLIs, else the level's backups."
    if job == 'coding': return [f'cli:{k}' for k in session_chain(store, pick[4:] or None, level)][1:] if pick else []
    return backups(store, level)


def _fixed(store, job: str, task=None, want_pick=None, want_model=None, gear=None) -> tuple:
    "(pick, model, gear, chain) - today's answer for this job, asked of the resolver that has always given it."
    from . import agents, llm
    if job in NORMAL: gear = 'main'
    # ...and THE ASSISTANT RUNS ITS OWN MODEL, else its AI's own - never the quick model Settings sets for sorting mail (one place per job)
    if job == 'assistant': gear = 'main'
    # NO DRAFTING BRAIN (the owner, 2026-11-11: "drafting which the agent does now no more drafting ai"): the task's agent writes every
    # reply; the one-shot 'draft' left - a reply or message the owner presses for - is a one-message job like the rest of these
    if job in ONE_SHOT:
        # the same reading llm._build_llm makes: the named pick, else the triage brain, else what blank means
        pick = llm.effective_pick(store, want_pick)      # None: the triage card, read by the one resolver (agents.resolve_brain)
        return pick, want_model or '', gear or 'light', backups(store, GEAR_LEVEL.get(gear or 'light'))
    if job == 'coding':
        pick = want_pick if want_pick is not None else agents.resolve_brain(store, 'coding', cli_only=True)  # a terminal or nothing
        return pick, want_model or '', gear or 'main', [pick, *_fall(store, job, pick, GEAR_LEVEL.get(gear or 'main'))] if pick else []
    # an explicit pick is taken with exactly the model it came with - '' is the brain's own model - and an empty pick is what
    # blank means (llm.effective_pick), the reading _build_llm makes of it anyway: the log names the brain that runs, not ''
    if want_pick is not None:
        return want_pick or llm.effective_pick(store, ''), want_model or '', gear or 'main', backups(store, GEAR_LEVEL.get(gear or 'main'))
    if job == 'assistant':
        from . import concierge
        return concierge.pick(store), want_model or concierge.model_of(store), 'main', backups(store, 'normal')
    from . import general
    base, pick = general._selected(store), general.default_pick(store, task, level=False)      # the level's AI is this router's own step, below
    model = want_model or (base[2] if pick == base[0] else general._selected(store, pick=pick)[2] if pick else '')
    return pick, model or '', gear or 'main', backups(store, GEAR_LEVEL.get(gear or 'main'))


# ── Auto mode: the rules ───────────────────────────────────────────────────────────────────────────────────────────────────────
# What Auto turns on, each shown as a sentence with its own switch (the owner, 2026-10-25: Auto is off on a fresh install, and in it
# each card is its job's STANDARD tier - every model still lives in one place). A rule matches judgement values and ids only, never
# words from the mail; the first rule that sets a tier wins.
TIERS = ('light', 'standard', 'strong')
GEAR_OF = {'light': 'light', 'standard': 'main', 'strong': 'strong'}
DEFAULT_RULES = [
    {'id': 'quick-jobs', 'when': {'job': ['triage', 'rank', 'memory', 'summary']}, 'use': {'tier': 'light'}},
    {'id': 'hard-work', 'when': {'job': ['draft', 'general', 'coding'], 'difficulty': ['hard']}, 'use': {'tier': 'strong'}},
    # ...and general work triage judged QUICK runs on the brain's quick gear - a lookup or a short answer does not need the big model
    # (the owner, 2026-11-05: "haiku or sonnet instead of opus for regular agent stuff based off triage complexity"). In Auto only
    {'id': 'quick-work', 'when': {'job': ['general', 'quick_work'], 'difficulty': ['quick']}, 'use': {'tier': 'light'}},
    # ...and the Advisor, which decides every light since 2026-11-02 (the owner: no hard-coded rules) - on the standard model
    {'id': 'work', 'when': {'job': ['draft', 'general', 'coding', 'quick_work', 'advisor']}, 'use': {'tier': 'standard'}},
    # an answer that could not be read, or one its model said it was unsure of, is asked once of a strong model - only for the jobs
    # that read and write; an agent that can act is never re-run by itself (it may have done half its work), it offers a press
    {'id': 'unsure', 'when': {'job': list(ESCALATES)}, 'use': {'escalate': True}},
    # sensitive data only to an AI whose card is marked for it - off until the owner turns it on, in either mode: a constraint, not a tier
    {'id': 'sensitive', 'when': {'data_class': ['sensitive']}, 'use': {'only': 'flagged'}, 'on': False},
]
WHEN_KEYS = ('job', 'difficulty', 'data_class', 'origin', 'person')


def rules(store) -> list:
    """The rules in the order they are tried: the owner's saved list (ai_route_rules), then any default it does not hold yet - a
    default the owner switched off stays off, and one added in a later release arrives as shipped."""
    import json
    try: saved = json.loads(str(store.get_setting('ai_route_rules') or '').strip() or '[]')
    except ValueError: saved = []
    saved = [r for r in saved if isinstance(r, dict) and r.get('id') and isinstance(r.get('when'), dict) and isinstance(r.get('use'), dict)]
    # ...a job a later release retired leaves the rules that named it (the box's suggestions, 2026-12-04), so his list saves again
    saved = [{**r, 'when': {**r['when'], 'job': [j for j in r['when']['job'] if j in JOBS]}} if r['when'].get('job') else r for r in saved]
    have = {r['id'] for r in saved}
    out = [*saved, *({**d, 'by': 'default'} for d in DEFAULT_RULES if d['id'] not in have)]
    return [{**r, 'on': r.get('on', True) is not False, 'by': r.get('by') or 'owner'} for r in out]


def save_rules(store, rs: list, actor: str = 'owner') -> list:
    "The owner's list, checked: known conditions and uses only - a rule nothing could ever match is refused, never stored."
    import json
    clean = []
    for r in rs or []:
        when, use = dict(r.get('when') or {}), dict(r.get('use') or {})
        if set(when) - set(WHEN_KEYS): raise ValueError(f"a rule can only match on {', '.join(WHEN_KEYS)}")
        if any(j not in JOBS for j in when.get('job') or []): raise ValueError('a rule names a job the router does not know')
        if 'tier' in use and use['tier'] not in TIERS: raise ValueError(f"a rule's tier is one of {', '.join(TIERS)}")
        if not set(use) & {'tier', 'escalate', 'only'}: raise ValueError('a rule must say what it does')
        clean.append({'id': str(r.get('id') or f'r{len(clean) + 1}')[:40], 'when': {k: [str(x) for x in v] for k, v in when.items() if v},
                      'use': use, 'on': r.get('on', True) is not False, 'by': r.get('by') or 'owner'})
    if len({r['id'] for r in clean}) < len(clean): raise ValueError('two rules share one name')
    store.set_setting('ai_route_rules', json.dumps(clean), actor)
    return rules(store)


def _people(store, task) -> set:
    """Who the task is with, as the people model keys them - the person seam: `people.keys_of_task(store, task) -> [key]`, which the
    memory redesign provides. Only the owner writes a person rule (none ships). With no people model in this build, or one that
    fails, there is nobody to match, so a person rule matches nothing rather than guessing at a name."""
    try: from . import people
    except ImportError: return set()
    f = getattr(people, 'keys_of_task', None)
    try: return set(f(store, task)) if f and task else set()
    except Exception: return set()


def facts(store, job: str, task=None) -> dict:
    """What a rule may match on: the job and the task's judgements - an unjudged task reads as ordinary, and as STANDARD: its agent starts on
    the standard AI and sets the level it reads (agenttools set_level), from its next turn on; a hard moment before that is ask_stronger's
    (the owner, 2026-12-04, picking standard over hard once ask_stronger was named - no triage call before a start)."""
    j, o = judged(store, task) if task else {}, ''
    if task:
        from . import origin
        try: o = origin.of_task(store, task['TaskId'])[0]
        except Exception: o = ''
    return {'job': job, 'difficulty': j.get('difficulty') or 'standard', 'data_class': j.get('data_class') or 'ordinary', 'origin': o,
            'person': _people(store, task)}


def matches(rule: dict, f: dict) -> bool:
    for k, want in (rule.get('when') or {}).items():
        got = f.get(k)
        if not (set(want) & got if isinstance(got, set) else got in want): return False
    return True


def _first(store, f: dict, use: str):
    return next((r for r in rules(store) if r['on'] and use in r['use'] and matches(r, f)), None)


# ── an AI per level (the owner, 2026-11-06: Auto choosing between their AIs by triage's difficulty - "not by default but you can
# adjust in settings"). Off until set: each level is the card's AI. Set, quick, normal or hard work runs on the AI named for it,
# when that AI can take the call - otherwise on the card, and the reason says why. Only the agents' work: triage, drafting and the
# Assistant each have a card of their own that already IS the owner's choice of AI for that job, and coding takes only a CLI. The Advisor's
# look (NORMAL) is general work's normal level too.
LEVEL_KEY = 'ai_route_brain_by_level'
LEVEL_OF = {'light': 'quick', 'standard': 'normal', 'strong': 'hard'}
LEVEL_JOBS = ('general', 'quick_work', 'coding', *NORMAL)


def model_id(m) -> str:
    """A model as its id: the picker once saved a brain's whole {id, label} as text ("{'id': 'gpt-6.2-sol', ...}") - read either way."""
    if isinstance(m, dict): return str(m.get('id') or '').strip()
    s = str(m or '').strip()
    if s.startswith('{'):
        import ast
        try: return model_id(ast.literal_eval(s))
        except (ValueError, SyntaxError): return ''
    return s


def _levels(store) -> dict:
    "{level: {pick, model, backups}} as saved - a level may hold backups with its AI left on Default."
    import json
    try: d = json.loads(str(store.get_setting(LEVEL_KEY) or '').strip() or '{}')
    except ValueError: d = {}
    return {l: {'pick': str(v.get('pick') or '').strip(), 'model': model_id(v.get('model')),
                'backups': [str(x).strip() for x in v.get('backups') or [] if str(x).strip()] if isinstance(v.get('backups'), list) else []}
            for l, v in (d if isinstance(d, dict) else {}).items() if l in LEVEL_OF.values() and isinstance(v, dict)}


def by_level(store) -> dict:
    "{level: {pick, model}} for each level the owner set an AI for - blank (the default) is none."
    return {l: {'pick': v['pick'], 'model': v['model']} for l, v in _levels(store).items() if v['pick']}


def save_by_level(store, d: dict, actor: str = 'owner') -> dict:
    """The owner's choice, checked: a level is quick, normal or hard, its AI and each of its backups a `cli:` or `connector:` pick; a blank
    pick is the card's, and a level with neither is not kept."""
    import json
    clean = {}
    for l, v in (d or {}).items():
        if l not in LEVEL_OF.values(): raise ValueError('a level is quick, normal or hard')
        p = str((v or {}).get('pick') or '').strip()
        bs = list(dict.fromkeys(str(x).strip() for x in (v or {}).get('backups') or [] if str(x).strip()))
        if not p and not bs: continue
        if not all(x.startswith(('cli:', 'connector:')) for x in [p, *bs] if x): raise ValueError("a level's AI and its backups are connected CLIs or AI cards")
        clean[l] = {'pick': p, 'model': model_id(v.get('model')) if p else '', **({'backups': bs} if bs else {})}
    store.set_setting(LEVEL_KEY, json.dumps(clean) if clean else '', actor)
    return by_level(store)


def _level(store, job: str, tier: str, want_pick, want_model, hands, only) -> tuple:
    """((pick, model), '') when the owner's AI for this tier's level takes this call; (None, '; why not') when one is set and cannot;
    (None, '') when none is set or the caller named another AI or model - an explicit pick always wins."""
    s = by_level(store).get(LEVEL_OF.get(tier)) if job in LEVEL_JOBS else None
    if not s or (want_pick is not None and want_pick != s['pick']): return None, ''
    to, m = s['pick'], s['model']
    run = _coder(store, to) if job == 'coding' else to
    # ...a general session started on the level's AI carries that AI's own model back each turn (general._selected): still the level's
    if want_model and want_model != m:
        from . import general
        if job != 'general' or want_model != general._selected(store, pick=to)[2]: return None, ''
    # ...a CLI not connected or not installed here is no level's; an AI that is OFF now still names the level - choose moves the call to the next
    # ready AI and says so (off)
    from . import agents, general
    cli = to.startswith('cli:')
    no = (('is not connected' if cli and not any(o['pick'] == to for o in general.provider_options(store)) else '')
          or ('is not installed here' if cli and not agents.runs_here(dict(agents.connection_brains(store)).get(to[4:])) else '')
          or ('has no shell, and this work needs a CLI' if not hands(run) else '')
          or ('is not marked to read sensitive data' if only and not may_read_sensitive(store, to) else ''))
    if no and subscription(store, to) and hands(run) and not only:
        return (run, m), ''
    if no: return None, f"; {LEVEL_OF[tier]} work is set to {_said(store, to)} in AI routing, but it {no}, so its card"
    return (run, m), ''


def _coder(store, p: str) -> str:
    "The CLI pick that does coding work on `p`: itself, an AI card's harness CLI where one runs here (harness.ready), else '' - no shell."
    from . import harness
    return p if p.startswith('cli:') else harness.ready(store, p)


def choose(store, job: str, task=None, want_pick=None, want_model=None, gear=None, difficulty: str = None) -> Route:
    """The brain for one call of `job`. An explicit pick or model (`want_*`: the owner's picker, a saved session, a
    report's own brain, a workflow's model) always wins. `task` is the task dict or id the call is about, if any.
    `difficulty`: the judgement to answer for where no task carries one - Settings' "right now" rows (now).

    In Auto mode the rules pick the TIER - light, standard or strong - on the brain the cards (or an explicit pick) name. An
    explicit model is never overridden, the Assistant keeps its own model, and the guide chat keeps its quick gear."""
    if job not in JOBS: raise ValueError(f'unknown AI job {job!r} - one of {", ".join(JOBS)}')
    if task is not None and not isinstance(task, dict): task = store.get_task(int(task)) if str(task).isdigit() else None
    pick, model, g, chain = _fixed(store, job, task, want_pick, want_model, gear)
    if subscription(store, pick): pick = pick.split(',', 1)[0]
    j = judged(store, task) if task else {}
    from . import agents
    from .general import is_dock, chosen_model, his_ai
    # ...and an agent's model is chosen only when the owner picked it: its brain's own default, carried by a caller, is no choice
    if want_model and job in LEVEL_JOBS and not chosen_model(store, pick, want_model, (task or {}).get('TaskId')): want_model = None
    his = bool(want_model and task) and his_ai(store, task['TaskId']) == (pick, want_model)        # ...his pick of both: no tier runs another model
    chosen = want_pick is not None or bool(want_model)
    rule, tier = ('you chose it' if chosen else 'fixed'), 'fixed'
    # WORK THAT NEEDS HANDS stays on a CLI: coding, and a general task with a browser - an API backup got the browser brief and no
    # shell, and the task stayed on it with the page still in the pane (the owner's computer-use walk, 2026-10-25)
    from . import browserview
    browser = job == 'general' and browserview.wanted(task)
    hands = lambda p: (job != 'coding' and not browser) or str(p or '').startswith('cli:')
    f = facts(store, job, task) if pick and (task or mode(store) == 'auto') else {}
    if f and difficulty: f['difficulty'] = difficulty
    # FIRST, THE DATA (a hard constraint, failing closed - in either mode, once the owner turns its rule on): over an explicit pick too
    only, held = (_first(store, f, 'only') if task and f else None), ''
    if only:
        ok = [p for p in [pick, *chain] if p and may_read_sensitive(store, p)]
        if not ok: pick, chain, held, rule, tier = '', [], NO_SENSITIVE, only['id'], 'held'
        elif ok[0] != pick: held, model = f"; only an AI marked for sensitive data may read it (rule {only['id']})", ''
        if ok: pick, chain = ok[0], ok[1:]
    if not pick: why = f"{held or agents.NO_AI}, so {JOB_WORDS[job]} waits"
    else: why = f"{JOB_WORDS[job]} on {_said(store, pick)}{f', {model}' if model else ''}, {'as picked for it' if chosen else 'as its card says'}{held}"
    lvl = ''
    if pick and mode(store) == 'auto' and not his and not (job == 'general' and is_dock(task)):
        r = _first(store, f, 'tier')
        # ...the backups are the ones he set for the level the rules give this work
        if r and (to_lv := LEVEL_OF.get(r['use']['tier'])) != (was := GEAR_LEVEL.get(g)):
            old, new = _fall(store, job, pick, was), _fall(store, job, pick, to_lv)
            kept = [c for c in chain if c not in old]
            chain = kept + [c for c in new if c not in kept and (not only or may_read_sensitive(store, c))]
        lv, miss = _level(store, job, r['use']['tier'], want_pick, want_model, hands, only) if r else (None, '')
        # A configured level may choose the initial provider. _level respects an explicit session pick.
        hard = f" judged {f['difficulty']}" if r and 'difficulty' in r['when'] else ''
        if lv:
            # THE OWNER'S AI FOR THIS LEVEL: the tier is the rules', the AI the owner's - the card's AI next behind it, then its backups
            (to, m), tier, rule, said = lv, r['use']['tier'], r['id'], ''
            if to != pick: chain, pick = [pick, *chain], to
            lvl = LEVEL_OF[tier]
            if tier == 'strong' and not cap_left(store): tier, said = 'standard', f"; today's {cap(store)} strong calls are spent, so standard"
            # ...an AI that is off has no say in the tier: the one standing in runs the level on its own (below)
            elif tier == 'strong' and not m and not off(store, pick, want_pick is None) and not strong_of(store, pick) and not lift(store, pick, 'strong'):
                tier, said = 'standard', '; it has no strong model, so standard'
            g, model = GEAR_OF[tier], m or (strong_of(store, pick) if tier == 'strong' else '') or (lift(store, pick, tier, agent=job in LEVEL_JOBS) if tier in LIFT else '')
            why = f"{JOB_WORDS[job]}{hard}: {lvl} work -> {_said(store, pick)}{f', {spell(model)}' if model else ''} as set in AI routing (rule {rule}){said}{held}"
        elif r and not want_model:
            tier, rule, said = r['use']['tier'], r['id'], ''
            if tier == 'strong':
                # a strong model first - the brain's own, else the first backup's, as before - then the brain's one model at high
                # effort, else a backup's; for coding only ever a CLI's. A brain picked explicitly is kept: with neither it does the
                # work at standard
                ok = lambda p: bool(strong_of(store, p)) and hands(p)
                up = lambda p: bool(lift(store, p, 'strong', model if p == pick else '')) and hands(p)
                to = (pick if ok(pick) or (want_pick is not None and up(pick)) else '' if want_pick is not None else
                      next((c for c in chain if c and ok(c)), '') or (pick if up(pick) else next((c for c in chain if c and up(c)), '')))
                if not to: tier, said = 'standard', f"; {'it has no' if want_pick is not None else 'no brain here has a'} strong model, so standard"
                elif to != pick: said, chain, pick, model = f'; {_said(store, pick)} has no strong model', [pick, *chain], to, ''
            if tier == 'strong' and not cap_left(store): tier, said = 'standard', f"; today's {cap(store)} strong calls are spent, so standard"
            # the card's model IS the standard tier; strong runs the brain's strong gear and light its quick one - or, on a brain with
            # one model, that model at high or low effort
            g, model = GEAR_OF[tier], (model if tier == 'standard' else
                                       (strong_of(store, pick) if tier == 'strong' else '') or lift(store, pick, tier, model, agent=job in LEVEL_JOBS))
            # ...but TRIAGE ON A CLI THINKS AS IT WILL (the owner, 2026-11-20: "I don't care about triage speed" - accuracy over speed)
            if job == 'triage' and pick.startswith('cli:'): model = model.split('@')[0]
            why = f"{JOB_WORDS[job]}{hard} -> {tier} on {_said(store, pick)}{f', {spell(model)}' if model else ''} (rule {rule}){said}{held}"
        why += miss
    # AN AI THAT IS OFF NOW TAKES NO CALL (the owner, 2026-11-24: "I shut off access to HIPAA on my machine and the agent levels did not work ...
    # It should switch back to whatever else is connected"): its card switched off, signed out, its budget spent, out of reach, resting on its
    # limit (off) - the owner's backups take it, then any other connected AI that is ready, ON ITS OWN MODEL: the other's model id means nothing
    # to it. Asked again each call, so the AI takes its work back once it is on. Auto mode; the cards stand in Fixed
    moved = ''
    # ...one picked outright is moved only when it cannot run at all: a failed test is no proof, and its answer clears the mark
    if pick and mode(store) == 'auto' and (no := off(store, pick, tested=want_pick is None)):
        rest = handed(store, [pick, *chain, *(o for o in others(store) if o not in chain)])[1:]
        ready = {f'cli:{k}' for k in agents.ready_brains(store)}       # ...a CLI that stands in starts here
        to = next((c for c in rest if c and c != pick and hands(c) and not off(store, c) and (not c.startswith('cli:') or c in ready)
                   and (not only or may_read_sensitive(store, c))), '')
        if to:
            why += f"; running on {_said(store, to)} - {_said(store, pick)} {no}"
            chain, moved, pick, lvl = rest, pick, to, ''
            model = lift(store, to, tier, agent=job in LEVEL_JOBS) if tier in LIFT else ''
            if tier == 'strong' and not strong_of(store, pick) and not model: tier, g = 'standard', GEAR_OF['standard']
        elif subscription(store, pick): why += f"; {_said(store, pick)} {no}. Retry or choose another AI"
    up = ''
    if pick and mode(store) == 'auto' and tier != 'strong' and job in ESCALATES and _first(store, f, 'escalate'): up = 'strong'
    if browser and str(pick).startswith('cli:'): chain = [c for c in chain if hands(c)]      # its failover too: no brain without a shell
    # ...and THE MODEL IS ONE THIS BRAIN RUNS (aidefaults.fits): else its own, at the effort the tier asked for
    from .aidefaults import fits
    from .climodels import split_pick
    if model and not fits(store, model, pick):
        why, e = why + f"; {split_pick(model)[0]} is not a model {_said(store, pick)} runs, so its own", split_pick(model)[1]
        model = f'@{e}' if e else ''
    chain = handed(store, [pick, *(c for c in chain if c != pick)])[1:]
    return Route(job, tier, pick, model, g, [c for c in chain if c and c not in (pick, moved)], rule, why[0].upper() + why[1:],
                 (j or {}).get('difficulty', ''), (j or {}).get('data_class', ''), up, lvl, moved)


def level_pick(store, job: str, task) -> tuple | None:
    """(pick, model, off) of the owner's AI for this task's level when it would run `job` now (choose) - or of the AI that stands in for `off`, one
    that is off - else None: what a new session opens on."""
    r = choose(store, job, task)
    return (r.pick, r.model, r.off or '') if r.level or r.off else None


def others(store) -> list:
    "Every connected AI, in the pickers' order - what a call falls to after the owner's own backups when its AI is off. Never a gateway no job names."
    from . import general
    return [o['pick'] for o in general.provider_options(store) if not general._unset_gateway(store, o['pick'])]


UNREACHED, UNREACHED_REST, SPENT_WHY = "couldn't be reached", 300, 'has spent its budget'


def off(store, pick: str, tested: bool = True) -> str:
    """WHY `pick` CANNOT TAKE A CALL NOW, said after its name - its card switched off, gone or without a key, a CLI that (`tested`) failed its last
    test - signed out - its budget spent, out of reach, resting on its usage limit - '' when it can. ONE reading for the router and a session."""
    if not pick or pick == 'demo': return ''
    if pick.startswith('connector:'):
        from .llm import pick_card
        c = pick_card(store, pick)           # by id or by type, as the brain is built (llm._build_llm)
        if not c: return 'is not connected'
        if not c.get('Active'): return 'is off'
        if not c.get('HasSecret') and c.get('Type') != 'ollama': return 'has no key'
    from . import agents
    if tested and pick.startswith('cli:') and agents.cli_tests(store).get(pick[4:]) is False: return 'failed its last test'
    t = cooldowns(store).get(pick)
    if not t: return ''
    e = _spent_map(store).get(pick)
    return (e.get('why') or SPENT_WHY) if isinstance(e, dict) else SPENT_WHY if e else f'is limited until {clock(t)}'


def down(store, pick: str, tested: bool = True) -> str:
    "`off`, where the router moves work off an AI that is off (Auto) - '' in Fixed, where the cards stand."
    return off(store, pick, tested) if mode(store) == 'auto' else ''


def ran_pick(store, tid: int, tr=None, saved=None) -> tuple:
    """(the pick that ran task `tid`'s last session, whether it is its saved session's): a general session saves its pick (store.save_session),
    a pty session's transcript names its CLI - the newer of the two ran last. ('', False) for none."""
    saved = store.saved_session(tid) or {} if saved is None else saved
    tr = store.last_transcript(tid) if tr is None else tr
    pick, when = str(saved.get('Pick') or ''), str(saved.get('UpdatedAt') or '')
    if pick and (not tr or when >= str(tr['CreatedAt'] or '')): return pick, True
    return (f"cli:{tr['Brain']}", False) if tr and tr['Brain'] else ('', False)


def stands_in(store, task) -> str:
    """'Running on Claude Code - HIPAA AI is off' while this task's agent works on an AI standing in for one that is off - its live session's, else
    what its next start would open on (choose) - else '': what the AI pill at the task's head says."""
    from . import general
    t = task if isinstance(task, dict) else store.get_task(int(task)) if str(task or '').isdigit() else None
    if not t: return ''
    s = general.session_for(t['TaskId'])
    # ...and only where an AI does stand in: "Running on no AI" said a thing ran that nothing ran, and nothing to do about it (the owner, 2026-11-25)
    if s and s.pick and (back := getattr(s, 'stood_for', '')) and (no := down(store, back)): return f'Running on {_said(store, s.pick)} - {_said(store, back)} {no}'
    r = None if s else choose(store, 'general', t)
    return f'Running on {_said(store, r.pick)} - {_said(store, r.off)} {off(store, r.off)}' if r and r.off and r.pick else ''


def for_session(store, task, brain: str = None) -> tuple:
    """(brain, model) a coding pane opens on. Fixed mode, or no rule asking for more: (brain, None) - exactly today's choice. In
    Auto, hard work opens on a CLI's strong gear, and the route is logged; a coding pane never lands on an API connector."""
    if mode(store) != 'auto': return brain, None
    r = choose(store, 'coding', task, want_pick=f'cli:{brain}' if brain else None)
    log(store, r, (task or {}).get('TaskId') if isinstance(task, dict) else task)
    # ...and on the CLI the owner set for this level in AI routing (by_level): its model, else its strong gear on hard work
    if (r.level or r.off) and r.pick.startswith('cli:'): return r.pick[4:], r.model or (strong_of(store, r.pick) if r.gear == 'strong' else '') or None
    if r.gear != 'strong' or not r.pick.startswith('cli:'): return brain, None
    return r.pick[4:], strong_of(store, r.pick) or r.model or None


def _stepped_already(store, task_id, job: str) -> bool:
    if not str(task_id or '').isdigit(): return False
    return any(x.get('EscalatedFrom') and x.get('Job') == job for x in store.brain_routes(int(task_id), limit=200))


def step_up(store, r: 'Route', rid, task_id, why: str, build):
    """The strong brain for one more try at a one-shot answer that came back `why` ('unreadable' | 'unsure'), or None. Once per
    item per job; never past the day's cap; the brain's own strong gear first, else the first backup with one. The try is logged
    with EscalatedFrom, and the first route is marked 'escalated'. `build(pick, model)` makes the brain on its strong model."""
    if not r.escalate or _stepped_already(store, task_id, r.job): return None
    if not cap_left(store): return None
    to = next((p for p in [r.pick, *r.chain] if p and strong_of(store, p)), '')
    if not to: return None
    try: brain = build(to, strong_of(store, to))
    except Exception as e:                            # a stranger's task its strong brain refuses stays as the first answer had it
        logger.debug(f'brainroute: no step up for {r.job} - {e}'); return None
    if brain is None: return None
    said = f"{JOB_WORDS[r.job]} came back {why} on {_said(store, r.pick)}, so it was asked once of {_said(store, to)}'s strong model"
    up = Route(r.job, 'strong', to, strong_of(store, to), 'strong', [], 'unsure', said[0].upper() + said[1:], r.difficulty, r.data_class)
    rid2 = log(store, up, task_id, escalated_from=rid); outcome(store, rid, 'escalated')
    from . import aiusage
    return aiusage.metered(store, rid2, brain)


# ── health and the day's cap (Auto mode) ─────────────────────────────────────────────────────────────────────────────────────
# A CLI refused on its usage allowance says when it comes back; until then the router hands its calls to the next brain instead
# of to one that will refuse again. Kept in a setting, not a module global: the poller and the server are separate processes.
COOL_KEY, CAP_KEY = 'ai_route_cooldown', 'ai_route_strong_cap'


def cooldowns(store, now: datetime = None) -> dict:
    "{pick: until} for every brain still resting - a reset already past is dropped."
    import json
    try: d = json.loads(str(store.get_setting(COOL_KEY) or '').strip() or '{}')
    except ValueError: d = {}
    now = now or datetime.now()
    out = {}
    for p, u in (d.items() if isinstance(d, dict) else ()):
        try: t = datetime.fromisoformat(str(u))
        except ValueError: continue
        if t > now: out[p] = t
    return out


def cool(store, pick: str, until: datetime) -> None:
    "Rest `pick` until `until` (the CLI's own reset time). Never longer than a week: a misread stamp must not shelve a brain for good."
    import json
    if not pick or not until: return
    until = min(until, datetime.now() + timedelta(days=7))
    d = {p: t.isoformat(sep=' ', timespec='minutes') for p, t in cooldowns(store).items()}
    d[pick] = until.isoformat(sep=' ', timespec='minutes')
    try: store.set_setting(COOL_KEY, json.dumps(d), 'router')
    except Exception as e: logger.debug(f'brainroute: could not rest {pick} - {e}')


SPENT_KEY = 'ai_route_spent'      # {pick: the line to say} for an AI card resting on a spent budget (llm.BudgetSpent)


def _spent_map(store) -> dict:
    import json
    try: d = json.loads(str(store.get_setting(SPENT_KEY) or '').strip() or '{}')
    except ValueError: d = {}
    return d if isinstance(d, dict) else {}


def spend(store, pick: str, line: str, until: datetime, why: str = SPENT_WHY) -> None:
    "Rest `pick` until `until` - on its spent budget, or `why` (out of reach) - and keep the line it is said in."
    import json
    if not pick: return
    cool(store, pick, until)
    try: store.set_setting(SPENT_KEY, json.dumps({**_spent_map(store), pick: {'line': str(line)[:300], 'why': why}}), 'router')
    except Exception as e: logger.debug(f'brainroute: could not note {pick} spent - {e}')


def spent(store, pick: str) -> str:
    "The spent-budget line while `pick` still rests on it, else '' - a rest that ran out is asked again."
    e = _spent_map(store).get(pick) if pick else None
    if isinstance(e, dict): e = e.get('line') if e.get('why', SPENT_WHY) == SPENT_WHY else None
    return str(e) if e and pick in cooldowns(store) else ''


def unspend(store, pick: str) -> None:
    "It answered: whatever rest it was on is over."
    import json
    d = _spent_map(store)
    if pick not in d: return
    d.pop(pick)
    try: store.set_setting(SPENT_KEY, json.dumps(d), 'router')
    except Exception as e: logger.debug(f'brainroute: could not clear {pick} spent - {e}')


# ANOTHER MODEL ANSWERED (llm.fell_back): kept per card as an EPISODE - written when it starts, cleared when the model asked for answers
# again - so the card, the bell and the task say it from one record, and a call that changes nothing writes nothing
FELL_KEY = 'ai_route_fell_back'   # {pick: {'asked', 'answered', 'from'}} while a card's calls are answered by another model


def fell_back(store) -> dict:
    import json
    try: d = json.loads(str(store.get_setting(FELL_KEY) or '').strip() or '{}')
    except ValueError: d = {}
    return d if isinstance(d, dict) else {}


def heard(store, pick: str, box: dict) -> None:
    "What answered `pick`'s call (llm.hearing): a fallback opens its episode, the model asked for answering closes it; nothing new, no write."
    import json
    if not (pick and box and box.get('answered')): return
    d = fell_back(store)
    was, fell = d.get(pick), bool(box.get('fell'))
    if fell and was and (was.get('asked'), was.get('answered')) == (box.get('asked'), box.get('answered')): return
    if not fell and not was: return
    if fell: d[pick] = {'asked': box['asked'], 'answered': box['answered'], 'from': (was or {}).get('from') or datetime.now().isoformat(sep=' ', timespec='seconds')}
    else: d.pop(pick)
    try: store.set_setting(FELL_KEY, json.dumps(d), 'router')
    except Exception as e: logger.debug(f'brainroute: could not note what answered {pick} - {e}')
    if fell: logger.info(f"brainroute: {pick} asked for {box['asked']} and was answered by {box['answered']} - the gateway fell back")


def fell_line(store, pick: str) -> str:
    "The fallback line while `pick`'s calls are answered by another model, else ''."
    from .llm import fallback_line
    e = fell_back(store).get(pick)
    return fallback_line(e['asked'], e['answered']) if e else ''


def cap(store):
    "The owner's limit on strong calls a day, or None (blank, the default: no cap)."
    v = str(store.get_setting(CAP_KEY) or '').strip()
    return int(v) if v.isdigit() else None


# A DAY'S CEILING FOR WHAT NOBODY ASKED FOR, WHERE HE SET ONE (the owner, 2026-11-10: "client claims he barely used it. are we leaking tokens?"):
# past the number he set under Settings → Today, agents do not start or wake by themselves and the clocks' passes wait for tomorrow; the bell
# says why while it holds (problems.collect). What he asks for still runs. None set (0, the default): no ceiling - work never stops for a
# number he did not choose (core-strip, 2026-12-10); what a task may spend is his spend limit (presspolicy.over)
AUTO_CAP_KEY, AUTO_CAP = 'auto_ai_daily_calls', 0


def calls_today(store, now: datetime = None) -> int:
    r = store._one('SELECT SUM(COALESCE(Calls, 1)) n FROM brainroute WHERE At>=?', ((now or datetime.now()).strftime('%Y-%m-%d'),)) or {}
    return int(r.get('n') or 0)


CEILING_HEAD = "today's AI calls reached"           # how the ceiling's sentence begins: a held task's box knows it by it (ingest.gated)
def auto_held(store, now: datetime = None) -> str:
    "Why what starts by itself waits today - '' while today's AI calls are under the owner's ceiling (`auto_ai_daily_calls`)."
    v = str(store.get_setting(AUTO_CAP_KEY) or '').strip()
    n = int(v) if v.isdigit() else AUTO_CAP
    if not n or (done := calls_today(store, now)) < n: return ''
    return (f"{CEILING_HEAD} {done:,} (the daily limit for work nobody asked for is {n:,}), so agents do not start or wake by "
            "themselves until tomorrow - what you ask for still runs, and the limit is in Settings, under Today")


def strong_today(store, now: datetime = None) -> int:
    return store.count_brain_routes(since=(now or datetime.now()).strftime('%Y-%m-%d'), tier='strong')


def cap_left(store) -> bool:
    "Whether a strong call is still allowed today. Blank cap (the default) is no cap."
    n = cap(store)
    return n is None or strong_today(store) < n


# ── what Settings shows: the mode line, the rules as sentences, the cap line, the recent routes ───────────────────────────────
PLURAL = {'triage': 'triage', 'draft': 'redrafts', 'summary': 'summaries', 'advisor': 'the Advisor', 'memory': 'memory', 'rank': 'ranking',
          'assistant': ASSISTANT, 'general': 'general work', 'coding': 'coding', 'quick_work': 'quick general work', 'judge': 'judgements', 'report': 'reports'}
USE_WORDS = {'light': 'the quick model', 'standard': "the card's own model", 'strong': 'the strong model'}


def _and(xs) -> str:
    xs = [str(x) for x in xs if x]
    return '' if not xs else xs[0] if len(xs) == 1 else f"{', '.join(xs[:-1])} and {xs[-1]}"


def sentence(r: dict) -> str:
    """A rule as the owner reads it - "Hard drafts, general work and coding -> the strong model" - built from its values, so the
    sentence can never say something the rule does not do."""
    w, u = r.get('when') or {}, r.get('use') or {}
    ds = [{'standard': 'normal'}.get(d, d) for d in w.get('difficulty') or []]
    # a job word that already names the difficulty ("quick general work") loses it under that difficulty, and a repeat goes: never
    # "Quick general work and quick general work"
    js = [PLURAL.get(j, j) for j in w.get('job') or []]
    js = [next((x[len(d) + 1:] for d in ds if x.startswith(d + ' ')), x) for x in js]
    jobs = _and(dict.fromkeys(js)) or 'every job'
    who = ' '.join(x for x in (_and(ds), jobs) if x)
    if w.get('data_class'): who += f" carrying {_and(w['data_class'])} data"
    if w.get('origin'): who += f" written by {_and('a stranger' if o == 'stranger' else 'you' if o == 'owner' else 'people you trust' for o in w['origin'])}"
    if w.get('person'): who += f" with {_and(w['person'])}"
    if u.get('escalate'): s = f'Unreadable or unsure answers from {who} -> ask the strong model once'
    elif u.get('only'): s = f'{who} -> only an AI whose card says it may read sensitive data'
    else: s = f"{who} -> {USE_WORDS.get(u.get('tier'), u.get('tier'))}"
    return s[0].upper() + s[1:]


def _card_model(store, pick: str) -> str:
    "What an AI card runs when nothing asks for more: its model box, its deployment, else the provider's default."
    from . import llm
    cid = pick[10:] if pick.startswith('connector:') else ''
    c = connector(store, int(cid)) if cid.isdigit() else None
    t = (c or {}).get('Type') or ''
    return (spell(_own(store, pick, 'model')) or _own(store, pick, 'deployment') or spell(llm.level_default(t, served=llm.served(_cfg(c))))
            or 'no model chosen - pick one it lists on its card under Connections')


def _base(store, p: str, cfg) -> str:
    """The model brain `p` runs when nothing asks for more, BY NAME where the app knows it (the owner, 2026-11-11: "settings are not
    clear" over "same model" and "its own model"): the model on its connection or card, else the one its CLI is set to in its own
    config (climodels), else the provider's default - 'its default model' only when nothing here names one."""
    if not p.startswith('cli:'): return _card_model(store, p)
    from . import climodels
    return (spell(_own(store, p, 'model', cfg)) or str((climodels.catalog(_cli(store, p, cfg)).get('current') or {}).get('model') or '')
            or 'its default model')


def _words(store, p: str, cfg) -> dict:
    "{quick, normal, hard} - the model each level runs on brain `p`, named: 'x-swift', 'x-core, low effort'."
    from .llm import LIGHT_DEFAULT
    base = _base(store, p, cfg)
    name = base.split(', ')[0]
    at = lambda tier: f'{name}, {LIFT[tier]} effort' if lift(store, p, tier, cfg=cfg, agent=True) else base
    dflt = LIGHT_DEFAULT.get(_cli(store, p, cfg), '') if p.startswith('cli:') else ''
    # ...an AI card's quick AGENT work is its own model thinking less (lift's `agent`): its light box is the one-shot jobs'
    own = _own(store, p, 'light_model', cfg) if p.startswith('cli:') or not _own(store, p, 'model', cfg) else ''
    quick = (spell(own) or (f'{name}, {dflt[7:]} effort' if dflt.startswith('effort:') else dflt)
             or at('light'))
    return {'quick': quick, 'normal': base, 'hard': spell(strong_of(store, p, cfg)) or at('strong')}


def levels(store, cfg=None) -> list:
    """What quick, normal and hard work runs on, per brain doing a job here - [{pick, brain, quick, normal, hard}], each a model by
    name, in the words Settings shows. Read off the same gears `choose` and llm.make_cli_llm run. A level the owner gave an AI of
    its own (by_level) says that AI for the agents' work on it: all of it on a brain that only runs agents."""
    from . import config
    cfg = config.load() if cfg is None else cfg
    by = {j: _fixed(store, j)[0] for j in ('triage', 'general', 'coding')}
    picks = list(dict.fromkeys(p for p in by.values() if p and p != 'demo'))
    reads, sets = {by['triage']}, by_level(store)
    out = []
    for p in picks:
        w = _words(store, p, cfg)
        for l, v in sets.items():
            if not p.startswith('cli:') and by['general'] != p: continue      # an API card runs no coding, so only its general work moves
            if v['pick'] == p and not v['model']: continue                  # set to this very AI on its own model: nothing moves
            to = f"{_said(store, v['pick'])}, {spell(v['model']) or _words(store, v['pick'], cfg)[l]}"
            w[l] = to if p not in reads else f'{w[l]}; agents: {to}'
        out.append({'pick': p, 'brain': _said(store, p), **w})
    return out


def brains(store, cfg=None) -> list:
    """The AIs a level may be given - the same list the cards and the general agent's picker offer (general.brain_options) - each
    with `runs`, the model it runs a level on while that level's model box is blank."""
    from . import config, general
    cfg = config.load() if cfg is None else cfg
    return [{'pick': o['pick'], 'label': o.get('label') or _said(store, o['pick']), 'coding': bool(_coder(store, o['pick'])),
             'models': list(o.get('models') or ([o['model']] if o.get('model') else [])), 'runs': _words(store, o['pick'], cfg)}
            for o in general.brain_options(store)]


ASKED_AS = {'light': 'quick', 'standard': 'standard', 'strong': 'hard'}      # a tier, as the difficulty triage would have judged
GEAR_LEVEL = {'light': 'quick', 'main': 'normal', 'strong': 'hard'}


def runs(store, job: str, cfg=None, difficulty: str = None) -> dict:
    """WHAT ONE CALL OF `job` RUNS ON THIS MINUTE, in the page's words: {pick, brain, model, why, route}. It IS `choose` - the one
    answer a card's RUNS line, the "right now" rows and a task's own reason line (why_for_task) all say, so they cannot disagree."""
    from . import config
    cfg = config.load() if cfg is None else cfg
    r = choose(store, job, difficulty=difficulty)
    m = spell(r.model) if r.model and not r.model.startswith('@') else ''
    # no model named for the call: an AI card runs its own - at the router's effort where it asked for one ('@low') - and a CLI its gear's
    # ...and a card's quick jobs, the model picked for sorting mail - while the card still lists it (llm._build_llm swaps it in the same way)
    from .llm import listed
    quick = _own(store, r.pick, 'light_model') if r.gear == 'light' and str(r.pick).startswith('connector:') and not r.model else ''
    if not m and quick and listed(store, int(r.pick[10:]), quick): m = spell(quick)
    elif not m and r.pick and r.pick != 'demo':
        card = r.pick.startswith('connector:') and (r.model or r.gear == 'light')
        m = (f"{_card_model(store, r.pick)}{spell(r.model)[len('its own model'):]}" if card
             else _words(store, r.pick, cfg)[GEAR_LEVEL.get(r.gear, 'normal')])
    return {'pick': r.pick, 'brain': _said(store, r.pick), 'model': m, 'why': r.why, 'route': r}


def now(store, cfg=None) -> list:
    """WHAT EACH LEVEL RUNS ON THIS MINUTE (the owner, 2026-11-11: "it should show light goes to this model etc etc. never change
    from what's in settings"): [{level, pick, brain, model, why}] for quick, normal and hard agent work - `runs`, asked for a
    general task of that difficulty now. `why` is said only where the work is not on the general card's AI at the level asked: an
    AI set for the level, a brain resting until HH:MM, no strong model, the day's strong calls spent, a rule switched off - or
    nothing to run on at all."""
    card, out, sets = _fixed(store, 'general')[0], [], by_level(store) if mode(store) == 'auto' else {}
    for tier in TIERS:
        x = runs(store, 'general', cfg, ASKED_AS[tier]); r = x.pop('route')
        # ...moved off the card's AI or off the level asked - or an AI set for this level that could not take it
        moved = not r.pick or r.pick != card or (r.tier in LEVEL_OF and r.tier != tier) or (LEVEL_OF[tier] in sets and not r.level)
        out.append({**x, 'level': LEVEL_OF[tier], 'why': plain(r) if moved else resting(store, r.pick)})
    return out


def plain(r: 'Route') -> str:
    """THE PLAIN PART OF A ROUTE'S REASON, for a Settings row that already names the level, the AI and the model (decided 2026-11-12: never
    the router's log sentence - "General work judged hard -> strong on Claude Code (rule hard-work); ..."): only what moved it, each clause
    of `why` after its head with the rule ids dropped - or, with none, that the level is set so in AI routing."""
    said = [re.sub(r'\s*\(rule [^)]*\)', '', c).strip() for c in r.why.split('; ')[1:]]
    said = [c for c in said if c]
    if not said: return 'as set in AI routing' if r.level else ''
    # ..."so its card" is the log's shorthand: said in words (a rendered row, 2026-11-12: "... limited until 10:59, so its card")
    s = re.sub(r', so its card$', ", so its card's AI took it", '; '.join(said))
    return s[0].upper() + s[1:]


def resting(store, pick: str) -> str:
    """'Claude Code is limited until 14:05' while `pick` rests on its usage limit, else ''. What a Settings line says beside an AI the
    work is still on though it rests - nothing else was there to take it - so "right now it runs on X" is never said of a resting X
    without its time."""
    t = cooldowns(store).get(pick) if pick else None
    return f"{_said(store, pick)} is limited until {clock(t)}" if t else ''


def default_level(store, cfg=None) -> dict:
    """What a level left on Default runs: {general: {pick, brain, quick, normal, hard}, coding: {...}} - the General agent and Coding
    agent cards' AIs by name with the model each level gets, so a level's picker never says "the card's AI" (the owner, 2026-11-11:
    "what is the cards ai on top?")."""
    from . import config, kinds
    cfg = config.load() if cfg is None else cfg
    one = lambda p: {'pick': p, 'brain': _said(store, p), **(_words(store, p, cfg) if p and p != 'demo' else {})}
    return {j: one(_fixed(store, j)[0]) for j in kinds.AGENT}


def panel(store) -> dict:
    "Everything the router's part of Settings draws, in one read."
    n = cap(store)
    def safe(f, empty, what):
        try: return f(store)
        except Exception as e: logger.debug(f'brainroute: could not read {what} - {e}'); return empty
    return {'mode': mode(store), 'rules': [{**r, 'sentence': sentence(r)} for r in rules(store)], 'cap': '' if n is None else n,
            'used_today': strong_today(store), 'jobs': list(JOBS), 'tiers': list(TIERS), 'difficulties': ['quick', 'standard', 'hard'],
            'warning': coverage_warning(store), 'levels': safe(levels, [], 'what each level runs on'),
            'now': safe(now, [], 'what each level runs on right now'), 'by_level': by_level(store),
            'backups': {l: v['backups'] for l, v in _levels(store).items() if v['backups']},
            'brains': safe(brains, [], 'the AIs a level may run on'), 'default': safe(default_level, {}, 'what a level left on Default runs')}


def set_panel(store, mode_: str = None, rs: list = None, cap_: str = None, actor: str = 'owner', by_level_: dict = None) -> dict:
    if mode_ is not None:
        if mode_ not in ('fixed', 'auto'): raise ValueError('the mode is fixed or auto')
        store.set_setting('ai_route_mode', mode_, actor)
    if rs is not None: save_rules(store, rs, actor)
    if by_level_ is not None: save_by_level(store, by_level_, actor)
    if cap_ is not None:
        c = str(cap_).strip()
        if c and not c.isdigit(): raise ValueError('the cap is a whole number of strong calls a day, or blank for none')
        store.set_setting(CAP_KEY, c, actor)
    return panel(store)


def recent(store, limit: int = 20) -> list:
    "The newest routes, each one line: job, task, tier -> brain and model, and why. Read-only."
    from .store import task_ref
    return [{**x, 'ref': task_ref(x['TaskId']) if x.get('TaskId') else '', 'brain': _said(store, x.get('Pick') or '')}
            for x in store.brain_routes(None, limit=limit)]


def coverage_warning(store) -> str:
    """Triage reads every message BEFORE its data is judged, so once a rule keeps sensitive data to marked AIs, the triage brain has
    to be one of them or it reads what the rule keeps from the rest of the work. Said in Settings; '' while that holds."""
    if not any(r['on'] and 'only' in r['use'] for r in rules(store)): return ''
    t = choose(store, 'triage')
    if not t.pick or may_read_sensitive(store, t.pick): return ''
    return (f"Triage reads every message before it is judged, and {_said(store, t.pick)} is not marked to read sensitive data - "
            'mark it on its card, or sensitive mail is read by an AI your rule keeps from the rest of the work.')


def session_allowed(store, task, chain: list) -> tuple:
    """(chain, why) for a coding pane: only the CLIs that may read this task's data once the owner's data rule is on - none at all
    is ([], the reason), and the pane does not open. Any other task keeps its chain exactly."""
    if not task: return chain, ''
    f = facts(store, 'coding', task)
    if not _first(store, f, 'only'): return chain, ''
    from . import agents
    ok = [c for c in chain if may_read_sensitive(store, f"cli:{c or agents.resolve_brain(store, 'coding', cli_only=True)[4:]}")]
    return (ok, '') if ok else ([], f'{NO_SENSITIVE}, so the coding agent does not start')


def strong_for(store, job: str, task, first: str = None) -> tuple:
    """(pick, model) for "Run again on the strong model": `first` (the brain that ran it) or the job's own brain when it has a strong
    model, else the first backup with one - a coding pane only ever a CLI's - else a one-model CLI at high effort. ('', '') when none."""
    r = choose(store, job, task, want_pick=first or None)
    ok = lambda p: bool(strong_of(store, p) or lift(store, p, 'strong')) and (job != 'coding' or p.startswith('cli:'))
    picks = [p for p in [r.pick, *r.chain] if p]
    to = next((p for p in picks if strong_of(store, p) and ok(p)), '') or next((p for p in picks if ok(p)), '')
    return (to, strong_of(store, to) or lift(store, to, 'strong')) if to else ('', '')
