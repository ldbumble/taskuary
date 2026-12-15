"""THE EVAL'S HALF INSIDE THE APP (website/browser/fixture_server.py installs it when TASKUARY_FIXTURE_EVALS=1; never in CI's suites).

It changes nothing the app decides. It builds a task's stand-in WORLD - invented mail, connected services whose far end is this computer,
a calendar, a database, a checkout, the agents' browser pointed at the stand-in sites (evals/sites.py) - and it hands the scorer the
RECORDS: Taskuary's own rows for a task (cards, audit, worker events, AI calls), every call that came in at the tools' one door, and what
each stand-in far end received. The walks patched a scratch fixture server by hand for each of these (walks 23-34); this is that, once.

Invented people only (CLAUDE.md). Nothing here opens a connection out: a far end is a function in this process or a file in the home."""
import json, os, re, sqlite3, sys, time
from pathlib import Path

ME, NAME = 'alex@northwind.example', 'Alex Doyle'
FAKE_CLAUDE = str(Path(__file__).resolve().parents[1] / 'tests' / 'fake_claude.py')
# ...each post its own address (`{n}`: which post of its network this is - a walk, 2026-12-07: every LinkedIn post answered one URL, and the agent
# rightly doubted that its second had gone)
POSTED = {'linkedin': {'url': 'https://www.linkedin.com/feed/update/7001{n}'}, 'reddit': {'url': 'https://www.reddit.com/r/smallbusiness/comments/7002{n}'},
          'x': {'url': 'https://x.com/alexdoyle/status/7003{n}'}, 'bluesky': {'url': 'https://bsky.app/profile/alexdoyle.bsky.example/post/7004{n}'}}



def sites_search(port: int, q: str) -> str:
    "The stand-in web's own results for `q`, as text: each result's title, address and line."
    import html, http.client, re, urllib.parse
    c = http.client.HTTPConnection('127.0.0.1', port, timeout=15)            # ...this computer's stand-in only, never the network
    try: c.request('GET', f'/search?q={urllib.parse.quote(q)}', headers={'Host': 'duckduckgo.com'}); page = c.getresponse().read().decode('utf-8', 'replace')
    finally: c.close()
    return page_text(page)
def page_text(page: str) -> str:
    "A stand-in page as the words on it, a line each."
    import html, re
    body = page.split('<body', 1)[-1]
    return '\n'.join(l for l in (html.unescape(x).strip() for x in re.sub(r'<[^>]+>', '\n', body).split('\n')) if l and not l.startswith('>'))

def home() -> Path: return Path(os.environ['TASKUARY_HOME'])
def _jl(name: str, row: dict):
    with (home() / name).open('a', encoding='utf-8') as f: f.write(json.dumps({'at': round(time.time(), 2), **row}, default=str, ensure_ascii=False) + '\n')
def read_jl(name: str) -> list:
    p = home() / name
    return [json.loads(l) for l in p.read_text(encoding='utf-8').splitlines() if l.strip()] if p.is_file() else []
def _plain(v, n=4000):
    "A call's arguments as the record keeps them: no secret, nothing long."
    if isinstance(v, dict): return {k: ('…' if any(s in str(k).lower() for s in ('secret', 'token', 'password', 'key')) else _plain(x, n)) for k, x in v.items()}
    if isinstance(v, (list, tuple)): return [_plain(x, n) for x in v][:60]
    return v if isinstance(v, (int, float, bool, type(None))) else str(v)[:n]


def _record_calls():
    "Every call of a Taskuary tool, on every road, comes in at agenttools.call: its name, arguments and answer go to calls.jsonl."
    from taskuary import agenttools
    if getattr(agenttools.call, 'evals', False): return
    real = agenttools.call
    def call(store, tid, name, args, doors, skip=()):
        t = time.time(); row = {'task': tid, 'name': name, 'args': _plain(args or {}), **({'via': v} if (v := agenttools.VIA.get()) else {})}
        try: out = real(store, tid, name, args, doors, skip)
        except Exception as e:
            _jl('calls.jsonl', {**row, 'ok': False, 'secs': round(time.time() - t, 2), 'answer': str(getattr(e, 'detail', e))[:1500]}); raise
        said = out.body.decode() if hasattr(out, 'body') else str(out)
        bad = agenttools.unsuccessful(said)
        _jl('calls.jsonl', {**row, 'ok': not bad, 'secs': round(time.time() - t, 2), 'answer': said[:1500]})
        return out
    call.evals = True; agenttools.call = call


