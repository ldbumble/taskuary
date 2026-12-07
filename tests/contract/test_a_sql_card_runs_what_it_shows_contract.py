"""A SQL CARD RUNS WHAT IT SHOWS - LOCKED (the owner, 2026-12-06: "all flaws fix like this and then lock"; 2026-12-07: "help the user complete
their tasks and don't leave them hanging and say one thing but do another").

The walk: an agent proposed a DELETE on a Postgres card with the statement as the card's words (`text`). The card was headed "Read postgresql
on Northwind orders (Postgres)", and dismissed it read "read postgresql ... nothing ran" - three places each read their own list of fields for
the statement, and none read that one. Pinned through the real tools: the agent's own propose call over the route every CLI uses (/api/mcp),
his press through his page's route, each database stood in at its executor so nothing leaves the machine.
- every SQL executor x every field that can carry the statement x every kind of statement: the card is headed by what the statement's grammar
  does, the rulebook judges that same statement, the card holds it once under the field its executor runs, and his press runs exactly it;
- a SQL card that names no statement, or two that differ, is never shown: its agent is answered with the fix (locked rule 1);
- the same for every other executor that runs code its call carries (databases.RUNS).
No browser, no model. The people and the company are invented.

THIS FILE IS THE OWNER'S: no agent edits it, or tests/contract/LOCK, without his written OK (tests/test_contract_lock.py holds its hash).
A test here that fails is a broken product, never a test to adjust.
"""
import json, threading, time
from types import SimpleNamespace
from unittest import mock

import pytest
from fastapi.testclient import TestClient

from taskuary import config, databases, flow, general, guard, presswait, proposals, reports, scopes, server, terminal as term
from taskuary.store import SQLiteStore

c = TestClient(server.app)
SRV = config.load()['server']
OWNER = {'X-Taskuary-Token': 'pytest-owner-token'}
FIELDS = ('query', 'sql', 'statement', 'text')
# a statement, how its card is headed (its leading clause; a read is "read"), and its kind in the owner's rulebook (presspolicy)
STATEMENTS = (('select id, total from invoices where total > 100', 'read', 'read'),
              ('insert into invoices (id, total) values (9003, 12)', 'insert into invoices', 'send_connector'),
              ("UPDATE invoices SET status = 'void' WHERE id = 9001", 'update invoices', 'send_connector'),
              ('DELETE FROM invoices WHERE id IN (9001, 9002)', 'delete from invoices', 'destroy_data'),
              ('drop table invoices', 'drop table invoices', 'destroy_data'),
              ('TRUNCATE TABLE invoices', 'truncate table invoices', 'destroy_data'),
              ('with old as (select id from invoices where total = 0) delete from invoices where id in (select id from old)', 'delete', 'destroy_data'))


class World:
    "One owner's Taskuary on a database file of its own: every card that runs code connected as an agent tool, each stood in at its executor, its agent at work."
    def __init__(self, path):
        self.s, self.ran = SQLiteStore(str(path)), []
        self._on = [mock.patch.object(server, 'store', self.s)]; self._on[0].start()
        general._WOKEN.clear()
        self.tid = self.s.create_task({'Title': 'Tidy the orders table', 'Kind': 'general', 'Status': 'open', 'OriginBase': 'owner'}, 'owner')
        self.card = {t: self.s.save_connector({'Type': reports.card_of(t), 'Name': f'Northwind orders ({t})', 'Active': 1, 'Roles': 'tool', 'Scope': 'admin'}, 'owner')
                     for t in sorted(databases.RUNS)}
        live = SimpleNamespace(sid='run1', task_id=self.tid, alive=True, waiting=lambda: False, status_tail=lambda n=8: [], send_prompt=lambda text, **k: None)
        self._on += [mock.patch.dict(term.SESSIONS, {'run1': live}, clear=True), mock.patch.object(presswait, 'SETTLE_EVERY', .02),
                     mock.patch.dict(reports.REGISTRY, {t: (lambda cfg, t=t: self.ran.append((t, cfg.get(databases.RUNS[t]))) or ('1 row', '[]')) for t in databases.RUNS}),
                     mock.patch.object(general, 'to_agent', lambda *a, heard=None, **k: (heard and heard('woke')) or 'woke')]
        for m in self._on[1:]: m.start()

    def close(self):
        for m in reversed(self._on): m.stop()
        general._WOKEN.clear()

    def newest(self): return (self.s._one('SELECT MAX(ReviewId) AS m FROM review WHERE TaskId=?', (self.tid,)) or {}).get('m') or 0
    def agent(self, **args):
        "The agent's propose call over /api/mcp: (what it was answered, was it an error)."
        hdr = {'X-Taskuary-Token': SRV['agent_token'], guard.TASK_HDR: guard.task_proof(SRV, self.tid)}
        r = c.post(f'/api/mcp?task={self.tid}', headers=hdr, json={'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call', 'params': {'name': 'propose', 'arguments': args}})
        assert r.status_code == 200, r.text
        res = r.json()['result']; return res['content'][0]['text'], res['isError']

    def raised(self, t, **args):
        """One `propose kind system` on executor `t`, on a thread of its own as its CLI makes it: (the card it holds at, the thread, its answer) - the
        card None where the call was refused, its answer then already in."""
        before, out = self.newest(), {}
        th = threading.Thread(target=lambda: out.update(said=self.agent(kind='system', type=t, connector_id=self.card[t], **args)), daemon=True); th.start()
        end = time.time() + 8
        while time.time() < end and th.is_alive() and not (self.newest() > before and presswait.holding(self.newest())): time.sleep(.01)
        rid = self.newest() if self.newest() > before and th.is_alive() else None
        if not rid: th.join(8)
        return rid, th, out

    def press(self, rid, th, verb='approve'):
        "His press on the card as his page drew it; the agent's held call is answered."
        out = c.post(f'/api/reviews/{rid}/decide', headers=OWNER, json={'verb': verb, 'shown': json.loads(self.s.get_review(rid)['DraftText'])}).json()
        th.join(10); assert not th.is_alive(), 'the call still waits after he settled its card'
        return out


