"""One door for review verdicts: the API endpoint and the phone road both decide HERE.
Approving IS sending - the answer goes back on the channel it arrived on - and a send that
FAILS returns the review to the queue wearing the error, so nothing looks finished that
never left the machine. The corrections feed LEARNED.md (an edit shows how the owner
writes, a reject what should never have been drafted).
"""
import contextlib, contextvars, hashlib, json, re, threading, time
from .say import said as _said            # a failure written to the chat is said in his words (say.py)
from pathlib import Path

from loguru import logger

from . import buttons

VERB2STATUS = {'copy': 'copied', 'approve': 'approved', 'edit': 'edited', 'reject': 'rejected', 'no_reply': 'no_reply',
               'close_unsent': 'closed_unsent',   # the owner's explicit close when sending is unavailable (PW-145) - never 'sent'
               'close_pr': 'rejected',            # a merge close-out answered "close it unmerged": the merge was turned down
               'merge_anyway': 'approved'}        # a merge refused for red checks, overruled by the owner


def context_moved(store, rv: dict):
    """Has the thread materially moved since this draft was pinned (PW-240)? A stale mark triage set, or an
    inbound message set that differs from the pinned revision - never a polling timestamp, never an FYI filed
    with nothing to do. Returns (moved, the newest material inbound message or None)."""
    from . import operations
    if rv.get('Kind') == 'action': return False, None
    tid = rv.get('TaskId')
    # one of the task's emails (slots.py) never goes stale: the stale road REWRITES the draft as a reply to the sender,
    # which would put an answer to someone else under this email's address. The owner sends the words they see.
    if rv.get('Kind') == 'slot': return False, None
    # ...nor does a calendar answer (calwrite.py): it answers the invite, not the newest mail on the thread
    if _envelope(rv).get('kind') == 'calendar': return False, None
    if tid and (mine := _own_lines(store, rv)) is not None:
        # ...and a reply moves only with ITS conversation: a line on another thread of the task, from somebody it does not go to, is
        # theirs - Send on an agent's question to one requester redrafted it as an answer to a second one's "Perfect!" (2026-11-02)
        seen = operations.seen_upto(store, tid, rv['ContextRevision']) if rv.get('ContextRevision') else None
        # ...and a line triage read as an aside - a "thanks", a "got it" - is no news the draft is behind (2026-11-04)
        aside = store.aside_mids(tid)
        later = [m for m in mine if m['MessageId'] > max(rv['MessageId'], seen or 0) and m['MessageId'] not in aside]
        latest, moved = (later[-1] if later else None), bool(later)
    elif tid:
        # ...an aside here is no news either: the newest line that is not one, and a revision that moved only by asides has not moved
        aside = store.aside_mids(tid); latest = store.last_material_inbound_on_task(tid, skip=aside)
        if rv.get('ContextRevision'):
            moved = operations.message_revision(store, tid) != rv['ContextRevision']
            if moved and aside and (seen := operations.seen_upto(store, tid, rv['ContextRevision'])) is not None:
                moved = any(i > seen and i not in aside for i, _ in operations._material(store, tid))
        # a draft pinned to an aside (the thanks it last saw) has seen everything up to it: only a later line moves it
        elif rv.get('MessageId') in aside: moved = bool(latest and latest['MessageId'] > rv['MessageId'])
        else: moved = bool(latest and latest.get('MessageId') != rv.get('MessageId'))
    else:
        m = store.get_message(rv.get('MessageId')) if rv.get('MessageId') else None
        latest = store.last_inbound_in(m['ConversationId']) if m and m.get('ConversationId') else None
        moved = bool(latest and latest.get('MessageId') != rv.get('MessageId'))
    return bool(rv.get('Stale') or moved), latest


def stands(store, rv: dict) -> tuple:
    """`context_moved` for a press: AN AGENT'S CARD GOES ON HIS PRESS, AS SHOWN (the owner, 2026-12-03: what comes in while a card waits is a
    pending input by the box - he has seen it - "once the card is settled it enters the transcript in its place and the agent hears it";
    locked rule 2): the first press said "nothing was sent" and the second sent the same words. It is pinned to the thread as it is now, and
    its agent hears what came in once it is settled (told). -> (the row, moved, the newest material inbound message)."""
    moved, latest = context_moved(store, rv)
    if moved and rv.get('TaskId'):
        from . import general, operations
        from .wrapup import agent_drafted
        if agent_drafted(rv) or general._last_said(store, rv['TaskId']):
            revision = operations.message_revision(store, rv['TaskId'])
            store.pin_review_context(rv['ReviewId'], rv['MessageId'], revision)
            # Refresh only the freshness fields. The press still carries the payload it read.
            return {**rv, 'ContextRevision': revision, 'Stale': 0}, False, latest
    return rv, moved, latest


def _own_lines(store, rv: dict):
    """The task's material inbound lines (store.last_material_inbound_on_task's rule) that bear on this reply - on the thread of the
    message it answers, or from someone it goes to - oldest first. None where the reply has no thread to measure by."""
    m = store.get_message(rv['MessageId']) if rv.get('MessageId') else None
    if not (m and m.get('ConversationId')): return None
    env = _envelope(rv)
    them = {str(a).strip().lower() for a in [m.get('FromEmail'), *(env.get('to') or []), *(env.get('cc') or [])] if a}
    return [x for x in store._rows("SELECT * FROM message WHERE TaskId=? AND Status NOT IN ('context','history','skipped','filed') "
                                   "AND IFNULL(Direction,'in')<>'out' AND IFNULL(Channel,'')<>'report' ORDER BY MessageId", (rv['TaskId'],))
            if x.get('ConversationId') == m['ConversationId'] or str(x.get('FromEmail') or '').strip().lower() in them]


def draft_revision(store, rv) -> str:
    """What a yes on this review would send: its words, where they go and the files riding with them - and, on a close-out,
    the reply that goes with the merge. A card pins this when it is SHOWN: the session's `taskuary --reply` rewrote a draft
    between the phone showing it and the owner's "1", and the new words went out under the old yes."""
    rv = rv if isinstance(rv, dict) else store.get_review(int(rv)) if rv else None
    if not rv: return ''
    rows = [rv]
    if rv.get('Kind') == 'action' and rv.get('TaskId'):
        reply = store._one("SELECT * FROM review WHERE TaskId=? AND Status='pending' AND Kind IN ('draft','draft_reply') "
                           "ORDER BY ReviewId DESC LIMIT 1", (rv['TaskId'],))
        if reply: rows.append(reply)
    def env(r):
        d = {k: v for k, v in _envelope(r).items() if k not in ('delivery', 'attempted_at', 'fix')}     # how a send went is not what it says
        # an empty envelope means the reply _deliver_review resolves - and a failed send writes that resolution into
        # Deliver, so hashing the raw field refused Try again with "the draft changed" when nothing the owner saw had moved
        if d: return d
        # ...worked out as the send works it out (outbound.review_envelope: the mail that ASKED, AnswersMid - this hashed MessageId's)
        from . import outbound
        return outbound.review_envelope(store, {**r, 'Deliver': '', 'DeliveryEnvelope': ''})
    basis = [(r.get('ReviewId'), r.get('AnswersMid') or r.get('MessageId'),
              str(r.get('DraftText') or '').strip(), env(r)) for r in rows]
    return hashlib.sha1(json.dumps(basis, sort_keys=True, default=str).encode()).hexdigest()[:16]


def _now_iso() -> str:
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


SAFE_NAME = re.compile(r'[^A-Za-z0-9._ -]+')


def attach(store, rid: int, name: str, data: bytes, actor: str = 'owner', source: int = None) -> dict:
    with store.review_delivery_edit(int(rid)):
        return _attach(store, rid, name, data, actor, source)


def _attach(store, rid: int, name: str, data: bytes, actor: str = 'owner', source: int = None) -> dict:
    """Put a file on a pending reply: copied into the review's own folder, named in its envelope.

    The draft said "attached are the PTO accrual files" and the envelope carried nothing, because
    nothing in Taskuary could attach anything (the owner, 2026-09-14: "otherwise it looks like it
    sends without attachment"). This is the other half of the fix - the card's half is showing it."""
    from .artifacts import outbox_dir
    rv = store.get_review(int(rid))
    if not rv: raise ValueError('no such reply')
    if rv.get('Status') not in ('pending', 'held'): raise ValueError('this reply has already been decided')
    if rv.get('DeliveryClaim') or rv.get('DeliveryState') in ('sending', 'unknown'):
        raise ValueError('the attempted attachments must be kept while delivery is in progress or unknown')
    name = _safe(name)
    if not data: raise ValueError('that file is empty')
    from . import handsign, outbound
    # ...a form sign_form filled goes signed: counted, and said on the card, at the size that leaves (handsign.signed)
    try: size = len(handsign.signed(data) or data)
    except RuntimeError as e: raise ValueError(str(e))
    if size > outbound.ATTACH_MAX:
        raise ValueError(f'that file is over {outbound.ATTACH_MAX // (1024 * 1024)}MB, which no mailbox will accept')
    env = _envelope(rv)
    files = [f for f in (env.get('attachments') or []) if f.get('name') != name]
    # ...and one that fits alone but not beside the files already on: refused here, by its name, not at Send with the draft half-made
    if size + sum(int(f.get('size') or 0) for f in files) > outbound.ATTACH_MAX:
        raise ValueError(f'with the files already on this reply it would come to more than {outbound.ATTACH_MAX // (1024 * 1024)}MB, '
                         'which no mailbox will accept - send a link instead')
    path = outbox_dir(rid) / name
    path.write_bytes(data)
    files.append({'name': name, 'path': str(path), 'size': size, 'sha256': hashlib.sha256(data).hexdigest(),
                  **({'attachment': int(source)} if source else {})})        # a file from the task's own mail: checked again at Send
    env['attachments'] = files
    # ...a file said not attached earlier (refused) is attached now: its line comes off the card
    if env.get('not_attached'): env['not_attached'] = [f for f in env['not_attached'] if _safe(f.get('name')) != name]
    if not store.set_review_deliver(int(rid), json.dumps(env)):
        raise ValueError('the reply changed before its attachment could be saved')
    store.audit('review', int(rid), 'attached', actor, detail={'name': name, 'size': len(data)})
    # ...HIS FILE ON A CARD IS HIS PRESS, AND THE AGENT'S TO HAVE (a walk, 2026-11-18): the bar's Attach put a sheet on the agent's draft, he
    # typed a line, the draft greyed - and the agent, never told, recreated the sheet from the mail and attached its own copy. Kept in the
    # task's folder (outputs.take_in, the chat box's road), where the propose tools take it by name, and said like every press (general.PRESSES)
    from .processing_unread import OWNER_ACTORS
    if actor in OWNER_ACTORS and rv.get('TaskId'):
        from . import outputs
        kept = outputs.take_in(int(rv['TaskId']), [path])
        store.audit('task', int(rv['TaskId']), 'reply_file_attached', actor, detail={'name': Path(kept[0]).name if kept else name})
    return {'attachments': files}


def _safe(name) -> str: return SAFE_NAME.sub('_', str(name or '').strip())[:120] or 'attachment'


# A FILE THAT DID NOT RIDE IS SAID ON THE CARD (2026-11-04): an agent handed over three reports with long, near-identical names; the third
# was over the mailbox's cap and was refused - said in a comment under the agent's pane, while Close out showed two chips and nothing else,
# under a draft that said "here are the three". The refusal is kept on the envelope beside the files, by the name the agent gave and why,
# and the card draws it where the files are. Attaching a file of that name takes it off (_attach).
def refused(store, rid: int, name: str, why: str) -> bool:
    with store.review_delivery_edit(int(rid)):
        rv = store.get_review(int(rid)) or {}
        if rv.get('DeliveryClaim') or rv.get('DeliveryState') in ('sending', 'unknown'): return False
        env = _envelope(rv)
        env['not_attached'] = [f for f in (env.get('not_attached') or []) if f.get('name') != name] + [{'name': str(name), 'why': str(why)}]
        return store.set_review_deliver(int(rid), json.dumps(env))


def detach(store, rid: int, name: str, actor: str = 'owner') -> dict:
    with store.review_delivery_edit(int(rid)):
        return _detach(store, rid, name, actor)


