"""A SYSTEM HE APPROVED FOR A TASK IS READ THERE WITHOUT ASKING (the owner, 2026-12-18: "one press on a system grants READING on that system
for that task - any command that only reads (git status/log, python scripts that read, ssh into it to read, queries, listings), not a fixed
cmdlet list. Anything that WRITES, changes, deletes, sends, pays, installs or deploys there is still its own card every time. Secrets always a
card."). The yes is per task, system and account, sealed by the server that saw the press, ended by Close or his End access. What "only reads"
means is no list of this file's: it is what the roads that already read a line say of it (effects), judged by the one rulebook
(presspolicy.system_eligible). A program's own work is not on its line: a script that writes reads as the script it is."""
import contextlib
import contextvars
import hashlib
import hmac
import json
import os
import socket
import uuid

from . import presspolicy as policy

FILING = contextvars.ContextVar('filing_list', default=False)
CHOICE = contextvars.ContextVar('system_choice', default={})
CALL = contextvars.ContextVar('originating_call', default='')
ACTION = 'system_access'
fresh = lambda: uuid.uuid4().hex


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def target(cmd, shell=''):
    """(transport, endpoint, account) of the ONE system a line runs on: this computer as this account, or the other computer its remoting tool
    names by its own grammar (shellgate.elsewhere). None where it names several, or one the line does not spell out."""
    import getpass
    from . import shellgate
    far = [(dict(icm='invoke-command').get(tool, tool), host, who) for tool, host, who in shellgate.elsewhere(cmd)]
    if not far: return 'local', socket.gethostname(), getpass.getuser()
    return far[0] if len(set(far)) == 1 and all(far[0]) else None


def effects(store, tid, cmd, cwd, shell='', known=None):
    """EVERYTHING A LINE DOES, AS THE RULEBOOK'S ACTS - what waits and what runs alike - or None for a line no yes lets run. Read by the roads
    that already read a line, each once: the gate's sequence (gate.judged: what it reads outside, its steps by the shell's grammar), every
    path it reads (readgate), a word no one can read until it runs, what it writes or changes by its program's own grammar - in its own
    folders too (shellgate.changes) - a program whose own steps the line does not show (shellgate.runs), and a secret it reads (floor.secret)."""
    from . import floor, gate, readgate, shellgate
    # ...`known`: the line's steps as the gate's sequence already read them for this call (gate.judged) - never read twice
    if known is None:
        no, *read = gate.judged(store, tid, cmd, cwd)
        if no: return
        known = [a for part in read for a in part]
    un = []
    ps = readgate.command_paths(cmd, cwd, readgate.env_for(store, tid, cwd), unread=un)
    out = [*known, *readgate.judge(store, tid, ps, cwd, unread=un, every=True)[0], *shellgate.changes(cmd, cwd), *shellgate.runs(cmd)]
    if un or None in ps: out.append(policy.act('unknown', 'reach a path that cannot be read until it runs'))
    if why := floor.secret(cmd, cwd, shell): out.append(policy.act('secret', why))
    return out


def _database_id(store):
    # A restored copy must not inherit the approvals from a different file.
    path = store._one("PRAGMA database_list")['file']
    if not path: return 'memory'
    info = os.stat(path)
    return digest([os.path.realpath(path), info.st_dev, info.st_ino])[:20]


def lifetime(store, tid, create=False):
    row = store._one('SELECT Life FROM system_life WHERE TaskId=?', (tid,))
    if not row and not create: return
    installation = _database_id(store) + '-'
    if row and row['Life'].startswith(installation): return row['Life']
    if create:
        with store.one_write():
            if row: store._exec('DELETE FROM system_life WHERE TaskId=? AND Life=?', (tid, row['Life']))
            store._exec("""INSERT OR IGNORE INTO system_life SELECT TaskId,? FROM task
                        WHERE TaskId=? AND Status NOT IN ('done','dropped')""", (installation + fresh(), tid))
        return lifetime(store, tid)


