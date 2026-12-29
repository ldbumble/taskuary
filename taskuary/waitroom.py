"""The waiting room: what the owner thinks of WHILE an agent is working, held until it stops.

Ideas arrive mid-run - "also handle the null case", "rename that flag", "check the other repo" -
and both ways of giving them to a coding agent were bad: interrupt it (an agent mid-edit loses
its thread; "LLMs Get Lost in Multi-Turn Conversation" puts the turn-splitting tax at ~-39%,
almost all of it unreliability), or hold them in your head and retype them when it finally
stops. So they queue HERE, on the task, and are typed into the session as ONE batch at the next
boundary: the agent parked at its prompt (terminal silent for IDLE_WAITING seconds - the same
fact the Board reads as "waiting on you"). When it parked because it ASKED something, the words the
owner writes next are its ANSWER and go in at once, plainly: waiting behind the question meant
they never arrived, and the agent sat on a question the owner had already answered on screen.

A session that has ENDED with notes still waiting (headless run finished, TUI closed) reopens
one on the same task with the notes as the ask - same task, fresh agent, never a chained session.
Affinity's cousin: dispatchq queues TASKS behind an agent; the waiting room queues WORDS for one.
"""
import re, threading, time
from loguru import logger
from .store import task_ref

WATCH_EVERY = 10          # seconds between looks - delivery lands within IDLE_WAITING + this of the agent parking
MAX_BATCH = 6000          # how much of Taskuary's own notes one hand-over carries (together); the owner's words are never cut to it


# A NOTE THE ASSISTANT PASSED ON keeps the owner's own words and what the Assistant added, apart (general.relayed): one row, so the drip
# never splits them across two stops
SEP = '\x1f'
TEAMMATE = 'teammate'           # CreatedBy of a teammate's line from a bound chat: never the owner's, never an answer
def parts(note) -> tuple:
    "(the owner's words, what the Assistant added - '' when nothing)"
    o, _, extra = str(note or '').partition(SEP)
    return o.strip(), extra.strip()
def said(note) -> str:
    "A note as one line for the agent: the owner's words, then what the Assistant added."
    o, extra = parts(note)
    return f'{o} ({extra})' if extra else o


def files_of(x: dict) -> list:
    "What the owner attached to a waiting note - its Files field (store.files_of), or the files of his kept line it stands for (_lines)."
    from .store import files_of as kept
    return list(x.get('files') or kept(x))
def told(x: dict, words: str = None) -> str:
    "A note as a prompt carries it: its words, then the block naming his files (general.with_files) - built here, from the field."
    from .general import with_files
    return with_files(said(x.get('Note')) if words is None else words, files_of(x))


def _by(x: dict) -> str:
    "Who wrote a waiting note: its writer as kept - one with none kept is Taskuary's, never the owner's (his own lines always name him)."
    return x.get('CreatedBy') or 'router'


def batch(notes: list, after_restart: bool = False, remaining: int = 0, waited: bool = True) -> str:
    """The notes as one typed message. Flattened to one line: in a TUI a newline is Enter.
    `remaining` = notes still waiting behind these (the drip): the agent is told the next one
    comes when it stops again, so it does not go looking for it.
    `waited=False`: handed over the moment they were written, to an agent at rest - nothing was queued behind its work (_deliver)."""
    n = len(notes)
    # ...a message relayed from someone else (terminal.say_to_task, CreatedBy 'router') is not the owner's note: it names its own sender
    # ...and a teammate's words on a bound chat (agentchannels.py) are never "the owner's" - each one names its writer and its guard
    by = {_by(x) for x in notes}
    who = 'Taskuary' if 'router' in by else ('a teammate' if by == {TEAMMATE} else 'the owner and a teammate') if TEAMMATE in by else 'the owner'
    head = (f'{who[0].upper() + who[1:]} left {n} note{"s" if n > 1 else ""} for you{" after the last session ended" if after_restart else ""}. '
            'Oldest first:' if after_restart or not waited else
            f'While you were working, {who} queued {n} note{"s" if n > 1 else ""} for you, oldest first:')
    tail = (f' ({remaining} more note{"s" if remaining > 1 else ""} wait{"" if remaining > 1 else "s"} behind this one - the next comes when your turn ends.)' if remaining else '')
    # ...the closing paragraph Taskuary's own notes share, word for word, is said once after them, not once each: thirty messages that came in
    # together each carried the same instructions, and the agent answered each with the same sentence (the recorded flood, 2026-11-11)
    ends = [n.rpartition('\n\n')[2] if '\n\n' in n else '' for n in (str(x.get('Note') or '') for x in notes if x.get('CreatedBy') == 'router')]
    once = ends[0] if len(ends) > 1 and ends[0] and len(set(ends)) == 1 else ''
    cut = lambda x: str(x.get('Note') or '')[:-len(once)] if once and x.get('CreatedBy') == 'router' else x.get('Note')
    each = ' '.join(f'({i}) {told(x, said(cut(x)))}' for i, x in enumerate(notes, 1))
    return ' '.join((head + ' ' + each + (f' FOR EACH MESSAGE ABOVE: {once}' if once else '') + tail).split())