@pytest.fixture(scope='module')
def w(tmp_path_factory):
    world = World(tmp_path_factory.mktemp('sql') / 'taskuary.db')
    yield world
    world.close()


def _headed(w, rid) -> str:
    "What the card says its press does (proposals.tool_words), as it stands on the card's own line."
    rv = w.s.get_review(rid); said = proposals.tool_words(w.s, json.loads(rv['DraftText']))
    assert said in str(rv['Reason'] or ''), (said, rv['Reason'])
    return said


@pytest.mark.parametrize('t', sorted(databases.SQL))
def test_every_sql_card_is_headed_judged_and_run_as_the_statement_it_shows(w, t):
    for field in FIELDS:
        for q, verb, kind in STATEMENTS:
            del w.ran[:]
            rid, th, out = w.raised(t, **{field: q}, why='Asked for in the task')
            assert rid, (t, field, q, out)
            p = json.loads(w.s.get_review(rid)['DraftText'])
            # ...the card holds the statement once, under the field its executor runs
            assert p.get('query') == q and not {'sql', 'statement', 'text'} & set(p), (t, field, p)
            assert _headed(w, rid).lower().startswith(verb + ' '), (t, field, q, _headed(w, rid))
            assert scopes.kind_of(t, p) == kind, (t, field, q)
            assert w.ran == [], (t, field, q)                              # ...nothing before his press
            got = w.press(rid, th)
            assert w.ran == [(t, q)], (t, field, q, got)                   # ...and his press runs exactly what the card showed


def test_a_dismissed_write_is_said_as_the_write_it_was(w):
    "The walk's own shape: a DELETE as the card's words, dismissed - the agent is told which act did not run, never 'read postgresql'."
    del w.ran[:]
    rid, th, out = w.raised('postgresql', text='DELETE FROM invoices WHERE id IN (9001, 9002)', why='Removes only invoices 9001 and 9002')
    assert _headed(w, rid).lower().startswith('delete from invoices on northwind orders (postgresql)'), _headed(w, rid)
    w.press(rid, th, 'reject')
    said = out['said'][0].lower()
    assert 'delete from invoices' in said and 'read postgresql' not in said and w.ran == [], said


@pytest.mark.parametrize('t', sorted(databases.RUNS))
def test_a_card_with_no_code_to_run_is_never_shown(w, t):
    before = w.newest()
    for args in ({}, {'why': 'Tidy the table'}, {databases.RUNS[t]: '  '}):
        rid, th, out = w.raised(t, **args)
        assert rid is None and out['said'][1] and f'`{databases.RUNS[t]}`' in out['said'][0], (t, args, out)
    assert w.newest() == before


@pytest.mark.parametrize('t', sorted(databases.SQL))
def test_two_statements_that_differ_are_never_one_card(w, t):
    "Which one his press would run is not the card's to guess: the same statement under two names is that statement; two that differ are refused."
    before = w.newest()
    rid, th, out = w.raised(t, query='DELETE FROM invoices WHERE id = 9001', text='Remove the duplicate invoice')
    assert rid is None and out['said'][1] and '`query`' in out['said'][0] and w.newest() == before, out
    rid, th, out = w.raised(t, query='DELETE FROM invoices WHERE id = 9001', text='DELETE FROM invoices WHERE id = 9001')
    p = json.loads(w.s.get_review(rid)['DraftText'])
    assert p.get('query') == 'DELETE FROM invoices WHERE id = 9001' and 'text' not in p
    w.press(rid, th, 'reject')


@pytest.mark.parametrize('t', sorted(set(databases.RUNS) - databases.SQL))
def test_every_other_executor_that_runs_code_runs_the_cards_words(w, t):
    "The same split outside SQL (a GraphQL document, a script on a remote box): the card's words are the code, under the field its executor runs."
    k, code = databases.RUNS[t], 'mutation { voidInvoice(id: 9001) { id } }'
    for field in (k, 'text'):
        del w.ran[:]
        rid, th, out = w.raised(t, **{field: code})
        assert rid, (t, field, out)
        p = json.loads(w.s.get_review(rid)['DraftText'])
        assert p.get(k) == code and (k == 'text' or 'text' not in p), (t, field, p)
        w.press(rid, th)
        assert w.ran == [(t, code)], (t, field)


@pytest.mark.parametrize('t', sorted(databases.SQL))
def test_what_a_step_read_is_never_pasted_into_a_statement_under_any_name(t):
    "A routine's SQL step: an earlier step's output pasted into its statement is refused whichever field names it; his own inputs may fill it."
    for field in FIELDS:
        assert flow.pasted_sql({'type': t, field: "delete from invoices where vendor = '{{lookup.name}}'"}) and \
            not flow.pasted_sql({'type': t, field: "select * from invoices where vendor = '{{inputs.vendor}}'"}), (t, field)


def test_one_reader_names_the_statement():
    "The label, the rulebook and the route read the statement through databases - no second list of its fields anywhere in the package."
    import pathlib, re
    src = {f.name: f.read_text(encoding='utf-8') for f in pathlib.Path(databases.__file__).parent.glob('*.py')}
    lists = [n for n, s in src.items() if n != 'databases.py' and re.search(r"\(\s*'query',\s*'sql'|STATEMENT_KEYS", s)]
    assert not lists, lists
