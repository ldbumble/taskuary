"""LOOKING OUT FOR THE OWNER'S JOB (lookout.py; the owner, 2026-11-02): once a day the Advisor reads the job, the window and what it said
before, may read further with read-only tools, and proposes - credit, a pain of others to fix, money left on the table, a problem
developing, a person to loop in. Plain code checks every quote and number against what the run read (2026-11-23); what passes is the
ordinary idea row. Alex Doyle's world, invented (CLAUDE.md)."""
import json, re
from datetime import datetime, timedelta
import pytest
from taskuary import assistant, ideagrade, lookout
from taskuary.store import MemoryStore
from taskuary.testing import Factory
import lookout_world

ALEX, GAIL, PAULA, AP = 'alex@northwind.example', 'gail@northwind.example', 'paula@northwind.example', 'billing@vendor.example'
JOB = "## The job\n- I run finance systems at Northwind: the invoice approvals, the vendor master and the month-end reports."
def ago(**k): return (datetime.now() - timedelta(**k)).strftime('%Y-%m-%d %H:%M:%S')


def world():
    s = MemoryStore()
    s.set_setting('owner_email', ALEX, 'test'); s.save_doc('job', JOB, 'test')
    f, ids = Factory(s), {}
    # a weekly backlog report that never drains, the same vendor billed twice, and Gail writing a lot - then hardly at all
    ids['backlog'] = [f.message(from_email='reports@northwind.example', from_name='Payworth', subject=f'Invoices waiting approval - week {w}',
                                body=f'Total waiting: {2500 + w * 40} invoices', sent_at=ago(days=7 * w + 1)) for w in range(4)]
    ids['dup'] = [f.message(from_email=AP, from_name='Vendor billing', subject='Invoice 4471', body='Invoice 4471 for $1,200', sent_at=ago(days=d))
                  for d in (12, 5)]
    for d in (40, 38, 36, 34, 33, 31, 30, 3):
        f.message(from_email=GAIL, from_name='Gail Moreno', subject=f'Ledger sync {d}', conversation_id=f'g{d}', sent_at=ago(days=d))
    ids['mine'] = f.message(direction='out', status='context', subject='Re: Ledger sync', body='On it',
                            RecipientsJson=json.dumps({'to': [GAIL, PAULA]}), sent_at=ago(days=2))
    ids['task'] = f.task(title='Fix the Payworth export', status='done', ClosedAt=ago(days=4))
    return s, ids


def quoted(user, ref):
    "Words the run was shown of `ref`, copied from its line as a careful model would: the subject in quotes, else the line's own words."
    for l in user.splitlines():
        if re.search(rf'\b{ref}\b', l):
            m = re.search(r'"([^"]{8,})"', l)
            return m.group(1) if m else l.strip()[:30]
    return 'nothing like this was shown'


def brain(*answers):
    """A scripted model: each call takes the next answer, and what it was asked is kept. An idea given `refs` and no quotes quotes each ref
    from what this call was shown."""
    seen, it = [], iter(answers)
    def llm(system, user, **kw):
        # ...past its script it has nothing more to say: a turn the check's answer gave back (investigate) lets what was held go
        seen.append((system, user)); a = next(it, {'reads': [], 'ideas': []})
        if isinstance(a, dict):
            a = {'reads': a.get('reads') or [], 'ideas': [{k: v for k, v in d.items() if k != 'refs'}
                                                          | {'quotes': d.get('quotes') or [{'ref': r, 'quote': quoted(user, r)} for r in d.get('refs') or []],
                                                             'counts': d.get('counts') or []} for d in a.get('ideas') or []]}
        return json.dumps(a) if not isinstance(a, str) else a
    llm.seen = seen
    return llm


def idea(family, title, refs, **k):
    return {'family': family, 'title': title, 'evidence': k.get('evidence', 'seen four Mondays running'), 'refs': refs,
            'why': k.get('why', 'it costs real money'), 'next_step': k.get('next_step', 'Draft the per-approver list'),
            'pitch': k.get('pitch', 'I noticed X and propose Y'), **({'quotes': k['quotes']} if 'quotes' in k else {}),
            # ...a money idea states its stake; unless the test is about it, the count of what it cites (a number the run always holds)
            **({'stake': k['stake']} if 'stake' in k else {'stake': {'expr': str(len(refs)), 'unit': 'charges', 'assume': []}} if family == 'money' else {}),
            **({'counts': k['counts']} if 'counts' in k else {})}


def rd(tool, **k): return {'tool': tool, 'q': None, 'sent': None, 'days': None, 'id': None, 'name': None} | k


def test_the_pass_reads_the_job_the_window_the_people_and_what_the_owner_said_before():
    s, ids = world()
    old = s.upsert_idea({'key': 'idea:lookout-old', 'kind': 'pitch', 'text': 'Put the vendor list in a shared sheet', 'action': {'type': 'lookout'}}, ago(days=9))
    assistant.act(s, old['IdeaId'], 'dismiss', 'owner')
    llm = brain({'ideas': []})
    out = lookout.tick(s, llm, force=True)
    assert out == {'ran': True, 'raised': [], 'updated': [], 'held': [], 'calls': 1, 'deep': ['source:email']}, 'no idea is an answer, in one call'
    system, user = llm.seen[0]
    assert all(f'- {f}:' in system for f in lookout.FAMILIES), 'what it looks out for is the prompt'
    assert all(t in system for t in lookout.READS), 'it is told the tools it may read with'
    assert JOB.splitlines()[1] in user
    assert '"Invoices waiting approval - week 0": 4 message(s)' in user and f"msg{ids['backlog'][0]}" in user, 'grouped, counted, citable'
    assert 'Gail Moreno: the owner wrote to them 1 time(s); from them each week, oldest first:' in user, 'the weekly pattern of who they deal with'
    assert '[pitch] Put the vendor list in a shared sheet - the owner: turned it down' in user, 'what the owner answered is evidence'
    assert f"task{ids['task']} closed" in user


def test_the_length_of_a_window_it_read_over_backs_a_number_and_an_invented_one_still_drops():
    """The owner's 10-day read (2026-11-29): "chased it in the last 30 days" was dropped as "the number 30 is not in what it cites" - 30 is the
    days of mail the code itself read. A span the run read over backs its number; a number it never saw is still dropped."""
    s, ids = world()
    w = f"msg{ids['backlog'][0]}"
    llm = brain({'ideas': [idea('early_warning', 'The approval backlog never drained in the last 30 days', [w]),
                           idea('early_warning', 'The backlog will pass 47 approvers next month', [w])]})
    out = lookout.tick(s, llm, force=True)
    held = {h['title']: h['why'] for h in json.loads(s.get_setting(lookout.HELD_KEY) or '[]')}
    assert 'The approval backlog never drained in the last 30 days' not in held and len(out['raised']) == 1, held
    assert held['The backlog will pass 47 approvers next month'] == 'the number 47 is not in what it cites'


def test_a_quote_not_in_what_it_read_or_a_number_it_cannot_back_drops_the_idea_and_the_good_one_lands_with_its_evidence():
    """EVIDENCE CHECKED IN CODE (the design review, 2026-11-23): no second model. A quote must stand word for word in what the run was shown
    of the id it cites, and each number must be in what it cites - else the idea is dropped, and why is kept for the next run."""
    s, ids = world()
    a, b = ids['dup']
    w = f"msg{ids['backlog'][0]}"
    llm = brain({'ideas': [idea('pitch', 'Approvers sit on invoices', [w], quotes=[{'ref': w, 'quote': 'approvers ignore the queue'}]),
                           idea('early_warning', 'The backlog will pass 3000 invoices next month', [w]),
                           idea('money', 'Vendor billing sent invoice 4471 twice - $1,200 may be paid twice', [f'msg{a}', f'msg{b}'],
                                pitch='I caught a $1,200 double invoice before it was paid twice')]})
    out = lookout.tick(s, llm, force=True)
    # ...and what the check held is told its next turn, as a read's answer is: there it may answer them whole, or let them go
    assert out['calls'] == 2 and out['held'] == ['Approvers sit on invoices', 'The backlog will pass 3000 invoices next month'] and len(out['raised']) == 1
    assert 'WHAT THE CHECK HELD (turn 1):\n- "Approvers sit on invoices": the words' in llm.seen[1][1] and "WHAT IT KEPT: 'Vendor billing sent invoice 4471" in llm.seen[1][1]
    held = {h['title']: h['why'] for h in json.loads(s.get_setting(lookout.HELD_KEY))}
    assert held['Approvers sit on invoices'] == f'the words "approvers ignore the queue" are not in {w} as read'
    assert held['The backlog will pass 3000 invoices next month'] == 'the number 3000 is not in what it cites'
    i = s.get_idea(out['raised'][0])
    act = json.loads(i['ActionJson'])
    assert i['Key'].startswith('idea:lookout-vendor-billing') and i['Kind'] == 'money' and i['Status'] == 'open'
    assert [e['ref'] for e in act['evidence']] == [f'msg{a}', f'msg{b}'] and 'Vendor billing: Invoice 4471' in act['evidence'][0]['label']
    assert act['evidence'][0]['quote'] == quoted(llm.seen[0][1], f'msg{a}'), 'the words it rests on travel with it'
    assert 'Pitch: "I caught a $1,200 double invoice' in act['suggest'] and act['why'].startswith('seen four Mondays')
    # ...and it is on the rail as the Advisor's idea, with the verbs every idea has
    from taskuary import funnel
    row = next(x for x in funnel.build(s)['items'] if x.get('idea') == i['IdeaId'])
    assert row['idea_kind'] == 'money' and row['title'] == i['Text']


def test_an_idea_carries_the_person_and_the_thread_it_is_about_and_an_attachment_opens_as_its_mail():
    """The owner, 2026-11-25: an idea read "Draft a reply on the existing thread asking for confirmation" and its page named neither the thread
    nor whom it would go to. The idea keeps the newest message it cites and its sender (`on`), apart from the mail it was raised on (`mid`,
    whose task its work joins); a cited attachment carries its message to open."""
    s, ids = world()
    a, b = ids['dup']
    att = s.add_attachment({'MessageId': b, 'Name': 'invoice-4471.pdf'})
    llm = brain({'ideas': [idea('money', 'Vendor billing sent invoice 4471 twice', [f'msg{a}', f'msg{b}'])]})
    act = json.loads(s.get_idea(lookout.tick(s, llm, force=True)['raised'][0])['ActionJson'])
    assert act['on'] == {'mid': b, 'who': 'Vendor billing'} and 'mid' not in act, act
    assert lookout._evidence(s, {'refs': [f'att{att}'], 'quotes': []})[0]['link'] == f'msg{b}'


def test_an_idea_opens_on_the_whole_prompt_its_look_was_sent_and_the_rail_carries_it_once():
    """THE WHOLE PROMPT (the owner, 2026-11-24: "shouldn't the input show the whole thing as just the beginning and ... as any long prompt?"):
    the idea's chat opens on what the look was actually sent - its instructions and the window, the lens it took - never its family's one line."""
    from taskuary import funnel
    s, ids = world()
    a, b = ids['dup']
    llm = brain({'ideas': [idea('money', 'Vendor billing sent invoice 4471 twice', [f'msg{a}', f'msg{b}'])]})
    iid = lookout.tick(s, llm, force=True)['raised'][0]
    row = next(x for x in funnel.build(s)['items'] if x.get('idea') == iid)
    assert row['asked'] == f"{llm.seen[0][0]}\n\n{llm.seen[0][1]}" and 'The one not taken longest:' in row['asked']
    assert 'window' not in row['action'], 'the window rides the row once, as what was asked'
    old = s.upsert_idea({'key': 'idea:lookout-before', 'kind': 'pitch', 'text': 'Raised before the window was kept', 'action': {'type': 'lookout', 'family': 'pitch'}}, ago(days=1))
    assert lookout.asked(json.loads(old['ActionJson'])) == lookout.SYSTEM and lookout.asked({'type': 'other'}) == ''


