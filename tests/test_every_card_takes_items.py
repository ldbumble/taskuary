"""EVERY CARD TAKES `items`, EVERY CARD WITH WORDS TAKES `versions` (the owner, 2026-12-11: "cards and other cards don't have the option to use
multiple? i thought we added that always like multiple emails? every card should have that going forward." - locked rules 8 and 9).

Generated from the registry, so a write added tomorrow is covered the day it lands: every connection's write executor (reports.REGISTRY,
systemtools.writes) and every tool of Taskuary's own that raises a card (agenttools.TOOLS on propose's door). For each, through the real doors
(/api/mcp as every CLI calls it, his page's batch press), its far side stood in at its executor:

- its schema takes `items`; a call of three is ONE card listing three; nothing runs before his press;
- one press runs each item once; the call is answered once, with each item's own result; pressed twice does nothing;
- an item that fails is shown failed on its row, the others' results kept;
- `versions` on every card with words: he picks one, only it goes.
No browser, no model. Invented people only."""
import json, re, threading
from unittest import mock

import pytest

from taskuary import agenttools, apiwrites, bulkcard, docsync, reports, server, systemtools, verdicts
from tests.contract.test_five_deletes_are_one_card_one_press_contract import Held, OWNER, live, one_card, run, shaped
from test_agent_toolbox import hdr
from test_bulk_card import c, world
from test_systemtools import FILES, SHAPED, WRITES, _connected

CARD_TOOLS = sorted(n for n, t in agenttools.TOOLS.items() if t[0] == 'propose')
WORDY = sorted(n for n in CARD_TOOLS if agenttools.words_of(n))


# ── the schema: every write and every card tool takes `items`; every card with words takes `versions` ─────────────────────────────────────
@pytest.mark.parametrize('t', [*WRITES, *CARD_TOOLS])
def test_every_write_tool_takes_items(t):
    props = (agenttools.TOOLS[t][2] if t in agenttools.TOOLS else systemtools.spec(t)[1])['properties']
    assert props.get('items', {}).get('type') == 'array', f'{t} takes no `items`'


@pytest.mark.parametrize('t', WORDY)
def test_every_card_with_words_takes_versions(t):
    assert agenttools.TOOLS[t][2]['properties'].get('versions', {}).get('type') == 'array', f'{t} has words and takes no `versions`'


def test_the_card_tools_with_words_are_found_not_listed():
    "Read off each schema: a card tool with a words field is in WORDY - none named here by hand."
    assert {'propose', 'share', 'set_up_meeting', 'answer_invite'} <= set(WORDY), WORDY


# ── every connection's write: three items, one card, one press, one answer of three ──────────────────────────────────────────────────────
def _call(s, t):
    "Tool `t`'s call that works, its connection stood up on `s`: (its fields, the field each item varies)."
    cid, fields = _connected(s, t), [f for f, _, _ in docsync.tool_fields(systemtools.type_of(t))[1]]
    base = {**systemtools.back(t, docsync.system_call(t, cid, [f for f in fields if f not in FILES])),
            **{k: v for k, v in {**SHAPED, **({'item': '4412'} if reports.card_of(t) == 'monday' else {'id': 'northwind:/find'} if reports.card_of(t) == 'monid' else {})}.items() if k in fields}}
    own = [k for k in base if k not in ('connector_id', 'type')]
    # ...a listed API's write differs by what it sends: a method or path of its own making is refused before its card (apiwrites.NotAWrite)
    if systemtools.type_of(t) in {apiwrites.rtype(x) for x in apiwrites.types()} and isinstance(base.get('body'), dict): return {**base, 'path': re.sub(r'<[^>]*>', '12', base['path'])}, 'body'
    vary = next((k for k in own if k not in SHAPED and isinstance(base[k], str) and base[k].strip()), None) \
        or next((k for k in own if isinstance(base[k], str) and base[k].strip()), None) \
        or next((k for k in own if isinstance(base[k], int) and not isinstance(base[k], bool)), None)
    return base, vary


