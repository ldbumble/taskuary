"""EVERY AI CARD'S AGENT RUNS ON A CLI HARNESS (the owner, 2026-11-20: "make HIPAA AI usable"; 2026-12-09: "all api cards should choose
opencode (it uses acp) or codex ... add setting for that"): the Codex CLI road every Codex agent already takes - its install, Taskuary's
tools, the chat, Stop, sessions - pointed at the card's own endpoint, or OpenCode; of those that speak the card's API (speaks), the one he
picks on the card ("Runs through", harness_of). An Anthropic key and the ChatGPT sign-in too: no card's agent runs on a loop of Taskuary's own.

A card's agent is the pick `cli:card-<id>`, whose row (agents.agent_row) is built here: the CLI, its gears in the card's own models, and an
environment holding a home of its own per card (CODEX_HOME / OpenCode's config).

THE CLI IS POINTED AT TASKUARY'S OWN RELAY (relay.py), never at the card's endpoint: what it sends - a file it opened with its own shell
included - leaves through the one mask, and the card's key stays in the store. What rides its environment is the relay's token for
that card; the config names the variable it is read from, and nothing written to disk holds it.

Triage and the other one-shot jobs stay on llm.make_llm. A CARD'S AGENT - a task's, the Assistant's chat, a backup's - RUNS ON ITS HARNESS OR
WAITS FOR IT - never on the gateway directly
(the owner, 2026-12-01: "it can't talk to gateway directly. That would break the whole thing"): where its CLI is missing, installing or
cannot start, the task is queued (NotReady), said in one line naming the card and its press (said), and started when the card's Install or
Update lands (ready_again). "If something doesn't work you go to card to try to reinstall" - the press is on the card (line)."""
import json, os, re, threading
from pathlib import Path

from loguru import logger

HARNESSES = ('codex', 'opencode')
LABEL = {'codex': 'Codex', 'opencode': 'OpenCode'}
KEY_ENV = 'TASKUARY_CARD_KEY'            # the variable the card's relay token is handed in at launch - named in the config, never its value
PREFIX = 'card-'                       # cli:card-<id>
_MARK = '\x00key\x00'                  # stands in for the key while llm.endpoint says which header carries it
_TRIED: set = set()                    # harnesses whose install already failed in this process: not started again on every turn


# CODEX SPEAKS ONLY THE RESPONSES API (wire_api "chat" was removed): the card kinds whose endpoint serves /v1/responses - the organisation's
# gateway (LiteLLM), OpenAI, Azure and the ChatGPT sign-in, which serves nothing else. A fact about the kind, kept here, never a probe per
# run. OpenCode speaks chat completions and Anthropic's Messages: every other kind's one harness (Vertex direct, a local vLLM or Ollama,
# the chat-completions vendors, an Anthropic key)
RESPONSES = ('hipaa_ai', 'openai', 'azure_openai', 'chatgpt')


def speaks(t: str) -> tuple:
    "The harnesses that can speak a card kind's API - the first its default. Every AI card has one (the owner, 2026-12-09)."
    return ('codex',) if t == 'chatgpt' else HARNESSES if t in RESPONSES else ('opencode',)


def harness_of(cfg: dict, t: str) -> str:
    "THE ONE READ of what runs a card's agent: the harness he chose on the card where it speaks the card's API, else its kind's first."
    h = str((cfg or {}).get('harness') or '').strip().lower()
    return h if h in speaks(t) else speaks(t)[0]


def _card(store, pick) -> dict | None:
    "The active, keyed AI card a pick names (connector:<id>, connector:<type>, or blank = the default brain), else None."
    from . import llm
    p = str(pick or '').strip() or llm.effective_pick(store, '')
    if not p.startswith('connector:'): return None
    want = p[10:]
    from .readonce import connectors
    for c in connectors(store):
        if c['Type'] not in llm.AI_TYPES: continue
        if not (c['ConnectorId'] == int(want) if want.isdigit() else c['Type'] == want): continue
        return c if c['Active'] and (c['HasSecret'] or c['Type'] == 'ollama') else None
    return None


def _cfg(store, cid: int, key: bool = False) -> tuple:
    """(type, config, key) of a card. Its key is opened only where `key` asks for it (searcher, the relay): whether a card runs here, and how, is
    read off the card without it - never a secret decrypted to say a card is ready (2026-12-04: 372 opened on one task open). Read once
    per page read (readonce)."""
    from .readonce import connector
    full = (store.get_connector(int(cid), with_secret=True) if key else connector(store, cid)) or {}
    try: cfg = json.loads(full.get('ConfigJson') or '{}')
    except ValueError: cfg = {}
    return full.get('Type') or '', cfg, full.get('Secret') or ''


def where(name: str, install: bool = True) -> str:
    """The harness CLI's path here, or ''. Missing, it is installed in the background as every CLI is (cliinstall.start) - only for the
    harness a card that needs it chose, once per process if it failed; meanwhile its tasks wait for it (ensure)."""
    from . import cliinstall
    if (p := cliinstall.find(name)): return p
    st = cliinstall.state()
    if install and name not in _TRIED and cliinstall.plan(name) and st.get('phase') != 'installing':
        _TRIED.add(name); logger.info(f'harness: installing {name} for an AI card agent'); cliinstall.start(name)
    return ''


def road(store, pick, install: bool = True) -> str:
    """The pick an API card's agent runs on: `cli:card-<id>` - its harness, here or still to come (a start waits for it: ensure) - else
    the pick itself. Its harness is installed in the background where it is missing (where) - unless `install` is False: a read's."""
    if not (c := _card(store, pick)): return str(pick or '')
    if install:
        t, cfg, _ = _cfg(store, c['ConnectorId'])
        where(harness_of(cfg, t))
    return f"cli:{PREFIX}{c['ConnectorId']}"


