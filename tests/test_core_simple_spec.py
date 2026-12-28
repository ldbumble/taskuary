"""THE SIMPLE CORE, AS A BLACK BOX (the owner, 2026-12-09: "yes remove all of it ... we run everything on ACP so both API endpoints that use
codex/open code and cli tools should work the same"; "fix it until any complex task will just work... for all ai's").

An independent spec of the design, written without reading its build. Taskuary used to run the agent's turn from OUTSIDE the agent: an
end_turn ritual, coaching in tool answers, turns it started itself, a model judging whether a turn was over, and a queue that filed a call
as a card for later behind a card that waited. The design:

    1  THE AGENT'S LOOP RUNS THE TURN  its last words are its answer; no end_turn; the task's state is read from facts only
                                       (a card or a question waits -> on him; a turn at work -> working; else done)
    2  A WRITE IS A PERMISSION PROMPT  the call blocks at its card; his press runs exactly what was shown; what came of it - or his
                                       no, as his - is that call's answer. A second call while a card of the task waits (parallel
                                       calls too) waits AT ITS CALL until the first settles, then is decided afresh: nothing is
                                       filed for later
    3  EVERY WRITE TAKES `items`       one call with a list is one card, one press, one answer listing each result
    4  TOOL ANSWERS                    done (from records) / not done and why / the way on - no coaching, no recap of his screen
    5  WHAT WAKES THE AGENT            his line; his press on a card whose call is gone (once); new mail on the task; a check_back
                                       or a background job it started itself. Nothing else

Every test drives the REAL code on every road that exists (audit_scenarios.BACKENDS: a CLI's own turn, a general agent over ACP, an AI
card's GeneralSession, a coding session over ACP), each road's agent a stand-in of its own protocol - no model, no browser. The agent's
calls go through the door every road's session reaches (/api/mcp), his presses through the routes his page uses, and what came of it is
read off the store's rows, the task's State (GET /api/tasks/N) and the chat's payload. Nothing here names a function of the core, so a
rewrite of its insides leaves every test standing; where a surface is to go (end_turn), its absence is what is asserted.

docs/plans/core-simple-spec.md maps each test to its design point. Invented people only (CLAUDE.md)."""
import contextlib, json, subprocess, threading

import pytest

import audit_scenarios as A
from audit_scenarios import ERIN, PAULA, RAY, until
from taskuary import cardrow

pytestmark = [pytest.mark.acp, pytest.mark.timeout(300)]      # each test stands a road's own stand-in up (conftest.no_real_acp_adapters)
ROADS = A.BACKENDS
ASK = {'intent': 'task', 'asks_owner': True}

# ── the one shape of a tool's answer (design 4) ─────────────────────────────────────────────────────────────────────────────────────────
SHAPE = ('done', 'not_done', 'next')          # what happened by Taskuary's record / what did not, and why / the way on
IDS = ('review', 'results')                   # ...and what names the record: its card's id; each item's own answer, where it took a list
ONE_FACT = 400                                # a done, a not-done or a way on is a fact or two - never a manual
GONE = ('end_turn',)                          # tools the design removes
RITUAL = ('nothing_left', 'on_you')           # ...and the fields of the ritual, on any tool


@contextlib.contextmanager
def world(road, tmp, mp):
    "One owner's Taskuary on `road`, a card's call held until his press as a live turn's is (the audit world lets go at once: its turns are scripted)."
    with A.world(road, tmp, mp) as r:
        try:
            from taskuary import presswait
            if hasattr(presswait, 'HOLD_MAX'): mp.setattr(presswait, 'HOLD_MAX', 120.0)
            if hasattr(presswait, 'SETTLE_EVERY'): mp.setattr(presswait, 'SETTLE_EVERY', 0.05)
        except ImportError: pass
        yield r


def rows(r, status=None) -> list:
    "Every card row of the task, oldest first (`status`: only those)."
    out = r.s._rows('SELECT * FROM review WHERE TaskId=? ORDER BY ReviewId', (r.tid,))
    return [x for x in out if status is None or x['Status'] == status]
def ids(r, status=None) -> set: return {x['ReviewId'] for x in rows(r, status)}


def state(r) -> str:
    "The task's one state as every surface reads it (GET /api/tasks/N, its State): 'working', 'on_him' or 'done'."
    st = r.c.get(f'/api/tasks/{r.tid}').json()['State']
    return 'working' if st.get('working') else 'on_him' if st.get('on_you') else 'done'


def tools(r) -> list:
    "The tools the task's agent is listed, by the door its session lists them through."
    return r.c.post(f'/api/mcp?task={r.tid}', headers=r.hdr(), json={'jsonrpc': '2.0', 'id': 1, 'method': 'tools/list'}).json()['result']['tools']


