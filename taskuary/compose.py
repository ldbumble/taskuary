"""Say what you want; get a report configuration back.

The Reports tab is a pipeline builder, and a builder asks you to know things first: which of
twenty-odd executor types your data lives behind, what that executor's config keys are called,
and the query language of whatever is on the other end. That is a fair amount to know before
you are allowed to ask for "the vendor list from Intacct, weekly, flag anything new".

So this turns the sentence into the config. Three things keep it from being a wish machine:

1. It may only choose a type whose CONNECTION IS ACTUALLY SET UP. The catalog is built from
   this install's live connectors, so a model cannot answer "connect to Salesforce" - it can
   only say that nothing here reaches Salesforce.
2. The config keys come from the executors' own docstrings, which document them for humans
   already. One source, so a report type cannot drift from what the composer believes it takes.
3. It is allowed to say it does not know. Questions come back as questions; a guessed WHERE
   clause on a finance report is worse than a five-second ask.

There are two front doors. `compose` writes a WHOLE report from a sentence. `compose_sources`
writes only the source cards - what you need when you are already in the builder with one card
open and cannot remember whether a bill's amount is AMOUNT or TOTALENTERED, or what the
Assistant should be pointed at in the first place. Same fences, same peeking, no title and no
schedule: it fills in the part of the form that requires knowing the system.

Nothing is saved. The composer drafts, /api/reports/preview runs it for real, and the owner
looks at actual rows before anything is scheduled - which is the honest version of "the AI set
it up for you".
"""
import json, re

from loguru import logger
from . import words
from . import shipped

MAX_PEEKS = 3         # schema look-ups per compose: a table, its columns, and one lookup (a location id, say)

# what a config of this type MUST carry to run at all. A composed report with only a title is a
# form the owner has to finish - which is the thing the composer exists to spare them.
REQUIRED = {'agent': ('prompt|skill',), 'intacct': ('object',), 'intacct_fields': ('object',), 'mssql': ('query',), 'database': ('query',), 'sqlite': ('db', 'query'),
            'rest': ('url',), 'local_file': ('path',), 'python_script': ('script|path',), 'winrm': ('script',), 's3_object': ('bucket',), 'cloudwatch_logs': ('log_group',),
            'metric': ('name',), 'amazon_report': ('report_type',), 'amazon_invoice_pdf': ('invoice',),       # metric_check with no name is valid: it checks every one
            # files (files.py). smb_read takes no required path - the card's root IS a folder, and
            # "what is in the share" is a valid report; every write needs to be told where.
            'smb_write': ('path',), 'smb_move': ('path', 'to'),
            'sftp_get': ('path',), 'sftp_put': ('path',), 'sftp_move': ('path', 'to')}

# A source card is not a report: whatever the model says about scheduling, titling or summarising
# belongs to the report around the card, and is dropped rather than written into a card that
# ignores it. A blocklist, not an allowlist - a new executor key must not need editing here.
REPORT_KEYS = ('title', 'ai_prompt', 'ai_brain', 'every_minutes', 'daily_at', 'cron', 'on_startup',
               'deliver', 'alert', 'charts', 'sources', 'watch_sources', 'watch_source_ids')
MAX_SOURCES = 6      # the Assistant reads every one of them on every check; a wall of them is a slow check
NOT_A_SOURCE = ('assistant', 'zoho_monthly_invoices', 'dashboard')  # checks may read data views, never a stateful workflow or a dashboard

# Sage Intacct, as the model needs it spelled out: the executor docstring says what the keys are,
# not how the system thinks. Fields are UPPERCASE ids; readByQuery filters, never SQL; nothing
# aggregates on the server, so "how many per person" is fields + an ai_prompt that counts.
INTACCT_PLAYBOOK = shipped.prompt('compose-intacct')
SCHEMA_ROWS = 300


def _keys_doc(fn) -> str:
    """The executor's own docstring, trimmed to the part that describes its config. Written for
    a person reading the code; it turns out to be exactly what a model needs too."""
    doc = ' '.join((fn.__doc__ or '').split())
    return doc[:400]


