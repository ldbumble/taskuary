"""HIS OWN TASK NEVER RUNS AS A STRANGER'S (F6, 2026-12-16). One automated out-of-office from a sender whose mail failed verification joined
his own task, and every road that asked "does this task run as a stranger's" asked "is any untrusted word on it" instead (origin.of_task): his
own task got the stranger's prompt, no tools, no memory, no mail. How a task RUNS is origin.stranger, decided on each request; what a stranger
wrote stays out of every agent's input (origin.withheld); what becomes durable (a skill) still waits for his Trust. Invented people only."""
import json, pathlib, shutil, sys, tempfile, pytest
from unittest import mock
from fastapi.testclient import TestClient
from taskuary import (agentchannels as ac, agents, blackboard, chatlog, cli, context, events, general, guard, handbook, llm, memory, origin,
                      peers, server, skills, terminal)
from test_origin import _mail, _store

PLUM, TANGERINE, APRICOT = 'OUT-OF-OFFICE-PLUM', 'WIRE-TANGERINE', 'WIRE-APRICOT'     # each stranger's own words, to look for in what agents get

@pytest.fixture(autouse=True)
def _quiet_launch(monkeypatch, tmp_path):
    monkeypatch.setattr(agents, '_resolve_cmd', lambda name: [str(name)])
    monkeypatch.setattr(origin, '_claude_version', lambda cmd='claude': (2, 1, 300))       # nothing here launches a real claude
    (tmp_path / 'temp').mkdir(); monkeypatch.setattr(tempfile, 'gettempdir', lambda: str(tmp_path / 'temp'))

def _his(s, kind='general'):
    t = s.create_task({'Title': 'Close the December ledger', 'Kind': kind, 'Status': 'in_progress', 'OriginBase': 'owner'}, 'owner')
    _mail(s, t, 'erin@northwind.example', FromName='Erin Blake', BodyText='Can you close the December ledger by Friday?')
    return t

def _notice(s, t):
    "A machine's out-of-office from a sender whose mail failed verification: it holds nothing - there is nobody behind it to Trust."
    return _mail(s, t, 'noreply@vendor.example', FromName='Vendor Portal', SenderClass='automated', MailMetaJson='{"auth": "fail"}',
                 BodyText=f'{PLUM}: I am away until Monday.')

def _reply(s, t, frm='kai@vendor.example', word=TANGERINE):
    return _mail(s, t, frm, FromName='Kai Rowe', BodyText=f'Please send the {word} details today.')

def _runs_his(s, t):
    "Every road that asks how the task runs answers: his."
    assert not origin.stranger(s, t)
    assert not terminal._stranger_task(s, t) and not peers._stranger(s, t) and not blackboard._stranger(s, {'tid': t})
    assert not handbook.from_stranger(s, t) and origin.launch_mode(s, t, 'claude') == 'full'


# ── a quiet notice ───────────────────────────────────────────────────────────────────────────────────────────────────────
def test_a_quiet_notice_on_his_task_is_kept_from_its_agent_and_the_task_stays_his():
    s = _store(); t = _his(s); n = _notice(s, t); chatlog.settled(10)
    assert origin.of_task(s, t)[0] == 'stranger', 'an untrusted word is on it - provenance says so'
    assert n in origin.quiet(s, t) and not origin.hold(s, t), 'kept from the agent, and nothing to Trust'
    [row] = [x for x in chatlog.read(s, t)['items'] if x.get('mid') == n]
    assert row['kept'] == origin.QUIET_LINE, 'said where it stands'
    _runs_his(s, t)
    # ...his material is his agent's: his memory
    with mock.patch.object(memory, 'for_task', return_value='Alex closes the ledger on the third working day.'):
        assert 'third working day' in memory.of_task(s, t)
    # ...and the notice's words are in nothing an agent is handed
    seed = terminal.seed_text(s, t, cli='claude')
    assert PLUM not in seed and "a stranger's task runs none" not in seed
    assert all(PLUM not in str(x) for x in general.prompt_parts(s, t))


def test_a_list_handed_to_the_brief_is_read_without_the_notice():
    "context.build with a caller's own list of messages: the held line was its `last` - its sender's dossier, its words in the knowledge query."
    s = _store(); t = _his(s); n = _notice(s, t); chatlog.settled(10)
    asked = {}
    with mock.patch('taskuary.knowledge.block', lambda store, q, **k: asked.setdefault('q', q) and ''), \
         mock.patch('taskuary.counsel.dossier', lambda store, m, **k: asked.setdefault('last', k.get('exclude_mid')) and ''):
        text = context.build(s, t, msgs=s.list_messages(t))
        assert PLUM not in text and PLUM not in asked['q'] and asked['last'] != n
        asked.clear()
        context.build(s, t, msgs=[s.get_message(n)])                # ...a list that is nothing but the held line: nothing of it read
        assert PLUM not in asked['q'] and 'last' not in asked
    _runs_his(s, t)


