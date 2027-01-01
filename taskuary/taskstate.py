"""ONE STATE PER TASK, for the Tasks list and the Board (T1-T9, the owner, 2026-09-25: "everything should be the task
list and the board just follows whatever is going on there").

The list said "on you" for a task waiting to start, a session you saved and an agent that stopped; the Board put all
three - and a task Taskuary closed on - in one "Queued" column, and its "Waiting on you" held an asking agent, a
drafted reply and a task waiting on somebody else. Each page decided from its own facts in the browser. This decides
once, on the server, with the rail's rules (funnel.left_by_facts, general_not_started, finish_evidence) and the rail's
words (lanes.json), and both pages draw what it says.

The keys are lanes.json's own: a lane where the rail has one (blocked, working, approve, queued, saved, stopped,
yours), `held` for a new sender's task nothing starts on until the owner trusts them, `theirs` for a task waiting on
somebody else, and for a closed task `agentdone` (the agent finished it) or `closed` (you did) - `agentdone` as well for an
open task whose last run said it finished (workerstate.ended).

And ONE RECORD under it (TaskState, the spine audit 2026-11-09): what is true of a task's agent - the facts, read once - and the
rules over them, which the rail, All, the page's story and this key had each written out for themselves.
"""
import contextlib, json, time, weakref

from loguru import logger

from . import funnel, workerstate
from . import card
from .processing_unread import OWNER_ACTORS, finish_evidence

# the Board's columns, left to right: what each holds (T2, T3)
BOARD = (('queued', ('queued', 'held', 'start_failed', 'retrying')), ('working', ('working',)), ('blocked', ('blocked',)),
         ('left', ('saved', 'stopped')), ('agentdone', ('agentdone', 'approve', 'chat_done', 'owed', 'unsendable', 'closed')))
# ...an agent's task he closed himself (Mark done, All read, Next) is finished work of today too (the owner, 2026-12-03: "i thought it's supposed
# to keep everything from today in finished" - twelve agent tasks closed by his press were on no column); the Board keeps agent work only


def _general_waiting(store, t) -> bool:
    """A regular-agent task triage handed on and nothing started (A10): read only for an open general task, the one
    kind the rule can hold."""
    if str(t.get('Kind') or '') != 'general' or t.get('Status') not in ('open', 'in_progress'): return False
    from .general import ASSISTANT_TYPE, USER_TYPE
    talked = any(c.get('ActorType') in (USER_TYPE, ASSISTANT_TYPE) for c in store.list_comments(t['TaskId'], internal=True) or [])
    return funnel.general_not_started(t, talked, store.list_routes(t['TaskId']) or [])


def his_press(store, tid) -> dict | None:
    """THE CARD THAT WAITS FOR HIS PRESS ON TASK `tid`, FOR ITS STATE: the review of the card row its chat draws (card.waiting_row). The one exception:
    a reply owed that holds no words is no card and has no row, by his rule (conversation.unwritten) - the task's own fact (`owed`), read here only."""
    from .conversation import unwritten
    return card.waiting_row(store, tid) or (r if tid and (r := store.pending_review(int(tid))) and unwritten(r) else None)


def chat_moved_on(store, tid: int) -> dict:
    """THE CHAT AGENT IS DONE FOR NOW (the owner, 2026-11-06: one cycle - agent working, agent waiting on you, and after you Send "agent done"
    until you type again): the owner answered the agent's newest turn - its reply sent from here, or their own answer on the thread - and
    nothing is pending. The rail (funnel.from_agents), the task's state and the page's chip all read this, so they cannot disagree."""
    if his_press(store, tid): return {}
    from .general import ASSISTANT_TYPE
    last = (store._one('SELECT MAX(CreatedAt) AS at FROM comment WHERE TaskId=? AND ActorType=?', (tid, ASSISTANT_TYPE)) or {}).get('at') or ''
    return w if (w := went(store, tid)) and w['at'] >= str(last).replace('T', ' ')[:19] else {}     # ...what went (went), truthy


def went(store, tid: int) -> dict:
    """WHAT OF HIS LAST WENT FROM THE TASK, AND WHETHER IT ANSWERED ANYBODY (walk 35: a new email to six customers read "Your reply went" on the
    rail): {at, reply} - a card's sent receipt, a reply where it answers a mail; his own outgoing message (sent from here, or typed outside),
    a reply where it is on a thread something came in on. {} where nothing went. Read from the records, the same two reads as ever."""
    sent = store.sent_reply(task_id=tid)
    own = store._one("SELECT m.SentAt, EXISTS(SELECT 1 FROM message i WHERE i.TaskId=m.TaskId AND i.ConversationId=m.ConversationId AND "
                     "i.Status NOT IN ('context','history') AND IFNULL(i.Direction,'in')<>'out') AS re FROM message m "
                     "WHERE (m.Status='context' OR IFNULL(m.Direction,'')='out') AND m.TaskId=? ORDER BY m.SentAt DESC LIMIT 1", (tid,))
    at = lambda v: str(v or '').replace('T', ' ')[:19]
    a, b = at((sent or {}).get('DecidedAt') or (sent or {}).get('CreatedAt')), at((own or {}).get('SentAt'))
    if not (a or b): return {}
    return {'at': a, 'reply': bool(sent.get('MessageId') or sent.get('AnswersMid'))} if a >= b else {'at': b, 'reply': bool(own['re'])}


def open_question(store, tid: int) -> dict | None:
    """THE AGENT'S OPEN QUESTION, AS SAVED WITH THE TASK (the owner, 2026-11-07: an idled-out agent's question vanished from the chip, the rail
    and the Assistant though nobody answered it): its run's own recorded ask, open until the owner speaks - whether its process is alive or
    not. None when none is open.
    ...READ OFF THE TASK'S WHOLE RECORD, NEVER ITS NEWEST RUN'S ALONE (the review, 2026-12-10, "agent done" over a question): asked on a run
    that then idled out, and mail woke a new one - a new run, and not him speaking - whose own events held no question: it was gone, and the
    task read done. A question in the agent's words (workerstate.in_words) stands across runs; a step on a page is its own run's."""
    reqs = {r['request_id']: r for r in map(workerstate._public_request, workerstate.task_requests(store, tid))}        # ...one carried to a new run, once
    return workerstate.shown_ask([r for r in reqs.values() if workerstate.own_question(r)])


def asking(store, task: dict, session=None) -> dict | None:
    """WHAT THE AGENT ASKS THE OWNER, as every chat draws it - the general payload and the coding one alike (the audit, 2026-11-10: a coding agent's
    question over ACP was recorded and drawn nowhere): its live run's open request, else - an agent at rest, idled out or after a restart -
    its saved question, `resting`: typing answers it as the next turn. A step handed over on a page that has closed since says so (browsergate)."""
    from . import acpcoding, browsergate, general
    tid = task['TaskId']
    # ...`line`: his answer is his next line, drawn as one (workerstate.takes_line)
    shown = lambda q: browsergate.shown_ask(q and {**q, 'line': workerstate.takes_line(store, tid, q['target'])}, (store, tid))
    # ...a chat's live run that asks nothing of its own leaves the question its task still holds standing (open_question); a pane's screen is its own
    if (s := session or workerstate._live(tid)) and ((q := workerstate.asking_of(store, s)) or not general.handles(task)): return shown(q)
    rests =general.handles(task) or acpcoding.idled(tid, store)
    # ...a task he closed asks nothing (walk 5, 2026-11-22: "Answer the agent's question..." stood in the box of a task he had marked done) - his
    # typing reopens it, as a new line
    if task.get('Status') in ('done', 'dropped'): return None
    return shown({**q, 'resting': True}) if rests and (q := open_question(store, tid)) else None


