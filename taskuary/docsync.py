"""Operator-doc automation: the docs are the agents' constitution, so connector changes
write themselves in. Two mechanisms, both non-destructive to hand-written prose:
- a marker-fenced 'Connected systems' block in SOUL.md, rebuilt on every connector/source
  change (only the fenced block is touched);
- the GitHub repository map: discovery only ADDS lines for
  repos missing from the doc, so per-repo notes the owner wrote are preserved.
"""
import json, re
from . import shipped

CONN_START, CONN_END = '<!-- connections:start -->', '<!-- connections:end -->'
PROJECT_START, PROJECT_END = '<!-- projects:start -->', '<!-- projects:end -->'
REPO_MAP_HEADER = '## Repository map'
BLURB_CHARS = 600       # one routing-table entry, whole (triage.REPO_ABOUT is the same size).
                        # Models overrun the two-sentence brief by half and the coverage list is the
                        # half they overrun INTO, so the budget fits the answer rather than docking it.
# The poller's own map, not a second copy of it. This used to be a hand-kept duplicate that
# stopped at monday, so every connector added after it (gitlab, azdo, linear, trello, notion,
# sentry, pagerduty, aws, azure, and now clickup/todoist) was invisible to the agents: their
# sources never made it into the SOUL.md 'Connected systems' block.
from .channels import CH2SRC
from . import aiusage


# The tool blurb used to say "create/update things in it as the work needs" - and an agent
# handed that read it as licence to open a GitHub issue for every task it worked, duplicating
# a tracker that already exists. The licence now follows the agent_issues_enabled setting.
ROLE_TEXT = {'trigger': 'inbound trigger — new items land on the timeline and go through triage',
             'report': 'scheduled report source'}
TOOL_TEXT = {'0': 'yours to read, and to create/update things in ONLY when the task explicitly '
                  'asks for it — never issues or tracker items for your own work: the task is the record',
             '1': 'yours to use — read from it and create/update things in it as the work needs'}

def role_text(store, role):
    if role == 'tool': return TOOL_TEXT['1' if store.github_permissions()[0] else '0']
    return ROLE_TEXT.get(role)


def sync_connections(store, actor='system'):
    from .store import roles_of
    from . import reports
    doc = store.get_doc('soul') or ''
    if CONN_START not in doc or CONN_END not in doc: return
    srcs = store.list_sources()
    lines = []
    connectors = store.list_connectors()
    type_counts = {c['Type']: sum(x['Type'] == c['Type'] for x in connectors) for c in connectors}
    for c in connectors:
        if not c['Active']: continue
        mine = [s['Address'] for s in srcs
                if s['Channel'] == CH2SRC.get(c['Type']) and s['Active']
                and (s.get('ConnectorId') in (None, c['ConnectorId']))]
        # what each connection IS to the agents, not just that it exists
        what = '; '.join(role_text(store, r) for r in ('trigger', 'tool', 'report') if r in roles_of(c) and (r != 'tool' or _kinds(c)))
        name = c['Name'] + (f" [connector id {c['ConnectorId']}]" if type_counts[c['Type']] > 1 else '')
        if mine: lines.append(f"- {name}: {', '.join(sorted(mine)[:12])}" + (f" — {what}" if what else ''))
        elif what: lines.append(f"- {name} — {what}")
    for s in srcs:
        if s['Channel'] != 'report' or not s['Active']: continue
        cfg = json.loads(s.get('ConfigJson') or '{}')
        sched = reports.schedule_words(cfg)
        lines.append(f"- Report \"{cfg.get('title') or s['Address']}\" ({cfg.get('type', 'rest')}, {sched})")
    # the tool role is only real if the agents know how to reach it - spell out the call, with the types THIS install's cards run.
    # It listed the whole registry - some 200 types (QuickBooks, Epic, Stripe...) to an owner who had connected WhatsApp - and
    # `.replace('{auth}', ...)` bound to the last literal only, so the agents read a literal {auth} in the URL (the 2026-11-08 audit, F8)
    if (have := tool_cards(store)):
        from . import config
        srv = config.load().get('server') or {}
        auth = ' (header X-Taskuary-Token)' if srv.get('token') else ''
        kinds = '|'.join(sorted({k for _, ks in have for k in ks}))
        lines.append(f"- To USE one of the systems above, POST http://{srv.get('host', '127.0.0.1')}:{srv.get('port', 7787)}/api/tools/run{auth} "
                     f'with {{"type": "{kinds}", ...}} - saved credentials are filled in for you; if several cards have that type, pass '
                     f'"connector_id": <the id named above>; a read\'s raw output comes back, and a write waits on the task for his press.')
    block = '\n'.join(lines) or '_(no connections yet — add them in the Connections tab)_'
    head, rest = doc.split(CONN_START, 1)
    _, tail = rest.split(CONN_END, 1)
    new = f'{head}{CONN_START}\n{block}\n{CONN_END}{tail}'
    if new != doc: store.save_doc('soul', new, actor)


