"""HIS WORDS START THE TASK (the owner, 2026-11-30, in his words, after his line on an Advisor idea opened a task on the idea's title:

    "it should have the advisor idea and then what i typed in"
    "we went through this 40 times"
    "yes lock it"

A task he starts from an item - an Advisor idea, an FYI (one, or a handful on one box), a report, a dashboard, a routine's run - opens with the
item first, then his exact words as his line; the agent hears the item, then his words. Never the item alone, never its title in his place. A
start from New's box is his words alone. Pinned through the routes his page posts (AssistantView.startOnItem: /api/concierge/propose, then
/api/operations/<id>/execute; New: /api/start), read off the chat's own list (/api/tasks/<id>/conversation) and the prompt the agent was
handed (its model's own input, not the store). No browser; the model is a stand-in that keeps what it was asked. The people are invented.

THIS FILE IS THE OWNER'S: no agent edits it, or tests/contract/LOCK, without his written OK (tests/test_contract_lock.py holds its hash).
A test here that fails is a broken product, never a test to adjust.
"""
import json, threading, time
from datetime import datetime
from unittest import mock

from fastapi.testclient import TestClient

from taskuary import browserview, capabilities, demo, funnel, general, llm, origin, server, terminal
from taskuary.store import MemoryStore

c = TestClient(server.app)
OWNER = {'X-Taskuary-Token': 'pytest-owner-token'}
IDEA = 'Give Finance an acceptance check for the ledger pilot'


class Brain:
    """The agent's model, stood in: every input kept. A turn that carries his words waits for the press to have been answered first - an answer
    that waited on the model would never come (`late` says so)."""
    def __init__(self): self.asked, self.answered, self.late = [], threading.Event(), []
    def __call__(self, system, user, **kw):
        self.asked.append(user)
        if 'his words' in user and not self.answered.wait(10): self.late.append(user)
        return 'On it.'


def _world(monkeypatch):
    s = MemoryStore(); demo.seed(s); funnel.invalidate()
    s.upsert_idea({'key': 'idea:pilot-check', 'kind': 'idea', 'sig': 'p', 'text': IDEA, 'action': {'suggest': 'Write the three checks Erin Blake signs off on.'}},
                  datetime.now().strftime('%Y-%m-%d %H:%M:%S'))
    # ...a routine's run: an agent routine's report, as its run files it
    sid = s.save_source({'Channel': 'report', 'Address': 'Weekly vendor watch', 'Owner': 'owner', 'Active': 1,
                         'ConfigJson': json.dumps({'type': 'agent', 'title': 'Weekly vendor watch', 'ai_prompt': 'Watch the vendors for price changes'})}, 'owner')
    m = s.add_message({'ExternalId': 'run-1', 'Channel': 'report', 'ConversationId': f'report:{sid}', 'SourceName': 'Weekly vendor watch',
                       'Subject': 'Weekly vendor watch - Payworth raised its price', 'FromName': 'Weekly vendor watch', 'SentAt': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
                       'BodyText': 'Payworth raised its per-seat price by 8% from January.', 'Status': 'feed'})
    s.add_route(m, None, 'feed', None, 'a report you set up', [], 'feed')
    brain = Brain()
    monkeypatch.setattr(general, 'provider_options', lambda store: [{'pick': 'connector:1', 'label': 'Northwind AI', 'model': '', 'type': 'openai'}])
    monkeypatch.setattr(general, 'default_pick', lambda store, task=None, level=True: 'connector:1')
    monkeypatch.setattr(llm, 'build_llm', lambda *a, **k: brain)
    monkeypatch.setattr(capabilities, 'has_ai', lambda *a, **k: True)          # ...the stand-in is the AI he connected
    monkeypatch.setattr(browserview, 'installed', lambda: False)
    monkeypatch.setattr(browserview, 'can_set_up', lambda: False)
    return s, brain


def _items(s):
    funnel.invalidate()
    xs = funnel.build(s, keep_surfaced=True)['items']
    fyis = [i for i in xs if i['kind'] == 'fyi' and i.get('mid') and not i.get('tid')]
    reports = [i for i in xs if i['kind'] == 'report' and i.get('mid')]
    routine = next(i for i in reports if (s.get_message(i['mid']) or {}).get('SourceName') == 'Weekly vendor watch')
    return {'idea': (next(i for i in xs if i['kind'] == 'idea'), []),
            'fyi': (fyis[0], []), 'fyi handful': (fyis[1], fyis[2:4]),
            'report': (next(i for i in reports if not i.get('dashboard') and i is not routine), []),
            'dashboard': (next(i for i in reports if i.get('dashboard')), []), 'routine run': (routine, [])}


