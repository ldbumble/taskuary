"""WHAT A CARD'S HARNESS SENDS LEAVES THROUGH TASKUARY (the owner, 2026-11-26: SSNs and dates of birth masked "in everything that reaches the
model, including files the agent opens itself" - and nothing added to the gateway). A card's agent is the Codex CLI or OpenCode (harness.py),
and a file it reads with its own shell rode straight to the card's endpoint in the CLI's next request, past every door redact.py shuts.

So the harness is pointed HERE, a door on Taskuary's own server (server.card_relay), and this sends each request on to the card's endpoint
with its body scrubbed by the one mask (redact.scrub_body) and hands the answer back as it comes, byte for byte, stream and all.

It is no open proxy: it answers this computer alone (the route), a caller holding the card's own relay token (token) - which is what the
harness is handed in place of the card's key, so the key never enters the CLI's process at all - and it sends only to the address the
card's own calls go to (llm.endpoint), with the key from the store. A body it cannot read (compressed, not text) is refused, never sent."""
import asyncio, hashlib, hmac, json, re, secrets, threading, time, types
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from typing import NamedTuple

from loguru import logger

from . import redact

_OWN = secrets.token_bytes(32)          # keys the token where the server has none of its own (guard._key): this run's alone
# ITS OWN THREADS, NEVER THE APP'S: a request is held for as long as its model thinks (WAIT), and on the server's shared pool of forty a
# few agents streaming at once would leave no thread for a page's own reads. One per request in flight; past ROOM a request waits its turn
ROOM = 64
_POOL = ThreadPoolExecutor(max_workers=ROOM, thread_name_prefix='taskuary-relay')
WAIT = (15, 900)                        # seconds to connect, and between two bytes of an answer - a model thinking is not a dead line
# what is the connection's own, the caller's sign-in, or says how a body was packed: never carried across
_NOT_SENT = {'host', 'authorization', 'x-api-key', 'content-length', 'accept-encoding', 'connection', 'transfer-encoding', 'keep-alive', 'cookie',
             'x-taskuary-token', 'proxy-authorization', 'upgrade', 'te'}
_NOT_BACK = {'content-length', 'content-encoding', 'transfer-encoding', 'connection', 'keep-alive', 'set-cookie'}


def token(server: dict, cid) -> str:
    "What a card's harness signs in to the relay with: the server's own key over the card it is for - that card's road, nothing else."
    from . import guard
    return f'r1.{int(cid)}.' + hmac.new(guard._key(server, 'card relay') or _OWN, f'card:{int(cid)}'.encode(), hashlib.sha256).hexdigest()


def base(server: dict, cid) -> str:
    """The address a card's harness is pointed at: this server, on this computer - loopback wherever the server listens there (every
    address, or a loopback one), else the one address it is bound to, which the door takes from this computer alone (here)."""
    h = str(server.get('host') or '').strip()
    if h in ('0.0.0.0', '::', '') or h.lower() == 'localhost': h = '127.0.0.1'
    return f'http://{f"[{h}]" if ":" in h else h}:{server.get("port") or 7787}/relay/card-{int(cid)}'


def here(client: str, bound: str) -> bool:
    """Is the caller this computer: a loopback address, or - where the server listens on one address of its own and no loopback - that
    very address, which only a connection made on this computer comes from."""
    import ipaddress
    c = str(client or '').split('%')[0]
    try: return ipaddress.ip_address(c).is_loopback or (bool(bound) and ipaddress.ip_address(c) == ipaddress.ip_address(str(bound).split('%')[0]))
    except ValueError: return False


def signed(server: dict, cid, headers) -> bool:
    "Does the caller hold the card's relay token - as a Bearer token, or as the x-api-key an Anthropic client sends its key in?"
    h = {str(k).lower(): str(v) for k, v in dict(headers or {}).items()}
    a = h.get('authorization') or ''
    from . import guard
    return guard.token_matches(a[7:].strip() if a[:7].lower() == 'bearer ' else h.get('x-api-key') or '', token(server, cid))