def _detach(store, rid: int, name: str, actor: str = 'owner') -> dict:
    """Take a file back off a reply - the copy goes too, so nothing lingers addressed to somebody."""
    rv = store.get_review(int(rid))
    if not rv: raise ValueError('no such reply')
    if rv.get('DeliveryClaim') or rv.get('DeliveryState') in ('sending', 'unknown'):
        raise ValueError('the attempted attachments must be kept while delivery is in progress or unknown')
    env = _envelope(rv)
    keep = [f for f in (env.get('attachments') or []) if f.get('name') != name]
    gone = next((f for f in (env.get('attachments') or []) if f.get('name') == name), None)
    env['attachments'] = keep
    # Keep the SQLite write reservation until the file mutation is complete.
    # The envelope setter commits: unlinking afterwards could remove a replacement
    # another process has already attached and claimed for sending.
    if gone:
        try: Path(gone['path']).unlink(missing_ok=True)
        except OSError as e: logger.debug(f'could not remove {gone.get("path")}: {e}')
    if not store.set_review_deliver(int(rid), json.dumps(env)):
        raise ValueError('the reply changed before its attachment could be removed')
    store.audit('review', int(rid), 'detached', actor, detail={'name': name})
    return {'attachments': keep}


def _envelope(rv: dict) -> dict:
    try: return json.loads(rv.get('Deliver') or '{}') or {}
    except (TypeError, ValueError): return {}


def content_envelope(row) -> dict:
    "Where a review goes and what rides with it - how a send went is not what it says."
    return {k: v for k, v in _envelope(row).items() if k not in ('delivery', 'attempted_at', 'attempts')}


_RUNNING, _RUNNING_LOCK, _TELLING = set(), threading.Lock(), set()   # action reviews whose act is running right now (one server process per
# home) - and of them, those whose act failed and whose agent's wake is being decided (decide)
def pressing(rid) -> bool:
    """Whether review `rid`'s own press is running now (_claim_act): no other road settles it under that press - it is the press's to mark,
    once it has run (walk 37: the page its click left greyed it mid-press, and the press that went read back "already replaced")."""
    return rid in _RUNNING
def under_way(rid) -> bool:
    """...and still under way: one whose failure is written (its agent's wake being decided, decide) or that a restart cut (cut_acts) has a
    state of its own - its card says it, and its agent hears it (events.card)."""
    return rid in _RUNNING and rid not in _TELLING


# AN ACT A RESTART CUT IS SAID ON ITS CARD (the timeline stress round, 2026-11-18): the claim above lives in the process, so the next start drew
# a card whose comment or push was going up as never pressed - Approve lit, a second press ran it twice, and its agent heard nothing. The
# press is written down when it starts and when it ends; one started and never ended is told at start-up, its card left for his press
ACT_STARTED, ACT_ENDED = 'act_started', 'act_ended'
def cut_acts(store) -> list:
    "A restart cannot tell whether an interrupted write reached its destination."
    from . import card, general
    out = []
    from . import commandrun
    commandrun.reconcile_claims(store)
    for row in store._rows("""SELECT * FROM review WHERE Kind='action' AND Status='approved'
                              AND FinalText LIKE '%"execution":%'"""):
        if row.get('OriginCall') and card.execution(row) == 'queued':
            commandrun.skip(store, row, 'interrupted')
            continue
        if card.execution(row) == 'running':
            try:
                if commandrun.recover(store, row): continue
            except (RuntimeError, OSError) as exc:
                # A failed watcher start says nothing about the process. Keep it recoverable.
                logger.warning(f"Could not recover review {row['ReviewId']} on startup: {exc}")
                continue
        if card.execution(row) in ('running', 'released') and store.review_execution(row, {**json.loads(row['FinalText'])['result'], 'execution': 'unknown'}):
            out.append(row['ReviewId'])
    for r in store._rows("SELECT ReviewId FROM review WHERE Kind='action' AND Status IN ('pending','held')"):
        last = store._one("SELECT Action, Actor FROM audit WHERE EntityType='review' AND EntityId=? AND Action IN (?,?) ORDER BY Id DESC LIMIT 1",
                          (r['ReviewId'], ACT_STARTED, ACT_ENDED))
        if not last or last['Action'] != ACT_STARTED: continue
        with _RUNNING_LOCK: _RUNNING.discard(r['ReviewId'])        # ...its run is over, whatever process held it
        store.review_act_failed(r['ReviewId'], general.ACT_CUT, last['Actor'])
        store.audit('review', r['ReviewId'], ACT_ENDED, 'startup', 'system', {'cut': True})
        out.append(r['ReviewId'])
    return out


def _claim_act(store, rid) -> bool:
    """This press may run the act: no other press is running it and its row still waits. A reply's send is claimed in the store before it
    leaves (claim_review_delivery); an action ran first and was marked answered after, so a double click - or the desk and the phone -
    ran one post, push or merge twice."""
    with _RUNNING_LOCK:
        if rid in _RUNNING or (store.get_review(rid) or {}).get('Status') not in ('pending', 'held'): return False
        _RUNNING.add(rid); return True


# HIS PRESS ON A HELD STEP WHILE ITS AGENT'S TURN WORKS IN THAT FOLDER IS QUEUED (locked rule 2: a press never leaves nothing happening): claimed
# at once, so its card reads working and a second press runs nothing again; run by the one decide door, once, when that turn ends (after_turn),
# its card then showing what came of it and its agent told as for any press its call no longer waits on. Kept in the process, as the claim is
QUEUED = "Queued - it runs as soon as the agent's turn in that folder ends."
_QUEUED: dict = {}                                      # task id -> [(review id, verb, final_text, actor, fields)], in the order pressed
_OVER = contextvars.ContextVar('turn_over', default=None)  # the task whose turn has ended: its queued presses run now (after_turn)


def queued(rid) -> bool:
    "Is his press on review `rid` waiting for its agent's turn to end - pressed, and nothing running yet? Its card says that (card.did)."
    return any(q[0] == rid for held in list(_QUEUED.values()) for q in list(held))


def _queue(store, rv, verb, final_text, actor, fields) -> dict:
    rid = rv['ReviewId']
    if not _claim_act(store, rid): return _act_busy(store, rid)
    with _RUNNING_LOCK: _QUEUED.setdefault(int(rv['TaskId']), []).append((rid, verb, final_text, actor, fields))
    store.audit('review', rid, 'act_queued', actor, detail=_sealed(rv['TaskId'], rid, verb, final_text, fields))
    store._review_changed(rid)                         # ...said on its card at once: pressed, and queued (card.view)
    return {'ok': True, 'status': 'pending', 'sent': None, 'queued': QUEUED, 'send_error': None}


def _sealed(tid, rid, verb, text, fields) -> dict:
    "What his queued press was, under the server's seal: a row any process wrote (an agent's own sqlite3) replays nothing (resume_queued)."
    from . import presspolicy as pp
    said = json.dumps([verb, text, fields], sort_keys=True, default=str)
    return {'task': int(tid), 'said': said, 'sig': pp._seal(tid, [rid], said, 0)}


def resume_queued(store) -> None:
    """A RESTART BETWEEN HIS PRESS AND ITS RUN KEEPS IT (locked rule 7): no turn outlives the process, so each press queued behind one and not yet
    settled runs now, in order, once - only a row under the server's seal, its card still waiting."""
    import hmac
    from . import presspolicy as pp
    for r in store._rows("SELECT EntityId, Actor, Detail FROM audit WHERE EntityType='review' AND Action='act_queued' ORDER BY rowid"):
        try:
            d = json.loads(r['Detail'] or '{}'); rid, tid = int(r['EntityId']), int(d['task'])
            if not hmac.compare_digest(str(d.get('sig') or ''), pp._seal(tid, [rid], d['said'], 0)): continue
            rv = store.get_review(rid) or {}
            if rv.get('Status') not in ('pending', 'held') or int(rv.get('TaskId') or 0) != tid: continue
            verb, text, fields = json.loads(d['said'])
            with _RUNNING_LOCK:
                if rid in _RUNNING: continue
                _RUNNING.add(rid); _QUEUED.setdefault(tid, []).append((rid, verb, text, r['Actor'], fields))
        except (KeyError, TypeError, ValueError) as e: logger.warning(f'a queued press not resumed - {e}')
    for tid in list(_QUEUED): after_turn(store, tid)


def after_turn(store, tid: int) -> None:
    """Task `tid`'s turn ended (turnend.file / cut): the presses queued behind it run now, in order, through the one door - a turn's held steps
    as one card does (shellgate.approve_steps: stops at the first that fails, its agent told once). Off the turn's own thread."""
    with _RUNNING_LOCK:
        held = _QUEUED.pop(int(tid), None) or []
        for q in held: _RUNNING.discard(q[0])          # ...let go, so the door claims each again as it runs it
    if not held: return
    from . import shellgate
    door = {q[0]: q for q in held}
    def run():
        _OVER.set(int(tid))
        try: shellgate.approve_steps(store, list(door), lambda st, rv, v, actor='owner': decide(
                st, rv, door[rv['ReviewId']][1], door[rv['ReviewId']][2], actor=actor, fields=door[rv['ReviewId']][4]), held[0][3], 'approve')
        except Exception as e: logger.warning(f'task {tid}: the presses queued behind its turn did not run - {e}')
    threading.Thread(target=run, name=f'queued-presses-{tid}', daemon=True).start()


def _act_busy(store, rid):
    "The answer to a press that lost the claim: already answered says so, still running says nothing ran again."
    out = _delivery_busy(store, rid)
    return out if out.get('already') else {**out, 'send_error': 'This is already being done; nothing was run again.'}


# A PRESS THAT LOST TO AN ANSWER says what that answer was in words, one sentence on every road (the stress round, 2026-11-18: a phone pick
# of an email its agent had taken back read "already closed_unsent" - the store's own word)
STATUS_WORDS = {'copied': 'copied for manual sending', 'approved': 'approved', 'edited': 'approved with changes', 'rejected': 'turned down', 'no_reply': 'marked as needing no reply',
                'closed_unsent': 'taken back unsent', 'superseded': 'replaced'}
def already(rv: dict) -> str:
    "'already turned down by you' - what became of a review no longer waiting, and whose answer it was."
    st, by = str(rv.get('Status') or ''), str(rv.get('DecidedBy') or '')
    word = 'sent' if rv.get('DeliveryState') == 'sent' else STATUS_WORDS.get(st, st.replace('_', ' ') or 'gone')
    return f"already {word}" + (f" by {'you' if by == 'owner' else by}" if by else '')


def _delivery_busy(store, rid):
    current = store.get_review(rid) or {}
    state = current.get('DeliveryState')
    if current.get('Status') != 'pending':
        return {'ok': False, 'status': current.get('Status'), 'sent': None, 'already': True, 'send_error': f"this one was {already(current)}"}
    return {'ok': False, 'status': 'pending', 'sent': None, 'delivery': state or 'pending',
            'send_error': ('A delivery check or send is already in progress; nothing was sent again.'
                           if current.get('DeliveryClaim') else 'This draft changed before approval; review it and approve again.')}


def _more(env, *keys) -> dict:
    "The envelope's optional fields that are set - a sender that never had them is never handed them."
    return {k: env[k] for k in keys if env.get(k)}


def _send_snapshot(store, snapshot):
    """Only the durable approved payload crosses the provider boundary."""
    from . import demo, outbound
    env, body = snapshot['envelope'], snapshot['body']
    if demo.enabled(): return demo.pretend_sent(snapshot)             # ...and in the demo nothing does: its Send is played
    from .signatures import animated_email
    html = animated_email(body, env.get('signature_art'))
    if env.get('kind') == 'reply':
        # ...its task moved to another profile since the mail came in: a new email from that profile's mailbox (outbound.answer_new), the quote
        # added at the provider's edge - what is kept as what went is what he approved
        if env.get('moved'): return outbound.answer_new(store, snapshot['message'], body, env, **({'html': html} if html else {}))
        return outbound.reply_to_message(store, snapshot['message'], body, to=env.get('to') or None,
                                         cc=env.get('cc'), attachments=env.get('attachments'), **_more(env, 'bcc', 'subject'),
                                         **({'html': html} if html else {}))
    if env.get('kind') == 'zoho_invoice':
        from . import scopes, zoho
        c = store.get_connector(int(env.get('connector_id') or 0), with_secret=True)
        if not c: raise RuntimeError('the Zoho Invoice connector no longer exists')
        scopes.require(c, 'zoho_invoice_send')
        return zoho.send_invoice(zoho.connection(store, c['ConnectorId']), env.get('invoice_id'),
                                 env.get('to'), env.get('subject'), body)
    if env.get('kind') == 'calendar':                 # an invite answered or a meeting booked: the note is the comment
        from . import calwrite
        return calwrite.deliver(store, env, body)
    # a shared result (sharing.email) goes as HTML too - rendered from the text as approved, so the owner's edits are in both parts
    if env.get('format') == 'html' and str(env.get('channel') or 'email').lower() == 'email':
        from .sharing import email_html
        html = email_html(env.get('subject') or '', body)
    return outbound.send_out(store, env.get('channel'), env.get('to'), env.get('subject'), body, cc=env.get('cc'), **_more(env, 'bcc'),
                             attachments=env.get('attachments'), mailbox=env.get('mailbox'), **({'html': html} if html else {}))