def test_the_run_reads_before_it_proposes_and_a_count_it_claims_is_counted_again():
    """ONE RUN WITH READ-ONLY TOOLS: it searches the mail - his sent mail too - reads a message whole, and only then proposes; a count it
    states is run again by the code and must match. Nothing it may call moves anything."""
    s, ids = world()
    a, b = ids['dup']
    llm = brain({'reads': [rd('search_mail', q='invoice 4471'), rd('search_mail', q='ledger sync', sent=True), rd('read_message', id=f'msg{b}'),
                           rd('memory', q='invoice approvals'), rd('read_task', id=f"task{ids['task']}")]},
                {'ideas': [idea('money', 'Invoice 4471 came 2 times in a week from Vendor billing', [f'msg{a}'],
                                counts=[{'search': 'invoice 4471', 'sent': None, 'days': None, 'n': 2}]),
                           idea('pitch', 'Invoice 4471 came 3 times', [f'msg{b}'], counts=[{'search': 'invoice 4471', 'sent': None, 'days': None, 'n': 3}])]})
    out = lookout.tick(s, llm, force=True)
    told = llm.seen[1][1]
    assert 'search_mail "invoice 4471" (in and out, 30 days): 2 match' in told and 'search_mail "ledger sync" (his sent mail, 30 days): 1 match' in told
    assert f'msg{b} ' in told and 'Invoice 4471 for $1,200' in told and 'I run finance systems at Northwind' in told and 'Fix the Payworth export' in told
    assert out['calls'] == 3 and [s.get_idea(i)['Text'] for i in out['raised']] == ['Invoice 4471 came 2 times in a week from Vendor billing']
    assert json.loads(s.get_setting(lookout.HELD_KEY))[0]['why'] == 'it says 3 for "invoice 4471"; the mail holds 2'
    assert lookout.runs(s)[0]['reads'][:2] == ['search_mail invoice 4471', 'search_mail ledger sync'], 'what it read is on its run line'


def test_an_invented_id_a_personal_thread_or_a_turned_down_family_is_never_raised():
    s, ids = world()
    llm = brain({'ideas': [idea('money', 'A charge nobody can find', ['msg987654'], quotes=[{'ref': 'msg987654', 'quote': 'a charge of some kind'}])]})
    assert lookout.tick(s, llm, force=True)['raised'] == [] and len(llm.seen) == 2, 'an id the run never read rests on nothing'
    # No more ideas like this on a credit idea: credit is not asked for again, and one the model offers anyway is dropped
    c = s.upsert_idea({'key': 'idea:lookout-credit-1', 'kind': 'credit', 'text': 'Show the export fix', 'action': {'type': 'lookout'}}, ago(days=8))
    assistant.act(s, c['IdeaId'], 'dismiss_kind', 'owner')
    assert 'credit' not in lookout.families(s)
    user, seen, _ = lookout.window(s)
    assert 'the owner turned down or does not use: credit' in user
    t = f"task{ids['task']}"
    q = [{'ref': t, 'quote': 'Fix the Payworth export'}]
    assert lookout.verify(s, idea('credit', 'You fixed the export', [t], quotes=q), seen, {}, lookout.families(s)) == (None, 'not a family it may raise now')
    assert lookout.verify(s, idea('pitch', 'Fix the export', [t], quotes=q), seen, {}, lookout.families(s))[0]['refs'] == [t]
    # ...and a thread under a personal workstream is never read, so never cited
    from taskuary import workstreams
    workstreams.save(s, [{'name': 'Personal', 'personal': True}], 'test')
    s._exec('UPDATE message SET Workstream=? WHERE MessageId=?', ('personal', ids['dup'][0]))
    assert f"msg{ids['dup'][0]}" not in lookout.window(s)[1]
    assert lookout.read(s, rd('read_message', id=f"msg{ids['dup'][0]}"), {}, {}).endswith('personal - not read')
    assert lookout.count(s, 'invoice 4471') and all(m['MessageId'] != ids['dup'][0] for m in lookout.count(s, 'invoice 4471'))


def test_what_the_owner_turned_down_and_what_the_code_held_comes_back_as_evidence_never_as_citable():
    s, ids = world()
    llm = brain({'ideas': [idea('early_warning', 'Gail went quiet', [f"msg{ids['mine']}"], quotes=[{'ref': 'msg424242', 'quote': 'nothing of the sort'}])]})
    lookout.tick(s, llm, force=True)
    i = s.upsert_idea({'key': 'idea:lookout-x', 'kind': 'money', 'text': 'Cancel the unused Trainly seats', 'action': {'type': 'lookout'}}, ago(days=1))
    assistant.act(s, i['IdeaId'], 'dismiss_kind', 'owner')
    user, seen, _ = lookout.window(s)
    assert '[money] Cancel the unused Trainly seats - the owner: turned it down - no more ideas like this' in user
    assert '[early_warning] Gail went quiet - held back: it cites msg424242, which the run never read' in user
    assert 'msg424242' not in seen, 'an id named only in what was held is no evidence'


def test_a_run_is_a_few_turns_at_most_three_raised_and_never_more_than_three_ideas_waiting():
    s, ids = world()
    a, b = ids['dup']
    w, g, t = f"msg{ids['backlog'][0]}", f"msg{ids['mine']}", f"task{ids['task']}"
    llm = brain({'ideas': [idea('money', 'Invoice 4471 billed twice', [f'msg{a}']), idea('pitch', 'The approval backlog never drains', [w]),
                           idea('leverage', 'Gail is owed an answer on the ledger sync', [g]), idea('credit', 'The export fix saved the close', [t]),
                           idea('new_idea', 'A weekly check on the approval queue', [w]), idea('leverage', 'Loop Paula into the ledger sync', [g])]})
    out = lookout.tick(s, llm)
    assert out['calls'] == 1 and len(out['raised']) == lookout.PER_DAY == 3, 'three land'
    assert len(out['held']) == lookout.MAX_IDEAS - 3, 'five read at most; past three they are held as enough for now'
    assert lookout.due(s) is False, 'a pass just ran'
    s.set_setting(lookout.LAST_KEY, ago(days=2), 't'); s.set_setting(lookout.TRIED_KEY, ago(days=2), 't')
    assert lookout.why_not(s) == '3 ideas already wait on the rail (at most 3)' and lookout.tick(s, brain())['ran'] is False, 'three waiting: no pass, no call'
    for r in lookout.open_ideas(s): s.set_idea_status(r['IdeaId'], 'done', 'owner')
    assert lookout.why_not(s) == '3 ideas were raised today (at most 3 a day)', "answered, and still the day's three"
    s._exec('UPDATE idea SET FirstSeen=?, LastSaid=?', (ago(days=1), ago(days=1)))                       # ...raised yesterday
    assert lookout.due(s) is True
    # a model that keeps reading is told its last turn is its last: STEPS turns, then its ideas or nothing
    reader = brain(*[{'reads': [rd('search_mail', q='invoice')]}] * lookout.STEPS)
    out = lookout.tick(s, reader, force=True)
    assert out['calls'] == lookout.STEPS and 'This is your last turn' in reader.seen[-1][1] and out['raised'] == []
    # ...and a brain that never answers in JSON is asked twice, then the pass waits
    calls = []
    def prose(system, user, **k): calls.append(1); return 'I would rather chat'
    out = lookout.tick(s, prose, force=True)
    assert len(calls) == out['calls'] == 2 and out['raised'] == [], 'the re-ask, then the pass waits'
    assert lookout.CALLS >= lookout.STEPS


def test_two_looks_and_the_post_in_one_day_raise_three_ideas_at_most_and_the_next_day_raises_again(monkeypatch):
    """His live app, 2026-11-29: three and more ideas at once, "a bunch" - three a pass, the morning's and the afternoon look's, six waiting,
    and the twice-a-day post's own on top. The ruling is 2-3 a day (2026-11-23): one count of the day's ideas, asked by every road."""
    s, ids = world()
    a, b = ids['dup']
    w, g, t = f"msg{ids['backlog'][0]}", f"msg{ids['mine']}", f"task{ids['task']}"
    out = lookout.tick(s, brain({'ideas': [idea('money', 'Invoice 4471 billed twice', [f'msg{a}']), idea('pitch', 'The approval backlog never drains', [w])]}))
    assert len(out['raised']) == 2 and lookout.room_today(s) == 1
    for r in lookout.open_ideas(s): s.set_idea_status(r['IdeaId'], 'done', 'owner')          # he answered both: the rail is empty again
    # ...the afternoon look, new mail since: one more lands, the rest wait for tomorrow
    s.set_setting(lookout.TRIED_KEY, ago(hours=lookout.RETRY_H + 1), 't')
    Factory(s).message(from_email=GAIL, from_name='Gail Moreno', subject='Ledger sync', body='Any news?', sent_at=ago(minutes=5))
    out = lookout.tick(s, brain({'ideas': [idea('leverage', 'Gail is owed an answer on the ledger sync', [g]), idea('credit', 'The export fix saved the close', [t]),
                                           idea('leverage', 'Loop Paula into the ledger sync', [g])]}), wait=True)
    assert len(out['raised']) == 1 and lookout.raised_today(s) == 3 and lookout.room_today(s) == 0
    assert lookout.full(s) == '3 ideas were raised today (at most 3 a day)'
    never = brain()
    assert lookout.tick(s, never, force=True)['ran'] is False and not never.seen, "his ask past the day's three asks no model"
    # ...and the post's own idea waits too; what the hub found still posts
    def post(system, user, **k):
        if 'YOUR INSTRUCTION' not in system: return '{"verdicts": []}'
        return json.dumps({'say': [{'key': 'idea:erin-column', 'text': 'Erin asked for the vendor column again', 'section': 'people', 'mid': None}]})
    said = assistant.run(s, llm=post, force=True)
    assert 'idea:erin-column' not in [l['key'] for l in said.get('lines') or []] and not s._one("SELECT 1 FROM idea WHERE Key='idea:erin-column'")
    assert lookout.raised_today(s) == 3
    # ...tomorrow morning, the day's room is back
    tomorrow = (datetime.now() + timedelta(days=1)).replace(hour=lookout.MORNING_H + 1, minute=0)
    monkeypatch.setattr(lookout, '_now', lambda: tomorrow)
    assert lookout.room_today(s) == 2 and lookout.due(s) is True, 'three a day, less the one still waiting on the rail'
    Factory(s).message(from_email=PAULA, from_name='Paula Vance', subject='Approval queue', body='The queue is long again', sent_at=ago(minutes=1))
    out = lookout.tick(s, brain({'ideas': [idea('new_idea', 'A weekly check on the approval queue', [w])]}))
    assert len(out['raised']) == 1


def test_a_model_that_did_not_answer_is_tried_again_within_hours_not_a_day():
    s, _ = world()
    out = lookout.tick(s, lambda system, user, **k: 'I cannot help with that')
    assert out == {'ran': True, 'raised': [], 'held': [], 'calls': 2, 'deep': ['source:email']}, 'asked, and re-asked once for the JSON'
    assert not s.get_setting(lookout.LAST_KEY) and s.get_setting(lookout.TRIED_KEY) and lookout.due(s) is False
    s.set_setting(lookout.TRIED_KEY, ago(hours=7), 't')
    assert lookout.due(s) is True


def test_each_family_is_held_to_the_advisors_eighty_percent_bar_and_send_to_agent_carries_the_pitch(monkeypatch):
    assert set(lookout.FAMILIES) == set(ideagrade.LOOKOUT) <= set(ideagrade.MODEL_KINDS)
    s, ids = world()
    a, _b = ids['dup']
    llm = brain({'ideas': [idea('money', 'Invoice 4471 billed twice', [f'msg{a}'], pitch='I caught a double invoice')]})
    iid = lookout.tick(s, llm, force=True)['raised'][0]
    briefs = []
    from taskuary import ingest
    monkeypatch.setattr(ingest, '_spawn', lambda fn, store, tid, *rest: briefs.append(rest[0] if rest else ''))
    out = assistant.act(s, iid, 'agent', 'owner')
    # ...the idea is the task's material, read on every turn before what he says (assistant.idea_material; the owner, 2026-11-30)
    material = assistant.idea_material(s, out['taskId'])
    assert out['taskId'] and briefs and 'The one line for the owner\'s boss: I caught a double invoice' in material
    assert f'msg{a} - ' in material and 'The next step it suggested: Draft the per-approver list' in material


