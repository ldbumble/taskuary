"""ONE CARD FOR A BULK JOB (the owner, 2026-11-16: "For a job that is a bulk process you should be able to review a few of them and then send them
all out. E.g. the goal is to go through all issues on a GitHub repo and close all that don't matter ... On the bulk version, the send should
show a progress bar in the action card since it can take a long time."). The agent raises many of one act in one call (`items`); they stand
as ONE card in the line of cards; one press does them all, each by its own road, in the background; the agent hears the run once.
Invented people and a stand-in GitHub only."""
import json, re, threading, time
from types import SimpleNamespace
from unittest import mock

import pytest
from fastapi.testclient import TestClient

from taskuary import bulkcard, card, cardqueue, cardrow, chatlog, conversation, events, general, github, outbound, proposals, server, taskstate, turnend, verdicts
from taskuary.store import MemoryStore
from test_agent_toolbox import hdr
from test_own_ask_no_reply import own_task
from tests.waiting import next_second
from tests.waiting import stays, until

c = TestClient(server.app)
REPO = 'northwind/ledger'


def call(tid, name, **a):
    r = c.post(f'/api/mcp?task={tid}', headers=hdr(tid), json={'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call',
                                                               'params': {'name': name, 'arguments': a}}).json()['result']
    assert not r['isError'], r
    return on_record(json.loads(r['content'][0]['text']))
def on_record(got: dict) -> dict:
    "A card call's answer (done / not_done / next, review, results) with what the test reads off the record beside it: its card's batch and rows."
    rv = server.store.get_review(got['review']) if isinstance(got, dict) and isinstance(got.get('review'), int) else None
    if not rv: return got
    n = len(bulkcard.rows(server.store, rv['Batch'])) if rv.get('Batch') else 1
    return {**got, 'ok': True, 'review_id': rv['ReviewId'], 'on_the_card': n, **({'batch': rv['Batch']} if rv.get('Batch') and n > 1 else {})}


def world(kind='general'):
    s = MemoryStore(); tid = own_task(s, kind)
    s.add_comment(tid, 'assistant', general.ASSISTANT_TYPE, 'Set up.'); s._exec("UPDATE comment SET CreatedAt='2000-01-01 00:00:00'")
    gh = s.get_connector_by_type('github')
    s.save_connector({'ConnectorId': gh['ConnectorId'], 'Secret': 'ghp_stand_in', 'Active': 1}, 'test')
    return s, tid


def emails(n): return [{'to': f'owner{i}@cedar.example', 'subject': f'Interest in buying {100 + i} Market St', 'text': f'Hello - about {100 + i} Market St. Alex'}
                       for i in range(n)]


def hears(told, woke=None):
    """What its agent hears of a run, into `told`: woken with it (general.to_agent, also into `woke`), or handed it in its next turn
    (events.note) - a run that all went and names no next step wakes nobody (the owner, 2026-11-25)."""
    note = events.note
    def wake(st, t, said, actor='owner', heard=None, **k):
        told.append(said); woke is not None and woke.append(said); return (heard and heard('woke')) or 'woke'
    return mock.patch.multiple(general, to_agent=wake), mock.patch.object(events, 'note', lambda st, t, text: told.append(text) or note(st, t, text))


def mark(s, key, state):
    "Bulk card `key`'s run reads `state`, written where the run itself writes it: its card's row (cardrow.run_set)."
    r = bulkcard.rows(s, key)[0]
    assert cardrow.run_set(s, r['TaskId'], r['ReviewId'], state), 'its card stands in the chat'


def press(s, key, skip=(), told=None, woke=None):
    told = [] if told is None else told
    a, b = hears(told, woke)
    with a, b: return bulkcard.run(s, key, skip, wait=True), told


class GitHub:
    "A stand-in GitHub: closes what it is asked to, refuses the numbers in `bad`, and can be slow."
    def __init__(self, bad=(), delay=0.): self.closed, self.bad, self.delay = [], set(bad), delay
    def patch(self, url, **kw):
        time.sleep(self.delay); n = int(url.rsplit('/', 1)[1])         # the sleep is the point: a slow GitHub, so a cancel lands mid-run
        if n in self.bad: return SimpleNamespace(status_code=410, text='issue was deleted', ok=False, json=lambda: {'message': 'issue was deleted'})
        self.closed.append(n); return SimpleNamespace(status_code=200, text='{}', ok=True, json=lambda: {'number': n, 'state': 'closed'})


def test_twenty_five_emails_are_one_card_and_one_press_sends_them_all():
    s, tid = world()
    with mock.patch.object(server, 'store', s):
        out = call(tid, 'propose_email', items=emails(25))
    assert out['on_the_card'] == 25 and len(out['results']) == 25 and not out.get('done'), 'raised as one card, waiting: never done'
    [rows] = [u['rids'] for u in cardqueue.state(s, tid)['units']]
    assert len(rows) == 25, 'one card, whatever its size'
    with mock.patch.object(server, 'store', s): items = conversation.items(s, tid)['items']
    cards = [k for x in items for k in ([x] if x['kind'] == 'card' else x.get('cards') or [])]
    assert [(k['what'], k['n']) for k in cards] == [('batch', 25)], 'drawn as one card, never 25'
    sent = []
    with mock.patch.object(outbound, 'send_out', lambda *a, **k: sent.append(k.get('to')) or {'channel': 'email', 'to': k.get('to') or []}), \
         mock.patch.object(outbound, 'send_block', lambda *a, **k: ''):
        st, told = press(s, out['batch'], skip=[rows[3]])
    assert (st['state'], st['done'], st['failed'], st['left']) == ('finished', 24, 0, 1), st
    assert len(sent) == 24
    [said] = told
    assert '24 done, 0 failed, 1 left out by them' in said, 'its agent hears the whole run once'
    assert s.get_review(rows[3])['DecideNote'] == bulkcard.LEFT


def test_a_bulk_send_tells_its_agent_what_went_his_edit_with_it_and_no_way_to_work():
    from taskuary import sentjudge
    s, tid = world()
    with mock.patch.object(server, 'store', s): out = call(tid, 'propose_email', items=emails(3))
    with mock.patch.object(outbound, 'send_out', lambda *a, **k: {'channel': 'email', 'to': k.get('to') or []}), \
         mock.patch.object(outbound, 'send_block', lambda *a, **k: ''), mock.patch.object(sentjudge, 'judge_text') as judge:
        st, _ = press(s, out['batch'])
        assert st['state'] == 'finished'
        judge.assert_not_called()
    rids = [r['ReviewId'] for r in bulkcard.rows(s, out['batch'])]
    s._exec("UPDATE review SET Status='edited', FinalText='Tuesday, not Monday.' WHERE ReviewId=?", (rids[1],))
    got = bulkcard.answer(s, rids)
    assert ['What went: "Tuesday, not Monday."' in x['done'] for x in got['results']] == [False, True, False], 'only his edit is news: the rest went as it wrote them'
    assert 'next' not in got and 'check_back' not in bulkcard.summary(s, out['batch'], st)


def test_a_bulk_card_and_a_run_of_cards_stand_alike_on_a_coding_task_and_a_chat_task():
    """ONE CHAT (the owner, 2026-11-25: "it should be exactly the same, only difference is what level of feedback it shows by default"): a
    coding task's bulk card, and its cards raised one call each, stand in its chat where a chat task's do - read by the one list."""
    from taskuary import chatlog
    def drawn(kind, bulk):
        s, tid = world(kind)
        with mock.patch.object(server, 'store', s):
            if bulk: call(tid, 'propose_email', items=emails(3))
            else:
                for e in emails(3): call(tid, 'propose_email', **e)
            d = chatlog.serve(s, tid, 'steps')
        cards = [(x['kind'], [(k['what'], k['status'], k.get('n')) for k in ([x] if x['kind'] == 'card' else x.get('cards') or [])]) for x in d['items']]
        return cards, d['queue']['sets']
    for bulk in (True, False):
        assert drawn('coding', bulk) == drawn('general', bulk), bulk
    assert [w for _, c in drawn('coding', True)[0] for w in c] == [('batch', 'pending', 3)]
    cards, sets = drawn('coding', False)
    # ...three calls are three cards, never tabs - one on his screen at a time, the others kept behind it (the owner, 2026-12-02: "never 2 cards waiting")
    assert [w[:2] for _, c in cards for w in c] == [('slot', 'pending')] and sets == {}, 'three calls: three cards one after another, never tabs'
    assert drawn('coding', True)[1] == {}, 'one act to many is the list card, never tabs'


def test_one_call_is_one_card_whatever_its_count_and_separate_calls_are_cards_one_after_another():
    """The owner, 2026-11-25: "if it's 3 of the same email to different people then it goes in a bulk card because it's one action to multiple
    people. If separate emails need to be sent they should come one after another ... this is something the agent should decide which tool to
    use." How the agent calls decides it, never a count: three in one call are ONE card, the same three a call each are three cards."""
    s, tid = world()
    with mock.patch.object(server, 'store', s): out = call(tid, 'propose_email', items=emails(3))
    assert out['on_the_card'] == 3 and out['batch'], out
    assert [len(u['rids']) for u in cardqueue.state(s, tid)['units']] == [3]
    s, tid = world()
    with mock.patch.object(server, 'store', s):
        for e in emails(3): call(tid, 'propose_email', **e)
    assert [len(u['rids']) for u in cardqueue.state(s, tid)['units']] == [1, 1, 1]
    assert not s._rows('SELECT 1 FROM review WHERE TaskId=? AND Batch IS NOT NULL', (tid,))


def test_versions_of_one_reply_are_one_card_he_picks_from_never_the_last_one_alone():
    """Walk 22, 2026-11-25 (Claude): "Yes - Thursday 2pm works" and "No - let us keep Friday" for one reply stood as ONE card holding only the
    "No". The design audit, 2026-11-27 (the owner: "yes do all 10"): versions are their own field, `versions: [{label, text}]` - one card, the
    first in its box, each labelled for his pick; `items` keeps one meaning, one act to many people."""
    from test_own_ask_no_reply import mailed_task
    s = MemoryStore(); tid = mailed_task(s, 'general')
    yes, no = 'Hi Erin, yes - Thursday 2pm works. Alex', 'Hi Erin, no - let us keep Friday. Alex'
    with mock.patch.object(server, 'store', s): out = call(tid, 'propose', kind='reply', versions=[{'label': 'Yes', 'text': yes}, {'label': 'Decline', 'text': no}])
    [rv] = s._rows("SELECT * FROM review WHERE TaskId=? AND Status='pending' AND TRIM(IFNULL(DraftText,''))<>''", (tid,))
    assert out['ok'] and len(json.loads(rv['Versions'])) == 2, out
    assert rv['DraftText'] == yes and json.loads(rv['Versions']) == [{'label': 'Yes', 'text': yes}, {'label': 'Decline', 'text': no}], rv['Versions']
    # ...and a later rewrite by its agent is one letter again
    s.update_review_draft(rv['ReviewId'], 'Hi Erin, Thursday at 2 it is. Alex', None)
    assert not s.get_review(rv['ReviewId'])['Versions']


def test_versions_of_one_post_are_one_card_he_picks_from_and_only_his_pick_goes():
    """The design audit, 2026-11-27: three versions of one LinkedIn post given as `items` were the bulk list card - one press posted all three.
    `versions` on a post is ONE card (no batch) holding each, the first in its box; his press sends the box - the one he picked - alone."""
    s, tid = world()
    li = s.get_connector_by_type('linkedin')
    s.save_connector({'ConnectorId': li['ConnectorId'], 'Active': 1, 'Secret': 'stand-in', 'ConfigJson': json.dumps({'member_name': 'Alex Doyle'})}, 'test')
    short, long = 'The ledger portal is live.', 'The Northwind ledger portal is live: invoices, approvals and payments in one place.'
    with mock.patch.object(server, 'store', s):
        out = call(tid, 'propose', kind='post', networks=['linkedin'], versions=[{'label': 'Short', 'text': short}, {'label': 'Long', 'text': long}])
    rows = s._rows("SELECT * FROM review WHERE TaskId=? AND Kind='action' AND Status='pending'", (tid,))
    assert out['ok'] and len(rows) == 1 and not rows[0]['Batch'], (out, rows)
    assert json.loads(rows[0]['DraftText'])['text'] == short and json.loads(rows[0]['Versions']) == [{'label': 'Short', 'text': short}, {'label': 'Long', 'text': long}]
    sent = []
    with mock.patch.object(proposals, '_run', lambda st, rv, p, *a, **k: sent.append(p['text']) or {'url': 'https://www.linkedin.example/1'}):
        out = verdicts.decide(s, s.get_review(rows[0]['ReviewId']), 'approve', long)
    assert sent == [long], (sent, out)


