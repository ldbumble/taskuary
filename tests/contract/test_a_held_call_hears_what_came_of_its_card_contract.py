"""A HELD CALL HEARS WHAT CAME OF ITS CARD, WHOLE AND TRUE, ON EVERY RELEASE - LOCKED (the owner, 2026-12-06: "all flaws fix like this and then
lock"; 2026-12-07: "help the user complete their tasks and don't leave them hanging and say one thing but do another").

The walks, 2026-12-07, each held call's answer read back against Taskuary's record:
- he picked one of two versions on a reply card; the call heard "Sent the reply to Marcus Reed" and no word of which went, and its agent told
  him "Thursday at 2 pm or Friday at 7 am, whichever you chose on the card";
- a routine's next run greyed the last run's card; the propose held at it was let go with what it had said as it raised it - "Waiting on the
  owner's press", "Waiting for his press now" - and its agent raised the same post again and told him to delete one of the two.
One function says what became of a card (events._state, said by events._card): the card's own sentence (card.view) and exactly the words
that went - changed by him or not, a version he picked by its label. It is the only answer a held call gets (agenttools.came), on every
release: his press, his no, a press that failed, his line that passed it by, a run that replaced it, a wait that ended with the card
still standing - never the sentence the call said as it raised the card. Pinned for every kind of card x every ending, through the real
store, press route and tools; the far side of each press is stood in at its one seam. No browser, no model. The people are invented.

THIS FILE IS THE OWNER'S: no agent edits it, or tests/contract/LOCK, without his written OK (tests/test_contract_lock.py holds its hash).
A test here that fails is a broken product, never a test to adjust.
"""
import json, threading, time
from types import SimpleNamespace
from unittest import mock

import pytest
from fastapi.testclient import TestClient

from taskuary import (agenttools, bulkcard, card, conversation, events, general, guard, operations, outbound, pagestep, presswait, proposals, reports, server,
                      terminal as term, workflows)
from taskuary.store import MemoryStore

c = TestClient(server.app)
OWNER = {'X-Taskuary-Token': 'pytest-owner-token'}
REFUSED = 'the far side refused it: the account is closed'
WORDS = 'Thursday at 2 pm works for me.'
OTHER = 'Friday at 7 am suits me better.'
VERSIONS = [{'label': 'Thursday', 'text': WORDS}, {'label': 'Friday', 'text': OTHER}]
SYSTEMS = ('linkedin_post', 'bluesky_post', 'postgresql')            # ...the executors a press here runs, each stood in
PICKED = {WORDS: ' (the version he picked, "Thursday")', OTHER: ' (the version he picked, "Friday")'}
RAISED = ("Waiting on the owner's press", 'Waiting for his press now', 'nothing happens until they approve')      # ...what a call says as it raises a card


