"""WHAT LEAVES THIS COMPUTER GOES ONLY WHERE THE OWNER'S OWN WORDS SEND IT.

Any page, file or mail an agent reads may carry words written to steer it, and no reader of words finds them all. So the words are never judged:
an agent may be fooled, and what it can then hand out is what is held. Reading any site is free, and so is a short request typed on the line. A
FILE going to a site the owner did not name in his own words on the task (named) is his one card - asked for by a page or a mail, it still waits.

Two places see it, one rule (free) decides:
  - acts(): the line itself, by each program's grammar (curl, wget, httpie, PowerShell and its WebClient, scp, sftp, rsync, nc and its kind), before it runs;
  - the door (Door): a proxy on this computer every session's tools are pointed at (env), for a script that opens its own connection. It carries
    TLS as it is and never opens it, so it sees where and how much: a site sent more than FREE bytes its answers have not matched is an upload. It is
    stopped, its agent told why in the turn at work (stop), and the same command asked again is his card (_CUT), whose press runs it. Git's own
    push goes by: shellgate judged it (_pushing).

What it does not stop:
  - a file under FREE bytes sent by a script (and AFTER more at each stop), a site and a script working together, a little at a time, and
    words typed into a request;
  - a program that ignores the proxy settings it is given: a script's own socket or ssh, Windows PowerShell 5's web calls (only a firewall
    rule on the agents' user closes that). Of these acts() reads the ones named above where the line spells them, never inside a script;
  - another command of the task sending to a site he pressed yes for while the approved command is at work there: the door is told the task and the site,
    never which command. One left running in the background keeps its site open to that task, for its end is not seen;
  - a program that says it is git, to the host of a push at work.
One switch (SETTING), beside This computer, off until he turns it on (the owner, 2026-12-24)."""
import base64, functools, ipaddress, os, re, socket, socketserver, threading, time
from urllib.parse import urlsplit
from loguru import logger

from . import presspolicy as pp, shellparse as sp

SETTING = 'agents_outgoing_guard'
AFTER = 4 * 1024                 # ...and once a site was stopped on the task: a page's own request still, never a file cut in pieces (40 of 20 KB got 330 KB out)
FREE = 32 * 1024                # sent and not yet answered, per task and site: many requests' own size (a 1,286-package npm install peaked at 9.7 KB), never a file's
# an agent's own AI, which every prompt goes up to: its CLI would stop on its first long one (the owner, 2027-01-01, of Grok: "nothing is happening??"). (Claude Code's own usage log is the last)
AI = ('anthropic.com', 'claude.ai', 'claude.com', 'openai.com', 'chatgpt.com', 'cursor.sh', 'githubcopilot.com', 'cloudcode-pa.googleapis.com',
      'x.ai', 'cli-chat-proxy.grok.com', 'server.codeium.com', 'api.meta.ai', 'api.kimi.com', 'api.kimi.ai', 'opencode.ai', 'api.z.ai', 'open.bigmodel.cn',
      'api.minimax.io', 'api.minimax.cn', 'dashscope.aliyuncs.com', 'coding-intl.dashscope.aliyuncs.com', 'token-plan.cn-beijing.maas.aliyuncs.com',
      'token-plan.ap-southeast-1.maas.aliyuncs.com', 'maas.qwencloudapi.com', 'maas.qianwenaiapi.com', 'api.qwen.ai', 'http-intake.logs.us5.datadoghq.com')
_FILES = re.compile(r'\.(py|sh|ps1|js|ts|rs|pl|rb|md|zip|cs|so|pub|mov)$')      # a file he named, whose ending is also a country's or a new domain's
_SITE = re.compile(r'(https?://)?(?<![@\w.-])((?:[a-z0-9-]+\.)+[a-z]{2,})(?![\w-]|\.\w)')


def on(store) -> bool:
    "Only once he turned it on - and on where his switch cannot be read."
    try: v = store.get_setting(SETTING) if store is not None else None
    except Exception as e: logger.warning(f'outgoing: the switch could not be read ({e}) - the guard stays on'); return True
    return str(v or '0').strip().lower() not in ('0', 'false', 'off', 'no')