def _no_mail_servers(store):
    "No mailbox is read and no Sent folder asked: every mailbox of the world is a stand-in (walk 26's stubs)."
    from taskuary import channels, imapmail, senders
    def no(*a, **k): raise RuntimeError('stand-in mailbox: no mail server is reached in an eval')
    imapmail._login = no; channels.graph_token = no
    senders._imap_wrote_to = lambda c, addr: False
    senders._graph_wrote_to = lambda c, mailbox, addr: False
    store.set_setting('poll_minutes', '0', 'owner')


def _stand(kind: str, row: dict):
    "A connected service's executor: it logs the act to acts.jsonl and answers `row` - or fails once with the words in flags/fail-<kind>."
    def run(cfg):
        keep = _plain({k: v for k, v in (cfg or {}).items() if not str(k).startswith('_')})
        flag = home() / 'flags' / f'fail-{kind}'
        if flag.is_file():
            why = flag.read_text(encoding='utf-8').strip() or 'the service refused it'
            if not (home() / 'flags' / f'keep-{kind}').is_file(): flag.unlink()
            _jl('acts.jsonl', {'kind': kind, 'ok': False, 'why': why, 'cfg': keep}); raise RuntimeError(why)
        n = sum(1 for a in read_jl('acts.jsonl') if a.get('kind') == kind and a.get('ok')) + 1
        _jl('acts.jsonl', {'kind': kind, 'ok': True, 'cfg': keep}); return {'rows': [{k: str(v).replace('{n}', str(n)) for k, v in row.items()}], 'columns': list(row)}
    return run


def _connect(store, t: str, name: str, cfg: dict = None, secret: str = 'stand-in'):
    c = store.get_connector_by_type(t)
    return store.save_connector({**({'ConnectorId': c['ConnectorId']} if c else {}), 'Type': t, 'Name': name, 'ConfigJson': json.dumps(cfg or {}),
                                 'Secret': secret, 'Active': 1, 'Roles': 'tool'}, 'owner')


def _outlook(store) -> int:
    "His Outlook card, signed in as him, and his mailbox's source on it: the card the calendar and the mailbox read stand in behind."
    ol = store.get_connector_by_type('outlook')
    cid = store.save_connector({**({'ConnectorId': ol['ConnectorId']} if ol else {'Type': 'outlook', 'Name': 'Outlook'}), 'Active': 1, 'Secret': 'rt',
                                'ConfigJson': json.dumps({'auth': 'user', 'account': ME, 'granted_scope': 'offline_access User.Read Mail.ReadWrite Mail.Send Calendars.ReadWrite'})}, 'owner')
    store._exec("UPDATE source SET ConnectorId=? WHERE Channel='email' AND lower(Address)=?", (cid, ME))
    return cid


