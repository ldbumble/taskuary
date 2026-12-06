"""`taskuary` - start the local server and open the app. Everything lives in ~/.taskuary."""
import argparse, os, socket, subprocess, threading, webbrowser
import uvicorn
from .timewords import plural
from . import __version__, config, launchkey
from .sandbox import inside
try: import tomllib
except ImportError: import tomli as tomllib  # py3.10
try: import winreg as _winreg           # here, not in open_when_ready's thread, which must import nothing
except ImportError: _winreg = None


def _session_headers(srv: dict) -> dict:
    """The token - a session's TASKUARY_TOKEN overlays it (config._env_server), so inside one this is the
    agent's - and the session's proof that the task it names is its own (guard.owns_task)."""
    import os
    from .guard import TASK_ENV, TASK_HDR
    return {**({'X-Taskuary-Token': srv['token']} if srv.get('token') else {}),
            **({TASK_HDR: os.environ[TASK_ENV]} if os.environ.get(TASK_ENV) else {})}

def _port(value):
    try: return config.port_number(value)
    except ValueError as e: raise argparse.ArgumentTypeError(str(e)) from None

def public_url(host, port) -> str:
    """0.0.0.0 / :: are bind addresses, not a place a browser can go."""
    shown = '127.0.0.1' if host in ('0.0.0.0', '::') else host
    if ':' in shown and not shown.startswith('['): shown = f'[{shown}]'
    return f'http://{shown}:{port}'

def _busy(host, port):
    probe = '127.0.0.1' if host in ('0.0.0.0', '::') else host
    try:
        with socket.create_connection((probe.strip('[]'), port), timeout=0.2): return True
    except OSError: return False

def _is_taskuary(url):
    try:
        import requests
        r = requests.get(f'{url}/api/health', timeout=2)
        if r.status_code == 200 and (r.json() or {}).get('ok') is True: return True
        return requests.get(f'{url}/api/settings', timeout=2).status_code in (200, 401)
    except Exception:
        return False


def open_when_ready(url: str, wait, open_it=None):
    """Open the browser once the port ANSWERS, not on a timer.

    A fixed 1.2s sleep was always a guess and had become a wrong one by 15 seconds: uvicorn.run
    is handed the app as a STRING, so uvicorn performs the ~8s cold import itself (fastapi and
    pydantic, ~600 modules) and only then runs the lifespan. The browser therefore opened on a
    dead port and the owner got their browser's own "site can't be reached" (2026-09-09) - which
    no splash of ours can replace, because that page is Chrome's, not the app's.

    `wait` arrives already imported and this thread imports NOTHING, because uvicorn is importing
    taskuary.server on the main thread at the same moment. The first version imported urllib in
    here and deadlocked against urllib3's six shim over there: the port never opened, and the app
    the owner had just started sat there dead for as long as they left it (2026-09-09).

    If it never answers the browser still opens: degrade to the old behaviour, which at least
    shows the owner something, rather than to a window that never appears.
    """
    wait(url)
    (open_it or webbrowser.open)(url)

_UC = r'Software\Microsoft\Windows\Shell\Associations\UrlAssociations\http\UserChoice'

def _http_browser():
    """The registered http(s) browser's open command (Windows), or None. The file must go to THE BROWSER: handed to the
    shell, a .html opens in whatever owns that extension - an editor, on a developer's machine - and the app never opens."""
    if os.name != 'nt' or _winreg is None: return None
    try:
        with _winreg.OpenKey(_winreg.HKEY_CURRENT_USER, _UC) as k: prog = _winreg.QueryValueEx(k, 'ProgId')[0]
        with _winreg.OpenKey(_winreg.HKEY_CLASSES_ROOT, rf'{prog}\shell\open\command') as k: cmd = _winreg.QueryValueEx(k, '')[0]
    except OSError: return None
    return cmd if '%1' in str(cmd or '') else None

def _with_target(cmd: str, path: str) -> str:
    "The open command with the file in its %1 - quoted, unless the command quotes it or takes the rest as one argument."
    if '"%1"' in cmd: return cmd.replace('"%1"', f'"{path}"')
    return cmd.replace('%1', path if '--single-argument' in cmd else f'"{path}"')

def _open_private(url):
    """Open `url` in the browser - through an owner-only file when it carries a launch key, so the key is never on the
    browser's command line (launchkey.via_file), handed to the registered http browser itself.

    Residual risks: the file is readable by the owner's own account until it is spent, expired or cleared (a stranger's
    session is kept out of Taskuary's home by the floor). Where no browser can be named - off Windows, or a registry that
    says nothing usable - the keyed address goes to webbrowser.open as before, and sits on that command line for the
    seconds until the page spends it."""
    cmd = _http_browser() if '?k=' in url else None
    if not cmd: return webbrowser.open(url)
    from . import spawn
    try: spawn.bare(_with_target(cmd, str(launchkey.via_file(url, config.home() / 'launch'))), outlive=True)     # the owner's own browser
    except OSError: webbrowser.open(url)          # a stale registration - the browser uninstalled: still a window, as before

# STARTED WITH NO BROWSER (a container, a server): the address alone opens a page that is not signed in - it said only "Open Taskuary from
# its app, or run `taskuary --link`", and a Docker user had no app and no shell to run it in (the readiness review, 2026-11-14)
HEADLESS = ('No browser was opened, and the page signs in only from a link Taskuary hands out. For one, run `taskuary --link` (it works once, '
            'within two minutes) - in Docker: `docker compose exec taskuary taskuary --link`.')


def _open_keyed(url):
    "The browser this process's own server opens, with a one-time key so the page carries the owner token (launchkey, R29)."
    _open_private(launchkey.link(url))


# ── INSIDE A STRANGER'S SESSION (wave B, B1) ────────────────────────────────────────────────────────────────────────
# This process runs with the session's own rights, and every in-process road reads Taskuary's home: --prompts prints the
# owner's documents and mail, --link mints the owner's key, and config.load() falls back to config.toml's OWNER token the
# moment a session unsets its own. An owner's session already has full permissions, so this buys nothing there and stays
# as it was. A stranger's session runs only the agent commands that go over HTTP with its own task-bound token, where the
# server's STRANGER scope decides.
AGENT_ACTS = ('reply', 'reply_file', 'draft', 'draft_file', 'attach', 'item', 'tick', 'untick', 'done', 'note', 'waiting_on', 'reply_not_needed', 'withdraw_draft', 'board', 'learned', 'upvote', 'downvote', 'comment',
              'search', 'message', 'memory',        # ...and the owner's mail history and memory, which a stranger's task never reads
              'sign_form',                          # ...and the owner's signature, which never goes on a stranger's form
              'check_back',                         # ...and a wake of its own later, which a stranger's words never schedule
              'use_repo',                           # ...and which of the owner's checkouts it works in (repochoice)
              'browser',                            # ...and its browser opened on a page, which a link in a stranger's mail never is
              'hand_over',                          # ...and a step on that page handed to the owner
              'remember')                           # ...and a fact kept in the owner's memory, which a stranger's words never write
