"""How a coding task ENDS. The work itself happens in a live session you watch (terminal.py);
this closes the loop: the transcript becomes the report, the reply the sender gets is the agent's
(written in the run, or asked of it at the end), and the task waits on you to send it.
"""
import json, re, threading, time
from loguru import logger
from . import aiusage, card as cards
from . import shipped

FIELDS = ('determination', 'actions', 'summary')


TRANSCRIPT_SYSTEM = shipped.prompt('wrapup-transcript')
# HOW THE RUN ENDED IS THE AGENT'S TO SAY (the owner's rule: "no second voice drafts, judges or edits for it"): an agent that ran
# `taskuary --done` said it finished the work here - `--no-reply` when nobody should hear back - and the report's model is never asked
# to second-guess that. This clause is put only for a run that ended WITHOUT the agent saying: the owner's Stop, a killed or crashed CLI,
# an old one with no --done - the one place the transcript is all there is.
OUTCOME_ASK = shipped.prompt('wrapup-outcome')


@aiusage.named('summary.report')
def report_from_transcript(store, task_id: int, transcript: str, agent: str = '', final_message: str = '', said: bool = False) -> dict:
    """The report, written from what is already on screen. The agent is never asked for prose:
    by the time you click Done you are done talking to it, and a transcript cannot argue. No AI
    configured (or a bad answer) files the agent's own last word, or says plainly that there is no summary - never the screen
    itself: "Summary: ● Bash(cd ...; gh pr view ..." was filed as a report (TQ-1112 shape, 2026-10-16). The record does not
    disappear for it - the transcript is kept with the session (terminal's transcript row).
    `said`: the agent ended the run itself (`taskuary --done`) - its outcome is its own, and the model writes only the report's prose."""
    from .llm import build_llm
    blank = dict.fromkeys(FIELDS, '')
    if not (transcript or '').strip(): return blank | {'summary': '(the session ended with nothing on screen)'}
    try:
        llm = build_llm(store, job='summary')
        if not llm: raise RuntimeError('no AI connector is set up to write the report')
        out = llm(TRANSCRIPT_SYSTEM + ('' if said else OUTCOME_ASK), f"Task: {(store.get_task(task_id) or {}).get('Title') or ''}\n\n"
                                                                      f'Transcript:\n{transcript}', max_tokens=900)
        j = json.loads(re.sub(r'^```(json)?|```$', '', (out or '').strip(), flags=re.M))
        rep = blank | {k: str(j.get(k) or '') for k in FIELDS}
        if not any(rep.values()): raise ValueError('empty report')
        # a flag, not prose: resolution_text never renders it, finish() reads it (moves). Absent or unrecognised is the work done here.
        # Work that lives in another repository is not done here: that ending ASKS to move it (asks_to_move), never closes
        if not said and j.get('outcome') == ELSEWHERE: rep |= {'outcome': ELSEWHERE, 'elsewhere': ' '.join(str(j.get('elsewhere') or '').split())[:120]}
        return rep
    except Exception as e:
        logger.warning(f'transcript report failed for task {task_id}: {e}')
        last = ' '.join(str(final_message or '').split())
        return blank | {'summary': last[:1200] if last else
                        f'No summary could be written ({str(e)[:120]}) - the session transcript is kept with the task.'}


# The note a finished session files (its old 'CODER REPORT' marker is healed at start, store.py)
REPORT = 'AGENT REPORT'
REPORTS = (REPORT,)
def is_report(body) -> bool: return str(body or '').startswith(REPORT)
def report_body(body) -> str: return str(body or '').removeprefix(REPORT).strip()

PAUSE_MARKER = 'HANDOVER NOTE'
PAUSE_SYSTEM = shipped.prompt('wrapup-pause')


@aiusage.named('summary.pause')
def pause_note(store, task_id: int, transcript: str) -> str:
    """What a paused session knew, in the words the next session needs. A pty has no resumable
    id (no --resume for a TUI), so the note IS the continuity - it gets typed into the next
    session by terminal.seed_text. No AI, or a bad answer, keeps the transcript tail instead."""
    from .llm import build_llm
    if not (transcript or '').strip(): return 'Nothing on screen - the session was paused before it did anything.'
    try:
        llm = build_llm(store, job='summary')
        if not llm: raise RuntimeError('no AI connector is set up to write the note')
        out = llm(PAUSE_SYSTEM, f"Task: {(store.get_task(task_id) or {}).get('Title') or ''}\n\n"
                                f'Transcript:\n{transcript}', max_tokens=900)
        j = json.loads(re.sub(r'^```(json)?|```$', '', (out or '').strip(), flags=re.M))
        note = '\n'.join(f'{k.capitalize()}: {j[k]}' for k in ('found', 'did', 'next') if str(j.get(k) or '').strip())
        if not note: raise ValueError('empty note')
        return note
    except Exception as e:
        logger.warning(f'pause note failed for task {task_id}: {e}')
        return f'(no AI note - the last of the session, verbatim)\n{transcript[-2000:]}'


def resolution_text(rep: dict) -> str:
    return '\n'.join(f'{k.capitalize()}: {rep[k]}' for k in ('determination', 'actions', 'summary') if rep.get(k))


def from_owner(store, m: dict, own: set = None) -> bool:
    """Did the owner write this row - mail from one of their own addresses (ingest.own_addresses), his ask from the New box (outbox.is_ask,
    2026-11-17), or the task's own row New files for his words (ownwork.is_own - the walk, 2026-11-22: missing here, "remember this" asked in
    New was refused as "the owner has said nothing in this chat")? Nobody else is behind it. THE ONE ANSWER to "are these his own words"."""
    from .ingest import own_addresses
    from .outbox import is_ask
    from .ownwork import is_own
    return is_ask(m) or is_own(m) or str((m or {}).get('FromEmail') or '').strip().lower() in (own if own is not None else own_addresses(store)) - {''}


def told(store, task_id: int, rows: list) -> list:
    """`rows` less the messages the task's agent has not been told of yet (its ledger, conversation.hear) - all of them where the ledger holds
    no mail of the task, or none of them was told. A REPLY ANSWERS WHAT ITS AGENT WAS TOLD (walk 6, H7 / CLI F9: a reply written for Gail's
    email was bound to her chat line that reached the agent seven seconds later - a chat card that could not carry its files - and another
    for Gail went "To Paula", the newest row): by the message, and so by its channel, never by the newest row."""
    led = {r['Ref'] for r in store._rows("SELECT Ref FROM heard WHERE TaskId=? AND Kind='mail'", (int(task_id),))}
    return [m for m in rows if str(m['MessageId']) in led] or rows if led else rows


def reply_target(store, task_id: int, heard: bool = False):
    """Which message a reply answers: the last one that came IN - `heard`: the last its agent was told of (told). Our own sent mail rides in
    the chain as 'context', and answering that would mail ourselves; a chat app's mail copy of a
    chat line rides as 'skipped', and answering that mails its no-reply address. And the last one SOMEBODY sent: a report
    joined onto the task (the End of day checkup) became the newest row, so the session's reply to the colleague who had
    written again went to "nobody" and was filed as a result (2026-10-13). Only a task with nobody behind any row gets one."""
    # ...and never the owner's own mail: a self-forward ("sign me up?") drafted "Hi Alex" back to the owner (the email walk, 2026-10-29)
    # ...and a person before a machine: a code host's notice on the thread is nobody to answer while someone on it is (reads_replies)
    # ...the owner's addresses read once, not once a row: a task of 1,500 chat lines asked the store 4,600 times (the row's Reply asks it now)
    from .ingest import own_addresses
    me = own_addresses(store)
    rows = [m for m in reversed(store.list_messages(task_id)) if m.get('Status') not in ('context', 'skipped') and not from_owner(store, m, me)]
    if heard: rows = told(store, task_id, rows)
    own = next((m['MessageId'] for m in rows if reads_replies(m)), None)
    # ...and a promise task answers the owner's own mail it was made from: whom they promised is who waits (store.promised_in). Only
    # where nobody on the task's own rows is: a line that came in on it since is the newer ask
    return own or (store.promised_in(store.get_task(task_id)) or {}).get('MessageId') or (rows[0]['MessageId'] if rows else None)


# THE OWNER'S OWN ASK HAS NOBODY TO REPLY TO (the owner, 2026-11-06: "What is this? doesn't make any sense" - an agent saved a reply on a task
# they made themselves, and narrated the refusal to them). Said in its first prompt, and the reply tools are not offered on it
OWN_ASK = "This task is the owner's own ask - nobody else wrote in, so there is nobody to reply to."
# AN AUTOMATED SENDER IS NOBODY TO REPLY TO EITHER (the owner, 2026-11-10: "it's replying to a no reply email ... github emails are not supposed
# to be respodned to"): a finished run on a code host's failure notice set its write-up up as a reply to the notifier, Send and all
NOTICE = 'This task came from an automated notice - nobody reads a reply to it.'
def reads_replies(m: dict) -> bool:
    "Is somebody behind this message who reads a reply: it came on a channel someone writes on, from a person, not a machine (categories.automated)."
    from .categories import automated
    return not no_one_behind((m or {}).get('Channel')) and not automated(m or {})
def reads_reply_row(store, m: dict, own: set = None) -> bool:
    "Somebody other than the owner reads a reply to this row: a person on a channel someone writes on (reads_replies), never the owner's own mail."
    return bool(m) and reads_replies(m) and not from_owner(store, m, own)
# THE BUTTONS ARE THE ITEM'S ACTIONS (the owner, 2026-11-10: "reply by itself makes no sense on github ... fix this globally"): Reply stands
# only where somebody reads one - the one fact the row's buttons (concierge.cannot), the cards (funnel's `replies`) and the doors all ask
def replies_on(store, item: dict) -> bool:
    "Does anybody read a reply on this item: its task's reply target is somebody (no_correspondent), else its own message is (reads_reply_row)."
    it = item or {}
    if it.get('tid'): return not no_correspondent(store, int(it['tid']))
    return bool(it.get('mid')) and reads_reply_row(store, store.get_message(int(it['mid'])) or {})
def no_correspondent(store, task_id: int) -> bool:
    "Nobody but the owner, or a machine, is behind the task: a reply would have no one to read it (the reply tools are not offered on it)."
    from .categories import automated
    mid = reply_target(store, task_id); m = (store.get_message(mid) or {}) if mid else {}
    return not mid or automated(m) or (not store.held_review(task_id) and no_one_behind(m.get('Channel')))
def nobody_line(store, task_id: int) -> str:
    "What the agent is told where nobody reads a reply: the notice's line where a machine sent it, else the owner's own ask's."
    from .categories import automated
    mid = reply_target(store, task_id)
    return NOTICE if mid and automated(store.get_message(mid) or {}) else OWN_ASK


def answers_for(store, task_id: int, mid: int, to: str = '') -> int | None:
    """The mail that holds the ask a reply to `mid` answers: the newest of triage's asks that is on the task, in `mid`'s conversation, no newer than
    `mid` - and, with `to`, written by the person `mid` is from. None when triage read no ask there: the reply then answers `mid` as it always did."""
    conv, mine = (store.get_message(mid) or {}).get('ConversationId'), {m['MessageId'] for m in store.list_messages(task_id)}
    asks = [a.get('mid') for a in (store.task_thread(task_id) or {}).get('asks') or [] if isinstance(a, dict)]
    ok = [i for i in asks if isinstance(i, int) and i in mine and i <= mid and (store.get_message(i) or {}).get('ConversationId') == conv
          and (not str(to or '').strip() or _person(store, i) == _person(store, mid))]
    return max(ok, default=None)


# WHO A REPLY IS TO IS THE AGENT'S TO SAY (2026-11-02): a task that had joined a second person's thread took the session's follow-up
# question to its first requester and filed it as a reply to the second person's "Perfect!" - reply_target answers the NEWEST mail,
# whoever wrote it. `taskuary --reply --to <name or address>` names the person, and the reply answers that person's newest message.
def _people(store, task_id: int, heard: bool = False) -> list:
    """Everyone who wrote in on this task, newest first, ONE ROW A PERSON whatever shapes they wrote in (people.keys: a name off a chat
    line and an address off a mail are one person): (address, name, their newest message, every key they are known by, all their
    messages newest first). `heard`: their newest message is the newest its agent was told of (told)."""
    from .people import keys
    rows = [m for m in reversed(store.list_messages(task_id)) if not (m.get('Status') in ('context', 'skipped') or str(m.get('Direction') or 'in') == 'out'
                                                                      or from_owner(store, m) or not reads_replies(m))]
    ok = {m['MessageId'] for m in told(store, task_id, rows)} if heard else set()
    out = []
    for m in rows:
        if not (k := keys(store, m.get('FromName'), m.get('FromEmail'))): continue
        r = next((r for r in out if r['k'] & k), None)
        if r is None: r = {'a': '', 'n': '', 'k': set(), 'ms': []}; out.append(r)
        r['k'] |= k; r['ms'].append(m); r['n'] = r['n'] or str(m.get('FromName') or '').strip()
        if '@' not in r['a']: r['a'] = str(m.get('FromEmail') or r['a'] or m.get('FromName') or '').strip().lower()
    return [(r['a'], r['n'], _newest(r['ms'], ok), r['k'], r['ms']) for r in out]
