"""A VENDOR'S OWN REMOTE MCP SERVER IN YOUR AGENT CLI (the owner, 2026-11-08: "add more connections ... make them work well").

One road for every vendor that hosts an official MCP server: the card's Add registers it in the agent CLIs the owner has (Claude Code:
`claude mcp add --transport http --scope user <type> <url>`; Codex: `codex mcp add <type> --url <url>`) for his own terminal, and its Sign in
signs Taskuary in (oauth.py) - which every agent reaches the server through (connection, rpc) - and runs each CLI's own `mcp login`. The
owner's Add press is his word on the server in his own CLIs, so it is marked kept in the send filter (sendfilter.correct '*').

THE TABLE IS THE CATALOGUE: a card in connectorcatalog.json with `mcp: {url, docs}` rides this road - `docs` is the vendor's own page
the URL was read off - and its type is the CLI's server name. A new vendor is a catalogue row, no code. Video tools that also ship a skill
(videotools.py) build on this module. The Add / Sign in press is the owner's (guard.DENIED); the demo world reaches nothing.
"""
import json, time
from loguru import logger
from . import connectorcatalog

MCPS = {c['type']: (c['title'], c['mcp']['url']) for c in connectorcatalog.cards() if c.get('mcp')}    # type -> (title, url)
# A SERVER THAT TAKES A PERSONAL TOKEN (the owner, 2026-11-08: GitHub's, PagerDuty's, Smartsheet's, Wrike's - none signs in by OAuth for an
# agent CLI): the card holds the token as its secret, and Add writes it into Claude Code's own config as the header the vendor names
# (`claude mcp add ... --header`). Codex takes a bearer only from an environment variable it is started with, so these stay Claude Code's.
HEADERS = {c['type']: c['mcp']['header'] for c in connectorcatalog.cards() if (c.get('mcp') or {}).get('header')}
CLIS = {'claude': 'Claude Code', 'codex': 'Codex'}
SIGN_IN = {'claude': 'in a Claude Code terminal type /mcp and pick {n}', 'codex': 'run `codex mcp login {n}` once'}
# SIGN IN, ONE PRESS (the owner, 2026-11-08): both CLIs sign in to a server themselves - `<cli> mcp login <name>` opens the vendor's page in the
# browser and waits for its answer - so the card's press starts that, hidden, and the card reads the CLI's own record of it (signed_in)
LOGINS, LOGIN_WAIT = {}, 600          # (cli, name) -> (the login running, when it began)


def _which(c):
    from . import clis
    return clis.which(c) or ''
def add_argv(cli: str, exe: str, name: str, url: str, header: str = '') -> list:
    if cli == 'codex': return [exe, 'mcp', 'add', name, '--url', url]
    return [exe, 'mcp', 'add', '--transport', 'http', '--scope', 'user', name, url] + (['--header', header] if header else [])
def clis_for(t: str) -> tuple: return ('claude',) if t in HEADERS else tuple(CLIS)
def _card(store, t, cid=None):
    if not store: return None
    if cid is None: return store.get_connector_by_type(t, with_secret=True)
    row = store.get_connector(cid, with_secret=True)
    if not row or row['Type'] != t: raise ValueError('The connection changed. Reopen its card.')
    return row


def _token(store, t: str, cid=None) -> str:
    c = _card(store, t, cid) if t in HEADERS else None
    return (c or {}).get('Secret') or ''
def login_argv(cli: str, exe: str, name: str) -> list: return [exe, 'mcp', 'login', name]
def registered(name: str) -> dict:
    from . import sendfilter
    return {'claude': name in sendfilter.claude_servers(), 'codex': name in sendfilter.codex_servers()}