def _values(base, vary, n=3):
    "Each item's own value of the field it varies."
    v = base[vary]
    if isinstance(v, dict): return [{**v, 'note': f'part {i + 1}'} for i in range(n)]
    return [v + i + 1 if isinstance(v, int) else f'{v} {i + 1}' for i in range(n)]
def _items(base, vary): return [{vary: x} for x in _values(base, vary)]
def _mark(vary, x): return json.dumps({vary: x})[1:-1]           # ...how an item's own value reads in what its executor was handed


def _ran(bad=None):
    "A stand-in executor: each run kept; the run handed `bad` fails as the system would."
    ran = []
    def ex(cfg):
        if bad and bad in json.dumps(cfg, default=str): raise RuntimeError('the far side refused it: record locked')
        ran.append(cfg); return 'done', f'Id {len(ran)}'
    return ran, ex


def run_again(s, key):
    "His second press, once the first has finished: a press while it still runs only answers how it stands (bulkcard.run)."
    assert until(lambda: bulkcard.state(s, key)['state'] not in ('running', 'cancelling'), 5), 'first press still running'
    return run(key)


@pytest.mark.parametrize('t', [t for t in WRITES if t in systemtools.types()])
def test_three_items_are_one_card_one_press_one_answer_of_three(t):
    s, tid = world()
    with live(s, tid), mock.patch.object(reports, 'resolve_cfg', side_effect=lambda st, cfg: dict(cfg)):
        base, vary = _call(s, t)
        if not vary: pytest.skip(f'{t} has no field an item can vary')
        ran, ex = _ran()
        with mock.patch.dict(reports.REGISTRY, {systemtools.type_of(t): ex}):
            call = Held(s, tid, t, {**{k: v for k, v in base.items() if k != vary}, 'items': _items(base, vary)})
            rows = call.rows(3)
            key = one_card(s, tid, rows)
            assert ran == [], 'nothing runs before his press'
            assert run(key).status_code == 200                                   # ...his ONE press
            got = call.answer()
            assert run_again(s, key).status_code == 409, 'pressed twice does nothing'
    assert len(ran) == 3 and all(sum(_mark(vary, x) in json.dumps(r, default=str) for r in ran) == 1 for x in _values(base, vary)), 'each item ran once'
    res = shaped(got, 3)
    assert got.get('done') == '3 of 3 done' and all(x.get('done') for x in res), got


@pytest.mark.parametrize('t', [t for t in WRITES if t in systemtools.types()])
def test_a_failed_item_is_failed_on_its_row_and_the_others_results_stand(t):
    s, tid = world()
    with live(s, tid), mock.patch.object(reports, 'resolve_cfg', side_effect=lambda st, cfg: dict(cfg)):
        base, vary = _call(s, t)
        if not vary: pytest.skip(f'{t} has no field an item can vary')
        ran, ex = _ran(bad=_mark(vary, _values(base, vary)[1]))
        with mock.patch.dict(reports.REGISTRY, {systemtools.type_of(t): ex}):
            call = Held(s, tid, t, {**{k: v for k, v in base.items() if k != vary}, 'items': _items(base, vary)})
            key = one_card(s, tid, call.rows(3))
            assert run(key).status_code == 200
            got = call.answer()
    res = shaped(got, 3)
    assert [bool(x.get('done')) for x in res] == [True, False, True] and 'record locked' in res[1]['not_done'], got
    went = until(lambda: all(w := [r['Went'] for r in bulkcard.rows(s, key)]) and w, 5) or [r['Went'] for r in bulkcard.rows(s, key)]
    assert went[0] == went[2] == bulkcard.OK and 'record locked' in went[1], 'the card shows the failed row failed, the others done'
    assert bulkcard.state(s, key)['done'] == 2 and bulkcard.state(s, key)['failed'] == 1


