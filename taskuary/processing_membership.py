"""Deterministic canonical membership reconciliation.

The caller owns a SQLite write transaction.  This module reads the complete raw
identity graph - or only the part the writes since the last census can reach
(plan_since) - and updates only the additive ``processing_*`` identity tables.  It
does not infer read/action state or call providers, workers, or legacy feed code.
"""
import collections, json, sqlite3


MANAGED_ENTITY_KINDS = {'task', 'message', 'review', 'idea', 'attachment', 'run'}
MANAGED_RELATION_PROVENANCE = {
    'legacy-assistant-wrapper', 'legacy-assistant-brief', 'processing-membership',
}
_ENTITY_ORDER = {'task': 0, 'message': 1, 'review': 2, 'idea': 3, 'attachment': 4, 'run': 5}
_GROUP_ORDER = {'task': 0, 'message': 1, 'review': 2, 'idea': 3}


def _id_key(value):
    value = str(value)
    try:
        return (0, int(value))
    except ValueError:
        return (1, value)


def _entity_key(entity):
    return (_ENTITY_ORDER.get(entity[0], 99), _id_key(entity[1]))


def _group_key(group):
    return (_GROUP_ORDER[group['kind']], _id_key(group['primary'][1]))


def _problem(code, entity_kind, local_id, **detail):
    out = {'code': code, 'entity_kind': entity_kind, 'local_id': str(local_id)}
    if detail:
        out['detail'] = detail
    return out




# What a census does NOT need to read. Membership is decided from ids, kinds and links; a message
# BODY never moves an entity between items, and on a real mailbox it is most of the database - 8 MB
# of prose dragged into Python on every pass, inside BEGIN IMMEDIATE, with readers waiting on it
# (the owner, 2026-09-15). Named as a subtraction, not a whitelist: a column added to `message`
# tomorrow keeps arriving here, and only what is listed below can ever go missing.
_UNREAD_COLUMNS = {'message': ('BodyText',)}

# ...and the same subtraction applied to ROWS. A skip policy's mail is stored for one reason - so
# dedupe recognises it the next time the overlap window is re-read - and is hidden from every
# surface (processing_all.HIDDEN_MESSAGES). With no task it groups with nothing, merges with nothing
# and moves nowhere: a durable identity for it is an answer to a question no one asks. It was 5,631
# of 8,065 items on the owner's database (2026-09-17) - 70% of the census rebuilt every pass only to
# be filtered out again at display - and the fastest-growing share by far, ~90 a day.
#
# The status alone is NOT the rule; ungrouped_message_sql is. "It never gets a task" was the first
# draft's premise and it was false - four of 5,635 carried one, and one in CI carried a review. The
# census dropped the message, the review's MessageId dangled into an item of its own, and
# store.backfill_processing (which still read every message) put the same review with the task:
# "review:13 belongs to another processing item", raised inside the lifespan, app never up.
# THREE readers must agree on exactly which rows are ungrouped - this census, `uncatalogued` in
# store.processing_inventory_snapshot (compact_inventory refuses while it is non-zero), and the
# backfill - so all three call ungrouped_message_sql and none spells the predicate out itself.
# ...and an auto-reply (autoreply.STATUS, 2026-09-25): stored so the Advisor knows who is away, never an arrival of its own
UNGROUPED_MESSAGE_STATUS = ('skipped', 'autoreply')


def ungrouped_message_sql(col: str = ''):
    """(predicate, params) naming the mail the census does not group: a skip status AND no task.
    A skipped message that carries a TaskId belongs with that task, and so does everything on it."""
    p = f'{col}.' if col else ''
    holes = ','.join('?' * len(UNGROUPED_MESSAGE_STATUS))
    return f"(COALESCE({p}Status,'') IN ({holes}) AND {p}TaskId IS NULL)", UNGROUPED_MESSAGE_STATUS


def _grouped_messages_sql(cur, among='1', among_params=()):
    """Every message the census groups - which is every message the app can ever show."""
    where, params = ungrouped_message_sql()
    return f'SELECT {_columns(cur, "message")} FROM message WHERE NOT {where} AND {among} ORDER BY MessageId', (*params, *among_params)


