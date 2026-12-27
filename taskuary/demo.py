"""The demo: the whole app, none of the world.

A product whose point is connectors cannot be shown by screenshots, and cannot be shown by a
real instance either - a public Taskuary with a mailbox behind it is somebody's mailbox on the
internet. So the demo is the real application, running on a seeded database of invented work,
with every door to the outside world nailed shut at the API layer.

NAILED SHUT, not hidden. Buttons that do nothing are a design; a deny list is a control. In
demo mode nothing sends, no connector can be created, edited or given a secret, no tool runs
against anything, no shell or CLI starts, and no channel is ever polled - and that is enforced
by one middleware over the METHOD and PATH, before any handler sees the request, so a
capability added next month is refused by default rather than discovered later.

What is left is everything worth showing: a rail of work arriving, led by a tour to try, triage
verdicts with their reasons, drafts waiting in their chats, a board with agents on it, reports,
the assistant's posts, the wall. All of it invented, all of it already in the database, and the
coding sessions REPLAY a recorded transcript so the board is alive without a CLI existing.
"""
import json
import os
import random
import re
import threading
import time
from datetime import date, datetime, timedelta
from pathlib import Path

from loguru import logger

from .road import Session

FLAG = 'TASKUARY_DEMO'


def enabled() -> bool:
    return str(os.environ.get(FLAG) or '').strip().lower() in ('1', 'true', 'yes', 'on')


# THE DEMO REACHES NOTHING OUTSIDE THIS COMPUTER (the overnight audit, 2026-11-12): its cards are props, and opening a Teams or WhatsApp row,
# or reading the calendar, sent their invented tenant to Microsoft and filled the bell with real sign-in refusals. One guard under every
# HTTP call any module makes (requests' Session.request), set when the demo starts - not a check per call site
OFFLINE = 'This is the demo - it reaches nothing outside this computer, so its cards are not read.'
LOCAL_HOSTS = ('127.0.0.1', 'localhost', '::1')

def seal() -> bool:
    "Shut every outside HTTP call for this process (idempotent). True once sealed."
    import requests
    from urllib.parse import urlparse
    real = requests.sessions.Session.request
    if getattr(real, 'demo_sealed', False): return True
    def request(self, method, url, *a, **k):
        if (urlparse(str(url)).hostname or '').lower() not in LOCAL_HOSTS: raise requests.ConnectionError(OFFLINE)
        return request.real(self, method, url, *a, **k)
    request.demo_sealed, request.real = True, real
    requests.sessions.Session.request = request
    return True


# ── the deny list ────────────────────────────────────────────────────────────────────────
# Written as what the demo MAY do, not as what it may not: a new endpoint is refused until
# somebody decides it is safe, which is the only way a list like this survives a year.
READ_ONLY_METHODS = {'GET', 'HEAD', 'OPTIONS'}

# The methods an allowance can be given for at all: a DELETE is never the demo, and PUT is how
# agents and connectors are configured. Both fall through to the refusal.
ALLOWED_METHODS = {'POST', 'PATCH'}
# ...but for the undo of a write the demo lets by, named one by one: a file put on a draft is a copy in the demo's own home, and its
# Remove answered "that would reach something real" - nothing could take it off again (the walk, 2026-11-18)
ALLOWED_DELETES = (r'^/api/reviews/\d+/attachment$',)

# POSTs that change nothing outside the demo's own database, and are the demo itself
ALLOWED_WRITES = (
    r'^/api/tasks$',                                   # make a task
    r'^/api/launch-key$',                              # `--link`: a signed-in address for this demo's own page, owner token only
    r'^/api/tasks/\d+$',                               # ...and change it
    r'^/api/tasks/\d+/(comments|waitroom|not-a-task|assistant/(session|messages|stream|cancel|seen))$',
    r'^/api/prompt-(image|file)$',                     # a picture or a file for a prompt: saved in the demo's own home
    r'^/api/suggest$',                                 # the box's suggestions: an answer from the demo's script, nothing written
    r'^/api/messages/\d+/(file|promote|read)$',        # the triage verdicts: the whole funnel
    r'^/api/reviews?/\d+/(hold|drop|edit)$',           # ...but never /send
    # ...and a card's verdict, judged by its VERB in the handler (refuse_verdict): the page puts a card down by the road it sends one
    # (/decide), and refused whole, Dismiss on a post answered "nothing is sent" and the card could not be put down (the walk, 2026-11-15)
    r'^/api/reviews/\d+/decide$',
    r'^/api/reviews/\d+/attachment$',                  # a file onto a draft: copied into the demo's own home, sent nowhere
    r'^/api/board/notes',                              # the wall
    r'^/api/(hub|handbook)',                           # durable Hub posts and compatibility route
    r'^/api/knowledge/add$',                          # ...and a file or note put into the knowledge base: the demo's own home and index (knowledge.add)
    r'^/api/settings$',                                # display preferences
    r'^/api/dashboards/tile$',                         # a sentence turned into a tile: nothing saved, only Taskuary's own tables read
    # the checklist's "leave me alone", and the scripted walk - a tour of the app that touches
    # nothing real, which is what a visitor is here for. Its writes are two settings in the demo's
    # own database, which is what everything else on this list has in common.
    # /api/setup/adopt-brain is DELIBERATELY not here and must not be added: it picks the triage
    # brain, and a visitor changing which AI reads the mail is not a tour of the app. The demo has
    # no CLI to test, so nothing on the visitor's screen can even reach it.
    r'^/api/setup/(dismiss|seen|walk(/reset)?)$',
    r'^/api/terminals/\d+/resize$',
    # the Assistant page: the pipe's own memory, the concierge's turns and the greeting when the visitor sits down
    # (arrive) - the demo's database, the demo's canned brain, nothing real behind either (funnel.py, concierge.py, welcome.py)
    r'^/api/(funnel/settle|concierge/(open|next|say|act|stream|ai|setup|arrive|line)|assistant/dock(/new)?)$',
    r'^/api/walk/(start|next|back|open|leave)$',     # the walk's own moves (railwalk): the demo's rail, the demo's closes (LOCAL_OPS)
    r'^/api/owed/\d+/not-owed$',                       # Not owed on the opening page: a row of the demo's own ledger closed, nothing sent
    # THE CARD'S OWN BUTTONS (U8, 2026-10-17): Mark done, Remind me and a draft were all refused, with "Report this bug" under
    # them - the demo could not show its own walk. A proposal is a row in the demo's database; running one is gated by its
    # KIND below (LOCAL_OPS), since the path cannot tell Mark done from Send. Remind me and a draft write nothing outside either.
    r'^/api/concierge/propose$',
    # ...and the task view's and cards' own road (taskOps.runOperation) proposes here first: refused, Mark done never reached
    # the kind check below (error sweep, 2026-10-18). Proposing and editing a proposal write only its row.
    r'^/api/operations(/[^/]+)?$',
    r'^/api/operations/[^/]+/execute$',
    r'^/api/tasks/\d+/remind$',
    r'^/api/tasks/\d+/checklist/[^/]+/note$',           # a note on a to-do step: a line in the demo's own database
    # ...and the owner's correction of how hard a task is (the router's chip): a row in the demo's own database. Which AI does each
    # job (/api/ai/route_rules) stays refused, as adopt-brain does: a visitor changing what reads the mail is not a tour
    r'^/api/tasks/\d+/judged$',
    # ...and a path a chat line names, looked up in the demo's own home (localpaths.home): its Open shows nothing on the visitor's computer
    r'^/api/tasks/\d+/local-path$',
    r'^/api/messages/\d+/reply$',                      # puts a draft on the table - only approving it sends
    r'^/api/messages/\d+/follow-up$',                  # ...and a brief's Follow up: his line to the task's agent, as a typed one - nothing is sent
    r'^/api/messages/\d+/calendar$',                   # ...and a calendar answer: drafted, and an Accept's send is PLAYED (pretend_sent)
    r'^/api/meetings$',                                # ...and New → Meeting's pick: a task and its invite drafted, never sent (calwrite.draft_new)
    r'^/api/reviews/\d+/draft$',
    # ...and Remove - not a task's Undo (recentlydeleted.restore): only what a Remove here kept can come back, and the demo's only
    # Remove that is not refused is that one - a task, put back in the demo's own database
    r'^/api/deleted/\d+/restore$',
    # ...and the Report popup's draft: the demo's invented world, scrubbed and shown - it writes nothing, and only the visitor's own Submit on
    # GitHub would file it. Opening the page for the desktop window (/api/open-url) stays refused: the demo opens nothing on the host
    r'^/api/bug-report/draft$',
    r'^/api/tasks/\d+/replay$',                        # ...and a task played back, made a video in the demo's own home: sent nowhere
)

# What a confirmed proposal may run here: each writes the demo's own database and nothing else. Start (dispatch.prepare,
# agent.*) would start a program on the host, Send (review.approve, task.clarify) would mail someone, and
# reports, settings and connections reach systems - those stay refused, as before.
LOCAL_OPS = {'task.complete', 'task.reopen', 'task.defer', 'task.watching', 'item.settle', 'message.file', 'task.not_a_task', 'message.reply',
             'preference.exclude_sender', 'preference.sender_rule', 'task.let_go', 'task.elsewhere', 'idea.act', 'memory.remember', 'memory.wrong',
             'routing.remember', 'task.split', 'task.update', 'task.check', 'task.checklist', 'task.watch', 'task.comment', 'task.merge',
             'review.reject', 'calendar.answer', 'hub.publish', 'pipe.clear', 'pipe.defer', 'pipe.close', 'pipe.remove', 'pipe.block', 'pipe.mine', 'script.start',
             # ...and the acts whose own path the deny list already lets by (ALLOWED_WRITES): pressed through a card they read "that would
             # reach something real" (the walk, 2026-11-18) - two roads for one act, answering two ways
             'deleted.restore', 'hub.comment', 'hub.vote', 'meeting.new', 'problems.dismiss', 'page.open', 'button.light'}

# The sentences the visitor sees, plain and said as the demo, not as a fault: the page posts them as an ordinary line.
SENDS = 'This is the demo - nothing is sent. In your own Taskuary this is where you approve it and it goes.'
STARTS = 'This is the demo - the agents here are recordings, so nothing new starts.'
# ...the catch-all, for whatever the lists here do not name: true of every one of them. It said "that would reach something real", and most
# of what fell to it reached nothing - a Quit, a picture's Keep, a file taken off a draft, a press through a card (the walk, 2026-11-18)
OFF = 'This is the demo - that is switched off here, so nothing changed. Everything here is invented.'
NO_AI = 'This is the demo - no AI runs here, so nothing is read or planned again. In your own Taskuary your AI does this.'
# ...and a stop: the coding sessions here REPLAY a recording, so Stop and save, Pause and Stop have no agent to reach - each read "that
# would reach something real" (the walk, 2026-11-18)
RECORDED = 'This is the demo - the agents here are recordings, so there is nothing to stop or save.'
CONNECTIONS_FIXED = 'This is the demo - these connections are invented, and there is nothing real behind them to change.'
REPORTS_FIXED = 'This is the demo - its documents and reports are fixed: editing, running, pausing and switching them are off here.'

# What is refused, and the sentence the visitor sees. Order matters: the first match wins.
REFUSALS = (
    (r'^/api/(cli|deps|update)(/|$)', 'This is the demo - nothing happens. Its AI tools are pretend, and nothing on your computer is touched.'),
    (r'^/api/connectors', CONNECTIONS_FIXED),
    # ...and the top bar's Quit, which reaches nothing: the demo stays up for whoever opens it next - the website's /demo is one server for
    # every visitor. It read "that would reach something real" (the walk, 2026-11-18)
    (r'^/api/quit$', 'This is the demo - it stays up for whoever opens it next, so it does not quit from here. Close the tab to leave.'),
    # ...and About you's own fields - the name, the picture's Keep, the signature: they change the invented owner, and read "that would
    # reach something real" (the walk, 2026-11-18)
    (r'^/api/(whoami|owner|hand-signature)$', 'This is the demo - its owner is invented, and stays as written.'),
    (r'^/api/tools/run', 'This is the demo - nothing runs, because there are no real systems here to run against.'),
    (r'^/api/(reviews?/\d+/send|tasks/\d+/(handoff|clarify)|board/send|messages/\d+/send)', SENDS),
    # ...and Trust, whose whole effect is that an agent starts on the sender's words: it read "that would reach something real"
    # ...and a goal's step sent to an agent, which is a start like any other
    (r'^/api/terminals(/|$)|^/api/tasks/\d+/(dispatch|code|continue-work|resume|trust|steps/[^/]+/start)$'
     r'|^/api/messages/\d+/dispatch$|^/api/calendar/prepare$', STARTS),
    (r'^/api/tasks/\d+/(wrap|pause|agent/(cancel|stop))$', RECORDED),
    # ...what would ask an AI to read or plan again (a goal's Re-plan): none runs here
    (r'^/api/tasks/\d+/read-ask$', NO_AI),
    (r'^/api/(sync|ingest|poll|msauth|hooks)', 'This is the demo - no mail is fetched; what you see was written in advance.'),
    # ...every press on a report - Run now, Run due now, its switch, Pause - answered as what it is: "would reach something real" stood
    # under each of them (the walk, 2026-11-15)
    (r'^/api/(doc|soul|semantic|reports?/([^/]*/(run|rerun|preview)|due)$|sources(/|$)|dashboards/(compose|preview))', REPORTS_FIXED),
)


def _store():
    """The running app's store, without importing the server (an import runs its startup): the demo is always the server."""
    import sys
    return getattr(sys.modules.get(f'{__package__}.server'), 'store', None)


def refuse_op(op) -> str:
    """'' when a confirmed proposal only writes the demo's database, else the sentence. Making a task of a message is local;
    handing it to an agent is a start."""
    if not op: return ''                                    # no such proposal: the handler's own 404 says so
    kind, p = op.get('kind'), op.get('params') or {}
    if kind == 'idea.act' and p.get('instructions'): return STARTS        # ...his words on an idea start its agent, as on any item (server._start_on_item)
    if kind in LOCAL_OPS or (kind == 'task.create_from_message' and str(p.get('kind') or 'task').lower() == 'task'): return ''
    # ...a letter's Send is played wherever it is pressed (refuse_verdict): the rail's Send is the card's
    if kind == 'review.approve' and (st := _store()) is not None and (rv := st.get_review(int(op.get('target') or 0))):
        return refuse_verdict('approve', rv.get('Kind'))
    # ...WHO DOES IT is a field on the task, unless the answer is an agent, which starts on it (server's task.set_kind: _start_chosen). Each
    # read "that would reach something real" (the walk, 2026-11-18), and so did every press below whose own path says what it is
    if kind == 'task.set_kind':
        from .kinds import AGENT
        return STARTS if str(p.get('kind') or '') in AGENT else ''
    if kind in ('review.approve', 'task.clarify', 'task.handoff', 'task.share', 'task.ask_agent'): return SENDS
    if kind in ('agent.stop', 'agents.stop'): return RECORDED
    if kind in ('dispatch.prepare', 'agent.continue', 'agent.answer', 'agent.tell', 'task.create_from_message', 'task.create_from_text',
                'calendar.prepare', 'task.trust'): return STARTS
    if kind == 'message.retriage': return NO_AI
    if str(kind or '').startswith('report.'): return REPORTS_FIXED
    if str(kind or '').startswith('connection.'): return CONNECTIONS_FIXED
    return OFF


# A REFUSAL IS AN ACT ON THE ITEM (2026-10-19): the demo said "nothing is sent" and left no trace, so the item's revision never moved
# and the Send just refused stayed lit. It is left as that act's own row - Status 'refused', the sentence its Error - which
# rulebook.revision covers and rulebook.failure reads; nothing here can make it go, so it carries no fix.
_ACTS = ((r'^/api/reviews?/(\d+)/(?:send|decide)$', 'review', 'review.approve', 'the reply was not sent'),
         (r'^/api/messages/(\d+)/send$', 'message', 'review.approve', 'the reply was not sent'),
         (r'^/api/tasks/(\d+)/clarify$', 'task', 'task.clarify', 'the question was not sent'),
         (r'^/api/tasks/(\d+)/handoff$', 'task', 'task.handoff', 'it was not handed over'),
         (r'^/api/tasks/(\d+)/(?:continue-work|resume)$', 'task', 'agent.continue', 'the agent did not start again'),
         (r'^/api/tasks/(\d+)/(?:dispatch|code)$', 'task', 'dispatch.prepare', 'no agent started'),
         (r'^/api/operations/([^/]+)/execute$', 'op', None, ''))
def refused(store, path: str, why: str) -> str:
    """Leave the refused act on the item it was pressed on - its OpId, or '' when the path names no item."""
    import uuid
    for pattern, on, kind, what in _ACTS:
        if not (m := re.match(pattern, path)): continue
        params = '{}'
        if on == 'review':
            r = store.get_review(int(m.group(1))) or {}
            tk, ti = ('task', r['TaskId']) if r.get('TaskId') else ('message', r.get('MessageId'))
        elif on == 'op':
            op = store.get_operation(m.group(1)) or {}
            tk, ti, kind, params = op.get('TargetKind'), op.get('TargetId'), op.get('Kind'), op.get('ParamsJson') or '{}'
        else: tk, ti = on, int(m.group(1))
        if not (tk and ti and kind): return ''
        oid = uuid.uuid4().hex[:12]
        store.add_operation({'OpId': oid, 'Kind': kind, 'TargetKind': tk, 'TargetId': int(ti), 'ParamsJson': params, 'Version': 1, 'Status': 'refused',
                             'Error': why, 'OutcomeJson': json.dumps({**({'what': what} if what else {}), 'cause': 'demo', 'retry': False})})
        return oid
    return ''


def refuse_verdict(verb: str, kind: str = 'action') -> str:
    """'' for a verdict that only puts the card down (it writes the demo's own database) and for a letter's Send, which is PLAYED
    (pretend_sent); else the sentence: an action approved - a post, a payment, a push - would run."""
    return '' if not enabled() or verb in ('reject', 'no_reply', 'close_unsent') or verb in ('approve', 'edit') and kind != 'action' else SENDS


# SEND IS PLAYED, NOT REFUSED (the owner, 2026-11-15, of the tour's "press Send - nothing leaves the demo": the press drew a red error on the
# card and "Failed:" on the rail): the letter's own road runs to its end - the card settles, the press is a line in the chat, the task moves
# on - and the one thing that does not happen is the delivery (verdicts._send_snapshot hands the approved letter here instead of to a
# mailbox). What the card then says is the page's own line (sentLine.DEMO_SENT), and a recorded line of the agent's follows it (after_send): nothing here is a real agent
AFTER_SEND = ("That is where your part ends. In your own Taskuary the reply is on its way now, I am told it went, and I watch the "
              "thread for the answer. Here in the demo nothing left this computer.")
def pretend_sent(snapshot: dict) -> dict:
    "What a delivery answers, with nothing delivered: the letter's own channel and people, marked `demo`."
    env, msg = snapshot.get('envelope') or {}, snapshot.get('message') or {}
    to = env.get('to') or [x for x in [msg.get('FromEmail') or msg.get('FromName')] if x]
    return {'channel': env.get('channel') or msg.get('Channel') or 'email', 'to': to if isinstance(to, list) else [to], 'cc': env.get('cc') or [], 'demo': True}
def after_send(store, tid) -> None:
    "The recorded agent's line under a played Send; a letter with no task has no chat to say it in."
    if enabled() and tid: store.add_comment_once(int(tid), 'assistant', 'assistant_agent', AFTER_SEND)


def refuse(method: str, path: str, store=None) -> str:
    """'' when the request may proceed, otherwise the sentence to answer with."""
    if not enabled(): return ''
    if method.upper() in READ_ONLY_METHODS: return ''
    for pattern, why in REFUSALS:
        if re.match(pattern, path): return why
    if method.upper() == 'DELETE' and any(re.match(p, path) for p in ALLOWED_DELETES): return ''
    if method.upper() in ALLOWED_METHODS:
        for pattern in ALLOWED_WRITES:
            if not re.match(pattern, path): continue
            if m := re.match(r'^/api/operations/([^/]+)/execute$', path):
                from . import operations
                st = store if store is not None else _store()
                return refuse_op(operations.get(st, m.group(1))) if st is not None else OFF   # no store to read the kind: shut
            return ''
    return OFF


