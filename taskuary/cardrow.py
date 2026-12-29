"""THE ONE STORED FACT OF A HELD CALL, ON ITS CARD'S ROW (docs/plans/card-core-verdict.md; the owner, 2026-12-10: "I need this built once and
for all. No more looping."): which call raised the card (`Body.call`, the key of that call's step) and whether that call still waits at it -
`Held` = waits | answered | gone, with the id of the process whose thread waits (`Boot`).

Three writers, all plain code: the raise (raised: with the card's row, as it is filed), the press (answer: with the review's settling),
startup (boot: every `waits` of an older process is `gone`). Every reader asks the row: the press ("is my answer a call's?" - holding), the
header, rail, phone and chat (waiting: the card row that waits on him, the one state), the wake of a press no call waits on (answer's
gone -> answered, once, on the row). presswait keeps the waiter - a thread on an Event - and no truth."""
import json, uuid

WAITS, ANSWERED, GONE = 'waits', 'answered', 'gone'
BOOT = [uuid.uuid4().hex]         # this process: a `waits` written by another is nobody's wait (reboot)


def _poke(store, tid):
    from . import chatlog; chatlog._poke(store, tid)        # ...the chat reads Held (serve): its readers are told
def key(rid) -> str:
    "The row key of the card review `rid` is drawn as: its own, or the landing question's ('land:...' as given)."
    return rid if isinstance(rid, str) and not rid.isdigit() else f'r:{int(rid)}'


def row(store, tid, rid) -> dict | None:
    "The card row review `rid` of task `tid` stands on: its own, else the card of many (`rids`) it is a row of."
    with store.lock:
        r = store.cx.execute("SELECT * FROM chatlog WHERE TaskId=? AND Key=?", (int(tid), key(rid))).fetchone()
        if not r and not isinstance(rid, str):
            r = store.cx.execute("SELECT c.* FROM chatlog c, json_each(c.Body, '$.rids') j WHERE c.TaskId=? AND c.Kind='card' AND j.value=? "
                                 "ORDER BY c.Id DESC LIMIT 1", (int(tid), int(rid))).fetchone()
    return dict(r) if r else None


# A CARD OF MANY IS ONE CALL'S ROWS (agenttools._many: their `Batch`, and the `Form` the call chose - `items` the list, `networks` tabs): who is
# on it, which of the two it is and how its run stands are asked HERE by every surface, never worked out again from what the rows hold
TABS = 'tabs'
RUNNING, CANCELLING, STOPPED, FINISHED = 'running', 'cancelling', 'stopped', 'finished'
def members(store, batch) -> list:
    "The rows of the card of many `batch`, in the order its call gave them."
    return store._rows('SELECT * FROM review WHERE Batch=? ORDER BY ReviewId', (str(batch),)) if batch else []


def tabs(rows) -> bool:
    "Is the card of `rows` a tab each (its call's `networks`), not the list with one press (its `items`)? As the call filed it."
    return bool(rows) and all(r.get('Batch') and r.get('Form') == TABS for r in rows)


def run(store, tid, rid) -> dict:
    """The run of the list card whose first row is review `rid`, off its card's row: {} never pressed, else {state: running | cancelling |
    stopped | finished, boot}. One a process that is gone left under way reads stopped (startup writes it so: cut)."""
    got = (json.loads(r['Body'] or '{}').get('run') or {}) if (r := row(store, tid, rid)) else {}
    return {**got, 'state': STOPPED} if got.get('state') in (RUNNING, CANCELLING) and got.get('boot') != BOOT[0] else got


def run_set(store, tid, rid, state: str, mine=None) -> str:
    """That card's run reads `state` from here on -> the run's id, '' where nothing was written. `mine`: only while it is still run `mine` of this
    process - what is left of a run a restart cut, or of one a newer press took over, writes nothing."""
    with store.lock:
        if not (r := row(store, tid, rid)): return ''
        b = json.loads(r['Body'] or '{}'); old = b.get('run') or {}
        if mine is not None and (old.get('id') != mine or old.get('boot') != BOOT[0]): return ''
        # Stop may have read running just before this same worker finished.
        if mine is not None and state == CANCELLING and old.get('state') != RUNNING: return ''
        b['run'] = {'state': state, 'boot': BOOT[0], 'id': mine or uuid.uuid4().hex[:8]}
        store._exec('UPDATE chatlog SET Body=?, Rev=Rev+1 WHERE Id=?', (json.dumps(b, default=str), r['Id']))      # ...a write every read of the task's cards sees (store._writes)
    return b['run']['id']