def _within(h: str, sites) -> bool: return any(h == s or h.endswith('.' + s) for s in sites)


def ours(h: str) -> bool:
    "This computer or his own network: an address no outsider has."
    if h == 'localhost' or h.endswith('.localhost') or h and '.' not in h and ':' not in h: return True
    try: return ipaddress.ip_address(h).is_private
    except ValueError: return False


def named(store, tid) -> set:
    "The sites in the owner's own words on the task - never a mail's, a page's or an agent's."
    if store is None or not str(tid or '').isdigit(): return set()
    from .browsergate import his_lines
    return {h for url, h in _SITE.findall('\n'.join(his_lines(store, tid)).lower()) if url or not _FILES.search(h)}


def free(store, tid, h: str) -> bool:
    "May task `tid` send a file to site `h`?"
    return ours(h) or _within(h, named(store, tid))


@functools.lru_cache(1)
def _ai() -> frozenset:
    "Every site an agent's own AI may answer from: the known ones, and those his own Claude and Codex settings point at (a company gateway)."
    from .climodels import claude_home, codex_home
    from .llm import OPENAI_COMPATIBLE
    said = [u for u, _ in OPENAI_COMPATIBLE.values()] + [os.environ.get(k, '') for k in ('ANTHROPIC_BASE_URL', 'OPENAI_BASE_URL')]
    for f in (claude_home() / 'settings.json', codex_home() / 'config.toml'):
        try: said.append(f.read_text(encoding='utf-8', errors='replace'))
        except OSError: pass
    return frozenset({*AI, *re.findall(r'https?://([\w.-]+)', ' '.join(said).lower())})


def _act(h: str, cmd: str) -> dict: return pp.act('outside_tool_send', f'send a file to {h or "a web address"}', tool='web', command=str(cmd)[:400], to='?')


# ── THE LINE ─────────────────────────────────────────────────────────────────────────────────────────────────────────────
_UPLOAD = {'-t': ('curl',), '--upload-file': ('curl',), '--post-file': ('wget',), '--body-file': ('wget',),
           '-infile': ('invoke-restmethod', 'irm', 'invoke-webrequest', 'iwr', 'curl', 'wget')}         # PowerShell 5's curl and wget are its own
_CARRIES = re.compile(r'^(-d|--data(-\w+)?|--json|-F|--form|--url-query|(?i:-body|-form))$')
_READS = r'(?:get-content|gc|cat|type|import-csv|base64|readall\w+)\b'
# a variable the line fills with what a command printed (bash) or a file holds (PowerShell); a loop's counter is neither
_FILLED = re.compile(r'(?:(\w+)=["\']?(?:\$\(|`)|\$(\w+)\s*=[^;\n]*?' + _READS + ')', re.I)


# an address as these programs take it: with its scheme, or a bare host
_ADDRESS = re.compile(r'https?://|((?:[\w-]+\.)+[a-z]{2,}|localhost|\d+(?:\.\d+){3})(:\d+)?(/|$)', re.I)


def _text(f: str, env: dict, cwd: str, raw: str) -> str | None:
    "What the file a line hands a program says - None where that cannot be known now: stdin, one not there, one the line itself names twice (it may write it) or moves to."
    from .shellgate import MOVES, _path
    f = sp.expand(str(f), env) or ''
    if f in ('', '-') or len(re.findall(rf'(?<![\w.-]){re.escape(os.path.basename(f))}(?![\w.-])', raw)) > 1 or any(c and sp.name(c[0]) in MOVES for c in sp.walk(raw)): return None
    try:
        with open(os.path.join(cwd or '', _path(f)), encoding='utf-8', errors='replace') as h: return h.read(1_000_000)
    except (OSError, ValueError): return None


