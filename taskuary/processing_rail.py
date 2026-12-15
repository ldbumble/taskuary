"""The rail's incremental read: re-project only the roots a write touched, reuse the rest.

A rail read used to re-project every root in the window (~1,100 on the owner's store, ~20 queries
each) after ANY write, because the display cache was keyed on one write counter - and a Next press
writes (its receipts, the surfaced mark), so every press paid two full rebuilds, 1.5-2 s each
(2026-09-17, docs/superpowers/specs/2026-09-17-rail-ranks-assistant-takes-design.md).

The triggers below - one a table and action, its rail rows and its chat's mark in one body - record WHICH
row changed (`processing_dirty_row`); the generation counters beside them are bumped once a transaction by
the store's writer (store._Writer._flush), whatever process writes. `touched()` turns those rows into the roots
whose projection can have changed; the store re-projects those and hands back the others by
reference.
"""
import hashlib, json

# table -> the (kind, id) pairs one of its rows belongs to. A kind in quotes is a literal; bare, it is a
# column of the row. A review names its message and its task too: the projection reads reviews by
# those before the census has filed the review as a member of its own.
DIRTY_ROWS = {
    'message': [("'message'", 'MessageId')],
    'task': [("'task'", 'TaskId')],
    'review': [("'review'", 'ReviewId'), ("'message'", 'MessageId'), ("'task'", 'TaskId')],
    'idea': [("'idea'", 'IdeaId')],
    'attachment': [("'message'", 'MessageId')],
    'run': [("'task'", 'TaskId')],
    'route': [("'message'", 'MessageId'), ("'task'", 'TaskId')],
    'comment': [("'task'", 'TaskId')],
    # ...and the two tables only the card's display backing reads (funnel_presentation): the stamp cache
    # is valid exactly while no backing table has been written, so every one of them must leave a row here
    'waitroom': [("'task'", 'TaskId')],
    # ...and the start queue, which the task's state reads (taskstate: "Waiting its turn", a start that failed): a queued start wrote no
    # row, and the rail kept the task's old state for up to PILE_EVERY
    'dispatchq': [("'task'", 'TaskId')],
    'connector': [("'connector'", 'ConnectorId')],
    'task_artifact': [("'task'", 'TaskId')],
    'transcript': [("'task'", 'TaskId')],
    # ...and A TURN'S ROW (turnend, its one writer): a task's state is read off it, so its beginning, each change of its State and its end
    # leave a row - never a step, a line or a card of the chat (ROW_WHEN)
    'chatlog': [("'task'", 'TaskId')],
    'report_run': [("'message'", 'MessageId')],
    'funnel_state': [("'state'", 'Key')],
    'processing_display_summary': [("'state'", 'Key')],
    'processing_item': [("'item'", 'ItemId')],
    'processing_member': [("'item'", 'ItemId'), ('EntityKind', 'LocalId')],
    'processing_read_defer': [("'item'", 'TargetItemId')],
    'processing_read_receipt': [('EntityKind', 'LocalId')],
    'processing_alias': [('EntityKind', 'LocalId')],
    'processing_relation': [('FromEntityKind', 'FromLocalId'), ('ToEntityKind', 'ToLocalId')],
}
# A healthy connector's heartbeat is the one write nothing here reads: touch_connector stamps LastSyncAt on every check-in
# (~2/s while WhatsApp is connected), and each stamp left a dirty row that moved rail_top and threw the cached pile away -
# 0 of 1,050 production pile reads came back warm (2026-10-12). So the connector's UPDATE leaves a row only when a column
# other than the stamp moved, or the connector is failing (once the rail's "stopped answering" row; that row is gone, 2026-10-26).
# Every other column stays in: a column added to the table must be added here (test_rail_incremental pins the list).
CONNECTOR_COLUMNS = ('ConnectorId', 'Type', 'Name', 'ConfigJson', 'Secret', 'Active', 'LastError', 'LastErrorAt', 'Roles', 'Scope', 'Workstream')
UPDATE_WHEN = {'connector': 'NEW.LastError IS NOT NULL OR ' + ' OR '.join(f'OLD.{c} IS NOT NEW.{c}' for c in CONNECTOR_COLUMNS),
               'chatlog': 'OLD.State IS NOT NEW.State'}