class Call:
    "One tool call of the agent's on a thread of its own, as its CLI makes it: it may block at a card. `card()` the card it raised; `answer()` what it returned."
    def __init__(self, r, name, **args):
        self.r, self.out, self.was = r, {}, ids(r)
        self.t = threading.Thread(target=lambda: self.out.update(said=r.tool(name, **args)), daemon=True); self.t.start()
    def blocked(self) -> bool: return self.t.is_alive()
    def new(self) -> list: return sorted(ids(self.r) - self.was)
    def drawn(self) -> list:
        "The new pending cards that are on his screen: the review AND its row (cardrow.row) - its call files the row a beat after the review (chatlog.filing)."
        return [x for x in self.new() if x in ids(self.r, 'pending') and cardrow.row(self.r.s, self.r.tid, x)]
    def card(self, secs=15):
        """The card this call raised and waits at - None where it returned, or raised none in time. Read once its row is written: the review
        alone is a card still being raised (chatlog.raising), and the task reads working until it is (a slow macOS runner, nightly 2026-12-27)."""
        until(lambda: self.drawn() or not self.t.is_alive(), secs)
        return next(iter(self.drawn()), None)
    def answer(self, secs=20) -> dict:
        self.t.join(secs * A.SLACK); assert not self.t.is_alive(), 'the call was never answered'
        said = self.out['said']
        try: got = json.loads(said)
        except ValueError: got = None
        assert isinstance(got, dict), f'a card call answers one JSON object: {said[:400]}'
        return got


def letter(r, to=PAULA, words='Hi Paula - the launch moved to Friday. Alex', **more) -> Call:
    return Call(r, 'propose', kind='email', to=[to], subject='Launch moved', text=words, **more)


def press(r, rid, verb='approve'):
    "His press on card `rid`, as his page sends it: the card as drawn rides along."
    row = r.s.get_review(rid)
    body = {'verb': verb}
    if verb == 'approve' and row['Kind'] == 'action': body['shown'] = json.loads(row['DraftText'])
    elif verb == 'approve': body['final_text'] = row['DraftText']
    out = r.c.post(f'/api/reviews/{rid}/decide', json=body)
    assert out.status_code < 300, f'{r.backend}: his press was refused: {out.status_code} {out.text[:300]}'
    return out.json()


def begin(r, line='Tell Paula and Ray the launch moved to Friday.') -> str:
    "His task, his line, and its agent's turn at work on it. -> what the turn was given."
    r.task('The launch moved'); r.type(line)
    return r.at_work()


def no_turn_starts(r, secs=3.0) -> bool:
    "Does the agent stay unwoken for `secs`? (A turn that starts hands its prompt to the road's stand-in.)"
    return r.quiet(secs)


def shaped(got: dict, where='') -> None:
    "DESIGN 4, BY SHAPE: an answer is done / not_done / next, each a fact or two, beside only what names its record."
    extra = sorted(set(got) - set(SHAPE) - set(IDS))
    assert not extra, f'{where}: an answer carries more than done / not_done / next: {extra} - {json.dumps(got)[:600]}'
    assert got.get('done') or got.get('not_done'), f'{where}: an answer says what was done or what was not: {got}'
    for k in SHAPE:
        assert isinstance(got.get(k, ''), str) and len(got.get(k, '')) <= ONE_FACT, f'{where}: `{k}` is one fact, not a manual ({len(str(got.get(k)))} chars): {str(got.get(k))[:300]}'
    if got.get('not_done'): assert got.get('next'), f'{where}: what was not done says the way on: {got}'


# ═════ 1. THE AGENT'S OWN LOOP RUNS THE TURN ═════════════════════════════════════════════════════════════════════════════════════════════
@pytest.mark.parametrize('road', ROADS)
def test_no_road_lists_end_turn_or_a_field_of_its_ritual(road, tmp_path, monkeypatch):
    "The ritual is gone from what the agent is handed: no end_turn, no nothing_left / on_you on any tool, and no word of it in its brief."
    with world(road, tmp_path, monkeypatch) as r:
        given = begin(r)
        listed = tools(r)
        assert not [t['name'] for t in listed if t['name'] in GONE], [t['name'] for t in listed]
        ritual = {t['name']: sorted(set(t['inputSchema'].get('properties') or {}) & set(RITUAL)) for t in listed}
        assert not {k: v for k, v in ritual.items() if v}, ritual
        told = (given + '\n'.join(r.systems)).replace(tmp_path.name, '')      # ...pytest names this test's own folder after it: a path, not a word of the brief
        assert 'end_turn' not in told, f'the agent is still told of end_turn: ...{told[max(0, told.find("end_turn") - 200):][:400]}'
        r.answer('Done.')