def catalog(store) -> list:
    """Every report type this install can actually run, with what it takes and whether its
    connection is ready. A type whose card is missing is still LISTED, marked not-connected, so
    the composer can answer "you would need to connect Datadog first" instead of inventing a
    config that will fail on its first scheduled run."""
    from .reports import REGISTRY, PLANNED, CONNECTION_OF, card_of
    from .trackers import TYPES as TRACKER_WRITES
    conns = {}
    for c in store.list_connectors():
        if c['Type'] not in conns or (c.get('Active') and not conns[c['Type']].get('Active')):
            conns[c['Type']] = c
    out = []
    for t, fn in sorted(REGISTRY.items()):
        if t in PLANNED or t == 'dashboard': continue      # a dashboard is built by its own composer, never a report's source
        if t in TRACKER_WRITES: continue      # a tracker write is a proposal, never a source
        card = card_of(t)
        c = conns.get(card)
        needs = t in CONNECTION_OF
        ready = (not needs) or bool(c and c.get('Active'))
        out.append({'type': t, 'takes': _keys_doc(fn), 'connection': card if needs else None,
                    'ready': ready,
                    'why_not': '' if ready else (f'the {card} connection is switched off'
                                                 if c else f'nothing is connected for {card}')})
    return out


# The same four rules govern both composers, so they are written once. A model that guesses a
# column name produces a report that is wrong forever and never says so.
JUDGEMENT = shipped.prompt('compose-judgement')

# A WATCH is not a report you read: it speaks only when something is wrong, and then triage judges it (the owner, 2026-10-16:
# "if it's always show up then it's just a report fyi, not a optional if this happens, then triage then fix type of thing").
WATCH_RULE = shipped.prompt('compose-watch')

# AN ANSWER HAS A SHAPE (the owner, 2026-10-29: "which repository holds the skill?" was asked as a free-text box beside a list the
# app already has). The model says what kind of answer each question takes, and the builder draws that control; no words are read.
ASK_KINDS = ('text', 'repo', 'schedule', 'choice')
ASK_SHAPE = shipped.prompt('compose-ask-shape')

REPOS_RULE = shipped.prompt('compose-repos')

SYSTEM = shipped.prompt('compose', judgement=JUDGEMENT, watch_rule=WATCH_RULE, repos_rule=REPOS_RULE, ask_shape=ASK_SHAPE)


# A WORKFLOW IS STEPS, and code runs every one it can (flow.py; the owner, 2026-10-18: "maybe we should do the same for
# workflows and it will end up the ai will just make judgements"): the model writes them ONCE, here, with real queries.
# ...and RULES ARE CODE (the owner, 2026-11-10): what is the same on every run is computed, never re-judged by a model each time
FLOW_RULES = shipped.prompt('compose-flow-rules')

WORKFLOW_SYSTEM = shipped.prompt('compose-workflow', ask_shape=ASK_SHAPE, flow_rules=FLOW_RULES)

WORKFLOW_KEYS = {
    'zoho_monthly_invoices': {'type', 'title', 'connector_id', 'customers', 'customer_ids',
                              'every_minutes', 'daily_at', 'cron', 'on_startup'},
    'agent': {'type', 'title', 'skill', 'prompt', 'cwd', 'model', 'effort', 'access', 'uses', 'ask_first', 'done_when', 'browser',
              'flow', 'repair', 'goal', 'keep_open', 'show_result', 'on_mail', 'every_minutes', 'daily_at', 'cron', 'on_startup'},
}


def with_watch(cfg: dict, watch) -> dict:
    """The card a composed config is saved with, written HERE from the model's `watch` and never from a route it wrote: a watch
    shows under Reports when its condition holds and triage judges that same run; anything else is a report to read, and its
    triage line is never (reports.LINE_DEFAULT) - so a model that forgot the key made a report, not a monitor."""
    w = str(watch or '').strip()[:500]
    line = {'how': 'ai', 'when': w}
    return {**{k: v for k, v in cfg.items() if k not in ('route', 'watch', 'triage')},
            'route': {'timeline': line, 'triage': dict(line)} if w else {'triage': {'how': 'never'}}}


def workflow_catalog(store) -> dict:
    """Trusted choices an AI workflow builder may use; credentials never enter its prompt."""
    from . import skills, zoho
    from .connectorcatalog import connected
    zoho_cards = []
    for row in store.list_connectors():
        if row.get('Type') != 'zoho_invoice': continue
        item = {'connector_id': row['ConnectorId'], 'name': row.get('Name') or 'Zoho Invoice',
                'ready': bool(row.get('Active') and row.get('HasSecret')), 'customers': []}
        if item['ready']:
            try: item['customers'] = zoho.customers(zoho.connection(store, row['ConnectorId']))
            except Exception as e: item['error'] = str(e)[:300]
        zoho_cards.append(item)
    return {'zoho_monthly_invoices': zoho_cards,
            'skills': [skills.line(b) for b in skills.offered(store, profile='')],
            # what a workflow may work IN: the signed-in connections (connectorcatalog.connected), by id and name - never their settings
            'connections': [{'id': c['ConnectorId'], 'name': c.get('Name') or c.get('Type'), 'type': c.get('Type')}
                            for c in connected(store, failing=True)],
            # the brain a run works on (workflows.brain) and what it can be asked for - a harder model, more effort
            'brain': _brain(store)}