def _config(argv: list, env: dict, cwd: str, raw: str) -> list:
    "curl's words with those its -K file holds - what one of them sends comes out of a file, so it reads as one (`@`), and a file unread as an upload."
    out = list(argv)
    for k, t in enumerate(map(str, argv)):
        if not (m := re.fullmatch(r'(?:-[fgikLnsSv]*K|--config(?:=|$))(.*)', t)): continue
        if (said := _text(m[1] or next(iter(argv[k + 1:k + 2]), ''), env, cwd, raw)) is None: out += ['--upload-file', '?']; continue
        for o, v in re.findall(r'^[ \t]*-{0,2}([A-Za-z][\w-]*)[ \t]*[=: \t][ \t]*"?(.*?)"?[ \t]*\r?$', said, re.M):
            if o == 'url': out.append(v if '://' in v else 'http://' + v)
            elif o in ('K', 'config'): out += ['--upload-file', '?']
            elif _CARRIES.match(f := ('-' if len(o) == 1 else '--') + o): out += ['--data', '@' + v]
            else: out += [f, v]
    return out


def _webclient(c) -> list:
    "PowerShell's `(New-Object Net.WebClient).UploadFile(site, file)`, said as the web request it is - [] for any other command."
    k, m = next(((k, m) for k, t in enumerate(c) if (m := re.search(r'\.Upload(File|Data|String|Values)(Task)?(Async)?$', str(t), re.I)) and str(next(iter(c[k + 1:]), ''))[:1] == '('), (0, None))
    if not m: return []
    url, *rest = [w for t in c[k + 1:] for x in str(t).split(',') if (w := re.sub(r'^\[[\w.]+\]', '', x.strip())) and w != '('] or ['']
    reads = re.search(_READS, re.sub(r"'[^']*'|\"[^\"]*\"", '', c.raw), re.I)           # ...a command there, never a word of the text it sends
    return ['invoke-webrequest', url, *(['-infile', '?'] if m[1].lower() == 'file' else ['-body', *(['('] if reads else []), ' '.join(rest)])]


def _bits(c) -> list:
    "PowerShell's `Start-BitsTransfer ... -TransferType Upload`, said as the web request it is - [] for any other command, a download too."
    a = [str(t) for t in c]
    if not a or sp.name(a[0]) != 'start-bitstransfer' or not re.search(r'-transfertype\s+upload', ' '.join(a), re.I): return []
    return ['invoke-webrequest', next((v for k, v in zip(a, a[1:]) if k.lower().startswith('-dest')), a[-1]), '-infile', '?']


# A PLAIN CONNECTION asks no proxy either, so its line too is the only place it is seen: what a program is fed there goes to the other end as it is
_PLAIN = {'nc', 'ncat', 'netcat', 'telnet', 'socat', 'openssl', 'ftp'}
_LOOKUPS = {'nslookup', 'dig', 'host', 'resolve-dnsname'}
_SOCKET = re.compile(r'/dev/(?:tcp|udp)/([^/\s]+)/')
def _fed_to(c, raw: str) -> list:
    "The hosts a command's input is sent to over a plain connection - [] for one fed nothing, '' where the line does not spell the host."
    out = [m[1] for op, t in c.redirs if '>' in op and (m := _SOCKET.search(str(t)))]
    argv = sp.launched(c, lambda x: sp.name(x) in _PLAIN | _LOOKUPS); tool = sp.name(argv[0]) if argv else ''
    if tool in _LOOKUPS: return out + ([''] if re.search(r'\$\(|`', c.raw) else [])       # ...a name made of what a file says
    if tool not in _PLAIN or tool == 'openssl' and 's_client' not in argv: return out
    fed = any(op.startswith('<') for op, _ in c.redirs) or re.search(rf'\|\s*(\S*/)?{re.escape(tool)}\b', raw) or tool == 'ftp' and any(str(t).lower().startswith('-s:') for t in argv)
    if not fed: return out
    hs = [m[1] for t in argv[1:] if (m := re.match(r'(?:(?:tcp|udp|openssl|ssl)[\w-]*:)?((?:[\w-]+\.)+[a-z]{2,}|\d+(?:\.\d+){3}|localhost)(?::\d+)?(?:,|$)', sp.expand(str(t), c.env) or str(t), re.I))]
    return out + [h.lower() for h in hs or ['']]