def masked(body: bytes, headers) -> tuple:
    "(the body as it may leave, how many of its strings changed, the model it asks for). ValueError where it cannot be read - it is then not sent."
    if not body: return body, 0, ''
    if (enc := str((headers or {}).get('content-encoding') or '').strip().lower()) not in ('', 'identity'):
        raise ValueError(f'a body packed as {enc} cannot be read here - send it as it is')
    try: text = body.decode('utf-8')
    except UnicodeDecodeError: raise ValueError('a body that is not text cannot be read here') from None
    hits, model, said = [], '', []
    try:
        o = json.loads(text); model = str(o.get('model') or '') if isinstance(o, dict) else ''
        out = json.dumps(redact.scrub_body(_shell_said(_refusals(o, hits), said), hits), ensure_ascii=False, separators=(',', ':'))
    except ValueError: out = redact.scrub(text); hits += [''] * (out != text)
    return (out.encode('utf-8'), len(hits), model) if hits or said else (body, 0, model)       # nothing to take out: the caller's own bytes go


# ...AND ITS SHELL TOOL SAYS WHICH SHELL IT RUNS (walk 28, C: the card's agent ran `ls -la` and PowerShell refused it, on three tasks): the
# harness's own command tool names no shell, so its description gains the fact - the same words every turn, so the cached prefix holds
SHELL_TOOLS = ('exec_command', 'shell', 'local_shell')
def shell_fact() -> str:
    "Which shell a card's harness runs its commands in on this computer, as a fact."
    import os, sys
    if sys.platform == 'win32': return 'Commands run in Windows PowerShell on Windows.'
    return f"Commands run in {os.path.basename(os.environ.get('SHELL') or '') or 'sh'} on {'macOS' if sys.platform == 'darwin' else 'Linux'}."
def _shell_said(o, said: list):
    "Request `o` with its shell tool's description saying which shell runs it - `said` told where it was added."
    tools = o.get('tools') if isinstance(o, dict) else None
    if not isinstance(tools, list): return o
    fact = shell_fact()
    def one(t):
        if not (isinstance(t, dict) and t.get('name') in SHELL_TOOLS) or fact in str(t.get('description') or ''): return t
        said.append(t['name'])
        return {**t, 'description': f"{str(t.get('description') or '').rstrip()} {fact}".strip()}
    return {**o, 'tools': [one(t) for t in tools]}


# A TOOL'S ANSWER IS TASKUARY'S, NEVER THE HARNESS'S (walk 28, A1): a name the card's Codex had not listed came back to its model as Codex's own
# bare "unsupported call: mcp__taskuary__calendar", with no way on, and the agent told the owner his calendar was not connected. What a request
# carries as that answer goes on as Taskuary's one refusal (agenttools.no_tool); and a name the model spelt with the server's prefix reaches
# the harness as Taskuary lists it (named)
UNSUPPORTED = 'unsupported call: '
def _refusals(o, hits: list):
    "Request `o` with each harness refusal of a tool name in its input answered as Taskuary answers one - `hits` told of each."
    items = o.get('input') if isinstance(o, dict) else None
    if not isinstance(items, list): return o
    from .agenttools import no_tool
    def one(x):
        if not (isinstance(x, dict) and x.get('type') == 'function_call_output' and str(x.get('output') or '').startswith(UNSUPPORTED)): return x
        hits.append('output')
        n = str(x['output'])[len(UNSUPPORTED):].strip()
        return {**x, 'output': no_tool(n)}       # ...one of Taskuary's is there, never "no such tool"
    return {**o, 'input': [one(x) for x in items]}