def browser_acts(store, tid: int) -> list:
    "The held browser/shell acts of task `tid` waiting on his press."
    from . import proposals
    return [r for r in store._rows("SELECT * FROM review WHERE TaskId=? AND Kind='action' AND Status='pending' ORDER BY ReviewId", (tid,))
            if proposals._action(r) in proposals.HELD_ACTS and proposals._action(r) != 'page_step']


def _chat_resting(store, t: dict, last) -> str | None:
    """An open chat task with no live agent: 'blocked' while its question is open, 'agentdone' once it has answered, else None. A coding task whose
    session closed for being idle rests the same way: read by its assignee alone, finished work turned into "waiting to start" half an hour on.
    `last`: its newest worker event, read when asked (TaskState.last)."""
    from .general import handles, is_dock
    if is_dock(t) or t.get('Status') not in ('open', 'in_progress'): return None
    if not handles(t) and (last() or {}).get('Kind') != 'idled': return None
    if open_question(store, t['TaskId']): return 'blocked'
    if his_press(store, t['TaskId']): return 'approve'          # an email it set up waits for your Send, never "agent done"
    return turn_outcome(store, t['TaskId'])


# WHERE A TASK STANDS, SAID ONCE (the owner, 2026-11-24 - walks 11-16): the rail's lane, the header's chip, the phone, the day's brief, the
# Advisor, the Assistant's facts, triage's open work and Send and close each put "who moves next" together from their own mix of status, title,
# cards, questions, check-backs and sent mail, and drifted - "agent done" over a sent question, a brief repeating a title, a live button over a
# question answered. Each reads this now. ONE status, "waiting for input": his - a card waiting for his press or the agent's question to him,
# nothing else (the owner, 2026-11-25: a turn's `on_you` steps with nothing asked read "waiting for your input", walk 21) - or somebody else's (a sent mail or question awaiting their answer). Their answer or a check-back come due moves it back to the agent.
def standing(store, tid, key: str = None) -> dict:
    """{waits_on: 'you'|'them'|'agent'|None, who, what: [...], since, next, closed, them, check} for task `tid` - `who` the person it waits on
    ('them'), `what` what is awaited (the cards, the question, the mail), `since` from when, `next` the check-back's time or None; `them` every
    answer awaited from others, `check` the check-back {at, what}, whoever's move it is now, and `ask` the agent's own question to him while
    it stands. `key`: the task's state already read
    (TaskState.base), else it is read here. ONE READ OF A PAGE ASKS IT ONCE (cardqueue.fresh): the rail, the header, Send and close and the
    rulebook each ask it of the same task within one read (tests/test_big_task_opens_fast)."""
    from . import cardqueue
    return cardqueue.fresh(store, ('standing', int(tid), key), lambda: _standing(store, tid, key))
def _standing(store, tid, key: str = None) -> dict:
    from datetime import datetime
    from . import checkback, waiton, watch
    t = store.get_task(int(tid)) or {}
    out = {'waits_on': None, 'who': '', 'what': [], 'since': None, 'next': None, 'closed': not t or t.get('Status') in ('done', 'dropped'),
           'them': [], 'check': None, 'rids': [], 'watch': '', 'left': [], 'checking': False}
    if out['closed']: return out
    out['watch'] = watch.line(store, t)          # ...what a watch on it waits for, whoever's move it is now
    cb, w = checkback.of_task(t), waiton.on_them(store, t)
    out.update(next=cb['at'] if cb else None, them=w, check=cb)
    key = key or TaskState(store, tid=int(tid)).base
    if key == 'working' or retrying(store, tid): return {**out, 'waits_on': 'agent'}
    say = {card.ANSWER: "the agent's question: {}", card.ON_PAGE: 'a step on the page: {}', card.PERMIT: 'a permission in its terminal: {}', card.LAND: '{} question'}
    # ...a failed card that offers Try again is his too (walk 28: never "agent done" over it); WHETHER one of the line waits is its chat's card row
    cards = card.waiting(store, tid)
    his = card.his(store, tid, cards); mine = [c for c in his if c['state'] != card.CHECK]
    # ...each card with the buttons it draws where it has no Send (card.presses): a Copy-only draft read "ready for your Send" in the brief
    what = [say.get(c['kind'], '{}').format(c['what']) + (f' ({card.press_words(c)})' if c['kind'] == card.SEND and 'approve' not in c['presses'] else '')
            for c in mine if c['what']]
    if mine: return {**out, 'waits_on': 'you', 'what': what, 'since': min((str(c['at']) for c in mine if c.get('at')), default=None),
                     'rids': [r for c in mine for r in c['rids'] if isinstance(r, int)], 'trust': bool(mine) and mine[0]['kind'] == card.TRUST,
                     'ask': next((c['what'] for c in mine if c['kind'] == card.ANSWER), '')}
    # A decision may have left the action with the agent or awaiting a receipt check.
    if active := [c for c in cards if c['state'] in ('handed', 'pressed')]:
        return {**out, 'waits_on': 'agent', 'what': [c['what'] for c in active]}
    if his: return {**out, 'waits_on': 'you', 'what': [card.NOT_CONFIRMED], 'rids': [r for c in his for r in c['rids']]}
    if cb and str(cb['at']) <= f'{datetime.now():%Y-%m-%d %H:%M:%S}': return {**out, 'waits_on': 'agent', 'what': [f"its check-back: {cb['what']}"], 'since': cb['at'], 'checking': True}
    # ...their line came in and its agent has not read it to a turn's end: the agent's move, the wait still standing (waiton.settle)
    if (a := next((x for x in w if x['answered']), None)):
        return {**out, 'waits_on': 'agent', 'what': [f"{a['who']}'s reply to read"], 'since': a['answered'].get('CreatedAt')}
    # ...WORK SAVED AS UNFINISHED IS NEVER DONE (locked rule 6; the owner, 2026-12-26: "Sometimes it feels like it drops me" - two of nine open, no card,
    # nothing running, "agent done"): his, unless all that is left waits on GitHub's checks. A check-back its agent set is its own way on
    from . import batch
    if not cb and key != 'queued' and (left := batch.left(store, t)):
        if his := [x['what'] for x in left if x['on'] == 'you']: return {**out, 'waits_on': 'you', 'what': his, 'left': [x['what'] for x in left]}
        if not w: return {**out, 'waits_on': 'them', 'who': 'GitHub', 'what': [x['what'] for x in left], 'left': [x['what'] for x in left]}
    if w: return {**out, 'waits_on': 'them', 'who': w[0]['who'], 'what': [x['what'] for x in w], 'since': w[0]['since']}
    return out