# ── every card of Taskuary's own: each tool, and each kind of `propose`, the same three-and-one ───────────────────────────────────────────
from contextlib import ExitStack
from taskuary import calwrite, outbound, shellgate
from tests.waiting import until
from test_calendar_write import BUSY, ERIN, Fake, arrive, outlook_store

KINDS = sorted(agenttools.KINDS)
PEOPLE = ['erin@northwind.example', 'gail@northwind.example', 'ray@northwind.example']


class Case:
    "One card tool's (or kind's) call of three: its world, its call, the stand-in its press reaches, and what that stand-in kept per item."
    def __init__(self, tool, args, items=None, world=None, stubs=(), ran=None):
        self.tool, self.args, self._items, self.world, self.stubs, self.ran = tool, args, items, world, stubs, ran
    @property
    def items(self): return self._items() if callable(self._items) else self._items


def _sent():
    sent = []
    return sent, [mock.patch.object(outbound, 'send_out', lambda *a, **k: sent.append(k.get('to')) or {'channel': 'email', 'to': k.get('to') or []}),
                  mock.patch.object(outbound, 'send_email', lambda st, to, *a, **k: sent.append(to) or {'channel': 'email', 'to': to, 'cc': [], 'bcc': []}),
                  mock.patch.object(outbound, 'send_block', lambda *a, **k: '')]


def _email():
    sent, stubs = _sent()
    return Case('propose', {'kind': 'email', 'subject': 'The Q4 numbers', 'text': 'Hello - the Q4 numbers are in. Alex'},
                [{'to': [p]} for p in PEOPLE], stubs=stubs, ran=sent)


def _command(tmp):
    ran = []
    def runner(argv, cwd, tid, command='', env=None): ran.append(command); return 0, 'ok', None
    return Case('propose', {'kind': 'command', 'cwd': str(tmp)}, [{'text': f'echo export-{i}'} for i in range(1, 4)],
                world=lambda: world('coding'), stubs=[mock.patch.object(shellgate.serve, 'run', runner)], ran=ran)


def _system():
    from test_bulk_card import GitHub, REPO
    from taskuary import github
    gh = GitHub()
    return Case('propose', {'kind': 'system', 'type': 'github_close', 'repo': REPO, 'reason': 'not_planned'}, [{'number': n} for n in (1, 2, 3)],
                stubs=[mock.patch.object(github.requests, 'patch', gh.patch)], ran=gh.closed)


def _meeting():
    g = Fake()
    def made(): return [c for c in g.calls if c[0] == 'POST']
    return Case('set_up_meeting', {'minutes': 30, 'note': 'Walking the numbers.', 'with': [ERIN]},
                [{'title': f'Q4 review, part {i}'} for i in range(1, 4)], world=_calendar,
                stubs=[mock.patch.object(calwrite, 'busy', return_value=BUSY), mock.patch.object(calwrite, 'their_busy', return_value=([], [ERIN], [])),
                       mock.patch.object(calwrite, 'requests', g), mock.patch('taskuary.channels.graph_token', return_value='tok')], ran=_Calls(made))


class _Calls(list):
    "What a stand-in kept, read when asked (its calls filtered)."
    def __init__(self, f): super().__init__(); self.f = f
    def __len__(self): return len(self.f())
    def __iter__(self): return iter(self.f())
    def __eq__(self, o): return self.f() == o


def _calendar():
    s = outlook_store(); tid = s.create_task({'Title': 'Plan the Q4 review', 'Kind': 'general', 'Status': 'open', 'OriginBase': 'owner'}, 'owner')
    return s, tid


def _share():
    sent, stubs = _sent()
    def w():
        s, tid = world()
        sid = s.save_source({'Channel': 'report', 'Address': 'Vendor spend, weekly', 'Active': 1,
                             'ConfigJson': json.dumps({'type': 'dashboard', 'title': 'Vendor spend, weekly'})}, 'agent')
        Case.report = sid
        return s, tid
    return Case('share', {'text': 'Vendor spend is a dashboard now.', 'via': 'email'}, [{'to': p} for p in PEOPLE], world=w, stubs=stubs, ran=sent)