def _brain(store) -> dict:
    from . import workflows
    try: b = workflows.brain_options(store)
    except Exception as e:
        logger.debug(f'compose: the workflow brain could not be read - {e}'); return {'said': '', 'models': [], 'efforts': []}
    return {'said': b['said'], 'efforts': b['efforts'], 'models': [{'id': m['id'], 'efforts': m['efforts']} for m in b['models']]}


# what the composers answer when they cannot: what to change in the ask, or the place that lifts the block (`fix`: {label, href},
# an app link the row turns into a button - outbound.Fixable). Developer words ("unsupported workflow type: (missing)") are not it.
AGAIN = "I couldn't turn that into {}. Say it another way - what should happen, in which system, and when."
NO_AI = {'error': 'This needs an AI to build it - none is connected yet.', 'fix': {'label': 'Connect an AI', 'href': words.href('ai')}}
ZOHO = {'error': 'Invoicing runs through a connected Zoho Invoice account.', 'fix': {'label': 'Connect Zoho Invoice', 'href': '#connector=zoho_invoice'}}

REPORT_VERDICT = ('That only reads data and tells you about it, so it is a report, not a routine - a routine does something '
                  '(moves data, opens work, drafts what goes out), and every run of one is a task.')


def report_verdict(store, cfg: dict, explain, looked) -> dict:
    """{'verdict': 'report', 'report': <a report draft>, 'explain'} - what the workflow door answers when the ask is a report."""
    cfg = with_watch({k: v for k, v in cfg.items() if k not in ('access', 'flow', 'repair', 'agent', 'uses', 'ask_first', 'done_when')}, cfg.get('watch'))
    ok, why = validate(store, cfg)
    return {'verdict': 'report', 'report': cfg, 'explain': f"{REPORT_VERDICT} {str(explain or '').strip()}".strip()[:700],
            'looked_at': looked, **({} if ok else {'report_error': why})}