TODOS = 'it has to-dos open'
def unfinished(store, tid) -> str:
    """WHAT KEEPS TASK `tid` FROM BEING OVER, in a few words, '' where nothing on record does: whose move it is (standing), else any state but one at rest, else
    what no state shows - a start in line, words of his not read yet, a to-do, a draft. The one answer to whether a task may be closed with nobody pressing Mark done."""
    from . import concierge, general, ingest, lanes, remind, workflows
    st, now = standing(store, tid), TaskState(store, tid=int(tid), queued=store.get_dispatch(int(tid)))
    if st['closed']: return ''
    if workflows.cfg_of(workflows.source_of(store, now.t)).get('keep_open') is True: return 'its routine keeps it open for you'
    if st['waits_on'] or st['them']: return said(st)
    if st['check'] or st['watch']: return st['watch'] or f"it checks back {remind.when(st['next'])}"
    if (k := now.key) not in ('yours', 'answered', 'agentdone'): return lanes.word(k)
    if owed(now.t, k): return lanes.word('owed')
    if concierge._queued(store, tid): return 'its agent has yet to start'
    if general.waiting_lines(store, int(tid), shown=True) or store.waiting_notes(int(tid)): return 'its agent has yet to read what waits for it'
    if store._one("SELECT ReviewId FROM review WHERE TaskId=? AND Status IN ('pending','held')", (int(tid),)): return 'a draft is on it'
    return TODOS if ingest.open_todos(store, tid) else ''


def said(st: dict) -> str:
    """Where it stands in one line, for a reader that reads words (the brief, the Advisor, the Assistant, triage): "waiting for Erin's input:
    an answer from Erin Blake (since 11-24 10:02) · checks back Fri 9 AM"."""
    from . import remind, waiton
    if st['closed']: return 'closed - no input awaited from anyone'       # ...its questions and waits let go with the close
    head = waiton.word(st['waits_on'], st['who']) or ('with its agent' if st['waits_on'] == 'agent' else
                                                      st.get('watch') or 'no input awaited from anyone')
    what = '; '.join(' '.join(str(x).split())[:120] for x in st['what'][:3])
    # ...and an answer awaited from somebody else while his comes first, so their reply is known for the one it answers (triage's same_as)
    also = '' if st['waits_on'] == 'them' else ''.join(f" · also {waiton.word('them', x['who'])}: {x['what']}" for x in st['them'][:2])
    return head + (f': {what}' if what else '') + (f" (since {str(st['since'])[5:16]})" if st['since'] else '') + also + \
        (f" · checks back {remind.when(st['next'])}" if st['next'] else '')


def _held(k: str, st: dict) -> str:
    """The state key as where it stands says it: never "agent done" while anybody's input is awaited (walks 14-16: "agent done" right after
    the send that asked Erin something, and over the agent's own question to him)."""
    # ...one he stopped himself, or that failed, still says so over what it left: that is why it is open
    if st.get('left') and k == 'stopped': return k
    if st['waits_on'] == 'you' and k in ('agentdone', 'theirs', 'stopped'): return 'held' if st.get('trust') else 'blocked'     # ...a stranger's Trust is no agent's ask
    if st['waits_on'] == 'them' and k in ('agentdone', 'yours', 'answered'): return 'theirs'
    if st['waits_on'] == 'you' and k == 'answered': return 'yours'
    # ...and never while the next move is its agent's - their answer to read, a check-back come due - and nothing runs it (walk 18: "agent
    # done" over Erin's reply that reached no agent): waiting to start, the task's line saying why
    if st['waits_on'] == 'agent' and k in ('agentdone', 'theirs', 'yours', 'answered'): return 'queued'
    return k


def turn_outcome(store, tid: int) -> str | None:
    """HOW THE LAST TURN ENDED, off the stored turn - one reading for a chat at rest and one whose session is still up: 'agentdone' only for a
    turn that did the work (the Neon walk, 2026-11-19: a green "agent done" and "Finished at 11:53 PM" over a turn that failed, and over one
    that refused and left him "Enable local shell access"). A failed turn is 'stopped', its reason on it. Its card or its question to him
    is read before it (standing). None: it never answered.
    READ OFF THE TURN'S OWN ROW, every road alike (design rule 2: a reader never infers a state from absence): a coding turn files no answer,
    and its failed row read "agent finished" with its Try again under it. Only a task whose turns predate the row reads its last answer."""
    from .general import ASSISTANT_TYPE, failed_line
    from .turnend import LIVE_SQL
    # ...one at work says nothing yet, and a start that never happened (turnend.unstart: its row over, empty) is no turn that ended
    if (t := store._one("SELECT State FROM chatlog c WHERE TaskId=? AND Kind='turn' AND Parent IS NULL AND NOT " + LIVE_SQL + " AND NOT (State='done' AND "
                        "json_extract(Body, '$.answer') IS NULL AND COALESCE(json_extract(Body, '$.text'), '')='' AND NOT EXISTS "
                        "(SELECT 1 FROM chatlog k WHERE k.Parent=c.Id)) ORDER BY Id DESC LIMIT 1", (int(tid),))): return 'agentdone' if t['State'] == 'done' else 'stopped'
    last = store._one('SELECT CommentId, Body FROM comment WHERE TaskId=? AND ActorType=? ORDER BY CommentId DESC LIMIT 1', (int(tid), ASSISTANT_TYPE))
    if not last: return None
    return 'stopped' if failed_line(last['Body'])[1] else 'agentdone'


def _press(store, tid) -> str:
    """A card of his waits: `approve` - or `held` where a stranger's words started the task, the one fact the chat draws its cards by
    (chatlog._serve, origin.keeps_him). Read off the hold tag instead, a reply drafted on an unknown number's line read "waiting for your
    input" over a chat that drew no card."""
    from . import origin
    return 'held' if origin.keeps_him(store, tid) else 'approve'


class cached_property:
    """functools.cached_property WITHOUT ITS LOCK - as Python 3.12 made it. Before 3.12 it held one RLock per property for every instance
    while it computed (the real-click walk on 3.10, 2026-12-11): Next held the store's write lock and waited on `key` for its rail rows while
    the page's task read sat inside another task's `key` waiting on the store - the server hung for good. A record is one reading on one
    thread (TaskState): two threads computing the same fact compute it twice, never wait on each other."""
    def __init__(self, f): self.f, self.__doc__ = f, f.__doc__
    def __set_name__(self, owner, name): self.name = name
    def __get__(self, obj, cls=None):
        if obj is None: return self
        v = obj.__dict__[self.name] = self.f(obj)
        return v