def together(lines: list, waiting: list) -> list:
    """What one hand-over takes of the waiting room, behind the owner's typed `lines`. WHAT TASKUARY ITSELF TELLS THE AGENT GOES IN TOGETHER
    (the owner, 2026-11-11: a flood is one hand-over): each message that came in and each press, as many as one message holds whole
    (MAX_BATCH - what does not fit waits for the next stop, never cut) - dripped one per stop, a flood of thirty was thirty turns. The owner's
    own queued notes keep their drip: the one at the head of the line, alone, and none behind lines he typed."""
    if waiting and waiting[0].get('CreatedBy') != 'router' and not lines: return waiting[:1]
    fit = []
    for x in (x for x in waiting if x.get('CreatedBy') == 'router'):
        if (lines or fit) and len(batch([*lines, *fit, x], remaining=9)) >= MAX_BATCH: break
        fit.append(x)
    return fit


# A GENERAL AGENT'S CHAT SAYS WHO SAID WHAT (the overnight run, 2026-11-03): the batch typed into its conversation was filed whole as the
# owner's, so YOU read "While you were working, the owner queued 1 note for you. Take them in order..." - Taskuary's words in the owner's
# bubble. Taskuary's part is its brief (the grey line), each note its writer's own words, and the agent's turn is the batch, as it was
# ...and the head round them ("Taskuary left 1 note for you. Take them in order:") is the AGENT'S, typed with the notes - filed, it drew on the
# owner's screen as an event line where the card he had just approved had stood (the overnight audit, 2026-11-10). What the Assistant added
# to his note is the one part of Taskuary's that the record keeps
def to_general(store, tid, session, notes: list, after_restart: bool = False, remaining: int = 0, waited: bool = True, steer: bool = False) -> bool:
    "`steer`: into the turn at work where it can take them now (GeneralSession.steer), else the next turn - True when they went in now."
    from . import general
    if (extra := ' '.join(f'{general.RELAY} ({i}) {e}' for i, x in enumerate(notes, 1) if (e := parts(x.get('Note'))[1]))):
        store.add_comment(tid, general.BRIEF_ACTOR, general.USER_TYPE, extra)
    for x in notes:
        store.add_comment(tid, 'owner' if _by(x) not in ('router', TEAMMATE) else general.BRIEF_ACTOR, general.USER_TYPE,
                          parts(x.get('Note'))[0], files=files_of(x))
    if steer and session.steer(batch(notes, after_restart, remaining, waited=waited)): return True
    threading.Thread(target=general.told_live, args=(store, tid, session, batch(notes, after_restart, remaining, waited=waited)), kwargs={'kept': True, 'brief': True},
                     daemon=True).start()
    return False


def drip(store) -> bool:
    """One note per stop (the default) or everything queued at once. Twenty prompts pasted as a
    funnel want a drip: each lands as its own turn, with the agent's full attention, in order."""
    return store.get_setting('waitroom_drip', '1') == '1'


_ITEM = re.compile(r'^\s*(?:[-*•]|\d+[.)])\s*')

def split_many(text: str) -> list:
    """A pasted list into notes: one per line, bullets and numbering stripped, blanks dropped. A
    line that is only a continuation (starts with whitespace and the previous exists) joins it."""
    out = []
    for raw in (text or '').splitlines():
        if not raw.strip(): continue
        if raw[:1].isspace() and out and not _ITEM.match(raw): out[-1] = f'{out[-1]} {raw.strip()}'; continue
        out.append(_ITEM.sub('', raw).strip())
    return [o for o in out if o]


def add_many(store, tid: int, text: str, actor: str) -> dict:
    """A whole funnel at once: every line becomes its own note, in order; delivery decides the pace."""
    items, actor = split_many(text), _speaker(actor)
    if not items: raise ValueError('nothing to queue')
    if not store.get_task(tid): raise ValueError(f'no task {tid}')
    # TellAgent keeps the whole list for retry if saving fails.
    with store.one_write():
        for it in items: store.add_waiting(tid, it, actor)
        store.audit('task', tid, 'waitroom_add_many', actor, detail={'n': len(items)})
    return {'queued': len(items), **_deliver_saved(store, tid)}


def state(store, tid: int) -> tuple:
    """('working'|'asking'|'parked'|'no_session', live Term or None) - where the agent on this
    task stands right now: the run's own word first (an open request), then its latched phase."""
    from . import terminal as term, workerstate as ws
    t = ws._live(tid)
    if t is None:
        return ('working', None) if any(r.get('TaskId') == tid for r in store.running_runs()) else ('no_session', None)
    if term.typing_into(t): return 'working', t         # its last delivery is still going in: nothing is typed over it, a held ask's answer included
    parked = t.waiting() if hasattr(t, 'waiting') else term.waiting_of(t)
    if not parked: return 'working', t
    try: req = ws.asking_of(store, t)
    except Exception: req = None
    # A STALL IS NOT A QUESTION (A13, the owner, 2026-09-25): a rate limit or an API error left the CLI at its prompt
    # with a `stalled` request open, and a note was typed into it as if it had been asked - and marked the stall
    # answered. Nothing can be answered through a rate limit; the note waits until the limit lifts.
    if (req or {}).get('kind') == 'stalled': return 'working', t
    # ASKING = the run's own word (a hook's question, an ask_owner), never its screen read for one. Parked without it is parked: the note is typed.
    return ('asking' if req else 'parked'), t