def _reconcile_snapshot(store, snapshot):
    from . import outbound, sink
    if sink.enabled(): return {'state': 'unknown', 'reason': 'a replay asks no provider what went'}
    env = snapshot['envelope']
    try:
        if env.get('kind') == 'reply' and env.get('moved'):       # ...checked in the mailbox it left from, as the new email it went as
            result = outbound.reconcile_outbound(store, outbound.as_new(env, snapshot['message']), snapshot['body'], since=snapshot.get('attempted_at'))
        elif env.get('kind') == 'reply':
            result = outbound.reconcile_sent(store, snapshot['message'], snapshot['body'], since=snapshot.get('attempted_at'),
                                             to=env.get('to'), cc=env.get('cc'))
        else:
            result = outbound.reconcile_outbound(store, env, snapshot['body'], since=snapshot.get('attempted_at'))
        return outbound.reconciliation_result(result)
    except Exception as e:
        return {'state': 'unknown', 'reason': f'the provider could not verify delivery ({str(e)[:160]})'}


def _drafted(rv) -> str:
    """The draft the owner's words are measured against: what was DRAFTED - never the words a refused Send left in the box
    (finish_review_delivery keeps the attempted text as the draft so the box shows it), while the box still holds them."""
    if rv.get('DeliveryState') == 'failed':
        try: snap = json.loads(rv.get('DeliveryEnvelope') or '{}') or {}
        except (TypeError, ValueError): snap = {}
        if isinstance(snap.get('drafted'), str) and snap.get('body') == rv.get('DraftText'): return snap['drafted']
    return rv.get('DraftText')


def _refuses(e):
    "A send that is refused before any provider is asked, as the send's own failure: `e` raised where the send would be."
    def send(_): raise e
    return send


def _deliver_review(store, rv, final, verb, actor, note=None, cc=None, envelope=None, send_fn=None, anyway=False, bcc=None, subject=None, signature_art=None):
    """Claim, send or reconcile, persist the outcome, then settle the task.

    Review status stays pending until delivery is confirmed. The durable claim and
    immutable attempt survive a process interruption without granting a second send.
    """
    from . import outbound
    rid = rv['ReviewId']
    env = dict(envelope if envelope is not None else _envelope(rv))
    # the reply goes to the mail that ASKED (AnswersMid); MessageId is the newest line it saw, which may be a "thanks" (2026-11-04)
    to_mid = rv.get('AnswersMid') or rv.get('MessageId')
    msg = store.get_message(to_mid) if to_mid else None
    # FILES ARE NOT AN ADDRESS. A reply's envelope stays empty until the send works out who it goes to, and attaching
    # to it wrote {"attachments": [...]} alone - which read as new outbound mail with no recipient (2026-10-07: a
    # session's `--attach`; the owner's Attach button did the same). Only a destination makes it outgoing - not files,
    # not a cc, not the bookkeeping a failed attempt leaves behind, which is how a retry kept failing the same way.
    outgoing = outbound.new_mail(env)
    if not outgoing and env.get('kind') != 'reply':
        files = env.get('attachments')
        env = {**(outbound.reply_envelope(store, msg) or {'kind': 'reply'}), **({'attachments': files} if files else {})}
    # ...AND A TASK MOVED TO ANOTHER PROFILE ANSWERS FROM THAT PROFILE'S MAILBOX (the owner, 2026-11-27): its thread is in a mailbox the task no
    # longer uses, so the answer is a new email to the same people on the same subject - never a reply sent from the old profile's
    # - and the card's envelope stays a reply's (`moved`: the mailbox, read again at every press), so moved back it answers in its thread
    env.pop('moved', None)
    if not outgoing and outbound.moved(store, rv.get('TaskId'), msg):
        try: env['moved'] = outbound.reply_box(store, rv.get('TaskId'), msg)
        except outbound.Fixable as e: send_fn = _refuses(e)
    if cc is not None: env['cc'] = list(cc)
    # Only the approval can select artwork. Keep it with the immutable delivery attempt.
    env.pop('signature_art', None)
    if signature_art and env.get('format') != 'html' and (env.get('channel') or (msg or {}).get('Channel') or 'email') == 'email':
        from .signatures import animated_email
        if animated_email(final, signature_art):
            env['signature_art'] = {k: signature_art[k] for k in ('pet', 'look', 'tone', 'footer')}
    # ...and BCC and the subject as the card has them (the owner, 2026-11-08: one email card, every field editable, edits go out with Send)
    if bcc is not None: env['bcc'] = list(bcc)
    if subject is not None and ' '.join(str(subject).split()): env['subject'] = ' '.join(str(subject).split())[:200]
    # a NEW email on a task leaves from the one mailbox answer (outbound.from_box) - not the first Outlook card, which sent a second mailbox's
    # business out under the first one's address; where every mailbox is another profile's the send fails as any send does: kept on its card, with its fix
    if outgoing and not env.get('kind') and str(env.get('channel') or '').lower() == 'email' and not env.get('mailbox'):
        try: box = outbound.from_box(store, rv.get('TaskId'))
        except outbound.Fixable as e: box, send_fn = None, _refuses(e)
        if box: env['mailbox'] = box
    # ...A FILE THAT CAME ON THE TASK'S MAIL GOES ONLY WHILE THAT MAIL IS STILL THE TASK'S (agenttools.mail_file): checked at the door it was
    # attached by, and here again, before anything is claimed (an attempt already made is reconciled as it was, never refused here)
    for f in (env.get('attachments') or []) if rv.get('DeliveryState') not in ('sending', 'unknown') else []:
        if not f.get('attachment'): continue
        from .agenttools import mail_file
        try: mail_file(store, rv.get('TaskId'), f['attachment'], kept=False, owner=True)
        except ValueError as e:
            return {'ok': False, 'status': 'pending', 'sent': None, 'send_error': f"Nothing was sent: {f.get('name')} - {e}. Take it off and Send again."}
    snapshot ={'envelope': env, 'message': msg, 'body': final, 'status': VERB2STATUS[verb], 'drafted': _drafted(rv),
                'actor': actor, 'note': note, 'attempted_at': _now_iso()}
    claim = store.claim_review_delivery(rid, snapshot, rv)
    if not claim: return _delivery_busy(store, rid)
    token, attempted = claim['token'], claim['snapshot']
    finished = False

    def unknown(why):
        nonlocal finished
        error = f"delivery unknown - {str(why).rstrip('.')}; nothing was sent again. Check with the provider before retrying."
        finished = store.finish_review_delivery(rid, token, 'unknown', reason=error)
        if rv.get('TaskId'): store.add_comment(rv['TaskId'], actor, 'human', f'DELIVERY UNKNOWN - {error}')
        store.audit('review', rid, 'delivery_unknown', actor, detail={'error': why[:200]})
        return {'ok': False, 'status': 'pending', 'sent': None, 'send_error': error, 'delivery': 'unknown'}

    def confirmed(sent, reconciled=False):
        nonlocal finished
        if not isinstance(sent, dict) or not isinstance(sent.get('channel'), str) or not sent['channel']:
            return unknown('the provider returned no usable delivery receipt')
        finished = store.finish_review_delivery(rid, token, 'sent', receipt=sent)
        if not finished: raise RuntimeError('the provider receipt could not be saved; verify delivery before retrying')
        for m in {rv.get('MessageId'), rv.get('AnswersMid')} - {None}: store.set_message_status(m, 'sent')
        # ...AND HIS SEND ON A REPLY VOUCHES FOR THE MAIL IT ANSWERS, as his press on an item does (senders.hand_over; walk 2b, 2026-12-07: after
        # his Send of the reply to her, the task still read "You have not trusted her yet ... Press Trust to start it")
        from .processing_unread import OWNER_ACTORS
        from .senders import hand_over
        if rv.get('TaskId') and actor in OWNER_ACTORS: hand_over(store, int(rv['TaskId']), {rv.get('MessageId'), rv.get('AnswersMid')} - {None}, actor)
        # ...and the letter is on its task as it goes - whom it reached, its thread - not only once its sent-folder copy comes back
        # ...a moved task's answer as the new email it went as (outbound.as_new): from its new mailbox, a thread of its own
        from .channels import record_sent
        anew = bool(attempted['envelope'].get('moved'))
        try: record_sent(store, rv, attempted['body'], {**sent, 'to': sent.get('to') or attempted['envelope'].get('to')},
                             None if outgoing or anew else msg, outbound.as_new(attempted['envelope'], msg) if anew else attempted['envelope'])
        except Exception as e: logger.warning(f'review {rid}: the sent letter was not recorded on its task - {e}')
        if attempted['envelope'].get('kind') == 'zoho_invoice':
            from . import invoice_workflow
            invoice_workflow.mark_sent(store, int(attempted['envelope'].get('item_id')),
                                        attempted['envelope'].get('subject'), attempted['body'])
        if rv.get('TaskId') and attempted['envelope'].get('kind') == 'calendar':
            from . import calwrite
            store.add_comment(rv['TaskId'], actor, 'human', calwrite.done_line(attempted['envelope'], attempted['body']))
        elif rv.get('TaskId'):
            copied = f", copied {', '.join(sent.get('cc') or [])}" if sent.get('cc') else ''
            files = f" with {', '.join(sent.get('attached') or [])}" if sent.get('attached') else ''
            store.add_comment(rv['TaskId'], actor, 'human', f"Reviewed draft ({verb}):\n{attempted['body']}")
            store.add_comment(rv['TaskId'], actor, 'human',
                              ('The earlier send was confirmed with the provider; nothing was sent again. ' if reconciled else '')
                              + f"Sent by {sent.get('channel') or 'the channel'} to {', '.join(_went_to(store, rv, attempted, sent) or sent.get('to') or []) or 'the chat'}{copied}{files}."
                              + outbound.not_reached(sent))
        store.audit('review', rid, 'reconciled_sent' if reconciled else 'sent_outbound' if outgoing else verb, actor,
                    detail={'kind': rv.get('Kind'), 'sent': True, 'channel': sent.get('channel'), 'to': sent.get('to')})
        _settle_task_after_sent_reply(store, rv, actor, True)
        from . import batch
        batch.went(store, rv, actor)                    # ...the one item of a batch it answered is done
        try:                                            # the ledger: did the thread go quiet, or did it take more rounds? (outcomes.py)
            from . import outcomes
            tid = rv.get('TaskId'); closed = bool(tid and (store.get_task(tid) or {}).get('Status') in ('done', 'dropped'))
            outcomes.record(store, 'reply.sent', 'task' if tid else 'message', tid or rv.get('MessageId') or 0, actor,
                            facts={'cid': (msg or {}).get('ConversationId'), 'mid': rv.get('MessageId'), 'review': rid, 'verb': verb, 'closed': closed,
                                   # the person facts (build step 4): whom, who was copied, and whether this was a chase (task.chase marks its review)
                                   'who': str((msg or {}).get('FromEmail') or '').lower(), 'cc': [str(a).lower() for a in (sent.get('cc') or [])],
                                   'chase': rv.get('Origin') == 'chase'})      # task.chase's own mark (review.Origin)
        except Exception as e: logger.warning(f'review {rid}: the outcome row was not written - {e}')
        # The existing agent turn receives the confirmed delivery and final text via events._card.
        return {'ok': True, 'status': attempted['status'], 'sent': sent, 'send_error': None,
                'delivery': 'reconciled' if reconciled else 'sent'}

    try:
        if claim['previous'] in ('unknown', 'sending'):
            with store.outside(): checked = _reconcile_snapshot(store, attempted)
            if checked['state'] == 'sent': return confirmed(checked['sent'], True)
            # SEND ANYWAY (2026-10-18): a provider that keeps no receipt (plain SMTP) never answers "absent", and every press of Send
            # or Try again answered "nothing was sent again" - a loop with no way out. Only the owner's own Send anyway goes past it.
            if checked['state'] != 'absent' and not anyway: return unknown(checked.get('reason') or 'the earlier delivery cannot be verified')
            if checked['state'] != 'absent': store.audit('review', rid, 'send_anyway', actor, detail={'checked': checked.get('state')})
            # A changed conversation stops even an explicit override. It cannot tell us whether the earlier send went.
            moved, _latest = context_moved(store, rv)
            if moved:
                store.mark_review_stale(rid)
                if checked['state'] != 'absent':
                    return {**unknown('the conversation changed and the earlier delivery cannot be verified'), 'stale': True}
                finished = store.finish_review_delivery(rid, token, 'failed',
                                                        reason=f"The earlier attempt was confirmed absent, but the conversation changed - {buttons.label('redraft')} before sending.")
                # the way on is the draft's own button, by its one name (buttons.json) - never a description of what to do
                return {'ok': False, 'status': 'pending', 'sent': None, 'delivery': 'failed', 'stale': True,
                        'send_error': f"The earlier attempt was not delivered, and new messages arrived since - {buttons.label('redraft')} before sending."}
            if not store.start_review_delivery(rid, token, snapshot): return _delivery_busy(store, rid)
            attempted = snapshot
        if not outgoing:
            block = outbound.send_block(store, (msg or {}).get('Channel'))
            if block:
                error = f'not sent - {block}'
                fix = outbound.block_fix(store, (msg or {}).get('Channel'))
                finished = store.finish_review_delivery(rid, token, 'failed', reason=f'Not sent: {block}.', fix=fix)
                if rv.get('TaskId'): store.add_comment(rv['TaskId'], actor, 'human', f'NOT SENT - {block}. The approved text is kept as the draft.')
                store.audit('review', rid, verb, actor, detail={'kind': rv.get('Kind'), 'sent': False, 'blocked': block})
                return {'ok': False, 'status': 'pending', 'sent': None, 'send_error': error, 'send_fix': fix, 'delivery': 'failed'}
        try:
            from . import sink                  # ...the one seam a press's act leaves through: in a replay, written down instead (sink.out)
            with store.outside(): sent = sink.out('letter', attempted, lambda: send_fn(attempted) if send_fn is not None else _send_snapshot(store, attempted), rv)
        except Exception as e:
            if isinstance(e, outbound.UNKNOWN_ERRORS) and outbound.delivery_uncertain(e):
                with store.outside(): checked = _reconcile_snapshot(store, attempted)
                if checked['state'] == 'sent': return confirmed(checked['sent'], True)
                return unknown(f'the provider did not answer ({str(e)[:120]}); {checked.get("reason") or "no delivery receipt is available"}')
            if outbound.delivery_uncertain(e):
                with store.outside(): checked = _reconcile_snapshot(store, attempted)
                if checked['state'] == 'sent': return confirmed(checked['sent'], True)
                return unknown(f'the provider did not establish delivery ({str(e)[:120]})')
            # said in words, once (failures.classify): a mail server's raw answer is its bookkeeping, not the owner's sentence
            from . import failures
            ch = str((msg or {}).get('Channel') or attempted['envelope'].get('channel') or '').lower()
            error, fix = failures.classify(e, act='review.approve')['sentence'][:300].rstrip('. '), outbound.fix_of(e, ch)
            # ...a channel that refused because it is not connected is fixed on its own card: reconnect, then Send again (2026-11-08)
            if not fix and ch and outbound.refused_before_send(e): fix = {'label': f'Reconnect {ch.replace("_", " ").title()}', 'href': f'#connector={ch}'}
            # ONE sentence, said once: the reason, the comment and the card each said it again in their own words (2026-10-17)
            finished = store.finish_review_delivery(rid, token, 'failed', reason=f'Not sent: {error}.', fix=fix)
            if attempted['envelope'].get('kind') == 'zoho_invoice' and attempted['envelope'].get('item_id'):
                from . import invoice_workflow
                invoice_workflow.mark_send_error(store, int(attempted['envelope']['item_id']), error)
            if rv.get('TaskId'): store.add_comment(rv['TaskId'], actor, 'human', f'NOT SENT - {error}. The approved text is kept as the draft.')
            store.audit('review', rid, 'delivery_failed', actor, detail={'error': error[:200]})
            return {'ok': not outgoing, 'status': 'pending', 'sent': None, 'send_error': error, 'send_fix': fix, 'delivery': 'failed'}
        from .chatlog import filing          # ...what went is written whole, then drawn once: the card read again per write of it (the code judge, 2026-12-03)
        with filing(store, rv['TaskId']) if rv.get('TaskId') else contextlib.nullcontext(): return confirmed(sent)
    finally:
        if not finished:
            # KeyboardInterrupt, cancellation and failed bookkeeping cannot turn an
            # interrupted attempt into a fresh send. SIGKILL is recovered from SQLite. On the record by itself: the press's one transaction
            # is undone by what interrupted it, and this must stand
            with store.outside(): store.finish_review_delivery(rid, token, 'unknown', reason='Delivery unknown after an interrupted attempt; verify with the provider before retrying.')


