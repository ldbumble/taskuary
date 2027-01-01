"""Deterministic display revisions for the legacy funnel payload.

This is a freshness seam, not another inventory or selection model.  Callers hand
it items the funnel already selected; it only fingerprints the complete local facts
those cards can render.  It never allocates processing identities or changes state.
"""
from __future__ import annotations

import contextlib
import copy
import hashlib
import json
import re
import threading
import weakref

from . import lanes
from .timewords import back_in   # noqa: F401 - when a For later row comes back - the phone and lookups read it from here


_ITEM_SCHEMA = "taskuary.funnel.presentation.v1"
_PILE_SCHEMA = "taskuary.funnel.display.v1"
_SELF_FIELDS = {"presentation_revision"}
_TRANSIENT_PILE_FIELDS = {"rev", "display_revision", "events", "captured_at", "generated_at", "live_seq"}


_ATOMIC = frozenset({str, int, float, bool, type(None), bytes})


def detach(value, memo=None):
    """``copy.deepcopy`` for the JSON trees a pile is made of, at a quarter of its cost. A pile read
    detached a 3 MB pile four times, and deepcopy's per-node dispatch was the largest single cost of
    every read on a big mailbox (2026-10-20). Same result: a sub-object shared in the source stays
    shared in the copy (the memo), and anything that is not a plain dict, list or scalar goes through
    deepcopy itself with the same memo."""
    return _detach(value, {} if memo is None else memo)


def _detach(o, memo):
    t = type(o)
    if t in _ATOMIC: return o
    i = id(o)
    if i in memo: return memo[i]
    if t is dict:
        y = memo[i] = {}
        for k, v in o.items(): y[k if type(k) in _ATOMIC else _detach(k, memo)] = v if type(v) in _ATOMIC else _detach(v, memo)
        return y
    if t is list:
        y = memo[i] = []
        y.extend(v if type(v) in _ATOMIC else _detach(v, memo) for v in o)
        return y
    return copy.deepcopy(o, memo)


def _canonical(value) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _digest(value) -> str:
    return hashlib.sha256(_canonical(value).encode("utf-8")).hexdigest()


def item_revision(item: dict, backing: dict) -> str:
    """Hash one detached card and its exact display backing.

    The copies this used to take bought nothing - ``json.dumps`` does not mutate what it
    serializes - and they were most of the cost of the walk: 480 000 ``deepcopy`` calls and a third
    of the 3.5 seconds every Next press took on the owner's own store (measured 2026-09-17, 352
    cards). The hash is byte-for-byte the one the copies produced.
    """
    if not isinstance(item, dict):
        raise TypeError("funnel presentation items must be dictionaries")
    if not isinstance(backing, dict):
        raise TypeError("funnel presentation backing must be a dictionary")
    clean = {key: value for key, value in item.items() if key not in _SELF_FIELDS}
    return _digest({"schema": _ITEM_SCHEMA, "item": clean, "backing": backing})


def display_revision(payload: dict) -> str:
    """Hash every repeatable display field while excluding transient event delivery.

    Key presence remains significant, so a request with ``current: null`` differs
    from a response for which no Current lookup was requested.
    """
    if not isinstance(payload, dict):
        raise TypeError("funnel presentation payload must be a dictionary")
    stable = {key: value for key, value in payload.items()
              if key not in _TRANSIENT_PILE_FIELDS}
    return _digest({"schema": _PILE_SCHEMA, "payload": stable})


# A RAIL READ SAYS ONLY WHAT MOVED (speed A1, the owner's GO 2026-11-29): every press and every 5-minute read sent the whole rail - ~1 MB on a
# full home - for a press that moved one row. Each rail as sent is kept by its display_revision; a page that names the one it holds (`since`)
# is answered with what differs from it, which it applies to what it holds (website/src/funnelPile.js applyRail). The rail is still built
# whole, by its one road - this only says it shorter. A revision not kept (a restart, another tab's many reads) is answered whole.
# ...AND A TASK'S CHAT THE SAME WAY (chatlog.stamp; the judge, round 3: a changed poll sent the whole chat): its rows by `id`, applied by the
# page's one applySince
KEEP = 8                                    # rails kept a store: two tabs, each with a read in flight, and room
SPACES = 64                                 # the chats kept a store, the newest read: one per task a page has open
_SENT = weakref.WeakKeyDictionary()         # store -> {'rail' | ('chat', tid): {its revision: what was sent}, oldest first}
_SENT_LOCK = threading.Lock()


