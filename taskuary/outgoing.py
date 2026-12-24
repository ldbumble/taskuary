"""WHAT LEAVES THIS COMPUTER GOES ONLY WHERE THE OWNER'S OWN WORDS SEND IT.

Any page, file or mail an agent reads may carry words written to steer it, and no reader of words finds them all. So the words are never judged:
an agent may be fooled, and what it can then hand out is what is held. Reading any site is free, and so is a short request typed on the line. A
FILE going to a site the owner did not name in his own words on the task (named) is his one card - asked for by a page or a mail, it still waits.

Two places see it, one rule (free) decides:
  - acts(): the line itself, by each HTTP client's grammar (curl, wget, httpie, PowerShell), before it runs;
  - the door (Door): a proxy on this computer every session's tools are pointed at (env), for a script that opens its own connection. It carries
    TLS as it is and never opens it, so it sees where and how much: a site sent more than FREE bytes its answers have not matched is an upload. It is
    stopped, and the same command asked again is his card (_CUT), whose press runs it.

What it does not stop: a site and a script working together, a little at a time; a program that ignores the proxy settings it is given (only a firewall rule on the agents' user closes that), a file under
FREE bytes sent by a script, and words typed into a request. One switch (SETTING), beside This computer, on unless he turned it off."""
import base64, functools, ipaddress, os, re, socket, socketserver, threading
from urllib.parse import urlsplit
from loguru import logger

from . import presspolicy as pp, shellparse as sp

SETTING = 'agents_outgoing_guard'
FREE = 32 * 1024                # sent and not yet answered, per task and site: many requests' own size (a 1,286-package npm install peaked at 9.7 KB), never a file's
# an agent's own AI, which every prompt goes up to: its CLI would stop on its first long one. (Claude Code's own usage log is the last)
AI = ('anthropic.com', 'claude.ai', 'claude.com', 'openai.com', 'chatgpt.com', 'cursor.sh', 'githubcopilot.com', 'cloudcode-pa.googleapis.com',
      'http-intake.logs.us5.datadoghq.com')
_FILES = re.compile(r'\.(py|sh|ps1|js|ts|rs|pl|rb|md|zip|cs|so|pub|mov)$')      # a file he named, whose ending is also a country's or a new domain's
_SITE = re.compile(r'(https?://)?(?<![@\w.-])((?:[a-z0-9-]+\.)+[a-z]{2,})(?![\w-]|\.\w)')


def on(store) -> bool:
    "On unless he turned it off - and on where his switch cannot be read."
    try: v = store.get_setting(SETTING) if store is not None else None
    except Exception as e: logger.warning(f'outgoing: the switch could not be read ({e}) - the guard stays on'); return True
    return str(v if v is not None else '1').strip().lower() not in ('0', 'false', 'off', 'no')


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


def _file_in(argv: list, raw: str) -> bool:
    "Do this HTTP client's words send what a file or another command holds - not only what the line itself spells?"
    tool, a, filled = sp.name(argv[0]), [str(t) for t in argv[1:]], {(x or y).lower() for x, y in _FILLED.findall(raw)}
    ran = lambda t: '$(' in t or '`' in t or any(v.lower() in filled for v in re.findall(r'\$\{?(\w+)', t))
    for k, t in enumerate(a):
        flag, eq, v = t.partition('=') if t.startswith('--') else (t, '', '')
        nxt = v if eq else ' '.join(a[k + 1:]) if a[k + 1:k + 2] == ['('] else a[k + 1] if k + 1 < len(a) else ''
        if tool in _UPLOAD.get(flag.lower(), ()) and (flag != '-t' or tool != 'curl'): return True      # curl's -t is telnet's; its -T uploads
        if _CARRIES.match(flag) and (re.search(r'(^|[=:])[@<]', nxt) and flag != '--data-raw' or ran(nxt) or nxt[:1] == '(' and re.search(_READS, nxt, re.I)): return True
        if tool == 'curl' and (re.match(r'-[fgikLnsSv]*T(?!imeoutSec)', t) or re.match(r'-[fgikLnsSv]*[dF][^-\s]*@', t) or re.fullmatch(r'-[fgikLnsSv]+[dF]', t) and re.search(r'(^|=)[@<]', nxt)): return True
        if tool in ('http', 'https', 'xh', 'xhs') and re.match(r'[\w.-]+(=|:=)?@.', t): return True
        if re.match(r'https?://', t, re.I) and ran(t): return True
    return False


def acts(store, tid, cmd: str, cwd: str = '') -> list:
    "The steps of a line that hand a file to a site he did not name - his one card, before it runs. Notes the line for the door (_LAST)."
    raw = str(cmd or '')
    if store is None or not str(tid or '').isdigit() or not on(store): return []
    from .shellgate import _API_HOSTS, _HTTP, shell_text
    t = int(tid); _LAST[t] = (raw, cwd)
    if (h := _CUT.get(t, {}).get(raw)) and not free(store, t, h): return [_act(h, raw)]
    if not any(w in raw.lower() for w in ('http', 'curl', 'wget', 'irm', 'iwr', 'xh')): return []
    out = {}
    for c in sp.walk(shell_text(raw)):
        argv = sp.launched(c, lambda x: sp.name(x) in _HTTP)
        if not argv or sp.name(argv[0]) not in _HTTP or not _file_in(argv, raw): continue
        urls = [u if '://' in u else 'http://' + u for i, x in enumerate(argv[1:]) if _ADDRESS.match(u := sp.expand(str(x), c.env) or str(x))
                and ('://' in u or not str(argv[i]).startswith('-') and re.search(r'[/:]|^localhost$', u))]
        if urls and not (urls := [u for u in urls if not _API_HOSTS.match(u)]): continue             # the code host's API is its own act (shellgate._http)
        try: hs = [(urlsplit(u).hostname or '').rstrip('.') for u in urls] or ['']
        except ValueError: hs = ['']
        for h in hs:
            if '$' in h or not free(store, t, h) or not h: out[h] = _act('' if '$' in h else h, raw)
    return list(out.values())