@pytest.mark.parametrize('canonical', [False, True])
def test_an_idea_lands_under_the_advisor_never_in_fyi_and_says_its_family(canonical):
    """The owner, 2026-11-02 evening: a lookout idea sits in the rail's Advisor section with the other Advisor ideas, named for its family,
    its pitch on a line of its own - on the old pile and the shared one alike."""
    from taskuary import funnel, lanes
    s, ids = world()
    a, b = ids['dup']
    if canonical:
        n = ago(); s.reconcile_processing_membership(fixed_now=n); s.activate_processing_reads(fixed_now=n, live_state=[])
    llm = brain({'ideas': [idea('money', 'Vendor billing sent invoice 4471 twice', [f'msg{a}', f'msg{b}'], pitch='I caught a double invoice')]})
    iid = lookout.tick(s, llm, force=True)['raised'][0]
    if canonical: s.reconcile_processing_membership(fixed_now=ago())
    funnel.invalidate()
    row = next(x for x in funnel.pile(s, force=True, quiet=True)['items'] if x.get('idea') == iid)
    assert (row['kind'], lanes.level_of(row)) == ('idea', 'ideas'), row
    assert {f: lanes.idea_word(f) for f in lookout.FAMILIES} == {'credit': 'credit', 'pitch': 'pain → fix', 'money': 'money left on the table',
                                                              'early_warning': 'early warning', 'leverage': 'leverage',
                                                              'connection': 'joined up', 'new_idea': 'new idea'}
    assert all(lanes.idea_section(f) == 'ideas' for f in lookout.FAMILIES)
    assert json.loads(s.get_idea(iid)['ActionJson'])['suggest'].endswith('\nPitch: "I caught a double invoice"')
    # ...and its chat on the Agent tab opens with the prompt that created it (test_an_idea_opens_on_the_whole_prompt_its_look_was_sent...)
    if canonical: assert row['asked'].startswith(lookout.SYSTEM)


def test_a_daily_pass_never_says_yesterdays_idea_again_whatever_its_words():
    """IDENTITY IS ITS SUBJECTS AND ITS FAMILY (the design review, 2026-11-23): the same subjects in the same family, reworded, is the same
    idea - held as said, the run reading it under BEFORE - with nothing new to update it with."""
    s, ids = world()
    a, _b = ids['dup']
    first = lookout.tick(s, brain({'ideas': [idea('money', 'Invoice 4471 billed twice', [f'msg{a}'])]}), force=True)['raised'][0]
    llm = brain({'ideas': [idea('money', 'Payworth charged invoice 4471 two times', [f'msg{a}'])]})
    out = lookout.tick(s, llm, force=True)
    assert out['raised'] == [] and out['updated'] == [] and '[money] Invoice 4471 billed twice - the owner: not answered yet' in llm.seen[0][1]
    assert json.loads(s.get_setting(lookout.HELD_KEY))[0]['why'] == 'said before as "Invoice 4471 billed twice" - nothing new since'
    assert s.get_idea(first)['Text'] == 'Invoice 4471 billed twice'
    assert lookout.EVERY_DAYS == 1, 'once a day (the owner, 2026-11-03)'


# ── ITS OWN CLOCK, AND NOW WHEN ASKED (2026-11-03) ────────────────────────────────────────────────────────────────────────────────────
def test_the_pass_runs_on_the_advisors_own_clock_never_inside_a_report_run(monkeypatch):
    """The root cause: the pass sat in assistant.run under `if report_id is None:`, and the scheduler always runs the Advisor with its
    report_id - so it had never run on a live home. It is the clock's now (assistant.clock), and the Advisor report's off switch stops it."""
    from taskuary import wsboot
    s, _ = world()
    ran = []
    monkeypatch.setattr(lookout, 'tick', lambda store, *a, **k: ran.append('lookout'))
    monkeypatch.setattr(wsboot, 'tick', lambda store, *a, **k: ran.append('wsboot'))
    monkeypatch.setattr(lookout, 'CLOCK', True)
    src = assistant.source(s)
    assert src and src.get('Active'), 'the seeded Factory report is on'
    assistant.clock(s)
    assert ran == ['wsboot', 'lookout']
    s.save_source({**{k: v for k, v in src.items() if k != 'cfg'}, 'Active': 0}, 'owner')
    ran.clear(); assistant.clock(s)
    assert ran == [], 'the Factory switched off: neither pass'


def test_the_server_clock_runs_it_off_the_reports_lock_at_most_every_fifteen_minutes(monkeypatch):
    import threading
    from taskuary import demo, server
    from taskuary import brainroute, learning
    done, calls, reflected, held = threading.Event(), [], [], [False]
    monkeypatch.setattr(assistant, 'clock', lambda store: (calls.append(1), done.set()))
    # ...and what the verdicts taught is consolidated on the same clock: an app left open all week reflected only at its next start
    monkeypatch.setattr(learning, 'reflect_if_due', lambda store: reflected.append(1))
    monkeypatch.setattr(brainroute, 'auto_held', lambda store: held[0])
    monkeypatch.setattr(demo, 'enabled', lambda: False)
    monkeypatch.setattr(server, '_ADVISOR_AT', [0.0])
    t0 = 10_000.0
    assert server.advisor_pass(t0) is True and done.wait(5)
    assert server.advisor_pass(t0 + 60) is False, 'a tick a minute later does not look again'
    assert server._ADVISOR_BUSY.acquire(timeout=5); server._ADVISOR_BUSY.release()
    held[0] = True                                   # past the day's AI ceiling nothing unasked runs, reflection included
    done.clear(); assert server.advisor_pass(t0 + server.ADVISOR_TICK) is True and done.wait(5) and calls == [1, 1]
    assert reflected == [1], 'once on the first tick, and not while the ceiling holds'
    monkeypatch.setattr(demo, 'enabled', lambda: True)
    assert server.advisor_pass(t0 + 3 * server.ADVISOR_TICK) is False, 'the demo world runs nothing on a clock'


def asked(s, monkeypatch, llm):
    """The Assistant's advisor.ideas through the chat's own road: (the line said at once, the line said when the pass ends or None)."""
    import threading
    from taskuary import concierge
    monkeypatch.setattr(lookout, 'brain', lambda store: llm)
    got, done = [], threading.Event()
    real = concierge.record
    def record(store, tid, role, text, *a, **k):
        if text.startswith('The pass for ideas'): got.append(text); done.set()
        return real(store, tid, role, text, *a, **k)
    monkeypatch.setattr(concierge, 'record', record)
    out = concierge.call_turn(s, 0, {'kind': 'advisor.ideas', 'params': {}}, None, 'look for ideas for my job now')
    assert out['did'] == 'advisor.ideas'
    if out['started']: assert done.wait(10)
    return out['say'], (got or [None])[0]


def test_asking_the_assistant_starts_a_pass_now_and_says_how_many_ideas_it_raised(monkeypatch):
    from taskuary import toolcatalog
    assert 'advisor.ideas' in {k for _, _, ks in toolcatalog.BUCKETS for k in ks}
    assert toolcatalog.valid('advisor.ideas', {}) == '' and len(toolcatalog.block()) < 7950
    s, ids = world()
    a, b = ids['dup']
    s.set_setting(lookout.LAST_KEY, ago(hours=1), 't')                  # it ran an hour ago: the day is not up, the owner's ask still runs it
    llm = brain({'ideas': [idea('money', 'Vendor billing sent invoice 4471 twice', [f'msg{a}', f'msg{b}']),
                           idea('pitch', 'Approvers clear 90 invoices a day', [f"msg{ids['backlog'][0]}"])]})
    now, later = asked(s, monkeypatch, llm)
    assert now.startswith('Started a pass for ideas for your job'), now
    assert later == 'The pass for ideas for your job raised 1 idea, 1 held back - its evidence did not hold or it was said before - under Factory.', later
    assert [r['Key'] for r in lookout.open_ideas(s)] == ['idea:lookout-vendor-billing-sent-invoice-4471-twice'], 'an ordinary Factory idea row'


def test_an_asked_pass_still_keeps_max_open_waiting_at_most_and_needs_an_ai(monkeypatch):
    s, ids = world()
    for n in range(lookout.MAX_OPEN): s.upsert_idea({'key': f'{lookout.KEY}old-{n}', 'kind': 'money', 'text': f'Old {n}', 'action': {'type': 'lookout'}}, ago(days=1))
    never = brain()                                                         # any call would fail: nothing may be asked
    now, later = asked(s, monkeypatch, never)
    assert now.startswith(f'Nothing started: {lookout.MAX_OPEN} ideas for your job already wait under Factory') and later is None and not never.seen
    s2, _ = world()
    now, later = asked(s2, monkeypatch, None)
    assert now.startswith('Nothing started: no AI is connected') and later is None and not s2.get_setting(lookout.TRIED_KEY)
    now, later = asked(s2, monkeypatch, lambda system, user, **k: 'I would rather chat')
    assert later == 'The pass for ideas for your job got no answer from the AI - nothing raised. Ask again in a while.'


def test_four_ideas_the_owner_read_leave_room_for_the_next_days_pass():
    """The live shape (2026-11-12): four ideas raised on one morning, each opened and read - off the rail, still open - and the daily pass
    never ran again: six days with no idea for the owner's job. Waiting means on the rail; one put away till a later day still waits."""
    from taskuary import funnel
    s, ids = world()
    a, b = ids['dup']
    n = ago(); s.reconcile_processing_membership(fixed_now=n); s.activate_processing_reads(fixed_now=n, live_state=[])
    def rail():
        s.reconcile_processing_membership(fixed_now=ago()); funnel.invalidate()
        return [x for x in funnel.pile(s, force=True, quiet=True)['items'] if x.get('kind') == 'idea']
    for f, t in (('money', 'Invoice 4471 billed twice'), ('pitch', 'Vendor billing sends every invoice twice'),
                 ('early_warning', 'Invoice 4471 will be paid twice on the next run')):
        lookout.tick(s, brain({'ideas': [idea(f, t, [f'msg{a}', f'msg{b}'])]}), force=True)
    assert len(rail()) == 3 and len(lookout.waiting(s)) == 3 and lookout.tick(s, brain(), force=True)['ran'] is False, 'three on the rail: no pass'
    first = rail()[0]
    s.set_idea_status(first['idea'], 'snoozed', 'owner'); s._exec('UPDATE idea SET SnoozeUntil=? WHERE IdeaId=?', (ago(days=-2), first['idea']))
    for x in rail(): funnel.settle(s, x['key'], 'surfaced', read=True)                    # the owner opens each and reads it
    assert rail() == [] and len(lookout.open_ideas(s)) == 3, 'read: off the rail, still open'
    assert [i['IdeaId'] for i in lookout.waiting(s)] == [first['idea']], 'the one put away till Saturday still waits'
    s.set_setting(lookout.LAST_KEY, ago(days=2), 't'); s.set_setting(lookout.TRIED_KEY, ago(days=2), 't')
    s._exec('UPDATE idea SET FirstSeen=?, LastSaid=?', (ago(days=2), ago(days=2)))                     # ...that morning was two days ago
    Factory(s).message(from_email=GAIL, from_name='Gail Moreno', subject='Ledger sync', body='Any news?', sent_at=ago(hours=1))     # the day's mail
    assert lookout.due(s) is True
    out = lookout.tick(s, brain({'ideas': [idea('leverage', 'Vendor billing would fix the double invoices for one ask', [f'msg{a}', f'msg{b}'])]}))
    assert len(out['raised']) == 1 and [x['title'] for x in rail()] == ['Vendor billing would fix the double invoices for one ask']


def test_a_family_under_the_bar_still_raises_one_idea_a_day():
    s, ids = world()
    a, b = ids['dup']
    for n in range(10): s.upsert_idea({'key': f'{lookout.KEY}old-{n}', 'kind': 'money', 'text': f'Old {n}', 'action': {'type': 'lookout'}}, ago(days=3))
    s._exec("UPDATE idea SET Status='dismissed', DecidedBy='owner'")                    # ten he turned down: walking past would teach nothing
    s.set_setting(ideagrade.SINCE_KEY, ago(days=20), 't')
    assert 'money' in ideagrade.quiet_kinds(s) and 'money' in lookout.families(s), 'quiet, and still asked for'
    out = lookout.tick(s, brain({'ideas': [idea('money', 'Invoice 4471 billed twice', [f'msg{a}']),
                                           idea('money', 'The approval backlog costs late fees', [f"msg{ids['backlog'][0]}"])]}), force=True)
    assert [s.get_idea(i)['Text'] for i in out['raised']] == ['Invoice 4471 billed twice'], 'one a day'
    assert 'money' not in lookout.families(s), 'its one raised: not asked for again today'


