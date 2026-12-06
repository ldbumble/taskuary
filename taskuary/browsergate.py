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
# ...and its commands that only SET a field - tick, untick, choose (the real-CLI walk, 2026-11-16: ticking a sign-up's "I agree" box was held
# for the owner as "the AI could not tell whether it can be undone", and an Enter on the page could not tick it). They send nothing: an
# unsure verdict on one of them, or on typing, lets it go - the sending is judged on its own. A verdict SURE it can't be undone (a settings
# toggle that saves itself) still holds it.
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


def _unquoted_breaks(cmd: str) -> str:
    "The line with each newline OUTSIDE quotes made a `;` (a backslash before one joins the lines, as the shell does); a quoted one is kept."
    out, q, i, s = [], '', 0, str(cmd or '').replace('\r\n', '\n')
    while i < len(s):
        c = s[i]
        if c == '\\' and q != "'" and i + 1 < len(s):
            out.append(' ' if s[i + 1] == '\n' and not q else c + s[i + 1]); i += 2; continue
        if q: q = '' if c == q else q
        elif c in '"\'': q = c
        elif c in '\r\n': c = ' ; ' if c == '\n' else ' '
        out.append(c); i += 1
    return ''.join(out)


# A `#` STARTS A COMMENT ONLY WHERE A WORD STARTS (red team round 5: `echo ok#; git push` - the reader dropped everything after a `#` in the
# middle of a word, which the shell does not, and the push after it went out unread). The shell's own rule, bash's and PowerShell's alike: an
# unquoted `#` at the start of a word, up to the end of its line. One reading for every gate that cuts a line into words (_segments, words)
def uncomment(cmd: str) -> str:
    "The line without its comments, as the shell reads them: a `#` inside a word (`ok#`, `a#b`), in quotes or after a backslash is text."
    out, q, i, s = [], '', 0, str(cmd or '')
    while i < len(s):
        c = s[i]
        if c == '\\' and q != "'" and i + 1 < len(s): out.append(s[i:i + 2]); i += 2; continue
        if q: q = '' if c == q else q
        elif c in '"\'': q = c
        elif c == '#' and (i == 0 or s[i - 1] in ' \t\r\n;&|()<>'):
            while i < len(s) and s[i] != '\n': i += 1
            continue
        out.append(c); i += 1
    return ''.join(out)


# A WINDOWS PATH IS ITS WORDS, UNQUOTED TOO (the HIPAA walk, 2026-12-05): `C:\PROGRA~1\Git\bin\git.exe push --force origin x:main` read
# as the program "C:PROGRA~1Gitbingit.exe" - a POSIX split takes a bare backslash for an escape - so no gate knew it was git, and the force
# push to main ran with no press. A backslash between a path's characters is its separator, read as /; an escaped quote, space or $ stays
_WIN_SEP = re.compile(r'(?<=[\w~.%$:-])\\+(?=[\w~.%-])')
def _win_paths(s: str) -> str: return _WIN_SEP.sub('/', s)


# ── which part of a shell command is a browser act ────────────────────────────────────────────────────────────────────────
def _segments(cmd: str, comments: bool = True):
    """The simple commands in a shell line, as argv lists - split on ; && || | and on newlines outside quotes. None when it cannot be read.
    `comments` False: a line for cmd.exe, which has no `#` comment - every word of it is read."""
    try:
        lx = shlex.shlex(_unquoted_breaks(_win_paths(uncomment(cmd) if comments else cmd)), posix=True, punctuation_chars=';&|()<>')
        lx.whitespace_split, lx.commenters = True, ''
        toks = list(lx)
    except ValueError: return None
    out, cur, redir = [], [], False
    for t in toks:
        if t and set(t) <= set(';&|()<>'):
            # ...A REDIRECTION IS NO SEPARATOR AND NO ARGUMENT (the real-CLI walk, 2026-11-16: `fill @e1 "Alex Doyle" 2>/dev/null` read as
            # fill @e1 "Alex Doyle" 2 - run for the owner, the box said "Alex Doyle 2"): its descriptor before it and its target after it go
            if '<' in t or '>' in t:
                if cur and re.fullmatch(r'\d{1,2}', cur[-1]): cur.pop()
                redir = True; continue
            if cur: out.append(cur)
            cur, redir = [], False
        elif redir: redir = False
        else: cur.append(t)
    if cur: out.append(cur)
    return out


def words(seg: str) -> list:
    """One simple command's words as the shell will see them: quotes joined to what they touch (`"$HOME"/.ssh/x` is one path) and a redirect cut
    from the word it is stuck to (`cat<x`). On Windows a backslash is a path's separator, never an escape."""
    try:
        seg = uncomment(seg)
        lx = shlex.shlex(seg.replace('\\', '\\\\') if os.name == 'nt' else seg, posix=True, punctuation_chars=True)
        lx.whitespace_split, lx.commenters = True, ''
        return list(lx)
    except ValueError: return [x.strip('"\'') for x in seg.split()]      # a quote the split cut in two (`cmd /c "cd X && rd Y"`)


def _is_exe(tok: str, exe: str = EXE) -> bool:
    # `npx agent-browser@0.41.0 click ...` is the same tool: a pinned version must not walk an act past the gate
    return re.sub(r'(?<=.)@[^/]*$', '', re.sub(r'\.(exe|cmd|ps1|bat)$', '', os.path.basename(str(tok).replace('\\', '/')).lower())) == exe


def joined(cmd: str) -> str:
    "The line as the shell will join its words, for a cheap test of what it names: `agent-brows''er` and `g\"\"h` are agent-browser and gh."
    return re.sub(r'[\'"\\`]', '', str(cmd or '')).lower()


def names(cmd: str, exe: str = EXE) -> bool:
    "The cheap test: does this line name `exe` at all, as the shell will join it?"
    return exe in joined(cmd)


# THE SHELL'S OWN GRAMMAR AROUND A COMMAND: its reserved words open one (`for ...; do agent-browser click`, `if ...; then ...`), and the
# programs that only LAUNCH another run the command named after their own options (`timeout 30 agent-browser click @e3` pressed "Pay now"
# past the gate, read as a call of `timeout`; `... | xargs agent-browser click`). Read as no browser act, every one of them ran ungated
RESERVED = frozenset('do then else elif if while until { ! time'.split())
LAUNCHERS = frozenset('npx pnpm dlx bunx yarn exec call cmd command timeout env nice ionice nohup time sudo doas xargs stdbuf setsid unbuffer '
                      'caffeinate chrt taskset watch chronic flock nsenter chroot start start-process saps'.split())


def launched(argv: list, is_tool) -> list:
    """One simple command from the program that does the work: past `FOO=bar`, `&` and the shell's reserved words, and past a launcher to the
    first word `is_tool` names (shellgate's tools, the browser's, the desktop's) - else past the launchers alone. The gates read what this
    returns, never `timeout`."""
    i = 0
    while i < len(argv) and (re.match(r'^[A-Za-z_][A-Za-z0-9_]*=', argv[i]) or argv[i] == '&' or argv[i] in RESERVED): i += 1   # FOO=bar ..., do ...
    if i < len(argv) and not is_tool(argv[i]) and re.sub(r'\.(exe|cmd|bat)$', '', os.path.basename(argv[i].replace('\\', '/')).lower()) in LAUNCHERS:
        j = next((j for j in range(i + 1, len(argv)) if is_tool(argv[j])), None)
        if j is not None: return argv[j:]
        while i < len(argv) and argv[i].lower() in LAUNCHERS: i += 1
    return argv[i:]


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
    segs = _segments(cmd)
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
    for argv in (_segments(cmd) or []) if names(cmd) else []:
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


def barred(url: str) -> str:
    "Why the agent's browser may not go to `url` ('' when it may)."
    u = str(url or '').strip()
    if re.match(r'^(view-source:)?file:', u, re.I): return 'it is a file on this computer'
    try: p = urlsplit(u if '://' in u else 'http://' + u); host, port = (p.hostname or '').rstrip('.'), p.port
    except ValueError: return 'it is an address that cannot be read'
    # ...judged by what it reaches, never its spelling (red team round 4): a number in any of inet_aton's spellings, a name as it resolves here
    ips = [ip] if (ip := _ip(host)) is not None else _reaches(host, port) if host else []
    if host in _META or any(x.is_link_local or str(x) == 'fd00:ec2::254' for x in ips): return "it is the cloud's metadata or a link-local address"
    if port and (any(x.is_loopback or x.is_unspecified for x in ips) or host == 'localhost' or host.endswith('.localhost')) and port in _ports():
        return "it is Taskuary's own address or a browser's DevTools port"
    return ''