def _kinds(c):
    "The TOOL types a card runs, by name - never the card's own type when its tools are named apart from it (agent_systems)."
    from .reports import REGISTRY, card_of
    from .remotemcp import MCPS
    # ...AND A VENDOR'S MCP SERVER IS REACHED BY THE ONE MCP TOOL (reports.runs_on): Taskuary holds its sign-in and tool_run judges each call,
    # yet 71 such cards were listed "no run_system tools" and found by no name - a catalogue row is a tool, with no code of its own
    return sorted(t for t in REGISTRY if card_of(t) == c['Type'] and not t.startswith('_')) or (['mcp'] if c['Type'] in MCPS else [])

# THE WAY IN TO A CARD THAT RUNS NO TOOL, SAID ONCE, FROM WHAT THE CATALOGUE SAYS IT IS (design flaw #4: a connected tracker or chat was
# found by no name and listed with nothing of how its work is reached, so its agent asked him or read the source) - for list_systems,
# find_tools and a wrong call alike
def way_in(t: str) -> str:
    "How an agent reaches a card of type `t` that runs no run_system tool - '' where the catalogue says nothing of it."
    from .assistant_bots import KINDS as private_bots
    from .connectorcatalog import by_type, source_types
    from .mailboxread import KINDS, TOOL
    from .meetings import KEYED as MEETING_CARDS
    from .outbound import MAILBOXES
    from .store import DEFAULT_ROLES
    cat = by_type(t) or {}
    if t in private_bots:
        return 'a private chat with the owner’s Assistant, with nothing of its own to read'
    if cat.get('preset'): return way_in(cat['preset']['type'])           # ...a mailbox preset is the card it fills in
    if t in MAILBOXES:
        return f"a mailbox: {f'its mail is read with {TOOL}; ' if t in KINDS else ''}an email from it is propose (kind email) with `from` set to its address"
    if t in MEETING_CARDS: return 'it brings finished meetings in, each kept on its task with its transcript (search_messages)'
    if t in source_types() or 'trigger' in DEFAULT_ROLES.get(t, '') or cat.get('replies'):
        return 'it brings work in, kept on its tasks (search_messages); an answer on it is propose (kind reply)'
    if str(cat.get('group') or '').startswith(('AI', 'Agent tools')) and not _kinds({'Type': t}): return 'it runs for the agents, with nothing of its own to read'
    return ''

def tool_cards(store, tid=None) -> list:
    """[(card, its tool types)] for every card that is on, an agent tool, and runs at least one tool. `tid`: only those the agent on that
    task may use - its profile's and the untagged ones (workstreams.may_use)."""
    from .store import roles_of
    from .workstreams import may_use
    from .connectorcatalog import SIGNED_IN, state
    # ...SIGNED IN, as the page and triage say it (connectorcatalog.connected): every card is a tool by default now, and one switched on and
    # never signed in was listed to the agent as one it could post to
    srcs = store.list_sources() if hasattr(store, 'list_sources') else ()
    return [(c, k) for c in store.list_connectors() if c['Active'] and 'tool' in roles_of(c) and (k := _kinds(c))
            and state(c, srcs)['state'] in SIGNED_IN and may_use(store, tid, c['ConnectorId'])]

# WHERE A CARD POINTS IS SAID WITH IT (a replayed task, 2026-12-09: an agent read a failing app's database by name on one system, was listed
# "SQL Server (connector_id 8) - tools: mssql" with nothing of which server or database that card opens, and handed the owner a check on
# rows it could have read). What the card's own saved connection names (reports.CONNECTION_KEYS - the fields no call may give, so nothing
# else says them), never a secret (connectorcatalog.map_secrets), each a short name as he typed it.
def reaches(c: dict) -> str:
    "Where card `c` points - 'server sql.northwind.example, database ops' - from its saved connection; '' where it names no place."
    return at_words(place(c['Type'], _cfg(c)))
def at_words(where: dict) -> str: return ', '.join(f"{k.replace('_', ' ')} {v}" for k, v in (where or {}).items())
def _cfg(c: dict) -> dict:
    try: cfg = json.loads(c.get('ConfigJson') or '{}')
    except (TypeError, ValueError): cfg = {}
    return cfg if isinstance(cfg, dict) else {}
def place(t: str, cfg: dict) -> dict:
    "{field: value} of where `cfg` - a card of type `t`'s saved connection, or a call to it - points: its short connection fields, never a secret."
    from .reports import ASKED, CONNECTION_KEYS
    from .connectorcatalog import map_secrets, secret_keys
    said = map_secrets(cfg, lambda _: None, secret_keys(t)) if isinstance(cfg, dict) else {}
    short = lambda v: isinstance(v, (str, int)) and not isinstance(v, bool) and 0 < len(' '.join(str(v).split())) <= 80
    return {k: ' '.join(str(v).split()) for k, v in said.items() if k in CONNECTION_KEYS and k not in ASKED.get(t, ()) and k != 'connector_id' and short(v)}