def compose_workflow(store, ask: str, llm, answers: dict = None) -> dict:
    """Draft a stateful invoice or AI-agent workflow from a sentence. Nothing is saved."""
    if not llm: return dict(NO_AI)
    if not (ask or '').strip(): return {'error': 'Say what you want the routine to do.'}
    options = workflow_catalog(store)
    # the systems a step may read or write, as the report composer sees them - a step is a report source card (flow.py)
    user = {'request': ask.strip(), 'workflow_options': options, 'catalog': catalog(store),
            **({'answers_to_your_questions': answers} if answers else {})}

    def finish(out, looked):
        # A REPORT, NOT A WORKFLOW (the owner, 2026-10-18): only reading and reporting is the report builder's job - said plainly,
        # with the report drafted from the same reads for one press to open. The model's judgement of the ask, or steps that only read.
        if isinstance(out.get('report'), dict):
            return report_verdict(store, out['report'], out.get('explain'), looked)
        raw = out.get('config')
        from . import flow as _flow
        if isinstance(raw, dict) and raw.get('type') == 'agent' and _flow.only_reads(raw.get('flow')):
            return report_verdict(store, _flow.as_report(raw), out.get('explain'), looked)
        # THE MODEL'S MISS IS NOT THE OWNER'S: they cannot fix a missing config, only ask again - so every miss below says what
        # to change in the ASK ("the model answered without a workflow config" was the whole message, 2026-10-17)
        if not isinstance(raw, dict) or raw.get('type') not in WORKFLOW_KEYS: return {'error': AGAIN.format('a routine')}
        typ = raw['type']
        cfg = {k: v for k, v in raw.items() if k in WORKFLOW_KEYS[typ]}
        if not isinstance(cfg.get('show_result'), bool): cfg.pop('show_result', None)
        if cfg.get('keep_open') is True: cfg.pop('show_result', None)
        else: cfg.pop('keep_open', None)
        if not str(cfg.get('title') or '').strip(): return {'error': AGAIN.format('a routine')}
        schedules = [k for k in ('every_minutes', 'daily_at', 'cron', 'on_startup') if cfg.get(k)]
        if not schedules and not str(cfg.get('on_mail') or '').strip():      # a job a mail starts needs no clock
            cfg['cron' if typ == 'zoho_monthly_invoices' else 'daily_at'] = '0 9 1 * *' if typ == 'zoho_monthly_invoices' else '08:00'
        if typ == 'agent':
            if cfg.get('flow') is not None:
                from . import flow
                ok, why = flow.validate(store, cfg['flow'], strict=True)
                if not ok: return {'error': f"{AGAIN.format('a routine')} (Its steps did not hold: {why}.)"}
                lone = len(cfg['flow']) == 1 and cfg['flow'][0].get('kind') == 'agent'
                if lone and not cfg.get('prompt'): cfg['prompt'] = cfg['flow'][0].get('prompt') or ''
                if lone: cfg.pop('flow')          # one agent step IS the prompt-only workflow (flow.steps_of)
            elif not (str(cfg.get('skill') or '').strip() or str(cfg.get('prompt') or '').strip()):
                return {'error': AGAIN.format('a routine')}
            if str(cfg.get('repair') or '') not in ('propose', 'off'): cfg.pop('repair', None)      # auto is the default (flow.repair_mode)
            if not str(cfg.get('goal') or '').strip(): cfg.pop('goal', None)
            else: cfg['goal'] = str(cfg['goal']).strip()[:400]
            if cfg.get('skill'): cfg['skill'] = str(cfg['skill']).strip().lstrip('/')
            known = {x['id'] for x in options['connections']}
            uses = [int(x) for x in (cfg.get('uses') or []) if str(x).isdigit()]
            if any(x not in known for x in uses):
                return {'error': 'It needs a connection that is not switched on - connect it, or say which connected system to use.',
                        'fix': {'label': 'Open Connections', 'href': '#connector='}}
            if uses: cfg['uses'] = list(dict.fromkeys(uses))
            else: cfg.pop('uses', None)
            for k in ('ask_first', 'done_when'):
                if not str(cfg.get(k) or '').strip(): cfg.pop(k, None)
            if not cfg.get('browser'): cfg.pop('browser', None)
            # a model the brain does not offer, or an effort it cannot take, is the model's guess - the brain's own default stands
            brain = options.get('brain') or {}
            hit = next((m for m in brain.get('models') or [] if m['id'] == str(cfg.get('model') or '').strip()), None)
            if not hit: cfg.pop('model', None)
            if str(cfg.get('effort') or '').strip().lower() not in ((hit or {}).get('efforts') if hit else brain.get('efforts') or []): cfg.pop('effort', None)
            else: cfg['effort'] = str(cfg['effort']).strip().lower()
            # The workflow door is the owner's grant to write. `type: agent` alone remains a
            # read-only report, because the executor is not the product boundary.
            cfg['access'] = 'write'
            # EVERY RUN IS A TASK (workflows.run), a checkout or not: a watch would be a line no run reads, so triage is never
            cfg = with_watch(cfg, None)
        else:
            try: cid = int(cfg.get('connector_id'))
            except (TypeError, ValueError): return dict(ZOHO)
            card = next((x for x in options['zoho_monthly_invoices'] if x['connector_id'] == cid and x['ready']), None)
            if not card: return dict(ZOHO)
            trusted = {str(x.get('customer_id')): x for x in card.get('customers') or []}
            chosen = cfg.get('customer_ids') if isinstance(cfg.get('customer_ids'), list) else cfg.get('customers')
            ids = list(dict.fromkeys(str(x.get('customer_id') if isinstance(x, dict) else x) for x in (chosen or [])))
            if not ids: return {'error': 'Say which Zoho customers it should invoice.'}
            if any(x not in trusted for x in ids): return {'error': "It named a customer your Zoho account doesn't have - say the customer as Zoho lists them."}
            cfg['connector_id'], cfg['customers'] = cid, [trusted[x] for x in ids]
            cfg.pop('customer_ids', None)
        return {'config': cfg, 'explain': str(out.get('explain') or '')[:600],
                'confidence': out.get('confidence') or 'medium', 'looked_at': looked}

    return _rounds(store, llm, WORKFLOW_SYSTEM + _playbook(user['catalog']), user, MAX_PEEKS, finish)


