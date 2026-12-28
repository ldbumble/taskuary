"""One worker status model, fed by explicit events, read by every surface (PW-222, PW-226, PW-227, PW-137, PW-139, PW-141).

A session's status was read off its screen: a bare prompt meant "stopped and waiting on you", a quiet
terminal meant a question, and every consumer disagreed with the next. A worker's state is derived
here from explicit, persisted events - Working, Input needed (with the unanswered question), Approval
needed (with the specific pending action), Finished (an explicit result), Failed, Disconnected,
Stopped - keyed by task, run (session id) and request id, deduplicated, with events from a run that is
no longer the task's current one rejected. A response ending (`turn_end`) is not a finish: without an
explicit result or an open request the state is `unknown`, never a guessed hand raise. An answer is
bound to the exact outstanding request and run: delivered once, refused when resolved or when the run
changed, and written into the task's discussion with its delivery outcome.
"""
import hashlib, json, re, threading, time
from pathlib import Path
from loguru import logger
from .kinds import SHOWN, shown as shown_agent   # who the owner sees at work: Taskuary, never the profile (kinds.json `shown_`)
from . import say

KINDS = ('working', 'turn_end', 'background', 'input_needed', 'approval_needed', 'stalled', 'answered', 'finished', 'failed', 'disconnected', 'stopped',
         'floor_denied', 'idled')
# A NOTE on the run, not a state of it: the floor refused one call of a stranger's session (floor.py) and the agent carries on,
# so the run's state is still read off the event before it - and `idled`: its process closed quietly while it rested (idled, below)
NOTES = ('floor_denied', 'idled', 'undelivered')
# A `stalled` request is a turn that DIED on a wall - a rate limit, a token ceiling, an API error - with the
# CLI alive at its prompt. On the screen that looks exactly like a question. It is not terminal (Claude can
# auto-resume; the owner can retry), so it is a request: open until the run speaks again (hooks.py).
REQUESTS = ('input_needed', 'approval_needed', 'stalled')
# `background` is a turn that ended with work still RUNNING - a shell, a monitor, a subagent (background.py) - its
# jobs in ChoicesJson, each with a deadline. Working while any is inside it; past them all it is a plain turn_end.
# A job ending wakes the run for a turn of its own: `working` with this text, which is not the owner speaking.
WAKE = 'woken by background work'
TERMINAL = ('failed', 'disconnected', 'stopped')
# ...A STOP IS ONE RECORD ON EVERY ROAD (turnend.cut), and never an answer: whether its run is over is the session's own fact (_live) - a stop
# ends the run only where no session lives on, and the phone and the channels are never told it as the turn's answer
def run_over(kind: str, tid) -> bool: return kind in TERMINAL and (kind != 'stopped' or _live(tid) is None)
# ONE SENTENCE PER SUB-STATE of a blocked agent, from lanes.json (the desktop reads the same entry in
# funnelPile.js). Seven surfaces each spelled "parked at its prompt" their own way, and none of them
# could say "stuck on a rate limit" at all, because each composed its sentence from two booleans
# (the 2026-09-18 audit's top open item). The request's KIND picks the sentence; the booleans are
# the fallback for a run whose word is silent.
SAYS = next(l for l in json.loads((Path(__file__).parent / 'lanes.json').read_text(encoding='utf-8'))['lanes'] if l['key'] == 'blocked')['says']
_SUB = {'approval_needed': 'approval', 'stalled': 'stalled', 'input_needed': 'asking'}


def sub_state(waiting: bool = True, asking: bool = False, req: dict = None) -> str | None:
    """'asking' | 'approval' | 'stalled' | 'parked', or None when the agent is not waiting at all."""
    if req: return _SUB.get(str(req.get('kind') or ''), 'asking')
    return ('asking' if asking else 'parked') if waiting else None


def says(sub: str, agent: str = None, text: str = '') -> str:
    """The sentence for a sub-state: with the request's words when it has any."""
    s = SAYS.get(sub) or SAYS['parked']
    text = ' '.join(str(text or '').split())[:300]
    return (s['line'] if text and s.get('line') else s['bare']).format(agent=agent or SHOWN, text=text)


def request_id_for(text: str) -> str:
    """A stable id for a request whose producer gave none: the same question asked twice is one request."""
    return hashlib.sha1(' '.join(str(text or '').split()).lower().encode()).hexdigest()[:12]


def fresh_id(store, tid: int, rid: str) -> str:
    """`rid` for an ask raised again: the one still open under it, else an id this task never used. An id once answered stays answered
    (open_requests), so the same press handed over a second time was recorded under it and never shown: no card, no chip, "agent done"
    (the owner, 2026-11-10: "i cant see the screen")."""
    evs = events(store, tid)
    if (o := next((e['RequestId'] for e in open_requests(evs) if str(e['RequestId']).split('~')[0] == rid), None)): return o
    used, n = {e['RequestId'] for e in evs}, 2
    if rid not in used: return rid
    while f'{rid}~{n}' in used: n += 1
    return f'{rid}~{n}'


def _live(tid: int):
    from . import terminal as term
    return next((x for x in list(term.SESSIONS.values()) if getattr(x, 'task_id', None) == tid and getattr(x, 'alive', False)), None)


def on_task(tid, store=None) -> bool:
    """IS AN AGENT ON THIS TASK NOW - one answer for the rail's buttons, the phone's card, the Assistant and the task's page: a session open
    on it (coding terminal or chat), or its start in flight (general.starting, read on the caller's `store`). A chat agent that idled out (general.idle_out) is not - its
    session is gone until the next line brings it back - though its row's lane, its Assignee and its last event still name an agent: the
    phone read the lane and said "working" over a task whose page read idle."""
    try: tid = int(tid)
    except (TypeError, ValueError): return False
    from . import terminal
    from .general import starting
    try: return terminal.for_task(tid, details=False) is not None or (store is not None and starting(store, tid))
    except Exception: return False


LIVE_SESSION = 'the agent session on it is still open'

def live_work(store, tid: int, skip: tuple = ()) -> list:
    """Everything still working or live on this task, each in its words - [] when nothing is. THE ONE CHECK every AUTOMATIC close asks
    (the owner, 2026-11-01: "If anything still working never close the task automatically" - a Send closed a task whose agent sat at
    its prompt waiting on him). An agent waiting on the owner is live: its session is open. `skip` names work the caller IS ('routine').
    The owner's own closes - Mark done, Send and close - never ask this."""
    from . import workflows, writeup
    tid, out = int(tid), []
    if _live(tid): out.append(LIVE_SESSION)
    elif any(r.get('TaskId') == tid for r in store.running_runs()): out.append('an agent run on it is still going')
    if writeup.running(tid) and not writeup.in_job(): out.append('its write-up is still being written')
    if workflows.at_work(tid) and 'routine' not in skip: out.append('its routine is still running')
    if store.get_dispatch(tid): out.append('an agent is queued to start on it')
    return out


def current_sid(store, tid: int):
    """The run that owns the task now: its live session, else the newest run that ever reported."""
    s = _live(tid)
    if s: return str(s.sid)
    evs = store.worker_events(tid)
    return str(evs[-1]['Sid']) if evs else None


def idled(store, tid: int, sid: str):
    """A session closed QUIETLY while it rested (general.idle_out, acpcoding.ACPCoding.idle_out): said on its record, so every reader - after a
    restart too - tells it from a walk-out (taskstate.left: the transcript it filed is no "left without finishing"). Nothing in the chat."""
    store.audit('task', tid, 'agent_idled_out', 'assistant', 'agent', {'sid': sid})
    try: record(store, tid, sid, 'idled', source='taskuary')
    except Exception as e: logger.debug(f'task {tid}: its quiet close was not recorded - {e}')