# What the census reads, column by column - and so the only writes that can change its answer. Every other
# write still bumps DirtyGeneration (PROCESSING_DIRTY_TABLES, which the readers' freshness rests on), but
# re-running an identical census for a task's Status, a route or a funnel_state row held store.lock 1-4 s
# every few seconds on a real mailbox (the owner's console, 2026-10-28). These triggers bump
# MembershipGeneration instead, and a census that finds it where the last clean census left it
# (CensusGeneration) skips the pass: same inputs, same membership. None means any UPDATE counts.
# A column the census starts reading must be added here - test_census_skips_what_cannot_move_it pins it.
CENSUS_INPUTS = {
    'task': ('TaskId', 'SourceRef', 'CreatedAt'),
    'message': ('MessageId', 'TaskId', 'Status', 'Channel', 'Brief'),
    'review': ('ReviewId', 'MessageId', 'TaskId'),
    'idea': ('IdeaId', 'ActionJson', 'MessageId', 'FirstSeen'),
    'attachment': ('AttachmentId', 'MessageId'),
    'run': ('RunId', 'TaskId'),
    'processing_item': ('ItemId', 'Kind', 'RedirectItemId', 'CreatedAt'),
    'processing_member': None, 'processing_alias': None, 'processing_relation': None,
}
CENSUS_SETTINGS = ('processing_membership_rules',)
_BUMP = 'UPDATE processing_reconcile_state SET MembershipGeneration=MembershipGeneration+1 WHERE Singleton=1;'


def census_triggers():
    """CREATE TRIGGER statements bumping MembershipGeneration on every write the census can see."""
    out = []
    for table, cols in CENSUS_INPUTS.items():
        for action in ('INSERT', 'UPDATE', 'DELETE'):
            when = f" WHEN {' OR '.join(f'OLD.{c} IS NOT NEW.{c}' for c in cols)}" if action == 'UPDATE' and cols else ''
            out.append(f'CREATE TRIGGER IF NOT EXISTS census_dirty_{table}_{action.lower()} AFTER {action} ON {table}{when} BEGIN {_BUMP} END')
    names = ','.join(f"'{n}'" for n in CENSUS_SETTINGS)
    for action, rows in (('INSERT', ('NEW',)), ('UPDATE', ('OLD', 'NEW')), ('DELETE', ('OLD',))):
        when = ' OR '.join(f'{r}.Name IN ({names})' for r in rows)
        out.append(f'CREATE TRIGGER IF NOT EXISTS census_dirty_setting_{action.lower()} AFTER {action} ON setting WHEN {when} BEGIN {_BUMP} END')
    return out


def install_census_triggers(cx):
    """Create the triggers, replacing any whose stored text is not today's (a column added above must reach old installs)."""
    have = dict(cx.execute("SELECT name, sql FROM sqlite_master WHERE type='trigger' AND name LIKE 'census_dirty_%'"))
    for sql in census_triggers():
        name, want = sql.split()[5], sql.replace(' IF NOT EXISTS', '', 1)
        if name in have and have[name] != want: cx.execute(f'DROP TRIGGER {name}')
        cx.execute(sql)


def census_current(cur):
    """True when nothing the census reads has been written since the last clean census."""
    row = cur.execute('SELECT MembershipGeneration, CensusGeneration FROM processing_reconcile_state WHERE Singleton=1').fetchone()
    return bool(row) and row[0] == row[1]


def mark_census(cur, clean):
    """Record the census just run: if clean, the inputs it saw (its own writes included) are current, and the next one reads only what
    the dirty rows after this one's last name (plan_since); else the next one runs in full."""
    cur.execute('''UPDATE processing_reconcile_state SET CensusGeneration=CASE WHEN ? THEN MembershipGeneration ELSE -1 END,
        CensusMark=CASE WHEN ? THEN (SELECT COALESCE(MAX(Id),0) FROM processing_dirty_row) END WHERE Singleton=1''', (int(clean),) * 2)


def _columns(cur, table):
    """Every column of `table` except the ones a census demonstrably does not read."""
    skip = _UNREAD_COLUMNS.get(table, ())
    names = [r[1] for r in cur.execute(f'PRAGMA table_info({table})') if r[1] not in skip]
    return ', '.join(f'"{n}"' for n in names) or '*'