# ── the canned brain ─────────────────────────────────────────────────────────────────────
CANNED = [
    "Here is what I would do: read the thread, pull the numbers it refers to, and come back with "
    "the two lines that decide it. In the demo I answer from a script - in your own Taskuary this "
    "is your own AI doing the work.",
    "I looked at your list. {list} Ask me to draft a reply and it lands in the task's chat, its Send under it.",
    "That is a report, not a question - give me the schedule and I will write it every morning "
    "before you are up.",
]

def _n(k: int, one: str, many: str) -> str: return f"{k} {one if k == 1 else many}"

def _list_line(store) -> str:
    """The count the rail shows, read from the rail: a line that said "Three things are waiting" beside a rail of nine
    read as the assistant not looking (B23, 2026-10-17). ...and counted as the rail's ON YOU band counts (lanes.on_you, the greeting's
    own count): "25 things are on it, and 5 are waiting" stood beside an ON YOU of 9 (2026-10-19 UI walk)."""
    from . import funnel, lanes
    try: items = funnel.pile(store)['items'] if store is not None else None
    except Exception: items = None
    if items is None: return 'Everything on it is in front of you on the left.'
    yours = lanes.census(items)['on_you']
    if not yours: return 'Nothing is on you right now.'
    return f"{_n(yours, 'thing is', 'things are')} on you - they lead your rail, under {funnel.SECTION_WORDS['task'].upper()}."


# THE DEMO CHAT ANSWERS ITS OWN SUGGESTIONS, AND ONLY THOSE (the owner, 2026-10-28: never decide what typed words mean with a word
# list). A script cannot read what a visitor types, and the keyword router that pretended to (a ref, a name, "remind me", "chase") misread
# as often as it read. So the chat is driven by what the demo SHOWS: the item's own buttons, and these suggestions - each a chip that
# sends its words, answered by the line recorded for it, matched by string equality on those words and nothing looser. Anything else
# typed is told so, with the suggestions under it (with_prompts).
PROMPTS = (
    # (id, the words its chip sends, the recorded answer - {list} is the rail's own count, {task:<fixture title>} that task's link)
    ('list', "What's on me right now?", 'I looked at your list. {list}'),
    ('month_end', 'Open the month-end close', 'Here: {task:Month-end close is short by 4,180}.'),
    ('reports', 'Show me the reports', 'Here: [Reports](#report=reports).'),
    ('reply', 'How does a reply get written?',
     'Open the item and press Reply - the draft lands in its chat, and nothing goes out until you press Send under it. In the demo the drafts '
     'are written ahead of time; in your own Taskuary your own AI writes them from the thread.'),
    ('schedule', 'Can you send me a report every morning?',
     'Yes - in your own Taskuary that is a report: say what it covers and when, and it is written every morning before you are up. '
     "The demo's are recorded ones: [Reports](#report=reports)."),
    # ...and the way in, for a visitor who opened the chat before the rail (seed_tour, the owner 2026-10-30)
    ('tour', 'Where do I start?', "Here: {task:Start here - what Taskuary can do} - its to-do is a short tour of what to try."),
)
ONLY_SUGGESTED = 'In the demo I answer the suggested questions - in your own Taskuary your AI answers anything.'
ASK_ONE = 'Ask one of these: ' + ', '.join(f'“{ask}”' for _, ask, _ in PROMPTS) + '.'
# ...AND IN ITS OWN WORDS (the walk, 2026-11-15): the Assistant's window draws no chips, so "the suggested questions" named questions nobody
# could see - a dead end. The line carries them where it is MADE, so the chat keeps what it said: added to the answer on its way out, the
# kept line was the bare one, and the chat's next read of its thread drew it a second time (the walk, 2026-11-18)
OUT_OF_SCRIPT = f'{ONLY_SUGGESTED} {ASK_ONE}'
def prompt_chips() -> list: return [{'ask': ask, 'label': ask, 'prompt': pid} for pid, ask, _ in PROMPTS]

def with_prompts(out):
    """The suggestions under the line that says they are all the demo answers (concierge.say) - and under nothing else."""
    if isinstance(out, dict) and OUT_OF_SCRIPT in str(out.get('say') or ''):
        out['chips'] = [*(out.get('chips') or []), *prompt_chips()]
    return out

def _task_link(store, title: str) -> str:
    from .store import task_ref
    t = next((t for t in store.list_tasks() if t.get('Title') == title), None) if store is not None else None
    return f"[{task_ref(t['TaskId'])}](#task={t['TaskId']})" if t else title

# ...and a recording a run hands in (ANSWERS_ENV: a JSON file of {the words typed: the answer}) - the browser tests' stand-in for a model,
# so the app's own road for a typed ask (a lit button, a link brought up) is held without a model; the same string equality, never a chip
ANSWERS_ENV = 'TASKUARY_DEMO_ANSWERS'

def _recorded() -> dict:
    fn = os.environ.get(ANSWERS_ENV)
    if not fn: return {}
    try:
        with open(fn, encoding='utf-8') as f: return json.load(f)
    except (OSError, ValueError) as e: logger.warning(f'demo: the recorded answers in {fn} could not be read - {e}'); return {}

def _answer(asked: str, store) -> str:
    store = store if store is not None else _store()
    said = next((a for _, ask, a in PROMPTS if ask == asked), None) or _recorded().get(asked)
    if said is None: return OUT_OF_SCRIPT
    if '{list}' in said: said = said.replace('{list}', _list_line(store))
    if '{task:' in said:
        head, rest = said.split('{task:', 1); title, tail = rest.split('}', 1)
        said = head + _task_link(store, title) + tail
    return said


def _field(text: str, label: str) -> str:
    "One labelled line of a prompt (`LABEL: value`), by its label."
    return next((l[len(label) + 2:] for l in text.splitlines() if l.startswith(label + ': ')), '')


# A DRAFT IS A REPLY, never the assistant's chat line (2026-10-19 UI walk): the responder's prompt was answered from CANNED, and TQ-0001's
# draft read "I looked at your list. 25 things are on it...". A thread the world wrote a draft for gets it; any other gets a holding line
def _draft(user: str) -> str:
    subject = _field(user, 'Subject').strip()
    if subject in DRAFTS: return DRAFTS[subject]
    if hit := next((d for k, d in DRAFTS.items() if k in user), None): return hit
    who = _field(user, 'From').split('<')[0].strip().split(' ')[0]
    return f"Thanks{' ' + who if who and '@' not in who else ''} - I have this, and I will come back to you on it today."


def brain(seed: int = 0, store=None):
    """A model that never leaves the process. Deterministic per conversation, so the demo reads
    the same for everyone who clicks the same thing."""
    from .concierge import OWNER_SAYS
    pick = random.Random(seed)
    def llm(system, user, max_tokens=None, images=None, **kw):
        text = str(user or '')
        if str(system or '').startswith(TILE_SAYS): return _tile(text)
        if str(system or '').startswith('You ARE '): return _draft(text)       # responder.SYSTEM: the owner's own reply
        # ...a report asked for (issue.draft): the tool's own words say where its button is - the canned lines are about the list
        if 'You looked up issue.draft and it says:' in text:
            return ('That is drafted - the button under this opens it, with names and mail taken out, for you to read and submit on GitHub.'
                    if 'Drafted.' in text else "I can't draft that one here.")
        if 'intent' in str(system or '').lower():
            return json.dumps({'intent': 'fyi', 'why': 'the demo files everything it is not sure about'})
        # ...and only triage (the walk, 2026-11-18): every JSON ask got triage's verdict, and its reason was drawn wherever a `why` is -
        # "The AI reads this as one job - the demo files everything it is not sure about" under Split. One the script has no answer for finds nothing
        if 'JSON' in str(system or ''): return '{}'
        # what the person actually typed, out of a prompt that also carries the task, the
        # documents and the conversation - quoting the whole thing back reads as a bug
        asked = [l[len(OWNER_SAYS):].strip() for l in text.splitlines() if l.startswith(OWNER_SAYS)] \
            or [l[6:].strip() for l in text.splitlines() if l.startswith('USER: ')]
        if asked: return _answer(asked[-1], store)
        said = pick.choice(CANNED)
        return said.format(list=_list_line(store if store is not None else _store())) if '{list}' in said else said
    return llm


# A SENTENCE ON A DASHBOARD, ANSWERED FROM A SCRIPT (compose.TILE_SYSTEM): the demo reads no sentence, so every one is drawn as the
# count of the first source, under the owner's own words - enough to see a tile draw, and the rewrite and the remove that follow it
TILE_SAYS = 'You turn ONE sentence'


def _tile(text):
    try: ask = json.loads(text)
    except ValueError: ask = {}
    src = next((s for s in ask.get('sources') or [] if s.get('key')), None)
    if not src: return json.dumps({'cannot': 'The dashboard reads no source yet.'})
    return json.dumps({'component': {'kind': 'stat', 'title': str(ask.get('sentence') or 'Rows')[:38], 'source': src['key'], 'agg': 'count'}})


# ── the demo's machine (F47) ──────────────────────────────────────────────────────────────
# What is installed is a fact about the VISITOR'S computer: an AI tool's card read it through GET routes the deny list lets by - "Installed",
# Update, Connect - in a demo that says nothing real is reachable. Here the machine is invented too: every read of install state answers
# from these, and no GET below touches the host (answer(), the middleware's one guard; clis.detect/tools and agents.runs_here ask here()).
CLIS_HERE = {'claude': '2.1.4', 'codex': '0.152.0'}         # name -> the version "installed"
CLIS_ON = ('claude',)                                       # ...and connected, as Claude Code
TOOLS_HERE = {'agent-browser': '0.9.1'}
NOT_HERE = 'This is the demo - nothing is installed here.'

def here(cmd) -> bool: return re.split(r'[\\/]', str(cmd or ''))[-1].lower().rsplit('.', 1)[0] in {**CLIS_HERE, **TOOLS_HERE}

def cli_rows() -> list:
    from . import clis
    return [{**k, 'installed': k['name'] in CLIS_HERE, 'path': '', 'runs': '', 'store': False, 'install': k['name'], 'installable': False,
             'configured': k['name'] in CLIS_ON, 'updatable': False, 'why_not': '' if k['name'] in CLIS_HERE else NOT_HERE, 'setup': '',
             'version': CLIS_HERE.get(k['name'], '')} for k in clis.KNOWN]

def tool_rows() -> list:
    from . import clis
    return [{**t, 'installed': t['name'] in TOOLS_HERE, 'path': '', 'version': TOOLS_HERE.get(t['name'], ''),
             'latest': TOOLS_HERE.get(t['name'], ''), 'update': ''} for t in clis.TOOLS]

def cli_connections() -> dict: return {n: {'cmd': n} for n in CLIS_ON}

def _cli_conns() -> dict:
    return {'data': [{**r, 'config': {'cmd': r['name']}, 'used_by': [], 'models': {'models': [], 'current': {}, 'choices': [], 'source': 'the demo'}}
                     for r in cli_rows() if r['installed']]}

def _deps() -> dict:
    from . import deps
    return {'can_install': False, 'why': NOT_HERE, 'python': '', 'frozen': False, 'where': '',
            'packages': {k: {'name': deps.pip_name(k), 'installed': True, 'bundled': False} for k in deps.OPTIONAL}}

def _update() -> dict:
    from . import __version__ as v
    return {'current': v, 'how': 'demo', 'latest': v, 'newer': False, 'url': None, 'notes': None, 'error': None, 'waits': '', 'queued': False, 'queued_error': None}

def _wa() -> dict:
    from .messengers import wa_status_line
    st = {'connected': True, 'me': OWNER, 'jid': '', 'phone': '', 'pairing_code': '', 'qr_svg': '', 'reconnect': {}, 'filter': {}, 'admitted': None,
          'turned_away': None, 'last_inbound_at': 0, 'last_failure': None, 'contact_sync': {}, 'logged_out': False, 'bridge': True, 'node': True, 'manager': {}}
    return {**st, **wa_status_line(st)}

# GET path -> the demo's answer. Every route that reads the machine, or reaches past a connection to its system, is answered here and never
# reaches its handler: the deny list shuts the writes, this the reads.
ANSWERS = (
    (r'^/api/cli/detect$', lambda: {'data': cli_rows(), 'tools': tool_rows()}),
    (r'^/api/cli/connections$', _cli_conns),
    (r'^/api/deps$', _deps),
    (r'^/api/update$', _update),
    (r'^/api/connectors/\d+/wa/status$', _wa),
    (r'^/api/connectors/\d+/wa/chats$', lambda: {'data': [{'jid': 'ops@g.us', 'group': True, 'name': 'Ops chat', 'n': 12, 'last': 0, 'snippet': '', 'people': 6, 'self': False}]}),
    (r'^/api/connectors/\d+/linkedin/status$', lambda: {'redirect_uri': '', 'connected': True, 'has_app': True, 'member': OWNER, 'days_left': 58}),
    (r'^/api/connectors/\d+/mail/folders$', lambda: {'data': [{'id': 'inbox', 'name': 'Inbox', 'count': 214, 'well_known': 'inbox'},
                                                             {'id': 'vendors', 'name': 'Vendors', 'count': 38, 'well_known': ''}]}),
    (r'^/api/connectors/\d+/(google|ms|quickbooks|zoho|teller|simplefin)/', lambda: {'detail': OFF, 'demo': True}),
)

def answer(method: str, path: str):
    "The demo's own answer to a GET that would read the host or a real system - None for every other request, and outside the demo."
    if not enabled() or method.upper() not in READ_ONLY_METHODS: return None
    return next((f() for pattern, f in ANSWERS if re.match(pattern, path)), None)


# ── the world, invented ──────────────────────────────────────────────────────────────────
# Northwind Facilities: a plausible mid-size operation with a plausible morning. Everything
# below is written; nobody's mail was borrowed for it.
OWNER = 'Dana Whitfield'
# ...and the owner's own mailbox, at the company the colleagues write from: with no address the owner had no domain, so everyone at
# Northwind was a stranger to the demo (origin.py - a colleague's task read as an outsider's; the UX walk, 2026-10-22)
OWNER_EMAIL = 'dwhitfield@northwind.example'         # ...her own, written as her colleagues' are: About you read "alex@... · Dana Whitfield"
PEOPLE = [('Marcus Reed', 'mreed@northwind.example'), ('Priya Shah', 'pshah@northwind.example'),
          ('Tom Alvarez', 'talvarez@vendor.example'), ('Ruth Bennett', 'rbennett@northwind.example')]

# a freight vendor's people and two colleagues, as Microsoft's directory would give them - never written to in the demo's mail
DIRECTORY = [{'email': 'lortiz@dynamo.example', 'name': 'Lena Ortiz', 'company': 'Dynamo Freight', 'title': 'Billing coordinator'},
             {'email': 'vhale@dynamo.example', 'name': 'Victor Hale', 'company': 'Dynamo Freight', 'title': 'Dispatch lead'},
             {'email': 'nprice@dynamo.example', 'name': 'Nora Price', 'company': 'Dynamo Freight', 'title': 'Account manager'},
             {'email': 'gmoreno@northwind.example', 'name': 'Gail Moreno', 'company': 'Northwind', 'title': 'Controller'},
             {'email': 'eblake@northwind.example', 'name': 'Erin Blake', 'company': 'Northwind', 'title': 'Payroll lead'}]

# THE WORLD IS CONNECTED (F31): its tasks post to LinkedIn and read Teams, WhatsApp and GitHub, so Connections says so - each card on and
# checked, never "0 connected" beside them, and no send card says "LinkedIn isn't connected" (outbound.connect_fix reads these rows)
CONNECTIONS = (    # (Type, Name, ConfigJson, a stand-in secret: a card reads "signed in" off one; nothing ever uses it)
    ('outlook', 'Northwind mail', {'auth': 'user', 'client_id': 'northwind-demo-app', 'account': OWNER_EMAIL, 'name': OWNER}, 'demo'),
    # ...Teams as the company's app, as most are: it reads the ops chat, and a reply there is copied into Teams (outbound.no_sender)
    ('teams', 'Northwind Teams', {'client_id': 'northwind-demo-app', 'tenant_id': 'northwind-demo-tenant'}, 'demo'),
    ('whatsapp', 'WhatsApp', {}, None),
    ('linkedin', 'LinkedIn', {'member_name': OWNER}, 'demo'),
    ('github', 'GitHub', {}, 'demo'),
    # ...and the database its three reports read (REPORTS): without it Connections read "Microsoft SQL Server - not set up · 3 reports"
    # beside reports that "ran 3m ago" off it (the walk, 2026-11-18). Nothing connects to it: its Test is refused like every POST here
    ('mssql', 'Northwind SQL', {'server': 'sql.northwind.example', 'database': 'ops'}, 'demo'),
)
SOURCES = (('outlook', 'email', OWNER_EMAIL), ('teams', 'teams', OWNER_EMAIL), ('github', 'github', 'northwind/ledger'))

def seed_connections(store) -> int:
    ids = {}
    for typ, name, conf, secret in CONNECTIONS:
        had = store.get_connector_by_type(typ)                    # the catalogue's own card, switched on - never a second one beside it
        ids[typ] = store.save_connector({**({'ConnectorId': had['ConnectorId']} if had else {}), 'Type': typ, 'Name': name,
                                         'ConfigJson': json.dumps(conf), 'Secret': secret, 'Active': 1}, 'demo')
        store._exec('UPDATE connector SET LastSyncAt=? WHERE ConnectorId=?', (_at(4), ids[typ]))
    for typ, ch, addr in SOURCES: store.save_source({'Channel': ch, 'Address': addr, 'ConnectorId': ids[typ], 'Active': 1}, 'demo')
    return len(ids)


SEEDS = [
    # (channel, who, subject, body, what triage did, why)
    ('email', 0, 'Month-end close is short by 4,180',
     'The GL export and the bank feed disagree for August. Can you look before Thursday?', 'task',
     'a concrete ask, addressed to you, with a date on it'),
    ('email', 1, 'New starter on Monday - laptop + accounts',
     'Sasha starts Monday in Accounts Payable. Usual kit and the AP group, please.', 'task',
     'onboarding: an ask that has to happen, with a day on it'),
    ('teams', 3, '', 'did the overnight import finish? the dashboard still says yesterday', 'reply',
     'a question a sentence settles - answering IS the work'),
    ('email', 2, 'Invoice 88213 - past due', 'This invoice is 46 days past due. Please advise.',
     'reply', 'a vendor chasing payment: an answer, not a project'),
    ('email', 0, 'FW: Quarterly newsletter', 'Sharing for visibility. No action needed.', 'fyi',
     'copied to keep you in the loop - nothing asked of you'),
    ('teams', 1, '', 'thanks!! that fixed it', 'fyi', 'a thank-you closes a thread, it does not open one'),
]

# what the responder drafted for each reply-only ask above - the owner's yes is all they wait for
DRAFTS = {
    'did the overnight import finish? the dashboard still says yesterday':
        'It finished at 04:10 - the dashboard catches up on its 7:00 refresh.',
    'Invoice 88213 - past due': "Thanks Tom - it is approved and goes out in Friday's payment run.",
}