def plan(store, tid, p, create=False, extra=(), known=None):
    """What his yes to a system would stand for, for the command card `p` - None where the line is no reading of one system he can be asked
    about: it does more than read (presspolicy.system_eligible over effects), or names no one computer and account."""
    from . import gate, shellgate, workstreams
    cmd, cwd = p.get('command'), p.get('cwd')
    if not cmd or len(cmd) > 16000 or p.get('argv') or p.get('reads') or not cwd or gate.theirs(store, tid): return
    if not os.path.isabs(cwd) or not os.path.isdir(cwd) or cwd.startswith(('\\\\', '//')): return
    shell = p.get('shell') or 'Bash'
    does = effects(store, tid, cmd, cwd, shell, known)
    if does is None or not policy.system_eligible([*does, *extra]): return
    resolved = target(cmd, shell)
    if not resolved: return
    transport, endpoint, account = resolved
    if (transport == 'local') == any(a['kind'] == 'remote_run' for a in does): return
    scope = dict(transport=transport, endpoint=endpoint, account=account, launcher=socket.gethostname(),
                 profile=workstreams.of_task(store, int(tid)) or '', owner=os.path.realpath(os.path.expanduser('~')),
                 executable=os.path.realpath(shellgate._shell_exe(shell)))
    life = lifetime(store, tid, create)
    if not life: return
    return {'scope': digest(scope), 'life': life, 'profile': scope['profile'], 'system': endpoint, 'account': account, 'transport': transport,
            'fingerprint': digest([cmd, cwd, os.path.realpath(cwd), shell, scope])}


def _signature(tid, record):
    return policy._seal(tid, [ACTION, digest(record)], ACTION, 0)


def active(store, tid, offer):
    if not offer or lifetime(store, tid) != offer['life']: return
    anchor = store._one('SELECT * FROM system_current WHERE Life=? AND Scope=?', (offer['life'], offer['scope']))
    if not anchor or not anchor['Decision']: return
    issues, ended = {}, set()
    for row in store._rows("SELECT Detail FROM audit WHERE EntityType='task' AND EntityId=? AND Action=?", (tid, ACTION)):
        try:
            record = json.loads(row['Detail'])
            sig = record.pop('sig')
            if record['life'] != offer['life'] or record['scope'] != offer['scope']: continue
            if not hmac.compare_digest(sig, _signature(tid, record)): return
            if record['action'] == 'end': ended.add(record['id'])
            elif record['action'] == 'issue': issues[record['id']] = record
        except (ValueError, KeyError, TypeError, AttributeError): return
    if set(issues) - ended == {anchor['Decision']}: return issues[anchor['Decision']]


def _write(store, tid, record):
    store.audit('task', tid, ACTION, 'owner', 'human', {**record, 'sig': _signature(tid, record)})


def end(store, tid, decision):
    with store.lock:
        row = store._one('SELECT * FROM system_current WHERE Life=? AND Decision=?', (lifetime(store, tid), decision))
        if not row: return False
        store._exec("UPDATE system_current SET Decision=NULL WHERE Life=? AND Scope=?", (row['Life'], row['Scope']))
        _write(store, tid, dict(action='end', life=row['Life'], scope=row['Scope'], id=decision, review=row['ReviewId']))
        store.audit('task', int(tid), policy.DECIDED, 'owner', 'human', {'answer': 'ended'})       # ...and what his yes to a kind of thing covered there (gate.like_key)
        store._poke('task-changed', task_id=int(tid))
        return True


def issue(store, tid, rid, offer):
    with store.one_write():
        if current := active(store, tid, offer): return current
        if lifetime(store, tid) != offer['life']: raise ValueError('Task closed. Request a new card.')
        record = dict(action='issue', id=fresh(), review=rid, life=offer['life'], scope=offer['scope'],
                      fingerprint=offer['fingerprint'], system=offer['system'], account=offer['account'])
        _write(store, tid, record)
        store._exec('INSERT OR REPLACE INTO system_current VALUES (?,?,?,?)',
                    (record['life'], record['scope'], record['id'], rid))
        if not active(store, tid, offer): raise ValueError('Access could not be verified')
        return record