def _newest(ms: list, ok: set) -> dict: return next((m for m in ms if m['MessageId'] in ok), ms[0])


def _person(store, mid) -> str:
    """Who wrote a message, as one key - their address, else the one their name finds (people.keys: a chat line's name and a mail's address are
    one person - the walk, 2026-12-10: the reply owed her chat line and the agent's reply to her mail stood as two cards), else their name."""
    from .people import keys
    m = (store.get_message(mid) if mid else None) or {}
    a = str(m.get('FromEmail') or m.get('FromName') or '').strip().lower()
    return a if '@' in a else next((k for k in sorted(keys(store, m.get('FromName'))) if '@' in k), a)


def people_named(store, task_id: int) -> list:
    "The task's people as an agent would name them back: 'Name <address>'."
    return [f'{n} <{a}>' if n and '@' in a else n or a for a, n, *_ in _people(store, task_id)]


def addressee(store, task_id: int, to: str):
    """The message a reply to `to` answers - that person's newest on the task - as (message, None), or (None, why) when nobody on it
    is that person, or the words fit more than one. An address names one sender; a name matches every word of it in theirs."""
    from .people import keys
    to = str(to or '').strip()
    want = keys(store, to)
    rows = _people(store, task_id, heard=True)
    # ...THE PERSON BY ANY SHAPE OF THEM (people.keys), else every word of a name in theirs
    hits = [r for r in rows if want & r[3]]
    if not hits and '@' not in to:
        words = re.findall(r'\w+', to.lower())
        hits = [r for r in rows if words and set(words) <= set(re.findall(r'\w+', f'{r[1]} {r[0].split("@")[0]}'.lower()))]
    # ...ONE PERSON ON TWO CHANNELS IS ASKED WHICH, by the address AND channel each came on (the night run, 2026-11-09: asked to answer on
    # WhatsApp, the agent could only find the email's address) - unless `to` named the address: then their newest from it
    ways = {(str(m.get('FromEmail') or r[0]).lower(), m.get('Channel') or ''): r for r in hits for m in r[4]}
    if len(hits) == 1:
        named = [m for m in hits[0][4] if str(m.get('FromEmail') or '').lower() in want]
        if named: return _newest(named, {m['MessageId'] for m in told(store, task_id, named)}), None
        if len(ways) == 1: return hits[0][2], None
    names = ', '.join(people_named(store, task_id)) or 'nobody'
    return None, (f'"{to}" fits more than one sender on this task ({", ".join(f"{r[1] or a} - {a} on {ch}" for (a, ch), r in ways.items())}) - '
                  'give the one to answer as `to`' if hits
                  else f'nobody called "{to}" wrote on this task - the people on it: {names}. To write to someone else, use --draft with --to')


# A REPLY TO SEVERAL PEOPLE ANSWERS THE NEWEST OF THEM (walk 28, A1: `to` [Erin, Gail, Ray] was read as one line, matched Erin, and "Thanks, Ray"
# went To Erin alone, answering her first mail): the one whose newest message on the task is the newest is who it answers, the rest are copied
def newest_of(store, task_id: int, tos: list) -> tuple:
    "(the one of `tos` the reply answers - whose message is the newest on the task, the others' addresses to copy) - (None, why) for one nobody is."
    at = {m['MessageId']: i for i, m in enumerate(store.list_messages(task_id))}
    hits = []
    for x in tos:
        m, why = addressee(store, task_id, x)
        if not m and '@' not in str(x): return None, why
        hits.append((x, m))
    on = [h for h in hits if h[1]]
    if not on: return tos[0], [str(x) for x in tos[1:]]
    first = max(on, key=lambda h: at.get(h[1]['MessageId'], -1))
    return first[0], [str(m.get('FromEmail') or x) if m else str(x) for x, m in hits if (x, m) is not first]


def by_email(store, rid: int, actor: str = 'owner') -> dict:
    """THE SAME CARD, BY EMAIL (HIPAA walk 6, H7: a reply to Gail stood on her chat line, which cannot carry its three files, and "Reply by
    email with the file" opened another feature that threw the words, the files and the person away): a reply waiting on a chat line is
    bound instead to the newest email its person sent on the task - its words and files kept, its envelope that mail's. {'ok': False, 'why'}
    with the way on where they sent none."""
    from .outbound import reply_envelope
    from .people import keys
    rv = store.get_review(int(rid)) or {}
    if rv.get('Status') not in ('pending', 'held') or rv.get('Kind') not in ('draft_reply', 'draft'):
        return {'ok': False, 'why': 'Only a reply that still waits can go by email instead.'}
    m = store.get_message(rv.get('AnswersMid') or rv.get('MessageId')) or {}
    who = keys(store, m.get('FromName'), m.get('FromEmail'))
    row = next((r for r in _people(store, int(rv['TaskId']), heard=True) if who & r[3]), None) if who and rv.get('TaskId') else None
    mail = next((x for x in (row[4] if row else []) if str(x.get('Channel') or '').lower() == 'email'), None)
    if not mail: return {'ok': False, 'why': f"{m.get('FromName') or 'They'} sent no email on this task to answer - ask its agent to email them the file."}
    try: d = json.loads(rv.get('Deliver') or '{}') or {}
    except (TypeError, ValueError): d = {}
    keep = {k: v for k, v in (d if isinstance(d, dict) else {}).items() if k in ('attachments', 'mailbox')}
    store.review_answers(int(rid), mail['MessageId'])
    store.set_review_deliver(int(rid), json.dumps({**(reply_envelope(store, mail) or {}), **keep}))
    store.audit('review', int(rid), 'by_email', actor, detail={'from': m.get('MessageId'), 'to': mail['MessageId']})
    return {'ok': True, 'review_id': int(rid), 'message_id': mail['MessageId']}


# ── the agent's own words ───────────────────────────────────────────────────────────────
# The agent that did the work often writes the better answer: it knows what it found, and a second
# model redrafting from its transcript loses the nuance (the owner, 2026-09-23: "sometimes the agent
# that did the work is better for response than another ai generating it based off of transcript").
# It used to have no way to hand that answer over - it asked "should I draft the reply?", wrote it
# on its own screen, and the task's reply stayed empty until the responder wrote a different one.
# Now it says so: `taskuary --reply` (a shell) or a [[TASKUARY-REPLY]] block (the general chat), the
# text becomes the task's pending reply as written, and the end of the run keeps it.
AGENT_DRAFT = 'agent:'

def agent_drafted(rv) -> bool:
    return bool(rv) and str(rv.get('DraftBy') or '').startswith(AGENT_DRAFT) and bool(str(rv.get('DraftText') or '').strip())


# AN EARLIER SESSION'S DRAFT IS NOT THE REPLY (the owner, 2026-11-03: "when you continue on general agent it shows the prior reply on bottom
# that the agent generated. Don't show that reply if it was based off another general session not the latest one"). A draft keeps the sid of
# the session that wrote it (DraftSid); a newer session's own draft takes its place (agent_reply) - closed as superseded, never written over,
# so it reads under Close out's "Not sent" and Earlier rounds and comes back with Bring it back. The owner's own hand on it (an edit, a
# readdress, a file) makes it theirs: OWNER_SID.
# ...AND UNTIL THEN IT STANDS, WITH ITS SEND (the owner, 2026-11-11: "reply cards should survive untouched"): a new session used to hold it out of
# sight from its start and close it at its end - after a restart, or a line typed to an agent that had idled out, the card he was about to
# send lost its Send while the agent said it still waited for it. A waiting reply goes only as it goes while the app is up: a newer draft,
# the agent's withdrawal, his own answer outside.
OWNER_SID = 'owner'
STALE_HOLD = "held - an earlier agent session drafted it; the newer session's reply takes its place"      # what a build before that wrote: let go at start-up (terminal.recover_after_restart)
SUPERSEDED = "superseded - an earlier agent session's draft; a newer session took over"
_OWNER_HANDS = ('edit_draft', 'envelope', 'attached', 'detached', 'release', 'reopen')

# HIS HAND ON A WAITING CARD MAKES IT HIS, ALL OF IT (red team round 6: the agent's same words saved again with another To, Cc, subject or
# file landed on the card he had typed into, and his press sent his words there). An agent's save that would change who it goes to, what
# it is about, where it leaves from or what rides with it is another letter: a card of its own, his kept as he left it (agent_reply, slots.draft)
def his_hand(store, rv) -> bool:
    "Has the owner put his own hand to this waiting card - words or a field typed into it, a readdress, a file?"
    from .store import his_edit
    if not rv: return False
    q = "SELECT 1 FROM audit WHERE EntityType='review' AND EntityId=? AND Actor=? AND Action IN ('envelope','attached','detached') LIMIT 1"
    return bool(his_edit(rv)) or rv.get('DraftSid') == OWNER_SID or bool(store._one(q, (rv['ReviewId'], OWNER_SID)))
def repoints(rv, env: dict = None, files=None) -> bool:
    "Would a save with envelope `env` (None: it names none) and `files` [(name, bytes, ...)] change what card `rv` draws beside its words?"
    import hashlib
    from .proposals import unlike_drawn
    try: old = json.loads((rv or {}).get('Deliver') or '{}') or {}
    except (TypeError, ValueError): old = {}
    have = {f.get('sha256') for f in old.get('attachments') or []}
    return bool(env is not None and unlike_drawn(old, {k: env.get(k) for k in ('to', 'cc', 'subject', 'mailbox') if k in env})) or \
        any(hashlib.sha256(f[1]).hexdigest() not in have for f in files or [])


def stale_draft(store, rv, sid=None) -> bool:
    """Is this pending/held draft an agent session's other than `sid` (None: any session - a new one is about to start)?
    A draft from before sids were kept is the owner's if their hand is on it in the audit."""
    if not agent_drafted(rv) or rv.get('Kind') in ('slot', 'action'): return False
    have = rv.get('DraftSid')
    if have == OWNER_SID or (sid and have == str(sid)): return False
    if have: return True
    q = f"SELECT 1 FROM audit WHERE EntityType='review' AND EntityId=? AND Actor=? AND Action IN ({','.join('?' * len(_OWNER_HANDS))}) LIMIT 1"
    return not store._one(q, (rv['ReviewId'], OWNER_SID, *_OWNER_HANDS))

def supersede(store, rv, actor='agent'):
    "An earlier session's draft closed unsent, its words kept - a newer session's reply is the task's now."
    store.decide_review(rv['ReviewId'], 'closed_unsent', None, actor, note=SUPERSEDED)

# A TURN'S DRAFT IS THAT TURN'S (the owner, 2026-11-06: "it's just resending the original response that was already sent"): a chat turn that
# filed a draft keeps it (store.snap_draft). A later turn's new letter is a NEW draft - the earlier one closed as superseded, its words kept
# under its own turn and under Close out's "Not sent" - so there is one reply pending per person, and it is the newest turn's
REPLACED = "superseded - a later turn's reply took its place"
WITHDRAWN = 'withdrawn - '
def left_by(store, rid):
    "{CommentId, CreatedAt} of the chat turn that last left review `rid` as it stands (store.snap_draft) - None when no filed turn did."
    return store._one('SELECT CommentId, CreatedAt, Text FROM draft_snapshot WHERE ReviewId=? ORDER BY Id DESC LIMIT 1', (rid,))
def _turn_after(store, task_id: int, rv) -> bool:
    """Has a turn begun on the task since draft `rv` was written - the owner's line or a brief after it? Only a written draft counts.
    ...his line still KEPT for the turn counts too (general.WAITING_TYPE): a coding turn files its letter before its record takes the line it
    was given (waitroom._handed), and the old draft was rewritten in place under his line (the overnight audit, 2026-11-10)
    ...and his Send on it that did not go is his answer to it too: rewritten in place, the words he pressed Send on were gone under a card
    still reading the failure (the stress round, 2026-11-18) - it stays his record, greyed, and the agent's letter is a new card"""
    from .general import USER_TYPE, WAITING_TYPE
    from .card import delivery
    if delivery(rv) == 'failed': return True
    return bool(str(rv.get('DraftText') or '').strip()) and bool(store._one(
        'SELECT 1 AS x FROM comment WHERE TaskId=? AND ActorType IN (?,?) AND CreatedAt>? LIMIT 1', (task_id, USER_TYPE, WAITING_TYPE, str(rv.get('CreatedAt') or ''))))
