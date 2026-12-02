"""The AI defaults in one place: who triages, who codes, who assists - and on which model.

Settings named a BRAIN and stopped there. Which MODEL that brain would actually run was a
different screen every time: the connector's own card for an API key, Connections > AI CLI
agents for a CLI's light gear, and a plain text box for the assistant. Three defaults, three
places, and the Triage & routing page could not tell you what was about to happen next - the
owner asked where the "triage model" was set and the honest answer was "somewhere else, and it
depends" (2026-09-10).

So this module answers one question per slot - WHAT WILL ACTUALLY RUN, AND WHO OWNS IT - and
writes the answer back to whichever screen owns it. It stores nothing of its own: the
connector's `model`, the profile's `model` / `light_model` and the `concierge_model` setting
remain the truth. The older screens keep working and cannot disagree with this one, which is
the whole reason not to introduce a fourth place to set a model.

The split between the two gears is the part worth keeping straight. A CLI agent has a MAIN
model for coding sessions and a LIGHT model for the one-message jobs - triage, drafts,
summaries, the digest (llm.make_cli_llm). Naming the same CLI as both the coding brain and the triage
brain is normal and cheap; it is the light gear that keeps it cheap.
"""
import json, re
from loguru import logger

from . import climodels
from .kinds import ASSISTANT

# One row per default. `gear` says WHICH of a CLI profile's two models this slot sets, and is
# the reason a coding brain and a triage brain can be the same agent without fighting over one field.
SLOTS = [
    # ...on an AI card its model is the card's quick box (`card_box`), which every one-shot job on that AI runs: this page is its ONE editor -
    # the card itself shows no model box, and nothing fills it for him (the owner, 2026-12-02: "make sure they don't clash")
    {'key': 'triage_ai', 'label': 'Sorting new mail', 'pick': 'brain', 'gear': 'light', 'card_box': 'light_model',
     'desc': 'Reads each new message and decides: a task to do, a question to answer, or something to file. '
             'It also writes what Taskuary remembers, and rewrites a reply when you press Redraft.',
     'why': 'One message in, one short answer out - a quick, cheap model does this well.'},
    # The fourth worker had no row here, so the page that exists to say "what will actually run"
    # was silent about half the tasks on the board. `assistant_ai` was buried on the Assistant tab
    # calling itself the bubble's brain, and with it blank general._selected quietly prefers an API
    # connector over a CLI - so a general task ran on Azure gpt-5.4 while `default_brain` said
    # claude, and the owner could not see why (2026-09-16). Same picker as the others: a CLI or a
    # connector, whichever this work needs.
    # ...and it WRITES (the owner, 2026-11-11: "drafting which the agent does now no more drafting ai"): the task's agent writes every
    # reply, so Drafting has no card. The one-shot writer left (a press of Draft with AI or Redraft) is a quick job on triage's AI
    {'key': 'assistant_ai', 'label': 'Task agents', 'pick': 'brain', 'gear': 'main',
     'model_setting': 'assistant_model',
     # ...and THE ADVISOR thinks here (brainroute.NORMAL, the owner 2026-11-24): Settings said triage's quick model ran it after it moved
     'desc': 'Work every task that is not coding - research, planning, a job in one of your systems - and write the replies '
             'you approve. The Advisor thinks on this AI too.',
     'why': 'An AI on this computer can run tools and drive a browser; an AI card with no agent of its own can only read and write.'},
    # the CLI tool itself, never a profile (the owner, 2026-10-15: "it's models or cli tools only") - it held `default_agent`,
    # a profile name, which is how a profile came to be read as a brain
    # ...or an AI card (the owner, 2026-11-09: "coding tasks should run on hipaa, why not") - saved as `connector:<id>`
    {'key': 'default_brain', 'label': 'Coding agent', 'pick': 'cli', 'gear': 'main',
     'desc': 'Works the coding tasks - an AI on this computer, or an AI card.',
     'why': 'It reads your repository and writes code, so it wants your most capable model.'},
    {'key': 'concierge_ai', 'label': ASSISTANT, 'pick': 'brain', 'gear': 'light',
     'model_setting': 'concierge_model',
     'desc': 'Speaks in the chat here and on your phone (WhatsApp, Telegram), and walks you through what is waiting.',
     'why': 'Short turns of conversation, so a quick model is enough.'},
    # The fifth worker, and the only one that does not have to be able to write. A report's own
    # brain writes its summary; this decides where the finished run goes - four yes/nos about text
    # somebody else produced. They were one setting while both were chat models; they are two now
    # because a decision model can do the second job and not the first.
    {'key': 'judge_ai', 'label': 'Where reports go', 'pick': 'judge', 'gear': 'light',
     'desc': 'Decides whether a finished report shows under Reports, lands on your work rail, reaches you '
             'right away, or goes out - against the sentences you wrote on its card.',
     'why': 'Four yes/nos about a result somebody else wrote. It does not need to write, so a model that only decides can do it.'},
]
SLOT = {s['key']: s for s in SLOTS}