# EACH AGENT ITS OWN WORK (B23, 2026-10-17): every agent task replayed the month-end transcript, so the census issue's
# terminal talked about the GL export. The coding issue replays its own fix; the GL reconciliation is a general agent's
# task and reads as its conversation (GL_CHAT) - an accountant's task opened as a terminal.
TRANSCRIPT = [
    ('$ claude', .4), ('', .2),
    ("I'll take #214. Reading the census sync first.", 1.1),
    ('→ Read: importers/census_sync.py', .8),
    ('One site with no manager stops the whole run - it should skip that row and say so.', 1.3),
    ('→ Bash: pytest tests/test_census_sync.py -q', 1.0),
    ('  1 failed: test_site_without_manager', .8),
    ('→ Edit: importers/census_sync.py  (skip a row with no manager, log it once)', 1.2),
    ('→ Bash: pytest tests/test_census_sync.py -q', 1.0),
    ('  9 passed', .8),
    ('Fixed and tested. Lakeview syncs again; the row with no manager is skipped and named once', 1.2),
    ('in the log, so the morning report still adds up.', .9),
    ('Push it to a branch and open a pull request for your review?', 1.6),
]
TRANSCRIPTS = [TRANSCRIPT]

def _brief_replay(title: str) -> list:
    """A coding task the seed did not write a recording for still replays its own words, never another task's."""
    return [('$ claude', .4), ('', .2), (f'Reading the ask: {title}', 1.1), ('Nothing changed yet - shall I start on it?', 1.2)]

# the GL reconciliation, as a general agent works it: in plain words, on the task's own conversation
GL_CHAT = [
    ('user', 'Reconcile the August GL export against the bank feed, and flag anything that does not match - the close is Thursday.'),
    ('assistant', 'Reading the August export and the bank feed side by side. The export has 1,284 rows; 4 of them have no '
                  'matching line in the bank feed.'),
    ('assistant', 'Those four are transfers between our own companies. The export leaves them out because there is no outside '
                  'party on them, and the bank feed keeps them. Together they come to 4,180 - the whole difference.'),
    ('assistant', 'I have listed the four on the task, flagged rather than folded in, so the close can see them. Want me to draft a '
                  'note to Marcus saying the 4,180 is explained?'),
]


# Reports are half of what Taskuary does and the demo showed one row of JSON. These are the
# three shapes a real desk schedules - a count by place, money by counterparty, a volume over
# time - so the visitor sees the spreadsheet AND the chart the run hands back, including the
# line chart that only a dated series draws.
REPORTS = [
    ('Headcount by site, nightly', 'Headcount by site',
     [{'site': 'Lakeview', 'headcount': 112}, {'site': 'Riverside', 'headcount': 98},
      {'site': 'Fairhaven', 'headcount': 143}, {'site': 'Oak Ridge', 'headcount': 76},
      {'site': 'Millbrook', 'headcount': 121}]),
    ('AP ageing over 30 days, weekly', 'Past due by vendor',
     [{'vendor': 'Alvarez Supply', 'past_due': 18420.55}, {'vendor': 'Northline Linen', 'past_due': 9310.0},
      {'vendor': 'Kesler Medical', 'past_due': 7715.4}, {'vendor': 'BrightPath IT', 'past_due': 4180.0},
      {'vendor': 'Cardinal Food Svc', 'past_due': 2260.75}]),
    ('Helpdesk tickets by day, last 14', 'Ticket volume by day',
     # ...the fourteen days up to yesterday: fixed in August, "last 14" read "peak 71 on Aug 31, the latest day" in November
     [{'day': str(datetime.now().date() - timedelta(days=14 - i)), 'tickets': n}
      for i, n in enumerate((38, 41, 35, 52, 49, 22, 17, 44, 58, 61, 55, 47, 63, 71))]),
]

REPORT_CRONS = ('0 2 * * *', '0 6 * * 1', '0 6 * * *')          # nightly, weekly on Monday, daily - as their names say

# What the assistant is FOR, in the assistant's own words: it has read the thread, it knows what
# is on the rail, and it says the one thing that decides the next move. The demo used to open
# this pane empty, which showed a chat box and nothing worth chatting about.
ASSIST = [
    ('user', 'what is actually waiting on me this morning?'),
    ('assistant', """Six things came in, four are handled. What is actually yours:

- **{gl} - month-end short by 4,180.** An agent is on it; it found the four transfers between our own companies that the export leaves out.
- **{cutover} - AP cutover Thursday.** Ruth needs a yes or a date. A reply is drafted in its chat.
- **{q3} - Sam wants the Q3 numbers.** Also drafted.

The newsletter, the thank-you and the maintenance notice are filed. Nothing there needs you."""),
    ('user', 'is Thursday safe for the AP cutover?'),
    ('assistant', """Thursday is safe if the export lands first. The reconciliation is done - the four rows are explained and flagged - so the August close can be signed Wednesday night. That was the only thing the cutover was waiting on.

One caveat worth telling Ruth: the AP importer still has a setup step to do on the server (an agent left that on the wall yesterday). If that is not done by Wednesday, Thursday slips a day.

Want me to say that in the draft?"""),
]


# The days BEFORE this one. A demo that opens on a single day ends halfway down the screen and
# reads as an app with six things in it; a week of finished work is what a funnel actually looks
# like, and it is the only way to see the day rail, the scroll and the "already handled" rows -
# which are most of what Taskuary does. Everything here is closed: the open work is today's.
# (days ago, hours into that day, channel, who, subject, body, verdict, why)
HISTORY = [
    (1, 21, 'email', 0, 'Bank feed reconnected - August is complete',
     'The feed dropped on Thursday and has caught up. Nothing is missing.', 'fyi',
     'a notice that something is fixed: nothing is asked'),
    (1, 19, 'teams', 3, '', 'can you approve the Fairhaven PO before you go?', 'reply',
     'a yes-or-no a sentence settles'),
    (1, 16, 'email', 1, 'Agency invoices for October - approve by Friday',
     'Six invoices are queued for approval. The list is attached.', 'task',
     'a batch with a deadline: real work, and it is yours'),
    (1, 13, 'github', 3, '#211 census sync retries forever on a 502',
     'It backs off but never gives up, so a bad night fills the log with the same line.', 'task',
     'an issue with a reproduction: a coding agent can start on this'),
    (1, 9, 'email', 2, 'Statement of account - August',
     'Attached is your statement. No action required.', 'fyi', 'an automated statement, nothing asked'),
    (2, 20, 'email', 0, 'Payroll export mismatched two employee ids',
     'Two rows came through with the old ids after the site merge. Can the export map them?', 'task',
     'a concrete defect in a system you own'),
    (2, 17, 'whatsapp', 3, '', 'badge printer is back, ignore my last', 'fyi',
     'a retraction closes its own thread'),
    (2, 15, 'email', 1, 'RE: New starter on Monday - laptop + accounts',
     'Adding that she needs the AP group and PO approval up to 5k.', 'reply',
     'more detail on a thread already being worked'),
    (2, 11, 'email', 2, 'Price increase effective 1 October',
     'A 4% increase across the contract lines from October.', 'task',
     'a change to a contract you pay: someone has to look before October'),
    (3, 18, 'email', 0, 'Quarter close checklist - anything outstanding?',
     'Sending the checklist round. Reply with anything still open on your side.', 'reply',
     'a round-robin that wants one line back'),
    (3, 14, 'teams', 1, '', 'the Lakeview dashboard is showing yesterday again', 'task',
     'the same symptom as the overnight import: worth a look, not a chat'),
    (3, 10, 'email', 3, 'Vendor portal password reset',
     'Your password was reset as requested.', 'fyi', 'a transactional notice'),
    (4, 21, 'email', 1, 'Fairhaven wifi is down in the east wing',
     'Staff cannot chart from the east wing. The switch cupboard light is amber.', 'task',
     'an outage with people waiting on it'),
    (4, 18, 'teams', 0, '', 'thanks for turning the payroll thing round so fast', 'fyi',
     'a thank-you closes a thread'),
    (4, 15, 'email', 3, 'RE: Month-end close - the bank feed',
     'Confirming the feed is back and the balances agree as of this morning.', 'reply',
     'a confirmation on a thread you are already on'),
    (4, 12, 'github', 0, '#209 nightly import writes the same warning 4,000 times',
     'One row with a null manager, logged once per retry. The log is unreadable by morning.', 'task',
     'noise with a cause: small, and a coding agent can take it'),
    (4, 8, 'email', 2, 'Contract renewal - Cardinal Food Services',
     'Your agreement renews on 1 November. No action is needed to continue.', 'fyi',
     'an auto-renewal notice, nothing asked'),
    (5, 20, 'email', 0, 'Can we get the AP ageing weekly instead of monthly?',
     'Monthly is too late to chase anything. Weekly on Mondays would work.', 'task',
     'a change to something you run: a report, and it is yours'),
    (5, 17, 'whatsapp', 1, '', 'are you around for ten minutes about the cutover?', 'reply',
     'a request for your time: an answer, not a task'),
    (5, 14, 'email', 3, 'Access review - please confirm your team list',
     'Confirm who should keep access to the finance systems by Friday.', 'task',
     'a compliance ask with a name and a date on it'),
    (5, 11, 'teams', 2, '', 'the Riverside export ran clean last night', 'fyi',
     'a green run is not work'),
    (5, 9, 'email', 1, 'FW: Regional operations newsletter',
     'Sharing for visibility.', 'fyi', 'copied to keep you in the loop - nothing asked of you'),
]

# WHAT TRIAGE MADE OF AN FYI (the verdict's `thread`, kept on its own route - store.message_thread): what an FYI's middle opens with,
# "What this says" and "What matters to you" (ItemSections ItemAsk). By its words; an FYI not here has no reading, as an older verdict has none
FYI_READS = {
    'Sharing for visibility.': ('Priya forwarded the regional operations newsletter for visibility', 'Nothing is asked of you - it is for reading when you have a minute'),
    'The feed dropped on Thursday and has caught up. Nothing is missing.': ('The bank feed is back and August is complete', 'The month-end reconciliation can use August as it is'),
    'Attached is your statement. No action required.': ('The August statement of account, sent automatically', 'Nothing to pay or answer - keep it for the close'),
    'Your agreement renews on 1 November. No action is needed to continue.': ('The food services agreement renews by itself on 1 November', 'If you mean to change the contract, it has to be before then'),
}

def _file_fyi(store, f, mid, why, body):
    """An FYI filed as triage files it: its reading on the route, when the world wrote one (FYI_READS)."""
    said = FYI_READS.get(body)
    if not said: return f.route(mid, None, 'file', why)
    return store.add_route(mid, None, 'file', None, why, [], 'triage', verdict={'intent': 'fyi', 'why': why, 'thread': {
        'asking': said[0], 'your_part': said[1], 'others': [], 'asks': [], 'aside': [], 'on_you': []}})


# ── the calendar, scripted (calwrite.py): the demo has no calendar behind it, so the week it answers invites against is this ──
def _workdays(n: int) -> list:
    """The next n working days after today - a demo opened at night or on a weekend still has its week ahead of it."""
    out, d = [], datetime.now().date()
    while len(out) < n:
        d += timedelta(days=1)
        if d.weekday() < 5: out.append(d)
    return out


def agenda() -> list:
    """The owner's busy times, as calendar.agenda's events: the week the invite clashes with and Find a time fits around."""
    d1, d2, d3 = _workdays(3)
    ev = lambda d, a, b, subject, who=(): {'start': f'{d} {a}', 'end': f'{d} {b}', 'subject': subject, 'all_day': False, 'status': 'busy',
                                           'where': '', 'mailbox': 'demo', 'organizer': '', 'who': list(who), 'about': '', 'join': '', 'link': ''}
    return [ev(d1, '09:00', '12:00', 'Quarter-end planning', ('Marcus Reed',)), ev(d1, '15:00', '16:00', '1:1 with Marcus', ('Marcus Reed',)),
            ev(d2, '09:00', '10:30', 'Budget review', ('Priya Shah', 'Tom Alvarez')), ev(d2, '13:00', '14:00', 'Vendor call - Payworth'),
            ev(d3, '11:00', '12:00', 'Site leads sync')]


SET_UPS = {}                            # what the agent sets up at the end of the seed (seed_set_ups): the invite, the dashboard's share


def seed_calendar(store, f) -> int:
    """An invite waiting on Dana's answer that clashes with her planning block, and a thread asking for half an hour - the
    two rows whose buttons answer the calendar. Returns how many it made."""
    from . import calwrite
    d1, d2, _ = _workdays(3)
    ruth, priya = PEOPLE[3], PEOPLE[1]
    c = {'kind': 'request', 'provider': 'outlook', 'mailbox': 'demo', 'event_id': 'demo-event-1', 'ical_uid': 'demo-uid-1', 'update': False,
         'answered': False, 'asks': True, 'subject': 'AP cutover dry run', 'start': f'{d1} 10:00', 'end': f'{d1} 11:00', 'all_day': False,
         'organizer': ruth[0], 'organizer_email': ruth[1], 'attendees': [ruth[1], OWNER_EMAIL]}
    at, clash = calwrite.when(c['start'], c['end']), calwrite.clash_line(store, c['start'], c['end'], skip=c['subject'], events=agenda())
    tid = f.task(title=f"Invite: {c['subject']}", status='open', kind='reply', source='email',
                 Summary=f"{ruth[0]} invited you to {c['subject']}, {at}." + (f' It {clash}.' if clash else '') + ' Accept, decline or propose a new time.')
    mid = f.message(task_id=tid, subject=f"Invitation: {c['subject']}", from_name=ruth[0], from_email=ruth[1], sent_at=f.ago(hours=1),
                    body='A dry run of the AP cutover before Thursday - we walk the export end to end with the team.',
                    conversation_id='email:ap-dry-run', MailMetaJson=json.dumps({'invite': True, 'cal': c}))
    f.route(mid, tid, 'create', f"{ruth[0]} invited you - {at}" + (f' - {clash}' if clash else ''))
    SET_UPS['invite'] = dict(task=tid, mid=mid, cal=c, clash=clash, at=at, who=ruth)          # ...answered by the agent (seed_set_ups)
    # the ask: half an hour on the audit list, the day after - triage's `meet` on the message (store.add_route)
    t2 = f.task(title='Half an hour on the audit list', status='open', kind='reply', source='email')
    m2 = f.message(task_id=t2, subject='Audit list - 30 minutes?', from_name=priya[0], from_email=priya[1], sent_at=f.ago(hours=2),
                   body=f"Can we find 30 minutes {d2.strftime('%A')} to go through the auditors' list before I send it back?",
                   conversation_id='email:audit-30', MeetJson=json.dumps({'minutes': 30, 'from': str(d2), 'to': str(d2)}))
    f.route(m2, t2, 'create', 'she asks for half an hour with you on a named day')
    f.review(t2, m2, draft=f"Yes - {d2.strftime('%A')} works. I'll send an invite.")
    return 2


SPREAD_MIN = 25                          # minutes between the morning's arrivals (seed)


def seed_set_ups(store, f):
    """THE AGENT SETS IT UP LIKE AN EMAIL (the owner, 2026-11-08: "fix it like email or all other actions"): the invite that clashes, answered
    with a new time - the card calwrite.draft makes, Propose this time waiting on the press - and the dashboard shared with Gail on her own
    Teams chat, drawn over its Share with Gail (sharing.agent_share). Made LAST, so every id the recording had before stays as it was."""
    from . import calwrite, general
    from .ingest import INVITE_JOB
    def say(tid, mins, actor, typ, body):
        cid = store.add_comment(tid, actor, typ, body); store._exec('UPDATE comment SET CreatedAt=? WHERE CommentId=?', (_at(mins), cid)); return cid
    # A TURN WHOSE CARD WAITS HAS SAID NOTHING YET, as a real one stands (its call is held at the card) - the screen rules' first run,
    # 2026-12-06: two seeded turns stood with their words beside a card that waited, which no agent's turn does
    held = lambda tid, mins: say(tid, mins, 'assistant', general.ASSISTANT_TYPE, '')
    if (iv := SET_UPS.pop('invite', None)):
        t, mid, c, (who, email) = iv['task'], iv['mid'], iv['cal'], iv['who']
        free = calwrite.free_slots(store, 60, date.fromisoformat(c['start'][:10]), None, avoid=(c['start'], c['end']), events=agenda())[0]
        at = calwrite.when(free['start'], free['end'])
        env = {'kind': 'calendar', 'channel': 'calendar', 'act': 'propose', 'provider': 'outlook', 'connector_id': 0, 'mailbox': 'demo',
               'subject': c['subject'], 'to': [email], 'clash': '', 'event_id': c['event_id'], 'ical_uid': c['ical_uid'], 'start': c['start'],
               'end': c['end'], 'new_start': free['start'], 'new_end': free['end'], 'when': at, 'was': iv['at']}
        rv = f.review(t, mid, kind='outbound', draft=f"I'm in quarter-end planning that morning - would {at} work instead?", Deliver=json.dumps(env),
                      reason=f"Propose {at} for {c['subject']} - press {calwrite.send_word()} and the calendar is told")
        store.update_task(t, {'Kind': 'general', 'Status': 'in_progress', 'Assignee': 'agent:general'}, 'triage')
        # ...the invite came in, the agent was handed it, and its turn said why this time - minutes after the invite's own stamp (the morning's
        # spread moved it, and a turn at a fixed 55 minutes ago read 11:28 PM under an invitation of 11:46 PM)
        came = (datetime.now() - datetime.strptime(str(store.get_message(mid)['SentAt']), '%Y-%m-%d %H:%M:%S')).total_seconds() / 60
        store._exec('UPDATE message SET CreatedAt=? WHERE MessageId=?', (_at(came), mid)); store._exec('UPDATE route SET CreatedAt=? WHERE MessageId=?', (_at(came), mid))
        say(t, came - 1, general.BRIEF_ACTOR, general.USER_TYPE, INVITE_JOB.format(line=f"{who} invited you to {c['subject']}, {iv['at']}"))
        cid = held(t, came - 2)
        store.snap_draft(rv, cid)
    if (sh := SET_UPS.pop('share', None)):
        t = sh['task']; gail = store.list_messages(t)[0]
        # ...his word after the dashboard was built, and the turn it started: its card, nothing said yet
        say(t, 285.2, 'owner', general.USER_TYPE, 'Share it with Gail on Teams.')
        cid = held(t, 285.1)
        rv = f.review(t, gail['MessageId'], kind='draft_reply', reason='the dashboard Gail asked for, to share with her',
                      Deliver=json.dumps({'share': {'report': sh['report'], 'title': sh['title'], 'to': 'Gail Moreno'}}),
                      draft=f"Hi Gail - vendor spend is a dashboard now, refreshed every Monday at 7:00. The last 7 days came to ${sh['last']:,.0f}; "
                            f"Alvarez Supply is the biggest vendor at {sh['alvarez']:.0%} of all spend. Top vendors and categories are on it too.")
        store._exec('UPDATE review SET CreatedAt=? WHERE ReviewId=?', (_at(285.0), rv))
        store.snap_draft(rv, cid)