def record(store, tid: int, sid: str, kind: str, request_id: str = None, text: str = '', choices: list = None,
           source: str = 'api', event_id: str = None, asks: bool = False) -> bool:
    """One event. False when it is a replay (same event id), a duplicate open request, or from a run that
    is no longer the task's current one (PW-227). `asks`: this turn_end is of a turn that asked him a question, recorded right after it."""
    if kind not in KINDS: raise ValueError(f'unknown worker event: {kind}')
    if event_id and store.worker_event_exists(event_id): return False
    # a LIVE run owns the task: another run's word is stale and ignored. With no live run the newest run to
    # report is the task's current one (a restart, a headless worker) - its events are kept
    live = _live(tid)
    if live and str(sid) != str(live.sid) and kind not in TERMINAL:
        logger.debug(f'worker event from run {sid} ignored: task {tid} is with run {live.sid}')
        return False
    ask = None
    if kind in REQUESTS:
        request_id = request_id or request_id_for(text)
        if any(r['request_id'] == request_id for r in status(store, tid)['requests']): return False
        # ...a question another run takes over unanswered (carry), or another road files as well, is the same asking, under the name his screen holds
        ask = next((ask_id(e) for e in open_requests(store.worker_events(tid)) if kind == e['Kind'] == 'input_needed'
                    and (e['RequestId'] == request_id or text and words_of(e['Text']) == words_of(text))), None)
    store.add_worker_event({'TaskId': tid, 'Sid': str(sid), 'Kind': kind, 'RequestId': request_id, 'Ask': ask, 'Text': str(text or '')[:4000],
                            'ChoicesJson': json.dumps(list(choices)) if choices else None, 'Source': source, 'EventId': event_id})
    try: store._poke('task-changed', task_id=tid)
    except Exception: pass
    # ...A STEP ON A PAGE HANDED TO HIM HAS ITS CARD RAISED HERE, WHERE IT IS ASKED, and settled here where it closes (pagestep.sync) - never by a
    # read of the task (one transcript, pass 2: a read writes nothing)
    if kind in REQUESTS or kind == 'answered' or kind in TERMINAL:
        try:
            from . import pagestep
            pagestep.sync(store, tid)
        except Exception as e: logger.debug(f'task {tid}: the card of its step was not settled - {e}')
    from .terminal import INTERRUPTING
    if kind in TERMINAL and source not in INTERRUPTING:      # ...an answer still on its way to a run that is over never got there; one a stop cut is recover's
        for rows, qs in _under_way(store, tid, sid):
            if over := _GIVING.get((id(store), rows[0]['Id'])): over(False, 'the agent ended first')          # ...by the one end of its delivery: a note waits again, a bubble says so
            elif settle(store, tid, [e['Id'] for e in rows], False): _unsent(store, tid, rows, qs, 'it was not delivered: the agent ended first')
    if kind == 'turn_end':                       # ...and a wait whose answer this turn read is over (waiton.settle)
        try:
            from . import waiton
            waiton.settle(store, tid)
        except Exception as e: logger.debug(f'task {tid}: its wait was not settled - {e}')
    if kind == 'turn_end' or kind in TERMINAL or kind == 'idled':      # ...the chat at rest is written by the one worker (chatlog.rest), never a read
        from . import chatlog
        chatlog.advance_soon(store, tid, whole=chatlog.REST)
    if kind == 'turn_end' or kind in TERMINAL:   # a batch close that waited for the turn (batch.close_if_settled)
        try:
            from . import batch
            batch.turn_ended(store, tid)
        except Exception as e: logger.debug(f'task {tid}: the turn end was not passed on - {e}')
        try:                                     # ...and what it left of a press handed to it fails on its card, the tabs moved stand again
            from . import cardqueue
            cardqueue.turn_over(store, tid, ended=run_over(kind, tid))
        except Exception as e: logger.debug(f'task {tid}: the end of its turn was not settled on its cards - {e}')
    if kind == 'turn_end' or kind in REQUESTS:    # ...and its answer, or what it waits on, to the chats bound to it (agentchannels.py)
        try:
            from . import agentchannels
            agentchannels.on_event(store, tid, kind, text, source)
        except Exception as e: logger.debug(f'task {tid}: not said on its channel - {e}')
    if kind in RESTS or kind in TERMINAL and kind != 'stopped':         # ...and to the phone chat his line set it going from (remote_assistant.promise)
        try:
            from . import remote_assistant
            remote_assistant.turn_ended(store, tid)
        except Exception as e: logger.debug(f'task {tid}: the phone was not told its turn ended - {e}')
    return True


def background_jobs(e: dict) -> list:
    "the jobs of a `background` event still running now; [] for any other event"
    if not e or e.get('Kind') != 'background': return []
    from . import background
    try: return background.live(json.loads(e.get('ChoicesJson') or '[]'))
    except ValueError: return []


def events(store, tid: int, sid: str = None) -> list:
    return [e for e in store.worker_events(tid) if sid is None or str(e['Sid']) == str(sid)]


# A QUESTION NOBODY ASKED: a model's wording of the prose that ended a turn, which a build before 2026-11-10 recorded as a request and
# the row then read "Agent asked you: ...". Nothing writes one now (the owner: nothing is asked on the rail); the rows a database
# still holds are no request and no run
READ_OFF_PROSE = 'judge'
def open_requests(evs: list) -> list:
    """The requests still outstanding, oldest first.

    A question the owner has SPOKEN SINCE is not still being asked. `working` is the owner
    speaking - hooks.py records it on UserPromptSubmit - so a request from before their latest
    prompt has been overtaken by it, whether or not anyone wrote an `answered` event.

    Only the answer route writes one, and answering in the pane is the ordinary way to answer. So
    a single permission notification made a session read "stopped - waiting on you" for the rest
    of its life: TQ-0500 sat at the top of Work under that sentence while the agent was mid-search,
    twenty minutes and four prompts later (the owner, 2026-09-11: "when i input another prompt it
    does not pick up its coding again"). A request raised DURING the current turn still stands -
    it comes after that turn's own prompt.
    """
    # AN ANSWER ANSWERS WHAT WAS ASKED BEFORE IT: a request named by what it asks for (`signin:<site>`) is asked again when the site signs the
    # session out or wants a code - and the first sign-in's answer closed every later one before it was drawn (the recorded walk, 2026-11-11:
    # "I'm still waiting on the sign-in, which you're doing on the browser page", with no page shown and nothing lit)
    from .failures import cli_quota
    answered = {e['RequestId']: i for i, e in enumerate(evs) if e['Kind'] == 'answered'}
    spoke, one = -1, False
    for i, e in enumerate(evs):              # ...nor by the turn his answer to ONE question began: that says nothing of the others (claim)
        if e['Kind'] == 'answered': one = bool(e.get('Ask'))
        elif e['Kind'] == 'working' and e.get('Text') != WAKE: spoke, one = (spoke if one else i), False
    failed = next((i for i in range(len(evs) - 1, spoke, -1)
                   if evs[i]['Kind'] == 'failed' and cli_quota(evs[i].get('Text'))), -1)
    return [e for i, e in enumerate(evs)
            if i > max(spoke, failed) and e['Kind'] in REQUESTS and answered.get(e['RequestId'], -1) < i and e.get('Source') != READ_OFF_PROSE
            and not (e['Kind'] == 'stalled' and e.get('Source') == 'hook' and str(e.get('Text') or '').strip().lower() == 'unknown')]


def in_words(e: dict) -> bool:
    """A question the agent asked in its own words - never a step on a page, a press waiting in an app, or a chooser on its screen, each of
    which only his press, the page or the screen closes."""
    from .agentdesktop import READY
    r = str(e.get('RequestId') or '')
    return e.get('Kind') == 'input_needed' and e.get('Source') != 'screen' and ask_of(r)['ask'] == 'question' and not r.startswith(READY)