def test_the_days_pass_runs_from_the_morning_not_a_day_after_the_last(monkeypatch):
    """It drifted to 5:53 PM: the pass ran 24 hours after the one before (2026-11-05). Once a calendar day, from MORNING_H."""
    from datetime import datetime
    s, _ = world()
    monkeypatch.setattr(lookout, '_now', lambda: datetime(2026, 11, 5, 8, 0))
    s.set_setting(lookout.LAST_KEY, '2026-11-04 17:53:56', 't'); s.set_setting(lookout.TRIED_KEY, '2026-11-04 17:53:41', 't')
    assert lookout.due(s) is True, 'yesterday evening, this morning: due'
    monkeypatch.setattr(lookout, '_now', lambda: datetime(2026, 11, 5, 6, 0))
    assert lookout.due(s) is False, 'before the morning, and under a day: wait'
    s.set_setting(lookout.LAST_KEY, '2026-11-05 07:30:00', 't'); s.set_setting(lookout.TRIED_KEY, '2026-11-05 07:30:00', 't')
    monkeypatch.setattr(lookout, '_now', lambda: datetime(2026, 11, 5, 18, 0))
    assert lookout.due(s) is False, 'ran today: not again'


def test_what_the_code_held_is_never_said_to_be_raised_and_a_held_theme_lands_once_its_evidence_holds():
    """The owner's live Advisor, 2026-11-14..18: a theme held once was held as "already raised" every morning after. What the code held
    reaches the next run as held, with why - never as raised - and the same theme lands when its evidence holds."""
    s, ids = world()
    a, b = ids['dup']
    first = brain({'ideas': [idea('money', 'Vendor billing sent invoice 4471 3 times', [f'msg{a}', f'msg{b}'])]})
    assert lookout.tick(s, first, force=True)['raised'] == []
    user = lookout.window(s)[0]
    assert '[money] Vendor billing sent invoice 4471 3 times - held back: the number 3 is not in what it cites' in user
    assert '- the owner:' not in user.split('Vendor billing sent invoice 4471 3 times')[1].split(chr(10))[0], 'held, never raised'
    again = brain({'ideas': [idea('money', 'Vendor billing sent invoice 4471 2 times in a week', [f'msg{a}', f'msg{b}'])]})
    assert len(lookout.tick(s, again, force=True)['raised']) == 1, 'two cited: the number is its own'
    assert '[money] Vendor billing sent invoice 4471 2 times in a week - the owner: not answered yet' in lookout.window(s)[0]


def test_new_evidence_updates_the_idea_in_place_and_a_new_angle_is_a_new_idea():
    """The owner, 2026-11-18: "when you run the next advisor it replaces it or does not say the same thing twice". The same subjects in the
    same family with new evidence update the one idea in place - one row, never said twice; the same subjects in another family are a new
    angle and a new idea; and one he put down is never raised again, new evidence or not."""
    s, ids = world()
    a, b = ids['dup']
    old = lookout.tick(s, brain({'ideas': [idea('money', 'Vendor billing sent invoice 4471 twice', [f'msg{a}'])]}), force=True)['raised'][0]
    out = lookout.tick(s, brain({'ideas': [idea('money', 'Vendor billing billed invoice 4471 again five days ago', [f'msg{a}', f'msg{b}'])]}), force=True)
    assert out['raised'] == [] and out['updated'] == [old] and s.get_idea(old)['Text'] == 'Vendor billing billed invoice 4471 again five days ago'
    act = json.loads(s.get_idea(old)['ActionJson'])
    assert [e['ref'] for e in act['evidence']] == [f'msg{a}', f'msg{b}'] and len(lookout.open_ideas(s)) == 1
    angle = lookout.tick(s, brain({'ideas': [idea('pitch', 'Vendor billing double-bills: ask them to fix their export', [f'msg{a}', f'msg{b}'])]}), force=True)
    assert len(angle['raised']) == 1 and len(lookout.open_ideas(s)) == 2, 'another family on the same subjects is a new angle'
    s.set_idea_status(old, 'done', 'owner')
    Factory(s).message(from_email=AP, from_name='Vendor billing', subject='Invoice 4471', body='Invoice 4471 for $1,200', sent_at=ago(days=1))
    again = lookout.tick(s, brain({'ideas': [idea('money', 'Vendor billing sent invoice 4471 a third time', [f'msg{a}', f'msg{b}'])]}), force=True)
    assert again['raised'] == again['updated'] == [] and s.get_idea(old)['Status'] == 'done', 'handled: not said again'


def test_an_idea_is_one_thing_for_life_its_update_never_widens_what_it_is_about():
    """His live app, 2026-12-07: an early warning on a recurring failure took, in a later look, one cite of a weekly report; its subjects grew
    to both, and the next look's idea on the report alone landed on that row - a new idea shown weeks old under the old one's key. The idea
    keeps the subjects it was raised on; a different idea is a row of its own, with its own first day."""
    s, ids = world()
    x, y = ids['backlog'][0], ids['dup'][0]
    old = lookout.tick(s, brain({'ideas': [idea('early_warning', 'The approvals backlog never drains', [f'msg{x}'])]}), force=True)['raised'][0]
    s._exec('UPDATE idea SET FirstSeen=? WHERE IdeaId=?', (ago(days=20), old))
    up = lookout.tick(s, brain({'ideas': [idea('early_warning', 'The approvals backlog never drains, and 4471 sits in it', [f'msg{x}', f'msg{y}'])]}), force=True)
    assert up['updated'] == [old], 'the same subject with one more beside it is the same idea, updated'
    # ...and its row says when these words came, not the day of the words they replaced (his live app, 2026-12-28: "52d" on last night's idea)
    from taskuary import processing_unread
    i = s.get_idea(old)
    assert processing_unread.arrived_at(s, {'idea': old}, {}, {'ideas': [i]}, None) == i['LastSaid'] != i['FirstSeen']
    hub = i | {'Key': 'followup:7'}
    assert processing_unread.arrived_at(s, {'idea': old}, {}, {'ideas': [hub]}, None) == i['FirstSeen'], 'one the hub says again never moves'
    new = lookout.tick(s, brain({'ideas': [idea('early_warning', 'Vendor billing sent invoice 4471 twice', [f'msg{y}'])]}), force=True)
    assert new['updated'] == [] and len(new['raised']) == 1, 'an idea on the other subject alone is a new idea'
    assert s.get_idea(old)['Text'] == 'The approvals backlog never drains, and 4471 sits in it'
    assert s.get_idea(new['raised'][0])['FirstSeen'] > ago(days=1), 'its own first day'


def test_the_look_sees_what_already_runs_for_him_and_who_a_mail_went_to():
    """His live app, 2026-12-07: the Advisor proposed building, for his manager, what a weekly report mail already gives - the manager on its
    own list. Facts, not words: the window names his routines, reports and dashboards, and a message read says who it went to."""
    s, ids = world()
    s.save_source({'Channel': 'report', 'Address': 'Invoices waiting approval', 'Owner': 'owner', 'Active': 1,
                   'ConfigJson': json.dumps({'title': 'Invoices waiting approval', 'daily_at': '08:00', 'ai_prompt': 'Summarize the queue'})}, 'owner')
    assert '- Invoices waiting approval (#' in lookout.window(s)[0]
    mid = Factory(s).message(from_email='reports@northwind.example', from_name='Payworth', subject='Invoices waiting approval - week 9',
                             RecipientsJson=json.dumps({'to': [ALEX, GAIL], 'cc': [PAULA]}), sent_at=ago(days=1))
    said = lookout.read(s, rd('read_message', id=f'msg{mid}'), {}, {})
    assert 'gail' in said.lower() and 'cc' in said.split('Subject:')[0], said


# ── THE OWNER, 2026-11-23: 2-3 GOOD IDEAS A DAY, ROTATING THROUGH THE SYSTEMS, NEVER THE SAME THING TWICE ─────────────────────────────────
def busy_week():
    """Alex's week, invented: two expense tools billing for the same job, an ask of his Gail never answered, and the nightly ledger
    export failing the same way four nights running."""
    s = MemoryStore()
    s.set_setting('owner_email', ALEX, 'test'); s.save_doc('job', JOB, 'test')
    f, ids = Factory(s), {}
    ids['subs'] = [f.message(from_email='billing@spendly.example', from_name='Spendly', source_name='Outlook', subject='Your Spendly receipt',
                             body='Spendly Team plan, 40 seats, $1,600 / month', sent_at=ago(days=9)),
                   f.message(from_email='billing@vendor.example', from_name='Payworth', source_name='Outlook', subject='Payworth Expenses renewal',
                             body='Payworth Expenses, 40 seats, $1,450 / month, renews on the 1st', sent_at=ago(days=6))]
    ids['ask_in'] = f.message(from_email=GAIL, from_name='Gail Moreno', source_name='Outlook', subject='Q4 accruals', conversation_id='q4',
                              body='Can we close Q4 accruals this week?', sent_at=ago(days=8))
    ids['ask'] = f.message(direction='out', status='context', source_name='Outlook', subject='Re: Q4 accruals', conversation_id='q4',
                           body='Gail, can you send me the accrual list by Friday?', RecipientsJson=json.dumps({'to': [GAIL]}), sent_at=ago(days=6))
    s.put_sent_verdict(ids['ask'], 'q4', True, False, 'the accrual list', None, 'test')
    ids['fail'] = [f.message(from_email='jobs@northwind.example', from_name='Ledger jobs', source_name='Ledger monitor', channel='report',
                             subject='Nightly ledger export failed', body='HTTP 403: the service account password expired', sent_at=ago(days=d, hours=3))
                   for d in (4, 3, 2, 1)]
    return s, ids


def test_a_quiet_look_asks_nothing_and_says_why_and_a_new_day_or_new_mail_always_runs(monkeypatch):
    s, ids = busy_week()
    noon = datetime.now().replace(hour=12, minute=0, second=0, microsecond=0)
    monkeypatch.setattr(lookout, '_now', lambda: noon)
    at = lambda **k: (noon - timedelta(**k)).strftime('%Y-%m-%d %H:%M:%S')
    s.set_setting(lookout.LAST_KEY, at(hours=4), 't'); s.set_setting(lookout.TRIED_KEY, at(hours=4), 't')
    s.set_setting(lookout.STAMP_KEY, str(lookout.stamp(s)), 't')
    assert lookout.why_not(s, look=True).startswith('the last pass started at 08:00'), 'a pass four hours ago'
    s.set_setting(lookout.TRIED_KEY, at(hours=7), 't'); s.set_setting(lookout.LAST_KEY, at(hours=7), 't')
    never = brain()                                                          # any call would fail: nothing may be asked
    out = lookout.tick(s, never, wait=True)
    assert out['ran'] is False and out['skipped'] == 'ran at ' + at(hours=7)[:16] + ' and nothing new has arrived since' and not never.seen
    assert json.loads(s.get_setting(lookout.SKIP_KEY))['why'] == out['skipped'], 'the skip is kept with its reason'
    Factory(s).message(from_email=GAIL, from_name='Gail Moreno', subject='Re: Q4 accruals', body='Attached', sent_at=at(hours=1))
    assert lookout.due(s, look=True) is True and lookout.due(s) is False, 'new mail: the next look runs it; the clock waits for tomorrow'
    # ...and a day later with nothing moved at all it runs anyway: unchanged facts never block a new day
    s.set_setting(lookout.STAMP_KEY, str(lookout.stamp(s)), 't')
    s.set_setting(lookout.LAST_KEY, at(days=1, hours=1), 't'); s.set_setting(lookout.TRIED_KEY, at(days=1, hours=1), 't')
    assert lookout.due(s) is True and lookout.due(s, look=True) is True
    # a quiet day: the model finds nothing that clears the bar - nothing is raised and the check is not paid for
    out = lookout.tick(s, brain({'ideas': []}))
    assert out['ran'] and out['raised'] == [] and out['calls'] == 1


def test_a_week_with_a_duplicate_subscription_an_unanswered_ask_and_a_recurring_failure_raises_three_kinds_with_their_evidence():
    s, ids = busy_week()
    user, shown, deep = lookout.window(s)
    # the context: the failure counted, the two tools in their own words
    assert set(deep) == {'source:Outlook', 'source:Ledger monitor'}, deep
    assert '"Nightly ledger export failed": 4 message(s)' in user and 'HTTP 403: the service account password expired' in user
    assert 'Spendly Team plan, 40 seats, $1,600 / month' in user and 'Payworth Expenses, 40 seats' in user
    a, b = ids['subs']
    llm = brain({'ideas': [
        idea('money', 'Spendly and Payworth Expenses both bill 40 seats for expenses - about $1,450 a month paid twice', [f'msg{a}', f'msg{b}'],
             evidence='Spendly receipt: 40 seats $1,600/month; Payworth renewal: 40 seats $1,450/month, renews on the 1st',
             next_step='Draft the cancellation to Payworth before the 1st'),
        idea('leverage', 'Gail never sent the accrual list you asked for six days ago', [f"msg{ids['ask_in']}"],
             evidence='you asked for it by Friday; nothing came back', next_step='Draft a nudge to Gail'),
        idea('pitch', 'The nightly ledger export failed four nights on an expired service-account password', [f"msg{ids['fail'][-1]}"],
             evidence='4 failures in 4 nights, each HTTP 403 password expired', next_step='Move the service account to a managed secret that rotates')]})
    out = lookout.tick(s, llm, force=True)
    rows = [s.get_idea(i) for i in out['raised']]
    assert [r['Kind'] for r in rows] == ['money', 'leverage', 'pitch'], 'three items, three kinds'
    acts = [json.loads(r['ActionJson']) for r in rows]
    assert all(a_['evidence'] and a_['next_step'] for a_ in acts), 'each carries what it rests on and the one step to press'
    assert 'Payworth: Payworth Expenses renewal' in acts[0]['evidence'][1]['label']