def _keyed(old: list, new: list, key) -> dict | None:
    """`new` said against `old`: the rows whose content differs, by key, and - only where the keys moved - their order, as runs of old
    positions [start, n] with a key alone where a row is new or moved. None when a key is missing or repeated: that list goes whole."""
    ok, nk = [key(o) for o in old], [key(o) for o in new]
    if None in ok or None in nk or len(set(ok)) < len(ok) or len(set(nk)) < len(nk): return None
    at, was = {k: i for i, k in enumerate(ok)}, dict(zip(ok, old))
    out = {'rows': {k: o for k, o in zip(nk, new) if k not in was or was[k] != o}}
    if ok == nk: return out
    order = []
    for k in nk:
        i = at.get(k)
        if i is None: order.append(k)
        elif order and isinstance(order[-1], list) and sum(order[-1]) == i: order[-1][1] += 1
        else: order.append([i, 1])
    return {**out, 'order': order}


def _row_key(o): return o.get('key') if isinstance(o, dict) else None
def _tail_key(o): return o[0] if isinstance(o, list) and o else None
_MISSING = object()


def since(store, rail: dict, rev: str | None = None, space='rail', field='display_revision', key=None, transient=None) -> dict:
    """The rail as sent to a page holding `rev`: whole when it holds none this store kept; else {'since': rev, 'same': <nothing moved>,
    'set': fields that differ, 'drop': fields gone, 'items' / 'tail': rows that differ (_keyed)}. `rail` is kept for the next read.
    A task's chat is said the same way: `space` ('chat', tid), named by `field` 'rev', its rows by `key` (their id)."""
    now, key, transient = rail.get(field), key or _row_key, _TRANSIENT_PILE_FIELDS if transient is None else transient
    if not now: return rail
    with _SENT_LOCK:
        books = _SENT.setdefault(store, {})
        book = books.pop(space, None) or {}; books[space] = book
        for k in [k for k in books if k != 'rail'][:-SPACES]: books.pop(k, None)
        base = book.get(rev) if rev else None
        book.pop(now, None); book[now] = rail
        for k in list(book)[:-KEEP]: book.pop(k, None)
    if base is None: return rail
    out, put = {'since': rev, field: now, 'same': rev == now}, {}
    for k, v in rail.items():
        # ...the read's own stamps always: the page's copy of a revision may be an earlier read of it than the one kept here
        if k in transient or k == field:
            if k != field: put[k] = v
            continue
        # ...and the same revision is the same rows and words (display_revision)
        if out['same'] or (b := base.get(k, _MISSING)) == v: continue
        if k == 'items' and isinstance(b, list) and isinstance(v, list) and (d := _keyed(b, v, key)) is not None: out['items'] = d
        elif (k == 'fyi_tail' and isinstance(b, dict) and isinstance(v, dict) and {**b, 'rows': None} == {**v, 'rows': None}
              and (d := _keyed(b.get('rows') or [], v.get('rows') or [], _tail_key)) is not None): out['tail'] = d
        else: put[k] = v
    return {**out, 'set': put, 'drop': sorted(k for k in {*base, *transient} if k not in rail)}


def _ids(item: dict) -> dict[str, set]:
    ids = {"message": set(), "task": set(), "review": set(), "idea": set()}
    for value in [item, *(item.get("items") or [])]:
        if not isinstance(value, dict):
            continue
        for name, field in (("message", "mid"), ("task", "tid"),
                            ("review", "rid"), ("idea", "idea")):
            if value.get(field) is not None:
                ids[name].add(value[field])
    return ids


def _children(item: dict) -> list[dict]:
    """Nested FYI cards are presentation envelopes; other business lists are not."""
    values = item.get("items")
    if not isinstance(values, list):
        return []
    return [value for value in values
            if isinstance(value, dict) and all(field in value for field in ("key", "kind", "lane"))]