SPEAKERS = ('owner', 'router', TEAMMATE)
def _speaker(actor: str) -> str:
    "WHO WROTE A NOTE IS SAID BY ITS WRITER, never assumed (2026-11-19): a default of the owner sent Taskuary's own batch notes as his words."
    if actor not in SPEAKERS: raise ValueError(f"a waiting-room note is the owner's, Taskuary's (router) or a teammate's - not {actor!r}")
    return actor


def add(store, tid: int, note: str, actor: str, owner: str = None, files=None, forward: str = None) -> dict:
    """Queue one note on a task. An agent already parked gets it at once; otherwise it waits. `files`: what was attached to it, kept beside
    its words (store.files_json) and named to the agent only as it is told them (told). `forward`: '' for words sent from another chat, as a line's."""
    note, actor = (note or '').strip(), _speaker(actor)
    if not note and not files: raise ValueError('empty note')
    from .general import relayed
    if (extra := relayed(owner, note)): note = f"{' '.join(str(owner).split())}{SEP}{extra}"     # the owner's words kept as typed
    if not store.get_task(tid): raise ValueError(f'no task {tid}')
    wid = store.add_waiting(tid, note, actor, files=files, forward=forward)
    store.audit('task', tid, 'waitroom_add', actor, detail={'wid': wid, 'chars': len(note)})
    return {'wid': wid, **_deliver_saved(store, tid, new=wid)}


def _deliver_saved(store, tid: int, new: int = None) -> dict:
    # The note is QUEUED the moment it is written; handing it over may not be possible right now
    # (no CLI on this machine, no provider, every slot taken). That is not a failure of the note -
    # it used to come back as a 422 with the note already in the room (2026-09-03).
    try: return deliver(store, tid, new=new)
    except Exception as e:
        logger.warning(f'waitroom: {task_ref(tid)} saved the queue but could not hand it over - {e}')
        return {'delivered': 0, 'state': 'held', 'why': str(e)[:200]}


HELD_STRANGER = ("Notes are waiting: someone you have not vouched for wrote on this task since its agent started with full tools, so nothing "
                 "is typed into it. Continue picks the work up under the reviewer, or Trust them.")


def full_on_stranger(store, tid: int, t) -> bool:
    """Whether the live session `t` runs full while the task now runs as a stranger's (origin.stranger)."""
    from . import origin
    try: return getattr(t, 'mode', 'full') != 'auto' and origin.stranger(store, tid)
    except Exception: return True


_DELIVERING, _DLOCK = {}, threading.Lock()
HELD = {'full', 'closed', 'no_provider', 'held_stranger', 'held_teammate'}      # nothing will take the notes now (_deliver)


def back(store, tid: int, since: str) -> None:
    "The notes a session opened at `since` was carrying wait again: it never came up (acpcoding._not_started). Behind the hand-over itself, which marks them as the start is made."
    with _DLOCK: lk = _DELIVERING.setdefault(tid, threading.RLock())
    with lk: store._exec("UPDATE waitroom SET DeliveredAt=NULL, How=NULL WHERE TaskId=? AND How='seeded' AND DeliveredAt>=?", (int(tid), since))


def deliver(store, tid: int, new: int = None, pressed: bool = False, queued: bool = False) -> dict:
    """Hand this task's waiting notes over IF the agent has stopped. {'delivered': n, 'state': ...}
    - 'held' states are the ones where nothing moved: working, asking, closed, full, owner_typing.
    `new`: the note written this moment (add) - handed to an agent at rest, it did not wait. `pressed`: his Send now - his press says he is
    done typing, so no half-typed draft holds it."""
    # ONE NOTE, ONE HANDOVER (2026-11-09): the owner's POST steered a line in, and before it marked the line handed over (a slow store:
    # 4 s) the turn ended and the clock's deliver read it as still waiting - the chat drew it twice. A task's deliveries take turns.
    with _DLOCK: lk = _DELIVERING.setdefault(tid, threading.RLock())
    with lk: out = _deliver(store, tid, new, pressed, queued)
    # ...held where nothing will take them now: kept by the box, and never "working" over nothing (turnend.starting)
    if out.get('state') in HELD and not out.get('delivered'):
        from . import general
        general.answered(tid, every=True, store=store)
    return out