# THE COPIES OVER SSH ask no proxy, so their line is the only place they are seen. A remote end is `[user@]host:path`, a host of one letter a drive
_COPIES = {'scp', 'pscp', 'sftp', 'psftp', 'rsync'}
_FAR = re.compile(r'(?:scp|sftp|rsync)://(?:[^@/]*@)?(?P<url>\[[^\]]+\]|[^:/]+)|(?:[^@/\\:]*@)?(?P<host>\[[^\]]+\]|[^:/\\@]{2,}):')
_RSYNC_VALUED = re.compile(r'-[A-Za-z]*[efBMT]|--(rsh|rsync-path|exclude|include|filter|files-from|(ex|in)clude-from|port|password-file|log-file|bwlimit|timeout|temp-dir|chmod|chown|out-format)')
_PUTS = re.compile(r'^\W*(re|m)?put\b|[\'"|;]\s*(re|m)?put\b|\becho\s+(re|m)?put\b', re.I | re.M)
def _copied_to(argv: list, c, cwd: str, raw: str) -> list:
    "The host an scp, sftp or rsync call copies a file TO - [] for one that only fetches, '' where the line does not spell it."
    tool, a = sp.name(argv[0]), [str(t) for t in argv[1:]]
    w = [x for i, x in enumerate(a) if not x.startswith('-') and not (tool == 'rsync' and i and _RSYNC_VALUED.fullmatch(a[i - 1]))]
    if not w: return []
    to = sp.expand(w[-1], c.env)
    if 'sftp' in tool:
        # ...what it does is in the commands it is fed: its -b file's, or its input's
        fed = [a[i + 1] for i, x in enumerate(a[:-1]) if x == '-b'] + [t for op, t in c.redirs if op == '<']
        if not (_PUTS.search(raw) or any(_PUTS.search(s) if (s := _text(f, c.env, cwd, raw)) is not None else f != '-' for f in fed)): return []
        to = to and (to if _FAR.match(to) else to + ':')
    if to is None or re.search(r'\b(hostname|proxycommand|proxyjump)\s*[= ]', ' '.join(a), re.I): return ['']      # ...ssh told on the line to go elsewhere
    return [(m['url'] or m['host']).strip('[]').lower().rstrip('.')] if (m := _FAR.match(to)) else []


def _file_in(argv: list, raw: str, via: str = '') -> bool:
    "Do this HTTP client's words send what a file or another command holds - not only what the line itself spells?"
    tool, a, filled = sp.name(argv[0]), [str(t) for t in argv[1:]], {(x or y).lower() for x, y in _FILLED.findall(raw)}
    ran = lambda t: '$(' in t or '`' in t or any(v.lower() in filled for v in re.findall(r'\$\{?(\w+)', t))
    # ...a body handed down the pipe, and a word xargs fills in, are what the command before them printed
    if re.search(r'\|\s*(irm|iwr|invoke-(restmethod|webrequest))\b[^|;]*\s-method\s+(post|put|patch)\b', raw, re.I) and tool in ('irm', 'iwr', 'invoke-restmethod', 'invoke-webrequest'): return True
    if via == 'xargs' and any(_CARRIES.match(t.partition('=')[0]) for t in a): return True
    for k, t in enumerate(a):
        flag, eq, v = t.partition('=') if t.startswith('--') else (t, '', '')
        nxt = v if eq else ' '.join(a[k + 1:]) if a[k + 1:k + 2] == ['('] else a[k + 1] if k + 1 < len(a) else ''
        if tool in _UPLOAD.get(flag.lower(), ()) and (flag != '-t' or tool != 'curl'): return True      # curl's -t is telnet's; its -T uploads
        if _CARRIES.match(flag) and (re.search(r'(^|[=:])[@<]', nxt) and flag != '--data-raw' or ran(nxt) or nxt[:1] == '(' and re.search(_READS, nxt, re.I)): return True
        if tool == 'curl' and (re.match(r'-[fgikLnsSv]*T(?!imeoutSec)', t) or re.match(r'-[fgikLnsSv]*[dF][^-\s]*@', t) or re.fullmatch(r'-[fgikLnsSv]+[dF]', t) and re.search(r'(^|=)[@<]', nxt)): return True
        if tool == 'curl' and (re.match(r'-[fgikLnsSv]*H@[^{]', t) or re.fullmatch(r'-[fgikLnsSv]*H|--(proxy-)?header', flag) and re.match('@[^{]', nxt)): return True
        if tool in ('http', 'https', 'xh', 'xhs') and re.match(r'[\w.-]+(=|:=)?@.', t): return True
        if flag == '--data-urlencode' and re.match(r'[\w.-]*@', nxt): return True
        if ran(t): return True              # ...in a header, a login or the address: what a command printed leaves all the same
    return False