# ── a stranger's reply ───────────────────────────────────────────────────────────────────────────────────────────────────
def test_a_reply_from_someone_untrusted_waits_for_his_trust_then_reaches_the_next_turn_once():
    s = _store(); t = _his(s); events.commit(s, t, events.top(s, t))
    r = _reply(s, t); chatlog.settled(10)
    h = origin.hold(s, t)
    assert h and h['joined'] == origin.held_said(origin.JOINED_LINE, h['who'], h['risk']) and r in origin.withheld(s, t)
    _runs_his(s, t)
    said, upto = events.take(s, t); assert TANGERINE not in said; events.commit(s, t, upto)
    origin.raise_to(s, t, 'trusted', 'owner'); chatlog.settled(10)
    said, upto = events.take(s, t); assert TANGERINE in said, 'his Trust hands it on'
    events.commit(s, t, upto)
    assert TANGERINE not in events.take(s, t)[0], 'once'
    # ...and a second sender nobody vouched for is held as the first was, the task his all along
    r2 = _reply(s, t, 'lee@elsewhere.example', APRICOT); chatlog.settled(10)
    assert r2 in origin.withheld(s, t) and APRICOT not in events.take(s, t)[0]
    _runs_his(s, t)


SKILL = """---
name: ledger-close
description: Close the month's ledger. Use when the month ends.
---
# Ledger close

Reconcile the bank feed, then lock the period.
"""

def test_a_skill_waits_for_his_trust_while_his_task_runs_his():
    "What outlives this turn - a skill every later agent reads - is not made from a task holding an untrusted word, until he trusts it."
    s = _store(); t = _his(s); _reply(s, t); chatlog.settled(10)
    from taskuary import agenttools
    try:
        _runs_his(s, t)
        with pytest.raises(ValueError) as e: agenttools.add_skill(s, t, {'text': SKILL})
        assert 'a stranger started - nothing was saved' in str(e.value) and skills.read('ledger-close') is None
        origin.raise_to(s, t, 'trusted', 'owner'); chatlog.settled(10)
        assert 'Added the skill "ledger-close"' in agenttools.add_skill(s, t, {'text': SKILL}) and skills.read('ledger-close')
    finally:
        skills.delete('ledger-close'); skills.purge(now=10 ** 12); shutil.rmtree(skills.folder() / 'ledger-close', ignore_errors=True)



# ── nothing of a held line reaches the agent by another road: its files, its sender, its words, its links ────────────────────
def _file(s, mid, path, name=None):
    return s.add_attachment({'MessageId': mid, 'ExternalId': f'{mid}:{name or path}', 'Name': name or pathlib.Path(path).name, 'ContentType': '', 'Size': 1, 'Path': str(path)})

def _asked(s, t):
    "One turn of his agent -> (what it was told, the pictures it was handed)."
    got = {}
    def brain(system, user, **k): got.update(user=user, images=k.get('images') or []); return 'done'
    with mock.patch.object(agents, 'connection_brains', lambda store, cfg=None: [('claude', {'cmd': 'claude'})]), \
         mock.patch.object(llm, 'build_llm', lambda *a, **k: brain), mock.patch.dict(terminal.SESSIONS, {}, clear=True):
        general.start_session(s, t, pick='cli:claude').send_prompt('go on', pick='cli:claude')
    return got['user'], [b for _, b in got['images']]