def ready(store, pick) -> str:
    """`cli:card-<id>` where the card's harness runs here now (installed, and its settings read), else ''. A READ: it answers from what the
    card's last look found (known) - it never starts its CLI, writes its settings or installs it (a task open started Codex four times to ask
    its version and read its settings - 0.4 s of a first open, 2026-12-04). Asked once per page read (readonce)."""
    from .readonce import kept
    def ask():
        if not (c := _card(store, pick)): return ''
        return f"cli:{PREFIX}{c['ConnectorId']}" if not known(store, c['ConnectorId']) else ''
    return kept(('harness.ready', id(store), str(pick or '')), ask)


# WHAT A CARD'S LAST LOOK FOUND (why_not - its CLI asked its version and to read the card's settings, the settings written): kept per card with
# what it was asked of - the card's settings and its CLI's binary. Every read answers from it (ready); a look runs where a start needs the
# truth (ensure), and behind a read that finds the card or its CLI changed since, or never looked at in this run (look_soon)
_KNOWN: dict = {}                      # card -> (what it was looked at as, why_not's answer)
_LOOKING: set = set()


def _seen_as(store, cid) -> tuple:
    t, cfg, _ = _cfg(store, cid)
    h = harness_of(cfg, t)
    return h, (h, _stamp(where(h, install=False)), json.dumps(cfg, sort_keys=True, default=str))


def known(store, cid) -> str:
    """why_not's answer for card `cid` as its last look found it - never asking its CLI, and never starting a look: a read starts nothing (the
    owner, 2026-12-08). Its CLI not here: 'missing' or 'installing' (a look on disk). Not looked at as it is now: the last answer stands - none
    yet, it runs - until the kept lists' clock looks again (look_all_soon, keptlists)."""
    t, cfg, _ = _cfg(store, cid); h = harness_of(cfg, t)
    if not where(h, install=False):
        from . import cliinstall
        st = cliinstall.state()
        return 'installing' if st.get('phase') == 'installing' and st.get('name') == h else 'missing'
    hit = _KNOWN.get(int(cid))
    return hit[1] if hit else ''


def look_soon(store, cid) -> None:
    "Card `cid` looked at (why_not) on a thread of its own, once at a time - its answer kept for every read after (known)."
    if int(cid) in _LOOKING: return
    _LOOKING.add(int(cid))
    def go():
        try: why_not(store, cid)
        except Exception as e: logger.info(f'harness: card {cid} was not looked at - {e}')
        finally: _LOOKING.discard(int(cid))
    threading.Thread(target=go, name=f'harness-look-{cid}', daemon=True).start()


def look_all_soon(store) -> None:
    """Every active AI card with a harness not yet looked at as it is now (never, or its settings or CLI changed since) looked at behind the
    start of the app and on the kept lists' clock (look_soon, keptlists): a task open reads what they found."""
    from .readonce import connectors, once
    # ...the cards read once a pass: each card's _card read every card again, every 5 s - a third of a quiet copy's server time (2026-12-09)
    with once(): due = [c['ConnectorId'] for c in connectors(store) if _card(store, f"connector:{c['ConnectorId']}")
                        and (_KNOWN.get(int(c['ConnectorId'])) or (None,))[0] != _seen_as(store, c['ConnectorId'])[1]]
    for cid in due: look_soon(store, cid)


# WHY A CARD'S HARNESS DOES NOT RUN, kept per card from its last start or look (row): Codex reads a config.toml it cannot parse as no config
# at all - "Invalid configuration; using defaults." - and runs on OpenAI's own provider, which codex-acp answers with "Authentication
# required" before a word is sent (measured 2026-12-01, Codex 0.170-0.172 under codex-acp 2.5.0: a value of a key this Codex does not know,
# e.g. a [windows] sandbox it has no such variant of). So a card's settings are read by its own Codex first (_unreadable)
_FAULT: dict = {}                      # card -> (what it said, the binary it said it of): a binary changed since (an update) is asked again
_UNREAD: dict = {}                     # card -> what its Codex said of the settings Taskuary wrote for it (row)
_READ: dict = {}


class NotReady(RuntimeError):
    """An agent whose engine does not run here now - a card's harness missing, installing or failing to start, or a CLI of his signed out
    (`cid` its name, agents.engine_failed). Its task waits for it (general.queue_retry), never runs around it; `fix` is the press that mends
    it - the card's Install / Update, the CLI's sign-in (failures.classify reads it)."""
    def __init__(self, line: str, cid, name: str = '', why: str = '', fix: dict = None):
        super().__init__(line); self.cid, self.why = (cid if isinstance(cid, str) else int(cid)), why
        self.fix = fix or {'label': f'Open {name or "its card"}', 'href': f'#connector={int(cid)}'}


def _unreadable(cmd: str, home: Path) -> str:
    """What `cmd` says of the config.toml in `home` where it cannot read it ('' where it can, or where it cannot be asked at all) - its own
    `features list`, which loads that config and exits 1 on what it refuses. Asked once per binary and config."""
    import subprocess
    f = home / 'config.toml'
    try: key = (cmd, os.path.getmtime(cmd), f.read_text(encoding='utf-8'))
    except OSError: return ''
    if key not in _READ:
        from . import spawn
        try: r = spawn.run([cmd, 'features', 'list'], capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=60,
                           stdin=subprocess.DEVNULL, env={**os.environ, 'CODEX_HOME': str(home)})
        except (OSError, subprocess.SubprocessError) as e: logger.info(f'harness: {cmd} not asked to read its card settings - {e}'); return ''
        lines = [l.strip() for l in f'{r.stderr or ""}\n{r.stdout or ""}'.splitlines() if l.strip() and not l.strip().startswith('Caused by')]
        if len(_READ) > 16: _READ.clear()
        _READ[key] = '' if r.returncode == 0 else next((l for l in lines if 'unknown' in l or 'invalid' in l.lower()), lines[-1] if lines else f'exit {r.returncode}')
    return _READ[key]


