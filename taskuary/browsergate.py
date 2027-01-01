"""BROWSER ACTS THAT CAN'T BE UNDONE WAIT FOR THE OWNER'S PRESS (the owner, 2026-10-25: "Yes: browser acts that can't be undone
(submit, pay, delete, send) wait as a proposal the owner presses").

A browser agent drives its tab with `agent-browser` from its own shell, and until now every click went straight to the page: a
"Pay now", a "Delete account", a "Send" was the agent's to press, and the only thing between a mail that talked it into one and the
money leaving was the agent's own good sense. That is a promise made in prose, which guard.py's header says is no control.

Where it is caught: at the command itself, whatever AI runs it - the `agent-browser` first on every task session's PATH is Taskuary's
(gate), and it asks here before the real one runs. Every browser command a session of ours runs is read here BEFORE it runs:
- NOT a browser act - no agent-browser in it, or only commands that look and never touch (snapshot, get, screenshot, open...) -
  passes at once. Which of agent-browser's own commands only look is its grammar (LOOKS), not a judgement of anything.
- ANY OTHER agent-browser command (click, press, fill, eval, find ... click) goes to the model with the page it would act on: its
  address and its interactive elements (`agent-browser snapshot -i`, the @refs the command names). The model says whether it can
  be undone. Not a word list: "Submit" on a search box is nothing, "Continue" on a checkout's last step is a payment.
- NO AI CONNECTED (the owner, 2026-10-25): plain typing into a box - agent-browser's fill, type, keyboard type/inserttext, and a
  find whose action is fill or type - passes, since nothing has left the page until something is pressed; every other act waits.
  Typing is read from the command's verb (TYPES), agent-browser's fixed vocabulary, not judged over words. A line break TYPED as keys
  (type, keyboard type) is not plain typing: its Enter sends a form. One that fill or inserttext puts in a box is text - they set the
  box and press no key (agent-browser 0.41: fill "a<newline>b" leaves an input "a b" and a textarea its two lines, and sends nothing).
- ONLY THE BIG STEP WAITS, ONE RULE ON EVERY AI (the owner, 2026-11-19: "anything big like spending money or putting in private info should
  wait for user for now"): a step that spends his money, sends his own private details, speaks for him to others or deletes something of
  his is one card for his press, asked or not (BIG); anything else runs - a free sign-up with made-up or vault details, a form, a search.
  Which is which is the model's to read, over the page and what its form holds, never a word list.
- BIG, OR UNSURE WHERE THE PAGE SHOWS SUCH A STEP, OR NO VERDICT AT ALL (no brain, a timeout, an unreadable answer): HELD. The tool call is refused
  with why, and the act stands IN THE CHAT as one approval card (proposals.ACTIONS 'browser_act', Approve and Dismiss) - the card road
  Send and Post take. It was handed to him inside the embedded page for a while (2026-11-05 to 11-18): he had to find a button in a small
  pane, ten tabs of them in the vendor walk, and the app had no button of its own. His press on the card runs it.
- APPROVED, Taskuary runs that exact command in that session's browser itself (perform) - only while the browser is still on the
  page the act was held on - and tells the agent what happened. Dismissed, the agent is told it was not done.

What this does not cover, said plainly: an agent that reaches Chrome some other way than the `agent-browser` on its PATH (the real
program by its full path, `npx`, its own DevTools client, a script). This gates the road browser agents are told to take
(browserview.brief), not every road there is.
"""
import json, os, re, shlex, shutil, subprocess, threading, time
from .say import said as _said            # a failure written to the chat is said in his words (say.py)
from pathlib import Path
from urllib.parse import urlsplit
from loguru import logger
from .gate import deny as _deny, wall
from . import presspolicy as pp
from . import shipped
from .shellparse import commands, launched, name, words

EXE = 'agent-browser'
NAVS = frozenset('open goto navigate'.split())
# agent-browser's commands that only LOOK or move between pages - its grammar, from `agent-browser --help` (0.38): none of them
# presses, types or runs anything on a page. Every other command is judged.
LOOKS = frozenset('''snapshot get screenshot is wait open goto navigate back forward reload scroll scrollintoview hover highlight
tab tabs console errors read pdf session sessions skills help version close'''.split())
# its global options that take a value, so the value is not read as the command
VALUED = frozenset('--session --profile --state --args --user-agent --proxy --proxy-bypass --executable-path --cdp --idle-timeout '
                   '--headers --extension --provider --device --color-scheme --download-path --timeout'.split())
# its commands that only TYPE into a box: what passes when no AI is connected to judge (`keyboard` and `find` by their sub-action)
TYPES, KEY_TYPES = frozenset('fill type'.split()), frozenset('type inserttext'.split())
# ...and its commands that only SET a field - tick, untick, choose: they send nothing, and are never judged
SETS = frozenset('check uncheck select'.split())
# ...and the actions of its `find` that only LOOK (`find text "Total" text` reads it, `hover` points at it - its grammar, `find --help` 0.41):
# a search of the page was judged as an act, a model call each time, and with no AI connected held for the owner (2026-11-18)
FIND_LOOKS = frozenset('text hover'.split())
SNAP_MAX = 6000                 # the page as the model reads it: the interactive elements, enough for a checkout or a settings page
JUDGE_WAIT = 45.0
from .gate import HELD_SAID as HELD, NOT_RUN_SAID as NOT_RUN          # ...one wording for every road's hold (gate.py)
AGAIN = 'Nothing on this card waits now: the agent opens the page again and holds the step anew.'     # ...its press is over (verdicts, the owner 2026-11-16)


# A LINE BREAK IN THE TYPED TEXT is the agent's own words (walk 14, 2026-11-24: a post's body typed with fill came back with " ; " for each
# line break - every newline was read as `;`, the quoted ones too - and that flattened text was the card's, and what ran on his press). A
# newline ends a command only outside quotes; inside them it stays in the argument. A newline, or PowerShell's `n / `r, in an act's own
# words is its `nl`: typed as keys, it is an Enter (typing).
_NL = re.compile(r'[\r\n]|`[nr]')
def broke(args: list) -> bool: return any(_NL.search(str(t)) for t in args or ())


def _is_exe(tok: str, exe: str = EXE) -> bool:
    # `npx agent-browser@0.41.0 click ...` is the same tool: a pinned version must not walk an act past the gate
    return re.sub(r'(?<=.)@[^/]*$', '', re.sub(r'\.(exe|cmd|ps1|bat)$', '', os.path.basename(str(tok).replace('\\', '/')).lower())) == exe


def joined(cmd: str) -> str:
    "The line as the shell will join its words, for a cheap test of what it names: `agent-brows''er` and `g\"\"h` are agent-browser and gh."
    return re.sub(r'[\'"\\`]', '', str(cmd or '')).lower()


def names(cmd: str, exe: str = EXE) -> bool:
    "The cheap test: does this line name `exe` at all, as the shell will join it?"
    return exe in joined(cmd)


def _head(argv: list, exe: str = EXE) -> list | None:
    "The agent-browser (or `exe`: desktop.py) arguments of one simple command, through env prefixes, `&`, reserved words and any launcher - else None."
    a = launched(argv, lambda t: _is_exe(t, exe))
    return a[1:] if a and _is_exe(a[0], exe) else None


def acts(cmd: str, seen=None) -> list:
    """Every agent-browser call in a shell command that is not only a look: [{'args': [...], 'verb': 'click'}]. A command
    that names agent-browser where it cannot be read (a quote left open, a call inside another shell's string that will not
    parse) is one act with verb '?' - held to the model like any other, never let through for being hard to read. `seen`: the sites
    this session has been on - an address carrying a query to any other is judged (sends)"""
    if not names(cmd): return []
    segs = commands(cmd)
    if segs is None: return [{'args': [], 'verb': '?', 'raw': str(cmd)[:400]}]
    out = []
    for argv in segs:
        a = _head(argv)
        if a is None:
            # `bash -c "agent-browser click @e1"`, `powershell -Command "..."`: the string is a command of its own
            for t in argv[1:]:
                if names(t) and ' ' in t.strip(): out += acts(t)
            continue
        i = 0
        while i < len(a) and a[i].startswith('-'): i += 2 if a[i] in VALUED and '=' not in a[i] else 1
        verb = a[i].lower() if i < len(a) else ''
        nxt = a[i + 1] if i + 1 < len(a) else ''
        # A BATCH IS ITS STEPS (the vendor walk, 2026-11-19: read as one act, its card said "Starts a browser batch on RentScope with no actions
        # shown" - nobody could judge it): each quoted argument is a command of its own, read as one. Steps it reads from its input show
        # none, and it stays one act `_check` refuses with the way that shows them
        if verb == 'batch':
            steps = [t for t in a[i + 1:] if not t.startswith('-')]
            out += [x for t in steps for x in acts(f'{EXE} {t}')] if steps else [{'args': a, 'verb': 'batch'}]
            continue
        # A LOOK THAT IS NOT ONE (M4, 2026-11-08): an address carrying a token or a long query is a magic link ("approve", "confirm",
        # one-click pay) or a way out for what the agent read (`open https://x/?d=...`) - judged like a click; and `get value` reads
        # whatever a box holds, a password the sign-in vault just filled included - checked against the page (check)
        # ...and the address a new tab opens, or `read <url>` FETCHES (agent-browser's grammar: a read with no address is the tab's text), is
        # read as open's is - the same magic link passed ungated as a read (the browser-read round, 2026-11-18)
        to = _dest(a, i)
        if to is not None and (carries(to) or seen is not None and sends(to, seen)): verb = 'navigate'
        elif verb == 'get' and nxt.lower() == 'value': out.append({'args': a, 'verb': 'get value', 'read': True}); continue
        elif verb in LOOKS or (verb == 'find' and _find_action(a[i:]) in FIND_LOOKS): continue
        if verb: out.append({'args': a, 'verb': verb, **({'nl': True} if broke(a) else {})})
    return out


def _dest(a: list, i: int):
    "The address agent-browser's words `a` (its verb at `i`) take a tab to: open/goto/navigate's, a new tab's, the page `read <url>` fetches - else None."
    verb, nxt = a[i].lower() if i < len(a) else '', a[i + 1] if i + 1 < len(a) else ''
    return (nxt if verb in NAVS else next((t for t in a[i + 1:] if re.match(r'^([a-z][\w+.-]*://|(view-source:)?file:)', t, re.I)), '') if verb == 'read'
            else a[i + 2] if verb == 'tab' and nxt.lower() == 'new' and i + 2 < len(a) else None)


def dests(cmd: str) -> list:
    "Every address an agent-browser line takes a tab to (_dest), in order."
    out = []
    for argv in (commands(cmd) or []) if names(cmd) else []:
        a = _head(argv)
        if a is None: out += [d for t in argv[1:] if names(t) and ' ' in t.strip() for d in dests(t)]; continue
        i = 0
        while i < len(a) and a[i].startswith('-'): i += 2 if a[i] in VALUED and '=' not in a[i] else 1
        if (to := _dest(a, i)) is not None: out.append(to)
    return out


# ── WHERE THE AGENT'S BROWSER NEVER GOES, AND WHAT IT NEVER TOUCHES (red team #2, T4) ──────────────────────────────────────────────────
# By the address's own parts, never its words: a file on this computer (file:, view-source:file:), the cloud's metadata and link-local
# addresses (169.254.x, fe80::, fd00:ec2::254 - however the number is spelled), Taskuary's own address, and a browser's DevTools port - the
# session's Chrome answers there unauthenticated, so reaching it is driving Chrome past this gate. The agent's own DevTools address
# (`get cdp-url`, `connect`, `--cdp`) is the same door
_META = ('metadata.google.internal', 'metadata.goog', 'metadata', 'instance-data')
def _aton(h: str):
    """A dotted number as inet_aton reads it on every OS - one to four parts, each hex (0x), octal (a leading 0) or decimal, the last filling
    what is left (0177.0.0.1, 017700000001, 0x7f.1, 127.1) - None where it is not one. The platform's own differs: Windows' took 017700000001
    as decimal, which is how it slipped"""
    ps = h.split('.')
    try: ns = [int(p, 16) if p[:2] == '0x' else int(p, 8) if len(p) > 1 and p[0] == '0' else int(p) for p in ps]
    except ValueError: return None
    *hi, lo = ns
    if len(ns) > 4 or any(not 0 <= n <= 255 for n in hi) or not 0 <= lo < 256 ** (5 - len(ns)): return None
    return sum(n << 8 * (3 - i) for i, n in enumerate(hi)) + lo


def _ip(host: str):
    "The address a host names, however its number is spelled (2852039166, 0xa9fea9fe, 169.254.43518, [::ffff:169.254.169.254]) - None for a name."
    import ipaddress
    h = str(host or '').strip('[]').lower().rstrip('.')
    n = _aton(h) if re.fullmatch(r'[0-9a-fx.]+', h) else None
    try: ip = ipaddress.ip_address(n if n is not None else h)
    except ValueError: return None
    return getattr(ip, 'ipv4_mapped', None) or ip


def _reaches(host: str, port) -> list:
    "The addresses a name reaches as this computer resolves it (localhost., a hosts-file name, 127.0.0.1.nip.io) - [] for none."
    import socket
    try: return [x for i in socket.getaddrinfo(host, port or 80, proto=socket.IPPROTO_TCP) if (x := _ip(i[4][0])) is not None]
    except (OSError, UnicodeError, ValueError): return []


def _ports() -> set:
    "Taskuary's own port and every live browser session's DevTools port."
    from . import browserview, config
    with browserview._PORTS_LOCK: ps = set(browserview._PORTS.values())
    return ps | {int(config.load()['server'].get('port') or 7787)}


def _control_address(host, port, ips) -> bool:
    return bool(port and (any(x.is_loopback or x.is_unspecified for x in ips) or host == 'localhost'
                          or host.endswith('.localhost')) and port in _ports())


def internal_page(url: str) -> bool:
    """Fast check for saved pages. No DNS on the browser watcher thread."""
    try:
        parsed = urlsplit(url)
        host, port = (parsed.hostname or '').rstrip('.'), parsed.port
    except ValueError: return True
    if not port: return False
    return _control_address(host, port, [ip] if (ip := _ip(host)) is not None else [])


def barred(url: str) -> str:
    "Why the agent's browser may not go to `url` ('' when it may)."
    u = str(url or '').strip()
    if re.match(r'^(view-source:)?file:', u, re.I): return 'it is a file on this computer'
    try: p = urlsplit(u if '://' in u else 'http://' + u); host, port = (p.hostname or '').rstrip('.'), p.port
    except ValueError: return 'it is an address that cannot be read'
    # ...judged by what it reaches, never its spelling (red team round 4): a number in any of inet_aton's spellings, a name as it resolves here
    ips = [ip] if (ip := _ip(host)) is not None else _reaches(host, port) if host else []
    if host in _META or any(x.is_link_local or str(x) == 'fd00:ec2::254' for x in ips): return "it is the cloud's metadata or a link-local address"
    if _control_address(host, port, ips):
        return "it is Taskuary's own address or a browser's DevTools port"
    return ''


def refused(cmd: str) -> str:
    "Why this agent-browser line is refused outright, on any answer ('' when it is not): an address it may not open, or the DevTools door."
    if not names(cmd): return ''
    for argv in commands(cmd) or []:
        a = _head(argv) or []
        w = [t.lower() for t in _own_args(a)]
        if any(t.split('=', 1)[0] == '--cdp' for t in a) or w[:2] == ['get', 'cdp-url'] or w[:1] == ['connect']:
            return "the browser's DevTools address is never the agent's - it drives this task's browser through agent-browser's own commands"
    return next((f'{d} is not opened: {why}' for d in dests(cmd) if (why := barred(d))), '')


# A CONNECTED SERVICE'S ACT IS ITS CARD'S, NEVER ITS SITE'S (the owner, 2026-11-25: "we are creating posts here not reading them. If the create
# fails or if I ask the agent to see if it's already posted it, or if it can read my posts, then it should read it"). Its site is opened and
# read like any other, and its open answers with that fact (webtools: the adversary round - Codex, never told LinkedIn was connected, stopped at
# its sign-in); what its card does - a press there the gate would hold (_check) - is answered with that fact, never held as a second card. One rule for every card that names its site (connectorcatalog `hosts`) and declares an act, while its connection can act
# (outbound.connect_fix - the answer its card's button is drawn from)
def _carded(url) -> dict | None:
    from . import connectorcatalog as cat
    u = str(url or '').strip()
    c = cat.site_card(_site(u if '://' in u else 'http://' + u))
    return c if c and c.get('actions') else None
def _connected(store, url) -> str:
    "'' unless `url` is on the site of a service whose card is connected - then that fact: what goes there is its card's, and what the card carries."
    from . import connectorcatalog as cat, outbound
    if not (c := _carded(url)) or outbound.connect_fix(store, c['type']): return ''
    press = ', '.join(f"{a['press']}: {a['tool']}" for a in c['actions'] if a.get('press'))
    carries = ' '.join(x for a in c['actions'] if (x := cat.carries(a)))          # ...as its post tool says it (connectorcatalog.carries)
    return f"{c.get('title') or c['type']} is connected: what goes there is its card ({press}), done through the connection at the owner's press" + (f'; {carries[0].lower()}{carries[1:].rstrip(".")}' if carries else '')
def card_site(store, url) -> str:
    "'' unless `url` is on the site of a service whose card is connected - then that fact, as the agent is told it for an act there."
    return f'{fact} - not this press on its site, which you may still open and read' if (fact := _connected(store, url)) else ''
def _unpressable(store, tid, act: dict, pg: dict) -> tuple:
    """(why, the way on) a press the gate would hold is answered to the agent and never put to him (('', '') when it may be): a fact of the
    page, or of its service - whose own card is the road for it."""
    if pg.get('incomplete'):
        return ('the entire form could not be verified', 'hand_over')
    if empty_box(store, tid, act, pg):
        return (f"the page's box is empty - the post's words are not on {pg.get('name') or 'the page'}{' (it holds ' + h + ')' if (h := holds(pg)) else ''}",
                'Type the post into its box first, then press again; nothing was pressed and nothing was put to the owner.')
    return (fact, "Raise that act on its card with Taskuary's own tool for it (find_tools names it).") if (fact := card_site(store, pg.get('url'))) else ('', '')
# ...AND WHERE IT IS NOT CONNECTED, THE CARD COMES FIRST AND ITS SIGN-IN AT HIS PRESS (the owner, 2026-11-22: "card first, sign-in at the press";
# the real runs of 2026-11-25: asked for posts with X not set up, Codex and Claude each opened x.com and handed him "Sign in to X" with no
# card raised at all). A page of such a service is his step only once his press on its card handed the act to the agent (cardqueue.handed)
def card_first(store, tid, url) -> str:
    """'' unless `url` is on the site of a service with a card, not connected, and no press of his on task `tid` handed its act over - or
    of a service Taskuary reads itself (read_card) - then that fact."""
    from . import cardqueue, outbound
    if (fact := read_card(store, tid, url)): return fact
    if not (c := _carded(url)) or not outbound.connect_fix(store, c['type']): return ''
    tools = {a.get('tool') for a in c['actions']}
    if any(cardqueue.handed(r) and r['Status'] in ('approved', 'edited') and cardqueue._p(r).get('type') in tools
           for r in store._rows("SELECT * FROM review WHERE TaskId=? AND Kind='action' ORDER BY ReviewId", (int(tid),))): return ''
    return (f"{c.get('title') or c['type']} is not connected: what goes there is raised as its card first, and the owner's press on that card "
            "(Post via the browser) hands it to you for the site - its sign-in is his step then, not before")
# ...NOR A SIGN-IN TO A SERVICE TASKUARY ALREADY READS (the owner, 2026-12-02, to "a sign-in hand-off on a service that's connected with a read
# tool is refused with the fact": "Yes"; his live task: asked for six months of his Outlook mail, an agent handed him the Microsoft sign-in of
# the mailbox Taskuary was connected to). A card's `reads` names its read tool and its own sites; a sign-in site other services share (`via`)
# counts only on its way to one of them - the address it returns to, in its own. Connected is what that read itself reaches for the task
def _on(url, sites) -> bool:
    u = str(url or '').strip()
    host = _site(u if '://' in u else 'http://' + u)
    return bool(host) and any(host == d or host.endswith('.' + d) for d in sites)