def words_of(text) -> str:
    "A question as its words alone - case, spacing and emphasis aside: what makes two asks the same ask."
    return ' '.join(re.sub(r'[*_`]', '', str(text or '')).split()).casefold()


def task_requests(store, tid: int) -> list:
    # Questions survive a background session change. Page and screen requests belong to one session.
    sid = current_sid(store, tid)
    pending = open_requests([e for e in store.worker_events(tid) or []
                             if e['Kind'] not in REQUESTS or str(e['Sid']) == sid or in_words(e)])
    # Older versions only dismissed the newest session on close. A reopened task must
    # not hold new mail behind a question from before that close.
    if pending and (closed := store._one("SELECT CreatedAt FROM audit WHERE EntityType='task' AND EntityId=? "
                                        "AND Action IN ('close_from_assistant','closed_by_road') ORDER BY Id DESC LIMIT 1", (tid,))):
        pending = [e for e in pending if not in_words(e) or e['CreatedAt'] >= closed['CreatedAt']]
    return pending


# ONE ASKING HAS ONE NAME (`target` wherever a surface holds a question, and hands it back with his answer): the event that first asked it, kept when
# another run takes the question over (record). Its request id is no name - it is its question's words, the same for tomorrow's and another task's.
# His questions card is an asking too, by its review: `rv<id>`
def ask_id(e: dict) -> str: return e.get('Ask') or f"q{e['Id']}"
def answered_one(evs: list) -> bool:
    "Was the last thing he said, by these events, the answer to one named question? - what else is asked then still waits."
    return bool((next((e for e in reversed(evs) if e['Kind'] == 'answered' or e['Kind'] == 'working' and e.get('Text') != WAKE), None) or {}).get('Ask'))
def asked_as(store, tid: int, target: str) -> list:
    "The open requests of the asking `target` and those it is answered with (its group), oldest first - [] where it no longer waits."
    if (store.get_task(int(tid)) or {}).get('Status') in (None, 'done', 'dropped'): return []
    evs = task_requests(store, int(tid)); one = next((e for e in reversed(evs) if ask_id(e) == target), None)
    g = one and group_of(one['RequestId'])
    return list({e['RequestId']: e for e in evs if ask_id(e) == target or g and group_of(e['RequestId']) == g}.values()) if one else []
def stands(store, tid: int, target: str) -> bool:
    "Does the asking `target` still wait for his answer? - never on a task he closed."
    from .proposals import asks_waiting
    if not str(target).startswith('rv'): return bool(asked_as(store, tid, target))
    return (store.get_task(int(tid)) or {}).get('Status') not in (None, 'done', 'dropped') and any(f"rv{r['ReviewId']}" == target for r in asks_waiting(store, tid))


def takes_line(store, tid: int, target: str) -> bool:
    """Is the asking `target` answered by his next line (general.take_line) - his questions card, or words an agent that takes prompts asked and waits
    for as its next one - rather than by the worker's own answer: a permission, a sign-in, or anything a terminal's screen stands on?"""
    from .terminal import is_acp
    if str(target).startswith('rv'): return True
    q = next((_public_request(e) for e in asked_as(store, tid, target) if ask_id(e) == target), None)
    if not q or q['kind'] == 'approval_needed' or q.get('ask', 'question') != 'question': return False
    return not (s := _live(tid)) or own_question(q) and (hasattr(s, 'send_prompt') or is_acp(s))


# HIS ANSWER IS ONE STORED RECORD FROM HIS PRESS: the `answered` row, with his words whole and the asking they answer (its request, asked before it), and
# while its delivery is under way its State - SENDING to a worker, or LINE and the name of the kept line that carries it. The delivery's own word ends it
# (settle): there, or `undelivered` - his words kept, the question waiting again. A line's word is its own handover (line_over)
SENDING, LINE = 'sending', 'line:'
def accepted(out: dict) -> bool:
    "Is his answer with its agent, or on its way there? - `delivered` alone says it is there."
    return bool(out.get('delivered')) or out.get('state') == SENDING
def claim(store, tid: int, said: dict, actor: str = 'owner', target: str = None, turn: bool = False, state: str = None) -> list:
    """HIS ANSWER TAKES THE QUESTION BEFORE IT IS DELIVERED, in one transaction with the look that it still waits - whichever screen, line or phone it
    came from, so of two answers to one question the agent hears the first. `said`: {request id: his words}; `target`: the asking he answered.
    `turn`: it reaches the agent as its next turn, and the others it asked still wait. `state`: how it goes there. -> what was written, [] where any
    no longer waits."""
    with store.one_write():
        top, last = 0, {}
        for e in store.worker_events(int(tid)):
            top = e['Id']
            if e['RequestId'] in said and e['Kind'] in (*REQUESTS, 'answered'): last[e['RequestId']] = e
        if not said or len(last) < len(said) or any(e['Kind'] == 'answered' for e in last.values()): return []
        if target and target not in map(ask_id, last.values()): return []
        for rid, words in said.items():
            store.add_worker_event({'TaskId': int(tid), 'Sid': current_sid(store, tid), 'Kind': 'answered', 'RequestId': rid, 'Text': str(words),
                                    'Source': said_by(actor), 'Ask': target if turn else None, 'State': state})
        got = [e['Id'] for e in store.worker_events(int(tid)) if e['Id'] > top]
    _settled(store, int(tid))
    return got
def settle(store, tid: int, got: list, ok: bool) -> bool:
    "Say of the answer `got` that it is with its agent - or not: it answered nothing, and the question waits again by the same name. False where it was said before."
    with store.one_write():
        mine = [e['Id'] for e in store.worker_events(int(tid)) if e['Id'] in got and e.get('State')]
        for i in mine: store.answer_over(i, 'answered' if ok else 'undelivered')
    if mine: _settled(store, int(tid))
    return bool(mine)
def line_over(store, tid: int, names, ok: bool) -> bool:
    """THE KEPT LINE'S OWN HANDOVER IS THE RECEIPT OF THE ANSWER IT CARRIES: taken by a turn (general.take_kept), it is there; its start failed, or he took
    it back, and the question is his again. False where none of the lines `names` carried one."""
    ways = {f'{LINE}{n}' for n in names if n}
    got = [e['Id'] for e in store.worker_events(int(tid)) if e.get('State') in ways] if ways else []
    return bool(got) and settle(store, tid, got, ok)
def _under_way(store, tid: int, sid=None) -> list:
    "The answers of task `tid` typed to a worker (run `sid`) whose delivery is not heard from: [(their rows, their questions)] by the asking each answers."
    out, evs = {}, store.worker_events(int(tid))
    for i, e in enumerate(evs):
        if e.get('State') != SENDING or sid and str(e['Sid']) != str(sid): continue
        q = next((x for x in reversed(evs[:i]) if x['Kind'] in REQUESTS and x['RequestId'] == e['RequestId']), None)
        if q: a = out.setdefault(e.get('Ask') or group_of(e['RequestId']) or ask_id(q), ([], [])); a[0].append(e); a[1].append(q)
    return list(out.values())
def _unsent(store, tid: int, rows: list, qs: list, why: str):
    said = '; '.join(f'"{q["Text"][:160]}": {e["Text"]}' for e, q in zip(rows, qs))
    waits = ' The question waits for you.' if stands(store, tid, ask_id(qs[0])) else ''
    store.add_comment(int(tid), 'taskuary', 'agent', f'Your answer to {said} - {why}.{waits}')