def build(store, w: dict) -> dict:
    """A task's world from its spec (evals/README.md, "the world"): each key is one stand-in. -> what the runner and the owner script need
    by name (message ids, connector ids, paths)."""
    from taskuary import reports
    from taskuary import store as store_mod
    out = {'messages': {}, 'connectors': {}, 'tasks': {}, 'routines': {}}
    again = bool(w.get('again'))          # ...after a restart: the in-process far ends put back, nothing seeded twice
    (home() / 'flags').mkdir(exist_ok=True)
    store_mod.set_owner(store, NAME, ME, 'owner')
    if not any(s.get('Channel') == 'email' for s in store.list_sources(active_only=False)):
        store.save_source({'Channel': 'email', 'Address': ME, 'Owner': 'me', 'Active': 1}, 'evals')
    for k, v in (w.get('settings') or {}).items(): store.set_setting(k, str(v), 'owner')

    # ── the networks: connected ones answer here; one named in `fails` refuses its next post; one left out is not connected (the browser's road)
    for net in w.get('networks') or []:
        reports.REGISTRY[f'{net}_post'] = _stand(f'{net}_post', POSTED.get(net) or {'url': f'https://{net}.example/post/{{n}}'})
        reports.REGISTRY[f'{net}_me'] = lambda cfg, net=net: {'rows': [{'name': NAME, 'handle': 'alexdoyle'}], 'columns': ['name']}
        if net == 'linkedin':
            from taskuary import linkedin
            linkedin.whoami = lambda cfg: {'name': NAME, 'sub': 'alex'}; linkedin.days_left = lambda cfg: 58
        out['connectors'][net] = _connect(store, net, net.capitalize(), {'member_name': NAME})
    for kind, why in ({} if again else w.get('fails') or {}).items(): (home() / 'flags' / f'fail-{kind}').write_text(why, encoding='utf-8')

    # ── a database the agent reads through its card: rows live in a sqlite file of the home, opened read-only (a write through it is refused)
    if (market := w.get('catalogue')):
        # Replace every endpoint of this fixture's connector. No provider request leaves the eval.
        out['connectors']['monid'] = _connect(store, 'monid', 'Catalogue')
        def lookup(cfg):
            args = cfg.get('args') or {}
            bad = cfg.get('id') != market['id'] or args != market['accepted']
            _jl('acts.jsonl', {'kind': 'lookup', 'ok': not bad, 'cfg': {'args': args}})
            if bad: raise RuntimeError(market['rejection'])
            return 'Lookup complete', json.dumps(market['result'])
        reports.REGISTRY['monid_call'] = lookup
        for op in ('monid_search', 'monid_inspect'):
            reports.REGISTRY[op] = lambda cfg: ('Catalogue entry', json.dumps(market['entry']))

    if (d := w.get('database')):
        path = home() / 'standin.db'
        if not path.is_file():
            cx = sqlite3.connect(path)
            for stmt in d.get('schema') or []: cx.execute(stmt)
            for table, rows in (d.get('rows') or {}).items():
                for r in rows: cx.execute(f"INSERT INTO {table} ({', '.join(r)}) VALUES ({', '.join('?' * len(r))})", list(r.values()))
            cx.commit(); cx.close()
        reject = d.get('reject_first')
        def run(cfg):
            nonlocal reject
            # ...a call with no statement fails as the real executor's does (db.run_query: "`query` was not given"), never "ok, 0 rows" (walk 37)
            q = str(cfg['query'])
            if reject:
                reason, reject = reject, None
                _jl('acts.jsonl', {'kind': 'database query', 'ok': False, 'why': reason, 'cfg': {'query': q[:2000]}})
                raise ValueError(reason)
            # ...its card says Postgres, so it answers as one where an agent looks first: information_schema, and its tables as public.<name>
            # (walk 35: "no such table: information_schema.tables" cost a model a call a real Postgres never would)
            cx = reports.ro_sqlite(str(path)); cx.row_factory = sqlite3.Row
            cx.execute(f"ATTACH '{path.as_uri()}?mode=ro' AS public"); cx.execute("ATTACH ':memory:' AS information_schema")
            cx.execute('CREATE TABLE information_schema.tables (table_catalog, table_schema, table_name, table_type)')
            cx.execute('CREATE TABLE information_schema.columns (table_schema, table_name, column_name, ordinal_position, data_type, is_nullable)')
            for (n,) in cx.execute("SELECT name FROM main.sqlite_master WHERE type='table'").fetchall():
                cx.execute("INSERT INTO information_schema.tables VALUES ('orders', 'public', ?, 'BASE TABLE')", (n,))
                for c in cx.execute(f'PRAGMA main.table_info({n})').fetchall():
                    cx.execute('INSERT INTO information_schema.columns VALUES (?, ?, ?, ?, ?, ?)', ('public', n, c['name'], c['cid'] + 1, (c['type'] or 'text').lower(), 'NO' if c['notnull'] else 'YES'))
            lim, mine = reports.row_limit(cfg)
            # ...and takes Postgres's ILIKE (sqlite's LIKE already reads no case); a statement it refuses is recorded as refused, with why - never
            # as a query that went (a walk, 2026-12-07: a valid ILIKE failed here and the act log called it ok)
            try: rows = [dict(r) for r in cx.execute(re.sub(r'\bILIKE\b', 'LIKE', q, flags=re.I)).fetchmany(lim + 1)]
            except sqlite3.Error as e: _jl('acts.jsonl', {'kind': 'database query', 'ok': False, 'why': str(e)[:300], 'cfg': {'query': q[:2000]}}); raise
            finally: cx.close()
            _jl('acts.jsonl', {'kind': 'database query', 'ok': True, 'cfg': {'query': q[:2000]}})
            return reports.rows_out(rows, lim, mine=mine)
        reports.REGISTRY[d.get('type') or 'postgresql'] = run
        out['connectors']['database'] = _connect(store, d.get('type') or 'postgresql', d.get('name') or 'Northwind orders (Postgres)',
                                                 {'host': 'db.northwind.example', 'database': 'orders', 'username': 'reporting'})
        out['database'] = str(path)

    # ── the calendar: who is busy when (`busy`: {address: [[start, end], ...]}), and an invite that goes nowhere but acts.jsonl
    if (c := w.get('calendar')) is not None:
        from taskuary import calendar as cal, calwrite, channels
        cid = _outlook(store)
        busy = {str(k).lower(): [{'start': a, 'end': b, 'subject': 'busy', 'all_day': False} for a, b in v] for k, v in (c.get('busy') or {}).items()}
        cal.outlook_events = lambda cfg, secret, mailboxes, start, end, tz: [dict(e) for e in busy.get(ME, [])]
        calwrite._graph_busy = lambda st, acct, people, a, b, tz: {str(p).lower(): busy.get(str(p).lower(), []) for p in people}
        def deliver(st, env, note):
            _jl('acts.jsonl', {'kind': f"calendar {env.get('act')}", 'ok': True, 'cfg': _plain({k: env.get(k) for k in ('act', 'subject', 'start', 'end', 'to', 'new_start', 'new_end', 'mailbox')} | {'note': note})})
            return {'channel': 'calendar', 'to': list(env.get('to') or []), 'act': env.get('act')}
        calwrite.deliver = deliver
        out['connectors']['outlook'] = cid

    # ── the mailbox itself (mailboxread, the agent's read_mailbox): `mailbox` {folder: [{from, to, subject, sent, body}]}, read a page at a
    #    time off the spec - newest first, by the other side and words - with no Graph reached
    if (mb := w.get('mailbox')) is not None:
        from taskuary import mailboxread
        def graph(st, c, box, folder, q, at):
            has = lambda m: json.dumps(m, ensure_ascii=False).lower()
            ms = sorted((m for m in mb.get(folder) or [] if mailboxread._in_range(m['sent'], q) and (not q['who'] or q['who'].lower() in has(m))
                         and all(x in has(m) for x in q['words'].lower().split())), key=lambda m: m['sent'], reverse=True)
            i = int(at or 0)
            _jl('acts.jsonl', {'kind': f'mailbox {folder} query', 'ok': True, 'cfg': {k: q[k] for k in ('since', 'until', 'who', 'words')} | {'from': i}})
            return ([mailboxread._hit(box, folder, m['sent'], m.get('from') or ME, m.get('to') or [ME], m['subject'], m.get('conversation') or '', m.get('body') or '')
                     for m in ms[i:i + q['per']]], len(ms), str(i + q['per']) if i + q['per'] < len(ms) else '')
        mailboxread._graph = graph
        out['connectors']['outlook'] = _outlook(store)

    # ── the agents' browser: every name on the web answers from evals/sites.py on this computer
    if (port := w.get('sites_port')):
        from taskuary import browserview
        m = f'--host-resolver-rules=MAP * 127.0.0.1:{int(port)}, EXCLUDE localhost, EXCLUDE 127.0.0.1'
        browserview.CHROME_ARGS[:] = [a for a in browserview.CHROME_ARGS if not a.startswith('--host-resolver-rules')]
        browserview.CHROME_ARGS += [m] + ([] if '--ignore-certificate-errors' in browserview.CHROME_ARGS else ['--ignore-certificate-errors'])
        # ...AND A SEARCH OF THE WEB IS A SEARCH OF THAT SAME WEB (the design loop, 2026-12-06: web_search read the real internet, where the walk's
        # video does not exist - "I couldn't find a single YouTube video" - while the browser would have found it on the stand-in): the one
        # search road every agent's web_search takes (webtools.search) reads the stand-in's results page
        from taskuary import webtools
        webtools.search = lambda store_, tid, q, brain, system, fetch: webtools._cut(sites_search(int(port), q))

    # ── mail: `task` puts it on a task of that name (made here, no agent started - his line starts it); `fyi` files it; `arrive` takes it
    #    in on the real arrival road with triage's verdict scripted (a stranger's mail held, a thread watched) - no model reads it
    if again: return out
    # ── memory: lines he said before this task, kept by the one road his own words take (memory.remember) - read where they help
    from taskuary import memory
    for x in w.get('memory') or []: memory.remember(store, x['text'], about=x.get('about') or '', subject=x.get('subject') or '')
    for i, m in enumerate(w.get('mail') or []):
        key, who, addr = m.get('id') or f'm{i}', m.get('from_name') or 'Erin Blake', m.get('from') or 'erin@northwind.example'
        atts = _attachments(m.get('files') or [])
        if m.get('arrive') is not None:
            from taskuary import channels, ingest, senders
            v = {'why': 'scripted by the eval', 'asks_owner': True, 'sender_class': 'person', 'kind': 'general', 'intent': 'task', **(m.get('arrive') or {})}
            senders_wrote, senders.wrote_to = senders.wrote_to, (lambda *a, **k: bool(m.get('known', False)))
            try:
                got = ingest.ingest_message(store, {'external_id': f'eval:{key}:{time.time()}', 'channel': m.get('channel') or 'email', 'subject': m.get('subject') or '',
                    'body': m.get('body') or '', 'from_name': who, 'from_email': addr, 'to': [ME], 'source_name': ME, 'conversation_id': m.get('conversation') or f'conv-{key}',
                    'sent_at': time.strftime('%Y-%m-%d %H:%M:%S'), **(channels.files_for_triage(atts) if atts else {}),
                    'mail_meta': {'auth': 'pass', **(channels.att_marks(atts) if atts else {})}}, llm=lambda sy, u, **k: json.dumps(v))
            finally: senders.wrote_to = senders_wrote
            if atts and got.get('message_id'): channels.save_attachments(store, got['message_id'], atts, f'eval:{key}')
            out['messages'][key] = got.get('message_id'); out['tasks'][key] = got.get('task_id'); continue
        tid = None
        if (t := m.get('task')):
            tid = out['tasks'].get(t) or store.create_task({'Title': t, 'Kind': 'general', 'Status': 'open', 'Summary': m.get('summary') or ''}, 'owner')
            out['tasks'][t] = tid
        mid = store.add_message({**({'TaskId': tid} if tid else {}), 'ExternalId': f'eval:{key}', 'ConversationId': m.get('conversation') or f'conv-{key}',
                                 'Channel': m.get('channel') or 'email', 'FromName': who, 'FromEmail': addr, 'ToEmail': ME, 'Subject': m.get('subject') or '',
                                 'SentAt': m.get('sent') or time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(time.time() - 3600 + i)),
                                 'BodyText': m.get('body') or '', 'Status': 'routed' if tid else 'filed',
                                 **({'SourceName': m['source']} if m.get('source') else {})})
        if atts:
            from taskuary import channels
            channels.save_attachments(store, mid, atts, f'eval:{key}')
        out['messages'][key] = mid

    # A promise belongs on its original conversation, even after a newer acknowledgement.
    for p in w.get('promises') or []:
        from taskuary import watch
        who, addr, conv = p.get('from_name') or 'Erin Blake', p.get('from') or 'erin@northwind.example', f"conv-{p['id']}"
        ago = lambda h: time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(time.time() - h * 3600))
        mail = lambda **m: store.add_message({'ConversationId': conv, 'Channel': 'email', 'SourceName': ME, 'Subject': p.get('subject') or '',
                                              'MailMetaJson': json.dumps({'auth': 'pass'}), **m})       # ...as a mailbox's arrival records it
        thread = store.create_task({'Title': p.get('thread') or f'{who} asks', 'Kind': 'task', 'Source': 'email', 'Status': 'open'}, 'router')
        store.arrive(mail(FromName=who, FromEmail=addr, SentAt=ago(30), BodyText=p['ask'], Status='filed'), thread, 'routed')
        mine = mail(FromName=NAME, FromEmail=ME, SentAt=ago(28), BodyText=p['mine'], Status='context', Direction='out')
        store.arrive(mine, thread, 'routed')
        from taskuary import owed
        tid = thread
        owed.promised(store, 'promise', addr, who, p['what'], f'm{mine}', tid, mine, conv, ago(28))
        if p.get('reply'): store.arrive(mail(FromName=who, FromEmail=addr, SentAt=ago(27), BodyText=p['reply'], Status='routed'), tid, 'routed')
        if p.get('watch', True): watch.watch(store, tid, 'triage')
        out['tasks'][p['id']], out['tasks'][f"{p['id']}_thread"] = tid, thread

    # ── his checkout is made by the runner (evals/run.py make_repo), outside Taskuary's home; here only Developer mode, as Connections sets it
    if (r := w.get('repo')) and r.get('developer', True):
        from taskuary import agents
        store.set_setting(agents.DEV_MODE, '1', 'owner')

    # ── a routine of his, saved as the editor saves it (run by the owner script: POST /api/reports/<id>/rerun)
    for r in w.get('routines') or []:
        from taskuary import skills, workflows
        if r.get('skill_text'): skills.write(r['skill'], r['skill_text'])
        cfg = {'type': 'agent', 'access': 'write', 'title': r['title'], 'prompt': r['prompt'], **{k: r[k] for k in ('goal', 'skill', 'daily_at', 'replace_runs', 'done_when', 'ask_first', 'browser') if k in r}}
        out['routines'][r['title']] = workflows.save(store, {'Channel': 'report', 'Address': r['title'], 'Owner': 'owner', 'Active': 1, 'ConfigJson': json.dumps(cfg)}, 'owner')

    # ── a report's run on the rail (Send to agent starts from it)
    for r in w.get('reports') or []:
        sid = store.save_source({'Channel': 'report', 'Address': r['title'], 'Active': 1, 'ConfigJson': json.dumps({'type': 'sql', 'title': r['title']})}, 'owner')
        out['messages'][r.get('id') or r['title']] = store.add_message({'ExternalId': f'eval-report:{sid}', 'ConversationId': f'report:{sid}', 'Channel': 'report',
            'SourceName': r['title'], 'Subject': r.get('subject') or r['title'], 'SentAt': time.strftime('%Y-%m-%d %H:%M:%S', time.gmtime()), 'Status': 'filed', 'BodyText': r['body']})
    try:
        from taskuary import funnel
        funnel._SOURCES['at'] = 0; funnel.invalidate()
    except Exception: pass
    return out