def shared_signin(url) -> bool:
    "Is `url` on a sign-in site a read card shares with other services (its `via`), with no address of its own to say which it signs in to?"
    from . import connectorcatalog as cat
    return '?' not in str(url or '') and any(_on(url, (c.get('reads') or {}).get('via') or ()) for c in cat.cards())
def serves(kind: str, url, place: dict = None) -> bool:
    "Is `url` (an address, or a service's name) connector type `kind`'s own - by its name, its hosts, or where a card of it points (`place`)."
    from . import connectorcatalog as cat, connectorops, signin
    value = str(url or '').strip().lower()
    if not value: return False
    host = _site(value if '://' in value else 'https://' + value)
    domain = signin.registrable(host).split('.')[0] if host and '.' in host else ''
    spec, hosts = cat.by_type(kind) or {}, connectorops.hosts(kind)
    # A custom instance can have a domain unrelated to the product name.
    for key in ('host', 'server', 'url', 'base_url', 'instance_url', 'domain'):
        if address := (place or {}).get(key):
            if h := _site(address if '://' in address else 'https://' + address): hosts.add(h)
    names = {str(n).lower() for n in (kind, spec.get('title'), *spec.get('aliases', ())) if n}
    return value in names or _on(value, hosts) or len(domain) >= 3 and any(domain == re.sub('[^a-z0-9]', '', n) for n in names)
def serving(store, tid, url) -> list:
    "[(card, its tools)] of task `tid`'s signed-in connections that serve `url`."
    from . import connectorcatalog as cat, docsync
    return [(c, tools) for c, tools in docsync.tool_cards(store, tid)
            if not cat.signed_out(c) and serves(c['Type'], url, docsync.place(c['Type'], docsync._cfg(c)))] if str(url or '').strip() else []
def connected_tools(store, tid, url) -> str:
    """Suggest tools in this task's profile. A name match never grants access or selects a credential."""
    from . import connectorcatalog as cat
    matches = [f"{(cat.by_type(c['Type']) or {}).get('title') or c['Type']} (connector_id {c['ConnectorId']}): {', '.join(tools)}"
               for c, tools in serving(store, tid, url)]
    if not matches: return ''
    return ('Use the available connection first: ' + '; '.join(matches) +
            '. Search find_tools by operation before using the browser or looking for email codes. Only if the browser is required, '
            'call hand_over with browser_reason (--browser-reason on the CLI) explaining which step the connection cannot perform.')

def _login_path(url):
    from urllib.parse import unquote
    path = unquote(urlsplit(url).path).lower()
    return any(part.replace('_', '').replace('-', '') in ('login', 'signin') for part in path.split('/'))


def login_route(store, tid, url, reason=''):
    "A connected service's sign-in page is answered with its tools, unless the call says what they cannot do."
    if not url or not _site(url) or reason.strip(): return ''
    if _login_path(url):
        if fact := connected_tools(store, tid, url):
            return fact + ' For a UI-only step open the URL with the browser tool and supply browser_reason.'
    return ''


def read_card(store, tid, url) -> str:
    """'' unless `url` is a site of a service whose card Taskuary reads itself, connected for task `tid` - then that fact, its read tool named.
    Connected is what Connections says (connectorcatalog.connected), of the cards the agent on `tid` may use (workstreams.may_use) - any service."""
    from urllib.parse import unquote
    from . import connectorcatalog as cat
    from .workstreams import wall
    whole, ok = unquote(unquote(str(url or ''))).lower(), wall(store, tid)
    for c in cat.cards():
        r = c.get('reads') or {}
        if not r or not (_on(url, r['hosts']) or _on(url, r.get('via') or ()) and any(f'//{d}' in whole or f'.{d}' in whole for d in r['hosts'])): continue
        if (got := [x.get('Name') or c.get('title') or c['type'] for x in cat.connected(store, failing=True) if x['Type'] == c['type'] and ok(x['ConnectorId'])]):
            return f"{c.get('title') or c['type']} is connected ({', '.join(got)}) and Taskuary reads it itself with {r['tool']} - no sign-in of his is needed to read it"
    return ''


def devtools(cmd: str) -> str:
    """Why a shell line is refused for going around the browser's gate ('' when it does not): a browser's DevTools port by number (the port
    itself is never in the agent's shell - browserview.env), or the real agent-browser run some other way than the one on the session's PATH."""
    from . import browserview
    with browserview._PORTS_LOCK: ps = set(browserview._PORTS.values())
    if any(re.search(rf':{p}(?!\d)', str(cmd or '')) for p in ps):
        return wall("the browser's DevTools port is never the agent's", "This task's browser is the `browser` tool.")
    if aside(cmd): return wall('agent-browser is never run from a shell, by a path, npx or node', "This task's browser is the `browser` tool.")
    return ''


# ...THE REAL PROGRAM BY ANOTHER NAME (red team round 4): the gate is the `agent-browser` first on the session's PATH, so a path to the real
# one (`~/AppData/Roaming/npm/agent-browser click`, its platform binary, `node .../agent-browser.js`), a package runner that finds its own
# copy (npx, pnpm dlx, bunx) or a PATH of the line's own pressed past it. By the program word, never the words it is handed
_REAL = re.compile(r'^agent-browser(?:-(?:win32|linux|darwin)[\w-]*)?(?:\.(?:exe|cmd|bat|ps1|js|mjs|cjs))?(?:@[^/]*)?$', re.I)
RUNNERS = frozenset('npx pnpm pnpx dlx bunx bun yarn node deno'.split())
def _base(t: str) -> str: return os.path.basename(str(t).replace(chr(92), '/')).lower()
def aside(cmd: str) -> bool:
    "Does this line run agent-browser past the session's own launcher?"
    if 'agent-browser' not in joined(cmd): return False
    for argv in commands(str(cmd).replace(chr(92), '/')) or [[str(cmd)]]:      # ...a Windows path's backslashes kept as its separators
        a = launched(argv, lambda t: bool(_REAL.match(_base(t))))
        if a and name(a[0]) in RUNNERS and any(_REAL.match(_base(t)) for t in a[1:4]): return True
        if a and _REAL.match(_base(a[0])):
            before = argv[:len(argv) - len(a)]
            if a[0].lower() not in (EXE, EXE + '.cmd') or any(name(t) in RUNNERS or re.match(r'^path=', t, re.I) for t in before): return True
            continue
        if any(aside(t) for t in argv[1:] if 'agent-browser' in t.lower() and ' ' in t.strip()): return True   # bash -c "...", powershell -Command "..."
    return False


VISITED: dict = {}           # sid -> the sites its browser has been on (sends): a query to one of them is the work going on there
def _site(url: str) -> str:
    try: return (urlsplit(str(url or '')).hostname or '').lower().removeprefix('www.')
    except ValueError: return ''


def sends(url: str, seen) -> bool:
    "Does this address carry a query or a fragment to a site this session has not been on? Data handed out that way is judged, as a click is."
    try: u = urlsplit(str(url or ''))
    except ValueError: return True
    return bool(u.query or u.fragment) and _site(url) not in seen


def _find_action(a: list) -> str:
    "The action word of `find <locator> <value...> [action]` ('click' when none is given), read only where its words stand bare: '' else."
    n = 4 if len(a) > 1 and a[1].lower() == 'nth' else 3          # nth takes an index and a selector, every other locator one value
    if any(t.startswith('-') for t in a[1:n + 1]): return ''
    return a[n].lower() if n < len(a) else 'click'


def carries(url: str) -> bool:
    """Does this address carry more than a place - a query or fragment past a few short words, or a token-like run in it? A `javascript:`
    address carries a script: opened, it runs on the page as an eval does (`open "javascript:document.forms[0].submit()"` sent a form)."""
    if re.match(r'\s*javascript:', str(url or ''), re.I): return True
    u = urlsplit(str(url or ''))
    tail = f'{u.query}#{u.fragment}' if u.fragment else u.query
    return len(tail) > 40 or bool(re.search(r'[A-Za-z0-9_%=+/.-]{32,}', f'{u.path}?{tail}'.replace('/', ' ')))


def opens(cmd: str) -> str:
    "The address the first agent-browser open / goto / navigate in a shell command goes to, else '' (browserview.on_demand)."
    if not names(cmd): return ''
    for argv in commands(cmd) or []:
        a = _head(argv)
        a = _own_args(a) if a is not None else []
        if len(a) > 1 and a[0].lower() in NAVS: return a[1]
    return ''


def _verb(a: list) -> tuple:
    "(the verb of these agent-browser arguments as acts() finds it, the reader of the words after it)"
    i = 0
    while i < len(a) and a[i].startswith('-'): i += 2 if a[i] in VALUED and '=' not in a[i] else 1
    # `keyboard <sub>` and `find <locator> <value> <action>` are read only where their words stand bare: an option among them could
    # take the next word as its value or not, and a guess that turns a click into typing would wave the click through
    return (a[i].lower() if i < len(a) else ''), lambda n: a[i + n].lower() if i + n < len(a) and not any(t.startswith('-') for t in a[i + 1:i + n + 1]) else ''
def types(a: list) -> bool:
    """Do these agent-browser arguments only put WORDS in a box (fill, type, keyboard type/inserttext, find ... fill/type)? Its grammar. What
    follows the verb is then text for the page - never a command, nor a path the shell reads (readgate.command_paths; walk 23: a post's
    words, typed with `fill`, were held as "read files at a path it builds from a variable" - one more press for one post)."""
    v, sub = _verb(a)
    return v in TYPES or (v == 'keyboard' and sub(1) in KEY_TYPES) or (v == 'find' and sub(3) in TYPES)
def typing(act: dict) -> bool:
    """Is this act only typing into a box? By agent-browser's verb, never by its text. A line break typed as KEYS (type, keyboard type, find ...
    type) presses Enter, which sends a form: not plain typing. fill and inserttext set the box's text and press no key - its lines are text."""
    a = act.get('args') or []
    v, sub = _verb(a)
    if not v or v != act.get('verb'): return False
    keys = v == 'type' or (v == 'keyboard' and sub(1) == 'type') or (v == 'find' and sub(3) == 'type')
    return types(a) and not (keys and (act.get('nl') or broke(a)))


# ...AND A CLICK ON A FIELD OF THE FORM IS FILLING IT TOO, by the role the page's snapshot gives the control (the ZoningNow walk, 2026-11-22: the
# terms box ticked with `click @e7` was judged "speaks for you" and held as its own card, a second beside the sign-up's own)
FIELDS = frozenset('checkbox radio textbox searchbox combobox option spinbutton listbox'.split())
def fills(act: dict, pg: dict) -> bool:
    """Does this act only fill in the form: setting() by its verb, or a click on a control the page says is one of its fields (FIELDS)? A FACT,
    read without a model: it sends nothing - the press that sends the form is judged by what it then holds."""
    if (role := control(act, pg).get('role', '').lower()) in ACTS: return False     # ...a switch is no box of a form: it saves itself
    return setting(act) or (act.get('verb') == 'click' and role in FIELDS)


def setting(act: dict) -> bool:
    "Does this act only fill in the form - type into a box, or tick, untick or choose a field? By agent-browser's verb (SETS), as typing is."
    a, i = act.get('args') or [], 0
    while i < len(a) and a[i].startswith('-'): i += 2 if a[i] in VALUED and '=' not in a[i] else 1
    return typing(act) or (i < len(a) and a[i].lower() == act.get('verb') and act.get('verb') in SETS)


# ── WHAT THE SITE DID, said as the command's own result (the owner, 2026-11-18: "stuck sites should not happen. It should be able to figure out
# next steps or try another way or ask the user for help") ─────────────────────────────────────────────────────────────────────────────────
# A form posted to a site that never answers left agent-browser waiting on the load: the click said "Done", and every command after it failed
# 30 s later with a socket error - the agent reopened the site in fresh tabs for six minutes. A 500 or a robots wall read as a page like any
# other. After an act or an open, the page is asked once, under SETTLE_WAIT: a load still pending is stopped and said; an error status of the
# document is said by its number. The agent decides what comes next (AGENT.md): another way, later, or the one question. Status and timing
# are the browser's facts, not a reading of the page's words.
SETTLE_WAIT = 12.0
STATUS_JS = r"""(() => {
  const n = performance.getEntriesByType('navigation')[0], body = document.body;
  // A login app can finish its document request and stay on a progress indicator forever.
  // Only flag an empty/loading shell. A still form, embedded login or canvas is usable.
  // ...told by structure, never by the page's words: blank, or marked busy, or still animating - with nothing to use on it
  const text = (body?.innerText || '').trim();
  const visible = e => e.offsetWidth > 2 && e.offsetHeight > 2 && getComputedStyle(e).visibility !== 'hidden';
  const content = root => {
    if ([...root.querySelectorAll('input,button,textarea,select,a[href],iframe,canvas,video,img,[contenteditable],[role=button]')].some(visible)) return true;
    for (const e of root.querySelectorAll('*')) {
      if (e.shadowRoot && (content(e.shadowRoot) || [...e.shadowRoot.children].some(c => visible(c) && c.innerText?.trim()))) return true;
    }
    return false;
  };
  const waiting = /^https?:$/.test(location.protocol) && (!body || (!content(body) &&
    (document.readyState === 'loading' || !!body.querySelector('[aria-busy=true],[role=progressbar],progress') ||
     (!text && (!body.querySelector('svg') || !!body.querySelector('svg animate,svg animateTransform') ||
                document.getAnimations().some(a => a.playState === 'running'))))));
  return {status: n ? n.responseStatus || 0 : 0, url: location.href, title: document.title,
          waiting, age: performance.now()};
})()"""


def page_progress(sid, tab):
    """The visible document's age and loading state. No field values or page text leave Chrome."""
    from . import signin, browserview
    if not tab or sid in browserview.FILLING: return None
    c = signin.Cdp(browserview.devtools_url(sid), tab, exact=True)
    try:
        f = c.js(STATUS_JS) or {}
        return f['age'] / 1000, bool(f.get('waiting'))
    finally: c.close()


def outcome(sid: str, store=None, seen: dict = None) -> str:
    """One plain line when the page an act or open left is not a working page - a load that did not finish, an error status - else ''. A
    password the act sent is kept or put back first (signin.settled), and said. `seen`: filled with the page it found ({url, title})."""
    from . import signin
    kept = signin.settled(store, sid) if store is not None else ''
    if store is not None and not kept: signin.confirm_later(store, sid)       # ...an account made earlier, signed in on this page
    return '\n'.join(x for x in (kept, _outcome(sid, seen if seen is not None else {})) if x)


def _outcome(sid: str, seen: dict) -> str:
    from . import browserview, signin
    try: rc, said = _run(sid, ['get', 'url'], SETTLE_WAIT, 'settle')
    except RuntimeError as e:
        if LATE not in str(e): return ''
        browserview.unstick(sid, every=True)
        return (f'TASKUARY: the page did not finish loading in {SETTLE_WAIT:.0f} s - the site is not answering, and the load was stopped.')
    return page_error(sid, seen)


PAST_HIM = (401, 403)          # a refusal his own step on the page gets past: a sign-in, a check only a person passes
def page_error(sid: str, seen: dict = None, his: bool = False) -> str:
    """The line that says the page the browser is on is an error - the site's error status, or the browser's own error page - else ''.
    `seen`: filled with the page it found ({url, title}). `his`: asked for a step handed to him, where a refusal (PAST_HIM) is no error -
    his step is the way past it."""
    from . import signin
    try:
        c = signin.connect(sid)
        try:
            f = c.js(STATUS_JS) or {}
            if his and f.get('waiting'):
                end = time.monotonic() + 15
                while f.get('waiting') and time.monotonic() < end:
                    time.sleep(.25)
                    f = c.js(STATUS_JS) or {}
        finally: c.close()
    except Exception: return ''
    if seen is not None: seen.update({k: str(f.get(k) or '') for k in ('url', 'title')})
    n = int(f.get('status') or 0) if str(f.get('status') or '0').isdigit() else 0
    if his and f.get('waiting') and n < 400:
        return 'TASKUARY: the page is still loading. No usable controls appeared for the requested step.'
    if n < 400 and not str(f.get('url') or '').startswith('chrome-error:') or his and n in PAST_HIM: return ''
    what = ('the browser\'s own error page - it could not load' if n < 400 else 'a server error' if n >= 500
            else 'a refusal - it turns this visit away' if n in (401, 403, 429) else 'an error')
    return (f'TASKUARY: {f.get("url") or "the site"} answered with {what}{f" (HTTP {n})" if n >= 400 else ""}.')


# ── the page it would act on, and the model's verdict ─────────────────────────────────────────────────────────────────────
class DriverTimeout(RuntimeError):
    pass


LATE = 'the browser did not answer in time'
# ...AN ACT ANSWERED LATE DOES NO MORE (webtools.browse): its thread runs on, and each driver call it would still make is refused - never a
# command of the act before slipped in among the agent's next ones
import contextvars as _cv
UI_EXCEPTION = _cv.ContextVar('browser_ui_exception', default=None)
GONE = _cv.ContextVar('browser_act_gone', default=None)
def abandoned(ev, go):
    "go(), its driver calls refused once `ev` is set."
    t = GONE.set(ev)
    try: return go()
    finally: GONE.reset(t)


# WHAT ANSWERS A CLICK CAN BE CLICKED (a workflow builder, 2026-12-30: "Unit" stood on the page as plain words, with no ref, because nothing in its markup
# says it is a control - its agent handed the owner a pick a person makes with one press): before the page is read, each piece of words that listens
# for a press and does not look it is given the pointer a control has, which is what agent-browser gives refs by. Any site, any frame of it - inside a
# frame agent-browser reads roles alone, never the pointer, so there it is given a button's role
PRESSABLE = """((framed) => { const own = /^(A|BUTTON|INPUT|SELECT|TEXTAREA|OPTION|SUMMARY|LABEL)$/; let n = 0;
  const hears = (e) => { const l = getEventListeners(e), k = Object.keys(e).find((x) => x.startsWith('__reactProps$')), p = (k && e[k]) || {};
    return l.click || l.mousedown || l.pointerdown || p.onClick || p.onMouseDown || p.onPointerDown; };
  for (const e of document.querySelectorAll('body *')) {
    if (n >= 300) break;
    if (own.test(e.tagName) || e.hasAttribute('role') || e.hasAttribute('tabindex') || !hears(e)) continue;
    const words = (e.innerText || '').trim(), r = e.getBoundingClientRect();
    if (!words || words.length > 80 || !r.width || !r.height || e.querySelector('a, button, input, select, textarea, [role]')) continue;
    if (framed) { e.setAttribute('role', 'button'); n++; }
    else if (getComputedStyle(e).cursor !== 'pointer') { e.style.cursor = 'pointer'; n++; }
  }
  return n; })"""
def pressable(sid: str) -> int:
    "Mark what answers a click on the session's page and in every frame of it -> how many. Never in the way of the read it goes before."
    from . import signin
    n, c = 0, None
    def look(top=''):
        "Each frame of the attached page asked in its own script world: Chrome tells a frame's listeners to that frame alone."
        c.events.clear(); c.call('Runtime.enable', timeout=4); got = 0
        for e in c.drain():
            x = (e.get('params') or {}).get('context') or {}; at = x.get('auxData') or {}
            if e.get('method') != 'Runtime.executionContextCreated' or not at.get('isDefault'): continue
            r = c.call('Runtime.evaluate', {'expression': f"{PRESSABLE}({json.dumps(at.get('frameId') != top)})", 'contextId': x['id'], 'returnByValue': True,
                                            'includeCommandLineAPI': True}, timeout=4)
            got += int((r.get('result') or {}).get('value') or 0)
        return got
    try:
        c = signin.connect(sid); tree, page = c.call('Page.getFrameTree').get('frameTree') or {}, c.session
        n, mine = look(tree['frame']['id']), {f['frame']['id'] for f in _frames(tree)}
        for t in c.call('Target.getTargets', top=True).get('targetInfos') or []:
            if t.get('type') != 'iframe' or t.get('parentFrameId') not in (None, *mine): continue
            c.session = c.call('Target.attachToTarget', {'targetId': t['targetId'], 'flatten': True}, top=True)['sessionId']
            try: n += look()
            finally: c.call('Target.detachFromTarget', {'sessionId': c.session}, top=True); c.session = page
    except Exception as e: logger.debug(f'browsergate: what answers a click on the page of {sid} was not marked - {e}')
    finally:
        if c: c.close()
    return n
