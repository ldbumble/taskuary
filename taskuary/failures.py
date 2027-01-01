"""ONE FAILURE SHAPE (general fix 1, 2026-10-18). A send, a confirmed act, an agent start and a workflow step each failed their own
way - a raw "[Errno 2] ... 'claude'" on one card, a Connect a mailbox on another, nothing on a third - so every surface read its own
story. Every failure is now said one way: `classify` turns any exception into {sentence, fix, retry, unknown}, and `record` leaves it
on the task as the agreed op row (shared with the workflow runner, taskhub-ca), which rulebook.failure, concierge.recover and the
cards all read. A fix is a place from words.json under the button `fix` - never a new button, never "go to X" text."""
import json, os, re, smtplib, uuid
from pathlib import Path
from . import outbound, redact, words

# the acts that mail someone: only for these is a lost answer "it may have gone" - a timed-out Mark done simply did not happen
SENDS = {'review.approve', 'task.handoff', 'task.clarify'}
_NOT_INSTALLED = re.compile(r"\[Errno 2\]|No such file or directory|is not recognized as an internal or external command|command not found"
                            r"|not installed|cannot find the file specified", re.I)
_OWN_DIR = str(Path(__file__).parent).lower() + os.sep
_NO_FOLDER = re.compile(r'working directory does not exist|needs a repository|no repository|not a git repository|repository still to choose', re.I)
_NO_TOOL = re.compile(r'pick a coding tool first', re.I)
_SIGNED_OUT = re.compile(r"isn't signed in on this machine", re.I)
_NO_AI = re.compile(r'no AI connector|no AI is (set up|connected)|no brain', re.I)
# a web call that never answered, as requests words it - its host, port and seconds are no reason anyone can act on (2026-11-09)
_UNREACHED = re.compile(r'HTTPS?ConnectionPool\(|Max retries exceeded|Failed to establish a new connection', re.I)
_SLOW = re.compile(r'timed? ?out|ReadTimeout|ConnectTimeout', re.I)
_NO_NET = re.compile(r'ENOTFOUND|EAI_AGAIN|ECONNREFUSED|ENETUNREACH|EHOSTUNREACH|Network is unreachable|(?:could not|can.t) (?:be reached|reach)|did not answer in time'
                     # ...a database's own words for it, by driver: SQL Server's, MySQL's, Postgres' - never its no to a sign-in or a certificate
                     r'|(?:could not|can.t) (?:open a connection|connect) to (?:\w+ )*server|server (?:was|is) not found or (?:is )?not accessible'
                     r'|connection to server at .{1,200}? failed: (?:timeout|connection (?:refused|timed out))', re.I | re.S)
_HERE = re.compile(r'127\.0\.0\.1|localhost|\[::1\]', re.I)
def unreached(text, slow: bool = False) -> bool:
    """Did this fail for want of a connection to a service out there - not for what the service said, nor a program of this computer's own?
    `slow`: a bare time-out counts too, as it does for a poll; a routine's step that ran too long is that step's own failure."""
    from .say import _DNS
    t = str(text or '')
    return bool(t) and not _HERE.search(t) and any(r.search(t) for r in (_UNREACHED, _DNS, _NO_NET, *([_SLOW] if slow else [])))
_BAD_IMAGE = re.compile(r'\[WinError (193|216)\]')
# ...and an API brain that TURNED THE REQUEST DOWN, as llm.make_llm raises it: "hipaa_ai error 400 at https://<gateway>/v1/chat/completions:
# {"error": ...}" reached the agent pane whole - the gateway's address and a page of JSON (2026-11-09). The AI, and its own reason when it gave one
_REFUSED = re.compile(r'\b(\w+) error (400|422) at \S+?(?: after \d+ tries)?: ?(.*)', re.S)
_REASON = re.compile(r'"message\\*"\s*:\s*\\*"([^"\\]{8,})')
_CLI_QUOTA = re.compile(r"(?:you(?:'|’)ve hit your |you have hit your )?(?:(?:\d+[- ]hour|usage|session|rate) limit)(?:[^\r\n]*?\bresets?\b[^\r\n]*)?", re.I)