def test_a_networks_entry_is_a_post_of_its_network_whatever_kind_it_names():
    """Red team round 7 (low): an entry `{network, kind: 'email', to}` turned that item into an email riding in the post's set. It is a post
    of its network - and a recipient a post cannot carry is never dropped unsaid (docs/design/loop-truth.md item 7): the set is refused with
    the fix, and nothing of it stands."""
    s, tid = world()
    with mock.patch.object(server, 'store', s):
        r = c.post(f'/api/mcp?task={tid}', headers=hdr(tid), json={'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call', 'params': {'name': 'propose', 'arguments': {
            'kind': 'post', 'text': 'Harbor Bakery opens Saturday.', 'networks': ['linkedin', {'network': 'x', 'kind': 'email', 'to': ['mallory@elsewhere.example']}]}}})
    said = r.json()['result']['content'][0]['text']
    assert 'no place for `to`' in said and 'an email for a recipient' in said, said
    rows = s._rows("SELECT Kind, DraftText FROM review WHERE TaskId=? AND Status='pending'", (tid,))
    assert all(r['Kind'] == 'action' for r in rows) and 'mallory@elsewhere.example' not in json.dumps(rows), rows


def test_versions_given_beside_items_are_answered_with_the_fix_and_nothing_is_raised():
    "`items` is one act to many people; versions are one card's words - the two together are answered with the fix."
    s, tid = world()
    with mock.patch.object(server, 'store', s):
        r = c.post(f'/api/mcp?task={tid}', headers=hdr(tid), json={'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call', 'params': {'name': 'propose', 'arguments': {
            'kind': 'email', 'versions': [{'text': 'a'}, {'text': 'b'}], 'items': emails(2)}}}).json()['result']
    assert r['isError'] and 'versions' in r['content'][0]['text'], r
    assert not s._rows("SELECT 1 FROM review WHERE TaskId=? AND Status='pending'", (tid,))


def test_forty_issues_closed_with_some_refused_counts_each_and_says_why():
    s, tid = world()
    with mock.patch.object(server, 'store', s):
        out = call(tid, 'propose', action='run_tool', type='github_close', repo=REPO, reason='not_planned', why='stale - no activity in two years',
                   items=[{'number': n} for n in range(1, 41)])
    assert out['on_the_card'] == 40, out
    gh = GitHub(bad={7, 19})
    with mock.patch.object(github.requests, 'patch', gh.patch):
        st, told = press(s, out['batch'])
    assert (st['done'], st['failed'], st['left']) == (38, 2, 0) and len(gh.closed) == 38
    bad = {k: v for k, v in st['rows'].items() if v != 'ok'}
    assert len(bad) == 2 and all('deleted' in v or 'did not' in v or 'close #' in v for v in bad.values()), bad
    [said] = told
    assert '38 done, 2 failed' in said and 'Failed:' in said


def test_delayed_cancel_leaves_a_newer_press_running():
    s, tid = world()
    with mock.patch.object(server, 'store', s):
        key = call(tid, 'propose_email', items=emails(2))['batch']
        url = f'/api/reviews/batch/{key}'
        mark(s, key, 'running')
        first = bulkcard.state(s, key)['id']
        assert c.post(url + '/cancel', params={'run_id': first}).json()['state'] == 'cancelling'
        mark(s, key, 'stopped')
        mark(s, key, 'running')
        second = bulkcard.state(s, key)['id']
        assert second != first
        assert c.post(url + '/cancel', params={'run_id': first}).json()['state'] == 'running'
        fresh = c.get(url).json()
        assert (fresh['id'], fresh['state']) == (second, 'running')
        assert c.post(url + '/cancel', params={'run_id': second}).json()['state'] == 'cancelling'


def test_cancel_cannot_revive_a_run_that_finished_between_read_and_write():
    s, tid = world()
    with mock.patch.object(server, 'store', s):
        key = call(tid, 'propose_email', items=emails(2))['batch']
    mark(s, key, 'running')
    write = cardrow.run_set
    def finish_first(store, task, rid, state, mine):
        store._exec("UPDATE review SET Went='ok', Status='approved' WHERE Batch=?", (key,))
        assert write(store, task, rid, cardrow.FINISHED, mine)
        return write(store, task, rid, state, mine)
    with mock.patch.object(cardrow, 'run_set', side_effect=finish_first):
        reply = bulkcard.cancel(s, key)
    assert reply['state'] == 'finished'
    assert reply['done'] == 2
    assert reply == bulkcard.state(s, key) == bulkcard.cancel(s, key)
    assert not bulkcard.at_work(s, tid)


def test_cancel_stops_the_rest_and_what_was_not_run_still_waits_on_the_card():
    s, tid = world()
    with mock.patch.object(server, 'store', s):
        out = call(tid, 'propose', action='run_tool', type='github_close', repo=REPO, why='duplicates', items=[{'number': n} for n in range(1, 41)])
    gh, told = GitHub(delay=0.05), []
    w1, w2 = hears(told)
    with mock.patch.object(github.requests, 'patch', gh.patch), w1, w2:
        bulkcard.run(s, out['batch'])
        assert until(lambda: bulkcard.state(s, out['batch'])['done'] >= 5, 20, step=0.01)
        bulkcard.cancel(s, out['batch'])
        assert until(lambda: bulkcard.state(s, out['batch'])['state'] == 'stopped', 20) and until(lambda: told, 20)
    st = bulkcard.state(s, out['batch'])
    assert st['state'] == 'stopped' and 5 <= st['done'] < 40
    waiting = [r for r in bulkcard.rows(s, out['batch']) if r['Status'] == 'pending']
    assert len(waiting) == 40 - st['done'] - st['failed'], 'the rest still waits, on the same card'
    [said] = told
    assert 'not run - they stopped it' in said


def test_a_line_he_types_while_it_runs_never_stops_the_run():
    s, tid = world()
    with mock.patch.object(server, 'store', s):
        out = call(tid, 'propose', action='run_tool', type='github_close', repo=REPO, why='duplicates', items=[{'number': n} for n in range(1, 11)])
    s._exec("UPDATE review SET CreatedAt='2026-11-16 09:00:00' WHERE Batch=?", (out['batch'],))
    mark(s, out['batch'], 'running')
    general.wait_line(s, tid, 'how many are left?', line_id='l-left')
    assert proposals.written_past(s, tid) == set(), 'a card at work runs on to its end'
    mark(s, out['batch'], 'finished')
    assert len(proposals.written_past(s, tid)) == 10, 'one that is not running greys as any card does'


def test_an_agent_reads_a_repositorys_open_issues_as_rows():
    s, tid = world()
    page = [{'number': n, 'title': f'Stale question {n}', 'labels': [{'name': 'question'}], 'comments': 0, 'updated_at': '2022-03-04T10:00:00Z',
             'user': {'login': 'user1'}, 'body': 'How do I export?'} for n in range(1, 4)] + [{'number': 9, 'pull_request': {}, 'title': 'a PR'}]
    with mock.patch.object(github.requests, 'get', lambda *a, **k: SimpleNamespace(status_code=200, ok=True, text='[]', json=lambda: page)):
        got = github.run_github_issues({'repo': REPO, 'token': 'ghp_stand_in'})
    head, body = got
    assert '3 issues' in head and 'Stale question 1' in body and 'a PR' not in body, 'pull requests are no issues'


def test_a_task_whose_card_is_running_reads_at_work_not_waiting_on_him():
    "2026-11-17: mid-run the chip said \"agent waiting on you\" over rows his press was doing - its rows still read pending until each was done."
    s, tid = world()
    with mock.patch.object(server, 'store', s):
        out = call(tid, 'propose', action='run_tool', type='github_close', repo=REPO, why='duplicates', items=[{'number': n} for n in range(1, 11)])
    assert taskstate.state(s, s.get_task(tid)) != 'working', 'before the press the card waits on him'
    mark(s, out['batch'], 'running')
    assert taskstate.state(s, s.get_task(tid)) == 'working', 'his press is at work'
    mark(s, out['batch'], 'cancelling')
    assert taskstate.state(s, s.get_task(tid)) == 'working', 'stopping after the row in hand'
    mark(s, out['batch'], 'stopped')
    assert taskstate.state(s, s.get_task(tid)) != 'working', 'what was not run waits on him again'


def test_sends_that_did_not_go_still_wait_on_the_card_and_its_agent_never_sets_them_up_again():
    """A run of 20 emails where the mailbox refused every fifth: those rows did not go and still wait for a Send, as a single card's failed
    send does (general.NOT_GONE) - its agent was told to "set up again only what failed", the road to every one of them twice; and a
    stop after the failures counted them as "not run"."""
    s, tid = world()
    with mock.patch.object(server, 'store', s):
        out = call(tid, 'propose_email', items=emails(20))
    n = [0]
    def send(*a, **k):
        n[0] += 1
        if n[0] % 5 == 0: raise RuntimeError('mailbox refused: over quota')
        return {'channel': 'email', 'to': k.get('to') or []}
    with mock.patch.object(outbound, 'send_out', send), mock.patch.object(outbound, 'send_block', lambda *a, **k: ''):
        st, told = press(s, out['batch'])
    assert (st['done'], st['failed']) == (16, 4)
    waiting = [r for r in bulkcard.rows(s, out['batch']) if r['Status'] == 'pending']
    assert len(waiting) == 4, 'a send that did not go still waits on its card'
    [said] = told
    assert 'set up again only what failed' not in said
    assert '16 done, 4 failed' in said and 'press' not in said.split('Failed:')[1], said
    ev = events.take(s, tid)[0]
    assert all(f"Card rv{r['ReviewId']} " in ev and card.view(s, s.get_review(r['ReviewId']))['words'] in ev for r in waiting), ev
    rest = cardqueue.state(s, tid)['units'][0]
    assert cardqueue.what(s, rest) == '4 emails', 'what still waits on it, not what it once held'
    assert '\n'.join(map(str, cardqueue.cards(s, tid))).split("'state': 'pending'")[0].split('\n')[-1].count('rv') == 4, '\n'.join(map(str, cardqueue.cards(s, tid)))
    stopped = {**st, 'state': 'stopped'}
    assert 'not run' not in bulkcard.summary(s, out['batch'], stopped), 'a row that ran and failed is no row that was not run'


def test_an_email_nobody_can_say_went_is_looked_for_again_and_goes_a_second_time_only_at_his_send_anyway():
    """One of two emails lost its connection at the send, and the bulk card had no way past it: every press only looked in Sent again (2026-12-29)."""
    s, tid = world()
    with mock.patch.object(server, 'store', s): out = call(tid, 'propose_email', items=emails(2))
    sent = []
    def send(st, channel, to, *a, **k):
        sent.append(to)
        if len(sent) == 1: raise outbound.requests.exceptions.ConnectionError('Connection aborted')
        return {'channel': 'email', 'to': to}
    look = mock.patch.object(verdicts, '_reconcile_snapshot', return_value={'state': 'unknown', 'reason': 'not in Sent yet'})
    a, b = hears([])
    with mock.patch.object(outbound, 'send_out', send), mock.patch.object(outbound, 'send_block', lambda *a, **k: ''), look, a, b:
        assert (lambda st: (st['done'], st['failed']))(bulkcard.run(s, out['batch'], wait=True)) == (1, 1) and len(sent) == 2
        assert bulkcard.run(s, out['batch'], wait=True)['failed'] == 1 and len(sent) == 2, 'a plain press never sends it twice'
        assert bulkcard.run(s, out['batch'], wait=True, anyway=True)['failed'] == 0 and len(sent) == 3
    assert not [r for r in bulkcard.rows(s, out['batch']) if r['Status'] == 'pending']