class TaskState:
    """ONE RECORD OF A TASK'S AGENT WORK (the spine audit, 2026-11-09). "Did its agent start, leave, finish or fail" was worked out by a
    dozen functions - funnel.idle_state, agent_story, agent_left, session_saved, news_since_agent, run_failed, `state` below, the rail's
    card - each reading the tags, the runs, the transcript and the worker's events for itself, in its own order: one rail row read its
    task four times to say one lane, and a rule mended in one reader stayed wrong in the next. The FACTS are read here, once each and
    only when a rule asks for them; the RULES are written here once, and the old names read them off the record.

    `t` is the task's row when the caller holds it - the list's, carrying its latest ReviewStatus and RunStatus - else it is read when
    first asked for; `session` is its live session row and `queued` its dispatch-queue row, which only `key` reads. A record is one
    reading: build it, read it, drop it - a rail build makes one per row and hands it down (processing_unread.card_for)."""
    def __init__(self, store, t=None, session=None, queued=None, tid=None):
        from .general import waits_room
        # ...A TURN OWED BEHIND ITS OWN AGENT'S TURN IS NO QUEUED START (the review, 2026-12-10: after a mail and a restart the header read
        # "waiting to start" with no card): the task reads by its other facts, and the drain runs the row
        self.store,self.session,self.queued,self.tid = store,session,queued if waits_room(queued) else None,tid or (t or {}).get('TaskId')
        if t is not None: self.t = t

    # ── the facts ──
    @cached_property
    def t(self): return self.store.get_task(self.tid) or {}
    @cached_property
    def tags(self): return [x.strip() for x in str(self.t.get('Tags') or '').split(',')]
    @cached_property
    def transcript(self): return self.store.last_transcript(self.tid) or {}
    @cached_property
    def events(self): return self.store.worker_events(self.tid) or []
    @cached_property
    def runs(self): return self.store.list_runs(self.tid) or []
    @cached_property
    def inbound(self): return self.store.last_inbound_on_task(self.tid) or {}
    @property
    def saved(self) -> bool:
        """The owner ended the agent's session and its result is written (Stop and save): `session saved`, never
        "left without finishing" (A1, 2026-09-25). A new session clears it (terminal.open_session)."""
        from . import terminal
        return terminal.SAVED in self.tags
    @property
    def held(self) -> bool:
        "A new sender's words hold it (ingest.HOLD_TAG, lifted by Trust): nothing starts on it until the owner says so."
        from .ingest import HOLD_TAG
        return HOLD_TAG in self.tags
    @property
    def interrupted(self) -> bool:
        "Taskuary itself closed on top of a live worker (terminal.release_task, PW-262): nothing restarts by itself."
        from . import terminal
        return terminal.INTERRUPTED in self.tags
    def last(self, kinds=None, skip=()):
        "Its newest worker event of `kinds`, none of `skip` - off the events when a rule has read them already, else the one indexed row."
        return workerstate.newest(self.store, self.tid, self.__dict__.get('events'), kinds, skip)
    @cached_property
    def end(self):
        """How its last run ENDED, by its own word (workerstate.ended) - read off the events when a rule has them in hand already. A SESSION THAT
        ENDED AND SAID NOTHING OF HOW, ITS RECORD KEPT, FINISHED (the owner, 2026-12-09, of "stopped - did not say it finished": "we should
        never ever have that"): nothing live, no failure and no stop on record - a chat's own rest is read by its turns (_chat_resting), and
        one that idled out waits as it did live."""
        from .general import handles
        return workerstate.ended(self.store, self.tid, evs=self.__dict__.get('events')) or (
            'finished' if self.transcript and str(self.t.get('Assignee') or '').startswith('agent:') and not handles(self.t) and workerstate._live(self.tid) is None
            and (self.last() or {}).get('Kind') != 'idled' else None)
    @cached_property
    def finished(self) -> bool: return self.end == 'finished' or funnel.session_finished(self.store, self.tid, self.events)
    @cached_property
    def failed(self): return funnel.run_failed(self.store, self.tid, st=self)
    # ...and ITS LIVE SESSION, read as the page reads it (info) when the caller holds none: the rail and the story read a coding agent parked over
    # a reply waiting as "stopped - ran on this and left without finishing it", where its page and a chat read approve (the audit, 2026-11-10)
    @cached_property
    def live(self) -> dict | None:
        if self.session is not None: return self.session
        from . import terminal
        s = terminal.session_for(self.tid)
        if s is None or not s.alive: return None
        try: return s.info(details=False)
        except TypeError: pass                       # ...a session that predates `details` (the demo's replays) is read as the list reads it
        except Exception: return None
        try: return terminal._info(s, 0, False)
        except Exception: return None

    # ── the rules ──
    @cached_property
    def news(self) -> dict | None:
        """The message somebody sent AFTER the agent's last session ended - what an open task is about now - or None.

        An agent finished, the task closed, and days later the sender wrote again: the task reopened, correctly, and then
        opened on the old session's "You ended the session - its report is written" as if that were the news (the owner,
        2026-10-12: "it has to be clear what is going on ... it was reopened since x happened so reopen coding session")."""
        from . import terminal
        if not self.t or self.t.get('Status') in ('done', 'dropped') or getattr(terminal.session_for(self.tid), 'alive', False): return None
        ended = max(str(self.transcript.get('CreatedAt') or ''), str(self.events[-1].get('CreatedAt') or '') if self.events else '')
        if not ended: return None                     # no agent ever ran: nothing for news to come after
        return self.inbound if str(self.inbound.get('SentAt') or '') > ended else None

    @cached_property
    def left(self) -> str:
        """'saved' | 'stopped' when an agent HAD this and is gone, else '': the interrupted tag, a session the owner saved, a run that
        stopped (funnel.left_by_facts - what All can read of it), or the run's own last word that it failed or was stopped
        (workerstate.ended - the reading `key` takes, G7). A FACT, NEVER A READING OF AN UNFINISHED JOB (the owner, 2026-12-09: "we should
        never ever have that"): a session that ended without saying it finished is a session that ended - its task reads done.
        The lane word for that is `stopped`, never `queued`: a restart killed the agent's session on TQ-0616, the task list said
        interrupted / needs you, and the rail said "handed to an agent, not started yet" (2026-09-17). Never over news: what is open
        then is the message, not the session that went before it."""
        if self.news or self.live: return ''
        return funnel.left_by_facts(self.t.get('Tags'), self.runs) or ('stopped' if self.end in workerstate.TERMINAL else '')

    @cached_property
    def idle(self) -> dict:
        "Why nothing is running on it, in the owner's words: {'kind', 'line', 'row'} (funnel.idle_state, which words this record)."
        return funnel.idle_state(self.store, self.tid, self)

    @cached_property
    def key(self) -> str:
        "Its state key, for the Tasks list, the Board, the page and the stage (stages.facts) - `base` as where it stands says it (standing)."
        k = _held(self.base, standing(self.store, self.tid, self.base)) if self.base in ('agentdone', 'theirs', 'yours', 'answered', 'stopped') else self.base
        # ...A WATCHED TASK WITH NOTHING OWED IS WATCHED, never "on you" (the owner, 2026-11-25): somebody else handles it (watch.py) - a card,
        # the agent's question or anybody's answer awaited still reads as it does
        from . import watch
        return 'watching' if k in ('yours', 'held') and watch.watching(self.t) else k

    @cached_property
    def base(self) -> str:
        """Its state key from the agent's facts, before where it stands has its say (key).
        ...and where it still reads less than `left` does, it reads what it always read - the owner's to settle, not this record's
        (the spine audit, 2026-11-09): only the LATEST run's status where the rail takes any run that stopped, a bare transcript only
        under an `agent:` assignee and whether or not its session finished, and no word about mail that came after the agent."""
        store, t, session, tid = self.store, self.t, self.live, self.tid
        live = bool(session and session.get('alive', True))
        # a live session is the fact happening now - a done task continued is work in progress again (T8). A session that
        # PREDATES the close is a terminal nobody shut, not the task picked back up (the Board's old rule, kept).
        if live and t.get('Status') == 'done' and t.get('ClosedAt') and str(session.get('started') or '') < str(t['ClosedAt']): live = False
        # ...and HIS PRESS ON A BULK CARD at work is the task at work (bulkcard.at_work, 2026-11-17): its rows wait until each is done, and the
        # chip read "agent waiting on you" over the run doing them
        from . import bulkcard
        if t.get('Status') in ('open', 'in_progress') and bulkcard.at_work(store, tid): return 'working'
        # ...and A COMMAND HIS PRESS STARTED, STILL RUNNING (serve.running; his live task, 2026-12-08: an hour-long job read "waiting for your
        # input"): the task is at work on it - a card of his that waits outranks it, as it outranks any work
        if t.get('Status') in ('open', 'in_progress') and ran_on(tid) and not owes_him(store, tid): return 'working'
        if live:
            # ...WHAT HOLDS IT ON HIM IS HIS MOVE, whatever the turn is still doing (general.needs_him: a step on a page, waiting for his input;
            # a card its call waits at, his press) - in ANY state the task is not closed in (the visual check, 2026-12-01: his press on a turn's
            # first card sent a mail that asked Paula something, the task went `waiting` on her, and the DELETE card the same turn raised next read
            # "agent working" on the header and "waiting for their input" on the rail for its whole wait)
            from .general import needs_him
            if t.get('Status') not in ('done', 'dropped') and (n := needs_him(store, tid)): return 'approve' if n.get('ask') == 'approve' else 'blocked'
            # ...AND ANY CARD OF HIS THAT WAITS OUTRANKS WORK STILL RUNNING BESIDE IT (the owner's task 1536, 2026-12-02: a held push waited for his
            # press while the agent's other steps ran on, and the rail read "An agent is working on this", no hand): an agent parked over a reply
            # it drafted is the reply waiting too (email walk 2026-10-29) - its own question to him still comes first
            parked = (session.get('state') or 'parked') == 'parked' and not session.get('request')
            if not session.get('request') and session.get('state') != 'asking' and his_press(store, tid): return _press(store, tid)
            if working(store, tid, session): return 'working'
            # ...A CHAT SESSION THAT NEVER BEGAN A TURN IS NO AGENT AT REST (recorded on the real CLI, 2026-11-13: a start was refused - its
            # sender not trusted yet - after the session had opened; the session stayed, parked, and the task read "agent done" with Mark
            # done lit over a chat that held only the sender's message and the Trust action): the task reads as it does with no session
            if not (parked and never_ran(store, t, session)):
                # ...AND ONE HE STOPPED IS STOPPED, never "waiting on you" (the walk, 2026-11-22: the chat said "You stopped the agent", the chip
                # and the rail's hand said it waited on him - nothing did)
                if parked and not session.get('request') and last_word(store, tid, session.get('sid')) in ('stopped', 'failed'): return 'stopped'
                # ...and an agent whose turn asked nothing is done for now, never waiting on you (the owner, 2026-11-07) - as it reads once idled out
                # ...nor is a wall it hit (a rate limit): nothing he could answer lifts it (waitroom.state), and card.waiting names nothing of his
                if session.get('state') == 'stalled': return 'stopped'
                if not done_for_now(store, t, session): return 'blocked'
                return turn_outcome(store, tid) or 'agentdone'
        st = t.get('Status')
        if st == 'dropped': return 'dropped'
        # ...and a start in flight for his line is at work from the press, whichever agent comes up (turnend.starting - one mark for every kind): a
        # coding task read "yours" while its adapter came up, a chat "working" (the audit, 2026-11-10)
        # ...AND A CARD OF HIS THAT WAITS OUTRANKS ONE NOT HANDED OVER, as it outranks a turn at work (CI, 2026-12-11: his line's start still in
        # flight as the app restarted over a waiting card - the header read "agent working" over the card the chat drew lit). An input handed to
        # its agent is the agent's move whatever waits (contract 6)
        from .general import starting
        from .turnend import handing
        if starting(self.store, tid) and st in ('open', 'in_progress') and (handing(store, tid) or not owes_him(store, tid)): return 'working'
        # ...and A ROUTINE RUNNING ITS STEPS is at work with no agent at all (workflows.at_work; the walk, 2026-11-17: it read "not started yet")
        from . import workflows
        if workflows.at_work(tid) and st in ('open', 'in_progress'): return 'working'
        if st == 'done':
            if str(t.get('UpdatedBy') or '') in OWNER_ACTORS: return 'closed'        # yours: no need to read its notes
            return 'agentdone' if finish_evidence(store, tid) else 'closed'
        if t.get('RunStatus') == 'running': return 'working'
        # A NEW SENDER'S TASK IS HELD, never "waiting to start" (2026-11-17): nothing starts on it until the owner trusts the sender, and the
        # chip, the list and the Board read the word the phone said alone (lanes.json `held`) - off the tag ingest leaves, which Trust lifts.
        # ...and before a card on it where a stranger STARTED it: its one move is Trust (the judge's browser round, 2026-11-19) - one who only
        # joined a known person's task never takes Send off the reply that waits (the ruling, 2026-11-19)
        if his_press(store, tid): return _press(store, tid)
        if self.held: return 'held'
        # still waiting to start, a failed start included - the row carries the error and the page offers Start now / Cancel (T10)
        if self.queued: return 'queued'
        left = funnel.left_by_facts(t.get('Tags'), [{'Status': t.get('RunStatus')}] if t.get('RunStatus') else [])
        # ...and HOW ITS LAST RUN ENDED, in the run's own word (workerstate.ended) - the reading the rail takes too: a run that failed
        # or was stopped read "on you", and one that finished read "waiting to start", while the worker said what happened (G7)
        end = None if left else self.end
        if end == 'finished': return 'approve' if his_press(store, tid) else (turn_outcome(store, tid) or 'agentdone')     # a post or an act left for your press
        if end: left = 'stopped'
        if left: return left
        # A CHAT AGENT NOT RUNNING - idled out, or the server restarted - reads as it did live (the owner, 2026-11-07): its open question still
        # waits on you, and a turn that asked nothing is done for now. Read off the task's saved record, never the in-memory IDLED
        if (chat := _chat_resting(store, t, self.last)): return chat
        if str(t.get('Assignee') or '').startswith('agent:') or _general_waiting(store, t): return 'queued'
        if st == 'waiting': return 'theirs'
        # ...AND A TASK NO AGENT WORKS WHOSE ONE ASK HE ANSWERED IS ANSWERED, never "on you" (walk 25, 2026-11-26: Accept pressed on an invite,
        # the calendar told, and the header read "on you" over "asked 3 minutes ago"): his own answer is the newest word on it - the one fact
        # the row's lit move reads too (rulebook.answered). They write again, and it is his again
        from . import rulebook
        return 'answered' if self.inbound and rulebook.answered(store, {'tid': tid}, self.inbound) else 'yours'