# A SAVED MODEL FOLLOWS ITS BRAIN (the owner, 2026-11-11: "never change from what's in settings"). A slot's model setting held a
# bare name, read for WHICHEVER brain the slot landed on: saved while the general agent was Claude, it was handed to Codex the day
# the default became Codex, and Codex answered nothing. The brain it was picked on is kept beside it (`<setting>_for`), and the
# model is read for that brain alone - on another, the slot runs that brain's own model until a model is picked for it.
FOR = '_for'
MODEL_OF = {s['model_setting']: s['key'] for s in SLOTS if s.get('model_setting')}


def slot_pick(store, setting: str) -> str:
    "The brain a model setting's slot runs on right now, as its own reader resolves it."
    from . import concierge, general
    if setting == 'assistant_model': return general._selected(store)[0]
    if setting == 'concierge_model': return concierge.default_pick(store)
    return str(store.get_setting(MODEL_OF[setting]) or '').strip()


def keep_model(store, setting: str, model, actor, pick: str = None) -> None:
    "Save a slot's model WITH the brain it is for (`pick`, else the one the slot is on now)."
    model = str(model or '')
    store.set_setting(setting, model, actor)
    store.set_setting(setting + FOR, (pick if pick is not None else slot_pick(store, setting)) if model else '', actor)


# ...AND NO CLI IS EVER HANDED ANOTHER'S MODEL, wherever the name came from (2026-11-13: quick work routed to Codex carried a Claude model
# name, and Codex exited 1 "not supported when using Codex with a ChatGPT account" on every call). The router asks this of the model it
# chose (brainroute.choose), so one rule guards every road; a model that does not fit runs as the CLI's own, its effort kept.
def fits(store, model: str, pick: str) -> bool:
    """May `model` be handed to `pick`? A CLI whose own list was read from it (climodels.catalog, not the built-in fallback) takes a name
    it lists, runs now or aliases; with only a built-in list, a name another connected CLI lists is that one's. An AI card, an effort
    alone and anything less certain stay as the owner typed them."""
    if not str(pick or '').startswith('cli:') or not model or model.startswith('effort:'): return True
    name = climodels.split_pick(model)[0]
    from . import general
    clis = {o['pick']: o.get('cmd') or '' for o in general.provider_options(store) if o.get('type') == 'cli'}
    if not name or pick not in clis: return True
    cli = clis[pick]; cat = climodels.catalog(cli)
    if name in (cat.get('choices') or []) or name == (cat.get('current') or {}).get('model') or name in [m['id'] for m in climodels.STATIC.get(cli, [])]: return True
    if cat.get('choices') and cat.get('source') not in (None, 'built-in', 'unavailable'): return False
    return not any(name in (climodels.catalog(c).get('choices') or []) for p, c in clis.items() if p != pick)


def runs(store, pick: str, model) -> str:
    """THE MODEL THIS BRAIN RUNS for `model` (the owner, 2026-11-23: "why does this say both claude and codex????" - a task saved on Codex with
    a Claude model read "OpenAI Codex CLI · claude-sonnet" and Codex was started with it): `model` when `pick` offers it (fits), else '' - the
    brain's own default. The one answer for the run (general._selected), the chip and the menu's tick (server._ran_on, the live session's)."""
    m = str(model or '').strip()
    return m if m and fits(store, m, pick) else ''


