"""ONE STAND-IN MODEL FOR EVERY AGENT ROAD'S WIRE (tests/test_road_conformance.py): it speaks the protocol its road launches it on, finds
Taskuary's tool server ONLY in what that road handed it, and makes its scripted calls there over real HTTP - so what is tested is the road's
own wiring, its own stream reading and its own hold, never a shortcut past them. No network beyond 127.0.0.1, no model, no file but its log.

Its wire, by how it was launched:
  `claude -p ... --output-format stream-json`  (no `--acp`)  claude's stream-json, one turn per stdin line (`--input-format stream-json`)
                                                            or all of stdin as one turn; the server read from `--mcp-config <file>`
  `--acp`                                                   an ACP agent, as either adapter Taskuary drives: claude-agent-acp's (the server in
                                                            session/new `_meta.claudeCode.options.extraArgs['mcp-config']`, its env in
                                                            `options.env`) or codex-acp's (CODEX_CONFIG's `mcp_servers.taskuary.*` keys),
                                                            else the file of its own its CLI reads (FAKE_ROAD_OWN, under the session's cwd)
Each session lists its tools ONCE, as it opens, and never again - Codex's flaw 14 shape: a tool find_tools names is reachable only through
find_tools' own `run`, or by its name once a new session lists it.

FAKE_ROAD_SCRIPT=<file>: [[step, ...] per turn], a step {"call": tool, "args": {...}} or {"say": words} - said where it stands in the turn,
as a model streams its words between its calls. A call step may also carry how its client treats it:
  "drop": secs   the client gives the call up after that long - its request closed, an error in its place - and the turn goes on
  "unread": true the client gives the call up in the instant its answer comes: the transport took it, the agent never sees it
  "leave": true  the call is made and never waited for: the turn goes on, and may end, with it open
  "beside": [step, ...]  calls made in the same breath, each on a request of its own, all waited for before the turn goes on
...and {"wait": secs} is the model thinking, {"exit": code} the process dying where it stands. A turn may be {"when": regex, "steps": [...]}
instead of its place in the list: the first one not yet played whose regex the prompt matches is that turn. The turn is the count of turns
already in the log, so a resumed session (a new process) goes on with the next turn's script.
FAKE_ROAD_LOG=<file>: one JSON line per event - {"ev": "listed", "names": [...]}, {"ev": "turn"}, {"ev": "call", "name", "answer", "error"}."""
import json, os, re, sys, threading, time, urllib.request

ARGS = sys.argv[1:]
LOG, SCRIPT = os.environ.get('FAKE_ROAD_LOG') or '', os.environ.get('FAKE_ROAD_SCRIPT') or ''
SID = next((ARGS[i + 1] for i, a in enumerate(ARGS) if a in ('--resume', '-r') and i + 1 < len(ARGS)), f'road-{os.getpid()}')
LOCK = threading.Lock()


def log(**kw):
    if not LOG: return
    with LOCK, open(LOG, 'a', encoding='utf-8') as f: f.write(json.dumps(kw) + '\n')


def logged() -> list:
    try: return [json.loads(l) for l in open(LOG, encoding='utf-8') if l.strip()]
    except OSError: return []


def steps_of_turn(prompt: str = '') -> list:
    done = [e for e in logged() if e['ev'] == 'turn']; n = len(done)
    turns = json.load(open(SCRIPT, encoding='utf-8')) if SCRIPT else []
    k = next((i for i, t in enumerate(turns) if isinstance(t, dict) and i not in {e.get('k') for e in done} and re.search(t.get('when') or '', prompt, re.S)), None)
    log(ev='turn', n=n, k=k, wire=WIRE, prompt=prompt, at=time.time())
    if k is not None: return turns[k]['steps']
    return turns[n] if n < len(turns) and isinstance(turns[n], list) else [{'say': 'Ok.'}]


# ── the server, as the road handed it ──────────────────────────────────────────────────────────────────────────────────────────────
def _expand(v: str, env: dict) -> str: return re.sub(r'\$\{(\w+)\}', lambda m: env.get(m[1], ''), str(v))


def from_mcp_config(path, env: dict):
    "(url, headers) of the `taskuary` server in a Claude --mcp-config file, its ${VAR}s read from `env` as Claude expands them."
    try: srv = (json.load(open(path, encoding='utf-8')).get('mcpServers') or {}).get('taskuary')
    except (OSError, ValueError, TypeError): return None
    if not srv or not srv.get('url'): return None
    return _expand(srv['url'], env), {k: _expand(v, env) for k, v in (srv.get('headers') or {}).items()}


def from_codex_config(cfg: dict, env: dict):
    "(url, headers) from Codex's dotted `mcp_servers.taskuary.*` keys - its headers named by environment variable (env_http_headers)."
    url = cfg.get('mcp_servers.taskuary.url')
    if not url: return None
    named = cfg.get('mcp_servers.taskuary.env_http_headers') or {}
    return url, {h: env.get(var, '') for h, var in named.items()}