# The same fence, aimed one step lower down. The report composer answers "what report do I
# want"; this one answers "what does this card have to say to reach that system", which is the
# question the Assistant's Pipeline step actually asks - and the one nobody can answer from
# memory, because it is the object names and field ids of somebody else's finance system.
SOURCE_SYSTEM = shipped.prompt('compose-source', repos_rule=REPOS_RULE, ask_shape=ASK_SHAPE, judgement=JUDGEMENT)


def _json(text):
    t = re.sub(r'^```(json)?|```$', '', (text or '').strip(), flags=re.M).strip()
    try: return json.loads(t)
    except ValueError:
        m = re.search(r'\{.*\}', t, re.S)
        if not m: return None
        try: return json.loads(m.group(0))
        except ValueError: return None


def _peek(store, spec):
    """Run one schema look-up and hand back rows the model can read. Errors come back as text
    rather than raising: 'that object does not exist' is information the model should use, and
    the composer failing outright teaches it nothing."""
    from .reports import REGISTRY, pair, resolve_cfg
    t = (spec or {}).get('type')
    if t not in REGISTRY: return f'(no such lookup type: {t})'
    # a look-up READS; a script is code nobody has read yet, and what this model was shown may have been written by anybody
    if t == 'python_script': return '(a script is never run as a look-up - it runs only once the owner has read and saved it)'
    # ...AND ONLY A READ, BY THE ONE RULE EVERY AGENT CALL IS JUDGED BY (scopes.kind_of; the permission audit, 2026-12-06: a peek of a post, an issue,
    # a bill or a GraphQL mutation ran, nobody pressing it): anything else is no look-up
    from .scopes import kind_of
    if kind_of(t, spec, None, store) != 'read': return f'(a {t} look-up would write or send, or run what the owner has not run before - only reads run as a look-up)'
    try:
        head, body = pair(REGISTRY[t](resolve_cfg(store, {**spec, 'max_rows': SCHEMA_ROWS})))
        return f'{head}\n{body[:6000]}'
    except Exception as e:
        return f'(the lookup failed: {str(e)[:300]})'

def ask_of(q) -> dict:
    """One question as the builder draws it: {'q', 'kind', 'options'}. A bare string (the old shape) is a text answer; a kind the
    builder has no control for is one too, and a choice with fewer than two options is asked as text."""
    if not isinstance(q, dict): return {'q': str(q or '').strip()[:300], 'kind': 'text', 'options': []}
    kind = q.get('kind') if q.get('kind') in ASK_KINDS else 'text'
    opts = [str(o).strip()[:120] for o in (q.get('options') or []) if str(o).strip()][:8] if kind == 'choice' else []
    return {'q': str(q.get('q') or q.get('question') or '').strip()[:300], 'kind': 'text' if kind == 'choice' and len(opts) < 2 else kind,
            'options': opts if len(opts) >= 2 else []}

SCHEDULE_KEYS = ('every_minutes', 'daily_at', 'cron', 'on_startup')
def flat_schedule(cfg: dict) -> dict:
    """A schedule the model NESTED ({"schedule": {"cron": "0 8 * * 1"}}, the visual audit 2026-11-13) lifted to the keys the scheduler
    reads: nested, a report's clock read "only when I press Run now" and a routine's fell to every day at 08:00. A key at the top wins."""
    s = cfg.get('schedule')
    if not isinstance(s, dict): return cfg
    return {**{k: v for k, v in cfg.items() if k != 'schedule'}, **{k: s[k] for k in SCHEDULE_KEYS if s.get(k) not in (None, '') and not cfg.get(k)}}


def _rounds(store, llm, system, user, rounds, finish, garbled: str = ''):
    """The loop both composers share: the model may go and READ a real schema before it writes
    anything, a question comes back as a question, and `finish` reads its final answer. `garbled`: what an answer that could not be
    read is said as - the owner's ask is "said another way" only where the owner asked; a repair nobody typed says its own."""
    looked, garbled = [], garbled or AGAIN.format('a report')
    for _ in range(max(1, rounds + 1)):
        # ...and a brain that fails is the answer too, in its own words with its way past (failures.classify): raised, the builder's describe
        # answered 500 and the Assistant's setup turn ended on nothing to say (an API card's quick model ran out of room, 2026-11-12)
        try: said = llm(system, json.dumps(user, default=str), max_tokens=2000)
        except Exception as e:
            from .failures import classify
            logger.warning(f'compose: the brain failed - {e}')
            return {'error': classify(e)['sentence']}
        out = _json(said)
        if not out: return {'error': garbled}
        for k in ('config', 'report'):
            if isinstance(out.get(k), dict): out[k] = flat_schedule(out[k])
        if out.get('questions'):
            asks = [a for a in map(ask_of, out['questions'] if isinstance(out['questions'], list) else [out['questions']]) if a['q']][:3]
            if asks: return {'questions': [a['q'] for a in asks], 'asks': asks, 'looked_at': looked}
        if out.get('peek') and len(looked) <= rounds:
            spec = out['peek']
            looked.append(spec)
            logger.info(f"compose: looking at {spec.get('type')} before answering")
            user.setdefault('what_you_looked_at', []).append(
                {'you_asked_for': spec, 'result': _peek(store, spec)})
            continue
        return finish(out, looked)
    return {'error': garbled}