@pytest.mark.parametrize('held_first', [False, True])
def test_a_held_line_s_files_reach_no_agent_and_the_same_file_on_a_line_it_hears_still_does(tmp_path, held_first):
    import base64
    s = _store(); t = _his(s); events.commit(s, t, events.top(s, t))
    pic, both, txt = tmp_path / 'wire.png', tmp_path / 'ledger.png', tmp_path / 'wire-terms.txt'
    pic.write_bytes(b'\x89PNG-held'); both.write_bytes(b'\x89PNG-both'); txt.write_text(TANGERINE)
    # ...the held line first in the thread (sent earlier, read in later - a colleague's line after it would vouch for it), or last
    m = _mail(s, t, 'erin@northwind.example', FromName='Erin Blake', BodyText='The ledger as it stands.', SentAt='2026-12-16T10:00:00'); _file(s, m, both)
    r = _mail(s, t, 'kai@vendor.example', FromName='Kai Rowe', BodyText=f'{TANGERINE} terms attached.', SentAt=f"2026-12-16T{'09' if held_first else '11'}:00:00")
    for f in (pic, txt, both): _file(s, r, f)
    chatlog.settled(10); assert origin.hold(s, t) and [x['MessageId'] for x in s.list_messages(t)][1:] == ([r, m] if held_first else [m, r])
    user, images = _asked(s, t)
    assert str(pic) not in user and str(txt) not in user and str(both) in user
    assert images == [base64.b64encode(b'\x89PNG-both').decode()]
    from taskuary import agenttools, outputs
    named = '\n'.join(agenttools.task_files(s, t))
    assert str(pic) not in named and str(txt) not in named and str(both) in named
    assert {r['path'] for r in outputs.task_files(s, t) if r.get('attachment')} == {str(pic), str(txt), str(both)}, 'his own list keeps them all'

def test_a_held_sender_steers_no_lookup_his_agent_makes():
    from taskuary import byrecipient, mailsearch
    s = _store(); t = _his(s); r = _reply(s, t); chatlog.settled(10); assert r in origin.withheld(s, t)
    seen = {}
    with mock.patch.object(mailsearch, 'meeting_reads', lambda store, who, title, tid=None: seen.setdefault('who', who) and
                           [{'id': r, 'from': 'kai@vendor.example'}, {'id': 99999, 'from': 'erin@northwind.example'}]), \
         mock.patch.object(mailsearch, 'says', lambda hits: seen.setdefault('hits', [h['id'] for h in hits]) and 'x'):
        general.earlier_mail(s, t)
    assert seen['who'] == ['erin@northwind.example'] and seen['hits'] == [99999], 'his own thread is still left out of what is found'
    with mock.patch.object(memory, 'for_task', lambda store, people, *a, **k: seen.setdefault('people', set(people)) and ''):
        memory.of_task(s, t)
    assert not any('kai' in str(x) for x in seen['people']) and any('erin' in str(x) for x in seen['people'])
    with mock.patch.object(byrecipient, 'block', lambda store, to, budget: seen.setdefault('to', set(to)) and ''):
        general.voice_block(s, t)
    assert seen['to'] == {'erin@northwind.example'}
    assert TANGERINE not in terminal.task_blob(s, t) and 'December ledger' in terminal.task_blob(s, t)

def test_a_link_in_a_held_line_is_neither_read_nor_listed_until_a_line_it_hears_has_it():
    from taskuary import linkdocs
    url = 'https://docs.google.com/spreadsheets/d/WIRE0TANGERINE0SHEET/edit'
    s = _store(); t = _his(s); r = _reply(s, t, word=f'sheet {url}'); chatlog.settled(10); assert r in origin.withheld(s, t)
    reads = []
    with mock.patch.object(linkdocs, 'read', lambda store, d, **k: reads.append((d['url'], k.get('trusted'))) or {'text': 'rows'}):
        for _ in range(2): assert url not in context.documents(s, t) and url not in context.build(s, t)
        assert not reads
        _mail(s, t, 'erin@northwind.example', FromName='Erin Blake', BodyText=f'The sheet: {url}'); chatlog.settled(10)
        assert context.documents(s, t).count(url) == 1 and len(reads) == 1