def model_on(store, setting: str, pick: str, settings: dict = None) -> str:
    "The model saved in `setting`, when it was saved for `pick`; '' when it belongs to another brain."
    get = store.get_setting if settings is None else settings.get
    m, was = str(get(setting) or '').strip(), str(get(setting + FOR) or '').strip()
    if not m or not pick: return m
    return (m if was == pick else '') if was else (m if fits(store, m, pick) else '')


def _conn(cfg, key: str) -> dict:
    """The CLI connection a brain key names, with its shipped defaults - the brain itself."""
    from .cli_connections import with_defaults
    c = (cfg.get('cli_connections') or {}).get(str(key or ''))
    return with_defaults(c) if c is not None else {}


def _cli_of(cfg, key: str) -> str:
    """The executable family behind a CLI brain - its model catalogue is keyed by it (cursor's connection runs cursor-agent)."""
    from .clis import _base
    return _base(_conn(cfg, key).get('cmd') or key)


def _save_gear(store, cfg, key: str, field: str, value: str) -> None:
    """A model belongs to the BRAIN - the CLI connection - never to a profile (the 2026-09-16 spec; the owner, 2026-10-15).
    Empty clears it. The profile rows are execution snapshots of their connection, so they are refreshed after."""
    from . import config
    from .cli_connections import sync
    conns = cfg.setdefault('cli_connections', {})
    if value: conns.setdefault(key, {})[field] = value
    elif key in conns: conns[key].pop(field, None)
    config.save(cfg)
    sync(cfg, store)


def ai_connectors(store) -> list:
    from .llm import AI_TYPES
    return [c for c in store.list_connectors() if c['Type'] in AI_TYPES]


def auto_target(store):
    """Which connector `auto` (an empty pick) actually resolves to right now - the same rule
    llm._build_llm uses. Without this the picker says "auto" and the owner still cannot tell
    which model reads their mail."""
    for c in ai_connectors(store):
        if c['Active'] and (c['HasSecret'] or c['Type'] == 'ollama'): return c
    return None


def _strong_home(store, cfg, out: dict) -> tuple:
    "('cli', key) or ('connector', id) - where this card's brain keeps its strong gear; () for a card with no brain to keep one."
    if out.get('connector'): return ('connector', out['connector'])
    if not out.get('cli'): return ()
    if SLOT[out['key']]['pick'] == 'cli': return ('cli', str(out['value']).removeprefix('cli:'))
    from .agents import brain_key
    return ('cli', brain_key(store, out['value'], cfg))


def resolve(store, cfg, slot_key: str) -> dict:
    """What this slot is set to, what will run, and which screen owns the model - and the brain's STRONG model, what hard work
    steps up to (the router, 2026-10-25). It belongs to the brain like the other gears, so two cards on one brain show one.
    Blank is no strong tier: nothing is guessed from a model's name."""
    out = _resolve(store, cfg, slot_key)
    out.update(_runs(store, cfg, slot_key, out))
    home = () if out.get('kind') == 'decision' else _strong_home(store, cfg, out)
    if home and home[0] == 'cli': out['strong_model'] = str(_conn(cfg, home[1]).get('strong_model') or '')
    elif home:
        try: out['strong_model'] = str(json.loads((store.get_connector(home[1]) or {}).get('ConfigJson') or '{}').get('strong_model') or '')
        except ValueError: out['strong_model'] = ''
    # ...and the owner's own "may read sensitive data" mark on that brain, off by default and never set by code (the data seam)
    if home:
        from .brainroute import may_read_sensitive
        out['sensitive_ok'] = may_read_sensitive(store, f'cli:{home[1]}' if home[0] == 'cli' else f'connector:{home[1]}', cfg)
    return out