def _row_order(row: dict):
    """A deterministic order for rows of ONE table, without encoding each of them as JSON.

    Every row here comes from a single ``SELECT *`` of a table whose first column is its key, so that value alone orders them - spelled
    as the whole row was before it, which wrote out every body and chat line of a cold rail to compare two ids (2026-12-31).
    """
    return repr(next(iter(row.values()), None)) + ","


def _rows(cur, table: str, column: str, values) -> list[dict]:
    values = sorted(set(values), key=lambda value: (str(type(value)), str(value)))
    if not values or cur is None:
        return []
    out = []
    for offset in range(0, len(values), 400):
        part = values[offset:offset + 400]
        rows = cur.execute(
            f'SELECT * FROM {table} WHERE {column} IN ({",".join("?" for _ in part)})', part
        ).fetchall()
        out.extend(dict(row) for row in rows)
    return sorted(out, key=_row_order)


@contextlib.contextmanager
def _snapshot_cursor(store):
    # a reader connection of its own where the store has one: stamping a cold pile's cards held the writer's lock for
    # seconds, and every other request waited on it (2026-10-21)
    read = getattr(store, "_snapshot_read", None) or getattr(store, "_processing_read", None)
    if callable(read):
        with read() as cur:
            yield cur
        return
    cx, lock = getattr(store, "cx", None), getattr(store, "lock", None)
    if cx is None or lock is None:
        yield None
        return
    with lock:
        cur = cx.cursor()
        try:
            yield cur
        finally:
            cur.close()


def _backing_one(cur, item: dict) -> dict:
    """The per-card road: ~9 queries for one card. Kept as the SPECIFICATION of ``_backings``,
    which must return exactly this for every card; the test holds them equal."""
    ids = _ids(item)

    # Reviews can introduce their message/task after the card was first created.
    reviews = _rows(cur, "review", "ReviewId", ids["review"])
    ids["message"].update(row.get("MessageId") for row in reviews if row.get("MessageId") is not None)
    ids["task"].update(row.get("TaskId") for row in reviews if row.get("TaskId") is not None)

    # A message can acquire a task without changing the legacy card key.  Once it
    # does, the whole exact task membership is what CombinedTaskText renders.
    messages = _rows(cur, "message", "MessageId", ids["message"])
    ids["task"].update(row.get("TaskId") for row in messages if row.get("TaskId") is not None)
    tasks = _rows(cur, "task", "TaskId", ids["task"])
    members = _rows(cur, "message", "TaskId", ids["task"])
    # Grouped cards render the task's explicit members, not an entire Teams/WhatsApp
    # room.  Conversation expansion is only the taskless review freshness seam used
    # by /api/reviews to derive Stale/Latest*.
    conversations = _rows(cur, "message", "ConversationId", [
        row.get("ConversationId") for row in messages if row.get("ConversationId")
    ] if not ids["task"] else [])
    all_messages = {row.get("MessageId"): row for row in [*messages, *members, *conversations]}
    messages = sorted(all_messages.values(), key=_row_order)
    message_ids = [row["MessageId"] for row in messages if row.get("MessageId") is not None]

    # Drafts are loaded from /api/reviews and may be task- or message-linked.
    by_task = _rows(cur, "review", "TaskId", ids["task"])
    by_message = _rows(cur, "review", "MessageId", message_ids)
    review_rows = {row.get("ReviewId"): row for row in [*reviews, *by_task, *by_message]}

    reply_card = item.get("kind") in ("review", "action") or bool(ids["review"])
    github_capabilities = []
    for row in _rows(cur, "connector", "Type", ["github"] if reply_card else []):
        try:
            config = json.loads(row.get("ConfigJson") or "{}")
        except (TypeError, ValueError, json.JSONDecodeError):
            config = {}
        if not isinstance(config, dict):
            config = {}
        github_capabilities.append({
            "connector_id": row.get("ConnectorId"),
            "active": bool(row.get("Active")),
            "reply_comments": bool(config.get("reply_comments")),
        })

    return {
        "messages": messages,
        "tasks": tasks,
        "reviews": sorted(review_rows.values(), key=_row_order),
        "attachments": _rows(cur, "attachment", "MessageId", message_ids),
        "comments": _rows(cur, "comment", "TaskId", ids["task"]),
        "runs": _rows(cur, "run", "TaskId", ids["task"]),
        "waitroom": _rows(cur, "waitroom", "TaskId", ids["task"]),
        "ideas": _rows(cur, "idea", "IdeaId", ids["idea"]),
        "reply_settings": _rows(cur, "setting", "Name", ["reply_channels"] if reply_card else []),
        "github_reply_capabilities": github_capabilities,
        "funnel_state": _rows(cur, "funnel_state", "Key", [
            value.get("key") for value in [item, *(item.get("items") or [])]
            if isinstance(value, dict) and value.get("key")
        ]),
    }