# A REPLY NO LONGER NEEDED IS GONE (the owner, 2026-11-09, said ~40 times: "if we respond show on left side and then agent reevaluates if
# action still required"): the owner answered it themselves, or a colleague did, and the agent re-planning on that says so in its turn. The
# draft it no longer needs is retired like a withdrawn one - closed unsent, its words kept under Close out's "Not sent", Bring it back still
# sends it. It was once kept on the card as "Not needed - <why>" with Send under it (Task 4.5, 2026-11-04): that drew a reply nobody owed,
# with a Send, under the turn that said none was owed. Never deleted, never sent; a redraft is a new draft.
def not_needed(store, tid: int, why: str, by: str) -> dict:
    "Retire the task's pending reply as not needed, for `why`. {'ok': False, 'why': ...} when there is none or no reason was given."
    from .wrapup import WITHDRAWN
    why = ' '.join(str(why or '').split())
    if not why: return {'ok': False, 'why': 'say why the reply is not needed - who answered it, or what changed'}
    from .proposals import SET_ASIDE
    # ...the reply his own answer greyed is the one it retires (walk 11: he answered outside the app, his mail set the draft aside, and the
    # agent was told "no reply is waiting" - it said so to him, over the greyed letter that stood there)
    rv = (store.pending_review(tid, kind='draft') or store.pending_review(tid, kind='draft_reply')
          or store._one("SELECT * FROM review WHERE TaskId=? AND Kind IN ('draft','draft_reply') AND Status='superseded' AND DecideNote=? "
                        "AND IFNULL(DraftText,'')<>'' ORDER BY ReviewId DESC LIMIT 1", (tid, SET_ASIDE)))
    if not rv: return {'ok': False, 'why': 'no reply is waiting on this task, so there is nothing to mark'}
    store.set_review_not_needed(rv['ReviewId'], why)
    if not store.decide_review(rv['ReviewId'], 'closed_unsent', None, by, note=WITHDRAWN + why[:300], was=('pending', 'held', 'superseded')):
        return {'ok': False, 'why': 'that reply is being sent or already went - it cannot be put down'}
    store.add_comment(tid, by, 'agent', f"The drafted reply is not needed: {why.rstrip('.')}. It is kept under Not sent - Bring it back still sends it.")
    promotion_ended(store, tid, why)
    return {'ok': True, 'review_id': rv['ReviewId']}


def promotion_ended(store, tid: int, why: str) -> None:
    """A TASK HIS PROMOTION STARTED ENDED WITH NOTHING SENT: what that says is taught too, weighed against the line the press taught at once
    (server._learn_promotion's made_task) - the model may rewrite it, keep it or say nothing (the walk, 2026-11-22: a cold pitch sent to an
    agent and then "just ignore him" stood in memory as "you review these pitches yourself"). Only where that press taught a line."""
    from . import learning, memory
    for m in store.list_messages(int(tid)):
        src = f"msg{m['MessageId']}"
        if not memory.taught_on(store, src, 'made_task'): continue
        learning.teach_soon(store, 'made_task_ended', src,
                               f"The owner had sent this mail to an agent as work (the line learned then is above). It ended with nothing sent: "
                               f"{' '.join(str(why or '').split())[:300]}. From {m.get('FromName') or m.get('FromEmail') or 'its sender'}: "
                               f"{str(m.get('Subject') or '')[:120]}")


# ...AND ONE THAT NO LONGER ANSWERS IS WITHDRAWN (the owner, 2026-11-06: corrected, the agent left its earlier draft standing under the newest
# turn as if it answered the correction): the agent takes it off the table itself, with why. Closed unsent like a superseded draft - its words
# kept under Close out's "Not sent", Bring it back still sends it - never deleted
def withdraw(store, tid: int, why: str, by: str, which='', keep: int = 0) -> dict:
    """Withdraw one unsent draft on the task, for `why`: `which` is its review id or who it was to; none means the reply draft (or the one
    unsent thing, when there is only one). {'ok': False, 'why': ...} when there is none, several match, or no reason was given.
    `keep`: a review never taken back - the new draft that `replaces` this one, which may be the same person's own slot."""
    from . import slots
    from .wrapup import WITHDRAWN
    why, which = ' '.join(str(why or '').split()), ' '.join(str(which or '').split()).casefold().removeprefix('rv')
    if not why: return {'ok': False, 'why': '`why` is empty - one line on what the newest message changed'}
    # ...SEVERAL BY THEIR IDS, as a bulk card is named to its agent ("rv1 + rv2 + ...", cardqueue.says): each taken back, one call for the card
    if re.fullmatch(r'\d+(?:\s*[,+]\s*(?:rv)?\d+)+', which):
        got = [(x, withdraw(store, tid, why, by, x, keep)) for x in dict.fromkeys(re.findall(r'\d+', which))]
        done, bad = [g['review_id'] for _, g in got if g.get('ok')], [f"rv{x}: {g.get('why')}" for x, g in got if not g.get('ok')]
        return {'ok': bool(done), 'review_id': done[0] if done else None, 'review_ids': done, **({'why': '; '.join(bad)[:600]} if bad else {})}
    left = [r for r in unsent(store, tid) if r['rid'] != keep]
    # ...NONE NAMED IS THE REPLY, PUT DOWN AS NOT NEEDED (one take-back tool, the card-tool design 2026-11-27): reply_not_needed was this call
    if not which and not keep and (any(r['kind'] in ('draft', 'draft_reply') for r in left) or not left): return not_needed(store, tid, why, by)
    if which.isdigit(): hit = [r for r in left if r['rid'] == int(which)]
    elif which: hit = [r for r in left if which in r['to'].casefold() or which in r['what'].casefold()]
    else: hit = left if len(left) == 1 and not left[0].get('handed') else []
    if len(hit) != 1:
        return {'ok': False, 'why': ('several match - ' if hit else 'name which one - ' if not which else f'nothing unsent matches {which!r} - ') +
                'give its review id: ' + '; '.join(f"{r['rid']}: {r['what']}" for r in (hit or left))}
    r = hit[0]
    # ...an act his press handed to its agent, dropped on his word, ends with that press (cardqueue.handed): the line behind it moves on
    if not (store.review_unhanded(r['rid'], 'closed_unsent', None, WITHDRAWN + why[:300]) if r.get('handed')
            else store.decide_review(r['rid'], 'closed_unsent', None, by, note=WITHDRAWN + why[:300])):
        return {'ok': False, 'why': 'that one is being sent or already went - it cannot be withdrawn'}
    if r['kind'] == slots.KIND and (sid := slots.of_review(store.get_review(r['rid']))): slots.mark(store, tid, sid, done=True, actor=by)
    back = '' if r['kind'] == 'action' else ' It is kept under Not sent - Bring it back still sends it.'
    store.add_comment(tid, by, 'agent', f"Withdrew {r['what']}: {why.rstrip('.')}.{back}")
    return {'ok': True, 'review_id': r['rid']}


