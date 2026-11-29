"""A task number is any width: TQ-0796 is written with padding, TQ-10000 with none to spare, and a person
types TQ-796 (the owner, 2026-09-28: "what about task numbers, leading zeros or more than 4 digits?")."""
from taskuary import channels, digest
from taskuary.store import MemoryStore, task_ref


def test_a_ref_is_padded_to_four_and_grows_past_it():
    assert (task_ref(7), task_ref(796), task_ref(10000)) == ('TQ-0007', 'TQ-0796', 'TQ-10000')


def test_search_finds_a_task_by_its_ref_with_or_without_the_padding():
    s = MemoryStore()
    tid = [s.create_task({'Title': f'job {i}', 'Kind': 'general', 'Status': 'open'}, 'o') for i in range(3)][1]
    for q in ('TQ-0002', 'TQ-2', 'tq-00002', 'TQ2'):
        assert [t['TaskId'] for t in s.list_tasks(q=q)] == [tid], q
    assert s.list_tasks(q='TQ-9') == []


def test_no_task_handle_leaves_the_computer_and_its_own_pull_request_is_known_by_its_record():
    """Walk 28, G1: the PR was titled "[TQ-0021] ..." and its body "Opened by Taskuary for TQ-0021" - a handle nobody on GitHub can read,
    there only so the poll could skip its own PRs by the mark (past TQ-9999 a four-digit pattern once missed them). The title and body are
    the work's own words; its own PR is known by Taskuary's record of opening it, whatever its title."""
    import json
    from datetime import datetime
    from unittest import mock
    from taskuary import ci
    s = MemoryStore()
    tid = s.create_task({'Title': 'Keep cents in totals', 'Kind': 'coding', 'Status': 'open', 'Summary': 'Totals round to the cent.'}, 'o')
    with mock.patch.object(ci, 'known_repo', return_value='northwind/ledger'), mock.patch.object(ci, 'base_of', return_value='main'):
        assert ci.pr_plan(s, tid, {'title': 'Keep cents in totals'})['title'] == 'Keep cents in totals'
    assert 'TQ-' not in ci.pr_body(s, tid, 'northwind/ledger') and 'Totals round to the cent.' in ci.pr_body(s, tid, 'northwind/ledger')
    # ...nor anything of Taskuary's own screen (walk 29, G1: "approve its merge on the task in Taskuary" went to the public)
    assert ci.pr_body(s, tid, 'northwind/ledger', {'body': '## Summary\nRound to cents.'}) == '## Summary\nRound to cents.'
    s.audit('task', tid, 'pr_opened', 'owner', detail={'repo': 'northwind/ledger', 'number': 10000})
    assert ci.opened(s, 'Northwind/Ledger') == {10000} and ci.opened(s, 'northwind/portal') == set()
    items = [{'number': 10000, 'title': 'Keep cents in totals', 'pull_request': {}, 'user': {'login': 'alex'}, 'state': 'open'},
             {'number': 10001, 'title': 'Fix the export', 'pull_request': {}, 'user': {'login': 'erin'}, 'state': 'open'}]
    took = []
    with mock.patch('taskuary.github.list_items', return_value=items), mock.patch.object(channels, '_gh_comments', return_value=0), \
         mock.patch.object(channels, 'ingest_message', side_effect=lambda st, m, **k: took.append(m['subject']) or {'status': 'new'}):
        channels.ingest_github_issues(s, {'Address': 'northwind/ledger', 'ConfigJson': json.dumps({'prs': 'tasks'})}, 'tok', datetime.now())
    assert all('#10000' not in x for x in took) and any('#10001' in x for x in took), took


def test_the_brief_links_a_five_digit_ref():
    assert 'task=10000' in digest._linked('- TQ-10000 waits on you')
    assert 'task=796' in digest._linked('- TQ-0796 waits on you')


def test_a_rail_title_keeps_a_whole_thought_and_never_stops_mid_word():
    # the owner, 2026-09-28: an Advisor idea read "...I'd review together a" - cut at 140 characters, mid-word
    from taskuary import funnel
    idea = ("PR#112 and PR#124 both fix slugify's trailing-hyphen-at-60-chars bug - "
            "I'd review them together and close one as a duplicate, since both describe the same fix to the same line.")
    assert funnel._item('idea:1', 'idea', 'fyi', idea)['title'] == idea
    long = 'word ' * 100
    cut = funnel._item('idea:2', 'idea', 'fyi', long)['title']
    assert cut.endswith('…') and len(cut) <= 301 and cut[:-1].endswith('word')