def _backings(cur, items: list[dict]) -> dict[int, dict]:
    """The display backing of every card at once: one query per table for the union of their
    ids, sliced back per card - instead of the ~9 queries ``_backing_one`` makes per card. A stamp
    of 356 cards was ~3,200 queries and 0.34 s on the owner's store, and a press of Next stamps
    the pile several times (measured 2026-09-17). Keyed by ``id(item)``: a card dict has no other
    stable identity here.

    Every backing is byte-for-byte what ``_backing_one`` returns for the same card - the stages
    run in the same order with the same dependencies (reviews name messages and tasks, messages
    name tasks, only a taskless card expands its conversations), and every list is sorted by the
    same ``_row_order`` that ``_rows`` sorts by. ``_backing_one`` stays as the specification and
    the test holds the two equal.
    """
    state = {id(item): {"item": item, "ids": _ids(item)} for item in items}

    def union(name):
        return {value for st in state.values() for value in st["ids"][name]}

    def index(rows, column):
        out: dict = {}
        for row in rows:
            out.setdefault(row.get(column), []).append(row)
        return out

    def pick(idx, keys):
        return sorted((row for key in set(keys) for row in idx.get(key, ())), key=_row_order)

    # Reviews can introduce their message/task after the card was first created.
    review_by_id = index(_rows(cur, "review", "ReviewId", union("review")), "ReviewId")
    for st in state.values():
        st["reviews"] = pick(review_by_id, st["ids"]["review"])
        st["ids"]["message"].update(row.get("MessageId") for row in st["reviews"] if row.get("MessageId") is not None)
        st["ids"]["task"].update(row.get("TaskId") for row in st["reviews"] if row.get("TaskId") is not None)
    # A message can acquire a task without changing the legacy card key.
    message_by_id = index(_rows(cur, "message", "MessageId", union("message")), "MessageId")
    for st in state.values():
        st["messages"] = pick(message_by_id, st["ids"]["message"])
        st["ids"]["task"].update(row.get("TaskId") for row in st["messages"] if row.get("TaskId") is not None)
    task_by_id = index(_rows(cur, "task", "TaskId", union("task")), "TaskId")
    member_by_task = index(_rows(cur, "message", "TaskId", union("task")), "TaskId")
    # Conversation expansion is only the taskless review freshness seam.
    conversation_ids = {row.get("ConversationId") for st in state.values() if not st["ids"]["task"]
                        for row in st["messages"] if row.get("ConversationId")}
    conversation_by_id = index(_rows(cur, "message", "ConversationId", conversation_ids), "ConversationId")
    for st in state.values():
        ids = st["ids"]
        st["tasks"] = pick(task_by_id, ids["task"])
        members = pick(member_by_task, ids["task"])
        conversations = [] if ids["task"] else pick(
            conversation_by_id, [row.get("ConversationId") for row in st["messages"] if row.get("ConversationId")])
        all_messages = {row.get("MessageId"): row for row in [*st["messages"], *members, *conversations]}
        st["messages"] = sorted(all_messages.values(), key=_row_order)
        st["message_ids"] = [row["MessageId"] for row in st["messages"] if row.get("MessageId") is not None]
    # Drafts may be task- or message-linked.
    all_message_ids = {mid for st in state.values() for mid in st["message_ids"]}
    review_by_task = index(_rows(cur, "review", "TaskId", union("task")), "TaskId")
    review_by_message = index(_rows(cur, "review", "MessageId", all_message_ids), "MessageId")
    attachment_by_message = index(_rows(cur, "attachment", "MessageId", all_message_ids), "MessageId")
    comment_by_task = index(_rows(cur, "comment", "TaskId", union("task")), "TaskId")
    run_by_task = index(_rows(cur, "run", "TaskId", union("task")), "TaskId")
    waitroom_by_task = index(_rows(cur, "waitroom", "TaskId", union("task")), "TaskId")
    idea_by_id = index(_rows(cur, "idea", "IdeaId", union("idea")), "IdeaId")
    keys_of = {sid: [value.get("key") for value in [st["item"], *(st["item"].get("items") or [])]
                     if isinstance(value, dict) and value.get("key")] for sid, st in state.items()}
    funnel_by_key = index(_rows(cur, "funnel_state", "Key", {k for keys in keys_of.values() for k in keys}), "Key")
    reply_cards = {sid for sid, st in state.items()
                   if st["item"].get("kind") in ("review", "action") or bool(st["ids"]["review"])}
    github_capabilities = []
    for row in _rows(cur, "connector", "Type", ["github"] if reply_cards else []):
        try:
            config = json.loads(row.get("ConfigJson") or "{}")
        except (TypeError, ValueError, json.JSONDecodeError):
            config = {}
        if not isinstance(config, dict):
            config = {}
        github_capabilities.append({
            "connector_id": row.get("ConnectorId"),
            "active": bool(row.get("Active")),
            "reply_comments": bool(config.get("reply_comments")),
        })
    reply_settings = _rows(cur, "setting", "Name", ["reply_channels"] if reply_cards else [])
    out = {}
    for sid, st in state.items():
        ids, reply_card = st["ids"], sid in reply_cards
        review_rows = {row.get("ReviewId"): row for row in [
            *st["reviews"], *pick(review_by_task, ids["task"]), *pick(review_by_message, st["message_ids"])]}
        out[sid] = {
            "messages": st["messages"],
            "tasks": st["tasks"],
            "reviews": sorted(review_rows.values(), key=_row_order),
            "attachments": pick(attachment_by_message, st["message_ids"]),
            "comments": pick(comment_by_task, ids["task"]),
            "runs": pick(run_by_task, ids["task"]),
            "waitroom": pick(waitroom_by_task, ids["task"]),
            "ideas": pick(idea_by_id, ids["idea"]),
            "reply_settings": list(reply_settings) if reply_card else [],
            "github_reply_capabilities": list(github_capabilities) if reply_card else [],
            "funnel_state": pick(funnel_by_key, keys_of[sid]),
        }
    return out