_NAMED = re.compile(rb'("name"\s*:\s*")((?:[\w-]+\.)?(?:mcp__[\w-]+?__)\w+)(?=")')
def named(chunks, seen=None):
    """A model's answer as it streams, with each call of a Taskuary tool by a prefixed name (`mcp__taskuary__calendar`) named as Taskuary lists it
    (agenttools.bare) - line by line, so a name split across two chunks is still read whole. Every other byte goes as it came. `seen` is handed
    each whole line as it came."""
    from .agenttools import bare
    fix = lambda m: m[1] + bare(m[2].decode()).encode()
    held = b''
    for c in chunks:
        held += c
        if b'\n' not in held: continue
        whole, _, held = held.rpartition(b'\n')
        if seen: seen(whole)
        yield _NAMED.sub(fix, whole + b'\n')
    if held:
        if seen: seen(held)
        yield _NAMED.sub(fix, held)


def usage_of(text: bytes):
    """The token counts an answer states of itself - a stream's `response.completed` (or a chat stream's last chunk), or a whole answer's body
    - None where it states none."""
    got = None
    for ln in bytes(text or b'').splitlines() or [b'']:
        ln = ln.strip().removeprefix(b'data:').strip()
        if b'"usage"' not in ln: continue
        try: o = json.loads(ln)
        except ValueError: continue
        u = (o.get('response') or {}).get('usage') if isinstance(o.get('response'), dict) else o.get('usage')
        if isinstance(u, dict): got = u
    return got


# HOW AN ANSWER ENDED, AS ITS PROVIDER SAID IT: cut at the model's length limit - a chat stream's finish_reason, Anthropic's stop_reason, or a
# response left incomplete
_LENGTH = re.compile(rb'"finish_reason"\s*:\s*"length"|"stop_reason"\s*:\s*"max_tokens"|"incomplete_details"\s*:\s*\{\s*"reason"\s*:\s*"max_output_tokens"')


def _broke(line: bytes):
    "The error an answer's own stream names on `line` - a Responses `response.failed`, a Messages `error` event, a chat stream's - else None."
    if b'"error"' not in line: return None
    try: o = json.loads(line.strip().removeprefix(b'data:').strip())
    except ValueError: return None
    if not isinstance(o, dict): return None
    r = o.get('response')
    return o.get('error') or (r.get('error') if isinstance(r, dict) else None) or None
def _status(e) -> int:
    "The status a refusal of that error would have come with: its own number, else by the kind its provider names it - an endpoint's failure unless it says more."
    e = e if isinstance(e, dict) else {}
    if (n := next((int(v) for v in (e.get('status_code'), e.get('status'), e.get('code')) if str(v).isdigit() and 400 <= int(v) < 600), None)): return n
    kind = f"{e.get('type')} {e.get('code')}"
    return 429 if 'rate_limit' in kind else 400 if 'invalid' in kind or 'context_length' in kind else 502


def metered(store, cid: int, model: str, chunks, call=None, price: bool = True, typed=None):
    """`chunks` as they go, and when the answer has ended, what it cost kept on the card (_spent): priced from its own token counts and its
    model's published price (llm.priced) - a call nothing prices is kept as one, never a wrong total (not `price`: its cost is known, or it has
    none). `call`: its record, told where the answer was cut at a length limit (cut). A 200 WHOSE STREAM NAMED AN ERROR, OR BROKE PART-WAY, IS
    A CALL THAT FAILED, kept as one before its bytes go on (failure): kept as answered, the turn it ended had no reason to give. `typed`: that
    error as this endpoint's refusals are read."""
    import requests
    from . import llm
    lines = []
    def failed(e):
        if call: _heard(store, cid, 'POST', call.path, model, call.status, e, sid=call.sid)
    def seen(b):
        if (e := next(filter(None, map(_broke, b.splitlines())), None)): failed(typed(e) if typed else RuntimeError(json.dumps(e)))
        if b'"usage"' in b: lines.append(b)
        if call and call.ended is not None and _LENGTH.search(b): call.ended['length'] = True
    def keep(usage):
        try: _spent(store, cid, llm.priced(store, cid, model, usage))
        except Exception as e: logger.debug(f'relay: card {cid} call not priced - {e}')
    try: yield from named(chunks, seen)
    except requests.RequestException as e: failed(llm.NoAnswer(f'The AI stopped before it answered: the connection broke part-way ({type(e).__name__})')); raise
    finally:            # ...behind the answer's end, never before it: the price list may be read from the gateway first
        if price: threading.Thread(target=keep, args=(next(filter(None, (usage_of(b) for b in reversed(lines))), None),), daemon=True).start()