CASES = {'propose:email': _email, 'propose:command': _command, 'propose:system': _system, 'set_up_meeting': _meeting, 'share': _share}


@pytest.mark.parametrize('case', CASES)
def test_three_items_of_a_card_of_his_own_are_one_card_one_press_one_answer(case, tmp_path):
    k = CASES[case](tmp_path) if case == 'propose:command' else CASES[case]()
    s, tid = (k.world or world)()
    args = {**k.args, **({'report': Case.report} if k.tool == 'share' else {})}
    items = k.items
    with live(s, tid), ExitStack() as st:
        for p in k.stubs: st.enter_context(p)
        call = Held(s, tid, k.tool, {**args, 'items': items})
        key = one_card(s, tid, call.rows(3))
        assert len(k.ran) == 0, 'nothing runs before his press'
        assert run(key).status_code == 200
        got = call.answer()
        assert run_again(s, key).status_code == 409, 'pressed twice does nothing'
        assert len(k.ran) == 3, f'each item once: {k.ran}'
    assert got.get('done') == '3 of 3 done' and all(x.get('done') for x in shaped(got, 3)), got


def _setting():
    from taskuary import server as srv
    names = ['poll_minutes', 'funnel_hours', 'funnel_max']
    vals = ['7', '6', '9']
    return Case('propose', {'kind': 'setting'}, [{'changes': [{'name': n, 'value': v}]} for n, v in zip(names, vals)],
                ran=_Calls(lambda: [n for n, v in zip(names, vals) if srv.store.get_setting(n) == v]))


def _forget():
    from taskuary import memory
    lines = [f'You told them you would send report {i}' for i in (1, 2, 3)]
    def w():
        s, tid = world()
        for i, t in enumerate(lines): memory.infer(s, t, f'report {i}', ev=[f'rv{i + 1}'], confirmed=True)
        Case.mem = s; return s, tid
    return Case('propose', {'kind': 'forget'}, [{'memories': [t]} for t in lines], world=w,
                ran=_Calls(lambda: [t for t in lines if t not in {r['Text'] for r in memory.in_use(Case.mem)}]))


def _routine():
    from taskuary import server as srv
    return Case('propose', {'kind': 'routine', 'text': 'Read the ledger export and list what changed.'},
                [{'routine': f'Ledger watch {i}'} for i in range(1, 4)],
                ran=_Calls(lambda: [r for r in srv.store._rows("SELECT * FROM source WHERE Channel='report'") if 'Ledger watch' in str(r.get('Address'))]))


def _break_out():
    from taskuary import server as srv
    return Case('propose', {'kind': 'break_out', 'summary': 'A part of its own.'}, world=_mailed,
                items=lambda: [{'title': f'Vendor follow-up {i}', 'messages': [m]} for i, m in enumerate(Case.mids, 1)],
                ran=_Calls(lambda: [t for t in srv.store._rows('SELECT Title FROM task') if 'Vendor follow-up' in str(t['Title'])]))


def _mailed():
    "A task with three mails on it, from three people: Case.mids."
    s, tid = world()
    Case.mids = [s.add_message({'TaskId': tid, 'ExternalId': f'r{i}', 'ConversationId': f'conv-{i}', 'Channel': 'email', 'SourceName': 'alex@northwind.example',
                                    'FromName': n, 'FromEmail': p, 'Subject': f'Question {i}', 'BodyText': f'Is export {i} ready?', 'Status': 'routed',
                                    'SentAt': f'2026-12-11 09:0{i}:00'}) for i, (n, p) in enumerate(zip(['Erin Blake', 'Gail Moreno', 'Ray Colton'], PEOPLE), 1)]
    return s, tid


