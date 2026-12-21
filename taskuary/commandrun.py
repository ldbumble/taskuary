"""One settlement owner for ordered commands. Process records outlive the worker."""
import contextvars
import json
import os
import threading
import time
from . import serve

LAUNCH = contextvars.ContextVar('owner_launch', default=None)
CURRENT = contextvars.ContextVar('command_attempt', default=None)


def outcome(run, state, *, output=None):
    from . import shellgate
    rc = state.get('exit')
    m = serve._meta(run)
    if output is None:
        output = serve.printed(m) if m else (state.get('tail', ''), 0)
    said, left = output
    why = ('Stopped' if state.get('stopped') else 'Outcome unknown' if rc is None else
           shellgate.failed(said, rc, '') if rc or shellgate._FAILED_LINE.search(said) else '')
    return {'run': run, 'exit': rc, 'secs': state.get('secs'), 'said': said, **({'left': left, 'log': os.path.basename(str(m.get('log') or ''))} if left else {}),
            'execution': 'unknown' if rc is None and not state.get('stopped') else 'failed' if why else 'finished'}, why


def settle(store, rid, run, state, *, output=None):
    from . import ledger
    result, why = outcome(run, state, output=output)
    with store.one_write():
        row = store.get_review(rid)
        old = json.loads(row.get('FinalText') or '{}').get('result') or {}
        if old.get('run') != run or old.get('execution') not in ('running', 'unknown'): return
        if not store.review_execution(row, result, why if result['execution'] == 'failed' else None): return
        if row.get('Batch'):
            store._exec('UPDATE review SET Went=? WHERE ReviewId=?', (why or 'ok', rid))
        if not why: ledger.went(store, rid, result)
        if row.get('OriginCall'):
            store.audit('review', rid, 'automatic_result', 'agent', 'agent',
                        {'run': run, 'grant': row['GrantId'], 'outcome': result['execution'], 'exit': result['exit']})
    if (m := serve._meta(run)) and serve.finite(m) and m.get('review') == rid:
        with serve._LOCK:
            serve.RUNS.pop(run, None)
            serve._save({**m, 'done': True, 'told': True})
    return why or 'ok'


def wait(store, rid, run, cancelled=lambda: False):
    stopping = False
    while (state := serve.state(run)).get('running'):
        if not stopping and cancelled(): stopping = serve.stop(run)
        if not stopping and state.get('url') and serve._meta(run).get('managed'):
            row = store.get_review(rid)
            result = {'run': run, 'url': state['url'], 'execution': 'listening', 'said': 'Listening'}
            if store.review_execution(row, result):
                serve.watch(store, run)
                return 'ok'
        time.sleep(.12)
    return settle(store, rid, run, state) or (store.get_review(rid) or {}).get('Went') or 'Outcome unknown'


def recover(store, row):
    """Reattach an exact process, never relaunch or advance the old queue."""
    rid = row['ReviewId']
    result = json.loads(row.get('FinalText') or '{}').get('result') or {}
    run = result.get('run')
    if not run or not (m := serve._meta(run)) or m.get('tid') != row['TaskId']: return False
    if (m.get('job') or {}).get('p', {}).get('review') == rid:
        if not m.get('told'): serve.watch(store, run)
        else: wait(store, rid, run)
        return True
    if m.get('review') != rid or m.get('attempt') != row.get('AttemptId'): return False
    state = serve.state(run)
    if state.get('running'):
        threading.Thread(target=wait, args=(store, rid, run), daemon=True).start()
    elif state.get('exit') is not None:
        settle(store, rid, run, state)
    else: wait(store, rid, run)
    return True