# ...AND A CALL THAT NAMES ANOTHER PLACE IS NOT THE CARD'S (the owner, 2026-12-14: "Why does the agent not ask me to add it no?" - one SQL Server
# card pointed at a local server, a task needed a database on another, and a call naming that server had it dropped and ran on the card's own):
# the card of its type that points where the call says, matched on every field the call names
def named_place(t: str, body: dict, cards=()) -> dict:
    """Where call `body` to tool `t` says it reads (place) - by the fields `cards` (his of its kind) name of their own place; {} where it names
    none, the card's own place then its card's. A field no card of its kind keeps is no other place of it (an Azure call's subscription)."""
    from .reports import ASKED, card_of
    kept = {k for c in cards for k in place(c['Type'], _cfg(c))}
    got = {k: v for k, v in place(card_of(t), body or {}).items() if k not in ASKED.get(t, ()) and (k in kept or k in WHO)}
    return got if set(got) - set(WHO) else {}
# ...WHERE, never as whom or how: a username or a sign-in kind a call carries (read off a project's settings) is no other place - it is the card
# that signs in, and the Connect card's filling for a new one
WHO = ('username', 'user_id', 'sender_id', 'auth')
def where_of(t: str, cfg: dict) -> dict: return {k: v for k, v in place(t, cfg).items() if k not in WHO}
def points_at(c: dict, want: dict) -> bool:
    "Does card `c` point where `want` (place of a call; any other field of it aside) says - each field it names the card's own, case aside?"
    have, want = place(c['Type'], _cfg(c)), where_of(c['Type'], want)
    return bool(want) and all(str(have.get(k, '')).casefold() == str(v).casefold() for k, v in want.items())
def card_head(c: dict) -> str:
    "One connected card as every listing names it: its name, connector_id, Authority, and where it points (reaches)."
    from . import scopes
    from .connectorcatalog import by_type
    name = c.get('Name') or (by_type(c['Type']) or {}).get('title') or c['Type']
    return f"{name} (connector_id {c['ConnectorId']}, authority {scopes.scope_of(c)})" + (f' - its connection: {w}' if (w := reaches(c)) else '')

def choices(cards) -> str:
    "Several cards of one type as a call picks between them: '8 (Reporting, server sql.northwind.example) or 9 (Payroll)'."
    return ' or '.join(f"{c['ConnectorId']} ({', '.join(filter(None, [c.get('Name') or c['Type'], reaches(c)]))})" for c in cards)

def other_roads(store, conn, tid=None) -> str:
    """What else of the service of `conn` is connected and this task's to use, with what each runs - '' for none. Said with a call that did not
    run: a service with an API card and an MCP server's was given up on, or taken to its website, when the first of them said no."""
    from .connectorcatalog import service
    from .remotemcp import MCPS
    from .store import roles_of
    from .workstreams import may_use
    on = [c for c in store.list_connectors() if conn and c['ConnectorId'] != conn['ConnectorId'] and service(c['Type']) == service(conn['Type']) and c.get('Active')
          and ('tool' in roles_of(c) or c['Type'] in MCPS and (c.get('HasSecret') or c.get('Secret'))) and (not tid or may_use(store, tid, c['ConnectorId']))]
    return f"Also connected: {'; '.join(f'{choices([c])} runs {chr(44).join(_kinds(c))}' for c in on if _kinds(c))}." if any(_kinds(c) for c in on) else ''

def data_cards(store) -> list:
    "The tool cards that hold the owner's own data - every one but the Hub's, which is notes, not figures (general.NUMBER_LINE)."
    return [c for c, _ in tool_cards(store) if c['Type'] != 'handbook']