def _lines(store, tid: int) -> list:
    """THE OWNER'S LINES KEPT FOR A CODING AGENT (general.take_line), as notes - all of them one turn, as a chat's turn takes them (send_prompt),
    each naming its kept row (`line`) and the name the page sent it under (`name`, general.wait_line). A chat's own turn takes its lines
    itself (say_line): none here for one."""
    from . import general
    if general.handles(store.get_task(tid) or {}): return []
    return [{'WId': None, 'line': w['id'], **({'name': w['line']} if w.get('line') else {}), 'CreatedBy': 'owner', 'CreatedAt': w['at'],
             'Note': w['text'], 'files': w['files'], 'run': w.get('run'), 'forward': w.get('forward')}
            for w in general.waiting_lines(store, tid)]


def _handed(store, tid: int, notes: list, how: str, takes: bool = False, into: bool = False):
    """The notes handed over: the waiting room's marked, and the owner's kept lines taken as his lines of the conversation (store.take_lines) -
    the record of what he typed - once the session holds them, never before (chatlog.beside reads them in that order). `takes`: the
    session takes his lines itself as its turn begins (acpcoding._begins) - that is the hand-over, written once, there. `into`: steered into
    the turn at work, which goes on - what came in is heard there, and no turn begins (his live task, 2026-12-02: a note of his own reply,
    steered in, set the running turn done and stood a new one "starting" that nothing ran)."""
    from . import general
    store.deliver_waiting([x['WId'] for x in notes if x.get('WId') is not None], how)
    if takes: return
    # ...and what Taskuary's own note told it of (a message that came in, a press) is heard with that note - one hand-over (conversation.hear)
    ids, told = {x['line'] for x in notes if x.get('line')}, any(_by(x) == 'router' for x in notes)
    if ids or told: general.take_kept(store, tid, ids, **({'standing': True} if told and into else {'turn': True} if told else {}))
    # ...typed into a PANE, its own phase says it works from here (a chat's turn and an ACP session's say so themselves, at their end): the
    # start in flight for these lines is over - marked before they were taken, it stayed "working" for good (the recorded walk, 2026-11-11)
    from . import terminal as term, workerstate
    t = workerstate._live(tid)
    if t is not None and not term.is_acp(t) and not isinstance(t, general.GeneralSession): general.answered(tid, every=True, store=store)


def _key(x: dict) -> tuple: return ('line', x['line']) if x.get('line') else ('note', x.get('WId'))


def _told(store, tid: int, notes: list, left: int, how: str, into: bool, takes: bool = False) -> None:
    "The live session has `notes`: marked handed over (_handed), and said on the task."
    # ...an ACP session's next turn takes his lines itself as it begins, with all else it hears (`takes`)
    _handed(store, tid, notes, 'typed', takes=takes, into=into)
    _noted(store, tid, notes, left, how, into)
def _noted(store, tid: int, notes: list, left: int, how: str, into: bool) -> None:
    # ...the owner's own lines are his line in the chat and nothing more (a press is one quiet line): no machinery under them
    if not all(x.get('line') for x in notes):
        store.add_comment(tid, 'router', 'agent', f'{len(notes)} waiting-room note(s) {how} the live session'
                          + (' while the agent worked.' if into else ' once the agent stopped.')
                          + (f' {left} still waiting for its next stop.' if left else ''))
    store.audit('task', tid, 'waitroom_deliver', 'router', 'agent', {'n': len(notes), 'how': 'typed', 'left': left})


def _shown(notes: list) -> list:
    "The owner's own words a prompt carries, drawn as his - each with its kept row's id where it has one."
    return [{'text': parts(x.get('Note'))[0], 'files': files_of(x), 'line': x['line'], **({'name': x['name']} if x.get('name') else {})} if x.get('line') else parts(x.get('Note'))[0]
            for x in notes if _by(x) not in ('router', TEAMMATE)]