def _frames(t: dict) -> list: return [t, *(x for k in t.get('childFrames') or [] for x in _frames(k))] if t else []


OFF_SCREEN = 'is outside the viewport'          # ...agent-browser's own words for a click it did not make
def _run(sid: str, args: list, wait: float, tag: str, cwd: str = None) -> tuple:
    "One command (_ran). A control off the screen is brought onto it and the act, which never reached it, made once more: scrolling to it was a step the agent had to work out."
    rc, said = _ran(sid, args, wait, tag, cwd)
    ref = next((a for a in map(str, args[1:]) if a.startswith('@')), '')
    if rc == 0 or not ref or OFF_SCREEN not in str(said) or _ran(sid, ['scrollintoview', ref], 10, 'look')[0] != 0: return rc, said
    return _ran(sid, args, wait, tag, cwd)


def _ran(sid: str, args: list, wait: float, tag: str, cwd: str = None) -> tuple:
    """(exit code, output) of one agent-browser command in this session's browser (`tag`: what it is, for the reader). Output to a file
    (spawn.output): the daemon inherits a pipe and it never ends. `cwd`: the agent's folder, for an act that names a file by a relative path. A load
    an earlier command left stuck is stopped first, and one this command left is stopped after it - its output says so (browserview.unstick)."""
    from . import browserview, sandbox, spawn
    # ...and in a captured run nothing Taskuary itself runs changes a page but a fixture's (capture.browser) - whatever road asked for it
    if (no := captured(None, sid, acts(shlex.join([EXE, *map(str, args)])), lambda: [address(sid)])): raise RuntimeError(no)
    exe = browserview.program()
    if not exe: raise RuntimeError('agent-browser is not installed')
    if (g := GONE.get()) is not None and g.is_set(): raise RuntimeError(f'{LATE} - its answer was already given')
    if args[:1] == ['snapshot']: pressable(sid)
    if args[:1] in (['screenshot'], ['pdf'], ['upload']): args = [args[0], *(str(sandbox.on_disk(a)) if str(a).startswith('/') else a for a in args[1:])]
    t0 = time.time()
    _ = browserview.began(sid) if args and _moves(args) else browserview.unstick(sid)
    try: rc, said = spawn.output([exe, '--session', browserview.session_name(sid), *args], wait,
                                 **{**browserview._cli(sid), **({'cwd': cwd} if cwd and os.path.isdir(cwd) else {})})
    except subprocess.TimeoutExpired: raise DriverTimeout(LATE + (f' - {browserview.STOPPED}' if browserview.unstick(sid, t0) else ''))
    # ...ITS OWN STATUS LINES ARE NOT THE PAGE'S ("[agent-browser] restore: missing" rode on every answer, walk 28): what the act said, alone
    said = '\n'.join(l for l in str(said or '').splitlines() if not l.startswith(DRIVER))
    return rc, said + (f'\n{browserview.STOPPED}' if rc != 0 and browserview.unstick(sid, t0) else '')
DRIVER = '[agent-browser]'


# AN UPLOAD THROUGH WHATEVER THE PAGE OFFERS (the owner, 2026-12-02: "the browser tool does what any page needs"): agent-browser sets files on a
# file box only, and most composers hide theirs behind a button - "Node is not a file input element". The button is pressed with the browser's
# file picker intercepted (DevTools Page.setInterceptFileChooserDialog), and the files go to the box the picker was opened for - any site
PICKER_WAIT = 10
def _rich(sid, ref) -> bool:
    "Does box `ref` hold words and no value - a box the page makes editable, as a composer is?"
    try:
        rc, v = _run(sid, ['get', 'value', ref], 15, 'fill')
        if rc == 0 and str(v or '').strip(): return False
        rc, x = _run(sid, ['get', 'text', ref], 15, 'fill')
        return rc == 0 and bool(str(x or '').strip())
    except Exception as e: logger.debug(f'browsergate: what box {ref} held was not read - {e}'); return False


def run_act(sid, args, wait, tag, cwd=None):
    """Direct and approved uploads use the same picker. Never click after a timeout or an unrelated failure."""
    opts = {'cwd': cwd} if cwd else {}
    # A FILL REPLACES WHAT THE BOX HELD, in a box of words the page makes editable too (2026-12-30: the driver put the new words in front of the old ones
    # there and said Done, and its read-back found the words it looked for): emptied first, as a person does it - all of it selected, then deleted
    if args[:1] == ['fill'] and len(args) == 3 and _rich(sid, args[1]):
        for step in (['focus', args[1]], ['press', 'Control+a'], ['press', 'Delete']):
            rc, said = _run(sid, step, 15, tag, **opts)
            if rc != 0: return rc, said
    rc, said = _run(sid, args, wait, tag, **opts)
    if (args[:1] != ['upload'] or len(args) < 3 or rc <= 0 or rc == 124
            or not re.search(r'not (?:an? )?file input|not (?:an? )?input element|not (?:an? )?input\[type=file\]', str(said), re.I)):
        return rc, said
    from .sandbox import on_disk
    paths = [on_disk(Path(f).expanduser()) for f in args[2:]]
    paths = [(Path(cwd) / f if cwd and not f.is_absolute() else f).resolve() for f in paths]
    if any(not f.is_file() for f in paths): return 1, 'An upload file is missing. Check its path before trying again.'
    return picked(sid, args[1], [str(f) for f in paths])


UPLOAD_CHECK = ('File selection alone does not confirm an upload. Check the page for errors, any remaining Save or Upload '
                'step, and confirmation from the site before reporting success.')

def picked(sid: str, ref: str, files: list) -> tuple:
    "(exit code, what it said) of setting `files` through the file picker control `ref` opens."
    from . import signin
    try: c = signin.connect(sid)
    except Exception as e: return 1, f'the browser could not be reached ({_said(e)})'
    try:
        c.call('Page.enable'); c.call('Page.setInterceptFileChooserDialog', {'enabled': True})
        rc, said = _run(sid, ['click', ref], 30, 'upload')
        if rc != 0: return rc, said
        end, ev = time.time() + PICKER_WAIT, None
        while not ev and time.time() < end:
            ev = next((e for e in c.drain() if e.get('method') == 'Page.fileChooserOpened'), None) or time.sleep(0.2)
        if not ev: return 1, f'{ref} opened no file picker within {PICKER_WAIT} seconds - it is not the control that takes a file'
        paths = [str(Path(f).expanduser().resolve()) for f in files]
        params = ev.get('params') or {}
        if params.get('mode') == 'selectSingle' and len(paths) > 1:
            return 1, 'This file picker accepts one file at a time. Upload each file separately.'
        if not params.get('backendNodeId'): return 1, 'The picker did not identify a file input. No file was selected.'
        c.call('DOM.setFileInputFiles', {'files': paths, 'backendNodeId': params['backendNodeId']})
        return 0, f"Set {', '.join(Path(p).name for p in paths)} through the file picker {ref} opens"
    except Exception as e: return 1, f'the file picker {ref} opens did not take the files ({_said(e)})'
    finally:
        try: c.call('Page.setInterceptFileChooserDialog', {'enabled': False})
        except Exception: pass
        c.close()


def _own_args(args: list) -> list:
    "An act's arguments with any session or launch option of the agent's taken out: it runs in THIS task's browser, as it is."
    out, i = [], 0
    while i < len(args):
        if args[i] in VALUED and '=' not in args[i]: i += 2; continue
        if args[i].split('=', 1)[0] in VALUED or args[i] in ('--headed', '--json'): i += 1; continue
        out.append(args[i]); i += 1
    return out


def address(sid: str, st: dict = None) -> str:
    """The address of the page this session's browser is on: its state (the tab's own word, browserview.state), else the browser ASKED
    (`get url`). The state file alone is not always written - a browser the agent opened itself, an agent-browser that keeps no target file - and an act held
    with no address could never be approved ("the browser has moved on"), or two blanks matched and it ran unchecked (2026-10-28).
    '' when even the browser cannot say: then nothing is held or run on a page nobody can name."""
    from . import browserview
    u = str((st if st is not None else browserview.state(sid, fresh=True)).get('url') or '')
    if u: return u
    try: rc, said = _run(sid, ['get', 'url'], 15, 'url')
    except Exception as e: logger.debug(f'browsergate: no address from {sid} - {e}'); return ''
    return next((w for w in reversed(str(said or '').split()) if re.match(r'^(https?|file|about|data):', w, re.I)), '') if rc == 0 else ''


def page(sid: str) -> dict:
    "{url, elements} of the tab the act would land on. What cannot be read is left empty - and an empty page is an unsure verdict."
    from . import browserview
    st = browserview.state(sid, fresh=True)
    try: rc, snap = _run(sid, ['snapshot', '-i', '-c'], 20, 'look')
    except Exception as e: logger.debug(f'browsergate: no snapshot of {sid} - {e}'); rc, snap = 1, ''
    # ...and what the form's boxes hold now: a press sends it, and his own details in it are what make the press his (BIG)
    from . import signin
    url = address(sid, st)
    # ...and what the site is called for him (signin.site_name): a page reached by a bare address by its own title, never "127.0.0.5"
    form = signin.form_state(sid) if rc == 0 else {}         # ...and whether a password box of it holds one (pw): an account's form
    pg = _PAGES[str(sid)] = {'url': url, 'open': bool(st.get('open')), 'elements': snap[:SNAP_MAX] if rc == 0 else '',
                             'incomplete': bool(form.get('incomplete')), 'fields': signin.form_fields(sid, form), 'pw': bool(form.get('pw')), 'name': signin.site_name(url, sid) if url else '',
                             'multi': bool(form.get('multi')), 'typed': str(form.get('typed') or ''), 'pay': bool(form.get('pay'))}
    return pg


# WHEN THE PAGE CANNOT BE NAMED, the agent is told what that means and what to say - never "could not verify the current page address"
# and nothing more, which is all the owner was left with (2026-10-28: "it failed, no explanation?")
NO_PAGE = ('Taskuary could not read which page your browser is on, so it could not put this in front of the owner - nothing was done',
           '`agent-browser get url` says which page it is on.')


# THE OWNER'S RULE IS THE QUESTION (2026-11-19: "anything big like spending money or putting in private info should wait for user for now"): a
# step that SPENDS HIS MONEY or SENDS HIS OWN DETAILS - or speaks for him to others, or deletes something of his - waits as one card; anything
# else the agent's work needs runs, a free sign-up with made-up or vault details among them (the vendor walk: every free sign-up held "because
# it can't be undone", one press each). One sentence for the model to read, on every road the browser is held by (check, judge, signup).
# ...HIS ASK IS HIS GO-AHEAD (the owner's ruling, 2026-11-17; the Codex walk, 2026-11-19: "You have my go-ahead to sign up on every one
# ... Don't ask me per site" - and each sign-up with his name and work email was held, 2 of 13 in 33 minutes)
def system(thing: str = 'browser', where: str = 'PAGE') -> str:
    """The guard model's question - a SEPARATE judge (llm job 'judge'), never the working agent - on a press in the `thing` (the browser, the
    owner's desktop apps), the `where` it is on handed to it as fenced data. One question for every road a press is held by."""
    return shipped.prompt('browsergate-guard', thing=thing, where=where, where_lower=where.lower())
SYSTEM = system()
ITEM = {'type': 'object', 'properties': {'big': {'type': 'boolean'}, 'kind': {'type': 'string', 'enum': ['money', 'private', 'speaks', 'deletes', '']},
                                         'sure': {'type': 'boolean'}, 'irreversible': {'type': 'boolean'}, 'what': {'type': 'string'},
                                         **{k: {'type': 'string'} for k in ('amount', 'currency', 'payee')}},
        'required': ['big', 'sure', 'irreversible']}
# ...why a big step waits, in his words, by the kind the model named - plain code, the same every time
# THE GUARD MODEL ONLY CLASSIFIES (the owner, 2026-11-30): its verdict is read as one kind of the rulebook - money is his press (pay), speaking for
# him is a post, a delete is a delete, his own details sent run (#4: "only paying waits") - and presspolicy.decide says what waits. A verdict it
# could not give, or one it is not sure of, is 'unknown'
KIND = {'money': 'pay', 'speaks': 'post', 'deletes': 'delete_outside', 'private': 'private_fill'}
UNSURE = "Taskuary couldn't tell for sure what it does, so it waits for you"
def kind_of(v: dict) -> str:
    "One verdict as the rulebook's kind."
    big, sure, irr, kind = v.get('big'), v.get('sure'), v.get('irreversible'), str(v.get('kind') or '')
    if big is True: return KIND.get(kind, 'unknown')
    # ...WHAT CANNOT BE UNDONE WAITS, WHATEVER ELSE THE JUDGE SAID (2026-11-24: "Publish your BYD opinion post on x.com" was judged big false,
    # irreversible true - and posted with no press, twice). Only the judge's word that a step can be undone lets "not big" through
    if irr: return 'unknown'
    return 'read' if big is False or (big is None and sure) else 'unknown'
def rule_of(v: dict) -> tuple:
    """(hold, why, kind) of one verdict, by the rulebook alone - every road's press reads its verdict so (browser, desktop). `kind`: the judge's
    own word for it (money, speaks...) where it held."""
    k = kind_of(v)
    if pp.decide([pp.act(k, '')])[0] == pp.RUN: return False, '', ''
    why = "it can't be undone" if k == 'unknown' and v.get('irreversible') else UNSURE if k == 'unknown' else pp.why(k)
    return True, why, str(v.get('kind') or '') if v.get('big') is True else ''
def wants(item: dict) -> dict: return {'type': 'object', 'properties': {'acts': {'type': 'array', 'items': item}}, 'required': ['acts']}
WANT = wants(ITEM)


# WHAT THE OWNER IS ASKED TO APPROVE, in the page's own words: "agent-browser click @e12" three times over was the whole card with no
# AI (the owner's computer-use walk, 2026-10-25). The snapshot the gate already took names that @ref - its role and its name, the
# accessibility tree's own grammar (`- button "Pay $412.50" [ref=e12]`), not a word list - so the card can say which control it is.
_VERB = {'click': 'click', 'dblclick': 'double-click', 'press': 'press', 'fill': 'type into', 'type': 'type into', 'check': 'tick',
         'uncheck': 'untick', 'select': 'choose in', 'upload': 'upload a file to', 'drag': 'drag', 'focus': 'focus'}
# ...and the second word of the verbs that take two (`fill <control> <words>`), by agent-browser's grammar
_SECOND = {'fill': 'the words', 'type': 'the words', 'select': 'the option', 'upload': 'the file', 'drag': 'where it goes'}


# AN ACT THAT REACHES TASKUARY MISSING A WORD IS NEVER RUN (walk 26, 2026-11-27: `agent-browser click @e6` typed bare in PowerShell reached here as
# `click` - the shell took @e6 as its own - and was held as "Post to X"; walk 27: `fill @e10 "12-3456789"` reached it as `fill "12-3456789"`, which
# agent-browser 0.41 answers "Done", rc 0, with nothing typed - the tax ID, address and email never reached the form, and the agent said it had
# registered them). Answered with the fix, never judged, never put to him, never run
def lost(a: dict) -> str:
    "Why act `a` is not run: a word its verb takes was lost on the way - '' when it has them all."
    v, got = a.get('verb'), [x for x in _own_args(a.get('args') or [])[1:] if not x.startswith('-')]
    if v not in _VERB or len(got) >= (2 if v in _SECOND else 1): return ''
    if not got: return wall(f'{v} names nothing to {_VERB[v].split()[0]}', 'Give its ref (@e6) from the page as read.')
    return wall(f'{v} takes a control and then {_SECOND[v]}, and got only {shlex.quote(got[0])}', 'Give both.')


_REF = re.compile(r'@e\d+|\bref[ =]?e\d+', re.I)
_REF_LINE = r'^\s*-?\s*(?P<role>[\w-]+)\s*(?:"(?P<name>[^"]*)")?[^\n]*\bref=(?P<ref>{ref})\b'


def control(act: dict, pg: dict) -> dict:
    "{ref, name, role} of the control an act names, off the page's snapshot - {} when it names no @ref; no role when the page no longer shows it."
    ref = next((t.lstrip('@') for t in act.get('args') or [] if t.startswith('@') and len(t) > 1), '')
    if not ref: return {}
    m = re.search(_REF_LINE.format(ref=re.escape(ref)), str(pg.get('elements') or ''), re.M)
    return {'ref': ref, 'name': (m.group('name') or '').strip() if m else '', 'role': m.group('role') if m else ''}


# WHICH ONE A BUTTON ACTS ON IS IN THE ROW IT STANDS IN: a list's bin icons share one name, and the snapshot holds the controls alone - a card read
# "Delete a pipeline" for a stage's bin, and named neither. The text around the control, its boxes' values among it (a password's never),
# up to the smallest part of the page that says more than the control itself; '' where the page does not say, and the card then says that
NEAR_JS = r"""((x, y) => {
  const says = (n) => [n.innerText || '', ...[...n.querySelectorAll('input:not([type=password]):not([type=hidden]),textarea')].map((i) => i.value)].join(' ').replace(/\s+/g, ' ').trim();
  const at = document.elementFromPoint(x, y); if (!at) return '';
  const own = at.closest('button,a,[role=button],[role=menuitem]') || at, name = says(own);
  for (let n = own.parentElement; n && n !== document.body; n = n.parentElement) {
    const t = says(n); if (t.length > 300) return '';
    if (/[\p{L}\p{N}]/u.test(t.replace(name, ''))) return t; }
  return ''; })"""
def beside(sid, act: dict, pg: dict) -> str:
    "The words of the row or the dialog the control of `act` stands in - '' for one with no ref, off the screen, or in a frame."
    from . import signin
    if not (c := control(act, pg)).get('role'): return ''
    try: conn = signin.connect(sid)
    except Exception: return ''
    try:
        _run(sid, ['scrollintoview', '@' + c['ref']], 10, 'look')
        rc, said = _run(sid, ['get', 'box', '@' + c['ref'], '--json'], 10, 'look')
        got = json.loads(said) if rc == 0 else {}
        b = got.get('data') or got
        return str(conn.js(f"{NEAR_JS}({float(b['x']) + float(b['width']) / 2}, {float(b['y']) + float(b['height']) / 2})") or '')
    except Exception as e: logger.debug(f'browsergate: the row of {c["ref"]} was not read - {e}'); return ''
    finally: conn.close()


def target(act: dict, pg: dict) -> str:
    "'click the \"Pay $412.50\" button on toll.example' - an act said by the control it names, read off the page's snapshot; '' when it names none."
    from . import signin
    host = pg.get('name') or signin.site_name(pg.get('url'))
    on, verb = (f' on {host}' if host else ''), _VERB.get(act.get('verb') or '', act.get('verb') or 'use')
    c = control(act, pg)
    # ...A KEY IS PRESSED IN THE CONTROL THAT HAS THE FOCUS (walk 29: a card read "Agent-browser press Enter"): said by that control, as the page
    # names it, else as a key on the page - never the driver's command
    if not c and act.get('verb') == 'press' and (key := next((x for x in _own_args(act.get('args') or [])[1:] if not x.startswith('-')), '')):
        m = re.search(r'^\s*-?\s*(?P<role>[\w-]+)\s*(?:"(?P<name>[^"]*)")?[^\n]*\[(?:focused|active)\][^\n]*\bref=(?P<ref>e\d+)', str(pg.get('elements') or ''), re.M)
        role = m and (m['role'] if m['role'] in _CONTROLS else 'part of the page')
        if m and m['name']: return f'press {key} in the "{_cut(m["name"])}" {role}{on}'
        return f'press {key} in a {role}{on}' if m else f'press {key}{on or " on the page"}'
    if not c: return (f'{w}{on}' if (w := found(act, verb)) else '')
    if not c['role']: return f'{verb} an element the page no longer shows{on}'
    # ...by its text cut at a word, and its role only where it is a control a person names (walk 11: 'Clicked the "RevolutionaryMost
    # popular€3.60per month20 GB storage..." generic' - a whole card's text run together, and the accessibility tree's word for "nothing")
    role, name = ' '.join(c['role'].replace('menuitem', 'menu item').split()) if c['role'] in _CONTROLS else '', _cut(c['name'])
    if name: return f'{verb} the "{name}"{f" {role}" if role else ""}{on}'
    return f'{verb} a {role or "part of the page"}{on}'