def an_earlier_turns(store, rv) -> bool:
    "Is this pending draft one a filed chat turn left - so a new letter now is a later turn's, and takes its place as a new draft?"
    s = left_by(store, rv['ReviewId']) if rv else None
    return bool(s) and s.get('Text') == rv.get('DraftText')


def _sid_now(store, task_id):
    from . import workerstate as ws
    try: return ws.current_sid(store, task_id)
    except Exception: return None


def put_down(store, task_id: int, mid: int) -> str:
    "The why of the task's newest reply put down as not needed AFTER message `mid` came in - '' when none was, or a newer mail since."
    m = store.get_message(mid) or {}
    rv = store._one("SELECT NotNeeded, DecidedAt FROM review WHERE TaskId=? AND Status='closed_unsent' AND IFNULL(NotNeeded,'')<>'' "
                    "ORDER BY DecidedAt DESC, ReviewId DESC LIMIT 1", (task_id,))
    return str(rv['NotNeeded']) if rv and str(rv.get('DecidedAt') or '') >= str(m.get('CreatedAt') or '') else ''

def own_draft(store, task_id: int):
    """The pending reply the agent wrote itself, if there is one."""
    return next((r for r in (store.pending_review(task_id, 'draft_reply', live_only=False),
                             store.pending_review(task_id, 'draft', live_only=False)) if agent_drafted(r)), None)


def attach_files(store, rid: int, files, agent: str = 'agent') -> dict:
    """The files the agent hands over with its words (`--attach PATH`) ride on that same review.

    A session rebuilt a workbook, wrote "the list is attached (….xlsx)" and the card said nothing was
    attached: `--reply` carried words only, so the file it made stayed on its disk and the promise went
    out empty. Each file goes through verdicts.attach - the owner's own Attach button - so the size cap
    and the delivery lock hold, and a file that cannot ride says why instead of vanishing."""
    from . import verdicts
    done, why = [], []
    for name, data, *src in files or []:              # ...a file from the task's own mail carries its id (agenttools.mail_file)
        try: verdicts.attach(store, rid, name, data, agent, source=src[0] if src else None); done.append(name)
        except ValueError as e: why.append(f'{name}: {e}'); verdicts.refused(store, rid, name, str(e))
    return {'attached': done, 'not_attached': why}


# ...AND THE AGENT HEARS IT (2026-11-04): a refusal said only in a comment it never reads left it telling the owner "the three files are
# attached" turn after turn. Every save's answer carries each file the reply does not carry - this save's refusals and the ones still standing
# on the review (verdicts.refused) - with what to do about it, and the next turn's brief says the same (general._prompt) while one stands.
REFUSED_HEAD = 'THE REPLY YOU SAVED DOES NOT CARRY EVERY FILE YOU HANDED OVER'
REFUSED_TELL = ''
def refused_files(store, rid) -> list:
    """`name: why` of each file the review's envelope keeps as not attached."""
    from .verdicts import _envelope
    return [f"{f.get('name')}: {f.get('why')}" for f in (_envelope(store.get_review(int(rid)) or {}).get('not_attached') or []) if f.get('name')] if rid else []
def refused_line(store, task_id: int) -> str:
    """The next turn's brief: the files the pending reply does not carry, and what to do - '' while it carries every one."""
    rv = store.pending_review(task_id, 'draft_reply', live_only=False) or {}
    got = refused_files(store, rv.get('ReviewId'))
    return f'{REFUSED_HEAD}\n' + '\n'.join(f'- {w}' for w in got) + f'\n{REFUSED_TELL}' if got else ''
# ...AND WHAT THE CARD CARRIES IS TOLD BACK EVERY TIME, FROM THE CARD (the Hydrogen walk, 2026-11-19: "I've attached the working spreadsheet"
# in letters that went with no file): the agent reads the files its card really has, and with none, that it must not say one is attached
NO_FILES = "This card carries no file."
def carries(store, rid) -> dict:
    try: env = json.loads((store.get_review(int(rid)) or {}).get('Deliver') or '{}') or {} if rid else {}
    except (TypeError, ValueError): env = {}
    names = [f.get('name') for f in (env.get('attachments') or [] if isinstance(env, dict) else []) if isinstance(f, dict) and f.get('name')]
    return {'card_attachments': names, **({} if names else {'attachments_note': NO_FILES})}


def _told(store, rid, out: dict) -> dict:
    no = list(out.get('not_attached') or [])
    no += [w for w in refused_files(store, rid) if not any(x.split(':')[0] == w.split(':')[0] for x in no)]
    return {**out, 'not_attached': no, **({'tell': f"Not attached: {'; '.join(no)}. {REFUSED_TELL}"} if no else {})}


def _words(t) -> str: return re.sub(r'\s+', ' ', str(t or '')).strip().lower()
def _at(rv) -> str: return f" at {str(rv.get('DecidedAt'))[11:16]} on {str(rv.get('DecidedAt'))[:10]}" if rv.get('DecidedAt') else ''


def already_sent(store, task_id: int, text: str):
    """The reply on this task that went out with these very words (spacing aside), if one did."""
    w = _words(text)
    return next((r for r in store._rows("SELECT * FROM review WHERE TaskId=? AND Status IN ('approved','edited','sent') "
                                        "ORDER BY ReviewId DESC", (task_id,))
                 if w and w in (_words(r.get('FinalText')), _words(r.get('DraftText')))), None)


# ── one answer per message ──────────────────────────────────────────────────────────────
# The agent drafted the reply, the owner sent it, the owner pressed Continue, and the agent drafted ANOTHER reply to the same
# sender - nothing had come from them since, so it sat in Close out as if the first message were still unanswered (the owner,
# 2026-10-20: "I replied with what the agent created, then reran the agent and it recreated some reply???"). A message the
# work's answer already went to is answered; a second letter to it is a follow-up, said so, and only when the owner asked.
FOLLOW_UP = 'a follow-up to your '
def is_follow_up(rv) -> bool: return str((rv or {}).get('Reason') or '').startswith(FOLLOW_UP)


def answered_by_work(store, task_id: int, mid):
    """The reply already sent to `mid` that carried the work's answer - the agent wrote it, or it went after the agent had
    reported - else None. An acknowledgement the owner sent BEFORE any work ("looking into it") answers nothing yet."""
    rv = store.sent_reply(message_id=mid) if mid else None
    if not rv: return None
    if agent_drafted(rv): return rv
    at = str(rv.get('DecidedAt') or rv.get('CreatedAt') or '')
    worked = lambda c: c.get('ActorType') == 'assistant_agent' or str(c.get('Body') or '').startswith((*REPORTS, PAUSE_MARKER))
    return rv if any(worked(c) and str(c.get('CreatedAt') or '') <= at for c in store.list_comments(task_id, internal=True)) else None


def owner_asked_since(store, task_id: int, at: str) -> bool:
    """Did the owner write to this task's agent after `at` - their own words in its conversation, never a canned prompt?"""
    from .general import USER_TYPE
    return any(c.get('ActorType') == USER_TYPE and str(c.get('CreatedAt') or '') > str(at or '') for c in store.list_comments(task_id, internal=True))


def on_thread(store, task_id: int) -> set:
    "Every address on this task's mail - who wrote, and whom it went to or copied - lowercased."
    out = set()
    for r in store._rows('SELECT FromEmail, RecipientsJson FROM message WHERE TaskId=?', (int(task_id),)):
        try: rec = json.loads(r.get('RecipientsJson') or '{}') or {}
        except (TypeError, ValueError): rec = {}
        out |= {str(a or '').strip().lower() for a in [r.get('FromEmail'), *(rec.get('to') or []), *(rec.get('cc') or [])]}
    return {a for a in out if '@' in a}


def _addrs(v) -> list | None:
    "`cc` as an agent gives it - a list, or one line split at commas or semicolons - each address once, lowercased; None when not given."
    if v is None: return None
    xs = v if isinstance(v, (list, tuple)) else re.split(r'[,;]', str(v))
    out = []
    for x in xs:
        a = (re.search(r'<([^>]+)>', str(x)) or re.search(r'(\S+@\S+)', str(x)))
        a = a.group(1).strip().lower() if a else str(x).strip()      # ...words that hold no address stay, for the check to name
        if a and a not in out: out.append(a)
    return out


# A LETTER WITH A BLANK LEFT TO FILL IS NO CARD (the recorded walk, 2026-11-11: a reply filed for the owner's Send read "Hi [NAME FROM ACCOUNT
# PAGE]" - one press from going out so). The slots blanks.py finds, the one rule the draft box marks too: refused here, at the raise.
def blank_why(text, store=None) -> str:
    "'' or what to tell the agent whose letter still holds a blank, or holds no words but its frame: what it can do next."
    from .blanks import find
    b = find(text)
    if b: return f"the letter still has a blank left to fill ({', '.join(b[:3])}) - nothing was set up; a letter with it filled is."
    return ("the letter holds only its greeting and sign-off - there is no message in it yet, so nothing was set up."
            ) if store is not None and not message_of(store, text) else ''


# ...AND A LETTER THAT IS ONLY ITS FRAME IS NO CARD (walk 14, 2026-11-24: "Hi Erin,\n\nAlex Doyle" was saved and answered "the card shows its
# words"). By shape, not words: the sign-off the app itself knows - his name and saved signature, a closing line ending in a comma above it
# (responder.strip_signoff) - and a greeting, one short first line ending in a comma. Nothing left is no message.
def message_of(store, text) -> str:
    "The letter's words with its frame taken off: the sign-off (his name, his saved signature) and a short greeting line. '' when none is left."
    from .responder import own_lines, signature_for, strip_signoff
    try: sig = signature_for(store)
    except Exception: sig = ''
    ls = strip_signoff(text, own_lines(store, sig)).splitlines()
    if ls and ls[0].rstrip().endswith(',') and len(ls[0].split()) <= 6: ls = ls[1:]
    return '\n'.join(ls).strip()


def joined(store, tid: int, mid) -> list:
    """Mail `mid`, where this task may read it and no task holds it, made task `tid`'s own (reshape.bring) - the ids placed - and covered by the
    task's vouch, that line alone (senders.hand_over, as his press's own items are): a line its agent could already read changes nothing of who
    the task runs as (walk 2b, 2026-12-07: joined unvouched, it turned his own task into a stranger's on the next turn)."""
    from . import mailsearch
    from .conversation import hear
    from .reshape import bring
    from .senders import hand_over
    placed(store, mailsearch.message_id(mid))
    put = bring(store, int(tid), [m['id']], 'the mail its agent wrote the reply to', 'agent') if (m := mailsearch.message(store, mid, tid)) else []
    hand_over(store, int(tid), put, 'agent')
    # ...and heard as it is placed, at this step: no arrival by the box, drawn at the foot under later lines when the turn ends (walk 2b)
    if put: hear(store, int(tid), mails=put)
    return put


# WHY A REPLY CANNOT ANSWER A MESSAGE HERE IS THE STORED FACT, WITH THE WAY ON (the replay, 2026-12-09: a colleague's chat line its agent had
# read, held by another task, was refused as "not a mail on this task - use a number from THE MAIL ON THIS TASK in your brief, or leave
# --answers out" - a shell's flag and a brief's heading, to a tool call that had neither; the agent wrote her an email and put the app's
# limit on the card as its note). A reply stands on the task that holds its message (processing_membership: one parent), so it says which.
def not_answered_here(store, task_id: int, mid) -> str:
    "'' where a reply on task `task_id` may answer message `mid` - else what is so of it, and what does work."
    m, email = store.get_message(mid) or {}, 'an email to them from this task is kind email with `to`'
    if not m or m.get('Channel') == 'assistant': return f'there is no message m{mid} - nothing was saved. `answers` is the id of a message someone sent, as read_message shows it.'
    if m.get('Status') in ('context', 'skipped') or str(m.get('Direction') or 'in') == 'out' or from_owner(store, m):
        return f"m{mid} is the owner's own line or a copy of one, not a message someone sent him - nothing was saved. `answers` is one that came in; {email}."
    if not m.get('TaskId'): return f'm{mid} is not placed yet - triage is still reading it; nothing was saved. The same call answers it once it is.'
    return ''