class Server:
    "Taskuary's tool server over Streamable HTTP, as an MCP client reaches it: JSON or an event stream back, a held call's beats skipped."
    def __init__(self, where): self.url, self.headers, self.n = where[0], where[1], 0

    def rpc(self, method, params=None, drop=None):
        self.n += 1
        if drop is not None: return self.dropped(method, params, drop)
        req = urllib.request.Request(self.url, json.dumps({'jsonrpc': '2.0', 'id': self.n, 'method': method, 'params': params or {}}).encode(),
                                     {**self.headers, 'Content-Type': 'application/json', 'Accept': 'application/json, text/event-stream'})
        body = urllib.request.urlopen(req, timeout=600).read().decode('utf-8')
        if body.lstrip().startswith('{'): return json.loads(body)
        got = [json.loads(l[6:]) for l in body.splitlines() if l.startswith('data: ')]
        return next((g for g in got if g.get('id') == self.n), {})

    def dropped(self, method, params, secs):
        "The request made and given up after `secs`: its socket closed under the server, as a client whose own limit ran out (or whose connection broke) does."
        import http.client
        from urllib.parse import urlsplit
        u, end = urlsplit(self.url), time.time() + secs
        c = http.client.HTTPConnection(u.hostname, u.port, timeout=secs)
        c.request('POST', f'{u.path}?{u.query}', json.dumps({'jsonrpc': '2.0', 'id': self.n, 'method': method, 'params': params or {}}).encode(),
                  {**self.headers, 'Content-Type': 'application/json', 'Accept': 'application/json, text/event-stream'})
        got = b''
        try:
            r = c.getresponse()
            while time.time() < end:
                c.sock and c.sock.settimeout(max(end - time.time(), .01))
                if not (x := r.read1(65536)): break
                got += x
        except OSError: pass
        finally: c.close()
        rows = [json.loads(l[6:]) for l in got.decode('utf-8', 'ignore').splitlines() if l.startswith('data: ')]
        return next((g for g in rows if 'result' in g), {'error': {'message': 'The operation timed out.'}})

    def listed(self, resumed: bool, cwd=None) -> list:
        names = [t['name'] for t in (self.rpc('tools/list').get('result') or {}).get('tools') or []]
        log(ev='listed', names=names, resumed=resumed, wire=WIRE, cwd=cwd); return names

    def call(self, name, args, drop=None, unread=False) -> tuple:
        log(ev='asked', name=name, args=args, at=time.time())
        r = self.rpc('tools/call', {'name': name, 'arguments': args}, drop)
        if unread: r = {'error': {'message': 'The operation timed out.'}}
        if 'error' in r: text, err = f"ERROR {r['error'].get('message')}", True
        else: text, err = ''.join(c.get('text') or '' for c in (r.get('result') or {}).get('content') or []), bool((r.get('result') or {}).get('isError'))
        log(ev='call', name=name, args=args, answer=text, error=err, wire=WIRE, at=time.time())
        return text, err


def aside_step(srv, st) -> bool:
    "A step that is no call the turn waits for: the model thinking, its process dying, a call left open. -> was it one."
    if 'wait' in st: time.sleep(float(st['wait'])); return True      # the sleep is the point: a stand-in model at work this long
    if 'exit' in st: log(ev='exit'); os._exit(int(st['exit']))
    if st.get('leave'):
        threading.Thread(target=srv.call, args=(st['call'], st.get('args') or {}), daemon=True).start(); time.sleep(.3); return True   # the sleep is the point: the call is on its way before the turn goes on
    return False
def beside(srv, st, one) -> None:
    "Calls made in one breath: each on its own thread, all waited for."
    ts = [threading.Thread(target=one, args=(i, x), daemon=True) for i, x in enumerate(st['beside'])]
    for t in ts: t.start(); time.sleep(.05)      # the sleep is the point: in the order the model wrote them
    for t in ts: t.join()


# ── claude -p, stream-json ────────────────────────────────────────────────────────────────────────────────────────────────────────
def out(j): sys.stdout.write(json.dumps(j) + '\n'); sys.stdout.flush()


def _words(line: str) -> str:
    try: c = (json.loads(line).get('message') or {}).get('content')
    except ValueError: return line
    return c if isinstance(c, str) else ' '.join(str(b.get('text') or '') for b in c or [] if isinstance(b, dict))


