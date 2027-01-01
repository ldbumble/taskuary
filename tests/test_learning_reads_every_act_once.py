"""EVERY ACT OF THE OWNER'S IS READ ONCE AND COUNTS ONCE, AND ONLY WHAT IS KEY IS KEPT (the learning audit, 2026-12-22). Each test is one
fault the audit reproduced: acts skipped behind the clock, one decision counted three times, a citation the model made up, an answer that
could not be read taken for success, an Undo that left a line down. Invented Northwind people only."""
import json, re
from datetime import datetime, timedelta
from unittest import mock
from taskuary import episodes, general, learning, memory
from taskuary.store import MemoryStore
from taskuary.testing import Factory

ERIN = 'erin@northwind.example'


def _ago(**k): return (datetime.now() - timedelta(**k)).strftime('%Y-%m-%d %H:%M:%S')


def _store():
    s = MemoryStore(); s.set_setting('owner_email', 'alex@northwind.example', 'test')
    return s


def _said(s, words, actor='owner', kind=None, task=None):
    "One line in a chat of its own task, as an evidence id."
    t = task or s.create_task({'Title': f'Chat {words[:20]}', 'Status': 'open', 'Kind': 'general'}, 'owner')
    s.add_comment(t, actor, kind or general.USER_TYPE, words)
    return f"say{s._one('SELECT MAX(CommentId) n FROM comment')['n']}"


def _ids(user): return re.findall(r'(?m)^((?:say|msg|rv|task|fs|sv|idea)\d+) \d{4}-', user)
def _lines(*ls, against=()): return json.dumps({'lines': list(ls), 'against': list(against)})
def _line(subject, ev, text='You want exports checked against the live figures', **k): return {'subject': subject, 'text': text, 'without': 'It would send unchecked figures', 'ev': ev, **k}


def test_what_does_not_fit_one_batch_is_read_by_the_next():
    s = _store()
    ids = {_said(s, f'Correction {i} ' + 'on how the export is laid out ' * 5) for i in range(200)}
    read = []
    def llm(system, user, **k): read.append(_ids(user)); return _lines()
    while learning.unread(s): assert learning.reflect(s, llm)
    got = [i for b in read for i in b]
    assert set(got) == ids and len(got) == len(ids), 'each read, and read once'


def test_what_is_left_over_is_owed_a_reading_however_few():
    s = _store()
    for i in range(learning.ASKS * episodes.CAP_N + 3): _said(s, f'Word {i}')
    assert learning.reflect(s, lambda *a, **k: _lines()) and len(learning.unread(s)) == 3
    s.set_setting('learn_last_reflect', _ago(days=1), 'test')
    with mock.patch.object(learning, '_llm', lambda st, llm=None: lambda *a, **k: _lines()): assert learning.reflect_if_due(s)
    assert not learning.unread(s)


def test_an_answer_that_cannot_be_read_loses_nothing_and_one_bad_act_never_blocks_the_rest():
    s = _store()
    ids = [_said(s, f'Word {i}') for i in range(9)]
    for bad in ('not json', '', '{}'):
        assert not learning.reflect(s, lambda *a, **k: bad), 'nothing was read'
        assert len(learning.unread(s)) >= 8, 'and nothing but an act it failed on alone was put aside'
        s._exec('DELETE FROM learned_act'); s.set_setting('learn_batch', '', 'test')
    poison, read = ids[4], []
    def llm(system, user, **k):
        got = _ids(user)
        if poison in got: return 'sorry, I cannot'
        read.extend(got); return _lines()
    for _ in range(12):
        if not learning.unread(s): break
        learning.reflect(s, llm)
    assert sorted(read) == sorted(i for i in ids if i != poison)
    assert [r['Act'].split('@')[0] for r in s._rows("SELECT Act FROM learned_act WHERE State='aside'")] == [poison]