# A LETTER TO SOMEONE ANOTHER TASK OWES ITS ANSWER IS THAT TASK'S CARD, BY WHATEVER KIND IT IS ASKED (the walk, 2026-12-10: refused a reply to a
# mail that is a task of its own - "an email to them from this task is kind email with `to`" - his opening task's agent raised the email, and
# two letters to one sender waited on two tasks): ONE answer for a reply to the mail (`m`) and an email to its sender alone (`to`, slots.draft)
def theirs(store, task_id: int, m: dict = None, to: str = '') -> dict:
    "{} unless message `m`, or the newest mail from `to` that no answer of his followed, is on another task - then its refusal: where, and the way on."
    from .store import task_ref
    from .workstreams import of_task
    if m is None:
        ts = [t['TaskId'] for t in store.live_tasks_from_sender(to)]
        if int(task_id) in ts: return {}                       # ...their mail is on this task too: its own reply road answers them
        m = next((x for t in ts if of_task(store, t) == of_task(store, task_id) and (x := store.last_inbound_on_task(t))
                  and str(x.get('FromEmail') or '').lower() == to and not answered_elsewhere(store, x, t)), None)
    if not m or m['TaskId'] == int(task_id): return {}
    at = f"m{m['MessageId']} is on {task_ref(m['TaskId'])}"
    # ...a task that is over owes nobody a card: its line is answered from here, by an email
    if (store.get_task(m['TaskId']) or {}).get('Status') in ('done', 'dropped'):
        return {'ok': False, 'why': f'{at}, which is closed, not this task - nothing was saved', 'fix': 'an email to them from this task is kind email with `to`'}
    return {'ok': False, 'why': f"{at}, not this task, and a letter to its sender is that task's card - nothing was saved",
            'fix': f"add_to_task with task {task_ref(m['TaskId'])} hands its agent your words"}


PLACE_MAX = 30.                 # seconds a reply waits for triage to place the mail it answers (arrivals land, then are read: seconds)
def placed(store, mid) -> None:
    """A MAIL TRIAGE IS STILL READING IS WAITED FOR, as a call waits at a card (the walk, 2026-12-10: "m12 is not placed yet ... The same call
    answers it once it is" came back at once, and the mail was placed seconds later)."""
    from .workerstate import STOP
    end = time.time() + PLACE_MAX
    while (store.get_message(mid) or {}).get('Status') == 'triaging' and time.time() < end and not STOP.wait(.25): pass


def agent_reply(store, *a, **k) -> dict:
    """...THE CARD IS DRAWN ONCE, WITH ITS FILES (the HIPAA walk, 2026-12-06: a reply card drew, then grew 26 px as its signed PDF landed on it a
    second write later): the reply and the files that ride on it wake the screen once, after both."""
    import contextlib
    with (store.one_poke() if hasattr(store, 'one_poke') else contextlib.nullcontext()): return _agent_reply(store, *a, **k)