def agent_systems(store, tooled: bool = True, tid=None) -> str:
    """The owner's systems a WORKING agent may use, each with its Authority, and the call that reaches them. SOUL.md's
    list is triage's; a general agent never read it, so it was told to use /api/tools/run and shown nothing to use it on
    (2026-10-05). '' when no connection is an agent tool. `tid`: the task it works - what it is told it has is what the wall lets it use
    (workstreams.may_use; walk 25: Harbor's agent was listed Northwind's mailbox, Outlook and QuickBooks as its own)."""
    from .outbound import mailboxes
    # the TOOL types each card runs, by name: a card's own type is not one when its tools are named apart from it - the Hub card
    # is `handbook` and its tools handbook_search/..., so "type handbook" came back "unknown tool type" (2026-10-05). A card with
    # no tool at all is not listed as one: the Gmail card read "tools: gmail" and the agent sending from it got "unknown tool type:
    # gmail" (TQ-1354) - a mailbox is sent FROM with propose (kind email), named below
    tools = tool_cards(store, tid)
    boxes = mailboxes(store, tid)
    # ...said by the one road the session has (the agent walk, 2026-11-10): the tool and the command stood side by side
    how = 'propose (kind email) with `from` set to one' if tooled else '`taskuary --draft "<text>" --to <address> --subject "<subject>" --from <one of them>`'
    # ...AND READ, EACH ITSELF, BY THE ONE MAILBOX READ (mailboxread; his live task, 2026-12-02: listed "tools: calendar, onedrive_save", the
    # connected Outlook read as no way into its own mail, and the agent handed him a browser sign-in to it)
    from .mailboxread import TOOL, boxes as readable
    reads = {c['ConnectorId'] for _, c in readable(store, tid)} if tooled else set()
    said = lambda m: f"{m['address']} ({m['kind']}{', read with ' + TOOL if m['connector_id'] in reads else ''})"
    mail = ('MAILBOXES you can send FROM (an email waits for the owner\'s Send): ' + ', '.join(map(said, boxes))
            + f' - {how}; they are no system\'s tools.') if boxes else ''
    # ...AND THE ACCOUNTS ITS BROWSER CAN SIGN IN TO (ledger.accounts): one task's sign-up is the next task's inbox
    from . import ledger
    try: kept = ledger.accounts(store)
    except Exception: kept = ''
    from .workstreams import elsewhere
    from . import chatread
    chats = {k[0]: c for k, c in chatread.sources(store, tid).items()}
    history = '\n'.join(f"- {card_head(c)} - tools: " + (f"{chatread.TOOL} (live chat history)" if tooled else
                        f"taskuary --search WORDS --live-chat {cid}") for cid, c in chats.items())
    mail = '\n'.join(x for x in (mail, history, kept, act_cards(store, tid), elsewhere(store, tid)) if x)
    if not tools: return mail
    # ...each as it stands now (agenttools.stands: its state, last error and read, what is set on it) - one answer for whether it works
    from .agenttools import stands
    from .dependents import picks
    srcs, got = store.list_sources() if hasattr(store, 'list_sources') else (), picks(store)
    # ...EVERY WAY INTO ONE SYSTEM SAID AS ITS (the owner, 2026-12-19: "one connector you can connect in multiple ways"): its vendor's MCP server
    # names the system it is a way into, and a card whose system has a command-line tool says it - every way in under the one Authority
    from .connectorcatalog import by_type, system_of
    def way(c):
        cat = by_type(c['Type']) or {}
        if cat.get('mcp') and system_of(c['Type']) != c['Type']: return f" - a way into {(by_type(system_of(c['Type'])) or {}).get('title') or system_of(c['Type'])}"
        return f" - `{cat['cli']['name']}` in your shell runs signed in with it" if cat.get('cli') else ''
    lines = [f"- {card_head(c)}{way(c)} - now: {stands(c, srcs, got)} - tools: {', '.join(k)}"
             + (f"; its mail itself, any folder and dates: {TOOL}" if c['ConnectorId'] in reads else '') for c, k in tools]
    # ...BY THE ONE ROAD THE SESSION HAS (the recorded walk, 2026-11-12: a session with Taskuary's tools read "Call one: curl ..." too, ran the
    # curl, and the shell gate held it as data sent to a web address - an Approve card for a read of the owner's own database)
    call = ('Each is a tool by that name, with its fields' if tooled else
            'Call one: curl -s -X POST "$TASKUARY_URL/api/tools/run" -H "X-Taskuary-Token: $TASKUARY_TOKEN" '
            '-H "Content-Type: application/json" '
            '-d \'{"type": "<one of its tools>", "connector_id": <id>, "task_id": \'"$TASKUARY_TASK"\', ...}\'')
    return ('YOUR SYSTEMS (the owner\'s connections you may use)\n' + '\n'.join(lines) + '\n' + (mail + '\n' if mail else '') +
            call + ' - saved credentials are filled in for you.\n'
            # the owner, 2026-10-25: never sent without their press - so the agent is told the call waits, not that it failed
            # ...and a change above a card's Authority is the same wait (server.tool_run): one road, so the agent is never told to
            # write a TASKUARY-PROPOSE line for what its own call already files
            "A call that changes anything on a system - a write, a send, a post, a payment, an MCP tool not marked read-only - waits on "
            "the task as his card; a read runs at once.")


# A CONNECTOR'S OWN MANUAL, BY ITS NAME (his live log, 2026-11-30: asked to run SQL on his company database, his Codex agent called find_tools
# "mssql", "SQL Server" and "Microsoft SQL Server mssql tool description fields" and each time read run_system's generic manual - `type` and
# `connector_id`, nothing of what the SQL Server tool takes - then went to its shell). Every tool type's executor says what it takes in its own
# docstring, `{"query": "SELECT ...", "max_rows": 200} - what it does` (232 of 269; a keyed API's is written by apireads.runner); the rest
# take what their card's act declares (connectorcatalog `actions`). One builder reads them for every card; what a call may not say - where
# the credentials go (reports.CONNECTION_KEYS) - is left out, as tool_run strips it.
_KINDS = {int: 'number', float: 'number', bool: 'yes/no', list: 'list', dict: 'object', str: 'text'}
def _split(s: str) -> list:
    "`s` cut at its top-level commas: one part a field, its brackets, braces, parentheses and quotes kept whole."
    out, cur, depth, q = [], '', 0, False
    for ch in s:
        if ch == '"': q = not q
        elif not q and ch in '[{(': depth += 1
        elif not q and ch in ']})': depth -= 1
        if ch == ',' and not q and depth == 0: out.append(cur); cur = ''
        else: cur += ch
    return [x for x in [*out, cur] if x.strip()]
def _block(d: str) -> tuple:
    "(the first {...} of `d`, `d` without it) - ('', d) where it has none."
    if (i := d.find('{')) < 0: return '', d
    depth = 0
    for j, ch in enumerate(d[i:], i):
        depth += {'{': 1, '}': -1}.get(ch, 0)
        if not depth: return d[i:j + 1], (d[:i] + d[j + 1:])
    return '', d