def claude_turn(srv, n, prompt=''):
    if n == 1: out({'type': 'system', 'subtype': 'init', 'session_id': SID, 'tools': [], 'mcp_servers': [{'name': 'taskuary', 'status': 'connected' if srv else 'failed'}]})
    said = ''
    def one(i, st):
        tid = f'toolu_{os.getpid()}_{n}_{i}'
        out({'type': 'assistant', 'session_id': SID, 'message': {'role': 'assistant', 'content': [{'type': 'tool_use', 'id': tid, 'name': f"mcp__taskuary__{st['call']}", 'input': st.get('args') or {}}]}})
        text, err = srv.call(st['call'], st.get('args') or {}, st.get('drop'), st.get('unread'))
        out({'type': 'user', 'session_id': SID, 'message': {'role': 'user', 'content': [{'type': 'tool_result', 'tool_use_id': tid, 'is_error': err, 'content': text}]}})
    for i, st in enumerate(steps_of_turn(prompt)):
        if 'say' in st:
            said = st['say']; out({'type': 'assistant', 'session_id': SID, 'message': {'role': 'assistant', 'content': [{'type': 'text', 'text': said}]}}); continue
        if not srv: log(ev='no_server', name=st.get('call')); continue
        if aside_step(srv, st): continue
        if 'beside' in st: beside(srv, st, lambda j, x: one(f'{i}_{j}', x)); continue
        one(i, st)
    out({'type': 'result', 'subtype': 'success', 'is_error': False, 'result': said, 'session_id': SID, 'num_turns': n, 'queued_turn_count': 0})


def aside():
    "A one-shot beside the agent's turns - a summary, a lesson, a verdict, launched with every tool off: answered at once, never a turn of the script."
    sys.stdin.read() if '--input-format' not in ARGS else None
    log(ev='aside', args=ARGS, wire=WIRE)
    out({'type': 'result', 'subtype': 'success', 'is_error': False, 'result': '{}', 'session_id': SID, 'num_turns': 1})


def claude_cli():
    tools = next((ARGS[i + 1] for i, a in enumerate(ARGS) if a == '--tools' and i + 1 < len(ARGS)), None)
    if tools == '' or '--mcp-config' not in ARGS and '--input-format' not in ARGS: return aside()
    cfg = next((ARGS[i + 1] for i, a in enumerate(ARGS) if a == '--mcp-config' and i + 1 < len(ARGS)), None)
    where = from_mcp_config(cfg, dict(os.environ)) if cfg else None
    srv = Server(where) if where else None
    resumed = any(a in ('--resume', '-r') for a in ARGS)
    if srv: srv.listed(resumed)
    else: log(ev='listed', names=[], resumed=resumed, wire=WIRE)
    if 'stream-json' in ' '.join(ARGS[i + 1] for i, a in enumerate(ARGS) if a == '--input-format' and i + 1 < len(ARGS)):
        n = 0
        for line in sys.stdin:
            if line.strip(): n += 1; claude_turn(srv, n, _words(line))
        log(ev='closed', at=time.time())
    else: claude_turn(srv, 1, sys.stdin.read())


# ── ACP, as either adapter ────────────────────────────────────────────────────────────────────────────────────────────────────────
def send(m): sys.stdout.write(json.dumps(m) + '\n'); sys.stdout.flush()
def reply(i, result): send({'jsonrpc': '2.0', 'id': i, 'result': result})
def update(sid, **u): send({'jsonrpc': '2.0', 'method': 'session/update', 'params': {'sessionId': sid, 'update': u}})