STRANGER_ACTS = AGENT_ACTS[:13]                     # ...the Hub, and the wall's other sessions' words, are not a stranger's to read or write
OWNER_ACTS = ('prompts', 'evalset', 'demo', 'link')
NO_TOKEN = ("not sent: this session has no token of its own (TASKUARY_TOKEN) - Taskuary's own is the owner's, and a "
            "session never borrows it. Restart the session from its task.")
def _flag(a): return '--' + a.replace('_', '-')

def _stranger_task(tid: int) -> bool:
    """Fail closed: a task whose origin cannot be read counts as a stranger's. READ, NEVER WRITTEN (his live app, 2026-11-23: inside Codex's
    sandbox the agent's commands cannot write the database, and opening the store runs its schema - so every Codex agent on his own task
    was refused the browser as "a stranger's task"): the origin the server keeps on the task (origin.of_task writes it), on a read-only open."""
    import sqlite3
    from pathlib import Path
    try:
        cx = sqlite3.connect(f"file:{Path(config.db_path()).as_posix()}?mode=ro", uri=True, timeout=5)
        try: r = cx.execute('SELECT Origin FROM task WHERE TaskId=?', (int(tid),)).fetchone()
        finally: cx.close()
        if r is not None and r[0]: return r[0] == 'stranger'
    except Exception: return True
    # ...an origin never stored yet is worked out as the server would (it writes it), and one that cannot be is a stranger's
    try:
        from . import origin
        from .store import SQLiteStore
        return origin.of_task(SQLiteStore(config.db_path()), tid)[0] == 'stranger'
    except Exception: return True

def session() -> tuple:
    """(is this an agent's session, the stranger's task it works - 0 when it names none - or None when it is the owner's).

    Any one marker Taskuary put in the environment makes it a session (launchkey.in_session). It is the OWNER's only when it
    proves so: the shared agent token, which a stranger's session never holds (R28), and a task that is not a stranger's.
    Anything less is a stranger's - a session that unset its task or its token is not taken at its word. The CLI's own
    markers (CLAUDECODE and kin) are not used: the owner's own Claude Code in a terminal sets them too."""
    import os
    from .guard import token_matches
    tok, tid = os.environ.get('TASKUARY_TOKEN') or '', os.environ.get('TASKUARY_TASK') or ''
    if m := launchkey.STRANGER_TOKEN.fullmatch(tok): return True, int(m[1])
    if not launchkey.in_session(): return False, None
    # ...INSIDE THE WALL the home is shut to it (sandbox.inside), so no token there was readable: the one it holds is the one it was handed,
    # every act goes over HTTP where the server's scope decides, and an in-process read of the home is the OS's to refuse
    if inside(): return True, (None if tok else int(tid) if tid.isdigit() else 0)
    try: shared = (config._read().get('server') or {}).get('agent_token')
    except Exception: shared = None
    if token_matches(tok, shared) and (not tid or tid.isdigit() and not _stranger_task(int(tid))): return True, None
    return True, int(tid) if tid.isdigit() else 0

def _acts(args) -> list:
    return [a for a in AGENT_ACTS if (getattr(args, a) is not None if a in ('reply', 'draft', 'done', 'search', 'message', 'memory') else bool(getattr(args, a)))]

def _refuse_outside(args):
    "SystemExit unless every command asked for is one a stranger's session may run - and at least one is (bare `taskuary` starts the app)."
    acts = _acts(args)
    bad = [_flag(f) for f in OWNER_ACTS if getattr(args, f) not in (None, False)] + [_flag(a) for a in acts if a not in STRANGER_ACTS]
    if acts and not bad: return
    raise SystemExit(f"taskuary: {', '.join(bad) or 'starting or opening the app'} refused - this is an agent session on a "
                     f"stranger's task, which reaches only its own task. It runs {', '.join(map(_flag, STRANGER_ACTS))}; the rest is the owner's.")

def _session_srv() -> dict:
    "Where the server is, and the SESSION's own token - config.toml's is the owner's, and a stranger's session must not borrow it."
    import os
    return {**(config._read().get('server') or {}), **config._env_server(), 'token': os.environ.get('TASKUARY_TOKEN') or ''}

def _post(path: str, body: dict, stranger, timeout: int = 60, hdr: dict = None):
    """POST to the running server as this session: (response, its JSON) - or None, said, when there is no server to reach
    or (a stranger's session) no token of its own. The owner's sessions keep config's token as they always did."""
    import requests
    srv = _session_srv() if stranger is not None else config.load()['server']
    if stranger is not None and not srv['token']: print(NO_TOKEN); return None
    host = '127.0.0.1' if srv.get('host') in ('0.0.0.0', '::', '', None) else srv['host']
    base = f"http://{host}:{srv.get('port') or 7787}"
    try:
        r = requests.post(f'{base}{path}', timeout=timeout, json=body, headers=_session_headers(srv) if hdr is None else hdr(srv))
        return r, (r.json() if r.headers.get('content-type', '').startswith('application/json') else {})
    except Exception as e:
        print(f'could not reach Taskuary at {base}: {e}'); return None


def _get(path: str, params: dict, stranger, timeout: int = 60):
    "GET from the running server as this session: (response, its JSON) - or None, said, as _post."
    import requests
    srv = _session_srv() if stranger is not None else config.load()['server']
    if stranger is not None and not srv['token']: print(NO_TOKEN); return None
    host = '127.0.0.1' if srv.get('host') in ('0.0.0.0', '::', '', None) else srv['host']
    base = f"http://{host}:{srv.get('port') or 7787}"
    try:
        r = requests.get(f'{base}{path}', timeout=timeout, params=params, headers=_session_headers(srv))
        return r, (r.json() if r.headers.get('content-type', '').startswith('application/json') else {})
    except Exception as e:
        print(f'could not reach Taskuary at {base}: {e}'); return None


