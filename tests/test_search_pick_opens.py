"""A SEARCH PICK OPENS WHAT WAS PICKED (a colleague, 2026-11-03: a hit clicked, the canvas showed "…" and then nothing, and the chat
said "I can't find that one - it may be older than what I keep" three times over). Search lists every message whatever became of it -
skipped at the first sync, filed, ignored, answered, sent, on a closed task - and the pick opens it by its id through railwalk.open,
which only knew the rows a rail would show. Every hit Search lists opens as itself, and never says it cannot be found."""
from datetime import datetime, timedelta
import pytest
from taskuary import concierge, funnel, general, railwalk, search, terminal
from taskuary.store import MemoryStore

def ago(**k): return (datetime.now() - timedelta(**k)).strftime('%Y-%m-%d %H:%M:%S')
GAIL = 'gail@northwind.example'

@pytest.fixture
def s(monkeypatch):
    s = MemoryStore(); s.set_setting('calendar_enabled', '0', 'test')
    monkeypatch.setattr(terminal, 'live_sessions', lambda tail=0: [])
    monkeypatch.setattr(funnel, '_agenda', lambda _s, **kw: [])
    funnel.invalidate(); yield s; funnel.invalidate(); s.close()

def mail(s, subj, **f):
    return s.add_message({'Channel': 'email', 'Subject': f'Lanyard {subj}', 'BodyText': f'About the lanyard order ({subj}).', 'FromName': 'Gail Moreno',
                          'FromEmail': GAIL, 'SourceName': 'alex@northwind.example', 'SentAt': ago(days=3), 'Direction': 'in',
                          'ConversationId': f'c-{subj}', 'ExternalId': f'x-{subj}', **f})

def shapes(s):
    tid = s.create_task({'Title': 'Lanyard order for the open day', 'Kind': 'general'}, 'owner')
    shut = s.create_task({'Title': 'Old badge reprint', 'Kind': 'general', 'Status': 'done'}, 'owner')
    src = s.save_source({'Channel': 'report', 'Address': 'Lanyard stock', 'Active': 1, 'ConfigJson': '{"title": "Lanyard stock"}'}, 't')
    m = {'fyi': mail(s, 'fyi', Status='filed'), 'read': mail(s, 'read', Status='filed'),
         'skipped': mail(s, 'skipped', Status='skipped', SentAt=ago(days=200)), 'history': mail(s, 'history', Status='history'),
         'ignored': mail(s, 'ignored', Status='ignored'),
         'sent': mail(s, 'sent', Status='context', Direction='out', FromName='Alex Doyle', FromEmail='alex@northwind.example'),
         'sent2': mail(s, 'sent2', Status='sent', Direction='out', FromName='Alex Doyle', FromEmail='alex@northwind.example'),
         'closed': mail(s, 'closed', Status='routed', TaskId=shut),
         'report': s.add_message({'Channel': 'report', 'Subject': 'Lanyard stock - 40 left', 'BodyText': 'Lanyard stock is low.', 'Status': 'feed',
                                  'SourceName': f'report:{src}', 'ConversationId': f'report:{src}', 'SentAt': ago(hours=2), 'ExternalId': 'r1'})}
    funnel.settle(s, f"msg:{m['read']}", 'surfaced', 'owner', read=True)
    return tid, m

def chat(s): return [l for l in concierge.history(s, general.dock_task(s, 'owner')[0]['TaskId']) if l.get('role') == 'assistant']


def test_every_hit_search_lists_opens_as_itself(s):
    tid, m = shapes(s)
    hits = search.everything(s, 'lanyard')['hits']
    by = {h['mid']: h for h in hits if h.get('mid')}
    assert set(m.values()) <= set(by), 'Search lists every shape'
    task = next(h for h in hits if h.get('type') == 'task' and h['tid'] == tid)
    out = railwalk.open(s, f"task:{task['tid']}")
    assert out['item'] and out['item'].get('tid') == tid
    bad = {}
    for name, mid in m.items():
        out = railwalk.open(s, f'msg:{mid}')                      # the key the page sends for a message hit (keyForRow)
        if (out.get('item') or {}).get('mid') != mid: bad[name] = (out.get('item') or {}).get('key') or out.get('say')
    assert not bad, f'picks that did not open what was picked: {bad}'
    assert not any("can't find" in (l.get('text') or l.get('content') or '') for l in chat(s))


def test_a_message_that_is_gone_says_so_once_and_never_as_cant_find(s):
    """A hit whose message was deleted between the search and the pick: one plain line, never the "older than what I keep" guess."""
    out = railwalk.open(s, 'msg:987654')
    assert out['item'] is None and "can't find" not in out['say'] and 'older than what I keep' not in out['say']
    railwalk.open(s, 'msg:987654')
    assert sum(out['say'] in (l.get('text') or l.get('content') or '') for l in chat(s)) == 1