def test_a_provider_that_is_down_costs_one_call_and_loses_nothing():
    s, asked = _store(), []
    _said(s, 'One'); _said(s, 'Two')
    def down(*a, **k): asked.append(1); raise TimeoutError('no answer')
    assert not learning.reflect(s, down) and len(asked) == 1 and len(learning.unread(s)) == 2


def test_a_late_reply_a_late_put_off_and_mail_synced_late_are_all_read():
    s = _store(); f = Factory(s)
    _said(s, 'Something'); assert learning.reflect(s, lambda *a, **k: _lines())
    old = f.message(task_id=f.task(title='Seat count'), subject='Seat count', from_email=ERIN, conversation_id='email:seat', sent_at=_ago(days=12))
    f.message(subject='Re: Seat count', from_email='alex@northwind.example', direction='out', conversation_id='email:seat', sent_at=_ago(minutes=1), status='sent')
    put = f.task(title='Renewal'); f.message(task_id=put, subject='Renewal', from_email='renewals@vendor.example', conversation_id='email:ren', sent_at=_ago(days=20))
    s._exec('UPDATE task SET CreatedAt=?, RemindAt=? WHERE TaskId=?', (_ago(days=20), _ago(days=-3), put))
    s.set_funnel_state(f'task:{put}', 'later', 'owner', until=_ago(days=-3))
    synced = f.message(task_id=f.task(title='Badge'), subject='Badge', from_email=ERIN, conversation_id='email:badge', sent_at=_ago(days=3))
    f.message(subject='Re: Badge', from_email='alex@northwind.example', direction='out', conversation_id='email:badge', sent_at=_ago(days=2), status='sent')
    assert {f'msg{old}', f'fs{put}', f'msg{synced}'} <= {e[0] for e in learning.unread(s)}


def test_what_was_passed_before_this_record_was_kept_is_not_read_again():
    s = _store(); before = _said(s, 'Before')
    s._exec('UPDATE comment SET CreatedAt=?', (_ago(days=2),)); s.set_setting('learn_last_reflect', _ago(days=1), 'test')
    after = _said(s, 'After')
    assert [e[0] for e in learning.unread(s)] == [after] and before


def test_a_reply_its_draft_and_a_word_to_its_agent_are_one_decision():
    s = _store(); f = Factory(s)
    t = f.task(title='Export'); m = f.message(task_id=t, subject='Export', from_email=ERIN)
    rv = s.add_review({'TaskId': t, 'MessageId': m, 'Kind': 'reply', 'Status': 'edited', 'DraftText': 'a', 'FinalText': 'b'})
    one = [f'msg{m}', f'rv{rv}', _said(s, 'Shorter', task=t), f'task{t}']
    got = memory.infer(s, 'You keep replies short', 'reply length', one)
    assert got['N'] == 1 and not got['Confirmed']
    more = [_said(s, f'Shorter {i}') for i in range(2)]
    assert memory.infer(s, 'You keep replies short', 'reply length', more)['Confirmed'], 'three pieces of work do'


def test_words_in_the_assistants_own_chat_are_each_their_own():
    s = _store(); dock = general.dock_task(s)[0]['TaskId']
    assert len(memory.distinct(s, [_said(s, f'Word {i}', task=dock) for i in range(3)])) == 3


def test_a_line_rests_only_on_acts_that_were_in_the_batch():
    s = _store()
    agents = [_said(s, f'I think he likes this {i}', actor='assistant', kind=general.ASSISTANT_TYPE) for i in range(3)]
    his = [_said(s, f'Word {i}') for i in range(2)]
    assert learning.reflect(s, lambda *a, **k: _lines(_line('checks', agents), _line('made up', ['say9001', 'say9002']), _line('real', his, text='You check figures live')))
    assert [r['Subject'] for r in memory.rows(s, memory.INFERRED)] == ['real']