def refused(cmd: str) -> str:
    "Why this agent-browser line is refused outright, on any answer ('' when it is not): an address it may not open, or the DevTools door."
    if not names(cmd): return ''
    for argv in _segments(cmd) or []:
        a = _head(argv) or []
        w = [t.lower() for t in _own_args(a)]
        if any(t.split('=', 1)[0] == '--cdp' for t in a) or w[:2] == ['get', 'cdp-url'] or w[:1] == ['connect']:
            return "the browser's DevTools address is never the agent's - it drives this task's browser through agent-browser's own commands"
    return next((f'{d} is not opened: {why}' for d in dests(cmd) if (why := barred(d))), '')


# A CONNECTED SERVICE'S ACT IS ITS CARD'S, NEVER ITS SITE'S (the owner, 2026-11-25: "we are creating posts here not reading them. If the create
# fails or if I ask the agent to see if it's already posted it, or if it can read my posts, then it should read it"). Its site is opened and
# read like any other; what its card does - a press there the gate would hold (_check) - is answered with that fact, never held as a second
# card. One rule for every card that names its site (connectorcatalog `hosts`) and declares an act, while its connection can act
# (outbound.connect_fix - the answer its card's button is drawn from)
def _carded(url) -> dict | None:
    from . import connectorcatalog as cat
    u = str(url or '').strip()
    c = cat.site_card(_site(u if '://' in u else 'http://' + u))
    return c if c and c.get('actions') else None
def _connected(store, url) -> str:
    "'' unless `url` is on the site of a service whose card is connected - then that fact: what goes there is its card's, and what the card carries."
    from . import outbound
    from .proposals import MEDIA
    if not (c := _carded(url)) or outbound.connect_fix(store, c['type']): return ''
    press, tools = ', '.join(a['press'] for a in c['actions'] if a.get('press')), {a.get('tool') for a in c['actions']}
    carries = ', with its picture or video' if tools & MEDIA else ''
    return f"{c.get('title') or c['type']} is connected: what goes there is its card ({press}){carries}, done through the connection at the owner's press"
def card_site(store, url) -> str:
    "'' unless `url` is on the site of a service whose card is connected - then that fact, as the agent is told it for an act there."
    return f'{fact} - not this press on its site, which you may still open and read' if (fact := _connected(store, url)) else ''
# ...NOR IS A STEP ON ITS SITE HANDED TO HIM FOR WHAT THE CARD DOES (the owner, 2026-11-26: "we have linkedin connected, no need for browser" -
# he was handed "Sign in to LinkedIn so I can attach the video to the draft"). What a step is FOR is the guard model's to read, never a word
# list: a sign-in to read his own posts is his step, one to put a post up is the card's. No verdict - no AI, a failure, out of time - and the
# step stands: reading is never kept from the agent, and the act itself is still answered at its press (_check)
# ...AND WHAT A BARE STEP IS FOR IS READ OFF WHAT HE ASKED (walk 25, 2026-11-26: "Post this video on LinkedIn" - LinkedIn connected, and its agent
# opened linkedin.com and handed him "Sign in to LinkedIn": a step that says nothing of why, so nothing was read in it and it stood). His own
# words to this task's agent (asked) go to the same reader with the step
ACT_WANT = {'type': 'object', 'properties': {'writes': {'type': 'boolean'}}, 'required': ['writes']}
def _reads(store, system: str, user: str, key: str, brain=None, wait: float = None) -> bool:
    "Did the guard model answer `key` true of a step about to be handed to him? No AI, a failure, out of time: False - the step stands."
    from .llm import ask_json, build_llm
    def go():
        b = brain or build_llm(store, job='judge')
        return [ask_json(b, system, user, want={'type': 'object', 'properties': {key: {'type': 'boolean'}}, 'required': [key]}, need=(key,)).data] if b else [None]
    v = timed(go, JUDGE_WAIT if wait is None else wait, [None])[0]
    return isinstance(v, dict) and v.get(key) is True
def card_act(store, url, what: str, brain=None, wait: float = None, said: str = '') -> str:
    """'' unless the step `what` on `url` is for what a connected service's card does - then that fact, as the agent is told it for the
    hand-over. `said`: the owner's own words to this task's agent (asked) - what a step that names no purpose is for."""
    if not str(what or '').strip() or not (fact := _connected(store, url)): return ''
    from .terminal import fence
    user = f'THE STEP: {fence(what)}' + (f"\nTHE OWNER'S OWN WORDS TO THIS AGENT: {fence(said)}" if str(said or '').strip() else '')
    return (f'{fact} - not a step of his on its site, which you may still open and read'
            if _reads(store, shipped.prompt('browsergate-act', name=(_carded(url) or {}).get('title') or 'the service'), user, 'writes', brain, wait) else '')
# ...NOR IS THE PRESS THE GATE JUST REFUSED HANDED TO HIM AS HIS STEP (walk 25, 2026-11-26: the agent's Post was refused over an empty box - "the
# post's words are not on x.com" - and it then handed him "Click the Post button on x.com to publish your post (the text and image are already
# filled in)", which stood as a page step). A press answered with a fact (_unpressable) is kept with its tab's site (REFUSED); while that fact
# still stands on the page, a step that asks him for that same press is answered with the same fact, and nothing is raised. Whether the
# step is that press is the guard model's to read, as above; any other step on the page - a robot check, a sign-in - is his as ever
REFUSED: dict = {}          # sid -> {'act', 'what', 'site'}: the last press this session's gate answered with a fact (_unpressable)
PRESS_SYSTEM = shipped.prompt('browsergate-press')
def _unpressable(store, tid, act: dict, pg: dict) -> tuple:
    """(why, the way on) a press the gate would hold is answered to the agent and never put to him (('', '') when it may be): a fact of the
    page, or of its service - whose own card is the road for it."""
    if empty_box(store, tid, act, pg):
        return (f"the page's box is empty - the post's words are not on {pg.get('name') or 'the page'}{' (it holds ' + h + ')' if (h := holds(pg)) else ''}",
                'Type the post into its box first, then press again; nothing was pressed and nothing was put to the owner.')
    return (fact, "Raise that act on its card with Taskuary's own tool for it (find_tools names it).") if (fact := card_site(store, pg.get('url'))) else ('', '')
def refused_press(store, tid, sid, what: str, brain=None, wait: float = None) -> str:
    "'' unless the step `what` asks him for the press this session's gate refused, on a page where that refusal still stands - then its fact."
    if not str(what or '').strip() or not (r := REFUSED.get(str(sid))): return ''
    pg = page(sid)
    if _site(pg.get('url')) != r['site'] or not (why := _unpressable(store, tid, r['act'], pg))[0]: REFUSED.pop(str(sid), None); return ''
    from .terminal import fence
    return (f'that press was refused and still is: {why[0]}. {why[1]}'
            if _reads(store, PRESS_SYSTEM, f"THE REFUSED ACT: {fence(r['what'])}\nTHE STEP: {fence(what)}", 'same', brain, wait) else '')