def _agent_reply(store, task_id: int, text: str, agent: str = 'agent', run_id: int = None, files=None, follow_up: bool = False,
                to: str = '', sid: str = None, answers: int | None = None, only: bool = False, cc=None, why: str = '', mailbox: str = '') -> dict:
    """Put the agent's reply on the task as the pending draft - the same review the responder would
    write into (held, live or new; one per answer, PW-236), marked as the agent's. Nothing is sent:
    the owner approves it like every other reply. `files` are (name, bytes) pairs to attach; with no
    text they go on the reply already pending - an agent that forgot the file adds it afterwards.
    A message the work's answer already went to takes another only as a follow-up: `follow_up` (the agent says the owner
    asked for it) or the owner's own words in the conversation since the send.
    WHO HEARS IT IS THE AGENT'S CALL (the owner, 2026-11-06: "the agent decides who needs to know ... if it's sensitive only to that
    person"): `answers` - the mail it replies to, an earlier one included; `only` - that mail's sender alone; `cc` - who else is copied, ON
    TOP of the thread's own (with `only`: those alone), an address not on the thread said so on the card; `why` - its note to him, drawn on the card.
    `mailbox`: the From the agent named - checked as an email's is (slots.from_box), and a reply leaves from where its mail came in."""
    text, note = str(text or '').strip(), ' '.join(str(why or '').split())
    if not text and files:
        rv = store.pending_review(task_id, 'draft_reply', live_only=False) or store.pending_review(task_id, 'draft', live_only=False)
        if not rv: return {'ok': False, 'why': 'there is no pending reply to attach to - save one with --reply first'}
        if his_hand(store, rv) and repoints(rv, None, files):
            return {'ok': False, 'why': 'the owner has changed that reply himself, so it stands as he left it - nothing was attached. Save the reply '
                                        'again with its words and the file: that is a card of its own, beside his.'}
        return {'ok': True, 'review_id': rv['ReviewId'], **_told(store, rv['ReviewId'], attach_files(store, rv['ReviewId'], files, agent))}
    if not text: return {'ok': False, 'why': "no reply text - put the letter's words in the reply and save it again"}
    if (why := blank_why(text, store)): return {'ok': False, 'why': why}
    # THE SAME LETTER TWICE IS A MISTAKE, never a new draft: a resumed session saved its first session's reply again after the
    # owner had sent it, and it went back on the table aimed at the sender's "Thanks!" (2026-10-16) - one press from a resend
    if (sent := already_sent(store, task_id, text)):
        store.add_comment(task_id, agent, 'agent', f'{agent} saved a reply that already went out{_at(sent)} - nothing new was put on the table.')
        return {'ok': False, 'already_sent': True, 'review_id': sent['ReviewId'],
                'why': f'that reply already went out{_at(sent)} - nothing new was saved. Write a new one only if there is something new to say.'}
    # ...and `answers` names the mail that holds the ask when the owner means one triage did not pick: somebody's mail, on this task - one no
    # task holds joins it here, at the one door every road's reply comes through (joined)
    if answers:
        from .mailsearch import Walled
        try: joined(store, task_id, answers)
        except Walled as e: return {'ok': False, 'why': str(e)}
        if (why := not_answered_here(store, task_id, answers)): return {'ok': False, 'why': why}
        if (no := theirs(store, task_id, store.get_message(answers))): return no
    held = store.held_review(task_id) or {}
    # A LETTER TO SOMEONE NAMED, WITH NOBODY ON THE TASK TO ANSWER, IS A NEW EMAIL TO THEM (walk 34: "draft the email to Grainco" on an idea's
    # task - no thread - was kept as a hidden result under "agent done"): one email card for his press, its To found or left for him to fill
    if str(to or '').strip() and not answers and not held and agent != 'owner' and (
            not (r := reply_target(store, task_id, heard=True)) or no_one_behind((store.get_message(r) or {}).get('Channel'))):
        from . import slots
        out = slots.draft(store, task_id, text, to=to, agent=agent, cc=_addrs(cc) or (), mailbox=mailbox)
        if out.get('ok') and files: out = {**out, **_told(store, out['review_id'], attach_files(store, out['review_id'], files, agent))}
        return {**out, **({'says': f"Nobody wrote in on this task, so this is a new email to {' '.join(str(to).split())}, on its own card for the "
                                   "owner's Send."} if out.get('ok') else {})}
    # THE MESSAGE A REPLY ANSWERS IS ONE FACT (the HIPAA walk, 2026-11-21): `answers` was checked and then set aside - the newest message, a
    # second person's chat, became the card's channel while the first person's address stayed on it: "To Gail" on Paula's chat, its files
    # "can't be sent on chat", Gail's email card greyed. Its channel, its person and its thread all come from the one it answers
    if str(to or '').strip() or answers:
        if str(to or '').strip():
            hit, why = addressee(store, task_id, to)
            if not hit: return {'ok': False, 'why': why}
        mid = answers if answers and not str(to or '').strip() else hit['MessageId']
        if held and _person(store, held.get('MessageId')) != _person(store, mid): held = {}
    else:
        # ...TWO PEOPLE WAITING ON TWO CONVERSATIONS, THE REPLY SAYS WHICH (walk 6, CLI F9: with no `to`, the reply written for Gail's mail
        # went "To Paula", whose chat line was the newest row) - the people of one thread are one reply to all of it
        waiting = [r for r in _people(store, task_id, heard=True) if not store.sent_reply(message_id=r[2]['MessageId'])]
        if len({(r[2].get('Channel'), r[2].get('ConversationId') or r[2]['MessageId']) for r in waiting}) > 1:
            return {'ok': False, 'why': f"{len(waiting)} people wait on this task ({', '.join(f'{n} <{a}>' if n and '@' in a else n or a for a, n, *_ in waiting)}) "
                                        "- say whom this answers as `to`; nothing was saved"}
        mid = reply_target(store, task_id, heard=True) or held.get('MessageId')
    # ...and a machine reads no reply (NOTICE): refused at the door, saying what to do instead - nothing is kept as a result, the write-up is
    # the agent's own last words to the owner
    if mid and nobody_waiting(store, mid):
        return {'ok': False, 'no_reply': True, 'why': f'{NOTICE} Nothing was saved.'}
    # ...AND A `from` IS NEVER DROPPED IN SILENCE (walk 25: a reply "from" another profile's mailbox answered ok, its card said no From, and
    # the agent told him it went from there): the one check an email's From gets, then the fact of where a reply leaves from
    move = ''
    if mid and str(mailbox or '').strip():
        from .slots import from_box
        box, why = from_box(store, mailbox)
        if why: return {'ok': False, 'why': why}
        from .outbound import Fixable, mailboxes, reply_box, reply_from
        from .workstreams import move_to, of_account
        # ...ONE OF HIS OTHER PROFILE'S IS THIS CARD'S, ITS PRESS MOVING THE TASK THERE (workstreams.move_to, the owner's OK 2026-11-27): it then
        # leaves from where a reply of the moved task does - the mailbox its mail came in on where that profile may use it, else the profile's own
        move, msg = ('' if agent == 'owner' else move_to(store, task_id, box)), store.get_message(answers or mid) or {}
        try: own = reply_box(store, task_id, msg) if not move else (came if (came := reply_from(msg)) and of_account(store, came) in ('', move) else
                   next((m['address'] for m in mailboxes(store) if of_account(store, m['address']) == move), None))
        except Fixable as e: return {'ok': False, 'why': f'{e} - nothing was saved.'}
        if box.lower() != str(own or '').lower():
            return {'ok': False, 'why': (f'this reply leaves from {own}' if own else 'only an email leaves from a mailbox')
                                        + f' - nothing was saved. An email from {box} is its own email: kind email with `to` and `from`.'}
    # ...and who else hears it: `only` is the sender alone, so it copies nobody; an address the thread never had is said on the card
    ccs = _addrs(cc)
    from .slots import is_address
    bad = [a for a in ccs or [] if not is_address(a)]
    if bad: return {'ok': False, 'why': f"{', '.join(bad)} is not an email address - nothing was saved"}
    new = [a for a in ccs or [] if a not in on_thread(store, task_id)]
    # work the owner started here (a brief typed in the chat) has only their own words behind it: the agent's
    # answer IS the result, and filing it as a reply "waiting on your approval" addressed it to them (2026-09-23).
    # Refusing it outright threw the answer away - a whole review the owner asked for, gone (2026-10-06) - so keep it.
    if not mid or (not held and no_one_behind((store.get_message(mid) or {}).get('Channel'))):
        from . import session_artifacts
        art = session_artifacts.result(store, task_id, text, agent)
        store.add_comment(task_id, agent, 'agent', f'{agent} saved its answer on the task as the result - nobody is waiting on a reply, so nothing will be sent.')
        # ...and what the agent reads back says so as a fact to act on, never a refusal to tell the owner about
        return {'ok': True, 'saved': 'result', 'artifact_id': art.get('ArtifactId'),
                'says': f"{OWN_ASK} Your words are kept as the task's result, shown in the chat - nothing failed, so say nothing about saving "
                        "them. A letter for someone is a new email: saved again with `to` (who it goes to), it is a card for his Send.",
                'not_attached': [f'{n}: nobody is waiting on a reply, so there is nothing to attach it to' for n, *_ in files or []]}
    sent = answered_by_work(store, task_id, mid)
    if sent and not (follow_up or owner_asked_since(store, task_id, sent.get('DecidedAt'))):
        from .continuity import clock, sent_to
        to, at = sent_to(store, sent), clock(sent.get('DecidedAt'))
        store.add_comment(task_id, agent, 'agent', f'{agent} tried to save another reply to {to}, but yours went at {at} and nothing new came from them since - '
                                                   'nothing was put on the table.')
        return {'ok': False, 'already_answered': True, 'review_id': sent['ReviewId'],
                'why': f'a reply to {to} already went at {at}, and nothing new has come from them since - nothing was saved. '
                       '`taskuary --follow-up --reply "<text>"` saves another, on the owner\'s ask.'}
    # an EARLIER SESSION'S draft is not rewritten into this one: it is closed as superseded, its words kept, and this is a new review
    sid = str(sid or _sid_now(store, task_id) or '') or None
    if sid and held and stale_draft(store, held, sid): supersede(store, held, agent); held = {}
    # ...THE REPLY PENDING TO THIS PERSON - the agent's own, else the one triage owed them, written or not (the walk, 2026-12-10: the newest
    # alone was read, so a letter to someone else left the reply owed standing without words beside the agent's): one pending to SOMEONE ELSE
    # is theirs - rewriting it into this letter took the one to them off the table (2026-11-02)
    # ...measured by whom it ANSWERS: a later line from someone else re-pins its MessageId to the newest message, and the night run (2026-11-09)
    # left two "3pm works for me" drafts to Ray because Omar's "3?" had moved the first one's pin
    live = None if held else next((r for r in store._rows("SELECT * FROM review WHERE TaskId=? AND Status='pending' AND Kind IN ('draft_reply','draft') "
                                                          'ORDER BY Kind DESC, ReviewId DESC', (task_id,))
                                   if not (to_mid := r.get('AnswersMid') or r.get('MessageId')) or _person(store, to_mid) == _person(store, mid)), None)
    if sid and live and stale_draft(store, live, sid): supersede(store, live, agent); live = None
    # ...and one an EARLIER TURN left is that turn's answer: a different letter now is this turn's own draft, the old one superseded
    # ...and so is one no turn of the agent's wrote (triage's, the quick drafter's): rewritten in place, the new letter's card stood at that old
    # draft's place far above and the turn that wrote it drew none (the owner, 2026-11-10: "why did this not create the draft email action card?")
    # ...and once the owner has prompted past a draft it is old news, whoever wrote it and whatever the letter now says (the owner, 2026-11-10:
    # "The second you write ptompt on email action it should go gray and then it should generate new email action box under it"): the page
    # greys it for good, so a letter filed after his line - the same words kept, too - is this turn's new card, the old one its record
    if live and (an_earlier_turns(store, live) and _words(live.get('DraftText')) != _words(text) or _turn_after(store, task_id, live)):
        store.decide_review(live['ReviewId'], 'closed_unsent', None, agent, note=REPLACED); live = None
    # ...AND THE OWNER'S HAND ON IT MAKES IT HIS (OWNER_SID): a new letter is never written over his edit or his readdress - his version is
    # closed as replaced, kept under Not sent, the new card goes to whom he chose, and the agent is told what he had left there
    # ...his words typed into its box and not pressed yet are that hand too (store.hold_review_edit): the card closed keeps them as its words
    from .store import his_words as typed
    # ...only where the agent wrote OTHER words (the owner, 2026-11-26): the same letter brought up again is no rewrite - his version stands
    # ...NOR THE SAME WORDS TO SOMEONE ELSE, OR WITH ANOTHER FILE (his_hand, repoints): the envelope this save names, read before any card is touched
    ans = answers or answers_for(store, task_id, mid, to)
    m = store.get_message(ans or mid) or {}
    named = None
    if ans or only or ccs is not None:
        from .outbound import reply_envelope
        # ...a `cc` ADDS to who the thread copies (the card-tool design, 2026-11-27: "reply, and copy Gail" dropped everyone already on it) -
        # `only` is the one way to narrow: the sender, and those it names
        if (named := reply_envelope(store, m, 'reply_to' if only else 'reply_all')) and ccs is not None:
            named = {**named, 'cc': [a for a in dict.fromkeys([*(named.get('cc') or []), *ccs]) if a not in named['to']]}
    chose = bool(str(to or '').strip() or answers or only or ccs is not None)
    mine = next((r for r in (held, live) if r and his_hand(store, r) and (
        _words(r.get('DraftText')) != _words(text) or repoints(r, named if chose else None, files))), None)
    # ...and one of his it would leave as it is stands whole: its envelope, its files and whose it is are not written again
    stands = next((r for r in (held, live) if r and r is not mine and his_hand(store, r)), None)
    if mine:
        store.decide_review(mine['ReviewId'], 'closed_unsent', typed(mine) or None, agent, note=REPLACED)
        held, live = ({} if mine is held else held), (None if mine is live else live)
    why = f'{agent} wrote this reply in its session - approve to send'
    if sent:
        from .continuity import clock
        why = f'{FOLLOW_UP}{clock(sent.get("DecidedAt"))} reply - {agent} wrote it in its session; approve to send'
    # ...and that it goes to whom it goes, when the agent chose: the card says it beside the To and Cc
    if only or ccs is not None:
        why += f" - {'only to the sender' + (' and ' + ', '.join(ccs) if ccs else '') if only else 'recipients chosen by the agent'}"
        if new: why += f" (copies {', '.join(new)}, not on this thread before)"
    if held:
        rid = held['ReviewId']; store.unhold_review(rid, why)
    elif live:
        rid = live['ReviewId']; store.update_review_reason(rid, why, run_id)
    else:
        rid = store.add_review({'TaskId': task_id, 'MessageId': mid, 'RunId': run_id, 'Kind': 'draft_reply', 'Status': 'pending', 'Reason': why})
    if note: store.set_review_why(rid, note)            # ...its note to him, drawn over its words as every card's is (agenttools.whyd)
    # pinned to the message it answers AND the thread as it stood: with no revision, approval compared the newest material line to an
    # FYI this answered - never equal - and Send threw the agent's words away for a fresh draft to whoever wrote last (2026-11-02)
    from . import operations
    store.pin_review_context(rid, mid, operations.message_revision(store, task_id))
    # the mail that holds the ask is what the draft answers and what it is addressed from; the newest mail still pins its freshness
    if ans: store.set_review_answers(rid, ans)   # a plain re-save keeps the mail an earlier save pinned
    rv = store.get_review(rid) or {}
    # ...and to whom it goes, at once - its To and Cc - so the card says the person the agent wrote to, and a line from somebody else
    # later never moves it. An answer to the owner's OWN mail (a promise task's) goes to whom it went (outbound.reply_envelope)
    # a mail that holds the ask replaces the recipients an earlier save set - and so does the agent's own choice of who hears it
    if not stands and (ans or not store.review_envelope(rid) or only or ccs is not None):
        from .outbound import reply_envelope
        if (env := named or reply_envelope(store, m, 'reply_to' if only else 'reply_all')): store.set_review_envelope(rid, env)
    if mine and not (str(to or '').strip() or answers or only or ccs is not None) and (his := store.review_envelope(mine['ReviewId'])):
        store.set_review_envelope(rid, his)
    # ...and the move its press makes, and the From it leaves with, ride on its envelope - none where this save names none
    if not stands and (env := store.review_envelope(rid)) and (env.get('move') or move):
        store.set_review_envelope(rid, {**{k: v for k, v in env.items() if k not in ('move', 'mailbox')}, **({'move': move, 'mailbox': box} if move else {})})
    from .signatures import agent_signed, for_review
    wrote = str(text or '').strip()
    text = agent_signed(store, store.get_review(rid) or rv, text, m) or text
    # ...and where the card ends otherwise than the agent wrote it, the answer says how (the recorded walk, 2026-11-11: asked to "sign it
    # Alex" it wrote that, the card kept the saved block, and it told the owner "it's signed Alex")
    sig = for_review(store, store.get_review(rid) or rv, m).strip()
    ends = {'ends_with': f'the owner\'s saved signature ("{" / ".join(sig.split(chr(10)))[:200]}"), in place of any sign-off you wrote'} if sig and not wrote.endswith(sig) else {}
    # ...said once per letter: the same reply saved twice - its marker and its `--reply` in one turn - wrote "agent drafted the reply
    # itself" and "assistant drafted the reply itself" one under the other (the email walk, 2026-10-29)
    same = agent_drafted(rv) and ' '.join(str(rv.get('DraftText') or '').split()) == ' '.join(text.split())
    # ...with the names of the files it hands over kept as the draft's promise (FilesPromised): the card counts them against what rides
    store.update_review_draft(rid, text, run_id or rv.get('RunId'), by=AGENT_DRAFT + agent, files=[n for n, *_ in files] if files else ...)
    if not stands: store.set_review_sid(rid, sid)
    if not same: store.add_comment(task_id, agent, 'agent', f'{agent} drafted the reply itself - it is on the task, waiting on your approval.')
    # ...and the session is told whom it went to - and, when it did not say and the task has more than one person on it, who they are
    many = [] if str(to or '').strip() else people_named(store, task_id)
    env = store.review_envelope(rid)
    # ...and what the owner wrote on the thread THEMSELVES while this turn worked (the night run, 2026-11-09: "yes 3pm, same room" came from
    # the phone a second into the turn, and the turn drafted the same yes again) - theirs to weigh: keep, cut or withdraw the draft
    from .general import own_replies, USER_TYPE
    turn = (store._one('SELECT MAX(CreatedAt) AS at FROM comment WHERE TaskId=? AND ActorType=?', (task_id, USER_TYPE)) or {}).get('at')
    meanwhile = [' '.join(str(x.get('OwnText') or x.get('BodyText') or '').split())[:300] for x in own_replies(store, task_id, turn)] if turn else []
    # ...ONE ANSWER, READ FROM THE CARD AS IT ENDS (walk 10, 2026-11-23): what it carries was read before its files were put on it, and one
    # answer said "This card carries no file" beside "attached": [4 files]
    att = _told(store, rid, attach_files(store, rid, [] if stands else files, agent))
    from .outbound import leaves_from
    from .slots import moves_said
    return {'ok': True, 'review_id': rid, 'message_id': mid, 'answers': ans or mid, 'to': m.get('FromName') or m.get('FromEmail') or '', **ends, **carries(store, rid),
            **({'from': box} if (box := leaves_from(store, store.get_review(rid) or {})) else {}),
            **({'new_on_thread': new} if new else {}), **moves_said(store, task_id, move, box),
            **({'replaced_the_owners_version': str(typed(mine) or mine.get('DraftText') or '')} if mine else {}),
            **({'recipients': {'to': env.get('to') or [], 'cc': env.get('cc') or []}} if env else {}),
            **({'new_on_thread': new} if new else {}),
            **({'people': many} if len(many) > 1 else {}), **att}


# ── the cheap ending ────────────────────────────────────────────────────────────────────
# Almost everything a keyboard can do goes to the coding agent (the owner's rule), and the
# whole bargain is that an agent with nothing to do says "nothing to do here" and stops CHEAPLY.
# It did not stop cheaply: finish() drafted a reply whatever the session found, so a PhishGuard
# training reminder came back as mail to the vendor's training bot reading "Done. This was just a
# PhishGuard training reminder, not an engineering or repo issue, so I closed it as FYI with no
# further action" - our own internal wrap-up, in our own internal words, posted to the robot that
# sent the notice (TQ-0252). Nothing about that was a reply to the sender.
def nobody_waiting(store, mid: int) -> bool:
    """Is the message a reply would answer from a machine? Then there is no reply to write, whatever the run found, and the result is
    simply filed with its report. "Nothing to do" said to a PERSON who asked is still the answer they are owed - "I looked, the import is
    fine" is a reply. On an automated notice it is a mailer's inbox - and so is "fixed it" (the owner, 2026-11-10: "it's replying to a no
    reply email"): whatever we write there is read by nobody."""
    from .categories import automated
    return automated(store.get_message(mid) or {})


# The server installs its conversation refresh here (PW-235): called as REFRESH(store, task_id, mid)
# before finished work becomes a reply, it reads the provider so the draft answers the thread as it
# stands. None means the freshness is UNCHECKED - said as such, never called fresh.
REFRESH = None


def no_one_behind(channel) -> bool:
    """A row Taskuary wrote itself - a report, work started here, the assistant speaking - has no
    correspondent, so there is nobody a reply could go to. Every other channel has a person behind it,
    whether or not a reply can LEAVE on it (that is outbound.can_reply's question, PW-237)."""
    from . import assistant, ownwork
    return str(channel or '').lower() in ('', 'report', ownwork.CHANNEL, assistant.CHANNEL)