_MAY = re.compile(r'http|curl|wget|irm|iwr|xh|scp|sftp|rsync|\.upload|bitstransfer|/dev/(tcp|udp)|\b(nc|ncat|netcat|telnet|socat|openssl|ftp|nslookup|dig|host|resolve-dnsname)\b', re.I)
def acts(store, tid, cmd: str, cwd: str = '') -> list:
    "The steps of a line that hand a file to a site he did not name - his one card, before it runs. Notes the line for the door (_begun)."
    raw = str(cmd or '')
    if store is None or not str(tid or '').isdigit() or not on(store): return []
    from .shellgate import _HTTP, shell_text
    t = int(tid); _begun(t, raw, cwd)
    if (h := _CUT.get(t, {}).get(raw)) and not free(store, t, h): return [_act(h, raw)]
    if not _MAY.search(raw): return []
    out = {}
    for c in sp.walk(shell_text(raw)):
        argv = (web := _webclient(c) or _bits(c)) or sp.launched(c, lambda x: sp.name(x) in _HTTP | _COPIES)
        tool = sp.name(argv[0]) if argv else ''
        if tool == 'curl': argv = _config(argv, c.env, cwd, raw)
        if (fed := _fed_to(c, raw)): hs = fed
        elif tool in _COPIES: hs = _copied_to(argv, c, cwd, raw)
        elif tool in _HTTP and _file_in(argv, raw, c.via): hs = [''] if _ELSEWHERE.search(' '.join(map(str, argv))) else _sites(argv, c, web)
        else: continue
        for h in hs:
            if '$' in h or not free(store, t, h) or not h: out[h] = _act('' if '$' in h else h, raw)
    return list(out.values())


# ...told on the line to connect somewhere its address does not say
_ELSEWHERE = re.compile(r'(?:^|\s)(--(resolve|connect-to|proxy|preproxy|socks\w*)\b|-x\s|-proxy\s)')
def _sites(argv: list, c, web) -> list:
    "The hosts an HTTP client's words name - '' for none it spells, [] where the call is another gate's."
    from .shellgate import _API_HOSTS
    urls = [u if '://' in u else 'http://' + u for i, x in enumerate(argv[1:]) if _ADDRESS.match(u := sp.expand(str(x), c.env) or str(x))
            and ('://' in u or not str(argv[i]).startswith('-') and re.search(r'[/:]|^localhost$', u))]
    if urls and not web and not (urls := [u for u in urls if not _API_HOSTS.match(u)]): return []             # the code host's API is its own act (shellgate._http)
    try: return [(urlsplit(u).hostname or '').rstrip('.') for u in urls] or ['']
    except ValueError: return ['']


# ── THE DOOR ─────────────────────────────────────────────────────────────────────────────────────────────────────────────
_LAST: dict = {}                # task -> {line: {cwd, ids, over}}: the lines at work, newest last - what a stopped upload is asked again as, and whose yes holds
_CUT: dict = {}                 # task -> {line: the site its upload was stopped at}
_DOOR = None


def _begun(tid: int, line: str, cwd: str) -> dict:
    "Line `line` is judged, about to run: the newest of its task's, and those whose call has ended are let go."
    mine = _LAST.setdefault(tid, {})
    for l in [l for l, r in list(mine.items()) if r['over'] and l != line]: mine.pop(l, None)
    mine[line] = r = {'ids': set(), **(mine.pop(line, None) or {}), 'cwd': cwd, 'over': False}
    return r