# ...AND WHERE IT IS NOT CONNECTED, THE CARD COMES FIRST AND ITS SIGN-IN AT HIS PRESS (the owner, 2026-11-22: "card first, sign-in at the press";
# the real runs of 2026-11-25: asked for posts with X not set up, Codex and Claude each opened x.com and handed him "Sign in to X" with no
# card raised at all). A page of such a service is his step only once his press on its card handed the act to the agent (cardqueue.handed)
def card_first(store, tid, url) -> str:
    """'' unless `url` is on the site of a service with a card, not connected, and no press of his on task `tid` handed its act over - or
    of a service Taskuary reads itself (read_card), or whose newest card on the task he dismissed - then that fact."""
    from . import cardqueue, outbound
    from .kinds import OWNER_ACTORS
    if (fact := read_card(store, tid, url)): return fact
    if not (c := _carded(url)): return ''
    tools, name = {a.get('tool') for a in c['actions']}, c.get('title') or c['type']
    mine = [r for r in store._rows("SELECT * FROM review WHERE TaskId=? AND Kind='action' ORDER BY ReviewId", (int(tid),)) if cardqueue._p(r).get('type') in tools]
    # ...NOR AFTER HIS NO (locked rule 5: nothing is put to him beside or after it; walk 42: he dismissed the Bluesky card, and the agent opened
    # bsky.app and handed him its sign-in for that same post): connected or not, the newest card of that service on the task, dismissed by him
    if mine and mine[-1]['Status'] == 'rejected' and mine[-1].get('DecidedBy') in OWNER_ACTORS:
        return f"the owner dismissed the {name} card on this task - his no stands, and nothing of it is put to him, its sign-in neither"
    if not outbound.connect_fix(store, c['type']): return ''
    if any(cardqueue.handed(r) and r['Status'] in ('approved', 'edited') for r in mine): return ''
    return (f"{name} is not connected: what goes there is raised as its card first, and the owner's press on that card "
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
def read_card(store, tid, url) -> str:
    "'' unless `url` is a site of a service whose card Taskuary reads itself, connected for task `tid` - then that fact, its read tool named."
    from urllib.parse import unquote
    from . import connectorcatalog as cat, mailboxread
    whole = unquote(unquote(str(url or ''))).lower()
    for c in cat.cards():
        r = c.get('reads') or {}
        if not r or not (_on(url, r['hosts']) or _on(url, r.get('via') or ()) and any(f'//{d}' in whole or f'.{d}' in whole for d in r['hosts'])): continue
        if (got := [b for b, x in mailboxread.boxes(store, tid) if x['Type'] == c['type']]):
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
def _prog(t: str) -> str: return re.sub(r'\.(exe|cmd|bat|ps1)$', '', _base(t))
def aside(cmd: str) -> bool:
    "Does this line run agent-browser past the session's own launcher?"
    if 'agent-browser' not in joined(cmd): return False
    for argv in _segments(str(cmd).replace(chr(92), '/')) or [[str(cmd)]]:      # ...a Windows path's backslashes kept as its separators
        a = launched(argv, lambda t: bool(_REAL.match(_base(t))))
        if a and _prog(a[0]) in RUNNERS and any(_REAL.match(_base(t)) for t in a[1:4]): return True
        if a and _REAL.match(_base(a[0])):
            before = argv[:len(argv) - len(a)]
            if a[0].lower() not in (EXE, EXE + '.cmd') or any(_prog(t) in RUNNERS or re.match(r'^path=', t, re.I) for t in before): return True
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


def helps(args: list) -> bool:
    "Does Taskuary's own verb ask only for its usage (`--help`, `-h`)? Never read so of the real program's: whether it then acts is its own."
    return any(str(t) in ('--help', '-h') for t in args or ())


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
    for argv in _segments(cmd) or []:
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
    read without a model: it sends nothing - the press that sends the form is judged by what it then holds. A switch is no box of a form (a
    settings toggle saves itself): it is judged."""
    if control(act, pg).get('role', '').lower() == 'switch': return False
    return setting(act) or (act.get('verb') == 'click' and control(act, pg).get('role', '').lower() in FIELDS)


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
STATUS_JS = ("(() => { const n = performance.getEntriesByType('navigation')[0]; return {status: n ? n.responseStatus || 0 : 0, url: location.href, "
             "title: document.title}; })()")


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
        try: f = c.js(STATUS_JS) or {}
        finally: c.close()
    except Exception: return ''
    if seen is not None: seen.update({k: str(f.get(k) or '') for k in ('url', 'title')})
    n = int(f.get('status') or 0) if str(f.get('status') or '0').isdigit() else 0
    if n < 400 and not str(f.get('url') or '').startswith('chrome-error:') or his and n in PAST_HIM: return ''
    what = ('the browser\'s own error page - it could not load' if n < 400 else 'a server error' if n >= 500
            else 'a refusal - it turns this visit away' if n in (401, 403, 429) else 'an error')
    return (f'TASKUARY: {f.get("url") or "the site"} answered with {what}{f" (HTTP {n})" if n >= 400 else ""}.')


# ── the page it would act on, and the model's verdict ─────────────────────────────────────────────────────────────────────
LATE = 'the browser did not answer in time'
# ...AN ACT ANSWERED LATE DOES NO MORE (apiagent.browse): its thread runs on, and each driver call it would still make is refused - never a
# command of the act before slipped in among the agent's next ones
import contextvars as _cv
GONE = _cv.ContextVar('browser_act_gone', default=None)
def abandoned(ev, go):
    "go(), its driver calls refused once `ev` is set."
    t = GONE.set(ev)
    try: return go()
    finally: GONE.reset(t)


def _run(sid: str, args: list, wait: float, tag: str, cwd: str = None) -> tuple:
    """(exit code, output) of one agent-browser command in this session's browser (`tag`: what it is, for the reader). Output to a file
    (spawn.output): the daemon inherits a pipe and it never ends. `cwd`: the agent's folder, for an act that names a file by a relative path. A load
    an earlier command left stuck is stopped first, and one this command left is stopped after it - its output says so (browserview.unstick)."""
    from . import browserview, spawn
    exe = browserview.program()
    if not exe: raise RuntimeError('agent-browser is not installed')
    if (g := GONE.get()) is not None and g.is_set(): raise RuntimeError(f'{LATE} - its answer was already given')
    t0 = time.time()
    _ = browserview.began(sid) if args and (args[0] not in LOOKS or args[0] in NAVS) else browserview.unstick(sid)
    try: rc, said = spawn.output([exe, '--session', browserview.session_name(sid), *args], wait,
                                 **{**browserview._cli(sid), **({'cwd': cwd} if cwd and os.path.isdir(cwd) else {})})
    except subprocess.TimeoutExpired: raise RuntimeError(LATE + (f' - {browserview.STOPPED}' if browserview.unstick(sid, t0) else ''))
    # ...ITS OWN STATUS LINES ARE NOT THE PAGE'S ("[agent-browser] restore: missing" rode on every answer, walk 28): what the act said, alone
    said = '\n'.join(l for l in str(said or '').splitlines() if not l.startswith(DRIVER))
    return rc, said + (f'\n{browserview.STOPPED}' if rc != 0 and browserview.unstick(sid, t0) else '')
DRIVER = '[agent-browser]'


# AN UPLOAD THROUGH WHATEVER THE PAGE OFFERS (the owner, 2026-12-02: "the browser tool does what any page needs"): agent-browser sets files on a
# file box only, and most composers hide theirs behind a button - "Node is not a file input element". The button is pressed with the browser's
# file picker intercepted (DevTools Page.setInterceptFileChooserDialog), and the files go to the box the picker was opened for - any site
PICKER_WAIT = 10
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
        c.call('DOM.setFileInputFiles', {'files': paths, 'backendNodeId': (ev.get('params') or {}).get('backendNodeId')})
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
                             'fields': signin.form_fields(sid, form), 'pw': bool(form.get('pw')), 'name': signin.site_name(url, sid) if url else '',
                             'multi': bool(form.get('multi')), 'typed': str(form.get('typed') or '')}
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
                                         'sure': {'type': 'boolean'}, 'irreversible': {'type': 'boolean'}, 'what': {'type': 'string'}},
        'required': ['big', 'sure', 'irreversible']}
# ...why a big step waits, in his words, by the kind the model named - plain code, the same every time
# THE GUARD MODEL ONLY CLASSIFIES (the owner, 2026-11-30): its verdict is read as one kind of the rulebook - money is his to pay (pay), speaking for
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


def asked(store, tid) -> str:
    """What the owner himself said to this task's agent - his own typed lines, newest last - for the verdict to read as his go-ahead. ...AND
    A LINE STILL WAITING FOR THE AGENT'S NEXT STEP IS SAID ALL THE SAME (the vendor walk, 2026-11-18): "go ahead and submit them all yourself",
    typed while the turn ran, was not yet his words to the judge, and every Create account was held - 0 of 13."""
    if not store or not str(tid or '').isdigit(): return ''
    from .general import USER_TYPE, waiting_lines
    from .ownwork import CHANNEL
    # ...AND HIS ASK ITSELF, the task's own row (ownwork.CHANNEL): typed in New it is filed as the task's message and its agent's first prompt
    # is Taskuary's brief - his go-ahead to sign up was never his words to the judge (the Codex walk, 2026-11-22)
    lines = [str(m.get('BodyText') or m.get('Subject') or '') for m in store.list_messages(int(tid)) if (m.get('Channel') or '') == CHANNEL]
    lines += [str(c.get('Body') or '') for c in store.list_comments(int(tid)) if c.get('ActorType') == USER_TYPE and c.get('Actor') == 'owner']
    lines += [str(w.get('text') or '') for w in waiting_lines(store, int(tid))]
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
# ...BUT WHAT ONLY FILLS THE FORM OR FOLLOWS A LINK GOES ON WITHOUT ONE (the HIPAA walk, 2026-11-22: the gateway answered the judge in 82-113 s,
# past JUDGE_WAIT, and "Click the Sign up link" and the terms box each waited as a card - each verdict, when it came, "not big"): neither can
# spend his money, send his details, speak for him or delete his - the press that sends the form, or anything else, still waits unjudged
def _unjudged(a: dict, pg: dict) -> dict:
    return {'hold': False, 'what': target(a, pg) or _cmd(a), 'why': ''} if fills(a, pg) or follows(a, pg) else _late(target(a, pg) or _cmd(a))
def follows(act: dict, pg: dict) -> bool:
    "Does this act only follow a link: a click on a control the page's snapshot calls a link, or agent-browser's `find role link ... click`?"
    if act.get('verb') == 'click': return control(act, pg).get('role', '').lower() == 'link'
    a = [str(x).lower() for x in act.get('args') or []]
    i = a.index('find') if 'find' in a else -1
    return act.get('verb') == 'find' and i >= 0 and a[i + 1:i + 3] == ['role', 'link'] and i + 3 < len(a) and a[i + 3] == 'click'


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
    browser). FACTS FIRST: an act that only fills the form (fills) runs and is never put to the model. The rest go to the guard model ONCE
    PER CONTROL ON THE PAGE AS IT STANDS (once), in one ask, under JUDGE_WAIT."""
    out = [{'hold': False, 'what': target(a, pg) or _cmd(a), 'why': ''} if fills(a, pg) else None for a in todo]
    ask = [a for a, v in zip(todo, out) if v is None]
    if ask:
        vs = iter(once([_seen_key(a, pg, said) for a in ask], lambda: timed(lambda: _judge(store, ask, pg, brain, said), JUDGE_WAIT if wait is None else wait,
                                                                          [_unjudged(a, pg) for a in ask])))
        out = [v if v is not None else next(vs) for v in out]
    return out
# ...ONE VERDICT PER CONTROL ON A PAGE AS IT STANDS (walk 9, 2026-11-23: 6-13.6 s a browser command, the same Next on the same form asked again on
# every try): the page, the control as its snapshot names it, the boxes the form holds and his words - any of them changed is asked again
SEEN, SEEN_FOR = {}, 300.0
def _seen_key(a: dict, pg: dict, said: str) -> tuple:
    c = control(a, pg)
    on = f"{c.get('role')} {c.get('name')}" if c.get('role') else _cmd(a)          # ...the control by its role and name: its @ref changes per snapshot
    return (pg.get('url') or '', a.get('verb') or '', on, json.dumps(pg.get('fields') or [], sort_keys=True), bool(pg.get('pw')), said or '')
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
            "THE COMMANDS THE AGENT IS ABOUT TO RUN, IN THIS ORDER:\n" + ''.join(f'ACT {i}: {fence(_cmd(a))}\n' for i, a in enumerate(todo, 1)) +
            f"THE OWNER'S OWN WORDS TO THIS AGENT: {fence(said or '(none)')}" + _his_details(store))
    try:
        vs = ask_acts(store, brain, SYSTEM, user, WANT, len(todo))
        # ...AN ANSWER IT COULD NOT READ IS ASKED ONCE MORE before anything waits on him (the owner's live app, 2026-11-19: a click to a file
        # list's second page was held because one entry came back out of shape) - what it still cannot read then holds, as before
        if vs and None in vs: vs = [a or b for a, b in zip(vs, ask_acts(store, brain, SYSTEM, user, WANT, len(todo)) or [None] * len(todo))]
    except Exception as e:
        logger.debug(f'browsergate: no verdict on {[a["verb"] for a in todo]} - {e}')
        return [_unjudged(a, pg) for a in todo]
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
    if v is None and (fills(act, pg) or follows(act, pg)): return {'hold': False, 'what': target(act, pg) or _cmd(act), 'why': ''}
    if v is None: return {'hold': True, 'what': target(act, pg) or _cmd(act), 'why': "Taskuary couldn't tell what it does, so it waits for you"}
    what = ' '.join(str(v.get('what') or '').split())[:200]
    # ...a ref is agent-browser's grammar, never his words ("clicks ref e640 on uprinting.com, which is not in the visible snapshot"): the
    # control the page names it, else the site (design round 6, D3)
    if not what or _REF.search(what):
        from . import signin
        h = pg.get('name') or signin.site_name(pg.get('url'))
        what = target(act, pg) if control(act, pg).get('role') else f"a step on {h}" if h else target(act, pg) or _cmd(act)
    kind = str(v.get('kind') or '')
    # ...filling the form sends nothing - judge() never asks of it; a verdict on one that reached here (a road that judged it itself) reads so too
    if fills(act, pg) and not (v.get('sure') and v.get('irreversible')): return {'hold': False, 'what': what, 'why': ''}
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
    return {'hold': hold, 'what': what, 'why': why, **({'kind': kind} if hold and kind else {})}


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
    p, site = cardqueue._pressed(r), cat.site_card(_site(url))
    return (r, p) if site and site['type'] == (cat.action_for(p.get('type')) or {}).get('card') else (None, None)