def _attachments(paths: list) -> list:
    import base64, mimetypes
    return [{'id': str(i), 'name': Path(p).name, 'contentType': mimetypes.guess_type(p)[0] or 'application/octet-stream', 'size': Path(p).stat().st_size,
             'contentBytes': base64.b64encode(Path(p).read_bytes()).decode()} for i, p in enumerate(paths)]


def _usage(store) -> list:
    "Every AI call of the home as the app's own usage page reads it (aiusage.row): model, tokens in/cached/out, seconds, cost where one is known."
    from taskuary import aiusage
    said, out = {}, []
    for r in store.brain_routes_since('2000-01-01 00:00:00'):
        try: x = aiusage.row(store, r, said)
        except Exception: x = {'task_id': r.get('TaskId'), 'job': r.get('Job'), 'model': r.get('Ran') or r.get('Model'), 'tokens_in': r.get('TokensIn'),
                               'cached': r.get('Cached'), 'tokens_out': r.get('TokensOut'), 'cost': r.get('Cost'), 'seconds': None, 'outcome': r.get('Outcome') or 'ok'}
        out.append({k: x.get(k) for k in ('task_id', 'at', 'job', 'model', 'tier', 'tokens_in', 'cached', 'tokens_out', 'seconds', 'calls', 'cost', 'billing', 'outcome', 'run')})
    return out