def answered_elsewhere(store, msg: dict, task_id: int):
    """The owner's own line on this conversation, newer than the newest inbound message: they already
    answered from the mail client or the chat itself, so no reply is owed here (PW-235)."""
    conv = msg.get('ConversationId')
    channel = str(msg.get('Channel') or '').strip().lower()
    source = str(msg.get('SourceName') or '').strip()
    if not conv or not channel or not source: return None
    # ConversationId alone is not an account boundary. Only this channel/source
    # may discharge the reply; missing attribution leaves the draft available.
    def same_source(row):
        other = str(row.get('SourceName') or '').strip()
        return (str(row.get('Channel') or '').strip().lower() == channel
                and (other.casefold() == source.casefold() if channel == 'email' else other == source))
    from .ingest import is_ack, is_ours
    latest = store.last_inbound_on_task(task_id) or msg
    cut = max(str(msg.get('SentAt') or ''), str(latest.get('SentAt') or ''))
    # ...and Taskuary's own "On it - I'll get back to you here." is a promise that an answer is COMING, never the
    # answer. Counted as one, every chat task read as already answered: the agent's finished reply was dropped and
    # the task closed with the sender waiting (TQ-0731, the owner, 2026-09-24: "this task closed and did not
    # create pending reply?")
    own = [m for m in store.thread_messages(conv)
           if same_source(m) and is_ours(m) and not is_ack(store, m) and str(m.get('SentAt') or '') > cut]
    return own[-1] if own else None


def _owners_own(store, m: dict) -> bool:
    """The message is the owner writing, on a channel that names its author by login (GitHub today)."""
    if str(m.get('Channel') or '').lower() != 'github': return False
    from .whoami import github_logins
    return str(m.get('FromName') or '').strip().lower() in github_logins(store)


def freshen(store, task_id: int, mid: int) -> dict:
    """Refresh the source conversation and say where the ask stands before the result becomes a reply:
    fresh | changed (a newer inbound message - the draft answers that one) | answered (the owner already
    did, elsewhere) | unresolved (the refresh failed - the draft is shown stale until one succeeds) |
    unchecked (no refresh installed)."""
    if REFRESH is None: return {'state': 'unchecked', 'mid': mid}
    try: REFRESH(store, task_id, mid)
    except Exception as e: return {'state': 'unresolved', 'mid': mid, 'error': str(e)[:200]}
    m = store.get_message(mid) or {}
    own = answered_elsewhere(store, m, task_id)
    if own: return {'state': 'answered', 'mid': mid, 'by': own}
    latest = store.last_inbound_on_task(task_id) or m
    if latest.get('MessageId') and latest['MessageId'] != mid: return {'state': 'changed', 'mid': latest['MessageId'], 'latest': latest}
    return {'state': 'fresh', 'mid': mid}


def unanswered(store, task_id: int) -> list:
    """What the run was still ASKING the owner when it ended: a question it raised itself (a hook or the general chat's ask, the
    ones selfclose.refusal will not close over) or an approval it waited on, that nobody answered and no later prompt overtook.

    A run that ends there did not finish. The agent tried, could not do the one thing the sender asked, said "nothing goes to them
    until you've approved it" and asked the owner to run a check - the session was put away, and the responder, told "the work
    this thread asked for is FINISHED", mailed the sender the agent's notes to the owner in the owner's voice (TQ-1207, the owner,
    2026-10-26: "you are responding I did not review. that's not helpful"). So such an ending drafts nothing (finish) and its
    result says what was left open (left_open)."""
    from . import workerstate as ws
    try: reqs = ws.status(store, task_id).get('requests') or []
    except Exception as e: logger.debug(f'task {task_id}: open questions not read - {e}'); return []
    return [r for r in reqs if r.get('text') and (r['kind'] == 'approval_needed' or (r['kind'] == 'input_needed' and r.get('source') in ('hook', 'api', 'screen', ws.RESUMED)))]


def left_open(asked: list) -> str:
    """What the session was left waiting on, in the agent's own words - said FIRST in its result, where the owner reads it."""
    # the question rides ON the first line: the Agent column shows a result's first line, and it read "...your answer to:" with
    # nothing after it (the email walk, 2026-10-29). A question with no words is no clause at all.
    qs = [' '.join(str(r.get('text') or '').split()) for r in asked or []]
    qs = [q for q in qs if q]
    if not qs: return ''
    return f'LEFT OPEN - the agent was waiting on your answer: {qs[0]}' + ''.join(f'\n- {q}' for q in qs[1:])


def with_left_open(body: str, left: str) -> str: return f'{left}\n\n{body}'.strip() if left else body


# ── the work is somewhere else ──────────────────────────────────────────────────────────
# A coding agent started in the wrong repository searched it, found the job was not there, and closed the task "Nothing to do"
# with "not a <repo> problem - it has to be diagnosed in the repo that runs that job" (the owner, 2026-10-27: "coding agent should
# be able to at least ask can I change repos"). The work was real; only its place was wrong. So that ending ASKS: the task stays
# open, held on where the code is (funnel.HELD_REPO) - the row's own Change where the code is is its move, and choosing starts
# the agent there - and the question names the repository the agent thinks the work is in, when it said one.
ELSEWHERE = 'elsewhere'
def moves(rep) -> bool: return (rep or {}).get('outcome') == ELSEWHERE


def move_question(store, task_id: int, rep: dict) -> str:
    "The question the ending asks, from the agent's finding: where it looked, and where it thinks the work is."
    from .terminal import repo_tag
    here, there = repo_tag(store.get_task(task_id) or {}), str((rep or {}).get('elsewhere') or '').strip()
    here = f'in {here}' if here and here != there else 'in the code it was opened in'
    return (f'The agent found this is not {here} - it looks like {there}. Move it there?' if there
            else f'The agent found this is not {here}. Which code should it move to?')


def asks_to_move(store, task_id: int, rep: dict, actor: str = 'agent', keep_open: bool = False) -> dict:
    "The run ends on the move question: no reply drafted, nothing closed, the task held until the owner says where the code is."
    from . import funnel
    store.tag_task(task_id, funnel.HELD_REPO, True, actor)
    store.add_comment(task_id, actor, 'agent', f'{move_question(store, task_id, rep)} It was left open and no reply was drafted - '
                                               'change where the code is and the agent starts there.')
    if not keep_open: store.update_task(task_id, {'Status': 'open'}, actor)
    store.audit('task', task_id, 'asks_to_move', actor, detail={'elsewhere': (rep or {}).get('elsewhere') or ''})
    return {'drafting': False, 'message_id': None, 'can_send': False, 'send_block': '', 'freshness': 'unchecked', 'asks': 'repo'}


def finish(store, task_id: int, rep: dict, run_id: int = None, actor: str = 'agent',
           owner_done: bool = False, keep_open: bool = False, no_reply: bool = False) -> dict:
    """The end of finished work: the conversation is refreshed, the ask reassessed, and the reply the
    sender gets waits on you to send it - the agent's own, where it wrote one (raise_reply). Nothing to reply to means nothing to wait
    for, so it just closes.

    `keep_open` is ENDING THE RUN without ending the task: everything here still happens - the
    refresh, the reassessment, the reply - and the task's own status is left exactly as it was. The
    session's end is not a verdict on the work."""
    # THE WORK IS IN ANOTHER REPOSITORY: not done, and nobody is answered yet - the owner says where it moves (asks_to_move).
    # The owner's own Mark done is still theirs to make.
    if moves(rep) and not owner_done: return asks_to_move(store, task_id, rep, actor, keep_open)
    # a held draft is itself proof there is someone waiting on an answer, so it names the message
    # to reply to when reply_target cannot find one (a chat thread, a promoted feed item)
    held = store.held_review(task_id) or {}
    mid = reply_target(store, task_id) or held.get('MessageId')
    can_send, block = True, ''
    if mid:
        from .outbound import can_reply, send_block
        m = store.get_message(mid) or {}
        if not can_reply(store, m.get('Channel')):
            # ...a report's findings are filed with the task and nowhere else: one sent on is the agent's card to raise, never a
            # message a side model drafts into a card nobody raised (the owner, 2026-11-27)
            # the always-draft rule (PW-237): a channel that cannot CARRY the reply hides Send and says why -
            # it does not hide the answer. Only a row nobody sent has nobody to answer.
            if no_one_behind(m.get('Channel')): mid = None
            else: can_send, block = False, send_block(store, m.get('Channel'))
    # the owner pressed Done (2026-09-07: "Done did not close it"): a reply that CAN go out still waits for
    # their send - dismissing it closes the task too, now that the stay-open mark comes off - but a draft
    # nobody can send does not hold a task the owner just closed
    if owner_done and mid and not can_send: mid = None
    # ...and when its pull request ended it (merged or closed), nobody is owed an answer (A21, 2026-09-25)
    if no_reply: mid = None
    # ...nor when the ask is the OWNER's own: an issue they opened on their own repository came back from the agent with
    # a reply drafted to themselves (the owner, 2026-09-25: "why is there reply on issue?")
    if mid and _owners_own(store, store.get_message(mid) or {}):
        store.add_comment(task_id, actor, 'agent', 'You opened this yourself - the result is filed with the report, no reply drafted.')
        mid = None
    # ...nor when the agent already WROTE the email this needed (slots.draft): "hand it off to her" came back as that email AND,
    # seconds later, a reply-all to the original sender beside it - two drafts on one task (the owner, 2026-10-08: "why is there
    # 2 emails??"). A held triage draft still stands: that is somebody waiting.
    from . import slots
    if mid and not held and slots.written(store, task_id):
        store.add_comment(task_id, actor, 'agent', 'The agent wrote the email this needed - no reply to the original sender drafted.')
        mid = None
    # ...nor when the run ENDED ON A QUESTION TO THE OWNER nobody answered. The one exception to "the run ending is when the
    # answer is written" (2026-09-22, _wrap_session): the owner, 2026-10-26, "if they end it there it should close and summarize
    # the session with what was left off as question". The session's result leads with that question (left_open); a held
    # triage draft stays held, as written from the mail alone.
    if mid and unanswered(store, task_id):
        store.add_comment(task_id, actor, 'agent', 'The session ended waiting on your answer - no reply drafted; what was left open '
                                                   'is in its result.')
        mid = None
    # ...nor when the agent PUT THE REPLY DOWN as not needed since that message came in (verdicts.not_needed - the owner said no reply is
    # needed, a colleague answered): the session's end drafted a fresh one from its report in the place of the one just retired (2026-11-09)
    if mid and not held and not own_draft(store, task_id) and (why := put_down(store, task_id, mid)):
        store.add_comment(task_id, actor, 'agent', f"The reply was put down as not needed ({why.rstrip('.')}) - no reply drafted.")
        mid = None
    # a held draft is proof somebody IS waiting on an answer - unless a machine sent what it answers: one held there is retired with it
    if mid and nobody_waiting(store, mid):
        if held: store.decide_review(held['ReviewId'], 'no_reply', None, actor, 'an automated sender reads no reply'); held = {}
        store.add_comment(task_id, actor, 'agent', 'An automated system sent this, and nobody reads a reply to it - the result is filed '
                                                   'with the report, no reply drafted.')
        mid = None
    # refresh first, draft second (PW-235): an answer the owner already sent means none is owed; a newer
    # ask is the one the reply answers; a failed refresh is shown, not assumed away
    fresh = freshen(store, task_id, mid) if mid else {'state': 'unchecked', 'mid': mid}
    if fresh['state'] == 'answered':
        by = fresh['by']
        store.add_comment(task_id, actor, 'agent', f"You already answered this thread yourself ({by.get('SentAt')}) - the result is "
                                                   'filed with the report, no reply drafted.')
        if held: store.decide_review(held['ReviewId'], 'no_reply', None, actor, 'answered from the mail client before the work finished')
        mid = None
    elif fresh['state'] == 'changed': mid = fresh['mid']
    # ...and a message the work's answer already WENT to, with nothing new from them since, is owed nothing more: a Continue
    # after the owner sent the agent's reply ended with a second reply to the same sender waiting in Close out (2026-10-20)
    if mid and not held and not own_draft(store, task_id) and (sent := answered_by_work(store, task_id, mid)):
        from .continuity import clock, sent_to
        store.add_comment(task_id, actor, 'agent', f'Your reply to {sent_to(store, sent)} already went at {clock(sent.get("DecidedAt"))} and nothing '
                                                   'new came from them since - the result is filed with the report, no second reply drafted.')
        mid = None
    # The terminal and report are already closed at this point: the task's status says so before its reply is raised - it used to
    # remain `in_progress` with no live agent while a writer drafted it. A pending review is durable, so `waiting` is honest.
    # THE CLOSE-OUT IS THE AGENT'S CARD (the owner, 2026-11-27: "only the agent raises cards"): raised here once the agent had gone, it is now
    # its own ask (propose kind git, how merge or close - proposals.closing), its agent's own to raise
    from . import proposals
    # ...and its emails (slots.py): `done` supersedes every pending draft, so a run that leaves some owed waits instead
    from . import slots
    # ...and its proposals: `done` supersedes every pending review, so a bill the agent proposed for the owner's yes was
    # cancelled by the agent's own finish before anyone saw it (the AP portal workflow, live, 2026-10-08). The owner's Mark
    # done is still the owner's decision and closes as it always did; the last proposal answered puts it back on them (settle).
    asks = not owner_done and not keep_open and bool(cards.holds_close(store, task_id))
    if asks: store.audit('task', task_id, 'awaits_proposals', actor)
    if not keep_open: store.update_task(task_id, {'Status': 'waiting' if (mid or asks or slots.open_(store, task_id)) else 'done'}, actor)
    if mid: raise_reply(store, task_id, mid, run_id, fresh=fresh, stopped=keep_open and cut_short(store, task_id))
    co = cards.pending(store, task_id, 'closeout')
    return {'drafting': bool(mid), 'message_id': mid, 'can_send': bool(mid) and can_send,
            'send_block': block if mid else '', 'freshness': fresh['state'], 'closeout': proposals._action(co) if co else None}