def _reply():
    sent, stubs = _sent()
    return Case('propose', {'kind': 'reply'}, world=_mailed, stubs=stubs, ran=sent,
                items=lambda: [{'answers': m, 'text': f'Yes - export {i} is ready. Alex'} for i, m in enumerate(Case.mids, 1)])


def _post():
    ran, ex = _ran()
    def w():
        s, tid = world(); _connected(s, 'x_post'); return s, tid
    return Case('propose', {'kind': 'post', 'network': 'x'}, [{'text': f'Q4 numbers, part {i}.'} for i in range(1, 4)], world=w,
                stubs=[mock.patch.dict(reports.REGISTRY, {'x_post': ex}), mock.patch.object(reports, 'resolve_cfg', side_effect=lambda st, cfg: dict(cfg))], ran=ran)


CASES.update({'propose:setting': _setting, 'propose:forget': _forget, 'propose:routine': _routine, 'propose:break_out': _break_out, 'propose:reply': _reply,
              'propose:post': _post})


def test_items_that_take_each_other_back_are_refused_whole_never_one_card_answered_as_three():
    "Three answers to the one invite of a task: each would take the one before it off. Nothing stands, and the agent hears why and the way on."
    s = outlook_store(); tid = arrive(s)['task_id']
    with live(s, tid), mock.patch.object(calwrite, 'busy', return_value=BUSY), mock.patch.object(calwrite, 'requests', Fake()):
        r = c.post(f'/api/mcp?task={tid}', headers=hdr(tid), json={'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call', 'params': {
            'name': 'answer_invite', 'arguments': {'items': [{'answer': 'accept'}, {'answer': 'decline'}, {'answer': 'accept', 'note': 'See you then.'}]}}}).json()['result']
    said = r['content'][0]['text']
    assert r['isError'] and 'nothing was raised' in said and 'took it back' in said and '`versions`' in said, said
    assert not s._rows("SELECT 1 AS x FROM review WHERE TaskId=? AND Status='pending'", (tid,)), 'no card stands for a set refused'


# ── `versions`: one card with words several ways; his pick, and only it, goes ──────────────────────────────────────────────────────────────
SHORT, LONG = 'Q4 is in - see you Thursday.', 'The Q4 numbers are in, ahead of plan; I will walk them through on Thursday.'


def _v_email():
    sent = []
    keep = lambda *a, **k: sent.append(json.dumps([a[1:], k], default=str)) or {'channel': 'email', 'to': k.get('to') or (a[1] if len(a) > 1 else []), 'cc': [], 'bcc': []}
    stubs = [mock.patch.object(outbound, 'send_out', keep), mock.patch.object(outbound, 'send_email', keep), mock.patch.object(outbound, 'send_block', lambda *a, **k: '')]
    return Case('propose', {'kind': 'email', 'to': [PEOPLE[0]], 'subject': 'Q4'}, stubs=stubs, ran=sent)


def _v_share():
    k = _v_email(); w = _share().world
    return Case('share', {'to': PEOPLE[0], 'via': 'email'}, world=w, stubs=k.stubs, ran=k.ran)


def _v_meeting():
    g = Fake()
    return Case('set_up_meeting', {'minutes': 30, 'with': [ERIN], 'title': 'Q4 review'}, world=_calendar,
                stubs=[mock.patch.object(calwrite, 'busy', return_value=BUSY), mock.patch.object(calwrite, 'their_busy', return_value=([], [ERIN], [])),
                       mock.patch.object(calwrite, 'requests', g), mock.patch('taskuary.channels.graph_token', return_value='tok')],
                ran=_Calls(lambda: [x for c in g.calls if c[0] == 'POST' for x in (SHORT, LONG) if x in json.dumps(c[2], default=str)]))