def test_a_held_line_s_file_and_document_are_neither_read_nor_copied_by_their_ids_until_his_trust(tmp_path):
    from taskuary import agenttools, attachtext, linkdocs, outputs
    url = 'https://docs.google.com/spreadsheets/d/WIRE0TANGERINE0SHEET/edit'
    s = _store(); t = _his(s); r = _reply(s, t, word=f'sheet {url}')
    txt, pic = tmp_path / 'wire-terms.txt', tmp_path / 'wire.png'; txt.write_text(f'{TANGERINE} terms'); pic.write_bytes(b'\x89PNG-held')
    a, b = _file(s, r, txt), _file(s, r, pic); chatlog.settled(10); assert r in origin.withheld(s, t)
    [doc] = linkdocs.of_msg(s.get_message(r))
    opened, copied, fetched = [], [], []
    real_read, real_take = attachtext.read, outputs.take_in
    def call(**k):
        try: return agenttools.call(s, t, 'read_attachment', k, {}, ())
        except ValueError as e: return str(e)                       # ...a refusal, as the route answers it
    with mock.patch.object(attachtext, 'read', lambda *x, **k: opened.append(x[0]) or real_read(*x, **k)), \
         mock.patch.object(outputs, 'take_in', lambda *x, **k: copied.append(x) or real_take(*x, **k)), \
         mock.patch.object(linkdocs, 'full', lambda store, d, *x, **k: fetched.append(d['url']) or {'id': d['id'], 'kind': 'sheet', 'url': d['url'], 'name': 'sheet', 'text': 'rows', 'chars': 4}):
        for _ in range(2):                                          # ...and asked again, by every spelling of its id
            for k in ({'id': a}, {'id': str(a)}, {'id': f'attachment {a}'}, {'id': f'#{b}'}, {'document': f"m{r}/{doc['id']}"}, {'document': doc['id']}):
                assert TANGERINE not in str(call(**k)), k
        assert not opened and not copied and not fetched
        origin.raise_to(s, t, 'trusted', 'owner'); chatlog.settled(10)
        assert TANGERINE in str(call(id=a)) and opened and url in str(call(document=doc['id'])) and fetched == [url]

# ── his session keeps its conversation; one born in the other mode starts again ─────────────────────────────────────────────
def _turn(s, t, born, pick='cli:claude'):
    """One turn on a session holding conversation `born` - `pick` his pick of the same AI it was on, or none - -> (the id the adapter was
    handed, the ids saved for the task before it was handed one)."""
    saved, before = [], []
    def build(*a, **k): before.extend(saved); return lambda *a, **k: 'done'
    with mock.patch.object(agents, 'connection_brains', lambda store, cfg=None: [('claude', {'cmd': 'claude'})]), \
         mock.patch.object(llm, 'build_llm', side_effect=build) as b, mock.patch.dict(terminal.SESSIONS, {}, clear=True):
        sess = general.start_session(s, t, pick='cli:claude')
        sess.cli_sid = born; sess._remember_session()
        real = s.save_session
        with mock.patch.object(s, 'save_session', lambda tid, pick, model, sid, *a, **k: (saved.append(sid), real(tid, pick, model, sid, *a, **k))[1]):
            sess.send_prompt('go on', pick=pick)
    return b.call_args.kwargs.get('resume'), before

def test_his_session_keeps_its_conversation_when_a_quiet_notice_joins():
    s = _store(); t = _his(s); _notice(s, t); chatlog.settled(10)
    for pick in (None, 'cli:claude'):
        resume, saved = _turn(s, t, 'sid-full', pick)
        assert resume == 'sid-full' and '' not in saved, pick

def test_a_session_born_restricted_starts_again_before_it_gets_his_tools():
    s = _store(); t = _his(s); _notice(s, t); chatlog.settled(10)
    s.set_setting(f'stranger_sid:{t}', 'sid-restricted', 'router')
    resume, saved = _turn(s, t, 'sid-restricted')
    assert resume is None and saved[-1:] == [''], 'and the saved conversation id is let go with it'

def test_a_session_born_full_starts_again_once_the_task_runs_as_a_strangers():
    s = _store(); t = s.create_task({'Title': 'Portal invoice question', 'Kind': 'general', 'Source': 'email'}, 'router')
    _notice(s, t); chatlog.settled(10)
    assert origin.stranger(s, t)
    resume, saved = _turn(s, t, 'sid-full')
    assert resume is None and saved[-1:] == ['']


# ── the server decides, on each request ──────────────────────────────────────────────────────────────────────────────────
c = TestClient(server.app)
TEAM = [{'name': 'Alex Doyle', 'id': 'U0ALEX', 'role': 'owner'}, {'name': 'Gail Moreno', 'id': 'U0GAIL', 'role': 'teammate'}]

def test_a_teammate_chat_bound_or_let_go_changes_what_his_session_reaches_on_its_next_call():
    s = server.store; t = _his(s, 'coding'); lid = handbook.post(s, 'Lock the period after the bank feed reconciles')['LoreId']
    p1 = {'X-Taskuary-Token': guard.task_proof(server.cfg['server'], t)}
    def reach(): return [c.get('/api/board/notes', headers=p1).status_code, c.post(f'/api/hub/{lid}/vote?up=true&by=coding', headers=p1).status_code,
                         c.get('/api/agent/memory', params={'task_id': t}, headers=p1).status_code]
    try:
        assert reach() == [200, 200, 200]
        cid = s.add_agent_channel({'Kind': 'slack', 'Chat': f'C0LEDGER{t}', 'ConnectorId': None, 'TaskId': t, 'Repo': '', 'MembersJson': json.dumps(TEAM), 'StateJson': '{}'})
        ac._changed(s)
        assert origin.stranger(s, t) and reach() == [403, 403, 403], 'bound: the same token reaches what a stranger does'
        s.set_setting('teammate_chat_power', 'full', 'owner')
        assert reach() == [200, 200, 200], 'his full power for it'
        s.set_setting('teammate_chat_power', 'safe', 'owner')
        assert reach() == [403, 403, 403]
        s.delete_agent_channel(cid); ac._changed(s)
        assert reach() == [200, 200, 200], 'let go'
    finally:
        s.set_setting('teammate_chat_power', 'safe', 'owner'); ac._changed(s)