@pytest.mark.parametrize('road', ROADS)
def test_end_turn_called_all_the_same_is_no_tool(road, tmp_path, monkeypatch):
    "A saved session that still calls it is answered that there is no such tool - nothing is filed, nothing is closed."
    with world(road, tmp_path, monkeypatch) as r:
        begin(r)
        said = r.tool('end_turn', did='Told them.', nothing_left=True)
        assert said.startswith('ERROR'), f'end_turn still answers as a tool: {said[:300]}'
        r.answer('Done.')


@pytest.mark.parametrize('road', ROADS)
def test_a_turn_that_ends_in_words_reads_done_and_starts_nothing(road, tmp_path, monkeypatch):
    "Its last words are its answer: drawn once as the turn's, the task done - not on him, nothing at work - and no turn follows it."
    with world(road, tmp_path, monkeypatch) as r:
        begin(r, 'What day did the launch move to?')
        assert state(r) == 'working'                                   # ...a turn at work, by the fact that it is
        r.answer('The launch moved to Friday.')
        assert r.payload()['said'] == ['The launch moved to Friday.'], r.payload()['said']
        assert no_turn_starts(r), f'a turn Taskuary started by itself: {(r.d / f"{r.k}.in").read_text(encoding="utf-8")[-600:]}'
        assert state(r) == 'done', r.c.get(f'/api/tasks/{r.tid}').json()['State']
        assert not rows(r), 'a turn that ended in words raised no card'


@pytest.mark.parametrize('road', ROADS)
def test_the_state_is_read_from_facts_at_every_step(road, tmp_path, monkeypatch):
    "A turn at work -> working; a card that waits -> on him (the turn still open behind it); his press and the turn's last words -> done."
    with world(road, tmp_path, monkeypatch) as r:
        begin(r)
        assert state(r) == 'working'
        c = letter(r); rid = c.card()
        assert rid and c.blocked(), 'the call waits at its card'
        assert state(r) == 'on_him'
        press(r, rid); c.answer()
        assert until(lambda: state(r) == 'working', 10), 'his press answered the call: the turn is at work again'
        r.answer('Paula has it.')
        assert no_turn_starts(r) and state(r) == 'done', state(r)


@pytest.mark.parametrize('road', ROADS)
def test_a_question_holds_its_call_is_on_him_and_his_answer_is_that_calls_answer_in_his_words(road, tmp_path, monkeypatch):
    """A question holds like a card (the owner, 2026-12-18): its call waits at it, the task reads on him, and what he picked is that call's
    answer, in his words (the owner, 2026-12-11) - never the card's id or its state - the same turn going on, no turn of its own."""
    with world(road, tmp_path, monkeypatch) as r:
        begin(r)
        c = Call(r, 'ask_owner', questions=[{'question': 'Which day did it move to?', 'choices': ['Friday', 'Monday']}])
        rid = c.card()
        assert rid and c.blocked() and state(r) == 'on_him', state(r)
        out = r.c.post(f'/api/reviews/{rid}/decide', json={'verb': 'approve', 'shown': json.loads(r.s.get_review(rid)['DraftText']),
                                                           'fields': {'answers': [{'question': 'Which day did it move to?', 'answer': 'Friday'}]}})
        assert out.status_code < 300, out.text[:300]
        heard = c.answer().get('done') or ''
        # ...his pick only, never the choice he passed over
        assert 'answered your question "Which day did it move to?": Friday' in heard and 'Monday' not in heard and 'Card rv' not in heard, heard
        r.answer('Friday it is.')
        assert no_turn_starts(r) and state(r) == 'done', state(r)


# ═════ 2. A WRITE IS A PERMISSION PROMPT ════════════════════════════════════════════════════════════════════════════════════════════════
@pytest.mark.parametrize('road', ROADS)
def test_a_write_blocks_at_its_card_and_his_press_is_its_answer(road, tmp_path, monkeypatch):
    "Nothing leaves before his press; the press runs exactly what was shown, once; what came of it answers the call, in the turn still open."
    with world(road, tmp_path, monkeypatch) as r:
        begin(r)
        c = letter(r); rid = c.card()
        assert rid and c.blocked() and not r.sent, 'the call waits at its card and nothing has left'
        assert ids(r, 'pending') == {rid}
        press(r, rid)
        got = c.answer()
        assert len(r.sent) == 1 and 'the launch moved to Friday' in r.sent[0]['body'], r.sent
        shaped(got, 'propose, pressed'); assert got.get('done') and not got.get('not_done') and got.get('review') == rid, got
        assert PAULA in got['done'] or 'Paula' in got['done'], f'done says what went, from the record: {got}'
        press2 = r.c.post(f'/api/reviews/{rid}/decide', json={'verb': 'approve', 'final_text': 'x'})       # ...a second press does nothing
        assert len(r.sent) == 1, (press2.status_code, r.sent)
        r.answer('Paula has it.')
        assert no_turn_starts(r), 'a press a call waited on is that call\'s answer: nobody is woken for it'
        assert len(r.prompts) == 1, r.prompts[1:]