def _deliver(store, tid: int, new: int = None, pressed: bool = False, queued: bool = False, held=frozenset()) -> dict:
    "`held`: the notes an approval keeps where they are (under), the rest go on without them."
    from . import peers, presswait, terminal as term
    from .ingest import has_room
    # ...what a live session was handed and no turn of it has taken yet is still waiting, and never handed to it twice (`taken`)
    taking = getattr(next((x for x in list(term.SESSIONS.values()) if x.task_id == tid and x.alive), None), 'taking', None) or ()
    lines, waiting = ([x for x in xs if _key(x) not in taking and x.get('WId') not in held] for xs in (_lines(store, tid), store.waiting_notes(tid)))
    pending = lines + waiting
    if not pending: return {'delivered': 0, 'state': state(store, tid)[0]}
    from . import origin
    # ...AN UNTRUSTED SENDER'S TASK HANDS NOTHING OVER (origin.hold): it all waits, said in the chat with its Trust action - but on his own task
    # a stranger only joined (origin.his_own) his own words go on, and only what the stranger's mail brought waits for Trust
    if (h := origin.hold(store, tid)):
        # ...his own notes and Taskuary's (a press told back - the Codex walk, 2026-11-19: Push's hand-back sat behind a joined notice)
        mine = [x for x in waiting if _by(x) in ('owner', 'router')]
        if not (lines or mine) or not origin.his_own(store, tid): return {'delivered': 0, 'state': 'held_stranger', 'why': h['line'], 'left': len(pending)}
        waiting = mine; pending = lines + mine
    st, t = state(store, tid)
    # ...WORDS PICKED FOR ONE RUN ARE THAT RUN'S (devphone.tell): another on the task by now, whenever it came, and they go to nobody - his to send again
    from . import acpcoding, workerstate
    if lost := [x for x in lines if x['run'] is not None and x['run'] not in ([t.sid] if t else ['', getattr(acpcoding.IDLED.get(tid), 'sid', '')])]:
        _unsent(store, tid, [x['name'] for x in lost], ANOTHER)
        return _deliver(store, tid, new, pressed, queued, held)
    # ...WHAT IT ASKS IS READ ONCE, off the run his words were just seen to be for, and both go with them to the end
    req = workerstate.asking_of(store, t) if st == 'asking' else None
    # the drip: one note per stop, the rest keep their place in line - the owner's typed lines all at once, as one turn
    notes = lines + (together(lines, waiting) if drip(store) else waiting)
    left = len(pending) - len(notes)
    # MID-TURN, INTO THE TURN (the owner, 2026-11-06): an ACP coding session whose adapter steers (acpcoding.steerable) takes the words now,
    # into the turn at work, rather than at its end - the parked road below, under every one of its holds
    # ...and a chat's general agent on a CLI that takes them mid-turn (GeneralSession.can_steer, 2026-11-17): held to the turn's end, it finished
    # on old facts and then did the whole job again
    # ...his own words only, by whatever door they came (the owner, 2026-12-09: "it picks it up when it has a minute" - at its next step, never
    # a cancel): Taskuary's notes - a press, a message that came in - wait for the turn's end (the audit's parity, 2026-11-17: a Send pressed
    # mid-turn was steered in, and that chat's turn read at work on through its own answer). Never under a call held at a card: claude's adapter
    # breaks that call off to take the words in, and his press then found nobody waiting
    steer = st == 'working' and t is not None and (term.is_acp(t) or all(_by(x) == 'owner' for x in notes)) and \
        bool(getattr(t, 'steerable' if term.is_acp(t) else 'can_steer', lambda: False)()) and not presswait.holding(at=(store, tid))
    # "WHILE YOU WERE WORKING" ONLY WHEN IT WAS (agent walk 2, 2026-11-10): a line typed to an agent at rest reached it as "While you were
    # working, the owner queued 1 note for you ... after finishing the step you are on". Only a note that waited behind a turn says so
    waited = steer or any(x['WId'] not in (new, None) for x in notes)
    # A STRANGER'S WORDS NEVER REACH FULL TOOLS UNASKED (the Advisor design rev 2): a session started full on a task a stranger has written on
    # since - a batch's outside contributor among them - gets nothing typed in; the owner's Continue picks it up under the reviewer
    if (st in ('asking', 'parked') or steer) and full_on_stranger(store, tid, t):
        why = HELD_STRANGER
        last = next((c for c in reversed(store.list_comments(tid)) if c.get('Actor') == 'router'), None)
        if (last or {}).get('Body') != why: store.add_comment(tid, 'router', 'agent', why)
        return {'delivered': 0, 'state': 'held_stranger', 'why': why, 'left': len(pending)}
    # NEVER INTO THE OWNER'S HALF-TYPED WORDS (2026-11-02): the owner typed in the box while the agent worked, it stopped, and the note
    # went in mid-sentence - one garbled prompt, their words split around it. It keeps its place; the next tick looks again.
    if (st in ('asking', 'parked') or steer) and not pressed and term.owner_drafting(t):
        return {'delivered': 0, 'state': 'owner_typing', 'left': len(pending)}
    # A TEAMMATE NEVER ANSWERS WHAT THE AGENT ASKED THE OWNER (agentchannels.py): their line waits for its next plain stop, and the owner's
    # own answer - the card, the box, their reply on the channel - is what lets the question go
    if st == 'asking' and any((x.get('CreatedBy') or '') == TEAMMATE for x in notes):
        return {'delivered': 0, 'state': 'held_teammate', 'left': len(pending)}
    # ...A STEP HANDED TO HIM ON THE PAGE IS ANSWERED BY HIS PRESS ALONE (workerstate.page_step): Taskuary's notes go in as the next turn
    if st == 'asking' and not any(_by(x) == 'owner' for x in notes) and workerstate.page_step(req): st = 'parked'
    # ...a coding agent over ACP is answered as a chat is: by its next turn, his words drawn as his and the turn at work from them - typed as a
    # bare answer, his line was nobody's and the chat read "working" for the rest of the run (the audit, 2026-11-10)
    # ...HIS WORDS FOR ONE NAMED QUESTION ANSWERED IT AS THEY WERE KEPT (workerstate.claim): what else it asks is not answered with them here
    # ...and wait where a chooser stands on its screen: typed there, they were its pick
    if st == 'asking' and lines and workerstate.answered_one(workerstate.events(store, tid), [x.get('name') for x in lines]):
        if not term.is_acp(t) and not (req and req['kind'] == 'input_needed' and req['source'] != 'screen' and not req['choices']): return {'delivered': 0, 'state': 'asking', 'left': len(pending)}
        st = 'parked'
    # ...WORDS SENT FROM ANOTHER CHAT ANSWER NO APPROVAL (answer_open): they wait for its card, and what he typed here goes on without them
    sent = [x for x in notes if x.get('forward', x.get('Forward')) is not None]; forwarded = bool(sent)
    def under():
        keep = {x['WId'] for x in sent if x['WId'] is not None}
        if len(_lines(store, tid)) < len(lines) or keep and len(pending) > len(keep): return _deliver(store, tid, new, pressed, queued, held | keep)
        return {'delivered': 0, 'state': 'asking', 'left': len(pending)}
    if st == 'asking' and term.is_acp(t):
        who = 'owner' if any(_by(x) == 'owner' for x in notes) else 'router'
        if workerstate.answer_open(store, tid, t, req, parts(notes[0]['Note'])[0], who, forwarded=forwarded)['state'] == 'by_card': return under()
        st = 'parked'
    if st == 'asking':
        # An agent parked on a QUESTION is asking the OWNER, so the words they write next are the
        # ANSWER to it: bound to its open request where the worker reported one, typed in plainly
        # where it did not. They used to queue behind the question and never arrive at all - the card
        # said "Told the agent" over a session still parked on its own words (2026-09-07 live check).
        from . import workerstate as ws
        # ...BY ITS SPEAKER, never one batch under the first note's (the one-log spec, 1c): his words answer what was asked of him, alone;
        # Taskuary's keep their place for the next plain stop, where they go as its brief
        if (his := [x for x in notes if _by(x) == 'owner']) and len(his) < len(notes): left += len(notes) - len(his); notes = his
        own, extra = parts(notes[0]['Note']) if len(notes) == 1 else ('', '')
        text = told(notes[0], extra or own) if len(notes) == 1 else batch(notes, remaining=left)
        who = _by(notes[0])
        # ...a failure is kept with the question (workerstate._put); a line of his says it under it too
        mine = [x['name'] for x in notes if x.get('name')]
        out = ws.answer_open(store, tid, t, req, text, who, owner=own if extra else None, after=lambda ok, why='': ok or _unsent(store, tid, mine, why), forwarded=forwarded)
        if out['state'] == 'by_card': return under()
        # ...that run ended meanwhile: a note keeps its place, a line of his is his to send again
        if (gone := out['state'] == 'disconnected') and not mine: return {'delivered': 0, 'state': 'no_session', 'left': len(pending)}
        failed = gone or out['state'] == 'failed'
        if not out.get('delivered') and not failed:
            term.type_into(t, text, done=lambda ok: ok or _lost(store, tid, notes), **ws._as(who))
            store.add_comment(tid, who, 'human', f'Answered the agent: {text[:500]}')
        _handed(store, tid, notes, 'answered')
        if failed: _unsent(store, tid, mine, out['why']); return {'delivered': 0, 'state': 'failed', 'why': out['why'], 'left': left}
        store.audit('task', tid, 'waitroom_deliver', 'router', 'agent', {'n': len(notes), 'how': 'answered', 'left': left})
        return {'delivered': len(notes), 'state': 'answered', 'left': left}
    if st == 'parked' or steer:
        from . import general
        if isinstance(t, general.GeneralSession): steer = to_general(store, tid, t, notes, remaining=left, waited=waited, steer=steer); how = 'typed into'
        # ...an ACP coding session (acpcoding.py) takes it as its next prompt, the batch as Taskuary's brief and each of the owner's own notes
        # drawn as theirs in the coding chat - never "While you were working, the owner queued..." in the owner's bubble (to_general's rule)
        elif term.is_acp(t):
            # ...INTO THE TURN OR AS THE NEXT ONE IS THE SESSION'S OWN WORD (prompt steers whenever a turn is on): read off the task's state
            # alone, a line that prompt steered was left for "the turn that begins" to take, and the next look handed it over again
            steer = bool(getattr(t, 'steerable', lambda: False)())
            # ...AND HANDED OVER ONLY AS ITS AGENT TAKES IT (`done`): marked as it was sent, a steer its adapter died under was in no turn and no
            # longer waiting - lost. Until then it waits on the task, and a session that ends first leaves it for the next one
            keys = {_key(x) for x in notes}; t.taking |= keys
            def taken(got):
                try: _told(store, tid, notes, left, 'sent into the running turn of' if got == 'injected' else 'sent to', got == 'injected', takes=got != 'injected')
                finally: t.taking -= keys
            if not t.prompt(' '.join(x for x in (peers.take(store, tid), batch(notes, remaining=left, waited=waited)) if x), brief=True, shown=_shown(notes), done=taken):
                t.taking -= keys; return {'delivered': 0, 'state': 'working', 'left': len(pending)}
            return {'delivered': len(notes), 'state': 'steered' if steer else 'parked', 'left': left}
        # ...with what other agents said since its last turn in front, framed as theirs (peers.py) - one turn, not two
        else:
            said_ = ' '.join(x for x in (peers.take(store, tid), batch(notes, remaining=left, waited=waited)) if x)
            # ...Taskuary's own notes alone (an approval's result, a landing) are its brief in the record, never the owner's line: kept as a
            # seed (sessionrecord.mark_briefs); a batch carrying the owner's notes is split there into their lines and Taskuary's head
            if all(_by(x) == 'router' for x in notes):
                from . import sessionrecord
                sessionrecord.keep_seed(tid, said_)
            # ...given once, whatever the typing says of it: what never went in is said, and his to send again
            _handed(store, tid, notes, 'typed'); gone = []
            how = term.tell(t, said_, done=lambda how, why='': how or (gone.append(why), _lost(store, tid, notes, why)))
            if gone: return {'delivered': 0, 'state': 'failed', 'why': gone[0], 'left': left}
            _noted(store, tid, notes, left, how, False); return {'delivered': len(notes), 'state': 'parked', 'left': left}
        _told(store, tid, notes, left, how, bool(steer))
        return {'delivered': len(notes), 'state': 'steered' if steer else 'parked', 'left': left}
    if st == 'no_session':
        task = store.get_task(tid) or {}
        if task.get('Status') not in ('open', 'in_progress', 'waiting'): return {'delivered': 0, 'state': 'closed'}
        if not has_room(store): return {'delivered': 0, 'state': 'full'}
        # ...ONE THAT WAITS ON HIS SETUP IS THE START QUEUE'S TO TRY (general.queue_retry), these notes with it (`queued`) - never this clock's, every
        # tick. A line he typed since tries it now
        from . import general
        if not (queued or lines) and general.waits_on(store.get_dispatch(tid)) is not None: return {'delivered': 0, 'state': 'queued', 'left': len(pending)}
        # ...a coding session that IDLED OUT (acpcoding.idle_out) comes back as the same run on its own conversation, and the notes are its
        # next prompt - to the owner nothing stopped
        from . import acpcoding
        if (woke := acpcoding.wake(store, tid)): return deliver(store, tid) if term.is_acp(woke) else {'delivered': 0, 'state': 'working'}
        # General work reopens in its connector-backed conversation. Coding work still reopens
        # the configured CLI. The waiting room therefore feeds the same underlying session no
        # matter which of its two renderers (assistant or terminal) the owner happens to prefer.
        from . import general
        if general.handles(task):
            if not general.provider_options(store): return {'delivered': 0, 'state': 'no_provider'}
            to_general(store, tid, general.start_session(store, tid, actor='router'), notes, after_restart=True, remaining=left)
            how = 'assistant'
        else: how = reopen_coding(store, tid, notes, batch(notes, after_restart=True, remaining=left, waited=False))
        _handed(store, tid, notes, 'seeded')
        if not all(x.get('line') for x in notes):
            store.add_comment(tid, 'router', 'agent', f'Reopened a session for {len(notes)} waiting-room note(s) - the previous one had ended.'
                              + (f' {left} still waiting for its next stop.' if left else ''))
        store.audit('task', tid, 'waitroom_deliver', 'router', 'agent', {'n': len(notes), 'how': how, 'left': left})
        return {'delivered': len(notes), 'state': 'restarted', 'left': left}
    return {'delivered': 0, 'state': st}