def why_not(store, cid) -> str:
    """'' where card `cid`'s harness runs here now; else 'missing', 'installing' or what it said when it would not start (fault). THE LOOK: it
    may ask its CLI and write its settings - a start's (ensure) and a look's behind a read (look_soon), never a read's; kept for reads (known)."""
    key = _seen_as(store, cid)[1]
    try: why = _why_not(store, cid)
    except Exception as e: _KNOWN[int(cid)] = (key, str(e) or type(e).__name__); raise     # ...a card it cannot even be set up for runs nothing
    _KNOWN[int(cid)] = (key, why)
    return why
def _why_not(store, cid) -> str:
    t, cfg, _ = _cfg(store, cid)
    h = harness_of(cfg, t)
    if not where(h):
        from . import cliinstall
        st = cliinstall.state()
        return 'installing' if st.get('phase') == 'installing' and st.get('name') == h else 'missing'
    if (old := outdated(h, where(h, install=False))):
        from . import cliinstall                          # ...the card needs it, so its update starts by itself, once per binary
        if old not in _UPDATING and cliinstall.update_plan(h) and cliinstall.state().get('phase') != 'installing':
            _UPDATING.add(old); logger.info(f'harness: {h} {old[9:]} is too old for an AI card - updating it'); cliinstall.start_update(h)
        return old
    row(store, f'{PREFIX}{int(cid)}')                     # ...its settings written and read by it now
    why, of = _FAULT.get(int(cid), ('', None))
    return _UNREAD.get(int(cid)) or (why if of == _stamp(where(h, install=False)) else '')


# THE OLDEST HARNESS A CARD'S SETTINGS ARE BUILT FOR (the lead, 2026-12-01: a user's Codex 0.142.3 answered every task "Authentication
# required"): the config.toml codex_config writes - model_catalog_json, features.mcp_tool_list_changed, model_instructions_file - is built and tested on Codex 0.170; an older one drops it whole and runs on OpenAI's own sign-in
MIN = {'codex': (0, 170, 0)}
_VERSION: dict = {}
_UPDATING: set = set()


def version(cmd: str) -> str:
    "The harness binary's own `--version` ('0.170.0'), asked once per binary (_stamp) - '' where it does not say."
    if (k := _stamp(cmd)) not in _VERSION:
        from . import hooks
        try: _VERSION[k] = hooks.cli_version(cmd) or ''
        except Exception: _VERSION[k] = ''
    return _VERSION[k]


def outdated(h: str, cmd: str) -> str:
    "'outdated:<version>' where `cmd` is a harness `h` older than its card's settings need (MIN), else ''."
    if h not in MIN or not cmd or not (v := version(cmd)): return ''
    try: return f'outdated:{v}' if tuple(int(x) for x in v.split('.')[:3]) < MIN[h] else ''
    except ValueError: return ''


def _stamp(cmd: str) -> tuple:
    try: return (str(cmd), os.path.getmtime(cmd))
    except OSError: return (str(cmd), 0)


def fault(cid, why: str = '', cmd: str = ''):
    "Card `cid`'s harness `cmd` would not start, in its own words - or may start again (''): until then a start waits (ensure)."
    if why: _FAULT[int(cid)] = (str(why), _stamp(cmd))
    else: _FAULT.pop(int(cid), None)


TASK, CHAT = 'this task starts', 'ask me again'     # what follows the press: a task waits for it (general.queue_retry); the Assistant's chat has no queue


def said(store, cid, why: str = '', then: str = TASK) -> str:
    """ONE LINE FOR EVERY CARD'S ENGINE THAT DOES NOT RUN, on every road (a start, a failed turn, the queue, the Assistant's chat): the card by
    his name, its harness, what is wrong, and the press on that card - never "sign in" on a card road, whose sign-in is the card's own key.
    `then`: what comes once it runs - a task starts by itself (TASK), the Assistant's chat is asked again (CHAT)."""
    try: t, cfg, _ = _cfg(store, cid); name = (store.get_connector(int(cid)) or {}).get('Name') or ''
    except Exception: t, cfg, name = '', {}, ''
    name, h = name or 'This AI card', LABEL[harness_of(cfg, t)]
    open_ = f'Open {name} on Connections and press'
    if why == 'installing': return f"{name}'s {h} is installing - {then} once it is ready."
    if why == 'missing': return f"{name}'s {h} isn't on this computer yet. {open_} Install {h} - {then} once it is ready."
    if str(why).startswith('outdated:'):
        from . import cliinstall
        st, need = cliinstall.state(), '.'.join(map(str, MIN.get(harness_of(cfg, t), ())))
        old = f"{h} {why[9:]} is too old for {name} - needs {need} or newer."
        if st.get('phase') == 'installing' and st.get('name') == harness_of(cfg, t): return f'{old} It is updating now - {then} once it is ready.'
        return f'{old} {open_} Update {h} - {then} once it is ready.'
    return f"{name}'s {h} could not start ({str(why or 'it stopped').strip().rstrip('.')[:200]}). {open_} Update {h} - {then} once it runs."


def not_ready(store, cid, why: str, then: str = TASK) -> NotReady:
    "NotReady for card `cid`, in its line (said)."
    try: name = (store.get_connector(int(cid)) or {}).get('Name') or ''
    except Exception: name = ''
    return NotReady(said(store, cid, why, then), cid, name, why)


def ensure(store, pick):
    "A start on `pick`: nothing where its card's harness runs here now - else NotReady, in the card's own line (said), its install begun (where)."
    if (cid := card_id(road(store, pick))) is not None and (why := why_not(store, cid)): raise not_ready(store, cid, why)


def ready_again(store, name: str):
    """`name` was installed, updated or signed in again: every start queued on it (general.queue_retry) - a CLI of his by its name, a card whose
    harness (codex, opencode) it is - is due now, its fault let go (general.setup_ready)."""
    if name in HARNESSES:
        for cid in list(_FAULT):
            try: t, cfg, _ = _cfg(store, cid)
            except Exception: continue
            if harness_of(cfg, t) == name: fault(cid)
    def fits(cid) -> bool:
        if cid == name: return True
        if isinstance(cid, str) or name not in HARNESSES: return False
        try: t, cfg, _ = _cfg(store, cid)
        except Exception: return False
        return harness_of(cfg, t) == name
    from . import general
    general.setup_ready(store, fits)