def tool_fields(t: str) -> tuple:
    """(what tool type `t` does, [(field, its kind, a sample)]) - the fields its card's declared act lets an agent give, from the one catalogue
    (walk 42: Bluesky's docstring named its words alone, its post card a picture too), else read off its executor's own docstring; a field
    a call may not give (the card's connection: reports.CONNECTION_KEYS) left out."""
    from .reports import REGISTRY, CONNECTION_KEYS, ASKED, PLACED
    from .connectorcatalog import action_for, given
    doc = ' '.join(str(getattr(REGISTRY.get(t), '__doc__', '') or '').split())
    blk, rest = _block(doc)
    rows = [(given(f), None) for f in (action_for(t) or {}).get('fields') or [] if f.get('agent')]
    for part in _split(blk[1:-1]) if blk and not rows else ():
        if not (m := re.match(r'\s*"?([A-Za-z_]\w*)"?\s*(?::\s*(.+))?', part, re.S)): continue
        v = (m[2] or '').strip() or ((d := re.search(r'\(default ([^,)]+)', part)) and d[1].strip()) or ''   # ...or its default: limit (default 100)
        try: sample = json.loads(v) if v else None
        except ValueError: sample = v.split(' (')[0].strip() or None          # ...an unquoted value, as written: {repo: owner/name}
        # ...and a docstring's `{...}` / `[...]` is an object / a list of them, never text: a manual that read "args: text" got a string sent
        if sample in ('{...}', '[...]'): sample = {} if sample[0] == '{' else []
        rows.append((m[1], sample))
    from . import apireads
    if t.endswith('_read') and apireads.table().get(t[:-5], {}).get('post') and 'body' not in dict(rows):
        rows.append(('body', {}))
    hidden = (CONNECTION_KEYS - ASKED.get(t, set())) | PLACED.get(t, set()) | {'type'}
    kind = lambda k, s: _KINDS.get(type(s), 'text') if s is not None else 'number' if k in _COUNTS else 'text'
    fields = [(k, kind(k, s), s) for k, s in dict(rows).items() if k not in hidden and not k.startswith('_')]
    does = re.sub(r'^[\s:;,.-]+', '', rest).strip() or (action_for(t) or {}).get('road') or ''
    return does, fields
_COUNTS = frozenset({'num', 'limit', 'top', 'days', 'max_rows', 'count', 'id', 'number', 'hours', 'lines', 'tail'})     # ...a count named, given no sample
def system_call(k: str, cid=None, also=()) -> dict:
    """A call run_system takes for tool type `k`: what its docstring shows a value for, else its first field - and each of `also` (the fields
    a refused call lacked), so the call shown is never the one refused. Never a placeholder where a number goes."""
    fields = tool_fields(k)[1]
    fields += [(f, 'number' if f in _COUNTS else 'text', None) for f in also if f not in {x for x, _, _ in fields}]
    num = lambda s: s if isinstance(s, (int, float)) else int(s) if str(s).isdigit() else 12
    smp = lambda f, kind, s: num(s) if kind == 'number' or f in _COUNTS else s if s is not None else f'<{f}>'
    shown = [(f, smp(f, kind, s)) for f, kind, s in fields if s is not None or f in also] or [(f, smp(f, kind, s)) for f, kind, s in fields[:1]]
    return {'type': k, **({'connector_id': cid} if cid else {}), **dict(shown)}
def _words(c: dict, kinds) -> set:
    from .connectorcatalog import by_type
    cat = by_type(c['Type']) or {}
    said = ' '.join(str(x) for x in (c['Type'], c.get('Name'), cat.get('title'), cat.get('group'), *(cat.get('match') or ()), *kinds) if x)
    if kinds: said += ' ' + ' '.join(cat.get('capabilities', ()))
    return set(re.findall(r'\w+', said.lower()))