def cli_quota(text) -> str:
    """The CLI's quota notice, without ACP's RPC wrapper or Taskuary's retry suffix."""
    from .say import NEXT
    text = str(text or '').split(' - type to carry on', 1)[0].split(f' - {NEXT}', 1)[0]      # ...without what happens next (say.turn_failed)
    if m := _CLI_QUOTA.search(text):
        notice = m[0].strip().rstrip('.')
        return notice[0].upper() + notice[1:]
    return ''


def refused(e, who: str = '') -> str:
    "A provider's 400 in words - '' for any other failure."
    m = _REFUSED.search(str(e or ''))
    if not m: return ''
    who = str(who or '').replace(' (API)', '').strip() or ('HIPAA AI' if m[1] == 'hipaa_ai' else m[1].replace('_', ' '))
    why = [w for w in _REASON.findall(m[3]) if not w.lower().startswith('litellm')]
    return f"{who} refused the request" + (f" - it said: {why[-1].strip().rstrip('.')}" if why else '')


def _fix(label: str, pid: str) -> dict: return {'label': label, 'href': words.href(pid)}


def _said(b) -> str: return (b.decode(errors='replace') if isinstance(b, bytes) else str(b or '')).strip()
def _smtp(e) -> str:
    """A mail server's answer in words: "(535, b'5.7.8 Authentication unsuccessful')" reached the card as-is (the dead-end walk,
    2026-10-18) - the code and the bytes are the provider's bookkeeping; what it said is the sentence."""
    if isinstance(e, smtplib.SMTPAuthenticationError): return f'the mailbox refused the sign-in ({_said(e.smtp_error)})'
    if isinstance(e, smtplib.SMTPRecipientsRefused):
        return 'the mail server refused ' + '; '.join(f'{a} ({_said(m)})' for a, (_, m) in (e.recipients or {}).items())
    if isinstance(e, smtplib.SMTPResponseException): return f'the mail server said no ({_said(e.smtp_error)})'
    return ''


class Closed(ValueError):
    """An act on a closed task: "reopen it first" said so with nothing to press (the error sweep, 2026-10-18). Still a ValueError - every
    door answers it as before - carrying the way there: the task itself, where Reopen task is."""
    def __init__(self, tid, msg):
        from . import buttons
        super().__init__(msg); self.fix = {'label': f"Open it to {buttons.label('reopen').lower()}", 'href': f'#task={int(tid)}'}


# WHERE A TASK'S CODE IS CHOSEN is the task's own "Which code is this about?" picker (B24, the email walk 2026-10-29): the fix sent the
# owner to Settings → Coding agent, which has no repository or folder field at all. With the task known, the link opens it on the picker.
def pick_repo_href(tid) -> str: return f'#task={int(tid)}&pick=repo'