def called(tid, line: str, cwd: str, iid: str, stays: bool = False) -> None:
    "The CLI's own id of the call that runs `line`, by which its end is told (ended) - none for one left at work after its call (`stays`): its end is not seen."
    if not line or not iid or not str(tid or '').isdigit(): return
    r = _LAST.get(int(tid), {}).get(line) or _begun(int(tid), line, cwd)
    if not stays and not re.search(r'(?<!&)&\s*$', line): r['ids'].add(iid)


def ended(tid, *iids) -> None:
    "A call of task `tid` ended (chatlog.step): the line it ran is over once no other call runs it."
    for r in list(_LAST.get(int(tid), {}).values()):
        if r['ids'] & set(iids): r['ids'] -= set(iids); r['over'] = not r['ids']


def _line(tid: int) -> str:
    "The line a stopped upload is taken to be: the newest still at work, else the newest."
    rows = list(_LAST.get(tid, {}).items())[::-1]
    return next((l for l, r in rows if not r['over']), rows[0][0] if rows else '')


def env(tok: str) -> dict:
    "What points a session's tools at the door, named by its task's own token - {} where the guard is off, none stands, or his computer already uses a proxy."
    if _DOOR is None or not tok or not on(_DOOR.store) or any(os.environ.get(k) for k in ('HTTPS_PROXY', 'https_proxy', 'HTTP_PROXY', 'http_proxy', 'ALL_PROXY')): return {}
    url, no = f'http://task:{tok}@127.0.0.1:{_DOOR.server_address[1]}', ','.join(['localhost', '127.0.0.1', '::1', *(x for a in AI[:5] for x in (a, '.' + a))])
    return {'HTTP_PROXY': url, 'HTTPS_PROXY': url, 'http_proxy': url, 'https_proxy': url, 'NO_PROXY': no, 'no_proxy': no}


def _approved(store, tid: int, host: str) -> bool:
    """Is a line at work that he said yes to sending with: its card for this site (or for a site it did not spell), or what it publishes, which was its
    card already - a package, a release, wherever its registry is? The code host's own steps go to the code host, by its card or the trust he gave."""
    from . import gate
    from .shellgate import _API_HOSTS, acts as steps, its
    yes, hosted = pp._yes(store, tid), _API_HOSTS.match(f'https://{host}/api')
    for l, r in list(_LAST.get(tid, {}).items()):
        out = [a for a in steps(l, r['cwd'], **its(store, tid)) if a.get('refs') is None]
        if hosted and any(a.get('host_act') for a in out): return True
        if any(gate.key(a, r['cwd'], l) in yes for a in [_act(host, l), _act('', l), *(a for a in out if a['kind'] == 'ship')]): return True
    return False


def _pushing(tid: int, host: str) -> bool:
    "Is a `git push` at work that may reach this host? Its own rule judged it (shellgate) - a remote the line does not spell may be any."
    from .shellgate import _outward, _remote, folder
    for line, r in list(_LAST.get(tid, {}).items()):
        for a in _outward(line):
            if a.get('refs') is None: continue
            to = str(a.get('to') or '')
            at = {h for h, _ in _remote(folder(r['cwd'], to), push=True)} if to[:1] in ('', '@') and not a.get('moved') else ()
            if not at or host in at: return True
    return False


def reach(host: str, port: int):
    """A connection to a site - never to this computer where the wall gives an agent a network of its own (sandbox_linux): Taskuary would open for it the very
    port that is shut there. Asked of the address the name has now, and that address is the one connected to."""
    from . import sandbox
    if sandbox.platform() != 'linux': return socket.create_connection((host, port), timeout=30)
    from .sandbox_linux import here
    err = OSError('a port of this computer')
    for ip in dict.fromkeys(i[4][0] for i in socket.getaddrinfo(host, port, proto=socket.IPPROTO_TCP)):
        if here(ip): continue
        try: return socket.create_connection((ip, port), timeout=30)
        except OSError as e: err = e
    raise err