def seed(store) -> int:
    """Build the demo's world. Idempotent: a home that already has work in it is left alone."""
    from . import artifacts, chatlog, general
    from .store import task_ref
    from .testing import Factory
    if store.list_tasks(): return 0
    f = Factory(store)
    f.actor = 'triage'                     # not the test factory's 't': it is printed on every task
    store.set_setting('owner_email', OWNER_EMAIL, 'demo')
    # what a connected directory named once, so To and Cc can find a vendor's people by their company (peoplesearch.DIR_KEY)
    from . import peoplesearch
    peoplesearch.remember(store, DIRECTORY)
    seed_connections(store)
    # ...and no sent mail to read a signature from: Settings > Replies asked for one on opening, and the demo refused it (a 403 in the page)
    from . import signatures
    store.set_setting(signatures.OFFERED, '1', 'demo')
    made = 0
    refs = {}
    for i, (channel, who, subject, body, verdict, why) in enumerate(SEEDS):
        name, email = PEOPLE[who]
        hours = 2 + i * 3
        conv = f'{channel}:{email or name}'
        # a chat line has no subject of its own, and a rail row is titled by its subject -
        # so the row would read as the sender's name and nothing else
        subject = subject or (body[:60] + ('…' if len(body) > 60 else ''))
        source = None if channel == 'email' else ('Ops chat' if channel == 'teams' else channel)
        said = dict(channel=channel, subject=subject, body=body, from_name=name,
                    from_email=email if channel == 'email' else None, sent_at=f.ago(hours=hours),
                    conversation_id=conv, source_name=source)
        # ...with triage's reading kept on its route, as triage keeps it: a person's ask is then owed an answer (owed.asked)
        # ...its danger read too, and nothing found (triage.danger_read): a hold on it says it was checked (origin.risk)
        read = lambda intent: {'intent': intent, 'why': why, 'title': subject, 'sender_class': 'person', 'danger_read': True}
        if verdict == 'task':
            tid = f.task(title=subject, status='open', kind='general', source=channel)
            mid = f.message(task_id=tid, status='routed', **said)
            store.add_route(mid, tid, 'create', None, why, [], 'triage', verdict=read('task'))
        elif verdict == 'reply':
            # a reply-only ask is a reply waiting for a yes, as triage makes it - filed with no task it
            # read as an fyi: "Invoice 46 days past due. Please advise." with nothing to do about it
            tid = f.task(title=subject, status='open', kind='reply', source=channel)
            mid = f.message(task_id=tid, status='routed', **said)
            store.add_route(mid, tid, 'create', None, why, [], 'triage', verdict=read('reply_only'))
            f.review(tid, mid, draft=DRAFTS.get(body) or DRAFTS[subject])
        else:
            mid = f.message(status='filed', **said)
            _file_fyi(store, f, mid, why, body)
        refs[subject] = tid if verdict != 'fyi' else None
        made += 1

    # ...and the rest of a working morning: a draft waiting on the task, an agent mid-run, reports that
    # filed, a chat, a thread. Every item is written out with its own sender and words - the regression
    # desk's pictures (testing.Factory) carry placeholder bodies ("x", "and one more thing 1") and an
    # earlier pass renamed their subjects in scan order, which put a task's title over another's mail.
    ruth, marcus, priya = PEOPLE[3], PEOPLE[0], PEOPLE[1]
    refs['cutover'] = f.pending_draft(
        title='Can you confirm the AP cutover date?', subject='AP cutover - Thursday?',
        from_name=ruth[0], from_email=ruth[1], sent_at=f.ago(hours=7),
        body='Are we still moving AP over on Thursday? I need to tell the team.',
        draft='Thursday still works - the export will be reconciled by Wednesday night.').tid
    # the agent mid-run: Marcus's month-end difference, handed to a general agent - accounting work, not code
    gl = f.task(title='Reconcile the August GL export', status='in_progress', kind='general')
    gm = f.message(task_id=gl, subject='Reconcile the August GL export', from_name=marcus[0], from_email=marcus[1],
                   body='Can the export be reconciled against the bank feed? Flag anything that does not match - '
                        'the close is Thursday.', sent_at=f.ago(hours=6), conversation_id='email:gl-export')
    f.route(gm, gl, 'create', 'a reconciliation with a clear check: an agent can work it through')
    for role, body in GL_CHAT:
        store.add_comment(gl, OWNER.split()[0] if role == 'user' else 'assistant',
                          general.USER_TYPE if role == 'user' else general.ASSISTANT_TYPE, body)
    refs['gl'] = gl
    store._exec('UPDATE task SET ThreadJson=? WHERE TaskId=?', (json.dumps({
        'asking': f'{marcus[0]} wants the August export reconciled against the bank feed before Thursday', 'your_part': 'Review what the agent flags',
        'others': [], 'asks': [{'mid': gm, 'about': 'reconcile and flag mismatches'}], 'aside': [], 'on_you': ['Decide how to treat the inter-company transfers']}), gl))
    # ONE GOAL (spec 2026-10-12): an outcome with a date, its steps tasks of their own - one done by a coding agent, one waiting
    # on a person past its day, the rest not started. Dana's census migration.
    g = f.task(title='Migrate the census export off the old portal', status='open', kind='task',
               DoneWhen='the nightly census lands in the new ledger for all three sites, and the old portal\'s export is switched off',
               DueAt=(datetime.now() + timedelta(days=45)).strftime('%Y-%m-%d'))
    store.set_task_checklist(g, ['Inventory the fields the old export carries', 'Map them onto the ledger schema',
                                 'Ray: schema sign-off', 'Export job on the new schema', 'Tell the sites the cutover date'], 'owner')
    done = f.task(title='Inventory the fields the old export carries', status='done', kind='general', ParentId=g)
    store.link_step(g, store.checklist_id('Inventory the fields the old export carries'), done, 'owner')
    store.tick_checklist_item(g, store.checklist_id('Inventory the fields the old export carries'), True, 'owner')   # seeded closed: tick it as a close would
    waiting = f.task(title='Ray: schema sign-off', status='waiting', kind='task', ParentId=g, Assignee='person:ray@northwind.example',
                     DueAt=(datetime.now() - timedelta(days=2)).strftime('%Y-%m-%d'))
    store.link_step(g, store.checklist_id('Ray: schema sign-off'), waiting, 'owner')
    refs['goal'] = g
    for (title, chart_title, rows), cron in zip(REPORTS, REPORT_CRONS):
        pic = f.report_row(title=title)
        # ...on the clock its name says (a key the scheduler reads): with none, the Reports page framed each in red - "No schedule - it only
        # runs when you press Run now" - under a name that says nightly (the walk, 2026-11-15). Touched, so nothing is due at this start
        cfg = {**json.loads(store.get_source(pic.sid)['ConfigJson']), 'cron': cron}
        store._exec('UPDATE source SET ConfigJson=? WHERE SourceId=?', (json.dumps(cfg), pic.sid)); store.touch_source(pic.sid)
        body = '\n'.join(json.dumps(r) for r in rows)
        store._exec('UPDATE message SET BodyText=?, Subject=? WHERE MessageId=?',
                    (body, f'{title} - {len(rows)} rows', pic.mid))
        artifacts.attach_report_output(store, pic.mid, chart_title, body)
    # a chat: Sam on WhatsApp, and the answer drafted
    q3 = f.task(title='Can you resend the Q3 numbers?', kind='reply', source='whatsapp')
    qm = f.message(task_id=q3, channel='whatsapp', subject='Can you resend the Q3 numbers?', from_name='Sam Delgado',
                   from_email='@samdelgado', source_name='Sam (whatsapp)', conversation_id='whatsapp:88214',
                   body='Hey - can you resend the Q3 numbers? I lost the file.', sent_at=f.ago(hours=3))
    f.route(qm, q3, 'create', 'a quick ask a reply settles')
    f.review(q3, qm, draft='Sending the Q3 pack now - it is the same file as the board deck.')
    refs['q3'] = q3
    # a thread: three mails on one ask, grouped on one task
    audit, audit_mids = f.task(title='Year-end audit - the first document requests', kind='general'), []
    for n, (subject, body, hours) in enumerate((
            ('Year-end audit - the first document requests',
             'The auditors sent their first list: August bank reconciliations and the AP ageing for Q3.', 5),
            ('RE: Year-end audit - the first document requests', 'They have added the fixed asset register.', 4),
            ('RE: Year-end audit - the first document requests', 'And they would like all of it by the 15th.', 2))):
        m = f.message(task_id=audit, subject=subject, body=body, from_name=priya[0], from_email=priya[1],
                      sent_at=f.ago(hours=hours), conversation_id='email:year-end-audit')
        f.route(m, audit, 'create' if n == 0 else 'attach', 'a request with a list and a date' if n == 0 else 'same conversation thread')
        audit_mids.append(m)
    # triage's reading of the thread, as the verdict's `thread` leaves it on the task (what Came from and the agent's chat open with)
    store._exec('UPDATE task SET ThreadJson=? WHERE TaskId=?', (json.dumps({
        'asking': f'{priya[0]} wants three documents for the auditors by the 15th', 'your_part': 'Gather the bank reconciliations, the AP ageing and the asset register',
        'others': [{'who': priya[0], 'did': 'added the fixed asset register'}], 'asks': [{'mid': audit_mids[2], 'about': 'all of it by the 15th'}],
        'aside': [{'mid': audit_mids[1], 'why': 'an addition to the list'}], 'on_you': ['Send the pack before the 15th']}), audit))
    store._exec('UPDATE task SET ThreadJson=? WHERE TaskId=?', (json.dumps({
        'asking': f'{ruth[0]} asks whether AP still moves over on Thursday', 'your_part': 'Confirm the date', 'others': [], 'aside': [],
        'asks': [], 'on_you': ['Answer so she can tell the team']}), refs['cutover']))
    f.filed_fyi(subject='Vendor portal maintenance window, Sunday 02:00-04:00')
    # the code lane: GitHub is a source like any other - an issue is an ask, a PR is a notice
    gh = f.task(title='northwind/importers#214 - census sync fails when a site has no manager',
                status='open', kind='coding', source='github')
    gid = f.message(task_id=gh, channel='github', subject='#214 census sync fails when a site has no manager',
                    body='Traceback on Lakeview: manager_id is null and the sync aborts the whole run '
                         'rather than skipping the row. Third night in a row.',
                    from_name='Marcus Reed', source_name='northwind/importers',
                    sent_at=f.ago(hours=5), status='routed', conversation_id='github:214')
    why = 'an issue with a traceback in it: a coding agent can start on this now'
    store.add_route(gid, gh, 'create', None, why, [], 'triage', verdict={'intent': 'task', 'why': why, 'danger_read': True})
    f.feed_only(title='northwind/importers#215 - keep inter-company rows in the GL export (open)')
    made += 9 + seed_calendar(store, f)

    # ...and spread across the day: the pictures all stamp themselves 'now', so a demo opened
    # at 8pm showed a morning's work arriving in the same minute
    # ...ALL of the morning's, wherever midnight falls: only what was stamped TODAY was spread, so before mid-afternoon the seeds a few
    # hours back (an fyi 14 and 17 hours ago) kept their stamps across midnight, outside the pipe's reach (funnel_hours), and the demo
    # held two fyi at 08:00 and four at 18:00 (tests/assistant_queries.py, 2026-10-21). The morning is everything from the last day;
    # the week of history is seeded after this and keeps its days.
    # ...over eight hours, not twelve: at 37 minutes apart the oldest row sat a minute inside the pipe's twelve-hour reach, so the tour
    # (seed_tour), which must arrive before it to lead the rail, fell outside it - and an hour of the demo open aged the morning out too
    since = (datetime.now() - timedelta(hours=24)).strftime('%Y-%m-%d %H:%M:%S')
    for i, m in enumerate(store.scan_messages(60)):
        if str(m.get('SentAt') or '') < since: continue
        store._exec('UPDATE message SET SentAt=? WHERE MessageId=?',
                    ((datetime.now() - timedelta(minutes=SPREAD_MIN * i + 11)).strftime('%Y-%m-%d %H:%M:%S'), m['MessageId']))

    # the week behind today: finished, so it reads as history rather than a backlog
    past = []
    for days, hour, channel, who, subject, body, verdict, why in HISTORY:
        name, email = PEOPLE[who]
        when = f.ago(hours=days * 24 + (22 - hour))
        subject = subject or (body[:60] + ('…' if len(body) > 60 else ''))
        source = ('Ops chat' if channel == 'teams' else 'northwind/importers' if channel == 'github'
                  else f'{name.split()[0]} (whatsapp)' if channel == 'whatsapp' else None)
        # a reply that asked something was answered on a task of its own, as triage makes it: seeded routed with no task,
        # it landed under the fyi as "Nothing to decide" over "can you approve the Fairhaven PO?" (B23, 2026-10-17)
        tid = (f.task(title=subject, status='done', kind='coding' if channel == 'github' else 'reply' if verdict == 'reply' else 'general')
               if verdict in ('task', 'reply') else None)
        mid = f.message(task_id=tid, channel=channel, subject=subject, body=body, from_name=name,
                        from_email=email if channel == 'email' else None, sent_at=when,
                        status='filed' if verdict == 'fyi' else 'routed',
                        conversation_id=f'{channel}:{email or name}:{days}', source_name=source)
        if verdict == 'fyi': _file_fyi(store, f, mid, why, body)
        else: f.route(mid, tid, 'create', why)
        if tid: past.append((tid, mid, when, channel, verdict))
        made += 1
    seed_history_work(store, f, past)
    # THE USUAL RECIPIENT, SHOWN (the owner, 2026-10-25: "Hand it to a person" pre-fills the usual recipient): Priya's asks this week went
    # on to Ruth, so Hand it to a person on her new-starter ask opens with Ruth chosen - and nothing goes until it is pressed
    priya_asks = [p[0] for p in past if p[4] == 'task' and (store.get_message(p[1]) or {}).get('FromEmail') == PEOPLE[1][1]]
    for tid in priya_asks[:2]: store.audit('task', tid, 'handoff', 'owner', 'human', {'to': PEOPLE[3][1], 'channel': 'email', 'closed': True})

    store.save_doc('soul', SOUL, 'demo')
    store.save_doc('job', JOB, 'demo')
    store.add_comment(next(t['TaskId'] for t in store.list_tasks()), 'assistant', 'assistant_agent',
                      'The month-end difference is the four inter-company transfers the export drops. '
                      'I can fix the export, or file it for the close to handle - say which.')
    # the owner's own conversation with the task assistant, finished this morning: on the Tasks tab to read
    # back, not an empty card in the walk wearing "triage asked you" (it was created as triage, and open)
    chat = store.create_task({'Title': 'This morning, and whether Thursday holds', 'Status': 'done', 'Kind': 'general',
                              'Source': 'assistant', 'SourceRef': 'assistant:chat'}, 'owner')
    names = {'gl': task_ref(refs['gl']), 'cutover': task_ref(refs['cutover']), 'q3': task_ref(refs['q3'])}
    for role, body in ASSIST:
        store.add_comment(chat, 'Dana' if role == 'user' else 'assistant',
                          general.USER_TYPE if role == 'user' else general.ASSISTANT_TYPE, body.format(**names))
    for kind, agent, body in (
        ('working', 'coding', 'on the census sync (#214) - importers/census_sync.py is mine for the next hour'),
        ('note', 'codex', 'the bank feed keeps inter-company transfers; the export drops them. That is the 4,180'),
        ('ready', 'coding', 'census sync skips a site with no manager, 9 tests green - safe to build on'),
        ('summary', 'the wall', '2026-08-30 - the AP importer needs pyodbc installed before its tests mean anything; '
                                'the census sync is behind a VPN and will not run from a laptop'),
    ):
        store.add_note({'TaskId': None, 'Agent': agent, 'Cwd': '', 'Kind': kind, 'Body': body, 'Files': ''})
    # ...and the Hub: hard-earned discoveries and ideas, voted on by the
    # agents that came after - a shelf with something on it, so the tab shows how the votes work
    from . import hub
    for topic, kind, title, body, votes in (
        ('customer-launch', 'new_idea', 'Give every customer launch a reversible dry-run',
         'A rehearsal exposes ownership and data gaps before a date is promised. Keep the rollback path visible and ask operations to sign off.',
         (('assistant', 1), ('coding', 1))),
        ('importers', 'technical_solve', 'Bound retries by elapsed time, not only attempt count',
         'Backoff intervals vary by provider, so attempt counts created wildly different outages. Use an elapsed-time budget and preserve the final response for diagnosis.',
         (('coding', 1), ('codex', 1))),
        ('importers', 'gotcha', 'The AP importer needs pyodbc on the box before its tests mean anything',
         'Without the driver every test passes vacuously - the SQL Server fixtures skip. pip install pyodbc, then run the suite.',
         (('coding', 1), ('codex', 1), ('gemini', 1))),
        ('gl-export', 'gotcha', 'The bank feed keeps inter-company transfers; the GL export drops them',
         'That is the recurring month-end gap. Reconcile against the feed with the transfers flagged, never silently included.',
         (('codex', 1), ('coding', 1))),
        ('census', 'system', 'The census sync runs behind the office VPN and will not run from a laptop',
         'It reads the old view (census_v1), not the new dashboard tables. Run it from the ops box or over the VPN.',
         (('coding', 1),)),
        ('payroll', 'decision', 'Finance closes on the first Wednesday, not the first business day',
         'Decided with the CFO in July so the bank feed has settled. Anything asking for numbers before then gets the previous month.',
         ()),
    ):
        author = 'assistant' if kind == 'new_idea' else 'coding'
        lid = hub.post(store, title, body, topic, kind, author)['LoreId']
        for who, d in votes: hub.vote(store, lid, d, who)
        if kind == 'new_idea':
            store.lore_comment(lid, 'This would also give sales a concrete readiness signal before confirming a date.', 'coding')
            store.lore_comment(lid, 'Try it on the next two launches and compare escaped issues.', 'owner')
        elif kind == 'technical_solve':
            store.lore_comment(lid, 'The same elapsed-time budget should apply to report polling.', 'assistant')
    seed_ai_usage(store)
    seed_dashboard(store)
    made += seed_agent_day(store, f)
    made += seed_scripts(store, f)
    made += seed_bakery(store, f)
    made += seed_tour(store, f)
    # ...HER COLLEAGUES' MAIL IS VERIFIED, as her Outlook stamps it (channels: Exchange's own word on internal mail, mailauth): her domain is
    # hers only on that proof (senders._known), so the demo's mailbox says what a real one would
    store._exec("UPDATE message SET MailMetaJson=json_set(IFNULL(MailMetaJson, '{}'), '$.auth', 'pass') WHERE Channel='email' AND "
                "IFNULL(Direction, 'in')<>'out' AND lower(FromEmail) LIKE ?", (f"%@{OWNER_EMAIL.rsplit('@', 1)[1]}",))
    seed_set_ups(store, f)
    seed_scene(store, f)
    seed_ai_usage(store)          # ...and the morning's asks, for their "AI used" folds
    chatlog.settled(30)          # ...every card in its chat first: what waits on her is counted off the chat's rows
    run_dashboards(store)
    # ...AND THE PEOPLE WHOSE LETTERS IT HAS DRAFTS FOR ARE ONES SHE TRUSTS (CI 2026-11-19: the vendor's invoice - the tour's Send - stood
    # held behind a Trust the demo refuses, its card drawn nowhere): her Trust, given before the morning, by its one road (senders.vouch)
    from . import origin, senders
    for r in store._rows("SELECT DISTINCT TaskId FROM review WHERE Status='pending' AND TaskId IS NOT NULL"):
        if origin.hold(store, r['TaskId']): senders.vouch(store, store.list_messages(r['TaskId']))
    seed_promise(store, f)
    logger.info(f'demo: seeded {made} items of invented work')
    return made


def seed_promise(store, f) -> None:
    """What she told the vendor the day before - "I'll get back to you tomorrow" - read as a promise due today (sentjudge's reading, kept by its
    one road): owed on the invoice's task, on the opening page beside the vendor's ask. Last, so no message the walks know by its id moves."""
    name, email = PEOPLE[2]
    t = next((t for t in store.list_tasks() if str(t.get('Title') or '').startswith('Invoice 88213')), None)
    if not t: return
    conv = f'email:{email}'
    told = f.message(status='context', direction='out', channel='email', subject='Re: Invoice 88213 - past due', from_name=OWNER,
                     from_email=OWNER_EMAIL, body="Checking with AP - I'll get back to you tomorrow with a payment date.", sent_at=f.ago(hours=30),
                     conversation_id=conv, RecipientsJson=json.dumps({'to': [email]}))
    store.put_sent_verdict(told, conv, False, True, 'get back with a payment date', datetime.now().strftime('%Y-%m-%d'), 'demo')


# ── a day of the general agent's work, finished (the owner, 2026-11-05: "make the general agent fake data showing results like LinkedIn
# posts, all false data but showing what Taskuary can do") ──────────────────────────────────────────────────────────────────────────────
# The demo has no AI, so nothing here runs: every turn is written out as the chat files it - the mail that came in on the right, the
# agent's answer on the left with its words, and what it set up for one press: a LinkedIn post with its chart,
# a reply with a workbook on it, a dashboard, an invoice paid on a vendor's site. Each thread is a believable morning's ask with figures that add up.
SITES_OT = (('Lakeview', 412, 14830, 380, 13680), ('Riverside', 288, 10080, 301, 10540), ('Fairhaven', 596, 22350, 452, 16950),
            ('Oak Ridge', 174, 5920, 190, 6460), ('Millbrook', 351, 12640, 333, 11990))      # site, Sep hours, Sep cost, Aug hours, Aug cost