def running(store, tid) -> set:
    "The cards of many on task `tid` whose run is under way in this process: their Batch keys, in one read."
    return {r['b'] for r in store._rows("SELECT json_extract(Body, '$.batch') AS b FROM chatlog WHERE TaskId=? AND Kind='card' AND json_extract(Body, '$.run.state') IN (?, ?) "
                                        "AND json_extract(Body, '$.run.boot')=?", (int(tid), RUNNING, CANCELLING, BOOT[0]))}


def cut(store) -> list:
    "Startup: every run an older process left under way reads stopped, written once -> [(its task, its card's first review)]."
    out = []
    with store.lock:
        for r in store.cx.execute("SELECT * FROM chatlog WHERE Kind='card' AND json_extract(Body, '$.run.state') IN (?, ?)", (RUNNING, CANCELLING)).fetchall():
            b = json.loads(r['Body'] or '{}')
            if b['run'].get('boot') == BOOT[0]: continue
            b['run'] = {'state': STOPPED, 'boot': BOOT[0]}          # ...no run's any more: what is left of the cut one writes nothing (run_set's `mine`)
            store._exec('UPDATE chatlog SET Body=?, Rev=Rev+1 WHERE Id=?', (json.dumps(b, default=str), r['Id'])); out.append((r['TaskId'], b.get('review')))
    return out


def raised(store, tid, rid, call=None) -> bool:
    """The call whose step is `call` raised the card of review `rid` and waits at it: written on the card's row, which must stand (the raise
    puts it first, in the same write). -> was it written."""
    with store.lock:
        if not (r := row(store, tid, rid)): return False
        b = json.loads(r['Body'] or '{}')
        if call and not b.get('call'): b['call'] = b['after'] = call      # ...it stands after its call, by key: no clock
        store.cx.execute('UPDATE chatlog SET Body=?, Held=?, Boot=?, Rev=Rev+1 WHERE Id=?', (json.dumps(b, default=str), WAITS, BOOT[0], r['Id']))
        store.cx.commit()
    return True


ASKED, RECEIVED, UNREAD = 'card_tool_asked', 'card_tool_received', 'card_tool_unread'

def asked(store, tid, rids, ask: str, *, waits=True) -> None:
    "Keep a call's complete review list even if its chat rows are promoted or removed."
    from . import conversation
    if ids := sorted({r for r in rids if isinstance(r, int)}):
        store.audit('task', int(tid), ASKED, 'taskuary', 'system', {'ask': ask, 'rids': ids, 'waits': waits, 'turn': conversation.turn_mark(store, tid)})
    from . import presswait; presswait.moved(store, tid)


def retry(store, tid, ask: str) -> list:
    "The latest matching call, if its complete reply has not gone back to its caller."
    got = store._one("SELECT Id, Detail FROM audit WHERE EntityType='task' AND EntityId=? AND Action=? "
                     "AND json_extract(Detail, '$.ask')=? ORDER BY Id DESC LIMIT 1", (int(tid), ASKED, ask))
    if not got: return []
    from . import card
    detail = json.loads(got['Detail']); rids = detail['rids']
    if not any((r := store.get_review(rid)) and r['Status'] in ('pending', 'held') and not card.press_failed(r) for rid in rids):
        # ...all settled: its answer again, but never over what he, or a message, asked since - the same call is then a new one, with its own card
        marks = ','.join('?' * len(rids))
        if not detail.get('waits') or store._one(
                "SELECT Id FROM event WHERE TaskId=? AND Kind IN ('said','message') AND Id>(SELECT IFNULL(MAX(Id), 0) FROM event WHERE TaskId=? AND Kind='card' "
                f"AND json_extract(Body, '$.rid') IN ({marks})) LIMIT 1", (int(tid), int(tid), *rids)): return []
        # ...and one whose press failed, asked for again in a later turn, is no lost answer - that turn opened with the failure: the same words are
        # its new card (2026-12-29: the failed one was handed back, greyed under the agent's words, and nothing was left to press)
        from . import conversation
        if any(card.press_failed(r) for r in map(store.get_review, rids) if r) and detail.get('turn') != conversation.turn_mark(store, tid): return []
    last = store._one("SELECT Action FROM audit WHERE EntityType='review' AND EntityId=? AND Action IN (?,?) AND Id>? ORDER BY Id DESC LIMIT 1",
                      (rids[0], RECEIVED, UNREAD, got['Id']))
    if last and last['Action'] == RECEIVED: return []
    return rids


def received(store, rids) -> None:
    "The held tool reply made it back to its caller."
    store.audit('review', min(rids), RECEIVED, 'taskuary', 'system')
def unread(store, rids) -> None:
    "...or it did not, as its caller said after: the same call made again gets that answer again, never a second card (retry)."
    store.audit('review', min(rids), UNREAD, 'taskuary', 'system')