def _material(s, it) -> list:
    "What of the item the agent must have read: its words as they came, a few lines of them."
    if it['kind'] == 'idea': return [IDEA]
    body = str(s.get_message(it['mid']).get('BodyText') or '')
    return [ln.strip()[:60] for ln in body.splitlines() if ln.strip()][:1]


def _heard(tid, prompt) -> str:
    "The agent's input as it reads it: a stranger's material sits in its file, read where the prompt points at it (origin.SEED_LINE)."
    f = origin.stranger_file_path(tid)
    return prompt.replace(str(f), f.read_text(encoding='utf-8')) if str(f) in prompt and f.exists() else prompt


def _first_turn(brain, words):
    end = time.time() + 15
    while not any(words in a for a in brain.asked) and time.time() < end: time.sleep(0.05)
    return next((a for a in brain.asked if words in a), '')


def test_his_words_start_every_task_from_any_item(monkeypatch):
    s, brain = _world(monkeypatch)
    try:
        with mock.patch.dict(terminal.SESSIONS, {}, clear=True), mock.patch.object(server, 'store', s), \
                mock.patch.object(terminal, 'live_sessions', return_value=[]):
            for kind, (it, also) in _items(s).items():
                brain.answered.clear()
                words, line = f"his words on the {kind}: what does this mean for the October close?", f"l-{kind.replace(' ', '-')}"
                # ...the two posts his Send makes, with his words, the name his page drew them by, and the handful's other lines beside them
                p = c.post('/api/concierge/propose', headers=OWNER, json={'verb': 'regular_agent', 'key': it['key'], 'table': True, 'exact': True, 'press': True,
                                                                         'text': words, 'line_id': line, 'also': [x['key'] for x in also]}).json()
                assert p.get('id'), (kind, p)
                r = c.post(f"/api/operations/{p['id']}/execute", headers=OWNER, json={'version': p['version']})
                brain.answered.set()
                assert r.status_code == 200 and r.json()['status'] == 'done', (kind, r.text)
                tid = r.json()['outcome']['taskId']
                # ...THE CHAT: the item first, then his exact words as his line - one line, his, under the name his page drew it by
                xs = c.get(f'/api/tasks/{tid}/conversation').json()['items']
                lines = [x for x in xs if x['kind'] == 'line']
                assert [(x['id'], x['text']) for x in lines] == [(line, words)], (kind, xs)
                at = xs.index(lines[0])
                assert any(x['kind'] == 'arrival' for x in xs[:at]), f'{kind}: nothing of the item stands above his line - {xs}'
                for x in also:
                    assert s.get_message(x['mid'])['TaskId'] == tid, f'{kind}: the handful\'s other lines are not the task\'s'
                # ...THE AGENT: the item, then his words - read off its model's own input
                heard = _heard(tid, _first_turn(brain, words))
                assert heard, f'{kind}: his words started no agent'
                for m in _material(s, it):
                    assert m in heard and heard.index(m) < heard.rindex(words), f'{kind}: the agent did not hear the item before his words - {heard[-2500:]}'
            # ...AND NEW'S BOX: his words alone, his line, and what the agent hears
            brain.answered.clear()
            words = 'his words in New: find a dentist near the office for Erin Blake'
            r = c.post('/api/start', headers=OWNER, json={'text': words})
            brain.answered.set()
            assert r.status_code == 200, r.text
            tid = r.json()['taskId']
            lines = [x for x in c.get(f'/api/tasks/{tid}/conversation').json()['items'] if x['kind'] == 'line']
            assert [x['text'] for x in lines][:1] == [words], lines
            assert words in _first_turn(brain, words), 'New: his words started no agent'
            # ...and no press waited on the model to answer
            assert not brain.late, f'a press waited on the agent\'s model before it answered: {brain.late[0][:300]}'
    finally:
        for t in list(terminal.SESSIONS.values()):
            try: t.close()
            except Exception: pass