def test_one_act_against_a_line_counts_once_by_every_road_and_undo_puts_it_back():
    for n in (1, 3, 4):
        s = _store()
        line = memory.infer(s, 'You check figures live', 'checks', [_said(s, f'Yes {i}') for i in range(n)])
        no = _said(s, 'Not this time')
        learning.reflect(s, lambda *a, **k: _lines(against=[{'subject': 'checks', 'ev': [no]}] * 3))
        learning.learn_from(s, 'He went against it', no, llm=lambda *a, **k: json.dumps({'line': '', 'against': 'checks', 'lines': []}))
        assert memory.get(s, line['key'])['N'] == n - 1, 'once, though named four times'
        for _ in range(2): learning.untaught(s, no)
        now = memory.get(s, line['key'])
        assert (now['N'], now['Status'], now['Confirmed']) == (n, 'live', line['Confirmed']), 'as it was, and only once'


def test_undo_never_revives_what_he_called_wrong():
    s = _store(); line = memory.infer(s, 'You check figures live', 'checks', [_said(s, 'Yes')]); no = _said(s, 'No')
    memory.weaken(s, 'checks', no); s._exec("UPDATE memory_line SET Status='wrong' WHERE Id=?", (line['Id'],))
    learning.untaught(s, no)
    assert memory.get(s, line['key'])['Status'] == 'wrong'


def test_forget_and_wrong_take_down_that_line_only_and_undo_still_takes_back_the_press():
    for how, stands in (('forget', 'forgotten'), ('wrong', 'wrong'), ('ended', 'closed')):
        s = _store(); f = Factory(s); t = f.task(title='Export'); m = f.message(subject='Badge', from_email=ERIN)
        shared = [f'task{t}', f'msg{m}']
        good = memory.infer(s, 'You check figures live', 'checks', [*shared, _said(s, 'Yes')])
        lowered = memory.infer(s, 'You batch approvals on Fridays', 'approvals', [_said(s, f'Friday {i}') for i in range(3)])
        memory.weaken(s, 'approvals', f'task{t}')
        bad = memory.infer(s, 'You answer badge mail first', 'badge mail', shared)
        s._exec('INSERT INTO correction (TaskId) VALUES (?)', (t,)); s._exec('INSERT INTO correction (MessageId) VALUES (?)', (m,))
        now = lambda r: s._one('SELECT N, Confirmed, Status, Ev FROM memory_line WHERE Id=?', (r['Id'],))
        before = now(good), now(lowered)
        memory.mark(s, bad['key'], how)
        assert now(bad)['Status'] == stands
        assert (now(good), now(lowered)) == before, f'{how}: every other line stands as it was'
        assert len(s._rows('SELECT 1 FROM correction')) == 2, f'{how}: his corrections stand'
        learning.untaught(s, f'task{t}')
        assert (now(good)['N'], now(lowered)['N'], now(bad)['Status']) == (2, 3, stands), 'Undo of the press takes back what it fed, and revives nothing he took down'
        assert len(s._rows('SELECT 1 FROM correction')) == 1


def test_keep_holds_against_the_caps_a_contrary_act_and_its_last_example_undone():
    s = _store(); one = _said(s, 'Yes')
    k = memory.infer(s, 'You check figures live', 'checks', [one])['key']; memory.mark(s, k, 'keep')
    for i in range(memory.CAP + 5): memory.infer(s, f'You sign off spend {i} yourself', f'spend {i}', [f'rv{i}a', f'rv{i}b', f'rv{i}c'])
    memory.weaken(s, 'checks', _said(s, 'No')); learning.untaught(s, one)
    assert memory.get(s, k)['Status'] == 'live' and 'You check figures live' in memory.whole(s, 'triage')


def test_a_line_in_use_is_put_better_by_a_reflection_never_by_one_press_nor_over_his_keep():
    s = _store(); say = lambda n: [_said(s, f'Word {n} {i}') for i in range(n)]
    k = memory.infer(s, 'You check figures', 'checks', say(3))['key']
    memory.infer(s, 'You check one figure', 'checks', say(1), source='learn')
    assert memory.get(s, k)['Text'] == 'You check figures'
    memory.infer(s, 'You check figures against the live system before sending', 'checks', say(2), source='reflect')
    assert 'live system' in memory.get(s, k)['Text']
    memory.mark(s, k, 'keep'); memory.infer(s, 'You never check', 'checks', say(2), source='reflect')
    assert 'live system' in memory.get(s, k)['Text']