def census_inputs(cur, scope=None):
    """Everything a census reads, in one snapshot, with the MembershipGeneration it was read at. The census itself is a
    function of these alone (CENSUS_INPUTS pins which writes can change them), so they can be read on a reader connection
    with nobody waiting, and handed to a census under the writer's lock that finds the generation where it was.
    `scope` (census_scope: a set of (kind, id), 'item' for an item) narrows every read to it, and the census to its groups."""
    def among(col, kind):
        if scope is None: return '1', ()
        ids = {i for k, i in scope if k == kind}
        # ...an INTEGER key is read by its exact spelling: '05' would find task 5, whose group the scope never closed over
        if kind in _KEYS: ids = {int(i) for i in ids if i.lstrip('-').isdigit() and str(int(i)) == i}
        elif kind == 'alias': ids = {f'{p}:{i}' for k, i in scope for p, owner in _SPECS.items() if owner == k}
        elif kind == 'node': ids = {f'{k}:{i}' for k, i in scope}
        return f'{col} IN (SELECT value FROM json_each(?))', (json.dumps(sorted(ids, key=str)),)
    ungrouped, ungrouped_params = ungrouped_message_sql('m')
    row = cur.execute('SELECT MembershipGeneration FROM processing_reconcile_state WHERE Singleton=1').fetchone()
    def rows(kind):
        where, params = among(_KEYS[kind], kind)
        return cur.execute(f'SELECT * FROM {kind} WHERE {where} ORDER BY {_KEYS[kind]}', params)
    attachments, items, aliases, nodes = among('a.AttachmentId', 'attachment'), among('ItemId', 'item'), among('Value', 'alias'), \
        among("FromEntityKind||':'||FromLocalId", 'node')    # both ends of a relation are in a scope that holds one
    return {
        'generation': row[0] if row else None,
        'tasks': {str(r['TaskId']): dict(r) for r in rows('task')},
        'messages': {str(r['MessageId']): dict(r) for r in cur.execute(*_grouped_messages_sql(cur, *among('MessageId', 'message')))},
        'reviews': {str(r['ReviewId']): dict(r) for r in rows('review')},
        'ideas': {str(r['IdeaId']): dict(r) for r in rows('idea')},
        'attachments': {str(r['AttachmentId']): dict(r) for r in cur.execute(
            f"""SELECT a.* FROM attachment a LEFT JOIN message m ON m.MessageId=a.MessageId
                WHERE (m.MessageId IS NULL OR NOT {ungrouped}) AND {attachments[0]}
                ORDER BY a.AttachmentId""", (*ungrouped_params, *attachments[1]))},
        'runs': {str(r['RunId']): dict(r) for r in rows('run')},
        'item_rows': {r['ItemId']: dict(r) for r in cur.execute(f'SELECT * FROM processing_item WHERE {items[0]} ORDER BY ItemId', items[1])},
        # ...a scope holds every item its entities sit in and every entity sitting in its items, so its items name its members
        'current_rows': [dict(r) for r in cur.execute(f'''SELECT * FROM processing_member
            WHERE RetiredAt IS NULL AND {items[0]} ORDER BY MemberId''', items[1])],
        # one read, not one per alias (~16k SELECTs a pass on a real mailbox); the active index makes Value unique
        'aliases': {r['Value']: dict(r) for r in cur.execute(f'''SELECT Value,EntityKind,LocalId FROM processing_alias
            WHERE Namespace='legacy_funnel' AND Scope='local' AND RetiredAt IS NULL AND {aliases[0]}''', aliases[1])},
        'relations': [dict(r) for r in cur.execute(f'''SELECT * FROM processing_relation
            WHERE RetiredAt IS NULL AND {nodes[0]} ORDER BY RelationId''', nodes[1])],
    }


# A CENSUS OF WHAT A WRITE CAN REACH (2026-12-07). The full census reads every task, message, member and alias - ~0.7 s alone on a real
# mailbox, 2-5 s inside the busy app - and the rail waited on it after every write (processing_all.wait_settled): /pile took 6-16 s. What
# it plans for a group is a function of that group's rows, the items its members sit in, and whatever links to either. So after a clean
# census (its CensusMark: the last dirty row it saw) only what processing_dirty_row names since, closed under every link plan_membership
# follows, can move: census_scope finds that closure, census_inputs reads it alone, and plan_membership plans it exactly as it plans the
# whole - the same writes (test_processing_membership pins it against a full census, write by write). A reach that is not known (rows
# trimmed, the grouping rules changed) or not small, or a conflict in it, runs the census in full - as a store's first census and one every
# CENSUS_FULL_EVERY always do (store.reconcile_processing_membership).
CENSUS_SCOPE = 5000
_KEYS = {'task': 'TaskId', 'message': 'MessageId', 'review': 'ReviewId', 'idea': 'IdeaId', 'attachment': 'AttachmentId', 'run': 'RunId'}
_SPECS = {'task': 'task', 'agent': 'task', 'wrap': 'task', 'msg': 'message', 'report': 'message', 'review': 'review', 'idea': 'idea'}
# (child, its parent column, the parent's kind): read both ways, child to parent and parent to its children
_PARENTS = (('message', 'TaskId', 'task'), ('review', 'MessageId', 'message'), ('review', 'TaskId', 'task'),
            ('attachment', 'MessageId', 'message'), ('run', 'TaskId', 'task'))