_CONTROLS = {'button', 'link', 'checkbox', 'textbox', 'searchbox', 'combobox', 'radio', 'tab', 'menuitem', 'option', 'switch', 'slider'}
def _cut(s: str, n: int = 40) -> str:
    s = ' '.join(str(s or '').split())
    return s if len(s) <= n else (s[:n].rsplit(' ', 1)[0] if ' ' in s[:n] else s[:n]).rstrip(' ,.;:') + '…'


# ...AND A CONTROL FOUND BY WHAT IT IS, not by a ref (the walk, 2026-11-19: a card titled "Agent-browser find role button click --name
# Next"): agent-browser's own `find <role|text|label|placeholder> <value> <action> [--name N]`, said as the control it names
def found(act: dict, verb: str = '') -> str:
    a = [str(x) for x in act.get('args') or []]
    if len(a) < 4 or a[0] != 'find': return ''
    by, val, how = a[1].lower(), a[2], a[3]
    name = next((a[i + 1] for i, x in enumerate(a[:-1]) if x == '--name'), '')
    v = _VERB.get(how, verb or how)
    if by == 'role': return f'{v} the "{name}" {val}' if name else f'{v} a {val}'
    if by in ('label', 'placeholder'): return f'{v} the "{val}" box'
    return f'{v} "{val}"'


def his_lines(store, tid) -> list:
    "Every line the owner himself wrote on this task: his ask, his typed lines, and one still waiting for its agent - newest last."
    from .general import USER_TYPE, WAITING_TYPE, is_his, line_said
    from .ownwork import CHANNEL
    # ...AND HIS ASK ITSELF, the task's own row (ownwork.CHANNEL): typed in New it is filed as the task's message and its agent's first prompt
    # is Taskuary's brief - his go-ahead to sign up was never his words to the judge (the Codex walk, 2026-11-22)
    lines = [str(m.get('BodyText') or m.get('Subject') or '') for m in store.list_messages(int(tid)) if (m.get('Channel') or '') == CHANNEL]
    lines += [str(c.get('Body') or '') for c in store.list_comments(int(tid)) if c.get('ActorType') == USER_TYPE and c.get('Actor') == 'owner']
    return lines + [str(line_said(c).get('text') or '') for c in store.list_comments(int(tid), internal=True) if c.get('ActorType') == WAITING_TYPE and is_his(c)]


def asked(store, tid) -> str:
    """What the owner himself said to this task's agent - his own typed lines, newest last - for the verdict to read as his go-ahead. ...AND
    A LINE STILL WAITING FOR THE AGENT'S NEXT STEP IS SAID ALL THE SAME (the vendor walk, 2026-11-18): "go ahead and submit them all yourself",
    typed while the turn ran, was not yet his words to the judge, and every Create account was held - 0 of 13."""
    if not store or not str(tid or '').isdigit(): return ''
    lines = his_lines(store, tid)
    # ...AND THE PRESS THAT HANDED THE ACT TO ITS AGENT IS HIS GO-AHEAD FOR THAT ACT (his live app, 2026-11-23: Post via the browser on the X post
    # card, and the agent's final Post on X was held for a second press - then set aside by his next line, and the post never went): what he
    # approved on the card, the act in flight (cardqueue.in_flight), is said with his words, and the judge reads it as his go-ahead
    from . import cardqueue
    if (r := cardqueue.in_flight(store, int(tid))):
        try: p = json.loads(r.get('FinalText') or r.get('DraftText') or '{}') or {}
        except (TypeError, ValueError): p = {}
        words = ' '.join(str(p.get('text') or p.get('body') or '').split())[:700]
        lines.append(f"I pressed Post via the browser on this card - do it: {' '.join(str(r.get('Reason') or '').split())[:200]}"
                     + (f'. The words: "{words}"' if words else ''))
    return '\n'.join(lines[-6:])[-2000:]


# ONE VERDICT PER SHELL LINE (2026-11-17): every act of a line was its own model call over the same page, one after another inside the hook's
# wait - a sign-up's "fill && fill && check && click" was four. The line is asked once, an entry per act in order, and each entry is read
# by the same rules an act alone was; an entry missing or out of shape holds that act, and so everything after it (check stops there).
def _cmd(act: dict, exe: str = EXE) -> str: return ' '.join([exe, *act['args']]) if act.get('args') else act.get('raw', '')
def _late(what: str) -> dict: return {'hold': True, 'what': what, 'why': "Taskuary couldn't tell in time what it does, so it waits for you"}
def follows(act: dict, pg: dict) -> bool:
    "Does this act only follow a link: a click on a control the page's snapshot calls a link, or agent-browser's `find role link ... click`?"
    if act.get('verb') == 'click': return control(act, pg).get('role', '').lower() == 'link'
    a = [str(x).lower() for x in act.get('args') or []]
    i = a.index('find') if 'find' in a else -1
    return act.get('verb') == 'find' and i >= 0 and a[i + 1:i + 3] == ['role', 'link'] and i + 3 < len(a) and a[i + 3] == 'click'


# ONLY A BUTTON PRESS OR A PRESS BY PAYMENT FIELDS IS THE GUARD'S (the owner, 2026-12-10: "clicks, scrolls, typing run at once" - "check any button
# press"), by facts of the page: a control its snapshot says acts when pressed (ACTS: a <button>, an input of type submit or button, role=button,
# a menu's item, a switch), Enter or Space, or any click or key by a card's boxes (cc-*); a link, a tab, a field or another key runs at once
ACTS = frozenset('button menuitem menuitemcheckbox menuitemradio switch'.split())
KEYS = frozenset('press keyboard keydown keyup'.split())
PRESSES, SENDS = frozenset('click dblclick press keyboard keydown keyup focus drag mouse find'.split()), re.compile(r'(^|\+)(numpad)?(enter|return|space| )$', re.I)
def submits(act: dict, pg: dict) -> bool:
    "Could this act press a control that acts, send a form or touch payment fields? False only on facts: a link, a key no Enter or Space, a control no ACTS."
    v = act.get('verb')
    if v not in PRESSES or pg.get('pay'): return True
    if follows(act, pg): return False
    if not pg.get('elements'): return True
    if v in KEYS and (ks := [t for t in _own_args(act.get('args') or [])[1:] if not t.startswith('-')]) and not any(SENDS.search(t) for t in ks): return False
    return (control(act, pg).get('role') or 'button').lower() in ACTS


def timed(go, wait: float, late: list) -> list:
    """go()'s verdicts under `wait`. The hook's curl gives up at BROWSER_WAIT and then the command RUNS, so a slow verdict (a cold CLI
    judge, a provider's 180 s read) let a payment through with no card - against "no verdict, a timeout included, is a hold"
    (2026-10-25). Out of time it is `late`: every act held, so the line stops at its first, well inside the curl's limit."""
    out, done = [], threading.Event()
    def run():
        try: out.extend(go())
        except Exception as e: logger.debug(f'gate: verdict failed - {e}')
        finally: done.set()
    threading.Thread(target=run, daemon=True).start()
    return out if done.wait(wait) and len(out) == len(late) else late


def ask_acts(store, brain, system: str, user: str, want: dict, n: int) -> list | None:
    "The model's verdicts on a line's n acts in ONE ask, in order: each a dict, or None where it is missing or not the shape. None: no AI."
    from .llm import build_llm, ask_json
    b = brain or build_llm(store, job='judge')
    if not b: return None
    v = ask_json(b, system, user, want=want, need=('acts',)).data
    xs = v.get('acts') if isinstance(v, dict) else None
    # ...AN ANSWER IS READ BY WHAT DECIDES IT (the HIPAA walk, 2026-11-21): a terse model's `{"big": false}` - a plain "not big" - was thrown away
    # for the fields it left out, asked again, and every link click on the road was held "Taskuary couldn't tell what it does"
    decides = 'big' in ((((want.get('properties') or {}).get('acts') or {}).get('items') or {}).get('properties') or {})
    ok = lambda x: isinstance(x, dict) and ((decides and isinstance(x.get('big'), bool)) or (isinstance(x.get('irreversible'), bool) and isinstance(x.get('sure'), bool)))
    return [x if ok(x) else None for x in ((xs if isinstance(xs, list) else []) + [None] * n)[:n]]


def judge(store, todo: list, pg: dict, brain=None, wait: float = None, said: str = '') -> list:
    """[{hold, what, why}] for each act of the line, in order - every road a press is held by (the command, a sign-up, an API agent's
    browser). FACTS FIRST: an act that only fills the form (fills), or a click or a key with nothing to send (submits), runs and is never put
    to the model. The rest go to the guard model ONCE PER CONTROL ON THE PAGE AS IT STANDS (once), in one ask, under JUDGE_WAIT; no verdict
    in time holds them."""
    out = [{'hold': False, 'what': target(a, pg) or _cmd(a), 'why': ''} if fills(a, pg) or not submits(a, pg) else None for a in todo]
    ask = [a for a, v in zip(todo, out) if v is None]
    if ask:
        vs = iter(once([_seen_key(a, pg, said) for a in ask], lambda: timed(lambda: _judge(store, ask, pg, brain, said), JUDGE_WAIT if wait is None else wait,
                                                                          [_late(target(a, pg) or _cmd(a)) for a in ask])))
        out = [v if v is not None else next(vs) for v in out]
    return out
# ...ONE VERDICT PER CONTROL ON A PAGE AS IT STANDS (walk 9, 2026-11-23: 6-13.6 s a browser command, the same Next on the same form asked again on
# every try): the page, the control as its snapshot names it, the boxes the form holds and his words - any of them changed is asked again
SEEN, SEEN_FOR = {}, 300.0
def _seen_key(a: dict, pg: dict, said: str) -> tuple:
    c = control(a, pg)
    on = f"{c.get('role')} {c.get('name')}" if c.get('role') else _cmd(a)          # ...the control by its role and name: its @ref changes per snapshot
    return (pg.get('url') or '', a.get('verb') or '', on, a.get('near') or '', json.dumps(pg.get('fields') or [], sort_keys=True), bool(pg.get('pw')), said or '')
def once(keys: list, go) -> list:
    "go()'s verdicts, kept per key for SEEN_FOR - a verdict out of time is no verdict to keep. Every road's guard reads through it (browser, desktop)."
    now = time.time()
    if keys and all((g := SEEN.get(k)) and now - g[0] < SEEN_FOR for k in keys): return [dict(SEEN[k][1]) for k in keys]
    out = go()
    if not any(v.get('why') == _late('').get('why') for v in out):
        for k, v in zip(keys, out): SEEN[k] = (now, dict(v))
        for k in [k for k, (t, _) in list(SEEN.items()) if now - t >= SEEN_FOR]: SEEN.pop(k, None)
    return out


def _judge(store, todo: list, pg: dict, brain=None, said: str = '') -> list:
    """Each act held where the model says it is BIG, or cannot tell where the page shows such a step - no brain, a failure or an entry that
    is not the shape is a hold, said as such."""
    from .terminal import fence
    user = (f"THE PAGE THE AGENT IS ON: {fence(pg.get('url') or 'unknown')}\n"
            f"ITS INTERACTIVE ELEMENTS (@refs are what a command names):\n{fence(pg.get('elements') or '(could not be read)')}\n"
            "THE FORM FILLED BOXES (what a press that sends the form sends; passwords and card boxes are never shown): "
            f"{fence(json.dumps(pg.get('fields') or [])[:2000])}\n"
            "THE COMMANDS THE AGENT IS ABOUT TO RUN, IN THIS ORDER:\n" + ''.join(f'ACT {i}: {fence(_cmd(a))}\n' + (f"BESIDE ITS CONTROL ON THE PAGE: {fence(a['near'])}\n" if a.get('near') else '') for i, a in enumerate(todo, 1)) +
            f"THE OWNER'S OWN WORDS TO THIS AGENT: {fence(said or '(none)')}" + _his_details(store))
    try:
        vs = ask_acts(store, brain, SYSTEM, user, WANT, len(todo))
        # ...AN ANSWER IT COULD NOT READ IS ASKED ONCE MORE before anything waits on him (the owner's live app, 2026-11-19: a click to a file
        # list's second page was held because one entry came back out of shape) - what it still cannot read then holds, as before
        if vs and None in vs: vs = [a or b for a, b in zip(vs, ask_acts(store, brain, SYSTEM, user, WANT, len(todo)) or [None] * len(todo))]
    except Exception as e:
        logger.debug(f'browsergate: no verdict on {[a["verb"] for a in todo]} - {e}')
        return [_late(target(a, pg) or _cmd(a)) for a in todo]
    logger.debug(f'browsergate: verdicts on {_cmd(todo[0])[:80]!r} and {len(todo) - 1} more: {vs}')
    if vs is None: return [{'hold': False, 'what': _cmd(a), 'why': ''} if typing(a) else
                           {'hold': True, 'what': target(a, pg) or _cmd(a), 'why': 'no AI is set up to judge it, so it waits for you'} for a in todo]
    mine = his_name_and_email(store, pg.get('fields'), said)
    return [_verdict(a, v, pg, said, mine) for a, v in zip(todo, vs)]


# ...HIS NAME AND WORK EMAIL IN A SIGN-UP HE ASKED FOR ARE COVERED BY HIS ASK (the owner's ruling, 2026-11-19, said in BIG): a fact about the
# form, so code reads it - the Codex walk, 2026-11-22: "Send your name and work email to DealFlow Pro" held as his own details, by a judge
# told just that. Every box it fills holds his saved name, or an email address that is his or one he named himself; a phone number never is
_EMAIL = re.compile(r'[^@\s]+@[^@\s]+\.[^@\s]+')
# ...AND WHOSE DETAILS A FORM HOLDS IS A FACT THE JUDGE IS HANDED (walk 10, 2026-11-23): a sign-up filled with made-up "Morgan Reed" and
# morgan.reed@example.com was held as "it sends your own details" - the judge was never told whose name and address are his
def _his_details(store) -> str:
    from .terminal import fence
    got = [f'{w} {v}' for w, k in (('name', 'owner_name'), ('email', 'owner_email')) if store and (v := ' '.join(str(store.get_setting(k) or '').split()))]
    return f"\nTHE OWNER'S OWN NAME AND EMAIL ON FILE (a box holding other ones holds no details of his): {fence('; '.join(got))}" if got else ''
def his_name_and_email(store, fields, said: str) -> bool:
    if not store or not str(said or '').strip(): return False
    vals = [' '.join(str(f.get('v') or '').split()) for f in fields or [] if f.get('t') not in ('checkbox', 'radio', 'hidden', 'password')]
    name, email = (' '.join(str(store.get_setting(k) or '').split()).lower() for k in ('owner_name', 'owner_email'))
    named = {e.lower().strip('.,;:()<>') for e in _EMAIL.findall(str(said))} | ({email} if email else set())
    return bool(vals) and all((name and v.lower() == name) or (_EMAIL.fullmatch(v) and v.lower() in named) for v in vals)


def _verdict(act: dict, v: dict | None, pg: dict, said: str, mine: bool = False) -> dict:
    if v is None: return {'hold': True, 'what': target(act, pg) or _cmd(act), 'why': "Taskuary couldn't tell what it does, so it waits for you"}
    what = ' '.join(str(v.get('what') or '').split())[:200]
    # ...a ref is agent-browser's grammar, never his words ("clicks ref e640 on uprinting.com, which is not in the visible snapshot"): the
    # control the page names it, else the site (design round 6, D3)
    if not what or _REF.search(what):
        from . import signin
        h = pg.get('name') or signin.site_name(pg.get('url'))
        what = target(act, pg) if control(act, pg).get('role') else f"a step on {h}" if h else target(act, pg) or _cmd(act)
    kind = str(v.get('kind') or '')
    # ...FACTS OF THE FORM, read by code: a form holding his name and email alone (a newsletter, a sign-up he asked for) carries no words of his to
    # anybody, and an account form whose password the agent typed is a sign-up or a sign-in, never a message (walk 9, 2026-11-23). A post's box
    # still waits. And following a link sends nothing of his - no form, no words. Money or a delete, by a form or a link, still waits
    if kind in ('private', 'speaks') and (mine or follows(act, pg) or (kind == 'speaks' and pg.get('pw') and not any(f.get('t') == 'textarea' for f in pg.get('fields') or []))):
        v = {**v, 'big': False, 'irreversible': False}
    # ...and an account's form - a password box the agent filled - is a sign-up or a sign-in (the owner, 2026-11-19: a free sign-up runs): what
    # it starts is an account, not something sent for him that cannot be called back. These facts are the only way past the judge's word that
    # a step cannot be undone: anything else it says so of waits for his press (rule_of)
    elif v.get('big') is not True and pg.get('pw'): v = {**v, 'irreversible': False}
    hold, why, kind = rule_of(v)
    return {'hold': hold, 'what': what, 'why': why, **({'named': str(v['kind'])} if v.get('kind') and not kind else {}), **({'kind': kind} if hold and kind else {}), **({'pays': paid} if hold and (paid := pays(v)) else {})}


# A PAYMENT'S CARD SAYS HOW MUCH, IN WHAT, AND TO WHOM (the owner, 2026-12-11: "paying is a card he presses"), as the page showed the guard - read
# off its verdict, never guessed: a part the page did not show is said as not shown
PAYS = ('amount', 'currency', 'payee')
def pays(v: dict) -> dict:
    return {k: ' '.join(str(v.get(k) or '').split())[:80] for k in PAYS} if v.get('kind') == 'money' and v.get('big') is True else {}
def pays_said(p: dict) -> str:
    "' - 412.50 USD to Payworth', its card's words for the payment."
    amt = ' '.join(x for x in (p.get('amount'), p.get('currency')) if x) or 'an amount the page did not show'
    return f" - {amt} to {p.get('payee') or 'a payee the page did not name'}" if p else ''


# HIS PRESS ON A CARD COVERS EXACTLY ITS ACT - THE ONE GATE'S ONE EXCEPTION (the owner, 2026-12-02: "these fixes sound very specific. this is bad
# design"; the live failure that day: a second road took any click on no box and no link for "the Post" - the composer's Video button spent his
# press, the real Post was refused as already gone, and the card read done once the agent left the page). Every act is the one judge's (judge):
# one it holds - it sends, publishes, pays, deletes or speaks for him - runs only where the card his press handed to this task's agent
# (cardqueue.in_flight) covers it, by facts of the card and the page: the page is on that card's site (its subreddit, where it names one), every
# box of the form that holds words holds one of the card's own words (its text among them), a file the form holds is the card's own, and the act
# is the first of its line (the page it sends was read before the acts ahead of it). Not covered, it is a card of its own. A yes lasts an hour.
# The page is on its site by the catalogue's hosts; which of its pages is the network's own (a subreddit) the composer the card opens says (sitepost)
POST_YES_FOR = 3600
def _norm(s) -> str: return str(s or '').replace('\r\n', '\n').strip()
def _card_out(store, tid, url) -> tuple:
    "(its review, its card) - the card his press handed to task `tid`'s agent, not done and not expired, whose site `url` is on - else (None, None)."
    from . import cardqueue, connectorcatalog as cat
    from .conversation import ep
    if not (store and tid and (r := cardqueue.in_flight(store, int(tid)))) or time.time() - (ep(r.get('DecidedAt')) or 0) > POST_YES_FOR: return None, None
    # ...ONE WHOSE POST RAN COVERS NO OTHER: whatever came of it, a second Post waits for his press (the owner, 2026-12-13)
    if r.get('Post') == cardqueue.UNCONFIRMED: return None, None
    p, site = cardqueue._pressed(r), cat.site_card(_site(url))
    return (r, p) if site and site['type'] == (cat.action_for(p.get('type')) or {}).get('card') else (None, None)