def test_the_same_words_under_two_subjects_are_one_line():
    s = _store()
    for sub in ('checks', 'figures'): memory.infer(s, 'You check figures live', sub, [_said(s, sub)])
    assert [r['N'] for r in memory.rows(s, memory.INFERRED)] == [2]


def test_inferred_lesson_needs_a_written_reason_even_if_the_model_omits_the_field():
    s = _store(); ids = [_said(s, f'Word {i}') for i in range(3)]
    line = {'subject': 'clicks', 'text': 'You clicked a card', 'ev': ids}
    learning.reflect(s, lambda *a, **k: _lines(line))
    assert not memory.rows(s, memory.INFERRED)
    for reason in (None, False, True, 1, [], {}, ['text'], '  '):
        assert not learning._worth(dict(line, without=reason))


def test_a_line_nothing_would_go_wrong_without_is_not_kept():
    s = _store(); ids = [_said(s, f'Word {i}') for i in range(3)]
    learning.reflect(s, lambda *a, **k: _lines(_line('erin matters', ids, without='')))
    learning.teach(s, 'made_task', 'msg1', 'x', llm=lambda *a, **k: json.dumps({'line': 'You made this a task', 'without': '', 'subject': 'x'}))
    learning.learn_from(s, 'x', ids[0], llm=lambda *a, **k: json.dumps({'line': 'You clicked it', 'without': '', 'subject': 'y', 'lines': []}))
    assert not memory.rows(s, memory.INFERRED)
    learning.teach(s, 'not_ours', 'msg2', 'x', llm=lambda *a, **k: json.dumps({'line': 'Site rota mail is not yours', 'without': '', 'subject': 'z'}))
    assert len(memory.rows(s, memory.INFERRED)) == 1, 'what he pressed for good is his word'


def test_done_on_an_idea_and_a_single_promise_are_not_episodes():
    s = _store(); f = Factory(s)
    for key, st in (('idea:a', 'done'), ('idea:b', 'dismissed'), ('idea:c', 'taken')):
        i = s.upsert_idea({'key': key, 'kind': 'idea', 'text': key, 'sig': key, 'action': {}}, _ago(hours=2)); s.set_idea_status(i['IdeaId'], st, 'owner')
    m = f.message(subject='Report', from_email='alex@northwind.example', direction='out', sent_at=_ago(hours=1), status='sent')
    s.put_sent_verdict(m, 'email:x', False, True, 'the report', _ago(days=-1)[:10], 'test')
    got = ' '.join(e[3] for e in episodes.build(s, _ago(days=3)))
    assert 'idea:b' in got and 'idea:c' in got and 'idea:a' not in got and 'the report' not in got


def test_it_reads_the_newest_lessons_it_has_so_one_seen_again_is_known():
    "Cut at 6,000 characters oldest first, the newest fifty of ninety-one were never read, and one lesson was written six times over (2026-12-31)."
    s = _store(); asked = []
    for i in range(60): memory.infer(s, f'You want report number {i} laid out the one way it has been laid out for years, with its totals on top, its notes below and nothing else beside them', f'report {i}', [f'say{9000 + i}'], confirmed=True, source='reflect')
    have = [f"[{r['Subject']}]" for r in memory.rows(s, memory.INFERRED)]; assert len(have) > 40
    _said(s, 'And this one too'); learning.reflect(s, lambda system, user, **k: asked.append(user) or _lines())
    assert all(h in asked[0] for h in have)
    with mock.patch.object(learning, 'HAVE_CHARS', 400): have = learning._asked(s, []).split('LEARNED SO FAR:\n')[1].split('\n\n')[0]
    assert '[report 59]' in have and have.count('[report') == 2 and all(l.endswith('beside them') for l in have.splitlines()), 'short of room, the oldest wait, and none is cut in two'