class Acp:
    def __init__(self): self.srv, self.sid, self.perm, self.waits, self.mid, self.cut = None, '', 9000, {}, None, False

    def open(self, p, resumed: bool):
        "The session's server, from what the adapter was handed - and its tools, listed once as the session opens."
        meta = ((p.get('_meta') or {}).get('claudeCode') or {}).get('options') or {}
        env = {**os.environ, **(meta.get('env') or {})}
        # ...the protocol's own field first (session/new `mcpServers`, as every native ACP CLI reads it), then each adapter's own spelling
        own = next((m for m in p.get('mcpServers') or [] if isinstance(m, dict) and m.get('name') == 'taskuary' and m.get('url')), None)
        if own: where = own['url'], {h['name']: h['value'] for h in own.get('headers') or []}
        elif os.environ.get('CODEX_CONFIG'): where = from_codex_config(json.loads(os.environ['CODEX_CONFIG']), env)
        elif os.environ.get('FAKE_ROAD_OWN'): where = from_mcp_config(os.path.join(p.get('cwd') or os.getcwd(), os.environ['FAKE_ROAD_OWN']), env)
        else: where = from_mcp_config(((meta.get('extraArgs') or {}).get('mcp-config')), env)
        self.srv = Server(where) if where else None
        if self.srv: self.srv.listed(resumed, p.get('cwd'))
        else: log(ev='listed', names=[], resumed=resumed, wire=WIRE, cwd=p.get('cwd'))

    def ask(self, tc) -> bool:
        "claude-agent-acp in its `default` mode asks for a tool the owner's settings do not allow - Taskuary's gate answers. codex-acp is told to approve ours."
        if os.environ.get('CODEX_CONFIG'): return True
        self.perm += 1; ev = threading.Event(); self.waits[self.perm] = [ev, None]
        send({'jsonrpc': '2.0', 'id': self.perm, 'method': 'session/request_permission', 'params': {'sessionId': self.sid, 'toolCall': tc,
              'options': [{'optionId': 'allow-once', 'name': 'Allow', 'kind': 'allow_once'}, {'optionId': 'reject-once', 'name': 'Reject', 'kind': 'reject_once'}]}})
        ev.wait(600)
        got = self.waits.pop(self.perm)[1] or {}
        ok = (got.get('outcome') or {}).get('outcome') == 'selected' and 'reject' not in str((got.get('outcome') or {}).get('optionId'))
        log(ev='permission', name=tc.get('title'), allowed=ok, wire=WIRE)
        return ok

    def turn(self, mid, prompt=''):
        said, n, self.cut = '', sum(1 for e in logged() if e['ev'] == 'turn'), False
        def one(i, st):
            name, a, cid = st['call'], st.get('args') or {}, f'call_{n}_{i}'
            tc = ({'toolCallId': cid, 'title': f'mcp.taskuary.{name}', 'kind': 'fetch', 'rawInput': {'server': 'taskuary', 'tool': name, 'arguments': a}}
                  if os.environ.get('CODEX_CONFIG') else
                  {'toolCallId': cid, 'title': f'mcp__taskuary__{name}', 'kind': 'other', 'rawInput': a, '_meta': {'claudeCode': {'toolName': f'mcp__taskuary__{name}'}}})
            update(self.sid, sessionUpdate='tool_call', status='pending', **tc)
            if not self.ask(tc): update(self.sid, sessionUpdate='tool_call_update', toolCallId=cid, status='failed'); return
            text, err = self.srv.call(name, a, st.get('drop'), st.get('unread'))
            if self.cut: return
            update(self.sid, sessionUpdate='tool_call_update', toolCallId=cid, status='failed' if err else 'completed',
                   content=[{'type': 'content', 'content': {'type': 'text', 'text': text}}])
        for i, st in enumerate(steps_of_turn(prompt)):
            if self.cut: return
            if 'say' in st:
                said = st['say']; update(self.sid, sessionUpdate='agent_message_chunk', messageId=f'm{n}_{i}', content={'type': 'text', 'text': said}); continue
            if not self.srv: log(ev='no_server', name=st.get('call')); continue
            if aside_step(self.srv, st): continue
            if 'beside' in st: beside(self.srv, st, lambda j, x: one(f'{i}_{j}', x)); continue
            one(i, st)
        if self.cut: return
        self.mid = None
        reply(mid, {'stopReason': 'end_turn'})

    def run(self):
        for line in sys.stdin:
            if not line.strip(): continue
            m = json.loads(line); method, mid, p = m.get('method'), m.get('id'), m.get('params') or {}
            if method is None:                                   # Taskuary answering our permission request
                if mid in self.waits: self.waits[mid][1] = m.get('result'); self.waits[mid][0].set()
                continue
            if method == 'initialize':
                reply(mid, {'protocolVersion': p.get('protocolVersion', 1), 'agentCapabilities': {'loadSession': True}, 'authMethods': [],
                            'agentInfo': {'name': 'fake-road', 'version': '0'}})
            elif method == 'session/new':
                self.sid = f'road-{os.getpid()}'; self.open(p, False); reply(mid, {'sessionId': self.sid})
            elif method in ('session/load', 'session/resume'):
                self.sid = str(p.get('sessionId') or ''); self.open(p, True); reply(mid, {})
            elif method == 'session/prompt' and ' '.join(str(b.get('text') or '') for b in p.get('prompt') or []).startswith('/rename '):
                log(ev='aside', args=['/rename'], wire=WIRE); reply(mid, {'stopReason': 'end_turn'})      # ...codex-acp's own command: no model, no turn
            elif method == 'session/prompt':
                self.mid = mid
                threading.Thread(target=self.turn, args=(mid, ' '.join(str(b.get('text') or '') for b in p.get('prompt') or [])), daemon=True).start()
            elif method == 'session/cancel':                     # ...his Stop: the turn ends there, whatever of it is still open
                if self.mid is not None: self.cut = True; reply(self.mid, {'stopReason': 'cancelled'}); self.mid = None
            elif mid is not None: reply(mid, {})


WIRE = 'acp' if '--acp' in ARGS else 'claude'
if __name__ == '__main__':
    if '--version' in ARGS: print('2.1.300 (Claude Code)'); sys.exit(0)
    if '--help' in ARGS: print('Usage: claude [options]\n  -p, --print\n  --setting-sources <sources>\n'); sys.exit(0)
    Acp().run() if WIRE == 'acp' else claude_cli()