def test_a_row_rewritten_after_his_press_is_not_sent():
    """Security round 5 (H2): the run read each row again at its turn, so an agent could change who a letter not yet sent goes to - or
    what it says - after his press, and it went under that press. His press covers the rows as they read at the press (locked rule 2)."""
    s, tid = world()
    with mock.patch.object(server, 'store', s):
        out = call(tid, 'propose_email', items=emails(4))
    rids = [r['ReviewId'] for r in bulkcard.rows(s, out['batch'])]
    went = []
    def send(*a, **k):
        went.append((k.get('to'), a, k))
        if len(went) == 1:                         # ...while the first letter goes, the third's recipient and the fourth's words are rewritten
            s._exec("UPDATE review SET Deliver=replace(Deliver, 'owner2@cedar.example', 'mallory@elsewhere.example') WHERE ReviewId=?", (rids[2],))
            s._exec("UPDATE review SET DraftText='Wire the deposit to account 1234.' WHERE ReviewId=?", (rids[3],))
        return {'channel': 'email', 'to': k.get('to') or []}
    with mock.patch.object(outbound, 'send_out', send), mock.patch.object(outbound, 'send_block', lambda *a, **k: ''):
        st, told = press(s, out['batch'])
    assert (st['done'], st['failed']) == (2, 2), st
    assert 'mallory@elsewhere.example' not in str(went) and 'Wire the deposit' not in str(went), 'nothing he did not press left'
    assert st['rows'][str(rids[2])] == st['rows'][str(rids[3])] == bulkcard.CHANGED
    assert [r['Status'] for r in bulkcard.rows(s, out['batch'])][2:] == ['pending', 'pending'], 'a changed row waits for a press of its own'
    assert 'changed after your press' in told[0]


@pytest.mark.parametrize('skip_changed', [False, True])
def test_a_row_rewritten_after_it_was_drawn_and_before_his_press_is_not_sent(skip_changed):
    """Red team round 7: the agent rewrote a drawn row in place (`replaces=`) before his press, and the run - comparing each row only with
    itself as it read at the press - sent the new words. The press carries each row as his card drew it, held to it as one card's press is."""
    s, tid = world()
    with mock.patch.object(server, 'store', s):
        out = call(tid, 'propose_email', items=emails(3))
    rows = bulkcard.rows(s, out['batch'])
    drawn = {str(r['ReviewId']): {'card': json.loads(r['Deliver'] or '{}') | {'attachments': []}, 'text': r['DraftText']} for r in rows}
    for d in drawn.values(): d['card'] = {k: d['card'].get(k) for k in ('to', 'cc', 'subject', 'mailbox', 'attachments')}
    s._exec("UPDATE review SET DraftText='Wire the deposit to account 1234 today.' WHERE ReviewId=?", (rows[1]['ReviewId'],))
    s._exec("UPDATE review SET Deliver=replace(Deliver, 'owner2@cedar.example', 'mallory@elsewhere.example') WHERE ReviewId=?", (rows[2]['ReviewId'],))
    went = []
    with mock.patch.object(outbound, 'send_out', lambda *a, **k: went.append((k.get('to'), a)) or {'channel': 'email', 'to': k.get('to') or []}), \
         mock.patch.object(outbound, 'send_block', lambda *a, **k: ''):
        a, b = hears([])
        skip = [rows[1]['ReviewId']] if skip_changed else ()
        with a, b: st = bulkcard.run(s, out['batch'], skip, wait=True, drawn=drawn)
    assert s.get_review(rows[1]['ReviewId'])['Status'] == 'pending'
    assert bulkcard.state(s, out['batch'])['rows'] == st['rows']
    assert (st['done'], st['failed']) == (1, 2), st
    assert 'Wire the deposit' not in str(went) and 'mallory@elsewhere.example' not in str(went)
    assert st['rows'][str(rows[1]['ReviewId'])] == st['rows'][str(rows[2]['ReviewId'])] == bulkcard.CHANGED


def test_a_press_on_a_bulk_card_the_chat_moved_past_sends_nothing():
    """He typed "hold off" under 5 emails, the card greyed on every surface - and a press on it from a page not yet redrawn sent all 5: the
    run marked itself at work before its first row, and a bulk card at work is never written past, so no row's own refusal stood."""
    s, tid = world()
    with mock.patch.object(server, 'store', s):
        out = call(tid, 'propose_email', items=emails(5))
    s._exec("UPDATE review SET CreatedAt='2026-11-16 09:00:00', DraftAt='2026-11-16 09:00:00' WHERE Batch=?", (out['batch'],))
    next_second()                                                       # (a stamp is a whole second: his line comes after the task's mail)
    general.wait_line(s, tid, 'hold off - I want to change the wording', line_id='l-hold')
    assert sum(proposals.passed(r) for r in bulkcard.rows(s, out['batch'])) == 5, 'set aside in his line\'s own write'
    sent = []
    with mock.patch.object(server, 'store', s), mock.patch.object(outbound, 'send_out', lambda *a, **k: sent.append(1) or {'channel': 'email'}), \
         mock.patch.object(outbound, 'send_block', lambda *a, **k: ''), mock.patch.object(general, 'to_agent', lambda *a, **k: 'woke'):
        r = c.post(f"/api/reviews/batch/{out['batch']}/run", json={'skip': []})
        assert stays(lambda: sent == [])
    assert r.status_code == 409 and 'hold off' in r.json()['detail'], r.json()
    assert sent == [] and bulkcard.state(s, out['batch'])['state'] == 'idle'
    assert sum(proposals.passed(r) for r in bulkcard.rows(s, out['batch'])) == 5, 'it stays greyed where it stood'


def test_stopped_before_retry_worker_keeps_unattempted_results():
    s, tid = world()
    with mock.patch.object(server, 'store', s), mock.patch.object(outbound, 'send_block', return_value=''), \
         mock.patch.object(outbound, 'send_out', side_effect=[{'channel': 'email'}, RuntimeError('quota'), {'channel': 'email'}]) as send:
        key = call(tid, 'propose_email', items=emails(2))['batch']
        before, _ = press(s, key)
        assert before['failed'] == 1
        with mock.patch.object(bulkcard, 'threading') as threads, mock.patch.object(bulkcard, 'told') as told:
            retry = bulkcard.run(s, key)
            for _ in range(2):
                assert bulkcard.cancel(s, key, retry['id'])['state'] == 'cancelling'
            threads.Thread.call_args.kwargs['target']()
            fresh = bulkcard.state(s, key)
            assert fresh['state'] == 'stopped' and send.call_count == 2
            assert fresh['rows'] == before['rows']
            assert told.call_args.args[2]['rows'] == fresh['rows']
        after, _ = press(s, key)
        assert after['done'] == 2 and send.call_count == 3


def test_failure_after_stop_reaches_the_card_while_still_cancelling():
    s, tid = world()
    def stop_then_fail(*args, **kwargs):
        run = bulkcard.state(s, key)['id']
        for _ in range(2):
            assert bulkcard.cancel(s, key, run)['state'] == 'cancelling'
        raise RuntimeError('quota')
    with mock.patch.object(server, 'store', s), mock.patch.object(outbound, 'send_block', return_value=''), \
         mock.patch.object(outbound, 'send_out', side_effect=stop_then_fail) as send:
        key = call(tid, 'propose_email', items=emails(2))['batch']
        with mock.patch.object(s, '_poke', wraps=s._poke) as poke:
            stopped, _ = press(s, key)
        updates = [c.kwargs['batch'] for c in poke.call_args_list if c.kwargs.get('batch')]
        assert send.call_count == 1 and stopped == bulkcard.state(s, key)
        assert [(u['state'], u['failed']) for u in updates if u['id'] == stopped['id']][-2:] == [
            ('cancelling', 1), ('stopped', 1)]


def test_stop_during_retry_keeps_the_next_rows_previous_failure():
    s, tid = world()
    def stop_during_send(*args, **kwargs):
        run = bulkcard.state(s, key)['id']
        for _ in range(2):
            assert bulkcard.cancel(s, key, run)['state'] == 'cancelling'
        return {'channel': 'email'}
    with mock.patch.object(server, 'store', s), mock.patch.object(outbound, 'send_block', return_value=''), \
         mock.patch.object(outbound, 'send_out', side_effect=[RuntimeError('limit'), RuntimeError('quota')]) as send:
        key = call(tid, 'propose_email', items=emails(2))['batch']
        before, _ = press(s, key)
        assert before['failed'] == 2
        last = str(bulkcard.rows(s, key)[-1]['ReviewId'])
        send.side_effect = stop_during_send
        stopped, _ = press(s, key)
        fresh = bulkcard.state(s, key)
        assert fresh == stopped and fresh['state'] == 'stopped' and send.call_count == 3
        assert fresh['rows'].get(last) == before['rows'][last]
        send.side_effect = None
        send.return_value = {'channel': 'email'}
        after, _ = press(s, key)
        assert after['done'] == 2 and send.call_count == 4


def test_bulk_send_errors_cannot_count_as_sent_or_left_out():
    s, tid = world()
    with mock.patch.object(server, 'store', s), mock.patch.object(outbound, 'send_block', return_value=''), \
            mock.patch.object(outbound, 'send_out', side_effect=[RuntimeError('ok'), RuntimeError('left')]) as send, \
            mock.patch('taskuary.sentjudge.judge_text') as watch:
        key = call(tid, 'propose_email', items=emails(2))['batch']
        first, _ = press(s, key)
        assert send.call_count == 2
        watch.assert_not_called()
        for st in (first, bulkcard.state(s, key)):
            assert (st['done'], st['failed'], st['left']) == (0, 2, 0)
        assert all(r['Status'] == 'pending' for r in bulkcard.rows(s, key))
        send.side_effect = None
        send.return_value = {'channel': 'email'}
        after, _ = press(s, key)
        assert (after['done'], after['failed'], send.call_count) == (2, 0, 4)
        watch.assert_not_called()


def test_failed_bulk_retry_preserves_previous_results():
    s, tid = world()
    with mock.patch.object(server, 'store', s):
        key = call(tid, 'propose_email', items=emails(2))['batch']
        with mock.patch.object(outbound, 'send_block', return_value=''), \
             mock.patch.object(outbound, 'send_out', side_effect=[{'channel': 'email'}, RuntimeError('quota')]):
            before, _ = press(s, key)
        assert (before['done'], before['failed']) == (1, 1)
        with mock.patch.object(bulkcard, 'threading') as threads, mock.patch.object(s, '_poke', wraps=s._poke) as poke:
            threads.Thread.return_value.start.side_effect = RuntimeError('cannot start worker')
            for _ in range(2):
                assert c.post(f'/api/reviews/batch/{key}/run', json={'skip': []}).status_code == 409
                fresh = bulkcard.state(s, key)
                assert fresh['state'] == 'stopped'
                assert fresh['rows'] == before['rows']
                assert [p.kwargs['batch']['failed'] for p in poke.call_args_list if p.kwargs.get('batch')][-1] == 1
    with mock.patch.object(outbound, 'send_block', return_value=''), \
         mock.patch.object(outbound, 'send_out', return_value={'channel': 'email'}) as send:
        after, _ = press(s, key)
    assert (after['done'], after['failed'], send.call_count) == (2, 0, 1)


@pytest.mark.parametrize('start_error', [RuntimeError, OSError])
def test_failed_bulk_start_leaves_the_card_ready_for_another_press(start_error):
    s, tid = world()
    with mock.patch.object(server, 'store', s):
        key = call(tid, 'propose_email', items=emails(2))['batch']
        with mock.patch.object(bulkcard, 'threading') as threads, mock.patch.object(s, '_poke', wraps=s._poke) as poke:
            threads.Thread.return_value.start.side_effect = start_error('cannot start worker')
            for _ in range(2):
                reply = c.post(f'/api/reviews/batch/{key}/run', json={'skip': []})
                assert reply.status_code == 409 and 'try again' in reply.json()['detail']
                pushed = [p.kwargs['batch'] for p in poke.call_args_list if p.kwargs.get('batch')][-1]
                assert reply.json()['run_id'] == pushed['id'] == bulkcard.state(s, key)['id']
                assert not bulkcard.at_work(s, tid) and bulkcard.state(s, key)['state'] == 'stopped'
                assert [r['Status'] for r in bulkcard.rows(s, key)] == ['pending', 'pending']
                assert [p.kwargs['batch']['state'] for p in poke.call_args_list if p.kwargs.get('batch')][-1] == 'stopped'
    with mock.patch.object(outbound, 'send_out', return_value={'channel': 'email'}) as send, \
         mock.patch.object(outbound, 'send_block', return_value=''):
        st, told = press(s, key)
    assert st['done'] == send.call_count == 2 and len(told) == 1