ROW_WHEN = {'chatlog': "{r}.Kind='turn' AND {r}.Parent IS NULL"}       # which of a table's rows leave one, on every action
KEEP_ROWS = 10_000     # a rail older than this many dirty rows rebuilds in full
# WHAT A WRITE CAN MOVE, BY ITS TABLE (his live app, 2026-12-02: an agent at work writes a comment, a transcript or a run every few seconds,
# and each one counted the census and walked the window again, and made every Advisor and report row's card again - ~1 s behind every
# read of the rail). The census and the window read these tables' rows alone (store._rail_coverage, _rail_selected); a row from before
# the table was recorded names none, and is read as one of them
CENSUS_TABLES = ('message', 'task', 'review', 'idea', 'processing_item', 'processing_member')
# ...and these move nothing but the card of the task they belong to: what its own row reads (its comments, its agent's transcript and
# runs, its files, its place in the queue)
CARD_ONLY = ('comment', 'transcript', 'run', 'task_artifact', 'waitroom', 'dispatchq', 'chatlog')


def census_moved(cur, mark) -> bool:
    "Can a write after `mark` have moved the census or the window?"
    return cur.execute(f"SELECT 1 FROM processing_dirty_row WHERE Id>? AND (Tbl IS NULL OR Tbl IN ({','.join('?' * len(CENSUS_TABLES))})) LIMIT 1",
                       (mark, *CENSUS_TABLES)).fetchone() is not None


def cards_only(cur, low, high) -> bool:
    "Was every write in (low, high] to a table that moves only its own task's card (CARD_ONLY)?"
    return cur.execute(f"SELECT 1 FROM processing_dirty_row WHERE Id>? AND Id<=? AND (Tbl IS NULL OR Tbl NOT IN ({','.join('?' * len(CARD_ONLY))})) LIMIT 1",
                       (low, high, *CARD_ONLY)).fetchone() is None


def follow(redirect, item_id):
    """The root of an item, walked in Python over the redirect map (one query per hop used to be the
    cost: ~8,000 SELECTs per build on the owner's store). None for an unknown id."""
    seen, current = set(), item_id
    while current and current not in seen:
        seen.add(current)
        if current not in redirect: return None
        if not redirect[current]: return current
        current = redirect[current]
    raise ValueError(f'processing item redirect cycle at {item_id}')


def _ref(kind, row):
    return kind if kind.startswith("'") else f'{row}.{kind}'