ANOTHER = 'the run you picked it for has ended'
UNSURE = 'Could not confirm. Check the terminal.'
def _unsent(store, tid: int, names: list, why: str) -> None:
    "Lines of his that no agent got: said under each, and in the phone chat one came from."
    from . import remote_assistant, workerstate
    workerstate.not_there(store, tid, names, why); remote_assistant.turn_ended(store, tid, lost={n: why for n in names})
def _lost(store, tid: int, notes: list, why: str = '') -> None:
    "Words the typing says never went in: said under his line, or on the task for a note. Nothing gives them again by itself."
    from . import workerstate as ws
    # ...`why`: Codex never said whether it took them - they may be there, so nothing offers them again
    names = [x['name'] for x in notes if x.get('name')]
    ws.not_there(store, tid, names, why, over=True, err=UNSURE) if why else _unsent(store, tid, names, ws.NEVER)
    if rest := [parts(x['Note'])[0] for x in notes if not x.get('name')]: store.add_comment(tid, 'router', 'agent', f"Not delivered - {why or ws.NEVER}: {'; '.join(rest)}")


def when(o: dict) -> str:
    "When a note has its agent, for every surface that says it."
    return 'it has them now' if o.get('delivered') else f"they did not go in: {o.get('why')}" if o.get('state') == 'failed' else 'they go in when it stops at its prompt'