# WHAT EACH CALL CAME BACK AS, KEPT HERE (walk 27, 2026-11-28): a harness says every refusal in its own words - Codex turns any 500 into "We're
# currently experiencing high demand" - so the owner read "high demand" over a call the relay itself had failed to send (an exception it did
# not catch was a bare 500), and nothing said a budget used up. The relay is the one place that sees each call's real outcome: its status,
# the model asked for, the endpoint's own reason typed as every road types it (llm.refusal). A failed turn is said from this (failure), and
# the card rests on it as on a one-shot call (llm.rest)
KEEP = 40                               # a card's last calls kept - a turn's own, with room
_HEARD: dict = {}
_LOCK = threading.Lock()


# WHOSE CALL IT IS: a harness serves many tasks on one card, and names its conversation on every request it makes - as a header, and as the key
# its prompt is cached under. The task whose turn runs on that conversation is said here as its turn begins (gate.answerer); one named by neither
# is kept as nobody's, never guessed
_TASKS: dict = {}
_CACHED = re.compile(rb'"prompt_cache_key"\s*:\s*"([^"]{1,100})"')


def runs(sid, task_id) -> None:
    if sid and str(task_id or '').isdigit():
        with _LOCK:
            _TASKS.pop(str(sid), None); _TASKS[str(sid)] = int(task_id)
            while len(_TASKS) > 1000: _TASKS.pop(next(iter(_TASKS)))


def conversation_of(headers, body: bytes):
    return next((v for v in [*(str(v) for v in headers.values()), *(m.decode('utf-8', 'replace') for m in _CACHED.findall(body or b''))] if _TASKS.get(v)), None)
def task_of(headers, body: bytes): return _TASKS.get(conversation_of(headers, body))


def _named(store, cid: int, headers, body: bytes, model: str, r) -> None:
    "The gateway's own id of this call, kept with its task: what its side finds it by (store.gateway_call)."
    from . import aiusage
    try:
        if (i := aiusage.call_id(r.headers)): store.add_gateway_call(i, r.status_code, model, f'connector:{int(cid)}', task_of(headers, body))
    except Exception as e: logger.debug(f'relay: card {cid} call id not kept - {e}')


class Call(NamedTuple):
    at: float
    path: str
    model: str
    status: int
    error: Exception | None             # what the answer was, typed - None for one that answered
    sid: str | None = None              # the conversation it was made for (runs), None where the request named none
    ended: dict | None = None           # how its answer ended (metered)


def heard(cid) -> list: return list(_HEARD.get(int(cid)) or ())


def failure(cid, since: float, task_id=None) -> Exception | None:
    """Why card `cid`'s harness turn failed, by the relay's own record: the typed error of its last call since `since` - None where that answered.
    `task_id`: that task's own calls alone - a card serves many at once, and a neighbour's refusal was said as this one's reason."""
    calls = [c for c in heard(cid) if c.at >= since and (task_id is None or _TASKS.get(c.sid) == int(task_id))]
    return calls[-1].error if calls else None


def cut(sid, since: float) -> bool:
    "Was the last answer conversation `sid` got since `since` cut at its model's length limit, by its provider's own word?"
    with _LOCK: calls = [c for q in _HEARD.values() for c in q if sid and c.sid == str(sid) and c.at >= since and c.ended is not None]
    return bool(calls) and bool(sorted(calls, key=lambda c: c.at)[-1].ended.get('length'))