def never_ran(store, t: dict, session: dict) -> bool:
    "A chat agent's live session with no word of its own - no event of a turn, no answer on the task: opened, and never set to work."
    from . import workerstate as ws
    from .general import ASSISTANT_TYPE, handles
    if not handles(t) or (session.get('mode') or 'assistant') != 'assistant': return False
    if any(e['Kind'] not in ws.NOTES for e in ws.events(store, t['TaskId'], session.get('sid'))): return False
    return not store._one('SELECT 1 AS x FROM comment WHERE TaskId=? AND ActorType=? LIMIT 1', (t['TaskId'], ASSISTANT_TYPE))


def last_word(store, tid: int, sid) -> str | None:
    "The session's last worker event that is not a note: 'turn_end', 'stopped', 'failed', 'input_needed'..."
    from . import workerstate as ws
    return next((e['Kind'] for e in reversed(ws.events(store, tid, sid)) if e['Kind'] not in ws.NOTES), None)


def done_for_now(store, t: dict, session: dict) -> bool:
    """A live agent whose turn ENDED with nothing asked and nothing left for a press: "agent done", Mark done lit, the task still open under
    Tasks (the owner, 2026-11-10). A chat agent always read so; a coding agent that had pushed and said "Nothing is left to do on this
    task" read "agent waiting on you" with no button lit (agent walk 2). Any other agent's reads it once a turn of this session has ended -
    a pane just opened has done nothing yet, and one with work still in the background is not over - and no landing question of its waits."""
    if (session.get('state') or 'parked') != 'parked' or session.get('request') or session.get('held'): return False
    tid = t['TaskId']
    if his_press(store, tid): return False
    # ...nor over any other card of his that waits - a landing question among them - as where it stands reads it (walk 36: the rail said "agent
    # done - type to carry on" beside the header's "waiting for your input" over the push it asked about). A stranger's Trust is no agent's ask
    if (st := standing(store, tid, 'agentdone'))['waits_on'] == 'you' and not st.get('trust'): return False
    from . import landing
    from .general import handles
    last = last_word(store, tid, session.get('sid'))
    # ...a chat agent in its own chat, unless its last turn was STOPPED (the audit, 2026-11-10: Remind me pressed mid-turn lit Mark done over the
    # turn it had just stopped, in the beat before its session rested); one of its kind in a pane (a routine's run) is read by its turns, as a
    # coding agent is
    # ...and never one that has not run a turn at all (never_ran, 2026-11-17: a held task's session, its first turn refused, read "agent done -
    # type to carry on" on the rail over a chat no agent had worked)
    if handles(t) and (session.get('mode') or 'assistant') == 'assistant': return last not in ('stopped', 'failed') and not never_ran(store, t, session)
    return last == 'turn_end' and not landing.asked(store, tid)