SPEND_VENDORS = (('Alvarez Supply', 'Supplies', 15800), ('Northline Linen', 'Linen', 7400), ('Kesler Medical', 'Medical', 9100),
                 ('BrightPath IT', 'IT', 5200), ('Cardinal Food Svc', 'Food', 6900))        # vendor, category, a usual week
POST = ("A year and six weeks. Fairhaven has now gone 412 days without a lost-time injury - and across all five Northwind sites, "
        "nobody lost a day to an injury this quarter.\n\nThe number we are proudest of is the one that went up: near-miss reports rose 38% "
        "on the quarter before. People are telling us about the close calls, which is how the next injury never happens.\n\n"
        "Thank you to every shift at Fairhaven, Lakeview, Riverside, Oak Ridge and Millbrook.\n\n#safety #facilities #teamwork")
# (who, channel, subject, body, minutes ago) per thread; then its turns: ('mail', ...) a later message, ('own', ...) the owner's own reply,
# ('trigger', mins, words) Taskuary's short line, ('turn', mins, ran secs, words, summary)
AGENT_DAY = {
    'post': ('Priya Shah', 'pshah@northwind.example', 'email', 'Fairhaven safety milestone - LinkedIn post?',
             'Fairhaven passed a full year without a lost-time injury last week. Could we put something on LinkedIn with the Q3 numbers? '
             'Nothing too corporate - the site team should recognise themselves in it.', 370),
    'overtime': ('Erin Blake', 'eblake@northwind.example', 'email', 'September overtime by site',
                 'Can you pull September overtime hours and cost by site? I need it for the labour review on Thursday.', 330),
    'dashboard': ('Gail Moreno', 'gmoreno@northwind.example', 'teams', 'Vendor spend as a dashboard?',
                  'could we have vendor spend as a dashboard instead of the monthly PDF? weekly is plenty, and I mostly look at the top vendors', 290),
    'research': ('Sam Delgado', '', 'whatsapp', 'Same-day pay - which payroll providers do it?',
                 'Staff keep asking whether they can get paid the same day they work. Which payroll providers actually do that, and what would it cost us?', 250),
    'renewal': ('Ruth Bennett', 'rbennett@northwind.example', 'email', 'Trainly renewal - how many seats?',
                'Can you find the signed Trainly renewal and tell me how many seats we committed to? Finance is asking before the budget call.', 210),
    'portal': ('Marcus Reed', 'mreed@northwind.example', 'email', 'PhishGuard renewal invoice INV-3391',
               'PhishGuard sent the renewal invoice - INV-3391, $4,860, due Friday. Can you pay it on their portal with the card on file?', 180),
}


# ...and what is typed into one of those chats: kept, and answered in words that say why nothing ran (server._demo_turn)
CHAT_TURN = ('This is the demo, so no agent runs here - the turns above were written in advance to show what it does. In your own '
             'Taskuary, what you type here goes straight to the agent on this task, and its answer lands in this chat.')
# ...and on a task the visitor just made there are no turns above to point at (agent-flow audit, 2026-11-07)
NEW_CHAT_TURN = ('This is the demo, so no agent runs here. In your own Taskuary, what you type here goes straight to the agent on this '
                 'task, and its answer lands in this chat.')
def chat_turn(had_turns: bool) -> str: return CHAT_TURN if had_turns else NEW_CHAT_TURN


def _at(mins: float) -> str: return (datetime.now() - timedelta(minutes=mins)).strftime('%Y-%m-%d %H:%M:%S')


def _sheet(rows) -> tuple:
    """(extension, bytes): a workbook where openpyxl is installed (the desktop app ships it), else the same rows as CSV."""
    import csv, io
    try:
        from openpyxl import Workbook
        wb = Workbook(); ws = wb.active; ws.title = 'Overtime'
        for r in rows: ws.append(list(r))
        from openpyxl.styles import Font
        for c in ws[1]: c.font = Font(bold=True)
        buf = io.BytesIO(); wb.save(buf); return '.xlsx', buf.getvalue()
    except ImportError:
        buf = io.StringIO(); csv.writer(buf).writerows(rows); return '.csv', buf.getvalue().encode()


def _made(tid: int, name: str, data: bytes, mins: float) -> str:
    """A file the agent made, in the task's outputs folder, dated when it made it (its turn claims it: server._assistant_payload)."""
    from . import outputs
    out = outputs.folder(tid); out.mkdir(parents=True, exist_ok=True)
    p = out / name; p.write_bytes(data)
    t = (datetime.now() - timedelta(minutes=mins)).timestamp(); os.utime(p, (t, t))
    return name


# A PATH IN THE AGENT'S WORDS IS THE THING ON HIS COMPUTER (localpaths.py): two scripts saved in a folder of the demo's own home, and the
# agent's line that names it - drawn as a link, its click shown in his file manager. Made just before the tour, which stays the last task
SCRIPTS = {'backup-shares.ps1': "# Copies the shared drives to the backup volume every night\nrobocopy \\\\files\\shared D:\\backup\\shared /MIR /R:2\n",
           'check-disk.ps1': "# Says which volumes are under 15% free\nGet-Volume | Where-Object { $_.SizeRemaining / $_.Size -lt 0.15 }\n"}


AGENT_BRIEF = ('THIS TASK CAME IN BY MAIL. Read the thread, do the work it asks, leave anything that goes out as a draft for the owner, '
               'and end with where the owner stands: what this is about, what you did, and the next steps.')


def seed_scripts(store, f) -> int:
    from . import general, localpaths
    d = localpaths.home() / 'Downloads' / 'night-scripts'; d.mkdir(parents=True, exist_ok=True)
    for name, body in SCRIPTS.items(): (d / name).write_text(body, encoding='utf-8')
    tid = f.task(title='Night scripts for the file server', status='in_progress', kind='general', source='email', Assignee='agent:general')
    mid = f.message(task_id=tid, channel='email', subject='Night scripts for the file server', from_name='Ray Colton', from_email='rcolton@northwind.example',
                    body='Could you write the two scripts we talked about - the nightly copy of the shared drives, and a check for volumes running '
                         'low? Save them somewhere I can pick them up.', sent_at=_at(95), conversation_id='email:demo-scripts')
    store._exec('UPDATE message SET CreatedAt=? WHERE MessageId=?', (_at(95), mid))
    store._exec('UPDATE route SET CreatedAt=? WHERE RouteId=?', (_at(95), f.route(mid, tid, 'create', 'an ask an agent can work through')))
    did = ('Saved and verified both scripts in Downloads\\night-scripts. `backup-shares.ps1` mirrors the shared drives to the backup '
           'volume; `check-disk.ps1` lists any volume under 15% free.')
    for actor, typ, body, mins in ((general.BRIEF_ACTOR, general.USER_TYPE, AGENT_BRIEF, 94.5), ('assistant', general.ASSISTANT_TYPE, did, 80)):
        cid = store.add_comment(tid, actor, typ, body); store._exec('UPDATE comment SET CreatedAt=? WHERE CommentId=?', (_at(mins), cid))
    return 1


def seed_agent_day(store, f) -> int:
    """The general agent's finished work on six of the morning's asks. Returns how many messages it wrote."""
    from . import chatlog, config, general, outputs, reports, turnend, verdicts
    made, tids = 0, {}
    # ...six more rows than the rail's old cap held (funnel_max, a retained value nothing applies now)
    store.set_setting('funnel_max', '40', 'demo')
    stamp = lambda table, col, rid, mins: store._exec(f'UPDATE {table} SET CreatedAt=? WHERE {col}=?', (_at(mins), rid))
    def mail(tid, who, email, channel, subject, body, mins, why='', out=False):
        nonlocal made
        mid = f.message(task_id=tid, channel=channel, subject=subject, body=body, from_name=who, from_email=email or None, sent_at=_at(mins),
                        conversation_id=f'{channel}:demo-agent-{tid}', direction='out' if out else 'in',
                        source_name={'teams': 'Ops chat', 'whatsapp': f'{who.split()[0]} (whatsapp)'}.get(channel))
        stamp('message', 'MessageId', mid, mins)
        stamp('route', 'RouteId', f.route(mid, tid, 'attach' if why == 'same' else 'create', why or 'an ask an agent can work through'), mins)
        made += 1; return mid
    def said(tid, mins, kind, body, turn=None):
        # a turn's last words are its answer (`turn`: what it did, then what it leaves on him - in words)
        if body is None: body = '\n\n'.join([turn['did'], *turn.get('on_you', [])])
        actor, typ = {'brief': (general.BRIEF_ACTOR, general.USER_TYPE), 'owner': ('owner', general.USER_TYPE),
                      'turn': ('assistant', general.ASSISTANT_TYPE)}[kind]
        cid = store.add_comment(tid, actor, typ, body); stamp('comment', 'CommentId', cid, mins)
        return cid
    for key, (who, email, channel, subject, body, mins) in AGENT_DAY.items():
        tid = tids[key] = f.task(title=subject, status='in_progress', kind='general', source=channel, Assignee='agent:general')
        stamp('task', 'TaskId', tid, mins)
        mail(tid, who, email, channel, subject, body, mins)
        said(tid, mins - .5, 'brief', AGENT_BRIEF)

    # 1. A LINKEDIN POST, with the chart it made: the post waits on the owner's press, as the connector's action card draws it
    t = tids['post']
    pic = _made(t, 'fairhaven-safety-q3.png', (Path(__file__).parent / 'demo_assets' / 'fairhaven-safety-q3.png').read_bytes(), 368.5)
    rv = f.review(t, None, kind='action', reason='a LinkedIn post to approve', draft=json.dumps(
        {'action': 'run_tool', 'type': 'linkedin_post', 'text': POST, 'image': pic, 'visibility': 'PUBLIC', 'publish': 'now'}))
    stamp('review', 'ReviewId', rv, 368.4)
    said(t, 368.2, 'turn', None,
         {'did': 'Read the Q3 safety log: no lost-time injuries at any site this quarter, Fairhaven at **412 days**, and near-miss reports '
                 'up **38%** on Q2 (48 to 66). Wrote the post and made its chart.'})

    # 2. A WORKBOOK AND A REPLY, then a second mail on the thread and a second turn: the first turn keeps its draft as it was, read-only
    t = tids['overtime']
    tot = lambda i: sum(r[i] for r in SITES_OT)
    ext, book = _sheet([('Site', 'September hours', 'September cost')] + [(s, h, c) for s, h, c, _, _ in SITES_OT] + [('Total', tot(1), tot(2))])
    first = _made(t, f'September overtime by site{ext}', book, 327)
    rv = f.review(t, store.list_messages(t)[0]['MessageId'], kind='draft_reply', reason='the overtime figures Erin asked for',
                  draft=f'Hi Erin,\n\nSeptember overtime came to {tot(1):,} hours and ${tot(2):,} across the five sites. Fairhaven is about a third '
                        f'of it (596 hours, $22,350) - two night-shift vacancies covered with overtime since the 8th.\n\nThe breakdown by site is '
                        f'in the attached workbook.\n\nDana')
    stamp('review', 'ReviewId', rv, 326.6)
    c1 = said(t, 326.4, 'turn', None,
         {'did': f'Totalled September overtime by site: {tot(1):,} hours, ${tot(2):,}. Fairhaven is a third of it (596 h, $22,350) - '
                      f'two night-shift vacancies covered since 8 September. Made `{first}`.'})
    store.snap_draft(rv, c1)
    mail(t, 'Erin Blake', 'eblake@northwind.example', 'email', 'RE: September overtime by site',
         'Thanks - could you put August next to it so we can see what changed? The review is Thursday at 10.', 141, why='same')
    said(t, 140.5, 'brief', AGENT_BRIEF)
    turnend.begin(store, t, f't:demo-{t}', {'started': time.time()}, state='working')       # ...a turn at work rewrites the draft, as a live one does
    dh, dc = tot(1) - tot(3), tot(2) - tot(4)
    ext, book = _sheet([('Site', 'August hours', 'September hours', 'Change', 'August cost', 'September cost', 'Change')]
                       + [(s, ah, h, h - ah, ac, c, c - ac) for s, h, c, ah, ac in SITES_OT]
                       + [('Total', tot(3), tot(1), dh, tot(4), tot(2), dc)])
    second = _made(t, f'Overtime by site - August and September{ext}', book, 139)
    # ...and it answers her SECOND mail: left pinned to the first, the redraft read as one the thread had moved past - "New messages arrived
    # after this draft", Redraft its only button and no AI to press it for, on the task the tour sends the visitor to press Send on
    store._exec('UPDATE review SET DraftText=?, MessageId=? WHERE ReviewId=?', (
        f'Hi Erin,\n\nHere are August and September side by side. Overtime rose {dh} hours ({dh / tot(3):.0%}) and ${dc:,} '
        f'({dc / tot(4):.1%}) to {tot(1):,} hours and ${tot(2):,}.\n\nFairhaven is nearly all of the increase (+144 hours, +$5,400) - the two '
        f'night-shift vacancies. Riverside and Oak Ridge came down a little.\n\nThe workbook is attached, by site, with the change for each.\n\nDana',
        max(m['MessageId'] for m in store.list_messages(t)), rv))
    verdicts.attach(store, rv, second, (outputs.folder(t) / second).read_bytes(), 'assistant')
    stamp('review', 'ReviewId', rv, 138.8)          # ...written AFTER her second mail: a draft older than it reads as one the thread moved past
    chatlog.advance(store, t)                       # ...so its card stands in that turn before the turn's words are filed
    c2 = said(t, 138.6, 'turn', None,
         {'did': f'Put August beside September: overtime is up **{dh} hours ({dh / tot(3):.0%})** and **${dc:,} ({dc / tot(4):.1%})**. '
                      f'Fairhaven is nearly all of it (+144 h, +$5,400); Riverside and Oak Ridge went down. Made `{second}` and redrafted the reply.'})
    store.snap_draft(rv, c2)

    # 3. A DASHBOARD it set up, on the rows it exported - beside the reports, refreshed every Monday
    t = tids['dashboard']
    today = datetime.now().date()
    days = [d for d in (today - timedelta(days=n) for n in range(182)) if d.weekday() < 5]          # a payment run every working day, two quarters of them
    rows = [(str(d), v, cat, round(base / 5 * (1 + .18 * ((d.toordinal() * 7 + i * 11) % 9 - 4) / 4)))
            for d in days for i, (v, cat, base) in enumerate(SPEND_VENDORS)]
    # ...the AP export it read, where an export lands - not among the task's outputs: the dashboard is what it made
    export = config.home() / 'exports' / 'ap-payments-daily.csv'; export.parent.mkdir(parents=True, exist_ok=True)
    export.write_text('day,vendor,category,amount\n' + ''.join(f'{a},{b},{c},{d}\n' for a, b, c, d in rows), encoding='utf-8')
    week = str(today - timedelta(days=6)); last = sum(d for a, *_, d in rows if a >= week)
    # ...on Mondays at 7:00, as the agent says it refreshes - in a key the scheduler reads: `weekly_at` was no clock at all, and the page
    # framed the dashboard red with "No schedule" (the product audit, 2026-11-08)
    spec = {'type': 'dashboard', 'title': 'Vendor spend, weekly', 'cron': '0 7 * * 1',
            'sources': [{'key': 'spend', 'label': 'AP payments', 'type': 'local_file', 'path': str(export), 'date': 'day'}],
            'filters': {'range': 90},
            'components': [{'kind': 'stat', 'title': 'Last 90 days', 'source': 'spend', 'agg': 'sum', 'y': 'amount', 'unit': 'USD'},
                           {'kind': 'stat', 'title': 'Last 7 days', 'source': 'spend', 'agg': 'sum', 'y': 'amount', 'range': 7, 'unit': 'USD'},
                           {'kind': 'stacked', 'title': 'Spend by day', 'source': 'spend', 'x': 'day', 'y': 'amount', 'agg': 'sum', 'series': 'vendor', 'w': 4},
                           {'kind': 'bar', 'title': 'Top vendors', 'source': 'spend', 'x': 'vendor', 'y': 'amount', 'agg': 'sum', 'limit': 5, 'w': 2},
                           {'kind': 'bar', 'title': 'By category', 'source': 'spend', 'x': 'category', 'y': 'amount', 'agg': 'sum', 'w': 2}]}
    sid = store.save_source({'Channel': 'report', 'Address': spec['title'], 'Active': 1, 'ConfigJson': json.dumps(spec)}, 'demo')
    try: reports.run_one(store, store.get_source(sid), None, 'schedule')
    except Exception as e: logger.warning(f'demo: the vendor spend dashboard did not run - {e}')
    alvarez = sum(d for _, v, _, d in rows if v == 'Alvarez Supply') / sum(d for *_, d in rows)
    SET_UPS['share'] = dict(task=t, report=sid, title=spec['title'], last=last, alvarez=alvarez)  # ...shared with Gail (seed_set_ups)
    said(t, 285.6, 'turn', None,
         {'did': f'Built **[Vendor spend, weekly](#report={sid})** on six months of AP payments, beside your reports. It refreshes Mondays at 7:00. '
                 f'The last 7 days came to **${last:,.0f}**; Alvarez Supply is the biggest vendor, **{alvarez:.0%}** of all spend. '
                 'She asked on Teams.'})

    # 4. A RESEARCH ANSWER with its sources, and the decision it leaves with the owner
    t = tids['research']
    ask = 'Decide whether to offer same-day pay - it changes what staff pay, so it is yours, not mine. Say if I should ask Payworth for terms for 540 staff'
    said(t, 247.8, 'turn', None,
         {'did': 'Compared three ways to offer it to our 540 staff, cheapest to switch on first:\n\n'
                 '- **Payworth Instant** - built into the payroll we already run. No cost to Northwind; staff pay $1.99 per instant transfer, '
                 'up to half of what they have earned. [payworth.example/instant](https://payworth.example/instant)\n'
                 '- **Spendly Pay** - a separate app fed from Payworth. Free to staff; we pay $2.50 per enrolled employee a month '
                 '(about $8,100 a year at half take-up). [spendly.example/pay](https://spendly.example/pay)\n'
                 '- **ShiftCash** - a pay card, free to both sides, but it needs a new bank file every pay run. '
                 '[vendor.example/shiftcash](https://vendor.example/shiftcash)', 'on_you': [ask]})

    # 5. THE OWNER ANSWERED THE THREAD THEMSELVES: the agent sees it, and recommends closing - it never closes the task
    t = tids['renewal']
    rv = f.review(t, store.list_messages(t)[0]['MessageId'], kind='draft_reply', reason='the seat count Ruth asked for',
                  draft='Hi Ruth,\n\nThe signed Trainly renewal is for 180 seats at $42 a seat a year - $7,560 - renewing on 1 December. '
                        'Changing the count needs 60 days\' notice, so it is fixed for this term.\n\nDana')
    stamp('review', 'ReviewId', rv, 208.3)
    c1 = said(t, 208.1, 'turn', None,
         {'did': 'Found the signed renewal: 180 seats at $42 a seat a year ($7,560), renewing 1 December, 60 days\' notice to change the count. Drafted the answer to Ruth.'})
    store.snap_draft(rv, c1)
    mail(t, OWNER, OWNER_EMAIL, 'email', 'RE: Trainly renewal - how many seats?',
         'Ruth - 180 seats, renews 1 Dec at $7,560 a year. The notice date for changing it has passed, so that is what we budget.', 96, why='same', out=True)
    store._exec("UPDATE review SET Status='rejected', DecidedAt=?, DecidedBy='owner' WHERE ReviewId=?", (_at(95.9), rv))
    said(t, 95.5, 'brief', 'You answered Ruth on the thread yourself.')
    said(t, 95.2, 'turn', None,
         {'did': 'I see you answered Ruth there - 180 seats, $7,560, renewing 1 December. '
          'The draft I left is not needed. I recommend closing: press **Mark done**.'})

    # 6. A BROWSER HAND-OVER: it signs in through the owner, fills the payment, and hands the Pay press over; then it confirms the payment
    t = tids['portal']
    said(t, 177.6, 'turn', None,
         {'did': 'Opened the PhishGuard billing portal at portal.phishguard.example. It asks for a sign-in before it shows any invoice - '
                 'sign in on the page beside this chat, or through the secure sign-in link. I never see the password.'})
    said(t, 171, 'brief', 'Signed in to the site')
    said(t, 168.7, 'turn', None,
         {'did': 'Filled the payment for INV-3391, $4,860.00 on the card ending 4417. '
          'Your turn on the page: press Pay.'})
    # ...the press on the page is theirs, said as every press of theirs is (browsergate.pressed, general.PRESSES) - never a line by Taskuary
    store.audit('task', t, 'browser_act_pressed', 'owner', 'human', {'site': 'portal.phishguard.example', 'btn': '"Pay"', 'by': 'page'})
    store._exec('UPDATE audit SET CreatedAt=? WHERE Id=(SELECT MAX(Id) FROM audit)', (_at(165),))
    said(t, 164.2, 'turn', None,
         {'did': 'Paid: **INV-3391, $4,860.00**, confirmation **PG-77120**. PhishGuard shows the '
                 'invoice as paid and sends its receipt to accounts payable. The browser is closed.'})
    # ...and each run's own word, as a real session's hooks leave it (workerstate.ended): finished, so the rail and the Board say the agent is
    # done and waiting on the owner - never "waiting to start" over a chat with its answers in it
    import uuid
    for tid in tids.values():
        turns = [c['CreatedAt'] for c in store.list_comments(tid) if c.get('ActorType') == general.ASSISTANT_TYPE]
        sid = uuid.uuid4().hex[:12]
        for kind, t in (('working', min(turns)), ('finished', max(turns))):
            eid = store.add_worker_event({'TaskId': tid, 'Sid': sid, 'Kind': kind, 'Source': 'demo', 'EventId': f'demo-{sid}-{kind}'})
            store._exec('UPDATE worker_event SET CreatedAt=? WHERE Id=?', (t, eid))
    return made