# ---- the stamps made since the last write anywhere (design D, 2026-09-17) -------------------------
# A card's stamp is a pure function of the card and its backing rows, and the backing rows can only
# have changed if SOMETHING was written: every table the backing reads carries a dirty trigger
# (processing_rail.DIRTY_ROWS - message, task, review, attachment, comment, run, waitroom, idea,
# connector, funnel_state; the setting reply_channels is in PROCESSING_DIRTY_SETTINGS). So while the
# store's dirty-row top stands still, a card whose own fields are unchanged has the same stamp, and
# its backing is neither fetched nor hashed again. That fetch-and-hash of every card's full backing,
# message bodies included, was ~300 ms of every rail read - and a press reads the rail several times.
#
# ...and a write no longer empties the book (2026-10-20): every press of Next writes, so the rail it carries back
# fetched and hashed all of its rows again. The dirty rows say WHICH message, task, review, idea and funnel_state
# key were written, so a stamp is kept while nothing its backing read - or could now read - is among them. What a
# backing can newly read is a row that JOINED one of its keys: a message that arrives on its task or conversation,
# found by looking up the written messages' TaskId and ConversationId as they stand. A written connector or
# setting, rows trimmed away, or anything unreadable empties the book as before.
_STAMPS = weakref.WeakKeyDictionary()      # store -> {'top': dirty-row top, 'by': {fingerprint: revision}, 'deps': {fingerprint: rows read}}
_STAMPS_LOCK, _FIRST = threading.Lock(), threading.Lock()
def _unstamped(store) -> bool:
    try: return not (_STAMPS.get(store) or {}).get("by")
    except TypeError: return False             # a store that cannot be weakly referenced keeps no book
_EMPTY_ALL = frozenset({"connector", "setting"})        # read by every reply card: a write here re-stamps everything