def held(store, tid, rid, r=...) -> str | None:
    """What the row says of the call that raised card `rid`: waits (this process's), gone (an older one's, or its wait ended), answered - None:
    no call raised it. `r`: its row as a press already read it (verdicts._pressed reads it once)."""
    if not (r := row(store, tid, rid) if r is ... else r) or not r.get('Held'): return None
    return GONE if r['Held'] == WAITS and r.get('Boot') != BOOT[0] else r['Held']


def holding(store, tid, rid, r=...) -> bool:
    "Does a call wait at card `rid` now? His press is then that call's answer, and nobody is woken for it."
    return held(store, tid, rid, r) == WAITS


def answer(store, tid, rid, r=...) -> str | None:
    """His press (or his no, his line, a take-back) settles card `rid`: its row reads answered, in the write that settles its review. -> what it
    read before: waits - the call at it hears what came of it; gone - no call waits, its agent is woken ONCE (this write is that once);
    None or answered - nobody is told again. `r`: its row as the press read it - written only while it still reads so, else read again."""
    with store.lock:
        for r in (r, ...):
            if r is ...: r = row(store, tid, rid)
            if (was := held(store, tid, rid, r)) not in (WAITS, GONE): return was
            if store.cx.execute('UPDATE chatlog SET Held=?, Rev=Rev+1 WHERE Id=? AND Held=?', (ANSWERED, r['Id'], r['Held'])).rowcount: break
        store.cx.commit(); _poke(store, tid)
    return was


def gone(store, tid, rid) -> None:
    "The call that waited at card `rid` is over with no press (its session ended, it gave up): the card stays lit, its press wakes the agent once."
    with store.lock:
        if (r := row(store, tid, rid)) and r.get('Held') == WAITS:
            store.cx.execute('UPDATE chatlog SET Held=?, Rev=Rev+1 WHERE Id=?', (GONE, r['Id'])); store.cx.commit()
            _poke(store, tid)


def boot(store) -> None:
    "Startup: no thread of an older process waits anywhere - every `waits` it wrote reads gone (the card stays lit; locked rules 3 and 7)."
    with store.lock:
        store.cx.execute('UPDATE chatlog SET Held=?, Rev=Rev+1 WHERE Held=? AND IFNULL(Boot, "") != ?', (GONE, WAITS, BOOT[0]))
        store.cx.execute("UPDATE chatlog SET State='working' WHERE Kind='turn' AND State='needs_him'"); store.cx.commit()      # ...an older build's mirror of this row on its turn's


def reboot(store=None) -> None:
    "The process started again (the tests' restart): a new boot id, and `store`'s older waits marked gone."
    BOOT[0] = uuid.uuid4().hex
    if store is not None: boot(store)


def tried(body: dict) -> bool:
    """Did his press on this card run and not go (its row's `tried`, written by the write that kept the failure - chatlog.settle_rows)? It stays his,
    with its error and its Try again, and holds nothing: what its agent says of it and the next card stand under it. Kept for good: pressed again,
    what stands under it stays drawn. A step handed to him on the card is a press still owed."""
    return bool(body.get('tried')) and body.get('step') is None
def drawn(store, tid) -> list:
    "Every pending card row on his screen of task `tid`, the newest first: the one to press, and each he pressed that did not go (tried)."
    with store.lock: return store._rows("SELECT * FROM chatlog WHERE TaskId=? AND Kind='card' AND State='pending' AND View IS NULL ORDER BY Id DESC", (int(tid),))
def due(store, tid, row=None) -> dict | None:
    "The card the next one waits behind: the newest pending card row of task `tid` he has not pressed (tried). `row`: one a caller read under its lock."
    rows = ([row] if row else []) + drawn(store, tid)
    return next((dict(r) for r in rows if not tried(json.loads(r['Body'] or '{}'))), None)
def waiting(store, tid) -> dict | None:
    """THE CARD THAT WAITS ON HIM IN TASK `tid`'S CHAT - THE ONE STATE the header, the rail, the phone and the chat read: the pending card row,
    not settled. What settles it - his press, his no, his line that moves the chat past it - writes its State in that write (chatlog.settle_rows),
    so a line of his heard late, filed under a card raised after he typed it, passes nothing. None where none waits. Its `Held` says whether a call waits at it."""
    # ...on the writer, by the store's one read (store._rows): asked again inside one answer - a walk's move asked it nine times - it is the row
    # it read until a write touches the chat log
    with store.lock:
        r = store._one("SELECT * FROM chatlog WHERE TaskId=? AND Kind='card' AND State='pending' AND View IS NULL ORDER BY Id DESC LIMIT 1", (int(tid),))
    return dict(r) if r else None