def test_five_passes_over_four_systems_give_each_a_deep_look_a_new_angle_each_return_and_no_item_twice():
    s = MemoryStore(); s.set_setting('owner_email', ALEX, 'test')
    f, mids = Factory(s), {}
    for src in ('Payworth', 'Spendly', 'Trainly', 'PhishGuard'):
        mids[src] = [f.message(from_email=f'{src.lower()}@vendor.example', from_name=src, source_name=src, channel='report',
                               subject=f'{src} weekly', body=f'{src} numbers', sent_at=ago(days=d)) for d in (9, 5, 2)]
    deeps, said = [], []
    for run in range(5):
        title = 'Payworth weekly numbers fell three weeks running' if run < 2 else 'Payworth bills for seats nobody used this month'
        # ...it reads the message first: on a pass where Payworth is not the deep look, the window does not show it, and an id it never
        # read is no evidence
        ref = f"msg{mids['Payworth'][0]}"
        llm = brain({'reads': [rd('read_message', id=ref)]}, {'ideas': [idea('early_warning' if run < 2 else 'money', title, [ref])]})
        out = lookout.tick(s, llm, force=True)
        deeps.append(out['deep']); said += out['raised']
        if run == 1: assert '- [early_warning] Payworth weekly numbers fell three weeks running - the owner:' in llm.seen[0][1], 'what it said is in its context'
    assert {a for d in deeps for a in d} == {f'source:{x}' for x in mids}, f'every system had a deep look: {deeps}'
    assert deeps[:2] == [['source:Payworth', 'source:PhishGuard'], ['source:Spendly', 'source:Trainly']], 'the longest unlooked first, two a pass'
    n = sum('source:Payworth' in d for d in deeps)
    assert n >= 2 and list(lookout.coverage(s)['source:Payworth']['lens']) == list(lookout.LENSES)[:n], \
        'each return to an area takes the angle not taken there longest'
    assert [s.get_idea(i)['Text'] for i in said] == ['Payworth weekly numbers fell three weeks running', 'Payworth bills for seats nobody used this month'], \
        'the same item is never raised twice; a new angle on the same system is'


# ── LEADS FROM TASK AGENTS, THE RUN LINE, AND SAYING ONCE THAT THERE WAS NOTHING (the design review, 2026-11-23) ─────────────────────
def test_a_lead_a_task_agent_noted_reaches_the_next_run_as_a_pointer_it_must_read_before_it_cites():
    s, ids = world()
    a, b = ids['dup']
    t = Factory(s).task(title='Pay the Vendor billing invoice')
    assert lookout.note_lead(s, t, 'Vendor billing seems to send each invoice twice', [f'msg{b}']) == {'kept': True}
    assert lookout.note_lead(s, t, 'vendor billing seems to send each invoice  twice')['already'] is True, 'once'
    with pytest.raises(ValueError): lookout.note_lead(s, t, 'odd')
    user, seen, _ = lookout.window(s)
    assert f'- from task {t} (' in user and 'Vendor billing seems to send each invoice twice (points at message ' in user
    llm = brain({'reads': [rd('read_message', id=f'msg{b}')]}, {'ideas': [idea('money', 'Invoice 4471 came twice from Vendor billing', [f'msg{b}'])]})
    out = lookout.tick(s, llm, force=True)
    assert len(out['raised']) == 1 and lookout.leads(s) == [], 'read on this run: not shown again'
    assert 'LEADS FROM' not in lookout.window(s)[0]


def test_every_run_leaves_a_line_and_three_with_nothing_say_so_once_on_the_rail():
    from taskuary import funnel
    s, ids = world()
    a, _b = ids['dup']
    for n in range(4): lookout.tick(s, brain({'ideas': [idea('money', 'You paid 99 dollars for nothing', [f'msg{a}'])]}), force=True)
    rs = lookout.runs(s)
    assert len(rs) == 4 and "raised nothing; held 'You paid 99 dollars for nothing': the number 99 is not in what it cites" in lookout.run_line(rs[0])
    assert 'looked closely at email (' in lookout.run_line(rs[0], s), 'the source by its own name, never its id'
    quiet = s._rows("SELECT * FROM idea WHERE Kind='lookout_quiet'")
    # ...what it held, and why - never "found nothing" over ideas the check held (the owner, 2026-12-14: "why are you saying you found nothing???")
    assert len(quiet) == 1 and quiet[0]['Text'].startswith(
        'My last 3 looks for ideas about your job raised none: 3 ideas held back - "You paid 99 dollars for nothing": the number 99 is not in what it cites'), 'said once, not on the fourth'
    assert 'found nothing' not in quiet[0]['Text'] and 'source:' not in quiet[0]['Text'] and quiet[0]['Text'].endswith('I looked closely at email.')
    assert 'the number 99 is not in what it cites' in json.loads(quiet[0]['ActionJson'])['why'], 'it opens on the looks behind it'
    funnel.invalidate()
    assert any(x.get('idea') == quiet[0]['IdeaId'] for x in funnel.pile(s, force=True, quiet=True)['items']), 'on the rail'
    assert lookout.tick(s, brain({'ideas': [idea('money', 'Invoice 4471 billed twice', [f'msg{a}'])]}), force=True)['raised']
    assert not s.get_setting(lookout.QUIET_KEY), 'something raised: the next quiet spell may be said again'
    # ...and the run lines open from the app, newest first
    from fastapi.testclient import TestClient
    from taskuary import server
    with pytest.MonkeyPatch.context() as m:
        m.setattr(server, 'store', s)
        got = TestClient(server.app).get('/api/advisor/lookout').json()
    assert len(got['runs']) == 5 and 'raised 1' in got['runs'][0] and 'the number 99 is not in what it cites' in got['runs'][1]
    # ...and as data for the Reports panel (AdvisorRuns.jsx): what it looked at, read, raised, held and why, and what it used
    run = got['items'][1]
    assert run['deep'][0][0] == 'email' and run['held'][0] == ['You paid 99 dollars for nothing', 'the number 99 is not in what it cites']
    assert run['used'].startswith('about ') and f'tokens in 2 call(s) (ceiling {lookout.RUN_TOKENS:,})' in run['used']


def test_a_task_agent_has_a_note_lead_tool_whose_door_is_its_own_and_it_reaches_the_advisor():
    from taskuary import agenttools, guard
    # ...reachable: the core is listed, every other tool is found by its name through the one door (find_tools, docs/AGENT-DESIGN.md pillar 3)
    assert 'note_lead' in agenttools.TOOLS and 'find_tools' in {t['name'] for t in agenttools.listing()} and agenttools.TOOLS['note_lead'][0] == 'own'
    assert guard.classify(*agenttools.TOOLS['note_lead'][3])[0] == 'agent', 'an agent may call it'
    s, ids = world()
    t = Factory(s).task(title='Pay the Vendor billing invoice')
    doors = {'note_lead': lambda tid, text, refs: lookout.note_lead(s, tid, text, refs)}
    agenttools.call(s, t, 'note_lead', {'text': 'Vendor billing sent invoice 4471 twice this month', 'refs': [f"msg{ids['dup'][0]}"]}, doors)
    assert [l['text'] for l in lookout.leads(s)] == ['Vendor billing sent invoice 4471 twice this month']


# ── MONEY AND PAIN, SEEN AND PRICED IN CODE; A RUN WITHIN ITS BUDGET (the owner, 2026-11-23: "make sure you are not using a billion tokens
# each time but I want it really useful and good - especially giving ideas to save money or pain points") ─────────────────────────────


def test_a_month_with_two_expense_tools_a_price_rise_a_double_charge_and_a_weekly_sheet_by_hand_raises_money_and_pain_priced_by_code():
    s, ids = lookout_world.busy()
    pw, sp, ph, ag = (f"msg{ids['payworth'][-1]}", f"msg{ids['spendly'][-1]}", f"msg{ids['phish'][-1]}", f"msg{ids['aging'][0]}")
    user, _, _ = lookout.window(s)
    money = user[user.index('MONEY AND WHAT REPEATS'):user.index('THE DEEP LOOK')]
    assert 'Spendly (billing@spendly.example): 2 charge(s)' in money and 'up $150 (10.3%)' in money, 'a price that rose, counted'
    assert f"the same $380 twice in 5 days (msg{ids['phish'][0]}, {ph})" in money, 'the same charge twice, counted'
    assert '"AP aging - this week": he sent it 8 times' in money and 'about every 7 days' in money, 'the step he repeats by hand'
    assert '"Vendor master clean-up": 7 messages over 24 days' in money, 'the thread that drags'
    llm = brain({'reads': [rd('spend'), rd('repeats'), rd('read_message', id=pw), rd('read_message', id=sp)]}, {'ideas': [
        idea('money', 'Spendly and Payworth Expenses both bill 40 seats for expenses - one of them costs $17,400 a year', [pw, sp],
             quotes=[{'ref': pw, 'quote': 'at this rate $17,400 a year'}, {'ref': sp, 'quote': 'Spendly Team plan, 40 seats'}],
             stake={'expr': '1450 * 12', 'unit': '$ a year', 'assume': []}),
        idea('money', 'PhishGuard charged invoice INV-2207 twice in 5 days - $380 to claim back', [ph],
             quotes=[{'ref': ph, 'quote': 'the same $380 twice in 5 days'}], stake={'expr': '380', 'unit': '$ once', 'assume': []}),
        idea('new_idea', 'The AP aging you build by hand went out 8 times in 8 weeks - about 6 hours a reportable job could do', [ag],
             quotes=[{'ref': ag, 'quote': 'he sent it 8 times'}],
             stake={'expr': '8 * 45 / 60', 'unit': 'hours over 8 weeks', 'assume': [{'n': 45, 'what': 'minutes to build one sheet'}]}),
        idea('money', 'Spendly rose $150 a month - $1,950 a year', [sp], quotes=[{'ref': sp, 'quote': 'up $150 (10.3%)'}],
             stake={'expr': '150 * 13', 'unit': '$ a year', 'assume': []}),
        idea('money', 'Payworth costs $20,000 a year', [pw], quotes=[{'ref': pw, 'quote': 'at this rate $17,400 a year'}],
             stake={'expr': '1450 * 12', 'unit': '$ a year', 'assume': []}),
        idea('money', 'Trainly renews for $4,800', [f"msg{ids['trainly']}"], stake={'expr': '', 'unit': '', 'assume': []})]})
    out = lookout.tick(s, llm, force=True)
    assert [s.get_idea(i)['Kind'] for i in out['raised']] == ['money', 'money', 'new_idea'], 'two kinds of money and a pain, with numbers'
    held = {h['title']: h['why'] for h in json.loads(s.get_setting(lookout.HELD_KEY))}
    assert held['Spendly rose $150 a month - $1,950 a year'] == 'the number 13 in its stake is not in what it cites', 'arithmetic on a number it never read'
    assert held['Payworth costs $20,000 a year'] == 'the number 20000 is not in what it cites', "the stake is the code's, not the title's"
    assert held['Trainly renews for $4,800'] == 'a money idea says what it saves or costs, as arithmetic on what it read'
    acts = [json.loads(s.get_idea(i)['ActionJson']) for i in out['raised']]
    assert [a['stake']['line'] for a in acts] == ['$17,400 a year = 1450 * 12', '$380 once = 380',
                                                  '6 hours over 8 weeks = 8 * 45 / 60 (45: minutes to build one sheet - an estimate)'], 'worked out in code'
    # ...his card says the result; the formula is the working, read by the agent it is handed to (walk 17, K7)
    assert [a['stake']['said'] for a in acts] == ['$17,400 a year', '$380 once', '6 hours over 8 weeks (45: minutes to build one sheet - an estimate)']
    assert acts[0]['why'].endswith('What it comes to: $17,400 a year') and 'as the code worked it out: $17,400 a year = 1450 * 12' in lookout.brief(acts[0])
    r = lookout.runs(s)[0]
    assert r['reads'][:2] == ['spend', 'repeats'] and r['tokens']['calls'] == 3 and r['tokens']['in'] + r['tokens']['out'] <= lookout.RUN_TOKENS