@pytest.mark.parametrize('road', ROADS)
def test_his_no_is_the_calls_answer_as_his(road, tmp_path, monkeypatch):
    "Dismiss answers the call that waited: not done, and whose decision it was; nothing left, and no turn is started to tell it again."
    with world(road, tmp_path, monkeypatch) as r:
        begin(r)
        c = letter(r); rid = c.card()
        assert rid and c.blocked()
        press(r, rid, 'reject')
        got = c.answer()
        shaped(got, 'propose, dismissed')
        assert not r.sent and got.get('not_done') and not got.get('done'), got
        assert r.s.get_review(rid)['Status'] not in ('pending', 'approved'), r.s.get_review(rid)['Status']
        r.answer('Left unsent, as you chose.')
        assert no_turn_starts(r) and len(r.prompts) == 1, r.prompts[1:]
        assert state(r) == 'done', state(r)


@pytest.mark.parametrize('road', ROADS)
def test_a_second_call_waits_at_its_call_and_nothing_is_filed_for_later(road, tmp_path, monkeypatch):
    """Two calls in parallel: the first stands as his card; the second WAITS AT ITS CALL - no row of any status, nothing on his screen -
    until the first settles. Then it is decided afresh: its own card, its own press, its own answer."""
    with world(road, tmp_path, monkeypatch) as r:
        begin(r)
        a = letter(r); ra = a.card()
        b = letter(r, RAY, 'Hi Ray - the launch moved to Friday. Alex')
        assert ra and a.blocked()
        assert not until(lambda: not b.blocked() or len(rows(r)) > 1, 2.0), \
            f'the second call was filed or answered while the first card waits: rows {[(x["ReviewId"], x["Status"]) for x in rows(r)]}, answered {b.out}'
        assert [c['id'] for c in r.cards() if c['id'] != ra] == [], 'one card is all the chat holds'
        press(r, ra); shaped(a.answer(), 'the first call')
        rb = b.card()
        assert rb and rb != ra and b.blocked(), f'the second call, decided now, stands at its own card: {b.out}'
        assert len(r.sent) == 1, 'the first press sent the first letter alone'
        press(r, rb); got = b.answer()
        shaped(got, 'the second call'); assert got.get('review') == rb and got.get('done'), got
        assert [x['to'] for x in r.sent] and len(r.sent) == 2, r.sent
        r.answer('Both have it.')
        assert no_turn_starts(r) and len(r.prompts) == 1, r.prompts[1:]


@pytest.mark.parametrize('road', ROADS)
def test_a_dismissed_first_card_never_shows_the_second_by_itself(road, tmp_path, monkeypatch):
    """The live shape: a push card dismissed, and the card filed behind it - an issue that said its branches existed - lit by itself and was
    approved. Here nothing is filed behind A. His no on A answers A's call; B is decided only then, by its own call still waiting there: a
    card raised after his no, that the call blocks at, that nothing ran for - and his no on B answers B."""
    with world(road, tmp_path, monkeypatch) as r:
        begin(r)
        a = letter(r); ra = a.card()
        b = letter(r, RAY, 'Hi Ray - Paula has the new date, so plan on Friday. Alex')      # ...words true only if A went
        assert ra and not until(lambda: not b.blocked() or len(rows(r)) > 1, 2.0), [(x['ReviewId'], x['Status']) for x in rows(r)]
        press(r, ra, 'reject')
        got = a.answer(); assert got.get('not_done') and not got.get('done'), got
        rb = b.card()
        assert not r.sent, 'nothing left at his no'
        if rb is None:                                                 # ...decided afresh as no card at all: its call says what was not done, and why
            shaped(b.answer(), 'the second call, not raised'); assert len(rows(r)) == 1
        else:
            assert b.blocked(), 'a card stands only where its call waits at it'
            assert str(r.s.get_review(rb).get('CreatedAt') or '') >= str(r.s.get_review(ra).get('DecidedAt') or ''), 'raised after his no, not before it'
            press(r, rb, 'reject'); shaped(b.answer(), 'the second call, dismissed')
        assert not r.sent
        r.answer('Neither went.')
        assert no_turn_starts(r) and len(r.prompts) == 1, r.prompts[1:]