JOB_OF = {'triage_ai': 'triage', 'assistant_ai': 'general', 'default_brain': 'coding', 'concierge_ai': 'assistant'}
FOLLOWS = 'not chosen by you: it follows the Coding agent card'
FIRST = 'not chosen by you: it is the first one ready'
SAVED_FOR = 'not chosen by you: an update saved it - choose in the list above to make it yours'


def _runs(store, cfg, slot_key: str, out: dict) -> dict:
    """THE CARD'S RUNS LINE (the owner, 2026-11-11: "never change from what's in settings"): {runs: {brain, model, why}, chosen, set_by}.
    `runs` is brainroute.runs - the router's own answer for this card's job this minute, the one the "right now" rows give - so a
    card and those rows cannot disagree; `why` is said only where that is not the AI the card names (resting, stale, held).
    `set_by` is where the choice came from: the owner's own, or one made FOR them - a blank card, or a value an update wrote."""
    job = JOB_OF.get(slot_key)
    if not job: return {}
    from . import brainroute
    from .agents import resolve_brain
    v = str(store.get_setting(slot_key) or '').strip()
    chosen = bool(v) and store.setting_writer(slot_key) != 'migration'
    set_by = ('' if chosen else SAVED_FOR if v else FIRST if slot_key == 'default_brain' or out.get('value') != resolve_brain(store, 'coding')
              else FOLLOWS)
    own = out.get('model') or str(out.get('default_hint') or '').split(' - ')[0]
    if job == 'coding' and out.get('connector'): return {'runs': {'brain': out.get('display') or '', 'model': own, 'why': ''}, 'chosen': chosen, 'set_by': set_by}
    try: x = brainroute.runs(store, job, cfg)
    except Exception as e: logger.debug(f'aidefaults: what {slot_key} runs could not be read - {e}'); return {'chosen': chosen, 'set_by': set_by}
    # the Assistant's blank model is its own default (llm.ASSISTANT_DEFAULT), which the card already names - never the triage gear's
    model = own if job == 'assistant' and not x['route'].model else x['model']
    return {'runs': {'brain': x['brain'] if x['pick'] else '', 'model': model,
                     # ...one standing in for an AI that is off says so in plain words: "Running on Claude Code - HIPAA AI is off"
                     'why': brainroute.plain(x['route']) if x['route'].off else x['why'] if x['pick'] != out.get('value') else brainroute.resting(store, x['pick'])},
            'chosen': chosen, 'set_by': set_by}