def _v_invite():
    g = Fake()
    return Case('answer_invite', {'answer': 'accept'}, world=lambda: (lambda s: (s, arrive(s)['task_id']))(outlook_store()),
                stubs=[mock.patch.object(calwrite, 'busy', return_value=BUSY), mock.patch.object(calwrite, 'requests', g),
                       mock.patch('taskuary.channels.graph_token', return_value='tok')],
                ran=_Calls(lambda: [x for c in g.calls for x in (SHORT, LONG) if x in json.dumps(c[2], default=str)]))


def _v_post():
    ran, ex = [], None
    def ex(cfg): ran.append(cfg.get('text')); return 'done', 'Id 1'
    def w():
        s, tid = world(); _connected(s, 'x_post'); return s, tid
    return Case('propose', {'kind': 'post', 'network': 'x'}, world=w, ran=ran,
                stubs=[mock.patch.dict(reports.REGISTRY, {'x_post': ex}), mock.patch.object(reports, 'resolve_cfg', side_effect=lambda st, cfg: dict(cfg))])


VCASES = {'propose:email': _v_email, 'propose:post': _v_post, 'share': _v_share, 'set_up_meeting': _v_meeting, 'answer_invite': _v_invite}


@pytest.mark.parametrize('case', VCASES)
def test_versions_are_one_card_and_only_his_pick_goes(case):
    k = VCASES[case](); s, tid = (k.world or world)()
    args = {**k.args, **({'report': Case.report} if k.tool == 'share' else {})}
    with live(s, tid), ExitStack() as st:
        for p in k.stubs: st.enter_context(p)
        call = Held(s, tid, k.tool, {**args, 'versions': [{'label': 'Short', 'text': SHORT}, {'label': 'Long', 'text': LONG}]})
        [rv] = call.rows(1)
        rv = until(lambda: (r := s.get_review(rv['ReviewId'])) and r['Versions'] and r, 5) or rv
        assert [v['text'] for v in json.loads(rv['Versions'])] == [SHORT, LONG], 'one card, both versions on it for his pick'
        shown = json.loads(rv['DraftText']) if rv['Kind'] == 'action' else None
        body = {'verb': 'approve', 'final_text': LONG, **({'shown': shown} if shown else {})}
        assert c.post(f"/api/reviews/{rv['ReviewId']}/decide", headers=OWNER, json=body).status_code == 200      # ...he picked Long
        call.answer()
    went = ' '.join(map(str, k.ran))
    assert LONG in went and SHORT not in went, f'only his pick goes: {k.ran}'


# ── the cover: a card tool, a kind of `propose` or a card with words added tomorrow fails here until it is driven above ────────────────────
NOT_DRIVEN = {'git': "its press needs a checkout and a code host; its `items` ride the same _many and bulkcard.run as `command`'s"}


def test_every_card_tool_every_kind_and_every_card_with_words_is_driven_here():
    driven = {k.split(':')[0] for k in CASES} | {'answer_invite'}      # ...one invite takes one answer: its items refused whole (above)
    assert set(CARD_TOOLS) <= driven, set(CARD_TOOLS) - driven
    assert set(KINDS) - {k.split(':')[1] for k in CASES if ':' in k} <= set(NOT_DRIVEN), 'a kind of propose with no three-items case'
    assert set(WORDY) <= {k.split(':')[0] for k in VCASES}, set(WORDY) - {k.split(':')[0] for k in VCASES}


# ── a write that is one by what its call says (AWS, Azure, every SQL card): `items` too, and a set of only reads is no card ──────────────────
from taskuary import calwrite, scopes
from tests.waiting import stays
from test_calendar_write import BUSY, ERIN, INVITE, Fake, R, arrive, outlook_store

BY_CALL = sorted(t for t in systemtools.types() if systemtools.can_write(t) and not systemtools.writes(t))
WRITE_SAYS = {'method': 'POST', 'operation': 'terminate_instances', 'service': 'ec2', 'db': 'books.db'}
SKIP_FIELDS = {'headers', 'path_expr', 'max_rows', 'body', 'region', 'path'}