def _repositories(store) -> dict:
    """The owner's repositories as the coding agent knows them. A report "about taskuary" asked which repository
    that was, because the composer had never been told there are any (2026-09-24 chat audit)."""
    try:
        from . import terminal
        desc = terminal.repo_map(store)
        return {r: desc.get(r, '') for r in terminal.known_repos(store)}
    except Exception as e:
        logger.debug(f'compose: no repository list - {e}'); return {}


def _playbook(cat) -> str:
    """A system's own briefing rides along only where that system is actually connected - there
    is no point teaching the model Intacct's field ids on an install that cannot reach Intacct."""
    return ('\n\n' + INTACCT_PLAYBOOK) if any(c['type'] == 'intacct' and c['ready'] for c in cat) else ''


def compose(store, ask: str, llm, answers: dict = None, rounds: int = MAX_PEEKS,
            exclude_types=None) -> dict:
    """{'questions': [...]} or {'config': {...}, 'explain': ..., 'confidence': ..., 'looked_at': [...]}.

    `answers` are the owner's replies to a previous round's questions, so asking is a
    conversation rather than a dead end."""
    if not llm: return dict(NO_AI)
    if not (ask or '').strip(): return {'error': 'Say what you want the report to do.'}
    excluded = set(exclude_types or ())
    cat = [row for row in catalog(store) if row.get('type') not in excluded]
    user = {'request': ask.strip(), 'catalog': cat, **({'repositories': repos} if (repos := _repositories(store)) else {}),
            **({'answers_to_your_questions': answers} if answers else {})}

    def finish(out, looked):
        cfg = out.get('config')
        if not isinstance(cfg, dict): return {'error': AGAIN.format('a report')}
        if cfg.get('type') in excluded:
            return {'error': 'That reads as a routine, not a report.', 'fix': {'label': 'Build it as a routine', 'href': '#report=workflows'}}
        cfg = with_watch(cfg, cfg.get('watch'))
        ok, why = validate(store, cfg)
        if not ok: return {'error': why, 'config': cfg}
        return {'config': cfg, 'explain': str(out.get('explain') or '')[:600],
                'confidence': out.get('confidence') or 'medium', 'looked_at': looked}
    return _rounds(store, llm, SYSTEM + _playbook(cat), user, rounds, finish)


def compose_sources(store, ask: str, llm, one_type: str = None, answers: dict = None,
                    rounds: int = MAX_PEEKS) -> dict:
    """{'sources': [...], 'ai_prompt': ...} - the source CARDS for a check and nothing else: no
    title, no schedule, no delivery. This is the composer the Assistant needs, because "point it
    at the systems it should read" is the step that requires knowing the systems.

    `one_type` is the card the owner is standing on: exactly one source comes back, of that type
    unless the ask plainly needs another system - and then `explain` says which and why."""
    if not llm: return dict(NO_AI)
    if not (ask or '').strip(): return {'error': 'Say what it should read.'}
    cat = catalog(store)
    if one_type:
        # standing on a card whose connection is off: say so now rather than after a model call
        row = next((c for c in cat if c['type'] == one_type), None)
        if row and not row['ready']: return {'error': f"{one_type} cannot run: {row['why_not']}"}
    cap = 1 if one_type else MAX_SOURCES
    user = {'request': ask.strip(), 'catalog': cat, 'max_sources': cap,
            'the_card_you_are_filling_in': one_type or
            'nothing yet - the owner is pointing a check at whatever systems the ask needs',
            **({'repositories': repos} if (repos := _repositories(store)) else {}),
            **({'answers_to_your_questions': answers} if answers else {})}

    def finish(out, looked):
        srcs = out.get('sources') or out.get('source')
        if isinstance(srcs, dict): srcs = [srcs]          # one card asked for, one card answered
        if not isinstance(srcs, list) or not srcs: return {'error': "I couldn't tell which system to read. Name it - the database, mailbox or app."}
        srcs = [{k: v for k, v in s.items() if k not in REPORT_KEYS} for s in srcs if isinstance(s, dict)]
        srcs = [s for s in srcs if s.get('type') not in NOT_A_SOURCE
                and not (s.get('type') == 'agent' and s.get('access') == 'write')][:cap]
        if not srcs: return {'error': 'the only source it chose was the check itself - say which system it should read'}
        for s in srcs:
            ok, why = validate_source(store, s)
            if not ok: return {'error': why, 'sources': srcs}
        return {'sources': srcs, 'ai_prompt': str(out.get('ai_prompt') or '')[:2000],
                'explain': str(out.get('explain') or '')[:600],
                'confidence': out.get('confidence') or 'medium', 'looked_at': looked}
    return _rounds(store, llm, SOURCE_SYSTEM + _playbook(cat), user, rounds, finish)