def _task_card(store, tid) -> dict | None:
    "The API card whose harness CLI runs this task's agent, else None - read off the session it saved (general._remember_session)."
    try: pick = str((store.saved_session(int(tid)) or {}).get('Pick') or '')
    except (TypeError, ValueError): return None
    c = _card(store, pick)
    return c if c and road(store, pick).startswith(f'cli:{PREFIX}') else None


def on_card(store, tid) -> bool: return _task_card(store, tid) is not None


def searcher(store, tid):
    "The task's card as its own one-shot brain, for its model's own web search through its endpoint (llm `search`) - None for any other task."
    if not (c := _task_card(store, tid)): return None
    from . import llm
    t, cfg, key = _cfg(store, c['ConnectorId'], key=True)
    try: return llm._scrub(llm.make_llm(t, cfg, key))         # ...what it is asked scrubbed, as every brain's is (llm._Scrubbed)
    except Exception as e: logger.info(f'harness: card {c["ConnectorId"]} has no search here - {e}'); return None


def runs_on(store, pick) -> str:
    "'Codex' or 'OpenCode' where that harness runs this card's agent here, else ''."
    if not ready(store, pick): return ''
    t, cfg, _ = _cfg(store, _card(store, pick)['ConnectorId'])
    return LABEL[harness_of(cfg, t)]


def card_id(name: str) -> int | None:
    "5 for 'card-5' (or 'cli:card-5'); None for any other CLI name."
    n = str(name or '').removeprefix('cli:')
    return int(n[len(PREFIX):]) if n.startswith(PREFIX) and n[len(PREFIX):].isdigit() else None


def gears(model: str, strong: str = '') -> tuple:
    """(quick, normal, hard) for a card's agent (brainroute's three gears): its model thinking less, its model, the Hard row's model on this
    card (brainroute.strong_of) - else its model thinking hard. Never its light model: that is for sorting mail, not agent work (the owner's ruling)."""
    from .climodels import split_pick
    m, e = split_pick(model)
    return f'{m}@low', f'{m}@{e}' if e else m, strong or f'{m}@high'


def spell(store, pick: str, model: str) -> str:
    """A model the router chose (a card model, maybe '@effort') as this card's harness names it - '' for its light model, which agent work
    never runs on, so the gear picks instead."""
    cid = card_id(pick)
    if cid is None or not model: return model or ''
    from .climodels import split_pick
    t, cfg, _ = _cfg(store, cid)
    m, e = split_pick(model)
    if m and m == str(cfg.get('light_model') or '').strip(): return ''
    return oc_name(model) if harness_of(cfg, t) == 'opencode' else model


def oc_name(model: str) -> str:
    "'m@low' as OpenCode names it: 'card/m-low', an entry of its own in the card's opencode.json carrying that effort (opencode_config)."
    from .climodels import split_pick
    m, e = split_pick(model)
    return f'card/{m}-{e}' if e else f'card/{m}'


def folder(cid: int) -> Path:
    from . import config
    d = config.home() / 'harness' / f'card-{int(cid)}'
    d.mkdir(parents=True, exist_ok=True)
    return d


def _provider(t: str, cfg: dict) -> tuple:
    """(base url, the header carrying the key ('' = a Bearer token), other headers, model) - read off llm.endpoint, the card's own calls; an
    Anthropic key's and the ChatGPT sign-in's from where their own calls go (llm.make_llm, chatgptauth)."""
    from . import llm
    from .climodels import split_pick
    m, _ = split_pick(cfg.get('model'))
    if t == 'anthropic': return 'https://api.anthropic.com/v1', 'x-api-key', {}, llm.named({**cfg, 'model': m})
    if t == 'chatgpt':
        from . import chatgptauth
        return chatgptauth.API, '', {}, m
    urls, headers, model = llm.endpoint(t, {**cfg, 'model': m}, _MARK)
    base = urls[0].split('?')[0].removesuffix('/chat/completions')
    keyed = next((k for k, v in headers.items() if _MARK in str(v)), '')
    return base, '' if keyed == 'Authorization' else keyed, {k: v for k, v in headers.items() if k != keyed}, model


def sign_in(t: str, cfg: dict, key: str) -> str:
    "What a card's endpoint takes as its key: the card's own - for the ChatGPT sign-in, its access token, renewed as its own calls renew it."
    if t != 'chatgpt': return key
    from . import chatgptauth
    return chatgptauth.access_token(cfg, key)


def _toml(v) -> str:
    if isinstance(v, bool): return 'true' if v else 'false'
    if isinstance(v, (int, float)): return str(v)
    if isinstance(v, dict): return '{ ' + ', '.join(f'{json.dumps(k)} = {_toml(x)}' for k, x in v.items()) + ' }'
    if isinstance(v, (list, tuple)): return '[' + ', '.join(_toml(x) for x in v) + ']'
    return json.dumps(str(v))             # a TOML basic string takes JSON's escapes


# features that reach OpenAI's own services: ChatGPT apps/connectors, the plugin marketplace, hosted image generation, tool suggestions,
# in-app updates, OpenAI's fast service tiers, skill dependencies fetched from the network. ONE TABLE for every Codex Taskuary starts - an AI
# card's harness and the owner's own Codex CLI (the owner, 2026-11-22: a Codex CLI agent called ChatGPT's Wallet app - "yes turn off")
# ...and of those, what HIS OWN Codex CLI starts without (the owner, 2026-11-22: "yes turn off" was for ChatGPT's apps and plugins - its
# picture tool and fast tier are his plan's to use, and an AI card closes them for the gateway alone)
OWNER_CLI_OFF = ('apps', 'plugins', 'remote_plugin')
CLOSED_FEATURES = {'apps': False, 'plugins': False, 'remote_plugin': False, 'image_generation': False, 'tool_suggest': False,
                   'in_app_updates': False, 'fast_mode': False, 'ultrafast_mode': False, 'skill_mcp_dependency_install': False,
                   # ...and its own browser and computer tools - Taskuary's browser is the one it drives, held where it runs. Its sub-agents
                   # and goals stay Codex's own (audit-in-the-way, deletion 8: Codex as Codex)
                   'plugin_sharing': False, 'recommended_plugins': False, 'browser_use_full_cdp_access': False,
                   'browser_use': False, 'browser_use_external': False, 'in_app_browser': False, 'computer_use': False}