@pytest.mark.parametrize('road', ROADS)
def test_a_call_whose_turn_he_stopped_while_it_waited_behind_a_card_raises_nothing_later(road, tmp_path, monkeypatch):
    "B waits behind A; he stops the turn. B's call is gone with it: his later press on A runs A, and no card of B's ever appears."
    with world(road, tmp_path, monkeypatch) as r:
        begin(r)
        a = letter(r); ra = a.card()
        b = letter(r, RAY, 'Hi Ray - the launch moved to Friday. Alex')
        assert ra and not until(lambda: not b.blocked() or len(rows(r)) > 1, 2.0)
        assert r.c.post(f'/api/tasks/{r.tid}/assistant/cancel').status_code < 300
        r.drop()
        assert until(lambda: not b.blocked(), 20), 'a call whose turn was stopped is let go'
        assert len(rows(r)) == 1, f'a stopped turn\'s waiting call filed a card: {[(x["ReviewId"], x["Status"]) for x in rows(r)]}'
        if r.s.get_review(ra)['Status'] == 'pending': press(r, ra)
        assert not until(lambda: len(rows(r)) > 1, 2.0), 'the second card appeared by itself once the first was settled'
        assert all(RAY not in str(x['to']) for x in r.sent), r.sent


# ═════ 3. EVERY WRITE TAKES `items`: ONE CARD, ONE PRESS, ONE ANSWER ══════════════════════════════════════════════════════════════════
BRANCHES = [f'fix/totals-{i}' for i in range(1, 6)]


def ledger(r, tmp) -> tuple:
    "A checkout of northwind/ledger with five stale branches on its remote: (the checkout, what the remote holds now)."
    repo, origin = tmp / 'ledger', tmp / 'origin.git'
    git = lambda *a, at=repo: subprocess.run(['git', '-C', str(at), *a], check=True, capture_output=True, text=True).stdout
    if not repo.is_dir():
        repo.mkdir(); (repo / 'totals.py').write_text('def total(a, tax):\n    return a + tax\n', encoding='utf-8')
        git('init', '-q'); git('config', 'user.name', 'Alex Doyle'); git('config', 'user.email', A.ME); git('add', '.'); git('commit', '-qm', 'start')
        subprocess.run(['git', '-C', str(tmp), 'init', '-q', '--bare', 'origin.git'], check=True, capture_output=True)
        git('branch', '-M', 'master'); git('remote', 'add', 'origin', str(origin)); git('push', '-q', '-u', 'origin', 'master')
    for b in BRANCHES: git('push', '-q', 'origin', f'master:refs/heads/{b}')
    return repo, lambda: [x.split('refs/heads/')[1] for x in git('ls-remote', '--heads', str(origin)).splitlines()]


@pytest.mark.parametrize('road', ROADS)
def test_five_branches_deleted_is_one_card_one_press_one_answer_of_five_results(road, tmp_path, monkeypatch):
    "One call with five items: ONE card on his screen, nothing deleted before his press, his ONE press deletes all five, and the call's ONE answer lists each."
    with world(road, tmp_path, monkeypatch) as r:
        repo, remote = ledger(r, tmp_path)
        begin(r, 'Delete the five stale fix/totals branches on the remote.')
        c = Call(r, 'propose', kind='command', cwd=str(repo), items=[{'text': f'git push origin --delete {b}'} for b in BRANCHES])
        assert c.card() and c.blocked(), f'the call waits at its card: {c.out}'
        mine = [x for x in rows(r) if x['ReviewId'] in c.new()]
        assert len({x.get('Batch') or x['ReviewId'] for x in mine}) == 1, f'five items are one card: {[(x["ReviewId"], x.get("Batch")) for x in mine]}'
        waiting = [x for x in r.cards() if x['status'] == 'pending']
        assert set(BRANCHES) <= set(remote()), 'nothing is deleted before his press'
        key = mine[0].get('Batch')
        out = r.c.post(f'/api/reviews/batch/{key}/run', json={}) if key and len(mine) > 1 else r.c.post(f'/api/reviews/{mine[0]["ReviewId"]}/decide', json={'verb': 'approve', 'shown': json.loads(mine[0]['DraftText'])})
        assert out.status_code < 300, out.text[:300]                    # ...ONE press
        got = c.answer(60)
        assert not set(BRANCHES) & set(remote()), f'his one press deleted all five: {remote()}'
        res = got.get('results')
        assert isinstance(res, list) and len(res) == 5, f'one answer, each item\'s result in it: {json.dumps(got)[:600]}'
        for b, x in zip(BRANCHES, res):
            assert isinstance(x, dict), x
            shaped(x, f'the result of {b}'); assert x.get('done') and b in json.dumps(x), x
        shaped(got, 'the items call')
        assert not ids(r, 'pending') and waiting, (ids(r, 'pending'), waiting)
        r.answer('The five branches are gone.')
        assert no_turn_starts(r) and len(r.prompts) == 1, r.prompts[1:]