def test_a_quiet_world_raises_nothing_costs_little_and_the_next_day_with_nothing_new_asks_nothing(monkeypatch):
    s = lookout_world.quiet()
    out = lookout.tick(s, brain({'ideas': []}), force=True)
    t = lookout.runs(s)[0]['tokens']
    assert out['raised'] == [] and out['calls'] == 1 and t['in'] + t['out'] < lookout.RUN_TOKENS // 5, t
    later = datetime.now() + timedelta(days=1, hours=2)
    monkeypatch.setattr(lookout, '_now', lambda: later)
    assert lookout.due(s), 'a new day is due ...'
    never = brain()
    out = lookout.tick(s, never)
    assert out['skipped'].startswith('nothing new since the last pass') and not never.seen, '... and with nothing new and nothing due, nothing is asked'
    assert lookout.due(s) is False, 'and the day is done'
    Factory(s).message(from_email=GAIL, from_name='Gail Moreno', subject='Q4 accruals', body='Can we close this week?',
                       sent_at=(later - timedelta(hours=1)).strftime('%Y-%m-%d %H:%M:%S'))
    s.set_setting(lookout.LAST_KEY, (later - timedelta(days=1)).strftime('%Y-%m-%d %H:%M:%S'), 't')
    assert lookout.tick(s, brain({'ideas': []}))['calls'] == 1, 'one new mail: the area it came to is read again'
    monkeypatch.setattr(lookout, '_now', lambda: later + timedelta(days=lookout.REVISIT_DAYS + 1))
    assert lookout.tick(s, brain({'ideas': []}))['calls'] == 1, 'a week on, old data gets another angle'