def _stands(store, tid: int, target: str, words: str, files, name: str) -> None:
    """HIS ANSWER TYPED TO A TERMINAL IS HIS LINE OF THE CHAT, from the press (locked rule 14: his every line is one right-side bubble) - kept and heard by
    the road every line of his takes, already on its way: nothing hands it over again. Sent again (Try again) it is the line it was."""
    from . import chatlog, conversation, general, turnend
    with store.one_write():
        if chatlog.get(store, tid, name): conversation.hear(store, tid, [name], standing=True)
        else: general.take_kept(store, tid, {general.wait_line(store, tid, words, files, name)}, told=False, standing=True)
        chatlog.update(store, tid, name, err='', target=target)
        turnend.start(store, tid)
def _not_there(store, tid: int, target: str, why: str) -> None:
    "...and one that did not get there says so under it, its Try again there while the question it answered waits - heard by nobody, so nothing reads at work for it."
    from . import chatlog, conversation
    for r in store._rows("SELECT Key, Body FROM chatlog WHERE TaskId=? AND Kind='line'", (int(tid),)):
        if (b := json.loads(r['Body'] or '{}')).get('target') == target and not b.get('err'):
            conversation.unhear(store, tid, [r['Key']])
            chatlog.update(store, tid, r['Key'], err=f'Not delivered: {why}', over=not stands(store, tid, target))
def recover(store) -> None:
    """What a stop left on its way to a worker (a start of the app): whether it got there is not known, so it is never given again - it is his to look at,
    his words kept. A kept line needs nothing here: it still waits, and its handover says so - nor does a note, which waits by the box again."""
    store.typing_cut()
    for tid in store.answers_on_the_way():
        for rows, qs in _under_way(store, tid):
            if settle(store, tid, [e['Id'] for e in rows], False):
                _not_there(store, tid, ask_id(qs[0]), 'Taskuary stopped while it was being given, so whether it got there is not known')
                _unsent(store, tid, rows, qs, 'Taskuary stopped while it was being given: whether it got there is not known, so it was not given again')
def _settled(store, tid: int):
    try: store._poke('task-changed', task_id=tid)
    except Exception: pass
    try:
        from . import pagestep
        pagestep.sync(store, tid)
    except Exception as e: logger.debug(f'task {tid}: the card of its step was not settled - {e}')


def let_go(store, tid: int, why: str) -> list:
    """THE AGENT'S QUESTION TO HIM STANDS UNTIL HE ANSWERS IT (a press, his line, his answer outside - line_answers), THE TASK CLOSES, OR THE AGENT
    TAKES IT BACK (the owner, 2026-11-24) - never because a later turn did not ask it again. Each question in words still open on the task's
    run is answered by `why` (concierge.close_task; ask_owner's `withdraw`). [the texts let go]."""
    out = [e for e in task_requests(store, int(tid)) if in_words(e)]
    for e in out: record(store, int(tid), e['Sid'], 'answered', request_id=e['RequestId'], text=why, source='taskuary')
    return [e['Text'] for e in out]


def _public_request(e: dict) -> dict:
    try: choices = json.loads(e['ChoicesJson']) if e.get('ChoicesJson') else []
    except ValueError: choices = []
    # `source` travels with it because it changes what an ANSWER is: a request read off a chooser is
    # answered by picking, not by typing the option's words back at it (see `answer`)
    a = ask_of(e['RequestId'])
    # ...A STEP THE AGENT NAMED IS ASKED BY ITS NAME (the owner's ruling, 2026-11-19: "PermitWatch asks a human check", never "sign in" because
    # the page also has a password field): a sign-in ask whose words are the agent's step (signin.needs: "Your turn in the browser on ...")
    # is `named` - the page says those words; the vault's road on that page runs all the same
    if a.get('ask') == 'signin' and str(e.get('Text') or '').startswith(NAMED_STEP): a = {**a, 'named': True}
    return {'request_id': e['RequestId'], 'target': ask_id(e), 'kind': e['Kind'], 'text': e['Text'], 'choices': choices,
            'sid': e['Sid'], 'at': e['CreatedAt'], 'source': e.get('Source') or 'api', **a}
NAMED_STEP = 'Your turn in the browser'          # the words signin.needs and browserview.your_turn open a step the agent named with
_FRAME = re.compile(rf'^{NAMED_STEP}(?: on .+?)?: ')
# ...ITS CARD FRAMES IT ONCE (the recorded re-walk, 2026-12-02: "Your step on the page, open beside this card: Your turn in the browser on
# 127.0.0.1: Sign in..."): the card says whose step and on which site; the step is its own words
def step_of(text) -> str:
    "The step itself, as a request handed over on a page words it - without the frame Taskuary wrote round it."
    return _FRAME.sub('', ' '.join(str(text or '').split()), count=1)


# WHICH KIND OF ASK, SAID BY THE SERVER (the roads audit, 2026-11-19): the page read `signin:` and `yourturn:` off the request id in five places,
# each its own copy of a marker only this app writes. It is read here, once: {'ask': 'signin' | 'turn' | 'question', 'site': the site a sign-in is for}
def ask_of(rid) -> dict:
    from .browserview import TURN_PREFIX
    from .signin import PREFIX
    r = str(rid or '')
    return {'ask': 'signin', 'site': r[len(PREFIX):].split('~')[0]} if r.startswith(PREFIX) else {'ask': 'turn' if r.startswith(TURN_PREFIX) else 'question', 'site': ''}


def page_step(req) -> bool:
    """Is this open request a step on a page that is the owner's (a hand-over, a sign-in)? Only his press, the page moving on or the sign-in
    road closes one - never Taskuary's words about something else (walk 9, 2026-11-23: an Approve's result answered a robot check)."""
    return bool(req) and ask_of(req.get('request_id') or req.get('RequestId'))['ask'] != 'question'


def status(store, tid: int) -> dict:
    """{state, requests, result, sid, live}. Derived, never guessed: no event and no request is `unknown`."""
    sid = current_sid(store, tid)
    live = _live(tid) is not None
    evs = events(store, tid, sid) if sid else []
    requests = [_public_request(e) for e in open_requests(evs)]
    # what the run SAID last - the Stop hook's last_assistant_message (hooks.py) - so a card with the screen
    # folded still shows what the agent is waiting on (the owner, 2026-09-23: "when it's closed you can't
    # see any of the questions")
    said = next((e['Text'] for e in reversed(evs) if e['Kind'] == 'turn_end' and e.get('Text')), '')
    out = {'sid': sid, 'live': live, 'requests': requests, 'result': None, 'state': 'unknown', 'said': said}
    evs = [e for e in evs if e['Kind'] not in NOTES]
    if not evs: return out
    last = evs[-1]
    if last['Kind'] in TERMINAL: out['state'] = last['Kind']; return out
    # a wall outranks any question: nothing can be answered through a rate limit
    if any(r['kind'] == 'stalled' for r in requests): out['state'] = 'stalled'; return out
    if any(r['kind'] == 'approval_needed' for r in requests): out['state'] = 'approval_needed'; return out
    if requests: out['state'] = 'input_needed'; return out
    # a finish counts until a new turn starts work again
    for e in reversed(evs):
        if e['Kind'] == 'finished': out['state'], out['result'] = 'finished', e['Text']; return out
        if e['Kind'] == 'working': break
    if not live: out['state'] = 'disconnected'; return out
    # the newest word decides: a prompt submitted is work in flight; an answer delivered is work resumed; a
    # response that merely ended is nothing anyone should act on (PW-226)
    jobs = background_jobs(last)
    if jobs: out['background'] = jobs
    out['state'] = 'working' if last['Kind'] in ('working', 'answered') or jobs else 'unknown'
    return out