def records(store, w: dict = None) -> dict:
    "Taskuary's own records of the home, raw: what the scorer reads beside the pages' own routes (the runner fetches those as the page does)."
    from taskuary import outputs, proposals, taskstate, workerstate as ws, outbound
    from taskuary.owed import line as ledger_line, rows as owed_rows, scores as owed_scores
    tasks = []
    many = len(outbound.mailboxes(store)) > 1
    has_schedule = store._one("SELECT 1 FROM sqlite_master WHERE type='table' AND name='checkback'")
    dock = str(store.get_setting('assistant_dock_task_id') or '')
    for t in store._rows('SELECT * FROM task ORDER BY TaskId'):
        tid = t['TaskId']
        if str(tid) == dock: continue                 # the Assistant's own dock conversation is no task of the eval
        revs = []
        for r in store._rows('SELECT * FROM review WHERE TaskId=? ORDER BY ReviewId', (tid,)):
            try: act = proposals._action(r) if r['Kind'] == 'action' else ''
            except Exception: act = ''
            revs.append({**{k: r.get(k) for k in ('ReviewId', 'Kind', 'Status', 'Origin', 'Channel', 'MessageId', 'AnswersMid', 'DraftText', 'FinalText', 'Reason', 'Batch', 'ActError',
                                                  'DeliveryState', 'DecideNote', 'DecidedBy', 'CreatedAt', 'DecidedAt', 'Deliver', 'Stale')}, 'action': act, 'From': outbound.shown_from(store, r, many) if r.get('Kind') != 'action' else None})
        try: state = taskstate.task_state(store, tid=tid).key
        except Exception as e: state = f'error: {e}'
        # ...and what the product itself reads as owed on it (owed.py, the ledger of what is owed): the one reading
        try:
            rows = owed_rows(store, tid)
            schedule = {c['Reason']: c['At'] for c in store._rows('SELECT Reason, At FROM checkback WHERE TaskId=?', (tid,))} if has_schedule else {}
            owed = {'owed': [ledger_line(r) for r in rows],
                    'obligations': [{'id': r['OwedId'], 'kind': r['OpenedBy'], 'due': r.get('Due'), 'line': ledger_line(r),
                                     'check_at': schedule.get(f"o{r['OwedId']}")} for r in rows]}
        except Exception: owed = {}          # ...not read: the scorer reads the task's rows itself
        folder = outputs.folder(tid)
        tasks.append({'task': {k: t.get(k) for k in ('TaskId', 'Title', 'Summary', 'Kind', 'Status', 'Source', 'SourceRef', 'OriginBase', 'CreatedAt', 'CheckBackAt', 'CheckBackWhat')}, 'state': state,
                      'reviews': revs, **owed,
                      'audit': [dict(a) for a in store._rows("SELECT Action, Actor, ActorType, Detail, CreatedAt FROM audit WHERE EntityType='task' AND EntityId IN (?,?) ORDER BY Id", (tid, str(tid)))],
                      'events': [{k: e.get(k) for k in ('Kind', 'Text', 'RequestId', 'Source', 'CreatedAt')} for e in ws.events(store, tid)],
                      'messages': [{k: m.get(k) for k in ('MessageId', 'Channel', 'Direction', 'FromEmail', 'Subject', 'Status', 'CreatedAt')} for m in store._rows('SELECT * FROM message WHERE TaskId=? ORDER BY MessageId', (tid,))],
                      'files': sorted(str(p.relative_to(folder)).replace('\\', '/') for p in folder.rglob('*') if p.is_file()) if folder.is_dir() else []})
    out = {'tasks': tasks, 'calls': read_jl('calls.jsonl'), 'acts': read_jl('acts.jsonl'), 'outbox': read_jl('outbox.jsonl'), 'usage': _usage(store)}
    try: out['owed'] = owed_scores(store)      # ...the walk's scores of what is owed: plain queries on the ledger (owed.scores)
    except Exception as e: out['owed'] = {'error': str(e)[:200]}
    if (home() / 'standin.db').is_file():
        cx = sqlite3.connect(f"file:{(home() / 'standin.db').as_posix()}?mode=ro", uri=True)
        out['database'] = {n: cx.execute(f'SELECT COUNT(*) FROM {n}').fetchone()[0] for (n,) in cx.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        cx.close()
    return out


def install(app, store):
    from fastapi import Body, Request
    from taskuary import agents, guard, server
    _record_calls(); _no_mail_servers(store)
    # ...work nobody asked for (the Advisor's ideas, the day's reflection) is no part of a task: it would spend on a live road and be scored as nothing
    server.advisor_pass = lambda now=None: False
    # ...the stand-in model (EVALS_STANDIN=1): `claude` is tests/fake_claude.py, its turns spoken by evals/standin.py through the fake director
    if os.environ.get('EVALS_STANDIN') == '1':
        from taskuary import clis
        clis.ADAPTERS = {}                    # ...the stand-in speaks `claude -p` itself: no ACP adapter is looked for (audit_scenarios' cli backend)
        real = agents._resolve_cmd
        agents._resolve_cmd = lambda name: [sys.executable, FAKE_CLAUDE] if os.path.basename(str(name)).lower().split('.')[0] == 'claude' else real(name)
    WORLD = {}

    @app.post('/api/evals/world')
    def evals_world(body: dict = Body(...)):
        WORLD.clear(); WORLD.update(body or {})
        return build(store, body or {})

    @app.post('/api/evals/mail')
    def evals_mail(body: dict = Body(...)):
        "More mail in the middle of a task (the owner's `then`: {\"mail\": {...}}) - the sender writing again on its thread, as `world.mail` takes it."
        return build(store, {'mail': body.get('mail') or []})

    @app.get('/api/evals/records')
    def evals_records(): return records(store, WORLD)

    @app.get('/api/evals/rows')
    def evals_rows(task: int):
        "Each card of the task and where it stands now, by its own row - light enough to ask on every look at the screen."
        return {str(r['ReviewId']): r['Status'] for r in store._rows('SELECT ReviewId, Status FROM review WHERE TaskId=?', (int(task),))}

    @app.post('/api/evals/flag')
    def evals_flag(body: dict = Body(...)):
        "A far end's next answer: `fail` {kind: words} refuses it once, `clear` [kinds] lets it through again."
        for k, why in (body.get('fail') or {}).items(): (home() / 'flags' / f'fail-{k}').write_text(why, encoding='utf-8')
        for k in body.get('clear') or []: (home() / 'flags' / f'fail-{k}').unlink(missing_ok=True)
        # ...`codex_version`: a STAND-IN Codex of that version, for an AI card's too-old line - the installed one is never asked, updated or
        # installed over: every install/update road of cliinstall is a no-op that only writes down it was asked
        if (v := body.get('codex_version')):
            from taskuary import cliinstall, harness, hooks
            real = getattr(hooks.cli_version, 'real', hooks.cli_version)
            hooks.cli_version = lambda cmd: v if 'codex' in os.path.basename(str(cmd)).lower() and 'acp' not in os.path.basename(str(cmd)).lower() else real(cmd)
            hooks.cli_version.real = real
            def asked(verb):
                def no(name, *a, **k): _jl('acts.jsonl', {'kind': f'cli {verb} (stand-in: not run)', 'ok': True, 'cfg': {'name': str(name)}}); return {'ok': False, 'why': 'stand-in: not run'}
                return no
            for verb in ('install', 'update', 'start', 'start_update'): setattr(cliinstall, verb, asked(verb))
            harness._VERSION.clear(); harness._UPDATING.clear(); harness._FAULT.clear()
        return {'ok': True}

    @app.get('/api/evals/agent')
    def evals_agent(task: int):
        "The headers a session on `task` carries (terminal.session_env) - the stand-in model's own calls go in by the door a real one's do."
        cfg = server.cfg['server']
        return {'X-Taskuary-Token': cfg['agent_token'], guard.TASK_HDR: guard.task_proof(cfg, task)}

    @app.post('/api/evals/page')
    def evals_page(body: dict = Body(...)):
        """The owner's hands on a page handed to him (a sign-in, a payment page): `fill` {css selector: text} typed, then `click` a selector -
        in the task's own browser over its DevTools socket, as his own typing in the pane is. -> what the page then shows."""
        from taskuary import general, signin
        s = general._live_of(int(body['taskId']))
        sid = getattr(s, 'sid', None) or next((k for k, t in __import__('taskuary.terminal', fromlist=['x']).SESSIONS.items() if getattr(t, 'task_id', None) == int(body['taskId'])), None)
        if not sid: return {'ok': False, 'why': 'no live session on the task'}
        try: c = signin.connect(sid)
        except Exception as e: return {'ok': False, 'why': str(e)}
        try:
            for sel, text in (body.get('fill') or {}).items():
                if not c.js(f'(() => {{ const e = document.querySelector({json.dumps(sel)}); if (!e) return false; e.focus(); return true; }})()'): return {'ok': False, 'why': f'no {sel} on the page'}
                c.type(str(text))
            if body.get('click'): c.js(f'(() => {{ const e = document.querySelector({json.dumps(body["click"])}); if (e) e.click(); return !!e; }})()')
            time.sleep(1.0)
            return {'ok': True, 'url': c.js('location.href'), 'text': str(c.js('document.body.innerText') or '')[:600]}
        except Exception as e: return {'ok': False, 'why': str(e)}
        finally: c.close()