def _history(args, stranger):
    """`taskuary --search` / `--message ID`: the owner's own mail and messages, read through the server (mailsearch.py) on this
    session's task - the way in, so an agent never writes code of its own to read a mailbox or the database."""
    import os, sys
    try: sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except (AttributeError, OSError): pass
    tid = os.environ.get('TASKUARY_TASK')
    if not str(tid).isdigit(): print('not in a Taskuary session - TASKUARY_TASK is not set, so there is no task to search for'); return
    if args.message is not None:
        from .mailsearch import message_id
        try: mid = message_id(args.message)
        except ValueError as e: print(f'not read: {e}'); return
        got = _get(f'/api/agent/messages/{mid}', {'task_id': int(tid)}, stranger)
    else: got = _get('/api/agent/messages', {'task_id': int(tid), 'words': args.search or '', 'sender': args.sender, 'subject': args.subject,
                                             'since': args.since, 'until': args.until, 'limit': args.limit}, stranger)
    if not got: return
    r, out = got
    if r.status_code != 200: print(f"not read: {out.get('detail') or r.text[:200]}"); return
    if args.message is None: print(out.get('says') or ''); return
    print(f"[{out['id']}] {out['when']} - {out['from']}\n{out['subject']}" + (f"\nto {out['to']}" if out.get('to') else '')
          + (f"\nthread {out['thread']}" if out.get('thread') else '') + f"\n\n{out.get('body') or ''}")
    # ...and its attachments by the id --sign-form takes: a refusal of a wrong id sends a shell agent here to find the right one
    if out.get('attachments'): print('\nATTACHMENTS:\n' + '\n'.join(f"attachment {x['id']} - {x.get('name') or 'file'}" for x in out['attachments']))
    rest = [m for m in out.get('messages') or [] if m['id'] != out['id']]
    if rest: print('\nTHE REST OF THE THREAD, oldest first:\n' + '\n'.join(f"[{m['id']}] {m['when']} - {m['from']}: {m['snippet']}" for m in rest))


def _memory(args, stranger):
    """`taskuary --memory [WHO]`: the owner's memory, looked up through the server on this session's task (memory.lookup). The server
    refuses a stranger's task."""
    import os, sys
    try: sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except (AttributeError, OSError): pass
    tid = os.environ.get('TASKUARY_TASK')
    if not str(tid).isdigit(): print('not in a Taskuary session - TASKUARY_TASK is not set, so there is no task to read the memory for'); return
    got = _get('/api/agent/memory', {'task_id': int(tid), 'about': args.memory or args.about or ''}, stranger)
    if not got: return
    r, out = got
    print(out.get('says') or '' if r.status_code == 200 else f"not read: {out.get('detail') or r.text[:200]}")


def _sign_form(args, stranger):
    """`taskuary --sign-form FILE|ATTACHMENT_ID [--form JSON]`: the sign_form tool for a CLI with no MCP - a PDF filled and signed with
    the owner's saved signature (handsign), into this task's folder and shown in the chat. This process reads a FILE and sends its
    bytes; the server never opens a path it is handed. Nothing is sent: --reply ... --attach the signed copy for the owner's Send."""
    import base64, json, os, sys
    try: sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except (AttributeError, OSError): pass
    tid = os.environ.get('TASKUARY_TASK')
    if not str(tid).isdigit(): print('not in a Taskuary session - TASKUARY_TASK is not set, so there is no task to sign for'); return
    try: spec = json.loads(args.form or '{}')
    except ValueError as e: print(f'not signed: --form is not JSON ({e})'); return
    body = {'task_id': int(tid), 'agent': os.environ.get('TASKUARY_AGENT') or 'agent', **{k: spec[k] for k in ('fields', 'sign', 'date') if k in spec}}
    src = str(args.sign_form).strip()
    if src.isdigit() and not os.path.isfile(src): body['attachment'] = int(src)
    else:
        try: body.update(name=os.path.basename(src), data=base64.b64encode(open(src, 'rb').read()).decode())
        except OSError as e: print(f'not signed: cannot read {src}: {e.strerror or e}'); return
    got = _post('/api/agent/sign-form', body, stranger, timeout=120)
    if not got: return
    r, out = got
    print(out.get('says') or out if r.status_code == 200 else f"not signed: {out.get('detail') or r.text[:200]}")