class World:
    "One owner's Taskuary in memory: one task its agent works, Marcus's mail on it, every seam a press leaves the machine by stood in."
    def __init__(self, fail=False):
        self.s = MemoryStore()
        self.tid = self.s.create_task({'Title': 'Site visit with Marcus', 'Kind': 'general', 'Status': 'in_progress', 'OriginBase': 'owner'}, 'owner')
        self.mid = self.s.add_message({'TaskId': self.tid, 'ExternalId': 'm-1', 'ConversationId': 'c-m', 'Channel': 'email', 'SourceName': 'alex@northwind.example',
                                       'Subject': 'Site visit', 'FromName': 'Marcus Reed', 'FromEmail': 'marcus@northwind.example', 'SentAt': '2026-12-06 09:00:00',
                                       'BodyText': 'Thursday at 2 pm or Friday at 7 am?', 'Status': 'routed'})
        conversation.hear(self.s, self.tid, turn=True)
        def far(*a, **k):
            if fail: raise RuntimeError(REFUSED)
            return {'channel': 'email', 'to': k.get('to') or ['marcus@northwind.example'], 'cc': []}
        def ran(*a, **k):
            if fail: raise RuntimeError(REFUSED)
            return {'done': True}
        def system(cfg):
            if fail: raise RuntimeError(REFUSED)
            return 'done', 'it went'
        self._on = [mock.patch.object(server, 'store', self.s), mock.patch.object(general, 'to_agent', lambda *a, **k: 'woke'),
                    mock.patch.object(outbound, 'send_out', far), mock.patch.object(outbound, 'reply_to_message', far), mock.patch.object(outbound, 'send_block', lambda *a, **k: ''),
                    mock.patch.object(proposals, 'validate', return_value=(True, '')), mock.patch.object(pagestep, 'sync'),
                    mock.patch.object(proposals, '_run', side_effect=ran), mock.patch.dict(reports.REGISTRY, {t: system for t in SYSTEMS}),
                    mock.patch.object(reports, 'resolve_cfg', side_effect=lambda store, cfg: dict(cfg)), mock.patch.object(reports, 'checked', side_effect=lambda store, p: p)]
        for m in self._on: m.start()
        general._WOKEN.clear()

    def close(self):
        for m in self._on: m.stop()

    def row(self, **r): return self.s.add_review({'TaskId': self.tid, 'Status': 'pending', 'Origin': 'agent', 'Reason': 'the agent wrote this', **r})
    def letter(self, to='marcus@northwind.example', words=WORDS):
        return self.row(Kind='slot', DraftText=words, Deliver=json.dumps({'channel': 'email', 'to': [to], 'subject': 'Site visit'}))
    def act(self, **p):
        "An act's card as proposals.queue files it - a system's (run_tool) on its connection, switched on as an agent tool."
        if (t := p.get('type')):
            conn = self.s.get_connector_by_type(kind := reports.card_of(t)) or {'ConnectorId': self.s.save_connector({'Type': kind, 'Name': kind, 'Active': 1}, 'owner')}
            self.s.save_connector({'ConnectorId': conn['ConnectorId'], 'Active': 1, 'Roles': 'tool', 'Scope': 'admin', 'Secret': 'stand-in'}, 'owner')
            p['connector_id'] = conn['ConnectorId']
        return self.row(Kind='action', DraftText=json.dumps(p), Reason=f"the agent proposes to {proposals.ACTIONS[p['action']][0]}")
    def batch(self, rids):
        self.s._exec(f"UPDATE review SET Batch=? WHERE ReviewId IN ({','.join('?' * len(rids))})", (bulkcard.new_key(), *rids)); return rids

    def press(self, rid, verb='approve', text=None):
        r = self.s.get_review(rid)
        body = {'verb': verb}
        if verb == 'approve' and r['Kind'] != 'action': body['final_text'] = text if text is not None else r['DraftText']
        elif verb == 'approve': body.update(shown=(p := json.loads(r['DraftText'])), **({'final_text': text} if text is not None else {'final_text': p['text']} if p.get('text') else {}))
        return c.post(f'/api/reviews/{rid}/decide', headers=OWNER, json=body).json()


# ── every kind of card: {name: (the rows of one card, the words it carries - '' for an act with none)} ───────────────────────────────────
def _reply(w):
    rid = w.row(Kind='draft_reply', MessageId=w.mid, DraftText=WORDS, Reason='needs a reply')
    w.s.pin_review_context(rid, w.mid, operations.message_revision(w.s, w.tid)); return [rid], WORDS
def _email(w): return [w.letter()], WORDS
def _post(w): return [w.act(action='run_tool', type='linkedin_post', text=WORDS)], WORDS
def _system(w): return [w.act(action='run_tool', type='postgresql', query="UPDATE visit SET day = 'Thursday' WHERE id = 7")], ''
def _git(w): return [w.act(action='comment_issue', body=WORDS)], ''
def _question(w):
    p, why = proposals.asks_card('', [{'question': 'Which day suits you?', 'choices': ['Thursday', 'Friday']}])
    return [proposals.queue(w.s, w.tid, p, 'agent')['reviewId']], ''
def _versions(w):
    [rid], _ = _reply(w); w.s.set_review_versions(rid, VERSIONS); return [rid], WORDS
def _items(w): return w.batch([w.letter(to) for to in ('marcus@northwind.example', 'gail@northwind.example', 'erin@northwind.example')]), WORDS
def _tabs(w): return w.batch([_post(w)[0][0], w.act(action='run_tool', type='bluesky_post', text=WORDS)]), WORDS
KINDS = {f.__name__[1:]: f for f in (_reply, _email, _post, _system, _git, _question, _versions, _items, _tabs)}


# ── every ending: {name: what happens to each row of the card - and the words that went by it, None where nothing did} ──────────────────
def _approved(w, rid, words): w.press(rid); return words
def _edited(w, rid, words): w.press(rid, text=OTHER) if words else w.press(rid); return OTHER if words else ''
def _dismissed(w, rid, words): w.press(rid, 'reject')
def _failed(w, rid, words): w.press(rid)
def _passed_by_his_line(w, rid, words):
    w.s.add_comment(w.tid, 'owner', general.USER_TYPE, 'why did you say Thursday?'); proposals.set_aside_drafts(w.s, w.tid, before=time.time() + 1)