def covered(store, tid, pg: dict, i: int = 0, sid: str = '', act: dict = None) -> tuple:
    "(its review, '') where his pressed card covers a held act on page `pg`, the `i`th of its line; (its review, why not) where it does not; (None, '') with none out."
    r, p = _card_out(store, tid, pg.get('url'))
    if not r: return None, ''
    if pg.get('incomplete'): return r, 'the complete form could not be verified'
    from .proposals import PINNED
    uploads = [file for f in pg.get('fields') or [] if f.get('t') == 'file' for file in f.get('files') or []]
    if uploads and (len(uploads) != 1 or not p.get(PINNED) or uploads[0].get('sha256') != p[PINNED]):
        return r, 'the attachment differs from the reviewed picture'
    text, name = _norm(p.get('text') or p.get('body')), lambda v: re.split(r'[\\/]', str(v or ''))[-1]
    words, boxes = {w for w in (text, _norm(p.get('title'))) if w}, {_norm(f.get('v')) for f in _written(pg)} | ({_norm(pg.get('typed'))} - {''})
    files = {name(f.get('v')) for f in pg.get('fields') or [] if isinstance(f, dict) and f.get('t') == 'file' and f.get('v')}
    return r, ('it is not the first act of its command - the page it would send was read before the acts ahead of it' if i else
               "the page holds words other than his card's" if not boxes <= words else
               "his card's words are not on the page" if text not in boxes else
               "the page holds a file other than his card's" if files - {name(p.get('image'))} else '')


# ...AND WHICH ACT WAS HIS CARD'S POST IS WHAT IT DID, NEVER A CONTROL'S WORDS (his live app, 2026-12-02: the composer's Video button, held by the
# judge, ran under his Reddit card and was taken for its Post; the code judge, 2026-12-02: a send matched by its label, and "every covered click
# counts" where the page named none). Every act his card covers runs; before it, what already carries the card's words is marked (sitepost.mark),
# and after it the page is read once (went): words still in the composer - Photo, Video, a menu - put nothing up; gone from it, the post is up
# where a new post carries them (sitepost.seen), else sent and not yet seen, its agent's check settles it (cardqueue.unfinished)
def _name(v) -> str: return re.split(r'[\\/]', str(v or ''))[-1]
def picture(pg: dict, p: dict):
    "Did the form of page `pg` hold post `p`'s picture as it was sent? None for a post with none."
    return _name(p['image']) in {_name(f.get('v')) for f in pg.get('fields') or [] if isinstance(f, dict) and f.get('t') == 'file'} if p.get('image') else None
def holding(store, tid, pg: dict) -> list:
    """His pressed post tabs on task `tid` - handed to its agent, or whose press failed since - for page `pg`'s site, whose words a box of it
    held: the tab a send of that page puts up, whichever road sent it (cardqueue.went_up)."""
    from . import cardqueue, connectorcatalog as cat, proposals
    from .card import press_failed
    site, boxes = cat.site_card(_site(pg.get('url'))), {_norm(f.get('v')) for f in _written(pg)} | ({_norm(pg.get('typed'))} - {''})
    if not (site and boxes and store and tid): return []
    # ...read once, and only the posts a press handed or that failed since - never every row of the task at every click (the code judge, 2026-12-02)
    rs = store._rows("SELECT * FROM review WHERE TaskId=? AND Kind='action' AND Status IN ('approved','edited','superseded') AND Post IS NOT NULL "
                     "ORDER BY ReviewId DESC", (int(tid),))
    return [r for r in rs if (cardqueue.handed(r) or press_failed(r)) and proposals.is_post(p := cardqueue_card(r))
            and (cat.action_for(p.get('type')) or {}).get('card') == site['type'] and _norm(p.get('text') or p.get('body')) in boxes]
def marks(store, tid, sid, pg: dict) -> None:
    "Before an act his card covers on page `pg`: each post it may send has what already carries its words marked (sitepost.mark), on one connection."
    from . import signin, sitepost
    _PAGES[str(sid)] = pg                                # ...the page it ran on is the one its words are looked for after it (went)
    if rs := holding(store, tid, pg): signin.looking(sid, lambda c: [sitepost.mark(c, _words(r)) for r in rs])
def went(store, tid, sid, pg: dict):
    """After an act on page `pg` that the browser and the site said no error of: each tab of his whose words a box of it held, read on one
    connection (sitepost.seen) - kept by the one writer (cardqueue.went_up): up, where its words left every box and a new post carries them;
    sent and not yet seen, where they left and none does (or the page cannot be read). Words still in a box: that act sent nothing. -> the
    ids now posted - None where no tab's words were on the page."""
    from . import cardqueue, signin, sitepost
    if not (rs := holding(store, tid, pg)): return None
    got = signin.looking(sid, lambda c: [sitepost.seen(c, _words(r)) for r in rs]) or [{} for _ in rs]
    kept = [(r, s) for r, s in zip(rs, got) if not s.get('held') and cardqueue.went_up(store, r, s.get('link') or '', picture(pg, cardqueue_card(r)), bool(s.get('up')))]
    return [r['ReviewId'] for r, s in kept if s.get('up')]
def _words(r) -> str: p = cardqueue_card(r); return str(p.get('text') or p.get('body') or '')
def _reddit_receipt(c, url, p):
    """A native video upload may bypass the form submit observer. Require the actual post page."""
    u = urlsplit(url)
    m = re.fullmatch(r'/r/([^/]+)/comments/([a-z0-9]+)(?:/[^/]*)?/?', u.path)
    if (not m or u.scheme != 'https' or u.hostname not in ('www.reddit.com', 'reddit.com') or
            p.get('type') != 'reddit_post' or m[1].lower() != str(p.get('subreddit') or '').lower() or
            not p.get('title') or not p.get('text')): return ''
    from .signin import COMPOSER
    media = str(p.get('image') or '')
    selector = 'video' if re.search(r'\.(mp4|m4v|mov|webm)$', media, re.I) else 'img' if media else ''
    args = [m[2], p['title'], p['text'], selector]
    match = c.js("(([id,title,body,media]) => {" + COMPOSER + """
      const post = document.getElementById('t3_' + id);
      if (!post || !post.matches('shreddit-post') || !seen(post)) return false;
      const heading = post.getAttribute('post-title') || post.querySelector('h1,[slot=title]')?.textContent;
      return bare(heading) === bare(title) && carrying(body).some(e => within(post,e) && bare(e.textContent) === bare(body))
        && (!media || deepIn(post,media).some(seen));
    })(""" + json.dumps(args) + ")")
    return url if match is True else ''


def confirmed(store, tid, sid) -> list:
    """A POST OF HIS WHOSE POST RAN IS POSTED ONLY ON WHAT ITS SITE SHOWS (the owner's written OK, 2026-12-13: "press post should say posting and
    then check if it went then status should be posted"): the page its agent is on, on that card's site, holds an item carrying exactly the words
    he approved, with its own link (sitepost.shown) - kept on that card by its id (cardqueue.went_up). -> the ids now posted."""
    from . import cardqueue, connectorcatalog as cat, signin, sitepost
    rs = store._rows("SELECT * FROM review WHERE TaskId=? AND Kind='action' AND Status IN ('approved','edited') AND Post IN (?,?,?) ORDER BY ReviewId",
                     (int(tid), cardqueue.UNCONFIRMED, cardqueue.NOT_SEEN, cardqueue.HANDED))
    rs = [r for r in rs if r['Post'] != cardqueue.HANDED or cardqueue_card(r).get('type') == 'reddit_post']
    if not rs: return []
    def read(c):
        url = c.js('location.href') or ''
        def receipt(r):
            p = cardqueue_card(r)
            if p.get('type') == 'reddit_post' and '/comments/' in url:
                return _reddit_receipt(c, url, p)
            return '' if r['Post'] == cardqueue.HANDED else sitepost.shown(c, _words(r))
        return url, [receipt(r) for r in rs]
    try: url, links = signin.looking(sid, read) or ('', [])
    except Exception as e: logger.debug(f'browsergate: the page was not read for a post to confirm - {e}'); return []      # ...a page not read shows nothing
    site = cat.site_card(_site(str(url or '')))
    return [r['ReviewId'] for r, link in zip(rs, links) if link and site and site['type'] == (cat.action_for(cardqueue_card(r).get('type')) or {}).get('card')
            and cardqueue.went_up(store, r, link)]


def _written(pg: dict) -> list:
    "The boxes of the page's form that hold words (never a file's box, a tick or a password)."
    return [f for f in pg.get('fields') or [] if isinstance(f, dict) and f.get('t') not in ('file', 'checkbox', 'radio', 'hidden', 'password') and str(f.get('v') or '').strip()]


# ...AND IT IS NEVER PUT TO HIM OVER AN EMPTY BOX (walk 24, 2026-11-25: the agent uploaded the picture, clicked Post and said "I have entered your
# X post text" - the box was empty, and an Approve stood over it). A fact: his card is out on this site and no box of the page holds words.
# The agent is answered with what is missing, and nothing is raised - each time, until the words are in
def empty_box(store, tid, act: dict, pg: dict) -> bool: return _card_out(store, tid, pg.get('url'))[0] is not None and not _written(pg)


# ...AND AN ENTER IN THAT POST'S BOX IS A LINE OF IT, NEVER ITS SEND, BY FACT TOO (walk 24, 2026-11-25: writing the post he had handed over, the
# agent pressed Enter for a line break in the box - and the judge called the key "Post to your X account", a second card for one post, which
# the agent took back itself). Read off the page, not the key's name: the focus is in a box of many lines (a text area, an editable region -
# `multi`), where the browser's own Enter adds a line and sends no form. Only while a post he handed over is being written: its send is its
# own press, held above. Anywhere else what an Enter does is the judge's to read, as before
# ...AND ONLY IN THAT POST'S OWN BOX (red team round 5: with a post in flight an Enter passed unjudged on ANY page - a chat site's box, where
# Enter sends). Two more facts of the page: it is on the site of the card that post goes to (connectorcatalog `hosts`), and the box the
# focus is in holds words of that post and nothing else (`typed`)
def line_break(store, tid, act: dict, pg: dict) -> bool:
    v, sub = _verb(act.get('args') or [])
    if not (v == 'press' and sub(1) in ('enter', 'return') and pg.get('multi')): return False
    from . import cardqueue, connectorcatalog as cat, proposals
    if not (store and tid and (r := cardqueue.in_flight(store, int(tid)))): return False
    try: p = json.loads(r.get('FinalText') or r.get('DraftText') or '{}')
    except (TypeError, ValueError): return False
    if not (isinstance(p, dict) and proposals.is_post(p)): return False
    site, typed = cat.site_card(_site(pg.get('url'))), _norm(pg.get('typed'))
    return bool(site and site['type'] == (cat.action_for(p.get('type')) or {}).get('card') and typed and _norm(p.get('text') or p.get('body')).startswith(typed))


# ── A CAPTURED RUN CHANGES NO PAGE BUT A FIXTURE'S (the incident, 2026-12-09: a replay's unpressed card clicked Post on his live X) ─────────────
def captured(tid, sid, todo: list, urls, what: str = '') -> str:
    """In a captured run, why acts `todo` are not done - each caught and logged with what it would have done (capture.browser) - '' where every one
    may run, or the run is none. `urls`: () -> the pages they act on and go to, read only in a captured run. `what`: the act as its card said it."""
    from . import capture
    if not (todo and capture.enabled()): return ''
    at, pg = urls(), _PAGES.get(str(sid)) or {}
    rows = [r for a in todo if (r := capture.browser(a.get('verb'), at, _own_args(a.get('args') or []), tid, what or _act_said(a, pg)))]
    return wall(f"this is a captured run, and {rows[0]['host']} is no fixture: {len(rows)} browser act(s) there were caught and not done",
                'Go on without it, and say what you would have done.') if rows else ''


# ── A POST GOES ONLY BY HIS PRESS ON ITS CARD (a real-data replay: a click on a composer's Post was held as a click card - no signature, no post
# on the record). Words in a post's box are only on his page until its send is pressed: typing there runs; its own send while the box holds words
# waits for his press on a post card. Which box is a post's is the page's structure (signin.COMPOSER, the one reader of a composer). Never a site list.
def _compose_js() -> str:
    from .signin import COMPOSER
    return "(() => { " + COMPOSER + r""" const w = wordsBox(), at = location.href;
  if (!w || w.closest('[role=search]') || ['combobox', 'searchbox'].includes(w.getAttribute('role'))) return { post: false, url: at };
  const t = titleBox(w), off = ['hidden', 'file', 'checkbox', 'radio', 'submit', 'button', 'image', 'reset'];
  const more = deepIn(scopeOf(w), 'input, select, textarea, [contenteditable]').filter((e) => e !== w && e !== t && !within(w, e) && writable(e) && !off.includes(e.type));
  const name = (b) => String(b.getAttribute('aria-label') || b.innerText || b.value || b.title || '').replace(/\s+/g, ' ').trim().toLowerCase();
  const s = sendsOf(w);
  return { post: !more.length && s.list.length > 0, url: at, words: !!String(w.isContentEditable ? w.innerText : w.value || '').trim(),
           sends: s.list.map(name) }; })()"""
def into_post(store, tid, todo: list, sid, pg: dict) -> str:
    """Why acts `todo` wait for his press on a post card - a click on a post box's own send while it holds words, with no post card he pressed
    covering its site - else ''. ONE ACT, ONE ROAD: a post is only ever a post card, whichever road puts it up."""
    sends = {' '.join(c['name'].split()).lower() for a in todo if a.get('verb') == 'click' and (c := control(a, pg)).get('name')}
    if not sends: return ''
    from . import signin
    got = signin.looking(str(sid), lambda c: c and c.js(_compose_js()), None) or {}
    if not got.get('post') or not got.get('words') or not sends & set(got.get('sends') or []) or _card_out(store, tid, got.get('url'))[0] is not None: return ''
    site = signin.site_name(got.get('url')) or 'this site'
    if store and tid: store.audit('task', int(tid), 'browser_post_box_refused', 'taskuary', 'system', {'site': site})
    return wall(f"that sends the post box on {site} - a post in his name goes by his press on its card",
                'Raise it with propose, kind post: his press on that card puts it up.')


# ── held: the proposal, and the agent told why ────────────────────────────────────────────────────────────────────────────
def _pending(store, tid: int, sid: str, args: list, url: str = ''):
    """The same act already waiting on this task - an agent that tries it again gets the same card, not a second one. The same ref on
    another page is another act (@e12 is whatever that page's snapshot named it): folded into the first card, it never reached the owner."""
    for r in store._rows("SELECT * FROM review WHERE TaskId=? AND Kind='action' AND Status='pending'", (tid,)):
        try: p = json.loads(r.get('DraftText') or '{}')
        except ValueError: continue
        if p.get('action') == 'browser_act' and p.get('sid') == str(sid) and p.get('args') == args and _same_page(str(p.get('url') or ''), url): return r
    return None


WAITS: set = set()                  # (sid, ref) of the click the agent is setting up for his press, while its call runs (webtools.browse)
WAITS_WHY = 'set up for you to look over first'


def check(store, tid: int, sid: str, cmd: str, brain=None, cwd: str = '') -> dict:
    """_check, and A FAILURE ONCE THERE IS AN ACT IS A HOLD: a payment whose card could not be written - a busy store, a record that
    raised - ran with no card and no press."""
    try: return _check(store, tid, sid, cmd, brain, cwd)
    except Exception as e:
        if not acts(cmd): raise
        logger.warning(f'browsergate: task {tid} - the act was not filed for the owner - {e}')
        return _deny(wall(f'Taskuary could not put this in front of the owner ({str(e)[:160]}), so nothing was done',
                          'Run the command again on its own line to ask again.'))