def main():
    ap = argparse.ArgumentParser(prog='taskuary', description='Your AI work partner. Mail, chats and tickets become one list in the right order; '
                                 'your agents do the work, and nothing goes out until you approve. Free, open source, runs on your computer.')
    ap.add_argument('--host', help='override [server].host (0.0.0.0 to listen on all interfaces)')
    ap.add_argument('--port', type=_port, help='override [server].port')
    ap.add_argument('--no-browser', action='store_true', help="don't open a browser tab when the server starts")
    ap.add_argument('--link', action='store_true', help='print a one-time address that opens the running app signed in, for a browser you open yourself')
    ap.add_argument('--debug', action='store_true', help='verbose console logging (requests, report runs, errors)')
    ap.add_argument('--version', action='version', version=f'taskuary {__version__}')
    # "what is actually in the prompt?" had no answer short of reading the code that builds it,
    # which is not a reasonable thing to ask of the person whose judgement is being automated
    ap.add_argument('--prompts', nargs='?', const='', metavar='MESSAGE_ID',
                    help='print the triage, reply and coding-agent prompts for a real item on '
                         'this machine - every block labelled with the document or table it '
                         'came from - then exit. Optionally for one message id.')
    # "is the triage right?" is a rate, and nothing measured it: build the labelled cases out of
    # the owner's own verdicts, score the configured classifier over them, or export a set that
    # can leave the machine (people and prose removed) - see evalset.py
    ap.add_argument('--evalset', choices=['build', 'share', 'evaluate', 'ablate', 'jev'], metavar='ACTION',
                    help='triage dataset: build (labelled cases from your verdicts -> ~/.taskuary/eval), '
                         'evaluate (score the configured AI over them), ablate (score with and without memory), '
                         'share (anonymised copy for tests/data)')
    # THE WALL (blackboard.py). An agent working in a terminal has a shell and no API token, so
    # this is how it talks to the next agent: two flags, no arguments it has to be told - the
    # session puts its own name, task and checkout in the environment.
    # try-it-out in one command: a throwaway home, a world of invented work, and every door
    # to the outside nailed shut (demo.py). This is what /demo on the website runs.
    ap.add_argument('--demo', action='store_true',
                    help='run a DEMO instance: invented data, a scripted AI, replayed coding '
                         'sessions, and nothing that can reach a real system')
    ap.add_argument('--board', action='store_true',
                    help='print the agent wall for this checkout - what the agents before you left here')
    ap.add_argument('--all', action='store_true',
                    help='with --board: the whole wall, including days already folded into a summary')
    ap.add_argument('--note', metavar='TEXT',
                    help='leave a line on the wall for the next agent (see --kind)')
    ap.add_argument('--kind', default='note', metavar='KIND',
                    help='wall: working | note | blocked | ready | done; Hub: new_idea | '
                         'technical_solve | howto | gotcha | decision | system | people')
    # ...and how a session ENDS itself. The Done button was the only way a finished task ever
    # produced its report and its reply, so an agent that finished at 2am and a person who never
    # opened the tab left the sender with nothing (selfclose.py).
    # THE HANDBOOK (handbook.py). The wall is what the next hour needs; this is what next month
    # needs - and it is the difference between a company whose know-how lives in its people and
    # one a new agent can be plugged into.
    ap.add_argument('--learned', metavar='TEXT',
                    help='write one hard-earned discovery or developed company idea into the Hub. '
                         'Use only after substantial investigation/reasoning; never routine output or '
                         'what you did. See --topic, --kind and --body.')
    ap.add_argument('--topic', default='', metavar='TOPIC',
                    help='with --learned: which shelf it goes on - a repository, a system, a part of '
                         'the business. Defaults to the checkout you are in.')
    ap.add_argument('--body', default='', metavar='TEXT',
                    help='with --learned: the two or three sentences under the title - the fact, why it '
                         'is so, and what to do about it')
    ap.add_argument('--why-earned', default='', metavar='TEXT',
                    help='with --learned: what substantial investigation, tests, comparison, or reasoning earned this Hub post')
    # ...and how agents keep it honest: agree, disagree, add. One vote per agent per entry, and an
    # entry the room votes below zero leaves the Hub and every later seed prompt.
    ap.add_argument('--upvote', type=int, metavar='ID', help='this Hub entry held up - agree with it (a hub_search gives each entry its id)')
    ap.add_argument('--downvote', type=int, metavar='ID', help='this Hub entry is wrong or stale - say why with --body')
    ap.add_argument('--comment', type=int, metavar='ID', help='add to a Hub entry without re-posting it: the text goes in --body')
    ap.add_argument('--done', metavar='SUMMARY', nargs='?', const='',
                    help='finish the task this session is working: close it and file the report from '
                         'this transcript. Save the reply the sender gets first (--reply) - one owed and not '
                         'saved is asked of you. Give one sentence on what you did '
                         'or found. Do not run this while waiting on the owner.')
    # ...and how it WAITS on somebody else (waiton.py): their reply brings the task back to the owner, with Continue
    ap.add_argument('--waiting-on', metavar='WHO',
                    help='only this person (a name or an address) can answer what you need: the task waits on them, and '
                         'their reply brings it back to the owner, who continues this session with it. Ask them with '
                         '--draft or --reply first; this sends nothing. Not for the owner - ask them here.')
    ap.add_argument('--no-reply', action='store_true',
                    help='with --done: nobody should hear back (the owner said not to answer, or there is nothing '
                         'for the sender) - the task closes with no reply drafted, and your sentence says why'),
    ap.add_argument('--reply', metavar='TEXT',
                    help="write the reply a person on this task will get, in your own words - it becomes a pending reply for the owner "
                         "to approve (you are not sending it), and finishing keeps it instead of redrafting. Say who it is to with --to "
                         "(their name or address) - without it, it answers the newest mail on the task. Use - to read it from stdin.")
    ap.add_argument('--reply-file', metavar='PATH', help='--reply, read from a file (for a long or multi-line reply)')
    ap.add_argument('--reply-not-needed', metavar='WHY', help='the reply waiting on this task is no longer needed (someone else answered, '
                                                             'the owner already did) - say why in one line. The draft is put down, '
                                                             "kept under Not sent; nothing is sent or deleted.")
    ap.add_argument('--withdraw-draft', metavar='WHY', help='the reply draft waiting on this task no longer answers the newest message - '
                                                           'take it off the table, why in one line. It is kept under Not sent; nothing is sent.')
    ap.add_argument('--hand-over', metavar='WHAT', help="a step on your browser's page only the owner can do (a sign-in, a code, a robot check, "
                                                      "paying): Taskuary does it itself where it can, else hands him one card; go on with the job")
    ap.add_argument('--site', default='', help="with --hand-over: the site's domain, for a sign-in")
    ap.add_argument('--follow-up', action='store_true',
                    help='with --reply: the owner asked you for ANOTHER message after your reply already went - it is saved as a '
                         'follow-up to it. Without this, a second reply to a message already answered (nothing new from them) is refused.')
    ap.add_argument('--attach', action='append', default=[], metavar='PATH',
                    help='a file that goes with --reply or --draft (repeat for more). If your words say "attached", attach it - '
                         'otherwise the mail goes out without it. Alone, it adds the file to the reply already saved.')
    # ...and the emails that close a task (slots.py): its checklist lines marked "-> email to" name them
    ap.add_argument('--draft', metavar='TEXT', help="write one of the emails that closes this task (its checklist names them) - "
                                                    "pending for the owner to approve; use with --slot or --to. Use - for stdin.")
    ap.add_argument('--draft-file', metavar='PATH', help='--draft, read from a file')
    ap.add_argument('--slot', default='', help='the checklist slot this email fills (the id after --slot in your checklist)')
    ap.add_argument('--to', default='', help='who it goes to: with --draft, when no slot names them; with --reply, the person on this '
                                             'task you are answering or asking (a name or address)')
    ap.add_argument('--then', default='', help='with --reply or --draft: your own step after his press, if any')
    ap.add_argument('--answers', type=int, metavar='N', help='with --reply: the message number (#N) of the mail it replies to - the one that holds '
                                                         'the ask, or an earlier mail when that is the right next step')
    ap.add_argument('--only', action='store_true', help="with --reply: to that mail's sender alone, nobody copied (something sensitive)")
    ap.add_argument('--cc', action='append', default=None, metavar='ADDRESS', help='who else is copied (repeat for more): with --reply, instead of the thread; with --draft, on that email')
    ap.add_argument('--guessed', action='append', default=None, metavar='ADDRESS', help='with --draft: an address on it you guessed (none on record) - the card says so')
    ap.add_argument('--why-to', default='', metavar='LINE', help='with --reply: one line on why it goes to whom it goes, when it is not the plain reply all')
    ap.add_argument('--subject', default='', help="the subject line; with --remember, what the fact is about in a few words (\"meeting hours\") - "
                                                  'the same subject as a line it corrects, which it then replaces')
    # ...and a BATCH's items (batch.py): one finding per item, as the agent finishes each
    ap.add_argument('--item', type=int, metavar='N', help='in a batch: report on item N (with --result, and --overlap/--settled)')
    ap.add_argument('--result', default='', metavar='TEXT', help="with --item: what it is, whether it is right, what you propose")
    ap.add_argument('--overlap', default='', metavar='TEXT', help='with --item: the other item it duplicates, conflicts with or needs')
    ap.add_argument('--settled', action='store_true', help='with --item: nothing is left for the owner to do on it')
    ap.add_argument('--propose', default='', choices=['', 'merge', 'close', 'changes'], help='with --item: what should happen to it')
    # ...and the task's to-dos (the owner, 2026-10-22): the session ticks the ones it finishes, by the id in brackets after each
    ap.add_argument('--tick', metavar='ID', help="tick one of this task's to-dos you finished - the id in brackets after it in your checklist")
    ap.add_argument('--untick', metavar='ID', help='take back a tick you made by mistake')
    # ...and its own follow-up on the task (checkback.py, the owner 2026-11-05): woken then with the note as its next turn
    ap.add_argument('--check-back', nargs=2, metavar=('WHEN', 'WHAT'), help='wake this task\'s agent at WHEN ("tomorrow 9am", "in 2 days", '
                    '"2026-11-12") to verify WHAT - a payment that should clear, a reply due by a date; one per task, a new one replaces it')
    ap.add_argument('--remember', metavar='FACT', help="keep a fact the owner told you in this chat that holds beyond this task (who handles "
                    'what now, what they care about), in their words - in their memory at once, for triage, every agent and the Assistant')
    ap.add_argument('--about', metavar='WHO', default='', help='with --remember: the person the fact is about (a name or address), not the owner himself; '
                                                         'with --memory: look up what is kept about them')
    ap.add_argument('--signature', action='store_true', help='with --remember: FACT is how the owner signs - the block under every email he sends; '
                                                             'it becomes his saved signature')
    # ...and the checkout it works in, for a CLI without the use_repo tool (repochoice.py, the owner 2026-11-06)
    ap.add_argument('--use-repo', nargs='+', metavar=('NAME_OR_PATH', 'WHY'), help="work this task in that git checkout - a repository from "
                    'your REPOSITORIES list or a folder - and say why in a few words; the task records it')
    ap.add_argument('--search', metavar='WORDS', nargs='?', const='',
                    help="search the owner's own mail and messages in Taskuary - with --from, --subject, --since, --until - "
                         'and print each hit: its id, when, who, subject, thread and a snippet')
    ap.add_argument('--from', dest='sender', default='', metavar='WHO', help='with --search: the sender, a name or an address; with --draft, the connected mailbox it is sent FROM')
    ap.add_argument('--since', default='', metavar='YYYY-MM-DD', help='with --search: sent on or after this day')
    ap.add_argument('--until', default='', metavar='YYYY-MM-DD', help='with --search: sent on or before this day')
    ap.add_argument('--limit', type=int, default=20, help='with --search: how many hits at most')
    ap.add_argument('--message', metavar='ID', help='print one message from --search in full, with its thread (m1073 or 1073)')
    # ...and a form a mail brought (handsign.py): filled and signed with the owner's saved signature, for their Send
    ap.add_argument('--sign-form', metavar='PDF', help="fill and sign a PDF form with the owner's saved signature - a PDF file, or the id of an "
                                                       "attachment on this task; with --form. The signed copy lands in your task folder and shows in "
                                                       "the chat: attach it to --reply for the owner's Send, never send it yourself.")
    ap.add_argument('--form', metavar='JSON', help='with --sign-form: {"fields": {name: value}, "sign": {"field": name} or {"near": "Parent '
                                                   'signature"} or {"page": 1, "box": [x, y, width, height]}, "date": true or a field name}')
    ap.add_argument('--memory', metavar='WHO', nargs='?', const='',
                    help="print the owner's memory - what they said, the facts, what they confirmed of what was learned - all of it, or about one person")
    ap.add_argument('--guide', metavar='TOPIC', help="print one of Taskuary's how-tos for an agent - browser, number (guides.py)")
    ap.add_argument('--browser', metavar='URL', help="open this task's browser on a page - for an agent whose own shell cannot launch one; then drive it with agent-browser")
    args = ap.parse_args()
    # ...static text, nothing of the owner's in it: any session may read one, before any server or task is asked for
    if args.guide is not None:
        from . import guides
        try: print(guides.read(args.guide))
        except ValueError as e: raise SystemExit(f'taskuary: {e}')
        return
    agent, stranger = session()
    if stranger is not None: _refuse_outside(args)
    if args.demo:
        import os
        from . import demo, spawn
        os.environ[demo.FLAG] = '1'
        # a throwaway home, so a demo can never be pointed at somebody's real database by accident - and gone when the demo ends (own_temp)
        if not os.environ.get('TASKUARY_HOME'): os.environ['TASKUARY_HOME'] = spawn.own_temp('taskuary-demo-')
        print(f'demo mode: invented data in {os.environ["TASKUARY_HOME"]}, nothing can reach a real system')
    # --done goes over HTTP, unlike --note. A note is a database row and any process can write
    # one; ENDING a task needs the live session's scrollback, which exists only inside the
    # running server - this process would find no transcript and wrap an empty one.
    # first, so `--reply "..." --waiting-on Erin` both asks and waits - the reply branch below ends the command
    if args.waiting_on:
        import os, sys
        try: sys.stdout.reconfigure(encoding='utf-8', errors='replace')
        except (AttributeError, OSError): pass
        tid = os.environ.get('TASKUARY_TASK')
        if not str(tid).isdigit(): print('not in a Taskuary session - TASKUARY_TASK is not set, so there is no task to wait on'); return
        got = _post('/api/agent/waiting', {'task_id': int(tid), 'who': args.waiting_on, 'agent': os.environ.get('TASKUARY_AGENT') or 'agent'}, stranger)
        if not got: return
        r, out = got
        print(f"the task waits on {args.waiting_on}; their reply brings it back to the owner." if out.get('ok')
              else f"not recorded: {out.get('why') or out.get('detail') or r.text[:200]}")
        if not (args.reply is not None or args.reply_file or args.draft is not None or args.draft_file or args.attach): return
    if args.reply is not None or args.reply_file or args.draft is not None or args.draft_file or args.attach:
        import os, sys
        try: sys.stdout.reconfigure(encoding='utf-8', errors='replace')
        except (AttributeError, OSError): pass
        tid = os.environ.get('TASKUARY_TASK')
        if not str(tid).isdigit():
            print('not in a Taskuary session - TASKUARY_TASK is not set, so there is no task to reply on')
            return
        drafting = args.draft is not None or bool(args.draft_file)
        path, flag = (args.draft_file, args.draft) if drafting else (args.reply_file, args.reply)
        if path:
            try: text = open(path, encoding='utf-8').read()
            except (OSError, UnicodeDecodeError) as e:
                print(f'not saved: cannot read {path}: {getattr(e, "strerror", None) or e}'); return
        else: text = sys.stdin.read() if flag == '-' else flag or ''
        import base64
        files = []
        for a in args.attach:
            try: files.append({'name': os.path.basename(a), 'data': base64.b64encode(open(a, 'rb').read()).decode()})
            except OSError as e: print(f'not saved: cannot read {a}: {e.strerror or e}'); return
        who = os.environ.get('TASKUARY_AGENT') or 'agent'
        got = (_post('/api/agent/draft', {'task_id': int(tid), 'text': text, 'to': args.to, 'subject': args.subject, 'slot': args.slot,
                                          'agent': who, 'files': files, 'cc': args.cc or [], 'mailbox': args.sender,
                                          'guessed': args.guessed or [], 'then': args.then}, stranger) if drafting
               else _post('/api/agent/reply', {'task_id': int(tid), 'text': text, 'agent': who, 'files': files, 'follow_up': args.follow_up,
                                                'to': args.to, 'answers': args.answers, 'only': args.only, 'cc': args.cc, 'why_to': args.why_to,
                                                'then': args.then}, stranger))
        if not got: return
        r, out = got
        # ...saying to WHOM it was saved: "reply saved" alone let a question meant for one requester sit as an answer to another (2026-11-02)
        to = f" to {out['to']}" if not drafting and out.get('to') else ''
        # ...and HOW IT IS SPOKEN OF, said where a coding agent hears it - the chat agent's draft tools answer the same sentence (the recorded
        # coding walk, 2026-11-12: told "waiting on the owner to approve and send it", it said so over the card, and again the turn after)
        from .selfclose import card_said
        if text or not out.get('ok'): print(out.get('says') or ("saved on the task as its result." if out.get('saved') == 'result'
                                            else f"{'email' if drafting else 'reply'}{to} {'sent' if out.get('sent') else 'saved on the task'}. {card_said(out, files)}" if out.get('ok')
                                            else f"not saved: {out.get('why') or out.get('detail') or r.text[:200]}"))
        if out.get('ok') and out.get('people'):
            print(f"this task has more than one person on it ({', '.join(out['people'])}) - if it is meant for someone else, save it again with --to <name or address>")
        if out.get('attached'): print('attached: ' + ', '.join(out['attached']))
        for w in out.get('not_attached') or []: print(f'NOT attached - {w}')
        if out.get('tell'): print(out['tell'])
        # ...and a To left empty for want of an address, as the draft tool says it (slots.to_missing): "email saved" alone hid it
        if out.get('to_missing'): print(out['to_missing'])
        return
    if args.item is not None:
        import os, sys
        try: sys.stdout.reconfigure(encoding='utf-8', errors='replace')
        except (AttributeError, OSError): pass
        tid = os.environ.get('TASKUARY_TASK')
        if not str(tid).isdigit(): print('not in a Taskuary session - TASKUARY_TASK is not set, so there is no batch to report on'); return
        if not args.result.strip(): print('nothing reported - say what you found with --result'); return
        got = _post('/api/agent/item', {'task_id': int(tid), 'item': args.item, 'result': args.result, 'overlap': args.overlap,
                                        'settled': bool(args.settled), 'propose': args.propose,
                                        'agent': os.environ.get('TASKUARY_AGENT') or 'agent'}, stranger)
        if not got: return
        r, out = got
        print(f"item {args.item}: {'settled' if out.get('state') == 'done' else 'waiting on the owner'}" if out.get('ok')
              else f"not saved: {out.get('why') or out.get('detail') or r.text[:200]}")
        return
    if args.reply_not_needed:
        import os, sys
        try: sys.stdout.reconfigure(encoding='utf-8', errors='replace')
        except (AttributeError, OSError): pass
        tid = os.environ.get('TASKUARY_TASK')
        if not str(tid).isdigit(): print('not in a Taskuary session - TASKUARY_TASK is not set, so there is no reply to mark'); return
        got = _post('/api/agent/not-needed', {'task_id': int(tid), 'why': args.reply_not_needed, 'agent': os.environ.get('TASKUARY_AGENT') or 'agent'}, stranger)
        if not got: return
        r, out = got
        print("marked not needed - the draft is put down, kept under Not sent." if out.get('ok')
              else f"not marked: {out.get('why') or out.get('detail') or r.text[:200]}")
        return
    if args.hand_over:
        import os
        tid = os.environ.get('TASKUARY_TASK')
        if not str(tid).isdigit(): print('not in a Taskuary session - TASKUARY_TASK is not set, so there is no page to hand over'); return
        got = _post('/api/agent/hand-over', {'task_id': int(tid), 'what': args.hand_over, 'site': args.site}, stranger)
        if not got: return
        r, out = got
        print(out.get('says') if out.get('ok') else f"not handed over: {out.get('why') or out.get('detail') or r.text[:200]}")
        return
    if args.withdraw_draft:
        import os, sys
        try: sys.stdout.reconfigure(encoding='utf-8', errors='replace')
        except (AttributeError, OSError): pass
        tid = os.environ.get('TASKUARY_TASK')
        if not str(tid).isdigit(): print('not in a Taskuary session - TASKUARY_TASK is not set, so there is no draft to withdraw'); return
        got = _post('/api/agent/withdraw-draft', {'task_id': int(tid), 'why': args.withdraw_draft, 'agent': os.environ.get('TASKUARY_AGENT') or 'agent'}, stranger)
        if not got: return
        r, out = got
        print("withdrawn - the draft is kept under Not sent; nothing was sent." if out.get('ok')
              else f"not withdrawn: {out.get('why') or out.get('detail') or r.text[:200]}")
        return
    if args.browser:
        import os, sys
        try: sys.stdout.reconfigure(encoding='utf-8', errors='replace')      # the browser's own words may not be in the console's code page
        except (AttributeError, OSError): pass
        tid = os.environ.get('TASKUARY_TASK')
        if not str(tid).isdigit(): print('not in a Taskuary session - TASKUARY_TASK is not set, so there is no task to open a browser for'); return
        sid = os.environ.get('TASKUARY_SID') or (os.environ.get('AGENT_BROWSER_SESSION') or '')[3:]
        got = _post('/api/agent/browser', {'task_id': int(tid), 'url': args.browser, 'sid': sid}, stranger, timeout=90)
        if not got: return
        r, out = got
        print(f"the browser is open on {out.get('url')} - go on with agent-browser (snapshot -i -c, click, read); do not open it again" if out.get('ok')
              else f"the browser did not open: {out.get('detail') or r.text[:200]}")
        return
    if args.remember:
        import os, sys
        try: sys.stdout.reconfigure(encoding='utf-8', errors='replace')
        except (AttributeError, OSError): pass
        tid = os.environ.get('TASKUARY_TASK')
        if not str(tid).isdigit(): print('not in a Taskuary session - TASKUARY_TASK is not set, so there is no task the owner told you this on'); return
        got = _post('/api/agent/remember', {'task_id': int(tid), 'note': args.remember, 'subject': args.subject, 'about': args.about, 'signature': args.signature,
                                            'agent': os.environ.get('TASKUARY_AGENT') or 'agent'}, stranger)
        if not got: return
        r, out = got
        print(out.get('says') if out.get('ok') else out.get('detail') or f'not kept: {r.text[:200]}')
        return
    if args.check_back:
        import os, sys
        try: sys.stdout.reconfigure(encoding='utf-8', errors='replace')
        except (AttributeError, OSError): pass
        tid = os.environ.get('TASKUARY_TASK')
        if not str(tid).isdigit(): print('not in a Taskuary session - TASKUARY_TASK is not set, so there is no task to check back on'); return
        when, what = args.check_back
        got = _post('/api/agent/check-back', {'task_id': int(tid), 'when': when, 'what': what, 'agent': os.environ.get('TASKUARY_AGENT') or 'agent'}, stranger)
        if not got: return
        r, out = got
        print(f"check-back set for {out.get('when')}: {out.get('what')} - you are woken on this task then" if out.get('ok')
              else f"not set: {out.get('detail') or r.text[:200]}")
        return
    if args.use_repo:
        import os, sys
        try: sys.stdout.reconfigure(encoding='utf-8', errors='replace')
        except (AttributeError, OSError): pass
        tid = os.environ.get('TASKUARY_TASK')
        if not str(tid).isdigit(): print('not in a Taskuary session - TASKUARY_TASK is not set, so there is no task to work in a checkout'); return
        target, why = args.use_repo[0], ' '.join(args.use_repo[1:])
        got = _post('/api/agent/use-repo', {'task_id': int(tid), 'path_or_name': target, 'why': why}, stranger)
        if not got: return
        r, out = got
        print(out.get('says') if out.get('ok') else f"not used: {out.get('detail') or r.text[:200]}")
        return
    if args.tick or args.untick:
        import os, sys
        try: sys.stdout.reconfigure(encoding='utf-8', errors='replace')
        except (AttributeError, OSError): pass
        tid = os.environ.get('TASKUARY_TASK')
        if not str(tid).isdigit(): print('not in a Taskuary session - TASKUARY_TASK is not set, so there is no checklist to tick'); return
        got = _post('/api/agent/tick', {'task_id': int(tid), 'item': args.tick or args.untick, 'done': bool(args.tick),
                                        'agent': os.environ.get('TASKUARY_AGENT') or 'agent'}, stranger)
        if not got: return
        r, out = got
        print(f"{'ticked' if out.get('done') else 'unticked'}: {out.get('text')}" if out.get('ok')
              else f"not ticked: {out.get('detail') or r.text[:200]}")
        return
    if args.done is not None:
        import os, sys
        try: sys.stdout.reconfigure(encoding='utf-8', errors='replace')
        except (AttributeError, OSError): pass
        tid = os.environ.get('TASKUARY_TASK')
        if not str(tid).isdigit():
            print('not in a Taskuary session - TASKUARY_TASK is not set, so there is no task to finish')
            return
        got = _post('/api/agent/done', {'task_id': int(tid), 'summary': args.done, 'no_reply': bool(args.no_reply),
                                        'agent': os.environ.get('TASKUARY_AGENT') or 'agent', 'sid': os.environ.get('TASKUARY_SID') or ''}, stranger, timeout=120)
        if not got: return
        r, out = got
        # ...what it did, in the server's own words (selfclose.NEVER_CLOSES): the task is the owner's to close - never "task closed"
        if out.get('says'): print(out['says'])
        elif out.get('held'):
            print('noted, not closed: the owner opened this session to work in, so they end it. Your summary is on '
                  'the task and they have been told; stay at the prompt in case they have more.')
        else:
            print(f"not closed: {out.get('why') or out.get('detail') or r.text[:200]}")
        return
    if args.search is not None or args.message is not None: return _history(args, stranger)
    if args.memory is not None: return _memory(args, stranger)
    if args.sign_form: return _sign_form(args, stranger)
    if args.note and (stranger is not None or inside()):
        # a stranger's note: through the board door, which pins it to the token's own task (B2 keeps it off the others' seeds)
        import os, sys
        try: sys.stdout.reconfigure(encoding='utf-8', errors='replace')
        except (AttributeError, OSError): pass
        got = _post('/api/board/notes', {'body': args.note, 'kind': args.kind, 'agent': os.environ.get('TASKUARY_AGENT') or 'agent',
                                         'cwd': os.environ.get('TASKUARY_CWD') or os.getcwd()}, stranger, timeout=30,
                    hdr=lambda srv: {'X-Taskuary-Token': srv['token']})
        if not got: return
        r, out = got
        print(f"posted to the wall as {out.get('Agent')} [{out.get('Kind')}]" if r.status_code == 200 and out.get('Kind')
              else f"not posted: {out.get('detail') or r.text[:200]}")
        return
    if args.board or args.note or args.learned or args.upvote or args.downvote or args.comment:
        import os, sys
        from . import blackboard as bb
        from .store import SQLiteStore, task_ref
        try: sys.stdout.reconfigure(encoding='utf-8', errors='replace')
        except (AttributeError, OSError): pass
        # ...INSIDE THE WALL the store is shut to this process (sandbox.inside): the Hub and the wall through the server's own doors
        store = None if inside() else SQLiteStore(config.db_path())
        cwd = os.environ.get('TASKUARY_CWD') or os.getcwd()
        who = os.environ.get('TASKUARY_AGENT') or 'agent'
        tid = os.environ.get('TASKUARY_TASK')
        def hub(path, body):
            got = _post(path, body, stranger)
            if got and got[0].status_code != 200: print(f"not done: {got[1].get('detail') or got[0].text[:200]}")
            return got[1] if got and got[0].status_code == 200 else None
        if args.upvote or args.downvote or args.comment:
            from urllib.parse import quote
            from . import handbook
            lid = args.upvote or args.downvote or args.comment
            def comment(): return store.lore_comment(lid, args.body.strip()[:handbook.BODY_MAX], who) if store else                 hub(f'/api/hub/{lid}/comment', {'body': args.body.strip()[:handbook.BODY_MAX], 'author': who})
            try:
                if args.comment:
                    if not args.body.strip(): print('nothing to add - put the text in --body'); return
                    if store and not store.lore_get(lid): print(f'no Hub entry #{lid}'); return
                    if comment() is not None: print(f'added to #{lid}')
                    return
                p = handbook.vote(store, lid, 1 if args.upvote else -1, who) if store else                     hub(f"/api/hub/{lid}/vote?up={'true' if args.upvote else 'false'}&by={quote(who)}", {})
                if p is None: return
                if args.downvote and args.body.strip(): comment()
            except ValueError as e: print(str(e)); return
            print(f"#{lid} is now {p['Score']:+d}" + (' - removed from the Hub' if p['Status'] == 'downvoted' else ''))
            return
        if args.learned:
            from . import handbook
            if len(' '.join(args.why_earned.split())) < 20:
                print('not filed: --why-earned must name the substantial investigation, tests, or reasoning behind this Hub post')
                return
            kind = args.kind if args.kind in handbook.KINDS else 'howto'
            try: p = handbook.post(store, args.learned, args.body, args.topic, kind, who, int(tid) if str(tid).isdigit() else None, cwd,
                                   why_earned=args.why_earned) if store else                      hub('/api/hub', {'title': args.learned, 'body': args.body, 'topic': args.topic, 'kind': kind, 'author': who, 'why_earned': args.why_earned})
            except ValueError as e: print(f'not filed: {e}'); return
            if p is None: return
            if p.get('merged'): print(f"The Hub already says this - #{p['LoreId']} upvoted, now {p['Score']:+d}: {p['Title']}")
            else: print(f"filed in the Hub under {p['Topic']} as #{p['LoreId']}: {p['Title']}")
            return
        if args.note:
            try: n = bb.post(store, args.note, args.kind, who, cwd, int(tid) if str(tid).isdigit() else None, sid=os.environ.get('TASKUARY_SID'))
            except ValueError as e: print(f'not posted: {e}'); return
            print(f"posted to the wall as {n['Agent']} [{n['Kind']}]")
            return
        if args.all and store:
            rows = store.notes(bb.norm(cwd), 40, rolled=True)
            if agent: rows = bb.without_strangers(store, rows)     # the history, as a session reads it: no stranger's task's words
        else:
            # Liveness belongs to the running server's terminal registry. A fresh CLI process has
            # an empty registry of its own, so reading SQLite here would mislabel active SID notes
            # as dead. Ask the same endpoint as the Board, with this session's scoped token.
            import requests
            srv = config.load()['server']
            base = os.environ.get('TASKUARY_API') or os.environ.get('TASKUARY_URL')
            if not base:
                host = '127.0.0.1' if srv.get('host') in ('0.0.0.0', '::', '', None) else srv['host']
                base = f"http://{host}:{srv.get('port') or 7787}"
            token = os.environ.get('TASKUARY_TOKEN') or srv.get('token') or ''
            try:
                response = requests.get(f'{base.rstrip("/")}/api/board/notes', timeout=5,
                                        headers={'X-Taskuary-Token': token} if token else {},
                                        params={'cwd': cwd, 'limit': 20, **({'limit': 40, 'all': True} if args.all else {})})     # ...--all here only inside the wall
                response.raise_for_status()
                payload = response.json()
                if not isinstance(payload, dict) or not isinstance(payload.get('data'), list):
                    raise ValueError('the server returned an invalid wall response')
                rows = payload['data']
            except Exception as e:
                print(f'the live wall is unavailable for {cwd}: could not reach Taskuary at {base}: {e}')
                return
        print(f'the wall - {cwd}' if rows else f'the wall is empty for {cwd} - you are first')
        if not args.all and rows: print('  (older days are folded into [summary] lines; --board --all for every note)')
        for r in reversed(rows):
            ref = f" {task_ref(r['TaskId'])}" if r.get('TaskId') else ''
            print(f"  [{r['Kind']}] {r['Agent']}{ref} {bb._ago(r['CreatedAt'])}: {r['Body']}")
        return
    if args.evalset:
        import sys
        from . import evalset
        from .store import SQLiteStore
        try: sys.stdout.reconfigure(encoding='utf-8', errors='replace')
        except (AttributeError, OSError): pass
        evalset.run(SQLiteStore(config.db_path()), args.evalset, config.home())
        return
    if args.prompts is not None:
        import sys
        from .promptmap import render
        from .store import SQLiteStore
        # the Windows console is cp1252 and the operator documents are full of em dashes, so this
        # would die on the owner's OWN text before it printed a line of it
        try: sys.stdout.reconfigure(encoding='utf-8', errors='replace')
        except (AttributeError, OSError): pass
        mid = int(args.prompts) if str(args.prompts).strip().isdigit() else None
        print(render(SQLiteStore(config.db_path()), message_id=mid))
        return
    from .logs import setup as setup_logs
    setup_logs(args.debug)
    try:
        cfg = config.load()
    except tomllib.TOMLDecodeError as e:
        # One typo in a hand-edited config.toml should not greet the owner with a traceback: they
        # are the only one who can fix it, and the parser's own message already carries the line
        # and column - so name the file, and say how to move on. (sys is imported here, not at the
        # top: main()'s other branches import it locally, which makes it local to this function.)
        import sys
        print(f'{config.home() / "config.toml"} is not valid TOML: {e} - fix the file, or rename it '
              f'(e.g. to config.toml.bak) to start fresh', file=sys.stderr)
        sys.exit(1)
    host, port = args.host or cfg['server']['host'], args.port or cfg['server']['port']
    url = public_url(host, port)
    if args.link:
        # ...the owner's, from his own terminal: an agent's session - his own task's too - is handed no address that signs in as him
        if agent: raise SystemExit("taskuary: --link refused - this is an agent's session, and the address it prints signs in as the owner. "
                                   "It is his to run in his own terminal.")
        if _busy(host, port) and _is_taskuary(url): print(launchkey.remote_link(url, config.home()))
        else: print(f'Taskuary is not running at {url} - start it with `taskuary`, then ask again.')
        return
    if _busy(host, port):
        # ...never for --demo (the owner, 2026-12-05: "still can't see the demo"): his own app on the port was opened in its place - a demo
        # serves its throwaway home on a port of its own
        if _is_taskuary(url) and not args.demo:
            # don't crash into 'address already in use' - reuse the running instance, signed in with a key it hands us
            print(f'Taskuary is already running at {url} - opening it.')
            if not args.no_browser: _open_private(launchkey.remote_link(url, config.home()))
            return
        from .desktop import free_port
        old, port = port, free_port(host)
        url = public_url(host, port)
        print(f'port {old} is in use by something else - using {port} instead')
    # ...and a port is not the data: one Taskuary per data folder, wherever it serves (instance.py)
    from . import instance
    if h := instance.holder():
        at = h.get('url') or ''
        print(f'Taskuary is already running on {config.home()}{f" at {at}" if at else ""} - ' + ('opening it.' if at else 'quit it first.'))
        if at and not args.no_browser: _open_private(launchkey.remote_link(at, config.home()))
        return
    instance.claim(url)
    print(f'Taskuary {__version__} - {url}  (data: {config.db_path()})')
    if args.no_browser: print(HEADLESS)
    # the port actually bound, for anything in the server that has to name its own address (the
    # QuickBooks redirect URI): server.py reads config, and config reads this
    import os; os.environ['TASKUARY_PORT'] = str(port)
    if not args.no_browser:
        from .desktop import serving        # on the MAIN thread, before uvicorn starts importing
        threading.Thread(target=open_when_ready, args=(url, serving, _open_keyed), daemon=True).start()
    # what uvicorn.run does, on the server whose stop is bounded and lets every held permit go (desktop.Server, R26)
    from .desktop import Server, server_config
    srv = Server(server_config('taskuary.server:app', host, port))
    try: srv.run()
    except KeyboardInterrupt: pass
    if not srv.started: raise SystemExit(3)           # uvicorn's own STARTUP_FAILURE


if __name__ == '__main__':
    main()