def _heard(store, cid: int, method: str, path: str, model: str, status: int, error: Exception = None, n: int = 0, sid: str = None, turn: bool = False) -> Call:
    call = Call(time.time(), path, model, status, error, sid, {} if turn else None)
    with _LOCK: _HEARD.setdefault(int(cid), deque(maxlen=KEEP)).append(call)
    why = f' - {" ".join(str(error).split())[:300]}' if error is not None else ''
    (logger.warning if error is not None else logger.info)(f'relay: card {cid} {method} /{path} model={model or "-"} -> {status}, {n} masked{why}')
    from . import llm
    try: llm.rest(store, f'connector:{int(cid)}', error)
    except Exception as e: logger.debug(f'relay: card {cid} rest not noted - {e}')
    return call


def _spent(store, cid: int, usd):
    """WHAT EACH CALL COST, ADDED UP PER CARD (walk 28: the gateway refuses /key/info to a virtual key, and the card showed no spend): the
    gateway's own x-litellm-response-cost on its answer (aiusage reads the same header on a one-shot call), else its price from its own
    token counts (metered) - kept as the card's running total, and a call nothing priced (None) as one more unpriced (llm.counted reads it)."""
    from . import llm
    try:
        with _LOCK:
            k = llm.SPENT.format(int(cid))
            kept = json.loads(store.get_setting(k) or '{}') or {}
            store.set_setting(k, json.dumps({'usd': round(float(kept.get('usd') or 0) + (usd or 0), 6), 'since': kept.get('since') or time.strftime('%Y-%m-%d'),
                                             **({'unpriced': int(kept.get('unpriced') or 0) + (usd is None)} if usd is None or kept.get('unpriced') else {})}), 'system')
    except Exception as e: logger.debug(f'relay: card {cid} cost not kept - {e}')


def _said(status: int, line: str) -> tuple:
    "A refusal in the shape both CLIs read an endpoint's own error in."
    return status, {'content-type': 'application/json'}, iter([json.dumps({'error': {'message': line, 'type': 'taskuary_relay', 'code': status}}).encode()]), lambda: None


def _refused(store, cid, method, path, model, status: int, line: str, error: Exception = None, sid: str = None) -> tuple:
    "A call the relay answers itself: kept as what it was, and said in the endpoint's shape."
    if error is None: error = RuntimeError(line); error.status_code = status
    _heard(store, cid, method, path, model, status, error, sid=sid)
    return _said(status, line)


def send(store, cid: int, method: str, path: str, query: str, headers, body: bytes) -> tuple:
    """(status, headers, the answer's bytes as they arrive, what closes it) of one request sent on to card `cid`'s own endpoint, masked.
    The address and the key are the card's, read here - nothing the caller sent chooses where this goes. Never a bare 500: whatever went
    wrong is kept and answered in words."""
    model = ''
    try:
        try: out, n, model = masked(body, headers)
        except ValueError as e: return _refused(store, cid, method, path, model, 415, f'Taskuary did not send this: {e}.')
        return _send(store, cid, method, path, query, headers, out, n, model)
    except Exception as e:
        logger.opt(exception=e).error(f'relay: card {cid} {method} /{path} failed in Taskuary - {type(e).__name__}: {e}')
        from . import llm
        line = f'Taskuary could not send the call on to the AI ({type(e).__name__}: {e})'
        return _refused(store, cid, method, path, model, 502, line, llm.ProviderDown(line))