def _resolve(store, cfg, slot_key: str) -> dict:
    """What this slot is set to, what will run, and which screen owns the model."""
    s, settings = SLOT[slot_key], store.get_settings()
    value = str(settings.get(slot_key) or '')
    out = {'key': slot_key, 'label': s['label'], 'desc': s['desc'], 'why': s['why'],
           'value': value, 'model': '', 'effort': '', 'choices': [], 'efforts': [],
           # what a BLANK model box means here - shown as the field's placeholder, so an empty
           # field reads as "the provider's default" instead of as something not set up yet
           'default_hint': '', 'owner': '', 'owner_link': '', 'ready': True, 'note': '',
           # the settings this card stands for, so a link to one of them (#settings=..&key=assistant_model) finds the card: its rows are
           # not drawn under the panel, and a search hit for "General agent model" landed on no setting at all (verify, 2026-10-19)
           'settings': [slot_key, *([s['model_setting']] if s.get('model_setting') else [])]}

    if s['pick'] == 'cli':
        # WHAT WILL RUN is the server's own answer (agents.resolve_brain: chosen -> a ready CLI -> the only card), never a guess here
        from .agents import resolve_brain
        pick = resolve_brain(store, 'coding')
        if pick.startswith('connector:'):
            c = store.get_connector(int(pick[10:])) if pick[10:].isdigit() else None
            try: conf = json.loads((c or {}).get('ConfigJson') or '{}')
            except ValueError: conf = {}
            out.update(value=pick, model=str(conf.get('model') or conf.get('deployment') or ''), default=not value, ready=bool(c),
                       default_hint=_conn_default(c['Type']) if c else '', connector=(c or {}).get('ConnectorId'),
                       owner=f"the {c['Name'] or c['Type']} card" if c else '', owner_link=pick if c else '',
                       display=(c or {}).get('Name') or pick)
            if not c: out['note'] = 'that AI card is gone - choose another'
            return out
        key = pick[4:]
        cli = _cli_of(cfg, key) if key else ''
        cat = climodels.catalog(cli)
        model, effort = climodels.split_pick(str(_conn(cfg, key).get('model') or ''))
        out.update(value=pick, model=model, effort=effort, choices=cat['choices'], efforts=_efforts(cat, model), resolved=_resolved(cat, model),
                   owner=f'the {key} connection' if key else '', owner_link='ai_apps', cli=cli, display=key, default=not value,
                   ready=bool(key))
        if not key: out['note'] = 'nothing will run yet - choose an AI above'
        # ...and the one question a start may not answer for the owner (agents.default_ask), in the bell's own sentence, until it is
        # answered here or put down there
        from . import problems
        from .agents import default_ask
        if key and (ask := default_ask(store)) and 'default_ai' not in problems._dismissed(store): out.update(note=ask['note'], ask=True)
        return out

    # the judge: blank has a second meaning here (the report's own brain, which is what this did
    # before there was a setting), and a decision model is a thing only this slot can be pointed at
    if s['pick'] == 'judge':
        # What it is actually asked, from the one place that builds it - a rule you cannot read is a
        # rule you cannot trust, and this slot's whole job is four questions somebody should be able
        # to see (the owner, 2026-09-17: "show the wording for jev ... what are the decision choices").
        from .reports import EVIDENCE_RULE, LINE_SAYS, LINES
        out['decides'] = [{'line': l, 'says': f'Decide whether to {LINE_SAYS[l]}.'} for l in LINES]
        out['evidence'] = EVIDENCE_RULE
        if not value:
            out.update(display="the report's own brain", kind='brain',
                       note="the report's own brain judges it, which is how this worked before there "
                            "was a setting")
            return out
        row = store.get_connector(int(value[10:])) if value.startswith('connector:') and value[10:].isdigit() else None
        if row is not None and row['Type'] == 'typesafe':
            out.update(display=row['Name'] or 'TypeSafe Jev', ready=bool(row['Active'] and row['HasSecret']),
                       default_hint='jev-latest', owner=f"the {row['Name']} card", kind='decision',
                       owner_link=f"connector:{row['ConnectorId']}",
                       note='' if row['Active'] and row['HasSecret'] else 'paste a key on its card first')
            return out
        out['kind'] = 'brain'
        # anything else is an ordinary brain, so it falls through to the brain branches below

    # a brain: one AI connector, or one of your CLI agents on its light gear. BLANK is the default brain - shown as the
    # brain it is, never "auto - first active AI connector" (the owner, 2026-09-24: "first connected should not matter")
    if not value:
        from .agents import default_pick
        value = default_pick(store)
        if value: out.update(value=value, default=True)
    if value.startswith('cli:'):
        from .llm import ASSISTANT_DEFAULT, LIGHT_DEFAULT
        from .agents import brain_key
        key = brain_key(store, value, cfg)
        conn, cli = _conn(cfg, key), _cli_of(cfg, key)
        cat = climodels.catalog(cli)
        light = str(conn.get('light_model') or '')
        if slot_key == 'concierge_ai':
            # what concierge.brain runs: its own model, else the Assistant default - never the brain's light model,
            # which is triage's (this card said "the coding model, the expensive gear" while every turn ran on haiku)
            light, dflt, owner = model_on(store, s['model_setting'], value, settings), ASSISTANT_DEFAULT.get(cli, ''), 'this page'
        elif slot_key == 'assistant_ai':
            # what a general agent runs (general._selected): this card's model for this brain, else the connection's own - never the
            # light gear, which is triage's (the card showed and saved the light model while every agent ran the main one)
            from .brainroute import _base
            light, dflt, owner = model_on(store, s['model_setting'], f'cli:{key}', settings), _base(store, f'cli:{key}', cfg), 'this page'
        # ...triage's quick model a blank box runs (climodels.gears' light model): triage reads at its own effort (brainroute.choose)
        else: dflt, owner = climodels.split_pick(climodels.gears(cli).get('light') or '')[0] or LIGHT_DEFAULT.get(cli, ''), f"the {key} connection's quick model"
        model, effort = ('', light[7:]) if light.startswith('effort:') else climodels.split_pick(light)
        if slot_key == 'concierge_ai' and not effort:
            from .llm import ASSISTANT_EFFORT
            effort = ASSISTANT_EFFORT.get(cli, '')          # what concierge.brain runs when the pick names no effort
        said = (f"{dflt[7:]} effort" if dflt.startswith('effort:') else dflt) if dflt else f'the {cli} default'
        # a blank box runs the gear's default model, so its efforts and version are that model's
        seen = model or ('' if dflt.startswith('effort:') else dflt)
        out.update(model=model, effort=effort, choices=cat['choices'], efforts=_efforts(cat, seen), resolved=_resolved(cat, seen),
                   default_hint=said if slot_key == 'assistant_ai' else f"{said} - the {ASSISTANT if slot_key == 'concierge_ai' else 'quick'} default",
                   owner=owner, owner_link='' if owner == 'this page' else 'ai_apps', cli=cli)
        if not light and not dflt: out['note'] = f"no quick model set - this runs on {cli}'s main model"
        from .agents import runs_here
        # a brain that does not start is not "what will run": the card said claude while triage failed on it
        if not runs_here({'cmd': conn.get('cmd') or cli}): out.update(ready=False, note=f"'{cli}' is not installed on this machine")
        return out

    c = store.get_connector(int(value[10:])) if value.startswith('connector:') and value[10:].isdigit() else auto_target(store)
    if not c:
        out.update(ready=False, note='no AI connector holds a key yet')
        return out
    try: conf = json.loads(c.get('ConfigJson') or '{}')
    except ValueError: conf = {}
    # A slot with its own model setting OWNS its model - save wrote it there (see `save` below),
    # so reading the connector's back showed the wrong box and an override you set looked lost.
    own = model_on(store, s['model_setting'], value or f"connector:{c['ConnectorId']}", settings) if s.get('model_setting') else ''
    mine = s.get('model_setting') or s.get('card_box')          # ...a box this page owns: blank in it is the card's own model, said as the hint
    out.update(model=own or str(conf.get(s.get('card_box') or 'model') or ''), choices=_conn_models(c['Type']),
               default_hint=str(conf.get('model') or '') or _conn_default(c['Type']),
               owner=('this page' if mine else f"the {c['Name']} card"),
               owner_link='' if mine else f"connector:{c['ConnectorId']}",
               connector=c['ConnectorId'])
    if not value: out['note'] = f"auto — currently {c['Name']}"
    if not out['model']: out['note'] = (out['note'] + '; ' if out['note'] else '') + f"blank = {out['default_hint']}"
    return out