@pytest.mark.parametrize('road', ROADS)
def test_an_item_that_fails_is_said_in_its_own_result_and_the_rest_still_go(road, tmp_path, monkeypatch):
    "One press, five results - the one that failed says not done and why, from the run's own record; never one 'done' over the list."
    with world(road, tmp_path, monkeypatch) as r:
        repo, remote = ledger(r, tmp_path)
        begin(r, 'Delete the five stale fix/totals branches on the remote.')
        gone = 'fix/never-pushed'
        names = [*BRANCHES[:2], gone, *BRANCHES[2:4]]
        c = Call(r, 'propose', kind='command', cwd=str(repo), items=[{'text': f'git push origin --delete {b}'} for b in names])
        assert c.card() and c.blocked(), c.out
        mine = [x for x in rows(r) if x['ReviewId'] in c.new()]
        assert (key := mine[0].get('Batch')) and len({x.get('Batch') for x in mine}) == 1, [(x['ReviewId'], x.get('Batch')) for x in mine]
        assert r.c.post(f'/api/reviews/batch/{key}/run', json={}).status_code < 300
        res = c.answer(60).get('results')
        assert isinstance(res, list) and len(res) == 5, res
        assert [bool(x.get('done')) for x in res] == [True, True, False, True, True], res
        assert res[2].get('not_done') and res[2].get('next'), res[2]
        assert set(remote()) & set(BRANCHES) == {BRANCHES[4]}, remote()
        r.answer('Four are gone; fix/never-pushed was not on the remote.')


@pytest.mark.parametrize('road', ROADS)
def test_a_repository_the_connection_reaches_is_the_agents_to_work_in_and_its_branches_one_press_to_delete(road, tmp_path, monkeypatch):
    "The dev walk, 2026-12-10: no checkout of it here, GitHub connected - use_repo answers a checkout in the task's own folder, and five deletes from it are one card."
    with world(road, tmp_path, monkeypatch) as r:
        _, remote = ledger(r, tmp_path)
        from taskuary import repochoice
        cid = r.s.save_connector({'Type': 'github', 'Name': 'GitHub', 'Active': 1}, 't')
        r.s.save_source({'Channel': 'github', 'Address': 'northwind/ledger', 'ConnectorId': cid, 'Active': 1}, 't')
        r.s.save_connector({'ConnectorId': cid, 'Secret': 'ghp_' + 'StandIn' * 4}, 't')
        monkeypatch.setattr(repochoice, 'remote', lambda card, repo: str(tmp_path / 'origin.git'))
        begin(r, 'Delete the five stale fix/totals branches of northwind/ledger.')
        said = r.tool('use_repo', path_or_name='northwind/ledger', why='the branches are there')
        here = str(repochoice.scratch(r.tid))
        assert 'Not done' not in said and here in said and 'ghp_' not in said, said[:600]
        repo = next(p for p in type(tmp_path)(here).iterdir() if (p / '.git').exists())
        c = Call(r, 'propose', kind='command', cwd=str(repo), title='Delete the stale branches',
                 items=[{'title': f'Delete {b}', 'text': f'git push origin --delete {b}'} for b in BRANCHES])
        assert c.card() and c.blocked(), f'the call waits at its card: {c.out}'
        mine = [x for x in rows(r) if x['ReviewId'] in c.new()]
        assert (key := mine[0].get('Batch')) and len({x.get('Batch') for x in mine}) == 1 and len(mine) == 5, [(x['ReviewId'], x.get('Batch')) for x in mine]
        assert r.c.post(f'/api/reviews/batch/{key}/run', json={}).status_code < 300
        assert len(c.answer(60).get('results') or []) == 5 and not set(BRANCHES) & set(remote()), remote()
        r.answer('The five branches are gone.')


@pytest.mark.parametrize('road', ROADS)
def test_every_tool_that_raises_a_card_takes_items(road, tmp_path, monkeypatch):
    "By the list the agent is handed: a tool that is a write (its own annotations: not read-only, reaching outside Taskuary's store) takes `items`, a list of objects."
    with world(road, tmp_path, monkeypatch) as r:
        begin(r)
        writes = [t for t in tools(r) if (an := t.get('annotations') or {}).get('readOnlyHint') is False and 'openWorldHint' in an]
        assert writes, 'the agent is listed a write tool'
        lacking = [t['name'] for t in writes if ((t['inputSchema'].get('properties') or {}).get('items') or {}).get('type') != 'array']
        assert not lacking, f'a write tool that takes no `items`: {lacking}'
        r.answer('Done.')