def execute(store, key, attempt):
    """A list without a waiting card. Only the caller that inserted it runs it."""
    from . import bulkcard, shellgate, systemaccess, verdicts
    from .redact import scrub
    rows = bulkcard.rows(store, key)
    first = rows[0]['ReviewId']
    def cancelled():
        return not store._one("SELECT 1 FROM review WHERE ReviewId=? AND AttemptId=? AND RunState='running'", (first, attempt))
    uncertain = False
    for row in rows:
        if uncertain:
            skip(store, row, 'previous outcome unknown')
            continue
        rid, tid = row['ReviewId'], row['TaskId']
        p = json.loads(row['DraftText'])
        offer = p['system_offer']
        check = systemaccess.plan(store, tid, p)
        env, denied = shellgate.as_him(store, tid, p['command'], p['cwd'])
        with store.lock:
            current = store.get_review(rid)
            if current['FinalText'] != row['FinalText'] or current['AttemptId'] != attempt: continue
            grant = systemaccess.active(store, tid, offer)
            why = ('stopped' if cancelled() else 'access ended' if not grant or grant['id'] != row['GrantId']
                   else 'policy changed' if denied or check != offer else '')
            if why:
                skip(store, row, why)
                continue
            ident = f"{tid}-{systemaccess.fresh()[:14]}"
            detail = {'grant': grant['id'], 'approval': grant['review'], 'call': row['OriginCall'], 'task': tid,
                      'system': offer['system'], 'account': offer['account'], 'run': ident, 'attempt': attempt}
            with store.one_write():
                if not store.review_execution(row, {'execution': 'running', 'run': ident}): continue
                store._exec('UPDATE review SET ProcessKey=? WHERE ReviewId=?', (ident, rid))
                store.audit('review', rid, verdicts.ACT_STARTED, 'agent', 'agent', detail)
            token = CURRENT.set({'review': rid, 'attempt': attempt, 'cancelled': cancelled, 'run': ident})
            try:
                rc, said, kept = shellgate.launch_owner(tid, p, env)
            except Exception as exc:
                rc, said, kept = None, scrub(str(exc)), None
            finally: CURRENT.reset(token)
            if kept and kept['run'] != ident:
                ident = kept['run']
                store.review_execution(store.get_review(rid), {'execution': 'running', 'run': ident})
        status = wait(store, rid, ident, cancelled) if kept else settle(store, rid, ident, {'exit': rc, 'tail': said})
        uncertain = not status or status == 'Outcome unknown'
        store.audit('review', rid, verdicts.ACT_ENDED, 'agent', 'agent', detail)
    store._exec("UPDATE review SET RunState=CASE WHEN RunState='running' THEN 'finished' ELSE 'stopped' END WHERE ReviewId=? AND AttemptId=?", (first, attempt))
    store._poke('task-changed', task_id=int(rows[0]['TaskId']))


def skip(store, row, why):
    message = 'Not run - ' + why
    if store.review_execution(row, {'execution': 'skipped', 'said': message}, message):
        store._exec('UPDATE review SET Went=? WHERE ReviewId=?', (message, row['ReviewId']))


def stop(store, key, attempt):
    with store.lock:
        store._exec("UPDATE review SET RunState='stopping' WHERE Batch=? AND AttemptId=? AND RunState='running' AND OriginCall IS NOT NULL",
                    (key, attempt))


def reconcile_claims(store):
    """Recover the small window between process creation and the press receipt."""
    from . import proposals, verdicts
    for row in store._rows("SELECT * FROM review WHERE Status='pending' AND ProcessKey IS NOT NULL"):
        rid, run = row['ReviewId'], row['ProcessKey']
        meta = serve._meta(run)
        if not meta or (meta.get('review'), meta.get('attempt'), meta.get('tid')) != (rid, row['AttemptId'], row['TaskId']): continue
        claim = store._one("SELECT Actor,Action FROM audit WHERE EntityType='review' AND EntityId=? AND Action IN (?,?) ORDER BY Id DESC LIMIT 1",
                           (rid, verdicts.ACT_STARTED, verdicts.ACT_ENDED))
        if not claim or claim['Action'] != verdicts.ACT_STARTED: continue
        final = proposals.receipt(row, None, {'run': run, 'execution': 'running'})
        store.decide_review(rid, 'approved', final, claim['Actor'])
    store._exec("UPDATE review SET RunState='stopped' WHERE OriginCall IS NOT NULL AND RunState IN ('running','stopping')")