def reopen_coding(store, tid: int, notes: list, said: str, actor: str = 'router') -> str:
    """A CODING TASK WITH NO SESSION TAKES WHAT WAS SAID TO IT BY ITS OWN CONVERSATION (the owner, 2026-09-30: "it should start as codex if i hit
    continue of course"): reopened by the id its CLI gave it, in its checkout, on the CLI that made it - else, where that cannot open (gone,
    signed out, never named), a fresh session on the CLI that last worked it, told to pick up from the handover and what was sent since. The
    owner's own lines ride its first prompt as his (ACPCoding.carries). One road for a typed line, Continue and a note left for it. -> how."""
    from . import agents as hub_agents, continuity, general, ingest, say, terminal as term
    row, _why = ingest._resumable_coding(store, tid)
    if row and (b := general.picked_cli(store, tid, row)) and b != row.get('Brain'): row, _why = None, f'he handed it to {b}'
    how = 'resumed'
    try:
        if not row: raise ValueError(_why)
        got = term.start_on_task(store, tid, row['Agent'], instruction=said, actor=actor, cwd=row['Cwd'], resume=row['ExtId'], brain=row.get('Brain') or None)
    except (ValueError, RuntimeError, FileNotFoundError) as e:
        last = row or store.last_transcript(tid) or {}
        if row: store.add_comment(tid, 'router', 'agent', f"{last.get('Brain') or row['Agent']} could not reopen its conversation ({say.said(e)}); "
                                  f"starting a fresh {last.get('Brain') or 'agent'} session with the handover instead.")
        sent = continuity.sent_block(store, tid, quote=0, cmd='`taskuary --follow-up --reply "<text>"`')
        got = term.start_on_task(store, tid, last.get('Agent') or hub_agents.coding_role(store), actor=actor, cwd=last.get('Cwd') or None,
                                 instruction='\n\n'.join(x for x in (said, *((continuity.RESUME_PROMPT, sent) if last else ())) if x), brain=general.picked_cli(store, tid, last) or last.get('Brain') or None)
        how = 'seeded'
    t = term.SESSIONS.get((got or {}).get('sid')) or next((x for x in list(term.SESSIONS.values()) if x.task_id == tid and x.alive), None)
    if t is not None and term.is_acp(t): t.carries(_shown(notes))
    return how