def triggers(chat_inputs, beside=()):
    """ONE TRIGGER A TABLE AND ACTION, ONE STATEMENT A FACT (the owner, 2026-12-09: "46 trigger steps"): what only the row itself can say - the
    (kind, id) pairs the rail re-projects (DIRTY_ROWS) and the task whose chat it moves (store.CHAT_INPUTS) - written by the row's one trigger.
    Every generation a write moves is the writer's to mark once a transaction (store._Writer._flush), and a setting's marks too: each trigger
    on a table cost a statement a row, whether it fired or not."""
    chat = {t: (of, only, *steps) for t, of, only, *steps in chat_inputs if t != 'setting'}
    beside = {t: (of, only) for t, of, only in beside}        # ...what a task's read stands on beside its chat (store.BESIDE_INPUTS): its Beside
    out = []
    for table in [*DIRTY_ROWS, *(t for t in [*chat, *beside] if t not in DIRTY_ROWS)]:
        for action, rows in (('INSERT', ('NEW',)), ('UPDATE', ('NEW', 'OLD')), ('DELETE', ('OLD',))):
            body, conds = [], []
            if (pairs := DIRTY_ROWS.get(table)):
                # an UPDATE names its old key only when the key moved: a plain edit is one dirty row, not two
                part = ' UNION ALL '.join(f"SELECT {_ref(k, r)} AS k, CAST({r}.{i} AS TEXT) AS i WHERE {r}.{i} IS NOT NULL"
                                          + (f" AND OLD.{i} IS NOT NEW.{i}" if action == 'UPDATE' and r == 'OLD' else '') for r in rows for k, i in pairs)
                cond = ' AND '.join(f'({c})' for c in (ROW_WHEN.get(table, '').format(r=rows[0]), UPDATE_WHEN.get(table) if action == 'UPDATE' else '') if c)
                body.append(f"INSERT INTO processing_dirty_row(Kind, LocalId, Tbl) SELECT k, i, '{table}' FROM ({part}){' WHERE ' + cond if cond else ''};")
                conds.append(cond)
            if table in chat:
                of, only, *steps = chat[table]
                # ...a row that is a step of the turn at work moves the chat's Steps, any other its Rev (store.CHAT_INPUTS)
                ids = ' UNION '.join(f"SELECT {of.format(r=r)} AS x{f', ({steps[0].format(r=r)}) AS s' if steps else ''}"
                                     f"{' WHERE ' + only.format(r=r) if only else ''}" for r in rows)
                body.append(f'INSERT INTO chatlog_task (TaskId, Rev, Steps) SELECT x, 1-s, s FROM ({ids}) WHERE x IS NOT NULL '
                            'ON CONFLICT(TaskId) DO UPDATE SET Rev=Rev+excluded.Rev, Steps=Steps+excluded.Steps;' if steps else
                            f'INSERT INTO chatlog_task (TaskId, Rev) SELECT x, 1 FROM ({ids}) WHERE x IS NOT NULL ON CONFLICT(TaskId) DO UPDATE SET Rev=Rev+1;')
                conds.append(' OR '.join(only.format(r=r) for r in rows) if only else '')
            if table in beside:
                of, only = beside[table]
                ids = ' UNION '.join(f"SELECT {of.format(r=r)} AS x{' WHERE ' + only.format(r=r) if only else ''}" for r in rows)
                body.append(f'INSERT INTO chatlog_task (TaskId, Beside) SELECT x, 1 FROM ({ids}) WHERE x IS NOT NULL ON CONFLICT(TaskId) DO UPDATE SET Beside=Beside+1;')
                conds.append(' OR '.join(only.format(r=r) for r in rows) if only else '')
            when = f" WHEN {' OR '.join(f'({c})' for c in conds)}" if all(conds) else ''
            out.append(f"CREATE TRIGGER IF NOT EXISTS row_marks_{table}_{action.lower()} AFTER {action} ON {table}{when} BEGIN\n" + '\n'.join(body) + '\nEND')
    return out


# the triggers the writer's marks replaced (store._Writer._flush), and the rail's and the chat's before they were one
GONE = ('processing_dirty_%', 'trust_gen_%', 'census_dirty_%', 'connector_gen_%', 'chat_rev_%', 'rail_dirty_%')


def install(cx, chat_inputs, beside=()):
    """Create the triggers, replacing any whose stored text is not today's, and drop the ones the writer's marks replaced. CREATE TRIGGER IF
    NOT EXISTS never reaches an existing database, so a new WHEN would otherwise never arrive on an install made before it. One savepoint: a
    write from another process between a DROP and its CREATE would leave no mark. SQLite keeps the text as written, minus IF NOT EXISTS."""
    have = dict(cx.execute("SELECT name, sql FROM sqlite_master WHERE type='trigger' AND (" + ' OR '.join(['name LIKE ?'] * (len(GONE) + 1)) + ')',
                           (*GONE, 'row_marks_%')).fetchall())
    want = {sql.split()[5]: sql for sql in triggers(chat_inputs, beside)}
    if all(have.get(n) == sql.replace(' IF NOT EXISTS', '', 1) for n, sql in want.items()) and set(have) == set(want): return
    cx.execute('SAVEPOINT rail_trigger')
    try:
        for name in have: cx.execute(f'DROP TRIGGER {name}')
        for sql in want.values(): cx.execute(sql)
        cx.execute('RELEASE rail_trigger')
    except Exception: cx.execute('ROLLBACK TO rail_trigger'); cx.execute('RELEASE rail_trigger'); raise


def dirty_since(cur, mark):
    """(top, rows): the newest dirty id and the distinct (kind, id) pairs written after `mark` - or
    rows=None when rows between were trimmed away, so what happened is unknown and the rail rebuilds."""
    top = cur.execute('SELECT COALESCE(MAX(Id),0) FROM processing_dirty_row').fetchone()[0]
    if top <= mark: return top, ()
    low = cur.execute('SELECT MIN(Id) FROM processing_dirty_row WHERE Id>?', (mark,)).fetchone()[0]
    if low is None or low > mark + 1: return top, None
    return top, [(r[0], r[1]) for r in cur.execute(
        'SELECT DISTINCT Kind, LocalId FROM processing_dirty_row WHERE Id>?', (mark,))]