# THE DEMO OPENS ON A TOUR (the owner, 2026-10-30: "when you open it it first opens on a task list todo to get sense of what it can
# do"). One task whose to-do is the app's own moves, each one a press that works here, in the words the buttons say (buttons.json) -
# a visitor dropped on a morning of somebody's work had nowhere to start. It is the OLDEST row under Tasks, so the rail draws it
# first and the walk starts on it (funnel.order_key: a section, then oldest first); it is made LAST so every other task and message
# keeps the number the tests and the static demo know it by.
TOUR = 'Start here - what Taskuary can do'
TOUR_BODY = ('Welcome to the demo. Northwind, its people and their mail are invented, and nothing you press here reaches anyone. '
             'The to-do on this task is a short tour - each step is something you can try in the demo. Tick a step as you go, '
             'and press Mark done when you are through.')
TOUR_STEPS = (                           # in the order they are read: the to-do draws newest first, so they are stored the other way round
    'Open "Reconcile the August GL export": Came from is what arrived, Agent is one chat - its turns and what it set up for you',
    'See what an agent sets up for one press: open "Fairhaven safety milestone" - a LinkedIn post with its chart, waiting on Post to LinkedIn',
    'Walk your work with Next and Back - Next goes down the rail, Back comes up it',
    'Watch an agent work: open "northwind/importers#214" and read its run in the Agent pane',
    'Send a reply: open "Invoice 88213 - past due", read the draft in its chat and press Send - nothing leaves the demo',
    'Put one off from Came from: Remind me, or Not for me, on "New starter on Monday"',
    'Open a report under Reports, then ask the chat pill "What\'s on me right now?"',
)


def seed_tour(store, f) -> int:
    """The tour task, arrived a few minutes before the oldest of the morning's work, so it leads the rail and the walk."""
    fmt, since = '%Y-%m-%d %H:%M:%S', datetime.now() - timedelta(hours=24)
    oldest = min((s for m in store.scan_messages(200) for s in [str(m.get('SentAt') or '')] if s >= since.strftime(fmt)), default=None)
    at = ((datetime.strptime(oldest, fmt) if oldest else datetime.now()) - timedelta(minutes=7)).strftime(fmt)
    # the owner's own to-do ('you made it', origin.of_task; an own note, which nobody wrote and nobody waits on a reply to) - as an email
    # from "Taskuary" its Close out read "Reply to Taskuary · Not drafted yet" and offered Draft reply, and its kind said an agent works it
    tid = f.task(title=TOUR, status='open', kind='task', source='own', OriginBase='owner')
    mid = f.message(task_id=tid, channel='own', subject=TOUR, body=TOUR_BODY, from_name='Taskuary', sent_at=at, conversation_id='demo:tour')
    f.route(mid, tid, 'create', 'the tour of the demo: every step is something to try here')
    store.set_task_checklist(tid, list(reversed(TOUR_STEPS)), 'owner')
    store._exec('UPDATE task SET CreatedAt=?, TrustedThrough=? WHERE TaskId=?', (at, mid, tid))
    return 1


# ...and the canvas OPENS on it (TaskHubPage): leading the rail alone opened the demo on the greeting, the tour one press away. The
# browser tests boot this world to drive everything else from the greeting, so their harness turns the opening off (OPENS_ENV=0).
OPENS_ENV = 'TASKUARY_DEMO_OPENS_TOUR'

# ...ON WORK, NOT A CHECKLIST (the owner, 2026-11-15: "it should open on open task or open dashboard"): the tour's to-do was the first
# thing a visitor saw. The demo opens on what an agent made - the LinkedIn post with its chart, one press from going out - and the tour
# stays the first row on the rail for whoever wants it. Any open task stands in if that one was closed; never the empty greeting.
SHOWCASE = 'Fairhaven safety milestone - LinkedIn post?'

def opens(store) -> dict | None:
    """What a visitor's first view opens on: THE DASHBOARD OF REPORTS (the owner, 2026-11-22: "it should open on the dashboard of reports") -
    Taskuary at a glance, the one every install comes with - else the agent's finished post while it is open, else the first open task."""
    if not enabled() or os.environ.get(OPENS_ENV, '1') == '0' or store is None: return None
    from .dashboards import GLANCE
    # ...found by its title, which a report keeps as its Address (2026-11-24: matched on a Name no source has, the demo opened on a task)
    if (d := next((s for s in store.list_sources() if s.get('Channel') == 'report' and s.get('Address') == GLANCE['title']), None)):
        return {'report': d['SourceId']}
    live = [t for t in store.list_tasks() if t.get('Status') not in ('done', 'dropped')]
    t = next((t for t in live if t.get('Title') == SHOWCASE), None) or next(iter(live), None)
    return {'tid': t['TaskId']} if t else None


SOUL = """# SOUL.md - the operator's document

You work for **Dana Whitfield**, who runs IT and finance systems for Northwind Facilities.
You are the funnel between everything inbound and Dana's attention.
**Nothing sends or ships without Dana's approval.**

## What counts as a task
- A concrete request to DO something: fix, change, build, investigate, produce.
- A question a sentence settles is a reply, not a task.
- Cc'd-for-visibility threads, newsletters and thank-yous are fyi.

## How we respond
- Plain, brief, warm-professional. Sign as Dana. No filler.

## Escalate (a human decides) when
- Money, vendors, contracts, credentials or an external commitment is involved.

## Systems and repositories
- The GL export, the census database, the AP importers.

## People
- The CFO outranks everyone; the helpdesk reports to Dana; vendors get a polite no by default.

<!-- this is a demo: Dana, Northwind and everyone in it are invented -->
"""

# What the job IS, as "Generate from history" would have read it out of three months of Dana's mail - the
# shape every demo arrival is weighed against. Invented, like everyone in it.
JOB = """# JOB.md - what Dana's job is

## The job
- Keep the finance and census systems of Northwind Facilities running and reconciled: the GL export, the
  AP importers, the census database, and the helpdesk queue that sits in front of them.

## Learned from your mail history
<!-- fromhistory:start -->
_generated 2026-09-30 09:12 — 412 inbound + 188 sent from the last 90 days across 1 mailbox(es), read over Graph_

### What my job is
- I own the systems the month-end close depends on, and I'm the person the business writes to when a
  number does not match.

### What I am responsible for
- Month-end differences between the GL export and the ledger, every month.
- AP importer failures and vendor file formats, weekly.
- Census corrections and access to the census database, weekly - answered within the day.
- Helpdesk escalations about finance tools, when the helpdesk cannot settle them.

### Who I work with
- The CFO's office writes most - questions about totals and the timing of the close.
- The helpdesk hands up what it cannot settle; I answer the same day.
- Vendors write about imports and renewals; renewals go to the CFO, imports I settle.

### Recurring cadences
- Month-end close, the first three working days of the month: the difference thread opens every time.
- Vendor statement imports, weekly, Monday or Tuesday.
- Quarterly access review of the census database.

### Decisions I make, and what I hand up
- I decide fixes, imports, access and priorities in the queue.
- Money, contracts and renewals go to the CFO; credentials and policy to IT security.

### What I protect
- The close finishing on time with a number nobody has to explain twice.
- Census data being right before anyone downstream reads it.
<!-- fromhistory:end -->

<!-- this is a demo: Dana, Northwind and everyone in it are invented -->
"""


# ONE DASHBOARD, drawn from the demo's own tables (taskuary_data), so the preset library can be seen without a real source:
# what came in and from where, what it became, and what is still open. Run once at seed time - no AI - like a scheduled run.
DASHBOARD = {'type': 'dashboard', 'title': 'Northwind desk', 'daily_at': '07:00',
             'sources': [{'key': 'tasks', 'label': 'Tasks', 'type': 'taskuary_data', 'dataset': 'tasks', 'days': 90, 'date': 'arrived'},
                         {'key': 'mail', 'label': 'Mail in', 'type': 'taskuary_data', 'dataset': 'mail', 'days': 90, 'date': 'day'}],
             'filters': {'range': 7, 'segment': 'channel'},
             'components': [
                 {'kind': 'stat', 'title': 'Open tasks', 'source': 'tasks', 'agg': 'count', 'where': {'state': 'open'}, 'range': False},
                 {'kind': 'stat', 'title': 'Came in', 'source': 'mail', 'agg': 'count'},
                 {'kind': 'stat', 'title': 'Became tasks', 'source': 'mail', 'agg': 'count', 'where': {'became_task': 'yes'}},
                 {'kind': 'progress', 'title': 'Closed toward 25 this week', 'source': 'tasks', 'agg': 'count', 'where': {'state': 'closed'}, 'target': 25},
                 {'kind': 'stacked', 'title': 'Mail in by day', 'source': 'mail', 'x': 'day', 'series': 'channel', 'w': 2},
                 {'kind': 'bar', 'title': 'Open work by kind', 'source': 'tasks', 'x': 'kind', 'where': {'state': 'open'}, 'range': False, 'w': 2},
                 {'kind': 'bar', 'title': 'Who wrote most', 'source': 'mail', 'x': 'sender', 'limit': 6, 'w': 2},
                 {'kind': 'list', 'title': 'Open now', 'source': 'tasks', 'label': 'title', 'meta': 'kind', 'where': {'state': 'open'}, 'range': False,
                  'sort': '-arrived', 'limit': 8, 'w': 2}]}


def seed_dashboard(store) -> int:
    sid = store.save_source({'Channel': 'report', 'Address': DASHBOARD['title'], 'Active': 1, 'ConfigJson': json.dumps(DASHBOARD)}, 'demo')
    # ...RUN HERE TOO, though run_dashboards runs them again once the morning is whole: each run files a message, and every message made
    # after this point keeps the number the tests and the static demo know it by only while these two stand before it (moved to the end
    # alone, the agents' day shifted by two and the Assistant's walk put another task on the table - CI, 2026-11-15)
    from . import reports
    reports.run_one(store, store.get_source(sid), None, 'schedule')
    for src in store.list_sources(active_only=False):
        if src.get('Owner') == 'template' and json.loads(src.get('ConfigJson') or '{}').get('type') == 'dashboard': reports.run_one(store, src, None, 'schedule')
    return sid


def run_dashboards(store):
    """EVERY DASHBOARD, RUN ONCE THE WHOLE MORNING IS SEEDED (the walk, 2026-11-15): run where they were made - before the agents' day and the
    tour - the rail read "Open now 12" beside nineteen open tasks. The showcase one, then the built-in one every install gets
    (store.SEEDED_REPORTS), then what an agent built: the order they stand in on the rail, which settles a same-second tie by the first filed
    (funnel.place_id, 2026-10-25). Their clocks move, so the server's start does not run them again."""
    from . import reports
    dash = [s for s in store.list_sources(active_only=False) if json.loads(s.get('ConfigJson') or '{}').get('type') == 'dashboard']
    rank = lambda s: (s.get('Address') != DASHBOARD['title'], s.get('Owner') != 'template', s['SourceId'])
    for src in sorted(dash, key=rank):
        try: reports.run_one(store, src, None, 'schedule')
        except Exception as e: logger.warning(f"demo: the dashboard {src.get('Address')} did not run - {e}")


# what the week behind today's finished work left: each task closed a few hours after its ask, the replies were answered some
# hours after theirs (the Median reply time), and the coding asks and a few others had an agent session on them - most finished,
# one failed, one stopped (the dashboard's agent rows read worker events, as a real session's hooks write them). Fixed offsets,
# so every demo draws the same picture.
REPLY_HOURS = (0.6, 2.5, 1.2, 4.0, 0.8, 3.1, 1.6)
SESSIONS = ((38, 'finished'), (12, 'finished'), (55, 'failed'), (21, 'finished'), (9, 'stopped'), (27, 'finished'))


def seed_history_work(store, f, past) -> None:
    import uuid
    at = lambda s, mins: (datetime.strptime(s, '%Y-%m-%d %H:%M:%S') + timedelta(minutes=mins)).strftime('%Y-%m-%d %H:%M:%S')
    # closed a few hours after it arrived, not at the moment the demo was built - or a day or two later, as work is: every one closed the
    # same day put the week's done tasks on the days the mail came and none today, one odd hump on the dashboard's sparkline (2026-11-24)
    latest = (datetime.now() - timedelta(minutes=40)).strftime('%Y-%m-%d %H:%M:%S')
    for i, (tid, _m, when, _c, _v) in enumerate(past):
        store._exec("UPDATE task SET ClosedAt=? WHERE TaskId=? AND Status='done'", (min(at(when, 150 + (i % 3) * 1440), latest), tid))
    replies = [p for p in past if p[4] == 'reply']
    for (tid, mid, when, _c, _v), hrs in zip(replies, REPLY_HOURS):
        rid = f.review(tid, mid, status='approved', draft='Done.', final='Done.')
        store._exec('UPDATE review SET DecidedAt=?, DecidedBy=? WHERE ReviewId=?', (at(when, int(hrs * 60)), 'owner', rid))
    worked = [p for p in past if p[3] == 'github'] + [p for p in past if p[4] == 'task' and p[3] != 'github']
    for (tid, _m, when, _c, _v), (mins, end) in zip(worked, SESSIONS):
        sid, start = uuid.uuid4().hex[:12], at(when, 25)
        for kind, t in (('working', start), (end, at(start, mins))):
            eid = store.add_worker_event({'TaskId': tid, 'Sid': sid, 'Kind': kind, 'Source': 'demo', 'EventId': f'demo-{sid}-{kind}'})
            store._exec('UPDATE worker_event SET CreatedAt=? WHERE Id=?', (t, eid))


# WHAT THE AI USED (aiusage.py): the demo has no AI, so each task's calls are written out - triage on the quick model, a draft or a
# summary on the normal one, and on the asks an agent worked a run on the normal or hard model, with tokens and minutes that look like
# a real week's. Derived from the task id, so every demo draws the same numbers. The calls go through the Anthropic API card, so they have
# a list price (aiprices.json); a coding run is Claude Code on her plan, so it has none - as in a real office.
AI_MODELS = {'light': 'claude-haiku-4-5', 'standard': 'claude-sonnet-4-5', 'strong': 'claude-opus-4-5'}
# ...and THE WEEKS AROUND THE TASKS (the owner, 2026-11-24: "a believable week"): the mail triaged and filed, the Advisor's looks, the
# Assistant's answers, agent work on asks long closed and a memory pass - two weeks of it with a working week's rhythm, so a day, a week
# and the one before it compare as a real office's do
WEEKDAY = (1.0, 1.1, 1.05, 0.95, 0.8, 0.25, 0.15)          # Monday to Sunday


def _usage_row(store, at, job, tier, i, o, pick, **kw) -> None:
    from .kinds import AGENT
    store.add_brain_route({'At': at.strftime('%Y-%m-%d %H:%M:%S'), 'Job': job, 'Pick': pick, 'Model': '', 'Tier': tier, 'Rule': 'demo',
                           'Why': 'Written for the demo - no AI ran', 'Outcome': 'ok', 'Ran': AI_MODELS[tier], 'TokensIn': i,
                           'Cached': int(i * (0.6 if job in AGENT else 0.3)), 'TokensOut': o, 'Ms': kw.pop('ms', 4000 + o * 8), 'Calls': 1, **kw})


def seed_ai_usage(store) -> int:
    """Route rows with usage for every task that has none yet, and the two weeks of work on no task once. Returns how many were written."""
    from .kinds import AGENT
    api = f"connector:{c['ConnectorId']}" if (c := store.get_connector_by_type('anthropic')) else 'cli:claude'
    n, have = 0, {r['TaskId'] for r in store._rows('SELECT DISTINCT TaskId FROM brainroute WHERE TaskId IS NOT NULL')}
    for t in store._rows("""SELECT t.TaskId, t.Kind, COALESCE((SELECT MIN(m.SentAt) FROM message m WHERE m.TaskId=t.TaskId), t.CreatedAt) Born
                            FROM task t ORDER BY t.TaskId"""):
        tid = t['TaskId']
        if tid in have: continue
        try: born = datetime.strptime(str(t['Born'] or '')[:19].replace('T', ' '), '%Y-%m-%d %H:%M:%S')
        except ValueError: born = datetime.now()
        k = tid * 7919
        calls = [('triage', 'light', 2600 + k % 2400, 140 + k % 160, 1800 + k % 2600, 0)]
        if tid % 3: calls.append(('draft', 'standard', 5200 + k % 5000, 380 + k % 420, 6500 + k % 7000, 4))
        if t['Kind'] in AGENT or tid % 4 == 0:
            job = 'coding' if t['Kind'] == 'coding' else 'general'
            calls.append((job, 'strong' if tid % 5 == 0 else 'standard', 40000 + k % 160000, 3000 + k % 12000, (6 + k % 40) * 60000, 9))
            calls.append(('summary', 'light', 3800 + k % 3000, 260 + k % 200, 2400 + k % 1800, 60))
        for job, tier, i, o, ms, after in calls:
            _usage_row(store, born + timedelta(minutes=after), job, tier, i, o, 'cli:claude' if job == 'coding' else api, TaskId=tid, ms=ms,
                       Sid=f'demo-run-{tid}' if job in AGENT else None)
            n += 1
    if store._rows("SELECT 1 FROM brainroute WHERE Job IN ('advisor', 'assistant') LIMIT 1"): return n
    now, today = datetime.now(), datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    for d in range(14):
        day = today - timedelta(days=d)
        w, k = WEEKDAY[day.weekday()], (d + 3) * 2654435761 % 1000
        jit = lambda s: 0.85 + ((k * (s + 7)) % 300) / 1000      # 0.85 to 1.15, the same every demo
        calls = [('triage', 'triage.classify', 'light', 6 * 60 + 50 + h * 23, int(6500 * jit(h)), 260, api) for h in range(round(42 * w * jit(1)))]
        calls += [('advisor', 'advisor.run', 'standard', 7 * 60 + 40 + h * 150, int(62000 * jit(h + 2)), 2600, api) for h in range(max(1, round(4 * w)))]
        calls += [('assistant', None, 'standard', 9 * 60 + 15 + h * 45, int(30000 * jit(h + 4)), 1500, api) for h in range(round(12 * w * jit(2)))]
        # ...the week before had its own asks worked, which are not tasks here: their agent work is said here instead
        calls += [('general', None, 'standard', 9 * 60 + h * 47, int(170000 * jit(h + 6)), 9000, api) for h in range(round((8 if d < 7 else 11) * w * jit(3)))]
        calls += [('coding', None, 'standard', 10 * 60 + h * 67, int(260000 * jit(h + 8)), 14000, 'cli:claude') for h in range(round(3 * w))]
        calls += [('memory', 'memory.reflect', 'light', 21 * 60, 2600, 300, api)]
        for h, (job, caller, tier, mins, i, o, pick) in enumerate(calls):
            if (at := day + timedelta(minutes=mins)) > now: continue
            _usage_row(store, at, job, tier, i, o, pick, Caller=caller, **({'Sid': f'demo-week-{d}-{h}', 'ms': (8 + h % 30) * 60000} if job in AGENT else {}))
            n += 1
    return n