_SPEC_KIND = 'CASE substr(a.Value,1,instr(a.Value,\':\')-1) ' + ' '.join(f"WHEN '{p}' THEN '{k}'" for p, k in _SPECS.items()) + ' END'
_REACH = 'WITH RECURSIVE reach(k, i) AS (\n' + '\nUNION '.join([
    "SELECT json_extract(value,'$[0]'), json_extract(value,'$[1]') FROM json_each(?)",
    "SELECT 'item', m.ItemId FROM reach r JOIN processing_member m ON m.EntityKind=r.k AND m.LocalId=r.i AND m.RetiredAt IS NULL",
    "SELECT m.EntityKind, m.LocalId FROM reach r JOIN processing_member m ON r.k='item' AND m.ItemId=r.i AND m.RetiredAt IS NULL",
    "SELECT 'item', p.RedirectItemId FROM reach r JOIN processing_item p ON r.k='item' AND p.ItemId=r.i AND p.RedirectItemId IS NOT NULL",
    "SELECT 'item', p.ItemId FROM reach r JOIN processing_item p ON r.k='item' AND p.RedirectItemId=r.i",
    *(f"SELECT x.{b}EntityKind, x.{b}LocalId FROM reach r JOIN processing_relation x ON x.{a}EntityKind=r.k AND x.{a}LocalId=r.i AND x.RetiredAt IS NULL"
      for a, b in (('From', 'To'), ('To', 'From'))),
    # ...an alias names the entity whose legacy key it spells: two entities claiming one key is the census's conflict to see
    f"""SELECT {_SPEC_KIND}, substr(a.Value,instr(a.Value,':')+1) FROM reach r JOIN processing_alias a ON a.EntityKind=r.k AND a.LocalId=r.i
        AND a.RetiredAt IS NULL AND +a.Namespace='legacy_funnel' AND +a.Scope='local' WHERE {_SPEC_KIND} IS NOT NULL""",
    *(f"SELECT '{p}', CAST(t.{col} AS TEXT) FROM reach r JOIN {c} t ON r.k='{c}' AND t.{_KEYS[c]}=r.i AND t.{col} IS NOT NULL"
      for c, col, p in _PARENTS),
    *(f"SELECT '{c}', CAST(t.{_KEYS[c]} AS TEXT) FROM reach r JOIN {c} t ON r.k='{p}' AND t.{col}=r.i" for c, col, p in _PARENTS),
    # ...a mail's brief names its ideas, and an idea's own links (ActionJson) are read in Python: census_scope's `links`
    """SELECT 'idea', CAST(json_extract(j.value,'$.id') AS TEXT) FROM reach r JOIN message t ON r.k='message' AND t.MessageId=r.i
        JOIN json_each(CASE WHEN json_valid(t.Brief) AND json_type(t.Brief,'$.ideas')='array' THEN json_extract(t.Brief,'$.ideas') END) j
        WHERE j.type='object'"""]) + ')\nSELECT k, i FROM reach LIMIT ?'
# ...and what no write names: an idea's own links, a task an idea became, and a run or file with no parent (its insert leaves no dirty row)
_LOOSE = '''SELECT 'idea', IdeaId, ActionJson, MessageId FROM idea
    UNION ALL SELECT 'task', TaskId, SourceRef, NULL FROM task WHERE SourceRef LIKE 'assistant:idea:%'
    UNION ALL SELECT 'run', RunId, NULL, NULL FROM run WHERE TaskId IS NULL
    UNION ALL SELECT 'attachment', AttachmentId, NULL, NULL FROM attachment WHERE MessageId IS NULL'''


def _action(row):
    "An idea's ActionJson as the census reads it."
    try: return json.loads(row.get('ActionJson') or '{}')
    except (ValueError, TypeError): return {}


def census_scope(cur, seeds, diagnostics=()):
    """The (kind, id) nodes - entities, and ('item', ItemId) - a census must read to plan every write `seeds` can move: closed under
    every link plan_membership follows, so its groups are whole and its items hold all their members. None past CENSUS_SCOPE."""
    links, loose = collections.defaultdict(set), set()
    def tie(a, b): links[a].add(b); links[b].add(a)
    for kind, lid, text, mid in cur.execute(_LOOSE):
        node = (kind, str(lid))
        if kind == 'task': tie(node, ('idea', text[len('assistant:idea:'):]))
        elif kind != 'idea': loose.add(node)
        else:
            a = _action({'ActionJson': text}); a = a if isinstance(a, dict) else {}
            for k, v in (('message', mid), ('task', a.get('tid')), ('message', a.get('mid'))):
                if v is not None: tie(node, (k, str(v)))
    for d in diagnostics:    # what a full census said of a row that names no other: a brief's idea not yet made, a run or a file with no parent
        if d['code'] == 'unknown_brief_idea': tie(('message', d['local_id']), ('idea', str((d.get('detail') or {}).get('idea_id'))))
        elif d['code'] in ('dangling_run_task', 'dangling_attachment_message'): loose.add((d['entity_kind'], d['local_id']))
    scope, todo = set(), {(k, str(i)) for k, i in seeds if i not in (None, '')} | loose
    while todo - scope:
        got = {(k, str(i)) for k, i in cur.execute(_REACH, (json.dumps(sorted(scope | todo)), CENSUS_SCOPE + 1))
               if k is not None and i is not None}
        if len(got) > CENSUS_SCOPE: return None
        scope, todo = got, {b for a in got for b in links.get(a, ())}
    return scope