# ...AND CODEX'S OWN BUNDLED SKILLS (imagegen, openai-docs, skill-creator, skill-installer: ~2.2k of skill index on every turn of every task, the
# review of 2026-11-23) - Codex's work in its own home, none of it a task's. For every Codex Taskuary starts, as OWNER_CLI_OFF; his own skills stay
OFF_KEYS = {'skills.bundled.enabled': False}
# ...BOTH IN THE CONFIG.TOML HIS OWN CODEX STARTS ON INSIDE THE WALL (sandboxsetup.codex_config), never only a session's: a key handed to one
# session (codex-acp's CODEX_CONFIG) left ChatGPT's apps listed and callable: its app-server runs on the file (the replay, 2026-12-09)
OWNER_KEYS = {**{f'features.{k}': False for k in OWNER_CLI_OFF}, **OFF_KEYS}
# ...AND A TOOL find_tools NAMES IS LISTED AT ONCE (agenttools.FOUND): Codex 0.170 lists a server's tools again on its list_changed only with
# this feature, still marked under development. ONE TABLE for every Codex Taskuary starts: his CLI's -c keys (agenttools.codex_args) and an AI
# card's own config.toml (walk 29, C: the card's Codex answered a found `calendar` "unsupported call", where his own Codex called it)
TOOL_KEYS = {'features.mcp_tool_list_changed': True, 'suppress_unstable_features_warning': True}
def tool_args() -> list: return [x for k, v in TOOL_KEYS.items() for x in ('-c', f'{k}={_toml(v)}')]


# ...AND EVERY TOOL OF OURS IS CALLED DIRECTLY, SO A CALL HELD AT HIS CARD HOLDS THE MODEL (locked rule 3). OpenAI's catalogue gives each of its
# models tool_mode "code_mode_only": its tools run inside a JavaScript cell that yields "Script running" after its yield_time_ms, so the model wrote
# on and ended its turn while the card waited (the owner's live app, 2026-12-02). No feature switches it off (code_mode_host, code_mode_only:
# measured, Codex 0.170) - the model's catalogue entry does. "direct", no deferred tool_search: ours are listed as functions, and a call is
# answered to the model only when it returns (Codex 0.170 against a stand-in endpoint: code cell handed "Script running" at 1s and the turn ended
# at 6s; direct handed the answer at 12s, when the server gave it). ONE ENTRY for every Codex: his own CLI (direct_catalog) and an AI card's (catalog)
# ...AND ON THE PLAIN RESPONSES API (walk 7, his own sign-in: every turn refused, "Function 'web.run' is reserved for use by this model and must
# match the configured schema"): on "responses lite" a direct model is sent Codex's web search as a function `web.run`, which OpenAI's API
# refuses; off it, the search goes as the API's own web_search tool and ours as their namespace (Codex 0.170, measured against a stand-in)
DIRECT = {'tool_mode': 'direct', 'supports_search_tool': False, 'use_responses_lite': False}
def direct_args() -> list:
    "The -c key that runs the owner's own Codex DIRECT (direct_catalog), on `codex exec` and over ACP alike (agenttools.codex_args) - [] where it cannot."
    return ['-c', f'model_catalog_json={_toml(f)}'] if (f := direct_catalog()) else []
def direct_catalog() -> str:
    """model_catalog_json for the owner's own Codex: the catalogue his Codex keeps ($CODEX_HOME/models_cache.json), else the one its binary
    ships, with every model DIRECT. '' where neither can be read - Codex then runs on its own catalogue."""
    from . import config
    from .climodels import codex_home
    try: ms = json.loads((codex_home() / 'models_cache.json').read_text(encoding='utf-8'))['models']
    except (OSError, ValueError, KeyError, TypeError):
        try: ms = bundled_all(where('codex', install=False) or 'codex')
        except Exception as e: logger.warning(f'harness: no Codex catalogue to call tools directly from - its tools run in code cells ({e})'); return ''
    f = config.home() / 'harness' / 'codex-direct.json'; f.parent.mkdir(parents=True, exist_ok=True)
    _write(f, json.dumps({'models': [{**m, **DIRECT} for m in ms if isinstance(m, dict)]}))
    return str(f).replace(chr(92), '/')


COMPACT_AT = 200_000   # tokens: past this a Codex chat is summarised before its next step