class Far:
    "A connection's far side: each run kept, the `refuses`th one refused as a provider would refuse it."
    def __init__(self, refuses=2): self.ran, self.refuses = [], refuses
    def __call__(self, cfg):
        self.ran.append(cfg)
        if len(self.ran) == self.refuses: raise RuntimeError('the provider refused this one')
        return 'Done', f'ran {len(self.ran)}'


def _by_call_item(t, i) -> dict:
    "Item `i` of tool `t`, a write by what it says: each field from its own kind, distinct from the others."
    one = lambda k, kind: WRITE_SAYS[k] if k in WRITE_SAYS else f'UPDATE vendor SET note = {i + 1}' if k == 'query' else f'item {i + 1}' if kind == 'text' else i + 1
    return {k: {'InstanceIds': [f'i-{i + 1}']} if k == 'params' else one(k, kind) for k, kind, _ in docsync.tool_fields(t)[1]
            if k not in SKIP_FIELDS and (kind in ('text', 'number') or k == 'params')}


def test_the_writes_by_what_their_call_says_are_found():
    assert {'aws', 'azure', 'postgresql', 'sqlite', 'mssql'} <= set(BY_CALL), BY_CALL


@pytest.mark.parametrize('t', BY_CALL)
def test_a_write_by_what_its_call_says_takes_items_and_three_are_one_card_one_press_one_answer(t):
    assert systemtools.spec(t)[1]['properties'].get('items', {}).get('type') == 'array', f'{t} takes no `items`'
    s, tid = world(); cid = _connected(s, t); far = Far()
    its = [_by_call_item(t, i) for i in range(3)]          # ...read off its executor's own fields, before the far side stands in for it
    with mock.patch.dict(reports.REGISTRY, {t: far}), mock.patch.object(reports, 'resolve_cfg', side_effect=lambda st, cfg: dict(cfg)), live(s, tid):
        call = Held(s, tid, t, {'connector_id': cid, 'items': its})
        rows = call.rows(3); key = one_card(s, tid, rows)
        assert far.ran == [] and run(key).status_code == 200
        got = call.answer()
        assert run_again(s, key).status_code == 409 and stays(lambda: len(far.ran) == 3), 'pressed twice, each ran once'
    assert [bool(r.get('done')) for r in shaped(got, 3)] == [True, False, True] and got['done'] == '2 of 3 done', got
    assert [bulkcard.rows(s, key)[i]['Went'] == bulkcard.OK for i in range(3)] == [True, False, True], 'the failed one is failed on its row'


def test_a_set_of_only_reads_on_a_tool_that_writes_by_its_call_runs_with_no_card():
    "A call whose own words say it reads (an Azure GET) is a read, items or not: run, answered, no card (rule 9)."
    s, tid = world(); cid = _connected(s, 'azure'); far = Far(refuses=0)
    with mock.patch.dict(reports.REGISTRY, {'azure': far}), mock.patch.object(reports, 'resolve_cfg', side_effect=lambda st, cfg: dict(cfg)), live(s, tid):
        r = c.post(f'/api/mcp?task={tid}', headers=hdr(tid), json={'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call', 'params': {
            'name': 'azure', 'arguments': {'connector_id': cid, 'items': [{'path': f'/subscriptions/s{i}', 'method': 'GET'} for i in range(3)]}}}).json()['result']
    assert not r['isError'], r
    assert len(far.ran) == 3 and not s._rows('SELECT 1 AS x FROM review WHERE TaskId=?', (tid,))


def test_a_call_that_writes_by_what_it_says_is_never_told_it_only_read():
    "The one decider a late or failed call's answer reads (agenttools.reads): an Azure POST or a SQL UPDATE changed something; a GET did not."
    assert not agenttools.reads('azure', {'method': 'POST', 'path': '/subscriptions/s1'}) and agenttools.reads('azure', {'method': 'GET', 'path': '/subscriptions/s1'})
    assert not agenttools.reads('postgresql', {'query': 'UPDATE vendor SET note = 1'}) and agenttools.reads('postgresql', {'query': 'SELECT 1'})
    assert not agenttools.reads('run_system', {'type': 'azure', 'method': 'DELETE'}) and not agenttools.reads('github_close')


