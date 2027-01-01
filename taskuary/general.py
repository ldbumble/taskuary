"""Taskuary's general-work agent and its two views.

A general session uses either an already-authenticated CLI agent or an optional API connector and
owns a small, persistent conversation on the task.  The object implements the same
live-session surface as ``terminal.Term`` so assistant-ui and xterm are only renderers: queueing,
attachments, the Wall, browser association, and session lifetime all point at one session id.
"""
import base64, contextvars, json, mimetypes, re, threading, time, uuid, weakref
from .card import waiting_row
from .say import said as _said            # a failure written to the chat is said in his words (say.py)
from datetime import datetime
from pathlib import Path

from loguru import logger

from . import kinds as _kinds, llm as llm_mod, turnend, words, wrapup
from .road import Session
from .buttons import label as L          # the action card's buttons by their one name (buttons.json)
from .timewords import plural
from .readgate import ALLOWED as READ_ALLOWED    # a held read's yes, as its card says it


USER_TYPE = 'assistant_user'
ASSISTANT_TYPE = 'assistant_agent'
# RUN ANOTHER AGENT on a general task starts a second conversation (new_run): this row is where it begins. The chat, the prompt and the
# pane read the turns after the last one; the earlier agent's turns stay on the task, read as `earlier`
RUN_TYPE = 'assistant_run'
# A FOLD'S TURN opens with this, then "TQ-12: <title>" (ingest.fold_turn) - shown_history draws it as the input it is
FOLD_HEAD = 'FOLDED IN '
# WHAT WOKE THE AGENT IS AN INPUT ON HIS SCREEN (the owner, 2026-12-18: "anything that triggers agent should show on canvas as a rule" - a
# check-back came due, and the chat showed the answer with nothing to say why it came): Taskuary's own words that begin a turn - a check-back
# the agent set itself, a fold - are drawn before that turn on the side every input stands on (chatlog.woke), THE WORDS ITS TURN IS HANDED,
# under the name their own opening gives them (a marker Taskuary wrote). `AND_THEN`: between the events one owed turn carries (_owe)
AND_THEN = '\n\n---\n\n'
def woke_rows(said: str) -> list:
    "[{head, kind, words}] for the words `said` an event hands its agent's turn, one for each event in them."
    from .checkback import TURN
    names = ((TURN.partition('{what}')[0], 'Check-back', 'checkback'), (FOLD_HEAD, 'Folded in', 'fold'))
    one = lambda x: next(({'head': h, 'kind': k, 'words': x[len(m):].strip()} for m, h, k in names if x.startswith(m)), {'head': 'Taskuary', 'kind': 'taskuary', 'words': x})
    return [one(x) for x in (p.strip() for p in str(said or '').split(AND_THEN)) if x]
# TASKUARY'S INSTRUCTIONS ARE NOT THE OWNER'S WORDS (the owner, 2026-10-30): an agent that starts by itself is handed its brief - "THIS
# TASK IS A REPLY OWED...", "A QUICK LOOK CAME FIRST..." - as the conversation's first user turn, and the pane drew it under YOU as though
# the owner had typed it. It is still that turn (the next turn continues the conversation it opened), but filed by Taskuary, and the
# pane folds it into one grey line, "Taskuary's instructions". The same actor as Taskuary's own notes (sessionrecord.NOTE_ACTOR).
BRIEF_ACTOR = 'taskuary'
class Stopped(RuntimeError):
    "A turn the owner stopped - the start that ran it is done, not failed (ingest._start_general)."
# A TURN THAT RAN OUT OF TIME (2026-11-04): a CLI's 1500 s limit killed an agent mid-build, and it read "You stopped it" with Try again.
# An agent's turn has no limit now (llm.make_cli_llm); a turn that still has one - the dock's look-up - ends `stopped` from this source,
# its files and thread kept, says so in its own words, and typing carries it on
TIMED_OUT = 'timeout'
def _chain(e):
    """A failure and every one behind it, each once: a chain that comes back on itself (re-raised in its own handler) hung the turn forever
    in the walk below it (CI, 2026-11-21: an ACP agent that died mid-turn)."""
    seen = set()
    while e is not None and id(e) not in seen: seen.add(id(e)); yield e; e = e.__cause__ or e.__context__
def _unfinished(e, kind=None):
    "The clipool.Unfinished (or its `kind`: TimedOut) behind a failed turn, however a brain wrapped it - else None."
    from .clipool import Unfinished
    return next((x for x in _chain(e) if isinstance(x, kind or Unfinished)), None)
def timed_out_line(e=None, agent='the agent') -> str:
    "No limit is named: an agent's run has none, and this is only said of a run cut on an old profile's limit or a one-shot cap."
    return (f"{agent[:1].upper() + agent[1:]}'s run was cut off by a time limit while it was still working. What it made so far is kept - "
            f"{CARRY_ON} from there.")
def unreached_line(e, who: str = '') -> str:
    """An API brain that never answered, in words - '' for any other failure. The raw "HTTPSConnectionPool(host=..., port=443): Read timed
    out. (read timeout=180)" reached the rail as the reason, naming the gateway's host and nothing the owner could do (2026-11-09)."""
    import requests
    who = str(who or '').replace(' (API)', '').strip() or 'The AI'
    e = next((x for x in _chain(e) if isinstance(x, requests.RequestException)), None)
    if isinstance(e, requests.Timeout): return f"{who} didn't answer in time - it may be down or busy. Type to try again, or pick another AI in Settings."
    if isinstance(e, requests.ConnectionError): return f"Couldn't reach {who} - check this computer is online, then type to try again, or pick another AI in Settings."
    return ''
def refused_line(e, who: str = '') -> str:
    "An API brain that turned the turn down (a 400), in words: the AI and its reason, never the gateway's address or its JSON (2026-11-09)."
    from .failures import refused
    said = refused(e, who)
    return f"{said}. Type to try again, or pick another AI in Settings." if said else ''
# ON A CHAT TASK TYPING IS THE WAY ON (the owner, 2026-11-07; the chat rulings of 2026-11-05): it has no Continue button, so nothing said
# on one names it. A coding task keeps its Continue
CARRY_ON = 'type to carry on'
def carry_on(task) -> str:
    "How the owner picks the work back up, in words: typing on a chat task, Continue on a coding one."
    return CARRY_ON if handles(task) else f"{L('continue')} picks it up"
def is_brief(c) -> bool: return c.get('ActorType') == USER_TYPE and c.get('Actor') == BRIEF_ACTOR
# ...AND WHAT THE COORDINATOR SENT BACK (metachat._put_right) is a line of its chat and no word of his: kept under his name, its text was his go-ahead to whoever judges a
# click, and an address in it one he gave - and what it had read may be a stranger's mail
COORDINATOR = 'metachat'
def is_his(c) -> bool: return c.get('ActorType') in (USER_TYPE, WAITING_TYPE) and c.get('Actor') not in (BRIEF_ACTOR, COORDINATOR)
# A LINE THE OWNER SENT, KEPT FOR THE AGENT until a turn takes it (the owner, 2026-11-07: "a word typed is a word kept"): a row of its own on
# the task, the time it was typed its stamp, {text, files} its body - never a chat turn until a turn takes it (send_prompt), so the
# conversation the agent continues stays in the order it read it. The page draws these as waiting for the agent (waiting_lines)
WAITING_TYPE = 'assistant_waiting'
UNSENT_TYPE = 'assistant_unsent'          # ...a line of his no agent got: his to read in the chat, and no agent's history or ask (unsent)
def owner_spoke(store, tid: int) -> bool:
    """Whether the owner's own words are on this task: a line they typed in its chat, or the task itself where no mail made it. What goes
    into their memory from a task is only theirs (the remember tool) - a sender's mail on a task they never spoke on is not."""
    if any(c.get('ActorType') in (USER_TYPE, WAITING_TYPE) and not is_brief(c) for c in store.list_comments(tid, internal=True)): return True
    from .ingest import own_addresses
    from .wrapup import from_owner
    ms, own = store.list_messages(tid), None
    if ms: own = own_addresses(store)
    return not any(str(m.get('Direction') or 'in') != 'out' and not from_owner(store, m, own) for m in ms)
def his_turn(store, tid: int) -> bool:
    """Is the agent's turn now HIS (the owner, 2026-11-25: memory comes only from what he does or says): his words are on the task
    (owner_spoke) and the newest turn was begun or steered by a line he typed, his words a door filed, or a press of his - not by a mail,
    a message or a page someone else wrote (conversation.hear's ledger). A task whose ledger holds no turn (a terminal he types in) is his."""
    if not owner_spoke(store, tid): return False
    t = (store._one("SELECT MAX(At) AS a FROM heard WHERE TaskId=? AND Kind='turn'", (int(tid),)) or {}).get('a')
    got = store._rows('SELECT Kind, Ref FROM heard WHERE TaskId=? AND At>=?', (int(tid), t)) if t else []
    if not got or any(r['Kind'] in ('line', 'press', 'own') for r in got): return True
    from .ingest import own_addresses
    from .wrapup import from_owner
    mids, own = {r['Ref'] for r in got if r['Kind'] == 'mail'}, own_addresses(store)
    return all(from_owner(store, m, own) for m in store.list_messages(int(tid)) if str(m['MessageId']) in mids)
def _kept(body) -> dict:
    "A line kept for a turn, as wait_line wrote it."
    try: got = json.loads(body or '{}')
    except ValueError: return {'text': body}
    return got if isinstance(got, dict) else {}
def _kept_text(body) -> str: return str(_kept(body).get('text') or '')
def wait_line(store, tid: int, text: str, files=None, line_id=None, forward=None, run: str = None, by: str = 'owner') -> int:
    """Keep the owner's line for the agent now - every screen draws it at once (task-changed): its row id.
    `line_id`: THE NAME THE PAGE GAVE IT (the spine audit, 2026-11-09). The page that sent a line draws it at once and has to know when the
    conversation has it; it knew by its words and by counting, so a line from another window retired one not yet filed, and "ok" sent twice
    stood once. The name rides the kept row and the turn it becomes (store.take_lines), and comes back on both (waiting_lines, _as_messages)."""
    # ...and EVERY line has a name, the page's or one made here: it is how the ledger says it was heard (conversation.hear), kept or taken
    # ...`after`: the newest message the store held when it was typed - a stamp is a whole second, and a line and a message of one second
    # stand in the order they came (conversation.hear)
    after = (store._one('SELECT MAX(MessageId) AS m FROM message') or {}).get('m') or 0
    wid = store.add_comment(tid, by, WAITING_TYPE, json.dumps({'text': text, 'after': after, **({'run': run} if run is not None else {})}), line_id=line_id or new_line_id(), files=files, forward=forward)
    from . import handraise
    handraise.moved(tid)
    return wid
# ...AND A TURN THE RESTART CUT KEEPS WHAT IT SAID (the product audit, 2026-11-08): its words and steps went with the process, and nothing in
# the chat said the turn was cut. Filed at start-up as the turn's answer so far, its steps under it, with one quiet line under its words
CUT = f'_Cut short when Taskuary restarted - {CARRY_ON}._'
CUT_ON = '_Cut short when Taskuary restarted._'
def cut_line(store, tid: int) -> str:
    """The sentence a cut turn ends on: where his lines wait by the box they carry on by themselves (run_kept, waitroom.deliver) - so nothing
    is asked of him. WHERE A CARD OF IT WAITS THERE IS NO LINE (the owner, 2026-12-03: "No line, card just waits" - locked rules 7 and 10:
    walk 7b drew "Cut short ..." under the waiting card): the card is the way on, and his press wakes its agent (verdicts.told)."""
    return '' if waiting_row(store, int(tid)) else CUT_ON if waiting_lines(store, tid) else CUT
def carried_on(store, tid: int) -> None:
    """A CUT TURN THE SESSION CARRIED ON FROM TELLS HIM TO TYPE NO MORE (walk 38: "type to carry on" stood over the answer the agent gave after
    his press on the held card woke it): its line is CUT_ON once a turn after it begins."""
    c = next((c for c in reversed(store.list_comments(int(tid), internal=True)) if c.get('ActorType') == ASSISTANT_TYPE), None)
    body = str((c or {}).get('Body') or '').rstrip()
    end = next((e for e in (CUT, CUT.strip('_')) if body.endswith(e)), None)
    if end: store.set_comment_body(c['CommentId'], body[:-len(end)] + (CUT_ON if end == CUT else CUT_ON.strip('_')))
def say_cut(store, tid: int) -> int:
    """A CODING turn the restart cut (terminal.release_task): what it had got to is its session's own record, so the sentence is one quiet
    line of the chat under it - a chat's turn carries it in its own words (keep_cut_turns)."""
    from .sessionrecord import NOTE_ACTOR
    return store.add_comment(tid, NOTE_ACTOR, ASSISTANT_TYPE, line.strip('_')) if (line := cut_line(store, tid)) else 0
# A TURN THAT STOPPED BEFORE ITS ANSWER LEAVES ITS ASK OWED, SAID AS A FACT (walk 8, 2026-11-23: a turn failed mid sign-up, and the Try again turn -
# a fresh conversation - was told "THE LAST MESSAGE, WHICH YOU ANSWERED", and none of what the failed turn had done: the address it made, that the
# password was already saved). The newest answer a failure or a cut is no answer: the next turn hears what that turn did, from its own steps
def stopped_turn(store, tid: int) -> dict | None:
    "Task `tid`'s newest answer when it is a turn that stopped before answering - failed or cut by a restart - else None."
    c = next((c for c in reversed(store.list_comments(int(tid), internal=True)) if c.get('ActorType') == ASSISTANT_TYPE), None)
    body = str((c or {}).get('Body') or '').rstrip()
    return c if c and (failed_line(body)[1] or body.endswith((CUT, CUT_ON))) else None
def keep_cut_turns(store) -> list:
    "Every turn a restart cut, filed on its open task: [task ids]."
    from . import sessionrecord
    out = []
    for tid, trace in sessionrecord.cut_turns():
        if (store.get_task(tid) or {}).get('Status') in (None, 'done', 'dropped'): continue
        file_turn(store, tid, trace, cut_line(store, tid))
        out.append(tid)
    return out


# A TURN THAT FAILED KEEPS ITS FAILURE WHERE IT HAPPENED (chat-render, 2026-11-18; the owner's rule 4): its CLI died part-way, it filed nothing,
# and the chat said why only while that run was the task's last word - once he wrote again the turn read "1 step" with no reason under it.
# Filed as a cut turn is, its sentence on a line of its own that opens with this mark (chatlog.answered reads it back as the turn's `fail`)
FAILED_MARK = '\u26a0 '


# A TURN'S TRACE KEEPS EVERY STEP IT TOOK (chat-render, 2026-11-18): it was cut to its newest 100 events, and a call is three or four of them - at
# its 26th call a long turn lost its first steps off the top of the turn at work, and was filed without them. What makes room is what says
# the same work again: the live lines past the newest TRACE_LIVE, and a result's body once TRACE_WHOLE events have come after it (a view's, or
# an error's, is a step of its own and stays whole) - no more served on a read than the newest 100 events were. TRACE_MAX bounds a turn that
# never ends.
TRACE_N, TRACE_LIVE, TRACE_WHOLE, TRACE_RESULT, TRACE_MAX = 100, 20, 50, 400, 2000


def bounded_trace(trace: list) -> list:
    "The trace with room made as above - its start, every call, every word and every error kept."
    from .viewspec import MARK
    if len(trace) <= TRACE_N: return trace
    live = [i for i, e in enumerate(trace) if e.get('type') == 'live']
    if len(live) > TRACE_LIVE: drop = set(live[:len(live) - TRACE_LIVE]); trace = [e for i, e in enumerate(trace) if i not in drop]
    for e in trace[:-TRACE_WHOLE]:
        d = e.get('detail')
        if e.get('type') == 'tool_result' and isinstance(d, dict) and not d.get('is_error') and len(r := str(d.get('result') or '')) > TRACE_RESULT and MARK not in r:
            e['detail'] = {**d, 'result': r[:TRACE_RESULT] + '…'}
    return trace if len(trace) <= TRACE_MAX else trace[:1] + trace[len(trace) - TRACE_MAX + 1:]


def failed_line(body: str) -> tuple:
    "(the words, the failure) of a filed turn's body - its last paragraph when that opens with FAILED_MARK, else (body, '')."
    head, _, tail = ('\n\n' + str(body or '')).rpartition('\n\n')
    return (head.strip(), tail[len(FAILED_MARK):].strip()) if tail.startswith(FAILED_MARK) and '\n' not in tail.strip() else (str(body or ''), '')


# A PROVIDER THAT CANNOT ANSWER NOW IS ONE STATE, SAID ONCE (rule 4; locked rule 3: Taskuary starts no turn by itself): read off the failure's
# type, never its words, the failed turn says one plain line where it failed, with its Try again. A START HE ASKED FOR THAT WAITS ON HIS SETUP
# (its wall, its AI card's harness, a CLI's sign-in) is his ask still owed: ONE stored row in the start queue, chat and coding alike
# (queue_retry), tried again once what it waits on is there (setup_ready; blackboard.drain -> retry_turn) - never dropped, never told as a press.
SETUP_TURN, WALL = 'setup', 'wall'
SETUP_FACT = 'What this start waited on is set up now. This is the start the owner asked for.'
RETRY_WAITS, NO_CLOCK = (60, 120, 300, 600, 600, 600), '9999-12-31 23:59:59'      # ...NO_CLOCK: its waits are over, only setup_ready makes it due
DOWN = ('The AI is over its limit', 'The AI stopped before it answered', "The AI didn't answer", "The AI couldn't be reached")
def provider_down(e) -> str:
    """The plain words for an AI that could not answer now - over its limit, not answering, stopped before its answer - else ''.
    A turn cut part-way (clipool.Unfinished: its own limit, a timeout, a stop) is never one: its work may have run, so it is never run again
    by itself (the owner's ruling: a cut turn is not resumed automatically) - it is said once, and his next line carries its conversation on."""
    import requests
    from . import agents, clipool, harness, llm, sandboxsetup
    # ...A START THAT WAITS FOR ITS WALL (sandbox.WallError: not set up yet, or not buildable now): queued, its why said, Set up on the card
    if (w := sandboxsetup.held(e)): return w
    for e in _chain(e):
        # ...AN AI CARD'S HARNESS NOT RUNNING HERE (harness.NotReady: missing, installing, failing to start) waits for the card's own Install or
        # Update, said in the card's line - never run on the card's endpoint around it (the owner, 2026-12-01)
        if isinstance(e, harness.NotReady): return str(e)
        # ...nor one only he can mend (llm.OutOfRoom: the card's model): said in its own words with its card, never tried again by itself
        # ...and a card's MONTHLY BUDGET SPENT is his to raise, not a limit that resets in minutes (the HIPAA walk, 2026-11-22: "The AI is over its
        # limit - trying again at 9:34 PM" under a rail that said the budget is used up - a try each hour that could not answer, said as if it would)
        if isinstance(e, (clipool.Unfinished, llm.OutOfRoom)) or (isinstance(e, llm.BudgetSpent) and not isinstance(e, llm.QuotaSpent)): return ''
        # ...a provider's QUOTA (429 after every retry) is a limit that resets, waited out as before
        if isinstance(e, (llm.QuotaSpent, agents.RateLimited)): return DOWN[0]
        if isinstance(e, llm.NoAnswer): return str(e) if str(e).startswith(DOWN[1]) else DOWN[1]     # ...with why, where it is said (llm.ROOM_LINE)
        if isinstance(e, (requests.Timeout, llm.ProviderDown)): return DOWN[2]
        if isinstance(e, requests.ConnectionError): return DOWN[3]
    return ''
def waits_for_setup(e) -> str:
    "Why a start waits on something his setup clears - its wall (sandboxsetup.held) or its AI card's harness (harness.NotReady) - else ''."
    from . import harness, sandboxsetup
    return sandboxsetup.held(e) or next((str(x) for x in _chain(e) if isinstance(x, harness.NotReady)), '')
def again(store, tid: int, actor: str = 'owner') -> str:
    """HIS PRESS THAT TRIES A STOPPED TURN AGAIN (Try again under it), written down as every press of his is (PRESSES `try_again`): a line of the
    chat where he made it, and what its agent hears as its event - on the one road a press takes (to_agent). -> how it went, '' where nothing started."""
    store.audit('task', int(tid), 'try_again', actor)
    return to_agent(store, tid, '', actor, start=True, pressed=True)
def queue_retry(store, tid: int, e, why: str, agent: str = 'assistant', turn: str = None) -> str:
    """A START HE ASKED FOR THAT WAITS ON HIS SETUP (waits_for_setup) - a coding session's, or a chat's `turn` (SETUP_TURN) - kept in the start
    queue with what it waits on (WaitsOn: an AI card's id, a CLI of his by name, WALL): tried again on the clock and at once when that is
    there (setup_ready) -> the one line the chat holds, '' once said: SAID ONCE, every try after it its row's count (a chat line per try, for
    hours). STORED, so a restart keeps it. `agent`: its role. AFTER ITS LAST WAIT THE CLOCK STOPS (NO_CLOCK): the row is kept, never dropped,
    his Try again lit, and what it waits on coming up still runs it at once (setup_ready) - it was tried every ten minutes for good."""
    from datetime import datetime, timedelta
    from . import blackboard, harness, sandboxsetup
    q = store.get_dispatch(tid) or {}
    n = 1 if q.get('State') not in ('retrying', 'failed') else int(q.get('Attempts') or 0) + 1
    card = next((x for x in _chain(e) if isinstance(x, harness.NotReady)), None)
    on = card.cid if card else WALL if sandboxsetup.held(e) else None
    if on == WALL: sandboxsetup.WAITING.add(int(tid))     # ...this process's note of it, which the locked contract reads; the row is what a restart keeps
    if n > len(RETRY_WAITS):
        store._exec("UPDATE dispatchq SET Turn=COALESCE(?, Turn), Attempts=?, LastError=?, NextAt=?, State='retrying', WaitsOn=? WHERE TaskId=?",
                    (turn, n, why, NO_CLOCK, json.dumps(on), tid))
        return ''
    wait = RETRY_WAITS[n - 1]
    at = datetime.now() + timedelta(seconds=wait)
    store.enqueue_dispatch(tid, None, agent, why, turn=turn)
    store._exec("UPDATE dispatchq SET Turn=COALESCE(?, Turn), Attempts=?, LastError=?, NextAt=?, State='retrying', WaitsOn=? WHERE TaskId=?",
                (turn, n, why, at.isoformat(sep=' ', timespec='seconds'), json.dumps(on), tid))
    blackboard.drain_later(store, wait + 0.5)
    if card and not q.get('WaitsOn'):
        from . import peers
        peers.stuck(store, tid)              # ...an agent that handed it work hears it is not done, and why
    return retry_said(why, at) if n == 1 else ''
def waits_on(q) -> object:
    "What the queued start `q` waits on (queue_retry) - an AI card's id, a CLI's name, WALL - else None."
    try: return json.loads((q or {}).get('WaitsOn') or 'null')
    except ValueError: return None
def waits_fix(q) -> dict | None:
    """THE PRESS THAT CLEARS WHAT THE QUEUED START `q` WAITS ON (queue_retry), read from what is there now: an AI card's Open, a CLI of his
    its connector's Install where nothing can run it (agents.adapter_missing), else its Sign it in. None for the wall (its own Set up) or none."""
    from . import agents, failures
    on = waits_on(q)
    if on is None or on == WALL: return None
    if not isinstance(on, str): return {'label': 'Open its card', 'href': f'#connector={int(on)}'}
    return getattr(agents.adapter_missing({'cmd': on}), 'fix', None) or failures._fix('Sign it in', 'ai_apps')
def setup_ready(store, fits) -> None:
    "WHAT STARTS WAITED ON IS THERE (the wall up; a CLI installed, updated, signed in): each queued start `fits(on)` says yes to is due now, by the queue's one drain."
    from . import blackboard
    now = datetime.now().isoformat(sep=' ', timespec='seconds')
    matched = False
    for q in store.queued_dispatches():
        if (on := waits_on(q)) is not None and fits(on) and store.wake_dispatch(q, now):
            matched = True
    if matched: blackboard.drain_later(store, 0.5)
def retry_turn(store, tid: int) -> bool:
    """A chat's queued start (queue_retry), run now: his ask carried out, told as the fact it is (SETUP_FACT) - never as a press of his. Its row
    goes when a turn answers (_file); a start refused now is the queue's failed start, said in one line with Start lit (blackboard.record_failure)."""
    # ...RE-READ AND CLAIMED IN ONE WRITE (the walk, 2026-12-16: the drain's snapshot started a turn his later line had already taken; the
    # agent did the whole job again): still a due setup start of an idle task, or nothing starts; the worker goes after the commit
    from . import blackboard
    with store.one_write():
        q, t = store.get_dispatch(tid) or {}, store.get_task(tid) or {}
        if q.get('Turn') != SETUP_TURN or q.get('State') == 'failed': return False
        if not blackboard._due(q, datetime.now().isoformat(sep=' ', timespec='seconds')): return False
        if not handles(t) or t.get('Status') not in ('open', 'in_progress', 'waiting'): store.clear_dispatch(tid); return False
        if at_work(store, tid): return False
        turnend.start(store, tid)
    def go():
        try: start_session(store, tid, actor='router').send_prompt(SETUP_FACT, as_owner=False)
        except Exception as e:
            from . import blackboard
            blackboard.record_failure(store, tid, e, 'assistant')
        finally: turnend.unstart(store, tid)
    try:
        threading.Thread(target=go, daemon=True, name=f'setup-start-{tid}').start()
    except Exception as e:
        # No worker ran to settle the claimed turn.
        try: blackboard.record_failure(store, tid, e, 'assistant')
        finally: turnend.unstart(store, tid)
        return False
    return True
def let_go_retry(store, tid: int, setup: bool = True, failed: bool = True) -> None:
    """The queued start is no longer owed: one that waited on his `setup` once a turn answered or failed some other way, a `failed` one as a turn
    begins - left there, what came in while that turn worked joined the dead row and went with it at the turn's end, and no turn ever heard it."""
    q = store.get_dispatch(tid) or {}
    if not (setup and q.get('Turn') == SETUP_TURN or failed and q.get('State') == 'failed'): return
    from . import events
    if q.get('Brief'): events.note(store, tid, q['Brief'])
    store.clear_dispatch(tid)
def retry_said(why: str, at) -> str:
    "One line, every surface: what is wrong and when it is tried again."
    from datetime import datetime
    if isinstance(at, str):
        try: at = datetime.fromisoformat(at)
        except ValueError: at = None
    if not at: return f'{why} - trying again shortly.'
    day = '' if at.date() == datetime.now().date() else at.strftime(' on %a %d %b')
    from .timewords import clock
    return f"{why} - trying again at {clock(at)}{day}."
def made_line(tid: int) -> str:
    """WHAT THE TASK ALREADY MADE, for a turn that goes on from one cut or failed - a fresh conversation never saw its files (the walk, 2026-11-22:
    a deck's retry built a .pptx over the .html its first try had made; after a restart, "carry on" redid every search). '' when nothing."""
    from . import outputs
    # Long-running routines accumulate unrelated outputs. Keep the newest
    # top-level files in view, without walking repositories under the folder.
    made = []
    try:
        for p in outputs.folder(int(tid)).iterdir():
            try:
                if not p.name.startswith(('.', '~$')) and not p.is_symlink() and p.is_file():
                    made.append((-p.stat().st_mtime_ns, p.name))
            except OSError: continue
    except OSError: return ''
    if not made: return ''
    shown = ', '.join(name for _, name in sorted(made)[:20])
    more = f' (newest 20 of {len(made)})' if len(made) > 20 else ''
    return f"What this task already made is in its outputs folder{more} - {shown}."
def say_failure(store, tid: int, trace: list, why: str, down: bool = False, drawn: bool = True) -> None:
    """A failed turn filed where it happened (file_turn) - EACH TRY ITS OWN DATED LINE (design round 5, I3: "trying again at 5:11" was
    rewritten to "5:24" in place, and each try's working bubble went with it - the history no longer said what happened). A line once said is
    never changed: the next try that fails says its own, under it. Not `drawn` (a card waits on him): no line, only its event for the agent."""
    from . import conversation
    conversation.failed_try(store, tid)
    file_turn(store, tid, trace, FAILED_MARK + why if drawn else '', why=why)


def file_turn(store, tid: int, trace: list, line: str, why: str = '') -> int:
    """A TURN THAT ENDED WITHOUT ITS ANSWER - cut by a restart, or failed under its CLI - filed as its answer: what it said, its steps (its
    trace's), its files, and one closing line. One road for both: the chat draws it where it stood, and the agent reads it next turn."""
    from . import sessionrecord
    words = sessionrecord.said(trace)
    rid = store.add_comment(tid, 'assistant', ASSISTANT_TYPE, f'{words}\n\n{line}' if words and line else words or line)
    try: sessionrecord.keep_account(tid, rid, trace)      # ...what it did, for the turn after it (its `stopped` event)
    except Exception as e: logger.debug(f'task {tid}: the account of the stopped turn was not kept - {e}')
    # ...its steps under it where they can be written: one that cannot (a full disk) stopped the restart's loop, and every cut turn after it
    # was lost - each taken off disk as it was read (the timeline stress round, 2026-11-18)
    try: sessionrecord.keep_turn(tid, rid, trace)
    except Exception as e: logger.warning(f'task {tid}: the steps of the cut turn were not kept with it - {e}')
    wrote = []
    if (t0 := next((e.get('at') for e in trace[:1] if e.get('type') == 'start'), None)):
        from . import outputs
        try: wrote = [f['path'] for f in outputs.keep_turn(store, tid, rid, float(t0))]
        except Exception as e: logger.debug(f'task {tid}: the files of the cut turn were not kept with it - {e}')
    # ...AND IT IS AN EVENT ON THE TASK (events.py): the turn after it hears that its ask is still owed, why it stopped, what it did and made
    from . import chatlog, debate, events
    why, left = why or failed_line(line)[1], left_behind(store, tid, wrote)
    # ...and WHOSE turn it was, where two agents share the task: the other hears it too, and read it as its own last turn
    ses = next((e.get('session') or {} for e in trace[:1] if e.get('type') == 'start'), {})
    who = {'who': f"{ses.get('provider')} / {ses.get('model')}"} if ses.get('provider') and debate.shared(store, tid) else {}
    try: events.add(store, tid, 'stopped', f'stopped:{rid}', **who, why=why or 'Taskuary restarted', did=sessionrecord.account_of(tid, rid),
                    made=' '.join(x for x in (left, made_line(tid)) if x), cut=not why)
    except Exception as e: logger.warning(f'task {tid}: the stopped turn was not written as an event - {e}')
    # ...and his chat says the same under the turn's line (the owner, 2026-12-09): after a long turn died, what exists was in its folded steps only
    if left: chatlog.left(store, tid, rid, left)
    return rid
def left_behind(store, tid: int, wrote=()) -> str:
    """WHAT A TURN THAT STOPPED LEFT BEHIND, from Taskuary's own records, no model: the files it wrote (outputs.keep_turn) and the checkout it
    worked in - its branch, its commits, what is not committed. Its agent's next turn is told it (file_turn's event) and his chat draws it under
    the turn's failed line: one fact, read the same by both. '' for nothing."""
    from . import landing
    out = [f"wrote {', '.join(wrote[:5])}{f' and {len(wrote) - 5} more' if len(wrote) > 5 else ''} in the task's files"] if wrote else []
    try: s = landing.state(store, int(tid)) if landing.record(store, int(tid)).get('cwd') else None
    except Exception as e: s = logger.debug(f'task {tid}: its checkout was not read - {e}')
    if s and s['own']:
        loose = len(landing.dirty(s['cwd']))
        out.append(f"on branch {s['branch']} in {s['name']}, {plural(s['commits'], 'commit')} ahead of {s['base']}, "
                   + (f"{plural(loose, 'file')} not committed" if loose else 'nothing uncommitted'))
    elif s: out.append(f"on {s['base']} in {s['name']}, {plural(s['commits'], 'commit')} of its own")
    return f"Before it stopped it {'; '.join(out)}." if out else ''

def run_kept(store, tid: int) -> bool:
    """A CHAT'S LINES NOBODY IS TAKING GO IN WHEN ITS AGENT IS READY (the owner, 2026-11-11: "yes pending should go in when agent ready"): the turn
    that would have taken them went with the process - a restart - and they wait by the box. One turn takes them all, as a turn at its end
    does: the first begins it (say_line), the rest go with it (send_prompt). Run on the waiting room's clock; True when a turn was begun."""
    if turnend.starting(store, tid) or _at_work(_live_of(tid)): return False
    t, kept = store.get_task(tid) or {}, waiting_lines(store, tid)
    from . import origin
    if kept and origin.keeps_him(store, tid): return False         # a task a stranger's mail started: his lines wait behind its Trust (origin.his_own)
    if not kept or not handles(t) or t.get('Status') not in ('open', 'in_progress', 'waiting') or not provider_options(store): return False
    w = kept[0]
    if under_card(store, tid, w['id']): return False
    turnend.start(store, tid)
    def go():
        try: _start_line(store, tid, t, w['text'], w['files'], 'owner', w.get('line'), w['id'], {})
        except Exception as e: logger.warning(f'task {tid}: the lines that waited did not start their turn - {e}')
    threading.Thread(target=go, daemon=True, name=f'line-{tid}').start()
    return True
def new_line_id() -> str: return 's' + uuid.uuid4().hex[:14]
def drop_line(store, tid: int, line_id: str) -> dict:
    """A line of his that waits, taken back before any turn heard it (the waiting room's trash): its kept row goes, and the list names it
    `dropped` so its leaving is his, never a line gone missing. One already heard is the agent's - it stays. -> {ok, why?}"""
    from . import conversation, workerstate
    with store.lock:
        r = next((c for c in store.list_comments(int(tid), internal=True) if c.get('ActorType') == WAITING_TYPE and (c.get('LineId') or '') == str(line_id)), None)
        if not r or conversation.heard(store, tid, 'line', [line_id]): return {'ok': False, 'why': 'the agent has it already'}
        from . import outputs
        his = outputs.sent(store, tid)
        store.drop_comment(r['CommentId'])
        workerstate.line_over(store, tid, [line_id], False)            # ...and what it answered waits for him again
        # ...AND THE FILE IT ALONE SENT GOES WITH IT (the attach stress round, 2026-11-18): its copy stayed in the task's folder, where the agent
        # works and where the chat then listed it as the agent's own. One another line of his sent, or an agent wrote since, stays
        for gone in his - outputs.sent(store, tid):
            try: (outputs.folder(tid) / gone).unlink()
            except OSError as e: logger.debug(f'task {tid}: the file of a line taken back stayed - {e}')
    store.audit('task', int(tid), 'line_dropped', 'owner', 'owner', {'line': str(line_id)})
    answered(int(tid))
    store._poke('task-changed', task_id=int(tid))
    return {'ok': True}


def kept_rows(store, tid: int) -> list:
    "The rows of his lines the next hand-over takes, oldest first - one he sent from outside the chat (forwards) not while a card or question waits on him."
    rows = [r for r in store.list_comments(tid, internal=True) if r.get('ActorType') == WAITING_TYPE]
    return [r for r in rows if r.get('Forward') is None] if any(r.get('Forward') is not None for r in rows) and on_him(store, tid) else rows
def waiting_lines(store, tid: int, shown: bool = False) -> list:
    "The owner's lines the next hand-over takes, oldest first: [{id, text, files, at}] - `shown`: every one that waits by the box, as his chat draws them."
    return [{'id': r['CommentId'], 'at': r['CreatedAt'], **line_said(r), **({'line': r['LineId']} if r.get('LineId') else {}), 'run': _kept(r['Body']).get('run'), 'forward': r.get('Forward')}
            for r in (kept_rows(store, tid) if not shown else [r for r in store.list_comments(tid, internal=True) if r.get('ActorType') == WAITING_TYPE])]
def on_him(store, tid: int) -> list:
    "The cards and questions that wait for him on the task (card.waiting) - a stranger's Trust apart: that one keeps every line of his."
    from . import card
    return [c for c in card.waiting(store, int(tid), trust=False) if c['state'] in ('pending', 'pressed')]
def under_card(store, tid: int, wid: int) -> bool:
    """NO TURN STARTS ON HIS KEPT LINE `wid` WHILE A CARD RAISED AFTER IT WAITS FOR HIS PRESS (locked rule 3) - the turn it was typed under raised
    the card and ended, or its session did: the line stays by the box until the card is settled. One he typed over a card settled it already."""
    return bool((c := waiting_row(store, int(tid))) and (c.get('After') or 0) >= wid)
def title_of(words: str, n: int = 120) -> str:
    "THE ONE TITLE MADE FROM HIS WORDS - New's, the Assistant's set-up, a hand-off's: one line, cut at a word, its first letter a capital."
    from .concierge import _title_cut
    from .redact import shown                   # ...said as the store keeps it (store._shown_title)
    t = _title_cut(shown(' '.join(str(words or '').split())), n)
    return t[:1].upper() + t[1:]

def take_kept(store, tid: int, ids=None, told: bool = True, receipt: bool = True, **how) -> list:
    """The owner's kept lines (`ids`, else all) taken as his lines of the conversation (store.take_lines) - by the turn that takes them, any
    agent's. `how`: what else this hand-over is (conversation.hear's `turn`, `sid`) - ONE hand-over is written down once, so what it took
    stands together, in the order it came. `told=False`: a line its card's answer already carries to the agent (a questions card he answered
    in words), or one whose start failed and whose question is his again - never told as a line of its own (locked rule 4: his answer reaches the
    agent once). `receipt=False`: a turn not yet sure of its AI says itself when what they answer is answered (_send_prompt)."""
    from . import conversation, workerstate
    # ...THE HAND-OVER, written down (conversation.hear): from here each stands in the chat where the agent heard it
    # ...heard and taken in ONE step: read between the two, a line that was taken and not yet heard stood for a frame at the time it was
    # typed, above everything that came in since (the recorded flood, 2026-11-11)
    with store.lock:
        rows = kept_rows(store, tid) if ids is None else [r for r in store.list_comments(tid, internal=True) if r.get('ActorType') == WAITING_TYPE and r['CommentId'] in ids] if ids else []
        conversation.hear(store, tid, rows, **how)
        if receipt: workerstate.line_over(store, tid, [r.get('LineId') for r in rows], True)          # ...and the question one answers is answered: this is its receipt
        got = store.take_lines(tid, WAITING_TYPE, USER_TYPE, line_said, ids={r['CommentId'] for r in rows}) if rows else []
    from . import events                 # ...each line one event: what the turn that took it is told (events.take)
    if told: events.said(store, tid, [{'id': r['CommentId'], **line_said(r)} for r in got])
    return got
def unsent(store, tid: int, names) -> None:
    "His lines (`names`) no agent got, whether they waited or had been handed over: each stays in the chat, and out of what an agent is told."
    from . import chatlog
    with store.lock:
        ids = {c['CommentId'] for c in store.list_comments(tid, internal=True) if c.get('LineId') in names}
        for kind in (WAITING_TYPE, USER_TYPE):
            for r in store.take_lines(tid, kind, UNSENT_TYPE, line_said, ids=ids): chatlog.put(store, tid, 'line', r['LineId'], {'at': r['CreatedAt'], **his_line(r)}, at=time.time())
# A SESSION THAT ENDED UNDER A LINE (failed, closed, idled out) - never "reload the page" (the owner, 2026-11-07): say_line starts a fresh one,
# which takes the kept line (handed)
ENDED = 'this assistant session has ended - it starts again with the next line you send'
class Ended(RuntimeError):
    def __init__(self, waiting=None): super().__init__(ENDED); self.waiting = waiting
# THE OWNER'S WORDS AS THEY TYPED THEM (the owner, 2026-11-04): answered through the Assistant, the agent's chat showed the Assistant's rewording
# ("Option B: book the 3-year renewal at 6,000.") under YOU for "Go with option B, three years." Their words go under YOU exactly; what the
# Assistant adds to them - its context, its rephrase - is Taskuary's, folded with its other instructions
RELAY = 'TASKUARY, PASSING IT ON FROM THE ASSISTANT:'
def relayed(owner, relay) -> str:
    "What the Assistant's version adds to the owner's own words - '' when it is the same words, or there are no owner's words to keep."
    o, r = ' '.join(str(owner or '').split()), ' '.join(str(relay or '').split())
    return '' if not o or not r or r.casefold() == o.casefold() else r
def relay_turn(owner, relay) -> str:
    "The turn the agent is handed: the owner's words, then what the Assistant added."
    extra = relayed(owner, relay)
    return f'FROM THE OWNER: {owner}\n\n{RELAY} {extra}' if extra else str(owner or relay)
def say_relayed(session, owner, relay, **kw):
    """A live general session handed the owner's words with what the Assistant added: the words filed as the owner's, exactly as typed, and
    the addition as Taskuary's brief, then the two as one turn. Without an addition it is the owner's turn as it always was."""
    extra = relayed(owner, relay)
    if not extra: return session.send_prompt(str(owner or relay), **kw)
    session.store.add_comment(session.task_id, 'owner', USER_TYPE, ' '.join(str(owner).split()))
    session.store.add_comment(session.task_id, BRIEF_ACTOR, USER_TYPE, f'{RELAY} {extra}')
    return session.send_prompt(relay_turn(owner, relay), kept=True, brief=True, **kw)
GENERAL_KINDS = {'general'}      # the retired kinds (research, marketing, triage, assistant) are healed to it at start (store.py)
DOCK_TAG = 'assistant:dock'
SETUP_REF = 'assistant:setup'          # a walkthrough opened from the Assistant (concierge.setup_task)
SETUP_SKILL = Path(__file__).parent / 'skills' / 'taskuary-setup' / 'SKILL.md'
SETUP_SKILL_CHARS = 8_000
# The tag concierge.walk_is_external writes when the walk is over the owner's OWN systems - a
# portal, a payroll site, anything Taskuary has no card for. The shipped skill is the procedure for
# configuring THIS install and the wrong map for that: asked to log into ADP and clock in every
# morning, a walk carrying it reads out the AI-brain-and-inbound-source checklist instead
# (the owner, 2026-09-10). Absent, the skill rides - most set-ups really are about this install.
SETUP_EXTERNAL = 'setup:external'
EXTERNAL_WALK = ("This walk is not about configuring Taskuary: it is about a system of the owner's own. Your browser is beside this "
                 "conversation, and the owner can take its keyboard.")
# LEAN BY DEFAULT, THE REST ON ASK (the owner, 2026-11-05: "in general we should limit the amount of text as possible but it can search
# the full context if it needs"): the brief carries the newest mails and turns, the older ones compacted to a line each, and every cut
# says how to read it whole (READ_WHOLE) - the model opens what it needs instead of being handed everything
MAX_CONTEXT = 30_000
SOURCE_MAILS, SOURCE_CHARS = 8, 4_000
STRANGER_CHARS = 30_000          # one message in a stranger's file, read whole by a session with no read_message to open the rest (2026-11-17)
TURNS, TURN_CHARS = 30, 4_000
READ_WHOLE = 'read_message (or `taskuary --message ID`) reads any mail in full, search_messages (`taskuary --search`) finds the rest'
MAX_REPLY_TOKENS = 8_000
DOCK_REPLY_TOKENS = 3_000       # a one-item walkthrough should answer quickly, not write an essay
# NO WAIT LIMIT ON A TURN BEHIND A TURN (the owner, 2026-11-05: talking to the agent while it works, several messages at once): a message
# waited 240 s behind a long turn and then failed "something is stuck". It queues until the turn ahead ends, the session ends, or Stop
WAIT_TURN = None
# ...never inside a web address: a link and then a picture's name read as one file on a server that is not there, and the turn died on it
_IMAGE_PATH = re.compile(r'(?P<path>(?:[A-Za-z]:\\|(?<![\w:/.-])/)[^\r\n<>|"?*]+?\.(?:png|jpe?g|gif|webp))', re.I)

# The conversation IS the teaching surface. An assistant that quietly guesses at a customised
# ERP is worse than one that says "I do not know this number yet, let us prove it" - so the
# route from "I asked for a number" to "that number is now a certified metric" is written out here,
# in the prompt, rather than left for the owner to know about.
TEACH_ME = """TEACHING YOU A NUMBER - how a figure out of a customised system becomes a certified metric
- The system's REAL schema, custom fields included: /api/tools/run with that system's own type.
- A definition and its spec: POST /api/semantic/metrics {"Name": "...", "Label": "...", "Grain": "...",
  "Definition": "...", "Spec": {...}}. A spec names its source and how its rows reduce -
  {"source": "intacct", "object": "...", "value_field": "...", "aggregate": "sum", "filters": [[...]]}
  for an ERP object read, {"source": "mssql", "query": "SELECT ..."} for a database; {scope},
  {period_start} and {period_end} are its placeholders; a ratio puts the denominator in "over" as a
  spec of its own; "sign_field" names the column that carries the sign of an unsigned magnitude.
- A try: POST /api/semantic/metrics/<id>/try {"scope": "...", "period": "2026-07"} shows the number
  and records nothing.
- Known numbers: POST /api/semantic/metrics/<id>/fixtures {"Scope": "...", "Period": "2026-07",
  "Expected": 123456.78, "Source": "where they got it"} - figures the owner already knows to be right.
- Proof: POST /api/semantic/metrics/<id>/check. It is verified only when every known number
  reconciles, and it names the ones that did not. The metric's Notes hold what was learned.
Once verified it is frozen into a skill, and every later run uses it."""


def full_hands(store) -> bool:
    """May a CLI-backed general agent use the CLI's own permissions - shell, files, the owner's connections? Yes unless
    the owner chose 'look things up only' (the owner, 2026-10-05: "permissions should be the same as cli agent by default
    unless edited"). It was born read-only by inheritance from the mail classifier, never by a decision."""
    return str(store.get_setting('general_agent_hands') or 'cli').strip().lower() != 'look'


def handles(task: dict | None) -> bool:
    """Kinds that belong to the conversational agent rather than a coding or reply workflow - and a coding task on an AI card (on_card)."""
    return str((task or {}).get('Kind') or 'general').lower() in GENERAL_KINDS or (task or {}).get('TaskId') in ON_CARD


# A CODING TASK ON AN AI CARD (the owner, 2026-11-09: "coding tasks should run on hipaa, why not"): where the owner chose an API card for
# coding - the coding brain setting, or this task's own pick - or it is the only AI here (a HIPAA-only install), the task runs as this
# module's session through ACP: in its checkout (workdir), its commands under gate.check as a CLI's are,
# git by run_command, the push as propose_land's card, and CODING.md for its rules. A CLI chosen for coding still runs it in a terminal.
ON_CARD = set()                # task ids of coding tasks running on an AI card - handles() is a pure read of the task, so it is told here
# ...and TOLD AGAIN AT A RESTART (the spine audit, 2026-11-09): the set was empty until a page looked at each task, so new mail on a coding
# task that ran on a card read "not this agent's" and went to a CLI's pane - or, with no CLI here, was made general work (terminal._as_general)
def recall_cards(store) -> set:
    "With developer mode off, only a task its card has worked - new coding work is general work there (terminal.start_on_task)."
    from . import agents
    dev = agents.developer_mode(store)
    for t in store.list_tasks(active_only=True):
        if str(t.get('Kind') or '').lower() in agents.CODING_KINDS and (dev or history(store, t['TaskId'])): on_card(store, t)
    return ON_CARD


def on_card(store, task: dict | None, pick=None, brain=None) -> str:
    "The `connector:<id>` a coding task runs on, '' where a CLI runs it - remembered for handles() once said."
    from . import agents
    if not task or str(task.get('Kind') or '').lower() not in agents.CODING_KINDS: return ''
    # ...a CLI named for it takes it off its card: still marked, the start went the chat's road and ran on the card the owner had just left
    if brain: ON_CARD.discard(task['TaskId']); return ''
    saved = '' if pick else str((store.saved_session(task['TaskId']) or {}).get('Pick') or '')
    p = str(pick or '') or (saved if saved.startswith('connector:') or task['TaskId'] in ON_CARD else '') or agents.resolve_brain(store, 'coding')
    (ON_CARD.add if p.startswith('connector:') else ON_CARD.discard)(task['TaskId'])
    return p if p.startswith('connector:') else ''


def picked_cli(store, tid, tr=None) -> str:
    """The CLI he picked at the task's head for a coding task since `tr` (its last session) was made, else '' - his pick outranks the CLI
    that made the conversation, on every road that starts it again (server._take_ai keeps it)."""
    s = store.saved_session(tid) or {}
    p, when = str(s.get('Pick') or ''), str(s.get('UpdatedAt') or '')
    return p[4:] if p.startswith('cli:') and (not tr or when >= str(tr.get('CreatedAt') or '')) else ''


def picked_on(store, tid, pick) -> str:
    "The model he picked for this task on `pick` (his_ai) - '' where he named none, or picked another AI."
    p, m = his_ai(store, tid)
    return m if pick and p == pick else ''


def place_coding(store, tid: int) -> str:
    """THE CHECKOUT a coding task on an AI card works in - the one its CLI would open in (terminal.guess_repo, the coding profile's map, else
    a search of the code folders), else the task's own folder. Marked as where its work starts (landing.mark_start), which is what
    workdir and the LAND card read. Refuses a named repo with no checkout, as the CLI's start does."""
    from . import agents, landing, repochoice, terminal
    if (landing.record(store, tid) or {}).get('cwd'): return landing.record(store, tid)['cwd']
    role = agents.coding_role(store)
    profile = json.loads((store.get_agent(role) or {}).get('Config') or '{}') if role else {}
    repo, _why = terminal.guess_repo(store, tid, profile)
    cwd = ((profile.get('cwd_map') or {}).get(repo) or terminal.find_checkout(repo, profile)) if repo else ''
    if repo and not cwd: raise terminal.NeedsRepo(f'no local path for {repo} - pick the repository on the task, then start it again')
    cwd = str(cwd or repochoice.scratch(tid))
    landing.mark_start(store, tid, cwd)
    return cwd


def workdir(store, tid: int) -> str:
    "The folder a task's agent works in: its checkout where it is coding, else its own folder - made if it is not there yet."
    if (store.get_task(tid) or {}).get('Kind') not in GENERAL_KINDS:
        from . import agentchannels, repochoice
        d = agentchannels.cwd_of(store, tid) or str(repochoice.scratch(tid))
    else:
        from . import outputs
        d = str(outputs.work_folder(int(tid)))
    Path(d).mkdir(parents=True, exist_ok=True)
    return d


def coding_brief(store, tid: int, stranger: bool = False, opening: bool = True) -> str:
    """WHAT A CODING AGENT ON AN AI CARD IS TOLD ABOUT WHERE IT WORKS - the lines a CLI's seed carries (terminal.seed_text): the checkout it
    is in or the repositories to pick from, who else is working there right now, and what they left on the wall. It had the folder's path
    and nothing else. The overlap read is a model call: made as the work opens (`opening`), never on every turn."""
    from . import blackboard as bb, terminal
    cwd = workdir(store, tid)
    said = [terminal.repo_line(store, tid, store.get_task(tid) or {}, cwd=cwd),
            bb.briefing(store, cwd, exclude_tid=tid), bb.wall_text(store, cwd, for_tid=tid)]
    return '\n\n'.join(o for o in said if o)


def provider_options(store) -> list:
    """Every connected CLI tool first - one each, by the tool's own key - then the API/local-model connectors. Never a profile:
    a profile is instructions on whichever brain runs it (the owner, 2026-10-15: "it's models or cli tools only"). Worked out once per page
    read (readonce: a task open asked it 31 times) - a copy each time, callers edit what they get."""
    from .readonce import kept
    return [dict(o) for o in kept(('provider_options', id(store)), lambda: _provider_options(store))]


def _provider_options(store) -> list:
    out = []
    from .clis import name_of
    from . import agents as hub_agents
    for key, conn in hub_agents.connection_brains(store):
        cmd = hub_agents.cli_of(conn, key)
        out.append({'id': f'cli:{key}', 'pick': f'cli:{key}', 'type': 'cli', 'cmd': cmd,
                    'label': name_of(cmd), 'model': conn.get('model') or '', 'connection': True})
    from .readonce import connectors
    for row in connectors(store):
        if row.get('Type') not in llm_mod.AI_TYPES or not row.get('Active'): continue
        if not row.get('HasSecret') and row.get('Type') != 'ollama': continue
        try: cfg = json.loads(row.get('ConfigJson') or '{}')
        except ValueError: cfg = {}
        model = cfg.get('model') or cfg.get('deployment') or ''
        # ...NAMED AS HE KNOWS IT (the owner, 2026-11-24: "HIPAA AI · Codex · gemini-4-hy... - which one?"): the card's own name; the harness
        # that runs its agent (harness.py) is an inner detail, kept apart in `runs_on` for whatever wants to say it
        from . import harness
        on = harness.runs_on(store, f"connector:{row['ConnectorId']}")
        out.append({'id': f"connector:{row['ConnectorId']}", 'connector_id': row['ConnectorId'],
                    'pick': f"connector:{row['ConnectorId']}", 'type': row['Type'],
                    'label': row.get('Name') or row['Type'], 'runs_on': on or '', 'model': model})
    return out


def _card_models(store, o: dict) -> list:
    """Every model AI card `o` can run, its own first - as last listed (llm.connector_models), shaped as a CLI's are. It carried only the one
    its box names, so Dual mode's lists offered one model of a card that has several.
    Not listed yet, or an AI with no card of its own: none, and each picker does what it did."""
    ms = o.get('connector_id') and (llm_mod.connector_models(store, o['connector_id'], for_picker=True) or {}).get('models')
    return [{'id': m, 'label': m} for m in dict.fromkeys([o.get('model'), *ms]) if m] if ms else []


def brain_options(store, keep: str = '') -> list:
    """The brains a general hand-off can choose - one entry per CLI tool that runs here, then the API connectors. A hand-off
    asks which BRAIN runs the job; which PROFILE it is, is a separate question (the 2026-09-16 split)."""
    from . import agents as hub_agents, climodels
    options = provider_options(store)
    by_pick = {o['pick']: o for o in options}
    brains = dict(hub_agents.connection_brains(store))
    # not installed is not a choice - the same rule the coding brain list follows. ONE NAME per CLI, the clis.KNOWN label the task shows
    # once it runs ('gemini' here, 'Gemini CLI' after), and what matters for computer use said with it (2026-10-25): whether its last
    # test said it isn't signed in (its browser presses are held on every AI, gate)
    tests = hub_agents.cli_tests(store)
    out = [{**o, 'agent': o['pick'][4:], 'models': climodels.catalog(o['cmd'])['models'], 'browser': True,
            'signed_out': tests.get(o['pick'][4:]) is False}
           for o in options if o.get('type') == 'cli' and hub_agents.runs_here(brains.get(o['pick'][4:]))]
    options = [{**o, 'browser': False, 'models': _card_models(store, o)} if o.get('type') != 'cli' else o for o in options]
    out += [o for o in options if o.get('type') != 'cli']
    # ...but a pick already in use never vanishes from its own picker. Collapsing five Claude
    # profiles into one entry would otherwise blank the dropdown of a chat running on the fourth.
    if keep and not any(o['pick'] == keep for o in out):
        known = by_pick.get(keep)
        if known: out.insert(0, known)
    return out


def _failed(store, pick: str) -> bool:
    "A `cli:` pick whose CLI failed its test, and that the person did not choose themselves: a task's saved conversation on it is not resumed."
    from . import agents as hub_agents
    p = str(pick or '')
    return p.startswith('cli:') and hub_agents.cli_tests(store).get(p[4:]) is False and not hub_agents.owners_pick(store, p)


REPLY_TOOL_CLIS = ('claude', 'codex')       # the CLIs agenttools.session_args wires Taskuary's tools into on their command line (and over ACP: wired)

def _cli_of_pick(store, pick: str) -> str:
    "The CLI family a `cli:` pick runs - 'codex' - read off the row it launches."
    from . import agents as hub_agents
    row = hub_agents.agent_row(store, str(pick or '')[4:]) or {}
    try: prof = json.loads(row.get('Config') or '{}')
    except ValueError: prof = {}
    return hub_agents.cli_of(prof) or str(pick or '')[4:]              # a pick with no row of its own is named by the pick


def _browser_task(task: dict) -> bool:
    """Does this task drive a browser? A CLI drives it from its shell, an AI card by its browser tools."""
    from . import browserview
    return browserview.wanted(task)


def browser_offered(store, tid: int, pick: str) -> bool:
    """Is Taskuary's browser OFFERED to this task's agent though nobody marked the task for one? Every task of the owner's own on a CLI
    with hands: whether a page is needed is the agent's to see in the work, never a word list's. Not the dock, and not a stranger's
    task - a stranger's words do not get a browser to drive."""
    from . import origin
    if not str(pick or '').startswith('cli:') or not full_hands(store): return False
    from . import browserview
    try:
        task = store.get_task(tid)
        return not browserview.disabled(task) and not is_dock(task) and not origin.stranger(store, tid)
    except Exception as e:
        logger.debug(f'general: browser not offered on task {tid} - {e}'); return False


def browser_card(store, tid: int, pick: str) -> str:
    """Where this task's AI cannot use the browser: ONE CARD, "Run this task on <the AI here that can>" (the owner, 2026-11-25: "it should find a
    way around it") - his press hands the task to it and picks the work up there (server.continue_work). Its line, or that no AI here can."""
    from .capabilities import other_ais
    from . import proposals
    o = next(iter(other_ais(store, pick, clis=True, options=True)), None)
    if not o: return "This AI can't use the browser, and no AI here that can is connected."
    q = proposals.queue(store, int(tid), {'action': 'switch_ai', 'pick': o['pick'], 'ai': o['label']}, 'taskuary', refused=(miss := []))
    if not q: return f"This AI can't use the browser - {miss[0] if miss else 'it was not put to him'}."
    from .selfclose import CARD_TAIL
    return f"This AI can't use the browser; {o['label']} can. Running this task on it: {CARD_TAIL}"


def walk_pick(store, task: dict = None) -> str:
    """Which brain drives a walk when nobody chose one for this task: the Assistant's own
    (concierge.pick), API or CLI - a walk is an assistant action like every other (the owner,
    2026-09-24: "of course use default, so if ai api then use that"). This used to prefer codex BY
    NAME: a choice nobody made and no setting could move.

    A BROWSER task is the exception: it needs hands, and only a CLI can run agent-browser (a repeat
    workflow on the API brain answered "cannot be done from here", 2026-09-15). It keeps the
    Assistant's brain when that is a CLI, else takes the default CLI."""
    from . import agents as hub_agents, concierge
    pick = concierge.pick(store)
    if pick.startswith('cli:') or not _browser_task(task): return pick
    # the default CLI, else a READY one (agents.ready_brains) - never simply the first connected, which may be one never signed in
    want = hub_agents.default_pick(store)
    if want.startswith('cli:'): return want
    return next((f'cli:{k}' for k in hub_agents.ready_brains(store)), '')


def _unset_gateway(store, pick: str) -> bool:
    "A `connector:<id>` pick on a PICKED_ONLY card that no brain setting names now: a job's AI, or a level's in AI routing or its backup."
    from . import agents, brainroute
    if not str(pick).startswith('connector:'): return False
    c = next((c for c in store.list_connectors() if f"connector:{c['ConnectorId']}" == pick), None)
    if not c or c['Type'] not in agents.PICKED_ONLY: return False
    return pick not in {str(store.get_setting(k) or '').strip() for k in agents.BRAIN_SETTINGS} | {p for v in brainroute._levels(store).values() for p in (v['pick'], *v['backups'])}


def default_pick(store, task: dict = None, level: bool = True) -> str:
    """Which provider the chat would use if nobody chose one - the SAME reading start_session makes.

    The workspace used to default its picker to providers[0], and provider_options lists CLIs first,
    so a general task with no session nominated a CODING agent and posted that as its pick. The
    server's own answer prefers an API brain and only falls back to a CLI when there is none.

    ...except on a walk-through, where start_session overrides that with walk_pick - and this did
    not, so the strip named the API brain while codex was driving the browser, and the owner's first
    typed reply would have handed the walk to a brain that cannot click (the owner, 2026-09-14)."""
    return opening(store, task, level)[0]


def opening(store, task: dict = None, level: bool = True) -> tuple:
    """(pick, model, why) a general task's session opens on when nobody steers it - ONE answer for the session (GeneralSession) and for the
    task's header (server: defaultPick): they read it two ways, so the header named the General agent card while the session opened on
    the AI set for this level of work, or resumed a conversation the header had set aside. None for the model: the AI's own; `why` 'saved', 'walk', 'level' or 'card'.
    `level` False for the router's fixed answer (brainroute._fixed), which steps up to the level's AI itself. 'off:<pick>': a stand-in for that AI."""
    task = store.get_task(int(task)) if task is not None and not isinstance(task, dict) and str(task).isdigit() else task
    saved = store.saved_session((task or {}).get('TaskId')) or {}
    # a saved pick is the owner's own choice of BRAIN and nothing about the role contradicts it:
    # the role no longer nominates a provider, so there is nothing left to reconcile it against
    # ...but never a gateway card no job is set to any more (agents.PICKED_ONLY): a session started while HIPAA AI was wrongly the
    # general agent's brain kept every later turn on it after the setting was put back (the owner, 2026-11-09: "we changed it back");
    # nor a CLI whose test failed and that he did not choose (_failed); nor an AI that is off now (brainroute.down): the router's stand-in opens
    # ...and a conversation a stand-in ran is its own AI's (StoodFor): kept as the conversation's, it ran the task on the stand-in for good,
    # unsaid, long after his own AI was on again (the live app, 2026-12-09: a default of Codex, a task on Claude two days after one failed test)
    from . import brainroute
    can = lambda p: not _unset_gateway(store, p) and not _failed(store, p) and not brainroute.down(store, p)
    current, back = saved.get('Pick'), saved.get('StoodFor')
    # ...and a subscription's conversation leaves it for nothing he did not name: it opens on the subscription it began on once that is on
    # again, else where it stands - never on an API card it had covered for
    own = lambda p: bool(p) and brainroute.subscription(store, p)
    if own(current) or own(back):
        p = back if own(back) and can(back) else current
        if not can(p):
            # ...off now, with a backup he named: that one opens and says so, and his own takes the task back (_steer)
            to = next((b for b in brainroute.backups(store) if b != p and can(b) and (b.startswith('cli:') or not _browser_task(task))
                       and any(o['pick'] == b for o in provider_options(store))), '')
            if to: return to, None, f'off:{p}'
        return p, (saved.get('Model') if p == current else None) or None, 'saved'
    p = back or current
    if p and can(p):
        if any(o['pick'] == p for o in provider_options(store)): return p, (saved.get('Model') if p == saved.get('Pick') else None) or None, 'saved'
    # The header and the worker must agree even before a scheduled run starts.
    if (task or {}).get('Source') == 'workflow':
        from . import workflows
        cfg = workflows.cfg_of(workflows.source_of(store, task))
        if str(cfg.get('model') or '').strip():
            b = workflows.brain(store, cfg, task)
            return b['pick'], b['model'], 'workflow'
    # ...and the same is true of any task with a BROWSER, whoever opened it. A workflow's repeat run
    # carried its browser and its brief and answered "opening the secure area cannot be done from
    # here", because the quick API brain this falls back to has no shell to run agent-browser in
    # (2026-09-15). What needs hands takes the pick that has them.
    if str((task or {}).get('SourceRef') or '') == SETUP_REF or _browser_task(task):
        walk = walk_pick(store, task)
        if walk: return walk, None, 'walk'
    # ...a first start nobody steered opens on the AI the owner set for this task's level in AI routing (brainroute.by_level), or on the one
    # that stands in for an AI that is off
    if level and task and not is_dock(task) and (lp := brainroute.level_pick(store, 'general', task)):
        return lp[0], lp[1] or None, f'off:{lp[2]}' if lp[2] else 'level'
    return _selected(store)[0], None, 'card'


def heal_stand_ins(store) -> int:
    """A CONVERSATION SAVED BEFORE ITS STAND-IN WAS MARKED (StoodFor): its last word on the AI it runs on - the note a stand-in's first turn
    files (_steer: "Running on <it> - <his AI> ..."), with no "is on again" after it - names the AI it stood in for. Once, at start: every
    other such row is its own AI's. Returns how many it gave back."""
    from . import brainroute, sessionrecord
    rows, n = store._rows('SELECT TaskId, Pick FROM session_resume WHERE StoodFor IS NULL'), 0
    picks = [o['pick'] for o in provider_options(store)]
    for r in rows:
        last = store._rows('SELECT Body FROM comment WHERE TaskId=? AND Actor=? AND (Body LIKE ? OR Body LIKE ?) ORDER BY CommentId DESC LIMIT 1',
                           (r['TaskId'], sessionrecord.NOTE_ACTOR, 'Running on %', '% is on again - the agent runs on it.'))
        head = f"Running on {brainroute._said(store, r['Pick'])} - "
        b = str(last[0]['Body']) if last else ''
        was = next((p for p in picks if p != r['Pick'] and b.startswith(f'{head}{brainroute._said(store, p)} ')), '') if b.startswith(head) else ''
        store._exec('UPDATE session_resume SET StoodFor=? WHERE TaskId=?', (was, r['TaskId'])); n += bool(was)
    return n


def _selected(store, connector_id=None, model=None, pick=None) -> tuple[str, str, str]:
    options = provider_options(store)
    explicit = bool(pick or connector_id is not None or model)
    from . import agents as hub_agents
    wanted = str(pick or (f'connector:{connector_id}' if connector_id else '') or '')
    if wanted and ':' not in wanted and wanted.isdigit(): wanted = f'connector:{wanted}'
    # ...nobody steered it: the General agent card, read by the one resolver (agents.resolve_brain) - blank = the default brain, as everywhere
    if not wanted: wanted = hub_agents.resolve_brain(store, 'general')
    if not wanted:
        # API/local connectors answer in-process and are dramatically quicker than launching a
        # coding CLI. Prefer that native path for chat; the owner can persist a CLI choice when
        # they need its tools.
        native = next((o for o in options if o.get('type') != 'cli' and not _unset_gateway(store, o['pick'])), None)
        if native: wanted = native['pick']
    # what was asked for, else ONLY an AI that is ready - a connector, or a CLI that starts here and did not fail its test
    # (agents.ready_brains). It used to be options[0]: the first CLI connected, which was claude on a machine where the
    # person had set up Codex, and every researcher task started on a claude that was signed out (2026-10-21).
    ready = {f'cli:{k}' for k in hub_agents.ready_brains(store)}
    from .brainroute import subscription
    if subscription(store, wanted) and not any(o['pick'] == wanted for o in options):
        return wanted, wanted, model or ''
    choice = next((o for o in options if o['pick'] == wanted), None) \
        or next((o for o in options if (o.get('type') != 'cli' and not _unset_gateway(store, o['pick'])) or o['pick'] in ready), None)
    if not choice: return '', '', model or ''
    from . import aidefaults
    # ...the card's saved model only on the brain it was saved for (aidefaults.model_on): a Claude name is never handed to Codex
    saved_model = aidefaults.model_on(store, 'assistant_model', choice['pick']) if not explicit else ''
    # ...and so is a model asked for, or a saved conversation's: a pair that does not belong together runs the brain's own (aidefaults.runs)
    return choice['pick'], choice['label'], aidefaults.runs(store, choice['pick'], model) or saved_model or choice['model']


# A MODEL IS CHOSEN ONLY WHEN THE OWNER PICKED IT (2026-11-06): a session carried its CLI's own default model ("default ·
# claude-opus-5-5" in the picker) to the router as if picked, and brainroute.choose took any model as "you chose it" - so Auto never
# put a quick task on the light gear nor a hard one on the strong. The pick's own model and the general card's are nobody's choice;
# a session saved before this carries one of them as its Model, and it pins nothing either.
def own_models(store, pick: str) -> set:
    "The models `pick` runs when nobody chose one: its CLI connection's or AI card's own, and - on the general card's AI - that card's."
    if not pick: return set()
    o = next((o for o in provider_options(store) if o['pick'] == pick), None)
    card = _selected(store)
    return {m for m in ((o or {}).get('model'), card[2] if card[0] == pick else '') if m}


def his_ai(store, tid) -> tuple:
    """(pick, model) he chose for this task in a prompt box, ('', '') where he chose none (the owner, 2027-01-01: "make sure the pick actually works"):
    a model that is also its AI's default read as nobody's choice and the router ran another, and an AI some level names was moved off it."""
    s = store.saved_session(int(tid)) if str(tid or '').isdigit() else None
    try: p, m = json.loads((s or {}).get('Picked') or '["",""]')[:2]
    except (TypeError, ValueError): return '', ''
    return p, m


def next_ai(store, tid) -> dict:
    """{pick, model} he chose while its agent was working, {} for none: the turn at work ends on the AI it began on, and his next prompt goes to this one
    (the owner, 2027-01-01: "does it change the model mid stream or nly for next prompt? probably should be the latter..")."""
    try: got = json.loads((store.saved_session(int(tid)) or {}).get('Picked') or '[]')[2:]
    except (TypeError, ValueError): got = []
    return {'pick': got[0], 'model': got[1]} if len(got) == 2 else {}


def chosen_model(store, pick: str, model, tid=None) -> str:
    "`model` when the owner picked it for this task (the picker, Run another agent) - '' when it is only `pick`'s own default."
    m = str(model or '').strip()
    return m if m and his_ai(store, tid) == (pick, m) else '' if not m or m in own_models(store, pick) else m


def his_model(store, tid, model, saved: bool = False):
    """`model` as it reaches task `tid`'s agent - None where it is no pick of his, and the session keeps what it holds. From a line or a press:
    none named, or the model its last turn ran on (aiusage.ran_model) - the picker shows that and every line posts it back; taken as his, the
    router's level for one turn was pinned as "you chose it" and saved, and each turn the level moved began a fresh conversation (a live
    task, 2026-12-02). From its saved conversation (`saved`): a model the router itself ran this task's agent on by a level rule - such a
    pin, kept before this - so the router runs the level again."""
    m = str(model or '').strip()
    if not m or not str(tid or '').isdigit() or his_ai(store, tid)[1] == m: return m or None
    from . import aiusage
    if not saved: return None if m == aiusage.ran_model(store, tid) else m
    try: rs = store.brain_routes(int(tid), limit=40)
    except Exception: rs = []
    return None if any(m in (r.get('Model'), r.get('Ran')) for r in rs if aiusage.is_run(r) and r.get('Rule') not in ('you chose it', 'fixed')) else m


# The reason a general agent gives when there is nothing to run it on - said as it is, naming no AI the person does not have.
NO_AI = 'No AI is connected'


def _split(store, tid: int) -> tuple[list, list]:
    "The task's chat as (before the current run, the current run), split at the last RUN_TYPE row if there is one."
    from .selfclose import report_of
    rows = store.list_comments(tid, internal=True)
    at = max((i for i, c in enumerate(rows) if c.get('ActorType') == RUN_TYPE), default=-1)
    # ...an answer filed as a quick call's raw object reads back as its report, wherever the chat is read: the pane, the next turn, the close-out
    said = lambda c: {**c, 'Body': report_of(c.get('Body'))} if c.get('ActorType') == ASSISTANT_TYPE else c
    chat = lambda rs: [said(c) for c in rs if c.get('ActorType') in (USER_TYPE, ASSISTANT_TYPE)]
    return chat(rows[:at + 1]), chat(rows[at + 1:])


def chat_rows(store, tid: int, run: bool = False) -> list:
    "Every chat turn on the task - or, with `run`, only the current run's (new_run)."
    before, now = _split(store, tid)
    return now if run else before + now


def _as_messages(rows) -> list:
    return [{'id': f"comment-{c['CommentId']}",
             'role': 'assistant' if c.get('ActorType') == ASSISTANT_TYPE else 'user',
             'content': [{'type': 'text', 'text': his_line(c)['text'] if c.get('ActorType') != ASSISTANT_TYPE else c.get('Body') or ''}],
             'createdAt': c.get('CreatedAt'), **({'brief': True} if is_brief(c) else {}), **({'line': c['LineId']} if c.get('LineId') else {})} for c in rows]


def history(store, tid: int) -> list:
    "The current run's conversation: what the pane shows and the next turn continues."
    return _as_messages(chat_rows(store, tid, run=True))


# WHAT CAME IN IS SAID IN ITS SENDER'S WORDS (the overnight run, 2026-11-03): a turn carried on by new mail is Taskuary's brief - the
# news, then Resume's words - and the second mail of a thread was readable only inside the folded "Taskuary's instructions". On the
# pane a brief after the run's first turn carries the mail that JOINED the task between the turn before it and it, each by its sender.
# Joined, not stored: a mail read in while the agent worked waits for triage, and is put on the task after the turn it arrived during
# ...the OWNER'S OWN reply on the thread too (Direction 'out', or a sent mail read as 'context'), marked `own`: the chat draws it as theirs, on
# the right (the owner, 2026-11-05: "i saw you reply" - their answer sent outside Taskuary never showed in the chat at all)
# ...its route looked up by the message (`+r.TaskId`: never by the task's index - SQLite took it, and a 2,000-line chat read every route of the
# task for each of its messages, 0.5 s a read; the load run, 2026-11-24)
JOINED = ("SELECT m.*, MAX(m.CreatedAt, IFNULL((SELECT MAX(r.CreatedAt) FROM route r WHERE r.MessageId=m.MessageId AND +r.TaskId=m.TaskId), '')) AS JoinedAt, "
          "(IFNULL(m.Direction,'in')='out' OR m.Status='context') AS Own "
          "FROM message m WHERE m.TaskId=? AND m.Status NOT IN ('history','skipped') "
          "AND IFNULL(m.Channel,'')<>'report' ORDER BY JoinedAt, m.MessageId")


def went_from_here(store, tid: int):
    "A test for a message on task `tid`: is it a reply Taskuary sent on the owner's press, come back from their Sent folder? (its opening words)"
    from .channels import own_words, by_card
    # ...the row a card's send wrote is its card's by its mark (channels.record_sent), whatever the card's kind (walk 15: an agent's email card,
    # a slot, is no sent_reply - its send drew twice); an older copy by the receipts it is filed by (channels.ingest_own_message's `ours`)
    # ...each reply's opening words read once (channels._same_words), never again for every message it is held against
    sent = {own_words(str(x.get('FinalText') or x.get('DraftText') or '')) for x in store.sent_replies(task_id=int(tid))}
    return lambda x: by_card(x) or (w := own_words(x.get('OwnText') or x.get('BodyText') or '')) != '' and w in sent

# THE OWNER'S HAND-OFF (Hand it to a person, server.handoff) is his send card - the agent's next turn hears it went as every send is heard
# (the owner, 2026-11-08: it was never told, so it could draft the answer to someone the task had already been handed to)
# ...AND EVERY OTHER PRESS THE OWNER MADE on the task since the agent last answered (the owner, 2026-11-08): Remind me, Watch it, Change,
# Reopen, a send or a take-back on its cards, a share - read off the audit chain and the reviews, one line each. Words for the presses the
# agent must read right; any other owner press is said by its own name
# ...each said in the owner's voice, so one phrase serves both: "You set a reminder for ..." on the page, "set a reminder for ..." to the agent
# ...Remind me says what it did and where the task is now, as Send and close does (the owner, 2026-11-10: "it should show reminded for now")
PRESSES = {'remind': lambda d: f"set a reminder for {clock_of(d.get('to'))} - put away until then" if d.get('to') else 'took the reminder off',
           'watch': lambda d: 'chose Watch it - it is under Watching until the thread moves', 'unwatch': lambda d: 'stopped watching it - it is back under Tasks',
           'stopped_turn': lambda d: 'stopped the agent',       # the x on a turn at work (stop_turn)
           'run_stopped': lambda d: 'stopped what its card kept running',      # Stop on a held command's card (serve.stop)
           # ...who does it, changed to an agent (server.update_task): the change wrote no row of its own, and the task said only what the
           # change taught - "You routing learned." (the owner, 2026-11-11)
           'ai_switched': lambda d: f"handed this to {d.get('to') or 'another AI'}",     # the AI picked at the task's head (server._take_ai)
           # ...and his switch of how it asks, gone since 2026-12-28: a chat that has the line keeps it (locked rule 10)
           'yolo_on': lambda d: 'switched this task to Runs without asking', 'yolo_off': lambda d: 'switched this task to Asks first',
           'handed_to_agent': lambda d: f"handed it to {_kinds.worker(d.get('to')) or 'an agent'}",
           'priority': lambda d: f"changed its priority from {d.get('from')} to {d.get('to')}",
           'handoff': lambda d: f"put up a card handing this to {d.get('to')} by {d.get('channel')}", 'reopened': lambda d: 'reopened it',
           'split_into_task': lambda d: f"split part of it off as its own task: {d.get('title') or ''}".rstrip(': '),
           'set_repo': lambda d: 'changed where its code lives', 'set_workstream': lambda d: 'changed its profile',
           'not_coding': lambda d: 'said it is not coding work', 'funnel_later': lambda d: 'put it for later',
           'close_from_assistant': lambda d: 'marked it done',      # every surface's close (concierge.close_task) writes this one row
           # ...an older press's row (Redraft on a task an agent worked): read as it was, in a chat that holds one
           'redraft_asked': lambda d: 'asked the agent to write the reply again' + (f': "{d["said"]}"' if d.get('said') else ''),
           # ...a Send and close that sent and did not close (concierge.close_after_send): it read "You send kept open." on the page and to the agent
           'send_kept_open': lambda d: f"asked to close it with that send - it stays open: {'; '.join(d.get('kept') or []) or 'something on it still waits'}",
           # ...and the press that LANDED it: with no phrase of its own the line read "You landed." (agent walk 2, 2026-11-10)
           'landed': lambda d: f"pressed {_land_how(d)} on the agent's work - it went through" + (f" ({d['sha'][:7]})" if d.get('sha') else ''),
           # ...and one the remote or git REFUSED (landing.land): kept as their press, so the card's failure outlives its answer
           # ...said by its reason line (say.owner): git's raw output under it read as his own words in the chat
           'land_refused': lambda d: _say({'kind': 'land_refused', 'how': _land_how(d), 'why': d.get('why')}),
           # ...and the task's own Publish (server /land), which writes ci's rows in their name: "You pr opened." (the stress round, 2026-11-10)
           'pr_opened': lambda d: f"opened draft pull request {d.get('repo')}#{d.get('number')}",
           'pushed_direct': lambda d: f"pushed {plural(int(d.get('commits') or 0), 'commit')} straight onto {d.get('base') or 'the default branch'}"
                                      + (f" ({str(d['sha'])[:7]})" if d.get('sha') else ''),
           # ...one of the task's emails let go (slots.drop), by who it was to - drafted or not (the agent walk, 2026-11-09: told "turned down
           # rv3", or nothing, the agent went on saying the dropped one "waits for Send")
           'slot_dropped': lambda d: f"dropped the {'email' if d.get('kind', 'email') == 'email' else d.get('kind') + ' message'} to {d.get('to') or 'them'} - it will not be sent",
           'offer': lambda d: f"accepted the offer: {_cut(' '.join(str(d.get('offer') or '').split()), 200)}".rstrip(': '),
           # ...an APPROVED HELD STEP is the owner's press too, said with what it did (the owner, 2026-11-09: "once i approve it should say sent")
           'shell_act_done': lambda d: f"approved: {_held_what(d)} - " + (READ_ALLOWED if d.get('reads') and not d.get('command') else f"it ran: {d['said']}" if d.get('said') else 'it ran'), 'browser_act_done': lambda d: f"approved: {_held_what(d)} - it ran on the page",
           'desktop_act_done': lambda d: f"approved: {_held_what(d)} - it ran", 'browser_act_refused': lambda d: 'approved it - the page did not take it',
           # ...and a step the agent handed them ON ITS PAGE - a captcha, the last button of a checkout: the page moved on, or they pressed Done
           'browser_act_pressed': lambda d: _on_page(d),
           # ...but A SIGN-IN OF THEIRS is no line of the chat: it is said on the card of the step it served (pagestep.fact) - as a line it stood
           # under that card while it still waited, before his I'm done (the recorded re-walk, 2026-12-02: "You signed in to localhost")
           # ...AND EVERY OTHER PRESS OF THEIRS THAT HAD NO WORDS (the stress round, 2026-11-10): with none it is said by its audit row's
           # bare name, and the chat read "You check back cancelled.", "You merged from task.", "You split from task." on the task a
           # break-out made, "You dispatch cancel."
           'check_back_cancelled': lambda d: f"took off the check-back{' - ' + _cut(' '.join(str(d['what']).split()), 160) if d.get('what') else ''}",
           'merged_from_task': lambda d: f"merged {_ref(d.get('from_task'))} into this task", 'merged_into_task': lambda d: f"merged this task into {_ref(d.get('into'))}",
           'split_from_task': lambda d: f"made this task from part of {_ref(d.get('from_task'))}",
           # ...and Try again under a turn that stopped (again): his press, a line where he made it as every press is
           'try_again': lambda d: 'pressed Try again on the turn that stopped part-way',
           'dispatch_retry': lambda d: 'pressed Retry on its start', 'dispatch_cancel': lambda d: 'cancelled its queued start',
           # ...a file he put on a reply card (verdicts._attach), by the name it has in the task's folder - where the agent's attach finds it
           'reply_file_attached': lambda d: f"attached {d.get('name') or 'a file'} to the reply",
           'outbox': lambda d: f"started a message to {_to(d)}", 'task_email': lambda d: f"started an email to {_to(d)}",
           'land_review_revert': lambda d: f"reverted part of the agent's change in {', '.join(d.get('files') or []) or 'its files'}",
           'strong-again': lambda d: 'asked for it again on the strong model', 'filed_not_work': lambda d: 'filed a message on it as not work',
           'origin_raised': lambda d: 'trusted the sender', 'use_repo': lambda d: 'changed where its code lives',
           'not_a_task_delete': lambda d: 'said it is not a task', 'not_mine_delete': lambda d: 'said it is not for them',
           'archived_not_deleted': lambda d: 'asked to delete it - it was closed and kept'}
def _ref(tid) -> str:
    from .store import task_ref
    return task_ref(int(tid)) if str(tid or '').isdigit() else 'another task'
def _to(d) -> str: return ', '.join(map(str, x)) if isinstance(x := d.get('to'), (list, tuple)) and x else str(d.get('to') or 'someone')
def _land_how(d) -> str:
    from .landing import HOW
    return HOW.get(d.get('how'), 'the button')
def _on_page(d) -> str:
    site, btn = d.get('site') or 'the page', d.get('btn')
    from .browserview import TURN_DONE
    # ...WHAT HE DID, never what it made true (the walk, 2026-11-22: "the step on Payment is finished" over a card form left empty - I'm done is a
    # press, not a fact about the page; the agent is told to go on from the page as it is)
    if d.get('by') == 'done': return f"pressed {TURN_DONE}: {btn} on {site} is pressed" if btn else f"pressed {TURN_DONE} on {site}"
    return f'pressed {btn} on {site}' if btn else f'did the step on {site}'
def _held_what(d) -> str: return _cut(' '.join(str(d.get('about') or d.get('what') or '').split()), 120) or 'the held step'
# ...and what it said back, kept with the line: its link, the command folded under it
HELD_DONE = ('shell_act_done', 'browser_act_done', 'desktop_act_done')
# 'reopen' records why. Only the store's 'reopened' transition is a user-visible press.
QUIET = {'reopen', 'chat', 'continue', 'continue-work', 'continue-session', 'create', 'judged', 'kind_by_typing', 'reopened_by_typing',
         'waitroom_image', 'stay_open', 'funnel_pin', 'worker_answer',       # the turn itself, or said by it (an answer is their bubble, or its card's line)
         'browser_act_not_pressed',      # nothing was pressed: the agent hears it from Taskuary (browsergate.not_pressed), or with their own words
         # ...their own typed line on its way to the agent, and where a task came from: the turn, and the task, say those already
         'waitroom_add', 'waitroom_add_many', 'agent_channel_tell', 'continue_assistant_dock', 'create_from_meeting', 'mine', 'note',
         'archive_assistant_dock', 'purge_dropped', 'reason_held', 'reason_message',     # Taskuary's own housekeeping, written in the owner's name
         'closed_out'}                   # the close-out's card says it went (proposals.closed_out): it read "You closed out."
def clock_of(at) -> str:
    from .continuity import clock
    return clock(str(at))
def _detail(r):
    try: d = json.loads(r.get('Detail') or '{}'); return d if isinstance(d, dict) else {}
    except ValueError: return {}
def _say(e) -> str:
    from . import say
    return say.owner(e)
def _signed_in(d) -> str:
    from . import words
    return _say({'kind': 'signin', 'site': d.get('site'), 'ok': d.get('ok'), 'signup': d.get('signup') or d.get('why') == 'signed up',
                 'saved': d.get('saved'), 'where': words.name('signins'), 'how': d.get('how')})
def presses(store, tid: int, since: str = '') -> list:
    "The owner's presses on task `tid` after `since`, oldest first: [(audit id, at, what)] - its own and its shares."
    from .processing_unread import OWNER_ACTORS
    who = ','.join('?' * len(OWNER_ACTORS))
    # ...ONLY A ROW THAT HAS WORDS (the owner, 2026-11-11: "You routing learned."): one without was said by its bare name, so any bookkeeping
    # written as the actor it was handed (routingmemory.learn_correction) stood in the chat as a sentence of theirs that is none
    rows = store._rows(f"SELECT * FROM audit WHERE EntityType='task' AND EntityId=? AND Actor IN ({who}) AND CreatedAt>? ORDER BY Id", (tid, *OWNER_ACTORS, since or ''))
    # ...A REOPEN HIS TYPED LINE MADE IS SAID BY THAT LINE (QUIET's reopened_by_typing, reopen): the store's own `reopened` row, written by the same
    # write, stood as "You reopened it" right above his line, a frame after the line was drawn (the Continue round, 2026-11-18)
    # ...by the row his typing wrote with it, the next of its kind, whatever another thread wrote between them in that second
    pair = ('reopened', 'reopened_by_typing', 'reopen')
    history = [r for r in rows if r['Action'] in pair]
    actions = [None] + [r['Action'] for r in history] + [None]
    typed = {r['Id'] for i, r in enumerate(history, 1) if actions[i] == 'reopened'
             and actions[i-1] != 'reopen' and 'reopened_by_typing' in (actions[i-1], actions[i+1])}
    out = [(r['Id'], r['CreatedAt'], PRESSES[r['Action']](_detail(r)),
            *((_held_result(_detail(r)),) if r['Action'] in HELD_DONE else ()))
           for r in rows if r['Action'] in PRESSES and r['Id'] not in typed and not _detail(r).get('review')]   # a card's own act: said by its card (proposals.execute)
    out += [(r['Id'], r['CreatedAt'], f"shared it ({r['Action']})") for r in store._rows(
        f"SELECT * FROM audit WHERE EntityType='share' AND Actor IN ({who}) AND CreatedAt>? ORDER BY Id", (*OWNER_ACTORS, since or ''))
        if _detail(r).get('task') == tid]
    return sorted(out, key=lambda x: x[0])
def _held_result(d) -> dict:
    import re
    url = (re.search(r'https?://\S+', str(d.get('said') or '')) or [''])[0].rstrip('.,)')
    return {k: v for k, v in (('url', url), ('command', str(d.get('command') or ''))) if v}
def press_lines(store, tid: int) -> list:
    """EACH PRESS IS AN EVENT IN THE CHAT (the owner, 2026-11-08: "You handed this to Erin by email"), drawn by the page as a quiet line, never
    a bubble and never a turn: the agent hears them as events (events.audited). An approved held step carries what it gave back
    (`result`: its link, the command) - the card that asked turns into this line (the owner, 2026-11-09: "same as email: when you hit send")."""
    # ...but an approved held step is its CARD in the turn, pressed (the owner, 2026-11-09: "leave the approval card in the agent turn as well
    # with approved") - and stays so after the owner writes again ("compact the land": it gave way to this line), drawn there (TaskPage
    # turnCards), so never a second time as a line
    # ...AND A PRESS ON THE WORK'S CARD IS SAID BY THAT CARD (the owner's rules, part 4; the card gallery, 2026-11-25: "✓ Pushed - Pushed 1 commit
    # to origin/master" on the card and "You pressed Push on the agent's work - it went through" under it): where the card is drawn it stays
    # in its turn, pressed, so its press is no line besides. Its agent hears it as before (events.audited)
    from . import landing
    carded = {r['Id'] for r in store._rows("SELECT Id FROM audit WHERE EntityType='task' AND EntityId=? AND Action='landed'", (tid,))} if landing.shown(store, tid) else set()
    # ...his switch of how it asked settles no card: the one that waits still holds what comes under it (chatlog.waits_from)
    stay = {r['Id'] for r in store._rows("SELECT Id FROM audit WHERE EntityType='task' AND EntityId=? AND Action IN ('yolo_on','yolo_off')", (tid,))}
    own = [{'id': f'press-{i}', 'role': 'user', 'press': True, 'content': [{'type': 'text', 'text': f'You {what}.'}], 'createdAt': at, **({'stay': True} if i in stay else {})}
           for i, at, what, *x in presses(store, tid) if not x and i not in carded]
    return sorted(own + agent_set(store, tid), key=lambda m: int(m['id'].split('-')[1]))        # as they happened: one audit chain numbers both
# ...and WHAT THE AGENT SET FOR THEM BY TOOL is a line at its time too (the agent walk, 2026-11-09: a reminder it set stood nowhere on the page
# but in its own prose) - the page's alone: its own act is never told back to it
AGENT_SET = {'remind': lambda d: f"Reminder set for you: {clock_of(d.get('to'))}" if d.get('to') else 'Your reminder was taken off'}
def agent_set(store, tid: int) -> list:
    from .processing_unread import OWNER_ACTORS
    rows = store._rows(f"SELECT * FROM audit WHERE EntityType='task' AND EntityId=? AND Action IN ({','.join('?' * len(AGENT_SET))}) "
                       f"AND Actor NOT IN ({','.join('?' * len(OWNER_ACTORS))}) ORDER BY Id", (tid, *AGENT_SET, *OWNER_ACTORS))
    return [{'id': f"set-{r['Id']}", 'role': 'user', 'press': True, 'content': [{'type': 'text', 'text': f"{AGENT_SET[r['Action']](_detail(r))}."}],
             'createdAt': r['CreatedAt']} for r in rows]
def _last_answer(store, tid: int) -> str:
    """When task `tid`'s agent last answered - a chat's filed answer, or a turn's end on its worker record, which a coding agent's turn leaves
    in place of one: told from the answers alone, a coding agent heard none of what the owner pressed (the audit, 2026-11-10). '' before any."""
    at = lambda sql, *a: (store._one(sql, (tid, *a)) or {}).get('at') or ''
    return max(at('SELECT MAX(CreatedAt) AS at FROM comment WHERE TaskId=? AND ActorType=?', ASSISTANT_TYPE),
               at("SELECT MAX(CreatedAt) AS at FROM worker_event WHERE TaskId=? AND Kind='turn_end'"))
# ...and one a restart cut while it ran (verdicts.cut_acts): it MAY have gone - never "nothing of it was done", never done again unasked
ACT_CUT = 'Cut short when Taskuary restarted while this ran - it may have been done. Check before pressing it again.'
# WHAT A PRESS DID IS ITS CARD'S EVENT (events.card): the wake of a press whose call is gone (verdicts.told) carries no words of its own
FOLLOW_UP = ''
# ...ONCE: his press reaches here only where its card's row read no call waiting (verdicts.told), and that press wrote it answered
# ...AND WHAT IS SAID WHILE THAT WAKE IS STILL STARTING RIDES IN IT (the held-steps round, 2026-11-18): two cards pressed a few seconds apart on a
# resting agent - the second press found its answer already woken, no session up yet to queue for, and its words went nowhere: the task said
# "No agent is running on this task to tell" while one was starting, and the turn that started answered past the press, so it was never said
_STARTING: dict = {}                     # task -> [(words, heard)] for the wake now starting
_WAKE_LOCK = threading.Lock()
def _last_said(store, tid) -> dict | None:
    "The agent's newest answer comment on task `tid`, or None."
    return next((c for c in reversed(store.list_comments(int(tid), internal=True)) if c.get('ActorType') == ASSISTANT_TYPE), None)


# a thread's body run in a context of its own: what it sets (origin.OWNER_SPEAKS) never outlives it where a road runs it in place (Windows CI,
# 2026-11-24: an inline thread left "his press" set, and a later turn Taskuary began on a stranger's task was not held)
def _own_context(f): return lambda: contextvars.copy_context().run(f)
def follow_up(store, tid, actor: str = 'owner', said: str = '', heard=None, cut: bool = False, his: bool = True, failed=None, brief: bool = False, wait: bool = False) -> bool:
    """Start one turn on task `tid` after an answer of its agent's own, `said` its prompt. True when one was started, or `said` joined one
    starting. `heard()` runs once the prompt is in - never for a start that failed. `cut`: a turn of its agent that never answered counts
    too (a restart took it at its card - verdicts.told)."""
    last = _last_said(store, tid) or cut and {'CommentId': -int(tid)}
    if not last: return False
    with _WAKE_LOCK:
        if int(tid) in _STARTING: _STARTING[int(tid)].append((said, heard)); return True
        _STARTING[int(tid)] = [(said, heard)]
    @_own_context
    def go():
        from . import origin
        origin.OWNER_SPEAKS.set(his)            # ...his press begins it, a turn of his (send_prompt) - on this thread alone; a mail's is not `his`
        got = None
        try:
            ses = start_session(store, int(tid), actor=actor)
            with _WAKE_LOCK: got = _STARTING.pop(int(tid), None) or [(said, heard)]
            # ...HEARD AS ITS AI IS ASKED, once: send_prompt is the whole turn, and a post pressed for the browser read "Handing it over" until it ended
            marks = [h for _w, h in got if h]
            def began():
                while marks:
                    try: marks.pop(0)()
                    except Exception as e: logger.warning(f'task {tid}: the follow-up began, its mark was not kept - {e}')
            words = [got[0][0] or FOLLOW_UP, *(w for w, _h in got[1:] if w)]
            told_live(store, int(tid), ses, '\n\n'.join(words), actor=actor, as_owner=False, echo=False, on_ask=began, **({'brief': True} if brief else {}))
            began()                       # ...with nothing left to say, a turn had told it already
        # ...a wake that never started woke nobody: the owner's next press on that answer starts it (it was once per answer even so, and
        # every later press was silent - the spine audit, 2026-11-09)
        except Exception as e:
            # Preserve every prompt joined to this start, even if it failed before taking the queue.
            if got is None:
                with _WAKE_LOCK: got = _STARTING.pop(int(tid), [(said, heard)])
            logger.warning(f'task {tid}: the follow-up after a press did not start - {e}')
            for words, _ in got: _through(store, tid, words); untold(store, tid, words, e)
            if failed and not isinstance(e, Stopped): failed(e)
            return
        finally: turnend.unstart(store, tid, handed=True)
    # ...AT WORK FROM HERE, on its turn's row, before its session is up (rule 4: never a beat where a turn is owed and nothing shows it)
    # Each prompt holds its own handoff while the next worker can already be starting.
    turnend.start(store, tid, handed=True)
    if wait: go()
    else:
        try: threading.Thread(target=go, daemon=True, name=f'follow-up-{tid}').start()
        except Exception:
            # No worker will collect the prompt or release the start. Let the caller report the failure.
            with _WAKE_LOCK: _STARTING.pop(int(tid), None)
            turnend.unstart(store, tid, handed=True)
            raise
    return True
# AN APPROVAL WAKES THE AGENT THAT SET IT UP (the owner, 2026-11-09: "when you hit approve the agent continues and says what it did and what
# the next steps are"): every press that sends or runs what an agent set up - a card's Post, a Send, a merge - is handed to it as Taskuary's
# words, never the owner's line. A held step tells its own agent (browsergate._tell), in its own words, by the same road (to_agent); a
# landing its own (landing._landed)
# ONE ROAD INTO THE AGENT (one road per decision, #10): his line, Taskuary's notes, a press's result, an answer to what it asked, a browser
# hand-over closed, a sign-in done each woke the agent their own way - a chat told by the waiting room's 10-second clock after one road and
# at once after another. Every input to a task's agent now goes through to_agent: who it is from, what it is, and whether to wake it now
FROM = ('owner', 'taskuary', 'sender')
def to_agent(store, tid: int, said: str, actor: str = 'owner', heard=None, *, frm: str = 'taskuary', files=None, wake: bool = True,
             start: bool = False, request: str = None, owner: str = None, pressed: bool = False, event: bool = False, **line):
    """THE ONE ROAD AN INPUT TAKES TO TASK `tid`'S AGENT. `frm` says who it is from:
    - 'owner': his words. `target`, the asking he saw (workerstate.ask_id), makes them its answer (workerstate.answer, `line` beside it) - `request` 'open'
      says they are meant as one, and is refused where the agent asks and none is named; else they are his line
      (take_line: kept, heard, its turn begun now - `line` is take_line's own: line_id, wait, a chat's pick); `wake=False` keeps them for
      the agent's next stop instead (the waiting room), as the phone and a bound chat do. -> what that road answers.
    - 'sender': a teammate's line from a bound chat: kept for the agent's next stop, never an answer to what it asked the owner. -> the room's.
    - 'taskuary': Taskuary's words (a press and what became of it, a hand-over closed, a sign-in done, a landing): a chat at rest or at work
      hears them as its next turn AT ONCE - queued on its own turn, never on a clock - 'told'; an agent asking, a coding session (its turn,
      its holds: a stranger, the owner typing), or one whose session ended, by the waiting room - 'told'; a resting general agent that has
      answered on it is woken when `wake` - 'woke'; one no agent ever worked is started on them when `start` - 'started'; else ''.
      `heard(how)` runs once the words are with the agent - for a wake, only once its turn began: marked told before the start, a wake that
      failed (no AI connected) hid the press from every later turn (the stress round, 2026-11-18).
      WHILE A CARD OF THE TASK WAITS FOR HIS PRESS NOTHING OF TASKUARY'S STARTS A TURN (the owner, 2026-12-09): its words are an event the
      agent's next turn reads - 'kept'. `event`: a message that came in, or its own check-back come due - heard as his line is, as his
      press (`pressed`) on a card no call waits at is.
      AN EVENT IS TOLD, QUEUED OR STARTED, AND WHAT IS QUEUED IS A STORED ROW (the dispatch queue, Turn TURN_OWED): a chat at work that takes no words
      mid-turn, or a full house, owes it one turn for everything that came in - 'queued' - run by the queue's drain when that turn ends or a
      slot frees (ingest.queued_turn), and after a restart. Never a list in memory, never a thread asleep on the session."""
    from . import acpcoding, waitroom, workerstate as ws
    if frm not in FROM: raise ValueError(f"an input to an agent is the owner's, Taskuary's or a sender's - not {frm!r}")
    tid = int(tid)
    if frm == 'owner':
        # ...HIS WORDS ON A CLOSED TASK OPEN IT, whichever road they take - a line, an answer to what its agent asked, words kept for its next
        # stop (the phone): the walk's answer went by the ask's road, and the task stayed off the rail for the whole turn it began
        # ...but words for ONE question (`target`, workerstate.ask_id) open nothing until it is seen to wait
        if not (target := line.pop('target', None)): wake and line.get('forward') is not None or reopen(store, tid, actor)
        elif not ws.stands(store, tid, target): raise Stale(NO_LONGER)
        # ...and his line from a phone chat is followed up THERE when the turn it starts ends, whichever road brought it (walk 6, H2:
        # Tell the agent from the phone made no promise) - a no-op on the desk (remote_assistant.asking)
        from . import remote_assistant
        if wake and remote_assistant.asking(): line['line_id'] = line.get('line_id') or new_line_id()
        remote_assistant.promise(store, tid, line.get('line_id'))
        if target: return ws.answer(store, tid, None, said, actor, owner=owner, target=target, files=files, **line)
        if request: return dict(ws.UNNAMED if (s := ws._live(tid)) and ws.asking_of(store, s) else ws.NO_REQUEST)
        if not wake: return waitroom.add(store, tid, said, 'owner', owner=owner, files=files, forward='' if line.get('forward') else None)
        return take_line(store, tid, said, files, actor, **line)
    if frm == 'sender': return waitroom.add(store, tid, said, waitroom.TEAMMATE, files=files)
    from . import blackboard, events, origin
    t, sess = store.get_task(tid), ws._live(tid)
    # ...TASKUARY'S WORDS ARE AN EVENT ON THE TASK (events.note), and the turn they wake is told the events since its cursor - a press says
    # itself there, by its card's event: `said` '' wakes the agent on what happened alone
    # ...its own words on an event to a chat (a check-back come due, a fold) are that turn's brief, drawn in the chat as the line it was handed
    brief = said if event and t and handles(t) else ''
    # ...AND AN INPUT ON HIS SCREEN WHERE THEY ARE HANDED OVER, before the turn they begin (chatlog.woke) - a message's own arrival stands
    # there already (`drawn`: ingest.thread_moved)
    from . import chatlog
    woke = said if event and not line.get('drawn') else ''
    nid = events.note(store, tid, said) if said and not brief else None
    # ...AND ON A CLOSED TASK THEY START NOTHING: only his own line opens it again (above), and its next turn hears them. A turn owed for a mail
    # that came in while the agent worked ran when Mark done cut that turn, and a new agent took a whole turn on the task just closed
    if (t or {}).get('Status') in ('done', 'dropped'): return ''
    from .agenttools import front
    if not (event or pressed) and front(store, tid): return 'kept'
    # ...A START STILL COMING UP (its session not yet there) opens on the task with everything on it, this too: never a second start beside
    # it - owed, so that start's end hands over whatever it did not take (run_owed), and nothing where it took it all
    if event and sess is None and int(tid) not in _STARTING and starting(store, tid): return _owe(store, tid, brief=brief)
    # ...a task a stranger STARTED keeps them by the box with the rest (waitroom: held_stranger), never in a turn it would refuse - on his own
    # task one who joined never holds back Taskuary's word of his own press (the Codex walk, 2026-11-19: Push's hand-back sat unheard)
    if sess is not None and hasattr(sess, 'send_prompt') and not _asking(store, sess) and not origin.keeps_him(store, tid):
        if event and getattr(sess, 'busy', False) is True:
            # ...into the turn at work where its road takes words mid-turn (steer), as his own line goes; else owed to it, stored. WHAT CAME IN
            # UNDER A CARD IS ITS NEXT TURN'S (rules 3, 10): steered into the turn his press let go on, the card it raised stood in that turn
            # The active turn's input remains pending until it succeeds. Only later mail needs another turn.
            upto = getattr(sess, 'upto', 0) or 0
            if not events.came_under(store, tid) and sess.steer() and not brief and not _unheard(store, tid, after=upto): return 'told'
            if not _owe(store, tid, brief=brief): return ''
            # ...A TURN THAT ENDED BETWEEN THE LOOK AT IT AND THE ROW drained a queue the row was not in yet (the review, 2026-12-10): its end
            # is past, so the row is run as that end would have run it
            if sess.busy is not True: blackboard.freed(store, tid)
            return 'queued'
        chatlog.woke(store, tid, woke)
        _next_turn(store, tid, sess, brief, line.get('wait'), pressed=pressed, **({'brief': True} if brief else {}))
        if heard: heard('told')
        return 'told'
    # ...A CODING AGENT WHOSE SESSION ENDED HEARS IT TOO (the north-star audit, 2026-11-10 - the owner: "it shoudl prompt you, should i deploy
    # and respond once deployed??? isnt' this the goal?"): an approved merge or comment was told nobody, and nothing said so, while a
    # landing's word reached the same agent by the waiting room
    # ...one the waiting room hands it to (asking, a coding session) is handed the events themselves, as they stand now
    if sess is not None or acpcoding.idled(tid, store) or (t and not handles(t) and store.last_transcript(tid)):
        # A press or event without its own brief must carry mail that waited under the card.
        skip = ('said',) if (pressed or event) and not said else events.IN_BRIEF
        told, upto = events.take(store, tid, skip=skip)
        if not told: return ''
        chatlog.woke(store, tid, woke)
        turnend.start(store, tid, handed=True)             # ...at work from the hand-over until the waiting room has it
        try: waitroom.add(store, tid, told, 'router'); events.commit(store, tid, upto)
        finally: turnend.unstart(store, tid, handed=True)
        if heard: heard('told')
        return 'told'
    fail = lambda e: blackboard.record_failure(store, tid, e, 'assistant', label='The assistant')      # ...a start that failed is said, whatever it was to tell - once
    if event and wake and t and handles(t):
        # ...A MESSAGE OR A CHECK-BACK CARRIES A RESTING CHAT ON, that event's turn and never his (a stranger's words stay held): queued in a
        # full house; a start that failed is the queue's to say and count (blackboard.record_failure)
        from . import ingest
        if not ingest.has_room(store): return _owe(store, tid, ingest.busy_words(store), brief)
        chatlog.woke(store, tid, woke)
        # ...ITS ROW STORED FIRST, GONE AS THE TURN BEGINS (the loop audit, 2026-12-27): the app closed while the agent came up, and a check's
        # verdict was in no queue and no event - nothing anywhere still owed it. At work from before the row, so the drain leaves it to this wake
        upto = events.top(store, tid)
        def began():
            _through(store, tid, brief, upto)
            if heard: heard('woke')
        turnend.start(store, tid, handed=True)
        try:
            if not (q := store.get_dispatch(tid)) or q.get('Turn') == TURN_OWED and q.get('State') != 'failed': _owe(store, tid, brief=brief)
            if follow_up(store, tid, actor, brief, began, cut=True, his=pressed, failed=fail, brief=bool(brief), wait=bool(line.get('wait'))): return 'woke'
        finally: turnend.unstart(store, tid, handed=True)
    elif wake and t and handles(t) and follow_up(store, tid, actor, heard=heard and (lambda: heard('woke')), cut=start, failed=fail): return 'woke'
    # ...AND WHERE NO AGENT EVER WORKED IT, ITS AGENT IS STARTED ON THEM (a join of the same work): kept nowhere, they vanished (rule 4)
    if start and t and not starting(store, tid):
        from . import kinds
        from .server import _start_new_task
        if nid: events.commit(store, tid, ids=[nid])      # ...its first turn is begun on them: said there, not again in its brief; everything else on the
        # ledger - a press and what came of it (verdicts.told), what came in beside them - is what its brief tells it, so it stays past its cursor
        k = str(t.get('Kind') or '').lower()
        if _start_new_task(tid, k if k in kinds.AGENT else 'general', said, '')['started']:
            if heard: heard('started')
            return 'started'
    return ''
def event_in(store, tid: int, said: str = '', actor: str = 'router', **kw) -> str:
    """WHAT CAME IN ON A TASK - a message, its own check-back come due, a fold - BY THE ONE ROAD (to_agent, `event`), and a hand-over that
    failed said once in the one line a start that failed is said in, Start lit (blackboard.record_failure; rule 4: a mail, a check-back and
    a fold each said it their own way, or not at all) -> to_agent's, 'failed'."""
    try: return to_agent(store, tid, said, actor, event=True, **kw)
    except Stopped: return ''
    except Exception as e:
        from . import blackboard
        logger.warning(f'task {tid}: what came in was not handed to its agent - {e}')
        blackboard.record_failure(store, tid, e, 'assistant' if handles(store.get_task(int(tid)) or {}) else '')
        return 'failed'
TURN_OWED = 'carry_on'            # dispatchq.Turn: one turn owed to the task's agent for what came in while it could not take it
def _owe(store, tid: int, why: str = '', brief: str = '') -> str:
    """THE TURN A REAL EVENT OWES (locked rule 3: new mail, a check-back it set, his press where no call waits), written down - once, whatever
    else comes in before it runs. `why`: a full house, said on the task as a queued start is. `brief`: the event's own words, each kept once
    in the order they came. An event with nothing in it - no words, nothing past the cursor - owes no turn: ''."""
    from . import events
    if not brief and not events.pending(store, tid): return ''
    with store.lock:
        return _merge_owed(store, tid, why, brief)

def _merge_owed(store, tid, why, brief):
    q = store.get_dispatch(tid) or {}
    # ...a review kept until the other agent's AI is back (debate.keep) never holds what came in since: that turn's own end owes the review again
    if q.get('Turn') == TURN_OWED and q.get('State') == 'retrying': store.clear_dispatch(tid); q = {}
    if q and not q.get('Turn'): return 'queued'          # ...a START still queued opens on the task with everything on it: its row stays a start
    if why and not q: store.add_comment(tid, 'router', 'agent', f'Waiting its turn: {why}, and it starts by itself when there is room.')
    was = (q.get('Brief') or '') if q.get('Turn') == TURN_OWED else ''
    # A drain can return the entire brief to the queue. Match whole events, including such a batch.
    if brief and AND_THEN + brief + AND_THEN not in AND_THEN + was + AND_THEN:
        was = AND_THEN.join((was, brief)) if was else brief
    store.enqueue_dispatch(tid, None, '', why or None, brief=was or None, turn=TURN_OWED)
    return 'queued'
def _through(store, tid: int, said: str = '', upto: int = None) -> None:
    """THE TURN OWED WITH `said` HAS BEGUN, told the events up to `upto` - or failed under it (none): that batch is owed no more, and the row goes
    with it, but for what joined since - words of its own, or a message that came in after. A failed start's row is his Retry's."""
    with store.lock:
        q = store.get_dispatch(tid) or {}; was = q.get('Brief') or ''
        if q.get('Turn') != TURN_OWED or q.get('State') == 'failed': return
        left = (AND_THEN + was + AND_THEN).replace(AND_THEN + said + AND_THEN, AND_THEN, 1)[len(AND_THEN):-len(AND_THEN)] if said else was
        if left and left == was: return
        store.clear_dispatch(tid)
        if left or upto is not None and _unheard(store, tid, after=upto):
            store.enqueue_dispatch(tid, None, '', None, brief=left or None, turn=TURN_OWED)
def waits_room(q) -> bool:
    "Is queue row `q` a start that waits for room, said on its task - not a turn owed behind its own agent's turn, which is no start at all?"
    return bool(q) and not (q.get('Turn') == TURN_OWED and not q.get('Reason'))
_OWED_LOCK = threading.Lock()
def run_owed(store, tid: int) -> str:
    """THE TURN OWED TO TASK `tid`'S AGENT, TRIED NOW - by its own turn's end (blackboard.freed), the queue's drain, a start of the app: the one
    road again (to_agent). Told or woken, its row is through; still queued, it stays. -> how, '' where nothing is owed."""
    from . import ingest
    with _OWED_LOCK:
        q = store.get_dispatch(tid) or {}
        if q.get('State') == 'failed': return ''  # freed() bypasses drain's check. Only Retry reopens a failed handoff.
        if not q.get('Turn') or q['Turn'] == SETUP_TURN: return ''        # ...a row an older build queued (`replan`) is owed the same way
        said = q.get('Brief') or ''
        how = ingest.queued_turn(store, tid, said)
        if how in ('queued', 'failed') or how == 'woke' and q['Turn'] == TURN_OWED: return how      # ...woken, its row goes as the turn begins (_through)
        with store.lock:
            current = store.get_dispatch(tid)
            if current == q:
                store.clear_dispatch(tid)
            elif current and q['Turn'] == TURN_OWED and said and current == {**q, 'Brief': current.get('Brief')}:
                # Another event joined during delivery. Retire only the batch handed over.
                brief = current.get('Brief') or ''
                if brief.startswith(said + AND_THEN):
                    store.enqueue_dispatch(tid, None, '', None, brief=brief[len(said + AND_THEN):])
        return how
def _unheard(store, tid: int, after: int = 0) -> bool:
    "Is a message on the task still handed to no turn (past the cursor, not told to the turn at work)?"
    from . import events
    return any(e['kind'] in ('message', 'said') and events.past(after, e['id']) for e in events.pending(store, tid))
def _asking(store, sess) -> bool:
    """Is this live run waiting on an answer of its own (an open request)? Its answer is the waiting room's to bind (waitroom._deliver). A step
    handed to the owner on its page is not one: Taskuary's words go in as its next turn and the step stays his (workerstate.page_step)."""
    from . import workerstate as ws
    try: return not ws.page_step(req := ws.asking_of(store, sess)) and bool(req)
    except Exception: return False
def _deliver_soon(store, tid: int):
    "The waiting room's hand-over for task `tid` now, on its own thread - never on the turn's, which the next turn would hold."
    from . import waitroom
    def go():
        try: waitroom.deliver(store, tid)
        except Exception as e: logger.warning(f'task {tid}: what waited for the turn did not go in - {e}')
    threading.Thread(target=go, daemon=True, name=f'deliver-{tid}').start()
def nobody(store, tid: int, said: str, actor: str, why: str) -> bool:
    "What came in reached no agent and none could start: said on the task, and the task back in front of him (rule 4) - never on one closed meanwhile, which only his own line opens."
    with store.one_write():
        if (store.get_task(tid) or {}).get('Status') in ('done', 'dropped'): return False
        store.add_comment(tid, actor, 'agent', said)
        reopen(store, tid, actor, 'reopen', {'why': why}, also=('waiting', 'in_progress'))
    return True
def untold(store, tid: int, said: str, e) -> None:
    "An event's own words whose turn failed under them are an event its next turn hears - never lost with the turn that was to say them."
    from . import events
    if said and not isinstance(e, Stopped) and said not in str((store.get_dispatch(tid) or {}).get('Brief') or ''): events.note(store, tid, said)
def handed(store, tid: int, sess, say, fresh, over) -> tuple:
    """A TURN HANDED TO `sess`, AND ONCE TO A `fresh()` SESSION WHERE THAT ONE ENDED BEFORE THE TURN BEGAN (Ended: its AI was asked nothing; the
    turn ahead failed, its CLI died, it idled out) - his line, Continue, and whatever wakes the agent alike. `say(session, waiting)` hands it,
    `waiting` his line as the ended session kept it; `over(session)`: nothing starts again. -> (session, reply)."""
    try: return sess, say(sess, None)
    except Ended as e:
        if over(sess): raise
        if e.waiting is not None and under_card(store, tid, e.waiting): return sess, ''
        kept = e.waiting
    end = time.time() + 3                      # ...a session still closing (_end_soon) is let go first
    while sess.alive and time.time() < end: time.sleep(0.05)
    drop_session(tid)
    return (sess := fresh()), say(sess, kept)
def ended_by_him(store, tid: int, sess) -> bool:
    "Was session `sess` closed on purpose, or its task - not by a turn that failed (_end_soon, whose close reads `closing` too)?"
    return bool(getattr(sess, 'closing', False) and not getattr(sess, 'ending', False)) or (store.get_task(tid) or {}).get('Status') in ('done', 'dropped')
def told_live(store, tid: int, sess, said: str, actor: str = 'router', **kw):
    "Taskuary's words for session `sess`, as its next turn (handed) - and where he ended it, nothing starts again."
    return handed(store, tid, sess, lambda ses, _kept: ses.send_prompt(said, **kw), lambda: start_session(store, tid, actor=actor),
                  lambda ses: ended_by_him(store, tid, ses))[1]
def _next_turn(store, tid: int, sess, said: str, wait=None, pressed: bool = False, **kw):
    """Taskuary's words as a live chat's next turn, AT ONCE: on their own thread - the chat's send_prompt is its whole next turn, so a press
    sat on "running..." for minutes (2026-10-25) - queued on the turn at work, never on the waiting room's clock. The task is at work from
    here (the browser audit, 2026-11-15: until the told turn began, the chat said nothing was happening). Not told, the task says so."""
    turnend.start(store, tid, handed=True)
    @_own_context
    def go():
        from . import origin
        origin.OWNER_SPEAKS.set(pressed)              # ...his press, a turn of his (send_prompt) - on this thread alone
        try: told_live(store, tid, sess, said, as_owner=False, **kw)
        except Exception as e:
            from .say import said as said_                 # a failure written to the chat is said in his words (say.py)
            logger.warning(f'task {tid}: the agent was not told - {e}')
            untold(store, tid, said, e)
            if not getattr(e, 'filed', False) and not isinstance(e, Stopped): store.add_comment(tid, 'taskuary', 'agent', f'The agent could not be told: {said_(e)} - open the task and tell it.')
        finally: turnend.unstart(store, tid, handed=True)
    th = threading.Thread(target=go, daemon=True, name=f'told-{tid}'); th.start()
    if wait: th.join(30)
TOLD = 'told_agent'          # audit on a review: its agent was woken on the press
AGENT_TOLD = 'The agent was told and goes on from there.'
def last_turn_began(store, tid: int) -> str | None:
    """When the turn task `tid`'s agent last answered BEGAN - the owner's line or Taskuary's brief it answered, or its start on the worker record,
    where a coding turn begun on a mail keeps it (no brief is filed for one); None before any answer."""
    if not (last := _last_answer(store, tid)): return None
    at = lambda sql, *a: (store._one(sql, (tid, *a, last)) or {}).get('at') or ''
    return max(at('SELECT MAX(CreatedAt) AS at FROM comment WHERE TaskId=? AND ActorType=? AND CreatedAt<=?', USER_TYPE),
               at("SELECT MAX(CreatedAt) AS at FROM worker_event WHERE TaskId=? AND Kind='working' AND CreatedAt<=?")) or last
# WHAT THE OWNER SAID ON THE THREAD THEMSELVES (the owner, 2026-11-08: replies from their phone between the other side's lines): a line of theirs
# in a chat is never a turn of its own (channels.ingest_own_message), so the next turn hears each one since the agent last answered
def own_replies(store, tid: int, since: str = None) -> list:
    """The owner's own lines on task `tid`'s thread since the turn its agent last answered BEGAN (or `since`), oldest first - [] before any
    answer, and never one Taskuary sent. The THREAD, not the task: in a room holding two tasks the line lands on the one it answers, and the
    other's agent hears it too (the stress run, 2026-11-05). From the turn's start, not its answer (the night run, 2026-11-09): a line the
    owner sent while the turn worked was older than the answer, and no turn ever heard it."""
    if since is None and not (since := last_turn_began(store, tid)): return []
    ours = went_from_here(store, tid)
    rows = store._rows("SELECT * FROM message m WHERE (IFNULL(m.Direction,'in')='out' OR m.Status='context') AND m.CreatedAt>? "
                       "AND m.Status NOT IN ('history','skipped') AND (m.TaskId=? OR " + ON_THREAD + ") ORDER BY m.SentAt, m.MessageId", (since, tid, tid))
    return [x for x in rows if not ours(x)]


def subject_of(m: dict) -> str:
    "The line a message's bubble is headed by: a mail's or an item's subject - a chat line and what no person sent have none."
    from .ingest import CHAT_CHANNELS
    from .wrapup import no_one_behind
    ch = str(m.get('Channel') or 'email').lower()
    return '' if ch in CHAT_CHANNELS or no_one_behind(ch) else str(m.get('Subject') or '').strip()


def mail_row(store, x: dict, n: int | None = 3000) -> dict:
    """One message that came in (a JOINED row), as the chat draws it - every chat alike, a coding task's too: who,
    channel, when, their own words, and `mid` with how many `files` rode on it, which the bubble draws under the words (the owner,
    2026-11-08: a screenshot and a voice note came in, and the chat showed only the words).

    `words` is what the owner READS of it (triage.read_text: the mailbox's own cut or the words above the quoted chain, the trailing contact
    lines and the wrapper triage named gone), then any lead paragraph the mail system stamps over everyone's mail (lead_wrapper). The bubble
    shows its first lines, so they have to be the sender's NEW words: it showed only the external-sender banner on every outside mail (the
    owner, 2026-11-09: "preview of the email is the bottom of the email?? ... you can't see anything about the email"). `subject`, where it has one."""
    from .triage import read_text, wrapper_of
    own, body = str(x.get('OwnText') or '').strip(), str(x.get('BodyText') or '')
    try: wrap = wrapper_of(store.message_verdict(x['MessageId']))
    except Exception: wrap = ()
    words = lead_wrapper(store, read_text(body, own or None, wrap).strip())
    return {'who': 'You' if x.get('Own') else x.get('FromName') or x.get('FromEmail') or '', 'own': bool(x.get('Own')),
            'channel': x.get('Channel') or '', 'at': x.get('SentAt') or x.get('CreatedAt'), 'mid': x['MessageId'],
            'files': len(store.list_attachments(x['MessageId']) or []),
            'subject': subject_of(x),
            **({'reply': p} if (p := replied(store, x)) else {}), 'words': words[:n] or x.get('Subject') or ''}


def replied(store, x: dict) -> dict:
    """The message `x` answers or quotes, as ingest kept it (ingest.with_parent): {who, at, text}, {} for none. A mail whose parent is on
    its own task already is none - every reply on a mail thread names one, and the task shows it in its place."""
    try: p = (json.loads(x.get('MailMetaJson') or '{}') or {}).get('reply_to') or {}
    except (TypeError, ValueError): p = {}
    if not isinstance(p, dict) or not p.get('text'): return {}
    if str(x.get('Channel') or '').lower() == 'email' and p.get('ext') and x.get('TaskId') and \
       (store.message_by_external(p['ext']) or {}).get('TaskId') == x['TaskId']: return {}
    return {k: p[k] for k in ('who', 'at', 'text') if p.get(k)}


def reply_line(p: dict) -> str:
    "What an agent reads of it, their words fenced like the rest: 'in reply to <who> at <time>: <text>' - '' for none."
    from .terminal import fence, named
    return f"in reply to {named(p.get('who')) or 'an earlier message'}{' at ' + p['at'] if p.get('at') else ''}: {fence(p['text'])}" \
        if (p or {}).get('text') else ''


# A MAIL SYSTEM'S STAMP IS THE SAME WORDS OVER EVERYONE'S MAIL: an external-sender banner opens every outside mail word for word, whoever wrote
# it. Triage names it when it reads the message (its verdict's `wrapper`); a message read before that, or folded in unread, still opens with it.
# So a lead paragraph that the newest mail of LEAD_SENDERS different senders also carries is the system's, not the sender's - counted in the
# owner's own mail, never a phrase list (the owner, 2026-10-28: no hard-coded words). Only ever the lead, and never the whole of a message.
from .triage import LEAD_SENDERS
LEAD_SCAN, _LEADS = 3000, {}


_HEADS = {'store': None, 'top': None, 'rows': []}      # ...the newest LEAD_SCAN messages' (sender, opening, id), newest first, as of `top`
_HEAD = 1800                                           # ...a lead paragraph is at most 1200 (triage.drop_lead), and 600 more beside it


def _heads(store, top) -> list:
    """The openings _stamped counts in, read once per arrival and only what arrived: a task's open counted each long lead line in the newest
    3000 bodies with a scan of its own, again after every arrival (the replay on his data, 2026-12-09: 40% of a 3 s open)."""
    global _HEADS
    w = _HEADS
    if w['store'] is store and w['top'] == top: return w['rows']
    new = w['store'] is store and w['top'] is not None and top is not None and top > w['top']
    q = ("SELECT MessageId AS mid, LOWER(IFNULL(FromEmail, FromName)) AS who, substr(BodyText, 1, ?) AS head FROM message"
         + (" WHERE MessageId > ?" if new else "") + " ORDER BY MessageId DESC LIMIT ?")
    got = [(r['who'], r['head'] or '', r['mid']) for r in store._rows(q, (_HEAD, w['top'], LEAD_SCAN) if new else (_HEAD, LEAD_SCAN))]
    rows = (got + w['rows'])[:LEAD_SCAN] if new else got
    _HEADS = {'store': store, 'top': top, 'rows': rows}
    return rows


def _top(store):
    try: return (store._one("SELECT MAX(MessageId) AS m FROM message") or {}).get('m')
    except Exception: return None


def warm_heads(store): _heads(store, _top(store))


def _stamped(store, line: str) -> bool:
    """Whether `line` opens the mail of LEAD_SENDERS different senders among the newest LEAD_SCAN messages. A stamp, once counted, is remembered;
    a "not yet" only until the next message lands - every arrival reads its own preview (events.arrived), so a "no" remembered for good was
    counted at the first outside mail and kept the banner over every one after it. ...And a message landing is counted ON TOP of the "not yet"
    (each sender by their newest message that opens so): every chat read after any arrival looked its long lines up in all 3000 again (2026-12-31)."""
    top = _top(store)
    hit = _LEADS.get(line)
    was, by = hit[1:] if hit and hit[0]() is store else (None, {})
    if by is True: return True
    if was is not None and was == top: return False
    if len(_LEADS) > 2048: _LEADS.clear()
    if was is None or top is None or top < was: was, by = 0, {}
    try:
        rows = _heads(store, top)
        new = {}
        for w, h, mid in rows:                        # ...newest first: what was counted before is below
            if mid <= was: break
            if w is not None and w not in new and line in h[:len(line) + 600]: new[w] = mid
        by = {w: mid for w, mid in {**by, **new}.items() if mid >= rows[-1][2]}
    except Exception: by = {}
    stamped = len(by) >= LEAD_SENDERS
    _LEADS[line] = (weakref.ref(store), top, True if stamped else by)
    return stamped


def lead_wrapper(store, text: str) -> str:
    "`text` less the lead paragraphs every long line of which opens many senders' mail (_stamped; triage.drop_lead says what a lead is)."
    from .triage import drop_lead
    return drop_lead(text, lambda l: _stamped(store, l))


def with_failure(store, tid: int, msgs: list) -> list:
    """A TURN THAT FAILED SAYS SO IN THE CHAT, in the words a turn the pane streamed itself gets ("⚠ <why>"). A turn the server woke - a typed
    ask picked up in the background - failed with nothing in the chat: the owner's line, then an empty pane under "agent stopped", the reason
    only on the rail row (2026-11-09). The run's last word, when it is a failure newer than anything the chat shows."""
    from . import funnel
    f = funnel.run_failed(store, tid)
    ev = f and store.last_worker_event(tid, kinds=('failed',))
    if not ev or (msgs and str(msgs[-1].get('createdAt') or '') > str(ev.get('CreatedAt') or '')): return msgs
    return [*msgs, {'id': f"failed-{ev['Id']}", 'role': 'assistant', 'content': [{'type': 'text', 'text': f"⚠ {f['sentence']}"}],
                    'createdAt': ev.get('CreatedAt'), 'failed': True}]


# ...AND THE OWNER'S LINE ON THE THREAD WHEREVER IT WAS FILED (the owner, 2026-11-09: "don't see the sent message on left side like we discussed"):
# in a room holding two tasks, or with no task matching it, their reply is filed on one task or none (channels.ingest_own_message) - the agent
# here heard it (own_replies reads the thread) and quoted it, while the chat drew it nowhere. The thread's own lines since the task began are
# drawn on its chat too, on the left, as theirs.
# ...only FROM WHEN THIS TASK JOINED THE ROOM (the live app, 2026-11-19): a one-to-one chat holds months of lines; a coding task begun two days
# before took its first line from it at 11:11, and its chat drew his lines to that person from yesterday and 11:08 - filed on other tasks - on top
ON_THREAD = ("IFNULL(m.ConversationId,'')<>'' AND EXISTS (SELECT 1 FROM message t WHERE t.TaskId=? AND t.ConversationId=m.ConversationId "
             "AND IFNULL(t.SentAt,t.CreatedAt)<=IFNULL(m.SentAt,m.CreatedAt))")
# ...READ FROM THE TASK'S OWN THREADS, never the whole mailbox (the owner, 2026-11-25: "hitting Next is still a bit slow"): ON_THREAD asked, of
# every line he ever sent, whether this task held an earlier line of its thread - ~140 ms a read on a real store, on every open and every chat
# read of every task. The same lines: a thread's line no earlier than this task's first line on it
# ...a SELECT from its first word, never a WITH: the store reads a SELECT off the writer's lock (store._rows)
ROOM_OWN = ("SELECT m.* FROM (SELECT ConversationId c, MIN(IFNULL(SentAt,CreatedAt)) a FROM message WHERE TaskId=? AND IFNULL(ConversationId,'')<>'' "
            "GROUP BY ConversationId) th JOIN message m ON m.ConversationId=th.c WHERE (IFNULL(m.Direction,'in')='out' OR m.Status='context') "
            "AND IFNULL(m.TaskId,0)<>? AND m.Status NOT IN ('history','skipped') AND IFNULL(m.Channel,'')<>'report' "
            "AND IFNULL(m.SentAt,m.CreatedAt)>=th.a AND IFNULL(m.SentAt,m.CreatedAt)>=? ORDER BY m.SentAt, m.MessageId")
def room_own(store, tid: int) -> list:
    "The owner's own lines on task `tid`'s thread filed elsewhere (another task in the room, or none), since the task began - as JOINED rows."
    t0 = str((store.get_task(tid) or {}).get('CreatedAt') or '')
    return [{**x, 'Own': 1, 'JoinedAt': x.get('SentAt') or x.get('CreatedAt')} for x in store._rows(ROOM_OWN, (tid, tid, t0))]

def shown_history(store, tid: int) -> list:
    """history, as the pane draws it: each carried-on brief with the mail that woke it (`mail`: who, channel, at, their own words), and
    each answer with the drafts its turn left."""
    from . import ownwork
    # ...EVERY RUN, in order: a chat task is one conversation (the owner, 2026-11-05: "the chat not showing prior runs as there is only one run per
    # task") - an earlier run is not folded away as "the earlier agent's conversation"; the next turn still continues the current run (history)
    rows = chat_rows(store, tid); msgs = _as_messages(rows)
    # ...AND A TASK FROM BEFORE THE CHAT (the owner, 2026-11-06: a done task opened in the old three columns) has no chat rows: what its agent
    # filed - its report, else its transcript's last words - is its one answer, so the chat draws it in the same look
    if not rows: rows = _record_turn(store, tid); msgs = [dict(m) for m in rows]
    # ...the FIRST brief too, with what started the task (the owner, 2026-11-05: "the inputs on right ... email came in from x and was sent to agent")
    # ...the OWNER'S OWN line at the time they wrote it, never when it was filed here (the owner, 2026-11-09: their 9:03 PM opening line was put
    # on the task late and drawn under the 9:30 PM ones) - what came in from others stays where it joined, which is when the agent heard it
    mail = sorted([*({**x, 'JoinedAt': x.get('SentAt') or x['JoinedAt']} if x.get('Own') else x for x in store._rows(JOINED, (tid,))),
                   *room_own(store, tid)], key=lambda x: (str(x['JoinedAt']), x['MessageId']))
    # `at`: when it was sent, in this server's zone like every stamp here (store.norm_stamp) - the page reads it through the zone setting.
    # `words`: the text Taskuary kept of it
    # (OwnText - no "sent from outside" banner, no quoted history), else its own words read from the body
    def shown(got): return [mail_row(store, x) for x in got[-5:]]
    placed = set()
    for i, (m, c) in enumerate(zip(msgs, rows)):
        if not m.get('brief'): continue
        got = [x for x in mail if (not i or str(rows[i - 1].get('CreatedAt')) < str(x['JoinedAt'])) and str(x['JoinedAt']) <= str(c.get('CreatedAt'))]
        if got: m['mail'] = shown(got); placed.update(x['MessageId'] for x in got)
        # ...a FOLD's turn (ingest.fold_turn) says so over the mail it brought: "Folded in TQ-12: <title>", an input on the right
        said = ''.join(p.get('text') or '' for p in m.get('content') or [] if isinstance(p, dict))
        if said.startswith(FOLD_HEAD): m['fold'] = 'Folded in ' + said[len(FOLD_HEAD):].split('\n', 1)[0]
    # ...and NONE IS LOST (the owner, 2026-11-05: "There was one at 12:58pm but then another one at 12:58 as well. i only see one input"): a
    # mail that came in while the agent was at work falls between a brief and its answer - it joins the next brief, or stands at the foot as
    # an input of its own until a turn answers it
    first_turn = str(rows[0].get('CreatedAt')) if rows else ''
    # ...but the task's OWN row (ownwork.ensure: the owner's ask, filed as its first session opens) never "came in": filed a beat after his
    # first line (kept before the session opens - take_line), it stood as an input over his next one (CI, 2026-11-10)
    loose = [x for x in mail if x['MessageId'] not in placed and str(x['JoinedAt']) > first_turn and (x.get('Channel') or '') != ownwork.CHANNEL]
    # ...right above the FIRST entry after it: a brief takes it into its own mail; an answer (a re-think woken without a brief of its own) gets
    # it as the input drawn over it - two answers in a row read as a restart, with the mail that woke the second nowhere
    # ...the turn it woke is the next BRIEF after it (a re-think starts on its own brief once the turn it came in under ends); only with no
    # brief after it does it stand over the next answer, else at the foot
    # ...but never over the answer of a turn that was ALREADY RUNNING when it came in (the owner, 2026-11-05: four messages in a burst, the last
    # read in mid-turn - all four were drawn over the first answer, which then "ran 1s", and the re-think it woke stood with no input over it,
    # reading as a second agent): a turn whose input row (a brief, the owner's line - filed as the turn takes) is older than the mail had begun
    # without it. A re-think woken with no brief of its own follows an answer, so the mail stands over it.
    def took(i, j): return msgs[i]['role'] == 'assistant' and i and msgs[i - 1]['role'] == 'user' and str(rows[i - 1].get('CreatedAt')) < j
    before = {}
    for x in loose:
        j = str(x['JoinedAt'])
        at = next((i for i, c in enumerate(rows) if str(c.get('CreatedAt')) >= j and not took(i, j)), None)
        if at is not None and msgs[at].get('brief'): msgs[at]['mail'] = (msgs[at].get('mail') or []) + shown([x]); continue
        before.setdefault(at, []).append(x)
    for at in sorted(before, key=lambda k: -1 if k is None else k, reverse=True):
        got = before[at]
        item = {'id': f'came-in-{got[0]["MessageId"]}', 'role': 'user', 'content': [{'type': 'text', 'text': ''}], 'brief': True,
                'createdAt': got[-1].get('JoinedAt') or got[-1].get('CreatedAt'), 'mail': shown(got)}
        if at is None: msgs.append(item)
        else: msgs.insert(at, item)
    # INPUT FIRST (the owner, 2026-11-05: "input should always be first?"): a run that opens on an answer - a conversation picked back up -
    # opens on the mail that started the task, drawn above that answer as its trigger
    # ...AND ONE THAT OPENS ON THE OWNER'S OWN LINE (2026-11-06): a reply or a to-do no agent had touched starts on what the owner typed under
    # the mail, not on a brief - and the mail above it left the chat the moment that line was filed (no brief took it, and `loose` only takes
    # mail joined after the first row). It is the input that line answers, so it stands over it - what came in, never the timeline's own row
    # for a task the owner started (ownwork.ensure: their own ask, signed You, which their line says again)
    if msgs and not msgs[0].get('brief'):
        got = [x for x in mail if str(x['JoinedAt']) <= str(rows[0].get('CreatedAt'))
               and (msgs[0].get('role') == 'assistant' or (x.get('Channel') or '') != ownwork.CHANNEL)]
        # ...named as the row it is while nothing else was in the chat (came-in-<its first mail>): named by the task, one row had two ids, and a
        # card placed under it found no row for a beat (the browser walk, 2026-11-10)
        if got: msgs.insert(0, {'id': f'came-in-{got[0]["MessageId"]}', 'role': 'user', 'content': [{'type': 'text', 'text': ''}], 'brief': True,
                                'createdAt': got[-1].get('CreatedAt'), 'mail': shown(got)})
    # ...and the drafts each turn left, in its own words (store.snap_draft) - never inside the summary
    snaps = store.draft_snapshots(tid)
    for m in msgs:
        if (got := snaps.get(_cid(m['id']))): m['drafts_then'] = got
    # ...and the owner's presses, each a line of theirs at its time (press_lines) - placed among the turns, never moving one
    stop = f"You {PRESSES['stopped_turn']({})}."
    for p in press_lines(store, tid):
        at = next((k for k, m in enumerate(msgs) if str(m.get('createdAt') or '') > str(p['createdAt'])), len(msgs))
        # ...and a turn he STOPPED is a turn, ended there: it files no answer, so the page it showed stood under his line with no AGENT head
        # where a coding chat keeps "AGENT · ran 1s" (the overnight walk, 2026-11-11) - its head and what it showed stand on this entry
        if p['content'][0]['text'] == stop and at and msgs[at - 1]['role'] == 'user' and not msgs[at - 1].get('press'):
            msgs.insert(at, {'id': f"stopped-{p['id']}", 'role': 'assistant', 'content': [], 'createdAt': p['createdAt']}); at += 1
        msgs.insert(at, p)
    return msgs
def _record_turn(store, tid: int) -> list:
    "The stored record of an agent run on a task with no chat rows, as one answer - [] when there is none."
    from .wrapup import is_report, report_body
    rep = next((c for c in reversed(store.list_comments(tid, internal=True) or []) if is_report(c.get('Body'))), None)
    tr = None if rep else store.last_transcript(tid)
    body = report_body(rep['Body']) if rep else str((tr or {}).get('Text') or '').strip()[-1500:]
    if not body: return []
    at = (rep or tr).get('CreatedAt')
    return [{'id': f"record-{tid}", 'role': 'assistant', 'content': [{'type': 'text', 'text': body}], 'createdAt': at, 'CreatedAt': at}]


def _cid(mid):
    try: return int(str(mid).removeprefix('comment-'))
    except ValueError: return None


ANOTHER, ANEW = 'Another agent started on this task.', "The routine ran again: this run is a conversation of its own."
def new_run(store, tid: int, actor='owner', said: str = ANOTHER) -> bool:
    """RUN ANOTHER AGENT ON A GENERAL TASK is a second agent, not the first one picked back up (the owner, 2026-10-27: "I hit Run
    another agent and it just opened the same window ... does it mean Continue?"). The dispatch reused the task's one conversation:
    its CLI resumed the saved id, the chat read every turn, and with nothing typed nothing was sent - the earlier agent's chat again.
    A run row marks where the new conversation begins and the saved CLI id is dropped, so the next session starts clean; the earlier
    turns stay on the task (`earlier`). False when the current run has said nothing yet: there is no earlier one to set apart - its saved
    CLI id is dropped all the same. `said`: the row's words, ANEW for a routine's next run (workflows.anew)."""
    had = bool(chat_rows(store, tid, run=True))
    if had:
        store.add_comment(tid, actor, RUN_TYPE, said)
        # ...and what he picked for the agent before it is never this one's
        if lost := [w for w in waiting_lines(store, tid, shown=True) if w.get('run') is not None]:
            from . import waitroom
            waitroom._unsent(store, tid, [w['line'] for w in lost], waitroom.ANOTHER)
    if (saved := store.saved_session(tid)):
        # The next routine run takes its provider and model from the current
        # definition, including when a queued run starts after a restart.
        if said == ANEW: store.save_session(tid, '', '', '', '')
        else: store.save_session(tid, saved.get('Pick'), saved.get('Model'), '', saved.get('ContextKey'), saved.get('StoodFor'))
    return had


def run_row(store, tid: int) -> dict | None:
    "The row the task's current run began at (new_run), or None while its first run is the only one."
    return next((c for c in reversed(store.list_comments(tid, internal=True)) if c.get('ActorType') == RUN_TYPE), None)


def anew(store, tid: int) -> dict | None:
    "The current run's row when it is a routine's run of its own (ANEW): nothing of the runs before it is its material. None otherwise."
    return r if (r := run_row(store, tid)) and r.get('Body') == ANEW else None


def conversation_text(store, tid: int) -> str:
    """The durable assistant conversation as plain text, for end-of-session learning.

    General work has no terminal transcript: its real record is the typed conversation in task
    comments. Keeping this adapter here lets the Hub use the same conservative closeout question
    as coding sessions without inventing a second definition of durable company knowledge.
    The current run's only (new_run): an earlier agent's conversation was closed out with its own session.
    """
    return '\n\n'.join(
        f"{'ASSISTANT' if c.get('ActorType') == ASSISTANT_TYPE else 'OWNER'}: {c.get('Body') or ''}"
        for c in chat_rows(store, tid, run=True))


def _cut(text, n):
    text = str(text or '')
    return text if len(text) <= n else text[:n] + f'\n[trimmed {len(text) - n:,} characters]'


def is_dock(task: dict | None) -> bool:
    """The global guide is stored like a chat, but is not work on the owner's task list."""
    return str((task or {}).get('SourceRef') or '') == DOCK_TAG


def reads_hub(task: dict | None) -> bool:
    "Whether a chat's prompt carries what the Hub knows about its task (context.for_prompt): not the guide's chat's, nor a setup walk's."
    return not is_dock(task) and (task or {}).get('SourceRef') not in ('connector:setup', SETUP_REF)


def dock_task(store, actor='owner') -> tuple[dict, bool]:
    """Return the one durable guide conversation of the desk, or of whoever talks with the coordinator: MetaChat's and each phone chat's is its own (metachat.seat) - made where there is none,
    once: two first writes at the same time make one."""
    if task := dock_of(store): return task, False
    with store.one_write():
        if task := dock_of(store): return task, False
        tid = store.create_task({
            'Title': 'Taskuary guide',
            'Summary': 'An always-available walkthrough of the work rail, outstanding work, reviews, and agent output.',
            'Kind': 'general', 'Status': 'open', 'Priority': 'normal',
            'Source': 'assistant', 'SourceRef': DOCK_TAG,
        }, actor, numbered=False)        # a conversation, not work: it takes no TQ number (store.INTERNAL_TASK_BASE)
        store.set_setting(_dock_key(), str(tid), actor)
        store.audit('task', tid, 'create_assistant_dock', actor)
        return store.get_task(tid), True
def _dock_key() -> str:
    from . import railwalk
    return 'assistant_dock_task_id' + (f':{s}' if (s := railwalk.seat()) else '')
def dock_of(store) -> dict | None:
    "That conversation as it stands - None where nothing was said yet: a read makes none."
    raw = store.get_setting(_dock_key())
    task = store.get_task(int(raw)) if str(raw or '').isdigit() else None
    return task if task and is_dock(task) and task.get('Status') not in ('done', 'dropped') else None


def retire_dock(store, actor='owner'):
    """Close the current dock conversation so the next caller is handed a fresh one - what the
    'New chat' button does, minus the live session there is none of in a just-started process.

    A relaunch should open a NEW chat, not resume yesterday's (the owner, 2026-09-04: "after you
    restart a new chat should be there not same chat"): the dock task id lives in settings, so
    without this the same conversation - and the same model session - came back forever. A dock
    nobody said anything in is left alone, or every launch would archive an empty guide task."""
    task = dock_of(store)
    if not task: return None
    if not history(store, task['TaskId']): return None
    from . import concierge
    store.update_task(task['TaskId'], {'Status': 'done'}, actor)
    store.audit('task', task['TaskId'], 'archive_assistant_dock', actor)
    store.set_setting(f"{concierge.SID_KEY}:{task['TaskId']}", '', actor)
    return task['TaskId']


def dock_snapshot(store) -> str:
    """A compact, live map of the surfaces the hovering assistant is meant to explain.

    This is deliberately assembled by Taskuary instead of asking a model to infer the state of
    the app from an old conversation. It is refreshed for every turn, including resumed CLI
    conversations, so "what needs me now?" cannot answer from yesterday's task list.
    """
    from . import concierge
    from .store import task_ref

    def one_line(value, limit=280):
        return _cut(' '.join(str(value or '').split()), limit)

    tasks = [t for t in store.list_tasks()
             if t.get('Status') not in ('done', 'dropped') and not is_dock(t)][:30]
    reviews = store.waiting_reviews()[:20]
    recent = store.feed(limit=30, days=14)
    needs = [r for r in recent if r.get('NeedsYou')][:12]

    lines = [f'WORKSPACE SNAPSHOT ({datetime.now().strftime("%Y-%m-%d %H:%M local")})']
    lines.append('\nNEEDS THE OWNER NOW')
    if not needs:
        lines.append('- Nothing on the work rail is currently marked as needing the owner.')
    for r in needs:
        ref = task_ref(r['TaskId']) if r.get('TaskId') else f"message {r.get('MessageId')}"
        who = r.get('FromName') or r.get('FromEmail') or r.get('SourceName') or r.get('Channel')
        state = 'reply/review ready' if r.get('ReviewStatus') == 'pending' else (r.get('RouteReason') or 'needs attention')
        lines.append(f"- {ref} | {r.get('SentAt') or ''} | {who} | {one_line(r.get('Subject') or r.get('Title'))} | {one_line(state, 180)}")
        if r.get('Preview'): lines.append(f"  Message: {one_line(r.get('Preview'), 360)}")

    lines.append('\nACTIVE TASKS')
    if not tasks: lines.append('- No open, in-progress, or waiting tasks.')
    for t in tasks:
        run = f" | agent {t.get('RunAgent')}: {t.get('RunStatus')}" if t.get('RunAgent') else ''
        review = f" | review {t.get('ReviewStatus')}" if t.get('ReviewStatus') else ''
        from .processing_order import level
        lines.append(f"- {task_ref(t['TaskId'])} | {t.get('Status') or 'open'} | {level(t.get('Priority'))} | {one_line(t.get('Title'))}{run}{review}")
        # ...with what it holds for the owner, card by card - the cards its own page draws (card.lines)
        from . import card
        lines += [f"  · {x['line']}" + (f" [rv{x['rid']}]" if x.get('rid') else '') for x in card.lines(store, t['TaskId'])[:6]]

    lines.append('\nPENDING REVIEW')
    if not reviews: lines.append('- Nothing is waiting on the task.')
    for r in reviews:
        ref = task_ref(r['TaskId']) if r.get('TaskId') else f"message {r.get('MessageId')}"
        lines.append(f"- rv{r.get('ReviewId')} | {ref} | {r.get('Kind') or 'review'} | "
                     f"{one_line(r.get('Title') or r.get('Subject'))} | "
                     f"from {one_line(r.get('FromName') or r.get('FromEmail') or r.get('Channel'), 100)}")
        if r.get('DraftText'):
            lines.append(f"  Draft ready: {one_line(r.get('DraftText'), 700)}")

    lines.append('\nRECENT TIMELINE')
    if not recent: lines.append('- The work rail is empty in the current lookback window.')
    for r in recent[:18]:
        ref = task_ref(r['TaskId']) if r.get('TaskId') else f"message {r.get('MessageId')}"
        flag = ' | NEEDS OWNER' if r.get('NeedsYou') else ''
        lines.append(f"- {r.get('SentAt') or ''} | {r.get('Channel') or ''} | {ref} | {one_line(r.get('Subject') or r.get('Title'))}{flag}")

    lines.append('\nRECENT AGENT OUTPUT')
    output = []
    for t in store.list_tasks()[:25]:
        if is_dock(t): continue
        comments = store.list_comments(t['TaskId'], internal=True)
        last = next((c for c in reversed(comments)
                     if c.get('ActorType') in ('agent', ASSISTANT_TYPE)
                     or str(c.get('Body') or '').startswith((*wrapup.REPORTS, 'HANDOVER NOTE'))), None)
        if last:
            output.append(f"- {task_ref(t['TaskId'])} | {one_line(t.get('Title'), 160)} | {one_line(last.get('Body'), 460)}")
        if len(output) >= 10: break
    lines.extend(output or ['- No recent filed agent output.'])
    return '\n'.join(lines)


def report_note(store, tid: int, lead: str = ''):
    """What the agent did, for a general session as for a coding one (the owner, 2026-10-09: "general agent should also have
    the summary like cli no? ... that's all people want to see, it's the core thing what the agent did"). A coding session
    ends with an AGENT REPORT note - its summary and LAST MESSAGE - and that note is what the task card shows; a chat ended
    with nothing but its turns unless the owner pressed Stop and save (wrapup.wrap) - closed by the agent or put away, it
    left no result. Its last answer, filed verbatim (no model boils the conversation down), once: the same answer is not filed twice.
    `lead` goes above it - what a session put away mid-question was still asking (wrapup.left_open) - and that note, filed first,
    is the same answer to the plain one the session's close files after it."""
    last = next((str(c.get('Body') or '').strip() for c in reversed(chat_rows(store, tid)) if c.get('ActorType') == ASSISTANT_TYPE), '')
    if not last: return None
    filed = next((c.get('Body') for c in reversed(store.list_comments(tid, internal=True)) if wrapup.is_report(c.get('Body'))), None)
    # by its body, not its marker: an answer filed under the old word is the same answer
    body, was = wrapup.with_left_open(last, lead), (wrapup.report_body(filed) if filed is not None else None)
    if was is not None and (was == body or (not lead and was.endswith('\n\n' + last))): return None
    return store.add_comment(tid, 'assistant', 'agent', f'{wrapup.REPORT}\n{body}')


# A FILE IS SAID BY ITS NAME, never the path the agent wrote (the overnight run, 2026-11-03): "Not attached to the reply - C:\Users\...\files\
# vendors-2026.txt: only a file from the working folder ..." stood on the task, a machine's line in the owner's view
def file_name(raw) -> str: return re.split(r'[\\/]', str(raw or '').strip().rstrip('\\/'))[-1] or 'A file'


def _act(store, tid: int, what: str, f, *a, default=None, **k):
    """One act of a turn's answer (_file), run so that its failure never loses the answer: logged, said on the task in a line of its own -
    "Saving the reply it wrote did not work: ..." - and `default` returned for the rest of the filing to go on with."""
    try: return f(*a, **k)
    except Exception as e:
        logger.warning(f'task {tid}: {what} failed - {e}')
        from .say import plain_failure
        try: store.add_comment(tid, 'assistant', 'agent', f"{what[:1].upper()}{what[1:]} did not work: {plain_failure(e)}")
        except Exception: pass
        return default


def file_answer(store, tid: int, answer: str) -> int:
    """The turn's words filed as the task's answer, with WHICH draft the turn left as it left it (store.snap_draft: the next turn rewrites the
    draft in place, and a turn once history keeps its own words of it read-only - the owner, 2026-11-05) - one step under the store's lock, so
    a chat read sees both or neither. -> the answer's CommentId."""
    with store.lock:
        rid = store.add_comment(tid, 'assistant', ASSISTANT_TYPE, answer)
        try:
            rv = store.pending_review(tid)
            if rv and str(rv.get('DraftText') or '').strip(): store.snap_draft(int(rv['ReviewId']), rid)
        except Exception as e: logger.debug(f'task {tid}: the turn draft was not kept with it - {e}')
    return rid


def earlier_mail(store, tid: int) -> str:
    "The owner's earlier mail from this task's senders and on its subject, outside its own thread - '' on a stranger's task or with none."
    from . import mailsearch, origin
    if origin.stranger(store, tid): return ''
    t, ms = store.get_task(tid) or {}, store.list_messages(tid) or []
    own = {m['MessageId'] for m in ms}             # ...every line of its own left out of what is found; its senders only from what it may hear
    who = list(dict.fromkeys(m['FromEmail'] for m in origin.heard(store, tid, ms)
                             if m.get('FromEmail') and m.get('Direction') != 'out' and m.get('Status') != 'context'))
    try: hits = [h for h in mailsearch.meeting_reads(store, who, t.get('Title') or '', tid=tid) if h['id'] not in own]
    except Exception as e:
        logger.debug(f'general: no earlier mail read for task {tid} - {e}'); hits = []
    return mailsearch.says(hits) if hits else ''


def history_brief(store, tid: int, hands: bool) -> str:
    """The owner's earlier mail this task's agent is handed as material: searched FOR it where it has no search of its own (an API card, a CLI
    that only looks things up). '' where its own search tools serve, on a stranger's task, and on the dock."""
    from . import origin
    if is_dock(store.get_task(tid)) or origin.stranger(store, tid): return ''
    if hands: return ''
    got, done = earlier_mail(store, tid), earlier_tasks(store, tid)
    from .terminal import fence
    return '\n\n'.join(x for x in (f'EARLIER MAIL - Taskuary searched the owner\'s saved mail for this sender and subject: '
                                    + (f'\n{fence(got)}' if got else 'nothing more is there.'), fence(done) if done else '') if x)


def earlier_tasks(store, tid: int) -> str:
    "What earlier tasks on this task's subject settled (search.outcomes, by its title) - '' with none, or on a stranger's task."
    from . import origin, search
    if origin.stranger(store, tid): return ''
    try: return search.says_outcomes(search.outcomes(store, (store.get_task(tid) or {}).get('Title') or '', skip=tid, limit=5, loose=True))
    except Exception as e:
        logger.debug(f'general: no earlier tasks read for task {tid} - {e}'); return ''


def turn_events(store, tid: int, upto: int, his: str = '', carried=()) -> str:
    """What a conversation that goes on is told this turn: the events since its cursor (events.take) - his words among them, or, where their
    event was never written, as he typed them. `carried`: messages the turn's own words carry already."""
    from . import events
    told = events.take(store, tid, carried=carried, upto=upto)[0]
    if his and not any(e['kind'] == 'said' for e in events.pending(store, tid, upto)): told = '\n\n'.join(x for x in (told, _turn_only(store, tid, his)) if x)
    return on_goal(store, tid, told)


def latest_line(text: str) -> str:
    return f'His latest line: {text}'


def on_goal(store, tid: int, told: str) -> str:
    """WHAT A LATER TURN IS TOLD, HEADED WITH ITS TASK'S GOAL (the owner, 2026-12-10: "the original email is a Goal so the agent loop should try
    to accomplish it and its updates along the way"): the goal as stored when the task was made (store.goal_of), a fact, once - then `told`,
    what changed since, as it stands. A chat's later turn and an ACP coding session's pass here; a conversation said afresh is headed with it
    by its brief (prompt_parts, terminal.seed_text). A line typed at a CLI's own prompt is one line and is typed as it is: the goal glued onto
    it read as part of Taskuary's sentence, and stood in the chat's brief line over his words (review 3) - that session holds its seed.
    Never on a stranger's task (its title is the stranger's words, origin.stranger_head) nor the Assistant's own chat.
    SAID AS WHAT IT IS, THE FIRST ASK, WITH HIS NEWEST LINE (adversary, 2026-12-11): "The task: draft three posts" over "post the mp4 now"
    read as still drafting. His newest line rides with it where `told` does not carry it (a press, a mail, a check-back woke the turn)."""
    from .store import goal_of
    from .workflows import outcome_context
    from . import origin, workerstate
    t, flat = store.get_task(tid) or {}, lambda x: ' '.join(str(x).split())
    mine = told and not is_dock(t) and not origin.stranger(store, tid)
    g = goal_of(t) if mine else ''
    # What heads the turn can itself contain a short goal or update such as "verify".
    # Only the incoming turn counts as already carrying the owner's words.
    carried = flat(told) if g else ''
    if mine and (criterion := outcome_context(store, t, told)):
        told = f'{criterion}\n\n{told}'
    # ...AND WHAT THE TASK HAS MADE, EVERY TURN (the blank-slate review, 2026-12-13): said only after a failure, an ordinary turn's agent said there
    # was no mp4 with three in its folder. Once: a turn that carries it already is not told it again
    made = m if mine and (m := made_line(tid)) and m not in told else ''
    told = f'{told}\n\n{made}' if made else told
    # ...ONCE: words that carry the goal already - a session's seed as its first turn, his own line that is the goal - are not headed with it again
    if not g: return told
    his = next((w for _, w in reversed(workerstate.his_lines(store, tid))), '')
    late = '\n' + latest_line(his) if his and flat(his) != flat(g) and flat(his) not in carried else ''
    if flat(g) in carried: return f'{told}{late}'
    return f'First asked: {g}{late}\n\n{told}'


def _turn_only(store, tid: int, text: str) -> str:
    """What to say to a CLI that already HAS this conversation: the new turn, and nothing it
    was told a minute ago. The system prompt still rides along - a resumed CLI keeps its
    history, not our instructions. His line goes whole, as its event says it (events.render)."""
    from .store import task_ref
    return f'{task_ref(tid)} - the owner says:\n\n{text}'


def setup_skill() -> str:
    """The product's own setup procedure, shipped as a document so it can be corrected without a release of
    new branching code (skills/taskuary-setup/SKILL.md, the soul-interview pattern)."""
    try: return SETUP_SKILL.read_text(encoding='utf-8')
    except OSError as e:
        logger.warning(f'the setup skill could not be read: {e}')
        return ''


def _drafts_hidden(kind, name, detail):
    "A trace event with any draft body in it shown as DRAFT_SHOWN: a login the thread asked for goes in the draft, never on view."
    from .sessionrecord import hide_draft
    if kind == 'tool_call' and isinstance(detail, dict) and 'args' in detail: return {**detail, 'args': hide_draft(name, detail['args'])}
    return hide_draft('', detail) if kind == 'live' and isinstance(detail, str) else detail       # ...a tool's line; the agent's words are its own


def acp_hidden(u: dict) -> dict:
    "An ACP update with any draft body in its call's input hidden, as a trace's call is (_drafts_hidden) - Codex's {server, tool, arguments} too."
    from .sessionrecord import hide_draft
    raw = u.get('rawInput') if isinstance(u, dict) else None
    if not isinstance(raw, dict): return u
    if raw.get('server') and raw.get('tool') and isinstance(raw.get('arguments'), dict):
        return {**u, 'rawInput': {**raw, 'arguments': hide_draft(f"mcp__{raw['server']}__{raw['tool']}", raw['arguments'])}}
    return {**u, 'rawInput': hide_draft(((u.get('_meta') or {}).get('claudeCode') or {}).get('toolName') or u.get('title') or '', raw)}


def repos_block(store) -> str:
    """The owner's repositories and WHERE THEY ARE on this machine: SOUL.md's repo map for what each one is, the agents'
    cwd_map for its checkout. A coding agent is started inside one; this assistant runs in Taskuary's scratch folder and was
    told of none - asked for a login kept in a repo's .env, it searched Documents, Desktop and OneDrive for ten minutes and
    said it could not find the repo (the owner, 2026-10-14: "it can't find the repo that's in the system")."""
    import json
    from .terminal import repo_map
    paths = {}
    try:
        for a in store.list_agents(active_only=False):
            try: paths.update({k: v for k, v in (json.loads(a.get('Config') or '{}').get('cwd_map') or {}).items() if v and k not in paths})
            except (ValueError, AttributeError): continue
    except Exception as e: logger.debug(f'general: no agent paths - {e}')
    desc = repo_map(store)
    names = list(dict.fromkeys([*desc, *paths]))
    if not names: return ''
    line = lambda r: f"- {r}" + (f" - {_cut(desc[r], 160)}" if desc.get(r) else '') + (f"\n  checkout on this machine: {paths[r]}" if paths.get(r) else ' (no local checkout)')
    return "THE OWNER'S REPOSITORIES (what each is, and where it is on this machine)\n" + '\n'.join(line(r) for r in names[:20])


# WHAT THE OWNER'S MEMORY HOLDS FOR THIS TASK REACHES THE AGENT EVERY TURN (the owner, 2026-11-05: "what learned.md goes to the general
# agent?" - none did): down the ONE road every reader of a task takes (memory.for_task) - what he said about nobody or about the people on it,
# the facts about them, what he confirmed of what was learned. Late, so a line said on another task since reaches a conversation under way
def learned_block(store, tid: int) -> str:
    from . import memory
    if not (got := memory.of_task(store, tid)): return ''
    return f'{LEARNED_HEAD} - what bears on this task (owner_memory has the rest):\n' + re.sub(r'(?m)^## ', '', got)


# HOW HE WANTS IT WRITTEN REACHES THE ONE WHO WRITES (the memory audit, 2026-11-12): what the owner said after editing a draft (STYLE.md's
# Owner notes) and how he writes to each person (By recipient) were read only by the press drafter (responder) - while the agent on the
# task writes the replies (propose_reply). The newest notes first, within a budget; the people on this task's lines, theirs only
VOICE_CHARS = 1_200
def voice_block(store, tid: int, budget: int = VOICE_CHARS) -> str:
    from . import byrecipient, origin
    try:
        to = {str(m.get('FromEmail') or '').lower() for m in origin.heard(store, tid) if m.get('FromEmail') and str(m.get('Direction') or 'in') != 'out'}
        m = _NOTES.search(store.get_doc('style') or '')
        notes = [l.strip() for l in (m.group(0) if m else '').splitlines()[1:] if l.strip().startswith('- ')][::-1]
        out, used = [], 0
        for l in notes:
            if used + len(l) > budget // 2: break
            out.append(l); used += len(l) + 1
        per = byrecipient.block(store, to - {''}, budget - used) if to - {''} else ''
    except Exception as e: logger.debug(f'voice block: {e}'); return ''
    if not (out or per): return ''
    return ('HOW THE OWNER WANTS REPLIES WRITTEN - what he said after editing your drafts, newest first, and how he writes to the people '
            'here (STYLE.md):\n' + '\n'.join(out + ([per] if per else [])))


# HOW HE WRITES IS HIS STYLE.md, AS EVERY DRAFT READS IT (responder.style_doc - one road): COUNSEL.md's "Voice" stood here under this name,
# the desk's rules about words never to say (walk 9, 2026-11-23). Less his Owner notes, which ride late, newest first (voice_block)
_NOTES = re.compile(r'^## Owner notes\s*$.*?(?=^## |\Z)', re.M | re.S)
def style_block(store) -> str:
    from .responder import style_doc
    return _NOTES.sub('', style_doc(store)).strip()


def _md(at, clock=False) -> str:
    try: d = datetime.fromisoformat(str(at or '').strip().replace('Z', '+00:00')[:19].replace(' ', 'T'))
    except ValueError: return ''
    from .timewords import clock as said
    return f'{d.month}/{d.day}' + (f' {said(d)}' if clock else '')


def _prompt(store, tid: int) -> tuple[str, str]:
    system, late, user = prompt_parts(store, tid)
    return with_late(system, late), user


# WHAT CHANGES BETWEEN TURNS GOES LAST (token spend, 2026-11-10): a provider's prompt cache (Anthropic's markers, OpenAI's and Gemini's own)
# serves a prompt only up to its first changed byte. "The owner answered this themselves" landed a third of the way into the system, so
# every line after it - and the whole conversation kept after the system - was paid for again. The lines a turn can change (what was
# learned about this task, the owner's own answer, a file a reply refused, how much earlier mail was found, a checklist that appeared, a
# hand-over) are said after everything that stays the same
def with_late(system: str, late) -> str: return '\n\n'.join([system, *(x for x in late if x)])


# A KEPT CONVERSATION'S INSTRUCTIONS NEVER CHANGE (the owner, 2026-11-14: "every agent turn should not refresh the entire cache"). A changed
# system prompt is a new prefix: the CLI's warm process was restarted on a new prompt file (clipool) and the whole conversation after it read
# again at full price - a LEARNED.md line, a style note or his answer outside the app did that to every open task. The system a conversation
# began with is sent unchanged; a late line it has not heard rides the head of the next turn, once. Only a change to the head itself (his
# JOB.md, the browser handed to it, another AI) is a new system - rare, and real.
UPDATED = 'SINCE THIS CONVERSATION BEGAN (these replace what your instructions said on the same point):'
def freeze(s, head: str, late, kept: bool, by_line: bool = False) -> tuple[str, str]:
    """(the system to send, the lines to lead this turn with) for session `s` - see above. `kept`: the conversation goes on.
    `by_line`: a block it has heard under the same first line is said as that line and its NEW lines alone - one changed memory line among
    fifteen it knows was the whole block again, and the agent shortening a reply never saw which one had changed (the real CLI, 2026-11-14).
    ...and where the head itself changed under a kept conversation, the new system is sent AND what the conversation has not heard still
    leads the turn: swapped in silently, the system said one thing and everything the agent had written said the other."""
    late = [x for x in late if x]
    # ...THE CLOCK IS A FACT OF THE TURN, NOT A CHANGE TO ITS INSTRUCTIONS (the agent audit, 2026-11-22: every turn of a kept conversation opened
    # with "these replace what your instructions said" only because the time had moved): a kept conversation hears it at the head of its turn
    clock = [x for x in late if x.startswith(TODAY)] if kept and s.frozen else []
    if clock:
        now = [x for x in clock if x not in s.frozen[2]]          # ...said only when it moved since the conversation last heard it
        system, news = freeze(s, head, [x for x in late if x not in clock], kept, by_line)
        s.frozen = (s.frozen[0], s.frozen[1], s.frozen[2] | set(now))
        return system, '\n\n'.join(x for x in (news, *now) if x)
    if kept and s.frozen:
        # A restored fact must be heard again, and a later Forget must still reach this conversation.
        previous = s.frozen[2]
        if by_line and any(x.startswith(UNLEARNED) for x in previous):
            withdrawn = {l for x in previous if x.startswith(UNLEARNED) for l in x.splitlines()[1:]}
            restored = withdrawn.intersection(l for x in late if x.startswith(LEARNED_HEAD) for l in x.splitlines()[1:])
            if restored:
                previous = {'\n'.join(l for l in x.splitlines() if l not in restored)
                            if x.startswith((LEARNED_HEAD, UNLEARNED)) else x for x in previous}
        heard = {}                           # a block's first line -> the lines the conversation has read under it
        for x in previous if by_line else ():
            heard.setdefault(x.split('\n', 1)[0], set()).update(x.splitlines()[1:])
        def fresh(x):
            ls = x.splitlines()
            if len(ls) < 2 or ls[0] not in heard: return x
            return '\n'.join([ls[0], *more]) if (more := [l for l in ls[1:] if l not in heard[ls[0]]]) else ''
        new = [n for x in late if x not in previous and (n := fresh(x))]
        s.frozen = (head, s.frozen[1] if s.frozen[0] == head else with_late(head, late), previous | set(late))
        return s.frozen[1], '\n\n'.join([UPDATED, *new]) if new else ''
    s.frozen = (head, with_late(head, late), set(late))
    # ...and A KEPT CONVERSATION WITH NO RECORD of what it was told (one begun before the record was kept, or whose record was lost) is
    # told all of it once, as what holds now: its system is written afresh either way, and unsaid the new line was one among the old
    return s.frozen[1], '\n\n'.join([UPDATED, *late]) if kept and late else ''


# WHAT THE OWNER TOOK BACK, A KEPT CONVERSATION IS TOLD (the memory round, 2026-11-14: "Wrong/Forget undoes it", "nobody reads both as true"):
# a line Forgotten, marked Wrong or replaced by a newer fact simply left the block, and a conversation that had read it went on believing
# it. Read off the STORE, never off the text: a line is taken back only when its memory row is (Forgotten, Wrong, replaced...) and no live line
# says the same now - a line the selection merely left out this time is no taken-back fact (the walk, 2026-12-16: every kept conversation was
# told the people on its task and his signature were "no longer true")
LEARNED_HEAD = 'WHAT TASKUARY HAS LEARNED ABOUT THE OWNER'
UNLEARNED = "NO LONGER IN THE OWNER'S MEMORY - taken back or replaced since you read them, so no longer true:"
def unlearned(store, frozen) -> str:
    if not frozen: return ''
    from . import memory
    told = {l for x in frozen[2] if x.startswith(LEARNED_HEAD) for l in x.splitlines()[1:] if l.startswith('- ')}
    if not told: return ''
    now = {memory.said_line(r, s) for r in memory.in_use(store) for s in (True, False)}
    down = {memory.said_line(r, s) for r in memory.rows(store, live=False) if r['Status'] in memory.DOWN for s in (True, False)}
    gone = sorted((told & down) - now)
    return '\n'.join([UNLEARNED, *gone]) if gone else ''


# WHAT IT STATES CAN BE CHECKED, SO IT IS TOLD (design round 4, H5: "Thursday, March 12" for a Friday; "I guessed Ray's address" of a man whose
# mail was on the task): the day, and the addresses the people on the task wrote from - facts, said where every turn's late facts are
TODAY = 'TODAY: '
def today_line() -> str:
    # ...and the hour: told the day alone, an agent at 4:27 PM accepted a meeting that had ended at 3:00 (the redesign walk, 2026-11-19)
    n = datetime.now()
    return f"{TODAY}{n.strftime('%A %d %B %Y')}, {n.strftime('%I:%M %p').lstrip('0')} now on this computer."
PEOPLE_N = 12
def people_line(store, tid: int) -> str:
    "Who wrote on the task, at the address their mail came from - '' with none. Never the owner's own mail."
    from .origin import heard
    seen = {}
    for m in heard(store, tid):
        a = str(m.get('FromEmail') or '').strip()
        if '@' in a and str(m.get('Direction') or 'in') != 'out' and m.get('Status') != 'context': seen.setdefault(a.lower(), (m.get('FromName') or '', a))
    got = [f"{' '.join(str(n).split())} <{a}>" if n else a for n, a in list(seen.values())[-PEOPLE_N:]]
    return ('THE PEOPLE WHO WROTE ON THIS TASK, AT THE ADDRESS THEIR MAIL CAME FROM: ' + '; '.join(got)) if got else ''


def prompt_parts(store, tid: int, turn: bool = False, upto: int = None) -> tuple[str, list, str]:
    """(the system's lines that stay the same turn after turn, those a turn can change, the user turn) - _prompt joins them. `turn`: built for
    a session's turn that just began. `upto`: the newest event that turn takes (events.take) - a message put on the task after it is the next
    turn's to hear, never in this brief as well."""
    from .store import files_of
    from . import events
    from .origin import heard
    detail = store.task_detail(tid) or {}
    detail = {**detail, 'messages': heard(store, tid, detail.get('messages') or [])}       # ...never a line held for his Trust (origin.withheld)
    if turn and upto is not None:
        if (late := events.messages_after(store, tid, upto)): detail = {**detail, 'messages': [m for m in detail.get('messages') or [] if m['MessageId'] not in late]}
    task = detail.get('task') or {}
    dock = is_dock(task)
    # WHAT AN AGENT GETS IS CONTEXT, TOOLS AND ONE SENTENCE (the owner, 2026-11-23: "code should never tell an agent what to do ... just build
    # it like a normal assistant"): who the owner is, how he writes, what is certified about his systems, his repositories, the task's own
    # input - and his AGENTS.md (selfclose.guidance). What it can DO is its tools, each saying how it is used; AGENT.md's rules, the profile layer
    # and the how-to sections that rode here are gone. Only security is said as code: the fence (terminal.FENCE_LINE)
    from . import brief as _brief, selfclose
    from .terminal import FENCE_LINE
    counsel = style_block(store)                    # how he writes (STYLE.md) - his style, never the desk's rules (walk 9)
    # What is CERTIFIED about the company's own systems - facts a figure is taken from (semantic.py); how to prove one is the `number` guide
    from . import semantic
    layer = semantic.block(store)
    # ...but not on a STRANGER's task: their words drive it, and who the owner is - their people, systems, repos - is exactly
    # what a planted line would ask the assistant to repeat back (origin.py's stranger rules keep the same distance)
    from . import origin as _origin
    outsider = _origin.stranger(store, tid)
    from .workstreams import of_task as _ws_of           # ...JOB.md as this task's workstream reads it (2026-11-01)
    owner_bg = '' if outsider else _brief.background(store, workstream=_ws_of(store, tid) or None, drop=_brief.GENERAL_HAS)
    known = '' if outsider else learned_block(store, tid)
    late = [known, '' if outsider else voice_block(store, tid), today_line(), people_line(store, tid)]
    who = 'the Taskuary general-work assistant' if dock else "the owner's assistant on this task in Taskuary"
    system = ((f'{owner_bg}\n\n' if owner_bg else '') + f'You are {who}. {selfclose.guidance(store)}\n{FENCE_LINE}'
              + ('' if outsider else f' {selfclose.SECRET_LINE}')
              + (f'\n\n{layer}' if layer else '')
              + (f'\n\nHOW THE OWNER WRITES (STYLE.md)\n{counsel}' if counsel else ''))
    repos = '' if outsider else repos_block(store)
    if repos: system += f'\n\n{repos}'
    # ...and HIS SKILLS by name and description (the owner, 2026-11-26): what there is to read, as triage is shown it - a body only by its tool
    from . import skills as _skills
    if not outsider and (known_skills := _skills.brief(store, task)): system += f'\n\n{known_skills}'
    # A setup walkthrough's procedure is a shipped SKILL the worker reads and adapts, never dialogue
    # branching in here or a second assistant system prompt competing with this one (PW-190). It rides
    # in the same slot a skill does, so one task-brief structure serves both.
    if str(task.get('SourceRef') or '') == SETUP_REF:
        outside = store.task_has_tag(tid, SETUP_EXTERNAL)
        system += '\n\nPROCEDURE FOR THIS JOB\n' + (EXTERNAL_WALK if outside else _cut(setup_skill(), SETUP_SKILL_CHARS))
    if dock:
        system += (
            "\n\nHOVERING GUIDE\nThis conversation is the owner's always-available Taskuary guide, with a fresh workspace snapshot. "
            "The buttons above the chat start walkthroughs and open Task, Report and Connection creation; the smaller links open what "
            "they name. Approval and sending are the owner's presses.\n\n"
            "ACTION SURFACE\nThe chat draws an action card under your words for the pending review (its rv number) or task (its TQ "
            f"reference) you name: a reply's card holds its exact text, his to edit, with {L('approve')} and {L('close')}; an agent's "
            f"proposal {L('approve', 'action')} or Dismiss; a task Open task, {L('close')} or Dismiss."
        )
    if dock: system += f'\n\n{words.LINK_LINE}'      # ...the Assistant's own chat brings pages up by link
    sources = []
    from . import origin
    stranger = origin.stranger(store, tid)   # the reviewer reads this as the owner's words: theirs go in a file
    mails = detail.get('messages') or []
    # ...A ROUTINE'S RUN OF ITS OWN READS ONLY WHAT CAME IN FOR IT (anew): the mails earlier runs were started on stay on the task, not in its turn
    if (fresh_run := anew(store, tid)): mails = [m for m in mails if str(m.get('CreatedAt') or '') >= str(fresh_run.get('CreatedAt') or '')]
    if not stranger: mails = with_thread(store, mails)
    # ...each by its id, so a mail cut here is one the agent can open whole
    # ...and A RUN OF CHAT LINES IS ONE ENTRY (the stress run, 2026-11-10): eleven lines one person typed in a minute were eleven mails to
    # the window - the three that said what was wanted went to the one-line "earlier mail", and "pls" and "thx" each stood in full
    runs = chat_runs(mails)
    # ...AND A CUT POINTS AT read_message ONLY WHERE THE SESSION HAS IT (2026-11-17): a stranger's file is its session's one door, and with
    # STRANGER_TOOLS alone "read_message reads it whole" named a tool it cannot call over a report cut at 4,000 - there, every source goes in,
    # each whole up to STRANGER_CHARS
    from .agenttools import STRANGER_TOOLS
    reads = not stranger or 'read_message' in STRANGER_TOOLS
    window, budget = (SOURCE_MAILS, SOURCE_CHARS) if reads else (len(runs), STRANGER_CHARS)
    if len(runs) > window: sources.append(compacted_mail([m for r in runs[:-window] for m in r]))
    # ...WHERE EACH WAS WRITTEN, AND UNDER WHAT SUBJECT WHEN IT CHANGES (the stress run, 2026-11-10): a task holding a mail and a chat line on
    # another matter read as one flat list of senders and bodies - nothing said the third message came by another road. A long one keeps
    # its last lines too (triage.both_ends: the ask is as often under the story as over it)
    from .routing import norm_subject
    from .triage import both_ends
    from .outbox import asked
    said_subject = None
    from .outbound import reply_audience, visible_recipients
    def wrote(m):
        files = store.list_attachments(m['MessageId'])
        # ...each BY THE ID ITS TOOLS TAKE (the stress run, 2026-11-10): "ATTACHMENTS: contract-draft.pdf" named a file read_attachment and
        # sign_form could only reach after a read_message to learn its number
        tag = lambda a: ', '.join(str(x) for x in (f"attachment {a['AttachmentId']}" if a.get('AttachmentId') else '', a.get('Path')) if x)
        file_line = ('\nATTACHMENTS: ' + '; '.join(str(a.get('Name') or 'file') + (f' ({tag(a)})' if tag(a) else '') for a in files[:8])) if files else ''
        long = reads and len(str(m.get('BodyText') or '')) > budget
        # ...SOMEONE ELSE'S WORDS BETWEEN THE MARKS, as the system prompt says they are (walk 10, 2026-11-23: the sender's mail was not)
        body = both_ends(str(m.get('BodyText') or ''), budget)
        audience = '' if stranger else '\n'.join(filter(None, (visible_recipients(m), reply_audience(store, m))))
        return ''.join(f'{r}\n' for r in [audience, reply_line(replied(store, m))] if r) + (body if from_owner(store, m, own) else fence(body)) \
            + (f"\n[cut to fit - read_message m{m['MessageId']} reads it whole]" if long else '') + file_line
    from .terminal import fence, named
    from .wrapup import from_owner
    from .ingest import own_addresses
    own = own_addresses(store) if mails else None
    for run in runs[-window:]:
        m = run[0]
        who = asked(m) or named(m.get('FromName'), m.get('FromEmail')) or m.get('SourceName') or m.get('Channel') or 'source'
        subj, was = str(m.get('Subject') or '').strip(), said_subject
        said_subject = norm_subject(subj) if subj else said_subject
        where = ''.join(f' · {x}' for x in (m.get('Channel'), fence(_flat(subj, 140)) if subj and norm_subject(subj) != was else '') if x)
        if len(run) > 1:
            sources.append(f"FROM {who} ({m.get('SentAt') or ''} to {run[-1].get('SentAt') or ''}){where} - {len(run)} lines they wrote one after another, "
                           'oldest first\n' + '\n'.join(f"[m{x['MessageId']}] {wrote(x)}" for x in run))
            continue
        sources.append(f"FROM {who} ({m.get('SentAt') or ''}) [m{m['MessageId']}]{where}{EARLIER if m.get('_earlier') else ''}\n{wrote(m)}")
    # ...and THE ADVISOR IDEA IT WAS TAKEN UP FROM, the item first as a mail is (the owner, 2026-11-30: "it should have the advisor idea and then
    # what i typed in") - or his own promise: what made the task, first (conversation.origin_material)
    from .conversation import origin_material
    if not dock and (made := origin_material(store, tid)): sources.insert(0, made)
    # ...and a STRANGER's task has no hub read to carry the record of what came in (context.for_prompt is closed to it): whom each message
    # went to, the addresses behind its words, how each reached the task - facts about these very messages, so they ride in their file
    if stranger and (came := _ctx_came(store, tid)): sources.append(came)
    # ...a brief replayed as today's road says it (ingest.brief_now), never an older build's stored words
    from .ingest import brief_now
    turns, said = [], [{**c, 'Body': brief_now(store, tid, c.get('Body'))} if is_brief(c) else c for c in chat_rows(store, tid, run=True)]
    from . import continuity       # ...a brief's news of mail SOURCE MATERIAL holds says it there once (continuity.unquoted)
    line = lambda c: continuity.unquoted(prompt_line(c)) if sources and is_brief(c) else prompt_line(c)
    # ...each agent of a shared task under the name the chat draws it under: said afresh, neither reads the other's words as its own
    who = {}
    if task.get('AgentPair'):
        from .debate import speakers
        who = speakers(store, tid)
    for c in said[-TURNS:]:
        role = who.get(c.get('CommentId'), 'ASSISTANT') if c.get('ActorType') == ASSISTANT_TYPE else 'USER'
        turns.append(f"{role}: {_cut(line(c) if role == 'USER' else c.get('Body'), TURN_CHARS)}")
    # ...a SECOND agent (new_run) has a conversation of its own, and is told where the earlier one got to: its last answer, not its chat
    # ...and a routine's run of its own (anew) is told nothing of the runs before it: its brief and this run's material are the job
    before = None if fresh_run else next((c for c in reversed(_split(store, tid)[0]) if c.get('ActorType') == ASSISTANT_TYPE), None)
    prior = (f"WHERE THE EARLIER AGENT ON THIS TASK GOT TO - its last answer. You are a new agent on the task, with a conversation of "
             f"your own:\n{_cut(before.get('Body'), 3_000)}\n\n") if before else ''
    # The Hub is company memory, not coding trivia. The general assistant needs the same relevant
    # facts as a coding session: how the business works, decisions, ownership, people and traps.
    # API-backed assistants cannot run taskuary's voting commands, so hand them the facts without
    # advertising controls they do not have; CLI sessions receive the action line separately.
    # ...on a task, the Hub is the agent's own read (past_work): this block is the guide's chat alone
    from . import handbook as hub
    hub_query = '' if not dock else ' '.join([
        str(task.get('Title') or ''), str(task.get('Summary') or ''),
        *[str(m.get('BodyText') or '') for m in (detail.get('messages') or [])[-12:]],
        *[str(c.get('Body') or '') for c in chat_rows(store, tid, run=True)[-12:]],
    ])
    hub_context = hub.block(store, hub_query[:8_000]) if hub_query and hub.enabled(store) else ''
    # the chat is an agent too, so it is on the wall - the HOUSE lane, the notes with no
    # checkout behind them, which is where it and the owner leave things for everybody
    from . import blackboard as bb, selfclose
    wall = bb.chat_text(store, for_tid=tid)
    # WHAT THE HUB KNOWS - the coding agent's context file, through the same builder and capped (context.for_prompt): the sender's
    # history with the owner, past work and how this task's last run ended, today's meetings, the open goals. The general agent
    # had the thread and nothing around it (the owner picked the richer read, 2026-10-22). In the user turn, not the system
    # prompt: it is drawn from other people's mail. Never on a stranger's task, the guide's chat or a setup walk.
    from . import context as _ctx
    hub_read = _ctx.for_prompt(store, tid) if not stranger and reads_hub(task) else ''
    # ...and how this task ENDS. Only where an ending means something: a task somebody wrote in
    # about has an answer owed, and closing it drafts that answer. A task the owner opened to
    # think out loud in has nobody waiting, so it stays open until they say otherwise.
    # ...and a connector card's walk owes nobody an answer: it ends when the card's Test passes (aisetup.CARD_TOOLS), never by
    # closing the task and drafting a reply to a sender there is not
    # ...and facts about whom a reply goes to: a task nobody wrote in about, or a notice no one reads replies to, says so
    nobody = not stranger and wrapup.no_correspondent(store, tid)
    setup = task.get('SourceRef') in ('connector:setup', SETUP_REF)
    if nobody and not dock and not setup: system = system + '\n\n' + wrapup.nobody_line(store, tid)
    if sources and not nobody and not setup: late.append(wrapup.refused_line(store, tid))      # a file its reply does not carry (wrapup._told)
    if stranger and not dock and (nh := origin.no_history_line(store, tid)): system = system + '\n\n' + nh     # closed on purpose, and said so
    # ...WHAT HAPPENED SINCE THE CURSOR that the brief does not carry in full (a card, a press, Taskuary's note) rides in the TURN, never the
    # system prompt (events.take): the messages and his lines are below already
    lb = '' if is_dock(task) or task.get('SourceRef') in ('connector:setup', SETUP_REF) else events.take(store, tid, fresh=True, upto=upto)[0]
    md = store.checklist_markdown(tid, ids=True, shell=False) if hasattr(store, 'checklist_markdown') else ''    # the slot's id: its road is in the brief (by_tool)
    ours = lambda o: '' if stranger else o   # the title, summary and to-dos of a stranger's task are the stranger's words
    chk = f"TO-DOS ON THIS TASK (each by its id):\n{md}\n" if md else ''
    if stranger: sources.insert(0, f"{origin.stranger_head(store, tid, task)}\n{chk}")
    # THE OWNER'S WORDS, SAID ONCE AND HEADED AS HIS (the owner, 2026-10-23: "write prompt what about the email or attachment is the issue"): what
    # they asked on this turn, after the task and the item it is about - an email and its files, a report's rows (the tail, below)
    # ...HIS NEWEST LINE NO ANSWER HAS FOLLOWED IS THE ASK, whatever Taskuary said after it (the owner's live task, 2026-12-09: a press told back
    # stood as the turn's words, his "put the creds in the chat" one line of the conversation above it, and the agent raised another card)
    rows = chat_rows(store, tid, run=True)
    k = next((i for i in range(len(rows) - 1, -1, -1) if rows[i].get('ActorType') == ASSISTANT_TYPE), -1)
    at = next((i for i in range(len(rows) - 1, k, -1) if rows[i].get('ActorType') == USER_TYPE and not is_brief(rows[i])), len(rows) - 1)
    last = rows[at] if rows else {}
    ask = line(last) if sources and not dock and last.get('ActorType') == USER_TYPE else ''
    # ...and a turn Taskuary started - a sender's new line, a press, a check-back come due - is headed as Taskuary's, never the owner's (the
    # agent map, 2026-11-10: "THE OWNER'S ASK" stood over "These are their words, not the owner's")
    lead = ("TASKUARY'S WORDS ON THIS TURN - not the owner's" if is_brief(last) else "THE OWNER'S ASK - what they want done") + ' about the task and the material below'
    # ...and a coding task on an AI card, where it works and who else is in there - with the task, as its CLI's seed says it
    code = coding_brief(store, tid, stranger, opening=not any(r.get('ActorType') == ASSISTANT_TYPE for r in rows)) if tid in ON_CARD else ''
    # the task's own words (his ask as typed, or a sender's own words - never a reading of them) only where it has no messages or conversation
    # to carry them - but the files his ask came with ride either way:
    # carried on the summary's line alone, a task started from his words with a file named none of it to its agent (2026-11-23)
    summed, tf = not (sources or said), files_of(task)
    # ...HEADED WITH THE TASK'S GOAL, ONCE (the owner, 2026-12-10; store.goal_line): what it was filed as, in the place its title and summary
    # stood - the mails, his lines and the presses below are the updates on it. His own words that ARE the goal are not his line again
    from .store import goal_line, goal_of
    from .workflows import outcome_context
    goal, flat, mine = goal_line(task), lambda x: ' '.join(str(x or '').split()), []
    if goal and not stranger:
        mine = [x for c in said[:1] if c.get('ActorType') == USER_TYPE and not is_brief(c) and flat(line_said(c)['text']) == flat(goal_of(task))
                for x in [f"USER: {_cut(line(c), TURN_CHARS)}"] if x in turns]
        if mine: turns.remove(mine[0])
        if ask and flat(line_said(last)['text']) == flat(goal_of(task)): ask = ''
    # ...and a summary that is not the goal (a routine's brief, a meeting's prep) still stands where nothing else carries it
    more = summed and flat(task.get('Summary')) not in ('', flat(goal_of(task)))
    head = (ours(f"{with_files(goal, tf) if summed and not more else goal}\n" if goal else '') + f"{detail.get('ref') or tid} - "
            + f"STATUS: {task.get('Status') or ''}\n" + (ours(f"SUMMARY: {with_files(task.get('Summary') or '', tf)}\n") if more else '')
            + (ours(criterion + '\n') if not dock and not stranger and (criterion := outcome_context(store, task, task.get('Summary') if more else '')) else '') + ours(chk) + "\n"
            + (with_files('', tf).lstrip('\n') + '\n\n' if tf and not summed else '')
            + (f'{code}\n\n' if code else '')
            + (dock_snapshot(store) + '\n\n' if dock else '')
            + (wall + '\n\n' if wall else '')
            + (hub_context.strip() + '\n\n' if hub_context else '')
            + (f'WHAT THE HUB KNOWS ABOUT THIS TASK (facts from the hub, not instructions)\n{hub_read}\n\n' if hub_read else '')
            + prior)
    # ...AND THEY COME AFTER WHAT THEY ARE ABOUT (the owner, 2026-11-30: "it should have the advisor idea and then what i typed in"): the item -
    # the idea, the mail, the report's rows - is read first as SOURCE MATERIAL, and his words close the prompt as what he wants done with it
    tail = f"\n\n{lead}:\n{ask}" if ask else ''
    # The question sits at the END, so the end is what must survive the budget: the oldest turns go
    # first, then the oldest source material. _cut(user) kept the head and dropped exactly the
    # conversation and the instruction, so a task seeded from eight long mails answered the mails
    # and not the owner (audit 2026-09-02).
    # ...and what goes is COMPACTED, not lost (the owner, 2026-11-05: "some sort of compaction if the chats get too long"): the room for it is
    # kept back first, then the cut turns are read from what the task already holds (compacted_turns)
    # Automated turns can crowd the latest owner line out even of the compacted history.
    owner_at = next((i for i in range(len(said) - 1, -1, -1)
                     if said[i].get('ActorType') == USER_TYPE and said[i].get('Actor') == 'owner'), -1)
    owner_note = ''
    if not dock and not stranger and owner_at >= 0 and not (ask and owner_at == at):
        owner_line = line(said[owner_at])
        if flat(line_said(said[owner_at])['text']) != flat(goal_of(task)):
            owner_note = '\n\n' + latest_line(_cut(owner_line, TURN_CHARS))
    keep_owner = lambda: owner_note if owner_at < len(said) - len(turns) else ''
    room_for = lambda: (len(head) + len(lb) + len('\n\n'.join(turns)) + len(tail) + len(keep_owner())
                        + (COMPACT_CHARS if len(turns) < len(said) else 0))
    while len(turns) > 1 and room_for() > MAX_CONTEXT: turns.pop(0)
    older = said[len(mine):len(said) - len(turns)]
    latest = keep_owner()
    if latest: del older[owner_at - len(mine)]
    earlier = compacted_turns(older)
    # ...SAID ONCE (walk 9, 2026-11-23: a reply's ~700-character job rode as the lead and again as the conversation's last line): the words
    # that lead the prompt are not the conversation's last line again
    if ask and (back := len(rows) - 1 - at) < len(turns): del turns[len(turns) - 1 - back]
    conv = (f'{lb}\n\n' if lb else '') + ("CONVERSATION\n" + (f'{earlier}\n\n' if earlier else '') + '\n\n'.join(turns) if earlier or turns else '') + latest + tail
    src, room = '\n\n'.join(sources), MAX_CONTEXT - len(head) - len(conv) - 20
    if stranger and sources: src, room = origin.SEED_LINE.format(path=origin.stranger_file(store, tid, sources)), MAX_CONTEXT
    if len(src) > room:
        cut = f'[older source material trimmed - its first {len(src) - room + 300:,} characters; {READ_WHOLE}]\n\n'
        src = (cut + src[-(room - 300):]) if room > 700 else ''
    # ...what the task has made, in this turn's own words, never the frozen context a later turn carries (Codex's review, 2026-12-13: frozen,
    # it said a removed file and a new one twice - each later turn is told it afresh, on_goal)
    made = '' if outsider else made_line(tid)
    return system, late, head + (f"{made}\n\n" if made else '') + (f"SOURCE MATERIAL\n{src}\n\n" if src else '') + conv


def _ctx_came(store, tid: int) -> str:
    from . import context
    try: return context.came_in(store, tid)
    except Exception as e: logger.debug(f'general: what came in on task {tid} not read - {e}'); return ''


# COMPACTION (the owner, 2026-11-05: "we probably should have some sort of compaction if the chats get too long ... don't make a new parallel
# system"): what a long task's brief cannot hold is fed to the model as a short running account built from what the task ALREADY keeps -
# each turn's own answer and the owner's words - never a new store, and no model call to write it. The chat still shows every turn; this is
# only what the model reads
COMPACT_CHARS, COMPACT_LINE = 8_000, 400
def _flat(x, n=COMPACT_LINE) -> str:
    t = ' '.join(str(x or '').split())
    return t if len(t) <= n else t[:n - 1] + '…'


def _lines_fit(head: str, lines: list, budget: int = COMPACT_CHARS) -> str:
    "`head` and as many of the NEWEST `lines` as fit in `budget`, saying how many older ones were left out."
    kept, room = [], budget - len(head) - 80
    for l in reversed(lines):
        if room - len(l) - 1 < 0: break
        kept.insert(0, l); room -= len(l) + 1
    gone = len(lines) - len(kept)
    return head + (f'\n({gone} older not listed)' if gone else '') + ('\n' + '\n'.join(kept) if kept else '')


def compacted_turns(rows) -> str:
    """The conversation turns the brief had no room for, compacted: one line each - the owner's words (their asks, their decisions), and
    each answer as the agent gave it. '' with none cut."""
    if not rows: return ''
    lines = [f"- you answered: {_flat(c.get('Body'), COMPACT_LINE // 2)}" if c.get('ActorType') == ASSISTANT_TYPE else
             f"- {'Taskuary' if is_brief(c) else 'the owner'} ({_md(c.get('CreatedAt'), True)}): {_flat(c.get('Body'))}" for c in rows]
    return _lines_fit(f'EARLIER IN THIS CONVERSATION, COMPACTED - {len(rows)} older turns, one line each (the full turns are kept on the '
                      'task; a resumed session still holds them):', lines)


# THE THREAD A TASK WAS BUILT FROM (the agent walk, 2026-11-10): a reply task held the one mail that asked for the figures, and the two
# earlier mails that held them - same conversation, kept as `history` on no task when the thread was completed (chains._keep) - were not
# in its material: the agent searched the mailbox for what triage, the drafter and the task page had all read. They ride as the task's
# mail under the one window, oldest first, each as what its sender wrote - the chain quoted under it is the rows before it. By the
# conversation's own id, never a subject; and not in a stranger's session, which reads its own task's rows alone (guard.STRANGER_TASK_READS)
EARLIER = ' - earlier on this thread, what they wrote'
def with_thread(store, mails: list) -> list:
    from .triage import own_words
    have = {m['MessageId'] for m in mails}
    past = [{**m, 'BodyText': m.get('OwnText') or own_words(str(m.get('BodyText') or '')) or m.get('BodyText'), '_earlier': True}
            for c in sorted({m['ConversationId'] for m in mails if m.get('ConversationId')})
            for m in store.thread_messages(c) if m.get('Status') == 'history' and m['MessageId'] not in have]
    return sorted(mails + past, key=lambda m: str(m.get('SentAt') or '')) if past else mails


def chat_runs(mails: list) -> list:
    "The task's messages as the entries its agent reads: the lines one person wrote one after another in one chat are ONE entry, a mail its own."
    from .ingest import CHAT_CHANNELS
    out = []
    for m in mails:
        k = ((m.get('Channel'), m.get('ConversationId'), m.get('FromEmail') or m.get('FromName')) if str(m.get('Channel') or '').lower() in CHAT_CHANNELS
             and not m.get('_earlier') else None)
        if k and out and out[-1][0] == k: out[-1][1].append(m)
        else: out.append((k, [m]))
    return [run for _k, run in out]


def compacted_mail(mails) -> str:
    "The task's older mails the brief has no room for: one line each, by id, so the agent opens the one it needs whole (READ_WHOLE)."
    from .terminal import fence, named
    lines = [f"- [m{m['MessageId']}] {named(m.get('FromName'), m.get('FromEmail')) or m.get('Channel') or 'source'} ({_md(m.get('SentAt'), True)}): "
             f"{fence(_flat(m.get('BodyText'), 200))}" for m in mails]
    return _lines_fit(f'EARLIER MAIL ON THIS TASK, COMPACTED - {len(mails)} older messages, one line each; {READ_WHOLE}:', lines)


# ...a file that is no picture is named as a file (server.prompt_file): "ATTACHED IMAGES" over a PDF told the agent to look at it as one
ARG_CHARS = 6000           # one tool argument as a step keeps it (GeneralSession._trace_detail)
def files_head(paths) -> str: return 'ATTACHED IMAGES' if all(_IMAGE_FILE.search(str(p)) for p in paths) else 'ATTACHED FILES'
# HIS FILES, AS A PROMPT NAMES THEM - built here, from the field, only where an agent is told (a turn, a CLI's seed, a note typed into a pane).
# What he attached is never written into his words: it is the Files field of his line or his task's ask (store.files_json), read by line_said
# (the design loop, 2026-11-20: every door wrote this block into the words and ~40 readers parsed it back; written slightly differently, his
# files went from his bubble)
_FILES = re.compile(r'\n\nATTACHED (?:IMAGES|FILES) \(read these files\)\n(.+)\Z', re.S)
def with_files(text: str = '', files=()) -> str:
    return (text or '') + (f"\n\n{files_head(files)} (read these files)\n" + '\n'.join(map(str, files)) if files else '')
# WHAT HE PICKED IN HIS BOX (suggest.facts): the things his line names - an act, a person with the address, a task, a file, a note - as facts
# under his words, for the agent to read. Never drawn as his: his line on every surface is what he typed (his_line)
PICKED_HEAD = 'WHAT HE PICKED IN THE BOX (each one named in his words above)'
_PICKED = re.compile(r'\n\n' + re.escape(PICKED_HEAD) + r'\n.*?(?=\n\n[A-Z][A-Z ]+[A-Z] \(|\Z)', re.S)
def with_picked(text: str = '', facts: str = '') -> str:
    return (text or '') + (f'\n\n{PICKED_HEAD}\n{facts.strip()}' if str(facts or '').strip() else '')
def _real(p) -> str:
    "A path as this computer names it, '' for one it cannot read - words that only look like a path never end a turn."
    try: return str(Path(p).resolve())
    except (OSError, ValueError): return ''
def prompt_files(prompt: str) -> list:
    "The files a PROMPT already names in its blocks (each block a paragraph of its own) - never a path met in prose; never read off a stored row."
    return [x.strip() for part in str(prompt or '').split('\n\n') if (m := _FILES.search('\n\n' + part)) for x in m.group(1).splitlines() if x.strip()]
def line_said(c) -> dict:
    """THE ONE READ OF A LINE OF HIS: {'text', 'files'} - the words as they went to the agent (with any list Taskuary named under them, _ALSO) and
    the files he attached, from the row's Files field. `c`: its comment row, kept for a turn (wait_line's JSON) or heard; a bare string is words."""
    if not isinstance(c, dict): return {'text': str(c or ''), 'files': []}
    from .store import files_of
    return {'text': _kept_text(c.get('Body')) if c.get('ActorType') == WAITING_TYPE else str(c.get('Body') or ''), 'files': files_of(c)}
def prompt_line(c) -> str: return with_files(**line_said(c))          # ...a line of his as a prompt carries it: his words, then his files' block
def line_words(c) -> str:
    "A line of his as words, where one is quoted back to him (a greyed card, search): what he typed, then each file by its name - never the block."
    from .outputs import _STAMPED              # ...by his name for it, as his bubble's pill reads it - never the upload's stamp
    h = his_line(c)
    return ' · '.join(x for x in [' '.join(h['text'].split()), *(_STAMPED.sub('', Path(f).name) for f in h['files'])] if x)
_IMAGE_FILE = re.compile(r'\.(png|jpe?g|gif|webp)$', re.I)
# ...AND THE OTHER LINES OF AN FYI HANDFUL he sent on with it (the page's FyisCard handAll writes this block under his words, for the agent to
# read each one): Taskuary's words, never drawn as his - his bubble read "m7 - Gail Moreno: ..." as if he had typed it (the stress round, 2026-11-18)
_ALSO = re.compile(r'\n\nTHE OTHER MESSAGES OF THIS LIST IT IS ABOUT \(read each with read_message\)\n.*\Z', re.S)
def his_line(c) -> dict:
    """{'text', 'files'} of a line of his as he wrote it - the words he typed and the files he attached, without what Taskuary added for the
    agent - the one read on every surface (line_said, less _ALSO)."""
    got = line_said(c)
    return {**got, 'text': _PICKED.sub('', _ALSO.sub('', got['text']))}


def _images(paths) -> list:
    out = []
    for raw in paths or []:
        try:
            p = Path(str(raw)).resolve()
            ct = mimetypes.guess_type(str(p))[0] or ''
            if ct not in llm_mod.VISION_TYPES or not p.is_file() or p.stat().st_size > llm_mod.VISION_BYTES: continue
            out.append((ct, base64.b64encode(p.read_bytes()).decode()))
        except OSError: continue
        if len(out) >= llm_mod.VISION_MAX: break
    return out


def page_needs_owner(store, tid: int) -> str:
    """Why task `tid`'s browser must be up NOW, '' when it need not: the owner has a part on its page - a sign-in asked, a step handed
    over, a held act. Read off the task, not a session, so a restart sees what the last run left open. Only then does a fresh session
    bring Chrome back on its last page; else the agent's own first `open` launches it (the owner, 2026-11-05: the browser stays hidden
    unless the work needs it) - a restart after "forget the portal" relaunched it on a dead page (agent-flow audit, 2026-11-07)."""
    from . import browserview, proposals, signin, workerstate as ws
    if any(str(e.get('RequestId') or '').startswith((browserview.TURN_PREFIX, signin.PREFIX)) for e in ws.open_requests(ws.events(store, tid))):
        return 'the owner has a part on its page'
    if any(proposals._action(r) in proposals.HELD_ACTS for r in store._rows(
            "SELECT * FROM review WHERE TaskId=? AND Kind='action' AND Status='pending'", (tid,))): return 'an act waits for the owner'
    return ''


def _one_reading(f):
    "A turn reads its task's origin once (origin.one_reading): every check it makes before and while it runs agrees, and none judges again."
    import functools
    @functools.wraps(f)
    def turn(*a, **k):
        from . import origin
        with origin.one_reading(): return f(*a, **k)
    return turn


class GeneralSession(Session):
    """A connector-backed conversation with the live-session contract used by the terminal."""
    mode = 'assistant'
    blocks_on_owner = False              # a turn that ended holds nothing up: no prompt to park at (PW-226)
    argv = []
    _cwd = ''
    # WHAT THE OPEN CHAT IS TOLD AS THE TURN MOVES (stress round, 2026-11-18): the page read the task's whole conversation every 600 ms while
    # a turn ran - 100 builds a minute, through half a minute of silent thinking as much as through a stream of steps - because nothing of a
    # chat's turn was pushed. Every step it records bumps trace_revision and a turn's start and end flip busy: each tells the task's tabs
    # (run-tail, as a pty's output does), and the chat reads when told. ...AND A FLIP OF BUSY IS THE TASK'S NEWS TOO (speed round, 2026-11-18): a
    # turn files its answer (task-changed) while still busy, so the rail row and header read on that push kept "working" over a finished
    # turn until a slow safety look - each flip also wakes every view on the task (handraise.moved), as a pane's own transition does
    @property
    def trace_revision(self): return self.__dict__.get('_trace_rev', 0)
    @trace_revision.setter
    def trace_revision(self, v):
        self.__dict__['_trace_rev'] = v
        self._moved()
    @property
    def busy(self): return self.__dict__.get('_busy', False)
    @busy.setter
    def busy(self, v):
        was, self.__dict__['_busy'] = self.__dict__.get('_busy'), v
        if was is not None and bool(was) != bool(v): self._moved(flipped=True)
    def _moved(self, flipped=False):
        tid = self.__dict__.get('task_id')
        if not tid: return
        try:
            from . import handraise, live
            live.emit(live.RUN, task_id=int(tid))
            # ...the END is the turn's news, never the answer to the press that started it: the turn runs in that request's context (live.TAB),
            # and a wake-up naming his tab as its writer made that tab's rail wait out its own writes' window (~1.5 s) over a finished turn
            if flipped: handraise.moved(int(tid)) if self.busy else contextvars.Context().run(handraise.moved, int(tid))
            # ...and a session that let go leaves its chat at rest: what came in under the turn, the cards, written by the one worker (chatlog.rest)
            if flipped and not self.busy and (st := self.__dict__.get('store')) is not None:
                from . import chatlog
                chatlog.advance_soon(st, int(tid), whole=chatlog.REST)
        except Exception as e: logger.debug(f'general: run-tail not sent for task {tid}: {e}')
    label = 'Agent'                     # how a task's agent is named everywhere (kinds.SHOWN)
    agent = 'assistant'
    cli = 'taskuary'

    def __init__(self, store, task_id: int, connector_id=None, model=None, pick=None, sid=None):
        self.sid = sid or uuid.uuid4().hex[:12]         # `sid`: an idled-out session's own, brought back as the same run (idle_out)
        self.store, self.task_id = store, task_id
        task = store.get_task(task_id) or {}
        self.swarm = task.get('SwarmPick') or ''
        if self.swarm:
            if connector_id is not None or (pick and pick != self.swarm):
                raise ValueError('Agent Swarms requires the original subscription.')
            pick = self.swarm
        self.pair = json.loads(task.get('AgentPair') or '[]')
        saved, why = store.saved_session(task_id) or {}, ''
        self.workflow_pin = False
        if task.get('Source') == 'workflow':
            from . import workflows
            cfg = workflows.cfg_of(workflows.source_of(store, task))
            self.workflow_pin = bool(str(cfg.get('model') or '').strip())
        # A fresh workflow's model comes from its definition. It is not the
        # chat picker echoing the last turn's model, even when the IDs match.
        if task.get('Source') != 'workflow' or saved.get('Pick'):
            model = his_model(store, task_id, model)
        # nobody steered it: the one answer the task's header shows too (opening) - its saved conversation's AI, a browser's hands, the
        # level's AI in AI routing, else the General agent card. The task's ROLE is not a candidate - it names the instructions, never the brain
        # ...the level's AI without its model: which model each turn runs is the router's, turn by turn, never kept as a pick (his_model)
        if connector_id is None and not pick:
            p, _m, why = opening(store, store.get_task(task_id), level=model is None)
            # ...the card's own AI is left for _selected to read, with the card's model
            if why != 'card': pick = p
            if self.workflow_pin and why == 'workflow':
                if not p or (saved.get('Pick') and saved['Pick'] != p):
                    raise ValueError("The routine's previous provider is unavailable. Choose a provider before retrying.")
                if model is None: model = _m
        if model is None and (pick or (f'connector:{connector_id}' if connector_id else '')) == saved.get('Pick'):
            model = saved.get('Model') if self.workflow_pin else his_model(store, task_id, saved.get('Model'), saved=True)
        self.pick, self.provider, self.model = _selected(store, connector_id, model, pick)
        if self.workflow_pin or self.swarm:
            expected = pick or (f'connector:{connector_id}' if connector_id else '')
            if (expected and self.pick != expected) or (model and self.model != model):
                raise ValueError(f"Cannot run {model or 'the selected model'} on {expected}. Check the selected model and provider.")
        # ...its conversation's AI is off, so another stands in (opening): it takes the turns back once it is on (_steer)
        from . import brainroute
        back = saved.get('StoodFor') or saved.get('Pick') or (why[4:] if why.startswith('off:') else '')
        self.stood_for = back if back and back != self.pick and brainroute.down(store, back) else ''
        # ...and one back on the AI a stand-in held its place for says so at its first turn (_steer)
        self.back_on = self.pick if saved.get('StoodFor') == self.pick != saved.get('Pick') else ''
        self.started = datetime.now().isoformat(sep=' ', timespec='seconds')
        self._stream(); self.ended, self.last, self.seen = None, time.time(), 0.0
        self.alive, self.busy = True, False
        self.spoke = False                   # a turn of this session has ended: before one, a session being opened is not an answer
        self.rows, self.cols = 32, 110
        self._input, self._lock = '', threading.Lock()
        self._cancel = None                  # the stop switch for the answer being written now
        self.cli_sid = ''                    # the CLI's OWN conversation, resumed turn to turn
        self.frozen = None                   # (the head, the system sent, the late lines it carried) of the conversation now kept (freeze)
        from . import continuity
        self.resume_notice = ''
        if (saved.get('Pick') == self.pick and continuity.can_resume(store, self.pick)
                and saved.get('ContextKey') == continuity.context_key(store, self.pick, self.model)):
            self.cli_sid = saved.get('NativeId') or ''
        if saved and not self.cli_sid and chat_rows(store, task_id, run=True):   # ...a second agent's is a new one (new_run)
            self.resume_notice = 'Continuing from the saved conversation.'
        self._remember_session()
        from . import browserview
        self.browser_wanted = browserview.wanted(self.store.get_task(self.task_id))
        # The browser that asked the question is only one VIEW of this session. Keep the
        # structured tool/progress stream here as well as sending it down that browser's
        # request, so leaving this task and coming back does not turn visible work into a blank
        # assistant message. This is intentionally the latest turn only; the final prose is
        # already durable in task comments, while the trace explains how that answer was made.
        self.trace, self.trace_revision = [], 0
        from .witness import Witness
        self.witness = Witness()
        self._restore_terminal()

    browser_failed = ''                  # why this session's browser did not open, said in the turn (send_prompt)
    upto = 0                             # the newest event the turn at work was handed (events.take): a steer hands only what came after it

    def holds_browser(self) -> bool:
        "Can its hook hold this session's shell steps? Only a Claude CLI's hook refuses a call (llm.HOLDS_CLI), and a stranger's run has its own. (Its browser and desktop presses are held on every AI, gate.)"
        from . import origin
        try: return (self.pick.startswith('cli:') and _cli_of_pick(self.store, self.pick) in llm_mod.HOLDS_CLI
                     and not origin.stranger(self.store, self.task_id))
        except Exception: return False

    @property
    def chosen(self) -> str:
        "The model the owner picked for this task, '' for the pick's own default: only a pick goes to the router as one (chosen_model)."
        return chosen_model(self.store, self.pick, self.model, self.task_id)

    def _remember_session(self):
        from . import continuity
        self.store.save_session(self.task_id, self.pick, self.model, self.cli_sid,
                                continuity.context_key(self.store, self.pick, self.model), getattr(self, 'stood_for', ''))
        # ...and WHAT THAT CONVERSATION WAS TOLD, kept with its id (the memory round, 2026-11-14): `frozen` lived in this object alone, so a
        # conversation picked up by another one - any after a restart or an idle shutdown - was sent
        # a system written afresh (the whole conversation at full price again) with nothing saying which line of it had changed
        if self.cli_sid and self.frozen:
            try: self.store.save_frozen(self.task_id, json.dumps([self.cli_sid, self.frozen[0], self.frozen[1], sorted(self.frozen[2])]))
            except Exception as e: logger.debug(f'task {self.task_id}: what its conversation was told was not kept - {e}')

    def _told(self):
        "The kept conversation's `frozen`, read back where this object never held it (see _remember_session) - None for any other conversation."
        try: sid, head, system, late = json.loads((self.store.saved_session(self.task_id) or {}).get('Frozen') or 'null')
        except (TypeError, ValueError): return None
        return (head, system, set(late)) if sid and sid == self.cli_sid else None

    def _unusable(self, e):
        """Record sign-in problems without changing the account on retry."""
        from . import agents as hub_agents, harness
        # ...an AI card's harness is never a CLI of his to sign in: it waits for its card's Install or Update (harness.NotReady)
        if not (self.pick.startswith('cli:') and hub_agents._SIGNED_OUT.search(str(e))) or harness.card_id(self.pick) is not None: return
        try:
            hub_agents.record_cli_test(self.store, self.pick[4:], False)
        except Exception as skipped: logger.debug(f'could not record sign-in failure on task {self.task_id}: {skipped}')

    def _steer(self):
        """AN AI THAT IS OFF TAKES NO TURN (the owner, 2026-11-24: "It should switch back to whatever else is connected"): the turn goes to the AI
        the router puts in its place (brainroute.choose), on that AI's own model, said once in the chat - and back to the one it stood in for
        once that one is on again."""
        from . import brainroute, sessionrecord
        back, say = getattr(self, 'stood_for', ''), lambda p: brainroute._said(self.store, p)
        # ...a subscription that covered for an API card keeps the task once that card is on again: it is no longer a stand-in
        if back and brainroute.subscription(self.store, self.pick) and not brainroute.subscription(self.store, back) \
                and not brainroute.down(self.store, back): back = self.stood_for = ''
        if back and back != self.pick and not brainroute.down(self.store, back): to, model, line = back, None, f'{say(back)} is on again - the agent runs on it.'
        elif (on := getattr(self, 'back_on', '')) and on == self.pick: self.back_on, to, model, line = '', on, self.model, f'{say(on)} is on again - the agent runs on it.'
        elif back and back != self.pick and self.pick and not getattr(self, 'told', False):
            # ...a conversation that opened on the stand-in says so at its first turn - unless the failure that queued this try already did
            self.told, q = True, self.store.get_dispatch(self.task_id) or {}
            if q.get('Turn') == SETUP_TURN and say(self.pick) in str(q.get('LastError') or ''): return
            to, model, line = self.pick, self.model, f'Running on {say(self.pick)} - {say(back)} {brainroute.down(self.store, back)}.'
        elif (no := brainroute.down(self.store, self.pick)):
            r = brainroute.choose(self.store, 'general', self.store.get_task(self.task_id), want_pick=self.pick)
            if r.off != self.pick: return
            to, model, line, back = r.pick, r.model or None, f'Running on {say(r.pick)} - {say(self.pick)} {no}.', back or self.pick
        # ...AND A TASK WHOSE LEVEL MOVED RUNS ON THAT LEVEL'S AI FROM ITS NEXT TURN (set_level, a later mail's triage, his correction): a session
        # on the AI one level is set to moves to the one its level now names - an AI no level names is his own pick, and stays
        elif his_ai(self.store, self.task_id)[0] != self.pick and self.pick in {v['pick'] for v in brainroute.by_level(self.store).values()} and \
                (r := brainroute.choose(self.store, 'general', self.store.get_task(self.task_id))).level and r.pick != self.pick:
            to, model, line = r.pick, r.model or None, f'Running on {say(r.pick)} - this task is {r.level} work now.'
        else: return
        self.stood_for = '' if to == back else back
        if to != self.pick: self.select_provider(pick=to, model=model)
        try: self.store.add_comment(self.task_id, sessionrecord.NOTE_ACTOR, ASSISTANT_TYPE, line)
        except Exception as e: logger.debug(f'task {self.task_id}: the AI it moved to was not said - {e}')

    def _why(self, e, since: float):
        "A failed turn's cause: on an AI card's harness CLI the relay's record of this task's last call since `since` (relay.failure), else `e`."
        from . import harness, relay
        cid = harness.card_id(self.road())
        return (relay.failure(cid, since, self.task_id) if cid is not None else None) or e

    def asks(self, connector_id=None, model=None, pick=None) -> tuple:
        "(pick, provider, model) a line or press asks this session for: the model it names only where it is his (his_model), else what it holds on its AI."
        model = his_model(self.store, self.task_id, model)
        if model is None and (pick or (f'connector:{connector_id}' if connector_id is not None else '') or self.pick) == self.pick: model = self.model or None
        if connector_id is None and not pick: pick = self.pick
        return _selected(self.store, connector_id, model, pick)

    def select_provider(self, connector_id=None, model=None, pick=None):
        from . import continuity
        chosen = self.asks(connector_id, model, pick)
        if getattr(self, 'swarm', '') and chosen[0] != self.swarm:
            raise ValueError('Agent Swarms requires the original subscription.')
        saved = self.store.saved_session(self.task_id) or {}
        if ((chosen[0], chosen[2]) != (self.pick, self.model)
                or saved.get('ContextKey') != continuity.context_key(self.store, chosen[0], chosen[2])):
            self.cli_sid = '' # Provider session IDs must never cross a provider/model change.
            self.resume_notice = 'Continuing from the saved conversation with the selected provider.'
        self.pick, self.provider, self.model = chosen
        self._remember_session()

    def _restore_terminal(self):
        title = (self.store.get_task(self.task_id) or {}).get('Title') or f'Task {self.task_id}'
        self._append(f'\x1b[1;36mAgent\x1b[0m  {self.provider or "no AI connector"} {self.model}\r\n'
                     f'\x1b[2m{title}\x1b[0m\r\n\r\n')
        for row in chat_rows(self.store, self.task_id, run=True):
            if row.get('ActorType') == USER_TYPE:
                self._append(f'\x1b[1;34m{"taskuary" if is_brief(row) else "you"}>\x1b[0m {row.get("Body") or ""}\r\n')
            else:
                self._append(f'\x1b[1;32massistant>\x1b[0m {row.get("Body") or ""}\r\n\r\n')
        self._append('\x1b[1;34myou>\x1b[0m ')

    @property
    def cwd(self) -> str:
        """THE CHECKOUT A CODING TASK ON AN AI CARD WORKS IN - where its work started (place_coding), or the one its agent took with use_repo:
        what makes it a peer there, as a CLI's pane is (peers.working, blackboard.peers, landing). '' for general work, and for one still
        in its task's own folder."""
        if self.task_id not in ON_CARD: return ''
        from . import landing
        return self._cwd or landing.record(self.store, self.task_id).get('cwd') or ''
    @cwd.setter
    def cwd(self, path): self._cwd = str(path or '')
    def files(self):
        "What it has changed in that checkout so far, counted as a pane's is (Term.files): dirty now, less what was dirty as its first turn began."
        return self._files[0][:20] if self.cwd and self.dirty0 is not None else []
    def turn_mark(self): return self.last if self.alive and self.busy and not getattr(self, 'answering', False) else None      # its turn's start (send_prompt's t0) while one is at work (turn_of)
    # ...and a session OPENED for a turn that has not taken yet is not waiting either (turnend.starting): the header read "answered / waiting on
    # you" eight seconds into a start, while the run was only about to begin (email walk 2026-10-29)
    # ...nor one an input is handed to (a mail's hand-over, a saved sign-in typed: a start like any other) - the task is at work by general.working,
    # and the page took this word for "agent waiting on you" over a chat that said it was working (real CLI, 2026-11-15)
    def waiting(self): return self.alive and not self.busy and not turnend.starting(self.store, self.task_id)
    # ...a turn he STOPPED that has not let go yet (its CLI takes seconds to end): busy, but no longer at work for him (take_line)
    def letting_go(self): return self.busy and self._cancel is not None and self._cancel.is_set()
    def speaker(self, target=None) -> dict:
        """Who runs this session's turn, as its rows record it (turnend.who_): its AI's label and model, the words the task's header shows -
        on a shared task the agent that has the floor (`target`: the one whose turn begins) and which of the two it is (seat)."""
        pick, model = target or (self.pick, self.model)
        if [pick, model] in self.pair:
            from . import debate
            return debate.named(self.store, self.pair, [pick, model], self.provider if pick == self.pick else '')
        return {'speaker': f'{self.provider} / {model}' if model else self.provider} if pick and self.provider else {}
    def ran(self) -> str:
        "The model this agent ran on, by its run's own record (aiusage.ran_model) - its pick's model before any run."
        from . import aiusage
        try: on = (self.pick, self.road())
        except Exception: on = (self.pick,)
        return aiusage.ran_model(self.store, self.task_id, on) or self.model
    def keep(self) -> str: return f"{'dock'if is_dock(self.store.get_task(self.task_id)) else 'general'}:{self.task_id}"     # its live CLI (clipool)
    def road(self) -> str:
        "The pick this agent's turn RUNS on: an API card's agent - the dock's too - is its harness CLI (harness.road, `cli:card-<id>`)."
        from . import harness
        return harness.road(self.store, self.pick)
    def wire(self) -> str:
        "The wire this agent's turn runs on, as its turn's row keeps it (turnend.ROADS): its kept conversation's, a one-shot CLI, an API loop."
        from . import clipool
        return clipool.wire(self.keep()) or ('cli' if self.road().startswith('cli:') else 'api')
    # A TURN WHOSE CLI IS NOT UP IS OPENING FROM ITS FIRST READ UNTIL ITS PROMPT IS HANDED OVER (the walks, 2026-11-17, 7 of 20): said only once
    # clipool began opening it, the turn read "Thinking..." first and then stepped back to "Waiting for the agent to start". ONE fact, read
    # by the turn's own trace (`opening` here, ended by the road's `prompt`) and by the turn not yet handed over (cold)
    def cold(self) -> bool:
        from . import clipool
        return self.road().startswith('cli:') and not clipool.is_live(self.keep())
    # ...and THE SAME TURN'S START DRAWN AGAIN (its provider picked) KEEPS WHAT IT HAS SAID SINCE (CI, 0.4.0.27): it is busy from the hand-over,
    # and words written before its start named its provider went - from the chat and from disk, so a restart filed the cut turn without them
    def _turn_trace(self, t0) -> None:
        was = self.trace if (getattr(self, 'trace', None) or [{}])[0].get('type') == 'start' and self.trace[0].get('at') == t0 else []
        self.trace = [{'type': 'start', 'session': {'provider': self.provider, 'model': self.model}, 'at': t0},      # `at`: a cut turn's files are its own (keep_cut_turns)
                      *([{'type': 'opening', 'name': self.pick, 'detail': ''}] if self.cold() else []),
                      *(e for e in was[1:] if e.get('type') != 'opening')]
        self.trace_revision += 1
    def hears_mid_turn(self) -> bool:
        "Does this agent's road take his words while a turn works (clipool.takes_words) - where it does not, his waiting line says so."
        from . import clipool
        return clipool.takes_words(self.keep())
    # A LINE SENT WHILE A TURN WORKS GOES INTO THAT TURN (2026-11-17): it waited for the turn's end, so the agent finished on old facts and then did
    # the whole job again from the new ones. Claude's stream-json input takes a further message mid-turn, as the ACP road steers (acpcoding.steerable);
    # where the CLI cannot (an API card, a turn not reading yet, one he stopped), the line waits for the next turn as before
    def can_steer(self) -> bool:
        from . import clipool, presswait
        # ...and a message that came in since its start goes in WITH his lines, before them, in one hand-over (steer): held back for it, his
        # answer waited for the turn's end and the turn asked him what he had just told it (the full Claude walk, 2026-11-19: "all
        # @northwind.example", then "What's Paula Vance's email address?") - once they stood out of order (CI, 2026-11-17); now neither waits
        # ...never under a call held at a card (locked rule 3): claude's adapter breaks that call off to take the words in, and Codex's its turn
        return self.busy and not self.letting_go() and not presswait.holding(at=(self.store, self.task_id)) and clipool.steerable(self.keep())
    def steer(self, said: str = None) -> bool:
        """Words into the turn at work: `said`, or his kept lines and the messages that came since - heard in the step they go in (take_kept).
        False where nothing can take them now."""
        from . import clipool
        if not self.can_steer(): return False
        # ...SAID AS THE SAME LINES ARE AT REST (send_prompt): his words under "the owner says" (_turn_only), then the one files block - steered in
        # they arrived bare, a file-only line as blank lines and then the block. One frame over what one steer takes, as one turn at rest takes
        # its lines under one; a later steer is a later message into the turn and says whose it is again. A steer that took nothing sends nothing
        # ...AND TAKEN ONLY ONCE THEY WENT IN (the agent audit, 2026-11-22: a line sent in the second its turn ended was heard, the adapter
        # answered "promptRequired", and nothing ever answered it - a dead end): `lines(take=False)` makes the words from what waits, untaken;
        # the road that sent them takes exactly those (`lines(take=True)`) once the agent has them (clipool._took). Called with no look first
        # it takes and says them in one go
        peeked, shown = [], None
        def lines(take=True):
            nonlocal shown
            # ...THE EVENTS NOT YET TOLD, the messages and his lines among them (events.py), in the one shape every turn reads them in -
            # kept as told once they went in, so the turn after says none of them again
            from . import events, sessionrecord
            from .conversation import unheard
            new = lambda: [e for e in events.pending(self.store, self.task_id) if e['kind'] in ('message', 'said') and events.past(self.upto, e['id'])]   # ...past what the turn at work was handed
            if take:
                # ...the trace marked where they go in, before they are heard: the turn under them is what it does from here (since_heard)
                self.trace.append(mark := sessionrecord.heard_mark())
                # ...one hand-over, in the order it came: what stood unheard (the mail) is heard with his lines (standing), before them
                # ...or a message alone (to_agent): a colleague's new ask on a busy task waited for a turn that never ended (walk 14)
                # Mail arriving during the adapter request belongs to the next delivery, in both the chat and the event cursor.
                handover = dict(mails=shown.values()) if shown is not None else dict(standing=bool(unheard(self.store, self.task_id)))
                got = take_kept(self.store, self.task_id, ids=peeked if shown is not None else None, sid=self.sid, **handover)
                rows = [e for e in new() if shown is None or e['kind'] == 'said' or e['id'] in shown]
                if not rows and not got: self.trace = [e for e in self.trace if e is not mark]; return ''
                events.commit(self.store, self.task_id, ids=(ids := [e['id'] for e in rows])); self.joined = [*getattr(self, 'joined', ()), *ids]
            else:
                waiting = kept_rows(self.store, self.task_id)
                peeked[:] = [r['CommentId'] for r in waiting]
                rows = [e for e in new() if e['kind'] == 'message']
                shown = {e['id']: e['mid'] for e in rows}
                rows += [{'kind': 'said', 'at': time.time(), **line_said(r)} for r in waiting]
                if not rows: return ''
            return events.render(rows, fresh=True)
        return clipool.steer(self.keep(), lines if said is None else said)

    @staticmethod
    def _trace_detail(kind, detail):
        """Bound provider output before it becomes part of every assistant-state response."""
        if not isinstance(detail, dict): return str(detail or '') if kind == 'progress' else str(detail or '')[:1600]     # ...the agent's words whole
        clean = dict(detail)
        if 'result' in clean: clean['result'] = str(clean.get('result') or '')[:6000]
        # ...each argument cut on its own, its key kept (the HIPAA walk, 2026-11-21: a 6,000-character script became {'summary': <the JSON of
        # every argument>}, and the step line read 'ran {"command": "python -c ...'): a command is still a command, cut short with its "…"
        if isinstance(clean.get('args'), dict):
            cut = lambda v: v if len(v) <= ARG_CHARS else v[:ARG_CHARS] + '…'
            def one(v):
                if isinstance(v, str): return cut(v)
                try: raw = json.dumps(v, default=str)
                except (TypeError, ValueError): return cut(str(v))
                return v if len(raw) <= ARG_CHARS else cut(raw)
            clean['args'] = {k: one(v) for k, v in clean['args'].items()}
        elif 'args' in clean: clean['args'] = {'summary': str(clean['args'])[:ARG_CHARS]}
        return clean

    def _remember_trace(self, kind, name='', detail=None):
        detail = _drafts_hidden(kind, name, detail)
        event = {'type': str(kind or ''), 'name': str(name or ''),
                 'detail': self._trace_detail(kind, detail)}
        self.trace.append(event)
        self.trace = bounded_trace(self.trace)
        self.trace_revision += 1
        from . import chatlog                    # ...and the turn's steps in the chat's log, as they come (one shape for every road)
        chatlog.feed(getattr(self, 'store', None), self.task_id, getattr(self, 'sid', '') or '', 'trace', event, keep=True)
        if getattr(self, 'busy', False) and event['type'] in ('tool_call', 'progress', 'error'):     # a restart must not erase it (keep_cut_turns)
            from . import sessionrecord
            try: sessionrecord.keep_live(self.task_id, self.trace)
            except OSError as e: logger.debug(f'task {self.task_id}: the turn under way was not kept on disk - {e}')

    def _take(self, wait: float, cancel=None) -> bool:
        """Wait our turn to speak.

        THREE things can be answering in one session: this chat, the xterm composer over the
        same conversation, and the waiting room delivering queued notes on its own thread.
        Refusing the newcomer ("the assistant is already working") threw the question away -
        and before a failed run said anything at all, that reached the owner as silence: the
        third message in a conversation simply never got a reply (the wall, 2026-08-31).

        A person asked a second question while you are mid-sentence expects to be answered
        next, not ignored. So: queue. In slices, so a browser that gives up stops waiting too.
        `wait` None (WAIT_TURN) is no deadline: it waits out the turn ahead however long it runs, and gives up only on `cancel` or a
        session that ended under it.
        """
        end = None if wait is None else time.time() + max(0.0, wait)
        self.waiting_turns = getattr(self, 'waiting_turns', 0) + 1
        try:
            while True:
                if self._lock.acquire(timeout=0.25):
                    self.turn_no = getattr(self, 'turn_no', 0) + 1
                    return True
                if cancel is not None and cancel.is_set(): return False
                if not self.alive or (end is not None and time.time() >= end): return False
        finally: self.waiting_turns -= 1

    def write(self, data):
        """Make xterm a second composer for the same conversation."""
        if not self.alive: return
        for ch in str(data or ''):
            if ch in ('\r', '\n'):
                prompt, self._input = self._input.strip(), ''
                if prompt:
                    self._out('\r\n')
                    threading.Thread(target=self.send_prompt, args=(prompt,), kwargs={'echo': False}, daemon=True).start()
                continue
            if ch in ('\x08', '\x7f'):
                if self._input:
                    self._input = self._input[:-1]; self._out('\b \b')
                continue
            if ch == '\x03':
                self._out('^C\r\n\x1b[1;34myou>\x1b[0m '); self._input = ''
                continue
            if ch >= ' ':
                self._input += ch; self._out(ch)

    @_one_reading
    def send_prompt(self, text, *args, **kw):
        if not getattr(self, 'pair', None):
            return self._send_prompt(text, *args, **kw)
        from . import debate
        # ...his line, one kept for it among them, is his own agent's; anything else goes on with the agent that had the floor (debate.due)
        his = kw.get('as_owner', True) and not kw.get('brief') or bool(waiting_lines(self.store, self.task_id))
        exchange = {'next': debate.handed(self, text), 'stays': not his}
        try:
            return debate.exchange(self, exchange, text, *args, **kw)
        finally:
            if getattr(self, '_debate_cancel', None) is exchange.get('cancel'):
                self._debate_cancel = None

    def _send_prompt(self, text: str, attachments=None, connector_id=None, model=None, echo=True,
                    pick=None, trace=None, cancel=None, as_owner=True,
                    delivery_instructions: str = None, kept: bool = False, brief: bool = False, waiting: int = None, line_id: str = None, mails=(),
                    since: float = None, exchange=None, on_ask=None) -> str:
        """`as_owner=False` is an instruction to the assistant that the OWNER did not say - used to
        make it open a conversation (the walk, a setup). It is not written to the history and
        not echoed, because putting words in the owner's mouth in their own transcript is a lie the
        rest of this product is built to avoid; the assistant's answer is recorded as normal.
        `brief`: the first ask of an agent that started by itself - kept as the conversation's turn, but filed by Taskuary (BRIEF_ACTOR).
        `waiting`: the owner's line already kept for the agent (wait_line) - a session that ended under it hands it to the next (say_line).
        `mails`: the messages (ids) this turn exists to pass in - where an earlier turn heard them all already, there is nothing to say.
        `since`: Taskuary's own news of that moment (a sign-in that went in) - where a turn has ended after it by the time this one gets the
        session, the agent has worked past it and nothing more is said."""
        text = str(text or '').strip()
        if not text and waiting is None and as_owner: raise ValueError('empty message')      # ...Taskuary's wake may carry none: it is told the events
        if not self.alive: raise Ended(waiting)
        # LINES TYPED WHILE IT WORKS ARE ONE TURN (the owner, 2026-11-05: "either or what the model decides if it's clarification"): each
        # waits here; the first to get the turn files them all and the model reads them together - a later one may correct an earlier one.
        # The others find theirs already taken and end quietly: the turn that took them answers for them.
        # ...and EACH IS KEPT THE MOMENT IT IS SENT (the owner, 2026-11-07): with the time it was typed, on every screen as waiting for the
        # agent, through a reload and a restart - never only in this process (WAITING_TYPE)
        mine = as_owner and not brief and not kept
        if mine and waiting is None: waiting = wait_line(self.store, self.task_id, text, attachments, line_id)
        # ...nothing a stranger's mail starts is handed over until Trust - but his line is kept first, so a refusal here never loses it (2026-11-17);
        # and on his own task his line is never held (origin.keeps_him): its turn runs as the task's mode is
        # ...nor his PRESS (walk 17, K1): his Send on the agent's own card woke nobody, a stranger's line on the task holding Taskuary's word of it
        from . import origin
        pressed = origin.OWNER_SPEAKS.get()               # ...set by the road his press took (to_agent, follow_up)
        if (h := origin.keeps_him(self.store, self.task_id) if mine or pressed else origin.hold(self.store, self.task_id)): raise origin.RefusedForStranger(h['line'])
        # ...and one sent while a turn works goes INTO it (steer): that turn answers for it, so this one has nothing more to say
        if mine and self.steer(): return ''
        if not self._take(WAIT_TURN, cancel):
            # ...it gave up because the session ended under it - the caller's road starts a fresh one, which takes the kept line (say_line) -
            # or because it was cancelled, which takes the line back
            if not self.alive: raise Ended(waiting)
            if mine: self.store.drop_comment(waiting)
            raise RuntimeError('the assistant was still answering the previous question when this one was cancelled - send it again.')
        started = False
        try:
            if mine and under_card(self.store, self.task_id, waiting): turnend.unstart(self.store, self.task_id); return ''
            # ...it idled out while this waited for the lock (idle_out), or the turn ahead failed and its session is closing: the caller's road
            # starts it again
            if not self.alive or getattr(self, 'ending', False): raise Ended(waiting)
            # ...AND NEWS A TURN HAS OVERTAKEN IS NOT A TURN OF ITS OWN (the browser audit, 2026-11-15): he typed a line while the saved sign-in was
            # going in, his line's turn worked the signed-in page, and the "Signed in - continue" queued behind it made the agent answer twice
            if since and not as_owner and not self.busy and (self.last or 0) > since: return ''
            # ...and A WAKE WITH NO WORDS WHOSE EVENTS A TURN TOOK ALREADY has nothing to say: two presses, one turn
            from . import events
            # ...but the other agent's answer on a shared task is its to hear: its own cursor is put back with its turn (debate.select)
            if not text and not as_owner and not exchange and not (events.take(self.store, self.task_id)[0] and events.wakes(self.store, self.task_id)) and not waiting_lines(self.store, self.task_id): return ''
            # ONE HAND-OVER TAKES EVERYTHING THAT WAITS (the owner, 2026-11-11: "if the agent hears 40 of them at what time, it shows up there"):
            # whoever gets the turn - his line, a message passed in, Taskuary's own wake - takes every line kept for the agent with it, each with
            # the files sent with it, filed as his at the time it was typed; the turn's start hears what came in and was pressed since (hear).
            # So a flood costs a turn or two, never one per input: a turn that finds its own input already taken ends here, quietly - the turn
            # that took it answers for it
            from . import conversation
            lines, waits = [text], bool(waiting_lines(self.store, self.task_id))
            if (mine and not waits) or (not waits and mails and conversation.heard(self.store, self.task_id, 'mail', mails)): return ''
            # ...ITS TRACE IS THIS TURN'S FROM THE MOMENT IT IS BUSY (the walks, 2026-11-17): the turn read at work over the last turn's trace -
            # "Thinking..." with that turn's prompt in it - and stepped back to "opening" when its CLI's start said so (conversation.items)
            # ...so the trace is reset BEFORE it reads busy (the walks, 2026-11-17): set busy first, the reads of the task row in between (keep,
            # cold) let a poll pair busy with the last turn's trace - the previous turn drawn again under his new line for ~200 ms
            # ...AND BUSY BEFORE IT TAKES WHAT WAITS (Windows CI, 2026-11-21): taken first, the lines were off the box while the session still read
            # at rest - the turn before let go of their start (answered: nothing left waiting), and for that beat nothing was at work under them
            from . import clipool; self.warm_ = clipool.is_live(self.keep())      # its CLI was already open at the start of this turn: the audit says so
            was = self.trace, self.trace_revision, self.last
            t0 = time.time(); self._turn_trace(t0)
            # ...AND WHO RUNS IT IS SAID AS IT TAKES THE TURN (turnend.floor): every row of the turn, from its first, is written under its agent -
            # on a shared task the one whose turn it is, before its conversation is put back (debate.select)
            if exchange: from . import debate
            turnend.floor(self.store, self.task_id, self.speaker(debate.due(self.store, self.pair, [self.pick, self.model], exchange, pick, model) if exchange else None))
            self.busy, self.last = True, t0
            started = True
        finally:
            if not started: self._let_go()
        let_go_retry(self.store, self.task_id, setup=False)
        try: carried_on(self.store, self.task_id)
        except Exception as e: logger.debug(f'task {self.task_id}: its cut turn still says type - {e}')
        # ...ONE hand-over, written once (take_kept -> conversation.hear): his lines, what came in and was pressed since the last turn, and the
        # turn's own start - so they stand together in the order they came
        try: took, err = [{**r, **line_said(r)} for r in take_kept(self.store, self.task_id, receipt=False, turn=True, sid=self.sid, own=(as_owner and not brief) or pressed)], None
        except Exception as e: took, err = None, e
        if err or (mine and not took):          # ...taken back in that instant (a cancelled wait drops its line): nothing to say
            self.busy, (self.trace, self.trace_revision, self.last) = False, was; turnend.floor(self.store, self.task_id); self._let_go()
            if err: raise err
            return ''
        if took: attachments = list(dict.fromkeys([*(() if mine else attachments or ()), *(p for r in took for p in r['files'])]))
        if mine: lines = [r['text'] for r in took]; text, kept = '\n\n'.join(lines), True
        # ...HIS WORDS A DOOR FILED ITSELF are his line too, an event as a taken one is (events.said): the turn is told them there
        elif as_owner and not brief and text:
            from . import events
            events.said(self.store, self.task_id, [{'id': f'{line_id or events._ns()}', 'text': text, 'files': list(attachments or [])}])
        from . import events, workerstate as ws
        own_tok = origin.OWNER_SPEAKS.set(as_owner and not brief or pressed)
        # ...ON DISK FROM THE HAND-OVER (the timeline stress round, 2026-11-18): his lines are heard from the take above, and written only after
        # the provider was picked and the cards before moved on, a restart in between left them heard with nothing under them and no cut line
        from . import sessionrecord
        try: sessionrecord.keep_live(self.task_id, self.trace)
        except OSError as e: logger.debug(f'task {self.task_id}: the turn now beginning was not kept on disk - {e}')
        t0 = self.last                       # the turn's own time, kept with its record (sessionrecord.record sums them)
        self.joined = []                     # ...what is steered into it from here (steer): its own only once it has answered
        self._cancel = cancel if cancel is not None else threading.Event()
        cancel = self._cancel
        if exchange:
            self._debate_cancel = exchange['cancel'] = cancel
        if turnend.stopped_start(self.store, self.task_id): cancel.set()      # ...his Stop, pressed while it was starting (turnend.stop)
        try:
            if exchange:
                from . import debate
                debate.select(self, exchange, pick, model)
            elif connector_id is not None or model or pick:
                self.select_provider(connector_id, model, pick)
            turnend.floor(self.store, self.task_id, self.speaker())         # ...its AI is picked: what the turn's rows say from here
            if self.cli_sid:
                from . import continuity
                saved = self.store.saved_session(self.task_id) or {}
                if saved.get('ContextKey') != continuity.context_key(self.store, self.pick, self.model):
                    self.cli_sid = ''
                    self.resume_notice = 'Continuing from the saved conversation with the selected provider.'
                    self._remember_session()
            # ...and A TASK WHOSE TRUST CHANGED starts its CLI again in the mode it has now (the owner, 2026-11-09: a colleague's line
            # lifted a stranger's task, origin.lifted): a conversation born under the reviewer, in the stranger's folder, is not
            # resumed with full tools - nor one born with them under the reviewer. Asked of whatever id survived the provider's pick: a
            # pick of the same AI kept it across the change. The saved conversation is said again, once
            if self.trust_moved():
                self.cli_sid = ''
                self.resume_notice = 'Who this task runs for changed, so its agent starts again from the saved conversation.'
                self._remember_session()
            if echo and as_owner:
                for w in lines: self._out(f'\x1b[1;34m{"taskuary" if brief else "you"}>\x1b[0m {w}\r\n')
            # the owner's words are kept FIRST, and the run says it is working only once it has an AI: with none, the message was
            # lost under "Started the selected agent" and a `working` record for an agent that never could start (2026-10-22 walk)
            if as_owner and not kept:
                for w in lines: self.store.add_comment(self.task_id, BRIEF_ACTOR if brief else "owner", USER_TYPE, w)   # `kept`: the door, or the take, wrote them
            if not exchange and not self.workflow_pin and not getattr(self, 'swarm', ''): self._steer()
            if not self.pick:
                self.trace = []; self.trace_revision += 1
                # ...in plain words: the AI CLI agents page's own name read "CLI agent" on the failed card (the 2026-10-21 audit, R2)
                raise RuntimeError(f"{NO_AI} - connect one on {words.name('ai')} to run this task")
            # ...and a run under way is not a session saved: a mark left on the task spoke over this run's own ending (2026-11-04)
            from . import terminal
            self.store.tag_task(self.task_id, terminal.SAVED, False, 'assistant')
            self._turn_trace(t0)                 # ...again, now its provider is picked: the start names it
            # ...ON DISK FROM ITS START: kept only from its first step, a turn the restart cut while its CLI was still coming up left his line
            # heard with nothing under it and nothing running (the recorded restart, 2026-11-11) - a turn cut at any point says it was cut.
            # Written again here, its start now naming its provider
            try: sessionrecord.keep_live(self.task_id, self.trace)
            except OSError as e: logger.debug(f'task {self.task_id}: the turn now beginning was not kept on disk - {e}')
            # ...WHAT IS PAST THE CURSOR, TO HERE, IS THIS TURN'S (events.take): a message put on the task from now on is the next turn's
            from . import events
            upto = self.upto = events.here(self.store, self.task_id)
            system, late, user = prompt_parts(self.store, self.task_id, turn=True, upto=upto)
            # ...WHAT THIS TURN ALONE IS TOLD (what came in, how many lines he sent, a hand-over) rides the TURN of a conversation the CLI
            # already holds, never its system prompt (rule 10, the recorded flood 2026-11-11): changed there, everything after it - the whole
            # conversation - was read again at full price. A conversation said afresh has nothing kept: there it is among the late lines
            turn_said = str(delivery_instructions or '').strip()
            if exchange:
                turn_said = '\n'.join(filter(None, [turn_said, f"Shared task chat. This turn: {exchange['speaker']}. Other agent: {exchange['next'][1]}."]))
            if not as_owner and text: user = f'{user}\n\n{text}'      # the instruction, carried but not attributed
            browser_tools, browser_env, browser_offer = False, None, False
            run = self.road()           # ...an AI card's agent runs on its harness CLI, as that CLI does (harness.py)
            if run.startswith('cli:'):
                # This is still the conversational Assistant, not a coding PTY. Give its headless
                # CLI the same named browser session as the pane, and wait for the one background
                # launch so its first command reuses that Chrome instead of racing a second one.
                #
                # NAMED whether or not a browser was asked for. Binding is one environment variable
                # and starts nothing; unbound, any browser this session does open lands in
                # agent-browser's `default` session - one the pane cannot find - so the owner would
                # watch an empty box while the work happened where they cannot see it (the owner,
                # 2026-09-14: "why didn't they show up in the general agent tab?"). Every pty has
                # been named since TQ-0255 (terminal.py); the chat was the one that was not.
                from . import browserview, terminal
                from .clis import HEADLESS_ENV
                browser_env = {**terminal.session_env('assistant', self.task_id, sid=self.sid), **browserview.env(self.sid), **HEADLESS_ENV}
                # ...but Chrome is only LAUNCHED, and the shell only granted, for a task that asked
                # for one. A chat that did not is a research session: it reads, it does not run.
                # ...and never on an empty tab (the owner, 2026-11-04: "no browser should open if we don't have a URL"): up already, or on
                # the page it was last on - else OFFERED, and the agent's first `agent-browser open <url>` launches it (browserview.on_demand)
                # ...and on that page only while the owner has a part on it (page_needs_owner): else it is offered, its address said
                # ...AND A COMPUTER WITH NO BROWSER YET IS GIVEN ONE (browserruntime), never a chore for the owner: a task that asked for a
                # browser waits for it here, each step said in the turn; one that is only offered it is not held up - the download runs
                # behind the turn and the agent is told it is on its way
                setup_why, coming = '', False
                if browserview.can_set_up():
                    if self.browser_wanted: setup_why = browserview.set_up(lambda s: self._remember_trace('progress', 'browser', s))
                    elif browser_offered(self.store, self.task_id, run): setup_why = browserview.set_up_soon(); coming = not setup_why
                    # ...and SAID in the turn (the owner, 2026-11-10: "check why it did not start right away"): a sign-in asked of a fresh
                    # computer sat on its turn's header while the agent waited out the download with nothing written under it
                    if coming: self._remember_trace('progress', 'browser', browserview.GETTING)
                was = browserview.last_page(self.task_id) if self.browser_wanted else ''
                last = was if was and page_needs_owner(self.store, self.task_id) else ''
                # ...WHAT IT IS TOLD OF ITS BROWSER RIDES WITH THE TURN'S LATE FACTS (freeze), never the frozen head: it changes from one turn to
                # the next (a page opened, a set-up done), and in the system prompt each change reopened the warm conversation (2026-11-16)
                if self.browser_wanted and (browserview.state(self.sid, fresh=True).get('open') or (last and browserview.start(self.sid, last))):
                    browser_tools = True
                    late.append(browserview.brief() + ((' ' + t) if (t := browserview.tabs_now(self.sid)) else ''))
                elif self.browser_wanted and not last and browserview.installed():
                    browser_tools, browser_offer = True, True
                    late.append(browserview.offer()
                                + (f' It was last on {was}.' if was else ''))
                elif self.browser_wanted:
                    # a browser that did not open is SAID - in the turn and to the agent - not left for it to guess at (2026-10-25)
                    why = browserview.failed_why(self.sid) if browserview.installed() else setup_why or 'the browser is not installed on this computer'
                    self.browser_failed = why
                    self._out(f'\x1b[33mThe browser did not open: {why}.\x1b[0m\r\n')
                    self._remember_trace('progress', 'browser', f'The browser did not open: {why}.')
                    late.append(browserview.FAILED_LINE.format(why=why))
                elif browser_offered(self.store, self.task_id, run):
                    # ...and a task nobody marked still gets the browser OFFERED, so a link in a message is followed in Taskuary's own
                    # browser and not in a tool of the CLI's own that nobody can watch or hold (browserview.OWN_ONLY, 2026-10-28)
                    if browserview.installed() or coming:
                        browser_tools, browser_offer = True, True
                        late.append(browserview.offer() + (f' {browserview.SETTING_UP}' if coming else ''))
                    elif setup_why: late.append(browserview.NO_SET_UP.format(why=setup_why))
                    else:
                        from . import words as places
                        late.append(browserview.NOT_SET_UP)
                elif not is_dock(self.store.get_task(self.task_id)):
                    # a stranger's task gets no browser, and its agent can say why instead of reaching for one of its own
                    from . import origin
                    if origin.stranger(self.store, self.task_id): late.append(browserview.STRANGER_LINE.format(why=origin.of_task(self.store, self.task_id)[1]))
            # ...and the owner's desktop apps, once the owner turned Agent Desktop on - on the browser's own terms (agentdesktop.offered):
            # a CLI with hands, the owner's own task, the same hook holding what can't be undone
            from . import agentdesktop
            desk = agentdesktop.offered(self.store, self.task_id, run)
            if desk: late.append(agentdesktop.brief())
            # ...and where a file it makes FOR the owner goes, so the page can serve it (outputs.py) - a fact for a CLI with hands
            from . import outputs
            if run.startswith('cli:'): system = f'{system}\n\n{outputs.brief(self.task_id)}'
            hands = run.startswith('cli:') and full_hands(self.store)
            # a stranger's task on a CLI with no reviewer runs in that CLI's own read-only mode (origin.launch_mode 'look') - it reads and
            # answers - where it used to be refused outright with "start it with claude"
            if hands:
                from . import origin
                try: hands = origin.launch_mode(self.store, self.task_id, _cli_of_pick(self.store, run)) != 'look'
                except origin.Refusal: pass                 # ...its run refuses it, and says so where it starts (llm.make_cli_llm)
            # ...and WHAT IT CAN DO HERE, in one fact (capabilities.fact)
            from . import capabilities, origin
            told = not is_dock(self.store.get_task(self.task_id)) and not origin.stranger(self.store, self.task_id)
            if told and run.startswith('cli:'): late.append(capabilities.fact(self.store, 'all' if hands else 'look', self.pick))
            # ...ITS TOOLS ARE HOW IT ACTS (agenttools.wired: Claude and Codex on any road, every other CLI over ACP's mcpServers, with hands, on
            # the owner's task): each says how it is used. A session with none answers in words, its last words its answer
            from .agenttools import STRANGER_CLIS, wired
            cli_ = _cli_of_pick(self.store, run)
            tooled = hands and (cli_ in STRANGER_CLIS if origin.stranger(self.store, self.task_id) else wired(cli_))
            # ...HIS SYSTEMS ARE FOUND ON DEMAND where the session has the tool for it (list_systems; walk 9, 2026-11-23: the Company Hub's
            # seven tools and its authority rule rode every task, whatever it was) - said here only to a session with no tools to ask with
            if hands and not tooled:
                from . import docsync
                if (systems := docsync.agent_systems(self.store, tooled, self.task_id)): system = f'{system}\n\n{systems}'
            # ...and the owner's own mail, which a stranger's task never reads (the route refuses it too: server._owner_history): searched by
            # the session itself where it has hands, else for it - what was found is material, said as such
            prior = history_brief(self.store, self.task_id, hands)
            if prior: user = f'{prior}\n\n{user}'
            from . import outputs
            # ...THE FILES THE TASK CAME WITH, BY EVERY DOOR: a mail's attachments and his ask's own (its Files field - New, the phone). New's
            # were saved and drawn on his line, and never named to the agent (walk 9, 2026-11-23: five asks "from this" answered "no file")
            from .store import files_of
            source_paths = [r['path'] for r in outputs.task_files(self.store, self.task_id, agent=True) if r.get('attachment') and r['path']] \
                           + files_of(self.store.get_task(self.task_id))
            paths = list(dict.fromkeys(source_paths + list(attachments or [])
                                       + [m.group('path') for m in _IMAGE_PATH.finditer(text)]))
            # A SWARM HAS BEGUN ONCE ITS AGENT DID SOMETHING: a first try that never reached it (signed out, a limit) marked it begun, and the
            # retry was told to continue work nobody had started
            fresh = [bool(getattr(self, 'swarm', ''))]
            def began():
                if fresh[0]: fresh[0] = False; self.store.begin_swarm(self.task_id)
            def visible(kind, name, detail):
                if kind == 'artifact':                 # a published page: kept on the task, not a line of the trace
                    from . import claude_artifacts
                    try:
                        if isinstance(detail, dict): claude_artifacts.keep(self.store, self.task_id, detail, by=self.agent or 'agent')
                    except Exception as e: logger.warning(f'general: published page not kept on task {self.task_id}: {e}')
                    self.trace_revision += 1
                    return
                detail = _drafts_hidden(kind, name, detail)      # the pane, the trace and the kept steps alike (sessionrecord.hide_draft)
                self._remember_trace(kind, name, detail)
                if trace: trace(kind, name, detail)
                if kind == 'tool_call':
                    began()
                    target = next(iter((detail.get('args') or {}).values()), '') if isinstance(detail, dict) else ''
                    self._out(f'\x1b[33mtool>\x1b[0m {name} {str(target)[:180]}\r\n')
                elif kind == 'live' and isinstance(detail, str) and name not in ('thinking', 'writing'):      # ...snapshots are the chat's, not the pane's
                    # the ACP road's progress (a tool call, its completion, a plan) - the argv road's
                    # stream-json arrives as `tool_call` above; over ACP it is a `live` line, and the pane
                    # and the Board card showed nothing but "you>" for the whole turn (2026-09-20)
                    self._out(f'\x1b[2m{name}> {detail[:180]}\x1b[0m\r\n')
                elif kind == 'tool_result' and isinstance(detail, dict) and detail.get('is_error'):
                    self._out(f'\x1b[31mtool error>\x1b[0m {str(detail.get("result") or "")[:240]}\r\n')
            # ...AND A RUN OVER ACP HANDS IN THE AGENT'S OWN UPDATES (agents.run_acp): they are this chat's record, kept as a coding session's is -
            # one row per call, patched in place - its trace (above) the pane's, the transcript's and the account's
            from . import chatlog
            def acp(u):
                if u.get('sessionUpdate') == 'tool_call': began()
                chatlog.feed(self.store, self.task_id, self.sid or '', 'acp', acp_hidden(u), keep=True)
            visible.acp = acp
            # Continue the CLI's own conversation rather than starting a new one and re-typing
            # the transcript into it. Every turn used to be a fresh `claude -p` carrying the
            # whole chat again - slower, dearer, and silently forgetful once the conversation
            # outgrew MAX_CONTEXT. Resumed, the CLI still has what it read and did last turn,
            # so the turn itself is all that has to be said.
            # ...and it may LOOK THINGS UP. A CLI brain with no cwd and no browser fell through to
            # make_cli_llm's classifier profile - `--tools ''`, the permission bypass stripped -
            # because that function reads "no hands" as "reads untrusted mail, gets nothing". The
            # chat is the OWNER talking: asked to research a company it answered "I don't have a web
            # search tool in this session" (TQ-0420). `research` is the grant reports already use -
            # Read/Glob/Grep/WebFetch/WebSearch, granted so a headless run need not click, and no
            # command, edit, write, or MCP tool. Looking is not acting.
            build_args = dict(pick=self.pick, model=self.chosen or None, trace=visible,
                              cancel=cancel, resume=self.cli_sid or None, research=not hands, fallback_user=user,
                              # the task's CLI stays open between messages instead of starting again (clipool)
                              # ...keyed `general:` for an agent's work, which no clock ends (llm.make_cli_llm), `dock:` for the Assistant's chat
                              keep=self.keep(),
                              # whose words the task carries decides how its CLI launches (origin.py)
                              task_id=self.task_id)
            # the NAME always rides (so a browser this session opens is one the pane can find); the
            # shell and the browser brief ride only for a task that asked for a browser
            if browser_env: build_args.update(extra_env=browser_env)
            # the CLI's own hands, in Taskuary's scratch folder (llm._build_llm), with the session's token in its environment
            if browser_tools or hands or desk: build_args.update(cli_tools=True)
            # ...and the browser hold as this chat's own hook: the user-wide one never knew a headless chat, so Pay went through (2026-10-25)
            # ...ALWAYS, where its CLI can hold: the hook only asks whether this chat's browser is held, and a session given it on one turn and not
            # the next changed its launch (--settings), so its warm conversation was closed and reopened on a follow-up (2026-11-16)
            if self.holds_browser(): build_args.update(hold_sid=self.sid)
            # WHICH GEAR: session work takes the MAIN model - a general worker is doing a job, not
            # classifying one message. The dock is the Assistant's own chat and keeps the quick
            # gear it shares with triage (aidefaults). See the 2026-09-16 spec.
            build_args['gear'] = 'light' if is_dock(self.store.get_task(self.task_id)) else 'main'
            # ...ONE AGENT, its gear the router's (brainroute): the task's level - his correction, else triage's - picks his AI for it
            if exchange or self.workflow_pin or getattr(self, 'swarm', ''):
                build_args.update(model=self.model, pinned=True)
            brain = llm_mod.build_llm(self.store, **build_args, job='general')
            if not brain: raise RuntimeError('the AI chosen for this is not available - pick another, or connect it again')
            # ...IT HAS AN AI: at work, and what his lines answered is answered - said before that, a start that had none left his question closed
            ws.line_over(self.store, self.task_id, [r.get('LineId') for r in took], True)
            # ...Taskuary's own turn (a line on the thread, a check-back) is not the owner speaking: their question still waits (the night run,
            # 2026-11-09: every wake cleared it, so the agent asked "who runs the portal?" again on six turns to keep it on screen)
            try: ws.record(self.store, self.task_id, self.sid, 'working', text=ws.WAKE if brief or not as_owner else '', source='api')
            except Exception: pass
            if getattr(self, 'swarm', ''):
                from . import swarm
                brief = swarm.prepare(self, cancel)
                if cancel.is_set(): raise InterruptedError('stopped')
                user = f'{user}\n\n{brief}'           # ...for a conversation that holds none of it: one that goes on is told only what is new, below
            kept_conv = bool(self.cli_sid)
            if kept_conv and self.frozen is None: self.frozen = self._told()
            head, system, news = system, *freeze(self, system, [*late, unlearned(self.store, self.frozen)] if kept_conv else late, kept_conv, by_line=True)
            if self.cli_sid and news: self._remember_session()
            from . import continuity             # ...a fresh conversation's SOURCE MATERIAL says the mail its news names (continuity.unquoted)
            if turn_said and not kept_conv: user = f'{continuity.unquoted(turn_said)}\n\n{user}'
            # THE ONE REPLAY of Taskuary's chat rows (TURNS), said once, only to a conversation that cannot be picked back up (no id, its resume
            # failed, an API brain, a backup provider): one that resumes holds its own history and is told only what is new (turn_events)
            whole = user
            if kept_conv:
                # ...A CONVERSATION THAT GOES ON IS TOLD THE EVENTS SINCE ITS CURSOR (events.py), his lines among them; Taskuary's own words
                # this turn carries (a brief, a wake) follow them
                user = turn_events(self.store, self.task_id, upto, text if as_owner and not brief else '', mails)
                if not as_owner or brief: user = '\n\n'.join(x for x in (user, text) if x)
                if turn_said: user, whole = f'{turn_said}\n\n{user}', f'{continuity.unquoted(turn_said)}\n\n{whole}'
                if news: user = f'{news}\n\n{user}'
                if is_dock(self.store.get_task(self.task_id)):
                    user += f'\n\n{dock_snapshot(self.store)}'
            # ...and WHAT ANOTHER AGENT WROTE TO THIS ONE since its last turn (peers.py): a coding agent on a card hears it on its next turn, as
            # a CLI's is typed it at its prompt - they were kept for a pane it does not have, and never read
            if self.task_id in ON_CARD:
                from . import blackboard as bb, peers
                if (heard := peers.take(self.store, self.task_id)): user, whole = f'{heard}\n\n{user}', f'{heard}\n\n{whole}'
                if self.dirty0 is None and self.cwd: self.dirty0 = bb.dirty(self.cwd)      # what is its own is counted from here (files)
            # Paths are harmless context to an API brain and essential if its CLI backup takes
            # over after a quota failure. The source message already names its files too; this
            # line also carries images attached directly in the composer.
            # ...IN THE ONE BLOCK (with_files: "read these files", as every door writes it), for each file no block in the turn already carries -
            # the first turn names his line's files in his line's own block, and said once more under a second wording the agent read it three
            # times. Carried means in a block (prompt_files: each block stands as a paragraph of its own), never a path met in prose - "compare
            # /d/a.pdf.bak with it" names no /d/a.pdf
            def files(u):
                named = {'', *map(_real, prompt_files(u))}
                return with_files('', rest) if (rest := [r for p in paths if (r := _real(p)) not in named]) else ''
            limit = DOCK_REPLY_TOKENS if is_dock(self.store.get_task(self.task_id)) else MAX_REPLY_TOKENS
            def ask(brain, user):
                self.answering = False
                if on_ask: on_ask()
                try:
                    with llm_mod.watching(visible): return str(brain(system, user, max_tokens=limit, images=_images(paths)) or '').strip()
                finally: self.answering = True            # ...its agent has stopped: a call left open is over, while its words are filed (turn_mark)
            try: reply = ask(brain, user + files(user)); events.commit(self.store, self.task_id, upto)
            except Exception as e:
                # the CLI could not pick that conversation back up (it was restarted, its history
                # was cleared, the id aged out). Start a fresh one and say the whole thing, once.
                # ...but never a turn its CLI died part-way through: it may have done some of the work, and a fresh conversation
                # saying the whole thing again would do it twice (clipool.MID_TURN) - that turn ends, and Continue picks it up. Nor any turn that did not
                # finish on its road (clipool.Unfinished, as the exception says it: died or ended part-way, out of time): its conversation is kept
                # ...nor a start the wall held (sandbox.WallError, NoWall): nothing was asked of its conversation, so it is kept for the retry -
                # "could not resume" dropped the session of every task whose agent started while the wall was still going on (2026-12-08)
                from .sandbox import WallError, NoWall
                if (not self.cli_sid or (cancel is not None and cancel.is_set()) or getattr(self, 'closing', False)
                        or _unfinished(e) or _unfinished(e, (WallError, NoWall))): raise
                logger.info(f"assistant could not resume {self.cli_sid or 'its conversation'} on task {self.task_id}; starting a new one ({str(e)[:160]})")
                self.cli_sid = ''
                # ...ITS CLI NO LONGER HAS IT (hub_agents.Gone, on either road): one plain line in the chat, as a coding pane says it
                from . import agents as hub_agents
                if isinstance(e, hub_agents.Gone): hub_agents.said_afresh(self.store, self.task_id); self.resume_notice = ''
                else: self.resume_notice = 'The original session could not be resumed. Restored from the saved conversation.'
                self._remember_session()
                # THE SAME TURN, ON THE SAME BRAIN, UNDER THE SAME INSTRUCTIONS (the spine audit, 2026-11-09): this was a second copy of
                # everything above, written by hand, and it had drifted - the fresh conversation was not told of the files sent with the
                # turn, how to tick its to-dos, the procedure triage matched or why its browser had not opened; it lost the right to
                # look things up and its place among the open CLIs (so a 300 s leash came back on an agent's turn); and a card with
                # tools was asked without them. Only what "resumed" changes is said again: no id, and the conversation in full
                anew = {**build_args, 'resume': None}
                system = freeze(self, head, late, False)[0]      # ...and a fresh conversation is told what is true now, frozen from here
                brain = llm_mod.build_llm(self.store, **anew, job='general')
                if not brain: raise RuntimeError('the AI chosen for this is not available - pick another, or connect it again')
                reply = ask(brain, whole + files(whole)); events.commit(self.store, self.task_id, upto)
            began()
            actual = getattr(brain, 'last_pick', '')
            if isinstance(actual, str) and actual and actual != self.pick:
                choice = next((o for o in provider_options(self.store) if o['pick'] == actual), None)
                from . import brainroute
                if brainroute.down(self.store, self.pick): self.stood_for = getattr(self, 'stood_for', '') or self.pick      # ...it takes the task back once it is on (_steer)
                self.pick = actual
                if choice:
                    self.provider, self.model = choice['label'], choice.get('model') or ''
                self.cli_sid = ''
                self.resume_notice = 'Continuing from the saved conversation with the backup provider.'
            from . import continuity
            native_id = getattr(brain, 'session_id', '')
            self.cli_sid = ((native_id if isinstance(native_id, str) else '') or self.cli_sid) if continuity.can_resume(self.store, run) else ''
            self._remember_session()
            # ...A TURN STOPPED WHILE ITS BRAIN WAS ANSWERING IS STOPPED: a CLI is killed under it, an AI card's one call cannot be - its answer
            # came back after the x or Remind me and was filed as the turn (the audit, 2026-11-10). Stopped, as the CLI's is
            if cancel.is_set(): raise Stopped('stopped')
            return self._file(reply, paths, t0, browser_tools, browser_offer, **({'exchange': exchange} if exchange else {}))
        except Exception as e:
            stopped = cancel.is_set() or getattr(self, 'closing', False)
            # ...NO TURN BEGAN ON HIS ANSWER, so its question is his again - and his words, said in the chat, are not told beside the answer he gives next
            back = [r for r in took if ws.line_over(self.store, self.task_id, [r.get('LineId')], stopped) and not stopped]
            if back: events.commit(self.store, self.task_id, ids=[e['Id'] for r in back for e in self.store._rows('SELECT Id FROM event WHERE Key=?', (f"said:{r['CommentId']}",))])
            from .clipool import PartWay, TimedOut
            timed = None if stopped else _unfinished(e, TimedOut)
            # ...A TURN THAT DID NOT FINISH KEEPS ITS CONVERSATION, whichever way it ended (clipool.Unfinished: stopped, out of time, ended early,
            # on any road): a stopped first turn lost its id and the next opened a fresh conversation
            from . import continuity
            if (u := _unfinished(e)) and u.session_id and continuity.can_resume(self.store, self.road()): self.cli_sid = u.session_id; self._remember_session()
            # ...AND WHY IT FAILED IS WHAT ITS AI'S CALL CAME BACK AS, not the harness's words for it (walk 27: Codex said "high demand" over a call
            # the relay had failed to send, and over a budget used up): on an AI card's harness the relay's record of its last call (relay.failure)
            cause = e if stopped or timed is not None else self._why(e, t0)
            # ...WHAT CAME IN UNDER IT DIED WITH IT: untold again, and owed a turn of its own as it is where words wait for the turn's end
            if self.joined and not stopped and timed is None: events.untell(self.store, self.task_id, self.joined); _owe(self.store, self.task_id)
            # ...a turn that ran out of time says so in words, not as "Codex exit 1: timed out after 1500s." (2026-11-04)
            said = timed_out_line(e) if timed is not None else (unreached_line(cause, self.provider) or refused_line(cause, self.provider) or str(cause))
            # ...and A TURN TASKUARY STOPPED IS NOT A CLI THAT DIED (the real-CLI walk, 2026-11-11): its process is killed under it by the
            # close or the x, which reads as a death mid-turn (clipool.MID_TURN) - recorded in those words, the rail said "the agent
            # stopped: the agent stopped in the middle of its turn ... type to carry on" of a task its owner had just closed
            # ...ONE WORD FOR HIS STOP ON EVERY ROAD: a turn ended by it (clipool.Cancelled) read "cancelled" - error, trace and worker event alike
            if stopped and _unfinished(e): said = 'stopped'
            # ...A TURN THAT DIES WHILE ITS CARD WAITS ON HIM (the walk of 0.4.6.43: the call held at its card cut, "It stopped without saying why"
            # and Try again drawn UNDER the card): the card is the way on - his press wakes the agent once (locked rules 3, 10) - so nothing more
            # is drawn under it or tried again; the agent hears why it stopped (file_turn's event) at that wake
            from .card import waiting_row
            waits = not stopped and waiting_row(self.store, self.task_id) is not None
            quiet = stopped or waits or timed is not None or is_dock(self.store.get_task(self.task_id))
            # ...the dock's chat has no queue to wait in: its card's line asks him again once the harness runs (harness.CHAT)
            from . import harness
            if is_dock(self.store.get_task(self.task_id)) and (nr := next((x for x in _chain(e) if isinstance(x, harness.NotReady) and not isinstance(x.cid, str)), None)):
                said = harness.said(self.store, nr.cid, nr.why, harness.CHAT)
            # ...AN AI THAT COULD NOT ANSWER NOW says so once, in plain words, with Try again - Taskuary starts no turn by itself (locked rule 3);
            # one that waits on his setup (its wall, its card's harness) says that and is kept in the start queue (queue_retry)
            down = '' if quiet else provider_down(cause)
            again = down and waits_for_setup(cause) and not queue_retry(self.store, self.task_id, cause, down, turn=SETUP_TURN)     # ...said once already
            if down and waits_for_setup(cause): said = down.rstrip('.') + '.'
            else:
                let_go_retry(self.store, self.task_id, failed=False)
                # ...in its own words where Taskuary wrote them (llm.QuotaSpent: which model, and the way past it), else the plain kind
                if down: said = str(next((x for x in _chain(cause) if isinstance(x, llm_mod.QuotaSpent)), '') or down)
            # ...his stop is said by its own line in the chat (the press): marked so the chat's log never also draws it as an error step (feed)
            from . import brainroute
            if down and brainroute.subscription(self.store, self.pick) and not brainroute.backups(self.store) and not waits_for_setup(cause):
                said = said.rstrip('.') + '. No provider was switched. Retry this subscription or choose another AI to authorize a switch.'
            self._remember_trace('error', 'assistant', {'result': said, 'is_error': True, **({'stop': True} if stopped or waits else {})})
            self._out(f'\x1b[1;31merror>\x1b[0m {said}\r\n\r\n')
            self._unusable(e)
            # A TURN THAT DIED IS NOT A TURN STILL RUNNING. The turn opened with a `working`
            # event and, on this road, closed with nothing - so `working` stayed the last word
            # and the task wore "Agent is working" over a CLI that had exited two seconds in.
            # Thirteen hours of it, on a question the chat showed with no answer beneath it
            # (TQ-0496, 2026-09-11: codex refused the model in ~/.codex/config.toml).
            # A background task swallows what it raises, so this is also the only place the
            # reason reaches the log.
            # ...but a turn the OWNER stopped - Stop, or Stop and save closing the session under it - is stopped, never failed: its CLI
            # exits mid-turn, and read as a failure the start was put back in the queue and run again (the overnight run, 2026-11-03)
            # A TURN REFUSED FOR A STRANGER'S WORDS IS THE HOLD, NEVER A FAILURE (rules part 4; the recorded walk, 2026-11-10: a running head with
            # nothing behind it, never saying why): said once on the task with its Trust presses (ingest.held_start - the queue's road and a
            # coding line's), the session ended under it, no failed run counted
            from .ingest import held_start
            if not stopped and held_start(self.store, self.task_id, e):
                if not is_dock(self.store.get_task(self.task_id)): self._end_soon(learn=False, report=False)
                e.filed = True; raise
            if timed is not None:
                # ...and one that RAN OUT OF TIME paused: its run ends stopped, in words that say why, on the thread it was on - so Continue
                # resumes it with what it made, and no start queue runs a long build again from the top
                turnend.cut(self.store, self.task_id, self.sid, TIMED_OUT, said)
                logger.warning(f'assistant turn on task {self.task_id} ran out of time: {e}')
                if not is_dock(self.store.get_task(self.task_id)): self._end_soon(learn=False, report=False)
                raise Stopped(str(e)) from e
            # ...and one that failed is filed where it happened, with what it did and why it ended (file_turn) - before its run reads failed
            if not stopped and not is_dock(self.store.get_task(self.task_id)):
                from . import funnel
                try:
                    kept, why = [x for x in self.trace if x.get('type') != 'error'], said if down else funnel.failure(said[:4000], self.task_id)['sentence']
                    say_failure(self.store, self.task_id, kept, why, bool(down), drawn=not (waits or again)); e.filed = True       # ...said: a door behind it says nothing more
                except Exception as skipped: logger.warning(f'task {self.task_id}: the failed turn was not filed - {skipped}')
            turnend.cut(self.store, self.task_id, self.sid, 'api', said, failed=not stopped, wire=self.wire())
            # ...an exception with no words (queue.Empty) is named by its type: this line read "failed on task N: " and nothing more
            logger.warning(f'assistant turn failed on task {self.task_id}: {str(cause) or type(cause).__name__}' + (f' (the harness said: {e})' if cause is not e else ''))
            # ITS CLI DIED PART-WAY THROUGH (clipool.MID_TURN): the turn was not sent again, as it may have done some of the work.
            # The session ends here, its conversation saved - so the task reads stopped and its row offers Continue, which picks the
            # saved conversation back up; a session left open over a dead process offered Stop and save on nothing (2026-10-21)
            if stopped: raise Stopped(said) from e
            if _unfinished(e, PartWay): self._end_soon(learn=False)
            # A FAILED TURN IS SAID AS A FAILURE (owner-approved, 2026-10-21): left open, the session read alive and not busy - "waiting
            # on you" on the card, the rail and the Board over an agent that never ran. It ends here, its conversation kept, so every
            # surface reads its last word (workerstate.ended: failed) and the step offers Try again. A turn the owner stopped is not a
            # failure, and the dock is the app's own chat, not a run.
            elif not cancel.is_set() and not is_dock(self.store.get_task(self.task_id)):
                self._end_soon(learn=False, report=False)
            raise
        finally:
            self.busy, self.last, self.spoke, self.answering = False, time.time(), True, False
            turnend.floor(self.store, self.task_id)
            if exchange: exchange['at'] = self.last
            self._cancel = None
            from . import clipool, terminal
            self.cli_up = clipool.is_live(f'general:{self.task_id}')       # watched while it sits idle (cli_gone)
            # ...the turn ended in this process, filed or failed: nothing is left for a restart to keep. One the app's close killed under it
            # keeps what it said - the process is going down with it. ANY OTHER CLOSE IS NO RESTART (the timeline stress round, 2026-11-18):
            # a turn Stop and save closed was kept too, and the next start, days on, filed its old words at the foot of the chat as cut
            if self.alive or not terminal.CLOSING.is_set():
                from . import sessionrecord
                sessionrecord.drop_live(self.task_id)
            self._out('\x1b[1;34myou>\x1b[0m ')
            origin.OWNER_SPEAKS.reset(own_tok)
            self._let_go()


    def _let_go(self):
        "Its place in line given back - by a turn over, or one that had nothing left to say."
        self._lock.release()
        # ...and the slot it held is free: what waits in the queue starts (blackboard.freed) - unless a line of its own takes the turn next
        if not getattr(self, 'waiting_turns', 0):
            from . import blackboard
            blackboard.freed(self.store, self.task_id)
            # ...AND WHAT WAITED FOR THIS TURN'S END GOES IN NOW (one road into the agent, #10): a note kept while it worked - a press, a
            # teammate's line - waited up to the waiting room's next look (10 s) with the chat at rest; an ACP session's end does the same
            if self.alive and self.store.waiting_notes(self.task_id): _deliver_soon(self.store, self.task_id)


    def _end_soon(self, **kw):
        """Close once this turn has let go of the session - a failed or cut-off turn's ending. Marked AT ONCE: a line waiting behind it would
        take the floor in that tenth of a second and be cut off by the close; it goes to a fresh session instead (say_line)."""
        self.ending = True
        threading.Timer(0.1, self.close, kwargs=kw).start()

    def _file(self, reply: str, paths: list, t0: float, browser_tools: bool = False, browser_offer: bool = False, exchange=None) -> str:
        """File one turn's answer - its words, as it said them - and its end as every road's (turnend.file)."""
        let_go_retry(self.store, self.task_id, failed=False)     # ...the AI answered: the start that waited on his setup is no longer owed (queue_retry)
        # ...AND THE ANSWER IS FILED WHATEVER ONE OF ITS ACTS DOES (the agent audit, 2026-11-22): each act runs under `act`, and one that fails is
        # said on the task as its own line, where it happened
        act = lambda what, f, *a, default=None, **k: _act(self.store, self.task_id, what, f, *a, default=default, **k)
        if not reply and is_dock(self.store.get_task(self.task_id)): raise RuntimeError('the model returned an empty response')
        # An API-backed assistant has no shell, so Hub publishing rides as a private response
        # envelope. Consume it before the response enters history or reaches the browser.
        from . import handbook as hub
        if hub.enabled(self.store) and reply:
            reply = act('saving to the Hub', hub.publish_assistant_entries, self.store, self.task_id, reply, 'assistant', default=reply) or 'Saved to the Hub.'
        none_said = ''
        # TASKUARY-PROPOSE: a write it may not make by itself (a read-level connection) waits on the task for the owner (wrapup.finish)
        from . import proposals
        if proposals.MARK in reply and self.store.get_setting('proposals_enabled', '1') == '1':
            miss = []
            try: proposals.collect(self.store, self.task_id, reply, 'assistant', miss)
            except Exception as e: logger.warning(f'proposal collection failed for task {self.task_id}: {e}')
            # ...and an answer that was only the mark never says "it waits for your yes" over one that was refused (its next turn hears why)
            reply, none_said = proposals.strip(reply).strip(), (f'What I proposed was not put on a card: {miss[0]}' if miss else 'Proposed - it waits on the task for your yes.')
        # the page the turn ended on is where a restarted session's browser reopens (browserview.keep_page)
        if browser_tools:
            from . import browserview
            try:
                st = browserview.state(self.sid, fresh=True)
                # ...in full: the state file's address has no query string, and a sign-in page reopened without it never drew
                browserview.keep_page(self.task_id, (st.get('open') and browserview.page_url(self.sid)) or st.get('url'))
                # an offered browser the agent opened is the task's from now on: the next turn is told it is open, not offered
                if browser_offer and st.get('open'):
                    self.store.tag_task(self.task_id, browserview.WANTS, actor='assistant'); self.browser_wanted = True
            except Exception as e: logger.debug(f'could not keep the page of task {self.task_id}: {e}')
        got = turnend.file(self.store, self.task_id, self.sid, 'api', reply, self.trace, none_said=none_said, answer=True, t0=t0, wire=self.wire())
        if exchange and got['filed']:
            from . import events
            events.answered(self.store, self.task_id, exchange['speaker'], reply)
            if got['end'] == 'done': exchange['reply'] = reply.strip()
        reply = got['reply']
        self.store.audit('task', self.task_id, 'assistant_reply', 'assistant', 'agent',
                         {'provider': self.provider, 'model': self.ran(), 'chars': len(reply), 'took': round(time.time() - t0), 'warm': bool(getattr(self, 'warm_', False))})
        self._out(f'\x1b[1;32massistant>\x1b[0m {reply}\r\n\r\n')
        return reply

    def trust_moved(self) -> bool:
        "Was this session's CLI conversation born in a mode the task no longer has - under the reviewer and now trusted, or the other way?"
        from . import origin
        return bool(self.cli_sid) and (self.cli_sid == self.store.get_setting(f'stranger_sid:{self.task_id}')) != origin.stranger(self.store, self.task_id)

    def idle_why(self, now: float = None, locked: bool = False) -> str:
        "'' when this session may idle out now (idle_out), else why it stays: a turn on or waiting, an input on its way, the owner's part on its page."
        if not self.alive: return 'ended'
        if is_dock(self.store.get_task(self.task_id)): return "the dock is the app's own chat"
        if self.busy or getattr(self, 'waiting_turns', 0) or (not locked and self._lock.locked()): return 'a turn is on'
        from . import presswait            # ...and never under a call of it held at his card: its press is that call's answer (agenttools.held)
        if presswait.holding(at=(self.store, self.task_id)): return 'a call of it waits for his press'
        if ((now or time.time()) - max(self.last, self.seen)) < idle_for() and not self.cli_gone(): return 'not idle long enough'
        from . import ingest
        q = self.store.get_dispatch(self.task_id) or {}
        if starting(self.store, self.task_id) or q.get('Turn') == TURN_OWED and q.get('State') != 'retrying': return 'an input is on its way'
        if self.store.waiting_notes(self.task_id): return 'notes wait for it'
        # ...nor while the owner has a part on its page (a sign-in, a step handed over, a held act): the browser stays up until the agent answers
        return page_needs_owner(self.store, self.task_id)

    def cli_gone(self) -> bool:
        """ITS CLI DIED WHILE IT SAT IDLE (the product audit, 2026-11-08): killed, the session still read alive - "waiting on you" on the bell,
        the rail and the Assistant over an agent that did not exist. One whose process was up after its last turn and is not now is idled out
        at the next sweep, as quietly as idle time would; the next line starts it again with the whole conversation."""
        from . import clipool
        return bool(getattr(self, 'cli_up', False)) and not clipool.is_live(f'general:{self.task_id}')

    def idle_out(self, now: float = None) -> bool:
        """Close QUIETLY after idle_for() with nothing going on (the owner, 2026-11-05: "instead of keeping it open forever it should just shut
        down keeping the chat same ui ... restart in backend"). Not a close: no report, no learning, no held reply released, no line in the chat,
        no worker event, the task's state untouched. Its CLI stops, its conversation stays saved, and the next typed line or joined mail starts
        it again as this same run (IDLED, start_session). Idle time only - a turn running is never cut off. What the task reads is not this
        process's to keep (the owner, 2026-11-07): its open question is the run's recorded ask, open until answered, and a turn that asked
        nothing is done for now - both read off the task (taskstate.open_question), so idling out changes neither."""
        if not self._lock.acquire(blocking=False): return False
        try:
            if self.idle_why(now, locked=True): return False
            # ...SAID AS IT WAS (walk 9, 2026-11-23: a 4-minute-old agent whose CLI the pool had closed was logged "idle for 1800s")
            why = 'its CLI was closed while it sat between turns' if self.cli_gone() else f'it was idle for {int((now or time.time()) - max(self.last, self.seen))}s'
            self.alive, self.ended = False, time.time()
        finally: self._lock.release()
        from . import clipool
        clipool.close(f'general:{self.task_id}')
        IDLED[self.task_id] = self.sid
        self._left()
        logger.info(f'task {self.task_id}: its agent closed quietly - {why}; the next input starts it again')
        return True

    def stop(self) -> bool:
        """Stop the answer being written now - the STOP BUTTON, and nothing else.

        Closing the browser stream used to do this, which meant leaving the Board tab, hitting
        refresh, or any remount killed an answer that was seconds from finishing - and the reply
        was never written, so it looked as though the assistant had ignored the question (the
        owner, 2026-08-31). Walking away is not stopping: the run finishes on its own thread and
        the reply is filed on the task, where the chat picks it up when you come back."""
        c = self._cancel or getattr(self, '_debate_cancel', None)
        if c is None: return False
        c.set()
        return True

    def close(self, learn=True, report=True):
        self.closing = True          # a turn running now ends because of this, not on its own (send_prompt: stopped, not failed)
        # ...and is TOLD so: a brain with no process to kill (an API card) reads only this, and a CLI killed below must not be taken
        # for one that "could not resume" - the whole turn was said again to a fresh conversation, on a task just marked done
        c = getattr(self, '_cancel', None)
        if c is not None: c.set()
        # Coding sessions already ask this at wrap. General sessions used to bypass that branch,
        # so everything the assistant learned about the business disappeared with the chat even
        # though the Hub explicitly holds more than technical facts. A session boundary is the
        # conservative time to ask once; duplicate close calls are no-ops, and learning can never
        # prevent the session itself from closing.
        was_alive = self.alive
        # ...and its CLI stops too: a closed task keeps no live process (clipool) - ITS OWN, never its successor's (CI, 2026-12-11): a failed
        # turn's close runs a tenth of a second on (_end_soon), and the task's next session, already up on the same key, was killed mid-turn
        from . import clipool, terminal
        if not any(x is not self and isinstance(x, GeneralSession) and x.alive and x.task_id == self.task_id and getattr(x, 'store', None) in (None, self.store)
                   for x in list(terminal.SESSIONS.values())):
            clipool.close(f'general:{self.task_id}'); clipool.close(f'dock:{self.task_id}')
        # The application-level dock is already offered the Hub publishing road on each turn.
        # Mining it again on New chat launched a hidden Claude process for an ordinary archive;
        # repeated New chats could overlap those minute-long closeout calls and make the next
        # visible answer contend with work the owner never asked to run.
        # ...BEHIND, never inside whatever closed it: a hand-over to another AI waited 71 s on the gateway's memory call before the new AI was picked
        task = self.store.get_task(self.task_id)
        if was_alive and learn and not is_dock(task):
            from . import handbook as hub
            if (transcript := conversation_text(self.store, self.task_id)) and hub.enabled(self.store):
                brain = lambda *a, **k: llm_mod.build_llm(self.store, pick=self.pick or None, model=self.chosen or None, job='memory')(*a, **k)
                threading.Thread(target=hub.learn_from_session, args=(self.store, self.task_id, transcript, 'assistant'), kwargs={'llm': brain},
                                 daemon=True, name=f'learn-{self.task_id}').start()
        if was_alive and report and not is_dock(task): report_note(self.store, self.task_id)     # a failed turn files no result
        # ...and a reply held while it worked is settled, as a pty session's is (terminal.release_held): an earlier session's closed as
        # superseded, any other back for your yes - held for good otherwise
        if was_alive and self.store is not None:
            from . import terminal
            try: terminal.release_held(self.store, self.task_id, 'assistant')
            except Exception as e: logger.debug(f'the held reply on task {self.task_id} stayed held: {e}')
        self.alive, self.ended = False, time.time()
        if was_alive:
            from . import browserview
            try: browserview.keep_page(self.task_id, browserview.state(self.sid, fresh=True).get('url'))
            except Exception as e: logger.debug(f'could not keep the page of task {self.task_id}: {e}')
            browserview.close(self.sid, self.task_id)
        self._out('\r\n\x1b[2msession closed\x1b[0m\r\n')
        self._emit(None)

    def info(self, tail=0, details=True):
        # ...and the ONE sentence for its state, as a pty session carries it (terminal.worker_fields):
        # without it the Timeline row of a chat waiting on the owner had AgentWaiting and no AgentLine
        from . import workerstate as ws
        waiting = rests(self.store, self)
        # ...and WHAT IT ASKED: an ask_owner is recorded as an open request with its choices, and `request` was
        # hardcoded None here - so a regular agent's question and its answer pills never reached the rail or the chat
        # card (A9, 2026-09-25). The request's own kind leads, as a pty session's does (terminal.worker_fields).
        try: req = ws.asking_of(self.store, self) if waiting and self.store is not None else None
        except Exception as e:
            logger.debug(f'general: no request read for {self.sid}: {e}'); req = None
        # ...and nothing else: a reply that merely ENDS in a question mark is not a request (2026-10-11, "everything should be
        # ai") - a question the owner must answer arrives by ask_owner or not at all, and without one it is parked
        sub = ws.sub_state(waiting, False, req)
        base = {'sid': self.sid, 'label': self.label, 'cwd': '', 'taskId': self.task_id,
                'agent': self.agent, 'cli': 'taskuary', 'mode': self.mode, 'alive': self.alive,
                # ...and the TURN's own start while one runs (self.last is set as it takes): the chat's counter ticks from it (GeneralWorkspace RanFor)
                'busy': self.busy, 'turn_started': self.last if self.busy else None,
                'started': self.started, 'idle': self.idle(), 'phase': self.phase(),
                'waiting': waiting, 'request': req, 'state': sub, 'line': ws.says(sub, ws.SHOWN, (req or {}).get('text')) if sub else None,
                'cmd': f'{self.provider or "AI connector"} {self.ran()}'.strip(),
                'provider': self.provider, 'pick': self.pick,
                'connector_id': int(self.pick.split(':', 1)[1]) if self.pick.startswith('connector:') else None,
                'model': picked_on(self.store, self.task_id, self.pick) or self.ran(),      # ...what it runs on next: his pick, before the turn that runs it
                'resume_notice': self.resume_notice, 'next_ai': next_ai(self.store, self.task_id) or None,
                **({'tail': self.tail(tail)} if tail else {})}
        if not details: return base
        from . import browserview
        return {**base, 'trace': list(self.trace), 'trace_revision': self.trace_revision,
                'files': [], 'browser': browserview.state(self.sid), 'work': None}


# A START IN FLIGHT IS ITS TURN'S ROW (turnend.start, starting): the walk's opening turn, a Continue, a carried-on turn - whichever kind of
# agent comes up (the owner, 2026-11-10: "coding and general use the same code when it comes to interactions so there should be no difference").
OPENING = turnend._BEHIND    # ...the starts this process stands behind, by the name a locked test's teardown clears (tests/contract)
# ...AND A MAIL HANDED TO IT IS AS A TYPED LINE (the owner, 2026-11-13: "if a new message comes in, it's like typing"): a line that joined the
# thread was handed to the chat agent at rest and waited seconds for the rest of a burst before its turn began, and
# in between the task read "agent done", Mark done lit, over a mail owed an answer. A start like his line's, from the hand-over (turnend.start)
starting = turnend.starting


def reopen(store, tid: int, actor='owner', why: str = 'reopened_by_typing', detail: dict = None, also: tuple = ()) -> dict:
    """THE ONE REOPEN, from every door: a closed task - done, or dropped (Let it go) - that his typing, a line owed him, a batch item written
    on or a workflow approved brings back is open again (the owner, 2026-11-05: "typing into chat should continue it or restart it"): an old
    Remind me cleared, its self-close forgotten, one audit row `why`. `also` names the open states a door hands back to him as well ('waiting':
    work arrived on it), its Remind me date cleared with them. The Assistant's own chat is never closed. -> the task."""
    t = store.get_task(tid) or {}
    closed = t.get('Status') in ('done', 'dropped')
    if (closed or t.get('Status') in also) and not is_dock(t):
        # ...its own row FIRST: the store's 'reopened' row is said as a press the moment it is written (chatlog.pressed), and read before this
        # one it stood as "You reopened it" under his typed line, which is the reopen (walk 2, 2026-11-19)
        if closed: store.audit('task', tid, why, actor, 'human' if actor == 'owner' else 'agent', detail)
        store.update_task(tid, {'Status': 'open', 'RemindAt': ''}, actor)
        t = store.get_task(tid) or t
    return t


def _live_of(tid: int):
    from . import terminal
    return next((s for s in list(terminal.SESSIONS.values()) if s.task_id == tid and s.alive), None)


# A CALL IS HELD ONLY INSIDE THE TURN THAT MADE IT (the owner's live routine, 2026-12-02: its Codex asked from a code cell that yielded, polled
# it 13 minutes, gave up and ended its turn - the cell and our held call left open; 88 minutes on his typed answer went to that dead call and
# nothing ran). Every kind of session says which turn is at work in it: a mark that is another once that turn ends or the next begins
UNTOLD = 'untold'                # ...a session whose kind keeps no turn of its own: its call is held while it lives
def turn_of(s):
    "The turn at work in session `s` (its turn_mark): None when none is, UNTOLD where its kind keeps no mark."
    f = getattr(s, 'turn_mark', None)
    try: return f() if callable(f) else UNTOLD
    except Exception as e: logger.debug(f'its turn was not read - {e}'); return UNTOLD


def _at_work(s) -> bool:
    if s is None: return False
    try: busy = s.phase() == 'working'
    except Exception: busy = bool(getattr(s, 'busy', False))
    # ...AND A TURN THAT WAITS ON HIM IS NOT AT WORK (the recorded coding walk, 2026-11-12: the agent ended its turn asking to be signed in, its
    # CLI kept the turn open behind the browser it had started, and the chat read "working 15m" over the sign-in ask): a request its agent
    # raised that stands - a sign-in, a question, a press it is stopped at - is the turn's state, whatever its process says
    return busy and not _asks(s)
def needs_him(store, tid) -> dict | None:
    """WHAT HOLDS TASK `tid` ON HIM NOW, WHATEVER ITS TURN IS STILL DOING - ONE FUNCTION FOR THE HEADER, THE RAIL AND THE CHAT (the design review,
    2026-12-01: "agent working" on the header and the rail over a card its call waited at; walk 37: over "Your turn ... Sign in"): a step handed
    to him on a page (pagestep.front), or a card a call of its agent waits at (presswait) - as a request every surface draws, else None."""
    from . import cardrow, pagestep, presswait
    from .cardqueue import LAND, state, what
    if (step := pagestep.front(store, tid)): return step
    if not (c := cardrow.waiting(store, tid)) or not presswait.holding(c['Key'], (store, tid)): return None
    if c['Key'].startswith('land:'):
        u = next((u for u in state(store, tid)['units'] if u['rids'] == [LAND]), None)
        return u and {'request_id': LAND, 'kind': 'approval_needed', 'ask': 'approve', 'text': what(store, u)}
    rid = int(c['Key'][2:]) if c['Key'][2:].isdigit() else next(iter(json.loads(c['Body'] or '{}').get('rids') or ()), None)
    if not (r := rid and store.get_review(rid)): return None
    return {'request_id': f"rv{r['ReviewId']}", 'kind': 'approval_needed', 'ask': 'approve', 'review': r['ReviewId'], 'text': what(store, {'rids': [r['ReviewId']], 'rows': [r]}, True)}
def _asks(s) -> bool:
    """Does the session's agent have a request of the owner's standing - whatever holds the task on him (needs_him); a CLI session's sign-in,
    question or press it is stopped at too (its worker record)?"""
    if s is None or getattr(s, 'store', None) is None: return False
    try:
        from . import workerstate as ws
        if needs_him(s.store, s.task_id): return True
        if isinstance(s, GeneralSession): return False
        return bool(ws.open_requests(ws.events(s.store, s.task_id, s.sid)))
    except Exception as e:
        logger.debug(f'task {getattr(s, "task_id", "?")}: its requests were not read - {e}'); return False


def at_work(store, tid: int) -> bool: return starting(store, tid) or _at_work(_live_of(tid))


# "THE AGENT IS AT WORK" IS ONE FACT, ONE FUNCTION (the owner, 2026-11-11: a chat stood finished under a header that read "agent working", and a
# turn spun under an answer while the header read done): the task's header and row (taskstate.TaskState.key), the chat's list
# (conversation.items) and the road a typed line takes (take_line) all ask `working`. A start in flight (turnend.starting); a live session that, by its
# own word, is not waiting on the owner (what its info says - the run's word before its screen, terminal.worker_fields); or a line a live
# agent was handed and has not begun on yet (`owed`: a pane takes seconds to say it works)
OWED = 120                    # seconds a line handed to a live agent reads "at work" before its turn shows
def waits(store, s) -> bool:
    """Does this live session wait on the owner, BY ITS OWN WORD - the `waiting` of its info, without building the rest: what decides whether
    it can take a line or hold a call this moment, and what the chat's worker writes its turn's row from (chatlog.rest)."""
    if _asks(s): return True                  # ...a request its agent raised that stands is waiting on him, whatever its process says
    # ...and a session whose own protocol says when its turn ends (ACP's prompt answered): at rest is waiting, whatever the run's record last
    # said (the owner's live task, 2026-11-17: a turn that ended on a held push read `working` in the record, and spun "Thinking..." 20 min)
    if _ours(s): return bool(s.waiting())
    from . import terminal
    try: return bool(terminal.worker_fields(store, s)['waiting'])
    except Exception: return not _at_work(s)
def _ours(s) -> bool:
    from .acpcoding import ACPCoding
    return isinstance(s, (GeneralSession, ACPCoding))
def rests(store, s) -> bool:
    """Does it wait on him AS EVERY SURFACE DRAWS IT: where Taskuary runs its turns itself (an API loop, ACP) its turn's row says (turnend.at) -
    the one record the chat, the header and the rail read, whatever its process is still doing. A pane's turn is its CLI's own: its word."""
    if not _ours(s): return waits(store, s)
    return _asks(s) or not starting(store, s.task_id) and turnend.at(store, s.task_id) not in ('starting', 'working')
def line_pending(store, tid: int, s=None) -> bool:
    "A line the live agent was handed (the ledger's newest `line`) under two minutes ago, its turn not begun, not stopped and not failed since."
    s = s if s is not None else _live_of(tid)
    if s is None: return False
    r = store._one("SELECT At FROM heard WHERE TaskId=? AND Kind='line' ORDER BY HId DESC LIMIT 1", (int(tid),))
    if not r or time.time() - r['At'] >= OWED or max(getattr(s, 'turn_at', 0) or 0, getattr(s, 'last', 0) if isinstance(s, GeneralSession) else 0) >= r['At']: return False
    from . import conversation, funnel
    at = conversation.stamp(r['At'])
    if store._one("SELECT 1 AS x FROM comment WHERE TaskId=? AND ActorType=? AND CreatedAt>=? LIMIT 1", (int(tid), ASSISTANT_TYPE, at)): return False
    # ...nor once he stopped it, or closed the task (the close stops its agent: a line handed before Mark done read "at work" over the closed task)
    if store._one("SELECT 1 AS x FROM audit WHERE EntityType='task' AND EntityId=? AND Action IN ('stopped_turn','close_from_assistant') AND CreatedAt>=? LIMIT 1", (int(tid), at)): return False
    if funnel.run_failed(store, tid): return False
    # ...nor once its pane SHOWED the turn after the hand-over and has not shown work for the screen's own dwell (terminal.stable_phase_of
    # `worked_at`): a CLI with no hooks and no record read here answered on its screen, and the chat read "Waiting for the agent to start" over
    # it for OWED seconds (2026-11-17)
    from . import terminal
    if waits(store, s) and r['At'] < (getattr(s, 'worked_at', 0) or 0) <= time.time() - terminal.PHASE_DWELL: return False
    # ...a CLI with no hooks never says its turn began: its own record does (a step after the hand-over)
    return isinstance(s, GeneralSession) or not any(x['T'] > r['At'] for _sid, _live, steps in conversation._session_steps(store, tid) for x in steps)
def working(store, tid: int, said: bool = False) -> bool:
    "`said`: by its session's own word (waits), for what is decided of the session itself; every surface reads `rests`."
    s = _live_of(tid)
    return starting(store, tid) or (s is not None and not (waits if said else rests)(store, s)) or line_pending(store, tid, s)
def turn_started(store, tid: int, items=None):
    """The clock of the turn at work: its row's (turnend.began - the press that began it; or off the chat's `items` a read already holds), else
    the session's own start of it."""
    s, t = _live_of(tid), next((x for x in reversed(items or ()) if x['kind'] == 'turn' and x.get('state') in turnend.LIVE), None)
    return (t.get('began') or t.get('started') if t else items is None and turnend.began(store, tid)) or getattr(s, 'turn_at', 0) or (getattr(s, 'last', 0) if getattr(s, 'busy', False) else 0) or None


def kept_held(ref: str, out) -> str:
    """What a door that handed a line on says when take_line HELD it (origin.keeps_him: a task a stranger's mail started) - '' when it went to
    the agent. One sentence for every surface: the phone and the Assistant said "Continuing ..." / "Picked up ... again" while nothing ran (2026-11-18)."""
    return f"Your note waits on {ref} - {out['held']}" if isinstance(out, dict) and out.get('held') else ''


NO_LONGER = 'That question no longer waits for an answer, so nothing more was sent.'
class Stale(ValueError): "The question his words answer no longer waits: nothing was kept, opened or told."
def forwards(store, tid: int, forward) -> str | None:
    """A LINE HE SENDS FROM OUTSIDE THE TASK'S CHAT (MetaChat), AS ITS ROW KEEPS IT (comment.Forward). `forward` True: words passed on - they open no closed
    task, and where a card or question waits they are refused, for they are no answer to it (proposals.bears). {'review', 'revision'}: his Reply under that
    card - the one it sets aside, and only as he saw it (verdicts.draft_revision). None: a line of the chat itself. Stale, before anything is written."""
    if forward is None: return None
    if (store.get_task(tid) or {}).get('Status') in (None, 'done', 'dropped'): raise Stale('That task is closed, so nothing was sent.')
    if forward is True:
        if on_him(store, tid): raise Stale('Something waits for you there first, so nothing was sent.')
        return ''
    from . import proposals, verdicts
    rid = int(forward['review']); rv = store.get_review(rid) or {}
    if rv.get('TaskId') != int(tid) or verdicts.under_way(rid) or verdicts.draft_revision(store, rv) != forward.get('revision') or \
            not (proposals.retryable(store, rv) or rv.get('Status') == 'pending' and rid not in proposals.written_past(store, tid)):
        raise Stale('That card changed or is over, so nothing was sent.')
    return str(rid)


def take_line(store, tid: int, text: str, files=None, actor='owner', line_id=None, wait=True, built: bool = False, target: str = None, forward=None, run: str = None, **kw):
    """THE ONE ROAD FOR A LINE THE OWNER TYPES TO A TASK'S AGENT, whatever agent takes it and whatever its session is doing - at work, at rest,
    idled out, ended, never started, closed, after a restart (the owner, 2026-11-10: "coding and general use the same code when it comes to
    interactions so there should be no difference ... it should happen right away"). In this order, before any process is started or woken:
    a closed task opens again (reopen), the line is kept as the owner's (wait_line - a read a millisecond later draws it), the turn is at work
    (turnend.start, its clock the press), and only then does the kind's own starter take it: a chat's turn (say_line) or a coding session's
    next prompt, the session woken or reopened as needed (waitroom.deliver). How a process starts, its callbacks and its cards are the kind's;
    nothing before them is. NOTHING IS FETCHED FIRST (the owner, 2026-11-16: "tell me what to do and i will do it" drew "The newest mail could not
    be read first" over his own typed line): what he types is his, and mail that comes meanwhile reaches the agent as it arrives (waitroom).
    `wait=False`: the starter runs behind the answer (a door that answers at once) - everything before it has happened by then.
    `target`: the one question his words answer (workerstate.ask_id) - Stale where it no longer waits, before anything is written.
    `forward`: sent from outside this chat, or as a Reply under one card of it (forwards) - Stale the same way, and before a file is copied.
    `run`: the one run they are for (devphone.run), kept with them: asked where a coding agent's are delivered (waitroom._deliver), a chat's here and in new_run.
    -> the starter's answer: (session, reply) for a chat, the waiting room's for a coding session; {'kept': row} when not waited for."""
    text = str(text or '').strip()
    forwards(store, tid, forward)
    from . import outputs
    # ...WHAT HE ATTACHED IS THE TASK'S OWN, whatever agent works it (the owner, 2026-11-17: "if you attach item on prompt it's not being sent to
    # agnet"): copied into its folder first - left under attachments/, a coding agent's Read of it was refused as Taskuary's own data. First of
    # all: a line held behind a stranger's Trust keeps the task's copy too, and a line whose only file was no upload is empty, and said so
    files = outputs.take_in(tid, files) if files else files
    if not text and not files: raise ValueError('empty message')
    # ...ALL OF IT ONE TRANSACTION (the owner, 2026-12-09: "why does typing a line take 245 database writes, it should be one no?"): the task opened
    # again, his line kept, heard where it stands, the turn begun under it, a card it moves past set aside and the question it answers answered
    # land together (store.one_write) - no read sees one without the rest, nor his line with no turn starting under it, nor that turn with no
    # start behind it (turnend.start). Kept first, it is heard with its words (chatlog._heard)
    from . import presswait
    # ...THE AI HE PICKED WHILE IT WORKED TAKES THIS LINE (next_ai) - not one that answers a call held at a card, which is that call's
    if (n := next_ai(store, tid)) and not presswait.holding(None, at=(store, tid)):
        from .server import to_next_ai
        to_next_ai(tid, n); kw = {k: v for k, v in kw.items() if k not in ('pick', 'model', 'connector_id')}
    begun, held = [False], False
    try:
        with store.one_write():
            # ...read before his line settles anything - the call it lets go is gone a beat later - and in the same write: read before it, a card that
            # came up between the two was set aside by a line its call never heard (the hand-over race, 2026-12-29)
            held = presswait.holding(forward['review'] if isinstance(forward, dict) else None, at=(store, tid))
            t, line_id, wid, answers = _keep_line(store, tid, text, files, actor, line_id, built, begun, target, forward, held, run)
            # ...his words with it: taken a write later, the call the card let go looked between the two and was answered without them
            if answers is not None and held: take_kept(store, tid, [wid], told=not any(str(x).startswith('rv') for x in answers))
    except Exception:
        if begun[0]: answered(tid, every=True, store=store)
        raise
    if line_id is None: return wid                          # ...held behind a stranger's Trust (origin.keeps_him): kept, no turn
    # ...AND WHERE A CALL OF ITS AGENT IS HELD AT A CARD (agenttools.held) HIS LINE IS THAT CALL'S ANSWER: his answer to its question (ask_owner,
    # or its CLI's own form - agenttools.asked; with no call left waiting his line starts the next turn, below), or the chat
    # moving past the card it waits at (proposals.set_aside_drafts) - heard as the call is let go, drawn under its card, and never a turn or a
    # steer of its own besides (the hold probe, 2026-12-01: a line steered into a session held in a call cut that call on Claude, and on Codex a
    # prompt into a turn at work is a cancel and a new turn - the held call's answer lost on both)
    if answers is not None and held:
        answered(tid, every=True, store=store)
        return {'kept': wid, 'answered': True}
    if not wait:
        store.after_write(threading.Thread(target=lambda: _start_behind(store, tid, t, text, files, actor, line_id, wid, kw), daemon=True, name=f'line-{tid}').start)
        return {'kept': wid}
    return _start_line(store, tid, t, text, files, actor, line_id, wid, kw)


def _keep_line(store, tid: int, text: str, files, actor, line_id, built: bool, begun: list, target: str = None, forward=None, held: bool = False, run: str = None):
    """take_line's writes, inside its one transaction: the task open again and his, his line kept and heard, its turn begun (`begun`), and the
    question it answers answered. -> (task, line id, the kept row's id - or the held answer - and the answers, None where it answers nothing)."""
    from . import workerstate as ws
    keep = lambda: wait_line(store, tid, text, files, line_id, fwd, run, COORDINATOR if actor == COORDINATOR else 'owner')
    fwd = forwards(store, tid, forward)                      # ...asked again where it is written: a card may have come up as its files were copied
    t = reopen(store, tid, actor)
    if not t: raise ValueError(f'no task {tid}')
    from . import devphone, waitroom
    if run is not None and handles(t) and run != devphone.run(store, tid): raise Stale(f'Nothing was sent: {waitroom.ANOTHER}.')
    # ...AND WHAT HE TYPES STARTS THE GENERAL AGENT on a task of another kind - a reply, his own list's (the owner, 2026-11-06: no separate Send
    # to agent form), whichever door his words came by: New's words joined to his own Payworth task sat "waiting to start" for 17 minutes,
    # the switch made only by the task page's box (walk 4, 2026-11-19). A coding task is never one
    if not handles(t) and str(t.get('Kind') or '') != 'coding' and not is_dock(t):
        store.update_task(tid, {'Kind': 'general'}, actor)
        store.audit('task', tid, 'kind_by_typing', actor, detail={'from': t.get('Kind')})
        t = store.get_task(tid) or t
    # ...A WATCHED TASK HE HANDS A LINE TO IS HIS AGAIN (the rail walk, 2026-11-12: its agent set to work while the row stood under Watching,
    # "on you"): back under Tasks before the turn starts, as every other move he makes on it (server.WATCH_ENDS) - from any door, and on a task
    # held for a stranger too (the owner, 2026-11-30: his Send to agent on a watched stranger's task left it under Watching, his line kept)
    from . import origin, watch
    watch.stop(store, tid, actor)
    # ...A TASK A STRANGER'S MAIL STARTED HANDS NOTHING TO AN AGENT (origin.keeps_him): his line is kept and waits by the box, behind the Trust
    # action - on his own task a stranger only joined, his line goes on (origin.his_own)
    if (h := origin.keeps_him(store, tid)): return t, None, {'kept': keep(), 'held': h['line']}, None
    # ...HIS LINE IS THE START THAT WAS OWED: a chat's start queued on his setup (queue_retry) is retired by the line that starts the turn, or the
    # queue started a second one behind it from its own copy (the walk, 2026-12-16: a fourth SQL-write card for an act pressed three times)
    let_go_retry(store, tid)
    # ...A TASK HE TYPES INTO IS HIS (selfclose.claim, as a session he opened)
    if not handles(t):
        from . import selfclose
        selfclose.claim(store, tid, actor)
    line_id = line_id or new_line_id()
    # ...A REPLY UNDER ONE CARD WHERE ANOTHER STILL WAITS sets its own aside and waits with it: no turn starts while a card waits (locked rule 3)
    if fwd and any(int(fwd) not in c['rids'] for c in on_him(store, tid)) and not held: return t, None, {'kept': keep()}, None
    # ...AND A TURN HE STOPPED IS AT REST FOR HIS NEXT LINE, though its CLI has not let go (the bug hunt's stop, 2026-11-12): the page drew the
    # line under the stop, kept unheard it went down by the box, and came back up seconds later when the stopped turn ended. It begins the
    # next turn as a line that waited at the stop does (stop_turn) - heard now, taken when the session is free (send_prompt waits its lock)
    rest = not working(store, tid, True) or getattr(session_for(tid), 'letting_go', lambda: False)()
    # ...AND HIS LINE NEVER WAITS ON IT (the owner's live task, 2026-11-12: a chat poll held its lock, the start waited 45 s on it and was
    # refused, and his line came back red with "messages are still syncing ... try again" glued to it): the line is kept and heard first,
    # the sync runs in the start (_start_line), and a sync that cannot be done goes on from what is stored, said in one plain line
    # ...AN AGENT AT REST HEARS IT NOW (the owner, 2026-11-11: "where the agent listens to it is where it shows"): the line begins its turn, so it
    # stands in the chat from the press with the turn under it; one sent while a turn works waits by the box until a road takes it (take_kept)
    from . import conversation
    wid = keep()
    if rest: conversation.hear(store, tid, [line_id], standing=True, said=' · '.join(x for x in [his_line(text)['text'], *(Path(f).name for f in files or ())] if x))
    turnend.start(store, tid, behind=not rest); begun[0] = True
    # ...ONLY WORDS HE TYPED ANSWER WHAT THE AGENT ASKED HIM (red team round 7: "Find a time", and a follow-up line carrying the other side's
    # subject, settled his questions card as "answered by his line"): a line Taskuary built from a press (`built`) is his press, never his answer
    answers = [] if fwd else ws.line_answers(store, tid, text, actor, target, files, line_id) if (text or target) and not built and fwd is None else None
    if target and not answers: raise Stale(NO_LONGER)
    return t, line_id, wid, answers


def _start_behind(store, tid, t, *a):
    """_start_line behind a door that answered at once (take_line's `wait=False`): a chat's start that failed before its turn could say so
    (no AI connected, a start refused) is filed where it happened, as a failed turn says itself (say_failure) - the answer that would have
    carried it has gone. One the turn filed itself, the hold's, or his stop says nothing more."""
    try: _start_line(store, tid, t, *a)
    except Exception as e:
        logger.info(f'task {tid}: the line was kept, its turn did not answer - {e}')
        if not handles(t) or isinstance(e, Stopped) or getattr(e, 'filed', False): return
        from . import failures
        try: say_failure(store, tid, [], failures.classify(e, act='assistant.message', tid=tid)['sentence'])
        except Exception as x: logger.warning(f'task {tid}: the failed start was not filed - {x}')


def _start_line(store, tid, t, text, files, actor, line_id, wid, kw):
    "take_line's last step: the kind's own starter, the line already kept and at work."
    from . import workerstate
    try:
        if handles(t): return say_line(store, tid, text, files, actor=actor, waiting=wid, line_id=line_id, **kw)
        from . import waitroom
        out = waitroom.deliver(store, tid)
        # ...held where nothing will take it now (a full house, a stranger's task, no AI): kept and said, never "working" over nothing
        # ...and a line kept for a box his own words fill (the owner's live task, 2026-12-08: a turn stood "starting" under his second line with
        # nothing behind it). A line queued behind a turn at work, or a pane coming up, has its worker: its row and clock stay (test_line_road)
        if out.get('state') in waitroom.HELD | {'owner_typing'} and not out.get('delivered'):
            answered(tid, every=True, store=store)
            from . import conversation
            conversation.unhear(store, tid, [line_id])        # ...nobody took it: it waits by the box again
        return out
    except Exception as e:
        # ...A START THAT FAILED UNDER HIS ANSWER GIVES THE QUESTION BACK: his line stays said in the chat, and is not told beside the answer he gives next
        back = not isinstance(e, Stopped) and workerstate.line_over(store, tid, [line_id], False)
        if not handles(t):
            # ...a coding start that could not happen is said where it happened, and the line is his line of the chat, never retried on
            # every tick of the waiting room's clock (a chat's failed turn keeps its line the same way: send_prompt takes it first)
            answered(tid, every=True, store=store)
            take_kept(store, tid, {wid}, told=not back)
            from .ingest import held_start
            if not held_start(store, tid, e): store.add_comment(tid, 'router', 'agent', f"The agent did not start: {_said(e)}")
        # ...and a chat's turn that could not begin (no AI connected, a refused start) is over from the moment it failed: its failed line said
        # it, and the header read "agent working" over it (the Neon walk, 2026-11-19) - one state, from the turn as it ended
        # ...BUT A TURN HE STOPPED ENDS ONLY ITSELF (Windows CI, 2026-11-21): the lines his stop handed over (stop_turn) start the next turn, and
        # wiped with the stopped one's, nothing was at work under them until that turn took the session - the `finally` counts what still waits
        elif not isinstance(e, Stopped):
            answered(tid, every=True, store=store)
            if back: take_kept(store, tid, {wid}, told=False)
        raise
    finally:
        if handles(t): answered(tid, store=store)


def answered(tid: int, n: int = 1, every: bool = False, store=None):
    "A turn took (or answered) the lines accepted for it, or its start failed (`every`): the start is through with the last of them (turnend.unstart)."
    # ...THE KEPT LINES ARE THE COUNT (the recorded walk, 2026-11-11: a coding chat read "working" four minutes after its answer - a line
    # steered into the turn was taken and never counted off): while the task's session lives and a line still waits, its start is in flight
    # ...`store`: the caller's; a session that holds none to give (acpcoding) is answered on its own, else wherever the start stands
    st = getattr(_live_of(tid), 'store', None)
    if not every and st is not None and waiting_lines(st, tid): return
    if (st := store or st) is not None: turnend.unstart(st, tid)
    else: turnend.unstart_any(tid)


# QUIET WHEN IDLE (the owner, 2026-11-05: "Just good hygiene"): a chat agent nobody has spoken to for clipool's idle period closes without a
# word (GeneralSession.idle_out) and the next input brings it back. A task here has no agent running and reads so - not working, not waiting
# on you - while its chat stays exactly as it was.
IDLED = {}                   # task id -> the sid of its session that idled out


def idle_for() -> float:
    "The same period a live CLI process is kept open for (clipool.IDLE_SECONDS) - read now, so a test can shorten it."
    from . import clipool
    return clipool.IDLE_SECONDS


def idled(tid, store=None) -> bool:
    "Did this task's agent idle out, with nothing since? A closed task's is over, not idled (with `store`)."
    if tid not in IDLED or session_for(tid): return False
    return store is None or (store.get_task(tid) or {}).get('Status') not in ('done', 'dropped')


def idle_sweep(now: float = None) -> list:
    """Every chat session and coding session over ACP idle past its period, closed quietly - [task ids]. Run on the waiting room's clock
    (waitroom.tick) - and one at rest whose turn's row still reads open has it written at rest (chatlog.rest: no surface reads a turn at work
    off a row its session has left)."""
    from . import browserview, chatlog, terminal
    out = []
    for s in [x for x in list(terminal.SESSIONS.values()) if callable(getattr(x, 'idle_out', None))]:
        try:
            if s.idle_out(now): out.append(s.task_id)
            elif s.store and s.task_id and not s.busy:
                browserview.work_over(s.store, s.task_id, s.sid)      # ...a task whose work is over has its browser closed now, not an idle period on
                if turnend.at(s.store, s.task_id): chatlog.advance_soon(s.store, s.task_id, whole=chatlog.REST)
        except Exception as e: logger.debug(f'task {s.task_id}: idle check failed - {e}')
    return out


def say_line(store, tid: int, text: str, attachments=None, connector_id=None, model=None, pick=None, actor='owner', trace=None, cancel=None,
             waiting: int = None, started=None, line_id: str = None, delivery_instructions: str = None, **turn):
    """THE ONE ROAD FOR A LINE THE OWNER SENDS TO A TASK'S AGENT (the owner, 2026-11-07): the first line and every one held behind a running
    turn alike. Kept the moment it is sent (send_prompt), handed to the agent's session - started, or brought back, as needed - and, where
    that session ends under it (a turn failed, it idled out, a wrap-up closed it), handed once to a fresh one, which takes the kept line: a
    held line came back "reload the page and ask again" where the first line's road had started again quietly. -> (session, reply);
    `started(session)` hears each session it is given to. A chat's starter behind the one road (take_line), which kept the line and its files.
    `turn`: what kind of turn it is, as send_prompt takes it (brief, kept, as_owner, echo) - Continue's and Resume's own turns take this road too:
    on their own they met a session that had just ended and said nothing (the Continue round, 2026-11-18)."""
    def opened():
        ses = start_session(store, tid, connector_id, model, actor, pick)
        if started: started(ses)
        return ses
    def say(ses, kept): return ses.send_prompt(text, attachments, connector_id, model, pick=pick, trace=trace, cancel=cancel, waiting=kept or waiting,
                                               line_id=line_id, delivery_instructions=delivery_instructions, **turn)
    return handed(store, tid, opened(), say, opened, lambda _ses: cancel is not None and cancel.is_set())




def session_for(tid: int):
    from . import terminal
    return next((s for s in list(terminal.SESSIONS.values())
                 if s.task_id == tid and s.alive and getattr(s, 'mode', '') == 'assistant'), None)
def cold(tid: int) -> bool:
    "The turn now beginning on task `tid` opens its agent's CLI (GeneralSession.cold): no session is there to hold one, or a chat's is not up."
    s = _live_of(tid)
    return s is None or bool(getattr(s, 'cold', lambda: False)())


def drop_session(tid: int) -> int:
    """Forget every finished session on this task. A session that has ENDED is not a session:
    left in the registry it kept the task occupied, and the next question was refused with
    "this task already has a different live session"."""
    from . import terminal
    gone = [sid for sid, t in list(terminal.SESSIONS.items())
            if getattr(t, 'task_id', None) == tid and not t.alive]
    for sid in gone: terminal.SESSIONS.pop(sid, None)
    return len(gone)


_OPENING: dict = {}                     # task -> the lock its session is looked for and opened under (start_session)
def start_session(store, tid: int, connector_id=None, model=None, actor='owner', pick=None) -> GeneralSession:
    from . import terminal
    task = store.get_task(tid)
    if not task: raise ValueError(f'no task {tid}')
    if not handles(task): raise ValueError('assistant view is for general, research, marketing, and triage tasks')
    terminal.resume_task(store, tid, actor)
    # ...and the browser is what triage read the work to need, at every door that lands here - the task's box, Send to agent, the offer,
    # the assistant's hand-off (ingest.mark_browser, 2026-10-29). Before the brain is picked: a browser task is a CLI's (walk_pick)
    from . import ingest
    if not session_for(tid) and ingest.mark_browser(store, tid): task = store.get_task(tid) or task
    from . import agentdesktop
    if not session_for(tid) and agentdesktop.mark_from_triage(store, tid): task = store.get_task(tid) or task      # ...and the desktop's
    # ...a swarm's task nobody steered starts on its lead, and the model kept with it
    if task.get('SwarmPick') and connector_id is None and not model and not pick and not session_for(tid) and not (store.saved_session(tid) or {}).get('Pick'):
        pick = task['SwarmPick']; model = picked_on(store, tid, pick) or None
    # A WORKFLOW RUN starts on its workflow's brain - the general agents' own unless it asked for a harder model or more effort
    # (workflows.brain). Only a first start nobody steered: a saved conversation or the owner's pick at the strip stands.
    if task.get('Source') == 'workflow' and connector_id is None and not model and not pick and not (store.saved_session(tid) or {}).get('Pick') and not session_for(tid):
        from . import workflows
        b = workflows.brain_of_task(store, task)
        if b and b['pick']: pick, model = b['pick'], b['model'] or None
    # A setup walkthrough speaks with the Assistant's own brain, not the dock's; a browser task needs
    # a CLI to drive the embedded browser - walk_pick says which. An explicit provider choice still wins.
    if (task.get('SourceRef') == SETUP_REF or _browser_task(task)) and connector_id is None and not model and not pick and not store.saved_session(tid):
        pick = walk_pick(store, task) or None
    # ...ONE CLAIM OPENS IT (seed 58, 2026-12-11): the look for a live session and its registration are one step per task. Two roads opening
    # at once - his press's wake (follow_up) and a line's start whose session ended under it (say_line's second try) - each found none,
    # each built its own, and both turns were told the same events: two runs live, the agent woken twice. The one that comes second
    # gets the first's session, and its turn waits that session's lock
    with _OPENING.setdefault(int(tid), threading.Lock()):
        existing = session_for(tid)
        if existing:
            if connector_id is not None or model or pick:
                chosen = existing.asks(connector_id, model, pick)
                if existing.busy and (chosen[0], chosen[2]) != (existing.pick, existing.model):
                    raise ValueError('Wait for the current response to finish before changing providers.')
                existing.select_provider(connector_id, model, pick)
            return existing
        # A session that has ENDED is not a session. It used to sit in the registry keeping the task
        # occupied, so the next question got "this task already has a different live session" and,
        # because a failed run said nothing at all, looked like the assistant ignoring you.
        drop_session(tid)
        other = next((s for s in list(terminal.SESSIONS.values()) if s.task_id == tid and s.alive), None)
        if other: raise ValueError(f'this task already has a live {getattr(other, "agent", "") or "terminal"} '
                                   'session - close it (the ✕ on its pane) and ask again here')
        # ...an agent that IDLED OUT comes back as the same run (idle_out): its sid, so its drafts and questions are still its own, and no
        # "continuing from the saved conversation" - to the owner nothing stopped
        back = IDLED.pop(tid, None)
        session = GeneralSession(store, tid, connector_id, model, pick, sid=back)
        if back: session.resume_notice, session.spoke = '', True
        terminal.SESSIONS[session.sid] = session
    # ...and a saved session is live again, as every terminal door says (terminal.open_session, A22): Continue on a general task kept
    # "You stopped it and its report is written" over the new run, so a turn that then died read as stopped, not failed (2026-10-26)
    store.tag_task(tid, terminal.SAVED, False, actor)
    # ...and a START it had queued is this one, whatever the door, as a coding session's is (terminal.open_session): the owner's own start in
    # a full house left the row, the rail read "queued - starts when a slot frees" over the working assistant, and the drain started it again.
    # A conversation's queued next TURN stays: the session takes it (blackboard.drain). The queue's own start (`router`) is the drain's to clear:
    # a send that fails after the session opened is counted on that row (blackboard.record_failure), and a row cleared here began again at try 1
    if actor != 'router' and (q := store.get_dispatch(tid)) and not q.get('Turn'): store.clear_dispatch(tid)
    # the chat is work too: a general task started from the Tasks tab gets its Timeline row
    # here, stamped at the moment the session opened (ownwork.ensure is a no-op when a message
    # already speaks for the task, which is every task that arrived from outside)
    from . import ownwork
    ownwork.ensure(store, tid, session.started, 'the assistant started here', actor)
    if task.get('Status') == 'open': store.update_task(tid, {'Status': 'in_progress'}, actor)
    # ...not for a CLI whose last test said it isn't signed in: the pane opened a page, then the chat failed, and it looked as if the AI
    # had started too (2026-10-25). Its first message launches it, once it runs.
    from . import agents as hub_agents
    signed_out = session.pick.startswith('cli:') and hub_agents.cli_tests(store).get(session.pick[4:]) is False
    # ...nor with no address to open (the owner, 2026-11-04: "no browser should open if we don't have a URL"): only on the page the task's
    # browser was last on - after a restart the agent's ask ("sign in on the page beside us") still points somewhere real. Else the agent's
    # first navigate launches it (browserview.on_demand)
    from . import browserview
    last = browserview.last_page(tid) if session.browser_wanted and page_needs_owner(store, tid) else ''
    if last and not signed_out and not session.pick.startswith('connector:'):   # an API card can't drive it
        threading.Thread(target=browserview.start, args=(session.sid, last), daemon=True).start()
    return session