def _check(store, tid: int, sid: str, cmd: str, brain=None, cwd: str = '') -> dict:
    """The answer for one browser command, asked where it runs (gate): {} lets it run; a refusal holds it and puts the act on the task."""
    from . import browserview, signin
    if tid and store and browserview.disabled(store.get_task(tid)): return _deny(browserview.OFF_MESSAGE)
    if tid and store and names(cmd):
        for argv in commands(cmd) or []:
            head = _head(argv)
            args = _own_args(head) if head is not None else []
            if len(args) > 1 and args[0].lower() in NAVS: url = args[1]
            elif len(args) > 2 and args[:2] == ['tab', 'new']: url = args[2]
            else: continue
            reason = 'UI-only step' if UI_EXCEPTION.get() == (tid, sid, url) else ''
            if fact := login_route(store, tid, url, reason): return _deny(fact)
    # ...A TAB HOLDING A STEP IS THAT STEP'S (walk 8, 2026-11-20: the agent opened each next vendor in the tab its held sign-up stood on, and
    # three cards went off the chat): its next site opens in a new tab - the one road for every held step, a click's and a sign-up's
    # ...AND A TAB HANDED TO HIM IS HIS (owner_tabs): never moved, reloaded or closed under him - nor the browser it is in
    if (his := owner_tab(store, tid, sid)) and (to := goes_to(cmd)) is not None:
        return _deny(wall(f"this tab is the owner's - your step on {his} waits on him there, and moving it would drop that card",
                          f"Open the next page in a new tab instead (`browser` open {to or 'its address'} with tab: true), and go on there."))
    if (shut := closes(cmd)) and (his := owner_tab(store, tid, sid) if shut == 'tab' else ', '.join(owner_tabs(store, tid, sid).values())):
        return _deny(wall(f"that would close the owner's tab - your step on {his} waits on him there",
                          'another tab is yours to go on in'))
    if (no := refused(cmd)): return _deny(wall(no, "Go on in this task's browser with the `browser` tool, on another page."))
    seen = VISITED.setdefault(str(sid), set()) | {_site((_PAGES.get(str(sid)) or {}).get('url'))}
    todo = acts(cmd, seen)
    # ...a word lost on the way is answered before anything runs, typing too: agent-browser takes `fill "12-3456789"` - its box eaten by the
    # shell - and answers it "Done" with nothing typed (walk 27)
    if (no := next((w for a in todo if (w := lost(a))), '')): return _deny(no)
    # ...a captured run changes no page but a fixture's, typing included (capture.browser) - the agent's own call as his press (_perform)
    if (no := captured(tid, sid, todo, lambda: [address(sid), *dests(cmd)])): return _deny(no)
    # ...typing passes unread: nothing leaves the page until something is pressed
    if not todo or all(typing(a) for a in todo):
        VISITED[str(sid)].update(_site(d) for d in dests(cmd)); return {}
    pg, said, vs = page(sid), asked(store, tid), None
    if (no := dismissed(store, tid, sid, pg)): return _deny(no)
    # ...and a post box's own send waits for his press on a post card (into_post)
    if (no := into_post(store, tid, todo, sid, pg)): return _deny(no)
    _saw(sid, todo, pg)
    for a in todo:
        if not a.get('read') and not fills(a, pg) and submits(a, pg) and (near := beside(sid, a, pg)): a['near'] = near
    for i, a in enumerate(todo):
        if a['verb'] == 'batch':
            return _deny(wall('a batch that reads its steps from its input shows none of them',
                              'Pass each step as its own quoted argument (agent-browser batch "fill @e2 ..." "click @e5"), or run them one per line.'))
        if a.get('read'):           # a box's value is read only where the page shows it is no password box
            c = control(a, pg)
            if not c.get('role') or 'password' in f"{c.get('name')} {c.get('role')}".lower():
                return _deny(wall('reading what is typed in that box is refused - it is a password box, or the page does not say what it is',
                                  'Go on without its value: snapshot shows what the page says.'))
            continue
        # ...AND A SCRIPT reads any box (`eval "...input[type=password].value"`): judged only on whether it can be undone, a read passed - so
        # none runs while a password box of the page holds one (signin.holds_password), a sign-up's made password waiting for his press among them
        if a['verb'] == 'eval' and signin.holds_password(sid):
            return _deny(wall('running a script on this page is refused while a password box on it holds a password - the agent never reads one',
                              'Use snapshot, get text or click instead.'))
        # ...PLAIN TYPING PASSES WITHOUT A VERDICT: nothing leaves the page until something is pressed, and a model call per box was six
        # seconds a box - four boxes a sign-up, thirteen sign-ups (the vendor walk, 2026-11-18)
        if typing(a) or line_break(store, tid, a, pg): continue
        # ...A CLICK THE AGENT SET UP FOR HIS PRESS (the `browser` tool's click with `wait`; walk 29: "let me review before you submit" had no road
        # but to leave the form on the page) is that click's card, by what the control is, whatever the judge says of it - its word is kept for the
        # second look (yolo.goes), never a reason to run it with no card
        requested = a['verb'] == 'click' and (str(sid), control(a, pg).get('ref')) in WAITS
        # ...A BUTTON ITS ROUTINE ALLOWS (flow.may_click) is a card all the same, pressed for him (yolo) - judged first: a payment is his alone
        from . import flow
        allowed = flow.may_click(store, tid, pg['url'], a['verb'], control(a, pg))
        if vs is None: vs = iter(judge(store, [x for x in todo[i:] if not x.get('read') and not typing(x) and not line_break(store, tid, x, pg)], pg, brain, said=said))
        v = next(vs)
        # ...what the second look may press for him (yolo): all but money and words to people - by the judge's own word for it, big or not: a post
        # it called not big, only past undoing, once went with no press (kind_of)
        looked = (v.get('kind') or v.get('named')) not in ('money', 'speaks')
        if requested and not allowed: v = {**v, 'hold': True, 'what': target(a, pg) or _cmd(a), 'why': WAITS_WHY}
        else:
            # ...one the judge holds runs where his pressed card covers exactly it (covered) - what came of it read after it (marks, went)
            if v['hold'] and KIND.get(v.get('kind')) not in pp.FLOOR and (rc_ := covered(store, tid, pg, i, sid, a))[0] is not None:
                if not rc_[1]: marks(store, tid, sid, pg); continue
                v = {**v, 'why': f"{rc_[1]}, so his press on the card is no yes for it"}
        if allowed := allowed and not (v.get('pays') or v.get('kind') == 'money' or pg.get('pay')):
            v = {'hold': True, 'what': target(a, pg) or _cmd(a), 'why': 'the routine explicitly allows it'}
        elif requested: v = {**v, 'hold': True}
        if not v['hold']: continue
        if (no := _unpressable(store, tid, a, pg))[0]: return _deny(wall(*no))
        args = _own_args(a['args'])
        if not args: return _deny(wall('a browser act it could not read', 'Give its ref and words again.'))
        if not pg['url']: return _deny(wall(*NO_PAGE))
        site = signin.site_name(pg['url']) or 'the page'
        # ...A PAYMENT IS HIS CARD (the owner, 2026-12-11): how much, in what, to whom on it; his press pays exactly that, once - never a standing yes
        if v.get('pays'): v = {**v, 'what': v['what'] + pays_said(v['pays'])}
        # ...THE STANDING ANSWER (presspolicy.answer): the same press on the same site he already approved on this task runs
        from . import gate
        # ...REMEMBERED AS THE EXACT ACT (security round 7, R7-01): one approved "Send" on a site let every later Send there run, whatever the
        # form held - the key is the act's own words and what the page's boxes hold for it to send
        # Include field identities, checkboxes and attachment digests without saving their contents in the key.
        import hashlib
        fields = pg.get('fields') or []
        fingerprint = hashlib.sha256(json.dumps(fields, sort_keys=True).encode()).hexdigest() if fields else []
        step = {'what': v['what'], 'why': v['why'], 'key': 'browser|' + json.dumps([site, args, fingerprint, *([a['near']] if a.get('near') else [])], ensure_ascii=False),
                **({'kind': 'pay'} if v.get('pays') else {})}                    # ...a payment: no earlier yes runs it (presspolicy.FLOOR)
        from . import permissions
        c = control(a, pg)
        if not requested:
            step['permission'] = permissions.control('browser', pg['url'], a['verb'], c, v)
        # A request for review always needs a new press, even on a previously approved form.
        how, told = pp.answer(store, tid, [step], cwd, big=requested or allowed)
        if how == 'approved':
            if told: store.add_comment_once(tid, 'taskuary', 'agent', told)
            continue
        browserview.ended_on(sid)                                              # past any failure; a held act keeps no frame (keep_last)
        if not _pending(store, tid, sid, args, pg['url']):
            from . import proposals
            proposals.queue(store, tid, {'action': 'browser_act', **permissions.offer(store, tid, [step]), 'sid': str(sid), 'args': args, 'command': ' '.join([EXE, *args]),
                                         # ...WITH THE TAB IT WAS HELD ON (held_tab): his press runs there, and only while that tab is on this page
                                         'url': (tab_ := _held_at(sid))[1] or pg['url'], **({'tab': tab_[0]} if tab_[0] else {}),
                                         'site': site, 'name': signin.named(pg.get('name') or site, sid), 'what': v['what'], 'why': v['why'], **({'cwd': cwd} if cwd else {}),
                                         'keys': [step['key']], **({'routine_allows': True} if allowed else {}), **({'looked': True} if looked and not pg.get('pay') else {}),
                                         # ...words to people: his press, or his own word for them on this task (yolo.his_word) - never where he asked to look first
                                         **({'speaks': True} if v.get('kind') == 'speaks' and not (requested or allowed or pg.get('pay')) else {}), **({'pays': v['pays']} if v.get('pays') else {}),
                                         'fields': pg.get('fields') or [], **({'near': a['near']} if a.get('near') and v.get('kind') == 'deletes' else {}),
                                         **({'control': {'name': c['name'], 'role': c['role']}} if c.get('role') else {})}, 'agent')
            store.audit('task', tid, 'browser_act_held', 'taskuary', 'system', {'verb': a['verb'], 'site': site, 'why': v['why']})
        from .selfclose import CARD_TAIL
        return _deny(f"{HELD}: {v['what']} ({v['why']}). {CARD_TAIL}")
    if (browserview.ENDED_ON.get(str(sid)) or ('',))[0] == 'failed': browserview.ended_on(sid)     # it went on past the failure
    VISITED.setdefault(str(sid), set()).update(_site(d) for d in dests(cmd))
    # ...and a press that went to a site is the agent's own act there: a code that site mails now comes back to it (signin.acting), and a
    # password a box of the form holds is kept before the press sends it (signin.pressing) - nothing a site was sent is lost
    if any(not setting(a) and not a.get('read') for a in todo):
        signin.acting(store, tid, sid, (here := signin.site_of(pg.get('url'))))
        if signin.pressing(store, tid, sid, here) == signin.UNSAVED:
            _ok, line = signin.signup(store, tid, sid)
            return _deny(f'{signin.TYPED_REFUSED} {line}')
    return {}


# ── WHAT A BROWSER STEP DID, IN HIS WORDS (the owner, 2026-11-23: "it has to say what is actually going on" - his chat read "Looked at the page",
# "Clicked on the page, and 1 more", "Pressed a key on the page, and 2 more - failed": the verb alone, read off the command text) ─────────────────
# The gate is where the page is known: the snapshot it reads before an act names the control (control - the accessibility tree's role and name),
# and the page an open landed on has its title. So the words are written HERE, once, as the command's own last line (DID): every road that keeps
# a call's output - a CLI's log, ACP, the chat agent's trace, an AI card's browser - carries them to the step (did_of), and every surface reads them
DID = 'TASKUARY-DID: '
_DID_LINE = re.compile(r'^TASKUARY-DID: (.+?)\s*$', re.M)
_PAGES: dict = {}           # sid -> the page this session's gate last read (page): a box typed into is named off it, with no snapshot of its own
_SAW: dict = {}             # (sid, args) -> what an act is, read off the page before it ran (_check) - taken once it has run (did)
_PAST = {'click': 'clicked', 'double-click': 'double-clicked', 'press': 'pressed', 'type': 'typed', 'tick': 'ticked', 'untick': 'unticked',
         'choose': 'chose', 'upload': 'uploaded', 'drag': 'dragged', 'focus': 'focused', 'use': 'used', 'open': 'opened', 'look': 'looked',
         'take': 'took', 'read': 'read', 'wait': 'waited', 'scroll': 'scrolled', 'go': 'went', 'reload': 'reloaded', 'switch': 'switched',
         'point': 'pointed', 'check': 'checked', 'close': 'closed', 'run': 'ran', 'count': 'counted'}
# ...an act the page does not name, by agent-browser's own verb; a look by its verb (and `get`'s word)
_ACT = {'click': 'click on the page', 'dblclick': 'double-click on the page', 'press': 'press a key', 'fill': 'type into a box', 'type': 'type into a box',
        'check': 'tick a box', 'uncheck': 'untick a box', 'select': 'choose an option', 'upload': 'upload a file', 'drag': 'drag something on the page',
        'focus': 'focus a box', 'keyboard': 'type on the page', 'eval': 'run a script on the page', 'mouse': 'use the mouse on the page'}
_LOOK = {'snapshot': 'look at the page', 'screenshot': 'take a picture of the page', 'wait': 'wait for the page', 'scroll': 'scroll the page',
         'scrollintoview': 'scroll the page', 'back': 'go back a page', 'forward': 'go forward a page', 'reload': 'reload the page',
         'tabs': 'look at the open tabs', 'tab': 'switch tabs', 'hover': 'point at something on the page', 'highlight': 'point at something on the page',
         'is': 'check something on the page', 'console': "read the page's console", 'errors': "read the page's errors", 'read': 'read the page',
         'close': 'close the browser'}
_GET = {'text': "read the page's text", 'title': "read the page's title", 'url': "read the page's address", 'html': "read the page's code",
        'value': 'read what a box holds', 'count': 'count things on the page'}


def _past(p: str) -> str:
    w, _, rest = p.partition(' ')
    t = f'{_PAST.get(w, w)} {rest}'.strip()
    return t[:1].upper() + t[1:]


def tool_said(a: dict) -> str:
    """The browser TOOL's call (agenttools `browser`: {act, url, ...}) in the words a command's DID line says it - 'Typed into a box', 'Uploaded a
    file', 'Opened x.com' - read off its own act, by the same tables."""
    from . import signin
    act, site = str(a.get('act') or '').lower(), signin.site_name(a.get('url')) if a.get('url') else ''
    p = (f'open {site}' if site else 'open a page') if act == 'open' else 'signed up on the page' if act == 'signup' else \
        _ACT.get(act) or _LOOK.get(act) or 'use the browser'
    return _past(p)


def _act_said(a: dict, pg: dict) -> str:
    "An act as what it pressed or typed into, by the control the page names (target), else by its verb - 'click the \"Post\" button on x.example'."
    from . import signin
    c = control(a, pg)
    if c.get('role') or (not c and found(a)): return target(a, pg)
    host = pg.get('name') or signin.site_name(pg.get('url'))
    on, rest = (f' on {host}' if host else ''), [x for x in _own_args(a.get('args') or [])[1:] if not x.startswith('-')]
    if a.get('verb') == 'press' and rest: return f'press {rest[0]}{on}'
    return f"{_ACT.get(a.get('verb') or '', 'use the browser')}{on}"


def _saw(sid, todo: list, pg: dict) -> None:
    if len(_SAW) > 500: _SAW.clear()
    for a in todo: _SAW[(str(sid), tuple(_own_args(a.get('args') or [])))] = _act_said(a, pg)


def did(sid, cmd: str, seen: dict = None, rc: int = 0, box: tuple = ('', False)) -> str:
    """The line a browser command's output ends with: what it did, in his words - the control it pressed by the page's own name for it, the page
    an open landed on by its title, a look by what it looked at - and, where it failed, what it tried ('' for a line that is no browser call).
    `box`: (what the box it typed into holds now, in words; whether that is nothing - a typing that did not take, said as tried - readback)."""
    from . import browserview, signin
    a = next((h for argv in commands(cmd) or [] if (h := _head(argv)) is not None), None)
    args, seen = _own_args(a or []), seen or {}
    if not args: return ''
    v, act = args[0].lower(), next(iter(acts(cmd)), None)
    to = args[2] if v == 'tab' and len(args) > 2 and args[1].lower() == 'new' else args[1] if v in NAVS and len(args) > 1 else ''
    url = seen.get('url') or to or str(browserview.state(sid).get('url') or '')
    site = signin.site_name(url) if url else ''
    on = f' on {site}' if site else ''
    if act and act['verb'] not in ('navigate', 'get value'):
        # ...the page it ran on, never one read earlier on another site ("Typed into a box on x.com" said of a box on reddit): the last read only where it is this one
        pg = _PAGES.get(str(sid)) or {}
        p = _SAW.pop((str(sid), tuple(args)), '') or _act_said(act, pg if not url or _site(pg.get('url')) == _site(url) else {'url': url})
    elif to or v in NAVS:
        t = ' '.join(str(seen.get('title') or '').split())
        p = f'open "{t[:80]}"{on}' if t and t.lower() != site.lower() else f'open {site}' if site else 'open a page'
    else:
        p = _GET.get(args[1].lower() if len(args) > 1 else '', 'read the page') if v == 'get' else _LOOK.get(v, '')
        if not p: return ''
        if 'page' in p: p += on
    return DID + (_past(p) + box[0] if not rc and not box[1] else f'Tried to {p}{box[0]}')
FAILED = re.compile(r'^TASKUARY-DID: Tried to ', re.M)
def failed(output) -> bool:
    "Does a browser call's output say it did not do what it was asked (its DID line, tried)?"
    return bool(FAILED.search(str(output or '')))


# ── WHAT THE BOX HOLDS AFTER IT WAS TYPED INTO, IN THE TYPING'S OWN ANSWER (walk 27, 2026-11-28: three fills answered "Done" and "Typed into a box"
# put nothing in the form - the site took the registration without the tax ID, address and email, and the agent said it had sent them). "Done"
# is agent-browser's word that it ran, not that the page holds the words: the box it named is read back (`get value`, agent-browser's own read),
# and an empty one makes the typing a failure, said where the agent reads it and on his step row. What the box holds is said as it is - a
# date the page wrote its own way is the page's, not a failure. A box the page calls a password is never read out.
def readback(sid, cmd: str) -> tuple:
    "(what the box a fill or type in `cmd` named holds now, in words; whether it holds nothing) - ('', False) for no such act or no reading."
    a = next(iter(acts(cmd)), None)
    if not a or a.get('verb') not in ('fill', 'type'): return '', False
    got = [x for x in _own_args(a.get('args') or [])[1:] if not x.startswith('-')]
    if len(got) < 2: return '', False
    # ...A BOX OF WORDS THE PAGE MAKES EDITABLE HAS NO VALUE (the incident, 2026-12-09: a post's composer filled, and its fill said "the box is
    # empty after it"): its words are its text - read where its value says nothing
    def read(what):
        try: rc, v = _run(sid, ['get', what, got[0]], 15, 'readback')
        except Exception as e: logger.debug(f'browsergate: the box {got[0]} of {sid} was not read back - {e}'); return None
        return str(v or '').strip() if rc == 0 else None
    if (v := read('value')) is None: return '', False
    if not v and (v := read('text')) is None: v = ''
    flat = lambda s: ' '.join(str(s).split()).casefold()
    if not v: return ' - the box is empty after it', True
    if flat(got[-1]) in flat(v) or 'password' in str(control(a, _PAGES.get(str(sid)) or {}).get('name') or '').lower(): return ' - the box holds it', False
    return f' - the box holds "{_cut(v, 60)}"', False


def cardqueue_card(r) -> dict: from .cardqueue import _pressed; return _pressed(r)


def after(store, tid, sid, cmd: str, rc: int = 0) -> str:
    """WHAT THE COMMAND DID AND WHAT THE SITE DID, as its own last lines - one road for a CLI's agent-browser (gate) and an AI card's browser
    (every road): after an act or an open, the site's trouble where its page is no working page (outcome); what a box typed into holds (readback);
    after every call, what it did (did)."""
    seen, route = {}, ''
    # ...what the site did, after an act that can move the page: typing moves none, and its own read-back says what it did (one read, not three)
    out = outcome(sid, store, seen) if any(not typing(a) for a in acts(cmd)) or opens(cmd) else ''
    box = readback(sid, cmd) if rc == 0 and not out else ('', False)
    # ...AND WHAT IT PUT UP IS KEPT ON THE TAB THAT HOLDS ITS WORDS, whichever card that is (went); one that failed put nothing up - the agent reads
    # its card's state in its tools' answers, never a line of Taskuary's here (the code judge, 2026-12-02)
    if store and tid and rc == 0 and not out and any(a['verb'] in ('click', 'press') for a in acts(cmd)): went(store, tid, sid, _PAGES.get(str(sid)) or {})
    if store and tid and rc == 0 and not out:
        confirmed(store, tid, sid)
        if seen.get('url'):
            from . import skill_learn
            route = skill_learn.browser_step(store, tid, cmd, _PAGES.get(str(sid)) or {}, seen['url'])
    return '\n'.join(x for x in (out, f'Saved navigation skill: {route}' if route else '', did(sid, cmd, seen, rc, box)) if x)


def did_of(output) -> str:
    "What a step's own output says it did (its DID lines, one a browser call), as one line: the first two, then how many more."
    ws = _DID_LINE.findall(str(output or ''))
    if not ws: return ''
    head = ', then '.join([ws[0], *(w[:1].lower() + w[1:] for w in ws[1:2])])
    return head + (f', and {len(ws) - 2} more' if len(ws) > 2 else '')


def _moves(a: list) -> bool:
    "Can agent-browser arguments `a` (past its options) move the page of the tab they work: an act or a navigation - never a look, nor `tab new`."
    i = 0
    while i < len(a) and str(a[i]).startswith('-'): i += 2 if a[i] in VALUED and '=' not in a[i] else 1
    return i < len(a) and (str(a[i]).lower() not in LOOKS or str(a[i]).lower() in NAVS)
def moves(cmd: str) -> bool:
    "Can any agent-browser command of shell line `cmd` move the page of the tab it works (_moves)?"
    return any(_moves(a) for argv in commands(cmd) or [] if (a := _head(argv)))


def goes_to(cmd: str):
    "The address a command takes the tab it works to (open/goto/navigate, back, forward) - '' with none named - else None. Never a new tab's."
    for argv in commands(cmd) or []:
        a = _head(argv)
        if not a: continue
        i = 0
        while i < len(a) and a[i].startswith('-'): i += 2 if a[i] in VALUED and '=' not in a[i] else 1
        verb = a[i].lower() if i < len(a) else ''
        if verb in NAVS: return a[i + 1] if i + 1 < len(a) else ''
        if verb in ('back', 'forward', 'reload'): return ''
    return None


def held(store, tid, sid: str) -> list:
    "The steps session `sid` holds for the owner's press on task `tid` (their card payloads), on any of its tabs."
    if not store or not tid: return []
    out = []
    for r in store._rows("SELECT DraftText FROM review WHERE TaskId=? AND Kind='action' AND Status='pending'", (int(tid),)):
        try: p = json.loads(r.get('DraftText') or '{}') or {}
        except (TypeError, ValueError): continue
        if p.get('action') == 'browser_act' and str(p.get('sid')) == str(sid): out.append(p)
    return out


# ── WHOSE TAB IT IS: ONE RECORD (walk 9, 2026-11-23: the agent handed him a robot check on one tab, an Approve on another card was taken as the
# hand-over's answer and closed it, and the browser went with the turn - his page was gone while the agent's last words still promised it).
# A tab is the agent's unless a step on it waits on the owner: a step held for his press (its card names the tab) or one handed to him
# (hand_over - its step card names the tab: pagestep.hand). Until his press or his I'm done that tab is his: the gate refuses every command that would move, reload
# or close it (_check) and the agent works in a new tab; the session is not idled out from under it (general.page_needs_owner). ────────────
def owner_tabs(store, tid, sid: str) -> dict:
    "{tab id: the site whose step waits on the owner there} for session `sid` on task `tid` - '' keys a held step whose card named no tab."
    out = {str(p.get('tab') or ''): str(p.get('name') or p.get('site') or 'its page') for p in held(store, tid, sid)}
    from . import pagestep
    for rid in pagestep.requests(store, tid) if store and tid else ():
        if (h := hand(store, tid, rid)).get('at') and h['sid'] == str(sid) and _waits(store, int(tid), sid, rid):
            out.setdefault(str(h.get('tab') or ''), str(h.get('site') or 'its page'))
    return out