def codex_config(cid: int, name: str, base: str, model: str, window: int = 0, catalog: str = '') -> str:
    """config.toml for a card's own CODEX_HOME: the card as Codex's model provider, and every road out of this computer but the card's own
    endpoint closed - nothing reaches OpenAI. Each switch is named where it is set."""
    prov = f'card{int(cid)}'
    # Codex speaks only the Responses API; its Bearer token is read from the env at launch (the card's own header and key are the relay's to add)
    # ...and NEVER OpenAI's sign-in (requires_openai_auth, the default for a provider of one's own - said, so no Codex reads it otherwise)
    p = {'name': name, 'base_url': base, 'wire_api': 'responses', 'request_max_retries': 2, 'env_key': KEY_ENV, 'requires_openai_auth': False}
    top = {'model': model, 'model_provider': prov,
           # a model Codex has no metadata for warns on every run without it - None: a model of Codex's own catalogue, its window there
           **({} if window is None else {'model_context_window': int(window or 1_000_000)}),
           # ...and A LONG CHAT IS COMPACTED AT A FIXED SIZE, whatever the window (the owner, 2026-12-11: "add that of course so we compact"): told a
           # 1M window, Codex compacted only near its top, and every step of a long task sent the whole chat again
           'model_auto_compact_token_limit': COMPACT_AT,
           'check_for_update_on_startup': False,      # the update check (it asks GitHub / OpenAI for the latest release)
           'web_search': 'disabled',                  # hosted web_search is OpenAI's tool: the model's own search or Taskuary's web tools
           'forced_login_method': 'api',              # no ChatGPT login: the key in the env is the only sign-in
           **{k: v for k, v in TOOL_KEYS.items() if '.' not in k}}
    # ...and THE CARD'S MODELS IN CODEX'S OWN CATALOGUE (catalog): a model it has no entry for is run on fallback metadata and said as
    # "Warning: Model metadata for <model> not found" above every answer in the chat
    if catalog: top['model_catalog_json'] = catalog.replace(chr(92), '/')
    tables = {
        'analytics': {'enabled': False},              # analytics upload
        'feedback': {'enabled': False},               # /feedback upload of logs
        'otel': {'exporter': 'none', 'trace_exporter': 'none', 'metrics_exporter': 'none', 'log_user_prompt': False},   # telemetry / OTEL
        'features': {**CLOSED_FEATURES, **{k.split('.', 1)[1]: v for k, v in TOOL_KEYS.items() if k.startswith('features.')}},
        'skills.bundled': {k.split('.')[-1]: v for k, v in OFF_KEYS.items()},
        'shell_environment_policy': {'exclude': [KEY_ENV]},     # the key never reaches a command the agent runs
        f'model_providers.{prov}': p,
        # ...and NO [windows] SANDBOX OF CODEX'S OWN: on Windows every agent runs inside Taskuary's wall, which is the sandbox (sandbox_win), and
        # with none of its own Codex asks to run each command - so every one reaches the gate, as it would with no wall (agenttools.codex_args)
    }
    out = [f'# Written by Taskuary for AI card {int(cid)} - rewritten on each start. The key is read from ${KEY_ENV}, never stored here.']
    out += [f'{k} = {_toml(v)}' for k, v in top.items()]
    for t, kv in tables.items(): out += ['', f'[{t}]', *(f'{k} = {_toml(v)}' for k, v in kv.items())]
    return '\n'.join(out) + '\n'


ASKED, HELPERS = ('bash', 'edit', 'webfetch', 'external_directory'), ('general', 'explore')      # the steps OpenCode asks of, its own helper agents
QUIET = 180             # seconds OpenCode waits on a call of ours that says nothing
def opencode_config(name: str, base: str, model: str, strong: str, chosen: str = '', t: str = '', sizes: dict = None) -> dict:
    """opencode.json for a card: the card as its one provider - in the API its kind speaks, Anthropic's Messages or chat completions - its
    models with the efforts the gears ask for, and its own roads out closed (sharing, auto-update) - the rest is closed by its environment (row)."""
    opts = {'baseURL': base, 'apiKey': f'{{env:{KEY_ENV}}}'}
    npm, effort = ('@ai-sdk/anthropic', 'effort') if t == 'anthropic' else ('@ai-sdk/openai-compatible', 'reasoningEffort')
    # ...each model once as itself and once per effort (oc_name), so a gear is a model name - the one thing its command line takes
    models = {}
    for m in dict.fromkeys(x for x in (model, strong, chosen) if x):
        # ...and its own size (`sizes`: model -> (context, output) tokens): told none, OpenCode never compacts and asks every model for 32,000
        ctx, out = (sizes or {}).get(m) or (0, 0)
        one = {'tool_call': True, **({'limit': {'context': ctx, 'output': out}} if ctx or out else {})}
        models[m] = {'name': m, **one}
        models.update({f'{m}-{e}': {'id': m, 'name': f'{m} ({e})', **one, 'options': {effort: e}} for e in ('low', 'medium', 'high')})
    return {'$schema': 'https://opencode.ai/config.json', 'model': f'card/{model}',
            'provider': {'card': {'npm': npm, 'name': name, 'options': opts, 'models': models}},
            'enabled_providers': ['card'],     # no other provider is loaded
            # ...EACH STEP IS ASKED OF TASKUARY FIRST (gate.answerer), as on every road: OpenCode's own default runs them all unasked
            # ...but a helper's ask is never passed on and hangs its turn (1.18.25): its helpers read and answer, and the agent that is asked acts
            'permission': {**dict.fromkeys(ASKED, 'ask'), 'task': {'*': 'deny', **dict.fromkeys(HELPERS, 'allow')}},
            'agent': {a: {'permission': dict.fromkeys((*ASKED, 'doom_loop'), 'deny')} for a in HELPERS},
            'tools': {'websearch': False},     # its web search goes to Exa: Taskuary's own web tools search through the card instead
            'share': 'disabled',               # session sharing uploads to opencode.ai
            # ...a call of Taskuary's waits at its card as long as his press may take: this is its longest SILENCE, and a held call is never silent
            # (server.HELD_BEAT). Days of it, and a call whose connection broke was waited for days, his line and his press unheard
            # ...and a no is that step's answer, never the end of the turn (OpenCode's default stops there, and says it finished)
            'experimental': {'mcp_timeout': QUIET * 1000, 'continue_loop_on_deny': True},
            'autoupdate': False}               # the update check


def _write(path: Path, text: str):
    if not path.exists() or path.read_text(encoding='utf-8') != text: path.write_text(text, encoding='utf-8')


_BUNDLED: dict = {}


def bundled(cmd: str) -> dict:
    """Codex's own first catalogue entry - the one it falls back to for a model it does not know, its base instructions included."""
    return bundled_all(cmd)[0]
def bundled_all(cmd: str) -> list:
    "The catalogue Codex's binary ships (`codex debug models --bundled`: nothing is fetched). Read once per binary."
    import os, subprocess
    key = (cmd, os.path.getmtime(cmd) if os.path.exists(cmd) else 0)
    if key not in _BUNDLED:
        from . import config
        empty = config.home() / 'harness' / 'empty-home'; empty.mkdir(parents=True, exist_ok=True)       # never the owner's own ~/.codex
        from . import spawn
        out = spawn.run([cmd, 'debug', 'models', '--bundled'], capture_output=True, text=True, encoding='utf-8', timeout=60,
                             stdin=subprocess.DEVNULL, env={**os.environ, 'CODEX_HOME': str(empty)}).stdout
        _BUNDLED[key] = json.loads(out)['models']
    return _BUNDLED[key]