def signed_in(cli: str, name: str):
    """True / False by the CLI's own record, None where it cannot be read here. Claude Code keeps its MCP sign-ins in .credentials.json
    (`mcpOAuth`, each with its serverName - the macOS keychain instead, unread); Codex says it in `codex mcp list --json` (`auth_status`)."""
    try:
        if cli == 'claude':
            from .climodels import claude_home
            f = claude_home() / '.credentials.json'
            if not f.exists(): return None
            return any(isinstance(v, dict) and v.get('serverName') == name and v.get('accessToken')
                       for v in (json.loads(f.read_text(encoding='utf-8')).get('mcpOAuth') or {}).values())
        from . import spawn
        r = spawn.run([_which('codex'), 'mcp', 'list', '--json'], capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=30)
        row = next((x for x in json.loads(r.stdout or '[]') if x.get('name') == name), None)
        return bool(row) and str(row.get('auth_status') or '').lower() in ('o_auth', 'oauth', 'bearer_token')
    except Exception as e:
        logger.info(f'remotemcp: whether {cli} is signed in to {name} was not read: {e}'); return None


# TASKUARY HOLDS EVERY VENDOR'S SIGN-IN FOR THE AGENTS (the owner, 2026-12-08: "yes sign in the agents too, close the key-file hole"): a walled
# agent reads its own home, so a token written into its CLI's config was one any script there could use past every gate - and his own CLI's
# OAuth sign-in lives where the wall keeps it from them. So the card's token, or the sign-in his Sign in press makes for Taskuary (oauth.py),
# stays in Taskuary: each agent's config names the server at Taskuary's own door (/api/mcp?via=<type>, agenttools.relays), where a call is
# judged as any connector's is (server.tool_run, type mcp) - a read runs with the key, anything else is his card - and its key never leaves
def connection(store, connector_id) -> dict:
    """{url, headers} the vendor card `connector_id`'s server is reached by with Taskuary's own sign-in to it - its bearer renewed where it
    lapses (oauth.access) - else OAuthError saying the way on (his card's Sign in)."""
    from . import oauth
    c = store.get_connector(int(connector_id), with_secret=True) if str(connector_id or '').isdigit() else None
    if not c or c['Type'] not in MCPS: return {}
    t, tok = c['Type'], str(c.get('Secret') or '').strip()
    if t in HEADERS and not tok: raise oauth.OAuthError(f"{MCPS[t][0]} has no token on its card - paste it there (Connections -> {MCPS[t][0]})")
    k, _, v = (HEADERS[t].format(token=tok) if t in HEADERS else f'Authorization: Bearer {oauth.access(store, c)}').partition(':')
    return {'url': MCPS[t][1], 'headers': {k.strip(): v.strip()}}
def type_of(server: str) -> str:
    "The vendor card type a server's name stands for - its type, or for a second account its type and card number (held) - '' for any other server."
    t, _, n = str(server or '').rpartition('_')
    return server if server in MCPS else t if n.isdigit() and t in MCPS else ''


def held(store, tid=None) -> dict:
    """{server name: card} of the vendor cards task `tid`'s agent reaches through Taskuary: on, holding their sign-in, of those the task may use.
    Every account is a server of its own - the first, of the task's own profile where one is, by its type, each other with its card's number:
    one a type was kept, so of two accounts the second could be reached by no agent."""
    from .workstreams import may_use, own_first
    out = {}
    for c in own_first(store, tid, store.list_connectors()):
        if c['Type'] in MCPS and c.get('Active') and (c.get('HasSecret') or c.get('Secret')) and (tid is None or may_use(store, tid, c['ConnectorId'])):
            out[c['Type'] if c['Type'] not in out else f"{c['Type']}_{c['ConnectorId']}"] = c
    return out