def tick(store) -> int:
    """Every task with notes waiting: deliver where its agent has stopped."""
    # The same clock also backs chat hand-raises. It must look at every session, not only tasks
    # with queued notes, and it is separate so note delivery remains deterministic.
    from . import general, handraise
    try: general.idle_sweep()          # a chat or ACP coding agent idle past its period closes quietly (idle_out)
    except Exception as e: logger.warning(f'idle sweep failed: {e}')
    try: handraise.tick(store)
    except Exception as e: logger.warning(f'hand raise tick failed: {e}')
    # ...and a start queued for room: agents that stop at their cards end no turn, so no event says a desk came free - the clock asks
    from . import blackboard
    try: blackboard.freed(store)
    except Exception as e: logger.warning(f'queued starts were not looked at: {e}')
    # ...and a stop a close still owes - its agent's process would not go - is tried again (concierge.stop_owed)
    from . import concierge
    try: concierge.stops_owed(store)
    except Exception as e: logger.warning(f'owed stops were not looked at: {e}')
    n = 0
    from .general import WAITING_TYPE      # ...and the owner's lines kept for a coding agent (_lines): a chat's own turn takes its own
    kept = [r['TaskId'] for r in store._rows('SELECT DISTINCT TaskId FROM comment WHERE ActorType=?', (WAITING_TYPE,))]
    for tid in sorted(set(store.tasks_with_waiting()) | set(kept)):
        # ...a chat's own turn takes its lines itself - and where none is left to (a restart), one begins for them (general.run_kept)
        try: n += hand(store, tid)
        except Exception as e: logger.warning(f'waiting room: {task_ref(tid)}: {e}')
    from . import peers                        # ...and the notes agents left each other, on the same clock (peers.py)
    try: n += peers.tick(store)
    except Exception as e: logger.warning(f'peer notes tick failed: {e}')
    return n


def hand(store, tid: int) -> int:
    "What waits on task `tid` goes in now: a chat's kept lines begin its turn (general.run_kept), else the notes its agent takes (deliver). -> how many."
    from . import general
    return 1 if general.run_kept(store, tid) else deliver(store, tid)['delivered']


def watch(store):
    """The clock. Silence is the signal, and only a clock can notice silence."""
    def loop():
        while True:
            time.sleep(WATCH_EVERY)
            try: tick(store)
            except Exception as e: logger.warning(f'waiting room tick failed: {e}')
    threading.Thread(target=loop, daemon=True).start()
    later(store, 2.0)        # ...and once at start-up: lines a restart left by the box go in now, not a full period on with nothing at work


def later(store, delay: float = 3.0):
    """Look shortly - called from a dying session's own pump thread, which must not host the
    next session's startup. -> the Timer."""
    tm = threading.Timer(delay, lambda: _safe(store))
    tm.daemon = True
    tm.start()
    return tm

def _safe(store):
    try: tick(store)
    except Exception as e: logger.warning(f'waiting room tick failed: {e}')