def trim(cx):
    cx.execute('DELETE FROM processing_dirty_row WHERE Id < (SELECT COALESCE(MAX(Id),0) FROM processing_dirty_row) - ?', (KEEP_ROWS,))


def touched(cur, rows, follow):
    """The roots whose projection can have changed, given dirty (kind, id) pairs; `follow(item_id)`
    resolves redirects. Returns (roots, structural) - roots None means everything: a setting every
    projection reads, or a state key no root can be named for."""
    roots, structural, entities = set(), False, set()
    for kind, local in rows:
        if kind == 'setting': return None, True
        if kind == 'item':
            # a meeting's Later/Next defer names no processing item (its target id is ''): the calendar card is
            # built fresh on every read, so there is no root to touch - it used to raise "redirect cycle at"
            if not local: continue
            structural = True
            root = follow(local)
            if root: roots.add(root)
        elif kind == 'state':
            if local.startswith('processing:'):
                root = follow(local[len('processing:'):])
                if root: roots.add(root)
            else:
                # a legacy funnel key is an alias of exactly one entity; a key that is neither is
                # not a root's business (a batch key, a chat mark) - nothing in a projection reads it
                for r in cur.execute("SELECT EntityKind, LocalId FROM processing_alias WHERE Value=? AND RetiredAt IS NULL", (local,)):
                    entities.add((r[0], r[1]))
        else:
            entities.add((kind, local))
    # an entity's root, and the roots of whatever is related to it: a related idea is read into the
    # projection of the item it points at, member or not
    # ...ONE READ A FEW HUNDRED ROWS, by index (store.INDEXES): a read per written row, each a scan of the members, was most of a rebuild after a sync
    for part in _parts(entities):
        rel = lambda end: (f'SELECT r.FromEntityKind, r.FromLocalId, r.ToEntityKind, r.ToLocalId FROM ({_pairs(part)}) v CROSS JOIN processing_relation r '
                           f'WHERE r.RetiredAt IS NULL AND r.{end}EntityKind=v.column1 AND r.{end}LocalId=v.column2')
        for r in cur.execute(f"{rel('From')} UNION {rel('To')}", [*_flat(part), *_flat(part)]):
            entities.add((r[0], r[1])); entities.add((r[2], r[3]))
    for part in _parts(entities):
        for r in cur.execute(f'SELECT pm.ItemId FROM ({_pairs(part)}) v CROSS JOIN processing_member pm '
                             'WHERE pm.EntityKind=v.column1 AND pm.LocalId=v.column2', _flat(part)):
            root = follow(r[0])
            if root: roots.add(root)
    return roots, structural


# ...the pairs first (CROSS JOIN keeps that order): each is then one index search, where `(a, b) IN (VALUES ...)` scanned the table
def _parts(pairs, n=200): ps = list(pairs); return [ps[o:o + n] for o in range(0, len(ps), n)]
def _pairs(part): return 'VALUES ' + ','.join(['(?,?)'] * len(part))
def _flat(part): return [x for p in part for x in p]


def revision(snapshot, hashes):
    """The snapshot's fingerprint from per-root fingerprints - never a json.dumps of 12.8 MB."""
    h = hashlib.sha256()
    for item in snapshot['items']:
        h.update(hashes.get(item['item_id'], '').encode()); h.update(str(item.get('view_revision')).encode()); h.update(b'\n')
    h.update(json.dumps({k: v for k, v in snapshot.items() if k != 'items'}, ensure_ascii=False, sort_keys=True,
                        separators=(',', ':'), allow_nan=False, default=str).encode())
    return h.hexdigest()


def root_hash(projection):
    """A root's fingerprint. Its view and context are already hashed whole - view_revision covers the view, and the
    context is drawn from the view's own rows - so they are named by those revisions, not encoded a second time:
    that second encoding of every message body was a fifth of a cold rail build (2026-10-21)."""
    covered = projection.get('view_revision') and projection.get('context_revision')
    body = {k: v for k, v in projection.items() if k not in ('view', 'context')} if covered else projection
    return hashlib.sha256(json.dumps(body, ensure_ascii=False, sort_keys=True, separators=(',', ':'),
                                     allow_nan=False).encode()).hexdigest()