# A QUESTION THE AGENT ITSELF ASKED, as its run recorded it: its question tool's (q:<group>:<n>), a chooser read off its screen or an API
# agent's ask - never the CLI's bare idle notice, which follows
# every quiet turn whether or not anything was asked. RESUMED is one of those carried onto the session a restart reopened (server.resume_asking):
# still the agent's question, and the mark that it was brought back once already
RESUMED = 'resumed'
def own_question(r: dict) -> bool:
    return r.get('kind') == 'input_needed' and bool(r.get('text')) and (r.get('source') in ('screen', 'api', RESUMED) or bool(group_of(r.get('request_id'))))


# ...AND A QUESTION GOES ON WITH THE WORK WHEN ANOTHER RUN TAKES IT (a restart reopened it, server.resume_asking; his switch of the task's AI
# started a new one, server._take_ai): asked again on the new run as it was - his to answer still, and read by the new agent as its own
def carry(store, tid: int, qs: list, sid: str, source: str = None, words: bool = False) -> None:
    """Record each question `qs` (open requests of an earlier run) on run `sid`: `source` marks them (RESUMED: brought back once), else as they
    were; `words` folds a chooser's options into its text (a coding pane answered in words)."""
    for q in qs:
        record(store, tid, sid, 'input_needed', request_id=q['request_id'], source=source or q.get('source') or 'api', choices=None if words else q['choices'],
               text=f"{q['text']} ({' / '.join(q['choices'])})" if words and q['choices'] else q['text'])


# HIS LINE TYPED UNDER A QUESTION ANSWERS IT (walk 10, 2026-11-23): an API agent's ask_owner stands while its turn goes on, and the line he
# typed under "Answer the agent's question..." went into that turn - the agent used it, and every later turn was still told "YOUR QUESTION
# STILL WAITING FOR THE OWNER" over the box still asking. Its own questions (never a sign-in or a step on the page, which only his press or
# the page closes) are answered by that line, so the screen and the agent read one state
def line_answers(store, tid: int, text: str, actor: str = 'owner', target: str = None, files=None, line: str = '') -> list:
    """Record the owner's line as the answer to each question the task's agent itself asked and is still asking - or to the one asking he answered
    (`target`, with its group): the ids answered. `line`: the kept line's name, whose handover delivers it (line_over); `files`: what he attached to it."""
    from .proposals import by_line                     # ...its questions card is the same answer (locked rule 4)
    sid, text = current_sid(store, tid), text or ', '.join(Path(f).name for f in files or ())
    if target and target.startswith('rv'):
        got = [f'rv{x}' for x in by_line(store, tid, text, actor, int(target[2:]), files)]
        # ...what else the agent asks is not answered by the turn this one begins (open_requests)
        if got and task_requests(store, tid): store.add_worker_event({'TaskId': int(tid), 'Sid': sid, 'Kind': 'answered', 'RequestId': target, 'Ask': target, 'Text': str(text)[:4000], 'Source': said_by(actor)})
        return got
    rs = [e['RequestId'] for e in asked_as(store, tid, target)] if target else [
        r['request_id'] for r in (status(store, tid)['requests'] if sid else []) if own_question(r) and r.get('ask') == 'question' and str(r['sid']) == str(sid)]
    if rs: claim(store, tid, dict.fromkeys(rs, ' '.join(str(text).split())), actor, target, turn=bool(target), state=f'{LINE}{line}')
    return rs if target else rs + [f'rv{x}' for x in by_line(store, tid, text, actor, files=files)]


def answering(store, tid: int, at: float) -> bool:
    """IS HIS LINE THAT CAME AT `at` THE ANSWER TO A QUESTION THE AGENT ASKED IN WORDS - a chip he pressed or words he typed under it? Read off the
    record alone, at any time after: the newest such question before the line, with nothing of his said since it (a line, a prompt in the
    pane) and no answer to it from an earlier second (a press, the agent taking it back). His answer is no moving on: it greys no card
    (proposals.bears)."""
    from .conversation import ep
    from . import general
    evs, sec = events(store, int(tid)), int(at)
    q = next((i for i in range(len(evs) - 1, -1, -1) if in_words(evs[i]) and ep(evs[i]['CreatedAt']) <= at), None)
    if q is None: return False
    asked = ep(evs[q]['CreatedAt'])
    if any(ep(e['CreatedAt']) < sec and (e['Kind'] == 'answered' and e['RequestId'] == evs[q]['RequestId'] or e['Kind'] == 'working' and e.get('Text') != WAKE)
           for e in evs[q + 1:]): return False
    return not any(asked < at < sec for at, _ in his_lines(store, tid))
def his_lines(store, tid: int) -> list:
    "[(when, his words)] of each line he typed on task `tid`, oldest first - never a note Taskuary wrote in his place."
    from .conversation import ep
    from . import general
    return [(ep(x['CreatedAt']), general.line_words(x)) for x in store.list_comments(int(tid), internal=True)
            if x.get('ActorType') in (general.USER_TYPE, general.WAITING_TYPE) and x.get('Actor') == 'owner' and not general.is_brief(x)]


def left_asking(store, tid) -> list:
    """The questions a run that is OVER was still asking the owner when it ended - cut off by a restart, its CLI gone, stopped - with no
    prompt of theirs since: [] while a session is live (its own pane asks) or when the run ended on no question of its own.

    A run that ends there is still waiting on the owner (the owner, 2026-11-03: "it's asking me question but the ai closed the agent why?"):
    an agent's "Ready to push to main - go ahead?" was cut off by an update's restart, and the page drew a finished run with nothing asking."""
    if not tid or _live(int(tid)): return []
    st = status(store, int(tid))
    return [r for r in st['requests'] if own_question(r)] if st['state'] in ('disconnected', 'stopped') else []


# A RUN AT REST, BY ITS OWN LAST WORD: a turn that ended, or the request it ended on - nothing under way, nothing that ended it. What a
# restart may take as "not interrupted" (terminal.release_task) and the rail as "reads as it did live" (funnel.paused_conversation)
RESTS = ('turn_end', *REQUESTS)
def at_rest(store, tid, evs=None) -> bool: return ((newest(store, tid, evs, skip=NOTES) or {}).get('Kind')) in RESTS


def newest(store, tid, evs=None, kinds=None, skip=()):
    """The task's newest event - of `kinds` only, none of `skip` - or None: off `evs` (its events, oldest first) when the caller holds
    them (taskstate.TaskState), else the one indexed row (store.last_worker_event). The same reading either way."""
    if evs is None: return store.last_worker_event(tid, kinds=kinds, skip=skip)
    return next((e for e in reversed(evs) if (not kinds or e['Kind'] in kinds) and e['Kind'] not in skip), None)


def ended(store, tid, live_too: bool = False, evs=None) -> str | None:
    """How the task's last run ENDED, by its own word, with nothing live on it: 'finished' (an explicit result no prompt has
    followed, as status reads it), 'failed', 'stopped' or 'disconnected' - else None: live, never reported, or silent on how it
    ended. Silence is never an ending here: a general conversation that answered and closed is a saved conversation, not a failure.

    THE ONE READING every surface takes of a run that is over (G7, 2026-10-20): the task list and the Board said "on you" or
    "waiting to start" over a run that failed, finished or was stopped, while the worker said so - taskstate and the rail read it here."""
    # `live_too`: the run's own last word even while its session is still open - a run that FAILED reads failed whatever the
    # session does (R2): a failed agent whose session stayed up read "waiting on you" on the phone (the 2026-10-22 re-walk)
    if not tid or (_live(tid) and not live_too): return None
    last = newest(store, tid, evs, skip=NOTES)
    if not last: return None
    if last['Kind'] in TERMINAL: return last['Kind']
    fin = newest(store, tid, evs, ('finished',))
    work = fin and newest(store, tid, evs, ('working',))
    return 'finished' if fin and (not work or work['Id'] < fin['Id']) else None