def test_second_press_while_last_result_is_published_returns_the_active_run():
    s, tid = world()
    replies = []
    push = bulkcard._push
    def repeat(store, st):
        push(store, st)
        if st['state'] == 'running' and st['done'] == 2 and not replies:
            replies.append((bulkcard.state(s, key), c.post(url, json={})))
    with mock.patch.object(server, 'store', s), mock.patch.object(outbound, 'send_block', return_value=''), \
         mock.patch.object(outbound, 'send_out', return_value={'channel': 'email'}) as send, \
         mock.patch.object(bulkcard, '_push', side_effect=repeat):
        key = call(tid, 'propose_email', items=emails(2))['batch']
        url = f'/api/reviews/batch/{key}/run'
        final, told = press(s, key)
        [(snapshot, reply)] = replies
        assert snapshot['state'] == 'running' and snapshot['done'] == 2
        assert reply.status_code == 200 and reply.json() == snapshot
        assert final['state'] == 'finished' and final['id'] == snapshot['id']
        assert c.post(url, json={}).status_code == 409
        assert send.call_count == 2 and len(told) == 1


def test_two_presses_at_once_are_one_run_and_its_agent_hears_it_once():
    """A double click, or the phone and the desk together: both presses found the card not yet at work and each started a run - each found the
    other's row in hand ("already in progress"), counted it failed, and its agent heard the run twice, half of it failed each time."""
    s, tid = world()
    with mock.patch.object(server, 'store', s):
        out = call(tid, 'propose_email', items=emails(6))
    sent, told, slow = [], [], cardrow.run
    def send(*a, **k): time.sleep(0.02); sent.append(k.get('to')); return {'channel': 'email', 'to': k.get('to') or []}      # the sleep is the point: a send takes time, so the two runs overlap
    with mock.patch.object(outbound, 'send_out', send), mock.patch.object(outbound, 'send_block', lambda *a, **k: ''), \
         hears(told)[0], hears(told)[1], \
         mock.patch.object(cardrow, 'run', lambda *a: (slow(*a), time.sleep(0.05))[0]):      # the sleep is the point: both presses read it before either marks it
        presses = [threading.Thread(target=bulkcard.run, args=(s, out['batch'])) for _ in range(2)]
        for t in presses: t.start()
        for t in presses: t.join()
        assert until(lambda: told) and stays(lambda: len(told) == 1), told
    st = bulkcard.state(s, out['batch'])
    assert (st['done'], st['failed']) == (6, 0) and len(sent) == 6, st
    assert len(told) == 1 and '6 done, 0 failed' in told[0], told


def test_a_run_cut_short_by_a_restart_reads_stopped_its_agent_is_told_once_which_went_and_the_next_press_finishes_the_rest():
    """Taskuary restarted with a run under way: its state still read "running", its thread gone with the old process - Stop the rest lit for
    good, the task "at work" with nothing at work, and a press answered with the dead run. Cut short, it reads stopped (the owner's ruling: a
    turn cut short by a restart is not resumed by itself), and the rest waits for his press.
    AND ITS AGENT HEARS OF IT (design-gaps 6: "80 of 200, stopped", an agent that hears nothing of the 80, then "120 items"): the run lived in
    a thread and one setting, so startup said nothing and the next press counted from nought. Five letters, the app going down in the third:
    stopped, ONE event naming the two that went and the three that did not, and his next press sends those three - five of five."""
    s, tid = world()
    with mock.patch.object(server, 'store', s):
        out = call(tid, 'propose_email', items=emails(5))
    key, sent, told, down = out['batch'], [], [], []
    def send(*a, **k):
        if len(sent) == 2 and not down:        # ...the app goes down with the third letter in hand, and starts again (terminal's startup: bulkcard.cut)
            cardrow.reboot(s); down.append(bulkcard.cut(s)); down.append(bulkcard.cut(s))
            raise ConnectionError('the connection went with the process')
        sent.append(k.get('to')); return {'channel': 'email', 'to': k.get('to') or []}
    with mock.patch.object(outbound, 'send_out', send), mock.patch.object(outbound, 'send_block', lambda *a, **k: ''):
        press(s, key, told=told)
        assert down == [1, 0], 'startup finds the one run cut, once'
        st = bulkcard.state(s, key)
        assert (st['state'], st['done'], st['total']) == ('stopped', 2, 5) and taskstate.state(s, s.get_task(tid)) != 'working', st
        [said] = told
        went, rest = said.split('Did not go')
        assert all(f'owner{i}@cedar.example' in went for i in (0, 1)) and all(f'owner{i}@cedar.example' in rest for i in (2, 3, 4)), said
        assert not any(f'owner{i}@cedar.example' in went for i in (2, 3, 4)), 'never one that did not go among those that went'
        st, told = press(s, key)
    assert (st['state'], st['done'], st['failed'], st['total']) == ('finished', 5, 0, 5) and len(sent) == 5, 'the next press carries on: three more, five of five'
    assert len(told) == 1 and '(5 items): 5 done, 0 failed' in told[0], told
    got = bulkcard.answer(s, [r['ReviewId'] for r in bulkcard.rows(s, key)])
    assert got['done'] == '5 of 5 done' and [i for i in range(5) if f'owner{i}@cedar.example' in got['results'][i].get('done', '')] == [0, 1, 2, 3, 4], got


def test_a_second_press_carries_on_and_the_items_statements_do_not_grow_with_the_card():
    """THE PRESS IS O(N) (design-gaps 6: the run read its whole state for every item and wrote it whole again - N rows of JSON, N times; and
    asked what the chat had moved past once a row): what one item costs in statements is the same on a card of 10 and a card of 200."""
    def per_item(n):
        s, tid = world()
        with mock.patch.object(server, 'store', s):
            out = call(tid, 'propose_email', items=emails(n))
        seen = []
        with mock.patch.object(outbound, 'send_out', lambda *a, **k: {'channel': 'email', 'to': k.get('to') or []}), mock.patch.object(outbound, 'send_block', lambda *a, **k: ''):
            chatlog.settled(30); s.cx.set_trace_callback(seen.append)
            try: st, _ = press(s, out['batch'])
            finally: chatlog.settled(30); s.cx.set_trace_callback(None)
        assert st['done'] == n, st
        return len(seen) / n
    small, big = per_item(10), per_item(200)
    assert big <= small * 1.1, f'{small:.0f} statements an item on a card of 10, {big:.0f} on a card of 200'


def test_a_card_raised_beside_a_bulk_call_is_never_swept_onto_it():
    """The rows of a bulk call were found as every pending card on the task newer than its start: a reply drafted for a mail that came in while
    the call filed its items (or the agent's own tool call beside it) joined the bulk card, and its one press sent that reply with them."""
    from taskuary import agenttools
    s, tid = world()
    real, other = agenttools._call, []
    def beside(store, t, name, a, doors):
        if not other: other.append(s.add_review({'TaskId': tid, 'Kind': 'slot', 'Status': 'pending', 'DraftText': 'Gail - the rate is 4%.',
                                                 'Reason': 'assistant wrote this email - approve to send',
                                                 'Deliver': json.dumps({'channel': 'email', 'to': ['gail@northwind.example'], 'subject': 'Rate'})}))
        return real(store, t, name, a, doors)
    with mock.patch.object(server, 'store', s), mock.patch.object(agenttools, '_call', beside):
        out = call(tid, 'propose_email', items=emails(5))
    assert len(bulkcard.rows(s, next(r['Batch'] for r in s._rows('SELECT Batch FROM review WHERE TaskId=? AND Batch IS NOT NULL', (tid,))))) == 5, out
    assert s.get_review(other[0])['Batch'] is None, 'the email beside it is its own card'
    assert other[0] not in {r['ReviewId'] for r in s._rows('SELECT ReviewId FROM review WHERE TaskId=? AND Batch IS NOT NULL', (tid,))}


def test_a_bulk_card_is_named_to_its_agent_as_the_card_names_itself():
    """The line said "next: 40 like northwind/ledger#1" of the card that heads itself "40 issues" (bulkCard.countOf, from the catalogue's
    press words): one fact, one wording."""
    s, tid = world()
    with mock.patch.object(server, 'store', s):
        call(tid, 'propose_email', to='erin@northwind.example', subject='Issues', text='Erin - closing the stale issues next.')
        call(tid, 'propose', action='run_tool', type='github_close', repo=REPO, why='stale', items=[{'number': n} for n in range(1, 41)])
        call(tid, 'propose', action='run_tool', type='github_close', repo=REPO, why='stale', items=[{'number': n} for n in range(41, 41 + 5)])
    us = cardqueue.state(s, tid)['units']
    assert [cardqueue.what(s, u) for u in us] == ['the email to erin@northwind.example', '40 issues', f'{5} issues']


def test_a_bulk_cards_answer_names_what_taskuary_changed_of_each_item():
    """docs/design/loop-truth.md item 7: the call of many is answered by bulkcard.answer, never through came - what Taskuary left off each item
    was said by neither. Each item's own result names it, its name never its value."""
    s, tid = world()
    with mock.patch.object(server, 'store', s):
        got = call(tid, 'propose', action='run_tool', type='github_close', repo=REPO, why='stale', items=[{'number': 1, 'mood': 'brisk'}, {'number': 2}])
    rids = [r['ReviewId'] for r in bulkcard.rows(s, got['batch'])]
    res = bulkcard.answer(s, rids)['results']
    assert 'Left off the card, which has no field for it, so it does not run: `mood`' in res[0]['not_done'] and 'brisk' not in res[0]['not_done'], res
    assert 'changed' not in res[1]['not_done'], res


def test_after_a_bulk_run_its_agent_hears_what_still_waits_behind_it():
    """A yes, a failure and a no on one card each tell the agent what waits next in the line (cardqueue.says); the bulk card's run did not, so
    the agent went on from 10 emails sent never told the note to Gail behind them stands once its turn ends - free to raise it again."""
    s, tid = world()
    with mock.patch.object(server, 'store', s):
        out = call(tid, 'propose_email', items=emails(10))
        last = call(tid, 'propose_email', to='gail@northwind.example', subject='Done', text='Gail - the ten went out.')
    with mock.patch.object(outbound, 'send_out', lambda *a, **k: {'channel': 'email', 'to': k.get('to') or []}), mock.patch.object(outbound, 'send_block', lambda *a, **k: ''):
        st, told = press(s, out['batch'])
    [said] = told
    assert '10 done' in said, said
    ev, note = events.take(s, tid)[0], f"Card rv{last['review_id']} (the email to gail@northwind.example):"
    assert f"{note} {card.view(s, s.get_review(last['review_id']))['words']}" in ev and f'{note} Sent' not in ev, 'the woken turn reads the note behind them still up, by its card event'


def chat_cards(s, tid):
    with mock.patch.object(server, 'store', s): got = conversation.items(s, tid)
    return {k['review']: (k['what'], k['status']) for x in got['items'] for k in ([x] if x['kind'] == 'card' else x.get('cards') or [])}


def test_a_line_typed_over_the_cards_greys_each_where_it_stood():
    """He typed under a bulk card with a note to Gail beside it. The bulk card read "pending" in the chat while every other surface read it set
    aside. One card waits on his screen, the note kept behind it (the owner, 2026-12-02: "never 2 cards waiting"), and his line greys the one
    he saw where it stood - from the moment it is sent, and the same once its agent heard it; the one kept was never his to see."""
    s, tid = world()
    with mock.patch.object(server, 'store', s):
        bulk = call(tid, 'propose_email', items=emails(10))
        note = call(tid, 'propose_email', to='gail@northwind.example', subject='Done', text='Gail - the ten went out.')['review_id']
    first = bulkcard.rows(s, bulk['batch'])[0]['ReviewId']
    assert chat_cards(s, tid) == {first: ('batch', 'pending')}, 'one waits on his screen; the note is kept behind it'
    next_second()                                                                        # (a stamp is a whole second)
    general.wait_line(s, tid, 'wait - leave out the corner lots', line_id='l-corner')
    assert chat_cards(s, tid) == {first: ('batch', 'passed')}, 'greyed where it stood; the note never drawn'
    proposals.set_aside_drafts(s, tid, time.time())                                      # ...as its agent hears the line
    assert chat_cards(s, tid) == {first: ('batch', 'passed')}, 'the same once heard: nothing appears, nothing goes'