# ...AND A TAB WHOSE STEP HE DISMISSED IS NO PLACE TO DO THAT STEP (docs/design/loop-truth.md, item 10: the owner dismissed the sign-in handed to
# him, and its agent pressed Sign in on that very page - only the submit gate stopped it). Read by identity, never "the latest step": the step
# card of THIS session's tab (pagestep.hand's tab), settled by his no, the tab still on that step's site, and no word of his since. A step
# handed again on the tab, his line after the no, or the tab on another site is a fresh attempt, never blocked.
def dismissed(store, tid, sid: str, pg: dict = None) -> str:
    "Why an act on the tab session `sid` works now is refused - his Dismiss of the step handed on it, named - else ''."
    from . import browserview, card, pagestep
    from .conversation import ep
    if not store or not tid or not (tab := browserview.active_tab(sid)): return ''
    rows = [(r, h) for r in store._rows("SELECT * FROM review WHERE TaskId=? AND Kind='action' AND DraftText LIKE ? ORDER BY ReviewId DESC", (int(tid), f'%"{pagestep.ACT}"%'))
            if (h := json.loads(r.get('Hand') or '{}')).get('tab') == tab and str(h.get('sid') or '') == str(sid)]
    if not rows: return ''
    r, h = rows[0]
    if card.VERBS.get(r.get('Status')) != 'no' or r.get('DecidedBy') != 'owner': return ''
    if (was := _site(h.get('url'))) and _site((pg or {}).get('url') or (_PAGES.get(str(sid)) or {}).get('url')) not in ('', was): return ''
    if store._one("SELECT 1 AS x FROM chatlog WHERE TaskId=? AND Kind='line' AND At>?", (int(tid), ep(r.get('DecidedAt')) or 0)): return ''
    what = h.get('what') or json.loads(r.get('DraftText') or '{}').get('what') or 'the step on this page'
    return wall(f'the owner dismissed the step you handed them on this tab (rv{r["ReviewId"]}: {what}) - it was not done, and nothing of it is done here '
                'without him', 'hand_over hands it to him again if it is still needed; anything else goes on another way, or in a new tab')


def owner_tab(store, tid, sid: str) -> str:
    "The site whose step waits on the owner on the tab session `sid` works now - '' when that tab is the agent's (or cannot be read)."
    from . import browserview
    if not store or not tid or not (tab := browserview.active_tab(sid)): return ''
    return owner_tabs(store, tid, sid).get(tab, '')


def closes(cmd: str):
    "What a command closes - 'browser' (close/quit), 'tab' (the tab it works), 'other' (a tab it names) - else None."
    for argv in commands(cmd) or []:
        a = _head(argv)
        if not a: continue
        i = 0
        while i < len(a) and a[i].startswith('-'): i += 2 if a[i] in VALUED and '=' not in a[i] else 1
        verb, rest = (a[i].lower() if i < len(a) else ''), [x for x in a[i + 1:] if not x.startswith('-')]
        if verb in ('close', 'quit', 'exit'): return 'browser'
        if verb == 'tab' and rest[:1] == ['close']: return 'other' if rest[1:] else 'tab'
    return None




# ── approved: run it, on the same page; dismissed: say so ─────────────────────────────────────────────────────────────────
# ONE ACT, ONE PRESS, AND HIS YES IS TO WHAT IT SENDS (walk 23, 2026-11-25: a held Post approved over an empty box - "You approved it - the
# page did not take it" - and a card that said only "Trigger a control on X"). The press that cannot be undone is the one step that waits; what
# the page's form held as it was held rides on that step (its `fields`), is said on the card and to the agent in these words, and his yes runs
# only while the page still holds it (_perform) - a card changed after it was shown does not run, a page changed under its card neither
def holds(p: dict) -> str:
    "What the form of a held step's page held, in words: each written box and the file a file box holds - '' when nothing is filled in."
    fs = [f for f in p.get('fields') or [] if isinstance(f, dict) and f.get('t') not in ('checkbox', 'radio', 'hidden', 'password') and not f.get('aside') and str(f.get('v') or '').strip()]
    return ' · '.join([f'"{_cut(f.get("l") or f["v"], 280)}"' if f.get('t') != 'file' else f"the file {re.sub(r'^.*[/]', '', str(f['v']).replace(chr(92), '/'))}" for f in fs])
def held_says(p: dict) -> str:
    "A held step as its card and its agent are told it: what it does, and what the page holds for it to send."
    w = ' '.join(str(p.get('what') or p.get('command') or '').split())[:300]
    if p.get('action') != 'browser_act' or 'fields' not in p or p.get('signup'): return w
    return f'{w} - the page holds {h}' if (h := holds(p)) else f'{w} - nothing is filled in on the page'


def _held_at(sid: str) -> tuple:
    "(the tab session `sid`'s commands work, its address) as its own Chrome lists it - ('', '') when that cannot be read."
    from . import browserview
    tab = browserview.active_tab(sid)
    return (tab, next((str(t.get('url') or '') for t in browserview.pages(sid) if t.get('id') == tab), '')) if tab else ('', '')


def held_on(sid: str, p: dict, ts: list = None) -> bool | None:
    """Whether held step `p`'s OWN TAB is still on the page it was held on - True / False, None when the browser cannot be read. ...BY ITS TAB,
    never the page the browser shows (walk 5, 2026-11-19: a sign-up held on one site's tab stayed lit while another site's tab was shown, and
    its Approve ran on that other site's page). An older card that named no tab is on its page while some tab of the browser is."""
    from . import browserview
    ts = browserview.pages(sid) if ts is None else ts
    if not ts: return None
    url, tab = str(p.get('url') or ''), str(p.get('tab') or '')
    if tab: return any(t.get('id') == tab and _same_page(str(t.get('url') or ''), url) for t in ts)
    return any(_same_page(str(t.get('url') or ''), url) for t in ts)


LEFT = "The browser had already left that page on {name}, so nothing was done. The agent goes back and holds it again for your press."
def left_line(p: dict) -> str: return LEFT.format(name=p.get('name') or p.get('site') or p.get('signup') or 'the site')


def held_tab(sid: str, p: dict) -> str:
    "The tab held step `p` runs on: the one it was held on, while it is still on that page - else RuntimeError(LEFT). Never the tab shown now."
    from . import browserview
    ts = browserview.pages(sid)
    if not ts:                  # ...a browser whose tabs cannot be listed (no DevTools port of ours): its page is read the old way, never run blind
        here = address(sid, browserview.state(sid, fresh=True))
        if not here: raise RuntimeError(f"Taskuary could not read which page the agent's browser is on, so it could not check it is still on "
                                        f"{p.get('name') or p.get('site') or 'the page'} - nothing was done. {AGAIN}")
        if _same_page(here, str(p.get('url') or '')): return ''
        raise RuntimeError(left_line(p))
    if p.get('tab'):
        if held_on(sid, p, ts): return str(p['tab'])
    else:
        on = [t for t in ts if _same_page(str(t.get('url') or ''), str(p.get('url') or ''))]
        if len(on) == 1: return str(on[0]['id'])
    raise RuntimeError(left_line(p))


def _same_page(a: str, b: str) -> bool: return a.split('#', 1)[0].rstrip('/') == b.split('#', 1)[0].rstrip('/')


class Unconfirmed(RuntimeError):
    unconfirmed = True

    def __init__(self):
        super().__init__("Browser response unavailable.")


def perform(store, tid: int, p: dict, run=None) -> dict:
    """The owner's yes: run the held command in the session's browser - only while that browser is still on the page the act was
    judged on, since a ref like @e12 means another control on another page. `run`: the runner (tests stand one in). One that fails
    marks the session, so the page it failed on is kept if the session stops there (browserview.keep_last)."""
    from . import gate, browserview
    try:
        if p.get('review') and (store.get_review(p['review']) or {}).get('DeliveryAttemptedAt'):
            raise Unconfirmed()
        result = _perform(store, tid, p, run)
        if result.get('performed'): gate.remember(store, tid, p.get('keys'))
        return result
    except RuntimeError:
        if p.get('sid'): browserview.ended_on(str(p['sid']), 'failed', store, tid)
        raise


# A FAILURE A LATER STEP OVERCAME IS THAT OUTCOME (design round 6, D3: "Failed - No account: the site kept its sign-up form up ... run
# `agent-browser signup` again" stood red under the line that said the account was active). Kept where it happened, with what came of it:
# the card he pressed reads done on a later try - never a live red failure the work has since got past. The same act only - a sign-up made
# on that site, or the very command run there - never any later step on the site.
OVERCOME = 'overcome by a later step'
def overcome(store, tid, site: str, said: str, signup: bool = False, command: str = '') -> list:
    "The failed browser cards on task `tid` for `site` that this later success did: settled done, saying `said`. -> their review ids."
    from .card import press_failed
    if not (store and tid and site): return []
    out = []
    for r in (r for r in store._rows("SELECT * FROM review WHERE TaskId=? AND Kind='action'", (int(tid),)) if press_failed(r)):
        try: p = json.loads(r.get('DraftText') or '{}') or {}
        except (TypeError, ValueError): continue
        if not isinstance(p, dict) or p.get('action') != 'browser_act' or p.get('site') != site: continue
        if r.get('DeliveryAttemptedAt') and r.get('ActError'): continue
        if not ((signup and p.get('signup')) or (command and str(p.get('command') or '') == command)): continue
        if store.review_overcome(r['ReviewId'], json.dumps({**p, 'about': said, 'result': {'performed': said}}), OVERCOME): out.append(r['ReviewId'])
    if out: store.audit('task', int(tid), 'cards_overcome', 'taskuary', 'system', {'rids': out, 'site': site})
    return out


REOPEN_WAIT = 20.0                  # how long a page opened again under a held step is given to load and draw its control
def _loaded(sid: str, end: float) -> bool:
    "Whether session `sid`'s tab finished loading a page before the clock reaches `end`; a tab that cannot be read has not."
    from .signin import SignInError, connect
    while time.time() < end:
        try:
            c = connect(sid)
            try:
                if c.js('document.readyState') == 'complete' and str(c.js('location.href') or '') not in ('', 'about:blank'): return True
            finally: c.close()
        except (SignInError, OSError) as e: logger.debug(f'browsergate: {sid} not readable yet - {e}')
        time.sleep(.3)
    return False


def reopened(sid: str, p: dict, args: list) -> tuple:
    """Held step `p`'s page opened again in session `sid`'s browser, its boxes filled back as the card shows them, and its @ref made the one
    the page now gives the control it was held on (by role and name, the only one so named). -> (p on that new tab, args). RuntimeError where
    any of it cannot be made exact: nothing is pressed."""
    from . import browserview, signin
    where, url = p.get('name') or p.get('site') or 'the page', str(p.get('url') or '')
    if not url or not browserview.start(sid, url):
        raise RuntimeError(f"the agent's browser is closed and {where} could not be opened again"
                           f"{f' ({w})' if (w := browserview.failed_why(sid)) else ''} - nothing was done. {AGAIN}")
    # Give the document and the held control the same bounded window to load.
    end = time.time() + REOPEN_WAIT
    _loaded(sid, end)
    fs = [f for f in p.get('fields') or [] if isinstance(f, dict) and f.get('k')]
    if any(f.get('t') == 'file' for f in fs):
        raise RuntimeError('The attachment must be selected again and reviewed before submitting. ' + AGAIN)
    def refill():
        c = signin.connect(sid)
        try:
            # A restored session may have been redirected to a login page.
            if not _same_page(str(c.js('location.href') or ''), url): raise RuntimeError(left_line(p))
            return c.js(f'{signin.REFILL}({json.dumps(fs)})')
        finally: c.close()
    restored = refill() if fs else 0
    if not (ref := next((t for t in args if t.startswith('@') and len(t) > 1), '')): return {**p, 'tab': ''}, args
    was = p.get('control') or {}
    def held_refs():
        return [m['ref'] for m in re.finditer(_REF_LINE.format(ref=r'e\d+'), str(page(sid).get('elements') or ''), re.M)
                if was and (m['role'], (m['name'] or '').strip()) == (was.get('role'), was.get('name'))]
    while len(refs := held_refs()) != 1 and time.time() < end: time.sleep(.5)
    if len(refs) != 1:
        raise RuntimeError(f"{where} was opened again, but the {was.get('role') or 'control'} \"{was.get('name') or ref}\" this was held on is not "
                           f"there as one control now, so nothing was pressed. {AGAIN}")
    # The form can mount after document.readyState is complete.
    if isinstance(restored, int) and restored < len(fs): refill()
    return {**p, 'tab': ''}, [f'@{refs[0]}' if t == ref else t for t in args]


def _perform(store, tid: int, p: dict, run=None) -> dict:
    from . import browserview
    from .signin import form_fields, form_state
    sid, args = str(p.get('sid') or ''), list(p.get('args') or [])
    if not sid or not args: raise RuntimeError('this held act names no browser command')
    # ...HIS PRESS CHANGES NO PAGE BUT A FIXTURE'S IN A CAPTURED RUN (capture.browser): caught and logged, and nothing runs - a sign-up's neither
    todo = acts(shlex.join([EXE, *map(str, args)])) or [{'verb': str(args[0]).lower(), 'args': args}]
    if (no := captured(tid, sid, todo, lambda: [u for u in (p.get('url'), browserview.state(sid).get('url')) if u] or [''], p.get('what') or '')):
        _tell(store, tid, f"The owner's press was not run: {no}.", wake=True)
        store.audit('task', tid, 'browser_act_captured', 'owner', 'human', {'site': p.get('site'), 'what': p.get('what')})
        return {'performed': None, 'refused': no}
    if p.get('signup'):                     # a sign-up: filled again where the agent has moved on, its password made and kept (signin.send_held)
        from . import signin
        return signin.send_held(store, tid, sid, p)
    # ...A BROWSER CLOSED UNDER THE CARD IS OPENED AGAIN ON ITS PAGE (walk 33, locked rule 7: a restart between the held submit and his press
    # shut the browser, his Approve answered "the agent's browser is closed", and the agent filled the form again for a second card): the page
    # is put back as the card shows it, and every check below holds the press to exactly that
    if not browserview.state(sid, fresh=True).get('open'): p, args = reopened(sid, p, args)
    # ...ON THE TAB IT WAS HELD ON, AND ONLY WHILE THAT TAB IS ON ITS PAGE (walk 5, 2026-11-19: his yes to one site's step ran on another
    # site's page, the tab then shown): never whatever tab is active - that tab is made the one the command works, or nothing runs
    tab = held_tab(sid, p)
    if tab and browserview.active_tab(sid) != tab and not browserview.switch_tab(sid, tab): raise RuntimeError(left_line(p))
    here = str(p.get('url') or '')
    # ...AND THE REF STILL NAMES THE CONTROL IT WAS HELD ON: a page that re-draws itself on one address (a checkout's next step, a list that
    # reloaded) gives @e12 to another control at its next snapshot, and the owner's yes to "Continue" clicked "Remove item"
    if (was := p.get('control')) and (now := control({'args': args}, page(sid))) and (now.get('role'), now.get('name')) != (was.get('role'), was.get('name')):
        raise RuntimeError(f"the {was.get('role') or 'control'} \"{was.get('name')}\" this was held on is no longer where it was on "
                           f"{p.get('name') or p.get('site') or 'the page'} - the page has changed since, so nothing was done. {AGAIN}")
    # Compare the captured fields themselves. The card summary omits controls and shortens long values.
    if 'fields' in p:
        form = form_state(sid)
        where = p.get('name') or p.get('site') or 'the page'
        if not form or form.get('incomplete'):
            raise RuntimeError(f"Could not verify the form on {where}, so nothing was pressed. {AGAIN}")
        if form_fields(sid, form) != p['fields']:
            raise RuntimeError(f"{where} no longer holds what this card showed, so nothing was pressed. {AGAIN}")
    # ...WHERE THE AGENT RAN IT: `upload @e5 ./resume.pdf` approved ran from the server's own folder, and its relative path named another file
    # Commit before crossing the browser boundary. A restarted process must not spend this press twice.
    if (rid := p.get('review')) and not store.begin_browser_press(rid, tid): raise Unconfirmed()
    try:
        rc, said = run(sid, args) if run else run_act(sid, args, 60, 'act', cwd=p.get('cwd'))
    except ConnectionRefusedError:
        raise
    except (TimeoutError, ConnectionError, subprocess.TimeoutExpired, DriverTimeout) as exc:
        raise Unconfirmed() from exc
    if rc == 124 or rc < 0:
        raise Unconfirmed()
    said = ' '.join(str(said or '').split())[-600:]
    if rc != 0:
        # THE OWNER SAID YES AND THE PAGE SAID NO (the browser-agent walk, 2026-11-04: a click held for a yes landed under a menu the page
        # laid over it). The raw refusal stood under Approve - agent-browser's own words, selectors and all - Approve pressable again into
        # the same refusal, and the agent never heard. The agent is told what the browser said and goes on another way; the owner reads
        # one plain line, and the held act is over.
        why = 'something on the page covers that control' if 'covered by' in said else said[-200:] or 'the browser could not do it'
        _tell(store, tid, f"The owner approved it, but the browser could not do it: {said[-300:] or 'agent-browser failed'}. Nothing was done.", wake=True)
        if p.get('sid'): browserview.ended_on(sid, 'failed', store, tid)
        store.audit('task', tid, 'browser_act_refused', 'owner', 'human', {'site': p.get('site'), 'what': p.get('what')})
        return {'performed': None, 'refused': f"{p.get('name') or p.get('site') or 'The page'} did not take it - {why}. The agent was told and goes on another way."}
    now = str(browserview.state(sid, fresh=True).get('url') or '')
    from . import cardqueue, signin
    signin.acting(store, tid, sid, signin.site_of(here))
    # ...AND WHAT THE PAGE SAYS NOW, AS EVERY ACT OF ITS BROWSER ANSWERS (webtools._look; both engines' eval round: a held Submit pressed after
    # a restart told the agent the address alone, and the portal's own reference on the page that came back was never in its words): the page a
    # press left can be one no address brings back - the answer to a form sent
    seen = _page_after(sid)
    told = (f"The owner approved it and Taskuary ran `{p.get('command')}` in your browser. It said: {said[-300:] or 'done'}. "
            + (UPLOAD_CHECK + ' ' if args[0] == 'upload' else '')
            + (f"The page now:\n{seen}" if seen else f"The page is now {now or 'unknown'}"))
    _tell(store, tid, f'{told}.', wake=True)
    store.audit('task', tid, 'browser_act_done', 'owner', 'human', {'site': p.get('site'), 'what': p.get('what'), 'command': str(p.get('command') or '')[:300],
                                                          'said': now or said[-300:]})
    overcome(store, tid, p.get('site'), f"Done on a later try: {p.get('what') or p.get('command')}", command=str(p.get('command') or ''))
    # ...and the act his earlier press handed the agent is done now its own final press has run (cardqueue.done) - a post as its page shows it
    # (went: his card whose press failed before reads posted too); where no box held its words, sent and not yet seen, its agent's check settles it
    if not p.get('signup'):
        from .proposals import is_post
        # ...THE CARD THIS ACT WAS HELD ON, BY ITS ID (`card`, written at its raise) - never whichever is in flight when its result lands
        # (docs/design/loop-truth.md, item 10: a late result of A's would settle B, in flight by then)
        fl = (cur if (cur := cardqueue.in_flight(store, tid)) and p.get('card') and cur['ReviewId'] == p['card'] else None)
        ran = went(store, tid, sid, {'url': here, 'fields': p.get('fields') or []})
        if fl and not is_post(cardqueue_card(fl)): cardqueue.done(store, tid, f"{p.get('what') or p.get('command')} on {p.get('name') or p.get('site') or 'the page'}", rid=fl['ReviewId'])
        elif fl and ran is None: cardqueue.went_up(store, fl, seen=False)
    return {'performed': p.get('what') or p.get('command'), 'site': p.get('site'), 'page': now}


def _page_after(sid: str) -> str:
    "The page session `sid`'s browser is on, as the browser tool answers an act with it - '' where it cannot be read."
    from . import webtools
    # ...best effort: his press ran whatever a read of its page says, and a read that fails leaves its address said instead
    try: return webtools._look(sid, {})
    except Exception as e: logger.debug(f'browser {sid}: the page after a held act was not read - {e}'); return ''




# THE OWNER'S NO IS SAID AS THEIRS, AND ONCE (agent walk 2, 2026-11-10): Reject on a held push reached the agent as the adapter's "User
# refused permission to run tool" - the sentence it also gets when Taskuary blocks a step by itself - so it ended its turn asking for the
# same push again. One sentence for every road a no comes by (a dismissed card, the held steps of a turn, the Allow/Reject buttons)
OWNER_NO = "That is the owner's own answer, not a block of Taskuary's."
def not_approved(what) -> str: return f'The owner did not approve it: {what} was NOT done. {OWNER_NO}'
def declined(store, tid: int, p: dict) -> None:
    _no(store, tid, not_approved(p.get('what') or p.get('command')))