# QUESTIONS ASKED TOGETHER (the owner, 2026-09-28: a coding agent's three questions showed as one, and the answer was
# typed into the wrong question). One ask's questions share a stem - q:<group>:<n> - so every surface reads the group
# and answers it whole. The group is keyed on the questions themselves.
_QID = re.compile(r'^q:([0-9a-f]{10}):(\d+)$')


def group_key(key: str) -> str: return hashlib.sha1(str(key or '').encode('utf-8')).hexdigest()[:10]
def question_id(group: str, i: int) -> str: return f'q:{group}:{i}'


def group_of(request_id) -> str | None:
    m = _QID.match(str(request_id or ''))
    return m.group(1) if m else None


def group_requests(evs: list, group: str) -> list:
    """Every request of one group, open or answered, in the order they were asked."""
    got = {}
    for e in evs:
        if e['Kind'] in REQUESTS and group_of(e['RequestId']) == group: got.setdefault(e['RequestId'], e)
    return sorted(got.values(), key=lambda e: int(_QID.match(e['RequestId']).group(2)))


def question_group(store, t) -> list:
    """The questions of the newest open ask, in order, as public requests - one when it was asked alone."""
    tid, sid = getattr(t, 'task_id', None), str(getattr(t, 'sid', '') or '')
    if not tid or not sid: return []
    evs = events(store, tid, sid)
    open_ = open_requests(evs)
    if not open_: return []
    newest = open_[-1]
    g = group_of(newest['RequestId'])
    if not g: return [_public_request(newest)]
    ids = {e['RequestId'] for e in open_}
    return [_public_request(e) for e in group_requests(evs, g) if e['RequestId'] in ids]


# SET WHEN TASKUARY STOPS (desktop.Server). uvicorn waits for open requests BEFORE the lifespan shutdown, so a permit held for the
# owner held the process open with it (R26, the task 10 live check). Every wait at a card watches this (presswait.hold), and lets go
# the moment the server is told to exit.
STOP = threading.Event()
# ...and the server itself, so Quit in the browser (POST /api/quit) can tell it to exit. Here and not on desktop.Server: the exe runs
# desktop.py as __main__, a second copy of that module, and this one is shared by both (2026-10-25)
SERVER = [None]
# ...and the desktop window's "come to the front", so Taskuary started again shows this one instead of opening a second (POST /api/window)
SHOW = [None]


# WHOSE WORDS AN ANSWER IS (the agent walk, 2026-11-09). The waiting room's own notes - a press that went, a branch that landed - reach an
# agent parked on a question as the thing that lets the question go. They are Taskuary's, never the owner's: the note stood in their bubble
# ("You: The owner pressed Send on what you set up..."), went into the record the Advisor learns the owner's words from, and the press
# itself waited twelve seconds on the turn it began. Its writer is the room's 'router'; anyone else answering is the owner
def ours(actor) -> bool: return actor == 'router'
def said_by(actor) -> str: return 'taskuary' if ours(actor) else 'owner'
def _as(actor) -> dict: return {'brief': True} if ours(actor) else {}
def _brief(sess, text, done=lambda ok: None):
    "Taskuary's note as a chat agent's next turn, on its own thread: nobody who pressed a button waits for the turn that follows."
    def go():
        try: sess.send_prompt(text, brief=True); done(True)
        except Exception as e: logger.warning(f"task {getattr(sess, 'task_id', '?')}: Taskuary's note did not reach its agent - {e}"); done(False)
    threading.Thread(target=go, daemon=True, name='brief').start()


def _stranger_held(store, tid, rids=()) -> dict:
    """An answer refused because the task turned a stranger's under a full session (terminal.stranger_now): letting it go is the agent's
    next step with full tools. {} when the answer may go.
    A PERMISSION is no relay: Allow/Deny is the owner's own ruling on the one tool call it shows and puts no words in the session,
    so answers to permissions only always go - held, a stranger's pane sat on its prompt with no way left to refuse it."""
    from . import terminal as term
    if rids:
        kinds = {e['RequestId']: e['Kind'] for e in events(store, tid) if e['Kind'] in REQUESTS}
        if all(kinds.get(r) == 'approval_needed' for r in rids): return {}
    why = term.stranger_now(store, tid)
    return {'delivered': False, 'state': 'held_stranger', 'why': why} if why else {}


_GIVING = {}             # (its store, the first row of the answer) -> the end of the delivery under way in this process (_put's `done`)
def _put(store, tid: int, sess, reqs: list, said: dict, how, actor: str, target: str = None, turn: bool = False, one: bool = False, after=None, line=None) -> dict:
    """HIS ANSWER CLAIMED, PUT TO THE AGENT, AND CLOSED BY WHAT ITS DELIVERY SAYS (`how(done)`; `done(ok)` from the typing's own thread too): only then is
    it said to be there, or his words said to be kept and the question his again - `after(ok)` then. -> what is known as this answers: 'sending' until then."""
    from .terminal import Unsure
    if not (got := claim(store, tid, said, actor, target, turn, SENDING)): return dict(TAKEN)
    if line: _stands(store, tid, *line)
    who, out = getattr(sess, 'agent', None) or getattr(sess, 'label', None) or 'the agent', {}
    def done(ok, why='it was typed and never sent', unsure=False):
        out.update({'delivered': True, 'state': 'delivered', 'sid': sess.sid} if ok else {'delivered': False, 'state': 'unknown' if unsure else 'failed', 'why': why[:200]})
        _GIVING.pop((id(store), got[0]), None)
        if not settle(store, tid, got, ok): return
        if line:
            from . import general
            if not ok: _not_there(store, tid, line[0], why)
            general.answered(tid, every=True, store=store)          # ...at its prompt now, or not: its start is through, and the pane says it works
        words = lambda n=None: '; '.join(f"\"{r['text'][:160]}\": {said[r['request_id']][:n]}" for r in reqs)
        if not ok: store.add_comment(tid, actor, 'human', f"Answer to {words()} - {'not known to have reached' if unsure else 'could not be delivered to'} {who}: {why}")
        else:
            store.add_comment(tid, actor, 'human', f'Told {who} (run {sess.sid}), which was asking {words(500)}' if ours(actor) else f'Answered {words(500)} - delivered to {who} (run {sess.sid}).')
            store.audit('task', tid, 'worker_answer', actor, detail={**({'request_id': reqs[0]['request_id']} if one else {'request_ids': [r['request_id'] for r in reqs]}), 'sid': sess.sid})
        if after: after(ok, unsure)
    _GIVING[id(store), got[0]] = done
    try: how(done)
    except Exception as e: done(False, say.said(e), isinstance(e, Unsure))
    return out or {'delivered': False, 'state': SENDING, 'sid': sess.sid}


def _group(store, tid: int, sess, reqs: list, answers: dict, actor: str, target: str = None, files=None, line=None, after=None) -> dict:
    "Every question of one ask answered together (request id -> words): one message naming each, or - on a terminal that stands on them - each on its own, the next once the last is there."
    from . import general, terminal as term
    reqs = [r for r in reqs if answers.get(r['request_id'])]
    chat = hasattr(sess, 'send_prompt')
    if not chat and not term.is_acp(sess) and _cli(sess) != 'codex':
        if files: return dict(PICK_ONLY)
        def give(i):
            def then(ok, unsure=False):
                if after and (not ok or i + 1 == len(reqs)): after(ok, unsure)
                if ok and i + 1 < len(reqs):
                    if give(i + 1) == TAKEN and after: after(True)          # ...the rest he answered meanwhile: what went is all there was to give
                elif rest := [] if ok else reqs[i + 1:]: store.add_comment(tid, actor, 'human', 'Not given either: ' + '; '.join(f"\"{r['text'][:160]}\": {answers[r['request_id']]}" for r in rest))
            out = _one(store, tid, sess, reqs[i], answers[reqs[i]['request_id']], actor, target=reqs[i]['target'] if target else None, after=then, line=line)
            return give(i + 1) if out == TAKEN and i + 1 < len(reqs) else out          # ...one he answered meanwhile is passed over
        return give(0) if reqs else dict(TAKEN)
    text = general.with_files('\n'.join(f"{i}. {r['text']} - {answers[r['request_id']]}" for i, r in enumerate(reqs, 1)), files)
    def how(done):
        if chat: _brief(sess, text, done) if ours(actor) else (sess.send_prompt(text), done(True))
        # codex asked in words: its answers are its next turn, through its own queue (typed only if that refuses)
        elif term.queue_codex(sess, text): done(True)
        elif term.type_into(sess, text, done=done, **_as(actor)) is False: raise RuntimeError('its session has ended')
    return _put(store, tid, sess, reqs, {r['request_id']: _whole(answers[r['request_id']], files) for r in reqs}, how, actor, target, turn=bool(target), after=after, line=line)