def _deps(item: dict, backing: dict) -> frozenset:
    """Every (kind, id) whose write can change this card's backing - what it read, and the keys it read by."""
    out = {(name, str(v)) for name, vals in _ids(item).items() for v in vals}
    for row in backing["messages"]:
        out.update((k, str(row.get(c))) for k, c in (("message", "MessageId"), ("task", "TaskId"), ("conv", "ConversationId")) if row.get(c) is not None)
    out.update(("task", str(row["TaskId"])) for row in backing["tasks"] if row.get("TaskId") is not None)
    for row in backing["reviews"]:
        out.update((k, str(row.get(c))) for k, c in (("review", "ReviewId"), ("message", "MessageId"), ("task", "TaskId")) if row.get(c) is not None)
    out.update(("idea", str(row["IdeaId"])) for row in backing["ideas"] if row.get("IdeaId") is not None)
    out.update(("state", str(v.get("key"))) for v in [item, *(item.get("items") or [])] if isinstance(v, dict) and v.get("key"))
    return frozenset(out)


def _written(cur, low: int, top: int):
    """The (kind, id) pairs written in (low, top], widened by where each written message now sits - or None when
    that cannot be known (rows trimmed, a table this cannot ask, a connector or setting written)."""
    try:
        first = cur.execute("SELECT MIN(Id) FROM processing_dirty_row WHERE Id>?", (low,)).fetchone()[0]
        if first is None or first > low + 1: return None
        rows = {(str(k), str(i)) for k, i in cur.execute(
            "SELECT DISTINCT Kind, LocalId FROM processing_dirty_row WHERE Id>? AND Id<=?", (low, top))}
        if any(k in _EMPTY_ALL for k, _ in rows): return None
        if any(k == "message" and not i.isdigit() for k, i in rows): return None
        mids = sorted({int(i) for k, i in rows if k == "message"})
        for at in range(0, len(mids), 400):
            part = mids[at:at + 400]
            for task, conv in cur.execute(f'SELECT TaskId, ConversationId FROM message WHERE MessageId IN ({",".join("?" * len(part))})', part):
                if task is not None: rows.add(("task", str(task)))
                if conv is not None: rows.add(("conv", str(conv)))
        return rows
    except Exception:
        return None


def _top(cur):
    """The store's dirty-row top - "has anything at all been written?" - or None when it cannot be asked."""
    try:
        return cur.execute("SELECT COALESCE(MAX(Id),0) FROM processing_dirty_row").fetchone()[0]
    except Exception:
        return None


def _stamps(store, top, cur=None):
    """The book of stamps for this store at this top. A write - any table, any process - carries over every
    stamp whose backing it cannot have touched (_written); when that cannot be known the book starts empty."""
    if store is None or top is None:
        return None
    with _STAMPS_LOCK:
        book = _STAMPS.get(store)
        if book is not None and book["top"] != top:
            written = _written(cur, book["top"], top) if cur is not None and top > book["top"] else None
            if written is None: book = None
            else:
                keep = {fp: deps for fp, deps in book["deps"].items() if deps.isdisjoint(written)}
                book = {"top": top, "by": {fp: book["by"][fp] for fp in keep}, "deps": keep}
                try: _STAMPS[store] = book
                except TypeError: return None
        if book is None:
            book = {"top": top, "by": {}, "deps": {}}
            try:
                _STAMPS[store] = book
            except TypeError:
                return None                    # a store that cannot be weakly referenced keeps no book
        return book


def _fingerprint(item: dict) -> str:
    return _digest({key: value for key, value in item.items() if key not in _SELF_FIELDS})


def forget_stamps():
    """Tests: start every store with an empty book."""
    with _STAMPS_LOCK:
        _STAMPS.clear()