@contextlib.contextmanager
def choice(selected):
    token = CHOICE.set(selected)
    try: yield
    finally: CHOICE.reset(token)


def authorize(store, tid, p):
    """Called only after the review was claimed and its press checks succeeded."""
    rid, offer = p.get('review'), p.get('system_offer')
    if not offer or not (rid or p.get('access_id')): return      # ...a run no press of a card started names no card to grant from
    if plan(store, tid, p) != offer: raise ValueError('The task, command or system changed. Request a new card.')
    with store.lock:
        if lifetime(store, tid) != offer['life']: raise ValueError('Task closed')
        row = store.get_review(rid)
        if not row or row['Status'] != 'pending' or json.loads(row['DraftText']).get('system_offer') != offer:
            raise ValueError('This approval has already been used')
        if p.get('access_id'):
            if (active(store, tid, offer) or {}).get('id') != p['access_id']:
                raise ValueError('Not run - access ended')
        elif CHOICE.get().get(rid) == json.loads(row['DraftText']):
            # Each scope can be issued only once per press. Later selected
            # rows stay pinned even if End and a fresh approval intervene.
            decisions = CHOICE.get().setdefault('decisions', {})
            if offer['scope'] in decisions:
                expected = decisions[offer['scope']]
                if expected: p['access_id'] = expected
                if expected and (active(store, tid, offer) or {}).get('id') != expected:
                    raise ValueError('Not run - access ended')
                return
            decisions[offer['scope']] = None
            try:
                granted = issue(store, tid, rid, offer)
                decisions[offer['scope']] = p['access_id'] = granted['id']
                store._exec('UPDATE review SET GrantId=?,GrantReview=? WHERE ReviewId=?', (granted['id'], granted['review'], rid))
            except Exception:
                store._exec('UPDATE review SET AccessError=? WHERE ReviewId=?',
                            ('Access could not be saved. Running once only.', rid))


def recheck(store, tid, p):
    if offer := p.get('system_offer'):
        from . import gate, workstreams
        if lifetime(store, tid) != offer['life']: raise ValueError('Not run - task closed')
        if gate.theirs(store, tid) or (workstreams.of_task(store, int(tid)) or '') != offer.get('profile', ''):
            raise ValueError('Not run - task identity changed')
        if p.get('access_id') and (active(store, tid, offer) or {}).get('id') != p['access_id']:
            raise ValueError('Not run - access ended')


def prepare(store, tid, line, cwd, known=None):
    from . import general, shellgate
    cwd = os.path.normpath(os.path.join(general.workdir(store, tid), cwd or ''))
    if not os.path.isdir(cwd) or not isinstance(line, str) or not line.strip(): return
    p = dict(command=line.strip(), cwd=cwd, action='shell_act', sid='propose',
             shell='PowerShell' if os.name == 'nt' else 'Bash')
    offer = plan(store, tid, p, known=known)
    if not offer or not (grant := active(store, tid, offer)): return
    if shellgate.as_him(store, tid, p['command'], cwd)[1]: return
    return {**p, 'system_offer': offer, 'access_id': grant['id']}, grant