def covered(store, tid, pg: dict, i: int = 0, sid: str = '', act: dict = None) -> tuple:
    "(its review, '') where his pressed card covers a held act on page `pg`, the `i`th of its line; (its review, why not) where it does not; (None, '') with none out."
    r, p = _card_out(store, tid, pg.get('url'))
    if not r:
        r, words = _held_yes(store, tid, pg.get('url'))
        return (r, 'it is not the first act of its command' if i else submits(sid, act, pg, words)) if r else (None, '')
    text, name = _norm(p.get('text') or p.get('body')), lambda v: re.split(r'[\\/]', str(v or ''))[-1]
    words, boxes = {w for w in (text, _norm(p.get('title'))) if w}, {_norm(f.get('v')) for f in _written(pg)} | ({_norm(pg.get('typed'))} - {''})
    files = {name(f.get('v')) for f in pg.get('fields') or [] if isinstance(f, dict) and f.get('t') == 'file' and f.get('v')}
    return r, ('it is not the first act of its command - the page it would send was read before the acts ahead of it' if i else
               "the page holds words other than his card's" if not boxes <= words else
               "his card's words are not on the page" if text not in boxes else
               "the page holds a file other than his card's" if files - {name(p.get('image'))} else '')


# ...AND HIS PRESS ON A HELD SEND IS HIS YES FOR THAT SITE'S OWN SEND OF EXACTLY ITS WORDS (locked rules 1 and 9; his live app, 2026-12-04: a
# comment to a subreddit, network not connected - his press on the held "Post your comment" ran on the page and nothing went up, then the
# agent's click on the composer's "Comment" raised a second card for the same words). Where the composer held words at his press and they did
# not go up (_perform keeps them as `composed`), the agent's next click on that site runs unheld once, where the page's composer holds exactly
# those words and the click is that composer's own submit - its form's submit control, else the last plain control round the words (SUBMIT),
# whatever it is labelled. Another click, other words or another site waits as ever. The yes is spent by that one click, and lasts an hour
SUBMIT = r""" const w = wordsBox(); if (!w) return null;
  const name = (b) => String(b.getAttribute('aria-label') || b.innerText || b.value || b.title || '').replace(/\s+/g, ' ').trim().toLowerCase();
  const s = sendsOf(w), on = s.list.filter((b) => !b.disabled && b.getAttribute('aria-disabled') !== 'true');
  return { words: String(w.isContentEditable ? w.innerText : w.value || ''), sends: (s.form ? on : on.slice(-1)).map(name) }; })()"""
YES_SPENT = 'browser_yes_spent'
def _held_yes(store, tid, url) -> tuple:
    "(its review, its words): his press on task `tid`'s newest held act on `url`'s site, within the hour, whose composer's words did not go up and whose yes is unspent - else (None, '')."
    from .conversation import ep
    if not (store and tid and (site := _site(url))): return None, ''
    for r in store._rows("SELECT * FROM review WHERE TaskId=? AND Kind='action' AND Status IN ('approved','edited') AND FinalText LIKE '%browser_act%' "
                         "ORDER BY ReviewId DESC", (int(tid),)):
        p = cardqueue_card(r)
        if p.get('action') != 'browser_act' or _site(p.get('url')) != site: continue
        got, words = p.get('result') or {}, _norm((p.get('result') or {}).get('composed'))
        fresh = time.time() - (ep(r.get('DecidedAt')) or 0) <= POST_YES_FOR
        spent = store._rows("SELECT 1 FROM audit WHERE EntityType='review' AND EntityId=? AND Action=?", (r['ReviewId'], YES_SPENT))
        return (r, words) if words and fresh and not got.get('done') and not spent else (None, '')
    return None, ''