def present(store, payload: dict) -> dict:
    """Return a detached funnel payload with strong item and display revisions."""
    if not isinstance(payload, dict):
        raise TypeError("funnel presentation payload must be a dictionary")
    out = detach(payload)
    targets = [*(out.get("items") or [])]
    if "current" in out and out.get("current") is not None:
        targets.append(out["current"])
    if any(not isinstance(item, dict) for item in targets):
        raise TypeError("funnel presentation items must be dictionaries")
    # Children are stamped before their parent, whose hash covers their stamps - so the backings
    # are fetched for every card first (they never depend on a stamp) and applied in that order.
    every: list[dict] = []

    def collect(item):
        for child in _children(item):
            collect(child)
        every.append(attach(item))

    def stamp(item, backings, known):
        for child in _children(item):
            stamp(child, backings, known)
        item["presentation_revision"] = known[id(item)] if id(item) in known else item_revision(item, backings[id(item)])

    # ...THE FIRST RAIL OF A RUN IS STAMPED ONCE: the start's own read and the page's, side by side, each stamped every card (2026-12-31). Behind
    # the first, the second finds its book filled - taken inside the read, so always after the writer's lock where the read is under it
    with _snapshot_cursor(store) as cur, _FIRST if _unstamped(store) else contextlib.nullcontext():
        for item in targets:
            collect(item)
        book = _stamps(store, _top(cur) if cur is not None else None, cur)
        # a batch card's stamp covers its children's; it is one card per payload at most and is hashed fresh
        leaves = [item for item in every if not _children(item)] if book is not None else []
        prints = {id(item): _fingerprint(item) for item in leaves}
        known = {sid: book["by"][fp] for sid, fp in prints.items() if fp in book["by"]}
        backings = _backings(cur, [item for item in every if id(item) not in known])
        for item in targets:
            stamp(item, backings, known)
        for item in leaves:
            if id(item) in known: continue
            book["deps"][prints[id(item)]] = _deps(item, backings[id(item)])
            book["by"][prints[id(item)]] = item["presentation_revision"]
    out["display_revision"] = display_revision(out)
    return out


# ---- HOW A ROW READS: who, its state word, your move - worked out ONCE, here -------------------------
# The phone (remote_assistant) re-implemented the desktop's row words (walkSummary.js) and drifted: the 2026-10-13 fix
# for "why does fyi say my name??" reached the desktop only, and a non-action approve row read "draft ready" on the
# phone and the lane's word on the desk. Each card now carries `shows` - {who, state, move} - and both surfaces read it.
# Every word is a pure function of the card, so its stamp (item_revision) stays one too: no clock in it. When a row
# comes back (back_in) is the exception - it counts down, so it is worked out where it is drawn.
_AGENT_LANES = {'blocked', 'stopped', 'saved', 'queued', 'working', 'broken', 'unjudged'}
# A SERVICE'S MAIL names the service, not the display name it borrowed: GitHub sends a failed run from notifications@github.com
# under the name of whoever pushed - the owner - so the FYI band read the owner's own first name (2026-10-13)
_SERVICE = re.compile(r'^(no-?reply|do-?not-?reply|notifications?|notify|alerts?|mailer(-daemon)?|bounces?)([-._+]|@)', re.I)


# An agent's row names the AGENT - the task's "who" is the owner who started it (the owner, 2026-09-30)
def _agent_row(i: dict) -> bool: return bool(i.get('agent')) and (i.get('lane') in _AGENT_LANES or i.get('kind') in ('agent', 'agentdone', 'action'))


def _person(w: str) -> str:
    """An address shows its name part: "securityapp", not "noreply-securityapp@..."."""
    if '@' not in w: return w
    local = w.split('@')[0]
    return re.sub(r'^no-?reply[-._]?', '', local, flags=re.I) or local


def _service(email) -> str:
    local, _, dom = str(email or '').lower().partition('@')
    if not dom or not _SERVICE.match(f'{local}@'): return ''
    parts = dom.split('.'); k = len(parts) - 2
    if k > 0 and parts[k] in ('co', 'com', 'org', 'net', 'ac', 'gov'): k -= 1      # github.co.uk -> github
    return parts[max(k, 0)]


def who_of(i: dict) -> str:
    """Who asks: the person, the agent on an agent's row, the service behind a service's mail - and for a report, whose
    sender IS its title, the word "Report"."""
    named = str(i.get('who') or '')
    raw = i.get('agent') if _agent_row(i) else (('@' not in named and _service(i.get('email'))) or i.get('who') or i.get('agent'))
    who, title = _person(' '.join(str(raw or '').split())), str(i.get('title') or '')
    if who and not title.lower().startswith(who.lower()[:16]): return who
    return 'Report' if i.get('kind') == 'report' or i.get('lane') == 'report' else who or 'someone'