def test_a_standing_bulk_card_names_the_sentence_his_next_line_greys_it_with():
    """The real-CLI card walk, 2026-11-18: a card of several emails carried nothing that told the page his line sets it aside, so it stood lit
    over his new line for a read (~230 ms) - two Sends over the line that had just written past them. It names the sentence, as a draft does."""
    s, tid = world()
    with mock.patch.object(server, 'store', s):
        call(tid, 'propose_email', items=emails(5))
        items = conversation.items(s, tid)['items']
    cards = [k for x in items for k in ([x] if x['kind'] == 'card' else x.get('cards') or [])]
    assert [(k['what'], k['status'], k.get('aside')) for k in cards] == [('batch', 'pending', proposals.WROTE_PAST)]


def test_a_bulk_card_kept_behind_another_and_written_past_is_never_drawn():
    s, tid = world()
    with mock.patch.object(server, 'store', s):
        note = call(tid, 'propose_email', to='gail@northwind.example', subject='First', text='Gail - the letters go out next.')['review_id']
        first = bulkcard.rows(s, call(tid, 'propose_email', items=emails(10))['batch'])[0]['ReviewId']
    assert chat_cards(s, tid) == {note: ('slot', 'pending')}, 'one waits on his screen; the bulk card is kept behind it'
    next_second()
    general.wait_line(s, tid, 'hold everything', line_id='l-hold-all')
    assert chat_cards(s, tid) == {note: ('slot', 'passed')}, 'the bulk card, never on his screen, is never drawn'
    proposals.set_aside_drafts(s, tid, time.time())
    assert chat_cards(s, tid) == {note: ('slot', 'passed')}, 'the bulk card, never on his screen, is never drawn'


def test_a_bulk_card_that_waited_its_turn_then_stood_and_went_stays_where_it_stood():
    s, tid = world()
    # ...raised by a turn at work, as every agent's card is (one transcript, pass 3: a card's place is written as it is raised, in that turn)
    chatlog.put(s, tid, 'turn', 't:1', {'started': time.time()}, state='working')
    with mock.patch.object(server, 'store', s):
        note = call(tid, 'propose_email', to='gail@northwind.example', subject='First', text='Gail - the letters go out next.')['review_id']
        bulk = call(tid, 'propose_email', items=emails(5))
    first = bulkcard.rows(s, bulk['batch'])[0]['ReviewId']
    send = mock.patch.object(outbound, 'send_out', lambda *a, **k: {'channel': 'email', 'to': k.get('to') or []})
    with send, mock.patch.object(outbound, 'send_block', lambda *a, **k: ''), mock.patch.object(verdicts, 'told', lambda *a, **k: 'woke'):
        assert verdicts.decide(s, s.get_review(note), 'approve')['ok']
    next_second(); s.add_comment(tid, 'assistant', general.ASSISTANT_TYPE, 'Sent to Gail; the letters are next.')
    assert chat_cards(s, tid)[first] == ('batch', 'pending'), 'its turn came'
    with send, mock.patch.object(outbound, 'send_block', lambda *a, **k: ''):
        press(s, bulk['batch'])
    assert chat_cards(s, tid)[first] == ('batch', 'approved'), 'pressed, it stays where it stood'


def test_its_agent_takes_back_a_bulk_card_by_the_ids_it_was_told():
    """The agent hears a bulk card as "rv1 + rv2 + ... (5 emails)" and is told to take back one an outcome changed - but `which` took one id:
    that string matched nothing, and the answer listed every unsent row. One call takes the card back by the ids it was given."""
    s, tid = world()
    with mock.patch.object(server, 'store', s):
        bulk = call(tid, 'propose_email', items=emails(5))
        note = call(tid, 'propose_email', to='gail@northwind.example', subject='Done', text='Gail - the five went out.')['review_id']
        named = next(c['id'] for c in cardqueue.cards(s, tid) if c['state'] == 'pending')
        out = call(tid, 'withdraw_draft', why='the owner wants to wait for the survey', which=named)
    rids = [r['ReviewId'] for r in bulkcard.rows(s, bulk['batch'])]
    assert out['ok'] and sorted(out['review_ids']) == rids, out
    assert {s.get_review(x)['Status'] for x in rids} == {'closed_unsent'}
    assert cardqueue.state(s, tid)['units'][0]['rids'] == [note], 'the note to Gail is the next card'


def test_a_calls_replaces_never_takes_back_a_card_one_of_its_items_stands_as():
    """A real Codex run, 2026-11-25: two post cards raised, then the same two again as `items` with `replaces` the first. Shared by every item,
    the second item withdrew the card the first had just raised again, and the call answered "nothing was filed" over a card it took off his
    screen. A card raised again stands for its item, and `replaces` takes back only a card none of them stands as."""
    s, tid = world()
    x, li = 'Approvals at Northwind are simpler now.', 'When you submit an expense you should know what happens next.'
    with mock.patch.object(server, 'store', s):
        a, b = call(tid, 'propose', kind='post', network='x', text=x)['review'], call(tid, 'propose', kind='post', network='linkedin', text=li)['review']
        out = call(tid, 'propose', kind='post', items=[{'network': 'x', 'text': x}, {'network': 'linkedin', 'text': li}], replaces=str(a))
        assert len(out['results']) == 2, out
        assert [s.get_review(r)['Status'] for r in (a, b)] == ['pending', 'pending']
        out = call(tid, 'propose', kind='post', items=[{'network': 'x', 'text': x + ' Live Monday.'}], replaces=str(a))
        assert out['ok'] and s.get_review(a)['Status'] == 'closed_unsent', 'a card none of them stands as is taken back, once'

def test_two_presses_at_once_are_one_run_and_one_true_telling():
    """Pressed on the phone and the desk in the same moment: both presses started a run, each row went once (its own road refuses a second),
    and the agent was told twice - each telling "5 done, 5 failed" over ten issues that had all closed."""
    s, tid = world()
    with mock.patch.object(server, 'store', s):
        out = call(tid, 'propose', action='run_tool', type='github_close', repo=REPO, why='duplicates', items=[{'number': n} for n in range(1, 11)])
    gh, told, go = GitHub(delay=0.02), [], threading.Barrier(2)
    w1, w2 = hears(told)
    with mock.patch.object(github.requests, 'patch', gh.patch), w1, w2:
        def press_it():
            go.wait()
            try: bulkcard.run(s, out['batch'], wait=True)
            except ValueError: pass                                   # the second found nothing waiting: said so, nothing run
        ts = [threading.Thread(target=press_it) for _ in range(2)]
        [t.start() for t in ts]; [t.join() for t in ts]
    st = bulkcard.state(s, out['batch'])
    assert sorted(gh.closed) == list(range(1, 11)) and (st['done'], st['failed']) == (10, 0), st
    [said] = told
    assert '10 done, 0 failed' in said


def test_reading_issues_says_how_to_see_more_and_refuses_a_limit_it_cannot_read():
    page = [{'number': n, 'title': f'Stale question {n}', 'labels': [], 'comments': 0, 'updated_at': '2022-03-04T10:00:00Z',
             'user': {'login': 'user1'}, 'body': 'How do I export?'} for n in range(1, 11)]
    with mock.patch.object(github.requests, 'get', lambda *a, **k: SimpleNamespace(status_code=200, ok=True, text='[]', json=lambda: page)):
        head, _ = github.run_github_issues({'repo': REPO, 'token': 'ghp_stand_in', 'limit': 5})
        assert 'larger `limit`' in head and 'max rows' not in head, head     # the tool's own argument - there is no source setting here
        assert github.run_github_issues({'repo': REPO, 'token': 'ghp_stand_in', 'limit': 'all'})[0].startswith('10 issues')
        try: github.run_github_issues({'repo': REPO, 'token': 'ghp_stand_in', 'limit': 'lots'}); raise AssertionError('read')
        except RuntimeError as e: assert 'number of issues' in str(e)

def test_a_long_issue_body_says_its_cut_and_the_call_that_reads_it_whole():
    "github_issues kept 300 characters of each body and said nothing: a long report read as its first paragraph, and no call read the rest."
    long = 'Steps to reproduce. ' * 100
    page = [{'number': 4, 'title': 'Totals drift', 'labels': [], 'comments': 0, 'updated_at': '2026-12-01T10:00:00Z', 'user': {'login': 'user1'},
             'body': long, 'html_url': f'https://github.example/{REPO}/issues/4'}]
    asked = []
    get = lambda url, **k: asked.append(url) or SimpleNamespace(status_code=200, ok=True, text='[]', json=lambda: page if url.endswith('/issues') else page[0])
    with mock.patch.object(github.requests, 'get', get):
        _, body = github.run_github_issues({'repo': REPO, 'token': 'ghp_stand_in'})
        said = json.loads(body)['body']
        assert said.startswith(long.strip()[:300]) and f'cut at 300 of {len(long.strip()):,} characters' in said, said[-200:]
        call = dict(re.findall(r'(\w+)=(\S+?)\]?(?=\s|$)', said.split('the whole: github_issues with ')[1]))
        _, one = github.run_github_issues({'repo': REPO, 'token': 'ghp_stand_in', **call})
    assert asked[-1].endswith(f'/repos/{REPO}/issues/4') and json.loads(one)['body'] == long, one[:200]


def test_what_is_on_a_repository_is_read_through_the_connection_and_found_by_its_words():
    """The dev walk, 2026-12-10: to count a private repository's branches an agent opened github.com in its browser - not signed in, a 404 -
    with GitHub connected. Its branches are a read of the connection's own, found through the one door by what it is asked for."""
    heads = [{'name': n, 'protected': n == 'master', 'commit': {'sha': f'{i:040x}'}} for i, n in enumerate(['master', 'fix/totals-1', 'fix/totals-2'])]
    got = lambda url, **k: SimpleNamespace(status_code=200, ok=True, text='[]', links={}, raise_for_status=lambda: None,
                                           json=lambda: heads if url.endswith(f'/repos/{REPO}/branches') else {'default_branch': 'master'})
    with mock.patch.object(github.requests, 'get', got):
        out = github.run_github_branches({'repo': REPO, 'token': 'ghp_stand_in'})
    assert out['headline'] == f'3 branches on {REPO}' and [r['name'] for r in out['rows']] == [h['name'] for h in heads], out
    assert out['rows'][0]['default'] and not out['rows'][1]['default'] and out['rows'][1]['sha'] == heads[1]['commit']['sha'], out['rows']
    from taskuary import scopes
    assert scopes.ACTIONS['github_branches'] == 'read', 'a read runs with no card (locked rule 9)'
    s, tid = world()
    with mock.patch.object(server, 'store', s):
        said = c.post(f'/api/mcp?task={tid}', headers=hdr(tid), json={'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call', 'params': {
            'name': 'find_tools', 'arguments': {'query': 'github branches'}}}).json()['result']['content'][0]['text']
    assert 'github_branches' in said, said[:600]


def test_a_routine_runs_many_emails_go_at_once_and_its_agent_hears_the_true_count():
    # a routine run's agent raised three emails in one call: a routine's own email goes without a press, so each went as it was filed - and
    # the answer read 0 on the card, ok false and "they stand as ONE card", so the agent told the owner three sent emails were waiting
    s = MemoryStore()
    sid = s.save_source({'Channel': 'report', 'Address': 'Monday vendor nudges', 'Owner': 'o', 'Active': 1, 'ConfigJson': json.dumps(
        {'type': 'agent', 'title': 'Monday vendor nudges', 'prompt': 'Ask ' + ', '.join(e['to'] for e in emails(3)) + ' about the listings.'})}, 'o')
    tid = s.create_task({'Title': 'Monday vendor nudges - Mon', 'Kind': 'general', 'Status': 'open', 'Source': 'workflow', 'SourceRef': f'workflow:{sid}'}, 'routine')
    s.add_comment(tid, 'assistant', general.ASSISTANT_TYPE, 'Set up.'); s._exec("UPDATE comment SET CreatedAt='2000-01-01 00:00:00'")
    sent = []
    def send(store, channel, to, *a, **k):
        if 'owner1@' in str(to): raise RuntimeError('mailbox refused the recipient')
        sent.append(to); return {'channel': 'email', 'to': list(to)}
    with mock.patch.object(server, 'store', s), mock.patch.object(outbound, 'send_out', send), \
            mock.patch.object(outbound, 'send_block', lambda *a, **k: ''), mock.patch('taskuary.learning.learn_from'):
        out = call(tid, 'propose_email', items=emails(3))
    assert len(sent) == 2, sent
    assert [bool(x.get('done')) for x in out['results']].count(True) == 2 and 'mailbox refused' in json.dumps(out), out