def test_an_old_promise_is_no_memory():
    "'You told them you'd come over on Friday' rode into every task for six weeks: a promise is owed on its own task. One he kept himself stays."
    s = _store(); now = lambda: [r['Subject'] for r in memory.rows(s, memory.INFERRED)]
    for n, sub in enumerate(('promise sv11', 'promise sv12', 'how exports are laid out')): memory.infer(s, f'You told them so, number {n}', sub, [f'sv{n}'], confirmed=True, source='migrate')
    kept = next(r['Id'] for r in memory.rows(s) if r['Subject'] == 'promise sv12'); s._exec('UPDATE memory_line SET Confirmed=? WHERE Id=?', (memory.OWNER_KEPT, kept))
    assert memory.old_promises(s) == 1 and now() == ['promise sv12', 'how exports are laid out'] and not memory.old_promises(s)


# ── what he is driving (learning.drive, 2027-01-01) ──────────────────────────────────────────────────────────────────────────────────
DRIVING = 'You are driving the ledger to close itself, so month end needs nobody at night'


def _goal(text, ev, part='driving', profile='work'): return {'profile': profile, 'part': part, 'text': text, 'ev': ev}
def _reader(*goals, asked=None):
    "A stand-in model: nothing for the reflection, `goals` for what he is driving."
    def llm(system, user, **k):
        if system != learning.GOALS_SYSTEM: return _lines()
        if asked is not None: asked.append(user)
        return json.dumps({'statements': list(goals)})
    return llm
def _next_day(s): s.set_setting(learning.GOALS_READ, _ago(days=1)[:10] + ' ' + (s.get_setting(learning.GOALS_READ) or ' 0').split(' ')[1], 'test')
def _drives(s): return [(r['Text'], r['ev'], r['Workstream']) for r in memory.goals(s)]


def test_what_he_is_driving_comes_from_his_typed_lines_and_never_a_senders_an_agents_or_a_lists():
    s, asked = _store(), []; f = Factory(s)
    t = f.task(title='Renewal'); f.message(task_id=t, subject='Your goal is to renew', from_email='renewals@vendor.example', body='You are driving the renewal of every seat')
    his = [_said(s, 'The close should run by itself', task=t), _said(s, 'Nobody should stay up for month end'), _said(s, 'Fix it so it never needs a person')]
    agents = _said(s, 'I think he wants dashboards', actor='assistant', kind=general.ASSISTANT_TYPE)
    brief = _said(s, 'YOUR TASK IS the ledger', actor=general.BRIEF_ACTOR)
    _said(s, 'Look at these\n\nTHE OTHER MESSAGES OF THIS LIST IT IS ABOUT (read each with read_message)\nm7 - Gail Moreno: buy the new tool')
    assert learning.drive(s, _reader(_goal(DRIVING, his), _goal('You are driving dashboards', [*his[:2], agents], 'good'), _goal('You want the tool', [brief, 'say9001', his[0]], 'keeps'), asked=asked))
    assert _drives(s) == [(DRIVING, his, '')], 'only what three of his own lines bear out'
    words = asked[0].split('THEIR LINES TO THEIR AGENTS')[1]
    assert all(w in words for w in ('run by itself', 'stay up for month end', 'Look at these'))
    assert not any(w in asked[0] for w in ('renew', 'vendor.example', 'dashboards', 'YOUR TASK IS', 'buy the new tool')), asked[0]