def said(store, slot_key: str, cfg=None) -> str:
    """One brain in the owner's words: the CLI tool or AI connection and the model it runs - "Claude Code, claude-sonnet-5-5".
    Never the setting's raw value: a `cli:<profile>` pick named a profile, so the Assistant told the owner it ran on that profile's
    name while every turn ran Claude Code on sonnet, and a blank slot read "auto" (the owner, 2026-10-15: it is set to a specific
    model, not to a profile)."""
    from .clis import KNOWN
    try:
        if cfg is None:
            from . import config
            cfg = config.load()
        r = resolve(store, cfg, slot_key)
    except Exception as e:
        logger.debug(f'aidefaults: {slot_key} could not be said - {e}'); return ''
    if r.get('cli'):
        tool = next((k['label'] for k in KNOWN if k['name'] == r['cli']), r['cli'])
        model = r.get('model') or str(r.get('default_hint') or '').split(' - ')[0]
    elif r.get('connector'):
        c = store.get_connector(r['connector'])
        try: conf = json.loads((c or {}).get('ConfigJson') or '{}')
        except ValueError: conf = {}
        # Azure names its model by the deployment on the card; a placeholder hint ("(required ...)") is not a model
        hint = '' if str(r.get('default_hint') or '').startswith('(') else r.get('default_hint')
        tool, model = (c['Name'] or c['Type']) if c else 'an AI connection', r.get('model') or conf.get('deployment') or hint or ''
    else: return r.get('display') or r.get('note') or 'not set'
    return (f"{tool}, {model}" if model else tool) + (f", {r['effort']} effort" if r.get('effort') else '') \
        + (' (the default brain)' if r.get('default') else '') + (f" - {r['note']}" if not r.get('ready', True) and r.get('note') else '')