def plan_since(cur, mark, diagnostics, *, stamp, new_item_id):
    """plan_membership of only what the writes after dirty row `mark` can move: the same writes, and the same diagnostics, a full census
    makes - or None when that reach is not known, not small, or holds a conflict, and the census must run in full."""
    from . import processing_rail
    if mark is None or sqlite3.sqlite_version_info < (3, 34): return None     # _REACH's several recursive arms are SQLite 3.34's
    rows = processing_rail.dirty_since(cur, mark)[1]
    if rows is None or any(k == 'setting' and i in CENSUS_SETTINGS for k, i in rows): return None
    if (scope := census_scope(cur, [(k, i) for k, i in rows if k != 'setting'], diagnostics)) is None: return None
    ops, result = plan_membership(census_inputs(cur, scope), stamp=stamp, new_item_id=new_item_id)
    if result['conflicts']: return None
    kept = [d for d in diagnostics if (d['entity_kind'], d['local_id']) not in scope]
    return ops, {**result, 'diagnostics': sorted(kept + result['diagnostics'], key=lambda row: json.dumps(row, sort_keys=True))}


def reconcile_membership(cur, *, stamp, new_item_id):
    """Read and apply one census inside ``cur``'s transaction, all of it - the settle's road, which must see its own answer."""
    ops, result = plan_membership(census_inputs(cur), stamp=stamp, new_item_id=new_item_id)
    for q, p in ops: cur.execute(q, p)
    return result