def rpc(store, tid: int, t: str, m, run) -> dict | None:
    """One JSON-RPC message to the relay of vendor `t` for task `tid` (server.mcp_rpc ?via=): its tools listed with Taskuary's sign-in, and each
    call handed to `run` - the connector door (server.tool_run), whose gate decides: a read runs, anything else is his card."""
    from . import agenttools, mcp, oauth
    from .docsync import other_roads
    if not isinstance(m, dict) or 'id' not in m: return None                       # ...a notification
    i, meth, p = m.get('id'), m.get('method'), m.get('params') or {}
    ok, no = (lambda r: {'jsonrpc': '2.0', 'id': i, 'result': r}), (lambda n, w: {'jsonrpc': '2.0', 'id': i, 'error': {'code': n, 'message': w}})
    said = lambda w, bad=False: ok({'content': [{'type': 'text', 'text': w}], 'isError': bad})
    if meth == 'initialize': return ok({'protocolVersion': p.get('protocolVersion') or mcp.PROTOCOL, 'capabilities': {'tools': {}}, 'serverInfo': {'name': t, 'version': '1'},
                                        **({'instructions': f"The account of his connection {it['Name']}."} if (it := held(store, tid).get(t)) and it.get('Name') else {})})
    if meth == 'ping': return ok({})
    c = held(store, tid).get(t)
    name = MCPS.get(type_of(t), (t, ''))[0]
    said_no = lambda e: ' '.join(filter(None, [f'{name}: {e}', other_roads(store, c, tid)]))
    if not c: return no(-32001, f'{name} is not connected in Taskuary for this task - its card (Connections -> {name}) signs it in')
    if meth == 'tools/list':
        try:
            s = mcp._session({**connection(store, c['ConnectorId']), 'timeout': 60})
            return ok({'tools': s.list_tools()})
        except (oauth.OAuthError, RuntimeError, OSError, ValueError) as e: return no(-32002, said_no(e))
        except Exception as e: return no(-32002, f'{name} did not list its tools ({str(e)[:200]})')
    if meth != 'tools/call': return no(-32601, f'{meth} is not served here')
    try: connection(store, c['ConnectorId'])            # ...a sign-in that lapsed and would not renew is said with its fix, never made his card
    except oauth.OAuthError as e: return said(agenttools.answer(not_done=f"{p.get('name')} - not run: {said_no(e)}", next=f'his press of Sign in on its card (Connections -> {name}) signs Taskuary in again'), True)
    # ...ITS PLACE IN THE TASK'S LINE (agenttools.in_line): asked for while a card of its task waits, it waits here until that card is settled
    with agenttools.in_line(store, tid, agenttools.turn(store, tid), str(p.get('name') or 'the call')) as no:
        if no: return said(no, True)
        try: r = run({'type': 'mcp', 'connector_id': c['ConnectorId'], 'tool': str(p.get('name') or ''), 'tool_args': p.get('arguments') or {}, 'task_id': tid})
        except Exception as e: return said(str(getattr(e, 'detail', None) or e), True)              # ...the door's refusal, in its own words
    r = json.loads(r.body) if hasattr(r, 'body') else r
    if not isinstance(r, dict): return said(str(r))
    from . import gatewayhealth
    if not r.get('queued'): gatewayhealth.safe(gatewayhealth.system, tid, c['Type'], r.get('ok') is False, getattr(r, 'cause', None))
    if r.get('ok') is False: return said(str(r.get('error') or 'it failed'), True)
    return said(str(r['output']) if 'output' in r else str(r.get('says') or json.dumps(r)))


def signing_in(cli: str, name: str) -> bool:
    p, t0 = LOGINS.get((cli, name), (None, 0))
    if p is None or p.poll() is not None: return False
    if time.time() - t0 < LOGIN_WAIT: return True
    p.kill(); return False                                       # the browser page was left: the next press starts it again


def held_state(store, t: str, cid=None) -> dict:
    "Taskuary's own sign-in to the server, which every agent reaches it by - as the card draws it beside the CLIs' (videoSignIn.signState)."
    from . import oauth
    c = _card(store, t, cid)
    sp = oauth.spec(t) or {}
    signed = bool((oauth.bundle(c) if sp else {'access_token': (c or {}).get('Secret')}).get('access_token'))
    pending = bool(c) and any(f['cid'] == c['ConnectorId'] and time.time() - f['at'] < LOGIN_WAIT for f in list(oauth._FLOWS.values()))
    return {'here': True, 'added': True, 'signed_in': signed, 'signing_in': pending and not signed}