def _entry(cat: dict, model: str) -> dict:
    """The catalogue row a model names: the exact id, else an alias (`sonnet`) read as the NEWEST id of that family, which is
    what the CLI itself runs - so an alias pick shows its efforts and the version it lands on."""
    ms = cat.get('models') or []
    if (hit := next((m for m in ms if m.get('id') == model), None)): return hit
    fam = [m for m in ms if model and re.fullmatch(rf'claude-{re.escape(model)}-\d[\w-]*', str(m.get('id')))]
    return max(fam, key=lambda m: [int(n) for n in re.findall(r'\d+', m['id'])], default={})


def _efforts(cat: dict, model: str) -> list:
    """The reasoning levels THIS model offers, per the CLI's own catalogue. Empty for every CLI
    whose effort flag we cannot spell - climodels documents why muse is deliberately empty."""
    return _entry(cat, model).get('efforts') or []


def _resolved(cat: dict, model: str) -> str:
    """The id an alias lands on ('' when the pick already is an id, or nothing is known)."""
    i = _entry(cat, model).get('id') or ''
    return i if i != model else ''


# What a blank model box means per AI connection, said rather than left to look unconfigured: the model make_llm runs
# (llm.PROVIDER_DEFAULT, the one table), else what the owner has to name. No model id is typed here - the picker's choices
# are the provider's own list for that key (/api/ai/models), and a box takes any name typed into it (the router, 2026-10-25).
_CONN_HINT = {'ollama': '(required - name the model you pulled)', 'azure_openai': '(the deployment name on the card)',
              'chatgpt': '(the first model your plan lists)'}


def _conn_default(t: str) -> str:
    from .llm import OPENAI_COMPATIBLE, PROVIDER_DEFAULT
    return PROVIDER_DEFAULT.get(t) or _CONN_HINT.get(t, '') or (OPENAI_COMPATIBLE.get(t) or ('', ''))[1]
def _conn_models(t: str) -> list: return []


def state(store, cfg) -> dict:
    """Every slot, plus the options each picker offers."""
    from . import agents as hub_agents
    agents = [a['Name'] for a in store.list_agents()]
    return {'slots': [resolve(store, cfg, s['key']) for s in SLOTS], 'agents': agents,
            'judge_options': judge_options(store),
            # the coding card's list: every connected CLI AND every active AI card, valued as resolve_brain answers
            'agent_options': hub_agents.coding_options(store)}


def judge_options(store) -> list:
    """What the judge picker offers ON TOP OF the ordinary brains: blank, meaning the report's own
    brain, and the decision models - which are offered HERE AND NOWHERE ELSE, because they cannot
    answer a prompt and would leave any other slot with nothing to say.

    The brains themselves are not repeated here: the page already has /api/brains and its values
    are the ones `llm.build_llm` accepts, so a second builder is a second thing to keep in step."""
    out = [{'value': '', 'label': "the report's own brain", 'kind': 'auto', 'ready': True}]
    out += [{'value': f"connector:{c['ConnectorId']}", 'kind': 'decision', 'ready': bool(c['HasSecret']),
             'label': f"{c['Name'] or 'TypeSafe Jev'} — decisions only, no text"}
            for c in store.list_connectors() if c['Type'] == 'typesafe' and c['Active']]
    return out