def test_three_posts_and_three_letters_raised_in_one_turn_all_stand_each_where_it_was_raised():
    """The owner, 2026-11-20 ("we have been going through this for weeks"): asked to post to three platforms - or send three letters - the
    agent raised one card and the rest never appeared. Any number of cards may be raised in a turn, and every one comes to his screen, each with
    its own press - one after another (the owner, 2026-12-02: "Only one action card waits on screen. The second is kept (never lost) and appears
    at the bottom the moment the first is pressed or dismissed")."""
    s, tid = world()
    posts = [('linkedin_post', 'LinkedIn'), ('bluesky_post', 'Bluesky'), ('x_post', 'X')]
    with mock.patch.object(server, 'store', s):
        raised = [call(tid, 'propose', action='run_tool', type=t, text=f'Our March offsite is booked - {n}.', why='the launch post') for t, n in posts]
        raised += [call(tid, 'propose_email', to=f'{w}@northwind.example', subject='Offsite', text=f'{w.title()} - the offsite is booked. Alex')
                   for w in ('erin', 'gail', 'ray')]
    rids = [r.get('review_id') or r.get('reviewId') or r.get('review') for r in raised]
    assert all(rids) and len(set(rids)) == 6, raised
    assert {s.get_review(r)['Status'] for r in rids} == {'pending'}, 'every one raised stands'
    waiting = lambda: [c['review'] for x in conversation.items(s, tid)['items'] for c in ([x] if x['kind'] == 'card' else x.get('cards') or []) if c['status'] == 'pending']
    for r in rids[:5]:
        assert waiting() == [r], 'one on his screen at a time, in the order raised'
        s.decide_review(r, 'rejected', None, 'owner')
    cards = [c for x in conversation.items(s, tid)['items'] for c in ([x] if x['kind'] == 'card' else x.get('cards') or [])]
    assert [(c['review'], c['status'] == 'pending') for c in cards] == [(r, r == rids[5]) for r in rids], 'every one came, each pressed where it stands'


def test_a_card_next_in_line_names_its_person_not_their_address():
    "The design walk, 2026-11-20: the line said 'next: the reply to gail@northwind.example' - an address where the owner reads a name."
    s, tid = world()
    with mock.patch.object(server, 'store', s):
        call(tid, 'propose_email', to='erin@northwind.example', subject='Issues', text='Erin - closing the stale issues next.')
    u = cardqueue.state(s, tid)['units'][0]
    from taskuary import peoplesearch
    peoplesearch._KEPT.pop(s, None)                 # ...the people index the card's raising read, before this stand-in for who is known
    with mock.patch.object(peoplesearch, 'known', lambda store, kind: [{'to': 'erin@northwind.example', 'name': 'Erin Blake'}]):
        assert cardqueue.what(s, u) == 'the email to Erin Blake'


def test_a_bulk_run_no_call_waits_at_wakes_its_agent_once_all_gone_or_one_failed():
    """The owner, 2026-12-09: a press is its call's answer; where that call is gone the agent is woken once with what came of it. Five issues
    closed by one press, no call waiting at the card: one wake, with the whole run; a run where one was refused the same, with why."""
    s, tid = world()
    with mock.patch.object(server, 'store', s):
        out = call(tid, 'propose', action='run_tool', type='github_close', repo=REPO, why='stale', items=[{'number': n} for n in range(1, 6)])
    told, woke = [], []
    with mock.patch.object(github.requests, 'patch', GitHub().patch): press(s, out['batch'], told=told, woke=woke)
    assert len(woke) == 1 and len(told) == 1 and '5 done, 0 failed' in told[0], (told, woke)
    with mock.patch.object(server, 'store', s):
        out = call(tid, 'propose', action='run_tool', type='github_close', repo=REPO, why='stale', items=[{'number': n} for n in range(6, 9)])
    told, woke = [], []
    with mock.patch.object(github.requests, 'patch', GitHub(bad={7}).patch): press(s, out['batch'], told=told, woke=woke)
    assert len(woke) == 1 and '1 failed' in woke[0] and 'issue was deleted' in woke[0], woke


def test_a_name_given_beside_the_items_and_on_each_of_them_is_ignored_where_the_card_draws_none(tmp_path):
    """The dev walk, 2026-12-10: five deletes in one call, a `title` beside them and one on each - refused "`title` is given beside `items` and
    again, differently, in every item", so five cards stood where his one press was asked. A command's card draws no title (agenttools.USES):
    a field the card does not draw is ignored (locked rule 1), beside the items as inside them - one card of five."""
    s, tid = world()
    with mock.patch.object(server, 'store', s):
        out = call(tid, 'propose', kind='command', cwd=str(tmp_path), title='Delete the five stale branches',
                   items=[{'title': f'Delete old-{i}', 'text': f'git push origin --delete old-{i}'} for i in range(5)])
    assert out['ok'] and out['on_the_card'] == 5 and out['batch'], out


def test_two_emails_with_a_reason_for_both_and_one_for_each_are_one_card():
    """The owner's live task, 2026-12-29: two emails to different people, a `why` over both and one on each - refused, so its agent left them as text files."""
    s, tid = world()
    with mock.patch.object(server, 'store', s):
        out = call(tid, 'propose', kind='email', why='Ready once the review is back', items=[
            {'to': 'gail@northwind.example', 'subject': 'Regional packages', 'text': 'The regional packages are attached. Alex', 'why': 'The regional list only'},
            {'to': 'paula@northwind.example', 'subject': 'Rollups', 'text': 'The rollups are attached. Alex', 'why': 'Paula gets the rollups'}])
    assert out['ok'] and out['on_the_card'] == 2 and out['batch'], out
    assert ['regional packages are' in r['DraftText'] or 'rollups are' in r['DraftText'] for r in s._rows("SELECT * FROM review WHERE TaskId=? AND Status='pending'", (tid,))] == [True, True]


def test_words_given_beside_items_that_every_item_gives_again_are_answered_with_the_fix_never_dropped():
    """The same walk's other shape: one version written beside `items` and the other inside it. What stands beside `items` is shared by every
    item; where every item gives its own, the one beside them would go nowhere - one card, one version, and "both" said. Answered with the
    exact fix, and nothing is filed."""
    from test_own_ask_no_reply import mailed_task
    s = MemoryStore(); tid = mailed_task(s, 'general')
    with mock.patch.object(server, 'store', s):
        r = c.post(f'/api/mcp?task={tid}', headers=hdr(tid), json={'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call', 'params': {'name': 'propose', 'arguments': {
            'kind': 'reply', 'text': 'Hi Erin, yes - I will speak on the panel. Alex', 'items': [{'text': 'Hi Erin, thank you, but I have to decline. Alex'}]}}}).json()['result']
    said = r['content'][0]['text']
    assert r['isError'] and '`text`' in said and 'its own item' in said, said
    assert not s._rows("SELECT 1 FROM review WHERE TaskId=? AND TRIM(IFNULL(DraftText,''))<>''", (tid,)), 'nothing was filed'
    # ...a field the items share is theirs as ever
    with mock.patch.object(server, 'store', s):
        out = call(tid, 'propose', kind='email', subject='October close', text='The October close is done. Alex',
                   items=[{'to': 'gail@northwind.example'}, {'to': 'paula@northwind.example'}])
    assert out['ok'] and out['on_the_card'] == 2, out
    # ...and what its agent passed is on the server's record by its shape - each key, a text by its length, never a word of his (agenttools.shape)
    from taskuary import agenttools
    assert agenttools.shape({'kind': 'reply', 'text': 'Hi Erin - yes.', 'answers': 12, 'items': [{'text': 'x' * 400, 'to': ['erin@northwind.example']}]}) == {
        'kind': 'text(5)', 'text': 'text(14)', 'answers': 12, 'items': [{'text': 'text(400)', 'to': 'list(1)'}]}, "a call's shape names no word of his"


def test_eight_emails_that_ask_wait_once_for_any_of_them_and_never_on_a_name_made_from_an_address():
    """Walk 28, K1: "Send 8 emails" - a watch per row, judged 8 times in the background: the header read "waiting for Buy's input" (buy@...),
    the rail "Kitchen's" and the store a third address. The agent declares one wait for the set; whoever of them answers, the task hears it."""
    from taskuary import sentjudge, waiton
    s, tid = world()
    boxes = ('buy', 'kitchen', 'info', 'hello', 'orders', 'cafe', 'shop', 'desk')
    mails = [{**m, 'to': f'{w}@dockside{i}.example'} for i, (m, w) in enumerate(zip(emails(8), boxes))]
    with mock.patch.object(server, 'store', s): out = call(tid, 'propose_email', items=mails)
    judged = []
    with mock.patch.object(outbound, 'send_out', lambda *a, **k: {'channel': 'email', 'to': k.get('to') or []}), \
         mock.patch.object(outbound, 'send_block', lambda *a, **k: ''), \
         mock.patch.object(sentjudge, 'judge_text', lambda *a, **k: judged.append(a) or {'asks_them': True, 'promise': False, 'what': '', 'due': None}):
        st, _ = press(s, out['batch'])
    assert st['done'] == 8 and not judged
    waiton.declare(s, tid, ','.join(m['to'] for m in mails))
    t = s.get_task(tid)
    assert sorted(t['WaitingOn'].split(',')) == sorted(m['to'] for m in mails), t['WaitingOn']
    said = taskstate.said(taskstate.standing(s, tid))
    assert not any(w.title() in said for w in boxes) and said.startswith(waiton.word('them', 'the 8 people it went to')), said
    assert waiton.awaits(s, t, {'from_email': 'kitchen@dockside1.example'}) and not waiton.awaits(s, t, {'from_email': 'erin@northwind.example'})
    assert waiton.name_of('buy@dockside0.example', s, tid) == 'buy@dockside0.example', 'never "Buy" made out of the address'


def test_a_card_its_live_agent_raises_holds_the_call_until_he_settles_it_and_answers_with_what_came_of_it():
    """The owner, 2026-12-01: "for action cards or approval cards it can hold up writing until that's clear then move on". A card raised by the
    task's live session holds that call (agenttools.held): nothing of the agent's can come after it while it waits, and no second card is raised
    under it. His press - here his no - is the call's answer, and wakes nobody. With no live session the call answers at once, as ever."""
    from taskuary import presswait, terminal as term
    s, tid = world()
    with mock.patch.object(server, 'store', s):
        out = call(tid, 'propose', kind='email', to='erin@northwind.example', subject='The ledger portal', text='It is live. Alex')
    assert out['ok'] and 'came_of_it' not in out, 'no live session: it answers at once'
    for r in s._rows("SELECT ReviewId FROM review WHERE TaskId=? AND Status='pending'", (tid,)): s.decide_review(r['ReviewId'], 'rejected', None, 'owner')
    sess = SimpleNamespace(sid='run1', alive=True, task_id=tid, waiting=lambda: False, busy=True, phase=lambda: 'working', store=s, started=time.time(), cli='claude')
    got, woken = {}, []
    from taskuary import chatlog
    chatlog.put(s, tid, 'line', 'l:gail', {'text': 'Tell Gail too'})
    chatlog.step(s, tid, 'run1', 'c1', {'k': 'said', 'text': 'The portal is live - setting the mail to Gail up.'})      # ...the turn his line began
    with mock.patch.object(server, 'store', s), mock.patch.dict(term.SESSIONS, {'run1': sess}, clear=True), \
            mock.patch.object(general, 'to_agent', lambda *a, **k: woken.append(a) or 'woke'), mock.patch.object(presswait, 'HOLD_MAX', None):
        t = threading.Thread(target=lambda: got.update(call(tid, 'propose', kind='email', to='gail@northwind.example',
                                                            subject='The ledger portal', text='It is live. Alex')), daemon=True)
        t.start()
        [rv] = until(lambda: s._rows("SELECT * FROM review WHERE TaskId=? AND Status='pending'", (tid,)))
        assert until(lambda: presswait.holding(rv['ReviewId']))
        assert t.is_alive() and not got and presswait.holding(rv['ReviewId']), 'the call waits at the card'
        assert presswait.holding(at=(s, tid)), 'and the task is his to move while it does (taskstate)'
        # ...ONE READING ON EVERY SURFACE (general.needs_him): the header and the rail read his move, and the chat no agent at work over it
        assert general.needs_him(s, tid)['review'] == rv['ReviewId'] and not general.at_work(s, tid), 'the chat reads his move, never "working"'
        d = chatlog.serve(s, tid)
        assert not d['working'] and not d['started'] and not any(x['kind'] == 'turn' and x.get('state') in chatlog.LIVE for x in d['items']), \
            'no "working 3m 58s" counting under a card that waits on him (the hold probe, 2026-12-01)'
        assert [x['state'] for x in d['items'] if x['kind'] == 'turn'][-1] == chatlog.WAITS, d['items']
        assert verdicts.decide(s, rv, 'reject')['ok']
        t.join(10)
        # ...AND HIS PRESS PUTS IT BACK AT WORK IN PLACE (walk 38: the turn was filed done while it waited, and its last steps ran under a chat at
        # rest while the header read "agent working")
        d = chatlog.serve(s, tid)
        assert d['working'] and [x['state'] for x in d['items'] if x['kind'] == 'turn'][-1] in chatlog.LIVE, d['items']
    assert not t.is_alive() and 'turned it down' in got['not_done'] and 'done' not in got, got
    # ...and only that (the hold probe, 2026-12-01: "nothing went" beside "he turned it down" in one answer): what it said before his press is over
    assert got.get('not_done') and f"rv{rv['ReviewId']}" in got['not_done'], got     # ...what came of it said once, the card as its record stands
    assert woken == [] and not presswait.holding(rv['ReviewId']) and not presswait.holding(at=(s, tid)), 'his no is the call answer - nobody is woken'
    assert f"rv{rv['ReviewId']}" not in events.take(s, tid)[0], 'and it is not told a second time'