def _no(store, tid: int, text: str) -> None:
    """HIS NO NEVER WAKES THE AGENT, on any card (the owner, 2026-11-26: each Dismiss woke it, and it wrote under the card still waiting): it is
    on its card, and kept as the task's event - told to its agent as his own with its next turn (events.take)."""
    from . import events
    events.note(store, tid, text)


# the turn an approval wakes says what happened. ...AND NOTHING ABOUT WHAT DID NOT (agent walk 2, 2026-11-10): told "(with its link, if it
# gave one)", the agent closed every sent mail with "No link came back with it."
# ...AS FAR AS THE RESULT GOES (a walk, 2026-11-18): told "what it did" after a payment note was sent, the agent said "Accounts Payable
# received the payment request" - a mail that went is sent, not read, and nobody had answered


def _tell(store, tid: int, text: str, wait: bool = False, wake: bool = False, news: bool = False) -> bool | None:
    """Words to the agent working the task, by THE ONE ROAD every input to an agent takes (general.to_agent): a live chat hears them as its
    next turn at once, a coding session or an agent asking by the waiting room. A task with none running gets the comment only - unless the
    words are a yes that RAN (`wake`): an agent that answered and rests is started on them, as any approval starts it. It was left asleep,
    the step done and nobody to say so or go on (the spine audit, 2026-11-09). A no wakes nobody: it is heard with the owner's next line.
    A live full-tools session on a task a stranger now writes on is told nothing (terminal.stranger_now says why). `wait`: tests.
    `news`: what its own work on the page brought about (a human check handed to him, a hand-over its own move closed) - nothing new from
    anyone, so it goes INTO the turn at work (steer) or nowhere: walk 7, 2026-11-23, an agent at rest was woken up to four times after a turn
    with no new input, each wake one more paragraph. Its next turn's facts carry what still waits on him, and the chat says what closed. -> False
    where no turn took it."""
    from . import cardqueue, events, general, presswait, terminal as term, workerstate as ws
    # ...A CALL HELD AT ITS CARD HEARS IT AS ITS ANSWER (agenttools.held): said, never a wake into a session busy inside that call
    if presswait.holding(at=(store, tid)): events.note(store, tid, text); return None
    # ...NOR A TURN STARTED UNDER A CARD THAT WAITS ON HIM (general.to_agent; walk 3, F2: his I'm done woke it under a card raised again): its
    # event, read by its next turn
    if not cardqueue.row_over(store, tid): events.note(store, tid, text); return None
    sess = ws._live(tid)
    if sess is not None and term.stranger_now(store, tid, sess): return None
    if news:
        # ...a coding session's turn takes it as a prompt of Taskuary's (acpcoding.prompt), where its adapter steers
        try: return bool(sess.steer(text) if callable(getattr(sess, 'steer', None)) else getattr(sess, 'steerable', lambda: False)() and sess.prompt(text, brief=True))
        except Exception as e: logger.debug(f'browsergate: task {tid} - the turn at work did not take the news - {e}')
        return False
    try: how = general.to_agent(store, tid, text, pressed=wake, start=wake, **({'wait': True} if wait else {})) if sess is not None or wake else ''
    except Exception as e: how = logger.warning(f'browsergate: task {tid} - its agent was not told - {e}')
    if not how: store.add_comment(tid, 'taskuary', 'agent', f'{text} (No agent is running on this task to tell.)')


# ── a step only the owner can do, handed over ON THE PAGE (a captcha, a code only he has - browserview.your_turn) ───────────────────────
# A press the agent may not make is never handed over here any more - it is a card in the chat (_check). What stays the owner's on the page is
# what only he can do there; Taskuary watches it move on and tells the agent.
PRESS_FOR, PRESS_EVERY = 30 * 60, 1.5
PRESS_STEADY = 2                # readings in a row past the step: a page mid-navigation reads as anything for a moment
HANDS: dict = {}                # holds nothing: the locked contract tests' setup clears it by name (gone with the owner's OK to touch them)
def hand(store, tid, rid: str) -> dict:
    "The hand-over `rid` as its step card keeps it - the one stored record (pagestep.hand)."
    from . import pagestep
    return pagestep.hand(store, tid, rid)
# what the watch reads of the page: where it is, its title, whether the control the agent named is still on it (by its own name), and the
# boxes and frames it shows - a form or a challenge gone from it is the step done, wherever the page stays
LOOK = r"""((name) => { %s
  const norm = (t) => String(t || '').replace(/\s+/g, ' ').trim().toLowerCase(), want = norm(name);
  const vis = (e) => { const r = e.getBoundingClientRect(); return r.width > 1 && r.height > 1; };
  const there = !!want && deepAll('button, input[type=submit], input[type=button], input[type=image], [role=button], a').some((e) => vis(e)
    && [e.innerText, e.value, e.getAttribute('aria-label'), e.title].some((t) => norm(t) === want));
  const marks = deepAll('input, select, textarea, iframe').filter((e) => vis(e) && e.type !== 'hidden').map((e) => e.tagName === 'IFRAME'
    ? 'f:' + String(e.src || '').split('?')[0] : 'i:' + (e.name || e.id || e.getAttribute('aria-label') || e.type)).slice(0, 60);
  return { href: location.href, title: document.title, there, marks };
})"""


def _look(c, name: str) -> dict | None:
    from . import signin
    try: f = c.js(f'{LOOK % signin.DEEP}({json.dumps(name or "")})')
    except Exception: return None                                          # mid-navigation, or the tab is gone
    return f if isinstance(f, dict) and f.get('href') else None


def past(start: dict, now: dict) -> bool:
    "Has the page moved past the step: another address, the control the agent named gone, or every box and frame the step showed gone?"
    href = lambda f: str((f or {}).get('href') or '').split('#', 1)[0].rstrip('/')
    was = set((start or {}).get('marks') or [])
    return (href(now) != href(start) or bool((start or {}).get('there') and not now.get('there'))
            or bool(was and not was & set(now.get('marks') or [])))


def _waits(store, tid: int, sid: str, rid: str) -> bool:
    "Is this hand-over still open - nobody answered it, and the owner has not spoken to the agent since?"
    from . import workerstate as ws
    return any(r['RequestId'] == rid for r in ws.open_requests(ws.events(store, tid, sid)))


def on_tab(store, tid: int, sid: str, rid: str, what: str, site: str) -> None:
    """Step `rid` handed to him on session `sid`'s page: its card stands (the one raise) and keeps the tab and the page it was handed on, and when -
    a your-turn and a sign-in alike, so what he does with it is known by tab (dismissed)."""
    from . import browserview, pagestep
    pagestep.sync(store, tid)
    pagestep.handed(store, tid, rid, sid=str(sid), what=what, site=site, tab=browserview.active_tab(sid), url=str(browserview.state(sid).get('url') or ''), at=time.time())


def watch_turn(store, tid: int, sid: str, rid: str, what: str, site: str, watch=...) -> None:
    """A step only the owner can do on the page - a captcha, a card number (browserview.your_turn) - watched as a press is (the owner,
    2026-11-05: "if we need the user we should wait for them to do it"): when the page moves on, the agent hears it and goes on. Done stays."""
    if watch is ...: watch = globals()['watch']
    on_tab(store, tid, sid, rid, what, site)
    if watch: threading.Thread(target=watch, args=(store, tid, sid, rid), daemon=True, name=f'turn-watch-{tid}').start()


def watch(store, tid: int, sid: str, rid: str, conn=None, every: float = PRESS_EVERY, until: float = PRESS_FOR) -> bool:
    """While the hand-over is open: the page moved past the step, the owner did it - the agent hears what the page shows. True when it closed
    the hand-over. Out of time, or the browser closed under it, it stays open. `conn`: the DevTools connection (tests stand one in)."""
    from . import browserview, signin
    name = ''
    try: c = conn or signin.connect(sid)
    except Exception as e: logger.debug(f'browsergate: the page of task {tid} is not watched for the step - {e}'); return False
    try:
        end, steady = time.time() + until, 0
        start = _look(c, name)
        while start is None and time.time() < end and _waits(store, tid, sid, rid): time.sleep(every); start = _look(c, name)
        while time.time() < end and _waits(store, tid, sid, rid):
            time.sleep(every)
            now = _look(c, name)
            if now is None:
                # ...A BROWSER THAT CLOSED SETTLES NOTHING (walk 32, locked rule 7: a restart shuts the app's own browser, and the step he was asked
                # to review was answered "not done" and greyed): his card stands, says its page is gone, and Open the page brings it back (shown_ask)
                if not browserview.state(sid, fresh=True).get('open'): return False
                if gone(sid, rid, of=(store, tid)): return tab_gone(store, tid, rid)
                continue
            steady = steady + 1 if past(start, now) else 0
            # ...WHO MOVED IT (the owner's rule: tell the truth): the agent's own browser command since the hand-over is the agent's move, never his.
            # Moved any other way, his step stands until his I'm done (locked rule 5; the walk, 2026-12-02: a sign-in page that moved on to its code
            # page closed his step as done) - what the page shows then is the fact his press tells the agent (done)
            if steady >= PRESS_STEADY and agent_moved(store, tid, sid, rid): return left_by_agent(store, tid, rid)
        return False
    finally:
        if conn is None: c.close()


def _close(store, tid: int, rid: str, said: str, by: str = 'owner', tell=None) -> dict | None:
    """Close the hand-over ONCE - the watch and the owner's words may race: the once is its step card's (pagestep.once 'closed'), kept across a
    restart - and record its answer. What it was, or None if it was closed already.
    `tell(h)`: what its agent is told of it. Where a call of it is held at the step's card that is the call's answer, so it is noted BEFORE
    the ask closes (as signin._continue): the close lets the call go at once, and it has it (`told` on what is returned)."""
    from . import events, pagestep, presswait, workerstate as ws
    req = next((r for r in ws.open_requests(ws.events(store, tid)) if r['RequestId'] == rid), None)
    h = hand(store, tid, rid)
    if not req and not h.get('at'): return None             # ...nothing open under it, and never handed on a page
    if h and pagestep.once(store, tid, rid, 'closed') is False: return None
    h = {'sid': str(req['Sid']) if req else '', 'site': 'the page', **{k: v for k, v in h.items() if v not in ('', None)}}
    from . import browserview
    browserview.keep_soon(h['sid'])                         # a step through on the page - a code, a check: what it set is kept now
    if req and tell and presswait.holding(at=(store, tid)): events.note(store, tid, tell(h)); h = {**h, 'told': True}
    if req: ws.record(store, tid, h['sid'], 'answered', request_id=rid, text=said, source=by)
    return h


def agent_moved(store, tid, sid: str, rid: str) -> bool:
    """Whether a browser command of the agent's that can move the page of hand-over `rid`'s TAB began since it was handed (browserview.moved) -
    a command on another tab is no move of this one (docs/design/loop-truth.md, item 10: a redirect on his tab while the agent worked another
    read as the agent's, and his step ended "the agent left that page")."""
    from . import browserview
    h = hand(store, tid, rid)
    return bool(at := h.get('at') or 0) and browserview.moved(sid, str(h.get('tab') or '')) > at


# A HAND-OVER THE AGENT WALKED AWAY FROM IS WITHDRAWN IN TASKUARY'S WORDS (the owner's rule, tell the truth - 2026-11-19: the agent opened
# another page while a human check waited on him, and the chat read "You did the step on nowsecure.nl - the agent goes on"; he had done
# nothing). Nothing is said as his, no press of his is recorded; the agent hears that the step is off his hands
NOT_NEEDED_ANY_MORE = 'The agent left that page, so the step is no longer needed'
def left_by_agent(store, tid: int, rid: str) -> bool:
    h = _close(store, tid, rid, NOT_NEEDED_ANY_MORE, by='taskuary')
    if not h: return False
    store.add_comment(tid, 'taskuary', 'agent', f"{NOT_NEEDED_ANY_MORE} ({h.get('what') or 'on ' + h['site']}).")
    _tell(store, tid, f"You moved the page on while the owner held the step you handed them ({h.get('what') or 'on the page'}), so it is off "
                      "their hands - they did nothing there.", news=True)
    return True


def tab_gone(store, tid: int, rid: str) -> bool:
    """The tab handed to him closed under the step: it stays on his card as gone, with Try again (shown_ask), and the agent is told the fact -
    nothing was done there. False when nothing is open under `rid` any more."""
    h = hand(store, tid, rid)
    if not h.get('at') or h.get('closed') or not _waits(store, tid, h['sid'], rid): return False
    _tell(store, tid, f"The tab you handed the owner ({h.get('what') or 'a step on ' + str(h.get('site') or 'the page')}) closed before they did "
                      "the step - nothing was done there. Their card says so, with a way to open it again.", news=True)
    return True


def gone(sid: str, rid: str = '', live: bool = True, of: tuple = None) -> bool:
    """Is the page a step was handed over on gone: no live session of ours under its id (idled, stopped, a restart), its browser closed - or
    the tab it was handed on (`rid`'s, on its step card: hand, read with `of` = (store, tid)) no longer among the browser's tabs? `live`:
    asked of its Chrome now (a press); else from what was last seen of it (what his screen draws: browserview.seen_pages), never waiting on it"""
    from . import browserview, terminal as term
    s = term.SESSIONS.get(str(sid))
    if not (s is not None and getattr(s, 'alive', False)) or not browserview.state(str(sid), fresh=live).get('open'): return True
    h = hand(*of, rid) if of and rid else {}
    tab = str(h.get('tab') or '')
    return bool(tab) and bool(ts := browserview.pages(sid) if live else browserview.seen_pages(sid, h.get('at') or 0)) and not any(t.get('id') == tab for t in ts)


# A STEP ON A PAGE THAT IS GONE SAYS SO, AND ITS ONE PRESS IS THE MOVE THAT WORKS (the owner, 2026-11-10: "i cant see the screen"). A hand-over
# outlives its browser - a restart, a stopped session - and its card still read "press Save on the page" with Done, over no page at all; the
# Done told the agent the owner had finished. Its press now has the agent open the page again and put the step back in front of them.
GONE_LINE = ('The page for this step has closed, so it cannot be done there now - nothing was pressed. {again} has the agent open it again '
             'and put the step back in front of you.')
def shown_ask(req: dict | None, of: tuple = None) -> dict | None:
    """An open ask as the task draws it: a step handed over on a page that is gone, said so (`gone`), with Try again for its press. A sign-in's
    is `gone` too (the owner's live app, 2026-11-29: "Sign in to the camp site ... The page is open beside this card" over no page at all): its
    card says so and opens it again (pagestep.open_page) - its words and press stay the sign-in's."""
    from . import browserview, buttons, workerstate as ws
    if not ws.page_step(req) or not gone(req.get('sid'), req['request_id'], live=False, of=of): return req
    if not str(req['request_id']).startswith(browserview.TURN_PREFIX): return {**req, 'gone': True}
    again = buttons.label('try_again')
    return {**req, 'text': GONE_LINE.format(again=again), 'choices': [again], 'gone': True}


def done(store, tid: int, rid: str) -> bool:
    """THE VIEW'S DONE IS THE OWNER'S PRESS (the spine audit, 2026-11-09). It went to a chat as words typed in their name - a bubble they
    never wrote, a turn of its own, known here only by matching those words. It closes the hand-over as the page moving on does, and the
    agent is told by Taskuary that they SAY it is done: nothing saw the page move, so it looks first. A resting agent is started on it.
    False when the hand-over was closed already (a second press, or the watch got there first). On a page that is gone (shown_ask) the press
    is its Try again: the agent opens the page again and hands the step back."""
    from . import browserview, buttons, pagestep, workerstate as ws
    req = next((r for r in ws.open_requests(ws.events(store, tid)) if r['RequestId'] == rid), None)
    checked = time.time()
    lost = bool(req) and gone(req['Sid'], rid, of=(store, tid))
    # ...HIS PRESS IS SAID BY ITS CARD (the owner's rules, part 4; 2026-11-27: "if you write something it's not the card, not below it"): the step's
    # card reads Done, and "You pressed I'm done on <site>" stood under it - the row names the card, as a card's own act does (proposals.execute)
    card = {'review': c} if (c := pagestep.card_id(store, tid, rid)) else {}
    def say(h):
        if lost: return (f"The page you handed the owner ({h.get('what') or 'a step on it'}, on {h['site']}) closed before it could be done there, so Taskuary "
                         f"cannot tell whether it was. They pressed {buttons.label('try_again')}; the page was at {browserview.last_page(tid) or 'its address'}.")
        # ...ON THE TAB IT WAS HANDED OVER ON (the owner, 2026-11-15): he may have shown another tab meanwhile, and the agent's next command works
        # the tab shown - so the browser goes back to the step's own tab before the agent is told to look
        sid, tab = h['sid'], h.get('tab')
        if tab and browserview.active_tab(sid) != tab and not browserview.switch_tab(sid, tab):
            return pressed_done(h.get('what')) + ' Could not return to the original tab. Check the tab before continuing.'
        # gone() just fetched the live targets. No second connection or page script on the press path.
        page = next((p for p in browserview.seen_pages(sid, checked) if tab and p.get('id') == tab), {})
        return pressed_done(h.get('what'), shows=shows(sid, page) if tab else shows(sid))
    h = _close(store, tid, rid, 'Try again' if lost else browserview.TURN_DONE, tell=say)
    # ...A PRESS ON A HAND-OVER ALREADY CLOSED IS STILL HIS PRESS (walk 5, 2026-11-19: "I'm done" left no line and nothing moved for a minute -
    # the watch had closed the hand-over a beat before): a line in his voice, and the agent told to look and go on - never a press into nothing
    # ...SAID ONCE, BY ITS STEP CARD (pagestep.once 'pressed') - it was a clock of ten seconds in this process's memory: a second press an
    # eleventh second on, or after a restart, told the agent again
    first = lost or pagestep.once(store, tid, rid, 'pressed') is not False
    if not h:
        if not first: return True                         # ...a second press of the same Done: said once
        store.audit('task', tid, 'browser_act_pressed', 'owner', 'human', {'site': 'the page', 'btn': '', 'by': 'done', **card})
        _tell(store, tid, f"The owner pressed {browserview.TURN_DONE} on the page.", wake=True)
        return True
    if lost: store.audit('task', tid, 'browser_act_not_pressed', 'owner', 'human', {'site': h['site'], 'why': 'the page had closed'})
    else: store.audit('task', tid, 'browser_act_pressed', 'owner', 'human', {'site': h['site'], 'btn': '', 'by': 'done', **card})
    if not h.get('told'): _tell(store, tid, say(h), wake=True)
    return True


def shows(sid, page=None) -> str:
    "Reuse the live target when the step already checked its tab. Sign-in steps can have no tab id."
    from . import signin
    now = page if page is not None else signin.looking(sid, lambda c: _look(c, ''), None) or {}
    title = ' '.join(str(now.get('title') or '').split())[:160]
    url = str(now.get('url') or now.get('href') or '')
    return f'"{title}" ({url})' if title and url else url


def pressed_done(step: str = '', site: str = '', shows: str = '') -> str:
    """HIS I'M DONE ON A STEP HANDED TO HIM ON A PAGE, IN ONE SENTENCE FOR EVERY STEP (the hold probe, 2026-12-01: a payment handed over on a
    page that asked for a card's code took the sign-in road, and its agent was told "The owner pressed Signed in" - he had pressed I'm done on
    a payment): what he pressed, and the step it was, in the agent's own words."""
    from . import browserview
    return (f"The owner pressed {browserview.TURN_DONE}: they say they finished the step you handed them ({step or 'on the page'})"
            f"{f' on {site}' if site else ' on the page'}." + (f' The page now shows {shows}.' if shows else ''))


def not_pressed(store, tid: int, rid: str, why: str, his: bool = False) -> bool:
    "The hand-over closed without the press: the agent is told it was NOT done - `his`: by his own Dismiss, heard with its next turn (_no)."
    h = _close(store, tid, rid, why)
    if not h: return False
    (_no if his else _tell)(store, tid, f"The owner did not do the step you handed them ({h.get('what') or 'on the page'}): {why}. It was NOT done - the page is as you left it. {OWNER_NO}")
    store.audit('task', tid, 'browser_act_not_pressed', 'owner', 'human', {'site': h['site'], 'why': why})
    return True