def _ended(store, tid: int, close: bool, actor: str):
    """The session is over by the owner's (or the agent's) decision. With the task kept open that is `session saved`: its
    result is written, nobody is working it, and it is not "left without finishing" (A1/A2, 2026-09-25). The pty's own
    end no longer reopens the task (terminal.close is on purpose), so the status is set here."""
    from . import terminal as term
    if close: return
    store.tag_task(tid, term.SAVED, True, actor)
    if (store.get_task(tid) or {}).get('Status') == 'in_progress': store.update_task(tid, {'Status': 'open'}, actor)


def wrap(store, tid: int, close: bool = True, actor: str = 'owner', sid: str = None,
         final_message: str = '', no_reply: bool = False, harvested: dict = None, on_harvest=None) -> dict:
    """"We're done" - the whole ending, in one callable. The transcript becomes the report, the
    session dies, proposals become reviews, and finish() raises the reply the sender gets.

    It lived inside the HTTP handler, which meant the ONLY way a task could be closed out was a
    person clicking Done in the browser. An agent that has finished knows it has finished long
    before anyone looks at the screen (selfclose.py), so the ending had to become something other
    than a route. Raises ValueError for the cases a caller must be told about; the route maps
    those to 422.

    Wrapping up belongs to the TASK, not to a pty: keyed on a live session it quietly vanished
    ten minutes after the CLI exited and was reaped, leaving a task that could never be closed."""
    from . import aisetup, general, proposals, terminal as term
    task = store.get_task(tid) if tid else None
    if not task: raise ValueError('this session is not on a task')
    # a setup session kept no transcript on purpose (secrets were typed into it) and has no report to write
    if task.get('Kind') == aisetup.KIND: return aisetup.finish(store, tid, actor)
    # ...a coding task's branch is read off the shared checkout NOW, while its HEAD is still the agent's: the close-out's landing question
    # asks about that branch even after another agent switches the checkout (landing.py)
    if str(task.get('Kind') or '').lower() == 'coding':
        from . import landing
        try: landing.seen(store, tid)
        except Exception as e: logger.debug(f'task {tid}: its branch was not read at the close - {e}')
    # General work already has a durable, turn-by-turn record in task comments. It does not need a
    # coding-transcript summarizer or a synthetic AGENT REPORT; close the shared session and the
    # task, leaving that conversation intact.
    # The CONVERSATION is the record, not the provider session: an API turn's session is over the
    # moment it answers, and wrapping up then fell through to the coding path below and refused
    # with "no session transcript" while the whole answer sat on screen (owner, 2026-09-07).
    session = general.session_for(tid)
    if general.handles(task) and (session or general.chat_rows(store, tid)):
        # NOTHING TO READ FIRST: this conversation is the task's own comments, so a press waiting on the harvest (writeup.start) may answer
        # now, and a restart runs this ending again from them - Mark done held the page for the whole ending, its AI calls included (12.9 s)
        if on_harvest: on_harvest({'general': True})
        # what it was still asking leads its result (left_open) - filed BEFORE the session's own close files the answer plain
        left = left_open(unanswered(store, tid))
        if left: general.report_note(store, tid, lead=left)
        if session: term.close(session.sid)
        store.audit('terminal', tid, 'wrap', actor, detail={'sid': sid or getattr(session, 'sid', None), 'close': close, 'mode': 'assistant'})
        last = next((m['content'][0]['text'] for m in reversed(general.history(store, tid)) if m['role'] == 'assistant'), '')
        # THE RESULT IS FILED, NOT JUST HANDED BACK. This branch returned `report: last` to whoever
        # called it and wrote nothing but a human note, so pressing save on a conversation (now "Stop and save")
        # left no result anywhere: the card still read `in conversation`, the button was still on
        # offer, and every reader of a task's outcome - the pipe's line, the responder's draft, the
        # next session's context - looks for an AGENT REPORT comment and found none (the owner,
        # 2026-09-17: "save the conversation result does nothing?").
        # It is still not a SUMMARY: nothing is asked of a model here, and no transcript is boiled
        # down. The answer the assistant already gave is filed verbatim, under the one marker every
        # reader shares, which is exactly what the button's words promise.
        general.report_note(store, tid)          # ...the same note a chat that ends any other way files (general.close)
        # ...and then the SAME ending every other worker gets. This branch used to return
        # `drafting: False` without ever calling finish(), so a task somebody WROTE IN about closed
        # with them unanswered - while selfclose.CHAT_LINE promises the assistant that ending it
        # "drafts the answer the person who asked will get". Told that and given no drafter, the
        # assistant wrote the reply into the chat itself, in its own voice, where STYLE.md never
        # touched it and no button could send it (TQ-0443; TQ-0440/0441 closed answering nobody).
        # The reply is the agent's own (its propose_reply), or the reply owed it has still to write (raise_reply).
        fin = {}
        if task.get('Status') not in ('done', 'dropped'):
            _stage(tid, 'reply')
            fin = finish(store, tid, {'summary': last}, None, 'assistant', owner_done=close and actor == 'owner', keep_open=not close,
                         no_reply=no_reply) or {}
            if close:
                from . import selfclose; selfclose.unclaim(store, tid, actor)
        store.add_comment(tid, actor, 'human', ('Closed the general-work session.' if session else 'Closed out the assistant conversation.')
                          # "is drafted for you to approve" was said over three closes that drafted nothing (the owner, 2026-10-14)
                          # ...and one the agent wrote itself is not "being written": its own line said it is waiting (agent_reply) - this
                          # came after it, as if a second were on the way (the email walk, 2026-10-29). Nothing writes one it did not (raise_reply)
                          + ('' if fin.get('drafting') and own_draft(store, tid)
                             else " A reply to whoever asked is still owed - it is the agent's to write."
                             if fin.get('drafting')
                             # say what the task IS: a proposal left for the owner keeps it waiting (finish), not done
                             else ' The task waits for your answer to what the agent proposed.' if close and (store.get_task(tid) or {}).get('Status') == 'waiting'
                             else ' Marked the task done.' if close else ''))
        # ...no ending drafts a skill: the agent that did the job offers one itself, as a card of the line (the owner, 2026-11-26)
        _ended(store, tid, close, actor)
        return {'wrap': 'done', 'taskId': tid, 'report': last, 'proposed': [],
                'drafting': bool(fin.get('drafting')), 'can_send': bool(fin.get('can_send')),
                'send_block': fin.get('send_block') or '', 'freshness': fin.get('freshness') or 'unchecked'}
    if harvested and 'text' in harvested:          # harvested already - by a write-up that was interrupted (writeup.resume): the session is gone
        text, agent, found, final_message, cut = (harvested[k] for k in ('text', 'agent', 'found', 'final_message', 'cut'))
    else: text, agent, found, final_message, cut = _harvest(store, tid, final_message)
    if not text.strip(): raise ValueError('nothing to wrap up - this task has no session transcript')
    if on_harvest: on_harvest({'text': text, 'agent': agent, 'found': found, 'final_message': final_message, 'cut': cut})
    # ONE SESSION, ONE ENDING (TQ-1112 shape): a settle retried while the first ending was still writing wrapped the same session
    # again, and twice more - two AGENT REPORTs, the second from a screen already gone. A wrap of a session being wrapped now does
    # nothing; one wrapped before only closes the task, if this caller asks for that and it is still open.
    return _wrap_once(store, tid, task, close, actor, sid, final_message, no_reply, text, agent, found, cut)


def _stage(tid, name):
    "The background write-up running this ending says where it is (writeup.stage); any other caller says nothing."
    from . import writeup; writeup.stage(tid, name)


def _harvest(store, tid, final_message) -> tuple:
    """(transcript, agent, session id, final message, cut off) - everything a wrap reads off the live session, taken before the
    session is closed."""
    from . import terminal as term
    live = term.session_for(tid)
    # The agent's OWN final answer, matched to the run (PW-230): the explicit `--done` sentence recorded as the
    # run's Finished event first, then the Stop hook's last message the witness kept - never a second AI's
    # reconstruction from scrollback when the agent said it itself.
    from . import workerstate as ws
    word = ws.status(store, tid)
    spoken = str(word.get('result') or '') if word.get('state') == 'finished' and (not live or str(word.get('sid')) == str(getattr(live, 'sid', ''))) else ''
    # ...never a turn the owner has moved past: closed while it worked on the next prompt, the session's "last message" was the
    # turn BEFORE it, and the record contradicted its own report (witness.said_now / cut_off, TQ-1112 shape)
    wit = getattr(live, 'witness', None)
    now_, cut_ = getattr(wit, 'said_now', None), getattr(wit, 'cut_off', None)
    witnessed = now_() if callable(now_) else getattr(wit, 'said', '')
    witnessed = witnessed if isinstance(witnessed, str) else ''
    # ...live or not: a session that died on its own mid-turn was cut off just the same, and its object (kept until reaped) still
    # holds the witness that says so (batch: a close waiting on the turn when the CLI crashed)
    cut = live is not None and callable(cut_) and cut_() is True and not spoken
    # ...and the whole final TURN beside it (witness.turn_text): a `--done` sentence is a summary, and the reply the agent wrote
    # just before it was in neither - the drafter wrote a placeholder from "the reply above is ready" (2026-10-13)
    spoken, witnessed = spoken.strip(), witnessed.strip()
    turn = witnessed + (f'\n\n{spoken}' if spoken and spoken not in witnessed else '') if witnessed else spoken
    if cut and not final_message: turn = (turn + '\n\n' if turn else '') + CUT_OFF
    final_message = str(final_message or turn).strip()
    text, agent, found = term.transcript_for(store, tid)
    return text, agent, found, final_message, cut


def _wrap_once(store, tid, task, close, actor, sid, final_message, no_reply, text, agent, found, cut) -> dict:
    key = (id(store), str(found)) if found else None
    if key:
        with _WRAP_LOCK:
            if key in _ACTIVE: return {'wrap': 'already', 'taskId': tid, 'report': '', 'proposed': []}
            before = _wrapped_before(store, tid, key[1])
            if not before: _ACTIVE[key] = tid
        if before: return _close_again(store, tid, close, actor, agent, text, no_reply)
    try: out = _wrap_session(store, tid, task, close, actor, sid, final_message, no_reply, text, agent, found, cut)
    except BaseException:
        with _WRAP_LOCK: _ACTIVE.pop(key, None)
        raise
    with _WRAP_LOCK: _ACTIVE.pop(key, None)
    return out


# THE QUESTIONS AT ONCE, THE ANSWERS IN ORDER (2026-10-20): a wrap asked the report, then the handbook
# one after another - 18 s of a Mark done with a 6-second brain. The handbook's question does not depend on
# the report: it is asked AHEAD, beside it, exactly as it will be asked (the real function is run up to its question, which
# is caught and not answered - _question). At its own place in the ending each function runs as it always did, and when it
# asks the very question that was asked ahead it gets that answer; anything it asks differently - the state moved - is asked
# then, as before. So what is written, and in what order, is today's. At most two are asked ahead at a time (with the report
# beside them, three at once for a CLI brain).
_AHEAD = None
_AHEAD_LOCK = threading.Lock()


class _Asked(BaseException):
    """A question caught before it is put: BaseException, so the functions' own `except Exception` lets it through."""