def validate_source(store, src: dict, noun: str = 'source'):
    """(ok, why) for ONE source: a real type, a CONNECTED one, and the keys its executor needs to
    run at all. The model is not trusted to have got this right - it is a language model reading a
    list, and the failure it would otherwise produce arrives days later as a scheduled report
    that has never once run."""
    from .reports import REGISTRY, PLANNED
    t = (src or {}).get('type')
    if t not in REGISTRY: return False, f'unknown report type: {t}'
    if t in PLANNED: return False, f'{t} is not built yet'
    row = next((c for c in catalog(store) if c['type'] == t), None)
    if row and not row['ready']: return False, f"{t} cannot run: {row['why_not']}"
    # 'a|b' means either will do (an agent source needs a skill OR a prompt)
    missing = [k for k in REQUIRED.get(t, ()) if not any(src.get(alt) for alt in k.split('|'))]
    if missing: return False, (f"the {t} {noun} is not finished: it has no {' / '.join(missing)} - "
                               'the composer should have looked the schema up or asked')
    return True, ''


def validate(store, cfg: dict):
    """(ok, why) for a whole report: a source that can run, plus the one thing only a report
    has - a name a person will recognise on a list."""
    if not str((cfg or {}).get('title') or '').strip(): return False, 'the report has no title'
    return validate_source(store, cfg, 'report')


# ── a dashboard: sources + preset components, written once and run with no AI ─────────────────────────────
# THE PRESETS, said once: the dashboard composer and the one-sentence tile (compose_tile) both bind to these and nothing else
DASHBOARD_COMPONENTS = shipped.prompt('compose-dashboard-components')
DASHBOARD_SYSTEM = shipped.prompt('compose-dashboard', components=DASHBOARD_COMPONENTS)
DASHBOARD_KEYS = ('type', 'title', 'every_minutes', 'daily_at', 'cron', 'on_startup', 'sources', 'filters', 'components')


def dashboard_system() -> str:
    from .dashboards import DATASETS
    return (DASHBOARD_SYSTEM + '- Taskuary\'s own data is type "taskuary_data" with "dataset" one of: '
            + '; '.join(f'{k} ({v[1]})' for k, v in DATASETS.items()) + '.\n' + JUDGEMENT + ASK_SHAPE)


def compose_dashboard(store, ask: str, llm, answers: dict = None, rounds: int = MAX_PEEKS) -> dict:
    """{'questions': [...]} or {'config': <a dashboard spec>, 'explain', 'confidence', 'looked_at'} - the same fences as a
    report's: only connected types, only keys the executors take, a peek before a guess. The spec is checked here, and the
    page's preview runs its sources for real before anything is saved."""
    if not llm: return dict(NO_AI)
    if not (ask or '').strip(): return {'error': 'Say what the dashboard should show.'}
    from . import dashboards
    cat = [c for c in catalog(store) if c['type'] not in NOT_A_SOURCE]
    user = {'request': ask.strip(), 'catalog': cat, **({'answers_to_your_questions': answers} if answers else {})}

    def finish(out, looked):
        cfg = out.get('config')
        if not isinstance(cfg, dict): return {'error': AGAIN.format('a dashboard')}
        cfg = {k: v for k, v in cfg.items() if k in DASHBOARD_KEYS} | {'type': 'dashboard'}
        cfg, dropped = _tiles_of(store, dashboards.keyed(cfg), llm)
        ok, why = dashboards.validate(cfg, store)
        if not ok and dropped and not cfg.get('components'): why = dropped[0]
        if not ok: return {'error': why, 'config': cfg}
        note = f" I left out {len(dropped)} tile{'s' if len(dropped) > 1 else ''} I could not draw: {'; '.join(dropped)}." if dropped else ''
        return {'config': cfg, 'explain': (str(out.get('explain') or '') + note).strip()[:900],
                'confidence': out.get('confidence') or 'medium', 'looked_at': looked}
    return _rounds(store, llm, dashboard_system() + _playbook(cat), user, rounds, finish)