def unsent(store, tid: int) -> list:
    """What the agent may still take back on task `tid`, newest first: its reply draft, its emails (slots), its posts and other proposals -
    each {rid, kind, to, what}. Never a close-out or what Taskuary's own ledger put on a skill (theirs, not the agent's), and never
    anything already sent. A skill the agent proposed, or lessons it added to one, is its own to take back (the owner, 2026-11-10) - and so
    is an act his press handed it that has not been done (cardqueue.handed: walk 7, "nothing unsent" held the X post's line for good)."""
    from . import cardqueue, proposals
    def gave(r):
        t = str(cardqueue._p(r).get('type') or '')
        return {'rid': r['ReviewId'], 'kind': 'action', 'handed': True, 'to': t,
                'what': f"the {proposals.POSTS[t]} post handed to the browser" if t in proposals.POSTS else 'the step handed to the browser'}
    out = [gave(r) for r in store._rows("SELECT * FROM review WHERE TaskId=? AND Kind='action' AND Status IN ('approved','edited') ORDER BY ReviewId DESC",
                                        (int(tid),)) if cardqueue.handed(r)]
    for rv in store._rows("SELECT * FROM review WHERE TaskId=? AND Status IN ('pending','held') AND DeliveryClaim IS NULL "
                          "AND IFNULL(DeliveryState,'')<>'sent' ORDER BY ReviewId DESC", (int(tid),)):
        k = rv.get('Kind')
        try: d = json.loads((rv.get('DraftText') if k == 'action' else rv.get('Deliver')) or '{}') or {}
        except (TypeError, ValueError): d = {}
        if not isinstance(d, dict): d = {}
        if k == 'action':
            if d.get('closeout') or d.get('action') in proposals.CLOSEOUT or d.get('block') or str(rv.get('Reason') or '').startswith('the workflow'): continue
            to, what = str(d.get('type') or d.get('action') or ''), f"the proposal ({' '.join(str(rv.get('Reason') or d.get('action')).split())[:160]})"
        elif k in ('draft', 'draft_reply', 'slot'):
            # ...one nobody has written is nothing set up: a reply owed at arrival was told to the agent as "ALSO SET UP AND NOT SENT" (the audit)
            if not str(rv.get('DraftText') or '').strip(): continue
            to =', '.join(d.get('to') or []) if isinstance(d.get('to'), list) else str(d.get('to') or '')
            if not to and rv.get('MessageId'): to = str((store.get_message(rv['MessageId']) or {}).get('FromEmail') or '')
            what = f"the {'email' if k == 'slot' else 'reply'}" + (f' to {to}' if to else '')
        else: continue
        out.append({'rid': rv['ReviewId'], 'kind': k, 'to': to, 'what': what, **({} if k == 'action' else {'text': rv.get('DraftText') or ''})})
    return out


def _settle_task_after_sent_reply(store, rv: dict, actor: str, was_sent: bool):
    """Reconcile task/agent state after its reviewed reply really left the machine."""
    task_id = rv.get('TaskId')
    if not task_id:
        return
    task = store.get_task(task_id)
    if not task:
        return

    kind = rv.get('Kind')
    if kind == 'action': return                        # a proposed action is not a reply
    if kind == 'slot':                                 # one of the task's emails: it ticks itself, and closes nothing
        from . import slots
        if was_sent: slots.settled(store, rv, True, actor)
        return
    # A free-standing draft can be reviewed for learning/editing without having a channel
    # destination. Only a confirmed channel send gets to finish a normal task.
    if not was_sent and task.get('Kind') != 'reply':
        return

    # A clarification is not completion: stop the blocked session and keep the task visibly
    # waiting for the person who has the missing fact.
    if kind == 'clarification':
        from . import terminal
        session = terminal.session_for(task_id)
        with store.outside(): stopped = bool(session and getattr(session, 'alive', False) and terminal.close(session.sid))
        if task.get('Status') not in ('done', 'dropped'):
            store.update_task(task_id, {'Status': 'waiting'}, actor)
        if stopped:
            store.add_comment(task_id, actor, 'human',
                              'Stopped the agent after sending the clarification; waiting for the sender.')
        return
    # SENDING IS NOT CLOSING (the owner, 2026-10-18: "sending and closing are two steps, never automatic"): the reply went
    # out and the task stays open - on the table with its receipt - until the owner's own Mark done (concierge.close_task).
    # It used to close here past a list of guards (an agent still on it, a newer message, a close-out or skill waiting).


def _carried(store, closeout: dict, reply: dict) -> bool:
    """Does the close-out itself carry this reply? A reply to a GitHub PR or issue IS a comment on it, so it goes WITH
    the merge/close the owner approved - not as a separate send that the GitHub card's replies switch refuses (the
    owner, 2026-09-27: "it should be close pr with message not separate section")."""
    to_mid = reply.get('AnswersMid') or reply.get('MessageId')      # the mail that asked, as _deliver_review sends it
    msg = store.get_message(to_mid) if to_mid else {}
    return str((msg or {}).get('Channel') or '').lower() == 'github'


def _post_with_closeout(store, closeout: dict, reply: dict, text: str, actor: str) -> dict:
    """Post the reply as the comment on the PR/issue the close-out just acted on, and file it as sent."""
    from . import github, proposals
    from .ci import _conn
    p = json.loads(closeout.get('DraftText') or '{}')
    if p.get('action') == 'merge_pr': repo, num = p['repo'], int(p['number'])
    else:
        m = proposals._ISSUE.search(str((store.get_task(closeout['TaskId']) or {}).get('SourceRef') or ''))
        if not m: return {'ok': False, 'send_error': 'no issue to comment on'}
        repo, num = m.group(1), int(m.group(2))
    body = (text or '').strip() or str(reply.get('DraftText') or '').strip()
    if not body: return {'ok': False, 'send_error': 'the reply is empty'}
    envelope = {'kind': 'closeout_comment', 'channel': 'github', 'to': [f'{repo}#{num}']}
    def post(snapshot):
        url = github.comment_issue(_conn(store, repo)['Secret'], repo, num, snapshot['body'])
        return {'channel': 'github', 'to': [f'{repo}#{num}'], 'url': url}
    verb = 'edit' if body != str(reply.get('DraftText') or '').strip() else 'approve'
    return _deliver_review(store, reply, body, verb, actor, f'posted on {repo}#{num} with the close-out',
                           envelope=envelope, send_fn=post)


# ...ONE OF A BULK CARD'S ROWS (bulkcard.run): its agent hears the whole run once, at its end - never once a row
def settle(store, rid, status, final, by, note=None, **kw) -> bool:
    """A CARD SETTLED BY NO PRESS ON IT - set aside, replaced, taken back, ended upstream, its task closed or folded away - BY THE PRESS'S OWN
    RULE (_pressed), in one write: its review decided (store.decide_review, as given), the call held at it answered with why, and where none
    waits its row reads answered. Nobody is woken: what came of it is its card's event, heard with its agent's next turn. -> was it decided."""
    from . import card, cardrow, presswait, proposals
    with store.one_write():
        if not store.decide_review(rid, status, final, by, note, **kw): return False
        if not (tid := (rv := store.get_review(rid) or {}).get('TaskId')): return True
        # ...a hook's held step waits on its card's token, which only a release ends (presswait.wait: a close, a fold or an upstream end left
        # it waiting at a decided card for good); an agent's own call reads the store as it stands (presswait.hold)
        why = proposals.passed_why(store, rv) if proposals.passed(rv) or card.closed_with(rv) else note
        presswait.release(proposals._draft(rv).get('wait'), presswait.DISMISSED, why or 'the chat moved past its card')
        if not presswait.holding(rid, (store, tid)): cardrow.answer(store, tid, rid)
    return True


def upstream(store, rv: dict, actor: str, note: str) -> bool:
    """Card `rv` settled by its item ending elsewhere (merged on GitHub) -> did a call wait at it. Its caller, where the task stays open, then lets
    his earlier presses it held back be told (told): they waited for a press that will never come."""
    from . import presswait
    held = presswait.holding(rv['ReviewId'], (store, rv['TaskId']))
    settle(store, rv['ReviewId'], 'no_reply', None, actor, note)
    return held


QUIET = contextvars.ContextVar('verdicts_quiet', default=False)


def yolo_pressed(rv: dict) -> bool:
    "Was card `rv` pressed for him (yolo), not by him - what he did not press says nothing about him (learning)."
    try: return bool((json.loads(rv.get('Auto') or 'null') or {}).get('yes'))
    except (ValueError, AttributeError): return False


def decide(store, rv: dict, verb_in: str, *a, **kw) -> dict:
    """_pressed, and a press that failed keeps its claim (pressing) until its agent's wake is decided (told): its card settles once,
    whole, with whether its agent was told (the code judge, 2026-12-03: kept before the wake, it lacked it for good)."""
    try: return _pressed(store, rv, verb_in, *a, **kw)
    finally:
        if (rid := rv.get('ReviewId')) in _TELLING:
            with _RUNNING_LOCK: _TELLING.discard(rid); _RUNNING.discard(rid)
            from . import presswait
            store._review_changed(rid); presswait.moved(store, rv.get('TaskId'), landed=not store.cx.in_transaction)