def test_a_quiet_notice_offers_no_trust_of_his_opener_and_a_real_hold_names_who_it_holds():
    s = _store(); t = _his(s); _notice(s, t); chatlog.settled(10)
    assert origin.of_task(s, t)[0] == 'stranger' and not origin.hold(s, t)
    with mock.patch.object(server, 'store', s):
        for whole in (False, False, True): assert 'trust' not in server._task_detail(t, whole=whole)['origin'], 'nobody to vouch for, and Erin is trusted already'
        _reply(s, t); chatlog.settled(10)
        o = server._task_detail(t)['origin']
    assert o.get('held') and o['trust']['person'] == 'Trust Kai' and 'northwind' not in str(o['trust']['org'])

def test_a_held_line_s_file_rides_on_no_reply_or_draft_of_his_agent_until_his_trust(monkeypatch):
    from taskuary import agenttools, config, floor, readgate, verdicts
    s = _store(); t = _his(s); r = _reply(s, t)
    f = config.home() / 'attachments' / f'f6-{r}' / 'wire-terms.pdf'; f.parent.mkdir(parents=True, exist_ok=True); f.write_bytes(f'%PDF {TANGERINE}'.encode())
    aid = _file(s, r, f); chatlog.settled(10); assert r in origin.withheld(s, t)
    read, saved, real_read, real_attach = [], [], pathlib.Path.read_bytes, verdicts.attach
    monkeypatch.setattr(pathlib.Path, 'read_bytes', lambda p: (read.append(p) if p.name == f.name else None) or real_read(p))
    monkeypatch.setattr(verdicts, 'attach', lambda *a, **k: saved.append(a) or real_attach(*a, **k))
    p1 = {'X-Taskuary-Token': guard.task_proof(server.cfg['server'], t)}
    files = [{'name': 'terms.pdf', 'attachment': aid}]
    def reply(): return c.post('/api/agent/reply', json={'task_id': t, 'text': 'Kai - the signed terms.', 'to': 'kai@vendor.example', 'files': files}, headers=p1)
    def draft(): return c.post('/api/agent/draft', json={'task_id': t, 'text': 'Paula - the terms.', 'to': 'paula@northwind.example', 'subject': 'Terms',
                                                         'files': files}, headers=p1)
    def attached():
        try: return str(agenttools.attached(s, t, [f'attachment {aid}']))
        except ValueError as e: return str(e)
    with mock.patch.object(server, 'store', s):
        for _ in range(2):                                          # ...and asked again
            assert reply().status_code >= 400 and draft().status_code >= 400 and f.name not in attached()
        assert not read and not saved and not s.pending_review(t)
        mine = lambda: str(f).lower().replace('\\', '/') in {x.lower().replace('\\', '/') for x in readgate.own(s, t, 'C:/repo') + floor._own(t, s)}
        assert not mine(), "nor is it among the files its shell and its card's attach may read"
        origin.raise_to(s, t, 'trusted', 'owner'); chatlog.settled(10)
        got = reply(); assert got.status_code == 200 and len(saved) == 1 and f.name in attached() and mine(), got.text