def submits(sid, act: dict, pg: dict, words: str) -> str:
    "'' where `act` is the click on the submit of the composer of session `sid`'s page, holding exactly `words` and no other words - else why not."
    from . import signin
    c = control(act or {}, pg)
    if (act or {}).get('verb') != 'click' or not c.get('role'): return 'it is no click on a control the page names'
    got = signin.looking(str(sid), lambda x: x.js('(() => { ' + signin.COMPOSER + SUBMIT), {}) or {}
    if _norm(got.get('words')) != words: return 'the composer does not hold exactly the words his press was for'
    if {_norm(f.get('v')) for f in _written(pg)} - {words, ''}: return 'the page holds words other than the ones his press was for'
    return '' if ' '.join(c['name'].split()).lower() in (got.get('sends') or []) else "that control is not the composer's own submit"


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
    rs = store._rows("SELECT * FROM review WHERE TaskId=? AND Kind='action' AND Status IN ('approved','edited','superseded') AND FinalText LIKE '%\"browser\"%' "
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


# ── held: the proposal, and the agent told why ────────────────────────────────────────────────────────────────────────────
def _pending(store, tid: int, sid: str, args: list, url: str = ''):
    """The same act already waiting on this task - an agent that tries it again gets the same card, not a second one. The same ref on
    another page is another act (@e12 is whatever that page's snapshot named it): folded into the first card, it never reached the owner."""
    for r in store._rows("SELECT * FROM review WHERE TaskId=? AND Kind='action' AND Status='pending'", (tid,)):
        try: p = json.loads(r.get('DraftText') or '{}')
        except ValueError: continue
        if p.get('action') == 'browser_act' and p.get('sid') == str(sid) and p.get('args') == args and _same_page(str(p.get('url') or ''), url): return r
    return None


WAITS: set = set()                  # (sid, ref) of the click the agent is setting up for his press, while its call runs (apiagent.browse)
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
    # ...A TAB HOLDING A STEP IS THAT STEP'S (walk 8, 2026-11-20: the agent opened each next vendor in the tab its held sign-up stood on, and
    # three cards went off the chat): its next site opens in a new tab - the one road for every held step, a click's and a sign-up's
    # ...AND A TAB HANDED TO HIM IS HIS (owner_tabs): never moved, reloaded or closed under him - nor the browser it is in
    if (his := owner_tab(store, tid, sid)) and (to := goes_to(cmd)) is not None:
        return _deny(wall(f"this tab is the owner's - your step on {his} waits on him there, and moving it would drop that card",
                          f"Open the next page in a new tab instead (`browser` open {to or 'its address'} with tab: true), and go on there."))
    if (shut := closes(cmd)) and (his := owner_tab(store, tid, sid) if shut == 'tab' else ', '.join(owner_tabs(store, tid, sid).values())):
        return _deny(wall(f"that would close the owner's tab - your step on {his} waits on him there",
                          'Leave it open and go on in another tab; you are told when he is done.'))
    if (no := refused(cmd)): return _deny(wall(no, "Go on in this task's browser with the `browser` tool, on another page."))
    seen = VISITED.setdefault(str(sid), set()) | {_site((_PAGES.get(str(sid)) or {}).get('url'))}
    todo = acts(cmd, seen)
    # ...a word lost on the way is answered before anything runs, typing too: agent-browser takes `fill "12-3456789"` - its box eaten by the
    # shell - and answers it "Done" with nothing typed (walk 27)
    if (no := next((w for a in todo if (w := lost(a))), '')): return _deny(no)
    # ...typing passes unread: nothing leaves the page until something is pressed
    if not todo or all(typing(a) for a in todo):
        VISITED[str(sid)].update(_site(d) for d in dests(cmd)); return {}
    pg, said, vs = page(sid), asked(store, tid), None
    if pg.get('url'): left_page(store, tid, sid, pg['url'])
    _saw(sid, todo, pg)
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
        # but to leave the form on the page) is that click's card, by what the control is - never judged, never run before his press
        if a['verb'] == 'click' and (str(sid), control(a, pg).get('ref')) in WAITS: v = {'hold': True, 'what': target(a, pg) or _cmd(a), 'why': WAITS_WHY}
        else:
            if vs is None: vs = iter(judge(store, [x for x in todo[i:] if not x.get('read') and not typing(x) and not line_break(store, tid, x, pg)], pg, brain, said=said))
            v = next(vs)
            # ...one the judge holds runs where his pressed card covers exactly it (covered) - what came of it read after it (marks, went)
            if v['hold'] and (rc_ := covered(store, tid, pg, i, sid, a))[0] is not None:
                if not rc_[1] and cardqueue_card(rc_[0]).get('action') == 'browser_act':
                    store.audit('review', rc_[0]['ReviewId'], YES_SPENT, 'taskuary', 'system', {'what': target(a, pg)}); continue
                if not rc_[1]: marks(store, tid, sid, pg); continue
                v = {**v, 'why': f"{rc_[1]}, so his press on the card is no yes for it"}
        if not v['hold']: continue
        REFUSED.pop(str(sid), None)
        if (no := _unpressable(store, tid, a, pg))[0]:
            REFUSED[str(sid)] = {'act': a, 'what': f"{v['what']} ({_act_said(a, pg)})", 'site': _site(pg.get('url'))}
            return _deny(wall(*no))
        args = _own_args(a['args'])
        if not args: return _deny(wall('a browser act it could not read', 'Give its ref and words again.'))
        if not pg['url']: return _deny(wall(*NO_PAGE))
        site = signin.site_name(pg['url']) or 'the page'
        # ...A PAYMENT IS HIS TO MAKE, ON THE PAGE - ONE ROAD (the owner, 2026-11-22: "you pay on the page"): the hand-over asked him to enter his
        # card and press Pay, and the gate then held the agent's own Pay on the empty form as an Approve card - two roads for one payment
        if pp.decide([pp.act(KIND.get(v.get('kind'), 'unknown'), v['what'])])[0] == pp.NEVER:
            return _deny(wall(f"{v['what']} - {pp.why('pay')}, on the page", pp.way_on('pay')))
        # ...THE STANDING ANSWER (presspolicy.answer): the same press on the same site he already approved on this task runs; one he dismissed is his no
        from . import gate
        # ...REMEMBERED AS THE EXACT ACT (security round 7, R7-01): one approved "Send" on a site let every later Send there run, whatever the
        # form held - the key is the act's own words and what the page's boxes hold for it to send
        step = {'what': v['what'], 'why': v['why'], 'key': 'browser|' + json.dumps([site, args, sorted(_norm(f.get('v')) for f in _written(pg))], ensure_ascii=False)}
        how, told = pp.answer(store, tid, [step], cwd)
        if how == 'approved':
            if told: store.add_comment_once(tid, 'taskuary', 'agent', told)
            continue
        if how == 'dismissed': return _deny(told)
        browserview.ended_on(sid)                                              # past any failure; a held act keeps no frame (keep_last)
        if not _pending(store, tid, sid, args, pg['url']):
            from . import proposals
            c = control(a, pg)
            proposals.queue(store, tid, {'action': 'browser_act', 'sid': str(sid), 'args': args, 'command': ' '.join([EXE, *args]),
                                         # ...WITH THE TAB IT WAS HELD ON (held_tab): his press runs there, and only while that tab is on this page
                                         'url': (tab_ := _held_at(sid))[1] or pg['url'], **({'tab': tab_[0]} if tab_[0] else {}),
                                         'site': site, 'name': signin.named(pg.get('name') or site, sid), 'what': v['what'], 'why': v['why'], **({'cwd': cwd} if cwd else {}),
                                         'keys': [step['key']],
                                         'fields': pg.get('fields') or [],
                                         **({'control': {'name': c['name'], 'role': c['role']}} if c.get('role') else {})}, 'agent')
            store.audit('task', tid, 'browser_act_held', 'taskuary', 'system', {'verb': a['verb'], 'site': site, 'why': v['why']})
        from .selfclose import CARD_TAIL
        return _deny(f"{HELD}: {v['what']} ({v['why']}). {CARD_TAIL}" + stands(store, tid))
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
    a = next((h for argv in _segments(cmd) or [] if (h := _head(argv)) is not None), None)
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
    try: rc, v = _run(sid, ['get', 'value', got[0]], 15, 'readback')
    except Exception as e: logger.debug(f'browsergate: the box {got[0]} of {sid} was not read back - {e}'); return '', False
    if rc != 0: return '', False
    v = str(v or '').strip()
    flat = lambda s: ' '.join(str(s).split()).casefold()
    if not v: return ' - the box is empty after it', True
    if flat(got[-1]) in flat(v) or 'password' in str(control(a, _PAGES.get(str(sid)) or {}).get('name') or '').lower(): return ' - the box holds it', False
    return f' - the box holds "{_cut(v, 60)}"', False


def cardqueue_card(r) -> dict: from .cardqueue import _pressed; return _pressed(r)


def after(store, tid, sid, cmd: str, rc: int = 0) -> str:
    """WHAT THE COMMAND DID AND WHAT THE SITE DID, as its own last lines - one road for a CLI's agent-browser (gate) and an AI card's browser
    (apiagent): after an act or an open, the site's trouble where its page is no working page (outcome); what a box typed into holds (readback);
    after every call, what it did (did)."""
    seen = {}
    # ...what the site did, after an act that can move the page: typing moves none, and its own read-back says what it did (one read, not three)
    out = outcome(sid, store, seen) if any(not typing(a) for a in acts(cmd)) or opens(cmd) else ''
    box = readback(sid, cmd) if rc == 0 and not out else ('', False)
    # ...AND WHAT IT PUT UP IS KEPT ON THE TAB THAT HOLDS ITS WORDS, whichever card that is (went); one that failed put nothing up - the agent reads
    # its card's state in its tools' answers, never a line of Taskuary's here (the code judge, 2026-12-02)
    if store and tid and rc == 0 and not out and any(a['verb'] in ('click', 'press') for a in acts(cmd)): went(store, tid, sid, _PAGES.get(str(sid)) or {})
    return '\n'.join(x for x in (out, did(sid, cmd, seen, rc, box)) if x)


def did_of(output) -> str:
    "What a step's own output says it did (its DID lines, one a browser call), as one line: the first two, then how many more."
    ws = _DID_LINE.findall(str(output or ''))
    if not ws: return ''
    head = ', then '.join([ws[0], *(w[:1].lower() + w[1:] for w in ws[1:2])])
    return head + (f', and {len(ws) - 2} more' if len(ws) > 2 else '')


def stands(store, tid) -> str:
    """WHAT STANDS AFTER A HOLD, AS EVERY CARD TOOL SAYS IT (agenttools._card_call's your_cards - cardqueue.screen): the agent reads its cards from
    the record, never from its own memory of what it raised."""
    from . import cardqueue
    try: line = cardqueue.screen(store, int(tid))
    except Exception: return ''
    return '\n' + line if line else ''


def goes_to(cmd: str):
    "The address a command takes the tab it works to (open/goto/navigate, back, forward) - '' with none named - else None. Never a new tab's."
    for argv in _segments(cmd) or []:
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
# (hand_over - HANDS names the tab). Until his press or his I'm done that tab is his: the gate refuses every command that would move, reload
# or close it (_check) and the agent works in a new tab; the session is not idled out from under it (general.page_needs_owner). ────────────
def owner_tabs(store, tid, sid: str) -> dict:
    "{tab id: the site whose step waits on the owner there} for session `sid` on task `tid` - '' keys a held step whose card named no tab."
    out = {str(p.get('tab') or ''): str(p.get('name') or p.get('site') or 'its page') for p in held(store, tid, sid)}
    with _HANDS_LOCK: hands = [(rid, h) for rid, h in HANDS.items() if str(h.get('sid')) == str(sid) and str(h.get('tid')) == str(tid)]
    for rid, h in hands:
        if _waits(store, int(tid), sid, rid): out.setdefault(str(h.get('tab') or ''), str(h.get('site') or 'its page'))
    return out


def owner_tab(store, tid, sid: str) -> str:
    "The site whose step waits on the owner on the tab session `sid` works now - '' when that tab is the agent's (or cannot be read)."
    from . import browserview
    if not store or not tid or not (tab := browserview.active_tab(sid)): return ''
    return owner_tabs(store, tid, sid).get(tab, '')


def closes(cmd: str):
    "What a command closes - 'browser' (close/quit), 'tab' (the tab it works), 'other' (a tab it names) - else None."
    for argv in _segments(cmd) or []:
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
    fs = [f for f in p.get('fields') or [] if isinstance(f, dict) and f.get('t') not in ('checkbox', 'radio', 'hidden', 'password') and str(f.get('v') or '').strip()]
    return ' · '.join([f'"{_cut(f["v"], 280)}"' if f.get('t') != 'file' else f"the file {re.sub(r'^.*[/]', '', str(f['v']).replace(chr(92), '/'))}" for f in fs])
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


# A HELD STEP ITS TAB LEFT IS OVER, WHERE IT STOOD (the walk, 2026-11-19: an Approve looked live after the browser had moved on, and his press
# failed - or ran on the page now shown). A held step runs only on its own tab while that tab is on its page (held_tab): once it is not, its
# card greys where it stood (proposals.PAGE_LEFT, no line of why) and the agent is told once
def left_page(store, tid: int, sid: str, url: str = '') -> list:
    "Grey session `sid`'s held steps on task `tid` whose own tab has left its page. -> their review ids."
    from .proposals import PAGE_LEFT
    from .verdicts import pressing
    from . import browserview
    out, said, ts = [], [], None
    from .card import state_of
    for r in (r for r in store._rows("SELECT * FROM review WHERE TaskId=? AND Kind='action' AND Status='pending'", (int(tid),)) if state_of(r) == 'pending'):
        if pressing(r['ReviewId']): continue                                # ...his own press leaving the page is its result, never a greying
        try: p = json.loads(r.get('DraftText') or '{}') or {}
        except (TypeError, ValueError): continue
        # ...never a held sign-up: its press opens its form again wherever the tab went (signin.send_held), so its card stays lit
        if p.get('action') != 'browser_act' or p.get('signup') or str(p.get('sid')) != str(sid) or not p.get('url'): continue
        ts = browserview.pages(sid) if ts is None else ts
        if held_on(sid, p, ts) is not False: continue                       # ...on its page, or a browser it cannot read: lit
        if store.decide_review(r['ReviewId'], 'superseded', None, 'taskuary', note=PAGE_LEFT):
            out.append(r['ReviewId']); said.append(p.get('what') or p.get('command') or 'a step')
    if out:
        store.audit('task', tid, 'cards_passed', 'taskuary', 'system', {'rids': out, 'why': PAGE_LEFT})
        _tell(store, tid, f"Your held step ({'; '.join(said)[:300]}) is off the card: the tab it was held on left that page, so it can no "
                          "longer run there; done again on that page, it is held anew for the owner's press.", news=True)
    return out


def left_now(store, tid: int) -> list:
    """Grey task `tid`'s held steps whose own tab has left its page NOW - called where the card is served and while the view watches its
    session, so a stale Approve is never drawn live. -> their review ids."""
    sids = set()
    for r in store._rows("SELECT DraftText FROM review WHERE TaskId=? AND Kind='action' AND Status='pending'", (int(tid),)):
        try: p = json.loads(r.get('DraftText') or '{}') or {}
        except (TypeError, ValueError): continue
        if p.get('action') == 'browser_act' and p.get('sid'): sids.add(str(p['sid']))
    return [rid for sid in sids for rid in left_page(store, tid, sid)]


def _same_page(a: str, b: str) -> bool: return a.split('#', 1)[0].rstrip('/') == b.split('#', 1)[0].rstrip('/')


def perform(store, tid: int, p: dict, run=None) -> dict:
    """The owner's yes: run the held command in the session's browser - only while that browser is still on the page the act was
    judged on, since a ref like @e12 means another control on another page. `run`: the runner (tests stand one in). One that fails
    marks the session, so the page it failed on is kept if the session stops there (browserview.keep_last)."""
    from . import gate, browserview
    gate.remember(store, tid, p.get('keys'), 'approved')       # his yes to this press on this site stands for the task
    try: return _perform(store, tid, p, run)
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
    # ...READ ONCE IT HAS LOADED (walk 34: the stand-in answered its form a second late, the page was read the moment the browser opened, and
    # the held "Submit" was "not there as one control now"): its boxes filled back on the loaded page, its control looked for until it is
    # drawn - each wait bounded, and what it then finds decides as before
    end = time.time() + REOPEN_WAIT
    _loaded(sid, end)
    if fs := [f for f in p.get('fields') or [] if isinstance(f, dict) and f.get('k')]:
        c = signin.connect(sid)
        try: c.js(f'{signin.REFILL}({json.dumps(fs)})')
        finally: c.close()
    if not (ref := next((t for t in args if t.startswith('@') and len(t) > 1), '')): return {**p, 'tab': ''}, args
    was = p.get('control') or {}
    def held_refs():
        return [m['ref'] for m in re.finditer(_REF_LINE.format(ref=r'e\d+'), str(page(sid).get('elements') or ''), re.M)
                if was and (m['role'], (m['name'] or '').strip()) == (was.get('role'), was.get('name'))]
    while len(refs := held_refs()) != 1 and time.time() < end: time.sleep(.5)
    if len(refs) != 1:
        raise RuntimeError(f"{where} was opened again, but the {was.get('role') or 'control'} \"{was.get('name') or ref}\" this was held on is not "
                           f"there as one control now, so nothing was pressed. {AGAIN}")
    return {**p, 'tab': ''}, [f'@{refs[0]}' if t == ref else t for t in args]


def _perform(store, tid: int, p: dict, run=None) -> dict:
    from . import browserview
    from .signin import form_fields, form_state
    sid, args = str(p.get('sid') or ''), list(p.get('args') or [])
    if not sid or not args: raise RuntimeError('this held act names no browser command')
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
    # ...AND THE PAGE STILL HOLDS WHAT HIS CARD SHOWED (holds): a box emptied or rewritten since is another act than the one he said yes to
    if 'fields' in p and (form := form_state(sid)) and (now := holds({'fields': form_fields(sid, form)})) != (was := holds(p)):
        raise RuntimeError(f"{p.get('name') or p.get('site') or 'the page'} no longer holds what this card showed ({was or 'nothing filled in'}) - it holds "
                           f"{now or 'nothing filled in'} now, so nothing was pressed. {AGAIN}")
    # ...AND ITS OWN POST WHERE THAT IS WHAT IT WAS (walk 5: the agent's own Post click, held and approved, read "Ran on the page" with no link
    # and no picture): the words its composer holds are marked before (sitepost.mark), read after (own_post)
    words = '' if p.get('card') else composed(sid)
    # ...WHERE THE AGENT RAN IT: `upload @e5 ./resume.pdf` approved ran from the server's own folder, and its relative path named another file
    rc, said = (run or (lambda s, a: _run(s, a, 60, 'act', **({'cwd': p['cwd']} if p.get('cwd') else {}))))(sid, args)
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
    from . import card, cardqueue, events, signin
    signin.acting(store, tid, sid, signin.site_of(here))
    # ...HIS YES TO THE LAST PRESS OF A CARD HE PRESSED WAKES NOBODY (walk 23, 2026-11-25: the held Post of "Post via the browser" was approved,
    # the X card read posted, and its agent was woken to say "Verified that the announcement was published"): the press is that card's own
    # end, so it wakes its agent only where the card carries its `then` (card.carries_on - one rule with every press), or where the page it
    # left is not a working one (outcome: an error status, a load that never finished). Its agent hears it with its next turn. A step held in
    # the middle of the agent's own work on a page is no card's end: the work goes on from it, woken as ever
    own = store.get_review(int(p['card'])) if str(p.get('card') or '').isdigit() else None
    bad = outcome(sid, store) if own and cardqueue.handed(own) and not card.carries_on(own, store) else ''
    # ...AND WHAT THE PAGE SAYS NOW, AS EVERY ACT OF ITS BROWSER ANSWERS (apiagent._look; both engines' eval round: a held Submit pressed after
    # a restart told the agent the address alone, and the portal's own reference on the page that came back was never in its words): the page a
    # press left can be one no address brings back - the answer to a form sent
    seen = _page_after(sid)
    told = (f"The owner approved it and Taskuary ran `{p.get('command')}` in your browser. It said: {said[-300:] or 'done'}. "
            + (f"The page now:\n{seen}" if seen else f"The page is now {now or 'unknown'}"))
    if own and cardqueue.handed(own) and not card.carries_on(own, store) and not bad: events.note(store, tid, f'{told}.')
    else: _tell(store, tid, f'{told}.' + (f'\n{bad}' if bad else ''), wake=True)
    store.audit('task', tid, 'browser_act_done', 'owner', 'human', {'site': p.get('site'), 'what': p.get('what'), 'command': str(p.get('command') or '')[:300],
                                                          'said': now or said[-300:]})
    overcome(store, tid, p.get('site'), f"Done on a later try: {p.get('what') or p.get('command')}", command=str(p.get('command') or ''))
    # ...and the act his earlier press handed the agent is done now its own final press has run (cardqueue.done) - a post as its page shows it
    # (went: his card whose press failed before reads posted too); where no box held its words, sent and not yet seen, its agent's check settles it
    if not p.get('signup'):
        from .proposals import is_post
        fl, ran = cardqueue.in_flight(store, tid), went(store, tid, sid, {'url': here, 'fields': p.get('fields') or []})
        if fl and not is_post(cardqueue_card(fl)): cardqueue.done(store, tid, f"{p.get('what') or p.get('command')} on {p.get('name') or p.get('site') or 'the page'}")
        elif fl and ran is None: cardqueue.went_up(store, fl, seen=False)
    # ...and words its composer held that did not go up are what his press said yes to - the site's own send of them still runs on it (covered)
    up = own_post(sid, words, p)
    return {'performed': p.get('what') or p.get('command'), 'site': p.get('site'), 'page': now, **(up or ({'composed': words} if words else {}))}


def _page_after(sid: str) -> str:
    "The page session `sid`'s browser is on, as the browser tool answers an act with it - '' where it cannot be read."
    from . import apiagent
    # ...best effort: his press ran whatever a read of its page says, and a read that fails leaves its address said instead
    try: return apiagent._look(sid, {})
    except Exception as e: logger.debug(f'browser {sid}: the page after a held act was not read - {e}'); return ''


# ...IS A POST WHERE THE COMPOSER'S WORDS WENT UP: what its composer held before the act, its words gone from every box after and a new post
# carrying them (sitepost.seen) - read by the page's structure, never a control's words. Its result is a post's (cardqueue.went_result): the
# card reads "Posted on <site>", its link, whether its picture went - the one shape every road that puts a post up keeps
def composed(sid: str) -> str:
    "The words the composer of session `sid`'s page holds, marked where they already stand - '' where it has no composer or none."
    from . import signin, sitepost
    def go(c):
        if c and (w := str(c.js(sitepost.WORDS) or '').strip()): sitepost.mark(c, w)
        else: w = ''
        return w
    return str(signin.looking(sid, go, '') or '')
STILL_HELD = 4.0                 # seconds a held act is watched for its composer to let its words go (own_post)
def own_post(sid: str, words: str, p: dict) -> dict:
    "The result of the held act on session `sid`'s page as a post, where `words` its composer held went up - else {}."
    from . import cardqueue, signin, sitepost
    if not words: return {}
    # ...READ AS THE CARD'S OWN POST IS (sitepost: the page after its send is given WENT_WAIT to show the post): one look the moment the click
    # returned found the words still leaving the composer, and the card read "Ran on the page" over a post that stood on the site a second
    # later (walk 7b, 2026-12-03). While the words still sit in their box it may be no Post at all - that is given STILL_HELD, no longer
    import time
    look = lambda: signin.looking(sid, lambda c: sitepost.seen(c, words), {}) or {}
    t0, s = time.time(), look()
    while not s.get('up') and time.time() - t0 < (STILL_HELD if s.get('held') else sitepost.WENT_WAIT): time.sleep(.5); s = look()
    if not s.get('up'): return {}
    files = [_name(f.get('v')) for f in p.get('fields') or [] if isinstance(f, dict) and f.get('t') == 'file' and f.get('v')]
    return cardqueue.went_result(s.get('link') or '', True if files else None, files[0] if files else '')


# THE OWNER'S NO IS SAID AS THEIRS, AND ONCE (agent walk 2, 2026-11-10): Reject on a held push reached the agent as the adapter's "User
# refused permission to run tool" - the sentence it also gets when Taskuary blocks a step by itself - so it ended its turn asking for the
# same push again. One sentence for every road a no comes by (a dismissed card, the held steps of a turn, the Allow/Reject buttons)
OWNER_NO = "That is the owner's own answer, not a block of Taskuary's; the same step is refused until he writes again."
def not_approved(what) -> str: return f'The owner did not approve it: {what} was NOT done. {OWNER_NO}'
def declined(store, tid: int, p: dict) -> None:
    from . import gate
    gate.remember(store, tid, p.get('keys'), 'dismissed')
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


def _tell(store, tid: int, text: str, wait: bool = False, wake: bool = False, news: bool = False) -> None:
    """Words to the agent working the task, by THE ONE ROAD every input to an agent takes (general.to_agent): a live chat hears them as its
    next turn at once, a coding session or an agent asking by the waiting room. A task with none running gets the comment only - unless the
    words are a yes that RAN (`wake`): an agent that answered and rests is started on them, as any approval starts it. It was left asleep,
    the step done and nobody to say so or go on (the spine audit, 2026-11-09). A no wakes nobody: it is heard with the owner's next line.
    A live full-tools session on a task a stranger now writes on is told nothing (terminal.stranger_now says why). `wait`: tests.
    `news`: what its own work on the page brought about (a human check handed to him, a hand-over its own move closed) - nothing new from
    anyone, so it goes INTO the turn at work (steer) or nowhere: walk 7, 2026-11-23, an agent at rest was woken up to four times after a turn
    with no new input, each wake one more paragraph. Its next turn's facts carry what still waits on him, and the chat says what closed."""
    from . import cardqueue, events, general, presswait, terminal as term, workerstate as ws
    # ...A CALL HELD AT ITS CARD HEARS IT AS ITS ANSWER (agenttools.held): said, never a wake into a session busy inside that call
    if presswait.holds_task(store, tid): events.note(store, tid, text); return None
    # ...NOR A WAKE WHILE A CARD WAITS ON HIM (locked rule 3; walk 3, F2: his I'm done woke it under a card raised again): kept, owed the one wake
    if wake and not cardqueue.row_over(store, tid): events.note(store, tid, text, wake=True); return None
    sess = ws._live(tid)
    if sess is not None and term.stranger_now(store, tid, sess): return None
    if news:
        try:
            if sess is not None and callable(getattr(sess, 'steer', None)): sess.steer(text)
        except Exception as e: logger.debug(f'browsergate: task {tid} - the turn at work did not take the news - {e}')
        return None
    try: how = general.to_agent(store, tid, text, pressed=wake, **({'wait': True} if wait else {})) if sess is not None or wake else ''
    except Exception as e: how = logger.warning(f'browsergate: task {tid} - its agent was not told - {e}')
    if not how: store.add_comment(tid, 'taskuary', 'agent', f'{text} (No agent is running on this task to tell.)')


# ── a step only the owner can do, handed over ON THE PAGE (a captcha, a code only he has - browserview.your_turn) ───────────────────────
# A press the agent may not make is never handed over here any more - it is a card in the chat (_check). What stays the owner's on the page is
# what only he can do there; Taskuary watches it move on and tells the agent.
PRESS_FOR, PRESS_EVERY = 30 * 60, 1.5
PRESS_STEADY = 2                # readings in a row past the step: a page mid-navigation reads as anything for a moment
HANDS = {}                      # request id -> {tid, sid, what, site, tab}: what the agent is told when it closes - memory only
_HANDS_LOCK = threading.Lock()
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


def watch_turn(store, tid: int, sid: str, rid: str, what: str, site: str, watch=...) -> None:
    """A step only the owner can do on the page - a captcha, a card number (browserview.your_turn) - watched as a press is (the owner,
    2026-11-05: "if we need the user we should wait for them to do it"): when the page moves on, the agent hears it and goes on. Done stays."""
    if watch is ...: watch = globals()['watch']
    from . import browserview
    with _HANDS_LOCK: HANDS[rid] = {'tid': tid, 'sid': str(sid), 'what': what, 'site': site, 'tab': browserview.active_tab(sid), 'at': time.time()}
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
                if gone(sid, rid): return tab_gone(store, tid, rid)
                continue
            steady = steady + 1 if past(start, now) else 0
            # ...WHO MOVED IT (the owner's rule: tell the truth): the agent's own browser command since the hand-over is the agent's move, never his.
            # Moved any other way, his step stands until his I'm done (locked rule 5; the walk, 2026-12-02: a sign-in page that moved on to its code
            # page closed his step as done) - what the page shows then is the fact his press tells the agent (done)
            if steady >= PRESS_STEADY and agent_moved(sid, rid): return left_by_agent(store, tid, rid)
        return False
    finally:
        if conn is None: c.close()


def _close(store, tid: int, rid: str, said: str, by: str = 'owner') -> dict | None:
    "Close the hand-over ONCE - the watch and the owner's words may race - and record its answer. What it was, or None if it was closed already."
    from . import workerstate as ws
    req = next((r for r in ws.open_requests(ws.events(store, tid)) if r['RequestId'] == rid), None)
    with _HANDS_LOCK: h = HANDS.pop(rid, None)
    if not h and not req: return None
    h = h or {'sid': str(req['Sid']), 'site': 'the page'}
    from . import browserview
    browserview.keep_soon(h['sid'])                         # a step through on the page - a code, a check: what it set is kept now
    if req: ws.record(store, tid, h['sid'], 'answered', request_id=rid, text=said, source=by)
    return h


def agent_moved(sid: str, rid: str) -> bool:
    "Whether a browser command of the agent's that can move the page began since hand-over `rid` was handed (browserview.began)."
    from . import browserview
    with _HANDS_LOCK: at = (HANDS.get(rid) or {}).get('at') or 0
    return bool(at) and browserview._BEGAN.get(str(sid), 0) > at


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
    with _HANDS_LOCK: h = dict(HANDS.get(rid) or {})
    if not h or not _waits(store, tid, h['sid'], rid): return False
    _tell(store, tid, f"The tab you handed the owner ({h.get('what') or 'a step on ' + str(h.get('site') or 'the page')}) closed before they did "
                      "the step - nothing was done there. Their card says so, with a way to open it again.", news=True)
    return True


def gone(sid: str, rid: str = '') -> bool:
    """Is the page a step was handed over on gone: no live session of ours under its id (idled, stopped, a restart), its browser closed - or
    the tab it was handed on (`rid`'s, HANDS) no longer among the browser's tabs?"""
    from . import browserview, terminal as term
    s = term.SESSIONS.get(str(sid))
    if not (s is not None and getattr(s, 'alive', False)) or not browserview.state(str(sid), fresh=True).get('open'): return True
    with _HANDS_LOCK: tab = str((HANDS.get(rid) or {}).get('tab') or '')
    return bool(tab) and bool(ts := browserview.pages(sid)) and not any(t.get('id') == tab for t in ts)


# A STEP ON A PAGE THAT IS GONE SAYS SO, AND ITS ONE PRESS IS THE MOVE THAT WORKS (the owner, 2026-11-10: "i cant see the screen"). A hand-over
# outlives its browser - a restart, a stopped session - and its card still read "press Save on the page" with Done, over no page at all; the
# Done told the agent the owner had finished. Its press now has the agent open the page again and put the step back in front of them.
GONE_LINE = ('The page for this step has closed, so it cannot be done there now - nothing was pressed. {again} has the agent open it again '
             'and put the step back in front of you.')
def shown_ask(req: dict | None) -> dict | None:
    """An open ask as the task draws it: a step handed over on a page that is gone, said so (`gone`), with Try again for its press. A sign-in's
    is `gone` too (the owner's live app, 2026-11-29: "Sign in to the camp site ... The page is open beside this card" over no page at all): its
    card says so and opens it again (pagestep.open_page) - its words and press stay the sign-in's."""
    from . import browserview, buttons, workerstate as ws
    if not ws.page_step(req) or not gone(req.get('sid'), req['request_id']): return req
    if not str(req['request_id']).startswith(browserview.TURN_PREFIX): return {**req, 'gone': True}
    again = buttons.label('try_again')
    return {**req, 'text': GONE_LINE.format(again=again), 'choices': [again], 'gone': True}


_DONE_AT = {}
def done(store, tid: int, rid: str) -> bool:
    """THE VIEW'S DONE IS THE OWNER'S PRESS (the spine audit, 2026-11-09). It went to a chat as words typed in their name - a bubble they
    never wrote, a turn of its own, known here only by matching those words. It closes the hand-over as the page moving on does, and the
    agent is told by Taskuary that they SAY it is done: nothing saw the page move, so it looks first. A resting agent is started on it.
    False when the hand-over was closed already (a second press, or the watch got there first). On a page that is gone (shown_ask) the press
    is its Try again: the agent opens the page again and hands the step back."""
    from . import browserview, buttons, pagestep, workerstate as ws
    req = next((r for r in ws.open_requests(ws.events(store, tid)) if r['RequestId'] == rid), None)
    lost = bool(req) and gone(req['Sid'], rid)
    # ...HIS PRESS IS SAID BY ITS CARD (the owner's rules, part 4; 2026-11-27: "if you write something it's not the card, not below it"): the step's
    # card reads Done, and "You pressed I'm done on <site>" stood under it - the row names the card, as a card's own act does (proposals.execute)
    card = {'review': c} if (c := pagestep.card_id(store, tid, rid)) else {}
    h = _close(store, tid, rid, 'Try again' if lost else browserview.TURN_DONE)
    # ...A PRESS ON A HAND-OVER ALREADY CLOSED IS STILL HIS PRESS (walk 5, 2026-11-19: "I'm done" left no line and nothing moved for a minute -
    # the watch had closed the hand-over a beat before): a line in his voice, and the agent told to look and go on - never a press into nothing
    if not h:
        if time.time() - _DONE_AT.get(int(tid), 0) < 10: return True          # ...a second press of the same Done: said once
        _DONE_AT[int(tid)] = time.time()
        store.audit('task', tid, 'browser_act_pressed', 'owner', 'human', {'site': 'the page', 'btn': '', 'by': 'done', **card})
        _tell(store, tid, f"The owner pressed {browserview.TURN_DONE} on the page.", wake=True)
        return True
    if lost:
        store.audit('task', tid, 'browser_act_not_pressed', 'owner', 'human', {'site': h['site'], 'why': 'the page had closed'})
        url = browserview.last_page(tid) or 'its address'
        _tell(store, tid, f"The page you handed the owner ({h.get('what') or 'a step on it'}, on {h['site']}) closed before it could be done "
                          f"there, so Taskuary cannot tell whether it was. They pressed {buttons.label('try_again')}; the page was at {url}.", wake=True)
        return True
    # ...ON THE TAB IT WAS HANDED OVER ON (the owner, 2026-11-15): he may have shown another tab meanwhile, and the agent's next command works
    # the tab shown - so the browser goes back to the step's own tab before the agent is told to look
    if h.get('tab'): browserview.switch_tab(h['sid'], h['tab'])
    _DONE_AT[int(tid)] = time.time()
    store.audit('task', tid, 'browser_act_pressed', 'owner', 'human', {'site': h['site'], 'btn': '', 'by': 'done', **card})
    _tell(store, tid, pressed_done(h.get('what'), shows=shows(h['sid'])), wake=True)
    return True


def shows(sid) -> str:
    "What the page of session `sid` shows now - its title and address - for the agent told of his press; '' where it cannot be read."
    from . import signin
    now = signin.looking(sid, lambda c: _look(c, ''), None) or {}
    title = ' '.join(str(now.get('title') or '').split())[:160]
    return f'"{title}" ({now.get("href")})' if title and now.get('href') else str(now.get('href') or '')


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