RAISE_WAIT = 5        # seconds a press waits for the call raising its card to finish filing it (chatlog.raising)
def _pressed(store, rv: dict, verb_in: str, *a, closes: bool = False, always: bool = False, **kw) -> dict:
    """_decide, and a press on a card whose call is gone wakes its agent once with what came of it (told).
    `closes`: Send and close - the task's close, through its one gate, as the send went (out['shut']).
    `always`: his "Always approve this step" on a routine's write card - it runs now, and that step of that routine as saved runs unpressed
    from then on (flow.grant). Other gates may offer a signed permission for a known target."""
    from .proposals import _draft
    from . import permissions
    fr = _draft(rv).get('flow_run') if always else None
    scope = permissions.verified(store, rv.get('TaskId'), _draft(rv)) if always and not fr else None
    if always and (verb_in != 'approve' or not scope and (not isinstance(fr, dict) or not fr.get('key'))):
        return {'ok': False, 'status': rv.get('Status'), 'sent': None, 'send_error': 'only a routine\'s own write step or a verified permission can be always approved - nothing was run'}
    # ...A LETTER FROM HIS OTHER PROFILE'S MAILBOX MOVES ITS TASK THERE AT HIS SEND (workstreams.moved_by, the owner's OK 2026-11-27): the move
    # first, as his picker makes it, so the send leaves as the moved task's; one refused before anything went puts it back
    # ...HIS PRESS IS ONE TRANSACTION (the owner, 2026-12-09: "it should be one no?"): what it decides, records and ticks lands at once - an act that
    # leaves the computer runs between its claim and its result, each on the record as it happens (store.outside); his agent is told after it
    from . import card, chatlog, cardrow, presswait, workstreams
    tid, rid = rv.get('TaskId'), rv.get('ReviewId')
    # ...A PRESS REACHES A CARD ONCE IT IS ON HIS SCREEN (locked rule 2; the blank-slate review, 2026-12-13): one its call is still raising has its
    # review but neither its row nor its waiter yet - pressed by its id in that beat it ran AND woke the agent, and the call answered too. The
    # beat is a call's own filing: the press waits it out, then is that call's answer, once
    if tid and rid and chatlog.raising(store, tid, rid):
        end = time.monotonic() + RAISE_WAIT
        while chatlog.raising(store, tid, rid) and time.monotonic() < end: time.sleep(.01)
        if chatlog.raising(store, tid, rid): return {'ok': False, 'status': rv.get('Status'), 'sent': None, 'send_error': 'its card is not on his screen yet - nothing was run'}
        rv = store.get_review(rid) or rv
    with store.one_write():
        # ...DOES A CALL OF ITS AGENT WAIT AT THE CARD AS HE PRESSES: read off its row, in the write that settles it (cardrow.answer, below)
        # ...ITS ROW READ ONCE for the press (design-gaps 3: five reads of it a press): who waits at it, and the write that answers it
        crow = cardrow.row(store, tid, rid) if tid and rid else None
        held = crow is not None and presswait.holding(rid, (store, tid), crow)
        was = workstreams.moved_by(store, rv, a[2] if len(a) > 2 else kw.get('actor', 'owner')) if verb_in in ('approve', 'edit') else None
        token = permissions.SAVING.set(bool(scope))
        try: out = _decide(store, rv, verb_in, *a, **kw)
        finally: permissions.SAVING.reset(token)
        if crow and verb_in in ('approve', 'edit', 'merge_anyway', 'close_pr') and out.get('ok') and (a[2] if len(a) > 2 else kw.get('actor', 'owner')) == 'owner':
            from . import gatewayhealth
            gatewayhealth.safe(gatewayhealth.pressed, tid, crow.get('Id'), rv)
        if was is not None and not out.get('ok') and out.get('delivery') not in ('failed', 'unknown', 'sent'): workstreams.set_task(store, int(rv['TaskId']), was, 'taskuary')
        if scope and out.get('ok') and not out.get('send_error') and not out.get('act_failed'):
            out['always'] = permissions.save(store, scope, a[2] if len(a) > 2 else kw.get('actor', 'owner'))
        elif fr and always and out.get('ok'):
            from . import flow
            out['always'] = flow.grant(store, fr, a[2] if len(a) > 2 else kw.get('actor', 'owner'), ran=True)
        # ...his yes on a proposed card is written down for the one rule (gate). A held act's own gate writes its own (perform)
        from . import gate, proposals
        # ...a connector call that then failed is his yes to that kind of thing all the same (the owner, 2026-12-28: "whoever brings up the cards should know
        # earlire approvals count") - never a merge: one refused for commits pushed since is read again, on his press
        if (out.get('ok') or out.get('act_failed') and proposals._action(rv) == 'run_tool') and rv.get('Kind') == 'action' and rv.get('TaskId') and verb_in in ('approve', 'edit'):
            if not scope and proposals._action(rv) not in proposals.HELD_ACTS:
                from . import yolo
                from .store import his_edit
                d = proposals._draft(rv)
                keys = [*([gate.card_key(d)] if out.get('ok') else []), *gate.like_yes(store, rv['TaskId'], d, rv['ReviewId'])]
                if (verb_in == 'approve' and not out.get('act_failed') and not out.get('send_error')
                        and (a[2] if len(a) > 2 else kw.get('actor', 'owner')) == 'owner'
                        and (a[0] if a else kw.get('final_text')) is None
                        and not (a[6] if len(a) > 6 else kw.get('fields')) and not his_edit(rv)
                        and not (json.loads(rv.get('Auto') or 'null') or {}).get('yes')
                        and (key := yolo.repeat_key(store, rv['TaskId'], d))):
                    from . import gatewayhealth
                    gatewayhealth.safe(gatewayhealth.approval, store, rv['TaskId'], key)
                    keys.append(key)
                gate.remember(store, rv['TaskId'], keys)
        # ...and a yes that WENT is recorded by Taskuary itself - the to-do its card does is ticked (card.went) - one of a bulk card's rows too
        went = verb_in in ('approve', 'edit', 'merge_anyway') and out.get('ok') and not out.get('send_error') and rv.get('TaskId')
        if went:
            try: card.went(store, rv)
            except Exception as e: logger.warning(f"rv{rv.get('ReviewId')}: it went, and its to-do was not ticked - {e}")
        held = held and not presswait.left(store, tid, rid)
        # ...and a card settled with no call at it - pressed and gone or failed, his no - reads answered from this write on: the wake below is its
        # once. One a call waits at is written by that call as it leaves with what came of it (presswait), a command his press started run to its end
        # (a row of a bulk run leaves it to the run's end, which tells its agent the whole: bulkcard.told)
        now = store.get_review(rid) if tid and rid and not held and not QUIET.get() else None
        if now and (now.get('Status') not in ('pending', 'held') or card.press_failed(now)): cardrow.answer(store, tid, rid, crow)
    # ...and what his edit or his no on words in his voice says about him is learned, as every verdict of his is (learning.from_card) - read once
    # his press is in
    if out.get('ok') and verb_in in ('approve', 'edit', 'reject') and (a[2] if len(a) > 2 else kw.get('actor', 'owner')) == 'owner' and rv.get('ReviewId') and not yolo_pressed(rv):
        from . import learning
        learning.from_card(store, rv['ReviewId'])
    # ...THE ONE RULE OF A PRESS AND ITS AGENT (the owner, 2026-12-09; told): a card a call of its agent waits on is that call's answer
    # (its row: waits) - nobody is woken; one whose call is gone wakes it once with what came of it, went or failed alike
    from . import demo, proposals, shellgate
    if QUIET.get() or not rv.get('TaskId'): return out
    actor = a[2] if len(a) > 2 else kw.get('actor', 'owner')
    yes = verb_in in ('approve', 'edit', 'merge_anyway')
    if went:
        # SEND AND CLOSE CLOSES BEFORE ITS AGENT IS TOLD (the agent walk, 2026-11-10): the close came a beat after the send, by the page's
        # own call - and by then the send had woken the agent parked on the task, so the gate found it working and kept the task open:
        # "Sent. Kept open: The agent session on it is still open", every time an agent had run. The owner said close: its agent, at
        # work or at rest, is stopped (concierge.close_after_send), never woken to be
        if closes and (out.get('reply') or {'ok': rv.get('Kind') != 'action'}).get('ok'):
            from . import concierge
            try: out['shut'] = concierge.close_after_send(store, rv['TaskId'], actor)
            except Exception as e: logger.warning(f"rv{rv.get('ReviewId')}: the send went, its close did not run - {e}")
        # ...where the agents are recordings (the demo) there is none to tell: the line one would say next is written instead - a wake there
        # ended the played Send on "No AI is connected" under a turn marked failed
        if demo.enabled(): demo.after_send(store, rv['TaskId']); return out
        if (out.get('shut') or {}).get('closed'): return out
    # ...a press that RAN AND FAILED - an act's error, a send that did not go or may have - never a refusal before it ran (stale, a blank,
    # already answered); his no is on its card and wakes nobody (the owner, 2026-11-26), told as his with its agent's next turn
    ran = went or (yes or verb_in == 'close_pr') and (out.get('act_failed') or out.get('delivery') in ('failed', 'unknown'))
    done = ran or verb_in in ('copy', 'reject', 'no_reply', 'close_pr') and out.get('ok')
    # ...a held step's own road tells its agent (shellgate.perform, browsergate.perform), a held turn's steps once for all (approve_steps)
    if not done or demo.enabled() or shellgate._batch.get() is not None or went and proposals._action(rv) in proposals.HELD_ACTS: return out
    try:
        if told(store, rv, actor, held) and not went: out['told'] = True
    except Exception as e: logger.warning(f"rv{rv.get('ReviewId')}: its agent was not told what came of the press - {e}")
    return out


YES = ('approved', 'edited', 'sent')
def told(store, rv: dict, actor: str = 'owner', held: bool = False) -> str:
    """HIS PRESS ON A CARD WHOSE CALL IS GONE WAKES ITS AGENT ONCE, WITH WHAT CAME OF IT (the owner, 2026-12-09) - a restart, its process ended,
    its turn over: the card's own event (events.card), a yes that went and one that failed alike, as the call would have been answered. A card
    a call still waits at is that call's answer, and one no call of an agent raised (cardqueue.own: mail's reply, his own, a routine's)
    never had a call: nobody is woken. No turn starts under a card that still waits (general.to_agent): the press that leaves none waiting -
    a set's last tab, the last card in line, his no among them - starts the one turn, told every press not yet heard; his no alone wakes
    nobody. What came in under the card (ingest.asked: kept by the box while it waited) is heard then too, as mail is - `held`, a call
    waited at the card as he pressed, it is that mail alone: the agent's next turn, behind the one his press let go on.
    -> 'told' / 'woke' / 'started' / ''."""
    from . import card, cardqueue, events, general, presswait
    tid, rid = int(rv['TaskId']), int(rv['ReviewId'])
    # ...a card of the task still waits (the one just pressed may stand with its failure): nothing starts under it, and nothing more is read
    if not cardqueue.row_over(store, tid, [rid]): return ''
    if held or presswait.holding(rid, (store, tid)): return general.to_agent(store, tid, '', actor, event=True) if events.came_under(store, tid) else ''
    # ...the cards whose newest state no turn was handed yet (the task's events past its cursor): his yes on them, went or failed, is what is owed
    new = sorted({int(e['rid']) for e in events.pending(store, tid) if e['kind'] == 'card' and e.get('rid')})
    rs = store._rows(f"SELECT * FROM review WHERE TaskId=? AND ReviewId IN ({','.join('?' * len(new))}) ORDER BY ReviewId", (tid, *new)) if new else []
    woke = lambda r: store._one("SELECT 1 AS x FROM audit WHERE EntityType='review' AND EntityId=? AND Action=? AND CreatedAt>=?", (r['ReviewId'], general.TOLD, r.get('DecidedAt') or ''))
    owed = [r for r in rs if (r.get('Status') in YES or r.get('Status') == 'copied' or card.failed(r) or card.press_failed(r)) and cardqueue.own(r) and not woke(r)]
    if not owed: return general.to_agent(store, tid, '', actor, pressed=True) if events.came_under(store, tid) else ''
    def heard(how):
        for r in owed: store.audit('review', int(r['ReviewId']), general.TOLD, actor, 'system', {'task': tid, 'how': how})
    got = general.to_agent(store, tid, '', actor, heard=heard, pressed=True, start=True)
    if got: card.told_failed(store, owed)
    return got


def _reply_waiting(store, tid):
    "The task's newest reply still waiting for a Send - never an act or one of its emails."
    return store._one("SELECT * FROM review WHERE TaskId=? AND Status='pending' AND Kind NOT IN ('action','slot') ORDER BY ReviewId DESC LIMIT 1", (tid,))


def in_words(got, n: int = 300) -> str:
    """What an act gave back, in words for its agent (the owner, 2026-11-11: the agent was handed the raw JSON, a path under his home in it):
    each plain value by its name, a file by its name alone, anything nested left out."""
    from pathlib import PurePosixPath, PureWindowsPath
    if not isinstance(got, dict): return ' '.join(str(got or '').split())[:n]
    if got.get('sourceId') and got.get('busy'):
        return 'Run did not start. The task was busy. No new result was produced.'[:n]
    if got.get('after_turn'): return 'It starts by itself as this turn ends. Nothing has run yet.'[:n]
    if got.get('sourceId') and got.get('queued'):
        return 'Run requested. Completion has not been confirmed.'[:n]
    name = lambda v: next((P(v).name for P in (PureWindowsPath, PurePosixPath) if isinstance(v, str) and P(v).is_absolute()), v)
    # ...AND A TOOL'S ROWS AS THE LINKS IN THEM, never the rows (the owner's live post, 2026-11-18): a connector's output came as a JSON string,
    # and the agent was handed its ids and account names whole - a note its provider's safety check then refused, and every turn after it
    # ...AND ROWS WITH NO LINK AS WHAT THE SYSTEM ANSWERED (a run_system write): its first row's own plain fields, never left out for "1 row"
    def rows(v):
        try: j = json.loads(v) if isinstance(v, str) and v.strip()[:1] in '[{' else None
        except ValueError: j = None
        if j is None: return v
        found = []
        def walk(o):
            if isinstance(o, dict): [walk(x) for x in o.values()]
            elif isinstance(o, list): [walk(x) for x in o]
            elif isinstance(o, str) and o.startswith(('http://', 'https://')) and o not in found: found.append(o)
        walk(j)
        first = j[0] if isinstance(j, list) and j and isinstance(j[0], dict) else j if isinstance(j, dict) else {}
        return ' '.join(found) or '; '.join(f'{k} {x}' for k, x in first.items() if isinstance(x, (str, int, float)) and not isinstance(x, bool) and str(x).strip())
    # ...and where the act's link is named (proposals._ran's `link`), that one line stands for its raw address and its rows
    skip = ('url', 'output') if got.get('link') else ()
    return ', '.join(f"{str(k).replace('_', ' ')}: {' '.join(str(name(w)).split())}" for k, v in got.items()
                     if k not in skip and isinstance(v, (str, int, float)) and not isinstance(v, bool) and str(w := rows(v)).strip())[:n]


def _went_to(store, rv: dict, attempted: dict, sent: dict) -> list:
    "Whom a send went to, as its card says it (outbound.review_envelope over the envelope it went out on, and its receipt) - one answer for the card, the line and the agent."
    from .outbound import review_envelope
    try: to = review_envelope(store, {**rv, 'DeliveryEnvelope': json.dumps({'envelope': attempted.get('envelope') or {}}), 'DeliveryReceipt': json.dumps(sent, default=str)}).get('to') or []
    except Exception: return []
    return [to] if isinstance(to, str) else list(to)


# ONE HOLD, WHOEVER CALLS (design round 2, 2026-11-18): a routine run's agent used the draft tool, "and this run sent it before you could approve
# it" - the hold hung on what the act was called. Every send and act goes through this door, and a yes no person pressed here sends or runs
# nothing - save a routine's email to what the owner saved into the routine: himself, or an address in its own saved words (his Save was that
# press; one its agent or an earlier step chose is not - flow._draft keeps that one for his Send the same way)
UNPRESSED = ('routine', 'workflow', 'agent', 'assistant')
HELD = "it waits for the owner's press - nothing was sent"
ADDRESS = re.compile(r"[\w.+'-]+@[\w-]+(?:\.[\w-]+)+")
def unpressed(actor) -> bool: return str(actor or '').split(':')[0].strip().lower() in UNPRESSED