def _whole(words: str, files) -> str:
    "His answer as its record keeps it: his words, and the files that went with them."
    return ' '.join(str(words).split()) + (f" (with {', '.join(Path(f).name for f in files)})" if files else '')


PUT_DOWN = .6            # a TUI's chooser closing on Esc, before a line is typed into the box under it


_NUMBERED = re.compile(r'(?:^|[\n,;])\s*(\d{1,2})\s*[:.)\-]?\s+')
_LINES = re.compile(r'(?m)^\s*(\d{1,2})[:.)]\s+')          # ...a card's own form (questionsCard.answerLine): each answer from the start of a line


def split_answers(text: str, qs: list) -> dict:
    """The owner's one line for several questions (a chat's answer): "1 main, 2 raise the cap" goes to each by its
    number - the numbers are the ones WE put on the questions. Anything unnumbered is the whole line, for each."""
    raw, got, at = str(text or ''), {}, []
    words = ' '.join(raw.split())
    # ...an answer runs to the next question's number, its commas and its lines its own - in whatever order he took them, each number once
    for m in (_LINES if len(_LINES.findall(raw)) > 1 else _NUMBERED).finditer(raw):
        if 0 < int(m[1]) <= len(qs) and int(m[1]) not in {int(x[1]) for x in at}: at.append(m)
    for m, end in zip(at, [*(x.start() for x in at[1:]), None]):
        q, said = qs[int(m[1]) - 1], raw[m.end():end].strip()
        one = said.split('\n')[0]
        got[q['request_id']] = one if q.get('choices') and pick_of(q['choices'], one) else said
    return {q['request_id']: got.get(q['request_id'], words) for q in qs}


TAKEN = {'delivered': False, 'state': 'resolved', 'why': 'that request is no longer outstanding'}


PICK_ONLY = {'delivered': False, 'state': 'pick_only', 'why': 'the agent waits for a pick, which takes no files - give the pick alone, then send the files as your next line'}
UNNAMED = {'delivered': False, 'state': 'unnamed', 'why': 'the agent asks something, and these words name no question of its - answer it where it is asked'}


def answer(store, tid: int, request_id: str, text: str, actor: str = 'owner', owner: str = None, press: bool = False, target: str = None, files=None, **line) -> dict:
    """THE ONE OPERATION AN ANSWER OF HIS IS GIVEN BY, whichever screen, chat or retry it came from: to the asking `target` he saw (ask_id) and no other - refused
    without one, so no door can lose it unseen. His questions card, and words an agent takes as its next prompt, go as his line (takes_line; `line`: take_line's own);
    a permission, a chooser or anything on a terminal's screen by the worker's own road. `request_id` alone is a step's hand-back, no words of his: the Done
    on the browser view (`press`, browsergate.done) or a sign-in's Signed in. -> delivered, sending (typed, its Enter not heard from yet), resolved already,
    stale (the run changed), disconnected (no live worker), held behind a stranger's Trust, or failed."""
    from . import browserview, general, outputs, signin
    text, press = str(text or '').strip(), press and str(request_id).startswith(browserview.TURN_PREFIX)
    if not text and not press and not files: raise ValueError('say something')
    if target and takes_line(store, tid, target):
        got = general.take_line(store, tid, text, files, actor, target=target, **line)
        if line.get('wait', True): return got
        if got.get('held'): return {**got, 'delivered': False, 'state': 'held_stranger', 'why': got['held']}
        return {**got, 'delivered': bool(got.get('answered')), 'state': 'delivered' if got.get('answered') else SENDING}       # ...there once it is taken (line_over)
    evs = events(store, tid)
    if target:
        reqs = [_public_request(e) for e in asked_as(store, tid, target)]
        req = next((r for r in reqs if r['target'] == target), None)
        files = outputs.take_in(tid, files) if files else None
    else:
        if not press and not signin.said_done(request_id, text): return dict(UNNAMED)
        # ...answered is of THIS asking: its id is its words', and the same question asked again tomorrow was refused as answered yesterday
        last = next((e for e in reversed(evs) if e['RequestId'] == request_id and e['Kind'] in (*REQUESTS, 'answered')), None)
        req = _public_request(last) if last and last['Kind'] in REQUESTS else None
        reqs = [req]
    if (held := _stranger_held(store, tid, [(req or {}).get('request_id') or request_id])): return held
    return _to(store, tid, req, reqs, text, actor, owner, press, target, files, line.get('line_id')) if req else dict(TAKEN)


def _to(store, tid: int, req: dict, reqs: list, text: str, actor: str, owner: str = None, press: bool = False, target: str = None, files=None, line_id: str = None, after=None) -> dict:
    "Words for the request `req` (with `reqs`, its group) to the run that asked it - never silently to whatever worker has the task now (PW-139)."
    from . import browsergate, browserview, signin
    sess, raw, text = _live(tid), text, ' '.join(str(text or '').split())
    # THE STEP'S OWN HAND-BACK - the view's Done, a sign-in's Signed in - closes it and Taskuary tells the agent: the one that asked, or none
    # running (it is started on it: walk 11, a sign-in whose CLI died under its held call answered "no live worker"). A different run on the
    # task is never handed it: stale, below
    if (press or signin.said_done(req['request_id'], text)) and (not sess or str(sess.sid) == str(req['sid'])):
        if not press: return signin.signed_in(store, tid, req['request_id'])
        return {'delivered': True, 'state': 'delivered'} if browsergate.done(store, tid, req['request_id']) else dict(TAKEN)
    text = text or ('' if files else browserview.TURN_DONE)
    if not sess:
        store.add_comment(tid, actor, 'human', f'Answer to "{req["text"][:160]}": {_whole(owner or text, files)} - could not be delivered: no live worker on this task. Open the workspace to continue.')
        return {'delivered': False, 'state': 'disconnected', 'why': 'no live worker on this task'}
    if str(sess.sid) != str(req['sid']):
        store.add_comment(tid, actor, 'human', f'Answer to "{req["text"][:160]}": {_whole(owner or text, files)} - not delivered: the run that asked ({req["sid"]}) is gone and a different worker has the task.')
        return {'delivered': False, 'state': 'stale', 'why': 'the run that asked is no longer the one on the task'}
    from . import general, terminal as term
    # ...a chat and a session over ACP draw what they are prompted with themselves
    line = (target, owner or raw, files, line_id or general.new_line_id()) if target and not ours(actor) and not hasattr(sess, 'send_prompt') and not term.is_acp(sess) else None
    # ...and Taskuary's note is never split over a group of questions as if it answered each: it is told once, to the one that is showing
    if len(reqs) > 1 and req['kind'] != 'approval_needed' and not ours(actor): return _group(store, tid, sess, reqs, split_answers(raw, reqs), actor, target, files, line, after)      # ...by its lines: squeezed into one, the second number was the first's words
    return _one(store, tid, sess, req, text, actor, owner, target, files, after, line)


