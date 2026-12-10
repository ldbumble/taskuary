"""THE ONE STORED FACT OF A HELD CALL, ON ITS CARD'S ROW (docs/plans/card-core-verdict.md; the owner, 2026-12-10: "I need this built once and
for all. No more looping."): which call raised the card (`Body.call`, the key of that call's step) and whether that call still waits at it -
`Held` = waits | answered | gone, with the id of the process whose thread waits (`Boot`).

Three writers, all plain code: the raise (raised: with the card's row, as it is filed), the press (answer: with the review's settling),
startup (boot: every `waits` of an older process is `gone`). Every reader asks the row: the press ("is my answer a call's?" - holding), the
header, rail, phone and chat (waiting: the card row that waits on him, the one state), the wake of a press no call waits on (answer's
gone -> answered, once, on the row). presswait keeps the waiter - a thread on an Event - and no truth."""
import json, uuid
from . import turnend            # ...the turn's row is this row's mirror (turnend.mirror), written by the same writers

WAITS, ANSWERED, GONE = 'waits', 'answered', 'gone'
BOOT = [uuid.uuid4().hex]         # this process: a `waits` written by another is nobody's wait (reboot)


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


def held(store, tid, rid) -> str | None:
    "What the row says of the call that raised card `rid`: waits (this process's), gone (an older one's, or its wait ended), answered - None: no call raised it."
    if not (r := row(store, tid, rid)) or not r.get('Held'): return None
    return GONE if r['Held'] == WAITS and r.get('Boot') != BOOT[0] else r['Held']


def holding(store, tid, rid) -> bool:
    "Does a call wait at card `rid` now? His press is then that call's answer, and nobody is woken for it."
    return held(store, tid, rid) == WAITS


def answer(store, tid, rid) -> str | None:
    """His press (or his no, his line, a take-back) settles card `rid`: its row reads answered, in the write that settles its review. -> what it
    read before: waits - the call at it hears what came of it; gone - no call waits, its agent is woken ONCE (this write is that once);
    None or answered - nobody is told again."""
    with store.lock:
        if (was := held(store, tid, rid)) in (WAITS, GONE):
            store.cx.execute('UPDATE chatlog SET Held=?, Rev=Rev+1 WHERE Id=?', (ANSWERED, row(store, tid, rid)['Id'])); store.cx.commit()
            turnend.mirror(store, tid)
    return was


def gone(store, tid, rid) -> None:
    "The call that waited at card `rid` is over with no press (its session ended, it gave up): the card stays lit, its press wakes the agent once."
    with store.lock:
        if (r := row(store, tid, rid)) and r.get('Held') == WAITS:
            store.cx.execute('UPDATE chatlog SET Held=?, Rev=Rev+1 WHERE Id=?', (GONE, r['Id'])); store.cx.commit()
            turnend.mirror(store, tid)


def boot(store) -> None:
    "Startup: no thread of an older process waits anywhere - every `waits` it wrote reads gone (the card stays lit; locked rules 3 and 7)."
    with store.lock:
        store.cx.execute('UPDATE chatlog SET Held=?, Rev=Rev+1 WHERE Held=? AND IFNULL(Boot, "") != ?', (GONE, WAITS, BOOT[0])); store.cx.commit()


def reboot(store=None) -> None:
    "The process started again (the tests' restart): a new boot id, and `store`'s older waits marked gone."
    BOOT[0] = uuid.uuid4().hex
    if store is not None: boot(store)


HIS = ('line', 'press')
def waiting(store, tid) -> dict | None:
    """THE CARD THAT WAITS ON HIM IN TASK `tid`'S CHAT - THE ONE STATE the header, the rail, the phone and the chat read: the pending card row,
    not settled, no line or press of his after it. None where none waits. Its `Held` says whether a call waits at it."""
    with store.lock:
        r = store.cx.execute(f"SELECT c.* FROM chatlog c WHERE c.TaskId=? AND c.Kind='card' AND c.State='pending' AND c.View IS NULL AND NOT EXISTS "
                             f"(SELECT 1 FROM chatlog l WHERE l.TaskId=c.TaskId AND l.Parent IS NULL AND l.Kind IN ({','.join('?' * len(HIS))}) "
                             f"AND l.Id>c.Id) ORDER BY c.Id DESC LIMIT 1", (int(tid), *HIS)).fetchone()
    return dict(r) if r else None