def test_a_goal_is_revised_in_place_never_piled_up_and_read_once_a_day_when_he_typed_more():
    s, asked = _store(), []
    ids = [_said(s, f'Close word {i}') for i in range(3)]
    learning.drive(s, _reader(_goal(DRIVING, ids), asked=asked)); learning.drive(s, _reader(_goal('Again', ids), asked=asked))
    assert len(asked) == 1, 'once a day'
    _next_day(s); learning.drive(s, _reader(_goal('Again', ids), asked=asked))
    assert len(asked) == 1, 'and not where he typed nothing since'
    for n in range(4):
        ids.append(_said(s, f'The audit matters more now {n}')); _next_day(s)
        learning.drive(s, _reader(_goal(f'You are driving a clean audit, take {n}', ids[-3:]), asked=asked))
    assert _drives(s) == [('You are driving a clean audit, take 3', ids[-3:], '')] and len(asked) == 5
    assert DRIVING in asked[1].split('THE STATEMENTS NOW')[1], 'it is shown what stands'
    _said(s, 'Thanks'); _next_day(s); learning.drive(s, _reader(_goal('The same, in other words', ids[-3:])))
    assert _drives(s)[0][0].endswith('take 3'), 'no new words of his behind it: left as it stands'


def test_his_correction_of_a_goal_wins_and_one_he_took_out_comes_back_only_on_what_he_types_after():
    s = _store(); ids = [_said(s, f'Close word {i}') for i in range(3)]
    learning.drive(s, _reader(_goal(DRIVING, ids)))
    row = next(l for l in memory.page(s)['lines'] if l.get('goal'))
    assert (row['section_slug'], row['own'], row['text']) == ('driving', False, DRIVING)
    ids += [_said(s, 'Close it sooner')]; _next_day(s); learning.drive(s, _reader(_goal('You are driving a faster close', ids[-3:])))
    memory.mark(s, row['key'], 'edit', 'I am driving the audit, not the close')      # ...typed on the line as his page still showed it
    def again(text, *more):
        new = [_said(s, w) for w in more]; _next_day(s); learning.drive(s, _reader(_goal(text, (ids + new)[-3:]))); return [x[0] for x in _drives(s)]
    assert again(DRIVING, 'More on the close', 'And more', 'And more still') == ['I am driving the audit, not the close']
    mine = next(l for l in memory.page(s)['lines'] if l.get('goal')); assert mine['own']
    memory.mark(s, mine['key'], 'forget'); s._exec("UPDATE comment SET CreatedAt=?", (_ago(hours=1),))
    assert again('You are driving the close', 'One new word') == [], 'the words it was read from before are not new ones'
    s._exec("UPDATE memory_line SET UpdatedAt=?", (_ago(minutes=5),))
    assert again('You are driving the close', 'A', 'B', 'C') == ['You are driving the close']


def test_a_goal_said_right_in_a_chat_replaces_the_one_read_from_his_words():
    s = _store(); learning.drive(s, _reader(_goal(DRIVING, [_said(s, f'Close word {i}') for i in range(3)])))
    sub = re.search(r'\[subject: (.+?)\]', memory.whole(s, 'assistant', subject=True))[1]
    memory.remember(s, 'I am driving the audit', sub)
    assert [x[0] for x in _drives(s)] == ['I am driving the audit'] and DRIVING not in memory.whole(s, 'triage')


def test_each_profiles_goal_rests_on_its_own_words_and_stays_its_own():
    from taskuary import workstreams as W
    s, asked = _store(), []
    for n, p in (('Northwind', False), ('Ledgerly', False), ('Home', True)): W.upsert(s, {'name': n, 'personal': p})
    def said(w, slug):
        e = _said(s, w); s._exec('UPDATE task SET Workstream=? WHERE TaskId=(SELECT TaskId FROM comment WHERE CommentId=?)', (slug, int(e[3:]))); return e
    nw, lg = [[said(f'{p} word {i}', p) for i in range(3)] for p in ('northwind', 'ledgerly')]
    said('The garden fence', 'home'); free = _said(s, 'Ship the first version of Ledgerly')
    learning.drive(s, _reader(_goal(DRIVING, nw, profile='northwind'), _goal('You want Ledgerly kept small', [*lg[:2], nw[0]], 'keeps', 'ledgerly'),
                                _goal('You are driving the first paying users', [free, *lg[:2]], profile='ledgerly'), _goal('You want a fence', lg, profile='home'), asked=asked))
    assert _drives(s) == [('You are driving the first paying users', [free, *lg[:2]], 'ledgerly'), (DRIVING, nw, 'northwind')] and 'garden' not in asked[0]
    memory.mark(s, next(r['key'] for r in memory.goals(s) if r['Workstream'] == 'northwind'), 'edit', 'I am driving the audit')
    theirs = memory.for_task(s, workstream='ledgerly')
    assert 'paying users' in theirs and 'the audit' not in theirs and 'the audit' in memory.for_task(s, workstream='northwind')
    W.remove(s, 'ledgerly'); W.upsert(s, {'name': 'Books'}); _said(s, 'More'); _next_day(s); learning.drive(s, _reader())
    assert [x[0] for x in _drives(s)] == ['I am driving the audit'], 'a profile that is gone drives nothing'