def task_state(store, t: dict = None, session=None, queued=None, tid=None) -> TaskState:
    "THE record for a task: by its row `t` when the caller holds one, else by `tid` - every reader of a task's agent state starts here."
    return TaskState(store, t, session, queued, tid)


def state(store, t: dict, session=None, queued=None) -> str:
    """This task's state key. `session` is its live session row, `queued` its dispatch-queue row."""
    return TaskState(store, t, session, queued).key


# THE TASK'S STATUS AND ITS WORDS, SAID ONCE (the roads audit, 2026-11-19 #9): the header's pill, the rail's row, the phone and the bell each
# put "agent working / waiting on you / done" together from their own facts - the phone said "finished" where the pill said "agent done", and
# "handed over, not started" where it said "waiting to start". The key is `state`'s; the words are lanes.json's (lanes.word / hint / mark),
# with the three readings the page laid over them: a chat task's waiting move is its agent's (chat_ready, chat_done - the owner, 2026-11-05
# and 11-06), a reply owed that nothing has written yet (owed - 2026-10-27), and a start that failed (start_failed - 2026-11-06).
CHAT_READY, CHAT_DONE = ('blocked', 'approve'), ('agentdone', 'wrapup', 'chat_done')
def retrying(store, tid) -> bool:
    """Is a turn Taskuary tries again by itself queued on this task (general.queue_retry)? Then it is the app's move, never his: every surface
    reads "trying again" - the header did while the rail read "Failed" and "waiting on you" (the walk, 2026-11-22)."""
    from .general import SETUP_TURN, at_work
    q = store.get_dispatch(int(tid)) if tid and hasattr(store, 'get_dispatch') else None
    return bool(q and q.get('Turn') == SETUP_TURN and q.get('State') == 'retrying' and not at_work(store, int(tid)))


RUNNING = 'running a command'
def ran_on(tid) -> dict | None:
    "The command his press started for task `tid` that still runs (serve.running) - None where none does, or where it cannot be read."
    from . import serve
    try: return serve.running(tid) if tid else None
    except Exception as e: logger.debug(f'taskstate: the runs of task {tid} were not read - {e}'); return None


def owes_him(store, tid) -> bool:
    """DOES TASK `tid` WAIT ON HIM NOW - a card of his that waits for his press on any road (card.waiting: a held shell or ACP permission card
    among them), a call held at one, the agent's ask or his step on a page (general.needs_him)? Then it is his move, whatever runs beside it."""
    from . import cardrow, pagestep
    return cardrow.waiting(store, int(tid)) is not None or bool(pagestep.front(store, tid))


def working(store, tid, session: dict = None) -> bool:
    """IS SOMETHING ACTUALLY RUNNING FOR TASK `tid` NOW - the one answer the header, the rail, the chat, the phone, the Advisor and the close
    read (State.working; general.working is read here only). A start in flight is; nothing is while a card waits on him (owes_him - the owner's
    task 1536, 2026-12-02: "agent working" over a held push, steps running beside it).
    `session`: its live session's info where the caller holds it - its own `waiting` is the session's word, read as general.working reads it."""
    from . import turnend
    # ...an input handed to its agent is at work (contract 6), as is any other start in flight - and a card of his outranks every one of them
    # (rule 6): the hand-over of a turn that already put its card up read "working" over the card, on a slow runner (2026-12-14)
    return (turnend.handing(store, int(tid)) or at_work(store, tid, session)) and not owes_him(store, tid)
def at_work(store, tid, session: dict = None) -> bool:
    """Is a turn of its agent running, a card of his waiting on it or not - the chat's turn at work, held at his card (chatlog._serve); what runs
    for the task is `working`, which no card waiting on him is."""
    from . import general
    if general.starting(store, int(tid)): return True
    if session is None: return general.working(store, int(tid))
    # ...a session row that does not say whether it waits is waiting once quiet long enough (terminal.IDLE_WAITING), as the rail reads it
    from .terminal import IDLE_WAITING
    waits = session.get('waiting') if session.get('waiting') is not None else (session.get('idle') or 0) >= IDLE_WAITING
    return bool(session.get('alive', True)) and not waits or general.line_pending(store, int(tid))