# CODEX'S BASE INSTRUCTIONS, BUT ONE SENTENCE (walk 35, D5/D9): "start with a message in the `commentary` channel" before calling tools, which a
# card's model wrote above every card as "I'll look up the tools ...". The rest stays Codex's, on a general task as on a coding one
COMMENTARY = re.compile(r"If the user's request requires calling tools, start with a message in the `commentary` channel\. ?")
def own(text: str) -> str: return COMMENTARY.sub('', text)
def own_entry(m: dict) -> dict:
    "A catalogue entry with `own` instructions: its base_instructions and its model_messages' template."
    out = {**m, **({'base_instructions': own(m['base_instructions'])} if isinstance(m.get('base_instructions'), str) else {})}
    if isinstance(mm := m.get('model_messages'), dict) and isinstance(mm.get('instructions_template'), str):
        out['model_messages'] = {**mm, 'instructions_template': own(mm['instructions_template'])}
    return out


def catalog(cmd: str, models: list, window: int) -> dict:
    """model_catalog_json for a card: each of its models as Codex's own fallback entry - the same instructions, tools and shell it ran on
    unnamed - named, with the card's context window, and none of OpenAI's own service: no fast tiers, no hosted search, no code mode."""
    t = bundled(cmd)
    # ...AND TOLD WHAT IT IS (the HIPAA walk, 2026-11-23: a gateway's own model read "You are Codex, an agent based on GPT-6"): the instructions
    # stay Codex's - how its tools are driven - with its first line naming the model it is
    said = lambda m, x: own(re.sub(r'^You are Codex, an agent based on [^.]*\.', f'You are {m}, an agent running in Codex.', str(x))) if isinstance(x, str) else x
    msgs = lambda m: {**t['model_messages'], 'instructions_template': said(m, t['model_messages'].get('instructions_template'))} \
        if isinstance(t.get('model_messages'), dict) else t.get('model_messages')
    one = lambda i, m: {**t, 'slug': m, 'display_name': m, 'priority': i + 1, 'visibility': 'list', 'context_window': window,
                        'max_context_window': window, 'service_tiers': [], 'additional_speed_tiers': [],
                        'upgrade': None, 'availability_nux': None, **DIRECT,
                        'experimental_supported_tools': [],
                        **({'base_instructions': said(m, t['base_instructions'])} if 'base_instructions' in t else {}),
                        **({'model_messages': msgs(m)} if 'model_messages' in t else {})}
    return {'models': [one(i, m) for i, m in enumerate(models)]}