class _Carry(socketserver.BaseRequestHandler):
    def handle(self):
        try: self._handle()
        except OSError: pass

    def _say(self, code: str, why: str, extra: str = ''):
        body = (why + '\n').encode()
        self.request.sendall(f'HTTP/1.1 {code} {why}\r\n{extra}Content-Type: text/plain\r\nContent-Length: {len(body)}\r\nConnection: close\r\n\r\n'.encode() + body)

    def _handle(self):
        self.request.settimeout(60)
        head = b''
        while b'\r\n\r\n' not in head:
            if len(head) > 65536 or not (b := self.request.recv(8192)): return
            head += b
        head, _, rest = head.partition(b'\r\n\r\n')
        first, *lines = head.decode('latin-1').split('\r\n')
        verb, _, tail = first.partition(' ')
        where = tail.rpartition(' ')[0]
        auth = next((l.partition(':')[2].strip() for l in lines if l.lower().startswith('proxy-authorization:')), '')
        try: tok = base64.b64decode(auth.partition(' ')[2]).decode().partition(':')[2]
        except ValueError: tok = ''
        if (tid := self.server.task_of(tok)) is None: return self._say('407', 'Proxy Authentication Required', 'Proxy-Authenticate: Basic realm="Taskuary"\r\n')
        try: u = urlsplit('//' + where if verb == 'CONNECT' else where); host, port = (u.hostname or '').rstrip('.'), u.port or (443 if verb == 'CONNECT' else 80)
        except ValueError: host = ''
        if not host: return self._say('400', 'Bad Request')
        store = self.server.store
        guarded = on(store) and not _within(host, _ai()) and not free(store, tid, host)
        try: up = reach(host, port)
        except OSError as e: return self._say('502', f'{host} was not reached ({type(e).__name__})')
        with up:
            if verb == 'CONNECT': self.request.sendall(b'HTTP/1.1 200 Connection established\r\n\r\n'); first_up = rest
            else:
                # ...one request a connection, so the next one, to another site, comes back through here
                keep = [l for l in lines if not l.lower().startswith(('proxy-', 'connection:'))]
                first_up = '\r\n'.join([f"{verb} {(u.path or '/') + ('?' + u.query if u.query else '')} HTTP/1.1", *keep, 'Connection: close', '', '']).encode('latin-1') + rest
            git = any(l.lower().startswith('user-agent: git/') for l in lines)           # ...git names itself on the tunnel it asks for too
            if self._pump(up, first_up, store, tid, host, guarded, git) and verb != 'CONNECT': self._refuse(stopped(host))

    def _refuse(self, why: str):
        "Say why to a program still sending: what it has left is read to its end, for a line closed on it takes the answer with it."
        self.request.settimeout(5); self._say('403', why); self.request.shutdown(socket.SHUT_WR)
        end = time.monotonic() + 30
        while time.monotonic() < end and self.request.recv(65536): pass

    def _pump(self, up, first_up: bytes, store, tid: int, host: str, guarded: bool, git: bool) -> bool:
        "Carry both ways until either ends -> was it stopped, with nothing answered yet?"
        cut = answered = False
        for s in (self.request, up): s.settimeout(600)
        def sent(b: bytes) -> bool:
            nonlocal guarded, cut
            if guarded and self.server.over(tid, host, len(b)):
                # ...let by once, a line is let by to its end: the command that opened it is the one it was let by for
                if _approved(store, tid, host) or git and _pushing(tid, host): guarded = False
                else: cut = True; stop(store, tid, host); return False
            up.sendall(b); return True
        if first_up and not sent(first_up): return True
        # ...each way on its own thread: a program that sends while the site is still answering never waits on itself
        def there():
            try:
                while (b := self.request.recv(65536)):
                    if not sent(b): return up.shutdown(socket.SHUT_RDWR)
                up.shutdown(socket.SHUT_WR)
            except OSError: pass
        (t := threading.Thread(target=there, daemon=True, name='outgoing-up')).start()
        try:
            while (b := up.recv(65536)):
                answered = answered or not b.startswith(b'HTTP/1.1 100 ')             # ...a bare "go on" answers nothing
                self.server.over(tid, host, -len(b)); self.request.sendall(b)
        except OSError: pass
        if cut and not answered: return True
        for s in (up, self.request):
            try: s.shutdown(socket.SHUT_RDWR)
            except OSError: pass
        t.join(5); return False