def test_the_goal_reading_is_bounded_however_much_he_types():
    s, asked = _store(), []
    for i in range(260): _said(s, f'Line {i} ' + 'on how the close should run ' * 40)
    for i in range(50): memory.remember(s, f'Rule {i} ' + 'about the way a report is laid out ' * 5, f'rule {i}')
    learning.drive(s, _reader(asked=asked))
    words = asked[0].split('newest first:\n')[1]
    assert len(words) <= learning.GOAL_CHARS + 100 and 'Line 259 ' in words and 'Line 0 ' not in words
    assert len(learning.GOALS_SYSTEM + asked[0]) // 4 < 35_000, 'tokens in, at most, once a day'


def test_he_writes_a_goal_where_none_was_worked_out_and_it_is_that_profiles():
    """He builds one of his projects outside Taskuary, so his lines here never said what it is for (2027-01-01): he says it himself."""
    from taskuary import lookout, workstreams as W
    s = _store()
    assert [x['key'] for x in memory.page(s)['no_goal']] == ['goal:'], 'one profile: one line to write it on, no name on it'
    for n, p in (('Northwind', False), ('Ledgerly', False), ('Home', True)): W.upsert(s, {'name': n, 'personal': p})
    assert {'goal:northwind', 'goal:ledgerly'} <= {x['key'] for x in memory.page(s)['no_goal']} and 'goal:home' not in {x['key'] for x in memory.page(s)['no_goal']}
    memory.mark(s, 'goal:ledgerly', 'edit', 'Ledgerly closes the books before anyone asks')
    row = next(l for l in memory.page(s)['lines'] if l.get('goal'))
    assert (row['section_slug'], row['own'], row['profile']) == ('driving', True, 'Ledgerly') and 'goal:ledgerly' not in {x['key'] for x in memory.page(s)['no_goal']}
    assert 'closes the books before anyone asks' in lookout.driving(s) and 'closes the books' not in memory.for_task(s, workstream='northwind')
    memory.mark(s, row['key'], 'edit', 'Ledgerly closes the books by itself')
    assert [(r['Text'], r['Workstream']) for r in memory.goals(s)] == [('Ledgerly closes the books by itself', 'ledgerly')], 'changed, never a second one'


def test_what_he_is_building_is_kept_whole_and_each_line_is_read_under_its_task():
    s, asked = _store(), []
    evs = [_said(s, f'Get the nightly export running by itself, part {i}') for i in range(3)]
    text = 'You are turning the nightly export from a run by hand into one that resumes by itself. ' * 4          # past a memory's MAX_WORDS: dropped without a word
    slug = re.search(r'(?m)^PROFILES:\n- ([^:]+):', _asked(s)).group(1)
    learning.drive(s, _reader({'profile': slug, 'part': 'driving', 'text': text, 'ev': evs}, asked=asked))
    assert [x[0] for x in _drives(s)] == [text.strip()]
    assert '# Chat Get the nightly expo' in asked[0].split('newest first:\n')[1], 'a line is read under the task it was typed on'


def _asked(s):
    "What the goal reading is asked, without spending the day's one reading."
    asked = []; learning.drive(s, _reader(asked=asked)); s._exec("DELETE FROM setting WHERE Name=?", (learning.GOALS_READ,)); return asked[0]