def sign_in_held(store, t: str, server: dict, opener=None, cid=None) -> str:
    "Taskuary's own sign-in to the server opened in his browser (oauth.start: the vendor's page, its answer back to this computer) -> the line said."
    import webbrowser
    from . import oauth
    c = _card(store, t, cid)
    if t in HEADERS or not c or connectorcatalog.by_type(t)['mcp'].get('terminal_only'): return ''
    held = held_state(store, t, cid)
    if held['signed_in'] or held['signing_in']: return ''
    try: url = oauth.start(store, c['ConnectorId'], server or {})
    except Exception as e: return f'Your agents (through Taskuary): sign-in did not start ({str(e)[:200]})'
    __import__('threading').Thread(target=opener or webbrowser.open, args=(url,), daemon=True).start()
    return 'Your agents (through Taskuary): sign-in opened in your browser'


def _run(argv, cwd=None, timeout=900) -> tuple:
    from . import spawn
    r = spawn.run(argv, cwd=cwd, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=timeout)
    return int(r.returncode or 0), ((r.stdout or '') + (r.stderr or '')).strip()


def state(store, t: str, cid=None) -> dict:
    "What the card shows: per CLI whether it is here, has the server, and is signed in to it - and what is still missing."
    from . import demo
    if t not in MCPS: raise ValueError(f'{t} has no remote MCP server')
    title, url = MCPS[t]
    out = {'type': t, 'title': title, 'url': url, 'docs': connectorcatalog.by_type(t)['mcp'].get('docs', ''), 'clis': {}, 'skill': None,
           'missing': [], 'sign_in': []}
    if demo.enabled(): return {**out, 'demo': True}          # the demo world shows nobody's machine
    on, tok = registered(t), t in HEADERS
    out['clis'] = {c: {'here': bool(_which(c)), 'added': on[c], 'signed_in': on[c] if tok else signed_in(c, t) if on[c] else False,
                       'signing_in': False if tok else signing_in(c, t)} for c in clis_for(t)}      # a token is its own sign-in
    out['sign_in'] = [SIGN_IN[c].format(n=t) for c, v in out['clis'].items() if v['added'] and not v['signed_in']]
    out['held'] = held_state(store, t, cid)
    if connectorcatalog.by_type(t)['mcp'].get('terminal_only') and not out['held']['signed_in']:
        out['terminal_only'] = True
        del out['held']
    if tok: out['token'] = True
    if not any(v['here'] for v in out['clis'].values()): out['missing'].append('Claude Code on this computer' if tok else 'Claude Code or Codex on this computer')
    if tok and not _token(store, t, cid): out['missing'].append('your token on this card')
    if out.get('held', {}).get('signed_in') and not any(v['here'] for v in out['clis'].values()):
        out['missing'] = []
    out['ready'] = not out['missing'] and all(v['added'] for v in out['clis'].values() if v['here'])
    return out


def register(store, t: str, actor: str = 'owner', run=None, cid=None) -> list:
    "Add the server to each CLI here that lacks it, and keep it for the send filter once one has it. One line said per CLI."
    from . import sendfilter
    run, said, st, tok = run or _run, [], state(store, t, cid), _token(store, t, cid)
    if t in HEADERS and not tok: return ['Paste your token on the card first - the server reads it on every call']
    for c, v in st['clis'].items():
        if not v['here'] or v['added']: continue
        rc, out = run(add_argv(c, _which(c), t, MCPS[t][1], HEADERS[t].format(token=tok) if tok else ''), None, 120)
        out = out.replace(tok, '…') if tok else out             # the CLI echoes the header it was given: the token is never said back
        said.append(f"{CLIS[c]}: {'added' if rc == 0 else f'did not add it ({out[-200:]})'}")
    if any(v['added'] for v in state(store, t, cid)['clis'].values()):
        sendfilter.correct(store, t, '*', 'keep', actor)       # its tools cannot be listed without the vendor's sign-in: the owner's Add keeps it
    return said