def systems_named(store, q: str, tid=None, cards=None) -> list:
    """[(card, its tool types)] of his connected systems that `q` names: by its type, its name, its catalog title or words, or one of its tool
    types - the best match, when it carries at least half the words (a word may begin a longer one: "database" is the Databases group's).
    [] for none, and for a name of Taskuary's own tools (`calendar` is its tool, beside the Outlook card's type)."""
    from .agenttools import TOOLS
    from .connectorcatalog import by_type
    asked = str(q or '').strip(); q = asked.lower()
    if not q or q in TOOLS: return []
    tools = tool_cards(store, tid) if cards is None else cards         # ...`cards`: the same match over any cards (agenttools.find)
    named = lambda c, k: {str(x).lower() for x in (c['Type'], c.get('Name'), (by_type(c['Type']) or {}).get('title'), *k) if x}
    if (whole := [(c, k) for c, k in tools if q in named(c, k)]): return whole
    ws = [w for w in re.findall(r'\w+', q) if len(w) > 2]
    score = lambda c, k: sum(any(t == w or t.startswith(w) for t in _words(c, k)) for w in ws)
    got = [(score(c, k), c, k) for c, k in tools]
    best = max((s for s, _, _ in got), default=0)
    if best and 2 * best >= len(ws): return [(c, k) for s, c, k in got if s == best][:6]
    # ...AND ONE NAMED IN A WHOLE SENTENCE IS NAMED (the owner, 2026-12-28: "if users says use make.com will it surface the card to connect to
    # it?" - "make.com" did, "use make.com to send the reminders" found nothing): its name written whole. A name that is a plain word too, one
    # Taskuary's own tools say of themselves (Make, Line, Front), is meant only with its capital, or by its address
    plain = set(re.findall(r'\w+', ' '.join(d for _, d, *_ in TOOLS.values()).lower()))
    def said(c):
        cat = by_type(c['Type']) or {}
        ns = {str(x).split(' (')[0].strip() for x in (c.get('Name'), cat.get('title'), *cat.get('aliases', ()), *(m for m in cat.get('match', ()) if '.' in m)) if x}
        return any(re.search(rf'(?<![\w.]){re.escape(n)}(?!\w)', asked, 0 if n.lower() in plain else re.I) for n in ns if len(n) > 2)
    return [(c, k) for c, k in tools if said(c)][:6]

# A TASK'S OWN CONNECTION (the replay, 2026-12-09: asked what one connection shows this week, an agent on each of three roads spent its first
# calls on find_tools before its first read, and one asked him a question before it had read anything). Which card a task is about is two
# stored facts, never a reading of its words: a card's own name - as he named it, or its catalogue title - written whole in the task's title
# or summary, and the card a report it came from read (the run's own record, reports.built_from).
def systems_of(store, tid, cards=None) -> list:
    "[(card, its tool types)] of his connected systems (`cards`: tool_cards) task `tid` names or came from a report of - [] for none."
    from .connectorcatalog import by_type
    from .reports import card_of
    if not (t := store.get_task(int(tid)) if str(tid or '').isdigit() else None): return []
    said, read = ' '.join(str(t.get(k) or '') for k in ('Title', 'Summary')).lower(), set()
    for m in store.list_messages(int(tid)) if t.get('Source') == 'report' else ():
        try: bf = (json.loads(m.get('MailMetaJson') or 'null') or {}).get('built_from') or []
        except (ValueError, TypeError, AttributeError): bf = []
        read |= {card_of(x.get('type')) for x in bf if isinstance(x, dict)}
    # ...a name of three letters or more, whole: a one- or two-letter one is in any sentence
    def names(c):
        cat = by_type(c['Type']) or {}
        return {n for x in (c.get('Name'), cat.get('title'), *cat.get('aliases', ()), *cat.get('capabilities', ()))
                if len(n := str(x or '').split(' (')[0].strip().lower()) > 2}
    return [(c, k) for c, k in (tool_cards(store, tid) if cards is None else cards)
            if c['Type'] in read or any(re.search(rf'(?<!\w){re.escape(n)}(?!\w)', said) for n in names(c))]


# WHAT GOES OUT ON HIS CONNECTED CARDS, AS FACTS (the prompt rebuild, 2026-11-23, took the list of them out with the rules round it, and an
# agent asked for a post had no card's type or connector_id to set it up with). Each signed-in card (connectorcatalog.connected - the page's own
# answer; one failing right now named with its state) that posts, sends or orders (scopes.REACHES), with what the agent fills on it and what
# the owner's defaults on the card fill (connectorcatalog `actions`). The generic ones (an MCP tool, a GraphQL call) are no act of their own.
def act_cards(store, tid=None) -> str:
    from . import scopes
    from .connectorcatalog import action_for, as_now, carries, connected, given
    from .reports import REGISTRY, card_of
    from .workstreams import may_use
    try: cards = [c for c in connected(store, failing=True) if may_use(store, tid, c['ConnectorId'])]
    except Exception: return ''
    def takes(t):
        act = action_for(t) or {'fields': []}
        mine = [f"`{given(f)}`" for f in act['fields'] if f.get('agent')]
        theirs = [f"`{f['key']}` ({' or '.join(str(c['value']) for c in f['choices'])})" for f in act['fields'] if f.get('setting')]
        return (f"; it takes {', '.join(mine)}" if mine else '') + (f"; {' and '.join(theirs)} come from the owner's defaults on the card" if theirs else '')
    rows = [f"- {c.get('Name') or c['Type']} (connector_id {c['ConnectorId']}): {t} - {scopes.REACHES[t]}" + (f'; {k[0].lower()}{k[1:-1]}' if (k := carries(action_for(t))) else '')
            + takes(t) + as_now(c) for c in cards for t in sorted(REGISTRY) if t in scopes.REACHES and t not in ('mcp', 'graphql') and card_of(t) == c['Type']]
    return ('WHAT GOES OUT ON HIS CONNECTED CARDS - each a run_tool proposal by its type and connector_id, waiting for his press:\n' + '\n'.join(rows)) if rows else ''