def row(store, name: str, chosen: str = '') -> dict | None:
    """The agent row `cli:card-<id>` runs (agents.agent_row): the card's harness CLI, its gears in the card's models, and its environment.
    None for any other name, or a card whose harness cannot run here. `chosen`: a model of the card's he picked for this run - listed in the
    harness's own models beside the gears' (walk 20: the chooser's claude-sonnet-5-5 was no model Codex offered, and the run took the card's)."""
    cid = card_id(name)
    if cid is None: return None
    t, cfg, _ = _cfg(store, cid)
    if not t: return None
    h = harness_of(cfg, t)
    if not (cmd := where(h, install=False)) or outdated(h, cmd): return None      # ...never started on settings it is too old for
    from . import config, relay
    from .clis import preset_args
    from .climodels import split_pick
    # ...a ChatGPT card with no model picked runs the one its Codex itself falls back to (bundled: nothing is fetched)
    model, srv = _provider(t, cfg)[3] or str(bundled(cmd).get('slug') or ''), config.load()['server']
    base = relay.base(srv, cid)            # ...the relay, which sends on to the card's own address (_provider) masked
    e = split_pick(cfg.get('model'))[1]
    from .brainroute import strong_of
    strong = strong_of(store, f'connector:{cid}')
    quick, normal, hard = gears(f'{model}@{e}' if e else model, strong)
    chosen = split_pick(chosen)[0] if chosen else ''
    d, label = folder(cid), f'{(store.get_connector(cid) or {}).get("Name") or t} (card {cid})'
    # ...WRITTEN ONCE PER WHAT IT SAYS (2026-12-03): every brain lookup asks whether a card runs here (why_not), and each built Codex's whole
    # catalogue, read both files back and compared them - a sixth of a task open's server time. The same card, binary and settings, with its
    # files as they were left, is the same row
    from . import llm
    runs = [m for m in dict.fromkeys((model, split_pick(strong)[0], chosen)) if m]
    of = lambda said: {m: said[m] for m in runs if m in said}            # ...the size of each model it may run, as its provider's list states it
    key = (h, _stamp(cmd), json.dumps(cfg, sort_keys=True, default=str), model, base, strong, chosen, label, str(d), relay.token(srv, cid), str(of(llm.sizes(store, cid, ask=False))))
    if (hit := _ROWS.get(cid)) and hit[0] == key and hit[1] == _mtimes(hit[2]): return dict(hit[3])
    if h == 'codex':
        home = d / 'codex'; home.mkdir(exist_ok=True)
        # ...THE CHATGPT SIGN-IN'S MODELS ARE CODEX'S OWN: its catalogue's entries and their windows stand, each called directly (DIRECT)
        plan = t == 'chatgpt'
        # ...the card's own number, else the smallest its models' list states - one window for all it may run: told a million for a smaller one,
        # Codex never compacts in time - else a million
        window = int(cfg.get('context_window') or 0) or (None if plan else min((c for c, _ in of(llm.sizes(store, cid)).values() if c), default=1_000_000))
        cat = home / 'models.json'
        try: _write(cat, json.dumps({'models': [{**own_entry(m), **DIRECT} for m in bundled_all(cmd)]} if plan else
                                    catalog(cmd, [x for x in dict.fromkeys((model, split_pick(hard)[0], chosen)) if x], window)))
        except Exception as e: cat = None; logger.warning(f'harness: no model catalogue for card {cid} - Codex says its fallback warning ({e})')
        _write(home / 'config.toml', codex_config(cid, label, base, model, window, str(cat) if cat else ''))
        # ...AND READ BY THIS CODEX FIRST (_UNREAD): settings it cannot read are dropped whole, and it would run on OpenAI with no sign-in
        if (bad := _unreadable(cmd, home)): _UNREAD[cid] = f'it could not read its settings: {bad}'; return None
        _UNREAD.pop(cid, None)
        env = {'CODEX_HOME': str(home)}
    else:
        strong = split_pick(strong)[0]
        f = d / 'opencode.json'
        said = of(llm.sizes(store, cid)); window = int(cfg.get('context_window') or 0)
        sizes = {m: (window or said.get(m, (0, 0))[0], said.get(m, (0, 0))[1]) for m in runs}
        _write(f, json.dumps(opencode_config(label, base, model, strong, chosen, t, sizes), indent=2))
        # ...AND ITS PLUGIN PACKAGE IS NOT FETCHED EITHER: OpenCode installs @opencode-ai/plugin into its config folder as it starts, on its one thread - a
        # card's first task stood silent for 80 s (1.19.6). npm reads this file in that folder alone: a command the agent runs keeps its network
        (d / 'config' / 'opencode').mkdir(parents=True, exist_ok=True); _write(d / 'config' / 'opencode' / '.npmrc', 'offline=true\n')
        quick, normal, hard = (oc_name(x) for x in (quick, normal, hard))
        # its own config and data folders, so the owner's other providers and sign-ins are not loaded, and nothing is fetched for them
        env = {'OPENCODE_CONFIG': str(f), 'XDG_CONFIG_HOME': str(d / 'config'), 'XDG_DATA_HOME': str(d / 'data'),
               'XDG_STATE_HOME': str(d / 'state'), 'XDG_CACHE_HOME': str(d / 'cache'),
               'OPENCODE_DISABLE_AUTOUPDATE': '1',          # the update check
               'OPENCODE_DISABLE_MODELS_FETCH': '1',        # models.dev catalogue download
               'OPENCODE_DISABLE_LSP_DOWNLOAD': '1',        # language servers fetched from the network
               'OPENCODE_DISABLE_DEFAULT_PLUGINS': '1',     # plugins installed from npm
               'OPENCODE_DISABLE_CLAUDE_CODE': '1'}         # the owner's ~/.claude prompts and skills are not read into a card's agent
    env[KEY_ENV] = relay.token(srv, cid)
    prof = {'cmd': cmd, 'args': preset_args(h), 'model': normal, 'light_model': quick, 'strong_model': hard, 'env': env, 'card': cid}
    out = {'Name': name, 'Kind': 'general', 'Runner': 'cli', 'Config': json.dumps(prof)}
    files = [home / 'config.toml', home / 'models.json'] if h == 'codex' else [f]
    if (m := _mtimes(files)): _ROWS[cid] = (key, m, files, out)
    return dict(out)


_ROWS: dict = {}                         # card -> (what its row was made of, its files' mtimes, those files, the row)
def _mtimes(files) -> tuple:
    try: return tuple(os.stat(p).st_mtime_ns for p in files)
    except OSError: return ()


def line(store, c: dict) -> dict | None:
    """What an AI card says of its agent's harness, for the card: {harness, choices, line, install, installed, installable, updatable} - its
    choices the harnesses that speak its API (speaks). A READ: what the card's last look found (known) - the look, and an active card's
    install of its harness, are the kept lists' clock's (look_all_soon), never the card list's request (2026-12-08).
    THE CARD'S OWN PRESS (the owner, 2026-12-01: "If something doesn't work you go to card to try to reinstall"): Install where its harness is
    not here, Update where it is - the one installer every CLI card presses (cliinstall); its tasks wait for it, never run around it."""
    from . import llm, cliinstall
    if c.get('Type') not in llm.AI_TYPES: return None
    try: cfg = json.loads(c.get('ConfigJson') or '{}')
    except ValueError: cfg = {}
    h = harness_of(cfg, c.get('Type'))
    on = bool(c.get('Active') and (c.get('HasSecret') or c.get('Type') == 'ollama'))
    p = where(h, install=False)
    st = cliinstall.state()
    bad = known(store, c['ConnectorId']) if on and p else ''
    # ...the picker's box already names the harness under its label "Runs through", and the press beside it names it again - the line
    # under it says only what neither does (the design walk, 2026-11-20: the harness said three times)
    if st.get('phase') == 'installing' and st.get('name') == h:
        said = f"{'Updating' if st.get('verb') == 'update' else 'Installing'} it now - this card's tasks start once it is ready."
    elif not on: said = 'It starts once this card is on.'
    elif bad.startswith('outdated:'): said = f"{LABEL[h]} {bad[9:]} is too old for {c.get('Name') or 'this card'} - needs {'.'.join(map(str, MIN[h]))} or newer. This card's tasks wait until it is updated."
    elif bad: said = f"It could not start here ({bad.strip().rstrip('.')[:200]}) - this card's tasks wait until it runs."
    elif p: said = 'Pointed at this card - nothing goes anywhere else.'
    elif cliinstall.plan(h): said = "Not on this computer yet - this card's tasks wait until it is installed."
    else: said = f"It can't be installed here ({cliinstall.why_not(h)}) - this card's tasks wait until it runs."
    return {'harness': h, 'choices': [{'value': k, 'label': LABEL[k]} for k in speaks(c.get('Type'))], 'line': said, 'install': h, 'label': LABEL[h],
            'installed': bool(p), 'installable': bool(cliinstall.plan(h)), 'updatable': bool(p and cliinstall.update_plan(h)), 'fault': bool(bad)}