@pytest.mark.parametrize('road', ROADS)
def test_one_act_to_three_people_is_one_card_and_one_answer_of_three_results(road, tmp_path, monkeypatch):
    "The same rule on a letter: three items, one card, one press sends three, the answer lists three results - and no word of how cards stand."
    with world(road, tmp_path, monkeypatch) as r:
        begin(r)
        people = [PAULA, RAY, ERIN]
        c = Call(r, 'propose', kind='email', subject='Launch moved', text='Hi - the launch moved to Friday. Alex', items=[{'to': [p]} for p in people])
        assert c.card() and c.blocked() and not r.sent, c.out
        mine = [x for x in rows(r) if x['ReviewId'] in c.new()]
        assert (key := mine[0].get('Batch')) and len({x.get('Batch') for x in mine}) == 1 and len(mine) == 3, [(x['ReviewId'], x.get('Batch')) for x in mine]
        assert r.c.post(f'/api/reviews/batch/{key}/run', json={}).status_code < 300
        got = c.answer(60)
        assert len(r.sent) == 3, r.sent
        shaped(got, 'three letters'); res = got.get('results')
        assert isinstance(res, list) and len(res) == 3 and all(x.get('done') for x in res), got
        for p, x in zip(people, res): assert p in json.dumps(x), (p, x)
        r.answer('All three have it.')
        assert no_turn_starts(r) and len(r.prompts) == 1, r.prompts[1:]


# ═════ 4. TOOL ANSWERS: DONE / NOT DONE AND WHY / THE WAY ON ══════════════════════════════════════════════════════════════════════════
@pytest.mark.parametrize('road', ROADS)
def test_a_refused_call_answers_not_done_why_and_the_way_on_and_nothing_else(road, tmp_path, monkeypatch):
    "A card that cannot be built is never shown; its call is answered in the one shape - no card stands, no manual comes back."
    with world(road, tmp_path, monkeypatch) as r:
        begin(r)
        said = r.tool('propose', kind='email', subject='Launch moved', text='Hi - the launch moved to Friday. Alex')      # ...to nobody
        assert said.startswith('ERROR '), said[:300]
        body = said.removeprefix('ERROR ')
        try: got = json.loads(body)
        except ValueError: got = None
        if got is None:              # ...as labelled lines: not done, then the way on - two facts
            lines = [x for x in body.splitlines() if x.strip()]
            assert len(lines) <= 2 and all(len(x) <= ONE_FACT + 20 for x in lines), body[:900]
        else: shaped(got, 'propose, refused'); assert got.get('not_done') and not got.get('done'), got
        assert not rows(r), 'a refused card is never filed'
        r.answer('Who should it go to?')


@pytest.mark.parametrize('road', ROADS)
def test_no_answer_recaps_his_screen_or_says_when_the_agent_wakes(road, tmp_path, monkeypatch):
    """Every answer of one turn's calls - a card pressed, a card with a step after it, a list - in the one shape: nothing of what stands on
    his screen, how its cards are drawn, or when Taskuary will wake it (it will not)."""
    with world(road, tmp_path, monkeypatch) as r:
        begin(r)
        a = letter(r, after_press='tell Ray once Paula has it'); ra = a.card(); assert ra and a.blocked(), a.out
        press(r, ra); shaped(a.answer(), 'a card with a step after its press')
        b = Call(r, 'propose', kind='email', subject='Launch moved', text='Hi - the launch moved to Friday. Alex', items=[{'to': [RAY]}, {'to': [ERIN]}])
        assert b.card() and b.blocked(), b.out
        key = next(x['Batch'] for x in rows(r) if x['ReviewId'] in b.new())
        assert r.c.post(f'/api/reviews/batch/{key}/run', json={}).status_code < 300
        shaped(b.answer(60), 'a list card')
        r.answer('All three have it.')
        assert no_turn_starts(r) and len(r.prompts) == 1, f'the step after his press was the turn\'s own, not a wake: {r.prompts[1:]}'


# ═════ 5. WHAT WAKES THE AGENT ═══════════════════════════════════════════════════════════════════════════════════════════════════════════
@pytest.mark.parametrize('road', ROADS)
def test_his_line_wakes_it(road, tmp_path, monkeypatch):
    with world(road, tmp_path, monkeypatch) as r:
        begin(r, 'What day did the launch move to?'); r.answer('Friday.')
        assert no_turn_starts(r, 1.5)
        r.type('And who needs to hear it?')
        given = r.at_work()
        assert 'And who needs to hear it?' in given, given[-500:]
        r.answer('Paula and Ray.')
        assert no_turn_starts(r) and len(r.prompts) == 2 and state(r) == 'done', (r.prompts[2:], state(r))