def not_a_tool(store, t, tid=None) -> str:
    """WHAT A CALL TO A NAME THAT IS NO TOOL IS TOLD (TQ-1354, 2026-11-08: an agent sending from a Gmail mailbox called run_system with
    "gmail" and read only "unknown tool type: gmail", a dead end it could not reason past). Every connection the agent can see is one of a
    few kinds, and each has its own way in - the answer names that way, so the next call is the right one, whatever the card."""
    from .agenttools import echo, nearest
    from .reports import REGISTRY, card_of
    from .outbound import mailboxes
    from . import connectorcatalog, connectorops
    t = str(t or '').strip()
    real = sorted(k for k in REGISTRY if not k.startswith('_'))
    cat = connectorcatalog.by_type(t)
    own = _kinds({'Type': t}) if cat else [k for k in real if card_of(k) == t]
    # ...what the name is, then the way in on the agent's own next-step line (agenttools.refusal): the tool names are the agent's to read
    from .agenttools import TOOLS
    if t in TOOLS and t not in REGISTRY: what, step = f'"{t}" is a tool of its own, not one of a system', f'call {t} itself.'
    elif own: what, step = (f'"{t}" is {cat["title"]}\'s MCP server, a connection' if own == ['mcp'] and t != 'mcp' else f'"{t}" is a connection, not a tool',
                            f'call one of its tools: {", ".join(own)}.')
    elif cat:
        boxes = ', '.join(m['address'] for m in mailboxes(store) if m['kind'] == t)
        what, step = f'"{t}" ({cat["title"]}) is a connection with no tool of its own', f'{way_in(t) or "the browser reaches its site"}{" (" + boxes + ")" if boxes else ""}.'
    elif not t: what, step = 'no `type` was given', 'call run_system again with the name of one tool on one of the systems.'
    # ...a made-up tool of a real connection (a `_write` of one that only reads) is told what that connection has, and the way past it
    elif (base := card_of(t)) != t and (has := [k for k in real if card_of(k) == base]):
        what = f'unknown tool type: {echo(t)}{nearest(t, real)} - {(connectorcatalog.by_type(base) or {}).get("title") or base} here has {", ".join(has)}'
        step = ' - else '.join(x for x in ('call one of those', connectorops.by_site(base)) if x)
    else:
        what, step = f'unknown tool type: {echo(t)}{nearest(t, real)}', ''
    # ...AND THE SYSTEMS THEMSELVES, disclosed by the wrong call (the owner, 2026-11-29: "Even connectors should be progressive disclosure"):
    # no brief lists them up front any more - what list_systems answers rides on the refusal, in the road the call came by
    from .agenttools import DOOR, _said, connected_now
    systems = agent_systems(store, DOOR.get() == 'tool', tid) or connected_now(store, tid)
    return _said(f'{what}. {systems}' if systems else what, step or 'call it again with one of the tools of one of the systems')


def sync_projects(store, actor='system'):
    """Render structured project links into one replaceable, human-readable SOUL.md block.

    Raw addresses and provider ids stay in SQLite. The document names the people and channels,
    which is enough for an owner to understand it and avoids spraying contact identifiers into
    every agent prompt that receives part of SOUL.md.
    """
    from .projects import soul_rows
    doc = store.get_doc('soul') or ''
    rows = soul_rows(store)
    body = '\n'.join(rows) or '_(relationships appear after you route work to repositories)_'
    section = ('## Project relationships\n'
               f'{PROJECT_START}\n{body}\n{PROJECT_END}')
    if PROJECT_START in doc and PROJECT_END in doc:
        head, rest = doc.split(PROJECT_START, 1)
        _, tail = rest.split(PROJECT_END, 1)
        new = f'{head}{PROJECT_START}\n{body}\n{PROJECT_END}{tail}'
    elif REPO_MAP_HEADER in doc:
        head, tail = doc.split(REPO_MAP_HEADER, 1)
        new = f'{head.rstrip()}\n\n{section}\n\n{REPO_MAP_HEADER}{tail}'
    else:
        new = f'{doc.rstrip()}\n\n{section}\n'
    if new != doc: store.save_doc('soul', new, actor)


# Generated files, vendored trees and binaries say nothing about what a codebase COVERS, and they
# are most of what is in one. Dropping them is what leaves room for the paths that do say something.
_TREE_SKIP = re.compile(r'(^|/)(node_modules|\.git|venv|\.venv|env|dist|build|out|target|vendor|'
                        r'__pycache__|site-packages|coverage|\.next|\.nuxt|bin|obj)(/|$)|'
                        r'\.(png|jpe?g|gif|svg|ico|webp|woff2?|ttf|eot|pdf|zip|map|lock|csv|min\.js|min\.css)$', re.I)