def _replaced_by_a_run(w, rid, words): workflows.land(w.s, w.s.get_task(w.tid), 'schedule')
def _restart(w, rid, words): presswait._HELD.clear()             # ...the app started again: no call waits, the card stands as it stood
ENDINGS = {f.__name__[1:]: f for f in (_approved, _edited, _dismissed, _failed, _passed_by_his_line, _replaced_by_a_run, _restart)}
WENT = ('approved', 'edited')
SETTLED_BY_HIM = (*WENT, 'dismissed', 'failed')
# ...a question has no words of his to change and no far side to fail, and his line under it is its answer (locked rule 4), never a passing by
NOT_A_CASE = {('question', 'edited'), ('question', 'failed'), ('question', 'passed_by_his_line')}
ANSWER = {'answers': [{'question': 'Which day suits you?', 'answer': 'Friday'}]}


def _answer(w, rids) -> tuple:
    """(a held call's answer for the cards `rids`, the same as one text): what came of them as the one wait hears it (agenttools.wait_for: each
    settled card's event) - and, where the wait ends with a card not settled, as its record stands."""
    heard = [e for e in events.pending(w.s, w.tid) if e['kind'] == 'card' and e.get('rid') in rids and e.get('status') not in ('pending', 'held')]
    said = events.render(heard, fresh=True).removeprefix(events.HEAD).strip() if {e['rid'] for e in heard} >= set(rids) else None
    got = json.loads(agenttools.came(w.s, rids, said))
    return got, ' '.join(str(v) for k, v in got.items() if k != 'review')


@pytest.mark.parametrize('kind,ending', [(k, e) for e in ENDINGS for k in KINDS if (k, e) not in NOT_A_CASE])
def test_every_kind_of_card_at_every_ending_answers_its_held_call_with_its_cards_sentence_and_exactly_what_went(kind, ending):
    w = World(fail=ending == 'failed')
    try:
        rids, words = KINDS[kind](w)
        if kind == 'question' and ending == 'approved': went = [w.s.decide_review(rids[0], 'approved', proposals.receipt(w.s.get_review(rids[0]), None, ANSWER), 'owner') and '']
        else: went = [ENDINGS[ending](w, rid, words) for rid in (rids if ending not in ('passed_by_his_line', 'replaced_by_a_run') else rids[:1])]
        got, said = _answer(w, rids)
        rows = [w.s.get_review(r) for r in rids]
        # 1. where his press settled it - sent, changed, turned down, failed - its card's own sentence, the one his screen, his phone and the
        #    Assistant say (card.view), for every row of the card; a card he never pressed is named, with why nothing of it went
        for r in rows:
            if ending in SETTLED_BY_HIM: assert card.view(w.s, r, off=())['words'] in said, (r['ReviewId'], said)
            else: assert f"rv{r['ReviewId']} {'waits for his press' if ending == 'restart' else 'never answered'}" in said, (r['ReviewId'], said)
        # 2. never the sentence the call said as it raised the card
        assert not any(x in said for x in RAISED), said
        # 3. exactly what went, changed by him or not, a version by its label - and nothing said to have gone or been done where nothing was
        if ending in WENT:
            assert 'done' in got and 'not_done' not in got and all(card.state_of(r) == 'done' for r in rows), (got, [card.state_of(r) for r in rows])
            if kind == 'question': assert 'Which day suits you? - Friday' in said, said
            for x in went:
                if x: assert f'What went{PICKED.get(x) if kind == "versions" else ""}: "{x}"' in said, said
        else:
            assert 'What went' not in said and 'done' not in got and got['not_done'] and got['next'], got
            assert not [x for x in got.get('results') or () if x.get('done') or not x.get('next')], got
        # 4. his no is told as his (locked rule 2); a card nobody answered says why from its record - his line only where he wrote one; and
        #    whatever did not go says the way on
        if ending == 'dismissed': assert 'he turned it down' in said, got
        if ending == 'replaced_by_a_run': assert "routine's next run" in said and 'his line' not in said and 'he wrote' not in said, got
        if ending == 'passed_by_his_line': assert 'he wrote instead: why did you say Thursday?' in said, got
        if ending == 'failed': assert REFUSED[:24] in said, got
        if ending == 'restart': assert 'next turn' in said, got
        # 5. ONE WRITER: each card as its record stands now is, word for word, the sentence its event told - what a wake hands its agent
        told = events.render(events.pending(w.s, w.tid), fresh=True)
        for line in events.stands(w.s, rids).splitlines(): assert line in told, (line, told)
    finally: w.close()