def plan_membership(inputs, *, stamp, new_item_id):
    """One uncapped raw-identity census over census_inputs(): (the writes it makes, in order, as (sql, params); its result).
    Pure - it reads nothing but `inputs`, so it is worked out with no lock held, and its writes applied by whoever holds one."""
    ops = []
    tasks, messages, reviews, ideas = inputs['tasks'], inputs['messages'], inputs['reviews'], inputs['ideas']
    attachments, runs, current_rows = inputs['attachments'], inputs['runs'], inputs['current_rows']
    # the two this pass adds to as it plans: copies, so what it was handed stays as read
    item_rows, have_aliases = dict(inputs['item_rows']), dict(inputs['aliases'])
    live = collections.Counter(r['ItemId'] for r in current_rows)     # active members per item, kept as the plan writes
    current = {}
    conflicts, diagnostics = [], []
    roots = {}

    def follow_loaded(item_id):
        # a redirect followed over the rows just read, memoised: one SELECT per member was ~10k a pass
        if item_id not in roots:
            seen, at = set(), item_id
            while at and at not in seen:
                seen.add(at)
                if at not in item_rows: roots[item_id] = None; break
                if not item_rows[at].get('RedirectItemId'): roots[item_id] = at; break
                at = item_rows[at]['RedirectItemId']
            else: raise ValueError(f'processing item redirect cycle at {item_id}')
        return roots[item_id]

    for row in current_rows:
        exact = (row['EntityKind'], row['LocalId'])
        root = follow_loaded(row['ItemId'])
        if root is None:
            conflicts.append(_problem('missing_member_item', *exact, item_id=row['ItemId']))
            continue
        if exact in current:
            conflicts.append(_problem('duplicate_active_membership', *exact))
            continue
        current[exact] = {'row': row, 'root': root}

    groups = {}

    def add_group(key, kind, primary):
        groups[key] = {'key': key, 'kind': kind, 'primary': primary, 'entities': {primary}}

    for tid in sorted(tasks, key=_id_key):
        add_group(('task', tid), 'task', ('task', tid))

    message_group = {}
    for mid, row in sorted(messages.items(), key=lambda pair: _id_key(pair[0])):
        task_id = None if row.get('TaskId') is None else str(row['TaskId'])
        if task_id in tasks:
            key = ('task', task_id)
        else:
            if task_id is not None:
                diagnostics.append(_problem('dangling_message_task', 'message', mid,
                                            task_id=task_id))
            key = ('message', mid)
            add_group(key, 'message', ('message', mid))
        groups[key]['entities'].add(('message', mid))
        message_group[mid] = key

    frozen = set()
    for rid, row in sorted(reviews.items(), key=lambda pair: _id_key(pair[0])):
        mid = None if row.get('MessageId') is None else str(row['MessageId'])
        tid = None if row.get('TaskId') is None else str(row['TaskId'])
        message_parent = message_group.get(mid)
        task_parent = ('task', tid) if tid in tasks else None
        if mid is not None and message_parent is None:
            diagnostics.append(_problem('dangling_review_message', 'review', rid,
                                        message_id=mid))
        if tid is not None and task_parent is None:
            diagnostics.append(_problem('dangling_review_task', 'review', rid,
                                        task_id=tid))
        if message_parent is not None and task_parent is not None and message_parent != task_parent:
            conflicts.append(_problem('contradictory_review_parents', 'review', rid,
                                      message_id=mid, task_id=tid))
            frozen.add(('review', rid))
            continue
        # MessageId has strict precedence.  A non-null dangling MessageId never
        # silently falls through to an otherwise valid TaskId.
        if message_parent is not None:
            key = message_parent
        elif mid is None and task_parent is not None:
            key = task_parent
        else:
            key = ('review', rid)
            add_group(key, 'review', ('review', rid))
        groups[key]['entities'].add(('review', rid))

    # an idea and the task it became (or the task it is about) are ONE thing on the rail: two roots
    # drew two rows wearing the same TQ ref (the owner, 2026-09-07), and the idea row outlived the task
    spawned = {str(r.get('SourceRef') or ''): tid for tid, r in tasks.items()}
    for iid, row in sorted(ideas.items(), key=lambda pair: _id_key(pair[0])):
        action = _action(row)
        tid = str(action.get('tid')) if action.get('tid') else spawned.get(f'assistant:idea:{iid}')
        # ...and a line about a MAIL that became work AFTER the line was said is about that task: keyed by the mail alone, it
        # stayed a root of its own when the owner made a task of the mail, and drew a second row beside the task's (2026-10-28).
        # Only a task made since: a line said over a task that already stood carries its tid when the task was open
        # (assistant.parse), and one about work closed before it stands alone, or the closed row would file it (I6)
        on = message_group.get(str(action.get('mid'))) if not tid and action.get('mid') else None
        if on and on[0] == 'task' and str(tasks[on[1]].get('CreatedAt') or '') >= str(row.get('FirstSeen') or '~'): tid = on[1]
        key = ('task', tid) if tid in tasks else ('idea', iid)
        if key[0] == 'idea': add_group(key, 'idea', ('idea', iid))
        groups[key]['entities'].add(('idea', iid))

    for aid, row in sorted(attachments.items(), key=lambda pair: _id_key(pair[0])):
        mid = None if row.get('MessageId') is None else str(row['MessageId'])
        key = message_group.get(mid)
        if key is None:
            diagnostics.append(_problem('dangling_attachment_message', 'attachment', aid,
                                        message_id=mid))
        else:
            groups[key]['entities'].add(('attachment', aid))

    for run_id, row in sorted(runs.items(), key=lambda pair: _id_key(pair[0])):
        tid = None if row.get('TaskId') is None else str(row['TaskId'])
        key = ('task', tid) if tid in tasks else None
        if key is None:
            diagnostics.append(_problem('dangling_run_task', 'run', run_id, task_id=tid))
        else:
            groups[key]['entities'].add(('run', run_id))

    ordered_groups = sorted(groups.values(), key=_group_key)
    assigned_roots = set()
    targets = {}
    created_item_ids = set()
    first_member_by_root = {}
    for found in current.values():
        member_id = int(found['row']['MemberId'])
        first_member_by_root[found['root']] = min(
            member_id, first_member_by_root.get(found['root'], member_id))

    def root_order(item_id):
        row = item_rows.get(item_id) or {}
        return (str(row.get('CreatedAt') or ''), first_member_by_root.get(item_id, 2 ** 63), item_id)

    # A message being reassigned must never let an earlier-sorted new task steal
    # the durable root of a later task. Reserve every unambiguous task root before
    # considering any member-derived candidate.
    reserved_for = {}
    for group in ordered_groups:
        if group['kind'] != 'task':
            continue
        found = current.get(group['primary'])
        if found:
            reserved_for.setdefault(found['root'], group['key'])

    for group in ordered_groups:
        candidates = {current[e]['root'] for e in group['entities'] if e in current}
        preferred = None
        if group['kind'] == 'task':
            task_current = current.get(group['primary'])
            if (task_current and task_current['root'] not in assigned_roots
                    and reserved_for.get(task_current['root']) == group['key']):
                preferred = task_current['root']
        if preferred is None:
            available = sorted((root for root in candidates if root not in assigned_roots
                                and reserved_for.get(root, group['key']) == group['key']),
                               key=root_order)
            preferred = available[0] if available else None
        if preferred is None:
            preferred = new_item_id()
            ops.append(('''INSERT INTO processing_item
                (ItemId,Kind,CreatedAt,UpdatedAt) VALUES (?,?,?,?)''',
                (preferred, group['kind'], stamp, stamp)))
            created_item_ids.add(preferred)
            item_rows[preferred] = {'ItemId': preferred, 'Kind': group['kind'],
                                    'CreatedAt': stamp, 'UpdatedAt': stamp,
                                    'RedirectItemId': None}
        assigned_roots.add(preferred)
        targets[group['key']] = preferred

    desired = {}
    for group in ordered_groups:
        target = targets[group['key']]
        for entity in group['entities']:
            desired[entity] = target

    raw_entities = ({('task', key) for key in tasks} |
                    {('message', key) for key in messages} |
                    {('review', key) for key in reviews} |
                    {('idea', key) for key in ideas} |
                    {('attachment', key) for key in attachments} |
                    {('run', key) for key in runs})
    retired_members, retired_ids = 0, set()
    moved_members = 0
    moved_destinations = {}
    touched_items = set()
    for entity, found in sorted(current.items(), key=lambda pair: _entity_key(pair[0])):
        if entity[0] not in MANAGED_ENTITY_KINDS or entity in frozen:
            continue
        target = desired.get(entity)
        stale_item = found['row']['ItemId'] != found['root']
        if entity not in raw_entities or target is None or found['root'] != target or stale_item:
            ops.append(('UPDATE processing_member SET RetiredAt=? WHERE MemberId=?', (stamp, found['row']['MemberId'])))
            retired_ids.add(found['row']['MemberId']); live[found['row']['ItemId']] -= 1
            retired_members += 1
            touched_items.add(found['root'])
            if target is not None:
                moved_members += 1
                moved_destinations.setdefault(found['root'], set()).add(target)

    # the active rows after the retirements above: what was read, less what this pass retired (re-SELECTed, ~17k rows a pass)
    active = {(r['EntityKind'], r['LocalId']): dict(r) for r in current_rows if r['MemberId'] not in retired_ids}
    created_members = 0
    primaries = {r['ItemId'] for r in active.values() if r['Role'] == 'primary'}   # kept current below: two SELECTs per group were ~9k a pass
    for group in ordered_groups:
        target = targets[group['key']]
        have_primary = target in primaries
        entities = sorted(group['entities'], key=_entity_key)
        entities.sort(key=lambda entity: entity != group['primary'])
        for entity in entities:
            if entity in active:
                continue
            role = ('primary' if not have_primary and entity == group['primary'] else
                    'attachment' if entity[0] == 'attachment' else
                    'work' if entity[0] == 'run' else 'member')
            if role == 'primary':
                have_primary = True; primaries.add(target)
            ops.append(('''INSERT INTO processing_member
                (ItemId,EntityKind,LocalId,Role,JoinedAt) VALUES (?,?,?,?,?)''',
                (target, entity[0], entity[1], role, stamp)))
            live[target] += 1
            active[entity] = {'ItemId': target, 'EntityKind': entity[0],
                              'LocalId': entity[1], 'Role': role}
            created_members += 1
            touched_items.add(target)

        # A deleted old primary can leave unchanged members behind.  Preserve the
        # old row as history, then promote the group's preferred surviving entity.
        if target not in primaries:
            chosen = next((entity for entity in entities if entity in active), None)
            if chosen is not None:
                primaries.add(target)
                ops.append(('UPDATE processing_member SET RetiredAt=? WHERE EntityKind=? AND LocalId=? AND RetiredAt IS NULL',
                            (stamp, *chosen)))
                ops.append(('''INSERT INTO processing_member
                    (ItemId,EntityKind,LocalId,Role,JoinedAt) VALUES (?,?,?,?,?)''',
                    (target, chosen[0], chosen[1], 'primary', stamp)))
                retired_members += 1
                created_members += 1
                touched_items.add(target)

    # Generated legacy aliases identify exact local entities.  Existing provider
    # aliases, scopes and provenance are never inferred or rewritten here.
    alias_specs = []
    for tid in sorted(tasks, key=_id_key):
        alias_specs.extend((value, 'task', tid) for value in
                           (f'task:{tid}', f'agent:{tid}', f'wrap:{tid}'))
    for mid, row in sorted(messages.items(), key=lambda pair: _id_key(pair[0])):
        alias_specs.append((f'msg:{mid}', 'message', mid))
        if row.get('Channel') == 'report':
            alias_specs.append((f'report:{mid}', 'message', mid))
    alias_specs.extend((f'review:{rid}', 'review', rid) for rid in sorted(reviews, key=_id_key)
                       if ('review', rid) not in frozen)
    alias_specs.extend((f'idea:{iid}', 'idea', iid) for iid in sorted(ideas, key=_id_key))
    created_aliases = 0
    for value, entity_kind, local_id in alias_specs:
        old = have_aliases.get(value)
        if old and (old['EntityKind'], old['LocalId']) != (entity_kind, local_id):
            conflicts.append(_problem('legacy_alias_collision', entity_kind, local_id,
                                      value=value, existing_entity_kind=old['EntityKind'],
                                      existing_local_id=old['LocalId']))
            continue
        if old:
            continue
        ops.append(('''INSERT INTO processing_alias
            (Namespace,Scope,Value,EntityKind,LocalId,Provenance,CreatedAt)
            VALUES ('legacy_funnel','local',?,?,?,'processing-membership',?)''',
            (value, entity_kind, local_id, stamp)))
        have_aliases[value] = {'EntityKind': entity_kind, 'LocalId': local_id}
        created_aliases += 1
        target = desired.get((entity_kind, local_id))
        if target:
            touched_items.add(target)

    desired_relations = set()
    for iid, row in sorted(ideas.items(), key=lambda pair: _id_key(pair[0])):
        mid = None if row.get('MessageId') is None else str(row['MessageId'])
        if mid is not None:
            if mid in messages:
                desired_relations.add(('message', mid, 'idea', iid, 'mentions'))
            else:
                diagnostics.append(_problem('dangling_idea_message', 'idea', iid,
                                            message_id=mid))
    for mid, row in sorted(messages.items(), key=lambda pair: _id_key(pair[0])):
        raw_brief = row.get('Brief')
        if not raw_brief:
            continue
        try:
            brief = json.loads(raw_brief)
        except (TypeError, ValueError, json.JSONDecodeError):
            diagnostics.append(_problem('malformed_message_brief', 'message', mid))
            continue
        entries = brief.get('ideas') if isinstance(brief, dict) else None
        if entries is None:
            continue
        if not isinstance(entries, list):
            diagnostics.append(_problem('malformed_brief_ideas', 'message', mid))
            continue
        for entry in entries:
            idea_id = entry.get('id') if isinstance(entry, dict) else None
            idea_id = None if idea_id is None else str(idea_id)
            if idea_id not in ideas:
                diagnostics.append(_problem('unknown_brief_idea', 'message', mid,
                                            idea_id=idea_id))
                continue
            desired_relations.add(('message', mid, 'idea', idea_id, 'mentions'))

    active_relations = inputs['relations']
    existing_relations = set()
    retired_relations = 0
    for row in active_relations:
        key = (row['FromEntityKind'], row['FromLocalId'], row['ToEntityKind'],
               row['ToLocalId'], row['Kind'])
        if row['Provenance'] in MANAGED_RELATION_PROVENANCE:
            if key not in desired_relations:
                ops.append(('UPDATE processing_relation SET RetiredAt=? WHERE RelationId=?', (stamp, row['RelationId'])))
                retired_relations += 1
                for entity in ((key[0], key[1]), (key[2], key[3])):
                    if entity in active:
                        touched_items.add(follow_loaded(active[entity]['ItemId']))
                continue
        existing_relations.add(key)
    created_relations = 0
    for key in sorted(desired_relations):
        if key in existing_relations:
            continue
        ops.append(('''INSERT INTO processing_relation
            (FromEntityKind,FromLocalId,ToEntityKind,ToLocalId,Kind,Provenance,CreatedAt)
            VALUES (?,?,?,?,?,'processing-membership',?)''', (*key, stamp)))
        created_relations += 1
        for entity in ((key[0], key[1]), (key[2], key[3])):
            if entity in active:
                touched_items.add(follow_loaded(active[entity]['ItemId']))

    def follow_now(item_id):
        # follow_loaded with this pass's own redirects in it: one redirect below can be where the next one lands
        seen = set()
        while item_id and item_id not in seen:
            seen.add(item_id); row = item_rows.get(item_id)
            if not row: return None
            if not row.get('RedirectItemId'): return item_id
            item_id = row['RedirectItemId']
        raise ValueError(f'processing item redirect cycle at {item_id}')

    redirected_items = 0
    for source, destinations in sorted(moved_destinations.items()):
        if source in destinations or len(destinations) != 1:
            continue
        if live[source] > 0: continue
        target = follow_now(next(iter(destinations)))
        if target and target != source:
            row = item_rows.get(source)
            if row and not row.get('RedirectItemId'):
                ops.append(('''UPDATE processing_item SET RedirectItemId=?,ContextRevision=NULL,
                    ViewRevision=NULL,UpdatedAt=? WHERE ItemId=?''', (target, stamp, source)))
                item_rows[source] = {**row, 'RedirectItemId': target}; redirected_items += 1
            touched_items.add(target)

    for group in ordered_groups:
        target = targets[group['key']]
        row = item_rows.get(target) or {}
        if row.get('Kind') != group['kind']:
            ops.append(('''UPDATE processing_item SET Kind=?,ContextRevision=NULL,
                ViewRevision=NULL,UpdatedAt=? WHERE ItemId=?''', (group['kind'], stamp, target)))
            touched_items.add(target)
    for item_id in sorted(item for item in touched_items if item):
        ops.append(('''UPDATE processing_item SET ContextRevision=NULL,ViewRevision=NULL,
            UpdatedAt=? WHERE ItemId=?''', (stamp, item_id)))

    conflicts.sort(key=lambda row: json.dumps(row, sort_keys=True))
    diagnostics.sort(key=lambda row: json.dumps(row, sort_keys=True))
    return ops, {
        'created_items': len(created_item_ids),
        'created_members': created_members,
        'moved_members': moved_members,
        'retired_members': retired_members,
        'redirected_items': redirected_items,
        'created_aliases': created_aliases,
        'created_relations': created_relations,
        'retired_relations': retired_relations,
        'conflicts': conflicts,
        'diagnostics': diagnostics,
    }