def status(store, t: dict, session=None, queued=None, key: str = None, said_: bool = False) -> dict:
    """{key, word, hint, mark, spins, working, on_you, column, state, said} for task `t` - what every surface draws and says as its status, sent as
    `State` on every task and rail row: `working` something runs for it now, `on_you` it is his move, `column` its Board column, `state` its key before its words (state), `said` where
    it stands in one line. `key`: the
    state already read for this very reading (state), else it is read here. `said` is read only where a surface shows it (said_): it reads
    the task's whole story, ~40 ms a row."""
    from . import lanes
    # ...its dispatch row read here where the caller holds none: the rail said "waiting to start" where the header said "couldn't start"
    if queued is None and t.get('TaskId') and hasattr(store, 'get_dispatch'): queued = store.get_dispatch(int(t['TaskId']))
    k = key or state(store, t, session, queued)
    out = _status(store, t, k, queued)
    return {**out, 'working': out['key'] == 'working', 'on_you': lanes.key_on_you(out['key']), 'column': column(out['key']), 'state': k,
            'said': said(standing(store, t['TaskId'], k)) if said_ and t.get('TaskId') else ''}


# ONE STATUS PER TASK, ONE OBJECT FOR EVERY SURFACE (the code judge, round 3: the list, the task's read, its chat and the rail each read it
# apart, and the page arbitrated between them by when each was read): every surface asks status_of / statuses, which keep the status read
# until a write touches its task (store.rail_touched_tasks over the dirty rows, any process's) or what no table holds moves (_moment). Each
# carries `rev`, the store's write mark it was read at - the page draws the one with the highest, never weighs anything else.
_KEPT = weakref.WeakKeyDictionary()      # store -> {'mark': dirty-row top, 'by': {tid: (its moment, when, its status)}}


def _touched(store, low, high):
    "The tasks a write in (low, high] can have moved - None where that cannot be told."
    try: return store.rail_touched_tasks(low, high)
    except Exception as e: logger.debug(f'taskstate: what the writes touched was not read - {e}'); return None


def _kept(store):
    "The statuses read before that no write since can have moved, each for funnel.PILE_EVERY at most - and the write mark now."
    top = funnel._rail_top(store)
    if top is None or not callable(getattr(store, 'rail_touched_tasks', None)): return {}, None
    was = _KEPT.setdefault(store, {'mark': top, 'by': {}})
    if top != was['mark']:
        if (gone := _touched(store, was['mark'], top)) is None: was['by'] = {}
        else:
            for tid in gone: was['by'].pop(int(tid), None)
        was['mark'] = top
    old = time.time() - funnel.PILE_EVERY
    for tid in [k for k, v in was['by'].items() if v[1] < old]: was['by'].pop(tid, None)
    return was['by'], top


def _session(tid: int):
    "Its live session's info as TaskState.live reads it, None with none."
    return TaskState(None, tid=tid).live


def _moment(store, tid: int, live) -> str:
    "What no table holds and its status reads: its live session as the rail reads it (funnel._attention), a start in flight, a routine at work, a call held at a card."
    from . import general, serve, workflows
    return json.dumps([funnel._attention(live) if live else None, general.starting(store, tid), workflows.at_work(tid), serve.moment(tid)],
                      sort_keys=True, default=str)


def statuses(store, tasks, observed=None, queued: dict = None) -> dict:
    """{tid: status} of `tasks` (ids, or the rows the caller holds), each the one object every surface draws (status), read once until its
    task moves. `observed`: the live sessions where the caller holds them (funnel.observe), else each is read here; `queued`: the dispatch
    rows by task where held."""
    from .readonce import once
    kept, top = _kept(store)
    moved = {top: ()}
    out, rows = {}, {int(x['TaskId'] if isinstance(x, dict) else x): x if isinstance(x, dict) else None for x in tasks}
    # ...ONE READ OF WHAT EVERY TASK ASKS THE SAME (readonce): the rail's states asked the never-places, the open places and every checkout again
    # for each task with a held read on it (readgate.opened) - 11,600 resolves on a rail of 1,500 (his live app, 2026-12-10)
    with (store.held_settings() if hasattr(store, 'held_settings') else contextlib.nullcontext()), once():
        for tid, t in rows.items():
            live = next((o for o in observed if o.get('taskId') == tid), None) if observed is not None else _session(tid)
            sig = _moment(store, tid, live)
            if (got := kept.get(tid)) and got[0] == sig: out[tid] = got[2] and dict(got[2]); continue
            t = t or store.get_task(tid)
            # ...stamped with the mark AFTER its read: a read that files what it derived (origin._of_task) is a write, and the mark before it is stale
            try: st = {**status(store, t, live, queued.get(tid) if queued is not None else None), 'rev': funnel._rail_top(store) or 0,
                       'open': t.get('Status') not in ('done', 'dropped')} if t else None
            except Exception as e: logger.debug(f'taskstate: the status of task {tid} was not read - {e}'); out[tid] = None; continue
            # ...kept unless a write another reader has counted since the mark it was read at touched its task: that one may have been missed by it.
            # Any write at all counted against every one, so with agents at work the rail's two readings of ~260 states each began again (2026-12-31)
            if top is not None and (mark := (_KEPT.get(store) or {}).get('mark')) is not None:
                if mark not in moved: moved[mark] = _touched(store, top, mark)
                if moved[mark] is not None and tid not in moved[mark]:
                    by = _KEPT[store]['by']; by[tid] = (sig, time.time(), st)
                    if _KEPT[store]['mark'] != mark: by.pop(tid, None)          # ...counted in this very beat
            out[tid] = st and dict(st)
    return out


def status_of(store, tid) -> dict | None:
    "The status of task `tid` (statuses) - the list's, the task read's, its chat's, the rail's and the phone's one object."
    return statuses(store, [tid]).get(int(tid))


def now(store, tid) -> dict:
    """TASK `tid` AS IT STANDS NOW, AS DATA, for a reader told of a task it is not on (search_tasks, search.outcomes) - the walk, 2026-12-10: a
    reply sent days before was told him as "waiting for approval", its agent's old words read as its state. `state`: the one status every
    surface draws (status_of); `working`: its agent at work; `waiting`: each card that waits on him, with its words, and `went`: the last that
    went, with what came of it (cardqueue.cards - the records); `went_at`: when anything of his last went from it (went)."""
    from . import cardqueue
    st, cs = status_of(store, tid) or {}, cardqueue.cards(store, tid)
    says = lambda c: c['what'] + (f" - {c['result']}" if c.get('result') else '')
    return {k: v for k, v in (('state', st.get('word')), ('working', st.get('working')),
                              ('waiting', [says(c) for c in cs if c['state'] in ('pending', 'queued', 'failed')]),
                              ('in_progress', [says(c) for c in cs if c['state'] in ('handed', 'pressed')]),
                              ('unconfirmed', [says(c) for c in cs if c['state'] == 'unconfirmed']),
                              ('went', next((says(c) for c in reversed(cs) if c['state'] == 'done'), '')), ('went_at', went(store, tid).get('at'))) if v}