class Replay(Session):
    """A coding session that never was: a recorded transcript, typed out at reading speed.

    It wears the same live-session surface as terminal.Term - the Board, the Wall and the task
    page ask a session for its scrollback, whether it is alive and what it is doing, and this
    answers all three - so the demo shows an agent working without a CLI, a repository or a
    machine to run either on.
    """
    mode, argv, cwd, agent, cli = 'demo', [], '', 'coding', 'demo'

    def __init__(self, store, task_id: int, label: str = 'coding', lines=None):
        import uuid
        self.sid = uuid.uuid4().hex[:12]
        self.store, self.task_id, self.label = store, task_id, label
        self.lines = list(lines or TRANSCRIPT)
        self.started = datetime.now().isoformat(sep=' ', timespec='seconds')
        self._stream()
        self.alive, self.busy, self.ended = True, True, None
        self.rows, self.cols = 32, 110
        self.last = time.time()
        threading.Thread(target=self._play, daemon=True).start()

    def _play(self):
        for text, pause in self.lines:
            if not self.alive: return
            time.sleep(pause)
            self._out(f'{text}\r\n'); self._record(text)
        # ...ending on its question to the owner, recorded as a real run's is (workerstate): the row said "waiting on you" over a chat that
        # showed nothing it waited on (the walk audit, 2026-11-10)
        if self.lines and str(self.lines[-1][0]).rstrip().endswith('?'):
            from . import workerstate
            workerstate.record(self.store, self.task_id, self.sid, 'input_needed', text=self.lines[-1][0].strip())
        self.busy = False
        # the Board and the task card show a TAIL of this as text, not as a terminal - the dim
        # escape rode along with it and printed as a literal [2m on every card
        self._out('\r\nthe agent is waiting for you - this is a demo, so it waits forever\r\n')
        self._moved()                                # working -> waiting on you

    def _record(self, text):
        """...and each line into the coding chat's record as a real ACP session's updates (codingchat.record_update): a step for each `→ Tool:`
        line, its output after it, the rest the agent's words - the chat draws the run the Board types out."""
        from . import codingchat
        put, m = (lambda u: codingchat.record_update(self.task_id, self.sid, u)), re.match(r'→ (\w+): (.*)', text.strip())
        if m:
            self.calls = getattr(self, 'calls', 0) + 1; kind = {'Read': 'read', 'Bash': 'execute', 'Edit': 'edit'}.get(m[1], 'other')
            put({'sessionUpdate': 'tool_call', 'toolCallId': f'd{self.calls}', 'kind': kind, 'title': m[2], 'status': 'completed',
                 'rawInput': {'command' if kind == 'execute' else 'path': m[2].split('  (')[0]}})
        elif text.startswith('  ') and text.strip():
            put({'sessionUpdate': 'tool_call_update', 'toolCallId': f'd{getattr(self, "calls", 0)}', 'status': 'completed',
                 'content': [{'type': 'content', 'content': {'type': 'text', 'text': text.strip()}}]})
        # ...a question its own paragraph, as an agent writes one: the chat says it once, on its card (askOnce.withoutAsked)
        elif text.strip() and not text.startswith('$'):
            put({'sessionUpdate': 'agent_message_chunk', 'content': {'type': 'text', 'text': f'\n\n{text.strip()}' if text.rstrip().endswith('?') else text.strip() + ' '}})
    def _out(self, text): self.last = time.time(); super()._out(text)
    def write(self, data): pass                      # a replay does not take dictation
    def waiting(self): return not self.busy
    def files(self):                                 # what ITS recording edited, not the month-end export on every board card
        return [] if self.busy else [m.group(1) for t, _ in self.lines for m in [re.search(r'→ Edit: (\S+)', t)] if m]
    def tail(self, n=3): return [l.strip() for l in ''.join(self.buf).splitlines() if l.strip()][-n:]
    def close(self):
        self.alive, self.busy, self.ended = False, False, time.time()
        self._moved()
    def _moved(self):
        """A recording that stops typing, or is closed, is a session that changed state - and every surface hears it at once, as
        they hear a real run's events (workerstate.record): the Board and the task page waited for their next poll (G7, 2026-10-20)."""
        from . import handraise
        handraise.moved(self.task_id)
    def info(self, tail=0):
        # THE RUN'S OWN WORD FIRST, as a real session's (terminal.worker_fields): a replay with a question recorded on it read only its
        # screen, so it said "waiting" with no request - the rail had no question to show and the chat none to answer (G7)
        from . import terminal
        word = terminal.worker_fields(self.store, self)
        return {'sid': self.sid, 'label': self.label, 'cwd': '~/northwind/importers', 'taskId': self.task_id,
                'agent': self.agent, 'cli': self.cli, 'mode': self.mode, 'alive': self.alive,
                'started': self.started, 'idle': self.idle(), 'phase': self.phase(),
                'waiting': word['waiting'], 'request': word['request'], 'state': word.get('state'), 'line': word.get('line'),
                'questions': word.get('questions') or [],
                'cmd': 'claude (demo replay)', 'files': self.files(),
                'browser': {'open': False, 'url': '', 'port': 0}, 'work': None,
                **({'tail': self.tail(tail)} if tail else {})}


def start_sessions(store) -> int:
    """Put a replaying agent on the demo's coding tasks, so the Board is alive on arrival."""
    from . import terminal
    n = 0
    for t in store.list_tasks():
        if t.get('Kind') != 'coding' or t.get('Status') in ('done', 'dropped'): continue
        if any(getattr(x, 'task_id', None) == t['TaskId'] for x in terminal.SESSIONS.values()): continue
        r = Replay(store, t['TaskId'], lines=TRANSCRIPTS[n] if n < len(TRANSCRIPTS) else _brief_replay(t.get('Title') or ''))
        terminal.SESSIONS[r.sid] = r
        n += 1
    return n


# ── THE SCENE: A TEAM FINDS A TIME (the owner, 2026-11-26: many mails on one thread, and a visual that keeps up with them) ───────────────────
# One thread, a reply every few seconds, and the agent's ONE view of who can make which times filled in as each lands - the spec a real agent
# hands `show` (viewspec `availability`, the same `id` each time, so the chat keeps one full view, under the newest reply) - then the invite for the best slot as its card
# (calwrite.meeting). Off unless TASKUARY_DEMO_SCENE=availability, so the demo everyone opens is as it was. It starts by itself when its
# task is first opened - nobody prompts it - and plays once. No count is written here: the page works the overlap and the best slot out of the ranges (availability.js).
SCENE_ENV, SCENE_PACE, SCENE_SID, SCENE_PLAYED = 'TASKUARY_DEMO_SCENE', 'TASKUARY_DEMO_SCENE_PACE', 'demo-scene', 'demo_scene_played'
SCENE_TITLE, SCENE_ABOUT = 'Product ideas session - a time next week?', 'Product ideas session'
SCENE_BEAT = 2.6                     # seconds between replies unless SCENE_PACE says: the film's pace (website/record-availability.mjs)
# who, what they wrote ({0} {1} {2}: next week's Tuesday, Wednesday and Thursday by name), the ranges that names as (day, from, to), and what
# the agent says once it is on the view. The first is the mail that opens the thread
SCENE = (
    ('Marcus Reed', "Let's get an hour next week for the new product ideas - bring one each. I can do {0} 1-4 or {1} 9-11. Reply-all with what works for you.",
     ((0, '13:00', '16:00'), (1, '09:00', '11:00')),
     "I'll keep this up to date as the replies come in - your own free hours are from your calendar - then set up the invite."),
    ('Paula Vance', "I'm at the Fairhaven site most of the week - only {1} 10-11 or {2} 9-10 for me, sorry.", ((1, '10:00', '11:00'), (2, '09:00', '10:00')), ''),
    ('Ray Colton', '{1} 10-12 is best. I could also do {0} 3-4.', ((1, '10:00', '12:00'), (0, '15:00', '16:00')), ''),
    ('Erin Blake', '{0} 2-4 works for me.', ((0, '14:00', '16:00'),), ''),
    ('Gail Moreno', '{0} 3-5, or {2} morning, 9-11.', ((0, '15:00', '17:00'), (2, '09:00', '11:00')), ''),
    ('Omar Keller', 'Back from the vendor visit {0} lunchtime - any time after 2:30 that day, or {1} 10-12.', ((0, '14:30', '17:00'), (1, '10:00', '12:00')),
     'Everyone has answered. **{0} 3-4 PM** works for six of the seven - Paula can only make {1} or {2}. The invite is ready for your press.'),
)
SCENE_OWN = ((0, '14:00', '17:00'), (1, '09:00', '11:00'), (2, '09:00', '12:00'))      # the owner's own free hours those days, clear of the scripted week (agenda)
SCENE_SLOT = (0, '15:00', '16:00')                                                       # ...the hour the invite is for: the view's best slot once all have answered
def scene_on() -> bool: return os.environ.get(SCENE_ENV) == 'availability'
def _scene_days() -> list:
    "Tuesday, Wednesday and Thursday of next week."
    mon = date.today() + timedelta(days=7 - date.today().weekday())
    return [mon + timedelta(days=n) for n in (1, 2, 3)]
def _scene_addr(who: str) -> str: first, last = who.lower().split(); return f"{first[0]}{last}@{OWNER_EMAIL.rsplit('@', 1)[1]}"


def scene_view(n: int) -> dict:
    "The view once `n` of the thread's people have written: each with the ranges they named, the rest listed with none - no reply yet."
    days = [str(d) for d in _scene_days()]
    rs = lambda xs: [{'day': days[d], 'from': a, 'to': b} for d, a, b in xs]
    people = [{'name': 'You', 'ranges': rs(SCENE_OWN)}] + [{'name': who, **({'ranges': rs(xs)} if i < n else {})} for i, (who, _, xs, _) in enumerate(SCENE)]
    return {'id': 'times', 'root': 'a', 'elements': {'a': {'type': 'availability', 'props': {
        'title': f'{SCENE_ABOUT} - one hour next week', 'minutes': 60, 'people': people}}}}


def _scene_mail(store, f, tid: int, i: int, decision: str, why: str) -> int:
    who, said, _, _ = SCENE[i]
    mid = f.message(task_id=tid, subject=('RE: ' if i else '') + SCENE_TITLE, body=said.format(*(d.strftime('%A') for d in _scene_days())),
                    from_name=who, from_email=_scene_addr(who), sent_at=_at(0), conversation_id='email:demo-scene',
                    MailMetaJson=json.dumps({'auth': 'pass'}))          # ...a colleague's mail, verified as her Outlook stamps it (seed)
    f.route(mid, tid, decision, why)
    return mid


def seed_scene(store, f):
    "The thread's first mail on a task of its own, when the scene is asked for - made last, so every other id is as it was."
    if not scene_on(): return None
    tid = f.task(title=SCENE_TITLE, status='open', kind='general', source='email',
                 Summary=f'{SCENE[0][0]} is looking for an hour next week for the new product ideas, and asked everyone to reply with their times.')
    _scene_mail(store, f, tid, 0, 'create', 'a thread finding a time for a meeting: an agent can keep track of the replies')
    return tid


def scene_opened(store, tid: int) -> bool:
    """THE SCENE STARTS BY ITSELF, once, when its task's chat is first read (the owner, 2026-11-26: nobody prompts it - the mail is there and
    the task's agent starts on it, as an arrival starts one): played behind that read. False for any other task and once it has played."""
    if not scene_on() or store.get_setting(SCENE_PLAYED) or (store.get_task(tid) or {}).get('Title') != SCENE_TITLE: return False
    store.set_setting(SCENE_PLAYED, '1', 'demo')
    store.update_task(tid, {'Status': 'in_progress', 'Assignee': 'agent:general'}, 'triage')
    threading.Thread(target=_play_scene, args=(store, tid), daemon=True).start()
    return True


def _play_scene(store, tid: int):
    """Each reply as the real roads take one: the mail filed on the thread and heard with the turn it wakes (conversation.hear), the agent's
    `show` call and the server's own checked answer as the call Taskuary took (chatlog.shown), its words filed as its answer - and at the end the invite, a card."""
    from . import calwrite, chatlog, conversation, general, live, turnend, viewspec
    from .testing import Factory
    f, pace, days = Factory(store), float(os.environ.get(SCENE_PACE) or SCENE_BEAT), _scene_days()
    f.actor = 'triage'
    told = lambda: live.emit(live.RUN, task_id=int(tid))
    rest = lambda secs: time.sleep(secs * pace / SCENE_BEAT)            # ...every pause keeps its share of the pace: at 0 it plays at once (the tests)
    def show(n): chatlog.shown(store, tid, viewspec.shown(scene_view(n))); told()
    words = lambda i: SCENE[i][3].format(*(d.strftime('%A') for d in days))
    def answer(i):
        if words(i): rest(.7); store.add_comment(tid, 'assistant', general.ASSISTANT_TYPE, words(i))
        elif (t := chatlog.open_turn(store, tid)): chatlog.flush(store, tid); turnend.close_row(store, tid, t['Key'], 'done')      # ...a turn that only drew
        store._poke('task-changed', task_id=int(tid))
    try:
        rest(3.2)                           # ...the thread's first mail read, then the agent's turn begins on it by itself (conversation.hear)
        conversation.hear(store, tid, turn=True, sid=SCENE_SID); store._poke('task-changed', task_id=int(tid))
        rest(.9); chatlog.feed(store, tid, SCENE_SID, 'trace', {'type': 'prompt'}); chatlog.at_work(store, tid, SCENE_SID); told()
        rest(1.4); show(1); answer(0)
        for i in range(1, len(SCENE)):
            rest(SCENE_BEAT)
            _scene_mail(store, f, tid, i, 'attach', 'same')
            conversation.hear(store, tid, turn=True, sid=SCENE_SID); store._poke('task-changed', 'feed-changed', task_id=int(tid))
            rest(.9); chatlog.feed(store, tid, SCENE_SID, 'trace', {'type': 'prompt'}); chatlog.at_work(store, tid, SCENE_SID); told()
            rest(.9); show(i + 1)
            if i == len(SCENE) - 1:
                # ...the view as it now stands has its beat, then the invite: no words of the agent stand beside a card that waits - its last
                # words, filed after it, are kept under it until he settles it (chatlog.waits_from)
                rest(2.2)
                d, a, b = SCENE_SLOT
                calwrite.meeting(store, tid, [_scene_addr(w) for w, *_ in SCENE], SCENE_ABOUT, 60, start=f'{days[d]} {a}', end=f'{days[d]} {b}',
                                 note='One hour on the new product ideas - bring one each.')
            answer(i)
    except Exception as e: logger.warning(f'demo: the scene stopped - {e}')


# ── A CHAT OF PICTURES (the owner, 2026-12-05: "a fake chat with cool charts an agent would make"): the owner asks how the bakery's autumn
# quarter went, and its agent answers in three turns of few words and the views a real agent hands `show` - a plot (Vega-Lite), a flow (a
# Sankey), tiles and a table - each checked by the server's own road (viewspec.shown) and drawn where its turn showed it (chatlog.shown).
# Every figure below is invented and adds up: the weeks, the months and the flow all come to the same quarter.
BAKERY = 'Bakery - how did the autumn quarter go?'
BK_WEEKS = ('2026-08-31', '2026-09-07', '2026-09-14', '2026-09-21', '2026-09-28', '2026-10-05', '2026-10-12', '2026-10-19', '2026-10-26',
            '2026-11-02', '2026-11-09', '2026-11-16', '2026-11-23')
BK_NOW = (16400, 16900, 16200, 16700, 16500, 16800, 12900, 17100, 17400, 18200, 20000, 21000, 22400)        # 228,500 - this autumn, a week each
BK_LAST = (15600, 15900, 15400, 15800, 15700, 15900, 15600, 15500, 15800, 15900, 16100, 16000, 16200)       # 205,400 - the same weeks last year
BK_LINES = ('Bread', 'Pastries', 'Cakes', 'Coffee & drinks', 'Sandwiches')
BK_MONTHS = {'Sep': (18200, 16900, 12400, 14100, 10200), 'Oct': (17600, 16300, 11800, 14600, 10100), 'Nov': (19900, 20700, 18600, 15300, 11800)}
BK_IN = {'Café counter': 96400, 'Wholesale': 71200, 'Catering': 38600, 'Online pre-orders': 22300}
BK_OUT = {'Ingredients': 72900, 'Staff': 68400, 'Rent & utilities': 21600, 'Packaging & delivery': 12800, 'Equipment & repairs': 7300}
BK_ORDERS = 11210                                                                                            # café counter orders: $96,400 at $8.60
BK_PRODUCTS = (('Sourdough loaf', 'Bread', 31200, 64), ('Seeded rye', 'Bread', 9800, 52), ('Croissant', 'Pastries', 23500, 49),
               ('Cinnamon bun', 'Pastries', 14300, 67), ('Macarons', 'Pastries', 4100, 17), ('Celebration cake', 'Cakes', 27900, 41),
               ('Pumpkin loaf', 'Cakes', 6200, 63), ('Flat white', 'Coffee & drinks', 21400, 78), ('Ham & cheese', 'Sandwiches', 12600, 34))
BK_EVENTS = (('Autumn quarter', 'Croissant price +30¢', '2026-09-01', '2026-09-03'), ('Autumn quarter', 'Deck oven down', '2026-10-12', '2026-10-15'),
             ('Autumn quarter', 'Riverside wholesale', '2026-11-02', '2027-01-31'), ('Autumn quarter', 'Holiday cake orders', '2026-11-09', '2026-12-24'),
             ('Coming', 'Butter +9% from supplier', '2026-12-01', '2026-12-04'), ('Coming', 'Closed for the holidays', '2026-12-25', '2026-12-28'),
             ('Coming', 'January lull', '2027-01-04', '2027-02-06'), ('Coming', 'Oven service', '2027-01-12', '2027-01-14'),
             ('Coming', 'Riverside renewal due', '2027-01-29', '2027-02-01'))
BK_ASKS = ('How did the bakery\'s autumn quarter go, September to November? Where does the money come from and go, and what should I watch next quarter?',
           'When are we busiest at the counter, and which products actually earn their keep?',
           'What should I keep an eye on over the winter?')


def _bk_orders() -> list:
    "Café orders by weekday and opening hour, the quarter's 11,210 spread the way a counter's day runs: a breakfast and a lunch peak, Saturday's morning the busiest."
    days, hours = ('Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'), range(7, 19)
    day = (1.0, .92, .95, 1.0, 1.15, 1.6, 1.25)
    hour = {7: .9, 8: 1.5, 9: 1.3, 10: 1.0, 11: .9, 12: 1.4, 13: 1.2, 14: .7, 15: .65, 16: .6, 17: .45, 18: .25}
    sat = {9: 1.45, 10: 1.55, 11: 1.3}                    # ...Saturday's late breakfast is its own peak
    w = [(d, h, day[i] * hour[h] * (sat.get(h, .85) if d == 'Sat' else 1)) for i, d in enumerate(days) for h in hours]
    k = BK_ORDERS / sum(x for *_, x in w)
    rows = [{'day': d, 'hour': f'{h % 12 or 12}{"am" if h < 12 else "pm"}', 'orders': round(x * k)} for d, h, x in w]
    rows[0]['orders'] += BK_ORDERS - sum(r['orders'] for r in rows)       # ...the rounding left on Monday's first hour, so they add up
    return rows