def _one(store, tid: int, sess, req: dict, text: str, actor: str, owner: str = None, target: str = None, files=None, after=None, line=None) -> dict:
    "Words for one request, as the keystroke or the prompt its session takes."
    from . import general, terminal as term
    # A CHOOSER IS ANSWERED BY ITS NUMBER. A request read off the screen belongs to a list the pane
    # is standing on, where the option's own words are not an answer at all - they would land in
    # whatever "type something" field the list offers last. The owner's words stay the owner's words
    # everywhere they are READ (the comment below, the audit); only the keystroke changes.
    # a codex question asked in WORDS is answered through its own queue - a chooser or an approval is still a keystroke
    words = req['kind'] == 'input_needed' and req.get('source') != 'screen' and (not req.get('choices') or _cli(sess) == 'codex')
    # ...and so is a HOOK's chooser once its hold ran out and Claude drew the form (B12, the owner, 2026-10-11): its label
    # typed + Enter submitted whichever option was highlighted, and the log said "delivered". An approval reports no
    # options, so they are read off the pane; where none can be read the words go as they always did. Only a terminal stands on a
    # chooser: a chat and a session over ACP take words as their next prompt, whatever was asked
    opts = None if hasattr(sess, 'send_prompt') or term.is_acp(sess) or words else (
        req.get('choices') or (_on_screen(sess) if req['kind'] == 'approval_needed' else None))
    # WORDS THAT NAME NONE OF ITS OPTIONS ARE HIS NEXT LINE (the owner, 2026-11-11: "just ask"): they were refused with "not_a_choice: coding is
    # waiting on a pick - say one of ...", kept, and every line after them piled up behind a chooser nothing would ever answer. The chooser
    # is put down with its own Esc - never Enter, which submits whatever is highlighted (B12) - and the words are typed as any line is
    pick = pick_of(opts, text) if opts else None
    # ...read of his words alone, before any file is named under them; a keystroke carries no file, and says so
    if files and (pick or req['kind'] == 'approval_needed'): return dict(PICK_ONLY)
    send = str(pick) if pick else general.with_files(text, files)
    said = _whole(owner or text, files)           # the record reads what the owner said, not the Assistant's version
    def how(done):
        if opts and not pick: sess.write('\x1b'); time.sleep(PUT_DOWN)
        # ...a chat is handed the owner's own words, with what the Assistant added to them folded as Taskuary's (general.say_relayed)
        if hasattr(sess, 'send_prompt'):
            if ours(actor): return _brief(sess, send, done)
            general.say_relayed(sess, owner or send, send) if owner else sess.send_prompt(send)
            done(True)
        elif words and term.queue_codex(sess, send):
            if ours(actor):
                from . import sessionrecord
                sessionrecord.keep_seed(tid, send)          # its `you` step in the record reads as Taskuary's brief (mark_briefs)
            done(True)
        elif term.type_into(sess, send, done=done, pick=bool(pick), **_as(actor)) is False: raise RuntimeError('its session has ended')
    return _put(store, tid, sess, [req], {req['request_id']: said}, how, actor, target, turn=bool(target) and not opts, one=True, after=after, line=line)


def _cli(sess) -> str:
    from . import terminal as term
    return getattr(sess, 'cli', '') or term.cli_of(getattr(sess, 'argv', None))


def _on_screen(sess) -> list:
    """The options of the chooser the pane is standing on - [] when it is not offering one (or cannot be read)."""
    from . import terminal as term
    try: return (term.screen_question(sess) or {}).get('choices') or []
    except Exception: return []


def pick_of(choices: list, text: str) -> int | None:
    """The option the owner's words NAME, 1-based: its number, its whole label, or the label's lead before its first comma
    or bracket ("No" for "No, and tell Claude what to do differently (esc)") - the lowest such option. The words are matched
    against the agent's OWN options, never read for intent: "no, don't delete that" names none of them and gets None."""
    said = ' '.join(str(text or '').split()).strip().rstrip('.!').lower()
    cs = [' '.join(str(c).split()).lower() for c in choices or []]
    if said.isdigit() and 1 <= int(said) <= len(cs): return int(said)
    lead = lambda c: re.split(r'[,(]', c, 1)[0].strip()
    return next((i for i, c in enumerate(cs, 1) if c == said), None) or next((i for i, c in enumerate(cs, 1) if said and lead(c) == said), None)


def delivery_path(sess) -> str | None:
    """The integration's own reply road (PW-140): an API session takes a prompt, a pty is typed into;
    None means there is nothing to deliver to - open the workspace."""
    if not sess or not getattr(sess, 'alive', False): return None
    return 'api' if hasattr(sess, 'send_prompt') else 'pty'


def answer_open(store, tid: int, text: str, actor: str = 'owner', owner: str = None, after=None) -> dict:
    """An ordinary line, or a note, handed over while the agent asks (waitroom._deliver): it answers the newest open request of the run that has the task, an
    approval first (PW-138). No open request from a live run is `no_request`: the caller's waiting room takes the words."""
    sess = _live(tid); req = asking_of(store, sess) if sess else None
    if not req: return dict(NO_REQUEST)
    if (held := _stranger_held(store, tid, [req['request_id']])): return held
    return {**_to(store, tid, req, question_group(store, sess), text, actor, owner, after=after), 'path': delivery_path(sess), 'request_id': req['request_id']}
NO_REQUEST = {'delivered': False, 'state': 'no_request', 'why': 'no open request from a live run'}


def waiting_of(store, t):
    """Is this session waiting on the owner, by ITS OWN WORD? True when a request of its is open, False
    while it says it is working; None when its word is SILENT on the question, so the caller falls back
    to the screen (PW-228).

    Silence is not a no. A response that merely ended (`turn_end`) says the run stopped talking and
    nothing about who the ball is with - and reading that as "definitely not waiting" locked every
    surface into `working` for as long as a finished pane stayed open (the wall, 2026-09-10). Only a
    run with work in flight - a prompt submitted, an answer delivered - denies the hand raise.
    """
    tid, sid = getattr(t, 'task_id', None), str(getattr(t, 'sid', '') or '')
    if not tid or not sid: return None
    evs = events(store, tid, sid)
    if not evs: return None
    if open_requests(evs): return True
    return False if evs[-1]['Kind'] in ('working', 'answered') or background_jobs(evs[-1]) else None


def asking_of(store, t):
    """The newest open request of this session - what to show and what an answer is bound to - or None."""
    tid, sid = getattr(t, 'task_id', None), str(getattr(t, 'sid', '') or '')
    if not tid or not sid: return None
    evs = events(store, tid, sid)
    open_ = open_requests(evs)
    if not open_: return None
    approvals = [e for e in open_ if e['Kind'] == 'approval_needed']
    return _public_request(approvals[-1]) if approvals else shown_ask([_public_request(e) for e in open_])


def shown_ask(reqs: list) -> dict | None:
    """The ask to SHOW of these open requests (public, oldest first): the newest one - or, when that turn asked several, its FIRST question
    with "(+N more)" and every one in `questions`. The rail and the chip held only the last of four, and "where from?" was hidden behind
    "any airline?" (agent-flow audit, 2026-11-07). What an answer binds to is the whole set either way (answer_open, question_group)."""
    if not reqs: return None
    g = group_of(reqs[-1]['request_id'])
    grp = [r for r in reqs if g and group_of(r['request_id']) == g] or reqs[-1:]
    one = grp[0]
    return one if len(grp) < 2 else {**one, 'text': f"{one['text']} (+{len(grp) - 1} more)", 'questions': [r['text'] for r in grp]}


def request_line(agent: str, req: dict) -> str:
    """One sentence for a raised hand, from the request itself."""
    return says(sub_state(req=req), agent, req.get('text'))