def test_a_run_that_keeps_reading_never_passes_its_budget_or_its_reads():
    s, ids = lookout_world.busy(noise=6)
    greedy = {'reads': [rd('search_mail', q=w) for w in ('the', 'line', 'check', 'invoice')] + [rd('spend'), rd('repeats')], 'ideas': []}
    calls, llm = [], brain(*[greedy] * 6)
    def metered(system, user, **kw):
        calls.append((len(system) + len(user)) // 4 + kw['max_tokens']); return llm(system, user, **kw)
    out = lookout.tick(s, metered, force=True)
    r = lookout.runs(s)[0]
    assert out['ran'] and len(r['reads']) <= lookout.MAX_READS and out['calls'] <= lookout.STEPS
    assert r['tokens']['in'] + r['tokens']['out'] <= lookout.RUN_TOKENS and sum(calls) <= lookout.RUN_TOKENS + lookout.PROPOSE_TOKENS, (r['tokens'], calls)
    assert len(lookout.window(s)[0]) <= lookout.WINDOW_CHARS, 'a big mailbox is a summary, never the mailbox'
    assert f'tokens in 3 call(s) (ceiling {lookout.RUN_TOKENS:,})' in lookout.run_line(r)


def test_the_advisor_post_carries_what_the_look_raised_once_and_no_idea_of_its_own():
    """ONE ROAD (the design review, 2026-11-23): the twice-a-day post wrote ideas of its own from a one-shot answer nothing checked. Its
    ideas are now the look's - read before proposing, every quote, number and stake checked - and its own answer keeps what people said,
    the loose ends and the systems."""
    s, ids = lookout_world.busy()
    ph = f"msg{ids['phish'][-1]}"
    raised = lookout.tick(s, brain({'reads': [rd('spend', q='phishguard')]}, {'ideas': [idea('money', 'PhishGuard charged invoice INV-2207 twice in 5 days - $380 to claim back', [ph],
                                                   quotes=[{'ref': ph, 'quote': 'the same $380 twice in 5 days'}],
                                                   stake={'expr': '380', 'unit': '$ once', 'assume': []})]}), force=True)['raised']
    seen = []
    def post(system, user, **k):
        if 'YOUR INSTRUCTION' not in system: return '{"verdicts": []}'
        seen.append(system)
        return json.dumps({'say': [{'key': 'idea:spendly-hunch', 'text': 'Spendly is probably overcharging you', 'section': 'ideas', 'mid': None},
                                   {'key': 'idea:erin-column', 'text': 'Erin asked for the vendor column again', 'section': 'people', 'mid': None}]})
    out = assistant.run(s, llm=post, force=True)
    assert [l['key'] for l in out['lines']] == ['idea:erin-column', s.get_idea(raised[0])['Key']], "its own idea dropped; the look's carried"
    assert s.get_idea(raised[0])['MessageId'] == out['message_id'] and 'What it comes to: $380 once' in s.get_message(out['message_id'])['BodyText'] \
        and '= 380' not in s.get_message(out['message_id'])['BodyText'], 'the Factory says the result, not its formula'
    again = assistant.run(s, llm=post, force=True)
    assert s.get_idea(raised[0])['Key'] not in [l['key'] for l in again.get('lines') or []], 'carried once'


# ── ADVISOR.md: WHAT THE ADVISOR LOOKS OUT FOR IS HIS FILE (the owner, 2026-11-24) ────────────────────────────────────────────────────────
def test_an_edited_advisor_md_line_reaches_the_look_and_the_post_and_an_empty_one_reads_the_shipped_goals():
    s, ids = world()
    s.save_doc('advisor', '<!-- mine -->\n# What I want\n- Watch the vendor renewals at Northwind above all.', 'owner')
    llm = brain({'ideas': []})
    lookout.tick(s, llm, force=True)
    system = llm.seen[0][0]
    assert 'Watch the vendor renewals at Northwind above all.' in system and '<!-- mine -->' not in system
    assert 'early_warning: a system, a team or a process that is slipping' not in system, "the goals are his words, not the code's"
    assert all(t in system for t in lookout.READS), 'the reads stay in code'
    post = []
    assistant.run(s, llm=lambda sy, u, **k: post.append(sy) or '{"say": []}', force=True)
    assert any('Watch the vendor renewals at Northwind above all.' in p for p in post if 'YOUR INSTRUCTION' in p), 'the twice-a-day post reads it too'
    s.save_doc('advisor', '<!-- only a comment -->\n', 'owner')
    assert lookout.goals(s) == lookout.GOALS and 'early_warning: a system, a team or a process that is slipping' in lookout.goals(s), 'empty reads the shipped goals, never none'
    assert 'advisor' in s.doc_names() and s.get_doc('advisor'), 'seeded like every owner document'


# ── WAITING FOR THEIR REPLY, PER THREAD, WHATEVER THE TASK (the live miss, 2026-11-24) ───────────────────────────────────────────────────
VENDOR = 'omar@vendor.example'


# ── ...AND THE MAILBOX ITSELF (the owner, 2026-11-24: "look at Taskuary AND the connector itself") ──────────────────────────────────────
def mailbox(monkeypatch, msgs):
    """A stand-in Outlook mailbox: the one connected box, answering Graph-shaped searches from `msgs` (folder, at, from, to, subject, conv, body)."""
    from taskuary import mailboxread
    monkeypatch.setattr(mailboxread, 'boxes', lambda store, tid=None: [(ALEX, {'Type': 'outlook', 'ConnectorId': 1})])
    def graph(store, c, box, folder, q, at):
        side = (lambda m: q['who'] in m['to']) if folder == 'sent' else (lambda m: q['who'] in m['from'])
        got = [mailboxread._hit(box, folder, m['at'], m['from'], m['to'], m['subject'], m['conv'], m['body']) for m in msgs
               if m['folder'] == folder and (not q['who'] or side(m)) and m['at'][:10] >= q['since']]
        return got[:q['per']], len(got), ''
    monkeypatch.setattr(mailboxread, '_graph', graph)


def test_the_look_may_ask_the_mailbox_itself_read_only(monkeypatch):
    mailbox(monkeypatch, [{'folder': 'sent', 'at': ago(days=40), 'from': ALEX, 'to': [VENDOR], 'subject': 'Old contract terms', 'conv': 'c-old',
                           'body': 'Please countersign the 2026 terms.'}])
    s, _ = world()
    seen, counts = {}, {}
    text = lookout.read(s, rd('mailbox', name=VENDOR, sent=True, days=60), seen, counts)
    assert 'Old contract terms' in text and 'cite it as mailbox' in text and 'Please countersign' in seen['mailbox']
    assert lookout.read(s, rd('mailbox'), seen, counts).startswith('mailbox: say whose mail')


def test_an_idea_about_a_person_stands_on_counts_or_dates_never_on_a_line_read_for_what_it_may_mean():
    """The real-model check, 2026-11-27: ADVISOR.md no longer said that about a person it sees only the pattern. The model says which idea is
    about someone (about_person); one whose quotes hold no number or date and claims no count is dropped - no word list reads the words."""
    s, ids = world()
    seen = {'msg900': 'Sorry for the slow reply - out again tomorrow, family thing. 3 replies late since 2026-11-02.'}
    by = lambda quote, who='Ray Colton': lookout.verify(s, idea('early_warning', 'Ray is behind on the GL mapping', ['msg900'],
                                                                 quotes=[{'ref': 'msg900', 'quote': quote}]) | {'about_person': who}, seen, {}, lookout.families(s))
    assert by('out again tomorrow, family thing') == (None, 'it is about a person and rests on no count or date')
    assert by('3 replies late since 2026-11-02')[0]['refs'] == ['msg900']
    assert by('out again tomorrow, family thing', who=None)[0], 'an idea about no one is checked as before'


def test_an_idea_the_look_checked_is_never_taken_off_his_rail_by_a_second_model():
    """The owner's list, 2026-12-28: eight of fourteen ideas had been dismissed by the Advisor itself the next morning, most unseen - a second
    model read each title alone. What the look raised was read for and checked in code; the post carries it as it stands."""
    from unittest import mock
    s, ids = lookout_world.busy()
    ph = f"msg{ids['phish'][-1]}"
    raised = lookout.tick(s, brain({'reads': [rd('spend', q='phishguard')]}, {'ideas': [idea('money', 'PhishGuard charged invoice INV-2207 twice in 5 days - $380 to claim back', [ph],
                                                   quotes=[{'ref': ph, 'quote': 'the same $380 twice in 5 days'}],
                                                   stake={'expr': '380', 'unit': '$ once', 'assume': []})]}), force=True)['raised']
    post = lambda system, user, **k: '{"verdicts": []}' if 'YOUR INSTRUCTION' not in system else json.dumps({'say': []})
    with mock.patch('taskuary.llm.build_llm', return_value=lambda system, user, **k: '{"known": [1]}'):
        assistant.run(s, llm=post, force=True)
    i = s.get_idea(raised[0])
    assert i['Status'] == 'open' and i['DecidedBy'] != 'advisor'


def test_it_reads_a_tasks_whole_chat_and_how_past_ones_ended_and_its_idea_keeps_none_of_the_search():
    """The owner, 2026-12-28: "It should see full transcript of every task", "it should know we fixed this later on"; 2026-12-30: "show what drives the idea not what you searche"."""
    from taskuary import chatlog, general
    s, ids = world()
    tid = s.create_task({'Title': 'Late ledger numbers', 'Kind': 'general', 'Status': 'done'}, 'owner')
    chatlog.put(s, tid, 'line', 'l:1', {'text': 'Why is the ledger behind again this month?', 'at': ago(days=2)})
    s.add_comment(tid, 'assistant', general.ASSISTANT_TYPE, 'The ledger import was fixed on Tuesday and has run clean since.')
    seen, counts = {}, {}
    assert 'OWNER: Why is the ledger behind again this month?' in lookout.read(s, rd('read_task', id=f'task{tid}'), seen, counts)
    got = lookout.read(s, rd('search_tasks', q='ledger numbers'), seen, counts)
    assert f'task{tid} done' in got and 'has run clean since' in got and 'has run clean since' in seen[f'task{tid}']
    ref = f"msg{ids['backlog'][-1]}"
    out = lookout.tick(s, brain({'reads': [rd('search_mail', q='invoices waiting'), rd('read_task', id=f'task{tid}')]},
                                {'ideas': [idea('pitch', 'Invoices wait for approval every week', [ref])]}), force=True)
    act = json.loads(s.get_idea(out['raised'][0])['ActionJson'])
    assert 'research' not in act and [e['ref'] for e in act['evidence']] == [ref]


def test_the_look_is_never_handed_a_list_of_follow_ups():
    'Each task follows itself up (the owner, 2026-12-28: "most of these are follow up on tasks stuff"): no owed list, no reminder kind.'
    s, _ = world()
    assert 'WHAT IS OWED' not in lookout.window(s)[0] and 'reminder' not in lookout.families(s)


def test_it_reads_his_work_first_hand_with_what_came_with_it_and_which_tasks_an_agent_is_on(monkeypatch):
    """The owner's 10-day read (2026-11-29): the digest and the end-of-day checkup were read as parts of his work - Taskuary retelling his own
    mail - while a report on one of his systems is his work; a mail's line said nothing of its attachments ("the quotes are missing"); a task
    its agent was working on was pitched as an idea. What it reads is first-hand, with what came with it and who is on it."""
    from taskuary import funnel
    s, ids = world()
    f = Factory(s)
    digest = f.message(channel='report', subject='Morning digest', body='Gail is still waiting on the ledger sync', sent_at=ago(hours=3))
    errors = f.message(channel='report', subject='Process Error Check', body='3 failed exports overnight', sent_at=ago(hours=2))
    s.add_report_run(1, {'type': 'digest', 'title': 'Morning digest', 'message_id': digest})
    s.add_report_run(2, {'type': 'mssql', 'title': 'Process Error Check', 'message_id': errors})
    got = {m['MessageId'] for m in lookout._rows(s, lookout.DAYS)}
    assert digest not in got and errors in got, 'a retelling of his own mail is not his work; a report on his system is'
    assert digest not in {m['MessageId'] for m in lookout._all(s)}
    quote = f.message(from_email=PAULA, from_name='Paula Vance', subject='Quotes for the new scanners', body='Both quotes attached', sent_at=ago(hours=1))
    s.add_attachment({'MessageId': quote, 'Name': 'quote-a.pdf'}); s.add_attachment({'MessageId': quote, 'Name': 'quote-b.pdf'})
    line = next(lookout._line(m) for m in lookout._rows(s, lookout.DAYS) if m['MessageId'] == quote)
    assert '(+2 attachments)' in line, line
    tid = s.create_task({'Title': 'Renew the Payworth contract', 'Status': 'open'}, 'owner')
    monkeypatch.setattr(funnel, 'working_tids', lambda store, *a, **k: {tid})
    lines, _ = lookout.tasks(s)
    assert any('Renew the Payworth contract - its agent is working on it now' in l for l in lines), lines


def test_an_idea_the_advisor_opened_itself_is_never_told_to_its_agent_as_taken_up_by_him():
    """His live task, 2026-12-05: the Advisor's own triage opened a task from an idea and started its agent - and the agent was told the idea
    was "taken up by the owner", who had pressed nothing. Who took it up is said as it happened: his press stamps `took`."""
    s = MemoryStore()
    i = s.upsert_idea({'key': 'idea:meeting-prep', 'kind': 'reminder', 'text': 'Prep the Monday items for Erin and Gail', 'action': {}}, ago(minutes=5))
    tid = s.create_task({'Title': 'Prep the Monday items', 'Kind': 'general', 'Status': 'open', 'Source': 'assistant',
                         'SourceRef': f"assistant:idea:{i['IdeaId']}"}, 'assistant')
    s.set_idea_action(i['IdeaId'], {'tid': tid})
    m = assistant.idea_material(s, tid)
    assert 'opened by the Factory itself' in m and 'taken up by the owner' not in m, m
    s.set_idea_action(i['IdeaId'], {'tid': tid, 'took': 'agent'})
    assert 'taken up by the owner' in assistant.idea_material(s, tid)


def test_a_schema_another_job_sent_wrong_never_takes_the_looks_own_schema_off_the_card(monkeypatch):
    """The live shape (2026-12-13): on an OpenAI-compatible card the sent-words judge asks first, on the Advisor's own brain, with a schema the
    endpoint refuses as written (no name, not strict-shaped). The card then asked json_object for every call after it, the look's included -
    and a model with no schema behind it answered at once, no reads, a part of each idea empty: every idea held. The look keeps its schema,
    reads first, and what it proposes is whole."""
    from unittest import mock
    from taskuary import llm as llm_mod, sentjudge
    s, ids = world()
    llm_mod._FORMAT_FROM.clear()
    sent = []
    def post(url, headers, body, timeout, **_):
        fmt, (system, user) = body.get('response_format') or {}, (body['messages'][0]['content'], body['messages'][-1]['content'])
        js = fmt.get('json_schema') or {}
        sent.append((fmt.get('type'), js.get('name')))
        r = mock.Mock(status_code=200, headers={})
        # ...as OpenAI answers: a json_schema needs a name, and a strict one every object closed
        if fmt.get('type') == 'json_schema' and (not js.get('name') or (js.get('strict') and js['schema'].get('additionalProperties') is not False)):
            r.status_code, r.text = 400, "Invalid schema for response_format 'answer': 'additionalProperties' is required to be supplied and to be false"
            return r
        if 'WHAT YOU LOOK OUT FOR' not in str(system): a = {'verdicts': []}
        elif fmt.get('type') != 'json_schema':                    # no schema behind it: ideas at once, a part left empty
            a = {'reads': [], 'ideas': [idea('pitch', 'The invoice backlog report never drains', [f"msg{ids['backlog'][0]}"], pitch='')]}
        elif 'WHAT YOU READ' not in user: a = {'reads': [rd('read_message', id=f"msg{ids['backlog'][0]}")], 'ideas': []}
        else: a = {'reads': [], 'ideas': [idea('pitch', 'The invoice backlog report never drains', [f"msg{ids['backlog'][0]}"])]}
        for d in a.get('ideas') or []: d['quotes'] = [{'ref': r_, 'quote': quoted(user, r_)} for r_ in d.pop('refs')]; d['counts'] = []
        r.text = json.dumps(a)
        r.json.return_value = {'choices': [{'message': {'content': r.text}, 'finish_reason': 'stop'}]}
        return r
    monkeypatch.setattr(llm_mod, 'post_retrying', post)
    card = llm_mod.make_llm('hipaa_ai', {'base_url': 'https://ai.northwind.example/v1', 'model': 'gpt-x'}, 'code-1234567890')
    sentjudge._ask(card, ['[m1] sent to Gail: "I will send the list Friday"'])
    out = lookout.tick(s, card, force=True)
    assert ('json_schema', 'answer') in sent, 'the judge\'s schema went out named'
    assert [x for x in sent if x[1] == 'lookout'] == [('json_schema', 'lookout')] * 2, f'the look kept its own schema: {sent}'
    run = lookout.runs(s)[0]
    assert run['reads'] and out['raised'] and not run['held'], run


def test_an_idea_held_for_a_part_left_empty_is_answered_whole_on_the_next_turn_and_raised():
    """The live run's ideas, held for a part left empty, were never seen again (2026-12-13). The check's answer is the run's next turn: the
    idea answered whole there is raised; one held twice is held, with the second reason."""
    s, ids = world()
    w = f"msg{ids['backlog'][0]}"
    llm = brain({'ideas': [idea('pitch', 'Check weekend punches before payroll uses the time data', [w], pitch=''),
                           idea('pitch', 'Use the weekly meeting to agree on scope', [w], next_step='')]},
                {'ideas': [idea('pitch', 'Check weekend punches before payroll uses the time data', [w]),
                           idea('pitch', 'Use the weekly meeting to agree on scope', [w], next_step='', why='')]})
    out = lookout.tick(s, llm, force=True)
    told = llm.seen[1][1]
    assert '- "Check weekend punches before payroll uses the time data": its pitch was left empty' in told
    assert '- "Use the weekly meeting to agree on scope": its next step was left empty' in told
    assert [s.get_idea(i)['Text'] for i in out['raised']] == ['Check weekend punches before payroll uses the time data']
    assert lookout.runs(s)[0]['held'] == [['Use the weekly meeting to agree on scope', 'its why and next step were left empty']]
    assert len(llm.seen) == 2, 'told once'


def test_the_quiet_line_names_his_work_as_he_knows_it_and_one_already_on_his_rail_is_said_again_true_in_place():
    """His rail, 2026-12-14: "My last 3 looks ... found nothing worth your time - I looked closely at source:..., workstream:..." over six
    ideas it had held. The row stays where it is, its words made true: what was held and why, each part of the work by its own name."""
    from taskuary import workstreams
    s, ids = world()
    workstreams.save(s, [{'slug': 'payroll', 'name': 'Payroll and time', 'about': 'pay runs and time cards'}])
    run = lambda at, held: {'at': at, 'deep': [('workstream:payroll', 'money'), ('source:Ledger monitor', 'failure')], 'reads': [], 'proposed': len(held),
                            'raised': [], 'updated': [], 'held': held, 'tokens': None}
    rs = [run('2026-12-13 12:42:00', [['Verify the next payroll posts automatically', 'its pitch was left empty']]),
          run('2026-12-12 12:42:00', [['Check weekend punches before payroll uses the time data', 'its pitch was left empty']]), run('2026-12-11 12:42:00', [])]
    s.set_setting(lookout.RUNS_KEY, json.dumps(rs), 'test')
    # ...the row as an older build said it
    i = s.upsert_idea({'key': 'advisor:lookout-quiet:2026-12-13', 'kind': 'lookout_quiet', 'sig': 'quiet',
                       'text': 'My last 3 looks for ideas about your job found nothing worth your time - I looked closely at source:Ledger monitor, workstream:payroll',
                       'action': {'type': 'note', 'section': 'ideas', 'whose': 'nobody yet', 'why': 'source:Ledger monitor'}}, '2026-12-13 12:43:00')
    s.set_setting(lookout.QUIET_KEY, str(i['IdeaId']), 'test')
    lookout._record_run(s, run('2026-12-14 08:00:00', []))
    row = s.get_idea(i['IdeaId'])
    assert row['Status'] == 'open' and row['Key'] == i['Key'], 'the same row, where it was'
    assert row['Text'] == ('My last 3 looks for ideas about your job raised none: 2 ideas held back - "Verify the next payroll posts automatically": its pitch '
                           'was left empty; "Check weekend punches before payroll uses the time data": its pitch was left empty. I looked closely at Ledger '
                           'monitor and Payroll and time.')
    why = json.loads(row['ActionJson'])['why']
    assert 'Payroll and time (money)' in why and 'source:' not in why and 'workstream:' not in why
    assert len(s._rows("SELECT * FROM idea WHERE Kind='lookout_quiet'")) == 1
    # ...and three looks that held nothing still say they found nothing worth his time
    assert lookout.quiet_line(s, [run('2026-12-14 09:00:00', [])] * 3) == ('My last 3 looks for ideas about your job found nothing worth your time. '
                                                                          'I looked closely at Ledger monitor and Payroll and time.')


def test_it_queries_a_connected_system_live_and_only_to_read(monkeypatch):
    """The owner, 2026-12-28: "then search in connectors if needed". The one read an agent's call is; what is not a read never runs."""
    from taskuary import docsync, reports, scopes
    s, _ = world()
    monkeypatch.setattr(docsync, 'tool_cards', lambda store, tid=None: [({'ConnectorId': 7, 'Type': 'mssql', 'Name': 'Ledger'}, ('mssql', 'ledger_write'))])
    monkeypatch.setattr(scopes, 'kind_of', lambda t, cfg=None, *a, **k: 'send_connector' if t == 'ledger_write' or 'DELETE' in str(cfg) else 'read')
    monkeypatch.setattr(reports, 'resolve_cfg', lambda store, cfg: cfg)
    ran = []
    monkeypatch.setattr(reports, 'ran', lambda t, cfg: ran.append((t, cfg)) or ('1 row', 'posted through November'))
    assert lookout.systems(s) == ['- Ledger: mssql']
    seen = {}
    got = lookout.read(s, rd('system', name='mssql', q='{"query": "SELECT max(period) FROM ledger"}'), seen, {})
    assert 'posted through November' in got and 'posted through November' in seen['system'] and ran[0][1]['_write'] is False
    for name, q in (('ledger_write', '{"a": 1}'), ('mssql', '{"query": "DELETE FROM ledger"}'), ('nothing_here', '{"a": 1}')):
        assert lookout.read(s, rd('system', name=name, q=q), seen, {}).startswith(f'system {name}: ')
    assert len(ran) == 1, 'nothing but the read ran'

def six_months(*a):
    def m(sub, day, body=''): return {'subject': sub, 'receivedDateTime': (datetime.now() - timedelta(days=day)).strftime('%Y-%m-%dT%H:%M:%SZ'), 'conversationId': f'{sub}{day}', 'mailbox': 'alex@northwind.example'} | (
        {'toRecipients': [{'emailAddress': {'address': 'erin@northwind.example'}}], 'body': {'content': body}} if body else {'from': {'emailAddress': {'address': 'reports@vendor.example', 'name': 'Payworth'}}})
    return [m('Weekly census file', d, 'Here is the census file again, typed up by hand') for d in range(3, 170, 7)], [m('Import failed', d) for d in range(5, 60, 5)], 1, 'Graph'


def test_a_new_computers_first_look_waits_for_setup_then_reads_the_mailboxs_six_months(monkeypatch):
    from taskuary import firstrun, histgen
    s = MemoryStore(); s.set_setting('owner_email', 'alex@northwind.example', 'test'); f = Factory(s)
    f.message(channel='email', from_email='erin@northwind.example', subject='Lunch', sent_at=ago(days=1))
    s.set_setting(firstrun.DISMISSED, '0', 'test'); monkeypatch.setattr(histgen, 'sent_mail', six_months)
    asked = []
    def llm(system, user, **k): asked.append(user); return json.dumps({'reads': [], 'ideas': []})
    assert lookout.tick(s, llm)['skipped'] == 'setup is not finished' and not asked and not s.get_setting(lookout.LAST_KEY), "the day's one look is not spent on an empty mailbox"
    firstrun.finish(s)
    assert lookout.tick(s, llm)['ran'] and len(asked) == 1
    line = next(l for l in asked[0].splitlines() if 'Weekly census file' in l)
    assert line.startswith('- mailbox ') and '24 message(s)' in line and 'the owner wrote 24' in line and 'typed up by hand' in line and 'erin@northwind.example' in line
    assert '"Import failed": 11 message(s)' in asked[0] and 'Payworth x11' in asked[0]
    assert 'typed up by hand' in lookout.seen_of(asked[0])['mailbox'], 'an idea may quote it'


def test_an_install_with_weeks_of_its_own_mail_reads_no_mailbox_again(monkeypatch):
    from taskuary import histgen
    s = MemoryStore(); Factory(s).message(channel='email', from_email='erin@northwind.example', subject='Old one', sent_at=ago(days=30))
    monkeypatch.setattr(histgen, 'sent_mail', lambda *a: pytest.fail('read again'))
    assert 'LAST SIX MONTHS' not in lookout.window(s)[0]


NIGHT = {'constraints': ['Never approve for a person'], 'moves': ['A rule for each kind', 'An owner for what has no rule'],
       'done': 'Every approval older than a week has a rule or an owner, each checked against the thread it came from', 'needs': ['Gmail'],
       'team': [{'name': 'Builder', 'does': 'Writes the rule for each kind of approval'}, {'name': 'Checker', 'does': 'Runs each rule on last month without seeing how it was made'}]}


def test_a_goals_job_starts_the_team_the_advisor_designed_and_the_next_one_builds_on_what_it_left(monkeypatch):
    """An idea was one small fix for one agent. For a goal it is a night's job: its press starts that team as a swarm, and the goal stands - the next
    look reads what the job left, and its next job is a new one though it rests on the same mail."""
    from taskuary import assistant, general, ingest, memory, swarm
    s, ids = world(); memory.mark(s, 'goal:', 'edit', 'Month end closes itself'); gid = f"goal{memory.goals(s)[0]['Id']}"; began = []
    job = lambda title, **k: idea('pitch', title, [f"msg{ids['backlog'][0]}"]) | {'goal': gid, 'goal_quote': 'Month end closes itself', 'job': NIGHT} | k
    monkeypatch.setattr(lookout, 'room_today', lambda store: 3); monkeypatch.setattr(swarm, 'lead', lambda store: ('cli:codex', 'strong'))
    monkeypatch.setattr(ingest, '_spawn', lambda f, *a: began.append(a[1]))
    out = lookout.tick(s, brain({'ideas': [job('Give every approval a rule'), job('No team on it', job={**NIGHT, 'team': NIGHT['team'][:1]})]}), force=True)
    assert len(out['raised']) == 1 and out['held'] == ['No team on it'], 'a job nobody checks is no job'
    assert 'waits for the owner' in lookout.driving(s)
    made = assistant.act(s, out['raised'][0], 'agent'); t = s.get_task(made['taskId'])
    assert began == [made['taskId']] and t['SwarmPick'] == 'cli:codex' and general.picked_on(s, made['taskId'], 'cli:codex') == 'strong'
    assert NIGHT['done'] in t['SwarmSkill'] and 'Checker: Runs each rule on last month' in t['SwarmSkill'] and f"Done means: {NIGHT['done']}" in assistant.idea_material(s, made['taskId'])
    s.add_comment(made['taskId'], 'agent', general.ASSISTANT_TYPE, 'Twelve of fourteen kinds have a rule. Two wait for a policy.'); s.update_task(made['taskId'], {'Status': 'done'}, 'owner')
    assert f"task{made['taskId']}, closed. Its agent ended: Twelve of fourteen kinds have a rule" in lookout.window(s)[0]
    again = lookout.tick(s, brain({'ideas': [job('Settle the two kinds with no policy')]}), force=True)
    assert len(again['raised']) == 1 and s.get_idea(again['raised'][0])['Text'] == 'Settle the two kinds with no policy'


def test_the_first_idea_serves_what_he_is_driving_and_says_which_goal_in_his_own_words(monkeypatch):
    from taskuary import general, memory
    s, ids = world(); said, words = [], ('Month end must close itself', 'Nobody stays up for the close again', 'I would rather be late than wrong')
    for w in words:
        t = s.create_task({'Title': 'Close', 'Status': 'open', 'Kind': 'general'}, 'owner'); s.add_comment(t, 'owner', general.USER_TYPE, w)
        said.append(f"say{s._one('SELECT MAX(CommentId) n FROM comment')['n']}")
    text = 'You are driving a month end that closes itself'
    gid = f"goal{memory.infer(s, text, memory.goal_subject('driving'), said, source=memory.GOALS, workstream='')['Id']}"
    user = lookout.window(s)[0]
    assert f'- {gid}: {text} In his words: "{words[2]}" / "{words[1]}"' in user and 'WHAT THE OWNER IS DRIVING' in lookout.prompt(s)
    serve = lambda title, quote, g=gid: idea('pitch', title, [f"msg{ids['backlog'][0]}"]) | {'goal': g, 'goal_quote': quote, 'job': NIGHT}
    llm = brain({'ideas': [idea('leverage', 'Gail can take the vendor master', [f"msg{ids['dup'][0]}"]), serve('Close the approvals backlog by rule', words[1]),
                           serve('A made-up goal', 'You are driving a month end'), serve('Not a goal', words[1], 'goal999')]})
    monkeypatch.setattr(lookout, 'room_today', lambda store: 1)
    before = len(s.list_tasks()) if hasattr(s, 'list_tasks') else 0
    out = lookout.tick(s, llm, force=True)
    i = s.get_idea(out['raised'][0]); a = json.loads(i['ActionJson'])
    assert i['Text'] == 'Close the approvals backlog by rule' and len(out['raised']) == 2, 'the goal comes first, and its job takes no room from the one idea there is room for'
    assert a['why'].startswith(f'The goal it serves: {text} You wrote: "{words[1]}"') and [e['ref'] for e in a['evidence']] == [f"msg{ids['backlog'][0]}"]
    assert {'A made-up goal', 'Not a goal'} <= set(out['held']), 'a goal it cannot quote him on is held'
    assert i['Status'] == 'open' and (not before or len(s.list_tasks()) == before), 'named, never started'


def test_the_factory_starts_a_goals_job_by_itself_past_a_full_rail_one_team_at_a_time(monkeypatch):
    """His live app, 2027-01-01: three small ideas filled the day at 08:11, so a job for a goal never had room, and nothing ever started one. The night's
    look raises it whatever waits on the rail, its team starts with no press, and the next job waits until that team is done - kept, never lost."""
    from taskuary import assistant, factory, ingest, memory, swarm, taskstate
    s, ids = world(); memory.mark(s, 'goal:', 'edit', 'Month end closes itself'); g = memory.goals(s)[0]; began, busy = [], []
    memory._add(s, memory.SAID, 'I would rather be late than wrong', memory.goal_subject('keeps'), set(), source='owner', workstream='')
    job = lambda title: idea('pitch', title, [f"msg{ids['backlog'][0]}"]) | {'goal': f"goal{g['Id']}", 'goal_quote': 'Month end closes itself', 'job': NIGHT}
    monkeypatch.setattr(lookout, 'room_today', lambda store: 0); monkeypatch.setattr(lookout, 'full', lambda store: '3 ideas already wait on the rail')
    monkeypatch.setattr(swarm, 'lead', lambda store: ('cli:codex', 'strong')); monkeypatch.setattr(ingest, '_spawn', lambda f, *a: began.append(a[1]))
    monkeypatch.setattr(taskstate, 'working', lambda store, tid, *a: tid in busy)
    now = lookout._ts(lookout._now()); s.set_setting(lookout.LAST_KEY, lookout._ago(hours=3), 'test'); s.set_setting(lookout.TRIED_KEY, lookout._ago(hours=3), 'test')
    assert lookout.why_not(s) == '', 'a goal learned since the last look is built for now, whatever the day and the rail say'
    out = lookout.tick(s, brain({'ideas': [job('Give every approval a rule'), idea('pitch', 'A small one', [f"msg{ids['backlog'][0]}"])]}))
    assert [s.get_idea(i)['Text'] for i in out['raised']] == ['Give every approval a rule'] and 'A small one' in out['held']
    s.set_setting(lookout.TRIED_KEY, lookout._ago(hours=-1), 'test'); assert lookout.why_not(s), 'and once: the look that read it is the day\'s'
    first = factory.tick(s); busy.append(first['taskId'])
    assert began == [first['taskId']] and s.get_idea(out['raised'][0])['Status'] == 'done'
    said = assistant.idea_material(s, first['taskId'])
    assert 'they have not seen it yet' in said and 'taken up by the owner' not in said, 'its agent is never told he asked for it'
    twice = lookout.tick(s, brain({'ideas': [job('Settle the two kinds with no policy')]}), force=True)
    given = swarm.charter(s.get_task(first['taskId']))
    assert given['aim'] == 'Month end closes itself' and given['constraints'] == ['I would rather be late than wrong', 'Never approve for a person'], 'his ambition and his tradeoffs, word for word, then the risks it saw'
    assert twice['held'] == ['Settle the two kinds with no policy'] and not factory.queued(s), 'one factory stands on an ambition: what it does next is its own to choose'
    memory._add(s, memory.SAID, 'The portal answers every vendor by itself', memory.goal_subject('driving', 'portal'), set(), source='owner', workstream='portal')
    other = lambda title: job(title) | {'goal': f"goal{next(r['Id'] for r in memory.goals(s) if r['Workstream'] == 'portal')}", 'goal_quote': 'The portal answers every vendor by itself'}
    lookout.tick(s, brain({'ideas': [other('Vendors answered by the portal')]}), force=True)
    assert factory.tick(s) == {} and factory.held(s).startswith('its team is still working') and len(factory.queued(s)) == 1
    assert lookout.unposted(s) == [], 'kept for its team, never posted and triaged into a second task'
    busy.clear(); second = factory.tick(s); assert second['taskId'] != first['taskId'] and len(began) == 2 and not factory.queued(s)
    from taskuary import yolo
    merge = lambda tid, kinds=('ship',): yolo.goes(s, {'Kind': 'action', 'Status': 'pending', 'TaskId': tid, 'DraftText': json.dumps({'action': 'shell_act', 'command': 'gh pr merge 7', 'kinds': list(kinds)})})
    assert not merge(first['taskId']), 'publishing waits for him until he switches it on'
    s.set_setting(factory.SHIPS, '1', 'test'); his = s.create_task({'Title': 'His own', 'Status': 'open', 'Kind': 'general'}, 'owner')
    assert merge(first['taskId']) and not merge(first['taskId'], ('ship', 'post')) and not merge(his), 'its own work only, and never words to people'
    s.set_setting(factory.STARTS, '0', 'test'); s.update_task(second['taskId'], {'Status': 'done'}, 'owner'); lookout.tick(s, brain({'ideas': [other('A third')]}), force=True)
    assert factory.tick(s) == {} and len(factory.queued(s)) == 1, 'switched off, the job waits for his press'