def test_run_system_takes_items_by_type_and_they_are_one_card():
    s, tid = world(); cid = _connected(s, 'github_close'); far = Far(refuses=0)
    with mock.patch.dict(reports.REGISTRY, {'github_close': far}), live(s, tid):
        call = Held(s, tid, 'run_system', {'type': 'github_close', 'connector_id': cid, 'repo': 'northwind/ledger', 'items': [{'number': n} for n in (1, 2, 3)]})
        one_card(s, tid, call.rows(3))
        assert agenttools.TOOLS['run_system'][2]['properties']['items']['type'] == 'array' and far.ran == []


# ── a connection's act with a box takes its words several ways; his pick is what goes ────────────────────────────────────────────────────
def test_versions_on_a_connections_card_are_one_card_and_only_his_pick_goes():
    s, tid = world(); cid = _connected(s, 'jira_comment'); far = Far(refuses=0)
    assert systemtools.spec('jira_comment')[1]['properties']['versions']['type'] == 'array'
    with mock.patch.dict(reports.REGISTRY, {'jira_comment': far}), mock.patch.object(reports, 'resolve_cfg', side_effect=lambda st, cfg: dict(cfg)), live(s, tid):
        call = Held(s, tid, 'jira_comment', {'connector_id': cid, 'item': 'NW-7', 'versions': [{'label': 'Short', 'text': 'Done.'}, {'label': 'Long', 'text': 'Done - shipped Friday.'}]})
        [rv] = call.rows(1)
        rv = until(lambda: (r := s.get_review(rv['ReviewId'])) and r['Versions'] and r, 5) or rv
        assert [v['text'] for v in json.loads(rv['Versions'])] == ['Done.', 'Done - shipped Friday.'] and json.loads(rv['DraftText'])['body'] == 'Done.'
        assert verdicts.decide(s, rv, 'approve', 'Done - shipped Friday.', actor='owner')['ok']     # ...his pick, the box's words
        call.answer()
    assert [x['body'] for x in far.ran] == ['Done - shipped Friday.'], 'only his pick went'


# ── answers to several invites on one task: `answers` names each, and they are one card ──────────────────────────────────────────────────
def test_answers_to_three_invites_are_one_card_one_press_one_answer_of_three():
    class Calendar(Fake):
        def _go(self, method, url, **kw):
            if method == 'GET': return R(200, {'value': []})
            self.calls.append((method, url, kw)); return R(202, {})
    s = outlook_store(); tid = arrive(s)['task_id']; g = Calendar()
    for i in (2, 3):
        t2 = arrive(s, {**INVITE, 'event_id': f'ev-{i}', 'ical_uid': f'uid-{i}', 'subject': f'Sync {i}'})['task_id']
        s._exec('UPDATE message SET TaskId=? WHERE TaskId=?', (tid, t2))
    mids = [r['MessageId'] for r in s._rows('SELECT MessageId FROM message WHERE TaskId=? ORDER BY MessageId', (tid,))]
    with mock.patch.object(calwrite, 'busy', return_value=BUSY), mock.patch.object(calwrite, 'requests', g), \
            mock.patch('taskuary.channels.graph_token', return_value='tok'), live(s, tid):
        call = Held(s, tid, 'answer_invite', {'answer': 'accept', 'items': [{'answers': m, 'note': f'See you {i}.'} for i, m in enumerate(mids)]})
        key = one_card(s, tid, call.rows(3))
        assert g.calls == [] and run(key).status_code == 200
        got = call.answer()
        assert run_again(s, key).status_code == 409
    assert len(g.calls) == 3 and all(x.get('done') for x in shaped(got, 3)), (g.calls, got)