def saved_for(store, rv: dict) -> bool:
    "Every recipient, including copies, must be allowed by this routine's email settings."
    from . import workflows
    env, task = _envelope(rv), store.get_task(rv.get('TaskId')) if rv.get('TaskId') else None
    src = workflows.source_of(store, task) if rv.get('Kind') != 'action' else None
    who = [str(x).strip().lower() for k in ('to', 'cc', 'bcc') for x in (env.get(k) or []) if str(x).strip()]
    if not src or not who: return False
    cfg = workflows.cfg_of(src)
    if workflows.ask_of(cfg) or workflows.trigger_of(task) == 'mail' or env.get('channel', 'email') != 'email': return False
    ok = workflows.automatic_recipients(store, cfg)
    return all(x in ok for x in who)


def _decide(store, rv: dict, verb_in: str, final_text: str = None, note: str = None,
           actor: str = 'owner', cc: list = None, reply_text: str = None, anyway: bool = False, fields: dict = None,
           bcc: list = None, subject: str = None, signature_art=None) -> dict:
    """Land one verdict on a pending review.

    `cc` loops somebody in on this answer. Replies get the list chosen at approval; a new outbound
    email starts with the list deliberately saved in its delivery envelope, which remains visible
    and editable on the task.

    `reply_text` on a close-out is ONE press for the task's last two acts (the owner, 2026-09-27: "shouldn't we
    combine this? meaning reply on close?"): the merge/close runs first, and only when it succeeded does the task's
    pending reply go out with this text - a refused merge sends nothing. Each lands through its own verdict below."""
    from . import outbound
    reviewed = rv
    store.recover_review_deliveries(rv['ReviewId'])
    rv = store.get_review(rv['ReviewId']) or rv
    if rv.get('DeliveryClaim'): return _delivery_busy(store, rv['ReviewId'])
    # A PRESS THAT CARRIES NO WORDS OF ITS OWN SENDS HIS (store.hold_review_edit): pressed on the rail, the phone or by the Assistant, a card he
    # had edited on the task went as its agent wrote it. Never over a send already attempted, whose saved text is what is checked
    from .store import his_edit
    if verb_in in ('approve', 'edit') and rv.get('DeliveryState') not in ('unknown', 'sending') and (mine := his_edit(rv)):
        if final_text is None: final_text = mine.get('text')
        if rv.get('Kind') == 'action' and fields is None: fields = mine.get('fields') or mine.get('words') or ({'answers': mine['answers']} if mine.get('answers') else None)
        cc, bcc, subject = (mine.get(k) if v is None else v for k, v in (('cc', cc), ('bcc', bcc), ('subject', subject)))
    # A CARD THE CONVERSATION MOVED PAST presses nothing, from any page or phone however stale (proposals.move_on, the owner 2026-11-10)
    from . import proposals
    # ...but HIS TRY AGAIN on a card whose press failed where a second try could get past it (proposals.retryable): it waits again, once,
    # and is pressed as any card is - with the words he left on it
    if verb_in == 'approve' and proposals.retryable(store, rv) and (again := store.review_try_again(rv['ReviewId'])):
        # ...on the new card at the chat's foot where the chat moved past this one (store.review_try_again): the card he pressed it on is that one
        rv, reviewed = store.get_review(again), reviewed if again == rv['ReviewId'] else store.get_review(again)
        if final_text is None: final_text = his_edit(rv).get('text')
        if fields is None: fields = his_edit(rv).get('fields') or his_edit(rv).get('words')
    # ...nor one it moved past that no agent has heard yet (written_past): greyed on every surface from the moment the input came
    # ...refused with the one sentence its greyed card reads (passed_why, 2026-11-17), never a fixed "set aside when you moved on"
    if proposals.passed(rv) or rv.get('Status') == 'pending' and rv.get('TaskId') and rv['ReviewId'] in proposals.written_past(store, rv['TaskId']):
        return {'ok': False, 'status': rv['Status'], 'sent': None, 'passed': True, 'send_error': proposals.passed_why(store, rv) or 'Nothing was done - it is over.'}
    if unpressed(actor) and verb_in in ('approve', 'edit', 'merge_anyway', 'close_pr') and (
            cc is not None or bcc is not None or not saved_for(store, rv)):
        return {'ok': False, 'status': rv.get('Status'), 'sent': None, 'held': True, 'send_error': HELD}
    if rv.get('Status') == 'pending' and verb_in in ('approve', 'edit', 'copy'):
        if (any(reviewed.get(k) != rv.get(k) for k in ('DraftText', 'ContextRevision', 'Stale', 'TaskId', 'MessageId', 'AnswersMid', 'Kind'))
                or content_envelope(reviewed) != content_envelope(rv)):
            return _delivery_busy(store, rv['ReviewId'])
    # ONE CLOSE OUT, WHICHEVER CARD IT WAS PRESSED ON (the owner, 2026-09-27): the phone and the walk put the task's REPLY
    # on the table, and its yes sent the reply alone - on GitHub with replies off a dead end, and never the merge
    if (verb_in in ('approve', 'edit') and reply_text is None and rv.get('Kind') not in ('action', 'clarification', 'slot')
            and rv.get('TaskId') and str(rv.get('Status') or 'pending') == 'pending'
            and rv.get('DeliveryState') not in ('unknown', 'sending')):
        from . import proposals
        from .card import pending as pending_card
        co = pending_card(store, rv['TaskId'], 'closeout')
        # ...the reply riding with every line of its envelope he left: its Bcc and subject too, never its Cc alone
        if co: return decide(store, co, 'approve', None, note, actor, cc,
                             reply_text=final_text if (final_text or '').strip() else '', bcc=bcc, subject=subject, signature_art=signature_art)
    if reply_text is not None and rv.get('Kind') == 'action' and verb_in in ('approve', 'edit', 'close_pr', 'merge_anyway'):
        out = decide(store, rv, verb_in, final_text, note, actor)
        if not out.get('ok') or not rv.get('TaskId'): return out
        if reply := _reply_waiting(store, rv['TaskId']):
            sent =(_post_with_closeout(store, rv, reply, reply_text, actor) if _carried(store, rv, reply)
                    else decide(store, reply, 'approve', reply_text, None, actor, cc, bcc=bcc, subject=subject, signature_art=signature_art))
            out['reply'] = sent
            if not sent.get('ok'): out['send_error'] = f"Done on GitHub, but the reply was not sent: {sent.get('send_error') or 'it was refused'}"
        return out
    rid = rv['ReviewId']
    # A verdict lands ONCE. There was no guard at all, so "approve" typed and the Approve button
    # clicked - or one double click - sent the same mail twice (2026-09-03).
    if str(rv.get('Status') or 'pending') != 'pending':
        return {'ok': False, 'status': rv.get('Status'), 'sent': None, 'already': True,
                'send_error': f"this one was {already(rv)}"}
    if verb_in == 'copy':
        from . import capabilities, card
        # Only the desk's primary Copy on a Teams draft can settle it. No delivery or task close.
        if (actor != 'owner' or rv.get('Kind') == 'action' or rv.get('Batch') or card.doubt(rv)
                or not (final_text or '').strip() or capabilities.draft_channel(store, rv).lower() != 'teams'
                or 'copy' not in card.presses(store, rv)):
            return {'ok': False, 'status': 'pending', 'send_error': 'This card is no longer available for a Teams copy. Refresh the task.'}
        if not store.decide_review(rid, 'copied', final_text, actor, was=('pending',)): return _delivery_busy(store, rid)
        store.audit('review', rid, 'copy', actor)
        return {'ok': True, 'status': 'copied', 'sent': None, 'send_error': None}
    # ...and approving an EMPTY draft sent nothing, marked the review approved and closed the task
    # anyway: the person never got an answer and nothing was left in the pipe to say so.
    # ...and an email to a name nobody has resolved to an address goes nowhere: the provider is never handed a bare name
    # (a chat message's recipient is a chat id, never an address - slots.KINDS)
    if verb_in in ('approve', 'edit') and rv.get('Kind') == 'slot' and (_envelope(rv).get('channel') or 'email') == 'email' \
            and (bad := [str(x) for x in (_envelope(rv).get('to') or ['']) if '@' not in str(x)]):
        return {'ok': False, 'status': 'pending', 'sent': None,
                'send_error': (f"{', '.join(repr(x) for x in bad)} is not an email address - fix it with Change, or drop it" if any(bad)
                               else 'this email has no address yet - the agent fills it with --to, or drop it')}
    # A CALENDAR ANSWER NEEDS NO WORDS (calwrite.py): its note is optional, and an emptied box is "no note", never the line it held
    cal = _envelope(rv).get('kind') == 'calendar'
    if verb_in in ('approve', 'edit') and not cal and not (final_text or '').strip() and not (rv.get('DraftText') or '').strip():
        return {'ok': False, 'status': 'pending', 'sent': None, 'empty': True,
                'send_error': 'there is no draft to send - write the reply (or let the AI draft it) and approve that'}
    # the draft is checked against the thread AS IT IS NOW before anything leaves (PW-055): a stale mark, or an
    # inbound message set that moved since the draft was pinned, refuses the send here - the Review button and
    # the phone road land through this one door, so neither can send yesterday's wording
    if (verb_in in ('approve', 'edit') and rv.get('Kind') != 'action' and rv.get('TaskId')
            and rv.get('DeliveryState') not in ('unknown', 'sending')):
        rv, moved, _latest = stands(store, rv)
        if moved:
            if not rv.get('Stale'): store.mark_review_stale(rid)
            return {'ok': False, 'status': 'pending', 'sent': None, 'stale': True,
                    'send_error': 'New messages arrived after this draft was written - nothing was sent. '
                                  f"Press {buttons.label('redraft')} for one written from the latest message, then {buttons.label('approve')}."}
    # Close without sending (PW-145): the owner's own word that no reply will go out - the unsent draft stays,
    # the closure and its reason are recorded, the reply obligation ends, and nothing here ever reads as Sent
    if verb_in == 'close_unsent' and rv.get('Kind') == 'slot':
        # one of the task's emails not sent: THAT email is dropped, the task is not closed (slots.settled)
        if not store.decide_review(rid, 'closed_unsent', rv.get('DraftText'), actor, str(note or '').strip() or 'not sent'): return _delivery_busy(store, rid)
        from . import slots
        slots.settled(store, rv, False, actor)
        return {'ok': True, 'status': 'closed_unsent', 'sent': None, 'send_error': None}
    if verb_in == 'close_unsent':
        why = str(note or '').strip() or (outbound.send_block(store, (store.get_message(rv['MessageId']) or {}).get('Channel')) if rv.get('MessageId') else '') or 'the owner chose not to send a reply'
        if not store.decide_review(rid, 'closed_unsent', rv.get('DraftText'), actor, why): return _delivery_busy(store, rid)
        if rv.get('TaskId'):
            store.add_comment(rv['TaskId'], actor, 'human', f'Closed without sending - no reply went out: {why}. The unsent draft is kept on the review.')
            # Close without sending IS Mark done (the owner, 2026-09-24): the one close, whoever opened a session on it
            from . import concierge
            concierge.close_task(store, rv['TaskId'], actor)
        store.audit('review', rid, 'close_unsent', actor, detail={'why': why[:200]})
        return {'ok': True, 'status': 'closed_unsent', 'sent': None, 'send_error': None}
    # ONE approve: if the text differs from the draft, it was edited - no need to declare it
    if verb_in in ('approve', 'edit'):
        # WHAT GOES IS THE BOX, WHOLE (rule 11; the owner, 2026-12-11: "email signs like posts"): his saved signature is a fact its agent is given
        # (signatures.told), so nothing is signed, cut or swapped here - a box holding only his signature is his words, never "empty" for the draft
        final = final_text if (final_text or '').strip() or (cal and final_text is not None) else rv.get('DraftText')
        verb = 'edit' if str(final or '').strip() != str(_drafted(rv) or '').strip() else 'approve'
    else:
        final, verb = None, verb_in
    # a PROPOSAL is not a draft reply: approving it RUNS the action the agent asked for
    # (proposals.execute re-validates - the approval never grants the permission), and
    # nothing is ever sent to a sender for it
    if verb in ('close_pr', 'merge_anyway') and rv.get('Kind') != 'action':
        return {'ok': False, 'status': 'pending', 'sent': None, 'send_error': 'only a pull request close-out can be closed or merged that way'}
    if rv.get('Kind') == 'action':
        from . import card, proposals
        if verb in ('approve', 'edit', 'merge_anyway', 'close_pr') and card.execution(rv) == 'unknown':
            return {'ok': False, 'status': rv['Status'], 'sent': None, 'send_error': card.CHECK_OUTCOME}
        # ...A HELD STEP ITS AGENT IS STILL WORKING BESIDE is not run beside it, and not failed (shellgate.mid_turn): his press is QUEUED, the card
        # working, and runs once that turn ends (after_turn) - it answered "press it again once its turn has ended", a press that left nothing
        # happening (locked rule 2). ...a read let in runs nothing in that folder, so it never waits on the turn (readgate)
        if verb in ('approve', 'edit') and proposals._action(rv) == 'shell_act' and (p_ := json.loads(rv.get('DraftText') or '{}') or {}).get('command'):
            from . import shellgate
            from . import presswait          # ...a call that waits for this press is the turn: his press is what it waits on
            # ...and a turn that stands at a card works in no folder: nothing to wait out (presswait.hold)
            if not presswait.live(p_.get('wait')) and _OVER.get() != rv['TaskId'] and shellgate.mid_turn(store, rv['TaskId'], p_.get('sid')) and not presswait.holding(at=(store, rv['TaskId'])):
                return _queue(store, rv, verb, final_text, actor, fields)
        # ...AN ACT ON A NETWORK NOT CONNECTED runs nothing (the walk, 2026-11-18): Post to LinkedIn on a card never connected went out to LinkedIn
        # and came back in developer words, the card set aside. Refused before it runs, in the card's own Connect words; the card waits with its Connect
        from . import outbound
        if verb in ('approve', 'edit') and (fix := outbound.review_connect(store, rv)):
            return {'ok': False, 'status': 'pending', 'sent': None, 'connect': fix,
                    'send_error': f"{fix['says']} - press {fix['label']} on this card first. Nothing was sent."}
        if not _claim_act(store, rid): return _act_busy(store, rid)   # every verb: a No over a running Yes would mark a merged pull request rejected
        runs = verb in ('approve', 'edit', 'merge_anyway', 'close_pr')
        # ...AND LET GO HOWEVER THE PRESS ENDS, from the moment it is claimed: a raise between the claim and the act left it held for good, and
        # every later press of that card answered "already being done" with nothing running (a dead end)
        try:
            began = None
            if runs:
                began = store.audit('review', rid, ACT_STARTED, actor)      # ...and written down before it runs, so a restart under it is known (cut_acts)
                # ...AND SAID ON ITS CARD AS IT STARTS (eval round 2, both engines: a held Submit pressed after a restart opened its page again first,
                # and its card stood lit 18 s until the act came back): the claim is the card's `pressed` (card.state_of), told to every surface now
                store._review_changed(rid)
            if verb == 'close_pr':
                from . import sink
                try: out = sink.out('close_pr', proposals._draft(rv), lambda: proposals.close_pr(store, rv, actor), rv)
                except Exception as e:
                    store.add_comment(rv['TaskId'], 'taskuary', 'agent', f'Closing the pull request did not go: {_said(e)}')   # Taskuary's line, never his
                    _TELLING.add(rid); store.review_act_failed(rid, str(e), actor)
                    store.decide_review(rid, 'superseded', None, actor, proposals.FAILED_NOTE)       # ...over, and its agent's again, as any act that failed
                    return {'ok': False, 'status': (store.get_review(rid) or {}).get('Status') or 'pending', 'sent': None, 'send_error': str(e)[:300], 'act_failed': True}
                if not store.decide_review(rid, 'rejected', None, actor, 'closed the pull request without merging'): return _delivery_busy(store, rid)
                proposals.settle(store, rv, 'close_pr', actor)
                return {'ok': True, 'status': 'rejected', 'sent': None, 'send_error': None, 'result': out}
            if verb in ('approve', 'edit', 'merge_anyway'):
                try:
                    out = proposals.execute(store, rv, actor, final, skip_checks=verb == 'merge_anyway', fields=fields, began=began)
                except Exception as e:
                    if getattr(e, 'unconfirmed', False):
                        from . import cardqueue
                        # A held step of a post shares its parent's single Check action.
                        parent_id = proposals._draft(rv).get('card')
                        parent = store.get_review(parent_id) if parent_id else None
                        if (parent and parent['TaskId'] == rv['TaskId'] and cardqueue.handed(parent)
                                and proposals.is_post(cardqueue._pressed(parent))):
                            store.review_post(parent_id, cardqueue.NOT_SEEN, was=cardqueue.OUT)
                        # Only a post owns Check. Settle the step on the existing failed-action path;
                        # keep the attempted marker across restarts and never offer another submission.
                        receipt = proposals.receipt(rv, final, {'unconfirmed': True}, fields)
                        if not store.decide_review(rid, 'superseded', receipt, actor, proposals.FAILED_NOTE):
                            return _delivery_busy(store, rid)
                        store.review_act_failed(rid, str(e), actor)
                        return {'ok': False, 'status': 'superseded', 'delivery': 'unknown', 'sent': None,
                                'send_error': str(e), 'act_failed': True}
                    store.add_comment(rv['TaskId'], 'taskuary', 'agent', f'It did not go: {_said(e)}')
                    # ...A FAILURE A SECOND TRY COULD GET PAST IS HIS TO TRY AGAIN, ONCE (the owner, 2026-11-26: Try again only where a retry
                    # would work - a timeout, the far side down or over its limit; what it refused is its agent's to get round): the failed
                    # card keeps his words and lights Try again (proposals.retryable). The try that fails too is over, as any other failure
                    ran = getattr(e, 'ran', False) and not (isinstance(e, proposals.ChecksRed) and e.offers)       # ...one with a way on of its own on the card waits
                    # ...AND ONE ITS CONNECTION REFUSED (a 401: the token expired, walk 28) is past once he reconnects: its connection reads
                    # signed out (connectorcatalog.signed_out), so the card draws Connect beside its Try again (server: the cards' `connect`)
                    from .say import turned_away
                    auth, cid = ran and turned_away(e), str(proposals._draft(rv).get('connector_id') or '')
                    if auth and cid.isdigit(): store.touch_connector(int(cid), error=str(e) if turned_away(RuntimeError(str(e))) else f'401 Unauthorized - {e}')
                    again = ran and (proposals.passing(e) or auth) and not rv.get('ActRetry')
                    _TELLING.add(rid); store.review_act_failed(rid, str(e), actor, retry=again)     # the card says it after a reload, and its agent hears it (told)
                    if again and proposals.left(rv, final, fields):
                        typed = str(final or '').strip()
                        store.hold_review_edit(rid, {**his_edit(rv), **({'text': typed} if typed and not typed.startswith('{') else {}), **({'fields': fields} if fields else {})})
                    # ...AND IS OVER (the owner, 2026-11-16: no Try again): what the agent set up failed and is its again - the card keeps
                    # the error, the agent is woken with it (decide) and sets up what goes next. A close-out's too: left out (2026-11-16), a
                    # merge GitHub refused stood as a card that waits, and its agent's next step waited behind it for good (the owner, 2026-12-27). A
                    # refusal before it ran (the owner's own edit, a switch off, ChecksRed) has its own way on: those still wait
                    # ...WITH HIS WORDS ON IT (the owner, 2026-11-26: a post he had edited failed, and its card read as the agent wrote it):
                    # what he pressed is what the card keeps, and what its agent is told failed (cardqueue._words)
                    # ...AND A TAB'S IS OVER EITHER WAY (locked rule 3: a tab that cannot finish on its card moves on to its agent at once):
                    # refused before it ran - his Try again met a connection now signed out - it is handed on, so its card no longer waits
                    from . import cardqueue
                    if ran or cardqueue.is_tab(store, rv):
                        store.decide_review(rid, 'superseded', proposals.left(rv, final, fields), actor, proposals.FAILED_NOTE)
                    return {'ok': False, 'status': (store.get_review(rid) or {}).get('Status') or 'pending', 'sent': None, 'send_error': str(e)[:300], 'act_failed': True,
                            **({'retry': True} if again else {}),
                            **({'offers': e.offers, 'refused': True} if isinstance(e, proposals.ChecksRed) else {}),
                            # a grant the token lacks (github.Refused.needs): the owner's to add - a retry only repeats it
                            **({'needs': e.needs} if getattr(e, 'needs', '') else {})}
                if not store.decide_review(rid, VERB2STATUS['approve'], proposals.receipt(rv, final, out, fields), actor, note): return _delivery_busy(store, rid)
                from . import ledger
                try:
                    if not out.get('execution'): ledger.went(store, rid, out)
                except Exception as e: logger.warning(f'review {rid}: the act ran, and was not written to the ledger - {e}')
                proposals.settle(store, rv, 'approve' if verb == 'merge_anyway' else verb, actor)   # runs only the act: the task stays open
                from . import batch
                batch.went(store, rv, actor)
                proposals.go_on(store, rv, out)                         # ...and a routine's run that stopped for this yes goes on, now that it is recorded
                return {'ok': True, 'status': 'approved', 'sent': None, 'send_error': None, 'result': out}
            if not store.decide_review(rid, VERB2STATUS[verb], None, actor, note): return _delivery_busy(store, rid)
            store.add_comment(rv['TaskId'], actor, 'human', f'Proposal {VERB2STATUS[verb]} - nothing was done.')
            proposals.settle(store, rv, verb, actor)
            return {'ok': True, 'status': VERB2STATUS[verb], 'sent': None, 'send_error': None}
        finally:
            if rid not in _TELLING:
                from . import presswait
                # ...its press is over: the call held at its card looks now - and again once his one transaction has landed, where this is inside
                # it (item 5 of the design review, 2026-12-13: woken before the commit, the call read the card still pending and slept to its timeout)
                _RUNNING.discard(rid); presswait.moved(store, rv.get('TaskId'), landed=not store.cx.in_transaction)
            if runs: store.audit('review', rid, ACT_ENDED, actor)
    deliver = _envelope(rv)
    if (final or (cal and verb in ('approve', 'edit'))) and (rv.get('MessageId') or deliver):
        result = _deliver_review(store, rv, final, verb, actor, note, cc, anyway=anyway, bcc=bcc, subject=subject, signature_art=signature_art)
        if not result.get('ok') or result.get('send_error'): return result
        sent, send_err = result.get('sent'), None
        # A confirmed edit still teaches the owner's voice below.
    else:
        if not store.decide_review(rid, VERB2STATUS[verb], final, actor, note): return _delivery_busy(store, rid)
        if final:
            store._exec("UPDATE review SET DeliveryState='not_required' WHERE ReviewId=?", (rid,))
        sent, send_err = None, None
        result = None
    if deliver.get('kind') == 'zoho_invoice' and verb in ('reject', 'no_reply') and deliver.get('item_id'):
        from . import invoice_workflow
        invoice_workflow.mark_skipped(store, int(deliver['item_id']))
    if rv.get('Kind') == 'slot' and verb in ('reject', 'no_reply'):
        from . import slots
        slots.settled(store, rv, False, actor)
    elif verb == 'no_reply' and rv.get('TaskId'):
        # the owner's word that nothing goes back IS Mark done - the one close, whoever opened a session on it
        from . import concierge
        concierge.close_task(store, rv['TaskId'], actor)
        promotion_ended(store, rv['TaskId'], note or 'he said no reply is needed')
    # a clarification stops the blocked terminal and leaves the task waiting; any other answer leaves it open for Mark done
    if result is None and verb in ('approve', 'edit') and rv.get('TaskId') and not send_err:
        _settle_task_after_sent_reply(store, rv, actor, False)
    store.audit('review', rid, verb, actor, detail={'kind': rv.get('Kind'), 'sent': bool(sent)})
    # ...A CORRECTION TEACHES BY THE BACKGROUND REFLECTION: his verdict is one of his episodes (episodes.own_verdicts - the draft against what
    # went, his note), which learning.reflect reads; the press asks no model (the code judge, 2026-12-03: a Dismiss built one). An EDIT's note is
    # about the wording: STYLE.md takes it (PW-061), never from a draft to someone in a PERSONAL workstream (the owner, 2026-11-01)
    if verb == 'edit' and note and not cal:
        from .episodes import personal
        if not personal(store, {'tid': rv.get('TaskId')}, (store.get_message(rv['MessageId']) if rv.get('MessageId') else None) or {}):
            from . import responder
            try: responder.style_feedback(store, note, actor)
            except Exception as e: logger.warning(f'style feedback not saved: {e}')
    return result or {'ok': True, 'status': VERB2STATUS[verb], 'sent': sent, 'send_error': None}