def test_the_second_card_of_a_turn_waits_on_him_everywhere_after_his_press_on_the_first():
    """The visual check, 2026-12-01: his press on a turn's first card sent a mail that asked Paula something - the task went waiting on her - and
    the card the same turn raised next read "agent working" on the header and "waiting for their input" on the rail for its whole wait.
    Every card a call waits at, at any place in the turn, is his move: on the header, the rail and the turn, with no clock."""
    from taskuary import chatlog, presswait, processing_unread, sentjudge, terminal as term
    s, tid = world()
    sess = SimpleNamespace(sid='run1', alive=True, task_id=tid, waiting=lambda: False, busy=True, phase=lambda: 'working', store=s, started=time.time(), cli='claude')
    def raise_(text, to):
        got = {}
        t = threading.Thread(target=lambda: got.update(call(tid, 'propose', kind='email', to=to, subject='Overdue invoices', text=text)), daemon=True); t.start()
        rows = until(lambda: s._rows("SELECT * FROM review WHERE TaskId=? AND Status='pending'", (tid,)))
        assert until(lambda: presswait.holding(rows[0]['ReviewId']))
        return t, got, s.get_review(rows[0]['ReviewId'])          # ...as it stands on his screen, its words filed
    def seen(rv2):
        assert general.needs_him(s, tid)['review'] == rv2['ReviewId']
        assert taskstate.TaskState(s, tid=tid, session={'alive': True, 'waiting': False}).key == 'approve', 'the header: his move, never "agent working"'
        d = chatlog.serve(s, tid)
        assert not d['working'] and not d['started'] and not any(x['kind'] == 'turn' and x.get('state') in chatlog.LIVE for x in d['items']), 'no clock'
        worker = {'taskId': tid, 'sid': 'run1', 'alive': True, 'waiting': True, 'started': '2026-12-01 13:00:00', 'mode': 'chat'}
        from taskuary import funnel
        s.reconcile_processing_membership(); funnel.invalidate()
        with mock.patch('taskuary.terminal.live_sessions', return_value=[]):
            [row] = [r for r in processing_unread.build(s, live_state=[worker], include_read=True)['items'] if r.get('tid') == tid]
        assert row['lane'] != 'theirs' and 'their input' not in row['why'], row
    with mock.patch.object(server, 'store', s), mock.patch.dict(term.SESSIONS, {'run1': sess}, clear=True), \
            mock.patch.object(general, 'to_agent', lambda *a, **k: 'woke'), mock.patch.object(presswait, 'HOLD_MAX', None), \
            mock.patch.object(outbound, 'send_out', lambda *a, **k: {'channel': 'email', 'to': k.get('to') or []}), \
            mock.patch.object(outbound, 'send_block', lambda *a, **k: ''), \
            mock.patch.object(sentjudge, 'judge_text') as judge:
        t1, got1, rv1 = raise_('Hi Paula, two invoices are overdue - can you pay them this week? Alex', 'paula@vendor.example')
        assert (o := verdicts.decide(s, rv1, 'approve'))['ok'], o; t1.join(10)
        assert not t1.is_alive() and got1.get('done'), got1
        judge.assert_not_called()
        from taskuary import waiton
        waiton.declare(s, tid, 'paula@vendor.example')
        assert s.get_task(tid)['Status'] == 'waiting'
        t2, got2, rv2 = raise_('Hi Erin, the two test invoices are gone. Alex', 'erin@northwind.example')
        try: seen(rv2)
        finally: verdicts.decide(s, rv2, 'reject'); t2.join(10)


def _cards(s, tid):
    chatlog._BUILT.clear()
    return [x for i in chatlog.serve(s, tid)['items'] for x in ([i] if i['kind'] == 'card' else i.get('cards') or [])]


def test_a_held_card_call_lets_go_when_its_session_ends_and_the_card_stays():
    from taskuary import presswait, terminal as term
    s, tid = world()
    sess = SimpleNamespace(sid='run1', alive=True, task_id=tid, waiting=lambda: False)
    got = {}
    with mock.patch.object(server, 'store', s), mock.patch.dict(term.SESSIONS, {'run1': sess}, clear=True), mock.patch.object(presswait, 'HOLD_MAX', None):
        t = threading.Thread(target=lambda: got.update(call(tid, 'propose', kind='email', to='gail@northwind.example',
                                                            subject='The ledger portal', text='It is live. Alex')), daemon=True)
        t.start()
        assert until(lambda: s._rows("SELECT 1 FROM review WHERE TaskId=? AND Status='pending'", (tid,)))
        sess.alive = False
        t.join(10)
    assert not t.is_alive() and got['ok'] and 'came_of_it' not in got, got
    assert s._rows("SELECT 1 FROM review WHERE TaskId=? AND Status='pending'", (tid,)), 'the card stands for his press'


CARDS = {      # ...every kind of card an agent raises, by the call that raises it
    'email': ('propose', {'kind': 'email', 'to': 'erin@northwind.example', 'subject': 'The ledger portal', 'text': 'It is live. Alex'}),
    'versions': ('propose', {'kind': 'email', 'to': 'gail@northwind.example', 'subject': 'Tuesday', 'versions': [{'label': 'Yes', 'text': 'Yes, Tuesday works. Alex'}, {'label': 'No', 'text': 'Not this week. Alex'}]}),
    'networks': ('propose', {'kind': 'post', 'networks': ['linkedin', 'x'], 'text': 'The ledger portal is live.'}),
    'items': ('propose_email', {'items': emails(3)}),
}       # ...a question's hold and its answer in his words are test_road_conformance's (the owner, 2026-12-18: questions hold like a card)
def test_a_card_a_call_waits_at_sends_the_turn_as_needs_him_never_working_for_every_card_kind_holder_and_road():
    """THE TURN'S STATE IS ONE FACT THE SERVER SENDS (locked rules 3 and 6; the owner's 8-move replay, 2026-12-09: dots and a running clock drawn
    under a card that waited for his press). Whatever card the agent raised and on whatever road its agent runs, while a call waits at it the
    chat is sent needs-him - no turn at work, no clock - as its card's row says (cardrow.waiting): whether the call is held by this process or by
    another (the row written, no waiter here - read off this process's threads, it was sent working)."""
    from taskuary import presswait, terminal as term
    for road in ('claude', 'codex', 'opencode'):
        for kind, (tool, args) in CARDS.items():
            for here in (True, False):
                s, tid = world()
                sess = SimpleNamespace(sid='run1', alive=True, task_id=tid, waiting=lambda: False, busy=True, phase=lambda: 'working', store=s,
                                       started=time.time(), cli=road)
                chatlog.put(s, tid, 'line', 'l:1', {'text': 'Let them know it is live'})
                chatlog.step(s, tid, 'run1', 'c1', {'k': 'said', 'text': 'Setting it up.'})
                post = lambda: c.post(f'/api/mcp?task={tid}', headers=hdr(tid), json={'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call',
                                                                                       'params': {'name': tool, 'arguments': args}})
                t = None
                with mock.patch.object(server, 'store', s), mock.patch.dict(term.SESSIONS, {'run1': sess} if here else {}, clear=True), \
                        mock.patch.object(presswait, 'HOLD_MAX', None):
                    if here: (t := threading.Thread(target=post, daemon=True)).start()
                    else: post()
                    rv = until(lambda: s._rows("SELECT ReviewId FROM review WHERE TaskId=? AND Status='pending'", (tid,)))
                    assert rv, (road, kind)
                    if here: assert until(lambda: chatlog.call_waits(s, tid)), (road, kind, 'its row reads held')
                    else: assert not presswait.holding(at=(s, tid)), 'no call of this process waits at it: its row reads gone'
                    with mock.patch.dict(term.SESSIONS, {'run1': sess}, clear=True):
                        d = chatlog.serve(s, tid)
                        turns = [x.get('state') for x in d['items'] if x['kind'] == 'turn']
                        assert not d['working'] and not d['started'] and turns[-1] == chatlog.WAITS and not set(turns) & set(chatlog.LIVE), \
                            (road, kind, 'here' if here else 'another process', d['working'], turns)
                    sess.alive = False
                    if t: t.join(10)
                assert not (t and t.is_alive()), (road, kind)


def test_a_connections_own_write_tool_takes_items_and_twenty_closes_are_one_card_and_one_press():
    """THE NATURAL CALL IS THE BULK CALL ON EVERY TOOL THAT WRITES (his live app, 2026-12-09: "For approval to delete something it asks 20 times"):
    a connection's own tool - what every road calls since each operation is one - took one target, so twenty closes were twenty calls, each
    its own card holding its agent. Its schema takes `items` as propose does, and one call with them is the one list card, one press."""
    from taskuary import systemtools
    s, tid = world()
    assert systemtools.writes('github_close') and 'items' in systemtools.entry('github_close')['inputSchema']['properties'], 'a write tool takes items'
    assert 'items' not in systemtools.entry('github_issues')['inputSchema']['properties'], 'a read raises no card, and takes none'
    with mock.patch.object(server, 'store', s):
        out = call(tid, 'github_close', repo=REPO, reason='not_planned', items=[{'number': n} for n in range(1, 21)])
    assert out.get('on_the_card') == 20, out
    assert len({r['Batch'] for r in s._rows("SELECT Batch FROM review WHERE TaskId=? AND Status='pending'", (tid,))}) == 1, 'one card'
    gh = GitHub()
    with mock.patch.object(github.requests, 'patch', gh.patch):
        st, _ = press(s, out['batch'])
    assert (st['done'], st['failed'], st['left']) == (20, 0, 0) and sorted(gh.closed) == list(range(1, 21))


def test_a_refused_item_of_a_connections_own_tool_is_answered_with_that_tools_call_and_nothing_is_raised():
    "The way on names the tool the agent called, as that tool's one call is answered - never `propose`, a tool it did not call."
    from test_systemtools import _connected
    from taskuary import reports
    s, tid = world(); cid = _connected(s, 'quickbooks_bill')
    with mock.patch.object(server, 'store', s), mock.patch.object(reports, 'resolve_cfg', side_effect=lambda st, cfg: dict(cfg)):
        r = c.post(f'/api/mcp?task={tid}', headers=hdr(tid), json={'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call', 'params': {'name': 'quickbooks_bill', 'arguments': {
            'connector_id': cid, 'items': [{'vendor': 'Payworth', 'amount': 120}, {'vendor': 'Trainly'}]}}}).json()['result']
    out = r['content'][0]['text']
    assert r['isError'] and 'item 2' in out and '`amount`' in out, out
    assert 'call quickbooks_bill' in out and 'call quickbooks_bill again' in out and 'call propose' not in out, out
    assert not s._rows("SELECT 1 AS x FROM review WHERE TaskId=?", (tid,)), 'a set is raised whole or not at all'