def _tree_digest(paths: list, cap: int = 2000) -> str:
    """The file tree as evidence of coverage, small enough to put in a prompt: the top-level folders
    with their weights, then an equal SHARE of the sample per folder - strided within each.

    "What does this system cover" is a question about breadth, so every folder gets the same voice
    however big it is. A stride across the whole sorted tree does not: ledger's 518-file website/ is
    contiguous once sorted and swallowed 99% of the sample, burying the fifty sql/ scripts and
    twenty-seven reports/ that are the actual answer."""
    keep = sorted(p for p in paths if not _TREE_SKIP.search(p))
    if not keep: return ''
    groups = {}
    for p in keep: groups.setdefault(p.split('/')[0] if '/' in p else '(root)', []).append(p)
    head = 'Top-level folders: ' + ', '.join(
        f'{d} ({len(v)})' for d, v in sorted(groups.items(), key=lambda kv: -len(kv[1]))[:20])
    room = max(0, cap - len(head) - 8)
    share = max(1, room // max(1, len(groups)) // 28)
    out = []
    for xs in groups.values(): out += xs[::max(1, len(xs) // share)][:share]
    return head + '\nFiles: ' + ', '.join(sorted(out))[:room]


def _fit(text: str, cap: int) -> str:
    """Cut to the last COMPLETE sentence that fits. A routing-table entry that stops mid-word
    ("...Azure SQL and Blob Storage data handling, facility and employee ID audits, Payworth payroll s")
    reads as broken data rather than as a description of anything."""
    t = ' '.join((text or '').split())
    if len(t) <= cap: return t
    cut = t[:cap]
    stop = max(cut.rfind('. '), cut.rfind('! '), cut.rfind('? '))
    # any sentence end that leaves a real description beats a word cut: at > cap//2 a summary whose
    # only full stop sat early fell through to the word branch and ended "...approval reminders, and"
    return (cut[:stop + 1] if stop > cap // 4 else cut.rsplit(' ', 1)[0]).rstrip(' ,;:-')


BLURB_SYSTEM = shipped.prompt('docsync-blurb')


def _readme_blurb(tok, repo, llm) -> str:
    """No GitHub description? Read the repository itself - its README for what it is, its file tree
    for what it covers - and summarize. Falls back to the README's first prose line with no AI.

    It read the README alone, which for a big internal system is a paragraph written years ago:
    ledger came back "an enterprise integration platform connecting Northwind systems with HR, finance,
    identity, training, email, database and third-party APIs", which is true of half the estate and
    never mentions the bank feeds. The tree names them (TQ-0443)."""
    from .github import readme_text, repo_tree
    try: txt = readme_text(tok, repo)
    except Exception: txt = ''
    tree = _tree_digest(repo_tree(tok, repo))
    if not (txt.strip() or tree): return ''
    if llm:
        try:
            said = (llm(BLURB_SYSTEM, f'Repository {repo}\n\nREADME:\n{txt[:4000]}\n\nFILE TREE:\n{tree}') or '').strip()
            return _fit(' '.join(said.splitlines()), BLURB_CHARS)
        except Exception:
            pass
    lines = [l.strip() for l in txt.splitlines()
             if l.strip() and not l.startswith(('#', '!', '[', '<', '|', '-', '='))]
    return lines[0][:160] if lines else ''


@aiusage.named('triage.repomap')     # the triage brain writing a repository's one line from its README
def update_repo_map(store, repos: list, actor='github', tok=None, llm=None):
    """repos: [{full_name, description, archived}] - append unknown repos under the map
    header in SOUL.md so EVERY agent knows which repo owns what. Repos without a GitHub
    description get summarized from their README (AI one-liner when available)."""
    from .projects import ensure_repositories
    ensure_repositories(store, repos, actor)
    doc = store.get_doc('soul') or ''
    # Only the MAP's own lines count as already-listed. This read the whole document, so a repo
    # merely NAMED anywhere in SOUL.md - the operator's own prose, or the project block that
    # sync_projects writes as this function's last statement - was skipped forever and never got
    # the one line saying what it is. The map stayed empty, triage was handed bare owner/name
    # strings with no purpose attached, and could not place a word of the work against them.
    from .terminal import _REPO_LINE
    listed = {mt.group(1).strip().lower() for mt in _REPO_LINE.finditer(doc)}
    PLACEHOLDER = 'no description on GitHub - fill me in'
    def _desc(r):
        return ((r.get('description') or '').strip()
                or (tok and _readme_blurb(tok, r['full_name'], llm))
                or PLACEHOLDER)
    # re-discovery heals earlier placeholder lines once a README summary is available
    healed = False
    for r in repos:
        old = f"- **{r['full_name']}**: {PLACEHOLDER}"
        if old in doc:
            d = _desc(r)
            if d != PLACEHOLDER: doc, healed = doc.replace(old, f"- **{r['full_name']}**: {d}"), True
    adds = [f"- **{r['full_name']}**: {_desc(r)}"
            + (' (archived - do not touch)' if r.get('archived') else '')
            for r in repos if r['full_name'].lower() not in listed]
    if not adds:
        if healed: store.save_doc('soul', doc, actor)
        sync_projects(store, actor)
        return
    if REPO_MAP_HEADER in doc:
        head, rest = doc.split(REPO_MAP_HEADER, 1)
        doc = head + REPO_MAP_HEADER + rest.rstrip() + '\n' + '\n'.join(adds) + '\n'
    else:
        doc = (doc.rstrip() + f'\n\n{REPO_MAP_HEADER}\n'
               'Route each coding task to the repo whose purpose matches; when unsure, escalate.\n'
               + '\n'.join(adds) + '\n')
    store.save_doc('soul', doc, actor)
    sync_projects(store, actor)