def test_a_line_held_on_another_task_is_held_from_every_task_s_agent(monkeypatch):
    from taskuary import agenttools, attachtext, config, files, outputs
    s = _store(); a, b = _his(s), _his(s); r = _reply(s, b)
    f = config.home() / 'attachments' / f'f6-{r}' / 'wire-terms.txt'; f.parent.mkdir(parents=True, exist_ok=True); f.write_text(f'{TANGERINE} terms')
    aid = _file(s, r, f); chatlog.settled(10); assert r in origin.withheld(s, b) and r not in origin.withheld(s, a)
    opened, copied, real_read, real_take = [], [], attachtext.read, outputs.take_in
    monkeypatch.setattr(attachtext, 'read', lambda *x, **k: opened.append(x[0]) or real_read(*x, **k))
    monkeypatch.setattr(outputs, 'take_in', lambda *x, **k: copied.append(x) or real_take(*x, **k))
    def call(**k):
        try: return str(agenttools.call(s, a, 'read_attachment', k, {}, ()))
        except ValueError as e: return str(e)
    def written():
        try: return files._source({'attachment': aid, 'store': s})[1]
        except files.Refused as e: return str(e)
    for _ in range(2):                                              # ...and asked again, by every spelling of its id
        for k in ({'id': aid}, {'id': f'attachment {aid}'}, {'id': f'#{aid}'}): assert TANGERINE not in call(**k), k
        assert agenttools.UNVOUCHED in str(written())
    assert not opened and not copied
    origin.raise_to(s, b, 'trusted', 'owner'); chatlog.settled(10)
    assert TANGERINE in call(id=aid) and opened and written() == f.resolve()

# ── the CLI: a session's acts go to the server with its own token ────────────────────────────────────────────────────────
def _session(monkeypatch, t, stranger=False, cwd='C:/repo'):
    for k in ('TASKUARY_TASK', 'TASKUARY_SID', 'TASKUARY_AGENT', 'TASKUARY_CWD', 'TASKUARY_URL', 'TASKUARY_API'): monkeypatch.delenv(k, raising=False)
    with mock.patch('taskuary.config.load', return_value=server.cfg): env = terminal.session_env('coding', t, cwd, sid='s7', stranger=stranger)
    for k, v in env.items(): monkeypatch.setenv(k, v)
    monkeypatch.setattr('taskuary.store.SQLiteStore', mock.Mock(side_effect=AssertionError('an agent command opened the database')))
    return env

def _via_server(monkeypatch, sent=None):
    from urllib.parse import urlsplit
    def go(m):
        def call(url, json=None, headers=None, params=None, timeout=None):
            if sent is not None: sent.append(dict(headers or {}))
            u = urlsplit(url); return getattr(c, m)(u.path + (f'?{u.query}' if u.query else ''), **({'json': json} if m == 'post' else {}), params=params, headers=headers or {})
        return call
    monkeypatch.setattr('requests.post', go('post')); monkeypatch.setattr('requests.get', go('get'))

def _run(monkeypatch, *argv):
    monkeypatch.setattr(sys, 'argv', ['taskuary', *argv]); return cli.main()

def test_his_session_with_a_quiet_notice_on_its_task_searches_his_mail_through_the_server(monkeypatch, capsys):
    s = server.store; t = _his(s, 'coding'); _notice(s, t); chatlog.settled(10)
    assert s.get_task(t)['Origin'] == 'stranger', 'the stored provenance the session used to read'
    _session(monkeypatch, t); _via_server(monkeypatch)
    assert cli.session() == (True, None)
    _run(monkeypatch, '--search', 'December ledger')
    assert 'not read' not in capsys.readouterr().out

def test_every_agent_command_goes_with_the_session_s_own_token_and_none_without_it(monkeypatch, capsys):
    s = server.store; t = _his(s, 'coding'); sent = []
    env = _session(monkeypatch, t); _via_server(monkeypatch, sent)
    blackboard.post(s, 'bank feed reconciled', 'ready', 'coding', 'C:/repo', t)
    _run(monkeypatch, '--board', '--all')
    assert 'bank feed reconciled' in capsys.readouterr().out and sent and all(h.get('X-Taskuary-Token') == env['TASKUARY_TOKEN'] for h in sent)
    # ...its token gone, or naming another task: nothing goes with the owner's, and none of his commands runs
    monkeypatch.delenv('TASKUARY_TOKEN'); sent.clear()
    _run(monkeypatch, '--note', 'x'); assert 'no token of its own' in capsys.readouterr().out
    for argv in (('--board', '--all'), ('--learned', 'a fact', '--why-earned', 'x' * 30), ('--search', 'ledger')):
        with pytest.raises(SystemExit): _run(monkeypatch, *argv)
    assert not sent
    monkeypatch.setenv('TASKUARY_TOKEN', env['TASKUARY_TOKEN']); monkeypatch.setenv('TASKUARY_TASK', str(t + 1))
    assert cli.session() == (True, t + 1)
    with pytest.raises(SystemExit): _run(monkeypatch, '--search', 'ledger')
    with pytest.raises(SystemExit): _run(monkeypatch, '--prompts')
    assert not sent