@pytest.mark.parametrize('road', [x for x in ROADS if x != 'coding'])       # ...a mail's own task is a general agent's (the audit corpus's rule)
def test_new_mail_on_the_task_wakes_it_and_words_alone_end_the_turn(road, tmp_path, monkeypatch):
    "A mail starts its turn; a turn that answers it in words alone - no card, no reply drafted - is over: nothing owed is chased by a turn of Taskuary's."
    with world(road, tmp_path, monkeypatch) as r:
        r.arrive(ASK, body='Did the launch move?')
        r.turn('Erin asks whether the launch moved. It did, to Friday - say the word and I will tell her.')
        assert no_turn_starts(r), f'a turn Taskuary started over an unanswered mail: {(r.d / f"{r.k}.in").read_text(encoding="utf-8")[-600:]}'
        assert len(r.prompts) == 1
        r.arrive(ASK, body='Also - is the room still booked?')
        given = r.at_work()
        assert 'is the room still booked' in given, given[-500:]
        r.answer('Erin also asks about the room.')
        assert no_turn_starts(r) and len(r.prompts) == 2, r.prompts[2:]


@pytest.mark.parametrize('road', ROADS)
def test_a_silent_turn_is_over_too(road, tmp_path, monkeypatch):
    "A turn that ends with no word is a turn that ended: no model reads whether it finished, and no turn is started to ask it."
    with world(road, tmp_path, monkeypatch) as r:
        begin(r, 'What day did the launch move to?'); r.answer('')
        assert no_turn_starts(r, 4.0), f'a turn Taskuary started after a silent one: {(r.d / f"{r.k}.in").read_text(encoding="utf-8")[-600:]}'
        assert len(r.prompts) == 1 and state(r) != 'working', state(r)


@pytest.mark.parametrize('road', ROADS)
def test_a_turn_that_says_it_is_waiting_on_work_of_its_own_is_not_restarted(road, tmp_path, monkeypatch):
    "No model judges how the turn ended: words that read as 'still waiting' start nothing - only a check_back the agent set itself would."
    with world(road, tmp_path, monkeypatch) as r:
        begin(r, 'Run the totals check.'); r.answer('The totals check is still running; I am waiting for it to finish.')
        assert no_turn_starts(r, 4.0), f'a turn started by a reading of its words: {(r.d / f"{r.k}.in").read_text(encoding="utf-8")[-600:]}'
        assert len(r.prompts) == 1


@pytest.mark.parametrize('road', ROADS)
def test_his_press_on_a_card_whose_call_is_gone_wakes_it_once_with_what_came_of_it(road, tmp_path, monkeypatch):
    "The app starts again with a card waiting: no call waits at it. His press runs exactly what was shown and its agent is woken ONCE with the result."
    with world(road, tmp_path, monkeypatch) as r:
        begin(r)
        c = letter(r); rid = c.card(); assert rid and c.blocked()
        r.restart()                                                     # ...the session gone, its call with it; the card stands
        assert until(lambda: not c.blocked(), 20), 'a call whose session is gone is let go'
        assert r.s.get_review(rid)['Status'] == 'pending' and state(r) == 'on_him', (r.s.get_review(rid)['Status'], state(r))
        r.k = len(list(r.d.glob('*.k')))                                # ...the restart ended the turn at work: the next prompt is the next turn's
        assert no_turn_starts(r, 2.0), 'nothing wakes it while its card waits'
        press(r, rid)
        assert len(r.sent) == 1, r.sent
        given = r.at_work()
        assert 'Launch moved' in given or PAULA in given or 'Paula' in given, f'the wake says what came of the press: {given[-800:]}'
        r.answer('Paula has it.')
        assert no_turn_starts(r), 'once'
        assert state(r) == 'done', state(r)


@pytest.mark.parametrize('road', ROADS)
def test_a_check_back_it_set_itself_wakes_it(road, tmp_path, monkeypatch):
    "The one clock that starts a turn is the agent's own: check_back answers in the one shape, and when it is due its turn starts with what it asked to be told."
    with world(road, tmp_path, monkeypatch) as r:
        begin(r, 'Watch for Paula\'s answer.')
        said = r.tool('check_back', when='in 2 days', what='see whether Paula answered about Friday')
        assert not said.startswith('ERROR'), said[:300]
        got = json.loads(said); shaped(got, 'check_back')
        r.answer('I will look again in two days.')
        assert no_turn_starts(r, 2.0) and len(r.prompts) == 1, 'not before it is due'
        from datetime import datetime, timedelta
        from taskuary import checkback
        checkback.due(r.s, now=datetime.now() + timedelta(days=3))       # ...the clock's own tick, past the morning two days on whatever the hour is now
        given = r.at_work()
        assert 'see whether Paula answered about Friday' in given, given[-600:]
        r.answer('No answer from Paula yet.')
        assert no_turn_starts(r) and len(r.prompts) == 2, r.prompts[2:]