def _send(store, cid, method, path, query, headers, out, n, model) -> tuple:
    import requests
    from . import aiusage, brainroute, harness, llm
    pick, sid = f'connector:{int(cid)}', conversation_of(headers, out)
    if harness._card(store, pick) is None: return _refused(store, cid, method, path, model, 404, 'This AI card is off or has no key - turn it on under Connections.', sid=sid)
    if '..' in path.split('/'): return _refused(store, cid, method, path, model, 400, 'That address is not one this card answers.', sid=sid)
    t, cfg, key = harness._cfg(store, cid, key=True)
    try: to, header, extra, _ = harness._provider(t, cfg); key = harness.sign_in(t, cfg, key)
    except (RuntimeError, ValueError) as e: return _refused(store, cid, method, path, model, 502, str(e), sid=sid)
    # ...A CARD RESTING ON ITS SPENT BUDGET IS NOT ASKED (llm._Cooling's rule, the harness's calls too): its line at once, nothing sent
    if (line := brainroute.spent(store, pick)): return _refused(store, cid, method, path, model, 422, line, llm.BudgetSpent(line), sid=sid)
    h = {k: v for k, v in headers.items() if k.lower() not in _NOT_SENT and k.lower() != header.lower()}
    h.update(extra); h['Accept-Encoding'] = 'identity'                    # the answer comes as its own bytes, and goes back as them
    if header: h[header] = key
    elif key: h['Authorization'] = f'Bearer {key}'
    url = f'{to}/{path}'
    if t == 'hipaa_ai' and method == 'POST':
        try:
            h = aiusage.gateway_headers(h.copy(), 'agent')()
            from . import gatewayhealth
            tagged = h.copy()
            gatewayhealth.attach(tagged, task_of(headers, out), store, cfg.get('gateway_health', True) is True)
            h = tagged
        except Exception:
            pass  # A diagnostic failure must leave the original request intact.
    # Forward once, even if the gateway has not yet returned the stream headers.
    try:
        r = requests.request(method, url + (f'?{query}' if query else ''), headers=h, data=out or None, stream=True,
                             timeout=WAIT, allow_redirects=False)
    except requests.RequestException as e:
        return _refused(store, cid, method, path, model, 502, "This AI card's address did not answer. Check the address on its card, then try again.", e, sid=sid)
    if method == 'POST': _named(store, cid, headers, out, model, r)
    back = {k: v for k, v in r.headers.items() if k.lower() not in _NOT_BACK}
    if r.status_code < 400:
        # ...the turn's own calls carry its tools: a harness names the conversation in a call of its own (a title) too, and how that ended is no turn's end
        call = _heard(store, cid, method, path, model, r.status_code, n=n, sid=sid, turn=b'"tools"' in (out or b''))
        if (usd := aiusage._usd(r.headers.get('x-litellm-response-cost'))): _spent(store, cid, usd)
        # ...a model's answer with no cost said on it is priced from what it says it used, once it has ended; any other call (a list) costs nothing
        typed = lambda e: llm.refusal(t, types.SimpleNamespace(status_code=_status(e), text=json.dumps({'error': e}), headers=r.headers, _taskuary_tries=1), url, model or str(cfg.get('model') or ''))
        return r.status_code, back, metered(store, cid, model, r.iter_content(chunk_size=None), call, price=not usd and method == 'POST' and bool(model), typed=typed), r.close
    # ...a refusal is read whole - an error is a few hundred bytes, never a stream - so its reason is kept, then handed back as the same bytes
    try: raw = r.content
    finally: r.close()
    got = types.SimpleNamespace(status_code=r.status_code, text=raw.decode('utf-8', 'replace'), headers=r.headers)
    _heard(store, cid, method, path, model, r.status_code, llm.refusal(t, got, url, model or str(cfg.get('model') or '')), n, sid)
    return r.status_code, back, iter([raw]), lambda: None


async def ask(*a) -> tuple:
    "send, for the server's loop: (status, headers, the answer as it arrives) - the request and every read of its answer on the relay's own threads."
    loop = asyncio.get_running_loop()
    status, headers, it, close = await loop.run_in_executor(_POOL, send, *a)

    async def chunks():
        # ...closed from here whichever way it ends - the answer's end, or a caller that hung up while a read still waits on its thread
        try:
            while (c := await loop.run_in_executor(_POOL, next, it, None)) is not None: yield c
        finally: close()
    return status, headers, chunks()