def test_a_closed_hit_says_where_the_rail_brings_it_back_and_the_pick_builds_no_rail(s, monkeypatch):
    """THE SEARCH PICK OPENS AS A ROW CLICK DOES (the owner, 2026-12-11: "when you search and load task from search it takes a long time still to
    load the task and for it to show up on the rail"). A closed task picked comes back onto the rail (funnel.bring_back): its open built the
    whole rail twice for it, and the page, knowing no arrival for it, drew its row at the foot of Tasks to jump when the rail read landed. The
    hit says the arrival the rail places it by, and the pick answers off the rail already known - the rail read after it holds the same row."""
    shapes(s)
    shut = next(t['TaskId'] for t in s.list_tasks('done'))
    funnel.pile(s)                                                     # ...the rail as the page drew it
    hit = next(h for h in search.everything(s, 'badge reprint')['hits'] if h.get('tid') == shut)
    assert hit['arrived_at'], 'a closed hit says when it arrived'
    builds, real = [], funnel.build
    monkeypatch.setattr(funnel, 'build', lambda *a, **k: (k.get('keys') or builds.append(1), real(*a, **k))[1])
    out = railwalk.open(s, f'task:{shut}', back=True)
    assert out['item']['tid'] == shut and not builds, f'the pick built the whole rail {len(builds)} times'
    row = next(r for r in funnel.pile(s)['items'] if r.get('tid') == shut)
    assert s.get_task(shut)['Status'] == 'open'
    assert not row.get('brought') and not out['item'].get('closed')
    railwalk.next(s, out['item']['key'])
    assert any(r.get('tid') == shut for r in funnel.pile(s)['items'])


@pytest.mark.parametrize('status', ['done', 'dropped'])
def test_search_pick_then_immediate_next_keeps_task_open_without_typing(s, status):
    tid = s.create_task({'Title': 'Ledger adjustments', 'Kind': 'general'}, 'owner')
    s.add_comment(tid, 'owner', 'human', 'Keep this history')
    s.update_task(tid, {'Status': status}, 'owner')
    before = s.list_comments(tid, internal=True)
    funnel.pile(s)
    key = f'task:{tid}'
    opened = railwalk.open(s, key, back=True)
    assert opened['item']['tid'] == tid and not opened['item'].get('closed')
    assert not opened['walk']['reads']
    assert s.get_task(tid)['Status'] == 'open' and not s.get_task(tid)['ClosedAt']
    railwalk.next(s, opened['item']['key'])
    assert any(r.get('tid') == tid for r in funnel.pile(s)['items'])
    railwalk.open(s, key, back=True)
    assert s.get_task(tid)['Status'] == 'open'
    assert all(c in s.list_comments(tid, internal=True) for c in before)
    assert s._one("SELECT COUNT(*) n FROM audit WHERE EntityType='task' AND EntityId=? AND Action='reopen'", (tid,))['n'] == 1


def test_mixed_reopens_read_history_linearly(s, monkeypatch):
    reads = 0
    class Row(dict):
        def __getitem__(self, key):
            nonlocal reads
            reads += 1
            return super().__getitem__(key)

    # Explicit, current typed and legacy typed order, interleaved with unrelated rows.
    actions = ['reopen', 'chat', 'reopened', 'reopened_by_typing', 'chat', 'reopened',
               'reopened', 'chat', 'reopened_by_typing'] * 50
    rows = [Row(Id=i, Action=a, CreatedAt='now') for i, a in enumerate(actions, 1)]
    monkeypatch.setattr(s, '_rows', lambda sql, args: rows if "EntityType='task'" in sql else [])
    assert [p[0] for p in general.presses(s, 1)] == list(range(3, len(rows)+1, 9))
    assert reads < 12 * len(rows)


def test_search_reopen_has_one_line_and_one_agent_event_per_transition(s):
    from taskuary import chatlog
    tid = s.create_task({'Title': 'Invoice review', 'Kind': 'general'}, 'owner')
    for n in (1, 2):
        s.update_task(tid, {'Status': 'done'}, 'owner')
        funnel.invalidate()
        assert funnel.bring_back(s, f'task:{tid}')
        assert len([p for p in general.presses(s, tid) if p[2] == 'reopened it']) == n
        assert len(s._rows("SELECT Id FROM event WHERE TaskId=? AND Kind='press' AND json_extract(Body,'$.what')='reopened it'", (tid,))) == n
        assert len(s._rows("SELECT Id FROM chatlog WHERE TaskId=? AND Kind='press' AND json_extract(Body,'$.text')='You reopened it.'", (tid,))) == n
    # Recreate an already persisted duplicate like TQ-1381. Keep the audit intact.
    reason = s._one("SELECT Id FROM audit WHERE EntityType='task' AND EntityId=? AND Action='reopen' ORDER BY Id LIMIT 1", (tid,))
    chatlog.put(s, tid, 'press', f"p:{reason['Id']}", {'text': 'You reopened it.'})
    lines = [x for x in chatlog.read(s, tid)['items'] if x.get('text') == 'You reopened it.']
    assert len(lines) == 2
    assert all(x['id'] != f"p:{reason['Id']}" for x in lines)