def state_of(i: dict) -> str:
    """The one word under a row's who: its task's own (State - taskstate.status, the header's, the rail's, the phone's), else its lane's
    word - but an agent's proposed action wants a yes. A drafted reply and a close-out say the lane's word (the desktop's rule)."""
    if (st := i.get('State')) and st.get('word'): return st['word']
    # ...an agent's finished task is in a task lane under Tasks until read (the owner, 2026-11-02): it says "agent finished", not "on you"
    # ...and so does a finished run's row (processing_unread), its line "the assistant finished" - the pill said "on you" over it (2026-11-08)
    # - and one still open, whose agent's turn only ended, "agent replied" (taskstate.status)
    if i.get('kind') == 'agentdone': return lanes.word('agentdone')
    if i.get('finished') and i.get('lane') == 'yours': return lanes.word('chat_done')

    # ...and its task's own word (State), a chat task's waiting move "agent ready for you" - the row's one word (funnel.lane_word)
    from .funnel import lane_word
    word = lane_word(i) or lanes.word('fyi')
    return 'wants a yes' if i.get('lane') == 'approve' and i.get('kind') == 'action' and not i.get('closeout') and not i.get('chat') else word


def is_own(item: dict | None) -> bool:
    """Work the owner started: its "sender" is the owner ("owner" from CreatedBy, "You" from ownwork)."""
    it = item or {}
    return str(it.get('channel') or '') == 'own' or str(it.get('who') or '').strip().lower() in ('owner', 'you', 'me')


def story_who(item: dict | None) -> str:
    it = item or {}
    if is_own(it): return 'You'
    from .triage import person_name        # "Doyle, Alex at Northwind" reads "Alex Doyle", as on the card
    raw = re.sub(r'\s*<[^>]*>', '', ' '.join(str(it.get('who') or '').split()))
    return person_name(raw) or raw or 'them'


def move_of(item: dict | None, draft: str = '') -> str:
    """What the move decides, in the desktop's words - '' where nothing waits on the owner."""
    from . import buttons
    it = item or {}
    kind, lane, who = it.get('kind'), it.get('lane'), story_who(it)
    if kind == 'agent':
        if len(it.get('questions') or []) > 1: return f"{len(it['questions'])} questions from the agent"
        return '' if lane == 'working' else 'pick it up again' if it.get('paused') else 'answer the agent' if it.get('asking') else "tell the agent what's next"
    # a move that IS a button says the button's own name (buttons.json) - "answer them" and "start it" named none the card had
    if kind == 'agentdone':
        return f"{buttons.label('reply')} to {who} with what it found" if it.get('mid') and str(it.get('channel') or '').lower() != 'github' else ''
    if kind == 'wrapup': return buttons.label('close')
    if lane == 'queued': return buttons.label('regular_agent')
    if lane in ('stopped', 'saved'): return 'pick it up again'
    if kind == 'action': return buttons.label('approve', 'action') if it.get('closeout') else 'do what you asked for' if is_own(it) else 'run what the agent proposed'
    if kind == 'review':
        return ('send your draft' if is_own(it) else f'reply to {who}') if draft or it.get('draft') else 'no reply drafted yet'
    if kind == 'fyi' or lane == 'fyi': return ''
    # A TASK ITS AGENT FINISHED is done with, not handed on (the owner, 2026-10-22): "who should take it?" over a run that is over - the
    # one reading the desktop card and the phone both take, so both lead with Mark done
    if it.get('finished') and (kind == 'todo' or is_own(it)): return buttons.label('close')
    if kind == 'todo' or is_own(it): return 'who should take it?'
    return f'reply to {who}' if it.get('mid') else ''


def shows(item: dict) -> dict:
    """A row's words, as every surface draws them."""
    return {'who': who_of(item), 'state': state_of(item), 'move': move_of(item)}


def attach(item):
    """Set - never keep - a card's `shows`: its lane can change after it was built (an fyi asked again)."""
    if isinstance(item, dict) and item.get('key') is not None: item['shows'] = shows(item)
    return item