def classify(e, *, act: str = None, tid=None) -> dict:
    """{sentence, fix, retry, unknown} for any failure. `sentence` is plain and scrubbed - it reaches the screen and the model's
    prompt; `fix` is {label, href} or None; `retry` is whether pressing it again could work; `unknown` only for a send that may
    have gone. A string is read as the error's own words (a handler that reported its failure instead of raising)."""
    from .operations import plain
    from .terminal import no_codes
    # ...a CLI's stderr comes with its colour codes, and they reached his screen as "[2m2026-11-24T09:27 [31mERROR" (walk 15): its words only
    text = no_codes(e if isinstance(e, str) else _smtp(e) or plain(e))
    fix = None if isinstance(e, str) else outbound.fix_of(e)
    fix = fix or outbound.auth_fix(RuntimeError(text))
    sentence = text
    # ...a program Windows would not load (its exe half-written by an update, or not a program at all) - by the error's code, never its words
    if getattr(e, 'winerror', None) in (193, 216) or _BAD_IMAGE.search(text):
        sentence = "The AI's program on this computer couldn't be started - it was probably updating itself. Try again in a minute"
    # ...a file of Taskuary's own that is gone was replaced by an update under the running app - never the coding tool (2026-12-29)
    elif _NOT_INSTALLED.search(text) and _OWN_DIR in str(e).replace('\\\\', '\\').lower():
        sentence = 'Taskuary was updated while it was running - restart it, then try again'
    elif isinstance(e, FileNotFoundError) or _NOT_INSTALLED.search(text):
        sentence, fix = "The coding tool isn't installed on this computer", fix or _fix('Connect a coding tool', 'ai_apps')
    elif _NO_TOOL.search(text): fix = fix or _fix('Connect a coding tool', 'ai_apps')       # terminal.NO_CODING_TOOL
    elif _NO_FOLDER.search(text):
        fix = fix or ({'label': 'Choose where it works', 'href': pick_repo_href(tid)} if tid else _fix('Choose where it works', 'coding'))
    elif _NO_AI.search(text): fix = fix or _fix('Connect an AI', 'ai')
    elif refused(text): sentence = refused(text)
    elif _UNREACHED.search(text):
        sentence = ('The service did not answer in time - it may be down or busy. Try again in a minute' if _SLOW.search(text)
                    else 'The service could not be reached - check this computer is online, then try again')
    # an AI CLI that isn't signed in is a sign-in to do on its card, not an app bug to report (agents.signed_out_msg, 2026-10-25)
    elif _SIGNED_OUT.search(text): fix = fix or _fix('Sign it in', 'ai_apps')
    # ...and what no reading above put in words is never shown as the raw exception (say.raw): the rail read "Failed - [WinError 216] This
    # version of %1 is not compatible..." (walk 2, 2026-11-19). Its text stays in the log
    from . import say
    # ...and one that names a provider's status or error type is the provider's, never this computer's (walk 4: "API Error: 529" - overloaded) -
    # a press's the service it reached, never an AI's (the real-AI walk, 2026-12-08: a chat bridge's 401 read "The AI provider refused the request")
    if sentence == text and say.raw(text):
        sentence = say.plain(text, 'any' if act == 'review.approve' else 'ai') if say.provider_said(text) else "Something went wrong on this computer - Taskuary kept the details in its log. Try again"
    unknown = act in SENDS and not isinstance(e, str) and outbound.delivery_uncertain(e)
    # ...and what KIND of failure it is, read off the exception's type, never its words: a start refused for a stranger's words has one way
    # on, the owner's Trust (concierge.recover) - a retry is refused the same way
    from .origin import Refusal, RefusedForStranger
    code = 'stranger' if any(isinstance(x, (Refusal, RefusedForStranger)) for x in (e, getattr(e, '__cause__', None), getattr(e, '__context__', None))) else ''
    return {'sentence': redact.secrets(sentence)[:500], 'fix': fix, 'retry': not fix and not unknown and not code, 'unknown': bool(unknown), 'code': code}


def outcome(c: dict, **more) -> dict:
    """The OutcomeJson part of a classified failure - what an op row keeps."""
    return {k: v for k, v in {**more, 'fix': c.get('fix'), 'retry': c.get('retry'), 'code': c.get('code') or None,
                              **({'delivery': 'unknown'} if c.get('unknown') else {})}.items() if v is not None}


# WHERE A FAILURE LIVES (agreed with the workflow runner, taskhub-ca, 2026-10-18): a known area's fix is its place in words.json
AREA_PLACE = {'connection': 'connections', 'report': 'workflows', 'setting': 'settings', 'brain': 'ai'}
def area_fix(area) -> dict | None:
    pid = AREA_PLACE.get((area or {}).get('area')) if isinstance(area, dict) else None
    return {'label': f"Open {words.name(pid)}", 'href': words.href(pid)} if pid and words.href(pid) else None