def _bk_day(d: str) -> dict:
    "A day as Vega-Lite's DateTime, in UTC as the rows' days are read."
    y, m, n = map(int, d.split('-')); return {'year': y, 'month': m, 'date': n, 'utc': True}


def bakery_views() -> list:
    "The views the agent shows, turn by turn: [[view, ...] per turn]."
    lines = {'scale': {'domain': list(BK_LINES)}, 'legend': {'title': None}}
    x_week = {'field': 'week', 'type': 'temporal', 'title': None, 'timeUnit': 'utcyearmonthdate', 'axis': {'format': '%b %d', 'values': [_bk_day(w) for w in BK_WEEKS[::2]]}}
    money = {'format': '$~s'}
    utc = lambda f: {'field': f, 'type': 'temporal', 'timeUnit': 'utcyearmonthdate'}      # ...a day as written, never shifted by his time zone
    rev, cost = sum(BK_IN.values()), sum(BK_OUT.values())
    weekly = {'height': 210, 'data': {'values': [{'week': w, 'now': a, 'last': b} for w, a, b in zip(BK_WEEKS, BK_NOW, BK_LAST)]},
              'layer': [
                  {'mark': {'type': 'area', 'opacity': .18, 'interpolate': 'monotone'},
                   'encoding': {'x': x_week, 'y': {'field': 'now', 'type': 'quantitative', 'title': None, 'scale': {'zero': False, 'domain': [12000, 26000]}, 'axis': money},
                                'y2': {'field': 'last'}}},
                  {'mark': {'type': 'line', 'interpolate': 'monotone', 'strokeDash': [4, 3], 'opacity': .7}, 'encoding': {'x': x_week, 'y': {'field': 'last', 'type': 'quantitative'}}},
                  {'mark': {'type': 'line', 'interpolate': 'monotone', 'point': True},
                   'encoding': {'x': x_week, 'y': {'field': 'now', 'type': 'quantitative'},
                                'tooltip': [{**utc('week'), 'title': 'Week of', 'format': '%b %d'},
                                            {'field': 'now', 'type': 'quantitative', 'title': 'This year', 'format': '$,'},
                                            {'field': 'last', 'type': 'quantitative', 'title': 'Last year', 'format': '$,'}]}},
                  {'data': {'values': [{'week': BK_WEEKS[-1], 'y': BK_NOW[-1], 'say': 'This year'}, {'week': BK_WEEKS[-1], 'y': BK_LAST[-1], 'say': 'Last year'}]},
                   'mark': {'type': 'text', 'align': 'right', 'dy': -10, 'fontWeight': 600}, 'encoding': {'x': utc('week'), 'y': {'field': 'y', 'type': 'quantitative'}, 'text': {'field': 'say'}}},
                  {'data': {'values': [{'week': '2026-10-12', 'say': 'Deck oven down 3 days'}, {'week': '2026-11-02', 'say': 'Riverside wholesale'}]},
                   'layer': [{'mark': {'type': 'rule', 'strokeDash': [2, 2]}, 'encoding': {'x': utc('week')}},
                             {'mark': {'type': 'text', 'align': 'left', 'dx': 4, 'baseline': 'top', 'fontSize': 11},
                              'encoding': {'x': utc('week'), 'y': {'value': 2}, 'text': {'field': 'say'}}}]}]}
    stacked = {'height': 210, 'data': {'values': [{'month': m, 'line': l, 'revenue': v} for m, vs in BK_MONTHS.items() for l, v in zip(BK_LINES, vs)]},
               'mark': {'type': 'bar', 'width': {'band': .62}},
               'encoding': {'x': {'field': 'month', 'type': 'ordinal', 'sort': list(BK_MONTHS), 'title': None, 'axis': {'labelAngle': 0}},
                            'y': {'field': 'revenue', 'type': 'quantitative', 'title': None, 'axis': money, 'stack': 'zero'},
                            'color': {'field': 'line', 'type': 'nominal', **lines},
                            'tooltip': [{'field': 'month'}, {'field': 'line', 'title': 'Product line'}, {'field': 'revenue', 'type': 'quantitative', 'format': '$,'}]}}
    flow = ([{'source': s, 'target': 'Revenue', 'value': v} for s, v in BK_IN.items()] + [{'source': 'Revenue', 'target': c, 'value': v} for c, v in BK_OUT.items()]
            + [{'source': 'Revenue', 'target': 'Profit', 'value': rev - cost}])
    days = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
    heat = {'height': 200, 'data': {'values': _bk_orders()}, 'mark': {'type': 'rect', 'cornerRadius': 2},
            'encoding': {'x': {'field': 'hour', 'type': 'ordinal', 'sort': None, 'title': None, 'axis': {'labelAngle': 0}},
                         'y': {'field': 'day', 'type': 'ordinal', 'sort': days, 'title': None},
                         'opacity': {'field': 'orders', 'type': 'quantitative', 'scale': {'range': [.08, 1]}, 'legend': None},
                         'tooltip': [{'field': 'day'}, {'field': 'hour'}, {'field': 'orders', 'type': 'quantitative', 'title': 'Orders', 'format': ','}]}}
    avg = round(sum(r * m for *_, r, m in BK_PRODUCTS) / sum(r for *_, r, _ in BK_PRODUCTS))
    enc = {'x': {'field': 'revenue', 'type': 'quantitative', 'title': 'Revenue this quarter', 'axis': money, 'scale': {'domain': [0, 40000]}},
           'y': {'field': 'margin', 'type': 'quantitative', 'title': 'Gross margin %', 'scale': {'domain': [0, 90]}}}
    scatter = {'height': 230, 'data': {'values': [{'product': p, 'line': l, 'revenue': r, 'margin': m} for p, l, r, m in BK_PRODUCTS]},
               'layer': [
                   {'data': {'values': [{'margin': avg, 'say': f'Average {avg}%'}]}, 'layer': [
                       {'mark': {'type': 'rule', 'strokeDash': [3, 3]}, 'encoding': {'y': {'field': 'margin', 'type': 'quantitative'}}},
                       {'mark': {'type': 'text', 'align': 'right', 'dy': 12, 'fontSize': 10}, 'encoding': {'x': {'value': 'width'}, 'y': {'field': 'margin', 'type': 'quantitative'}, 'text': {'field': 'say'}}}]},
                   {'mark': {'type': 'circle', 'size': 110, 'opacity': .9},
                    'encoding': {**enc, 'color': {'field': 'line', 'type': 'nominal', **lines},
                                 'tooltip': [{'field': 'product'}, {'field': 'revenue', 'type': 'quantitative', 'format': '$,'}, {'field': 'margin', 'type': 'quantitative', 'title': 'Margin %'}]}},
                   {'mark': {'type': 'text', 'align': 'left', 'dx': 8, 'fontSize': 11}, 'encoding': {**enc, 'text': {'field': 'product'}}}]}
    timeline = {'height': 220, 'data': {'values': [{'when': w, 'what': e, 'from': a, 'to': b} for w, e, a, b in BK_EVENTS]},
                'layer': [
                    {'mark': {'type': 'bar', 'cornerRadius': 3, 'height': 12},
                     'encoding': {'y': {'field': 'what', 'type': 'nominal', 'sort': None, 'title': None},
                                  'x': {**utc('from'), 'title': None, 'axis': {'format': '%b', 'values': [_bk_day(f'{y}-{m:02}-01') for y, m in ((2026, 9), (2026, 10), (2026, 11), (2026, 12), (2027, 1), (2027, 2))]}, 'scale': {'domain': [_bk_day('2026-09-01'), _bk_day('2027-02-28')]}},
                                  'x2': {'field': 'to', 'timeUnit': 'utcyearmonthdate'}, 'color': {'field': 'when', 'type': 'nominal', 'legend': {'title': None}},
                                  'tooltip': [{'field': 'what', 'title': 'What'}, {**utc('from'), 'title': 'From', 'format': '%b %d'},
                                              {**utc('to'), 'title': 'To', 'format': '%b %d'}]}},
                    {'data': {'values': [{'day': '2026-12-05', 'say': 'Today'}]}, 'layer': [
                        {'mark': {'type': 'rule', 'strokeDash': [2, 2]}, 'encoding': {'x': utc('day')}},
                        {'mark': {'type': 'text', 'align': 'left', 'dx': 4, 'baseline': 'bottom', 'fontSize': 10},
                         'encoding': {'x': utc('day'), 'y': {'value': 'height'}, 'text': {'field': 'say'}}}]}]}
    one = lambda t, props: {'root': 'a', 'elements': {'a': {'type': t, 'props': props}}}
    return [
        [one('stats', {'title': 'Autumn quarter at a glance', 'items': [
            {'label': 'Revenue', 'value': rev, 'format': 'currency', 'trend': {'dir': 'up', 'text': '+11.2% on last year'}},
            {'label': 'Profit', 'value': rev - cost, 'format': 'currency', 'note': f'{(rev - cost) / rev:.1%} margin', 'trend': {'dir': 'up', 'text': '+26% on last year'}},
            {'label': 'Counter orders', 'value': BK_ORDERS, 'format': 'number', 'trend': {'dir': 'up', 'text': '+6% on last year'}},
            {'label': 'Average ticket', 'value': 8.6, 'format': 'currency', 'trend': {'dir': 'up', 'text': '+$0.15'}}]}),
         one('plot', {'title': 'Weekly revenue, this year against last', 'spec': weekly}),
         one('plot', {'title': 'Revenue by product line, per month', 'spec': stacked}),
         one('flow', {'title': 'Where the quarter\'s money came from and went', 'rows': flow, 'format': 'currency'})],
        [one('plot', {'title': 'Counter orders by day and hour', 'spec': heat}),
         one('plot', {'title': 'Which products earn their keep', 'spec': scatter})],
        [one('plot', {'title': 'The autumn quarter, and what is coming', 'spec': timeline}),
         one('table', {'title': 'To watch, December to February', 'columns': ['Watch', 'When', 'Act if', 'Then'], 'rows': [
             ['Butter +9%', 'From Dec 1', 'Margin under 18%', 'Pastries +20¢'],
             ['Saturday 9-11 rush', 'Every Saturday', 'Queue over 6 min', 'Add a third on till'],
             ['Macarons', 'January menu', 'Margin under 20%', 'Reprice or drop'],
             ['Riverside renewal', 'Due Jan 31', 'No reply by Jan 15', 'Call their kitchen']]})]]


BK_SAID = (('Read the till exports, the wholesale invoices and the ledger for September to November, set against the same weeks last year.',
            'Even without the holiday cake orders, November ran well ahead of last year - the Riverside order is the part that keeps going after December.'),
           ('From the till log, every counter order since September 1.',
            'Saturday\'s late-morning peak is one person short. Macarons are the only product that is both small and thin - almond flour is most of it.'),
           ('', 'The butter rise is the one to act on first: it lands before the holiday orders are collected.'))


BK_SKILL = 'quarter-review'
BK_SKILL_MD = ('---\nname: quarter-review\ndescription: How the shop\'s quarter is read - sales against last year, costs, and what to watch next.\n---\n'
               'Set each month against the same weeks last year. Name the one cost to act on first, and what to watch for the next quarter.\n\n'
               + ''.join(f'## {t}\n\n{b}\n\n' for t, b in (
                   ('Sources', 'The till export for the counter, the wholesale invoices for the standing orders, the ledger for costs.'),
                   ('Revenue', 'Each week against the same week last year; a one-off order is named, never folded into the trend.'),
                   ('Costs', 'Ingredients by supplier, then labour by shift; a price rise is dated from the invoice it first shows on.'),
                   ('Margin', 'Per product, smallest first; a product both small and thin is the one to look at.'),
                   ('Peaks', 'The busiest hour of each weekday, from the till log; a queue over six minutes is a shift short.'),
                   ('Standing orders', 'Each customer, its renewal date, and what it adds after the holidays.'),
                   ('What to watch', 'At most four lines: what, when, the level that means act, and what to do then.'),
                   ('How to show it', 'Three numbers first, then one chart of the weeks, then the table of what to watch.'))) * 4)


def PROOF_KINDS(store, f):
    """Every kind of box, one of each."""
    from . import chatlog
    from pathlib import Path
    tid = f.task(title='Every kind of box', status='in_progress', kind='general', source='email', Assignee='agent:general', Summary='One of each.')
    t0 = time.time() - 900; at = lambda m: time.strftime('%Y-%m-%d %H:%M:%S', time.gmtime(t0 + m * 60)); put = lambda kind, key, body: chatlog.put(store, tid, kind, key, body)
    mid = store.add_message({'TaskId': tid, 'ExternalId': 'proof-att', 'Channel': 'email', 'FromName': 'Paula Vance', 'FromEmail': 'paula@fairhaven.example', 'Subject': 'Order form', 'BodyText': 'The form is attached.', 'Status': 'routed', 'SentAt': at(0)})
    for n, ct in (('February order form.pdf', 'application/pdf'), ('Prices by case, January to March, all five sites and the two new ones.xlsx', 'application/vnd.ms-excel')):
        store.add_attachment({'MessageId': mid, 'ExternalId': 'pa-' + n[:4], 'Name': n, 'ContentType': ct, 'Size': 48213, 'Inline': 0, 'Path': ''})
    put('arrival', f'm:{mid}', {'mid': mid, 'who': 'Paula Vance', 'channel': 'email', 'own': False, 'at': at(0), 'files': 2, 'subject': 'Order form', 'words': 'The form is attached, with the prices for every site. ' + 'Please check the case counts for sites 1 to 5 before you sign it, and tell me which day suits the first delivery. ' * 4})
    put('arrival', 'm:991', {'who': 'Ray Colton', 'channel': 'teams', 'own': False, 'at': at(2), 'files': 0, 'words': 'Thursday, before nine.', 'reply': {'who': 'Erin Blake', 'at': at(1), 'text': 'Which day can the driver come to site 3?'}})
    put('arrival', 'm:992', {'who': 'You', 'channel': 'whatsapp', 'own': True, 'at': at(3), 'files': 0, 'words': 'Thursday is fine with me'})
    put('line', 'k-1', {'text': 'Check the case counts against this list.', 'at': at(4), 'files': ['Case counts.xlsx', 'Site 3 fridge plan, second floor, measured on Tuesday morning.pdf'], 'came': 'Order form'})
    put('line', 'k-2', {'text': 'List what is still open on the order, with who owes it and by when.', 'at': at(5), 'auto': 'Automated \u00b7 End of day'})
    put('line', 'k-3', {'text': 'Here is how I want it done from now on. Every order over 5 cases gets a second look at the counts before it goes out. Ask Gail about fridge space first, then Ray about the driver, and only then write to Paula.\n\nIf the price moved since the last order, say so in the first line, with the old one beside it. The form lives at https://fairhaven.example/orders/2026/february/form-with-a-very-long-name-that-never-breaks-anywhere.', 'at': at(6)})
    put('line', 'k-4', {'text': 'And keep it short.', 'at': at(6)})


def PROOF_BOXES(store, f):
    from . import chatlog, general, turnend
    import uuid
    sid = uuid.uuid4().hex[:12]
    tid = f.task(title='February price for the bakery order', status='in_progress', kind='general', source='email', Assignee='agent:general', Summary='Paula can hold the February price.')
    t0 = time.time() - 70; at = lambda m: time.strftime('%Y-%m-%d %H:%M:%S', time.gmtime(t0 + m)); n = [0]
    def put(kind, key, body, state=None): chatlog.put(store, tid, kind, key, body, **({'state': state} if state else {}))
    def came(who, channel, words, m, **x): put('arrival', f'm:9{m}', {'who': who, 'channel': channel, 'own': False, 'at': at(m), 'files': 0, 'words': words, **x})
    def turn(words, m):
        n[0] += 1; i = n[0]
        turnend.begin(store, tid, f't:{sid}:{i}', {'started': time.time() - 9, 'sid': sid, 'by': 'Assistant'}, state='working', src=f'sid:{sid}')
        chatlog.step(store, tid, sid, f'said{i}', {'k': 'said', 'text': words}, state='completed')
        store.add_comment(tid, 'assistant', general.ASSISTANT_TYPE, words)
    came('Paula Vance', 'email', 'Morning both. The February price is ready, and I can hold it until the 15th. Shall I send the order form?', 0, subject='February price for the bakery order')
    put('press', 'p:990001', {'at': at(4), 'text': 'You trusted the sender.'})
    turn('Paula can hold the February price until the 15th. It is 4% under January.', 4)
    put('line', 'l-p1', {'text': 'What does that save us on the usual order?', 'at': at(6)})
    turn('It saves **$310** a month on 6 cases a week.', 6)
    came('Erin Blake', 'teams', 'Finance is fine with the February price.', 31)
    came('Gail Moreno', 'whatsapp', 'Site 3 has room for two more cases', 38)
    turn('Finance agrees, and site 3 can take two more cases. I can put 8 cases on the order.', 38)
    put('arrival', 'w:990002', {'who': 'Check-back', 'head': 'Check-back', 'channel': 'checkback', 'own': False, 'at': at(60), 'files': 0, 'words': 'See if Paula sent the order form.'})
    turn('The form came this morning. It holds the February price for 8 cases.', 60)
    put('line', 'l-p2', {'text': 'Good. Order 8 cases, and tell Paula we take the February price from the first week.', 'at': at(64)})
    turn('The order is written and the reply to Paula is ready for you to read.', 64)
    for kind in ('working', 'finished'): store.add_worker_event({'TaskId': tid, 'Sid': sid, 'Kind': kind, 'Source': 'demo', 'EventId': f'demo-{sid}-{kind}'})


def seed_bakery(store, f) -> int:
    """The bakery chat: three of the owner's questions and the agent's turns, each a said line, its views and its last words, written by the roads a
    live turn takes (his line filed, the turn at work, its steps, `show`'s checked answer, its answer filed). Made just before the tour, which stays the last task."""
    from . import chatlog, general, skills, turnend, viewspec
    import uuid
    skills.write(BK_SKILL, BK_SKILL_MD)
    tid = f.task(title=BAKERY, status='in_progress', kind='general', source='own', Assignee='agent:general',
                 Summary='How the bakery did from September to November, where its money comes from and goes, and what to watch next.')
    sid = uuid.uuid4().hex[:12]
    for i, (ask, views, (first, last)) in enumerate(zip(BK_ASKS, bakery_views(), BK_SAID)):
        store.add_comment(tid, 'owner', general.USER_TYPE, ask)
        turnend.begin(store, tid, f't:{sid}:{i}', {'started': time.time(), 'sid': sid}, state='working', src=f'sid:{sid}')
        # ...his skill read on the first turn's row, its name a link to it (Reports -> Skills) and Back from there to this chat
        if not i: chatlog.step(store, tid, sid, 'skill0', {'k': 'tool', 'name': 'mcp__taskuary__skills', 'args': {'skill': BK_SKILL}, 'status': 'completed'}, state='completed')
        if first: chatlog.step(store, tid, sid, f'said{i}', {'k': 'said', 'text': first}, state='completed')
        for v in views: chatlog.shown(store, tid, viewspec.shown(v))
        store.add_comment(tid, 'assistant', general.ASSISTANT_TYPE, last)
    for kind in ('working', 'finished'): store.add_worker_event({'TaskId': tid, 'Sid': sid, 'Kind': kind, 'Source': 'demo', 'EventId': f'demo-{sid}-{kind}'})
    PROOF_KINDS(store, f)
    PROOF_BOXES(store, f)
    return 3