def _status(store, t: dict, k: str, queued) -> dict:
    from . import lanes, waiton
    from .general import handles, is_dock
    words = lambda x: {'key': x, 'word': lanes.word(x), 'hint': lanes.hint(x), 'mark': lanes.MARK.get(x, '')}
    if k == 'queued' and str((queued or {}).get('State') or (queued or {}).get('state') or '') == 'failed': return {**words('start_failed'), 'spins': False}
    # ...AND A TURN TASKUARY TRIES AGAIN BY ITSELF IS ITS OWN, NEVER HIS (the judge's look, 2026-11-20: "agent waiting on you" over a turn the queue
    # was about to try again): while the try is queued (general.queue_retry) the task reads trying again
    if k not in ('working', 'approve') and retrying(store, t['TaskId']): return {**words('retrying'), 'spins': False}
    # ...A REPLY OWED THAT NOBODY IS WRITING is the task's own fact (triage's mark, ingest.REPLY_TAG), on a task still his: never a card
    # with no words filed to say so (the walk, 2026-12-10: it stood beside the agent's own card, "reply owed" over a reply ready to send)
    if owed(t, k): return {**words('owed'), 'spins': False}
    w = his_press(store, t['TaskId']) if k == 'approve' else None
    if w and w.get('Kind') in ('draft', 'draft_reply') and not str(w.get('FinalText') or w.get('DraftText') or '').strip(): return {**words('owed'), 'spins': False}
    # ...and it is the FRONT card that waits (cardqueue): a held step or an act at the front waits on him, never "ready to send" over a reply
    # held behind it (the judge's look, 2026-11-19)
    if w and w.get('Kind') == 'action': k = 'blocked'
    # ...and a draft the card cannot send (its Connect, capabilities.can_send_draft) is no "ready to send": the page's chip reads the same
    from . import capabilities
    if w and w.get('Kind') != 'action' and not capabilities.can_send_draft(store, w['ReviewId']): return {**words('unsendable'), 'spins': False}
    out = {**words(k), 'spins': k == 'working'}
    # ...a task whose command his press started still runs says so - never a model at work it is not; its hint, the rail row's line, is the
    # run's one line (serve.said: how far, how long), never its command (his live rail read a path cut at its front)
    if k == 'working' and (run := ran_on(t['TaskId'])):
        from . import serve
        return {**out, 'word': RUNNING, 'hint': serve.said(run), 'run': run['run']}
    # ...and another model taking its step says so while it works (aiusage.pace): the hover, the rail's row and the chat's working line
    if k == 'working':
        from .aiusage import pace
        if (slow := pace(store, t['TaskId'])): out = {**out, 'hint': slow, 'slow': slow}
    # ...and whose input it waits for, by name (standing): "waiting for Erin's input"
    if k == 'theirs': out['word'] = waiton.word('them', standing(store, t['TaskId'], k)['who'])
    # ...and what a watch waits for, in its one line (watch.line): the chip's hover says it, as the rail's row does
    if k == 'watching': out['hint'] = standing(store, t['TaskId'], k)['watch'] or out['hint']
    if handles(t) and not is_dock(t):
        if k in CHAT_READY: out = {**out, 'word': lanes.word('chat_ready'), 'hint': lanes.hint('chat_ready'), 'mark': lanes.MARK.get('chat_ready', '')}
        elif k in CHAT_DONE:
            from . import debate
            # ...on a task two agents share, an answer the other has not reviewed says so: never as one they agreed on
            out = {**words('chat_done'), 'spins': False, **(debate.not_agreed(store, t if 'AgentPair' in t else store.get_task(t['TaskId'])) if t.get('Status') != 'done' else {})}
    # ...A TURN THAT ENDED IS ALL THAT IS KNOWN OF AN OPEN TASK'S AGENT (the owner, 2026-12-27): "agent finished" is said of a task it closed
    elif k == 'agentdone' and t.get('Status') != 'done': out.update(word=lanes.word('chat_done'), hint=lanes.hint('chat_done'))
    return {**out, **_check_words(store, t, k)}


def _check_words(store, t: dict, k: str) -> dict:
    """THE TIME ITS AGENT COMES BACK IS ITS STATUS (the owner, 2026-12-28: "this should be saying checking back if there is a proposed check back
    time" - his row read "waiting to start" between the hour it named and its start): {word, hint} while nothing nearer waits, else {}."""
    from . import checkback, remind
    if k not in (*CHAT_DONE, 'queued') or t.get('Status') == 'done' or not (cb := checkback.of_task(t)): return {}
    st = standing(store, t['TaskId'], k)
    if st['checking']: return {'word': 'checking back', 'hint': cb['what']}
    return {'word': f"checks back {remind.when(cb['at'])}", 'hint': cb['what']} if k != 'queued' and st['waits_on'] is None else {}


def owed(t: dict, key: str) -> bool:
    "A reply is owed on task `t` (ingest.REPLY_TAG) and it is his - no agent on it, no card, nothing sent: `key` its state."
    from .ingest import REPLY_TAG
    return key == 'yours' and REPLY_TAG in [x.strip() for x in str((t or {}).get('Tags') or '').split(',')]


def column(key: str) -> str | None:
    """The Board column a state sits in, or None - a task that is yours, or waiting on them, is not agent work."""
    return next((c for c, keys in BOARD if key in keys), None)


def closed_why(store, t: dict, comments=None) -> str | None:
    """WHO CLOSED IT AND WHY, in one line, for a task its agent closed (the owner, 2026-10-21: "when an agent closes a task and
    no close out is needed, I have no idea what the agent did and why it closed"). The agent's own done sentence, else the
    first line of its report. None for an open task, one the owner closed, or one its upstream item ended (`ended` says that)."""
    if not t or t.get('Status') != 'done': return None
    # ...A ROUTINE'S RUN CLOSED BY THE ROUTINE (flow.execute; the visual audit, 2026-11-13): it read "✓ Mark done just now", a press the owner
    # never made, over nothing of what ran - its last line says that. A draft step's email waits on this same task now (flow._draft,
    # 2026-11-17), so a run closed by the routine has no draft waiting elsewhere to name
    if str(t.get('UpdatedBy') or '') == 'workflow':
        said = [str(c.get('Body') or '') for c in (comments if comments is not None else store.list_comments(t['TaskId'], internal=True) or [])
                if c.get('Actor') == 'workflow']
        if said: return f'Closed by the routine: {said[-1]}'[:400]
    ev = finish_evidence(store, t['TaskId'])
    if not ev or str(ev.get('who') or '').startswith('Its '): return None
    from .wrapup import is_report, report_body
    rep = next((report_body(c.get('Body')) for c in reversed(comments if comments is not None else store.list_comments(t['TaskId'], internal=True) or [])
                if is_report(c.get('Body'))), '')
    said = ' '.join(str(ev.get('summary') or '').split()) or next((ln.strip() for ln in rep.splitlines() if ln.strip()), '')
    return f'Closed by the agent: {said[:300]}' if said else 'Closed by the agent - it said it was finished.'