def _question(fn, *args, **kwargs):
    """(system, user, kwargs) of the question fn would put to the brain now - or None when it would put none."""
    asked = []
    def record(system, user, **kw):
        asked.append((system, user, tuple(sorted(kw.items())))); raise _Asked()
    try: fn(*args, llm=record, **kwargs)
    except _Asked: pass
    return asked[0] if asked else None


def _ask_ahead(store, questions: list) -> dict:
    """{question: future answer} for each question, asked on the shared pool."""
    global _AHEAD
    from .llm import build_llm
    from concurrent.futures import ThreadPoolExecutor
    with _AHEAD_LOCK:
        if _AHEAD is None: _AHEAD = ThreadPoolExecutor(max_workers=2, thread_name_prefix='wrap-ahead')
    out = {}
    # ...a brain built only for a question there is: the functions build theirs only once they ask, and asking ahead is never
    # what fails an ending - a brain that cannot be built here is built (and its failure handled) at the function's own place
    for q in questions:
        if q is None or q in out: continue
        try: brain = build_llm(store, job='summary')
        except Exception as e: logger.debug(f'wrap: not asked ahead - {e}'); continue
        if brain: out[q] = _AHEAD.submit(lambda b=brain, q=q: b(q[0], q[1], **dict(q[2])))
    return out


def _answered(store, ahead: dict):
    """The brain a function asks at its place in the ending: a question asked ahead is answered from there."""
    from .llm import build_llm
    if not ahead: return None                                   # nothing asked ahead: the function builds its own, as it always did
    def llm(system, user, **kw):
        f = ahead.get((system, user, tuple(sorted(kw.items()))))
        if f is not None: return f.result()
        brain = build_llm(store, job='summary')                                # ...and one asked differently builds its brain then, as before
        return brain(system, user, **kw) if brain else None
    return llm


CUT_OFF = '(The session was closed while the agent was still working on this turn - it had not finished, so there is no final message.)'
_WRAP_LOCK = threading.Lock()
_ACTIVE = {}                            # (store, session id) -> task id, while that session is being wrapped; once wrapped, the audit says so


def forget(tid) -> None:
    "A clean slate for one task's sessions (tests)."
    with _WRAP_LOCK:
        for k in [k for k, v in _ACTIVE.items() if v == tid]: _ACTIVE.pop(k, None)


def _wrapped_before(store, tid, sid) -> bool:
    "The audit says this session was wrapped (wrap's own last word) - before a restart, too."
    for r in store.list_audit('terminal', tid, 50) or []:
        if r.get('Action') != 'wrap': continue
        try: d = json.loads(r.get('Detail') or '{}') or {}
        except (TypeError, ValueError): continue
        if str(d.get('sid') or '') == sid: return True
    return False


def _close_again(store, tid, close, actor, agent, text, no_reply) -> dict:
    "The session's ending is on the task already: Done on a saved session still closes the task, and files nothing more."
    fin = {}
    if close and (store.get_task(tid) or {}).get('Status') not in ('done', 'dropped'):
        fin = finish(store, tid, {}, None, agent, owner_done=actor == 'owner', no_reply=no_reply) or {}
        from . import selfclose; selfclose.unclaim(store, tid, actor)
    return {'wrap': 'already', 'taskId': tid, 'report': '', 'proposed': [], 'drafting': bool(fin.get('drafting')),
            'can_send': bool(fin.get('can_send')), 'send_block': fin.get('send_block') or '', 'freshness': fin.get('freshness') or 'unchecked'}


def _wrap_session(store, tid, task, close, actor, sid, final_message, no_reply, text, agent, found, cut) -> dict:
    """wrap's coding ending, once per session: the report, the result, the pty closed, proposals, the reply."""
    from . import proposals, terminal as term, handbook
    # the handbook's question, asked now beside the report's - answered at its own place below (_AHEAD)
    ahead = _ask_ahead(store, [
        _question(handbook.learn_from_session, store, tid, text, agent, repo=term.repo_tag(task) or '') if handbook.enabled(store) else None])
    _stage(tid, 'report')
    asked = unanswered(store, tid)                 # read while the session is still up: its questions lead the result
    # ...and whether the agent ended it itself: the run's Finished event is its `--done` (selfclose._finished), the only one there is
    from . import workerstate as ws
    said = ws.status(store, tid).get('state') == 'finished'
    rep = report_from_transcript(store, tid, text, agent, final_message='' if cut else final_message, said=said)
    # ...and so does the move it asks for, when the work turned out to be in another repository (asks_to_move)
    left = left_open(asked + ([{'text': move_question(store, tid, rep)}] if moves(rep) and not (close and actor == 'owner') else []))
    report = with_left_open(resolution_text(rep), left)
    # SAVE FIRST, close after (PW-231/233): the result and the final answer land before the pty goes. A save that fails raises here - the session stays, the report is
    # not written, nothing reads as finalised - and the caller may retry.
    from . import session_artifacts
    try:
        artifact = session_artifacts.coding(store, tid, report, text, agent or actor, final_message=final_message)
    except Exception as e:
        raise ValueError(f'the result could not be saved ({str(e)[:160]}) - the session was left open; try again')
    # NO BOX IS TICKED FROM PROSE (2026-10-11, "everything should be ai"): a `- [x] ...` line anywhere in the transcript
    # ticked whichever item's words it contained or was contained by - "- [x] Fix it" ticked "Fix it" and also "Fix it
    # tomorrow after the review". Nothing in the brief gives the agent an item id to report, so there is no honest match;
    # a close ticks every box (store.update_task, done-ticks-every-box) and a wrap that leaves the task open leaves them.
    # ...and the task card shows the LAST MESSAGE over the summary when there is one, so the question leads that too
    store.add_comment(tid, agent, 'agent', f'{REPORT}\n{report}' + (f'\n\nLAST MESSAGE\n{with_left_open(final_message, left)}' if final_message else ''))
    if found: term.close(found)              # done means done - the pty and its shells go too, once the result is safe
    store.add_comment(tid, actor, 'human', 'Closed the session - wrapped up from what was on screen.')
    # anything the agent PROPOSED becomes a pending review here, at the one moment its whole
    # transcript is in hand - and refusals are recorded rather than dropped (proposals.py)
    proposed = []
    if store.get_setting('proposals_enabled', '1') == '1':
        try: proposed = proposals.collect(store, tid, text, agent)
        except Exception as e: logger.warning(f'proposal collection failed for task {tid}: {e}')
    # 'drafting' must be what finish() ACTUALLY did, not a second guess at it: recomputing it from
    # reply_target alone skipped the can-this-channel-even-reply rule, so a GitHub task with
    # replies off closed with no draft while the card still promised one on the task.
    # THE RUN ENDING IS WHEN THE ANSWER IS WRITTEN, whoever ended it. Only `close` decided this, so
    # an agent that finished by itself drafted the reply and the owner pressing Stop and save
    # got the report filed and nothing to send - on the one road where they had just read the work
    # and knew it was done (the owner, 2026-09-22). The reply is raised either way now; what `close`
    # still decides is whether the TASK ends with the run (finish's keep_open).
    fin = {}
    if (store.get_task(tid) or {}).get('Status') not in ('done', 'dropped'):
        _stage(tid, 'reply')
        fin = finish(store, tid, rep, None, agent, owner_done=close and actor == 'owner', keep_open=not close, no_reply=no_reply) or {}
        if close:
            from . import selfclose; selfclose.unclaim(store, tid, actor)   # the owner ended it; the mark that kept it open has done its job
    # ...and the one question worth asking the transcript that is NOT about this task: did the
    # session work out anything still true next month? Usually not, and "not" is the answer it
    # is told to give (handbook.py). A failure here never stops a task closing - and it waits until the task's status is set:
    # run between the pty closing and finish(), its AI call left the task in_progress with no session (TQ-1112 shape).
    _stage(tid, 'learning')           # ...the reply is filed: Close out draws it now, while the two last questions are asked
    if handbook.enabled(store):
        try: handbook.learn_from_session(store, tid, text, agent, repo=term.repo_tag(task) or '', llm=_answered(store, ahead))
        except Exception as e: logger.debug(f'handbook: nothing filed for task {tid} - {e}')
    store.audit('terminal', tid, 'wrap', actor, detail={'sid': found or sid, 'close': close})
    _ended(store, tid, close, actor)
    return {'wrap': 'done', 'taskId': tid, 'report': report, 'proposed': proposed,
            'drafting': bool(fin.get('drafting')), 'can_send': bool(fin.get('can_send')), 'send_block': fin.get('send_block') or '',
            'freshness': fin.get('freshness') or 'unchecked', 'artifacts': [artifact] if artifact else [], 'asks': fin.get('asks')}


def cut_short(store, task_id: int) -> bool:
    "Its last run was stopped mid-turn - still working, or stopped, by its own last word - not ended on an answer."
    from . import workerstate as ws
    return (store.last_worker_event(task_id, skip=ws.NOTES) or {}).get('Kind') in ('working', 'stopped')


def raise_reply(store, task_id: int, mid: int, run_id: int, fresh: dict = None, stopped: bool = False):
    """The run ended with a reply owed to the sender of `mid`: one review per answer (PW-236), the held one, else the pending one an earlier
    ending raised. The agent's own reply (agent_reply) stands as written. NO NEW ONE IS MADE HERE (the owner, 2026-11-27: "remove any place
    where the agent is not putting up cards"): the reply owed is a fact the agent already holds - the mail and its task - and the card is
    its to raise; an empty review raised for it here, and the agent then asked for it, was Taskuary putting up the card and chasing it."""
    fresh = fresh or {}
    # ...and a run the owner STOPPED (Stop and save: the session ended, the task kept open) did not finish: its reply said "the agent finished
    # the work" over an agent stopped mid-turn (the overnight run, 2026-11-03)
    did = 'you stopped the agent' if stopped else 'the agent finished'
    why = f"{did} without writing the reply {owed_to(store, mid, store.held_review(task_id))} is owed - it is the agent's to write"
    if fresh.get('state') == 'changed': why += ' (the thread moved on after the work began - it answers the newest message)'
    if fresh.get('state') == 'unresolved': why += f" (the conversation could not be refreshed: {fresh.get('error')})"
    held = store.held_review(task_id, mid) or store.held_review(task_id)
    # one review per answer (PW-236): the held triage draft, else the pending one an earlier completion
    # event already raised - a repeated completion takes it again, never duplicates it
    live = None if held else (store.pending_review(task_id, 'draft_reply', live_only=False) or store.pending_review(task_id, 'draft', live_only=False))
    if held:
        rid = held['ReviewId']
        store.unhold_review(rid, why)
        store.update_review_reason(rid, why, run_id)
    elif live:
        rid = live['ReviewId']
        # ...a follow-up keeps saying it is one (agent_reply): these lines would make it the answer to the message again
        if not is_follow_up(live): store.update_review_reason(rid, why, run_id)
    else: return None
    if (held or live) and (held or live).get('MessageId') != mid: store.update_review_message(rid, mid)
    rv = store.get_review(rid) or {}
    # a refresh that failed is an unresolved freshness state the owner sees: the reply waits, stale, for one that succeeds
    if fresh.get('state') == 'unresolved' or (fresh.get('state') == 'changed' and agent_drafted(rv)): store.mark_review_stale(rid)
    # ...and words written before the work from the mail alone (an older build's triage draft) promise what the run had not looked at:
    # they are shown stale, never sent as the run's answer
    elif held and not agent_drafted(rv) and str(rv.get('DraftText') or '').strip(): store.mark_review_stale(rid)
    if not agent_drafted(rv): return
    # the agent that did the work wrote this reply itself (agent_reply): its words stand and no second
    # model rewrites them - only a thread that moved on (or could not be checked) is flagged for a reread
    by = str(rv.get('DraftBy'))[len(AGENT_DRAFT):] or 'the agent'
    if not is_follow_up(rv):
        store.update_review_reason(rid, f"{by}'s own reply from the session - approve to send"
                                   + (' (the thread moved on after it was written - reread it)' if fresh.get('state') == 'changed' else ''), run_id)


def owed_to(store, mid, rv: dict = None) -> str:
    "Who the reply is owed to: the people a message the owner asked for goes to (outbox), else whoever wrote message `mid`."
    try: d = json.loads((rv or {}).get('Deliver') or '{}') or {}
    except (TypeError, ValueError): d = {}
    if d.get('channel') and d.get('to'): return ', '.join(d['to']) if isinstance(d['to'], list) else str(d['to'])
    m = store.get_message(mid) or {}
    return m.get('FromName') or m.get('FromEmail') or 'the person who asked'