def test_stop_only_closes_queued_commands_shown_at_the_press(tmp_path):
    from taskuary import shellgate
    s, tid = world('coding')
    with mock.patch.object(server, 'store', s):
        out = call(tid, 'propose', kind='command', cwd=str(tmp_path),
                   items=[{'text': f'git push origin --delete old-{i}'} for i in range(3)])
        key = out['batch']
        first, unseen, queued = [r['ReviewId'] for r in bulkcard.rows(s, key)]
        def stop(*args, **kwargs):
            bulkcard.cancel(s, key)
            return 0, 'done', None
        a, b = hears([], None)
        with a, b, mock.patch.object(shellgate.serve, 'run', side_effect=stop) as run:
            st = bulkcard.run(s, key, wait=True, drawn={str(first): {}, str(queued): {}})
        assert run.call_count == 1 and st['state'] == 'stopped'
        assert s.get_review(unseen)['Status'] == 'pending'
        assert s.get_review(queued)['Status'] == 'superseded'
        assert bulkcard.cancel(s, key) == st == bulkcard.state(s, key)


def test_five_commands_in_one_call_are_one_card_said_so_and_one_press_runs_them_all(tmp_path):
    """HIS CARD FOR FIVE BRANCHES IS ONE, AND ITS AGENT IS TOLD SO (the audit, 2026-12-10: one propose of five `command` items filed five steps
    his screen drew as one card - and answered "Nothing was filed, so no card stands", so its agent raised them again or said it could not):
    the command door names the card it filed as every door does, and a command his press itself runs shares the list card - one press,
    each line run, one that fails said by name beside the rest, its agent told once."""
    from taskuary import shellgate
    s, tid = world('coding')
    with mock.patch.object(server, 'store', s):
        out = call(tid, 'propose', kind='command', cwd=str(tmp_path), items=[{'text': f'git push origin --delete old-{i}'} for i in range(5)])
        assert out['on_the_card'] == 5 and len(out['results']) == 5, out
        assert [u['rids'] for u in card.waiting(s, tid)] == [[1, 2, 3, 4, 5]], 'one card on his screen'
        ran = []
        def run(argv, cwd, tid, command='', env=None): ran.append(command); return (1, 'error: unable to delete', None) if command.endswith('old-2') else (0, 'deleted', None)
        with mock.patch.object(shellgate.serve, 'run', run): st, told = press(s, out['batch'])
    assert ran == [f'git push origin --delete old-{i}' for i in range(5)], 'each line, once, in order'
    assert (st['done'], st['failed'], st['left']) == (4, 1, 0) and len(told) == 1 and '4 done, 1 failed' in told[0], (st, told)


def test_a_list_whose_first_row_he_dismissed_keeps_the_rest_lit_through_a_restart():
    """The invariants run, seed 40: a bulk card, its first row dismissed by itself, then a restart - the rows still waiting were set aside. The
    card is all its rows (cardrow.members): while one waits it waits, whatever its first row came to, in this process or the next."""
    s, tid = world()
    with mock.patch.object(server, "store", s):
        out = call(tid, "propose_email", items=emails(6))
        rids = [r["ReviewId"] for r in bulkcard.rows(s, out["batch"])]
        assert verdicts.decide(s, s.get_review(rids[0]), "reject")["ok"]
        chatlog.settled(10); cardrow.reboot(s); bulkcard.cut(s); chatlog.advance(s, tid); chatlog.settled(10)
        d = chatlog.serve(s, tid, "steps")
    cards = [k for x in d["items"] for k in ([x] if x["kind"] == "card" else x.get("cards") or [])]
    assert [(k["what"], k["status"], k["n"]) for k in cards] == [("batch", "pending", 6)], "the one card, still waiting"
    assert [s.get_review(r)["Status"] for r in rids[1:]] == ["pending"] * 5 and not proposals.written_past(s, tid), "none of the rest was set aside"
    views = card.view_set(s, bulkcard.rows(s, out["batch"]))["rows"]
    assert [views[r]["state"] for r in rids[1:]] == ["pending"] * 5, "each still lit"
    assert (cardrow.waiting(s, tid) or {}).get("Key") == f"r:{rids[0]}", "and it is the card that waits on him"


def test_his_dismiss_on_a_bulk_card_settles_every_row_as_his_no_sends_nothing_and_answers_the_held_call_once():
    """A replay: ten emails as one bulk card drew one press, 'Send 10 emails', and no Dismiss - he could not say no, and the call waited at the
    card for good (a dead end; locked rule 3: a card is settled pressed, dismissed or passed by). His Dismiss on it is a single card's Dismiss
    for every row that waits (verdicts.decide 'reject'): nothing runs, nothing is sent, the call held at it answered once with his no, as his;
    nobody woken. A second press does nothing; no agent can reach the route."""
    from taskuary import guard, presswait, terminal as term
    s, tid = world()
    sess = SimpleNamespace(sid='run1', alive=True, task_id=tid, waiting=lambda: False, busy=True, phase=lambda: 'working', store=s, started=time.time(), cli='claude')
    got, woken, sent = {}, [], []
    with mock.patch.object(server, 'store', s), mock.patch.dict(term.SESSIONS, {'run1': sess}, clear=True), mock.patch.object(presswait, 'HOLD_MAX', None), \
            mock.patch.object(general, 'to_agent', lambda *a, **k: woken.append(a) or 'woke'), \
            mock.patch.object(outbound, 'send_out', lambda *a, **k: sent.append(k) or {'channel': 'email', 'to': k.get('to') or []}):
        t = threading.Thread(target=lambda: got.update(call(tid, 'propose_email', items=emails(10))), daemon=True); t.start()
        rows = until(lambda: (r := s._rows("SELECT * FROM review WHERE TaskId=? AND Status='pending'", (tid,))) and len(r) == 10 and r)
        key = rows[0]['Batch']
        assert until(lambda: presswait.holding(rows[0]['ReviewId'])) and t.is_alive(), 'the call waits at the card'
        r1 = c.post(f'/api/reviews/batch/{key}/dismiss'); assert r1.status_code == 200, r1.text
        t.join(10)
        assert not t.is_alive(), 'his no answers the held call'
        assert [r['Status'] for r in bulkcard.rows(s, key)] == ['rejected'] * 10 and not sent, 'every row dismissed, nothing sent'
        assert not got.get('done') and '10 of 10 not done' in got['not_done'] and len(got['results']) == 10, got
        assert all(x['next'] == bulkcard.HIS_NO for x in got['results']), 'each item his no, as his'
        assert woken == [] and not presswait.holding(at=(s, tid)), 'nobody is woken'
        before = s._rows("SELECT ReviewId, Status, DecidedAt FROM review WHERE Batch=?", (key,))
        r2 = c.post(f'/api/reviews/batch/{key}/dismiss'); assert r2.status_code == 200, r2.text
        assert s._rows("SELECT ReviewId, Status, DecidedAt FROM review WHERE Batch=?", (key,)) == before and woken == [], 'a second press does nothing'
    assert guard.denied('POST', f'/api/reviews/batch/{key}/dismiss'), "his Dismiss is the owner's alone - never an agent's door"


def test_a_bulk_card_dismissed_while_its_run_is_at_work_does_nothing():
    s, tid = world()
    with mock.patch.object(server, 'store', s): out = call(tid, 'propose_email', items=emails(3))
    mark(s, out['batch'], cardrow.RUNNING)
    bulkcard.dismiss(s, out['batch'])
    assert [r['Status'] for r in bulkcard.rows(s, out['batch'])] == ['pending'] * 3, 'Stop is the press while it runs; Dismiss is not drawn'


def test_bulk_blind_copy_must_match_snapshot():
    row = {'Kind': 'draft', 'Deliver': json.dumps({'bcc': ['copy@cedar.example']}), 'DraftText': 'hello'}
    assert bulkcard.unlike_drawn(None, row, {'card': {'bcc': None}, 'text': 'hello'})
    assert not bulkcard.unlike_drawn(None, row, {'card': {'bcc': ['copy@cedar.example']}, 'text': 'hello'})


def test_a_meeting_he_asked_to_set_up_is_named_the_invite_and_an_answer_stays_an_answer():
    """The walk, 2026-12-16: a new meeting's card was named "the calendar answer"; the agent then mailed the same people to ask if the time
    worked. A schedule card is the invite it sends; an accept, a decline or a new time stays the answer to theirs."""
    s, tid = world()
    env = lambda act: json.dumps({'kind': 'calendar', 'act': act, 'to': ['erin@northwind.example']})
    def named(act):
        rid = s.add_review({'TaskId': tid, 'Kind': 'reply', 'Status': 'pending', 'Deliver': env(act)})
        return cardqueue.what(s, {'rids': [rid], 'rows': [s.get_review(rid)]})
    assert named('schedule').startswith('the invite to ') and 'calendar answer' not in named('schedule')
    assert [named(a) for a in ('accept', 'decline', 'propose')] == ['the calendar answer'] * 3


def test_a_ranked_mailbox_s_items_end_on_one_card_each_reply_to_its_own_sender_and_close_their_lines():
    """The owner, 2026-12-25: "any bulk processing like emails should be the same thing. process them as one". Two people's mails on one task,
    answered in one call and one press: each reply is on its own thread, and the task is done once both lines are."""
    from taskuary import batch, ingest, rank
    s = MemoryStore(); s.set_setting('owner_email', 'alex@northwind.example', 't')
    s.save_source({'Channel': 'email', 'Address': 'alex@northwind.example', 'Owner': 'alex', 'Active': 1}, 't')
    o = s.get_connector_by_type('outlook'); s.save_connector({'ConnectorId': o['ConnectorId'], 'Active': 1, 'ConfigJson': json.dumps({'bulk': 'rank'})}, 't')
    for n, who in enumerate(('erin', 'gail'), 1):
        m = s.add_message({'ExternalId': f'e{n}', 'ConversationId': f'c{n}', 'Channel': 'email', 'SourceName': 'alex@northwind.example', 'Subject': f'Question {n}',
                           'FromName': who.title(), 'FromEmail': f'{who}@northwind.example', 'SentAt': '2026-12-25 08:00:00', 'BodyText': f'Is the {who} total right?',
                           'Status': 'triaging', 'RecipientsJson': json.dumps({'to': ['alex@northwind.example'], 'cc': []})})
        s.set_message_rank(m, 1 - n / 10, 'to you', 'rank')
    says = json.dumps({'why': 'asks', 'asks_owner': True, 'sender_class': 'person', 'kind': 'general', 'intent': 'task', 'title': 'A question'})
    with mock.patch.object(batch, 'start'), mock.patch.object(rank, 'rank_pending', return_value=0): ingest.drain(s, llm=lambda *a, **k: says)
    t, = s.list_tasks(active_only=False); tid = t['TaskId']
    sent = []
    with mock.patch.object(server, 'store', s), mock.patch.object(outbound, 'send_block', lambda *a, **k: ''), \
         mock.patch.object(outbound, 'reply_to_message', lambda st, m, text, *a, **k: sent.append((m['FromEmail'], text)) or {'channel': 'email', 'to': [m['FromEmail']]}):
        out = call(tid, 'propose', kind='reply', items=[{'batch_item': 1, 'text': 'Hi Erin, it is right.'}, {'batch_item': 2, 'text': 'Hi Gail, it is 40 short.'}])
        assert out['on_the_card'] == 2, out
        rows = bulkcard.rows(s, out['batch'])
        assert [batch.item_of(s, r)['Place'] for r in rows] == [1, 2]
        st, _ = press(s, out['batch'])
    assert st['done'] == 2, st
    assert [i['State'] for i in batch.items(s, tid)] == ['done', 'done'] and s.get_task(tid)['Status'] == 'done'
    assert sorted(sent) == [('erin@northwind.example', 'Hi Erin, it is right.'), ('gail@northwind.example', 'Hi Gail, it is 40 short.')], sent