def apply(store, cfg, slot_key: str, value=None, model=None, effort=None, actor: str = 'owner', strong=None, sensitive=None) -> dict:
    """Point a slot at a brain/agent and set the model it runs on, writing each half to the
    screen that owns it. `model`/`effort`/`strong` of None mean "leave alone"; '' means "clear"."""
    if slot_key not in SLOT: raise ValueError(f'unknown slot: {slot_key}')
    s = SLOT[slot_key]
    if value is not None:
        # the coding card offers `cli:<key>`, but default_brain keeps a CLI by its bare key (everything that runs one reads it so)
        if s['pick'] == 'cli' and str(value).startswith('cli:'): value = str(value)[4:]
        store.set_setting(slot_key, str(value), actor)
    if strong is not None:
        # the strong gear lives where the brain's other gears do: the CLI connection, or the AI card's own config
        home, strong = _strong_home(store, cfg, resolve(store, cfg, slot_key)), str(strong).strip()
        if not home: raise ValueError('no brain on this card to set a strong model on')
        if home[0] == 'cli': _save_gear(store, cfg, home[1], 'strong_model', strong)
        else:
            store.merge_connector_config(home[1], {'strong_model': strong or None})
        store.audit('setting', 0, 'save', actor, detail=f'{slot_key} strong_model={strong or "(none)"}')
    if sensitive is not None:
        # the mark lives on the brain like its gears: two cards on one brain show one mark
        home = _strong_home(store, cfg, resolve(store, cfg, slot_key))
        if not home: raise ValueError('no brain on this card to mark')
        if home[0] == 'cli': _save_gear(store, cfg, home[1], 'sensitive_ok', '1' if sensitive else '')
        else:
            store.merge_connector_config(home[1], {'sensitive_ok': '1' if sensitive else None})
        store.audit('setting', 0, 'save', actor, detail=f"{slot_key} sensitive_ok={'yes' if sensitive else 'no'}")
    if model is None and effort is None: return resolve(store, cfg, slot_key)

    cur = resolve(store, cfg, slot_key)
    model = cur['model'] if model is None else str(model).strip()
    effort = cur['effort'] if effort is None else str(effort).strip()
    now = str(store.get_setting(slot_key) or '')
    if not now and s['pick'] == 'brain':               # a blank card IS the default brain - its model goes there
        from .agents import default_pick
        now = default_pick(store)

    if s['pick'] == 'cli' and cur.get('connector'):           # coding on an AI card: its model is the card's own
        store.merge_connector_config(cur['connector'], {'model': model or None})
    elif s['pick'] == 'cli':
        key = cur['value'][4:] if str(cur.get('value') or '').startswith('cli:') else ''
        if not key: raise ValueError('no CLI is connected to set a model on')
        _save_gear(store, cfg, key, 'model', f'{model}@{effort}' if (model and effort) else model)
    elif now.startswith('cli:') and slot_key == 'concierge_ai':
        keep_model(store, s['model_setting'], f'effort:{effort}' if (effort and not model) else model, actor, now)
    elif now.startswith('cli:') and slot_key == 'assistant_ai':
        # the general agent's own setting, read by general._selected - never the connection's light gear, which triage rides
        from .agents import brain_key
        keep_model(store, s['model_setting'], f'{model}@{effort}' if (model and effort) else model, actor, f'cli:{brain_key(store, now, cfg)}')
    elif now.startswith('cli:'):
        from .agents import brain_key
        # codex on a ChatGPT plan has no smaller model, so its cheap gear is effort alone -
        # that is what `effort:<level>` spells, and llm.make_cli_llm turns it into the flag.
        light = f'effort:{effort}' if (effort and not model) else (f'{model}@{effort}' if (model and effort) else model)
        _save_gear(store, cfg, brain_key(store, now, cfg), 'light_model', light)
    else:
        setting = s.get('model_setting')
        if setting:                                     # the assistant keeps a plain override
            keep_model(store, setting, model, actor, now or (f"connector:{cur['connector']}" if cur.get('connector') else None))
        else:
            cid = cur.get('connector')
            if not cid: raise ValueError('no AI connector to set a model on')
            store.merge_connector_config(cid, {s.get('card_box') or 'model': model or None})
    store.audit('setting', 0, 'save', actor, detail=f'{slot_key} model={model or "(default)"}{"@" + effort if effort else ""}')
    return resolve(store, cfg, slot_key)
