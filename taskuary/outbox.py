"""Starting a message instead of answering one.

Every send in this app has been a REPLY: something arrived, triage judged it, a draft came
back, the owner approved and it went out on the channel it came in on. There was no door for
"I need to tell Marcus the census moved" - the owner had to go to Outlook, which is the app
Taskuary exists to keep them out of, and whatever they wrote there was invisible here.

So: ＋ New on the Timeline. It becomes a task like any other and its agent works it (compose): it finds out what it needs,
writes the message and raises its card - one approval at the end (the owner, 2026-11-27: "side model should never work in
agent canvas"). The row on the Timeline is created at the moment you pressed the button, holding your ask (ask_row) - so the
day's record includes what you started, not only what happened to you.

Nothing here can send. `send_out` is reached from exactly one place (verdicts.decide, on an
approved review carrying `Deliver`), which is what keeps "the owner approves everything that
leaves" true no matter how many doors open onto the drafting.
"""
import json
from .say import said as _said            # a failure written to the chat is said in his words (say.py)
import re
from datetime import datetime
from loguru import logger
from . import capabilities


# THE ASK IS HIS INSTRUCTION, NOT MAIL HE SENT (2026-11-17): it was filed outbound with its recipient as its source - the page drew it as
# "Sent by you", and the agent read "FROM You" with nobody named, as his own reply on the thread, beside a draft "to You", and asked him whom
# it was for. Now it is his line as typed, from him (wrapup.from_owner), its recipients where every message keeps them, said as `asked`.
# It wears the TARGET channel: can_reply and the send path read a real channel behind the row.
ASK = 'outbox:'
def is_ask(m) -> bool: return str((m or {}).get('ExternalId') or '').startswith(ASK)

def ask_row(store, tid: int, channel: str, to, cc, subject: str, body: str) -> int:
    "File the owner's ask on task `tid` - his words `body`, for `to`/`cc` on `channel` - and return its message id."
    to = list(to) if isinstance(to, (list, tuple)) else [to]
    return store.add_message({'TaskId': tid, 'ExternalId': f'{ASK}{tid}', 'ConversationId': f'{ASK}{tid}', 'Channel': channel,
                              'Subject': subject, 'FromName': 'You', 'BodyText': body, 'Status': 'routed',
                              'RecipientsJson': json.dumps({'to': to, 'cc': list(cc or [])}),
                              'SentAt': datetime.now().strftime('%Y-%m-%d %H:%M:%S')})

def asked(m) -> str:
    "'You asked to email a@x (cc b@y)' for the owner's ask - every surface's one label for it - '' for any other row."
    if not is_ask(m): return ''
    try: r = json.loads(m.get('RecipientsJson') or '{}') or {}
    except (TypeError, ValueError): r = {}
    to, cc = ', '.join(r.get('to') or []) or 'someone', ', '.join(r.get('cc') or [])
    ch = str(m.get('Channel') or '').lower()
    return (f'You asked to email {to}' if ch == 'email' else f'You asked to message {to} on {ch}') + (f' (cc {cc})' if cc else '')


def compose(store, channel: str, to, about: str, subject: str = None, actor: str = 'owner', cc: list = None, files=None) -> dict:
    """Start something outbound: a task holding his ask (ask_row), and his ask as his line to its agent (general.to_agent) - the agent finds
    out what it needs, writes the message and raises its card for his Send (the owner, 2026-11-27: "side model should never work in agent
    canvas"). `files`: what he attached to his ask, the task's Files. Returns {taskId, ref, messageId, subject, asked}. Nothing is sent here."""
    from . import general, outbound
    from .store import task_ref
    channel, about = str(channel or '').strip().lower(), str(about or '').strip()
    if not about: raise ValueError('say what the message is about')
    if channel == 'email':
        def parts(values):
            values = values if isinstance(values, (list, tuple)) else [values]
            return [part.strip() for value in values
                    for part in str(value or '').replace(';', ',').split(',') if part.strip()]
        raw_to, raw_cc = parts(to), parts(cc or [])
        to = outbound.addrs(raw_to)
        cc = [a for a in outbound.addrs(raw_cc) if a.lower() not in {x.lower() for x in to}]
        bad = [a for a in raw_to + raw_cc if not outbound.addrs([a])]
        if bad: raise ValueError(f"not a valid email address: {', '.join(bad)}")
        if not to: raise ValueError('add at least one email recipient')
    else:
        to = str(to[0] if isinstance(to, (list, tuple)) and to else to or '').strip()
        cc = []
        if not to: raise ValueError('say who it goes to')
    no = capabilities.send_refusal(store, channel)
    if no: raise ValueError(no)
    given = (subject or '').strip()
    subject = given or ' '.join(about.split())[:120]
    tid = store.create_task({'Title': subject[:300], 'Summary': about, 'Files': list(files or []), 'Kind': 'general', 'Status': 'open',
                             'Priority': 'normal', 'Source': 'outbox'}, actor)
    # ...a file he attached is the task's own, in its folder, named under his words (outputs.take_in_ask, general.with_files)
    from . import outputs
    told = general.with_files(about, outputs.take_in_ask(store, tid, actor))
    to_text = ', '.join(to) if isinstance(to, list) else to
    mid = ask_row(store, tid, channel, to, cc, subject, about)
    store.add_route(mid, tid, 'outbox', None, 'you started this from Taskuary - its agent writes it for you to approve, then it sends', [], actor)
    store.audit('task', tid, 'outbox', actor, detail={'channel': channel, 'to': to, 'cc': cc})
    said = (f'Email {to_text}' if channel == 'email' else f'Message {to_text} on {channel}') + (f", cc {', '.join(cc)}" if cc else '') \
        + (f', subject "{given}"' if given else '') + f': {told}'
    try: how = general.to_agent(store, tid, said, actor, frm='owner', wait=False, built=True)
    except (ValueError, RuntimeError) as e:
        logger.warning(f'outbox could not reach the agent on {task_ref(tid)} for {to_text}: {e}')
        store.add_comment(tid, 'router', 'agent', f'Could not start the agent ({_said(e)}) - start it from the task.'); how = ''
    return {'taskId': tid, 'ref': task_ref(tid), 'messageId': mid, 'subject': subject, 'asked': bool(how)}


def work_of(store, tid: int) -> str:
    """What was actually done on a task, for a message about it: the coding session's final word, else the newest answer
    an agent saved (session_artifacts.result), else nothing - the brief alone, and the drafter asks for what it lacks."""
    from .responder import resolution_of
    from . import session_artifacts as sa
    done = resolution_of(store, tid)
    if done: return str(done)[:6000]
    ans = [a for a in store.list_task_artifacts(tid) if a.get('Kind') == 'agent_result']
    path = sa.confined(max(ans, key=lambda a: (str(a.get('CreatedAt') or ''), a.get('ArtifactId') or 0)).get('Path')) if ans else None
    if not path: return ''
    # its '# TQ-0001 - <title>' heading is the task's title, not a finding: a title quoting the ask is not a result
    return re.sub(r'^# .*\n+', '', path.read_text(encoding='utf-8', errors='replace'), count=1)[:6000]