# ── THE DOOR ─────────────────────────────────────────────────────────────────────────────────────────────────────────────
_LAST: dict = {}                # task -> (the line judged last, its folder): what a stopped upload is asked again as
_CUT: dict = {}                 # task -> {line: the site its upload was stopped at}
_DOOR = None


def env(tok: str) -> dict:
    "What points a session's tools at the door, named by its task's own token - {} where none stands, or his computer already uses a proxy."
    if _DOOR is None or not tok or any(os.environ.get(k) for k in ('HTTPS_PROXY', 'https_proxy', 'HTTP_PROXY', 'http_proxy', 'ALL_PROXY')): return {}
    url, no = f'http://task:{tok}@127.0.0.1:{_DOOR.server_address[1]}', ','.join(['localhost', '127.0.0.1', '::1', *(x for a in AI[:5] for x in (a, '.' + a))])
    return {'HTTP_PROXY': url, 'HTTPS_PROXY': url, 'http_proxy': url, 'https_proxy': url, 'NO_PROXY': no, 'no_proxy': no}


def _approved(store, tid: int, host: str) -> bool:
    "Did he press this very line's card: the line at work now, run again on his yes?"
    from . import gate
    line, cwd = _LAST.get(tid, ('', ''))
    if not line or _CUT.get(tid, {}).get(line) != host: return False
    return gate.key(_act(host, line), cwd, line) in pp._yes(store, tid)


def reach(host: str, port: int): return socket.create_connection((host, port), timeout=30)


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
        if guarded and host in _CUT.get(tid, {}).values() and not _approved(store, tid, host):
            stop(store, tid, host); return self._say('403', stopped(host))
        try: up = reach(host, port)
        except OSError as e: return self._say('502', f'{host} was not reached ({type(e).__name__})')
        with up:
            if verb == 'CONNECT': self.request.sendall(b'HTTP/1.1 200 Connection established\r\n\r\n'); first_up = rest
            else:
                # ...one request a connection, so the next one, to another site, comes back through here
                keep = [l for l in lines if not l.lower().startswith(('proxy-', 'connection:'))]
                first_up = '\r\n'.join([f"{verb} {(u.path or '/') + ('?' + u.query if u.query else '')} HTTP/1.1", *keep, 'Connection: close', '', '']).encode('latin-1') + rest
            self._pump(up, first_up, store, tid, host, guarded)

    def _pump(self, up, first_up: bytes, store, tid: int, host: str, guarded: bool):
        for s in (self.request, up): s.settimeout(600)
        def sent(b: bytes) -> bool:
            if guarded and self.server.over(tid, host, len(b)) and not _approved(store, tid, host): stop(store, tid, host); return False
            up.sendall(b); return True
        if first_up and not sent(first_up): return
        # ...each way on its own thread: a program that sends while the site is still answering never waits on itself
        def there():
            try:
                while (b := self.request.recv(65536)):
                    if not sent(b): return [s.shutdown(socket.SHUT_RDWR) for s in (up, self.request)]
                up.shutdown(socket.SHUT_WR)
            except OSError: pass
        (t := threading.Thread(target=there, daemon=True, name='outgoing-up')).start()
        try:
            while (b := up.recv(65536)): self.server.over(tid, host, -len(b)); self.request.sendall(b)
        finally:
            for s in (up, self.request):
                try: s.shutdown(socket.SHUT_RDWR)
                except OSError: pass
            t.join(5)


class Door(socketserver.ThreadingTCPServer):
    daemon_threads, allow_reuse_address = True, False
    def __init__(self, store, task_of, port: int = 0):
        super().__init__(('127.0.0.1', port), _Carry)
        self.store, self.task_of, self.sums, self.lock = store, task_of, {}, threading.Lock()

    def over(self, tid: int, host: str, n: int) -> bool:
        """Bytes sent (n > 0) or answered (n < 0) on this task and site: is more than FREE now sent and unanswered? An answer cancels what was sent before
        it and is never credit for later (a page read first let an upload of its size through); nor do sent bytes only add up (that cut npm install)."""
        with self.lock: self.sums[tid, host] = s = max(0, self.sums.get((tid, host), 0) + n)
        return s > FREE


def stopped(host: str) -> str:
    return f'Taskuary stopped a file going to {host}: the owner has not named that site on this task. Run the same command again and it is his card.'


def stop(store, tid: int, host: str) -> None:
    line, _ = _LAST.get(tid, ('', ''))
    _CUT.setdefault(tid, {})[line] = host
    logger.info(f'outgoing: task {tid} - an upload to {host} was stopped')
    try: store.audit('task', tid, 'outgoing_stopped', 'taskuary', 'system', {'site': host, 'command': line[:400]})
    except Exception as e: logger.warning(f'outgoing: task {tid} - the stop was not written down - {e}')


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