def record(store, *, task_id: int = None, kind: str, error, what: str, fix: dict = None, source: str = 'app', retry: bool = None,
           step: int = None, unknown: bool = False, cause: str = 'taskuary', area: dict = None, on: tuple = None) -> str:
    """Leave a failure on the task as the agreed op row: Kind a known kind, Status error, Error the scrubbed sentence, OutcomeJson
    {what, fix, source, step, retry, delivery, cause, area}. `cause` is 'taskuary' (the app failed) or 'step' (a workflow's own step:
    fixed in the run, never a new task); `area` {area, name} names where it lives, and a known area's place is its fix. The workflow
    runner writes the same row for a step past its self-repair attempts. `on` (target kind, id) leaves it on what has no task: a
    report ('source') or a connector."""
    from .operations import KINDS
    if kind not in KINDS: raise ValueError(f'not a kind of act: {kind}')
    c = classify(error, act=kind, tid=task_id if not on or on[0] == 'task' else None)
    fix = fix or c['fix'] or area_fix(area); retry = (not fix and not unknown) if retry is None else retry
    oid, (tk, ti) = uuid.uuid4().hex[:12], on or ('task', task_id)
    store.add_operation({'OpId': oid, 'Kind': kind, 'TargetKind': tk, 'TargetId': int(ti), 'ParamsJson': '{}', 'Version': 1,
                         'Status': 'error', 'Error': c['sentence'],
                         'OutcomeJson': json.dumps(outcome({'fix': fix, 'retry': retry, 'unknown': unknown}, what=what, source=source, step=step,
                                                           cause=cause, area=area))})
    return oid


# A REPORT OR A CONNECTION HAS NO TASK (real-AI walk, 2026-10-18): a rerun or a test that failed was said once on its card and then
# lost - nothing the Advisor or the chat could read. It is the same row, on the report or the connector, and it stands until a run
# or a test since has gone well: a newer good run, a connection whose error has cleared.
ON = {'source': ('report', ('report.run', 'report.rerun')), 'connector': ('connection', ('connection.test',))}
def record_on(store, target_kind: str, target_id, *, kind: str, error, what: str, name: str = '') -> str:
    return record(store, on=(target_kind, int(target_id)), kind=kind, error=error, what=what, area={'area': ON[target_kind][0], 'name': name})


def _stamp(s) -> str: return str(s or '').replace('T', ' ')[:19]
def standing(store, target_kind: str, target_id) -> dict | None:
    """The newest run or test failure on a report or connector that nothing since has cleared, in rulebook.failure's shape."""
    if target_kind not in ON or not target_id: return None
    kinds = ON[target_kind][1]
    r = store._one(f"SELECT * FROM operation WHERE TargetKind=? AND TargetId=? AND Kind IN ({','.join('?' * len(kinds))}) "
                   "ORDER BY CreatedAt DESC, rowid DESC LIMIT 1", (target_kind, int(target_id), *kinds))
    if not r or r.get('Status') != 'error': return None
    if target_kind == 'connector' and not (store.get_connector(int(target_id)) or {}).get('LastError'): return None
    if target_kind == 'source' and any(not x.get('failed') and _stamp(x.get('at')) > _stamp(r.get('CreatedAt')) for x in store.report_runs(int(target_id), 3)):
        return None
    try: o = json.loads(r.get('OutcomeJson') or '{}') or {}
    except (TypeError, ValueError): o = {}
    return {'what': str(o.get('what') or f"{r['Kind']} did not happen"), 'why': str(r.get('Error') or ''), 'fix': o.get('fix') or area_fix(o.get('area')),
            'unknown': False, 'kind': r['Kind'], 'source': o.get('source') or 'app', 'cause': o.get('cause') or 'taskuary', 'on': (target_kind, int(target_id))}


def target_of(item: dict) -> tuple | None:
    """What an item with no task stands for: a report's card its report, a broken connection's row its connector."""
    i, key = item or {}, str((item or {}).get('key') or '')
    if i.get('kind') == 'report' and i.get('source_id') and not i.get('tid'): return ('source', int(i['source_id']))
    return ('connector', int(key[5:])) if key.startswith('conn:') and key[5:].isdigit() else None


def chips(o: dict, *, op: dict = None) -> list:
    """The buttons a failure carries, in order: its fix first; Try again only where it could work; else Report this bug - the
    record's own words, never a guess from the sentence. `op` is the failed proposal, so Try again re-runs exactly it."""
    from . import buttons
    o = o if isinstance(o, dict) else {}
    out = [{'verb': 'go', 'href': o['fix']['href'], 'label': o['fix']['label']}] if isinstance(o.get('fix'), dict) and o['fix'].get('href') else []
    if o.get('retry') and op: out.append({'verb': 'retry', 'label': buttons.label('try_again'), 'op': op['id'], 'version': op['version'], 'kind': op.get('kind')})
    if not out: out.append({'verb': 'bug', 'label': buttons.label('report_bug')})
    return out