def test_the_version_he_picked_is_told_by_its_label_with_its_words():
    w = World()
    try:
        [rid], _ = _versions(w)
        assert w.press(rid, text=OTHER).get('ok')
        got, said = _answer(w, [rid])
        assert f'What went (the version he picked, "Friday"): "{OTHER}"' in said and WORDS not in said, said
    finally: w.close()


# ── and through the call itself: held at its card on a thread, as its CLI makes it, let go without his press ──────────────────────────────
class Held:
    "One `propose` of the task's agent at work in its turn, over the route a CLI's MCP client posts to, held at the card it raised."
    def __init__(self, w, **args):
        self.w, self.out = w, {}
        self.live = SimpleNamespace(sid='run1', task_id=w.tid, alive=True, waiting=lambda: False, status_tail=lambda n=8: [], send_prompt=lambda *a, **k: None)
        srv = server.cfg['server']
        hdr = {'X-Taskuary-Token': srv['agent_token'], guard.TASK_HDR: guard.task_proof(srv, w.tid)}
        def call():
            r = c.post(f'/api/mcp?task={w.tid}', headers=hdr, json={'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call', 'params': {'name': 'propose', 'arguments': args}})
            self.out['said'] = r.json()['result']['content'][0]['text']
        self._on = [mock.patch.dict(term.SESSIONS, {'run1': self.live}, clear=True), mock.patch.object(general, 'waits', lambda st, sess: False)]
        for m in self._on: m.start()
        self.th = threading.Thread(target=call, daemon=True); self.th.start()
        end = time.time() + 5
        while time.time() < end and self.th.is_alive() and not ((rid := self.newest()) and presswait.holding(rid)): time.sleep(.02)
        self.rid = self.newest()
        assert self.th.is_alive() and self.rid, f'propose raised no card that holds it: {self.out}'
    def newest(self): return (self.w.s._one('SELECT MAX(ReviewId) AS m FROM review WHERE TaskId=?', (self.w.tid,)) or {}).get('m') or 0
    def answer(self) -> str:
        self.th.join(10)
        for m in self._on: m.stop()
        assert not self.th.is_alive(), 'the call still waits'
        return self.out['said']


def _linkedin(w):
    li = w.s.get_connector_by_type('linkedin')
    w.s.save_connector({'ConnectorId': li['ConnectorId'], 'Active': 1, 'Secret': 'stand-in', 'ConfigJson': json.dumps({'member_name': 'Alex Doyle', 'author': 'urn:li:person:ALEX1'})}, 'owner')


def test_a_call_held_at_a_card_a_routines_next_run_replaced_is_answered_that_the_run_replaced_it():
    w = World()
    try:
        _linkedin(w)
        h = Held(w, kind='post', network='linkedin', text='The ledger portal is live Monday.')
        assert workflows.land(w.s, w.s.get_task(w.tid), 'schedule') == [h.rid]
        said = h.answer()
        assert "routine's next run" in said and not any(x in said for x in RAISED), said
        assert 'answer his line' not in said and '"done"' not in said and 'his line' not in said, said
    finally: w.close()


def test_a_call_whose_session_the_run_closed_is_never_answered_with_what_it_said_as_it_raised_the_card():
    """The run closes the last run's session as it greys its card (workflows.anew): what came of the card goes to its agent once, by a turn
    of its own (handed_on) - and the call that can no longer carry it says where that comes, never that the card waits."""
    w = World()
    try:
        _linkedin(w)
        h = Held(w, kind='post', network='linkedin', text='The ledger portal is live Monday.')
        h.live.alive = False
        assert workflows.land(w.s, w.s.get_task(w.tid), 'schedule') == [h.rid]
        got = json.loads(h.answer())
        assert not any(x in str(got) for x in RAISED) and 'done' not in got, got
        assert f'rv{h.rid}' in got['not_done'] and 'next turn' in got['next'], got
    finally: w.close()


def test_a_call_whose_wait_ends_with_its_card_still_standing_is_answered_that_it_stands_never_as_done():
    w = World()
    try:
        _linkedin(w)
        h = Held(w, kind='post', network='linkedin', text='The ledger portal is live Monday.')
        h.live.alive = False                                       # ...its turn over before his press
        got = json.loads(h.answer())
        assert 'done' not in got and got['review'] == h.rid, got
        assert f'rv{h.rid} waits for his press' in got['not_done'] and 'next turn' in got['next'], got
    finally: w.close()