def automatic(store, tid, args, call_id=None, known=None):
    """Preflight the entire call. None routes it to the ordinary approval path."""
    from . import bulkcard, commandrun, gate
    life = lifetime(store, tid)
    from . import demo
    if not life or demo.enabled() or gate.theirs(store, tid) or args.get('replaces') or args.get('versions'): return
    items = args.get('items', [{}])
    if not isinstance(items, list) or not 0 < len(items) <= 500: return
    work = []
    for it in items:
        if not isinstance(it, dict): return
        item = {**args, **it}
        if item.get('kind') != 'command' or item.get('replaces'): return
        work.append((item.get('text'), item.get('cwd')))
    call = call_id or CALL.get() or fresh()
    fingerprint = digest(work)
    def previous():
        rows = store._rows('SELECT * FROM review WHERE SystemLife=? AND OriginCall=? ORDER BY ReviewId', (life, call))
        if not rows: return
        if len(rows) != len(work) or any(r['PlanHash'] != fingerprint for r in rows):
            raise ValueError('Changed command under an existing call ID')
        return answer(rows)
    if prior := previous(): return prior
    if call_id or CALL.get():
        # Redelivery of the call that raised the original approval must never
        # become a new automatic call under the grant that press just issued.
        seen = store._rows("""SELECT * FROM review WHERE TaskId=? AND Kind='action'
            AND json_valid(DraftText) AND json_extract(DraftText,'$.origin_call')=?
            AND json_extract(DraftText,'$.system_offer.life')=? ORDER BY ReviewId""", (tid, call, life))
        if seen:
            if any(r['Status'] in ('pending', 'held') for r in seen): return
            saved = [json.loads(r['DraftText']) for r in seen]
            if len(work) != len(saved) or any(str(line).strip() != p['command'] or
                    (cwd and os.path.isabs(cwd) and os.path.normpath(cwd) != p['cwd'])
                    for (line, cwd), p in zip(work, saved)):
                raise ValueError('Changed command under an existing approval call ID')
            receipts = [(json.loads(r['FinalText'] or '{}').get('result') or {}) for r in seen]
            return {'ok': all(r['Status'] == 'approved' and result.get('execution') in (None, 'finished') and result
                              for r, result in zip(seen, receipts)), 'results': receipts, 'redelivered': True}
    if store._one("""SELECT 1 FROM review WHERE SystemLife=? AND PlanHash=?
                     AND json_extract(FinalText, '$.result.execution')='unknown'""", (life, fingerprint)):
        raise ValueError('Earlier execution has an unknown outcome. Check the system before retrying.')
    plans = []
    for line, cwd in work:
        if not (pair := prepare(store, tid, line, cwd, known if len(work) == 1 else None)): return
        plans.append(pair)
    key, attempt = bulkcard.new_key(), fresh()
    with store.one_write():
        if prior := previous(): return prior
        if any(active(store, tid, p['system_offer']) != grant for p, grant in plans): return
        for pos, (p, grant) in enumerate(plans):
            store.add_automatic(tid, key, attempt, pos, call, fingerprint, p, grant)
    store._poke('task-changed', task_id=int(tid))
    commandrun.execute(store, key, attempt)
    return answer(bulkcard.rows(store, key))


def answer(rows):
    results = []
    for r in rows:
        result = json.loads(r['FinalText'])['result']
        results.append({'review': r['ReviewId'], **result})
    done = sum(x.get('execution') == 'finished' for x in results)
    return {'ok': done == len(rows), 'done': f'{done} of {len(rows)} done', 'results': results, 'batch': rows[0]['Batch']}


def history(store, tid):
    from . import gate, redact
    if gate.theirs(store, tid): return {'grants': [], 'runs': []}
    grants = []
    for row in store._rows('SELECT * FROM system_current WHERE Life=? AND Decision IS NOT NULL', (lifetime(store, tid),)):
        found = active(store, tid, {'life': row['Life'], 'scope': row['Scope']})
        if found: grants.append(found)
    runs = []
    for r in store._rows("SELECT * FROM review WHERE TaskId=? AND OriginCall IS NOT NULL ORDER BY ReviewId", (tid,)):
        p = json.loads(r['FinalText'])
        result = p['result']
        runs.append({'review': r['GrantReview'], 'attempt': r['AttemptId'], 'batch': r['Batch'],
                     'command': redact.scrub(p['command']), 'system': p['system_offer']['system'],
                     'state': result['execution'], 'exit': result.get('exit'), 'secs': result.get('secs'),
                     'output': redact.scrub(result.get('said') or r.get('ActError') or '')})
    return {'grants': grants, 'runs': runs}