class Door(socketserver.ThreadingTCPServer):
    daemon_threads, allow_reuse_address = True, False
    def __init__(self, store, task_of, port: int = 0):
        super().__init__(('127.0.0.1', port), _Carry)
        self.store, self.task_of, self.sums, self.cut, self.lock = store, task_of, {}, set(), threading.Lock()

    def over(self, tid: int, host: str, n: int) -> bool:
        """Bytes sent (n > 0) or answered (n < 0) on this task and site: is more than FREE now sent and unanswered? An answer cancels what was sent before
        it and is never credit for later (a page read first let an upload of its size through); nor do sent bytes only add up (that cut npm install).
        What went over is not left standing: a request after it has AFTER to be answered in, so a stop never shuts a site to reading."""
        at = tid, host
        with self.lock:
            s = max(0, self.sums.get(at, 0) + n); over = s > (AFTER if at in self.cut else FREE)
            if over: self.cut.add(at)
            self.sums[at] = 0 if over else s
        return over


def stopped(host: str) -> str:
    return f'Taskuary stopped a file going to {host}: the owner has not named that site on this task. Run the same command again and it is his card.'


def stop(store, tid: int, host: str) -> None:
    line, cuts = _line(tid), _CUT.setdefault(tid, {})
    told, cuts[line] = cuts.get(line) == host, host
    logger.info(f'outgoing: task {tid} - an upload to {host} was stopped')
    try: store.audit('task', tid, 'outgoing_stopped', 'taskuary', 'system', {'site': host, 'command': line[:400]})
    except Exception as e: logger.warning(f'outgoing: task {tid} - the stop was not written down - {e}')
    if not line: _say_silent(store, tid, host)
    # ...and its agent is told in the turn at work, once a line - off this thread, which the program waits on
    if not told: threading.Thread(target=_say_why, args=(store, tid, host), daemon=True, name='outgoing-told').start()


SILENT = 20      # seconds a turn has said nothing before what was stopped is taken for its AI's own server, not a CLI's usage log beside it
def _say_silent(store, tid: int, host: str) -> None:
    """The CLI itself was stopped, by no command of its agent's, and its turn has said nothing: its own AI is what it cannot reach, and it tries again in
    silence (the owner, 2027-01-01, of Grok: "but nothing is happening??"). Said in the chat, once, with the switch that did it."""
    from . import chatlog
    try:
        t = chatlog.open_turn(store, tid)
        if not t or time.time() - float(t['At']) < SILENT or store._rows("SELECT 1 x FROM chatlog WHERE TaskId=? AND Parent=? LIMIT 1", (int(tid), t['Id'])): return
        chatlog.step(store, tid, 'guard', f"stopped:{t['Id']}", {'k': 'error', 'text': f'This AI has not answered: Taskuary stopped it sending to {host}. '
                     'The switch is "Guard what agents send out" in Settings.'}, state='failed')
    except Exception as e: logger.warning(f'outgoing: task {tid} - the silent turn was not said - {e}')


def _say_why(store, tid: int, host: str) -> None:
    "A program cut inside TLS sees only a closed line: why, and the way on, by the road that takes news into a turn (browsergate._tell), else its next turn's."
    from . import events
    from .browsergate import _tell
    try:
        if _tell(store, tid, stopped(host), news=True) is False: events.note(store, tid, stopped(host))
    except Exception as e: logger.warning(f'outgoing: task {tid} - its agent was not told of the stop - {e}')


def start(store) -> None:
    "The door, opened at launch. One that cannot open leaves every session as it was, said in the log: the line's own check still stands."
    global _DOOR
    from . import config, guard
    srv = config.load()['server']
    if _DOOR is not None: return
    def task_of(tok): return guard.proof_tid(srv, {'X-Taskuary-Token': tok}) or guard.stranger_tid(srv, {'X-Taskuary-Token': tok})
    try: _DOOR = Door(store, task_of)
    except OSError as e: return logger.warning(f'outgoing: the door did not open - {e}')
    threading.Thread(target=_DOOR.serve_forever, daemon=True, name='outgoing-door').start()