def finish(store, t: str, st: dict, said: list, actor: str, event: str, cid=None) -> dict:
    "The card turns on once everything answered; the press is audited; the card gets state() with `said`."
    if st.get('ready') and (c := _card(store, t, cid)) and not c.get('Active'):
        store.save_connector({'ConnectorId': c['ConnectorId'], 'Active': 1}, actor)
    store.audit('connector', 0, event, actor, detail={'type': t, 'said': said})
    return {**st, 'said': said}


def add(store, t: str, actor: str = 'owner', runner=None, cid=None) -> dict:
    "The card's Add press - the owner's only (guard.DENIED)."
    from . import demo
    if demo.enabled(): raise RuntimeError('This is the demo - nothing is installed here.')
    said = register(store, t, actor, runner, cid)
    return finish(store, t, state(store, t, cid), said, actor, 'mcp_tool_added', cid)


def sign_in(store, t: str, actor: str = 'owner', start=None, server=None, opener=None, cid=None) -> dict:
    """The card's Sign in press - the owner's only (guard.DENIED): Taskuary's own sign-in to the server, which every agent reaches it by
    (sign_in_held), and each CLI here that has the server and is not signed in to it runs its own `mcp login` - each opens the vendor's sign-in
    in the browser. Returns state() with `said`; the card asks again until it says signed in."""
    from . import demo, spawn
    if demo.enabled(): raise RuntimeError('This is the demo - nothing signs in here.')
    if t not in MCPS or t in HEADERS: raise RuntimeError(f'{t} has no sign-in of its own' if t not in MCPS else 'This card signs in with the token pasted on it')
    start = start or (lambda argv: spawn.popen(argv, stdin=spawn.subprocess.DEVNULL, stdout=spawn.subprocess.DEVNULL, outlive=True,
                                               stderr=spawn.subprocess.DEVNULL))
    said = [s] if (s := sign_in_held(store, t, server, opener, cid)) else []
    clis = state(store, t, cid)['clis']
    for c, v in clis.items():
        if not v['here'] or not v['added'] or v['signed_in'] or v['signing_in']: continue
        try: LOGINS[(c, t)] = (start(login_argv(c, _which(c), t)), time.time()); said.append(f'{CLIS[c]}: sign-in opened in your browser')
        except OSError as e: said.append(f'{CLIS[c]}: sign-in did not start ({e})')
    if not said: said.append('Add it first - there is nothing to sign in to yet' if not any(v['added'] for v in clis.values()) else
                             'The sign-in is open in your browser' if any(v['signing_in'] for v in [*clis.values(), held_state(store, t, cid)]) else 'Already signed in')
    store.audit('connector', 0, 'mcp_tool_sign_in', actor, detail={'type': t, 'said': said})
    return {**road(t).state(store, t, cid=cid), 'said': said}


def test(store, t: str, st: dict | None = None, cid=None) -> str:
    "The card's Test: what is in place, or what is still missing (raised, so the card shows it as a failure)."
    st = st or state(store, t, cid)
    if st.get('terminal_only'):
        raise RuntimeError(f"{st['title']} supports terminal access only. Check Claude Code or Codex on its card.")
    if st.get('held'):
        if not st['held']['signed_in']:
            raise RuntimeError(f"{st['title']} is not connected to Taskuary. Press Connect on its card.")
        return f"{st['title']} has a saved sign-in for Taskuary agents."
    if st['missing']: raise RuntimeError('still needs ' + '; '.join(st['missing']))
    have = [CLIS[c] for c, v in st['clis'].items() if v['added']] + ([st['skill']['name']] if st['skill'] and st['skill']['here'] else [])
    if not have: raise RuntimeError(f"{st['title']} is not installed yet. Press Install on its card.")
    return f"{st['title']} is ready in {', '.join(have)}" + (f" - to sign in, {' or '.join(st['sign_in'])}" if st['sign_in'] else '')


def road(t: str):
    "The module a tool card's Add / Sign in / Test runs on: videotools for a card that also ships a skill, this one for a bare server, else None."
    from . import videotools
    import sys
    return videotools if t in videotools.SKILLS else sys.modules[__name__] if t in MCPS else None