def _tiles_of(store, cfg, llm) -> tuple:
    """(the spec with every tile checked and carrying its sentence, [why each dropped one could not be drawn]). A tile that fails the
    tile's check goes through compose_tile once with its own sentence - the same road a sentence typed on the setup page takes."""
    from . import dashboards
    if not isinstance(cfg.get('components'), list) or not isinstance(cfg.get('sources'), list): return cfg, []
    seen, out, dropped = dashboards.seen_columns(cfg), [], []
    for c in cfg['components']:
        said = str((c or {}).get('said') or '').strip() if isinstance(c, dict) else ''
        good, why = dashboards.check_tile(cfg, c, seen)
        if not good:
            said = said or (dashboards.describe(c, cfg) if isinstance(c, dict) else '')
            got = compose_tile(store, cfg, said, llm, current=c if isinstance(c, dict) else None, seen=seen) if said else {'error': why}
            good = got.get('component')
            if not good: dropped.append(why); continue
        out.append({**good, 'said': said or good.get('said') or dashboards.describe(good, cfg)})
    return {**cfg, 'components': out}, dropped


# ── one tile from one sentence (the owner, 2026-11-06: "maybe we should just use text to say what it shows") ─────────────────
TILE_SYSTEM = shipped.prompt('compose-tile', components=DASHBOARD_COMPONENTS)
NO_TILE = 'That could not be drawn: {}. Try saying it another way.'


def compose_tile(store, spec: dict, said: str, llm, current: dict = None, data: dict = None, seen: dict = None) -> dict:
    """{'component': <one tile, its sentence as `said`>} or {'error': <plain words>} - a sentence turned into a tile against the
    dashboard's sources: their real columns (`data`, the rows they returned) and what each Taskuary dataset holds. The model reads the
    sentence; the answer is held to the tile's check (dashboards.check_tile), and a refused one is asked again ONCE with the reason."""
    if not llm: return dict(NO_AI)
    said = str(said or '').strip()[:400]
    if not said: return {'error': 'Say what the tile should show.'}
    from . import dashboards
    if not isinstance(spec, dict) or not [s for s in spec.get('sources') or [] if isinstance(s, dict)]:
        return {'error': 'The dashboard reads no source yet - add one under Sources first.'}
    seen = seen if seen is not None else dashboards.seen_columns(spec, data)
    about = {k: v[1] for k, v in dashboards.DATASETS.items()}
    srcs = [{'key': dashboards._key(s, i), 'label': s.get('label') or '', 'type': s.get('type'), **({'dataset': s['dataset'], 'holds': about.get(s['dataset'])}
             if s.get('type') == 'taskuary_data' and s.get('dataset') else {}), 'date': s.get('date') or None,
             **seen.get(dashboards._key(s, i), {'columns': [], 'values': {}})} for i, s in enumerate(spec['sources'], 1) if isinstance(s, dict)]
    user = {'sentence': said, 'sources': srcs, **({'current': {k: v for k, v in current.items() if k != 'said'}} if isinstance(current, dict) else {})}
    why = 'the answer was not a tile'
    for _ in range(2):
        try: raw = llm(TILE_SYSTEM, json.dumps(user, default=str), max_tokens=800)
        except Exception as e:
            logger.info(f'compose_tile: the AI did not answer - {type(e).__name__}: {e}'); return {'error': 'The AI did not answer - try again.'}
        out = _json(raw)
        if isinstance(out, dict) and str(out.get('cannot') or '').strip(): return {'error': str(out['cannot']).strip()[:300]}
        c, why = dashboards.check_tile(spec, (out or {}).get('component') if isinstance(out, dict) else None, seen)
        if c: return {'component': {**c, 'said': said}}
        user = {**user, 'your_last_answer': out if out is not None else str(raw or '')[:1000], 'it_was_refused_because': why}
    return {'error': NO_TILE.format(why)}
